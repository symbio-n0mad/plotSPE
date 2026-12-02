"""GUI of the second y axis (A005): the y1 | y2 toggle per spectrum row
keeps state, config, session and preview in step; the "Second y axis" group
in Advanced settings (range, log scale, ticks — plus the label, colour and
visibility that moved there); old configs show every row on y1; the table
stays usable without horizontal scrolling (the window width itself is
measured in ``test_efficiency_gui.test_window_minimum_width_fits_1366``).

Offscreen, hermetic config (``conftest.py``); the application style sheet is
left untouched (``theme_qss`` patched as in ``test_inputs``); no modal
dialog is opened on the desktop."""
import json
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P  # noqa: E402
from plotspe.core import configfile  # noqa: E402
from plotspe.gui_modern import config_bridge, driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_win(qapp, monkeypatch):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QMessageBox
    from plotspe.gui_modern import app as app_module, plotting

    def forbidden(*args, **kwargs):
        raise AssertionError("a modal dialog was opened")

    for name in ("warning", "critical", "information", "question", "about"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(forbidden))
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    # the preview itself is tested with real gnuplot in test_second_y_axis
    drawn = []
    monkeypatch.setattr(plotting, "render_preview_png",
                        lambda state, **k: drawn.append(state.copy()))
    made = []

    def make(state):
        win = app_module.ModernWindow(state)
        win.drawn = drawn
        made.append(win)
        return win

    yield make
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


@pytest.fixture
def pair(tmp_path):
    a, b = str(tmp_path / "mini.spe"), str(tmp_path / "mini2.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), a)
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), b)
    return a, b


def _state(rows, **settings):
    return GuiState(rows=rows, settings=dict(DEFAULTS, outputname="out",
                                             displayroi=False,
                                             roicolor="#ff0000", **settings))


def _row(path, axis=1):
    return SpectrumRow(file_path=path, y_axis=axis)


def _axes(win):
    return [win.table.axis_button(r).text()
            for r in range(win.table.table.rowCount())]


# --------------------------------------------------------------------------- #
# the toggle in the spectrum table
# --------------------------------------------------------------------------- #
def test_toggle_shows_and_switches_the_rows_axis(make_win, pair):
    a, b = pair
    win = make_win(_state([_row(a, 1), _row(b, 2)]))
    t = win.table
    assert t.table.horizontalHeaderItem(t.AXIS_COL).text() == "y"
    assert _axes(win) == ["y1", "y2"]
    assert "y2 = secondary axis" in t.axis_button(0).toolTip()
    t.axis_button(0).click()
    assert _axes(win) == ["y2", "y2"]
    assert [r.y_axis for r in win.state.rows] == [2, 2]
    t.axis_button(1).click()
    assert [r.y_axis for r in win.state.rows] == [2, 1]
    # what is saved is what the table shows
    win._commit_state()
    config_bridge.save_state(win.state)
    stored = configfile.read_object(config_bridge.config_path())["config1"]
    assert [r["y_axis"] for r in stored if r.get("file_path")] == [2, 1]


def test_toggle_refreshes_the_preview_with_the_new_axis(make_win, pair):
    a, b = pair
    win = make_win(_state([_row(a, 1), _row(b, 1)]))
    win.autopreview.setChecked(True)
    win._preview_timer.stop()
    win.drawn.clear()
    win.table.axis_button(1).click()
    assert win._preview_timer.isActive()           # debounced refresh scheduled
    win._preview_timer.stop()
    win._refresh_preview()
    assert [r.y_axis for r in win.drawn[-1].rows] == [1, 2]
    plot = [c for c in driver.build_gp_commands(win.drawn[-1], "d.csv")
            if c.startswith("plot ")][0]
    # mini2, no ROI overlays shown: its curve + the closing box of its last
    # channel (Filled steps in pieces, A019)
    assert plot.count("axes x1y2") == 2
    assert plot.count("$2/") == 2


def test_reorder_and_new_rows_keep_their_axis(make_win, pair):
    a, b = pair
    win = make_win(_state([_row(a, 2), _row(b, 1)]))
    win.table._move_row(1, 0)
    assert [(r.file_path, r.y_axis) for r in win.state.rows] == [(b, 1), (a, 2)]
    assert _axes(win) == ["y1", "y2"]
    win._add_spectrum_paths([a])                   # a NEW spectrum: on y1
    assert [r.y_axis for r in win.state.rows] == [1, 2, 1]
    assert _axes(win) == ["y1", "y2", "y1"]


def test_old_config_shows_every_row_on_y1(make_win, _isolated_config):
    data = {"config1": [{"file_path": os.path.join(FIXTURES, "mini.spe")},
                        {"file_path": os.path.join(FIXTURES, "mini2.spe")}],
            "config2": [{k: v for k, v in DEFAULTS.items()
                         if k not in ("y2range1", "y2range2", "logy2", "y2tics")}]}
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(data, f)
    win = make_win(config_bridge.load_state())
    assert _axes(win) == ["y1", "y1"]
    assert [r.y_axis for r in win.state.rows] == [1, 1]


def test_loading_a_session_restores_the_axes(make_win, pair, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    a, b = pair
    saved = _state([_row(a, 2), _row(b, 1)], logy2=True, y2range1="1",
                   y2range2="99", y2tics=False)
    config_bridge.save_session("achsen", saved)
    win = make_win(_state([_row(b, 1)]))
    monkeypatch.setattr(QInputDialog, "getItem",
                        staticmethod(lambda *a, **k: ("achsen", True)))
    win._load_session()
    assert [r.y_axis for r in win.state.rows] == [2, 1]
    assert _axes(win) == ["y2", "y1"]
    assert (win.state.get("logy2"), win.state.get("y2range1"),
            win.state.get("y2range2"), win.state.get("y2tics")) == (
        True, "1", "99", False)


def test_applying_a_configuration_shows_its_axes(make_win, pair, tmp_path):
    a, b = pair
    template = str(tmp_path / "vorlage.json")
    config_bridge.export_config(template, _state([_row(a, 1), _row(b, 2)],
                                                 logy2=True))
    win = make_win(_state([_row(a, 1)]))
    win._open_inputs(configs=[template])
    assert _axes(win) == ["y1", "y2"]
    assert win.state.get("logy2") is True


def test_table_stays_usable_without_horizontal_scrolling(make_win, pair):
    from PySide6.QtCore import Qt
    win = make_win(_state([_row(pair[0], 2)]))
    t = win.table.table
    assert t.columnWidth(win.table.AXIS_COL) == 32
    assert t.minimumWidth() >= 660 + 82 + 32
    scroll = win._splitter.widget(0)
    assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
    assert scroll.minimumWidth() >= t.minimumWidth()
    button = win.table.axis_button(0)
    assert button.width() <= t.columnWidth(win.table.AXIS_COL)


# --------------------------------------------------------------------------- #
# Advanced settings: "Second y axis"
# --------------------------------------------------------------------------- #
def _group(dlg, title):
    from PySide6.QtWidgets import QGroupBox
    return next(g for g in dlg.findChildren(QGroupBox) if g.title() == title)


def test_second_y_axis_group_edits_the_settings(make_win, pair):
    from plotspe.gui_modern.widgets import AdvancedSettingsDialog
    win = make_win(_state([_row(pair[0], 2)], y2range1="", y2range2="",
                          logy2=False, y2tics=True, showy2=False))
    dlg = AdvancedSettingsDialog(win.state, win)
    group = _group(dlg, "Second y axis")
    # range, log scale, ticks — and label/colour/visibility moved here
    for w in (dlg.y2r1, dlg.y2r2, dlg.logy2, dlg.y2tics, dlg.showy2,
              dlg.y2label, dlg.y2color):
        assert group.isAncestorOf(w)
    assert not _group(dlg, "Axes labels, visibility && colours").isAncestorOf(dlg.showy2)
    from PySide6.QtWidgets import QLabel
    assert any("act on y1" in lbl.text() for lbl in group.findChildren(QLabel))
    dlg.y2r1.setText("10"); dlg.y2r2.setText("*")
    dlg.logy2.setChecked(True); dlg.y2tics.setChecked(False)
    dlg.showy2.setChecked(True); dlg.y2label.setText("Rate")
    dlg._apply_and_accept()
    s = win.state.settings
    assert (s["y2range1"], s["y2range2"], s["logy2"], s["y2tics"],
            s["showy2"], s["y2label"]) == ("10", "*", True, False, True, "Rate")
    cmds = driver.build_gp_commands(win.state, "d.csv")
    assert {"set y2range [10:*]", "set logscale y2", "unset y2tics"} <= set(cmds)
    assert 'set y2label "Rate" textcolor rgb "#000000"' in cmds


def test_second_y_axis_group_shows_the_stored_values_and_marks_bad_bounds(
        make_win, pair):
    from plotspe.gui_modern.widgets import AdvancedSettingsDialog
    win = make_win(_state([_row(pair[0])], y2range1="1", y2range2="1e4",
                          logy2=True, y2tics=False))
    dlg = AdvancedSettingsDialog(win.state, win)
    assert (dlg.y2r1.text(), dlg.y2r2.text()) == ("1", "1e4")
    assert dlg.logy2.isChecked() and not dlg.y2tics.isChecked()
    assert dlg.y2r1.property("invalid") == "false"
    dlg.y2r1.setText("abc")
    assert dlg.y2r1.property("invalid") == "true"
    dlg.y2r1.setText("*<100")
    assert dlg.y2r1.property("invalid") == "false"
    dlg.reject()
    # an older state without the keys opens with the defaults
    win.state.settings = {k: v for k, v in win.state.settings.items()
                          if not k.startswith("y2range") and k not in ("logy2", "y2tics")}
    dlg = AdvancedSettingsDialog(win.state, win)
    assert (dlg.y2r1.text(), dlg.logy2.isChecked(), dlg.y2tics.isChecked()) == (
        "", False, True)
    dlg.reject()


def test_preview_keys_name_the_y_axis_not_y1():
    """↑↓, * and / act on y1 — on y2 while every spectrum is on y2 (A017,
    A018) — so the key bar says "y", not "y1"."""
    from plotspe.gui_modern.app import PREVIEW_SHORTCUTS
    descs = dict(PREVIEW_SHORTCUTS)
    assert descs["↑↓/F5 F6"] == "y-zoom"
    assert descs["*"] == "auto y" and descs["⁄"] == "log y"
