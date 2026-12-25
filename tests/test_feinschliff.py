"""A012 — Feinschliff aus A001–A009 (points 15, 16, 18, 21, 22,
23, 25, 27, 28 of the A010 sheet plus the additions of 2026-11-18).

One section per point. Tests only import modules that already existed before
A012 and reach new names through the behaviour they change (A010: a test
that only fails at its import proves little). Fixtures: ``mini.spe`` =
counts 1..8, live 100 s, E = ch; ``mini2.spe`` = counts 8..1, live 200 s.
Hermetic config (``conftest.py``), offscreen, no modal dialog."""
import math
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P  # noqa: E402
from plotspe.core import validation  # noqa: E402
from plotspe.core.efficiency import EffCurve, efficiency_vector  # noqa: E402
from plotspe.core import spectrum_math  # noqa: E402
from plotspe.gui_modern import driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]


def _read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def pair(tmp_path):
    a = str(tmp_path / "mini.spe")
    b = str(tmp_path / "mini2.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), a)
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), b)
    return a, b


def _state(rows, **settings):
    s = dict(DEFAULTS, outputname="out", roicolor="#ff0000",
             plotway="Single plot energy", displayroi=False)
    s.update(settings)
    return GuiState(rows=rows, settings=s)


def _row(path, eff="1", mode="scalar"):
    return SpectrumRow(file_path=path, color="#0000ff", efficiency=eff,
                       eff_mode=mode)


def _curve(b0, b1=0.0, lo=0.5, hi=100.0):
    return EffCurve(coeffs=(b0, b1), covariance=(), chi2=0.0, ndf=0,
                    e_min_kev=lo, e_max_kev=hi)


# =========================================================================== #
# Punkt 21 — Effizienz-Feinschliff
# =========================================================================== #
@pytest.mark.parametrize("text", ["inf", "-inf", "Infinity", "1e400", "nan"])
def test_a_not_finite_efficiency_is_marked_invalid(text):
    """``inf`` computes as 1 (A004) — so it is red like every other value
    that computes as 1."""
    assert not validation.is_valid_efficiency(text)
    state = _state([_row("a.spe", text)])
    assert driver.resolve_efficiency(state, state.rows[0]).scalar == 1.0


def test_large_finite_efficiencies_stay_valid():
    for text in ("1e300", "250", "0.0012"):
        assert validation.is_valid_efficiency(text), text


def test_a_curve_that_overflows_gives_no_value_instead_of_an_error():
    """ln eps = 1000: exp() would overflow — no usable efficiency (None),
    no OverflowError (A008, last point)."""
    curve = _curve(1000.0)
    assert curve.eval(10.0) is None
    assert curve.sigma(10.0) is None
    assert efficiency_vector(curve, (0, 1, 0), 4, fallback=None) == [None] * 4
    assert efficiency_vector(curve, (0, 1, 0), 4) == [1.0] * 4
    # bare coefficients overflowing inside the polynomial as well
    assert efficiency_vector((1e308, 1e308), (0, 1, 0), 4,
                             fallback=None) == [None] * 4


@pytest.mark.parametrize("b0", [1000.0, -712.0])
def test_add_and_subtract_with_an_absurd_curve_leave_channels_alone(pair, b0):
    """b0 = 1000: the curve overflows; b0 = -712: eps ~ 1e-309 > 0, but
    c / eps is inf. Both: the channel stays uncorrected — no OverflowError
    in Add/Subtract, and the plot columns stay finite."""
    a, b = pair
    # the rule of this test is "raw" (A062): with "extrapolate" such a
    # channel is empty instead (test_eff_outside)
    state = _state([_row(a, "1", "curve"), _row(b)], eff_outside="raw")
    state.set_own_efficiency_curve(a, _curve(b0).to_dict())
    plain = _state([_row(a), _row(b)])
    for aligned in (False, True):
        assert (driver.add_spectra(state, energy_aligned=aligned)[2]
                == driver.add_spectra(plain, energy_aligned=aligned)[2])
        assert (driver.subtract_spectra(state, energy_aligned=aligned)[2]
                == driver.subtract_spectra(plain, energy_aligned=aligned)[2])
    assert driver.add_spectra(state)[2] == [9] * 8
    cols = driver.build_data_columns(state, state.enabled_filenames())
    assert cols[0] == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]


def test_core_division_keeps_a_channel_whose_quotient_is_not_finite():
    out = spectrum_math.divide_by_efficiency([5, 6, 7], [1e-320, 2.0, None])
    assert out == [5.0, 3.0, 7.0]


def test_last_efficiency_clamped_is_gone():
    """Nobody read it — removed (point 21 allowed 'show or remove')."""
    assert not hasattr(driver, "last_efficiency_clamped")
    assert not hasattr(driver, "_eff_clamped_paths")


def test_efficiency_field_shows_a_long_value_in_its_tooltip(qapp):
    from plotspe.gui_modern.widgets import _EfficiencyCell
    short = _EfficiencyCell("2")
    assert "2" not in short.edit.toolTip().split("\n")[0]
    assert not short.edit.toolTip().startswith("Value:")
    long_ = _EfficiencyCell("0.000123456")
    assert long_.edit.toolTip().startswith("Value: 0.000123456\n")
    long_.edit.setText("3")
    assert not long_.edit.toolTip().startswith("Value:")
    long_.edit.setText("1.2345e-3")
    assert "1.2345e-3" in long_.edit.toolTip()


def test_docs_say_old_curve_mode_corrects_add_subtract_even_with_eff_var_1():
    conv = _read("docs/CONVENTIONS.md")
    assert "oder der alte globale Kurvenmodus mit gespeicherter Kurve" in conv
    readme = _read("README.md")
    assert "or the old global curve mode with" in readme
    assert "even\n  with `eff_var = 1`" in readme


# =========================================================================== #
# Punkt 25 — a<*<b nicht rot; Singular im x2-Hinweis
# =========================================================================== #
def test_range_bound_accepts_both_autoscale_limits():
    for s in ("0<*<100", " -5 < * < 1e3 ", "*<100", "0<*"):
        assert validation.is_valid_range_bound(s), s
    for s in ("1<2<3", "0<*<x", "*<*<1", "0<1<*", "0<*<100<200"):
        assert not validation.is_valid_range_bound(s), s


def test_x2_note_of_multiple_with_one_spectrum_is_singular(pair):
    a, b = pair  # both with the identity calibration (channel = energy)
    one = _state([_row(a)], x2_unit="channels", plotway="Multiple plots energy")
    note = driver.x2_note(one)
    assert "the spectrum has no energy calibration" in note
    assert "spectra have" not in note
    two = _state([_row(a), _row(a)], x2_unit="channels",
                 plotway="Multiple plots energy")
    assert "the spectra have no energy calibration" in driver.x2_note(two)
    single = _state([_row(a)], x2_unit="channels", plotway="Single plot energy")
    assert "the first spectrum has" in driver.x2_note(single)


# =========================================================================== #
# Punkt 23 — ROI-Farbe einheitlich #ff0000, leerer roicolor, y2-Gitter
# =========================================================================== #
@pytest.fixture
def make_win(qapp, monkeypatch):
    """ModernWindow factory: no modal dialog, application style sheet left
    untouched (``theme_qss`` patched as in ``test_inputs.track``)."""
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


@pytest.mark.parametrize("stored", [None, ""])
def test_window_shows_and_saves_red_for_a_missing_roi_colour(make_win, stored):
    """The default ``roicolor = null`` showed blue in the window and was
    saved as #0000ff, while the automation drew red: now red everywhere."""
    state = _state([], roicolor=stored)
    win = make_win(state)
    assert win.roicolor_btn.property("color_value") == "#ff0000"
    win._commit_state()
    assert state.get("roicolor") == "#ff0000"


def test_window_keeps_a_stored_roi_colour(make_win):
    state = _state([], roicolor="#0000ff")
    win = make_win(state)
    assert win.roicolor_btn.property("color_value") == "#0000ff"
    win._commit_state()
    assert state.get("roicolor") == "#0000ff"


@pytest.mark.parametrize("stored", ["", "  ", None])
def test_an_empty_roi_colour_draws_red_in_gnuplot(pair, stored):
    a, _b = pair
    state = _state([_row(a)], roicolor=stored, displayroi=True)
    assert driver.roi_color_of(state) == "#ff0000"
    cmds = driver.build_gp_commands(state, "d.csv")
    plot = next(c for c in cmds if c.startswith("plot "))
    assert 'rgb ""' not in plot and "#ff0000" in plot
    assert driver.build_plot_series(state)["roicolor"] == "#ff0000"


def _y2_state(a, axes, **settings):
    rows = [SpectrumRow(file_path=a, color="#0000ff", y_axis=ax) for ax in axes]
    return _state(rows, **settings)


def test_grid_at_the_y2_tics_only_when_every_spectrum_is_on_y2(pair):
    a, b = pair
    on = _y2_state(a, [2, 2], gridcheck=True)
    cmds = driver.build_gp_commands(on, "d.csv")
    assert "set grid y2tics" in cmds
    assert cmds.index("set grid y2tics") > cmds.index("set grid")
    for state in (_y2_state(a, [2, 1], gridcheck=True),
                  _y2_state(a, [2, 2], gridcheck=False),
                  _y2_state(a, [1, 1], gridcheck=True)):
        assert not any("y2tics" in c and "grid" in c
                       for c in driver.build_gp_commands(state, "d.csv"))


class _FakeGp:
    def __init__(self):
        self.cmds = []

    def alive(self):
        return True

    def c(self, command):
        self.cmds.append(command)

    def save(self, data, filename="tmp.dat", delimiter=" "):
        pass


def test_interactive_window_forgets_the_y2_grid(pair, monkeypatch):
    from plotspe.core.gnuplot_script import Y2_RESET_COMMANDS
    from plotspe.gui_modern import plotting
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, _b = pair
    session = plotting.InteractiveSession()
    all_y2 = _y2_state(a, [2, 2], gridcheck=True,
                       outputradio="interactive window")
    mixed = _y2_state(a, [2, 1], gridcheck=True,
                      outputradio="interactive window")
    only_y1 = _y2_state(a, [1, 1], gridcheck=True,
                        outputradio="interactive window")
    session.plot(all_y2)
    fake = session._gp
    data = fake.cmds[-1].split('"')[1]
    for state, prefix in ((all_y2, []), (mixed, ["set grid noy2tics"]),
                          (mixed, []), (all_y2, []),
                          (only_y1, list(Y2_RESET_COMMANDS))):
        fake.cmds.clear()
        session.plot(state)
        assert fake.cmds == prefix + driver.build_gp_commands(state, data)
    assert "set grid noy2tics" in Y2_RESET_COMMANDS


# =========================================================================== #
# Punkt 27 — Kleinkram aus A008
# =========================================================================== #
import sys  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_decay_gui import _area, _dialog, _write, track  # noqa: E402,F401


def _decay_state(path):
    return GuiState(rows=[SpectrumRow(file_path=path, efficiency="0.05")],
                    settings=dict(DEFAULTS, outputname="out", displayroi=True))


def test_date_fields_reach_the_calendar_ends_in_utc(track, tmp_path):
    """Qt's default limits are local time — 9999-12-31 23:59:59 came
    back as 22:59:59 (UTC+1). The fields hold UTC values, so do the limits.
    (Shows the fault only on a computer east or west of UTC.)"""
    from datetime import datetime
    from plotspe.gui_modern.decay_ui import _py, _qdt
    path = _write(str(tmp_path / "tc.spe"))
    state = _decay_state(path)
    dlg = _dialog(track, state, _area(state, path, 650))
    for when in (datetime(9999, 12, 31, 23, 59, 59), datetime(1752, 9, 14)):
        dlg.target_edit.setDateTime(_qdt(when))
        assert _py(dlg.target_edit.dateTime()) == when
    dlg.stamp_edit.setDateTime(_qdt(datetime(9999, 12, 31, 23, 59, 59)))
    assert dlg.stamp()[0] == datetime(9999, 12, 31, 23, 59, 59)


def test_workbook_does_not_compute_from_a_date_before_1900(tmp_path):
    """The dialog computes without a start then — so does the workbook
    (empty MeasStart, no target values), and it says why."""
    path = _write(str(tmp_path / "old.spe"), date="01/01/1850 00:00:00")
    state = _decay_state(path)
    state.set_assignment(path, "650-674", {"nuclide": "Cs-137",
                                           "energy_kev": 662.0})
    (spec,) = driver.xlsx_spectra(state)
    assert spec.decay and spec.measured is None and spec.target_time is None
    assert "before 1900" in spec.measured_note
    # a date from 1900 on is used as before
    path2 = _write(str(tmp_path / "new.spe"), date="01/01/1900 00:00:01")
    state2 = _decay_state(path2)
    state2.set_assignment(path2, "650-674", {"nuclide": "Cs-137",
                                             "energy_kev": 662.0})
    (spec2,) = driver.xlsx_spectra(state2)
    assert spec2.measured is not None and spec2.measured.year == 1900


def test_workbook_overflow_limit_is_ln_of_the_largest_double():
    """709.78 left a 0.3 % band at the end of the range empty; the
    limit is ln(DBL_MAX) to 15 digits, rounded down (never lets an overflow
    through)."""
    from plotspe.core import xlsx_export
    limit = float(xlsx_export.LN_MAX)
    true = math.log(sys.float_info.max)
    assert limit <= true and true - limit < 1e-11
    math.exp(limit)  # representable


def test_absurd_real_time_says_the_start_leaves_the_calendar(track, tmp_path):
    """A timestamp given as the END minus a real time of 1e15 s lies
    before year 1 — say that, not 'no timestamp'."""
    from datetime import datetime
    from plotspe.gui_modern.decay_ui import _qdt
    path = _write(str(tmp_path / "tc.spe"))
    with open(path, encoding="utf-8") as f:
        text = f.read().replace("3500 3600", "3500 1000000000000000")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    state = _decay_state(path)
    dlg = _dialog(track, state, _area(state, path, 650))
    dlg.stamp_end_radio.setChecked(True)
    dlg.stamp_edit.setDateTime(_qdt(datetime(2024, 11, 20, 11, 0, 0)))
    assert dlg.start_time() is None
    text = dlg.result_text()
    assert "outside the calendar" in text
    assert "no timestamp" not in text


# =========================================================================== #
# Punkt 16 — Rückfrage nach Start mit nicht lesbarer Config: vollständig
# =========================================================================== #
# every key "Save" writes beside config1/config2 -> how the question names it
_NAMED = {"user_rois": "your own ROIs",
          "energy_cal": "energy calibrations",
          "energy_cal_points": "calibration points",
          "efficiency": "efficiencies",
          "efficiency_curves": "efficiency curves",
          "nuclide_assignments": "nuclide assignments",
          "measurement_times": "measurement times"}


def test_unread_config_question_names_everything_it_replaces(make_win,
                                                             monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from plotspe.gui_modern import config_bridge
    asked = []

    def question(parent, title, text, *args, **kwargs):
        asked.append(text)
        return QMessageBox.No

    win = make_win(_state([]))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    monkeypatch.setitem(config_bridge._UNREAD, config_bridge._MODERN_STORE,
                        "locked")
    assert win._confirm_overwrite_unread() is False
    (text,) = asked
    # a store "Save" would write that the question does not name fails here
    assert set(config_bridge._extras_jsonable(GuiState())) == set(_NAMED)
    for words in ["spectrum rows", "settings"] + list(_NAMED.values()):
        assert words in text, words
    assert "sessions, recent files and window preferences are kept" in text


# =========================================================================== #
# Punkt 18 — Temp-Reste eines hart beendeten Schreibvorgangs; Linux-Dialoge
# =========================================================================== #
def _age(path, seconds):
    import time
    t = time.time() - seconds
    os.utime(path, (t, t))


def test_start_removes_only_old_temp_files_of_the_config(qapp, tmp_path,
                                                         monkeypatch):
    """``<config>.<pid>-<8 hex>.tmp`` older than a few minutes is a leftover
    of a hard-killed write (write_json_atomic removes its own otherwise):
    removed at the next start. Nothing else, nothing recent."""
    from plotspe.gui_modern import app as app_module, config_bridge
    from PySide6.QtWidgets import QApplication  # noqa: F401
    cfg = tmp_path / "plotConfig.json"
    monkeypatch.setattr(config_bridge, "_MODERN_STORE", str(cfg))
    monkeypatch.setattr(P, "CONFIG_FILE", str(cfg))
    names = {"old": "plotConfig.json.4711-0a1b2c3d.tmp",
             "fresh": "plotConfig.json.4712-deadbeef.tmp",
             "other": "other.json.4711-0a1b2c3d.tmp",
             "short_hex": "plotConfig.json.4711-0a1b.tmp",
             "no_pid": "plotConfig.json.x-0a1b2c3d.tmp",
             "user": "plotConfig.json.tmp"}
    for key, name in names.items():
        (tmp_path / name).write_text("{", encoding="utf-8")
        if key != "fresh":
            _age(str(tmp_path / name), 3600)
    removed = config_bridge.remove_stale_temp_files()
    assert removed == [str(tmp_path / names["old"])]
    left = sorted(p.name for p in tmp_path.iterdir())
    assert left == sorted(v for k, v in names.items() if k != "old")
    # the program start calls it (build_app, before loading the state)
    (tmp_path / names["old"]).write_text("{", encoding="utf-8")
    _age(str(tmp_path / names["old"]), 3600)
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: QApplication.instance().styleSheet()
                        if QApplication.instance() else "")
    win = app_module.build_app([])
    try:
        assert not (tmp_path / names["old"]).exists()
    finally:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()


def test_linux_file_dialogs_hide_the_long_filter_patterns(qapp, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from plotspe.core import filetypes
    from plotspe.gui_modern import widgets
    assert filetypes.hide_filter_details("linux")
    assert not filetypes.hide_filter_details("win32")
    assert not filetypes.hide_filter_details("darwin")
    hide = QFileDialog.Option.HideNameFilterDetails
    assert widgets.file_dialog_options("linux") & hide
    assert not widgets.file_dialog_options("win32") & hide
    # a dialog of the program gets the option (here: the row's file picker)
    seen = []

    def fake(*args, **kwargs):
        seen.append(kwargs.get("options"))
        return [], ""
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(fake))
    monkeypatch.setattr(sys, "platform", "linux")
    table = widgets.SpectrumTable(_state([]))
    table._pick_file(widgets._FilePathCell(""))
    assert seen and seen[0] & hide


def test_every_file_dialog_passes_the_options():
    """All QFileDialog calls of the GUI pass ``options=file_dialog_options()``."""
    import re
    folder = os.path.join(REPO, "plotspe", "gui_modern")
    calls = 0
    for name in os.listdir(folder):
        if not name.endswith(".py"):
            continue
        src = _read(os.path.join("plotspe", "gui_modern", name))
        for m in re.finditer(r"QFileDialog\.get\w+\(", src):
            calls += 1
            depth, i = 1, m.end()
            while depth:
                depth += {"(": 1, ")": -1}.get(src[i], 0)
                i += 1
            assert "options=file_dialog_options()" in src[m.end():i], (
                name, src[m.start():i])
    assert calls >= 8


# =========================================================================== #
# Punkt 22 — Dialog Advanced settings: Startbreite, "&" in Gruppentiteln
# =========================================================================== #
def test_advanced_group_titles_show_their_ampersand(qapp):
    """A single "&" is a shortcut marker in a group title (shown as an
    underline, the "&" itself disappears): every literal one is doubled."""
    import re
    from PySide6.QtWidgets import QGroupBox
    from plotspe.gui_modern.widgets import AdvancedSettingsDialog
    dlg = AdvancedSettingsDialog(_state([]))
    titles = [g.title() for g in dlg.findChildren(QGroupBox)]
    assert "Axes labels, visibility && colours" in titles
    assert "Frame && ticks" in titles
    for t in titles:
        assert not re.search(r"(?<!&)&(?!&)", t), t
    dlg.deleteLater()


_ADV_SCRIPT = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication, QScrollArea
from PySide6.QtGui import QFontDatabase
app = QApplication([])
QFontDatabase.addApplicationFont(sys.argv[2])
f = app.font(); f.setFamily("Segoe UI"); f.setPointSizeF(9.0); app.setFont(f)
from plotspe.gui_modern.theme import theme_qss
app.setStyleSheet(theme_qss(dark=True))
import plotSPE as P
from plotspe.gui_modern.state import GuiState
from plotspe.gui_modern.widgets import AdvancedSettingsDialog
geo = app.primaryScreen().availableGeometry()
d = AdvancedSettingsDialog(GuiState(rows=[], settings=dict(P.EXTRA_CONFIG[0])))
d.show()
for _ in range(5):
    app.processEvents()
sc = d.findChild(QScrollArea)
print("RESULT", geo.width(), geo.height(), d.width(), d.height(),
      sc.viewport().width(), sc.widget().minimumSizeHint().width(),
      int(sc.horizontalScrollBar().isVisible()))
'''


@pytest.mark.skipif(not os.path.exists("C:/Windows/Fonts/segoeui.ttf"),
                    reason="Segoe UI only on Windows (as the window-width test)")
def test_advanced_dialog_starts_without_sideways_scrolling_on_1366x768(tmp_path):
    """A005: at its start width of 600 px the dialog scrolled sideways
    (the groups need ~742 px). On a 1366x768 screen (offscreen, real Segoe
    UI, app style sheet) it now starts wide enough — and stays on screen."""
    import json
    import subprocess
    (tmp_path / "screen.json").write_text(json.dumps({"screens": [{
        "name": "s", "x": 0, "y": 0, "width": 1366, "height": 768,
        "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}), encoding="utf-8")
    script = tmp_path / "adv.py"
    script.write_text(_ADV_SCRIPT, encoding="utf-8")
    os.makedirs(tmp_path / "cfg")
    env = dict(os.environ,
               PLOTSPE_CONFIG=str(tmp_path / "cfg" / "plotConfig.json"),
               # relative: a "C:" in the option would end it at the colon
               QT_QPA_PLATFORM="offscreen:configfile=screen.json")
    out = subprocess.run([sys.executable, str(script), REPO,
                          "C:/Windows/Fonts/segoeui.ttf"], cwd=str(tmp_path),
                         capture_output=True, text=True, env=env, timeout=120,
                         encoding="utf-8", errors="replace")
    line = [ln for ln in out.stdout.splitlines() if ln.startswith("RESULT")]
    assert line, out.stderr[-2000:]
    sw, sh, w, h, viewport, need, hbar = (int(v) for v in line[0].split()[1:])
    assert (sw, sh) == (1366, 768)
    assert hbar == 0 and viewport >= need
    assert w <= 1366 and h <= 768


# =========================================================================== #
# Punkt 28 — Automatik-Hinweis: A027 replaced the one-time note in the window
# by the dialog "Settings > Automation at start…", which always shows the
# explanation (tests/test_automation_hint.py, tests/test_ui_layout_a027.py).
# The note's timing tests (read after its minimum time, reading time, place
# on the canvas) went with the note.
# =========================================================================== #


# --------------------------------------------------------------------------- #
# Punkt 28 — Hilfetexte; Punkt 15 — eigenes "set encoding" (nur Doku)
# A032: the multilingual help_texts are gone; what these tests asked of the
# help is now asked of the English user guide (docs/user-guide.md).
# --------------------------------------------------------------------------- #
def _guide():
    return " ".join(_read(os.path.join("docs", "user-guide.md")).split())


def test_help_says_how_to_switch_automation_off():
    assert "To switch automation off, choose *No automation*" in _guide()


def test_help_names_the_y2_rule_and_custom_ranges():
    """A018 Punkt 5: the guide says which y axis the y keys act on and that
    own ranges in the custom commands win over the range fields."""
    guide = _guide()
    assert "act on y1, or on y2 while every spectrum is on y2" in guide
    assert "| `*` | auto-scale y |" in guide and "| `/` | toggle log y |" in guide
    assert "in *Custom commands* wins over the fields" in guide


def test_help_mentions_the_python_m_start_and_set_encoding():
    guide = _guide()
    assert "not `python -m plotspe.gui_modern`" in guide
    assert "leave out an own `set encoding`" in guide
    readme = _read("README.md")
    assert "`python -m plotspe.gui_modern <files>` never starts the automation" in readme
    assert "leave out an own `set encoding …`" in readme


# =========================================================================== #
# Ergänzung (A011): Metadaten zeigen je Datei IHRE ROIs
# =========================================================================== #
def test_metadata_shows_each_files_own_rois(pair):
    """Since the original every file block listed the FIRST file's ROIs
    (``roilist[0]``). mini.spe: ROIs 2-4, 5-6; mini2.spe: ROI 3-5."""
    a, b = pair
    meta = driver.metadata(_state([_row(a), _row(b)]))
    blocks = meta["combined_string"].split("Name: ")[1:]
    assert len(blocks) == 2

    def rois_of(block):
        return block.split("ROIS: ", 1)[1].split("\n", 1)[0].split()
    assert rois_of(blocks[0]) == ["2", "4", "5", "6"]
    assert rois_of(blocks[1]) == ["3", "5"]
    info_a, info_b = meta["per_file_info"]
    assert info_a.split("ROIS: ", 1)[1].startswith("2 4, 5 6, ")
    assert info_b.split("ROIS: ", 1)[1].startswith("3 5, ")
    # the same file twice: the same ROIs in both blocks
    same = driver.metadata(_state([_row(b), _row(b)]))["combined_string"]
    b1, b2 = same.split("Name: ")[1:]
    assert rois_of(b1) == rois_of(b2)


# =========================================================================== #
# Ergänzung (A011): Parse-Cache nie kleiner als die Liste
# =========================================================================== #
def test_more_than_64_spectra_are_read_once_not_per_refresh(tmp_path,
                                                            monkeypatch):
    """With 70 spectra the LRU of 64 dropped exactly the file needed next:
    every refresh read each file several times. Now the whole list stays
    cached — a second refresh reads nothing."""
    import builtins
    from collections import OrderedDict
    monkeypatch.setattr(driver, "_parse_cache", OrderedDict())
    monkeypatch.setattr(driver, "_cache_floor", 0, raising=False)
    with open(os.path.join(FIXTURES, "mini.spe"), encoding="utf-8") as f:
        text = f.read()
    files = []
    for i in range(70):
        p = str(tmp_path / ("m%02d.spe" % i))
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace("$SPEC_ID:\n", "$SPEC_ID:\nfile %02d " % i, 1))
        files.append(p)
    state = _state([_row(p) for p in files], displayroi=True)
    opened = []
    real_open = builtins.open

    def counting_open(file, mode="r", *args, **kwargs):
        if str(mode).startswith("r") and str(file).endswith(".spe"):
            opened.append(file)
        return real_open(file, mode, *args, **kwargs)
    monkeypatch.setattr(builtins, "open", counting_open)

    def refresh():
        driver.build_data_columns(state, state.enabled_filenames())
        driver.build_gp_commands(state, "d.csv")
    refresh()
    assert len(opened) == 70                 # each file once
    del opened[:]
    refresh()
    assert opened == []                      # nothing read again
    assert len(driver._parse_cache) == 70
    # a shorter list again: the cache shrinks back to its 64 on the next use
    small = _state([_row(p) for p in files[:3]])
    driver.build_data_columns(small, small.enabled_filenames())
    driver._parse_spe(files[0])
    assert len(driver._parse_cache) == 64


# =========================================================================== #
# Ergänzung (A010, A011): HDTV-Export
# =========================================================================== #
def test_hdtv_export_writes_utf8_and_returns_its_files(tmp_path):
    """A name outside cp1252 (Δ) broke the export under Windows (locale
    encoding); now UTF-8 like the CSV export. ASCII names: same bytes."""
    from plotspe.core import export
    src = str(tmp_path / "Probe Δ.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    written = export.export_hdtv_files([src])
    assert written == [os.path.abspath(src + "-hdtv.spc_cal"),
                       os.path.abspath(src + "-hdtv.spc"),
                       os.path.abspath(src + "-hdtv.cal")]
    with open(src + "-hdtv.spc_cal", encoding="utf-8") as f:
        # A045: the key is the name of the spectrum file (as HDTV names it)
        assert f.read() == "Probe Δ.spe-hdtv.spc: 0.0   1.0   0.0\n"
    with open(src + "-hdtv.spc", encoding="utf-8") as f:
        assert f.read().split("\n#")[0].split() == [str(c) for c in range(1, 9)]


def test_hdtv_export_failure_names_the_file_and_leaves_no_half_file(
        tmp_path, monkeypatch):
    from plotspe.core import export, fsutil
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    real_open = open

    class DiskFull:
        """Opened (the file exists now), but the write fails."""
        def __init__(self, f):
            self.f = f

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.f.close()

        def write(self, text):
            raise OSError(28, "No space left on device")

    def failing(path, mode="r", *args, **kwargs):
        f = real_open(path, mode, *args, **kwargs)
        if str(path).endswith("-hdtv.spc") and "r" not in mode:
            return DiskFull(f)
        return f
    monkeypatch.setattr(fsutil, "open", failing, raising=False)
    with pytest.raises(fsutil.OutputError) as err:
        export.export_hdtv_files([src])
    assert os.path.abspath(src + "-hdtv.spc") in str(err.value)
    assert not os.path.exists(src + "-hdtv.spc")


def test_auto_to_hdtv_says_which_files_it_wrote(pair, capsys):
    from plotspe import automation
    a, _b = pair
    automation._DISPATCH["Auto to HDTV"](_state([_row(a)]))
    out = capsys.readouterr().out.splitlines()
    assert out == ["File successfully saved as: %s" % os.path.abspath(a + s)
                   for s in ("-hdtv.spc_cal", "-hdtv.spc", "-hdtv.cal")]


# =========================================================================== #
# Ergänzung (A010): die Fenster-Pipe spricht UTF-8
# =========================================================================== #
def _has_gnuplot():
    from plotspe.core.gnuplot_backend import gnuplot_executable
    exe = gnuplot_executable()
    return bool(shutil.which(exe) or os.path.exists(exe))


@pytest.mark.skipif(not _has_gnuplot(), reason="gnuplot not installed")
def test_window_pipe_sends_text_beyond_cp1252(tmp_path):
    """The persistent gnuplot (interactive window) got its commands in the
    locale encoding: under Windows a "Δ" in a title or path could not even
    be sent. Now UTF-8 + "set encoding utf8". Checked through the same pipe
    with a file terminal (no window): a name with Δ and ä is written."""
    import time
    from plotspe.core.gnuplot_backend import gp, gp_path
    target = tmp_path / "Zählrate Δ.png"
    g = gp()
    try:
        g.c("set terminal pngcairo size 300,200")
        g.c("    ")   # gnuplot (Windows) eats two characters after this
        g.c('set output "%s"' % gp_path(str(target)))
        g.c('set title "Δ Zählrate µ"')
        g.c('plot x title "β"')
        g.c("unset output")
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and not (
                target.exists() and target.stat().st_size > 0):
            time.sleep(0.1)
        assert target.exists() and target.stat().st_size > 0
        assert not [e for e in g.r(timeout=0.3) if "rror" in e or "invalid" in e]
    finally:
        try:
            g.c("quit")
        except Exception:
            pass


# =========================================================================== #
# Ergänzung (A010): Test-Hilfsleser pdf_texts und "]"
# =========================================================================== #
def test_pdf_reader_keeps_texts_with_brackets_and_parentheses(tmp_path):
    """cairo writes "Energy [keV]" as ``[(Ener)5(gy [k)8(eV])]TJ``; the
    helper of test_gnuplot_escape stopped the array at the first "]" and
    lost the text."""
    import zlib
    from test_gnuplot_escape import pdf_texts
    content = (b"BT /F1 12 Tf 10 10 Td [(Ener)5(gy [k)8(eV])]TJ ET\n"
               b"BT (a\\)b \\(c\\)) Tj ET\n"
               b"BT [(x\\\\y)-3(])]TJ ET\n"
               b"BT (nested (ok) here) Tj ET\n")
    pdf = tmp_path / "t.pdf"
    pdf.write_bytes(b"%PDF-1.5\n1 0 obj\n<< >>\nstream\n" + zlib.compress(content)
                    + b"\nendstream\nendobj\n")
    assert pdf_texts(str(pdf)) == ["Energy [keV]", "a)b (c)", "x\\y]",
                                   "nested (ok) here"]
