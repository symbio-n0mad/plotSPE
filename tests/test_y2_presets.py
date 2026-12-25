"""Presets of the second y axis as a conversion of y1 (A060): the count rate
and the activity of one gamma line, ``f(y) = k·y`` with k worked out from the
first plotted spectrum — the core (``plotspe.core.y2_presets``), what the
driver reads from the settings (counts or counts per second, divided by the
efficiency or not, its live time, ε from a number or the efficiency curve,
I_γ from a number or the nuclide library), the settings, the label, both
engines and the automation.

The dialog is in ``test_y2_presets_gui.py``. Real gnuplot runs are skipped
without gnuplot; everything runs in ``tmp_path`` and the hermetic config of
``conftest.py``."""
import json
import math
import os
import re
import subprocess
import sys

import pytest

import plotSPE as P
from plotspe import i18n
from plotspe.core import axis_transform as T
from plotspe.core import configfile, nuclides
from plotspe.core import y2_presets as Y
from plotspe.core.efficiency import EffCurve
from plotspe.gui_modern import driver, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow

from tests.test_second_x_axis import (
    CAL1, CAL2, _no_gnuplot_error, _write_spe, needs_gnuplot)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULTS = P.EXTRA_CONFIG[0]
A060_KEYS = ("y2_eff_mode", "y2_eff", "y2_energy", "y2_igamma_mode",
             "y2_igamma", "y2_igamma_unit", "y2_nuclide", "y2_line",
             "y2_activity_unit")
#: the worked example (example values): 250 s live time, ε = 0.02, I_γ = 80 %
T_LIVE, EPS, IG = 250.0, 0.02, 0.8
#: ε(E) = 5 keV / E on 50 … 2000 keV (ln ε = ln 5 − ln E)
CURVE = EffCurve(coeffs=(math.log(5.0), -1.0), covariance=(), chi2=0.0,
                 ndf=0, e_min_kev=50.0, e_max_kev=2000.0)
CS137 = 662.0   # the line of the synthetic test database


def _spe(path, n, cal, live, peak=0.4):
    """A synthetic spectrum (tests.test_second_x_axis) with the live time
    *live* s."""
    _write_spe(path, n, cal, peak=peak)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    text = text.replace("$MEAS_TIM:\n100 110\n",
                        "$MEAS_TIM:\n%r %r\n" % (live, live + 10))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


@pytest.fixture
def spectra(tmp_path):
    """syn1 (250 s live), syn2 (400 s live)."""
    return (_spe(str(tmp_path / "syn1.spe"), 4096, CAL1, T_LIVE),
            _spe(str(tmp_path / "syn2.spe"), 2048, CAL2, 400.0, peak=0.6))


def _state(paths, rows=None, **settings):
    s = dict(DEFAULTS, outputname="out", displayroi=False, roicolor="#ff0000",
             showy2=True, mpl_usetex=False)
    s.update(settings)
    if rows is None:
        rows = [SpectrumRow(file_path=p, color=c)
                for p, c in zip(paths, ("#0000ff", "#00aa00"))]
    return GuiState(rows=rows, settings=s)


def _activity(paths, **kw):
    s = dict(y2_mode="activity", y2_eff="0.02", y2_igamma="80")
    s.update(kw)
    return _state(paths, **s)


def _factor(state):
    scale, problem = driver.y2_scale(state)
    assert problem is None, problem
    assert scale.kind == T.LINEAR and scale.offset == 0.0
    return scale.factor


def _problem(state):
    scale, problem = driver.y2_scale(state)
    assert scale is None and problem is not None
    return problem


# =========================================================================== #
# the core
# =========================================================================== #
def test_the_rate_is_y_by_the_live_time():
    p = Y.rate(Y.Y1("a.spe", 250.0))
    assert p.factor == pytest.approx(0.004, rel=1e-12)     # 1/250 s
    assert p.unit == "1/s" and p.notes == ()
    assert p.label_msg() == "Count rate [1/s]"
    assert p.label_msg().text("de") == "Zählrate [1/s]"
    assert "0.004·y" in p.explain


def test_y1_in_counts_per_second_gives_factor_1_and_a_hint():
    p = Y.rate(Y.Y1("a.spe", 250.0, per_second=True))
    assert p.factor == 1.0
    assert [n.key for n in p.notes] == ["msg.core.y2p.already_rate"]
    assert "schon" in p.notes[0].text("de")


def test_other_live_times_are_a_hint_the_axis_holds_for_the_first():
    y1 = Y.Y1("a.spe", 250.0)
    assert Y.rate(y1, [250.0]).notes == ()
    p = Y.rate(y1, [250.0, 400.0, None])
    assert p.factor == pytest.approx(1 / 250.0)
    assert [n.key for n in p.notes] == ["msg.core.y2p.other_livetimes"]
    assert p.notes[0].values["n"] == 2 and "a.spe" in p.notes[0]
    # y1 per second: the live time is no part of the axis — no hint
    assert Y.rate(Y.Y1("a.spe", 250.0, True), [400.0]).notes[1:] == ()


@pytest.mark.parametrize("per_second, divided", [
    (False, None), (True, None), (False, "0.02"), (True, "0.02")])
def test_every_y1_gives_the_same_activity(per_second, divided):
    """Counts, counts per second, divided by ε, both: k·y1 is always the
    activity N / (t_live · ε · I_γ) of the same counts N."""
    n = 1234.0
    y1 = n / (T_LIVE if per_second else 1.0) / (EPS if divided else 1.0)
    p = Y.activity(Y.Y1("a.spe", T_LIVE, per_second, divided), EPS, IG)
    assert p.factor * y1 == pytest.approx(n / (T_LIVE * EPS * IG), rel=1e-12)
    assert p.unit == "Bq" and p.label_msg() == "Activity [Bq]"
    assert ("msg.core.y2p.eff_already" in [m.key for m in p.notes]) \
        == bool(divided)


def test_the_activity_needs_no_eps_when_y1_is_divided_by_it():
    p = Y.activity(Y.Y1("a.spe", T_LIVE, False, "curve"), None, IG)
    assert p.factor == pytest.approx(1 / (T_LIVE * IG))


@pytest.mark.parametrize("unit, size", [("Bq", 1), ("kBq", 1e3), ("MBq", 1e6)])
def test_the_activity_units(unit, size):
    p = Y.activity(Y.Y1("a.spe", T_LIVE), EPS, IG, unit)
    assert p.factor == pytest.approx(1 / (T_LIVE * EPS * IG * size))
    assert p.label_msg() == "Activity [%s]" % unit
    assert p.label_msg().text("de") == "Aktivität [%s]" % unit


def test_the_worked_example():
    """The example of the handbook: 1000 counts in the line."""
    p = Y.activity(Y.Y1("a.spe", T_LIVE), EPS, IG)
    assert p.factor == pytest.approx(0.25, rel=1e-12)
    assert p.factor * 1000 == pytest.approx(250.0, rel=1e-12)
    assert "y / (250 s · ε 0.02 · I_γ 0.8)" in p.explain


@pytest.mark.parametrize("text, unit, value", [
    ("80", "percent", 0.8), ("80,5", "percent", 0.805),
    ("100", "percent", 1.0), ("0.805", "fraction", 0.805),
    ("0,805", "fraction", 0.805), ("1", "fraction", 1.0),
    ("0.805", "percent", 0.00805)])
def test_igamma_in_percent_or_as_a_fraction(text, unit, value):
    assert Y.igamma_of(text, unit) == pytest.approx(value, rel=1e-12)


@pytest.mark.parametrize("text, unit, key", [
    ("80", "fraction", "msg.core.y2p.igamma_fraction"),
    ("0", "percent", "msg.core.y2p.igamma_percent"),
    ("150", "percent", "msg.core.y2p.igamma_percent"),
    ("", "percent", "msg.core.y2p.igamma_percent"),
    ("-1", "fraction", "msg.core.y2p.igamma_fraction"),
    ("abc", "fraction", "msg.core.y2p.igamma_fraction")])
def test_an_igamma_out_of_its_range_is_refused(text, unit, key):
    with pytest.raises(T.FormulaError) as exc:
        Y.igamma_of(text, unit)
    assert exc.value.args[0].key == key


@pytest.mark.parametrize("text", ["", "0", "1.5", "-0.1", "x", "nan"])
def test_an_eps_out_of_its_range_is_refused(text):
    with pytest.raises(T.FormulaError):
        Y.efficiency_of(text)


@pytest.mark.parametrize("t", [None, 0.0, -5.0, float("nan")])
def test_no_live_time_no_preset(t):
    for make in (lambda y1: Y.rate(y1), lambda y1: Y.activity(y1, EPS, IG)):
        with pytest.raises(T.FormulaError) as exc:
            make(Y.Y1("a.spe", t))
        assert exc.value.args[0].key == "msg.core.y2p.no_livetime"


def test_the_scale_of_a_preset():
    p = Y.activity(Y.Y1("a.spe", T_LIVE), EPS, IG, "kBq")
    scale = T.scale_of(T.ACTIVITY, preset=p)
    assert scale == T.Y2Scale(T.LINEAR, factor=p.factor, title=p.label_msg())
    assert scale.label() == scale.label("matplotlib") == "Activity [kBq]"
    i18n.set_language("de")
    try:
        assert scale.label() == "Aktivität [kBq]"
    finally:
        i18n.set_language("en")
    with pytest.raises(T.FormulaError):
        T.scale_of(T.RATE, preset=None)


# =========================================================================== #
# the settings
# =========================================================================== #
def test_defaults_and_an_old_config():
    assert [DEFAULTS[k] for k in A060_KEYS] == [
        "number", "", "", "number", "", "percent", "", "", "Bq"]
    old = {k: v for k, v in DEFAULTS.items() if k not in A060_KEYS}
    merged = configfile.merge_config({}, {"config1": [], "config2": [old]},
                                     DEFAULTS)["config2"][0]
    for key in A060_KEYS:
        assert merged[key] == DEFAULTS[key]


@pytest.mark.parametrize("value, mode", [("rate", "rate"), (" activity ", "activity"),
                                         ("Rate", "rate"), ("activ", "spectra")])
def test_the_presets_are_modes(value, mode):
    assert T.y2_mode_of(value) == mode
    template = {"config1": [], "config2": [dict(DEFAULTS, y2_mode=value)]}
    assert configfile.usable_parts(template, DEFAULTS)[1][0]["y2_mode"] == mode


@pytest.mark.parametrize("key, value, expected", [
    ("y2_eff_mode", "curve", "curve"), ("y2_eff_mode", "kurve", "number"),
    ("y2_igamma_mode", "library", "library"), ("y2_igamma_mode", 3, "number"),
    ("y2_igamma_unit", "fraction", "fraction"),
    ("y2_igamma_unit", "%", "percent"),
    ("y2_activity_unit", "MBq", "MBq"), ("y2_activity_unit", "GBq", "Bq"),
    ("y2_activity_unit", None, "Bq")])
def test_the_choices_are_hardened(key, value, expected):
    template = {"config1": [], "config2": [dict(DEFAULTS, **{key: value})]}
    assert configfile.usable_parts(template, DEFAULTS)[1][0][key] == expected
    assert configfile.merge_config({}, template, DEFAULTS)["config2"][0][
        key] == expected


# =========================================================================== #
# what the driver reads from the settings
# =========================================================================== #
def test_the_rate_of_the_first_plotted_spectrum(spectra):
    state = _state(spectra, y2_mode="rate")
    assert _factor(state) == pytest.approx(1 / T_LIVE, rel=1e-12)
    # the first PLOTTED one: syn1 unticked, syn2 (400 s) is first
    state.rows[0].enabled = False
    assert _factor(state) == pytest.approx(1 / 400.0, rel=1e-12)


def test_the_rate_when_y1_is_per_second(spectra):
    state = _state(spectra, y2_mode="rate", divliv_var=True)
    assert _factor(state) == 1.0
    good, text = driver.y2_status(state)
    assert good and "counts per second already" in text
    assert "counts per second already" in driver.y2_preset_note(state)


def test_the_hint_for_other_live_times(spectra):
    state = _state(spectra, y2_mode="rate")
    note = driver.y2_preset_note(state)
    assert "syn1.spe" in note and "250 s" in note and "1 other" in note
    assert driver.y2_preset_note(_state(spectra[:1], y2_mode="rate")) is None


def _y1(state, ch):
    return driver.build_data_columns(state, state.enabled_filenames())[0][ch]


@pytest.mark.parametrize("divliv, row_eff", [
    (False, "1"), (True, "1"), (False, "0.02"), (True, "0.02")])
def test_every_y1_setting_gives_the_same_axis(spectra, divliv, row_eff):
    """The same spectrum as counts, counts per second, divided by ε, both:
    at every height y1 shows, the axis gives the same activity
    N / (t_live · ε · I_γ) of the counts N of that channel."""
    rows = [SpectrumRow(file_path=spectra[0], efficiency=row_eff)]
    state = _activity(spectra, rows=rows, divliv_var=divliv)
    counts = driver.build_data_columns(_state(spectra[:1]), spectra[:1])[0]
    scale, problem = driver.y2_scale(state)
    assert problem is None
    for ch in (0, 100, 1638, 4000):
        assert scale.to_y2(_y1(state, ch)) == pytest.approx(
            counts[ch] / (T_LIVE * EPS * IG), rel=1e-4)


def test_y1_divided_by_its_curve_drops_eps(spectra):
    """Curve mode: y1 is divided by ε(E) channel by channel — the activity
    takes no ε again, the y2 ε fields do not count."""
    state = _activity(spectra, y2_eff="0.5")
    state.set_own_efficiency_curve(spectra[0], CURVE.to_dict())
    state.rows[0].eff_mode = "curve"
    assert _factor(state) == pytest.approx(1 / (T_LIVE * IG), rel=1e-12)
    assert "not applied again" in driver.y2_status(state)[1]
    # the same with ε not usable at all: y1 is divided anyway
    state.set("y2_eff", "")
    assert _factor(state) == pytest.approx(1 / (T_LIVE * IG), rel=1e-12)


def test_eps_from_the_curve_at_E(spectra):
    """ε from the spectrum's own curve — though y1 is not divided by it —
    at E, exactly efficiency.eval."""
    state = _activity(spectra, y2_eff_mode="curve", y2_energy="500")
    state.set_own_efficiency_curve(spectra[0], CURVE.to_dict())
    eps = CURVE.eval(500.0)
    assert eps == pytest.approx(0.01)
    assert _factor(state) == pytest.approx(1 / (T_LIVE * eps * IG), rel=1e-12)
    assert driver.y2_preset_note(state) is not None     # other live time only
    assert "outside" not in driver.y2_preset_note(state)


def test_eps_from_the_shared_curve_and_outside_its_range(spectra):
    state = _activity(spectra[:1], y2_eff_mode="curve", y2_energy="3000")
    state.efficiency = {"curve": CURVE.to_dict()}
    eps = CURVE.eval(3000.0, extrapolate=True)
    assert _factor(state) == pytest.approx(1 / (T_LIVE * eps * IG), rel=1e-12)
    note = driver.y2_preset_note(state)
    assert "outside the range of the efficiency curve (50 … 2000 keV)" in note
    assert "extrapolated" in driver.y2_status(state)[1]


def test_eps_from_the_curve_needs_a_curve_and_E(spectra):
    state = _activity(spectra, y2_eff_mode="curve", y2_energy="500")
    assert _problem(state).key == "msg.core.y2p.no_curve"
    state.efficiency = {"curve": CURVE.to_dict()}
    state.set("y2_energy", "")
    assert _problem(state).key == "msg.core.y2p.no_energy"


def test_igamma_and_E_from_the_library(spectra):
    """Cs-137 at its line: I_γ of the nuclide library (find_line), the
    energy of the line for ε from the curve — whatever the number fields
    say."""
    line = nuclides.find_line("Cs-137", CS137)
    assert line is not None
    state = _activity(spectra, y2_igamma_mode="library", y2_nuclide="Cs-137",
                      y2_line="662,0", y2_igamma="1", y2_energy="100",
                      y2_eff_mode="curve")
    state.efficiency = {"curve": CURVE.to_dict()}
    expected = 1 / (T_LIVE * CURVE.eval(line.energy_kev)
                    * line.intensity_pct / 100.0)
    assert _factor(state) == pytest.approx(expected, rel=1e-12)
    state.set("y2_eff_mode", "number")
    assert _factor(state) == pytest.approx(
        1 / (T_LIVE * EPS * line.intensity_pct / 100.0), rel=1e-12)


def test_the_library_needs_a_nuclide_and_one_of_its_lines(spectra):
    state = _activity(spectra, y2_igamma_mode="library")
    assert _problem(state).key == "msg.core.y2p.no_nuclide"
    state.set("y2_nuclide", "Cs-137")
    state.set("y2_line", "700")
    assert _problem(state).key == "msg.core.y2p.no_line"


# --- a line outside the curve y1 is divided by ---------------------------- #
#: ε(E) = 5 keV / E on 100 … 2000 keV — the Am-241 line (60 keV) lies below it
CURVE_100 = EffCurve(coeffs=(math.log(5.0), -1.0), covariance=(), chi2=0.0,
                     ndf=0, e_min_kev=100.0, e_max_kev=2000.0)


def _curve_row_state(spectra, **kw):
    """syn1 in curve mode with the shared curve CURVE_100."""
    rows = [SpectrumRow(file_path=spectra[0], eff_mode="curve")]
    state = _activity(spectra, rows=rows, **kw)
    state.efficiency = {"curve": CURVE_100.to_dict()}
    return state


def test_a_line_outside_the_divided_curve_takes_eps(spectra):
    """With the rule "raw" (A062; before A062 the only one) y1 is divided by
    the curve only inside its range (the pipeline leaves the counts outside
    as they are): for Am-241 at 60 keV y1 shows raw counts there, so the
    axis applies ε of its own fields — and says why. (The default rule
    "extrapolate": tests/test_eff_outside.py.)"""
    line = nuclides.find_line("Am-241", 60.0)
    ig = line.intensity_pct / 100.0
    state = _curve_row_state(spectra, y2_igamma_mode="library",
                             y2_nuclide="Am-241", y2_line="60.0",
                             y2_eff="0.084", eff_outside="raw")
    assert not driver.curve_divides_at(CURVE_100, line.energy_kev)
    assert _factor(state) == pytest.approx(1 / (T_LIVE * 0.084 * ig), rel=1e-12)
    note = driver.y2_preset_note(state)
    assert "not divided by ε at E = 60 keV" in note
    assert "(100 … 2000 keV)" in note
    # the pipeline: channel 100 (E = 70.1 keV) is outside, y1 = raw counts
    counts = driver.build_data_columns(_state(spectra[:1]), spectra[:1])[0]
    scale, _p = driver.y2_scale(state)
    assert _y1(state, 100) == counts[100]           # "raw": not divided
    assert scale.to_y2(_y1(state, 100)) == pytest.approx(
        counts[100] / (T_LIVE * 0.084 * ig), rel=1e-9)
    # ε from the curve at E: extrapolated, with that hint too
    state.set("y2_eff_mode", "curve")
    eps = CURVE_100.eval(line.energy_kev, extrapolate=True)
    assert _factor(state) == pytest.approx(1 / (T_LIVE * eps * ig), rel=1e-12)
    assert "extrapolated" in driver.y2_preset_note(state)


def test_a_line_inside_the_divided_curve_drops_eps(spectra):
    """Cs-137 at 662 keV lies inside: y1 is divided there, ε drops."""
    state = _curve_row_state(spectra, y2_igamma_mode="library",
                             y2_nuclide="Cs-137", y2_line="662.0",
                             y2_eff="0.084")
    assert driver.curve_divides_at(CURVE_100, CS137)
    ig = nuclides.find_line("Cs-137", CS137).intensity_pct / 100.0
    assert _factor(state) == pytest.approx(1 / (T_LIVE * ig), rel=1e-12)
    assert "not divided by ε" not in (driver.y2_preset_note(state) or "")


def test_the_limit_is_the_pipelines(spectra):
    """The edge exactly as the pipeline divides: at e_min and e_max yes,
    just outside and at E <= 0 not — the same as efficiency_divisors."""
    for e, divides in ((100.0, True), (2000.0, True), (99.999, False),
                       (2000.001, False), (0.0, False), (-5.0, False)):
        assert driver.curve_divides_at(CURVE_100, e) is divides, e


def test_without_E_a_divided_y1_is_assumed(spectra):
    """I_γ as a number, no E: the axis cannot check the line and says that
    it assumes y1 divided by ε there. (E outside the curve with the rule
    "raw", A062.)"""
    state = _curve_row_state(spectra, y2_eff="0.084", eff_outside="raw")
    assert _factor(state) == pytest.approx(1 / (T_LIVE * IG), rel=1e-12)
    assert "assumes y1 is divided by ε at the line" in \
        driver.y2_preset_note(state)
    state.set("y2_energy", "59.5")                  # E given: checked
    assert _factor(state) == pytest.approx(1 / (T_LIVE * 0.084 * IG), rel=1e-12)
    assert "not divided by ε at E = 59.5 keV" in driver.y2_preset_note(state)


# --- I_γ in percent below 1 ------------------------------------------------ #
@pytest.mark.parametrize("text, unit, hint", [
    ("0,8", "percent", "I_γ = 0.8 % — meant 80 %?"),
    ("0.5", "percent", "I_γ = 0.5 % — meant 50 %?"),
    ("1", "percent", None), ("80", "percent", None),
    ("0.8", "fraction", None), ("", "percent", None)])
def test_a_percentage_below_1_gets_a_hint(text, unit, hint):
    found = Y.igamma_hint(text, unit)
    assert (None if found is None else str(found)) == hint
    if hint:
        assert "gemeint" in found.text("de")


def test_the_percentage_below_1_is_taken_with_a_hint(spectra):
    state = _activity(spectra[:1], y2_igamma="0,8")
    assert _factor(state) == pytest.approx(1 / (T_LIVE * EPS * 0.008),
                                           rel=1e-12)
    assert "meant 80 %?" in driver.y2_preset_note(state)
    assert "meant 80 %?" in driver.y2_status(state)[1]
    state.set("y2_igamma", "85.1")
    assert driver.y2_preset_note(state) is None


def test_no_spectrum_no_preset(spectra):
    state = _state([], rows=[], y2_mode="rate")
    assert _problem(state).key == "msg.core.y2p.no_spectrum"
    assert driver.y2_preset_note(state) is None


def test_an_unusable_preset_gives_a_plot_and_a_note(spectra):
    state = _activity(spectra, y2_igamma="")
    cmds = driver.build_gp_commands(state, "d.csv")
    assert not [c for c in cmds if c.startswith("set y2tics nomirror (")]
    assert "I_γ" in driver.y2_note(state)


# =========================================================================== #
# the engines
# =========================================================================== #
def _tics(cmds):
    tics = [c for c in cmds if c.startswith("set y2tics nomirror (")]
    assert len(tics) == 1, cmds
    return [(float(label), float(pos)) for label, pos in
            re.findall(r'"([^"]*)" ([-+0-9.eE]+)', tics[0])]


@pytest.mark.parametrize("unit", ["Bq", "kBq"])
def test_gnuplot_shows_the_activity(spectra, unit):
    state = _activity(spectra, y2_activity_unit=unit)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert 'set y2label "Activity [%s]" textcolor rgb "#000000"' % unit in cmds
    k = 1 / (T_LIVE * EPS * IG) / (1e3 if unit == "kBq" else 1.0)
    tics = _tics(cmds)
    assert len(tics) >= 3
    for value, pos in tics:                 # a round activity at its height
        assert value == pytest.approx(k * pos, rel=1e-6, abs=1e-12)


def test_the_label_in_german_and_an_own_label(spectra):
    state = _state(spectra, y2_mode="rate")
    i18n.set_language("de")
    try:
        cmds = driver.build_gp_commands(state, "d.csv")
    finally:
        i18n.set_language("en")
    assert any(c.startswith('set y2label "Zählrate [1/s]"') for c in cmds)
    state.set("y2label_auto", False)
    state.set("y2label", "R")
    cmds = driver.build_gp_commands(state, "d.csv")
    assert any(c.startswith('set y2label "R"') for c in cmds)


@needs_gnuplot
def test_gnuplot_renders_the_activity(spectra, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = _activity(spectra, outputradio="png", displayroi=True)
    runs = []
    real = plotting.run_script

    def run(cmds, **k):
        proc = real(cmds, **k)
        runs.append(proc)
        return proc
    monkeypatch.setattr(plotting, "run_script", run)
    for path in plotting.plot_to_file(state):
        with open(path, "rb") as f:
            assert f.read(4) == b"\x89PNG"
    _no_gnuplot_error(runs[-1])


def test_matplotlib_shows_the_activity(spectra):
    pytest.importorskip("matplotlib")
    from tests.test_y2_transform_mpl import _check, _figure, _sec_y, _ticks
    state = _activity(spectra, plot_engine="matplotlib")
    fig = _figure(state)
    sec = _sec_y(fig.axes[0])
    assert sec is not None and sec.get_ylabel() == "Activity [Bq]"
    scale, _problem = driver.y2_scale(state)
    assert scale.factor == pytest.approx(1 / (T_LIVE * EPS * IG))
    _check(scale, _ticks(sec))


# =========================================================================== #
# the automation
# =========================================================================== #
def test_the_automation_draws_the_activity(tmp_path, spectra):
    """"Auto gp-export" with the keys the window stores: the activity axis
    with its label and round values at their height."""
    cfg = str(tmp_path / "cfg" / "plotConfig.json")
    os.makedirs(os.path.dirname(cfg))
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump({"config1": [{"file_path": "", "button_color": None}],
                   "config2": [dict(DEFAULTS, automation_var="Auto gp-export",
                                    outputname=str(tmp_path / "auto"),
                                    outputradio="png", roicolor="#ff0000",
                                    y2_mode="activity", y2_eff="0,02",
                                    y2_igamma="0.8",
                                    y2_igamma_unit="fraction",
                                    y2_activity_unit="kBq",
                                    showy2=True, mpl_usetex=False)]}, f)
    env = dict(os.environ, PLOTSPE_CONFIG=cfg, QT_QPA_PLATFORM="offscreen",
               PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, os.path.join(REPO, "plotSPE.py"),
                           spectra[0]], env=env, cwd=str(tmp_path),
                          capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr
    written = [n for n in os.listdir(str(tmp_path)) if n.startswith("auto")
               and n.endswith(".gp")]
    assert written, os.listdir(str(tmp_path))
    with open(str(tmp_path / written[0]), encoding="utf-8") as f:
        text = f.read()
    assert 'set y2label "Activity [kBq]"' in text
    k = 1 / (T_LIVE * EPS * IG * 1e3)
    tics = _tics(text.splitlines())
    assert len(tics) >= 3
    for value, pos in tics:
        assert value == pytest.approx(k * pos, rel=1e-6, abs=1e-12)
