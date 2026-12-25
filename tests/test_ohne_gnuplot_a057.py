"""A057: plotSPE without gnuplot is fully usable — matplotlib draws.

* the effective engine (``plotspe.core.plot_engine``): gnuplot chosen but
  not installed -> matplotlib, the stored setting stays;
* the live preview drawn by matplotlib with a pixel<->data map read from its
  axes (linear and log x) that matches the picture;
* the window without gnuplot: preview, marker click, wheel zoom, ⇧drag ROI,
  fullscreen, "Show plot", engine title; the start note once, without a box;
* "Save plot…", the automation and the command line write their files with
  matplotlib and say so — no error, exit code 0, the config file unchanged;
* with gnuplot nothing changes (the preview stays gnuplot).

"No gnuplot" in-process: ``gnuplot_executable`` points at a file that does not
exist (and gnuplot is never run); in subprocesses: an empty PATH.
"""

import json
import math
import os
import shutil
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QMessageBox

import plotSPE as P
from plotspe import i18n
from plotspe.core import gnuplot_backend, mpl_backend, plot_engine, zoom
from plotspe.gui_modern import config_bridge, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow
from tests.test_preview_interaction import (  # noqa: F401  (fixtures)
    _big_state, _write_big_spe, make_win, qapp)
from tests.test_user_rois import _shift_drag
from tests.test_wheel_zoom import _label_pos_of_x, _wheel

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")
MINI2 = os.path.join(FIXTURES, "mini2.spe")
HAVE_GNUPLOT = gnuplot_backend.gnuplot_found()


@pytest.fixture
def no_gnuplot(monkeypatch, tmp_path):
    """No gnuplot: the program looks for one that does not exist, and
    nothing may start gnuplot."""
    monkeypatch.setattr(gnuplot_backend, "gnuplot_executable",
                        lambda *a, **k: str(tmp_path / "kein-gnuplot"))

    def _no_run(*a, **k):
        raise AssertionError("gnuplot was run although it is not there")
    monkeypatch.setattr(plotting, "run_script", _no_run)
    assert not gnuplot_backend.gnuplot_found()


@pytest.fixture
def no_matplotlib(monkeypatch):
    monkeypatch.setattr(mpl_backend, "matplotlib_available", lambda: False)


def _state(paths=(MINI, MINI2), **settings):
    colors = ("#0000ff", "#00aa00", "#aa0000")
    rows = [SpectrumRow(file_path=p, color=colors[i % 3])
            for i, p in enumerate(paths)]
    merged = dict(P.EXTRA_CONFIG[0], outputname="bild", displayroi=True)
    merged.update(settings)
    return GuiState(rows=rows, settings=merged)


# --------------------------------------------------------------------------- #
# 1. the effective engine
# --------------------------------------------------------------------------- #
def test_the_chosen_engine():
    assert plot_engine.chosen({}) == "gnuplot"
    assert plot_engine.chosen(None) == "gnuplot"
    assert plot_engine.chosen({"plot_engine": "matplotlib"}) == "matplotlib"
    assert plot_engine.chosen({"plot_engine": "etwas"}) == "gnuplot"


def test_without_gnuplot_matplotlib_stands_in(no_gnuplot):
    settings = {"plot_engine": "gnuplot"}
    assert plot_engine.stands_in(settings)
    assert plot_engine.effective(settings) == "matplotlib"
    assert plot_engine.effective({}) == "matplotlib"
    assert plot_engine.preview_engine() == "matplotlib"
    # a chosen matplotlib is no stand-in
    assert not plot_engine.stands_in({"plot_engine": "matplotlib"})
    assert plot_engine.effective({"plot_engine": "matplotlib"}) == "matplotlib"
    assert settings == {"plot_engine": "gnuplot"}          # never rewritten


def test_without_both_engines_gnuplot_stays(no_gnuplot, no_matplotlib):
    assert not plot_engine.stands_in({})
    assert plot_engine.effective({}) == "gnuplot"
    assert plot_engine.preview_engine() == "gnuplot"


def test_with_gnuplot_nothing_changes(monkeypatch):
    monkeypatch.setattr(plot_engine, "gnuplot_found", lambda: True)
    assert not plot_engine.stands_in({})
    assert plot_engine.effective({}) == "gnuplot"
    assert plot_engine.effective({"plot_engine": "matplotlib"}) == "matplotlib"
    assert plot_engine.preview_engine() == "gnuplot"


def test_latex_is_left_out_where_there_is_none(no_gnuplot, monkeypatch):
    monkeypatch.setattr(plot_engine, "tex_found", lambda: False)
    settings = {"plot_engine": "gnuplot", "mpl_usetex": True}
    drawn = plot_engine.mpl_settings(settings)
    assert drawn["mpl_usetex"] is False and drawn is not settings
    assert settings["mpl_usetex"] is True                  # stored stays
    # A058: a chosen matplotlib without TeX draws without it, too
    # (tests/test_nachlese_a058.py)
    monkeypatch.setattr(plot_engine, "tex_found", lambda: True)
    monkeypatch.setattr(plot_engine, "dvipng_found", lambda: True)
    assert plot_engine.mpl_settings(settings) is settings  # TeX is there


# --------------------------------------------------------------------------- #
# 2. the matplotlib preview and its map
# --------------------------------------------------------------------------- #
_BG = (0x22, 0x26, 0x2e)


def _pixel(img, px, py):
    r, g, b = img[int(round(py)), int(round(px)), :3]
    return tuple(int(round(v * 255)) for v in (r, g, b))


@pytest.mark.parametrize("logx", [False, True])
def test_the_matplotlib_map_matches_its_picture(no_gnuplot, tmp_path, logx):
    from matplotlib import image
    big = _write_big_spe(str(tmp_path / "big.spe"))
    state = _state([big], plotway="Single plot channels", logx=logx,
                   gridcheck=False, xrange1="100", xrange2="3000")
    state.add_user_roi(big, 1000, 1100)           # a band: 999.5 .. 1100.5
    png = plotting.render_preview_png(state)
    m = plotting.last_preview_map()
    assert m is not None and m.logx is logx
    assert (m.x_min, m.x_max) == pytest.approx((100.0, 3000.0))
    assert (m.png_w, m.png_h) == (1800, 1300)
    assert 0 < m.left < m.right < m.png_w and 0 < m.top < m.bottom < m.png_h
    # round trip px <-> x, both ends of the plot area
    for x in (150.0, 999.5, 2500.0):
        assert m.x_at(m.px_of(x)) == pytest.approx(x)
    assert m.px_of(100.0) == pytest.approx(m.left)
    assert m.px_of(3000.0) == pytest.approx(m.right)
    middle = m.x_at((m.left + m.right) / 2.0)
    assert middle == pytest.approx(math.sqrt(100.0 * 3000.0) if logx
                                   else 1550.0)
    # the map fits the picture: the user-ROI band lies where the map says
    img = image.imread(png)
    assert img.shape[:2] == (m.png_h, m.png_w)
    row = m.top + 0.3 * (m.bottom - m.top)         # above the flat 100 counts
    lo, hi = m.px_of(999.5), m.px_of(1100.5)
    assert hi - lo > 12
    assert _pixel(img, (lo + hi) / 2.0, row) != _BG          # inside: violet
    assert _pixel(img, lo + 4, row) != _BG
    assert _pixel(img, hi - 4, row) != _BG
    assert _pixel(img, lo - 4, row) == _BG                   # outside: canvas
    assert _pixel(img, hi + 4, row) == _BG
    violet = _pixel(img, (lo + hi) / 2.0, row)
    assert violet[0] > _BG[0] + 20 and violet[2] > _BG[2] + 20


def test_the_plot_area_stays_put_when_zooming(no_gnuplot, tmp_path):
    """The wheel keeps the value under the pointer only when the next
    picture has its plot area at the same pixels: the width of the last
    x tick label must not move the right edge."""
    big = _write_big_spe(str(tmp_path / "big.spe"))
    boxes = set()
    for lo, hi in (("0", "4095"), ("400", "3676"), ("3000", "0"),
                   ("2700", "300"), ("", "")):
        plotting.render_preview_png(_state(
            [big], plotway="Single plot channels", xrange1=lo, xrange2=hi))
        m = plotting.last_preview_map()
        boxes.add((round(m.left, 3), round(m.right, 3), round(m.top, 3),
                   round(m.bottom, 3)))
    assert len(boxes) == 1


@pytest.mark.parametrize("plotstyle", ["Filled steps", "steps"])
def test_the_preview_draws_the_steps(no_gnuplot, plotstyle):
    """mini.spe channel 7 holds 8 counts, mini2.spe channel 7 one: in the
    preview the blue step reaches 8 there, filled below for Filled steps."""
    from matplotlib import image
    png = plotting.render_preview_png(_state(
        plotway="Single plot channels", plotstyle=plotstyle, displayroi=False,
        gridcheck=False, yrange1="0", yrange2="10"))
    m = plotting.last_preview_map()
    img = image.imread(png)
    px = m.px_of(7.0)

    def py(y):
        return m.bottom - (m.bottom - m.top) * y / 10.0
    assert _pixel(img, px, py(9.0)) == _BG                  # above the step
    below = _pixel(img, px, py(5.0))
    assert (below != _BG) is (plotstyle == "Filled steps")
    top = [_pixel(img, px, py(8.0) + d) for d in (-1, 0, 1)]
    assert any(p[2] > 150 and p[0] < 100 for p in top)      # the blue line


def test_without_gnuplot_the_preview_is_drawn_by_matplotlib(no_gnuplot):
    state = _state(plotway="Multiple plots energy")
    png = plotting.render_preview_png(
        state, highlight=(MINI, 0), color_override={MINI2: "#777777"})
    assert plotting._valid_png(png)
    assert plotting.last_preview_map() is not None
    assert state.get("plot_engine") == "gnuplot"


@pytest.mark.skipif(not HAVE_GNUPLOT, reason="no gnuplot")
def test_with_gnuplot_the_preview_stays_gnuplot(monkeypatch):
    ran = []
    real = plotting.run_script
    monkeypatch.setattr(plotting, "run_script",
                        lambda *a, **k: ran.append(1) or real(*a, **k))

    def _no_mpl(*a, **k):
        raise AssertionError("matplotlib drew the preview beside gnuplot")
    monkeypatch.setattr(mpl_backend, "render_preview", _no_mpl)
    for engine in ("gnuplot", "matplotlib"):
        png = plotting.render_preview_png(_state(plot_engine=engine))
        assert plotting._valid_png(png)
    assert len(ran) == 2


# --------------------------------------------------------------------------- #
# 3. the window without gnuplot
# --------------------------------------------------------------------------- #
def _posf_of_x(win, x):
    m = win._preview_map
    ox, oy, sx, sy = win._pixmap_geometry()
    return QPointF(ox + m.px_of(x) * sx, oy + ((m.top + m.bottom) / 2.0) * sy)


def _click(win, posf):
    lbl = win.preview_label
    g = lbl.mapToGlobal(posf)
    app = QApplication.instance()
    app.sendEvent(lbl, QMouseEvent(QEvent.MouseButtonPress, posf, posf, g,
                                   Qt.LeftButton, Qt.LeftButton,
                                   Qt.NoModifier))
    app.sendEvent(lbl, QMouseEvent(QEvent.MouseButtonRelease, posf, posf, g,
                                   Qt.LeftButton, Qt.NoButton, Qt.NoModifier))


@pytest.mark.parametrize("plotway, logx", [
    ("Single plot channels", False), ("Single plot energy", False),
    ("Single plot channels", True), ("Single plot energy", True)])
def test_the_window_without_gnuplot_marker_and_zoom(make_win, no_gnuplot,
                                                    tmp_path, qapp, plotway,
                                                    logx):
    big = _write_big_spe(str(tmp_path / "big.spe"))        # E = 0.5 * ch
    win = make_win(_big_state(big, plotway=plotway, logx=logx))
    assert win._preview_src is not None and win._preview_map is not None
    assert "gnuplot not found" in win.preview_group.title()
    channels = "channels" in plotway
    unit = 1.0 if channels else 0.5
    # a narrow window, so a click resolves single channels
    win.xr1.setText("%g" % (1400 * unit))
    win.xr2.setText("%g" % (1600 * unit))
    win._refresh_preview()
    m = win._preview_map
    assert m.logx is logx
    assert (m.x_min, m.x_max) == pytest.approx((1400 * unit, 1600 * unit))
    _click(win, _posf_of_x(win, 1500 * unit))
    assert win._marker_ch == 1500
    _click(win, _posf_of_x(win, 1433 * unit))
    assert win._marker_ch == 1433
    # the wheel zooms about the point under the pointer
    pos = _label_pos_of_x(win, 1450 * unit)
    assert _wheel(win, pos, 120)
    lo, hi = float(win.xr1.text()), float(win.xr2.text())
    png = win._png_pixel_at(pos)
    frac = (png[0] - m.left) / (m.right - m.left)
    assert zoom.value_at(lo, hi, frac, logx) == pytest.approx(
        1450 * unit, rel=2e-3)
    win._refresh_preview()                     # the new picture: same point
    m = win._preview_map
    assert (m.x_min, m.x_max) == pytest.approx((lo, hi))
    assert m.x_at(win._png_pixel_at(pos)[0]) == pytest.approx(1450 * unit,
                                                              rel=2e-3)
    assert win.state.get("plot_engine") == "gnuplot"


def test_the_window_without_gnuplot_roi_drag_and_fullscreen(make_win,
                                                            no_gnuplot,
                                                            tmp_path, qapp):
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("600")
    win.xr2.setText("1000")
    win._refresh_preview()
    _shift_drag(qapp, win, 700, 900)
    assert win.state.user_rois_for(big) == [(700, 900)]
    win._refresh_preview()                     # drawn as a band, map kept
    assert win._preview_map is not None
    win._toggle_fullscreen()
    qapp.processEvents()
    assert win._fullscreen_win is not None
    win._refresh_preview()
    pos = _label_pos_of_x(win, 800.0)
    assert _wheel(win, pos, 120)
    assert (win.xr1.text(), win.xr2.text()) != ("600", "1000")


def test_show_plot_without_gnuplot_opens_matplotlib(make_win, no_gnuplot,
                                                    monkeypatch):
    shown = []
    monkeypatch.setattr(mpl_backend, "show_interactive",
                        lambda spec, settings: shown.append(settings))
    win = make_win(_state())

    def _no_gnuplot_window(*a, **k):
        raise AssertionError("the gnuplot window was asked for")
    monkeypatch.setattr(win._interactive, "plot", _no_gnuplot_window)
    errors = []                                  # an error box would block
    monkeypatch.setattr(QMessageBox, "critical",
                        lambda *a, **k: errors.append(a))
    win._act_show_plot()
    assert not errors
    assert len(shown) == 1
    assert win.state.get("plot_engine") == "gnuplot"


# --------------------------------------------------------------------------- #
# 4. Save plot…, automation, command line
# --------------------------------------------------------------------------- #
def test_save_plot_without_gnuplot_uses_matplotlib(no_gnuplot, tmp_path,
                                                   monkeypatch):
    monkeypatch.setattr(plot_engine, "tex_found", lambda: False)
    used = []
    real = mpl_backend.save
    monkeypatch.setattr(mpl_backend, "save", lambda spec, settings, path:
                        used.append(settings) or real(spec, settings, path))
    state = _state(plotway="Multiple plots energy")
    assert not plotting.multiple_files(state, ".pdf")   # one file: matplotlib
    for ext, magic in ((".pdf", b"%PDF"), (".png", b"\x89PNG")):
        path = str(tmp_path / ("bild" + ext))
        assert plotting.save_plot(state, path) == [path]
        with open(path, "rb") as f:
            assert f.read(4) == magic
    assert [s["mpl_usetex"] for s in used] == [False, False]
    assert state.get("plot_engine") == "gnuplot"
    assert state.get("mpl_usetex") is True
    gp = str(tmp_path / "bild.gp")                      # needs no gnuplot
    assert plotting.save_plot(state, gp)[0] == gp and os.path.isfile(gp)


def _env(tmp_path, **changes):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen",
               PYTHONIOENCODING="utf-8", PYTHONPATH=REPO,
               XDG_DATA_HOME=str(tmp_path / "xdg-data"))
    env.update(changes)
    return env


def _run(args, env, cwd):
    return subprocess.run([sys.executable] + [str(a) for a in args], env=env,
                          cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", timeout=180)


def _pdfs(folder):
    return sorted(n for n in os.listdir(str(folder)) if n.endswith(".pdf"))


def test_the_automation_plots_with_matplotlib_without_gnuplot(tmp_path):
    shutil.copy2(MINI, str(tmp_path / "a.spe"))
    cfg = tmp_path / "cfg" / "plotConfig.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps({"config1": [], "config2": [dict(
        P.EXTRA_CONFIG[0], automation_var="Auto plot", outputradio="pdf",
        outputname="auto")]}), encoding="utf-8")
    before = cfg.read_bytes()
    proc = _run([os.path.join(REPO, "plotSPE.py"), str(tmp_path / "a.spe")],
                _env(tmp_path, PATH="", PLOTSPE_CONFIG=str(cfg)), tmp_path)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "gnuplot not found — plotting with matplotlib" in proc.stdout
    assert "Traceback" not in out
    assert _pdfs(tmp_path) == ["auto.pdf"]
    assert (tmp_path / "auto.pdf").read_bytes()[:4] == b"%PDF"
    assert cfg.read_bytes() == before              # the setting stays gnuplot


def test_the_command_line_plots_with_matplotlib_without_gnuplot(tmp_path):
    shutil.copy2(MINI, str(tmp_path / "a.spe"))
    env = _env(tmp_path, PATH="")
    proc = _run(["-m", "plotspe", "plot", "a.spe", "--format", "pdf",
                 "-o", "bild"], env, tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "gnuplot not found — plotting with matplotlib" in proc.stdout
    assert _pdfs(tmp_path) == ["bild.pdf"]
    # whoever asks for gnuplot explicitly is told it is missing
    proc = _run(["-m", "plotspe", "plot", "a.spe", "--format", "pdf",
                 "-o", "zwei", "--engine", "gnuplot"], env, tmp_path)
    assert proc.returncode == 1
    assert "gnuplot could not be started" in proc.stderr
    assert _pdfs(tmp_path) == ["bild.pdf"]


# --------------------------------------------------------------------------- #
# 5. the start note, About, Plot settings
# --------------------------------------------------------------------------- #
def _start(app_module, make_win, monkeypatch):
    from PySide6.QtCore import QTimer
    made = []
    monkeypatch.setattr(app_module, "build_app",
                        lambda argv=None: made.append(make_win(_state()))
                        or made[-1])
    monkeypatch.setattr(QApplication, "exec", lambda *a: 0)
    monkeypatch.setattr(app_module._nuclides, "preload", lambda: None)
    monkeypatch.setattr(QTimer, "singleShot", lambda *a: None)
    assert app_module.main([]) == 0
    return made[0]


def _boxes():
    return [w for w in QApplication.topLevelWidgets()
            if isinstance(w, QMessageBox) and w.isVisible()]


def test_the_start_note_comes_once_and_without_a_box(make_win, qapp,
                                                     monkeypatch, no_gnuplot):
    from plotspe.gui_modern import app as app_module
    i18n.set_language("en")
    win = _start(app_module, make_win, monkeypatch)
    assert not _boxes()
    assert not hasattr(win, "_gnuplot_note")
    text = win.statusBar().currentMessage()
    assert text == i18n.tr("msg.win.gnuplot_optional")
    assert "matplotlib" in text and "optional" in text
    assert config_bridge.get_ui_pref("gnuplot_note_shown") is True
    # the next start: no note any more — the preview's title says it
    win2 = _start(app_module, make_win, monkeypatch)
    assert win2._check_gnuplot() is None
    assert "gnuplot not found" in win2.preview_group.title()
    assert not _boxes()


def test_without_both_engines_the_start_note_stays_a_box(make_win, qapp,
                                                         monkeypatch,
                                                         no_gnuplot,
                                                         no_matplotlib):
    from plotspe.gui_modern import app as app_module
    i18n.set_language("en")
    win = _start(app_module, make_win, monkeypatch)
    note = win._gnuplot_note
    try:
        assert note.isVisible()
        assert "gnuplot could not be started" in note.text()
    finally:
        note.close()


def test_about_says_gnuplot_is_optional(make_win, no_gnuplot):
    win = make_win(_state())
    i18n.set_language("en")
    text = win._about_html()
    assert "Plot engine: matplotlib — gnuplot was not found" in text
    assert "gnuplot is optional" in text
    i18n.set_language("de")
    try:
        assert "gnuplot ist optional" in win._about_html()
    finally:
        i18n.set_language("en")


def test_plot_settings_say_matplotlib_stands_in(qapp, no_gnuplot):
    from PySide6.QtWidgets import QLabel
    from plotspe.gui_modern.widgets import PlotSettingsDialog
    i18n.set_language("en")
    dlg = PlotSettingsDialog(_state(), None, nuclide_database="")
    try:
        texts = [lbl.text() for lbl in dlg.findChildren(QLabel)]
        assert any(i18n.tr("dialog.plot_settings.engine_stand_in") in t
                   for t in texts)
        assert dlg.engine.currentText() == "gnuplot"    # the choice stays
    finally:
        dlg.deleteLater()


@pytest.mark.parametrize("key", [
    "msg.win.gnuplot_optional", "status.engine_stand_in",
    "dialog.about.gnuplot_optional", "msg.console.gnuplot_stand_in",
    "dialog.plot_settings.engine_stand_in"])
def test_the_new_texts_are_there_in_both_languages(key):
    from plotspe.lang import de, en
    assert key in en.TEXTS and key in de.TEXTS
    assert en.TEXTS[key] != de.TEXTS[key]
