"""Tests for the matplotlib plotting engine + PGF/LaTeX export.

gnuplot stays the default engine; these cover the alternative matplotlib backend
the author asked for — its user-configurable LaTeX rcParams, the mathdefault
tick workaround, and rendering to png/pdf (usetex off, so no TeX needed on CI).
The actual .pgf typesetting needs a TeX install and is exercised only when one is
present.
"""

import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P
from plotspe.gui_modern.state import GuiState, SpectrumRow
from plotspe.gui_modern import driver

mpl = pytest.importorskip("matplotlib")
from plotspe.core import mpl_backend


def _state():
    f1 = os.path.abspath("tests/fixtures/mini.spe")
    f2 = os.path.abspath("tests/fixtures/mini2.spe")
    s = dict(P.EXTRA_CONFIG[0])
    s["mpl_usetex"] = False  # no TeX on CI
    return GuiState(rows=[SpectrumRow(file_path=f1), SpectrumRow(file_path=f2)],
                    settings=s)


def test_rc_params_from_user_settings():
    s = dict(P.EXTRA_CONFIG[0])
    s.update(mpl_texsystem="xelatex", mpl_usetex=True, mpl_font_family="serif",
             mpl_rcfonts=True, mpl_preamble=r"\usepackage{siunitx}")
    rc = mpl_backend._rc_params(s)
    assert rc["pgf.texsystem"] == "xelatex"
    assert rc["text.usetex"] is True
    assert rc["font.family"] == "serif"
    assert rc["pgf.rcfonts"] is True
    # the preamble is applied to BOTH pgf and usetex paths
    assert rc["pgf.preamble"] == r"\usepackage{siunitx}"
    assert rc["text.latex.preamble"] == r"\usepackage{siunitx}"


def test_default_preamble_has_mathdefault_guard():
    # the shipped default preamble defines \mathdefault so pgf never errors on it
    assert r"\providecommand{\mathdefault}" in P.EXTRA_CONFIG[0]["mpl_preamble"]


def test_build_plot_series_shape():
    spec = driver.build_plot_series(_state())
    assert len(spec["series"]) == 2
    for s in spec["series"]:
        assert len(s["x"]) == len(s["y"]) > 0
        assert s["color"].startswith("#") or s["color"]
    assert spec["xlabel"] and spec["ylabel"]


def test_mathdefault_formatter_applied():
    from matplotlib.ticker import StrMethodFormatter
    fig = mpl_backend._build_figure(driver.build_plot_series(_state()))
    ax = fig.axes[0]
    assert isinstance(ax.xaxis.get_major_formatter(), StrMethodFormatter)
    assert isinstance(ax.yaxis.get_major_formatter(), StrMethodFormatter)


def test_save_png(tmp_path):
    out = str(tmp_path / "p.png")
    mpl_backend.save(driver.build_plot_series(_state()), _state().settings, out)
    assert os.path.getsize(out) > 0


def test_series_carries_settings_and_rois():
    st = _state()
    st.set("displayroi", True)
    st.set("roicolor", "#ff0000")
    st.set("xlabel", "MyX"); st.set("ylabel", "MyY"); st.set("title_var", "T")
    st.set("logcheck", True); st.set("gridcheck", True)
    spec = driver.build_plot_series(st)
    assert spec["displayroi"] and spec["roicolor"] == "#ff0000"
    assert spec["xlabel"] == "MyX" and spec["ylabel"] == "MyY" and spec["title"] == "T"
    assert spec["logy"] and spec["grid"]
    # the mini fixtures carry ROIs, so at least one series has one
    assert any(s["rois"] for s in spec["series"])


def _reds(ax):
    """Artists in the ROI colour: lines, and (A019) the step outlines the
    step styles draw with ``ax.stairs``."""
    from matplotlib.colors import to_hex
    lines = [ln for ln in ax.get_lines() if ln.get_color() == "#ff0000"]
    steps = [p for p in ax.patches if to_hex(p.get_edgecolor()) == "#ff0000"
             or to_hex(p.get_facecolor()) == "#ff0000"]
    return lines + steps


def test_roi_rendered_in_roicolor():
    st = _state()
    st.set("displayroi", True)
    st.set("roicolor", "#ff0000")
    fig = mpl_backend._build_figure(driver.build_plot_series(st))
    assert _reds(fig.axes[0]), "ROI ranges must be drawn in the ROI colour"


def test_roi_absent_when_displayroi_off():
    st = _state()
    st.set("displayroi", False)
    st.set("roicolor", "#ff0000")
    fig = mpl_backend._build_figure(driver.build_plot_series(st))
    assert not _reds(fig.axes[0])


def test_save_pdf_multiple_mode(tmp_path):
    st = _state()
    st.set("plotway", "Multiple plots energy")
    out = str(tmp_path / "p.pdf")
    mpl_backend.save(driver.build_plot_series(st), st.settings, out)
    assert os.path.getsize(out) > 0


@pytest.mark.skipif(not shutil.which("pdflatex"),
                    reason="no TeX installed; .pgf typesetting needs pdflatex")
def test_save_pgf_with_tex(tmp_path):
    out = str(tmp_path / "p.pgf")
    mpl_backend.save(driver.build_plot_series(_state()), _state().settings, out)
    assert os.path.getsize(out) > 0


@pytest.mark.skipif(shutil.which("pdflatex") is not None,
                    reason="TeX present; the missing-TeX error path can't trigger")
def test_save_pgf_without_tex_gives_helpful_error(tmp_path):
    out = str(tmp_path / "p.pgf")
    with pytest.raises(RuntimeError) as exc:
        mpl_backend.save(driver.build_plot_series(_state()), _state().settings, out)
    assert "TeX" in str(exc.value) or "usetex" in str(exc.value)
