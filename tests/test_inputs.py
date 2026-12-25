"""Files handed to the program: spectra and ``.json`` configurations (A002).

Every way in — drop on the window, drop on the spectrum table, the "Add
spectrum…" dialog, File > Load configuration…, the command line at program
start, the headless automation — recognises the file by its extension without
regard to letter case and treats it the same: a configuration is applied (the
state before is kept as ``plotConfig.previous.json``), spectra become rows.

All config files live in the hermetic per-test folder (``conftest.py``); no
window is shown (offscreen)."""
import itertools
import json
import os
import shutil
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe.core import configfile, filetypes
from plotspe.gui_modern import config_bridge
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINI = os.path.join(REPO, "tests", "fixtures", "mini.spe")
MINI2 = os.path.join(REPO, "tests", "fixtures", "mini2.spe")
DEFAULTS = P.EXTRA_CONFIG[0]


def _spellings(extension):
    return ["".join(c) for c in itertools.product(
        *[(ch.lower(), ch.upper()) if ch.isalpha() else (ch,) for ch in extension])]


SPECTRUM_SPELLINGS = (_spellings(".spe") + _spellings(".sep")      # 24
                      + _spellings(".chn"))
CONFIG_SPELLINGS = _spellings(".json")                             # 16


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def no_dialogs(monkeypatch):
    """Any modal dialog would hang an offscreen test — and a drop must not
    open one anyway. Every attempt is an error."""
    from PySide6.QtWidgets import QMessageBox, QInputDialog, QFileDialog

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
    """Register windows for cleanup: timer stopped, window closed and deleted.

    ``build_app`` also sets the APPLICATION style sheet (the theme). That is
    global: it would stay set for every test file that runs after this one —
    other conditions for them, and every window slower to build. The theme
    is irrelevant here, so ``build_app`` gets the style sheet that is already
    in place and leaves the application as it found it."""
    from PySide6.QtCore import QEvent
    from plotspe.gui_modern import app as app_module
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    made = []

    def _track(win):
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
    def make(state=None):
        from plotspe.gui_modern.app import ModernWindow
        if state is None:
            state = GuiState(rows=[], settings=dict(DEFAULTS))
        return track(ModernWindow(state))
    return make


@pytest.fixture
def writes(monkeypatch):
    """Paths written through the one atomic writer, in order."""
    written, real = [], configfile.write_json_atomic

    def counting(path, data, indent=4):
        written.append(path)
        return real(path, data, indent=indent)

    monkeypatch.setattr(configfile, "write_json_atomic", counting)
    return written


class _FakeDrop:
    """Minimal stand-in for a QDropEvent carrying a QMimeData."""

    def __init__(self, paths, kind=None):
        from PySide6.QtCore import QEvent, QMimeData, QUrl
        self._mime = QMimeData()
        self._mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
        self._kind = QEvent.Drop if kind is None else kind
        self.accepted = False
        self.ignored = False

    def type(self):
        return self._kind

    def mimeData(self):
        return self._mime

    def acceptProposedAction(self):
        self.accepted = True

    def ignore(self):
        self.ignored = True


def _drop(win, paths, on="window"):
    """Drop *paths* on the window or on the spectrum table's viewport (the
    table swallows external drags itself, so that route is an event filter)."""
    ev = _FakeDrop(paths)
    if on == "window":
        win.dropEvent(ev)
    else:
        assert win.eventFilter(win._table_viewport, ev) is True
    return ev


def _row_paths(win):
    win._commit_state()
    shown = [win.table.table.cellWidget(r, 1).path()
             for r in range(win.table.table.rowCount())]
    assert shown == [r.file_path for r in win.state.rows]
    return shown


def _qt_spelling(path):
    """The spelling Qt hands out for a dropped or picked file: forward
    slashes, also on Windows."""
    return os.path.abspath(path).replace("\\", "/")


def _template_state():
    """The working state a template is made from: every part is filled."""
    state = GuiState(
        rows=[SpectrumRow(file_path=MINI2, color="#123456", line_style="dotted",
                          label="aus Vorlage")],
        settings=dict(DEFAULTS, xlabel="Kanal aus Vorlage", ylabel="Rate",
                      xrange1="1", xrange2="9", gridcheck=True, logcheck=True,
                      displayroi=True, plotstyle="Steps",
                      plotway="Multiple plots channels", outputname="AusVorlage",
                      outputradio="png", automation_var="Auto ROI count",
                      title_var="Titel aus Vorlage ä", key_placement="top left in",
                      roicolor="#00ff00", eff_var="2"))
    state.add_user_roi(MINI2, 6, 7)
    state.set_energy_cal(MINI2, [1.0, 0.5, 0.0])
    state.set_cal_points(MINI2, [{"channel": 3.0, "channel_sigma": None,
                                  "energy_kev": 2.5, "energy_sigma": None,
                                  "label": "Linie"}])
    state.efficiency = {"mode": "scalar", "curve": None,
                        "points": [{"energy_kev": 100.0, "efficiency": 0.1}]}
    return state


def _template(folder, name="vorlage.json", state=None):
    os.makedirs(str(folder), exist_ok=True)
    path = os.path.join(str(folder), name)
    config_bridge.export_config(path, state or _template_state())
    return path


def _same_state(got, want):
    assert got.rows == want.rows
    assert got.settings == want.settings
    assert got.user_rois == want.user_rois
    assert got.energy_cal == want.energy_cal
    assert got.energy_cal_points == want.energy_cal_points
    assert got.efficiency == want.efficiency


def _other_state():
    """A working state that differs from the template's in every part."""
    state = GuiState(rows=[SpectrumRow(file_path=MINI, label="vorher")],
                     settings=dict(DEFAULTS, xlabel="vorher"))
    state.add_user_roi(MINI, 1, 2)
    state.set_energy_cal(MINI, [0.0, 2.0, 0.0])
    return state


def _config_folder():
    return os.path.dirname(config_bridge.config_path())


# =========================================================================== #
# 1. extensions without regard to letter case — on every route
# =========================================================================== #
@pytest.mark.parametrize("on", ["window", "table"])
def test_drop_accepts_every_spelling_of_the_spectrum_extensions(make_win, on):
    win = make_win()
    paths = ["/daten/Meß reihe ä/s%d%s" % (i, ext)
             for i, ext in enumerate(SPECTRUM_SPELLINGS)]
    paths = [_qt_spelling(p) for p in paths]
    ev = _drop(win, paths + [_qt_spelling("/daten/notiz.txt"),
                             _qt_spelling("/daten/x.Spe-hdtv.spc")], on)
    assert ev.accepted and not ev.ignored
    assert _row_paths(win) == [os.path.normpath(p) for p in paths]


@pytest.mark.parametrize("on", ["window", "table"])
def test_drag_is_accepted_for_spectra_and_configs_only(make_win, on):
    from PySide6.QtCore import QEvent
    win = make_win()

    def enters(paths):
        ev = _FakeDrop(paths, QEvent.DragEnter)
        if on == "window":
            win.dragEnterEvent(ev)
        else:
            assert win.eventFilter(win._table_viewport, ev) is True
        return ev.accepted and not ev.ignored

    for ext in SPECTRUM_SPELLINGS + CONFIG_SPELLINGS:
        assert enters([_qt_spelling("/d/a" + ext)]), ext
    assert enters([_qt_spelling("/d/a.txt"), _qt_spelling("/d/b.JSON")])
    assert not enters([_qt_spelling("/d/a.txt")])
    assert not enters([_qt_spelling("/d/x.Spe-hdtv.spc")])


def test_path_cell_marks_no_spectrum_spelling_red(qapp):
    from plotspe.gui_modern.widgets import _FilePathCell
    for stem in ("a", "C:/Daten ä/Probe 1", r"C:\Daten ä\Probe 1", "rel/unter ordner/x"):
        for ext in SPECTRUM_SPELLINGS:
            cell = _FilePathCell(stem + ext)
            assert cell._label.property("invalid") == "false", stem + ext
    for other in ("a.txt", "a.json", "a.JSON", "x.Spe-hdtv.spc", "a.spe.bak"):
        assert _FilePathCell(other)._label.property("invalid") == "true", other
    assert _FilePathCell("")._label.property("invalid") == "false"


def test_file_dialogs_show_every_spelling(make_win, monkeypatch):
    """The dialog filters come from filetypes.dialog_filter: where dialogs
    are case-sensitive (Linux) every spelling is listed, so RA226.SPE is
    not hidden; "Add spectrum…" also offers .json, the row picker does not."""
    from PySide6.QtWidgets import QFileDialog
    win = make_win()
    win.table.add_row(SpectrumRow(file_path=MINI))
    seen = {}

    def fake_open(parent, title, start, flt, **kwargs):  # A012: options=
        seen["filter"] = flt
        return [], ""

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(fake_open))
    for platform in ("linux", "win32", "darwin"):
        monkeypatch.setattr(filetypes.sys, "platform", platform)
        win._add_spectra_dialog()
        assert seen["filter"] == filetypes.dialog_filter(platform,
                                                          text_spectra=True)
        # A045: "Text spectra" between the spectra and "All files"
        first, text, second = seen["filter"].split(";;")
        assert text.startswith("Text spectra (*.spc ")
        assert second == "All files (*)"
        if platform == "linux":
            for must in ("*.SPE", "*.Spe", "*.sPe", "*.spe", "*.SEP", "*.CHN",
                         "*.Chn", "*.chn", "*.JSON", "*.Json", "*.json"):
                assert must in first.split("(")[1].rstrip(")").split(" "), must
        else:
            assert "*.spe *.sep *.chn *.json" in first

        win.table._pick_file(win.table.table.cellWidget(0, 1))
        assert seen["filter"] == filetypes.dialog_filter(
            platform, kinds=("spectrum",), text_spectra=True)
        assert "json" not in seen["filter"].lower()
        if platform == "linux":
            assert "*.SPE" in seen["filter"] and "*.sEp" in seen["filter"]


def test_command_line_takes_every_spelling(track, monkeypatch, tmp_path):
    from plotspe.gui_modern.app import build_app
    monkeypatch.chdir(tmp_path)
    args = ["s%d%s" % (i, ext) for i, ext in enumerate(SPECTRUM_SPELLINGS)]
    win = track(build_app(args + ["notiz.txt", "x.Spe-hdtv.spc", "--option"]))
    assert _row_paths(win) == args


def test_automation_takes_every_spelling(monkeypatch):
    from plotspe import automation
    args = ["s%d%s" % (i, ext) for i, ext in enumerate(SPECTRUM_SPELLINGS)]
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", "notiz.txt"] + args)
    assert [r.file_path for r in automation._state_from_args().rows] == args
    P.save_config([], [dict(DEFAULTS, automation_var="Auto add")])
    for ext in SPECTRUM_SPELLINGS:
        monkeypatch.setattr(sys, "argv", ["plotSPE.py", "Probe ä" + ext])
        assert P.should_run_automation() is True, ext
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", "x.Spe-hdtv.spc", "a.txt"])
    assert P.should_run_automation() is False


def test_handle_arguments_uses_the_same_rule(monkeypatch):
    args = ["a.SPE", "notiz.txt", "b.sEp", "x.Spe-hdtv.spc", "c.spe", "v.json"]
    monkeypatch.setattr(P.sys, "argv", ["plotSPE.py"] + args)
    monkeypatch.setattr(P, "file_choose_lines", 100)
    assert P.handle_arguments() is False
    assert P.sys.argv == ["plotSPE.py", "a.SPE", "b.sEp", "c.spe"]
    monkeypatch.setattr(P.sys, "argv", ["plotSPE.py"])
    assert P.handle_arguments() is True


# =========================================================================== #
# 2. a dropped .json is applied completely
# =========================================================================== #
@pytest.mark.parametrize("on", ["window", "table"])
@pytest.mark.parametrize("name", ["vorlage.json", "VORLAGE.JSON", "Vorlage.Json",
                                  "Meine Größe Zählrate.jSoN"])
def test_dropped_config_is_applied_completely(make_win, tmp_path, on, name):
    from plotspe.gui_modern.widgets import AdvancedSettingsDialog
    win = make_win(_other_state())
    win._session_name = "alte Session"
    win._update_title()
    win.xlabel.setText("noch nicht gespeichert")       # an unsaved edit
    template = _template(tmp_path / "Ordner mit ä und Leerzeichen", name)
    template_before = _bytes(template)
    want = _template_state()

    ev = _drop(win, [_qt_spelling(template)], on)
    assert ev.accepted and not ev.ignored

    # the working state is the template's — rows, settings, ROIs, calibration
    _same_state(win.state, want)
    # ... and the window shows it: table,
    assert _row_paths(win) == [MINI2]
    assert win.table.table.cellWidget(0, 5).text() == "aus Vorlage"
    assert win.table.table.cellWidget(0, 4).currentText() == "dotted"
    # all fields,
    assert win.xlabel.text() == "Kanal aus Vorlage"
    assert win.ylabel.text() == "Rate"
    assert (win.xr1.text(), win.xr2.text()) == ("1", "9")
    assert win.grid.isChecked() and win.logscale.isChecked()
    assert win.displayroi.isChecked()
    assert win.plotstyle.currentText() == "Steps"
    assert win.plot_mode.currentText() == "Multiple plots"
    assert win.plot_axis.currentText() == "Channels"
    # A027: name and target have no field in the window any more — they are
    # kept in the settings (Auto plot, the name "Save plot…" proposes)
    assert win.state.get("outputname") == "AusVorlage"
    assert win.state.get("outputradio") == "png"
    assert win.state.get("automation_var") == "Auto ROI count"
    assert win.eff.text() == "2"
    assert win.roicolor_btn.property("color_value") == "#00ff00"
    # the Advanced values,
    dlg = AdvancedSettingsDialog(win.state, win)
    assert dlg.title.text() == "Titel aus Vorlage ä"
    assert dlg.key.currentText() == "top left in"
    dlg.deleteLater()
    # the window title (the old session name no longer describes the state),
    assert win.windowTitle() == "plotSPE"
    # ROI panel and preview after the (debounced) refresh
    assert win._preview_timer.isActive()
    win._refresh_preview()
    assert win._preview_src is not None
    assert {os.path.normcase(r["path"]) for r in win._roi_rows} == {
        os.path.normcase(MINI2)}
    # ... including the template's user ROI (channels 6-7)
    assert [(r["lo"], r["hi"]) for r in win._roi_rows if r["user"]] == [(6, 7)]
    assert win.roi_table.rowCount() == len(win._roi_rows)
    assert "applied" in win.statusBar().currentMessage()
    assert name in win.statusBar().currentMessage()

    # the program's own config now holds it
    _same_state(config_bridge.load_state(), want)
    # plotConfig.previous.json holds the state before — with the unsaved edit
    previous = config_bridge.previous_config_path()
    assert os.path.basename(previous) == "plotConfig.previous.json"
    assert os.path.dirname(previous) == _config_folder()
    before = config_bridge.state_from_store(configfile.read_object(previous))
    assert before.settings["xlabel"] == "noch nicht gespeichert"
    assert [r.file_path for r in before.rows] == [MINI]
    assert before.user_rois_for(MINI) == [(1, 2)]
    assert before.energy_cal_for(MINI) == [0.0, 2.0, 0.0]
    # the template itself is never modified
    assert _bytes(template) == template_before


def test_dropping_the_previous_file_undoes_an_accidental_drop(make_win, tmp_path):
    win = make_win(_other_state())
    win._commit_state()
    original = win.state.copy()
    _drop(win, [_template(tmp_path)])
    assert win.state.settings["xlabel"] == "Kanal aus Vorlage"
    _drop(win, [config_bridge.previous_config_path()])
    _same_state(win.state, original)
    assert win.xlabel.text() == "vorher"
    assert _row_paths(win) == [MINI]


INVALID = {
    "kaputt.json": '{"config1": [], "config2": [{"xlabel": "x"}',
    "liste.JSON": "[1, 2, 3]",
    "fremd.Json": '{"name": "etwas anderes", "version": 3}',
    "ohne config2.json": '{"config1": []}',
    "leere config2.json": '{"config1": [], "config2": []}',
    "leer.json": "",
}


@pytest.mark.parametrize("on", ["window", "table"])
@pytest.mark.parametrize("name", sorted(INVALID))
def test_invalid_config_drop_changes_nothing_and_says_so(make_win, tmp_path, on, name):
    win = make_win(_other_state())
    win._commit_state()
    config_bridge.save_state(win.state)
    state_before = win.state.copy()
    config_before = _bytes(config_bridge.config_path())
    win._session_name = "meine Session"
    win._update_title()
    bad = tmp_path / name
    bad.write_text(INVALID[name], encoding="utf-8")

    ev = _drop(win, [_qt_spelling(str(bad))], on)      # no_dialogs: no modal dialog

    assert ev.accepted
    _same_state(win.state, state_before)
    assert _row_paths(win) == [MINI]
    assert win.xlabel.text() == "vorher"
    assert win.windowTitle() == "plotSPE — meine Session"
    assert _bytes(config_bridge.config_path()) == config_before
    assert os.listdir(_config_folder()) == ["plotConfig.json"]      # no previous
    message = win.statusBar().currentMessage()
    assert "not applied" in message and name in message
    assert "Nothing was changed" in message
    assert _bytes(str(bad)) == INVALID[name].encode("utf-8")


def test_missing_config_file_changes_nothing_and_says_so(make_win, tmp_path):
    win = make_win(_other_state())
    win._open_inputs(configs=[str(tmp_path / "gibt es nicht.json")])
    assert "gibt es nicht.json does not exist" in win.statusBar().currentMessage()
    assert win.xlabel.text() == "vorher"


def test_mixed_drop_applies_the_config_first_then_appends_the_spectra(
        make_win, tmp_path):
    win = make_win(_other_state())
    template = _template(tmp_path)
    # the spectra come BEFORE the config in the drop; the config still goes first
    ev = _drop(win, [_qt_spelling(MINI), _qt_spelling(template),
                     _qt_spelling(os.path.join(REPO, "tests", "fixtures",
                                               "mini_latin1.spe"))])
    assert ev.accepted
    assert _row_paths(win) == [
        MINI2, MINI, os.path.join(REPO, "tests", "fixtures", "mini_latin1.spe")]
    assert win.xlabel.text() == "Kanal aus Vorlage"
    message = win.statusBar().currentMessage()
    assert "applied" in message and "Added 2 spectrum files" in message


def test_of_several_dropped_configs_the_last_one_counts(make_win, tmp_path):
    win = make_win(_other_state())
    first = _template(tmp_path, "erste.json",
                      GuiState(rows=[], settings=dict(DEFAULTS, xlabel="erste")))
    second = _template(tmp_path, "zweite.JSON",
                       GuiState(rows=[], settings=dict(DEFAULTS, xlabel="zweite")))
    _drop(win, [first, second])
    assert win.xlabel.text() == "zweite"
    assert _row_paths(win) == []
    message = win.statusBar().currentMessage()
    assert "zweite.JSON" in message and "the last one counts" in message
    # exactly one application: previous.json is the state before the drop
    previous = configfile.read_object(config_bridge.previous_config_path())
    assert previous["config2"][0]["xlabel"] == "vorher"


def test_refused_config_in_a_mixed_drop_still_adds_the_spectra_and_stays_readable(
        make_win, tmp_path):
    win = make_win(_other_state())
    bad = tmp_path / "kaputt.json"
    bad.write_text("{ kaputt", encoding="utf-8")
    _drop(win, [str(bad), MINI2])
    assert _row_paths(win) == [MINI, MINI2]
    assert win.xlabel.text() == "vorher"
    message = win.statusBar().currentMessage()
    assert "not applied" in message and "Added 1 spectrum file" in message
    # the preview refresh that follows the new row must not wipe the notice
    win._refresh_preview()
    assert win.statusBar().currentMessage() == message


def test_drop_of_other_files_is_ignored(make_win, tmp_path):
    win = make_win()
    other = tmp_path / "notizen.txt"
    other.write_text("x", encoding="utf-8")
    ev = _drop(win, [str(other)])
    assert ev.ignored and not ev.accepted
    assert win.state.rows == []


def test_config_that_cannot_be_saved_first_is_not_applied(make_win, tmp_path,
                                                         monkeypatch):
    """The state before could not be written -> no previous.json -> stop."""
    win = make_win(_other_state())

    def no_save(state):
        raise OSError(13, "Permission denied")

    template = _template(tmp_path)
    with monkeypatch.context() as broken:       # only for the drop, not the close
        broken.setattr(config_bridge, "save_state", no_save)
        broken.setattr("traceback.print_exc", lambda *a, **k: None)
        _drop(win, [template])
    assert win.xlabel.text() == "vorher" and _row_paths(win) == [MINI]
    assert "could not save" in win.statusBar().currentMessage()
    assert not os.path.exists(config_bridge.previous_config_path())


# =========================================================================== #
# 3. dialog and menu
# =========================================================================== #
def _menu_texts(win, title="&File"):
    menu = [m for m in win._menus if m.title() == title][0]
    return [a.text() for a in menu.actions()]


def _trigger(win, text):
    # A027: the entry may sit in a submenu (File > Configuration); the
    # window keeps every menu, submenus too, in win._menus
    [act] = [a for m in win._menus for a in m.actions() if a.text() == text]
    act.trigger()


def test_file_menu_has_load_and_save_configuration(make_win):
    win = make_win()
    texts = _menu_texts(win)
    # A027: the three configuration entries sit in File > Configuration
    assert "Configuration" in texts
    conf = _menu_texts(win, "Configuration")
    assert conf == ["Load configuration…", "Save configuration as…",
                    "Save as default (plotConfig.json)"]
    # everything that was there before still is (A027: clearer names for
    # "Add spectrum…", "Load session…", "Save settings to plotConfig.json")
    for old in ("Add spectra…", "Recent files", "Save session…", "Open session…",
                "Quit"):
        assert old in texts


def test_add_spectrum_dialog_takes_configs_and_spectra(make_win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    win = make_win(_other_state())
    template = _template(tmp_path, "Vorlage.JSON")
    other = str(tmp_path / "ohne endung")           # picked via "All files (*)"
    picked = [_qt_spelling(MINI), _qt_spelling(template), _qt_spelling(other)]
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: (picked, "")))
    _trigger(win, "Add spectra…")
    assert win.xlabel.text() == "Kanal aus Vorlage"
    assert _row_paths(win) == [MINI2, MINI, os.path.normpath(other)]
    # cancelled dialog: nothing happens
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: ([], "")))
    _trigger(win, "Add spectra…")
    assert len(win.state.rows) == 3


def test_load_configuration_menu_applies_the_chosen_file(make_win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    win = make_win(_other_state())
    template = _template(tmp_path)
    seen = {}

    def fake(parent, title, start, flt, **kwargs):  # A012: options=
        seen["filter"] = flt
        return _qt_spelling(template), ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(fake))
    _trigger(win, "Load configuration…")
    assert seen["filter"] == filetypes.dialog_filter(kinds=("config",))
    _same_state(win.state, _template_state())
    assert os.path.exists(config_bridge.previous_config_path())
    # cancelled
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: ("", "")))
    _trigger(win, "Load configuration…")
    _same_state(win.state, _template_state())


@pytest.mark.parametrize("typed", ["Meine Vorlage ä.json", "Meine Vorlage ä.JSON",
                                   "ohne Endung", "mit.punkt"])
def test_save_configuration_as_roundtrip(make_win, tmp_path, monkeypatch, typed):
    """Save configuration as… -> drop the file again = the same working
    state (rows, settings, ROIs, calibrations, efficiency); plotConfig.json
    is not touched by the export."""
    from PySide6.QtWidgets import QFileDialog
    win = make_win(_template_state())
    win.xlabel.setText("im Fenster geändert")           # only in the widgets so far
    win.table.add_row(SpectrumRow(file_path=MINI, label="zweite Zeile"))
    config_bridge.save_state(_other_state())            # the stored config differs
    stored_before = _bytes(config_bridge.config_path())
    chosen = str(tmp_path / typed)
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (_qt_spelling(chosen), "")))
    _trigger(win, "Save configuration as…")

    written = chosen if filetypes.is_config(chosen) else chosen + ".json"
    assert os.listdir(tmp_path) == [os.path.basename(written)]
    assert _bytes(config_bridge.config_path()) == stored_before
    assert os.listdir(_config_folder()) == ["plotConfig.json"]
    win._commit_state()
    saved = win.state.copy()
    assert saved.settings["xlabel"] == "im Fenster geändert"
    assert len(saved.rows) == 2

    # work on something else, then drop the saved file
    other = make_win(_other_state())
    other.grid.setChecked(True)
    _drop(other, [_qt_spelling(written)])
    _same_state(other.state, saved)
    assert _row_paths(other) == [MINI2, MINI]
    assert other.xlabel.text() == "im Fenster geändert"
    other._commit_state()
    _same_state(other.state, saved)                     # stable after a commit


def test_save_configuration_as_cancelled_or_failing(make_win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    win = make_win(_template_state())
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: ("", "")))
    _trigger(win, "Save configuration as…")
    assert os.listdir(tmp_path) == []
    # a folder that does not exist: the user is told, nothing else happens
    shown = []
    monkeypatch.setattr(QMessageBox, "critical",
                        staticmethod(lambda *a, **k: shown.append(a[1:])))
    target = str(tmp_path / "gibt es nicht" / "x.json")
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (target, "")))
    _trigger(win, "Save configuration as…")
    assert len(shown) == 1 and shown[0][0] == "Save failed"


def test_save_configuration_as_asks_before_replacing_under_an_added_extension(
        make_win, tmp_path, monkeypatch):
    """Typed without extension, ".json" is added — the file dialog did not
    ask about THAT name, so the program does before replacing it."""
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    win = make_win(_template_state())
    existing = tmp_path / "vorlage.json"
    existing.write_text("schon da", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(tmp_path / "vorlage"), "")))
    asked = []

    def answer(reply):
        def question(parent, title, text, *a):
            asked.append(text)
            return reply
        return staticmethod(question)

    monkeypatch.setattr(QMessageBox, "question", answer(QMessageBox.No))
    _trigger(win, "Save configuration as…")
    assert len(asked) == 1 and "vorlage.json" in asked[0]
    assert existing.read_text(encoding="utf-8") == "schon da"
    monkeypatch.setattr(QMessageBox, "question", answer(QMessageBox.Yes))
    _trigger(win, "Save configuration as…")
    assert configfile.config_problem(configfile.read_object(str(existing))) is None
    assert os.listdir(tmp_path) == ["vorlage.json"]


def test_save_configuration_as_onto_the_programs_own_file_keeps_everything(
        make_win, monkeypatch):
    """Choosing plotConfig.json itself must not replace it by a template
    (which holds no sessions / recent files / window preferences)."""
    from PySide6.QtWidgets import QFileDialog
    win = make_win(_template_state())
    config_bridge.save_session("wertvoll", _other_state())
    config_bridge.add_recent_files(["r.spe"])
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName",
        staticmethod(lambda *a, **k: (_qt_spelling(config_bridge.config_path()), "")))
    _trigger(win, "Save configuration as…")
    assert config_bridge.list_sessions() == ["wertvoll"]
    assert config_bridge.get_recent_files() == ["r.spe"]
    _same_state(config_bridge.load_state(), _template_state())


# =========================================================================== #
# 4. program start
# =========================================================================== #
def _spectra_in(folder):
    """a.spe and b.SPE in *folder* (copies of the fixtures)."""
    os.makedirs(str(folder), exist_ok=True)
    a, b = os.path.join(str(folder), "a.spe"), os.path.join(str(folder), "b.SPE")
    shutil.copyfile(MINI, a)
    shutil.copyfile(MINI2, b)
    return a, b


@pytest.mark.parametrize("spelling", ["relative", "absolute", "qt", "dot"])
@pytest.mark.parametrize("folder", ["", "Meß daten ä"])
@pytest.mark.parametrize("order", ["config first", "config last", "config between"])
def test_start_with_config_and_spectra(track, tmp_path, monkeypatch, spelling,
                                       folder, order):
    """plotSPE x.json a.spe b.SPE: the config is applied, then both spectra
    are in the list — however the arguments are spelled and ordered."""
    from plotspe.gui_modern.app import build_app
    config_bridge.save_state(_other_state())
    work = tmp_path / "arbeit"
    work.mkdir()
    monkeypatch.chdir(work)
    _spectra_in(work / folder)
    _template(work / folder, "x.json")
    names = [os.path.join(folder, n) for n in ("x.json", "a.spe", "b.SPE")]
    spell = {"relative": lambda p: p,
             "absolute": os.path.abspath,
             "qt": _qt_spelling,
             "dot": lambda p: os.path.join(".", p)}[spelling]
    config, a, b = [spell(n) for n in names]
    args = {"config first": [config, a, b], "config last": [a, b, config],
            "config between": [a, config, b]}[order]

    win = track(build_app(args))

    want = _template_state()
    assert win.state.settings == want.settings
    assert win.xlabel.text() == "Kanal aus Vorlage"
    assert _row_paths(win) == [MINI2, os.path.normpath(a), os.path.normpath(b)]
    assert win.state.user_rois == want.user_rois
    assert win.state.energy_cal == want.energy_cal
    # stored, with the state before kept
    assert config_bridge.load_state().settings == want.settings
    previous = configfile.read_object(config_bridge.previous_config_path())
    assert previous["config2"][0]["xlabel"] == "vorher"
    message = win.statusBar().currentMessage()
    assert "applied" in message and "Added 2 spectrum files" in message


def test_start_with_invalid_config_opens_unchanged_and_says_so(
        track, tmp_path, monkeypatch):
    from plotspe.gui_modern.app import build_app
    config_bridge.save_state(_other_state())
    before = _bytes(config_bridge.config_path())
    monkeypatch.chdir(tmp_path)
    a, b = _spectra_in(tmp_path)
    (tmp_path / "x.json").write_text("{ kaputt", encoding="utf-8")
    win = track(build_app(["x.json", "a.spe", "b.SPE"]))
    assert win.xlabel.text() == "vorher"
    assert _row_paths(win) == [MINI, "a.spe", "b.SPE"]
    # the stored config: only "recent files" grew, everything else as before
    stored = configfile.read_object(config_bridge.config_path())
    was = json.loads(before.decode("utf-8"))
    assert len(stored.pop("recent_files")) == 2
    for key in ("recent_files", "sessions"):        # bookkeeping keys of the store
        stored.pop(key, None)
        was.pop(key, None)
    assert stored == was
    assert not os.path.exists(config_bridge.previous_config_path())
    message = win.statusBar().currentMessage()
    assert "not applied" in message and "x.json" in message


def test_start_without_arguments_shows_the_stored_config(track):
    from plotspe.gui_modern.app import build_app
    config_bridge.save_state(_other_state())
    win = track(build_app([]))
    assert win.xlabel.text() == "vorher" and _row_paths(win) == [MINI]
    assert win.statusBar().currentMessage() == "Ready"
    assert os.listdir(_config_folder()) == ["plotConfig.json"]


def test_main_hands_configs_and_spectra_to_the_gui(monkeypatch, tmp_path):
    """plotSPE.main() without automation: .json and spectrum arguments both
    reach the GUI start (other arguments do not)."""
    from plotspe.gui_modern import app as app_module
    got = {}
    monkeypatch.setattr(app_module, "main", lambda argv=None: got.setdefault("argv", argv))
    template = _auto_template(tmp_path, "X.JSON", automation_var="No automation")
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", "a.spe", "notiz.txt", template,
                                      "b.SPE", "--flag"])
    P.main()
    assert got["argv"] == ["a.spe", template, "b.SPE"]


def test_start_with_unreadable_config_rescues_it_and_tells_the_user(track):
    from plotspe.gui_modern.app import build_app
    cfg = config_bridge.config_path()
    corrupt = b'{"config1": [{"file_path": "wichtig.spe"}], "sessions": {"x": kaputt'
    with open(cfg, "wb") as f:
        f.write(corrupt)
    win = track(build_app([]))
    rescued = [n for n in os.listdir(_config_folder()) if ".corrupt-" in n]
    assert len(rescued) == 1
    assert _bytes(os.path.join(_config_folder(), rescued[0])) == corrupt
    message = win.statusBar().currentMessage()
    assert rescued[0] in message
    # told once, and not wiped out by the routine message of a preview refresh
    win._add_spectrum_path(MINI)
    win._refresh_preview()
    assert win._preview_src is not None
    assert win.statusBar().currentMessage() == message
    win._report()
    assert win.statusBar().currentMessage() == message
    assert config_bridge.take_rescue_notices() == []
    win._notice = (message, 0.0)                    # its time is over
    win._refresh_preview()
    assert win.statusBar().currentMessage() == "Preview updated"


# =========================================================================== #
# 5. one "recent files" write and one menu rebuild per batch
# =========================================================================== #
def _count_rebuilds(monkeypatch):
    from plotspe.gui_modern.app import ModernWindow
    calls, real = [], ModernWindow._rebuild_recent_menu

    def counting(self):
        calls.append(1)
        return real(self)

    monkeypatch.setattr(ModernWindow, "_rebuild_recent_menu", counting)
    return calls


FIVE = [os.path.join(REPO, "tests", "fixtures", "f%d.spe" % i) for i in range(5)]


@pytest.mark.parametrize("route", ["drop window", "drop table", "dialog"])
def test_n_files_at_once_are_one_recent_write_and_one_menu_rebuild(
        make_win, monkeypatch, writes, route):
    from PySide6.QtWidgets import QFileDialog
    win = make_win()
    rebuilds = _count_rebuilds(monkeypatch)
    del writes[:]
    if route == "dialog":
        monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                            staticmethod(lambda *a, **k: (FIVE, "")))
        win._add_spectra_dialog()
    else:
        _drop(win, FIVE, "window" if route == "drop window" else "table")
    assert _row_paths(win) == FIVE
    assert writes == [config_bridge.config_path()]
    assert len(rebuilds) == 1
    assert config_bridge.get_recent_files() == FIVE[::-1]
    assert [a.text() for a in win.recent_menu.actions()] == FIVE[::-1]


def test_start_arguments_are_one_recent_write_and_one_menu_rebuild(
        track, monkeypatch, writes):
    from plotspe.gui_modern.app import build_app
    rebuilds = _count_rebuilds(monkeypatch)
    track(build_app([]))
    baseline_rebuilds, baseline_writes = len(rebuilds), len(writes)
    del rebuilds[:], writes[:]
    win = track(build_app(FIVE))
    assert _row_paths(win) == FIVE
    assert len(writes) == baseline_writes + 1
    assert len(rebuilds) == baseline_rebuilds + 1
    assert config_bridge.get_recent_files() == FIVE[::-1]


def test_relative_start_arguments_become_absolute_recent_entries(
        track, monkeypatch, tmp_path):
    from plotspe.gui_modern.app import build_app
    monkeypatch.chdir(tmp_path)
    win = track(build_app(["a.spe", os.path.join("unter ä", "b.SPE")]))
    assert _row_paths(win) == ["a.spe", os.path.join("unter ä", "b.SPE")]
    assert config_bridge.get_recent_files() == [
        os.path.join(str(tmp_path), "unter ä", "b.SPE"),
        os.path.join(str(tmp_path), "a.spe")]


# =========================================================================== #
# 6. automation with a .json argument
# =========================================================================== #
def _auto_template(folder, name="auto.json", **settings):
    # the row carries the efficiency it gets in the GUI when it is added
    # while eff_var is set (A004: an automation argument takes its template
    # row's own efficiency)
    state = GuiState(rows=[SpectrumRow(file_path="egal.spe", color="#aa0000",
                                       line_style="dashed", label="aus Vorlage",
                                       efficiency=settings.get("eff_var", "1"))],
                     settings=dict(DEFAULTS, **settings))
    return _template(folder, name, state)


def test_automation_gate_is_decided_by_the_json_argument(monkeypatch, tmp_path):
    auto = _auto_template(tmp_path, "auto.JSON", automation_var="Auto add")
    plain = _auto_template(tmp_path, "plain.json", automation_var="No automation")
    bad = str(tmp_path / "kaputt.json")
    with open(bad, "w", encoding="utf-8") as f:
        f.write("{")

    def gate(*args):
        monkeypatch.setattr(sys, "argv", ["plotSPE.py"] + list(args))
        return P.should_run_automation()

    # stored: no automation -> the .json switches it on
    P.save_config([], [dict(DEFAULTS, automation_var="No automation")])
    assert gate("a.spe") is False
    assert gate(auto, "a.spe") is True
    assert gate("a.SPE", _qt_spelling(auto)) is True
    assert gate(auto) is False                      # no spectrum: the GUI opens
    # stored: automation -> a .json without automation switches it off
    P.save_config([], [dict(DEFAULTS, automation_var="Auto to xlsx")])
    assert gate("a.spe") is True
    assert gate(plain, "a.spe") is False
    # several: the last one counts
    assert gate(plain, auto, "a.spe") is True
    assert gate(auto, plain, "a.spe") is False
    # unusable .json: no batch run with settings nobody asked for
    assert gate(bad, "a.spe") is False
    assert gate(str(tmp_path / "fehlt.json"), "a.spe") is False


def _run_main(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["plotSPE.py"] + list(args))
    from plotspe.gui_modern import app as app_module
    monkeypatch.setattr(app_module, "main",
                        lambda argv=None: pytest.fail("the GUI was started"))
    P.main()


@pytest.mark.parametrize("spelling", ["absolute", "relative", "qt"])
def test_automation_uses_method_and_settings_of_the_json_and_saves_nothing(
        monkeypatch, tmp_path, capsys, spelling):
    """Reference: the same batch run from the STORED config. Then the stored
    config says something else and the .json carries method + settings: the
    output is byte-identical to the reference and plotConfig.json is not
    touched (no previous.json either)."""
    work = tmp_path / "Arbeit ä"
    work.mkdir()
    monkeypatch.chdir(work)
    a, b = _spectra_in(work)
    settings = dict(automation_var="Auto ROI count", eff_var="2", divliv_var=True)

    # reference run from the stored config
    P.save_config([], [dict(DEFAULTS, outputname="referenz", **settings)])
    _run_main(monkeypatch, a, b)
    reference = _bytes("referenz.txt")
    # the same without the settings gives something else (the test bites)
    P.save_config([], [dict(DEFAULTS, outputname="ohne",
                            automation_var="Auto ROI count")])
    _run_main(monkeypatch, a, b)
    assert _bytes("ohne.txt") != reference.replace(b"referenz", b"ohne")

    # now the stored config has no automation at all
    stored = _other_state()
    config_bridge.save_state(stored)
    cfg = config_bridge.config_path()
    cfg_before = _bytes(cfg)
    template = _auto_template(work, "Vorlage ä.Json", outputname="referenz2",
                              **settings)
    template_before = _bytes(template)
    arg = {"absolute": template, "relative": "Vorlage ä.Json",
           "qt": _qt_spelling(template)}[spelling]
    _run_main(monkeypatch, a, arg, b)

    assert _bytes("referenz2.txt") == reference
    assert _bytes(cfg) == cfg_before                    # byte-identical
    assert os.listdir(_config_folder()) == ["plotConfig.json"]
    assert _bytes(template) == template_before
    assert "Automation: Auto ROI count" in capsys.readouterr().out


def test_automation_state_comes_from_the_json(monkeypatch, tmp_path):
    """Row styling (config1), settings and the extras are the template's;
    settings it lacks are the defaults, not the stored ones."""
    from plotspe import automation
    stored = _other_state()
    stored.settings["ylabel"] = "gespeichert"
    config_bridge.save_state(stored)
    template = str(tmp_path / "alt.json")
    with open(template, "w", encoding="utf-8") as f:
        json.dump({"config1": [{"button_color": "#aa0000", "dropdown_value": "dashed",
                                "small_text": "aus Vorlage"}],
                   "config2": [{"automation_var": "Auto to xlsx", "outputname": "X"}],
                   "user_rois": {user_roi_key("a.spe"): [[4, 6]]}}, f)
    calls = {}
    monkeypatch.setattr(automation.driver, "make_xlsx",
                        lambda state: calls.setdefault("state", state))
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", template, "a.spe", "b.SPE"])
    automation.run_automation()
    state = calls["state"]
    assert [r.file_path for r in state.rows] == ["a.spe", "b.SPE"]
    assert (state.rows[0].color, state.rows[0].line_style, state.rows[0].label) == (
        "#aa0000", "dashed", "aus Vorlage")
    assert state.settings["outputname"] == "X"
    assert state.settings["ylabel"] == DEFAULTS["ylabel"]
    assert state.user_rois_for("a.spe") == [(4, 6)]
    assert state.energy_cal == {}                       # not the stored override


def test_automation_with_unusable_json_does_nothing(monkeypatch, tmp_path, capsys):
    from plotspe import automation
    P.save_config([], [dict(DEFAULTS, automation_var="Auto to xlsx")])
    called = []
    monkeypatch.setattr(automation.driver, "make_xlsx", called.append)
    bad = tmp_path / "kaputt.json"
    bad.write_text("{", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", str(bad), "a.spe"])
    automation.run_automation()
    assert called == []
    out = capsys.readouterr().out
    assert "kaputt.json" in out and "not applied" in out
