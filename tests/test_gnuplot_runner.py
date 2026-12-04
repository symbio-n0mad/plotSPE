"""gnuplot one-shot runs over a script file (A001, Windows foundation).

On Windows gnuplot loses characters from its stdin pipe right after a switch to
a file terminal (``set terminal pngcairo`` + ``set output …`` arrives as
``t output …``), and a backslash path inside ``"…"`` is read as escapes. Every
file-producing gnuplot run therefore goes through
:func:`plotspe.core.gnuplot_backend.run_script` (script file, no stdin) and
every path in a script through :func:`gp_path`. These tests lock that in:
the runner itself, the preview, "Plot!" to png/pdf (Single + Multiple) and
"Auto plot" — the file tests use the real gnuplot.
"""
import os
import re
import subprocess
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE
from plotspe import automation
from plotspe.core import gnuplot_backend
from plotspe.core.gnuplot_backend import GnuplotTimeout, gp_path, run_script
from plotspe.gui_modern import driver, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")
MINI2 = os.path.join(FIXTURES, "mini2.spe")

_PNG = b"\x89PNG\r\n\x1a\n"
# a double-quoted gnuplot string that contains a backslash
_BACKSLASH_STRING = re.compile(r'"[^"\n]*\\[^"\n]*"')


def _state(files=(MINI,), **overrides):
    settings = dict(plotSPE.EXTRA_CONFIG[0])
    settings.update({"outputname": "runner", "plotway": "Single plot energy",
                     "displayroi": True, "roicolor": "#ff0000"})
    settings.update(overrides)
    palette = ["#0000ff", "#00aa00"]
    rows = [SpectrumRow(file_path=f, color=palette[i % 2])
            for i, f in enumerate(files)]
    return GuiState(rows=rows, settings=settings)


def _is_png(path):
    with open(path, "rb") as f:
        return f.read(8) == _PNG


def _is_pdf(path):
    with open(path, "rb") as f:
        return f.read(5) == b"%PDF-"


# --------------------------------------------------------------------------- #
# (a) gp_path — pure string test, runs everywhere
# --------------------------------------------------------------------------- #
def test_gp_path_turns_backslashes_into_slashes():
    assert gp_path("C:\\Users\\Ölf Kopie\\data.csv") == "C:/Users/Ölf Kopie/data.csv"
    assert gp_path("\\\\server\\share\\x.png") == "//server/share/x.png"


def test_gp_path_leaves_posix_paths_alone():
    for p in ("/home/u/plot.png", "rel/dir/data.csv", "Output.pdf", ""):
        assert gp_path(p) == p


def test_gp_path_accepts_pathlike(tmp_path):
    assert "\\" not in gp_path(tmp_path / "x.csv")


# --------------------------------------------------------------------------- #
# (b)-(d) run_script against the real gnuplot
# --------------------------------------------------------------------------- #
def test_run_script_writes_png_right_after_terminal_switch(tmp_path, monkeypatch):
    """`set terminal png…` DIRECTLY followed by `set output` — the very
    sequence that fails over the stdin pipe on Windows — writes a valid PNG
    in *cwd*, prints to stdout, and leaves no script file behind."""
    made = []
    real_mkstemp = tempfile.mkstemp

    def recording_mkstemp(*a, **k):
        fd, name = real_mkstemp(*a, **k)
        made.append(name)
        return fd, name

    monkeypatch.setattr(gnuplot_backend.tempfile, "mkstemp", recording_mkstemp)
    proc = run_script([
        "set terminal pngcairo size 200,100",
        'set output "run script.png"',
        "plot sin(x)",
        "unset output",
        'set print "-"',
        'print "RUN-SCRIPT-OK"',
    ], cwd=str(tmp_path), timeout=60)
    assert proc.returncode == 0, proc.stderr
    out = tmp_path / "run script.png"
    assert out.is_file() and _is_png(out)
    assert "RUN-SCRIPT-OK" in proc.stdout
    assert made and not any(os.path.exists(p) for p in made)


def test_run_script_hands_gnuplot_a_script_file_not_stdin(monkeypatch, tmp_path):
    """The contract behind the Windows fix, checked on every platform:
    gnuplot gets ``[executable, <script file>]`` with stdin on the null
    device — the commands are in that file (UTF-8, LF), never piped."""
    calls = []

    def fake_run(args, **kwargs):
        with open(args[-1], "rb") as f:
            calls.append((list(args), kwargs, f.read()))

        class Done:
            returncode, stdout, stderr = 0, "", ""
        return Done()

    monkeypatch.setattr(gnuplot_backend.subprocess, "run", fake_run)
    monkeypatch.setattr(gnuplot_backend, "gnuplot_executable", lambda: "gp-exe")
    run_script(["set terminal pngcairo", 'set output "Ö.png"'],
               cwd=str(tmp_path), timeout=5)
    (args, kwargs, body), = calls
    assert args[0] == "gp-exe" and len(args) == 2 and args[1].endswith(".gp")
    assert kwargs.get("stdin") is subprocess.DEVNULL
    assert "input" not in kwargs
    assert kwargs.get("cwd") == str(tmp_path)
    assert kwargs.get("creationflags") == gnuplot_backend.NO_WINDOW
    # first line declares the file's encoding (else Windows gnuplot reads
    # relative names as ANSI: "Ö.png" -> "Ã–.png")
    assert body == ('set encoding utf8\nset terminal pngcairo\n'
                    'set output "Ö.png"\n').encode("utf-8")
    assert not os.path.exists(args[1])


def test_run_script_accepts_one_text(tmp_path):
    proc = run_script('set terminal pngcairo size 100,80\n'
                      'set output "t.png"\nplot x\nunset output',
                      cwd=str(tmp_path), timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert _is_png(tmp_path / "t.png")


def test_run_script_reports_gnuplot_errors_on_stderr(tmp_path):
    proc = run_script(["this_is_not_a_gnuplot_command 42"],
                      cwd=str(tmp_path), timeout=60)
    assert proc.returncode != 0
    assert "this_is_not_a_gnuplot_command" in proc.stderr


def test_run_script_without_gnuplot_raises_readable_error(monkeypatch, tmp_path):
    missing = str(tmp_path / "no-such-gnuplot.exe")
    monkeypatch.setattr(gnuplot_backend, "gnuplot_executable", lambda: missing)
    with pytest.raises(RuntimeError, match="gnuplot could not be started"):
        run_script(["plot x"], timeout=10)


def test_run_script_timeout_raises(tmp_path):
    with pytest.raises(GnuplotTimeout, match="did not finish"):
        run_script(["pause 20"], cwd=str(tmp_path), timeout=1)


# --------------------------------------------------------------------------- #
# Preview: no backslash path in the script, rendered over a script file
# --------------------------------------------------------------------------- #
def test_preview_script_has_no_backslash_paths(tmp_path, monkeypatch):
    """A preview working directory whose path is full of backslashes (on
    POSIX one directory NAMED ``a\\b\\c``, on Windows nested directories —
    plus the usual ``C:\\…`` temp prefix there) must never reach the gnuplot
    script as a backslash string; the preview runs via run_script."""
    workdir = os.path.join(str(tmp_path), "a\\b\\c")
    os.makedirs(workdir)
    monkeypatch.setattr(plotting, "_preview_workdir", lambda: workdir)
    seen = []

    def fake_run_script(commands, cwd=None, timeout=None):
        seen.append(list(commands))
        for line in commands:
            if line.startswith('set output "'):
                name = os.path.basename(line[len('set output "'):-1])
                with open(os.path.join(workdir, name), "wb") as f:
                    f.write(_PNG + b"\0" * 32)

        class Done:
            returncode, stdout, stderr = 0, "", ""
        return Done()

    monkeypatch.setattr(plotting, "run_script", fake_run_script)
    png = plotting.render_preview_png(_state())
    assert png is not None and seen
    script = "\n".join(seen[0])
    assert "data.csv" in script and "preview_" in script
    assert not _BACKSLASH_STRING.findall(script), _BACKSLASH_STRING.findall(script)


def test_preview_renders_valid_png_and_map(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    png = plotting.render_preview_png(_state(files=(MINI, MINI2)))
    assert png and _is_png(png)
    assert plotting.last_preview_map() is not None


# --------------------------------------------------------------------------- #
# "Plot!" to png/pdf with gnuplot, Single and Multiple
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("target, check", [("png", _is_png), ("pdf", _is_pdf)])
def test_plot_to_file_single(tmp_path, monkeypatch, target, check):
    monkeypatch.chdir(tmp_path)
    written = plotting.plot_to_file(
        _state(files=(MINI, MINI2), outputradio=target, outputname="single"))
    assert [os.path.basename(p) for p in written] == ["single." + target]
    assert check(tmp_path / ("single." + target))


@pytest.mark.parametrize("target, check", [("png", _is_png), ("pdf", _is_pdf)])
def test_plot_to_file_multiple(tmp_path, monkeypatch, target, check):
    monkeypatch.chdir(tmp_path)
    written = plotting.plot_to_file(_state(
        files=(MINI, MINI2), outputradio=target,
        plotway="Multiple plots energy"))
    names = sorted(os.path.basename(p) for p in written)
    assert names == ["mini." + target, "mini2." + target]
    for name in names:
        assert check(tmp_path / name)


def test_plot_to_file_shows_gnuplot_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = _state(outputradio="png",
                   customcommands="this_is_not_a_gnuplot_command 42")
    with pytest.raises(RuntimeError, match="this_is_not_a_gnuplot_command"):
        plotting.plot_to_file(state)


def test_interactive_session_hands_file_targets_to_script_run(tmp_path, monkeypatch):
    """The live session never pushes a file terminal through its pipe."""
    monkeypatch.chdir(tmp_path)
    session = plotting.InteractiveSession()
    session.plot(_state(outputradio="png", outputname="via_session"))
    assert session._gp is None
    assert _is_png(tmp_path / "via_session.png")


# --------------------------------------------------------------------------- #
# "Auto plot"
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("target, check", [("png", _is_png), ("pdf", _is_pdf)])
def test_auto_plot_writes_file(tmp_path, monkeypatch, target, check):
    monkeypatch.chdir(tmp_path)
    automation._run_plot(_state(outputradio=target, outputname="auto"))
    assert check(tmp_path / ("auto." + target))


# --------------------------------------------------------------------------- #
# Non-ASCII output names: the file carries EXACTLY that name.
# Without `set encoding utf8` Windows gnuplot wrote "GrÃ¶ÃŸe.png".
# --------------------------------------------------------------------------- #
_UMLAUT = "Größe Zählrate"


def _names(directory):
    return sorted(os.listdir(str(directory)))


@pytest.mark.parametrize("target, check", [("png", _is_png), ("pdf", _is_pdf)])
def test_plot_to_file_single_umlaut_name_relative(tmp_path, monkeypatch, target, check):
    monkeypatch.chdir(tmp_path)
    written = plotting.plot_to_file(_state(outputradio=target, outputname=_UMLAUT,
                                           title_var="Zählrate ä ö ü ß"))
    assert _names(tmp_path) == [_UMLAUT + "." + target]
    assert written == [os.path.join(str(tmp_path), _UMLAUT + "." + target)]
    assert check(tmp_path / (_UMLAUT + "." + target))


@pytest.mark.parametrize("target, check", [("png", _is_png), ("pdf", _is_pdf)])
def test_plot_to_file_single_umlaut_name_absolute(tmp_path, monkeypatch, target, check):
    out_dir = tmp_path / "Ausgabe ä"
    out_dir.mkdir()
    monkeypatch.chdir(tmp_path)
    plotting.plot_to_file(_state(outputradio=target,
                                 outputname=str(out_dir / _UMLAUT)))
    assert _names(out_dir) == [_UMLAUT + "." + target]
    assert check(out_dir / (_UMLAUT + "." + target))


def test_plot_to_file_multiple_umlaut_spectrum_names(tmp_path, monkeypatch):
    """Multiple plots name each file after its spectrum — realistic German
    file names must survive."""
    import shutil
    src = tmp_path / "spektren"
    src.mkdir()
    a = str(src / "Bödenprobe ä.spe")
    b = str(src / "Wasser ß.spe")
    shutil.copyfile(MINI, a)
    shutil.copyfile(MINI2, b)
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.chdir(out)
    plotting.plot_to_file(_state(files=(a, b), outputradio="png",
                                 plotway="Multiple plots energy"))
    assert _names(out) == ["Bödenprobe ä.png", "Wasser ß.png"]


def _pdf_unicode_maps(path):
    """Concatenated ToUnicode CMaps (decompressed) of a cairo PDF."""
    import zlib
    with open(path, "rb") as f:
        data = f.read()
    maps = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        try:
            s = zlib.decompress(m.group(1))
        except zlib.error:
            continue
        if b"beginbfchar" in s or b"beginbfrange" in s:
            maps.append(s)
    return b"".join(maps).upper()


def test_umlaut_title_and_labels_still_reach_the_pdf(tmp_path, monkeypatch):
    """The encoding line must not garble rendered text: the PDF's ToUnicode
    map carries the real code points of the umlaut title and axis label."""
    monkeypatch.chdir(tmp_path)
    plotting.plot_to_file(_state(outputradio="pdf", outputname="titel",
                                 title_var="Zählrate", xlabel="Größe µ"))
    maps = _pdf_unicode_maps(str(tmp_path / "titel.pdf"))
    for ch in "äößµ":
        assert ("<%04X>" % ord(ch)).encode() in maps, ch


@pytest.mark.parametrize("relative", [True, False])
def test_auto_plot_umlaut_name(tmp_path, monkeypatch, relative):
    monkeypatch.chdir(tmp_path)
    name = _UMLAUT if relative else str(tmp_path / _UMLAUT)
    automation._run_plot(_state(outputradio="png", outputname=name))
    assert _names(tmp_path) == [_UMLAUT + ".png"]
    assert _is_png(tmp_path / (_UMLAUT + ".png"))


# --------------------------------------------------------------------------- #
# One data file per run, removed afterwards; Auto plot to a
# file has a timeout, the interactive Auto plot waits for the window.
# --------------------------------------------------------------------------- #
_DATA_IN_PLOT = re.compile(r'plot "([^"]+\.csv)"')


def _recording(module, monkeypatch):
    """Wrap ``module.run_script``: record (data file, timeout, commands)."""
    real = module.run_script
    calls = []

    def wrapper(commands, cwd=None, timeout=None):
        data = _DATA_IN_PLOT.search("\n".join(commands)).group(1)
        assert os.path.isfile(data)          # exists while gnuplot runs
        calls.append((data, timeout, list(commands)))
        return real(commands, cwd=cwd, timeout=timeout)

    monkeypatch.setattr(module, "run_script", wrapper)
    return calls


@pytest.mark.parametrize("which", ["plot", "auto"])
def test_each_file_run_has_its_own_data_file(tmp_path, monkeypatch, which):
    monkeypatch.chdir(tmp_path)
    module = plotting if which == "plot" else automation
    calls = _recording(module, monkeypatch)
    for _ in range(2):
        state = _state(outputradio="png")
        if which == "plot":
            plotting.plot_to_file(state)
        else:
            automation._run_plot(state)
    (first, _, _), (second, _, _) = calls
    assert first != second
    for data in (first, second):
        assert not os.path.exists(data)      # cleaned up after the run
        assert os.path.basename(data) not in ("plotspe_plot.csv", "plotspe_auto.csv")


def test_auto_plot_to_file_times_out_with_message(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(automation, "AUTO_PLOT_TIMEOUT_S", 1)
    calls = _recording(automation, monkeypatch)
    with pytest.raises(RuntimeError, match="did not finish within 1 s"):
        automation._run_plot(_state(outputradio="png", customcommands="pause 30"))
    assert calls[0][1] == 1
    assert not os.path.exists(calls[0][0])


def test_interactive_auto_plot_waits_for_the_window(monkeypatch):
    seen = []

    def fake_run_script(commands, cwd=None, timeout=None):
        seen.append((list(commands), timeout))

        class Done:
            returncode, stdout, stderr = 0, "", ""
        return Done()

    monkeypatch.setattr(automation, "run_script", fake_run_script)
    # with a screen (A051: without one the plot goes to a file)
    monkeypatch.setattr(automation, "screen_available", lambda: True)
    automation._run_plot(_state(outputradio="interactive window"))
    (cmds, timeout), = seen
    assert cmds[-1] == "pause mouse close" and timeout is None


# --------------------------------------------------------------------------- #
# Absolute output names: forward slashes in the script (and .gp export)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("target", ["png", "pdf"])
def test_absolute_output_name_is_spelled_with_slashes(target):
    cmds = driver.build_gp_commands(
        _state(outputradio=target, outputname="C:\\Users\\x\\plot"), "d.csv")
    assert 'set output "C:/Users/x/plot.%s"' % target in cmds
    assert not _BACKSLASH_STRING.findall("\n".join(cmds))


def test_gp_export_with_backslash_output_name_has_no_backslash_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # Windows: <tmp>\exp\dir.gp (nested); POSIX: a file NAMED "exp\dir.gp"
    base = os.path.join(str(tmp_path), "exp\\dir")
    os.makedirs(os.path.join(str(tmp_path), "exp"), exist_ok=True)
    gp_name = driver.export_gp(_state(outputname=base))
    with open(gp_name, encoding="utf-8") as f:
        text = f.read()
    assert ".csv" in text
    assert not _BACKSLASH_STRING.findall(text), _BACKSLASH_STRING.findall(text)
