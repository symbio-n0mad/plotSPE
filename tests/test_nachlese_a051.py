"""A051 — after A048 (and what A049/A050 left): Auto plot without a screen,
inputs given twice, .spe/.chn pairs, dead time, unknown modes, settings.

1. "Auto plot" for the window without a screen writes a PNG instead of
   waiting for ever (a subprocess with a time limit).
2. A file given twice (also on its own and through its folder) is used
   once, at its first place — a Subtract never takes a spectrum from itself.
3. A folder gives a .chn with its .spe of the same measurement once (the
   .spe), except in the conversion.
4. A live time longer than the real time: the dead time is shown as 0, with
   a note; rates and sums keep the times.
5. An unknown automation mode says so instead of a run that does nothing.
7. Missing settings take their defaults for a run; a read-only folder with
   a plotConfig.json is named; the self-test creates no folder; the quick
   guides travel with a wheel.
8. build.sh falls back to the tar.gz when the AppDir step fails.

Everything lives in ``tmp_path`` (config files hermetic, ``conftest.py``)."""
import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import types

import pytest

import plotSPE as P
from plotspe import automation, cli, i18n, selftest
from plotspe.core import chn, config_location, filetypes, gnuplot_backend
from plotspe.core.spe import dead_time, parse_file
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

DEFAULTS = P.EXTRA_CONFIG[0]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
HAVE_GNUPLOT = gnuplot_backend.gnuplot_found()
POSIX_BASH = sys.platform != "win32" and shutil.which("bash") is not None


def _copy(name, folder, as_name=None):
    path = os.path.join(str(folder), as_name or name)
    shutil.copyfile(os.path.join(FIXTURES, name), path)
    return path


def _state(*paths, **settings):
    s = dict(DEFAULTS, outputname="out", roicolor="#ff0000", eff_var="1")
    s.update(settings)
    return GuiState(rows=[SpectrumRow(file_path=p, color="#0000ff", label="L")
                          for p in paths], settings=s)


def _names(paths):
    return [os.path.basename(p) for p in paths]


def _config(tmp_path, **settings):
    cfg = tmp_path / "cfg" / "plotConfig.json"
    cfg.parent.mkdir(exist_ok=True)
    cfg.write_text(json.dumps({"config1": [], "config2": [
        dict(DEFAULTS, **settings)]}), encoding="utf-8")
    return cfg


def _kill_tree(proc):
    """End *proc* and everything it started (a gnuplot it left waiting)."""
    if os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    else:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True)
    proc.kill()


def _run_program(args, cfg, cwd, timeout=60, **env_changes):
    """plotSPE.py as a subprocess in a process group of its own: past
    *timeout* the whole group (also a gnuplot waiting for its window) is
    killed and the test fails — nothing is left running."""
    env = dict(os.environ, PLOTSPE_CONFIG=str(cfg), PYTHONIOENCODING="utf-8")
    for key, value in env_changes.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    cmd = [sys.executable, os.path.join(REPO, "plotSPE.py")] + [
        str(a) for a in args]
    group = ({"start_new_session": True} if os.name == "posix" else
             {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP})
    proc = subprocess.Popen(cmd, env=env, cwd=str(cwd),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", **group)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        proc.communicate()
        pytest.fail("plotSPE.py did not finish within %d s" % timeout)
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


#: the longest a gnuplot run inside a test may take (seconds)
GNUPLOT_LIMIT = 30


@pytest.fixture(autouse=True)
def _no_screen_and_a_time_limit(monkeypatch):
    """Every test runs without a display (no gnuplot window can open on
    this computer's screen, even when the code under test is broken), and
    every gnuplot the automation starts in-process ends within
    :data:`GNUPLOT_LIMIT` (also the window script, which would otherwise
    wait without a limit for its window to close)."""
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    real = automation.run_script

    def limited(commands, cwd=None, timeout=None):
        return real(commands, cwd=cwd,
                    timeout=min(timeout or GNUPLOT_LIMIT, GNUPLOT_LIMIT))
    monkeypatch.setattr(automation, "run_script", limited)


# --------------------------------------------------------------------------- #
# 1. Auto plot without a screen
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("environ, system, screen", [
    ({"DISPLAY": ":0"}, "Linux", True),
    ({"WAYLAND_DISPLAY": "wayland-0"}, "Linux", True),
    ({}, "Linux", False),
    ({"DISPLAY": ""}, "FreeBSD", False),
    ({}, "Windows", True),
    ({}, "Darwin", True),
    ({"DISPLAY": ":0", "QT_QPA_PLATFORM": "offscreen"}, "Linux", False),
    ({"QT_QPA_PLATFORM": "minimal"}, "Windows", False),
    ({"DISPLAY": ":0", "QT_QPA_PLATFORM": "xcb"}, "Linux", True),
])
def test_the_screen_rule(environ, system, screen):
    assert gnuplot_backend.screen_available(environ, system) is screen


@pytest.mark.skipif(not HAVE_GNUPLOT, reason="gnuplot not installed")
@pytest.mark.parametrize("qt", [None, "offscreen"])
def test_auto_plot_without_a_screen_writes_a_png(tmp_path, qt):
    """The window target, started with no display: a PNG within the time
    limit (before: gnuplot waited for its window for ever)."""
    spe = _copy("mini.spe", tmp_path)
    cfg = _config(tmp_path, automation_var="Auto plot",
                  outputradio="interactive window", outputname="plot")
    proc = _run_program([spe], cfg, tmp_path, timeout=60, DISPLAY=None,
                        WAYLAND_DISPLAY=None, QT_QPA_PLATFORM=qt)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    png = os.path.join(str(tmp_path), "plot.png")
    assert os.path.getsize(png) > 0
    with open(png, "rb") as f:
        assert f.read(8) == b"\x89PNG\r\n\x1a\n"
    assert "no screen here" in proc.stdout
    assert "Auto plot: wrote %s" % png in proc.stdout


@pytest.mark.skipif(not HAVE_GNUPLOT, reason="gnuplot not installed")
def test_multiple_plots_without_a_screen_follow_the_png_names(
        tmp_path, monkeypatch, capsys):
    a = _copy("mini.spe", tmp_path)
    b = _copy("mini2.spe", tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(automation, "screen_available", lambda: False)
    state = _state(a, b, outputradio="interactive window",
                   plotway="Multiple plots channels")
    assert automation._run_plot(state) is True
    assert state.get("outputradio") == "interactive window"   # untouched
    for name in ("mini.png", "mini2.png"):
        assert os.path.getsize(str(tmp_path / name)) > 0
    out = capsys.readouterr().out
    assert out.count("Auto plot: wrote") == 2


@pytest.mark.skipif(not HAVE_GNUPLOT, reason="gnuplot not installed")
def test_the_command_line_window_plot_without_a_screen(tmp_path, monkeypatch,
                                                       capsys):
    spe = _copy("mini.spe", tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(automation, "screen_available", lambda: False)
    assert cli.main(["plot", spe, "--format", "window", "-o", "fig"]) == 0
    assert os.path.getsize(str(tmp_path / "fig.png")) > 0
    assert "fig.png" in capsys.readouterr().out


def test_no_screen_in_german(tmp_path, monkeypatch, capsys):
    spe = _copy("mini.spe", tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(automation, "screen_available", lambda: False)
    seen = []

    def fake_run_script(commands, cwd=None, timeout=None):
        seen.append((list(commands), timeout))

        class Done:
            returncode, stdout, stderr = 1, "", ""
        return Done()

    monkeypatch.setattr(automation, "run_script", fake_run_script)
    previous = i18n.get_language()
    i18n.set_language("de")
    try:
        automation._run_plot(_state(spe, outputradio="interactive window"))
    finally:
        i18n.set_language(previous)
    (cmds, timeout), = seen
    assert "pause mouse close" not in cmds and timeout is not None
    assert any(c.startswith("set terminal pngcairo") for c in cmds)
    assert "kein Bildschirm" in capsys.readouterr().out


# --------------------------------------------------------------------------- #
# 2. a file given twice
# --------------------------------------------------------------------------- #
def test_file_and_its_folder_give_the_file_once(tmp_path, capsys):
    folder = tmp_path / "m"
    folder.mkdir()
    a = _copy("mini2.spe", folder)
    b = _copy("mini.spe", folder)
    got = P.automation_inputs([a, str(folder)], "Auto subtract (>= 0)")
    assert got == [a, b]                       # first place kept
    assert "given twice, used once: %s" % a in capsys.readouterr().out


def test_the_same_file_twice_and_another_spelling(tmp_path, monkeypatch):
    a = _copy("mini.spe", tmp_path)
    monkeypatch.chdir(tmp_path)
    dup = []
    got = filetypes.unique_paths([a, "mini.spe", os.path.join(".", "mini.spe")],
                                 dup)
    assert got == [a] and dup == ["mini.spe", os.path.join(".", "mini.spe")]


def test_subtract_with_its_own_folder_never_subtracts_itself(tmp_path,
                                                            monkeypatch):
    folder = tmp_path / "m"
    folder.mkdir()
    a = _copy("mini2.spe", folder)
    b = _copy("mini.spe", folder)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["subtract", a, str(folder), "--keep-negatives", "-o",
                     "diff"]) == 0
    assert cli.main(["subtract", a, b, "--keep-negatives", "-o", "ab"]) == 0
    assert cli.main(["subtract", a, b, a, "--keep-negatives", "-o",
                     "aba"]) == 0          # a given twice: used once, too
    got = parse_file(str(tmp_path / "diff.spe"))[9]
    assert got == parse_file(str(tmp_path / "ab.spe"))[9]      # a - b
    assert got == parse_file(str(tmp_path / "aba.spe"))[9]     # not a - b - a
    assert any(float(c) != 0 for c in got)


def test_add_of_the_same_file_twice_needs_a_second_spectrum(tmp_path,
                                                            monkeypatch,
                                                            capsys):
    a = _copy("mini.spe", tmp_path)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["add", a, a, "-o", "sum"]) != 0
    assert not os.path.exists(str(tmp_path / "sum.spe"))
    assert "given twice, used once" in capsys.readouterr().out


def test_the_window_takes_a_dropped_file_once():
    from plotspe.gui_modern.app import _skipped_note, _spectrum_inputs
    a = os.path.join(FIXTURES, "mini.spe")
    skipped = []
    spectra, configs = _spectrum_inputs([a, a], skipped)
    assert spectra == [a] and configs == []
    assert skipped == [(a, "duplicate", None)]
    assert _skipped_note(skipped) == "1 file(s) given twice, taken once: mini.spe"


# --------------------------------------------------------------------------- #
# 3. a .spe and its .chn of the same measurement
# --------------------------------------------------------------------------- #
@pytest.fixture
def pair(tmp_path):
    """A folder with x.spe, its conversion x.Chn and an unrelated y.spe."""
    folder = tmp_path / "pair"
    folder.mkdir()
    spe = _copy("mini.spe", folder, "x.spe")
    chn_path = chn.convert_spe_to_chn(spe, str(folder / "x.Chn"))
    other = _copy("mini2.spe", folder, "y.spe")
    return folder, spe, chn_path, other


def test_a_folder_gives_a_pair_of_one_measurement_once(pair):
    folder, spe, chn_path, other = pair
    twins = []
    got = filetypes.expand_folders([str(folder)], filetypes.SPECTRUM,
                                   twins=twins)
    assert got == [spe, other]
    assert twins == [(chn_path, spe)]
    # without the list (the conversion) both are there
    assert _names(filetypes.expand_folders(
        [str(folder)], filetypes.SPECTRUM)) == ["x.Chn", "x.spe", "y.spe"]


def test_a_pair_with_other_counts_counts_twice(pair):
    folder, spe, chn_path, _other = pair
    with open(spe, encoding="utf-8") as f:
        text = f.read()
    with open(spe, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("       8\n", "       9\n", 1))
    twins = []
    got = filetypes.expand_folders([str(folder)], filetypes.SPECTRUM,
                                   twins=twins)
    assert _names(got) == ["x.Chn", "x.spe", "y.spe"] and twins == []


def test_the_automation_names_the_pair_but_the_conversion_keeps_it(
        pair, capsys):
    folder, spe, chn_path, other = pair
    assert P.automation_inputs([str(folder)], "Auto add") == [spe, other]
    assert "skipped: %s (same measurement as x.spe)" % chn_path in (
        capsys.readouterr().out)
    got = P.automation_inputs([str(folder)], "Auto spe/chn convert")
    assert _names(got) == ["x.Chn", "x.spe", "y.spe"]


def test_the_window_names_the_pair(pair):
    from plotspe.gui_modern.app import _skipped_note, _spectrum_inputs
    folder, spe, chn_path, other = pair
    skipped = []
    spectra, _configs = _spectrum_inputs([str(folder)], skipped)
    assert spectra == [spe, other]
    assert _skipped_note(skipped).startswith("1 .chn file(s) left out")


# --------------------------------------------------------------------------- #
# 4. live time longer than real time
# --------------------------------------------------------------------------- #
@pytest.fixture
def longer(tmp_path):
    """mini.spe with live 120 s, real 110 s (a faulty file)."""
    path = str(tmp_path / "long.spe")
    with open(os.path.join(FIXTURES, "mini.spe"), encoding="utf-8") as f:
        text = f.read()
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("100 110", "120 110"))
    return path


def test_dead_time_is_never_negative():
    assert dead_time(100, 110) == (10, False)
    assert dead_time(120, 110) == (0, True)
    assert dead_time(5.5, 5.5) == (0.0, False)


def test_the_metadata_show_dead_time_zero_with_a_note(longer):
    normal = os.path.join(FIXTURES, "mini.spe")
    report = driver.metadata(_state(longer, normal))
    text = report["combined_string"]
    assert "dead:0 average-dead%:0.0" in text
    assert "dead:-" not in text and "dead%:-" not in text
    assert ("long.spe: the live time (120 s) is longer than the real time "
            "(110 s) — dead time shown as 0") in text
    assert "dead:10 average-dead%:9.091" in text          # unchanged
    assert report["deadtime"] == 10                        # 0 + 10
    assert report["sum_live"] == 220 and report["sum_real"] == 220
    assert all(info.count("dead: -") == 0 for info in report["per_file_info"])


def test_the_workbook_shows_zero_and_keeps_the_times(longer, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    sys.path.insert(0, os.path.join(REPO, "tests"))
    try:
        from xlsx_eval import Evaluator
    finally:
        sys.path.pop(0)
    normal = _copy("mini.spe", tmp_path, "normal.spe")
    paths = driver.make_xlsx(_state(longer, normal))
    evs = [Evaluator(openpyxl.load_workbook(p)) for p in paths]
    assert evs[0].name("DeadTimePct") == 0
    assert evs[0].name("LiveTime") == 120 and evs[0].name("RealTime") == 110
    assert evs[1].name("DeadTimePct") == pytest.approx(100 * 10 / 110)


def test_the_decay_dialog_shows_zero(longer):
    from plotspe.gui_modern.decay_ui import DecayDialog
    fake = types.SimpleNamespace(
        area={"lo": 2, "hi": 4, "net": 10.0, "net_sigma": None,
              "centroid_kev": None, "source": ""},
        _times=types.SimpleNamespace(live_time=120.0, real_time=110.0),
        path=longer, _label=lambda: "peak", _source=lambda: "")
    text = DecayDialog._info_text(fake)
    assert "dead time 0.00 %" in text and "-9.09" not in text
    assert "longer than the real time" in text


# --------------------------------------------------------------------------- #
# 5. an unknown automation mode
# --------------------------------------------------------------------------- #
def test_an_unknown_mode_with_a_folder_says_so(tmp_path):
    folder = tmp_path / "m"
    folder.mkdir()
    _copy("mini.spe", folder)
    cfg = _config(tmp_path, automation_var="Auto something old")
    proc = _run_program([folder], cfg, tmp_path, timeout=60,
                        QT_QPA_PLATFORM="offscreen")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "Unknown automation 'Auto something old' — nothing done" in (
        proc.stdout)
    assert os.listdir(str(folder)) == ["mini.spe"]


# --------------------------------------------------------------------------- #
# 7. settings, config location, self-test, quick guides
# --------------------------------------------------------------------------- #
def test_a_run_fills_missing_settings_with_the_defaults(tmp_path):
    spe = _copy("mini.spe", tmp_path)
    settings = dict(DEFAULTS)
    del settings["offset_var"], settings["xoffset_var"], settings["plotway"]
    state = automation.state_for_run([spe], [], [settings])
    assert state.get("offset_var") == "0" and state.get("plotway") == (
        DEFAULTS["plotway"])
    driver.build_data_columns(state, [spe])         # before: float(None)
    assert "offset_var" not in settings             # the config untouched


@pytest.mark.skipif(not HAVE_GNUPLOT, reason="gnuplot not installed")
def test_auto_plot_with_a_config_without_offset_var(tmp_path):
    spe = _copy("mini.spe", tmp_path)
    settings = dict(DEFAULTS, automation_var="Auto plot", outputradio="png",
                    outputname="plot")
    del settings["offset_var"]
    cfg = tmp_path / "plotConfig.json"
    cfg.write_text(json.dumps({"config1": [], "config2": [settings]}),
                   encoding="utf-8")
    before = cfg.read_bytes()
    proc = _run_program([spe], cfg, tmp_path, timeout=60,
                        QT_QPA_PLATFORM="offscreen")
    assert proc.returncode == 0 and "error" not in proc.stdout.lower(), (
        proc.stdout + proc.stderr)
    assert os.path.getsize(str(tmp_path / "plot.png")) > 0
    assert cfg.read_bytes() == before


def _read_only_location(tmp_path):
    program = tmp_path / "program"
    program.mkdir()
    (program / "plotConfig.json").write_text("{}", encoding="utf-8")
    return config_location.config_location(
        str(program), frozen=True, system="Linux", environ={},
        home=str(tmp_path / "home"), writable=lambda folder: False)


def test_a_read_only_config_beside_the_program_is_named(tmp_path):
    loc = _read_only_location(tmp_path)
    assert loc.kind == config_location.USER
    assert loc.unused.endswith("program/plotConfig.json")
    note = config_location.elsewhere_note(loc)
    i18n.set_language("en")
    text = i18n.shown(note)
    assert loc.unused in text and loc.path in text
    assert "cannot be written" in text
    # once the program has saved its settings there: nothing more to say
    with open(loc.path, "w", encoding="utf-8") as f:
        f.write("{}")
    assert config_location.elsewhere_note(loc) is None


def test_a_writable_folder_names_nothing(tmp_path):
    program = tmp_path / "program"
    program.mkdir()
    (program / "plotConfig.json").write_text("{}", encoding="utf-8")
    loc = config_location.config_location(str(program), environ={})
    assert loc.kind == config_location.PROGRAM and loc.unused is None
    assert config_location.elsewhere_note(loc) is None


def test_the_automation_and_the_window_say_it(tmp_path, monkeypatch, capsys):
    loc = _read_only_location(tmp_path)
    monkeypatch.setattr(P, "CONFIG_LOCATION", loc)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", "x.spe"])
    automation._say_config_elsewhere()
    assert loc.path in capsys.readouterr().out
    # with a .json among the arguments its settings count: nothing said
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", "x.spe", "c.json"])
    automation._say_config_elsewhere()
    assert capsys.readouterr().out == ""
    from plotspe.gui_modern.app import ModernWindow
    shown = []
    fake = types.SimpleNamespace(_notify=lambda text, ms: shown.append(text))
    assert ModernWindow._report_config_elsewhere(fake) == shown[0]
    assert loc.path in shown[0]


def test_the_config_check_creates_no_folder(tmp_path, monkeypatch):
    missing = tmp_path / "not" / "there"
    monkeypatch.setattr(P, "CONFIG_FILE", str(missing / "plotConfig.json"))
    ok, text = selftest.check_config()
    assert not ok and str(missing) in text
    assert not os.path.exists(str(tmp_path / "not"))
    monkeypatch.setattr(P, "CONFIG_FILE", str(tmp_path / "plotConfig.json"))
    ok, _text = selftest.check_config()
    assert ok and not os.path.exists(str(tmp_path / "plotConfig.json"))


def _pyproject():
    import tomllib
    with open(os.path.join(REPO, "pyproject.toml"), "rb") as f:
        return tomllib.load(f)


def test_the_wheel_takes_every_quick_guide_along():
    data_files = _pyproject()["tool"]["setuptools"]["data-files"]
    from plotspe.gui_modern import app
    target = "/".join(app.INSTALLED_GUIDES)
    guides = sorted(os.path.relpath(p, REPO).replace(os.sep, "/") for p in
                    glob.glob(os.path.join(REPO, "docs", "user-guide*.md")))
    assert guides and sorted(data_files[target]) == guides


class _Entry:
    """A file of an installed distribution (importlib.metadata.PackagePath)."""

    def __init__(self, root, rel):
        self.parts = tuple(rel.split("/"))
        self._path = os.path.join(root, *rel.split("/")[2:])

    def locate(self):
        return self._path


def test_a_pip_installation_finds_its_quick_guides(tmp_path, monkeypatch):
    from importlib import metadata
    from plotspe.gui_modern import app
    share = tmp_path / "share" / "plotspe" / "docs"
    share.mkdir(parents=True)
    for name in ("user-guide.md", "user-guide.de.md"):
        shutil.copyfile(os.path.join(REPO, "docs", name), str(share / name))
    files = [_Entry(str(tmp_path), "../../share/plotspe/docs/" + name)
             for name in ("user-guide.md", "user-guide.de.md")]
    monkeypatch.setattr(metadata, "distribution",
                        lambda name: types.SimpleNamespace(files=files))
    empty = tmp_path / "site-packages-docs"          # no docs/ beside
    empty.mkdir()
    monkeypatch.setattr(app, "_docs_dir", lambda: str(empty))
    assert app.guides_dir() == str(share)
    assert app.user_guide_path("de") == str(share / "user-guide.de.md")
    ok, text = selftest.check_quick_guides()
    assert ok, text
    # without them the self-test still says what is missing
    monkeypatch.setattr(metadata, "distribution",
                        lambda name: types.SimpleNamespace(files=[]))
    assert not selftest.check_quick_guides()[0]


# --------------------------------------------------------------------------- #
# 8. build.sh and the workflow
# --------------------------------------------------------------------------- #
FAKE_PYTHON = r"""#!/usr/bin/env bash
case "$*" in
  "-c import sphinx") exit 1 ;;
  "-m pip"*|"-m PyInstaller"*) exit 0 ;;
  "packaging/collect_licenses.py --check dist/plotSPE") exit 0 ;;
  "packaging/collect_licenses.py --gnuplot") echo "NOTE: gnuplot is not bundled" ;;
  "packaging/make_package.py arch") echo x86_64 ;;
  "packaging/make_package.py appdir"*) echo "ERROR: no icon" >&2; exit 1 ;;
  "packaging/make_package.py tarball")
      mkdir -p dist; echo t > dist/plotSPE-2.0-linux-x86_64.tar.gz
      echo dist/plotSPE-2.0-linux-x86_64.tar.gz ;;
  *) echo "unexpected: $*" >&2; exit 3 ;;
esac
"""

FAKE_CLI = "#!/usr/bin/env bash\necho \"self-test $*\"\nexit 0\n"


@pytest.mark.skipif(not POSIX_BASH or not sys.platform.startswith("linux"),
                    reason="build.sh runs on Linux")
def test_build_sh_falls_back_to_the_tarball_when_the_appdir_fails(tmp_path):
    root = tmp_path / "repo"
    (root / "packaging").mkdir(parents=True)
    shutil.copyfile(os.path.join(REPO, "packaging", "build.sh"),
                    str(root / "packaging" / "build.sh"))
    cli_path = root / "dist" / "plotSPE" / "plotspe-cli"
    cli_path.parent.mkdir(parents=True)
    cli_path.write_text(FAKE_CLI, encoding="utf-8")
    cli_path.chmod(0o755)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "python"
    fake.write_text(FAKE_PYTHON, encoding="utf-8")
    fake.chmod(0o755)
    env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
               APPIMAGETOOL="/bin/false")
    proc = subprocess.run(["bash", str(root / "packaging" / "build.sh")],
                          env=env, capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "the AppDir could not be made" in out
    assert "packed the program folder instead" in out
    assert "self-test --selftest" in out
    assert (root / "dist" / "plotSPE-2.0-linux-x86_64.tar.gz").is_file()


def test_the_workflow_runs_build_sh_through_bash():
    with open(os.path.join(REPO, ".github", "workflows", "package.yml"),
              encoding="utf-8") as f:
        text = f.read()
    assert "run: bash packaging/build.sh" in text
