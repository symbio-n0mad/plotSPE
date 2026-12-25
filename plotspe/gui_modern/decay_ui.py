"""Dialog "Activity / count rate at time…" (A008) for the modern GUI.

For ONE peak area — an ROI of the ROI analysis or a peak of the Gaussian
fit — the dialog shows the net area and the times of the spectrum, lets the
user set the timestamp (from ``$DATE_MEA``, editable, as the start or the
end of the measurement), the nuclide line (assigned automatically when
unambiguous, else chosen; any library line or a custom entry), an
efficiency when the spectrum's own one is unknown, and a target time; it
shows the count rates and activities at the start, the end and the target
time (``core.decay`` via ``driver.decay_evaluate``). Nothing is computed
here.

"Save" stores the assignment for the spectrum and peak area and the
timestamp/target for the spectrum (``GuiState.nuclide_assignments`` /
``measurement_times``, written with ``config_bridge.set_decay``); the
user's timestamp then takes precedence over ``$DATE_MEA``.

Date/time widgets hold the naive local time of the measuring computer:
they use a UTC time spec only as a neutral container, so no daylight-saving
adjustment ever changes a value (``core.decay``: no time zone logic).
"""

from __future__ import annotations

import math
import os
from datetime import datetime
from html import escape

from PySide6.QtCore import QDate, QDateTime, Qt, QTime, QTimeZone
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDateTimeEdit, QDialog,
    QDialogButtonBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QRadioButton, QVBoxLayout, QWidget,
)

from plotspe.core import decay, nuclides
from plotspe.core.decay import DecayError, LineData
from plotspe.core.spe import live_exceeds_real_note

from . import config_bridge, driver, labels
from plotspe.i18n import shown, tr

# the first and the last item of the nuclide list, held as the items' data
# (their texts follow the language, A040)
_CHOOSE = "choose"
_CUSTOM = "custom"
#: the "source" of a peak area (app._decay_area_from_roi/_from_fit) as shown
_SOURCE_KEYS = {"ROI statistics": "dialog.decay.source_roi",
                "Gaussian fit": "dialog.decay.source_fit"}
_DT_FORMAT = "yyyy-MM-dd HH:mm:ss"
# the "no timestamp" value of the timestamp field (shown as "— enter the
# timestamp —", dialog.decay.no_stamp) — the
# day before 1900, so every date from 1900 on is a timestamp
_NO_STAMP_DT = datetime(1899, 12, 31)
# the calendar of every date/time field, given in UTC like the values: Qt's
# default limits are local time and shifted the edges by the UTC offset
# (9999-12-31 23:59:59 showed as 22:59:59 — A008)
_FIRST_DT = datetime(1752, 9, 14)
_LAST_DT = datetime(9999, 12, 31, 23, 59, 59)


def _qdt(when):
    """A naive datetime as QDateTime (UTC spec = no DST adjustment)."""
    return QDateTime(QDate(when.year, when.month, when.day),
                     QTime(when.hour, when.minute, when.second),
                     QTimeZone.utc())


def _py(qdt):
    d, t = qdt.date(), qdt.time()
    return datetime(d.year(), d.month(), d.day(), t.hour(), t.minute(), t.second())


def _number(text, positive=True):
    """The number in a field, None when it is empty; ValueError otherwise
    (also for a value <= 0 when *positive*)."""
    text = (text or "").strip().replace(",", ".")
    if not text:
        return None
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(tr("dialog.decay.not_finite") % text)
    if positive and not value > 0:
        raise ValueError(tr("dialog.decay.not_positive") % text)
    if value < 0:
        raise ValueError(tr("dialog.decay.negative") % text)
    return value


def _fmt_time(when):
    return when.strftime("%Y-%m-%d %H:%M:%S")


def _rate_text(q):
    text = "%.5g 1/s" % q.value
    if q.sigma is not None:
        text += " ± %.2g 1/s" % q.sigma
    return text


class DecayDialog(QDialog):
    """See the module docstring. *area* is a dict with ``path``, ``lo``,
    ``hi``, ``key`` (``core.decay.area_key``), ``net``, ``net_sigma``,
    ``centroid_kev`` (None without calibration), ``source`` ("ROI
    statistics" / "Gaussian fit") and ``label`` (e.g. "ROI 2", "fit peak
    1"). *on_saved* is called after "Save"."""

    def __init__(self, state, area, parent=None, on_saved=None):
        super().__init__(parent)
        self.setWindowTitle(tr("dialog.decay.title"))
        self.setMinimumWidth(560)
        self.state = state
        self.area = dict(area)
        self.path = area["path"]
        self._on_saved = on_saved
        self._loading = True
        self._stamp_user = False      # the timestamp is the user's entry
        self._times = driver.decay_times(state, self.path, None)   # the file's
        self._evaluation = None

        root = QVBoxLayout(self)
        self.info_label = QLabel(self._info_text())
        self.info_label.setWordWrap(True)
        root.addWidget(self.info_label)
        root.addWidget(self._timestamp_box())
        root.addWidget(self._nuclide_box())
        root.addWidget(self._efficiency_box())
        root.addWidget(self._target_box())

        self.result_label = QLabel()
        self.result_label.setObjectName("markerInfo")
        self.result_label.setWordWrap(True)
        self.result_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        root.addWidget(self.result_label)
        self.warning_label = QLabel()
        self.warning_label.setProperty("role", "hint")
        self.warning_label.setWordWrap(True)
        root.addWidget(self.warning_label)
        self.status_label = QLabel()
        self.status_label.setProperty("role", "hint")
        root.addWidget(self.status_label)

        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.copy_btn = bb.addButton(tr("dialog.decay.copy"), QDialogButtonBox.ActionRole)
        self.save_btn = bb.addButton(tr("dialog.decay.save"), QDialogButtonBox.ActionRole)
        self.copy_btn.clicked.connect(self.copy_to_clipboard)
        self.save_btn.clicked.connect(self.save)
        bb.rejected.connect(self.reject)
        root.addWidget(bb)

        try:
            self._prefill()
        except Exception as e:     # never a dialog that cannot open
            self.status_label.setText(tr("dialog.decay.prefill_failed")
                                      % shown(e))
        self._loading = False
        self.update_result()

    # ---------------------------------------------------------------- build
    def _info_text(self):
        a, t = self.area, self._times
        kev = ("" if a.get("centroid_kev") is None
               else tr("dialog.decay.info_centroid") % a["centroid_kev"])
        sigma = "" if a.get("net_sigma") is None else " ± %.1f" % a["net_sigma"]
        dead = (100.0 * (1.0 - t.live_time / t.real_time)
                if t.real_time > 0 else float("nan"))
        note = ""
        if t.live_time > t.real_time:
            # shown as 0, with a note; the rates keep the times (A051)
            dead = 0.0
            note = "<br>" + escape(shown(live_exceeds_real_note(
                os.path.basename(self.path), t.live_time, t.real_time)))
        return (tr("dialog.decay.info")
                % (os.path.basename(self.path), self._label(), a["lo"],
                   a["hi"], kev, a["net"], sigma, self._source(),
                   t.live_time, t.real_time, dead)) + note

    def _source(self):
        """Where the net area comes from, in the current language."""
        source = self.area.get("source", "")
        key = _SOURCE_KEYS.get(source)
        return tr(key) if key else source

    def _label(self):
        return self.area.get("label") or tr("dialog.decay.peak")

    def _dt_edit(self, *slots):
        edit = QDateTimeEdit()
        edit.setTimeZone(QTimeZone.utc())
        edit.setDateTimeRange(_qdt(_FIRST_DT), _qdt(_LAST_DT))
        edit.setDisplayFormat(_DT_FORMAT)
        edit.setCalendarPopup(True)
        for slot in slots + (self.update_result,):
            edit.dateTimeChanged.connect(slot)
        return edit

    def _timestamp_box(self):
        box = QGroupBox(tr("dialog.decay.stamp_group"))
        g = QGridLayout(box)
        self.stamp_edit = self._dt_edit(self._on_stamp_edited)
        self.stamp_edit.setMinimumDateTime(_qdt(_NO_STAMP_DT))
        self.stamp_edit.setSpecialValueText(tr("dialog.decay.no_stamp"))
        self.stamp_start_radio = QRadioButton(tr("dialog.decay.stamp_is_start"))
        self.stamp_end_radio = QRadioButton(tr("dialog.decay.stamp_is_end"))
        group = QButtonGroup(box)
        group.addButton(self.stamp_start_radio)
        group.addButton(self.stamp_end_radio)
        self.stamp_start_radio.setChecked(True)
        self.stamp_end_radio.toggled.connect(self._on_stamp_kind)
        self.stamp_reset_btn = QPushButton(tr("dialog.decay.stamp_from_file"))
        self.stamp_reset_btn.setToolTip(tr("dialog.decay.stamp_from_file_tip"))
        self.stamp_reset_btn.clicked.connect(self.reset_stamp)
        self.stamp_note = QLabel()
        self.stamp_note.setProperty("role", "hint")
        self.stamp_note.setWordWrap(True)
        g.addWidget(self.stamp_edit, 0, 0)
        g.addWidget(self.stamp_start_radio, 0, 1)
        g.addWidget(self.stamp_end_radio, 0, 2)
        g.addWidget(self.stamp_reset_btn, 0, 3)
        g.addWidget(self.stamp_note, 1, 0, 1, 4)
        return box

    def _nuclide_box(self):
        box = QGroupBox(tr("dialog.decay.nuclide"))
        v = QVBoxLayout(box)
        row = QHBoxLayout()
        self.candidate_combo = QComboBox()
        self.candidate_combo.currentIndexChanged.connect(self._on_candidate)
        self.nuclide_combo = QComboBox()
        self.nuclide_combo.addItem(tr("dialog.decay.choose"), _CHOOSE)
        self.nuclide_combo.addItems(sorted(nuclides.load_nuclides()))
        self.nuclide_combo.addItem(tr("dialog.decay.custom"), _CUSTOM)
        self.nuclide_combo.currentIndexChanged.connect(self._on_nuclide)
        self.line_combo = QComboBox()
        self.line_combo.currentIndexChanged.connect(self.update_result)
        row.addWidget(QLabel(tr("dialog.decay.candidates")))
        row.addWidget(self.candidate_combo, 1)
        row.addWidget(QLabel(tr("dialog.decay.nuclide")))
        row.addWidget(self.nuclide_combo)
        row.addWidget(self.line_combo, 1)
        v.addLayout(row)
        self.assign_note = QLabel()
        self.assign_note.setProperty("role", "hint")
        self.assign_note.setWordWrap(True)
        v.addWidget(self.assign_note)
        # A026: own NucDB lines without an intensity are not offered here
        self.own_line_note = QLabel()
        self.own_line_note.setProperty("role", "hint")
        self.own_line_note.setWordWrap(True)
        self.own_line_note.hide()
        v.addWidget(self.own_line_note)

        self.custom_box = QWidget()
        g = QGridLayout(self.custom_box)
        g.setContentsMargins(0, 0, 0, 0)
        self.custom_name = QLineEdit()
        self.custom_name.setPlaceholderText(tr("dialog.decay.custom_name"))
        self.custom_half_life = QLineEdit()
        self.custom_half_life.setPlaceholderText(tr("dialog.decay.custom_half_life"))
        self.custom_unit = QComboBox()
        self.custom_unit.addItems(list(decay.UNITS))
        self.custom_unit.setCurrentText("h")
        self.custom_half_life_sigma = QLineEdit()
        self.custom_half_life_sigma.setPlaceholderText(tr("dialog.decay.sigma_optional"))
        self.custom_p = QLineEdit()
        self.custom_p.setPlaceholderText(tr("dialog.decay.custom_p"))
        self.custom_p_sigma = QLineEdit()
        self.custom_p_sigma.setPlaceholderText(tr("dialog.decay.sigma_optional"))
        self.custom_energy = QLineEdit()
        self.custom_energy.setPlaceholderText(tr("dialog.decay.custom_energy"))
        for w in (self.custom_name, self.custom_half_life,
                  self.custom_half_life_sigma, self.custom_p,
                  self.custom_p_sigma, self.custom_energy):
            w.textChanged.connect(self.update_result)
        self.custom_unit.currentIndexChanged.connect(self.update_result)
        g.addWidget(QLabel(tr("dialog.decay.name")), 0, 0)
        g.addWidget(self.custom_name, 0, 1)
        g.addWidget(QLabel("T½"), 0, 2)
        g.addWidget(self.custom_half_life, 0, 3)
        g.addWidget(self.custom_unit, 0, 4)
        g.addWidget(self.custom_half_life_sigma, 0, 5)
        g.addWidget(QLabel("pγ"), 1, 0)
        g.addWidget(self.custom_p, 1, 1)
        g.addWidget(self.custom_p_sigma, 1, 3)
        g.addWidget(self.custom_energy, 1, 5)
        v.addWidget(self.custom_box)
        self.custom_box.setVisible(False)
        return box

    def _efficiency_box(self):
        box = QGroupBox(tr("dialog.decay.eff_group"))
        h = QHBoxLayout(box)
        self.eff_label = QLabel()
        self.eff_label.setWordWrap(True)
        self.eff_edit = QLineEdit()
        self.eff_edit.setPlaceholderText(tr("dialog.decay.eff_placeholder"))
        self.eff_sigma_edit = QLineEdit()
        self.eff_sigma_edit.setPlaceholderText(tr("dialog.decay.sigma_optional"))
        self.eff_edit.textChanged.connect(self.update_result)
        self.eff_sigma_edit.textChanged.connect(self.update_result)
        h.addWidget(self.eff_label, 2)
        h.addWidget(self.eff_edit, 1)
        h.addWidget(self.eff_sigma_edit, 1)
        return box

    def _target_box(self):
        box = QGroupBox(tr("dialog.decay.target_group"))
        h = QHBoxLayout(box)
        self.target_edit = self._dt_edit()
        h.addWidget(self.target_edit, 1)
        self.target_start_btn = QPushButton(tr("dialog.decay.target_start"))
        self.target_end_btn = QPushButton(tr("dialog.decay.target_end"))
        self.target_now_btn = QPushButton(tr("dialog.decay.target_now"))
        self.target_start_btn.clicked.connect(lambda: self._set_target("start"))
        self.target_end_btn.clicked.connect(lambda: self._set_target("end"))
        self.target_now_btn.clicked.connect(lambda: self._set_target("now"))
        for b in (self.target_start_btn, self.target_end_btn, self.target_now_btn):
            h.addWidget(b)
        return box

    # -------------------------------------------------------------- prefill
    def _prefill(self):
        stored_time = self.state.measurement_time_for(self.path) or {}
        stamp = None
        if stored_time.get("stamp"):
            try:
                stamp = decay.parse_timestamp(stored_time["stamp"])
            except DecayError:
                stamp = None
        if stamp is not None:
            self._stamp_user = True
            self.stamp_end_radio.setChecked(bool(stored_time.get("is_end")))
            self.stamp_edit.setDateTime(_qdt(stamp))
        else:
            self._show_file_stamp()
        target = None
        if stored_time.get("target"):
            try:
                target = decay.parse_timestamp(stored_time["target"])
            except DecayError:
                target = None
        start = self.start_time()
        self.target_edit.setDateTime(_qdt(target or start or datetime.now()))

        line, auto = driver.decay_line(self.state, self.path, self.area["key"],
                                       self.area.get("centroid_kev"))
        self._auto = auto
        self.candidate_combo.addItem("—" if not auto.candidates else
                                     tr("dialog.decay.candidates_within") % (len(auto.candidates),
                                                           nuclides.ASSIGN_TOLERANCE_KEV))
        for m in auto.candidates:
            self.candidate_combo.addItem(
                "%s %.2f keV (Δ%.2f)" % (m.line.nuclide, m.line.energy_kev,
                                        abs(m.delta_kev)))
            self.candidate_combo.setItemData(
                self.candidate_combo.count() - 1,
                nuclides.line_source_text(m.line), Qt.ToolTipRole)
        self.candidate_combo.setEnabled(bool(auto.candidates))
        stored = self.state.assignment_for(self.path, self.area["key"])
        if stored and line is not None:
            note = tr("dialog.decay.note_stored")
        elif auto.unique is not None:
            note = tr("dialog.decay.note_auto") % (
                nuclides.ASSIGN_TOLERANCE_KEV)
        elif auto.ambiguous:
            note = (tr("dialog.decay.note_ambiguous") % len(auto.candidates))
        elif not nuclides.load_nuclides():
            note = (tr("dialog.decay.note_no_library")
                    % (nuclides.library_error() or tr("dialog.decay.database_empty")))
        elif self.area.get("centroid_kev") is None:
            note = tr("dialog.decay.note_no_calibration")
        else:
            note = tr("dialog.decay.note_no_line") % (
                nuclides.ASSIGN_TOLERANCE_KEV)
        self.assign_note.setText(note)
        if line is not None:
            self.set_line(line)
        if stored:
            if stored.get("efficiency") is not None:
                self.eff_edit.setText(repr(stored["efficiency"]))
            if stored.get("efficiency_sigma") is not None:
                self.eff_sigma_edit.setText(repr(stored["efficiency_sigma"]))

    def _show_file_stamp(self):
        start = self._times.start
        if start is not None and start <= _NO_STAMP_DT:
            start, problem = None, (tr("dialog.decay.stamp_before_1900"))
        else:
            problem = shown(self._times.problem
                            or tr("dialog.decay.no_timestamp"))
        self._loading_stamp(lambda: self.stamp_edit.setDateTime(
            _qdt(self._stamp_display(start)) if start else _qdt(_NO_STAMP_DT)))
        self.stamp_note.setText(
            tr("dialog.decay.stamp_from_date_mea") if start else problem)

    def _stamp_display(self, start):
        if self.stamp_end_radio.isChecked():
            return decay.add_seconds(start, self._times.real_time) or start
        return start

    def _loading_stamp(self, fn):
        was = self._loading
        self._loading = True
        try:
            fn()
        finally:
            self._loading = was

    # -------------------------------------------------------------- reading
    def stamp(self):
        """``(datetime or None, is_end)`` of the timestamp field."""
        value = _py(self.stamp_edit.dateTime())
        if value <= _NO_STAMP_DT:
            return None, self.stamp_end_radio.isChecked()
        return value, self.stamp_end_radio.isChecked()

    def start_time(self):
        """The start of the measurement the dialog computes with (None:
        no timestamp, or one that leaves the calendar)."""
        value, is_end = self.stamp()
        if value is None:
            return None
        try:
            return decay.start_from_stamp(value, self._times.real_time, is_end)
        except DecayError:
            return None

    def target_time(self):
        return _py(self.target_edit.dateTime())

    def nuclide_choice(self):
        """The choice of the nuclide list: ``_CHOOSE``, ``_CUSTOM`` (the
        data of those two items — their texts follow the language) or the
        name of a nuclide."""
        data = self.nuclide_combo.currentData()
        if data in (_CHOOSE, _CUSTOM):
            return data
        return self.nuclide_combo.currentText()

    def line(self):
        """The chosen :class:`LineData`; raises ValueError with the reason
        when there is none (yet)."""
        name = self.nuclide_choice()
        if name == _CHOOSE:
            raise ValueError(tr("dialog.decay.choose_nuclide"))
        if name == _CUSTOM:
            hl = _number(self.custom_half_life.text())
            if hl is None:
                raise ValueError(tr("dialog.decay.enter_half_life"))
            p = _number(self.custom_p.text())
            if p is not None and p > 100:
                raise ValueError(tr("dialog.decay.p_at_most_100"))
            return LineData(self.custom_name.text().strip() or "Custom", hl,
                            self.custom_unit.currentText(),
                            _number(self.custom_half_life_sigma.text(), False),
                            _number(self.custom_energy.text()), p,
                            _number(self.custom_p_sigma.text(), False),
                            library=False)
        line = self.line_combo.currentData()
        if line is None:
            raise ValueError(tr("dialog.decay.choose_line"))
        return nuclides.line_data(line)

    def entered_efficiency(self):
        """``(eps, sigma)`` typed in the dialog, ``(None, None)`` when
        empty; ValueError for an unusable entry."""
        eps = _number(self.eff_edit.text())
        sigma = _number(self.eff_sigma_edit.text(), False)
        return eps, (sigma if eps is not None else None)

    # -------------------------------------------------------------- reacting
    def set_line(self, line):
        """Select *line* (``LineData``) in the nuclide widgets."""
        if line.library:
            self.nuclide_combo.setCurrentText(line.name)
            for i in range(self.line_combo.count()):
                gl = self.line_combo.itemData(i)
                if gl is not None and abs(gl.energy_kev - line.energy_kev) < 1e-6:
                    self.line_combo.setCurrentIndex(i)
        else:
            self.nuclide_combo.setCurrentIndex(
                self.nuclide_combo.findData(_CUSTOM))
            self.custom_name.setText(line.name)
            self.custom_half_life.setText(repr(line.half_life))
            self.custom_unit.setCurrentText(line.unit)
            for edit, value in ((self.custom_half_life_sigma, line.half_life_sigma),
                                (self.custom_p, line.p_gamma_pct),
                                (self.custom_p_sigma, line.p_gamma_sigma_pct),
                                (self.custom_energy, line.energy_kev)):
                edit.setText("" if value is None else repr(value))

    def _on_candidate(self, index):
        if index <= 0 or index > len(self._auto.candidates):
            return
        self.set_line(nuclides.line_data(self._auto.candidates[index - 1].line))

    def _on_nuclide(self, _index=None):
        name = self.nuclide_choice()
        self.custom_box.setVisible(name == _CUSTOM)
        self.line_combo.blockSignals(True)
        self.line_combo.clear()
        nuc = nuclides.load_nuclides().get(name)
        if nuc is not None:
            best, best_d = 0, None
            centroid = self.area.get("centroid_kev")
            for i, gl in enumerate(nuc.lines):
                self.line_combo.addItem("%.3f keV · %.4g %%" % (gl.energy_kev,
                                                               gl.intensity_pct), gl)
                self.line_combo.setItemData(i, nuclides.line_source_text(gl),
                                            Qt.ToolTipRole)
                d = (abs(gl.energy_kev - centroid) if centroid is not None
                     else -gl.intensity_pct)
                if best_d is None or d < best_d:
                    best, best_d = i, d
            self.line_combo.setCurrentIndex(best)
        self.line_combo.setEnabled(nuc is not None)
        self.line_combo.blockSignals(False)
        hidden = ([l for l in nuclides.own_lines(name)
                   if l.intensity_pct is None] if nuc is not None else [])
        self.own_line_note.setText(labels.NUCLIDES["decay_hidden"] % ", ".join(
            "%.3f" % l.energy_kev for l in hidden) if hidden else "")
        self.own_line_note.setVisible(bool(hidden))
        self.update_result()

    def _on_stamp_edited(self, *_):
        if self._loading:
            return
        self._stamp_user = self.stamp()[0] is not None
        self.stamp_note.setText(tr("dialog.decay.stamp_user") if self._stamp_user
                                else shown(self._times.problem
                                           or tr("dialog.decay.no_timestamp")))

    def _on_stamp_kind(self, _checked=None):
        """Start <-> end. A timestamp from the file: the field switches to
        the other end of the SAME measurement (± real time), the numbers stay
        the same. A timestamp the user typed keeps its text and
        only changes its meaning — "this is the end" really means the typed
        time is the end."""
        if self._loading:
            return
        value = _py(self.stamp_edit.dateTime())
        if value > _NO_STAMP_DT and not self._stamp_user:
            shift = self._times.real_time
            moved = decay.add_seconds(
                value, shift if self.stamp_end_radio.isChecked() else -shift)
            if moved is not None:
                self._loading_stamp(lambda: self.stamp_edit.setDateTime(_qdt(moved)))
        self.update_result()

    def reset_stamp(self):
        """Back to ``$DATE_MEA`` (the user's timestamp is dropped on Save)."""
        self._stamp_user = False
        self._show_file_stamp()
        self.update_result()

    def _set_target(self, which):
        start = self.start_time()
        if which == "now":
            when = datetime.now().replace(microsecond=0)
        elif start is None:
            self.status_label.setText(tr("dialog.decay.no_stamp_yet"))
            return
        elif which == "start":
            when = start
        else:
            when = decay.add_seconds(start, self._times.real_time)
            if when is None:
                self.status_label.setText(tr("dialog.decay.end_outside"))
                return
        self.target_edit.setDateTime(_qdt(when))

    # -------------------------------------------------------------- result
    def evaluate(self):
        """``driver.decay_evaluate`` for the dialog's present entries;
        raises ValueError/DecayError with the reason when it cannot."""
        line = self.line()
        eps, eps_sigma = self.entered_efficiency()
        stamp, is_end = self.stamp()
        if stamp is None:
            # the field asks for a timestamp: compute WITHOUT a start, never
            # silently with the file's date
            stamp = driver.NO_TIMESTAMP
        return driver.decay_evaluate(
            self.state, self.path, self.area["net"], self.area.get("net_sigma"),
            line, self.target_time(), stamp=stamp, stamp_is_end=is_end,
            efficiency=eps, efficiency_sigma=eps_sigma,
            centroid_kev=self.area.get("centroid_kev"))

    def update_result(self, *_):
        if self._loading:
            return
        self.status_label.setText("")
        try:
            line = self.line()
            ev = self.evaluate()
            self._evaluation = (line, ev)
            text = self.result_text()
        except Exception as e:
            # ANY failure clears the result — never stale numbers
            self._evaluation = None
            if not isinstance(e, (ValueError, DecayError)):
                e = tr("dialog.decay.could_not_compute") % (e,)
            self.result_label.setText("—  %s" % shown(e))
            self.warning_label.setText("")
            self._update_eff_label(None)
            return
        self._update_eff_label(ev)
        self.result_label.setText(text.replace("\n", "<br>"))
        self.warning_label.setText(shown(ev["result"].warning or ""))

    def _update_eff_label(self, ev):
        if ev is None:
            self.eff_label.setText("")
            return
        eps, sigma, text = ev["efficiency"]
        if eps is None:
            self.eff_label.setText(tr("dialog.decay.eff_unknown") % shown(text))
        else:
            self.eff_label.setText("ε = %.6g%s (%s)" % (
                eps, "" if sigma is None else " ± %.2g" % sigma, shown(text)))

    def result_text(self):
        """The result as plain text (also what "Copy" puts on the
        clipboard); empty when there is none."""
        if self._evaluation is None:
            return ""
        line, ev = self._evaluation
        res, times = ev["result"], ev["times"]
        start, is_end = self.start_time(), self.stamp()[1]
        a = self.area
        hl = "%g %s" % (line.half_life, line.unit)
        if line.half_life_sigma is not None:
            hl += " ± %g %s" % (line.half_life_sigma, line.unit)
        source = None
        if line.library:      # A025: the display form and source from NucDB
            nuc = nuclides.load_nuclides().get(line.name)
            gl = nuclides.find_line(line.name, line.energy_kev)
            if nuc is not None and nuc.half_life_text:
                hl = nuc.half_life_text
            if gl is not None:
                source = nuclides.line_source_text(gl)
        p = (tr("dialog.decay.p_unknown") if line.p_gamma_pct is None else "pγ = %g %%%s" % (
            line.p_gamma_pct, "" if line.p_gamma_sigma_pct is None
            else " ± %g %%" % line.p_gamma_sigma_pct))
        energy = "" if line.energy_kev is None else " %.3f keV" % line.energy_kev
        lines = [
            tr("dialog.decay.r_spectrum") % (os.path.basename(self.path),
                                                  self._label(), a["lo"], a["hi"]),
            tr("dialog.decay.r_net_area") % (
                a["net"], "" if a.get("net_sigma") is None else " ± %.3g" % a["net_sigma"],
                self._source(), times.live_time, times.real_time),
            tr("dialog.decay.r_nuclide") % (
                line.name, tr("dialog.decay.r_custom") if not line.library else "", energy, hl, p),
        ]
        if source:
            lines.append(tr("dialog.decay.r_nuclide_data") % source)
        if start is None and self.stamp()[0] is not None:
            # a timestamp as the END whose start leaves the calendar (absurd
            # real time): say that, not "no timestamp" (A008)
            lines.append(tr("dialog.decay.r_start_outside"))
        elif start is None:
            lines.append(tr("dialog.decay.r_start_none"))
        else:
            end = decay.add_seconds(start, times.real_time)
            lines.append(tr("dialog.decay.r_start_end") % (
                _fmt_time(start),
                tr("dialog.decay.r_outside_calendar") if end is None
                else _fmt_time(end),
                tr("dialog.decay.r_given_end") if is_end else tr("dialog.decay.r_given_start"),
                "" if self._stamp_user else tr("dialog.decay.r_from_date_mea")))
        lines.append(tr("dialog.decay.r_factor") % res.factor)
        eps, eps_sigma, eps_text = ev["efficiency"]
        eps_text = shown(eps_text)
        lines.append(tr("dialog.decay.r_efficiency") % (
            tr("dialog.decay.r_unknown") % eps_text if eps is None else "%.6g%s (%s)" % (
                eps, "" if eps_sigma is None else " ± %.2g" % eps_sigma, eps_text)))
        notes = [None if n is None else shown(n) for n in res.notes]
        rows = [(tr("dialog.decay.r_at_start"), res.rate_start, res.activity_start, notes[0]),
                (tr("dialog.decay.r_at_end"), res.rate_end, res.activity_end, notes[1])]
        if ev["target_ok"]:
            rows.append((tr("dialog.decay.r_at_target") % _fmt_time(ev["target"]), res.rate_target,
                         res.activity_target, notes[2]))
        # each time on its own (A008): a target that cannot be
        # represented or a rate that decayed away touches only that line
        for label, rate, act, note in rows:
            if rate is None:
                text = tr("dialog.decay.r_not_representable") % note
            else:
                text = _rate_text(rate) + ("" if note is None or act is not None
                                           else " (%s)" % note)
            lines.append(tr("dialog.decay.r_rate") % (label, text))
        for label, rate, act, note in rows:
            if act is not None:
                text = decay.format_with_prefix(act, "Bq")
                if note:
                    text += " (%s)" % note
            else:
                text = tr("dialog.decay.r_not_determinable") % shown(
                    res.activity_note or note)
            lines.append(tr("dialog.decay.r_activity") % (label, text))
        if res.warning:
            lines.append(tr("dialog.decay.r_note") + shown(res.warning))
        return "\n".join(lines)

    # -------------------------------------------------------------- actions
    def copy_to_clipboard(self):
        text = self.result_text()
        if not text:
            self.status_label.setText(tr("dialog.decay.nothing_to_copy"))
            return
        QApplication.clipboard().setText(text)
        self.status_label.setText(tr("dialog.decay.copied"))

    def save(self):
        """Store the assignment (spectrum + peak area) and the timestamp /
        target (spectrum) — state and config file (one write)."""
        try:
            line = self.line()
            eps, eps_sigma = self.entered_efficiency()
        except ValueError as e:
            self.status_label.setText(tr("dialog.decay.not_saved") % shown(e))
            return False
        if line.library:
            entry = nuclides.library_assignment(
                nuclides.find_line(line.name, line.energy_kev))
        else:
            entry = decay.custom_assignment(line)
        if eps is not None:
            entry["efficiency"] = eps
            if eps_sigma is not None:
                entry["efficiency_sigma"] = eps_sigma
        entry = decay.clean_assignment(entry)
        self.state.set_assignment(self.path, self.area["key"], entry)
        stamp, is_end = self.stamp()
        self.state.set_measurement_time(self.path, decay.clean_measurement_time({
            "stamp": decay.format_timestamp(stamp) if (self._stamp_user and stamp)
            else None,
            "is_end": bool(is_end and self._stamp_user),
            "target": decay.format_timestamp(self.target_time())}))
        # the last target also as the setting "Auto decay correction" uses
        # for spectra without a target of their own (A031)
        self.state.set("decay_target",
                       decay.format_timestamp(self.target_time()))
        config_bridge.set_decay(self.state)
        self.status_label.setText(tr("dialog.decay.saved") % (
            os.path.basename(self.path), self._label()))
        if self._on_saved is not None:
            self._on_saved()
        return True
