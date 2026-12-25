"""Hand-computed checks for ``plotspe.core.calibrate`` (polynomial energy
calibration, module-docstring conventions).

The central hand-computed fixture is the weighted linear fit of
ch = [0, 1, 2], E = [0, 1, 3], sigma = [1, 1, 0.5]  (weights w = [1, 1, 2]):

    V^T W V = [[6, 9], [9, 17]]        V^T W y = [13, 25]
    det = 21
    k   = ( -4/21, 33/21 = 11/7 )
    C   = 1/21 * [[17, -9], [-9, 6]]
    fitted    = ( -4/21, 29/21, 62/21 )
    residuals = (  4/21, -8/21,  1/21 )
    chi2      = (16 + 64 + 4) / 441 = 4/21          ndf = 1
"""
import math

import pytest

from plotspe.core.calibrate import (
    CalibrationError,
    CalPoint,
    energy_to_channel,
    fit_energy_calibration,
    weighted_polyfit,
)


def pts(*triples):
    """(channel, energy[, energy_sigma]) shorthand."""
    return [CalPoint(t[0], None, t[1], t[2] if len(t) > 2 else None)
            for t in triples]


# ---------------------------------------------------------------- exact fits

def test_exact_linear_recovers_coefficients():
    fit = fit_energy_calibration(pts((0, 5), (100, 205), (200, 405)), degree=1)
    assert fit.coeffs == pytest.approx((5.0, 2.0), abs=1e-9)
    assert fit.chi2 == pytest.approx(0.0, abs=1e-15)
    assert fit.ndf == 1
    assert all(r.residual_kev == pytest.approx(0.0, abs=1e-9)
               for r in fit.residuals)
    assert fit.predict(150) == pytest.approx(305.0)


def test_exact_quadratic_recovers_coefficients():
    k = (10.0, 0.5, 0.001)
    chans = [0, 100, 200, 300]
    points = pts(*((c, k[0] + k[1] * c + k[2] * c * c) for c in chans))
    fit = fit_energy_calibration(points, degree=2)
    assert fit.coeffs == pytest.approx(k, rel=1e-9, abs=1e-9)
    assert fit.chi2 == pytest.approx(0.0, abs=1e-12)
    assert fit.ndf == 1


def test_exact_cubic_full_16k_channel_range_is_well_conditioned():
    # The internal rescaling (module docstring) must keep a cubic over a
    # 16k-channel spectrum numerically exact.
    k = (1.0, 0.4, 1e-6, 1e-11)
    chans = [0, 2000, 4000, 8000, 12000, 16000]
    points = pts(*((c, k[0] + k[1]*c + k[2]*c**2 + k[3]*c**3) for c in chans))
    fit = fit_energy_calibration(points, degree=3)
    assert fit.coeffs == pytest.approx(k, rel=1e-6, abs=1e-12)
    assert fit.ndf == 2


# ------------------------------------------------- weighted fit, hand values

def test_weighted_fit_hand_computed():
    fit = fit_energy_calibration(
        pts((0, 0, 1.0), (1, 1, 1.0), (2, 3, 0.5)), degree=1)
    assert fit.coeffs == pytest.approx((-4 / 21, 11 / 7), rel=1e-12)
    cov = [[17 / 21, -9 / 21], [-9 / 21, 6 / 21]]
    for row, expected in zip(fit.covariance, cov):
        assert row == pytest.approx(expected, rel=1e-12)
    assert fit.chi2 == pytest.approx(4 / 21, rel=1e-12)
    assert fit.ndf == 1


def test_weighted_fit_residuals_hand_computed():
    fit = fit_energy_calibration(
        pts((0, 0, 1.0), (1, 1, 1.0), (2, 3, 0.5)), degree=1)
    expected = (4 / 21, -8 / 21, 1 / 21)
    for r, e in zip(fit.residuals, expected):
        assert r.residual_kev == pytest.approx(e, rel=1e-12)
        assert r.fitted_kev == pytest.approx(r.given_kev - e, rel=1e-12)
    assert [r.channel for r in fit.residuals] == [0, 1, 2]
    assert [r.given_kev for r in fit.residuals] == [0, 1, 3]


def test_predict_sigma_is_sqrt_of_covariance_at_channel_zero():
    fit = fit_energy_calibration(
        pts((0, 0, 1.0), (1, 1, 1.0), (2, 3, 0.5)), degree=1)
    # v = (1, 0) -> sigma = sqrt(C00) = sqrt(17/21)
    assert fit.predict_sigma(0) == pytest.approx(math.sqrt(17 / 21), rel=1e-12)
    # v = (1, 1) -> v^T C v = (17 - 18 + 6)/21 = 5/21
    assert fit.predict_sigma(1) == pytest.approx(math.sqrt(5 / 21), rel=1e-12)


def test_uncertainty_band_grows_when_extrapolating():
    fit = fit_energy_calibration(
        pts((100, 50, 0.5), (200, 100, 0.5), (300, 150, 0.5),
            (400, 200, 0.5)), degree=1)
    assert fit.predict_sigma(250) < fit.predict_sigma(1000)
    assert fit.predict_sigma(250) > 0.0


def test_missing_sigma_means_unit_weight():
    a = fit_energy_calibration(pts((0, 1), (1, 2.5), (2, 3.5)), degree=1)
    b = fit_energy_calibration(
        pts((0, 1, 1.0), (1, 2.5, 1.0), (2, 3.5, 1.0)), degree=1)
    assert a.coeffs == pytest.approx(b.coeffs, rel=1e-12)
    assert a.chi2 == pytest.approx(b.chi2, rel=1e-12)


def test_channel_sigma_is_stored_but_does_not_enter_the_fit():
    plain = [CalPoint(0, None, 1, None), CalPoint(1, None, 2.5, None),
             CalPoint(2, None, 3.5, None)]
    with_ch = [CalPoint(0, 0.1, 1, None), CalPoint(1, 5.0, 2.5, None),
               CalPoint(2, 0.7, 3.5, None)]
    a, b = fit_energy_calibration(plain), fit_energy_calibration(with_ch)
    # channel_sigma never enters any computation -> bit-identical results
    assert a.coeffs == b.coeffs
    assert a.covariance == b.covariance
    assert b.points[1].channel_sigma == 5.0  # kept for persistence


# ------------------------------------------------------------ Newton inverse

def test_energy_to_channel_roundtrip_quadratic():
    coeffs = (-3.0, 0.5, 5e-5)
    fit = fit_energy_calibration(
        pts(*((c, coeffs[0] + coeffs[1]*c + coeffs[2]*c*c)
              for c in (10, 500, 1500, 4000))), degree=2)
    for ch in (10.0, 123.456, 2000.0, 3999.0):
        energy = fit.predict(ch)
        assert fit.energy_to_channel(energy) == pytest.approx(ch, abs=1e-6)


def test_energy_to_channel_linear_is_exact():
    assert energy_to_channel((5.0, 2.0), 405.0) == pytest.approx(200.0)


def test_energy_to_channel_zero_derivative_raises():
    # E(ch) = ch**2 around the extremum at ch=0: the linear start lands
    # exactly on the vanishing derivative.
    with pytest.raises(CalibrationError):
        energy_to_channel((0.0, 0.0, 1.0), 4.0)


def test_energy_to_channel_needs_at_least_linear():
    with pytest.raises(CalibrationError):
        energy_to_channel((5.0,), 10.0)


# -------------------------------------------------------------- validation

def test_degree_out_of_range_raises():
    points = pts((0, 0), (1, 1), (2, 2), (3, 3), (4, 4))
    for degree in (0, 4, -1):
        with pytest.raises(CalibrationError):
            fit_energy_calibration(points, degree=degree)


def test_too_few_points_raises():
    with pytest.raises(CalibrationError):
        fit_energy_calibration(pts((0, 0), (1, 1)), degree=2)


def test_duplicate_channels_raise():
    with pytest.raises(CalibrationError):
        fit_energy_calibration(pts((5, 10), (5, 11), (7, 20)), degree=2)


def test_non_positive_sigma_raises():
    with pytest.raises(CalibrationError):
        fit_energy_calibration(pts((0, 0, 0.0), (1, 1, 1.0)), degree=1)


def test_weighted_polyfit_rejects_mismatched_input():
    with pytest.raises(CalibrationError):
        weighted_polyfit([1, 2, 3], [1, 2], degree=1)


# --------------------------------------------------------------------------- #
# A037 Punkt 6: band scaled with max(1, chi2/ndf); no sigma -> no band
# --------------------------------------------------------------------------- #
def _line_points(sigma):
    from plotspe.core.calibrate import CalPoint
    # E = 2 + 0.5 ch with residuals +0.1, -0.1, +0.1, -0.1 keV
    return [CalPoint(ch, None, 2.0 + 0.5 * ch + r, sigma)
            for ch, r in ((100, 0.1), (200, -0.1), (300, 0.1), (400, -0.1))]


def test_band_scaled_up_when_points_scatter_more_than_their_sigmas():
    from plotspe.core.calibrate import fit_energy_calibration
    wide = fit_energy_calibration(_line_points(1.0))       # chi2/ndf < 1
    tight = fit_energy_calibration(_line_points(0.01))     # chi2/ndf >> 1
    assert wide.chi2 / wide.ndf < 1
    # unscaled the band shrinks with sigma (factor 100); the scale
    # sqrt(chi2/ndf) of the tight fit brings it back to the scatter
    unscaled = wide.predict_sigma(250) / 100
    s = tight.chi2 / tight.ndf
    assert s > 1
    assert tight.predict_sigma(250) == pytest.approx(unscaled * math.sqrt(s))


def test_no_band_without_any_energy_sigma():
    from plotspe.core.calibrate import fit_energy_calibration
    fit = fit_energy_calibration(_line_points(None))
    assert fit.predict_sigma(250) is None
    assert fit.coeffs[1] == pytest.approx(0.5, abs=0.01)   # the curve stays
