"""A028: the matplotlib style — "gnuplot" (the look before A028) or
"modern" (plotspe/core/mpl_styles.py).

* gnuplot style / no key: the output is the one from before A028 — PGF
  text byte for byte and PNG pixel for pixel against references recorded
  with the code before the build (tests/golden/mpl_gnuplot_style/; the
  comparison needs the matplotlib version they were made with, the PNG also
  the same FreeType, and pdflatex for the PGF — else skipped with reason). Re-record (only when the new output is correct):
  ``PLOTSPE_CAPTURE_GOLDEN=1 python -m pytest tests/test_mpl_styles.py -k reference``
* modern: open axes, subtle grid behind the data, frameless legend, minor
  ticks, constrained layout, ROI bands — while own colours, line styles,
  ranges, log, second axes, ROI display and the plot_style settings act
  the same; every format is written, the PGF keeps the {x:g} formatter.
* the style only acts with the matplotlib engine; the GUI switches a new
  user to "modern" when the engine becomes matplotlib, an explicit choice
  stays; old configs without the key keep the gnuplot style.
"""
import json
import os
import shutil
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key

mpl = pytest.importorskip("matplotlib")
from plotspe.core import mpl_backend  # noqa: E402

from tests.test_second_x_axis import CAL1, CAL2, _write_spe  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
M1 = os.path.join(FIXTURES, "mini.spe")
M2 = os.path.join(FIXTURES, "mini2.spe")
REF_DIR = os.path.join(REPO, "tests", "golden", "mpl_gnuplot_style")
CAPTURE = os.environ.get("PLOTSPE_CAPTURE_GOLDEN") == "1"


def _state(files, axes=None, colors=None, **over):
    s = dict(P.EXTRA_CONFIG[0], mpl_usetex=False, plotstyle="Standard")
    s.update(over)
    axes = axes or [1] * len(files)
    colors = colors or ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728"]
    rows = [SpectrumRow(file_path=f, color=c, label="s%d" % (i + 1), y_axis=a)
            for i, (f, a, c) in enumerate(zip(files, axes, colors))]
    return GuiState(rows=rows, settings=s)


def _calibrated(tmp_path):
    return (_write_spe(str(tmp_path / "syn1.spe"), 512, CAL1),
            _write_spe(str(tmp_path / "syn2.spe"), 256, CAL2, peak=0.6))


#: the reference cases: name -> state builder (tmp_path) — between them
#: every plot style, ROIs, grid, log, both second axes, Multiple and the
#: A027 style settings
CASES = {
    "single_roi_grid": lambda tmp: _state(
        [M1, M2], plotstyle="Standard filled", displayroi=True,
        roicolor="#ff0000", gridcheck=True, title_var="Title",
        xlabel="Energy [keV]", ylabel="Counts"),
    "steps_y2_log": lambda tmp: _state(
        [M1, M2], axes=[1, 2], plotstyle="Filled steps", displayroi=True,
        logcheck=True, showy2=True, y2label="Rate", y2color="#aa0000",
        key_placement="top left in", gridcheck=True),
    "x2_multiple_steps": lambda tmp: _state(
        list(_calibrated(tmp)), plotstyle="Steps", showx2=True,
        x2_unit="pm", plotway="Multiple plots energy", displayroi=False),
    "impulses_style_settings": lambda tmp: _state(
        [M1, M2], plotstyle="Impulses", displayroi=True, font_size="13",
        line_width="2", legend_box="box", legend_font_size="9",
        plot_width="12", plot_height="8"),
}


def _write(state, path):
    import matplotlib
    # isolated from rcParams other tests may have left behind
    with matplotlib.rc_context():
        matplotlib.rcdefaults()
        mpl_backend.save(driver.build_plot_series(state), state.settings, path)
    return path


def _meta_path():
    return os.path.join(REF_DIR, "meta.json")


def _freetype_version():
    from matplotlib import ft2font
    return getattr(ft2font, "__freetype_version__", None)


def _reference_usable(pixels=False):
    """None when the references can be compared here, else why not. The
    PGF text depends on the matplotlib version; the PNG pixels also on the
    FreeType that rasterised the text (*pixels*), which can differ between
    platforms with the same matplotlib (A028)."""
    import matplotlib
    if not os.path.exists(_meta_path()):
        return "no references recorded"
    with open(_meta_path(), encoding="utf-8") as f:
        meta = json.load(f)
    if meta.get("matplotlib") != matplotlib.__version__:
        return ("references made with matplotlib %s, this is %s"
                % (meta.get("matplotlib"), matplotlib.__version__))
    if pixels and meta.get("freetype") != _freetype_version():
        return ("PNG references rasterised with FreeType %s, this is %s "
                "(the PGF comparison still runs)"
                % (meta.get("freetype"), _freetype_version()))
    return None


#: the same plot without the key, with "gnuplot" chosen, and with "modern"
#: stored but the gnuplot engine (the style only acts with matplotlib)
GNUPLOT_LOOK = {
    "no_key": {},
    "gnuplot_chosen": {"mpl_style": "gnuplot", "plot_engine": "matplotlib"},
    "modern_but_gnuplot_engine": {"mpl_style": "modern",
                                  "plot_engine": "gnuplot"},
}


def _case_state(case, tmp_path, variant):
    state = CASES[case](tmp_path)
    state.settings.update(GNUPLOT_LOOK[variant])
    return state


def _capture(name, written):
    os.makedirs(REF_DIR, exist_ok=True)
    shutil.copyfile(written, os.path.join(REF_DIR, name))
    import matplotlib
    with open(_meta_path(), "w", encoding="utf-8") as f:
        json.dump({"matplotlib": matplotlib.__version__,
                   "freetype": _freetype_version()}, f)


@pytest.mark.parametrize("variant", sorted(GNUPLOT_LOOK))
@pytest.mark.parametrize("case", sorted(CASES))
def test_reference_gnuplot_style_png_unchanged(case, variant, tmp_path):
    import numpy as np
    from matplotlib.image import imread
    out = _write(_case_state(case, tmp_path, variant),
                 str(tmp_path / (case + ".png")))
    if CAPTURE and variant == "no_key":
        _capture(case + ".png", out)
    why = _reference_usable(pixels=True)
    if why:
        pytest.skip(why)
    ref = imread(os.path.join(REF_DIR, case + ".png"))
    assert np.array_equal(imread(out), ref), case


@pytest.mark.skipif(not shutil.which("pdflatex"),
                    reason="no TeX installed; .pgf needs pdflatex")
@pytest.mark.parametrize("variant", sorted(GNUPLOT_LOOK))
@pytest.mark.parametrize("case", sorted(CASES))
def test_reference_gnuplot_style_pgf_byte_identical(case, variant, tmp_path):
    out = _write(_case_state(case, tmp_path, variant),
                 str(tmp_path / (case + ".pgf")))
    if CAPTURE and variant == "no_key":
        _capture(case + ".pgf", out)
    why = _reference_usable()
    if why:
        pytest.skip(why)
    with open(out, "rb") as f, \
            open(os.path.join(REF_DIR, case + ".pgf"), "rb") as g:
        assert f.read() == g.read(), case


def test_reference_cases_match_the_golden_inventory():
    """tests/test_golden_bestand.py lists the files of this golden group."""
    from tests.test_golden_bestand import MPL_STYLE_CASES
    assert sorted(CASES) == MPL_STYLE_CASES


@pytest.mark.parametrize("meta, pixels, skipped", [
    ({"matplotlib": "x"}, False, "matplotlib x"),
    ({"freetype": "0.0.1"}, True, "FreeType 0.0.1"),
    ({"freetype": "0.0.1"}, False, None),       # PGF: FreeType does not matter
    ({}, True, None),
])
def test_reference_skip_reasons(meta, pixels, skipped, tmp_path, monkeypatch):
    import matplotlib
    full = {"matplotlib": matplotlib.__version__,
            "freetype": _freetype_version()}
    full.update(meta)
    path = tmp_path / "meta.json"
    path.write_text(json.dumps(full), encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "_meta_path",
                        lambda: str(path))
    why = _reference_usable(pixels=pixels)
    if skipped is None:
        assert why is None
    else:
        assert skipped in why


# --------------------------------------------------------------------------- #
# the setting (plotspe.core.mpl_styles)
# --------------------------------------------------------------------------- #
from plotspe.core import mpl_styles  # noqa: E402


@pytest.mark.parametrize("settings, stored, effective", [
    ({}, "", "gnuplot"),                                    # old config
    ({"plot_engine": "matplotlib"}, "", "gnuplot"),         # old, mpl engine
    ({"plot_engine": "matplotlib", "mpl_style": ""}, "", "gnuplot"),
    ({"plot_engine": "matplotlib", "mpl_style": "gnuplot"}, "gnuplot",
     "gnuplot"),
    ({"plot_engine": "matplotlib", "mpl_style": "modern"}, "modern",
     "modern"),
    ({"plot_engine": "gnuplot", "mpl_style": "modern"}, "modern", "gnuplot"),
    ({"plot_engine": "matplotlib", "mpl_style": "fancy"}, "", "gnuplot"),
    ({"plot_engine": "matplotlib", "mpl_style": None}, "", "gnuplot"),
])
def test_stored_and_effective_style(settings, stored, effective):
    assert mpl_styles.stored(settings) == stored
    assert mpl_styles.effective(settings) == effective


@pytest.mark.parametrize("before, engine, after", [
    ("", "matplotlib", "modern"),          # nothing chosen: modern
    ("", "gnuplot", ""),
    ("gnuplot", "matplotlib", "gnuplot"),  # a chosen gnuplot look stays
    ("modern", "gnuplot", "modern"),
    ("modern", "matplotlib", "modern"),
    ("kaputt", "matplotlib", "modern"),
])
def test_engine_switch_rule(before, engine, after):
    assert mpl_styles.after_engine_change(before, engine) == after


def test_default_is_unchosen_and_in_the_settings():
    assert P.EXTRA_CONFIG[0]["mpl_style"] == ""
    assert mpl_styles.effective(dict(P.EXTRA_CONFIG[0],
                                     plot_engine="matplotlib")) == "gnuplot"


# --------------------------------------------------------------------------- #
# modern: rcParams and axes visibly different, own settings kept
# --------------------------------------------------------------------------- #
def _modern(state):
    state.settings.update(plot_engine="matplotlib", mpl_style="modern")
    return state


def _gnuplot(state):
    state.settings.update(plot_engine="matplotlib", mpl_style="gnuplot")
    return state


def _fig(state):
    import matplotlib
    with matplotlib.rc_context():
        matplotlib.rcdefaults()
        spec = driver.build_plot_series(state)
        with matplotlib.rc_context(mpl_backend._rc_params(
                state.settings, spec["mpl_style"])):
            fig = mpl_backend._build_figure(spec)
            fig.draw_without_rendering()     # layout, secondary-axis limits
    return fig


def test_driver_passes_the_effective_style():
    assert driver.build_plot_series(_state([M1]))["mpl_style"] == "gnuplot"
    assert driver.build_plot_series(
        _modern(_state([M1])))["mpl_style"] == "modern"
    st = _modern(_state([M1]))
    st.settings["plot_engine"] = "gnuplot"     # e.g. a PGF beside gnuplot
    assert driver.build_plot_series(st)["mpl_style"] == "gnuplot"


def test_modern_rc_params():
    from matplotlib.colors import to_hex
    s = dict(P.EXTRA_CONFIG[0], mpl_font_family="serif", font_size="12")
    old = mpl_backend._rc_params(s)
    assert mpl_backend._rc_params(s, "gnuplot") == old
    assert not any(k.startswith(("axes.", "xtick.", "legend.")) for k in old)
    rc = mpl_backend._rc_params(s, "modern")
    assert rc["axes.spines.top"] is False and rc["axes.spines.right"] is False
    assert rc["axes.axisbelow"] is True
    assert rc["xtick.minor.visible"] and rc["ytick.minor.visible"]
    assert rc["xtick.direction"] == rc["ytick.direction"] == "out"
    assert rc["legend.frameon"] is False
    assert [to_hex(c["color"]) for c in rc["axes.prop_cycle"]] == list(
        mpl_styles.OKABE_ITO)
    # the user's LaTeX/font settings are the same in both
    for key in old:
        if key == "text.latex.preamble":      # A052: the style's font first
            assert rc[key].endswith(old[key]), key
        else:
            assert rc[key] == old[key], key


def test_modern_axes_grid_legend_layout():
    from matplotlib.ticker import NullLocator
    st = _state([M1, M2], gridcheck=True, displayroi=False)
    g = _fig(_gnuplot(_state([M1, M2], gridcheck=True, displayroi=False)))
    m = _fig(_modern(st))
    ga, ma = g.axes[0], m.axes[0]
    # open axes
    assert ga.spines["top"].get_visible() and ga.spines["right"].get_visible()
    assert not ma.spines["top"].get_visible()
    assert not ma.spines["right"].get_visible()
    assert ma.spines["left"].get_visible() and ma.spines["bottom"].get_visible()
    # minor ticks, outside
    assert isinstance(ga.xaxis.get_minor_locator(), NullLocator)
    assert not isinstance(ma.xaxis.get_minor_locator(), NullLocator)
    assert not isinstance(ma.yaxis.get_minor_locator(), NullLocator)
    assert ma.xaxis.get_major_ticks()[0].tick1line.get_marker() in (3, "|")
    # grid behind the data, subtle
    assert ma.get_axisbelow() is True
    gl = ma.xaxis.get_gridlines()[0]
    assert gl.get_visible() and gl.get_alpha() == 0.5
    assert ga.xaxis.get_gridlines()[0].get_alpha() == 0.6
    # legend without frame (gnuplot look: matplotlib's box)
    assert ga.get_legend().get_frame_on() is True
    assert ma.get_legend().get_frame_on() is False
    # constrained layout (gnuplot look: tight_layout, no engine)
    assert type(m.get_layout_engine()).__name__ == "ConstrainedLayoutEngine"
    assert type(g.get_layout_engine()).__name__ != "ConstrainedLayoutEngine"
    # the style's line width while "Line width" is default
    assert {ln.get_linewidth() for ln in ma.get_lines() if ln.get_label()
            in ("s1", "s2")} == {1.25}
    assert {ln.get_linewidth() for ln in ga.get_lines() if ln.get_label()
            in ("s1", "s2")} == {1.0}


def test_grid_stays_the_users_switch_in_modern():
    m = _fig(_modern(_state([M1], gridcheck=False, displayroi=False)))
    assert not any(g.get_visible() for g in m.axes[0].xaxis.get_gridlines())


def test_own_colours_and_line_styles_win():
    st = _modern(_state([M1, M2], colors=["#123456", "#abcdef"],
                        displayroi=False))
    st.rows[1].line_style = "dashed"
    ax = _fig(st).axes[0]
    lines = {ln.get_label(): ln for ln in ax.get_lines()}
    assert lines["s1"].get_color() == "#123456"
    assert lines["s2"].get_color() == "#abcdef"
    assert lines["s2"].get_linestyle() == "--"


def test_palette_only_for_series_without_colour():
    from matplotlib.colors import to_hex
    spec = driver.build_plot_series(_modern(_state([M1, M2, M1],
                                                    displayroi=False)))
    spec["series"][0]["color"] = None
    spec["series"][2]["color"] = ""
    ax = mpl_backend._build_figure(spec).axes[0]
    cols = [to_hex(ln.get_color()) for ln in ax.get_lines()]
    assert cols == [mpl_styles.OKABE_ITO[0], "#ff7f0e",
                    mpl_styles.OKABE_ITO[2]]
    # gnuplot look: the series as they come (as before A028)
    series = [{"color": None}, {"color": "#ff7f0e"}]
    assert mpl_styles.fill_colors(series, "gnuplot") is series


def test_ranges_and_log_scales_act_the_same():
    over = dict(xrange1="1", xrange2="12", yrange1="0.5", yrange2="20",
                logcheck=True, logx=True, displayroi=True)
    g = _fig(_gnuplot(_state([M1, M2], **over))).axes[0]
    m = _fig(_modern(_state([M1, M2], **over))).axes[0]
    assert m.get_xlim() == g.get_xlim() == (1.0, 12.0)
    assert m.get_ylim() == g.get_ylim() == (0.5, 20.0)
    assert m.get_xscale() == m.get_yscale() == "log"


def test_second_y_axis_keeps_its_spine_and_settings():
    over = dict(showy2=True, y2label="Rate", y2color="#aa0000", logy2=True,
                y2range1="1", y2range2="50", displayroi=False)
    g = _fig(_gnuplot(_state([M1, M2], axes=[1, 2], **over)))
    m = _fig(_modern(_state([M1, M2], axes=[1, 2], **over)))
    ax, twin = m.axes[0], m.axes[1]
    assert twin.get_ylabel() == g.axes[1].get_ylabel() == "Rate"
    assert twin.get_yscale() == "log" and twin.get_ylim() == (1.0, 50.0)
    assert twin.spines["right"].get_visible()          # y2 axis: closed
    assert not twin.spines["top"].get_visible()
    assert not ax.spines["right"].get_visible()
    assert ax.get_legend() is None              # one legend, on the twin
    legend = twin.get_legend()
    assert [t.get_text() for t in legend.get_texts()] == ["s1", "s2"]
    assert legend.get_frame_on() is False


def test_second_x_axis_keeps_its_spine_and_ticks(tmp_path):
    def sec_of(fig):
        ax = fig.axes[0]
        return [c for c in ax.child_axes
                if c.__class__.__name__ == "SecondaryAxis"][0]
    paths = list(_calibrated(tmp_path))
    g = _fig(_gnuplot(_state(paths, showx2=True, x2_unit="pm",
                             displayroi=False)))
    m = _fig(_modern(_state(paths, showx2=True, x2_unit="pm",
                            displayroi=False)))
    gs, ms = sec_of(g), sec_of(m)
    assert ms.spines["top"].get_visible()
    assert not m.axes[0].spines["top"].get_visible()
    assert ms.get_xlabel() == gs.get_xlabel() == "Wavelength [pm]"
    fmt_g, fmt_m = gs.xaxis.get_major_formatter(), ms.xaxis.get_major_formatter()
    assert ([fmt_m(x) for x in ms.xaxis.get_majorticklocs()]
            == [fmt_g(x) for x in gs.xaxis.get_majorticklocs()])


def _bands(ax, color="#ff0000"):
    from matplotlib.colors import to_hex
    return [p for p in ax.patches
            if p.__class__.__name__ == "Rectangle" and p.get_alpha() == 0.12
            and to_hex(p.get_facecolor()) == color]


def _reds(ax):
    """Artists in the ROI colour: lines, step outlines/fills, the impulses
    (line collections) — not the bands."""
    from matplotlib.colors import to_hex
    return [ln for ln in ax.get_lines() if ln.get_color() == "#ff0000"] + [
        p for p in ax.patches if p.get_alpha() != 0.12 and (
            to_hex(p.get_edgecolor()) == "#ff0000"
            or to_hex(p.get_facecolor()) == "#ff0000")] + [
        c for c in ax.collections if c.__class__.__name__ == "LineCollection"
        and any(to_hex(col) == "#ff0000" for col in c.get_colors())]


@pytest.mark.parametrize("plotstyle", ["Standard", "Filled steps", "Steps",
                                       "Impulses"])
def test_roi_display_in_modern(plotstyle):
    over = dict(displayroi=True, roicolor="#ff0000", plotstyle=plotstyle)
    m = _fig(_modern(_state([M1], **over))).axes[0]
    g = _fig(_gnuplot(_state([M1], **over))).axes[0]
    assert _reds(m) and _reds(g)                 # the ROI colour as before
    bands = _bands(m)
    assert bands and not _bands(g)               # plus faint bands
    # mini.spe: its $ROI ranges, each from the lower to the upper border
    spec = driver.build_plot_series(_modern(_state([M1], **over)))
    s = spec["series"][0]
    want = sorted((s["edges"][lo], s["edges"][hi + 1]) for lo, hi in s["rois"])
    got = sorted((b.get_x(), b.get_x() + b.get_width()) for b in bands)
    assert len(got) == len(want)
    for g_, w_ in zip(got, want):
        assert g_ == pytest.approx(w_)


def test_roi_switches_act_in_modern():
    m = _fig(_modern(_state([M1], displayroi=False))).axes[0]
    assert not _bands(m) and not _reds(m)
    st = _modern(_state([M1, M2], displayroi=True, roicolor="#ff0000"))
    st.rows[0].show_roi = False                  # A030: row switch
    st.rows[1].show_roi = False
    m = _fig(st).axes[0]
    assert not _bands(m) and not _reds(m)


def test_plot_settings_win_over_the_style():
    over = dict(line_width="2", legend_box="box", font_size="13",
                plot_width="10", plot_height="5", plot_size_unit="in",
                displayroi=False)
    st = _modern(_state([M1, M2], **over))
    m = _fig(st)
    ax = m.axes[0]
    assert {ln.get_linewidth() for ln in ax.get_lines()} == {2.0}
    assert ax.get_legend().get_frame_on() is True
    assert tuple(m.get_size_inches()) == (10.0, 5.0)
    assert mpl_backend._rc_params(st.settings, "modern")["font.size"] == 13
    st = _modern(_state([M1, M2], legend_show=False, displayroi=False))
    assert _fig(st).axes[0].get_legend() is None
    # "Engine default" frame = the style's: none in modern
    st = _modern(_state([M1, M2], legend_box="nobox", displayroi=False))
    assert _fig(st).axes[0].get_legend().get_frame_on() is False


def test_multiple_plots_all_modern(tmp_path):
    st = _modern(_state([M1, M2], plotway="Multiple plots energy",
                        displayroi=False))
    fig = _fig(st)
    assert len(fig.axes) == 2
    for ax in fig.axes:
        assert not ax.spines["top"].get_visible()
        assert ax.get_legend().get_frame_on() is False


# --------------------------------------------------------------------------- #
# every format, PGF with the {x:g} formatter
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("ext", [".png", ".pdf"])
@pytest.mark.parametrize("case", sorted(CASES))
def test_modern_writes_png_and_pdf(case, ext, tmp_path):
    st = _modern(CASES[case](tmp_path))
    out = _write(st, str(tmp_path / ("m" + ext)))
    assert os.path.getsize(out) > 0
    ref = _write(_gnuplot(CASES[case](tmp_path)), str(tmp_path / ("g" + ext)))
    with open(out, "rb") as f, open(ref, "rb") as g:
        assert f.read() != g.read()             # a different picture


@pytest.mark.skipif(not shutil.which("pdflatex"),
                    reason="no TeX installed; .pgf needs pdflatex")
@pytest.mark.parametrize("case", sorted(CASES))
def test_modern_pgf_with_the_latex_formatter(case, tmp_path):
    import re
    st = _modern(CASES[case](tmp_path))
    st.settings["mpl_usetex"] = True             # PGF is LaTeX anyway
    out = _write(st, str(tmp_path / "m.pgf"))
    with open(out, encoding="utf-8") as f:
        text = f.read()
    # tick labels are the plain {x:g} numbers, never \mathdefault{...}
    labels = re.findall(r"\\def%\{\\%\}([^{}]*)\}\}%", text)
    assert any(re.fullmatch(r"-?\d+(\.\d+)?", t) for t in labels)
    if not case.startswith("steps_y2_log"):
        # (a log axis keeps matplotlib's own minor labels, as before A028)
        assert labels and not any("mathdefault" in t for t in labels)
    # the user's LaTeX settings are in the file, as in the gnuplot look
    assert "\\providecommand{\\mathdefault}" in text


def test_save_restores_the_rc_params(tmp_path):
    import matplotlib
    before = dict(matplotlib.rcParams)
    _write(_modern(_state([M1, M2])), str(tmp_path / "m.png"))
    assert dict(matplotlib.rcParams) == before


def test_show_interactive_draws_modern(monkeypatch):
    import warnings
    import matplotlib
    import matplotlib.pyplot as plt
    old_backend = matplotlib.get_backend()
    plt.switch_backend("agg")
    try:
        st = _modern(_state([M1, M2], gridcheck=True))
        spines_before = matplotlib.rcParams["axes.spines.top"]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")          # agg cannot show
            fig = mpl_backend.show_interactive(
                driver.build_plot_series(st), st.settings)
        ax = fig.axes[0]
        assert not ax.spines["top"].get_visible()
        assert ax.get_legend().get_frame_on() is False
        assert type(fig.get_layout_engine()).__name__ == \
            "ConstrainedLayoutEngine"
        # the session keeps its rcParams (only the LaTeX/font ones change)
        assert matplotlib.rcParams["axes.spines.top"] == spines_before
        plt.close(fig)
        st = _gnuplot(_state([M1, M2]))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fig = mpl_backend.show_interactive(
                driver.build_plot_series(st), st.settings)
        assert fig.axes[0].spines["top"].get_visible()
        plt.close(fig)
    finally:
        plt.switch_backend(old_backend)


# --------------------------------------------------------------------------- #
# configuration: round trips, old configs
# --------------------------------------------------------------------------- #
from plotspe.core import configfile  # noqa: E402
from plotspe.gui_modern import config_bridge  # noqa: E402


def _cfg_state(**over):
    return _state([M1, M2], **over)


@pytest.mark.parametrize("style", ["modern", "gnuplot"])
def test_style_survives_save_and_load(style):
    config_bridge.save_state(_cfg_state(plot_engine="matplotlib",
                                        mpl_style=style))
    stored = configfile.read_object(config_bridge.config_path())
    assert stored["config2"][0]["mpl_style"] == style
    loaded = config_bridge.load_state()
    assert loaded.settings["mpl_style"] == style
    assert driver.build_plot_series(loaded)["mpl_style"] == style


def test_style_survives_sessions_and_configuration_files(tmp_path):
    config_bridge.save_session("modern", _cfg_state(
        plot_engine="matplotlib", mpl_style="modern"))
    loaded = config_bridge.load_session("modern")
    assert mpl_styles.effective(loaded.settings) == "modern"
    template = str(tmp_path / "vorlage.json")
    config_bridge.export_config(template, _cfg_state(
        plot_engine="matplotlib", mpl_style="gnuplot"))
    assert configfile.read_object(template)["config2"][0]["mpl_style"] == \
        "gnuplot"
    config_bridge.apply_config_file(template)
    assert config_bridge.load_state().settings["mpl_style"] == "gnuplot"


def _old_config(**settings):
    """A config written before A028: no mpl_style."""
    s = {k: v for k, v in P.EXTRA_CONFIG[0].items() if k != "mpl_style"}
    s.update(settings)
    return {"config1": [{"file_path": M1, "button_color": "#1f77b4"}],
            "config2": [s]}


def test_old_config_with_matplotlib_draws_the_gnuplot_look(_isolated_config):
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(_old_config(plot_engine="matplotlib"), f)
    state = config_bridge.load_state()
    assert driver.build_plot_series(state)["mpl_style"] == "gnuplot"
    # the headless automation builds its state the same way
    store = configfile.read_object(_isolated_config)
    auto = config_bridge.state_from_store(store)
    assert driver.build_plot_series(auto)["mpl_style"] == "gnuplot"


def test_old_config_is_read_without_adding_the_key(_isolated_config):
    data = _old_config(plot_engine="matplotlib")
    assert P.config_parts(data)[1][0] == data["config2"][0]


def test_auto_plot_matplotlib_draws_the_stored_style(tmp_path, monkeypatch):
    """The automation (Auto plot, matplotlib engine) hands the stored
    style on — and the gnuplot look for an old config without the key."""
    from plotspe import automation
    drawn = []
    monkeypatch.setattr(mpl_backend, "save",
                        lambda spec, settings, path: drawn.append(spec))
    monkeypatch.chdir(tmp_path)
    for style, want in (("modern", "modern"), (None, "gnuplot")):
        st = _cfg_state(plot_engine="matplotlib", outputradio="png",
                        mpl_style=style)
        if style is None:
            del st.settings["mpl_style"]
        automation._run_plot(st)
        assert drawn[-1]["mpl_style"] == want


# --------------------------------------------------------------------------- #
# GUI (offscreen): Plot settings > Engine, the engine switch rule, window
# --------------------------------------------------------------------------- #
from tests.test_ui_layout_a027 import make_win, qapp  # noqa: E402,F401


def _dialog(qapp, **settings):
    from plotspe.gui_modern.widgets import PlotSettingsDialog
    s = dict(P.EXTRA_CONFIG[0])
    s.update(settings)
    for key in [k for k, v in settings.items() if v is None]:
        del s[key]
    state = GuiState(rows=[SpectrumRow(file_path=M1)], settings=s)
    return state, PlotSettingsDialog(state, None, nuclide_database="")


def _pick(dlg, style):
    """What a click in the combo does: select and emit "activated"."""
    i = dlg.mpl_style.findData(style)
    dlg.mpl_style.setCurrentIndex(i)
    dlg.mpl_style.activated.emit(i)


def test_style_field_only_active_with_matplotlib(qapp):
    from plotspe.gui_modern import labels
    _st, dlg = _dialog(qapp)
    items = [dlg.mpl_style.itemData(i) for i in range(dlg.mpl_style.count())]
    assert items == ["gnuplot", "modern"]
    assert dlg.mpl_style.itemText(1) == labels.MPL_STYLE["modern"]
    assert "mpl_style" in dlg.field_keys()
    assert dlg._fields["mpl_style"][2] == "Engine"
    assert not dlg.mpl_style.isEnabled() and not dlg.mpl_style.isHidden()
    dlg.engine.setCurrentText("matplotlib")
    assert dlg.mpl_style.isEnabled()
    dlg.engine.setCurrentText("gnuplot")
    assert not dlg.mpl_style.isEnabled()
    dlg.deleteLater()


def test_switching_to_matplotlib_brings_modern(qapp):
    state, dlg = _dialog(qapp)                      # nothing chosen yet
    assert dlg.mpl_style.currentData() == "gnuplot"
    dlg.engine.setCurrentText("matplotlib")
    assert dlg.mpl_style.currentData() == "modern"
    dlg._apply_and_accept()
    assert state.settings["plot_engine"] == "matplotlib"
    assert state.settings["mpl_style"] == "modern"
    assert driver.build_plot_series(state)["mpl_style"] == "modern"
    dlg.deleteLater()


def test_a_chosen_gnuplot_look_stays_when_the_engine_changes(qapp):
    state, dlg = _dialog(qapp, plot_engine="matplotlib", mpl_style="modern")
    _pick(dlg, "gnuplot")
    dlg.engine.setCurrentText("gnuplot")
    dlg.engine.setCurrentText("matplotlib")
    assert dlg.mpl_style.currentData() == "gnuplot"
    dlg._apply_and_accept()
    assert state.settings["mpl_style"] == "gnuplot"
    dlg.deleteLater()
    # and in the next dialog, engine back and forth again
    state2, dlg2 = _dialog(qapp, **state.settings)
    dlg2.engine.setCurrentText("gnuplot")
    dlg2.engine.setCurrentText("matplotlib")
    dlg2._apply_and_accept()
    assert state2.settings["mpl_style"] == "gnuplot"
    assert driver.build_plot_series(state2)["mpl_style"] == "gnuplot"
    dlg2.deleteLater()


def test_a_chosen_gnuplot_look_before_the_switch_stays(qapp):
    state, dlg = _dialog(qapp)                      # engine gnuplot
    dlg.engine.setCurrentText("matplotlib")
    _pick(dlg, "gnuplot")
    dlg._apply_and_accept()
    assert state.settings["mpl_style"] == "gnuplot"
    dlg.deleteLater()


def test_old_config_with_matplotlib_keeps_the_gnuplot_look_in_the_dialog(qapp):
    state, dlg = _dialog(qapp, plot_engine="matplotlib", mpl_style=None)
    assert "mpl_style" not in state.settings
    assert dlg.mpl_style.currentData() == "gnuplot"
    dlg._apply_and_accept()                         # OK without a change
    assert mpl_styles.stored(state.settings) == ""  # still nothing chosen
    assert driver.build_plot_series(state)["mpl_style"] == "gnuplot"
    dlg.deleteLater()


def test_reset_engine_tab_forgets_the_style(qapp):
    state, dlg = _dialog(qapp, plot_engine="matplotlib", mpl_style="gnuplot")
    dlg.reset_tab("Engine")
    dlg._apply_and_accept()
    assert state.settings["plot_engine"] == "gnuplot"
    assert state.settings["mpl_style"] == ""
    dlg.deleteLater()


def test_window_switch_to_matplotlib_draws_modern(make_win, monkeypatch):
    win = make_win()
    assert "modern" not in win.preview_group.title()

    def choose(dlg):
        dlg.engine.setCurrentText("matplotlib")
        dlg._apply_and_accept()
        return True
    win._exec_dialog = choose
    win._actions["plot_settings"].trigger()
    assert win.state.get("mpl_style") == "modern"
    assert "matplotlib (modern style)" in win.preview_group.title()
    shown = []
    monkeypatch.setattr(mpl_backend, "matplotlib_available", lambda: True)
    monkeypatch.setattr(mpl_backend, "show_interactive",
                        lambda spec, settings: shown.append(spec))
    win._actions["show_plot"].trigger()
    assert shown and shown[0]["mpl_style"] == "modern"

    def back_to_gnuplot_look(dlg):
        _pick(dlg, "gnuplot")
        dlg.engine.setCurrentText("gnuplot")
        dlg.engine.setCurrentText("matplotlib")
        dlg._apply_and_accept()
        return True
    win._exec_dialog = back_to_gnuplot_look
    win._actions["plot_settings"].trigger()
    assert win.state.get("mpl_style") == "gnuplot"
    assert "matplotlib (gnuplot style)" in win.preview_group.title()


def test_preview_stays_gnuplot_and_untouched(tmp_path):
    """The live preview is drawn by gnuplot (A027): the style changes not
    one of its commands."""
    from plotspe.gui_modern import plotting
    base = _state([M1, M2], plot_engine="matplotlib", displayroi=True)
    base.settings.pop("mpl_style", None)
    modern = _modern(_state([M1, M2], displayroi=True))
    data, png = str(tmp_path / "d.dat"), str(tmp_path / "p.png")
    assert (plotting._preview_commands(modern, data, png)
            == plotting._preview_commands(base, data, png))
    assert (driver.build_gp_commands(modern, data)
            == driver.build_gp_commands(base, data))


# --------------------------------------------------------------------------- #
# A052: the modern look has its own typeface

def test_a052_modern_fonts_gnuplot_unchanged():
    s = dict(P.EXTRA_CONFIG[0], mpl_usetex=False)
    old = mpl_backend._rc_params(s)
    assert mpl_backend._rc_params(s, "gnuplot") == old
    assert "font.sans-serif" not in old
    rc = mpl_backend._rc_params(s, "modern")
    assert rc["font.sans-serif"][0] == "Lato"
    assert rc["font.sans-serif"][-1] == "DejaVu Sans"   # ships with mpl
    assert rc["text.latex.preamble"] == old["text.latex.preamble"]


@pytest.mark.parametrize("have,line", [
    ({"lato", "helvet"}, "lato"), ({"helvet"}, "helvet"), (set(), "")])
def test_a052_tex_font_preamble(monkeypatch, have, line):
    from plotspe.core import mpl_styles
    monkeypatch.setattr(mpl_styles, "_tex_has", lambda p: p in have)
    s = dict(P.EXTRA_CONFIG[0], mpl_usetex=True, mpl_preamble=r"\usepackage{siunitx}")
    rc = mpl_backend._rc_params(s, "modern")
    pre = rc["text.latex.preamble"]
    if line:
        assert pre.startswith(r"\usepackage") and line in pre.splitlines()[0]
        assert pre.endswith(r"\usepackage{siunitx}")
    else:
        assert pre == r"\usepackage{siunitx}"
    # a .pgf keeps the document's fonts; gnuplot style never gets a font line
    assert rc["pgf.preamble"] == r"\usepackage{siunitx}"
    assert mpl_backend._rc_params(s, "gnuplot")["text.latex.preamble"] == \
        r"\usepackage{siunitx}"


def test_a052_window_and_export_use_the_same_fonts(monkeypatch):
    from plotspe.core import mpl_styles
    monkeypatch.setattr(mpl_styles, "_tex_has", lambda p: p == "helvet")
    import matplotlib.pyplot as plt
    st = _modern(_state([M1]))
    st.settings["mpl_usetex"] = True
    old_backend = plt.get_backend()
    plt.switch_backend("agg")
    saved = dict(mpl.rcParams)
    try:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                fig = mpl_backend.show_interactive(
                    driver.build_plot_series(st), st.settings)
                plt.close(fig)
            except RuntimeError:
                pass                      # no TeX: only the rc matters here
        assert "helvet" in mpl.rcParams["text.latex.preamble"]
    finally:
        mpl.rcParams.update(saved)
        plt.switch_backend(old_backend)


def test_a052_png_uses_an_installed_font(tmp_path):
    from matplotlib import font_manager
    st = _modern(_state([M1]))
    out = str(tmp_path / "m.png")
    mpl_backend.save(driver.build_plot_series(st), st.settings, out)
    assert os.path.getsize(out) > 0
    with mpl.rc_context(mpl_backend._rc_params(st.settings, "modern")):
        used = font_manager.findfont(font_manager.FontProperties(
            family=mpl.rcParams["font.family"]))
    assert os.path.exists(used)


def test_a052_window_keeps_the_modern_font_without_latex():
    # matplotlib picks the typeface when the window draws, after the build
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from plotspe.core import mpl_styles
    old_backend = plt.get_backend()
    plt.switch_backend("agg")
    saved = dict(mpl.rcParams)
    try:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            st = _modern(_state([M1]))
            fig = mpl_backend.show_interactive(
                driver.build_plot_series(st), st.settings)
            fig.canvas.draw()
            want = font_manager.findfont(font_manager.FontProperties(
                family=list(mpl_styles.MODERN_FONTS)))
            assert font_manager.findfont(fig.axes[0].xaxis.label
                                         .get_fontproperties()) == want
            assert mpl.rcParams["font.sans-serif"] == list(
                mpl_styles.MODERN_FONTS)
            plt.close(fig)
            # the next window in the gnuplot look: matplotlib's own list
            st = _gnuplot(_state([M1]))
            fig = mpl_backend.show_interactive(
                driver.build_plot_series(st), st.settings)
            assert mpl.rcParams["font.sans-serif"] == \
                mpl.rcParamsDefault["font.sans-serif"]
            plt.close(fig)
    finally:
        mpl.rcParams.update(saved)
        plt.switch_backend(old_backend)
