"""GUI of the second x axis (A006): the "Second x axis" group in Advanced
settings — unit (the list follows the x1 axis of the main window),
"Automatic label", ticks, and the label/colour/visibility that moved there;
a hint instead of meaningless values when the first spectrum has no
calibration (in the dialog and in the status bar); the group does not make
the dialog wider.

Offscreen, hermetic config (``conftest.py``); the application style sheet is
left untouched (``theme_qss`` patched as in ``test_inputs``); no modal
dialog is opened on the desktop."""
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P  # noqa: E402
from plotspe.gui_modern import driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

from tests.test_second_x_axis import CAL1, _write_spe  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_win(qapp, monkeypatch, tmp_path):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QMessageBox
    from plotspe.gui_modern import app as app_module, plotting

    def forbidden(*args, **kwargs):
        raise AssertionError("a modal dialog was opened")

    for name in ("warning", "critical", "information", "question", "about"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(forbidden))
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    # the preview itself is tested with real gnuplot in test_second_x_axis
    png = str(tmp_path / "preview.png")
    img = QImage(4, 4, QImage.Format_RGB32)
    img.fill(0)
    img.save(png)
    monkeypatch.setattr(plotting, "render_preview_png", lambda state, **k: png)
    monkeypatch.setattr(plotting, "last_preview_map", lambda: None)
    made = []

    def make(state):
        win = app_module.ModernWindow(state)
        made.append(win)
        return win

    yield make
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


@pytest.fixture
def files(tmp_path):
    cal = _write_spe(str(tmp_path / "syn1.spe"), 4096, CAL1)
    mini = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), mini)
    return cal, mini


def _state(path, **settings):
    s = dict(DEFAULTS, outputname="out", displayroi=False, roicolor="#ff0000")
    s.update(settings)
    return GuiState(rows=[SpectrumRow(file_path=path, color="#0000ff")],
                    settings=s)


def _group(dlg, title):
    from PySide6.QtWidgets import QGroupBox
    return next(g for g in dlg.findChildren(QGroupBox) if g.title() == title)


def _dialog(win):
    from plotspe.gui_modern.widgets import AdvancedSettingsDialog
    return AdvancedSettingsDialog(win.state, win)


def _keys(combo):
    return [combo.itemData(i) for i in range(combo.count())]


def test_group_holds_the_x2_settings(make_win, files):
    win = make_win(_state(files[0]))
    dlg = _dialog(win)
    group = _group(dlg, "Second x axis")
    for w in (dlg.x2unit, dlg.x2auto, dlg.x2tics, dlg.showx2, dlg.x2label,
              dlg.x2color):
        assert group.isAncestorOf(w)
    old = _group(dlg, "Axes labels, visibility && colours")
    assert not old.isAncestorOf(dlg.showx2) and not old.isAncestorOf(dlg.x2label)
    assert old.isAncestorOf(dlg.showx1)
    dlg.reject()


def test_group_edits_the_settings(make_win, files):
    win = make_win(_state(files[0], showx2=False))
    dlg = _dialog(win)
    assert dlg.x2unit.currentData() == "off"
    assert dlg.x2auto.isChecked() and dlg.x2tics.isChecked()
    dlg.x2unit.setCurrentIndex(dlg.x2unit.findData("nm"))
    dlg.showx2.setChecked(True)
    dlg._apply_and_accept()
    s = win.state.settings
    assert (s["x2_unit"], s["x2label_auto"], s["x2tics"], s["showx2"]) == (
        "nm", True, True, True)
    cmds = driver.build_gp_commands(win.state, "d.csv")
    assert 'set x2label "Wavelength [nm]" textcolor rgb "#000000"' in cmds
    assert any(c.startswith("set x2tics nomirror (") for c in cmds)
    # own label, ticks off
    dlg = _dialog(win)
    assert dlg.x2unit.currentData() == "nm"
    dlg.x2auto.setChecked(False)
    dlg.x2label.setText("λ")
    dlg.x2tics.setChecked(False)
    dlg._apply_and_accept()
    cmds = driver.build_gp_commands(win.state, "d.csv")
    assert 'set x2label "λ" textcolor rgb "#000000"' in cmds
    assert "unset x2tics" in cmds


def test_unit_list_follows_the_x1_axis(make_win, files):
    from plotspe.core.units import units_for
    win = make_win(_state(files[0], plotway="Single plot energy"))
    dlg = _dialog(win)
    assert _keys(dlg.x2unit) == ["off"] + units_for(False)
    assert "channels" in _keys(dlg.x2unit)
    dlg.reject()
    win.state.set("plotway", "Multiple plots channels")
    dlg = _dialog(win)
    assert _keys(dlg.x2unit) == ["off"] + units_for(True)
    assert "channels" not in _keys(dlg.x2unit)
    dlg.reject()
    # a stored "channels" on a channel plot stays selectable, marked
    win.state.set("x2_unit", "channels")
    dlg = _dialog(win)
    assert dlg.x2unit.currentData() == "channels"
    assert "energy plots only" in dlg.x2unit.currentText()
    dlg._apply_and_accept()
    assert win.state.settings["x2_unit"] == "channels"


def test_label_text_only_matters_without_automatic_label(make_win, files):
    win = make_win(_state(files[0]))
    dlg = _dialog(win)
    assert dlg.x2label.isEnabled()                       # off: plain label
    dlg.x2unit.setCurrentIndex(dlg.x2unit.findData("pm"))
    assert not dlg.x2label.isEnabled()                   # automatic label
    dlg.x2auto.setChecked(False)
    assert dlg.x2label.isEnabled()
    dlg.reject()


def test_hint_without_calibration(make_win, files):
    cal, mini = files
    win = make_win(_state(mini))
    dlg = _dialog(win)
    dlg.x2unit.setCurrentIndex(dlg.x2unit.findData("pm"))
    assert dlg.x2hint.isHidden()                         # energies need none
    dlg.x2unit.setCurrentIndex(dlg.x2unit.findData("channels"))
    assert not dlg.x2hint.isHidden()
    assert "no energy calibration" in dlg.x2hint.text()
    dlg.reject()
    win2 = make_win(_state(cal))
    dlg = _dialog(win2)
    dlg.x2unit.setCurrentIndex(dlg.x2unit.findData("channels"))
    assert dlg.x2hint.isHidden()
    dlg.reject()


def test_status_bar_says_why_the_axis_is_missing(make_win, files):
    win = make_win(_state(files[1], x2_unit="channels"))
    win._refresh_preview()
    assert "no energy calibration" in win.statusBar().currentMessage()
    win.state.set("x2_unit", "pm")
    win._refresh_preview()
    assert "calibration" not in win.statusBar().currentMessage()


def test_old_state_opens_with_the_defaults(make_win, files):
    win = make_win(_state(files[0]))
    for key in ("x2_unit", "x2tics", "x2label_auto"):
        win.state.settings.pop(key)
    dlg = _dialog(win)
    assert dlg.x2unit.currentData() == "off"
    assert dlg.x2auto.isChecked() and dlg.x2tics.isChecked()
    dlg.reject()
    # an unknown stored unit opens as Off
    win.state.set("x2_unit", "Lichtjahre")
    dlg = _dialog(win)
    assert dlg.x2unit.currentData() == "off"
    dlg.reject()


def test_group_does_not_widen_the_dialog(make_win, files):
    """The new group must not make the dialog scroll sideways (A010 point
    22). A027: the dialog has tabs now and its groups are narrower than the
    old one-column "Graph" group (738 px), so the second x axis group is the
    widest one — measured against the dialog's start width instead of the
    other groups: it fits without a horizontal scroll bar."""
    from PySide6.QtWidgets import QGroupBox
    win = make_win(_state(files[0], x2_unit="channels"))
    dlg = _dialog(win)
    widths = {g.title(): g.minimumSizeHint().width()
              for g in dlg.findChildren(QGroupBox)}
    tab = dlg._scrolls["Axes"]
    margins = tab.widget().layout().contentsMargins()
    need = widths["Second x axis"] + margins.left() + margins.right()
    assert need <= 738, widths                      # not wider than before
    assert need <= dlg.width() - 40, (need, dlg.width())
    dlg.reject()


def test_label_field_is_editable_whenever_its_text_is_shown(make_win, files):
    """A stored "Channels" on a channel plot and a unit
    without the calibration it needs draw no unit axis — the X2 label text
    is shown, so the field can be edited."""
    cal, mini = files
    win = make_win(_state(cal, plotway="Single plot channels", x2_unit="channels"))
    dlg = _dialog(win)
    assert dlg.x2unit.currentData() == "channels" and dlg.x2auto.isChecked()
    assert dlg.x2label.isEnabled()
    dlg.x2unit.setCurrentIndex(dlg.x2unit.findData("pm"))   # calibrated: axis
    assert not dlg.x2label.isEnabled()
    dlg.reject()
    win2 = make_win(_state(mini, x2_unit="channels"))         # no calibration
    dlg = _dialog(win2)
    assert dlg.x2label.isEnabled()
    dlg.reject()
