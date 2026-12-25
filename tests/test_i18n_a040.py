"""A040 — language: the dialogs in English and German.

What is checked here (offscreen):

- every dialog of the program, opened from the window as the user opens it
  (Plot settings, Automation at start, Batch evaluation, Nuclide library,
  Add peak to nuclide, Energy calibration, Efficiency curve, Peak fit,
  Activity / count rate at time, Metadata) and the file, colour and input
  dialogs the window and the dialogs ask with: opened after View >
  Language > Deutsch it shows German texts — a text that is the same in
  both languages must be the same in the catalogue too (ROI, FWHM, keV …)
  or no word at all; switched back, exactly the English texts of before;
- the dialogs are modal (opened with exec): the language cannot change
  while one is open, so the next one opened is the one that must follow —
  and does;
- lists in the dialogs show the word of the language, the configuration
  stores the English value: a German session stores what an English one
  stores (Plot settings, Automation at start, Batch evaluation);
- the standard buttons (OK, Cancel …) follow the language too (Qt's own
  translation, installed with the language);
- no German literal and no English UI literal is left in the converted
  dialog code.

All config files live in the hermetic per-test folder (conftest.py)."""
import ast
import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe import i18n
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow
from tests.test_ui_layout_a027 import make_win, qapp  # noqa: F401

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EN, DE = i18n.CATALOGS["en"], i18n.CATALOGS["de"]


@pytest.fixture(autouse=True)
def _english_again():
    """The language is global: every test leaves English behind — and no
    Qt translation on the shared application (the switch installs one)."""
    from plotspe.gui_modern.app import install_qt_translation
    i18n.set_language("en")
    yield
    i18n.set_language("en")
    install_qt_translation("en")


# --------------------------------------------------------------------------- #
# Opening every dialog as the user does
# --------------------------------------------------------------------------- #
def _spectrum(folder):
    """The synthetic spectrum of the decay tests: calibrated (E = ch keV),
    two ROIs, a measurement date, peaks at 661.7 and 122.06 keV."""
    from tests.test_decay_gui import _write
    return _write(os.path.join(str(folder), "tc.spe"))


def _state(path):
    return GuiState(rows=[SpectrumRow(file_path=path)],
                    settings=dict(P.EXTRA_CONFIG[0], outputname="out",
                                  displayroi=True))


class _Asked:
    """The static dialogs (file, colour, input, message) replaced: each call
    records its texts and answers "cancelled"."""

    def __init__(self):
        self.calls = []

    def record(self, kind, *texts):
        self.calls.append((kind,) + tuple(t for t in texts
                                         if isinstance(t, str)))


def _catch_dialogs(win, monkeypatch, catch_exec=True):
    """win._exec_dialog collects the dialogs instead of running them (not
    with *catch_exec* False); the static Qt dialogs record their texts and
    answer "cancelled"."""
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import (QColorDialog, QFileDialog, QInputDialog,
                                   QMessageBox)
    dialogs, asked = [], _Asked()
    if catch_exec:
        monkeypatch.setattr(win, "_exec_dialog",
                            lambda dlg: dialogs.append(dlg) or 0)

    def files(kind, empty):
        def ask(parent, *texts, **kw):
            asked.record(kind, *texts)
            return empty
        return staticmethod(ask)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", files("open", ([], "")))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", files("open", ("", "")))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", files("save", ("", "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", files("dir", ""))
    monkeypatch.setattr(QColorDialog, "getColor",
                        staticmethod(lambda cur, parent, title, *a:
                                     asked.record("colour", title) or QColor()))
    monkeypatch.setattr(QInputDialog, "getInt",
                        staticmethod(lambda parent, title, label, *a:
                                     asked.record("int", title, label) or (0, False)))
    monkeypatch.setattr(QInputDialog, "getText",
                        staticmethod(lambda parent, title, label, *a, **k:
                                     asked.record("text", title, label) or ("", False)))
    monkeypatch.setattr(QInputDialog, "getItem",
                        staticmethod(lambda parent, title, label, *a, **k:
                                     asked.record("item", title, label) or ("", False)))
    for name in ("warning", "critical", "information", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(
            lambda *a, **k: QMessageBox.No))
    return dialogs, asked


def _open_every_dialog(win, monkeypatch):
    """{name: dialog} of every dialog of the window, and the texts the
    static dialogs were asked with — in a fixed order."""
    from plotspe.gui_modern import config_bridge
    from plotspe.gui_modern.app import _decay_area_from_roi
    dialogs, asked = _catch_dialogs(win, monkeypatch)
    path = win.state.rows[0].file_path
    config_bridge.save_session("s1", win.state)
    roi = next(r for r in driver.roi_analysis(win.state)
               if r["path"] == path and r["lo"] == 650)
    opened = {}

    def take(name, open_it):
        before = len(dialogs)
        open_it()
        assert len(dialogs) == before + 1, name
        opened[name] = dialogs[-1]

    take("plot_settings", win._open_settings)
    take("automation", win._open_automation_dialog)
    take("batch_eval", win._open_batch_eval)
    take("nuclide_library", win._open_nuclide_library)
    take("add_peak", lambda: win._act_add_peak_line(roi))
    win.table.table.selectRow(0)
    take("energy_cal", win._open_energy_cal)
    take("efficiency", win._open_efficiency)
    win._set_marker(662)
    take("peak_fit", win._fit_peak_at_marker)
    take("decay", lambda: win._open_decay(_decay_area_from_roi(roi)))
    take("metadata", win._act_metadata)
    # the static dialogs of the window, the table and the dialogs
    win._add_spectra_dialog()
    win._act_rebin()
    win._save_session()
    win._load_session()
    win._load_config_dialog()
    win._save_config_as()
    win._act_convert_chn()
    win._act_convert_spe()
    win._pick_roicolor()
    win._ask_plot_path()
    win._ask_plot_path(".gp")
    from PySide6.QtWidgets import QPushButton
    from plotspe.gui_modern.widgets import _FilePathCell
    table = win.table
    table._pick_file(table.table.findChildren(_FilePathCell)[0])
    table._pick_color(next(b for b in table.table.findChildren(QPushButton)
                           if b.property("color_value")))
    settings = opened["plot_settings"]
    settings._browse_nucdb()
    settings._pick(settings.x1color)
    opened["energy_cal"]._export_cal_list()
    opened["energy_cal"]._import_cal_list()
    opened["efficiency"]._import_csv()
    return opened, asked


def _texts(widget):
    """Every text a dialog shows (hidden parts too: they show on a click),
    in widget order."""
    from PySide6.QtWidgets import (QAbstractButton, QComboBox, QGroupBox,
                                   QLabel, QLineEdit, QTableWidget,
                                   QTabWidget, QTextEdit, QPlainTextEdit,
                                   QWidget)
    out = [("title", widget.windowTitle())]
    for w in [widget] + widget.findChildren(QWidget):
        if isinstance(w, QLabel):
            out.append(("label", w.text()))
        elif isinstance(w, QAbstractButton):
            out.append(("button", w.text()))
        elif isinstance(w, QGroupBox):
            out.append(("group", w.title()))
        elif isinstance(w, QLineEdit):
            out.append(("placeholder", w.placeholderText()))
        elif isinstance(w, (QTextEdit, QPlainTextEdit)):
            out.append(("placeholder", w.placeholderText()))
        elif isinstance(w, QComboBox):
            out += [("item", w.itemText(i)) for i in range(w.count())]
        elif isinstance(w, QTabWidget):
            out += [("tab", w.tabText(i)) for i in range(w.count())]
        elif isinstance(w, QTableWidget):
            for c in range(w.columnCount()):
                item = w.horizontalHeaderItem(c)
                if item is not None:
                    out += [("header", item.text()),
                            ("headertip", item.toolTip())]
        out.append(("tip", w.toolTip()))
    return out


def _switch(win, code):
    """View > Language > *code*, as the user picks it."""
    win.language_actions[code].trigger()
    assert i18n.get_language() == code


#: words that stay as they are in every language: technical terms, names
#: of programs, units, formats (CONVENTIONS: technical terms untranslated)
#: and the few words German shares (optional, Text, Modern …)
_TECHNICAL = {"tics", "pdf", "png", "pgf", "optional", "Text", "Modern", "Annihilation",
              "keV", "MeV", "GeV", "EHz", "Bq", "kBq", "MBq", "ROI", "ROIs", "FWHM",
              "NucDB", "gnuplot", "matplotlib", "pdflatex", "xelatex",
              "lualatex", "LaTeX", "PGF", "PDF", "PNG", "plotSPE", "chi2",
              "ndf", "log", "spe", "chn", "json", "cal", "txt", "csv", "Xtics",
              "Ytics", "X2tics", "Y2tics", "min", "max", "Peak", "Engine",
              "Graph", "Plot", "Export", "Status", "Label", "Name", "Start",
              "fit", "Fit", "inch", "pt", "DATE_MEA", "sans", "serif"}


def _neutral(text):
    """No word to translate: numbers, symbols, units, technical terms,
    paths and file names."""
    words = re.findall(r"[A-Za-zÄÖÜäöüß_]{3,}", text)
    return all(w in _TECHNICAL for w in words) or os.sep in text \
        or ".spe" in text


def _same_by_nature():
    """Whole texts that are the same in both languages by nature: the
    automation modes (configuration values), nuclide names, engines."""
    from plotspe.core import nuclides
    from plotspe.gui_modern.state import AUTOMATION_MODES, PLOT_ENGINES
    same = set(AUTOMATION_MODES) | set(PLOT_ENGINES)
    same |= set(nuclides.load_nuclides())
    same |= {EN[k] for k in EN if EN[k] == DE[k]}
    return same


def _forgotten(english, german):
    """Texts a German dialog shows exactly as the English one — neither
    neutral nor the same in the catalogue: forgotten."""
    assert [k for k, _t in english] == [k for k, _t in german]
    same = _same_by_nature()
    return [(kind, en) for (kind, en), (_k, de) in zip(english, german)
            if en == de and en and not _neutral(en) and en not in same]


# --------------------------------------------------------------------------- #
# Every dialog in German — and back in English, unchanged
# --------------------------------------------------------------------------- #
def _all_texts(win, monkeypatch):
    opened, asked = _open_every_dialog(win, monkeypatch)
    return opened, {name: _texts(d) for name, d in opened.items()}, \
        list(asked.calls)


def test_every_dialog_follows_the_switch_and_back(make_win, monkeypatch,
                                                  tmp_path):
    """Opened after View > Language > Deutsch, every dialog shows German
    texts (nothing left English that is not English in the catalogue too);
    switched back, exactly the English texts of before."""
    from PySide6.QtWidgets import QTextEdit
    win = make_win(_state(_spectrum(tmp_path)))
    _opened, english, english_asked = _all_texts(win, monkeypatch)
    assert len(english) == 10 and len(english_asked) == 17
    _switch(win, "de")
    opened, german, german_asked = _all_texts(win, monkeypatch)
    for name in english:
        assert not _forgotten(english[name], german[name]), name
    assert len(german_asked) == len(english_asked)
    assert not [a for a, b in zip(english_asked, german_asked) if a == b]
    # a few by name
    settings = opened["plot_settings"]
    assert settings.windowTitle() == "Plot-Einstellungen"
    assert [settings.tabs.tabText(i) for i in range(settings.tabs.count())] \
        == [DE[settings.TAB_KEYS[t]] for t in settings.TABS]
    assert opened["decay"].windowTitle() == DE["dialog.decay.title"]
    assert "Alle Counts zusammen" in opened["metadata"].findChild(
        QTextEdit).toPlainText()
    assert ("open", "Spektrumdatei(en) wählen") == german_asked[11][:2]
    _switch(win, "en")
    _opened, back, back_asked = _all_texts(win, monkeypatch)
    assert back == english
    assert back_asked == english_asked


def test_a_german_start_shows_what_a_switched_window_shows(
        make_win, monkeypatch, tmp_path):
    """Nothing of a dialog is fixed when the program starts (no text read
    into a module constant): a window built in German opens the same
    dialogs as one switched to German."""
    path = _spectrum(tmp_path)
    switched = make_win(_state(path))
    _switch(switched, "de")
    _o, from_switch, asked_switch = _all_texts(switched, monkeypatch)
    built = make_win(_state(path))
    _o, from_start, asked_start = _all_texts(built, monkeypatch)
    assert from_start == from_switch
    assert asked_start == asked_switch


def test_the_dialogs_are_modal(make_win, monkeypatch, tmp_path):
    """Every dialog runs modal (exec): while one is open the menu bar —
    View > Language — cannot be reached, so a dialog never sees the
    language change under it; the next one opened is built in the new
    language (the test above). That is why the dialogs need no
    retranslation of their own."""
    from PySide6.QtWidgets import QDialog
    win = make_win(_state(_spectrum(tmp_path)))
    ran = []
    monkeypatch.setattr(QDialog, "exec", lambda self: ran.append(self) or 0)
    _catch_dialogs(win, monkeypatch, catch_exec=False)    # the static ones
    path = win.state.rows[0].file_path
    roi = next(r for r in driver.roi_analysis(win.state)
               if r["path"] == path and r["lo"] == 650)
    from plotspe.gui_modern.app import _decay_area_from_roi
    win.table.table.selectRow(0)
    win._set_marker(662)
    for open_it in (win._open_settings, win._open_automation_dialog,
                    win._open_batch_eval, win._open_nuclide_library,
                    lambda: win._act_add_peak_line(roi), win._open_energy_cal,
                    win._open_efficiency, win._fit_peak_at_marker,
                    lambda: win._open_decay(_decay_area_from_roi(roi)),
                    win._act_metadata):
        before = len(ran)
        open_it()
        assert len(ran) == before + 1
    assert all(isinstance(d, QDialog) for d in ran)


# --------------------------------------------------------------------------- #
# Lists: shown in the language, stored in English
# --------------------------------------------------------------------------- #
def _stored_by_the_dialogs(language, path):
    """What Plot settings, Automation at start, Batch evaluation and the
    decay dialog store when the user picks the same entries of their lists
    in a session of *language*; and what the lists show."""
    from plotspe.gui_modern.app import install_qt_translation
    from plotspe.gui_modern.batch_eval_ui import BatchEvalDialog
    from plotspe.gui_modern.decay_ui import DecayDialog
    from plotspe.gui_modern.widgets import AutomationDialog, PlotSettingsDialog
    from tests.test_decay_gui import _area
    install_qt_translation(i18n.set_language(language))
    state = GuiState(rows=[SpectrumRow(file_path=path)],
                     settings=dict(P.EXTRA_CONFIG[0], outputname="out",
                                   displayroi=True, legend_box="nobox",
                                   x2_unit="nm", plot_size_unit="in"))
    shown = {}
    dlg = PlotSettingsDialog(state, nuclide_database="")
    dlg.key.setCurrentIndex(dlg.key.findData("outside right"))
    shown["key"] = dlg.key.currentText()
    shown["legend_box"] = dlg.legend_box.currentText()
    shown["x2_unit"] = dlg.x2unit.currentText()
    shown["unit"] = dlg.plot_size_unit.currentText()
    dlg._apply_and_accept()
    auto = AutomationDialog(state)
    auto.target.setCurrentIndex(auto.target.findData("interactive window"))
    auto.mode.setCurrentText("Auto rebin")
    auto.param_fields["rebin_factor"].setText("3")
    shown["target"] = auto.target.currentText()
    auto._apply_and_accept()
    batch = []
    beval = BatchEvalDialog([path], None, store=batch.append)
    beval.format.setCurrentIndex(beval.format.findData("xlsx"))
    shown["format"] = beval.format.currentText()
    beval._close()
    decay = DecayDialog(state, _area(state, path, 650))
    decay.nuclide_combo.setCurrentIndex(decay.nuclide_combo.findData("custom"))
    decay.custom_half_life.setText("6")
    shown["custom"] = decay.nuclide_combo.currentText()
    assert decay.save() is True
    for d in (dlg, auto, beval, decay):
        d.deleteLater()
    return (dict(state.settings), batch, state.nuclide_assignments,
            state.measurement_times), shown


def test_a_german_session_stores_what_an_english_one_stores(qapp, tmp_path):
    path = _spectrum(tmp_path)
    english, shown_en = _stored_by_the_dialogs("en", path)
    german, shown_de = _stored_by_the_dialogs("de", path)
    assert german == english
    settings = english[0]
    assert settings["key_placement"] == "outside right"
    assert settings["legend_box"] == "nobox"
    assert settings["x2_unit"] == "nm" and settings["plot_size_unit"] == "in"
    assert settings["outputradio"] == "interactive window"
    assert settings["automation_var"] == "Auto rebin"
    assert english[1][-1]["format"] == "xlsx"
    assert shown_en == {"key": "outside right", "legend_box": "No box",
                        "x2_unit": "nm (wavelength)", "unit": "inch",
                        "target": "Interactive window",
                        "format": "Excel workbook (.xlsx)",
                        "custom": "Custom…"}
    assert shown_de == {"key": "außerhalb rechts", "legend_box": "Kein Rahmen",
                        "x2_unit": "nm (Wellenlänge)", "unit": "Zoll",
                        "target": "Interaktives Fenster",
                        "format": DE["dialog.batch_eval.format_xlsx"],
                        "custom": "Benutzerdefiniert…"}


# --------------------------------------------------------------------------- #
# Qt's own texts: the standard buttons
# --------------------------------------------------------------------------- #
def test_the_standard_buttons_follow_the_language(make_win, monkeypatch,
                                                  tmp_path):
    from PySide6.QtWidgets import QDialogButtonBox
    from plotspe.gui_modern.app import install_qt_translation
    if not install_qt_translation("de"):
        pytest.skip("Qt's German translation (qtbase_de.qm) is not installed")
    install_qt_translation("en")
    win = make_win(_state(_spectrum(tmp_path)))
    dialogs, _asked = _catch_dialogs(win, monkeypatch)

    def buttons():
        win._open_settings()
        box = dialogs[-1].findChild(QDialogButtonBox)
        return sorted(b.text() for b in box.buttons())
    assert buttons() == ["Cancel", "OK"]
    _switch(win, "de")
    assert buttons() == ["Abbrechen", "OK"]
    _switch(win, "en")
    assert buttons() == ["Cancel", "OK"]


def test_file_dialog_filters_in_both_languages():
    from plotspe.core import filetypes as ft
    english = ft.dialog_filter("win32")
    assert english.startswith("Spectra and configurations (")
    assert english.endswith(";;All files (*)")
    i18n.set_language("de")
    german = ft.dialog_filter("win32")
    assert german == english.replace(
        "Spectra and configurations", "Spektren und Konfigurationen"
    ).replace("All files", "Alle Dateien")


# --------------------------------------------------------------------------- #
# The converted dialog code: no German literal, no English UI literal left
# --------------------------------------------------------------------------- #
#: (file, classes/functions converted by A040; None = the whole module).
#: In app.py only the dialogs: its status-bar messages and message boxes
#: are A041 (the calls checked below do not include them).
CONVERTED = [
    ("plotspe/gui_modern/peaks_ui.py", None),
    ("plotspe/gui_modern/decay_ui.py", None),
    ("plotspe/gui_modern/calibration_ui.py", None),
    ("plotspe/gui_modern/batch_eval_ui.py", None),
    ("plotspe/gui_modern/nuclide_library_ui.py", None),
    ("plotspe/lang/de.py", None),
    ("plotspe/gui_modern/widgets.py", (
        "PlotSettingsDialog", "AutomationDialog", "placement_text",
        "_pick_file", "_pick_color")),
    ("plotspe/gui_modern/state.py", ("automation_hint", "unit_name")),
    ("plotspe/gui_modern/driver.py", ("x2_note",)),
    ("plotspe/core/filetypes.py", ("dialog_filter",)),
    ("plotspe/core/nuclides.py", ("PeakCandidate", "kind_text",
                                  "_special_label", "candidate_source_text")),
    ("plotspe/gui_modern/app.py", (
        "_decay_area_from_roi", "_decay_area_from_fit", "_pick_roicolor",
        "_add_spectra_dialog", "_act_metadata", "_show_metadata_dialog",
        "_act_rebin", "_act_convert_chn", "_act_convert_spe",
        "_convert_picked", "_ask_plot_path", "_load_config_dialog",
        "_save_config_as", "_save_session", "_load_session",
        "_fit_peak_at_marker", "install_qt_translation")),
]

#: calls that put a text on the screen (A039's list and the dialogs' own),
#: with the positions of their text arguments (None: every argument)
_SHOWS_TEXT = {
    "setText": (0,), "setToolTip": (0,), "setTitle": (0,),
    "setPlaceholderText": (0,), "addMenu": (0,), "addItem": (0,),
    "addItems": (0,), "setWindowTitle": (0,), "QLabel": (0,),
    "QPushButton": (0,), "QCheckBox": (0,), "QGroupBox": (0,),
    "QAction": (0,), "setAccessibleDescription": (0,), "QRadioButton": (0,),
    "addTab": (1,), "setTabText": (1,), "setHorizontalHeaderLabels": (0,),
    "addButton": (0,), "setSpecialValueText": (0,), "addRow": (0,),
    "drawText": None, "getColor": (2,), "getOpenFileName": (1,),
    "getOpenFileNames": (1,), "getSaveFileName": (1,),
    "getExistingDirectory": (1,), "getInt": (1, 2), "getText": (1, 2),
    "getItem": (1, 2), "_say": (0,), "ValueError": (0,),
    "QListWidgetItem": (0,),
}


def _literal_texts(node):
    """The literal texts of an argument: a string, the left side of a
    ``"…" % x``, the literal parts of an f-string, the items of a list."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return _literal_texts(node.left)
    if isinstance(node, ast.JoinedStr):
        return ["".join(v.value for v in node.values
                        if isinstance(v, ast.Constant))]
    if isinstance(node, (ast.List, ast.Tuple)):
        return [t for item in node.elts for t in _literal_texts(item)]
    if isinstance(node, ast.IfExp):
        return _literal_texts(node.body) + _literal_texts(node.orelse)
    return []


def _parts(rel, names):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        tree = ast.parse(f.read(), rel)
    if names is None:
        return tree, [tree]
    nodes = [n for n in ast.walk(tree)
             if isinstance(n, (ast.ClassDef, ast.FunctionDef))
             and n.name in names]
    assert {n.name for n in nodes} == set(names), rel
    return tree, nodes


def test_no_english_ui_literal_left_in_the_dialogs():
    """No call that shows a text gets a word as a literal (also not as
    "… %s" % x or f"…") — it comes from tr(). Technical terms (gnuplot,
    pdflatex …) and file names are no words to translate."""
    found = []
    for rel, names in CONVERTED:
        if rel.endswith("de.py"):
            continue
        _tree, nodes = _parts(rel, names)
        for node in nodes:
            for call in ast.walk(node):
                if not isinstance(call, ast.Call):
                    continue
                func = call.func
                name = getattr(func, "attr", None) or getattr(func, "id", None)
                if name not in _SHOWS_TEXT:
                    continue
                where = _SHOWS_TEXT[name]
                args = [a for i, a in enumerate(call.args)
                        if where is None or i in where]
                for arg in args:
                    for text in _literal_texts(arg):
                        if not _neutral(text) and not re.fullmatch(
                                r"[\w-]+\.\w+", text):
                            found.append((rel, call.lineno, text))
    assert not found


_GERMAN = re.compile(r"[äöüÄÖÜß]|\b(und|oder|nicht|mit|für|Datei|Spektren|"
                     r"Kanal|Einstellungen|Auswertung|Vorschau)\b")


def _docstrings(tree):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)):
            body = node.body
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)):
                found.add(id(body[0].value))
    return found


def test_no_german_literal_in_the_dialog_code():
    """German texts live in plotspe/lang/de.py only (docstrings and
    comments may quote them)."""
    found = []
    for rel, names in CONVERTED:
        if rel.endswith("de.py"):
            continue
        tree, nodes = _parts(rel, names)
        docs = _docstrings(tree)
        for node in nodes:
            for n in ast.walk(node):
                if (isinstance(n, ast.Constant) and isinstance(n.value, str)
                        and id(n) not in docs and _GERMAN.search(n.value)):
                    found.append((rel, n.lineno, n.value))
    assert not found


def test_the_dialog_keys_are_complete_in_german():
    """Every key of the dialogs (dialog.*, nuclides.*) has a German text
    of its own — different from the English one, unless the catalogue
    holds a technical term (FWHM, ROI, PDF …) or a word both languages
    share (Status, Export …)."""
    keys = [k for k in EN if k.startswith(("dialog.", "nuclides."))]
    assert len(keys) > 400
    same = [k for k in keys if EN[k] == DE[k] and not _neutral(EN[k])]
    assert not same
