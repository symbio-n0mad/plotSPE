"""Reusable Qt widgets for the modern GUI: the per-spectrum row list (with
enable checkbox, colour, line-style, label, file picker, add/remove, and
drag-to-reorder — feature 2), the "Plot settings" dialog and the
"Automation at start" dialog (A027).

All widgets read/write a shared :class:`~plotspe.gui_modern.state.GuiState`; they
never touch the core directly. A single ``changed`` signal fires whenever any
field changes so the main window can trigger the debounced live preview.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal, QTimer, QEvent
from PySide6.QtGui import QColor, QFontMetrics
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
    QComboBox, QPushButton, QCheckBox, QColorDialog, QFileDialog, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QDialog, QDialogButtonBox,
    QGroupBox, QTextEdit, QSpinBox, QDoubleSpinBox, QScrollArea, QApplication,
    QStyle, QTabWidget, QMenu,
)

from plotspe.core import filetypes, mpl_styles
from plotspe.core.units import OFF, unit, units_for, x2_unit_of
from plotspe.core.axis_transform import (
    ACTIVITY as Y2_ACTIVITY, FORMULA as Y2_FORMULA, LINEAR as Y2_LINEAR,
    MODES as Y2_MODES, RATE as Y2_RATE, SPECTRA as Y2_SPECTRA, y2_mode_of)
from plotspe.core import y2_presets
from plotspe import i18n
from plotspe.i18n import tr

from . import labels

from .state import (
    SpectrumRow, LINE_STYLES, KEY_PLACEMENTS, PLOT_ENGINES, AUTOMATION_MODES,
    AUTOMATION_GROUPS, AUTOMATION_PARAMETERS, NO_AUTOMATION, OUTPUT_TARGETS, automation_hint, automation_mode_of,
    next_default_color, normalize_spectrum_path, unit_name,
)


def file_dialog_options(platform=None):
    """Options for every ``QFileDialog`` of the program: where the filters
    list every spelling of the extensions (Linux), only their captions are
    shown (``HideNameFilterDetails``, A012 punkt 18)."""
    if filetypes.hide_filter_details(platform):
        return QFileDialog.Option.HideNameFilterDetails
    return QFileDialog.Option(0)


def _color_button(color: str, on_pick=None) -> QPushButton:
    btn = QPushButton()
    btn.setFixedSize(30, 22)
    _apply_btn_color(btn, color)
    if on_pick is not None:
        btn.clicked.connect(on_pick)
    return btn


def _apply_btn_color(btn: QPushButton, color: str) -> None:
    c = QColor(color) if color else QColor("#0000ff")
    text = "#000000" if c.lightness() > 140 else "#ffffff"
    btn.setStyleSheet(
        f"background:{c.name()}; border:1px solid #555; border-radius:4px; color:{text};"
    )
    btn.setProperty("color_value", c.name())


class _FilePathCell(QWidget):
    """File cell that shows only the file name (middle-elided) with the full
    path as tooltip, while keeping the complete path verbatim in memory. The
    path stays editable by hand: a double-click swaps in a line edit preloaded
    with the full path; Return/focus-out commits, Escape reverts.

    This cell is THE place a path enters the spectrum list: every row (drag
    &drop, file dialogs, command line, recent files, loaded config/session)
    gets one, and hand edits and the Browse picker go through
    :meth:`set_path` — both normalize via
    :func:`~plotspe.gui_modern.state.normalize_spectrum_path`."""

    pathChanged = Signal()

    def __init__(self, path: str = "", parent=None):
        super().__init__(parent)
        self._path = normalize_spectrum_path(path)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 0, 6, 0)
        lay.setSpacing(0)
        self._label = QLabel()
        self._label.setStyleSheet(
            'QLabel[invalid="true"] { color: #e05561; }'
            'QLabel[empty="true"] { color: #8a8f99; font-style: italic; }'
        )
        self._edit = QLineEdit()
        self._edit.setPlaceholderText(tr("main.table.path_placeholder"))
        self._edit.hide()
        self._edit.editingFinished.connect(self._finish_edit)
        self._edit.installEventFilter(self)
        lay.addWidget(self._label, 1)
        lay.addWidget(self._edit, 1)
        self._refresh()

    def path(self) -> str:
        return self._path

    def set_path(self, path: str) -> None:
        path = normalize_spectrum_path(path)
        if path == self._path:
            return
        self._path = path
        self._refresh()
        self.pathChanged.emit()

    def start_edit(self) -> None:
        self._edit.setText(self._path)
        self._label.hide()
        self._edit.show()
        self._edit.setFocus()
        self._edit.selectAll()

    def mouseDoubleClickEvent(self, event):
        self.start_edit()
        event.accept()

    def eventFilter(self, obj, event):
        if (obj is self._edit and event.type() == QEvent.KeyPress
                and event.key() == Qt.Key_Escape):
            self._edit.setText(self._path)
            self._finish_edit()
            return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh_label_text()

    def _finish_edit(self):
        if self._edit.isHidden():
            return
        self._edit.hide()
        self._label.show()
        self.set_path(self._edit.text())

    def _refresh(self):
        invalid = (bool(self._path.strip())
                   and not filetypes.is_spectrum(self._path))
        self._label.setProperty("invalid", "true" if invalid else "false")
        self._label.setProperty("empty", "true" if not self._path else "false")
        self._edit.setProperty("invalid", "true" if invalid else "false")
        for w in (self._label, self._edit):
            w.style().unpolish(w)
            w.style().polish(w)
        self.setToolTip(self._path or tr("main.table.path_tip"))
        self._refresh_label_text()

    def _refresh_label_text(self):
        if not self._path:
            self._label.setText(tr("main.table.no_file"))
            return
        name = os.path.basename(self._path) or self._path
        fm = QFontMetrics(self._label.font())
        self._label.setText(
            fm.elidedText(name, Qt.ElideMiddle, max(self._label.width(), 40)))


class _EfficiencyCell(QWidget):
    """The row's own efficiency (A004): the divisor as text — red while it is
    no positive number (:func:`plotspe.core.validation.is_valid_efficiency`,
    the rule of the former global field; such a value counts as 1) — and the
    Scalar | Curve switch, a small toggle button: "ε" = scalar, "ε(E)" =
    curve (tooltips explain both). Compact on purpose: the spectrum table
    must stay usable without horizontal scrolling at 1366 px (A004:
    window minimum width <= 1290 px)."""

    changed = Signal()
    _LABELS = {"scalar": "ε", "curve": "ε(E)"}
    # the tooltips in the current language (A039)
    _MODE_TIP = property(lambda self: tr("main.table.eff_mode_tip"))
    _EDIT_TIP = property(lambda self: tr("main.table.eff_edit_tip"))

    def __init__(self, text="1", mode="scalar", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(1, 0, 1, 0)
        lay.setSpacing(2)
        self.edit = QLineEdit(text)
        self.edit.setFixedWidth(44)
        self.edit.setToolTip(self._EDIT_TIP)
        self.mode = QPushButton()
        self.mode.setCheckable(True)
        self.mode.setFixedSize(34, 24)
        self.mode.setStyleSheet("padding: 0px;")
        self.mode.setToolTip(self._MODE_TIP)
        self.set_mode(mode)
        lay.addWidget(self.edit)
        lay.addWidget(self.mode)
        self.edit.textChanged.connect(self._mark)
        self.edit.textChanged.connect(lambda _=None: self.changed.emit())
        self.mode.toggled.connect(self._on_toggled)
        self._mark()

    def text(self) -> str:
        return self.edit.text()

    def mode_value(self) -> str:
        return "curve" if self.mode.isChecked() else "scalar"

    def set_mode(self, mode) -> None:
        self.mode.setChecked(mode == "curve")
        self.mode.setText(self._LABELS[self.mode_value()])

    def _on_toggled(self, *_):
        self.mode.setText(self._LABELS[self.mode_value()])
        self.changed.emit()

    def set_curve_missing(self, missing: bool, note: str = "") -> None:
        """Curve mode without any curve: the row is divided by its scalar —
        the switch says so (red, tooltip)."""
        self.mode.setProperty("invalid", "true" if missing else "false")
        self.mode.setToolTip(note + "\n\n" + self._MODE_TIP if missing
                             else self._MODE_TIP)
        self.mode.style().unpolish(self.mode)
        self.mode.style().polish(self.mode)

    def _mark(self, *_):
        from plotspe.core.validation import is_valid_efficiency
        bad = not is_valid_efficiency(self.edit.text())
        self.edit.setProperty("invalid", "true" if bad else "false")
        self.edit.style().unpolish(self.edit)
        self.edit.style().polish(self.edit)
        self._tip_full_value()

    def _tip_full_value(self):
        """The field is only 44 px wide: a value that does not fit whole
        (``1.25e-3``, ``0.00123``) is shown in full in the tooltip (A012
        punkt 21)."""
        text = self.edit.text()
        frame = self.edit.style().pixelMetric(QStyle.PM_DefaultFrameWidth,
                                              None, self.edit)
        room = self.edit.width() - 2 * frame - 4   # QLineEdit's 2 px margins
        fits = QFontMetrics(self.edit.font()).horizontalAdvance(text) <= room
        self.edit.setToolTip(self._EDIT_TIP if fits
                             else tr("main.table.eff_value_tip", value=text,
                                     tip=self._EDIT_TIP))


class _AxisButton(QPushButton):
    """The row's y axis (A005): a small toggle button, "y1" = primary (left)
    axis, "y2" (pressed) = secondary (right) axis. Narrow on purpose — the
    window must still fit 1366 px (minimum width <= 1340 px)."""

    _TIP = property(lambda self: tr("main.table.axis_tip"))   # A039

    def __init__(self, axis=1, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(28, 24)
        self.setStyleSheet("padding: 0px;")
        self.setToolTip(self._TIP)
        self.toggled.connect(self._show)
        self.set_axis(axis)

    def axis(self) -> int:
        return 2 if self.isChecked() else 1

    def set_axis(self, axis) -> None:
        self.setChecked(axis == 2)
        self._show()

    def _show(self, *_):
        self.setText("y%d" % self.axis())

    def set_conversion(self, on) -> None:
        """Greyed out with its own tooltip while the second y axis shows a
        conversion of y1 (A059); the stored axis stays as it is."""
        self.setEnabled(not on)
        self.setToolTip(tr("main.table.axis_tip_conversion") if on
                        else self._TIP)


class _ReorderTable(QTableWidget):
    """A table whose rows reorder by dragging. Every cell here is a rich widget
    (setCellWidget), which Qt's built-in InternalMove cannot move; so we intercept
    the drop, work out the source and target rows, and let the owner reorder the
    underlying data and rebuild the rows (deferred, so we don't mutate the view
    mid-event).

    Delete/Backspace forwards to the owner's remove-selected slot — the very
    slot the "- Remove selected" button triggers — but only while no cell
    editor is open, so typing in an editor is never mistaken for a removal."""

    def __init__(self, rows, cols, on_reorder, on_delete, parent=None):
        super().__init__(rows, cols, parent)
        self._on_reorder = on_reorder
        self._on_delete = on_delete

    def keyPressEvent(self, event):
        if (event.key() in (Qt.Key_Delete, Qt.Key_Backspace)
                and self.state() != QAbstractItemView.EditingState):
            self._on_delete()
            event.accept()
            return
        super().keyPressEvent(event)

    def dropEvent(self, event):
        src = self.currentRow()
        pos = event.position().toPoint()
        idx = self.indexAt(pos)
        if not idx.isValid():
            insert_at = self.rowCount()            # dropped past the last row
        else:
            insert_at = idx.row()
            if pos.y() > self.visualRect(idx).center().y():
                insert_at += 1                     # lower half -> insert after
        event.setDropAction(Qt.IgnoreAction)       # never run Qt's (broken) move
        event.accept()
        if src >= 0:
            QTimer.singleShot(0, lambda: self._on_reorder(src, insert_at))


class SpectrumTable(QWidget):
    """A drag-reorderable list of spectrum rows bound to the GuiState.

    Columns: [enable] [file] [browse] [colour] [line style] [legend label]
    [efficiency] [y axis] [ROI] [drag handle] [up/down/remove]. Rows reorder by drag
    (feature 2) and the enable checkbox toggles a row in/out of plotting
    without deleting it. A new row gets the "efficiency for new spectra"
    (``eff_var`` and its mode, A004) and the primary y axis; the y1 | y2
    toggle switches a row's axis (A005). The "ROI" check box (A030) says
    whether the row's ROIs are coloured in the plot (the global "Display
    ROI" stays the main switch); the table's context menu switches it for
    all rows at once.
    """

    changed = Signal()

    # the column headers' catalogue keys (A039; None = no header)
    _COL_KEYS = (None, "main.table.col_file", "main.table.col_browse",
                 "main.table.col_colour", "main.table.col_line_style",
                 "main.table.col_legend", "main.table.col_efficiency",
                 "main.table.col_axis", "main.table.roi_header", None, None)
    EFF_COL = 6
    AXIS_COL = 7
    ROI_COL = 8
    _HANDLE_COL = 9
    _BUTTONS_COL = 10
    _COL_WIDTHS = {0: 30, 2: 58, 3: 58, 4: 116, 6: 82, 7: 32, 8: 30, 9: 26,
                   10: 88}
    _MIN_VISIBLE_ROWS = 5
    _MAX_VISIBLE_ROWS = 12

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        self.table = _ReorderTable(0, len(self._COL_KEYS), self._move_row,
                                   self._remove_selected)
        self._set_headers()
        # right click: switch the ROIs of all rows at once (A030)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self._context_menu = None
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setDragDropMode(QAbstractItemView.InternalMove)
        self.table.setDragDropOverwriteMode(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        # ResizeToContents sizes by items, and these columns hold only cell
        # widgets — fix their widths explicitly so the controls stay visible.
        for col, width in self._COL_WIDTHS.items():
            hh.setSectionResizeMode(col, QHeaderView.Fixed)
            self.table.setColumnWidth(col, width)
        hh.setSectionResizeMode(5, QHeaderView.Interactive)
        self.table.setColumnWidth(5, 130)
        # The stretch column (File) has no per-section minimum in Qt; keep the
        # whole table wide enough that it never collapses to a few pixels
        # (660 before the Efficiency and y-axis columns; they add their own
        # widths). The ROI column (A030) is taken from the File column's
        # share instead: the window must still fit 1366 px (the minimum
        # width test, tests/test_efficiency_gui.py).
        self.table.setMinimumWidth(660 + self._COL_WIDTHS[self.EFF_COL]
                                   + self._COL_WIDTHS[self.AXIS_COL])
        # Rows reorder by drag: _ReorderTable intercepts the drop and calls
        # _move_row, which reorders state.rows and rebuilds the grid so the cell
        # widgets follow the data (Qt's InternalMove can't move cell widgets).
        lay.addWidget(self.table)

        # Empty-state hint, overlaid on the viewport while the table has no
        # rows. Mouse-transparent, so file drops and row dragging pass straight
        # through to the table; the colour comes from the theme stylesheet
        # (QLabel#emptyTableHint) so it fits both dark and light mode.
        self._empty_hint = QLabel(tr("main.table.empty_hint"),
                                  self.table.viewport())
        self._empty_hint.setObjectName("emptyTableHint")
        self._empty_hint.setAlignment(Qt.AlignCenter)
        self._empty_hint.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.table.viewport().installEventFilter(self)
        model = self.table.model()
        model.rowsInserted.connect(self._update_empty_hint)
        model.rowsRemoved.connect(self._update_empty_hint)
        model.modelReset.connect(self._update_empty_hint)
        self._update_empty_hint()

        btnrow = QHBoxLayout()
        self.add_btn = QPushButton(tr("main.table.add"))
        self.add_btn.clicked.connect(lambda: self.add_row(SpectrumRow()))
        self.remove_btn = QPushButton(tr("main.table.remove"))
        self.remove_btn.clicked.connect(self._remove_selected)
        btnrow.addWidget(self.add_btn)
        btnrow.addWidget(self.remove_btn)
        btnrow.addStretch(1)
        lay.addLayout(btnrow)

        self.reload()

    def _set_headers(self):
        self.table.setHorizontalHeaderLabels(
            ["" if key is None else tr(key) for key in self._COL_KEYS])
        self.table.horizontalHeaderItem(self.AXIS_COL).setToolTip(
            tr("main.table.axis_header_tip"))
        self.table.horizontalHeaderItem(self.ROI_COL).setToolTip(
            labels.TABLE["roi_header_tip"])

    def retranslate(self):
        """Every text of the table in the current language (A039): headers,
        buttons, the empty hint, the context menu (built anew on its next
        use) and the rows (rebuilt from the state, which every edit keeps
        current)."""
        self._set_headers()
        self._empty_hint.setText(tr("main.table.empty_hint"))
        self.add_btn.setText(tr("main.table.add"))
        self.remove_btn.setText(tr("main.table.remove"))
        self._context_menu = None
        current = self.table.currentRow()
        self.reload()
        if 0 <= current < self.table.rowCount():
            self.table.selectRow(current)

    # -- population -----------------------------------------------------------
    def reload(self):
        """Rebuild the table from ``self.state.rows``."""
        self.table.setRowCount(0)
        for row in self.state.rows:
            self._append_widget_row(row)
        self._update_height()
        self.refresh_efficiency_marks()

    def add_row(self, row: SpectrumRow):
        """Append ``row`` — a NEW spectrum: it gets the "efficiency for new
        spectra" (``eff_var`` and its mode), and a row still carrying the
        dataclass default colour gets the next free palette colour so new
        curves are distinguishable."""
        if row.color == SpectrumRow().color:
            row.color = next_default_color(self.state.rows)
        row.efficiency, row.eff_mode = self.state.new_spectrum_efficiency()
        self.state.rows.append(row)
        self._append_widget_row(row)
        self._update_height()
        self.refresh_efficiency_marks()
        self.changed.emit()

    def _append_widget_row(self, row: SpectrumRow):
        r = self.table.rowCount()
        self.table.insertRow(r)

        enable = QCheckBox()
        enable.setChecked(row.enabled)
        enable.setToolTip(tr("main.table.enable_tip"))
        enable.stateChanged.connect(self._on_edit)
        self._center(r, 0, enable)

        path = _FilePathCell(row.file_path)
        row.file_path = path.path()  # the row keeps the cell's normalized path
        path.pathChanged.connect(self._on_edit)
        self.table.setCellWidget(r, 1, path)

        pick = self._tool_btn("…", tr("main.table.browse_tip"),
                              lambda _=False, cell=path: self._pick_file(cell))
        pick.setFixedSize(40, 24)
        self._center(r, 2, pick)

        color_btn = _color_button(row.color, None)
        color_btn.setToolTip(tr("main.table.colour_tip"))
        color_btn.clicked.connect(lambda _=False, b=color_btn: self._pick_color(b))
        self._center(r, 3, color_btn)

        style = QComboBox()
        # A039: the shown word follows the language, the data is the value
        for value in LINE_STYLES:
            style.addItem(tr("main.table.line_style." + value), value)
        style.setCurrentIndex(style.findData(
            row.line_style if row.line_style in LINE_STYLES else "line"))
        style.currentTextChanged.connect(self._on_edit)
        self.table.setCellWidget(r, 4, style)

        label = QLineEdit(row.label)
        label.setPlaceholderText(tr("main.table.legend_placeholder"))
        label.textChanged.connect(self._on_edit)
        self.table.setCellWidget(r, 5, label)

        eff = _EfficiencyCell(row.efficiency, row.eff_mode)
        eff.changed.connect(self._on_edit)
        self.table.setCellWidget(r, self.EFF_COL, eff)

        axis = _AxisButton(row.y_axis)
        axis.toggled.connect(self._on_edit)
        axis.set_conversion(self._y2_conversion())
        self._center(r, self.AXIS_COL, axis)

        show_roi = QCheckBox()
        show_roi.setChecked(row.show_roi is not False)
        show_roi.setToolTip(labels.TABLE["roi_tip"])
        show_roi.stateChanged.connect(self._on_edit)
        self._center(r, self.ROI_COL, show_roi)

        # Drag handle: a plain item (not a cell widget), so a mouse press on it
        # reaches the view's row-drag machinery directly.
        handle = QTableWidgetItem("⠿")
        handle.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
        handle.setTextAlignment(Qt.AlignCenter)
        handle.setToolTip(tr("main.table.handle_tip"))
        self.table.setItem(r, self._HANDLE_COL, handle)

        # Reorder buttons (guaranteed even where dragging is awkward) + remove.
        up = self._tool_btn("▲", tr("main.table.up_tip"),
                            lambda _=False, w=path: self._move_by(w, -1))
        down = self._tool_btn("▼", tr("main.table.down_tip"),
                              lambda _=False, w=path: self._move_by(w, +1))
        rm = self._tool_btn("✕", tr("main.table.remove_tip"),
                            lambda _=False, w=path: self._remove_row_of(w))
        group = QWidget()
        gl = QHBoxLayout(group)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(2)
        gl.addStretch(1)
        for b in (up, down, rm):
            gl.addWidget(b)
        gl.addStretch(1)
        self.table.setCellWidget(r, self._BUTTONS_COL, group)

    def _tool_btn(self, glyph, tip, on_click) -> QPushButton:
        """Small square button whose glyph stays visible (the app stylesheet's
        button padding would otherwise squeeze the text out of a narrow cell)."""
        btn = QPushButton(glyph)
        btn.setFixedSize(26, 24)
        btn.setStyleSheet("padding: 0px;")
        btn.setToolTip(tip)
        btn.clicked.connect(on_click)
        return btn

    def _update_height(self):
        """Keep at least five row slots visible and grow with the content
        (capped at twelve rows), rather than collapsing to a tiny scroll box."""
        visible = min(max(self.table.rowCount() + 1, self._MIN_VISIBLE_ROWS),
                      self._MAX_VISIBLE_ROWS)
        header_h = self.table.horizontalHeader().sizeHint().height()
        row_h = self.table.verticalHeader().defaultSectionSize()
        self.table.setMinimumHeight(
            header_h + visible * row_h + 2 * self.table.frameWidth() + 4)

    def _update_empty_hint(self, *_):
        self._empty_hint.setVisible(self.table.rowCount() == 0)

    def eventFilter(self, obj, event):
        if obj is self.table.viewport() and event.type() == QEvent.Resize:
            self._empty_hint.setGeometry(self.table.viewport().rect())
        return super().eventFilter(obj, event)

    def _center(self, r, c, w):
        wrap = QWidget()
        h = QHBoxLayout(wrap)
        h.setContentsMargins(0, 0, 0, 0)
        h.addStretch(1)
        h.addWidget(w)
        h.addStretch(1)
        self.table.setCellWidget(r, c, wrap)

    # -- editing --------------------------------------------------------------
    def _pick_file(self, cell: _FilePathCell):
        start = os.path.dirname(cell.path()) or os.getcwd()
        # a row holds a spectrum, so this picker offers spectra only (a
        # configuration is loaded via File > Add spectrum… / Load configuration…)
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("main.table.choose_files"), start,
            filetypes.dialog_filter(kinds=(filetypes.SPECTRUM,), text_spectra=True),
            options=file_dialog_options())
        if not paths:
            return
        cell.set_path(paths[0])
        # Extra selected files become new rows.
        for extra in paths[1:]:
            self.add_row(SpectrumRow(file_path=extra))

    def _pick_color(self, btn: QPushButton):
        cur = QColor(btn.property("color_value") or "#0000ff")
        c = QColorDialog.getColor(cur, self, tr("main.table.curve_colour"))
        if c.isValid():
            _apply_btn_color(btn, c.name())
            self._on_edit()

    def _remove_selected(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)
            self._sync_from_widgets()
            self._update_height()
            self.changed.emit()

    def _remove_row_of(self, path_widget):
        for r in range(self.table.rowCount()):
            if self.table.cellWidget(r, 1) is path_widget:
                self.table.removeRow(r)
                self._sync_from_widgets()
                self._update_height()
                self.changed.emit()
                return

    def _on_edit(self, *_):
        self._sync_from_widgets()
        self.refresh_efficiency_marks()
        self.changed.emit()

    # -- state sync -----------------------------------------------------------
    def _sync_from_widgets(self):
        """Rebuild ``state.rows`` from the current widget grid (post-reorder /
        post-edit). Keeps state.rows the single source of truth for the driver."""
        rows = []
        for r in range(self.table.rowCount()):
            enable = self._inner(r, 0, QCheckBox)
            path = self.table.cellWidget(r, 1)
            color_btn = self._inner(r, 3, QPushButton)
            style = self.table.cellWidget(r, 4)
            label = self.table.cellWidget(r, 5)
            eff = self.table.cellWidget(r, self.EFF_COL)
            axis = self._inner(r, self.AXIS_COL, _AxisButton)
            show_roi = self._inner(r, self.ROI_COL, QCheckBox)
            if path is None:
                continue
            rows.append(SpectrumRow(
                file_path=path.path(),
                color=color_btn.property("color_value") if color_btn else "#0000ff",
                line_style=(style.currentData() or style.currentText())
                if style else "line",
                label=label.text() if label else "",
                enabled=enable.isChecked() if enable else True,
                efficiency=eff.text() if eff else "1",
                eff_mode=eff.mode_value() if eff else "scalar",
                y_axis=axis.axis() if axis else 1,
                show_roi=show_roi.isChecked() if show_roi else True,
            ))
        self.state.rows = rows

    def axis_button(self, r):
        """The y1 | y2 toggle (:class:`_AxisButton`) of table row *r*."""
        return self._inner(r, self.AXIS_COL, _AxisButton)

    def _y2_conversion(self):
        return y2_mode_of(self.state.get("y2_mode")) != Y2_SPECTRA

    def update_axis_buttons(self):
        """Grey out the y1 | y2 toggles while the second y axis shows a
        conversion of y1 (A059): every spectrum is drawn on y1 then; the
        rows keep what they are set to (back to own spectra restores it)."""
        on = self._y2_conversion()
        for r in range(self.table.rowCount()):
            button = self.axis_button(r)
            if button is not None:
                button.set_conversion(on)

    def roi_box(self, r):
        """The "ROI" check box of table row *r* (A030), or None."""
        return self._inner(r, self.ROI_COL, QCheckBox)

    def set_all_show_roi(self, on: bool) -> None:
        """Switch the ROIs of every row on or off (context menu, A030) —
        one change, one refresh."""
        for r in range(self.table.rowCount()):
            box = self.roi_box(r)
            if box is not None:
                box.blockSignals(True)
                box.setChecked(bool(on))
                box.blockSignals(False)
        self._on_edit()

    def context_menu(self) -> QMenu:
        """The table's context menu (A030): ROIs of all spectra on / off.
        Kept as a reference (PySide 6.11: never ``QAction.menu()``)."""
        if self._context_menu is None:
            menu = QMenu(self)
            show = menu.addAction(labels.TABLE["show_all_rois"])
            show.setToolTip(labels.TABLE["show_all_rois_tip"])
            show.triggered.connect(lambda _=False: self.set_all_show_roi(True))
            hide = menu.addAction(labels.TABLE["hide_all_rois"])
            hide.setToolTip(labels.TABLE["hide_all_rois_tip"])
            hide.triggered.connect(lambda _=False: self.set_all_show_roi(False))
            menu.setToolTipsVisible(True)
            self._context_menu = menu
        has_rows = self.table.rowCount() > 0
        for action in self._context_menu.actions():
            action.setEnabled(has_rows)
        return self._context_menu

    def _show_context_menu(self, pos):
        self.context_menu().popup(self.table.viewport().mapToGlobal(pos))

    def efficiency_cell(self, r):
        """The :class:`_EfficiencyCell` of table row *r* (or None)."""
        return self.table.cellWidget(r, self.EFF_COL)

    def refresh_efficiency_marks(self):
        """Mark at once every row in curve mode without any curve (A004)
        — on every edit and rebuild, not only when the preview is drawn."""
        from . import driver
        self.mark_missing_curves(driver.efficiency_notes(self.state))

    def mark_missing_curves(self, notes):
        """Mark the Scalar | Curve switch of every row whose index is a key
        of *notes* (row index -> text): curve mode, but no curve at all, so
        the row is divided by its scalar."""
        for r in range(self.table.rowCount()):
            cell = self.efficiency_cell(r)
            if cell is not None:
                cell.set_curve_missing(r in notes, i18n.shown(notes.get(r, "")))

    def _move_by(self, path_widget, delta):
        """Move the row owning ``path_widget`` up (delta<0) or down (delta>0)."""
        for r in range(self.table.rowCount()):
            if self.table.cellWidget(r, 1) is path_widget:
                self._move_row(r, r - 1 if delta < 0 else r + 2)
                return

    def _move_row(self, src, insert_at):
        """Move the row at ``src`` to insert position ``insert_at`` (drag-reorder,
        feature 2), then rebuild the grid so the cell widgets follow the data."""
        rows = self.state.rows
        n = len(rows)
        if not (0 <= src < n) or insert_at < 0:
            return
        row = rows.pop(src)
        if insert_at > src:
            insert_at -= 1                 # removal shifted the indices down
        insert_at = max(0, min(insert_at, len(rows)))
        rows.insert(insert_at, row)
        self.reload()
        self.changed.emit()

    def _inner(self, r, c, cls):
        wrap = self.table.cellWidget(r, c)
        if wrap is None:
            return None
        for child in wrap.findChildren(cls):
            return child
        return None


#: the kinds of second y axis (axis_transform.MODES, stored as they are)
#: as the list shows them (A059)
Y2_MODE_KEYS = {
    Y2_SPECTRA: "dialog.plot_settings.y2_mode_spectra",
    Y2_LINEAR: "dialog.plot_settings.y2_mode_linear",
    Y2_FORMULA: "dialog.plot_settings.y2_mode_formula",
    Y2_RATE: "dialog.plot_settings.y2_mode_rate",          # A060
    Y2_ACTIVITY: "dialog.plot_settings.y2_mode_activity",  # A060
}

#: the legend placements (state.KEY_PLACEMENTS, gnuplot's words, stored as
#: they are) as the list shows them (A040)
PLACEMENT_KEYS = {
    "top left in": "dialog.plot_settings.key_top_left_in",
    "top right in": "dialog.plot_settings.key_top_right_in",
    "top center in": "dialog.plot_settings.key_top_center_in",
    "top center in horiz": "dialog.plot_settings.key_top_center_in_horiz",
    "bottom left in": "dialog.plot_settings.key_bottom_left_in",
    "bottom right in": "dialog.plot_settings.key_bottom_right_in",
    "left in": "dialog.plot_settings.key_left_in",
    "right in": "dialog.plot_settings.key_right_in",
    "center in": "dialog.plot_settings.key_center_in",
    "top left out": "dialog.plot_settings.key_top_left_out",
    "top center out": "dialog.plot_settings.key_top_center_out",
    "top center out horiz": "dialog.plot_settings.key_top_center_out_horiz",
    "bottom left out": "dialog.plot_settings.key_bottom_left_out",
    "bottom right out": "dialog.plot_settings.key_bottom_right_out",
    "bottom center out": "dialog.plot_settings.key_bottom_center_out",
    "outside left": "dialog.plot_settings.key_outside_left",
    "outside right": "dialog.plot_settings.key_outside_right",
}

def placement_text(placement):
    """A legend placement in the current language (unknown: as it is)."""
    key = PLACEMENT_KEYS.get(placement)
    return tr(key) if key else placement


class PlotSettingsDialog(QDialog):
    """"Plot settings" (A027; before: "Advanced settings"): the config2
    settings of the plot in tabs — Graph · Axes · Frame & ticks · Engine ·
    Custom gnuplot · Nuclide data. Writes straight into ``state.settings``
    on OK.

    Every field is registered with its config key (:meth:`_field`), so
    OK writes them all (:meth:`_apply_and_accept`), "Reset tab" sets the
    fields of one tab to the program's defaults and the tests compare the
    keys with a Soll list (``tests/test_ui_layout_a027.py``). Fields that
    do not apply to the chosen engine are greyed out, not hidden."""

    #: the tabs by their (English) names — what reset_tab() and the field
    #: registry use; the tab shows the text of TAB_KEYS (A040)
    TABS = ("Graph", "Axes", "Frame && ticks", "Engine", "Custom gnuplot",
            "Nuclide data")
    TAB_KEYS = {"Graph": "dialog.plot_settings.tab_graph",
                "Axes": "dialog.plot_settings.tab_axes",
                "Frame && ticks": "dialog.plot_settings.tab_frame",
                "Engine": "dialog.plot_settings.tab_engine",
                "Custom gnuplot": "dialog.plot_settings.tab_custom",
                "Nuclide data": "dialog.plot_settings.tab_nuclides"}

    def __init__(self, state, parent=None, nuclide_database=None):
        super().__init__(parent)
        self.state = state
        if nuclide_database is None:
            from . import config_bridge
            nuclide_database = config_bridge.get_nuclide_database()
        #: the "Nuclide database" path after OK ("" = automatic, A025)
        self.nuclide_database = nuclide_database
        self.setWindowTitle(tr("dialog.plot_settings.title"))
        self.setMinimumWidth(560)
        s = state.settings
        #: key -> (getter, setter, tab) of every field
        self._fields = {}
        self._scrolls, self._columns = {}, {}
        outer = QVBoxLayout(self)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs)
        pages = {}
        for title in self.TABS:
            pages[title] = self._page(title)

        # ================================================== tab: Graph
        root = pages["Graph"]
        g1 = QGroupBox(tr("dialog.plot_settings.graph"))
        f1 = QGridLayout(g1)
        self.title = QLineEdit(s.get("title_var", ""))
        self.title.setToolTip(tr("dialog.plot_settings.title_tip"))
        self.offset = QLineEdit(str(s.get("offset_var", "0")))
        self.offset.setToolTip(tr("dialog.plot_settings.offset_tip"))
        self.xoffset = QLineEdit(str(s.get("xoffset_var", "0")))
        self.xoffset.setToolTip(tr("dialog.plot_settings.xoffset_tip"))
        f1.addWidget(QLabel(tr("dialog.plot_settings.graph_title")), 0, 0); f1.addWidget(self.title, 0, 1, 1, 3)
        f1.addWidget(QLabel(tr("dialog.plot_settings.offset")), 1, 0); f1.addWidget(self.offset, 1, 1)
        f1.addWidget(QLabel(tr("dialog.plot_settings.xoffset")), 1, 2); f1.addWidget(self.xoffset, 1, 3)
        offnote = QLabel(tr("dialog.plot_settings.offset_note"))
        offnote.setWordWrap(True)
        offnote.setProperty("role", "hint")
        f1.addWidget(offnote, 2, 0, 1, 4)
        self._text_field("title_var", self.title, "Graph")
        self._text_field("offset_var", self.offset, "Graph", empty="0")
        self._text_field("xoffset_var", self.xoffset, "Graph", empty="0")
        root.addWidget(g1)

        # legend (key): placement before A027; on/off, box, font size new
        gk = QGroupBox(tr("dialog.plot_settings.legend"))
        fk = QGridLayout(gk)
        # the placements in the language's words, the gnuplot words as data
        # (stored as before, A040)
        self.key = QComboBox()
        for placement in KEY_PLACEMENTS:
            self.key.addItem(placement_text(placement), placement)
        self.key.setCurrentIndex(max(0, self.key.findData(
            s.get("key_placement", "top right in"))))
        self.key.setToolTip(tr("dialog.plot_settings.placement_tip"))
        self.legend_show = QCheckBox(tr("dialog.plot_settings.legend_show"))
        self.legend_show.setChecked(s.get("legend_show", True) is not False)
        self.legend_box = QComboBox()
        for text, data in ((tr("dialog.plot_settings.legend_box_default"), "default"), (tr("dialog.plot_settings.legend_box_box"), "box"),
                           (tr("dialog.plot_settings.legend_box_none"), "nobox")):
            self.legend_box.addItem(text, data)
        self._set_combo_data(self.legend_box, s.get("legend_box", "default"))
        self.legend_box.setToolTip(tr("dialog.plot_settings.legend_box_tip"))
        self.legend_font_size = QLineEdit(str(s.get("legend_font_size", "") or ""))
        self.legend_font_size.setPlaceholderText(tr("dialog.plot_settings.default"))
        self.legend_font_size.setToolTip(tr("dialog.plot_settings.legend_font_size_tip"))
        fk.addWidget(self.legend_show, 0, 0)
        fk.addWidget(QLabel(tr("dialog.plot_settings.placement")), 0, 1); fk.addWidget(self.key, 0, 2)
        fk.addWidget(QLabel(tr("dialog.plot_settings.legend_frame")), 1, 1); fk.addWidget(self.legend_box, 1, 2)
        fk.addWidget(QLabel(tr("dialog.plot_settings.font_size")), 2, 1); fk.addWidget(self.legend_font_size, 2, 2)
        self._combo_data_field("key_placement", self.key, "Graph")
        self._check_field("legend_show", self.legend_show, "Graph")
        self._combo_data_field("legend_box", self.legend_box, "Graph")
        self._text_field("legend_font_size", self.legend_font_size, "Graph")
        root.addWidget(gk)

        # text and lines (A027)
        gt = QGroupBox(tr("dialog.plot_settings.text_lines"))
        ft = QGridLayout(gt)
        self.font_family = QLineEdit(str(s.get("font_family", "") or ""))
        self.font_family.setPlaceholderText(tr("dialog.plot_settings.default"))
        self.font_family.setToolTip(
            tr("dialog.plot_settings.font_tip"))
        self.font_size = QLineEdit(str(s.get("font_size", "") or ""))
        self.font_size.setPlaceholderText(tr("dialog.plot_settings.default"))
        self.font_size.setToolTip(tr("dialog.plot_settings.font_size_tip"))
        self.line_width = QLineEdit(str(s.get("line_width", "") or ""))
        self.line_width.setPlaceholderText(tr("dialog.plot_settings.default"))
        self.line_width.setToolTip(tr("dialog.plot_settings.line_width_tip"))
        ft.addWidget(QLabel(tr("dialog.plot_settings.font")), 0, 0); ft.addWidget(self.font_family, 0, 1)
        ft.addWidget(QLabel(tr("dialog.plot_settings.font_size")), 0, 2); ft.addWidget(self.font_size, 0, 3)
        ft.addWidget(QLabel(tr("dialog.plot_settings.line_width")), 1, 0); ft.addWidget(self.line_width, 1, 1)
        self._text_field("font_family", self.font_family, "Graph")
        self._text_field("font_size", self.font_size, "Graph")
        self._text_field("line_width", self.line_width, "Graph")
        root.addWidget(gt)

        # size of the written file (A027)
        gs = QGroupBox(tr("dialog.plot_settings.size"))
        fs = QGridLayout(gs)
        self.plot_width = QLineEdit(str(s.get("plot_width", "") or ""))
        self.plot_height = QLineEdit(str(s.get("plot_height", "") or ""))
        for w in (self.plot_width, self.plot_height):
            w.setPlaceholderText(tr("dialog.plot_settings.default"))
            w.setMaximumWidth(90)
        self.plot_size_unit = QComboBox()
        self.plot_size_unit.addItem("cm", "cm")
        self.plot_size_unit.addItem(tr("dialog.plot_settings.inch"), "in")
        self._set_combo_data(self.plot_size_unit, s.get("plot_size_unit", "cm"))
        tip = (tr("dialog.plot_settings.size_tip"))
        for w in (self.plot_width, self.plot_height, self.plot_size_unit):
            w.setToolTip(tip)
        srow = QHBoxLayout(); srow.setContentsMargins(0, 0, 0, 0)
        srow.addWidget(self.plot_width); srow.addWidget(QLabel("×"))
        srow.addWidget(self.plot_height); srow.addWidget(self.plot_size_unit)
        srow.addStretch(1)
        fs.addWidget(QLabel(tr("dialog.plot_settings.width_height")), 0, 0); fs.addLayout(srow, 0, 1)
        self._text_field("plot_width", self.plot_width, "Graph")
        self._text_field("plot_height", self.plot_height, "Graph")
        self._combo_data_field("plot_size_unit", self.plot_size_unit, "Graph")
        root.addWidget(gs)
        for w in (self.legend_font_size, self.font_size, self.line_width,
                  self.plot_width, self.plot_height):
            w.textChanged.connect(lambda _=None, e=w: self._mark_number(e))
            self._mark_number(w)

        # ================================================== tab: Axes
        root = pages["Axes"]
        # "&&": a single "&" in a group title is read as a shortcut marker
        # and swallowed ("visibility _colours", A012 punkt 22)
        g2 = QGroupBox(tr("dialog.plot_settings.axes_group"))
        f2 = QGridLayout(g2)
        self.showx1 = QCheckBox(tr("dialog.plot_settings.show_x1")); self.showx1.setChecked(bool(s.get("showx1", True)))
        self.showy1 = QCheckBox(tr("dialog.plot_settings.show_y1")); self.showy1.setChecked(bool(s.get("showy1", True)))
        self.x1color = _color_button(s.get("x1color", "#000000"), None)
        self.y1color = _color_button(s.get("y1color", "#000000"), None)
        f2.addWidget(self.showx1, 0, 0); f2.addWidget(QLabel(tr("dialog.plot_settings.x1_colour")), 0, 1); f2.addWidget(self.x1color, 0, 2)
        f2.addWidget(self.showy1, 0, 3); f2.addWidget(QLabel(tr("dialog.plot_settings.y1_colour")), 0, 4); f2.addWidget(self.y1color, 0, 5)
        self._check_field("showx1", self.showx1, "Axes")
        self._check_field("showy1", self.showy1, "Axes")
        self._color_field("x1color", self.x1color, "Axes")
        self._color_field("y1color", self.y1color, "Axes")
        root.addWidget(g2)

        # --- second x axis (A006): unit, automatic label, ticks, label/colour ---
        gx2 = QGroupBox(tr("dialog.plot_settings.x2_group"))
        fx2 = QGridLayout(gx2)
        xnote = QLabel(tr("dialog.plot_settings.x2_note"))
        xnote.setWordWrap(True)
        fx2.addWidget(xnote, 0, 0, 1, 6)
        self.x2unit = QComboBox()
        self.x2unit.setToolTip(tr("dialog.plot_settings.x2_unit_tip"))
        self._fill_x2_units(s.get("x2_unit", OFF))
        self.x2auto = QCheckBox(tr("dialog.plot_settings.x2_auto"))
        self.x2auto.setChecked(s.get("x2label_auto", True) is not False)
        self.x2auto.setToolTip(tr("dialog.plot_settings.x2_auto_tip"))
        self.x2tics = QCheckBox(tr("dialog.plot_settings.x2tics"))
        self.x2tics.setChecked(bool(s.get("x2tics", True)))
        fx2.addWidget(QLabel(tr("dialog.plot_settings.unit")), 1, 0); fx2.addWidget(self.x2unit, 1, 1, 1, 2)
        fx2.addWidget(self.x2auto, 1, 3); fx2.addWidget(self.x2tics, 1, 4)
        self.showx2 = QCheckBox(tr("dialog.plot_settings.show_x2")); self.showx2.setChecked(bool(s.get("showx2", False)))
        self.x2label = QLineEdit(s.get("x2label", ""))
        self.x2color = _color_button(s.get("x2color", "#000000"), None)
        fx2.addWidget(self.showx2, 2, 0); fx2.addWidget(QLabel(tr("dialog.plot_settings.x2_colour")), 2, 1); fx2.addWidget(self.x2color, 2, 2)
        fx2.addWidget(QLabel(tr("dialog.plot_settings.x2_label")), 3, 0); fx2.addWidget(self.x2label, 3, 1, 1, 5)
        self.x2hint = QLabel()
        self.x2hint.setWordWrap(True)
        self.x2hint.setStyleSheet("color: #d9822b;")
        fx2.addWidget(self.x2hint, 4, 0, 1, 6)
        self._combo_data_field("x2_unit", self.x2unit, "Axes",
                               default_data=x2_unit_of)
        self._check_field("x2label_auto", self.x2auto, "Axes")
        self._check_field("x2tics", self.x2tics, "Axes")
        self._check_field("showx2", self.showx2, "Axes")
        self._text_field("x2label", self.x2label, "Axes")
        self._color_field("x2color", self.x2color, "Axes")
        root.addWidget(gx2)
        self.x2unit.currentIndexChanged.connect(self._update_x2)
        self.x2auto.toggled.connect(self._update_x2)
        self._update_x2()

        # --- second y axis (A005): range, log scale, ticks, label/colour;
        # A059: or a conversion of y1 (factor and offset, or a formula) ---
        gy2 = QGroupBox(tr("dialog.plot_settings.y2_group"))
        fy2 = QGridLayout(gy2)
        note = QLabel(tr("dialog.plot_settings.y2_note"))
        note.setWordWrap(True)
        fy2.addWidget(note, 0, 0, 1, 6)
        self.y2mode = QComboBox()
        for mode in Y2_MODES:
            self.y2mode.addItem(tr(Y2_MODE_KEYS[mode]), mode)
        self._set_combo_data(self.y2mode, y2_mode_of(s.get("y2_mode")))
        self.y2mode.setToolTip(tr("dialog.plot_settings.y2_mode_tip"))
        fy2.addWidget(QLabel(tr("dialog.plot_settings.y2_shows")), 1, 0)
        fy2.addWidget(self.y2mode, 1, 1, 1, 5)
        # factor and offset: y2 = a·y + b
        self.y2linear = QWidget()
        lin = QHBoxLayout(self.y2linear)
        lin.setContentsMargins(0, 0, 0, 0)
        self.y2factor = QLineEdit(str(s.get("y2_factor", "1")))
        self.y2offset = QLineEdit(str(s.get("y2_offset", "0")))
        for w_ in (self.y2factor, self.y2offset):
            w_.setMaximumWidth(110)
        self.y2factor.setToolTip(tr("dialog.plot_settings.y2_factor_tip"))
        self.y2offset.setToolTip(tr("dialog.plot_settings.y2_offset_tip"))
        lin.addWidget(QLabel("y2 ="))
        lin.addWidget(self.y2factor)
        lin.addWidget(QLabel("· y +"))
        lin.addWidget(self.y2offset)
        lin.addStretch(1)
        fy2.addWidget(self.y2linear, 2, 0, 1, 6)
        # a formula: y2 = f(y)
        self.y2formula_row = QWidget()
        frm = QHBoxLayout(self.y2formula_row)
        frm.setContentsMargins(0, 0, 0, 0)
        self.y2formula = QLineEdit(str(s.get("y2_formula", "") or ""))
        self.y2formula.setPlaceholderText("7*sqrt(y)/sin(y)")
        self.y2formula.setToolTip(tr("dialog.plot_settings.y2_formula_tip"))
        frm.addWidget(QLabel("y2 = f(y) ="))
        frm.addWidget(self.y2formula, 1)
        # A060: the presets — count rate, activity of one gamma line
        self.y2rate_note = QLabel(tr("dialog.plot_settings.y2_rate_note"))
        self.y2rate_note.setWordWrap(True)
        self.y2rate_note.setProperty("role", "hint")
        self._make_y2_activity(s)
        kinds = QWidget()
        kv = QVBoxLayout(kinds)
        kv.setContentsMargins(0, 0, 0, 0)
        for w_ in (self.y2formula_row, self.y2rate_note, self.y2activity):
            kv.addWidget(w_)
        fy2.addWidget(kinds, 3, 0, 1, 6)
        self.y2auto = QCheckBox(tr("dialog.plot_settings.y2_auto"))
        self.y2auto.setChecked(s.get("y2label_auto", True) is not False)
        self.y2auto.setToolTip(tr("dialog.plot_settings.y2_auto_tip"))
        fy2.addWidget(self.y2auto, 4, 0, 1, 6)
        # the live check of the conversion (valid? monotonic on y1?)
        self.y2hint = QLabel()
        self.y2hint.setWordWrap(True)
        fy2.addWidget(self.y2hint, 5, 0, 1, 6)
        self.y2r1 = QLineEdit(str(s.get("y2range1", "")))
        self.y2r2 = QLineEdit(str(s.get("y2range2", "")))
        self.y2r1.setPlaceholderText(tr("dialog.plot_settings.min")); self.y2r2.setPlaceholderText(tr("dialog.plot_settings.max"))
        for w in (self.y2r1, self.y2r2):
            w.setMaximumWidth(80)
            w.setToolTip(tr("dialog.plot_settings.autoscale_tip"))
            w.textChanged.connect(lambda _=None, e=w: self._mark_range(e))
            self._mark_range(w)
        rng = QHBoxLayout()
        rng.setContentsMargins(0, 0, 0, 0)
        rng.addWidget(self.y2r1); rng.addWidget(QLabel(":")); rng.addWidget(self.y2r2)
        rng.addStretch(1)
        self.y2range_label = QLabel(tr("dialog.plot_settings.y2_range"))
        fy2.addWidget(self.y2range_label, 6, 0); fy2.addLayout(rng, 6, 1, 1, 5)
        self.logy2 = QCheckBox(tr("dialog.plot_settings.log_y2")); self.logy2.setChecked(s.get("logy2", False) is True)
        self.y2tics = QCheckBox(tr("dialog.plot_settings.y2tics")); self.y2tics.setChecked(bool(s.get("y2tics", True)))
        fy2.addWidget(self.logy2, 7, 0); fy2.addWidget(self.y2tics, 7, 1)
        self.y2follows = QLabel(tr("dialog.plot_settings.y2_follows"))
        self.y2follows.setWordWrap(True)
        self.y2follows.setProperty("role", "hint")
        fy2.addWidget(self.y2follows, 8, 0, 1, 6)
        self.showy2 = QCheckBox(tr("dialog.plot_settings.show_y2")); self.showy2.setChecked(bool(s.get("showy2", False)))
        self.y2label = QLineEdit(s.get("y2label", ""))
        self.y2color = _color_button(s.get("y2color", "#000000"), None)
        fy2.addWidget(self.showy2, 9, 0); fy2.addWidget(QLabel(tr("dialog.plot_settings.y2_colour")), 9, 1); fy2.addWidget(self.y2color, 9, 2)
        fy2.addWidget(QLabel(tr("dialog.plot_settings.y2_label")), 10, 0); fy2.addWidget(self.y2label, 10, 1, 1, 5)
        self._combo_data_field("y2_mode", self.y2mode, "Axes",
                               default_data=y2_mode_of)
        self._text_field("y2_factor", self.y2factor, "Axes")
        self._text_field("y2_offset", self.y2offset, "Axes")
        self._text_field("y2_formula", self.y2formula, "Axes")
        self._check_field("y2label_auto", self.y2auto, "Axes")
        # A060: the fields of the activity preset
        self._combo_data_field("y2_eff_mode", self.y2effmode, "Axes",
                               default_data=y2_presets.eff_mode_of)
        self._text_field("y2_eff", self.y2eff, "Axes")
        self._text_field("y2_energy", self.y2energy, "Axes")
        self._combo_data_field("y2_igamma_mode", self.y2igmode, "Axes",
                               default_data=y2_presets.igamma_mode_of)
        self._text_field("y2_igamma", self.y2igamma, "Axes")
        self._combo_data_field("y2_igamma_unit", self.y2igunit, "Axes",
                               default_data=y2_presets.igamma_unit_of)
        self._field("y2_nuclide", self._y2_nuclide, self._put_y2_nuclide, "Axes")
        self._field("y2_line", self._y2_line, self._put_y2_line, "Axes")
        self._combo_data_field("y2_activity_unit", self.y2unit, "Axes",
                               default_data=y2_presets.activity_unit_of)
        self._text_field("y2range1", self.y2r1, "Axes")
        self._text_field("y2range2", self.y2r2, "Axes")
        self._check_field("logy2", self.logy2, "Axes")
        self._check_field("y2tics", self.y2tics, "Axes")
        self._check_field("showy2", self.showy2, "Axes")
        self._text_field("y2label", self.y2label, "Axes")
        self._color_field("y2color", self.y2color, "Axes")
        root.addWidget(gy2)
        # the live check waits until typing pauses (it reads the spectra)
        self._y2_timer = QTimer(self)
        self._y2_timer.setSingleShot(True)
        self._y2_timer.setInterval(250)
        self._y2_timer.timeout.connect(self._check_y2)
        self.y2mode.currentIndexChanged.connect(self._update_y2)
        self.y2auto.toggled.connect(self._update_y2)
        for w_ in (self.y2factor, self.y2offset, self.y2formula, self.y2eff,
                   self.y2energy, self.y2igamma):
            w_.textChanged.connect(lambda _=None: self._y2_timer.start())
        for c_ in (self.y2effmode, self.y2igmode, self.y2igunit, self.y2unit,
                   self.y2line):
            c_.currentIndexChanged.connect(self._update_y2)
        self.y2nuclide.currentIndexChanged.connect(self._y2_nuclide_chosen)
        self.y2line.currentIndexChanged.connect(self._y2_line_tip)
        self._update_y2()
        for b in (self.x1color, self.y1color, self.x2color, self.y2color):
            b.clicked.connect(lambda _=False, btn=b: self._pick(btn))

        # ============================================= tab: Frame & ticks
        root = pages["Frame && ticks"]
        g3 = QGroupBox(tr("dialog.plot_settings.frame_group"))
        f3 = QGridLayout(g3)
        self.transparency = QLineEdit(str(s.get("transparency", "0.5")))
        self.transparency.setToolTip(tr("dialog.plot_settings.transparency_tip"))
        self.borderwidth = QLineEdit(str(s.get("borderwidth", "1")))
        self.borderwidth.setToolTip(tr("dialog.plot_settings.border_width_tip"))
        self.bordercolor = _color_button(s.get("bordercolor", "#000000"), None)
        self.bordercolor.clicked.connect(lambda _=False: self._pick(self.bordercolor))
        self.xtics = QCheckBox(tr("dialog.plot_settings.xtics")); self.xtics.setChecked(bool(s.get("xtics", True)))
        self.ytics = QCheckBox(tr("dialog.plot_settings.ytics")); self.ytics.setChecked(bool(s.get("ytics", True)))
        self.logx = QCheckBox(tr("dialog.plot_settings.log_x")); self.logx.setChecked(bool(s.get("logx", False)))
        f3.addWidget(QLabel(tr("dialog.plot_settings.transparency")), 0, 0); f3.addWidget(self.transparency, 0, 1)
        f3.addWidget(QLabel(tr("dialog.plot_settings.border_width")), 0, 2); f3.addWidget(self.borderwidth, 0, 3)
        f3.addWidget(QLabel(tr("dialog.plot_settings.border_colour")), 0, 4); f3.addWidget(self.bordercolor, 0, 5)
        f3.addWidget(self.xtics, 1, 0); f3.addWidget(self.ytics, 1, 1); f3.addWidget(self.logx, 1, 2)
        self._text_field("transparency", self.transparency, "Frame && ticks")
        self._text_field("borderwidth", self.borderwidth, "Frame && ticks")
        self._color_field("bordercolor", self.bordercolor, "Frame && ticks")
        self._check_field("xtics", self.xtics, "Frame && ticks")
        self._check_field("ytics", self.ytics, "Frame && ticks")
        self._check_field("logx", self.logx, "Frame && ticks")
        for w_ in (self.logx, self.ytics):      # they change the y range (A059)
            w_.toggled.connect(lambda _=None: self._y2_timer.start())
        root.addWidget(g3)

        # ================================================== tab: Engine
        root = pages["Engine"]
        ge = QGroupBox(tr("dialog.plot_settings.engine_group"))
        fe = QGridLayout(ge)
        self.engine = QComboBox(); self.engine.addItems(PLOT_ENGINES)
        self.engine.setCurrentText(s.get("plot_engine", "gnuplot"))
        self.engine.setToolTip(tr("dialog.plot_settings.engine_tip"))
        fe.addWidget(QLabel(tr("dialog.plot_settings.engine")), 0, 0); fe.addWidget(self.engine, 0, 1)
        note = tr("dialog.plot_settings.engine_note")
        from plotspe.core import plot_engine
        if plot_engine.stands_in(s):
            # gnuplot is not there: matplotlib draws in its place (A057);
            # the stored choice is kept
            note += "\n\n" + tr("dialog.plot_settings.engine_stand_in")
        enote = QLabel(note)
        enote.setWordWrap(True)
        enote.setProperty("role", "hint")
        fe.addWidget(enote, 1, 0, 1, 2)
        self._combo_text_field("plot_engine", self.engine, "Engine")
        root.addWidget(ge)

        # the look of the matplotlib engine (A028): between the engine and
        # the LaTeX settings; greyed out while gnuplot is the engine
        gm = QGroupBox(labels.MPL_STYLE["group"])
        fm = QGridLayout(gm)
        self.mpl_style = QComboBox()
        for key in mpl_styles.STYLES:
            self.mpl_style.addItem(labels.MPL_STYLE[key], key)
        self.mpl_style.setToolTip(labels.MPL_STYLE["tip"])
        fm.addWidget(QLabel(labels.MPL_STYLE["label"]), 0, 0)
        fm.addWidget(self.mpl_style, 0, 1)
        snote = QLabel(labels.MPL_STYLE["hint"])
        snote.setWordWrap(True)
        snote.setProperty("role", "hint")
        fm.addWidget(snote, 1, 0, 1, 2)
        #: the stored style: "" = none chosen yet (drawn as gnuplot)
        self._mpl_style_value = mpl_styles.stored(s)
        self._show_mpl_style()
        # "activated": only a choice of the user, not setCurrentIndex
        self.mpl_style.activated.connect(self._choose_mpl_style)
        self._field("mpl_style", lambda: self._mpl_style_value,
                    self._put_mpl_style, "Engine")
        root.addWidget(gm)

        g6 = QGroupBox("matplotlib · PGF/LaTeX")
        f6 = QGridLayout(g6)
        mnote = QLabel(tr("dialog.plot_settings.mpl_note"))
        mnote.setWordWrap(True)
        mnote.setProperty("role", "hint")
        f6.addWidget(mnote, 0, 0, 1, 2)
        self.mpl_texsystem = QComboBox()
        self.mpl_texsystem.addItems(["pdflatex", "xelatex", "lualatex"])
        self.mpl_texsystem.setCurrentText(s.get("mpl_texsystem", "pdflatex"))
        self.mpl_texsystem.setToolTip(tr("dialog.plot_settings.texsystem_tip"))
        f6.addWidget(QLabel(tr("dialog.plot_settings.texsystem")), 1, 0)
        f6.addWidget(self.mpl_texsystem, 1, 1)
        self.mpl_usetex = QCheckBox(tr("dialog.plot_settings.usetex"))
        self.mpl_usetex.setChecked(bool(s.get("mpl_usetex", True)))
        self.mpl_usetex.setToolTip(tr("dialog.plot_settings.usetex_tip"))
        f6.addWidget(self.mpl_usetex, 2, 0, 1, 2)
        self.mpl_font_family = QLineEdit(s.get("mpl_font_family", "sans-serif"))
        self.mpl_font_family.setToolTip(tr("dialog.plot_settings.font_family_tip"))
        f6.addWidget(QLabel(tr("dialog.plot_settings.font_family")), 3, 0)
        f6.addWidget(self.mpl_font_family, 3, 1)
        self.mpl_rcfonts = QCheckBox(tr("dialog.plot_settings.rcfonts"))
        self.mpl_rcfonts.setChecked(bool(s.get("mpl_rcfonts", False)))
        f6.addWidget(self.mpl_rcfonts, 4, 0, 1, 2)
        f6.addWidget(QLabel(tr("dialog.plot_settings.preamble")),
                     5, 0, 1, 2)
        self.mpl_preamble = QTextEdit(); self.mpl_preamble.setFixedHeight(110)
        self.mpl_preamble.setPlainText(s.get("mpl_preamble", ""))
        f6.addWidget(self.mpl_preamble, 6, 0, 1, 2)
        self._combo_text_field("mpl_texsystem", self.mpl_texsystem, "Engine")
        self._check_field("mpl_usetex", self.mpl_usetex, "Engine")
        self._text_field("mpl_font_family", self.mpl_font_family, "Engine",
                         empty="sans-serif")
        self._check_field("mpl_rcfonts", self.mpl_rcfonts, "Engine")
        self._plain_field("mpl_preamble", self.mpl_preamble, "Engine")
        root.addWidget(g6)
        self.engine.currentTextChanged.connect(self._update_engine_fields)
        self.engine.currentTextChanged.connect(self._engine_switched)
        self._update_engine_fields()

        # ========================================== tab: Custom gnuplot
        root = pages["Custom gnuplot"]
        g4 = QGroupBox(tr("dialog.plot_settings.custom_group"))
        f4 = QVBoxLayout(g4)
        f4.addWidget(QLabel(tr("dialog.plot_settings.custom")))
        self.custom = QTextEdit(); self.custom.setPlainText(s.get("customcommands", "")); self.custom.setFixedHeight(120)
        self.custom.setToolTip(tr("dialog.plot_settings.custom_tip"))
        f4.addWidget(self.custom)
        f4.addWidget(QLabel(tr("dialog.plot_settings.comment")))
        self.comment = QTextEdit(); self.comment.setPlainText(s.get("comment_var", "")); self.comment.setFixedHeight(60)
        f4.addWidget(self.comment)
        self._plain_field("customcommands", self.custom, "Custom gnuplot",
                          strip=True)
        self._plain_field("comment_var", self.comment, "Custom gnuplot")
        root.addWidget(g4)

        # ============================================ tab: Nuclide data
        root = pages["Nuclide data"]
        # --- nuclide database (A025) ---
        g7 = QGroupBox(tr("dialog.plot_settings.nucdb_group"))
        f7 = QGridLayout(g7)
        self.nucdb_path = QLineEdit(nuclide_database)
        self.nucdb_path.setPlaceholderText(tr("dialog.plot_settings.nucdb_automatic"))
        self.nucdb_path.setToolTip(
            tr("dialog.plot_settings.nucdb_tip"))
        browse = QPushButton(tr("dialog.plot_settings.browse"))
        browse.clicked.connect(self._browse_nucdb)
        auto = QPushButton(tr("dialog.plot_settings.nucdb_auto"))
        auto.setToolTip(tr("dialog.plot_settings.nucdb_auto_tip"))
        auto.clicked.connect(lambda: self.nucdb_path.setText(""))
        self.nucdb_info = QLabel()
        self.nucdb_info.setWordWrap(True)
        self.nucdb_info.setProperty("role", "hint")
        self.nucdb_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        f7.addWidget(QLabel(tr("dialog.plot_settings.path")), 0, 0)
        f7.addWidget(self.nucdb_path, 0, 1)
        f7.addWidget(browse, 0, 2)
        f7.addWidget(auto, 0, 3)
        f7.addWidget(self.nucdb_info, 1, 0, 1, 4)
        # A026: which nuclides of it plotSPE offers is chosen elsewhere
        lib_hint = QLabel(tr("dialog.plot_settings.library_hint") % (
                              labels.MENUS["analysis"].replace("&", ""),
                              labels.ACTIONS["nuclide_library"]))
        lib_hint.setWordWrap(True)
        lib_hint.setProperty("role", "hint")
        f7.addWidget(lib_hint, 2, 0, 1, 4)
        self._show_nucdb_info()
        root.addWidget(g7)

        for title in self.TABS:
            self._finish_page(title)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._apply_and_accept)
        bb.rejected.connect(self.reject)
        outer.addWidget(bb)

        # Cap the dialog to what the screen can show; each tab scrolls.
        screen = self.screen() or QApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else None
        avail = geo.height() if geo else 800
        avail_w = geo.width() if geo else 1366
        want = max(p.widget().minimumSizeHint().width()
                   for p in self._scrolls.values()) + 60
        self.resize(max(600, min(want, avail_w - 40)), min(700, avail - 80))
        self.setMaximumHeight(avail - 40)

    # ------------------------------------------------------------ tabs
    def _page(self, title):
        """A tab: a scroll area with a column of groups (filled by the
        caller); :meth:`_finish_page` adds the reset button."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        col = QVBoxLayout(content)
        scroll.setWidget(content)
        self.tabs.addTab(scroll, tr(self.TAB_KEYS[title]))
        self._scrolls[title] = scroll
        self._columns[title] = col
        return col

    def _finish_page(self, title):
        col = self._columns[title]
        col.addStretch(1)
        if any(tab == title for _g, _s, tab in self._fields.values()):
            row = QHBoxLayout()
            row.addStretch(1)
            btn = QPushButton(tr("dialog.plot_settings.reset_tab"))
            btn.setToolTip(tr("dialog.plot_settings.reset_tab_tip"))
            btn.clicked.connect(lambda _=False, t=title: self.reset_tab(t))
            row.addWidget(btn)
            col.addLayout(row)

    def reset_tab(self, title):
        """The fields of the tab *title* to the program's defaults (only the
        fields: OK applies them, Cancel keeps everything)."""
        from . import config_bridge
        defaults = config_bridge.default_settings()
        for key, (_get, setter, tab) in self._fields.items():
            if tab == title and key in defaults:
                setter(defaults[key])

    def field_keys(self):
        """The config keys this dialog edits (the Soll-list test)."""
        return list(self._fields)

    # --------------------------------------------------- field registry
    def _field(self, key, getter, setter, tab):
        self._fields[key] = (getter, setter, tab)

    def _text_field(self, key, edit, tab, empty=None):
        def get():
            text = edit.text()
            return (text or empty) if empty is not None else text
        self._field(key, get,
                    lambda v: edit.setText("" if v is None else str(v)), tab)

    def _plain_field(self, key, edit, tab, strip=False):
        def get():
            text = edit.toPlainText()
            return text.strip() if strip else text
        self._field(key, get,
                    lambda v: edit.setPlainText("" if v is None else str(v)), tab)

    def _check_field(self, key, box, tab):
        self._field(key, box.isChecked,
                    lambda v: box.setChecked(v is True or v == 1), tab)

    def _color_field(self, key, btn, tab):
        self._field(key, lambda: btn.property("color_value"),
                    lambda v: _apply_btn_color(btn, v or "#000000"), tab)

    def _combo_text_field(self, key, combo, tab):
        self._field(key, combo.currentText,
                    lambda v: combo.setCurrentText(str(v)), tab)

    def _combo_data_field(self, key, combo, tab, default_data=None):
        def put(v):
            if default_data is not None:
                v = default_data(v)
            self._set_combo_data(combo, v)
        self._field(key, combo.currentData, put, tab)

    @staticmethod
    def _set_combo_data(combo, data):
        i = combo.findData(data)
        combo.setCurrentIndex(i if i >= 0 else 0)

    def _update_engine_fields(self, *_):
        """Grey out (never hide) what does not apply to the chosen engine:
        the font of the Graph tab is gnuplot's, "Use LaTeX for text" only
        acts on the matplotlib engine (PGF is LaTeX anyway)."""
        mpl = self.engine.currentText() == "matplotlib"
        self.font_family.setEnabled(not mpl)
        self.mpl_usetex.setEnabled(mpl)
        self.mpl_style.setEnabled(mpl)          # A028: matplotlib only

    # ------------------------------------------------ matplotlib style
    def _show_mpl_style(self):
        """The combo shows the style that is drawn ("" = gnuplot)."""
        self._set_combo_data(self.mpl_style,
                             self._mpl_style_value or mpl_styles.GNUPLOT)

    def _choose_mpl_style(self, index):
        """The user picked a style: that is a choice, it stays."""
        self._mpl_style_value = self.mpl_style.itemData(index)

    def _put_mpl_style(self, value):
        """Setter of the field registry (Reset tab: back to unchosen)."""
        self._mpl_style_value = value if value in mpl_styles.STYLES else ""
        self._show_mpl_style()

    def _engine_switched(self, engine):
        """Switching to matplotlib brings "modern" while no style is chosen
        yet (A028); a chosen style — "gnuplot" too — stays."""
        self._mpl_style_value = mpl_styles.after_engine_change(
            self._mpl_style_value, engine)
        self._show_mpl_style()

    @staticmethod
    def _mark_number(edit):
        from plotspe.core.plot_style import number
        text = edit.text().strip()
        bad = bool(text) and number(text) is None
        edit.setProperty("invalid", "true" if bad else "false")
        edit.style().unpolish(edit); edit.style().polish(edit)

    def _show_nucdb_info(self):
        """Which database is in use now (location, data version) or why
        none can be used."""
        from plotspe.core import nuclides
        info = nuclides.database_info()
        if info["location"]:
            text = tr("dialog.plot_settings.nucdb_in_use") % (info["location"],
                                            info["data_version"] or "?")
            if info["error"]:
                text += " — " + info["error"]
        else:
            text = info["error"] or ""
        self.nucdb_info.setText(text)

    def _browse_nucdb(self):
        start = self.nucdb_path.text().strip() or os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(
            self, tr("dialog.plot_settings.nucdb_choose"), start,
            options=file_dialog_options())
        if path:
            self.nucdb_path.setText(os.path.normpath(path))

    def _fill_x2_units(self, current):
        """The unit list of the second x axis for the x1 axis of the main
        window (energy: channels and all units; channels: all units, the
        energies from the calibration). A stored unit the list lacks
        (channels on a channel plot) stays selectable, marked."""
        channel_x1 = "channels" in (self.state.get("plotway") or "")
        current = x2_unit_of(current)
        self.x2unit.addItem(tr("dialog.plot_settings.x2_off"), OFF)
        for key in units_for(channel_x1):
            self.x2unit.addItem(unit_name(key), key)
        if self.x2unit.findData(current) < 0:
            self.x2unit.addItem(unit_name(current)
                                + tr("dialog.plot_settings.x2_energy_only"),
                                current)
        self.x2unit.setCurrentIndex(self.x2unit.findData(current))

    def _update_x2(self, *_):
        """Hint when the chosen unit needs the calibration the first
        spectrum lacks. The X2 label field can be edited whenever its text
        is shown: without "Automatic label", and whenever no unit axis is
        drawn (Off, channels on a channel plot, no calibration)."""
        key = self.x2unit.currentData()
        probe = self.state.copy()
        probe.set("x2_unit", key)
        from . import driver
        try:
            note = driver.x2_note(probe)
            no_axis = driver.x2_axes(probe) is None
        except Exception:
            note, no_axis = None, True
        self.x2hint.setText(note or "")
        self.x2hint.setVisible(bool(note))
        self.x2label.setEnabled(no_axis or not self.x2auto.isChecked())

    # ------------------------------------- second y axis: presets (A060)
    def _make_y2_activity(self, s):
        """The fields of the activity preset: I_γ (a number in % or as a
        fraction, with E for the curve — or a line of the nuclide library),
        ε (a number or from the efficiency curve at E), the unit, and that
        it holds for this one line."""
        self.y2activity = QWidget()
        g = QGridLayout(self.y2activity)
        g.setContentsMargins(0, 0, 0, 0)
        self.y2igmode = QComboBox()
        for mode, key in (
                (y2_presets.IGAMMA_NUMBER, "dialog.plot_settings.y2_igamma_number"),
                (y2_presets.IGAMMA_LIBRARY,
                 "dialog.plot_settings.y2_igamma_library")):
            self.y2igmode.addItem(tr(key), mode)
        self._set_combo_data(self.y2igmode,
                             y2_presets.igamma_mode_of(s.get("y2_igamma_mode")))
        g.addWidget(QLabel(tr("dialog.plot_settings.y2_igamma")), 0, 0)
        g.addWidget(self.y2igmode, 0, 1, 1, 3)
        # I_γ as a number (and E, where ε is read from the curve)
        self.y2ig_number = QWidget()
        num = QHBoxLayout(self.y2ig_number)
        num.setContentsMargins(0, 0, 0, 0)
        self.y2igamma = QLineEdit(str(s.get("y2_igamma", "") or ""))
        self.y2igamma.setPlaceholderText("80")
        self.y2igamma.setToolTip(tr("dialog.plot_settings.y2_igamma_tip"))
        self.y2igamma.setMaximumWidth(110)
        self.y2igunit = QComboBox()
        for unit_, key in (
                (y2_presets.PERCENT, "dialog.plot_settings.y2_igamma_percent"),
                (y2_presets.FRACTION, "dialog.plot_settings.y2_igamma_fraction")):
            self.y2igunit.addItem(tr(key), unit_)
        self._set_combo_data(self.y2igunit,
                             y2_presets.igamma_unit_of(s.get("y2_igamma_unit")))
        self.y2energy = QLineEdit(str(s.get("y2_energy", "") or ""))
        self.y2energy.setPlaceholderText("661.657")
        self.y2energy.setToolTip(tr("dialog.plot_settings.y2_energy_tip"))
        self.y2energy.setMaximumWidth(110)
        num.addWidget(self.y2igamma)
        num.addWidget(self.y2igunit)
        num.addSpacing(12)
        num.addWidget(QLabel(tr("dialog.plot_settings.y2_energy")))
        num.addWidget(self.y2energy)
        num.addStretch(1)
        g.addWidget(self.y2ig_number, 1, 1, 1, 3)
        # I_γ (and E) from a line of the nuclide library
        self.y2ig_library = QWidget()
        lib = QHBoxLayout(self.y2ig_library)
        lib.setContentsMargins(0, 0, 0, 0)
        self.y2nuclide = QComboBox()
        self.y2line = QComboBox()
        self.y2line.setMinimumContentsLength(18)
        self._y2_nuclide_value = str(s.get("y2_nuclide", "") or "")
        self._y2_line_value = str(s.get("y2_line", "") or "")
        self._y2_library_filled = False
        lib.addWidget(QLabel(tr("dialog.plot_settings.y2_nuclide")))
        lib.addWidget(self.y2nuclide)
        lib.addWidget(QLabel(tr("dialog.plot_settings.y2_line")))
        lib.addWidget(self.y2line, 1)
        g.addWidget(self.y2ig_library, 2, 1, 1, 3)
        # ε
        self.y2effmode = QComboBox()
        for mode, key in (
                (y2_presets.EFF_NUMBER, "dialog.plot_settings.y2_eff_number"),
                (y2_presets.EFF_CURVE, "dialog.plot_settings.y2_eff_curve")):
            self.y2effmode.addItem(tr(key), mode)
        self._set_combo_data(self.y2effmode,
                             y2_presets.eff_mode_of(s.get("y2_eff_mode")))
        self.y2effmode.setToolTip(tr("dialog.plot_settings.y2_eff_tip"))
        self.y2eff = QLineEdit(str(s.get("y2_eff", "") or ""))
        self.y2eff.setPlaceholderText("0.0123")
        self.y2eff.setToolTip(tr("dialog.plot_settings.y2_eff_tip"))
        self.y2eff.setMaximumWidth(110)
        g.addWidget(QLabel(tr("dialog.plot_settings.y2_eff")), 3, 0)
        g.addWidget(self.y2effmode, 3, 1)
        g.addWidget(self.y2eff, 3, 2)
        # the unit
        self.y2unit = QComboBox()
        for unit_ in y2_presets.ACTIVITY_UNITS:     # units: not translated
            self.y2unit.addItem(unit_, unit_)
        self._set_combo_data(self.y2unit,
                             y2_presets.activity_unit_of(s.get("y2_activity_unit")))
        g.addWidget(QLabel(tr("dialog.plot_settings.y2_activity_unit")), 4, 0)
        g.addWidget(self.y2unit, 4, 1)
        self.y2line_only = QLabel(tr("dialog.plot_settings.y2_line_only"))
        self.y2line_only.setWordWrap(True)
        self.y2line_only.setProperty("role", "hint")
        g.addWidget(self.y2line_only, 5, 0, 1, 4)

    def _fill_y2_library(self):
        """The nuclides of the library in their list (once, when first
        needed — reading the database takes a moment); a stored nuclide
        the library lacks stays in the list, so it is not lost."""
        if self._y2_library_filled:
            return
        self._y2_library_filled = True
        from plotspe.core import nuclides
        try:
            names = sorted(nuclides.load_nuclides())
        except Exception:
            names = []
        wanted = self._y2_nuclide_value
        if wanted and wanted not in names:
            names.append(wanted)
        self.y2nuclide.blockSignals(True)
        self.y2nuclide.clear()
        self.y2nuclide.addItem("", "")
        for name in names:
            self.y2nuclide.addItem(name, name)
        self._set_combo_data(self.y2nuclide, wanted)
        self.y2nuclide.blockSignals(False)
        self._fill_y2_lines()

    def _fill_y2_lines(self):
        """The lines of the chosen nuclide: energy and I_γ; the stored line
        stays chosen when the nuclide has it. Each line's tooltip names where
        its numbers come from — source, half-life source and the citation
        the database stores (``nuclides.line_source_text``), as in the
        other displays of library lines."""
        from plotspe.core import nuclides
        name = self.y2nuclide.currentData() or ""
        try:
            nuc = nuclides.load_nuclides().get(name) if name else None
        except Exception:
            nuc = None
        self.y2line.blockSignals(True)
        self.y2line.clear()
        for line in (nuc.lines if nuc is not None else ()):
            self.y2line.addItem("%.7g keV — I_γ %.6g %%" % (
                line.energy_kev, line.intensity_pct), "%.10g" % line.energy_kev)
            try:
                tip = nuclides.line_source_text(line)
            except Exception:
                tip = ""
            self.y2line.setItemData(self.y2line.count() - 1, tip, Qt.ToolTipRole)
        i = self._y2_line_index(self._y2_line_value)
        self.y2line.setCurrentIndex(i if i >= 0 else (0 if self.y2line.count() else -1))
        self.y2line.blockSignals(False)
        self._y2_line_tip()
        if self.y2line.count():
            self._y2_line_value = self.y2line.currentData()

    def _y2_line_tip(self, *_):
        """The closed combo shows the source text of the chosen line too."""
        i = self.y2line.currentIndex()
        tip = self.y2line.itemData(i, Qt.ToolTipRole) if i >= 0 else None
        self.y2line.setToolTip(tip or "")

    def _y2_line_index(self, value):
        from plotspe.core.axis_transform import number_of
        e = number_of(value)
        for i in range(self.y2line.count()):
            other = number_of(self.y2line.itemData(i))
            if e is not None and other is not None and abs(other - e) <= 1e-3:
                return i
        return -1

    def _y2_nuclide_chosen(self, *_):
        self._y2_nuclide_value = self.y2nuclide.currentData() or ""
        self._fill_y2_lines()
        self._update_y2()

    def _y2_nuclide(self):
        return self._y2_nuclide_value

    def _put_y2_nuclide(self, value):
        self._y2_nuclide_value = "" if value is None else str(value)
        if self._y2_library_filled:
            self._y2_library_filled = False
            self._fill_y2_library()

    def _y2_line(self):
        if self.y2line.count():
            return self.y2line.currentData() or ""
        return self._y2_line_value

    def _put_y2_line(self, value):
        self._y2_line_value = "" if value is None else str(value)
        if self._y2_library_filled:
            i = self._y2_line_index(self._y2_line_value)
            if i >= 0:
                self.y2line.setCurrentIndex(i)

    def _y2_probe(self):
        """A copy of the state with the conversion as the fields say."""
        probe = self.state.copy()
        probe.set("y2_mode", self.y2mode.currentData())
        probe.set("y2_factor", self.y2factor.text())
        probe.set("y2_offset", self.y2offset.text())
        probe.set("y2_formula", self.y2formula.text())
        # A060: the presets
        probe.set("y2_eff_mode", self.y2effmode.currentData())
        probe.set("y2_eff", self.y2eff.text())
        probe.set("y2_energy", self.y2energy.text())
        probe.set("y2_igamma_mode", self.y2igmode.currentData())
        probe.set("y2_igamma", self.y2igamma.text())
        probe.set("y2_igamma_unit", self.y2igunit.currentData())
        probe.set("y2_nuclide", self._y2_nuclide())
        probe.set("y2_line", self._y2_line())
        probe.set("y2_activity_unit", self.y2unit.currentData())
        # the y range itself is in the main window; these two change it
        for key in ("logx", "ytics"):
            if hasattr(self, key):          # made after the y2 group
                probe.set(key, getattr(self, key).isChecked())
        return probe

    def _update_y2(self, *_):
        """The fields of the chosen kind of second y axis: factor and
        offset, or the formula; the y2 range and log scale only for its own
        spectra (a conversion follows y1 — greyed out, with a note); the Y2
        label field whenever its text is shown. Then the live check."""
        mode = self.y2mode.currentData()
        conversion = mode != Y2_SPECTRA
        self.y2linear.setVisible(mode == Y2_LINEAR)
        self.y2formula_row.setVisible(mode == Y2_FORMULA)
        # A060: the presets and, for the activity, its fields
        self.y2rate_note.setVisible(mode == Y2_RATE)
        self.y2activity.setVisible(mode == Y2_ACTIVITY)
        library = self.y2igmode.currentData() == y2_presets.IGAMMA_LIBRARY
        self.y2ig_number.setVisible(not library)
        self.y2ig_library.setVisible(library)
        if mode == Y2_ACTIVITY and library:
            self._fill_y2_library()
        self.y2eff.setEnabled(
            self.y2effmode.currentData() == y2_presets.EFF_NUMBER)
        self.y2auto.setVisible(conversion)
        self.y2follows.setVisible(conversion)
        for w_ in (self.y2r1, self.y2r2, self.logy2, self.y2range_label):
            w_.setEnabled(not conversion)
        self.y2label.setEnabled(not conversion or not self.y2auto.isChecked())
        self._check_y2()

    def _check_y2(self):
        """The hint under the conversion: why it cannot be drawn (the
        formula, the factor, not monotonic on the y range of the plot) in
        orange, or that it can, with the range it was checked on."""
        if self.y2mode.currentData() == Y2_SPECTRA:
            self.y2hint.setVisible(False)
            return
        from . import driver
        try:
            good, text = driver.y2_status(self._y2_probe())
        except Exception as exc:            # unreadable spectra and the like
            good, text = False, i18n.shown(exc)
        self.y2hint.setText(text)
        self.y2hint.setStyleSheet("" if good else "color: #d9822b;")
        self.y2hint.setProperty("role", "hint" if good else "")
        self.y2hint.setProperty("y2_good", bool(good))
        self.y2hint.setVisible(bool(text))

    @staticmethod
    def _mark_range(edit):
        from plotspe.core.validation import is_valid_range_bound
        bad = not is_valid_range_bound(edit.text())
        edit.setProperty("invalid", "true" if bad else "false")
        edit.style().unpolish(edit); edit.style().polish(edit)

    def _pick(self, btn):
        cur = QColor(btn.property("color_value") or "#000000")
        c = QColorDialog.getColor(cur, self, tr("dialog.plot_settings.choose_colour"))
        if c.isValid():
            _apply_btn_color(btn, c.name())

    def _apply_and_accept(self):
        s = self.state.settings
        for key, (getter, _setter, _tab) in self._fields.items():
            s[key] = getter()
        self.nuclide_database = self.nucdb_path.text().strip()
        self.accept()


#: the former name (before A027), kept for code and tests that import it
AdvancedSettingsDialog = PlotSettingsDialog


#: captions of the stored output targets (the config value stays the
#: OUTPUT_TARGETS string): their catalogue keys (A040)
OUTPUT_TARGET_LABELS = {
    "interactive window": "dialog.automation.target_window",
    "pdf": "dialog.automation.target_pdf",
    "png": "dialog.automation.target_png",
    "pgf": "dialog.automation.target_pgf",
}

#: the group headings of the automation modes (state.AUTOMATION_GROUPS)
AUTOMATION_GROUP_KEYS = {
    "Plot": "dialog.automation.group_plot",
    "Combine spectra": "dialog.automation.group_combine",
    "Convert": "dialog.automation.group_convert",
    "Evaluate": "dialog.automation.group_evaluate",
    "Export": "dialog.automation.group_export",
}


class AutomationDialog(QDialog):
    """"Automation at start…" (A027): what plotSPE does when it is STARTED
    with files (e.g. files dropped on the program icon) — the mode with its
    explanation (``automation_hint``, before A027 a one-time note in the
    window), and the files it writes: their name (``outputname``, also
    used by Add up/Subtract/Rebin/ROI report) and the output of "Auto plot"
    and "Auto gp-export" (``outputradio``). Writes into ``state.settings``
    on OK."""

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        s = state.settings
        self.setWindowTitle(tr("dialog.automation.title"))
        self.setMinimumWidth(520)
        v = QVBoxLayout(self)
        intro = QLabel(tr("dialog.automation.intro"))
        intro.setWordWrap(True)
        v.addWidget(intro)
        g = QGroupBox(tr("dialog.automation.action"))
        gl = QVBoxLayout(g)
        self.mode = QComboBox()
        self._fill_modes()
        # an old mode name shows as the mode it runs as (A024)
        self.mode.setCurrentText(automation_mode_of(
            s.get("automation_var", NO_AUTOMATION)))
        gl.addWidget(self.mode)
        self.explanation = QLabel()
        self.explanation.setWordWrap(True)
        self.explanation.setProperty("role", "hint")
        self.explanation.setMinimumHeight(64)
        gl.addWidget(self.explanation)
        v.addWidget(g)
        v.addWidget(self._parameter_box(s))
        f = QGroupBox(tr("dialog.automation.files"))
        fl = QGridLayout(f)
        self.outputname = QLineEdit(str(s.get("outputname", "Output") or ""))
        self.outputname.setToolTip(
            tr("dialog.automation.outputname_tip"))
        self.target = QComboBox()
        for t in OUTPUT_TARGETS:
            key = OUTPUT_TARGET_LABELS.get(t)
            self.target.addItem(tr(key) if key else t, t)
        i = self.target.findData(s.get("outputradio", "interactive window"))
        self.target.setCurrentIndex(i if i >= 0 else 0)
        self.target.setToolTip(tr("dialog.automation.target_tip"))
        fl.addWidget(QLabel(tr("dialog.automation.outputname")), 0, 0); fl.addWidget(self.outputname, 0, 1)
        fl.addWidget(QLabel(tr("dialog.automation.target")), 1, 0); fl.addWidget(self.target, 1, 1)
        v.addWidget(f)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._apply_and_accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.mode.currentTextChanged.connect(self._explain)
        self._explain()

    def _fill_modes(self):
        """The modes by group (A031): a heading per group that cannot be
        chosen, then its modes — each item's text is the mode's name, the
        name the configuration stores."""
        from PySide6.QtGui import QFont
        self.mode.addItem(NO_AUTOMATION)
        model = self.mode.model()
        for group, modes in AUTOMATION_GROUPS:
            self.mode.addItem(labels.AUTOMATION["group"]
                              % tr(AUTOMATION_GROUP_KEYS[group]))
            head = model.item(self.mode.count() - 1)
            head.setEnabled(False)
            head.setSelectable(False)
            font = QFont(head.font())
            font.setBold(True)
            head.setFont(font)
            for name in modes:
                self.mode.addItem(name)

    def mode_names(self):
        """The choosable modes in the list's order (the headings left out)."""
        model = self.mode.model()
        return [self.mode.itemText(i) for i in range(self.mode.count())
                if model.item(i).isEnabled()]

    def _parameter_box(self, s):
        """The parameters of the modes that take some (A031): only those of
        the chosen mode are shown; all are stored in the configuration (the
        windows doing the same action by hand read them too)."""
        from PySide6.QtWidgets import QFormLayout
        T = labels.AUTOMATION
        self.parameters = QGroupBox(T["parameters"])
        self.parameters.setToolTip(T["parameters_tip"])
        form = QFormLayout(self.parameters)
        self._param_form = form
        self.param_fields = {}
        for key in ("rebin_factor", "peak_threshold", "peak_fwhm",
                    "decay_target"):
            field = QLineEdit(str(s.get(key, "") or ""))
            field.setPlaceholderText(T[key + "_placeholder"])
            field.setToolTip(T[key + "_tip"])
            form.addRow(T[key], field)
            self.param_fields[key] = field
        self.param_error = QLabel()
        self.param_error.setWordWrap(True)
        self.param_error.setProperty("role", "hint")
        form.addRow(self.param_error)
        return self.parameters

    def shown_parameters(self):
        """The config keys whose fields the chosen mode shows."""
        return AUTOMATION_PARAMETERS.get(self.mode.currentText(), ())

    def _explain(self, *_):
        """The explanation and the parameter fields follow the chosen
        mode."""
        self.explanation.setText(automation_hint(self.mode.currentText()))
        shown = self.shown_parameters()
        for key, field in self.param_fields.items():
            self._param_form.setRowVisible(field, key in shown)
        self.param_error.setText("")
        self.parameters.setVisible(bool(shown))

    def _parameter_problem(self):
        """Why the parameters cannot be stored, or None. The chosen mode's
        required parameter must be set; EVERY field that holds a value is
        checked, the hidden ones of the other modes too (A037 Punkt 9:
        before, a hidden field was stored unchecked — and the window's
        Find peaks, which reads the same key, failed on it later)."""
        from plotspe.core import auto_outputs
        values = {k: f.text().strip() for k, f in self.param_fields.items()}
        shown = self.shown_parameters()
        if "rebin_factor" in shown and not values["rebin_factor"]:
            return labels.AUTOMATION["required"] % \
                labels.AUTOMATION["rebin_factor"]
        try:
            if values["rebin_factor"]:
                auto_outputs.rebin_factor_of(values["rebin_factor"])
            auto_outputs.peak_search_of(values)
            auto_outputs.decay_target_of(values["decay_target"])
        except auto_outputs.MissingParameter as exc:
            return i18n.shown(exc)
        return None

    def _apply_and_accept(self):
        problem = self._parameter_problem()
        if problem:
            self.param_error.setText(labels.AUTOMATION["not_saved"] % problem)
            return
        s = self.state.settings
        s["automation_var"] = self.mode.currentText()
        s["outputname"] = self.outputname.text() or "Output"
        s["outputradio"] = self.target.currentData()
        for key, field in self.param_fields.items():
            s[key] = field.text().strip()
        self.accept()
