"""Decay correction of a peak area (A008): ``plotspe.core.decay``.

Expected values are derived in the comments and computed here with
``math`` directly — never through the functions under test — so a wrong
formula in ``decay.py`` cannot hide behind itself. The uncertainties are
checked against central difference quotients of the rate."""
import math
from datetime import datetime, timedelta

import pytest

from plotspe.core import decay
from plotspe.core.decay import DecayError, Quantity

# --------------------------------------------------------------------------- #
# the worked example (example values, not evaluated data): a "Tc-99m" with
# T1/2 = 6.0 h, p = 0.89, t_r = 3600 s, t_l = 3500 s, N = 1e5
# --------------------------------------------------------------------------- #
# T1/2 = 6.0 h = 6.0 * 3600 s = 21600 s
# lambda = ln 2 / T = 0.693147 / 21600 = 3.20901e-5 1/s
# x = lambda * t_r = 3.20901e-5 * 3600 = 0.115525
# F = x / (1 - e^-x) = 0.115525 / 0.109101 = 1.058874
#     (series 1 + x/2 + x^2/12 = 1 + 0.057762 + 0.001112 = 1.058874)
# R(t0)  = N / t_l * F = 100000 / 3500 * 1.058874 = 28.5714 * 1.058874 = 30.2535 1/s
# R(end) = R(t0) * e^-x = 30.2535 * 0.890899 = 26.9528 1/s
# R(t0 + T1/2) = R(t0) / 2 = 15.1268 1/s
# R(t0 - 2 h)  = R(t0) * e^(lambda * 7200) = 30.2535 * 1.25992 = 38.1171 1/s
TC_T = 6.0 * 3600.0
TC_SIGMA = 0.0010 * 3600.0
N, T_L, T_R = 100000.0, 3500.0, 3600.0
LAM = math.log(2.0) / TC_T
X = LAM * T_R
F = X / (1.0 - math.exp(-X))
R0 = N / T_L * F


def test_worked_example_by_hand():
    assert TC_T == pytest.approx(21600.0)
    assert LAM == pytest.approx(3.20901e-5, rel=1e-5)
    assert F == pytest.approx(1.058874, rel=1e-6)
    assert R0 == pytest.approx(30.2535, rel=1e-5)
    assert decay.half_life_seconds(6.0, "h", 0.0010) == pytest.approx((TC_T, TC_SIGMA))
    assert decay.decay_constant(TC_T) == pytest.approx(LAM, rel=1e-14)
    assert decay.measurement_factor(LAM, T_R) == pytest.approx(F, rel=1e-12)
    start = decay.rate_at(N, None, T_L, T_R, TC_T)
    end = decay.rate_at(N, None, T_L, T_R, TC_T, dt=T_R)
    half = decay.rate_at(N, None, T_L, T_R, TC_T, dt=TC_T)
    assert start.value == pytest.approx(R0, rel=1e-12)
    assert start.value == pytest.approx(30.2535, rel=1e-5)
    assert end.value == pytest.approx(R0 * math.exp(-X), rel=1e-12)
    assert end.value == pytest.approx(26.9528, rel=1e-5)
    assert half.value == pytest.approx(R0 / 2.0, rel=1e-12)
    assert start.sigma is None


def test_back_to_a_time_before_the_measurement():
    """Two hours before the start the rate is higher by e^(lambda*7200)."""
    before = decay.rate_at(N, None, T_L, T_R, TC_T, dt=-7200.0)
    assert before.value == pytest.approx(R0 * math.exp(LAM * 7200.0), rel=1e-12)
    assert before.value == pytest.approx(38.1171, rel=1e-5)
    assert before.value > R0


def test_decay_correct_gives_start_end_target_and_activities():
    eps, p = 0.02, 0.89
    res = decay.decay_correct(N, math.sqrt(N), T_L, T_R, TC_T, TC_SIGMA,
                              target_offset_s=TC_T, efficiency=eps,
                              p_gamma=p, p_gamma_sigma=0.002)
    assert res.factor == pytest.approx(F, rel=1e-12)
    assert res.rate_start.value == pytest.approx(R0, rel=1e-12)
    assert res.rate_end.value == pytest.approx(R0 * math.exp(-X), rel=1e-12)
    assert res.rate_target.value == pytest.approx(R0 / 2, rel=1e-12)
    # A = R / (eps p) = 30.2535 / (0.02 * 0.89) = 1699.64 Bq
    assert res.activity_start.value == pytest.approx(R0 / (eps * p), rel=1e-12)
    assert res.activity_start.value == pytest.approx(1699.64, rel=1e-5)
    assert res.activity_target.value == pytest.approx(R0 / 2 / (eps * p), rel=1e-12)
    # sigma_A/A = sqrt((sigma_R/R)^2 + (sigma_p/p)^2) (eps without sigma)
    rel_r = res.rate_start.sigma / res.rate_start.value
    assert res.activity_start.sigma / res.activity_start.value == pytest.approx(
        math.sqrt(rel_r ** 2 + (0.002 / 0.89) ** 2), rel=1e-12)
    assert res.activity_note is None


def test_a_timestamp_given_as_end_gives_the_same_numbers():
    """Stamp = end of the measurement: the start is stamp - t_r, so every
    number equals the run with the corresponding start."""
    begin = datetime(2024, 11, 20, 10, 13, 1)
    end = begin + timedelta(seconds=T_R)
    assert decay.start_from_stamp(end, T_R, stamp_is_end=True) == begin
    assert decay.start_from_stamp(begin, T_R) == begin
    target = datetime(2024, 11, 21, 8, 0, 0)
    spe = _spe("11/20/2024 10:13:01")
    a = decay.spectrum_times(spe, stamp=begin)
    b = decay.spectrum_times(spe, stamp=end, stamp_is_end=True)
    assert a.start == b.start == begin and a.end == b.end == end
    ra = decay.decay_correct(N, 316.0, T_L, T_R, TC_T, TC_SIGMA,
                             decay.seconds_between(a.start, target))
    rb = decay.decay_correct(N, 316.0, T_L, T_R, TC_T, TC_SIGMA,
                             decay.seconds_between(b.start, target))
    assert ra == rb
    # offset by hand: 2024-11-21 08:00:00 - 2024-11-20 10:13:01 = 78419 s
    assert decay.seconds_between(begin, target) == 78419.0


# --------------------------------------------------------------------------- #
# limits
# --------------------------------------------------------------------------- #
def test_long_lived_limit_gives_n_over_tl():
    """lambda*t_r -> 0: R(t0) -> N/t_l. With x = 1e-12 the true deviation is
    x/2 = 5e-13; the naive 1 - exp(-x) would be off by ~1e-4 (cancellation)."""
    t_half = math.log(2.0) * T_R / 1e-12            # x = 1e-12
    r = decay.rate_at(N, None, T_L, T_R, t_half)
    assert abs(r.value / (N / T_L) - 1.0) < 1e-9
    assert decay.measurement_factor(0.0, T_R) == 1.0
    # an absurdly long half-life still works
    r = decay.rate_at(N, None, T_L, T_R, 1e300)
    assert r.value == N / T_L


def test_cs137_factor_is_exact_against_the_series():
    """A long half-life (30.0 a, as Cs-137): x = ln2 * 3600 / (30.0 * 365.2422 * 86400)
    = 2.6358e-6. F - 1 = x/2 + x^2/12 = 1.3179e-6 — the rate is N/t_l to
    1.3e-6 (the decay during one hour is real, not a rounding error) and the
    factor matches the series to 1e-12."""
    t_half = 30.0 * 365.2422 * 86400.0
    x = math.log(2.0) * T_R / t_half
    assert x == pytest.approx(2.6358e-6, rel=1e-4)
    r = decay.rate_at(N, None, T_L, T_R, t_half)
    assert r.value / (N / T_L) - 1.0 == pytest.approx(x / 2 + x * x / 12, rel=1e-6)
    assert decay.measurement_factor(math.log(2.0) / t_half, T_R) == pytest.approx(
        1.0 + x / 2 + x * x / 12, abs=1e-15)
    assert abs(r.value / (N / T_L) - 1.0) < 2e-6


def test_very_short_lived_stays_finite_and_correct():
    """T1/2 = 1 s, t_r = 3600 s: x = 2495.3, F = x / (1 - e^-x) = x."""
    x = math.log(2.0) * T_R
    r0 = decay.rate_at(N, math.sqrt(N), T_L, T_R, 1.0, 0.001)
    assert r0.value == pytest.approx(N / T_L * x, rel=1e-12)
    assert math.isfinite(r0.sigma)
    end = decay.rate_at(N, math.sqrt(N), T_L, T_R, 1.0, 0.001, dt=T_R)
    assert end.value == 0.0 and math.isfinite(end.sigma)      # e^-2495 underflows
    with pytest.raises(DecayError, match="too far before"):
        decay.rate_at(N, None, T_L, T_R, 1.0, dt=-3600.0)     # e^+2495: no inf


# --------------------------------------------------------------------------- #
# uncertainties against difference quotients
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("t_half, dt", [
    (TC_T, 0.0), (TC_T, T_R), (TC_T, 30000.0), (TC_T, -7200.0),
    (600.0, 1200.0), (30.0 * 365.2422 * 86400.0, 86400.0 * 365)])
def test_sigma_matches_numerical_derivatives(t_half, dt):
    sigma_n, sigma_t = 316.0, t_half * 1e-3

    def rate(n, t):
        return decay.rate_at(n, None, T_L, T_R, t, dt=dt).value

    h_n, h_t = 1e-3 * N, 1e-6 * t_half
    dr_dn = (rate(N + h_n, t_half) - rate(N - h_n, t_half)) / (2 * h_n)
    dr_dt = (rate(N, t_half + h_t) - rate(N, t_half - h_t)) / (2 * h_t)
    numeric = math.sqrt((dr_dn * sigma_n) ** 2 + (dr_dt * sigma_t) ** 2)
    got = decay.rate_at(N, sigma_n, T_L, T_R, t_half, sigma_t, dt=dt)
    assert got.sigma == pytest.approx(numeric, rel=1e-5)
    # d ln R / d lambda by hand: 1/lam - t_r e^-x / (1 - e^-x) - dt
    lam = math.log(2.0) / t_half
    x = lam * T_R
    by_hand = 1 / lam - T_R * math.exp(-x) / (1 - math.exp(-x)) - dt
    assert decay.dln_rate_dlambda(lam, T_R, dt) == pytest.approx(by_hand, rel=1e-6)


def test_sigma_terms_separately():
    only_n = decay.rate_at(N, 316.0, T_L, T_R, TC_T)
    assert only_n.sigma == pytest.approx(R0 * 316.0 / N, rel=1e-12)
    only_t = decay.rate_at(N, None, T_L, T_R, TC_T, TC_SIGMA, dt=TC_T)
    lam = LAM
    dln = 1 / lam - T_R * math.exp(-X) / (1 - math.exp(-X)) - TC_T
    assert only_t.sigma == pytest.approx(abs(R0 / 2 * dln * lam * TC_SIGMA / TC_T),
                                         rel=1e-9)
    # a net area of 0 still has a rate uncertainty (absolute form)
    zero = decay.rate_at(0.0, 10.0, T_L, T_R, TC_T, TC_SIGMA)
    assert zero.value == 0.0 and zero.sigma == pytest.approx(10.0 / T_L * F, rel=1e-12)


def test_activity_sigma_adds_efficiency_and_emission_terms():
    rate = Quantity(10.0, 0.1)
    a = decay.activity(rate, 0.05, 0.001, 0.5, 0.01)
    assert a.value == pytest.approx(400.0)
    assert a.sigma == pytest.approx(400.0 * math.sqrt(0.01 ** 2 + 0.02 ** 2 + 0.02 ** 2))
    assert decay.activity(Quantity(10.0), 0.05, None, 0.5, None).sigma is None


# --------------------------------------------------------------------------- #
# invalid input: clear errors, never inf/nan
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("kwargs, match", [
    (dict(half_life_s=0.0), "half-life must be positive"),
    (dict(half_life_s=-5.0), "half-life must be positive"),
    (dict(half_life_s=float("inf")), "finite"),
    (dict(live_time=0.0), "live time must be positive"),
    (dict(real_time=-1.0), "real time must be positive"),
    (dict(net=float("nan")), "net area"),
    (dict(net_sigma=-1.0), "must not be negative"),
])
def test_invalid_input_raises_a_clear_error(kwargs, match):
    args = dict(net=N, net_sigma=None, live_time=T_L, real_time=T_R,
                half_life_s=TC_T)
    args.update(kwargs)
    with pytest.raises(DecayError, match=match):
        decay.rate_at(**args)


@pytest.mark.parametrize("net, eps, p, match", [
    (-5.0, 0.1, 0.5, "count rate is negative"),
    (100.0, 0.0, 0.5, "efficiency must be positive"),
    (100.0, 0.1, -0.5, "emission probability must be positive"),
    (100.0, None, 0.5, "efficiency is not known"),
])
def test_activity_needs_positive_net_efficiency_and_emission(net, eps, p, match):
    rate = decay.rate_at(net, None, T_L, T_R, TC_T)
    with pytest.raises(DecayError, match=match):
        decay.activity(rate, eps, None, p)
    res = decay.decay_correct(net, None, T_L, T_R, TC_T, efficiency=eps, p_gamma=p)
    assert res.activity_start is None and res.activity_note
    assert all(math.isfinite(r.value) for r in (res.rate_start, res.rate_end,
                                                 res.rate_target))


@pytest.mark.parametrize("net", [0.0, -5.0])
def test_a_net_area_not_positive_gives_no_activity_with_that_reason(net):
    """The NET AREA is checked (once) — not the rate."""
    res = decay.decay_correct(net, None, T_L, T_R, TC_T, efficiency=0.1, p_gamma=0.5)
    assert (res.activity_start, res.activity_end, res.activity_target) == (None,) * 3
    assert res.activity_note == "the net area is not positive — no activity"
    # a rate of 0 itself is no error for activity(): 0 Bq
    assert decay.activity(Quantity(0.0, 0.1), 0.1, None, 0.5).value == 0.0


# --------------------------------------------------------------------------- #
# start, end and target are independent of each other
# --------------------------------------------------------------------------- #
def test_target_long_after_keeps_the_activities_at_start_and_end():
    """Tc-99m measured 2024, target two years later ("Now"): lambda*dt =
    3.2090e-5 * 63115200 = 2025 -> the target rate decays to 0 (below
    1e-300). Start and end keep their activities R/(eps p) by hand:
    30.2535/(0.05*0.89) = 679.86 Bq, 26.9528/(0.05*0.89) = 605.68 Bq."""
    two_years = 2 * 365.25 * 86400.0
    res = decay.decay_correct(N, math.sqrt(N), T_L, T_R, TC_T, TC_SIGMA,
                              target_offset_s=two_years, efficiency=0.05,
                              p_gamma=0.89)
    assert res.activity_note is None
    assert res.activity_start.value == pytest.approx(R0 / (0.05 * 0.89), rel=1e-12)
    assert res.activity_start.value == pytest.approx(679.86, rel=1e-5)
    assert res.activity_end.value == pytest.approx(
        R0 * math.exp(-X) / (0.05 * 0.89), rel=1e-12)
    assert res.rate_target.value == 0.0 and res.activity_target.value == 0.0
    assert res.notes[:2] == (None, None) and "decayed away" in res.notes[2]


def test_very_short_lived_keeps_the_activity_at_the_start():
    """T1/2 = 1 s, t_r = 3600 s: the END rate decays to 0 — the start
    activity N/t_l * x / (eps p) stays."""
    x = math.log(2.0) * T_R
    res = decay.decay_correct(N, None, T_L, T_R, 1.0, efficiency=0.05, p_gamma=0.5)
    assert res.activity_start.value == pytest.approx(N / T_L * x / 0.025, rel=1e-12)
    assert res.activity_end.value == 0.0 and "decayed away" in res.notes[1]
    assert res.notes[0] is None


def test_target_far_before_touches_only_the_target():
    """T1/2 = 1 s, target one hour before the start: exponent 2495 >
    700 -> the target has no value, start and end stay."""
    res = decay.decay_correct(N, None, T_L, T_R, 1.0, target_offset_s=-3600.0,
                              efficiency=0.05, p_gamma=0.5)
    assert res.rate_target is None and res.activity_target is None
    assert "too far before" in res.notes[2]
    assert res.rate_start.value > 0 and res.activity_start.value > 0
    # the limit is the Excel workbook's: exponent 700 still, 700.1 no longer
    lam = math.log(2.0) / TC_T
    ok = decay.rate_at(N, None, T_L, T_R, TC_T, dt=-700.0 / lam * (1 - 1e-9))
    assert math.isfinite(ok.value)
    with pytest.raises(DecayError, match="too far before"):
        decay.rate_at(N, None, T_L, T_R, TC_T, dt=-700.1 / lam)


def test_no_minus_zero_for_a_negative_net_long_after():
    r = decay.rate_at(-50.0, None, T_L, T_R, TC_T, dt=2 * 365.25 * 86400.0)
    assert r.value == 0.0 and math.copysign(1.0, r.value) == 1.0


def test_unknown_efficiency_only_rates():
    res = decay.decay_correct(N, None, T_L, T_R, TC_T, efficiency=None, p_gamma=0.89)
    assert res.activity_start is None and res.activity_target is None
    assert "efficiency unknown" in res.activity_note
    assert res.rate_start.value == pytest.approx(R0, rel=1e-12)


# --------------------------------------------------------------------------- #
# units
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("unit, seconds", [
    ("s", 1.0), ("min", 60.0), ("h", 3600.0), ("d", 86400.0),
    ("a", 365.2422 * 86400.0)])
def test_units(unit, seconds):
    assert decay.half_life_seconds(2.5, unit, 0.5) == pytest.approx(
        (2.5 * seconds, 0.5 * seconds), rel=1e-15)


def test_one_year_is_365_2422_days():
    assert decay.UNIT_SECONDS["a"] == pytest.approx(31556926.08, rel=1e-15)


@pytest.mark.parametrize("value, unit, sigma", [
    (1.0, "y", None), (1.0, "H", None), (0.0, "h", None), ("x", "h", None),
    (1.0, "h", -0.1)])
def test_bad_half_lives(value, unit, sigma):
    with pytest.raises(DecayError):
        decay.half_life_seconds(value, unit, sigma)


# --------------------------------------------------------------------------- #
# timestamps
# --------------------------------------------------------------------------- #
def _spe(date, times="3500 3600"):
    """The parts of a parse_file result spectrum_times reads."""
    header = ["$SPEC_ID:", "x", "$DATE_MEA:", date, "$MEAS_TIM:", times]
    return ["p", "x", times, "0 7", 0, [], None, [], [], [], header, []]


def test_date_mea_parses_maestro_format():
    assert decay.parse_date_mea("11/20/2024 10:13:01") == datetime(2024, 11, 20, 10, 13, 1)
    assert decay.parse_date_mea(" 08/19/2016 13:27 ") == datetime(2016, 8, 19, 13, 27)


@pytest.mark.parametrize("text", [
    "", "   ", None, "2024-11-20 10:13:01", "13/20/2024 10:13:01",
    "02/30/2024 10:00:00", "11/20/2024 25:00:00", "kaputt", "11/20/2024 10:13:01 PM"])
def test_broken_date_mea_raises(text):
    with pytest.raises(DecayError):
        decay.parse_date_mea(text)


def test_spectrum_times_from_metadata_and_user():
    spe = _spe("11/20/2024 10:13:01", "7200 7231")
    t = decay.spectrum_times(spe)
    assert (t.start, t.live_time, t.real_time, t.source) == (
        datetime(2024, 11, 20, 10, 13, 1), 7200.0, 7231.0, "metadata")
    assert t.end == datetime(2024, 11, 20, 12, 13, 32)
    user = decay.spectrum_times(spe, stamp=datetime(2025, 1, 1, 12, 0, 0))
    assert user.source == "user" and user.start == datetime(2025, 1, 1, 12, 0, 0)


def test_spectrum_without_date_needs_user_input():
    """A .chn with an unreadable date has an empty $DATE_MEA line."""
    t = decay.spectrum_times(_spe(""))
    assert t.start is None and t.end is None and "enter the timestamp" in t.problem
    with pytest.raises(DecayError, match="MEAS_TIM"):
        decay.spectrum_times(_spe("11/20/2024 10:13:01", times="kaputt"))


def test_timestamp_round_trip():
    when = datetime(2024, 11, 20, 10, 13, 1, 500000)
    text = decay.format_timestamp(when)
    assert text == "2024-11-20T10:13:01"
    assert decay.parse_timestamp(text) == when.replace(microsecond=0)
    assert decay.parse_timestamp("2024-11-20 10:13") == datetime(2024, 11, 20, 10, 13)
    for bad in ("", "20.11.2024", None, 5):
        with pytest.raises(DecayError):
            decay.parse_timestamp(bad)


def test_dead_time_warning_only_for_high_dead_time_and_fast_decay():
    lam_fast = math.log(2.0) / 600.0          # x = 4.2 for t_r = 3600 s
    assert decay.dead_time_warning(3000, 3600, lam_fast) is not None   # 16.7 %
    assert decay.dead_time_warning(3500, 3600, lam_fast) is None       # 2.8 %
    assert decay.dead_time_warning(3000, 3600, LAM * 1e-3) is None     # x small


def test_prefix_formatting():
    assert decay.format_with_prefix(Quantity(1709.13, 12.3), "Bq") == "1.709 kBq ± 0.012 kBq"
    assert decay.format_with_prefix(Quantity(0.5), "Bq") == "500 mBq"
    assert decay.format_with_prefix(Quantity(0.0), "Bq") == "0 Bq"


@pytest.mark.parametrize("x", [1e-6, 5e-5, 0.99e-4, 2e-4, 0.3, 50.0])
def test_g_against_a_high_precision_reference(x):
    """g(x) = 1 - x/(e^x - 1) (the decay-constant part of the
    sigma) against 40-digit Decimal arithmetic — also in the series range,
    where the -x^2/12 term is ~1e-5 of g."""
    from decimal import Decimal, getcontext
    getcontext().prec = 40
    dx = Decimal(x)
    ref = float(1 - dx / (dx.exp() - 1))
    lam = 1.0                                     # d ln R/d lambda = g(x) for dt = 0
    assert decay.dln_rate_dlambda(lam, x, 0.0) == pytest.approx(ref, rel=1e-13)


# --------------------------------------------------------------------------- #
# nothing overflows — with uncertainties, anywhere
# --------------------------------------------------------------------------- #
def test_target_200_days_before_a_tc99m_measurement_with_sigma():
    """lambda * 200 d = 3.20901e-5 * 17 280 000 = 554.5 < 700: a value with
    a finite sigma (an earlier version squared the sigma terms and raised
    OverflowError from about exponent 360 on)."""
    dt = -200 * 86400.0
    res = decay.decay_correct(N, math.sqrt(N), T_L, T_R, TC_T, TC_SIGMA,
                              target_offset_s=dt, efficiency=0.05, p_gamma=0.89,
                              p_gamma_sigma=0.002)
    assert LAM * 200 * 86400 == pytest.approx(554.5, abs=0.1)
    assert res.rate_target.value == pytest.approx(R0 * math.exp(LAM * 200 * 86400), rel=1e-11)
    assert math.isfinite(res.rate_target.sigma) and res.rate_target.sigma > 0
    # sigma by hand: R * sqrt((sigma_N/N)^2 + (sigma_T/T * (g(x) + lambda*200 d))^2)
    g = 1 - X * math.exp(-X) / (1 - math.exp(-X))
    rel = math.sqrt((math.sqrt(N) / N) ** 2
                    + (TC_SIGMA / TC_T * (g + LAM * 200 * 86400)) ** 2)
    assert res.rate_target.sigma == pytest.approx(res.rate_target.value * rel, rel=1e-9)
    assert math.isfinite(res.activity_target.value) and math.isfinite(res.activity_target.sigma)
    assert res.activity_start.value == pytest.approx(R0 / (0.05 * 0.89), rel=1e-12)
    assert res.notes == (None, None, None)


def test_custom_one_second_target_ten_minutes_before_with_sigma():
    """T1/2 = 1 s, 10 min before: exponent ln2 * 600 = 415.9."""
    res = decay.decay_correct(N, math.sqrt(N), T_L, T_R, 1.0, 0.01,
                              target_offset_s=-600.0, efficiency=0.05, p_gamma=0.5)
    x = math.log(2.0) * T_R
    r0 = N / T_L * x
    assert res.rate_target.value == pytest.approx(r0 * math.exp(math.log(2.0) * 600), rel=1e-11)
    assert all(math.isfinite(q.value) and math.isfinite(q.sigma) for q in (
        res.rate_start, res.rate_target, res.activity_start, res.activity_target))
    assert res.activity_end.value == 0.0          # the end decayed away


def test_an_infinite_activity_at_the_target_touches_only_the_target():
    """Tc-99m, eps*p = 5e-5, exponent 699: R(target) ~ 3e304
    is finite, A(target) ~ 6e308 is not — start and end stay."""
    dt = -699.0 / LAM
    res = decay.decay_correct(N, None, T_L, T_R, TC_T, target_offset_s=dt,
                              efficiency=0.001, p_gamma=0.05)
    assert math.isfinite(res.rate_target.value)
    assert res.activity_target is None and "activity cannot be represented" in res.notes[2]
    assert res.activity_start.value == pytest.approx(R0 / 5e-5, rel=1e-12)
    assert res.activity_end is not None and res.activity_note is None


def test_an_absurd_sigma_touches_only_the_times_it_spoils():
    """sigma_T = 1e305 s on T1/2 = 1 s: the sigma of the rate overflows ->
    the VALUE stays (as in the workbook), without sigma, with a sentence;
    never an exception."""
    res = decay.decay_correct(N, None, T_L, T_R, 1.0, 1e305, efficiency=0.05, p_gamma=0.5)
    x = math.log(2.0) * T_R
    assert res.rate_start.value == pytest.approx(N / T_L * x, rel=1e-12)
    assert res.rate_start.sigma is None and "uncertainty" in res.notes[0]
    assert res.activity_start.value == pytest.approx(N / T_L * x / 0.025, rel=1e-12)
    assert res.activity_start.sigma is None
    res = decay.decay_correct(N, 1e300, 1e-5, T_R, TC_T, efficiency=0.05, p_gamma=0.5)
    assert res.rate_start is None or math.isfinite(res.rate_start.sigma)


def test_efficiency_times_emission_underflowing_to_zero_is_a_sentence():
    res = decay.decay_correct(N, None, T_L, T_R, TC_T, efficiency=1e-200, p_gamma=1e-200)
    assert res.activity_start is None and "cannot be computed with" in res.activity_note
    with pytest.raises(DecayError, match="cannot be computed with"):
        decay.activity(Quantity(1.0), 1e-200, None, 1e-200)


def test_half_life_below_the_limit_and_calendar_overflow():
    with pytest.raises(DecayError, match="too short"):
        decay.rate_at(N, None, T_L, T_R, 1e-250)
    assert decay.add_seconds(datetime(1, 1, 1), -1.0) is None
    t = decay.spectrum_times(_spe("01/01/0001 00:00:30"), stamp=datetime(1, 1, 1, 0, 0, 30),
                             stamp_is_end=True)
    assert t.start is None and "calendar" in t.problem
    big = decay.spectrum_times(_spe("11/20/2024 10:13:01", times="3500 1e300"))
    assert big.end is None                              # no OverflowError


_GRID_T = [1e-200, 1e-9, 1.0, 600.0, TC_T, 30.0 * 365.2422 * 86400, 1e300]
_GRID_DT = [-1e300, -1e12, -1e7, -86400.0 * 200, -600.0, 0.0, T_R, 1e7, 1e12, 1e300]


@pytest.mark.parametrize("t_half", _GRID_T)
@pytest.mark.parametrize("net, net_sigma", [(1e5, 316.0), (-50.0, 10.0), (0.0, 0.0),
                                            (1e300, 1e300), (1e-300, None)])
def test_nothing_raises_anything_but_a_sentence_and_nothing_is_inf(t_half, net, net_sigma):
    """Systematic: target far before/after, half-lives from 1e-200 s to
    1e300 s, huge/tiny/negative net areas and sigmas, tiny/huge eps*p, tiny
    and huge live/real times — decay_correct either says why (DecayError)
    or returns finite numbers (or None with a note) for each time."""
    for dt in _GRID_DT:
        for live, real in ((3500.0, 3600.0), (1e-300, 1e-300), (1e300, 1e300)):
            for eps, p in ((0.05, 0.89), (1e-300, 1e-8), (1.0, 1.0)):
                for t_sigma in (None, t_half * 1e-3, t_half * 1e300):
                    try:
                        res = decay.decay_correct(net, net_sigma, live, real, t_half,
                                                  t_sigma, dt, eps, 0.01, p, 0.001)
                    except DecayError:
                        continue
                    for i, q in enumerate((res.rate_start, res.rate_end, res.rate_target,
                                           res.activity_start, res.activity_end,
                                           res.activity_target)):
                        if q is None:
                            continue
                        assert math.isfinite(q.value), (t_half, net, dt, live, eps, i)
                        assert q.sigma is None or math.isfinite(q.sigma), (t_half, dt, i)
                    assert math.isfinite(res.factor) and math.isfinite(res.lam)
