"""A049: the packaged program and a pip installation run without manual work.

* Config location (``plotspe.core.config_location``): the source tree keeps
  ``plotConfig.json`` beside the program as before; a folder that cannot
  be written (frozen program, AppImage, Program Files, site-packages) sends
  it to the user's settings folder; ``PLOTSPE_CONFIG`` wins; About shows
  the path.
* gnuplot missing: the window starts with a note that does not block, the
  command line and the automation end a mode that needs gnuplot with a
  clear message and an exit code other than 0 — no traceback, nothing
  written; other modes are not affected. Since A057 this holds only where
  matplotlib is missing too (else it draws instead).
* ``plotspe --selftest``: green here; a missing gnuplot is a "HINWEIS"
  line, not missing, as long as matplotlib can plot (A056).
* The build spec: a second executable ``plotspe-cli`` with a console in
  the same onedir bundle, Qt's translations taken along.

Subprocesses get a time limit and their own NucDB user folder
(``XDG_DATA_HOME``), never the real one.
"""

import io
import json
import os
import shutil
import stat
import subprocess
import sys
import time

import pytest

import plotSPE as P
from plotspe import automation, cli, i18n, selftest
from plotspe.core import config_location as L
from plotspe.core import gnuplot_backend
from plotspe.gui_modern.state import GuiState, SpectrumRow
from tests.test_ui_layout_a027 import make_win, qapp  # noqa: F401

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")

#: a read-only folder only stops a normal user on POSIX
_POSIX_RO = pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="read-only folders need POSIX permissions and a non-root user")


def _slashed(path):
    return str(path).replace("\\", "/")


@pytest.fixture
def read_only(tmp_path):
    folder = tmp_path / "Programme" / "plotSPE"
    folder.mkdir(parents=True)
    folder.chmod(stat.S_IRUSR | stat.S_IXUSR)
    yield folder
    folder.chmod(stat.S_IRWXU)


def _env(tmp_path, **changes):
    """The environment of a subprocess: offscreen, UTF-8, its own NucDB
    user folder; *changes* set (a value None removes the variable)."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
               PYTHONIOENCODING="utf-8", PYTHONPATH=REPO,
               XDG_DATA_HOME=str(tmp_path / "xdg-data"))
    for key, value in changes.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def _run(args, env, cwd, timeout=120):
    return subprocess.run([sys.executable] + [str(a) for a in args], env=env,
                          cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", timeout=timeout)


# --------------------------------------------------------------------------- #
# 1. config location
# --------------------------------------------------------------------------- #
def test_the_source_tree_keeps_its_config_beside_the_program():
    loc = L.config_location(REPO, frozen=False, environ={})
    assert loc.kind == L.PROGRAM
    assert loc.path == _slashed(os.path.join(REPO, "plotConfig.json"))
    # the program computes the same folder as before A049
    assert P.app_path == _slashed(os.path.dirname(os.path.abspath(P.__file__)))


@_POSIX_RO
def test_a_frozen_program_in_a_read_only_folder_uses_the_user_folder(
        read_only, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(read_only / "plotSPE"))
    home = tmp_path / "home"
    folder = L.program_dir(P.__file__)
    assert folder == _slashed(read_only)
    loc = L.config_location(folder, environ={}, home=str(home),
                            system="Linux")
    assert loc.kind == L.USER
    assert loc.path == _slashed(home / ".config" / "plotSPE" /
                                "plotConfig.json")
    assert (home / ".config" / "plotSPE").is_dir()      # made for the save
    assert os.listdir(str(read_only)) == []


@_POSIX_RO
def test_a_read_only_source_or_existing_config_goes_to_the_user_folder(
        read_only, tmp_path):
    loc = L.config_location(str(read_only), frozen=False, environ={},
                            home=str(tmp_path), system="Linux")
    assert loc.kind == L.USER


@pytest.mark.parametrize("system, environ, expected", [
    ("Windows", {"APPDATA": "{r}"}, "{r}/plotSPE"),
    ("Windows", {}, "{h}/AppData/Roaming/plotSPE"),
    ("Darwin", {}, "{h}/Library/Application Support/plotSPE"),
    ("Linux", {"XDG_CONFIG_HOME": "{r}"}, "{r}/plotSPE"),
    ("Linux", {"XDG_CONFIG_HOME": "relative"}, "{h}/.config/plotSPE"),
    ("Linux", {}, "{h}/.config/plotSPE"),
])
def test_the_user_folder_per_platform(tmp_path, system, environ, expected):
    places = {"r": str(tmp_path / "roaming"), "h": str(tmp_path / "home")}
    environ = {k: v.format(**places) for k, v in environ.items()}
    got = L.user_config_dir(system, environ, places["h"])
    assert _slashed(got) == _slashed(expected.format(**places))


@pytest.mark.parametrize("frozen, system, existing, package, writable, kind", [
    (False, "Linux", False, False, True, L.PROGRAM),     # source tree
    (False, "Linux", False, True, True, L.USER),         # pip, site-packages
    (False, "Linux", False, False, False, L.USER),       # read-only source
    (True, "Windows", False, False, True, L.PROGRAM),    # portable folder
    (True, "Windows", False, False, False, L.USER),      # Program Files
    (True, "Linux", False, False, True, L.USER),         # packaged program
    (True, "Darwin", False, False, True, L.USER),        # .app bundle
    (True, "Linux", True, False, True, L.PROGRAM),       # its config is there
    (True, "Linux", True, False, False, L.USER),         # ... but read-only
])
def test_the_rule(tmp_path, frozen, system, existing, package, writable,
                  kind):
    folder = tmp_path / ("site-packages" if package else "plotSPE")
    folder.mkdir()
    if existing:
        (folder / "plotConfig.json").write_text("{}", encoding="utf-8")
    loc = L.config_location(str(folder), frozen=frozen, system=system,
                            environ={}, home=str(tmp_path / "home"),
                            writable=lambda path: writable)
    assert loc.kind == kind
    if kind == L.PROGRAM:
        assert loc.path == _slashed(folder / "plotConfig.json")
    else:
        assert loc.path.startswith(_slashed(tmp_path / "home"))


def test_plotspe_config_wins(tmp_path):
    target = str(tmp_path / "elsewhere" / "mine.json")
    loc = L.config_location(str(tmp_path), frozen=True, system="Linux",
                            environ={"PLOTSPE_CONFIG": target})
    assert (loc.path, loc.kind) == (target, L.ENVIRONMENT)


def test_the_writable_check_really_writes(tmp_path):
    assert L.is_writable_dir(str(tmp_path))
    assert os.listdir(str(tmp_path)) == []              # the probe is gone
    assert not L.is_writable_dir(str(tmp_path / "missing"))


_WHERE = ("import sys; sys.frozen = True; sys.executable = sys.argv[1]\n"
          "import plotSPE\n"
          "from plotspe.gui_modern import config_bridge\n"
          "print(plotSPE.CONFIG_FILE); print(plotSPE.CONFIG_LOCATION.kind)\n"
          "print(config_bridge.config_path())\n")


@_POSIX_RO
def test_the_program_takes_the_user_folder_when_frozen_read_only(
        read_only, tmp_path):
    """The whole start (plotSPE.py, the window's store): a frozen program
    in a read-only folder saves into $XDG_CONFIG_HOME/plotSPE."""
    xdg = tmp_path / "xdg-config"
    env = _env(tmp_path, PLOTSPE_CONFIG=None, XDG_CONFIG_HOME=str(xdg))
    proc = _run(["-c", _WHERE, str(read_only / "plotSPE")], env, REPO)
    assert proc.returncode == 0, proc.stderr
    path, kind, store = proc.stdout.splitlines()[-3:]
    assert path == _slashed(xdg / "plotSPE" / "plotConfig.json")
    assert (kind, store) == ("user", path)
    env["PLOTSPE_CONFIG"] = str(tmp_path / "set.json")
    proc = _run(["-c", _WHERE, str(read_only / "plotSPE")], env, REPO)
    assert proc.stdout.splitlines()[-3:] == [
        str(tmp_path / "set.json"), "environment", str(tmp_path / "set.json")]


def test_about_shows_where_the_settings_are(make_win, monkeypatch):
    from plotspe.gui_modern import config_bridge
    monkeypatch.setattr(gnuplot_backend, "gnuplot_version", lambda *a: "g 1")
    i18n.set_language("en")
    text = make_win()._about_html()
    assert "Settings: <code>%s</code>" % config_bridge.config_path() in text
    i18n.set_language("de")
    try:
        assert "Einstellungen: <code>" in make_win()._about_html()
    finally:
        i18n.set_language("en")


# --------------------------------------------------------------------------- #
# 2. gnuplot missing
# --------------------------------------------------------------------------- #
@pytest.fixture
def no_gnuplot(monkeypatch):
    """No gnuplot anywhere: an empty PATH (and no bundled one)."""
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(gnuplot_backend, "gnuplot_executable",
                        lambda: "gnuplot")


def test_the_missing_gnuplot_is_named_with_how_to_install_it(no_gnuplot):
    assert not gnuplot_backend.gnuplot_found()
    problem = gnuplot_backend.missing_gnuplot()
    assert "gnuplot could not be started" in problem
    assert str(gnuplot_backend.install_hint()) in problem
    assert "Installieren Sie gnuplot" in i18n.shown(problem, "de")
    for system, word in (("Windows", "gnuplot.info"), ("Darwin", "brew"),
                         ("Linux", "apt")):
        assert word in gnuplot_backend.install_hint(system)


@pytest.mark.skipif(shutil.which("gnuplot") is None, reason="no gnuplot")
def test_an_installed_gnuplot_is_no_problem():
    assert gnuplot_backend.missing_gnuplot() is None


def test_the_window_starts_with_a_note_that_does_not_block(
        make_win, qapp, monkeypatch, no_gnuplot):
    # A057: the box only where nothing can plot — without matplotlib too
    # (with matplotlib it draws instead: tests/test_ohne_gnuplot_a057.py)
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtWidgets import QApplication
    from plotspe.core import mpl_backend
    from plotspe.gui_modern import app as app_module
    monkeypatch.setattr(mpl_backend, "matplotlib_available", lambda: False)
    made = []
    monkeypatch.setattr(app_module, "build_app",
                        lambda argv=None: made.append(make_win()) or made[-1])
    monkeypatch.setattr(QApplication, "exec", lambda *a: 0)
    monkeypatch.setattr(app_module._nuclides, "preload", lambda: None)
    monkeypatch.setattr(QTimer, "singleShot", lambda *a: None)
    i18n.set_language("en")
    assert app_module.main([]) == 0
    win = made[0]
    note = win._gnuplot_note
    try:
        assert note.isVisible()
        assert note.windowModality() == Qt.WindowModality.NonModal
        assert "gnuplot could not be started" in note.text()
        assert "brew" in note.text() or "apt" in note.text() \
            or "gnuplot.info" in note.text()
        assert "gnuplot not found" in win.statusBar().currentMessage()
    finally:
        note.close()


@pytest.mark.skipif(shutil.which("gnuplot") is None, reason="no gnuplot")
def test_with_gnuplot_the_window_says_nothing(make_win):
    win = make_win()
    assert win._check_gnuplot() is None
    assert not hasattr(win, "_gnuplot_note")


def _mini(folder):
    shutil.copy2(os.path.join(FIXTURES, "mini.spe"), str(folder / "a.spe"))


def _no_matplotlib(tmp_path):
    """A folder for the front of PYTHONPATH whose ``matplotlib`` cannot be
    imported — a subprocess then has neither gnuplot (PATH="") nor
    matplotlib (A057: with matplotlib it would plot instead)."""
    folder = tmp_path / "ohne-mpl"
    (folder / "matplotlib").mkdir(parents=True)
    (folder / "matplotlib" / "__init__.py").write_text(
        "raise ImportError('no matplotlib here')\n", encoding="utf-8")
    return str(folder) + os.pathsep + REPO


def test_the_command_line_ends_plot_with_a_clear_message(tmp_path):
    _mini(tmp_path)
    proc = _run(["-m", "plotspe", "plot", "a.spe", "--format", "pdf"],
                _env(tmp_path, PATH="", PYTHONPATH=_no_matplotlib(tmp_path)),
                tmp_path)
    assert proc.returncode == cli.EXIT_ERROR
    assert "gnuplot could not be started" in proc.stderr
    assert str(gnuplot_backend.install_hint()) in proc.stderr   # what to do
    assert "Traceback" not in proc.stderr + proc.stdout
    assert not [n for n in os.listdir(str(tmp_path))
                if os.path.isfile(str(tmp_path / n)) and n != "a.spe"]


def test_the_command_line_needs_no_gnuplot_for_other_commands(tmp_path):
    _mini(tmp_path)
    proc = _run(["-m", "plotspe", "export", "csv", "a.spe"],
                _env(tmp_path, PATH=""), tmp_path)
    assert proc.returncode == cli.EXIT_OK, proc.stderr
    assert any(n.endswith(".csv") for n in os.listdir(str(tmp_path)))


def _automation_run(tmp_path, mode, **env):
    _mini(tmp_path)
    cfg = tmp_path / "cfg" / "plotConfig.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps({"config1": [], "config2": [dict(
        P.EXTRA_CONFIG[0], automation_var=mode, outputradio="pdf")]}),
        encoding="utf-8")
    return _run([os.path.join(REPO, "plotSPE.py"), str(tmp_path / "a.spe")],
                _env(tmp_path, PATH="", PLOTSPE_CONFIG=str(cfg), **env),
                tmp_path)


def test_the_automation_ends_auto_plot_with_a_clear_message(tmp_path):
    proc = _automation_run(tmp_path, "Auto plot",
                           PYTHONPATH=_no_matplotlib(tmp_path))
    assert proc.returncode == 1
    assert "gnuplot could not be started" in proc.stdout
    assert str(gnuplot_backend.install_hint()) in proc.stdout
    assert "Traceback" not in proc.stderr + proc.stdout
    assert not [n for n in os.listdir(str(tmp_path))
                if n.lower().endswith((".pdf", ".png"))]


def test_the_automation_runs_other_modes_without_gnuplot(tmp_path):
    proc = _automation_run(tmp_path, "Auto spe-to-csv")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "gnuplot" not in proc.stdout
    assert any(n.endswith(".csv") for n in os.listdir(str(tmp_path)))


def test_only_auto_plot_with_gnuplot_needs_it(no_gnuplot):
    def state(**settings):
        return GuiState(rows=[SpectrumRow(file_path="a.spe")],
                        settings=dict(P.EXTRA_CONFIG[0], **settings))
    # A057: matplotlib stands in for the missing gnuplot ...
    assert automation.gnuplot_problem(state(), "Auto plot") is None
    # ... so only without matplotlib too is it a problem
    from plotspe.core import mpl_backend
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(mpl_backend, "matplotlib_available", lambda: False)
        assert automation.gnuplot_problem(state(), "Auto plot") is not None
    assert automation.gnuplot_problem(state(outputradio="pgf"),
                                      "Auto plot") is None
    assert automation.gnuplot_problem(state(plot_engine="matplotlib"),
                                      "Auto plot") is None
    for mode in automation._DISPATCH:
        if mode != "Auto plot":
            assert automation.gnuplot_problem(state(), mode) is None, mode


# --------------------------------------------------------------------------- #
# 3. --selftest
# --------------------------------------------------------------------------- #
def _selftest(tmp_path, *args, **env):
    start = time.monotonic()
    proc = _run(["-m", "plotspe"] + list(args) + ["--selftest"],
                _env(tmp_path, **env), tmp_path, timeout=60)
    return proc, time.monotonic() - start


@pytest.mark.skipif(shutil.which("gnuplot") is None, reason="no gnuplot")
def test_the_selftest_is_green_here(tmp_path):
    proc, seconds = _selftest(tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    lines = proc.stdout.splitlines()
    assert lines[0].startswith("plotSPE ")
    points = lines[1:-1]
    assert len(points) == len(selftest.CHECKS)
    assert all(line.startswith("OK ") for line in points), proc.stdout
    for word in ("modules", "nuclide data", "gnuplot", "translations",
                 "Qt's own texts", "quick guides", "licence", "configuration",
                 "Qt: platform plugin 'offscreen'"):
        assert any(word in line for line in points), word
    assert lines[-1] == "Result: everything OK"
    assert seconds < 30


def test_the_selftest_notes_a_missing_gnuplot(tmp_path):
    # gnuplot is optional (A056): without it the self-test stays green and
    # says so in a note, with how to install it
    proc, _seconds = _selftest(tmp_path, "--lang", "de", PATH="")
    assert proc.returncode == 0, proc.stdout
    lines = proc.stdout.splitlines()
    gnuplot = [line for line in lines if " gnuplot " in line[:24]]
    assert len(gnuplot) == 1
    assert gnuplot[0].startswith("HINWEIS gnuplot nicht gefunden (optional")
    assert "matplotlib" in gnuplot[0]
    assert "Installieren Sie gnuplot" in gnuplot[0]
    assert "FEHLT" not in proc.stdout
    assert "Traceback" not in proc.stdout + proc.stderr
    assert lines[-1] == "Ergebnis: alles OK"


def test_the_gnuplot_check_follows_gnuplot(no_gnuplot, monkeypatch):
    from plotspe.core import mpl_backend
    ok, text = selftest.check_gnuplot()
    assert ok is None and "gnuplot could not be started" in text
    assert "optional" in text
    # without matplotlib either nothing can plot: then gnuplot is missing
    monkeypatch.setattr(mpl_backend, "matplotlib_available", lambda: False)
    ok, text = selftest.check_gnuplot()
    assert ok is False and "gnuplot not usable" in text


def test_a_note_does_not_count_as_missing():
    def good():
        return True, "fine"

    def optional():
        return None, "not there, optional"
    out = io.StringIO()
    i18n.set_language("en")
    assert selftest.run(out, checks=(good, optional)) == 0
    lines = out.getvalue().splitlines()
    assert lines[1] == "OK      fine"
    assert lines[2] == "NOTE    not there, optional"
    assert lines[-1] == "Result: everything OK"


def test_a_failing_check_is_missing_and_the_exit_code_one():
    def good():
        return True, "fine"

    def broken():
        raise RuntimeError("kaputt")
    out = io.StringIO()
    i18n.set_language("en")
    assert selftest.run(out, checks=(good,)) == 0
    out = io.StringIO()
    assert selftest.run(out, checks=(good, broken)) == 1
    lines = out.getvalue().splitlines()
    assert lines[1] == "OK      fine"             # the words line up
    assert lines[2].startswith("MISSING broken: RuntimeError: kaputt")
    assert lines[-1] == "Result: 1 × MISSING"


@_POSIX_RO
def test_the_config_check_finds_a_folder_that_cannot_be_written(
        read_only, monkeypatch):
    monkeypatch.setattr(P, "CONFIG_FILE", str(read_only / "plotConfig.json"))
    ok, text = selftest.check_config()
    assert not ok and str(read_only) in text


def test_the_module_list_covers_the_program():
    names = selftest.module_names()
    for name in selftest.ESSENTIAL_MODULES + ("plotspe.selftest",
                                               "plotspe.core.config_location"):
        assert name in names
    assert not [n for n in names if n.endswith("__main__")]


def test_the_launcher_runs_the_selftest_too(tmp_path):
    proc = _run([os.path.join(REPO, "plotSPE.py"), "--selftest"],
                _env(tmp_path, PATH=""), tmp_path, timeout=60)
    assert proc.returncode == 0                       # gnuplot is optional
    assert "NOTE    gnuplot not found (optional" in proc.stdout
    assert "Traceback" not in proc.stderr


# --------------------------------------------------------------------------- #
# 4. the build spec
# --------------------------------------------------------------------------- #
def _spec():
    with open(os.path.join(REPO, "packaging", "plotspe.spec"),
              encoding="utf-8") as f:
        return f.read()


def test_the_spec_builds_one_folder_with_a_console_program():
    spec = _spec()
    assert "COLLECT(" in spec and "exclude_binaries=True" in spec
    assert "name='plotspe-cli'" in spec and "console=True" in spec
    assert "entry_cli.py" in spec
    assert "qtbase_" in spec                          # Qt's own texts


def test_the_console_entry_is_the_command_line(tmp_path):
    proc = _run([os.path.join(REPO, "packaging", "entry_cli.py"), "--version"],
                _env(tmp_path), tmp_path, timeout=60)
    assert proc.returncode == 0
    assert proc.stdout.strip() == "plotspe %s" % __import__("plotspe").__version__
