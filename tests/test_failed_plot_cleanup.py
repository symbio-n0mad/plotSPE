"""A010 punkt 14: ein gescheiterter gnuplot-Lauf hinterlässt keine
angefangene Ausgabedatei mehr.

gnuplot legt die Datei bei ``set output`` an; ein Fehler danach (z. B. in den
Custom commands) ließ eine leere/halbe ``res.png`` liegen, und der nächste
"Plot!" schrieb ``resx.png``. Jetzt entfernt ``run_script_writing`` jede
Ausgabedatei, die es vor dem Lauf nicht gab; eine schon vorhandene wird nie
angefasst. Echte gnuplot-Läufe (übersprungen ohne gnuplot)."""
import os
import shutil
import sys

import pytest

import plotSPE as P
from plotspe import automation
from plotspe.core.gnuplot_backend import (
    GnuplotTimeout, gnuplot_executable, run_script_writing)
from plotspe.gui_modern import plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow

pytestmark = pytest.mark.skipif(
    shutil.which(gnuplot_executable()) is None
    and not os.path.exists(gnuplot_executable()), reason="gnuplot not installed")

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")
BROKEN = "this_is_no_gnuplot_command 1"


def _state(**settings):
    s = dict(P.EXTRA_CONFIG[0], roicolor="#ff0000", eff_var="1", outputname="res",
             outputradio="png", plotway="Single plot energy")
    s.update(settings)
    return GuiState(rows=[SpectrumRow(file_path=MINI, color="#0000ff")], settings=s)


@pytest.fixture
def cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.mark.parametrize("target", ["png", "pdf"])
def test_failed_plot_leaves_no_output_and_the_next_keeps_the_name(cwd, target):
    with pytest.raises(RuntimeError) as info:
        plotting.plot_to_file(_state(outputradio=target, customcommands=BROKEN))
    assert os.listdir(str(cwd)) == []                      # before: empty res.png
    # the message says where the plot should have gone (punkt 7)
    assert os.path.abspath("res." + target) in str(info.value)
    written = plotting.plot_to_file(_state(outputradio=target))
    assert [os.path.basename(p) for p in written] == ["res." + target]


def test_failed_multiple_plot_removes_every_started_output(cwd):
    with pytest.raises(RuntimeError):
        plotting.plot_to_file(_state(plotway="Multiple plots energy",
                                     customcommands=BROKEN))
    assert os.listdir(str(cwd)) == []


def test_failed_auto_plot_leaves_no_output(cwd, capsys):
    automation._run_plot(_state(customcommands=BROKEN))
    assert "gnuplot failed" in capsys.readouterr().out
    assert os.listdir(str(cwd)) == []


def test_an_existing_file_is_never_touched(cwd):
    with open("alt.png", "wb") as f:
        f.write(b"meins")
    cmds = ["set terminal pngcairo", 'set output "alt.png"', BROKEN, "plot x"]
    proc, outputs, missing = run_script_writing(cmds, str(cwd), timeout=60)
    assert proc.returncode != 0
    assert outputs == [os.path.join(str(cwd), "alt.png")]
    # not removed by the clean-up (gnuplot's own "set output" opens it for
    # writing — the program only ever names new files, ensure_unique_filename)
    assert os.path.exists("alt.png")


def test_a_successful_run_keeps_its_output(cwd):
    cmds = ["set terminal pngcairo", 'set output "gut.png"', "plot x", "unset output"]
    proc, outputs, missing = run_script_writing(cmds, str(cwd), timeout=60)
    assert proc.returncode == 0 and missing == []
    assert os.path.getsize("gut.png") > 0


def test_a_timeout_removes_the_started_output(cwd):
    cmds = ["set terminal pngcairo", 'set output "lang.png"', "pause 30"]
    with pytest.raises(GnuplotTimeout):
        run_script_writing(cmds, str(cwd), timeout=2)
    assert not os.path.exists("lang.png")


def test_auto_plot_names_a_missing_output_with_its_path(cwd, capsys):
    """The folder of the output name does not exist."""
    automation._run_plot(_state(outputname=os.path.join("fehlt", "p")))
    out = capsys.readouterr().out
    assert ("Auto plot: could not write %s"
            % os.path.join(str(cwd), "fehlt", "p.png")) in out
