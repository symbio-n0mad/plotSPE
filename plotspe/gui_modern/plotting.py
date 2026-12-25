"""Plot rendering for the modern GUI: an inline PNG preview and a live
interactive gnuplot window — both built from the SAME core script generation as
the tkinter path, so the plot you preview is the plot you get.

Inline preview
    We ask the driver for the exact gnuplot command list (``build_gp_commands``)
    against a temp data file, but force a ``pngcairo`` terminal writing to a temp
    PNG, then run gnuplot once over the whole script (a script file, see
    :func:`plotspe.core.gnuplot_backend.run_script`) and hand back the PNG path.
    This reuses the core ``build_setup_commands`` / ``build_plotlines`` output
    verbatim — only the terminal/output lines are swapped and the chrome is
    recoloured for the dark retina canvas; data and plot lines are untouched.

Without gnuplot (A057)
    When gnuplot cannot be started, matplotlib draws the inline preview
    (:func:`_render_mpl_preview`) and its :class:`PreviewMap` comes from
    the axes; "Show plot"/"Save plot…" follow the effective engine
    (:mod:`plotspe.core.plot_engine`). With gnuplot nothing changes.

Interactive window
    We send the driver's command list (with the state's own terminal, e.g. wxt)
    straight to a persistent :class:`plotspe.core.gnuplot_backend.gp` process via
    ``c()``, after writing the data file with ``save()`` — exactly the "send"
    path the tkinter GUI uses.

File output (Auto plot; "Save plot…" through :func:`save_plot`)
    :func:`plot_to_file` runs the driver's command list once over a script file
    in the current directory. File terminals never go through the persistent
    pipe: on Windows gnuplot loses characters from it after switching to one.
"""

from __future__ import annotations

import math
import os
import shutil
import struct
import tempfile

from plotspe.core.gnuplot_backend import (
    GnuplotDied, GnuplotTimeout, gp, gnuplot_executable, gp_path, output_names,
    remove_quietly, run_script, run_script_writing, write_temp_data)
from plotspe.core.gnuplot_script import (
    RANGE_RESET_COMMANDS, X2_RESET_COMMANDS, Y2_CONVERSION_RESET_COMMANDS,
    Y2_GRID_RESET, Y2_RESET_COMMANDS, range_reset_commands, timeout_message)
from plotspe.core import plot_engine, plot_style
from plotspe.core.roi_stats import roi_span_x
from . import driver


def _find_gnuplot() -> str:
    # The preview (via run_script) uses the SAME gnuplot the interactive/backend
    # path uses — on Windows the bundled gnuplot (sys._MEIPASS), otherwise
    # gnuplot on PATH. Previously the preview hard-coded "gnuplot" (PATH only),
    # so a frozen Windows build with a bundled-but-not-on-PATH gnuplot produced
    # no preview image.
    return gnuplot_executable()


_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _valid_png(path) -> bool:
    """True when *path* is a non-empty file that starts with the PNG signature.

    gnuplot's ``set output`` creates the file before the terminal renders, so a
    terminal that fails (e.g. pngcairo when the cairo/pango DLLs are missing from
    a portable Windows gnuplot) can leave a 0-byte or non-PNG file behind, which
    QPixmap then refuses to load ("Could not load preview image")."""
    try:
        with open(path, "rb") as f:
            return f.read(8) == _PNG_MAGIC
    except OSError:
        return False


# Inline-preview canvas: rendered at 2x size (retina displays) and styled to
# sit on the dark UI. Colours follow the ``_DARK`` palette in
# ``plotspe/gui_modern/theme.py``: the background matches ``_DARK["field"]``
# (the content-well tone the preview area uses), the chrome text is a light
# grey between ``_DARK["text"]`` and ``_DARK["subtext"]``, and the grid uses
# ``_DARK["border"]``.
_PREVIEW_SIZE = "1800,1300"
_PREVIEW_FONT = "sans,20"
# Upper bound for one gnuplot run of "Plot!" to a pdf/png file.
_GNUPLOT_TIMEOUT_S = 60
# ... and for the inline preview (A015): it runs in the GUI thread on every
# change, so a gnuplot that does not finish freezes the window that long.
# gnuplot needs about 0.5 s per spectrum of 16k channels for it (Linux,
# gnuplot 6.0.2: 8 such spectra 3.8 s) — 20 s leave room for many spectra
# on a slower machine and give the window back three times sooner.
_PREVIEW_TIMEOUT_S = 20
_PREVIEW_BG = "#22262e"
_PREVIEW_FG = "#d6dbe3"
_PREVIEW_GRID = "#3a3f4b"

# ROI highlight (row click in the ROI-analysis panel): accent colour of the
# dark UI palette (``_DARK["accent"]`` in ``theme.py``) and an object id far
# above anything the body or custom commands are likely to use — and above
# the driver's user-ROI rectangles (901..), so the highlight draws on top.
_HIGHLIGHT_COLOR = "#4f9cf0"
_HIGHLIGHT_ALPHA = 0.22
_HIGHLIGHT_OBJECT_ID = 999

# User-ROI rectangles on the dark preview canvas: the dark UI palette's
# "user_roi" violet (``_DARK["user_roi"]`` in ``theme.py``); exports keep the
# driver's light-theme default.
_USER_ROI_PREVIEW_COLOR = "#b07cff"

# Sentinel prefix of the one stdout line the preview script prints after its
# plot command: the GPVAL terminal/axis metrics the click-to-ROI mapping is
# built from. ``print`` goes to stdout (``set print "-"``), never into the
# PNG, so the image stays byte-identical with or without these two commands.
_MAP_TAG = "PLOTSPE_PREVIEW_MAP:"
_MAP_PRINT = ('print "' + _MAP_TAG + '", '
              'GPVAL_TERM_XMIN, " ", GPVAL_TERM_XMAX, " ", '
              'GPVAL_TERM_YMIN, " ", GPVAL_TERM_YMAX, " ", '
              'GPVAL_TERM_XSIZE, " ", GPVAL_TERM_YSIZE, " ", '
              'GPVAL_TERM_SCALE, " ", GPVAL_X_MIN, " ", GPVAL_X_MAX, " ", '
              'GPVAL_X_LOG')

# One preview working directory per session, reused across refreshes. Each
# render gets a fresh PNG name (Qt's pixmap cache keys on path+mtime+size, and
# mtime only has second granularity) and removes the previous image, so at most
# one stale file lingers instead of one temp directory per refresh.
_preview_dir = None
_preview_serial = 0
_last_preview_png = None
_last_preview_map = None


class PreviewMap:
    """Pixel<->data geometry of one rendered preview PNG.

    Built from the GPVAL values the preview script prints after plotting.
    gnuplot reports ``GPVAL_TERM_XMIN/XMAX/YMIN/YMAX`` already divided by
    ``GPVAL_TERM_SCALE`` — i.e. in image pixels with the origin at the
    BOTTOM-left corner — while ``GPVAL_TERM_XSIZE/GPVAL_TERM_SCALE`` spans the
    canvas as ``0 .. width-1`` (verified against pngcairo in gnuplot 6.0: a
    1800x1300 canvas reports XSIZE/SCALE = 1799, YSIZE/SCALE = 1299). The
    constructor converts everything to top-left-origin PNG pixel coordinates.

    ``GPVAL_X_MIN``/``GPVAL_X_MAX`` are in data units for linear AND log axes;
    with ``logx`` the pixel position varies with the log of the data value, so
    :meth:`x_at`/:meth:`px_of` interpolate in log space then.
    """

    def __init__(self, png_w, png_h, term_xmin, term_xmax, term_ymin,
                 term_ymax, term_xsize, term_ysize, term_scale,
                 x_min, x_max, x_log_base, logx):
        sx = (png_w - 1) / (term_xsize / term_scale)
        sy = (png_h - 1) / (term_ysize / term_scale)
        self.png_w = png_w
        self.png_h = png_h
        self.left = term_xmin * sx
        self.right = term_xmax * sx
        self.top = (png_h - 1) - term_ymax * sy
        self.bottom = (png_h - 1) - term_ymin * sy
        self.x_min = x_min
        self.x_max = x_max
        self.base = x_log_base if x_log_base and x_log_base > 0 else 10.0
        self.logx = bool(logx) and x_min > 0 and x_max > 0

    @classmethod
    def from_box(cls, png_w, png_h, left, right, top, bottom, x_min, x_max,
                 logx, base=10.0):
        """A map from a plot area given directly in PNG pixels (top-left
        origin) and the x values at its left/right edge — the matplotlib
        preview (A057) reads them from its axes. Same interface and the same
        lin/log interpolation as the gnuplot map."""
        m = cls.__new__(cls)
        m.png_w = png_w
        m.png_h = png_h
        m.left = float(left)
        m.right = float(right)
        m.top = float(top)
        m.bottom = float(bottom)
        m.x_min = x_min
        m.x_max = x_max
        m.base = base if base and base > 0 else 10.0
        m.logx = bool(logx) and x_min > 0 and x_max > 0
        return m

    def contains(self, px, py):
        """Whether a PNG pixel (top-left origin) lies inside the plot area."""
        return (self.left <= px <= self.right
                and self.top <= py <= self.bottom)

    def x_at(self, px):
        """Data x value at a PNG pixel column."""
        frac = (px - self.left) / (self.right - self.left)
        if self.logx:
            lo = math.log(self.x_min, self.base)
            hi = math.log(self.x_max, self.base)
            return self.base ** (lo + frac * (hi - lo))
        return self.x_min + frac * (self.x_max - self.x_min)

    def px_of(self, x):
        """PNG pixel column of a data x value (inverse of :meth:`x_at`)."""
        if self.logx:
            lo = math.log(self.x_min, self.base)
            hi = math.log(self.x_max, self.base)
            frac = (math.log(x, self.base) - lo) / (hi - lo)
        else:
            frac = (x - self.x_min) / (self.x_max - self.x_min)
        return self.left + frac * (self.right - self.left)


def last_preview_map():
    """The :class:`PreviewMap` of the most recent successful
    :func:`render_preview_png`, or None when it could not be determined."""
    return _last_preview_map


def _axes_spec_has_x(spec):
    """True when a ``set/unset logscale`` axes spec such as ``x``, ``xy2`` or
    ``zx`` names the primary x axis (an ``x`` not immediately followed by 2)."""
    for i, ch in enumerate(spec):
        if ch == "x" and spec[i + 1:i + 2] != "2":
            return True
    return False


def _x_log_active(cmds):
    """Final on/off state of ``set logscale`` for the x axis after the given
    commands ran. No GPVAL exposes this flag (``GPVAL_X_LOG`` is only the
    base, printed even for linear axes), so it is taken from the script."""
    on = False
    for cmd in cmds:
        for raw in cmd.splitlines():
            line = raw.strip()
            if line.startswith("set logscale"):
                parts = line.split()
                if len(parts) < 3 or _axes_spec_has_x(parts[2]):
                    on = True
            elif line.startswith("unset logscale"):
                parts = line.split()
                if len(parts) < 3 or _axes_spec_has_x(parts[2]):
                    on = False
    return on


def _png_size(path):
    """(width, height) of a PNG file (IHDR is always the first chunk)."""
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


def _parse_preview_map(stdout, png_path, logx):
    """Build the :class:`PreviewMap` from the script's tagged stdout line, or
    None when the line is missing/garbled or describes a degenerate plot."""
    for line in (stdout or "").splitlines():
        if not line.startswith(_MAP_TAG):
            continue
        try:
            (term_xmin, term_xmax, term_ymin, term_ymax, term_xsize,
             term_ysize, term_scale, x_min, x_max, x_log_base) = (
                float(v) for v in line[len(_MAP_TAG):].split())
            png_w, png_h = _png_size(png_path)
        except Exception:
            return None
        if (term_xmax <= term_xmin or term_ymax <= term_ymin
                or term_scale <= 0 or x_max == x_min):
            return None
        return PreviewMap(png_w, png_h, term_xmin, term_xmax, term_ymin,
                          term_ymax, term_xsize, term_ysize, term_scale,
                          x_min, x_max, x_log_base, logx)
    return None


def _preview_workdir() -> str:
    global _preview_dir
    if _preview_dir is None or not os.path.isdir(_preview_dir):
        _preview_dir = tempfile.mkdtemp(prefix="plotspe_prev_")
    return _preview_dir


def _body_toggle(lines, name, default):
    """Final on/off state of a ``set <name>`` / ``unset <name>`` toggle after
    the given setup lines ran (gnuplot applies them in order)."""
    on = default
    for line in lines:
        if line.startswith("unset " + name):
            on = False
        elif line.startswith("set " + name):
            on = True
    return on


def _dark_overrides(setup):
    """Colour overrides restyling the plot chrome (title, key, border, tics,
    axis labels, grid) for the dark preview canvas.

    Option-only ``set`` commands merge with the current settings in gnuplot, so
    text, key placement and border linewidth stay exactly as the body
    configured them. Toggles the body left off are not switched back on (a
    ``set xtics textcolor ...`` would re-enable unset tics), and the grid is
    only restyled when the body enables one. The grid restyle forces a solid
    linetype and a 2px width: gnuplot's default grid linetype 0 is a fine
    dotted line whose antialiased dots blend into the dark canvas once the
    2x-rendered PNG is scaled down to the preview label (~2 % contrast —
    invisible). Plot lines themselves — the per-spectrum line colours and
    the ROI overlays — are untouched. The y2 tics (A005) and the x2 tics
    (A006) are restyled only when the body switched them on.
    """
    lines = [ln.strip() for cmd in setup for ln in cmd.splitlines()]
    fg = ' textcolor rgb "' + _PREVIEW_FG + '"'
    overrides = ["set title" + fg, "set key" + fg]
    if _body_toggle(lines, "border", True):
        overrides.append('set border linecolor rgb "' + _PREVIEW_FG + '"')
    for tics in ("xtics", "ytics"):
        if _body_toggle(lines, tics, True):
            overrides.append("set " + tics + fg)
    # y2 tics are off in gnuplot unless the body switched them on (A005:
    # only while a spectrum is on y2) — restyled only then
    if _body_toggle(lines, "y2tics", False):
        overrides.append("set y2tics" + fg)
    # likewise the x2 tics of a second x axis in another unit (A006)
    if _body_toggle(lines, "x2tics", False):
        overrides.append("set x2tics" + fg)
    for label in ("xlabel", "ylabel", "x2label", "y2label"):
        if _body_toggle(lines, label, False):
            overrides.append("set " + label + fg)
    if _body_toggle(lines, "grid", False):
        overrides.append('set grid linetype 1 linewidth 2 linecolor rgb "'
                         + _PREVIEW_GRID + '"')
    return overrides


def _highlight_object(state, highlight, channelja):
    """``set object`` command shading one ROI on the preview canvas, or None.

    ``highlight`` is ``(file_path, roi_index)`` — or, since user ROIs share
    the per-kind 0-based index with file ROIs, ``(file_path, roi_index,
    is_user)`` — addressing a row of the driver's ``roi_analysis`` (the
    merged, plot-ordered ROI list; a 2-tuple means a file ROI). The x
    positions are expressed in the axis unit the body plots: channels, or
    keV via the row's carry-over calibration — the same coefficients the
    energy plotlines use, from E(lo-1/2) to E(hi+1/2), so the shading
    matches the drawn ROI overlay (A019).
    The object exists ONLY in the preview script; exports and the
    interactive window never see it.
    """
    span = _highlight_span(state, highlight, channelja)
    if span is None:
        return None
    x1, x2 = span
    return ("set object %d rectangle from first %g, graph 0 "
            'to first %g, graph 1 fc rgb "%s" '
            'fs transparent solid %g border rgb "%s" behind'
            % (_HIGHLIGHT_OBJECT_ID, x1, x2,
               _HIGHLIGHT_COLOR, _HIGHLIGHT_ALPHA, _HIGHLIGHT_COLOR))


def _highlight_span(state, highlight, channelja):
    """``(x1, x2)`` in axis units of the ROI *highlight* addresses (see
    :func:`_highlight_object`), or None when no such ROI row exists — the
    one place both preview engines take the shaded span from."""
    path, roi_index, *rest = highlight
    is_user = bool(rest[0]) if rest else False
    for row in driver.roi_analysis(state):
        if (row["path"] == path and row["roi_index"] == roi_index
                and bool(row.get("user")) == is_user):
            # the drawn ROI: channel k covers [E(k-1/2), E(k+1/2)] (A019)
            return roi_span_x(row["lo"], row["hi"], row["koeff"], channelja)
    return None


def _preview_commands(state, data_file, png_path, highlight=None,
                      color_override=None, terminal="pngcairo"):
    """Command list for the inline preview: same body as the driver's, but with
    the terminal forced to *terminal* -> png_path and the canvas styled dark.

    *terminal* is ``pngcairo`` (preferred, antialiased) or the plain ``png``
    (libgd) fallback used when pngcairo is unavailable — both take the same
    ``size``/``enhanced``/``font``/``background`` options.

    The driver's command list already contains the state's own terminal/output
    lines (wxt/pdf/png). For a clean single-image preview we override the plotway
    to a single plot and the output target to png, generate the commands, then
    replace the terminal/output header with a pngcairo terminal writing to our
    temp file. Multiple-plot modes are previewed as their first plot.

    The body's own setup commands (title, border, labels, grid, ...) would win
    over any styling placed in the header, so the dark-theme colour overrides
    are inserted after them, directly before the first ``plot`` command — the
    optional ROI-highlight object right after those overrides.
    """
    prev = state.copy()
    # Preview always renders one image inline; keep the energy/channels axis
    # choice but collapse Multiple -> Single so we get a single `plot` line.
    way = prev.get("plotway", "Single plot energy")
    axis = "channels" if "channels" in way else "energy"
    prev.set("plotway", f"Single plot {axis}")
    prev.set("outputradio", "interactive window")  # avoids set output in body

    cmds = driver.build_gp_commands(prev, data_file,
                                    user_roi_color=_USER_ROI_PREVIEW_COLOR,
                                    color_override=color_override,
                                    eff_mark_font=driver.EFF_MARK_PREVIEW_FONT)
    header = [
        # the preview script is UTF-8 on every platform; without this
        # Windows gnuplot decodes umlaut paths/titles as ANSI
        "set encoding utf8",
        "set terminal " + terminal + " size " + _PREVIEW_SIZE + " enhanced font '"
        + _PREVIEW_FONT + "' background '" + _PREVIEW_BG + "'",
        'set output "' + gp_path(png_path) + '"',
    ]
    # Drop the leading `set terminal wxt` the body emitted for Single/interactive.
    body = [c for c in cmds if c != "set terminal wxt"]
    plot_at = next((i for i, c in enumerate(body)
                    if c.lstrip().startswith("plot")), len(body))
    inject = _dark_overrides(body[:plot_at])
    if highlight is not None:
        rect = _highlight_object(prev, highlight, axis == "channels")
        if rect is not None:
            inject.append(rect)
    body[plot_at:plot_at] = inject
    return header + body + ["unset output", 'set print "-"', _MAP_PRINT]


# The preview's data file as last written: (path, its columns, its size).
_last_data = None


def _same_columns(cols, old_cols):
    """``cols == old_cols``, with a NaN equal to a NaN (``nan != nan``
    would make a column with an empty channel differ from itself, and every
    refresh write the file anew)."""
    if len(cols) != len(old_cols):
        return False
    for new, old in zip(cols, old_cols):
        if new == old:
            continue
        if len(new) != len(old):
            return False
        for u, v in zip(new, old):
            if not (u == v or (u != u and v != v)):
                return False
    return True


def _write_preview_data(data_file, cols):
    """Write the preview's data file (``gp.m_str`` of *cols*) — unless it
    already holds these very columns (A011 punkt 10). A refresh after a
    title, label, range, colour or style change — anything that is not in
    the columns — leaves the file alone; before, every refresh wrote it anew
    (with 8 spectra of 16k channels about 1 MB).

    The comparison is made on the columns themselves, so whatever decides
    them (spectra and their order, efficiency per spectrum, the calibration
    a curve is evaluated with, livetime division, y offset, a changed file)
    is covered by construction. "Equal" is ``==``: gnuplot reads the same
    numbers — a NaN (a channel without a usable efficiency, A062) equals a
    NaN (:func:`_same_columns`). A file that is gone or has another size than the one written
    (someone else touched it) is written again."""
    global _last_data
    if _last_data is not None:
        path, old_cols, size = _last_data
        try:
            same = (path == data_file and os.path.getsize(data_file) == size
                    and _same_columns(cols, old_cols))
        except OSError:
            same = False
        if same:
            return
    _last_data = None  # a write that fails half-way is never trusted
    g = gp.__new__(gp)  # instance without launching a subprocess (m_str only)
    with open(data_file, "w", encoding="utf-8") as f:
        f.write(g.m_str(cols))
    _last_data = (data_file, [list(c) for c in cols],
                  os.path.getsize(data_file))


def render_preview_png(state, highlight=None, color_override=None):
    """Render the current state to a temporary PNG and return its path, or raise.

    Returns ``None`` (no error) when there is nothing to plot (no enabled files).
    ``highlight`` optionally shades one ROI — ``(file_path, roi_index)``, see
    :func:`_highlight_object`; it affects the preview image only. On success
    the pixel<->data mapping printed by the script is parsed into the module's
    :func:`last_preview_map` (None when unavailable).

    ``color_override`` (path -> colour) recolours specific spectra in the
    preview only (used to dim non-emphasised spectra); None leaves colours
    untouched.
    """
    global _preview_serial, _last_preview_map
    files = state.enabled_filenames()
    if not files:
        _last_preview_map = None
        return None

    tmpdir = _preview_workdir()
    data_file = os.path.join(tmpdir, "data.csv")
    _preview_serial += 1
    png_path = os.path.join(tmpdir, "preview_%d.png" % _preview_serial)

    if plot_engine.preview_engine() == plot_engine.MATPLOTLIB:
        # no gnuplot here (A057): matplotlib draws the preview — with
        # gnuplot the preview below stays exactly as it was
        _last_preview_map = None
        _last_preview_map = _render_mpl_preview(
            state, png_path, highlight, color_override)
        _forget_previous_png(png_path)
        return png_path

    # Write the data file via the same m_str transpose the tkinter save() uses
    # — only when its columns changed (A011 punkt 10).
    _write_preview_data(data_file, driver.build_data_columns(state, files))

    # Try pngcairo first; if it leaves no valid PNG (e.g. a portable Windows
    # gnuplot without the cairo/pango DLLs), fall back to the plain png terminal.
    # gnuplot runs once over a script file (run_script), never over a stdin
    # pipe, and every path in the script is spelled with gp_path — both broke
    # the preview on Windows (backslash escapes; characters lost from the pipe
    # after the switch to the png terminal).
    proc = None
    cmds = None
    for terminal in ("pngcairo", "png"):
        cmds = _preview_commands(state, gp_path(data_file), png_path,
                                 highlight=highlight,
                                 color_override=color_override, terminal=terminal)
        try:
            proc = run_script(cmds, cwd=tmpdir, timeout=_PREVIEW_TIMEOUT_S)
        except GnuplotTimeout:
            # a long `pause` in the custom commands (or a gnuplot that
            # loops) must not freeze the GUI forever; the message names
            # the custom commands only when there are some (A015)
            raise RuntimeError(timeout_message(
                _PREVIEW_TIMEOUT_S, state.get("customcommands")))
        if _valid_png(png_path):
            break

    _last_preview_map = None
    if not _valid_png(png_path):
        detail = (proc.stderr or proc.stdout or "") if proc else ""
        raise RuntimeError(
            "gnuplot produced no valid image (tried the pngcairo and png "
            "terminals).\n" + detail)
    _last_preview_map = _parse_preview_map(proc.stdout, png_path,
                                           _x_log_active(cmds))
    _forget_previous_png(png_path)
    return png_path


def _forget_previous_png(png_path):
    """Remove the previous preview image; *png_path* is the current one."""
    global _last_preview_png
    if _last_preview_png and _last_preview_png != png_path:
        try:
            os.remove(_last_preview_png)
        except OSError:
            pass
    _last_preview_png = png_path


#: the matplotlib preview (A057): 1800 x 1300 pixels like the gnuplot
#: preview (_PREVIEW_SIZE), at 200 dpi (a 9 x 6.5 inch figure)
_MPL_PREVIEW_PX = (1800, 1300)
_MPL_PREVIEW_DPI = 200


def _mpl_preview_spans(state, highlight, channelja):
    """The bands of the matplotlib preview: every user ROI (violet, as the
    gnuplot preview's rectangles — on the curve shifted by its x-offset)
    and the highlighted ROI on top."""
    spans = []
    for span in driver.user_roi_spans(state):
        x1, x2 = roi_span_x(span["lo"], span["hi"], span["koeff"], channelja)
        spans.append((x1 + span["x_offset"], x2 + span["x_offset"],
                      _USER_ROI_PREVIEW_COLOR, driver._USER_ROI_FILL, None))
    if highlight is not None:
        hit = _highlight_span(state, highlight, channelja)
        if hit is not None:
            spans.append((hit[0], hit[1], _HIGHLIGHT_COLOR,
                          _HIGHLIGHT_ALPHA, _HIGHLIGHT_COLOR))
    return spans


def _render_mpl_preview(state, png_path, highlight=None, color_override=None):
    """The live preview drawn by matplotlib (A057: gnuplot is not there):
    the plot of :func:`driver.build_plot_series` in the chosen matplotlib
    style on the dark preview canvas, Multiple plots as one plot (like the
    gnuplot preview), the user ROIs and the highlighted ROI as bands, the
    emphasis colours of *color_override*. Returns its :class:`PreviewMap`
    (taken from the axes, so marker, wheel zoom and ROI clicks work as on
    the gnuplot preview). Raises RuntimeError when matplotlib fails."""
    from plotspe.core import mpl_backend
    spec = driver.build_plot_series(state)
    if color_override:
        files = state.enabled_filenames()
        spec["series"] = [
            dict(s, color=color_override.get(files[i], s["color"]))
            if i < len(files) else s
            for i, s in enumerate(spec["series"])]
    colors = {"background": _PREVIEW_BG, "foreground": _PREVIEW_FG,
              "grid": _PREVIEW_GRID}
    try:
        geo = mpl_backend.render_preview(
            spec, state.settings, png_path, size_px=_MPL_PREVIEW_PX,
            dpi=_MPL_PREVIEW_DPI, colors=colors,
            spans=_mpl_preview_spans(state, highlight, spec["channelja"]))
    except Exception as exc:  # noqa: BLE001 — shown in the preview area
        raise RuntimeError("matplotlib could not draw the preview: %s"
                           % exc) from exc
    if not _valid_png(png_path):
        raise RuntimeError("matplotlib produced no valid image.")
    if geo["right"] <= geo["left"] or geo["bottom"] <= geo["top"] \
            or geo["x_max"] == geo["x_min"]:
        return None
    return PreviewMap.from_box(geo["png_w"], geo["png_h"], geo["left"],
                               geo["right"], geo["top"], geo["bottom"],
                               geo["x_min"], geo["x_max"], geo["logx"])


_FILE_TARGETS = ("pdf", "png")
# kept under its old name (now in the backend, shared with the automation)
_output_names = output_names


def plot_to_file(state, cwd=None):
    """gnuplot to the state's pdf/png target (Single or Multiple):
    write the data file, run the driver's command list once over a script file
    in *cwd* (default: the current directory — relative output names land
    there, as before) and return the paths of the written files.

    Raises :class:`RuntimeError` — with gnuplot's own error output — when
    gnuplot fails or an announced output file is missing or empty."""
    files = state.enabled_filenames()
    if not files:
        raise RuntimeError("No spectrum files to plot.")
    cwd = cwd or os.getcwd()
    cols = driver.build_data_columns(state, files)
    g = gp.__new__(gp)  # instance without launching a subprocess (m_str only)
    # a data file of its own per run (removed afterwards): two instances
    # plotting at once must not plot each other's spectra
    data_file = write_temp_data(g.m_str(cols), prefix="plotspe_plot_")
    try:
        cmds = driver.build_gp_commands(state, gp_path(data_file))
        try:
            # a failed run removes the output files it started (A010)
            proc, outputs, missing = run_script_writing(
                cmds, cwd, timeout=_GNUPLOT_TIMEOUT_S, runner=run_script)
        except GnuplotTimeout:
            raise RuntimeError(timeout_message(
                _GNUPLOT_TIMEOUT_S, state.get("customcommands")))
    finally:
        remove_quietly(data_file)
    if proc.returncode != 0 or missing or not outputs:
        msg = "gnuplot could not write the plot"
        if missing:
            # the full path: says where the output should have gone (A010)
            msg += " (" + ", ".join(os.path.abspath(p) for p in missing) + ")"
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(msg + (":\n" + detail if detail else "."))
    return outputs


#: what "Save plot…" writes (A027): extension -> file-dialog filter (its
#: catalogue key, A040: "PDF (*.pdf)" …). The format is picked by the
#: extension of the chosen name.
PLOT_FILE_FORMATS = (
    (".pdf", "dialog.files.plot_pdf"),
    (".png", "dialog.files.plot_png"),
    (".pgf", "dialog.files.plot_pgf"),
    (".gp", "dialog.files.plot_gp"),
)


def multiple_files(state, ext):
    """True when gnuplot writes one file per spectrum for *ext* (Multiple
    plots to pdf/png — the files are named after the spectra, as ever)."""
    return (ext in (".pdf", ".png")
            and "Multiple" in (state.get("plotway") or "")
            and plot_engine.effective(state.settings) != plot_engine.MATPLOTLIB)


def draws_with_matplotlib(state, ext):
    """Whether "Save plot…" draws *ext* with matplotlib: a ``.pgf``
    always, pdf/png with the matplotlib engine (also where it stands in
    for a missing gnuplot, A057)."""
    return (ext == ".pgf"
            or (ext in (".pdf", ".png")
                and plot_engine.effective(state.settings)
                == plot_engine.MATPLOTLIB))


def latex_left_out(state, ext):
    """Whether "Save plot…" draws *ext* with matplotlib without LaTeX
    although "Use LaTeX for text" is on (no LaTeX runs here, A058) — the
    window says so after the file is written: the program that is missing
    ("latex" or "dvipng", :func:`plotspe.core.plot_engine.latex_missing`),
    else None."""
    if not draws_with_matplotlib(state, ext):
        return None
    return plot_engine.latex_missing(state.settings, ext)


def save_plot(state, path):
    """"Save plot…" (A027): write the plot to exactly *path*; its extension
    picks the format (:data:`PLOT_FILE_FORMATS`). Returns the written paths.

    - ``.gp``: the gnuplot script, its data file (``.csv``, never
      overwriting one) beside it (:func:`driver.export_gp`);
    - ``.pgf`` — or any format with the matplotlib engine (also where it
      stands in for a missing gnuplot, A057): matplotlib;
    - ``.pdf``/``.png`` with gnuplot: rendered into a temporary folder
      next to *path* and moved onto it (an existing file is replaced only
      after a successful run — the dialog asked before). Multiple plots
      write one file per spectrum, named after it, into the folder of
      *path* (:func:`multiple_files`).

    *state* is not changed: the output target of the configuration (the
    one "Auto plot" uses) stays as it is."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in dict(PLOT_FILE_FORMATS):
        raise ValueError("unknown plot file format: %r" % ext)
    if ext == ".gp":
        return [driver.export_gp(state, path=path)]
    if draws_with_matplotlib(state, ext):
        from plotspe.core import mpl_backend
        if not mpl_backend.matplotlib_available():
            raise RuntimeError("Saving %s needs the 'matplotlib' package." % ext)
        # without a LaTeX that runs: the text without it (A058)
        mpl_backend.save(driver.build_plot_series(state),
                         plot_engine.mpl_settings(state.settings, ext), path)
        return [path]
    probe = state.copy()
    probe.set("outputradio", ext[1:])
    folder = os.path.dirname(os.path.abspath(path))
    if multiple_files(state, ext):
        return plot_to_file(probe, cwd=folder)
    from plotspe.core.fsutil import output_error
    try:
        tmp = tempfile.mkdtemp(prefix=".plotspe_save_", dir=folder)
    except OSError as exc:
        raise output_error(exc, path) from exc
    try:
        probe.set("outputname", os.path.join(tmp, "plot"))
        written = plot_to_file(probe)
        try:
            os.replace(written[0], path)
        except OSError as exc:
            raise output_error(exc, path) from exc
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return [path]


class InteractiveSession:
    """Owns a persistent gnuplot process for live interactive plotting.

    Reuses the ``gp`` backend: ``save()`` writes the data file, ``c()`` streams
    each command — the identical mechanism the tkinter "send" path uses.
    pdf/png targets are handed to :func:`plot_to_file` instead: file terminals
    must not go through the pipe (Windows gnuplot loses characters there).
    """

    def __init__(self):
        self._gp = None
        # whether the last plot sent to the persistent gnuplot used y2 /
        # a second x axis in another unit (A006)
        self._y2_active = False
        self._y2_grid = False   # ... and the grid at the y2 tics (A012)
        self._x2_active = False
        self._y2c_active = False  # ... the second y axis as a conversion (A059)
        self._ranges = None     # the x/y range fields of the last plot (A017)
        self._x_floor = False   # the last plot had "set xrange [0<*:]" (A019)
        self._custom = None     # the custom commands of the last plot (A018)
        self._style = ()        # the style commands of the last plot (A027)
        self._eff_marks = []    # its "ε extrapolated" marking (A062)
        self._note = None

    def _discard(self):
        """Forget the gnuplot process (it has stopped): the next plot starts
        a fresh one, which needs no reset commands."""
        if self._gp is not None:
            try:
                self._gp.p.kill()
            except Exception:
                pass
        self._gp = None
        self._y2_active = False
        self._y2_grid = False
        self._x2_active = False
        self._y2c_active = False
        self._ranges = None
        self._x_floor = False
        self._custom = None
        self._style = ()
        self._eff_marks = []

    def _ensure(self):
        # a gnuplot that has stopped (window process crashed, ended) is
        # noticed and replaced (A010 punkt 24) instead of failing with a
        # BrokenPipeError at the first command
        if self._gp is not None and not self._gp.alive():
            code = self._gp.p.poll()
            self._discard()
            self._note = ("gnuplot had stopped (exit code %s) — a new gnuplot "
                          "was started" % code)
        if self._gp is None:
            self._gp = gp()
        return self._gp

    def take_note(self):
        """A note for the user from the last :meth:`plot` (a gnuplot that
        had stopped was replaced), or None; read once."""
        note, self._note = self._note, None
        return note

    def plot(self, state):
        if state.get("outputradio") in _FILE_TARGETS:
            return plot_to_file(state)
        files = state.enabled_filenames()
        if not files:
            raise RuntimeError("No spectrum files to plot.")
        custom = str(state.get("customcommands") or "")
        if self._gp is not None and custom != self._custom:
            # whatever the old custom commands set (a range, a log scale,
            # a style, a function, …) would live on in this gnuplot after
            # they were changed or deleted, and no reset list can know it:
            # the gnuplot is restarted once (A018). Unchanged custom
            # commands keep the window — the stream stays as before.
            self.close()
            self._note = ("Custom commands changed — gnuplot was restarted "
                          "so the old ones no longer apply")
        g = self._ensure()
        tmpdir = tempfile.gettempdir()
        data_file = gp_path(os.path.join(tmpdir, "plotspe_interactive.csv"))
        cols = driver.build_data_columns(state, files)
        g.save(cols, data_file)
        cmds = driver.build_gp_commands(state, data_file)
        y2 = driver.uses_y2(state)
        y2grid = driver.y2_grid(state)
        if self._y2_active and not y2:
            # this gnuplot lives on: without a spectrum on y2 the command
            # list carries no y2 settings (goldens), so the previous ones
            # ("set y2tics", the log scale, "ytics nomirror") are undone
            cmds = list(Y2_RESET_COMMANDS) + cmds
        elif self._y2_grid and not y2grid:
            # still on y2, but no longer every spectrum (or no grid): the
            # grid at the y2 tics must not linger (A012)
            cmds = [Y2_GRID_RESET] + cmds
        style = tuple(plot_style.gnuplot_commands(state.settings))
        if self._style and self._style != style:
            # A027: fonts and the key box of the previous plot must not
            # linger in this gnuplot when they were changed or reset
            cmds = list(plot_style.STYLE_RESET_COMMANDS) + cmds
        x2 = driver.x2_active(state)
        if self._x2_active:
            # the same for the second x axis (A006) — after EVERY plot that
            # had one: its ticks, range and "xtics nomirror" must not linger
            # in a plot without one, and a log x2 scale not in a linear one
            cmds = list(X2_RESET_COMMANDS) + cmds
        y2c = driver.y2_conversion_drawn(state)
        if self._y2c_active:
            # the same for the second y axis as a conversion (A059): its
            # ticks, the y2 range and log scale, and the y1 range it fixed
            cmds = list(Y2_CONVERSION_RESET_COMMANDS) + cmds
        if self._eff_marks:
            # the shades and labels of an extrapolated efficiency (A062)
            # must not linger when the ranges changed or are gone
            cmds = self._eff_marks + cmds
        eff_marks = driver.eff_mark_reset_commands(cmds)
        # an emptied x/y range field is autoscale here too, not the bound
        # of the previous plot (A017) — at most two commands, no restart
        ranges = {"x": (state.get("xrange1"), state.get("xrange2")),
                  "y": (state.get("yrange1"), state.get("yrange2"))}
        cmds = range_reset_commands(self._ranges, ranges) + cmds
        # A019: "set xrange [0<*:]" lives on in this gnuplot - a plot
        # that does not want the floor any more resets the axis first
        x_floor = driver.x_starts_at_zero(state)
        if self._x_floor and not x_floor and RANGE_RESET_COMMANDS["x"] not in cmds:
            cmds = [RANGE_RESET_COMMANDS["x"]] + cmds
        try:
            for cmd in cmds:
                g.c(cmd)
        except GnuplotDied:
            # stopped while the commands went in: say so; the next "Show plot"
            # starts a new gnuplot
            self._discard()
            raise
        self._y2_active = y2
        self._y2_grid = y2grid
        self._x2_active = x2
        self._y2c_active = y2c
        self._ranges = ranges
        self._x_floor = x_floor
        self._custom = custom
        self._style = style
        self._eff_marks = eff_marks

    def close(self):
        if self._gp is not None:
            try:
                self._gp.c("quit")
            except Exception:
                pass
            self._gp = None
            self._y2_active = False
            self._y2_grid = False
            self._x2_active = False
            self._y2c_active = False
            self._ranges = None
            self._x_floor = False
            self._custom = None
            self._style = ()
            self._eff_marks = []
