"""GUI of the per-spectrum efficiency (A004): the table column (value with
red marking + Scalar|Curve), "Efficiency for new spectra" + "Apply to all",
the efficiency dialog's target, the hint for curve rows without a curve, and
a loaded session restoring its efficiency curves (and calibrations).

Offscreen, hermetic config (``conftest.py``); the application style sheet is
left untouched (``theme_qss`` patched as in ``test_inputs.track``)."""
import math
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P  # noqa: E402
from plotspe.core import configfile  # noqa: E402
from plotspe.core.efficiency import EffCurve  # noqa: E402
from plotspe.gui_modern import config_bridge, driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]
INV_E = EffCurve(coeffs=(0.0, -1.0), covariance=(), chi2=0.0, ndf=0,
                 e_min_kev=1.0, e_max_kev=100.0).to_dict()


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_win(qapp, monkeypatch):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QMessageBox
    from plotspe.gui_modern import app as app_module

    def forbidden(*args, **kwargs):
        raise AssertionError("a modal dialog was opened")

    for name in ("warning", "critical", "information", "question", "about"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(forbidden))
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    made = []

    def make(state):
        win = app_module.ModernWindow(state)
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
                                             displayroi=False, **settings))


def _row(path, eff="1", mode="scalar"):
    return SpectrumRow(file_path=path, efficiency=eff, eff_mode=mode)


# --------------------------------------------------------------------------- #
# the table column
# --------------------------------------------------------------------------- #
def test_column_shows_and_edits_the_rows_efficiency(make_win, pair):
    a, b = pair
    win = make_win(_state([_row(a, "2", "curve"), _row(b, "1")]))
    t = win.table
    assert t.table.horizontalHeaderItem(t.EFF_COL).text() == "Efficiency"
    c0, c1 = t.efficiency_cell(0), t.efficiency_cell(1)
    assert (c0.text(), c0.mode_value()) == ("2", "curve")
    assert (c1.text(), c1.mode_value()) == ("1", "scalar")
    c1.edit.setText("4")
    c1.set_mode("curve")
    assert [(r.efficiency, r.eff_mode) for r in win.state.rows] == [
        ("2", "curve"), ("4", "curve")]
    # ... and what is saved is what the table shows
    win._commit_state()
    config_bridge.save_state(win.state)
    stored = configfile.read_object(config_bridge.config_path())["config1"]
    assert [(r["efficiency"], r["eff_mode"]) for r in stored
            if r.get("file_path")] == [("2", "curve"), ("4", "curve")]


@pytest.mark.parametrize("text, red", [("2.5", False), ("1e-3", False),
                                       ("0", True), ("-1", True), ("abc", True),
                                       ("", True), ("1,5", True)])
def test_column_marks_an_invalid_value_red(make_win, pair, text, red):
    win = make_win(_state([_row(pair[0])]))
    cell = win.table.efficiency_cell(0)
    cell.edit.setText(text)
    assert cell.edit.property("invalid") == ("true" if red else "false")


def test_a_reorder_keeps_each_rows_efficiency(make_win, pair):
    a, b = pair
    win = make_win(_state([_row(a, "2"), _row(b, "3", "curve")]))
    win.table._move_row(1, 0)
    assert [(r.file_path, r.efficiency, r.eff_mode) for r in win.state.rows] == [
        (b, "3", "curve"), (a, "2", "scalar")]
    assert win.table.efficiency_cell(0).text() == "3"


def test_table_stays_usable_without_horizontal_scrolling(make_win, pair):
    from PySide6.QtCore import Qt
    win = make_win(_state([_row(pair[0])]))
    t = win.table.table
    assert t.columnWidth(win.table.EFF_COL) == 82   # compact
    assert t.minimumWidth() >= 660 + 82
    scroll = win._splitter.widget(0)
    assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
    assert scroll.minimumWidth() >= t.minimumWidth()


# --------------------------------------------------------------------------- #
# efficiency for new spectra + "Apply to all"
# --------------------------------------------------------------------------- #
def test_new_spectra_get_the_efficiency_for_new_spectra(make_win, pair):
    a, b = pair
    win = make_win(_state([_row(a, "2")]))
    win.eff.setText("3")
    win.eff_mode.setCurrentIndex(win.eff_mode.findData("curve"))
    win._add_spectrum_paths([b])
    assert [(r.efficiency, r.eff_mode) for r in win.state.rows] == [
        ("2", "scalar"), ("3", "curve")]              # the old row keeps its own
    assert win.table.efficiency_cell(1).text() == "3"
    assert config_bridge.get_efficiency()["mode"] == "curve"


def test_apply_to_all_keeps_state_config_and_preview_in_step(make_win, pair):
    a, b = pair
    win = make_win(_state([_row(a, "2", "curve"), _row(b, "1")]))
    win.eff.setText("4")
    win.eff_mode.setCurrentIndex(win.eff_mode.findData("scalar"))
    win.eff_apply_btn.click()
    assert [(r.efficiency, r.eff_mode) for r in win.state.rows] == [("4", "scalar")] * 2
    assert [(win.table.efficiency_cell(r).text(),
             win.table.efficiency_cell(r).mode_value()) for r in range(2)] == [
        ("4", "scalar")] * 2
    # preview data: every spectrum divided by 4 (1/4, 8/4)
    cols = driver.build_data_columns(win.state, win.state.enabled_filenames())
    assert (cols[0][0], cols[1][0]) == (0.25, 2.0)
    config1, _ = win.state.to_config([], [dict(DEFAULTS)])
    assert [(r["efficiency"], r["eff_mode"]) for r in config1] == [("4", "scalar")] * 2
    assert "applied to all 2 spectra" in win.statusBar().currentMessage()


def test_the_mode_for_new_spectra_switches_no_row(make_win, pair):
    win = make_win(_state([_row(pair[0], "2", "scalar")]))
    win.eff_mode.setCurrentIndex(win.eff_mode.findData("curve"))
    assert win.state.rows[0].eff_mode == "scalar"


# --------------------------------------------------------------------------- #
# curve mode without any curve is reported
# --------------------------------------------------------------------------- #
def test_curve_row_without_a_curve_is_marked_and_reported(make_win, pair,
                                                          monkeypatch):
    from plotspe.gui_modern import plotting
    monkeypatch.setattr(plotting, "render_preview_png",
                        lambda *a, **k: os.path.join(REPO, "plotspe",
                                                     "gui_modern", "assets",
                                                     "missing.png"))
    win = make_win(_state([_row(pair[0], "2", "curve"), _row(pair[1])]))
    win._refresh_preview()
    mode = win.table.efficiency_cell(0).mode
    assert mode.property("invalid") == "true"
    assert "no efficiency curve" in mode.toolTip()
    assert win.table.efficiency_cell(1).mode.property("invalid") == "false"
    # with a shared curve the mark goes away
    win.state.efficiency = {"curve": INV_E}
    win._refresh_preview()
    assert mode.property("invalid") == "false"


def test_curve_row_without_a_curve_is_said_in_the_status_bar(make_win, pair,
                                                             monkeypatch):
    from PySide6.QtGui import QImage
    from plotspe.gui_modern import plotting
    png = os.path.join(os.path.dirname(pair[0]), "p.png")
    img = QImage(20, 20, QImage.Format_RGB32)
    img.fill(0)
    img.save(png)
    monkeypatch.setattr(plotting, "render_preview_png", lambda *a, **k: png)
    monkeypatch.setattr(plotting, "last_preview_map", lambda: None)
    win = make_win(_state([_row(pair[0], "2", "curve")]))
    win._notice = None
    win._refresh_preview()
    msg = win.statusBar().currentMessage()
    assert "mini.spe" in msg and "no efficiency curve" in msg and "divided by 2" in msg


# --------------------------------------------------------------------------- #
# efficiency dialog: target this spectrum | shared
# --------------------------------------------------------------------------- #
def _fill_points(dlg):
    dlg.degree_combo.setCurrentText("1")
    dlg.points_table.setRowCount(0)
    for e, eff in ((10.0, 0.1), (20.0, 0.05), (40.0, 0.025)):
        dlg._append_point_row(e, eff)


def test_dialog_applies_and_removes_on_the_chosen_target(make_win, pair):
    from plotspe.gui_modern.calibration_ui import EfficiencyDialog
    a, b = pair
    win = make_win(_state([_row(a, "1", "curve"), _row(b, "1", "curve")]))
    dlg = EfficiencyDialog(win.state, parent=win, reference_path=b)
    targets = [dlg.target_combo.itemData(i) for i in range(dlg.target_combo.count())]
    assert targets == ["own", "shared"]
    assert "mini2.spe" in dlg.target_combo.itemText(0)
    assert dlg.target() == "shared"                 # b has no curve of its own
    # this spectrum
    dlg.target_combo.setCurrentIndex(0)
    _fill_points(dlg)
    dlg._apply()
    assert list(win.state.efficiency_curves) == [user_roi_key(b)]
    assert win.state.efficiency_curve_dict() is None          # shared untouched
    assert len(win.state.own_efficiency_points(b)) == 3
    assert driver.resolve_efficiency(win.state, win.state.rows[1]).source == "own"
    assert driver.resolve_efficiency(win.state, win.state.rows[0]).source == "missing"
    # shared: switching the target shows the shared (empty) points
    dlg.target_combo.setCurrentIndex(1)
    assert dlg.points_table.rowCount() == 0
    assert not dlg.remove_btn.isEnabled()
    _fill_points(dlg)
    dlg._apply()
    assert win.state.efficiency_curve_dict() is not None
    assert driver.resolve_efficiency(win.state, win.state.rows[0]).source == "shared"
    # "Remove" acts on the target only
    dlg.target_combo.setCurrentIndex(0)
    assert dlg.remove_btn.isEnabled() and dlg.points_table.rowCount() == 3
    dlg._remove_curve()
    assert win.state.efficiency_curves == {}
    assert win.state.efficiency_curve_dict() is not None
    assert driver.resolve_efficiency(win.state, win.state.rows[1]).source == "shared"
    dlg.close()


def test_dialog_opens_on_the_curve_that_applies(make_win, pair):
    from plotspe.gui_modern.calibration_ui import EfficiencyDialog
    a, b = pair
    state = _state([_row(a, "1", "curve")])
    state.set_own_efficiency_curve(a, INV_E, [{"energy_kev": 5.0,
                                               "efficiency": 0.2}])
    win = make_win(state)
    dlg = EfficiencyDialog(win.state, parent=win, reference_path=a)
    assert dlg.target() == "own" and dlg.points_table.rowCount() == 1
    dlg.close()
    # no spectrum at all: only the shared curve can be edited
    empty = EfficiencyDialog(_state([]), parent=win)
    assert empty.target_combo.count() == 1 and empty.target() == "shared"
    empty.close()


# --------------------------------------------------------------------------- #
# loading a session restores its whole state (efficiency + calibrations)
# --------------------------------------------------------------------------- #
def test_loading_a_session_restores_curves_and_calibrations(make_win, pair,
                                                            monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    a, b = pair
    saved = _state([_row(a, "2", "curve"), _row(b, "3")])
    saved.set_own_efficiency_curve(a, INV_E)
    saved.efficiency = {"mode": "scalar", "curve": INV_E, "points": []}
    saved.set_energy_cal(b, [1.0, 2.0, 0.0])
    config_bridge.save_session("messung", saved)
    win = make_win(_state([_row(b, "9")]))
    monkeypatch.setattr(QInputDialog, "getItem",
                        staticmethod(lambda *a, **k: ("messung", True)))
    win._load_session()
    s = win.state
    assert [(r.file_path, r.efficiency, r.eff_mode) for r in s.rows] == [
        (a, "2", "curve"), (b, "3", "scalar")]
    assert s.efficiency_curves == saved.efficiency_curves
    assert s.efficiency == saved.efficiency
    assert s.energy_cal == saved.energy_cal
    assert win.table.efficiency_cell(0).mode_value() == "curve"
    assert win.windowTitle() == "plotSPE — messung"
    # the store follows, as the dialogs keep it
    assert config_bridge.get_efficiency_curves() == saved.efficiency_curves
    assert config_bridge.get_energy_cal() == saved.energy_cal


def test_loading_a_session_writes_the_store_once(make_win, pair, monkeypatch):
    """One read and one write of the config file, not one per key."""
    from PySide6.QtWidgets import QInputDialog
    a, b = pair
    saved = _state([_row(a, "2", "curve")])
    saved.set_own_efficiency_curve(a, INV_E)
    saved.set_energy_cal(a, [1.0, 2.0, 0.0])
    saved.add_user_roi(a, 1, 3)
    config_bridge.save_session("s", saved)
    win = make_win(_state([_row(b)]))
    monkeypatch.setattr(QInputDialog, "getItem",
                        staticmethod(lambda *a, **k: ("s", True)))
    writes, reads = [], []
    real_write, real_load = configfile.write_json_atomic, configfile.load_for_update
    monkeypatch.setattr(configfile, "write_json_atomic",
                        lambda path, data, indent=4: (writes.append(path),
                                                      real_write(path, data, indent=indent)))
    monkeypatch.setattr(configfile, "load_for_update",
                        lambda path: (reads.append(path), real_load(path))[1])
    win._load_session()
    assert len(writes) == 1 and len(reads) == 1
    assert config_bridge.get_efficiency_curves() == saved.efficiency_curves
    assert config_bridge.get_energy_cal() == saved.energy_cal
    assert config_bridge.get_user_rois() == saved.user_rois


@pytest.mark.parametrize("text", ["x", "0", "-2", ""])
def test_apply_to_all_needs_a_valid_value(make_win, pair, text):
    """Never "x" into every row — the button is disabled and a direct
    call changes nothing (status bar says why)."""
    a, b = pair
    win = make_win(_state([_row(a, "2", "curve"), _row(b, "3")]))
    win.eff.setText(text)
    assert not win.eff_apply_btn.isEnabled()
    win._apply_efficiency_to_all()
    assert [(r.efficiency, r.eff_mode) for r in win.state.rows] == [
        ("2", "curve"), ("3", "scalar")]
    assert "not applied" in win.statusBar().currentMessage()
    win.eff.setText("4")
    assert win.eff_apply_btn.isEnabled()


def test_missing_curve_mark_follows_mode_and_curves_at_once(make_win, pair,
                                                           monkeypatch):
    """The mark follows a mode switch, a new row and a dialog change at
    once — with auto-refresh off and without drawing the preview."""
    from plotspe.gui_modern import plotting
    from plotspe.gui_modern.calibration_ui import EfficiencyDialog
    drawn = []
    monkeypatch.setattr(plotting, "render_preview_png",
                        lambda *a, **k: drawn.append(1))
    a, b = pair
    win = make_win(_state([_row(a, "1", "scalar"), _row(b, "1", "curve")]))
    win.autopreview.setChecked(False)
    cell = win.table.efficiency_cell
    assert cell(1).mode.property("invalid") == "true"     # marked when built
    cell(0).set_mode("curve")                             # click on the toggle
    assert cell(0).mode.property("invalid") == "true"
    cell(1).set_mode("scalar")
    assert cell(1).mode.property("invalid") == "false"
    # a shared curve from the dialog clears the mark
    dlg = EfficiencyDialog(win.state, parent=win, reference_path=a,
                           on_applied=win.table.refresh_efficiency_marks)
    dlg.target_combo.setCurrentIndex(dlg.target_combo.findData("shared"))
    _fill_points(dlg)
    dlg._apply()
    assert cell(0).mode.property("invalid") == "false"
    dlg._remove_curve()
    assert cell(0).mode.property("invalid") == "true"
    dlg.close()
    # a new spectrum added in curve mode is marked at once, too
    win.state.efficiency = {"mode": "curve"}
    win.eff_mode.setCurrentIndex(win.eff_mode.findData("curve"))
    win._add_spectrum_paths([b])
    assert cell(2).mode_value() == "curve"
    assert cell(2).mode.property("invalid") == "true"
    assert drawn == []                                    # no preview needed


def test_toggle_button_switches_scalar_and_curve(make_win, pair):
    """The compact switch is a toggle button "ε" | "ε(E)" with a tooltip."""
    win = make_win(_state([_row(pair[0], "2", "scalar")]))
    c = win.table.efficiency_cell(0)
    assert c.mode.text() == "ε" and c.mode_value() == "scalar"
    c.mode.click()
    assert c.mode.text() == "ε(E)" and win.state.rows[0].eff_mode == "curve"
    c.mode.click()
    assert win.state.rows[0].eff_mode == "scalar"
    assert "ε(E) = curve mode" in c.mode.toolTip()
    assert "positive number" in c.edit.toolTip()


_WIDTH_SCRIPT = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase, QFontMetrics
app = QApplication([])
QFontDatabase.addApplicationFont(sys.argv[2])
f = app.font(); f.setFamily("Segoe UI"); f.setPointSizeF(9.0); app.setFont(f)
from plotspe.gui_modern import app as app_module
win = app_module.build_app([])
win._add_spectrum_paths([sys.argv[3]])
win.show()
for _ in range(5):
    app.processEvents()
win._preview_timer.stop()
b = win.table.efficiency_cell(0).mode
b.setChecked(True)
fits = QFontMetrics(b.font()).horizontalAdvance(b.text()) <= b.width() - 4
y = win.table.axis_button(0)
y.setChecked(True)
fits_y = QFontMetrics(y.font()).horizontalAdvance(y.text()) <= y.width() - 4
print("RESULT", win.minimumSizeHint().width(), int(fits), int(fits_y))
win.close()
'''


@pytest.mark.skipif(not os.path.exists("C:/Windows/Fonts/segoeui.ttf"),
                    reason="Segoe UI only on Windows (the reference measurement)")
def test_window_minimum_width_fits_1366(tmp_path, pair):
    """Measured offscreen with the real Segoe UI and the app style sheet
    (13 px), in a process of its own; "ε(E)" fits its button.
    A004: <= 1290 px (an earlier A004 build had 1335, 1201 before A004).
    A005 adds the y1 | y2 column: the window must still fit 1366 px at 100 %
    (<= 1340 px), and "y2" fits its toggle. A008 (decay dialog: a button in
    the ROI panel, a Peaks menu entry) must not widen it: 1315 px before."""
    import subprocess
    import sys
    script = tmp_path / "width.py"
    script.write_text(_WIDTH_SCRIPT, encoding="utf-8")
    env = dict(os.environ, PLOTSPE_CONFIG=str(tmp_path / "cfg" / "plotConfig.json"),
               QT_QPA_PLATFORM="offscreen")
    os.makedirs(tmp_path / "cfg")
    out = subprocess.run([sys.executable, str(script), REPO,
                          "C:/Windows/Fonts/segoeui.ttf", pair[0]],
                         capture_output=True, text=True, env=env, timeout=120,
                         encoding="utf-8", errors="replace")
    line = [l for l in out.stdout.splitlines() if l.startswith("RESULT")]
    assert line, out.stderr[-2000:]
    width, fits, fits_y = (int(v) for v in line[0].split()[1:])
    print("minimum window width:", width)
    assert width <= 1315
    assert fits == 1 and fits_y == 1
