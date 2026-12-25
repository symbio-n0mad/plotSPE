"""Drive ``plotspe.core`` from a :class:`~plotspe.gui_modern.state.GuiState`.

This is the correctness anchor of the modern GUI. Every function here is a
faithful, tk-free re-expression of one of the ``main()`` closures in
``plotSPE.py`` (``try_plotgo``, ``add_spectra``, ``subtract_spectra``,
``csv_export``, ``export_hdtv``, ``calc_roi_raw``, ``show_meta_data``,
``export_gp``, ``makeXlsx``). It reads plain values off ``GuiState`` and calls
the *same* core functions with the *same* argument order, so for a given set of
settings it produces the SAME gnuplot command list / same output files as the
tkinter path (verified against ``tests/golden/gp/*.gp``).

No Qt, no tkinter, no message boxes here — the UI layer handles confirmation
dialogs and colouring; this module is pure orchestration + core calls.
"""

from __future__ import annotations

import math
import os
import random
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime

from plotspe.core import mpl_styles, plot_style
from plotspe.core.gnuplot_backend import gp, gp_path
from plotspe.core.spe import (
    dead_time, format_seconds, live_exceeds_real_note, parse_file, parse_meta,
    parse_text_file, seconds)
from plotspe.core.roi import (
    parse_and_merge_intervals, find_roi, sum_values_by_ranges,
)
from plotspe.core.roi_stats import analyze_roi, channel_to_kev, roi_span_x
from plotspe.core.spectrum_math import (
    combine_spectra_aligned, subtract_spectra_aligned,
    divide_nested_lists_by_efficy, divide_list_by_livetime,
    add_to_list_elements, combine_spectra, subtract_spectra_core,
    corrected_count,
)
from plotspe.core.gnuplot_script import (
    MISSING_DATA_COMMAND, build_setup_commands, build_plotlines, style_kind,
    livetime_label,
    custom_sets_autoscale, custom_sets_y_axes, generate_plots_with_counts,
    process_nested_list,
    subplot_y_axis_commands, x2_plot_commands, y2_conversion_plot_commands,
)
from plotspe.core.export import (
    csv_export_files, export_hdtv_files, build_roi_report, write_roi_report,
)
from plotspe.core import xlsx_export
from plotspe.core.fsutil import (
    ensure_unique_filename, get_file_metadata_string, read_text_lines_or_none,
    write_text_output,
)
from plotspe.core import efficiency_presets
from plotspe.core.efficiency import EffCurve
from plotspe.core import efficiency as eff_core
from plotspe.core import chn, decay, energy_cal, filetypes, textspec, units
from plotspe.core import axis_transform, y2_presets

from plotspe.i18n import Msg, shown, tr

from .state import unit_name, user_roi_key
from .theme import palette

# Map plot-style label -> gnuplot "with <style>" token. Verbatim from try_plotgo;
# "Surprise" picks a random style there too (kept for parity, not in goldens).
_STYLE_TOKENS = {
    "Standard": "lines",
    "Standard filled": "filledcurves",
    # A019 G3: channel k covers [E(k-1/2), E(k+1/2)] - the step styles are
    # fed the left borders (gnuplot_script.build_plotlines); Filled steps is
    # one filled area per piece (no seams between boxes)
    "Steps": "steps",
    "Filled steps": "fillsteps",
    "Impulses": "impulses",
}
_SURPRISE_STYLES = ["dots", "points", "boxes", "linespoints", "ellipses", "circles"]

# Line-style label -> dashtype token (make_plotlines mapping).
_DASHTYPES = {"line": "1", "dashed": "2", "dotted": "3",
              "dashdotted": "4", "dotdotdashed": "5"}

# Line-style label -> matplotlib linestyle (for the matplotlib engine).
_MPL_LINESTYLES = {"line": "-", "dashed": "--", "dotted": ":",
                   "dashdotted": "-.", "dotdotdashed": (0, (1, 1, 1, 1, 4, 1))}

# User-ROI overlay rectangles ("set object"): ids far above what custom
# commands typically use, but below the preview's highlight object (999) —
# gnuplot draws objects in tag order, so the accent highlight always sits on
# top of the violet user rectangles. The default rectangle colour is the
# light theme's "user_roi" (exports and the interactive window draw on a
# white canvas); the dark inline preview passes its own via
# ``build_gp_commands(..., user_roi_color=...)``.
_USER_ROI_OBJECT_BASE = 901
_USER_ROI_FILL = 0.25

# The x ranges where an efficiency curve is extrapolated (A062): a faint grey
# shade behind the curves with a small vertical label — ids 860 … 899, below
# the user ROIs (gnuplot draws objects in tag order). Grey reads on the
# white export canvas and on the dark preview alike.
EFF_MARK_OBJECT_BASE = 860
EFF_MARK_MAX = 40
EFF_MARK_COLOR = "#808080"
EFF_MARK_FILL = 0.12


# ROI overlay colour when the settings carry none ("roicolor" missing,
# null or empty — a stored default, a minimal template). The matplotlib
# engine has always used it; gnuplot since A005; the window's
# colour button since A012 (before it showed — and saved — blue #0000ff).
ROI_FALLBACK_COLOR = "#ff0000"


def roi_color_of(state):
    """The ROI overlay colour of the gnuplot plot lines: the stored text,
    or :data:`ROI_FALLBACK_COLOR` when there is none (not text). A stored
    colour — every golden has one — is passed on unchanged."""
    color = state.get("roicolor")
    # an empty text is no colour either (A012: before, gnuplot got rgb "")
    return color if isinstance(color, str) and color.strip() else ROI_FALLBACK_COLOR


# path -> ((mtime_ns, size), parsed, ROI part of the lines); least recently
# used first (A011 punkt 11: at most _PARSE_CACHE_MAX files — before, every
# file ever plotted in a session stayed in memory).
_parse_cache: "OrderedDict" = OrderedDict()
_PARSE_CACHE_MAX = 64
# ... but never fewer than the files of the list being drawn (A012):
# with more than 64 spectra every refresh walks the list several times, and
# an LRU smaller than the list drops exactly the file needed next — each file
# was read five times per refresh. Set by :func:`build_data_columns`, the
# first step of every preview, plot and export of the list.
_cache_floor = 0


def _roi_part(lines):
    """The lines from the first ``$ROI:`` line to the end (``[]`` without
    one) — all :func:`~plotspe.core.roi.find_roi` looks at, so it gives the
    same ROIs from them as from the whole file. None stays None."""
    if lines is None:
        return None
    for i, line in enumerate(lines):
        if line.strip() == "$ROI:":
            return lines[i:]
    return []


def _cache_entry(filenm):
    """The cache entry of *filenm* (read once — parsed and its ROI part
    kept), or None when the file cannot be stat'ed. A file whose modification
    time or size changed is read again; the cache keeps the
    :data:`_PARSE_CACHE_MAX` most recently used files (a dropped entry is
    simply read again when it is needed)."""
    try:
        st = os.stat(filenm)
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        return None
    entry = _parse_cache.get(filenm)
    if entry is None or entry[0] != key:
        lines = read_text_lines_or_none(filenm)
        entry = (key, parse_file(filenm, lines), _roi_part(lines))
        _parse_cache[filenm] = entry
    _parse_cache.move_to_end(filenm)
    while len(_parse_cache) > max(_PARSE_CACHE_MAX, _cache_floor):
        _parse_cache.popitem(last=False)
    return entry


def _parse_spe(filenm):
    """Read-only ``parse_file`` with a small mtime/size-keyed cache, so a
    preview refresh does not re-parse unchanged files. Callers share the cached
    structure and must not mutate it (the plot path only reads it)."""
    entry = _cache_entry(filenm)
    return parse_file(filenm) if entry is None else entry[1]


def _file_roi_intervals(filenm):
    """``parse_and_merge_intervals(find_roi(filenm))`` from the cache: the
    preview path (plot lines, plot series, ROI analysis) no longer reads each
    file again for its ROIs on every refresh (A011 punkt 9)."""
    entry = _cache_entry(filenm)
    return parse_and_merge_intervals(
        find_roi(filenm, None if entry is None else entry[2]))


def _unreadable(filenm):
    """Raise an error that says why *filenm* gave no spectrum — instead of
    the ``TypeError`` of indexing the ``None`` that ``parse_file`` returns.
    For a ``.chn`` the reader's own reason (wrong id, cut short …)."""
    if filetypes.is_chn(filenm):
        chn.read_chn(filenm)  # raises ChnError / OSError with the reason
    raise ValueError(Msg("msg.core.not_a_spectrum",
                         name=os.path.basename(filenm)))


def _parsed(filenm, lines=None):
    """``parse_file`` for paths that must give a spectrum (else
    :func:`_unreadable`). *lines*: the file's lines when the caller already
    read them (:func:`plotspe.core.fsutil.read_text_lines_or_none`)."""
    spe = parse_file(filenm, lines)
    if spe is None:
        _unreadable(filenm)
    return spe


def _has_fill(state) -> bool:
    """True when the setup sets a fill style (``set style fill transparent
    solid ...``): the transparency field holds a number. Empty or not a
    number -> no fill style (gnuplot's default is "empty")."""
    try:
        float(state.get("transparency"))
        return True
    except (TypeError, ValueError):
        return False


def _plotting_style(state) -> str:
    style = state.get("plotstyle")
    if style == "Surprise":
        return random.choice(_SURPRISE_STYLES)
    if style == "Filled steps" and not _has_fill(state):
        # A019: without a fill style "fillsteps" draws the step outline
        # (as before A019) - and its closing box would be an outline box
        return "steps"
    return _STYLE_TOKENS.get(style, "lines")


# --------------------------------------------------------------------------- #
# Plot / gnuplot-command generation (mirror of try_plotgo)
# --------------------------------------------------------------------------- #
def _override_of(state, filenm):
    """The stored calibration override of *filenm* (:attr:`GuiState.energy_cal`,
    set through the Calibration dialog; the .spe itself is never modified) as
    ``(k0, k1, k2)`` floats, or None. An override the program cannot apply
    (a cubic term, only possible in a hand-edited configuration) is left
    out with a note on the console instead of being cut silently (A037)."""
    coeffs = getattr(state, "energy_cal", None)
    if not coeffs:
        return None
    coeffs = coeffs.get(user_roi_key(filenm))
    try:
        return energy_cal.override_koeff(coeffs)
    except (TypeError, ValueError) as exc:
        print(tr("msg.core.override_unused")
              % (os.path.basename(str(filenm)), shown(exc)))
        return None


def _koeff_strings(koeff):
    """A float triple as the ``str(float(k))`` strings the gnuplot script
    and the plot series take."""
    return tuple(str(float(k)) for k in koeff)


def _cal_override(state, filenm):
    """The per-file override as the string triple of
    :func:`_resolve_koeff_for`, or None."""
    k = _override_of(state, filenm)
    return None if k is None else _koeff_strings(k)


def _resolve_koeff_for(state, filenm, spe, prev):
    """The calibration (string triple) the plot draws *filenm* with — the ONE
    rule of :func:`plotspe.core.energy_cal.resolve`: its override, else its own
    ``$MCA_CAL``/``$ENER_FIT`` (a linear one with ``k2 = 0`` — since A037 no
    quadratic term is taken from the file above), else *prev*, the calibration
    of the file above in the list (carry-over; ``("0", "1", "0")`` for the
    first)."""
    previous = energy_cal.Calibration(tuple(float(k) for k in prev),
                                      energy_cal.SOURCE_CARRIED)
    cal = energy_cal.resolve(spe, _override_of(state, filenm), previous)
    return _koeff_strings(cal.koeff)


def calibration_overrides(state, paths):
    """The calibration override of each of *paths* (``(k0, k1, k2)`` or
    None) — what the batch evaluation takes (A037)."""
    return [_override_of(state, p) for p in paths]


def calibration_of(state, path, flnmlst=None):
    """The :class:`plotspe.core.energy_cal.Calibration` the plot uses for
    *path* — resolved over the files of *flnmlst* (default: the enabled
    files) down to it; a file above it that cannot be read is passed over,
    as in :func:`spectrum_view`. A *path* that is no file of the list stands
    for itself (override or own calibration)."""
    files = list(state.enabled_filenames() if flnmlst is None else flnmlst)
    files = files[:files.index(path) + 1] if path in files else [path]
    previous = None
    for filenm in files:
        spe = _parse_spe(filenm)
        if spe is None:
            if filenm == path:
                _unreadable(filenm)
            continue
        cal = energy_cal.resolve(spe, _override_of(state, filenm), previous)
        if filenm == path:
            return cal
        previous = cal


def calibrations_for(state, flnmlst):
    """One :class:`plotspe.core.energy_cal.Calibration` per file of *flnmlst*
    (in that order), resolved exactly as the plot resolves them: override,
    own calibration, carry-over from the file above (A037 Punkt 1). Add,
    Subtract (warning and energy-aligned) and Rebin take their calibrations
    from here. A file that cannot be read raises (:func:`_unreadable`)."""
    spectra = []
    for filenm in flnmlst:
        spe = _parse_spe(filenm)
        if spe is None:
            _unreadable(filenm)
        spectra.append(spe)
    return energy_cal.resolve_all(
        spectra, [_override_of(state, f) for f in flnmlst])


# --------------------------------------------------------------------------- #
# Efficiency per spectrum (A004) — THE one place that resolves it
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class SpectrumEfficiency:
    """How one spectrum's counts are corrected for efficiency.

    ``mode`` is what the row asks for ("scalar" or "curve"); ``text`` /
    ``scalar`` its divisor as written and as a number (a value that is no
    usable divisor — not a number, 0, not finite — counts as 1, the field is
    marked red); ``curve`` the :class:`EffCurve` applied channel-wise, or
    None when the scalar applies; ``source`` says which: "scalar", "own"
    (the spectrum's own curve), "shared" (the shared curve) or "missing"
    (curve mode, but neither curve exists — the scalar applies and the GUI
    reports it); since A044 also "preset" (a built-in curve chosen as the
    shared curve, ``preset`` its name as shown)."""

    mode: str
    text: str
    scalar: float
    curve: object
    source: str
    preset: str = ""


def _scalar_divisor(text):
    """``(text, value)`` of a scalar efficiency; unusable -> ``("1", 1.0)``.

    Usable means what ``validation.is_valid_efficiency`` marks valid: a
    positive number (and finite). A divisor <= 0 is never physical — a
    negative one would turn Subtract into an addition — so it counts as 1,
    exactly like text that is no number (the field is red)."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return "1", 1.0
    if not (value > 0.0) or not math.isfinite(value):
        return "1", 1.0
    return str(text), value


def _usable_curve_value(value):
    """A curve's efficiency at one channel, or None (neutral) where it is
    missing, <= 0 or not finite — such a channel stays uncorrected."""
    if value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if value > 0.0 and math.isfinite(value) else None


def _curve_from(data):
    if not data:
        return None
    try:
        return EffCurve.from_dict(data)
    except Exception:
        return None


def resolve_efficiency(state, row) -> SpectrumEfficiency:
    """The efficiency of the spectrum *row* (a :class:`SpectrumRow`; None for
    a file that is no row of the list — it gets the "efficiency for new
    spectra"). Scalar mode: the row's divisor. Curve mode: the spectrum's
    own curve (``state.efficiency_curves``), else the shared curve — the
    built-in preset chosen as it (``state.efficiency["preset"]``, A044;
    its stored coefficients) or else the fitted one
    (``state.efficiency["curve"]``) —, else — reported as "missing" — the
    scalar. A chosen preset that cannot be used (unknown name, no stored
    curve) is "missing" too: never silently another curve."""
    if row is None:
        text, mode = state.new_spectrum_efficiency()
    else:
        text, mode = row.efficiency, row.eff_mode
    text, scalar = _scalar_divisor(text)
    if mode != "curve":
        return SpectrumEfficiency("scalar", text, scalar, None, "scalar")
    if row is not None:
        own = _curve_from(state.own_efficiency_curve_dict(row.file_path))
        if own is not None:
            return SpectrumEfficiency("curve", text, scalar, own, "own")
    settings = getattr(state, "efficiency", None) or {}
    chosen = settings.get("preset")
    if chosen:
        curve = efficiency_presets.curve_of(chosen)
        if curve is None:
            return SpectrumEfficiency("curve", text, scalar, None, "missing")
        return SpectrumEfficiency("curve", text, scalar, curve, "preset",
                                  efficiency_presets.display_name(chosen))
    shared = _curve_from(settings.get("curve"))
    if shared is not None:
        return SpectrumEfficiency("curve", text, scalar, shared, "shared")
    return SpectrumEfficiency("curve", text, scalar, None, "missing")


def _enabled_rows(state):
    """The rows behind :meth:`GuiState.enabled_filenames`, same order."""
    return [r for r in state.rows if r.enabled and r.file_path.strip()]


def _rows_for(state, flnmlst):
    """The spectrum row of each path in *flnmlst* (None for a path that is no
    row). The usual list — the enabled files in order — maps one to one, so
    the same file twice in the list keeps each row's own efficiency."""
    enabled = _enabled_rows(state)
    if [r.file_path for r in enabled] == list(flnmlst):
        return enabled
    out = []
    for path in flnmlst:
        key = user_roi_key(path)
        match = next((r for r in enabled if r.file_path == path), None)
        if match is None:
            match = next((r for r in state.rows if r.file_path.strip()
                          and user_roi_key(r.file_path) == key), None)
        out.append(match)
    return out


def efficiency_divisors(state, flnmlst):
    """One efficiency divisor per file of *flnmlst*: a number (scalar mode)
    or a list with one value per channel (curve mode: ``eps(E(ch))`` with the
    SAME energy calibration as the plot — carry-over + override resolution
    over *flnmlst* — and ``None`` for a channel with E <= 0 or outside the
    curve's validity range, where the counts stay as they are). Every
    operation that uses counts divides through this."""
    return [c["divisor"] for c in efficiency_channels(state, flnmlst)]


def eff_outside(state):
    """What a channel outside the validity range of an efficiency curve gets
    (config2 ``eff_outside``, A062): "extrapolate" (default, also for an old
    config without the key), "raw" or "hide" —
    :func:`plotspe.core.efficiency.outside_mode_of`."""
    return eff_core.outside_mode_of(state.get("eff_outside"))


def efficiency_channels(state, flnmlst):
    """Per file of *flnmlst* how it is divided (A062): a dict with
    ``divisor`` (what :func:`efficiency_divisors` returns for it: the scalar,
    or one entry per channel — a number, None for the neutral "raw" channel,
    :data:`~plotspe.core.efficiency.EMPTY` for one without a usable
    efficiency), ``kinds`` (None in scalar mode, else the kind of every
    channel, :func:`plotspe.core.efficiency.channel_efficiency`), the
    resolved ``efficiency``, the ``koeff`` of the plot and the ``path``. The
    rule outside the curve's range is :func:`eff_outside` — in the "raw"
    mode every divisor is exactly the one before A062."""
    effs = [resolve_efficiency(state, row) for row in _rows_for(state, flnmlst)]
    if all(e.curve is None for e in effs):
        return [{"path": f, "divisor": e.scalar, "kinds": None,
                 "efficiency": e, "koeff": None}
                for f, e in zip(flnmlst, effs)]
    outside = eff_outside(state)
    out = []
    koeff = ("0", "1", "0")
    for filenm, eff in zip(flnmlst, effs):
        spe = _parse_spe(filenm)
        if spe is None:
            _unreadable(filenm)
        koeff = _resolve_koeff_for(state, filenm, spe, koeff)
        if eff.curve is None:
            out.append({"path": filenm, "divisor": eff.scalar, "kinds": None,
                        "efficiency": eff, "koeff": koeff})
        else:
            divisors, kinds = eff_core.channel_efficiencies(
                eff.curve, koeff, len(spe[9]), outside)
            out.append({"path": filenm, "divisor": divisors, "kinds": kinds,
                        "efficiency": eff, "koeff": koeff})
    return out


def efficiency_notes(state):
    """``{row index: text}`` for every enabled spectrum row in curve mode for
    which no curve exists (neither its own nor the shared one): it is divided
    by its scalar instead, and the GUI says so."""
    notes = {}
    for i, row in enumerate(state.rows):
        if not (row.enabled and row.file_path.strip()):
            continue
        eff = resolve_efficiency(state, row)
        if eff.source == "missing":
            notes[i] = Msg("msg.core.eff_missing",
                           name=os.path.basename(row.file_path),
                           divisor=eff.text)
    return notes


def build_data_columns(state, flnmlst):
    """Compute the transposed data matrix ``plo.save`` writes (``dataonly``):
    per file counts, optionally /livetime, then /efficiency, then + y-offset*i.
    Identical order of operations to try_plotgo.

    Efficiency step (A004): each file's column is divided by ITS OWN
    efficiency (:func:`efficiency_divisors`) — a scalar exactly as
    ``divide_nested_lists_by_efficy`` did (round to 4), a curve channel-wise
    by ``eps(E(ch))`` (same rounding). This is the ONLY division: the gnuplot
    plot expressions divide by the neutral 1.0 (:func:`build_gp_commands`),
    and the matplotlib series are these very columns."""
    global _cache_floor
    _cache_floor = len(set(flnmlst))    # the whole list stays cached (A012)
    divliv = state.get("divliv_var") is True
    dataonly = []
    for filenm in flnmlst:
        tmp = _parse_spe(filenm)
        if tmp is None:
            _unreadable(filenm)
        if divliv:
            dataonly.append(divide_list_by_livetime(tmp[9], seconds(tmp[2].split()[0])))
        else:
            dataonly.append(tmp[9])
    for i, divisor in enumerate(efficiency_divisors(state, flnmlst)):
        if isinstance(divisor, list):
            # a channel without a usable efficiency (A062) is empty: NaN,
            # written as gnuplot's missing value, a gap in matplotlib
            dataonly[i] = [math.nan if eff_core.is_empty(v) else
                           round(corrected_count(c, 1.0 if v is None else v), 4)
                           for c, v in zip(dataonly[i], divisor)]
        else:
            dataonly[i] = divide_nested_lists_by_efficy([dataonly[i]], divisor)[0]
    offset = float(state.get("offset_var"))
    for i, element in enumerate(dataonly):
        dataonly[i] = add_to_list_elements(element, offset * i)
    return dataonly


def build_plot_series(state):
    """Engine-agnostic plot description for the matplotlib backend.

    Reuses the SAME data pipeline as the gnuplot path — :func:`build_data_columns`
    for the y values (counts, optionally /livetime and /efficiency, plus the
    per-spectrum y-offset) and the same energy-calibration carry-over and
    per-spectrum x-offset as :func:`_make_plotlines` — so a matplotlib plot shows
    the identical data the gnuplot plot would. Returns a dict with the per-file
    ``series`` (x/y arrays, ``edges`` — the n+1 channel borders
    E(k-1/2) the step styles draw between (A019) —, colour, matplotlib
    linestyle, label, ``y_axis`` 1 or 2, ``show_roi`` — the row's ROI switch, A030) plus the axis metadata (labels, ranges, log flags, grid,
    single/multiple; for the secondary y axis ``y2label`` — empty unless
    "Show y2 label" —, ``y2color``, ``logy2``, ``y2range``, ``y2tics``;
    ``eff_marks``: the x ranges an extrapolated efficiency curve divides,
    one list per axes (A062), ``eff_mark_label`` their label;
    ``x2``: None, or the second x axis in another unit (A006) — ``scales``
    one :class:`~plotspe.core.units.X2Scale` (or None) per axes, ``label``
    (empty unless "Show x2 label"), ``color``, ``x2tics``)."""
    files = state.enabled_filenames()
    ycols = build_data_columns(state, files)
    enabled_rows = [r for r in state.rows if r.enabled and r.file_path.strip()]
    way = state.get("plotway", "Single plot energy")
    channelja = "channels" in way
    multiple = way.startswith("Multiple")
    try:
        xoffset_val = float(state.get("xoffset_var") or 0)
    except (TypeError, ValueError):
        xoffset_val = 0.0

    displayroi = state.get("displayroi") is True
    conversion = y2_is_conversion(state)
    koeff = ("0", "1", "0")
    series = []
    for i, filenm in enumerate(files):
        row = enabled_rows[i]
        spe = _parse_spe(filenm)
        y = [float(v) for v in ycols[i]]
        n = len(y)
        if channelja:
            x = [float(c) for c in range(n)]
            edges = [c - 0.5 for c in range(n + 1)]
        else:
            koeff = _resolve_koeff_for(state, filenm, spe, koeff)
            k0, k1, k2 = (float(k) for k in koeff)
            x = [k0 + k1 * c + k2 * c * c for c in range(n)]
            # A019 G3: channel k covers [E(k-1/2), E(k+1/2)] (step styles)
            edges = [k0 + k1 * (c - 0.5) + k2 * (c - 0.5) ** 2
                     for c in range(n + 1)]
        if xoffset_val:
            x = [xv + xoffset_val * i for xv in x]
            edges = [xv + xoffset_val * i for xv in edges]
        rois = []
        if displayroi:
            for iv in _file_roi_intervals(filenm):
                try:
                    lo, hi = int(iv.split()[0]), int(iv.split()[1])
                    rois.append((lo, hi))
                except (ValueError, IndexError):
                    pass
        series.append({
            "x": x, "y": y, "edges": edges,
            "color": row.color,
            "linestyle": _MPL_LINESTYLES.get(row.line_style, "-"),
            "label": row.label or os.path.basename(filenm),
            # the spectrum's own legend title, as gnuplot has it (empty:
            # no legend entry) — the matplotlib preview shows these (A058)
            "title": row.label or "",
            "rois": rois,
            # the second y axis as a conversion (A059): every spectrum on y1
            "y_axis": 2 if row.y_axis == 2 and not conversion else 1,
            "show_roi": row.show_roi is not False,   # the row's ROI switch (A030)
        })

    divliv = state.get("divliv_var") is True
    # second x axis in another unit (A006): one scale per axes (Single: one,
    # Multiple: one per spectrum), the matplotlib label, colour, ticks
    x2 = x2_axes(state)
    x2spec = None
    if x2 is not None:
        scales = [p["scale"] if p else None for p in x2["plots"]]
        first = next(sc for sc in scales if sc is not None)
        label = ""
        if state.get("showx2"):
            label = (first.label("matplotlib") if x2["label"] is not None
                     else state.get("x2label") or "")
        x2spec = {"scales": scales, "label": label,
                  "color": state.get("x2color") or "#000000",
                  "x2tics": x2["x2tics"]}
    # the second y axis as a conversion of y1 (A059): the scale (None while
    # the formula or the factor cannot be used), the matplotlib label
    y2conv = None
    if conversion:
        scale, _error = y2_scale(state)
        y2label = ""
        if state.get("showy2"):
            y2label = (scale.label("matplotlib")
                       if scale is not None and _y2_label_auto(state)
                       else state.get("y2label") or "")
        y2conv = {"scale": scale, "label": y2label,
                  "y2tics": bool(state.get("y2tics", True))}
    return {
        "series": series,
        # A027: fonts, line width, legend, size (plot_style)
        "style": plot_style.mpl_style(state.settings),
        # A028: the look — "modern" only when chosen AND matplotlib is the
        # engine; else (old configs, PGF beside gnuplot) as before
        "mpl_style": mpl_styles.effective(state.settings),
        "channelja": channelja,
        "multiple": multiple,
        "plotstyle": state.get("plotstyle", "Standard"),
        "title": state.get("title_var") or "",
        "xlabel": state.get("xlabel") or ("Channel" if channelja else "Energy [keV]"),
        "ylabel": livetime_label(state.get("ylabel") or "Counts", divliv),
        "logx": bool(state.get("logx")),
        "logy": bool(state.get("logcheck")),
        "grid": bool(state.get("gridcheck")),
        "xrange": (state.get("xrange1"), state.get("xrange2")),
        "yrange": (state.get("yrange1"), state.get("yrange2")),
        "key_placement": state.get("key_placement", "top right in"),
        "displayroi": displayroi,
        "roicolor": roi_color_of(state),
        # the x ranges of an extrapolated efficiency (A062): one list per
        # axes (Single: one, Multiple: one per spectrum), and their label
        "eff_marks": (eff_mark_spans(state)
                      if eff_outside(state) == eff_core.EXTRAPOLATE else []),
        "eff_mark_label": eff_mark_label(),
        # secondary y axis (A005): used by the series with y_axis == 2
        "y2label": (livetime_label(state.get("y2label") or "", divliv)
                    if state.get("showy2") else ""),
        "y2color": state.get("y2color") or "#000000",
        "logy2": state.get("logy2", False) is True,
        "y2range": (state.get("y2range1", ""), state.get("y2range2", "")),
        "y2tics": bool(state.get("y2tics", True)),
        "x2": x2spec,
        "y2conv": y2conv,
    }


def _setup_commands(state, data_filename, x2=None, y2conv=None):
    """Assemble the terminal/style/.../custom setup command list via the core,
    passing exactly the values try_plotgo passes (main-window fields from the
    live state, advanced-settings fields from the settings dict).

    *x2* is :func:`x2_axes` (A006): its setup part and — with "Automatic
    label" — the unit's label; None leaves both exactly as before. *y2conv*
    is :func:`y2_conversion` (A059), the same for the second y axis as a
    conversion of y1."""
    s = state.settings
    x2label = s["x2label"]
    if x2 is not None and x2["label"] is not None:
        x2label = x2["label"]
    y2label = livetime_label(s["y2label"], s.get("divliv_var") is True)
    if y2conv is not None and y2conv["label"] is not None:
        y2label = y2conv["label"]
    return build_setup_commands(
        plotway=s["plotway"],
        outputradio=s["outputradio"],
        outputname=s["outputname"],
        transparency=s["transparency"],
        title=s["title_var"],
        key_placement=s["key_placement"],
        borderwidth=s["borderwidth"],
        bordercolor=s["bordercolor"],
        xtics=s["xtics"],
        ytics=s["ytics"],
        logx=s["logx"],
        # A019: blank x min and half of channel 0 below 0 -> from 0
        xrange1="0<*" if x_starts_at_zero(state) else s["xrange1"],
        xrange2=s["xrange2"],
        yrange1=s["yrange1"],
        yrange2=s["yrange2"],
        gridcheck=s["gridcheck"],
        logcheck=s["logcheck"],
        showx1=s["showx1"],
        showy1=s["showy1"],
        showx2=s["showx2"],
        showy2=s["showy2"],
        xlabel=s["xlabel"],
        # A019 punkt 5: the standard "Counts" says "Counts/s" while the
        # counts are divided by the livetime
        ylabel=livetime_label(s["ylabel"], s.get("divliv_var") is True),
        x2label=x2label,
        y2label=y2label,
        x1color=s["x1color"],
        y1color=s["y1color"],
        x2color=s["x2color"],
        y2color=s["y2color"],
        customcommands=s["customcommands"],
        ensure_unique_filename=ensure_unique_filename,
        # A005: the y2 block only while a plotted spectrum is on y2 (settings
        # of an older config may lack the y2 keys -> their defaults)
        y2axis=uses_y2(state),
        y2range1=s.get("y2range1", ""),
        y2range2=s.get("y2range2", ""),
        logy2=s.get("logy2", False) is True,
        y2tics=bool(s.get("y2tics", True)),
        x2axis=x2 is not None,
        y2grid=y2_grid(state),
        # A027: fonts, legend, file size (plot_style; defaults change nothing)
        style_commands=plot_style.gnuplot_commands(s),
        png_size=plot_style.gnuplot_size(s, "png"),
        pdf_size=plot_style.gnuplot_size(s, "pdf"),
        # A015: every plotted spectrum on y2 -> the y1 axis is empty
        y1axis=not all_on_y2(state),
        # A059: the second y axis shows a conversion of y1
        y2conv=y2conv is not None,
    )


def uses_y2(state):
    """True when some plotted spectrum (enabled, with a file) is on the
    secondary y axis (A005) — then and only then the y2 settings apply.
    Never while the second y axis shows a conversion of y1 (A059): every
    spectrum is drawn on y1 then, whatever its row says."""
    if y2_is_conversion(state):
        return False
    return any(r.y_axis == 2 for r in _enabled_rows(state))


def all_on_y2(state):
    """True when there are plotted spectra and EVERY one is on y2 — the y1
    axis is then empty (A012, A015). Never in the conversion mode (A059)."""
    if y2_is_conversion(state):
        return False
    rows = _enabled_rows(state)
    return bool(rows) and all(r.y_axis == 2 for r in rows)


def y2_grid(state):
    """True when gnuplot draws the grid at the y2 tics (A012): the grid is
    on and EVERY plotted spectrum is on y2 — the empty y1 axis has no tics
    then, and matplotlib draws the horizontal lines at the y2 ticks too."""
    return state.get("gridcheck") is True and all_on_y2(state)


# --------------------------------------------------------------------------- #
# Second x axis in another unit (A006)
# --------------------------------------------------------------------------- #
def _x_columns(state):
    """Per plotted spectrum (enabled, with a file; unreadable ones skipped):
    ``(koeff, xs, n)`` — the float calibration it is drawn with, the x of
    each channel (channels or keV; for the step styles the n+1 channel
    borders, A019) and its number of channels n, through the
    SAME carry-over/override resolution and cumulative x-offset as the plot lines (A006).

    Every channel of each spectrum: the gnuplot data file pads shorter
    spectra with NaN instead of cutting all to the shortest (``gp.m_str``,
    A010 punkt 24), so each one is drawn — and autoscaled — whole."""
    channelja = "channels" in (state.get("plotway") or "")
    try:
        xoffset_val = float(state.get("xoffset_var") or 0)
    except (TypeError, ValueError):
        xoffset_val = 0.0
    parsed = [_parse_spe(f) for f in state.enabled_filenames()]
    borders = style_kind(_STYLE_TOKENS.get(state.get("plotstyle"), "lines")) in (
        "bins", "steps")
    floor = x_starts_at_zero(state)
    koeff = ("0", "1", "0")
    out = []
    for i, (filenm, spe) in enumerate(zip(state.enabled_filenames(), parsed)):
        if spe is None:
            out.append(None)
            continue
        koeff = _resolve_koeff_for(state, filenm, spe, koeff)
        k0, k1, k2 = (float(k) for k in koeff)
        off = xoffset_val * i
        rows = len(spe[9])
        # A019: the step styles draw channel c over [x(c-1/2), x(c+1/2)] —
        # gnuplot autoscales to those borders, not to the centres
        cs = ([c - 0.5 for c in range(rows + 1)] if borders
              else list(range(rows)))
        if channelja:
            xs = [c + off for c in cs]
        else:
            xs = [k0 + k1 * c + k2 * c * c + off for c in cs]
        if floor:
            # A019: the axis starts at 0 ("set xrange [0<*:]")
            xs = [max(x, 0.0) for x in xs]
        out.append(((k0, k1, k2), xs, len(spe[9])))
    return out


def x_starts_at_zero(state):
    """A019: True when the autoscaled x axis must not start below 0 -
    the x min field is blank, a step style draws the channel borders, x is
    linear, and half of channel 0 lies below 0 (E(-1/2) < 0 <= E(0) for the
    first channel of every plotted spectrum, x-offset included). Then the
    setup asks gnuplot for ``set xrange [0<*:...]``: the axis begins at 0
    as before A019, instead of at the next tic below E(-1/2) (-200 keV for a
    normal 4096-channel spectrum). A spectrum with E(0) < 0, or with all
    channels above 0, autoscales as gnuplot likes."""
    if str(state.get("xrange1") or "").strip() or state.get("logx") is True:
        return False
    if style_kind(_STYLE_TOKENS.get(state.get("plotstyle"), "lines")) not in (
            "bins", "steps"):
        return False
    channelja = "channels" in (state.get("plotway") or "")
    try:
        xoffset_val = float(state.get("xoffset_var") or 0)
    except (TypeError, ValueError):
        xoffset_val = 0.0
    koeff = ("0", "1", "0")
    below = False
    for i, filenm in enumerate(state.enabled_filenames()):
        spe = _parse_spe(filenm)
        if spe is None:
            continue
        koeff = _resolve_koeff_for(state, filenm, spe, koeff)
        k = (0.0, 1.0, 0.0) if channelja else tuple(float(v) for v in koeff)
        off = xoffset_val * i
        centre = k[0] + off
        border = k[0] - 0.5 * k[1] + 0.25 * k[2] + off
        if centre < 0:
            return False
        below = below or border < 0
    return below


def _x2_unit_key(state):
    channelja = "channels" in (state.get("plotway") or "")
    return units.effective_unit(state.get("x2_unit", units.OFF), channelja), channelja


def x2_active(state):
    """True when the second x axis shows a unit (:func:`x2_axes` is not
    None) — then and only then its commands are in the plot."""
    return x2_axes(state) is not None


def x2_note(state):
    """Why the chosen unit of the second x axis is not shown, or None: it
    needs the energy calibration, and no plot gets the axis — the first
    plotted spectrum has none (channel = energy), in Multiple plots none of
    them. A note instead of meaningless values."""
    key, channelja = _x2_unit_key(state)
    if not units.needs_calibration(key, channelja):
        return None
    plotted = sum(1 for c in _x_columns(state) if c is not None)
    if not plotted:
        return None
    if x2_axes(state) is not None:
        return None
    if "Multiple" not in (state.get("plotway") or ""):
        who = tr("dialog.plot_settings.x2_who_first")
    else:  # one plot per spectrum: singular when there is just one (A012)
        who = tr("dialog.plot_settings.x2_who_spectra" if plotted > 1
                 else "dialog.plot_settings.x2_who_spectrum")
    # shown in Plot settings > Second x axis (and among the preview's notes)
    return tr("dialog.plot_settings.x2_no_calibration") % (unit_name(key), who)


def _x2_for(state, key, channelja, cols):
    """The second x axis of ONE plot showing the spectra *cols* (``(koeff,
    xs)`` of :func:`_x_columns`), or None."""
    cols = [c for c in cols if c is not None]
    if not cols:
        return None
    koeff = cols[0][0]  # the first plotted spectrum of this plot
    if units.needs_calibration(key, channelja) and not units.is_real_calibration(koeff):
        return None
    scale = units.X2Scale(key, channelja, koeff, cols[0][2])
    logx = state.get("logx") is True
    if not any(c[1] for c in cols):
        return None
    rng = _x_range_of(state, cols)
    tics = units.x2_tics(scale, rng[0], rng[1], logx) if rng else []
    return {"scale": scale, "range": rng, "tics": tics}


def _x_range_of(state, cols):
    """The x1 range gnuplot shows for ONE plot of the spectra *cols*
    (entries of :func:`_x_columns`, None skipped), or None
    (:func:`plotspe.core.units.axis_range`)."""
    logx = state.get("logx") is True
    xs = [x for c in cols if c is not None for x in c[1]]
    if not xs:
        return None
    pos = [x for x in xs if x > 0]
    return units.axis_range((min(pos) if pos else None) if logx else min(xs),
                            max(xs), state.get("xrange1"), state.get("xrange2"),
                            logx, xtics=bool(state.get("xtics", True)))


def x2_axes(state):
    """The second x axis in another unit (A006), or None when it shows none:
    ``x2_unit`` off (or channels on a channel plot), nothing plotted, or a
    unit through the calibration while the first plotted spectrum has none
    (:func:`x2_note`).

    Otherwise a dict: ``logx``, ``x2tics``, ``label`` (the unit's with
    "Automatic label", else ``None`` = the text of ``x2label``) and ``plots``
    — one entry per ``plot`` command (Single: one for all spectra; Multiple:
    one per spectrum, each with its own range and calibration), each
    ``{"scale", "range", "tics"}`` or None. ``range`` is the x1 range gnuplot
    will show (:func:`plotspe.core.units.axis_range`), ``tics`` the marks
    ``[(x1 position, label)]``."""
    key, channelja = _x2_unit_key(state)
    if key == units.OFF:
        return None
    cols = _x_columns(state)
    if not any(c is not None for c in cols):
        return None
    if "Multiple" in (state.get("plotway") or ""):
        plots = [_x2_for(state, key, channelja, [c]) for c in cols]
    else:
        plots = [_x2_for(state, key, channelja, cols)]
    if not any(plots):
        return None
    first = next(p for p in plots if p)
    auto = state.get("x2label_auto", True) is not False
    return {
        "logx": state.get("logx") is True,
        "x2tics": bool(state.get("x2tics", True)),
        "label": first["scale"].label() if auto else None,
        "plots": plots,
    }


# --------------------------------------------------------------------------- #
# Second y axis as a conversion of y1 (A059)
# --------------------------------------------------------------------------- #
def y2_is_conversion(state):
    """True when the second y axis shows a conversion of y1 (config2
    ``y2_mode`` "linear", "formula" or a preset "rate"/"activity", A060)
    instead of spectra of its own: every
    spectrum is drawn on y1 then, the rows keep their stored ``y_axis``."""
    return (axis_transform.y2_mode_of(state.get("y2_mode"))
            != axis_transform.SPECTRA)


def _y2_label_auto(state):
    return state.get("y2label_auto", True) is not False


def y2_scale(state):
    """``(scale, problem)``: the :class:``~plotspe.core.axis_transform.Y2Scale``
    of the settings (None in the "spectra" mode and when it cannot be used)
    and why it cannot (a :class:``~plotspe.i18n.Msg``, else None). A preset
    (A060) is the factor :func:`y2_preset` works out."""
    preset, problem = y2_preset(state)
    if problem is not None:
        return None, problem
    try:
        return axis_transform.scale_of(
            state.get("y2_mode"), state.get("y2_factor", "1"),
            state.get("y2_offset", "0"), state.get("y2_formula", ""),
            preset=preset), None
    except axis_transform.FormulaError as exc:
        return None, exc.args[0]


def _livetime_of(filenm):
    """The live time of the spectrum file in s, or None."""
    spe = _parse_spe(filenm)
    if spe is None:
        return None
    try:
        return float(seconds((spe[2] or "").split()[0]))
    except (IndexError, TypeError, ValueError):
        return None


def any_efficiency_curve(state, row):
    """The efficiency curve a preset reads ε from (A060): the spectrum's own
    curve, else the shared one (the chosen built-in preset or the fitted
    curve) — whether or not the spectrum is divided by a curve. None when
    there is none."""
    own = _curve_from(state.own_efficiency_curve_dict(row.file_path))
    if own is not None:
        return own
    settings = getattr(state, "efficiency", None) or {}
    if settings.get("preset"):
        return efficiency_presets.curve_of(settings["preset"])
    return _curve_from(settings.get("curve"))


def curve_at_line(curve, energy_kev, outside=eff_core.RAW):
    """The kind of a channel at *energy_kev* divided by the efficiency curve
    *curve* under the rule *outside* (``eff_outside``, A062): the very
    function :func:`efficiency_channels` uses
    (:func:`plotspe.core.efficiency.channel_efficiencies`), evaluated for
    that one energy — "inside", "extrapolated", "neutral" (raw: the counts
    stay) or "empty" (no value)."""
    return eff_core.channel_efficiencies(
        curve, (energy_kev, 0.0, 0.0), 1, outside)[1][0]


def curve_divides_at(curve, energy_kev, outside=eff_core.RAW):
    """True when the y1 pipeline divides a channel at *energy_kev* by the
    efficiency curve *curve* (A060) under the rule *outside* (A062,
    :func:`curve_at_line`): inside the validity range always; outside only
    with "extrapolate" and a plausible value. "raw" is the rule before A062:
    outside the range the counts stay as they are."""
    return curve_at_line(curve, energy_kev, outside) in (
        eff_core.INSIDE, eff_core.EXTRAPOLATED)


def y2_preset(state):
    """``(preset, problem)`` of the second y axis as a preset (A060, config2
    ``y2_mode`` "rate" or "activity"): the
    :class:``~plotspe.core.y2_presets.Preset`` worked out for the FIRST
    plotted spectrum — what y1 shows of it (counts or counts per second,
    divided by its efficiency or not), its live time, ε (a number or from
    the efficiency curve at E) and I_γ (a number or a line of the nuclide
    library, which also gives E) — or why it cannot be (a Msg). ``(None,
    None)`` in the other modes."""
    mode = axis_transform.y2_mode_of(state.get("y2_mode"))
    if mode not in y2_presets.PRESETS:
        return None, None
    try:
        return _work_out_preset(state, mode), None
    except axis_transform.FormulaError as exc:
        return None, exc.args[0]


def _work_out_preset(state, mode):
    from plotspe.core import nuclides
    number_of = axis_transform.number_of
    files = state.enabled_filenames()
    rows = _enabled_rows(state)
    if not files or not rows:
        raise axis_transform.FormulaError(Msg("msg.core.y2p.no_spectrum"))
    times = [_livetime_of(f) for f in files]
    row = rows[0]
    name = os.path.basename(files[0])
    eff = resolve_efficiency(state, row)
    per_second = state.get("divliv_var") is True
    if mode == axis_transform.RATE:
        divided = "curve" if eff.curve is not None else (
            eff.text if eff.scalar != 1.0 else None)
        return y2_presets.rate(y2_presets.Y1(name, times[0], per_second,
                                             divided), times[1:])
    notes = []
    if y2_presets.igamma_mode_of(state.get("y2_igamma_mode")) \
            == y2_presets.IGAMMA_LIBRARY:
        nuclide = str(state.get("y2_nuclide") or "").strip()
        energy = number_of(state.get("y2_line"))
        if not nuclide or energy is None:
            raise axis_transform.FormulaError(Msg("msg.core.y2p.no_nuclide"))
        db = nuclides.load_nuclides()
        if not db and nuclides.library_error():
            raise axis_transform.FormulaError(
                Msg("msg.core.y2p.library", why=nuclides.library_error()))
        line = nuclides.find_line(nuclide, energy, db)
        if line is None:
            raise axis_transform.FormulaError(Msg(
                "msg.core.y2p.no_line", nuclide=nuclide,
                e=axis_transform.short_number(energy, 7)))
        igamma = line.intensity_pct / 100.0
        energy = line.energy_kev            # E of the line, for ε from the curve
    else:
        igamma = y2_presets.igamma_of(state.get("y2_igamma"),
                                      state.get("y2_igamma_unit"))
        hint = y2_presets.igamma_hint(state.get("y2_igamma"),
                                      state.get("y2_igamma_unit"))
        if hint is not None:
            notes.append(hint)
        energy = number_of(state.get("y2_energy"))
        if energy is not None and not energy > 0:
            energy = None
    # what y1 shows AT THE LINE: a curve divides the channels the pipeline
    # divides — inside its validity range, outside by the rule eff_outside
    # (A062): "extrapolate" and "hide" divide (or leave empty) every
    # channel, so y1 shows counts/ε wherever it shows anything; only "raw"
    # leaves the counts outside as they are
    if eff.curve is not None:
        at_line = (curve_at_line(eff.curve, energy, eff_outside(state))
                   if energy is not None else None)
        if energy is None:
            divided = "curve"           # E unknown: assumed divided at the line
            notes.append(Msg("msg.core.y2p.curve_assumed", name=name))
        elif at_line == eff_core.INSIDE:
            divided = "curve"           # the pipeline divides at E
        elif at_line in (eff_core.EXTRAPOLATED, eff_core.NO_VALUE):
            divided = "curve"           # extrapolated ε (A062), or no value
            notes.append(Msg(
                "msg.core.y2p.curve_extrapolated_at_line"
                if at_line == eff_core.EXTRAPOLATED
                else "msg.core.y2p.curve_empty_at_line", name=name,
                e=axis_transform.short_number(energy, 7),
                lo=axis_transform.short_number(eff.curve.e_min_kev),
                hi=axis_transform.short_number(eff.curve.e_max_kev)))
        else:
            divided = None              # "raw": the counts stay at E
            notes.append(Msg(
                "msg.core.y2p.curve_not_at_line", name=name,
                e=axis_transform.short_number(energy, 7),
                lo=axis_transform.short_number(eff.curve.e_min_kev),
                hi=axis_transform.short_number(eff.curve.e_max_kev)))
    elif eff.scalar != 1.0:
        divided = eff.text
    else:
        divided = None
    y1 = y2_presets.Y1(name, times[0], per_second, divided)
    eps = None
    if divided is None:
        if y2_presets.eff_mode_of(state.get("y2_eff_mode"))                 == y2_presets.EFF_CURVE:
            curve = any_efficiency_curve(state, row)
            if curve is None:
                raise axis_transform.FormulaError(
                    Msg("msg.core.y2p.no_curve", name=name))
            if energy is None:
                raise axis_transform.FormulaError(Msg("msg.core.y2p.no_energy"))
            e_text = axis_transform.short_number(energy, 7)
            eps = curve.eval(energy, extrapolate=True)
            if eps is None:
                raise axis_transform.FormulaError(
                    Msg("msg.core.y2p.eps_none", e=e_text))
            if not curve.in_range(energy):
                notes.append(Msg("msg.core.y2p.eps_outside", e=e_text,
                                 lo=axis_transform.short_number(curve.e_min_kev),
                                 hi=axis_transform.short_number(curve.e_max_kev),
                                 eps=axis_transform.short_number(eps)))
        else:
            eps = y2_presets.efficiency_of(state.get("y2_eff"))
    return y2_presets.activity(y1, eps, igamma, state.get("y2_activity_unit"),
                               times[1:], notes)


def y2_preset_note(state):
    """The hints of a preset (A060) for the status bar — y1 shows a rate
    already, other live times, ε extrapolated … — or None."""
    try:
        preset, _problem = y2_preset(state)
    except Exception:          # unreadable files: the plot says so itself
        return None
    if preset is None or not preset.notes:
        return None
    return shown(Msg("msg.core.y2p.notes",
                     notes="; ".join(shown(n) for n in preset.notes)))


#: plot styles that gnuplot autoscales down to y = 0 (they draw from 0)
_Y_TO_ZERO = ("impulses",)


def _y_curves(state, plottingstyle):
    """Per plotted spectrum (in plot order): the points gnuplot reads for
    its curve, ROI pieces included, as ``[(xs, ys, to_zero)]``
    (:func:``plotspe.core.axis_transform.y_extent``) — the same x of every
    row as :func:``plotspe.core.gnuplot_script.build_plotlines`` writes
    (channel centres, the left borders of the step styles, box centres;
    calibration carry-over and x-offset as there) and the y of the data
    file (:func:``build_data_columns``)."""
    import numpy as np
    files = state.enabled_filenames()
    ycols = build_data_columns(state, files)
    channelja = "channels" in (state.get("plotway") or "")
    logx = state.get("logx") is True
    try:
        xoffset_val = float(state.get("xoffset_var") or 0)
    except (TypeError, ValueError):
        xoffset_val = 0.0
    style = (plottingstyle or "").strip()
    token = style.split()[0] if style else ""
    kind = style_kind(plottingstyle)
    to_zero = token in _Y_TO_ZERO or style == "filledcurves"
    displayroi = state.get("displayroi") is True
    rows = _enabled_rows(state)
    koeff = ("0", "1", "0")
    out = []
    for i, filenm in enumerate(files):
        spe = _parse_spe(filenm)
        if not channelja:
            koeff = _resolve_koeff_for(state, filenm, spe, koeff)
        k0, k1, k2 = ((0.0, 1.0, 0.0) if channelja
                      else tuple(float(k) for k in koeff))
        off = xoffset_val * i
        y = np.asarray([float(v) for v in ycols[i]], dtype=float)
        n = len(y)
        c = np.arange(n, dtype=float)

        def x_of(ch, k0=k0, k1=k1, k2=k2, off=off):
            return k0 + k1 * ch + k2 * ch * ch + off
        curves = []
        if kind == "steps":
            curves.append((x_of(c - 0.5), y, False))
            if n:
                # the closing piece of the last channel: its box (filled)
                # or its top line, from E(n-1-1/2) to E(n-1+1/2)
                last = float(n - 1)
                curves.append(([x_of(last - 0.5), x_of(last + 0.5)],
                               [y[-1], y[-1]], False))
        elif kind == "bins":
            centre = k0 + k1 * c + k2 * (c * c + 0.25) + off
            if logx:
                centre = np.where(x_of(c - 0.5) > 0, centre, np.nan)
            curves.append((centre, y, False))
        else:
            curves.append((x_of(c), y, to_zero))
        if kind == "connect" and displayroi and i < len(rows) \
                and rows[i].show_roi is not False:
            # a 1-channel ROI of a connecting style is an impulse (from 0)
            for iv in _file_roi_intervals(filenm):
                try:
                    lo, hi = int(iv.split()[0]), int(iv.split()[1])
                except (ValueError, IndexError):
                    continue
                if lo == min(hi, n - 1) and 0 <= lo < n:
                    curves.append(([x_of(float(lo))], [y[lo]], True))
        out.append(curves)
    return out


def _custom_sets_y_range(state):
    """True when the custom commands may change the y range gnuplot shows
    (its ticks, range, log scale, autoscale, offsets — see
    :func:``plotspe.core.gnuplot_script.custom_sets_y_axes``): the y range
    the program computes for the conversion would not be the one drawn."""
    custom = state.get("customcommands")
    return custom_sets_y_axes(custom) or custom_sets_autoscale(custom)


def y2_conversion(state, plottingstyle=None):
    """The second y axis as a conversion of y1 (A059), or None in the
    "spectra" mode.

    A dict: ``scale`` (None when the formula or the factor cannot be used;
    then ``problem`` says why), ``custom`` (the custom commands set up the y
    axis — gnuplot does not get the conversion then), ``y2tics``, ``logy``,
    ``label`` (the automatic label, None = the text of ``y2label``) and
    ``plots`` — one entry per ``plot`` command (Single: one for all spectra;
    Multiple: one per spectrum), each ``{"range", "axis", "tics"}`` or None:
    the y1 range gnuplot shows (from the data in the plot's x range, the
    range fields and gnuplot's extension to the next tick — the same rule
    as the x range of the second x axis, :func:``units.axis_range``), the
    checked :class:``~plotspe.core.axis_transform.Y2Axis`` on it and its
    ticks. *plottingstyle*: the gnuplot style of this plot (default: the
    state's)."""
    if not y2_is_conversion(state):
        return None
    scale, problem = y2_scale(state)
    out = {"scale": scale, "problem": problem,
           "custom": _custom_sets_y_range(state),
           "y2tics": bool(state.get("y2tics", True)),
           "logy": state.get("logcheck") is True,
           "label": (scale.label() if scale is not None
                     and _y2_label_auto(state) else None),
           "plots": []}
    if scale is None or out["custom"] or not state.enabled_filenames():
        return out
    style = plottingstyle if plottingstyle is not None else _plotting_style(state)
    curves = _y_curves(state, style)
    cols = _x_columns(state)
    if "Multiple" in (state.get("plotway") or ""):
        groups = [[i] for i in range(len(curves))]
    else:
        groups = [list(range(len(curves)))]
    logx, logy = state.get("logx") is True, out["logy"]
    for group in groups:
        xr = _x_range_of(state, [cols[i] for i in group if i < len(cols)])
        ext = axis_transform.y_extent(
            [cv for i in group for cv in curves[i]],
            xr[0] if xr else None, xr[1] if xr else None, logx, logy)
        yr = units.axis_range(ext[0] if ext else None,
                              ext[1] if ext else None,
                              state.get("yrange1"), state.get("yrange2"),
                              logy, xtics=bool(state.get("ytics", True)))
        if yr is None:
            out["plots"].append(None)
            continue
        try:
            axis = scale.on(yr[0], yr[1], logy)
        except Exception:       # never the plot's end: no axis, a note
            axis = None
        if axis is None:
            lo_s, hi_s = axis_transform.range_texts(yr[0], yr[1])
            tics, why = [], Msg("msg.core.y2.no_ticks", lo=lo_s, hi=hi_s)
        else:
            tics, why = axis_transform.y2_tics_why(axis, *yr)
        out["plots"].append({"range": yr, "axis": axis, "tics": tics,
                             "problem": why})
    return out


def y2_conversion_drawn(state, conv=None):
    """True when gnuplot draws the second y axis as a conversion (the
    mode is on, the scale usable, the custom commands leave the y axis
    alone) — then and only then its commands are in the plot."""
    if conv is None:
        if not y2_is_conversion(state):
            return False
        scale, _ = y2_scale(state)
        return scale is not None and not _custom_sets_y_range(state)
    return conv["scale"] is not None and not conv["custom"]


def y2_note(state):
    """Why the second y axis as a conversion is not drawn (or not in
    every plot), in the current language, or None: the formula or the
    factor cannot be used, f is not strictly monotonic on the shown y
    range (or has a pole there), the custom commands set up the y axis."""
    if not y2_is_conversion(state):
        return None
    try:
        conv = y2_conversion(state)
    except Exception:          # unreadable files: the plot says so itself
        return None
    if conv["problem"] is not None:
        return shown(Msg("msg.core.y2.not_drawn", why=conv["problem"]))
    if conv["custom"]:
        return tr("msg.core.y2.custom")
    for p in conv["plots"]:
        if p is not None and p.get("problem") is not None:
            return shown(Msg("msg.core.y2.not_drawn", why=p["problem"]))
    return None


def y2_status(state):
    """``(good, text)`` for the live hint of Plot settings (A059): in the
    "spectra" mode ``(True, "")``; else why the conversion is not drawn
    (:func:`y2_note`) — or that it is usable, with the y range of the plot it
    was checked on and the values of f there."""
    if not y2_is_conversion(state):
        return True, ""
    note = y2_note(state)
    if note:
        return False, note
    try:
        conv = y2_conversion(state)
    except Exception:
        conv = None
    plots = [p for p in (conv or {}).get("plots", [])
             if p is not None and p["axis"] is not None and p["axis"].ok]
    if not plots:
        text = tr("msg.core.y2.ok")
    else:
        p = plots[0]
        lo, hi = sorted(p["range"])
        vlo, vhi = p["axis"].value_range()
        key = ("msg.core.y2.ok_rises" if p["axis"].increasing
               else "msg.core.y2.ok_falls")
        short = axis_transform.short_number
        text = tr(key, lo=short(lo), hi=short(hi), vlo=short(vlo),
                  vhi=short(vhi))
    # a preset (A060): how its factor comes about, and its hints
    preset, _problem = y2_preset(state)
    if preset is not None:
        text = " ".join([shown(preset.explain), text]
                        + [shown(n) + "." for n in preset.notes])
    return True, text


def y2_rows_note(state):
    """The sentence for the status bar when the second y axis shows a
    conversion and some plotted spectrum is set to y2 (it is drawn on y1),
    else None."""
    if y2_is_conversion(state) and any(r.y_axis == 2
                                       for r in _enabled_rows(state)):
        return tr("msg.core.y2.rows_on_y1")
    return None


def _make_plotlines(state, flnmlst, data_filename, efficy, plottingstyle,
                    channelja, color_override=None):
    """tk-free re-expression of make_plotlines: resolve per-file calibration
    (energy branch) and ROI list, then delegate to the pure build_plotlines.

    ``color_override`` (path -> colour) recolours specific files without
    touching their stored row colour — the preview uses it to dim
    non-emphasised spectra. None (the default, and every export path) leaves
    the byte-for-byte output unchanged."""
    enabled_rows = [r for r in state.rows if r.enabled and r.file_path.strip()]
    roilist = []
    for filenm in flnmlst:
        roilist.append(_file_roi_intervals(filenm))

    override = color_override or {}
    try:
        xoffset_val = float(state.get("xoffset_var") or 0)
    except (TypeError, ValueError):
        xoffset_val = 0.0
    koeff = ("0", "1", "0")
    files = []
    width = plot_style.line_width(state.settings)   # A027; None = as before
    conversion = y2_is_conversion(state)
    for i, filenm in enumerate(flnmlst):
        row = enabled_rows[i]
        dashtype = _DASHTYPES.get(row.line_style, "1")
        spe = _parse_spe(filenm)
        if not channelja:
            koeff = _resolve_koeff_for(state, filenm, spe, koeff)
        files.append({
            "dashtype": dashtype,
            "color": override.get(filenm, row.color),
            "label": row.label,
            "count_len": len(spe[9]),
            "koeff": koeff,
            # cumulative display x-offset; first spectrum (i=0) stays at 0
            "x_offset": "" if xoffset_val == 0.0 else repr(xoffset_val * i),
            # 2 -> "axes x1y2" (A005); the conversion mode (A059) has
            # every spectrum on y1
            "y_axis": 1 if conversion else row.y_axis,
            "show_roi": row.show_roi is not False,   # ROI switch (A030)
        })
        if width is not None:
            files[-1]["linewidth"] = "%g" % width
    # An x-offset shifts every piece of a curve, its ROI overlays included
    # (build_plotlines wraps each piece's x column in the offset), so the
    # ROIs are coloured as without one — like matplotlib, which shifts
    # its x values and edges (A033 Punkt 9). Before, gnuplot left every ROI
    # out while an x-offset was set: a relic of the ROI-masked plot
    # expressions before A019, which did not line up with a shifted curve.
    displayroi = state.get("displayroi") is True
    roi_color = roi_color_of(state)
    return build_plotlines(channelja, files, data_filename, efficy,
                           plottingstyle, displayroi, roi_color, roilist,
                           logx=state.get("logx") is True)


def user_roi_spans(state):
    """One dict per user ROI of every enabled file, in plot order:
    ``path``, ``lo``/``hi`` (inclusive channels), ``index`` (0-based within
    the file's normalized list), ``koeff`` (float triple) — resolved with
    the SAME calibration carry-over as the plotlines/:func:`roi_analysis`,
    so the rectangles land exactly on the plotted x positions — and
    ``x_offset``, the spectrum's cumulative display x-offset (its curve
    is drawn shifted by it, A033 Punkt 9)."""
    spans = []
    koeff = ("0", "1", "0")
    try:
        xoffset_val = float(state.get("xoffset_var") or 0)
    except (TypeError, ValueError):
        xoffset_val = 0.0
    for i, filenm in enumerate(state.enabled_filenames()):
        spe = _parse_spe(filenm)
        if spe is None:
            continue
        koeff = _resolve_koeff_for(state, filenm, spe, koeff)
        for j, (lo, hi) in enumerate(state.user_rois_for(filenm)):
            spans.append({"path": filenm, "index": j, "lo": lo, "hi": hi,
                          "koeff": tuple(float(k) for k in koeff),
                          "x_offset": xoffset_val * i})
    return spans


def _user_roi_object_commands(state, channelja, color):
    """``set object`` rectangles (baseline to top of the plot area) shading
    every user ROI, or an empty list when none exist — the additive branch of
    :func:`build_gp_commands` stays byte-neutral without user ROIs."""
    cmds = []
    for k, span in enumerate(user_roi_spans(state)):
        # channel k covers [E(k-1/2), E(k+1/2)] (A019)
        x1, x2 = roi_span_x(span["lo"], span["hi"], span["koeff"], channelja)
        # on the shifted curve (x-offset, A033 Punkt 9)
        x1, x2 = x1 + span["x_offset"], x2 + span["x_offset"]
        cmds.append('set object %d rectangle from first %g, graph 0 '
                    'to first %g, graph 1 fc rgb "%s" '
                    'fs transparent solid %.2f noborder behind'
                    % (_USER_ROI_OBJECT_BASE + k, x1, x2, color,
                       _USER_ROI_FILL))
    return cmds


def eff_extrapolated_spans(state):
    """Where the plotted spectra are divided by an EXTRAPOLATED efficiency
    (A062, :func:`efficiency_channels`): one dict per enabled file in plot
    order — ``path``, ``x`` the x ranges ``[(x1, x2)]`` in plot coordinates
    (channel k covers [k-1/2, k+1/2], in the energy plot [E(k-1/2),
    E(k+1/2)]; the display x-offset included, as the curve is drawn),
    ``below``/``above`` whether there are such channels below/above the
    curve's range, ``curve`` the curve and ``empty`` the number of channels
    with E > 0 left empty (no usable or plausible value, or "hide"). Files
    divided by a scalar get empty lists. Only "extrapolate" has x ranges."""
    files = state.enabled_filenames()
    if not files:
        return []
    channels = efficiency_channels(state, files)
    channelja = "channels" in (state.get("plotway") or "")
    try:
        xoffset_val = float(state.get("xoffset_var") or 0)
    except (TypeError, ValueError):
        xoffset_val = 0.0
    out = []
    for i, ch in enumerate(channels):
        kinds = ch["kinds"]
        entry = {"path": ch["path"], "x": [], "below": False, "above": False,
                 "curve": ch["efficiency"].curve, "empty": 0}
        out.append(entry)
        if kinds is None:
            continue
        koeff = tuple(float(k) for k in ch["koeff"])
        curve = entry["curve"]
        off = xoffset_val * i
        for lo, hi in eff_core.kind_runs(kinds, eff_core.EXTRAPOLATED):
            x1, x2 = roi_span_x(lo, hi, koeff, channelja)
            entry["x"].append((x1 + off, x2 + off))
            if channel_to_kev(lo, koeff) < curve.e_min_kev:
                entry["below"] = True
            else:
                entry["above"] = True
        entry["empty"] = sum(
            1 for c, k in enumerate(kinds)
            if k == eff_core.NO_VALUE and channel_to_kev(c, koeff) > 0)
    return out


def _merged(spans):
    """The union of the x ranges *spans*, sorted, overlapping ones merged."""
    out = []
    for a, b in sorted((min(s), max(s)) for s in spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _clip_spans(state, spans):
    """*spans* cut to the x range fields (a bound left empty: not cut) and,
    on a log x axis, to x > 0 — a shade or label beyond the plot would be
    drawn outside it."""
    def bound(key):
        try:
            return float(str(state.get(key) or "").strip().replace(",", "."))
        except ValueError:
            return None
    lo, hi = bound("xrange1"), bound("xrange2")
    if lo is not None and hi is not None and lo > hi:
        lo, hi = hi, lo
    out = []
    for a, b in spans:
        if lo is not None:
            a = max(a, lo)
        if hi is not None:
            b = min(b, hi)
        if state.get("logx") is True:
            if b <= 0:
                continue
            if a <= 0:
                a = b / 1e6 if lo is None or lo <= 0 else lo
        if b > a:
            out.append((a, b))
    return out


def eff_mark_spans(state):
    """The x ranges a plot marks as "ε extrapolated" (A062): one list per
    subplot — Single: one list, the union over all spectra; Multiple: one
    per spectrum — cut to the plot's x range (:func:`_clip_spans`)."""
    spans = eff_extrapolated_spans(state)
    if "Multiple" in (state.get("plotway") or ""):
        return [_clip_spans(state, _merged(s["x"])) for s in spans]
    return [_clip_spans(state, _merged([x for s in spans for x in s["x"]]))]


def eff_mark_label():
    """The text of the marking (de/en)."""
    return tr("msg.core.eff_extrapolated_label")


#: the font of the "ε extrapolated" label: small beside the plot's own text
#: in a plot file or window; the inline preview (1800 px wide, its text at
#: 20 pt) passes a larger one (:data:`EFF_MARK_PREVIEW_FONT`) to stay readable
EFF_MARK_FONT = ",8"
EFF_MARK_PREVIEW_FONT = ",16"


def eff_mark_commands(spans, logx=False, font=EFF_MARK_FONT):
    """gnuplot commands marking the x ranges *spans* (A062): a faint grey
    rectangle over the whole plot height behind the curves and a small
    vertical label at its top, just right of its left edge (a peak in the
    middle of the range stays readable), ids from
    :data:`EFF_MARK_OBJECT_BASE` (at most :data:`EFF_MARK_MAX`). Empty for
    no spans. *logx* is kept for the callers; the label needs no centre.
    *font*: the label's gnuplot font (:data:`EFF_MARK_FONT`)."""
    from plotspe.core.gnuplot_script import gp_text
    cmds = []
    text = gp_text(eff_mark_label())
    for k, (x1, x2) in enumerate(spans[:EFF_MARK_MAX]):
        tag = EFF_MARK_OBJECT_BASE + k
        cmds.append('set object %d rectangle from first %g, graph 0 '
                    'to first %g, graph 1 fc rgb "%s" '
                    'fs transparent solid %.2f noborder behind'
                    % (tag, x1, x2, EFF_MARK_COLOR, EFF_MARK_FILL))
        cmds.append('set label %d "%s" at first %g, graph 0.98 rotate by 90 '
                    'right offset character 1,0 front textcolor rgb "%s" '
                    'font "%s"' % (tag, text, x1, EFF_MARK_COLOR, font))
    return cmds


def eff_mark_reset_commands(cmds):
    """The ``unset`` commands undoing every marking of *cmds* (a command list
    of :func:`build_gp_commands`) — for a gnuplot that lives on (the
    interactive session) or the next subplot."""
    out = []
    prefixes = tuple("set %s %d " % (what, EFF_MARK_OBJECT_BASE + k)
                     for k in range(EFF_MARK_MAX) for what in ("object", "label"))
    for c in cmds:
        if c.startswith(prefixes):
            what, tag = c.split()[1:3]
            undo = "unset %s %s" % (what, tag)
            if undo not in out:
                out.append(undo)
    return out


def eff_outside_note(state):
    """The status-bar/console text about efficiency curves outside their
    validity range (A062), or None: which spectra are divided by an
    extrapolated ε below/above which energy, which have channels left
    empty. Nothing in the "raw" mode (as before A062)."""
    if eff_outside(state) == eff_core.RAW:
        return None
    parts = []
    try:
        spans = eff_extrapolated_spans(state)
    except Exception:
        return None
    short = axis_transform.short_number
    for s in spans:
        name = os.path.basename(s["path"])
        ranges = []
        if s["below"]:
            ranges.append("E < %s keV" % short(s["curve"].e_min_kev))
        if s["above"]:
            ranges.append("E > %s keV" % short(s["curve"].e_max_kev))
        if ranges:
            parts.append(Msg("msg.core.eff_extrapolated_in", name=name,
                             ranges=", ".join(ranges)))
        if s["empty"] == 1:
            parts.append(Msg("msg.core.eff_empty_channel_one", name=name))
        elif s["empty"]:
            parts.append(Msg("msg.core.eff_empty_channels", name=name,
                             n=s["empty"]))
    if not parts:
        return None
    return Msg("msg.core.eff_outside_note",
               notes="; ".join(shown(p) for p in parts))


def _lengths_differ(flnmlst):
    """True when the plotted spectra have different channel counts — then
    the data file pads the shorter ones (``gp.m_str``)."""
    lengths = {len(spe[9]) for spe in (_parse_spe(f) for f in flnmlst)
               if spe is not None}
    return len(lengths) > 1


def _subplot_y_axes(state):
    """Multiple plots with a spectrum on the second y axis (A013): a function
    ``d -> commands`` that, before the plot of the d-th spectrum, keeps only
    the y axis it is drawn on (:func:`subplot_y_axis_commands`). Without a
    spectrum on y2 (goldens), and when the custom commands set up a y axis
    themselves, it gives nothing — the commands stay as before."""
    s = state.settings
    if ("Multiple" not in (state.get("plotway") or "") or not uses_y2(state)
            or custom_sets_y_axes(s.get("customcommands"))):
        return lambda d: []
    rows = _enabled_rows(state)

    def cmds(d):
        if d >= len(rows):
            return []
        return subplot_y_axis_commands(
            rows[d].y_axis == 2, ytics=s.get("ytics"),
            y2tics=bool(s.get("y2tics", True)), logy=s.get("logcheck") == True,
            logy2=s.get("logy2", False) is True,
            yrange=(s.get("yrange1", ""), s.get("yrange2", "")),
            y2range=(s.get("y2range1", ""), s.get("y2range2", "")))
    return cmds


def build_gp_commands(state, data_filename, user_roi_color=None,
                      color_override=None, eff_mark_font=EFF_MARK_FONT):
    """Return the full gnuplot command list for the current plotway/output — the
    exact list ``try_plotgo(export=True)`` returns, byte-for-byte.

    Mirrors try_plotgo's control flow: setup commands, then per-plotway plotlines
    (Single -> one ``plot`` string; Multiple -> one per spectrum with a terminal
    or ``set output`` prefix), then the trailing ``unset output`` for file
    terminals. ``build_data_columns`` is NOT called here (the caller writes the
    data file); this returns only the command list.

    User ROIs (``state.user_rois``) add ``set object`` rectangles between the
    setup commands and the plotlines — ONLY when some enabled file has user
    ROIs, so states without them produce the identical byte-for-byte list as
    before. ``user_roi_color`` overrides the rectangles' colour (the dark
    preview passes its palette tone); default is the light theme's.
    *eff_mark_font*: the font of the "ε extrapolated" label (A062,
    :func:`eff_mark_commands`; the preview passes a larger one).
    """
    flnmlst = state.enabled_filenames()
    # The data columns are already divided by each spectrum's own efficiency
    # (build_data_columns), so the plot expressions ALWAYS divide by the
    # neutral 1.0 — dividing by the scalar here as well was the double
    # division of the original (counts/eps² in the gnuplot plot; A004).
    efficy = 1.0
    plottingstyle = _plotting_style(state)
    plotway = state.get("plotway")
    outputradio = state.get("outputradio")

    x2 = x2_axes(state)
    # the second y axis as a conversion of y1 (A059): only while drawn
    try:
        y2c = y2_conversion(state, plottingstyle)
    except Exception:           # the plot is drawn, without the axis
        y2c = None
    if y2c is not None and not y2_conversion_drawn(state, y2c):
        y2c = None
    gp_commands = _setup_commands(state, data_filename, x2, y2c)
    if _lengths_differ(flnmlst):
        # padded rows (NaN) must not widen the x autoscale (A010 punkt 24)
        gp_commands.append(MISSING_DATA_COMMAND)

    channelja = "channels" in plotway
    gp_commands += _user_roi_object_commands(
        state, channelja, user_roi_color or palette(False)["user_roi"])
    # the x ranges of an extrapolated efficiency (A062): Single at once,
    # Multiple before each subplot (its spectrum's ranges)
    marks = eff_mark_spans(state) if eff_outside(state) == eff_core.EXTRAPOLATE \
        else []
    logx = state.get("logx") is True
    multiple = "Multiple" in plotway
    if marks and not multiple:
        gp_commands += eff_mark_commands(marks[0], logx, eff_mark_font)
    mark_state = {"last": []}

    def mark_cmds(d):
        if not multiple or not any(marks):
            return []
        here = eff_mark_commands(marks[d] if d < len(marks) else [], logx,
                                 eff_mark_font)
        out = eff_mark_reset_commands(mark_state["last"]) + here
        mark_state["last"] = here
        return out
    plotlines, gpc_indices = _make_plotlines(
        state, flnmlst, data_filename, efficy, plottingstyle, channelja,
        color_override)

    # Single-plot: one "plot a, b, c" string.
    # Multiple plots where only some spectra get the second axis (the
    # others lack a calibration): no x2 label over an empty top axis — it
    # is switched off before those plots and back on before the others
    label_cmd = next((c for c in gp_commands
                      if c.startswith(("set x2label", "unset x2label"))), None)
    mixed = x2 is not None and any(p is None for p in x2["plots"])

    def x2_cmds(d):
        # A006: range and ticks of the second x axis before each plot
        if x2 is None:
            return []
        p = x2["plots"][d] if d < len(x2["plots"]) else None
        cmds = x2_plot_commands(x2["x2tics"], p and p["range"],
                                p and p["tics"])
        if mixed:
            cmds.append(label_cmd if p else "unset x2label")
        return cmds

    y_cmds = _subplot_y_axes(state)

    def y2c_cmds(d):
        # A059: y range, y2 range and ticks of the conversion before each plot
        if y2c is None:
            return []
        p = y2c["plots"][d] if d < len(y2c["plots"]) else None
        return y2_conversion_plot_commands(
            y2c["y2tics"], p and p["range"], p and p["tics"],
            (state.get("yrange1"), state.get("yrange2")))

    pstring = "plot "
    for i in range(len(plotlines)):
        pstring += plotlines[i]
        if i + 1 < len(plotlines):
            pstring += ", "

    if "Multiple" in plotway:
        plot_strings = generate_plots_with_counts(plotlines, gpc_indices)
        if outputradio == "interactive window":
            for d, stri in enumerate(plot_strings):
                gp_commands.append("set terminal wxt " + str(d + 1))
                gp_commands += y_cmds(d)
                gp_commands += mark_cmds(d)
                gp_commands += y2c_cmds(d)
                gp_commands += x2_cmds(d)
                gp_commands.append(stri)
        elif outputradio == "png":
            # NOTE: for Multiple + png/pdf the tkinter export path uses per-file
            # basenames; replicate that by parsing each enabled file's basename.
            spedatalist = [_parse_spe(f) for f in flnmlst]
            for d, stri in enumerate(plot_strings):
                gp_commands.append('set output "' + ensure_unique_filename(str(spedatalist[d][1]) + '.png') + '"')
                gp_commands += y_cmds(d)
                gp_commands += mark_cmds(d)
                gp_commands += y2c_cmds(d)
                gp_commands += x2_cmds(d)
                gp_commands.append(stri)
                gp_commands.append("unset output")
        elif outputradio == "pdf":
            spedatalist = [_parse_spe(f) for f in flnmlst]
            for d, stri in enumerate(plot_strings):
                gp_commands.append('set output "' + ensure_unique_filename(str(spedatalist[d][1]) + '.pdf') + '"')
                gp_commands += y_cmds(d)
                gp_commands += mark_cmds(d)
                gp_commands += y2c_cmds(d)
                gp_commands += x2_cmds(d)
                gp_commands.append(stri)
                gp_commands.append("unset output")
    else:
        gp_commands += y2c_cmds(0)
        gp_commands += x2_cmds(0)
        gp_commands.append(pstring)
        if outputradio in ("pdf", "png"):
            gp_commands.append("unset output")

    return gp_commands


def export_gp(state, path=None):
    """Mirror of ``export_gp``: write ``<outputname>.gp`` (unique) whose lines
    are ``build_gp_commands`` against a unique ``<outputname>.csv`` data file,
    then write that data file too — the tkinter export path writes it via
    ``plo.save`` inside ``try_plotgo``, so the exported script is runnable.

    With *path* ("Save plot…" / "Save gnuplot script", A027) the script is
    written to exactly that file (the dialog asked before replacing it); the
    data file beside it gets the same stem and never replaces a file."""
    if path is None:
        base = state.get("outputname")
        gp_name = ensure_unique_filename(base + ".gp")
    else:
        base, gp_name = os.path.splitext(path)[0], path
    data_file = ensure_unique_filename(base + ".csv")
    # gp_path: an absolute Windows output name must not put a backslash
    # path into the script (gnuplot reads "\" in "..." as an escape)
    script = "".join(line + "\n"
                     for line in build_gp_commands(state, gp_path(data_file)))
    cols = build_data_columns(state, state.enabled_filenames())
    g = gp.__new__(gp)  # instance without launching a subprocess (m_str only)
    # a failed write names the absolute path and leaves no partial file (A010)
    write_text_output(gp_name, script, encoding="utf-8")
    write_text_output(data_file, g.m_str(cols), encoding="utf-8")
    return gp_name


# --------------------------------------------------------------------------- #
# Exports run on real .spe files
# --------------------------------------------------------------------------- #
class SpeSwap:
    """What :func:`exports_on_spe` did: ``notes`` for the user (created
    ``.spe`` files, a folder that could not be written) and :meth:`path`,
    which maps a ``.chn`` path of the list to the ``.spe`` used instead."""

    def __init__(self):
        self.notes = []
        self._paths = {}

    def path(self, path):
        return self._paths.get(path, path)


# per-file state keyed by user_roi_key(path): carried from the .chn to its .spe
_PER_FILE_STORES = ("user_rois", "energy_cal", "energy_cal_points",
                    "efficiency_curves", "nuclide_assignments",
                    "measurement_times")


@contextmanager
def exports_on_spe(state):
    """Run an export that makes files from spectra on real ``.spe`` files.

    For every enabled ``.chn`` row the ``.spe`` next to it is created if it
    is missing (an existing one is used and never overwritten,
    :func:`plotspe.core.chn.spe_for_export`), and for the duration of the
    ``with`` block the row points to that ``.spe`` — so output names derive
    from the ``.spe`` exactly as for every other export. The user ROIs,
    calibration override, own efficiency curve, nuclide assignments and
    timestamp (A008) the user set on the ``.chn`` apply to the ``.spe``
    meanwhile (the row's efficiency value and
    mode travel with the row itself). Afterwards the list shows the ``.chn``
    again, as before.

    A folder that cannot be written keeps the row on the ``.chn`` (the export
    reads it from memory) and adds a note. An unreadable ``.chn`` raises
    :class:`~plotspe.core.chn.ChnError` before anything is exported."""
    swap = SpeSwap()
    rows_back, keys_back = [], []
    try:
        for row in state.rows:
            path = row.file_path
            if not (row.enabled and path.strip() and filetypes.is_chn(path)):
                continue
            target, note = chn.spe_for_export(path)
            if note:
                swap.notes.append(note)
            if target == path:
                continue
            old_key, new_key = user_roi_key(path), user_roi_key(target)
            for name in _PER_FILE_STORES:
                store = getattr(state, name, None)
                if isinstance(store, dict) and old_key in store:
                    keys_back.append((store, new_key, store.get(new_key, _MISSING)))
                    store[new_key] = store[old_key]
            rows_back.append((row, path))
            row.file_path = target
            swap._paths[path] = target
        yield swap
    finally:
        for row, path in reversed(rows_back):
            row.file_path = path
        for store, key, value in reversed(keys_back):
            if value is _MISSING:
                store.pop(key, None)
            else:
                store[key] = value


_MISSING = object()


# --------------------------------------------------------------------------- #
# Batch actions (mirrors of the batch closures)
# --------------------------------------------------------------------------- #
def eff_sum_notes(flnmlst, divisors):
    """What Add/Subtract say about channels without a usable efficiency
    (A062): per spectrum divided by a curve, how many channels WITH counts
    went in as 0 (:func:`plotspe.core.spectrum_math.corrected_count`) — a
    channel of 0 counts loses nothing and is not named (else nearly every
    spectrum would name its channel 0 at E <= 0). A list of messages."""
    notes = []
    for path, divisor in zip(flnmlst, divisors or ()):
        if not isinstance(divisor, list):
            continue
        spe = _parse_spe(path)
        counts = spe[9] if spe is not None else []
        n = 0
        for j, d in enumerate(divisor[:len(counts)]):
            if eff_core.is_empty(d):
                try:
                    n += float(counts[j]) != 0.0
                except (TypeError, ValueError):
                    pass
        name = os.path.basename(path)
        if n == 1:
            notes.append(Msg("msg.core.eff_sum_empty_one", name=name))
        elif n:
            notes.append(Msg("msg.core.eff_sum_empty", name=name, n=n))
    return notes


def add_spectra(state, energy_aligned=False, warnings=None, notes=None):
    """Mirror of ``add_spectra``. Returns (output_name, temp_list, countlist,
    livet, realt) or None if <2 files. The caller writes the file via
    ``plotSPE.save_output_file`` (kept in plotSPE so the .spe layout is shared).

    ``energy_aligned`` uses :func:`combine_spectra_aligned` (resample onto the
    first file's energy grid) instead of the channelwise ``combine_spectra`` —
    the default path is byte-identical to before.

    Each spectrum goes in divided by its own efficiency
    (:func:`efficiency_divisors`); with every efficiency 1 the result is
    byte-identical to the uncorrected one.

    *warnings* (A020): a list that gets the core's warning when the
    channelwise path adds spectra of different energy calibrations (the
    result is the same; the caller shows the text) — and, energy-aligned,
    a note for each ROI of a further spectrum that lies outside the first
    spectrum's energy range and is left out (A021 Punkt 1).
    *notes* (A062): a list that gets :func:`eff_sum_notes` — channels
    without a usable efficiency that went in as 0.

    The calibrations (warning, energy-aligned grid) are the plot's
    (:func:`calibrations_for`: override, own, carry-over — A037); the first
    spectrum's override goes into the result file
    (:func:`_write_reference_override`)."""
    flnmlst = state.enabled_filenames()
    output_name = ensure_unique_filename(state.get("outputname") + ".spe")
    combine = combine_spectra_aligned if energy_aligned else combine_spectra
    if len(flnmlst) < 2:
        return combine(flnmlst)
    divisors = efficiency_divisors(state, flnmlst)
    if notes is not None:
        notes.extend(eff_sum_notes(flnmlst, divisors))
    cals = calibrations_for(state, flnmlst)
    result = combine(flnmlst, divisors, warnings=warnings,
                     koeffs=energy_cal.koeffs(cals))
    if result is None:
        return None
    countlist, temp_list, livet, realt = result
    _write_reference_override(temp_list, cals[0])
    return output_name, temp_list, countlist, livet, realt


def _write_reference_override(temp_list, cal):
    """The result of an Add/Subtract lies on the FIRST spectrum's channel
    grid; when that spectrum is used with an override, the result file
    carries the override (``$ENER_FIT``/``$MCA_CAL`` replaced or added, as
    "Auto apply energy calibration" writes it) — so it opens with the energy
    scale it was computed on (A037)."""
    if cal.source == energy_cal.SOURCE_OVERRIDE:
        temp_list[11] = _rebin_footer(list(temp_list[11]), 1, cal.koeff,
                                      append=True)


def subtract_spectra(state, energy_aligned=False, warnings=None, notes=None):
    """Mirror of ``subtract_spectra`` up to (but not including) the negative
    clamp + file write, which the caller applies. Returns (output_name,
    temp_list, countlist, livet, realt), or None for fewer than two files
    (like :func:`add_spectra`; before, the ``None`` was unpacked into a
    ``TypeError``). ``energy_aligned`` resamples onto the
    first file's grid; the default is byte-identical to before. Each
    spectrum goes in divided by its own efficiency, as for :func:`add_spectra`.
    *warnings* and *notes* as for :func:`add_spectra` (A020, A062)."""
    flnmlst = state.enabled_filenames()
    if len(flnmlst) < 2:
        return None
    output_name = ensure_unique_filename(state.get("outputname") + ".spe")
    divisors = efficiency_divisors(state, flnmlst)
    if notes is not None:
        notes.extend(eff_sum_notes(flnmlst, divisors))
    cals = calibrations_for(state, flnmlst)
    koeffs = energy_cal.koeffs(cals)
    if energy_aligned:
        result = subtract_spectra_aligned(flnmlst, divisors, koeffs=koeffs)
    else:
        result = subtract_spectra_core(flnmlst, divisors, warnings=warnings,
                                       koeffs=koeffs)
    if result is None:
        return None
    countlist, temp_list, livet, realt = result
    _write_reference_override(temp_list, cals[0])
    return output_name, temp_list, countlist, livet, realt


def _fmt_coeffs(koeff, n):
    return " ".join("%.8g" % float(k) for k in koeff[:n])


def _rebin_rois(lines, factor, n_channels):
    """The ``$ROI`` lines ``"lo hi"`` of a rebin: each bound ``// factor``,
    the upper one cut to the last channel ``n_channels - 1`` of the result
    (None: not cut); a ROI that lies wholly in the channels the rebin drops
    at the end is left out (A037 Punkt 3: before, it pointed past the end
    of the spectrum)."""
    out = []
    for line in lines:
        lo, hi = (int(v) // factor for v in line.split()[:2])
        if n_channels is not None:
            if lo > n_channels - 1:
                continue
            hi = min(hi, n_channels - 1)
        out.append("%d %d" % (lo, hi))
    return out


def _rebin_footer(footer, factor, koeff_new, append=False, n_channels=None):
    """Rewrite a parsed .spe footer (spe[11]) for a rebin: remap $ROI channel
    ranges by //factor (cut to the *n_channels* of the result,
    :func:`_rebin_rois`) and replace the $ENER_FIT / $MCA_CAL coefficient
    lines with the transformed calibration *koeff_new* (None: they stay as
    they are). *append*: add the two blocks when the footer has none (an
    override written into a file that had no calibration, A037).

    $SHAPE_CAL (FWHM over channel, in channels) is LEFT OUT of a real rebin
    (*factor* > 1, A037 Punkt 3): plotSPE does not use it and its meaning in
    the rebinned channels could not be checked against Maestro here — a
    missing shape calibration is valid, a wrong one would be trusted by the
    programs that read it. Factor 1 (writing a calibration) keeps it."""
    out = []
    i = 0
    while i < len(footer):
        s = footer[i].strip()
        if s == "$ROI:":
            cnt = int(footer[i + 1].strip())
            rois = _rebin_rois(footer[i + 2:i + 2 + cnt], factor, n_channels)
            out.append(footer[i])
            out.append(footer[i + 1] if len(rois) == cnt else str(len(rois)))
            out.extend(rois)
            i += 2 + cnt
            continue
        if s == "$SHAPE_CAL:" and factor > 1:
            i += 3
            continue
        if s == "$ENER_FIT:":
            out.append(footer[i])
            if koeff_new is not None:
                out.append(_fmt_coeffs(koeff_new, 2))
            else:
                out.extend(footer[i + 1:i + 2])
            i += 2
            continue
        if s == "$MCA_CAL:":
            out.append(footer[i])
            out.append(footer[i + 1])                    # degree line
            if koeff_new is not None:
                out.append(_fmt_coeffs(koeff_new, 3))
            else:
                out.extend(footer[i + 2:i + 3])
            i += 3
            continue
        out.append(footer[i])
        i += 1
    if append and koeff_new is not None:
        present = {line.strip() for line in out}
        if "$ENER_FIT:" not in present:
            out += ["$ENER_FIT:", _fmt_coeffs(koeff_new, 2)]
        if "$MCA_CAL:" not in present:
            out += ["$MCA_CAL:", "3", _fmt_coeffs(koeff_new, 3)]
    return out


def rebin_spectrum(state, factor, path=None, output_name=None):
    """Rebin the reference spectrum by ``factor`` (sum adjacent channels) and
    transform its energy calibration to match. Returns (output_name, temp_list,
    countlist, livet, realt) for ``plotSPE.save_output_file`` — the $DATA length
    updates automatically from countlist. None if nothing is enabled.

    The file is named ``<outputname>_rebin<factor>.spe`` (the window) unless
    *output_name* is given ("Auto rebin", A031: next to each spectrum)."""
    from plotspe.core.rebin import rebin, rebin_calibration
    flnmlst = state.enabled_filenames()
    if not flnmlst:
        return None
    ref = path if path in flnmlst else flnmlst[0]
    cached = _parse_spe(ref)
    if cached is None:
        return None
    # the calibration the plot draws this spectrum with (override, own,
    # carry-over — A037); written into the result only when it is the
    # spectrum's own or its override, never one carried over from another
    cal = calibration_of(state, ref, flnmlst)
    # a copy: _parse_spe's result is shared with every later caller — written
    # into, the next rebin of the same file halved the ROIs once more and
    # appended "(rebinned …)" again
    spe = list(cached)
    spe[10] = list(cached[10])
    counts = rebin([float(c) for c in spe[9]], factor)
    countlist = [int(round(c)) for c in counts]
    koeff_new = (rebin_calibration(cal.koeff, factor)
                 if cal.belongs_to_file else None)
    spe[11] = _rebin_footer(
        list(spe[11]), int(factor), koeff_new,
        append=cal.source == energy_cal.SOURCE_OVERRIDE,
        n_channels=len(countlist))
    if len(spe[10]) > 3:
        spe[10][3] = str(spe[10][3]) + " (rebinned x%d)" % int(factor)
    livet = seconds(spe[2].split()[0])
    realt = seconds(spe[2].split()[1])
    if output_name is None:
        base = state.get("outputname") or "Output"
        output_name = ensure_unique_filename("%s_rebin%d.spe" % (base, int(factor)))
    return output_name, spe, countlist, livet, realt


def calibrated_spectrum(state, path, output_name):
    """The spectrum *path* with its stored energy-calibration override
    (Analysis > Energy calibration… > Apply, :attr:`GuiState.energy_cal`)
    written into the file ("Auto apply energy calibration", A031): the
    counts, times and header unchanged, ``$ENER_FIT`` (linear part) and
    ``$MCA_CAL`` (k0 k1 k2) replaced — or added when the file has none.
    Returns (output_name, temp_list, countlist, livet, realt) for
    ``plotSPE.save_output_file``; None when the spectrum has no override
    or cannot be read."""
    coeffs = state.energy_cal_for(path)
    cached = _parse_spe(path)
    if coeffs is None or cached is None:
        return None
    spe = list(cached)                  # _parse_spe's result is shared
    # factor 1: ROIs stay; blocks the file lacks are added
    spe[11] = _rebin_footer(list(spe[11]), 1, coeffs, append=True)
    countlist = [int(round(float(c))) for c in spe[9]]
    livet, realt = spe[2].split()[:2]
    return output_name, spe, countlist, livet, realt


def _report_efficiencies(state, flnmlst):
    """Per file what the CSV export and the ROI report take: the scalar as
    the row's text (the CSV head line names it as written), or the
    per-channel divisor list in curve mode."""
    rows = _rows_for(state, flnmlst)
    out = []
    for row, divisor in zip(rows, efficiency_divisors(state, flnmlst)):
        out.append(divisor if isinstance(divisor, list)
                   else resolve_efficiency(state, row).text)
    return out


def plot_calibrations(state, flnmlst):
    """Per file the calibration ``(k0, k1, k2)`` (floats) the plot draws it
    with (:func:`calibrations_for`: override, own, carry-over from the files
    above) — or None while no file up the list (this one included) has any
    calibration or override: then the file's own (none) applies, as before
    (A010 punkt 20)."""
    return [tuple(c.koeff) if c.calibrated else None
            for c in calibrations_for(state, flnmlst)]


def csv_export(state):
    """Mirror of ``csv_export`` do_export: delegate straight to the core —
    each file with ITS OWN efficiency (A004) and the energy column with the
    calibration of the plot (override, carry-over; A010 punkt 20) — the
    count columns divide by eps(E) with that very calibration."""
    flnmlst = state.enabled_filenames()
    csv_export_files(flnmlst, _report_efficiencies(state, flnmlst),
                     state.get("divliv_var") is True,
                     calibrations=plot_calibrations(state, flnmlst),
                     notes=csv_efficiency_notes(state, flnmlst))


def csv_efficiency_notes(state, flnmlst):
    """Per file what the CSV head line says on its efficiency curve outside
    its validity range (A062, :func:`~plotspe.core.export.efficiency_head_note`):
    which channels are extrapolated, which have no value — "" for a scalar,
    the "raw" rule or a curve covering the spectrum."""
    from plotspe.core.export import efficiency_head_note
    out = []
    for ch in efficiency_channels(state, flnmlst):
        if ch["kinds"] is None:
            out.append("")
            continue
        curve = ch["efficiency"].curve
        out.append(efficiency_head_note(ch["kinds"], ch["koeff"],
                                        curve.e_min_kev, curve.e_max_kev))
    return out


def _xlsx_efficiency(eff, outside=eff_core.RAW):
    """The :class:`~plotspe.core.xlsx_export.XlsxEfficiency` of a resolved
    :class:`SpectrumEfficiency` — curve mode only when a curve applies (a
    "missing" curve divides by the scalar, as everywhere else) — with the
    rule *outside* the curve's range (A062, :func:`eff_outside`)."""
    if eff.curve is None:
        return xlsx_export.XlsxEfficiency("scalar", eff.scalar)
    return xlsx_export.XlsxEfficiency(
        "curve", eff.scalar, tuple(eff.curve.coeffs),
        eff.curve.e_min_kev, eff.curve.e_max_kev, outside)


def xlsx_spectra(state):
    """One :class:`~plotspe.core.xlsx_export.XlsxSpectrum` per enabled file,
    with exactly what the program computes with: the calibration of the plot
    (:func:`_resolve_koeff_for` over the files in order — override first,
    carry-over), the spectrum's own efficiency (:func:`resolve_efficiency`),
    its file ROIs (merged ``$ROI`` blocks, as the ROI analysis) and then its
    user ROIs."""
    flnmlst = state.enabled_filenames()
    out = []
    koeff = ("0", "1", "0")
    for filenm, row in zip(flnmlst, _rows_for(state, flnmlst)):
        lines = read_text_lines_or_none(filenm)   # one read, two readers
        spe = _parsed(filenm, lines)
        koeff = _resolve_koeff_for(state, filenm, spe, koeff)
        eff = resolve_efficiency(state, row)
        rois = [("file",) + tuple(int(v) for v in interval.split())
                for interval in parse_and_merge_intervals(find_roi(filenm, lines))]
        rois += [("user", int(lo), int(hi))
                 for lo, hi in state.user_rois_for(filenm)]
        notes = []
        if eff.source == "missing":
            notes.append("Curve mode was set, but there is no efficiency "
                         "curve for this spectrum: it is divided by the scalar.")
        elif eff.source == "preset":
            notes.append("Efficiency curve: the built-in preset %s (A044)."
                         % eff.preset)
        spec = xlsx_export.spectrum_from_spe(
            spe, koeff, _xlsx_efficiency(eff, eff_outside(state)), rois, notes)
        _xlsx_decay(state, filenm, spe, spec)
        out.append(spec)
    return out


# A start on or before this day is no timestamp for the decay correction —
# the rule of the decay dialog (``decay_ui._NO_STAMP_DT``, "every date from
# 1900 on is a timestamp"); the workbook follows it (A012).
_NO_STAMP_BEFORE = datetime(1899, 12, 31)


def _xlsx_decay(state, filenm, spe, spec):
    """A008: the decay columns of the workbook — only for ROIs with a
    STORED nuclide assignment (key ``"lo-hi"`` of the analyzed, i.e. to the
    spectrum clipped, channels — as the ROI panel makes it). With one,
    ``MeasStart`` becomes the start the decay dialog uses (the user's
    timestamp, else ``$DATE_MEA``) and ``TargetTime`` the stored target
    (else the start). Without any the spectrum stays as in A007."""
    from plotspe.core import nuclides
    last = len(spe[9]) - 1
    library_lines = []
    for i, (_kind, lo, hi) in enumerate(spec.rois):
        lo_c, hi_c = max(int(lo), 0), min(int(hi), last)
        if lo_c > hi_c:
            continue
        entry = state.assignment_for(filenm, decay.area_key(lo_c, hi_c))
        line = nuclides.assignment_line(entry) if entry else None
        if line is None:
            continue
        try:
            half_life = line.half_life_s()[0]
        except decay.DecayError as e:      # a custom half-life beyond doubles
            spec.notes.append("ROI %d-%d (%s): no decay columns — %s"
                              % (lo_c, hi_c, line.name, e))
            continue
        spec.decay[i] = xlsx_export.XlsxNuclide(
            name=line.name, half_life_s=half_life,
            p_gamma=line.p_gamma, energy_kev=line.energy_kev,
            efficiency=entry.get("efficiency"))
        gl = (nuclides.find_line(line.name, line.energy_kev)
              if line.library else None)
        if gl is not None:
            library_lines.append(gl)
    if not spec.decay:
        return
    if library_lines:      # A025: name the source of the nuclide data
        info = nuclides.database_info()
        spec.nuclide_sources.append("%s Database: %s, data version %s." % (
            info["attribution"], info["location"] or "?",
            info["data_version"] or "?"))
        seen = set()
        for gl in library_lines:
            if (gl.nuclide, gl.energy_kev) not in seen:
                seen.add((gl.nuclide, gl.energy_kev))
                spec.nuclide_sources.append(nuclides.line_source_text(gl))
    try:
        times = decay_times(state, filenm)
    except decay.DecayError:
        times = None
    if (times is not None and times.start is not None
            and times.start <= _NO_STAMP_BEFORE):
        # the decay dialog computes such a start not at all (a $DATE_MEA
        # before 1900 — Excel has no dates there either): neither does the
        # workbook, its target values stay empty (A008)
        spec.measured = None
        spec.measured_note = ("%s lies before 1900 — enter the timestamp in "
                              "the decay dialog" % (
                                  "your timestamp" if times.source == "user"
                                  else "$DATE_MEA"))
        times = None
    if times is not None and times.start is not None:
        spec.measured = times.start
        spec.measured_note = ("start of the measurement (your timestamp)"
                              if times.source == "user" else "from $DATE_MEA")
    stored = state.measurement_time_for(filenm) or {}
    target = None
    if stored.get("target"):
        try:
            target = decay.parse_timestamp(stored["target"])
        except decay.DecayError:
            target = None
    if target is None and isinstance(spec.measured, datetime):
        target = spec.measured
    spec.target_time = target


def make_xlsx(state):
    """Export every enabled spectrum as a workbook of formulas
    (:mod:`plotspe.core.xlsx_export`, A007) next to its source file
    (``<name>.xlsx``, unique name). Returns the list of created paths.

    Run inside :func:`exports_on_spe` (GUI and automation do), a ``.chn``
    row is exported from its ``.spe``. Nothing is written for any file when
    a spectrum cannot be read; a failing write leaves no partial file."""
    xlsx_paths = []
    for spec in xlsx_spectra(state):
        path = ensure_unique_filename(os.path.splitext(spec.source)[0] + ".xlsx")
        xlsx_paths.append(os.path.abspath(
            xlsx_export.write_spectrum_workbook(spec, path)))
    return xlsx_paths


def export_hdtv(state, notes=None):
    """Mirror of ``export_hdtv``: delegate to the core (raises on failure so the
    UI can colour the button). Returns the written files. The calibration
    of each file is the plot's (:func:`plot_calibrations`: override, own,
    carry-over; A048) — a file without any is exported without one, with
    a note appended to *notes* (if given)."""
    flnmlst = state.enabled_filenames()
    return export_hdtv_files(flnmlst, plot_calibrations(state, flnmlst),
                             notes=notes)


def roi_raw(state):
    """Mirror of ``calc_roi_raw`` + ``create_and_save_string`` computation. Sums
    ROI raw counts, builds the report and returns everything the UI needs to show
    the per-file info dialogs and to write the report file. Does NOT write the
    file; the UI calls :func:`write_roi_report_file` after confirmation."""
    flnmlst = state.enabled_filenames()
    output_name = ensure_unique_filename(state.get("outputname") + ".txt")
    roilist, temp_list, roi_results = [], [], []
    for i, filenm in enumerate(flnmlst):
        lines = read_text_lines_or_none(filenm)   # one read, two readers
        roilist.append(parse_and_merge_intervals(find_roi(filenm, lines)))
        temp_list.append(_parsed(filenm, lines))
        roi_results.append(sum_values_by_ranges(roilist[i], temp_list[i][9]))
    report = build_roi_report(roi_results, temp_list, roilist,
                              _report_efficiencies(state, flnmlst),
                              state.get("divliv_var") is True)
    report["output_name"] = output_name
    return report


def write_roi_report_file(report):
    """Write a ROI report produced by :func:`roi_raw` to its output file
    (with its notes on empty channels, A062)."""
    write_roi_report(report["output_name"], report["divisionlt"],
                     report["combined_string"], report["allroi_sum"],
                     report["calculated_string"],
                     notes=report.get("eff_notes", ()))


def _has_calibration(spe):
    """True when this parsed file carries its own usable calibration
    (:func:`plotspe.core.energy_cal.own_calibration`)."""
    return energy_cal.own_calibration(spe) is not None


def roi_analysis(state):
    """Per-ROI raw-count statistics for the ROI-analysis panel.

    Returns one dict per (enabled file, merged ROI interval), in plot order,
    built from the SAME merged ROI list (``parse_and_merge_intervals`` over
    ``find_roi``) and the SAME calibration carry-over semantics as the
    plotlines (``_resolve_koeff_for`` over the enabled files in order, previous
    values kept when a file has no calibration) — so ranges, overlays and keV
    values match the plotted ROIs exactly. Counts stay raw: no efficiency or
    livetime division is applied to the areas; only ``net_rate`` divides by
    the file's livetime. keV fields are None until some file up the list
    actually provided a calibration (before that the carry-over identity
    ``(0, 1, 0)`` would merely echo channel numbers).

    Row keys: ``file`` (basename), ``path``, ``roi_index`` (0-based into the
    merged list), ``user`` (False for ``$ROI``-block ROIs), ``shown``
    (False for a file ROI whose spectrum row has its ROI switch off, A030 —
    it is analysed, but not coloured in the plot), ``lo``/``hi``
    (analyzed channel range), ``range_kev``, ``koeff`` (floats, always the
    plot's carry-over values), ``gross``, ``background``, ``net``,
    ``net_sigma``, ``centroid_ch``/``centroid_kev``, ``fwhm_ch``/``fwhm_kev``,
    ``net_rate`` — and (A004) ``efficiency`` (the spectrum's ε, in curve mode
    at the centroid energy, :func:`_roi_efficiency`), ``net_eff`` = Net/ε and
    ``net_eff_sigma`` = σ/ε. Gross, Bkg, Net and σ stay raw counts (Poisson
    statistics); only the two new values are corrected.

    USER ROIs (``state.user_rois``, the Maestro-style after-the-fact
    intervals) appear as additional rows with ``user`` True and ``roi_index``
    counting within the file's normalized user list — per file the file ROIs
    come first, then that file's user ROIs, so the panel keeps its plot-order
    file grouping. The statistics use the identical :func:`analyze_roi`
    conventions.
    """
    rows = []
    koeff = ("0", "1", "0")
    calibrated = False
    for srow in _enabled_rows(state):
        filenm = srow.file_path
        spe = _parse_spe(filenm)
        if spe is None:
            continue
        eff = resolve_efficiency(state, srow)
        koeff = _resolve_koeff_for(state, filenm, spe, koeff)
        calibrated = (calibrated or _has_calibration(spe)
                      or _cal_override(state, filenm) is not None)
        try:
            livetime = float(spe[2].split()[0])
        except Exception:
            livetime = None
        file_intervals = [
            tuple(int(v) for v in interval.split())
            for interval in _file_roi_intervals(filenm)]
        for user, intervals in ((False, file_intervals),
                                (True, state.user_rois_for(filenm))):
            for j, (lo, hi) in enumerate(intervals):
                stats = analyze_roi(spe[9], lo, hi,
                                    koeff=koeff if calibrated else None,
                                    livetime=livetime)
                if stats is None:
                    continue
                epsilon = _roi_efficiency(eff, stats.centroid_ch, koeff)
                rows.append({
                    "file": os.path.basename(filenm),
                    "path": filenm,
                    "roi_index": j,
                    "user": user,
                    # a file ROI is coloured in the plot only with the row's
                    # ROI switch on (A030); the analysis lists it anyway
                    "shown": user or srow.show_roi is not False,
                    "lo": stats.lo,
                    "hi": stats.hi,
                    "range_kev": ((stats.lo_kev, stats.hi_kev)
                                  if calibrated else None),
                    "koeff": tuple(float(k) for k in koeff),
                    "gross": stats.gross,
                    "background": stats.background,
                    "net": stats.net,
                    "net_sigma": stats.net_sigma,
                    "centroid_ch": stats.centroid_ch,
                    "centroid_kev": stats.centroid_kev,
                    "fwhm_ch": stats.fwhm_ch,
                    "fwhm_kev": stats.fwhm_kev,
                    "net_rate": stats.net_rate,
                    "efficiency": epsilon,
                    "net_eff": stats.net / epsilon,
                    "net_eff_sigma": stats.net_sigma / epsilon,
                })
    return rows


def _roi_efficiency(eff, centroid_ch, koeff):
    """The efficiency an ROI's net area is divided by for "Net/ε": the
    spectrum's scalar, or in curve mode ``eps`` at the centroid energy — the
    centroid channel mapped with the plot's calibration (``koeff``), so it
    is the energy the plot shows there. Outside the curve's validity range
    the neutral 1.0, exactly as the plot leaves those channels."""
    if eff.curve is None:
        return eff.scalar
    value = _usable_curve_value(eff.curve.eval(channel_to_kev(centroid_ch, koeff)))
    return 1.0 if value is None else value


def spectrum_view(state, path=None):
    """Counts + carry-over calibration of one enabled file, for the preview's
    Maestro-style marker readout. ``path`` selects the file; None (or a path
    that is not an enabled file) falls back to the first enabled file.

    The koeff carry-over walks the enabled files in plot order exactly like
    :func:`roi_analysis` / ``_make_plotlines``, so the marker's channel<->keV
    mapping matches the plotted x positions; ``calibrated`` likewise mirrors
    :func:`roi_analysis` (True once some file up the list provided real
    coefficients — before that the identity koeff merely echoes channels).

    Returns None when no file is enabled or the requested file cannot be
    parsed. Keys: ``path``, ``counts`` (floats, channel 0..N), ``koeff``
    (float triple), ``calibrated``, ``livetime`` (float or None) and
    ``cal_override`` (True when THIS file's coefficients come from a stored
    calibration override — for the UI's "cal override active" hint).
    """
    filenames = state.enabled_filenames()
    if not filenames:
        return None
    if path is None or path not in filenames:
        path = filenames[0]
    koeff = ("0", "1", "0")
    calibrated = False
    for filenm in filenames:
        spe = _parse_spe(filenm)
        if spe is None:
            if filenm == path:
                return None
            continue
        override = _cal_override(state, filenm)
        koeff = _resolve_koeff_for(state, filenm, spe, koeff)
        calibrated = (calibrated or _has_calibration(spe)
                      or override is not None)
        if filenm == path:
            try:
                livetime = float(spe[2].split()[0])
            except Exception:
                livetime = None
            return {
                "path": filenm,
                "counts": [float(c) for c in spe[9]],
                "koeff": tuple(float(k) for k in koeff),
                "calibrated": calibrated,
                "livetime": livetime,
                "cal_override": override is not None,
            }
    return None


def detect_peaks(state, path=None, fwhm=4.0, threshold=3.0):
    """Channel positions of peaks in the reference spectrum (``path`` or the
    first enabled file) via :func:`plotspe.core.peaks.find_peaks`. []"" if
    nothing is enabled."""
    from plotspe.core.peaks import find_peaks
    view = spectrum_view(state, path)
    if view is None:
        return []
    return find_peaks(view["counts"], fwhm=fwhm, threshold=threshold)


def detect_peak_rois(state, path=None, fwhm=4.0, threshold=3.0):
    """The ROIs "Find peaks" adds for the reference spectrum: one
    ``(lo, hi)`` per found peak, centre +- 5 channels cut at the spectrum's
    ends — the SAME :func:`plotspe.core.auto_outputs.peak_roi` the automation
    ("Auto find peaks") writes (A037 Punkt 7: before, the window added
    ``pc - 5 .. pc + 5`` uncut). [] when nothing is enabled or no peak is
    found."""
    from plotspe.core.auto_outputs import peak_roi
    view = spectrum_view(state, path)
    if view is None:
        return []
    n = len(view["counts"])
    return [peak_roi(channel, n) for channel in
            detect_peaks(state, path=path, fwhm=fwhm, threshold=threshold)]


def fit_peaks_region(state, lo, hi, peak_channels=None, bg_degree=1, path=None):
    """Fit Gaussians on a polynomial background to ``[lo, hi]`` of the reference
    spectrum. ``peak_channels`` gives the centroid guesses; None auto-detects
    them with :func:`plotspe.core.peaks.find_peaks` inside the window (falling
    back to the window centre). Returns a dict with the ``result``
    (:class:`plotspe.core.peaks.PeakFitResult`), the ``koeff`` (for keV),
    ``livetime`` (for rates), ``calibrated``, the ``counts`` window and the
    fitted spectrum's ``path`` (A008: the decay correction), or None
    when nothing is enabled. Fit failures propagate as
    :class:`plotspe.core.peaks.PeakFitError`."""
    from plotspe.core.peaks import find_peaks, fit_gaussians
    view = spectrum_view(state, path)
    if view is None:
        return None
    counts = view["counts"]
    lo = max(0, int(lo))
    hi = min(len(counts) - 1, int(hi))
    if peak_channels is None:
        found = [p for p in find_peaks(counts) if lo <= p <= hi]
        peak_channels = found or [(lo + hi) // 2]
    result = fit_gaussians(counts, lo, hi, peak_channels, bg_degree=bg_degree)
    return {
        "result": result,
        "koeff": view["koeff"],
        "livetime": view["livetime"],
        "calibrated": view["calibrated"],
        "counts": counts[lo:hi + 1],
        "lo": lo, "hi": hi,
        "path": view["path"],
    }


def has_energy_calibration(state, path):
    """Whether spectrum *path* has a REAL energy calibration (A026)
    — what writing a peak energy into the shared nuclide database and
    proposing nuclides need: a stored calibration override, else for a
    ``.chn`` the trailer's calibration (an uncalibrated ``.chn`` is shown with
    E = channel, :func:`plotspe.core.chn.chn_to_spe_lines`, but that is no
    calibration — told by the reader's marker ``energy_calibration is None``,
    not by comparing coefficients), else what the ROI analysis calls
    calibrated (the file's own coefficients or ones carried over from an
    earlier file)."""
    if _cal_override(state, path) is not None:
        return True
    if filetypes.is_chn(path):
        return bool(chn.has_energy_calibration(path))
    view = spectrum_view(state, path)
    return bool(view is not None and view["calibrated"])


def roi_peak_energy(state, row):
    """Energy ± σ (keV) of the peak in one :func:`roi_analysis` row — what
    "Add peak to nuclide…" proposes (A026): a Gaussian fit of the ROI (one
    peak at the ROI centroid, linear background) that converged with its
    centroid inside the ROI gives centroid ± its fit σ, converted with the
    spectrum's calibration (σ by the slope dE/dch at the centroid);
    otherwise the ROI centroid with σ None. A dict ``energy_kev``,
    ``sigma_kev``, ``source`` ("Gaussian fit" / "ROI centroid") — None when
    the spectrum has no real energy calibration (:func:`has_energy_calibration`:
    an energy in channels, e.g. of an uncalibrated ``.chn``, would be
    meaningless in the nuclide database)."""
    from plotspe.core.peaks import PeakFitError
    if row.get("centroid_kev") is None:
        return None
    view = spectrum_view(state, row["path"])
    if (view is None or not view["calibrated"]
            or not has_energy_calibration(state, row["path"])):
        return None
    lo, hi = int(row["lo"]), int(row["hi"])
    try:
        fit = fit_peaks_region(state, lo, hi,
                               peak_channels=[int(round(row["centroid_ch"]))],
                               path=row["path"])
    except (PeakFitError, ValueError, ArithmeticError):
        fit = None
    if fit is not None and fit["result"].converged and fit["result"].peaks:
        peak = fit["result"].peaks[0]
        if (lo <= peak.centroid <= hi and math.isfinite(peak.centroid_sigma)
                and peak.centroid_sigma > 0):
            _k0, k1, k2 = (float(k) for k in fit["koeff"])
            slope = k1 + 2.0 * k2 * peak.centroid
            return {"energy_kev": channel_to_kev(peak.centroid, fit["koeff"]),
                    "sigma_kev": abs(slope) * peak.centroid_sigma,
                    "source": "Gaussian fit"}
    return {"energy_kev": float(row["centroid_kev"]), "sigma_kev": None,
            "source": "ROI centroid"}


# --------------------------------------------------------------------------- #
# Decay correction (A008): count rate / activity at any time
# --------------------------------------------------------------------------- #
#: ``stamp`` for :func:`decay_times`: compute WITHOUT a start (the user
#: has to enter one) — not even ``$DATE_MEA``.
NO_TIMESTAMP = object()


def decay_times(state, path, stamp=_MISSING, stamp_is_end=False):
    """:class:`plotspe.core.decay.MeasurementTimes` of the spectrum *path*:
    live/real time from the file; the start from the user's timestamp —
    *stamp* when given (a datetime or None for "use the file"), else the one
    stored for the spectrum (``state.measurement_times``) — and without one
    from ``$DATE_MEA``. A ``.chn`` reads like its ``.spe`` (an unreadable
    date there is an empty ``$DATE_MEA``: ``start`` None, ``problem`` says
    the user has to enter one)."""
    spe = _parsed(path)
    if stamp is NO_TIMESTAMP:
        times = decay.spectrum_times(spe)
        return decay.MeasurementTimes(None, times.live_time, times.real_time,
                                      None, Msg("msg.core.no_timestamp"))
    if stamp is _MISSING:
        entry = state.measurement_time_for(path) or {}
        stamp = None
        if entry.get("stamp"):
            try:
                stamp = decay.parse_timestamp(entry["stamp"])
            except decay.DecayError:
                stamp = None
        stamp_is_end = bool(entry.get("is_end"))
    return decay.spectrum_times(spe, stamp, stamp_is_end)


def efficiency_at(state, path, energy_kev):
    """``(eps, sigma, text)``: the efficiency an activity of the spectrum
    *path* is computed with — its own efficiency (A004) at the LINE energy
    *energy_kev* in curve mode (own curve, else the shared one), the scalar
    otherwise. ``eps`` None means unknown: scalar 1 (or an unusable divisor,
    which counts as 1) without a curve, a curve that does not cover the
    energy, or curve mode without an energy. *text* says which."""
    row = _rows_for(state, [path])[0]
    eff = resolve_efficiency(state, row)
    if eff.curve is not None:
        if eff.source == "preset":
            which = Msg("msg.core.eff_preset_curve", name=eff.preset)
        else:
            which = Msg("msg.core.eff_own_curve" if eff.source == "own"
                        else "msg.core.eff_shared_curve")
        if energy_kev is None:
            return None, None, Msg("msg.core.eff_no_energy", which=which)
        value = _usable_curve_value(eff.curve.eval(energy_kev))
        if value is None:
            return None, None, Msg("msg.core.eff_not_covered", which=which,
                                   energy=float(energy_kev))
        return value, eff.curve.sigma(energy_kev), Msg(
            "msg.core.eff_at", which=which, energy=float(energy_kev))
    if eff.scalar == 1.0:
        why = Msg("msg.core.eff_curve_mode_no_curve" if eff.source == "missing"
                  else "msg.core.eff_scalar_one")
        return None, None, Msg("msg.core.eff_unknown", why=why)
    return eff.scalar, None, Msg("msg.core.eff_scalar", value=eff.text)


def decay_line(state, path, key, centroid_kev):
    """``(line, auto)`` of one peak area: *line* is the stored assignment
    (:class:`~plotspe.core.decay.LineData`) or else the unambiguous
    automatic one, None when neither exists; *auto* the
    :class:`~plotspe.core.nuclides.AutoAssignment` of the centroid (the
    candidates to choose from)."""
    from plotspe.core import nuclides
    auto = nuclides.assign_line(centroid_kev)
    stored = state.assignment_for(path, key)
    line = nuclides.assignment_line(stored) if stored else None
    if line is None and auto.unique is not None:
        line = nuclides.line_data(auto.unique.line)
    return line, auto


def decay_evaluate(state, path, net, net_sigma, line, target=None,
                   stamp=_MISSING, stamp_is_end=False, efficiency=None,
                   efficiency_sigma=None, centroid_kev=None):
    """Count rates and activities of one peak area of *path* (net area
    *net* ± *net_sigma*) assigned to *line* (a ``LineData``), via
    :func:`plotspe.core.decay.decay_correct`.

    Times from :func:`decay_times` (*stamp*/*stamp_is_end* as there). The
    efficiency is *efficiency* (± *efficiency_sigma*) when the user entered
    one, else :func:`efficiency_at` at the line energy (a custom line
    without energy: the *centroid_kev*). Returns a dict: ``times``,
    ``result`` (``DecayResult``), ``efficiency`` ``(eps, sigma, text)``,
    ``target`` (the target datetime used, default the start) and
    ``target_ok`` (False without a timestamp: then the target rate is the
    one at the start and must not be shown). Raises
    :class:`~plotspe.core.decay.DecayError` for unusable times or
    half-life."""
    times = decay_times(state, path, stamp, stamp_is_end)
    t_half, t_sigma = line.half_life_s()
    if efficiency is not None:
        eff = (float(efficiency), efficiency_sigma, "entered")
    else:
        energy = line.energy_kev if line.energy_kev is not None else centroid_kev
        eff = efficiency_at(state, path, energy)
    target_ok = times.start is not None
    if target is None or not target_ok:
        offset = 0.0
        target = times.start if target is None else target
    else:
        offset = decay.seconds_between(times.start, target)
    result = decay.decay_correct(
        net, net_sigma, times.live_time, times.real_time, t_half, t_sigma,
        offset, eff[0], eff[1], line.p_gamma, line.p_gamma_sigma)
    return {"times": times, "result": result, "efficiency": eff,
            "target": target, "target_ok": target_ok}


def _dead_percent(live, real, ndigits):
    """Dead time in percent of the real time, rounded — None for a real time
    of 0 (a measurement that never ran; "0 0" in ``$MEAS_TIM``). Never
    below 0: a live time longer than the real time shows 0 (A051)."""
    real = float(real)
    if real == 0:
        return None
    if float(live) > real:
        return 0.0
    return round(100 * (real - float(live)) / real, ndigits)


def _dead_text(live, real):
    dead = _dead_percent(live, real, 3)
    return "n/a" if dead is None else str(dead)


def _header_value(head, marker):
    """The line after the first header line (``spe[10]``, stripped lines)
    that starts with *marker* — ``""`` when the marker is the last line or
    the next line is a marker itself (an empty value; A010),
    None when there is no such marker."""
    for i, line in enumerate(head):
        if line.startswith(marker):
            value = head[i + 1] if i + 1 < len(head) else ""
            return "" if value.startswith("$") else value
    return None


def _date_and_times(parsed):
    """``(date, times)`` of a parsed spectrum for "Show metadata": the lines
    after the markers ``$DATE_MEA:`` and ``$MEAS_TIM:`` — wherever they are,
    not at fixed line numbers (A010 punkt 2: those held only for exactly
    three ``$SPEC_REM`` lines). For a Maestro standard file these are the
    same lines as before (``parsed[10][7]`` / ``[9]``). No date gives ``""``;
    no live and real time raises a ValueError that names the file."""
    head = parsed[10]
    date = _header_value(head, "$DATE_MEA") or ""
    times = _header_value(head, "$MEAS_TIM") or parsed[2] or ""
    if len(times.split()) < 2:
        raise ValueError(Msg("msg.core.no_meas_tim",
                             name=os.path.basename(str(parsed[0]))))
    return date, times


def metadata(state):
    """Mirror of ``show_meta_data``'s computation. Builds the combined report
    string, the per-file info strings, and the summary numbers, then returns
    them plus the unique output name. Does NOT show dialogs or write the file.

    Date and live/real time come from the lines after ``$DATE_MEA:`` and
    ``$MEAS_TIM:`` (:func:`_date_and_times`), so a header with more or fewer
    ``$SPEC_REM`` lines shows the right values."""
    flnmlst = state.enabled_filenames()
    combined_string = ""
    roilist = []
    per_file_info = []
    countlist, fulllive, fullreal, deadtimep = [], [], [], []
    deadtime = 0
    prefixes = ["SPEC_ID: ", " PRESETS: ", "", " ENER_FIT: "]

    # each file read once, its lines go to all four readers (A011 punkt 9 —
    # before find_roi, parse_file, parse_text_file and parse_meta each read it)
    texts = [read_text_lines_or_none(filen) for filen in flnmlst]
    for filen, lines in zip(flnmlst, texts):
        roilist.append(parse_and_merge_intervals(find_roi(filen, lines)))

    for filen, lines, rois in zip(flnmlst, texts, roilist):
        parsed = _parsed(filen, lines)
        date, times = _date_and_times(parsed)
        live, real = times.split()[0], times.split()[1]
        allc = int(round(sum(float(n) for n in parsed[9])))
        text_info = parse_text_file(filen, lines)
        meta_info = process_nested_list(parse_meta(filen, lines), prefixes).replace("Live Time", "Live Time ")
        combined_string += "Name: " + str(parsed[1]) + "\n"
        combined_string += get_file_metadata_string(filen)
        combined_string += "\nchannels: " + str(len(parsed[9]))
        combined_string += "\nall counts: " + str(allc)
        offset = chn.offset_note(filen)      # only a .chn with an offset
        # a text spectrum (A045): no calibration, no times, decimals
        offset = "\n".join([offset] if offset else []
                            + [shown(n) for n in textspec.notes(filen)])
        if offset:
            combined_string += "\n" + offset
        combined_string += "\nDATE_MEAS: " + date + "\n"
        combined_string += text_info + " \nROIS: "
        # each file its OWN ROIs (A012: since the original every block showed
        # the first file's, roilist[0])
        for ele in rois:
            combined_string += str(ele) + " "
        combined_string += "\n"
        combined_string += meta_info
        combined_string += "\nMEAS_TIM:live:" + live
        live_s, real_s = seconds(live), seconds(real)
        # shown never below 0 (A051), with a note; the sums keep the times
        dead_value, longer = dead_time(live_s, real_s)
        dead_s = format_seconds(dead_value)
        if longer:
            longer = shown(live_exceeds_real_note(
                os.path.basename(str(filen)), live_s, real_s))
        fulllive.append(live_s)
        combined_string += " real:"
        fullreal.append(real_s)
        combined_string += real
        combined_string += "\ndead:" + dead_s
        combined_string += " average-dead%:" + _dead_text(live, real)
        if longer:
            combined_string += "\n" + longer
        combined_string += "\n\n"

        info = "Name: " + str(parsed[1]) + " \n"
        info += get_file_metadata_string(filen)
        info += " channels: " + str(len(parsed[9]))
        info += " all counts: " + str(allc)
        if offset:
            info += " " + offset
        countlist.append(allc)
        info += " DATE_MEAS: " + date + " "
        info += text_info + "  ROIS: "
        for ele in rois:
            info += str(ele) + ", "
        info += meta_info
        info += " MEAS_TIM:live:" + live
        info += " real:" + real
        info += " dead: " + dead_s
        deadtime += dead_value
        info += " average-dead%: " + _dead_text(live, real)
        if longer:
            info += " " + longer
        dead = _dead_percent(live, real, 4)
        if dead is not None:
            deadtimep.append(dead)
        per_file_info.append(info)

    output_name = ensure_unique_filename(state.get("outputname") + ".txt")
    deadtimep_avg = sum(deadtimep) / len(deadtimep) if deadtimep else 0
    allcounts = sum(countlist)
    return {
        "combined_string": combined_string,
        "per_file_info": per_file_info,
        "allcounts": allcounts,
        "sum_live": sum(fulllive),
        "sum_real": sum(fullreal),
        "deadtime": deadtime,
        "deadtimep_avg": deadtimep_avg,
        "output_name": output_name,
    }


def write_metadata_file(report):
    """Write a metadata report produced by :func:`metadata` to its output file —
    same layout as the tkinter ``show_meta_data`` file writer. A failed
    write raises ``fsutil.OutputError`` naming the absolute path (A010)."""
    text = "".join([
        "\n",
        report["combined_string"].strip(),
        "\nAll counts together:\n" + str(report["allcounts"]),
        "\nSummed up livetime:\n" + format_seconds(report["sum_live"]),
        "\nSummed up realtime:\n" + format_seconds(report["sum_real"]),
        "\nOverall deadtime:\n" + format_seconds(report["deadtime"]),
        "\nAverage overall deadtime %:" + str(report["deadtimep_avg"]),
    ])
    write_text_output(report["output_name"], text, encoding="utf-8")
