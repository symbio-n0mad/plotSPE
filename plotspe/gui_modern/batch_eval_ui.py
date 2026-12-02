"""Analysis > "Batch evaluation…" (A024) for the modern GUI.

:class:`BatchEvalDialog` sets what the batch evaluation of A023
(:mod:`plotspe.core.batch_eval`) does — the mode (peaks at target energies
or the ROIs of the files), the target energies with an optional tolerance
each, the tolerance for all, the expected FWHM, the search threshold, the
evaluation width and the output format — and runs it over the ticked
spectra: a save dialog for the table first, then the evaluation (progress
in the window's status bar, the window stays responsive), then a preview
of the result with the number of peaks/ROIs found and not found.

The settings are handed to *store* (the window keeps them in its state and
in the config key "batch_eval") when "Evaluate…" or "Close" is pressed —
the automation modes "Auto peak evaluation"/"Auto ROI evaluation" read
the same key. Nothing is computed here: the core evaluates and writes.
"""

from __future__ import annotations

import os

from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QComboBox, QDialog,
    QFileDialog, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QPushButton, QRadioButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout,
)

from plotspe.core import batch_eval as B
from plotspe.core.fsutil import OutputError

from plotspe.i18n import shown, tr

from . import labels
from .widgets import file_dialog_options

T = labels.BATCH_EVAL

#: the columns of the result preview: (head of batch_eval.COLUMNS) — the
#: full table is in the file
PREVIEW_COLUMNS = ("File", "Target [keV]", "ROI", "Peak", "Centroid [keV]",
                   "FWHM [keV]", "Net", "Net sigma", "Net rate [1/s]",
                   "Status", "Note")
#: their headers in the preview, in the current language (the file keeps
#: the English heads of batch_eval.COLUMNS)
PREVIEW_KEYS = {
    "File": "dialog.batch_eval.col_file",
    "Target [keV]": "dialog.batch_eval.col_target",
    "ROI": "dialog.batch_eval.col_roi",
    "Peak": "dialog.batch_eval.col_peak",
    "Centroid [keV]": "dialog.batch_eval.col_centroid",
    "FWHM [keV]": "dialog.batch_eval.col_fwhm",
    "Net": "dialog.batch_eval.col_net",
    "Net sigma": "dialog.batch_eval.col_net_sigma",
    "Net rate [1/s]": "dialog.batch_eval.col_net_rate",
    "Status": "dialog.batch_eval.col_status",
    "Note": "dialog.batch_eval.col_note",
}


def _hint(text=""):
    label = QLabel(text)
    label.setProperty("role", "hint")
    label.setWordWrap(True)
    return label


def _number(text):
    """A typed number (decimal point or comma); None when empty; raises
    ValueError otherwise."""
    text = str(text or "").strip().replace(",", ".")
    if not text:
        return None
    value = float(text)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(text)
    return value


def _fmt(value):
    return "%g" % value


class BatchEvalDialog(QDialog):
    """The batch evaluation of the spectra *paths* with the stored settings
    *stored* (``batch_eval.config_of`` dict or None = the defaults).

    *store* is called with the new settings dict; *status* with a progress
    text (the window's status bar). After a run, ``rows`` holds the result
    rows and ``written`` the path of the table. *overrides*: the energy
    calibration override of each path (None = none; A037 — the batch
    evaluates with the calibration the plot uses)."""

    def __init__(self, paths, stored=None, parent=None, store=None,
                 status=None, overrides=None):
        super().__init__(parent)
        self.paths = list(paths)
        self.overrides = overrides
        self._store = store
        self._status = status
        self.rows = []
        self.written = None
        settings, fmt = B.settings_from_config(stored)
        self.setWindowTitle(T["title"])
        self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        v.addWidget(_hint(T["intro"]))

        # what is evaluated
        g = QGroupBox(T["mode"])
        gl = QHBoxLayout(g)
        self.mode_peaks = QRadioButton(T["mode_peaks"])
        self.mode_peaks.setToolTip(T["mode_peaks_tip"])
        self.mode_rois = QRadioButton(T["mode_rois"])
        self.mode_rois.setToolTip(T["mode_rois_tip"])
        self._modes = QButtonGroup(self)
        for b in (self.mode_peaks, self.mode_rois):
            self._modes.addButton(b)
            gl.addWidget(b)
        (self.mode_peaks if settings.mode == B.MODE_PEAKS
         else self.mode_rois).setChecked(True)
        v.addWidget(g)

        # target energies
        self.targets_box = QGroupBox(T["targets"])
        tl = QVBoxLayout(self.targets_box)
        self.targets = QTableWidget(0, 2)
        self.targets.setHorizontalHeaderLabels([T["energy"], T["row_tolerance"]])
        self.targets.horizontalHeaderItem(1).setToolTip(T["row_tolerance_tip"])
        self.targets.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.targets.verticalHeader().setVisible(False)
        self.targets.setMinimumHeight(120)
        tl.addWidget(self.targets)
        row = QHBoxLayout()
        self.add_btn = QPushButton(T["add"])
        self.add_btn.clicked.connect(lambda _=False: self.add_target())
        self.remove_btn = QPushButton(T["remove"])
        self.remove_btn.clicked.connect(self.remove_selected)
        row.addWidget(self.add_btn)
        row.addWidget(self.remove_btn)
        row.addStretch(1)
        tl.addLayout(row)
        v.addWidget(self.targets_box)
        per_row = isinstance(settings.tolerance_kev, tuple)
        for i, e in enumerate(settings.energies_kev):
            self.add_target(e, settings.tolerance_for(i) if per_row else None)

        # parameters
        p = QGroupBox(T["parameters"])
        pl = QGridLayout(p)
        tol = (B.DEFAULT_TOLERANCE_KEV if per_row else settings.tolerance_kev)
        self.tolerance = self._field(pl, 0, "tolerance", tol)
        self.fwhm = self._field(pl, 1, "fwhm", settings.fwhm_kev)
        self.threshold = self._field(pl, 2, "threshold", settings.threshold)
        self.width = self._field(pl, 3, "width", settings.width_fwhm)
        self.format = QComboBox()
        self.format.addItem(T["format_txt"], B.FORMAT_TEXT)
        self.format.addItem(T["format_xlsx"], B.FORMAT_XLSX)
        self.format.setCurrentIndex(self.format.findData(fmt))
        pl.addWidget(QLabel(T["format"]), 4, 0)
        pl.addWidget(self.format, 4, 1)
        v.addWidget(p)
        # what the A023 settings hold beyond the dialog stays as stored
        self._kept = {"min_side_channels": settings.min_side_channels,
                      "edge_channels": settings.edge_channels}

        # run
        run = QHBoxLayout()
        self.spectra = QLabel(T["spectra"] % len(self.paths)
                              if self.paths else T["no_spectra"])
        run.addWidget(self.spectra, 1)
        self.evaluate_btn = QPushButton(T["evaluate"])
        self.evaluate_btn.setToolTip(T["evaluate_tip"])
        self.evaluate_btn.setDefault(True)
        self.evaluate_btn.clicked.connect(self.evaluate)
        self.evaluate_btn.setEnabled(bool(self.paths))
        run.addWidget(self.evaluate_btn)
        self.close_btn = QPushButton(T["close"])
        self.close_btn.clicked.connect(self._close)
        run.addWidget(self.close_btn)
        v.addLayout(run)
        self.message = _hint()
        v.addWidget(self.message)

        # result preview
        self.result_box = QGroupBox(T["preview"])
        rl = QVBoxLayout(self.result_box)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        rl.addWidget(self.summary)
        self.result = QTableWidget(0, len(PREVIEW_COLUMNS))
        self.result.setHorizontalHeaderLabels(
            [tr(PREVIEW_KEYS[head]) for head in PREVIEW_COLUMNS])
        self.result.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.result.verticalHeader().setVisible(False)
        self.result.setMinimumHeight(180)
        rl.addWidget(self.result)
        self.result_box.hide()
        v.addWidget(self.result_box)

        self._modes.buttonToggled.connect(self._follow_mode)
        self._follow_mode()

    # ------------------------------------------------------------- building
    def _field(self, grid, row, key, value):
        edit = QLineEdit(_fmt(value))
        edit.setToolTip(T[key + "_tip"])
        grid.addWidget(QLabel(T[key]), row, 0)
        grid.addWidget(edit, row, 1)
        return edit

    def add_target(self, energy=None, tolerance=None):
        """A row of the target table (empty, or with the given values)."""
        r = self.targets.rowCount()
        self.targets.insertRow(r)
        self.targets.setItem(r, 0, QTableWidgetItem(
            "" if energy is None else _fmt(energy)))
        self.targets.setItem(r, 1, QTableWidgetItem(
            "" if tolerance is None else _fmt(tolerance)))
        return r

    def remove_selected(self, *_):
        rows = sorted({i.row() for i in self.targets.selectedIndexes()},
                      reverse=True)
        if not rows and self.targets.rowCount():
            rows = [self.targets.rowCount() - 1]
        for r in rows:
            self.targets.removeRow(r)

    def _follow_mode(self, *_):
        self.targets_box.setEnabled(self.mode_peaks.isChecked())

    # ------------------------------------------------------------ settings
    def _value(self, edit, key):
        try:
            value = _number(edit.text())
        except ValueError:
            value = None
        if value is None or value <= 0:
            raise ValueError(T["bad_number"] % T[key])
        return value

    def settings(self):
        """``(EvalSettings, format)`` of the dialog; ``ValueError`` with a
        sentence for the user when a value is not usable. Target rows
        without an energy are left out; without an own tolerance a row
        takes the one for all."""
        tol = self._value(self.tolerance, "tolerance")
        energies, tolerances = [], []
        for r in range(self.targets.rowCount()):
            cells = [self.targets.item(r, c) for c in (0, 1)]
            texts = [c.text() if c is not None else "" for c in cells]
            try:
                energy = _number(texts[0])
            except ValueError:
                raise ValueError(T["bad_energy"] % texts[0].strip()) from None
            if energy is None:
                continue
            try:
                own = _number(texts[1])
            except ValueError:
                own = -1.0
            if own is not None and own <= 0:
                raise ValueError(T["bad_number"] % (
                    "%s %s" % (T["row_tolerance"], texts[0].strip())))
            energies.append(energy)
            tolerances.append(own)
        per_row = any(t is not None for t in tolerances)
        settings = B.EvalSettings(
            mode=B.MODE_PEAKS if self.mode_peaks.isChecked() else B.MODE_ROIS,
            energies_kev=tuple(energies),
            tolerance_kev=(tuple(tol if t is None else t for t in tolerances)
                           if per_row else tol),
            fwhm_kev=self._value(self.fwhm, "fwhm"),
            threshold=self._value(self.threshold, "threshold"),
            width_fwhm=self._value(self.width, "width"),
            **self._kept)
        return settings, self.format.currentData()

    def _store_settings(self):
        """Hand the dialog's settings to *store*; returns them, or None
        (and says why) when a value is not usable."""
        try:
            settings, fmt = self.settings()
        except ValueError as exc:
            self._say(shown(exc))
            return None
        if self._store is not None:
            self._store(B.config_of(settings, fmt))
        return settings, fmt

    def _say(self, text):
        self.message.setText(text)

    def _close(self, *_):
        if self._store_settings() is not None:
            self.accept()

    # ----------------------------------------------------------------- run
    def _ask_target(self, fmt):
        """The file the table goes to (the save dialog asks before it
        replaces one), or None when cancelled. Proposed: batch_eval_<time>
        in the folder of the first spectrum."""
        folder = os.path.dirname(os.path.abspath(self.paths[0]))
        proposal = os.path.join(folder, B.output_name(fmt, B._now()))
        filters = [T["filter_txt"], T["filter_xlsx"]]
        if fmt == B.FORMAT_XLSX:
            filters.reverse()
        path, chosen = QFileDialog.getSaveFileName(
            self, T["save_title"], proposal, ";;".join(filters), filters[0],
            options=file_dialog_options())
        if not path:
            return None, fmt
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        if ext in B.OUTPUT_FORMATS:
            return path, ext
        if chosen == T["filter_xlsx"]:
            fmt = B.FORMAT_XLSX
        elif chosen == T["filter_txt"]:
            fmt = B.FORMAT_TEXT
        return path + "." + fmt, fmt

    def _progress(self, index, count, path):
        text = T["progress"] % (index + 1, count, os.path.basename(path))
        if self._status is not None:
            self._status(text)
        self._say(text)
        QApplication.processEvents()      # the window stays responsive

    def evaluate(self, *_):
        """Store the settings, ask for the file, evaluate the spectra,
        write the table, show the preview. Returns the written path or
        None."""
        chosen = self._store_settings()
        if chosen is None:
            return None
        settings, fmt = chosen
        try:
            B.check_runnable(self.paths, settings)
        except B.NothingToEvaluate as exc:
            self._say(shown(exc))
            return None
        path, fmt = self._ask_target(fmt)
        if path is None:
            return None
        self.evaluate_btn.setEnabled(False)
        try:
            rows = B.evaluate_files(self.paths, settings,
                                    progress=self._progress,
                                    overrides=self.overrides)
            # the save dialog asked before replacing a file
            written = B.write_eval(rows, path, settings, fmt, overwrite=True,
                                   when=B._now())
        except (OutputError, OSError) as exc:
            self._say(shown(exc))
            return None
        finally:
            self.evaluate_btn.setEnabled(bool(self.paths))
        self.rows, self.written = rows, written
        self._show(rows, written)
        if self._status is not None:
            self._status(T["done"] % written)
        return written

    def _show(self, rows, path):
        counts = B.tally(rows)
        self.summary.setText(T["result"] % (
            len({r.path for r in rows}), len(rows), counts["found"],
            counts["not_found"], counts["other"], path))
        self._say("")
        kinds = {head: (name, kind) for head, name, kind in B.COLUMNS}
        self.result.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, head in enumerate(PREVIEW_COLUMNS):
                name, kind = kinds[head]
                self.result.setItem(r, c, QTableWidgetItem(
                    B.format_value(getattr(row, name), kind)))
        self.result.resizeColumnsToContents()
        self.result_box.show()
