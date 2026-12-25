"""GUI-agnostic working state for the modern frontend.

The classic tkinter app keeps its state in two places: live tk variables for the
main window and a ``config2[0]`` dict for advanced settings. ``try_plotgo`` and
the batch closures read from *both*. This module collapses that into ONE plain
state object (:class:`GuiState`) that the modern GUI's Qt widgets bind to and the
driver reads from — exactly the "one state object both GUIs read/write" the code
map calls for.

Nothing here talks to Qt or tkinter. The state maps losslessly to/from the same
``{config1, config2}`` JSON the tkinter GUI uses, via :meth:`GuiState.from_config`
and :meth:`GuiState.to_config`, so ``plotConfig.json`` is fully shared.
"""

from __future__ import annotations

import copy
import os
from dataclasses import dataclass, field, replace

from plotspe.core.configfile import (
    CONVERT_MODE, automation_mode_of, show_roi_of, y_axis_of)
from plotspe.core.units import unit
from plotspe.i18n import Msg, tr

# Line-style label -> gnuplot dashtype token, matching the tkinter combobox and
# the dashtype mapping inside make_plotlines() in plotSPE.py.
LINE_STYLES = ["line", "dashed", "dotted", "dashdotted", "dotdotdashed"]

PLOT_STYLES = ["Standard", "Standard filled", "Steps", "Filled steps",
               "Impulses", "Surprise"]

PLOT_WAYS = ["Single plot energy", "Single plot channels",
             "Multiple plots energy", "Multiple plots channels"]

# The plot-way choice, split into two clearer selectors in the UI (single vs.
# multiple, and the x axis) — they recombine into the PLOT_WAYS string above,
# which the core still expects unchanged.
PLOT_MODES = ["Single plot", "Multiple plots"]
PLOT_AXES = ["Energy", "Channels"]

OUTPUT_TARGETS = ["interactive window", "pdf", "png", "pgf"]

# Plotting engines. gnuplot is the default and the main functional focus;
# matplotlib is the alternative engine, added mainly to export .pgf for direct
# embedding in LaTeX documents (it also renders pdf/png/interactive).
PLOT_ENGINES = ["gnuplot", "matplotlib"]

# The 17 key-placement options, in the exact order of the tkinter combobox.
KEY_PLACEMENTS = [
    "top left in", "top right in", "top center in", "top center in horiz",
    "bottom left in", "bottom right in", "left in", "right in", "center in",
    "top left out", "top center out", "top center out horiz",
    "bottom left out", "bottom right out", "bottom center out",
    "outside left", "outside right",
]

#: the batch evaluation (A024) as automation: one result file for all
#: spectra of the run, settings from the config key "batch_eval"
PEAK_EVAL_MODE = "Auto peak evaluation"
ROI_EVAL_MODE = "Auto ROI evaluation"

#: A031: the actions that were only in the window, with their parameters
#: from the config (plotspe.core.auto_outputs)
REBIN_MODE = "Auto rebin"
APPLY_CAL_MODE = "Auto apply energy calibration"
FIND_PEAKS_MODE = "Auto find peaks"
DECAY_MODE = "Auto decay correction"

NO_AUTOMATION = "No automation"

#: The automation modes by what they do (A031: shown so grouped in
#: "Automation at start…"). Configs store the mode's NAME, never its
#: position, so a mode stands in its group; old names of a config run as
#: their new one (configfile.LEGACY_AUTOMATION_MODES: "Auto chn-to-spe"/
#: "Auto spe-to-chn" -> "Auto spe/chn convert", A024).
AUTOMATION_GROUPS = [
    ("Plot", ["Auto plot", "Auto gp-export"]),
    ("Combine spectra", [
        "Auto add", "Auto subtract (>= 0)", "Auto subtract (neg. allowed)",
        # A021 Punkt 2: the energy-aligned Add/Subtract
        "Auto add (energy-aligned)", "Auto subtract (energy-aligned, >= 0)",
        "Auto subtract (energy-aligned, neg. allowed)",
        REBIN_MODE]),
    ("Convert", [CONVERT_MODE, APPLY_CAL_MODE]),
    ("Evaluate", [
        "Auto ROI count", PEAK_EVAL_MODE, ROI_EVAL_MODE, FIND_PEAKS_MODE,
        DECAY_MODE]),
    ("Export", ["Auto spe-to-csv", "Auto to xlsx", "Auto to HDTV",
                "Auto metadata export"]),
]
AUTOMATION_MODES = [NO_AUTOMATION] + [
    mode for _group, modes in AUTOMATION_GROUPS for mode in modes]

#: the config keys (config2[0], text) each mode takes its parameters from
#: — the same keys the windows store (A031)
AUTOMATION_PARAMETERS = {
    REBIN_MODE: ("rebin_factor",),
    FIND_PEAKS_MODE: ("peak_threshold", "peak_fwhm"),
    DECAY_MODE: ("decay_target",),
}

# How the automation is used, said once in the window when the user arms a
# mode (A009) and kept as the tooltip of the Automation dropdown. It must
# describe what plotSPE.should_run_automation / plotspe.automation really do:
# the stored mode runs, without the window, when the program is STARTED WITH
# files; a .json among them brings its own mode; "Auto spe/chn convert"
# turns each .spe into a .chn and each .chn into a .spe, the batch
# evaluation writes one result file (both also take a folder, A022/A024).
#: the hint's sentence on saving and the plain start (catalogue key)
_AUTOMATION_SAVE_AND_PLAIN_START = "dialog.automation.hint_save"


#: what the modes of A031 do with the dropped files (their hint; catalogue
#: keys — the texts follow the language, A040)
_MODE_WRITES = {
    REBIN_MODE: "dialog.automation.writes_rebin",
    APPLY_CAL_MODE: "dialog.automation.writes_apply_cal",
    FIND_PEAKS_MODE: "dialog.automation.writes_find_peaks",
    DECAY_MODE: "dialog.automation.writes_decay",
}


def automation_hint(mode: str) -> str:
    """The short note shown when the user arms the automation *mode* (and the
    dropdown's tooltip): how to use it. ``"No automation"`` (or an unknown
    name) gives the general explanation; an old mode name explains the mode
    it runs as. In the current language (the mode's name stays as it is:
    the name the configuration stores)."""
    mode = automation_mode_of(mode)
    plain_start = tr(_AUTOMATION_SAVE_AND_PLAIN_START)
    if mode == CONVERT_MODE:
        return tr("dialog.automation.hint_convert") % (mode, plain_start)
    if mode in _MODE_WRITES:
        return tr("dialog.automation.hint_writes") % (
            mode, tr(_MODE_WRITES[mode]), plain_start)
    if mode in (PEAK_EVAL_MODE, ROI_EVAL_MODE):
        what = tr("dialog.automation.eval_targets"
                  if mode == PEAK_EVAL_MODE else "dialog.automation.eval_rois")
        return tr("dialog.automation.hint_eval") % (mode, what, plain_start)
    if mode in AUTOMATION_MODES and mode != NO_AUTOMATION:
        return tr("dialog.automation.hint_mode") % (mode, plain_start)
    return tr("dialog.automation.hint_none")

#: the units of the second x axis whose list name has words (core/units.py
#: names them in English: the names of the plot labels); the others (keV,
#: MeV, J …) are shown as they are
UNIT_NAME_KEYS = {
    "channels": "dialog.plot_settings.unit_channels",
    "EHz": "dialog.plot_settings.unit_ehz",
    "cm-1": "dialog.plot_settings.unit_cm1",
    "nm": "dialog.plot_settings.unit_nm",
    "pm": "dialog.plot_settings.unit_pm",
    "angstrom": "dialog.plot_settings.unit_angstrom",
}


def unit_name(key):
    """The name of a unit of the second x axis in the current language."""
    name_key = UNIT_NAME_KEYS.get(key)
    return tr(name_key) if name_key else unit(key).name


# Default colours for newly added rows (matplotlib "tab10"): mutually
# distinguishable and readable both on the white export plots and on the dark
# inline preview. Stored in the same lowercase-hex format ``button_color``
# uses in config1, which gnuplot consumes verbatim via ``linecolor rgb``.
DEFAULT_ROW_COLORS = [
    "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
    "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf",
]


def normalize_spectrum_path(path: str) -> str:
    """The spelling a spectrum path gets when it enters the spectrum list.

    ``os.path.normpath``: one separator style per platform (Qt's drag&drop
    and file dialogs hand out ``C:/…`` on Windows, ``abspath``/typing give
    ``C:\\…``) and no ``.``/``..``/doubled separators. A path that is already
    normal — every ordinary POSIX path — comes back unchanged; an empty or
    blank entry stays as it is (normpath would turn it into ``.``)."""
    path = path or ""
    if not path.strip():
        return path
    return os.path.normpath(path)


def user_roi_key(path: str) -> str:
    """Canonical per-file key for user ROIs: the absolute path, case-folded
    per platform rules (``normcase`` — a no-op on POSIX), so the same
    spectrum addressed via different relative paths or, on Windows, spelled
    in a different case shares one ROI list. The energy-calibration
    overrides (:attr:`GuiState.energy_cal`) use the same key for the same
    reason."""
    return os.path.normcase(os.path.abspath(path))


def normalize_user_rois(intervals) -> list:
    """Canonical form of a list of user-ROI ``(lo, hi)`` channel intervals:
    ints, ``lo <= hi``, sorted, disjoint.

    The merge rule is the one of ``plotspe.core.roi.merge_intervals`` /
    ``parse_and_merge_intervals`` (overlapping intervals unite, including a
    shared endpoint), extended by one channel: user ROIs are Maestro-style
    channel BIT sets and the inclusive runs ``[2, 4]`` and ``[5, 6]``
    describe the contiguous bit run 2..6, so adjacent intervals coalesce
    too. Core code is only read, never modified.
    """
    ivs = sorted((int(min(a, b)), int(max(a, b))) for a, b in intervals)
    merged: list = []
    for lo, hi in ivs:
        if merged and lo <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return merged


def subtract_user_roi_channels(intervals, lo, hi) -> list:
    """Remove the channel range ``lo..hi`` (inclusive) from a normalized
    interval list — the UnMark operation. Intervals overlapping the range
    are trimmed or split; everything else passes through unchanged."""
    lo, hi = int(min(lo, hi)), int(max(lo, hi))
    out: list = []
    for a, b in intervals:
        if b < lo or a > hi:
            out.append((a, b))
            continue
        if a < lo:
            out.append((a, lo - 1))
        if b > hi:
            out.append((hi + 1, b))
    return out


# Efficiency modes of a spectrum row: divide by the row's scalar, or
# channel-wise by an efficiency curve (the row's own, else the shared one).
EFFICIENCY_MODES = ("scalar", "curve")


def efficiency_mode_or_none(value):
    """``"scalar"``/``"curve"`` for a usable mode value (any letter case,
    surrounding blanks ignored), None for anything else — the caller then
    falls back to its default."""
    if isinstance(value, str):
        word = value.strip().lower()
        if word in EFFICIENCY_MODES:
            return word
    return None


def next_default_color(rows) -> str:
    """Colour for the next new row: the first palette entry no existing row
    uses yet, cycling through the palette once all entries are taken."""
    used = {r.color for r in rows}
    for color in DEFAULT_ROW_COLORS:
        if color not in used:
            return color
    return DEFAULT_ROW_COLORS[len(rows) % len(DEFAULT_ROW_COLORS)]


@dataclass
class SpectrumRow:
    """One per-spectrum row — mirrors a ``config1[i]`` entry plus modern extras.

    ``file_path`` / ``color`` / ``line_style`` / ``label`` map 1:1 to
    ``file_path`` / ``button_color`` / ``dropdown_value`` / ``small_text`` in
    ``config1``. ``enabled`` is a modern-only convenience (feature 2); disabled
    rows are simply skipped when collecting filenames, exactly as an empty path
    would be, so it never changes the goldens for all-enabled configs.

    ``efficiency`` / ``eff_mode`` (``config1`` keys ``"efficiency"`` /
    ``"eff_mode"``) are the spectrum's OWN efficiency correction (A004): the
    divisor as text (like ``eff_var``) and ``"scalar"`` or ``"curve"``. In
    curve mode the spectrum is divided channel-wise by its own curve
    (:attr:`GuiState.efficiency_curves`), else by the shared one; the driver
    resolves this in one place (``driver.resolve_efficiency``).

    ``y_axis`` (``config1`` key ``"y_axis"``, A005) is the y axis the
    spectrum is plotted on: 1 = primary (left), 2 = secondary (right, its
    range/log/ticks from the ``y2*`` settings).

    ``show_roi`` (``config1`` key ``"show_roi"``, A030) is the row's "ROI"
    switch: its ROIs are coloured in the plot only while it is on AND the
    global "Display ROI" is on. Missing in an old config = on.
    """

    file_path: str = ""
    color: str = "#0000ff"
    line_style: str = "line"
    label: str = ""
    enabled: bool = True
    efficiency: str = "1"
    eff_mode: str = "scalar"
    y_axis: int = 1
    show_roi: bool = True


@dataclass
class GuiState:
    """Whole working state: the ordered spectrum rows + the settings dict.

    ``settings`` is kept as a plain dict whose keys are exactly the ``config2[0]``
    keys, so mapping to/from JSON is a copy and the driver can pass the very same
    values the tkinter closures pass to the core functions.

    ``user_rois`` holds the after-the-fact USER ROIs (Maestro Insert/Mark):
    absolute file path -> normalized list of inclusive ``(lo, hi)`` channel
    intervals. The measurement files' own ``$ROI`` blocks are read-only; user
    ROIs live only here and in the modern store / named sessions — the field
    deliberately never flows into ``to_config``, so ``plotConfig.json`` stays
    byte-compatible with the tkinter GUI.

    ``energy_cal`` holds per-file energy-calibration OVERRIDES set through the
    Calibration dialog: absolute file path -> ``[k0, k1, k2]`` (ascending, the
    ``$ENER_FIT`` convention). The .spe files themselves are never rewritten;
    the driver gives an override precedence over the file's own coefficients.
    ``energy_cal_points`` keeps the calibration POINTS the override was fitted
    from (absolute path -> list of plain dicts with ``channel`` /
    ``channel_sigma`` / ``energy_kev`` / ``energy_sigma`` / ``label``), so the
    fit stays reproducible and editable later — channel AND energy are both
    stored raw, the cal+uncal principle of ``core.calibrate``.

    ``efficiency`` holds the SHARED efficiency settings: ``curve`` (an
    ``EffCurve.to_dict()`` payload or None — the curve every spectrum in
    curve mode uses that has no curve of its own), ``points`` (the dialog's
    support points as plain dicts, for later re-fitting) and ``mode``
    ("scalar" or "curve") — since A004 only the mode NEW spectra get (with
    ``settings["eff_var"]`` as their scalar) and the mode rows of an older
    config inherit once on loading; it no longer switches any row.
    ``preset`` (A044, optional) is a built-in curve chosen as the shared
    curve instead of the fitted one: ``{"name": key, "curve":
    EffCurve.to_dict()}`` (:mod:`plotspe.core.efficiency_presets`).

    ``efficiency_curves`` holds each spectrum's OWN curve (A004):
    ``user_roi_key(path)`` -> ``{"curve": EffCurve.to_dict() | None,
    "points": [...]}``.

    ``nuclide_assignments`` (A008) holds the nuclide line each peak is
    assigned to for the decay correction: ``user_roi_key(path)`` ->
    ``{area key: assignment}`` with the area key ``"lo-hi"`` (ROI or
    peak-fit window, ``"lo-hi#k"`` for the k-th peak of a multi-peak fit,
    ``core.decay.area_key``) and the assignment in the shapes of
    ``core.decay.clean_assignment``. ``measurement_times`` holds the user's
    timestamp per spectrum (it takes precedence over ``$DATE_MEA``):
    ``user_roi_key(path)`` -> ``{"stamp": ISO|None, "is_end": bool,
    "target": ISO|None}``.

    Like ``user_rois``, all of these live only in the modern store / named
    sessions and never flow into ``to_config``. So does ``batch_eval``
    (A024), the settings of the batch evaluation.
    """

    rows: list[SpectrumRow] = field(default_factory=list)
    settings: dict = field(default_factory=dict)
    user_rois: dict = field(default_factory=dict)
    energy_cal: dict = field(default_factory=dict)
    energy_cal_points: dict = field(default_factory=dict)
    efficiency: dict = field(default_factory=dict)
    efficiency_curves: dict = field(default_factory=dict)
    nuclide_assignments: dict = field(default_factory=dict)
    measurement_times: dict = field(default_factory=dict)
    #: the settings of the batch evaluation (A024, config key "batch_eval":
    #: ``batch_eval.config_of``) — None while none are stored (an older
    #: config), then the defaults of A023 apply and nothing is written
    batch_eval: dict | None = None

    # -- convenience accessors ------------------------------------------------
    def enabled_filenames(self) -> list[str]:
        """Paths of enabled rows with a non-empty file path, in order.

        This is the modern analogue of ``get_filenames()``: the tkinter version
        collects every non-empty ``file_path_var``. Here we additionally skip
        rows the user unchecked (feature 2). For a config where every row is
        enabled the two are identical.
        """
        return [r.file_path for r in self.rows
                if r.enabled and r.file_path.strip()]

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value

    def copy(self) -> "GuiState":
        return GuiState(rows=[replace(r) for r in self.rows],
                        settings=dict(self.settings),
                        user_rois={k: list(v)
                                   for k, v in self.user_rois.items()},
                        energy_cal={k: list(v)
                                    for k, v in self.energy_cal.items()},
                        energy_cal_points={k: [dict(p) for p in v]
                                           for k, v in
                                           self.energy_cal_points.items()},
                        efficiency=dict(self.efficiency),
                        efficiency_curves={
                            k: {"curve": v.get("curve"),
                                "points": [dict(p) for p in
                                           v.get("points") or []]}
                            for k, v in self.efficiency_curves.items()},
                        nuclide_assignments={
                            k: {a: dict(e) for a, e in v.items()}
                            for k, v in self.nuclide_assignments.items()},
                        measurement_times={
                            k: dict(v)
                            for k, v in self.measurement_times.items()},
                        batch_eval=(copy.deepcopy(self.batch_eval)
                                    if self.batch_eval is not None else None))

    # -- user ROIs (Maestro-style, per file, outside the .spe) ----------------
    def user_rois_for(self, path) -> list:
        """Normalized ``(lo, hi)`` user-ROI intervals of one spectrum file."""
        return list(self.user_rois.get(user_roi_key(path), []))

    def set_user_rois(self, path, intervals) -> None:
        """Replace one file's user ROIs (normalizing); empty lists drop the
        file's entry entirely."""
        merged = normalize_user_rois(intervals)
        key = user_roi_key(path)
        if merged:
            self.user_rois[key] = merged
        else:
            self.user_rois.pop(key, None)

    def add_user_roi(self, path, lo, hi) -> None:
        """Mark the channels ``lo..hi`` (inclusive) as a user ROI, merging
        with any overlapping/adjacent user ROI of that file."""
        self.set_user_rois(path, self.user_rois_for(path) + [(lo, hi)])

    def remove_user_roi_channels(self, path, lo, hi) -> None:
        """UnMark the channels ``lo..hi``: trim/split user ROIs of that file;
        only user bits are touched (file ``$ROI`` blocks are never edited)."""
        self.set_user_rois(
            path, subtract_user_roi_channels(self.user_rois_for(path), lo, hi))

    def remove_user_roi(self, path, interval) -> None:
        """Delete exactly one existing user ROI ``(lo, hi)`` of ``path``
        (as returned by :meth:`user_roi_at` / :meth:`user_rois_for`)."""
        target = tuple(int(v) for v in interval)
        self.set_user_rois(path, [iv for iv in self.user_rois_for(path)
                                  if iv != target])

    def user_roi_at(self, path, ch):
        """The ``(lo, hi)`` user ROI of ``path`` containing channel ``ch``,
        or None."""
        for lo, hi in self.user_rois_for(path):
            if lo <= int(ch) <= hi:
                return (lo, hi)
        return None

    def clear_user_rois(self, path) -> None:
        self.user_rois.pop(user_roi_key(path), None)

    # -- energy-calibration overrides (per file, outside the .spe) ------------
    def energy_cal_for(self, path):
        """The ``[k0, k1, k2]`` override of one spectrum file, or None."""
        coeffs = self.energy_cal.get(user_roi_key(path))
        return None if coeffs is None else [float(k) for k in coeffs]

    def set_energy_cal(self, path, coeffs) -> None:
        """Set one file's calibration override. ``coeffs`` are ascending;
        shorter fits are padded with 0.0 to the ``(k0, k1, k2)`` length the
        plot pipeline uses (the $ENER_FIT convention). A cubic (or higher)
        term other than 0 raises ``ValueError`` — it is never cut silently
        (A037 Punkt 5, :func:`plotspe.core.energy_cal.override_koeff`)."""
        from plotspe.core.energy_cal import override_koeff
        k = override_koeff(coeffs)
        if k is None:
            raise ValueError(Msg("msg.core.cal_needs_k0_k1"))
        self.energy_cal[user_roi_key(path)] = list(k)

    def remove_energy_cal(self, path) -> None:
        self.energy_cal.pop(user_roi_key(path), None)

    def cal_points_for(self, path) -> list:
        """The stored calibration points of one file (list of plain dicts)."""
        return [dict(p) for p in
                self.energy_cal_points.get(user_roi_key(path), [])]

    def set_cal_points(self, path, points) -> None:
        """Replace one file's stored calibration points (plain dicts with
        ``channel``/``channel_sigma``/``energy_kev``/``energy_sigma``/
        ``label``); an empty list drops the entry."""
        key = user_roi_key(path)
        points = [dict(p) for p in points]
        if points:
            self.energy_cal_points[key] = points
        else:
            self.energy_cal_points.pop(key, None)

    # -- efficiency: shared curve + defaults for new spectra ------------------
    def efficiency_mode(self) -> str:
        """The mode NEW spectra get: "scalar" (default) or "curve"."""
        return efficiency_mode_or_none(self.efficiency.get("mode")) or "scalar"

    def set_efficiency_mode(self, mode) -> None:
        self.efficiency["mode"] = "curve" if mode == "curve" else "scalar"

    def efficiency_curve_dict(self):
        """The SHARED curve's ``EffCurve.to_dict()`` payload, or None."""
        return self.efficiency.get("curve") or None

    def set_efficiency_curve(self, curve_dict) -> None:
        self.efficiency["curve"] = curve_dict

    def efficiency_preset(self):
        """The stored choice of a built-in curve as the SHARED curve (A044:
        ``{"name": key, "curve": EffCurve.to_dict()}``, see
        :mod:`plotspe.core.efficiency_presets`), or None: the fitted shared
        curve applies."""
        return self.efficiency.get("preset") or None

    def set_efficiency_preset(self, key) -> None:
        """Choose the built-in curve *key* as the shared curve (stored with
        its coefficients), or with None/"" the fitted one again. The fitted
        shared curve and its points stay stored either way. Raises
        :class:`~plotspe.core.efficiency.EfficiencyError` for an unknown
        key."""
        if not key:
            self.efficiency.pop("preset", None)
            return
        from plotspe.core import efficiency_presets
        self.efficiency["preset"] = efficiency_presets.selection(key)

    def new_spectrum_efficiency(self):
        """``(text, mode)`` a newly loaded spectrum gets: ``eff_var`` and the
        mode for new spectra ("Efficiency for new spectra")."""
        text = self.settings.get("eff_var", "1")
        return (text if isinstance(text, str) and text.strip() else "1",
                self.efficiency_mode())

    def apply_efficiency_to_all(self, text, mode) -> None:
        """Write one efficiency (value and mode) into every row."""
        mode = efficiency_mode_or_none(mode) or "scalar"
        for row in self.rows:
            row.efficiency = str(text)
            row.eff_mode = mode

    # -- efficiency: each spectrum's own curve --------------------------------
    def own_efficiency_curve_dict(self, path):
        """The spectrum's OWN curve payload, or None."""
        entry = self.efficiency_curves.get(user_roi_key(path))
        return (entry.get("curve") or None) if isinstance(entry, dict) else None

    def own_efficiency_points(self, path) -> list:
        entry = self.efficiency_curves.get(user_roi_key(path))
        if not isinstance(entry, dict):
            return []
        return [dict(p) for p in entry.get("points") or []]

    def set_own_efficiency_curve(self, path, curve_dict, points=()) -> None:
        """Store the spectrum's own curve (and the points it was fitted
        from)."""
        self.efficiency_curves[user_roi_key(path)] = {
            "curve": curve_dict, "points": [dict(p) for p in points]}

    def remove_own_efficiency_curve(self, path) -> None:
        self.efficiency_curves.pop(user_roi_key(path), None)

    # -- decay correction (A008): assignment per peak, timestamp per file -----
    def assignment_for(self, path, key):
        """The stored nuclide assignment of one peak area, or None."""
        entry = (self.nuclide_assignments.get(user_roi_key(path)) or {}).get(key)
        return dict(entry) if isinstance(entry, dict) else None

    def assignments_for(self, path) -> dict:
        """``{area key: assignment}`` of one spectrum."""
        return {k: dict(v) for k, v in
                (self.nuclide_assignments.get(user_roi_key(path)) or {}).items()}

    def set_assignment(self, path, key, assignment) -> None:
        """Store (or with None remove) the assignment of one peak area."""
        file_key = user_roi_key(path)
        areas = dict(self.nuclide_assignments.get(file_key) or {})
        if assignment is None:
            areas.pop(key, None)
        else:
            areas[key] = dict(assignment)
        if areas:
            self.nuclide_assignments[file_key] = areas
        else:
            self.nuclide_assignments.pop(file_key, None)

    def measurement_time_for(self, path):
        """``{"stamp", "is_end", "target"}`` the user stored for one
        spectrum, or None."""
        entry = self.measurement_times.get(user_roi_key(path))
        return dict(entry) if isinstance(entry, dict) else None

    def set_measurement_time(self, path, entry) -> None:
        """Store (or with None remove) the user's timestamp of one file."""
        if entry is None:
            self.measurement_times.pop(user_roi_key(path), None)
        else:
            self.measurement_times[user_roi_key(path)] = dict(entry)

    # -- JSON / config bridge -------------------------------------------------
    @classmethod
    def from_config(cls, config1: list, config2: list,
                    legacy_mode: str = "scalar") -> "GuiState":
        """Build state from the loaded ``{config1, config2}`` structure.

        Only rows with a non-empty ``file_path`` become visible rows in the
        modern GUI; the tkinter GUI shows a fixed ``file_count`` grid of blank
        rows, but the modern GUI adds/removes rows dynamically. Row order and all
        settings are preserved verbatim.

        A row without its own ``"efficiency"`` (a config written before A004,
        or an unusable value made ``None`` by ``configfile``) inherits
        ``eff_var`` once, and without ``"eff_mode"`` the *legacy_mode* (the
        stored global efficiency mode) — so an old config computes exactly
        as before. A row without (a usable) ``"y_axis"`` is on the primary
        y axis (A005), without (a usable) ``"show_roi"`` its ROIs are
        coloured (A030).
        """
        settings = dict(config2[0]) if config2 else {}
        legacy_text = settings.get("eff_var", "1")
        if not isinstance(legacy_text, str) or not legacy_text.strip():
            legacy_text = "1"
        legacy_mode = efficiency_mode_or_none(legacy_mode) or "scalar"
        rows: list[SpectrumRow] = []
        for entry in config1:
            path = entry.get("file_path", "") or ""
            if not path.strip():
                continue
            eff = entry.get("efficiency")
            rows.append(SpectrumRow(
                file_path=path,
                color=entry.get("button_color") or "#0000ff",
                line_style=entry.get("dropdown_value", "line") or "line",
                label=entry.get("small_text", "") or "",
                enabled=bool(entry.get("enabled", True)),
                efficiency=eff if isinstance(eff, str) and eff.strip()
                else legacy_text,
                eff_mode=(efficiency_mode_or_none(entry.get("eff_mode"))
                          or legacy_mode),
                y_axis=y_axis_of(entry.get("y_axis")),
                show_roi=show_roi_of(entry.get("show_roi")),
            ))
        return cls(rows=rows, settings=settings)

    def to_config(self, template_config1: list, template_config2: list):
        """Serialise back to ``(config1, config2)`` for ``save_config``.

        The tkinter GUI persists a fixed-length ``config1`` (one dict per input
        line). We reproduce that AND never drop rows: the length is the larger of
        the template length and our row count, so a modern session with more
        spectra than the classic ``file_count`` grid keeps every one of them
        (the classic GUI reads only its first ``file_count`` slots but the data
        is preserved). ``config2[0]`` is replaced by our settings dict (unknown
        template keys are preserved).

        Every spectrum row carries its own ``efficiency``/``eff_mode`` (A004)
        and ``y_axis`` (A005); ``"show_roi": false`` (A030) only a row whose
        ROI switch is off — missing means on, so a config whose rows all show
        their ROIs is written exactly as before. The blank padding rows do not, so an
        automation argument without a spectrum row of its own takes
        ``eff_var``, the mode for new spectra and the primary y axis.
        """
        length = max(len(template_config1), len(self.rows), 1)
        config1 = []
        for i in range(length):
            if i < len(self.rows):
                r = self.rows[i]
                entry = {
                    "file_path": r.file_path,
                    "button_color": r.color,
                    "dropdown_value": r.line_style,
                    "small_text": r.label,
                    "enabled": r.enabled,
                    "efficiency": r.efficiency,
                    "eff_mode": r.eff_mode,
                    "y_axis": y_axis_of(r.y_axis),
                }
                if r.show_roi is False:
                    # only the exception is written (A030): a config whose
                    # rows all colour their ROIs saves back as before
                    entry["show_roi"] = False
                config1.append(entry)
            else:
                config1.append({
                    "file_path": "",
                    "button_color": None,
                    "dropdown_value": "line",
                    "small_text": "",
                    "enabled": True,
                })
        base = dict(template_config2[0]) if template_config2 else {}
        base.update(self.settings)
        if "automation_var" in base:
            # an old mode name is saved as the mode it runs as (A024)
            base["automation_var"] = automation_mode_of(base["automation_var"])
        return config1, [base]
