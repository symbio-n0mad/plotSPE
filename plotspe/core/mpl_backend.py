"""matplotlib plotting backend — the alternative plotting engine.

gnuplot stays the default and the main functional focus; this engine exists
mostly to export **.pgf** for direct ``\\input{}`` into LaTeX documents, and it
also renders pdf/png and an interactive matplotlib window.

The LaTeX-related rcParams (texsystem, usetex, font family, rcfonts, preamble)
come from the user's settings, so they are fully configurable in Advanced
settings. The exact equivalents the author asked for are always applied::

    plt.rcParams.update({
        "pgf.texsystem": "pdflatex",
        "text.usetex": True,
        "font.family": "sans-serif",
        "pgf.rcfonts": False,
        "pgf.preamble": r"...",
    })

and every axis gets the ``StrMethodFormatter("{x:g}")`` tick formatter to avoid
the ``\\mathdefault`` LaTeX errors matplotlib's default formatter can trigger in
the pgf output.

A second x axis in another unit (``spec["x2"]``, A006) is an identity
``secondary_xaxis("top")`` carrying the unit's ticks from
``plotspe.core.units`` — set after the ranges, with the twin y axis.

The second y axis as a conversion of y1 (``spec["y2conv"]``, A059) is an
identity ``secondary_yaxis("right")`` carrying the ticks of
``plotspe.core.axis_transform.y2_tics`` for the current view, so it follows
zooming; no ``twinx`` then (every spectrum is on y1).

Spectra assigned to the secondary y axis (``y_axis == 2``, A005) are drawn on
``ax.twinx()`` with their own range, log scale, ticks and label (the y2
settings) — the formatter workaround applies there too, and one legend lists
the spectra of both axes.

The look (A028, ``spec["mpl_style"]``, :mod:`plotspe.core.mpl_styles`):
"gnuplot" draws exactly as before A028; "modern" adds its rcParams, opens
the axes (no top/right spine, except where a second axis sits), puts a
subtle grid behind the data, minor ticks, a frameless legend, ROI bands and
the constrained layout. The plot_style settings (A027) still win where the
user set them; everything else (colours, ranges, axes, LaTeX) is the same.

matplotlib is imported lazily so the gnuplot path never depends on it.
"""

from __future__ import annotations

import math
import os


def matplotlib_available() -> bool:
    """Whether matplotlib can be imported (the engine is usable)."""
    try:
        import matplotlib  # noqa: F401
        return True
    except Exception:
        return False


# gnuplot key-placement label -> matplotlib legend loc (best-effort mapping;
# gnuplot has more positions than matplotlib, unknown ones fall back to "best").
_KEY_LOC = {
    "top left in": "upper left", "top right in": "upper right",
    "top center in": "upper center", "top center in horiz": "upper center",
    "bottom left in": "lower left", "bottom right in": "lower right",
    "left in": "center left", "right in": "center right", "center in": "center",
}


def _rc_params(settings: dict, style: str = "gnuplot") -> dict:
    """rcParams from the user's matplotlib/LaTeX settings.

    Always sets the pgf equivalents so a .pgf embeds cleanly in LaTeX, and puts
    the same preamble on ``text.latex.preamble`` so pdf/png with ``usetex`` use
    the identical packages/commands. The rcParams of the *style* (A028; none
    for "gnuplot") come first, the user's settings on top."""
    from plotspe.core import mpl_styles, plot_style
    preamble = settings.get("mpl_preamble", "") or ""
    rc = mpl_styles.rc_params(style)
    rc.update({
        "pgf.texsystem": settings.get("mpl_texsystem", "pdflatex") or "pdflatex",
        "text.usetex": bool(settings.get("mpl_usetex", True)),
        "font.family": settings.get("mpl_font_family", "sans-serif") or "sans-serif",
        "pgf.rcfonts": bool(settings.get("mpl_rcfonts", False)),
        "pgf.preamble": preamble,
        "text.latex.preamble": preamble,
    })
    # A052: the style's own LaTeX font in front of the user's preamble (not
    # in the PGF preamble: a .pgf keeps the document's fonts)
    tex_font = mpl_styles.tex_font_preamble(style) if rc["text.usetex"] else ""
    if tex_font:
        rc["text.latex.preamble"] = tex_font + "\n" + preamble
    # A027: the font size of title, axis labels and tics (blank = as before)
    size = plot_style.number(settings.get("font_size", ""))
    if size is not None:
        rc["font.size"] = size
    return rc


def _to_float(value):
    """Parse a range-bound string (accepts a locale comma) or return None."""
    if value is None:
        return None
    text = str(value).strip().replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def visible_y_extent(series, x_lo, x_hi, log=False, steps=False,
                     to_zero=False):
    """The lowest and highest y of *series* (the dicts of
    :func:`plotspe.gui_modern.driver.build_plot_series`) inside the x
    window *x_lo*..*x_hi* — what gnuplot autoscales y over when x has a
    range (A058) —, or None when nothing is in it.

    - points with x_lo <= x <= x_hi; with *steps* every channel whose
      step (``edges[k]``..``edges[k+1]``) reaches into the window;
    - *to_zero*: the curves are drawn down to 0 and gnuplot counts 0 in
      (filled lines, impulses — not the filled steps);
    - *log*: only values > 0 count (0 and below cannot be drawn).
    Non-finite values are left out."""
    lo, hi = min(x_lo, x_hi), max(x_lo, x_hi)
    found = []
    for s in series:
        x, y = s["x"], s["y"]
        if steps:
            edges = _edges_of(s)
            inside = (k for k in range(len(y))
                      if min(edges[k], edges[k + 1]) < hi
                      and max(edges[k], edges[k + 1]) > lo)
        else:
            inside = (k for k in range(len(y)) if lo <= x[k] <= hi)
        found.extend(y[k] for k in inside)
    found = [v for v in found if math.isfinite(v) and (v > 0 or not log)]
    if not found:
        return None
    y_min, y_max = min(found), max(found)
    if to_zero and not log:
        y_min, y_max = min(y_min, 0.0), max(y_max, 0.0)
    return y_min, y_max


def _autoscale_y_to_view(ax, spec, series_subset):
    """y autoscale over the data inside the x window of *ax* only (A058),
    as gnuplot does for an x range: the y data limits become those of
    :func:`visible_y_extent`, and matplotlib's own autoscale (margins,
    sticky edges, log scale) runs on them. Zoomed in beside a high peak,
    the spectrum fills the height instead of lying flat at the bottom.
    Without data in the window the limits stay as they are."""
    style = (spec.get("plotstyle") or "").lower()
    steps = "steps" in style
    extent = visible_y_extent(
        series_subset, *ax.get_xlim(), log=ax.get_yscale() == "log",
        steps=steps,
        # as gnuplot: "filledcurves" and impulses count 0 in, "fillsteps"
        # only its data
        to_zero=("filled" in style and not steps) or style == "impulses")
    if extent is None:
        return
    ax.dataLim.intervaly = extent
    ax.autoscale_view(scalex=False, scaley=True)
    # curves drawn down to 0 (and nothing below it): y starts at 0, as in
    # gnuplot — not at matplotlib's margin under it
    if extent[0] == 0.0 and ax.get_yscale() != "log" \
            and ax.get_ylim()[0] < 0.0 < ax.get_ylim()[1]:
        ax.set_ylim(bottom=0.0)


def _x_range_set(spec):
    return any(_to_float(v) is not None for v in spec["xrange"])


def _apply_ranges(ax, spec, series_subset=()):
    """x and y range of the main axes. With an x range and y (or one of its
    bounds) automatic, y is scaled over the visible data only (A058)."""
    x1, x2 = (_to_float(v) for v in spec["xrange"])
    y1, y2 = (_to_float(v) for v in spec["yrange"])
    if x1 is not None or x2 is not None:
        ax.set_xlim(left=x1, right=x2)
        if (y1 is None or y2 is None) and series_subset:
            _autoscale_y_to_view(ax, spec, series_subset)
    if y1 is not None or y2 is not None:
        ax.set_ylim(bottom=y1, top=y2)


def _apply_y2(ax2, spec, series_subset=()):
    """Range, log scale, ticks and label of the secondary y axis (A005) —
    each its own, independent of y1; automatic, it is scaled over the
    visible data where x has a range (A058)."""
    y1, y2 = (_to_float(v) for v in spec.get("y2range", ("", "")))
    if spec.get("logy2"):
        ax2.set_yscale("log")
    if (y1 is None or y2 is None) and series_subset and _x_range_set(spec):
        _autoscale_y_to_view(ax2, spec, series_subset)
    if y1 is not None or y2 is not None:
        ax2.set_ylim(bottom=y1, top=y2)
    if spec.get("y2label"):
        ax2.set_ylabel(spec["y2label"], color=spec.get("y2color") or "#000000")
    if not spec.get("y2tics", True):
        ax2.tick_params(axis="y", which="both", right=False, labelright=False)
    from matplotlib import ticker
    ax2.yaxis.set_major_formatter(ticker.StrMethodFormatter("{x:g}"))


def _apply_x2(ax, spec, scale):
    """The second x axis in another unit (A006): an identity
    ``secondary_xaxis("top")`` — a copy of x1, linear or log like it — whose
    ticks come from :func:`plotspe.core.units.x2_tics` for the current view
    (so they follow zooming in the interactive window): round values of the
    unit, each at its x1 position, none where the unit is undefined (E <= 0
    for a wavelength). Plain-text labels (the ``\\mathdefault`` workaround).
    Returns the secondary axis."""
    from matplotlib import ticker
    from plotspe.core import units

    x2 = spec["x2"]
    logx = bool(spec.get("logx"))
    labels = {}

    class _UnitLocator(ticker.Locator):
        def tick_values(self, vmin, vmax):
            tics = units.x2_tics(scale, vmin, vmax, logx)
            labels.clear()
            labels.update(tics)
            return [x for x, _ in tics]

        def __call__(self):
            vmin, vmax = self.axis.get_view_interval()
            return self.tick_values(vmin, vmax)

    def _label(x, pos=None):
        if x in labels:
            return labels[x]
        value = scale.to_x2(x)
        return units.format_tic(value) if value is not None else ""

    sec = ax.secondary_xaxis("top")
    sec.xaxis.set_major_locator(_UnitLocator())
    sec.xaxis.set_minor_locator(ticker.NullLocator())
    sec.xaxis.set_major_formatter(ticker.FuncFormatter(_label))
    if not x2.get("x2tics", True):
        sec.tick_params(axis="x", which="both", top=False, labeltop=False)
    if x2.get("label"):
        sec.set_xlabel(x2["label"], color=x2.get("color") or "#000000")
    return sec


def _apply_y2conv(ax, spec, conv):
    """The second y axis as a conversion of y1 (A059): an identity
    ``secondary_yaxis("right")`` — a copy of y1, linear or log like it —
    whose ticks come from :func:`plotspe.core.axis_transform.y2_tics` for
    the current view (they follow zooming and the mouse wheel): round
    values of f, each at its y1 position; none where f is not strictly
    monotonic on the view or undefined. Plain-text labels (the
    ``\\mathdefault`` workaround). Returns the secondary axis."""
    from matplotlib import ticker
    from plotspe.core import axis_transform, units

    scale = conv.get("scale")
    logy = bool(spec.get("logy"))
    labels = {}

    class _ConversionLocator(ticker.Locator):
        def tick_values(self, vmin, vmax):
            # y2_tics never raises and ends quickly (zoom, mouse wheel)
            tics = (axis_transform.y2_tics(scale, vmin, vmax, logy)
                    if scale is not None else [])
            labels.clear()
            labels.update(tics)
            return [y for y, _ in tics]

        def __call__(self):
            vmin, vmax = self.axis.get_view_interval()
            return self.tick_values(vmin, vmax)

    def _label(y, pos=None):
        if y in labels:
            return labels[y]
        try:
            value = scale.to_y2(y) if scale is not None else None
            return units.format_tic(value) if value is not None else ""
        except Exception:
            return ""

    sec = ax.secondary_yaxis("right")
    sec._plotspe_y2 = True          # the preview keeps room for it (A058)
    sec.yaxis.set_major_locator(_ConversionLocator())
    sec.yaxis.set_minor_locator(ticker.NullLocator())
    sec.yaxis.set_major_formatter(ticker.FuncFormatter(_label))
    if not conv.get("y2tics", True) or scale is None:
        sec.tick_params(axis="y", which="both", right=False, labelright=False)
    if conv.get("label"):
        sec.set_ylabel(conv["label"], color=spec.get("y2color") or "#000000")
    return sec


def _apply_mathdefault_workaround(ax):
    """Force plain ``{x:g}`` tick labels on both axes.

    matplotlib's default formatter wraps tick labels in ``\\mathdefault{}``,
    which errors in the pgf/LaTeX output unless the macro is defined; this is the
    equivalent the author asked to include for every axis."""
    from matplotlib import ticker
    ax.xaxis.set_major_formatter(ticker.StrMethodFormatter("{x:g}"))
    ax.yaxis.set_major_formatter(ticker.StrMethodFormatter("{x:g}"))


def _edges_of(s):
    """The n+1 channel borders of a series: its ``edges`` (driver), else
    half-way between the x values (outer ones half a step out)."""
    edges = s.get("edges")
    x = s["x"]
    if edges and len(edges) == len(x) + 1:
        return list(edges)
    if len(x) < 2:
        return [x[0] - 0.5, x[0] + 0.5] if x else []
    mids = [(a + b) / 2.0 for a, b in zip(x, x[1:])]
    return [x[0] - (mids[0] - x[0])] + mids + [x[-1] + (x[-1] - mids[-1])]


def _draw_series(ax, spec, series_subset):
    """Draw spectra (curves + ROI highlights) onto one y axis.

    A019: the step styles draw channel k over [E(k-1/2), E(k+1/2)] like the
    gnuplot plot (``ax.stairs`` between the series' ``edges``), the last
    channel included. A ROI lo..hi is drawn in the ROI colour on exactly
    those channels, and the spectrum's own curve leaves them out (no mixed
    colour); filled line styles fill down to the axis in pieces between the
    ROIs (``gnuplot_script.base_runs``)."""
    from plotspe.core.gnuplot_script import base_runs
    from plotspe.core import mpl_styles

    look = mpl_styles.look(spec.get("mpl_style"))
    style = (spec.get("plotstyle") or "").lower()
    filled = "filled" in style
    steps = "steps" in style
    impulses = style == "impulses"

    roi_color = spec.get("roicolor") or "#ff0000"
    show_roi = spec.get("displayroi")
    # A027 line width (plot_style): the curves get it, the ROI overlays
    # keep their 1.3 : 1 ratio; None = the style's width (gnuplot: 1.0, as
    # before A028)
    lw = (spec.get("style") or {}).get("line_width") or look["line_width"]
    fill_alpha, roi_alpha = look["fill_alpha"], look["roi_fill_alpha"]
    lw_roi = 1.3 * lw
    lw_imp = 0.8 * lw
    for s in series_subset:
        x, y, color = s["x"], s["y"], s["color"]
        # a ROI beyond the spectrum's end is cut there, like gnuplot does
        # (A021 Punkt 8; before, matplotlib left the whole ROI out)
        # the global "Display ROI" is the main switch, the series' own
        # "show_roi" (the row's ROI switch, A030) can only turn its ROIs off
        shown = show_roi and s.get("show_roi", True) is not False
        rois = [(lo, min(hi, len(y) - 1))
                for lo, hi in (s.get("rois", []) if shown else [])
                if 0 <= lo <= hi and lo < len(y)]
        label = s["label"] or None
        if impulses:
            ax.vlines(x, 0, y, colors=color, linewidth=lw_imp, label=label)
        elif steps:
            edges = _edges_of(s)
            base = list(y)
            for lo, hi in rois:
                for k in range(lo, hi + 1):
                    base[k] = float("nan")
            _stairs(ax, spec, base, edges, color=color,
                    linestyle=s["linestyle"], linewidth=lw, baseline=None,
                    label=label)
            if filled:
                _stairs(ax, spec, base, edges, fill=True, color=color,
                        alpha=fill_alpha, linewidth=0)
        else:
            runs = base_runs(rois, len(y)) if rois else [(0, len(y) - 1)]
            if not runs:
                # one ROI covers the whole spectrum: no curve under it (no
                # mixed fill), but the legend entry stays (A021 Punkt 6)
                ax.plot([], [], color=color, linestyle=s["linestyle"],
                        linewidth=lw, label=label)
            for r, (a, b) in enumerate(runs):
                ax.plot(x[a:b + 1], y[a:b + 1], color=color,
                        linestyle=s["linestyle"], linewidth=lw,
                        label=label if r == 0 else None)
                if filled:
                    ax.fill_between(x[a:b + 1], y[a:b + 1], color=color,
                                    alpha=fill_alpha, linewidth=0)
        # each ROI channel range in the ROI colour, on top of the curve —
        # the matplotlib equivalent of the gnuplot "Display ROI" overlay
        for lo, hi in rois:
            xs, ys = x[lo:hi + 1], y[lo:hi + 1]
            if look["roi_band_alpha"]:
                _roi_band(ax, spec, s, lo, hi, roi_color,
                          look["roi_band_alpha"])
            if impulses:
                ax.vlines(xs, 0, ys, colors=roi_color, linewidth=lw)
            elif steps:
                edges = _edges_of(s)
                es = edges[lo:hi + 2]
                _stairs(ax, spec, ys, es, color=roi_color,
                        linestyle=s["linestyle"], linewidth=lw_roi,
                        baseline=None)
                # the jumps at the ROI borders, as gnuplot draws them (A019):
                # into the ROI in the colour of what comes before,
                # out of it in the ROI colour — the line stays closed
                inside = {k for a, b in rois for k in range(a, b + 1)}
                if lo > 0:
                    ax.vlines(edges[lo], y[lo - 1], y[lo],
                              colors=roi_color if lo - 1 in inside else color,
                              linestyles=s["linestyle"],
                              linewidth=lw_roi if lo - 1 in inside else lw)
                if hi + 1 < len(y):
                    ax.vlines(edges[hi + 1], y[hi], y[hi + 1], colors=roi_color,
                              linestyles=s["linestyle"], linewidth=lw_roi)
                if filled:
                    _stairs(ax, spec, ys, es, fill=True, color=roi_color,
                            alpha=roi_alpha, linewidth=0)
            elif lo == hi:
                # one point draws no line: a 1-channel ROI is a vertical
                # line in the ROI colour, like gnuplot's impulses (A021 P. 7)
                ax.vlines(x[lo], 0, y[lo], colors=roi_color,
                          linestyles=s["linestyle"], linewidth=lw_roi)
            else:
                ax.plot(xs, ys, color=roi_color, linestyle=s["linestyle"],
                        linewidth=lw_roi)
                if filled:
                    ax.fill_between(xs, ys, color=roi_color, alpha=roi_alpha,
                                    linewidth=0)


def _stairs(ax, spec, values, edges, **kw):
    """``ax.stairs(values, edges, **kw)`` — the step curve or (``fill=True``)
    the filled steps down to 0. For the live preview (``spec["fast_steps"]``,
    A057) the same picture from a step line / a step fill instead: a
    ``stairs`` patch of 16k channels costs matplotlib about 0.4 s for its
    data limits alone (8 spectra, filled: ~6.5 s per picture). Files keep
    ``stairs``."""
    if not spec.get("fast_steps"):
        return ax.stairs(values, edges, **kw)
    if not len(values):
        return None
    y = list(values) + [values[-1]]
    if kw.get("fill"):
        return ax.fill_between(edges, y, 0, step="post", color=kw["color"],
                               alpha=kw.get("alpha"), linewidth=0)
    return ax.plot(edges, y, drawstyle="steps-post", color=kw["color"],
                   linestyle=kw.get("linestyle", "-"),
                   linewidth=kw.get("linewidth"), label=kw.get("label"))


def _roi_band(ax, spec, s, lo, hi, roi_color, alpha):
    """A ROI as a faint band over the whole height (modern style, A028):
    from the lower border of channel *lo* to the upper border of *hi*,
    behind grid and data. On a log x axis a band reaching E <= 0 is left
    out (the coloured curve still shows the ROI)."""
    edges = _edges_of(s)
    left, right = edges[lo], edges[min(hi + 1, len(edges) - 1)]
    if spec.get("logx") and left <= 0:
        return
    ax.axvspan(left, right, color=roi_color, alpha=alpha, linewidth=0,
               zorder=0.4)


def _finish_modern(ax, top, sec, sec_y=None):
    """The per-axes part of the modern look (A028), done explicitly so it
    also holds in the interactive window: ticks outside with minor ticks,
    grid below the data, open axes — the top spine only where the second
    x axis (*sec*) sits, the right one only on the twin y axis (*top*) or
    the second y axis as a conversion (*sec_y*, A059)."""
    axes = [ax] if top is ax else [ax, top]
    for a in axes:
        a.tick_params(which="both", direction="out")
        a.minorticks_on()
        a.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    if top is not ax:
        for side in ("top", "left", "bottom"):
            top.spines[side].set_visible(False)
        top.spines["right"].set_visible(True)
    if sec is not None:
        sec.spines["top"].set_visible(True)
    if sec_y is not None:
        sec_y.spines["right"].set_visible(True)
        sec_y.tick_params(which="both", direction="out")


#: the marking of an extrapolated efficiency (A062) — as in gnuplot
#: (``driver.EFF_MARK_COLOR``/``EFF_MARK_FILL``)
EFF_MARK_COLOR = "#808080"
EFF_MARK_ALPHA = 0.12


def _draw_eff_marks(ax, spans, label):
    """Shade the x ranges *spans* (an extrapolated efficiency, A062) behind
    the curves over the whole height, with *label* small and vertical at
    the top of each, just right of its left edge — the same marking as the
    gnuplot plot. Drawn after the ranges are set, so the shades do not
    change the x autoscale."""
    from matplotlib.transforms import blended_transform_factory
    trans = blended_transform_factory(ax.transData, ax.transAxes)
    lim = ax.get_xlim()
    for x1, x2 in spans:
        ax.axvspan(x1, x2, color=EFF_MARK_COLOR, alpha=EFF_MARK_ALPHA,
                   linewidth=0, zorder=0)
        ax.annotate(label, xy=(max(x1, min(lim)), 0.98), xycoords=trans,
                    xytext=(2, 0), textcoords="offset points", rotation=90,
                    ha="left", va="top", fontsize="x-small",
                    color=EFF_MARK_COLOR, annotation_clip=True, zorder=1)
    ax.set_xlim(lim)


def _one_axes_marks(marks):
    """The marking of an extrapolated efficiency (A062) for ONE axes: the
    union of the ranges of every subplot (the preview draws Multiple as a
    single plot, like the gnuplot preview)."""
    spans = sorted((min(s), max(s)) for m in (marks or []) for s in m)
    out = []
    for a, b in spans:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return [out] if out else []


def _draw(ax, spec, series_subset, x2scale=None, eff_marks=()):
    """Draw one subset of spectra onto an axes, honouring the plot style.
    *eff_marks*: the x ranges of an extrapolated efficiency (A062).

    Spectra with ``y_axis == 2`` go onto a twin axes (``ax.twinx()``, A005)
    with the y2 range/log/ticks/label; ONE legend lists both axes' spectra.
    With nothing on y1 its axis shows no ticks, as in gnuplot."""
    from plotspe.core import mpl_styles
    look = mpl_styles.look(spec.get("mpl_style"))
    primary = [s for s in series_subset if s.get("y_axis", 1) != 2]
    secondary = [s for s in series_subset if s.get("y_axis", 1) == 2]
    _draw_series(ax, spec, primary)
    ax.set_xlabel(spec["xlabel"])
    ax.set_ylabel(spec["ylabel"])
    if spec["logx"]:
        ax.set_xscale("log")
    if spec["logy"]:
        ax.set_yscale("log")
    if spec["grid"]:
        ax.grid(True, **look["grid"])
    top = ax
    if secondary:
        top = ax.twinx()
        _draw_series(top, spec, secondary)
    # the ranges only now: a one-sided x range (only min or only max) takes
    # the other bound from ALL data — the y2 spectra on the shared x axis
    # included; set before the twin existed, it froze on the y1 data (A005).
    # Without y2 the order is exactly as before.
    _apply_ranges(ax, spec, primary)
    if eff_marks:
        _draw_eff_marks(ax, eff_marks, spec.get("eff_mark_label") or "")
    _apply_mathdefault_workaround(ax)
    sec = None
    if x2scale is not None:
        sec = _apply_x2(ax, spec, x2scale)
    sec_y = None
    if spec.get("y2conv") is not None:
        sec_y = _apply_y2conv(ax, spec, spec["y2conv"])
    if secondary:
        _apply_y2(top, spec, secondary)
        if not primary:
            ax.tick_params(axis="y", which="both", left=False, labelleft=False)
            if spec["grid"]:
                # no y1 data, no y1 scale: the horizontal grid lines follow
                # the y2 ticks instead of the hidden 0..1 ticks
                ax.yaxis.grid(False)
                top.yaxis.grid(True, **look["grid"])
    if look["open_axes"]:
        _finish_modern(ax, top, sec, sec_y)
    if any(s["label"] for s in series_subset):
        handles, labels = ax.get_legend_handles_labels()
        if top is not ax:
            more = top.get_legend_handles_labels()
            handles, labels = handles + more[0], labels + more[1]
        # on the top-most axes, so the y2 curves never cover it; A027:
        # legend on/off, its box and font size (plot_style)
        style = spec.get("style") or {}
        if style.get("legend_show", True):
            # "Engine default" = the look's (gnuplot: matplotlib's box,
            # modern: none); an explicit box/no box wins (A028)
            frame = {"box": True, "nobox": False}.get(style.get("legend_box"),
                                                      look["legend_frame"])
            top.legend(handles, labels,
                       loc=_KEY_LOC.get(spec.get("key_placement"), "best"),
                       fontsize=style.get("legend_font_size") or "small",
                       frameon=frame)


def _figsize(spec):
    size = (spec.get("style") or {}).get("size_in")
    if size:                                   # A027: chosen plot size
        return tuple(size)
    series = spec["series"]
    if spec.get("multiple") and len(series) > 1:
        return (6.4, max(2.2 * len(series), 4.8))
    return (6.4, 4.8)


def _populate(fig, spec):
    """Add axes to ``fig`` and draw the spectra — a single axes, or one stacked
    subplot per spectrum in Multiple mode. A series without a colour gets
    one from the style's palette (modern, A028)."""
    from plotspe.core import mpl_styles
    name = spec.get("mpl_style")
    series = mpl_styles.fill_colors(spec["series"], name)
    if series is not spec["series"]:
        spec = dict(spec, series=series)
    scales = (spec.get("x2") or {}).get("scales") or []

    def scale(i):
        return scales[i] if i < len(scales) else None
    marks = spec.get("eff_marks") or []

    def marks_of(i):
        return marks[i] if i < len(marks) else ()
    if spec.get("multiple") and len(series) > 1:
        for i, s in enumerate(series):
            _draw(fig.add_subplot(len(series), 1, i + 1), spec, [s], scale(i),
                  marks_of(i))
    else:
        # Single (or one spectrum): the union of every spectrum's ranges
        # (driver.eff_mark_spans); a Multiple of one has it as its first
        _draw(fig.add_subplot(1, 1, 1), spec, series, scale(0), marks_of(0))
    if spec.get("title"):
        fig.suptitle(spec["title"])
    if mpl_styles.look(name)["layout"] == "tight":
        fig.tight_layout()      # modern: the figure's constrained layout


def _build_figure(spec):
    """Build a standalone (pyplot-free) matplotlib Figure for headless export."""
    from matplotlib.figure import Figure
    fig = Figure(figsize=_figsize(spec), **_layout_kwargs(spec))
    _populate(fig, spec)
    return fig


def _layout_kwargs(spec):
    """``layout=`` of a new figure: none for the gnuplot look (it calls
    ``tight_layout`` as before), ``"constrained"`` for modern (A028)."""
    from plotspe.core import mpl_styles
    layout = mpl_styles.look(spec.get("mpl_style"))["layout"]
    return {"layout": layout} if layout == "constrained" else {}


def _tex_hint(exc) -> str:
    return ("matplotlib could not run its LaTeX/TeX system: %s\n\n"
            "PGF export (and pdf/png with 'Use LaTeX') needs a TeX installation "
            "and the 'TeX system' in Plot settings must name an installed one "
            "(pdflatex/xelatex/lualatex). Untick 'Use LaTeX (usetex)' to render "
            "pdf/png without TeX." % exc)


def save(spec, settings, path):
    """Render ``spec`` to ``path`` (extension picks pgf/pdf/png) using the user's
    rcParams. Raises RuntimeError with a helpful message when the TeX system is
    missing/misconfigured."""
    import matplotlib
    rc = _rc_params(settings, spec.get("mpl_style"))
    with matplotlib.rc_context(rc):
        try:
            # with LaTeX text the layout already runs the TeX system
            # (a missing one fails here, not only in savefig)
            fig = _build_figure(spec)
        except (RuntimeError, FileNotFoundError) as exc:
            if not rc["text.usetex"]:
                raise
            raise RuntimeError(_tex_hint(exc)) from exc
        try:
            fig.savefig(path)
        except (RuntimeError, FileNotFoundError) as exc:
            raise RuntimeError(_tex_hint(exc)) from exc
        except OSError as exc:
            # e.g. a write-protected working directory: say where (A010)
            from plotspe.core.fsutil import output_error
            raise output_error(exc, path) from exc
    return path


def _preview_rc(colors):
    """rcParams recolouring the chrome (background, frame, text, ticks,
    grid, legend) for the dark preview canvas — the matplotlib counterpart of
    the gnuplot preview's colour overrides. Curves and ROI overlays keep
    their colours."""
    bg, fg, grid = colors["background"], colors["foreground"], colors["grid"]
    return {
        "figure.facecolor": bg, "savefig.facecolor": bg,
        "axes.facecolor": bg, "axes.edgecolor": fg, "axes.labelcolor": fg,
        "axes.titlecolor": fg, "text.color": fg,
        "xtick.color": fg, "ytick.color": fg,
        "xtick.labelcolor": fg, "ytick.labelcolor": fg,
        "grid.color": grid,
        "legend.facecolor": bg, "legend.edgecolor": fg, "legend.labelcolor": fg,
    }


#: the room right of the preview's plot area in pixels, where only half
#: of the last x tick label sits (no second y axis there)
_PREVIEW_RIGHT_PX = 50

#: the room the preview keeps for the tick labels of every axis: as wide
#: as this text in their font, whatever the labels of the picture are
_PREVIEW_TICK_ROOM = "000000"


def _tick_room_overflow(fig, axis, renderer):
    """How many pixels the widest shown tick label of *axis* in its view
    is wider than :data:`_PREVIEW_TICK_ROOM` (0 when they fit or the axis
    shows no labels)."""
    from matplotlib.text import Text
    ticks = axis.get_major_ticks()
    if not ticks:
        return 0.0
    shown = next((t for t in (ticks[0].label1, ticks[0].label2)
                  if t.get_visible()), None)
    if shown is None:
        return 0.0
    lo, hi = sorted(axis.get_view_interval())
    texts = []
    for locator, formatter in (
            (axis.get_major_locator(), axis.get_major_formatter()),
            (axis.get_minor_locator(), axis.get_minor_formatter())):
        locs = [v for v in locator() if lo <= v <= hi]
        texts += [s for s in formatter.format_ticks(locs) if s]

    def width(text):
        t = Text(0, 0, text, fontproperties=shown.get_fontproperties())
        t.set_figure(fig)
        return t.get_window_extent(renderer).width
    widest = max((width(s) for s in texts), default=0.0)
    return max(0.0, widest - width(_PREVIEW_TICK_ROOM))


def _steady_plot_area(fig, ax, width_px):
    """Keep the preview's plot area at the same pixels for every x window,
    so the wheel's anchor (the value under the pointer) stays put.

    The layout (tight or constrained) makes room for the tick labels,
    whose widths change with every zoom — the y labels too, since y
    follows the visible x window (A058): the plot area moved between two
    pictures. So the layout is done once with every tick label replaced by
    :data:`_PREVIEW_TICK_ROOM` (and one x label at each end of the axis)
    and frozen, then the real labels come back:
    the left edge (and with a second y axis the right one) depends on the
    fonts only. Without a second y axis the right edge is set to a fixed
    distance from the border. Tick labels wider than the kept room push
    the edge in by the difference (readable before steady)."""
    from matplotlib import ticker
    every = list(fig.axes)
    every += [child for a in fig.axes for child in a.child_axes]
    kept = [(axis, axis.get_major_formatter(), axis.get_minor_formatter(),
             axis.get_major_locator())
            for a in every for axis in (a.xaxis, a.yaxis)]
    room = ticker.FuncFormatter(lambda x, pos=None: _PREVIEW_TICK_ROOM)
    for axis, _, _, _ in kept:
        axis.set_major_formatter(room)
        axis.set_minor_formatter(ticker.NullFormatter())
    for a in every:
        # an x label at both ends, whether the picture has one there or not
        a.xaxis.set_major_locator(
            ticker.FixedLocator(sorted(a.xaxis.get_view_interval())))
    from matplotlib.layout_engine import ConstrainedLayoutEngine
    if isinstance(fig.get_layout_engine(), ConstrainedLayoutEngine):
        fig.canvas.draw()                  # runs the layout engine once
    else:
        fig.tight_layout()                 # the gnuplot look's layout
    fig.set_layout_engine("none")          # ... and freezes it
    # back to the real labels (in reverse: a shared x axis's formatter
    # ends up with the axes it was made for)
    for axis, major, minor, locator in reversed(kept):
        axis.set_major_formatter(major)
        axis.set_minor_formatter(minor)
        axis.set_major_locator(locator)
    renderer = fig.canvas.get_renderer()
    box = ax.get_position()
    left = box.x0 + _tick_room_overflow(fig, ax.yaxis, renderer) / width_px
    twins = [a for a in fig.axes if a is not ax]
    # the second y axis as a conversion (A059) is a child of the axes
    twins += [c for c in ax.child_axes if getattr(c, "_plotspe_y2", False)]
    if twins:                              # a twin y axis on the right
        right = box.x1 - max(_tick_room_overflow(fig, a.yaxis, renderer)
                             for a in twins) / width_px
    else:
        right = 1.0 - _PREVIEW_RIGHT_PX / float(width_px)
    if right > left:
        # a twin axes follows the position of the axes it was made from
        ax.set_position([left, box.y0, right - left, box.height])


def render_preview(spec, settings, path, size_px=(1800, 1300), dpi=200,
                   colors=None, spans=()):
    """Draw *spec* as ONE plot into the PNG *path* for the live preview
    (A057: when gnuplot is not there) and return the geometry of its plot
    area — the data behind the preview's pixel<->data mapping.

    - one axes (Multiple plots are previewed as a single plot, like the
      gnuplot preview), the size *size_px* at *dpi* (the plot size setting
      does not apply to the preview);
    - LaTeX is never used (fast, and no TeX needed for the preview);
    - the legend lists a spectrum only by its own ``title`` (where the
      series has one), like the gnuplot preview — not by its file name;
    - *colors* (``background``, ``foreground``, ``grid``): the chrome of
      the dark preview canvas; the y2/x2 labels take the foreground colour;
    - *spans*: ``(x1, x2, colour, alpha, edge_colour_or_None)`` — vertical
      bands over the whole plot height behind the data (user ROIs, the
      highlighted ROI); one reaching x <= 0 on a log x axis is left out.

    Returns a dict: ``png_w``, ``png_h`` (pixels), ``left``, ``right``,
    ``top``, ``bottom`` (the plot area of the main axes in PNG pixels,
    origin top-left), ``x_min``/``x_max`` (the x values at its left and
    right edge — x_min > x_max on a mirrored axis) and ``logx``."""
    import matplotlib
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    # the legend as in the gnuplot preview: only the spectra's own titles
    # (a spectrum without one has no entry, not its file name; A058)
    series = [dict(s, label=s["title"]) if "title" in s else s
              for s in spec["series"]]
    spec = dict(spec, series=series, multiple=False, fast_steps=True,
                eff_marks=_one_axes_marks(spec.get("eff_marks")))
    rc = _rc_params(settings, spec.get("mpl_style"))
    rc["text.usetex"] = False
    if colors:
        rc.update(_preview_rc(colors))
        spec["y2color"] = colors["foreground"]
        if spec.get("x2"):
            spec["x2"] = dict(spec["x2"], color=colors["foreground"])
    w, h = size_px
    with matplotlib.rc_context(rc):
        fig = Figure(figsize=(w / float(dpi), h / float(dpi)), dpi=dpi,
                     **_layout_kwargs(spec))
        FigureCanvasAgg(fig)
        _populate(fig, spec)
        ax = fig.axes[0]
        _steady_plot_area(fig, ax, w)
        logx = ax.get_xscale() == "log"
        for x1, x2, color, alpha, edge in spans:
            if logx and min(x1, x2) <= 0:
                continue
            ax.axvspan(x1, x2, facecolor=color, alpha=alpha, zorder=0.5,
                       edgecolor=edge or "none", linewidth=1.5 if edge else 0)
        try:
            fig.savefig(path, dpi=dpi)
        except OSError as exc:
            from plotspe.core.fsutil import output_error
            raise output_error(exc, path) from exc
        box = ax.get_window_extent()
        x_min, x_max = ax.get_xlim()
    png_w, png_h = (int(round(v)) for v in fig.canvas.get_width_height())
    return {"png_w": png_w, "png_h": png_h,
            "left": box.x0, "right": box.x1,
            "top": png_h - box.y1, "bottom": png_h - box.y0,
            "x_min": float(x_min), "x_max": float(x_max), "logx": logx}


def show_interactive(spec, settings):
    """Open an interactive matplotlib window. Applies the user's rcParams for the
    session (pdf/png-style, no pgf) and shows non-blocking so the Qt app keeps
    running."""
    import contextlib
    import matplotlib
    import matplotlib.pyplot as plt
    from plotspe.core import mpl_styles
    # apply for the session so text renders with the chosen rcParams on redraw
    rc = _rc_params(settings, spec.get("mpl_style"))
    matplotlib.rcParams["text.usetex"] = rc["text.usetex"]
    matplotlib.rcParams["font.family"] = rc["font.family"]
    matplotlib.rcParams["text.latex.preamble"] = rc["text.latex.preamble"]
    # matplotlib picks the typeface when it draws, after the build context
    # has ended: the sans-serif list must stay in the session (A052), and
    # a style without one (gnuplot) puts matplotlib's own list back
    matplotlib.rcParams["font.sans-serif"] = rc.get(
        "font.sans-serif", matplotlib.rcParamsDefault["font.sans-serif"])
    if "font.size" in rc:
        matplotlib.rcParams["font.size"] = rc["font.size"]
    # the style's rcParams only while the figure is built (A028): the
    # per-axes finish keeps the look on redraw, the session's rc stays as is
    style_rc = mpl_styles.rc_params(spec.get("mpl_style"))
    context = (matplotlib.rc_context(style_rc) if style_rc
               else contextlib.nullcontext())
    with context:
        fig = plt.figure(figsize=_figsize(spec), **_layout_kwargs(spec))
        try:
            _populate(fig, spec)
            fig.show()
        except (RuntimeError, FileNotFoundError) as exc:
            plt.close(fig)
            raise RuntimeError(_tex_hint(exc)) from exc
    return fig
