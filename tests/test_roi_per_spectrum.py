"""A030: the ROI colouring can be switched per spectrum.

Each spectrum row has a "ROI" switch (SpectrumRow.show_roi, config1 key
"show_roi", default on). The global "Display ROI" stays the main switch:
off = no ROI colouring anywhere; on = each spectrum after its own switch.
Checked on the content of what is drawn - the gnuplot command list (.gp,
"Save plot", Auto plot), the preview script, the matplotlib figure and a
real .pgf - plus config/session round trips, old configs, the automation
and the GUI (offscreen, hermetic config from conftest.py)."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P  # noqa: E402
from plotspe.core import configfile  # noqa: E402
from plotspe.core.gnuplot_script import build_plotlines  # noqa: E402
from plotspe.gui_modern import config_bridge, driver, labels, plotting  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]
RED = "#ff0000"
OVERLAY = 'linecolor rgb "%s"' % RED          # curves are blue / green
COLORS = ("#0000ff", "#00aa00")


@pytest.fixture
def pair(tmp_path):
    """mini.spe (two $ROI ranges) and mini2.spe (one) in tmp_path."""
    paths = []
    for name in ("mini.spe", "mini2.spe"):
        dst = str(tmp_path / name)
        shutil.copyfile(os.path.join(FIXTURES, name), dst)
        paths.append(dst)
    return paths


def _settings(**over):
    s = dict(DEFAULTS, outputname="out", roicolor=RED, displayroi=True,
             plotway="Single plot energy", plotstyle="Filled steps")
    s.update(over)
    return s


def _rows(paths, shows):
    return [SpectrumRow(file_path=p, color=COLORS[i % 2], show_roi=s)
            for i, (p, s) in enumerate(zip(paths, shows))]


def _state(paths, shows, **settings):
    return GuiState(rows=_rows(paths, shows), settings=_settings(**settings))


def _fragments(cmds, data="d.csv"):
    """All plot fragments of all "plot ..." commands, in order."""
    out = []
    for line in cmds:
        if not line.startswith("plot "):
            continue
        parts = re.split('(?="' + re.escape(data) + '" (?:every \\S+ )?using)',
                         line[len("plot "):])
        out += [p.rstrip(", ") for p in parts if p.strip()]
    return out


def _column(fragment):
    """Data column (1-based spectrum index) a fragment plots."""
    return int(re.search(r"\$(\d+)/", fragment).group(1))


def _overlay_columns(cmds, data="d.csv"):
    return sorted(_column(f) for f in _fragments(cmds, data) if OVERLAY in f)


def _gp(state):
    return driver.build_gp_commands(state, "d.csv")


def _of_column(cmds, col):
    return [f for f in _fragments(cmds) if _column(f) == col]


# =========================================================================== #
# gnuplot: .gp / Save plot / Show plot (one command list)
# =========================================================================== #
@pytest.mark.parametrize("plotway", ["Single plot energy", "Single plot channels",
                                     "Multiple plots energy"])
@pytest.mark.parametrize("style", ["Filled steps", "Standard", "Impulses"])
def test_one_switched_off_only_the_other_is_coloured(pair, plotway, style):
    both = _overlay_columns(_gp(_state(pair, [True, True], plotway=plotway,
                                       plotstyle=style)))
    assert 1 in both and 2 in both                  # the fixtures have ROIs
    first = _overlay_columns(_gp(_state(pair, [True, False], plotway=plotway,
                                        plotstyle=style)))
    second = _overlay_columns(_gp(_state(pair, [False, True], plotway=plotway,
                                         plotstyle=style)))
    assert first == [c for c in both if c == 1]
    assert second == [c for c in both if c == 2]


def test_a_switched_off_spectrum_is_drawn_as_without_rois(pair):
    """Not only no ROI colour: its curve is whole again (no gaps where the
    overlays were) - exactly as with "Display ROI" off."""
    off = _gp(_state(pair, [True, False]))
    plain = _gp(_state(pair, [True, True], displayroi=False))
    on = _gp(_state(pair, [True, True]))
    assert _of_column(off, 2) == _of_column(plain, 2)
    assert _of_column(off, 1) == _of_column(on, 1)


@pytest.mark.parametrize("shows", [[True, True], [True, False], [False, True],
                                   [False, False]])
def test_global_off_means_no_roi_colouring_whatever_the_switches(pair, shows):
    cmds = _gp(_state(pair, shows, displayroi=False))
    assert _overlay_columns(cmds) == []
    assert cmds == _gp(_state(pair, [True, True], displayroi=False))


def test_all_switched_off_is_like_global_off(pair):
    assert (_gp(_state(pair, [False, False]))
            == _gp(_state(pair, [True, True], displayroi=False)))


def test_the_switch_belongs_to_its_row_not_to_a_position(pair):
    """Reordered rows and a disabled row in between: the switch travels with
    its spectrum (the enabled rows are re-numbered, the flags must not be
    shifted onto a neighbour)."""
    a, b = pair
    state = GuiState(rows=[SpectrumRow(file_path=b, color=COLORS[0], show_roi=False),
                           SpectrumRow(file_path=a, color=COLORS[1], enabled=False,
                                       show_roi=False),
                           SpectrumRow(file_path=a, color=COLORS[1])],
                     settings=_settings())
    # plotted: b (column 1, off), a (column 2, on)
    assert set(_overlay_columns(_gp(state))) == {2}
    state.rows.reverse()      # a (on), a disabled, b (off)
    assert set(_overlay_columns(_gp(state))) == {1}


def test_build_plotlines_reads_show_roi_per_file_missing_is_on():
    def files(*shows):
        out = []
        for i, show in enumerate(shows):
            f = {"dashtype": "1", "color": COLORS[i % 2], "label": "s%d" % i,
                 "count_len": 20, "koeff": ("0", "1", "0")}
            if show is not None:
                f["show_roi"] = show
            out.append(f)
        return out
    rois = [["2 4"], ["6 8"], ["10 12"]]

    def overlays(*shows, displayroi=True):
        lines, _ = build_plotlines(True, files(*shows), "d.csv", 1.0, "steps",
                                   displayroi, RED, rois)
        return [_column(l) for l in lines if OVERLAY in l]
    assert overlays(None, None, None) == [1, 2, 3]
    assert overlays(True, False, None) == [1, 3]
    assert overlays(False, None, True) == [2, 3]
    assert overlays(True, True, True, displayroi=False) == []


def test_preview_script_follows_the_switches(pair, tmp_path):
    for shows, expected in (([True, False], {1}), ([False, True], {2}),
                            ([True, True], {1, 2})):
        cmds = plotting._preview_commands(_state(pair, shows), "d.csv",
                                          str(tmp_path / "p.png"))
        assert set(_overlay_columns(cmds)) == expected


def test_x_offset_keeps_the_overlays_and_the_switches(pair):
    """A033 Punkt 9: an x-offset shifts the overlays with their curve (before,
    gnuplot dropped every overlay while one was set); the row switches still
    decide which spectrum is coloured."""
    for shows, expected in (([True, True], [1, 1, 2]), ([True, False], [1, 1]),
                            ([False, True], [2])):
        cmds = _gp(_state(pair, shows, xoffset_var="5"))
        assert _overlay_columns(cmds) == expected
        assert _overlay_columns(_gp(_state(pair, shows))) == expected


# =========================================================================== #
# matplotlib (preview, Show plot, Save plot, PGF)
# =========================================================================== #
mpl = pytest.importorskip("matplotlib")
from plotspe.core import mpl_backend  # noqa: E402


def _reds(ax):
    from matplotlib.colors import to_hex
    lines = [ln for ln in ax.get_lines() if ln.get_color() == RED]
    patches = [p for p in ax.patches if to_hex(p.get_edgecolor()) == RED
               or to_hex(p.get_facecolor()) == RED]
    colls = [c for c in ax.collections
             if any(to_hex(col) == RED for col in c.get_edgecolor())
             or any(to_hex(col) == RED for col in c.get_facecolor())]
    return len(lines) + len(patches) + len(colls)


def _mpl_state(paths, shows, **over):
    return _state(paths, shows, mpl_usetex=False, **over)


def test_series_carry_the_switch(pair):
    spec = driver.build_plot_series(_mpl_state(pair, [True, False]))
    assert [s["show_roi"] for s in spec["series"]] == [True, False]


@pytest.mark.parametrize("style", ["Filled steps", "Standard", "Impulses"])
def test_matplotlib_colours_only_the_switched_on_spectrum(pair, style):
    import matplotlib.pyplot as plt

    def reds(paths, shows, **over):
        fig = mpl_backend._build_figure(driver.build_plot_series(
            _mpl_state(paths, shows, plotstyle=style, **over)))
        n = _reds(fig.axes[0])
        plt.close(fig)
        return n
    a, b = pair
    only_a, only_b = reds([a], [True]), reds([b], [True])
    assert only_a > 0 and only_b > 0
    assert reds(pair, [True, True]) == only_a + only_b
    assert reds(pair, [True, False]) == only_a
    assert reds(pair, [False, True]) == only_b
    assert reds(pair, [True, True], displayroi=False) == 0
    assert reds(pair, [False, True], displayroi=False) == 0


def _has_tex():
    return any(shutil.which(t) for t in ("pdflatex", "xelatex", "lualatex"))


@pytest.mark.skipif(not _has_tex(), reason="the .pgf backend needs a TeX install")
def test_pgf_contains_only_the_switched_on_rois(pair, tmp_path):
    """The real PGF output: the ROI colour appears exactly as often as for
    the switched-on spectrum alone."""
    def red_strokes(paths, shows, name, **over):
        path = str(tmp_path / (name + ".pgf"))
        state = _mpl_state(paths, shows, **over)
        mpl_backend.save(driver.build_plot_series(state), state.settings, path)
        with open(path, encoding="utf-8") as f:
            return f.read().count("{1.000000,0.000000,0.000000}")
    a, b = pair
    only_a, only_b = red_strokes([a], [True], "a"), red_strokes([b], [True], "b")
    assert only_a > 0 and only_b > 0
    assert red_strokes(pair, [True, False], "ab_on_off") == only_a
    assert red_strokes(pair, [False, True], "ab_off_on") == only_b
    assert red_strokes(pair, [True, True], "ab_off", displayroi=False) == 0


# =========================================================================== #
# configuration: old configs, hardening, round trips
# =========================================================================== #
@pytest.mark.parametrize("value, expected", [
    (True, True), (False, False), ("false", False), (" No ", False), ("off", False),
    (0, False), (1, True), ("true", True), ("yes", True), ("kaputt", True),
    (None, True), ([], True), ({"a": 1}, True), (2.5, True)])
def test_row_show_roi_is_hardened(value, expected):
    data = {"config1": [{"file_path": "a.spe", "show_roi": value}],
            "config2": [dict(DEFAULTS)]}
    parts = configfile.usable_parts(data, DEFAULTS)
    assert parts[0][0]["show_roi"] is expected
    assert GuiState.from_config(*parts).rows[0].show_roi is expected
    merged = configfile.merge_config({}, data, DEFAULTS)
    assert merged["config1"][0]["show_roi"] is expected


def test_old_config_without_the_field_shows_all_rois_as_before(pair):
    old = [{"file_path": p, "button_color": c, "dropdown_value": "line",
            "small_text": ""} for p, c in zip(pair, COLORS)]
    parts = configfile.usable_parts(
        {"config1": old, "config2": [_settings()]}, DEFAULTS)
    assert "show_roi" not in parts[0][0]          # nothing is added on load
    state = GuiState.from_config(*parts)
    assert [r.show_roi for r in state.rows] == [True, True]
    # the very command list of rows that never heard of the switch
    assert _gp(state) == _gp(_state(pair, [True, True]))
    assert set(_overlay_columns(_gp(state))) == {1, 2}


def test_to_config_writes_only_a_switched_off_row():
    """Missing = on: only the exception is written, so a config whose rows
    all show their ROIs saves back exactly as before (A007/A008 configs
    in test_decay_store, the sound configs in test_config_hardening)."""
    state = GuiState(rows=[SpectrumRow(file_path="a.spe", show_roi=False),
                           SpectrumRow(file_path="b.spe")],
                     settings=dict(DEFAULTS))
    config1, config2 = state.to_config([{}] * 4, [dict(DEFAULTS)])
    assert [r.get("show_roi", "-") for r in config1] == [False, "-", "-", "-"]
    back = GuiState.from_config(config1, config2)
    assert [r.show_roi for r in back.rows] == [False, True]
    assert [r.show_roi for r in back.copy().rows] == [False, True]


def test_save_state_and_load_state_keep_the_switches(pair):
    config_bridge.save_state(_state(pair, [False, True]))
    stored = configfile.read_object(config_bridge.config_path())["config1"]
    assert [r.get("show_roi") for r in stored if r.get("file_path")] == [False, None]
    assert [r.show_roi for r in config_bridge.load_state().rows] == [False, True]


def test_sessions_keep_the_switches(pair):
    config_bridge.save_session("nur Messung", _state(pair, [True, False]))
    loaded = config_bridge.load_session("nur Messung")
    assert [r.show_roi for r in loaded.rows] == [True, False]
    assert set(_overlay_columns(_gp(loaded))) == {1}


def test_configuration_files_keep_the_switches(pair, tmp_path):
    template = str(tmp_path / "vorlage.json")
    config_bridge.export_config(template, _state(pair, [False, True]))
    data = configfile.read_object(template)
    assert [r.get("show_roi") for r in data["config1"] if r.get("file_path")] == [
        False, None]
    config_bridge.apply_config_file(template)
    assert [r.show_roi for r in config_bridge.load_state().rows] == [False, True]


# =========================================================================== #
# automation
# =========================================================================== #
def test_automation_rows_take_the_template_switch(pair, monkeypatch):
    from plotspe import automation
    a, b = pair
    P.save_config([{"file_path": "x.spe", "show_roi": False},
                   {"file_path": "y.spe", "show_roi": "kaputt"},
                   {"file_path": "", "button_color": None}],
                  [_settings()])
    import shutil
    a2 = shutil.copyfile(a, a[:-4] + "_kopie.spe")  # a second, distinct file (A051 reads a twice-given file once)
    b2 = shutil.copyfile(b, b[:-4] + "_kopie.spe")
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", a, b, a2, b2])
    state = automation._state_from_args()
    assert [r.show_roi for r in state.rows] == [False, True, True, True]


def test_auto_plot_gnuplot_follows_the_switches(pair, monkeypatch, tmp_path):
    """"Auto plot" with gnuplot: the script it runs colours only the
    switched-on spectrum's ROIs."""
    from plotspe import automation
    a, b = pair
    P.save_config([{"file_path": "", "button_color": COLORS[0], "show_roi": False},
                   {"file_path": "", "button_color": COLORS[1]}],
                  [_settings(automation_var="Auto plot", outputradio="png")])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", a, b])
    monkeypatch.chdir(tmp_path)
    ran = []

    class _Proc:
        returncode, stdout, stderr = 0, "", ""

    def fake_run(cmds, cwd, timeout=None, runner=None):
        ran.append(list(cmds))
        return _Proc(), [], []
    monkeypatch.setattr(automation, "run_script_writing", fake_run)
    automation.run_automation()
    assert len(ran) == 1
    data = [c for c in ran[0] if c.startswith("plot ")][0].split('"')[1]
    assert set(_overlay_columns(ran[0], data)) == {2}


def test_auto_plot_matplotlib_follows_the_switches(pair, monkeypatch, tmp_path):
    from plotspe import automation
    a, b = pair
    P.save_config([{"file_path": "", "show_roi": True},
                   {"file_path": "", "show_roi": False}],
                  [_settings(automation_var="Auto plot", outputradio="png",
                             plot_engine="matplotlib", mpl_usetex=False)])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", a, b])
    monkeypatch.chdir(tmp_path)
    saved = []
    monkeypatch.setattr(mpl_backend, "save",
                        lambda spec, settings, path: saved.append(spec))
    automation.run_automation()
    assert [s["show_roi"] for s in saved[0]["series"]] == [True, False]


def test_auto_gp_export_in_a_program_run(pair, tmp_path):
    """The program itself, started with the files and a template whose
    second row has its ROI switch off (as a file manager would)."""
    a, b = pair
    template = str(tmp_path / "vorlage.json")
    with open(template, "w", encoding="utf-8") as f:
        json.dump({"config1": [{"file_path": a, "button_color": COLORS[0]},
                               {"file_path": b, "button_color": COLORS[1],
                                "show_roi": False}],
                   "config2": [_settings(automation_var="Auto gp-export",
                                         outputname="auto")]}, f)
    os.makedirs(tmp_path / "cfg", exist_ok=True)
    env = dict(os.environ, PLOTSPE_CONFIG=str(tmp_path / "cfg" / "plotConfig.json"),
               QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, os.path.join(REPO, "plotSPE.py"),
                           a, b, template], cwd=str(tmp_path), env=env,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=180)
    assert "Automation error" not in proc.stdout, proc.stdout
    with open(tmp_path / "auto.gp", encoding="utf-8") as f:
        script = f.read().splitlines()
    data = [c for c in script if c.startswith("plot ")][0].split('"')[1]
    assert set(_overlay_columns(script, data)) == {1}


# =========================================================================== #
# GUI: the table column, its context menu, the ROI analysis panel
# =========================================================================== #
@pytest.fixture(scope="module")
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


def _boxes(win):
    t = win.table
    return [t.roi_box(r).isChecked() for r in range(t.table.rowCount())]


def test_roi_column_shows_and_switches_the_rows(make_win, pair):
    win = make_win(_state(pair, [True, False]))
    t = win.table
    assert t.table.horizontalHeaderItem(t.ROI_COL).text() == "ROI"
    assert "Display ROI" in t.table.horizontalHeaderItem(t.ROI_COL).toolTip()
    assert _boxes(win) == [True, False]
    t.roi_box(0).click()
    t.roi_box(1).click()
    assert [r.show_roi for r in win.state.rows] == [False, True]
    win._commit_state()
    config_bridge.save_state(win.state)
    stored = configfile.read_object(config_bridge.config_path())["config1"]
    assert [r.get("show_roi") for r in stored if r.get("file_path")] == [False, None]


def test_switch_refreshes_the_preview(make_win, pair):
    win = make_win(_state(pair, [True, True]))
    win.autopreview.setChecked(True)
    win._preview_timer.stop()
    win.drawn.clear()
    win.table.roi_box(1).click()
    assert win._preview_timer.isActive()
    win._preview_timer.stop()
    win._refresh_preview()
    assert set(_overlay_columns(_gp(win.drawn[-1]))) == {1}


def test_reorder_delete_and_new_rows_keep_their_switch(make_win, pair):
    a, b = pair
    win = make_win(_state(pair, [False, True]))
    win.table._move_row(1, 0)
    assert [(r.file_path, r.show_roi) for r in win.state.rows] == [(b, True),
                                                                    (a, False)]
    assert _boxes(win) == [True, False]
    assert set(_overlay_columns(_gp(win.state))) == {1}
    win.table.table.selectRow(0)
    win.table._remove_selected()
    assert [(r.file_path, r.show_roi) for r in win.state.rows] == [(a, False)]
    assert _boxes(win) == [False]
    win._add_spectrum_paths([b])                  # a NEW spectrum: on
    assert [r.show_roi for r in win.state.rows] == [False, True]
    assert _boxes(win) == [False, True]


def test_context_menu_switches_all_rows(make_win, pair):
    win = make_win(_state(pair, [True, False]))
    menu = win.table.context_menu()
    acts = {a.text(): a for a in menu.actions()}
    assert set(acts) == {labels.TABLE["show_all_rois"],
                         labels.TABLE["hide_all_rois"]}
    acts[labels.TABLE["hide_all_rois"]].trigger()
    assert _boxes(win) == [False, False]
    assert [r.show_roi for r in win.state.rows] == [False, False]
    assert _overlay_columns(_gp(win.state)) == []
    acts[labels.TABLE["show_all_rois"]].trigger()
    assert _boxes(win) == [True, True]
    assert [r.show_roi for r in win.state.rows] == [True, True]
    assert win.table.context_menu() is menu        # one menu, kept


def test_context_menu_is_inactive_without_rows(make_win):
    win = make_win(GuiState(rows=[], settings=_settings()))
    assert not any(a.isEnabled() for a in win.table.context_menu().actions())


def test_old_config_shows_every_switch_on(make_win, _isolated_config):
    data = {"config1": [{"file_path": os.path.join(FIXTURES, "mini.spe")},
                        {"file_path": os.path.join(FIXTURES, "mini2.spe")}],
            "config2": [dict(DEFAULTS)]}
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(data, f)
    win = make_win(config_bridge.load_state())
    assert _boxes(win) == [True, True]


def test_loading_a_session_restores_the_switches(make_win, pair, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    config_bridge.save_session("untergrund aus", _state(pair, [True, False]))
    win = make_win(_state(pair[:1], [True]))
    monkeypatch.setattr(QInputDialog, "getItem",
                        staticmethod(lambda *a, **k: ("untergrund aus", True)))
    win._load_session()
    assert _boxes(win) == [True, False]


def test_roi_panel_lists_hidden_rois_greyed_and_not_clickable(make_win, pair):
    from PySide6.QtGui import QPalette
    a, b = pair
    win = make_win(_state(pair, [True, False]))
    win._update_roi_panel()
    rows = win._roi_rows
    assert {r["path"] for r in rows} == {a, b}       # still analysed
    t = win.roi_table
    muted = t.palette().color(QPalette.Disabled, QPalette.Text)
    for i, r in enumerate(rows):
        hidden = r["path"] == b
        assert r["shown"] is (not hidden)
        assert (t.item(i, 0).foreground().color() == muted) is hidden
        assert (labels.TABLE["roi_hidden_note"] in t.item(i, 0).toolTip()) is hidden
    hit_paths = {row["path"] for _x1, _x2, row in win._roi_hit_ranges}
    assert hit_paths == {a}


def test_table_stays_usable_with_the_roi_column(make_win, pair):
    """The ROI column does not widen the window (it must still fit 1366 px,
    tests/test_efficiency_gui.py measures it on Windows): it is taken from
    the File column's share, which keeps at least 100 px."""
    from PySide6.QtGui import QFontMetrics
    win = make_win(_state(pair, [True, True]))
    t = win.table
    tt = t.table
    assert tt.minimumWidth() == 660 + 82 + 32           # as before A030
    roi_w = tt.columnWidth(t.ROI_COL)
    assert t.roi_box(0).sizeHint().width() <= roi_w
    header = tt.horizontalHeader()
    assert QFontMetrics(header.font()).horizontalAdvance("ROI") <= roi_w - 6
    others = sum(tt.columnWidth(c) for c in range(tt.columnCount()) if c != 1)
    assert tt.minimumWidth() - others - 2 * tt.frameWidth() >= 100
