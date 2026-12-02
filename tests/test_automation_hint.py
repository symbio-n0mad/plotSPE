"""Automation at start (A009, user wish 7; A027).

Before A027 a dropdown "Automation" sat in the main window and a one-time
note explained, when the USER picked a mode, how automation is used. A027
moved the choice into its own dialog, *Settings > Automation at start…*: it
always shows that explanation for the chosen mode, next to the files the
automation writes (name, Auto plot output). The window keeps only a discreet
status-bar note while a mode is set (tooltip: the explanation; a click opens
the dialog) — never a dialog of its own when a config, a session or the
program start sets the mode.

The texts are tested as before; the config marker of the former note
(``ui.automation_hint_shown``) is no longer read since A033 (its reader was
used only by these tests) but stays untouched in an older file.

Offscreen, hermetic config (``conftest.py``), no modal dialog; the
application style sheet is left untouched (``theme_qss`` patched as in
``test_inputs.track``)."""
import json
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P  # noqa: E402
from plotspe.gui_modern import config_bridge  # noqa: E402
from plotspe.gui_modern.state import (  # noqa: E402
    AUTOMATION_MODES, NO_AUTOMATION, GuiState, SpectrumRow, automation_hint)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINI = os.path.join(REPO, "tests", "fixtures", "mini.spe")
DEFAULTS = P.EXTRA_CONFIG[0]
FLAG = "automation_hint_shown"    # the marker of the former note (A009)


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def no_dialogs(monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

    def forbidden(*args, **kwargs):
        raise AssertionError("a modal dialog was opened")

    for name in ("warning", "critical", "information", "question", "about"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(forbidden))
    for name in ("getText", "getItem"):
        monkeypatch.setattr(QInputDialog, name, staticmethod(forbidden))
    for name in ("getOpenFileName", "getOpenFileNames", "getSaveFileName"):
        monkeypatch.setattr(QFileDialog, name, staticmethod(forbidden))


@pytest.fixture
def track(qapp, no_dialogs, monkeypatch):
    from PySide6.QtCore import QEvent
    from plotspe.gui_modern import app as app_module
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    made = []

    def _track(win):
        win._preview_timer.stop()
        made.append(win)
        return win

    yield _track
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


@pytest.fixture
def make_win(track):
    def make(state=None, show=True):
        from plotspe.gui_modern.app import ModernWindow
        if state is None:
            state = GuiState(rows=[], settings=dict(DEFAULTS))
        win = track(ModernWindow(state))
        if show:  # offscreen: nothing appears on a desktop
            win.show()
            _settle()
        return win
    return make


def _settle():
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()


def _wait_until(condition, timeout=3.0):
    """Let the event loop run (short steps) until *condition* holds."""
    from PySide6.QtTest import QTest
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            return False
        QTest.qWait(10)
    return True


def _choose(win, mode, target=None, name=None):
    """Settings > Automation at start…: pick *mode* (and the Auto plot
    output / file name) and press OK — the dialog runs through the window's
    _exec_dialog, here without a modal loop."""
    def run(dlg):
        dlg.mode.setCurrentText(mode)
        if target is not None:
            dlg.target.setCurrentIndex(dlg.target.findData(target))
        if name is not None:
            dlg.outputname.setText(name)
        dlg._apply_and_accept()
        return True
    win._exec_dialog = run
    win._actions["automation"].trigger()
    _settle()


def _stored():
    with open(P.CONFIG_FILE, encoding="utf-8") as f:
        return json.load(f)


def _put(data):
    with open(P.CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _config_with(mode="No automation", ui=None):
    data = {"config1": [], "config2": [dict(DEFAULTS, automation_var=mode)]}
    if ui is not None:
        data["ui"] = ui
    return data


def _status(win):
    """(visible, text, tooltip) of the status-bar note."""
    s = win.automation_status
    return s.isVisible(), s.text(), s.toolTip()


# --------------------------------------------------------------- the text
def test_the_text_explains_the_real_workflow_for_each_mode():
    for mode in AUTOMATION_MODES[1:]:
        text = automation_hint(mode)
        assert '"%s"' % mode in text
        assert "Close plotSPE first" in text and "saved" in text
        assert "without files" in text and "opens as usual" in text
        assert "program icon" in text
    chn = automation_hint("Auto chn-to-spe")      # A024: runs as the switch
    assert ".chn a .spe" in chn and ".spe gets a .chn next to it" in chn
    plot = automation_hint("Auto plot")
    assert "started with spectrum files" in plot
    assert ".spe or .chn" in plot and ".json" in plot
    general = automation_hint(NO_AUTOMATION)
    assert ".spe or .chn" in general and ".json" in general
    assert "close plotSPE" in general and "opens as usual" in general


def test_the_help_explains_chn_json_and_the_note():
    # A032: the user guide replaces the multilingual help texts
    guide = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "docs", "user-guide.md")
    with open(guide, encoding="utf-8") as f:
        text = f.read()
    assert "Auto chn-to-spe" in text and ".chn" in text
    assert ".json" in text
    assert "tooltip" in text.lower()       # the note and its tooltip


# ------------------------------------------------------------- the dialog
def test_the_dialog_explains_the_chosen_mode(qapp):
    from plotspe.gui_modern.widgets import AutomationDialog
    dlg = AutomationDialog(GuiState(rows=[], settings=dict(DEFAULTS)))
    assert dlg.explanation.text() == automation_hint(NO_AUTOMATION)
    for mode in AUTOMATION_MODES:
        dlg.mode.setCurrentText(mode)
        assert dlg.explanation.text() == automation_hint(mode)
    dlg.deleteLater()


def test_ok_writes_mode_name_and_auto_plot_output_cancel_keeps(qapp):
    from plotspe.gui_modern.widgets import AutomationDialog
    state = GuiState(rows=[], settings=dict(DEFAULTS, outputradio="png",
                                            outputname="vorher"))
    dlg = AutomationDialog(state)
    assert dlg.target.currentData() == "png"
    assert dlg.outputname.text() == "vorher"
    dlg.mode.setCurrentText("Auto plot")
    dlg.target.setCurrentIndex(dlg.target.findData("pdf"))
    dlg.outputname.setText("nachher")
    dlg.reject()
    assert (state.get("automation_var"), state.get("outputradio"),
            state.get("outputname")) == (NO_AUTOMATION, "png", "vorher")
    dlg._apply_and_accept()
    assert (state.get("automation_var"), state.get("outputradio"),
            state.get("outputname")) == ("Auto plot", "pdf", "nachher")
    dlg.deleteLater()


def test_the_menu_entry_sets_it_and_the_status_follows(make_win):
    win = make_win()
    assert _status(win)[0] is False                 # nothing set: no note
    _choose(win, "Auto ROI count", target="pdf", name="Bericht")
    visible, text, tip = _status(win)
    assert visible and "Auto ROI count" in text
    assert tip == automation_hint("Auto ROI count")
    assert win.state.get("automation_var") == "Auto ROI count"
    assert (win.state.get("outputradio"), win.state.get("outputname")) == (
        "pdf", "Bericht")
    _choose(win, NO_AUTOMATION)                     # back: the note goes
    assert _status(win)[0] is False


def test_a_click_on_the_status_opens_the_dialog(make_win):
    win = make_win(GuiState(rows=[], settings=dict(
        DEFAULTS, automation_var="Auto add")))
    opened = []
    win._exec_dialog = lambda dlg: opened.append(dlg.mode.currentText())
    win.automation_status.click()
    assert opened == ["Auto add"]


# ------------------------------------- set by the program: shown, not asked
def _no_automation_dialog(monkeypatch):
    from plotspe.gui_modern.widgets import AutomationDialog

    def forbidden(*a, **k):
        raise AssertionError("the automation dialog was opened")
    monkeypatch.setattr(AutomationDialog, "exec", forbidden)


def test_sync_from_state_shows_the_status_only(make_win, monkeypatch):
    _no_automation_dialog(monkeypatch)
    win = make_win()
    win.state.settings["automation_var"] = "Auto plot"
    win._sync_widgets_from_state()
    _settle()
    assert _status(win)[:2] == (True, "Automation at start: Auto plot")


def test_a_start_with_a_stored_mode_shows_the_status(qapp, track, monkeypatch):
    from plotspe.gui_modern import app as app_module
    _no_automation_dialog(monkeypatch)
    _put(_config_with("Auto ROI count"))
    win = track(app_module.build_app([]))
    win.show()
    _settle()
    assert win.state.get("automation_var") == "Auto ROI count"
    assert _status(win)[0] and "Auto ROI count" in _status(win)[1]
    assert FLAG not in _stored().get("ui", {})


def test_a_configuration_given_at_the_start_shows_the_status(qapp, track,
                                                             tmp_path,
                                                             monkeypatch):
    from plotspe.gui_modern import app as app_module
    _no_automation_dialog(monkeypatch)
    template = str(tmp_path / "batch.json")
    with open(template, "w", encoding="utf-8") as f:
        json.dump(_config_with("Auto to xlsx"), f)
    win = track(app_module.build_app([template, MINI]))
    win.show()
    _settle()
    assert win.state.get("automation_var") == "Auto to xlsx"
    assert "Auto to xlsx" in _status(win)[1]


def test_loading_a_configuration_or_a_session_updates_the_status(
        make_win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    _no_automation_dialog(monkeypatch)
    win = make_win()
    template = str(tmp_path / "vorlage.json")
    with open(template, "w", encoding="utf-8") as f:
        json.dump(_config_with("Auto metadata export"), f)
    win._open_inputs(configs=[template])
    _settle()
    assert win.state.get("automation_var") == "Auto metadata export"
    assert "Auto metadata export" in _status(win)[1]

    config_bridge.save_session("s", GuiState(
        rows=[SpectrumRow(file_path=MINI)],
        settings=dict(DEFAULTS, automation_var=NO_AUTOMATION)))
    monkeypatch.setattr(QInputDialog, "getItem",
                        staticmethod(lambda *a, **k: ("s", True)))
    win._load_session()
    _settle()
    assert win.state.get("automation_var") == NO_AUTOMATION
    assert _status(win)[0] is False


# --------------------------------------------------- placement, no layout
def test_the_status_neither_widens_nor_moves_the_window(make_win):
    win = make_win()
    min_before = win.minimumSizeHint()
    save_before = _local_rect(win, win.save_plot_btn)
    _choose(win, "Auto subtract (energy-aligned, neg. allowed)")
    assert _status(win)[0]
    assert win.minimumSizeHint().width() <= min_before.width()
    assert _local_rect(win, win.save_plot_btn) == save_before


def _local_rect(win, widget):
    from PySide6.QtCore import QPoint, QRect
    return QRect(widget.mapTo(win, QPoint(0, 0)), widget.size())


# ------------------------------------------------- config: hardening, keys
@pytest.mark.parametrize("ui", [
    {FLAG: "kaputt"}, {FLAG: []}, {FLAG: {}}, {FLAG: None}, {FLAG: 2},
    {FLAG: "false"}, [], "kein Objekt", 7, None,
])
def test_an_unusable_marker_counts_as_not_shown_and_never_breaks(make_win,
                                                                 ui):
    """A marker of the former note (A009) in an older file, usable or not,
    breaks neither the start nor the dialog, and nothing writes it."""
    data = _config_with()
    data["ui"] = ui
    _put(data)
    win = make_win()
    _choose(win, "Auto plot")
    assert _status(win)[0]
    assert _stored().get("ui") == ui


def test_an_older_config_saves_back_unchanged(make_win):
    """Load -> window -> save: the same content; choosing an automation in
    the dialog adds no marker any more (A027: no one-time note)."""
    state = GuiState(rows=[SpectrumRow(file_path=MINI)],
                     settings=dict(DEFAULTS, automation_var="Auto add"))
    config_bridge.save_state(state)
    config_bridge.set_ui_prefs(dark=False, geometry=[1, 2, 3, 4])
    before = _stored()
    assert FLAG not in before["ui"]
    config_bridge.save_state(config_bridge.load_state())
    assert _stored() == before
    win = make_win(config_bridge.load_state())
    _choose(win, "Auto plot")
    win._on_change()
    config_bridge.save_state(win.state)
    after = _stored()
    assert FLAG not in after["ui"]
    assert after["config2"][0]["automation_var"] == "Auto plot"


def test_templates_and_sessions_do_not_carry_the_marker(tmp_path):
    config_bridge.set_ui_prefs(**{FLAG: True})        # an older file's marker
    state = GuiState(rows=[], settings=dict(DEFAULTS, automation_var="Auto plot"))
    path = str(tmp_path / "vorlage.json")
    config_bridge.export_config(path, state)
    with open(path, encoding="utf-8") as f:
        assert FLAG not in f.read()
    config_bridge.save_session("s", state)
    assert FLAG not in json.dumps(_stored()["sessions"])


def test_applying_a_template_neither_sets_nor_clears_the_marker(tmp_path):
    marked = str(tmp_path / "marked.json")
    data = _config_with("Auto plot", ui={FLAG: True})
    with open(marked, "w", encoding="utf-8") as f:
        json.dump(data, f)
    _put(_config_with())
    config_bridge.apply_config_file(marked)
    assert config_bridge.get_ui_pref(FLAG) is None

    unmarked = str(tmp_path / "unmarked.json")
    with open(unmarked, "w", encoding="utf-8") as f:
        json.dump(_config_with("Auto add", ui={FLAG: False}), f)
    config_bridge.set_ui_prefs(**{FLAG: True})
    config_bridge.apply_config_file(unmarked)
    assert config_bridge.get_ui_pref(FLAG) is True


