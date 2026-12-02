"""Hand-computed checks for ``plotspe.core.roi_stats`` (Maestro-convention ROI
statistics), for the driver's ``roi_analysis`` rows (merged ROIs + the same
calibration carry-over as the plotlines), and for the preview-only ROI
highlight object in ``gui_modern.plotting``.

The main fixture is a symmetric triangle peak (height 6, base channels 3..7)
on a constant background of 10, so every quantity is exactly predictable:
gross 122, background 11*10=110, net 12, centroid 5, FWHM 2.
"""
import math
import os

import pytest

import plotSPE
from plotspe.core.roi import find_roi, parse_and_merge_intervals
from plotspe.core.roi_stats import EDGE_CHANNELS, analyze_roi, channel_to_kev
from plotspe.core.spe import parse_file
from plotspe.gui_modern import driver, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")
MINI2 = os.path.join(FIXTURES, "mini2.spe")

# Triangle peak (0,0,0,0,3,6,3,0,0,0,0) on a constant background of 10.
TRIANGLE = [10, 10, 10, 10, 13, 16, 13, 10, 10, 10, 10]


# --------------------------------------------------------------------------- #
# core: gross / background / net / sigma
# --------------------------------------------------------------------------- #
def test_triangle_gross_background_net():
    s = analyze_roi(TRIANGLE, 0, 10)
    assert s.edge_channels == EDGE_CHANNELS
    assert s.gross == 122
    assert s.background == pytest.approx(110)
    assert s.net == pytest.approx(12)


def test_triangle_net_sigma_covariance_corrected():
    # w=11, n=3, f=11/6: var = interior + (1-f)^2*(S_lo+S_hi)
    #                        = 62 + (25/36)*60 = 103.666...
    s = analyze_roi(TRIANGLE, 0, 10)
    assert s.net_sigma == pytest.approx(math.sqrt(62 + 60 * 25 / 36))


def test_triangle_centroid_and_fwhm():
    s = analyze_roi(TRIANGLE, 0, 10)
    assert s.centroid_ch == pytest.approx(5.0)
    # half maximum 3 crosses the triangle flanks at channels 4.0 and 6.0
    assert s.fwhm_ch == pytest.approx(2.0)


def test_counts_given_as_strings():
    s = analyze_roi([str(c) for c in TRIANGLE], 0, 10)
    assert s.gross == 122 and s.net == pytest.approx(12)


# --------------------------------------------------------------------------- #
# core: keV mapping
# --------------------------------------------------------------------------- #
def test_kev_mapping_linear():
    s = analyze_roi(TRIANGLE, 0, 10, koeff=("0", "2", "0"))
    assert (s.lo_kev, s.hi_kev) == (0.0, 20.0)
    assert s.centroid_kev == pytest.approx(10.0)
    assert s.fwhm_kev == pytest.approx(4.0)


def test_kev_mapping_quadratic_uses_crossings():
    # E(x) = 1 + x + 0.5*x^2; crossings at 4 and 6: E(6)-E(4) = 25-13 = 12,
    # NOT k1*fwhm_ch = 2.
    s = analyze_roi(TRIANGLE, 0, 10, koeff=(1, 1, 0.5))
    assert s.lo_kev == pytest.approx(1.0)
    assert s.hi_kev == pytest.approx(61.0)
    assert s.centroid_kev == pytest.approx(18.5)
    assert s.fwhm_kev == pytest.approx(12.0)


def test_no_koeff_leaves_kev_none():
    s = analyze_roi(TRIANGLE, 0, 10)
    assert s.lo_kev is s.hi_kev is s.centroid_kev is s.fwhm_kev is None


def test_channel_to_kev_accepts_strings():
    assert channel_to_kev(3, ("1.0", "2.0", "0.5")) == pytest.approx(11.5)


# --------------------------------------------------------------------------- #
# core: rate
# --------------------------------------------------------------------------- #
def test_net_rate():
    assert analyze_roi(TRIANGLE, 0, 10, livetime=100).net_rate == pytest.approx(0.12)
    assert analyze_roi(TRIANGLE, 0, 10, livetime=0).net_rate is None
    assert analyze_roi(TRIANGLE, 0, 10).net_rate is None
    assert analyze_roi(TRIANGLE, 0, 10, livetime="50").net_rate == pytest.approx(0.24)


# --------------------------------------------------------------------------- #
# core: edge cases
# --------------------------------------------------------------------------- #
def test_roi_clipped_to_counts_range():
    counts = [1, 2, 3, 4, 5, 6, 7, 8]
    s = analyze_roi(counts, 5, 99)
    assert (s.lo, s.hi) == (5, 7)
    assert s.gross == 21 and s.net == pytest.approx(0)
    s = analyze_roi(counts, -5, 2)
    assert (s.lo, s.hi) == (0, 2)


def test_roi_outside_counts_and_empty_counts():
    assert analyze_roi([1, 2, 3], 10, 20) is None
    assert analyze_roi([], 0, 5) is None


def test_single_channel_roi_is_degenerate():
    s = analyze_roi([4, 9, 4], 1, 1)
    assert s.gross == 9 and s.background == pytest.approx(9)
    assert s.net == pytest.approx(0) and s.net_sigma == 0.0
    assert s.centroid_ch == pytest.approx(1.0)
    assert s.fwhm_ch is None


def test_short_roi_shrinks_edge_channels():
    # w=4 -> n=min(3, 4//2)=2: averages 4 and 8, background 4*6=24
    s = analyze_roi([4, 4, 8, 8], 0, 3)
    assert s.edge_channels == 2
    assert s.background == pytest.approx(24)
    assert s.net == pytest.approx(0)


def test_negative_net_kept_and_gross_weighted_centroid():
    counts = [10, 10, 10, 0, 0, 0, 0, 0, 10, 10, 10]
    s = analyze_roi(counts, 0, 10, livetime=10)
    assert s.net == pytest.approx(-50)
    assert s.net_rate == pytest.approx(-5.0)
    assert s.centroid_ch == pytest.approx(5.0)  # gross-weighted fallback
    assert s.fwhm_ch is None


def test_all_zero_roi_centroid_is_midpoint():
    s = analyze_roi([0] * 9, 2, 8)
    assert s.centroid_ch == pytest.approx(5.0)


def test_fwhm_none_without_clean_peak():
    # flat: profile is identically zero
    assert analyze_roi([5] * 10, 0, 9).fwhm_ch is None
    # monotonic ramp: background line reproduces the data exactly
    assert analyze_roi(list(range(10)), 0, 9).fwhm_ch is None
    # maximum at the ROI edge: no left crossing
    assert analyze_roi([6, 3, 0, 0, 0, 0], 0, 5).fwhm_ch is None


def test_edge_channels_override():
    # ROI 2..8 (w=7) with n=1: background 7*10=70, gross 82,
    # var = interior + (1-3.5)^2*(S_lo+S_hi) = 62 + 6.25*20 = 187
    s = analyze_roi(TRIANGLE, 2, 8, edge_channels=1)
    assert s.edge_channels == 1
    assert s.background == pytest.approx(70)
    assert s.net == pytest.approx(12)
    assert s.net_sigma == pytest.approx(math.sqrt(187))


def test_mini_fixture_first_roi():
    # mini.spe: counts 1..8, ROI "2 4" -> region (3,4,5), w=3, n=1:
    # gross 12, background 3*(3+5)/2 = 12, net 0,
    # var = 4 + (1-1.5)^2*8 = 6; centroid gross-weighted 38/12.
    rois = parse_and_merge_intervals(find_roi(MINI))
    assert rois == ["2 4", "5 6"]
    lo, hi = map(int, rois[0].split())
    s = analyze_roi(parse_file(MINI)[9], lo, hi, livetime=100)
    assert s.gross == 12 and s.background == pytest.approx(12)
    assert s.net == pytest.approx(0)
    assert s.net_sigma == pytest.approx(math.sqrt(6))
    assert s.centroid_ch == pytest.approx(38 / 12)
    assert s.net_rate == pytest.approx(0.0)


# --------------------------------------------------------------------------- #
# driver: roi_analysis rows + calibration carry-over
# --------------------------------------------------------------------------- #
def _state(*paths, **settings_overrides):
    settings = dict(plotSPE.EXTRA_CONFIG[0])
    settings.update({"displayroi": True, "roicolor": "#ff0000"})
    settings.update(settings_overrides)
    rows = [SpectrumRow(file_path=p, color="#0000ff") for p in paths]
    return GuiState(rows=rows, settings=settings)


def test_roi_analysis_rows_match_plot_rois_and_calibration():
    rows = driver.roi_analysis(_state(MINI, MINI2))
    assert [(r["file"], r["roi_index"], r["lo"], r["hi"]) for r in rows] == [
        ("mini.spe", 0, 2, 4), ("mini.spe", 1, 5, 6), ("mini2.spe", 0, 3, 5),
    ]
    assert rows[0]["koeff"] == (0.0, 1.0, 0.0)
    assert rows[0]["range_kev"] == (2.0, 4.0)
    assert rows[2]["koeff"] == (0.0, 2.0, 0.0)   # mini2's own calibration
    assert rows[2]["range_kev"] == (6.0, 10.0)
    # mini2 ROI 3..5 over counts 8..1: region (5,4,3), gross 12 = background
    assert rows[2]["gross"] == 12 and rows[2]["net"] == pytest.approx(0)
    assert rows[2]["net_rate"] == pytest.approx(0.0)   # livetime 200


def test_roi_analysis_is_raw_counts():
    # efficiency / livetime-division / offset must not touch the panel values
    rows = driver.roi_analysis(
        _state(MINI, MINI2, eff_var="2", divliv_var=True, offset_var="1"))
    assert rows[0]["gross"] == 12 and rows[2]["gross"] == 12


def test_roi_analysis_skips_disabled_files():
    state = _state(MINI, MINI2)
    state.rows[0].enabled = False
    rows = driver.roi_analysis(state)
    assert [r["file"] for r in rows] == ["mini2.spe"]


NOCAL_SPE = """$SPEC_ID:
nocal
$DATE_MEA:
03/03/2024 08:00:00
$MEAS_TIM:
50 60
$DATA:
0 7
       1
       2
       3
       4
       5
       6
       7
       8
$ROI:
1
1 3
"""


def test_roi_analysis_koeff_carry_over(tmp_path):
    nocal = tmp_path / "nocal.spe"
    nocal.write_text(NOCAL_SPE)
    # after mini2, a file without calibration inherits mini2's coefficients —
    # exactly what the energy plotlines do
    rows = driver.roi_analysis(_state(MINI2, str(nocal)))
    assert rows[1]["file"] == "nocal.spe"
    assert rows[1]["koeff"] == (0.0, 2.0, 0.0)
    assert rows[1]["range_kev"] == (2.0, 6.0)
    # alone, the same file has no calibration: identity koeff, no keV values
    rows = driver.roi_analysis(_state(str(nocal)))
    assert rows[0]["koeff"] == (0.0, 1.0, 0.0)
    assert rows[0]["range_kev"] is None
    assert rows[0]["centroid_kev"] is None and rows[0]["fwhm_kev"] is None


# --------------------------------------------------------------------------- #
# plotting: preview-only ROI highlight object
# --------------------------------------------------------------------------- #
def _object_lines(cmds):
    return [c for c in cmds if c.startswith("set object")]


def test_preview_highlight_rect_channels():
    state = _state(MINI, MINI2, plotway="Single plot channels")
    cmds = plotting._preview_commands(state, "d.csv", "p.png",
                                      highlight=(MINI, 0))
    objs = _object_lines(cmds)
    assert objs == [
        # A019: the drawn ROI 2..4 covers channels 1.5..4.5
        'set object 999 rectangle from first 1.5, graph 0 to first 4.5, graph 1 '
        'fc rgb "#4f9cf0" fs transparent solid 0.22 border rgb "#4f9cf0" behind'
    ]
    assert cmds.index(objs[0]) < next(
        i for i, c in enumerate(cmds) if c.lstrip().startswith("plot"))


def test_preview_highlight_rect_energy_uses_carryover_koeff():
    state = _state(MINI, MINI2, plotway="Single plot energy")
    cmds = plotting._preview_commands(state, "d.csv", "p.png",
                                      highlight=(MINI2, 0))
    objs = _object_lines(cmds)
    assert len(objs) == 1
    # mini2 (E = 2 ch) ROI 3..5 -> E(2.5)..E(5.5) (A019)
    assert "from first 5, graph 0 to first 11, graph 1" in objs[0]


def test_preview_without_highlight_has_no_object():
    state = _state(MINI, MINI2)
    assert _object_lines(plotting._preview_commands(state, "d.csv", "p.png")) == []
    # a stale highlight (row no longer present) adds nothing either
    cmds = plotting._preview_commands(state, "d.csv", "p.png",
                                      highlight=(MINI, 7))
    assert _object_lines(cmds) == []


def test_analyze_roi_negative_counts_does_not_crash():
    # regression: a subtracted spectrum saved with "keep negatives" drove the
    # Poisson variance negative and analyze_roi died in math.sqrt
    r = analyze_roi([-5.0] * 10, 0, 9)
    assert r is not None
    assert r.net == 0.0        # interior equals the edge line
    assert r.net_sigma == 0.0  # variance clamped at 0
