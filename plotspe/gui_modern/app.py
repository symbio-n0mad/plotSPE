"""Modern PySide6 main window for the .spe spectrum plotter.

Ties the state, driver, plotting and widgets together into one polished window
with full feature parity to the tkinter GUI, plus the four convenience features:

  1. Live preview  — debounced auto-refresh of the inline PNG on any change.
  2. Enable/disable + drag-reorder rows (in :class:`SpectrumTable`).
  3. Recent files + save/load full sessions.
  4. Dark/Light theme toggle (default dark).

The window drives ``plotspe.gui_modern.driver`` (which drives ``plotspe.core``);
it never reimplements parsing / math / export / script generation. For the two
actions whose file writers still live in ``plotSPE`` (the .spe save layout and
the negative-clamp prompt), it imports those functions from ``plotSPE`` — nothing
in ``plotSPE`` is modified.
"""

from __future__ import annotations

import html
import math
import os
import sys
import time
import traceback
from collections.abc import Sequence

from PySide6.QtCore import (
    Qt, QTimer, QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, Signal,
    QLibraryInfo, QTranslator, QUrl,
)
from PySide6.QtGui import (
    QPixmap, QAction, QActionGroup, QColor, QDesktopServices, QFont, QIcon,
    QKeySequence, QPainter, QPalette, QPen, QPolygonF, QShortcut,
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QLineEdit, QComboBox, QPushButton, QCheckBox,
    QGroupBox, QScrollArea, QSplitter, QColorDialog, QMessageBox,
    QInputDialog, QMenu, QFileDialog, QSizePolicy, QDialog, QDialogButtonBox,
    QTextEdit, QTextBrowser, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QFrame, QAbstractSpinBox,
)

import plotSPE as _P  # for save_output_file, check_and_handle_negatives
import plotspe   # plotspe.__version__: the one version (About, plotspe --version)
from plotspe import i18n
from plotspe.i18n import tr
from plotspe.core import auto_outputs, chn, efficiency_presets, filetypes, fsutil, textspec, zoom
from plotspe.core.roi import find_roi, parse_and_merge_intervals
from plotspe.core.roi_stats import analyze_roi, channel_to_kev

from . import driver, plotting, config_bridge, labels
from .state import (
    GuiState, PLOT_STYLES, PLOT_WAYS, PLOT_MODES, PLOT_AXES,
    NO_AUTOMATION, automation_hint, automation_mode_of,
    user_roi_key,
)
from .theme import (palette, theme_qss, THEMES, is_dark, pref_of_theme,
                    theme_of_pref)
from .widgets import (SpectrumTable, PlotSettingsDialog, AutomationDialog,
                      file_dialog_options)
from .calibration_ui import EnergyCalibrationDialog, EfficiencyDialog
from .peaks_ui import PeakFitDialog
from .decay_ui import DecayDialog
from .nuclide_library_ui import AddPeakDialog, NuclideLibraryDialog
from plotspe.core import decay as _decay
from plotspe.core import nuclides as _nuclides
from plotspe.core.peaks import PeakFitError


def _error_text(exc):
    """The error box text: a file that could not be written (the text names
    the absolute path, A010 punkt 7) and spectra of different channel counts
    (punkt 5) as they are, anything else with its exception type."""
    from plotspe.core.gnuplot_backend import GnuplotDied
    from plotspe.core.spectrum_math import ChannelCountError
    if isinstance(exc, (ChannelCountError, GnuplotDied)):
        return str(exc)
    return fsutil.describe_error(exc)


def _no_latex_note(missing):
    """The status-bar note of a matplotlib plot drawn without LaTeX (A058):
    which program is missing — "latex" or "dvipng"
    (:func:`plotspe.core.plot_engine.latex_missing`)."""
    return tr({"latex": "msg.win.no_latex",
               "dvipng": "msg.win.no_dvipng"}[missing])


def _plural(n, key):
    """The ending of a counted word in the current language (A041): the
    catalogue text *key* is "one|many" (English "um|a" for spectrum/spectra,
    German "um|en")."""
    one, _sep, many = tr(key).partition("|")
    return one if n == 1 else many


def _warning_lead(warnings):
    """The warnings of a channelwise Add/Subtract (A020: different energy
    calibrations) put in front of its "save as …?" question, so they are read
    before anything is written."""
    return "".join(i18n.shown(w) + "\n\n" for w in warnings)


def _with_name_note(question):
    """A "save as …?" question of a file named after the configuration's
    output name (``outputname``), followed by where that name is set
    (A033 Punkt 6: the field sits only in "Automation at
    start…", an unexpected place for Add up/Subtract/ROI report)."""
    return question + "\n\n" + labels.OUTPUT_NAME_NOTE


def _nuclide_data_html():
    """The "About" paragraph on the nuclide data (A025, INTEGRATION 1.3/1.4):
    which database is loaded — location, data version — and the source
    credit the data's licence asks for."""
    from html import escape
    info = _nuclides.database_info()
    if info["location"]:
        where = tr("dialog.about.nucdb",
                   location=escape(info["location"]),
                   data=escape(str(info["data_version"] or "?")),
                   schema=escape(str(info["schema_version"] or "?")),
                   automatic="" if info["setting"]
                   else tr("dialog.about.nucdb_automatic"))
        if info["error"]:
            where += "<br>" + escape(i18n.shown(info["error"]))
    else:
        where = tr("dialog.about.nucdb_none",
                   error=escape(i18n.shown(info["error"] or "")))
    # the data's own credit (its licence asks for it) as NucDB words it
    return "<p>%s<br>%s</p>" % (where, escape(info["attribution"]))


def _nuclide_candidates(centroid_kev, limit=4, tolerance_kev=2.0,
                        with_source=False):
    """The "possible nuclides" of a calibrated ROI centroid (A026: NucDB's
    find_gammas over the library — decay lines, single/double escape peaks,
    special lines), at most ``limit``, as short display strings
    (e.g. "K-40 1461.00 keV · 10.70 % (Δ0.02)", example values), best match first. Empty when the
    ROI is uncalibrated or nothing matches. *with_source*: pairs ``(text,
    where the numbers come from)`` for a tooltip (A025)."""
    if centroid_kev is None:
        return []
    try:
        found = _nuclides.peak_candidates(centroid_kev, tolerance_kev, limit)
    except Exception:
        return []
    return [(c.text, _nuclides.candidate_source_text(c)) if with_source
            else c.text for c in found]


#: Shortcut of Peaks → "Activity / count rate at time…" (A008).
DECAY_SHORTCUT = "Ctrl+T"


def _docs_dir() -> str:
    """``docs/`` at the repository root — resolved relative to this file
    like the other bundled data (assets), so it is found from source and in
    the PyInstaller bundle (``sys._MEIPASS``; the spec ships the guides
    and, when built, the handbook at the same place under ``docs/``)."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    return os.path.join(root, "docs")


#: where a wheel puts the quick guides, below its installation prefix
#: (pyproject.toml, [tool.setuptools.data-files]; A051)
INSTALLED_GUIDES = ("share", "plotspe", "docs")


def _installed_guides_dir():
    """The folder of the quick guides of a pip installation (the wheel puts
    them at ``<prefix>/share/plotspe/docs``, A051), found through the
    package's metadata like its LICENSE — None when there is none."""
    try:
        from importlib import metadata
        files = metadata.distribution("plotspe").files or ()
    except Exception:  # noqa: BLE001 — not installed: nothing there
        return None
    for entry in files:
        parts = tuple(getattr(entry, "parts", ()))
        if parts[-4:] == INSTALLED_GUIDES + ("user-guide.md",):
            path = os.path.normpath(str(entry.locate()))
            if os.path.isfile(path):
                return os.path.dirname(path)
    return None


def guides_dir() -> str:
    """The folder of the quick guides: ``docs/`` beside the package
    (source tree, packaged program) — or, in a pip installation, where the
    wheel put them (:func:`_installed_guides_dir`, A051); ``docs/`` when
    neither has them."""
    docs = _docs_dir()
    if os.path.isfile(os.path.join(docs, "user-guide.md")):
        return docs
    return _installed_guides_dir() or docs


def user_guide_path(language=None) -> str:
    """The quick guide (A032; German A041) of *language* (default: the
    current one): ``user-guide.de.md`` for German, ``user-guide.md`` for
    English — and for a language without its own guide, or when that file
    is missing; in the folder :func:`guides_dir`."""
    language = language or i18n.get_language()
    folder = guides_dir()
    english = os.path.join(folder, "user-guide.md")
    if language == i18n.DEFAULT:
        return english
    own = os.path.join(folder, "user-guide.%s.md" % language)
    return own if os.path.isfile(own) else english


#: how the HTML handbook is built (A035), named where it is missing
HANDBOOK_BUILD_COMMAND = "python docs/handbuch/bauen.py"


def handbook_index_path() -> str:
    """The start page of the built HTML handbook (A035, Help →
    Documentation, A042): ``docs/handbuch/_build/html/index.html`` — the
    one place that names it (source tree and bundle alike). It exists
    only once the handbook is built (:data:`HANDBOOK_BUILD_COMMAND`)."""
    return os.path.join(_docs_dir(), "handbuch", "_build", "html",
                        "index.html")


def system_color_scheme():
    """The operating system's colour scheme as Qt reports it (A042):
    ``"dark"``, ``"light"`` or None when it does not say (Qt
    ``styleHints().colorScheme()`` is Unknown — e.g. a Linux desktop
    without the setting, or no application yet)."""
    app = QApplication.instance()
    if app is None:
        return None
    return _scheme_name(app.styleHints().colorScheme())


def _scheme_name(scheme):
    """A ``Qt.ColorScheme`` as "dark", "light" or None (Unknown)."""
    if scheme == Qt.ColorScheme.Dark:
        return "dark"
    if scheme == Qt.ColorScheme.Light:
        return "light"
    return None


def _shortcut_text(sequence):
    """A shortcut as the platform writes it ("Ctrl+T" on Windows/Linux,
    "⌘T" on macOS) — for texts; the QAction itself takes the portable
    form."""
    return QKeySequence(sequence).toString(QKeySequence.NativeText)


def _decay_area_from_roi(row):
    """The peak area the decay dialog gets for one ``driver.roi_analysis``
    row: key "lo-hi" of the analyzed channels, the ROI net area ± σ."""
    kind = tr("main.card.user_roi") if row.get("user") else "ROI"
    return {"path": row["path"], "lo": row["lo"], "hi": row["hi"],
            "key": _decay.area_key(row["lo"], row["hi"]),
            "net": row["net"], "net_sigma": row["net_sigma"],
            "centroid_kev": row["centroid_kev"], "source": "ROI statistics",
            "label": "%s %d" % (kind, row["roi_index"] + 1)}


def _decay_area_from_fit(fit, index, peak):
    """The peak area for the *index*-th (1-based) peak of a
    ``driver.fit_peaks_region`` result: key "lo-hi" of the fit window
    ("lo-hi#k" when the fit has several peaks), the Gaussian area ± σ."""
    several = len(fit["result"].peaks) > 1
    return {"path": fit["path"], "lo": fit["lo"], "hi": fit["hi"],
            "key": _decay.area_key(fit["lo"], fit["hi"], index if several else None),
            "net": peak.area, "net_sigma": peak.area_sigma,
            "centroid_kev": (channel_to_kev(peak.centroid, fit["koeff"])
                             if fit["calibrated"] else None),
            "source": "Gaussian fit",
            "label": tr("dialog.decay.fit_peak") % index}


def _energy_calibrated(win, row):
    """Whether the ROI's spectrum has a real energy calibration
    (:func:`driver.has_energy_calibration`, A026) — False when that
    cannot be told."""
    state = getattr(win, "state", None)
    if state is None:
        return False
    try:
        return driver.has_energy_calibration(state, row["path"])
    except Exception:
        return False


def _assigned_text(win, row):
    """"Tc-99m 140.51 keV" for an ROI with a stored nuclide assignment
    (A008), else empty."""
    state = getattr(win, "state", None)
    if state is None:
        return ""
    entry = state.assignment_for(row["path"], _decay.area_key(row["lo"], row["hi"]))
    line = _nuclides.assignment_line(entry) if entry else None
    if line is None:
        return ""
    energy = "" if line.energy_kev is None else " %.2f keV" % line.energy_kev
    return "%s%s%s" % (line.name, " (custom)" if not line.library else "", energy)


def _inputs_from_mime(mime, skipped=None) -> tuple:
    """``(spectra, configs)``: the local spectrum and configuration file
    paths carried by a drag's mime data, each in the order dropped. What is
    what is decided by :mod:`plotspe.core.filetypes` (any letter case).
    A folder gives its spectra (A048, like a folder among the program's
    arguments); plotSPE's own HDTV exports in it are left out and appended
    to *skipped* (``filetypes.expand_folders``), and what A051 leaves
    out (see :func:`_spectrum_inputs`) too."""
    if not mime.hasUrls():
        return [], []
    paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
    return _spectrum_inputs(paths, skipped)


def _spectrum_inputs(paths, skipped=None):
    """``(spectra, configs)`` of the paths handed to the window (a drop,
    the program's arguments): folders give their spectra without plotSPE's
    own HDTV exports (A048), a ``.chn`` beside its ``.spe`` of the same
    measurement only as that ``.spe``, and every file comes once (A051,
    as in the automation). What is left out is appended to *skipped* as
    ``(path, kind, other)`` — kind "export" (*other* = its source),
    "twin" (*other* = the ``.spe``) or "duplicate" (*other* None)."""
    exports, twins = [], []
    spectra, configs, _other = filetypes.split_inputs(filetypes.expand_folders(
        paths, filetypes.SPECTRUM, skipped=exports, twins=twins))
    duplicates = []
    spectra = filetypes.unique_paths(spectra, duplicates)
    if skipped is not None:
        skipped += [(p, "export", s) for p, s in exports]
        skipped += [(p, "twin", s) for p, s in twins]
        skipped += [(p, "duplicate", None) for p in duplicates]
    return spectra, configs


def _skipped_note(skipped):
    """The status-bar text for what a drop or the program's arguments left
    out (``[(path, kind, other)]``, :func:`_spectrum_inputs`), or None."""
    if not skipped:
        return None
    keys = (("export", "msg.win.own_exports_skipped"),
            ("twin", "msg.win.same_measurement_skipped"),
            ("duplicate", "msg.win.duplicates_skipped"))
    parts = []
    for kind, key in keys:
        names = [os.path.basename(p) for p, k, _o in skipped if k == kind]
        if names:
            shown_names = ", ".join(names[:3]) + (" …" if len(names) > 3 else "")
            parts.append(tr(key) % (len(names), shown_names))
    return " · ".join(parts) or None


def _spe_paths_from_mime(mime) -> list:
    """Local spectrum file paths carried by a drag's mime data."""
    return _inputs_from_mime(mime)[0]


def _same_file(a, b) -> bool:
    """True if both paths exist and name the same file."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False

#: the columns of the ROI analysis panel, in the current language (A039)
_ROI_COLS = labels.TextList("main.roi_col." + key for key in (
    "file", "roi", "range_ch", "range_kev", "gross", "bkg", "net", "sigma",
    "centroid_kev", "fwhm_kev", "rate", "net_eff", "net_eff_sigma"))

# Keyboard reference for the preview, shown as the fullscreen hint bar —
# (keys, action) pairs. Follow-up features with their own preview keys (the
# ROI editor's Insert/Delete/F2, for instance) append their entries here.
# The y keys act on the primary y axis (y1); the secondary axis (A005) has
# its range and log scale in Plot settings. Only while every spectrum is
# on y2 (y1 switched off, A015) do ↑↓ and Ctrl+wheel scale the y2 range max
# instead — the axis one sees (A017) — and * and / set the y2 range max and
# log scale (A018); hence "y-zoom", "log y", "auto y", not "y1".
# A039: read in the current language — a key given as "main.keys.…" is a
# word (the mouse wheel), the others are key caps and stay as they are.
class _ShortcutList(Sequence):
    """(keys, action) pairs whose texts come from the catalogue on every
    read, so the hint bar follows a language switch."""

    def __init__(self, entries):
        self._entries = tuple(entries)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(len(self)))]
        keys, action = self._entries[index]
        if keys.startswith("main.keys."):
            keys = tr(keys)
        return (keys, tr("main.keys." + action))

    def __len__(self):
        return len(self._entries)


PREVIEW_SHORTCUTS = _ShortcutList([
    ("←→", "marker"),
    ("⇧←→", "next_roi"),
    ("↑↓/F5 F6", "y_zoom"),
    ("+−/F7 F8", "x_zoom"),
    ("main.keys.wheel", "x_zoom_pointer"),
    ("main.keys.ctrl_wheel", "y_zoom"),
    ("PgUp PgDn", "pan"),
    ("⁄", "log_y"),
    ("*", "auto_y"),
    ("5", "center"),
    ("⌥F7", "full"),
    ("Ins/I", "roi_at_marker"),
    ("Del", "remove_roi"),
    ("F2", "mark_mode"),
    ("⇧drag", "mark"),
    ("F11/Esc", "exit"),
])

# Vertical full-scale limits (counts) for the halve/double keys — Maestro's
# 32 .. 2**30 range — and the narrowest horizontal zoom window in channels.
_Y_SCALE_MIN = 32
_Y_SCALE_MAX = 2 ** 30
_MIN_X_WINDOW = 8

# Held-arrow acceleration: while ←/→ auto-repeats, the marker step doubles
# every _ARROW_RAMP_EVERY repeats (1,1,1,1,1,2,2,...,4,...) up to
# _ARROW_STEP_CAP channels or an eighth of the visible window, whichever is
# smaller. A fresh press or a direction change resets the ramp.
_ARROW_STEP_CAP = 64
_ARROW_RAMP_EVERY = 5

# User-ROI insertion (Insert / I): peak search radius around the marker,
# half-width of the FWHM probe window around the found peak, the ROI width
# as a multiple of the estimated FWHM, and the fixed fallback width used
# when the probe shows no clean peak.
_ROI_INSERT_SEARCH = 5
_ROI_INSERT_PROBE = 16
_ROI_INSERT_FWHM_FACTOR = 3.0
_ROI_INSERT_FALLBACK_WIDTH = 10


def _insert_roi_interval(counts, ch):
    """User-ROI interval for an Insert at marker channel ``ch``.

    Adaptation of Maestro's "Insert ROI" (ORTEC A65 §5.2.7, A66 analog):
    Maestro sizes the inserted ROI from its internal peak model; here the
    interval is derived from the data instead. The peak is the maximum
    within ±``_ROI_INSERT_SEARCH`` channels of the marker; the FWHM is
    estimated from the background-subtracted profile of a
    ±``_ROI_INSERT_PROBE``-channel window around that peak, using the same
    linear edge-channel background convention as
    :func:`plotspe.core.roi_stats.analyze_roi`; the ROI is centred on the
    peak with a width of ≈``_ROI_INSERT_FWHM_FACTOR`` × FWHM (rounded).
    Without a clean peak (no half-maximum crossings inside the probe) a
    fixed ``_ROI_INSERT_FALLBACK_WIDTH``-channel window centred on the
    local maximum is used. Returns ``(lo, hi)`` inclusive, clamped to
    ``0 .. len(counts)-1``.
    """
    last = len(counts) - 1
    ch = max(0, min(int(ch), last))
    s_lo = max(ch - _ROI_INSERT_SEARCH, 0)
    s_hi = min(ch + _ROI_INSERT_SEARCH, last)
    peak = max(range(s_lo, s_hi + 1), key=lambda i: float(counts[i]))
    stats = analyze_roi(counts, peak - _ROI_INSERT_PROBE,
                        peak + _ROI_INSERT_PROBE)
    if stats is not None and stats.fwhm_ch:
        width = max(int(round(_ROI_INSERT_FWHM_FACTOR * stats.fwhm_ch)), 3)
    else:
        width = _ROI_INSERT_FALLBACK_WIDTH
    lo = peak - width // 2
    hi = lo + width - 1
    return max(lo, 0), min(hi, last)


def _roi_key(row):
    """Identity of one ``driver.roi_analysis`` row for highlight/popup
    bookkeeping: ``(path, roi_index, user)`` — the user flag is part of the
    key because file and user ROIs each count their own 0-based index."""
    return (row["path"], row["roi_index"], bool(row.get("user")))


def _kev_to_channel(kev, koeff):
    """Inverse of :func:`channel_to_kev` — the (fractional) channel whose
    calibrated energy is ``kev``. For a quadratic calibration the root on the
    rising branch (``E'(x) = k1 + 2*k2*x > 0``) is chosen; degenerate
    coefficients fall back to the identity mapping uncalibrated plots use."""
    k0, k1, k2 = (float(k) for k in koeff)
    e = float(kev)
    if abs(k2) < 1e-12:
        return (e - k0) / k1 if k1 else e
    disc = k1 * k1 - 4.0 * k2 * (k0 - e)
    if disc < 0:
        return e
    root = math.sqrt(disc)
    lo_root = (-k1 - root) / (2.0 * k2)
    hi_root = (-k1 + root) / (2.0 * k2)
    for ch in (hi_root, lo_root):
        if k1 + 2.0 * k2 * ch > 0:
            return ch
    return hi_root


def _num(value, decimals):
    """Fixed-point text for a table cell; empty for a missing value."""
    return "" if value is None else f"{value:.{decimals}f}"


def _roi_cells(row):
    """Display texts for one ``driver.roi_analysis`` row, in ``_ROI_COLS``
    order — the single formatter behind both the ROI-analysis panel cells and
    the preview click popup, so the two always show identical values. User
    ROIs are numbered "U1", "U2", … in the ROI column."""
    kev = row["range_kev"]
    return [
        row["file"],
        ("U" if row.get("user") else "") + str(row["roi_index"] + 1),
        "%d–%d" % (row["lo"], row["hi"]),
        "" if kev is None else "%.1f–%.1f" % kev,
        _num(row["gross"], 0),
        _num(row["background"], 1),
        _num(row["net"], 1),
        _num(row["net_sigma"], 1),
        _num(row["centroid_kev"], 2),
        _num(row["fwhm_kev"], 2),
        "" if row["net_rate"] is None else "%.4g" % row["net_rate"],
        # A004: the net area corrected by the spectrum's efficiency (in
        # curve mode at the centroid energy); the columns before stay raw
        _num(row.get("net_eff"), 1),
        _num(row.get("net_eff_sigma"), 1),
    ]


class _RoiPopup(QWidget):
    """Frameless info card for one ROI, shown next to the mouse after a
    double-click on that ROI in the preview: a bold title line ("<file> —
    ROI <n>"), an accent rule and a two-column grid of the SAME formatted
    values as the ROI-analysis panel row (via :func:`_roi_cells`). The
    centroid leads the grid, slightly emphasized — the peak position is the
    headline number of a gamma-spectrum ROI. keV rows are omitted entirely
    for uncalibrated files; centroid and FWHM fall back to channel units
    there, matching the panel's tooltips."""

    def __init__(self, parent, row):
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setObjectName("roiPopup")
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.key = _roi_key(row)
        # the rounded card body is painted in paintEvent (a stylesheet
        # background is not painted onto translucent top-level windows)
        colors = palette(getattr(parent, "dark", True))
        self._bg = QColor(colors["panel"])
        self._frame = QColor(colors["border"])

        cells = _roi_cells(row)
        pairs = [(tr("main.roi_col.centroid_kev"), cells[8]) if cells[8]
                 else (tr("main.card.centroid_ch"), "%.2f" % row["centroid_ch"])]
        pairs.append((tr("main.roi_col.range_ch"), cells[2]))
        if cells[3]:
            pairs.append((tr("main.roi_col.range_kev"), cells[3]))
        pairs += [
            (tr("main.roi_col.gross"), cells[4]),
            (tr("main.card.background"), cells[5]),
            (tr("main.card.net"), "%s ± %s" % (cells[6], cells[7])),
        ]
        if cells[11]:
            pairs.append((tr("main.card.net_eff"),
                          "%s ± %s" % (cells[11], cells[12])))
        if cells[9]:
            pairs.append((tr("main.roi_col.fwhm_kev"), cells[9]))
        elif row["fwhm_ch"] is not None:
            pairs.append((tr("main.card.fwhm_ch"), "%.2f" % row["fwhm_ch"]))
        else:
            pairs.append((tr("main.card.fwhm"), "—"))
        pairs.append((tr("main.card.net_rate"), cells[10] or "—"))
        self.pairs = pairs

        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 12)
        v.setSpacing(7)
        kind = tr("main.card.user_roi" if row.get("user") else "main.card.roi")
        title = QLabel(tr("main.card.title", file=row["file"], kind=kind,
                          n=row["roi_index"] + 1))
        title.setObjectName("roiPopupTitle")
        v.addWidget(title)
        rule = QFrame()
        rule.setObjectName("roiPopupRule")
        rule.setFixedHeight(2)
        v.addWidget(rule)
        grid = QGridLayout()
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(3)
        for r, (label, value) in enumerate(pairs):
            lab = QLabel(label)
            lab.setProperty("roiPopupRole", "label")
            val = QLabel(value)
            val.setProperty("roiPopupRole", "primary" if r == 0 else "value")
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(lab, r, 0)
            grid.addWidget(val, r, 1)
        v.addLayout(grid)
        assigned = _assigned_text(parent, row)
        if assigned:
            head = QLabel(tr("main.card.assigned"))
            head.setProperty("roiPopupRole", "label")
            v.addWidget(head)
            lab = QLabel(assigned)
            lab.setProperty("roiPopupRole", "value")
            v.addWidget(lab)
        # A026: an uncalibrated spectrum (e.g. a .chn shown with
        # E = channel) gets no proposals — its "keV" are channels
        calibrated = (row["centroid_kev"] is not None
                      and _energy_calibrated(parent, row))
        candidates = (_nuclide_candidates(row["centroid_kev"], with_source=True)
                      if calibrated else [])
        if row["centroid_kev"] is not None and not calibrated:
            head = QLabel(labels.NUCLIDES["possible"])
            head.setProperty("roiPopupRole", "label")
            v.addWidget(head)
            lab = QLabel(labels.NUCLIDES["uncalibrated"])
            lab.setProperty("roiPopupRole", "value")
            lab.setToolTip(labels.NUCLIDES["uncalibrated_tip"])
            v.addWidget(lab)
        if candidates:
            head = QLabel(labels.NUCLIDES["possible"])
            head.setToolTip(labels.NUCLIDES["possible_tip"])
            head.setProperty("roiPopupRole", "label")
            v.addWidget(head)
            for text, source in candidates:
                cand = QLabel(text)
                cand.setProperty("roiPopupRole", "value")
                cand.setToolTip(source)
                v.addWidget(cand)
        hint = QLabel(tr("main.card.decay_hint",
                         shortcut=_shortcut_text(DECAY_SHORTCUT)))
        hint.setProperty("roiPopupRole", "label")
        v.addWidget(hint)
        # A026: the found peak as an own line of a nuclide (shared NucDB)
        if row.get("centroid_kev") is not None:
            add = QPushButton(labels.NUCLIDES["add_peak"])
            add.setObjectName("roiPopupAddPeak")
            add.setToolTip(labels.NUCLIDES["add_peak_tip"] if calibrated
                           else labels.NUCLIDES["no_calibration"])
            add.setEnabled(calibrated)
            add.setFocusPolicy(Qt.NoFocus)
            add.clicked.connect(lambda _=False, r=row:
                                parent._act_add_peak_line(r))
            v.addWidget(add)
        self.adjustSize()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(self._frame, 1.0))
        p.setBrush(self._bg)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                          8.0, 8.0)


class _PopupCloser(QObject):
    """Application-level event filter that closes the ROI popup on any mouse
    press outside both the popup and the preview label (whose own click
    handler manages the popup). A separate QObject so the main window's
    object-level ``eventFilter`` never runs twice for one event."""

    def __init__(self, win):
        super().__init__(win)
        self._win = win

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.MouseButtonPress:
            win = self._win
            popup = win._roi_popup
            if popup is not None and popup.isVisible():
                pos = ev.globalPosition().toPoint()
                label = win.preview_label
                if (not popup.frameGeometry().contains(pos)
                        and not label.rect().contains(label.mapFromGlobal(pos))):
                    win._close_roi_popup()
        return False


def _combo_value(combo):
    """The config value of a combo box made by ``ModernWindow._value_combo``:
    the current item's data (its text shows the current language, A039)."""
    value = combo.currentData()
    return combo.currentText() if value is None else value


def _select_value(combo, value):
    """Select the item whose data is *value*; an unknown value leaves the
    selection as it is (like ``setCurrentText`` did before A039)."""
    index = combo.findData(value)
    if index >= 0:
        combo.setCurrentIndex(index)


def _color_button(color, on_click):
    from .widgets import _color_button as _cb, _apply_btn_color  # reuse styling
    btn = QPushButton()
    btn.setFixedHeight(24)
    _apply_btn_color(btn, color)
    btn.clicked.connect(on_click)
    return btn


# Text of the marker line while no marker is set: invisible, but never empty,
# so the line keeps the height it has with a marker (see _update_marker_info).
_MARKER_INFO_BLANK = " "

# Maestro preview navigation / zoom keys. macOS routes the arrow keys (and some
# others) away from a focused QLabel's keyPressEvent — delivering them to menu /
# focus navigation instead — unless the widget claims them via the
# ShortcutOverride event. That is exactly why only + and - reached the preview
# zoom while the arrow keys did not. The set is used both for that override and
# for the main window's fallback routing.
_PREVIEW_NAV_KEYS = frozenset({
    Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right,
    Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus,
    Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown,
    Qt.Key_F5, Qt.Key_F6, Qt.Key_F7, Qt.Key_F8,
    Qt.Key_Asterisk, Qt.Key_Slash,
})


class _PreviewLabel(QLabel):
    """The preview canvas: a QLabel showing the rendered plot pixmap plus the
    client-side marker overlay painted on top (never part of the PNG, so
    marker moves need no gnuplot re-render). It is focusable — a click gives
    it focus and the theme draws a subtle accent frame — and forwards the
    Maestro-style navigation keys to the owning window's ``_preview_key``.

    The size hints are CONSTANT. A plain QLabel reports its current pixmap
    as both preferred and minimum size, and the preview pixmap is scaled to
    fill this label — so every render would ratchet the layout's minimum up
    to whatever the label currently is. The window then can never shrink
    again: reactivating it (or leaving fullscreen) lays the panels out at
    their minimums, pushing the preview's right side (and the ⛶ button)
    outside the visible window."""

    _SIZE_HINT = QSize(480, 360)
    _MIN_SIZE_HINT = QSize(160, 120)

    def __init__(self, win):
        super().__init__(tr("main.preview_placeholder"))
        self._win = win
        self.setFocusPolicy(Qt.StrongFocus)

    def sizeHint(self):
        return QSize(self._SIZE_HINT)

    def minimumSizeHint(self):
        return QSize(self._MIN_SIZE_HINT)

    def event(self, ev):
        # Claim the Maestro navigation keys so macOS delivers them to
        # keyPressEvent below instead of routing the arrows to menu/focus
        # navigation (which left only + and - reaching the zoom).
        if (ev.type() == QEvent.ShortcutOverride
                and ev.key() in _PREVIEW_NAV_KEYS):
            ev.accept()
            return True
        return super().event(ev)

    def keyPressEvent(self, ev):
        if self._win._preview_key(ev):
            ev.accept()
            return
        super().keyPressEvent(ev)

    def wheelEvent(self, ev):
        # mouse-wheel zoom (A014); a wheel outside the plot area — or with
        # nothing rendered — is passed on to the parent untouched. The label
        # rides into fullscreen with the preview unit, so this covers both.
        if self._win._preview_wheel(ev):
            ev.accept()
            return
        super().wheelEvent(ev)

    def paintEvent(self, ev):
        super().paintEvent(ev)
        geo = self._win._marker_line_geometry()
        rubber = self._win._rubber_rect()
        if geo is None and rubber is None:
            return
        p = QPainter(self)
        if rubber is not None:  # under the marker line
            rect, color = rubber
            fill = QColor(color)
            fill.setAlpha(60)
            p.setPen(QPen(QColor(color), 1.0))
            p.setBrush(fill)
            p.drawRect(rect)
            p.setBrush(Qt.NoBrush)
        if geo is not None:
            x, y1, y2 = geo
            color = QColor(self._win._marker_color)
            halo = QColor(color)
            halo.setAlpha(70)
            p.setPen(QPen(halo, 3.0))
            p.drawLine(QPointF(x, y1), QPointF(x, y2))
            p.setPen(QPen(color, 1.0))
            p.drawLine(QPointF(x, y1), QPointF(x, y2))


class _FullSpectrumInset(QWidget):
    """Maestro/GammaVision "Full Spectrum View": an always-visible miniature
    of the whole reference spectrum floating over the preview. The vertical
    scale is FIXED logarithmic (``log(1+count)``); a box marks the currently
    visible x window (its y extent is not indicated — a deliberate
    simplification of the original, which insets the box vertically too).

    Interactions: a click on the spectrum navigates there (the owner
    re-centres the x window, width kept); dragging the top edge moves the
    inset, edges/corners resize it (min 120x60); the resulting geometry is
    reported through ``on_user_geometry`` for persistence."""

    MIN_W, MIN_H = 120, 60
    _EDGE = 6
    _CORNER = 12
    _TOPBAR = 12

    navigate = Signal(float)

    _CURSORS = {"l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor,
                "b": Qt.SizeVerCursor,
                "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
                "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
                "move": Qt.SizeAllCursor, "body": Qt.PointingHandCursor}

    def __init__(self, parent, colors, on_user_geometry=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setToolTip(tr("main.inset_tip"))
        self._colors = dict(colors)
        self._on_user_geometry = on_user_geometry
        self._logs = None
        self._log_max = 1.0
        self._nch = 0
        self._view = None
        self._drag = None
        self.resize(220, 120)

    def set_palette(self, colors):
        self._colors = dict(colors)
        self.update()

    def set_data(self, counts):
        if counts:
            self._logs = [math.log1p(v) if v > 0 else 0.0 for v in counts]
            self._log_max = max(self._logs) or 1.0
            self._nch = len(counts)
        else:
            self._logs = None
            self._nch = 0
        self.update()

    def set_view(self, lo, hi):
        view = (float(lo), float(hi))
        if view != self._view:
            self._view = view
            self.update()

    # -- geometry ----------------------------------------------------------
    def _plot_rect(self):
        return self.rect().adjusted(5, 5, -5, -5)

    def _x_of_channel(self, ch):
        r = self._plot_rect()
        span = max(self._nch - 1, 1)
        return r.left() + (float(ch) / span) * (r.width() - 1)

    def _channel_at_x(self, x):
        r = self._plot_rect()
        frac = (x - r.left()) / max(r.width() - 1, 1)
        return min(max(frac, 0.0), 1.0) * max(self._nch - 1, 1)

    # -- painting ----------------------------------------------------------
    def paintEvent(self, ev):
        c = self._colors
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bg = QColor(c["panel"])
        bg.setAlpha(215)
        p.setPen(QPen(QColor(c["border"]), 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                          6.0, 6.0)
        if not self._logs:
            return
        r = self._plot_rect()
        w = max(r.width(), 2)
        h = max(r.height() - 1, 1)
        buckets = [0.0] * w
        for i, v in enumerate(self._logs):
            b = i * w // self._nch
            if v > buckets[b]:
                buckets[b] = v
        poly = QPolygonF()
        poly.append(QPointF(r.left(), r.bottom()))
        for px in range(w):
            poly.append(QPointF(r.left() + px,
                                r.bottom() - (buckets[px] / self._log_max) * h))
        poly.append(QPointF(r.left() + w - 1, r.bottom()))
        fill = QColor(c["subtext"])
        fill.setAlpha(70)
        p.setPen(QPen(QColor(c["subtext"]), 1.0))
        p.setBrush(fill)
        p.drawPolygon(poly)
        if self._view is not None:
            x1 = self._x_of_channel(min(self._view))
            x2 = self._x_of_channel(max(self._view))
            boxfill = QColor(c["accent"])
            boxfill.setAlpha(45)
            p.setPen(QPen(QColor(c["accent"]), 1.0))
            p.setBrush(boxfill)
            p.drawRect(QRectF(x1, r.top(), max(x2 - x1, 2.0), r.height()))

    # -- mouse: click-to-navigate, move by top edge, resize at edges/corners
    def _hit(self, pos):
        w, h = self.width(), self.height()
        x, y = pos.x(), pos.y()
        left, right = x <= self._CORNER, x >= w - self._CORNER
        top, bottom = y <= self._CORNER, y >= h - self._CORNER
        if left and top:
            return "tl"
        if right and top:
            return "tr"
        if left and bottom:
            return "bl"
        if right and bottom:
            return "br"
        if x <= self._EDGE:
            return "l"
        if x >= w - self._EDGE:
            return "r"
        if y >= h - self._EDGE:
            return "b"
        if y <= self._TOPBAR:
            return "move"
        return "body"

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            super().mousePressEvent(ev)
            return
        mode = self._hit(ev.position().toPoint())
        if mode == "body":
            self._drag = None
            if self._nch:
                self.navigate.emit(self._channel_at_x(ev.position().x()))
        else:
            self._drag = (mode, ev.globalPosition().toPoint(), self.geometry())
        ev.accept()

    def mouseMoveEvent(self, ev):
        if self._drag is None:
            self.setCursor(self._CURSORS[self._hit(ev.position().toPoint())])
            return
        mode, origin, start = self._drag
        d = ev.globalPosition().toPoint() - origin
        g = QRect(start)
        if mode == "move":
            g.moveTopLeft(start.topLeft() + d)
        else:
            if "l" in mode:
                g.setLeft(start.left() + d.x())
            if "r" in mode:
                g.setRight(start.right() + d.x())
            if "t" in mode:
                g.setTop(start.top() + d.y())
            if "b" in mode:
                g.setBottom(start.bottom() + d.y())
            if g.width() < self.MIN_W:
                if "l" in mode:
                    g.setLeft(g.right() - self.MIN_W + 1)
                else:
                    g.setRight(g.left() + self.MIN_W - 1)
            if g.height() < self.MIN_H:
                if "t" in mode:
                    g.setTop(g.bottom() - self.MIN_H + 1)
                else:
                    g.setBottom(g.top() + self.MIN_H - 1)
        parent = self.parentWidget()
        if parent is not None:
            bounds = parent.rect()
            if mode == "move":
                g.moveLeft(max(0, min(g.left(), bounds.width() - g.width())))
                g.moveTop(max(0, min(g.top(), bounds.height() - g.height())))
            else:
                g = g.intersected(bounds)
        self.setGeometry(g)
        ev.accept()

    def mouseReleaseEvent(self, ev):
        if self._drag is not None:
            self._drag = None
            if self._on_user_geometry is not None:
                g = self.geometry()
                self._on_user_geometry([g.x(), g.y(), g.width(), g.height()])
            ev.accept()
            return
        super().mouseReleaseEvent(ev)

    def leaveEvent(self, ev):
        self.unsetCursor()
        super().leaveEvent(ev)


_WORD_JOINER = "\u2060"   # no line break on either side, zero width


def _unbreakable(text):
    """*text* with a WORD JOINER between all its characters: Qt's line
    breaking would still split a nowrap entry after "/" or "-" and between
    "+" and "−" (only spaces are protected by nowrap)."""
    return _WORD_JOINER.join(text)


def _shortcuts_plain_text():
    """The key bar as plain text, WITHOUT the word joiners of the picture —
    what a screen reader or a braille display gets (A018)."""
    return " · ".join("%s %s" % pair for pair in PREVIEW_SHORTCUTS)


def _fullscreen_hint_html(dark):
    """Rich-text shortcut legend: each key in a subtle chip, its description
    dimmed, groups separated by a faint dot — read more easily than a plain
    run-on line."""
    c = palette(dark)
    chip = ("<span style=\"color:%s; background-color:%s;\">&nbsp;{key}&nbsp;"
            "</span>&nbsp;<span style=\"color:%s;\">{desc}</span>"
            % (c["text"], c["panel2"], c["subtext"]))
    # each entry is unbreakable; the plain space after the dot is the only
    # place the (word-wrapped) bar may break — so on a screen narrower than
    # the one-line bar it continues on a second line instead of losing its
    # last entries (A014). Qt's nowrap only protects spaces —
    # it still breaks after a "/" ("Ins/" | "I" at 1366 px), a "-" or
    # between "+" and "−", so keys and descriptions are glued with WORD
    # JOINERs (A017, A014)
    sep = ("<span style=\"color:%s;\">&nbsp;&nbsp;·&nbsp;</span> "
           % c["border"])
    parts = ["<span style=\"white-space:nowrap;\">"
             # joined first, escaped after: an entity (&amp;) stays whole
             + chip.format(key=html.escape(_unbreakable(key), quote=False),
                           desc=html.escape(_unbreakable(desc), quote=False))
             + "</span>"
             for key, desc in PREVIEW_SHORTCUTS]
    return sep.join(parts)


class _SelectorRow(QWidget):
    """One clickable spectrum entry: a colour swatch plus the file name.
    Emphasized rows show the spectrum's real colour and bright text; dimmed
    rows show grey — mirroring how they render in the plot. A click toggles
    emphasis for that file; the row is NEVER deleted on a toggle (only its
    colours change via :meth:`set_state`), so clicking cannot destroy the
    widget mid-event and drop the app out of focus."""

    def __init__(self, path, name, on_click, parent=None):
        super().__init__(parent)
        self._path = path
        self._on_click = on_click
        self.setObjectName("selectorRow")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 3, 10, 3)
        h.setSpacing(8)
        self._swatch = QLabel()
        self._swatch.setFixedSize(12, 12)
        self._name = QLabel(name)
        self._name.setObjectName("selectorName")
        h.addWidget(self._swatch)
        h.addWidget(self._name, 1)

    def set_state(self, color, emphasized):
        self._swatch.setStyleSheet("background:%s; border-radius:3px;" % color)
        self._name.setProperty("dim", "false" if emphasized else "true")
        self._name.style().unpolish(self._name)
        self._name.style().polish(self._name)

    def mousePressEvent(self, ev):
        self._on_click(self._path)
        ev.accept()


class _SpectrumSelector(QWidget):
    """Overlay listing the enabled spectra down the left edge of the preview
    (both the normal preview and fullscreen). Clicking an entry emphasizes it:
    only emphasized spectra keep their colour, the rest dim to grey in the plot
    so their peaks stay visible without clutter. With nothing emphasized every
    spectrum shows in full colour. Rows are reused across emphasis toggles;
    they are only rebuilt when the spectrum LIST itself changes."""

    def __init__(self, win, parent=None):
        super().__init__(parent)
        self._win = win
        self._rows = {}          # path -> _SelectorRow
        self._order = []         # current path order
        self.setObjectName("spectrumSelector")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(6, 8, 6, 8)
        self._v.setSpacing(1)
        self._title = QLabel(tr("main.selector_title"))
        self._title.setObjectName("selectorTitle")
        self._v.addWidget(self._title)
        self._rows_box = QVBoxLayout()
        self._rows_box.setSpacing(1)
        self._v.addLayout(self._rows_box)

    def _enabled_rows(self):
        return [r for r in self._win.state.rows
                if r.enabled and r.file_path.strip()]

    def spectrum_count(self):
        return len(self._enabled_rows())

    def sync(self):
        """Reconcile with the current spectrum list: rebuild only when the set
        of files changed, otherwise just recolour the existing rows in place."""
        paths = [r.file_path for r in self._enabled_rows()]
        if paths != self._order:
            self._rebuild()
        else:
            self.update_states()

    def _rebuild(self):
        while self._rows_box.count():
            w = self._rows_box.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._rows = {}
        self._order = []
        for r in self._enabled_rows():
            row = _SelectorRow(r.file_path, os.path.basename(r.file_path),
                               self._win._toggle_emphasis, self)
            self._rows_box.addWidget(row)
            self._rows[r.file_path] = row
            self._order.append(r.file_path)
        self.update_states()
        self.adjustSize()

    def retranslate(self):
        """The title in the current language (A039)."""
        self._title.setText(tr("main.selector_title"))

    def update_states(self):
        """Recolour existing rows for the current emphasis — no widget churn."""
        emph = self._win._emphasis
        dim = palette(self._win.dark)["dim_spectrum"]
        for r in self._enabled_rows():
            row = self._rows.get(r.file_path)
            if row is None:
                continue
            emphasized = (not emph) or (os.path.abspath(r.file_path) in emph)
            row.set_state(r.color if emphasized else dim, emphasized)


class _FullscreenPreview(QWidget):
    """Borderless fullscreen host for the preview unit (plot canvas + marker
    overlay + full-spectrum inset + marker info line). The unit is REPARENTED
    here on entry and handed back on exit, so mapping, overlays, keys and the
    ROI popup keep working unchanged. A shortcut hint bar (built from
    :data:`PREVIEW_SHORTCUTS`) sits at the bottom; Esc, F11 or the ⛶ button
    leave (Esc closes an open ROI popup first). A spectrum selector overlays
    the left edge when more than one spectrum is loaded."""

    def __init__(self, win):
        super().__init__(win, Qt.Window)
        self.setObjectName("fullscreenPreview")
        self._win = win
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 10)
        v.setSpacing(6)
        self.hint_label = QLabel()
        self.hint_label.setObjectName("fullscreenHint")
        self.hint_label.setTextFormat(Qt.RichText)
        self.hint_label.setAlignment(Qt.AlignCenter)
        # wraps onto a second line where the screen is narrower than the
        # bar (A014: ~1460-1760 px lost "⇧drag" and "F11/Esc")
        self.hint_label.setWordWrap(True)
        self.retranslate()
        v.addWidget(self.hint_label)  # the preview unit is inserted above

    def retranslate(self):
        """The key bar in the current language (A039)."""
        self.hint_label.setText(
            _fullscreen_hint_html(getattr(self._win, "dark", True)))
        # the rich text carries a WORD JOINER between all characters; assistive
        # technology gets the plain list instead (A018)
        self.hint_label.setAccessibleName(_shortcuts_plain_text())
        self.hint_label.setAccessibleDescription(
            tr("main.keys_accessible", keys=_shortcuts_plain_text()))

    def event(self, ev):
        # same macOS arrow-key claim as the inline preview canvas
        if (ev.type() == QEvent.ShortcutOverride
                and ev.key() in _PREVIEW_NAV_KEYS):
            ev.accept()
            return True
        return super().event(ev)

    def keyPressEvent(self, ev):
        if self._win._preview_key(ev):
            ev.accept()
            return
        super().keyPressEvent(ev)

    def closeEvent(self, ev):
        self._win._exit_fullscreen(closing=True)
        super().closeEvent(ev)


class ModernWindow(QMainWindow):
    def __init__(self, state: GuiState):
        super().__init__()
        self.state = state
        # A042: the chosen scheme ("dark", "light", "system") and what is
        # shown (self.dark, which everything that paints reads)
        self.theme = theme_of_pref(config_bridge.get_ui_pref("dark", True))
        self.dark = is_dark(self.theme, system_color_scheme())
        # a change of the system's scheme while plotSPE runs (Qt 6.5+;
        # where a platform never reports one, "system" stays dark)
        QApplication.instance().styleHints().colorSchemeChanged.connect(
            self._on_system_scheme_changed)
        self._interactive = plotting.InteractiveSession()
        self._preview_src = None
        self._preview_map = None
        # the unrounded window / y full scale of the last wheel event and the
        # field texts it was written as (A014)
        self._wheel_x_memo = None
        self._wheel_y_memo = None
        self._roi_rows = []
        self._roi_hit_ranges = []
        self._roi_highlight = None
        self._emphasis = set()  # abspaths emphasized in the preview; empty = all
        self._selector = None
        self._roi_popup = None
        self._popup_key_at_press = None
        self._roi_table_loading = False
        self._session_name = None
        self._marker_ch = None
        self._marker_ref = None
        self._marker_color = palette(self.dark)["marker"]
        self._arrow_run = None  # (direction, repeats) of the current ←/→ hold
        self._roi_edit_mode = None  # F2 cycle: None -> "mark" -> "unmark"
        self._rubber = None  # (start, current) label positions of a ⇧drag
        self._inset_user_size = None  # [w, h] the user resized the inset to
        self._fullscreen_win = None
        self._notice = None  # (text, monotonic deadline) of the last _notify
        self._config_dir = None  # folder of the last loaded/saved configuration
        # A039: every text of the menus and the window is set by a small
        # function kept here; a language switch runs them all again
        self._tr_bindings = []
        self._update_title()
        self.resize(1180, 760)
        self.setAcceptDrops(True)

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(400)  # debounce (feature 1)
        self._preview_timer.timeout.connect(self._refresh_preview)

        self._build_menu()
        self._build_body()
        # A027: a discreet note while an automation is set (it acts only at
        # the next start with files) — a click opens its dialog
        self.automation_status = QPushButton()
        self.automation_status.setFlat(True)
        self.automation_status.setProperty("role", "hint")
        self.automation_status.clicked.connect(self._open_automation_dialog)
        self.automation_status.hide()
        self.statusBar().addPermanentWidget(self.automation_status)
        self._restore_ui_prefs()
        self._sync_widgets_from_state()
        QApplication.instance().installEventFilter(_PopupCloser(self))
        self.statusBar().showMessage(tr("msg.win.ready"))
        self._schedule_preview()

    # ----------------------------------------------------------------- menu
    def _tr(self, apply):
        """Run *apply* (a function that sets texts) now and again after
        every language switch (A039, :meth:`_retranslate`)."""
        apply()
        self._tr_bindings.append(apply)

    @staticmethod
    def _values(values):
        """The placeholder values, a callable one called now (A040: a
        shortcut's text follows the language too — Qt names the keys, e.g.
        "Strg+T", once its German translation is installed)."""
        return {k: (v() if callable(v) else v) for k, v in values.items()}

    def _tr_text(self, widget, key, **values):
        """``widget.setText(tr(key, **values))``, now and after a switch."""
        self._tr(lambda: widget.setText(tr(key, **self._values(values))))
        return widget

    def _tr_tip(self, widget, key, **values):
        """``widget.setToolTip(tr(key, **values))``, now and after a switch."""
        self._tr(lambda: widget.setToolTip(tr(key, **self._values(values))))
        return widget

    def _tr_label(self, key):
        """A QLabel showing *key* in the current language."""
        return self._tr_text(QLabel(), key)

    def _menu_action(self, menu, text, slot, *shortcuts, key=None) -> QAction:
        """A menu entry. With *key* (an :data:`labels.ACTIONS` key) the text
        comes from :mod:`labels`, the tooltip from :data:`labels.TIPS` and
        the action is registered in ``self._actions`` (the menu's one place
        for every function, A027); both follow a language switch (A039)."""
        act = QAction(text or "", self)
        if shortcuts:
            act.setShortcuts([QKeySequence(s) for s in shortcuts])
        if key is not None:
            def apply(act=act, key=key):
                act.setText(labels.ACTIONS[key])
                if key in labels.TIPS:
                    act.setToolTip(labels.TIPS[key])
            self._tr(apply)
            self._actions[key] = act
        act.triggered.connect(slot)
        menu.addAction(act)
        return act

    def _top_menu(self, mb, key):
        """A top-level menu titled ``labels.MENUS[key]`` (A039: a key, so
        the title follows a language switch)."""
        # keep a Python reference: PySide's addMenu(title) menus are otherwise
        # garbage-collected (C++ object deleted) once the local name goes away
        menu = mb.addMenu(labels.MENUS[key])
        menu.setToolTipsVisible(True)
        self._tr(lambda: menu.setTitle(labels.MENUS[key]))
        self._menus.append(menu)
        return menu

    def _sub_menu(self, parent, key):
        """A submenu titled ``labels.SUBMENUS[key]``, kept in
        ``self._menus`` like the top-level menus (never QAction.menu())."""
        menu = parent.addMenu(labels.SUBMENUS[key])
        menu.setToolTipsVisible(True)

        def apply():
            menu.setTitle(labels.SUBMENUS[key])
            if key in labels.TIPS:
                menu.setToolTip(labels.TIPS[key])
        self._tr(apply)
        self._menus.append(menu)
        return menu

    def _build_menu(self):
        """The menu bar in workflow order (A027): File (load) · Spectra
        (arithmetic, conversion) · Analysis · Output (plot, data) · View ·
        Settings · Help. Every function has exactly one entry; the texts
        live in :mod:`labels`."""
        mb = self.menuBar()
        self._menus = []
        self._actions = {}
        add = self._menu_action

        filem = self._top_menu(mb, "file")
        add(filem, None, self._add_spectra_dialog, "Ctrl+O", key="add_spectra")
        self.recent_menu = self._sub_menu(filem, "recent")
        self._rebuild_recent_menu()
        filem.addSeparator()
        add(filem, None, self._load_session, "Ctrl+L", key="open_session")
        add(filem, None, self._save_session, "Ctrl+S", key="save_session")
        filem.addSeparator()
        confm = self._sub_menu(filem, "configuration")
        add(confm, None, self._load_config_dialog, key="load_config")
        add(confm, None, self._save_config_as, key="save_config_as")
        add(confm, None, self._save_config, key="save_default")
        filem.addSeparator()
        add(filem, None, self.close, "Ctrl+Q", key="quit")

        specm = self._top_menu(mb, "spectra")
        add(specm, None, self._act_add, key="add")
        add(specm, None, self._act_subtract, key="subtract")
        add(specm, None, self._act_add_aligned, key="add_aligned")
        add(specm, None, self._act_subtract_aligned, key="subtract_aligned")
        add(specm, None, self._act_rebin, key="rebin")
        specm.addSeparator()
        add(specm, None, self._act_convert_chn, key="convert_chn")
        add(specm, None, self._act_convert_spe, key="convert_spe")
        specm.addSeparator()
        add(specm, None, self._act_metadata, key="metadata")

        evalm = self._top_menu(mb, "analysis")
        add(evalm, None, self._apply_user_rois_to_all, key="apply_rois_all")
        add(evalm, None, self._clear_user_rois, key="clear_rois")
        add(evalm, None, self._clear_user_rois_all, key="clear_rois_all")
        evalm.addSeparator()
        add(evalm, None, self._fit_peak_at_marker, key="fit_peak")
        add(evalm, None, self._find_peaks_to_rois, key="find_peaks")
        add(evalm, None, self._act_decay, DECAY_SHORTCUT, key="decay")
        evalm.addSeparator()
        add(evalm, None, self._open_energy_cal, key="energy_cal")
        add(evalm, None, self._open_efficiency, key="efficiency")
        evalm.addSeparator()
        add(evalm, None, self._open_nuclide_library, key="nuclide_library")
        evalm.addSeparator()
        add(evalm, None, self._open_batch_eval, key="batch_eval")

        outm = self._top_menu(mb, "output")
        self._build_output_menu(outm)

        viewm = self._top_menu(mb, "view")
        # A042: dark, light, or the scheme of the operating system
        themes = QActionGroup(self)
        themes.setExclusive(True)
        self.theme_actions = {}
        for theme in THEMES:
            act = add(viewm, None,
                      lambda _=False, t=theme: self._set_theme(t),
                      key=theme + "_theme")
            act.setCheckable(True)
            act.setChecked(self.theme == theme)
            themes.addAction(act)
            self.theme_actions[theme] = act
        self.dark_action = self.theme_actions["dark"]
        self.light_action = self.theme_actions["light"]
        self.system_action = self.theme_actions["system"]
        viewm.addSeparator()
        # Ctrl+Shift+R, NOT F5: the F5-F8 function keys belong to the
        # Maestro-style preview navigation (see _preview_key).
        add(viewm, None, self._refresh_preview, "Ctrl+Shift+R",
            key="refresh_preview")
        # mirrors the "Auto-refresh" box of the preview toolbar (both ways)
        self.autorefresh_action = add(viewm, None, self._on_autorefresh_action,
                                      key="auto_refresh")
        self.autorefresh_action.setCheckable(True)
        self.autorefresh_action.setChecked(True)
        add(viewm, None, self._toggle_fullscreen, "F11", key="fullscreen")
        viewm.addSeparator()
        # A039: View > Language — each language named in its own words;
        # the switch acts at once on the menus and the main window
        langm = self._sub_menu(viewm, "language")
        languages = QActionGroup(self)
        languages.setExclusive(True)
        self.language_actions = {}
        for code in i18n.LANGUAGE_NAMES:
            act = add(langm, None,
                      lambda _=False, c=code: self._set_language(c),
                      key="lang_" + code)
            act.setCheckable(True)
            act.setChecked(i18n.get_language() == code)
            languages.addAction(act)
            self.language_actions[code] = act

        setm = self._top_menu(mb, "settings")
        add(setm, None, self._open_settings, key="plot_settings")
        self._build_settings_menu_tail(setm)

        # A042: the quick guide (F1, in the language), the HTML handbook,
        # About
        helpm = self._top_menu(mb, "help")
        add(helpm, None, self._open_help, "F1", key="quick_guide")
        add(helpm, None, self._open_documentation, key="documentation")
        helpm.addSeparator()
        add(helpm, None, self._open_about, key="about")

    def _build_output_menu(self, outm):
        add = self._menu_action
        add(outm, None, self._act_show_plot, "Ctrl+R", "Ctrl+Return",
            key="show_plot")
        add(outm, None, lambda _=False: self._act_save_plot(), "Ctrl+Shift+S",
            key="save_plot")
        outm.addSeparator()
        expm = self._sub_menu(outm, "export_data")
        self._fill_export_menu(expm)
        add(outm, None, self._act_export_gp, key="save_gp")

    def _fill_export_menu(self, menu):
        """The data exports — in the Output menu and behind the toolbar's
        Export button (the same actions, created once)."""
        add = self._menu_action
        add(menu, None, self._act_csv, key="export_csv")
        add(menu, None, self._act_xlsx, key="export_xlsx")
        add(menu, None, self._act_hdtv, key="export_hdtv")
        add(menu, None, self._act_roi, key="roi_report")

    def _build_settings_menu_tail(self, setm):
        self._menu_action(setm, None, self._open_automation_dialog,
                          key="automation")

    def _on_autorefresh_action(self, checked=None):
        box = getattr(self, "autopreview", None)
        if box is not None and box.isChecked() != self.autorefresh_action.isChecked():
            box.setChecked(self.autorefresh_action.isChecked())

    def _rebuild_recent_menu(self):
        self.recent_menu.clear()
        recents = config_bridge.get_recent_files()
        if not recents:
            act = QAction(tr("menu.recent_none"), self); act.setEnabled(False)
            self.recent_menu.addAction(act)
            return
        for path in recents:
            act = QAction(path, self)
            act.triggered.connect(lambda _=False, p=path: self._add_spectrum_path(p))
            self.recent_menu.addAction(act)

    # ----------------------------------------------------------------- body
    def _build_body(self):
        splitter = QSplitter(Qt.Horizontal)
        left = self._left_panel()
        splitter.addWidget(left)
        splitter.addWidget(self._right_panel())
        # The left panel never scrolls horizontally: it claims the width its
        # content needs (a minimum, so restored splitter positions clamp) and
        # any extra window width goes to the preview side.
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([left.minimumWidth(),
                           max(1180 - left.minimumWidth(), 400)])
        self._splitter = splitter
        self.setCentralWidget(splitter)
        # marker reference spectrum follows the selected table row
        self.table.table.itemSelectionChanged.connect(self._on_table_selection)

    def _left_panel(self):
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        inner = QWidget(); v = QVBoxLayout(inner)

        # --- spectra ---
        gb = QGroupBox()
        self._tr(lambda: gb.setTitle(tr("main.spectra_group")))
        gv = QVBoxLayout(gb)
        self.table = SpectrumTable(self.state)
        self.table.changed.connect(self._on_change)
        # The inner view uses InternalMove for row reordering, which makes it
        # swallow (ignore) external file drags before they reach this window;
        # filter those on its viewport so files can be dropped onto the table.
        self._table_viewport = self.table.table.viewport()
        self._table_viewport.installEventFilter(self)
        gv.addWidget(self.table)
        v.addWidget(gb)

        # --- display (A027: everything that shapes the plot itself) ---
        dg = QGroupBox()
        self._tr(lambda: dg.setTitle(tr("main.display_group")))
        dgl = QGridLayout(dg)
        # A039: the items show the current language; their data is the
        # config value (PLOT_STYLES …), which is what is stored
        self.plotstyle = self._value_combo(PLOT_STYLES, "main.plotstyle.")
        self.plotstyle.currentTextChanged.connect(self._on_change)
        # plot mode split into two clear selectors: single/multiple, and the
        # x axis (energy vs. channels) — each gets its own dropdown.
        self.plot_mode = self._value_combo(PLOT_MODES, "main.plot_mode.",
                                           ("single", "multiple"))
        self.plot_axis = self._value_combo(PLOT_AXES, "main.plot_axis.")
        self.plot_mode.currentTextChanged.connect(self._on_plotway_change)
        self.plot_axis.currentTextChanged.connect(self._on_plotway_change)
        # (A027: the engine moved to Plot settings > Engine)
        dgl.addWidget(self._tr_label("main.plot_style"), 0, 0); dgl.addWidget(self.plotstyle, 0, 1)
        dgl.addWidget(self._tr_label("main.plot_mode"), 0, 2); dgl.addWidget(self.plot_mode, 0, 3)
        dgl.addWidget(self._tr_label("main.x_axis"), 1, 0); dgl.addWidget(self.plot_axis, 1, 1)

        self.xlabel = QLineEdit(); self.ylabel = QLineEdit()
        self.xr1 = QLineEdit(); self.xr2 = QLineEdit()
        self.yr1 = QLineEdit(); self.yr2 = QLineEdit()

        def placeholders():
            for w, key in ((self.xr1, "main.min"), (self.yr1, "main.min"),
                           (self.xr2, "main.max"), (self.yr2, "main.max")):
                w.setPlaceholderText(tr(key))
        self._tr(placeholders)
        for w in (self.xlabel, self.ylabel, self.xr1, self.xr2, self.yr1, self.yr2):
            w.textChanged.connect(self._on_change)
        for w in (self.xr1, self.xr2, self.yr1, self.yr2):
            w.setMaximumWidth(80)
            w.textChanged.connect(lambda _=None, e=w: self._mark_numeric(e))
        # keep each min:max pair tight together (max right next to the ":"),
        # with the free space pushed to the right instead of stretching between
        def _range_row(lo, hi):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(lo); row.addWidget(QLabel(":")); row.addWidget(hi)
            row.addStretch(1)
            return row
        dgl.addWidget(self._tr_label("main.x_label"), 2, 0); dgl.addWidget(self.xlabel, 2, 1, 1, 3)
        dgl.addWidget(self._tr_label("main.x_range"), 3, 0); dgl.addLayout(_range_row(self.xr1, self.xr2), 3, 1, 1, 3)
        dgl.addWidget(self._tr_label("main.y_label"), 4, 0); dgl.addWidget(self.ylabel, 4, 1, 1, 3)
        dgl.addWidget(self._tr_label("main.y_range"), 5, 0); dgl.addLayout(_range_row(self.yr1, self.yr2), 5, 1, 1, 3)

        self.displayroi = self._tr_text(QCheckBox(), "main.display_roi")
        self.roicolor_btn = _color_button(
            self.state.get("roicolor") or driver.ROI_FALLBACK_COLOR, self._pick_roicolor)
        self.grid = self._tr_text(QCheckBox(), "main.grid")
        self.logscale = self._tr_text(QCheckBox(), "main.logscale")
        self.divliv = self._tr_text(QCheckBox(), "main.divliv")
        self._tr_tip(self.divliv, "main.divliv_tip")
        for w in (self.displayroi, self.grid, self.logscale):
            w.stateChanged.connect(self._on_change)
        self.divliv.stateChanged.connect(self._on_divliv_change)
        checks = QHBoxLayout()
        checks.setContentsMargins(0, 0, 0, 0)
        for w in (self.grid, self.logscale, self.divliv):
            checks.addWidget(w)
        checks.addStretch(1)
        dgl.addLayout(checks, 6, 0, 1, 4)
        roirow = QHBoxLayout()
        roirow.setContentsMargins(0, 0, 0, 0)
        roirow.addWidget(self.displayroi)
        roirow.addWidget(self._tr_label("main.roi_colour"))
        roirow.addWidget(self.roicolor_btn, 1)
        dgl.addLayout(roirow, 7, 0, 1, 4)
        # the rest of the plot's look: title, legend, fonts, axes, engine …
        adv = QPushButton()
        adv.clicked.connect(self._open_settings)
        self._tr(lambda: (adv.setText(labels.BUTTONS["plot_settings"]),
                          adv.setToolTip(labels.TIPS["plot_settings"])))
        self.plot_settings_btn = adv
        dgl.addWidget(adv, 8, 0, 1, 4, Qt.AlignRight)
        v.addWidget(dg)

        # --- analysis, compact (A027: efficiency belongs to the evaluation) ---
        evg = QGroupBox()
        self._tr(lambda: evg.setTitle(tr("main.analysis_group")))
        evl = QHBoxLayout()
        # A004: efficiency is a property of each spectrum (table column);
        # this is only what NEW spectra get (eff_var + mode), and "Apply to
        # all" writes it into every row.
        self.eff = QLineEdit(); self.eff.setMaximumWidth(90)
        self._tr_tip(self.eff, "main.eff_tip")
        self.eff.textChanged.connect(lambda _=None: self._mark_efficiency())
        self.eff_mode = QComboBox()
        self.eff_mode.addItem("", "scalar")
        self.eff_mode.addItem("", "curve")

        def eff_mode_texts():
            self.eff_mode.setItemText(0, tr("main.eff_scalar"))
            self.eff_mode.setItemText(1, tr("main.eff_curve"))
            self.eff_mode.setToolTip(tr("main.eff_mode_tip"))
        self._tr(eff_mode_texts)
        self.eff_mode.currentIndexChanged.connect(self._on_eff_mode_change)
        self.eff_apply_btn = self._tr_text(QPushButton(), "main.eff_apply")
        self._tr_tip(self.eff_apply_btn, "main.eff_apply_tip")
        self.eff_apply_btn.clicked.connect(self._apply_efficiency_to_all)
        self.eff.textChanged.connect(self._on_change)
        evl.addWidget(self._tr_label("main.eff_label"))
        evl.addWidget(self.eff)
        evl.addWidget(self.eff_mode)
        evl.addWidget(self.eff_apply_btn)
        evl.addStretch(1)
        # A044: the SHARED curve of curve mode — the fitted one (efficiency
        # dialog) or a built-in preset; a second line, so the panel keeps
        # its width (the description wraps below)
        self.eff_source = QComboBox()
        self.eff_source.addItem("", "")
        for key in efficiency_presets.PRESETS:
            self.eff_source.addItem("", key)
        self.eff_source_info = QLabel("")
        self.eff_source_info.setProperty("role", "hint")
        self.eff_source_info.setWordWrap(True)
        self._tr(self._eff_source_texts)
        self.eff_source.currentIndexChanged.connect(self._on_eff_source_change)
        srcl = QHBoxLayout()
        srcl.addWidget(self._tr_label("main.eff_source_label"))
        srcl.addWidget(self.eff_source)
        srcl.addStretch(1)
        evbox = QVBoxLayout()
        evbox.addLayout(evl)
        evbox.addLayout(srcl)
        evbox.addWidget(self.eff_source_info)
        evg.setLayout(evbox)
        v.addWidget(evg)


        v.addStretch(1)
        scroll.setWidget(inner)
        # Show the full content width at all times: horizontal scrolling is
        # off and the minimum width is derived from the content (table
        # minimum + margins) plus the vertical scrollbar and frame, so it
        # tracks future content changes instead of being hardcoded.
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._left_scroll, self._left_inner = scroll, inner
        self._fit_left_panel()
        return scroll

    def _fit_left_panel(self):
        """The left panel's minimum width from its content — again after a
        language switch, whose words may be wider (A039)."""
        scroll, inner = self._left_scroll, self._left_inner
        scroll.setMinimumWidth(inner.minimumSizeHint().width()
                               + scroll.verticalScrollBar().sizeHint().width()
                               + 2 * scroll.frameWidth())

    def _value_combo(self, values, prefix, keys=None):
        """A combo box of config *values* whose items show
        ``tr(prefix + key)`` — key = the value in lower case with "_" for
        spaces, unless *keys* names them. The data of an item is its value
        (A039: the shown words follow the language, the stored value not)."""
        combo = QComboBox()
        keys = keys or [v.lower().replace(" ", "_") for v in values]
        for value in values:
            combo.addItem(value, value)

        def apply():
            for i, key in enumerate(keys):
                combo.setItemText(i, tr(prefix + key))
        self._tr(apply)
        return combo

    def _right_panel(self):
        w = QWidget(); v = QVBoxLayout(w)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(6)


        # --- preview ---
        prevg = QGroupBox(labels.STATUS["preview"])   # title: _update_engine_label
        self.preview_group = prevg
        pv = QVBoxLayout(prevg)
        pv.setContentsMargins(6, 6, 6, 6)
        pv.setSpacing(6)
        toolbar = QHBoxLayout()
        self.autopreview = QCheckBox(); self.autopreview.setChecked(True)
        self._tr(lambda: self.autopreview.setText(labels.BUTTONS["auto_refresh"]))
        self.autopreview.stateChanged.connect(self._schedule_preview)
        self.autopreview.toggled.connect(self.autorefresh_action.setChecked)
        # "↻" (with a tooltip), not "Refresh": the toolbar must not make
        # the window wider than before A027 (it is its widest row)
        refresh = QPushButton()
        self._tr(lambda: (
            refresh.setText(labels.BUTTONS["refresh"]),
            refresh.setToolTip("%s (%s)" % (labels.ACTIONS["refresh_preview"],
                                            _shortcut_text("Ctrl+Shift+R")))))
        refresh.clicked.connect(self._refresh_preview)
        self.refresh_btn = refresh
        # A027: ONE toolbar for the output — Show plot (window, never a
        # file) · Save plot… (accent: the file) · Export ▾ (data exports,
        # the same actions as Output > Export data)
        # (their tooltips name the engine: _update_engine_label)
        self.show_plot_btn = QPushButton(labels.BUTTONS["show_plot"])
        self.show_plot_btn.setToolTip(labels.TIPS["show_plot"])
        self.show_plot_btn.clicked.connect(self._act_show_plot)
        self.save_plot_btn = QPushButton(labels.BUTTONS["save_plot"])
        self.save_plot_btn.setProperty("accent", "true")
        self.save_plot_btn.setToolTip(labels.TIPS["save_plot"])
        self.save_plot_btn.clicked.connect(lambda _=False: self._act_save_plot())
        self._tr(lambda: (
            self.show_plot_btn.setText(labels.BUTTONS["show_plot"]),
            self.save_plot_btn.setText(labels.BUTTONS["save_plot"])))
        self.export_btn = QPushButton()
        self._tr(lambda: (self.export_btn.setText(labels.BUTTONS["export"]),
                          self.export_btn.setToolTip(labels.TIPS["export_data"])))
        self.export_menu = QMenu(self.export_btn)
        self.export_menu.setToolTipsVisible(True)
        for key in ("export_csv", "export_xlsx", "export_hdtv", "roi_report"):
            self.export_menu.addAction(self._actions[key])
        self.export_menu.addSeparator()
        self.export_menu.addAction(self._actions["metadata"])
        self.export_btn.setMenu(self.export_menu)
        toolbar.addWidget(self.autopreview)
        toolbar.addWidget(refresh)
        toolbar.addStretch(1)
        toolbar.addWidget(self.show_plot_btn)
        toolbar.addWidget(self.save_plot_btn)
        toolbar.addWidget(self.export_btn)
        pv.addLayout(toolbar)

        # The preview "unit" — canvas, floating overlays (full-spectrum inset,
        # fullscreen button) and the marker info line — is one widget, so
        # fullscreen mode can reparent it wholesale and hand it back intact.
        self.preview_unit = QWidget()
        uv = QVBoxLayout(self.preview_unit)
        uv.setContentsMargins(0, 0, 0, 0)
        uv.setSpacing(4)

        self.preview_container = QWidget()
        cv = QVBoxLayout(self.preview_container)
        cv.setContentsMargins(0, 0, 0, 0)
        self.preview_label = _PreviewLabel(self)
        self.preview_label.setObjectName("previewLabel")
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setMinimumHeight(360)
        self.preview_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.preview_label.setMouseTracking(True)
        self.preview_label.installEventFilter(self)
        cv.addWidget(self.preview_label)

        # spectrum selector: a floating overlay down the left edge (the plot
        # keeps its full width beneath it), shown in both preview modes when
        # more than one spectrum is loaded; rides into fullscreen with the unit
        self.spectrum_selector = _SpectrumSelector(
            self, parent=self.preview_container)
        self.spectrum_selector.setFixedWidth(158)
        self._selector = self.spectrum_selector
        self.spectrum_selector.hide()

        self.spectrum_inset = _FullSpectrumInset(
            self.preview_container, palette(self.dark),
            on_user_geometry=self._on_inset_user_geometry)
        self.spectrum_inset.navigate.connect(self._center_view_on_channel)
        self.spectrum_inset.hide()

        self.fullscreen_btn = QPushButton("⛶", self.preview_container)
        self.fullscreen_btn.setObjectName("fullscreenBtn")
        self._tr_tip(self.fullscreen_btn, "main.fullscreen_tip")
        self.fullscreen_btn.setFixedSize(30, 26)
        self.fullscreen_btn.setFocusPolicy(Qt.NoFocus)
        self.fullscreen_btn.clicked.connect(self._toggle_fullscreen)

        # F2 mark/unmark mode badge, floating at the preview's top-left
        self.roi_mode_badge = QLabel("", self.preview_container)
        self.roi_mode_badge.setObjectName("roiModeBadge")
        self.roi_mode_badge.hide()

        self.preview_container.installEventFilter(self)
        uv.addWidget(self.preview_container, 1)

        self.marker_info = QLabel(_MARKER_INFO_BLANK)
        self.marker_info.setObjectName("markerInfo")
        uv.addWidget(self.marker_info)

        pv.addWidget(self.preview_unit, 1)
        self._preview_group_layout = pv
        v.addWidget(prevg, 1)

        # --- ROI analysis ---
        # Shown only while "Display ROI" is checked AND some enabled file has
        # ROIs; refreshed together with the preview (same debounce timer).
        # A row click highlights that ROI in the preview; clicking it again,
        # or clicking the empty area below the rows, removes the highlight.
        self.roi_group = QGroupBox()
        self._tr(lambda: (self.roi_group.setTitle(tr("main.roi_group")),
                          self.roi_group.setToolTip(tr("main.roi_group_tip"))))
        rv = QVBoxLayout(self.roi_group)
        rv.setContentsMargins(6, 6, 6, 6)
        toolrow = QHBoxLayout()
        toolrow.addStretch(1)
        self.roi_decay_btn = self._tr_text(QPushButton(), "main.roi_decay")
        self._tr_tip(self.roi_decay_btn, "main.roi_decay_tip",
                     shortcut=lambda: _shortcut_text(DECAY_SHORTCUT))
        self.roi_decay_btn.clicked.connect(self._act_decay)
        toolrow.addWidget(self.roi_decay_btn)
        self.roi_apply_btn = self._tr_text(QPushButton(), "main.roi_apply")
        self._tr_tip(self.roi_apply_btn, "main.roi_apply_tip")
        self.roi_apply_btn.clicked.connect(self._apply_user_rois_to_all)
        toolrow.addWidget(self.roi_apply_btn)
        # A026: the selected ROI's peak as an own NucDB line
        self.roi_add_line_btn = QPushButton()
        self._tr(lambda: (
            self.roi_add_line_btn.setText(labels.NUCLIDES["add_peak_short"]),
            self.roi_add_line_btn.setToolTip(labels.NUCLIDES["add_peak_tip"])))
        self.roi_add_line_btn.clicked.connect(
            lambda _=False: self._act_add_peak_line())
        toolrow.addWidget(self.roi_add_line_btn)
        rv.addLayout(toolrow)
        t = QTableWidget(0, len(_ROI_COLS))
        self.roi_table = t
        self._tr(lambda: t.setHorizontalHeaderLabels(list(_ROI_COLS)))
        t.verticalHeader().setVisible(False)
        t.verticalHeader().setDefaultSectionSize(22)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        hh = t.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setStretchLastSection(True)
        header_h = hh.sizeHint().height()
        row_h = t.verticalHeader().defaultSectionSize()
        t.setMinimumHeight(header_h + 2 * row_h + 2 * t.frameWidth())
        t.setMaximumHeight(header_h + 6 * row_h + 2 * t.frameWidth() + 4)
        t.cellClicked.connect(self._on_roi_row_clicked)
        t.cellDoubleClicked.connect(self._on_roi_row_double_clicked)
        self._roi_viewport = t.viewport()
        self._roi_viewport.installEventFilter(self)
        rv.addWidget(t)
        v.addWidget(self.roi_group)
        self.roi_group.hide()
        return w

    # ------------------------------------------------------- state <-> widgets
    def _sync_widgets_from_state(self):
        s = self.state.settings
        self._loading = True
        self.xlabel.setText(s.get("xlabel", "Energy [keV]"))
        self.ylabel.setText(s.get("ylabel", "Counts"))
        self.xr1.setText(s.get("xrange1", "")); self.xr2.setText(s.get("xrange2", ""))
        self.yr1.setText(s.get("yrange1", "")); self.yr2.setText(s.get("yrange2", ""))
        self.displayroi.setChecked(bool(s.get("displayroi", True)))
        self.grid.setChecked(bool(s.get("gridcheck", False)))
        self.logscale.setChecked(bool(s.get("logcheck", False)))
        self.divliv.setChecked(bool(s.get("divliv_var", False)))
        self.eff.setText(str(s.get("eff_var", "1")))
        _select_value(self.plotstyle, s.get("plotstyle", "Filled steps"))
        way = s.get("plotway", "Single plot energy")
        _select_value(self.plot_mode, "Multiple plots" if way.startswith("Multiple") else "Single plot")
        _select_value(self.plot_axis, "Channels" if "channels" in way else "Energy")
        # A027: "outputradio"/"outputname" have no field in the window any
        # more — they stay in the settings as loaded (Auto plot reads them;
        # "Save plot…" proposes the name)
        self._sync_eff_mode_combo()
        # A027: engine and automation have their dialogs; the window shows
        # them only (preview title, status bar)
        self._update_engine_label()
        self._update_automation_status()
        self._loading = False

    def _commit_state(self):
        """Pull every main-window field into ``state.settings`` (the driver reads
        from there). The spectrum table already keeps ``state.rows`` current."""
        s = self.state.settings
        s["xlabel"] = self.xlabel.text()
        s["ylabel"] = self.ylabel.text()
        s["xrange1"] = self.xr1.text(); s["xrange2"] = self.xr2.text()
        s["yrange1"] = self.yr1.text(); s["yrange2"] = self.yr2.text()
        s["displayroi"] = self.displayroi.isChecked()
        s["gridcheck"] = self.grid.isChecked()
        s["logcheck"] = self.logscale.isChecked()
        s["divliv_var"] = self.divliv.isChecked()
        s["eff_var"] = self.eff.text() or "1"
        s["plotstyle"] = _combo_value(self.plotstyle)
        s["plotway"] = self._plotway_from_controls()
        s["roicolor"] = self.roicolor_btn.property("color_value")

    # ------------------------------------------------------------- validation
    def _mark_numeric(self, edit):
        from plotspe.core.validation import is_valid_range_bound
        bad = not is_valid_range_bound(edit.text())
        edit.setProperty("invalid", "true" if bad else "false")
        edit.style().unpolish(edit); edit.style().polish(edit)

    def _mark_efficiency(self):
        from plotspe.core.validation import is_valid_efficiency
        bad = not is_valid_efficiency(self.eff.text())
        self.eff.setProperty("invalid", "true" if bad else "false")
        self.eff.style().unpolish(self.eff); self.eff.style().polish(self.eff)
        # "Apply to all" only with a usable value — never "x" into every row
        if getattr(self, "eff_apply_btn", None) is not None:
            self.eff_apply_btn.setEnabled(not bad)

    # ---------------------------------------------------------------- reactions
    def _on_change(self, *_):
        if getattr(self, "_loading", False):
            return
        self._commit_state()
        self._schedule_preview()

    # ------------------------------------------- automation at start (A027)
    def _update_automation_status(self):
        """The discreet status-bar note while an automation is set (it acts
        only at the next start WITH files); a click opens the dialog."""
        mode = automation_mode_of(
            self.state.get("automation_var", NO_AUTOMATION) or NO_AUTOMATION)
        btn = getattr(self, "automation_status", None)
        if btn is None:
            return
        btn.setText("%s: %s" % (labels.STATUS["automation"], mode))
        btn.setToolTip(automation_hint(mode))
        btn.setVisible(mode != NO_AUTOMATION)

    def _open_automation_dialog(self):
        self._commit_state()
        dlg = AutomationDialog(self.state, self)
        if self._exec_dialog(dlg):
            self._update_automation_status()
            self._on_change()

    def _update_engine_label(self):
        """The engine of "Show plot"/"Save plot…" in the preview's title
        (the choice itself is in Plot settings > Engine)."""
        from plotspe.core import plot_engine
        # the engine that really draws: matplotlib also where it stands in
        # for a missing gnuplot (A057) — said here, calmly
        engine = plot_engine.effective(self.state.settings)
        if engine == plot_engine.MATPLOTLIB:      # with its style (A028)
            from plotspe.core import mpl_styles
            engine = labels.STATUS["engine_style"] % (
                engine, mpl_styles.effective(self.state.settings))
        says = labels.STATUS["engine"] % engine
        if plot_engine.stands_in(self.state.settings):
            says = labels.STATUS["engine_stand_in"] % says
        box = getattr(self, "preview_group", None)
        if box is not None:
            box.setTitle("%s  ·  %s" % (labels.STATUS["preview"], says))
        for btn in (getattr(self, "show_plot_btn", None),
                    getattr(self, "save_plot_btn", None)):
            if btn is not None:
                key = "show_plot" if btn is self.show_plot_btn else "save_plot"
                btn.setToolTip("%s (%s)" % (labels.TIPS[key], says))

    def _plotway_from_controls(self):
        """Combine the two plot selectors back into the PLOT_WAYS string the core
        expects, e.g. 'Multiple plots' + 'Channels' -> 'Multiple plots channels'."""
        axis = "channels" if _combo_value(self.plot_axis) == "Channels" else "energy"
        return "%s %s" % (_combo_value(self.plot_mode), axis)

    def _on_plotway_change(self, *_):
        # mirror the tkinter behaviour: switching to channels/energy updates xlabel
        if getattr(self, "_loading", False):
            return
        channels = _combo_value(self.plot_axis) == "Channels"
        if channels and self.xlabel.text() in ("Energy [keV]", ""):
            self.xlabel.setText("Channel")
        elif not channels and self.xlabel.text() in ("Channel", ""):
            self.xlabel.setText("Energy [keV]")
        self._on_change()

    def _on_divliv_change(self, *_):
        # mirror the tkinter behaviour: dividing by livetime updates ylabel
        if getattr(self, "_loading", False):
            return
        # A019 punkt 5: the standard label says "Counts/s" (the plot shows
        # it for "Counts" anyway); "Countrate [1/s]" of before A019 is taken
        # back too
        if self.divliv.isChecked() and self.ylabel.text() in ("Counts", ""):
            self.ylabel.setText("Counts/s")
        elif not self.divliv.isChecked() and self.ylabel.text() in (
                "Counts/s", "Countrate [1/s]", ""):
            self.ylabel.setText("Counts")
        self._on_change()

    def _schedule_preview(self, *_):
        if getattr(self, "autopreview", None) and self.autopreview.isChecked():
            self._preview_timer.start()

    def _emphasis_color_override(self):
        """Colour map dimming non-emphasized spectra in the preview: when the
        user emphasized a subset (via the fullscreen spectrum selector), every
        other enabled file is drawn in a muted grey so its peaks stay visible
        without competing. Empty emphasis -> None -> every spectrum keeps its
        own colour (and the export path is never touched)."""
        if not self._emphasis:
            return None
        dim = palette(self.dark)["dim_spectrum"]
        return {p: dim for p in self.state.enabled_filenames()
                if os.path.abspath(p) not in self._emphasis}

    def _toggle_emphasis(self, path):
        key = os.path.abspath(path)
        if key in self._emphasis:
            self._emphasis.discard(key)
        else:
            self._emphasis.add(key)
        self._selector.update_states()   # in place — never deletes the row
        self._refresh_preview()
        self.preview_label.setFocus()

    def _update_selector(self):
        """Show the left-edge spectrum selector overlay (both preview modes)
        only when there is more than one spectrum to choose between."""
        if self._selector.spectrum_count() > 1:
            self._selector.sync()
            self._selector.show()
            self._place_preview_overlays()
        else:
            self._selector.hide()

    def _refresh_preview(self):
        self._commit_state()
        # drop emphasis on files no longer enabled: an orphaned emphasis would
        # dim every remaining spectrum for good — the selector that could undo
        # it hides itself below two spectra
        if self._emphasis:
            self._emphasis &= {os.path.abspath(p)
                               for p in self.state.enabled_filenames()}
        # curve mode without any curve: the row is divided by its scalar —
        # marked at the row and said in the status bar (A004)
        eff_notes = driver.efficiency_notes(self.state)
        self.table.mark_missing_curves(eff_notes)
        self._update_roi_panel()
        try:
            png = plotting.render_preview_png(
                self.state, highlight=self._roi_highlight,
                color_override=self._emphasis_color_override())
        except Exception as e:
            self._clear_preview(tr("msg.win.preview_error") % i18n.shown(e))
            self.statusBar().showMessage(tr("msg.win.preview_failed"), 4000)
            return
        if png is None:
            self._clear_preview(tr("msg.win.preview_add_file"))
            return
        pix = QPixmap(png)
        if pix.isNull():
            self._clear_preview(tr("msg.win.preview_image_failed"))
            return
        self._preview_src = pix
        self._preview_map = plotting.last_preview_map()
        self._show_scaled_preview()
        self._update_selector()
        self._sync_marker()
        # routine message: it must not wipe out a notice the user still has
        # to read (a refused configuration, a rescued config file)
        if self._notice is None or time.monotonic() >= self._notice[1]:
            # a second x axis that needs a calibration the first spectrum
            # lacks is not drawn — said here instead (A006)
            notes = [i18n.shown(eff_notes[i]) for i in sorted(eff_notes)]
            # an efficiency curve outside its validity range (A062): where
            # ε is extrapolated (shaded in the plot), what stays empty
            eff_outside = driver.eff_outside_note(self.state)
            if eff_outside is not None:
                notes.append(i18n.shown(eff_outside))
            x2_note = driver.x2_note(self.state)
            if x2_note:
                notes.append(x2_note)
            # the second y axis as a conversion (A059): why it is not
            # drawn, and that spectra set to y2 are drawn on y1; the hints
            # of a preset (A060: y1 is a rate already, other live times)
            for y2_note in (driver.y2_note(self.state),
                            driver.y2_rows_note(self.state),
                            driver.y2_preset_note(self.state)):
                if y2_note:
                    notes.append(y2_note)
            if notes:
                self.statusBar().showMessage(" · ".join(notes), 8000)
            else:
                self.statusBar().showMessage(tr("msg.win.preview_updated"), 2000)

    def _clear_preview(self, message):
        """Drop the rendered preview (and with it all click/hover mapping) and
        show a placeholder message instead."""
        self._preview_src = None
        self._preview_map = None
        self._close_roi_popup()
        self.preview_label.unsetCursor()
        self.preview_label.setText(message)
        self._sync_marker()

    def _offsets_active(self):
        """True when a display x- or y-offset per spectrum is set. Such offsets
        shift the plotted curves for readability but make the live ROI analysis
        meaningless, so it is paused while one is active."""
        def _nonzero(key):
            try:
                return float(self.state.get(key) or 0) != 0.0
            except (TypeError, ValueError):
                return False
        return _nonzero("offset_var") or _nonzero("xoffset_var")

    def _update_roi_panel(self):
        """Refresh the ROI-analysis table from the driver; hide the panel when
        "Display ROI" is off, no enabled file has ROIs, or a display offset is
        active (the offset distorts the counts, so the analysis is paused with a
        warning). Runs only from ``_refresh_preview``, so it shares the preview's
        debounce. A highlight whose ROI vanished is dropped."""
        rows = []
        offsets = self._offsets_active()
        if self.displayroi.isChecked() and not offsets:
            try:
                rows = driver.roi_analysis(self.state)
            except Exception:
                traceback.print_exc()
        if self.displayroi.isChecked() and offsets:
            self.statusBar().showMessage(tr("msg.win.roi_paused"), 6000)
        self._roi_rows = rows
        self._roi_hit_ranges = self._build_roi_hit_ranges()
        keys = [_roi_key(r) for r in rows]
        if self._roi_highlight is not None and self._roi_highlight not in keys:
            self._roi_highlight = None
            self._close_roi_popup()
        if not rows:
            self.roi_group.hide()
            self.roi_table.setRowCount(0)
            return
        self._roi_table_loading = True
        t = self.roi_table
        muted = t.palette().color(QPalette.Disabled, QPalette.Text)
        t.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, text in enumerate(_roi_cells(row)):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                if c >= 4:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                t.setItem(r, c, item)
            t.item(r, 0).setToolTip(row["path"])
            if row.get("shown", True) is False:
                # the spectrum's ROI switch is off (A030): still analysed,
                # but not coloured in the plot — greyed, with the reason
                for c in range(t.columnCount()):
                    t.item(r, c).setForeground(muted)
                t.item(r, 0).setToolTip(
                    row["path"] + "\n" + labels.TABLE["roi_hidden_note"])
            t.item(r, 8).setToolTip(tr("main.roi_centroid_tip",
                                       ch=row["centroid_ch"]))
            if row["fwhm_ch"] is not None:
                t.item(r, 9).setToolTip(tr("main.roi_fwhm_tip",
                                           fwhm=row["fwhm_ch"]))
            if row.get("efficiency") is not None:
                t.item(r, 11).setToolTip(tr("main.roi_net_eff_tip",
                                            eff=row["efficiency"]))
        t.clearSelection()
        if self._roi_highlight in keys:
            t.selectRow(keys.index(self._roi_highlight))
        self._roi_table_loading = False
        self.roi_group.show()

    def _on_roi_row_clicked(self, row, _col=0):
        if self._roi_table_loading or not (0 <= row < len(self._roi_rows)):
            return
        r = self._roi_rows[row]
        key = _roi_key(r)
        if key == self._roi_highlight:
            self._roi_highlight = None
            self.roi_table.clearSelection()
        else:
            self._roi_highlight = key
        self._refresh_preview()

    def _on_roi_row_double_clicked(self, row, _col=0):
        """A double-click on an ROI-panel row opens the decay dialog for
        that ROI (A008)."""
        if self._roi_table_loading or not (0 <= row < len(self._roi_rows)):
            return
        self._roi_highlight = _roi_key(self._roi_rows[row])
        self._open_decay(_decay_area_from_roi(self._roi_rows[row]))

    def _show_scaled_preview(self):
        """Fit the source pixmap to the label, sharp on HiDPI screens.

        The scaled target is computed in device pixels (label size × device
        pixel ratio) and the ratio is set on the result, so any source
        resolution renders crisply without assumptions about the PNG size."""
        src = self._preview_src
        if src is None or src.isNull():
            return
        dpr = self.preview_label.devicePixelRatioF() or 1.0
        scaled = src.scaled(self.preview_label.size() * dpr,
                            Qt.KeepAspectRatio, Qt.SmoothTransformation)
        scaled.setDevicePixelRatio(dpr)
        self.preview_label.setPixmap(scaled)

    # ------------------------------------------------- preview ROI hit-testing
    def _build_roi_hit_ranges(self):
        """Per ROI-analysis row, the x interval it spans on the preview's
        x axis — channels, or keV via the row's carry-over calibration (the
        same coefficients the plotlines and the highlight rectangle use) —
        in panel order."""
        channels = "channels" in (self.state.get("plotway") or "")
        ranges = []
        for row in self._roi_rows:
            if row.get("shown", True) is False:
                continue        # not drawn (row's ROI switch off, A030)
            if channels:
                x1, x2 = float(row["lo"]), float(row["hi"])
            else:
                x1 = channel_to_kev(row["lo"], row["koeff"])
                x2 = channel_to_kev(row["hi"], row["koeff"])
            ranges.append((min(x1, x2), max(x1, x2), row))
        return ranges

    def _pixmap_geometry(self):
        """The displayed preview pixmap's geometry in label coordinates:
        ``(ox, oy, sx, sy)`` — the label position of the PNG's top-left
        corner and the label-pixels-per-PNG-pixel scale — or None while
        nothing is rendered. On HiDPI screens the displayed logical size is
        the pixmap's device size divided by its devicePixelRatio; QLabel
        centres that within the label. The click mapping
        (:meth:`_png_pixel_at`) and the marker painting
        (:meth:`_marker_line_geometry`) both derive their geometry HERE, so
        the two directions can never disagree."""
        if self._preview_src is None:
            return None
        pm = self.preview_label.pixmap()
        if pm is None or pm.isNull():
            return None
        dpr = pm.devicePixelRatio() or 1.0
        disp_w = pm.width() / dpr
        disp_h = pm.height() / dpr
        return ((self.preview_label.width() - disp_w) / 2.0,
                (self.preview_label.height() - disp_h) / 2.0,
                disp_w / self._preview_src.width(),
                disp_h / self._preview_src.height())

    def _png_pixel_at(self, posf):
        """PNG pixel under a preview-label position, or None (nothing rendered,
        or the position lies in the letterbox around the scaled pixmap).
        Derived from the currently displayed pixmap and the label's size, so it
        stays correct across label resizes without any re-render."""
        if self._preview_map is None:
            return None
        geo = self._pixmap_geometry()
        if geo is None:
            return None
        ox, oy, sx, sy = geo
        x = (posf.x() - ox) / sx
        y = (posf.y() - oy) / sy
        if not (0 <= x < self._preview_src.width()
                and 0 <= y < self._preview_src.height()):
            return None
        return x, y

    def _roi_at_label_pos(self, posf):
        """The ROI-analysis row under a preview-label position, or None when
        the position lies outside the plot area or over no ROI. When ROIs of
        several files overlap at that x, the topmost panel row (plot order)
        wins — ties are resolved exactly like the panel lists them."""
        png = self._png_pixel_at(posf)
        if png is None:
            return None
        m = self._preview_map
        if not m.contains(*png):
            return None
        x = m.x_at(png[0])
        for x1, x2, row in self._roi_hit_ranges:
            if x1 <= x <= x2:
                return row
        return None

    def _update_preview_cursor(self, posf):
        if self._roi_at_label_pos(posf) is not None:
            self.preview_label.setCursor(Qt.PointingHandCursor)
        else:
            self.preview_label.unsetCursor()

    def _on_preview_clicked(self, posf):
        """Maestro-style preview interaction: a single left click in the plot
        area ALWAYS puts the marker on the clicked channel — ROI highlighting
        is toggled via the ROI-panel rows instead. The value card only opens
        on double-click; the press half of a double-click runs through here
        first, so the card key seen at press time is kept for
        :meth:`_on_preview_double_clicked`'s close-toggle."""
        if self._preview_map is None:
            return
        popup = self._roi_popup
        self._popup_key_at_press = (popup.key if popup is not None
                                    and popup.isVisible() else None)
        self._close_roi_popup()
        ch = self._channel_at_label_pos(posf)
        if ch is not None:
            self._set_marker(ch, ensure_visible=False)

    def _on_preview_double_clicked(self, posf):
        """Open the value card for the double-clicked ROI (and make sure it is
        highlighted + selected in the panel). A second double-click on the ROI
        whose card was showing closes it instead: the press half already hid
        the card and toggled the highlight off, so it is only kept closed."""
        if self._preview_map is None:
            return
        row = self._roi_at_label_pos(posf)
        if row is None:
            return
        key = _roi_key(row)
        if self._popup_key_at_press == key:
            return
        if self._roi_highlight != key:
            self._roi_highlight = key
            self._refresh_preview()
        self._show_roi_popup(row, self.preview_label.mapToGlobal(posf.toPoint()))

    # -------------------------------------------------- marker (Maestro-style)
    def _channels_mode(self) -> bool:
        return "channels" in (self.state.get("plotway") or "")

    def _selected_row_path(self):
        """Path of the table row the user selected, if it is an enabled,
        non-empty row — the marker's reference spectrum. None falls back to
        the first enabled file (inside ``driver.spectrum_view``)."""
        r = self.table.table.currentRow()
        if 0 <= r < len(self.state.rows):
            row = self.state.rows[r]
            if row.enabled and row.file_path.strip():
                return row.file_path
        return None

    def _on_table_selection(self):
        self._sync_marker()

    def _sync_marker(self):
        """Recompute the marker's reference spectrum (selected table row,
        else first enabled file) and refresh every client-side overlay."""
        view = None
        try:
            view = driver.spectrum_view(self.state, self._selected_row_path())
        except Exception:
            traceback.print_exc()
        if view is not None and not view["counts"]:
            view = None
        self._marker_ref = view
        if view is None:
            self._marker_ch = None
            self.spectrum_inset.hide()
            if self._roi_edit_mode is not None:
                # without a reference spectrum F2 is dead — leave the mode,
                # or the badge floats over an empty preview forever
                self._roi_edit_mode = None
                self.roi_mode_badge.hide()
        else:
            last = len(view["counts"]) - 1
            self._marker_ch = (0 if self._marker_ch is None
                               else min(self._marker_ch, last))
            self.spectrum_inset.set_data(view["counts"])
            self.spectrum_inset.show()
            self.spectrum_inset.raise_()
            # badge and ⛶ button stay on top — the inset can be dragged over
            self.roi_mode_badge.raise_()
            self.fullscreen_btn.raise_()
        self._update_marker_overlays()

    def _update_marker_overlays(self):
        """Client-side refresh after a marker/view change: info line, inset
        view box and the marker line repaint — no gnuplot involved."""
        self._update_marker_info()
        if self._marker_ref is not None:
            lo, hi, _ = self._visible_channel_span()
            self.spectrum_inset.set_view(lo, hi)
        self.preview_label.update()

    def _update_marker_info(self):
        """`Marker: <channel>  <energy> keV  <counts> Cnts` — the energy part
        only when the reference spectrum's carry-over calibration is real."""
        ref, ch = self._marker_ref, self._marker_ch
        if ref is None or ch is None:
            # a no-break space, not "": an empty QLabel reports a different
            # height than one with text (Windows: 14 vs 12 px), so every
            # marker set/clear would nudge the preview layout by 2 px
            self.marker_info.setText(_MARKER_INFO_BLANK)
            return
        parts = ["Marker: {:,}".format(ch)]
        if ref["calibrated"]:
            parts.append("%.2f keV" % channel_to_kev(ch, ref["koeff"]))
        counts = ref["counts"][ch]
        parts.append(("{:,}".format(int(counts)) if float(counts).is_integer()
                      else "%.4g" % counts) + " Cnts")
        self.marker_info.setText("  ".join(parts))

    def _set_marker(self, ch, ensure_visible=True):
        ref = self._marker_ref
        if ref is None:
            return
        last = len(ref["counts"]) - 1
        self._marker_ch = max(0, min(int(round(float(ch))), last))
        if ensure_visible:
            self._ensure_marker_visible()
        self._update_marker_overlays()

    def _visible_channel_span(self):
        """Currently visible x window as ``(lo, hi, zoomed)`` in CHANNELS of
        the reference spectrum. Sources, in order: the xrange fields (what
        the next render will use — immune to the preview debounce), the last
        render's GPVAL x range, the full spectrum."""
        ref = self._marker_ref
        last = float(len(ref["counts"]) - 1) if ref else 0.0
        koeff = ref["koeff"] if ref else (0.0, 1.0, 0.0)
        channels = self._channels_mode()

        def to_channels(x1, x2):
            if not channels:
                x1, x2 = _kev_to_channel(x1, koeff), _kev_to_channel(x2, koeff)
            lo, hi = sorted((float(x1), float(x2)))
            return max(lo, 0.0), min(hi, last)

        try:
            x1, x2 = float(self.xr1.text()), float(self.xr2.text())
        except ValueError:
            pass
        else:
            lo, hi = to_channels(x1, x2)
            if hi > lo:
                return lo, hi, True
        m = self._preview_map
        if m is not None:
            lo, hi = to_channels(m.x_min, m.x_max)
            if hi > lo:
                return lo, hi, False
        return 0.0, max(last, 1.0), False

    def _ensure_marker_visible(self):
        """Maestro pan: when the marker walks outside a zoomed x window the
        window shifts to re-centre on the marker (width kept)."""
        ch = self._marker_ch
        if ch is None or self._marker_ref is None:
            return
        lo, hi, zoomed = self._visible_channel_span()
        if zoomed and not (lo - 1e-9 <= ch <= hi + 1e-9):
            self._center_view_on_channel(ch)

    def _clamped_window(self, center, width):
        """(lo, hi) channel window of ``width`` centred on ``center``, shifted
        and clamped into the reference spectrum's floor..last range — the
        floor is channel 0, on a log x axis the first channel with a
        positive axis value (A014: never a 0 in the field)."""
        last = float(len(self._marker_ref["counts"]) - 1)
        floor = self._x_floor_channel()
        width = max(min(width, last - floor), 1.0)
        lo = center - width / 2.0
        hi = center + width / 2.0
        if lo < floor:
            hi -= lo - floor
            lo = floor
        if hi > last:
            lo -= hi - last
            hi = last
        return max(lo, floor), hi

    def _axis_of_channel(self, ch):
        """Axis value (channels or keV of the reference calibration) of a
        channel of the reference spectrum."""
        if self._channels_mode():
            return float(ch)
        return channel_to_kev(ch, self._marker_ref["koeff"])

    def _channel_of_axis(self, x):
        """Inverse of :meth:`_axis_of_channel` (fractional channel)."""
        if self._channels_mode():
            return float(x)
        return _kev_to_channel(x, self._marker_ref["koeff"])

    def _x_floor_channel(self):
        """Lowest channel an x window may start at: 0 — while the preview
        has a log x axis, the first channel whose axis value is positive
        (channel 1 on a channel plot), because 0 or less has no place on it
        (A014)."""
        m = self._preview_map
        if m is None or not m.logx or self._marker_ref is None:
            return 0.0
        last = len(self._marker_ref["counts"]) - 1
        for ch in range(last + 1):
            if self._axis_of_channel(ch) > 0:
                return float(ch)
        return float(last)

    def _center_view_on_channel(self, ch):
        """Shift the zoomed x window (width kept) so ``ch`` sits at its
        centre — keypad 5 and the full-spectrum-inset click. A no-op without
        a zoomed window (nothing to shift)."""
        ref = self._marker_ref
        if ref is None:
            return
        lo, hi, zoomed = self._visible_channel_span()
        if not zoomed:
            return
        self._write_xrange(*self._clamped_window(float(ch), hi - lo),
                           reverse=self._x_reversed())

    def _x_reversed(self):
        """True while the x axis is mirrored (larger value on the left):
        the range fields typed that way — or, without two usable numbers in
        them, the rendered picture (``PreviewMap``: gnuplot's left end is
        ``x_min``). The zoom keys, keypad 5 and the inset click keep the
        orientation like the wheel does (A018)."""
        try:
            x1, x2 = float(self.xr1.text()), float(self.xr2.text())
        except ValueError:
            pass
        else:
            if x1 != x2 and math.isfinite(x1) and math.isfinite(x2):
                return x1 > x2
        m = self._preview_map
        return m is not None and m.x_min > m.x_max

    def _write_xrange(self, ch_lo, ch_hi, reverse=False, anchor=None):
        """Put a channel window into the xrange fields, in the axis unit the
        plot uses (channels or keV via the reference calibration) — that is
        what triggers the debounced re-render; overlays update immediately.
        *reverse* writes the larger value first (a mirrored x axis the user
        typed that way, kept by the wheel — A014 — and by the
        keys and the inset click, A018). With
        *anchor* = ``(frac, log)`` (the wheel) channels are written whole
        only where that keeps the point under the pointer
        (:func:`zoom.channel_texts`); the keys write whole channels."""
        if self._channels_mode() and anchor is not None:
            t1, t2 = zoom.channel_texts(ch_lo, ch_hi, *anchor)
        elif self._channels_mode():
            t1, t2 = str(int(round(ch_lo))), str(int(round(ch_hi)))
        else:
            k = self._marker_ref["koeff"]
            x1, x2 = channel_to_kev(ch_lo, k), channel_to_kev(ch_hi, k)
            if x2 < x1:
                x1, x2 = x2, x1
            t1, t2 = "%.6g" % x1, "%.6g" % x2
        if reverse:
            t1, t2 = t2, t1
        self.xr1.setText(t1)
        self.xr2.setText(t2)
        self._update_marker_overlays()

    def _zoom_x(self, factor):
        """Horizontal zoom: halve the window centred on the marker (in) or
        double it around the current centre (out), clamped to the spectrum."""
        ref = self._marker_ref
        if ref is None:
            return
        lo, hi, _ = self._visible_channel_span()
        width = max(hi - lo, 1.0)
        if factor < 1.0:
            width = max(width * factor, float(_MIN_X_WINDOW))
            center = (float(self._marker_ch) if self._marker_ch is not None
                      else (lo + hi) / 2.0)
        else:
            width = width * factor
            center = (lo + hi) / 2.0
        self._write_xrange(*self._clamped_window(center, width),
                           reverse=self._x_reversed())

    def _preview_wheel(self, ev) -> bool:
        """Mouse-wheel zoom over the preview (A014): the wheel zooms x about
        the point under the pointer, Ctrl+wheel (macOS: ⌘) the y full scale
        like ↑↓. Only over the plot area of a rendered preview with a
        reference spectrum; returns False (event not consumed) otherwise —
        and for a purely horizontal wheel/touchpad swipe."""
        if self._preview_map is None or self._marker_ref is None:
            return False
        delta = ev.angleDelta().y()
        if delta == 0 and ev.angleDelta().x() == 0:
            # no angle at all: a pixel-only touchpad delta, one pixel taken
            # as one eighth of a degree
            delta = ev.pixelDelta().y()
        if delta == 0:
            return False
        png = self._png_pixel_at(ev.position())
        m = self._preview_map
        if png is None or not m.contains(*png):
            return False
        factor = zoom.wheel_factor(delta)
        if ev.modifiers() & Qt.ControlModifier:
            self._wheel_zoom_y(factor)
        else:
            frac = (png[0] - m.left) / (m.right - m.left)
            self._wheel_zoom_x(frac, factor)
        return True

    def _wheel_axis_window(self):
        """The visible x window the wheel zooms, as ``(left, right)`` in AXIS
        units (channels or keV; left > right on a mirrored axis):
        - the unrounded window of the previous wheel event while the fields
          still show exactly what it wrote (fine touchpad steps
          must neither get stuck at whole channels nor let the anchor drift);
        - else the range fields while both hold numbers — the last written
          state, so fast wheeling builds on it and not on the older picture
          (the render is debounced); on a log x axis not while one of them
          is 0 or less (gnuplot draws something else then);
        - else the rendered axis range."""
        m = self._preview_map
        texts = (self.xr1.text(), self.xr2.text())
        memo = self._wheel_x_memo
        if memo is not None and memo[0] == texts:
            return memo[1]
        try:
            x1, x2 = float(texts[0]), float(texts[1])
        except ValueError:
            pass
        else:
            if (x2 != x1 and math.isfinite(x1) and math.isfinite(x2)
                    and not (m.logx and min(x1, x2) <= 0)):
                return x1, x2
        return m.x_min, m.x_max

    def _wheel_zoom_x(self, frac, factor):
        """x zoom about the pointer at *frac* (0..1 across the plot area):
        :func:`zoom.wheel_window` keeps the axis value there in place (log
        x: in log space) and the window on the reference spectrum — zooming
        in narrows instead of shifting, the lower end never
        goes to 0 or below on a log axis. Then the minimum window of the
        zoom keys (``_MIN_X_WINDOW`` channels, grown about the pointer) and
        the fields are written in the plot's unit (re-render through the
        debounce); the unrounded result is remembered for the next event."""
        m = self._preview_map
        left, right = self._wheel_axis_window()
        rev = left > right
        lo, hi = (right, left) if rev else (left, right)
        f = 1.0 - frac if rev else frac
        last = float(len(self._marker_ref["counts"]) - 1)
        bounds = sorted((self._axis_of_channel(self._x_floor_channel()),
                         self._axis_of_channel(last)))
        nlo, nhi = zoom.wheel_window(lo, hi, f, factor, bounds, log=m.logx)
        ch_lo, ch_hi = sorted((self._channel_of_axis(nlo),
                               self._channel_of_axis(nhi)))
        if ch_hi - ch_lo < _MIN_X_WINDOW:
            ch_a = self._channel_of_axis(zoom.value_at(lo, hi, f, log=m.logx))
            ch_lo, ch_hi = zoom.widen_to(ch_lo, ch_hi, float(_MIN_X_WINDOW),
                                         ch_a)
            ch_lo, ch_hi = self._clamped_window((ch_lo + ch_hi) / 2.0,
                                                ch_hi - ch_lo)
            nlo, nhi = sorted((self._axis_of_channel(ch_lo),
                               self._axis_of_channel(ch_hi)))
        self._write_xrange(ch_lo, ch_hi, reverse=rev, anchor=(f, m.logx))
        self._wheel_x_memo = ((self.xr1.text(), self.xr2.text()),
                              (nhi, nlo) if rev else (nlo, nhi))

    def _wheel_zoom_y(self, factor):
        """Ctrl+wheel: the y full scale (yrange max) times *factor*, within
        ``_Y_SCALE_MIN .. _Y_SCALE_MAX`` and rounded to whole counts — the
        rule of ↑↓ in finer steps; the y min field is left alone. While
        every plotted spectrum is on y2 the y1 axis is switched off (A015);
        then the visible axis is y2 and its range max (Plot settings)
        is scaled instead (A017)."""
        memo = self._wheel_y_memo
        text = self._y_max_text()
        cur = (memo[1] if memo is not None and memo[0] == text
               else self._y_full_scale())
        floor = self._y_min_value()
        new = zoom.scale_full_scale(cur, factor, _Y_SCALE_MIN, _Y_SCALE_MAX,
                                    floor)
        if floor is not None and round(new) <= floor < cur:
            return          # whole counts would meet the set minimum (A018)
        self._write_y_max(str(int(round(new))))
        # the unrounded value carries on while the field shows what was
        # written (fine steps on a small full scale)
        self._wheel_y_memo = (self._y_max_text(), new)

    def _y_zoom_on_y2(self):
        """True when the y zoom (↑↓, Ctrl+wheel) acts on y2: every plotted
        spectrum is on y2, so the y1 axis is switched off (A015) and y2 is
        the axis one sees (A017)."""
        return driver.all_on_y2(self.state)

    def _y_max_text(self):
        """The range max the y zoom works on: the *y range* max field — or,
        while every spectrum is on y2, the y2 range max setting."""
        if self._y_zoom_on_y2():
            return str(self.state.get("y2range2", "") or "")
        return self.yr2.text()

    def _y_min_value(self):
        """The set minimum of the axis the y zoom works on (the *y range*
        min field, or the y2 range min setting while every spectrum is on
        y2) as a number — None while blank, ``*`` or not a number. The zoom
        never brings the maximum down to it (A018: the axis would flip)."""
        text = (str(self.state.get("y2range1", "") or "")
                if self._y_zoom_on_y2() else self.yr1.text())
        try:
            v = float(text)
        except ValueError:
            return None
        return v if math.isfinite(v) else None

    def _write_y_max(self, text):
        """Write the y zoom's result: the *y range* max field (re-render via
        its change signal) — or the y2 range max setting (Plot settings
        → Second y axis), then re-render and say where it went."""
        if not self._y_zoom_on_y2():
            self.yr2.setText(text)
            return
        self.state.set("y2range2", text)
        self._schedule_preview()
        self.statusBar().showMessage(tr("msg.win.y2_max") % text, 4000)

    def _full_view(self):
        """Alt+F7: clear all four range fields -> full autoscaled view."""
        for field in (self.xr1, self.xr2, self.yr1, self.yr2):
            field.setText("")
        self._update_marker_overlays()

    def _visible_counts_max(self):
        """Maximum plotted y value (livetime/efficiency/offset applied, like
        the rendered plot) over the visible channel window, across all
        enabled spectra."""
        files = self.state.enabled_filenames()
        if not files:
            return None
        lo, hi, _ = self._visible_channel_span()
        ilo = max(int(math.ceil(lo - 1e-9)), 0)
        ihi = int(math.floor(hi + 1e-9))
        try:
            cols = driver.build_data_columns(self.state, files)
        except Exception:
            return None
        best = None
        for col in cols:
            for v in col[ilo:ihi + 1]:
                f = float(v)
                if f != f:          # an empty channel (no usable ε, A062)
                    continue
                if best is None or f > best:
                    best = f
        return best

    def _scale_y(self, factor):
        """Vertical full scale (the yrange max field; the min field is left
        alone): halving grows the peaks, doubling shrinks them, clamped to
        Maestro's 32 .. 2**30. An empty field starts from the Maestro-style
        power-of-two step above the visible maximum. plotSPE adaptation:
        Maestro's vertical zoom is display-only, but here the preview IS the
        plot state, so the value lands in yrange and re-renders (debounced).
        While every spectrum is on y2 it is the y2 range max (A017).
        """
        cur = self._y_full_scale()
        floor = self._y_min_value()
        if factor > 1 and self._y_axis_flipped(floor):
            # the max is already at or below the min (set by hand): ↓ does
            # not write another flipped max either (A021 Punkt 4)
            axis = "y2" if self._y_zoom_on_y2() else "y"
            self._notify(tr("msg.win.y_max_flipped")
                         % (axis, self._y_max_text(), axis, floor), 6000)
            return
        new = zoom.scale_full_scale(cur, factor, _Y_SCALE_MIN, _Y_SCALE_MAX)
        # whole counts (A020: 10001 -> "5000.5" just
        # above a minimum of 5000); a step in that would reach the set
        # minimum leaves the axis as it is and says why (A018: no flip)
        rounded = int(round(new))
        if floor is not None and rounded <= floor and new < cur:
            self._y_floor_notice("%g" % cur, floor)
            return
        self._write_y_max(str(rounded))

    def _y_axis_flipped(self, floor):
        """True when the set range max (a number) is at or below the set
        range min *floor*: the axis is upside down already (A021 Punkt 4)."""
        if floor is None:
            return False
        try:
            top = float(self._y_max_text())
        except ValueError:
            return False
        return math.isfinite(top) and top <= floor

    def _y_floor_notice(self, kept, floor):
        """Status message: the y zoom (↑, *) left the range max at *kept*
        because the new maximum would not lie above the set minimum *floor*
        (the axis would turn upside down, A020)."""
        axis = "y2" if self._y_zoom_on_y2() else "y"
        self._notify(tr("msg.win.y_max_floor") % (axis, kept, axis, floor),
                     6000)

    def _y_full_scale(self):
        """The y full scale the vertical zoom starts from: the yrange max
        field — or, while it is empty (autoscale), the Maestro-style
        power-of-two step above the visible maximum. While every spectrum
        is on y2 the y2 range max (A017)."""
        try:
            v = float(self._y_max_text())
            if v > 0:
                return v
        except ValueError:
            pass
        mx = self._visible_counts_max() or 1.0
        cur = float(_Y_SCALE_MIN)
        while cur < mx and cur < _Y_SCALE_MAX:
            cur *= 2.0
        return cur

    def _auto_scale_y(self):
        """Keypad *: yrange max = visible counts maximum + ~5 % headroom
        (rounded), log scale off — Maestro's Auto behaviour. While every
        spectrum is on y2 the y2 range max and the y2 log scale (Advanced
        settings), like ↑↓ (A018)."""
        mx = self._visible_counts_max()
        if mx is None or mx <= 0:
            return
        top = max(int(round(mx * 1.05)), 1)
        floor = self._y_min_value()
        if floor is not None and top <= floor:
            # the visible data lie below the set minimum: a max under the
            # min would flip the axis (A020) — the
            # axis (and its log scale) stays as it is
            self._y_floor_notice(self._y_max_text() or "*", floor)
            return
        if self._y_zoom_on_y2():
            self.state.set("logy2", False)
        else:
            self.logscale.setChecked(False)
        self._write_y_max(str(top))

    def _toggle_y_log(self):
        """Keypad /: the log scale of y1 (*Logscale y*) — or, while every
        spectrum is on y2, the y2 log scale of Plot settings (A018)."""
        if not self._y_zoom_on_y2():
            self.logscale.toggle()
            return
        on = self.state.get("logy2", False) is not True
        self.state.set("logy2", on)
        self._schedule_preview()
        self.statusBar().showMessage(
            tr("msg.win.logscale_y2_on" if on else "msg.win.logscale_y2_off"),
            4000)

    def _marker_roi_rows(self):
        """ROI-analysis rows of the reference spectrum, sorted by start
        channel (recomputed on demand while the ROI panel is hidden)."""
        ref = self._marker_ref
        if ref is None:
            return []
        rows = self._roi_rows
        if not rows:
            try:
                rows = driver.roi_analysis(self.state)
            except Exception:
                return []
        return sorted((r for r in rows if r["path"] == ref["path"]),
                      key=lambda r: r["lo"])

    def _roi_jump(self, forward):
        """Shift+←/→: jump the marker to the start of the next ROI / the end
        of the previous ROI of the reference spectrum."""
        ch = self._marker_ch
        if ch is None:
            return
        rows = self._marker_roi_rows()
        if forward:
            starts = [r["lo"] for r in rows if r["lo"] > ch]
            if starts:
                self._set_marker(min(starts))
        else:
            ends = [r["hi"] for r in rows if r["hi"] < ch]
            if ends:
                self._set_marker(max(ends))

    # ---------------------------------------------- user ROIs (Maestro-style)
    def _after_user_roi_change(self, message=None):
        """Persist + repaint after any user-ROI mutation: the mapping goes to
        the modern store immediately (named sessions carry their own copy),
        and preview + ROI panel refresh through the usual debounce."""
        config_bridge.set_user_rois(self.state.user_rois)
        if message:
            self.statusBar().showMessage(message, 4000)
        self._schedule_preview()

    def _insert_user_roi(self):
        """Insert (or I — Mac keyboards usually have no Insert key): create a
        user ROI around the marker on the reference spectrum. Sizing per
        :func:`_insert_roi_interval` (peak search + 3×FWHM adaptation)."""
        ref, ch = self._marker_ref, self._marker_ch
        if ref is None or ch is None:
            return
        lo, hi = _insert_roi_interval(ref["counts"], ch)
        self.state.add_user_roi(ref["path"], lo, hi)
        self._after_user_roi_change(tr("msg.win.roi_added") % (lo, hi))

    def _delete_user_roi_at_marker(self):
        """Delete/Backspace in the preview: remove the user ROI under the
        marker. File ROIs ($ROI blocks inside the .spe) are NEVER modified —
        the measurement files are read-only; with the marker in one of them
        the status bar says so instead."""
        ref, ch = self._marker_ref, self._marker_ch
        if ref is None or ch is None:
            return
        interval = self.state.user_roi_at(ref["path"], ch)
        if interval is not None:
            self.state.remove_user_roi(ref["path"], interval)
            self._after_user_roi_change(tr("msg.win.roi_removed") % interval)
            return
        try:
            file_rois = parse_and_merge_intervals(find_roi(ref["path"]))
        except OSError:
            self.statusBar().showMessage(
                tr("msg.win.file_unreadable") % os.path.basename(ref["path"]),
                4000)
            return
        for pair in file_rois:
            lo, hi = (int(v) for v in pair.split())
            if lo <= ch <= hi:
                self.statusBar().showMessage(tr("msg.win.file_rois_readonly"),
                                             4000)
                return

    def _cycle_roi_edit_mode(self):
        """F2 cycles the ROI marking mode Off -> Mark -> UnMark (Maestro's
        marker-based ROI painting): in Mark, every channel the ←/→ marker
        enters becomes a user-ROI bit; UnMark clears bits (user bits only).
        A badge floats at the preview's top-left while a mode is active."""
        order = (None, "mark", "unmark")
        self._roi_edit_mode = order[
            (order.index(self._roi_edit_mode) + 1) % len(order)]
        mode = self._roi_edit_mode
        if mode is None:
            self.roi_mode_badge.hide()
            self.statusBar().showMessage(tr("main.roi_off"), 3000)
            return
        text = self._roi_mode_text()
        self.roi_mode_badge.setText(text)
        self.roi_mode_badge.adjustSize()
        self.roi_mode_badge.show()
        self._place_preview_overlays()
        self.statusBar().showMessage(text, 3000)

    def _roi_mode_text(self):
        """The badge text of the F2 mode in the current language."""
        return tr("main.roi_mark" if self._roi_edit_mode == "mark"
                  else "main.roi_unmark")

    def _paint_roi_span(self, ch_from, ch_to):
        """Apply the active mark/unmark mode to EVERY channel between two
        marker positions (inclusive) — accelerated ``_arrow_step`` jumps
        cover the whole skipped range, not just the landing channels."""
        ref = self._marker_ref
        if ref is None or self._roi_edit_mode is None:
            return
        lo, hi = sorted((int(ch_from), int(ch_to)))
        if self._roi_edit_mode == "mark":
            self.state.add_user_roi(ref["path"], lo, hi)
        else:
            self.state.remove_user_roi_channels(ref["path"], lo, hi)
        self._after_user_roi_change()

    def _apply_user_rois_to_all(self):
        """Copy the reference spectrum's user ROIs onto every other enabled
        spectrum, merging with the user ROIs already there."""
        self._commit_state()
        ref = self._marker_ref
        if ref is None:
            self.statusBar().showMessage(tr("msg.win.no_reference"), 4000)
            return
        src = self.state.user_rois_for(ref["path"])
        if not src:
            self.statusBar().showMessage(tr("msg.win.no_user_rois"), 4000)
            return
        n = 0
        ref_key = user_roi_key(ref["path"])
        for path in self.state.enabled_filenames():
            if user_roi_key(path) == ref_key:
                continue
            for lo, hi in src:
                self.state.add_user_roi(path, lo, hi)
            n += 1
        self._after_user_roi_change(
            tr("msg.win.rois_applied")
            % (len(src), _plural(len(src), "msg.win.plural_s"),
               n, _plural(n, "msg.win.plural_spectrum")))

    def _clear_user_rois(self):
        """Remove every user ROI of the reference spectrum."""
        ref = self._marker_ref
        if ref is None:
            self.statusBar().showMessage(tr("msg.win.no_reference"), 4000)
            return
        n = len(self.state.user_rois_for(ref["path"]))
        self.state.clear_user_rois(ref["path"])
        self._after_user_roi_change(
            tr("msg.win.rois_cleared") % (n, _plural(n, "msg.win.plural_s")))

    def _clear_user_rois_all(self):
        """Remove the user ROIs of every enabled spectrum (entries of files
        that are not loaded stay in the store)."""
        self._commit_state()
        n = 0
        for path in self.state.enabled_filenames():
            n += len(self.state.user_rois_for(path))
            self.state.clear_user_rois(path)
        self._after_user_roi_change(
            tr("msg.win.rois_cleared_all") % (n, _plural(n, "msg.win.plural_s")))

    # ------------------------------------------- ⇧drag rubber band (mark ROI)
    def _clamp_to_plot(self, posf):
        """The label position clamped into the rendered plot area (via the
        shared :meth:`_pixmap_geometry` + preview map), or None while nothing
        is rendered."""
        geo = self._pixmap_geometry()
        m = self._preview_map
        if geo is None or m is None:
            return None
        ox, oy, sx, sy = geo
        px = min(max((posf.x() - ox) / sx, m.left), m.right)
        py = min(max((posf.y() - oy) / sy, m.top), m.bottom)
        return QPointF(ox + px * sx, oy + py * sy)

    def _rubber_rect(self):
        """Current ⇧drag rubber band as ``(QRectF, colour)`` in label
        coordinates — full plot height, x between the clamped drag ends;
        violet while marking, the danger tone in UnMark mode. None while no
        drag is active."""
        if self._rubber is None:
            return None
        a = self._clamp_to_plot(self._rubber[0])
        b = self._clamp_to_plot(self._rubber[1])
        if a is None or b is None:
            return None
        ox, oy, sx, sy = self._pixmap_geometry()
        m = self._preview_map
        y1 = oy + m.top * sy
        y2 = oy + m.bottom * sy
        x1, x2 = sorted((a.x(), b.x()))
        tone = "danger" if self._roi_edit_mode == "unmark" else "user_roi"
        return (QRectF(x1, y1, max(x2 - x1, 1.0), y2 - y1),
                QColor(palette(self.dark)[tone]))

    def _begin_rubber(self, posf):
        """Start the ⇧drag rubber band (adaptation of Maestro's rubber
        rectangle, A65 §4.5: only the horizontal extent matters here — the
        band always spans the full plot height and marks/unmarks the dragged
        channel range on release). Returns False while nothing is rendered."""
        if (self._preview_map is None or self._marker_ref is None
                or self._pixmap_geometry() is None):
            return False
        self._close_roi_popup()
        self.preview_label.setFocus()
        self._rubber = (QPointF(posf), QPointF(posf))
        self.preview_label.update()
        return True

    def _move_rubber(self, posf):
        self._rubber = (self._rubber[0], QPointF(posf))
        self.preview_label.update()

    def _finish_rubber(self, posf):
        """Release of a ⇧drag: mark the dragged channel range as a user ROI —
        or unmark it while the F2 mode is UnMark."""
        start = self._rubber[0]
        self._rubber = None
        self.preview_label.update()
        a = self._clamp_to_plot(start)
        b = self._clamp_to_plot(posf)
        if a is None or b is None:
            return
        ch1 = self._channel_at_label_pos(a)
        ch2 = self._channel_at_label_pos(b)
        if ch1 is None or ch2 is None:
            return
        lo, hi = sorted((ch1, ch2))
        path = self._marker_ref["path"]
        if self._roi_edit_mode == "unmark":
            self.state.remove_user_roi_channels(path, lo, hi)
            self._after_user_roi_change(tr("msg.win.roi_unmarked") % (lo, hi))
        else:
            self.state.add_user_roi(path, lo, hi)
            self._after_user_roi_change(tr("msg.win.roi_marked") % (lo, hi))

    def _marker_line_geometry(self):
        """``(x, y_top, y_bottom)`` of the marker line in preview-label
        coordinates, or None (no marker / nothing rendered / marker outside
        the visible x window). The exact inverse of the click mapping: both
        run through the shared :meth:`_pixmap_geometry`, so they stay in
        step across label resizes and HiDPI scaling without any re-render."""
        ref, ch, m = self._marker_ref, self._marker_ch, self._preview_map
        if ref is None or ch is None or m is None:
            return None
        geo = self._pixmap_geometry()
        if geo is None:
            return None
        x = (float(ch) if self._channels_mode()
             else channel_to_kev(ch, ref["koeff"]))
        try:
            px = m.px_of(x)
        except ValueError:  # non-positive x on a log x axis
            return None
        if not (m.left - 0.5 <= px <= m.right + 0.5):
            return None
        ox, oy, sx, sy = geo
        return ox + px * sx, oy + m.top * sy, oy + m.bottom * sy

    def _channel_at_label_pos(self, posf):
        """Channel of the reference spectrum under a preview-label position,
        or None outside the plot area. Clicks within a few PNG pixels of the
        plot border (about one display pixel on the scaled-down preview)
        still count and clamp onto the border channel."""
        ref = self._marker_ref
        if ref is None:
            return None
        png = self._png_pixel_at(posf)
        if png is None:
            return None
        m = self._preview_map
        px, py = png
        tol = 4.0
        if not (m.left - tol <= px <= m.right + tol
                and m.top - tol <= py <= m.bottom + tol):
            return None
        x = m.x_at(min(max(px, m.left), m.right))
        ch = x if self._channels_mode() else _kev_to_channel(x, ref["koeff"])
        return max(0, min(int(round(ch)), len(ref["counts"]) - 1))

    def _arrow_step(self, forward, auto_repeat) -> int:
        """Signed marker step for one ←/→ key event. A fresh press (or a
        direction change) moves one channel and resets the ramp; while the
        held key auto-repeats, the step doubles every ``_ARROW_RAMP_EVERY``
        repeats, capped at ``_ARROW_STEP_CAP`` channels or an eighth of the
        visible window. Kept separate from ``_preview_key`` so later marker
        consumers (the ROI editor's mark/unmark painting) can reuse it."""
        direction = 1 if forward else -1
        if (not auto_repeat or self._arrow_run is None
                or self._arrow_run[0] != direction):
            self._arrow_run = (direction, 0)
            return direction
        repeats = self._arrow_run[1] + 1
        self._arrow_run = (direction, repeats)
        lo, hi, _ = self._visible_channel_span()
        cap = max(min(_ARROW_STEP_CAP, int((hi - lo) / 8.0)), 1)
        return direction * min(2 ** (repeats // _ARROW_RAMP_EVERY), cap)

    def _preview_key(self, ev) -> bool:
        """Maestro/GammaVision keyboard handling for the preview — called
        from the preview label's and the fullscreen host's keyPressEvent,
        NOT from global actions, so ordinary input fields stay unaffected.
        The keypad originals (/ * 5 + -) are also accepted as their plain
        main-keyboard keys. Returns True when the key was consumed."""
        key = ev.key()
        mods = ev.modifiers()
        if key == Qt.Key_Escape:
            if self._roi_popup is not None and self._roi_popup.isVisible():
                self._close_roi_popup()
                return True
            if self._fullscreen_win is not None:
                self._exit_fullscreen()
                return True
            return False
        if key == Qt.Key_F11:
            self._toggle_fullscreen()
            return True
        if self._marker_ref is None:
            return False
        ch = self._marker_ch if self._marker_ch is not None else 0
        last = len(self._marker_ref["counts"]) - 1
        if mods & Qt.AltModifier and key == Qt.Key_F7:
            self._full_view()
            return True
        if mods & Qt.ShiftModifier and key in (Qt.Key_Left, Qt.Key_Right):
            self._roi_jump(key == Qt.Key_Right)
            return True
        if key in (Qt.Key_Left, Qt.Key_Right):
            self._set_marker(ch + self._arrow_step(key == Qt.Key_Right,
                                                   ev.isAutoRepeat()))
            if self._roi_edit_mode is not None and self._marker_ch is not None:
                # paint/erase EVERY channel between the old and the new
                # marker position — accelerated steps leave no gaps
                self._paint_roi_span(ch, self._marker_ch)
            return True
        if key in (Qt.Key_Insert, Qt.Key_I):
            self._insert_user_roi()
            return True
        if key in (Qt.Key_Delete, Qt.Key_Backspace):
            self._delete_user_roi_at_marker()
            return True
        if key == Qt.Key_F2:
            self._cycle_roi_edit_mode()
            return True
        if key == Qt.Key_Home:
            self._set_marker(0)
            return True
        if key == Qt.Key_End:
            self._set_marker(last)
            return True
        if key in (Qt.Key_PageUp, Qt.Key_PageDown):
            lo, hi, _ = self._visible_channel_span()
            step = max(int(round((hi - lo) / 16.0)), 1)
            self._set_marker(ch + (step if key == Qt.Key_PageUp else -step))
            return True
        if key in (Qt.Key_Up, Qt.Key_F6):
            self._scale_y(0.5)
            return True
        if key in (Qt.Key_Down, Qt.Key_F5):
            self._scale_y(2.0)
            return True
        if key in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_F8):
            self._zoom_x(0.5)
            return True
        if key in (Qt.Key_Minus, Qt.Key_F7):
            self._zoom_x(2.0)
            return True
        if key == Qt.Key_Slash:
            self._toggle_y_log()
            return True
        if key == Qt.Key_Asterisk:
            self._auto_scale_y()
            return True
        if key in (Qt.Key_5, Qt.Key_Clear):
            self._center_view_on_channel(ch)
            return True
        return False

    # -------------------------------------------------------------- fullscreen
    def _toggle_fullscreen(self):
        if self._fullscreen_win is None:
            self._enter_fullscreen()
        else:
            self._exit_fullscreen()

    def _enter_fullscreen(self):
        if self._fullscreen_win is not None:
            return
        self._close_roi_popup()
        fs = _FullscreenPreview(self)
        self._preview_group_layout.removeWidget(self.preview_unit)
        fs.layout().insertWidget(0, self.preview_unit, 1)
        self._fullscreen_win = fs
        fs.showFullScreen()
        # the selector travels with the preview unit; place it for the new size
        self._place_preview_overlays()
        self.preview_label.setFocus()

    def _exit_fullscreen(self, closing=False):
        """Hand the preview unit back to the main window; state (marker,
        highlight, zoom, emphasis) survives untouched — only the layout
        changes. The spectrum selector rides along inside the preview unit."""
        fs = self._fullscreen_win
        if fs is None:
            return
        self._fullscreen_win = None
        self._close_roi_popup()
        fs.layout().removeWidget(self.preview_unit)
        self.preview_unit.setParent(None)
        self._preview_group_layout.insertWidget(1, self.preview_unit, 1)
        self.preview_unit.show()
        if not closing:
            fs.close()
        fs.deleteLater()
        # the label usually shrinks back through a Resize event, but when the
        # restored size matches the last one seen no event arrives — rescale
        # and re-place the floating overlays unconditionally
        self._show_scaled_preview()
        self._place_preview_overlays()
        self.preview_label.setFocus()

    def _place_preview_overlays(self):
        """Position the floating children of the preview container: the
        full-spectrum inset (persisted geometry, clamped into the container)
        and the fullscreen button (bottom-right corner)."""
        cont = self.preview_container
        cw, chh = cont.width(), cont.height()
        if cw <= 0 or chh <= 0:
            return

        # The plot area / rendered-PNG bounds in label (= container) coords, so
        # overlays can be anchored to the plot instead of the whole container.
        # ``png_left`` is where the rendered PNG starts (the letterbox edge);
        # ``plot_*`` are the axes frame. None while nothing is rendered yet.
        geo = self._pixmap_geometry()
        m = self._preview_map
        if geo is not None and m is not None:
            ox, oy, sx, sy = geo
            png_left = ox
            plot_left = ox + m.left * sx
            plot_right = ox + m.right * sx
            plot_top = oy + m.top * sy
        else:
            png_left, plot_left, plot_right, plot_top = None, None, None, 20.0

        inset = self.spectrum_inset
        # the inset is PINNED flush into the plot area's top-right corner (never
        # over the axes); only its user-chosen size is remembered
        size = self._inset_user_size
        if size and len(size) == 2:
            w, h = int(size[0]), int(size[1])
        else:
            w, h = 220, 120
        w = max(inset.MIN_W, min(w, cw))
        h = max(inset.MIN_H, min(h, chh))
        if plot_right is not None:
            x = int(plot_right) - w - 2   # flush inside, just off the axis line
            y = int(plot_top) + 2
        else:
            x, y = cw - w - 10, 10
        x = max(0, min(x, cw - w))
        y = max(0, min(y, chh - h))
        inset.setGeometry(x, y, w, h)
        inset.raise_()
        badge = self.roi_mode_badge
        badge.move(10, 10)
        badge.raise_()
        btn = self.fullscreen_btn
        btn.move(cw - btn.width() - 10, chh - btn.height() - 10)
        btn.raise_()
        sel = self.spectrum_selector
        if sel.isVisible():
            sel.adjustSize()
            w = sel.width()
            h = min(sel.height(), max(chh - 16, 80))
            if (self._fullscreen_win is not None and png_left is not None
                    and png_left >= w + 22):
                # fullscreen: entirely in the left letterbox (single window
                # background, left of the rendered PNG), vertically centred
                x = 14
                y = max(8, (chh - h) // 2)
            else:
                # small preview (or no letterbox room): overlay the usually-
                # empty upper-left INSIDE the plot area
                base_left = plot_left if plot_left is not None else 70.0
                x = int(base_left) + 8
                y = int(plot_top) + 8
            sel.setGeometry(x, y, w, h)
            sel.raise_()

    def _on_inset_user_geometry(self, geo):
        # the inset reports an absolute [x, y, w, h] after a drag; only remember
        # its SIZE — the position is always pinned to the plot's top-right
        # corner, so re-place it there immediately (a move-drag snaps back)
        _, _, w, h = (int(v) for v in geo)
        self._inset_user_size = [w, h]
        config_bridge.set_ui_prefs(inset_size=[w, h])
        self._place_preview_overlays()

    # ------------------------------------------------------ preview ROI popup
    def _show_roi_popup(self, row, global_pos):
        """Show the ROI value card near the mouse, flipped at the main-window
        edges so it stays fully visible (clamped to the screen as a last
        resort). It closes on Escape, on a click elsewhere (see
        :class:`_PopupCloser`) and whenever its highlight goes away."""
        old = self._roi_popup
        if old is not None:
            old.hide()
            old.deleteLater()
        popup = _RoiPopup(self, row)
        self._roi_popup = popup
        size = popup.sizeHint()
        frame = self.preview_label.window().frameGeometry()
        pos = global_pos + QPoint(14, 14)
        if pos.x() + size.width() > frame.right():
            pos.setX(global_pos.x() - size.width() - 14)
        if pos.y() + size.height() > frame.bottom():
            pos.setY(global_pos.y() - size.height() - 14)
        screen = self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            pos.setX(max(area.left(), min(pos.x(), area.right() - size.width())))
            pos.setY(max(area.top(), min(pos.y(), area.bottom() - size.height())))
        popup.move(pos)
        popup.show()

    def _close_roi_popup(self):
        popup = getattr(self, "_roi_popup", None)
        if popup is not None and popup.isVisible():
            popup.hide()

    def keyPressEvent(self, ev):
        if (ev.key() == Qt.Key_Escape and self._roi_popup is not None
                and self._roi_popup.isVisible()):
            self._close_roi_popup()
            return
        # Fallback routing for the Maestro preview zoom/navigation keys: make
        # them work even when the preview canvas is not the focused widget (e.g.
        # focus is on the spectrum table or a button) — but NOT while a text /
        # combo / spin field is focused, where these keys must type or select.
        if ev.key() in _PREVIEW_NAV_KEYS:
            fw = QApplication.focusWidget()
            if not isinstance(fw, (QLineEdit, QTextEdit, QComboBox,
                                   QAbstractSpinBox)):
                if self._preview_key(ev):
                    ev.accept()
                    return
        super().keyPressEvent(ev)

    def moveEvent(self, ev):
        self._close_roi_popup()
        super().moveEvent(ev)

    def eventFilter(self, obj, ev):
        if obj is getattr(self, "preview_label", None):
            # rescale the current preview on label resize without re-rendering
            if ev.type() == QEvent.Resize:
                self._show_scaled_preview()
                self._close_roi_popup()
            # hand cursor over an ROI region; click sets the marker,
            # double-click opens the Maestro-style value card; ⇧drag pulls
            # the user-ROI rubber band instead
            elif ev.type() == QEvent.MouseMove:
                if self._rubber is not None and ev.buttons() & Qt.LeftButton:
                    self._move_rubber(ev.position())
                    return True
                self._update_preview_cursor(ev.position())
            elif (ev.type() == QEvent.MouseButtonPress
                  and ev.button() == Qt.LeftButton):
                if ev.modifiers() & Qt.ShiftModifier:
                    if self._begin_rubber(ev.position()):
                        return True
                else:
                    self._on_preview_clicked(ev.position())
            elif (ev.type() == QEvent.MouseButtonRelease
                  and ev.button() == Qt.LeftButton
                  and self._rubber is not None):
                self._finish_rubber(ev.position())
                return True
            elif (ev.type() == QEvent.MouseButtonDblClick
                  and ev.button() == Qt.LeftButton
                  and not ev.modifiers() & Qt.ShiftModifier):
                self._on_preview_double_clicked(ev.position())
            elif ev.type() == QEvent.Leave:
                self.preview_label.unsetCursor()
        # keep the floating overlays (inset, fullscreen button) placed
        elif (obj is getattr(self, "preview_container", None)
              and ev.type() == QEvent.Resize):
            self._place_preview_overlays()
        # a click below the last ROI-analysis row clears the ROI highlight
        elif (obj is getattr(self, "_roi_viewport", None)
              and ev.type() == QEvent.MouseButtonPress
              and not self.roi_table.indexAt(ev.position().toPoint()).isValid()):
            if self._roi_highlight is not None:
                self._roi_highlight = None
                self.roi_table.clearSelection()
                self._refresh_preview()
        # external file drags over the spectrum table: handled here so the
        # view's InternalMove row-reorder machinery never sees them (internal
        # row drags carry no URLs and pass through untouched)
        elif (obj is getattr(self, "_table_viewport", None)
              and ev.type() in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop)
              and ev.mimeData().hasUrls()):
            if ev.type() == QEvent.Drop:
                self.dropEvent(ev)
            elif any(_inputs_from_mime(ev.mimeData())):
                ev.acceptProposedAction()
            else:
                ev.ignore()
            return True
        return super().eventFilter(obj, ev)

    # ------------------------------------------------------------ drag & drop
    def dragEnterEvent(self, ev):
        if any(_inputs_from_mime(ev.mimeData())):
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):
        self.dragEnterEvent(ev)

    def dropEvent(self, ev):
        """Spectra and configuration files dropped on the window or on the
        spectrum table (see eventFilter) — one drop area for both."""
        skipped = []
        spectra, configs = _inputs_from_mime(ev.mimeData(), skipped)
        if not spectra and not configs and not skipped:
            ev.ignore()
            return
        ev.acceptProposedAction()
        self._open_inputs(spectra, configs, skipped)

    # ------------------------------------------------------- files handed in
    def _notify(self, text, ms=8000):
        """A status-bar message that matters. Unlike the routine "Preview
        updated" that follows every change, it stays readable for *ms*."""
        self._notice = (text, time.monotonic() + ms / 1000.0)
        self.statusBar().showMessage(text, ms)

    def _report(self, notes=()):
        """Show *notes* (joined) as one notice; an unreadable config file
        that was moved aside since the last report is mentioned first, once."""
        rescued = [tr("msg.win.config_rescued") % os.path.basename(p)
                   for p in config_bridge.take_rescue_notices()]
        unread = config_bridge.take_unread_notice()
        if unread:
            rescued.append(tr("msg.win.config_unread") % i18n.shown(unread))
            self._update_title()
        notes = rescued + [i18n.shown(n) for n in notes if n]
        if notes:
            self._notify(" · ".join(notes), 30000 if unread else 8000)

    def _open_inputs(self, spectra=(), configs=(), skipped=()):
        """Take in files handed to the program — the ONE path behind a drop
        (window or table), the "Add spectrum…" dialog, "Load configuration…"
        and the command line. First the configuration (of several, the last
        one counts), then the spectra are appended to the list. Everything is
        reported in the status bar; no modal dialog. *skipped*: what a
        folder or the list left out (own HDTV exports, A048; a ``.chn`` of
        the same measurement as its ``.spe``, a file given twice, A051 —
        :func:`_spectrum_inputs`), named there too."""
        spectra, configs = list(spectra), list(configs)
        notes = [_skipped_note(skipped)]
        if configs:
            notes.append(self._apply_config_file(configs[-1]))
            if len(configs) > 1:
                notes.append(tr("msg.win.configs_given") % len(configs))
        if spectra:
            self._add_spectrum_paths(spectra)
            notes.append(tr("msg.win.spectra_added") % (
                len(spectra), _plural(len(spectra), "msg.win.plural_file")))
            # a .chn with a channel offset (read, not applied): say so
            notes += [n for n in map(chn.offset_note, spectra) if n]
            # a text spectrum without calibration/times, with decimals (A045)
            for path in spectra:
                notes += textspec.notes(path)
        self._report(notes)

    def _apply_config_file(self, path):
        """Apply the configuration ``.json`` *path* to the running program
        and return the text for the status bar.

        The work — check, keep the present state as
        ``plotConfig.previous.json``, merge, write — is
        :func:`config_bridge.apply_config_file`, the same call the program
        start and the automation use. An unusable file changes nothing."""
        name = os.path.basename(path)
        try:
            self._commit_state()
            config_bridge.apply_config_file(path, current_state=self.state)
        except config_bridge.ConfigError as e:
            return tr("msg.win.config_not_applied") % i18n.shown(e)
        except Exception as e:  # the present state could not be saved first
            traceback.print_exc()
            return tr("msg.win.config_not_saved") % (name, i18n.shown(e))
        self._config_dir = os.path.dirname(os.path.abspath(path))
        self._adopt_state(config_bridge.load_state())
        self._session_name = None
        self._update_title()
        return (tr("msg.win.config_applied")
                % (name, os.path.basename(config_bridge.previous_config_path())))

    def _adopt_state(self, loaded):
        """Make *loaded* the working state and let every part of the window
        show it: spectrum table, all fields, the values the Advanced /
        calibration dialogs read, ROI panel and preview (re-rendered)."""
        s = self.state  # same object the table and the dialogs hold
        s.rows = loaded.rows
        s.settings = loaded.settings
        s.user_rois = loaded.user_rois
        s.energy_cal = loaded.energy_cal
        s.energy_cal_points = loaded.energy_cal_points
        s.efficiency = loaded.efficiency
        s.efficiency_curves = loaded.efficiency_curves
        s.nuclide_assignments = loaded.nuclide_assignments
        s.measurement_times = loaded.measurement_times
        self._emphasis.clear()
        self._roi_highlight = None
        self._close_roi_popup()
        self.table.reload()
        self._sync_widgets_from_state()
        _apply_roicolor(self)
        self._preview_timer.start()  # also with "auto preview" switched off

    # --------------------------------------------------------------- colours
    def _pick_roicolor(self):
        from .widgets import _apply_btn_color
        cur = QColor(self.roicolor_btn.property("color_value") or "#ff0000")
        c = QColorDialog.getColor(cur, self, tr("dialog.window.roi_colour"))
        if c.isValid():
            _apply_btn_color(self.roicolor_btn, c.name())
            self._on_change()

    # ------------------------------------------------------------- add helpers
    def _add_spectrum_paths(self, paths):
        """Append *paths* as spectrum rows. However many files arrive at once
        (drop, multi-selection, command line): ONE write of "Recent files"
        and ONE rebuild of its menu."""
        from .state import SpectrumRow
        rows = [SpectrumRow(file_path=path) for path in paths]
        if not rows:
            return
        for row in rows:
            self.table.add_row(row)  # normalizes row.file_path (see _FilePathCell)
        # absolute: a recent entry must still find its file from another
        # working directory (command-line arguments may be relative)
        config_bridge.add_recent_files(
            [os.path.abspath(row.file_path) for row in rows])
        self._rebuild_recent_menu()

    def _add_spectrum_path(self, path):
        self._add_spectrum_paths([path])

    def _add_spectra_dialog(self):
        start = ""
        if self.state.rows and self.state.rows[-1].file_path:
            start = os.path.dirname(self.state.rows[-1].file_path)
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("dialog.window.add_spectra"),
            start or os.getcwd(), filetypes.dialog_filter(text_spectra=True),
            options=file_dialog_options())
        if not paths:
            return
        configs = [p for p in paths if filetypes.is_config(p)]
        # anything else picked (also via "All files") is taken as a spectrum
        self._open_inputs([p for p in paths if p not in configs], configs)

    # -------------------------------------------------------------- batch acts
    def _files_or_warn(self):
        self._commit_state()
        files = self.state.enabled_filenames()
        if not files:
            QMessageBox.warning(self, tr("msg.win.no_files_title"),
                                tr("msg.win.no_files"))
        else:
            config_bridge.add_recent_files(files)
            self._rebuild_recent_menu()
        return files

    def _guard(self, fn, ok_msg):
        """Run *fn*; *ok_msg* in the status bar when it did something, an
        error box when it raised. *fn* returns ``False`` when nothing was
        done (the user answered "No" to "save as …?", too few spectra) —
        then no success message (A010 punkt 19). Returns True on success.

        Errors meant for the user (a file that could not be written — the
        text names where —, spectra of different channel counts) are shown
        as they are; anything else with its exception type."""
        try:
            result = fn()
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, tr("msg.win.error_title"), _error_text(e))
            return False
        if result is False:
            return False
        self.statusBar().showMessage(ok_msg, 4000)
        return True

    def _export_guard(self, fn, ok_msg, more_notes=()):
        """:meth:`_guard` for an export that makes files from spectra: it
        runs on real ``.spe`` files (``driver.exports_on_spe``) — a ``.chn``
        in the list gets its ``.spe`` next to it first. ``fn(swap)`` gets the
        :class:`driver.SpeSwap` (``swap.path`` maps a ``.chn`` path of the list
        to its ``.spe``). Which ``.spe`` was used (or created, or could not
        be) is shown in the status bar afterwards — after the confirmation
        of the export itself, which stays readable. *more_notes*: a list
        *fn* fills with further notes (:class:`~plotspe.i18n.Msg`), shown
        the same way."""
        notes = []

        def run():
            with driver.exports_on_spe(self.state) as swap:
                notes.extend(swap.notes)
                return fn(swap)
        done = self._guard(run, ok_msg)
        notes += [i18n.shown(n) for n in more_notes]
        if notes:
            self._notify(" · ".join(([ok_msg] if done else []) + notes))

    def _act_metadata(self):
        if not self._files_or_warn():
            return
        def run():
            report = driver.metadata(self.state)
            summary = tr("dialog.metadata.summary", **report)
            self._show_metadata_dialog(report, summary)
        self._guard(run, tr("msg.win.metadata_shown"))

    def _show_metadata_dialog(self, report, summary):
        """Show the full per-file metadata (all spectra) in one scrollable,
        read-only dialog with a Save button — restoring the file metadata the
        classic GUI showed, now including every field the OS provides."""
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("dialog.metadata.title"))
        dlg.resize(760, 580)
        v = QVBoxLayout(dlg)
        view = QTextEdit()
        view.setReadOnly(True)
        view.setLineWrapMode(QTextEdit.NoWrap)
        mono = QFont(); mono.setStyleHint(QFont.Monospace); mono.setFamily("monospace")
        view.setFont(mono)
        view.setPlainText(report["combined_string"].strip() + "\n\n" + summary)
        v.addWidget(view)
        # where the file name comes from, like the "save as …?" question of
        # Add up/Subtract/ROI report (A031 / A033 Punkt 6)
        note = QLabel(_with_name_note(tr(
            "dialog.metadata.writes",
            name=os.path.basename(report["output_name"]))))
        note.setWordWrap(True)
        note.setProperty("role", "hint")
        v.addWidget(note)
        dlg.name_note = note
        bb = QDialogButtonBox()
        save_btn = bb.addButton(tr("dialog.metadata.save"),
                                QDialogButtonBox.AcceptRole)
        save_btn.setToolTip(note.text())
        bb.addButton(QDialogButtonBox.Close)
        def _save():
            # a failed write shows its message (with the path) and leaves the
            # dialog open — before, the error went to sys.excepthook only
            # (A010)
            try:
                driver.write_metadata_file(report)
            except Exception as e:
                traceback.print_exc()
                QMessageBox.critical(self, tr("msg.win.error_title"),
                                     _error_text(e))
                return
            self.statusBar().showMessage(
                tr("msg.win.metadata_saved")
                % os.path.basename(report["output_name"]), 5000)
            dlg.accept()
        save_btn.clicked.connect(_save)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        self._exec_dialog(dlg)

    def _act_hdtv(self):
        if not self._files_or_warn():
            return
        notes = []          # spectra exported without calibration (A048)
        self._export_guard(
            lambda _swap: driver.export_hdtv(self.state, notes=notes),
            tr("msg.win.hdtv_done"), more_notes=notes)

    def _act_csv(self):
        if not self._files_or_warn():
            return
        if QMessageBox.question(self, tr("msg.win.csv_title"),
                                tr("msg.win.csv_question")) != QMessageBox.Yes:
            return
        self._export_guard(lambda _swap: driver.csv_export(self.state),
                           tr("msg.win.csv_done"))

    def _act_xlsx(self):
        if not self._files_or_warn():
            return
        self._export_guard(lambda _swap: driver.make_xlsx(self.state),
                           tr("msg.win.xlsx_done"))

    def _act_add(self):
        self._do_add(energy_aligned=False)

    def _act_add_aligned(self):
        self._do_add(energy_aligned=True)

    def _do_add(self, energy_aligned):
        if not self._files_or_warn():
            return
        question = ("msg.win.add_question_aligned" if energy_aligned
                    else "msg.win.add_question")
        warnings, written, notes = [], [], []
        def run(_swap):
            del notes[:]                # one run: one set of notes
            result = driver.add_spectra(self.state, energy_aligned=energy_aligned,
                                        warnings=warnings, notes=notes)
            if result is None:
                QMessageBox.information(self, tr("msg.win.add_title"),
                                        tr("msg.win.add_too_few"))
                return False
            output_name, temp_list, countlist, livet, realt = result
            if QMessageBox.question(self, tr("msg.win.add_spectra_title"),
                                    _warning_lead(warnings + notes) + _with_name_note(
                                    tr(question) % os.path.basename(output_name))
                                    ) != QMessageBox.Yes:
                return False            # nothing written: no "Add done"
            _P.save_output_file(output_name, temp_list, countlist, livet, realt)
            written.append(output_name)
        self._export_guard(run, tr("msg.win.add_done"))
        if energy_aligned:
            self._roi_notice(warnings, written)
        else:
            self._calibration_notice("msg.win.cal_notice_add", warnings, written)
        self._eff_notice(notes, written)

    def _eff_notice(self, notes, written):
        """After an Add/Subtract was written in which channels without a
        usable efficiency went in as 0 (A062): say so in the status bar too
        (the question before named them)."""
        if notes and written:
            self._notify("; ".join(i18n.shown(n) for n in notes), 15000)

    def _roi_notice(self, warnings, written):
        """After an energy-aligned Add was written that left out ROIs of a
        further spectrum (outside the first spectrum's energy range): say so
        in the status bar too (A021 Punkt 1; the dialog before named them)."""
        if warnings and written:
            self._notify(tr("msg.win.add_roi_notice") % len(warnings), 15000)

    def _calibration_notice(self, key, warnings, written):
        """After a channelwise Add/Subtract of spectra with different energy
        calibrations was written: say so in the status bar too (the dialog
        before showed the full warning, A020). *key*: the catalogue text of
        Add or Subtract."""
        if warnings and written:
            self._notify(tr(key), 15000)

    def _act_rebin(self):
        if not self.state.enabled_filenames():
            self.statusBar().showMessage(tr("msg.win.rebin_none"), 4000)
            return
        # the factor of the configuration (A031: "Auto rebin" uses it too)
        try:
            start = auto_outputs.rebin_factor_of(self.state.get("rebin_factor"))
        except auto_outputs.MissingParameter:
            start = 2
        factor, ok = QInputDialog.getInt(
            self, tr("dialog.window.rebin_title"), tr("dialog.window.rebin_factor"),
            start, 2, 4096, 1)
        if not ok:
            return
        self.state.set("rebin_factor", str(factor))
        path = self._selected_row_path()
        def run(swap):
            result = driver.rebin_spectrum(self.state, factor, path=swap.path(path))
            if result is None:
                return False
            output_name, temp_list, countlist, livet, realt = result
            if QMessageBox.question(
                    self, tr("msg.win.rebin_title"),
                    tr("msg.win.rebin_question")
                    % (factor, os.path.basename(output_name))
                    ) != QMessageBox.Yes:
                return False            # nothing written: no "Rebin done"
            _P.save_output_file(output_name, temp_list, countlist, livet, realt)
            self.statusBar().showMessage(
                tr("msg.win.rebinned") % os.path.basename(output_name), 5000)
        self._export_guard(run, tr("msg.win.rebin_done"))

    def _act_subtract(self):
        self._do_subtract(energy_aligned=False)

    def _act_subtract_aligned(self):
        self._do_subtract(energy_aligned=True)

    def _do_subtract(self, energy_aligned):
        if not self._files_or_warn():
            return
        question = ("msg.win.subtract_question_aligned" if energy_aligned
                    else "msg.win.subtract_question")
        warnings, written, notes = [], [], []
        def run(_swap):
            del notes[:]
            result = driver.subtract_spectra(self.state, energy_aligned=energy_aligned,
                                             warnings=warnings, notes=notes)
            if result is None:
                QMessageBox.information(self, tr("msg.win.subtract_title"),
                                        tr("msg.win.subtract_too_few"))
                return False
            output_name, temp_list, countlist, livet, realt = result
            if QMessageBox.question(self, tr("msg.win.subtract_spectra_title"),
                                    _warning_lead(warnings + notes) + _with_name_note(
                                    tr(question) % os.path.basename(output_name))
                                    ) != QMessageBox.Yes:
                return False            # nothing written: no "Subtract done"
            if any(v < 0 for v in countlist):
                keep = QMessageBox.question(
                    self, tr("msg.win.negative_title"),
                    tr("msg.win.negative_question"))
                countlist = _P.check_and_handle_negatives(
                    countlist, automatisch=True, subzero=(keep == QMessageBox.Yes))
            _P.save_output_file(output_name, temp_list, countlist, livet, realt)
            written.append(output_name)
        self._export_guard(run, tr("msg.win.subtract_done"))
        self._calibration_notice("msg.win.cal_notice_subtract", warnings, written)
        self._eff_notice(notes, written)

    def _act_roi(self):
        if not self._files_or_warn():
            return
        def run():
            report = driver.roi_raw(self.state)
            for msg in report["per_file_messages"]:
                QMessageBox.information(self, tr("msg.win.roi_raw_title"),
                                        i18n.shown(msg))
            # divided by livetime the sum is a rate, labelled like the
            # report file's "Raw ROI count (per second)" (A021 Punkt 3)
            total = tr("msg.win.roi_sum_per_second" if report["divisionlt"]
                       else "msg.win.roi_sum") % (report["allroi_sum"],)
            if QMessageBox.question(
                    self, tr("msg.win.roi_save_title"),
                    _warning_lead(report.get("eff_notes", []))
                    + total + "\n" + _with_name_note(
                        tr("msg.win.roi_save_question")
                        % os.path.basename(report["output_name"]))
                    ) == QMessageBox.Yes:
                driver.write_roi_report_file(report)
        self._guard(run, tr("msg.win.roi_done"))

    def _act_convert_chn(self):
        """Convert any ``.chn`` files the user picks (several at once) to a
        ``.spe`` next to each; an existing ``.spe`` is left alone. One dialog
        sums up what was written, skipped or failed."""
        self._convert_picked(tr("dialog.window.convert_chn"), filetypes.CHN,
                             chn.convert_chn_files, ".chn")

    def _act_convert_spe(self):
        """Convert any ``.spe`` files the user picks (several at once) to a
        ``.chn`` next to each (A022); an existing ``.chn`` is never
        overwritten. The dialog also names what each ``.chn`` could not
        take (ROIs, presets …)."""
        self._convert_picked(tr("dialog.window.convert_spe"), filetypes.SPE,
                             chn.convert_spe_files, ".spe")

    def _convert_picked(self, title, kind, convert, noun):
        """Let the user pick files of *kind*, run *convert* over them and
        show its report (a warning when a file failed)."""
        start = ""
        if self.state.rows and self.state.rows[-1].file_path:
            start = os.path.dirname(self.state.rows[-1].file_path)
        paths, _ = QFileDialog.getOpenFileNames(
            self, title, start or os.getcwd(),
            filetypes.dialog_filter(kinds=(kind,)),
            options=file_dialog_options())
        if not paths:
            return
        report = convert(paths)
        summary = report.summary(i18n.get_language())
        if report.failed:
            QMessageBox.warning(self, title, summary)
        else:
            QMessageBox.information(self, title, summary)
        self.statusBar().showMessage(
            tr("msg.win.converted") % (
                len(report.written), noun,
                _plural(len(report.written), "msg.win.plural_file")), 5000)

    def _act_show_plot(self):
        """"Show plot" (A027): the plot in an interactive window of the
        chosen engine (gnuplot's live window or a matplotlib window). Never
        writes a file — whatever output target the configuration holds is
        the one "Auto plot" uses, not this one."""
        if not self._files_or_warn():
            return
        from plotspe.core import plot_engine
        # also where matplotlib stands in for a missing gnuplot (A057)
        if plot_engine.effective(self.state.settings) == plot_engine.MATPLOTLIB:
            self._show_matplotlib()
            return
        shown = self.state.copy()
        shown.set("outputradio", "interactive window")
        self._guard(lambda: self._interactive.plot(shown),
                    tr("msg.win.plot_shown"))
        note = self._interactive.take_note()     # a stopped gnuplot was replaced
        if note:
            self._notify(note)

    def _show_matplotlib(self):
        from plotspe.core import mpl_backend, plot_engine
        if not mpl_backend.matplotlib_available():
            QMessageBox.warning(self, tr("msg.win.mpl_missing_title"),
                                tr("msg.win.mpl_missing"))
            return
        # without a LaTeX that runs: the text without it (A058)
        settings = self.state.settings
        missing = plot_engine.latex_missing(settings, plot_engine.WINDOW)
        if self._guard(lambda: mpl_backend.show_interactive(
                driver.build_plot_series(self.state),
                plot_engine.mpl_settings(settings, plot_engine.WINDOW)),
                tr("msg.win.plot_shown")) and missing:
            self._notify(" · ".join((tr("msg.win.plot_shown"),
                                     _no_latex_note(missing))))

    def _plot_save_start(self, only=None):
        """Folder, name and format the "Save plot…" dialog starts with: the
        last folder and format used (window preferences), the name of the
        configuration (``outputname``), else the output target it holds."""
        exts = [e for e, _f in plotting.PLOT_FILE_FORMATS]
        ext = only
        if ext is None:
            ext = config_bridge.get_ui_pref("plot_format")
            if ext not in exts:
                target = "." + str(self.state.get("outputradio") or "")
                ext = target if target in exts else ".pdf"
        folder = config_bridge.get_ui_pref("plot_dir") or ""
        if not os.path.isdir(folder):
            folder = os.getcwd()
        name = os.path.basename(str(self.state.get("outputname") or "")) or "Output"
        return os.path.join(folder, name + ext), ext

    def _ask_plot_path(self, only=None):
        """The file dialog of "Save plot…" (*only*: one extension, e.g.
        ``".gp"`` for "Save gnuplot script"). Returns the chosen path with a
        known extension, or None."""
        formats = [(e, tr(f)) for e, f in plotting.PLOT_FILE_FORMATS
                   if only is None or e == only]
        start, ext = self._plot_save_start(only)
        selected = dict(formats)[ext]
        title = tr("dialog.window.save_gp" if only == ".gp"
                   else "dialog.window.save_plot")
        if plotting.multiple_files(self.state, ext):
            title += tr("dialog.window.save_plot_multiple")
        path, chosen = QFileDialog.getSaveFileName(
            self, title, start, ";;".join(f for _e, f in formats), selected,
            options=file_dialog_options())
        if not path:
            return None
        if os.path.splitext(path)[1].lower() not in dict(formats):
            # no or another extension typed: the chosen filter's one
            ext = next((e for e, f in formats if f == chosen), formats[0][0])
            path += ext
            if os.path.exists(path) and QMessageBox.question(
                    self, title,
                    tr("msg.win.replace_question") % os.path.basename(path)
                    ) != QMessageBox.Yes:
                return None
        return path

    def _act_save_plot(self, only=None):
        """"Save plot…" (A027): ask for the file, write exactly it
        (:func:`plotting.save_plot` — pdf/png/pgf or the gnuplot script),
        remember folder and format for the next time and the name as the
        configuration's ``outputname`` (what "Auto plot" and the other
        written files are named after)."""
        if not self._files_or_warn():
            return
        path = self._ask_plot_path(only)
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        written = []

        def run(_swap=None):
            written.extend(plotting.save_plot(self.state, path))
        if ext == ".gp":
            # like the former "Export .gp": on real .spe files
            self._export_guard(run, tr("msg.win.saved") % os.path.basename(path))
        else:
            self._guard(run, tr("msg.win.saved") % os.path.basename(path))
        if not written:
            return
        missing = plotting.latex_left_out(self.state, ext)
        if missing:
            # no LaTeX here (A058): said calmly, the setting stays
            self._notify(" · ".join((tr("msg.win.saved")
                                     % os.path.basename(path),
                                     _no_latex_note(missing))))
        self.state.set("outputname",
                       os.path.splitext(os.path.basename(path))[0])
        config_bridge.set_ui_prefs(
            plot_dir=os.path.dirname(os.path.abspath(path)), plot_format=ext)
        if len(written) > 1 or written[0] != path:
            self._notify(tr("msg.win.wrote") % ", ".join(
                os.path.basename(p) for p in written))

    def _act_export_gp(self):
        """"Save gnuplot script (.gp)": "Save plot…" for the script only."""
        self._act_save_plot(only=".gp")

    # ------------------------------------------------------------- settings
    def _exec_dialog(self, dlg):
        """exec() + deleteLater(): modal dialogs otherwise accumulate as
        hidden children of the main window for its whole lifetime."""
        try:
            return dlg.exec()
        finally:
            dlg.deleteLater()

    def _open_settings(self):
        dlg = PlotSettingsDialog(self.state, self)
        before = config_bridge.get_nuclide_database()
        if self._exec_dialog(dlg):
            if dlg.nuclide_database != before:
                self._set_nuclide_database(dlg.nuclide_database)
            self._update_engine_label()
            # A059: the y1 | y2 toggles are greyed out in the conversion mode
            self.table.update_axis_buttons()
            self._on_change()

    # ------------------------------------------------------ nuclide data (A025)
    def _set_nuclide_database(self, path):
        """Switch to the NucDB database at *path* ("" = automatic): store
        the setting, drop the loaded library, read the new one and say which
        database is now in use (or why it cannot be used)."""
        config_bridge.set_nuclide_database(path)
        _nuclides.set_database_path(path)
        _nuclides.load_nuclides()
        self._report_nuclide_data(always=True)

    def _open_nuclide_library(self):
        """Analysis > "Nuclide library…" (A026): choose the library's
        nuclides; on OK the setting is stored (plotConfig.json, also read
        by the automation) and used at once."""
        dlg = NuclideLibraryDialog(_nuclides.library_names(), self,
                                   notify=lambda text: self._notify(text))
        if not self._exec_dialog(dlg):
            # own entries written from the dialog count even on Cancel
            self._update_roi_panel()
            return
        self._set_nuclide_library(dlg.library)

    def _open_batch_eval(self):
        """Analysis > "Batch evaluation…" (A024): evaluate the ticked
        spectra into one table (``batch_eval_ui.BatchEvalDialog``); its
        settings are stored in the config key "batch_eval" (read by the
        automation, too)."""
        from .batch_eval_ui import BatchEvalDialog
        self._commit_state()
        paths = self.state.enabled_filenames()
        dlg = BatchEvalDialog(
            paths, self.state.batch_eval, self,
            store=self._store_batch_eval,
            status=lambda text: self.statusBar().showMessage(text, 8000),
            overrides=driver.calibration_overrides(self.state, paths))
        self._exec_dialog(dlg)

    def _store_batch_eval(self, value):
        """The settings of the batch evaluation into the working state and
        the config file (one write; the automation reads them there)."""
        self.state.batch_eval = value
        config_bridge.set_batch_eval(value)

    def _set_nuclide_library(self, names):
        config_bridge.set_nuclide_library(names)
        _nuclides.set_library(config_bridge.get_nuclide_library())
        _nuclides.load_nuclides()
        self._report_nuclide_data(always=False)
        self._update_roi_panel()
        self._notify(tr("msg.win.library") % len(_nuclides.library_names()))

    def _act_add_peak_line(self, row=None):
        """"Add peak to nuclide…" (A026) of the ROI card (*row*) and the ROI
        panel (the selected ROI, as the decay dialog picks it): the peak's
        energy ± σ from a fit of the ROI, the possible nuclides as
        proposals; written into the shared NucDB user database only after
        the dialog's confirmation."""
        self._close_roi_popup()
        if row is None:
            row = self._decay_roi_row()
        if row is None:
            self.statusBar().showMessage(labels.NUCLIDES["no_roi"], 6000)
            return
        try:
            energy = driver.roi_peak_energy(self.state, row)
        except Exception:               # an unreadable spectrum
            traceback.print_exc()
            energy = None
        if energy is None:
            self.statusBar().showMessage(labels.NUCLIDES["no_calibration"],
                                         8000)
            return
        candidates = _nuclides.peak_candidates(energy["energy_kev"])
        dlg = AddPeakDialog(row, energy, candidates, parent=self)
        if self._exec_dialog(dlg) and dlg.written is not None:
            self._notify(labels.NUCLIDES["added"] % (
                "%.3f" % dlg.written["energy_kev"], dlg.nuclide))
            self._update_roi_panel()

    def _nuclide_data_problem(self):
        """A sentence when the nuclide library cannot be used (or misses
        nuclides), else None."""
        error = _nuclides.library_error() or _nuclides.database_info()["error"]
        if error:
            return tr("msg.win.library_unusable") % i18n.shown(error)
        missing = _nuclides.library_notes()
        if missing:
            return tr("msg.win.library_lacks") % ", ".join(missing)
        return None

    def _check_gnuplot(self):
        """At start (A049, A057): when gnuplot is missing and matplotlib is
        there, matplotlib draws everything instead — said once, calmly: a
        line in the status bar the first time only (marker
        ``ui.gnuplot_note_shown``), no box; the preview's title keeps
        saying it. Returns that text, or None (gnuplot there, or the note
        was shown before).

        Without matplotlib too nothing can plot: then, at every start, a
        note beside the window that does not block (how to install gnuplot
        on this platform) and a line in the status bar; returns the note."""
        from plotspe.core import gnuplot_backend, plot_engine
        if plot_engine.gnuplot_found():
            return None
        if plot_engine.matplotlib_found():
            if config_bridge.get_ui_pref("gnuplot_note_shown"):
                return None
            text = tr("msg.win.gnuplot_optional")
            self._notify(text, 30000)
            try:
                config_bridge.set_ui_prefs(gnuplot_note_shown=True)
            except Exception:  # noqa: BLE001 — a note, never a failure
                pass
            return text
        problem = gnuplot_backend.missing_gnuplot()
        text = i18n.shown(problem)
        box = QMessageBox(QMessageBox.Icon.Information,
                          tr("msg.win.gnuplot_missing_title"), text,
                          QMessageBox.StandardButton.Ok, self)
        box.setWindowModality(Qt.WindowModality.NonModal)
        box.show()
        self._gnuplot_note = box
        self._notify(tr("msg.win.gnuplot_missing_status"), 30000)
        return box

    def _report_config_elsewhere(self):
        """Once at start (A051): a ``plotConfig.json`` beside the program
        is not read because its folder cannot be written — the status bar
        says where the settings are kept now (until the first save there).
        Returns the text (None: nothing to say)."""
        from plotspe.core import config_location
        note = config_location.elsewhere_note(_P.CONFIG_LOCATION)
        if note is None:
            return None
        text = i18n.shown(note)
        self._notify(text, 30000)
        return text

    def _report_nuclide_data(self, always=False):
        """A problem of the nuclide data in the status bar (and, after the
        user switched databases, also success)."""
        problem = self._nuclide_data_problem()
        if problem:
            self._notify(problem, 12000)
        elif always:
            info = _nuclides.database_info()
            self._notify(tr("msg.win.database")
                         % (info["location"], info["data_version"] or "?"))

    def changeEvent(self, ev):
        # entries other tools put into the shared NucDB user database show up
        # when the window is activated again (INTEGRATION 1.6)
        if ev.type() == QEvent.ActivationChange and self.isActiveWindow():
            try:
                if _nuclides.reload_if_changed():
                    self.statusBar().showMessage(
                        tr("msg.win.nuclide_data_updated"), 4000)
            except Exception:
                pass
        super().changeEvent(ev)

    # --------------------------------------------------------- sessions/config
    def _save_config(self):
        self._commit_state()
        overwrite = False
        if config_bridge.unread_problem():
            if not self._confirm_overwrite_unread():
                self._notify(tr("msg.win.not_saved_kept")
                             % os.path.basename(config_bridge.config_path()))
                return
            overwrite = True
        try:
            self._save_state(overwrite)
            self.statusBar().showMessage(tr("msg.win.saved_config"), 4000)
            self._update_title()
            self._report()  # an unreadable file that had to be moved aside
        except Exception as e:
            QMessageBox.critical(self, tr("msg.win.save_failed_title"),
                                 i18n.shown(e))

    def _save_state(self, overwrite_unread=False):
        if overwrite_unread:  # the user agreed to replace the unread file
            config_bridge.save_state(self.state, overwrite_unread=True)
        else:
            config_bridge.save_state(self.state)

    def _confirm_overwrite_unread(self):
        """The config file could not be read when plotSPE started, so this
        window shows defaults, not the stored settings. Ask before replacing
        them; the default answer keeps the file. The question names
        everything ``config_bridge.save_state`` writes (A012 punkt 16:
        before it said only "rows and settings")."""
        answer = QMessageBox.question(
            self, tr("msg.win.unread_title"),
            tr("msg.win.unread_question")
            % (config_bridge.config_path(),
               i18n.shown(config_bridge.unread_problem()),
               tr("msg.win.unread_replaced"), tr("msg.win.unread_kept")),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def _load_config_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dialog.window.load_config"),
            self._config_dir or os.getcwd(),
            filetypes.dialog_filter(kinds=(filetypes.CONFIG,)),
            options=file_dialog_options())
        if path:
            self._open_inputs(configs=[path])

    def _save_config_as(self):
        """Write the present state to a freely chosen ``.json`` — a template
        to apply later (drop, menu, command line, automation). The program's
        own ``plotConfig.json`` is not touched."""
        self._commit_state()
        start = os.path.join(self._config_dir or os.getcwd(), "plotSPE-config.json")
        path, _ = QFileDialog.getSaveFileName(
            self, tr("dialog.window.save_config_as"), start,
            filetypes.dialog_filter(kinds=(filetypes.CONFIG,)),
            options=file_dialog_options())
        if not path:
            return
        if not filetypes.is_config(path):
            # without the extension the file would not be recognised again
            path += filetypes.CONFIG_EXTENSIONS[0]
            if os.path.exists(path) and QMessageBox.question(
                    self, tr("dialog.window.save_config_as"),
                    tr("msg.win.replace_question") % os.path.basename(path)
                    ) != QMessageBox.Yes:
                return
        if _same_file(path, config_bridge.config_path()):
            # the program's own file: a plain save keeps sessions, recent
            # files and window preferences, which a template does not hold
            self._save_config()
            return
        try:
            config_bridge.export_config(path, self.state)
        except Exception as e:
            QMessageBox.critical(self, tr("msg.win.save_failed_title"),
                                 i18n.shown(e))
            return
        self._config_dir = os.path.dirname(os.path.abspath(path))
        self._notify(tr("msg.win.config_saved_as") % path)

    def _save_session(self):
        self._commit_state()
        name, ok = QInputDialog.getText(self, tr("dialog.window.save_session"),
                                        tr("dialog.window.session_name"))
        if ok and name.strip():
            config_bridge.save_session(name.strip(), self.state)
            self._session_name = name.strip()
            self._update_title()
            self.statusBar().showMessage(tr("msg.win.session_saved") % name, 4000)

    def _load_session(self):
        names = config_bridge.list_sessions()
        if not names:
            QMessageBox.information(self, tr("dialog.window.load_session"),
                                    tr("msg.win.no_sessions"))
            return
        name, ok = QInputDialog.getItem(self, tr("dialog.window.load_session"),
                                        tr("dialog.window.session"), names, 0,
                                        False)
        if ok and name:
            loaded = config_bridge.load_session(name)
            if loaded is None:
                self._notify(tr("msg.win.session_unusable") % name)
            if loaded:
                # the whole session becomes the working state — rows,
                # settings, user ROIs, calibration overrides/points, shared
                # efficiency and each spectrum's own efficiency curve — and
                # the store's per-file extras follow, as the dialogs keep them
                self._adopt_state(loaded)
                config_bridge.set_extras(self.state)  # one read, one write
                self._session_name = name
                self._update_title()

    # ----------------------------------------------------------------- theme
    def _set_theme(self, theme):
        """View → Dark / Light / System theme (A042: *theme* "dark",
        "light" or "system"; True/False still mean dark/light). Shown at
        once and stored (``ui.dark``: True, False or "system")."""
        self.theme = theme_of_pref(theme)
        self.theme_actions[self.theme].setChecked(True)
        self._apply_theme()
        config_bridge.set_ui_prefs(dark=pref_of_theme(self.theme))

    def _apply_theme(self, system_scheme=None):
        """Show the chosen scheme — for "system" the operating system's
        (*system_scheme* when the change signal gave it, else asked)."""
        if system_scheme is None:
            system_scheme = system_color_scheme()
        self.dark = is_dark(self.theme, system_scheme)
        qss = theme_qss(dark=self.dark)
        app = QApplication.instance()
        if app.styleSheet() != qss:     # re-applying re-polishes every widget
            app.setStyleSheet(qss)
        self._marker_color = palette(self.dark)["marker"]
        self.spectrum_inset.set_palette(palette(self.dark))
        self.preview_label.update()

    def _on_system_scheme_changed(self, scheme=None):
        """The operating system switched between dark and light while
        plotSPE runs: followed when the theme is "system" (nothing is
        stored — the choice stays "system")."""
        if self.theme == "system":
            self._apply_theme(_scheme_name(scheme))

    # -------------------------------------------------------------- language
    def _set_language(self, code):
        """View > Language (A039): switch at once — the menus and the main
        window are retranslated in place (every text was set by a function
        kept in ``self._tr_bindings``); a dialog opened afterwards is built
        in the new language. The choice is stored as the config key
        ``language`` and read at the next start."""
        old = i18n.get_language()
        new = i18n.set_language(code)
        for lang, act in getattr(self, "language_actions", {}).items():
            act.setChecked(lang == new)
        config_bridge.set_language(new)
        install_qt_translation(new)
        if new != old:
            self._retranslate(old)

    def _retranslate(self, old_language=None):
        """Every text of the menus and the main window in the current
        language. The combo boxes keep their selection (their data is the
        config value); nothing is committed to the state on the way."""
        loading = getattr(self, "_loading", False)
        self._loading = True
        try:
            for apply in self._tr_bindings:
                apply()
        finally:
            self._loading = loading
        self.table.retranslate()
        self._rebuild_recent_menu()
        self._update_title()
        self._update_engine_label()
        self._update_automation_status()
        self._fit_left_panel()
        self.spectrum_inset.setToolTip(tr("main.inset_tip"))
        self.spectrum_selector.retranslate()
        if self._fullscreen_win is not None:
            self._fullscreen_win.retranslate()
        if self._roi_edit_mode is not None:
            self.roi_mode_badge.setText(self._roi_mode_text())
            self.roi_mode_badge.adjustSize()
        # the placeholder of an empty preview (a drawn plot or an error
        # message stays as it is)
        if (old_language is not None and self.preview_label.text()
                == i18n.text_of("main.preview_placeholder", old_language)):
            self.preview_label.setText(tr("main.preview_placeholder"))
        # the ROI card is built in one language: closed; the ROI table's
        # cell tooltips are written again
        self._close_roi_popup()
        if self._roi_rows:
            self._update_roi_panel()

    # ----------------------------------------------------------- title/prefs
    def _update_title(self):
        title = (f"plotSPE — {self._session_name}"
                 if self._session_name else "plotSPE")
        if config_bridge.unread_problem():
            title += tr("main.title_unread")
        self.setWindowTitle(title)

    def _restore_ui_prefs(self):
        geo = config_bridge.get_ui_pref("geometry")
        if geo:
            try:
                x, y, w, h = (int(v) for v in geo)
                self.resize(w, h)
                self.move(x, y)
            except Exception:
                pass
        sizes = config_bridge.get_ui_pref("splitter")
        if sizes:
            try:
                self._splitter.setSizes([int(x) for x in sizes])
            except Exception:
                pass
        self._inset_user_size = config_bridge.get_ui_pref("inset_size")

    def _save_ui_prefs(self):
        config_bridge.set_ui_prefs(
            geometry=[self.x(), self.y(), self.width(), self.height()],
            splitter=self._splitter.sizes(),
            dark=pref_of_theme(self.theme),     # A042: True/False/"system"
        )

    # ------------------------------------------------------------ help/about
    def _build_help_dialog(self) -> QDialog:
        """Help → Quick guide (F1): the short user guide in the current
        language (``docs/user-guide.md``, A032; ``user-guide.de.md``,
        A041) in a plain read-only viewer — Markdown rendered by Qt,
        offline, no browser."""
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("dialog.help.title"))
        dlg.resize(760, 680)
        lay = QVBoxLayout(dlg)
        view = QTextBrowser()
        view.setOpenExternalLinks(False)
        path = user_guide_path()
        try:
            with open(path, encoding="utf-8") as fh:
                view.setMarkdown(fh.read())
        except OSError as exc:
            view.setPlainText(tr("dialog.help.unreadable") % (path, exc))
        lay.addWidget(view, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.help_text_view = view
        return dlg

    def _open_energy_cal(self):
        self._exec_dialog(EnergyCalibrationDialog(
            self.state, parent=self, on_applied=self._on_calibration_applied,
            reference_path=self._selected_row_path()))

    def _open_efficiency(self):
        self._exec_dialog(EfficiencyDialog(
            self.state, parent=self, on_applied=self._on_calibration_applied,
            reference_path=self._selected_row_path()))

    def _on_calibration_applied(self):
        """A dialog changed an energy override or the efficiency curve: keep
        the efficiency-mode combo in sync and re-render everything that reads
        a calibration (preview, ROI panel, marker keV) — and the marks of
        curve rows that (no longer) have a curve, at once."""
        self._sync_eff_mode_combo()
        self.table.refresh_efficiency_marks()
        self._refresh_preview()
        self._sync_marker()

    def _sync_eff_mode_combo(self):
        idx = self.eff_mode.findData(self.state.efficiency_mode())
        if idx >= 0 and idx != self.eff_mode.currentIndex():
            self.eff_mode.blockSignals(True)
            self.eff_mode.setCurrentIndex(idx)
            self.eff_mode.blockSignals(False)
        self._sync_eff_source_combo()

    # -- A044: the shared curve, fitted or a built-in preset -------------------
    def _eff_source_texts(self):
        """The items of "Shared curve" in the current language (the preset
        names are the same in every language)."""
        for i in range(self.eff_source.count()):
            key = self.eff_source.itemData(i)
            self.eff_source.setItemText(i, tr("main.eff_source_fitted") if not key
                                        else tr("main.eff_source_preset",
                                                name=efficiency_presets.display_name(key)))
        self.eff_source.setToolTip(tr("main.eff_source_tip"))
        self._show_eff_source_info()

    def _sync_eff_source_combo(self):
        """Show the stored choice; a preset this version does not know (a
        configuration of another version) gets its own item, so the window
        never shows a choice that is not the one computed with."""
        key = efficiency_presets.name_of(self.state.efficiency_preset())
        known = efficiency_presets.PRESETS.get(key.lower())
        key = known.key if known is not None else key
        idx = self.eff_source.findData(key)
        if idx < 0:
            self.eff_source.addItem("", key)
            idx = self.eff_source.count() - 1
            self._eff_source_texts()
        if idx != self.eff_source.currentIndex():
            self.eff_source.blockSignals(True)
            self.eff_source.setCurrentIndex(idx)
            self.eff_source.blockSignals(False)
        self._show_eff_source_info()

    def _show_eff_source_info(self):
        """Degree and validity range of the chosen preset under the combo
        (its description in the tooltip); empty for the fitted curve."""
        entry = self.state.efficiency_preset()
        info = tip = ""
        if entry:
            curve = efficiency_presets.curve_of(entry)
            name = efficiency_presets.display_name(entry)
            if curve is None:
                info = i18n.shown(efficiency_presets.problem(entry))
            else:
                values = dict(degree=curve.degree, e_min=curve.e_min_kev,
                              e_max=curve.e_max_kev)
                preset = efficiency_presets.PRESETS.get(
                    efficiency_presets.name_of(entry).lower())
                info = tr("main.eff_source_info", **values)
                if preset is not None and preset.valid_for_key:
                    info += "\n" + tr(preset.valid_for_key)
                tip = tr("main.eff_source_info_tip", name=name,
                         description=tr(preset.description_key)
                         if preset is not None else name, **values)
        self.eff_source_info.setText(info)
        self.eff_source_info.setToolTip(tip)
        self.eff_source_info.setVisible(bool(info))

    def _on_eff_source_change(self, *_):
        """"Shared curve" changed: the preset (stored with its coefficients)
        or the fitted curve again — every curve row without its own curve
        follows at once; the fitted curve stays stored."""
        key = self.eff_source.currentData() or None
        if key is not None and key.lower() not in efficiency_presets.PRESETS:
            self.state.efficiency["preset"] = {"name": key}   # as loaded
        else:
            self.state.set_efficiency_preset(key)
        config_bridge.set_efficiency(self.state.efficiency)
        self._on_calibration_applied()
        curve = efficiency_presets.curve_of(self.state.efficiency_preset()) \
            if key else None
        if curve is not None:
            self.statusBar().showMessage(tr(
                "msg.win.efficiency_preset_chosen",
                name=efficiency_presets.display_name(key), degree=curve.degree,
                e_min=curve.e_min_kev, e_max=curve.e_max_kev), 8000)
        elif key is None:
            self.statusBar().showMessage(
                tr("msg.win.efficiency_fitted_chosen"), 5000)

    def _on_eff_mode_change(self, *_):
        """The mode for NEW spectra changed (A004: it switches no row)."""
        self.state.set_efficiency_mode(self.eff_mode.currentData())
        config_bridge.set_efficiency(self.state.efficiency)

    def _apply_efficiency_to_all(self):
        """"Apply to all": the efficiency for new spectra (value and mode)
        goes into every spectrum row — state, table and preview follow."""
        from plotspe.core.validation import is_valid_efficiency
        self._commit_state()
        if not is_valid_efficiency(self.eff.text()):
            self.statusBar().showMessage(
                tr("msg.win.efficiency_invalid") % self.eff.text(), 6000)
            return
        text, mode = self.state.new_spectrum_efficiency()
        self.state.apply_efficiency_to_all(text, mode)
        self.table.reload()
        self._refresh_preview()
        self.statusBar().showMessage(
            tr("msg.win.efficiency_applied") % (text, mode, len(self.state.rows)),
            5000)

    # -------------------------------------------------------------------- peaks
    def _marker_fit_region(self):
        """The channel window to fit around the marker: the ROI it sits in
        (file or user ROI of the reference spectrum), else a +/-15 channel
        window. Returns (lo, hi) or None when there is no marker."""
        if self._marker_ch is None or self._marker_ref is None:
            return None
        ch = self._marker_ch
        # _marker_roi_rows recomputes when the ROI panel (and its cache) is
        # hidden — "Display ROI" off must not silently change what gets fitted
        for row in self._marker_roi_rows():
            if row["lo"] <= ch <= row["hi"]:
                return row["lo"], row["hi"]
        last = len(self._marker_ref["counts"]) - 1
        return max(0, ch - 15), min(last, ch + 15)

    def _fit_peak_at_marker(self):
        region = self._marker_fit_region()
        if region is None:
            self.statusBar().showMessage(tr("msg.win.marker_first"), 4000)
            return
        lo, hi = region
        path = self._marker_ref["path"]
        try:
            fit = driver.fit_peaks_region(self.state, lo, hi, path=path)
        except PeakFitError as e:
            QMessageBox.information(self, tr("dialog.peak_fit.title"),
                                    tr("msg.win.fit_failed") % i18n.shown(e))
            return
        if fit is None:
            return
        title = tr("dialog.peak_fit.heading") % (os.path.basename(path), lo, hi)
        self._exec_dialog(PeakFitDialog(
            fit, title, parent=self,
            on_activity=lambda idx, pk: self._open_decay(
                _decay_area_from_fit(fit, idx, pk))))

    # ------------------------------------------------------ decay (A008)
    def _decay_roi_row(self):
        """The ROI the decay dialog is for: the highlighted one (panel
        row, value card), else the one the marker sits in, else the first
        ROI — None when there is no ROI at all."""
        rows = self._roi_rows
        if not rows:
            try:
                rows = driver.roi_analysis(self.state)
            except Exception:
                traceback.print_exc()
                rows = []
        for r in rows:
            if _roi_key(r) == self._roi_highlight:
                return r
        if self._marker_ch is not None:
            for r in self._marker_roi_rows():
                if r["lo"] <= self._marker_ch <= r["hi"]:
                    return r
        return rows[0] if rows else None

    def _act_decay(self):
        """Peaks → "Activity / count rate at time…", the ROI panel's
        button and the value card's shortcut: the dialog for the selected
        ROI."""
        row = self._decay_roi_row()
        if row is None:
            self.statusBar().showMessage(tr("msg.win.no_roi_decay"), 6000)
            return
        self._open_decay(_decay_area_from_roi(row))

    def _open_decay(self, area):
        self._close_roi_popup()
        try:
            dlg = DecayDialog(self.state, area, parent=self,
                              on_saved=self._on_decay_saved)
        except Exception as e:      # an unreadable spectrum, no live/real time
            traceback.print_exc()
            self.statusBar().showMessage(
                tr("msg.win.decay_failed") % i18n.shown(e), 8000)
            return
        self._exec_dialog(dlg)

    def _on_decay_saved(self):
        self.statusBar().showMessage(tr("msg.win.decay_saved"), 4000)

    def _find_peaks_to_rois(self):
        path = self._selected_row_path() or (
            self.state.enabled_filenames()[0]
            if self.state.enabled_filenames() else None)
        if path is None:
            return
        # the search parameters of the configuration (A031: "Auto find
        # peaks" uses them too; empty = 4 channels, 3 sigma as always)
        try:
            fwhm, threshold = auto_outputs.peak_search_of(self.state.settings)
        except auto_outputs.MissingParameter as e:
            self.statusBar().showMessage(
                tr("msg.win.find_peaks_failed") % i18n.shown(e), 8000)
            return
        try:
            # ROIs cut at the spectrum's ends like "Auto find peaks" (A037)
            peaks = driver.detect_peak_rois(self.state, path=path, fwhm=fwhm,
                                            threshold=threshold)
        except OSError:
            self.statusBar().showMessage(
                tr("msg.win.file_unreadable") % os.path.basename(path), 4000)
            return
        if not peaks:
            self.statusBar().showMessage(tr("msg.win.no_peaks"), 4000)
            return
        for lo, hi in peaks:
            self.state.add_user_roi(path, lo, hi)
        config_bridge.set_user_rois(self.state.user_rois)
        self.displayroi.setChecked(True)
        self._refresh_preview()
        self.statusBar().showMessage(
            tr("msg.win.peak_rois_added") % (len(peaks), os.path.basename(path)),
            4000)

    def _open_help(self):
        self._exec_dialog(self._build_help_dialog())

    def _open_documentation(self):
        """Help → Documentation (A042): the HTML handbook (A035) in the
        system's browser. Not built yet: a note how to build it instead
        of an error; the browser refusing: the path to open by hand."""
        path = handbook_index_path()
        title = tr("dialog.documentation.title")
        if not os.path.isfile(path):
            QMessageBox.information(
                self, title, tr("dialog.documentation.missing",
                                path=path, command=HANDBOOK_BUILD_COMMAND))
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            QMessageBox.warning(self, title,
                                tr("dialog.documentation.not_opened", path=path))

    def _about_html(self) -> str:
        """Help → About (A042): version, licence, author, the nuclide data
        (A025), gnuplot, where the documentation is and where the settings
        are saved (A049) — in the current language."""
        from plotspe.core.gnuplot_backend import (gnuplot_executable,
                                                  gnuplot_version)
        esc = html.escape
        from plotspe.core import gnuplot_backend, plot_engine
        version = gnuplot_version()
        if version:
            gnuplot = tr("dialog.about.gnuplot", version=esc(version))
        elif (not plot_engine.gnuplot_found()
              and plot_engine.matplotlib_found()):
            # gnuplot is optional (A057): matplotlib draws instead
            gnuplot = tr("dialog.about.gnuplot_optional",
                         exe=esc(gnuplot_executable()),
                         install=esc(i18n.shown(
                             gnuplot_backend.install_hint())))
        else:
            gnuplot = tr("dialog.about.gnuplot_missing",
                         exe=esc(gnuplot_executable()))
        handbook = handbook_index_path()
        if os.path.isfile(handbook):
            docs = tr("dialog.about.docs",
                      url=esc(QUrl.fromLocalFile(handbook).toString()),
                      path=esc(handbook))
        else:
            docs = tr("dialog.about.docs_missing",
                      command=esc(HANDBOOK_BUILD_COMMAND))
        return ("<h3>plotSPE %s</h3>" % esc(plotspe.__version__)
                + "<p>%s</p>" % tr("dialog.about.summary")
                + "<p>%s<br>%s</p>" % (
                    tr("dialog.about.author", author=esc(plotspe.__author__)),
                    tr("dialog.about.license",
                       license=esc(plotspe.__license__)))
                + "<p>%s</p>" % tr("dialog.about.warranty")
                + "<p>%s</p>" % tr("dialog.about.third_party")
                + _nuclide_data_html()
                + "<p>%s<br>%s<br>%s</p>" % (
                    gnuplot, docs, tr("dialog.about.config", path=esc(
                        config_bridge.config_path())))
                + "<p>%s</p>" % tr("dialog.about.powered"))

    def _open_about(self):
        QMessageBox.about(self, tr("dialog.about.title"), self._about_html())

    # ----------------------------------------------------------------- close
    def closeEvent(self, ev):
        # The config file could not be read at start: the window shows
        # defaults, and saving would silently replace the user's settings —
        # only after asking (the default answer keeps the file untouched).
        save = True
        overwrite = bool(config_bridge.unread_problem())
        if overwrite:
            save = self._confirm_overwrite_unread()
        if save:
            try:
                self._commit_state()
                self._save_state(overwrite)
            except Exception as e:
                # never lose the session's settings without a word
                QMessageBox.warning(
                    self, tr("msg.win.settings_not_saved_title"),
                    tr("msg.win.settings_not_saved")
                    % (config_bridge.config_path(), type(e).__name__,
                       i18n.shown(e)))
            try:
                self._save_ui_prefs()
            except Exception:
                pass
        self._interactive.close()
        super().closeEvent(ev)


# What "Save" writes over an unread config file (``config_bridge.save_state``
# = config1/config2 + ``_extras_jsonable``) and what it leaves alone — the
# question of ``_confirm_overwrite_unread`` (A012 punkt 16): the catalogue
# texts "msg.win.unread_replaced" and "msg.win.unread_kept" (A041).


def _apply_roicolor(win):
    from .widgets import _apply_btn_color
    _apply_btn_color(win.roicolor_btn,
                     win.state.get("roicolor") or driver.ROI_FALLBACK_COLOR)


#: Qt's translation of its own texts, installed on the application while a
#: language other than English is current (see install_qt_translation)
_qt_translator = None


def install_qt_translation(language):
    """Qt's own texts in *language* (A040): the standard buttons of every
    dialog and message box (OK, Cancel, Yes, No, Close …) and the context
    menus of the text fields come from Qt, not from the catalogue — Qt
    ships their translations (``qtbase_<language>.qm``). The one installed
    before is removed; English needs none. A missing file only leaves
    Qt's texts English. Returns whether a translation is installed. A
    dialog built afterwards shows the new texts (the dialogs are modal, so
    none is open while the language changes)."""
    global _qt_translator
    app = QApplication.instance()
    if app is None:
        return False
    if _qt_translator is not None:
        app.removeTranslator(_qt_translator)
        _qt_translator = None
    if language == i18n.DEFAULT:
        return False
    translator = QTranslator(app)
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if not translator.load("qtbase_" + language, folder):
        return False
    app.installTranslator(translator)
    _qt_translator = translator
    return True


def build_app(argv=None):
    """Build the QApplication + main window without entering the event loop.

    Returns the :class:`ModernWindow`. Used by the headless build-check and by
    :func:`main`. Loads the shared config into a GuiState. Files in ``argv``
    are taken in exactly like files dropped onto the window: a ``.json``
    configuration is applied first, then the spectra are added as rows."""
    app = QApplication.instance() or QApplication(argv or sys.argv[:1])
    # only when it differs: re-applying a style sheet re-polishes every
    # widget of the application
    qss = theme_qss(dark=is_dark(
        theme_of_pref(config_bridge.get_ui_pref("dark", True)),
        system_color_scheme()))
    if app.styleSheet() != qss:
        app.setStyleSheet(qss)

    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "assets", "app_icon.svg")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    # an unreadable config is moved aside now, while the user can be told,
    # instead of at the first write some time later
    config_bridge.rescue_unreadable_config()
    config_bridge.remove_stale_temp_files()   # of a hard-killed write (A012)
    # the language of the interface (A039): config key "language", missing
    # = English — before the window builds its texts; Qt's own texts too
    # (A040)
    install_qt_translation(i18n.set_language(config_bridge.get_language()))
    state = config_bridge.load_state()
    # the nuclide database of the setting (A025); opened on first use
    _nuclides.set_database_path(config_bridge.get_nuclide_database())
    _nuclides.set_library(config_bridge.get_nuclide_library())     # A026

    win = ModernWindow(state)
    if os.path.exists(icon_path):
        win.setWindowIcon(QIcon(icon_path))
    # a folder among them gives its spectra (A048), as when dropped
    skipped = []
    spectra, configs = _spectrum_inputs(
        argv if argv is not None else sys.argv[1:], skipped)
    win._open_inputs(spectra, configs, skipped)
    return win


def main(argv=None):
    """Standalone entry point: build the window, show it, run the event loop."""
    app = QApplication.instance() or QApplication(sys.argv)
    win = build_app(argv)
    win.show()
    # gnuplot missing: said calmly, without blocking (A049, A057)
    win._check_gnuplot()
    # settings no longer beside the program (read-only folder, A051)
    win._report_config_elsewhere()
    # read the nuclide lines (~1.5 s) in the background instead of at the
    # first ROI card; a database that cannot be used is said once started
    _nuclides.preload()
    QTimer.singleShot(1500, win._report_nuclide_data)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
