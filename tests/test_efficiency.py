"""Hand-computed checks for ``plotspe.core.efficiency`` (log-log
polynomial efficiency curve, module-docstring conventions).

The exact-reconstruction fixture is the degree-2 model

    ln eps = -1 + 0.5 * ln E - 0.05 * (ln E)**2

sampled at typical calibration energies; a linear LS fit through exact
model points must return the generating coefficients."""
import json
import math
import types

import pytest

from plotspe.core.efficiency import (
    EffCurve,
    EffPoint,
    EfficiencyError,
    efficiency_points_from_rois,
    efficiency_vector,
    fit_efficiency,
)
from plotspe.core.roi_stats import RoiStats

B2 = (-1.0, 0.5, -0.05)
ENERGIES = [60.0, 122.0, 344.0, 662.0, 1173.0, 1408.0]   # example energies


def model_eps(energy, coeffs=B2):
    x = math.log(energy)
    return math.exp(sum(b * x ** i for i, b in enumerate(coeffs)))


def exact_points(coeffs=B2, energies=ENERGIES, sigma_rel=None):
    return [EffPoint(e, model_eps(e, coeffs),
                     None if sigma_rel is None
                     else sigma_rel * model_eps(e, coeffs))
            for e in energies]


# ------------------------------------------------------------ exact fits

def test_exact_degree2_curve_is_reconstructed():
    curve = fit_efficiency(exact_points(), degree=2)
    assert curve.coeffs == pytest.approx(B2, rel=1e-9, abs=1e-12)
    assert curve.chi2 == pytest.approx(0.0, abs=1e-15)
    assert curve.ndf == len(ENERGIES) - 3
    assert all(r.residual_log == pytest.approx(0.0, abs=1e-9)
               for r in curve.residuals)
    for e in (100.0, 500.0, 1300.0):
        assert curve.eval(e) == pytest.approx(model_eps(e), rel=1e-9)


def test_default_degree4_reconstructs_a_degree4_model():
    b4 = (-2.0, 1.2, -0.3, 0.02, -0.001)
    energies = [50, 90, 150, 300, 600, 900, 1400]
    curve = fit_efficiency(exact_points(b4, energies))  # default degree=4
    assert curve.degree == 4
    assert curve.coeffs == pytest.approx(b4, rel=1e-7, abs=1e-10)
    assert curve.eval(700) == pytest.approx(model_eps(700, b4), rel=1e-8)


def test_missing_sigma_means_unit_weight():
    noisy = [EffPoint(e, model_eps(e) * f)
             for e, f in zip(ENERGIES, (1.02, 0.99, 1.01, 0.98, 1.03, 1.0))]
    with_ones = [EffPoint(p.energy_kev, p.efficiency, 1.0 * p.efficiency)
                 for p in noisy]  # sigma_ln = 1 for all == equal weights
    a, b = fit_efficiency(noisy, 2), fit_efficiency(with_ones, 2)
    assert a.coeffs == pytest.approx(b.coeffs, rel=1e-9)


def test_chi2_and_residuals_are_in_log_space():
    # One point pulled up by exactly a factor exp(0.1), sigma_ln = 0.05
    # -> chi2 = (0.1 / 0.05)**2 = 4 for an otherwise exact model ...
    points = exact_points(sigma_rel=0.05)
    pulled = points[2]
    points[2] = EffPoint(pulled.energy_kev,
                         pulled.efficiency * math.exp(0.1),
                         0.05 * pulled.efficiency)
    # ... if the other points pin the curve; use a degree-1 model so the
    # remaining 5 exact degree-2 points cannot absorb the pull entirely,
    # then verify chi2 against the independent direct formula instead.
    curve = fit_efficiency(points, degree=2)
    direct = sum((math.log(p.efficiency / curve.eval(p.energy_kev))
                  / (p.sigma / p.efficiency)) ** 2 for p in points)
    assert curve.chi2 == pytest.approx(direct, rel=1e-9)
    r = curve.residuals[2]
    assert r.residual_log == pytest.approx(
        math.log(r.given / r.fitted), rel=1e-12)


# ------------------------------------------------------- uncertainty band

def test_sigma_band_positive_and_growing_towards_the_edges():
    # With equal RELATIVE sigmas the fit runs on equal log-space weights,
    # so the honest band metric is sigma/eps. It must be positive
    # everywhere, larger at both range ends than at the best-constrained
    # interior region, and blow up further under extrapolation.
    curve = fit_efficiency(exact_points(sigma_rel=0.03), degree=2)

    def rel(e, **kw):
        return curve.sigma(e, **kw) / curve.eval(e, **kw)

    for e in (ENERGIES[0], 150.0, 500.0, 900.0, ENERGIES[-1]):
        assert curve.sigma(e) > 0
    best = rel(900.0)  # inside the dense high-energy point cluster
    assert rel(ENERGIES[0]) > best
    assert rel(ENERGIES[-1]) > best
    assert rel(3000.0, extrapolate=True) > rel(ENERGIES[-1])


def test_sigma_matches_hand_propagation_of_the_covariance():
    curve = fit_efficiency(exact_points(sigma_rel=0.03), degree=2)
    e = 500.0
    x = math.log(e)
    v = [1.0, x, x * x]
    var = sum(v[i] * curve.covariance[i][j] * v[j]
              for i in range(3) for j in range(3))
    assert curve.sigma(e) == pytest.approx(
        curve.eval(e) * math.sqrt(var), rel=1e-12)


# -------------------------------------------------------- validity range

def test_no_silent_extrapolation():
    curve = fit_efficiency(exact_points(), degree=2)
    assert (curve.e_min_kev, curve.e_max_kev) == (ENERGIES[0], ENERGIES[-1])
    assert curve.in_range(ENERGIES[0]) and curve.in_range(ENERGIES[-1])
    assert not curve.in_range(ENERGIES[0] - 1)
    assert curve.eval(ENERGIES[0] - 1) is None
    assert curve.eval(ENERGIES[-1] + 1) is None
    assert curve.sigma(ENERGIES[-1] + 1) is None
    # explicit opt-in extrapolation still works and follows the model
    assert curve.eval(2000.0, extrapolate=True) == pytest.approx(
        model_eps(2000.0), rel=1e-9)


def test_non_positive_energy_is_never_evaluated():
    curve = fit_efficiency(exact_points(), degree=2)
    assert curve.eval(0.0, extrapolate=True) is None
    assert curve.eval(-5.0, extrapolate=True) is None
    assert not curve.in_range("not a number")


# ------------------------------------------------------------- validation

def test_fit_validation_errors():
    points = exact_points()
    with pytest.raises(EfficiencyError):
        fit_efficiency(points, degree=0)
    with pytest.raises(EfficiencyError):
        fit_efficiency(points, degree=6)
    with pytest.raises(EfficiencyError):
        fit_efficiency(points[:3], degree=4)  # too few points
    with pytest.raises(EfficiencyError):
        fit_efficiency([EffPoint(-1.0, 0.1)] + points[1:], degree=2)
    with pytest.raises(EfficiencyError):
        fit_efficiency([EffPoint(60.0, 0.0)] + points[1:], degree=2)


# ------------------------------------------------------ efficiency vector

def test_efficiency_vector_with_curve_range_and_fallback():
    curve = fit_efficiency(exact_points(), degree=2)
    koeff = ("0", "1", "0")  # E = ch, driver-style string coefficients
    vec = efficiency_vector(curve, koeff, 1500)
    assert len(vec) == 1500
    assert vec[0] == 1.0                      # E = 0 -> neutral divisor
    assert vec[59] == 1.0                     # below e_min (60)
    assert vec[60] == pytest.approx(curve.eval(60.0), rel=1e-12)
    assert vec[1408] == pytest.approx(curve.eval(1408.0), rel=1e-12)
    assert vec[1409] == 1.0                   # above e_max (1408)
    marked = efficiency_vector(curve, koeff, 1500, fallback=None)
    assert marked[0] is None and marked[1409] is None
    assert marked[700] == vec[700]


def test_efficiency_vector_from_bare_coefficients_has_no_range_limit():
    vec = efficiency_vector(B2, (0.0, 1.0, 0.0), 100)
    assert vec[0] == 1.0                      # E = 0 -> fallback
    assert vec[1] == pytest.approx(model_eps(1.0), rel=1e-12)
    assert vec[99] == pytest.approx(model_eps(99.0), rel=1e-12)


def test_efficiency_vector_negative_energies_fall_back():
    vec = efficiency_vector(B2, (-10.0, 1.0, 0.0), 15)
    assert vec[:11] == [1.0] * 11             # E <= 0 for ch 0..10
    assert vec[11] == pytest.approx(model_eps(1.0), rel=1e-12)


# --------------------------------------- efficiency points from ROI rows

CS_LINE = {"energy_kev": 662.0, "intensity_pct": 80.0,   # example values
           "intensity_sigma_pct": 0.2}


def test_eff_point_from_roi_hand_computed():
    row = types.SimpleNamespace(net=1000.0, net_sigma=10.0,
                                centroid_kev=661.5)
    (p,) = efficiency_points_from_rois([row], activity_bq=1000.0,
                                       live_time_s=100.0,
                                       nuclide_lines=[CS_LINE])
    # eps = 1000 / (1000 * 0.80 * 100) = 1/80
    assert p.energy_kev == 662.0              # library energy, not centroid
    assert p.efficiency == pytest.approx(1 / 80.0, rel=1e-12)
    # sigma/eps = sqrt((10/1000)**2 + (0.2/80)**2)
    assert p.sigma == pytest.approx(
        (1 / 80.0) * math.sqrt(0.01 ** 2 + (0.2 / 80.0) ** 2), rel=1e-12)


def test_eff_points_accept_roi_stats_and_dict_rows():
    stats = RoiStats(lo=650, hi=680, edge_channels=3, gross=1200.0,
                     background=200.0, net=1000.0, net_sigma=10.0,
                     centroid_ch=661.5, fwhm_ch=2.0, net_rate=10.0,
                     lo_kev=650.0, hi_kev=680.0, centroid_kev=661.5,
                     fwhm_kev=2.0)
    as_dict = {"net": 1000.0, "net_sigma": 10.0, "centroid_kev": 661.5}
    a = efficiency_points_from_rois([stats], 1000.0, 100.0, [CS_LINE])
    b = efficiency_points_from_rois([as_dict], 1000.0, 100.0, [CS_LINE])
    assert a == b and len(a) == 1


def test_eff_points_skip_unusable_rows():
    rows = [
        {"net": 1000.0, "net_sigma": 10.0, "centroid_kev": None},  # no cal
        {"net": -5.0, "net_sigma": 3.0, "centroid_kev": 661.5},    # net <= 0
        {"net": 1000.0, "net_sigma": 10.0, "centroid_kev": 700.0},  # no line
        {"net": 1000.0, "net_sigma": 10.0, "centroid_kev": 661.5},  # good
    ]
    points = efficiency_points_from_rois(rows, 1000.0, 100.0, [CS_LINE],
                                         tolerance_kev=3.0)
    assert len(points) == 1


def test_eff_points_sorted_and_matched_to_nearest_line():
    lines = [{"energy_kev": 1173.0, "intensity_pct": 99.9,     # example values
              "intensity_sigma_pct": 0.03},
             {"energy_kev": 1332.0, "intensity_pct": 99.98,
              "intensity_sigma_pct": 0.0006}]
    rows = [{"net": 800.0, "net_sigma": 9.0, "centroid_kev": 1332.0},
            {"net": 900.0, "net_sigma": 10.0, "centroid_kev": 1173.5}]
    points = efficiency_points_from_rois(rows, 5000.0, 200.0, lines)
    assert [p.energy_kev for p in points] == [1173.0, 1332.0]


def test_eff_points_input_validation():
    row = {"net": 1.0, "net_sigma": 1.0, "centroid_kev": 661.5}
    with pytest.raises(EfficiencyError):
        efficiency_points_from_rois([row], 0.0, 100.0, [CS_LINE])
    with pytest.raises(EfficiencyError):
        efficiency_points_from_rois([row], 1000.0, -1.0, [CS_LINE])
    with pytest.raises(EfficiencyError):
        efficiency_points_from_rois([row], 1000.0, 100.0, [])


# ---------------------------------------------------------- serialisation

def test_json_roundtrip_preserves_the_curve():
    curve = fit_efficiency(exact_points(sigma_rel=0.03), degree=2)
    restored = EffCurve.from_dict(json.loads(json.dumps(curve.to_dict())))
    assert restored.coeffs == curve.coeffs
    assert restored.covariance == curve.covariance
    assert restored.chi2 == curve.chi2 and restored.ndf == curve.ndf
    assert (restored.e_min_kev, restored.e_max_kev) == (
        curve.e_min_kev, curve.e_max_kev)
    for e in (100.0, 661.66, 1300.0):
        assert restored.eval(e) == curve.eval(e)
        assert restored.sigma(e) == curve.sigma(e)
    assert restored.residuals == ()  # documented: not serialized


def test_from_dict_rejects_foreign_data():
    with pytest.raises(EfficiencyError):
        EffCurve.from_dict({"format": "something-else", "coeffs": [1]})


def test_sigma_none_for_bare_coefficient_curves():
    # regression: the covariance-free curve efficiency_vector builds
    # internally crashed .sigma() with a numpy shape error
    curve = EffCurve(coeffs=(0.1, -0.5), covariance=(), chi2=0.0, ndf=0,
                     e_min_kev=-math.inf, e_max_kev=math.inf)
    assert curve.eval(500.0) is not None
    assert curve.sigma(500.0) is None


def test_efficiency_band_scaled_and_absent_without_sigma():
    """A037 Punkt 6: like the energy calibration."""
    import math as _m
    from plotspe.core.efficiency import EffPoint, fit_efficiency
    pts = [(100.0, 0.05), (300.0, 0.021), (600.0, 0.0125), (1000.0, 0.0081),
           (1400.0, 0.0062)]
    wide = fit_efficiency([EffPoint(e, f, 0.5 * f) for e, f in pts], degree=1)
    tight = fit_efficiency([EffPoint(e, f, 0.001 * f) for e, f in pts], degree=1)
    assert wide.chi2 / wide.ndf < 1 < tight.chi2 / tight.ndf
    rel_wide = wide.sigma(500.0) / wide.eval(500.0)
    rel_tight = tight.sigma(500.0) / tight.eval(500.0)
    assert rel_tight == pytest.approx(rel_wide / 500 * _m.sqrt(tight.chi2 / tight.ndf))
    none = fit_efficiency([EffPoint(e, f) for e, f in pts], degree=1)
    assert none.sigma(500.0) is None and none.eval(500.0) > 0
    assert none.to_dict()["covariance"] == []
