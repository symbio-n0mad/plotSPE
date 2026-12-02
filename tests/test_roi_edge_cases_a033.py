"""A033 — ROI edge cases of the plot, in both engines.

Points 1-3 of A033 (from A019) were built in A021 for gnuplot and
the default matplotlib look; these tests hold them in the combinations
that came since: the matplotlib looks "gnuplot" and "modern" (A028) and the
row's own ROI switch (A030). Point 9: an x-offset per spectrum shifts the
ROIs with their curve — gnuplot left every ROI out while one was set,
matplotlib coloured them; now both draw the same shifted ROIs.

gnuplot is checked through ``set table`` (what it really computes,
:func:`test_plot_roi_a019.curves`), matplotlib through the artists of the
built figure.
"""
import re

import pytest

from test_plot_roi_a019 import (BASE, ROI, curves, defined_rows,
                                drawn_channels, make_state, needs_gnuplot,
                                write_spe)

from plotspe.gui_modern import driver

pytest.importorskip("matplotlib")

CAL = (1.5, 0.8, 0.004)
N = 24
ALL_STYLES = ["Filled steps", "Steps", "Standard", "Standard filled",
              "Impulses"]
LOOKS = ["gnuplot", "modern"]
WAYS = ["Single plot energy", "Single plot channels"]


def counts(peak_at=None):
    c = [40 + (k * 7) % 13 for k in range(N)]
    if peak_at is not None:
        c[peak_at] = 300
    return c


def spe(tmp_path, name, rois, cal=CAL, peak_at=None):
    return write_spe(str(tmp_path / name), counts(peak_at), rois, cal)


def mpl_state(paths, look, **over):
    return make_state(paths, plot_engine="matplotlib", mpl_style=look,
                      mpl_usetex=False, **over)


def mpl_axes(state):
    from plotspe.core import mpl_backend
    spec = driver.build_plot_series(state)
    return spec, mpl_backend._build_figure(spec).axes[0]


def _hexes(colors):
    from matplotlib.colors import to_hex
    return {to_hex(c) for c in colors}


def mpl_roi_artists(ax):
    """The data artists drawn in the ROI colour (the modern ROI bands —
    ``axvspan`` rectangles — not included): ``(kind, artist)``."""
    from matplotlib.collections import LineCollection, PolyCollection
    from matplotlib.patches import StepPatch
    from matplotlib.colors import to_hex
    out = []
    for line in ax.lines:
        if to_hex(line.get_color()) == ROI:
            out.append(("line", line))
    for p in ax.patches:
        if isinstance(p, StepPatch) and ROI in _hexes(
                [p.get_edgecolor(), p.get_facecolor()]):
            out.append(("stairs", p))
    for coll in ax.collections:
        if isinstance(coll, LineCollection) and ROI in _hexes(
                coll.get_edgecolor()):
            out.append(("vlines", coll))
        elif isinstance(coll, PolyCollection) and ROI in _hexes(
                coll.get_facecolor()):
            out.append(("fill", coll))
    return out


def mpl_roi_x(ax):
    """x positions of everything drawn in the ROI colour: the points of a
    line, the borders of a step piece, the x of a vertical line."""
    xs = set()
    for kind, a in mpl_roi_artists(ax):
        if kind == "line":
            xs |= {round(float(v), 3) for v in a.get_xdata()}
        elif kind == "stairs":
            xs |= {round(float(v), 3) for v in a.get_data().edges}
        elif kind == "vlines":
            xs |= {round(float(seg[0][0]), 3) for seg in a.get_segments()}
    return xs


def mpl_roi_channels(ax, s):
    """The channels of series *s* drawn in the ROI colour."""
    def index(values, v):
        hits = [k for k, w in enumerate(values) if abs(w - v) < 1e-6]
        assert hits, v
        return hits[0]
    chans = set()
    for kind, a in mpl_roi_artists(ax):
        if kind == "line":
            chans |= {index(s["x"], v) for v in a.get_xdata()}
        elif kind == "stairs":
            data = a.get_data()
            lo = index(s["edges"], data.edges[0])
            chans |= set(range(lo, lo + len(data.values)))
        elif kind == "vlines":
            for seg in a.get_segments():
                x = seg[0][0]
                # a ROI line of an impulse/1-channel ROI stands at a centre;
                # the closing jump of a step piece at a border (no channel)
                if any(abs(w - x) < 1e-6 for w in s["x"]):
                    chans.add(index(s["x"], x))
    return chans


def mpl_bands(ax):
    """The modern ROI bands (A028): ``(left, right)`` per band."""
    from matplotlib.patches import Rectangle
    out = []
    for p in ax.patches:
        if type(p) is Rectangle and ROI in _hexes([p.get_facecolor()]):
            x0 = p.get_x()
            out.append((round(x0, 3), round(x0 + p.get_width(), 3)))
    return sorted(out)


def gp_roi_x(cs):
    """x positions of the drawn points of every ROI-coloured gnuplot curve."""
    return {round(r[0], 3) for c in cs if c["color"] == ROI
            for r in c["rows"] if r[-1] != "u"}


def gp_roi_channels(cs):
    return set().union(*(drawn_channels(c) for c in cs if c["color"] == ROI))


# ---------------------------------------------------- Punkt 1: 1-channel ROI
@needs_gnuplot
@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("style", ["Standard", "Standard filled"])
def test_p1_gnuplot_one_channel_roi_only_where_switched_on(tmp_path, way,
                                                          style):
    a = spe(tmp_path, "a.spe", [(6, 6)], peak_at=6)
    b = spe(tmp_path, "b.spe", [(9, 9)], cal=(100.0, 1.0, 0.0), peak_at=9)
    st = make_state([a, b], plotway=way, plotstyle=style)
    st.rows[1].show_roi = False                # A030: b's ROIs not coloured
    overlays = [c for c in curves(st, tmp_path) if c["color"] == ROI]
    assert [c["style"] for c in overlays] == ["impulses"]
    assert defined_rows(overlays[0]) == {6}
    (row,) = [r for r in overlays[0]["rows"] if r[-1] != "u"]
    want_x = 6 if "channels" in way else CAL[0] + CAL[1] * 6 + CAL[2] * 36
    assert row[0] == pytest.approx(want_x) and row[1] == pytest.approx(300)


@pytest.mark.parametrize("look", LOOKS)
@pytest.mark.parametrize("style", ["Standard", "Standard filled"])
def test_p1_matplotlib_one_channel_roi_in_both_looks(tmp_path, look, style):
    a = spe(tmp_path, "a.spe", [(6, 6)], peak_at=6)
    b = spe(tmp_path, "b.spe", [(9, 9)], cal=(100.0, 1.0, 0.0), peak_at=9)
    st = mpl_state([a, b], look, plotstyle=style)
    st.rows[1].show_roi = False
    spec, ax = mpl_axes(st)
    s = spec["series"][0]
    lines = [(round(seg[0][0], 6), min(seg[0][1], seg[-1][1]),
              max(seg[0][1], seg[-1][1]))
             for kind, coll in mpl_roi_artists(ax) if kind == "vlines"
             for seg in coll.get_segments()]
    assert lines == [(round(s["x"][6], 6), 0, 300)]
    if look == "modern":                       # the band: the whole channel
        e = s["edges"]
        assert mpl_bands(ax) == [(round(e[6], 3), round(e[7], 3))]
    else:
        assert mpl_bands(ax) == []


# --------------------------------------------- Punkt 2: ROI beyond the end
@needs_gnuplot
@pytest.mark.parametrize("style", ALL_STYLES)
@pytest.mark.parametrize("look", LOOKS)
def test_p2_roi_beyond_the_end_is_cut_like_gnuplot(tmp_path, style, look):
    """ROI 18-30 on 24 channels: both engines colour 18..23; ROI 30-40 lies
    wholly behind the end: nothing, in both, and no error."""
    path = spe(tmp_path, "e.spe", [(18, 30), (30, 40)])
    gp = gp_roi_channels(curves(make_state([path], plotstyle=style),
                                tmp_path))
    assert gp == set(range(18, N))
    spec, ax = mpl_axes(mpl_state([path], look, plotstyle=style))
    s = spec["series"][0]
    assert mpl_roi_channels(ax, s) == gp
    if look == "modern":
        assert mpl_bands(ax) == [(round(s["edges"][18], 3),
                                  round(s["edges"][N], 3))]


@needs_gnuplot
@pytest.mark.parametrize("style", ALL_STYLES)
def test_p2_roi_wholly_behind_the_end_draws_nothing(tmp_path, style):
    path = spe(tmp_path, "f.spe", [(30, 40)])
    cs = curves(make_state([path], plotstyle=style), tmp_path)
    assert not [c for c in cs if c["color"] == ROI]
    for look in LOOKS:
        _spec, ax = mpl_axes(mpl_state([path], look, plotstyle=style))
        assert mpl_roi_artists(ax) == [] and mpl_bands(ax) == []


# ---------------------------------------- Punkt 3: ROI over the whole spectrum
@pytest.mark.parametrize("style", ALL_STYLES[:4])
@pytest.mark.parametrize("look", LOOKS)
def test_p3_matplotlib_whole_roi_keeps_the_legend_in_both_looks(tmp_path,
                                                                style, look):
    import math
    from matplotlib.patches import StepPatch
    from matplotlib.colors import to_hex
    path = spe(tmp_path, "w.spe", [(0, N - 1)])
    _spec, ax = mpl_axes(mpl_state([path], look, plotstyle=style))
    legend = ax.get_legend()
    assert legend is not None
    assert [t.get_text() for t in legend.get_texts()] == ["s0"]
    for line in ax.lines:                      # no curve piece in s0's colour
        if to_hex(line.get_color()) == BASE:
            assert len(line.get_xdata()) == 0
    for coll in ax.collections:                # no fill of it under the ROI
        if BASE in _hexes(list(coll.get_facecolor())
                          + list(coll.get_edgecolor())):
            assert not any(len(p.vertices) for p in coll.get_paths())
    for p in ax.patches:
        if isinstance(p, StepPatch) and to_hex(p.get_edgecolor()) == BASE:
            assert all(math.isnan(v) for v in p.get_data().values)


@needs_gnuplot
@pytest.mark.parametrize("style", ALL_STYLES)
def test_p3_whole_roi_switched_off_draws_the_plain_curve(tmp_path, style):
    """A030 with a ROI over the whole spectrum: the row's switch off draws
    the spectrum as without ROIs — the whole curve, one legend entry."""
    path = spe(tmp_path, "w.spe", [(0, N - 1)])
    st = make_state([path], plotstyle=style, plotway="Single plot channels")
    st.rows[0].show_roi = False
    cs = curves(st, tmp_path)
    assert not [c for c in cs if c["color"] == ROI]
    assert [c["title"] for c in cs].count("s0") == 1
    drawn = set().union(*(drawn_channels(c) for c in cs))
    assert drawn == set(range(N))
    for look in LOOKS:
        sm = mpl_state([path], look, plotstyle=style,
                       plotway="Single plot channels")
        sm.rows[0].show_roi = False
        _spec, ax = mpl_axes(sm)
        assert mpl_roi_artists(ax) == [] and mpl_bands(ax) == []
        assert [t.get_text() for t in ax.get_legend().get_texts()] == ["s0"]


# ----------------------------------------- Punkt 9: x-offset shifts the ROIs
@needs_gnuplot
@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("style", ALL_STYLES)
def test_p9_x_offset_shifts_the_rois_in_both_engines(tmp_path, way, style):
    """Two spectra with ROI 10-11 and an x-offset of 10: the ROIs of the
    second one are coloured 10 to the right, the same in gnuplot (before:
    no ROI at all) and in both matplotlib looks; the row's ROI switch
    (A030) still takes them out."""
    a = spe(tmp_path, "a.spe", [(10, 11)])
    b = spe(tmp_path, "b.spe", [(10, 11)])
    alone = gp_roi_x(curves(make_state([a], plotstyle=style, plotway=way),
                            tmp_path))
    assert alone
    shifted = {round(x + 10, 3) for x in alone}
    st = make_state([a, b], plotstyle=style, plotway=way, xoffset_var="10")
    assert gp_roi_x(curves(st, tmp_path)) == alone | shifted
    for look in LOOKS:
        _spec, ax = mpl_axes(mpl_state([a, b], look, plotstyle=style,
                                       plotway=way, xoffset_var="10"))
        assert mpl_roi_x(ax) == alone | shifted, look
    st.rows[1].show_roi = False
    assert gp_roi_x(curves(st, tmp_path)) == alone


@pytest.mark.parametrize("way", WAYS)
def test_p9_modern_bands_follow_the_offset(tmp_path, way):
    a = spe(tmp_path, "a.spe", [(10, 11)])
    b = spe(tmp_path, "b.spe", [(10, 11)])
    spec, ax = mpl_axes(mpl_state([a, b], "modern", plotway=way,
                                  xoffset_var="10"))
    e = spec["series"][0]["edges"]
    left, right = round(e[10], 3), round(e[12], 3)
    assert mpl_bands(ax) == [(left, right),
                             (round(left + 10, 3), round(right + 10, 3))]


@pytest.mark.parametrize("way", WAYS)
def test_p9_user_roi_rectangles_follow_the_offset(tmp_path, way):
    a = spe(tmp_path, "a.spe", [])
    b = spe(tmp_path, "b.spe", [])
    st = make_state([a, b], plotway=way, xoffset_var="10")
    st.set_user_rois(a, [(3, 4)])
    st.set_user_rois(b, [(3, 4)])
    cmds = driver.build_gp_commands(st, "d.csv")
    spans = [tuple(float(v) for v in m.groups()) for c in cmds
             for m in [re.search(r"rectangle from first (\S+), graph 0 "
                                 r"to first (\S+), graph 1", c)] if m]
    if "channels" in way:
        lo, hi = 2.5, 4.5
    else:
        lo = CAL[0] + CAL[1] * 2.5 + CAL[2] * 2.5 ** 2
        hi = CAL[0] + CAL[1] * 4.5 + CAL[2] * 4.5 ** 2
    assert spans == [pytest.approx((lo, hi), abs=1e-4),
                     pytest.approx((lo + 10, hi + 10), abs=1e-4)]


# --------------------------- Punkt 8 (A030 review): blank ROI switch = on
@pytest.mark.parametrize("value, on", [
    ("", True), ("  ", True), (None, True), ("maybe", True), ([], True),
    ("false", False), (" No ", False), ("0", False), (0, False), (False, False),
    ("true", True), ("yes", True), (1, True), (True, True)])
def test_p8_show_roi_of_reads_blank_as_on(value, on):
    from plotspe.core import configfile
    assert configfile.show_roi_of(value) is on


def test_p8_blank_switch_in_a_config_loads_on_everywhere(tmp_path):
    """A hand-written config with ``"show_roi": ""``: a template row and the
    window state read it as on — ``enabled`` keeps
    reading a blank as off (the original program's ``bool("")``)."""
    import plotSPE as P
    from plotspe.core import configfile
    from plotspe.gui_modern.state import GuiState
    row = {"file_path": "", "show_roi": "", "enabled": ""}
    assert configfile._row(row)["show_roi"] is True
    assert configfile._row(row)["enabled"] is False
    state = GuiState.from_config([dict(row, file_path="x.spe", enabled=True)],
                                 [dict(P.EXTRA_CONFIG[0])])
    assert state.rows[0].show_roi is True
