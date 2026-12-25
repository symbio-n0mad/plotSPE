"""Units of the second x axis (A006): ``plotspe.core.units``.

The reference numbers are independent of the module (CODATA/SI 2019 values
written out here): 1 keV = 1.602176634e-16 J, 1 keV <-> 1.239841984 nm,
511 keV <-> 2.4263 pm, 1 keV = 8.065544e6 cm^-1, 1 keV = 0.2417989 EHz."""
import math

import pytest

from plotspe.core import units as U

# value of 1 keV in each unit, written out independently of the module
ONE_KEV = {
    "eV": 1000.0,
    "keV": 1.0,
    "MeV": 1e-3,
    "GeV": 1e-6,
    "J": 1.602176634e-16,
    "fJ": 0.1602176634,
    "EHz": 0.2417989,
    "cm-1": 8.065544e6,
    "nm": 1.239841984,
    "pm": 1239.841984,
    "angstrom": 12.39841984,
}
ENERGY_UNITS = sorted(ONE_KEV)


def test_every_unit_is_in_the_table():
    keys = [u.key for u in U.UNITS]
    assert sorted(keys) == sorted(ENERGY_UNITS + ["channels"])
    assert len(set(keys)) == len(keys)


@pytest.mark.parametrize("key", ENERGY_UNITS)
def test_known_value_of_one_kev(key):
    assert U.unit(key).from_kev(1.0) == pytest.approx(ONE_KEV[key], rel=2e-7)


def test_known_values():
    assert U.unit("J").from_kev(1.0) == pytest.approx(1.602176634e-16, rel=1e-12)
    assert U.unit("nm").from_kev(1.0) == pytest.approx(1.239841984, rel=1e-9)
    assert U.unit("pm").from_kev(511.0) == pytest.approx(2.4263, abs=5e-5)
    assert U.unit("cm-1").from_kev(1.0) == pytest.approx(8.065544e6, rel=1e-7)
    assert U.unit("EHz").from_kev(1.0) == pytest.approx(0.2417989, rel=5e-7)
    # the other way round
    assert U.unit("nm").to_kev(1.239841984) == pytest.approx(1.0, rel=1e-9)
    assert U.unit("pm").to_kev(2.4263) == pytest.approx(511.0, rel=2e-5)


def test_constants_are_exact_si_2019():
    assert U.H == 6.62607015e-34
    assert U.C == 299792458.0
    assert U.E_CHARGE == 1.602176634e-19


@pytest.mark.parametrize("key", ENERGY_UNITS)
def test_there_and_back_over_1_kev_to_10_mev(key):
    u = U.unit(key)
    for i in range(41):
        e = 10.0 ** (i / 10.0)          # 1 keV ... 10 MeV
        v = u.from_kev(e)
        assert u.to_kev(v) == pytest.approx(e, rel=1e-12)
        # ... and from the unit side
        assert u.from_kev(u.to_kev(v)) == pytest.approx(v, rel=1e-12)


@pytest.mark.parametrize("key", ENERGY_UNITS)
def test_monotony(key):
    u = U.unit(key)
    vals = [u.from_kev(10.0 ** (i / 10.0)) for i in range(41)]
    if key in ("nm", "pm", "angstrom"):
        assert not u.increasing
        assert all(a > b for a, b in zip(vals, vals[1:]))
    else:
        assert u.increasing
        assert all(a < b for a, b in zip(vals, vals[1:]))


@pytest.mark.parametrize("key", ["nm", "pm", "angstrom"])
def test_wavelength_is_undefined_at_and_below_zero(key):
    u = U.unit(key)
    assert u.from_kev(0.0) is None
    assert u.from_kev(-5.0) is None
    assert u.to_kev(0.0) is None


# --------------------------------------------------------------------------- #
# channels through the calibration
# --------------------------------------------------------------------------- #
LINEAR = (0.5, 0.3, 0.0)
QUADRATIC = (-1.2, 0.29, 4e-6)


@pytest.mark.parametrize("koeff", [LINEAR, QUADRATIC, (0.0, 1.0, 0.0),
                                   (2.0, 0.5, -1e-6)])
def test_energy_to_channel_inverts_the_calibration(koeff):
    k0, k1, k2 = koeff
    for ch in (0.0, 17.5, 1000.0, 4095.0, 8191.0):
        e = k0 + k1 * ch + k2 * ch * ch
        assert U.energy_to_channel(koeff, e) == pytest.approx(ch, abs=1e-7)


def test_quadratic_term_is_used():
    """Three support points: the channel of E(ch) is ch — and it is not the
    linear answer (E-k0)/k1."""
    k0, k1, k2 = QUADRATIC
    for ch in (500.0, 3000.0, 7000.0):
        e = k0 + k1 * ch + k2 * ch * ch
        got = U.energy_to_channel(QUADRATIC, e)
        assert got == pytest.approx(ch, abs=1e-7)
        assert abs((e - k0) / k1 - ch) > 1.0


def test_no_channel_below_the_vertex():
    # E = 10 - ch^2/1000: maximum 10 keV at ch 0 ... negative k2, k1 = 0
    assert U.energy_to_channel((10.0, 0.0, -1e-3), 11.0) is None
    assert U.energy_to_channel((0.0, 0.0, 0.0), 5.0) is None


def test_real_calibration():
    assert not U.is_real_calibration((0.0, 1.0, 0.0))
    assert not U.is_real_calibration(("0", "1", "0"))
    assert not U.is_real_calibration((1.0, 0.0, 0.0))
    assert U.is_real_calibration(LINEAR)
    assert U.is_real_calibration(("0.0", "1.0", "1e-6"))


def test_scale_channels_on_an_energy_plot():
    s = U.X2Scale("channels", channel_x1=False, koeff=QUADRATIC)
    k0, k1, k2 = QUADRATIC
    for ch in (250.0, 2500.0, 6000.0):
        e = k0 + k1 * ch + k2 * ch * ch
        assert s.to_x2(e) == pytest.approx(ch, abs=1e-7)
        assert s.to_x1(ch) == pytest.approx(e, rel=1e-12)


def test_scale_energy_units_on_a_channel_plot():
    k0, k1, k2 = QUADRATIC
    for key in ("keV", "MeV", "pm", "cm-1"):
        s = U.X2Scale(key, channel_x1=True, koeff=QUADRATIC)
        for ch in (250.0, 2500.0, 6000.0):
            e = k0 + k1 * ch + k2 * ch * ch
            assert s.to_x2(ch) == pytest.approx(e * ONE_KEV[key]
                                                if key not in ("pm",)
                                                else 1239.841984 / e, rel=1e-8)
            assert s.to_x1(s.to_x2(ch)) == pytest.approx(ch, abs=1e-6)


def test_units_offered_per_x1_axis():
    assert U.units_for(False)[0] == "channels"
    assert "channels" not in U.units_for(True)
    assert set(U.units_for(True)) == set(ENERGY_UNITS)
    assert U.effective_unit("channels", True) == U.OFF
    assert U.effective_unit("channels", False) == "channels"
    assert U.needs_calibration("pm", True)
    assert U.needs_calibration("channels", False)
    assert not U.needs_calibration("pm", False)
    assert not U.needs_calibration(U.OFF, True)


@pytest.mark.parametrize("value, expected", [
    ("pm", "pm"), (" MeV ", "MeV"), ("channels", "channels"),
    ("off", "off"), ("meV", "off"), ("PM", "off"), ("", "off"),
    (None, "off"), (5, "off"), (True, "off"), (["pm"], "off"),
    ("Angstrom", "off"), ("angstrom", "angstrom"),
])
def test_x2_unit_is_hardened(value, expected):
    assert U.x2_unit_of(value) == expected


# --------------------------------------------------------------------------- #
# ranges and tick marks
# --------------------------------------------------------------------------- #
def test_axis_range_like_gnuplot():
    # numbers measured with gnuplot 5.4.4 (GPVAL_X_MIN/MAX)
    assert U.axis_range(57, 3057, "", "", False) == (0.0, 3500.0)
    assert U.axis_range(57, 3057, "", "2500", False) == (0.0, 2500.0)
    assert U.axis_range(57, 3057, "", "", True) == (10.0, 10000.0)
    assert U.axis_range(500, 700, "", "", True) == (100.0, 1000.0)
    assert U.axis_range(999, 1001, "*", "", True) == (100.0, 10000.0)
    assert U.axis_range(57, 3057, "0", "", True) == (0.1, 10000.0)
    assert U.axis_range(57, 3057, "100", "", True) == (100.0, 10000.0)
    assert U.axis_range(57, 3057, "3000", "100", True) == (3000.0, 100.0)
    assert U.axis_range(None, None, "", "", False) is None


def _check_labels(scale, tics):
    """Every label is the unit value at its position (independent check:
    the label read back as a number maps to the position)."""
    for x, label in tics:
        assert scale.to_x2(x) == pytest.approx(float(label), rel=1e-9, abs=1e-12)


@pytest.mark.parametrize("key", ENERGY_UNITS + ["channels"])
@pytest.mark.parametrize("logx", [False, True])
def test_tics_sit_on_their_values(key, logx):
    scale = U.X2Scale(key, channel_x1=False, koeff=QUADRATIC)
    lo, hi = (10.0, 10000.0) if logx else (0.0, 3500.0)
    tics = U.x2_tics(scale, lo, hi, logx)
    assert 3 <= len(tics) <= 12, tics
    assert all(lo - 1e-9 * hi <= x <= hi * (1 + 1e-12) for x, _ in tics)
    _check_labels(scale, tics)


def test_tic_values_are_round():
    tics = U.x2_tics(U.X2Scale("eV"), 0.0, 3500.0)
    assert [lbl for _, lbl in tics] == ["0", "500000", "1e6", "1.5e6", "2e6",
                                       "2.5e6", "3e6", "3.5e6"]
    pm = U.x2_tics(U.X2Scale("pm"), 0.0, 3000.0)
    for _, lbl in pm:
        mant = float(lbl) / 10.0 ** math.floor(math.log10(float(lbl)))
        assert round(mant, 9) in (1, 2, 3, 4, 5, 6, 8)


def test_wavelength_from_zero_has_no_tick_at_or_below_zero():
    for lo in (0.0, -20.0):
        tics = U.x2_tics(U.X2Scale("pm"), lo, 3000.0)
        assert tics and all(x > 0 for x, _ in tics)
        # ticks keep at least 1/8 of the axis apart: none crowd towards E = 0
        xs = [x for x, _ in tics]
        assert min(b - a for a, b in zip(xs, xs[1:])) >= (3000.0 - lo) / 8 - 1e-9


def test_channels_ticks_land_on_their_channel():
    """Channels as x2: each tick label ch sits at E(ch) of the calibration."""
    k0, k1, k2 = QUADRATIC
    tics = U.x2_tics(U.X2Scale("channels", koeff=QUADRATIC), 0.0, 2500.0)
    assert len(tics) >= 3
    for x, label in tics:
        ch = float(label)
        assert x == pytest.approx(k0 + k1 * ch + k2 * ch * ch, rel=1e-12)


def test_no_tics_on_an_empty_range():
    assert U.x2_tics(U.X2Scale("pm"), 5.0, 5.0) == []
    assert U.x2_tics(U.X2Scale("pm"), -10.0, 0.0) == []
    assert U.x2_tics(U.X2Scale("pm"), 0.0, 100.0, logx=True) == []


def test_format_tic():
    assert U.format_tic(1500000.0) == "1.5e6"
    assert U.format_tic(1e-16) == "1e-16"
    assert U.format_tic(0.30000000000000004) == "0.3"
    assert U.format_tic(2000.0) == "2000"


def test_labels_per_engine():
    s = U.X2Scale("cm-1")
    assert s.label() == "Wavenumber [cm^{-1}]"
    assert s.label("matplotlib") == "Wavenumber [cm$^{-1}$]"
    assert U.X2Scale("pm").label() == "Wavelength [pm]"
    assert U.X2Scale("channels").label() == "Channel"
    # gnuplot labels go through the interactive pipe in the locale's
    # encoding (Windows: cp1252): every character must survive it
    for u in U.UNITS:
        u.label.encode("cp1252")


@pytest.mark.parametrize("logx, lo, hi", [(True, 0.1, 10000.0), (False, 0.0, 3.0)])
def test_channel_ticks_are_whole_channels(logx, lo, hi):
    tics = U.x2_tics(U.X2Scale("channels", koeff=(0.0, 0.7, 1e-5)), lo, hi, logx)
    assert tics
    assert all(float(lbl) == int(float(lbl)) for _, lbl in tics)


def test_axis_range_with_xtics_off_and_bounded_syntax():
    """Numbers as gnuplot 5.4.4 shows them: no extension to
    the next tick with the x tics off (log still to the decade); the limits
    of ``a<*`` / ``*<b`` / ``a<*<b`` hold the autoscaled end — on a linear
    axis also after the extension."""
    d = (-0.515, 1957.7)
    assert U.axis_range(*d, "", "", False, xtics=False) == d
    assert U.axis_range(*d, "", "", False) == (-200.0, 2000.0)
    assert U.axis_range(*d, "0<*", "", False) == (0.0, 2000.0)
    assert U.axis_range(*d, "", "*<1500", False) == (-200.0, 1500.0)
    assert U.axis_range(*d, "0<*<2000", "", False) == (0.0, 2000.0)
    assert U.axis_range(*d, "0<*", "*<1500", False, xtics=False) == (0.0, 1500.0)
    assert U.axis_range(0.7, 2865.0, "1<*", "", True) == (1.0, 10000.0)
    assert U.axis_range(0.7, 2865.0, "", "", True, xtics=False) == (0.1, 10000.0)
    assert U.axis_range(0.7, 2865.0, "", "*<2000", True) == (0.1, 10000.0)


# --------------------------------------------------------------------------- #
# narrow windows, channels within the spectrum
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("lo, hi", [(640.0, 700.0), (1440.0, 1480.0),
                                    (1218.49, 1708.03), (350.0, 360.0)])
@pytest.mark.parametrize("key", ["nm", "pm", "angstrom"])
@pytest.mark.parametrize("logx", [False, True])
def test_wavelength_ticks_in_narrow_windows(lo, hi, key, logx):
    """A peak zoom holds few or no 1/2/3/4/5/6/8·10^k wavelengths: then the
    step rule — at least three ticks, each at hc/λ."""
    tics = U.x2_tics(U.X2Scale(key), lo, hi, logx)
    assert len(tics) >= 3, tics
    hc = ONE_KEV[key]
    for x, label in tics:
        assert lo <= x <= hi
        assert x * float(label) == pytest.approx(hc, rel=1e-9)


def test_wavelength_step_rule_example():
    """1218.49 … 1708.03 keV: λ from 0.726 to 1.018 pm -> step 0.05 pm."""
    labels = [lbl for _, lbl in U.x2_tics(U.X2Scale("pm"), 1218.49, 1708.03)]
    assert labels == ["1", "0.95", "0.9", "0.85", "0.8", "0.75"]


def test_wide_wavelength_window_keeps_the_round_values():
    labels = [lbl for _, lbl in U.x2_tics(U.X2Scale("pm"), 0.0, 3000.0)]
    assert labels == ["10", "2", "1", "0.6", "0.5"]


@pytest.mark.parametrize("logx, lo, hi", [(False, -800.0, 3800.0), (True, 0.1, 10000.0)])
def test_channel_ticks_stay_within_the_spectrum(logx, lo, hi):
    """Channels as x2 are labelled only within 0 … n−1 of the spectrum."""
    scale = U.X2Scale("channels", koeff=(0.0, 0.7, 1e-5), channels=4096)
    tics = U.x2_tics(scale, lo, hi, logx)
    assert len(tics) >= 3
    assert all(0 <= float(lbl) <= 4095 for _, lbl in tics)
    if not logx:
        # without the limit the same window shows channels outside it
        free = U.x2_tics(U.X2Scale("channels", koeff=(0.0, 0.7, 1e-5)), lo, hi)
        assert any(not 0 <= float(lbl) <= 4095 for _, lbl in free)
