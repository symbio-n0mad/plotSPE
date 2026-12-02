"""The config file cannot get lost any more (A002, part 3).

- every write is atomic (temp file beside the target + ``os.replace``): a
  failure mid-write leaves the previous file byte-identical and no temp file;
- an existing but unreadable config is moved aside as
  ``plotConfig.corrupt-<date>-<time>.json`` before it would be overwritten;
- ``load_config()`` hands out copies of the defaults;
- ``save_state`` is one write, N recent files are one write.

Everything happens in the per-test config directory of the hermetic test
bench (``conftest.py``) or in ``tmp_path`` — never beside the real config."""
import copy
import json
import os
import re
import stat
import sys

import pytest

import plotSPE as P
from plotspe.core import configfile
from plotspe.gui_modern import config_bridge
from plotspe.gui_modern.state import GuiState, SpectrumRow


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def _put(path, raw):
    with open(path, "wb") as f:
        f.write(raw)


OLD = {"config1": [{"file_path": "alt.spe"}], "config2": [{"xlabel": "alt"}],
       "sessions": {"s": {"config1": [], "config2": [{}]}},
       "user_rois": {"/x/a.spe": [[3, 5]]}}


@pytest.fixture
def old_file(tmp_path):
    """A config file with known content, alone in its folder."""
    path = tmp_path / "plotConfig.json"
    path.write_text(json.dumps(OLD), encoding="utf-8")
    return str(path)


# --------------------------------------------------------------------------- #
# write_json_atomic
# --------------------------------------------------------------------------- #
def test_atomic_write_replaces_the_file_and_leaves_no_temp_file(old_file):
    configfile.write_json_atomic(old_file, {"neu": "ä"}, indent=2)
    with open(old_file, encoding="utf-8") as f:
        assert json.load(f) == {"neu": "ä"}
    assert os.listdir(os.path.dirname(old_file)) == ["plotConfig.json"]


def test_atomic_write_creates_a_new_file(tmp_path):
    target = tmp_path / "neu.json"
    configfile.write_json_atomic(str(target), {"a": 1})
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}
    assert os.listdir(tmp_path) == ["neu.json"]


@pytest.mark.parametrize("name", [
    "plotConfig.json",
    os.path.join("Ordner mit Leerzeichen ä", "Größe Zählrate.JSON"),
])
def test_atomic_write_relative_and_absolute_with_spaces_and_umlauts(
        tmp_path, monkeypatch, name):
    monkeypatch.chdir(tmp_path)
    os.makedirs(os.path.dirname(name) or ".", exist_ok=True)
    for spelling in (name, os.path.abspath(name),
                     os.path.abspath(name).replace("\\", "/")):
        configfile.write_json_atomic(spelling, {"weg": spelling})
        assert configfile.read_object(name) == {"weg": spelling}
        assert os.listdir(os.path.dirname(os.path.abspath(name))) == [
            os.path.basename(name)]


def test_data_that_cannot_be_serialised_leaves_the_old_file_untouched(old_file):
    before = _bytes(old_file)
    # the unserialisable value comes last: part of the text is already written
    with pytest.raises(TypeError):
        configfile.write_json_atomic(
            old_file, {"config1": ["x" * 5000], "kaputt": {1, 2, 3}})
    assert _bytes(old_file) == before
    assert os.listdir(os.path.dirname(old_file)) == ["plotConfig.json"]


def test_interruption_in_the_middle_of_writing_leaves_the_old_file_untouched(
        old_file, monkeypatch):
    """Ctrl-C / a crash after half the text went out."""
    before = _bytes(old_file)
    seen = {}

    def half_then_abort(data, f, **kwargs):
        f.write('{"config1": [{"file_path": "ha')
        f.flush()
        seen["partial_files"] = sorted(os.listdir(os.path.dirname(old_file)))
        raise KeyboardInterrupt

    monkeypatch.setattr(configfile.json, "dump", half_then_abort)
    with pytest.raises(KeyboardInterrupt):
        configfile.write_json_atomic(old_file, {"neu": 1})
    # the half-written text went somewhere else than the config file ...
    assert len(seen["partial_files"]) == 2
    assert _bytes(old_file) == before
    # ... and that somewhere is gone again
    assert os.listdir(os.path.dirname(old_file)) == ["plotConfig.json"]


def test_failing_swap_leaves_the_old_file_untouched(old_file, monkeypatch):
    before = _bytes(old_file)

    def no_replace(src, dst):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(configfile.os, "replace", no_replace)
    with pytest.raises(OSError):
        configfile.write_json_atomic(old_file, {"neu": 1})
    assert _bytes(old_file) == before
    assert os.listdir(os.path.dirname(old_file)) == ["plotConfig.json"]


def test_swap_is_retried_while_the_target_is_briefly_locked(old_file, monkeypatch):
    """Windows: os.replace fails with PermissionError while another process
    holds the target open for a moment (virus scanner, second instance)."""
    real_replace, attempts, pauses = os.replace, [], []

    def locked_twice(src, dst):
        attempts.append(dst)
        if len(attempts) <= 2:
            raise PermissionError(13, "Access is denied")
        real_replace(src, dst)

    monkeypatch.setattr(configfile.os, "replace", locked_twice)
    monkeypatch.setattr(configfile.time, "sleep", pauses.append)
    configfile.write_json_atomic(old_file, {"neu": 1})
    assert len(attempts) == 3 and len(pauses) == 2
    assert configfile.read_object(old_file) == {"neu": 1}
    assert os.listdir(os.path.dirname(old_file)) == ["plotConfig.json"]


def test_permanently_locked_target_gives_up_and_keeps_the_old_file(
        old_file, monkeypatch):
    before = _bytes(old_file)

    def always_locked(src, dst):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(configfile.os, "replace", always_locked)
    monkeypatch.setattr(configfile.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        configfile.write_json_atomic(old_file, {"neu": 1})
    assert _bytes(old_file) == before
    assert os.listdir(os.path.dirname(old_file)) == ["plotConfig.json"]


def test_target_held_open_by_someone_else_is_never_left_half_written(
        old_file, monkeypatch):
    """A real open handle: Windows refuses the swap (old file stays), POSIX
    lets it through (new file complete). Never a mix, never a temp file."""
    before = _bytes(old_file)
    monkeypatch.setattr(configfile, "_REPLACE_RETRY_DELAYS", (0.01,))
    with open(old_file, "r", encoding="utf-8") as held:
        try:
            configfile.write_json_atomic(old_file, {"neu": 1})
            written = True
        except PermissionError:
            written = False
        held.read()
    if written:
        assert configfile.read_object(old_file) == {"neu": 1}
    else:
        assert _bytes(old_file) == before
    assert os.listdir(os.path.dirname(old_file)) == ["plotConfig.json"]


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0,
                    reason="root may write any file (os.access is always true)")
def test_write_protected_file_is_refused_and_untouched(old_file):
    before = _bytes(old_file)
    os.chmod(old_file, stat.S_IREAD)
    try:
        with pytest.raises(PermissionError):
            configfile.write_json_atomic(old_file, {"neu": 1})
        assert _bytes(old_file) == before
        assert os.listdir(os.path.dirname(old_file)) == ["plotConfig.json"]
    finally:
        os.chmod(old_file, stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_file_permissions_survive_the_swap(old_file):
    os.chmod(old_file, 0o640)
    configfile.write_json_atomic(old_file, {"neu": 1})
    assert stat.S_IMODE(os.stat(old_file).st_mode) == 0o640


def test_a_symbolic_link_is_written_through(tmp_path):
    real = tmp_path / "echt.json"
    real.write_text("{}", encoding="utf-8")
    link = tmp_path / "plotConfig.json"
    try:
        os.symlink(str(real), str(link))
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links not available here")
    configfile.write_json_atomic(str(link), {"neu": 1})
    assert os.path.islink(str(link))
    assert json.loads(real.read_text(encoding="utf-8")) == {"neu": 1}


# --------------------------------------------------------------------------- #
# both config writers use it
# --------------------------------------------------------------------------- #
def _fail_swap(monkeypatch):
    def no_replace(src, dst):
        raise OSError(5, "Input/output error")
    monkeypatch.setattr(configfile.os, "replace", no_replace)


def test_save_config_failure_keeps_the_previous_config(_isolated_config, monkeypatch):
    P.save_config(OLD["config1"], OLD["config2"])
    before = _bytes(_isolated_config)
    _fail_swap(monkeypatch)
    with pytest.raises(OSError):
        P.save_config([{"file_path": "neu.spe"}], [{"xlabel": "neu"}])
    assert _bytes(_isolated_config) == before
    assert os.listdir(os.path.dirname(_isolated_config)) == ["plotConfig.json"]


def test_store_write_failure_keeps_the_previous_config(_isolated_config, monkeypatch,
                                                       capsys):
    P.save_config(OLD["config1"], OLD["config2"])
    config_bridge.set_user_rois({"/x/a.spe": [(3, 5)]})
    before = _bytes(_isolated_config)
    _fail_swap(monkeypatch)
    config_bridge.add_recent_files(["neu.spe"])        # small setter: reports, no raise
    assert "could not write config store" in capsys.readouterr().out
    assert _bytes(_isolated_config) == before
    state = GuiState(rows=[SpectrumRow(file_path="neu.spe")],
                     settings=dict(P.EXTRA_CONFIG[0]))
    with pytest.raises(OSError):                       # save_state: the caller must know
        config_bridge.save_state(state)
    assert _bytes(_isolated_config) == before
    assert os.listdir(os.path.dirname(_isolated_config)) == ["plotConfig.json"]


# --------------------------------------------------------------------------- #
# an unreadable config is rescued, not overwritten
# --------------------------------------------------------------------------- #
CORRUPT = b'{"config1": [{"file_path": "wichtig.spe"}], "sessions": {"teuer": \xff\xfe kaputt'
RESCUE_NAME = re.compile(r"^plotConfig\.corrupt-\d{8}-\d{6}\.json$")


def _rescued_files(cfg):
    folder = os.path.dirname(cfg)
    return [os.path.join(folder, n) for n in sorted(os.listdir(folder))
            if n != os.path.basename(cfg)]


@pytest.mark.parametrize("writer", ["save_config", "recent", "save_state",
                                    "user_rois", "ui_prefs"])
def test_unreadable_config_is_moved_aside_before_the_first_write(
        _isolated_config, writer):
    cfg = _isolated_config
    _put(cfg, CORRUPT)
    # reading alone never touches it
    assert P.load_config() == (P.DEFAULT_CONFIG, P.EXTRA_CONFIG)
    assert config_bridge.get_recent_files() == []
    config_bridge.load_state()
    assert _bytes(cfg) == CORRUPT and _rescued_files(cfg) == []

    if writer == "save_config":
        P.save_config([{"file_path": "neu.spe"}], [dict(P.EXTRA_CONFIG[0])])
    elif writer == "recent":
        config_bridge.add_recent_files(["neu.spe"])
    elif writer == "save_state":
        config_bridge.save_state(GuiState(rows=[SpectrumRow(file_path="neu.spe")],
                                          settings=dict(P.EXTRA_CONFIG[0])))
    elif writer == "user_rois":
        config_bridge.set_user_rois({"/x/a.spe": [(1, 2)]})
    else:
        config_bridge.set_ui_prefs(dark=False)

    rescued = _rescued_files(cfg)
    assert len(rescued) == 1
    assert RESCUE_NAME.match(os.path.basename(rescued[0])), rescued
    assert _bytes(rescued[0]) == CORRUPT            # every byte of the old file
    assert isinstance(configfile.read_object(cfg), dict)   # and a sound new one
    # reported exactly once
    assert config_bridge.take_rescue_notices() == rescued
    assert config_bridge.take_rescue_notices() == []
    # later writes do not rescue again
    config_bridge.add_recent_files(["noch.spe"])
    assert _rescued_files(cfg) == rescued


@pytest.mark.parametrize("raw", [b"[1, 2, 3]", b'"nur ein Text"', b"{",
                                 b"\xff\xfe\x00\x01"])
def test_what_counts_as_unreadable(tmp_path, raw):
    cfg = str(tmp_path / "plotConfig.json")
    _put(cfg, raw)
    target = configfile.rescue_unreadable(cfg)
    assert target and _bytes(target) == raw and not os.path.exists(cfg)


@pytest.mark.parametrize("raw", [b"", b"  \r\n ", b"{}",
                                 b'\xef\xbb\xbf{"config1": [], "config2": [{}]}'])
def test_sound_empty_or_missing_files_are_not_rescued(tmp_path, raw):
    cfg = str(tmp_path / "plotConfig.json")
    assert configfile.rescue_unreadable(cfg) is None          # missing
    _put(cfg, raw)
    assert configfile.rescue_unreadable(cfg) is None
    assert _bytes(cfg) == raw and os.listdir(tmp_path) == ["plotConfig.json"]


def test_two_rescues_in_the_same_second_get_different_names(tmp_path):
    import time
    cfg = str(tmp_path / "plotConfig.json")
    now = time.strptime("2026-11-15 10:20:30", "%Y-%m-%d %H:%M:%S")
    _put(cfg, b"kaputt 1")
    first = configfile.rescue_unreadable(cfg, now=now)
    _put(cfg, b"kaputt 2")
    second = configfile.rescue_unreadable(cfg, now=now)
    assert os.path.basename(first) == "plotConfig.corrupt-20261115-102030.json"
    assert os.path.basename(second) == "plotConfig.corrupt-20261115-102030-2.json"
    assert _bytes(first) == b"kaputt 1" and _bytes(second) == b"kaputt 2"


def test_if_the_unreadable_file_cannot_be_moved_nothing_is_written(
        _isolated_config, monkeypatch):
    _put(_isolated_config, CORRUPT)
    _fail_swap(monkeypatch)
    with pytest.raises(OSError):
        P.save_config([{"file_path": "neu.spe"}], [dict(P.EXTRA_CONFIG[0])])
    config_bridge.add_recent_files(["neu.spe"])
    assert _bytes(_isolated_config) == CORRUPT
    assert _rescued_files(_isolated_config) == []


def test_rescue_name_follows_a_redirected_config(tmp_path):
    cfg = str(tmp_path / "Meine Einstellungen ä.JSON")
    _put(cfg, b"kaputt")
    target = configfile.rescue_unreadable(cfg)
    assert re.match(r"^Meine Einstellungen ä\.corrupt-\d{8}-\d{6}\.JSON$",
                    os.path.basename(target))
    assert os.path.dirname(target) == str(tmp_path)


# --------------------------------------------------------------------------- #
# load_config: copies of the defaults, narrow except
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("situation", ["no file", "unreadable", "modern keys only"])
def test_load_config_hands_out_copies_of_the_defaults(_isolated_config, situation):
    if situation == "unreadable":
        _put(_isolated_config, CORRUPT)
    elif situation == "modern keys only":
        config_bridge.set_ui_prefs(dark=False)
    defaults = copy.deepcopy((P.DEFAULT_CONFIG, P.EXTRA_CONFIG))
    config1, config2 = P.load_config()
    assert (config1, config2) == defaults
    config1[0]["file_path"] = "veraendert.spe"
    config1.append({"file_path": "mehr.spe"})
    config2[0]["automation_var"] = "Auto add"
    config2[0]["neu"] = 1
    assert (P.DEFAULT_CONFIG, P.EXTRA_CONFIG) == defaults
    assert P.load_config() == defaults


def test_defaults_are_unchanged_after_a_run_without_config_file(monkeypatch):
    """A whole headless run and a save on top of the defaults."""
    from plotspe import automation
    defaults = copy.deepcopy((P.DEFAULT_CONFIG, P.EXTRA_CONFIG))
    # what the capture tools do: load (no file yet), adjust, save
    cfg1, cfg2 = P.load_config()
    cfg1[0]["file_path"] = "a.spe"
    cfg2[0]["xlabel"] = "anders"
    P.save_config(cfg1, cfg2)
    os.remove(P.CONFIG_FILE)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", "a.spe", "b.SPE"])
    state = automation._state_from_args()
    assert state.settings == defaults[1][0]
    state.settings["automation_var"] = "Auto add"
    state.rows[0].label = "x"
    automation.run_automation()
    config_bridge.save_state(state)
    assert (P.DEFAULT_CONFIG, P.EXTRA_CONFIG) == defaults


def test_load_config_does_not_swallow_everything(monkeypatch):
    def interrupted(path):
        raise KeyboardInterrupt
    monkeypatch.setattr(configfile, "read_object", interrupted)
    with pytest.raises(KeyboardInterrupt):
        P.load_config()


def test_load_config_reads_a_file_with_byte_order_mark(_isolated_config):
    _put(_isolated_config,
         b'\xef\xbb\xbf{"config1": [{"file_path": "a.spe"}], "config2": [{"x": 1}]}')
    assert P.load_config() == ([{"file_path": "a.spe"}], [{"x": 1}])


# --------------------------------------------------------------------------- #
# closing the window: a failed save is reported
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _window(qapp):
    from plotspe.gui_modern.app import ModernWindow
    return ModernWindow(GuiState(rows=[SpectrumRow(file_path="a.spe")],
                                 settings=dict(P.EXTRA_CONFIG[0])))


def _record_warnings(monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = []
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda parent, title, text, *a: shown.append((title, text))))
    return shown


def test_close_tells_the_user_when_saving_fails(qapp, _isolated_config, monkeypatch):
    P.save_config(OLD["config1"], OLD["config2"])
    before = _bytes(_isolated_config)
    win = _window(qapp)
    win.xlabel.setText("geht verloren")
    shown = _record_warnings(monkeypatch)
    _fail_swap(monkeypatch)                 # e.g. the disk is full
    assert win.close() is True              # the window still closes
    assert len(shown) == 1
    title, text = shown[0]
    assert title == "Settings not saved"
    assert _isolated_config in text and "Input/output error" in text
    assert _bytes(_isolated_config) == before


def test_close_saves_silently_when_all_is_well(qapp, _isolated_config, monkeypatch):
    win = _window(qapp)
    win.xlabel.setText("bleibt erhalten")
    shown = _record_warnings(monkeypatch)
    assert win.close() is True
    assert shown == []
    assert config_bridge.load_state().settings["xlabel"] == "bleibt erhalten"


# --------------------------------------------------------------------------- #
# number of writes
# --------------------------------------------------------------------------- #
@pytest.fixture
def writes(monkeypatch):
    """Paths written through the one atomic writer, in order."""
    written, real = [], configfile.write_json_atomic

    def counting(path, data, indent=4):
        written.append(path)
        return real(path, data, indent=indent)

    monkeypatch.setattr(configfile, "write_json_atomic", counting)
    return written


def _full_state():
    a = os.path.abspath("tests/fixtures/mini.spe")
    state = GuiState(rows=[SpectrumRow(file_path=a, label="eins"),
                           SpectrumRow(file_path="b.SPE", enabled=False)],
                     settings=dict(P.EXTRA_CONFIG[0], xlabel="Kanal", gridcheck=True))
    state.add_user_roi(a, 10, 20)
    state.set_energy_cal(a, [1.0, 0.5])
    state.set_cal_points(a, [{"channel": 100.0, "channel_sigma": None,
                              "energy_kev": 661.66, "energy_sigma": None,
                              "label": "Cs-137"}])
    state.efficiency = {"mode": "curve", "curve": None, "points": [1, 2]}
    return state


def test_save_state_is_exactly_one_write(_isolated_config, writes):
    config_bridge.add_recent_files(["vorher.spe"])
    del writes[:]
    state = _full_state()
    config_bridge.save_state(state)
    assert writes == [_isolated_config]
    # ... and that one write holds everything, next to what was there before
    stored = configfile.read_object(_isolated_config)
    assert stored["recent_files"] == ["vorher.spe"]
    assert stored["config2"][0]["xlabel"] == "Kanal"
    assert [r["file_path"] for r in stored["config1"][:2]] == [
        state.rows[0].file_path, "b.SPE"]
    loaded = config_bridge.load_state()
    assert loaded.rows == state.rows
    assert loaded.settings == state.settings
    assert loaded.user_rois == state.user_rois
    assert loaded.energy_cal == state.energy_cal
    assert loaded.energy_cal_points == state.energy_cal_points
    assert loaded.efficiency == state.efficiency


def test_many_recent_files_are_one_write(_isolated_config, writes):
    files = [os.path.join("ordner", "f%d.spe" % i) for i in range(7)]
    config_bridge.add_recent_files(files)
    assert writes == [_isolated_config]
    assert config_bridge.get_recent_files() == files[::-1]
