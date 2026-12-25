"""A015: gnuplot 6 hangs on an empty log axis with one fixed bound.

- Every plotted spectrum on y2 (Single plot — the preview is one — and
  Multiple plots): the empty y1 axis gets no tics and no log scale, unless
  its range has two fixed bounds (then gnuplot shows the scale, no warning).
  Before, gnuplot warned ("y axis range undefined") and gnuplot 6.0.2 looped
  for ever with log y and one fixed y bound (preview: the window froze
  until the 60-s limit).
- The custom-commands check of A013 (``custom_sets_y_axes``) no longer
  takes ``set xtics 500`` or text in quotes for a y-axis command, and knows
  ``set nologscale y2``.
- A gnuplot that does not finish: the message names the custom commands
  only when there are some; the preview has a limit of its own.

Real gnuplot runs here get a short limit (``_SHORT_S``): a relapse fails
after seconds, not after 60 s per case. New names of the core are reached
through ``getattr`` (the file stays importable without the change)."""
import pytest

from plotspe import automation
from plotspe.core import gnuplot_script
from plotspe.core.gnuplot_backend import GnuplotTimeout, gp, run_script
from plotspe.gui_modern import driver, plotting

from tests.test_second_x_axis import (
    _FakeGp, _rois_everywhere, _row, _state, needs_gnuplot, spectra)  # noqa: F401
from tests.test_subplot_y_axes import _axes_at_plots

_SHORT_S = 10
OUTPUTS = ["interactive window", "png", "pdf"]
BOUNDS = {"none": ("", ""), "min": ("1", ""), "max": ("", "5000"),
          "both": ("1", "5000"), "autoscale limits": ("0<*", "*<5000"),
          "expressions": ("2**0", "5*10**3")}


def _all_on_y2(spectra):
    return [_row(spectra[0], 2), _row(spectra[1], 2)]


# =========================================================================== #
# the command list
# =========================================================================== #
@pytest.mark.parametrize("plotway", ["Single plot energy", "Single plot channels",
                                     "Multiple plots energy"])
@pytest.mark.parametrize("output", OUTPUTS)
@pytest.mark.parametrize("logcheck", [False, True])
@pytest.mark.parametrize("bounds", list(BOUNDS))
def test_all_on_y2_switches_the_empty_y1_axis_off(spectra, tmp_path, monkeypatch,
                                                  plotway, output, logcheck,
                                                  bounds):
    """Every spectrum on y2: at each ``plot`` the y1 axis has no tics and no
    log scale (no ``set ytics nomirror`` either, it would switch the tics on
    again) — unless both y bounds are fixed (also as gnuplot expressions,
    A013): then y1 stays as set up. y2 is set up as always."""
    monkeypatch.chdir(tmp_path)
    lo, hi = BOUNDS[bounds]
    state = _state(_all_on_y2(spectra), plotway=plotway, outputradio=output,
                   logcheck=logcheck, logy2=True, yrange1=lo, yrange2=hi)
    cmds = driver.build_gp_commands(state, "d.csv")
    shown = bounds in ("both", "expressions")
    at = _axes_at_plots(cmds)
    assert at and all(on_y2 for _, on_y2 in at)
    for st, _ in at:
        assert st == {"ytics": shown, "logy": logcheck and shown,
                      "y2tics": True, "logy2": True}
    assert ("set ytics nomirror" in cmds) == shown
    assert "set yrange [%s:%s]" % (lo, hi) in cmds     # the range stays


@pytest.mark.parametrize("kw", [{}, {"ytics": False}, {"logcheck": True},
                                {"gridcheck": True}, {"y2tics": False}])
def test_the_y2_side_of_all_on_y2_is_unchanged(spectra, kw):
    """Only the y1 tics and log scale change: y2 block, A012 grid at the y2
    tics, ranges, labels — the same as before."""
    state = _state(_all_on_y2(spectra), logy2=True, y2range1="5", **kw)
    cmds = driver.build_gp_commands(state, "d.csv")
    y2 = [c for c in cmds if "y2" in c and not c.startswith("plot")]
    assert y2[:3] == ["set y2tics" if kw.get("y2tics", True) else "unset y2tics",
                      "set y2range [5:*]", "set logscale y2"]
    assert ("set grid y2tics" in cmds) == bool(kw.get("gridcheck"))
    assert "unset ytics" in cmds and "set ytics" not in cmds
    assert "unset logscale y" in cmds and "set logscale y" not in cmds


@pytest.mark.parametrize("plotway", ["Single plot energy", "Multiple plots energy"])
@pytest.mark.parametrize("axes", [(1, 1), (1, 2), (2, 1)])
def test_a_y1_spectrum_keeps_the_y1_axis(spectra, tmp_path, monkeypatch, plotway,
                                         axes):
    """With one spectrum on y1 the setup keeps ``set ytics`` and the y1 log
    scale (Single: byte for byte as before — goldens and the alt/neu
    comparison of the build report)."""
    monkeypatch.chdir(tmp_path)
    state = _state([_row(spectra[0], axes[0]), _row(spectra[1], axes[1])],
                   plotway=plotway, outputradio="png", logcheck=True,
                   logy2=True, yrange1="1")
    cmds = driver.build_gp_commands(state, "d.csv")
    setup = cmds[:cmds.index(state.get("customcommands"))]
    assert "set ytics" in setup and "set logscale y" in setup


def test_custom_commands_still_win(spectra):
    """The custom commands come after the setup: a ``set ytics …`` there
    switches the empty y1 tics on again (the user's choice)."""
    custom = 'set ytics font ",8"'
    state = _state(_all_on_y2(spectra), logcheck=True, customcommands=custom)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert cmds.index("unset ytics") < cmds.index(custom)


def test_fixed_range_takes_gnuplot_expressions():
    """A013: a bound is fixed when gnuplot takes it as fixed — any
    expression; autoscaled are a blank and ``*`` (also ``lo<*<hi``)."""
    fixed = gnuplot_script._fixed_range
    for lo, hi in [("1", "5000"), (" 1 ", "1e4"), ("2**10", "pi"),
                   ("2*3", "10"), ("-5", "0"), ("50000", "5")]:
        assert fixed(lo, hi), (lo, hi)
    for lo, hi in [("", "5"), ("5", ""), ("*", "5"), ("5", " * "),
                   ("0<*", "5"), ("5", "*<100"), ("0 < * < 9", "5"),
                   (None, "5"), ("  ", "  ")]:
        assert not fixed(lo, hi), (lo, hi)


# =========================================================================== #
# custom commands that set up a y axis (A013)
# =========================================================================== #
@pytest.mark.parametrize("custom, own", [
    # the y axes, gnuplot's abbreviations (list from A013)
    ("set yr [0:10]", True), ("set yt 100", True), ("set yti 100", True),
    ("set y2ra [1:10]", True), ("set log", True), ("set log y2", True),
    ("set noytics", True), ("SET YTICS", True), ("set  y2r [1:2]", True),
    ("set tics font ',8'", True), ('set ytics font ",8"', True),
    ("set y2tics rotate", True), ("set tics out", True), ("set tic scale 2", True),
    ("set ydtics", True), ("unset logscale", True), ("set logscale xy", True),
    ("unset logscale y2", True), ("set nologscale y2", True),
    ("set nolog y", True), ("set link y2 via y inverse y", True),
    ('load "axes.gp"', True), ("set xtics 500; set ytics 10", True),
    ('set label "a" at 1,1\nset yrange [1:*]', True),
    # not the y axes
    ("set xr [0:10]", False), ("set ylabel 'Rate'", False),
    ("set y2label", False), ("set format y '%g'", False),
    ("set autoscale y", False), ("set xtics 500", False), ("set mxtics", False),
    ("set mxtics 5", False), ("set x2tics", False), ("set mytics 5", False),
    ("set logscale x", False), ("set log x2", False), ("unset logscale x", False),
    ('set label 1 "alpha particle" at graph 0.5, graph 0.5', False),
    ('set title "Optics"', False), ("set label 2 'elastic' at 1,1", False),
    ('set ylabel "Counts (log)"', False), ('set label "Yttrium-88" at 1,1', False),
    ('set label "it\\"s ytics" at 1,1', False), ("set label 'it''s yt' at 1,1", False),
    ("set xtics 500  # set ytics later", False), ('set label "#1 ytics" at 1,1', False),
    ("  # set ytics", False), ("# set log y\n#set yrange [1:10]", False),
    ('#set label 1 sprintf("Ra-Da") at graph .401, graph 0.3 tc rgb "blue"\')\n'
     '#set arrow from graph -0.05, graph 0.175 to -10, 3*3 lt 1 lc rgb "blue"\')',
     False),
    # A017: eval, nonlinear, log as a function
    ('eval "set ytics 5"', True), ("eval 'set yrange [1:*]'", True),
    ('EVALUATE "set y2tics"', True), ('eval "set xtics 5"; set ytics', True),
    ('eval sprintf("set yr [%d:*]", 1)', True),      # unknown content
    ("set nonlinear y via log10(y) inverse 10**y", True),
    ("set nonlinear y2 via log(y) inverse exp(y)", True),
    ("unset nonlinear y", True), ("set nonlin y2 via y inverse y", True),
    ('eval "set xtics 5"', False), ("eval 'set label ''a'' at 1,1'", False),
    ('set label "eval set ytics" at 1,1', False),
    ("set nonlinear x via log(x) inverse exp(x)", False),
    ("f(x) = log(x)", False), ("a = log10(2)", False), ("b=log (3)", False),
    ("plot f(x) = log(x), g(x) = log10(x)", False),
    ("f(x) = log(x)\nset log y", True),
    # A018: a commented-out eval runs nothing; eval only as a
    # whole word (``evalue`` is a variable)
    ('# eval "set ytics 5"', False), ('set xtics # eval "set ytics"', False),
    ('  #eval sprintf("set yr [%d:*]", 1)', False),
    ('set label "#" at 1,1 # eval "set ytics"', False),
    ('set label "#" at 1,1; eval "set ytics"', True),
    ('eval "set xtics # set ytics"', False),
    ("evalue = 3", False), ("eval_count = 1", False), ("evaluated = 2", False),
    ("evaluates(3)", False),
    ('evalu "set ytics"', True), ("eval s", True), ("evaluate(s)", True),
    ("", False), (None, False)])
def test_custom_sets_y_axes(custom, own):
    assert gnuplot_script.custom_sets_y_axes(custom) == own


def _y_after_custom(cmds, custom):
    start = cmds.index(custom)
    return [c for c in cmds[start + 1:]
            if c.split(" ")[0] in ("set", "unset")
            and ("ytics" in c or "logscale y" in c)]


@pytest.mark.parametrize("custom", [
    "set xtics 500", 'set label 1 "alpha particle" at graph 0.5, graph 0.5',
    "set mxtics 5"])
def test_multiple_plots_ignore_custom_commands_without_y_axes(spectra, tmp_path,
                                                              monkeypatch, custom):
    """``set xtics 500`` and a label with "alpha" or "Optics" no longer keep
    Multiple plots at the commands before A013: each subplot gets its y
    axes (and gnuplot 6 no longer hangs there, see below)."""
    monkeypatch.chdir(tmp_path)
    state = _state([_row(spectra[0], 1), _row(spectra[1], 2)],
                   plotway="Multiple plots energy", outputradio="png",
                   logy2=True, y2range1="5", customcommands=custom)
    at = _axes_at_plots(driver.build_gp_commands(state, "d.csv"))
    assert at[0][0]["y2tics"] is False and at[0][0]["logy2"] is False
    assert at[1][0]["ytics"] is False and at[1][0]["y2tics"] is True


def test_nologscale_y2_in_the_custom_commands_is_kept(spectra, tmp_path,
                                                       monkeypatch):
    """``set nologscale y2`` (the old spelling gnuplot 6 still takes): no
    subplot switches the log y2 scale on again after it."""
    monkeypatch.chdir(tmp_path)
    custom = "set nologscale y2"
    state = _state([_row(spectra[0], 1), _row(spectra[1], 2)],
                   plotway="Multiple plots energy", outputradio="png",
                   logy2=True, customcommands=custom)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert _y_after_custom(cmds, custom) == []


# =========================================================================== #
# real gnuplot, short limit
# =========================================================================== #
@pytest.fixture
def short_limits(monkeypatch):
    """Every gnuplot run of ``plotting`` with a limit of a few seconds (a
    case that hangs again fails fast); records (commands, process)."""
    monkeypatch.setattr(plotting, "_GNUPLOT_TIMEOUT_S", _SHORT_S)
    monkeypatch.setattr(plotting, "_PREVIEW_TIMEOUT_S", _SHORT_S, raising=False)
    runs = []
    real = plotting.run_script

    def run(cmds, **kw):
        kw["timeout"] = min(kw.get("timeout") or _SHORT_S, _SHORT_S)
        proc = real(cmds, **kw)
        runs.append((cmds, proc))
        return proc
    monkeypatch.setattr(plotting, "run_script", run)
    return runs


def _no_warning(proc):
    assert proc.returncode == 0, proc.stderr
    text = (proc.stderr or "").lower()
    assert "error" not in text and "warning" not in text, proc.stderr


# (rows, settings): the cases gnuplot 6.0.2 hung on before A015 (A015 raster)
_FORMER_HANGS = {
    "single log y, y min": ("all y2", "Single plot energy",
                            {"logcheck": True, "yrange1": "1"}),
    "single log y, y max": ("all y2", "Single plot channels",
                            {"logcheck": True, "yrange2": "5000"}),
    "single log y, y min, log y2, rois": (
        "all y2", "Single plot energy",
        {"logcheck": True, "logy2": True, "yrange1": "1", "rois": True}),
    "multiple all y2, log y, y min": ("all y2", "Multiple plots energy",
                                      {"logcheck": True, "yrange1": "1"}),
    "multiple xtics custom, log y2, y2 min": (
        "mixed", "Multiple plots energy",
        {"logy2": True, "y2range1": "5", "customcommands": "set xtics 500"}),
    "multiple label custom, log y, y max": (
        "mixed", "Multiple plots energy",
        {"logcheck": True, "yrange2": "5000",
         "customcommands": 'set label 1 "alpha particle" at graph 0.5, graph 0.5'}),
}


def _case_state(spectra, name, output):
    rows, plotway, kw = _FORMER_HANGS[name]
    kw = dict(kw)
    rois = kw.pop("rois", False)
    axes = (2, 2) if rows == "all y2" else (1, 2)
    state = _state([_row(spectra[0], axes[0]), _row(spectra[1], axes[1])],
                   plotway=plotway, outputradio=output, **kw)
    return _rois_everywhere(state, spectra) if rois else state


@needs_gnuplot
@pytest.mark.parametrize("output", ["preview", "png", "pdf"])
@pytest.mark.parametrize("name", list(_FORMER_HANGS))
def test_former_hangs_render_without_warning(spectra, tmp_path, monkeypatch,
                                             short_limits, name, output):
    if output == "preview" and "multiple" in name:
        # the preview is a Single plot: covered by the single cases
        pytest.skip("the preview is always a Single plot")
    monkeypatch.chdir(tmp_path)
    state = _case_state(spectra, name, "png" if output == "preview" else output)
    if output == "preview":
        assert plotting._valid_png(plotting.render_preview_png(state))
    else:
        assert plotting.plot_to_file(state)
    _no_warning(short_limits[-1][1])


@needs_gnuplot
@pytest.mark.parametrize("logs", [(False, False), (True, True)])
@pytest.mark.parametrize("bounds", ["none", "both", "expressions"])
def test_all_on_y2_previews_without_warning(spectra, tmp_path, monkeypatch,
                                            short_limits, logs, bounds):
    """The case ``_EMPTY_Y1_WARNING`` of A013 still allowed: no warning
    left (fixed y1 range: the scale is shown, as before)."""
    monkeypatch.chdir(tmp_path)
    lo, hi = BOUNDS[bounds]
    state = _state(_all_on_y2(spectra), logcheck=logs[0], logy2=logs[1],
                   yrange1=lo, yrange2=hi)
    assert plotting._valid_png(plotting.render_preview_png(state))
    _no_warning(short_limits[-1][1])


@needs_gnuplot
def test_all_on_y2_then_y1_in_one_gnuplot_leaves_nothing(spectra, tmp_path,
                                                         monkeypatch):
    """The persistent interactive gnuplot: a Single plot with every spectrum
    on y2 (log y, one fixed y bound: y1 tics and log scale off), then one
    with both on y1: no warning, and gnuplot's settings of the y axes are
    the ones of a fresh gnuplot that only plotted the second."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b, _ = spectra
    data = str(tmp_path / "d.csv").replace("\\", "/")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(
            _state([_row(a), _row(b)]), [a, b])))
    every = _state([_row(a, 2), _row(b, 2)], outputradio="interactive window",
                   logcheck=True, logy2=True, yrange1="1")
    back = _state([_row(a), _row(b)], outputradio="interactive window",
                  logcheck=True, yrange1="1")

    def streams_of(states):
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
            "show yrange", "show y2range"]

    def run(stream, name):
        out = str(tmp_path / name).replace("\\", "/")
        proc = run_script(["set terminal pngcairo", 'set output "%s"' % out]
                          + stream + ["unset output"] + show,
                          cwd=str(tmp_path), timeout=_SHORT_S)
        _no_warning(proc)
        return proc.stdout + proc.stderr

    first, then = streams_of([every, back])
    assert "unset ytics" in first and "unset logscale y" in first
    assert run(first + then, "both.png") == run(streams_of([back])[0], "fresh.png")


# =========================================================================== #
# a gnuplot that does not finish
# =========================================================================== #
def _timing_out(module, monkeypatch):
    """``module.run_script`` raises GnuplotTimeout at once (nothing waits);
    records the limit it was given."""
    limits = []

    def run(cmds, cwd=None, timeout=None):
        limits.append(timeout)
        raise GnuplotTimeout("gnuplot did not finish within %s s" % timeout)
    monkeypatch.setattr(module, "run_script", run)
    return limits


_NO_CUSTOM = ["", "   \n", "# set ytics\n  #pause 30"]


def _message(spectra, how, custom, monkeypatch):
    state = _state([_row(spectra[0])], outputradio="png",
                   customcommands=custom)
    with pytest.raises(RuntimeError) as err:
        if how == "preview":
            plotting.render_preview_png(state)
        elif how == "plot":
            plotting.plot_to_file(state)
        else:
            automation._run_plot(state)
    return str(err.value)


@pytest.mark.parametrize("how", ["preview", "plot", "auto"])
@pytest.mark.parametrize("custom", _NO_CUSTOM)
def test_timeout_without_custom_commands_does_not_blame_them(
        spectra, tmp_path, monkeypatch, how, custom):
    monkeypatch.chdir(tmp_path)
    _timing_out(automation if how == "auto" else plotting, monkeypatch)
    msg = _message(spectra, how, custom, monkeypatch)
    assert "did not finish within" in msg
    assert "custom" not in msg.lower()
    assert "axis ranges" in msg and "log scale" in msg


@pytest.mark.parametrize("how", ["preview", "plot", "auto"])
@pytest.mark.parametrize("custom", ["pause 30", "set xtics 500\n# note"])
def test_timeout_with_custom_commands_names_them(spectra, tmp_path, monkeypatch,
                                                 how, custom):
    monkeypatch.chdir(tmp_path)
    _timing_out(automation if how == "auto" else plotting, monkeypatch)
    msg = _message(spectra, how, custom, monkeypatch)
    assert "did not finish within" in msg and "custom commands" in msg
    # they may set up the log axis themselves: the axes are named too
    assert "axis ranges" in msg


def test_the_preview_has_a_shorter_limit(spectra, tmp_path, monkeypatch):
    """The preview runs in the GUI thread: its limit is far below the 60 s
    of Plot! (which stays), and the message says which limit it was."""
    monkeypatch.chdir(tmp_path)
    limits = _timing_out(plotting, monkeypatch)
    msg = _message(spectra, "preview", "", monkeypatch)
    _message(spectra, "plot", "", monkeypatch)
    preview, plot = limits
    assert plot == 60 and preview <= 20
    assert "within %s s" % preview in msg


def test_has_custom_commands():
    has = gnuplot_script.has_custom_commands
    assert not any(has(c) for c in _NO_CUSTOM + [None])
    assert has("pause 30") and has("  set xtics 500 # x")
    # A018: an eval behind a comment sign is a comment
    assert not has('# eval "x"') and not has('  # eval "set ytics"')
    assert has('set label "#x" at 1,1')
