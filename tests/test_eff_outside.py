"""Efficiency curve outside its validity range (A062).

Outside ``e_min … e_max`` a spectrum channel is divided by the EXTRAPOLATED
curve (config2 ``eff_outside`` "extrapolate", the default — old configs
too), as long as the value is plausible (relative to the curve's own
values: its smallest ε in the range / 10 … min(1, 100 × its largest),
``core.efficiency.plausible_bounds``);
else, at E <= 0 and for a value that is no positive finite number, the
channel is empty (NaN in the plot data, ``nan`` in the CSV, an empty cell in
the workbook). "raw" is the rule before A062 (the counts stay), "hide"
leaves every channel outside empty. Checked: the core rule and its bound,
the plot data (no jump at the limit), a peak at the limit (every channel
divided, the activity axis of A060 ≈ 15 Bq), Add/Subtract and the ROI
report sums, the marking in gnuplot (commands, a real run, the interactive
session) and matplotlib (artists), the status and console note, CSV and
xlsx (the formulas evaluated and compared with the program), the dialog.

Synthetic spectra in ``tmp_path``; hermetic config (``conftest.py``); a
real gnuplot only where marked."""
import math
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import plotSPE as P  # noqa: E402
from plotspe import automation, i18n  # noqa: E402
from plotspe.core import configfile, export, spectrum_math, xlsx_export  # noqa: E402
from plotspe.core import efficiency as E  # noqa: E402
from plotspe.core.efficiency import EffCurve, efficiency_vector  # noqa: E402
from plotspe.core.gnuplot_backend import gp, run_script  # noqa: E402
from plotspe.gui_modern import driver, plotting  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

from tests.test_second_x_axis import _no_gnuplot_error, needs_gnuplot  # noqa: E402

DEFAULTS = P.EXTRA_CONFIG[0]
#: ε(E) = 5 keV / E, valid 100 … 2000 keV (ln ε = ln 5 − ln E)
CURVE = EffCurve(coeffs=(math.log(5.0), -1.0), covariance=(), chi2=0.0, ndf=0,
                 e_min_kev=100.0, e_max_kev=2000.0)
#: the flat spectrum: 300 channels of 1000 counts, E = 2 + 10 ch keV
#: (2 … 2992 keV): ch 0 (2 keV, ε = 2.5) implausible, ch 1..9 (12 … 92 keV)
#: and ch 200..299 (2002 … 2992 keV) extrapolated, ch 10..199 inside
FLAT_CAL = (2.0, 10.0, 0.0)
#: the peak at the limit: 400 channels of 0.5 keV, a Gaussian at 99 keV
#: (σ 2 keV) of a 15 Bq line, I_γ 36 %, 1e5 s live time, counts
#: N = A·I_γ·t·ε(E)·g(E)·ΔE — half of it below the limit
PEAK_CAL = (0.0, 0.5, 0.0)
A_BQ, IG, T_LIVE, E_PEAK, SIGMA = 15.0, 0.36, 1.0e5, 99.0, 2.0


def _eps(e):
    return 5.0 / e


def _write(path, counts, cal, live=100.0, rois=()):
    lines = ["$SPEC_ID:", "syn", "$SPEC_REM:", "DET# 1", "$DATE_MEA:",
             "01/01/2024 00:00:00", "$MEAS_TIM:", "%r %r" % (live, live + 10),
             "$DATA:", "0 %d" % (len(counts) - 1)]
    lines += ["%8d" % c for c in counts]
    if rois:
        lines += ["$ROI:", str(len(rois))] + ["%d %d" % r for r in rois]
    lines += ["$ENER_FIT:", "%r %r" % cal[:2], "$MCA_CAL:", "3", "%r %r %r" % cal]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


def _energy(cal, ch):
    return cal[0] + cal[1] * ch + cal[2] * ch * ch


@pytest.fixture
def flat(tmp_path):
    return _write(str(tmp_path / "flat.spe"), [1000] * 300, FLAT_CAL)


def _peak_counts():
    out = []
    for ch in range(400):
        e = _energy(PEAK_CAL, ch)
        g = math.exp(-0.5 * ((e - E_PEAK) / SIGMA) ** 2) / (SIGMA * math.sqrt(2 * math.pi))
        out.append(int(round(A_BQ * IG * T_LIVE * _eps(e) * g * PEAK_CAL[1]))
                   if e > 0 else 0)
    return out


@pytest.fixture
def peak(tmp_path):
    return _write(str(tmp_path / "peak.spe"), _peak_counts(), PEAK_CAL, T_LIVE)


def _state(paths, curve=CURVE, **settings):
    s = dict(DEFAULTS, outputname="out", displayroi=False, roicolor="#ff0000",
             plotway="Single plot energy", mpl_usetex=False)
    s.update(settings)
    rows = [SpectrumRow(file_path=p, color=c, eff_mode="curve")
            for p, c in zip(paths, ("#0000ff", "#00aa00"))]
    state = GuiState(rows=rows, settings=s)
    state.efficiency = {"curve": curve.to_dict()}
    return state


def _col(state):
    return driver.build_data_columns(state, state.enabled_filenames())[0]


# =========================================================================== #
# the core rule
# =========================================================================== #
def test_inside_the_range_every_rule_takes_the_curve():
    for mode in E.OUTSIDE_MODES:
        for e in (100.0, 661.7, 2000.0):
            value, kind = E.channel_efficiency(CURVE, e, mode)
            assert kind == E.INSIDE and value == pytest.approx(_eps(e), rel=1e-12)


def test_outside_the_rule_decides():
    """60 keV and 3000 keV lie outside: extrapolated (and marked as such),
    raw (None: the counts stay), hide (empty)."""
    for e in (60.0, 3000.0):
        value, kind = E.channel_efficiency(CURVE, e, E.EXTRAPOLATE)
        assert kind == E.EXTRAPOLATED
        assert value == pytest.approx(_eps(e), rel=1e-12)
        assert value == pytest.approx(CURVE.eval(e, extrapolate=True), rel=1e-15)
        assert E.channel_efficiency(CURVE, e, E.RAW) == (None, E.NEUTRAL)
        assert E.channel_efficiency(CURVE, e, E.HIDE) == (E.EMPTY, E.NO_VALUE)


def test_the_plausible_bound_of_an_extrapolation():
    """An extrapolated ε must lie within the curve's own smallest ε in the
    range / 10 … min(1, 100 × its largest): for ε = 5/E on 100 … 2000 keV
    (ε 0.0025 … 0.05) that is 2.5e-4 … 1 — ε(5 keV) = 1 and
    ε(20000 keV) = 2.5e-4 are used, just beyond either the channel is
    empty. Without the bound a log-log polynomial that runs away would
    multiply the counts by millions. Inside the range the curve is not
    bounded."""
    assert E.range_extremes(CURVE) == pytest.approx((0.0025, 0.05), rel=1e-12)
    assert E.plausible_bounds(CURVE) == pytest.approx((2.5e-4, 1.0), rel=1e-12)
    assert E.channel_efficiency(CURVE, 5.0, "extrapolate")[1] == E.EXTRAPOLATED
    assert E.channel_efficiency(CURVE, 4.99, "extrapolate") == (E.EMPTY, E.NO_VALUE)
    assert E.channel_efficiency(CURVE, 19900.0, "extrapolate")[1] == E.EXTRAPOLATED
    assert E.channel_efficiency(CURVE, 20100.0, "extrapolate") == (E.EMPTY, E.NO_VALUE)
    # the extremes are exact, also inside the range: a parabola in ln E with
    # its maximum ε = 0.05 at 300 keV (both ends lie far below it)
    x0 = math.log(300.0)
    arch = EffCurve(coeffs=(math.log(0.05) - 0.5 * x0 * x0, x0, -0.5),
                    covariance=(), chi2=0.0, ndf=0, e_min_kev=100.0,
                    e_max_kev=2000.0)
    smallest, largest = E.range_extremes(arch)
    assert largest == pytest.approx(0.05, rel=1e-12)
    assert smallest == pytest.approx(arch.eval(2000.0), rel=1e-12)
    assert max(arch.eval(100.0), arch.eval(2000.0)) < 0.04
    # above: at most 100 × the largest ε of the range (here 0.1, below 1)
    small = EffCurve(coeffs=(math.log(0.1), -1.0), covariance=(), chi2=0.0,
                     ndf=0, e_min_kev=100.0, e_max_kev=2000.0)   # ε = 0.1/E
    assert E.plausible_bounds(small) == pytest.approx((5e-6, 0.1), rel=1e-12)
    assert E.channel_efficiency(small, 1.0, "extrapolate")[1] == E.EXTRAPOLATED
    assert E.channel_efficiency(small, 0.99, "extrapolate") == (E.EMPTY, E.NO_VALUE)
    # a steep curve (ε ∝ E^-8): far below its range ε would be astronomical
    steep = EffCurve(coeffs=(math.log(0.01) + 8 * math.log(100.0), -8.0),
                     covariance=(), chi2=0.0, ndf=0, e_min_kev=100.0,
                     e_max_kev=2000.0)
    assert E.channel_efficiency(steep, 10.0, "extrapolate") == (E.EMPTY, E.NO_VALUE)
    assert steep.eval(10.0, extrapolate=True) > 1e5
    # inside, a value above 1 is the user's measurement: kept
    big = EffCurve(coeffs=(math.log(2.0),), covariance=(), chi2=0.0, ndf=0,
                   e_min_kev=100.0, e_max_kev=2000.0)
    assert E.channel_efficiency(big, 500.0, "extrapolate") == (2.0, E.INSIDE)
    assert E.channel_efficiency(big, 50.0, "extrapolate") == (E.EMPTY, E.NO_VALUE)


def test_E_at_or_below_zero_and_unusable_values_are_empty_unless_raw():
    absurd = EffCurve(coeffs=(800.0,), covariance=(), chi2=0.0, ndf=0,
                      e_min_kev=1.0, e_max_kev=10.0)       # exp(800): overflow
    for mode, blank in (("extrapolate", (E.EMPTY, E.NO_VALUE)),
                        ("hide", (E.EMPTY, E.NO_VALUE)),
                        ("raw", (None, E.NEUTRAL))):
        assert E.channel_efficiency(CURVE, 0.0, mode) == blank
        assert E.channel_efficiency(CURVE, -3.0, mode) == blank
        assert E.channel_efficiency(absurd, 5.0, mode) == blank


def test_raw_is_exactly_the_rule_before():
    """"raw" gives every divisor the pipeline gave before A062:
    efficiency_vector without extrapolation, an unusable value as None — on
    a quadratic calibration with E < 0 at the start."""
    cal = (-3.0, 0.7, 2e-4)
    before = [driver._usable_curve_value(v) for v in
              efficiency_vector(CURVE, cal, 4096, fallback=None)]
    divisors, kinds = E.channel_efficiencies(CURVE, cal, 4096, "raw")
    assert divisors == before
    assert set(kinds) == {E.INSIDE, E.NEUTRAL}


def test_empty_is_no_number():
    with pytest.raises(TypeError):
        float(E.EMPTY)
    import pickle
    assert pickle.loads(pickle.dumps(E.EMPTY)) is E.EMPTY
    assert E.is_empty(E.EMPTY) and not E.is_empty(None) and not E.is_empty(0.0)


def test_the_setting_and_old_configs():
    """Default "extrapolate" — also for a config written before A062 (no
    key) and an unknown value: a deliberate change of the default."""
    assert DEFAULTS["eff_outside"] == "extrapolate"
    for value, mode in ((None, "extrapolate"), ("", "extrapolate"),
                        ("odd", "extrapolate"), ("RAW", "raw"), (" hide", "hide"),
                        ("extrapolate", "extrapolate"), (3, "extrapolate")):
        assert E.outside_mode_of(value) == mode
        assert configfile._setting_for("eff_outside", value, DEFAULTS) == mode
    state = GuiState(rows=[], settings={})
    assert driver.eff_outside(state) == "extrapolate"


def test_kind_runs():
    kinds = ["empty", "extrapolated", "extrapolated", "inside", "extrapolated"]
    assert E.kind_runs(kinds) == [(1, 2), (4, 4)]
    assert E.kind_runs(kinds, E.NO_VALUE) == [(0, 0)]
    assert E.kind_runs([]) == []


# =========================================================================== #
# the plot data
# =========================================================================== #
def test_channels_outside_are_divided_by_the_extrapolated_eps(flat):
    """Below 100 keV and above 2000 keV every channel is 1000 / ε(E): the
    data run on smoothly across both limits (before: a jump by 1/ε)."""
    y = _col(_state([flat]))
    for ch in list(range(1, 10)) + list(range(10, 200, 37)) + [199, 200, 250, 299]:
        assert y[ch] == round(1000 / _eps(_energy(FLAT_CAL, ch)), 4), ch
    assert y[10] / y[9] == pytest.approx(102.0 / 92.0)      # no jump at 100 keV
    assert y[200] / y[199] == pytest.approx(2002.0 / 1992.0)  # nor at 2000 keV


def test_an_implausible_channel_is_empty(flat):
    """ch 0: E = 2 keV, the extrapolated ε = 2.5 > 1: no value (NaN — a gap
    in either engine, the missing value of gnuplot's data file)."""
    y = _col(_state([flat]))
    assert math.isnan(y[0]) and not any(math.isnan(v) for v in y[1:])
    assert gp.m_str(None, [y]).splitlines()[0] == "NaN "


def test_raw_divides_as_before(flat):
    y = _col(_state([flat], eff_outside="raw"))
    assert y[:10] == [1000.0] * 10 and y[200:] == [1000.0] * 100
    assert y[10] == round(1000 / _eps(102.0), 4)
    assert driver.efficiency_divisors(_state([flat], eff_outside="raw"),
                                      [flat])[0][:2] == [None, None]


def test_hide_draws_nothing_outside(flat):
    y = _col(_state([flat], eff_outside="hide"))
    assert all(math.isnan(v) for v in y[:10] + y[200:])
    assert y[10:200] == [round(1000 / _eps(_energy(FLAT_CAL, c)), 4)
                         for c in range(10, 200)]


def test_a_peak_at_the_limit_is_divided_in_every_channel(peak):
    """The peak at 99 keV straddles the limit at 100 keV: each of its
    channels is counts / ε(E) — none left raw (before: the lower half)."""
    state = _state([peak])
    counts = _peak_counts()
    y = _col(state)
    for ch in range(180, 220):                 # 90 … 109.5 keV
        assert y[ch] == round(counts[ch] / _eps(_energy(PEAK_CAL, ch)), 4), ch
    divisors = driver.efficiency_divisors(state, [peak])[0]
    assert None not in divisors[1:] and E.EMPTY is divisors[0]   # E = 0


def test_add_and_subtract_count_an_empty_channel_as_zero(flat):
    divisors = driver.efficiency_divisors(_state([flat]), [flat])[0]
    corrected = spectrum_math.divide_by_efficiency([1000] * 300, divisors)
    assert corrected[0] == 0.0 and corrected[1] == pytest.approx(1000 / _eps(12.0))
    assert not spectrum_math.is_neutral_efficiency([E.EMPTY, 1.0])
    assert spectrum_math.divisor_at([E.EMPTY], 0) is E.EMPTY
    assert spectrum_math.corrected_count(1000, E.EMPTY) == 0.0


def test_the_roi_report_sums_skip_an_empty_channel():
    sums = export._corrected_range_sums(["0 2"], ["10", "20", "30"],
                                        [E.EMPTY, 0.5, None])
    assert sums == [20 / 0.5 + 30]


# =========================================================================== #
# A060: the activity axis of a peak at the limit
# =========================================================================== #
def _activity_sum(state, lo=150, hi=250):
    scale, problem = driver.y2_scale(state)
    assert problem is None, problem
    y = _col(state)
    return sum(scale.to_y2(v) for v in y[lo:hi + 1])


def test_the_activity_axis_of_a_peak_at_the_limit(peak):
    """y1 divided everywhere, the line at 99 keV (outside the curve): the
    axis takes no ε of its own, and the activity summed over the peak is
    the 15 Bq of the line. With "raw" the lower half stays raw and ε is
    applied to the divided upper half once more: far off."""
    kw = dict(y2_mode="activity", y2_igamma="36", y2_energy="99",
              y2_eff="0.05")
    state = _state([peak], **kw)
    assert driver.curve_at_line(CURVE, 99.0, "extrapolate") == E.EXTRAPOLATED
    assert _activity_sum(state) == pytest.approx(A_BQ, rel=5e-3)
    note = driver.y2_preset_note(state)
    assert "ε extrapolated at the line" in note and "(100 … 2000 keV)" in note
    i18n.set_language("de")
    try:
        assert "ε an der Linie extrapoliert" in driver.y2_preset_note(state)
    finally:
        i18n.set_language("en")
    raw = _activity_sum(_state([peak], eff_outside="raw", **kw))
    assert raw > 5 * A_BQ


def test_curve_divides_at_follows_the_rule():
    for e, inside in ((100.0, True), (2000.0, True), (99.999, False),
                      (2000.001, False)):
        assert driver.curve_divides_at(CURVE, e, "raw") is inside
        assert driver.curve_divides_at(CURVE, e, "extrapolate") is True
        assert driver.curve_divides_at(CURVE, e, "hide") is inside
    for mode in E.OUTSIDE_MODES:
        assert driver.curve_divides_at(CURVE, 0.0, mode) is False
    assert driver.curve_divides_at(CURVE, 4.0, "extrapolate") is False  # ε > 1


def test_a_hidden_line_keeps_y1_divided(peak):
    """"hide": y1 shows counts/ε wherever it shows anything — the axis takes
    no ε of its own and says that y1 has no value at the line."""
    state = _state([peak], y2_mode="activity", y2_igamma="36",
                   y2_energy="99", y2_eff="0.05", eff_outside="hide")
    scale, _p = driver.y2_scale(state)
    assert scale.factor == pytest.approx(1 / (T_LIVE * IG), rel=1e-12)
    assert "y1 has no value at E = 99 keV" in driver.y2_preset_note(state)


# =========================================================================== #
# the marking: gnuplot
# =========================================================================== #
def _marks(cmds):
    return [c for c in cmds if c.startswith(("set object 8", "set label 8",
                                             "unset object 8", "unset label 8"))]


def test_gnuplot_marks_the_extrapolated_ranges(flat):
    """A faint grey rectangle over the plot height behind the curves and a
    small vertical label "ε extrapolated" per range — channel k covers
    [E(k−½), E(k+½)]: ch 1..9 → 7 … 97 keV, ch 200..299 → 1997 … 2997 keV.
    Before the plot command; "raw" and "hide" mark nothing."""
    cmds = driver.build_gp_commands(_state([flat]), "d.csv")
    assert _marks(cmds) == [
        'set object 860 rectangle from first 7, graph 0 to first 97, graph 1 '
        'fc rgb "#808080" fs transparent solid 0.12 noborder behind',
        'set label 860 "ε extrapolated" at first 7, graph 0.98 rotate by 90 '
        'right offset character 1,0 front textcolor rgb "#808080" font ",8"',
        'set object 861 rectangle from first 1997, graph 0 to first 2997, '
        'graph 1 fc rgb "#808080" fs transparent solid 0.12 noborder behind',
        'set label 861 "ε extrapolated" at first 1997, graph 0.98 rotate by 90 '
        'right offset character 1,0 front textcolor rgb "#808080" font ",8"']
    plot = next(i for i, c in enumerate(cmds) if c.startswith("plot "))
    assert all(cmds.index(m) < plot for m in _marks(cmds))
    for mode in ("raw", "hide"):
        assert _marks(driver.build_gp_commands(_state([flat], eff_outside=mode),
                                               "d.csv")) == []
    wide = EffCurve(coeffs=CURVE.coeffs, covariance=(), chi2=0.0, ndf=0,
                    e_min_kev=1.0, e_max_kev=5000.0)
    assert _marks(driver.build_gp_commands(_state([flat], curve=wide), "d.csv")) == []
    i18n.set_language("de")
    try:
        cmds = driver.build_gp_commands(_state([flat]), "d.csv")
    finally:
        i18n.set_language("en")
    assert 'set label 860 "ε extrapoliert"' in _marks(cmds)[1]


def test_the_marking_is_cut_to_the_x_range(flat):
    def spans(**kw):
        return driver.eff_mark_spans(_state([flat], **kw))
    assert spans(xrange1="50", xrange2="2500") == [[(50.0, 97.0), (1997.0, 2500.0)]]
    assert spans(xrange1="200", xrange2="1500") == [[]]
    assert spans(xrange2="60") == [[(7.0, 60.0)]]
    assert spans(xoffset_var="0") == [[(7.0, 97.0), (1997.0, 2997.0)]]


def test_multiple_plots_mark_each_subplot(flat, tmp_path):
    """Each subplot gets the ranges of its spectrum; the previous ones are
    removed first."""
    other = _write(str(tmp_path / "other.spe"), [1000] * 100, (50.0, 1.0, 0.0))
    cmds = driver.build_gp_commands(
        _state([flat, other], plotway="Multiple plots energy",
               outputradio="png"), "d.csv")
    plots = [i for i, c in enumerate(cmds) if c.startswith("plot ")]
    first = _marks(cmds[:plots[0]])
    second = _marks(cmds[plots[0]:plots[1]])
    assert [c.split(" rectangle")[0] for c in first if "object" in c] == [
        "set object 860", "set object 861"]
    # other.spe: E = 50 … 149 keV, ch 0..49 extrapolated (49.5 … 99.5 keV)
    assert second[:4] == ["unset object 860", "unset label 860",
                          "unset object 861", "unset label 861"]
    assert second[4].startswith(
        "set object 860 rectangle from first 49.5, graph 0 to first 99.5,")
    assert len(second) == 6


class _FakeGp:
    def __init__(self):
        self.sent = []

    def save(self, cols, path):
        pass

    def c(self, cmd):
        self.sent.append(cmd)

    def alive(self):
        return True


def test_the_interactive_session_removes_an_old_marking(flat):
    session = plotting.InteractiveSession()
    session._gp = fake = _FakeGp()
    session._custom = str(DEFAULTS.get("customcommands") or "")  # no restart
    session.plot(_state([flat], outputradio="interactive window"))
    assert "set object 861 rectangle" in " ".join(fake.sent)
    fake.sent.clear()
    session.plot(_state([flat], outputradio="interactive window", eff_outside="raw"))
    assert fake.sent[:4] == ["unset object 860", "unset label 860",
                             "unset object 861", "unset label 861"]
    assert not any(c.startswith("set object 86") for c in fake.sent)
    fake.sent.clear()
    session.plot(_state([flat], outputradio="interactive window", eff_outside="raw"))
    assert not any("object 86" in c for c in fake.sent)


@needs_gnuplot
@pytest.mark.parametrize("mode", ["extrapolate", "hide"])
def test_gnuplot_draws_the_marking_without_a_warning(flat, tmp_path, mode):
    state = _state([flat], eff_outside=mode, plotstyle="Steps", logcheck=True)
    data = str(tmp_path / "d.csv").replace("\\", "/")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(
            state, state.enabled_filenames())))
    out = str(tmp_path / "r.png").replace("\\", "/")
    cmds = [c for c in driver.build_gp_commands(state, data)
            if not c.startswith("set terminal")]
    proc = run_script(["set encoding utf8", "set terminal pngcairo",
                       'set output "%s"' % out] + cmds + ["unset output"],
                      cwd=str(tmp_path), timeout=60)
    _no_gnuplot_error(proc)
    assert os.path.getsize(out) > 1000


# =========================================================================== #
# the marking: matplotlib
# =========================================================================== #
def _figure(state):
    from plotspe.core import mpl_backend
    return mpl_backend._build_figure(driver.build_plot_series(state))


def test_matplotlib_marks_the_same_ranges(flat):
    """The same ranges as gnuplot, shaded (axvspan) behind the curves and
    labelled; the x autoscale stays the data's."""
    spec = driver.build_plot_series(_state([flat]))
    assert spec["eff_marks"] == [[(7.0, 97.0), (1997.0, 2997.0)]]
    assert spec["eff_mark_label"] == "ε extrapolated"
    fig = _figure(_state([flat]))
    ax = fig.axes[0]
    shades = [p for p in ax.patches if p.get_alpha() == pytest.approx(0.12)]
    assert len(shades) == 2
    fig.canvas.draw()
    lo, hi = (ax.transData.transform((x, 1.0))[0] for x in (7.0, 97.0))
    box = shades[0].get_window_extent()
    assert (box.x0, box.x1) == (pytest.approx(lo, abs=0.5), pytest.approx(hi, abs=0.5))
    assert ax.get_xlim()[1] < 3200                  # autoscale: the data's
    labels = [t for t in ax.texts if t.get_text() == "ε extrapolated"]
    assert len(labels) == 2 and all(t.get_rotation() == 90 for t in labels)
    for mode in ("raw", "hide"):
        ax = _figure(_state([flat], eff_outside=mode)).axes[0]
        assert not [t for t in ax.texts if t.get_text() == "ε extrapolated"]


def test_matplotlib_multiple_marks_each_subplot(flat, tmp_path):
    other = _write(str(tmp_path / "other.spe"), [1000] * 100, (50.0, 1.0, 0.0))
    state = _state([flat, other], plotway="Multiple plots energy")
    assert driver.build_plot_series(state)["eff_marks"] == [
        [(7.0, 97.0), (1997.0, 2997.0)], [(49.5, 99.5)]]
    fig = _figure(state)
    counts = [len([t for t in ax.texts if t.get_text() == "ε extrapolated"])
              for ax in fig.axes]
    assert counts == [2, 1]


# =========================================================================== #
# status bar and console
# =========================================================================== #
def test_the_status_note_names_spectra_and_ranges(flat, peak):
    note = driver.eff_outside_note(_state([flat, peak]))
    assert note.key == "msg.core.eff_outside_note"
    text = i18n.shown(note)
    assert "flat.spe: ε extrapolated at E < 100 keV, E > 2000 keV" in text
    assert "flat.spe: 1 channel without a usable ε not drawn" in text
    assert "peak.spe: ε extrapolated at E < 100 keV" in text
    assert "Effizienzkurve außerhalb ihres Bereichs" in note.text("de")
    assert driver.eff_outside_note(_state([flat], eff_outside="raw")) is None
    hidden = i18n.shown(driver.eff_outside_note(_state([flat], eff_outside="hide")))
    assert "flat.spe: 110 channels without a usable ε not drawn" in hidden


def test_the_automation_says_it_and_reads_the_setting(flat, tmp_path, capsys):
    """Auto spe-to-csv reads eff_outside from the settings like every
    export of the automation, and says where ε is extrapolated."""
    automation.run_mode(_state([flat]), "Auto spe-to-csv")
    assert "ε extrapolated at E < 100 keV, E > 2000 keV" in capsys.readouterr().out
    lines = _lines(str(tmp_path / "flat.csv"))
    assert lines[2 + 5].split() == ["5", "52.0", "1000", "10400.0"]
    os.remove(str(tmp_path / "flat.csv"))
    automation.run_mode(_state([flat], eff_outside="hide"), "Auto spe-to-csv")
    assert _lines(str(tmp_path / "flat.csv"))[2 + 5].split()[3] == "nan"
    os.remove(str(tmp_path / "flat.csv"))
    capsys.readouterr()
    automation.run_mode(_state([flat], eff_outside="raw"), "Auto spe-to-csv")
    assert "ε extrapolated" not in capsys.readouterr().out
    assert _lines(str(tmp_path / "flat.csv"))[2 + 5].split()[3] == "1000.0"


# =========================================================================== #
# CSV
# =========================================================================== #
def _lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def test_csv_marks_and_divides(flat, tmp_path):
    driver.csv_export(_state([flat], divliv_var=True))
    lines = _lines(str(tmp_path / "flat.csv"))
    assert lines[0].endswith(
        ", efficiency extrapolated for E < 100 keV (channels 1-9) and "
        "E > 2000 keV (channels 200-299), curve valid 100 ... 2000 keV, no "
        "usable efficiency (corrected counts nan): channels 0")
    assert lines[1].startswith("#Channel Energy Counts")
    assert lines[2].split() == ["0", "2.0", "1000", "nan", "nan"]
    assert lines[3].split() == ["1", "12.0", "1000", "2400.0", "24.0"]
    assert lines[2 + 250].split()[3] == str(round(1000 / _eps(2502.0), 4))


def test_csv_raw_is_byte_identical_to_the_rule_before(flat, tmp_path):
    """"raw": the CSV the export wrote before A062 — the core writer with
    the divisors of before (no extrapolation, no note)."""
    other = tmp_path / "old"
    other.mkdir()
    old = str(other / "flat.spe")
    shutil.copyfile(flat, old)
    driver.csv_export(_state([flat], eff_outside="raw"))
    before = [driver._usable_curve_value(v)
              for v in efficiency_vector(CURVE, FLAT_CAL, 300, fallback=None)]
    export.csv_export_files([old], [before], False, calibrations=[FLAT_CAL])
    with open(str(tmp_path / "flat.csv"), "rb") as a, \
            open(str(other / "flat.csv"), "rb") as b:
        assert a.read() == b.read().replace(old.encode("utf-8"),
                                            flat.encode("utf-8"))


# =========================================================================== #
# xlsx: the formulas compute the program's rule
# =========================================================================== #
def _workbook(state):
    openpyxl = pytest.importorskip("openpyxl")
    from tests.xlsx_eval import Evaluator
    path, = driver.make_xlsx(state)
    return Evaluator(openpyxl.load_workbook(path))


def _set(ev, name, value):
    from tests.xlsx_eval import Evaluator
    sheet, addr = ev.names[name].split("!")
    ev.wb[sheet][addr.replace("$", "")].value = value
    return Evaluator(ev.wb)


def _program(state, path):
    return driver.efficiency_divisors(state, [path])[0]


def _cells(divisors):
    """The program's divisors as the workbook shows them: EMPTY -> "",
    None (raw) -> 1."""
    return ["" if E.is_empty(v) else (1.0 if v is None else v) for v in divisors]


def _approx(values):
    return [v if v == "" else pytest.approx(v, rel=1e-12) for v in values]


@pytest.mark.parametrize("mode", ["extrapolate", "hide"])
def test_xlsx_formulas_compute_the_programs_rule(flat, mode):
    state = _state([flat], eff_outside=mode)
    ev = _workbook(state)
    n = 300

    def col(c, e=ev):
        return e.column("Spectrum", c, 2, n + 1)
    assert ev.name("EffOutside") == mode
    assert (ev.name("Eff_XMin"), ev.name("Eff_XMax")) == pytest.approx(
        E.plausible_bounds(CURVE), rel=1e-12)
    expected = _cells(_program(state, flat))
    assert col("D") == _approx(expected)
    assert col("E") == _approx(["" if v == "" else 1000 / v for v in expected])
    assert all(g == "" for g, e in zip(col("G"), col("E")) if e == "")
    kinds = E.channel_efficiencies(CURVE, FLAT_CAL, n, mode)[1]
    assert col("I") == [{"inside": "", "extrapolated": "extrapolated",
                         "empty": "empty"}[k] for k in kinds]
    # the rule switched in Excel: the program's other rules, cell by cell
    for other in E.OUTSIDE_MODES:
        got = col("D", _set(ev, "EffOutside", other))
        assert got == _approx(_cells(_program(_state([flat], eff_outside=other),
                                              flat)))
    # the bound is an input: ε above 0.4 is empty (ch 0, ch 1 = 12 keV)
    ev3 = _set(_set(ev, "EffOutside", "extrapolate"), "Eff_XMax", 0.4)
    assert ev3.column("Spectrum", "D", 2, 4) == ["", "", pytest.approx(
        _eps(22.0), rel=1e-12)]


def test_xlsx_raw_is_the_workbook_before(flat):
    """"raw": no rule cells, column D the formula of before A062."""
    ev = _workbook(_state([flat], eff_outside="raw"))
    ws = ev.wb["Spectrum"]
    eff = xlsx_export.XlsxEfficiency("curve", 1.0, CURVE.coeffs, 100.0, 2000.0)
    assert ws["D2"].value == "=" + xlsx_export.efficiency_formula("B2", eff)
    assert ws["E2"].value == "=C2/D2" and ws["I1"].value is None
    assert "EffOutside" not in ev.names
    assert ev.column("Spectrum", "D", 2, 301) == _approx(
        _cells(_program(_state([flat], eff_outside="raw"), flat)))


def test_the_roi_efficiency_stays_at_the_centroid(peak):
    """Not part of A062: ε of a ROI (at its centroid) keeps its formula."""
    from plotspe.gui_modern.state import user_roi_key
    state = _state([peak])
    state.user_rois = {user_roi_key(peak): [[180, 220]]}
    ev = _workbook(state)
    formula = ev.wb["ROIs"]["L2"].value
    assert "EffOutside" not in formula and "Eff_Emin" in formula


# =========================================================================== #
# the dialog
# =========================================================================== #
@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_the_efficiency_dialog_sets_the_rule(qapp, flat):
    """Next to the curve preview: "Outside the range" with the three rules;
    a choice takes effect at once (stored, the window refreshes)."""
    from plotspe.gui_modern.calibration_ui import EfficiencyDialog
    state = _state([flat], eff_outside="raw")
    applied = []
    dlg = EfficiencyDialog(state, on_applied=lambda: applied.append(1))
    combo = dlg.outside_combo
    assert [combo.itemData(i) for i in range(combo.count())] == [
        "extrapolate", "raw", "hide"]
    assert combo.currentData() == "raw"
    assert ("between 1/10 of the curve's smallest ε in its range and 100 "
            "times its largest" in combo.toolTip())
    combo.setCurrentIndex(combo.findData("hide"))
    assert state.get("eff_outside") == "hide" and applied == [1]
    assert "do not show" in dlg.status.text()


def test_the_preview_of_multiple_marks_the_union_of_all_subplots():
    """The preview draws Multiple as one plot: its marking is the union of
    the ranges of every subplot."""
    from plotspe.core import mpl_backend
    marks = [[(1.0, 5.0)], [(4.0, 8.0), (10.0, 12.0)], []]
    assert mpl_backend._one_axes_marks(marks) == [[(1.0, 8.0), (10.0, 12.0)]]
    assert mpl_backend._one_axes_marks(None) == []


# =========================================================================== #
# the bound relative to the curve: a curve falling towards small energies
# =========================================================================== #
#: a log-log cubic as usual for HPGe below its maximum, valid 120 … 1400 keV
#: (ε 0.0138 … 0.0388): extrapolated it falls to ε(0.75 keV) = 1.86e-6
FALLING = EffCurve(coeffs=(-12.0, 4.0, -0.55, 0.02), covariance=(), chi2=0.0,
                   ndf=0, e_min_kev=120.0, e_max_kev=1400.0)
FALLING_CAL = (-1.5, 0.75, 2e-6)


def _falling_counts():
    out = []
    for ch in range(2400):
        e = _energy(FALLING_CAL, ch)
        out.append(int(200 + 5000 * math.exp(-0.5 * ((e - 121.0) / 1.0) ** 2)
                       + 3000 * math.exp(-0.5 * ((e - 661.6) / 1.2) ** 2)))
    return out


def test_a_curve_falling_at_small_energies_keeps_the_plot_in_scale(tmp_path):
    """A falling curve extrapolated towards 0 keV: with an absolute 1e-6 a
    background channel of 200 counts near 0 keV came out at 1e8 — a thousand
    times the highest real peak, the y autoscale and a ROI near 0 keV
    (2e8) were all ruled by it. With the bound relative to the curve no
    channel comes out above twice the highest corrected value inside the
    range; the channels near 0 keV are empty. The preset "daniele" keeps its
    extrapolation down to 0.15 keV."""
    path = _write(str(tmp_path / "falling.spe"), _falling_counts(), FALLING_CAL,
                  rois=[(0, 20), (150, 175)])
    state = _state([path], curve=FALLING)
    y = _col(state)
    divisors = driver.efficiency_divisors(state, [path])[0]
    inside = [v for v, d in zip(y, E.channel_efficiencies(
        FALLING, FALLING_CAL, 2400, "extrapolate")[1]) if d == E.INSIDE]
    drawn = [v for v in y if not math.isnan(v)]
    assert max(drawn) <= 2 * max(inside)
    assert E.channel_efficiency(FALLING, 0.75, "extrapolate") == (E.EMPTY, E.NO_VALUE)
    assert E.channel_efficiency(FALLING, 10.0, "extrapolate")[1] == E.EXTRAPOLATED
    assert E.is_empty(divisors[5])                       # 2.25 keV
    report = driver.roi_raw(state)
    near_zero = float(report["calculated_string"].split("(0 20)= ")[1].split(";")[0])
    assert near_zero < 2 * max(inside) * 21
    from plotspe.core import efficiency_presets
    daniele = efficiency_presets.get("daniele").curve()
    assert E.channel_efficiency(daniele, 0.15, "extrapolate")[1] == E.EXTRAPOLATED


# =========================================================================== #
# Add/Subtract and the ROI report say what went in as 0
# =========================================================================== #
def test_add_and_subtract_say_how_many_channels_went_in_as_zero(flat, tmp_path,
                                                                 capsys,
                                                                 monkeypatch):
    """ch 0 of the flat spectrum (2 keV, ε 2.5 implausible) has 1000 counts
    and no usable ε: Add and Subtract count it 0 — and say so, per
    spectrum; "hide": the 110 channels outside; "raw": nothing."""
    monkeypatch.chdir(tmp_path)                 # the results are written here
    flat = _write(flat, [1000] * 300, FLAT_CAL, rois=[(10, 20)])
    other = _write(str(tmp_path / "other.spe"), [1000] * 300, FLAT_CAL,
                   rois=[(10, 20)])
    for fn in (driver.add_spectra, driver.subtract_spectra):
        notes = []
        assert fn(_state([flat, other]), notes=notes) is not None
        assert [i18n.shown(n) for n in notes] == [
            "flat.spe: 1 channel with counts outside the efficiency curve went in as 0",
            "other.spe: 1 channel with counts outside the efficiency curve went in as 0"]
        assert notes[0].text("de") == (
            "flat.spe: 1 Kanal mit Counts außerhalb der Effizienzkurve ging mit 0 ein")
        notes = []
        fn(_state([flat, other], eff_outside="hide"), notes=notes)
        assert "flat.spe: 110 channels with counts" in i18n.shown(notes[0])
        notes = []
        fn(_state([flat, other], eff_outside="raw"), notes=notes)
        assert notes == []
    capsys.readouterr()
    automation.run_mode(_state([flat, other]), "Auto add")
    assert ("Auto add: flat.spe: 1 channel with counts outside the efficiency "
            "curve went in as 0" in capsys.readouterr().out)
    automation.run_mode(_state([flat, other]), "Auto subtract (neg. allowed)")
    assert "Auto subtract: other.spe: 1 channel" in capsys.readouterr().out


def test_the_roi_report_names_rois_with_empty_channels(tmp_path, capsys,
                                                       monkeypatch):
    """A ROI with channels without a usable ε says how many (they add 0 to
    its corrected sum), one wholly outside the curve says that instead of a
    silent 0 — in the report (window: eff_notes; file: "Notes:") and on the
    console of the automation. "raw": no notes, the file as before."""
    monkeypatch.chdir(tmp_path)                 # the reports are written here
    path = _write(str(tmp_path / "rois.spe"), [1000] * 300, FLAT_CAL,
                  rois=[(0, 5), (50, 60), (250, 260)])
    report = driver.roi_raw(_state([path]))
    assert [i18n.shown(n) for n in report["eff_notes"]] == [
        "rois: ROI (0 5) contains 1 channel without a usable ε, counted 0"]
    hidden = driver.roi_raw(_state([path], eff_outside="hide"))
    assert [i18n.shown(n) for n in hidden["eff_notes"]] == [
        "rois: ROI (0 5) lies wholly outside the efficiency curve: no "
        "corrected value (0)",
        "rois: ROI (250 260) lies wholly outside the efficiency curve: no "
        "corrected value (0)"]
    assert "ROI (0 5) enthält 1 leeren Kanal" in report["eff_notes"][0].text("de")
    driver.write_roi_report_file(hidden)
    with open(hidden["output_name"], encoding="utf-8") as f:
        text = f.read()
    assert text.endswith("\n\nNotes:\nrois: ROI (0 5) lies wholly outside the "
                         "efficiency curve: no corrected value (0)\nrois: "
                         "ROI (250 260) lies wholly outside the efficiency "
                         "curve: no corrected value (0)")
    capsys.readouterr()
    automation.run_mode(_state([path], eff_outside="hide"), "Auto ROI count")
    assert "Auto ROI count: rois: ROI (250 260) lies wholly" in capsys.readouterr().out
    raw = driver.roi_raw(_state([path], eff_outside="raw"))
    assert raw["eff_notes"] == []
    driver.write_roi_report_file(raw)
    with open(raw["output_name"], encoding="utf-8") as f:
        assert "Notes:" not in f.read()


# =========================================================================== #
# small things: the singular, the label in the preview
# =========================================================================== #
def test_one_empty_channel_is_named_in_the_singular(flat):
    note = driver.eff_outside_note(_state([flat]))
    assert "flat.spe: 1 channel without a usable ε not drawn" in i18n.shown(note)
    assert "1 channels" not in i18n.shown(note)
    i18n.set_language("de")
    try:
        text = i18n.shown(driver.eff_outside_note(_state([flat])))
    finally:
        i18n.set_language("en")
    assert "flat.spe: 1 Kanal ohne verwendbares ε nicht gezeichnet" in text


def test_the_label_in_the_gnuplot_preview_is_readable(flat, tmp_path):
    """The preview (1800 px, its text at 20 pt) draws the label at 16 pt;
    plot files and the window keep the small 8 pt beside their own text."""
    state = _state([flat])
    preview = plotting._preview_commands(state, "d.csv", str(tmp_path / "p.png"))
    labels = [c for c in preview if c.startswith("set label 86")]
    assert labels and all(c.endswith('font ",16"') for c in labels)
    files = [c for c in driver.build_gp_commands(state, "d.csv")
             if c.startswith("set label 86")]
    assert files and all(c.endswith('font ",8"') for c in files)
