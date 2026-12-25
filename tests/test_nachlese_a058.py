"""A058: after A057 — the y autoscale of matplotlib and matplotlib without TeX.

* y autoscale over the data in the visible x window (as gnuplot does with an
  x range): zoomed in beside a high peak, the spectrum fills the height —
  in files and in the preview, lin and log, on y1 and y2;
* "Use LaTeX for text" on but no LaTeX that runs: matplotlib draws without
  it — whichever engine was chosen — with a calm note (status bar, console),
  the setting unchanged; "Save plot…", "Show plot", the automation and the
  command line; a .pgf is left as it is (it needs the TeX system anyway);
* the legend of the matplotlib preview as in the gnuplot preview: only the
  spectra's own titles;
* the preview's plot area stays put while y follows the x window, so the
  wheel keeps the value under the pointer (lin/log x, with and without y2);
* zoomed, filled lines and impulses start at 0 as in gnuplot;
* a .pgf without TeX gives the TeX message; only dvipng missing is named.
"""

import json
import os
import shutil
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe.core import gnuplot_backend, mpl_backend, plot_engine
from plotspe.gui_modern import driver, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow
from tests.test_preview_interaction import (  # noqa: F401  (fixtures)
    _write_big_spe, make_win, qapp)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINI = os.path.join(REPO, "tests", "fixtures", "mini.spe")
FLAT, PEAK = 100.0, 15201.0          # big.spe: flat 100, ch 1234 = 15201


def _state(paths, label="", y_axis=1, **settings):
    rows = [SpectrumRow(file_path=p, color="#0000ff", label=label,
                        y_axis=y_axis) for p in paths]
    merged = dict(P.EXTRA_CONFIG[0], outputname="bild", displayroi=True,
                  plotway="Single plot energy")
    merged.update(settings)
    return GuiState(rows=rows, settings=merged)


@pytest.fixture
def big(tmp_path):
    return _write_big_spe(str(tmp_path / "big.spe"))   # E = 0.5 * ch


@pytest.fixture
def no_gnuplot(monkeypatch, tmp_path):
    monkeypatch.setattr(gnuplot_backend, "gnuplot_executable",
                        lambda *a, **k: str(tmp_path / "kein-gnuplot"))
    assert not gnuplot_backend.gnuplot_found()


@pytest.fixture
def no_tex(monkeypatch):
    monkeypatch.setattr(plot_engine, "tex_found", lambda: False)


def _file_axes(state):
    fig = mpl_backend._build_figure(driver.build_plot_series(state))
    return fig.axes


# --------------------------------------------------------------------------- #
# 1. y over the visible data
# --------------------------------------------------------------------------- #
def test_the_visible_extent_in_numbers():
    s = {"x": [float(k) for k in range(10)],
         "y": [1.0, 2.0, 3.0, 100.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]}
    ext = mpl_backend.visible_y_extent
    assert ext([s], 3.4, 5.4) == (5.0, 6.0)          # points 4, 5
    assert ext([s], 5.4, 3.4) == (5.0, 6.0)          # a mirrored window
    # steps: channel 3 covers 2.5 .. 3.5 and reaches into the window
    assert ext([s], 3.4, 5.4, steps=True) == (5.0, 100.0)
    assert ext([s], 0.0, 9.0) == (1.0, 100.0)
    assert ext([s], 3.4, 5.4, to_zero=True) == (0.0, 6.0)
    assert ext([s], 20.0, 30.0) is None              # nothing in the window
    t = {"x": [0.0, 1.0, 2.0, 3.0], "y": [0.0, -1.0, 3.0, float("nan")]}
    assert ext([t], 0.0, 3.0) == (-1.0, 3.0)
    assert ext([t], 0.0, 3.0, log=True) == (3.0, 3.0)   # only y > 0
    assert ext([t], 0.0, 3.0, log=True, to_zero=True) == (3.0, 3.0)
    assert ext([t], 0.0, 1.0, log=True) is None


@pytest.mark.parametrize("plotstyle", ["Filled steps", "Standard"])
@pytest.mark.parametrize("logy", [False, True])
def test_zoomed_in_beside_the_peak_y_fits_the_window(big, plotstyle, logy):
    # 1000 .. 2000 keV = channels 2000 .. 4000; the peak (617 keV) is outside
    zoomed = _state([big], plotstyle=plotstyle, logcheck=logy,
                    xrange1="1000", xrange2="2000")
    lo, hi = _file_axes(zoomed)[0].get_ylim()
    if logy:
        assert 1.0 <= lo < FLAT < hi <= 2000.0
    else:
        assert 90.0 <= lo < FLAT < hi <= 110.0
    # the whole spectrum (no x range) as before: the peak sets the top
    lo, hi = _file_axes(_state([big], plotstyle=plotstyle, logcheck=logy)
                        )[0].get_ylim()
    assert hi > PEAK
    # the peak inside the window: it sets the top again
    lo, hi = _file_axes(_state([big], plotstyle=plotstyle, logcheck=logy,
                               xrange1="500", xrange2="700"))[0].get_ylim()
    assert hi > PEAK


def test_a_set_y_bound_wins_the_other_follows_the_window(big):
    axes = _file_axes(_state([big], xrange1="1000", xrange2="2000",
                             yrange1="0"))
    lo, hi = axes[0].get_ylim()
    assert lo == 0.0 and FLAT < hi <= 110.0
    axes = _file_axes(_state([big], xrange1="1000", xrange2="2000",
                             yrange1="50", yrange2="20000"))
    assert axes[0].get_ylim() == (50.0, 20000.0)


def test_the_y2_axis_fits_the_window_too(big):
    axes = _file_axes(_state([big], y_axis=2, xrange1="1000",
                             xrange2="2000"))
    lo, hi = axes[1].get_ylim()                      # the twin y axis
    assert 90.0 <= lo < FLAT < hi <= 110.0


def _seen_by_preview(monkeypatch):
    """(y limits, legend) of every matplotlib preview drawn."""
    seen = []
    real = mpl_backend._steady_plot_area

    def spy(fig, ax, w):
        seen.append((ax.get_ylim(), ax.get_legend()))
        return real(fig, ax, w)
    monkeypatch.setattr(mpl_backend, "_steady_plot_area", spy)
    return seen


@pytest.mark.parametrize("logy", [False, True])
def test_the_window_without_gnuplot_zooms_y_with_x(make_win, no_gnuplot,
                                                   big, monkeypatch, logy):
    seen = _seen_by_preview(monkeypatch)
    win = make_win(_state([big], logcheck=logy))
    assert seen and seen[-1][0][1] > PEAK            # whole spectrum
    win.xr1.setText("1000")
    win.xr2.setText("2000")
    win._refresh_preview()
    lo, hi = seen[-1][0]
    if logy:
        assert 1.0 <= lo < FLAT < hi <= 2000.0
    else:
        assert 90.0 <= lo < FLAT < hi <= 110.0


# --------------------------------------------------------------------------- #
# 2. the legend of the matplotlib preview
# --------------------------------------------------------------------------- #
def test_the_preview_legend_is_the_gnuplot_one(no_gnuplot, big, monkeypatch):
    seen = _seen_by_preview(monkeypatch)
    plotting.render_preview_png(_state([big]))       # no title of its own
    assert seen[-1][1] is None
    plotting.render_preview_png(_state([big], label="Probe 7"))
    legend = seen[-1][1]
    assert legend is not None
    assert [t.get_text() for t in legend.get_texts()] == ["Probe 7"]
    # the files keep their legend (the file name without a title)
    fig = mpl_backend._build_figure(driver.build_plot_series(_state([big])))
    assert [t.get_text() for t in fig.axes[0].get_legend().get_texts()] \
        == ["big.spe"]


# --------------------------------------------------------------------------- #
# 3. matplotlib without TeX
# --------------------------------------------------------------------------- #
def test_without_tex_any_matplotlib_plot_leaves_latex_out(no_tex):
    for engine in ("matplotlib", "gnuplot"):
        settings = {"plot_engine": engine, "mpl_usetex": True}
        for target in (".pdf", ".png", plot_engine.WINDOW):
            drawn = plot_engine.mpl_settings(settings, target)
            assert drawn["mpl_usetex"] is False and drawn is not settings
            assert plot_engine.without_latex(settings, target)
        assert settings["mpl_usetex"] is True                # stored stays
        # a .pgf is LaTeX for LaTeX: unchanged (it needs the TeX system)
        assert plot_engine.mpl_settings(settings, ".PGF") is settings
        assert not plot_engine.without_latex(settings, ".pgf")
    off = {"plot_engine": "matplotlib", "mpl_usetex": False}
    assert plot_engine.mpl_settings(off, ".pdf") is off
    assert not plot_engine.without_latex(off, ".pdf")


def test_png_and_window_also_need_dvipng(monkeypatch):
    monkeypatch.setattr(plot_engine, "tex_found", lambda: True)
    monkeypatch.setattr(plot_engine, "dvipng_found", lambda: False)
    settings = {"plot_engine": "matplotlib", "mpl_usetex": True}
    assert plot_engine.mpl_settings(settings, ".pdf") is settings
    assert plot_engine.mpl_settings(settings, ".png")["mpl_usetex"] is False
    assert plot_engine.mpl_settings(settings)["mpl_usetex"] is False
    monkeypatch.setattr(plot_engine, "dvipng_found", lambda: True)
    assert plot_engine.mpl_settings(settings, ".png") is settings


def test_a_tex_program_must_run(monkeypatch, tmp_path):
    """On PATH is not enough: the program must answer --version."""
    monkeypatch.setattr(plot_engine, "_RUNS", {})
    broken = tmp_path / "latex.txt"
    broken.write_text("no program", encoding="utf-8")
    where = {"latex": str(broken), "dvipng": sys.executable}
    monkeypatch.setattr(plot_engine.shutil, "which",
                        lambda name: where.get(name))
    assert not plot_engine.tex_found()                     # does not run
    assert plot_engine.dvipng_found()                      # runs
    where.pop("latex")
    assert not plot_engine.tex_found()                     # not there


def test_save_plot_with_matplotlib_without_tex(no_tex, tmp_path,
                                               monkeypatch):
    used = []
    real = mpl_backend.save
    monkeypatch.setattr(mpl_backend, "save", lambda spec, settings, path:
                        used.append(settings) or real(spec, settings, path))
    state = _state([MINI], plot_engine="matplotlib", mpl_usetex=True)
    for ext, magic in ((".pdf", b"%PDF"), (".png", b"\x89PNG")):
        path = str(tmp_path / ("bild" + ext))
        assert plotting.save_plot(state, path) == [path]
        with open(path, "rb") as f:
            assert f.read(4) == magic
        assert plotting.latex_left_out(state, ext)
    assert [s["mpl_usetex"] for s in used] == [False, False]
    assert state.get("mpl_usetex") is True
    assert not plotting.latex_left_out(state, ".gp")
    assert not plotting.latex_left_out(state, ".pgf")


def test_the_window_says_it_calmly(make_win, no_tex, tmp_path, monkeypatch,
                                   qapp):
    from PySide6.QtWidgets import QMessageBox
    errors = []
    monkeypatch.setattr(QMessageBox, "critical",
                        lambda *a, **k: errors.append(a))
    win = make_win(_state([MINI], plot_engine="matplotlib", mpl_usetex=True))
    path = str(tmp_path / "fenster.pdf")
    monkeypatch.setattr(win, "_ask_plot_path", lambda only=None: path)
    win._act_save_plot()
    assert not errors
    assert open(path, "rb").read(4) == b"%PDF"
    assert "LaTeX not found" in win.statusBar().currentMessage()
    win.statusBar().clearMessage()
    shown = []
    monkeypatch.setattr(mpl_backend, "show_interactive",
                        lambda spec, settings: shown.append(settings))
    win._act_show_plot()
    assert not errors
    assert [s["mpl_usetex"] for s in shown] == [False]
    assert "LaTeX not found" in win.statusBar().currentMessage()
    assert win.state.get("mpl_usetex") is True             # setting stays
    assert win.state.get("plot_engine") == "matplotlib"


def test_with_tex_the_window_says_nothing(make_win, monkeypatch, tmp_path):
    monkeypatch.setattr(plot_engine, "tex_found", lambda: True)
    monkeypatch.setattr(plot_engine, "dvipng_found", lambda: True)
    win = make_win(_state([MINI], plot_engine="matplotlib", mpl_usetex=True))
    shown = []
    monkeypatch.setattr(mpl_backend, "show_interactive",
                        lambda spec, settings: shown.append(settings))
    win._act_show_plot()
    assert [s["mpl_usetex"] for s in shown] == [True]
    assert "LaTeX" not in win.statusBar().currentMessage()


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


def test_the_automation_with_matplotlib_without_tex(tmp_path):
    """PATH empty: no latex (and no gnuplot); matplotlib chosen."""
    shutil.copy2(MINI, str(tmp_path / "a.spe"))
    cfg = tmp_path / "cfg" / "plotConfig.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps({"config1": [], "config2": [dict(
        P.EXTRA_CONFIG[0], automation_var="Auto plot", outputradio="pdf",
        outputname="auto", plot_engine="matplotlib", mpl_usetex=True)]}),
        encoding="utf-8")
    before = cfg.read_bytes()
    proc = _run([os.path.join(REPO, "plotSPE.py"), str(tmp_path / "a.spe")],
                _env(tmp_path, PATH="", PLOTSPE_CONFIG=str(cfg)), tmp_path)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "LaTeX not found — matplotlib sets the text without LaTeX" \
        in proc.stdout
    assert "Traceback" not in out
    assert _pdfs(tmp_path) == ["auto.pdf"]
    assert (tmp_path / "auto.pdf").read_bytes()[:4] == b"%PDF"
    assert cfg.read_bytes() == before                # usetex stays on


def test_the_command_line_with_matplotlib_without_tex(tmp_path):
    shutil.copy2(MINI, str(tmp_path / "a.spe"))
    env = _env(tmp_path, PATH="")
    proc = _run(["-m", "plotspe", "plot", "a.spe", "--format", "pdf",
                 "-o", "bild", "--engine", "matplotlib"], env, tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "LaTeX not found" in proc.stdout
    assert _pdfs(tmp_path) == ["bild.pdf"]
    # the way out the strict "--engine gnuplot" names now leads somewhere
    proc = _run(["-m", "plotspe", "plot", "a.spe", "--format", "pdf",
                 "-o", "zwei", "--engine", "gnuplot"], env, tmp_path)
    assert proc.returncode == 1
    assert "--engine matplotlib" in proc.stderr


@pytest.mark.parametrize("key", ["msg.win.no_latex", "msg.console.no_latex"])
def test_the_new_texts_are_there_in_both_languages(key):
    from plotspe.lang import de, en
    assert "LaTeX" in en.TEXTS[key] and "LaTeX" in de.TEXTS[key]
    assert en.TEXTS[key] != de.TEXTS[key]


# --------------------------------------------------------------------------- #
# 4. the wheel keeps its anchor without gnuplot: the plot area stays put
# --------------------------------------------------------------------------- #
def _rows(path, axes):
    return [SpectrumRow(file_path=path, color=c, y_axis=a)
            for a, c in zip(axes, ("#0000ff", "#aa0000"))]


def _area(monkeypatch):
    """(left, right) in PNG pixels of every matplotlib preview drawn."""
    seen = []
    real = mpl_backend.render_preview

    def spy(*a, **k):
        geo = real(*a, **k)
        seen.append((round(geo["left"], 3), round(geo["right"], 3)))
        return geo
    monkeypatch.setattr(mpl_backend, "render_preview", spy)
    return seen


@pytest.mark.parametrize("axes", [(1,), (1, 2), (2,)])
@pytest.mark.parametrize("look", ["gnuplot", "modern"])
def test_the_preview_plot_area_does_not_move_with_y(no_gnuplot, big,
                                                    monkeypatch, axes, look):
    """y follows the x window, the width of its tick labels with it (15000
    beside the peak, 99.5 away from it): the plot area stays put."""
    seen = _area(monkeypatch)
    for x1, x2 in (("1000", "2000"), ("1400", "1600"), ("500", "700"),
                   ("1000", "1500"), ("", "")):
        state = GuiState(rows=_rows(big, axes), settings=dict(
            P.EXTRA_CONFIG[0], plotway="Single plot channels",
            xrange1=x1, xrange2=x2, mpl_style=look))
        plotting.render_preview_png(state)
    assert len(seen) == 5 and len(set(seen)) == 1, seen


def test_wider_tick_labels_still_get_their_room(no_gnuplot, tmp_path,
                                                monkeypatch):
    """Labels wider than the kept room ("1.25e+06") push the edge in."""
    seen = _area(monkeypatch)
    path = _write_big_spe(str(tmp_path / "big.spe"))
    for top in ("200", "1250000"):          # labels "200" / "1.2e+06"
        plotting.render_preview_png(GuiState(rows=_rows(path, (1,)),
            settings=dict(P.EXTRA_CONFIG[0], plotway="Single plot channels",
                          yrange1="0", yrange2=top)))
    assert seen[1][0] > seen[0][0] + 5


@pytest.mark.parametrize("axes", [(1,), (1, 2)])
@pytest.mark.parametrize("start,at,notch,logx", [
    (("1000", "2000"), 1500.0, 120, False),     # in, away from the peak
    (("1300", "1700"), 1400.0, -120, False),    # out, the peak comes in
    (("10", "4000"), 100.0, 120, True),         # log x
])
def test_the_wheel_keeps_the_value_under_the_pointer(make_win, no_gnuplot,
                                                     big, axes, start, at,
                                                     notch, logx):
    from tests.test_wheel_zoom import _label_pos_of_x, _wheel
    win = make_win(GuiState(rows=_rows(big, axes), settings=dict(
        P.EXTRA_CONFIG[0], plotway="Single plot channels", logx=logx)))
    win.xr1.setText(start[0])
    win.xr2.setText(start[1])
    win._refresh_preview()
    pos = _label_pos_of_x(win, at)
    for _ in range(3):
        assert _wheel(win, pos, notch)
        win._refresh_preview()
        under = win._preview_map.x_at(win._png_pixel_at(pos)[0])
        if logx:
            assert under == pytest.approx(at, rel=0.01)
        else:
            assert under == pytest.approx(at, abs=1.0)


# --------------------------------------------------------------------------- #
# 5. filled lines and impulses start at 0 when zoomed, as in gnuplot
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("plotstyle", ["Standard filled", "Impulses"])
def test_drawn_down_to_zero_y_starts_at_zero(big, no_gnuplot, monkeypatch,
                                             plotstyle):
    zoomed = _state([big], plotstyle=plotstyle, xrange1="1000",
                    xrange2="2000")
    lo, hi = _file_axes(zoomed)[0].get_ylim()
    assert lo == 0.0 and FLAT < hi <= 110.0
    seen = _seen_by_preview(monkeypatch)
    plotting.render_preview_png(zoomed)
    lo, hi = seen[-1][0]
    assert lo == 0.0 and FLAT < hi <= 110.0
    # data below 0 keep their room under it
    t = {"x": [0.0, 1.0, 2.0], "y": [-50.0, 100.0, 100.0], "label": "",
         "color": "#0000ff", "linestyle": "-"}
    from matplotlib.figure import Figure
    ax = Figure().add_subplot()
    ax.plot(t["x"], t["y"])
    ax.set_xlim(0.0, 2.0)
    mpl_backend._autoscale_y_to_view(ax, {"plotstyle": plotstyle}, [t])
    assert ax.get_ylim()[0] < -50.0


# --------------------------------------------------------------------------- #
# 6. a .pgf without TeX: the TeX message, not matplotlib's own
# --------------------------------------------------------------------------- #
def test_pgf_without_tex_says_what_is_missing(tmp_path, monkeypatch):
    spec = driver.build_plot_series(_state([MINI]))
    raw = FileNotFoundError("Matplotlib's TeX implementation searched for "
                            "a file named 'cmss10.tfm'")

    def fails(spec):
        raise raw
    monkeypatch.setattr(mpl_backend, "_build_figure", fails)
    with pytest.raises(RuntimeError) as err:
        mpl_backend.save(spec, {"mpl_usetex": True}, str(tmp_path / "a.pgf"))
    assert "needs a TeX installation" in str(err.value)
    # without LaTeX text the error is not a TeX one: as it is
    with pytest.raises(FileNotFoundError):
        mpl_backend.save(spec, {"mpl_usetex": False}, str(tmp_path / "b.pgf"))


def test_pgf_on_the_command_line_without_tex_and_gnuplot(tmp_path):
    shutil.copy2(MINI, str(tmp_path / "a.spe"))
    proc = _run(["-m", "plotspe", "plot", "a.spe", "--format", "pgf",
                 "-o", "bild"], _env(tmp_path, PATH=""), tmp_path)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 1, out
    assert "needs a TeX installation" in out          # the TeX message
    assert "Traceback" not in out


# --------------------------------------------------------------------------- #
# 7. only dvipng missing: the note says so
# --------------------------------------------------------------------------- #
@pytest.fixture
def no_dvipng(monkeypatch):
    monkeypatch.setattr(plot_engine, "tex_found", lambda: True)
    monkeypatch.setattr(plot_engine, "dvipng_found", lambda: False)


def test_which_program_is_missing(no_dvipng, monkeypatch):
    on = {"plot_engine": "matplotlib", "mpl_usetex": True}
    assert plot_engine.latex_missing(on, ".png") == "dvipng"
    assert plot_engine.latex_missing(on) == "dvipng"
    assert plot_engine.latex_missing(on, ".pdf") is None
    assert plot_engine.latex_missing(on, ".pgf") is None
    assert plot_engine.latex_missing(dict(on, mpl_usetex=False)) is None
    monkeypatch.setattr(plot_engine, "tex_found", lambda: False)
    assert plot_engine.latex_missing(on, ".png") == "latex"
    assert plot_engine.latex_missing(on, ".pdf") == "latex"


def test_the_window_names_dvipng(make_win, no_dvipng, tmp_path, monkeypatch):
    win = make_win(_state([MINI], plot_engine="matplotlib", mpl_usetex=True))
    path = str(tmp_path / "fenster.png")
    monkeypatch.setattr(win, "_ask_plot_path", lambda only=None: path)
    win._act_save_plot()
    assert open(path, "rb").read(4) == b"\x89PNG"
    note = win.statusBar().currentMessage()
    assert "dvipng not found" in note and "LaTeX not found" not in note
    win.statusBar().clearMessage()
    monkeypatch.setattr(mpl_backend, "show_interactive",
                        lambda spec, settings: None)
    win._act_show_plot()
    assert "dvipng not found" in win.statusBar().currentMessage()


def test_the_automation_names_dvipng(no_dvipng, tmp_path, monkeypatch,
                                     capsys):
    from plotspe import automation
    monkeypatch.chdir(tmp_path)
    state = _state([MINI], plot_engine="matplotlib", mpl_usetex=True,
                   outputradio="png", outputname="auto")
    assert automation._run_plot(state)
    out = capsys.readouterr().out
    assert "dvipng not found" in out and "LaTeX not found" not in out
    assert (tmp_path / "auto.png").read_bytes()[:4] == b"\x89PNG"


@pytest.mark.parametrize("key", ["msg.win.no_dvipng",
                                 "msg.console.no_dvipng"])
def test_the_dvipng_texts_are_there_in_both_languages(key):
    from plotspe.lang import de, en
    assert "dvipng" in en.TEXTS[key] and "dvipng" in de.TEXTS[key]
    assert en.TEXTS[key] != de.TEXTS[key]
