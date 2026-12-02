"""A019 — what the gnuplot plot really draws for ROIs and channels.

The plot lines are run through a real gnuplot with ``set table``: gnuplot
then writes every point of every curve as it computed it (``i`` = drawn,
``u`` = undefined), so the tests check what the plot shows — not the text of
the script. Each plot line is one curve, in plot order.
"""
import os
import re
import subprocess

import pytest

import plotSPE as P
from plotspe.core.gnuplot_backend import gp, gnuplot_executable, run_script
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")      # 8 channels, ROIs 2-4, 5-6
MINI2 = os.path.join(FIXTURES, "mini2.spe")    # 8 channels, ROI 3-5

BASE = "#0000ff"
ROI = "#ff0000"


def _gnuplot_available():
    try:
        return subprocess.run([gnuplot_executable(), "--version"],
                              capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


needs_gnuplot = pytest.mark.skipif(not _gnuplot_available(),
                                   reason="gnuplot not available")


def write_spe(path, counts, rois, cal=(0.0, 1.0, 0.0)):
    """A minimal Maestro .spe with *counts*, ROI pairs *rois* and the
    calibration *cal* (k0, k1, k2)."""
    lines = ["$SPEC_ID:", "t", "$SPEC_REM:", "DET# 1", "$DATE_MEA:",
             "01/01/2024 00:00:00", "$MEAS_TIM:", "100 110", "$DATA:",
             "0 %d" % (len(counts) - 1)]
    lines += ["%8d" % c for c in counts]
    lines += ["$ROI:", str(len(rois))] + ["%d %d" % r for r in rois]
    lines += ["$PRESETS:", "Live Time", "100", "0", "$ENER_FIT:",
              "%r %r" % cal[:2], "$MCA_CAL:", "3", "%r %r %r" % cal,
              "$SHAPE_CAL:", "3", "1.0 0.0 0.0"]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


def make_state(paths, **over):
    settings = dict(P.EXTRA_CONFIG[0])
    settings.update(displayroi=True, roicolor=ROI, eff_var="1",
                    outputradio="interactive window")
    settings.update(over)
    colors = [BASE, "#00aa00", "#ff8800"]
    rows = [SpectrumRow(file_path=p, color=colors[i], label="s%d" % i)
            for i, p in enumerate(paths)]
    return GuiState(rows=rows, settings=settings)


_STYLE = re.compile(r" with (\w+)")
_COLOR = re.compile(r'linecolor rgb "([^"]+)"')
_TITLE = re.compile(r'title "([^"]*)"$')
_EVERY = re.compile(r" every ::(\d+)::\d+ ")   # a piece reads rows a..b


def curves(state, tmp_path):
    """Every curve of the state's plot as gnuplot computed it: a list of
    ``{"style", "color", "title", "rows"}`` in plot order; ``rows`` are the
    table lines of the curve as lists (numbers, last item the type)."""
    files = state.enabled_filenames()
    data = tmp_path / "d.csv"
    data.write_text(gp.__new__(gp).m_str(driver.build_data_columns(state, files)),
                    encoding="utf-8")
    cmds = driver.build_gp_commands(state, "d.csv")
    plots = [c for c in cmds if c.startswith("plot ")]
    setup = [c for c in cmds if not c.startswith(("plot ", "set terminal",
                                                  "set output", "unset output"))]
    table = tmp_path / "table.txt"
    script = setup + ['set table "table.txt"'] + plots + ["unset table"]
    r = run_script(script, cwd=str(tmp_path), timeout=60)
    assert table.exists(), r.stderr
    lines = []
    for plot in plots:
        lines += _split_plot(plot[len("plot "):])
    blocks = []
    for line in table.read_text(encoding="utf-8").splitlines():
        if line.startswith("# Curve ") and " of " in line:
            blocks.append([])
        elif line.strip() and not line.startswith("#") and blocks:
            parts = line.split()
            blocks[-1].append([float(v) for v in parts[:-1]] + [parts[-1]])
    assert len(blocks) == len(lines), (blocks, lines)
    out = []
    for line, rows in zip(lines, blocks):
        start = _EVERY.search(line)
        out.append({"offset": int(start.group(1)) if start else 0,
                    "style": _STYLE.search(line).group(1),
                    "color": _COLOR.search(line).group(1),
                    "title": _TITLE.search(line).group(1),
                    "rows": rows, "text": line})
    return out


def _split_plot(text):
    """The plot elements of one ``plot`` command (commas outside brackets
    and quotes)."""
    parts, depth, quote, cur = [], 0, None, ""
    for ch in text:
        if quote:
            quote = None if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
            continue
        cur += ch
    parts.append(cur.strip())
    return parts


def defined_rows(curve):
    """Row indices (= channels) of the drawn points of a curve (a piece
    that reads rows a..b starts at a)."""
    return {curve["offset"] + i for i, row in enumerate(curve["rows"])
            if row[-1] != "u"}


def base_curve(curves_, title="s0"):
    return next(c for c in curves_ if c["title"] == title)


def base_rows(curves_, color=BASE):
    """Drawn rows of all pieces of a spectrum's own curve (its colour)."""
    return set().union(*(defined_rows(c) for c in curves_ if c["color"] == color))


# --------------------------------------------------------------------------- #
# G1: every ROI is cut out of the base curve, however many there are
# --------------------------------------------------------------------------- #
@needs_gnuplot
@pytest.mark.parametrize("way", ["Single plot energy", "Single plot channels"])
@pytest.mark.parametrize("style", ["Filled steps", "Steps", "Standard",
                                   "Standard filled", "Impulses"])
@pytest.mark.parametrize("rois", [[(5, 9)], [(3, 6), (10, 14), (20, 25)]])
def test_every_roi_is_cut_out_of_the_base_curve(tmp_path, way, style, rois):
    counts = [10 + k for k in range(32)]
    spe = write_spe(str(tmp_path / "a.spe"), counts, rois)
    cs = curves(make_state([spe], plotway=way, plotstyle=style), tmp_path)
    drawn = base_rows(cs)
    for lo, hi in rois:
        inside = set(range(lo + 1, hi))           # interior of every ROI
        assert not inside & drawn, (lo, hi, sorted(drawn))
    assert {0, 1, 31} <= drawn                     # outside stays drawn


# --------------------------------------------------------------------------- #
# G2: the ROI colour shows exactly the counted channels lo..hi
# --------------------------------------------------------------------------- #
ROIS = [(4, 4), (10, 11), (17, 24)]     # 1-, 2- and 8-channel ROI, odd count
N = 32


def drawn_channels(curve):
    """The channels a curve draws, by row index: a step style draws channel
    k from point k to point k+1, a box/impulse/point style each point on its
    own; a vector (A019, the closing step of the last channel) the channel
    its row stands for (``rows`` of an ``every ::k::k`` curve hold one
    point; its channel is given by the caller through ``channel_of``)."""
    rows, o = curve["rows"], curve["offset"]
    ok = [r[-1] != "u" for r in rows]
    if curve["style"] in ("steps", "fillsteps"):
        return {o + k for k in range(len(rows) - 1) if ok[k] and ok[k + 1]}
    return {o + k for k in range(len(rows)) if ok[k]}


def drawn_segments(curve):
    """Segments k -> k+1 of a connecting style (lines, filled curve)."""
    rows, o = curve["rows"], curve["offset"]
    ok = [r[-1] != "u" for r in rows]
    return {o + k for k in range(len(rows) - 1) if ok[k] and ok[k + 1]}


def roi_spectrum(tmp_path, rois=ROIS, cal=(1.5, 0.8, 0.004)):
    counts = [30 + (k * 7) % 11 for k in range(N)]
    return write_spe(str(tmp_path / "r.spe"), counts, rois, cal)


@needs_gnuplot
@pytest.mark.parametrize("way", ["Single plot energy", "Single plot channels"])
@pytest.mark.parametrize("style", ["Filled steps", "Steps", "Impulses"])
def test_roi_colour_covers_exactly_the_roi_channels(tmp_path, way, style):
    cs = curves(make_state([roi_spectrum(tmp_path)], plotway=way,
                           plotstyle=style), tmp_path)
    in_roi = {k for lo, hi in ROIS for k in range(lo, hi + 1)}
    top = {}                                    # channel -> topmost colour
    for c in cs:
        for k in drawn_channels(c):
            top[k] = c["color"]
    for k in range(N - 1):                      # last channel: see G3
        assert top.get(k) == (ROI if k in in_roi else BASE), k
    overlays = [c for c in cs if c["color"] == ROI]
    assert len(overlays) == len(ROIS)
    for c, (lo, hi) in zip(overlays, ROIS):     # no channel more, none less
        assert drawn_channels(c) == set(range(lo, hi + 1)), (lo, hi)
    base = drawn_channels(base_curve(cs))
    for lo, hi in ROIS:
        if hi > lo:                             # the curve shows none of them
            assert not base & set(range(lo, hi + 1)), (lo, hi)


@needs_gnuplot
@pytest.mark.parametrize("way", ["Single plot energy", "Single plot channels"])
@pytest.mark.parametrize("style", ["Standard", "Standard filled"])
def test_line_styles_show_the_roi_piece_and_go_on_without_gap(tmp_path, way,
                                                              style):
    cs = curves(make_state([roi_spectrum(tmp_path)], plotway=way,
                           plotstyle=style), tmp_path)
    pieces = [c for c in cs if c["color"] == BASE]
    segments = [k for c in pieces for k in drawn_segments(c)]
    assert len(segments) == len(set(segments))  # no segment drawn twice
    segments = set(segments)
    overlays = [c for c in cs if c["color"] == ROI]
    assert len(overlays) == len(ROIS)
    for c, (lo, hi) in zip(overlays, ROIS):
        assert defined_rows(c) == set(range(lo, hi + 1))
        assert drawn_segments(c) == set(range(lo, hi))
        # the curve leaves the ROI piece out, but reaches both of its ends
        assert not segments & set(range(lo, hi))
        assert {lo, hi} <= base_rows(cs)
    # everything outside the ROI pieces is the curve, without a gap
    roi_segments = {k for lo, hi in ROIS for k in range(lo, hi)}
    assert segments == set(range(N - 1)) - roi_segments
    assert [c["title"] for c in pieces] == ["s0"] + [""] * (len(pieces) - 1)


@needs_gnuplot
def test_roi_overlays_lie_on_top_of_their_curve(tmp_path):
    """Multiple plots: each spectrum's curve, then its overlays."""
    cs = curves(make_state([MINI, MINI2], plotway="Single plot energy",
                           plotstyle="Filled steps"), tmp_path)
    import itertools
    # the curve may come in pieces (A019): colour groups in plot order
    assert [k for k, _ in itertools.groupby(c["color"] for c in cs)] == [
        BASE, ROI, "#00aa00", ROI]


# --------------------------------------------------------------------------- #
# G3: channel k covers [E(k-1/2), E(k+1/2)] - like the channel plot
# --------------------------------------------------------------------------- #
CAL = (1.5, 0.8, 0.004)


def energy(c, cal=CAL):
    k0, k1, k2 = cal
    return k0 + k1 * c + k2 * c * c


def spans(curve):
    """``[(x_from, x_to, y)]`` - the horizontal pieces a curve draws."""
    rows, style = curve["rows"], curve["style"]
    ok = [r[-1] != "u" for r in rows]
    if style == "boxes":
        return [(r[2], r[3], r[1]) for r, d in zip(rows, ok) if d]
    if style == "vectors":
        return [(r[0], r[0] + r[2], r[1]) for r, d in zip(rows, ok) if d]
    if style in ("steps", "fillsteps"):
        return [(rows[k][0], rows[k + 1][0], rows[k][1])
                for k in range(len(rows) - 1) if ok[k] and ok[k + 1]]
    raise AssertionError("no step style: " + style)


def owner(cs, lo, hi, y):
    """Colours of the curves that draw exactly [lo, hi] at height y."""
    return [c["color"] for c in cs for a, b, v in spans(c)
            if abs(a - lo) < 1e-6 and abs(b - hi) < 1e-6 and abs(v - y) < 1e-6]


@needs_gnuplot
@pytest.mark.parametrize("axis", ["energy", "channels"])
@pytest.mark.parametrize("style", ["Filled steps", "Steps"])
@pytest.mark.parametrize("roi", [True, False])
@pytest.mark.parametrize("way", ["Single", "Multiple"])
def test_every_channel_is_drawn_centred_on_its_energy(tmp_path, axis, style,
                                                      roi, way):
    path = roi_spectrum(tmp_path)
    counts = [30 + (k * 7) % 11 for k in range(N)]
    cs = curves(make_state([path], plotway="%s plot%s %s" % (
        way, "s" if way == "Multiple" else "", axis), plotstyle=style,
        displayroi=roi), tmp_path)
    in_roi = {k for lo, hi in ROIS for k in range(lo, hi + 1)} if roi else set()
    for k in range(N):                          # the last channel included
        if axis == "energy":
            lo, hi = energy(k - 0.5), energy(k + 0.5)
        else:
            lo, hi = k - 0.5, k + 0.5
        who = owner(cs, lo, hi, counts[k])
        assert who, (k, lo, hi)
        assert who[-1] == (ROI if k in in_roi else BASE), (k, who)
        if style == "Filled steps":             # filled: never two layers
            assert len(who) == 1, (k, who)


@needs_gnuplot
@pytest.mark.parametrize("style", ["Filled steps", "Steps"])
def test_x_offset_and_log_x_still_apply(tmp_path, style):
    a = write_spe(str(tmp_path / "a.spe"), [5] * 8, [], (0.0, 1.0, 0.0))
    b = write_spe(str(tmp_path / "b.spe"), [7] * 8, [], (0.0, 1.0, 0.0))
    cs = curves(make_state([a, b], plotstyle=style, xoffset_var="10"),
                tmp_path)
    second = [s for c in cs if c["color"] == "#00aa00" for s in spans(c)]
    assert sorted(round(s[0], 6) for s in second) == [9.5 + k for k in range(8)]
    cs = curves(make_state([a], plotstyle=style, logx=True), tmp_path)
    drawn = sorted(round(s[0], 6) for c in cs for s in spans(c))
    # channel 0 (E = 0, left border -0.5) cannot be drawn on a log axis
    assert drawn == [0.5 + k for k in range(7)]


def test_matplotlib_steps_use_the_same_channel_borders(tmp_path):
    from plotspe.core import mpl_backend
    path = roi_spectrum(tmp_path)
    for style in ("Steps", "Filled steps"):
        spec = driver.build_plot_series(make_state([path], plotstyle=style,
                                                   mpl_usetex=False))
        edges = spec["series"][0]["edges"]
        assert edges == pytest.approx([energy(k - 0.5) for k in range(N + 1)])
        fig = mpl_backend._build_figure(spec)
        from matplotlib.patches import StepPatch
        patches = [p for p in fig.axes[0].patches if isinstance(p, StepPatch)]
        roi_edges = [list(p.get_data().edges) for p in patches
                     if p.get_edgecolor()[:3] == (1.0, 0.0, 0.0)]
        for lo, hi in ROIS:                     # exactly the ROI channels
            assert pytest.approx(edges[lo:hi + 2]) in roi_edges
        base = next(p for p in patches if p.get_label() == "s0")
        values = list(base.get_data().values)
        assert len(values) == N                 # the last channel too
        import math
        assert [k for k in range(N) if math.isnan(values[k])] == sorted(
            k for lo, hi in ROIS for k in range(lo, hi + 1))


# --------------------------------------------------------------------------- #
# G4: "Standard filled" fills down to the axis
# --------------------------------------------------------------------------- #
def preview(state):
    """Render the inline preview (the program's own path) and return the
    image with its pixel map."""
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication
    from plotspe.gui_modern import plotting
    QApplication.instance() or QApplication([])
    png = plotting.render_preview_png(state)
    return QImage(png), plotting.last_preview_map()


def rgb(img, px, py):
    c = img.pixelColor(int(round(px)), int(round(py)))
    return c.red(), c.green(), c.blue()


def bluish(c):
    return c[2] > c[0] + 40


def reddish(c):
    return c[0] > c[2] + 40


@needs_gnuplot
@pytest.mark.parametrize("y2", [False, True])
@pytest.mark.parametrize("logy", [False, True])
def test_standard_filled_reaches_the_axis(tmp_path, monkeypatch, y2, logy):
    """A peak on a falling background: below the straight line from the
    first to the last point (where a closed polygon ends) the area under
    the curve is filled too — down to the bottom of the plot."""
    monkeypatch.chdir(tmp_path)
    counts = [int(40 - 0.3 * k + 300 * 2.718 ** (-0.5 * ((k - 30) / 2.5) ** 2))
              for k in range(64)]
    path = write_spe(str(tmp_path / "p.spe"), counts, [])
    over = dict(plotstyle="Standard filled", displayroi=False,
                plotway="Single plot channels")
    if logy:
        over.update(logcheck=True, logy2=True)
    else:
        over.update(yrange1="0", y2range1="0")
    st = make_state([path], **over)
    if y2:
        st.rows[0].y_axis = 2
    img, m = preview(st)
    for k in (5, 20, 45, 58):                   # under the curve, at the axis
        assert bluish(rgb(img, m.px_of(k), m.bottom - 4)), k


# --------------------------------------------------------------------------- #
# Punkt 5: y label "Counts" becomes "Counts/s" when divided by the livetime
# --------------------------------------------------------------------------- #
def _labels(cmds):
    return [c for c in cmds if c.startswith(("set ylabel", "set y2label"))]


@pytest.mark.parametrize("divliv, ylabel, y2label, want_y, want_y2", [
    (True, "Counts", "Counts", "Counts/s", "Counts/s"),
    (False, "Counts", "Counts", "Counts", "Counts"),
    (True, "Rate [cps]", "Counts", "Rate [cps]", "Counts/s"),
    (True, "Counts", "my y2", "Counts/s", "my y2"),
])
def test_default_counts_label_follows_the_livetime_division(
        divliv, ylabel, y2label, want_y, want_y2):
    st = make_state([MINI], divliv_var=divliv, ylabel=ylabel, y2label=y2label,
                    showy2=True)
    cmds = driver.build_gp_commands(st, "d.csv")
    assert _labels(cmds) == [
        'set ylabel "%s" textcolor rgb "#000000"' % want_y,
        'set y2label "%s" textcolor rgb "#000000"' % want_y2]
    spec = driver.build_plot_series(st)
    assert spec["ylabel"] == want_y and spec["y2label"] == want_y2


def test_livetime_label_helper():
    from plotspe.core.gnuplot_script import livetime_label
    assert livetime_label("Counts", True) == "Counts/s"
    assert livetime_label("Counts", False) == "Counts"
    assert livetime_label("counts", True) == "counts"      # own text
    assert livetime_label("Counts/s", True) == "Counts/s"




def test_window_switches_the_standard_label():
    from PySide6.QtWidgets import QApplication
    from plotspe.gui_modern.app import ModernWindow
    QApplication.instance() or QApplication([])
    win = ModernWindow(make_state([MINI]))
    win.ylabel.setText("Counts")
    win.divliv.setChecked(True)
    assert win.ylabel.text() == "Counts/s"
    win.divliv.setChecked(False)
    assert win.ylabel.text() == "Counts"
    win.ylabel.setText("Countrate [1/s]")         # the label of before A019
    win.divliv.setChecked(True)
    win.divliv.setChecked(False)
    assert win.ylabel.text() == "Counts"
    win.ylabel.setText("My rate")                 # own text stays
    win.divliv.setChecked(True)
    assert win.ylabel.text() == "My rate"
    win.close()


# --------------------------------------------------------------------------- #
# Punkt 6: cosmetics of the script
# --------------------------------------------------------------------------- #
def test_border_linewidth_is_a_number():
    cmds = driver.build_gp_commands(make_state([MINI], borderwidth="1"), "d")
    assert 'set border linewidth 1 linecolor rgb "#000000"' in cmds
    cmds = driver.build_gp_commands(make_state([MINI], borderwidth=" 2.5 "), "d")
    assert 'set border linewidth 2.5 linecolor rgb "#000000"' in cmds


def test_default_custom_commands_have_no_stray_quote_bracket():
    lines = P.custom_commands.splitlines()
    assert lines and not any(l.rstrip().endswith("')") for l in lines)
    assert lines[0] == ('#set label 1 sprintf("Ra-Da") at graph .401, '
                        'graph 0.3 tc rgb "blue"')


# --------------------------------------------------------------------------- #
# Punkt 8: the picture itself - a real gnuplot PNG, checked at its pixels
# --------------------------------------------------------------------------- #
PEAK = os.path.join(FIXTURES, "peak.spe")   # ROIs 10-10, 25-35, 48-49
PEAK_CAL = (1.5, 0.8, 0.004)
PEAK_ROIS = [(10, 10), (25, 35), (48, 49)]


@needs_gnuplot
@pytest.mark.parametrize("way", ["Single plot energy", "Single plot channels"])
def test_png_shows_roi_channels_in_roi_colour_and_neighbours_in_curve_colour(
        tmp_path, monkeypatch, way):
    """Filled steps on the preview canvas: inside each channel - its middle
    and 3 px within both of its borders - near the bottom (every box covers
    it) the colour is the ROI's for the ROI channels and the curve's for all
    others; a mixed colour (curve under the ROI) is neither."""
    monkeypatch.chdir(tmp_path)
    st = make_state([PEAK], plotway=way, plotstyle="Filled steps",
                    yrange1="0")
    img, m = preview(st)
    in_roi = {k for lo, hi in PEAK_ROIS for k in range(lo, hi + 1)}

    def x(c):
        return energy(c, PEAK_CAL) if "energy" in way else c
    for k in range(64):
        # the axis starts at 0: half of channel 0 lies outside
        left = max(m.px_of(x(k - 0.5)), m.left + 1)
        right = m.px_of(x(k + 0.5))
        assert right - left > 5                  # wide enough to look at
        for px in (left + 3, (left + right) / 2, right - 3):
            c = rgb(img, px, m.bottom - 4)
            if k in in_roi:
                assert reddish(c), (k, px, c)
            else:
                assert bluish(c), (k, px, c)


# --------------------------------------------------------------------------- #
# preview highlight and user ROI rectangles = the drawn ROI
# --------------------------------------------------------------------------- #
def _rect(cmd):
    m = re.search(r"from first (\S+), graph 0 to first (\S+), graph 1", cmd)
    return float(m.group(1)), float(m.group(2))


@pytest.mark.parametrize("way", ["Single plot energy", "Single plot channels"])
def test_highlight_and_user_rois_cover_the_drawn_channels(way):
    from plotspe.gui_modern import plotting
    st = make_state([PEAK], plotway=way, plotstyle="Filled steps")
    st.add_user_roi(PEAK, 40, 40)                # 1-channel user ROI

    def x(c):
        return energy(c, PEAK_CAL) if "energy" in way else c
    for index, (lo, hi) in enumerate(PEAK_ROIS):
        hl = plotting._highlight_object(st, (PEAK, index), "channels" in way)
        assert _rect(hl) == pytest.approx((x(lo - 0.5), x(hi + 0.5)))
    user = [c for c in driver.build_gp_commands(st, "d.csv")
            if c.startswith("set object 901")]
    lo, hi = _rect(user[0])
    assert (lo, hi) == pytest.approx((x(39.5), x(40.5)))
    assert hi - lo > 0.5                          # full channel width


# --------------------------------------------------------------------------- #
# matplotlib step line stays closed at the ROI borders
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("style", ["Steps", "Filled steps"])
def test_matplotlib_step_line_is_closed_at_roi_borders(style):
    from matplotlib.colors import to_hex
    from plotspe.core import mpl_backend
    spec = driver.build_plot_series(make_state([PEAK], plotstyle=style,
                                               mpl_usetex=False))
    s = spec["series"][0]
    edges, y = s["edges"], s["y"]
    ax = mpl_backend._build_figure(spec).axes[0]
    jumps = set()
    for coll in ax.collections:
        for seg in coll.get_segments():
            (x0, y0), (x1, y1) = seg[0], seg[-1]
            if abs(x0 - x1) < 1e-9:
                jumps.add((round(x0, 6), round(min(y0, y1), 6),
                           round(max(y0, y1), 6)))
    for lo, hi in PEAK_ROIS:
        for k in (lo, hi + 1):                   # into and out of the ROI
            want = (round(edges[k], 6), round(min(y[k - 1], y[k]), 6),
                    round(max(y[k - 1], y[k]), 6))
            assert want in jumps, (lo, hi, k)


# --------------------------------------------------------------------------- #
# one filled area per piece, every piece reads its rows
# --------------------------------------------------------------------------- #
@needs_gnuplot
@pytest.mark.parametrize("style", ["Filled steps", "Steps", "Standard",
                                   "Standard filled", "Impulses"])
def test_every_piece_reads_only_its_own_rows(tmp_path, style):
    """No curve reads the whole data file again for a few channels: all
    pieces together read each row about once (before, every ROI and
    every piece of the curve read all rows)."""
    cs = curves(make_state([PEAK], plotstyle=style), tmp_path)
    read = sum(len(c["rows"]) for c in cs)
    assert len(cs) > 3
    assert read <= 64 + 2 * len(cs), (read, len(cs))


@needs_gnuplot
@pytest.mark.parametrize("way", ["Single plot energy", "Single plot channels"])
def test_filled_steps_is_one_area_per_piece(tmp_path, way):
    """Filled steps draws each piece as one filled area (no seams between
    the channels); only the last channel, which has no next row, is a
    box of its own. A 1-channel ROI is not drawn under by the curve."""
    cs = curves(make_state([PEAK], plotway=way, plotstyle="Filled steps"),
                tmp_path)
    for c in cs:
        if c["style"] == "boxes":
            assert len(c["rows"]) == 1 and c["offset"] == 63
        else:
            assert c["style"] == "fillsteps"
    for style in ("Filled steps", "Steps"):
        cs = curves(make_state([PEAK], plotway=way, plotstyle=style), tmp_path)
        base = set().union(*(drawn_channels(c) for c in cs if c["color"] == BASE))
        assert 10 not in base                    # the 1-channel ROI 10-10


# --------------------------------------------------------------------------- #
# no fill style -> Filled steps is the step outline (as before)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("transparency", ["", "  ", "abc"])
def test_filled_steps_without_fill_style_draws_the_step_outline(transparency):
    filled = make_state([PEAK], plotstyle="Filled steps", transparency=transparency)
    steps = make_state([PEAK], plotstyle="Steps", transparency=transparency)
    plot = [c for c in driver.build_gp_commands(filled, "d") if c.startswith("plot")]
    assert plot == [c for c in driver.build_gp_commands(steps, "d")
                    if c.startswith("plot")]
    assert " with boxes " not in plot[0] and " with fillsteps " not in plot[0]
    # with a fill style it stays one filled area per piece
    plot = [c for c in driver.build_gp_commands(
        make_state([PEAK], plotstyle="Filled steps", transparency="0.5"), "d")
        if c.startswith("plot")]
    assert " with fillsteps " in plot[0]


# --------------------------------------------------------------------------- #
# the autoscaled x axis starts at 0 as before A019
# --------------------------------------------------------------------------- #
@needs_gnuplot
@pytest.mark.parametrize("way", ["Single plot energy", "Single plot channels",
                                 "Multiple plots energy"])
@pytest.mark.parametrize("style", ["Filled steps", "Steps"])
def test_axis_starts_at_zero_when_half_of_channel_0_lies_below(
        tmp_path, monkeypatch, way, style):
    """k0 = 0: channel 0 covers [-k1/2, k1/2] - with the x min field blank
    the preview axis starts at 0 (before: -200 keV for 4096 channels),
    and the x2 prediction agrees."""
    from plotspe.gui_modern import plotting
    monkeypatch.chdir(tmp_path)
    counts = [100 + (k % 7) for k in range(4096)]
    path = write_spe(str(tmp_path / "s.spe"), counts, [(100, 120)],
                     (0.0, 0.479, 0.0))
    st = make_state([path], plotway=way, plotstyle=style)
    preview(st)
    assert plotting.last_preview_map().x_min == 0
    cols = driver._x_columns(st)
    assert min(cols[0][1]) == 0
    # an own x min, a log axis or a spectrum far above 0: as gnuplot likes
    assert not driver.x_starts_at_zero(make_state([path], plotway=way,
                                                  plotstyle=style, xrange1="5"))
    assert not driver.x_starts_at_zero(make_state([path], plotway=way,
                                                  plotstyle=style, logx=True))
    high = write_spe(str(tmp_path / "h.spe"), counts, [], (1024.0, 0.5, 0.0))
    if "energy" in way:
        assert not driver.x_starts_at_zero(make_state([high], plotway=way,
                                                      plotstyle=style))
        preview(make_state([high], plotway=way, plotstyle=style))
        assert plotting.last_preview_map().x_min > 900


@needs_gnuplot
@pytest.mark.parametrize("first, then", [("Filled steps", "Standard"),
                                         ("Steps", "Filled steps"),
                                         ("Standard", "Steps")])
def test_interactive_window_has_the_floor_only_when_wanted(
        tmp_path, monkeypatch, first, then):
    """Played into ONE live gnuplot, the second plot has the x range of a
    fresh gnuplot that only plotted it - "set xrange [0<*:]" does not stay
    behind - and no reset is sent while the floor stays."""
    from tests.test_interactive_ranges import _data_file, _show, _streams
    from tests.test_second_x_axis import _FakeGp
    from plotspe.gui_modern import plotting
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    spectra = [write_spe(str(tmp_path / ("%s.spe" % n)),
                         [5 + k % 3 for k in range(64)], [], (0.0, 0.5, 0.0))
               for n in "abc"]
    data = _data_file(spectra, tmp_path)

    def state(style):
        return make_state(spectra[:2], plotstyle=style)
    one, two = _streams([state(first), state(then)], data)
    fresh = _streams([state(then)], data)[0]
    assert _show(one + two, tmp_path, "both.png") == _show(fresh, tmp_path,
                                                           "f.png")
    same = _streams([state(first), state(first)], data)[1]
    assert "set xrange [*:*]" not in same
