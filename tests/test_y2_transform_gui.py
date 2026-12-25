"""GUI of the second y axis as a conversion of y1 (A059): the "Second y
axis" group in Advanced settings — what it shows (own spectra, factor and
offset, formula), the fields of each kind, "Automatic label", the live check
under the fields, the y2 range and log scale greyed out while the axis
follows y1; the y1 | y2 toggles of the spectrum table greyed out with their
own tooltip (the rows keep their setting); the status bar sentence; an old
state without the keys.

Offscreen, hermetic config (``conftest.py``); the preview is a stand-in
picture (real gnuplot runs are in ``test_y2_transform.py``); no modal dialog
is opened on the desktop."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P  # noqa: E402
from plotspe.gui_modern import driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

from tests.test_second_x_axis import CAL1, CAL2, _write_spe  # noqa: E402
from tests.test_second_x_axis_gui import (  # noqa: E402,F401
    _dialog, _group, _keys, make_win, qapp)

DEFAULTS = P.EXTRA_CONFIG[0]
Y2_KEYS = ("y2_mode", "y2_factor", "y2_offset", "y2_formula", "y2label_auto")


@pytest.fixture
def files(tmp_path):
    return (_write_spe(str(tmp_path / "syn1.spe"), 4096, CAL1),
            _write_spe(str(tmp_path / "syn2.spe"), 2048, CAL2, peak=0.6))


def _state(paths, axes=(1, 2), **settings):
    s = dict(DEFAULTS, outputname="out", displayroi=False, roicolor="#ff0000",
             showy2=True)
    s.update(settings)
    rows = [SpectrumRow(file_path=p, color=c, y_axis=a)
            for p, a, c in zip(paths, axes, ("#0000ff", "#00aa00"))]
    return GuiState(rows=rows, settings=s)


def _shown(w):
    """Visible in its dialog (the dialog itself is never shown)."""
    return not w.isHidden()


def test_group_holds_the_conversion(make_win, files):
    win = make_win(_state(files))
    dlg = _dialog(win)
    group = _group(dlg, "Second y axis")
    for w in (dlg.y2mode, dlg.y2factor, dlg.y2offset, dlg.y2formula,
              dlg.y2auto, dlg.y2hint, dlg.y2r1, dlg.logy2, dlg.y2label):
        assert group.isAncestorOf(w)
    assert _keys(dlg.y2mode) == ["spectra", "linear", "formula", "rate",
                                 "activity"]           # A060: the presets
    assert dlg.y2mode.currentData() == "spectra"
    assert dlg.y2formula.placeholderText() == "7*sqrt(y)/sin(y)"
    dlg.reject()


def test_the_fields_of_each_kind(make_win, files):
    win = make_win(_state(files))
    dlg = _dialog(win)
    assert not _shown(dlg.y2linear) and not _shown(dlg.y2formula_row)
    assert not _shown(dlg.y2auto) and not _shown(dlg.y2hint)
    assert dlg.y2r1.isEnabled() and dlg.logy2.isEnabled()
    dlg.y2mode.setCurrentIndex(dlg.y2mode.findData("linear"))
    assert _shown(dlg.y2linear) and not _shown(dlg.y2formula_row)
    assert _shown(dlg.y2auto) and _shown(dlg.y2follows)
    for w in (dlg.y2r1, dlg.y2r2, dlg.logy2, dlg.y2range_label):
        assert not w.isEnabled()                    # follows y1
    assert not dlg.y2label.isEnabled()              # automatic label
    dlg.y2auto.setChecked(False)
    assert dlg.y2label.isEnabled()
    dlg.y2mode.setCurrentIndex(dlg.y2mode.findData("formula"))
    assert _shown(dlg.y2formula_row) and not _shown(dlg.y2linear)
    dlg.y2mode.setCurrentIndex(dlg.y2mode.findData("spectra"))
    assert dlg.y2label.isEnabled() and dlg.y2r1.isEnabled()
    dlg.reject()


def test_the_live_check(make_win, files):
    """Under the fields: why the conversion cannot be drawn (orange) or
    that it can — checked on the y range of the plot as it stands."""
    win = make_win(_state(files))
    dlg = _dialog(win)
    dlg.y2mode.setCurrentIndex(dlg.y2mode.findData("formula"))
    dlg.y2formula.setText("2*x")
    dlg._check_y2()
    assert _shown(dlg.y2hint) and dlg.y2hint.property("y2_good") is False
    assert "the variable is called y" in dlg.y2hint.text()
    assert "d9822b" in dlg.y2hint.styleSheet()
    dlg.y2formula.setText("sqrt(y)")
    assert dlg._y2_timer.isActive()                 # checked after typing
    dlg._check_y2()
    assert dlg.y2hint.property("y2_good") is True
    assert "rises from" in dlg.y2hint.text()
    dlg.y2formula.setText("y^2")
    win.state.set("yrange1", "-100")
    dlg._check_y2()
    assert dlg.y2hint.property("y2_good") is False
    assert "turns" in dlg.y2hint.text()
    win.state.set("yrange1", "")
    dlg.y2formula.setText("log10(y)")
    dlg.logx.setChecked(True)                       # a field of this dialog
    assert dlg._y2_timer.isActive()
    dlg._check_y2()
    assert dlg.y2hint.property("y2_good") is True
    dlg.y2mode.setCurrentIndex(dlg.y2mode.findData("linear"))
    dlg.y2factor.setText("0")
    dlg._check_y2()
    assert dlg.y2hint.property("y2_good") is False
    dlg.y2factor.setText("-2")
    dlg._check_y2()
    assert "falls from" in dlg.y2hint.text()
    dlg.reject()


def test_ok_stores_the_keys_and_greys_the_toggles(make_win, files, monkeypatch):
    """After OK: the keys are in the settings, the table's y1 | y2
    toggles are greyed out with their own tooltip, the rows keep y2; back
    to own spectra the toggles work again."""
    win = make_win(_state(files))
    button = win.table.axis_button(1)
    assert button.isEnabled() and button.isChecked()
    tip = button.toolTip()

    def run(mode, **fields):
        def exec_dialog(dlg):
            dlg.y2mode.setCurrentIndex(dlg.y2mode.findData(mode))
            for name, text in fields.items():
                getattr(dlg, name).setText(text)
            dlg._apply_and_accept()
            return True
        monkeypatch.setattr(win, "_exec_dialog", exec_dialog)
        win._open_settings()

    run("linear", y2factor="0,5", y2offset="3")
    s = win.state.settings
    assert (s["y2_mode"], s["y2_factor"], s["y2_offset"]) == ("linear", "0,5", "3")
    assert s["y2label_auto"] is True
    button = win.table.axis_button(1)
    assert not button.isEnabled()
    assert "conversion" in button.toolTip() and button.toolTip() != tip
    assert [r.y_axis for r in win.state.rows] == [1, 2]
    cmds = driver.build_gp_commands(win.state, "d.csv")
    assert not any("axes x1y2" in c for c in cmds)
    assert 'set y2label "0.5·y + 3" textcolor rgb "#000000"' in cmds
    run("formula", y2formula="sqrt(y)")
    assert win.state.settings["y2_formula"] == "sqrt(y)"
    run("spectra")
    button = win.table.axis_button(1)
    assert button.isEnabled() and button.toolTip() == tip and button.isChecked()
    assert "axes x1y2" in driver.build_gp_commands(win.state, "d.csv")[-1]


def test_a_rebuilt_table_keeps_the_toggles_greyed(make_win, files):
    win = make_win(_state(files, y2_mode="formula", y2_formula="sqrt(y)"))
    assert not win.table.axis_button(0).isEnabled()
    win.table.reload()
    assert not win.table.axis_button(1).isEnabled()


def test_status_bar_says_it(make_win, files):
    win = make_win(_state(files, y2_mode="formula", y2_formula="2*x"))
    win._refresh_preview()
    message = win.statusBar().currentMessage()
    assert "Second y axis not drawn" in message
    assert "drawn on y1" in message
    win.state.set("y2_formula", "sqrt(y)")
    win._refresh_preview()
    message = win.statusBar().currentMessage()
    assert "not drawn" not in message and "drawn on y1" in message
    win.state.set("y2_mode", "spectra")
    win._refresh_preview()
    assert "y1" not in win.statusBar().currentMessage()


def test_config_round_trip_and_an_old_state(make_win, files):
    state = _state(files, y2_mode="formula", y2_formula="7*sqrt(y)/sin(y)",
                   y2label_auto=False)
    _, config2 = state.to_config([], [dict(DEFAULTS)])
    back = GuiState.from_config([], config2)
    for key in Y2_KEYS:
        assert back.settings[key] == state.settings[key]
    win = make_win(_state(files))
    for key in Y2_KEYS:
        win.state.settings.pop(key)
    dlg = _dialog(win)
    assert dlg.y2mode.currentData() == "spectra"
    assert dlg.y2factor.text() == "1" and dlg.y2offset.text() == "0"
    assert dlg.y2auto.isChecked() and dlg.y2formula.text() == ""
    dlg.reject()
    win.state.set("y2_mode", "Umrechnung")          # unknown: own spectra
    dlg = _dialog(win)
    assert dlg.y2mode.currentData() == "spectra"
    dlg.reject()
    assert win.table.axis_button(0).isEnabled()


def test_group_does_not_widen_the_dialog(make_win, files):
    from PySide6.QtWidgets import QGroupBox
    win = make_win(_state(files, y2_mode="formula"))
    dlg = _dialog(win)
    widths = {g.title(): g.minimumSizeHint().width()
              for g in dlg.findChildren(QGroupBox)}
    tab = dlg._scrolls["Axes"]
    margins = tab.widget().layout().contentsMargins()
    need = widths["Second y axis"] + margins.left() + margins.right()
    assert need <= dlg.width() - 40, (need, dlg.width())
    dlg.reject()
