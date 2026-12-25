"""A027 — the user interface sorted by the workflow: load -> look ->
evaluate -> output.

What is checked here, without a screen (offscreen):

- the menu bar: every function of the program has exactly one entry, in the
  menu where the workflow expects it (Soll list below: the method each entry
  runs, found by triggering every entry with the methods replaced by
  recorders); no "Export" menu holding arithmetic or viewers any more;
- the shortcuts: all that were there before are still there, none twice;
- the visible words: none of the old, ambiguous terms is left in the
  window.

All config files live in the hermetic per-test folder (``conftest.py``)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe.gui_modern import labels
from plotspe.gui_modern.state import GuiState, SpectrumRow

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")
MINI2 = os.path.join(FIXTURES, "mini2.spe")


# --------------------------------------------------------------------------- #
# The Soll list: (menu the entry sits in, method it runs, its shortcuts).
# One line per function of the program — before A027 these were spread over
# File/Plot/ROI/Export/Calibration/Peaks/View/Help, the "Batch actions" box,
# the "Advanced settings…" button and the F11 shortcut.
# --------------------------------------------------------------------------- #
SOLL = [
    ("&File", "_add_spectra_dialog", ("Ctrl+O",)),
    ("&File", "_load_session", ("Ctrl+L",)),
    ("&File", "_save_session", ("Ctrl+S",)),
    ("Configuration", "_load_config_dialog", ()),
    ("Configuration", "_save_config_as", ()),
    ("Configuration", "_save_config", ()),
    ("&Spectra", "_act_add", ()),
    ("&Spectra", "_act_subtract", ()),
    ("&Spectra", "_act_add_aligned", ()),
    ("&Spectra", "_act_subtract_aligned", ()),
    ("&Spectra", "_act_rebin", ()),
    ("&Spectra", "_act_convert_chn", ()),
    ("&Spectra", "_act_convert_spe", ()),
    ("&Spectra", "_act_metadata", ()),
    ("&Analysis", "_apply_user_rois_to_all", ()),
    ("&Analysis", "_clear_user_rois", ()),
    ("&Analysis", "_clear_user_rois_all", ()),
    ("&Analysis", "_fit_peak_at_marker", ()),
    ("&Analysis", "_find_peaks_to_rois", ()),
    ("&Analysis", "_act_decay", ("Ctrl+T",)),
    ("&Analysis", "_open_energy_cal", ()),
    ("&Analysis", "_open_efficiency", ()),
    ("&Analysis", "_open_nuclide_library", ()),     # A026
    ("&Analysis", "_open_batch_eval", ()),          # A024
    ("&Output", "_act_show_plot", ("Ctrl+R", "Ctrl+Return")),
    ("&Output", "_act_save_plot", ("Ctrl+Shift+S",)),
    ("Export data", "_act_csv", ()),
    ("Export data", "_act_xlsx", ()),
    ("Export data", "_act_hdtv", ()),
    ("Export data", "_act_roi", ()),
    ("&Output", "_act_export_gp", ()),
    ("&View", "_set_theme", ()),     # dark, light, system (A042): see below
    ("&View", "_refresh_preview", ("Ctrl+Shift+R",)),
    ("&View", "_on_autorefresh_action", ()),
    ("&View", "_toggle_fullscreen", ("F11",)),
    ("Language", "_set_language", ()),        # A039: English and Deutsch
    ("&Settings", "_open_settings", ()),
    ("&Settings", "_open_automation_dialog", ()),
    ("&Help", "_open_help", ("F1",)),          # A042: "Quick guide"
    ("&Help", "_open_documentation", ()),     # A042: the HTML handbook
    ("&Help", "_open_about", ()),
]

#: the top-level menus, in workflow order
MENU_ORDER = ["&File", "&Spectra", "&Analysis", "&Output", "&View",
              "&Settings", "&Help"]


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_win(qapp, monkeypatch):
    from PySide6.QtCore import QEvent
    from plotspe.gui_modern import app as app_module
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    made = []

    def make(state=None, recorders=False):
        from plotspe.gui_modern.app import ModernWindow
        calls = []
        if recorders:
            # every Soll method replaced BEFORE the window connects them
            for _menu, name, _keys in SOLL:
                monkeypatch.setattr(
                    ModernWindow, name,
                    lambda self, *a, _n=name, **k: calls.append((_n, a)))
        if state is None:
            state = GuiState(rows=[SpectrumRow(file_path=MINI)],
                             settings=dict(P.EXTRA_CONFIG[0]))
        win = ModernWindow(state)
        win._preview_timer.stop()
        made.append(win)
        win.calls = calls
        return win

    yield make
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


def _menu(win, title):
    found = [m for m in win._menus if m.title() == title]
    assert len(found) == 1, title
    return found[0]


def _entries(win):
    """(menu title, action) of every menu entry (separators left out)."""
    return [(m.title(), a) for m in win._menus for a in m.actions()
            if not a.isSeparator()]


# --------------------------------------------------------------------------- #
# Menu bar
# --------------------------------------------------------------------------- #
def test_top_menus_follow_the_workflow(make_win):
    win = make_win()
    titles = [a.text() for a in win.menuBar().actions()]
    assert titles == MENU_ORDER
    assert [labels.MENUS[k] for k in labels.MENUS] == MENU_ORDER


def test_every_function_exactly_once_in_the_menu(make_win):
    """Trigger every menu entry with the Soll methods replaced by recorders:
    each method runs from exactly one entry (three for the theme: dark,
    light and system, A042; two for the language, A039), from the menu the
    Soll list names."""
    win = make_win(recorders=True)
    del win.calls[:]
    where = {}
    for title, act in _entries(win):
        before = len(win.calls)
        act.trigger()
        for name, args in win.calls[before:]:
            where.setdefault(name, []).append((title, args))
    for title, name, _keys in SOLL:
        got = where.get(name, [])
        if name == "_set_theme":
            assert sorted(a for _t, a in got) == [("dark",), ("light",),
                                                  ("system",)]
            assert {t for t, _a in got} == {title}
            continue
        if name == "_set_language":
            assert sorted(a for _t, a in got) == [("de",), ("en",)]
            assert {t for t, _a in got} == {title}
            continue
        assert [t for t, _a in got] == [title], name
    assert set(where) == {name for _t, name, _k in SOLL}


def test_no_export_menu_with_arithmetic_or_viewers(make_win):
    win = make_win(recorders=True)
    del win.calls[:]
    titles = [m.title() for m in win._menus]
    assert "&Export" not in titles
    exporting = [m for m in win._menus if "Export" in m.title()]
    assert exporting and all(m.title() == "Export data" for m in exporting)
    for act in exporting[0].actions():
        act.trigger()
    ran = {name for name, _a in win.calls}
    assert ran == {"_act_csv", "_act_xlsx", "_act_hdtv", "_act_roi"}


def test_shortcuts_kept_and_unique(make_win):
    from PySide6.QtGui import QAction
    win = make_win()
    owners = {}
    for act in win.findChildren(QAction):
        for seq in act.shortcuts():
            owners.setdefault(seq.toString(), []).append(act.text())
    for _t, _n, keys in SOLL:
        for k in keys:
            assert k in owners, k
    doubled = {k: v for k, v in owners.items() if len(v) > 1}
    assert not doubled
    # F2, F5-F8 stay with the preview (not taken by any menu entry)
    for fkey in ("F2", "F5", "F6", "F7", "F8"):
        assert fkey not in owners


def test_menu_texts_come_from_labels(make_win):
    win = make_win()
    for key, act in win._actions.items():
        assert act.text() == labels.ACTIONS[key]
    # the configuration entries say what they store where
    for key in ("save_config_as", "save_default", "save_session"):
        assert win._actions[key].toolTip() == labels.TIPS[key]


def test_auto_refresh_entry_and_box_are_one_switch(make_win):
    win = make_win()
    act = win._actions["auto_refresh"]
    assert act.isChecked() and win.autopreview.isChecked()
    act.trigger()
    assert not act.isChecked() and not win.autopreview.isChecked()
    win.autopreview.setChecked(True)
    assert act.isChecked()


# --------------------------------------------------------------------------- #
# Show plot / Save plot… (stage 2)
# --------------------------------------------------------------------------- #
def _files(folder):
    return sorted(os.listdir(str(folder)))


@pytest.fixture
def cwd(tmp_path, monkeypatch):
    """An empty working folder: relative output names would land here."""
    work = tmp_path / "cwd"
    work.mkdir()
    monkeypatch.chdir(str(work))
    return work


def _no_file_writers(monkeypatch):
    from plotspe.core import mpl_backend
    from plotspe.gui_modern import driver, plotting

    def forbidden(*a, **k):
        raise AssertionError("Show plot wrote a file")
    for mod, name in ((plotting, "plot_to_file"), (plotting, "save_plot"),
                      (mpl_backend, "save"), (driver, "export_gp")):
        monkeypatch.setattr(mod, name, forbidden)


@pytest.mark.parametrize("target", ["pdf", "png", "pgf", "interactive window"])
def test_show_plot_never_writes_a_file(make_win, cwd, monkeypatch, target):
    """Whatever target an (old) configuration holds: "Show plot" opens the
    gnuplot window — the stored target stays for Auto plot."""
    _no_file_writers(monkeypatch)
    win = make_win(GuiState(rows=[SpectrumRow(file_path=MINI)],
                            settings=dict(P.EXTRA_CONFIG[0], outputradio=target)))
    shown = []
    monkeypatch.setattr(win._interactive, "plot",
                        lambda state: shown.append(state.get("outputradio")))
    win._actions["show_plot"].trigger()
    assert shown == ["interactive window"]
    assert win.state.get("outputradio") == target
    assert _files(cwd) == []


def test_show_plot_with_matplotlib_opens_its_window(make_win, cwd, monkeypatch):
    from plotspe.core import mpl_backend
    _no_file_writers(monkeypatch)
    win = make_win(GuiState(rows=[SpectrumRow(file_path=MINI)], settings=dict(
        P.EXTRA_CONFIG[0], outputradio="pdf", plot_engine="matplotlib")))
    shown = []
    monkeypatch.setattr(mpl_backend, "matplotlib_available", lambda: True)
    monkeypatch.setattr(mpl_backend, "show_interactive",
                        lambda spec, settings: shown.append(spec))
    win.show_plot_btn.click()
    assert len(shown) == 1 and _files(cwd) == []


def _answer_save_dialog(monkeypatch, path, seen=None):
    from PySide6.QtWidgets import QFileDialog

    def answer(parent, title, start, filters, selected="", **kw):
        if seen is not None:
            seen.append((title, start, filters, selected))
        return path, selected
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(answer))


def _is_pdf(path):
    with open(path, "rb") as f:
        return f.read(5) == b"%PDF-"


def _is_png(path):
    with open(path, "rb") as f:
        return f.read(8) == b"\x89PNG\r\n\x1a\n"


def _have_tex():
    import shutil
    return shutil.which("pdflatex") is not None


@pytest.mark.parametrize("ext, check", [
    (".pdf", _is_pdf),
    (".png", _is_png),
    (".pgf", lambda p: "pgfpicture" in open(p, encoding="utf-8").read()),
    (".gp", lambda p: "plot " in open(p, encoding="utf-8").read()),
])
def test_save_plot_writes_exactly_the_chosen_file(make_win, cwd, tmp_path,
                                                  monkeypatch, ext, check):
    if ext == ".pgf":
        pytest.importorskip("matplotlib")
        if not _have_tex():
            pytest.skip("no TeX installed; .pgf typesetting needs pdflatex")
    out = tmp_path / "out"
    out.mkdir()
    chosen = str(out / ("Bild" + ext))
    with open(chosen, "w", encoding="utf-8") as f:
        f.write("old")                          # the dialog asked: replace it
    _answer_save_dialog(monkeypatch, chosen)
    win = make_win(GuiState(rows=[SpectrumRow(file_path=MINI),
                                  SpectrumRow(file_path=MINI2)],
                            settings=dict(P.EXTRA_CONFIG[0],
                                          outputradio="interactive window",
                                          outputname="Output")))
    win._actions["save_plot"].trigger()
    expected = ["Bild" + ext] + (["Bild.csv"] if ext == ".gp" else [])
    assert _files(out) == sorted(expected)
    assert check(chosen)
    assert _files(cwd) == []                    # nothing beside it
    # the target of the configuration is untouched (Auto plot keeps it);
    # the name is remembered as the configuration's output name
    assert win.state.get("outputradio") == "interactive window"
    assert win.state.get("outputname") == "Bild"


def test_save_plot_dialog_proposes_last_name_folder_and_format(
        make_win, tmp_path, monkeypatch):
    from plotspe.gui_modern import config_bridge
    seen = []
    _answer_save_dialog(monkeypatch, "", seen)  # cancelled
    config_bridge.set_ui_prefs(plot_dir=str(tmp_path), plot_format=".png")
    win = make_win(GuiState(rows=[SpectrumRow(file_path=MINI)], settings=dict(
        P.EXTRA_CONFIG[0], outputname="Messung", outputradio="pdf")))
    win.save_plot_btn.click()
    title, start, filters, selected = seen[0]
    assert start == os.path.join(str(tmp_path), "Messung.png")
    assert selected.startswith("PNG")
    for fmt in ("*.pdf", "*.png", "*.pgf", "*.gp"):
        assert fmt in filters
    # without a remembered format: the configuration's target
    config_bridge.set_ui_prefs(plot_format=None)
    win.save_plot_btn.click()
    assert seen[1][1].endswith("Messung.pdf")


def test_save_gnuplot_script_entry_offers_only_gp(make_win, monkeypatch):
    seen = []
    _answer_save_dialog(monkeypatch, "", seen)
    win = make_win()
    win._actions["save_gp"].trigger()
    assert seen and seen[0][2] == "gnuplot script and data (*.gp)"


def test_save_plot_without_extension_takes_the_filter(make_win, tmp_path,
                                                      monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    target = str(tmp_path / "ohne")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(
        lambda *a, **k: (target, "PNG image (*.png)")))
    win = make_win()
    win._actions["save_plot"].trigger()
    assert _is_png(target + ".png")


def test_export_button_holds_the_data_exports(make_win):
    win = make_win()
    acts = [a for a in win.export_menu.actions() if not a.isSeparator()]
    keys = {k for k, a in win._actions.items() if a in acts}
    assert keys == {"export_csv", "export_xlsx", "export_hdtv", "roi_report",
                    "metadata"}


# --------------------------------------------------------------------------- #
# Old configuration: output = pdf (stage 2)
# --------------------------------------------------------------------------- #
def test_old_config_with_pdf_target_loads_keeps_it_and_auto_plots_pdf(
        make_win, cwd, tmp_path, monkeypatch):
    """A plotConfig.json from before A027 with the output target pdf: the
    window (which has no target field any more) leaves it alone, saving
    writes it back unchanged, and "Auto plot" still makes that PDF."""
    import json
    import shutil
    import sys
    from plotspe import automation
    from plotspe.core import gnuplot_backend
    from plotspe.gui_modern import config_bridge
    classic = {k: v for k, v in P.EXTRA_CONFIG[0].items()}
    classic.update(outputradio="pdf", outputname="alt",
                   automation_var="Auto plot")
    with open(P.CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump({"config1": [], "config2": [classic]}, f)
    win = make_win(config_bridge.load_state())
    win.state.rows = [SpectrumRow(file_path=MINI)]
    win._on_change()                            # every field committed
    config_bridge.save_state(win.state)
    _cfg1, cfg2 = P.load_config()
    assert (cfg2[0]["outputradio"], cfg2[0]["outputname"]) == ("pdf", "alt")
    spe = str(cwd / "probe.spe")
    shutil.copyfile(MINI, spe)
    seen = []
    real = gnuplot_backend.run_script_writing

    def spy(cmds, *a, **k):
        seen.append(list(cmds))
        return real(cmds, *a, **k)
    monkeypatch.setattr(automation, "run_script_writing", spy)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", spe])
    automation.run_automation()
    assert _is_pdf(str(cwd / "alt.pdf"))
    assert os.path.getsize(str(cwd / "alt.pdf")) > 1000
    script = "\n".join(seen[0])
    assert "set terminal pdf" in script and 'set output "alt.pdf"' in script
    assert script.count("plot ") >= 1


# --------------------------------------------------------------------------- #
# Words (stage 2): no old term left in the window
# --------------------------------------------------------------------------- #
def _visible_texts(win):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (QAbstractButton, QGroupBox, QLabel,
                                   QWidget)
    texts = [win.windowTitle()]
    for w in win.findChildren(QWidget):
        texts.append(w.toolTip())
        if isinstance(w, (QLabel, QAbstractButton)):
            texts.append(w.text())
        if isinstance(w, QGroupBox):
            texts.append(w.title())
    for m in win._menus:
        texts.append(m.title())
    for a in win.findChildren(QAction):
        texts += [a.text(), a.toolTip()]
    return texts


def test_no_old_terms_in_the_window(make_win):
    win = make_win()
    for text in _visible_texts(win):
        for term in labels.FORBIDDEN_TERMS:
            assert term not in (text or ""), (term, text)


def test_no_old_terms_in_the_user_guide():
    with open(os.path.join(REPO, "docs", "user-guide.md"), encoding="utf-8") as f:
        guide = f.read()
    # the "What moved where" table names the old places on purpose
    body = guide.split("<!-- /moved -->", 1)[-1]
    for term in labels.FORBIDDEN_TERMS:
        assert term not in body, term


# --------------------------------------------------------------------------- #
# Plot settings (stage 3): no setting lost, tabs, reset, engine, new ones
# --------------------------------------------------------------------------- #
#: every key "Advanced settings" wrote before A027 (its _apply_and_accept)
OLD_DIALOG_KEYS = [
    "title_var", "offset_var", "xoffset_var", "key_placement", "showx1",
    "showy1", "showx2", "showy2", "x2label", "y2label", "x1color", "y1color",
    "x2color", "y2color", "x2_unit", "x2label_auto", "x2tics", "y2range1",
    "y2range2", "logy2", "y2tics", "transparency", "borderwidth",
    "bordercolor", "xtics", "ytics", "logx", "customcommands", "comment_var",
    "mpl_texsystem", "mpl_usetex", "mpl_font_family", "mpl_rcfonts",
    "mpl_preamble",
]
#: moved in from the main window (A027)
MOVED_IN_KEYS = ["plot_engine"]
#: added by A027 (plot_style)
NEW_KEYS = ["font_family", "font_size", "legend_font_size", "line_width",
            "legend_show", "legend_box", "plot_width", "plot_height",
            "plot_size_unit"]
#: added by A028 (the matplotlib style)
A028_KEYS = ["mpl_style"]
#: added by A059 (the second y axis as a conversion of y1)
A059_KEYS = ["y2_mode", "y2_factor", "y2_offset", "y2_formula", "y2label_auto"]
#: added by A060 (the presets of that conversion: count rate, activity)
A060_KEYS = ["y2_eff_mode", "y2_eff", "y2_energy", "y2_igamma_mode",
             "y2_igamma", "y2_igamma_unit", "y2_nuclide", "y2_line",
             "y2_activity_unit"]


def _other_values():
    """A value other than the default for every dialog key."""
    from plotspe.core.units import units_for
    d = P.EXTRA_CONFIG[0]
    vals = {}
    for key in OLD_DIALOG_KEYS + MOVED_IN_KEYS + NEW_KEYS + A028_KEYS + A059_KEYS + A060_KEYS:
        dv = d.get(key)
        if isinstance(dv, bool):
            vals[key] = not dv
        elif key.endswith("color"):
            vals[key] = "#123456"
        else:
            vals[key] = "7"
    vals.update(key_placement="bottom left in", x2_unit=units_for(False)[0],
                legend_box="box", plot_size_unit="in",
                plot_engine="matplotlib", mpl_style="modern",
                mpl_texsystem="xelatex",
                customcommands="set xtics 100", mpl_preamble="% eigen",
                comment_var="Kommentar", y2range1="1", y2range2="9",
                y2_mode="formula", y2_formula="sqrt(y)",
                y2_eff_mode="curve", y2_igamma_mode="library",
                y2_igamma_unit="fraction", y2_nuclide="Cs-137",
                y2_line="662", y2_activity_unit="kBq")
    return vals


def _dialog(settings, qapp):
    from plotspe.gui_modern.widgets import PlotSettingsDialog
    state = GuiState(rows=[SpectrumRow(file_path=MINI)], settings=settings)
    return state, PlotSettingsDialog(state, None, nuclide_database="")


def test_every_setting_of_before_is_still_in_the_dialog(qapp):
    _state, dlg = _dialog(dict(P.EXTRA_CONFIG[0]), qapp)
    keys = dlg.field_keys()
    assert sorted(keys) == sorted(OLD_DIALOG_KEYS + MOVED_IN_KEYS + NEW_KEYS
                                  + A028_KEYS + A059_KEYS + A060_KEYS)
    assert len(keys) == len(set(keys))
    for key in NEW_KEYS + A028_KEYS + A059_KEYS + A060_KEYS:
        assert key in P.EXTRA_CONFIG[0]          # a default = as before
    dlg.deleteLater()


def test_every_setting_shows_and_writes_back_its_value(qapp):
    """Non-default values in, OK out: each key comes back unchanged — the
    dialog reads every setting into its field and writes it back."""
    vals = _other_values()
    state, dlg = _dialog(dict(P.EXTRA_CONFIG[0], **vals), qapp)
    dlg._apply_and_accept()
    for key, value in vals.items():
        assert state.settings[key] == value, key
    dlg.deleteLater()


def test_the_tabs_and_their_reset(qapp):
    vals = _other_values()
    state, dlg = _dialog(dict(P.EXTRA_CONFIG[0], **vals), qapp)
    titles = [dlg.tabs.tabText(i) for i in range(dlg.tabs.count())]
    assert titles == ["Graph", "Axes", "Frame && ticks", "Engine",
                      "Custom gnuplot", "Nuclide data"]
    dlg.reset_tab("Graph")
    dlg._apply_and_accept()
    graph = {k for k, (_g, _s, t) in dlg._fields.items() if t == "Graph"}
    assert {"title_var", "font_size", "legend_show", "plot_width"} <= graph
    for key in graph:
        assert state.settings[key] == P.EXTRA_CONFIG[0][key], key
    # the other tabs keep their values
    for key in ("x1color", "borderwidth", "plot_engine", "customcommands"):
        assert state.settings[key] == vals[key]
    dlg.deleteLater()


def test_engine_specific_fields_are_greyed_not_hidden(qapp):
    _state, dlg = _dialog(dict(P.EXTRA_CONFIG[0]), qapp)
    assert dlg.engine.currentText() == "gnuplot"
    assert dlg.font_family.isEnabled() and not dlg.mpl_usetex.isEnabled()
    dlg.engine.setCurrentText("matplotlib")
    assert not dlg.font_family.isEnabled() and dlg.mpl_usetex.isEnabled()
    assert not dlg.font_family.isHidden() and not dlg.mpl_usetex.isHidden()
    dlg.deleteLater()


def test_the_engine_chosen_in_the_dialog_draws_show_plot(make_win, cwd,
                                                         monkeypatch):
    from plotspe.core import mpl_backend
    win = make_win()
    assert "gnuplot" in win.preview_group.title()

    def choose(dlg):
        dlg.engine.setCurrentText("matplotlib")
        dlg._apply_and_accept()
        return True
    win._exec_dialog = choose
    win._actions["plot_settings"].trigger()
    assert win.state.get("plot_engine") == "matplotlib"
    assert "matplotlib" in win.preview_group.title()
    shown = []
    monkeypatch.setattr(mpl_backend, "matplotlib_available", lambda: True)
    monkeypatch.setattr(mpl_backend, "show_interactive",
                        lambda spec, settings: shown.append(spec))
    monkeypatch.setattr(win._interactive, "plot", lambda state: shown.append(
        "gnuplot"))
    win._actions["show_plot"].trigger()
    assert len(shown) == 1 and shown[0] != "gnuplot"


def test_no_engine_and_automation_fields_left_in_the_window(make_win):
    from PySide6.QtWidgets import QComboBox
    win = make_win()
    for combo in win.findChildren(QComboBox):
        items = {combo.itemText(i) for i in range(combo.count())}
        assert "matplotlib" not in items and "Auto plot" not in items


# --------------------------------------------------------------------------- #
# The new style settings act in both engines (stage 3)
# --------------------------------------------------------------------------- #
def _gp(settings):
    from plotspe.gui_modern import driver
    state = GuiState(rows=[SpectrumRow(file_path=MINI)],
                     settings=dict(P.EXTRA_CONFIG[0], **settings))
    return driver.build_gp_commands(state, "d.dat")


def test_style_defaults_change_no_gnuplot_command():
    base = {k: v for k, v in P.EXTRA_CONFIG[0].items() if k not in NEW_KEYS}
    from plotspe.gui_modern import driver
    for target in ("png", "pdf", "interactive window"):
        old = GuiState(rows=[SpectrumRow(file_path=MINI)],
                       settings=dict(base, outputradio=target))
        new = GuiState(rows=[SpectrumRow(file_path=MINI)],
                       settings=dict(P.EXTRA_CONFIG[0], outputradio=target))
        assert driver.build_gp_commands(old, "d.dat") == \
            driver.build_gp_commands(new, "d.dat")


def test_style_settings_in_gnuplot():
    cmds = _gp(dict(font_family="Arial", font_size="14", legend_font_size="9",
                    line_width="2.5", legend_box="box", outputradio="pdf",
                    plot_width="12", plot_height="8"))
    text = "\n".join(cmds)
    assert 'set xlabel font "Arial,14"' in text
    assert 'set tics font "Arial,14"' in text
    assert 'set key font "Arial,9"' in text
    assert "set key box" in text
    assert "linewidth 2.5" in text
    assert "set terminal pdf size 12cm,8cm" in text
    # the custom commands still come after them (they win)
    assert text.index("set key box") < text.index(
        P.EXTRA_CONFIG[0]["customcommands"].splitlines()[0]) \
        if P.EXTRA_CONFIG[0]["customcommands"].strip() else True
    off = "\n".join(_gp(dict(legend_show=False, outputradio="png",
                              plot_width="4", plot_height="3",
                              plot_size_unit="in")))
    assert "unset key" in off
    assert "set terminal pngcairo size 400,300 enhanced" in off


def test_gnuplot_png_has_the_chosen_size(tmp_path, monkeypatch):
    import struct
    from plotspe.gui_modern import plotting
    monkeypatch.chdir(str(tmp_path))
    state = GuiState(rows=[SpectrumRow(file_path=MINI)], settings=dict(
        P.EXTRA_CONFIG[0], outputradio="png", outputname="gross",
        plot_width="4", plot_height="3", plot_size_unit="in"))
    plotting.plot_to_file(state)
    with open(str(tmp_path / "gross.png"), "rb") as f:
        head = f.read(24)
    assert struct.unpack(">II", head[16:24]) == (400, 300)


def test_style_settings_in_matplotlib():
    pytest.importorskip("matplotlib")
    from plotspe.core import mpl_backend
    from plotspe.gui_modern import driver

    def figure(**settings):
        state = GuiState(rows=[SpectrumRow(file_path=MINI, label="a")],
                         settings=dict(P.EXTRA_CONFIG[0], plotstyle="Steps",
                                       **settings))
        spec = driver.build_plot_series(state)
        return mpl_backend._build_figure(spec), spec
    fig, _spec = figure()
    ax = fig.axes[0]
    assert ax.get_legend() is not None
    assert ax.get_legend().get_frame_on()        # matplotlib's default box
    widths = {round(p.get_linewidth(), 3) for p in ax.patches}
    assert 1.0 in widths
    assert tuple(fig.get_size_inches()) == (6.4, 4.8)
    fig, _spec = figure(legend_show=False)
    assert fig.axes[0].get_legend() is None
    fig, _spec = figure(legend_box="nobox", legend_font_size="9",
                        line_width="2.5", plot_width="10",
                        plot_height="5", plot_size_unit="cm")
    leg = fig.axes[0].get_legend()
    assert not leg.get_frame_on()
    assert leg.get_texts()[0].get_fontsize() == 9
    assert 2.5 in {round(p.get_linewidth(), 3) for p in fig.axes[0].patches}
    w, h = fig.get_size_inches()
    assert abs(w - 10 / 2.54) < 1e-9 and abs(h - 5 / 2.54) < 1e-9
    assert mpl_backend._rc_params(dict(font_size="13"))["font.size"] == 13
    assert "font.size" not in mpl_backend._rc_params({})


def test_the_live_preview_shows_the_style(monkeypatch):
    """The preview draws from the same command list: what the Graph tab
    sets is visible there before saving."""
    from plotspe.gui_modern import plotting
    seen = []

    def capture(cmds, *a, **k):
        seen.append("\n".join(cmds))
        raise RuntimeError("stop")
    monkeypatch.setattr(plotting, "run_script", capture)
    state = GuiState(rows=[SpectrumRow(file_path=MINI)], settings=dict(
        P.EXTRA_CONFIG[0], legend_show=False, font_size="15"))
    try:
        plotting.render_preview_png(state)
    except Exception:
        pass
    assert seen and "unset key" in seen[0]
    assert 'set xlabel font ",15"' in seen[0]


def test_interactive_gnuplot_forgets_a_style_that_was_reset(monkeypatch):
    from plotspe.core import plot_style
    from plotspe.gui_modern import plotting
    sent = []

    class FakeGp:
        def c(self, cmd):
            sent.append(cmd)

        def save(self, *a, **k):
            pass

        def alive(self):
            return True
    session = plotting.InteractiveSession()
    monkeypatch.setattr(session, "_ensure", lambda: FakeGp())
    styled = GuiState(rows=[SpectrumRow(file_path=MINI)], settings=dict(
        P.EXTRA_CONFIG[0], legend_box="box", font_size="15"))
    session.plot(styled)
    assert plot_style.STYLE_RESET_COMMANDS[0] not in sent
    del sent[:]
    plain = GuiState(rows=[SpectrumRow(file_path=MINI)],
                     settings=dict(P.EXTRA_CONFIG[0]))
    session.plot(plain)
    for cmd in plot_style.STYLE_RESET_COMMANDS:
        assert cmd in sent
