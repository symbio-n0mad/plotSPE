"""The second y axis as a conversion of y1 in the matplotlib engine (A059).

An identity ``secondary_yaxis("right")`` — a copy of y1, linear or log like
it — carries round values of the conversion at their y1 height
(``plotspe.core.axis_transform.y2_tics`` for the current view, so they follow
zooming); no twin axes then, every spectrum on y1; the label from the
conversion or ``y2label``; Single and Multiple; PNG/PDF, the preview with its
steady plot area (A058). The interactive window shares
:func:``mpl_backend._populate``; opening it cannot be tested headless."""
import math

import pytest

import plotSPE as P
from plotspe.core import axis_transform as T
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

from tests.test_second_x_axis import CAL1, CAL2, _write_spe

mpl = pytest.importorskip("matplotlib")
from plotspe.core import mpl_backend  # noqa: E402

DARK = {"background": "#202020", "foreground": "#eeeeee", "grid": "#444444"}


@pytest.fixture
def spectra(tmp_path):
    return (_write_spe(str(tmp_path / "syn1.spe"), 4096, CAL1),
            _write_spe(str(tmp_path / "syn2.spe"), 2048, CAL2, peak=0.6))


def _state(paths, axes=None, **over):
    s = dict(P.EXTRA_CONFIG[0], mpl_usetex=False, displayroi=False,
             plotstyle="Standard", roicolor="#ff0000", showy2=True)
    s.update(over)
    axes = axes or [1] * len(paths)
    rows = [SpectrumRow(file_path=p, color=c, label="s%d" % (i + 1), y_axis=a)
            for i, (p, a, c) in enumerate(zip(paths, axes,
                                              ["#111111", "#222222"]))]
    return GuiState(rows=rows, settings=s)


def _figure(state):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = mpl_backend._build_figure(driver.build_plot_series(state))
    FigureCanvasAgg(fig)                # a canvas that really draws
    fig.canvas.draw()
    return fig


def _sec_y(ax):
    secs = [c for c in ax.child_axes if getattr(c, "_plotspe_y2", False)]
    return secs[0] if secs else None


def _ticks(sec):
    """[(y1 position, label)] the secondary y axis shows in its view."""
    lo, hi = sorted(sec.yaxis.get_view_interval())
    fmt = sec.yaxis.get_major_formatter()
    return [(y, fmt(y)) for y in sec.yaxis.get_majorticklocs()
            if lo <= y <= hi]


def _check(scale, ticks):
    assert ticks
    for y, label in ticks:
        assert float(label) == pytest.approx(scale.to_y2(y), rel=1e-7, abs=1e-9)


def test_spectra_mode_has_no_secondary_y_axis(spectra):
    fig = _figure(_state(spectra, axes=[1, 2], y2_formula="sqrt(y)"))
    assert len(fig.axes) == 2                       # the twin of A005
    assert _sec_y(fig.axes[0]) is None
    assert driver.build_plot_series(_state(spectra))["y2conv"] is None


def test_factor_axis_label_and_ticks(spectra):
    """Factor and offset: the secondary axis is a copy of y1, its labels
    are f at their height; the spectrum set to y2 is drawn on y1 (no
    twin axes)."""
    state = _state(spectra, axes=[1, 2], y2_mode="linear", y2_factor="0.5",
                   y2_offset="3")
    fig = _figure(state)
    assert len(fig.axes) == 1
    ax = fig.axes[0]
    assert len(ax.get_lines()) >= 2                  # both spectra on y1
    sec = _sec_y(ax)
    assert sec is not None and sec.get_ylabel() == r"$0.5 \cdot y + 3$"
    assert sec.yaxis.get_view_interval() == pytest.approx(ax.yaxis.get_view_interval())
    _check(T.scale_of("linear", "0.5", "3"), _ticks(sec))
    assert len(_ticks(sec)) >= 4


def test_own_label_and_ticks_off(spectra):
    state = _state(spectra, y2_mode="linear", y2_factor="2",
                   y2label_auto=False, y2label="Activity [Bq]")
    sec = _sec_y(_figure(state).axes[0])
    assert sec.get_ylabel() == "Activity [Bq]"
    state.set("y2tics", False)
    sec = _sec_y(_figure(state).axes[0])
    assert not any(t.label2.get_visible() and t.tick2line.get_visible()
                   for t in sec.yaxis.get_major_ticks())
    state.set("showy2", False)
    assert _sec_y(_figure(state).axes[0]).get_ylabel() == ""


def test_formula_on_a_log_y_axis(spectra):
    state = _state(spectra, y2_mode="formula", y2_formula="sqrt(y)",
                   logcheck=True)
    sec = _sec_y(_figure(state).axes[0])
    assert sec.get_yscale() == "functionlog"
    assert sec.get_ylabel() == r"$\sqrt{y}$"
    _check(T.Y2Scale(T.FORMULA, formula=T.parse_formula("sqrt(y)")), _ticks(sec))


def test_the_ticks_follow_the_zoom(spectra):
    state = _state(spectra, y2_mode="formula", y2_formula="sqrt(y)")
    fig = _figure(state)
    ax = fig.axes[0]
    sec = _sec_y(ax)
    before = _ticks(sec)
    ax.set_ylim(100.0, 400.0)
    fig.canvas.draw()
    after = _ticks(sec)
    assert after != before
    assert all(100.0 <= y <= 400.0 for y, _ in after)
    assert [label for _, label in after] == ["10", "12", "14", "16", "18", "20"]
    _check(T.Y2Scale(T.FORMULA, formula=T.parse_formula("sqrt(y)")), after)


def test_not_monotonic_in_the_view_means_no_ticks(spectra):
    """y² on a view from −100: no ticks; zoomed to y > 0, round values."""
    state = _state(spectra, y2_mode="formula", y2_formula="y^2",
                   yrange1="-100", yrange2="800")
    fig = _figure(state)
    ax = fig.axes[0]
    assert _ticks(_sec_y(ax)) == []
    ax.set_ylim(10.0, 800.0)
    fig.canvas.draw()
    ticks = _ticks(_sec_y(ax))
    _check(T.Y2Scale(T.FORMULA, formula=T.parse_formula("y^2")), ticks)


def test_an_unusable_formula_draws_the_plot_without_the_axis(spectra):
    fig = _figure(_state(spectra, axes=[1, 2], y2_mode="formula",
                         y2_formula="2*x"))
    assert len(fig.axes) == 1
    assert _ticks(_sec_y(fig.axes[0])) == []


def test_multiple_plots_each_get_the_axis(spectra):
    fig = _figure(_state(spectra, y2_mode="linear", y2_factor="-2",
                         plotway="Multiple plots energy"))
    assert len(fig.axes) == 2
    for ax in fig.axes:
        _check(T.scale_of("linear", "-2", "0"), _ticks(_sec_y(ax)))


def test_modern_style_shows_the_right_spine(spectra):
    fig = _figure(_state(spectra, y2_mode="linear", y2_factor="2",
                         plot_engine="matplotlib", mpl_style="modern"))
    sec = _sec_y(fig.axes[0])
    assert sec.spines["right"].get_visible()


@pytest.mark.parametrize("ext, magic", [("png", b"\x89PNG"), ("pdf", b"%PDF")])
def test_png_and_pdf(spectra, tmp_path, ext, magic):
    state = _state(spectra, y2_mode="formula", y2_formula="1000/y",
                   logcheck=True)
    out = str(tmp_path / ("p." + ext))
    mpl_backend.save(driver.build_plot_series(state), state.settings, out)
    with open(out, "rb") as f:
        assert f.read(4) == magic


def test_the_preview_keeps_room_for_the_axis_and_a_steady_area(spectra, tmp_path):
    """The preview's plot area (A058) leaves room for the conversion's
    ticks and label on the right, and stays at the same pixels for two x
    windows (the wheel's anchor stays put)."""
    plain = _state(spectra)
    conv = _state(spectra, y2_mode="formula", y2_formula="sqrt(y)")
    geo = {}
    for name, state in (("plain", plain), ("conv", conv)):
        spec = driver.build_plot_series(state)
        geo[name] = mpl_backend.render_preview(
            spec, state.settings, str(tmp_path / (name + ".png")), colors=DARK)
    assert geo["conv"]["right"] < geo["plain"]["right"] - 40
    zoom = _state(spectra, y2_mode="formula", y2_formula="sqrt(y)",
                  xrange1="1000", xrange2="1300")
    spec = driver.build_plot_series(zoom)
    geo["zoom"] = mpl_backend.render_preview(
        spec, zoom.settings, str(tmp_path / "zoom.png"), colors=DARK)
    for side in ("left", "right", "top", "bottom"):
        assert geo["zoom"][side] == pytest.approx(geo["conv"][side], abs=1.0), side


def _tex_available():
    import shutil
    return shutil.which("pdflatex") is not None


@pytest.mark.skipif(not _tex_available(), reason="no TeX system")
def test_pgf_with_latex(spectra, tmp_path):
    state = _state(spectra, y2_mode="formula", y2_formula=r"7*sqrt(y)/sin(y)",
                   yrange1="1,2", yrange2="3", mpl_usetex=True)
    out = str(tmp_path / "p.pgf")
    mpl_backend.save(driver.build_plot_series(state), state.settings, out)
    with open(out, encoding="utf-8") as f:
        text = f.read()
    assert r"\sqrt{y}" in text
