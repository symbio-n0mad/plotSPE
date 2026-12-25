"""The second y axis as a conversion of the first (A059) — the core
(formula, scale, monotony, ticks, the y range gnuplot shows), the settings,
the gnuplot command lists, real gnuplot runs, the persistent interactive
gnuplot and the automation.

The matplotlib engine is in ``test_y2_transform_mpl.py``, the dialog and the
spectrum table in ``test_y2_transform_gui.py``. Real gnuplot runs are skipped
without gnuplot; everything runs in ``tmp_path`` and the hermetic config of
``conftest.py``."""
import json
import math
import os
import re
import subprocess
import sys
import warnings

import numpy as np
import pytest

import plotSPE as P
from plotspe import i18n
from plotspe.core import axis_transform as T
from plotspe.core import configfile
from plotspe.core.gnuplot_backend import gp, run_script
from plotspe.core.gnuplot_script import (
    Y2_CONVERSION_RESET_COMMANDS, Y2_RESET_COMMANDS, custom_sets_autoscale)
from plotspe.gui_modern import driver, plotting
from plotspe.gui_modern.state import GuiState

from tests.test_efficiency_per_spectrum import MATRIX, _harness_state
from tests.test_second_x_axis import (
    _FakeGp, _no_gnuplot_error, _row, _state, _write_spe, needs_gnuplot)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULTS = P.EXTRA_CONFIG[0]
Y2_KEYS = ("y2_mode", "y2_factor", "y2_offset", "y2_formula", "y2label_auto")
#: the example of the wish: 7·√y / sin y
EXAMPLE = "7*sqrt(y)/sin(y)"


@pytest.fixture
def spectra(tmp_path):
    a = _write_spe(str(tmp_path / "syn1.spe"), 4096, (0.0, 0.7, 1e-5))
    b = _write_spe(str(tmp_path / "syn2.spe"), 2048, (-0.3, 1.4, 0.0), peak=0.6)
    return a, b


def _formula(text):
    return T.Y2Scale(T.FORMULA, formula=T.parse_formula(text))


# =========================================================================== #
# the formula
# =========================================================================== #
@pytest.mark.parametrize("text, key, pos", [
    ("y.real", "msg.core.y2.not_allowed", 1),
    ("().__class__", "msg.core.y2.not_allowed", 1),
    ("__import__('os')", "msg.core.y2.unknown_function", 1),
    ("lambda y: y", "msg.core.y2.not_allowed", 1),
    ("x + 1", "msg.core.y2.unknown_name", 1),
    ("2*Y", "msg.core.y2.unknown_name", 3),
    ("atan(y, 2)", "msg.core.y2.one_argument", 1),
    ("sin(y=1)", "msg.core.y2.one_argument", 1),
    ("sin(*y)", "msg.core.y2.one_argument", 1),
    ("sinus(y)", "msg.core.y2.unknown_function", 1),
    ("y + sin", "msg.core.y2.call_needed", 5),
    ("y(2)", "msg.core.y2.not_a_function", 1),
    ("[y][0]", "msg.core.y2.not_allowed", 1),
    ("'y'", "msg.core.y2.not_allowed", 1),
    ("y if y else 1", "msg.core.y2.not_allowed", 1),
    ("y < 2", "msg.core.y2.not_allowed", 1),
    ("y % 2", "msg.core.y2.not_allowed", 1),
    ("1j * y", "msg.core.y2.not_allowed", 1),
    ("True + y", "msg.core.y2.not_allowed", 1),
    ("y +* 2", "msg.core.y2.syntax", 4),
    ("(y + 1", "msg.core.y2.syntax", 1),
    ("2 * y +", "msg.core.y2.syntax", 8),
    ("1" + "0" * 400 + ".0 * y", "msg.core.y2.number", 1),
    ("", "msg.core.y2.empty", None),
    ("   ", "msg.core.y2.empty", None),
])
def test_the_white_list_refuses_with_a_text(text, key, pos):
    """Attributes, imports, lambda, subscripts, strings, comparisons,
    unknown names, two arguments, broken syntax: a FormulaError whose
    message names the problem and the place (1-based) — never run."""
    with pytest.raises(T.FormulaError) as err:
        T.parse_formula(text)
    msg = err.value.args[0]
    assert msg.key == key
    assert err.value.position == pos
    if pos is not None:
        assert str(pos) in str(msg)
    assert "{" not in i18n.shown(err.value, "de")


def test_the_error_texts_say_what_to_do():
    with pytest.raises(T.FormulaError) as err:
        T.parse_formula("2*x")
    assert "the variable is called y" in str(err.value)
    assert "die Variable heißt y" in i18n.shown(err.value, "de")
    assert "Stelle 3" in i18n.shown(err.value, "de")
    with pytest.raises(T.FormulaError) as err:
        T.parse_formula("atan(y, 2)")
    assert "exactly one argument" in str(err.value)
    with pytest.raises(T.FormulaError) as err:
        T.parse_formula("sinus(y)")
    assert "sqrt, exp, ln, log, log10" in str(err.value)


_REFERENCE = {
    "sqrt": math.sqrt, "exp": math.exp, "ln": math.log, "log": math.log,
    "log10": math.log10, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh, "abs": abs,
}


@pytest.mark.parametrize("name", sorted(T.FUNCTIONS))
def test_every_function_at_its_points(name):
    """Each function of the list against Python's math, at points inside
    its domain; ``log`` is the natural logarithm."""
    assert set(_REFERENCE) == set(T.FUNCTIONS)
    points = [0.1, 0.25, 0.5, 0.9] if name in ("asin", "acos") else \
        [0.1, 0.5, 1.0, 2.5, 7.0]
    f = T.parse_formula("%s(y)" % name)
    got = f(np.array(points))
    for p, v in zip(points, got):
        assert v == pytest.approx(_REFERENCE[name](p), rel=1e-12), (name, p)
    assert float(f(-3.0)) == pytest.approx(3.0) if name == "abs" else True


@pytest.mark.parametrize("text, y, expected", [
    ("2^10", 0.0, 1024.0), ("y^2", 3.0, 9.0), ("y**2", 3.0, 9.0),
    ("2^3^2", 0.0, 512.0), ("-y^2", 3.0, -9.0), ("(-y)^2", 3.0, 9.0),
    ("1,5*y", 2.0, 3.0), ("sqrt(2,25)", 0.0, 1.5), ("y/4,0", 2.0, 0.5),
    ("pi", 0.0, math.pi), ("e^1", 0.0, math.e), ("log(e)", 0.0, 1.0),
    ("log10(1000)", 0.0, 3.0), ("7*sqrt(y)/sin(y)", 2.0,
                                7 * math.sqrt(2.0) / math.sin(2.0)),
    ("  0.5 * y + 3  ", 10.0, 8.0), ("1_000 * y", 2.0, 2000.0),
])
def test_values_powers_and_the_decimal_comma(text, y, expected):
    assert float(T.parse_formula(text)(y)) == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize("text, y", [
    ("sqrt(y)", -1.0), ("1/y", 0.0), ("log(y)", 0.0), ("ln(y)", -2.0),
    ("log10(y)", -1.0), ("asin(y)", 2.0), ("acos(y)", -1.5),
    ("exp(y)", 1000.0), ("y^0,5", -4.0), ("1/(1/y)", 0.0),
    ("tan(y) * 0 + 1/(y - 2)", 2.0),
])
def test_nan_instead_of_an_exception_and_no_warnings(text, y):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        value = T.parse_formula(text)(np.array([y, 1.0]))
    assert math.isnan(value[0])


def test_the_labels_of_the_formula():
    f = T.parse_formula(EXAMPLE)
    assert f.label() == "7·sqrt(y)/sin(y)"
    assert T.parse_formula("2*pi*log10(y)").label() == "2·pi·log_{10}(y)"
    assert f.label("matplotlib") == r"$\frac{7 \cdot \sqrt{y}}{\sin\left(y\right)}$"
    assert T.parse_formula("y^2 + 1").label() == "y^{2} + 1"
    assert T.parse_formula("2*(y-1)").label() == "2·(y - 1)"
    assert T.parse_formula("y-(1-y)").label() == "y - (1 - y)"
    assert T.scale_of("linear", "0,5", "3").label() == "0.5·y + 3"
    assert T.scale_of("linear", "1", "-2").label() == "y - 2"
    assert T.scale_of("linear", "-1", "0").label("matplotlib") == "$-y$"


# =========================================================================== #
# the mode, factor and offset
# =========================================================================== #
@pytest.mark.parametrize("value, expected", [
    ("spectra", "spectra"), ("linear", "linear"), (" Formula ", "formula"),
    ("", "spectra"), ("lin", "spectra"), (None, "spectra"), (2, "spectra"),
    (True, "spectra"), (["formula"], "spectra")])
def test_the_mode_is_hardened(value, expected):
    assert T.y2_mode_of(value) == expected
    template = {"config1": [], "config2": [dict(DEFAULTS, y2_mode=value)]}
    assert configfile.usable_parts(template, DEFAULTS)[1][0]["y2_mode"] == expected
    assert configfile.merge_config({}, template, DEFAULTS)["config2"][0][
        "y2_mode"] == expected


@pytest.mark.parametrize("factor, offset", [("0", "0"), ("", "0"), ("abc", "1"),
                                            ("2", "x"), ("nan", "0")])
def test_a_factor_of_zero_or_no_number_is_refused(factor, offset):
    with pytest.raises(T.FormulaError):
        T.scale_of("linear", factor, offset)


def test_defaults_and_an_old_config():
    assert DEFAULTS["y2_mode"] == "spectra"
    assert DEFAULTS["y2_factor"] == "1" and DEFAULTS["y2_offset"] == "0"
    assert DEFAULTS["y2_formula"] == "" and DEFAULTS["y2label_auto"] is True
    old = {k: v for k, v in DEFAULTS.items() if k not in Y2_KEYS}
    merged = configfile.merge_config({}, {"config1": [], "config2": [old]},
                                     DEFAULTS)["config2"][0]
    for key in Y2_KEYS:
        assert merged[key] == DEFAULTS[key]
    state = GuiState(rows=[], settings=old)
    assert driver.y2_is_conversion(state) is False


# =========================================================================== #
# the inverse
# =========================================================================== #
_INVERSES = [
    (T.scale_of("linear", "2.5", "3"), 0.0, 1200.0, False),
    (T.scale_of("linear", "-0.5", "100"), -50.0, 800.0, False),
    (T.scale_of("linear", "-3", "0"), 1.0, 1e5, True),
    (_formula("sqrt(y)"), 0.0, 1000.0, False),
    (_formula("1/y"), 1.0, 1e4, True),
    (_formula("-log10(y)"), 0.01, 1e5, True),
    (_formula("exp(y/100)"), -200.0, 300.0, False),
    (_formula("7*sqrt(y)/sin(y)"), 1.2, 3.0, False),
    (_formula("acos(y/2000)"), -1500.0, 1999.0, False),
]


@pytest.mark.parametrize("scale, lo, hi, logy", _INVERSES)
def test_to_y1_inverts_to_y2(scale, lo, hi, logy):
    """to_y1(to_y2(y)) = y to 1e-9 — rising and falling f, linear and log
    y, a negative factor included."""
    axis = scale.on(lo, hi, logy)
    assert axis.ok
    ys = (np.logspace(math.log10(lo), math.log10(hi), 37) if logy
          else np.linspace(lo, hi, 37))
    for y in ys:
        v = axis.to_y2(float(y))
        back = axis.to_y1(v)
        assert back == pytest.approx(float(y), rel=1e-9, abs=1e-9 * (hi - lo)), y
        assert scale.to_y1(v, lo, hi, logy) == pytest.approx(back)


def test_to_y1_outside_the_values_is_none():
    axis = _formula("sqrt(y)").on(0.0, 100.0)
    assert axis.to_y1(11.0) is None and axis.to_y1(-1.0) is None
    assert T.scale_of("linear", "2", "0").on(0, 10).to_y1(21.0) is None


# =========================================================================== #
# monotony
# =========================================================================== #
def _turn_of_the_example():
    """The minimum of 7√y/sin y: f' = 0 where sin y = 2y·cos y — found by
    bisection here, independently of the program."""
    a, b = 1.0, 1.5
    for _ in range(80):
        m = 0.5 * (a + b)
        if math.sin(m) - 2 * m * math.cos(m) < 0:
            a = m
        else:
            b = m
    return a


def test_the_example_on_1_to_3_turns():
    """7√y/sin y falls on [1, 1.166] and rises after it — so on [1, 3] it
    is NOT monotonic (the wish guessed it would be); the message names the
    turning point."""
    turn = _turn_of_the_example()
    assert 1.16 < turn < 1.17
    f = T.parse_formula(EXAMPLE)
    assert float(f(1.0)) > float(f(turn)) < float(f(3.0))
    axis = _formula(EXAMPLE).on(1.0, 3.0)
    assert not axis.ok
    assert axis.problem.key == "msg.core.y2.turns"
    assert float(axis.problem.values["at"]) == pytest.approx(turn, abs=0.005)
    assert "narrow the y range" in str(axis.problem)
    assert T.y2_tics(_formula(EXAMPLE), 1.0, 3.0) == []


def test_the_example_rises_after_its_turn():
    axis = _formula(EXAMPLE).on(1.2, 3.0)
    assert axis.ok and axis.increasing and axis.problem is None


def test_the_example_on_1_to_4_has_a_pole_at_pi():
    axis = _formula(EXAMPLE).on(1.0, 4.0)
    assert not axis.ok
    assert axis.problem.key == "msg.core.y2.pole"
    assert float(axis.problem.values["at"]) == pytest.approx(math.pi, abs=0.01)
    assert "pole" in str(axis.problem)
    assert "Polstelle" in axis.problem.text("de")


@pytest.mark.parametrize("text, lo, hi, key", [
    ("y^2", -10.0, 10.0, "msg.core.y2.turns"),
    ("tan(y)", 0.0, 3.0, "msg.core.y2.pole"),
    ("1/(y-0.3)", -1.0, 1.0, "msg.core.y2.pole"),
    ("1/y", -1.0, 1.0, "msg.core.y2.gap"),
    ("tanh(y)", 0.0, 100.0, "msg.core.y2.constant"),
    ("sqrt(y-200)", 0.0, 100.0, "msg.core.y2.undefined"),
    ("sin(y)", 0.0, 10.0, "msg.core.y2.turns"),
])
def test_not_monotonic_means_no_axis_and_a_reason(text, lo, hi, key):
    axis = _formula(text).on(lo, hi)
    assert not axis.ok
    assert axis.problem.key == key
    assert T.y2_tics(_formula(text), lo, hi) == []


def test_sqrt_from_minus_5_has_ticks_only_from_0():
    """No tick below y = 0, where √y is undefined. The 0 at the edge gives
    way to the 2 it crowded out (0, 4, 6 … would read as "2 is missing"),
    and the wide stretch between 8 and 10 … between 6 and 8 gets a tick."""
    axis = _formula("sqrt(y)").on(-5.0, 100.0)
    assert axis.ok and axis.defined[0] == 0.0
    tics = T.y2_tics(_formula("sqrt(y)"), -5.0, 100.0)
    assert all(pos >= 0.0 for pos, _ in tics)
    assert [label for _, label in tics] == ["2", "4", "6", "8", "9", "10"]
    _check_labels(_formula("sqrt(y)"), tics)


# =========================================================================== #
# ticks
# =========================================================================== #
def _check_labels(scale, tics, rel=1e-9):
    assert tics == sorted(tics)
    for pos, label in tics:
        assert float(label) == pytest.approx(scale.to_y2(pos), rel=rel, abs=1e-9)


@pytest.mark.parametrize("factor, offset", [("0.5", "3"), ("-2", "0"),
                                            ("37", "-1000"), ("1e-3", "0")])
def test_factor_ticks_are_round_values_at_their_height(factor, offset):
    scale = T.scale_of("linear", factor, offset)
    tics = T.y2_tics(scale, 0.0, 1200.0)
    assert 4 <= len(tics) <= 12
    _check_labels(scale, tics)
    values = [float(label) for _, label in tics]
    steps = {round(b - a, 9) for a, b in zip(values, values[1:])}
    assert len(steps) == 1                          # evenly spaced
    step = steps.pop()
    assert abs(step) / 10 ** math.floor(math.log10(abs(step))) in (1, 2, 5)


def test_log_y_ticks_are_1_2_5_per_decade():
    scale = T.scale_of("linear", "2", "0")
    tics = T.y2_tics(scale, 1.0, 1e5, logy=True)
    _check_labels(scale, tics)
    for _, label in tics:
        mant = float(label) / 10 ** math.floor(math.log10(float(label)))
        assert round(mant, 9) in (1.0, 2.0, 5.0)
    falling = T.scale_of("linear", "-2", "0")
    tics = T.y2_tics(falling, 1.0, 1e5, logy=True)
    assert len(tics) >= 4
    _check_labels(falling, tics)


@pytest.mark.parametrize("text, lo, hi, logy", [
    ("sqrt(y)", 0.0, 10000.0, False), ("sqrt(y)", 10.0, 10000.0, True),
    (EXAMPLE, 1.2, 3.0, False), ("log(y)", -5.0, 100.0, False),
    ("1/y", 1.0, 1e4, True), ("1000/y", 10.0, 1000.0, False)])
def test_formula_ticks_lie_at_their_height(text, lo, hi, logy):
    scale = _formula(text)
    tics = T.y2_tics(scale, lo, hi, logy)
    assert len(tics) >= 3, tics
    _check_labels(scale, tics, rel=1e-7)
    gap = 1.0 / 16.0
    t = ((lambda y: (math.log10(y) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)))
         if logy else (lambda y: (y - lo) / (hi - lo)))
    for (a, _), (b, _) in zip(tics, tics[1:]):
        assert t(b) - t(a) >= gap * 0.999 or logy


def _gaps(scale, lo, hi, logy, tics):
    """The stretches of the axis without a tick, as parts of its height:
    between neighbouring ticks and from the ends of where f is defined."""
    axis = scale.on(lo, hi, logy)
    t = ((lambda y: (math.log10(y) - math.log10(lo))
          / (math.log10(hi) - math.log10(lo))) if logy
         else (lambda y: (y - lo) / (hi - lo)))
    edges = ([t(axis.defined[0])] + [t(pos) for pos, _ in tics]
             + [t(axis.defined[1])])
    return [b - a for a, b in zip(edges, edges[1:])]


@pytest.mark.parametrize("text, lo, hi, logy", [
    ("1000/y", 20.0, 1200.0, False), ("sqrt(y)", 0.0, 1200.0, False),
    ("y^2", 0.0, 1200.0, False), ("ln(y)", 1.0, 1200.0, False),
    ("exp(y/300)", 0.0, 1200.0, False), (EXAMPLE, 1.2, 3.0, False),
    ("1000/y", 10.0, 1e4, True), ("sqrt(y)", 1.0, 1e4, True),
    ("y^2", 1.0, 1e4, True), ("ln(y)", 2.0, 1e4, True)])
def test_formula_ticks_cover_the_height(text, lo, hi, logy):
    """A curved f must not leave most of the axis empty: 1000/y on a
    linear axis had ticks only in its lowest sixth (50, 10, 5). No
    stretch without a tick is wider than a third of the height, the ticks
    stay apart (1/16) and every label is f at its height."""
    scale = _formula(text)
    tics = T.y2_tics(scale, lo, hi, logy)
    gaps = _gaps(scale, lo, hi, logy, tics)
    assert max(gaps) <= 1.0 / 3.0, (gaps, tics)
    assert min(gaps[1:-1]) >= 1.0 / 16.0 * 0.999, tics
    assert len({label for _, label in tics}) == len(tics)      # no doubles
    _check_labels(scale, tics, rel=1e-7)


@pytest.mark.parametrize("text, factor", [("2*y + 1", None), ("y/4 - 3", None),
                                          (None, "0,5")])
def test_a_linear_f_keeps_its_evenly_spaced_ticks(text, factor):
    """Filling wide stretches leaves a linear f alone: its ticks are the
    evenly spaced values of the step rule, as before."""
    scale = (_formula(text) if text else T.scale_of("linear", factor, "3"))
    tics = T.y2_tics(scale, 0.0, 1200.0)
    values = [float(label) for _, label in tics]
    steps = {round(b - a, 9) for a, b in zip(values, values[1:])}
    assert len(steps) == 1, tics


def test_sqrt_shows_5_next_to_the_steep_end():
    """√y on 0 … 1200: 0 and 5 sit too close (y = 0 and 25), and the 0
    pushed out the 5 — 0, 10, 15 … reads as "5 is missing". The end tick
    gives way: 5, 10, 15 … 30, one step throughout."""
    tics = T.y2_tics(_formula("sqrt(y)"), 0.0, 1200.0)
    assert [label for _, label in tics] == ["5", "10", "15", "20", "25", "30"]
    _check_labels(_formula("sqrt(y)"), tics)


# =========================================================================== #
# ticks: never wrong, never stuck (any formula, any range)
# =========================================================================== #
def _in_child(code, stdin="", timeout=120):
    """*code* in a fresh Python with the repository on its path. A case
    that hangs is stopped there (faulthandler), the whole run after
    *timeout* — a test here can never hang the test run."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8",
               PYTHONPATH=REPO + os.pathsep + os.environ.get("PYTHONPATH", ""))
    try:
        return subprocess.run([sys.executable, "-c", code], input=stdin,
                              capture_output=True, text=True, encoding="utf-8",
                              timeout=timeout, env=env, cwd=REPO)
    except subprocess.TimeoutExpired:
        pytest.fail("did not end within %d s" % timeout)


def _half_digit(label):
    """Half a unit of the last digit *label* shows ("1.5e6": 5e4)."""
    mant, _, exp = label.partition("e")
    decimals = len(mant.split(".")[1]) if "." in mant else 0
    return 0.5 * 10.0 ** ((int(exp) if exp else 0) - decimals)


def _sound(text, lo, hi, tics, logy=False):
    """Why the ticks of f = *text* on lo..hi are wrong, or []: a label
    that is not f at its position (to its shown digits), a position off
    the range or out of order, a label twice, two ticks closer than 1/16
    of the axis height (log space on a log axis) — labels on top of
    each other."""
    f = T.parse_formula(text)
    bad = []
    for pos, label in tics:
        value = float(f(pos))
        if not (math.isfinite(value) and abs(value - float(label)) <= _half_digit(label)):
            bad.append("%s at y = %r where f = %r" % (label, pos, value))
        if not min(lo, hi) <= pos <= max(lo, hi):
            bad.append("%r off the range" % pos)
    positions = [p for p, _ in tics]
    if any(b <= a for a, b in zip(positions, positions[1:])):
        bad.append("positions not rising")
    labels = [lbl for _, lbl in tics]
    if len(set(labels)) != len(labels):
        bad.append("a label twice: %s" % labels)
    if logy:
        place = [(math.log10(p) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))
                 for p in positions]
    else:
        place = [(p - lo) / (hi - lo) for p in positions]
    close = [(a, b) for a, b in zip(place, place[1:]) if b - a < 1.0 / 16 - 1e-9]
    if close:
        bad.append("ticks closer than 1/16: %s" % labels)
    return bad


_WORKER = r'''
import faulthandler, json, sys, time
from plotspe.core import axis_transform as T
for text, lo, hi, logy in json.loads(sys.stdin.read()):
    print(json.dumps({"case": [text, lo, hi, logy]}), flush=True)
    faulthandler.dump_traceback_later(10, exit=True)
    start = time.perf_counter()
    try:
        scale = T.Y2Scale(T.FORMULA, formula=T.parse_formula(text))
        tics, why = T.y2_tics_why(scale, lo, hi, logy)
        error, why = None, (str(why) if why is not None else None)
    except Exception as exc:
        tics, why, error = [], None, repr(exc)
    took = time.perf_counter() - start
    try:
        axis = scale.on(lo, hi, logy)
        ok = bool(axis.ok)
        t = T._axis_t(axis)
        height = abs(t(axis.defined[1]) - t(axis.defined[0])) if ok else 0.0
    except Exception:
        ok, height = False, 0.0
    faulthandler.cancel_dump_traceback_later()
    print(json.dumps({"tics": tics, "took": took, "error": error, "ok": ok,
                      "why": why, "height": height}), flush=True)
'''


def _ticks_in_child(cases, timeout=120):
    """y2_tics for each `(formula, lo, hi, logy)` in a fresh Python:
    `[(case, tics, seconds, error, details)]` — details: `ok` (the axis
    is usable), `why` (the reason for no ticks), `height` (of the axis
    where f is defined, 0…1) — or a failed test naming the case
    that hung or crashed the interpreter."""
    proc = _in_child(_WORKER, json.dumps(cases), timeout)
    lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    if proc.returncode != 0:
        last = [ln["case"] for ln in lines if "case" in ln][-1:]
        pytest.fail("stopped at %s:\n%s" % (last, proc.stderr[-2000:]))
    out = []
    for head, body in zip(lines[::2], lines[1::2]):
        out.append((tuple(head["case"]), [tuple(tc) for tc in body["tics"]],
                    body["took"], body["error"], body))
    assert len(out) == len(cases)
    return out


#: typical and nasty formulas (the mean ones overflow, flatten out, span
#: hundreds of decades) …
_PROPERTY_FORMULAS = [
    "y", "-3*y+7", "y^2", "y^3", "0.001*y^2", "sqrt(y)", "ln(y)", "log10(y)",
    "1000/y", "1/y^2", "1+1e-10*y", "exp(y/10)", "exp(y)", "10^y", "tanh(y/50)", "1e-12*y",
    "1e12*y", EXAMPLE]
#: … on linear and log ranges: wide, narrow, a zoom, negative, across 0
_PROPERTY_RANGES = [
    (0.0, 1200.0, False), (100.0, 110.0, False), (1000.0, 1000.5, False),
    (100000.0, 100000.5, False), (-500.0, -10.0, False), (-100.0, 100.0, False),
    (1.2, 3.0, False), (0.0, 1e6, False),
    (1.0, 1e5, True), (0.1, 1e4, True), (10.0, 20.0, True), (1e-3, 1.0, True),
    (1.0, 1e4, True), (1.0, 1.001, True), (0.5, 2e4, True), (1000.0, 1000.01, True)]


def test_ticks_of_any_formula_on_any_range_are_sound_and_quick():
    """Every formula × every range (lin and log): y2_tics ends within
    0.5 s, raises nothing, and each label is f at its position to the
    digits it shows, positions on the range and rising, no label twice,
    no two ticks closer than 1/16 of the axis height; where the axis is
    usable (f strictly monotonic there, defined on at least a quarter of
    the height), at least two ticks or none with a reason — no ticks at
    all would pass every other check.
    Run in a fresh Python per batch — a hang there cannot hang the test."""
    cases = [(f, lo, hi, logy) for f in _PROPERTY_FORMULAS
             for lo, hi, logy in _PROPERTY_RANGES]
    failures = []
    for case, tics, took, error, info in _ticks_in_child(cases):
        text, lo, hi, logy = case
        why = _sound(text, lo, hi, tics, logy)
        if info["ok"] and info["height"] >= 0.25 and len(tics) < 2                 and not (not tics and info["why"]):
            why.append("usable axis, %d tick(s): %s" % (len(tics), tics))
        if info["ok"] and not tics and not info["why"]:
            why.append("no ticks and no reason")
        if error:
            why.append(error)
        if took > 0.5:
            why.append("took %.2f s" % took)
        if why:
            failures.append((case, why))
    assert not failures, failures[:10]


def test_an_overflowing_formula_ends_quickly_without_an_exception():
    """exp(y) and 10^y on an ordinary y range overflow above y ≈ 709 resp.
    308: the ticks end at once (they used to loop for ever at the float
    limit, and exp(y) on a log axis raised OverflowError) — with ticks
    where f is still a number."""
    results = _ticks_in_child([("exp(y)", 0.0, 1200.0, False),
                               ("10^y", 0.0, 1200.0, False),
                               ("exp(y)", 1.0, 1e4, True),
                               ("10^y", 1.0, 1e4, True)], timeout=60)
    for (text, lo, hi, logy), tics, took, error, _ in results:
        assert error is None and took < 0.5, (text, error, took)
        assert tics and not _sound(text, lo, hi, tics, logy), (text, tics)


_STEP_RULE_IN_CHILD = r'''
import faulthandler, math
faulthandler.dump_traceback_later(10, exit=True)
from plotspe.core import units
top = 1.7976931348623157e308
for decades in (False, True):
    tics = units.value_tics([1.0, top], lambda v: v if 1.0 <= v <= top else None,
                            lambda x: math.log10(x) / math.log10(top), decades=decades)
    assert tics and all(math.isfinite(x) for x, _ in tics), tics
    print("ok", decades, len(tics))
'''


def test_the_step_rule_ends_at_the_float_limit():
    """Values up to the largest float: the evenly spaced steps and the
    decades both end (the step loop never reached its top, 10^309 raised
    OverflowError)."""
    proc = _in_child(_STEP_RULE_IN_CHILD, timeout=60)
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert proc.stdout.count("ok ") == 2, proc.stdout


_PLOT_IN_CHILD = r'''
import faulthandler, sys
faulthandler.dump_traceback_later(30, exit=True)
from tests.test_second_x_axis import _row, _state, _write_spe
from plotspe.gui_modern import driver
a = _write_spe(sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read().strip(), 4096, (0.0, 0.7, 1e-5))
for formula, logy in (("exp(y)", False), ("10^y", False), ("exp(y)", True)):
    state = _state([_row(a)], showy2=True, y2_mode="formula", y2_formula=formula,
                   logcheck=logy)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert cmds[-1].startswith("plot "), cmds[-1]
    print("ok", formula, logy, driver.y2_note(state))
'''


def test_a_plot_with_an_overflowing_formula_is_drawn(tmp_path):
    """The whole command list for such a formula, in a fresh Python with
    a time limit: it is built (and quickly)."""
    proc = _in_child(_PLOT_IN_CHILD, str(tmp_path / "s.spe"), timeout=90)
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert proc.stdout.count("ok ") == 3, proc.stdout


def test_a_failure_in_the_ticks_means_no_axis_and_a_note(spectra, monkeypatch):
    """Whatever goes wrong computing the ticks (here: the tick rule
    raises), the plot is drawn without the second y axis and the status
    bar says so — gnuplot and matplotlib."""
    from plotspe.core import units
    from plotspe.core import mpl_backend

    def broken(*args, **kwargs):
        raise ValueError("broken tick rule")
    monkeypatch.setattr(units, "value_tics", broken)
    scale = _formula("sqrt(y)")
    assert T.y2_tics(scale, 0.0, 1200.0) == []
    tics, why = T.y2_tics_why(scale, 0.0, 1200.0)
    assert tics == [] and why.key == "msg.core.y2.no_ticks"
    state = _conv(spectra, y2_mode="formula", y2_formula="sqrt(y)")
    cmds = driver.build_gp_commands(state, "d.csv")
    assert cmds[-1].startswith("plot ") and "unset y2tics" in cmds
    assert driver.y2_note(state).startswith("Second y axis not drawn")
    assert "no tick marks" in driver.y2_note(state)
    good, text = driver.y2_status(state)
    assert not good and "no tick marks" in text
    fig = mpl_backend._build_figure(driver.build_plot_series(state))
    fig.canvas.draw()


def test_a_failure_while_checking_f_means_no_axis_and_a_note(spectra, monkeypatch):
    """The same when checking f on the range fails, and when the whole
    conversion cannot be worked out: the plot is still drawn."""
    def broken(self, *args, **kwargs):
        raise RuntimeError("broken check")
    monkeypatch.setattr(T.Y2Scale, "on", broken)
    state = _conv(spectra, y2_mode="formula", y2_formula="sqrt(y)")
    cmds = driver.build_gp_commands(state, "d.csv")
    assert cmds[-1].startswith("plot ") and "unset y2tics" in cmds
    assert "no tick marks" in driver.y2_note(state)
    monkeypatch.undo()

    def no_curves(*args, **kwargs):
        raise RuntimeError("broken data")
    monkeypatch.setattr(driver, "_y_curves", no_curves)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert cmds[-1].startswith("plot ")
    assert not any(c.startswith("set y2tics nomirror (") for c in cmds)


def test_out_of_time_means_no_axis_and_a_note(spectra, monkeypatch):
    """The ticks ran out of their time budget (a slow computer, an f
    that is very costly) or found no value that fits: no axis, and the
    same note as for any other problem with it — not an axis silently
    left empty."""
    with monkeypatch.context() as m:
        m.setattr(T, "_finished", lambda *args: [])
        tics, why = T.y2_tics_why(_formula("sqrt(y)"), 0.0, 1200.0)
        assert tics == [] and why.key == "msg.core.y2.no_ticks"
    monkeypatch.setattr(T, "_BUDGET_S", -1.0)
    tics, why = T.y2_tics_why(_formula("sqrt(y)"), 0.0, 1200.0)
    assert tics == [] and why.key == "msg.core.y2.no_ticks"
    state = _conv(spectra, y2_mode="formula", y2_formula="sqrt(y)")
    cmds = driver.build_gp_commands(state, "d.csv")
    assert cmds[-1].startswith("plot ") and "unset y2tics" in cmds
    assert "no tick marks" in driver.y2_note(state)
    good, text = driver.y2_status(state)
    assert not good and "no tick marks" in text


def test_the_largest_float_reads_as_a_number():
    """f overflowing on the range: the live hint names its largest value
    as a number (1.798e308), not "inf"."""
    big = 1.7976931348623157e308
    assert T.short_number(big) == "1.798e308"
    assert T.short_number(-big) == "-1.798e308"
    assert T.short_number(1234.5678) == "1235"
    scale = _formula("exp(y)")
    axis = scale.on(0.0, 1200.0, False)
    assert axis.ok
    text = i18n.tr("msg.core.y2.ok_rises", lo=T.short_number(0.0),
              hi=T.short_number(1200.0),
              vlo=T.short_number(axis.value_range()[0]),
              vhi=T.short_number(axis.value_range()[1]))
    assert "inf" not in text and "1.798e308" in text


@pytest.mark.parametrize("text, lo, hi, expected", [
    ("1000/y", 0.0, 1200.0, ["10", "4", "2", "1.5", "1"]),
    ("1000/y", 0.0, 1e6, ["0.02", "0.008", "0.004", "0.002", "0.0015"]),
    ("1/y^2", 0.0, 1200.0, ["2.5e-4", "5e-5", "5e-6", "2e-6", "1e-6"]),
])
def test_a_pole_at_the_edge_leaves_the_ticks_alone(text, lo, hi, expected):
    """f with a pole at y = 0 (the usual autoscaled range from 0) spans
    hundreds of decades — in the lowest pixel. The values over the bulk of
    the axis decide, not the pole: no values per decade, nothing crowded
    there."""
    tics = T.y2_tics(_formula(text), lo, hi)
    assert [lbl for _, lbl in tics] == expected
    assert not _sound(text, lo, hi, tics)


@pytest.mark.parametrize("text, lo, hi, logy", [
    ("10^y", 0.0, 1200.0, False), ("10^y", 20.0, 1200.0, False),
    ("exp(y)", 0.0, 1200.0, False), ("1000/y", 0.0, 1200.0, False),
    ("1/y^3", 0.0, 1e6, False), ("y^-3", 1e-10, 1e10, True)])
def test_no_two_ticks_on_top_of_each_other(text, lo, hi, logy):
    """Whatever a step of the selection gives — evenly spaced values
    crowded into the last pixel before f overflows (10^y used to show
    2e307 … 1.6e308 there) — no two ticks closer than 1/16 of the axis,
    and still at least two."""
    tics = T.y2_tics(_formula(text), lo, hi, logy)
    assert len(tics) >= 2, tics
    assert not _sound(text, lo, hi, tics, logy), tics


def test_of_two_ticks_too_close_the_rounder_stays():
    """The spacing rule itself, as every step of the selection uses it:
    of two ticks closer than 1/16 the rounder value stays (1 before 1.5,
    5 before 2), ticks far enough apart all stay."""
    t = lambda y: y / 100.0
    tics = [(10.0, 1.5), (12.0, 1.0), (50.0, 2.0), (53.0, 5.0), (90.0, 7.0)]
    assert T._spaced(tics, t) == [(12.0, 1.0), (53.0, 5.0), (90.0, 7.0)]
    assert T._spaced([(0.0, 1.0), (50.0, 2.0)], t) == [(0.0, 1.0), (50.0, 2.0)]


def test_an_all_but_constant_f_says_so(spectra):
    """f changes by less than a label can show (1 + 1e-10·y on a narrow
    zoom): no axis and a note, not one lonely label."""
    tics, why = T.y2_tics_why(_formula("1+1e-10*y"), 1000.0, 1000.01, True)
    assert tics == [] and why.key == "msg.core.y2.too_flat"
    assert "1000 … 1000.01" in str(why)


@pytest.mark.parametrize("text, lo, hi, logy, first", [
    ("y^2", 1.0, 1e5, True, (1.0, "1e0")),
    ("y^3", 1.0, 1e5, True, (1.0, "1e0")),
    ("0.001*y^2", 1.0, 1e5, True, (1.0, "1e-3")),
    ("y^2", 0.1, 1e4, True, (0.1, "1e-2")),
])
def test_no_round_value_is_moved_to_an_edge(text, lo, hi, logy, first):
    """f spanning many decades: a round value below f's lowest one is left
    out, not put at the edge (y² on log 1 … 1e5 showed "0.1" at y = 1,
    where f = 1). The edge gets its own round value."""
    tics = T.y2_tics(_formula(text), lo, hi, logy)
    assert tics[0][1] == first[1] and tics[0][0] == pytest.approx(first[0])
    assert not _sound(text, lo, hi, tics, logy)


def test_no_zero_where_f_is_one():
    tics = T.y2_tics(_formula("exp(y/10)"), 0.0, 1200.0)
    assert "0" not in [lbl for _, lbl in tics]
    assert not _sound("exp(y/10)", 0.0, 1200.0, tics)


# =========================================================================== #
# ticks that read well
# =========================================================================== #
@pytest.mark.parametrize("text, lo, hi", [
    ("tanh(y/20)", 200.0, 260.0), ("tanh(y/50)", 250.0, 251.0),
    ("1-exp(-y/50)", 1000.0, 1100.0)])
def test_labels_show_the_digits_they_need(text, lo, hi):
    """f nearly constant on the range: the labels show as many digits as
    the values need — "1, 1, 1, 1, 1" told nothing."""
    tics = T.y2_tics(_formula(text), lo, hi)
    assert len(tics) >= 2, tics
    assert not _sound(text, lo, hi, tics), tics


@pytest.mark.parametrize("text, lo, hi, logy, exponent", [
    ("y^2", 0.0, 1200.0, False, True), ("y^3", 1.0, 1e5, True, True),
    ("1000/y", 1e-3, 1.0, True, True), ("y", 0.0, 1200.0, False, False),
    ("sqrt(y)", 1.0, 1e4, True, False), ("1e12*y", 0.0, 1200.0, False, True)])
def test_one_notation_per_axis(text, lo, hi, logy, exponent):
    """Not "800000" beside "1e6": either every label (but 0) in exponent
    form or none."""
    labels = [lbl for _, lbl in T.y2_tics(_formula(text), lo, hi, logy)]
    assert labels
    assert all(("e" in lbl) == exponent for lbl in labels if lbl != "0"), labels


@pytest.mark.parametrize("text, lo, hi, logy, expected", [
    ("ln(y)", 1.0, 1200.0, False, ["0", "5", "6", "6.2", "6.4", "6.6", "6.8", "7"]),
    ("1000/y", 20.0, 1200.0, False, ["50", "10", "5", "2", "1.5", "1"]),
    ("ln(y)", 2.0, 1e4, True, ["1", "2", "3", "4", "5", "6", "7", "8", "9"]),
    ("log10(y)", 1.0, 1e4, True, ["0", "0.5", "1", "1.5", "2", "2.5", "3", "3.5", "4"]),
])
def test_a_filled_stretch_has_one_step(text, lo, hi, logy, expected):
    """Ticks filled into a wide stretch share one step (ln y: 6, 6.2 … 7,
    not 6, 6.5, 6.8, 7); where no one step fits, the stretch is split at
    a round value (1000/y: 5 | 2, 1.5, 1). ln y and log10 y on a log axis
    are straight lines there: evenly spaced values, not 1, 3, 5, 6, 8."""
    tics = T.y2_tics(_formula(text), lo, hi, logy)
    assert [lbl for _, lbl in tics] == expected
    assert not _sound(text, lo, hi, tics, logy)


# =========================================================================== #
# the y range gnuplot shows
# =========================================================================== #
def test_y_extent_counts_the_x_window_and_zero():
    curves = [([0, 1, 2, 3], [5, 50, 7, 9], False), ([1, 2], [20, -3], True)]
    assert T.y_extent(curves) == (-3, 50)
    assert T.y_extent(curves, 2, 3) == (-3, 9)
    assert T.y_extent(curves, 2.5, 3) == (9, 9)
    assert T.y_extent([([1, 2], [3, 4], True)]) == (0.0, 4.0)
    assert T.y_extent(curves, logy=True) == (5, 50)
    assert T.y_extent(curves, 10, 20) is None


# =========================================================================== #
# command lists
# =========================================================================== #
@pytest.mark.parametrize("name, over, files", MATRIX, ids=[m[0] for m in MATRIX])
def test_spectra_mode_leaves_every_golden_unchanged(tmp_path, monkeypatch, name,
                                                    over, files):
    """All 12 matrix configurations with NON-default conversion settings
    but ``y2_mode = "spectra"`` (and an old config without the keys): not
    one character of the script differs."""
    monkeypatch.chdir(tmp_path)
    plain = _script_in(tmp_path / "a", _harness_state(tmp_path, name, over, files))
    state = _harness_state(tmp_path, name, over, files)
    state.settings.update(y2_mode="spectra", y2_factor="3", y2_offset="7",
                          y2_formula=EXAMPLE, y2label_auto=False)
    assert _script_in(tmp_path / "b", state) == plain
    for key in Y2_KEYS:
        state.settings.pop(key)
    assert _script_in(tmp_path / "c", state) == plain


def _script_in(folder, state):
    """The exported script of *state* (bytes), written in *folder* (the
    same names in every comparison)."""
    folder.mkdir()
    here = os.getcwd()
    os.chdir(str(folder))
    try:
        with open(driver.export_gp(state), "rb") as f:
            return f.read()
    finally:
        os.chdir(here)


def test_spectra_mode_keeps_the_y2_spectra(spectra):
    a, b = spectra
    state = _state([_row(a), _row(b, 2)], y2_formula=EXAMPLE, y2_factor="3")
    cmds = driver.build_gp_commands(state, "d.csv")
    assert "axes x1y2" in cmds[-1]
    assert driver.uses_y2(state) and "set y2tics" in cmds
    assert not any(c.startswith("set y2tics nomirror (") for c in cmds)


def _conv(spectra, rows=None, **kw):
    a, b = spectra
    kw.setdefault("y2_mode", "linear")
    kw.setdefault("y2_factor", "0.5")
    kw.setdefault("y2_offset", "3")
    return _state(rows or [_row(a), _row(b, 2)], showy2=True, **kw)


def _tics_of(cmd):
    return [(float(pos), label) for label, pos in
            re.findall(r'"([^"]*)" ([-+0-9.eE]+)', cmd)]


def test_conversion_puts_every_spectrum_on_y1(spectra):
    """Spectra set to y2: in the conversion mode all on y1 (no ``axes
    x1y2``), the rows and the stored config keep ``y_axis = 2``; back to
    "spectra" restores the y2 plot."""
    state = _conv(spectra)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert not any("axes x1y2" in c for c in cmds)
    assert not driver.uses_y2(state) and not driver.all_on_y2(state)
    assert not driver.y2_grid(state.copy())
    assert [r.y_axis for r in state.rows] == [1, 2]
    config1, _ = state.to_config([], [dict(DEFAULTS)])
    assert [r.get("y_axis") for r in config1][:2] == [1, 2]
    assert [s["y_axis"] for s in driver.build_plot_series(state)["series"]] == [1, 1]
    assert driver.y2_rows_note(state)
    state.set("y2_mode", "spectra")
    assert "axes x1y2" in driver.build_gp_commands(state, "d.csv")[-1]
    assert driver.y2_rows_note(state) is None


def test_the_command_block(spectra):
    state = _conv(spectra)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert "set ytics nomirror" in cmds
    assert 'set y2label "0.5·y + 3" textcolor rgb "#000000"' in cmds
    i = next(k for k, c in enumerate(cmds) if c.startswith("set y2tics nomirror ("))
    assert cmds[i - 2].startswith("set yrange [") and cmds[i - 1].startswith("set y2range [")
    assert cmds[i + 1].startswith("plot ")
    assert cmds[i - 2].split("[")[1] == cmds[i - 1].split("[")[1]
    # gnuplot's autoscale of these spectra (maximum ~1050): the next tick
    assert cmds[i - 2] == "set yrange [0:1200]"
    tics = _tics_of(cmds[i])
    scale = T.scale_of("linear", "0.5", "3")
    _check_labels(scale, tics)
    assert not any("logscale y2" in c for c in cmds)
    log = driver.build_gp_commands(_conv(spectra, logcheck=True), "d.csv")
    assert "set logscale y2" in log
    state.set("y2label_auto", False)
    state.set("y2label", "Activity [Bq]")
    assert 'set y2label "Activity [Bq]" textcolor rgb "#000000"' in \
        driver.build_gp_commands(state, "d.csv")
    state.set("y2tics", False)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert "unset y2tics" in cmds and not any("y2range" in c for c in cmds)


def test_unusable_conversions_give_a_plot_and_a_note(spectra):
    for kw, key in ((dict(y2_mode="formula", y2_formula="2*x"), "unknown_name"),
                    (dict(y2_mode="linear", y2_factor="0"), "factor"),
                    (dict(y2_mode="formula", y2_formula="y^2", yrange1="-100"),
                     "turns")):
        state = _conv(spectra, **kw)
        cmds = driver.build_gp_commands(state, "d.csv")
        assert cmds[-1].startswith("plot ") and "axes x1y2" not in cmds[-1]
        assert not any(c.startswith("set y2tics nomirror (") for c in cmds)
        note = driver.y2_note(state)
        assert note and note.startswith("Second y axis not drawn"), note
        good, text = driver.y2_status(state)
        assert not good and text == note
    good, text = driver.y2_status(_conv(spectra))
    assert good and "rises from" in text


def test_custom_commands_that_set_the_y_axis(spectra):
    for custom in ("set yrange [1:100]", "set logscale y", "set ytics 50",
                   "set autoscale y", "set offsets 0,0,10,0"):
        state = _conv(spectra, customcommands=custom)
        cmds = driver.build_gp_commands(state, "d.csv")
        assert not any("y2tics nomirror (" in c for c in cmds), custom
        assert "set ytics nomirror" not in cmds
        assert driver.y2_note(state) == i18n.tr("msg.core.y2.custom")
    for custom in ("# set yrange [1:100]", 'set label "yrange" at 1,1',
                   "set xrange [0:10]", "set logscale x"):
        state = _conv(spectra, customcommands=custom)
        cmds = driver.build_gp_commands(state, "d.csv")
        assert any("y2tics nomirror (" in c for c in cmds), custom
    assert custom_sets_autoscale("set auto") and not custom_sets_autoscale("set xtics")


def test_multiple_plots_each_get_their_own_ticks(spectra):
    state = _conv(spectra, plotway="Multiple plots energy", outputradio="png",
                  y2_mode="formula", y2_formula="sqrt(y)")
    cmds = driver.build_gp_commands(state, "d.csv")
    tics = [c for c in cmds if c.startswith("set y2tics nomirror (")]
    assert len(tics) == 2
    plots = [i for i, c in enumerate(cmds) if c.startswith("plot ")]
    for i in plots:
        assert cmds[i - 1].startswith("set y2tics nomirror (")


def test_every_plot_sets_its_own_y_range():
    """Without ticks (f not usable on this plot's range) a plot still sets
    its y range — the computed one, or the range fields (blank = autoscale)
    when there is none: a fixed range must not carry over to the next
    plot."""
    from plotspe.core.gnuplot_script import y2_conversion_plot_commands as pc
    assert pc(True, (0.0, 1200.0), []) == ["set yrange [0:1200]", "unset y2tics"]
    assert pc(False, (0.0, 1200.0), [(10.0, "1")]) == [
        "set yrange [0:1200]", "unset y2tics"]
    assert pc(True, None, None) == ["set yrange [*:*]", "unset y2tics"]
    assert pc(True, None, None, ("", " ")) == ["set yrange [*:*]", "unset y2tics"]
    assert pc(True, None, None, ("0<*", "500")) == [
        "set yrange [0<*:500]", "unset y2tics"]
    assert pc(True, (-0.0, 5.0), [(1.0, "1")])[:2] == [
        "set yrange [0:5]", "set y2range [0:5]"]


_MIXED = dict(plotway="Multiple plots energy", xrange1="1500", xrange2="3000",
              y2_mode="formula", y2_formula="(y-100)^2")


@pytest.mark.parametrize("outputradio", ["png", "pdf", "interactive window"])
def test_multiple_plots_with_and_without_ticks(spectra, outputradio):
    """Plot 1 (only the flat part of spectrum 1 in 1500 … 3000 keV, y about
    50 … 56) can show (y-100)², plot 2 (its peak, 0 … 1200) cannot. Plot 2
    must still get its own range, not the fixed one of plot 1."""
    a, b = spectra
    state = _conv(spectra, rows=[_row(a), _row(b)], outputradio=outputradio,
                  **_MIXED)
    conv = driver.y2_conversion(state)
    assert [bool(p["tics"]) for p in conv["plots"]] == [True, False]
    cmds = driver.build_gp_commands(state, "d.csv")
    plots = [i for i, c in enumerate(cmds) if c.startswith("plot ")]
    assert len(plots) == 2
    start = 0
    for p, i in zip(conv["plots"], plots):
        block = cmds[start:i]
        ranges = [c for c in block if c.startswith("set yrange [")]
        assert ranges[-1] == "set yrange [%.15g:%.15g]" % p["range"], block
        start = i + 1
    assert "unset y2tics" in cmds[plots[0] + 1:plots[1]]


@needs_gnuplot
@pytest.mark.parametrize("outputradio", ["png", "pdf", "interactive window"])
@pytest.mark.parametrize("formula", ["(y-100)^2", "(y-1100)^2", "sqrt(y-60)"])
def test_multiple_plots_with_and_without_ticks_in_gnuplot(
        spectra, tmp_path, outputradio, formula):
    """The same in real gnuplot: GPVAL_Y of every plot is the one it has
    without the conversion (plot 2 used to keep plot 1's 50 … 56 and cut
    its peak off), and where there are ticks y2 = y1."""
    a, b = spectra
    kw = dict(_MIXED, y2_formula=formula, outputradio=outputradio)
    plain = _gnuplot_y(_state([_row(a), _row(b)], **kw), tmp_path)
    state = _conv(spectra, rows=[_row(a), _row(b)], **kw)
    conv = driver.y2_conversion(state)
    drawn = _gnuplot_y(state, tmp_path)
    assert len(drawn) == len(plain) == 2
    assert any(not p["tics"] for p in conv["plots"]), formula
    for (lo, hi, lo2, hi2), ref, p in zip(drawn, plain, conv["plots"]):
        assert (lo, hi) == pytest.approx(ref[:2], rel=1e-9)
        assert (lo, hi) == pytest.approx(p["range"], rel=1e-9)
        if p["tics"]:
            assert (lo2, hi2) == pytest.approx((lo, hi), rel=1e-9)


def test_dark_preview_colours_the_y2_ticks(spectra):
    cmds = driver.build_gp_commands(_conv(spectra), "d.csv")
    assert any(o.startswith("set y2tics textcolor") for o in
               plotting._dark_overrides(cmds))


def test_gp_export_holds_the_same_commands(spectra, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = _conv(spectra, y2_mode="formula", y2_formula=EXAMPLE,
                  yrange1="1,2", yrange2="3")
    name = driver.export_gp(state)
    with open(name, encoding="utf-8") as f:
        text = f.read()
    assert re.search(r'set y2tics nomirror \(.*"10" ', text)
    assert "set yrange [1.2:3]" in text and "set y2range [1.2:3]" in text


# =========================================================================== #
# real gnuplot runs
# =========================================================================== #
def _gnuplot_y(state, tmp_path):
    """gnuplot's y and y2 range after each plot of *state*."""
    data = str(tmp_path / "d.csv").replace("\\", "/")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(
            state, state.enabled_filenames())))
    cmds = []
    for c in driver.build_gp_commands(state, data):
        if c.startswith(("set terminal", "set output")) or c == "unset output":
            continue
        cmds.append(c)
        if c.startswith("plot "):
            cmds.append('print "R ", GPVAL_Y_MIN, " ", GPVAL_Y_MAX, " ", '
                        'GPVAL_Y2_MIN, " ", GPVAL_Y2_MAX')
    out = str(tmp_path / "r.png").replace("\\", "/")
    proc = run_script(["set terminal pngcairo", 'set output "%s"' % out,
                       'set print "-"'] + cmds + ["unset output"],
                      cwd=str(tmp_path), timeout=60)
    _no_gnuplot_error(proc)
    return [tuple(float(v) for v in l.split()[1:])
            for l in proc.stdout.splitlines() if l.startswith("R ")]


_Y_RANGES = [("", ""), ("0", ""), ("", "500"), ("20", "900"), ("0<*", ""),
             ("", "*<300"), ("10<*", "*<5000")]


@needs_gnuplot
@pytest.mark.parametrize("plotway", ["Single plot energy", "Multiple plots energy",
                                     "Single plot channels"])
@pytest.mark.parametrize("logy", [False, True])
@pytest.mark.parametrize("plotstyle", ["Standard", "Filled steps", "Impulses"])
def test_the_predicted_range_is_gnuplots(spectra, tmp_path, plotway, logy,
                                         plotstyle):
    """The y1 range the program predicts IS gnuplot's own autoscale (the
    same plot without the conversion: GPVAL_Y_MIN/MAX), for autoscale,
    fixed and half-open ranges, an x window, lin and log y, Single and
    Multiple; with the conversion y1 keeps that range and y2 is the same."""
    a, b = spectra
    for yr in _Y_RANGES:
        if logy and yr[0] == "0":
            yr = ("1", yr[1])
        for xr in (("", ""), ("1000", "1300")):
            kw = dict(plotway=plotway, logcheck=logy, plotstyle=plotstyle,
                      yrange1=yr[0], yrange2=yr[1], xrange1=xr[0],
                      xrange2=xr[1], displayroi=True)
            plain = _gnuplot_y(_state([_row(a), _row(b)], **kw), tmp_path)
            state = _conv(spectra, rows=[_row(a), _row(b)], **kw)
            conv = driver.y2_conversion(state)
            predicted = [p["range"] for p in conv["plots"]]
            assert len(predicted) == len(plain)
            for p, (lo, hi, _, _) in zip(predicted, plain):
                assert p == pytest.approx((lo, hi), rel=1e-9), (yr, xr)
            drawn = _gnuplot_y(state, tmp_path)
            assert len(drawn) == len(plain)
            for (lo, hi, lo2, hi2), ref in zip(drawn, plain):
                assert (lo, hi) == pytest.approx(ref[:2], rel=1e-9)
                assert (lo2, hi2) == pytest.approx((lo, hi), rel=1e-9)


@needs_gnuplot
@pytest.mark.parametrize("kw", [
    dict(y2_mode="formula", y2_formula="sqrt(y)", yrange1="-200"),
    dict(y2_mode="formula", y2_formula="1000/y", logcheck=True),
    dict(y2_mode="linear", y2_factor="-2", y2_offset="5"),
    dict(y2_mode="formula", y2_formula="y^2", yrange1="-100"),
    dict(y2_mode="formula", y2_formula=EXAMPLE),
    dict(y2_mode="linear", y2_factor="3", x2_unit="nm", showx2=True,
         offset_var="200"),
    dict(y2_mode="formula", y2_formula="log10(y)", logcheck=True, logx=True,
         x2_unit="MeV", plotway="Multiple plots energy"),
])
def test_it_renders_without_gnuplot_errors(spectra, tmp_path, monkeypatch, kw):
    """Rising and falling f, an undefined end, not monotonic (axis off),
    with the second x axis, a y offset, ROIs, log x and y: no gnuplot error
    or warning, a picture."""
    monkeypatch.chdir(tmp_path)
    state = _conv(spectra, outputradio="png", displayroi=True, **kw)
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
    for y in _gnuplot_y(state, tmp_path):
        assert y[2:] == pytest.approx(y[:2], rel=1e-9) or \
            not driver.y2_conversion(state)["plots"][0]["tics"]


@needs_gnuplot
def test_the_preview_renders_and_maps_x1(spectra, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = _conv(spectra, y2_mode="formula", y2_formula="sqrt(y)")
    png = plotting.render_preview_png(state)
    assert plotting._valid_png(png)
    assert plotting.last_preview_map() is not None


# =========================================================================== #
# the persistent interactive gnuplot
# =========================================================================== #
def test_the_interactive_session_resets_the_conversion(spectra, monkeypatch):
    """After every plot with the conversion the persistent gnuplot gets
    Y2_CONVERSION_RESET_COMMANDS first; plots without one before send
    nothing extra."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b = spectra
    off = _state([_row(a), _row(b)])
    conv = _conv(spectra)
    y2 = _state([_row(a), _row(b, 2)])
    session = plotting.InteractiveSession()
    session.plot(off)
    fake = session._gp
    data = fake.cmds[-1].split('"')[1]
    for state, prefix in ((conv, []), (conv, list(Y2_CONVERSION_RESET_COMMANDS)),
                          (off, list(Y2_CONVERSION_RESET_COMMANDS)), (off, []),
                          (conv, []), (y2, list(Y2_CONVERSION_RESET_COMMANDS)),
                          (conv, list(Y2_RESET_COMMANDS))):
        fake.cmds.clear()
        session.plot(state)
        assert fake.cmds == prefix + driver.build_gp_commands(state, data)
    assert "set yrange [*:*]" in Y2_CONVERSION_RESET_COMMANDS


@needs_gnuplot
def test_conversion_off_conversion_in_one_gnuplot(spectra, tmp_path, monkeypatch):
    """The stream for conversion -> off -> log conversion -> own y2
    spectra -> off, played into ONE gnuplot: no error, and nothing of the
    conversion is left at the end (gnuplot's own ``show``)."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b = spectra
    data = str(tmp_path / "d.csv").replace("\\", "/")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(
            _state([_row(a), _row(b)]), [a, b])))
    session = plotting.InteractiveSession()
    stream = []
    for st in (_conv(spectra), _state([_row(a), _row(b)]),
               _conv(spectra, y2_mode="formula", y2_formula="sqrt(y)",
                     logcheck=True),
               _state([_row(a), _row(b, 2)]), _state([_row(a), _row(b)])):
        session.plot(st)
        cmds = session._gp.cmds
        session._gp.cmds = []
        stream += [c.replace(c.split('"')[1], data) if c.startswith("plot ") else c
                   for c in cmds if not c.startswith("set terminal")]
    proc = run_script(["set terminal pngcairo", 'set output "%s"'
                       % str(tmp_path / "s.png").replace("\\", "/")] + stream
                      + ['set print "-"', "show y2tics", "show logscale",
                         "show ytics", "show yrange", "show y2range"],
                      cwd=str(tmp_path), timeout=60)
    _no_gnuplot_error(proc)
    shown = proc.stdout + proc.stderr
    assert "y2-axis tics:	OFF" in shown, shown
    assert "logscaling on none" in shown, shown
    assert "y-axis tics:	on border and mirrored on opposite border" in shown, shown
    assert re.search(r"set yrange \[ \* : \* \]", shown), shown
    assert re.search(r"set y2range \[ \* : \* \]", shown), shown


# =========================================================================== #
# automation
# =========================================================================== #
@pytest.mark.parametrize("mode, out", [("Auto gp-export", ".gp"),
                                       ("Auto plot", ".png")])
def test_the_automation_draws_the_conversion(tmp_path, spectra, mode, out):
    """"Auto gp-export" writes the conversion into the script; "Auto plot"
    (png, gnuplot or matplotlib standing in) writes a picture without an
    error — with the same config keys the window stores."""
    cfg = str(tmp_path / "cfg" / "plotConfig.json")
    os.makedirs(os.path.dirname(cfg))
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump({"config1": [{"file_path": "", "button_color": None}],
                   "config2": [dict(DEFAULTS, automation_var=mode,
                                    outputname=str(tmp_path / "auto"),
                                    outputradio="png", roicolor="#ff0000",
                                    y2_mode="formula", y2_formula="sqrt(y)",
                                    showy2=True, mpl_usetex=False)]}, f)
    env = dict(os.environ, PLOTSPE_CONFIG=cfg, QT_QPA_PLATFORM="offscreen",
               PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, os.path.join(REPO, "plotSPE.py"),
                           spectra[0]], env=env, cwd=str(tmp_path),
                          capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr
    written = [n for n in os.listdir(str(tmp_path)) if n.startswith("auto")
               and n.endswith(out)]
    assert written, os.listdir(str(tmp_path))
    if out == ".gp":
        with open(str(tmp_path / written[0]), encoding="utf-8") as f:
            text = f.read()
        assert "set ytics nomirror" in text
        assert 'set y2label "sqrt(y)"' in text
        assert re.search(r'set y2tics nomirror \("[0-9.e-]+" ', text)
    else:
        with open(str(tmp_path / written[0]), "rb") as f:
            assert f.read(4) == b"\x89PNG"
