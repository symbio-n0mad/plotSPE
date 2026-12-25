"""Calibration dialogs for the modern GUI (modern GUI only; the classic
tkinter path and the shared core stay untouched).

Energy calibration ("Calibration -> Energy calibration...")
    Builds calibration points (``core.calibrate.CalPoint``) for ONE spectrum
    file from three sources — ROI centroids of that file, manual
    channel/energy entry, and nuclide-assisted suggestions
    (``core.nuclides.suggest_calibration``) — fits them with
    ``core.calibrate.fit_energy_calibration`` (degree 1..3) and applies the
    result as a per-file OVERRIDE (``GuiState.energy_cal``). The .spe file is
    never rewritten; the driver gives the override precedence over the file's
    own $MCA_CAL/$ENER_FIT, so plot, preview, ROI analysis and the marker all
    follow it automatically.

    Documented approximations / limits:

    * The channel uncertainty offered for a ROI centroid is ``FWHM / 2.355``
      — the Gaussian sigma of the PEAK, used as a practical stand-in for the
      centroid uncertainty (the true statistical centroid error is smaller,
      roughly ``sigma / sqrt(N)``). It is stored on the point but does not
      enter the fit weights (see ``core.calibrate``).
    * Degree-3 fits can be inspected (coefficients, residuals) but not
      APPLIED: the plot pipeline's coefficient convention is the quadratic
      ``$ENER_FIT`` triple ``(k0, k1, k2)``. Degree-1 fits are padded with
      0.0 to that length.

    Calibration lists are exported/imported as plain text, one spectrum per
    line — ``<basename>: <k0> <k1> <k2>`` — the calibration-list format
    HDTV's ``cal position read``/``write`` uses (names are basenames; import
    matches them against the loaded rows, with or without extension).

Efficiency curve ("Calibration -> Efficiency curve...")
    Collects efficiency support points (manual entry, 2-3-column CSV import,
    or from the reference spectrum's ROI net areas via
    ``core.efficiency.efficiency_points_from_rois``), fits the log-log
    polynomial (``core.efficiency.fit_efficiency``, degree 1..5, default 4)
    and stores the curve for the chosen TARGET (A004): "this spectrum" (the
    reference spectrum's own curve, ``GuiState.efficiency_curves``) or
    "shared" (``GuiState.efficiency``, used by every spectrum without a curve
    of its own). A curve only takes effect for spectra whose Efficiency
    column is set to "Curve"; in "Scalar" mode the numbers are unchanged.

    Documented simplification: points derived from ROIs use the activity the
    user enters as the activity AT MEASUREMENT TIME — there is no reference
    date and no decay correction.

Both dialogs mutate the passed ``GuiState`` and report changes through the
``on_applied`` callback (the main window persists the modern store and
refreshes preview/panels there); user feedback goes to an inline status
label, never to modal message boxes.
"""

from __future__ import annotations

import math
import os
import re

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QGridLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from plotspe.core.calibrate import (
    CalPoint, CalibrationError, fit_energy_calibration,
)
from plotspe.core.efficiency import (
    EffPoint, EfficiencyError, fit_efficiency, efficiency_points_from_rois,
)
from plotspe.core import efficiency_presets, filetypes, nuclides
from plotspe.core import efficiency as eff_core

from . import driver
from .theme import palette
from .widgets import file_dialog_options
from plotspe.i18n import shown, tr

#: FWHM -> Gaussian sigma divisor (2 * sqrt(2 * ln 2)); module docstring.
FWHM_TO_SIGMA = 2.355

#: |centroid - line| window (keV) for nuclide candidates / from-ROI points.
MATCH_TOLERANCE_KEV = 2.0

#: the column headers of the tables (catalogue keys; A040)
_POINT_COLS = ["dialog.calibration.col_channel",
               "dialog.calibration.col_channel_sigma",
               "dialog.calibration.col_energy",
               "dialog.calibration.col_energy_sigma",
               "dialog.calibration.col_label"]
_RESIDUAL_COLS = ["dialog.calibration.col_channel",
                  "dialog.calibration.col_e_given",
                  "dialog.calibration.col_e_fit",
                  "dialog.calibration.col_residual"]
_EFF_POINT_COLS = ["dialog.calibration.col_energy",
                   "dialog.calibration.col_efficiency",
                   "dialog.calibration.col_sigma",
                   "dialog.calibration.col_label"]
_EFF_RESIDUAL_COLS = ["dialog.calibration.col_energy",
                      "dialog.calibration.col_eps_given",
                      "dialog.calibration.col_eps_fit",
                      "dialog.calibration.col_residual_log"]


def _fmt(value):
    """Cell text for an optional number (shortest round-trip repr)."""
    return "" if value is None else str(float(value))


def _cell_float(table, row, col):
    """Float value of one table cell, or None when empty. Raises ValueError
    with a readable message on non-numeric input."""
    item = table.item(row, col)
    text = (item.text() if item is not None else "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        raise ValueError(tr("dialog.calibration.not_a_number") % (row + 1, text))


def _cell_text(table, row, col):
    item = table.item(row, col)
    return item.text().strip() if item is not None else ""


def _make_table(columns, parent=None):
    """A table with the headers of the catalogue keys *columns*."""
    t = QTableWidget(0, len(columns), parent)
    t.setHorizontalHeaderLabels([tr(key) for key in columns])
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(22)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    return t


def _nuclide_names():
    try:
        return sorted(nuclides.load_nuclides().keys())
    except Exception:
        return []


def read_cal_list(path):
    """Parse a calibration-list file (module docstring format) into
    ``{name: [k0, k1, ...]}``. Blank lines and ``#`` comments are skipped;
    malformed lines raise ValueError with the line number."""
    entries = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            name, sep, rest = line.rpartition(":")
            if not sep:
                raise ValueError(tr("dialog.calibration.line_missing_colon") % lineno)
            try:
                coeffs = [float(v) for v in rest.split()]
            except ValueError:
                raise ValueError(tr("dialog.calibration.line_not_numeric") % lineno)
            if len(coeffs) < 2:
                raise ValueError(tr("dialog.calibration.line_too_few") % lineno)
            entries[name.strip()] = coeffs
    return entries


def write_cal_list(path, entries):
    """Write ``{name: coeffs}`` in the calibration-list format (one
    ``name: k0 k1 k2`` line per entry, sorted by name)."""
    with open(path, "w", encoding="utf-8") as f:
        for name in sorted(entries):
            coeffs = " ".join(str(float(k)) for k in entries[name])
            f.write("%s: %s\n" % (name, coeffs))


class EnergyCalibrationDialog(QDialog):
    """Per-file energy calibration: points table + fit + override apply
    (see the module docstring for sources, conventions and limits)."""

    def __init__(self, state, parent=None, on_applied=None,
                 reference_path=None):
        super().__init__(parent)
        self.state = state
        self._on_applied = on_applied or (lambda: None)
        self._colors = palette(getattr(parent, "dark", True))
        self._fit = None
        self.setWindowTitle(tr("dialog.energy_cal.title"))
        self.setMinimumWidth(760)

        root = QVBoxLayout(self)

        # --- file selection + override status ---
        frow = QHBoxLayout()
        frow.addWidget(QLabel(tr("dialog.energy_cal.file")))
        self.file_combo = QComboBox()
        for path in state.enabled_filenames():
            self.file_combo.addItem(os.path.basename(path), path)
        if reference_path is not None:
            idx = self.file_combo.findData(reference_path)
            if idx >= 0:
                self.file_combo.setCurrentIndex(idx)
        frow.addWidget(self.file_combo, 1)
        self.override_label = QLabel("")
        self.override_label.setProperty("role", "hint")
        frow.addWidget(self.override_label)
        root.addLayout(frow)

        # --- sources (left) + points (right) ---
        mid = QHBoxLayout()

        src = QGroupBox(tr("dialog.energy_cal.centroids"))
        sv = QVBoxLayout(src)
        self.centroid_list = QListWidget()
        self.centroid_list.itemDoubleClicked.connect(
            lambda _item: self._add_centroid())
        sv.addWidget(self.centroid_list, 1)
        add_c = QPushButton(tr("dialog.energy_cal.add_centroid"))
        add_c.clicked.connect(self._add_centroid)
        sv.addWidget(add_c)
        nrow = QHBoxLayout()
        nrow.addWidget(QLabel(tr("dialog.calibration.nuclide")))
        self.nuclide_combo = QComboBox()
        self.nuclide_combo.addItems(_nuclide_names())
        nrow.addWidget(self.nuclide_combo, 1)
        suggest = QPushButton(tr("dialog.energy_cal.suggest"))
        suggest.setToolTip(tr("dialog.energy_cal.suggest_tip"))
        suggest.clicked.connect(self._suggest)
        nrow.addWidget(suggest)
        sv.addLayout(nrow)
        mid.addWidget(src, 2)

        pts = QGroupBox(tr("dialog.energy_cal.points"))
        pv = QVBoxLayout(pts)
        self.points_table = _make_table(_POINT_COLS)
        pv.addWidget(self.points_table, 1)
        prow = QHBoxLayout()
        add_p = QPushButton(tr("dialog.calibration.add_point"))
        add_p.clicked.connect(lambda: self._append_point_row())
        rem_p = QPushButton(tr("dialog.calibration.remove_selected"))
        rem_p.clicked.connect(self._remove_selected_points)
        prow.addWidget(add_p)
        prow.addWidget(rem_p)
        prow.addStretch(1)
        pv.addLayout(prow)
        mid.addWidget(pts, 3)
        root.addLayout(mid, 1)

        # --- fit ---
        fitg = QGroupBox(tr("dialog.calibration.fit_group"))
        fv = QVBoxLayout(fitg)
        frow2 = QHBoxLayout()
        frow2.addWidget(QLabel(tr("dialog.calibration.degree")))
        self.degree_combo = QComboBox()
        self.degree_combo.addItems(["1", "2", "3"])
        frow2.addWidget(self.degree_combo)
        fit_btn = QPushButton(tr("dialog.calibration.fit"))
        fit_btn.clicked.connect(self._run_fit)
        frow2.addWidget(fit_btn)
        self.result_label = QLabel("")
        frow2.addWidget(self.result_label, 1)
        fv.addLayout(frow2)
        self.residual_table = _make_table(_RESIDUAL_COLS)
        self.residual_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.residual_table.setMinimumHeight(110)
        fv.addWidget(self.residual_table)
        root.addWidget(fitg)

        # --- bottom buttons + status ---
        brow = QHBoxLayout()
        imp = QPushButton(tr("dialog.energy_cal.import"))
        imp.clicked.connect(self._import_cal_list)
        exp = QPushButton(tr("dialog.energy_cal.export"))
        exp.clicked.connect(self._export_cal_list)
        brow.addWidget(imp)
        brow.addWidget(exp)
        brow.addStretch(1)
        self.remove_btn = QPushButton(tr("dialog.energy_cal.remove"))
        self.remove_btn.clicked.connect(self._remove_override)
        brow.addWidget(self.remove_btn)
        self.apply_btn = QPushButton(tr("dialog.energy_cal.apply"))
        self.apply_btn.setProperty("accent", "true")
        self.apply_btn.setToolTip(
            tr("dialog.energy_cal.apply_tip"))
        self.apply_btn.clicked.connect(self._apply)
        brow.addWidget(self.apply_btn)
        close = QPushButton(tr("dialog.calibration.close"))
        close.clicked.connect(self.accept)
        brow.addWidget(close)
        root.addLayout(brow)
        self.status = QLabel("")
        self.status.setProperty("role", "hint")
        root.addWidget(self.status)

        self.file_combo.currentIndexChanged.connect(self._on_file_changed)
        self._on_file_changed()

    # ------------------------------------------------------------- helpers
    def current_path(self):
        return self.file_combo.currentData()

    def _say(self, text):
        self.status.setText(text)

    def _on_file_changed(self, *_):
        self._fit = None
        self.residual_table.setRowCount(0)
        self.result_label.setText("")
        self._reload_centroids()
        self._load_points(self.state.cal_points_for(self.current_path() or ""))
        self._update_override_label()

    def _update_override_label(self):
        path = self.current_path()
        coeffs = self.state.energy_cal_for(path) if path else None
        if coeffs is None:
            self.override_label.setText(tr("dialog.energy_cal.no_override"))
        else:
            self.override_label.setText(
                tr("dialog.energy_cal.override_active") + "  ".join("%.6g" % k for k in coeffs))
        self.remove_btn.setEnabled(coeffs is not None)

    def _reload_centroids(self):
        """Fill the centroid list from the selected file's ROI analysis (file
        + user ROIs; the same rows the ROI panel shows)."""
        self.centroid_list.clear()
        path = self.current_path()
        if not path:
            return
        try:
            rows = driver.roi_analysis(self.state)
        except Exception:
            rows = []
        for row in rows:
            if row["path"] != path:
                continue
            sigma = (row["fwhm_ch"] / FWHM_TO_SIGMA
                     if row["fwhm_ch"] else None)
            name = ("U" if row.get("user") else "ROI ") + str(
                row["roi_index"] + 1)
            text = "%s ·  ch %.2f" % (name, row["centroid_ch"])
            text += ("  ± %.2f" % sigma) if sigma is not None else "  ± —"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, (row["centroid_ch"], sigma))
            self.centroid_list.addItem(item)

    # -------------------------------------------------------- points table
    def _append_point_row(self, channel=None, channel_sigma=None,
                          energy=None, energy_sigma=None, label=""):
        t = self.points_table
        r = t.rowCount()
        t.insertRow(r)
        for c, value in enumerate([_fmt(channel), _fmt(channel_sigma),
                                   _fmt(energy), _fmt(energy_sigma),
                                   str(label or "")]):
            t.setItem(r, c, QTableWidgetItem(value))
        return r

    def _remove_selected_points(self):
        rows = sorted({i.row() for i in self.points_table.selectedIndexes()},
                      reverse=True)
        for r in rows:
            self.points_table.removeRow(r)

    def _load_points(self, points):
        self.points_table.setRowCount(0)
        for p in points:
            self._append_point_row(p.get("channel"), p.get("channel_sigma"),
                                   p.get("energy_kev"), p.get("energy_sigma"),
                                   p.get("label", ""))

    def collect_points(self):
        """The table as a list of :class:`CalPoint`. Fully empty rows are
        skipped; rows missing channel or energy raise ValueError."""
        points = []
        t = self.points_table
        for r in range(t.rowCount()):
            ch = _cell_float(t, r, 0)
            ch_sig = _cell_float(t, r, 1)
            e = _cell_float(t, r, 2)
            e_sig = _cell_float(t, r, 3)
            label = _cell_text(t, r, 4)
            if ch is None and e is None and not label:
                continue
            if ch is None or e is None:
                raise ValueError(
                    tr("dialog.energy_cal.row_incomplete") % (r + 1))
            points.append(CalPoint(channel=ch, channel_sigma=ch_sig,
                                   energy_kev=e, energy_sigma=e_sig,
                                   label=label))
        return points

    def _point_dicts(self, points):
        return [{"channel": p.channel, "channel_sigma": p.channel_sigma,
                 "energy_kev": p.energy_kev, "energy_sigma": p.energy_sigma,
                 "label": p.label} for p in points]

    # ------------------------------------------------------------- sources
    def _add_centroid(self):
        item = self.centroid_list.currentItem()
        if item is None:
            self._say(tr("dialog.energy_cal.select_centroid"))
            return
        ch, sigma = item.data(Qt.UserRole)
        self._append_point_row(channel=ch, channel_sigma=sigma)
        self._say(tr("dialog.energy_cal.centroid_added"))

    def _centroid_channels(self):
        """(channel, sigma) of every listed centroid of the selected file."""
        return [self.centroid_list.item(i).data(Qt.UserRole)
                for i in range(self.centroid_list.count())]

    def _suggest(self):
        nuclide = self.nuclide_combo.currentText()
        centroids = self._centroid_channels()
        if not nuclide and nuclides.library_error():
            self._say(tr("dialog.energy_cal.no_library") % nuclides.library_error())
            return
        if not nuclide or not centroids:
            self._say(tr("dialog.energy_cal.need_nuclide"))
            return
        points = nuclides.suggest_calibration(
            [ch for ch, _sig in centroids], nuclide)
        if not points:
            self._say(tr("dialog.energy_cal.no_consensus") % nuclide)
            return
        sigma_of = {ch: sig for ch, sig in centroids}
        self.points_table.setRowCount(0)
        for p in points:
            self._append_point_row(p.channel, sigma_of.get(p.channel),
                                   p.energy_kev, p.energy_sigma, p.label)
        self._say(tr("dialog.energy_cal.matched") % (len(points), len(centroids), nuclide))

    # ----------------------------------------------------------------- fit
    def _run_fit(self):
        """Fit the table points; show coefficients, chi2/ndf and residuals
        (|residual| > 3 sigma_fit in the danger colour)."""
        try:
            points = self.collect_points()
            fit = fit_energy_calibration(
                points, degree=int(self.degree_combo.currentText()))
        except (ValueError, CalibrationError) as exc:
            self._fit = None
            self.residual_table.setRowCount(0)
            self.result_label.setText("")
            self._say(tr("dialog.calibration.fit_failed") % shown(exc))
            return None
        self._fit = fit
        coeff_text = "  ".join("k%d=%.8g" % (i, k)
                               for i, k in enumerate(fit.coeffs))
        ndf_text = ("χ²/ndf = %.4g / %d" % (fit.chi2, fit.ndf)
                    if fit.ndf > 0 else "χ² = %.4g (ndf 0)" % fit.chi2)
        self.result_label.setText(coeff_text + "    " + ndf_text)
        t = self.residual_table
        t.setRowCount(len(fit.residuals))
        danger = QColor(self._colors["danger"])
        for r, res in enumerate(fit.residuals):
            sigma = fit.predict_sigma(res.channel)   # None: no band (A037)
            band = 3.0 * sigma if sigma is not None else 0.0
            bad = band > 0 and abs(res.residual_kev) > band
            for c, text in enumerate(["%.3f" % res.channel,
                                      "%.3f" % res.given_kev,
                                      "%.3f" % res.fitted_kev,
                                      "%+.4f" % res.residual_kev]):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if bad:
                    item.setForeground(danger)
                    item.setToolTip(tr("dialog.energy_cal.residual_tip"))
                t.setItem(r, c, item)
        self._say(tr("dialog.calibration.fitted") % len(fit.residuals))
        return fit

    # --------------------------------------------------------------- apply
    def _apply(self):
        path = self.current_path()
        if not path:
            self._say(tr("dialog.energy_cal.no_file"))
            return
        fit = self._run_fit()
        if fit is None:
            return
        if fit.degree > 2:
            self._say(tr("dialog.energy_cal.cubic"))
            return
        self.state.set_energy_cal(path, fit.coeffs)
        self.state.set_cal_points(path, self._point_dicts(fit.points))
        self._update_override_label()
        self._on_applied()
        self._say(tr("dialog.energy_cal.applied") % os.path.basename(path))

    def _remove_override(self):
        path = self.current_path()
        if not path:
            return
        self.state.remove_energy_cal(path)
        self._update_override_label()
        self._on_applied()
        self._say(tr("dialog.energy_cal.removed") % os.path.basename(path))

    # ------------------------------------------------------- cal-list I/O
    def _export_cal_list(self):
        if not self.state.energy_cal:
            self._say(tr("dialog.energy_cal.nothing_to_export"))
            return
        path, _ = QFileDialog.getSaveFileName(
            self, tr("dialog.energy_cal.export_title"), "energy.cal",
            filetypes.dialog_filter(kinds=(filetypes.CALIBRATION_LIST,)),
            options=file_dialog_options())
        if not path:
            return
        self.export_cal_list_to(path)

    def export_cal_list_to(self, path):
        entries = {os.path.basename(file_path): coeffs
                   for file_path, coeffs in self.state.energy_cal.items()}
        write_cal_list(path, entries)
        # the .cal format keys by basename (HDTV compatibility): same-named
        # files from different folders collapse to one entry
        lost = len(self.state.energy_cal) - len(entries)
        if lost:
            self._say(tr("dialog.energy_cal.wrote_dropped")
                      % (len(entries), os.path.basename(path), lost))
        else:
            self._say(tr("dialog.energy_cal.wrote")
                      % (len(entries), os.path.basename(path)))

    def _import_cal_list(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dialog.energy_cal.import_title"), "",
            filetypes.dialog_filter(kinds=(filetypes.CALIBRATION_LIST,)),
            options=file_dialog_options())
        if not path:
            return
        self.import_cal_list_from(path)

    def import_cal_list_from(self, path):
        try:
            entries = read_cal_list(path)
        except (OSError, ValueError) as exc:
            self._say(tr("dialog.energy_cal.import_failed") % shown(exc))
            return 0
        applied = 0
        refused = []
        for row_path in [r.file_path for r in self.state.rows
                         if r.file_path.strip()]:
            base = os.path.basename(row_path)
            stem = os.path.splitext(base)[0]
            coeffs = entries.get(base, entries.get(stem))
            if coeffs is None:
                continue
            try:
                self.state.set_energy_cal(row_path, coeffs)
            except ValueError:
                # a cubic entry: refused like a cubic fit in this dialog,
                # never cut to k0 k1 k2 silently (A037 Punkt 5)
                refused.append(base)
                continue
            applied += 1
        if applied:
            self._on_applied()
        self._update_override_label()
        text = (tr("dialog.energy_cal.imported")
                % (applied, os.path.basename(path)))
        if refused:
            text += (tr("dialog.energy_cal.import_cubic") % ", ".join(refused))
        self._say(text)
        return applied


class _EffCurvePreview(QWidget):
    """Small QPainter miniature of the efficiency fit: log-log axes hinted
    by decade gridlines, the support points, the fitted curve and its
    ±1σ band. Deliberately independent of the gnuplot preview mechanics —
    this is dialog chrome, not a plot export."""

    _MARGIN = 8

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self._colors = dict(colors)
        self._points = []
        self._curve = None
        self.setMinimumSize(300, 190)

    def set_data(self, points, curve):
        self._points = list(points)
        self._curve = curve
        self.update()

    def _ranges(self):
        import math
        xs = [p.energy_kev for p in self._points if p.energy_kev > 0]
        ys = [p.efficiency for p in self._points if p.efficiency > 0]
        if self._curve is not None:
            xs += [self._curve.e_min_kev, self._curve.e_max_kev]
            for e in (self._curve.e_min_kev, self._curve.e_max_kev):
                v = self._curve.eval(e)
                if v:
                    ys.append(v)
        if not xs or not ys:
            return None
        lx = [math.log10(v) for v in xs]
        ly = [math.log10(v) for v in ys]
        pad = 0.15
        x0, x1 = min(lx), max(lx)
        y0, y1 = min(ly), max(ly)
        x0, x1 = x0 - pad * (x1 - x0 or 1), x1 + pad * (x1 - x0 or 1)
        y0, y1 = y0 - pad * (y1 - y0 or 1), y1 + pad * (y1 - y0 or 1)
        return x0, x1, y0, y1

    def paintEvent(self, ev):
        import math
        c = self._colors
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(self._MARGIN, self._MARGIN,
                                    -self._MARGIN, -self._MARGIN)
        p.setPen(QPen(QColor(c["border"]), 1.0))
        p.setBrush(QColor(c["field"]))
        p.drawRect(rect)
        ranges = self._ranges()
        if ranges is None:
            p.setPen(QPen(QColor(c["subtext"])))
            p.drawText(rect, Qt.AlignCenter, tr("dialog.efficiency.preview_empty"))
            return
        x0, x1, y0, y1 = ranges

        def px(lx):
            return rect.left() + (lx - x0) / (x1 - x0) * rect.width()

        def py(ly):
            return rect.bottom() - (ly - y0) / (y1 - y0) * rect.height()

        # decade gridlines hint the log-log axes
        grid = QColor(c["border"])
        grid.setAlpha(120)
        p.setPen(QPen(grid, 1.0, Qt.DashLine))
        for d in range(int(math.floor(x0)), int(math.ceil(x1)) + 1):
            if x0 <= d <= x1:
                p.drawLine(int(px(d)), rect.top(), int(px(d)), rect.bottom())
        for d in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
            if y0 <= d <= y1:
                p.drawLine(rect.left(), int(py(d)), rect.right(), int(py(d)))

        curve = self._curve
        if curve is not None and curve.e_max_kev > curve.e_min_kev > 0:
            l0 = math.log10(curve.e_min_kev)
            l1 = math.log10(curve.e_max_kev)
            samples = []
            for i in range(81):
                e = 10 ** (l0 + (l1 - l0) * i / 80)
                v = curve.eval(e)
                s = curve.sigma(e)
                if v and v > 0:
                    samples.append((math.log10(e), v, s or 0.0))
            if samples:
                band = QPolygonF()
                for lx, v, s in samples:
                    band.append(QPointF(
                        px(lx), py(math.log10(max(v + s, 1e-300)))))
                for lx, v, s in reversed(samples):
                    band.append(QPointF(
                        px(lx), py(math.log10(max(v - s, 1e-300)))))
                fill = QColor(c["accent"])
                fill.setAlpha(50)
                p.setPen(Qt.NoPen)
                p.setBrush(fill)
                p.drawPolygon(band)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(c["accent"]), 2.0))
                line = QPolygonF()
                for lx, v, _s in samples:
                    line.append(QPointF(px(lx), py(math.log10(v))))
                p.drawPolyline(line)

        p.setPen(QPen(QColor(c["marker"]), 1.5))
        p.setBrush(QColor(c["marker"]))
        for pt in self._points:
            if pt.energy_kev > 0 and pt.efficiency > 0:
                x = px(math.log10(pt.energy_kev))
                y = py(math.log10(pt.efficiency))
                p.drawEllipse(int(x) - 3, int(y) - 3, 6, 6)


class EfficiencyDialog(QDialog):
    """Efficiency curve: support points + log-log fit + preview (see the
    module docstring) — for a chosen TARGET (A004): "this spectrum" (the
    reference spectrum's own curve) or "shared" (the curve of every spectrum
    in curve mode without a curve of its own). "Remove" acts on the target.
    The dialog opens on the curve that applies to the reference spectrum:
    its own when it has one, else the shared one."""

    TARGET_OWN = "own"
    TARGET_SHARED = "shared"

    def __init__(self, state, parent=None, on_applied=None,
                 reference_path=None):
        super().__init__(parent)
        self.state = state
        self._on_applied = on_applied or (lambda: None)
        self._reference_path = reference_path
        self._colors = palette(getattr(parent, "dark", True))
        self._fit = None
        self.setWindowTitle(tr("dialog.efficiency.title"))
        self.setMinimumWidth(820)

        root = QVBoxLayout(self)

        # --- target ---
        trow = QHBoxLayout()
        trow.addWidget(QLabel(tr("dialog.efficiency.target")))
        self.target_combo = QComboBox()
        ref = self._target_path()
        if ref:
            self.target_combo.addItem(
                tr("dialog.efficiency.target_own") % os.path.basename(ref), self.TARGET_OWN)
        self.target_combo.addItem(
            tr("dialog.efficiency.target_shared"), self.TARGET_SHARED)
        if ref and self.state.own_efficiency_curve_dict(ref) is not None:
            self.target_combo.setCurrentIndex(0)
        else:
            self.target_combo.setCurrentIndex(
                self.target_combo.findData(self.TARGET_SHARED))
        self.target_combo.currentIndexChanged.connect(self._on_target_change)
        trow.addWidget(self.target_combo)
        trow.addStretch(1)
        # A044: the shared curve — the fitted one or a built-in preset (the
        # same choice as "Shared curve" in the main window)
        trow.addWidget(QLabel(tr("dialog.efficiency.source")))
        self.source_combo = QComboBox()
        self.source_combo.addItem(tr("main.eff_source_fitted"), "")
        for key, preset in efficiency_presets.PRESETS.items():
            self.source_combo.addItem(
                tr("main.eff_source_preset", name=preset.name), key)
        self._sync_source_combo()
        self.source_combo.currentIndexChanged.connect(self._on_source_change)
        trow.addWidget(self.source_combo)
        root.addLayout(trow)

        mid = QHBoxLayout()

        # --- points ---
        ptg = QGroupBox(tr("dialog.efficiency.points"))
        pv = QVBoxLayout(ptg)
        self.points_table = _make_table(_EFF_POINT_COLS)
        pv.addWidget(self.points_table, 1)
        prow = QHBoxLayout()
        add_p = QPushButton(tr("dialog.calibration.add_point"))
        add_p.clicked.connect(lambda: self._append_point_row())
        rem_p = QPushButton(tr("dialog.calibration.remove_selected"))
        rem_p.clicked.connect(self._remove_selected_points)
        csv_b = QPushButton(tr("dialog.efficiency.import_csv"))
        csv_b.setToolTip(tr("dialog.efficiency.import_csv_tip"))
        csv_b.clicked.connect(self._import_csv)
        prow.addWidget(add_p)
        prow.addWidget(rem_p)
        prow.addWidget(csv_b)
        prow.addStretch(1)
        pv.addLayout(prow)
        # A044: the support points of a built-in preset as a source of points
        lrow = QHBoxLayout()
        self.preset_combo = QComboBox()
        for key, preset in efficiency_presets.PRESETS.items():
            self.preset_combo.addItem(
                tr("main.eff_source_preset", name=preset.name), key)
        lrow.addWidget(self.preset_combo)
        load_p = QPushButton(tr("dialog.efficiency.load_preset"))
        load_p.setToolTip(tr("dialog.efficiency.load_preset_tip"))
        load_p.clicked.connect(self._load_preset)
        self.load_preset_btn = load_p
        lrow.addWidget(load_p)
        lrow.addStretch(1)
        pv.addLayout(lrow)

        roi_g = QGroupBox(tr("dialog.efficiency.from_rois_group"))
        rg = QGridLayout(roi_g)
        rg.addWidget(QLabel(tr("dialog.calibration.nuclide")), 0, 0)
        self.nuclide_combo = QComboBox()
        self.nuclide_combo.addItems(_nuclide_names())
        rg.addWidget(self.nuclide_combo, 0, 1)
        rg.addWidget(QLabel(tr("dialog.efficiency.activity")), 0, 2)
        self.activity_edit = QLineEdit()
        self.activity_edit.setMaximumWidth(110)
        rg.addWidget(self.activity_edit, 0, 3)
        from_rois = QPushButton(tr("dialog.efficiency.from_rois"))
        from_rois.clicked.connect(self._from_rois)
        rg.addWidget(from_rois, 0, 4)
        hint = QLabel(tr("dialog.efficiency.from_rois_hint"))
        hint.setProperty("role", "hint")
        rg.addWidget(hint, 1, 0, 1, 5)
        pv.addWidget(roi_g)
        mid.addWidget(ptg, 3)

        # --- preview ---
        prevg = QGroupBox(tr("dialog.efficiency.preview"))
        prv = QVBoxLayout(prevg)
        self.curve_preview = _EffCurvePreview(self._colors)
        prv.addWidget(self.curve_preview, 1)
        # A062: what a spectrum channel outside the curve's range gets — a
        # setting of every curve (config2 "eff_outside"), next to the curve
        # whose range it is about; takes effect at once, like "Shared curve"
        orow = QHBoxLayout()
        orow.addWidget(QLabel(tr("dialog.efficiency.outside")))
        self.outside_combo = QComboBox()
        for key, text in (
                (eff_core.EXTRAPOLATE, tr("dialog.efficiency.outside_extrapolate")),
                (eff_core.RAW, tr("dialog.efficiency.outside_raw")),
                (eff_core.HIDE, tr("dialog.efficiency.outside_hide"))):
            self.outside_combo.addItem(text, key)
        self.outside_combo.setToolTip(tr(
            "dialog.efficiency.outside_tip",
            below=eff_core.EXTRAPOLATION_BELOW,
            above=eff_core.EXTRAPOLATION_ABOVE))
        self.outside_combo.setCurrentIndex(self.outside_combo.findData(
            eff_core.outside_mode_of(self.state.get("eff_outside"))))
        self.outside_combo.currentIndexChanged.connect(self._on_outside_change)
        orow.addWidget(self.outside_combo, 1)
        prv.addLayout(orow)
        mid.addWidget(prevg, 2)
        root.addLayout(mid, 1)

        # --- fit ---
        fitg = QGroupBox(tr("dialog.calibration.fit_group"))
        fv = QVBoxLayout(fitg)
        frow = QHBoxLayout()
        frow.addWidget(QLabel(tr("dialog.calibration.degree")))
        self.degree_combo = QComboBox()
        self.degree_combo.addItems(["1", "2", "3", "4", "5"])
        self.degree_combo.setCurrentText("4")
        frow.addWidget(self.degree_combo)
        fit_btn = QPushButton(tr("dialog.calibration.fit"))
        fit_btn.clicked.connect(self._run_fit)
        frow.addWidget(fit_btn)
        self.result_label = QLabel("")
        frow.addWidget(self.result_label, 1)
        fv.addLayout(frow)
        self.residual_table = _make_table(_EFF_RESIDUAL_COLS)
        self.residual_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.residual_table.setMinimumHeight(100)
        fv.addWidget(self.residual_table)
        root.addWidget(fitg)

        # --- bottom ---
        brow = QHBoxLayout()
        brow.addStretch(1)
        self.remove_btn = QPushButton(tr("dialog.efficiency.remove"))
        self.remove_btn.setToolTip(tr("dialog.efficiency.remove_tip"))
        self.remove_btn.clicked.connect(self._remove_curve)
        brow.addWidget(self.remove_btn)
        self.apply_btn = QPushButton(tr("dialog.efficiency.apply"))
        self.apply_btn.setProperty("accent", "true")
        self.apply_btn.setToolTip(
            tr("dialog.efficiency.apply_tip"))
        self.apply_btn.clicked.connect(self._apply)
        brow.addWidget(self.apply_btn)
        close = QPushButton(tr("dialog.calibration.close"))
        close.clicked.connect(self.accept)
        brow.addWidget(close)
        root.addLayout(brow)
        self.status = QLabel("")
        self.status.setProperty("role", "hint")
        root.addWidget(self.status)

        self._load_points(self._target_points())
        self._update_remove_btn()

    # ------------------------------------------------------------- target
    def _target_path(self):
        """The reference spectrum: the given path, else the first enabled
        spectrum (as ``driver.spectrum_view`` picks it); None without one."""
        files = self.state.enabled_filenames()
        if self._reference_path in files:
            return self._reference_path
        return files[0] if files else None

    def target(self):
        return self.target_combo.currentData() or self.TARGET_SHARED

    def _target_curve(self):
        if self.target() == self.TARGET_OWN:
            return self.state.own_efficiency_curve_dict(self._target_path())
        return self.state.efficiency_curve_dict()

    def _target_points(self):
        if self.target() == self.TARGET_OWN:
            return self.state.own_efficiency_points(self._target_path())
        return self.state.efficiency.get("points") or []

    # ------------------------------------------------- A044: shared curve
    def _sync_source_combo(self):
        """Show the stored choice of the shared curve; a preset this version
        does not know gets its own item (as in the main window)."""
        key = efficiency_presets.name_of(self.state.efficiency_preset())
        known = efficiency_presets.PRESETS.get(key.lower())
        key = known.key if known is not None else key
        idx = self.source_combo.findData(key)
        if idx < 0:
            self.source_combo.addItem(tr("main.eff_source_preset", name=key), key)
            idx = self.source_combo.count() - 1
        self.source_combo.blockSignals(True)
        self.source_combo.setCurrentIndex(idx)
        self.source_combo.blockSignals(False)

    def _on_source_change(self, *_):
        """The shared curve becomes the chosen preset (stored with its
        coefficients) or the fitted curve again; the fitted curve and its
        points stay stored."""
        key = self.source_combo.currentData() or None
        if key is not None and key.lower() not in efficiency_presets.PRESETS:
            self.state.efficiency["preset"] = {"name": key}
        else:
            self.state.set_efficiency_preset(key)
        curve = efficiency_presets.curve_of(self.state.efficiency_preset()) \
            if key else None
        if curve is not None:
            self._say(tr("dialog.efficiency.preset_chosen",
                         name=efficiency_presets.display_name(key),
                         e_min=curve.e_min_kev, e_max=curve.e_max_kev))
        else:
            self._say(tr("dialog.efficiency.fitted_chosen"))
        self._on_applied()

    def _on_outside_change(self, *_):
        """The rule outside the curve's range (A062) for every spectrum
        divided by a curve; the preview follows at once."""
        mode = self.outside_combo.currentData() or eff_core.EXTRAPOLATE
        self.state.set("eff_outside", mode)
        self._say(tr("dialog.efficiency.outside_chosen",
                     rule=self.outside_combo.currentText()))
        self._on_applied()

    def _load_preset(self):
        """Put the support points of the preset of the list into the table,
        set its degree and fit — Apply then stores that very curve for the
        target (the coefficients are those of the preset)."""
        preset = efficiency_presets.get(self.preset_combo.currentData())
        self._load_points(self._point_dicts(preset.points))
        self.degree_combo.setCurrentText(str(preset.degree))
        self._run_fit()
        self._say(tr("dialog.efficiency.preset_loaded", count=len(preset.points),
                     name=preset.name, degree=preset.degree))

    def _on_target_change(self, *_):
        self._fit = None
        self.residual_table.setRowCount(0)
        self.result_label.setText("")
        self._load_points(self._target_points())
        self.curve_preview.set_data(self._safe_points(), None)
        self._update_remove_btn()
        self._say("")

    # ------------------------------------------------------------- helpers
    def _say(self, text):
        self.status.setText(text)

    def _update_remove_btn(self):
        self.remove_btn.setEnabled(self._target_curve() is not None)

    def _append_point_row(self, energy=None, efficiency=None, sigma=None,
                          label=""):
        t = self.points_table
        r = t.rowCount()
        t.insertRow(r)
        for c, value in enumerate([_fmt(energy), _fmt(efficiency),
                                   _fmt(sigma), str(label or "")]):
            t.setItem(r, c, QTableWidgetItem(value))
        return r

    def _remove_selected_points(self):
        rows = sorted({i.row() for i in self.points_table.selectedIndexes()},
                      reverse=True)
        for r in rows:
            self.points_table.removeRow(r)

    def _load_points(self, points):
        self.points_table.setRowCount(0)
        for p in points:
            self._append_point_row(p.get("energy_kev"), p.get("efficiency"),
                                   p.get("sigma"), p.get("label", ""))

    def collect_points(self):
        """The table as a list of :class:`EffPoint` (empty rows skipped)."""
        points = []
        t = self.points_table
        for r in range(t.rowCount()):
            e = _cell_float(t, r, 0)
            eff = _cell_float(t, r, 1)
            sigma = _cell_float(t, r, 2)
            label = _cell_text(t, r, 3)
            if e is None and eff is None and not label:
                continue
            if e is None or eff is None:
                raise ValueError(
                    tr("dialog.efficiency.row_incomplete")
                    % (r + 1))
            points.append(EffPoint(energy_kev=e, efficiency=eff, sigma=sigma,
                                   label=label))
        return points

    def _point_dicts(self, points):
        return [{"energy_kev": p.energy_kev, "efficiency": p.efficiency,
                 "sigma": p.sigma, "label": p.label} for p in points]

    # ------------------------------------------------------------- sources
    def _import_csv(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dialog.efficiency.import_title"), "",
            filetypes.dialog_filter(kinds=(filetypes.TABLE,)),
            options=file_dialog_options())
        if not path:
            return
        self.import_csv_from(path)

    def import_csv_from(self, path):
        """Append points from a simple 2-3-column file (module docstring);
        non-numeric lines (headers) are skipped. Returns the appended count."""
        import re
        added = 0
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for raw in f:
                    line = raw.split("#", 1)[0].strip()
                    if not line:
                        continue
                    parts = [v for v in re.split(r"[,;\s]+", line) if v]
                    try:
                        values = [float(v) for v in parts[:3]]
                    except ValueError:
                        continue  # header or stray text line
                    if len(values) < 2:
                        continue
                    self._append_point_row(
                        values[0], values[1],
                        values[2] if len(values) > 2 else None)
                    added += 1
        except OSError as exc:
            self._say(tr("dialog.efficiency.import_failed") % shown(exc))
            return 0
        self._say(tr("dialog.efficiency.imported")
                  % (added, os.path.basename(path)))
        return added

    def _reference_view(self):
        try:
            return driver.spectrum_view(self.state, self._reference_path)
        except Exception:
            return None

    def _from_rois(self):
        """Turn the reference spectrum's analyzed ROIs into efficiency points
        (``efficiency_points_from_rois``; simplification per docstring)."""
        nuclide = self.nuclide_combo.currentText()
        try:
            activity = float(self.activity_edit.text())
        except ValueError:
            self._say(tr("dialog.efficiency.enter_activity"))
            return
        view = self._reference_view()
        if view is None:
            self._say(tr("dialog.efficiency.no_reference"))
            return
        if not view["calibrated"]:
            self._say(tr("dialog.efficiency.no_calibration"))
            return
        if not view["livetime"]:
            self._say(tr("dialog.efficiency.no_livetime"))
            return
        try:
            lines = nuclides.load_nuclides()[nuclide].lines
        except (KeyError, OSError):
            self._say(tr("dialog.efficiency.unknown_nuclide") % nuclide)
            return
        try:
            rows = [r for r in driver.roi_analysis(self.state)
                    if r["path"] == view["path"]]
        except OSError as exc:
            self._say(tr("dialog.efficiency.from_rois_failed") % shown(exc))
            return
        try:
            points = efficiency_points_from_rois(
                rows, activity, view["livetime"], lines,
                tolerance_kev=MATCH_TOLERANCE_KEV)
        except EfficiencyError as exc:
            self._say(tr("dialog.efficiency.from_rois_failed") % shown(exc))
            return
        if not points:
            self._say(tr("dialog.efficiency.no_match")
                      % (nuclide, MATCH_TOLERANCE_KEV))
            return
        for p in points:
            self._append_point_row(p.energy_kev, p.efficiency, p.sigma,
                                   p.label)
        self._say(tr("dialog.efficiency.from_rois_added")
                  % (len(points), os.path.basename(view["path"])))

    # ----------------------------------------------------------------- fit
    def _run_fit(self):
        try:
            points = self.collect_points()
            fit = fit_efficiency(points,
                                 degree=int(self.degree_combo.currentText()))
        except (ValueError, EfficiencyError) as exc:
            self._fit = None
            self.residual_table.setRowCount(0)
            self.result_label.setText("")
            self.curve_preview.set_data(
                self._safe_points(), None)
            self._say(tr("dialog.calibration.fit_failed") % shown(exc))
            return None
        self._fit = fit
        ndf_text = ("χ²/ndf = %.4g / %d" % (fit.chi2, fit.ndf)
                    if fit.ndf > 0 else "χ² = %.4g (ndf 0)" % fit.chi2)
        self.result_label.setText(
            tr("dialog.efficiency.valid")
            % (ndf_text, fit.e_min_kev, fit.e_max_kev))
        t = self.residual_table
        t.setRowCount(len(fit.residuals))
        for r, res in enumerate(fit.residuals):
            for c, text in enumerate(["%.4g" % res.energy_kev,
                                      "%.5g" % res.given,
                                      "%.5g" % res.fitted,
                                      "%+.4f" % res.residual_log]):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                t.setItem(r, c, item)
        self.curve_preview.set_data(points, fit)
        self._say(tr("dialog.calibration.fitted") % len(fit.residuals))
        return fit

    def _safe_points(self):
        try:
            return self.collect_points()
        except ValueError:
            return []

    # --------------------------------------------------------------- apply
    def _apply(self):
        fit = self._run_fit()
        if fit is None:
            return
        points = self._point_dicts(self.collect_points())
        if self.target() == self.TARGET_OWN:
            path = self._target_path()
            self.state.set_own_efficiency_curve(path, fit.to_dict(), points)
            curve_rows = [r for r in self.state.rows
                          if r.file_path == path and r.eff_mode == "curve"]
            if curve_rows:
                self._say(tr("dialog.efficiency.stored_active") % os.path.basename(path))
            else:
                self._say(tr("dialog.efficiency.stored_inactive") % os.path.basename(path))
        else:
            self.state.set_efficiency_curve(fit.to_dict())
            self.state.efficiency["points"] = points
            users = [r for r in self.state.rows if r.eff_mode == "curve"
                     and self.state.own_efficiency_curve_dict(r.file_path)
                     is None]
            said = (tr("dialog.efficiency.shared_stored_one"
                       if len(users) == 1 else
                       "dialog.efficiency.shared_stored") % len(users))
            # A044: applying a fitted shared curve makes it THE shared curve
            # (a preset chosen before is no longer used — said so)
            if self.state.efficiency_preset():
                self.state.set_efficiency_preset(None)
                self._sync_source_combo()
                said += tr("dialog.efficiency.shared_switched")
            self._say(said)
        self._update_remove_btn()
        self._on_applied()

    def _remove_curve(self):
        if self.target() == self.TARGET_OWN:
            path = self._target_path()
            self.state.remove_own_efficiency_curve(path)
            self._say(tr("dialog.efficiency.removed_own")
                      % os.path.basename(path))
        else:
            self.state.set_efficiency_curve(None)
            self._say(tr("dialog.efficiency.removed_shared"))
        self._update_remove_btn()
        self._on_applied()
