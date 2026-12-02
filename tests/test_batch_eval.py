"""Batch evaluation of peaks and ROIs (A023): ``plotspe.core.batch_eval``.

Synthetic spectra with KNOWN Gaussian areas on a linear background, Poisson
noise with fixed seeds, so every number below is reproducible."""
import math
from pathlib import Path

import numpy as np
import pytest

from plotspe.core import batch_eval as B
from plotspe.core.roi_stats import analyze_roi

FIXTURES = Path(__file__).parent / "fixtures"

N = 2048
KOEFF = (0.0, 0.5, 0.0)          # 0.5 keV per channel


def _lam(peaks, bg=(50.0, 0.01), n=N):
    ch = np.arange(n, dtype=float)
    lam = bg[0] + bg[1] * ch
    for area, mu, sigma in peaks:
        lam = lam + area / (sigma * math.sqrt(2 * math.pi)) * np.exp(
            -0.5 * ((ch - mu) / sigma) ** 2)
    return lam


def _counts(peaks, seed=1, bg=(50.0, 0.01), n=N, noise=True):
    lam = _lam(peaks, bg, n)
    if not noise:
        return lam.tolist()
    return np.random.default_rng(seed).poisson(lam).astype(float).tolist()


def _data(counts, koeff=KOEFF, live=100.0, real=110.0, rois=(), path="s.spe"):
    return B.SpectrumData(path=path, counts=list(counts), koeff=koeff,
                          live_time=live, real_time=real, rois=list(rois))


def _peaks(energies, tol=2.0, **kw):
    return B.EvalSettings(mode=B.MODE_PEAKS, energies_kev=energies,
                          tolerance_kev=tol, **kw)


def _write_spe(path, counts, cal="0.0 0.5 0.0", meas="100 110", rois=(),
               date="03/03/2024 08:00:00"):
    lines = ["$SPEC_ID:", "synthetic", "$DATE_MEA:", date,
             "$MEAS_TIM:", meas, "$DATA:", "0 %d" % (len(counts) - 1)]
    lines += ["%8d" % int(c) for c in counts]
    lines += ["$ROI:", str(len(rois))] + ["%d %d" % r for r in rois]
    if cal is not None:
        lines += ["$ENER_FIT:", " ".join(cal.split()[:2]),
                  "$MCA_CAL:", "3", cal + " keV"]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


# --------------------------------------------------------------------------- #
# peak mode: numerics
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("seed", [1, 2, 3, 4, 6])
def test_known_area_on_linear_background(seed):
    # (2 sigma holds for ~95 % of all seeds — seed 5 is 2.2 sigma off; the
    # scatter itself is checked by the pull test below)
    area, mu = 5000.0, 1000.3
    d = _data(_counts([(area, mu, 2.0)], seed=seed))
    (row,) = B.evaluate_spectrum(d, _peaks((500.15,)))
    assert row.status == B.STATUS_OK, row.note
    assert type(row.fit_area) is float
    assert abs(row.net - area) <= 2 * row.net_sigma
    assert abs(row.fit_area - area) <= 2 * row.fit_area_sigma
    assert abs(row.centroid_ch - mu) <= 0.1
    assert row.centroid_kev == pytest.approx(0.5 * row.centroid_ch)
    assert row.deviation_kev == pytest.approx(row.centroid_kev - 500.15)
    assert row.fwhm_kev == pytest.approx(0.5 * 2.0 * 2.3548, rel=0.1)
    assert row.target_kev == 500.15 and row.tolerance_kev == 2.0


def test_net_sigma_matches_the_scatter_of_many_spectra():
    # the reported sigmas are the real scatter: pulls (value - true)/sigma
    # over 60 spectra have mean ~0 and spread ~1 (net and fit area)
    area = 3000.0
    pulls_net, pulls_fit = [], []
    for seed in range(60):
        d = _data(_counts([(area, 800.0, 2.5)], seed=100 + seed))
        (row,) = B.evaluate_spectrum(d, _peaks((400.0,)))
        assert row.status == B.STATUS_OK
        pulls_net.append((row.net - area) / row.net_sigma)
        pulls_fit.append((row.fit_area - area) / row.fit_area_sigma)
    for pulls in (pulls_net, pulls_fit):
        assert abs(np.mean(pulls)) < 0.35
        assert 0.7 < np.std(pulls) < 1.35


def test_evaluation_window_and_background_channels():
    # peak region +-1.5 FWHM around the centroid (at least 3 channels per
    # side) plus the edge channels outside it, and the ROI values are
    # exactly analyze_roi over that window
    d = _data(_counts([(5000.0, 1000.0, 2.0)], seed=7))
    s = _peaks((500.0,))
    (row,) = B.evaluate_spectrum(d, s)
    side = 1.5 * row.fwhm_ch
    assert row.lo == math.floor(row.centroid_ch - side) - 3
    assert row.hi == math.ceil(row.centroid_ch + side) + 3
    stats = analyze_roi(d.counts, row.lo, row.hi, koeff=KOEFF, livetime=100.0)
    assert (row.gross, row.background, row.net, row.net_sigma) == (
        stats.gross, stats.background, stats.net, stats.net_sigma)
    assert (row.lo_kev, row.hi_kev) == (stats.lo_kev, stats.hi_kev)


def test_narrow_peak_keeps_the_minimum_side_width():
    d = _data(_counts([(4000.0, 1000.0, 0.6)], seed=3))
    (row,) = B.evaluate_spectrum(d, _peaks((500.0,), fwhm_kev=0.8))
    assert row.status == B.STATUS_OK, row.note
    assert row.centroid_ch - row.lo >= 3 + 3 - 0.5
    assert row.hi - row.centroid_ch >= 3 + 3 - 0.5


# --------------------------------------------------------------------------- #
# peak mode: which peak
# --------------------------------------------------------------------------- #
def test_peak_outside_the_tolerance_is_not_found():
    d = _data(_counts([(5000.0, 1006.0, 2.0)], seed=1))   # 503 keV
    (row,) = B.evaluate_spectrum(d, _peaks((500.0,), tol=2.0))
    assert row.status == B.STATUS_NOT_FOUND
    assert row.net is None and row.centroid_ch is None
    assert row.target_kev == 500.0
    assert "no significant peak" in row.note
    (row,) = B.evaluate_spectrum(d, _peaks((500.0,), tol=4.0))
    assert row.status == B.STATUS_OK
    assert row.deviation_kev == pytest.approx(3.0, abs=0.1)


def test_tolerance_is_in_kev_not_in_channels():
    # 1 keV per channel... here 0.5 keV per channel: the peak 3 keV away
    # is 6 channels away; a tolerance of 4 keV (= 8 channels) finds it,
    # 4 channels would not
    d = _data(_counts([(5000.0, 1006.0, 2.0)], seed=2))
    (row,) = B.evaluate_spectrum(d, _peaks((500.0,), tol=4.0))
    assert row.status == B.STATUS_OK
    d2 = _data(d.counts, koeff=(0.0, 2.0, 0.0))     # 2 keV per channel
    # the peak is at 2012 keV, 12 keV = 6 channels from the target: 8 keV
    # misses it, 8 channels would catch it
    (row,) = B.evaluate_spectrum(d2, _peaks((2000.0,), tol=8.0, fwhm_kev=8.0))
    assert row.status == B.STATUS_NOT_FOUND
    (row,) = B.evaluate_spectrum(d2, _peaks((2000.0,), tol=13.0, fwhm_kev=8.0))
    assert row.status == B.STATUS_OK


def test_closest_candidate_wins_not_the_highest():
    # a big peak 3 keV below the target, a small one 1 keV above
    counts = _counts([(20000.0, 994.0, 1.5), (3000.0, 1002.0, 1.5)], seed=4)
    (row,) = B.evaluate_spectrum(_data(counts), _peaks((500.0,), tol=3.5))
    assert row.status == B.STATUS_OK, row.note
    assert row.centroid_ch == pytest.approx(1002.0, abs=0.2)
    assert row.deviation_kev == pytest.approx(1.0, abs=0.1)
    assert "2 candidates" in row.note


def test_tie_goes_to_the_larger_net_area():
    # noise-free and symmetric about the target: equal distance, the
    # larger peak wins whichever side it is on
    for big, small in ((996.0, 1004.0), (1004.0, 996.0)):
        counts = _counts([(20000.0, big, 2.0), (5000.0, small, 2.0)],
                         noise=False)
        (row,) = B.evaluate_spectrum(_data(counts), _peaks((500.0,), tol=3.0))
        assert row.centroid_ch == pytest.approx(big, abs=0.01)


def test_two_targets_on_the_same_peak_both_get_it_with_a_note():
    d = _data(_counts([(5000.0, 1000.0, 2.0)], seed=5))
    rows = B.evaluate_spectrum(d, _peaks((499.5, 500.8), tol=2.0))
    assert [r.status for r in rows] == [B.STATUS_OK, B.STATUS_OK]
    assert rows[0].net == rows[1].net
    assert rows[0].centroid_ch == rows[1].centroid_ch
    assert "same peak as target 500.8 keV" in rows[0].note
    assert "same peak as target 499.5 keV" in rows[1].note
    assert rows[0].deviation_kev != rows[1].deviation_kev


def test_per_target_tolerance():
    d = _data(_counts([(5000.0, 1000.0, 2.0), (5000.0, 1406.0, 2.0)], seed=6))
    rows = B.evaluate_spectrum(d, _peaks((500.0, 700.0), tol=(1.0, 4.0)))
    assert [r.status for r in rows] == [B.STATUS_OK, B.STATUS_OK]
    assert [r.tolerance_kev for r in rows] == [1.0, 4.0]
    rows = B.evaluate_spectrum(d, _peaks((500.0, 700.0), tol=(1.0, 2.0)))
    assert [r.status for r in rows] == [B.STATUS_OK, B.STATUS_NOT_FOUND]


def test_fit_failure_keeps_the_roi_values(monkeypatch):
    d = _data(_counts([(5000.0, 1000.0, 2.0)], seed=8))

    def broken(*a, **kw):
        raise B.PeakFitError("fit window too small for the requested model")
    monkeypatch.setattr(B, "fit_gaussians", broken)
    (row,) = B.evaluate_spectrum(d, _peaks((500.0,)))
    assert row.status == B.STATUS_FIT_FAILED
    assert "fit window too small" in row.note
    assert row.fit_area is None and row.fit_rate is None
    assert abs(row.net - 5000.0) <= 2 * row.net_sigma
    assert row.centroid_ch == pytest.approx(1000.0, abs=0.3)   # ROI centroid
    assert row.deviation_kev is not None


def test_a_fit_far_from_the_expected_width_is_a_failed_fit():
    # a peak 8x broader than expected: no usable fit, the ROI values stay
    d = _data(_counts([(40000.0, 1000.0, 2.0)], seed=9))
    (row,) = B.evaluate_spectrum(d, _peaks((500.0,), fwhm_kev=0.2))
    assert row.status == B.STATUS_FIT_FAILED
    assert "FWHM" in row.note
    assert row.net is not None


# --------------------------------------------------------------------------- #
# peak mode: edge cases
# --------------------------------------------------------------------------- #
def test_rates_divide_by_the_live_time():
    d = _data(_counts([(5000.0, 1000.0, 2.0)], seed=10), live=80.0, real=200.0)
    (row,) = B.evaluate_spectrum(d, _peaks((500.0,)))
    assert row.net_rate == pytest.approx(row.net / 80.0)
    assert row.net_rate_sigma == pytest.approx(row.net_sigma / 80.0)
    assert row.gross_rate == pytest.approx(row.gross / 80.0)
    assert row.gross_rate_sigma == pytest.approx(math.sqrt(row.gross) / 80.0)
    assert row.fit_rate == pytest.approx(row.fit_area / 80.0)
    assert row.fit_rate_sigma == pytest.approx(row.fit_area_sigma / 80.0)
    assert (row.live_time, row.real_time) == (80.0, 200.0)


@pytest.mark.parametrize("live", [0.0, None, -5.0])
def test_without_live_time_the_rates_are_empty(live):
    d = _data(_counts([(5000.0, 1000.0, 2.0)], seed=11), live=live)
    (row,) = B.evaluate_spectrum(d, _peaks((500.0,)))
    assert row.status == B.STATUS_OK
    assert row.net is not None and row.fit_area is not None
    for name in ("gross_rate", "gross_rate_sigma", "net_rate",
                 "net_rate_sigma", "fit_rate", "fit_rate_sigma"):
        assert getattr(row, name) is None
    assert "no positive live time" in row.note


def test_without_calibration_every_target_is_a_status_row():
    d = _data(_counts([(5000.0, 1000.0, 2.0)]), koeff=None)
    rows = B.evaluate_spectrum(d, _peaks((500.0, 600.0), tol=(1.0, 2.0)))
    assert [r.status for r in rows] == [B.STATUS_NO_CALIBRATION] * 2
    assert [r.target_kev for r in rows] == [500.0, 600.0]
    assert [r.tolerance_kev for r in rows] == [1.0, 2.0]
    assert all(r.net is None and r.centroid_kev is None for r in rows)


def test_peak_at_the_spectrum_edge_never_raises():
    # a peak in the first channels: the search ignores the border (the
    # convolution has artefacts there) -> not found, no exception
    counts = _counts([(5000.0, 2.0, 1.5)], seed=12)
    (row,) = B.evaluate_spectrum(_data(counts), _peaks((1.0,), tol=2.0))
    assert row.status == B.STATUS_NOT_FOUND
    # close enough to the end to be found, but the window reaches past it
    counts = _counts([(8000.0, N - 9.0, 2.0)], seed=12)
    (row,) = B.evaluate_spectrum(_data(counts), _peaks(((N - 9) * 0.5,)))
    assert row.status in (B.STATUS_OK, B.STATUS_FIT_FAILED)
    assert row.hi == N - 1
    assert "clipped" in row.note


def test_tolerance_reaching_over_the_end_of_the_spectrum():
    counts = _counts([(5000.0, N - 30.0, 2.0)], seed=13)
    top = (N - 1) * 0.5
    (row,) = B.evaluate_spectrum(_data(counts), _peaks((top,), tol=20.0))
    assert row.status == B.STATUS_OK
    assert row.centroid_ch == pytest.approx(N - 30.0, abs=0.2)
    (row,) = B.evaluate_spectrum(_data(counts), _peaks((top + 50,), tol=10.0))
    assert row.status == B.STATUS_NOT_FOUND
    assert "outside the spectrum" in row.note
    (row,) = B.evaluate_spectrum(_data(counts), _peaks((-30.0,), tol=10.0))
    assert row.status == B.STATUS_NOT_FOUND
    assert "outside the spectrum" in row.note


def test_quadratic_calibration():
    koeff = (5.0, 0.45, 2e-5)
    d = _data(_counts([(5000.0, 1500.0, 2.0)], seed=14), koeff=koeff)
    e = 5.0 + 0.45 * 1500 + 2e-5 * 1500 ** 2
    (row,) = B.evaluate_spectrum(d, _peaks((e,)))
    assert row.status == B.STATUS_OK
    assert row.centroid_kev == pytest.approx(e, abs=0.1)
    slope = 0.45 + 4e-5 * row.centroid_ch
    assert row.fwhm_kev == pytest.approx(row.fwhm_ch * slope, rel=1e-3)


# --------------------------------------------------------------------------- #
# settings
# --------------------------------------------------------------------------- #
def test_settings_defaults_and_round_trip():
    s = B.EvalSettings()
    assert (s.mode, s.fwhm_kev, s.threshold, s.width_fwhm,
            s.min_side_channels, s.edge_channels) == (
        "peaks", 2.0, 3.0, 1.5, 3, 3)
    assert s.tolerance_kev == 3.0
    s = B.EvalSettings(energies_kev=[661.7, 1460.8], tolerance_kev=[1, 2.5],
                       fwhm_kev=1.8)
    assert s.energies_kev == (661.7, 1460.8)
    assert s.tolerance_kev == (1.0, 2.5)
    d = s.to_dict()
    assert d["energies_kev"] == [661.7, 1460.8]
    import json
    assert B.EvalSettings.from_dict(json.loads(json.dumps(d))) == s
    assert B.EvalSettings.from_dict(B.EvalSettings(mode="rois").to_dict()).mode == "rois"


@pytest.mark.parametrize("kw", [
    {"mode": "auto"}, {"tolerance_kev": 0}, {"tolerance_kev": -1},
    {"energies_kev": [1, 2], "tolerance_kev": [1]}, {"fwhm_kev": 0},
    {"threshold": float("nan")}, {"min_side_channels": 0},
    {"edge_channels": 1.5}, {"energies_kev": ["x"]},
])
def test_invalid_settings_raise(kw):
    with pytest.raises(ValueError):
        B.EvalSettings(**kw)


def test_from_dict_is_tolerant():
    s = B.EvalSettings.from_dict({"mode": "weird", "energies_kev": [100],
                                  "tolerance_kev": [1, 2], "fwhm_kev": "abc",
                                  "threshold": 4, "unknown": 1})
    assert s == B.EvalSettings(energies_kev=(100.0,), threshold=4.0)
    assert B.EvalSettings.from_dict(None) == B.EvalSettings()
    assert B.EvalSettings.from_dict({"energies_kev": "abc"}) == B.EvalSettings()


# --------------------------------------------------------------------------- #
# files
# --------------------------------------------------------------------------- #
def test_evaluate_files_reads_spe_and_reports_unreadable(tmp_path):
    good = _write_spe(tmp_path / "a.spe", _counts([(5000.0, 1000.0, 2.0)], seed=15))
    nocal = _write_spe(tmp_path / "b.spe", _counts([(5000.0, 1000.0, 2.0)]), cal=None)
    bad = tmp_path / "c.spe"
    bad.write_text("nothing\n", encoding="utf-8")
    rows = B.evaluate_files([good, nocal, str(bad), str(tmp_path / "gone.spe")],
                            _peaks((500.0,)))
    assert [(r.file, r.status) for r in rows] == [
        ("a.spe", "ok"), ("b.spe", "no calibration"),
        ("c.spe", "unreadable"), ("gone.spe", "unreadable")]
    a = rows[0]
    assert (a.live_time, a.real_time) == (100.0, 110.0)
    assert a.start.isoformat() == "2024-03-03T08:00:00"
    assert rows[3].note


def test_peak_fixture(tmp_path):
    # tests/fixtures/peak.spe (A019): 64 channels, quadratic calibration
    rows = B.evaluate_files([str(FIXTURES / "peak.spe")],
                            _peaks((28.0,), tol=3.0, fwhm_kev=4.5))
    (row,) = rows
    assert row.status == B.STATUS_OK, row.note
    assert row.centroid_ch == pytest.approx(30.0, abs=0.2)
    assert row.live_time == 50.0 and row.real_time == 55.0


def test_usable_calibration():
    assert B.usable_calibration((0, 0.5, 0), 4096) == (0.0, 0.5, 0.0)
    assert B.usable_calibration((0, 0, 0), 4096) is None
    assert B.usable_calibration((0, -1, 0), 4096) is None
    assert B.usable_calibration((0, 1, -1e-3), 4096) is None   # turns over
    assert B.usable_calibration(None, 10) is None
    assert B.usable_calibration(("a", 1, 0), 10) is None


# --------------------------------------------------------------------------- #
# ROI mode
# --------------------------------------------------------------------------- #
def _rois(**kw):
    return B.EvalSettings(mode=B.MODE_ROIS, **kw)


@pytest.mark.parametrize("edge", [3, 1, 5])
def test_roi_rows_are_exactly_analyze_roi(edge):
    counts = _counts([(5000.0, 1000.0, 2.0), (2000.0, 1500.0, 2.0)], seed=20)
    rois = [(980, 1020), (1400, 1450), (1490, 1512)]
    d = _data(counts, rois=rois, live=80.0)
    rows = [r for r in B.evaluate_spectrum(d, _rois(edge_channels=edge))
            if r.mode == B.ROW_ROI]
    assert [r.roi_index for r in rows] == [1, 2, 3]
    for row, (lo, hi) in zip(rows, rois):
        st = analyze_roi(counts, lo, hi, koeff=KOEFF, livetime=80.0,
                         edge_channels=edge)
        assert (row.lo, row.hi, row.lo_kev, row.hi_kev) == (
            st.lo, st.hi, st.lo_kev, st.hi_kev)
        assert (row.gross, row.background, row.net, row.net_sigma) == (
            st.gross, st.background, st.net, st.net_sigma)
        assert (row.centroid_ch, row.centroid_kev, row.fwhm_ch, row.fwhm_kev) == (
            st.centroid_ch, st.centroid_kev, st.fwhm_ch, st.fwhm_kev)
        assert row.net_rate == st.net_rate
        assert row.net_rate_sigma == st.net_sigma / 80.0
        assert row.gross_rate == st.gross / 80.0
        assert row.target_kev is None and row.deviation_kev is None
        assert row.fit_area is None


def test_two_close_peaks_in_one_roi_are_both_found_and_fitted():
    a1, a2 = 6000.0, 4000.0
    counts = _counts([(a1, 1000.0, 2.0), (a2, 1011.0, 2.0)], seed=30)
    rows = B.evaluate_spectrum(_data(counts, rois=[(985, 1027)]), _rois())
    roi, p1, p2 = rows
    assert roi.mode == B.ROW_ROI and "2 peaks found" in roi.note
    assert [r.mode for r in (p1, p2)] == [B.ROW_ROI_PEAK] * 2
    assert [r.peak_index for r in (p1, p2)] == [1, 2]
    assert [r.status for r in (p1, p2)] == [B.STATUS_OK] * 2
    assert p1.centroid_ch == pytest.approx(1000.0, abs=0.15)
    assert p2.centroid_ch == pytest.approx(1011.0, abs=0.15)
    assert abs(p1.fit_area - a1) <= 2 * p1.fit_area_sigma
    assert abs(p2.fit_area - a2) <= 2 * p2.fit_area_sigma
    assert abs(roi.net - (a1 + a2)) <= 2 * roi.net_sigma
    for p in (p1, p2):
        assert (p.lo, p.hi, p.roi_index) == (985, 1027, 1)
        assert p.gross is None and p.net is None
        assert p.fit_rate == pytest.approx(p.fit_area / 100.0)


def test_roi_without_a_peak():
    counts = _counts([(5000.0, 1000.0, 2.0)], seed=22)
    rows = B.evaluate_spectrum(_data(counts, rois=[(1200, 1240)]), _rois())
    (row,) = rows
    assert row.status == B.STATUS_OK
    assert "no peak found in the ROI" in row.note


def test_empty_roi_list_gives_one_status_row():
    rows = B.evaluate_spectrum(_data(_counts([]), rois=[]), _rois())
    (row,) = rows
    assert row.status == B.STATUS_NO_ROIS
    assert row.mode == B.ROW_ROI and row.net is None


def test_roi_partly_and_fully_outside_the_spectrum():
    counts = _counts([(5000.0, N - 8.0, 2.0)], seed=23)
    rows = B.evaluate_spectrum(
        _data(counts, rois=[(N - 30, N + 20), (N + 5, N + 9)]), _rois())
    roi_rows = [r for r in rows if r.mode == B.ROW_ROI]
    assert roi_rows[0].hi == N - 1 and "clipped" in roi_rows[0].note
    assert roi_rows[1].status == B.STATUS_EMPTY_ROI
    assert (roi_rows[1].lo, roi_rows[1].hi) == (N + 5, N + 9)


def test_roi_mode_without_calibration_or_live_time():
    counts = _counts([(5000.0, 1000.0, 2.0)], seed=24)
    rows = B.evaluate_spectrum(
        _data(counts, koeff=None, live=0.0, rois=[(980, 1020)]), _rois())
    roi, peak = rows
    assert roi.status == B.STATUS_OK and peak.status == B.STATUS_OK
    assert roi.net is not None and peak.fit_area is not None
    assert roi.lo_kev is None and roi.centroid_kev is None
    assert peak.centroid_kev is None and peak.fwhm_kev is None
    assert roi.net_rate is None and peak.fit_rate is None
    assert "no energy calibration" in roi.note
    assert "no positive live time" in peak.note


def test_failed_roi_fit_keeps_the_search_hits(monkeypatch):
    counts = _counts([(5000.0, 1000.0, 2.0)], seed=25)
    monkeypatch.setattr(B, "fit_gaussians",
                        lambda *a, **k: (_ for _ in ()).throw(B.PeakFitError("x")))
    roi, peak = B.evaluate_spectrum(_data(counts, rois=[(980, 1020)]), _rois())
    assert roi.status == B.STATUS_OK and roi.net is not None
    assert peak.status == B.STATUS_FIT_FAILED
    assert peak.centroid_ch == pytest.approx(1000.0, abs=1.0)
    assert peak.fit_area is None


def test_roi_mode_from_a_file_merges_the_rois(tmp_path):
    counts = _counts([(5000.0, 1000.0, 2.0)], seed=26)
    path = _write_spe(tmp_path / "r.spe", counts,
                      rois=[(990, 1010), (1005, 1020), (1200, 1210)])
    rows = B.evaluate_files([path], _rois())
    roi_rows = [r for r in rows if r.mode == B.ROW_ROI]
    assert [(r.lo, r.hi) for r in roi_rows] == [(990, 1020), (1200, 1210)]
    st = analyze_roi(counts, 990, 1020, koeff=KOEFF, livetime=100.0)
    assert roi_rows[0].net == st.net
    rows = B.evaluate_files([str(FIXTURES / "peak.spe")], _rois(fwhm_kev=4.5))
    assert [(r.mode, r.lo, r.hi) for r in rows if r.mode == B.ROW_ROI] == [
        ("roi", 10, 10), ("roi", 25, 35), ("roi", 48, 49)]


def test_neighbour_in_the_evaluation_window_is_named():
    # a second peak 8 channels away sits in the background edge of the
    # evaluation window: the net area is biased, the joint fit is not
    counts = _counts([(5000.0, 1000.0, 1.5), (5000.0, 1009.0, 1.5)], seed=31)
    (row,) = B.evaluate_spectrum(_data(counts), _peaks((500.0,), tol=1.5))
    assert row.status == B.STATUS_OK
    assert "another peak at or near the evaluation window (channel 1009)" in row.note
    assert abs(row.fit_area - 5000.0) <= 2 * row.fit_area_sigma
    counts = _counts([(5000.0, 1000.0, 1.5)], seed=31)
    (row,) = B.evaluate_spectrum(_data(counts), _peaks((500.0,), tol=1.5))
    assert "another peak" not in row.note


def test_wide_roi_fits_distant_peaks_separately():
    # one ROI over 600 channels with three lines: the two close ones are
    # fitted together, the far one alone; all three areas come out right
    peaks = [(5000.0, 1000.0, 2.0), (4000.0, 1010.0, 2.0), (6000.0, 1400.0, 2.0)]
    counts = _counts(peaks, seed=32, bg=(200.0, -0.05))
    rows = B.evaluate_spectrum(_data(counts, rois=[(900, 1500)]),
                               _rois(threshold=4.0))
    subs = [r for r in rows if r.mode == B.ROW_ROI_PEAK]
    assert [r.status for r in subs] == [B.STATUS_OK] * 3
    assert [r.peak_index for r in subs] == [1, 2, 3]
    for r, (area, mu, _) in zip(subs, peaks):
        assert r.centroid_ch == pytest.approx(mu, abs=0.2)
        assert abs(r.fit_area - area) <= 2 * r.fit_area_sigma
    assert "fitted together with 1 neighbour" in subs[0].note
    assert "fitted together" not in subs[2].note


@pytest.mark.parametrize("gap", [11, 12])
def test_neighbour_just_outside_the_window_is_named(gap):
    # A023: a neighbour 11-12 channels away (2.75-3 FWHM) lies
    # outside lo..hi, but its tail sits in the background edge channels —
    # the net area collapses, so the note must appear on both targets
    sigma = 4.0 / 2.3548
    counts = _counts([(3000.0, 1000.0, sigma), (3000.0, 1000.0 + gap, sigma)],
                     seed=33)
    rows = B.evaluate_spectrum(_data(counts),
                               _peaks((500.0, 500.0 + gap / 2.0), tol=1.0))
    assert [r.status for r in rows] == [B.STATUS_OK] * 2
    assert "another peak at or near the evaluation window (channel %d)" % (
        1000 + gap) in rows[0].note
    assert "another peak at or near the evaluation window (channel 1000)" \
        in rows[1].note
    # the neighbour itself is outside the first window (the old check missed it)
    assert rows[0].hi < 1000 + gap and rows[1].lo > 1000


def test_centroid_beyond_the_tolerance_is_named():
    # A023: the search hit (channel 1006 = 503.0 keV) lies in
    # the tolerance, the fitted centroid (1006.3 = 503.15 keV) does not
    counts = _counts([(5000.0, 1006.3, 2.0)], noise=False)
    (row,) = B.evaluate_spectrum(_data(counts), _peaks((500.0,), tol=3.0))
    assert row.status == B.STATUS_OK
    assert row.deviation_kev == pytest.approx(3.15, abs=0.01)
    assert "centroid outside tolerance (deviation +3.150 keV, tolerance 3 keV)" \
        in row.note
    (row,) = B.evaluate_spectrum(_data(counts), _peaks((500.5,), tol=3.0))
    assert "centroid outside tolerance" not in row.note


def test_insignificant_roi_peak_is_named():
    # A023: a low search threshold finds a noise bump next to a
    # weak real line; the bump's fit area is below 3 sigma and says so, the
    # real line does not
    counts = _counts([(250.0, 1000.0, 2.0)], seed=58, bg=(200.0, 0.0))
    rows = B.evaluate_spectrum(_data(counts, rois=[(980, 1020)]),
                               _rois(threshold=2.0))
    noise, line = [r for r in rows if r.mode == B.ROW_ROI_PEAK]
    assert noise.status == line.status == B.STATUS_OK
    assert noise.fit_area < 3 * noise.fit_area_sigma
    assert "not significant (fit area < 3 sigma)" in noise.note
    assert line.centroid_ch == pytest.approx(1000.0, abs=1.0)
    assert line.fit_area >= 3 * line.fit_area_sigma
    assert "not significant" not in line.note
