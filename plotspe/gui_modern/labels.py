"""Visible texts of the menu bar, the preview toolbar and the main-window
buttons (A027), kept in one place.

Why here: the words are part of the user interface's design — one term per
meaning (Plot = the graphic, *Show plot* = interactive window, *Save plot…*
= a graphics file, *Export data* = numbers/spectra in other formats,
*Spectra* menu = arithmetic and conversion). Keeping them together makes the
terms easy to keep consistent.

Since A039 the texts themselves live in the catalogue
(:mod:`plotspe.i18n`, ``plotspe/lang/en.py`` and ``de.py``). Each dict-like
section here maps its stable keys to the catalogue key *prefix + key* and
gives the text in the **current** language at the moment it is read —
``labels.ACTIONS["quit"]`` is "Quit" or "Beenden". So the callers keep
reading ``labels.X[key]`` as before; a text that is filled with ``%`` keeps
its ``%s`` in both languages.

Keys of :data:`ACTIONS` are stable identifiers the tests use
(``tests/test_ui_layout_a027.py``); the texts may change.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from plotspe.i18n import tr


class Texts(Mapping):
    """A section of texts: *key* -> ``tr(prefix + key)``, read anew on every
    access (so a language switch needs no reload). Iterates its keys in the
    order given — the menu order of :data:`MENUS`, for instance."""

    def __init__(self, prefix: str, keys):
        self.prefix = prefix
        self._keys = tuple(keys)
        self._known = frozenset(self._keys)

    def __getitem__(self, key):
        if key not in self._known:
            raise KeyError(key)
        return tr(self.prefix + key)

    def __iter__(self):
        return iter(self._keys)

    def __len__(self):
        return len(self._keys)

    def catalog_keys(self):
        """The catalogue keys of this section (for the tests)."""
        return [self.prefix + key for key in self._keys]

    def __repr__(self):
        return "Texts(%r, %d keys)" % (self.prefix, len(self._keys))


class TextList(Sequence):
    """A fixed list of catalogue keys read as their texts in the current
    language — for column headers and the like that were plain lists of
    words before A039 (``app._ROI_COLS``)."""

    def __init__(self, keys):
        self._keys = tuple(keys)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [tr(key) for key in self._keys[index]]
        return tr(self._keys[index])

    def __len__(self):
        return len(self._keys)

    def catalog_keys(self):
        return list(self._keys)


#: top-level menus in workflow order: load -> look -> evaluate -> output
MENUS = Texts("menu.", ("file", "spectra", "analysis", "output", "view",
                        "settings", "help"))

#: submenus (their titles also appear as entries of the parent menu);
#: "language": View > Language (A039)
SUBMENUS = Texts("menu.", ("recent", "configuration", "export_data",
                           "language"))

#: every menu action: key -> visible text
ACTIONS = Texts("action.", (
    # File
    "add_spectra", "open_session", "save_session", "load_config",
    "save_config_as", "save_default", "quit",
    # Spectra (arithmetic, conversion, metadata)
    "add", "subtract", "add_aligned", "subtract_aligned", "rebin",
    "convert_chn", "convert_spe", "metadata",
    # Analysis
    "apply_rois_all", "clear_rois", "clear_rois_all", "fit_peak",
    "find_peaks", "decay", "energy_cal", "efficiency", "nuclide_library",
    "batch_eval",
    # Output
    "show_plot", "save_plot", "export_csv", "export_xlsx", "export_hdtv",
    "roi_report", "save_gp",
    # View (lang_*: View > Language, A039 — each language named in its
    # own words, the same in every language)
    "dark_theme", "light_theme", "system_theme", "refresh_preview", "auto_refresh",
    "fullscreen", "lang_en", "lang_de",
    # Settings
    "plot_settings", "automation",
    # Help (A042: the quick guide, F1, and the HTML handbook)
    "quick_guide", "documentation", "about",
))

#: tooltips of the menu entries that need one (what exactly is saved where)
TIPS = Texts("tip.", (
    "add_spectra", "open_session", "save_session", "load_config",
    "save_config_as", "save_default", "show_plot", "save_plot", "save_gp",
    "export_data", "plot_settings", "nuclide_library", "automation",
    "batch_eval",
))

#: status texts of the main window (A027); "engine_style": the matplotlib
#: engine with its style (A028): "matplotlib (modern style)";
#: "engine_stand_in": matplotlib drawing for a missing gnuplot (A057)
STATUS = Texts("status.", ("automation", "preview", "engine",
                           "engine_style", "engine_stand_in"))

#: the style of the matplotlib engine in Plot settings > Engine (A028)
MPL_STYLE = Texts("dialog.mpl_style.", ("group", "label", "gnuplot",
                                        "modern", "tip", "hint"))

#: preview toolbar and other main-window buttons
BUTTONS = Texts("main.button.", ("refresh", "auto_refresh", "show_plot",
                                 "save_plot", "export", "plot_settings"))

#: the spectrum table: the per-spectrum "ROI" switch and its context menu
#: (A030)
TABLE = Texts("main.table.", (
    "roi_header", "roi_header_tip", "roi_tip", "show_all_rois",
    "show_all_rois_tip", "hide_all_rois", "hide_all_rois_tip",
    "roi_hidden_note",
))

#: nuclide library, possible nuclides of a peak, own entries of the shared
#: NucDB user database (A026)
NUCLIDES = Texts("nuclides.", (
    "possible", "possible_tip", "add_peak", "add_peak_tip", "add_peak_title",
    # the ROI panel's button (short: the panel's tool row sets the right
    # side's minimum width)
    "add_peak_short", "add_peak_ok", "nuclide", "nuclide_tip", "energy",
    "energy_sigma", "intensity", "intensity_placeholder", "intensity_tip",
    "note", "from_fit", "from_centroid", "shared", "no_intensity",
    "no_calibration",
    # the ROI card of a spectrum without a real energy calibration (A026:
    # an uncalibrated .chn is shown with E = channel)
    "uncalibrated", "uncalibrated_tip", "no_roi", "unknown_nuclide",
    "bad_number", "confirm_title", "confirm_add", "confirm_remove",
    "confirm_half_life", "added", "decay_hidden", "not_written",
    # the library dialog
    "library_title", "search", "search_placeholder", "available", "library",
    "add", "remove", "reset", "reset_tip", "library_empty", "own_entry",
    "own_half_life", "not_in_db", "details", "chain", "no_chain", "lines",
    "own_lines", "own_line_no_intensity", "remove_line",
    "own_half_life_label", "own_half_life_placeholder", "save_half_life",
    "half_life_stored", "line_removed", "count",
))

#: Analysis > Batch evaluation… (A024, plotspe/gui_modern/batch_eval_ui.py)
BATCH_EVAL = Texts("dialog.batch_eval.", (
    "title", "intro", "mode", "mode_peaks", "mode_peaks_tip", "mode_rois",
    "mode_rois_tip", "targets", "energy", "row_tolerance",
    "row_tolerance_tip", "add", "remove", "parameters", "tolerance",
    "tolerance_tip", "fwhm", "fwhm_tip", "threshold", "threshold_tip",
    "width", "width_tip", "format", "format_txt", "format_xlsx", "evaluate",
    "evaluate_tip", "close", "spectra", "no_spectra", "save_title",
    "filter_txt", "filter_xlsx", "bad_number", "bad_energy", "progress",
    "result", "done", "preview",
))

#: "Automation at start…" (A027; A031: grouped modes and their parameters);
#: "group": a group heading in the mode list (not selectable)
AUTOMATION = Texts("dialog.automation.", (
    "group", "parameters", "parameters_tip", "rebin_factor",
    "rebin_factor_tip", "rebin_factor_placeholder", "peak_threshold",
    "peak_threshold_tip", "peak_threshold_placeholder", "peak_fwhm",
    "peak_fwhm_tip", "peak_fwhm_placeholder", "decay_target",
    "decay_target_tip", "decay_target_placeholder", "required", "not_saved",
))

#: every section, for the catalogue tests (tests/test_i18n_a039.py)
SECTIONS = (MENUS, SUBMENUS, ACTIONS, TIPS, STATUS, MPL_STYLE, BUTTONS,
            TABLE, NUCLIDES, BATCH_EVAL, AUTOMATION)


def output_name_note() -> str:
    """Where the name of the files Add up, Subtract, the ROI report and the
    metadata export (A031) write comes from — added to their "save as …?"
    question (A033 Punkt 6): its field sits in "Automation at start…" (it
    names Auto plot too), and "Save plot…" sets it to the stem of the saved
    file. In the current language, with the menu names of that language."""
    return tr("msg.output_name_note",
              menu=MENUS["settings"].replace("&", ""),
              action=ACTIONS["automation"], save_plot=ACTIONS["save_plot"])


def __getattr__(name):
    """``labels.OUTPUT_NAME_NOTE`` — a module constant before A039 — is now
    computed when read, in the current language."""
    if name == "OUTPUT_NAME_NOTE":
        return output_name_note()
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


#: words that must no longer appear anywhere in the window (A027): they
#: named the old, mixed-up places — checked by tests/test_ui_layout_a027.py
FORBIDDEN_TERMS = (
    "Batch actions",
    "Save as (no extension)",
    "Advanced settings",
    "Plot!",
    "Export .gp",
    "Output:",
)
