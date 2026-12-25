"""The second y axis in the matplotlib engine (A005).

Spectra on y2 are drawn on ``ax.twinx()`` with their own range, log scale,
ticks and label/colour (``y2label``/``y2color`` while "Show y2 label" is
set); ONE legend lists the spectra of both axes; the ``{x:g}`` formatter
workaround is on the second axis too. Rendered to PNG/PDF (no TeX needed)
and to PGF where a TeX system is installed. The interactive matplotlib
window shares :func:`mpl_backend._populate` with these exports; opening the
window itself cannot be tested headless."""
import os
import shutil

import pytest

import plotSPE as P
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

mpl = pytest.importorskip("matplotlib")
from plotspe.core import mpl_backend  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
M1 = os.path.join(FIXTURES, "mini.spe")     # counts 1..8
M2 = os.path.join(FIXTURES, "mini2.spe")    # counts 8..1


def _state(axes, **over):
    s = dict(P.EXTRA_CONFIG[0], mpl_usetex=False, displayroi=False,
             plotstyle="Standard", roicolor="#ff0000")
    s.update(over)
    files = [M1, M2, M1, M2]
    rows = [SpectrumRow(file_path=files[i], color=c, label="s%d" % (i + 1),
                        y_axis=a)
            for i, (a, c) in enumerate(zip(axes, ["#111111", "#222222",
                                                  "#333333", "#444444"]))]
    return GuiState(rows=rows, settings=s)


def _figure(state):
    return mpl_backend._build_figure(driver.build_plot_series(state))


def _lines_of(ax):
    return [ln.get_color() for ln in ax.get_lines()]


def test_series_carry_their_axis_and_the_y2_settings():
    spec = driver.build_plot_series(_state(
        [1, 2], showy2=True, y2label="Rate", y2color="#aa0000", logy2=True,
        y2range1="1", y2range2="", y2tics=False))
    assert [s["y_axis"] for s in spec["series"]] == [1, 2]
    assert spec["y2label"] == "Rate" and spec["y2color"] == "#aa0000"
    assert spec["logy2"] is True and spec["y2range"] == ("1", "")
    assert spec["y2tics"] is False
    # "Show y2 label" off -> no y2 label
    assert driver.build_plot_series(_state([1, 2], y2label="Rate"))["y2label"] == ""


def test_spectra_on_y2_go_onto_a_twin_axes_with_its_own_settings():
    fig = _figure(_state([1, 2], showy2=True, y2label="Rate", y2color="#aa0000",
                         logy2=True, y2range1="0.5", y2range2="50",
                         yrange1="0", yrange2="20"))
    assert len(fig.axes) == 2
    ax, ax2 = fig.axes
    assert ax2.get_shared_x_axes().joined(ax, ax2)
    assert _lines_of(ax) == ["#111111"] and _lines_of(ax2) == ["#222222"]
    assert (ax.get_yscale(), ax2.get_yscale()) == ("linear", "log")
    assert ax.get_ylim() == (0.0, 20.0) and ax2.get_ylim() == (0.5, 50.0)
    assert ax2.get_ylabel() == "Rate"
    assert mpl.colors.to_hex(ax2.yaxis.label.get_color()) == "#aa0000"
    assert ax.get_ylabel() == "Counts"


def test_log_scales_are_independent_the_other_way_round():
    ax, ax2 = _figure(_state([1, 2], logcheck=True, logy2=False)).axes
    assert (ax.get_yscale(), ax2.get_yscale()) == ("log", "linear")


def test_no_spectrum_on_y2_keeps_a_single_axes():
    fig = _figure(_state([1, 1], logy2=True, showy2=True, y2label="x"))
    assert len(fig.axes) == 1
    assert _lines_of(fig.axes[0]) == ["#111111", "#222222"]


def test_one_legend_for_both_axes():
    fig = _figure(_state([1, 2, 2, 1]))
    legends = [a.get_legend() for a in fig.axes if a.get_legend() is not None]
    assert len(legends) == 1
    assert [t.get_text() for t in legends[0].get_texts()] == ["s1", "s4", "s2", "s3"]


def test_formatter_workaround_on_the_second_axis():
    from matplotlib.ticker import StrMethodFormatter
    ax2 = _figure(_state([1, 2])).axes[1]
    assert isinstance(ax2.yaxis.get_major_formatter(), StrMethodFormatter)


def test_y2_tics_off_hides_the_right_ticks():
    ax2 = _figure(_state([1, 2], y2tics=False)).axes[1]
    ticks = ax2.yaxis.get_major_ticks()
    assert ticks and not any(t.tick2line.get_visible() or t.label2.get_visible()
                             for t in ticks)
    ax2 = _figure(_state([1, 2], y2tics=True)).axes[1]
    assert any(t.label2.get_visible() for t in ax2.yaxis.get_major_ticks())


def test_all_on_y2_leaves_the_primary_axis_without_ticks():
    fig = _figure(_state([2, 2, 2]))
    ax, ax2 = fig.axes
    assert _lines_of(ax) == []
    assert _lines_of(ax2) == ["#111111", "#222222", "#333333"]
    assert not any(t.label1.get_visible() for t in ax.yaxis.get_major_ticks())


def test_multiple_plots_twin_only_where_a_spectrum_is_on_y2():
    fig = _figure(_state([1, 2, 1], plotway="Multiple plots energy", logy2=True))
    # three subplots + one twin for the second spectrum
    assert len(fig.axes) == 4
    twins = [a for a in fig.axes if a.get_lines() and a.get_yscale() == "log"]
    assert [_lines_of(a) for a in twins] == [["#222222"]]


@pytest.mark.parametrize("ext, magic", [(".png", b"\x89PNG"), (".pdf", b"%PDF")])
def test_png_and_pdf_with_two_axes(tmp_path, ext, magic):
    state = _state([1, 2], logy2=True, showy2=True, y2label="Rate")
    out = str(tmp_path / ("p" + ext))
    mpl_backend.save(driver.build_plot_series(state), state.settings, out)
    with open(out, "rb") as f:
        assert f.read(4) == magic


@pytest.mark.skipif(not shutil.which("pdflatex"),
                    reason="no TeX installed; .pgf typesetting needs pdflatex")
def test_pgf_contains_both_axes(tmp_path):
    state = _state([1, 2], showy2=True, ylabel="LinksAchse",
                   y2label="RechtsAchse", y2range1="0", y2range2="70")
    out = str(tmp_path / "p.pgf")
    mpl_backend.save(driver.build_plot_series(state), state.settings, out)
    with open(out, encoding="utf-8") as f:
        text = f.read()
    assert "LinksAchse" in text and "RechtsAchse" in text
    # tick labels of both axes: y1 up to 8 (counts 1..8), y2 its own 0..70
    assert r"\%}8}" in text and r"\%}70}" in text


# =========================================================================== #
# half-open x ranges, grid with every spectrum on y2
# =========================================================================== #
@pytest.mark.parametrize("bounds", [("0", ""), ("", "10")], ids=["only min", "only max"])
@pytest.mark.parametrize("axes", [[1, 2], [2, 2], [2, 1]], ids=["mixed", "all on y2", "y2 first"])
def test_half_open_x_range_keeps_the_y2_data_in_view(bounds, axes):
    """With only one x bound set, the other one comes from ALL spectra —
    those on y2 included — exactly as when every spectrum is on y1 (the x
    limits used to freeze on the y1 data before the twin axes was drawn).
    Energy axis: mini spans 0..7 keV, mini2 0..14 keV."""
    lo, hi = bounds
    over = dict(xrange1=lo, xrange2=hi, plotway="Single plot energy")
    spec = driver.build_plot_series(_state(axes, **over))
    ax = mpl_backend._build_figure(spec).axes[0]
    reference = mpl_backend._build_figure(
        driver.build_plot_series(_state([1] * len(axes), **over))).axes[0]
    assert ax.get_xlim() == pytest.approx(reference.get_xlim())
    left, right = ax.get_xlim()
    if lo:
        assert left == 0.0 and right >= 14.0         # mini2's last channel, 14 keV
    else:
        assert right == 10.0 and left < -0.35        # margin of 0..14, not of 0..7


@pytest.mark.parametrize("bounds", [("0", ""), ("", "10")], ids=["only min", "only max"])
def test_half_open_x_range_in_multiple_plots(bounds):
    """In Multiple mode: the subplot of the y2 spectrum (mini2, 0..14
    keV) shows its data — x limits as when it is on y1."""
    lo, hi = bounds
    over = dict(xrange1=lo, xrange2=hi, plotway="Multiple plots energy")
    fig = _figure(_state([1, 2, 1], **over))
    ref = _figure(_state([1, 1, 1], **over))
    subplots = [a for a in fig.axes if a.get_ylabel() == "Counts"]
    assert len(subplots) == 3 and len(ref.axes) == 3
    for a, r in zip(subplots, ref.axes):
        assert a.get_xlim() == pytest.approx(r.get_xlim())
    left, right = subplots[1].get_xlim()
    assert (left == 0.0 and right >= 14.0) if lo else (right == 10.0 and left < 0.0)


def test_all_on_y2_grid_follows_the_y2_scale():
    """With no spectrum on y1 the horizontal grid lines follow the y2
    ticks (not the invisible 0..1 ticks of the empty y1 axis); vertical
    lines stay on the x ticks. With a spectrum on y1 the grid is y1's."""
    def gridlines(axis):
        return [t for t in axis.get_major_ticks() if t.gridline.get_visible()]

    ax, ax2 = _figure(_state([2, 2], gridcheck=True)).axes
    ax.figure.canvas.draw()
    assert gridlines(ax.xaxis)
    assert not gridlines(ax.yaxis)
    assert gridlines(ax2.yaxis)
    ax, ax2 = _figure(_state([1, 2], gridcheck=True)).axes
    ax.figure.canvas.draw()
    assert gridlines(ax.yaxis) and not gridlines(ax2.yaxis)
    # grid off: no lines anywhere
    ax, ax2 = _figure(_state([2, 2], gridcheck=False)).axes
    ax.figure.canvas.draw()
    assert not gridlines(ax.yaxis) and not gridlines(ax2.yaxis)
