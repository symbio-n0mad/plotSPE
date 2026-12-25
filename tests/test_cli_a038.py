"""A038 — the command line ``plotspe``: every automation mode as a command with
explicit options, without Qt, with the automation's outputs byte for byte.

* ``--help``/``--version`` and every command's ``--help`` run with PySide6 (and
  matplotlib) blocked; a command runs without Qt, too.
* Every mode of ``automation._DISPATCH`` has a command (table
  ``cli.COMMANDS``) or a reason (``cli.NOT_A_COMMAND``).
* The commands write the automation goldens (``tools/regression/auto_goldens``
  ENTRIES, ``tests/golden/batch_eval``) and, for the modes without a golden,
  the same files as the automation run with the same parameters.
* A missing required parameter or an unusable input: message on stderr,
  exit code != 0, nothing written; an existing output is never overwritten.
* pyproject.toml: entry points on existing functions, the version in one
  place (About and ``--version`` show the same).

All files live in ``tmp_path`` (config hermetic, ``conftest.py``)."""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

import plotSPE as P
import plotspe
from plotspe import automation, cli
from plotspe.core import batch_eval as B
from plotspe.core import decay
from plotspe.gui_modern.state import GuiState, user_roi_key
from tools.regression import auto_goldens
from tools.regression.goldcmp import same_file

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "tests" / "fixtures"
DEFAULTS = P.EXTRA_CONFIG[0]
WHEN = datetime(2026, 12, 2, 9, 30)

sys.path.insert(0, str(REPO / "tests"))
from test_automation_a031 import (  # noqa: E402
    DECAY_COUNTS, PEAKS, _gauss, _line_entry, _write_spe)
from test_batch_eval_output import (  # noqa: E402
    GOLDEN as BATCH_GOLDEN, PEAK_SETTINGS, ROI_SETTINGS, VERSION,
    WHEN as BATCH_WHEN, _inputs)


@pytest.fixture
def fixed(monkeypatch):
    """The time of the run (time-stamped output names)."""
    monkeypatch.setattr(automation, "_now", lambda: WHEN)
    monkeypatch.setattr(B, "_now", lambda: WHEN)


def _names(folder):
    return sorted(os.listdir(str(folder)))


def _run(*args):
    return cli.main([str(a) for a in args])


# --------------------------------------------------------------------------- #
# without Qt
# --------------------------------------------------------------------------- #
#: run in a fresh interpreter: PySide6 and matplotlib cannot be imported
_BLOCKED = """
import sys
sys.modules['PySide6'] = None
sys.modules['matplotlib'] = None
from plotspe import cli
codes = {}
for argv in %r:
    try:
        codes[' '.join(argv)] = cli.main(argv)
    except SystemExit as exc:
        codes[' '.join(argv)] = exc.code
light = not any(m in sys.modules for m in ('numpy', 'plotspe.automation',
                                           'plotspe.core'))
print('CODES', codes)
print('LIGHT', light)
"""


def _commands():
    return sorted({c for c, _f, _m in cli.COMMANDS})


def _blocked(argvs, cwd=None):
    env = dict(os.environ, PYTHONPATH=str(REPO))
    lauf = subprocess.run(
        [sys.executable, "-c", _BLOCKED % (argvs,)], cwd=str(cwd or REPO),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, timeout=120)
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    codes = re.search(r"^CODES (.*)$", lauf.stdout, re.M).group(1)
    return ast.literal_eval(codes), "LIGHT True" in lauf.stdout, lauf


def test_help_and_version_without_qt():
    argvs = [["--help"], ["--version"]] + [
        c.split() + ["--help"] for c in _commands()] + [["export", "--help"],
                                                        ["evaluate", "--help"]]
    codes, light, lauf = _blocked(argvs)
    assert codes == {" ".join(a): 0 for a in argvs}, codes
    # help and version load nothing of the program (no core, no numpy)
    assert light, lauf.stdout
    assert "plotspe %s" % plotspe.__version__ in lauf.stdout


def test_commands_run_without_qt(tmp_path):
    for name in ("mini.spe", "mini2.spe"):
        shutil.copyfile(str(FIXTURES / name), str(tmp_path / name))
    codes, _light, lauf = _blocked(
        [["add", "mini.spe", "mini2.spe", "-o", "sum"],
         ["export", "csv", "mini.spe"], ["roi-count", "mini.spe", "-o", "r"]],
        cwd=tmp_path)
    assert set(codes.values()) == {0}, lauf.stdout + lauf.stderr
    assert _names(tmp_path) == ["mini.csv", "mini.spe", "mini2.spe", "r.txt",
                                "sum.spe"]


def test_import_plotspe_stays_light():
    lauf = subprocess.run(
        [sys.executable, "-c", "import sys, plotspe, plotspe.cli, "
         "plotspe.gui_modern; print(sorted(m for m in ('PySide6', 'numpy', "
         "'matplotlib', 'plotspe.gui_modern.app') if m in sys.modules))"],
        cwd=str(REPO), capture_output=True, text=True, timeout=60)
    assert lauf.stdout.strip() == "[]", lauf.stdout + lauf.stderr


def test_python_m_plotspe_is_the_command_line():
    lauf = subprocess.run([sys.executable, "-m", "plotspe", "--version"],
                          cwd=str(REPO), capture_output=True, text=True,
                          timeout=60)
    assert lauf.returncode == 0
    assert lauf.stdout.strip() == "plotspe %s" % plotspe.__version__


def test_no_command_and_wrong_options_are_usage_errors(capsys):
    assert _run() == cli.EXIT_USAGE
    assert _run("export") == cli.EXIT_USAGE
    assert _run("add", "--nosuch", "a.spe") == cli.EXIT_USAGE
    assert _run("--lang", "de", "add", "a.spe") == cli.EXIT_USAGE
    assert "usage: plotspe" in capsys.readouterr().err


# --------------------------------------------------------------------------- #
# every mode has a command
# --------------------------------------------------------------------------- #
def test_every_mode_has_a_command_or_a_reason():
    modes = [m for _c, _f, m in cli.COMMANDS]
    assert len(modes) == len(set(modes))
    assert set(modes) | set(cli.NOT_A_COMMAND) == set(automation._DISPATCH)
    assert not set(modes) & set(cli.NOT_A_COMMAND)
    for mode, reason in cli.NOT_A_COMMAND.items():
        assert isinstance(reason, str) and reason.strip(), mode


@pytest.mark.parametrize("command, flags, mode", cli.COMMANDS)
def test_command_and_flags_run_their_mode(command, flags, mode):
    args = cli.build_parser().parse_args(
        command.split() + flags.split() + ["a.spe"])
    assert cli.mode_of(args) == mode


# --------------------------------------------------------------------------- #
# the outputs: the automation goldens, byte for byte
# --------------------------------------------------------------------------- #
#: auto_goldens key -> the command line doing the same
GOLDEN_COMMANDS = {
    "add": ["add", "{M1}", "{M2}", "-o", "g_add"],
    "sub0": ["subtract", "{M1}", "{M2}", "-o", "g_sub0"],
    "subneg": ["subtract", "--keep-negatives", "{M1}", "{M2}", "-o",
               "g_subneg"],
    "csv": ["export", "csv", "{M1}", "{M2}"],
    "hdtv": ["export", "hdtv", "{M1}"],
    "roi": ["roi-count", "{M1}", "{M2}", "-o", "g_roi"],
    "csv_eff": ["export", "csv", "{M1}", "--efficiency", "2",
                "--divide-livetime"],
    "roi_eff": ["roi-count", "{M1}", "{M2}", "-o", "g_roi_eff",
                "--efficiency", "2", "--divide-livetime"],
    "add_aligned": ["add", "--energy-aligned", "{M1}", "{M2}", "-o",
                    "g_add_al"],
    "sub_aligned": ["subtract", "--energy-aligned", "--keep-negatives",
                    "{M1}", "{M2}", "-o", "g_sub_al"],
    "sub_ratio": ["subtract", "--keep-negatives", "{M1}", "{M3}", "-o",
                  "g_sub_ratio"],
    "roi_lt": ["roi-count", "{M1}", "{M3}", "-o", "g_roi_lt",
               "--divide-livetime"],
    "spe2chn": ["convert", "{M2}", "{M3}"],
    "chn2spe": ["convert", "{CONV_CHN}"],
    "rebin3": ["rebin", "{M1}", "--factor", "3"],
    "convert_mixed": ["convert", "{M3}", "{CONV}"],
}
_ENTRIES = {e["key"]: e for e in auto_goldens.ENTRIES}


def test_every_golden_of_the_automation_has_its_command():
    assert set(GOLDEN_COMMANDS) == set(_ENTRIES)


@pytest.mark.parametrize("key", sorted(GOLDEN_COMMANDS))
def test_command_writes_the_golden(key, tmp_path, monkeypatch, capsys):
    entry = _ENTRIES[key]
    shutil.copytree(str(FIXTURES), str(tmp_path / "tests" / "fixtures"))
    monkeypatch.chdir(tmp_path)
    names = {n: getattr(auto_goldens, n) for n in
             ("M1", "M2", "M3", "CONV", "CONV_CHN")}
    argv = [a.format(**names) for a in GOLDEN_COMMANDS[key]]
    assert cli.mode_of(cli.build_parser().parse_args(argv)) == entry["mode"]
    assert _run(*argv) == cli.EXIT_OK, capsys.readouterr()
    out = capsys.readouterr().out
    for output in entry["outputs"]:
        golden = REPO / auto_goldens.GOLD / key / os.path.basename(output)
        written = tmp_path / output
        assert written.is_file(), output
        if output.lower().endswith(".chn"):
            assert written.read_bytes() == golden.read_bytes(), output
        else:
            assert same_file(str(written), str(golden)), output
        # every written path on the console
        assert "Written: %s" % os.path.abspath(str(written)) in out


@pytest.mark.parametrize("settings, golden", [
    (PEAK_SETTINGS, "peaks.txt"), (ROI_SETTINGS, "rois.txt")])
def test_evaluate_writes_the_batch_golden(settings, golden, tmp_path,
                                          monkeypatch, fixed):
    """The batch goldens (A023/A034) — with the settings of a --config, as
    the automation test does (per-target tolerances have no option)."""
    folder = tmp_path / "Messung ä"        # as tests/test_batch_eval_automation
    folder.mkdir()
    paths = _inputs(folder)
    shutil.copyfile(paths[-1], str(folder / "peak.spe"))
    monkeypatch.setattr(plotspe, "__version__", VERSION)
    monkeypatch.setattr(B, "_now", lambda: BATCH_WHEN)
    cfg = tmp_path / "b.json"
    other = "rois" if settings.mode == "peaks" else "peaks"
    stored = B.config_of(settings, "txt")
    stored["mode"] = other             # the command decides the mode
    cfg.write_text(json.dumps({"config1": [], "config2": [{}],
                               "batch_eval": stored}), encoding="utf-8")
    assert _run("evaluate", settings.mode, folder, "--config", cfg) == 0
    out = [n for n in _names(folder) if n.startswith("batch_eval_")]
    assert out == ["batch_eval_%s.txt" % BATCH_WHEN.strftime("%Y%m%d-%H%M")]
    assert same_file(str(folder / out[0]), str(BATCH_GOLDEN / golden))


# --------------------------------------------------------------------------- #
# the modes without a golden: the same files as the automation
# --------------------------------------------------------------------------- #
def _automation(folder, mode, paths, settings, extras, monkeypatch):
    cfg = folder / "run.json"
    cfg.write_text(json.dumps(dict(
        {"config1": [], "config2": [dict(DEFAULTS, automation_var=mode,
                                         **settings)]}, **extras)),
        encoding="utf-8")
    monkeypatch.chdir(folder)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", str(cfg)]
                        + [str(p) for p in paths])
    P.main()
    os.remove(str(cfg))


def _assignments(path):
    state = GuiState(rows=[], settings=dict(DEFAULTS))
    state.set_assignment(path, decay.area_key(100, 120),
                         _line_entry(efficiency=0.1))
    return {"nuclide_assignments": state.nuclide_assignments}


def _peak_spectra(folder):
    return [_write_spe(folder / "a.spe", _gauss(1024, PEAKS, 20.0),
                       cal="0 0.5 0"),
            _write_spe(folder / "flat.spe", [20] * 1024, cal="0 0.5 0")]


def _mini(folder):
    target = folder / "a.spe"
    shutil.copy2(str(FIXTURES / "mini.spe"), str(target))
    return [str(target)]


def _minis(folder):
    out = []
    for name in ("mini.spe", "mini2.spe"):
        shutil.copy2(str(FIXTURES / name), str(folder / name))
        out.append(str(folder / name))
    return out


def _decay_spectrum(folder):
    return [_write_spe(folder / "a.spe", DECAY_COUNTS, rois=[(100, 120)])]


#: name -> (mode, inputs, automation settings, extras of the automation's
#: .json (paths -> dict), command line (paths -> argv), extras of --config)
SAME_AS_AUTOMATION = {
    "find-peaks": ("Auto find peaks", _peak_spectra,
                   {"peak_fwhm": "5", "peak_threshold": "4"}, None,
                   lambda p: ["find-peaks", *p, "--fwhm", "5",
                              "--threshold", "4"], False),
    "calibrate": ("Auto apply energy calibration", _mini, {},
                  lambda p: {"energy_cal": {user_roi_key(p[0]):
                                            [1.0, 0.5, 0.001]}},
                  lambda p: ["calibrate", *p,
                             "--coefficients", "1,0.5,0.001"], False),
    "decay": ("Auto decay correction", _decay_spectrum,
              {"decay_target": "2026-01-01 11:00:00"},
              lambda p: _assignments(p[0]),
              lambda p: ["decay", *p, "--target", "2026-01-01 11:00:00"],
              True),
    "evaluate-peaks": ("Auto peak evaluation", _peak_spectra, {},
                       lambda p: {"batch_eval": B.config_of(B.EvalSettings(
                           energies_kev=(150.0, 350.0), tolerance_kev=2.5,
                           fwhm_kev=1.5, threshold=3.5), "txt")},
                       lambda p: ["evaluate", "peaks", *p, "--energies",
                                  "150,350", "--tolerance", "2.5", "--fwhm",
                                  "1.5", "--threshold", "3.5"], False),
    "export-gp": ("Auto gp-export", _minis, {"outputname": "gp",
                                             "eff_var": "2",
                                             "divliv_var": True}, None,
                  lambda p: ["export", "gp", *p, "-o", "gp", "--efficiency",
                             "2", "--divide-livetime"], False),
    "export-meta": ("Auto metadata export", _minis, {"outputname": "meta"},
                    None, lambda p: ["export", "meta", *p, "-o", "meta"],
                    False),
    "export-xlsx": ("Auto to xlsx", _mini, {"eff_var": "2"}, None,
                    lambda p: ["export", "xlsx", *p, "--efficiency", "2"],
                    False),
}


#: lines of the metadata export that are the operating system's data of
#: the copied input (not made by plotSPE): they differ between two copies
_OS_LINES = re.compile(rb"^(?:Inode|Creation Time|Last Access Time):.*$|^# Written: .*$", re.M)
# wall-clock stamps inside workbooks ("Exported: 2026-12-02 19:15:26"): the two runs
# (automation, then CLI) can straddle a second boundary under load
_STAMP = re.compile(r"^Exported: \d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")


def _contents(folder, paths):
    """The files of *folder*: bytes with the folder's path replaced (and
    the OS data of the inputs dropped); a workbook as its cell values."""
    out = {}
    here = str(folder)
    for name in _names(folder):
        data = (folder / name).read_bytes()
        if name.lower().endswith(".xlsx"):
            from openpyxl import load_workbook
            book = load_workbook(str(folder / name))
            data = [[("<STAMP>" if _STAMP.match(c.value)
                      else c.value.replace(here, "<DIR>"))
                     if isinstance(c.value, str) else c.value
                     for row in ws.iter_rows() for c in row]
                    for ws in book.worksheets]
        else:
            data = _OS_LINES.sub(b"", data.replace(here.encode("utf-8"),
                                                   b"<DIR>"))
        out[name] = data
    return out


@pytest.mark.parametrize("name", sorted(SAME_AS_AUTOMATION))
def test_command_writes_what_the_automation_writes(name, tmp_path,
                                                   monkeypatch, fixed):
    mode, make, settings, extras, argv, via_config = SAME_AS_AUTOMATION[name]
    auto_dir, cli_dir = tmp_path / "auto", tmp_path / "cli"
    auto_dir.mkdir()
    cli_dir.mkdir()
    auto_paths, cli_paths = make(auto_dir), make(cli_dir)
    _automation(auto_dir, mode, auto_paths, settings,
                extras(auto_paths) if extras else {}, monkeypatch)
    command = argv(cli_paths)
    if via_config:          # what has no option (nuclide assignments)
        cfg = tmp_path / "cli.json"
        cfg.write_text(json.dumps(dict({"config1": [], "config2": [{}]},
                                       **extras(cli_paths))),
                       encoding="utf-8")
        command += ["--config", str(cfg)]
    monkeypatch.chdir(cli_dir)
    assert cli.mode_of(cli.build_parser().parse_args(command)) == mode
    assert _run(*command) == cli.EXIT_OK
    auto, made = _contents(auto_dir, auto_paths), _contents(cli_dir, cli_paths)
    assert sorted(made) == sorted(auto)
    assert len(made) > len(auto_paths), "the run wrote nothing"
    for file_name in auto:
        assert made[file_name] == auto[file_name], file_name


@pytest.mark.skipif(shutil.which("gnuplot") is None, reason="no gnuplot")
def test_plot_to_a_pdf(tmp_path, monkeypatch):
    _mini(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert _run("plot", "a.spe", "--format", "pdf", "-o", "bild") == 0
    assert (tmp_path / "bild.pdf").read_bytes()[:4] == b"%PDF"


def test_plot_without_gnuplot_says_so(tmp_path, monkeypatch, capsys):
    from plotspe.core import gnuplot_backend, mpl_backend
    _mini(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(gnuplot_backend, "gnuplot_executable",
                        lambda: str(tmp_path / "kein-gnuplot"))
    # A057: with matplotlib it would plot instead — here neither engine
    monkeypatch.setattr(mpl_backend, "matplotlib_available", lambda: False)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert _run("plot", "a.spe", "--format", "pdf") == cli.EXIT_ERROR
    assert "gnuplot could not be started" in capsys.readouterr().err
    assert _names(tmp_path) == ["a.spe"]


def test_plot_with_matplotlib_missing_says_so(tmp_path, monkeypatch, capsys):
    from plotspe.core import mpl_backend
    _mini(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(mpl_backend, "matplotlib_available", lambda: False)
    assert _run("plot", "a.spe", "--format", "pgf") == cli.EXIT_ERROR
    assert "needs matplotlib" in capsys.readouterr().err
    assert _names(tmp_path) == ["a.spe"]


# --------------------------------------------------------------------------- #
# errors: stderr, exit code, nothing written; never overwrite
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("argv, message", [
    (["rebin", "a.spe"], "no rebin factor set"),
    (["rebin", "a.spe", "--factor", "1"], "not a whole number >= 2"),
    (["find-peaks", "a.spe", "--fwhm", "x"], "not a positive number"),
    (["decay", "a.spe"], "no target time"),
    (["decay", "a.spe", "--target", "morgen"], "not a timestamp"),
    (["calibrate", "a.spe"], "no energy calibration"),
    (["calibrate", "a.spe", "--coefficients", "1,2,3,4"], "--coefficients"),
    (["calibrate", "a.spe", "--coefficients", "1,x"], "expected numbers"),
    (["evaluate", "peaks", "a.spe"], "no target energies"),
    (["evaluate", "peaks", "a.spe", "--energies", "1", "--fwhm", "-2"],
     "evaluate:"),
    (["add", "a.spe"], "needs at least two spectra"),
    (["subtract", "a.spe", "--energy-aligned"], "needs at least two spectra"),
    (["add", "a.spe", "fehlt.spe"], "fehlt.spe: no such file or folder"),
    (["export", "csv", "notiz.txt"], "is not a spectrum file"),
    (["export", "csv", "vorlage.json"], "pass it with --config"),
    # every command takes folders (A048): an empty one adds nothing
    (["add", "a.spe", "ordner"], "needs at least two spectra"),
    (["export", "csv", "a.spe", "--config", "fehlt.json"], "--config:"),
    (["export", "csv", "a.spe", "--config", "notiz.txt"], "--config:"),
    (["export", "csv", "a.spe", "--efficiency", "0"], "--efficiency 0"),
    (["export", "csv", "a.spe", "--set", "nosuch=1"], "unknown setting"),
    (["export", "csv", "a.spe", "--set", "logcheck=vielleicht"],
     "takes true or false"),
    (["export", "csv", "a.spe", "--set", "xlabel"], "expected KEY=VALUE"),
    (["add", "a.spe", "a.spe", "-o", " "], "--output: the name is empty"),
    (["convert", "ordner"], "no spectrum files"),
])
def test_wrong_call_writes_nothing(argv, message, tmp_path, monkeypatch,
                                   capsys):
    _mini(tmp_path)
    (tmp_path / "notiz.txt").write_text("x", encoding="utf-8")
    (tmp_path / "vorlage.json").write_text("{}", encoding="utf-8")
    (tmp_path / "ordner").mkdir()
    before = _names(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert _run(*argv) == cli.EXIT_USAGE
    captured = capsys.readouterr()
    assert message in captured.err, captured.err
    assert captured.err.startswith("plotspe: error: ")
    assert _names(tmp_path) == before


def test_nothing_to_write_has_its_own_exit_code(tmp_path, monkeypatch, capsys,
                                                fixed):
    """Decay without a known nuclide: the automation writes nothing, the
    command says so (exit 3)."""
    _decay_spectrum(tmp_path)
    monkeypatch.chdir(tmp_path)
    code = _run("decay", "a.spe", "--target", "2026-01-01 11:00:00")
    assert code == cli.EXIT_NOTHING
    captured = capsys.readouterr()
    assert "nothing written" in captured.err
    assert "no ROI with a known nuclide" in captured.out
    assert _names(tmp_path) == ["a.spe"]


def test_an_error_while_running_is_exit_code_1(tmp_path, monkeypatch, capsys):
    from plotspe.gui_modern import driver

    def broken(*_a, **_k):
        raise RuntimeError("disk full")
    _minis(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(driver, "add_spectra", broken)
    assert _run("add", "mini.spe", "mini2.spe") == cli.EXIT_ERROR
    assert "disk full" in capsys.readouterr().err


def test_missing_package_is_said_not_a_traceback(tmp_path, monkeypatch,
                                                 capsys):
    def missing(*_a, **_k):
        raise ModuleNotFoundError("No module named 'nucdb'", name="nucdb")
    monkeypatch.setattr(cli, "run", missing)
    assert _run("export", "csv", "a.spe") == cli.EXIT_ERROR
    assert "'nucdb' is missing" in capsys.readouterr().err


def test_an_existing_output_is_never_overwritten(tmp_path, monkeypatch,
                                                 capsys, fixed):
    paths = _minis(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert _run("add", *paths, "-o", "summe") == 0
    first = (tmp_path / "summe.spe").read_bytes()
    assert _run("add", *paths, "-o", "summe") == 0
    assert (tmp_path / "summe.spe").read_bytes() == first
    assert (tmp_path / "summex.spe").read_bytes() == first
    for _ in range(2):
        assert _run("rebin", paths[0], "--factor", "2") == 0
        assert _run("find-peaks", paths[0]) == 0
    names = _names(tmp_path)
    assert "mini_rebin2.spe" in names and "mini_rebin2_2.spe" in names
    assert "peaks_20261202-0930.txt" in names
    assert "peaks_20261202-0930_2.txt" in names
    out = capsys.readouterr().out
    assert "Written: %s" % str(tmp_path / "mini_rebin2_2.spe") in out


def test_config_gives_settings_options_win(tmp_path, monkeypatch):
    """--config brings the settings (and its rows' efficiency), an option
    overrides them; the configuration and plotConfig.json stay unchanged."""
    paths = _minis(tmp_path)
    cfg = tmp_path / "vorlage.json"
    cfg.write_text(json.dumps({"config1": [], "config2": [
        {"outputname": "aus_vorlage", "rebin_factor": "4"}]}),
        encoding="utf-8")
    text = cfg.read_bytes()
    monkeypatch.chdir(tmp_path)
    assert _run("roi-count", *paths, "--config", cfg) == 0
    assert (tmp_path / "aus_vorlage.txt").is_file()
    assert _run("rebin", paths[0], "--config", cfg) == 0
    assert (tmp_path / "mini_rebin4.spe").is_file()
    assert _run("rebin", paths[0], "--config", cfg, "--factor", "2") == 0
    assert (tmp_path / "mini_rebin2.spe").is_file()
    assert _run("roi-count", *paths, "--config", cfg, "--set",
                "outputname=gesetzt") == 0
    assert (tmp_path / "gesetzt.txt").is_file()
    assert cfg.read_bytes() == text
    assert not os.path.exists(P.CONFIG_FILE)


def test_the_stored_plotconfig_does_not_enter(tmp_path, monkeypatch):
    """A command runs with the program's defaults, not with what the window
    stored (an armed automation, its output name)."""
    P.save_config([], [dict(DEFAULTS, automation_var="Auto add",
                            outputname="gespeichert", rebin_factor="5")])
    paths = _minis(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert _run("roi-count", *paths) == 0
    assert (tmp_path / "Output.txt").is_file()
    assert _run("rebin", paths[0]) == cli.EXIT_USAGE


# --------------------------------------------------------------------------- #
# pyproject and the one version
# --------------------------------------------------------------------------- #
tomllib = pytest.importorskip("tomllib") if sys.version_info >= (3, 11) else None


def _pyproject():
    if tomllib is None:
        pytest.skip("tomllib needs Python 3.11")
    with open(str(REPO / "pyproject.toml"), "rb") as f:
        return tomllib.load(f)


def _target(spec):
    import importlib
    module, _sep, name = spec.partition(":")
    return getattr(importlib.import_module(module), name)


def test_pyproject_entry_points_are_functions():
    project = _pyproject()["project"]
    assert project["name"] == "plotspe"
    assert project["scripts"] == {"plotspe": "plotspe.cli:main"}
    assert project["gui-scripts"] == {"plotspe-gui": "plotspe.cli:gui_main"}
    for spec in list(project["scripts"].values()) + list(
            project["gui-scripts"].values()):
        assert callable(_target(spec)), spec


def _requirement_names(lines):
    names = []
    for line in lines:
        line = line.split("#")[0].strip()
        if line:
            names.append(re.split(r"[<>=!~ ;\[]", line)[0].lower())
    return names


def test_pyproject_dependencies_are_those_of_requirements():
    data = _pyproject()
    project = data["project"]
    req = _requirement_names(
        (REPO / "requirements.txt").read_text(encoding="utf-8").splitlines())
    docs = _requirement_names((REPO / "requirements-docs.txt").read_text(
        encoding="utf-8").splitlines())
    extras = project["optional-dependencies"]
    assert project["dependencies"][:2] == ["numpy", "openpyxl"]
    assert _requirement_names(project["dependencies"][2:]) == ["nucdb"]   # A046
    assert extras["gui"] == ["PySide6==6.11.1"]
    assert extras["mpl"] == ["matplotlib"]
    assert _requirement_names(extras["docs"]) == docs
    assert sorted(_requirement_names(
        project["dependencies"] + extras["gui"] + extras["mpl"]
        + extras["test"])) == sorted(req)
    assert "PySide6==6.11.1" in (REPO / "requirements.txt").read_text(
        encoding="utf-8")
    setuptools = data["tool"]["setuptools"]
    assert setuptools["py-modules"] == ["plotSPE"]
    assert project["license"] == "GPL-3.0-or-later"     # A043


def test_the_version_is_in_one_place():
    data = _pyproject()
    assert "version" not in data["project"]
    assert data["project"]["dynamic"] == ["version"]
    assert data["tool"]["setuptools"]["dynamic"]["version"] == {
        "attr": "plotspe.__version__"}
    places = []
    for path in [REPO / "plotSPE.py"] + sorted((REPO / "plotspe").rglob("*.py")) \
            + sorted((REPO / "packaging").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "__version__"
                    for t in node.targets):
                places.append(path.relative_to(REPO).as_posix())
    assert places == ["plotspe/__init__.py"]


def test_about_and_version_show_the_same(monkeypatch, capsys):
    from plotspe.gui_modern import app
    monkeypatch.setattr(plotspe, "__version__", "9.9-test")
    assert _run("--version") == 0
    assert capsys.readouterr().out.strip() == "plotspe 9.9-test"
    assert "<h3>plotSPE 9.9-test</h3>" in app.ModernWindow._about_html(None)
