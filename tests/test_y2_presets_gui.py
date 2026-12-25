"""GUI of the presets of the second y axis (A060): "Preset: count rate" and
"Preset: activity" in the "Second y axis" group — the fields of the activity
(I_γ as a number in % or as a fraction, or a line of the nuclide library; ε
as a number or from the efficiency curve at E; the unit), the sentence that
it holds for the chosen line only, the live check with how the factor comes
about and its hints, OK and the config round trip, the status bar.

Offscreen, hermetic config (``conftest.py``); no modal dialog is opened on
the desktop."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P  # noqa: E402
from plotspe.core import nuclides  # noqa: E402
from plotspe.gui_modern import driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

from tests.test_second_x_axis_gui import (  # noqa: E402,F401
    _dialog, _group, _keys, make_win, qapp)
from tests.test_y2_presets import (  # noqa: E402
    A060_KEYS, CS137, CURVE, EPS, IG, T_LIVE, _spe)
from tests.test_second_x_axis import CAL1, CAL2  # noqa: E402

DEFAULTS = P.EXTRA_CONFIG[0]


@pytest.fixture
def files(tmp_path):
    return (_spe(str(tmp_path / "syn1.spe"), 4096, CAL1, T_LIVE),
            _spe(str(tmp_path / "syn2.spe"), 2048, CAL2, T_LIVE, peak=0.6))


def _state(paths, **settings):
    s = dict(DEFAULTS, outputname="out", displayroi=False, roicolor="#ff0000",
             showy2=True)
    s.update(settings)
    rows = [SpectrumRow(file_path=p, color=c)
            for p, c in zip(paths, ("#0000ff", "#00aa00"))]
    return GuiState(rows=rows, settings=s)


def _shown(w):
    """Visible in its dialog (the dialog itself is never shown)."""
    return not w.isHidden()


def _mode(dlg, mode):
    dlg.y2mode.setCurrentIndex(dlg.y2mode.findData(mode))


def test_the_fields_of_the_presets(make_win, files):
    win = make_win(_state(files))
    dlg = _dialog(win)
    group = _group(dlg, "Second y axis")
    for w in (dlg.y2rate_note, dlg.y2activity, dlg.y2igamma, dlg.y2eff,
              dlg.y2unit, dlg.y2nuclide, dlg.y2line_only):
        assert group.isAncestorOf(w)
    assert not _shown(dlg.y2rate_note) and not _shown(dlg.y2activity)
    _mode(dlg, "rate")
    assert _shown(dlg.y2rate_note) and not _shown(dlg.y2activity)
    assert not _shown(dlg.y2linear) and not _shown(dlg.y2formula_row)
    assert _shown(dlg.y2auto) and not dlg.y2r1.isEnabled()  # follows y1
    _mode(dlg, "activity")
    assert _shown(dlg.y2activity) and not _shown(dlg.y2rate_note)
    assert _shown(dlg.y2ig_number) and not _shown(dlg.y2ig_library)
    assert dlg.y2line_only.text() == (
        "Applies only to the chosen line (E, ε and I_γ depend on the energy).")
    assert _keys(dlg.y2igunit) == ["percent", "fraction"]
    assert dlg.y2igunit.itemText(0) == "in %"
    assert _keys(dlg.y2unit) == ["Bq", "kBq", "MBq"]
    assert _keys(dlg.y2effmode) == ["number", "curve"]
    assert dlg.y2eff.isEnabled()
    dlg.y2effmode.setCurrentIndex(1)                # from the curve
    assert not dlg.y2eff.isEnabled()
    dlg.y2igmode.setCurrentIndex(dlg.y2igmode.findData("library"))
    assert _shown(dlg.y2ig_library) and not _shown(dlg.y2ig_number)
    dlg.reject()


def test_the_library_lists_nuclides_and_lines(make_win, files):
    win = make_win(_state(files, y2_mode="activity"))
    dlg = _dialog(win)
    assert dlg.y2nuclide.count() == 0               # not read yet
    dlg.y2igmode.setCurrentIndex(dlg.y2igmode.findData("library"))
    names = _keys(dlg.y2nuclide)
    assert names[0] == "" and "Cs-137" in names and "Co-60" in names
    dlg.y2nuclide.setCurrentIndex(dlg.y2nuclide.findData("Co-60"))
    assert dlg.y2line.count() == len(nuclides.load_nuclides()["Co-60"].lines)
    assert "1332 keV" in dlg.y2line.itemText(1)
    dlg.y2line.setCurrentIndex(1)
    assert dlg._y2_line() == "1332"
    dlg.y2nuclide.setCurrentIndex(dlg.y2nuclide.findData("Cs-137"))
    assert dlg._y2_nuclide() == "Cs-137"
    assert dlg.y2line.currentText() == "662 keV — I_γ 80.1 %"
    dlg.reject()


def test_the_library_lines_name_their_source_and_citation(make_win, files, tmp_path):
    """Each line of the y2 line choice has the source text of the other
    displays as tooltip — with a local database whose decay data come from a
    source that must not be passed on (synthetic, restricted=True): that
    source and the citation the database stores; the closed combo shows the
    chosen line's text."""
    from PySide6.QtCore import Qt
    from tests import nucdb_synthetic as syn
    nuclides.set_database_path(syn.write_database(tmp_path / "local", restricted=True))
    win = make_win(_state(files, y2_mode="activity"))
    dlg = _dialog(win)
    dlg.y2igmode.setCurrentIndex(dlg.y2igmode.findData("library"))
    dlg.y2nuclide.setCurrentIndex(dlg.y2nuclide.findData(syn.RESTRICTED_NUCLIDE))
    citation = "Citation (%s (%s)): %s" % (syn.RESTRICTED, syn.RESTRICTED_REFERENCE,
                                          syn.RESTRICTED_CITATION)
    lines = nuclides.load_nuclides()[syn.RESTRICTED_NUCLIDE].lines
    tips = [dlg.y2line.itemData(i, Qt.ToolTipRole) for i in range(dlg.y2line.count())]
    assert tips == [nuclides.line_source_text(l) for l in lines]
    assert tips[0].startswith("Cs-137 662.000 keV: %s;" % syn.RESTRICTED)
    assert citation in tips[0] and dlg.y2line.toolTip() == tips[dlg.y2line.currentIndex()]
    # another nuclide (no citation stored): its own source, no citation
    dlg.y2nuclide.setCurrentIndex(dlg.y2nuclide.findData("Co-60"))
    dlg.y2line.setCurrentIndex(1)
    assert dlg.y2line.toolTip().startswith("Co-60 1332.000 keV: %s;" % syn.SOURCE)
    assert "Citation" not in dlg.y2line.toolTip()
    dlg.reject()


def test_the_live_check_explains_the_factor(make_win, files):
    win = make_win(_state(files))
    dlg = _dialog(win)
    _mode(dlg, "rate")
    dlg._check_y2()
    assert dlg.y2hint.property("y2_good") is True
    assert "y / 250 s (syn1.spe) = 0.004·y in 1/s" in dlg.y2hint.text()
    _mode(dlg, "activity")
    dlg._check_y2()
    assert dlg.y2hint.property("y2_good") is False  # nothing entered yet
    assert "emission probability I_γ in percent" in dlg.y2hint.text()
    dlg.y2igamma.setText("80")                      # in the dialog's order
    assert dlg._y2_timer.isActive()                 # checked after typing
    dlg._check_y2()
    assert "efficiency ε" in dlg.y2hint.text()
    dlg.y2eff.setText("0,02")
    dlg._check_y2()
    assert dlg.y2hint.property("y2_good") is True
    assert "y / (250 s · ε 0.02 · I_γ 0.8) = 0.25·y in Bq" \
        in dlg.y2hint.text()
    dlg.y2igunit.setCurrentIndex(1)                 # 80 as a fraction
    dlg._check_y2()
    assert dlg.y2hint.property("y2_good") is False
    assert "as a fraction" in dlg.y2hint.text()
    dlg.reject()


def test_the_live_check_says_when_y1_is_a_rate_already(make_win, files):
    win = make_win(_state(files, divliv_var=True))
    dlg = _dialog(win)
    _mode(dlg, "rate")
    dlg._check_y2()
    assert "counts per second already: factor 1" in dlg.y2hint.text()
    dlg.reject()


def test_ok_stores_the_keys_and_the_plot_shows_them(make_win, files,
                                                    monkeypatch):
    win = make_win(_state(files))
    win.state.efficiency = {"curve": CURVE.to_dict()}

    def exec_dialog(dlg):
        _mode(dlg, "activity")
        dlg.y2igmode.setCurrentIndex(dlg.y2igmode.findData("library"))
        dlg.y2nuclide.setCurrentIndex(dlg.y2nuclide.findData("Cs-137"))
        dlg.y2effmode.setCurrentIndex(dlg.y2effmode.findData("curve"))
        dlg.y2unit.setCurrentIndex(dlg.y2unit.findData("kBq"))
        dlg._apply_and_accept()
        return True
    monkeypatch.setattr(win, "_exec_dialog", exec_dialog)
    win._open_settings()
    s = win.state.settings
    assert (s["y2_mode"], s["y2_igamma_mode"], s["y2_nuclide"], s["y2_line"],
            s["y2_eff_mode"], s["y2_activity_unit"]) == (
        "activity", "library", "Cs-137", "662", "curve", "kBq")
    scale, problem = driver.y2_scale(win.state)
    assert problem is None
    assert scale.factor == pytest.approx(
        1 / (T_LIVE * CURVE.eval(CS137) * 0.801 * 1e3), rel=1e-12)
    cmds = driver.build_gp_commands(win.state, "d.csv")
    assert any(c.startswith('set y2label "Activity [kBq]"') for c in cmds)


def test_config_round_trip_and_the_dialog_shows_it(make_win, files):
    values = dict(y2_mode="activity", y2_eff_mode="curve", y2_eff="0,02",
                  y2_energy="500", y2_igamma_mode="library",
                  y2_igamma="0.8", y2_igamma_unit="fraction",
                  y2_nuclide="Co-60", y2_line="1173",
                  y2_activity_unit="MBq")
    state = _state(files, **values)
    _, config2 = state.to_config([], [dict(DEFAULTS)])
    back = GuiState.from_config([], config2)
    for key in A060_KEYS:
        assert back.settings[key] == values[key]
    win = make_win(_state(files, **values))
    dlg = _dialog(win)
    assert dlg.y2effmode.currentData() == "curve"
    assert dlg.y2igmode.currentData() == "library"
    assert dlg.y2igunit.currentData() == "fraction"
    assert dlg.y2unit.currentData() == "MBq"
    assert (dlg.y2eff.text(), dlg.y2energy.text(), dlg.y2igamma.text()) == (
        "0,02", "500", "0.8")
    assert dlg._y2_nuclide() == "Co-60" and dlg._y2_line() == "1173"
    dlg._apply_and_accept()
    for key in A060_KEYS:
        assert win.state.settings[key] == values[key], key


def test_a_stored_line_the_library_lacks_is_kept(make_win, files):
    win = make_win(_state(files, y2_mode="activity", y2_igamma_mode="library",
                          y2_nuclide="Xx-999", y2_line="123.4"))
    dlg = _dialog(win)
    assert "Xx-999" in _keys(dlg.y2nuclide)
    assert dlg._y2_nuclide() == "Xx-999" and dlg._y2_line() == "123.4"
    dlg._check_y2()
    assert dlg.y2hint.property("y2_good") is False
    assert "Xx-999 has no line at 123.4 keV" in dlg.y2hint.text()
    dlg.reject()


def test_status_bar_gives_the_hints(make_win, files):
    win = make_win(_state(files, y2_mode="rate", divliv_var=True))
    win._refresh_preview()
    assert "counts per second already" in win.statusBar().currentMessage()
