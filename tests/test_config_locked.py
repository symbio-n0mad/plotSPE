"""A config file that cannot be READ right now is not broken (A002).

On Windows a second plotSPE that is just saving (``os.replace``), a virus
scanner or an indexer blocks the file for a moment; a read then fails with
``PermissionError``. Nothing is known about the content then, so:

- a brief lock is waited out (short retries);
- a longer one is neither moved aside as ``corrupt-`` nor overwritten — every
  writer gives up, and no small setter lays a half-empty object over the file
  (one read, the change, one write);
- if the GUI could not read the file at start, it says so, and closing the
  window or "Save settings" do not replace the stored settings with the
  defaults it shows — only after asking.

The lock is simulated at the I/O boundary (opening the config file for
reading fails while it is "held"), and on Windows also with a real handle
that shares nothing. Everything lives in the hermetic per-test config folder
(``conftest.py``); no window is shown (offscreen)."""
import json
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe.core import configfile
from plotspe.gui_modern import config_bridge
from plotspe.gui_modern.state import GuiState, SpectrumRow

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINI = os.path.join(REPO, "tests", "fixtures", "mini.spe")
DEFAULTS = P.EXTRA_CONFIG[0]

# a sound config with something in every part that must not get lost
SOUND = {
    "config1": [{"file_path": "C:/Messung/wichtig.spe", "button_color": "#123456",
                 "dropdown_value": "line", "small_text": "Probe", "enabled": True}],
    "config2": [dict(DEFAULTS, xlabel="Mein Achsentitel", gridcheck=True)],
    "recent_files": ["C:/Messung/wichtig.spe", "C:/Messung/alt.spe"],
    "sessions": {"wertvoll": {"config1": [], "config2": [dict(DEFAULTS, xlabel="S")]}},
    "user_rois": {"C:/Messung/wichtig.spe": [[10, 20]]},
    "energy_cal": {"C:/Messung/wichtig.spe": [0.5, 0.25, 0.0]},
    "efficiency": {"mode": "curve", "curve": None},
    "ui": {"dark": False},
}


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def _folder_listing(cfg):
    return sorted(os.listdir(os.path.dirname(cfg)))


@pytest.fixture
def sound(_isolated_config):
    """The hermetic config file holding SOUND; returns (path, its bytes)."""
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(SOUND, f, indent=2)
    return _isolated_config, _bytes(_isolated_config)


class _Lock:
    """Opening the config file for READING fails with PermissionError while
    the lock is held — what a second instance swapping in its new file, or a
    scanner, does on Windows. Writing a new file beside it and renaming still
    work (they do in that situation, too)."""

    def __init__(self, monkeypatch, path):
        self.path = os.path.normcase(os.path.abspath(path))
        self.held = False
        self.refused = 0
        self.fail_next = 0          # a brief lock: only so many opens fail
        real_open = open

        def guarded_open(file, mode="r", *args, **kwargs):
            mine = (isinstance(file, (str, os.PathLike)) and "r" in mode
                    and os.path.normcase(os.path.abspath(file)) == self.path)
            if mine and (self.held or self.fail_next > 0):
                self.fail_next = max(0, self.fail_next - 1)
                self.refused += 1
                raise PermissionError(13, "Permission denied", str(file))
            return real_open(file, mode, *args, **kwargs)

        monkeypatch.setattr(configfile, "open", guarded_open, raising=False)
        # no real waiting between the retries
        monkeypatch.setattr(configfile, "_READ_RETRY_DELAYS", (0.0,) * 4)

    def __enter__(self):
        self.held = True
        return self

    def __exit__(self, *exc):
        self.held = False


@pytest.fixture
def lock(monkeypatch, _isolated_config):
    return _Lock(monkeypatch, _isolated_config)


# --------------------------------------------------------------------------- #
# the core: a read error is not a content error
# --------------------------------------------------------------------------- #
def test_a_brief_lock_is_waited_out(sound, lock):
    cfg, before = sound
    lock.fail_next = 2
    assert configfile.read_object(cfg) == SOUND
    assert lock.refused == 2
    # ... and so nothing is moved aside, and a writer works normally
    assert configfile.rescue_unreadable(cfg) is None
    lock.fail_next = 2
    config_bridge.add_recent_files(["C:/Messung/neu.spe"])
    stored = configfile.read_object(cfg)
    assert stored["recent_files"][0].endswith("neu.spe")
    assert stored["sessions"] == SOUND["sessions"]
    assert _folder_listing(cfg) == ["plotConfig.json"]


def test_a_locked_file_is_unavailable_not_corrupt(sound, lock):
    cfg, before = sound
    with lock:
        with pytest.raises(configfile.ConfigUnavailable) as info:
            configfile.read_object(cfg)
        assert not isinstance(info.value, configfile.ConfigError)
        assert "plotConfig.json" in str(info.value)
        assert "cannot be read" in str(info.value)
        with pytest.raises(configfile.ConfigUnavailable):
            configfile.rescue_unreadable(cfg)
        with pytest.raises(configfile.ConfigUnavailable):
            configfile.load_for_update(cfg)
    assert _bytes(cfg) == before
    assert _folder_listing(cfg) == ["plotConfig.json"]
    assert configfile.take_rescued(cfg) == []


def _write(writer):
    state = GuiState(rows=[SpectrumRow(file_path="neu.spe")],
                     settings=dict(DEFAULTS))
    if writer == "save_config":
        P.save_config([{"file_path": "neu.spe"}], [dict(DEFAULTS)])
    elif writer == "save_state":
        config_bridge.save_state(state)
    elif writer == "recent":
        config_bridge.add_recent_files(["neu.spe"])
    elif writer == "save_session":
        config_bridge.save_session("neu", state)
    elif writer == "delete_session":
        config_bridge.delete_session("wertvoll")
    elif writer == "user_rois":
        config_bridge.set_user_rois({"neu.spe": [(1, 2)]})
    elif writer == "energy_cal":
        config_bridge.set_energy_cal({"neu.spe": [1.0, 2.0]})
    elif writer == "energy_cal_points":
        config_bridge.set_energy_cal_points({})
    elif writer == "efficiency":
        config_bridge.set_efficiency({"mode": "scalar"})
    elif writer == "ui_prefs":
        config_bridge.set_ui_prefs(dark=True)
    elif writer == "apply":
        template = os.path.join(os.path.dirname(P.CONFIG_FILE), "..", "v.json")
        with open(template, "w", encoding="utf-8") as f:
            json.dump({"config1": [], "config2": [dict(DEFAULTS)]}, f)
        config_bridge.apply_config_file(template)


WRITERS = ["save_config", "save_state", "recent", "save_session",
           "delete_session", "user_rois", "energy_cal", "energy_cal_points",
           "efficiency", "ui_prefs", "apply"]


@pytest.mark.parametrize("writer", WRITERS)
def test_no_writer_touches_a_locked_file(sound, lock, writer):
    """Locked for the whole call: nothing is moved aside, nothing written."""
    cfg, before = sound
    with lock:
        try:
            _write(writer)
        except OSError as e:          # the strict writers say so
            assert isinstance(e, configfile.ConfigUnavailable), e
    assert _bytes(cfg) == before
    assert _folder_listing(cfg) == ["plotConfig.json"]
    assert config_bridge.take_rescue_notices() == []


@pytest.fixture
def first_read_fails(lock, monkeypatch):
    """The critical case: the FIRST complete attempt to read the config
    (with whatever retries it makes) fails, every later one succeeds."""
    real, calls = configfile.read_object, []

    def first_attempt_locked(path):
        calls.append(path)
        lock.held = len(calls) == 1
        try:
            return real(path)
        finally:
            lock.held = False

    monkeypatch.setattr(configfile, "read_object", first_attempt_locked)
    return calls


@pytest.mark.parametrize("writer", ["recent", "save_session", "user_rois",
                                    "energy_cal", "energy_cal_points",
                                    "efficiency", "ui_prefs", "delete_session"])
def test_a_small_setter_never_lays_a_half_empty_store_over_the_file(
        sound, first_read_fails, writer):
    """One read, the change, one write: a failed read means no write — the
    sessions, recent files, ROIs … of the file survive."""
    cfg, before = sound
    _write(writer)
    stored = configfile.read_object(cfg)
    for key in ("config1", "config2", "recent_files", "user_rois",
                "energy_cal", "efficiency", "ui"):
        assert stored[key] == SOUND[key], key
    assert stored["sessions"] == SOUND["sessions"]
    assert _bytes(cfg) == before
    assert _folder_listing(cfg) == ["plotConfig.json"]


def test_save_state_reads_the_file_once(sound, first_read_fails):
    """The template for the rows/settings and the object written back come
    from ONE read: a failed read writes nothing."""
    cfg, before = sound
    with pytest.raises(configfile.ConfigUnavailable):
        config_bridge.save_state(GuiState(rows=[], settings=dict(DEFAULTS)))
    assert _bytes(cfg) == before


def test_after_an_unread_start_save_state_waits_for_consent(sound, lock, capsys):
    """What the GUI's start does, without the window: the state loaded while
    the file was locked is defaults and must not be saved over it later —
    only when the user agreed."""
    cfg, before = sound
    with lock:
        assert config_bridge.rescue_unreadable_config() is None
        state = config_bridge.load_state()
    out = capsys.readouterr().out
    assert "could not move" not in out and "cannot be read right now" in out
    assert state.rows == [] and state.settings == DEFAULTS
    assert "cannot be read right now" in config_bridge.unread_problem()
    with pytest.raises(config_bridge.ConfigNotLoaded):
        config_bridge.save_state(state)                  # lock long gone
    assert _bytes(cfg) == before
    state.settings["xlabel"] = "gewollt"
    config_bridge.save_state(state, overwrite_unread=True)
    stored = configfile.read_object(cfg)
    assert stored["config2"][0]["xlabel"] == "gewollt"
    assert stored["sessions"] == SOUND["sessions"]
    assert config_bridge.unread_problem() is None
    # a later successful read alone also ends it
    with lock:
        config_bridge.load_state()
    assert config_bridge.unread_problem()
    assert config_bridge.load_state().settings["xlabel"] == "gewollt"
    assert config_bridge.unread_problem() is None


# --------------------------------------------------------------------------- #
# the GUI: start while locked, lock gone, close
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def questions(monkeypatch):
    """Every QMessageBox.question is recorded and answered with ``answer``
    (default: No); any other modal dialog is an error."""
    from PySide6.QtWidgets import QMessageBox, QInputDialog

    class Asked(list):
        answer = QMessageBox.No

    asked = Asked()

    def question(parent, title, text, *args, **kwargs):
        asked.append((title, text))
        return asked.answer

    def forbidden(*args, **kwargs):
        raise AssertionError("an unexpected modal dialog was opened")

    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    for name in ("warning", "critical", "information", "about"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(forbidden))
    for name in ("getText", "getItem"):
        monkeypatch.setattr(QInputDialog, name, staticmethod(forbidden))
    return asked


@pytest.fixture
def start(qapp, questions, monkeypatch):
    """``start(argv)`` builds the window like the program start; windows are
    disposed of afterwards. The application style sheet stays as it is (see
    the ``track`` fixture in test_inputs.py)."""
    from PySide6.QtCore import QEvent
    from plotspe.gui_modern import app as app_module
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    made = []

    def _start(argv=()):
        win = app_module.build_app(list(argv))
        made.append(win)
        return win

    yield _start
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


def _shows_the_problem(win):
    message = win.statusBar().currentMessage()
    assert "plotConfig.json cannot be read right now" in message, message
    assert "kept" in message
    assert "not read" in win.windowTitle()


def test_start_while_locked_then_close_keeps_the_config(sound, lock, start, questions):
    cfg, before = sound
    with lock:
        win = start()
    # the window shows defaults — and says so
    assert win.state.rows == []
    assert win.xlabel.text() == DEFAULTS["xlabel"]
    _shows_the_problem(win)
    assert _folder_listing(cfg) == ["plotConfig.json"]
    # the lock is over long before the window is closed
    win.xlabel.setText("nur eine Sitzung mit Defaults")
    assert win.close() is True
    assert len(questions) == 1 and cfg in questions[0][1]
    assert _bytes(cfg) == before
    assert _folder_listing(cfg) == ["plotConfig.json"]
    stored = configfile.read_object(cfg)
    assert stored["sessions"] == SOUND["sessions"]
    assert stored["recent_files"] == SOUND["recent_files"]


def test_start_while_locked_save_settings_asks_and_keeps_the_file(
        sound, lock, start, questions):
    cfg, before = sound
    with lock:
        win = start()
    win._save_config()
    assert len(questions) == 1
    assert _bytes(cfg) == before
    assert "Not saved" in win.statusBar().currentMessage()


def test_start_while_locked_the_user_may_still_choose_to_save(
        sound, lock, start, questions):
    """Answering Yes writes the window's settings; sessions and recent files
    of the file stay, and from then on the window saves normally."""
    from PySide6.QtWidgets import QMessageBox
    cfg, _ = sound
    with lock:
        win = start()
    win.xlabel.setText("bewusst gespeichert")
    questions.answer = QMessageBox.Yes
    win._save_config()
    stored = configfile.read_object(cfg)
    assert stored["config2"][0]["xlabel"] == "bewusst gespeichert"
    assert stored["sessions"] == SOUND["sessions"]
    assert stored["recent_files"] == SOUND["recent_files"]
    assert config_bridge.unread_problem() is None
    assert "not read" not in win.windowTitle()
    win.xlabel.setText("danach normal")
    assert win.close() is True
    assert len(questions) == 1                       # no second question
    assert configfile.read_object(cfg)["config2"][0]["xlabel"] == "danach normal"


def test_start_while_locked_window_roi_changes_do_not_replace_stored_rois(
        sound, lock, start):
    cfg, before = sound
    with lock:
        win = start()
    win.state.add_user_roi(MINI, 1, 5)
    config_bridge.set_user_rois(win.state.user_rois)     # what the ROI tools do
    win.state.set_efficiency_mode("scalar")
    config_bridge.set_efficiency(win.state.efficiency)
    assert _bytes(cfg) == before


def test_start_while_locked_then_apply_keeps_the_files_state_as_previous(
        sound, lock, start, tmp_path):
    """Applying a configuration after such a start: ``previous`` holds the
    file's real state (not the defaults the window showed), and the window
    then shows the applied configuration normally."""
    cfg, _ = sound
    with lock:
        win = start()
    template = tmp_path / "vorlage.json"
    template.write_text(json.dumps({"config1": [{"file_path": MINI}],
                                    "config2": [dict(DEFAULTS, xlabel="Vorlage")]}),
                        encoding="utf-8")
    win._open_inputs(configs=[str(template)])
    previous = configfile.read_object(config_bridge.previous_config_path())
    assert previous["config2"][0]["xlabel"] == "Mein Achsentitel"
    assert previous["config1"] == SOUND["config1"]
    assert previous["sessions"] == SOUND["sessions"]
    stored = configfile.read_object(cfg)
    assert stored["config2"][0]["xlabel"] == "Vorlage"
    assert stored["sessions"] == SOUND["sessions"]
    assert win.xlabel.text() == "Vorlage"
    assert config_bridge.unread_problem() is None
    assert win.windowTitle() == "plotSPE"


def test_a_readable_start_is_unaffected(sound, start, questions):
    cfg, _ = sound
    win = start()
    assert win.xlabel.text() == "Mein Achsentitel"
    assert "not read" not in win.windowTitle()
    win.xlabel.setText("geändert")
    assert win.close() is True
    assert questions == []
    assert configfile.read_object(cfg)["config2"][0]["xlabel"] == "geändert"


# --------------------------------------------------------------------------- #
# Windows: a real lock by a handle that shares nothing / only deleting
# --------------------------------------------------------------------------- #
def _hold(path, share_mode):
    """Open *path* like another program would: ``share_mode`` 0 = exclusive
    (the usual sharing violation, WinError 32), 4 = FILE_SHARE_DELETE (the
    file can be renamed but not read). Returns a function that releases it."""
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                     wintypes.DWORD, wintypes.LPVOID,
                                     wintypes.DWORD, wintypes.DWORD,
                                     wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    GENERIC_READ, OPEN_EXISTING, NORMAL = 0x80000000, 3, 0x80
    handle = kernel32.CreateFileW(path, GENERIC_READ, share_mode, None,
                                  OPEN_EXISTING, NORMAL, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        raise OSError(ctypes.get_last_error(), "could not hold %s" % path)
    return lambda: kernel32.CloseHandle(handle)


windows_only = pytest.mark.skipif(sys.platform != "win32",
                                  reason="Windows file sharing modes")


@windows_only
@pytest.mark.parametrize("share_mode", [0, 4], ids=["exclusive", "share-delete"])
def test_real_lock_at_start_then_close_keeps_the_config(
        sound, start, questions, monkeypatch, share_mode):
    cfg, before = sound
    monkeypatch.setattr(configfile, "_READ_RETRY_DELAYS", (0.01,))
    release = _hold(cfg, share_mode)
    try:
        win = start()
    finally:
        release()
    _shows_the_problem(win)
    assert _folder_listing(cfg) == ["plotConfig.json"]
    assert win.close() is True
    assert len(questions) == 1
    assert _bytes(cfg) == before
    assert _folder_listing(cfg) == ["plotConfig.json"]


@windows_only
@pytest.mark.parametrize("share_mode", [0, 4], ids=["exclusive", "share-delete"])
def test_real_lock_small_setter_and_save_keep_the_config(
        sound, monkeypatch, share_mode):
    cfg, before = sound
    monkeypatch.setattr(configfile, "_READ_RETRY_DELAYS", (0.01,))
    release = _hold(cfg, share_mode)
    try:
        config_bridge.add_recent_files(["neu.spe"])
        with pytest.raises(OSError):
            config_bridge.save_state(GuiState(rows=[], settings=dict(DEFAULTS)))
        with pytest.raises(OSError):
            P.save_config([], [dict(DEFAULTS)])
        assert config_bridge.rescue_unreadable_config() is None
    finally:
        release()
    assert _bytes(cfg) == before
    assert _folder_listing(cfg) == ["plotConfig.json"]
