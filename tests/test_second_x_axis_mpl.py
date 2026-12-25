"""The second x axis in another unit in the matplotlib engine (A006).

An identity ``secondary_xaxis("top")`` — a copy of x1, linear or log like it
— carries the ticks of the unit from ``plotspe.core.units``: round values,
each at the x1 position it belongs to (checked against independent
constants), none at E <= 0 for a wavelength; the label comes from the unit
("Automatic label") or from ``x2label``; together with the twin y axis of
A005; Single and Multiple; PNG/PDF (and PGF where a TeX system exists).
The interactive window shares :func:`mpl_backend._populate`; opening it
cannot be tested headless."""
import os

import pytest

import plotSPE as P
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key

from tests.test_second_x_axis import CAL1, CAL2, _write_spe

mpl = pytest.importorskip("matplotlib")
from plotspe.core import mpl_backend  # noqa: E402

HC_KEV_PM = 1239.841984          # 1 keV <-> 1239.841984 pm (independent)
KEV_IN_J = 1.602176634e-16


@pytest.fixture
def spectra(tmp_path):
    return (_write_spe(str(tmp_path / "syn1.spe"), 4096, CAL1),
            _write_spe(str(tmp_path / "syn2.spe"), 2048, CAL2, peak=0.6))


def _state(paths, axes=None, **over):
    s = dict(P.EXTRA_CONFIG[0], mpl_usetex=False, displayroi=False,
             plotstyle="Standard", roicolor="#ff0000", showx2=True)
    s.update(over)
    axes = axes or [1] * len(paths)
    rows = [SpectrumRow(file_path=p, color=c, label="s%d" % (i + 1), y_axis=a)
            for i, (p, a, c) in enumerate(zip(paths, axes,
                                              ["#111111", "#222222"]))]
    return GuiState(rows=rows, settings=s)


def _figure(state):
    fig = mpl_backend._build_figure(driver.build_plot_series(state))
    fig.canvas.draw()
    return fig


def _secondary(ax):
    secs = [c for c in ax.child_axes if c.__class__.__name__ == "SecondaryAxis"]
    return secs[0] if secs else None


def _ticks(sec):
    """``[(x1 position, label)]`` the secondary axis shows."""
    locs = sec.xaxis.get_majorticklocs()
    fmt = sec.xaxis.get_major_formatter()
    return [(x, fmt(x)) for x in locs]


def test_no_unit_no_secondary_axis(spectra):
    fig = _figure(_state(spectra, x2label="E2"))
    assert all(_secondary(ax) is None for ax in fig.axes)
    assert driver.build_plot_series(_state(spectra))["x2"] is None


@pytest.mark.parametrize("logx", [False, True])
def test_wavelength_axis_label_and_ticks(spectra, logx):
    fig = _figure(_state(spectra, x2_unit="pm", logx=logx))
    ax = fig.axes[0]
    sec = _secondary(ax)
    assert sec is not None
    assert sec.get_xlabel() == "Wavelength [pm]"
    assert sec.get_xscale() == ("functionlog" if logx else "function")
    ticks = _ticks(sec)
    assert len(ticks) >= 4
    lo, hi = sorted(ax.get_xlim())
    for x, label in ticks:
        assert lo <= x <= hi and x > 0
        assert x * float(label) == pytest.approx(HC_KEV_PM, rel=1e-8)
    # the secondary axis is a copy of x1
    assert sec.xaxis.get_view_interval() == pytest.approx(ax.xaxis.get_view_interval())


def test_joule_and_label_choices(spectra):
    sec = _secondary(_figure(_state(spectra, x2_unit="J")).axes[0])
    assert sec.get_xlabel() == "Energy [J]"
    for x, label in _ticks(sec):
        assert float(label) == pytest.approx(x * KEV_IN_J, rel=1e-8, abs=1e-30)
    own = _secondary(_figure(_state(spectra, x2_unit="J", x2label_auto=False,
                                    x2label="Energie", x2color="#aa0000")).axes[0])
    assert own.get_xlabel() == "Energie"
    assert mpl.colors.to_hex(own.xaxis.label.get_color()) == "#aa0000"
    hidden = _secondary(_figure(_state(spectra, x2_unit="J", showx2=False)).axes[0])
    assert hidden.get_xlabel() == ""
    wn = _secondary(_figure(_state(spectra, x2_unit="cm-1")).axes[0])
    assert wn.get_xlabel() == "Wavenumber [cm$^{-1}$]"


def test_channels_on_the_calibration(spectra):
    """Three or more support points: each channel tick sits at E(ch)."""
    k0, k1, k2 = CAL1
    sec = _secondary(_figure(_state(spectra, x2_unit="channels")).axes[0])
    ticks = _ticks(sec)
    assert len(ticks) >= 3
    for x, label in ticks:
        ch = float(label)
        assert x == pytest.approx(k0 + k1 * ch + k2 * ch * ch, rel=1e-9, abs=1e-9)


def test_channels_with_an_override(spectra):
    state = _state(spectra, x2_unit="channels")
    state.energy_cal = {user_roi_key(spectra[0]): [1.0, 0.5, 0.0]}
    for x, label in _ticks(_secondary(_figure(state).axes[0])):
        assert x == pytest.approx(1.0 + 0.5 * float(label))


def test_no_calibration_no_axis(tmp_path):
    mini = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "fixtures", "mini.spe")
    fig = _figure(_state([mini], x2_unit="channels"))
    assert _secondary(fig.axes[0]) is None


def test_wavelength_with_energies_at_and_below_zero(spectra):
    """syn2 starts at -0.3 keV; with an x range from -100 keV the axis has
    ticks only where E > 0, no error."""
    fig = _figure(_state(spectra, x2_unit="nm", xrange1="-100"))
    ax = fig.axes[0]
    assert ax.get_xlim()[0] == -100
    ticks = _ticks(_secondary(ax))
    assert ticks and all(x > 0 for x, _ in ticks)


def test_x2_ticks_off(spectra):
    sec = _secondary(_figure(_state(spectra, x2_unit="pm", x2tics=False)).axes[0])
    assert not any(t.tick2line.get_visible() for t in sec.xaxis.get_major_ticks())
    assert sec.get_xlabel() == "Wavelength [pm]"


def test_together_with_the_second_y_axis(spectra):
    fig = _figure(_state(spectra, axes=[1, 2], x2_unit="angstrom", showy2=True,
                         y2label="Rate"))
    ax, ax2 = fig.axes
    assert ax2.get_ylabel() == "Rate"
    sec = _secondary(ax)
    assert sec is not None and sec.get_xlabel() == "Wavelength [Å]"
    assert sec.xaxis.get_view_interval() == pytest.approx(ax.xaxis.get_view_interval())
    for x, label in _ticks(sec):
        assert x * float(label) == pytest.approx(HC_KEV_PM / 100.0, rel=1e-8)


def test_multiple_plots_each_with_its_calibration(spectra):
    fig = _figure(_state(spectra, x2_unit="channels",
                         plotway="Multiple plots energy"))
    assert len(fig.axes) == 2
    for ax, (k0, k1, k2) in zip(fig.axes, (CAL1, CAL2)):
        ticks = _ticks(_secondary(ax))
        assert len(ticks) >= 3
        for x, label in ticks:
            ch = float(label)
            assert x == pytest.approx(k0 + k1 * ch + k2 * ch * ch, abs=1e-9)


def test_energy_units_on_a_channel_plot(spectra):
    k0, k1, k2 = CAL1
    sec = _secondary(_figure(_state(spectra, x2_unit="MeV",
                                    plotway="Single plot channels")).axes[0])
    ticks = _ticks(sec)
    assert len(ticks) >= 3
    for x, label in ticks:
        assert (k0 + k1 * x + k2 * x * x) / 1000.0 == pytest.approx(float(label),
                                                                     rel=1e-9)


@pytest.mark.parametrize("ext, magic", [("png", b"\x89PNG"), ("pdf", b"%PDF")])
def test_png_and_pdf(spectra, tmp_path, ext, magic):
    state = _state(spectra, axes=[1, 2], x2_unit="pm", logx=True)
    out = str(tmp_path / ("p." + ext))
    mpl_backend.save(driver.build_plot_series(state), state.settings, out)
    with open(out, "rb") as f:
        assert f.read(4) == magic


def _tex_available():
    import shutil
    return shutil.which("pdflatex") is not None


@pytest.mark.skipif(not _tex_available(), reason="no TeX system")
def test_pgf_contains_the_second_x_axis(spectra, tmp_path):
    state = _state(spectra, x2_unit="pm", mpl_usetex=True)
    out = str(tmp_path / "p.pgf")
    mpl_backend.save(driver.build_plot_series(state), state.settings, out)
    with open(out, encoding="utf-8") as f:
        text = f.read()
    assert "Wavelength [pm]" in text
    assert r"\%}0.5}" in text or "{0.5}" in text


@pytest.mark.parametrize("lo, hi", [("640", "700"), ("1440", "1480")])
def test_wavelength_ticks_in_a_peak_zoom(spectra, lo, hi):
    """matplotlib uses the same tick rule."""
    ax = _figure(_state(spectra, x2_unit="nm", xrange1=lo, xrange2=hi)).axes[0]
    ticks = [(x, lbl) for x, lbl in _ticks(_secondary(ax))
             if float(lo) <= x <= float(hi)]
    assert len(ticks) >= 3
    for x, label in ticks:
        assert x * float(label) == pytest.approx(HC_KEV_PM / 1000.0, rel=1e-8)
