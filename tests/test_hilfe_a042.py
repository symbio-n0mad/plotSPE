"""A042: Hilfe-Menü, About, Farbschema „System“.

* Help → Quick guide (F1) zeigt die Kurzanleitung der eingestellten Sprache
  (``user-guide.md`` / ``user-guide.de.md``).
* Help → Documentation öffnet das gebaute HTML-Handbuch
  (``docs/handbuch/_build/html/index.html``, ein Pfad an einer Stelle) mit
  ``QDesktopServices``; fehlt es: ein Hinweis mit dem Bau-Befehl.
* Help → About: Version (``plotspe.__version__``), Lizenz
  GPL-3.0-or-later, Autor, NucDB-Stand und Quellen, gnuplot-Version, Doku —
  zweisprachig.
* View → Dark / Light / System theme: Standard dunkel; gespeichert unter
  ``ui.dark`` wie bisher (True/False), neuer Wert ``"system"``; alte
  Configs unverändert; ein Wechsel des Systems zur Laufzeit wird befolgt.

Kein Test öffnet einen Browser oder ein modales Fenster: ``openUrl`` und
die Meldungsfenster sind ersetzt; Sprache und Stylesheet werden
zurückgesetzt (Lehre A039).
"""

import importlib.util
import os
import subprocess
import sys

import pytest

import plotspe
from plotspe import i18n
from plotspe.gui_modern import app as app_module
from plotspe.core.gnuplot_backend import gnuplot_version as _real_gnuplot_version
from plotspe.gui_modern import config_bridge, theme
from tests.test_ui_layout_a027 import make_win, qapp  # noqa: F401

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EN, DE = i18n.CATALOGS["en"], i18n.CATALOGS["de"]


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, qapp):
    """English before and after; no browser, no modal box, no gnuplot
    process; the application's style sheet as it was."""
    from PySide6.QtWidgets import QMessageBox
    i18n.set_language("en")
    sheet = qapp.styleSheet()
    opened, boxes = [], []
    monkeypatch.setattr(app_module.QDesktopServices, "openUrl",
                        lambda url: opened.append(url) or True)
    for kind in ("information", "warning", "about"):
        monkeypatch.setattr(
            QMessageBox, kind,
            lambda parent, title, text, *a, _k=kind, **k:
            boxes.append((_k, title, text)))
    from plotspe.core import gnuplot_backend
    monkeypatch.setattr(gnuplot_backend, "gnuplot_version",
                        lambda *a, **k: "gnuplot 9.9 patchlevel 9")
    monkeypatch.setattr(app_module, "system_color_scheme", lambda: None)
    yield opened, boxes
    i18n.set_language("en")
    assert qapp.styleSheet() == sheet


def _help_entries(win):
    menu = [m for m in win._menus
            if m.title() == i18n.text_of("menu.help")][0]
    return [(a.text(), [s.toString() for s in a.shortcuts()])
            for a in menu.actions() if not a.isSeparator()]


# --------------------------------------------------------------------------- #
# Help menu
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("lang", ["en", "de"])
def test_the_help_menu_in_both_languages(make_win, lang):
    i18n.set_language(lang)
    win = make_win()
    texts = i18n.CATALOGS[lang]
    assert _help_entries(win) == [
        (texts["action.quick_guide"], ["F1"]),
        (texts["action.documentation"], []),
        (texts["action.about"], []),
    ]
    assert EN["action.quick_guide"] == "Quick guide"
    assert DE["action.quick_guide"] == "Kurzanleitung"


def _guide(name):
    with open(os.path.join(REPO, "docs", name), encoding="utf-8") as f:
        return f.read().splitlines()[0].lstrip("# ").strip()


@pytest.mark.parametrize("lang, name", [("en", "user-guide.md"),
                                        ("de", "user-guide.de.md")])
def test_the_quick_guide_shows_the_guide_of_the_language(make_win, lang,
                                                         name):
    win = make_win()
    i18n.set_language(lang)
    dlg = win._build_help_dialog()
    try:
        assert dlg.windowTitle() == i18n.text_of("dialog.help.title", lang)
        assert dlg.help_text_view.toPlainText().startswith(_guide(name))
    finally:
        dlg.deleteLater()
    assert app_module.user_guide_path(lang) == os.path.join(
        REPO, "docs", name)


def test_a_missing_german_guide_falls_back_to_english(monkeypatch, tmp_path):
    (tmp_path / "user-guide.md").write_text("# x", encoding="utf-8")
    monkeypatch.setattr(app_module, "_docs_dir", lambda: str(tmp_path))
    assert app_module.user_guide_path("de") == str(tmp_path / "user-guide.md")
    (tmp_path / "user-guide.de.md").write_text("# y", encoding="utf-8")
    assert app_module.user_guide_path("de") == str(tmp_path / "user-guide.de.md")
    assert app_module.user_guide_path("en") == str(tmp_path / "user-guide.md")


def test_the_handbook_path_is_where_the_build_script_writes():
    spec = importlib.util.spec_from_file_location(
        "bauen_a042", os.path.join(REPO, "docs", "handbuch", "bauen.py"))
    bauen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bauen)
    assert app_module.handbook_index_path() == str(bauen.ZIEL / "index.html")
    assert app_module.HANDBOOK_BUILD_COMMAND == "python docs/handbuch/bauen.py"


def test_documentation_opens_the_built_handbook(make_win, monkeypatch,
                                                tmp_path, _isolated):
    from PySide6.QtCore import QUrl
    opened, boxes = _isolated
    index = tmp_path / "index.html"
    index.write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr(app_module, "handbook_index_path", lambda: str(index))
    win = make_win()
    win._actions["documentation"].trigger()
    assert opened == [QUrl.fromLocalFile(str(index))]
    assert boxes == []


@pytest.mark.parametrize("lang", ["en", "de"])
def test_documentation_not_built_says_how_to_build_it(make_win, monkeypatch,
                                                      tmp_path, _isolated,
                                                      lang):
    opened, boxes = _isolated
    missing = str(tmp_path / "nothing" / "index.html")
    monkeypatch.setattr(app_module, "handbook_index_path", lambda: missing)
    i18n.set_language(lang)
    win = make_win()
    win._actions["documentation"].trigger()
    assert opened == []
    assert len(boxes) == 1
    kind, title, text = boxes[0]
    assert kind == "information"
    assert title == i18n.text_of("dialog.documentation.title", lang)
    assert missing in text and "python docs/handbuch/bauen.py" in text
    if lang == "de":
        assert "noch nicht gebaut" in text and "not been built" not in text


def test_documentation_the_browser_refusing_names_the_path(make_win,
                                                           monkeypatch,
                                                           tmp_path):
    from PySide6.QtWidgets import QMessageBox
    index = tmp_path / "index.html"
    index.write_text("", encoding="utf-8")
    monkeypatch.setattr(app_module, "handbook_index_path", lambda: str(index))
    monkeypatch.setattr(app_module.QDesktopServices, "openUrl",
                        lambda url: False)
    warned = []
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda parent, title, text: warned.append(text))
    make_win()._actions["documentation"].trigger()
    assert len(warned) == 1 and str(index) in warned[0]


# --------------------------------------------------------------------------- #
# About
# --------------------------------------------------------------------------- #
def test_about_shows_version_licence_author_gnuplot_and_docs(make_win,
                                                             monkeypatch,
                                                             _isolated):
    from plotspe.core import nuclides
    _opened, boxes = _isolated
    monkeypatch.setattr(plotspe, "__version__", "7.7-a042")
    monkeypatch.setattr(app_module, "handbook_index_path",
                        lambda: os.path.join(REPO, "no", "index.html"))
    win = make_win()
    win._actions["about"].trigger()
    assert len(boxes) == 1
    kind, title, text = boxes[0]
    assert (kind, title) == ("about", "About plotSPE")
    assert "<h3>plotSPE 7.7-a042</h3>" in text
    assert plotspe.__license__ == "GPL-3.0-or-later"
    assert "License: GPL-3.0-or-later" in text and "MIT License" not in text
    assert "Author: Sebastian" in text
    assert "Plot engine: gnuplot 9.9 patchlevel 9" in text
    assert "Documentation: not built yet" in text
    assert "python docs/handbuch/bauen.py" in text
    info = nuclides.database_info()
    if info["location"]:
        assert info["location"] in text and str(info["data_version"]) in text
    assert info["attribution"].split("(")[0] in text


def test_about_names_the_built_handbook_and_a_missing_gnuplot(make_win,
                                                              monkeypatch,
                                                              tmp_path):
    from plotspe.core import gnuplot_backend
    index = tmp_path / "index.html"
    index.write_text("", encoding="utf-8")
    monkeypatch.setattr(app_module, "handbook_index_path", lambda: str(index))
    monkeypatch.setattr(gnuplot_backend, "gnuplot_version", lambda *a, **k: None)
    text = make_win()._about_html()
    assert "Plot engine: gnuplot not found" in text
    assert 'href="%s"' % app_module.QUrl.fromLocalFile(str(index)).toString() \
        in text


def test_about_in_german(make_win, _isolated):
    _opened, boxes = _isolated
    i18n.set_language("de")
    make_win()._actions["about"].trigger()
    _kind, title, text = boxes[0]
    assert title == "Über plotSPE"
    assert "<h3>plotSPE %s</h3>" % plotspe.__version__ in text
    for german in ("Autor: Sebastian", "Lizenz: GPL-3.0-or-later",
                   "Plot-Programm: gnuplot 9.9", "Dokumentation:"):
        assert german in text
    for english in ("Author", "License", "Plotting and processing",
                    "Nuclide database", "Plot engine", "Documentation",
                    "powered by", "not built"):
        assert english not in text


def test_gnuplot_version_reads_the_first_line_and_none_when_missing(tmp_path):
    """(The function itself, imported before the fixture replaces it; a
    Python stands in for gnuplot — both answer --version.)"""
    expected = subprocess.run([sys.executable, "--version"],
                              capture_output=True, text=True).stdout.strip()
    assert _real_gnuplot_version(sys.executable) == expected
    assert _real_gnuplot_version(str(tmp_path / "no-gnuplot")) is None


# --------------------------------------------------------------------------- #
# Colour scheme
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("stored, scheme, pref", [
    (None, "dark", True),             # no preference: dark, the default
    (True, "dark", True),
    (False, "light", False),
    ("system", "system", "system"),
    ("System", "system", "system"),
    ("light", "light", False),
    (0, "light", False),              # read as before: bool(value)
    ("garbage", "dark", True),
])
def test_the_stored_preference(stored, scheme, pref):
    assert theme.theme_of_pref(stored) == scheme
    assert theme.pref_of_theme(scheme) == pref


@pytest.mark.parametrize("scheme, system, dark", [
    ("dark", "light", True), ("light", "dark", False),
    ("system", "dark", True), ("system", "light", False),
    ("system", None, True),           # the system does not say: dark
])
def test_what_a_scheme_shows(scheme, system, dark):
    assert theme.is_dark(scheme, system) is dark


def _store(cfg, data):
    import json
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump(data, f)


def test_the_default_stays_dark(make_win):
    win = make_win()
    assert (win.theme, win.dark) == ("dark", True)
    assert win.dark_action.isChecked() and not win.system_action.isChecked()


@pytest.mark.parametrize("stored, scheme", [(True, "dark"), (False, "light")])
def test_an_old_config_is_read_and_written_as_before(make_win, stored, scheme):
    config_bridge.set_ui_prefs(dark=stored)
    win = make_win()
    assert win.theme == scheme and win.dark is (scheme == "dark")
    assert win.theme_actions[scheme].isChecked()
    win._save_ui_prefs()
    assert config_bridge.get_ui_pref("dark") is stored


def test_system_round_trip(make_win, monkeypatch):
    monkeypatch.setattr(app_module, "system_color_scheme", lambda: "light")
    win = make_win()
    win.system_action.trigger()
    assert config_bridge.get_ui_pref("dark") == "system"
    assert (win.theme, win.dark) == ("system", False)
    win._save_ui_prefs()
    assert config_bridge.get_ui_pref("dark") == "system"
    again = make_win()
    assert (again.theme, again.dark) == ("system", False)
    assert again.system_action.isChecked()
    again.dark_action.trigger()
    assert config_bridge.get_ui_pref("dark") is True


def test_system_follows_a_change_while_running(make_win, monkeypatch, qapp):
    from PySide6.QtCore import Qt
    painted = []
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: painted.append(dark)
                        or qapp.styleSheet())
    win = make_win()
    other = make_win()
    win._set_theme("system")
    other._set_theme("light")
    stored = config_bridge.get_ui_pref("dark")
    hints = qapp.styleHints()
    hints.colorSchemeChanged.emit(Qt.ColorScheme.Light)
    assert win.dark is False
    assert win._marker_color == theme.palette(False)["marker"]
    hints.colorSchemeChanged.emit(Qt.ColorScheme.Dark)
    assert win.dark is True
    assert painted[-1] is True
    # only "system" follows; nothing is stored by the change itself
    assert (other.theme, other.dark) == ("light", False)
    assert config_bridge.get_ui_pref("dark") == stored
    hints.colorSchemeChanged.emit(Qt.ColorScheme.Unknown)
    assert win.dark is True               # unknown: the default, dark


def test_the_start_applies_the_system_scheme(monkeypatch, qapp):
    """build_app paints the application in the scheme of the stored
    preference — "system" read from the operating system."""
    seen = []
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: seen.append(dark)
                        or qapp.styleSheet())
    monkeypatch.setattr(app_module, "system_color_scheme", lambda: "light")
    monkeypatch.setattr(app_module, "ModernWindow",
                        lambda state: (_ for _ in ()).throw(StopIteration))
    config_bridge.set_ui_prefs(dark="system")
    from plotspe.core import nuclides
    monkeypatch.setattr(nuclides, "set_database_path", lambda *a: None)
    monkeypatch.setattr(nuclides, "set_library", lambda *a: None)
    from PySide6.QtWidgets import QApplication
    monkeypatch.setattr(QApplication, "setWindowIcon", lambda self, icon: None)
    monkeypatch.setattr(app_module, "install_qt_translation", lambda *a: False)
    with pytest.raises(StopIteration):
        app_module.build_app([])
    assert seen == [False]
