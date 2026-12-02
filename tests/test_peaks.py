"""Tests for the pure-NumPy peak search + Gaussian fit (core/peaks.py) against
synthetic spectra with known parameters."""

import math

import numpy as np
import pytest

from plotspe.core.peaks import (
    find_peaks, fit_gaussians, PeakFitError, GaussPeak, PeakFitResult,
)

_FWHM = 2.0 * math.sqrt(2.0 * math.log(2.0))


def _gauss(n, mu, sigma, amp, bg=0.0, slope=0.0):
    x = np.arange(n, dtype=float)
    return bg + slope * x + amp * np.exp(-0.5 * ((x - mu) / sigma) ** 2)


# --------------------------------------------------------------------------- #
# peak search
# --------------------------------------------------------------------------- #
def test_find_single_peak():
    y = _gauss(400, 200.0, 4.0, 5000.0, bg=50.0)
    peaks = find_peaks(y, fwhm=_FWHM * 4.0, threshold=3.0)
    assert len(peaks) == 1
    assert abs(peaks[0] - 200) <= 1


def test_find_two_separated_peaks():
    y = _gauss(600, 150.0, 4.0, 4000.0, bg=30.0) \
        + _gauss(600, 400.0, 4.0, 4000.0)
    peaks = find_peaks(y, fwhm=_FWHM * 4.0, threshold=3.0)
    assert len(peaks) == 2
    assert abs(peaks[0] - 150) <= 1 and abs(peaks[1] - 400) <= 1


def test_find_peaks_none_on_flat():
    y = np.full(300, 100.0)
    assert find_peaks(y, fwhm=6.0, threshold=3.0) == []


# --------------------------------------------------------------------------- #
# single-Gaussian fit recovers known parameters
# --------------------------------------------------------------------------- #
def test_fit_single_gaussian_exact():
    mu, sigma, amp, bg = 200.0, 4.0, 5000.0, 40.0
    y = _gauss(400, mu, sigma, amp, bg=bg)
    res = fit_gaussians(y, 170, 230, [200], bg_degree=0)
    assert res.converged
    p = res.peaks[0]
    assert abs(p.centroid - mu) < 0.05
    assert abs(p.sigma - sigma) < 0.05
    assert abs(p.fwhm - _FWHM * sigma) < 0.1
    # area = amp * sigma * sqrt(2 pi)
    expected_area = amp * sigma * math.sqrt(2.0 * math.pi)
    assert abs(p.area - expected_area) / expected_area < 0.02
    assert p.area_sigma >= 0.0 and p.centroid_sigma >= 0.0


def test_fit_gaussian_on_sloped_background():
    mu, sigma, amp = 300.0, 5.0, 3000.0
    y = _gauss(600, mu, sigma, amp, bg=100.0, slope=0.5)
    res = fit_gaussians(y, 260, 340, [300], bg_degree=1)
    assert res.converged
    p = res.peaks[0]
    assert abs(p.centroid - mu) < 0.1
    assert abs(p.sigma - sigma) < 0.1
    # recovered slope 0.5, and the background evaluated at the window edges
    # matches the true line (the fit runs in a window-local x frame)
    assert abs(res.background[1] - 0.5) < 0.05
    bg_at = res.evaluate([260, 340]) - [
        amp * math.exp(-0.5 * ((c - mu) / sigma) ** 2) for c in (260, 340)]
    assert abs(bg_at[0] - (100.0 + 0.5 * 260)) < 5.0
    assert abs(bg_at[1] - (100.0 + 0.5 * 340)) < 5.0


# --------------------------------------------------------------------------- #
# two overlapping peaks are separated
# --------------------------------------------------------------------------- #
def test_fit_two_overlapping_peaks():
    y = _gauss(600, 295.0, 5.0, 3000.0, bg=50.0) \
        + _gauss(600, 315.0, 5.0, 2000.0)
    res = fit_gaussians(y, 260, 350, [295, 315], bg_degree=0)
    assert res.converged and len(res.peaks) == 2
    c = sorted(p.centroid for p in res.peaks)
    assert abs(c[0] - 295.0) < 0.3 and abs(c[1] - 315.0) < 0.3
    areas = {round(p.centroid): p.area for p in res.peaks}
    # the taller peak has the larger area
    lo_area = areas[min(areas)]
    hi_area = areas[max(areas)]
    assert lo_area > hi_area


def test_fit_window_too_small_raises():
    y = _gauss(100, 50.0, 3.0, 1000.0)
    with pytest.raises(PeakFitError):
        fit_gaussians(y, 48, 52, [50, 51], bg_degree=1)  # 5 pts, 8 params


def test_fit_noisy_peak_within_uncertainty():
    rng = np.random.default_rng(12345)
    mu, sigma, amp, bg = 250.0, 4.0, 4000.0, 60.0
    clean = _gauss(500, mu, sigma, amp, bg=bg)
    noisy = rng.poisson(np.maximum(clean, 0.0)).astype(float)
    res = fit_gaussians(noisy, 220, 280, [250], bg_degree=0)
    p = res.peaks[0]
    # centroid recovered within a few sigma of its own uncertainty
    assert abs(p.centroid - mu) < max(0.5, 5.0 * p.centroid_sigma)
    assert p.fwhm > 0 and p.area > 0


def test_find_peaks_smooth_passes_keeps_detecting():
    # regression: self-convolving the kernel built a 4th difference whose
    # sign flips at the peak centre — passes >= 2 then found nothing
    rng = np.random.default_rng(7)
    y = rng.poisson(_gauss(300, 100.0, 3.0, 400.0, bg=50.0)).astype(float)
    for passes in (1, 2, 3):
        peaks = find_peaks(y, fwhm=7, threshold=3.0, smooth_passes=passes)
        assert any(abs(p - 100) <= 3 for p in peaks), (passes, peaks)


def test_fit_window_must_exceed_parameter_count():
    # regression: the guard counted 2 instead of 3 parameters per peak and
    # let an 11-parameter model onto 9 points (singular, sigmas came out 0)
    y = _gauss(100, 24.0, 2.0, 500.0, bg=10.0)
    with pytest.raises(PeakFitError):
        fit_gaussians(y, 20, 28, [22, 24, 26], bg_degree=1)  # 9 pts, 11 params


# --------------------------------------------------------------------------- #
# A034: uncertainties scaled by max(1, chi2/ndf); converged in the minimum
# --------------------------------------------------------------------------- #
def _model(x, c0, c1, amp, mu, sig, x0):
    return c0 + c1 * (x - x0) + amp * np.exp(-0.5 * ((x - mu) / sig) ** 2)


def _gn_decrease(y, res):
    """By how much a full Gauss-Newton step from the end point of *res*
    (one peak, background degree 0 or 1) would lower chi-square, computed
    here with a numerical Jacobian: g^T (J^T W J)^-1 g with g = J^T W r."""
    p = res.peaks[0]
    bg = list(res.background) + [0.0] * (2 - len(res.background))
    x = np.arange(res.lo, res.hi + 1, dtype=float)
    ys = np.asarray(y, dtype=float)[res.lo:res.hi + 1]
    w = 1.0 / np.maximum(ys, 1.0)
    params = np.array(bg + [p.amplitude, p.centroid, p.sigma])
    free = [i for i in range(5) if i != 1 or len(res.background) > 1]
    cols = []
    for i in free:
        h = 1e-6 * max(1.0, abs(params[i]))
        up, dn = params.copy(), params.copy()
        up[i] += h
        dn[i] -= h
        cols.append((_model(x, *up, res.x_offset)
                     - _model(x, *dn, res.x_offset)) / (2.0 * h))
    J = np.column_stack(cols)
    r = _model(x, *params, res.x_offset) - ys
    g = (J.T * w) @ r
    return float(g @ np.linalg.solve((J.T * w) @ J, g))


def _unscaled_area_sigma(y, res):
    """The area uncertainty of the single peak of *res* from counting
    statistics alone, computed here independently of peaks.py: numerical
    Jacobian of the model, W = 1/max(y, 1), cov = (J^T W J)^-1, area
    A*sigma*sqrt(2 pi) propagated with the full covariance."""
    p = res.peaks[0]
    c0, c1 = res.background
    x = np.arange(res.lo, res.hi + 1, dtype=float)
    w = 1.0 / np.maximum(np.asarray(y, dtype=float)[res.lo:res.hi + 1], 1.0)
    params = np.array([c0, c1, p.amplitude, p.centroid, p.sigma])
    cols = []
    for i in range(params.size):
        h = 1e-6 * max(1.0, abs(params[i]))
        up, dn = params.copy(), params.copy()
        up[i] += h
        dn[i] -= h
        cols.append((_model(x, *up, res.x_offset)
                     - _model(x, *dn, res.x_offset)) / (2.0 * h))
    J = np.column_stack(cols)
    cov = np.linalg.inv((J.T * w) @ J)
    root2pi = math.sqrt(2.0 * math.pi)
    grad = np.array([0.0, 0.0, p.sigma * root2pi, 0.0, p.amplitude * root2pi])
    return math.sqrt(grad @ cov @ grad)


def _reduced_chi2(y, res):
    x = np.arange(res.lo, res.hi + 1)
    ys = np.asarray(y, dtype=float)[res.lo:res.hi + 1]
    r = res.evaluate(x) - ys
    return float(np.sum(r * r / np.maximum(ys, 1.0))) / (ys.size - 5)


def test_fit_sigma_not_shrunk_below_counting_statistics():
    # noise-free peak: chi2/ndf ~ 0. Before A034 the covariance was scaled
    # by chi2/ndf and the area came out as exact as +-0; now the counting
    # statistics of the counts themselves stay (Genie/HDTV practice).
    y = _gauss(400, 200.3, 3.0, 1500.0, bg=200.0)
    res = fit_gaussians(y, 180, 220, [200], bg_degree=1)
    assert _reduced_chi2(y, res) < 1e-6
    want = _unscaled_area_sigma(y, res)
    assert res.peaks[0].area_sigma == pytest.approx(want, rel=1e-4)
    # order of magnitude: about sqrt(peak + background under it) of ~11 300
    # peak counts on 200/channel, i.e. more than sqrt(11300) = 106
    assert 106.0 < res.peaks[0].area_sigma < 250.0


def test_fit_sigma_scaled_up_when_the_data_scatter_more():
    # deterministic extra scatter of +-3 sqrt(y) on every channel: chi2/ndf
    # well above 1, so the counting-statistics sigma grows by sqrt(chi2/ndf)
    clean = _gauss(400, 200.3, 3.0, 1500.0, bg=200.0)
    sign = np.where(np.arange(400) % 2 == 0, 1.0, -1.0)
    y = np.round(clean + 3.0 * sign * np.sqrt(clean))
    res = fit_gaussians(y, 180, 220, [200], bg_degree=1)
    red = _reduced_chi2(y, res)
    assert red > 4.0
    assert red == pytest.approx(res.chi2 / res.ndf, rel=1e-9)
    want = _unscaled_area_sigma(y, res) * math.sqrt(red)
    assert res.peaks[0].area_sigma == pytest.approx(want, rel=1e-4)


# a weak peak (area ~1000 on 2000 counts/channel, sigma 3 channels; numpy
# seed 2421, fixed here) whose flat chi-square valley kept LM taking ever
# smaller steps: before A034 it ran into max_iter and said "not converged"
# although it stood in the minimum
_WEAK_PEAK = [
    1986, 1982, 1926, 1946, 2107, 2017, 2072, 1988, 2006, 1971, 1992, 2094,
    1904, 2036, 1999, 2047, 1977, 2050, 1976, 1997, 2127, 2096, 2115, 2094,
    2189, 2154, 2106, 2046, 2019, 1878, 2005, 2022, 1950, 1987, 2114, 1997,
    2041, 1950, 1986, 2060, 2004, 2017, 1955, 1908, 2026, 2050, 1946]


def test_fit_in_the_minimum_reports_converged():
    y = np.array(_WEAK_PEAK, dtype=float)
    res = fit_gaussians(y, 0, len(y) - 1, [23], bg_degree=1)
    assert res.converged is True
    assert res.iterations < 100
    # the Gauss-Newton step promises no noticeable decrease any more
    assert _gn_decrease(y, res) <= 1e-6 * res.chi2 * 1.01
    p = res.peaks[0]
    assert abs(p.centroid - 23.27) < 3.0 * p.centroid_sigma
    # it really is the minimum: moving any parameter by a tenth of its
    # uncertainty raises chi-square (checked here, not by peaks.py)
    x = np.arange(len(y), dtype=float)
    w = 1.0 / np.maximum(y, 1.0)
    c0, c1 = res.background
    best = [c0, c1, p.amplitude, p.centroid, p.sigma]

    def chi2(par):
        r = _model(x, *par, res.x_offset) - y
        return float(np.sum(w * r * r))

    assert chi2(best) == pytest.approx(res.chi2, rel=1e-9)
    for i, s in [(2, p.amplitude_sigma), (3, p.centroid_sigma),
                 (4, p.sigma_sigma)]:
        for sign in (1.0, -1.0):
            moved = list(best)
            moved[i] += sign * 0.1 * s
            assert chi2(moved) > res.chi2


# a weak peak whose fit still crawls down a long valley after 100 iterations
# (it reaches the minimum only after ~780): the Gauss-Newton step still
# promises a real decrease, so it must not be called converged
_CRAWLING_PEAK = [101, 106, 117, 98, 91, 104, 100, 105, 114, 158, 130, 128,
                  122, 126, 128, 102, 99, 111, 108]


def test_fit_still_moving_is_not_converged():
    y = np.array(_CRAWLING_PEAK, dtype=float)
    res = fit_gaussians(y, 0, len(y) - 1, [9], bg_degree=0)
    assert _gn_decrease(y, res) > 1e-6 * res.chi2
    assert res.converged is False
    assert res.iterations == 100
    longer = fit_gaussians(y, 0, len(y) - 1, [9], bg_degree=0, max_iter=2000)
    assert longer.converged is True
    assert _gn_decrease(y, longer) <= 1e-6 * longer.chi2 * 1.01


def test_fit_stopped_early_is_not_converged():
    # two iterations from the broad start are far from the minimum
    y = np.array(_WEAK_PEAK, dtype=float)
    res = fit_gaussians(y, 0, len(y) - 1, [23], bg_degree=1, max_iter=2)
    assert res.converged is False


def test_converged_not_reported_for_a_tiny_damped_step_far_from_the_minimum():
    """A037 Punkt 8: an exponential falling background with one 'peak'
    started at channel 22: after rejected trials lambda is large, an accepted
    step is tiny -- before, that alone counted as converged (chi2 7663 after
    9 iterations, while the minimum lies below 100)."""
    import math as _m
    from plotspe.core.peaks import fit_gaussians
    y = [int(round(200 * _m.exp(-t / 6.0) + 5)) for t in range(41)]
    r = fit_gaussians(y, 0, 40, [22])
    best = fit_gaussians(y, 0, 40, [22], max_iter=2000)
    assert best.chi2 < 100
    assert not r.converged or r.chi2 <= best.chi2 * 1.001
