"""A017 Punkt 3: the persistent interactive gnuplot and emptied range fields.

The setup writes a blank range bound as ``set xrange [:]`` / ``set yrange
[:]`` (goldens) — gnuplot keeps the previous bound then. A gnuplot that
lives on (``plotting.InteractiveSession``) must show an emptied field as
autoscale, exactly like a fresh gnuplot: the session sends ``set xrange
[*:*]`` / ``set yrange [*:*]`` first, only when a bound was set before and
one is blank now (otherwise the command stream is unchanged)."""

import pytest

from plotspe.core import gnuplot_script
from plotspe.core.gnuplot_backend import gp, run_script
from plotspe.gui_modern import driver, plotting

from tests.test_second_x_axis import (  # noqa: F401  (fixture)
    _FakeGp, _row, _state, needs_gnuplot, spectra)

_SHOW = ['set print "-"', "show xrange", "show yrange"]


def _streams(states, data):
    """The command streams one InteractiveSession sends for *states*."""
    session = plotting.InteractiveSession()
    streams = []
    for st in states:
        session.plot(st)
        streams.append([cmd.replace(cmd.split('"')[1], data)
                        if cmd.startswith("plot ") else cmd
                        for cmd in session._gp.cmds
                        if not cmd.startswith("set terminal")])
        session._gp.cmds = []
    return streams


def _data_file(spectra, tmp_path):
    a, b, _ = spectra
    data = str(tmp_path / "d.csv").replace("\\", "/")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(
            _state([_row(a), _row(b)]), [a, b])))
    return data


def _show(stream, tmp_path, name):
    out = str(tmp_path / name).replace("\\", "/")
    proc = run_script(["set terminal pngcairo", 'set output "%s"' % out]
                      + stream + ["unset output"] + _SHOW,
                      cwd=str(tmp_path), timeout=30)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout + proc.stderr


# (fields of the first plot, fields of the second) — x1, x2, y1, y2
_CASES = [
    (("100", "900", "1", "5000"), ("", "", "", "")),      # all emptied
    (("100", "900", "", "5000"), ("100", "", "", "")),    # one bound emptied
    (("3000", "1000", "", ""), ("", "", "", "")),         # mirrored -> auto
    (("", "", "10", "100"), ("", "", "", "200")),         # y min emptied
]


@needs_gnuplot
@pytest.mark.parametrize("first, then", _CASES)
@pytest.mark.parametrize("plotway", ["Single plot energy",
                                     "Multiple plots energy"])
def test_an_emptied_range_field_is_autoscale_in_the_live_gnuplot(
        spectra, tmp_path, monkeypatch, first, then, plotway):
    """Played into ONE gnuplot, the second plot has the x/y ranges of a
    fresh gnuplot that only plotted it (gnuplot's own ``show`` output)."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b, _ = spectra
    data = _data_file(spectra, tmp_path)

    def state(fields):
        return _state([_row(a), _row(b)], outputradio="interactive window",
                      plotway=plotway, xrange1=fields[0], xrange2=fields[1],
                      yrange1=fields[2], yrange2=fields[3])

    one, two = _streams([state(first), state(then)], data)
    fresh = _streams([state(then)], data)[0]
    assert _show(one + two, tmp_path, "both.png") == \
        _show(fresh, tmp_path, "fresh.png")


def test_reset_only_when_a_set_bound_is_emptied(spectra, monkeypatch):
    """The command stream changes only where gnuplot would keep a stale
    bound: first plot, fixed -> fixed, blank -> anything: nothing extra."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b, _ = spectra
    session = plotting.InteractiveSession()

    def plot(x1="", x2="", y1="", y2=""):
        st = _state([_row(a), _row(b)], outputradio="interactive window",
                    xrange1=x1, xrange2=x2, yrange1=y1, yrange2=y2)
        session._gp and session._gp.cmds.clear()
        session.plot(st)
        data = session._gp.cmds[-1].split('"')[1]
        built = driver.build_gp_commands(st, data)
        cmds = session._gp.cmds
        return cmds[:len(cmds) - len(built)]

    assert plot() == []                                   # fresh gnuplot
    assert plot("100", "900") == []                       # blank -> fixed
    assert plot("200", "800", "1", "10") == []            # fixed -> fixed
    assert plot("200", "", "1", "10") == ["set xrange [*:*]"]
    assert plot("", "", " ", "") == ["set xrange [*:*]", "set yrange [*:*]"]
    assert plot() == []                                   # nothing set before
    session.close()
    assert session._ranges is None


def test_range_reset_commands_table():
    f = gnuplot_script.range_reset_commands
    assert f(None, {"x": ("", ""), "y": ("", "")}) == []
    assert f({"x": ("1", "2"), "y": ("", "")},
             {"x": ("1", None), "y": ("", "")}) == ["set xrange [*:*]"]
    assert f({"x": ("", ""), "y": ("*", "5")},
             {"x": ("", ""), "y": ("*", "")}) == ["set yrange [*:*]"]
    assert f({"x": ("1", "2"), "y": ("3", "4")},
             {"x": ("5", "6"), "y": ("7", "8")}) == []


# =========================================================================== #
# A018 Punkt 4: changed custom commands restart the persistent gnuplot
# =========================================================================== #
def test_changed_custom_commands_restart_the_live_gnuplot(spectra,
                                                          monkeypatch):
    """What old custom commands set (here a log x scale and an x range)
    would live on in the persistent gnuplot after they were deleted — no
    reset list can know it. The session restarts gnuplot once when the
    custom text changed since the last plot; the new one gets exactly the
    stream of a fresh session (send goldens). Unchanged text: same gnuplot,
    no restart, no extra command."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b, _ = spectra
    session = plotting.InteractiveSession()

    def state(custom):
        return _state([_row(a), _row(b)], outputradio="interactive window",
                      customcommands=custom)

    def built(st):
        return driver.build_gp_commands(st, session._gp.cmds[-1].split('"')[1])

    first = state("set logscale x\nset xrange [100:900]")
    session.plot(first)
    one = session._gp
    assert one.cmds == built(first)
    one.cmds.clear()
    session.plot(first)                         # unchanged: same gnuplot
    assert session._gp is one and one.cmds == built(first)
    assert session.take_note() is None
    for custom in ("", "set grid", "set grid", "set grid\n"):
        before = session._gp
        session.plot(state(custom))
        if session._gp is before:               # unchanged custom text
            assert custom == "set grid"
            continue
        assert before.cmds[-1] == "quit"        # the old gnuplot ended
        assert session._gp.cmds == built(state(custom))   # fresh stream
        assert "restarted" in session.take_note()
    session.close()
    assert session._custom is None


def test_no_restart_without_custom_commands(spectra, monkeypatch):
    """Without custom commands the gnuplot lives on, also across other
    changes (spectra, ranges)."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b, _ = spectra
    session = plotting.InteractiveSession()
    session.plot(_state([_row(a), _row(b)], outputradio="interactive window",
                        customcommands=""))
    one = session._gp
    session.plot(_state([_row(a)], outputradio="interactive window",
                        customcommands="", xrange1="5", xrange2="50"))
    assert session._gp is one and "quit" not in one.cmds
