"""A013: Multiple plots with a second y axis — each subplot keeps only the y
axis its spectrum is drawn on.

Until A013 the y2 block was set once for all subplots: the subplot of a y1
spectrum had an empty (log) y2 axis, that of a y2 spectrum an empty y1 axis.
gnuplot 5.4 warned "y2? axis range undefined", gnuplot 6.0.2 also "primary
y2 axis range undefined" and "Too many axis ticks" — and hangs on an empty
log axis with one fixed bound. The plots themselves keep their tics,
labels, mirroring, log scales and ranges.

New names of the core are reached through ``getattr`` (the tests stay
importable without the change and fail on what they check)."""
import os
import re

import pytest

from plotspe.core import gnuplot_script
from plotspe.core.gnuplot_backend import gp, run_script
from plotspe.core.gnuplot_script import Y2_RESET_COMMANDS
from plotspe.gui_modern import driver, plotting

from tests.test_second_x_axis import (
    _FakeGp, _rois_everywhere, _row, _state, needs_gnuplot, spectra)  # noqa: F401

MULTIPLE = ["Multiple plots energy", "Multiple plots channels"]
OUTPUTS = ["interactive window", "png", "pdf"]
# (spectrum index, axis) per row: a on y1 / b on y2, the other way round,
# and y1 - y2 - y1 (an axis switched off and on again)
ORDERS = {"y1 y2": [(0, 1), (1, 2)], "y2 y1": [(1, 2), (0, 1)],
          "y1 y2 y1": [(0, 1), (1, 2), (2, 1)]}


def _rows(spectra, order):
    return [_row(spectra[i], axis) for i, axis in ORDERS[order]]


def _axes_at_plots(cmds):
    """gnuplot's y axes right at each ``plot`` command, followed through the
    command list: ``(state, on_y2)`` with state = tics and log scale of y1
    and y2 (gnuplot's defaults: y1 tics on, y2 tics off, both linear)."""
    st = {"ytics": True, "y2tics": False, "logy": False, "logy2": False}
    switches = {"set ytics": ("ytics", True), "set ytics nomirror": ("ytics", True),
                "set ytics mirror": ("ytics", True), "unset ytics": ("ytics", False),
                "set y2tics": ("y2tics", True), "unset y2tics": ("y2tics", False),
                "set logscale y": ("logy", True), "unset logscale y": ("logy", False),
                "set logscale y2": ("logy2", True),
                "unset logscale y2": ("logy2", False)}
    out = []
    for c in cmds:
        if c in switches:
            key, value = switches[c]
            st[key] = value
        elif c.startswith("plot "):
            out.append((dict(st), "axes x1y2" in c))
    return out


def _y_commands_after_custom(cmds, custom):
    """The y-axis commands between the custom commands (end of the setup)
    and the last ``plot``."""
    start = cmds.index(custom)
    return [c for c in cmds[start + 1:]
            if re.match(r"(un)?set (y2?tics|logscale y2?)( |$)", c)]


# =========================================================================== #
# the command list
# =========================================================================== #
@pytest.mark.parametrize("plotway", MULTIPLE)
@pytest.mark.parametrize("output", OUTPUTS)
@pytest.mark.parametrize("order", list(ORDERS))
@pytest.mark.parametrize("logcheck, logy2", [(False, True), (False, False),
                                             (True, True)])
def test_each_subplot_keeps_only_its_y_axis(spectra, tmp_path, monkeypatch,
                                             plotway, output, order, logcheck,
                                             logy2):
    """Before the plot of a y1 spectrum y2 is off (no tics, no log scale) and
    y1 as set up; before that of a y2 spectrum y2 is set up (tics, log
    scale as chosen) and the empty y1 axis has no tics and no log scale."""
    monkeypatch.chdir(tmp_path)
    state = _state(_rows(spectra, order), plotway=plotway, outputradio=output,
                   logy2=logy2, logcheck=logcheck)
    at = _axes_at_plots(driver.build_gp_commands(state, "d.csv"))
    assert [on_y2 for _, on_y2 in at] == [a == 2 for _, a in ORDERS[order]]
    for st, on_y2 in at:
        if on_y2:
            assert st == {"ytics": False, "logy": False,
                          "y2tics": True, "logy2": logy2}
        else:
            assert st == {"ytics": True, "logy": logcheck,
                          "y2tics": False, "logy2": False}


def test_all_on_y2_in_multiple_plots_have_no_y1_tics(spectra, tmp_path,
                                                      monkeypatch):
    monkeypatch.chdir(tmp_path)
    a, b, _ = spectra
    state = _state([_row(a, 2), _row(b, 2)], plotway="Multiple plots energy",
                   outputradio="png", logy2=True, gridcheck=True)
    cmds = driver.build_gp_commands(state, "d.csv")
    for st, on_y2 in _axes_at_plots(cmds):
        assert on_y2 and not st["ytics"] and st["y2tics"] and st["logy2"]
    assert "set grid y2tics" in cmds                 # A012, unchanged


@pytest.mark.parametrize("output", OUTPUTS)
def test_switched_off_tics_stay_off(spectra, tmp_path, monkeypatch, output):
    """ytics / y2tics off: no subplot switches them on (also not by
    ``set ytics nomirror``)."""
    monkeypatch.chdir(tmp_path)
    rows = _rows(spectra, "y1 y2 y1")
    no_y1 = driver.build_gp_commands(_state(rows, plotway="Multiple plots energy",
                                            outputradio=output, ytics=False),
                                     "d.csv")
    assert not [c for c in no_y1 if c.startswith("set ytics")]
    assert all(not st["ytics"] for st, _ in _axes_at_plots(no_y1))
    no_y2 = driver.build_gp_commands(_state(rows, plotway="Multiple plots energy",
                                            outputradio=output, y2tics=False),
                                     "d.csv")
    assert "set y2tics" not in no_y2
    assert all(not st["y2tics"] for st, _ in _axes_at_plots(no_y2))


@pytest.mark.parametrize("lo, hi, shown", [
    ("5", "50000", True), (" 1 ", "1e4", True), ("50000", "5", True),
    ("5", "", False), ("", "50000", False), ("0<*<100", "", False),
    ("*", "*", False), ("", "", False)])
def test_an_empty_axis_with_a_fixed_range_stays_visible(spectra, tmp_path,
                                                         monkeypatch, lo, hi,
                                                         shown):
    """An empty axis whose range has two fixed bounds showed its scale
    before A013 without a warning: it stays (y2 in the y1 subplot, y1 in the
    y2 subplot). One or no fixed bound: it was empty and is switched off."""
    monkeypatch.chdir(tmp_path)
    rows = _rows(spectra, "y1 y2")
    at = _axes_at_plots(driver.build_gp_commands(
        _state(rows, plotway="Multiple plots energy", outputradio="png",
               logy2=True, y2range1=lo, y2range2=hi), "d.csv"))
    assert at[0][0]["y2tics"] == shown and at[0][0]["logy2"] == shown
    assert at[1][0]["y2tics"] and at[1][0]["logy2"]
    at = _axes_at_plots(driver.build_gp_commands(
        _state(rows, plotway="Multiple plots energy", outputradio="png",
               logcheck=True, yrange1=lo, yrange2=hi), "d.csv"))
    assert at[1][0]["ytics"] == shown and at[1][0]["logy"] == shown
    assert at[0][0]["ytics"] and at[0][0]["logy"]


_SINGLE_CASES = {
    "one of two on y2": "y1 y2", "y2 first": "y2 y1", "three": "y1 y2 y1"}


@pytest.mark.parametrize("plotway", ["Single plot energy", "Single plot channels"])
@pytest.mark.parametrize("output", OUTPUTS)
@pytest.mark.parametrize("case", list(_SINGLE_CASES))
@pytest.mark.parametrize("kw", [{}, {"logy2": True, "logcheck": True},
                                {"ytics": False, "y2range1": "5"}])
def test_single_plot_has_no_subplot_axis_commands(spectra, tmp_path, monkeypatch,
                                                  plotway, output, case, kw):
    """Single plot: after the setup (custom commands) nothing touches the y
    axes — its command list is the one of before A013 (goldens, and the
    y2 tests of A005 check its setup)."""
    monkeypatch.chdir(tmp_path)
    state = _state(_rows(spectra, _SINGLE_CASES[case]), plotway=plotway,
                   outputradio=output, **kw)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert _y_commands_after_custom(cmds, state.get("customcommands")) == []
    every = _state([_row(spectra[0], 2), _row(spectra[1], 2)], plotway=plotway,
                   outputradio=output, **kw)
    cmds = driver.build_gp_commands(every, "d.csv")
    assert _y_commands_after_custom(cmds, every.get("customcommands")) == []


@pytest.mark.parametrize("plotway", MULTIPLE)
@pytest.mark.parametrize("output", OUTPUTS)
def test_multiple_plots_without_y2_are_unchanged(spectra, tmp_path, monkeypatch,
                                                 plotway, output):
    monkeypatch.chdir(tmp_path)
    state = _state([_row(spectra[0]), _row(spectra[1])], plotway=plotway,
                   outputradio=output, logcheck=True, logy2=True)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert _y_commands_after_custom(cmds, state.get("customcommands")) == []


@pytest.mark.parametrize("custom, own", [
    ('set ytics font ",8"', True), ("set y2tics rotate", True),
    ("set tics out", True), ("set yr [0:100]", True),
    ("set y2range [1:10]", True), ("unset logscale y2", True),
    ("set log y", True), ("set noytics", True), ("set yt 100", True),
    ('set label 1 "x" at 1,1\n  # set ytics font ",8"', False),
    ('#set label 1 sprintf("Ra-Da") at graph .401, graph 0.3 tc rgb "blue"\')\n'
     '#set arrow from graph -0.05, graph 0.175 to -10, 3*3 lt 1 lc rgb "blue"\')',
     False),
    ("", False), (None, False)])
def test_custom_y_axis_commands_keep_the_old_commands(spectra, tmp_path,
                                                      monkeypatch, custom, own):
    """``unset ytics`` would reset tic font, rotation, offset and colour the
    custom commands set (gnuplot 6), and a range/log scale set there is not
    known to the program: then the subplots stay as before A013. Comment
    lines do not count."""
    monkeypatch.chdir(tmp_path)
    custom_sets_y_axes = getattr(gnuplot_script, "custom_sets_y_axes")
    assert custom_sets_y_axes(custom) == own
    state = _state(_rows(spectra, "y1 y2"), plotway="Multiple plots energy",
                   outputradio="png", logy2=True, customcommands=custom or "")
    cmds = driver.build_gp_commands(state, "d.csv")
    after = _y_commands_after_custom(cmds, custom or "")
    assert (after == []) == own


def test_subplot_commands_of_the_core():
    """Only commands gnuplot 5.4 knows; nothing for a switch that is off."""
    f = getattr(gnuplot_script, "subplot_y_axis_commands")
    assert f(False, True, True, True, True) == [
        "set ytics nomirror", "set logscale y", "unset y2tics",
        "unset logscale y2"]
    assert f(True, True, True, True, True) == [
        "unset ytics", "unset logscale y", "set y2tics", "set logscale y2"]
    assert f(True, False, True, False, False) == ["set y2tics"]
    assert f(False, False, False, False, False) == []
    assert f(False, True, True, False, True, y2range=("1", "10")) == [
        "set ytics nomirror", "set y2tics", "set logscale y2"]


# =========================================================================== #
# real gnuplot
# =========================================================================== #
@pytest.fixture
def capture_runs(monkeypatch):
    runs = []
    real = plotting.run_script

    def run(cmds, **kw):
        proc = real(cmds, **kw)
        runs.append((cmds, proc))
        return proc
    monkeypatch.setattr(plotting, "run_script", run)
    return runs


def _no_warning(proc):
    assert proc.returncode == 0, proc.stderr
    text = (proc.stderr or "").lower()
    assert "error" not in text and "warning" not in text, proc.stderr


@needs_gnuplot
@pytest.mark.parametrize("output, magic", [("png", b"\x89PNG"), ("pdf", b"%PDF")])
@pytest.mark.parametrize("plotway", MULTIPLE)
@pytest.mark.parametrize("order", ["y1 y2", "y2 y1"])
@pytest.mark.parametrize("kw", [
    {"logy2": True}, {"logy2": False}, {"logy2": True, "logcheck": True},
    {"logy2": True, "y2range1": "5", "y2range2": "50000"},
    # gnuplot 6.0.2 hung here before A013 (empty log axis, one fixed bound)
    {"logy2": True, "y2range1": "5"}, {"logcheck": True, "yrange2": "5000"},
    {"logy2": True, "gridcheck": True, "showy2": True, "y2label": "Rate"}],
    ids=["log", "lin", "both log", "y2 fixed", "y2 half fixed",
         "y1 half fixed", "grid label"])
def test_multiple_plots_with_y2_render_without_warning(spectra, tmp_path,
                                                       monkeypatch, capture_runs,
                                                       output, magic, plotway,
                                                       order, kw):
    monkeypatch.chdir(tmp_path)
    state = _rois_everywhere(_state(_rows(spectra, order), plotway=plotway,
                                    outputradio=output, x2_unit="nm", **kw),
                             spectra)
    outputs = plotting.plot_to_file(state)
    assert len(outputs) == 2
    for path in outputs:
        with open(path, "rb") as f:
            assert f.read(4) == magic
    _no_warning(capture_runs[-1][1])


@needs_gnuplot
def test_multiple_then_single_in_one_gnuplot_leaves_nothing(spectra, tmp_path,
                                                             monkeypatch):
    """The persistent interactive gnuplot: Multiple plots with y2 (y1 and
    y2 subplots, both log, last subplot y2 -> y1 tics off), then a Single
    plot without y2, played into ONE gnuplot (png instead of wxt): no
    warning, and gnuplot's own settings of the y axes afterwards are the
    ones of a fresh gnuplot that only plotted the Single plot."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b, c = spectra
    data = str(tmp_path / "d.csv").replace("\\", "/")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(
            _state([_row(a), _row(b)]), [a, b])))
    multi = _state([_row(a, 1), _row(b, 2)], plotway="Multiple plots energy",
                   outputradio="interactive window", logy2=True, logcheck=True)
    single = _state([_row(a), _row(b)], outputradio="interactive window")

    def streams_of(states):
        """The commands each plot sends into one persistent gnuplot."""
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

    show = ['set print "-"', "show ytics", "show y2tics", "show logscale",
            "show y2range", "show grid"]

    def run(stream, name):
        out = str(tmp_path / name).replace("\\", "/")
        proc = run_script(["set terminal pngcairo", 'set output "%s"' % out]
                          + stream + ["unset output"] + show,
                          cwd=str(tmp_path), timeout=60)
        _no_warning(proc)
        return proc.stdout + proc.stderr

    first, then = streams_of([multi, single])
    assert "unset ytics" in first                 # the last subplot is on y2
    assert then[:len(Y2_RESET_COMMANDS)] == list(Y2_RESET_COMMANDS)
    after = run(first + then, "both.png")
    fresh = run(streams_of([single])[0], "fresh.png")
    assert after == fresh
    assert "y2-axis tics:\tOFF" in after and "logscaling on none" in after
