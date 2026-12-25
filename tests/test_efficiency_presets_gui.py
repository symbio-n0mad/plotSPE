"""The built-in efficiency curve in the window (A044): "Shared curve" in the
Analysis box of the main window and in the efficiency dialog offers
"Danieles efficiency"; choosing it stores key and coefficients, every curve
row without its own curve is corrected with it, the fitted shared curve stays
stored; the dialog loads the preset's points (so the same curve can be a
spectrum's own curve).

Offscreen, hermetic config (``conftest.py``), the window fixture of
``tests/test_efficiency_gui.py`` (style sheet untouched, no modal dialog)."""
import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from plotspe.core import efficiency_presets as EP  # noqa: E402
from plotspe.core.efficiency import EffCurve  # noqa: E402
from plotspe.gui_modern import config_bridge, driver  # noqa: E402
from tests.test_efficiency_gui import (  # noqa: E402,F401
    _row, _state, make_win, pair, qapp)

B0, B1, B2 = -3.1120469591203426, 1.008835668814892, -0.15791218200020943
HALF = EffCurve(coeffs=(math.log(0.5),), covariance=(), chi2=0.0, ndf=0,
                e_min_kev=1.0, e_max_kev=5000.0).to_dict()


def _eps(e_kev):
    x = math.log(e_kev)
    return math.exp(B0 + B1 * x + B2 * x * x)


def _items(combo):
    return [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())]


def _choose(combo, key):
    combo.setCurrentIndex(combo.findData(key))


def test_the_window_offers_the_preset_and_starts_with_the_fitted_curve(make_win, pair):
    win = make_win(_state([_row(pair[0])]))
    assert _items(win.eff_source) == [("Fitted curve", ""),
                                      ("Preset: Danieles efficiency", "daniele")]
    assert win.eff_source.currentData() == ""
    assert win.eff_mode.currentData() == "scalar"          # default stays Scalar
    assert win.state.efficiency_preset() is None
    assert not win.eff_source_info.text()


def test_choosing_the_preset_corrects_every_curve_row(make_win, pair):
    a, b = pair
    win = make_win(_state([_row(a, "1", "curve"), _row(b, "2", "scalar")]))
    for path in (a, b):
        win.state.set_energy_cal(path, [100.0, 200.0])
    win.state.set_efficiency_curve(HALF)                    # a fitted one
    _choose(win.eff_source, "daniele")
    assert win.state.efficiency_preset() == EP.selection("daniele")
    assert config_bridge.get_efficiency()["preset"]["curve"]["coeffs"] == [B0, B1, B2]
    assert win.eff_source_info.text() == (
        "degree 2, 121.78–1408 keV\nvalid for Kölner Burg")
    assert "uncorrected" in win.eff_source_info.toolTip()
    assert "Danieles efficiency" in win.statusBar().currentMessage()
    cols = driver.build_data_columns(win.state, win.state.enabled_filenames())
    # row a (curve): ch 2 = 500 keV, 3 counts / eps(500); row b scalar 2
    assert cols[0][2] == pytest.approx(3 / _eps(500.0), abs=1e-4)
    # outside the range (100 and 1500 keV): the extrapolated curve (A062)
    assert cols[0][0] == pytest.approx(1 / _eps(100.0), abs=1e-4)
    assert cols[0][7] == pytest.approx(8 / _eps(1500.0), abs=1e-4)
    assert cols[1][:2] == [4.0, 3.5]
    # back to the fitted curve: it was kept
    _choose(win.eff_source, "")
    assert win.state.efficiency_preset() is None
    assert win.state.efficiency_curve_dict() == HALF
    assert "preset" not in config_bridge.get_efficiency()
    cols = driver.build_data_columns(win.state, win.state.enabled_filenames())
    assert cols[0][2] == pytest.approx(6.0)


def test_apply_to_all_with_curve_uses_the_preset(make_win, pair):
    a, b = pair
    win = make_win(_state([_row(a), _row(b)]))
    win.eff_mode.setCurrentIndex(win.eff_mode.findData("curve"))
    _choose(win.eff_source, "daniele")
    win.eff_apply_btn.click()
    assert [r.eff_mode for r in win.state.rows] == ["curve", "curve"]
    assert {driver.resolve_efficiency(win.state, r).source
            for r in win.state.rows} == {"preset"}


def test_a_loaded_state_shows_its_preset(make_win, pair):
    state = _state([_row(pair[0], "1", "curve")])
    state.set_efficiency_preset("daniele")
    win = make_win(state)
    assert win.eff_source.currentData() == "daniele"
    assert win.eff_source_info.isVisibleTo(win)


def test_an_unknown_preset_is_shown_as_it_is_and_marked(make_win, pair):
    state = _state([_row(pair[0], "1", "curve")])
    state.efficiency["preset"] = {"name": "foo"}
    win = make_win(state)
    assert win.eff_source.currentData() == "foo"
    assert win.eff_source.currentText() == "Preset: foo"
    assert "unknown efficiency preset 'foo'" in win.eff_source_info.text()
    assert driver.efficiency_notes(win.state)              # the row is marked


def _dialog(win):
    from plotspe.gui_modern.calibration_ui import EfficiencyDialog
    return EfficiencyDialog(win.state, parent=win,
                            on_applied=win._on_calibration_applied,
                            reference_path=win.state.rows[0].file_path)


def test_the_dialog_chooses_the_shared_curve_like_the_window(make_win, pair):
    win = make_win(_state([_row(pair[0], "1", "curve")]))
    dlg = _dialog(win)
    assert _items(dlg.source_combo) == _items(win.eff_source)
    _choose(dlg.source_combo, "daniele")
    assert win.state.efficiency_preset() == EP.selection("daniele")
    assert win.eff_source.currentData() == "daniele"       # window follows
    assert "121.78" in dlg.status.text()
    _choose(dlg.source_combo, "")
    assert win.state.efficiency_preset() is None
    assert win.eff_source.currentData() == ""
    dlg.close()


def test_the_dialog_loads_the_preset_points_as_a_spectrums_own_curve(make_win, pair):
    win = make_win(_state([_row(pair[0], "1", "curve")]))
    dlg = _dialog(win)
    dlg.target_combo.setCurrentIndex(dlg.target_combo.findData(dlg.TARGET_OWN))
    dlg.load_preset_btn.click()
    assert dlg.points_table.rowCount() == 12
    assert dlg.degree_combo.currentText() == "2"
    assert [p.energy_kev for p in dlg.collect_points()] == [
        p.energy_kev for p in EP.DANIELE.points]
    dlg.apply_btn.click()
    own = win.state.own_efficiency_curve_dict(pair[0])
    assert own["coeffs"] == pytest.approx([B0, B1, B2], rel=1e-9)
    assert (own["e_min_kev"], own["e_max_kev"]) == (121.78, 1408.0)
    assert win.state.efficiency_preset() is None           # no shared choice
    dlg.close()


def test_applying_a_fitted_shared_curve_ends_the_preset_choice(make_win, pair):
    state = _state([_row(pair[0], "1", "curve")])
    state.set_efficiency_preset("daniele")
    win = make_win(state)
    dlg = _dialog(win)
    dlg.target_combo.setCurrentIndex(dlg.target_combo.findData(dlg.TARGET_SHARED))
    for e, eps in ((100.0, 0.1), (200.0, 0.06), (400.0, 0.035)):
        dlg._append_point_row(e, eps)
    dlg.degree_combo.setCurrentText("1")
    dlg.apply_btn.click()
    assert win.state.efficiency_preset() is None
    assert win.state.efficiency_curve_dict() is not None
    assert dlg.source_combo.currentData() == "" == win.eff_source.currentData()
    assert "instead of the preset" in dlg.status.text()
    dlg.close()


def test_a053_the_preset_says_where_it_is_valid(make_win, pair):
    from plotspe import i18n
    old = i18n.get_language()
    try:
        win = make_win(_state([_row(pair[0], "1", "curve")]))
        _choose(win.eff_source, "daniele")
        assert win.eff_source_info.text().splitlines()[1] == \
            "valid for Kölner Burg"
        i18n.set_language("de")
        _choose(win.eff_source, "")
        _choose(win.eff_source, "daniele")
        assert win.eff_source_info.text().splitlines()[1] == \
            "gültig für Kölner Burg"
        _choose(win.eff_source, "")               # the fitted curve: no note
        assert not win.eff_source_info.text()
    finally:
        i18n.set_language(old)
