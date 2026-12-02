"""Nuclide library and own NucDB lines (A026) for the modern GUI.

* :class:`NuclideLibraryDialog` — Analysis > "Nuclide library…": search all
  NucDB nuclides (``db.nuclides(stable=False)``, T½ >= 1 s, name/element),
  add them to the library, remove, reset to the default. Own entries of the
  shared user database are marked ("own entry", "own half-life"); for the
  selected nuclide its own lines can be removed and an own half-life can be
  stored (``nucdb.units.parse_quantity`` input).
* :class:`AddPeakDialog` — "Add peak to nuclide…" of the ROI card and the
  ROI panel: nuclide (search, proposals from ``find_gammas``), energy ± σ
  from the ROI's fit/centroid, intensity optional, note
  "plotSPE, <spectrum>" — written with ``db.user.add_gamma``.

Everything written goes into the SHARED user database of all tools: only
after :func:`confirm_shared_write` (a Yes/No question, "No" by default).
Errors (an unusable entry, a busy database: "please try again") are shown
in the dialog, never as a box. The numbers come from ``core.nuclides`` and
``driver.roi_peak_energy``; nothing is computed here.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QCompleter, QDialog, QDialogButtonBox, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QVBoxLayout,
)

from plotspe.core import nuclides

from plotspe import i18n
from plotspe.i18n import tr

from . import labels

T = labels.NUCLIDES


def confirm_shared_write(parent, text):
    """Ask before anything is written into the shared user database; "No"
    is the default answer. Tests replace this function."""
    answer = QMessageBox.question(
        parent, T["confirm_title"], text,
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return answer == QMessageBox.Yes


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


def _entry_text(entry):
    mark = {"own entry": T["own_entry"],
            "own half-life": T["own_half_life"]}.get(entry.own_mark)
    return "%s   %s%s" % (entry.name, entry.half_life_text or "",
                          "   · " + mark if mark else "")


# --------------------------------------------------------------------------- #
# Analysis > Nuclide library…
# --------------------------------------------------------------------------- #
class NuclideLibraryDialog(QDialog):
    """Choose the library's nuclides. ``library`` holds the chosen names
    (in order) — the window stores them when the dialog is accepted. Own
    lines and an own half-life are written at once (after confirmation):
    they belong to the shared database, not to the library setting."""

    def __init__(self, library, parent=None, notify=None):
        super().__init__(parent)
        self.setWindowTitle(T["library_title"])
        self.library = list(library)
        self._notify = notify or (lambda text: None)
        try:
            self._entries = list(nuclides.available_nuclides())
            error = None
        except nuclides.NuclideDataError as e:
            self._entries, error = [], i18n.shown(e)
        self._by_name = {e.name: e for e in self._entries}

        v = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel(T["search"]))
        self.search = QLineEdit()
        self.search.setPlaceholderText(T["search_placeholder"])
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        row.addWidget(self.search, 1)
        self.count_label = QLabel()
        row.addWidget(self.count_label)
        v.addLayout(row)

        lists = QGridLayout()
        lists.addWidget(QLabel(T["available"]), 0, 0)
        lists.addWidget(QLabel(T["library"]), 0, 2)
        self.available_list = QListWidget()
        self.available_list.setSelectionMode(QListWidget.ExtendedSelection)
        for entry in self._entries:
            item = QListWidgetItem(_entry_text(entry))
            item.setData(Qt.UserRole, entry.name)
            self.available_list.addItem(item)
        self.available_list.itemDoubleClicked.connect(lambda _i: self._add())
        self.available_list.currentItemChanged.connect(
            lambda item, _old: self._show_details(item))
        self.library_list = QListWidget()
        self.library_list.setSelectionMode(QListWidget.ExtendedSelection)
        self.library_list.itemDoubleClicked.connect(lambda _i: self._remove())
        self.library_list.currentItemChanged.connect(
            lambda item, _old: self._show_details(item))
        lists.addWidget(self.available_list, 1, 0)
        lists.addWidget(self.library_list, 1, 2)
        buttons = QVBoxLayout()
        buttons.addStretch(1)
        self.add_btn = QPushButton(T["add"])
        self.add_btn.clicked.connect(self._add)
        self.remove_btn = QPushButton(T["remove"])
        self.remove_btn.clicked.connect(self._remove)
        self.reset_btn = QPushButton(T["reset"])
        self.reset_btn.setToolTip(T["reset_tip"])
        self.reset_btn.clicked.connect(self._reset)
        for b in (self.add_btn, self.remove_btn, self.reset_btn):
            buttons.addWidget(b)
        buttons.addStretch(1)
        lists.addLayout(buttons, 1, 1)
        v.addLayout(lists, 1)

        box = QGroupBox(T["details"])
        g = QGridLayout(box)
        self.details = QLabel()
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        g.addWidget(self.details, 0, 0, 1, 3)
        g.addWidget(QLabel(T["own_lines"]), 1, 0, 1, 3)
        self.own_lines_list = QListWidget()
        self.own_lines_list.setMaximumHeight(90)
        g.addWidget(self.own_lines_list, 2, 0, 1, 2)
        self.remove_line_btn = QPushButton(T["remove_line"])
        self.remove_line_btn.clicked.connect(self._remove_own_line)
        g.addWidget(self.remove_line_btn, 2, 2, Qt.AlignTop)
        g.addWidget(QLabel(T["own_half_life_label"]), 3, 0)
        self.half_life_edit = QLineEdit()
        self.half_life_edit.setPlaceholderText(T["own_half_life_placeholder"])
        g.addWidget(self.half_life_edit, 3, 1)
        self.half_life_btn = QPushButton(T["save_half_life"])
        self.half_life_btn.clicked.connect(self._store_half_life)
        g.addWidget(self.half_life_btn, 3, 2)
        g.addWidget(_hint(T["shared"]), 4, 0, 1, 3)
        v.addWidget(box)

        self.message = _hint(error or "")
        v.addWidget(self.message)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

        self._fill_library()
        self._filter()
        self._show_details(None)
        self.resize(760, 640)

    def accept(self):
        """OK — but not with an empty library (A026): that is no
        setting plotSPE can keep (it would silently become the default), so
        the dialog says so and stays open."""
        if not self.library:
            self._say(T["library_empty"])
            return
        super().accept()

    # ---------------------------------------------------------------- lists
    def _filter(self, *_):
        found = {e.name for e in nuclides.search_nuclides(
            self.search.text(), self._entries)}
        for i in range(self.available_list.count()):
            item = self.available_list.item(i)
            item.setHidden(item.data(Qt.UserRole) not in found)
        self.count_label.setText(T["count"] % (len(found), len(self._entries)))

    def visible_names(self):
        """The names the search shows (in order)."""
        return [self.available_list.item(i).data(Qt.UserRole)
                for i in range(self.available_list.count())
                if not self.available_list.item(i).isHidden()]

    def _fill_library(self):
        self.library_list.clear()
        for name in self.library:
            entry = self._by_name.get(name)
            item = QListWidgetItem(_entry_text(entry) if entry is not None
                                   else "%s   (%s)" % (name, T["not_in_db"]))
            item.setData(Qt.UserRole, name)
            self.library_list.addItem(item)

    def _selected(self, widget):
        return [i.data(Qt.UserRole) for i in widget.selectedItems()
                if not i.isHidden()]

    def add_names(self, names):
        for name in names:
            if name not in self.library:
                self.library.append(name)
        self._fill_library()

    def remove_names(self, names):
        self.library = [n for n in self.library if n not in set(names)]
        self._fill_library()

    def _add(self):
        self.add_names(self._selected(self.available_list))

    def _remove(self):
        self.remove_names(self._selected(self.library_list))

    def _reset(self):
        self.library = list(nuclides.DEFAULT_LIBRARY)
        self._fill_library()

    # -------------------------------------------------------------- details
    def current_name(self):
        return self._current

    def _show_details(self, item):
        self._current = None if item is None else item.data(Qt.UserRole)
        name = self._current
        self.own_lines_list.clear()
        enabled = name is not None and name in self._by_name
        for w in (self.half_life_edit, self.half_life_btn):
            w.setEnabled(enabled)
        if not enabled:
            self.details.setText(name or "")
            self.remove_line_btn.setEnabled(False)
            return
        entry = self._by_name[name]
        chain = nuclides.nuclide_chain(name)
        nuc = nuclides.load_nuclides().get(name)
        parts = ["%s — T½ %s" % (name, entry.half_life_text)]
        if entry.own_mark:
            parts.append({"own entry": T["own_entry"],
                          "own half-life": T["own_half_life"]}[entry.own_mark])
        parts.append(T["chain"] % chain if chain else T["no_chain"])
        if nuc is not None:
            parts.append(T["lines"] % len(nuc.lines))
        self.details.setText(" · ".join(parts))
        for line in nuclides.own_lines(name):
            text = "%.3f keV" % line.energy_kev
            if line.energy_sigma_kev is not None:
                text += " ± %.3f" % line.energy_sigma_kev
            text += ("   %.4g %%" % line.intensity_pct
                     if line.intensity_pct is not None
                     else "   " + T["own_line_no_intensity"])
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, line.energy_kev)
            item.setToolTip(nuclides.line_source_text(line))
            self.own_lines_list.addItem(item)
        self.remove_line_btn.setEnabled(self.own_lines_list.count() > 0)

    def _say(self, text):
        self.message.setText(text)

    def _reread(self):
        """After a write: the nuclide list again (marks may have changed)."""
        name = self._current
        try:
            self._entries = list(nuclides.available_nuclides())
        except nuclides.NuclideDataError:
            pass
        self._by_name = {e.name: e for e in self._entries}
        for i in range(self.available_list.count()):
            item = self.available_list.item(i)
            entry = self._by_name.get(item.data(Qt.UserRole))
            if entry is not None:
                item.setText(_entry_text(entry))
        self._fill_library()
        self._current = name
        fake = QListWidgetItem()
        fake.setData(Qt.UserRole, name)
        self._show_details(fake)

    def _remove_own_line(self):
        name = self._current
        item = self.own_lines_list.currentItem() or (
            self.own_lines_list.item(0)
            if self.own_lines_list.count() == 1 else None)
        if name is None or item is None:
            return
        energy = item.data(Qt.UserRole)
        if not confirm_shared_write(self, T["confirm_remove"] % (
                energy, name, T["shared"])):
            self._say(T["not_written"])
            return
        try:
            nuclides.remove_own_line(name, energy)
        except (ValueError, nuclides.NuclideDataError) as e:
            self._say(i18n.shown(e))
            return
        text = T["line_removed"] % (energy, name)
        self._say(text)
        self._notify(text)
        self._reread()

    def _store_half_life(self):
        name = self._current
        text = self.half_life_edit.text().strip()
        if name is None or not text:
            return
        try:
            seconds, _sigma = nuclides.parse_half_life(text)
        except ValueError as e:
            self._say(i18n.shown(e))
            return
        from nucdb import units
        shown = "%s (= %s)" % (text, units.format_time(seconds, "auto"))
        if not confirm_shared_write(self, T["confirm_half_life"] % (
                shown, name, T["shared"])):
            self._say(T["not_written"])
            return
        try:
            nuclides.set_own_half_life(name, text)
        except (ValueError, nuclides.NuclideDataError) as e:
            self._say(i18n.shown(e))
            return
        message = T["half_life_stored"] % name
        self._say(message)
        self._notify(message)
        self.half_life_edit.clear()
        self._reread()


# --------------------------------------------------------------------------- #
# ROI card / ROI panel > Add peak to nuclide…
# --------------------------------------------------------------------------- #
class AddPeakDialog(QDialog):
    """Store a found peak as an own line of a nuclide (INTEGRATION 2.2
    point 7). *row*: the ROI (``driver.roi_analysis`` row), *energy*: the
    proposal of ``driver.roi_peak_energy``, *candidates*: the peak's
    possible nuclides (``nuclides.peak_candidates``). After a successful
    write ``written`` holds the record and the dialog is accepted."""

    def __init__(self, row, energy, candidates, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T["add_peak_title"])
        self.row = row
        self.written = None
        kind = tr("main.card.user_roi") if row.get("user") else "ROI"
        v = QVBoxLayout(self)
        v.addWidget(QLabel("%s — %s %d, %s" % (
            os.path.basename(row["path"]), kind, row["roi_index"] + 1,
            T["from_fit"] if energy["source"] == "Gaussian fit"
            else T["from_centroid"])))

        g = QGridLayout()
        g.addWidget(QLabel(T["nuclide"]), 0, 0)
        self.nuclide_combo = QComboBox()
        self.nuclide_combo.setEditable(True)
        self.nuclide_combo.setInsertPolicy(QComboBox.NoInsert)
        self.nuclide_combo.setToolTip(T["nuclide_tip"])
        proposals = []
        for c in candidates:
            if c.nuclide and c.nuclide not in proposals:
                proposals.append(c.nuclide)
        for c in candidates:
            if c.nuclide in proposals and self.nuclide_combo.findData(
                    c.nuclide) < 0:
                self.nuclide_combo.addItem(c.text, c.nuclide)
                self.nuclide_combo.setItemData(
                    self.nuclide_combo.count() - 1,
                    nuclides.candidate_source_text(c), Qt.ToolTipRole)
        try:
            names = [e.name for e in nuclides.available_nuclides()]
        except nuclides.NuclideDataError:
            names = []
        completer = QCompleter(names, self.nuclide_combo)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        self.nuclide_combo.setCompleter(completer)
        best = [c for c in candidates if c.kind == "decay" and c.nuclide]
        self.nuclide_combo.setEditText(best[0].nuclide if best else "")
        g.addWidget(self.nuclide_combo, 0, 1, 1, 3)

        g.addWidget(QLabel(T["energy"]), 1, 0)
        self.energy_edit = QLineEdit("%.3f" % energy["energy_kev"])
        g.addWidget(self.energy_edit, 1, 1)
        g.addWidget(QLabel(T["energy_sigma"]), 1, 2)
        sigma = energy.get("sigma_kev")
        self.sigma_edit = QLineEdit("" if sigma is None else "%.3f" % sigma)
        g.addWidget(self.sigma_edit, 1, 3)
        g.addWidget(QLabel(T["intensity"]), 2, 0)
        self.intensity_edit = QLineEdit()
        self.intensity_edit.setPlaceholderText(T["intensity_placeholder"])
        self.intensity_edit.setToolTip(T["intensity_tip"])
        self.intensity_edit.textChanged.connect(self._update_hint)
        g.addWidget(self.intensity_edit, 2, 1)
        g.addWidget(QLabel(T["note"]), 3, 0)
        self.note_edit = QLineEdit(nuclides.own_line_note(row["path"]))
        g.addWidget(self.note_edit, 3, 1, 1, 3)
        v.addLayout(g)

        v.addWidget(_hint(T["shared"]))
        self.intensity_hint = _hint(T["no_intensity"])
        v.addWidget(self.intensity_hint)
        self.message = _hint()
        v.addWidget(self.message)
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.ok_btn = bb.addButton(T["add_peak_ok"],
                                   QDialogButtonBox.AcceptRole)
        bb.accepted.connect(self.add)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._update_hint()

    def _update_hint(self, *_):
        self.intensity_hint.setVisible(not self.intensity_edit.text().strip())

    def nuclide_text(self):
        text = self.nuclide_combo.currentText().strip()
        index = self.nuclide_combo.findText(text)
        data = self.nuclide_combo.itemData(index) if index >= 0 else None
        return data or text

    def add(self):
        """Check the entry, ask, write; errors are shown in the dialog."""
        self.message.setText("")
        name = nuclides.canonical_nuclide(self.nuclide_text())
        if name is None:
            self.message.setText(T["unknown_nuclide"]
                                 % (self.nuclide_text() or "—"))
            return False
        values = {}
        for key, edit, label in (("energy", self.energy_edit, T["energy"]),
                                 ("sigma", self.sigma_edit,
                                  T["energy_sigma"])):
            try:
                values[key] = _number(edit.text())
            except ValueError:
                self.message.setText(T["bad_number"] % label)
                return False
        if values["energy"] is None:
            self.message.setText(T["bad_number"] % T["energy"])
            return False
        energy = "%.3f keV" % values["energy"]
        if values["sigma"] is not None:
            energy += " ± %.3f" % values["sigma"]
        intensity = self.intensity_edit.text().strip()
        what = "%s%s" % (energy, ", %s %%" % intensity.rstrip("% ")
                         if intensity else "")
        if not confirm_shared_write(self, T["confirm_add"] % (
                what, name, T["shared"], name)):
            self.message.setText(T["not_written"])
            return False
        try:
            self.written = nuclides.add_own_line(
                name, values["energy"], values["sigma"], intensity or None,
                note=self.note_edit.text().strip() or None)
        except (ValueError, nuclides.NuclideDataError) as e:
            self.message.setText(i18n.shown(e))
            return False
        self.nuclide = name
        self.accept()
        return True
