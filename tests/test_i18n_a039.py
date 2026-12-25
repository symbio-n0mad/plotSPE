"""A039 — language: the text catalogue, View > Language, menus and
main window in English and German.

What is checked here (offscreen):

- the catalogue (plotspe/i18n.py, plotspe/lang/*.py): importable without
  Qt, every key in both languages, the same placeholders, no unused key, no
  key used that does not exist, the fallback de -> en -> key;
- the configuration key "language": missing = English, stored by the
  switch, read at the start;
- the switch acts at once: a window switched to German shows exactly the
  texts of a window built in German, and switched back exactly the English
  texts of before; nothing of the menus and the main window stays English;
- the Soll list of A027 in both languages: every function exactly once in
  its menu, the shortcuts the same;
- no German literal in the converted code, no English UI literal left in
  the converted parts of app.py/widgets.py.

All config files live in the hermetic per-test folder (conftest.py)."""
import ast
import json
import os
import re
import string
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe import i18n
from plotspe.gui_modern import config_bridge, labels
from plotspe.gui_modern.state import (GuiState, SpectrumRow, LINE_STYLES,
                                      PLOT_AXES, PLOT_STYLES)
from tests.test_ui_layout_a027 import (MENU_ORDER, MINI, SOLL, make_win,  # noqa: F401
                                       qapp)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(REPO, "plotspe")
EN, DE = i18n.CATALOGS["en"], i18n.CATALOGS["de"]


@pytest.fixture(autouse=True)
def _english_again():
    """The language is global: every test leaves English behind — Qt's
    own translation too, which the switch installs since A040."""
    from plotspe.gui_modern.app import install_qt_translation
    i18n.set_language("en")
    yield
    i18n.set_language("en")
    install_qt_translation("en")


# --------------------------------------------------------------------------- #
# The catalogue
# --------------------------------------------------------------------------- #
def test_catalogue_runs_without_qt():
    """The command line (A041) uses it: no PySide6 import, no file path."""
    code = ("import sys; from plotspe import i18n; i18n.set_language('de'); "
            "print(i18n.tr('action.quit')); "
            "print(any(m.split('.')[0] == 'PySide6' for m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO,
                         capture_output=True, text=True, encoding="utf-8",
                         timeout=60)
    assert out.stdout.split() == ["Beenden", "False"], out.stderr


def test_every_key_in_both_languages():
    assert set(EN) == set(DE)
    for lang, texts in (("en", EN), ("de", DE)):
        for key, text in texts.items():
            assert isinstance(text, str) and text.strip(), (lang, key)


_PERCENT = re.compile(r"%(?:\([^)]*\))?[-+ #0]*\d*(?:\.\d+)?[a-zA-Z%]")


def _placeholders(text):
    """The {name:spec} fields (as a sorted list) and the %-specifiers in
    their order — what the callers fill."""
    fields = sorted((name, spec) for _lit, name, spec, _conv
                    in string.Formatter().parse(text) if name is not None)
    return fields, _PERCENT.findall(text)


def test_the_same_placeholders_in_both_languages():
    for key in EN:
        assert _placeholders(EN[key]) == _placeholders(DE[key]), key


def test_no_text_mixes_both_kinds_of_placeholders():
    """A text is filled either by tr(**values) or by its caller's %."""
    for key, text in EN.items():
        fields, percent = _placeholders(text)
        assert not (fields and [p for p in percent if p != "%%"]), key


def test_fallback_and_language_codes(monkeypatch):
    assert i18n.get_language() == "en"
    assert i18n.tr("action.quit") == "Quit"
    assert i18n.set_language("de") == "de" and i18n.tr("action.quit") == "Beenden"
    assert i18n.text_of("action.quit", "en") == "Quit"
    # a key German lacks: English; a key nobody has: the key itself
    monkeypatch.setitem(i18n.CATALOGS, "de", {k: v for k, v in DE.items()
                                              if k != "action.quit"})
    assert i18n.tr("action.quit") == "Quit"
    assert i18n.tr("no.such.key") == "no.such.key"
    # placeholders by name
    assert i18n.tr("main.roi_centroid_tip", ch=12.345) == "Schwerpunkt: Kanal 12.35"
    # unknown / odd codes mean English
    for odd in ("fr", "", None, 3, ["de"]):
        assert i18n.set_language(odd) == "en"
    for code, norm in (("DE", "de"), ("de_DE", "de"), (" de-AT ", "de"),
                       ("en_US", "en"), ("xx", None), (None, None)):
        assert i18n.normalize_language(code) == norm


def test_the_labels_sections_read_the_current_language():
    assert labels.ACTIONS["quit"] == "Quit"
    i18n.set_language("de")
    assert labels.ACTIONS["quit"] == "Beenden"
    assert list(labels.MENUS) == ["file", "spectra", "analysis", "output",
                                  "view", "settings", "help"]
    assert labels.OUTPUT_NAME_NOTE == (
        "Der Name ist der Ausgabename: Einstellungen > Automatik beim "
        "Start… > Dateiname (Plot speichern… setzt ihn auch).")
    with pytest.raises(KeyError):
        labels.ACTIONS["no_such_action"]


# --------------------------------------------------------------------------- #
# Used keys: every key of the catalogue is used, every key used exists
# --------------------------------------------------------------------------- #
_KEY_RE = re.compile(r"^(menu|action|tip|status|main|dialog|nuclides|msg|cli)"
                     r"\.[a-z0-9_]+(\.[a-z0-9_]+)*$")


def _source_files():
    # the launcher too: its console lines are in the catalogue (A041)
    yield os.path.join(REPO, "plotSPE.py")
    for folder, _dirs, files in os.walk(PKG):
        if os.path.join(PKG, "lang") in folder:
            continue
        for name in files:
            if name.endswith(".py"):
                yield os.path.join(folder, name)


def _string_constants(path):
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    return {n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def _built_keys():
    """Keys the program builds from a prefix and a value list (combo items,
    key bar, columns, language entries) — with the very lists it uses."""
    from plotspe.gui_modern import app
    keys = set(app._ROI_COLS.catalog_keys())
    keys |= {"main.plotstyle." + v.lower().replace(" ", "_")
             for v in PLOT_STYLES}
    keys |= {"main.plot_mode.single", "main.plot_mode.multiple"}
    keys |= {"main.plot_axis." + v.lower() for v in PLOT_AXES}
    keys |= {"main.table.line_style." + v for v in LINE_STYLES}
    for keycap, action in app.PREVIEW_SHORTCUTS._entries:
        keys.add("main.keys." + action)
        if keycap.startswith("main.keys."):
            keys.add(keycap)
    for section in labels.SECTIONS:
        keys |= set(section.catalog_keys())
    return keys


def test_no_unused_key_and_no_unknown_key():
    literal = set()
    for path in _source_files():
        literal |= {s for s in _string_constants(path) if _KEY_RE.match(s)}
    unknown = sorted(k for k in literal if k not in EN)
    assert not unknown
    unused = sorted(set(EN) - literal - _built_keys())
    assert not unused


# --------------------------------------------------------------------------- #
# The configuration key "language"
# --------------------------------------------------------------------------- #
def _write_config(extra):
    data = {"config1": [], "config2": [dict(P.EXTRA_CONFIG[0])]}
    data.update(extra)
    with open(P.CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)


def _read_config():
    with open(P.CONFIG_FILE, encoding="utf-8") as f:
        return json.load(f)


def test_language_key_missing_means_english_and_is_stored():
    assert "language" in config_bridge._MODERN_KEYS
    _write_config({"recent_files": ["x.spe"]})
    assert config_bridge.get_language() == "en"
    config_bridge.set_language("de")
    stored = _read_config()
    assert stored["language"] == "de"
    assert stored["recent_files"] == ["x.spe"]          # the rest as read
    assert config_bridge.get_language() == "de"
    for odd in ("klingon", 3, None, ["de"]):
        _write_config({"language": odd})
        assert config_bridge.get_language() == "en", odd


def test_the_start_reads_the_language(qapp, monkeypatch):
    """build_app touches the shared QApplication and the nuclide module:
    those are held still here (a theme style sheet left on the
    application made later tests measure wider widgets), and the style
    sheet and icon are checked to be as before."""
    from plotspe.core import nuclides
    from plotspe.gui_modern import app as app_module
    sheet, icon_key = qapp.styleSheet(), qapp.windowIcon().cacheKey()
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    monkeypatch.setattr(app_module, "QIcon", lambda *_a: qapp.windowIcon())
    monkeypatch.setattr(nuclides, "set_database_path", lambda *_a: None)
    monkeypatch.setattr(nuclides, "set_library", lambda *_a: None)
    for stored, titles in ((None, MENU_ORDER),
                           ("de", [DE["menu." + k] for k in labels.MENUS])):
        _write_config({} if stored is None else {"language": stored})
        win = app_module.build_app([])
        try:
            win._preview_timer.stop()
            assert [a.text() for a in win.menuBar().actions()] == titles
            assert i18n.get_language() == (stored or "en")
            checked = [c for c, a in win.language_actions.items()
                       if a.isChecked()]
            assert checked == [stored or "en"]
        finally:
            win.close()
            win.deleteLater()
        i18n.set_language("en")
    assert qapp.styleSheet() == sheet
    assert qapp.windowIcon().cacheKey() == icon_key


# --------------------------------------------------------------------------- #
# The visible texts of the menus and the main window
# --------------------------------------------------------------------------- #
def _texts(win):
    """Every visible text of the menus and the main window (not the status
    bar, whose messages are A041), in widget order."""
    from PySide6.QtWidgets import (QAbstractButton, QComboBox, QGroupBox,
                                   QLabel, QLineEdit, QTableWidget)
    out = [("title", win.windowTitle())]
    for menu in win._menus:
        out.append(("menu", menu.title()))
        out.append(("menutip", menu.toolTip()))
        for act in menu.actions():
            if not act.isSeparator():
                out += [("action", act.text()), ("actiontip", act.toolTip())]
    status = win.statusBar()
    for w in win.findChildren(QWidget_()):
        if w is status or status.isAncestorOf(w):
            continue
        if isinstance(w, QLabel):
            out.append(("label", w.text()))
        elif isinstance(w, QAbstractButton):
            out.append(("button", w.text()))
        elif isinstance(w, QGroupBox):
            out.append(("group", w.title()))
        elif isinstance(w, QLineEdit):
            out.append(("placeholder", w.placeholderText()))
        elif isinstance(w, QComboBox):
            out += [("item", w.itemText(i)) for i in range(w.count())]
        elif isinstance(w, QTableWidget):
            for c in range(w.columnCount()):
                item = w.horizontalHeaderItem(c)
                if item is not None:
                    out += [("header", item.text()),
                            ("headertip", item.toolTip())]
        out.append(("tip", w.toolTip()))
    return out


def QWidget_():
    from PySide6.QtWidgets import QWidget
    return QWidget


def _state():
    return GuiState(rows=[SpectrumRow(file_path=MINI, line_style="dashed")],
                    settings=dict(P.EXTRA_CONFIG[0], plotstyle="Steps",
                                  plotway="Multiple plots channels"))


def _german(win):
    _switch(win, "de")


def _switch(win, code):
    """Trigger View > Language > *code*; the table rows it rebuilt are
    deleted for good (deleteLater) before the texts are read."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    win.language_actions[code].trigger()
    assert i18n.get_language() == code
    QApplication.instance().sendPostedEvents(None, QEvent.DeferredDelete)


def test_the_switch_acts_at_once_and_back(make_win):
    win = make_win(_state())
    before = sorted(_texts(win))
    win._commit_state()
    settings = dict(win.state.settings)
    _german(win)
    assert [a.text() for a in win.menuBar().actions()] == \
        [DE["menu." + k] for k in labels.MENUS]
    assert win._actions["quit"].text() == "Beenden"
    assert win.table.table.horizontalHeaderItem(1).text() == "Datei"
    assert win.roi_table.horizontalHeaderItem(6).text() == "Netto"
    assert _read_config()["language"] == "de"
    # the selection of the combo boxes and the state stay as they were
    assert win.plotstyle.currentText() == "Stufen"
    assert win.plot_mode.currentText() == "Mehrere Plots"
    assert win.plot_axis.currentText() == "Kanäle"
    assert win.table.table.cellWidget(0, 4).currentText() == "gestrichelt"
    win._commit_state()
    assert win.state.settings == settings
    assert win.state.rows[0].line_style == "dashed"
    _switch(win, "en")
    assert sorted(_texts(win)) == before
    assert _read_config()["language"] == "en"


def test_a_switched_window_shows_what_a_german_window_shows(make_win):
    switched = make_win(_state())
    _german(switched)
    built = make_win(_state())               # built while German is current
    assert sorted(_texts(switched)) == sorted(_texts(built))


def _neutral(text):
    """No words to translate: symbols, numbers, units, file names."""
    return (not re.search(r"[A-Za-zÄÖÜäöü]{3,}", text)
            or text in ("plotSPE",) or "mini.spe" in text)


def test_nothing_of_menus_and_main_window_stays_english(make_win):
    """Built once in each language, widget by widget: a text that is the
    same in both must be the same in the catalogue too (ROI, FWHM [keV],
    Export, Standard …) — else it was forgotten."""
    english = _texts(make_win(_state()))
    i18n.set_language("de")
    german = _texts(make_win(_state()))
    assert [k for k, _t in english] == [k for k, _t in german]
    same_in_catalogue = {EN[k] for k in EN if EN[k] == DE[k]}
    forgotten = [(kind, en) for (kind, en), (_k, de) in zip(english, german)
                 if en == de and en and not _neutral(en)
                 and en not in same_in_catalogue]
    assert not forgotten


def test_the_window_gets_no_wider_in_german(make_win):
    english = make_win(_state()).minimumSizeHint().width()
    i18n.set_language("de")
    german = make_win(_state()).minimumSizeHint().width()
    assert german <= english


# --------------------------------------------------------------------------- #
# The Soll list of A027 in both languages
# --------------------------------------------------------------------------- #
def _title_keys():
    """English menu title of the Soll list -> its catalogue key."""
    keys = {}
    for section in (labels.MENUS, labels.SUBMENUS):
        for key in section.catalog_keys():
            keys[EN[key]] = key
    return keys


@pytest.mark.parametrize("lang", ["en", "de"])
def test_soll_list_in_both_languages(make_win, lang):
    i18n.set_language(lang)
    win = make_win(recorders=True)
    del win.calls[:]
    where = {}
    for menu in win._menus:
        for act in menu.actions():
            if act.isSeparator():
                continue
            before = len(win.calls)
            act.trigger()
            for name, args in win.calls[before:]:
                where.setdefault(name, []).append((menu.title(), args))
    title_keys = _title_keys()
    for title, name, _keys in SOLL:
        expected = i18n.text_of(title_keys[title], lang)
        got = where.get(name, [])
        if name in ("_set_theme", "_set_language"):
            # dark/light/system (A042); English/Deutsch
            assert len(got) == (3 if name == "_set_theme" else 2)
            assert {t for t, _a in got} == {expected}
            continue
        assert [t for t, _a in got] == [expected], name
    assert set(where) == {name for _t, name, _k in SOLL}
    assert [a.text() for a in win.menuBar().actions()] == \
        [i18n.text_of(k, lang) for k in labels.MENUS.catalog_keys()]


def test_shortcuts_and_mnemonics_in_both_languages(make_win):
    def shortcuts(win):
        return {key: [s.toString() for s in act.shortcuts()]
                for key, act in win._actions.items()}
    english = shortcuts(make_win())
    i18n.set_language("de")
    german_win = make_win()
    assert shortcuts(german_win) == english
    # German: every top menu its own Alt letter (English has had S twice,
    # Spectra and Settings, since A027 — left as it is: byte-equal texts)
    letters = [re.search(r"&(\w)", i18n.text_of(k, "de")).group(1).lower()
               for k in labels.MENUS.catalog_keys()]
    assert len(letters) == len(set(letters))


# --------------------------------------------------------------------------- #
# The converted code: no German literal, no English UI literal left
# --------------------------------------------------------------------------- #
#: (file, classes/functions converted by A039; None = the whole module)
CONVERTED = [
    ("plotspe/i18n.py", None),
    ("plotspe/lang/en.py", None),
    ("plotspe/gui_modern/labels.py", None),
    ("plotspe/gui_modern/theme.py", None),
    ("plotspe/gui_modern/app.py", (
        "_RoiPopup", "_PreviewLabel", "_FullSpectrumInset", "_SpectrumSelector",
        "_FullscreenPreview", "_menu_action", "_top_menu", "_sub_menu",
        "_build_menu", "_build_output_menu", "_fill_export_menu",
        "_build_settings_menu_tail", "_rebuild_recent_menu", "_left_panel",
        "_right_panel", "_update_engine_label", "_update_automation_status",
        "_update_roi_panel", "_cycle_roi_edit_mode", "_update_title",
        "_set_language", "_retranslate")),
    ("plotspe/gui_modern/widgets.py", (
        "_FilePathCell", "_EfficiencyCell", "_AxisButton", "SpectrumTable")),
]

_GERMAN = re.compile(r"[äöüÄÖÜß]|\b(und|oder|nicht|mit|für|Datei|Spektren|"
                     r"Kanal|Einstellungen|Auswertung|Vorschau)\b")
def _unnamed(text):
    """*text* without proper names that carry an umlaut (A053: a place)."""
    return text.replace("Kölner Burg", "")


#: calls that put a text on the screen
_SHOWS_TEXT = {"setText", "setToolTip", "setTitle", "setPlaceholderText",
               "addMenu", "addItem", "addItems", "setWindowTitle", "QLabel",
               "QPushButton", "QCheckBox", "QGroupBox", "QAction",
               "setAccessibleDescription"}
# (status-bar messages, showMessage, are A041)


def _docstrings(tree):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)):
            body = node.body
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)):
                found.add(id(body[0].value))
    return found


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


def test_no_german_literal_in_the_converted_code():
    """German texts live in plotspe/lang/de.py only (docstrings and
    comments may quote them)."""
    found = []
    for rel, names in CONVERTED:
        tree, nodes = _parts(rel, names)
        docs = _docstrings(tree)
        for node in nodes:
            for n in ast.walk(node):
                if (isinstance(n, ast.Constant) and isinstance(n.value, str)
                        and id(n) not in docs
                        and _GERMAN.search(_unnamed(n.value))):
                    found.append((rel, n.lineno, n.value))
    assert not found


def test_no_english_ui_literal_left_in_the_converted_parts():
    """In the converted parts no call that shows a text gets a word as a
    literal — it comes from tr() or labels (symbols such as "↻" or "…"
    are no words)."""
    found = []
    for rel, names in CONVERTED:
        if names is None:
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
                for arg in call.args[:1]:
                    if (isinstance(arg, ast.Constant)
                            and isinstance(arg.value, str)
                            and re.search(r"[A-Za-z]{3,}", arg.value)):
                        found.append((rel, call.lineno, arg.value))
    assert not found
