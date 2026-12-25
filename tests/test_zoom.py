"""Window arithmetic of the mouse-wheel zoom (A014, ``plotspe.core.zoom``):
anchor, direction, log axis, reversibility, minimum width, full scale."""

import math

import pytest

from plotspe.core import zoom


def _approx(a, b, tol=1e-9):
    return all(abs(x - y) <= tol * max(1.0, abs(y)) for x, y in zip(a, b))


# ------------------------------------------------------------- wheel_factor
def test_wheel_forward_zooms_in_back_zooms_out():
    assert zoom.wheel_factor(120) == pytest.approx(0.8)
    assert zoom.wheel_factor(-120) == pytest.approx(1.25)
    assert zoom.wheel_factor(0) == 1.0


def test_fine_touchpad_deltas_add_up_to_one_notch():
    f = 1.0
    for _ in range(8):
        f *= zoom.wheel_factor(15)        # eight 1/8 notches
    assert f == pytest.approx(zoom.wheel_factor(120))
    assert 0.8 < zoom.wheel_factor(30) < 1.0


# --------------------------------------------------------------- zoom_about
def test_point_under_the_pointer_stays_put_linear():
    lo, hi = 100.0, 1100.0
    frac = 0.3                            # x = 400 under the pointer
    nlo, nhi = zoom.zoom_about(lo, hi, frac, 0.5)
    assert nhi - nlo == pytest.approx(500.0)
    assert nlo + frac * (nhi - nlo) == pytest.approx(400.0)
    assert (nlo, nhi) == pytest.approx((250.0, 750.0))


def test_anchor_is_not_the_centre():
    """Off-centre pointer: the window does NOT stay centred (guards against:
    anchor ignored -> centre zoom)."""
    nlo, nhi = zoom.zoom_about(0.0, 1000.0, 0.1, 0.5)
    assert (nlo, nhi) == pytest.approx((50.0, 550.0))
    nlo, nhi = zoom.zoom_about(0.0, 1000.0, 1.0, 0.5)
    assert (nlo, nhi) == pytest.approx((500.0, 1000.0))


def test_zoom_out_about_the_pointer():
    nlo, nhi = zoom.zoom_about(400.0, 600.0, 0.25, 2.0)
    assert (nlo, nhi) == pytest.approx((350.0, 750.0))


def test_log_axis_scales_in_log_space():
    lo, hi = 10.0, 10000.0                # three decades
    frac = 1.0 / 3.0                      # x = 100 under the pointer
    nlo, nhi = zoom.zoom_about(lo, hi, frac, 0.5, log=True)
    # the log width halves, 100 stays at a third of it
    assert math.log10(nhi) - math.log10(nlo) == pytest.approx(1.5)
    anchor = 10 ** (math.log10(nlo) + frac * (math.log10(nhi) - math.log10(nlo)))
    assert anchor == pytest.approx(100.0)
    # differs from the linear rule
    assert not _approx((nlo, nhi), zoom.zoom_about(lo, hi, frac, 0.5))


def test_log_with_non_positive_window_falls_back_to_linear():
    assert zoom.zoom_about(-10.0, 90.0, 0.5, 0.5, log=True) == pytest.approx(
        zoom.zoom_about(-10.0, 90.0, 0.5, 0.5))


@pytest.mark.parametrize("log", [False, True])
@pytest.mark.parametrize("frac", [0.0, 0.27, 0.5, 0.9])
def test_n_in_then_n_out_returns_the_start_window(log, frac):
    win = (20.0, 3000.0)
    for _ in range(7):
        win = zoom.zoom_about(*win, frac, zoom.wheel_factor(120), log=log)
    if log:                               # really zoomed in
        assert win[1] / win[0] < (3000.0 / 20.0) ** 0.25
    else:
        assert win[1] - win[0] < 2980.0 / 4
    for _ in range(7):
        win = zoom.zoom_about(*win, frac, zoom.wheel_factor(-120), log=log)
    assert win == pytest.approx((20.0, 3000.0))


def test_frac_outside_0_1_is_clamped():
    assert zoom.zoom_about(0.0, 100.0, 1.7, 0.5) == pytest.approx((50.0, 100.0))
    assert zoom.zoom_about(0.0, 100.0, -3.0, 0.5) == pytest.approx((0.0, 50.0))


# ----------------------------------------------------------------- widen_to
def test_widen_to_keeps_anchor_position():
    lo, hi = zoom.widen_to(100.0, 104.0, 8.0, 101.0)   # anchor at 1/4
    assert hi - lo == pytest.approx(8.0)
    assert (101.0 - lo) / (hi - lo) == pytest.approx(0.25)


def test_widen_to_leaves_wide_windows_alone():
    assert zoom.widen_to(0.0, 100.0, 8.0, 30.0) == (0.0, 100.0)


def test_widen_to_degenerate_window_centres_on_anchor():
    assert zoom.widen_to(5.0, 5.0, 8.0, 5.0) == pytest.approx((1.0, 9.0))


# --------------------------------------------------------- scale_full_scale
def test_full_scale_is_scaled_and_clamped():
    assert zoom.scale_full_scale(1000, 0.8, 32, 2 ** 30) == pytest.approx(800)
    assert zoom.scale_full_scale(1000, 1.25, 32, 2 ** 30) == pytest.approx(1250)
    assert zoom.scale_full_scale(35, 0.5, 32, 2 ** 30) == 32
    assert zoom.scale_full_scale(2 ** 30, 2.0, 32, 2 ** 30) == 2 ** 30


# ----------------------------------------------------------------- value_at
def test_value_at_linear_and_log():
    assert zoom.value_at(100.0, 1100.0, 0.3) == pytest.approx(400.0)
    assert zoom.value_at(10.0, 10000.0, 1.0 / 3.0, log=True) == pytest.approx(100.0)
    assert zoom.value_at(0.0, 10.0, 2.0) == 10.0     # clamped


# ----------------------------------------------------------- shift_into
def test_shift_into_keeps_width_and_caps_it():
    assert zoom.shift_into(-10.0, 90.0, 0.0, 1000.0) == (0.0, 100.0)
    assert zoom.shift_into(950.0, 1050.0, 0.0, 1000.0) == (900.0, 1000.0)
    assert zoom.shift_into(-500.0, 1500.0, 0.0, 1000.0) == (0.0, 1000.0)
    assert zoom.shift_into(10.0, 20.0, 0.0, 1000.0) == (10.0, 20.0)


# -------------------------------------------------------------- wheel_window
def _anchor_kept(old, new, frac, log=False):
    return zoom.value_at(*new, frac, log=log) == pytest.approx(
        zoom.value_at(*old, frac, log=log))


@pytest.mark.parametrize("frac, fits", [(0.3, True), (0.45, True),
                                        (0.5, False), (0.65, False)])
def test_zoom_in_narrows_to_fit_instead_of_shifting(frac, fits):
    """Autoscaled picture 0..2500, data 0..2047.5 — the zoomed window
    keeps the point under the pointer (never shifted); it fits into the
    data when at most one extra step of narrowing does it, else it reaches
    less far beyond the data than before."""
    old = (0.0, 2500.0)
    new = zoom.wheel_window(*old, frac, 0.8, (0.0, 2047.5))
    assert _anchor_kept(old, new, frac)
    width = new[1] - new[0]
    assert 0.64 * 2500 - 1e-9 <= width <= 0.8 * 2500 + 1e-9
    assert new[0] >= -1e-9
    if fits:
        assert new[1] <= 2047.5 + 1e-9
    else:
        assert width == pytest.approx(0.64 * 2500)
        assert 2047.5 < new[1] < 2500.0


def test_zoom_in_extra_narrowing_is_limited_to_one_step():
    """Pointer near the end of the data: no jump to a tiny window; the
    window may still reach beyond the data, the anchor stays."""
    old = (0.0, 2500.0)
    new = zoom.wheel_window(*old, 0.8, 0.8, (0.0, 2047.5))   # 2000 keV
    assert _anchor_kept(old, new, 0.8)
    assert new[1] - new[0] == pytest.approx(0.64 * 2500)
    # every further notch keeps the anchor and reaches less far beyond
    w = new
    for _ in range(12):
        nxt = zoom.wheel_window(*w, 0.8, 0.8, (0.0, 2047.5))
        assert _anchor_kept(w, nxt, 0.8)
        assert nxt[1] <= max(w[1], 2047.5) + 1e-9
        w = nxt
    assert w[1] <= 2047.5 + 1e-9               # ... until it fits


def test_zoom_in_inside_the_data_is_the_plain_zoom():
    old = (500.0, 1500.0)
    assert zoom.wheel_window(*old, 0.3, 0.8, (0.0, 2047.5)) == pytest.approx(
        zoom.zoom_about(*old, 0.3, 0.8))


def test_zoom_in_over_the_padding_shifts_onto_the_data():
    new = zoom.wheel_window(0.0, 2500.0, 0.95, 0.8, (0.0, 2047.5))
    assert new == pytest.approx((47.5, 2047.5))


def test_both_sided_padding_fits_too():
    """Calibration offset: data 1024..12254 keV, picture 0..14000."""
    old = (0.0, 14000.0)
    new = zoom.wheel_window(*old, 0.5, 0.8, (1024.0, 12254.0))
    assert _anchor_kept(old, new, 0.5)
    assert new[0] >= 1024.0 - 1e-9 and new[1] <= 12254.0 + 1e-9


def test_zoom_out_at_an_edge_shifts_onto_the_data():
    new = zoom.wheel_window(0.0, 1000.0, 0.1, 1.25, (0.0, 4095.0))
    assert new == pytest.approx((0.0, 1250.0))
    assert zoom.wheel_window(0.0, 4000.0, 0.5, 2.0, (0.0, 4095.0)) == \
        pytest.approx((0.0, 4095.0))


def test_log_zoom_out_never_reaches_zero_and_zooms_back_in_log_space():
    """On a log axis the clamping works on the log too and stops at the
    lowest positive bound — and the way back in keeps the anchor."""
    bounds = (1.0, 4095.0)
    w = (10.0, 4000.0)
    frac = (math.log(100) - math.log(10)) / (math.log(4000) - math.log(10))
    for _ in range(3):
        w = zoom.wheel_window(*w, frac, 1.25, bounds, log=True)
        assert w[0] >= 1.0 - 1e-9
    assert w == pytest.approx((1.0, 4095.0))
    back = zoom.wheel_window(*w, frac, 0.8, bounds, log=True)
    assert _anchor_kept(w, back, frac, log=True)


def test_factor_one_changes_nothing():
    assert zoom.wheel_window(-100.0, 2500.0, 0.4, 1.0, (0.0, 2047.5)) == \
        (-100.0, 2500.0)


# ---------------------------------------------------------- channel_texts
def test_channel_texts_whole_channels_on_wide_windows():
    assert zoom.channel_texts(200.2, 3476.4, 0.25) == ("200", "3476")


def test_channel_texts_decimals_where_rounding_would_move_the_anchor():
    t = zoom.channel_texts(1010.08, 1035.68, 0.7)
    lo, hi = float(t[0]), float(t[1])
    assert zoom.value_at(lo, hi, 0.7) == pytest.approx(
        zoom.value_at(1010.08, 1035.68, 0.7), abs=0.06)
    assert "." in t[0] + t[1]


def test_channel_texts_log_near_channel_one():
    t = zoom.channel_texts(1.27, 3591.4, 0.4, log=True)
    lo, hi = float(t[0]), float(t[1])
    assert lo > 0
    assert zoom.value_at(lo, hi, 0.4, log=True) == pytest.approx(
        zoom.value_at(1.27, 3591.4, 0.4, log=True), rel=0.02)
