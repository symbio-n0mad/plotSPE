"""Efficiency correction as a property of each spectrum (A004).

Every spectrum row carries its own efficiency (``efficiency`` divisor as
text + ``eff_mode`` "scalar"/"curve"); in curve mode it uses its own curve
(``efficiency_curves``), else the shared one. ONE place in the driver
resolves it (``driver.resolve_efficiency`` / ``efficiency_divisors``) and
every operation that uses counts goes through it: plot (both engines — the
gnuplot plot expressions divide by the neutral 1.0, the former double
division is gone), CSV, ROI raw count, Add/Subtract (channel-wise and
energy-aligned) and the ROI panel's Net/ε.

Control values are computed BY HAND in the comments (fixtures: ``mini.spe``
= counts 1..8, live 100 s, E = ch, ROIs 2-4 and 5-6; ``mini2.spe`` = counts
8..1, live 200 s, E = 2 ch, ROI 3-5). Everything runs in ``tmp_path`` and the
hermetic config of ``conftest.py``."""
import json
import math
import os
import shutil
import subprocess

import pytest

import plotSPE as P
from plotspe.core import configfile
from plotspe.core.efficiency import EffCurve
from plotspe.core.gnuplot_backend import gp, gnuplot_executable, run_script
from plotspe.core.spectrum_math import (
    combine_spectra, combine_spectra_aligned, subtract_spectra_aligned,
    subtract_spectra_core)
from plotspe.gui_modern import config_bridge, driver
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key
from tools.regression.goldcmp import same_bytes

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
GOLDEN = os.path.join(REPO, "tests", "golden")
DEFAULTS = P.EXTRA_CONFIG[0]


def _settings(**over):
    s = dict(DEFAULTS, outputname="out", roicolor="#ff0000",
             plotway="Single plot energy", displayroi=False)
    s.update(over)
    return s


@pytest.fixture
def pair(tmp_path):
    """mini.spe and mini2.spe copied into tmp_path (outputs land there)."""
    a = str(tmp_path / "mini.spe")
    b = str(tmp_path / "mini2.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), a)
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), b)
    return a, b


def _state(rows, **settings):
    return GuiState(rows=rows, settings=_settings(**settings))


def _row(path, eff="1", mode="scalar", color="#0000ff"):
    return SpectrumRow(file_path=path, color=color, efficiency=eff, eff_mode=mode)


def _curve(b0, b1, lo=1.0, hi=100.0):
    """ln eps = b0 + b1 ln E, valid lo..hi keV (bare curve, no covariance)."""
    return EffCurve(coeffs=(b0, b1), covariance=(), chi2=0.0, ndf=0,
                    e_min_kev=lo, e_max_kev=hi).to_dict()


INV_E = _curve(0.0, -1.0)            # eps = 1/E   (1..100 keV)
QUARTER = _curve(math.log(0.25), 0.0)  # eps = 0.25 (1..100 keV)


# =========================================================================== #
# data model: config1 <-> state, old configs, hardening, merge, sessions
# =========================================================================== #
def _old_config(eff_var="2", mode=None):
    """A config written before A004: rows without efficiency/eff_mode."""
    data = {"config1": [{"file_path": os.path.join(FIXTURES, "mini.spe"),
                         "button_color": "#0000ff", "dropdown_value": "line",
                         "small_text": ""},
                        {"file_path": os.path.join(FIXTURES, "mini2.spe"),
                         "button_color": "#00aa00", "dropdown_value": "line",
                         "small_text": ""},
                        {"file_path": "", "button_color": None,
                         "dropdown_value": "line", "small_text": ""}],
            "config2": [dict(DEFAULTS, eff_var=eff_var)]}
    if mode is not None:
        data["efficiency"] = {"mode": mode}
    return data


def _put(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def test_old_config_loads_with_eff_var_in_every_row(_isolated_config):
    _put(_isolated_config, _old_config("2"))
    state = config_bridge.load_state()
    assert [(r.efficiency, r.eff_mode) for r in state.rows] == [("2", "scalar")] * 2
    # and it computes as before: every column divided by 2 (1/2 = 0.5 ...)
    cols = driver.build_data_columns(state, state.enabled_filenames())
    assert cols[0][:3] == [0.5, 1.0, 1.5]          # mini 1, 2, 3 / 2
    assert cols[1][:3] == [4.0, 3.5, 3.0]          # mini2 8, 7, 6 / 2


def test_old_config_rows_inherit_the_global_mode(_isolated_config):
    _put(_isolated_config, _old_config("3", mode="curve"))
    state = config_bridge.load_state()
    assert [(r.efficiency, r.eff_mode) for r in state.rows] == [("3", "curve")] * 2


def test_own_values_are_not_overwritten_by_eff_var():
    config1 = [{"file_path": "a.spe", "efficiency": "4", "eff_mode": "curve"},
               {"file_path": "b.spe"}]
    state = GuiState.from_config(config1, [dict(DEFAULTS, eff_var="2")])
    assert [(r.efficiency, r.eff_mode) for r in state.rows] == [
        ("4", "curve"), ("2", "scalar")]


def test_config1_round_trip_and_blank_slots_carry_no_efficiency():
    state = GuiState(rows=[_row("a.spe", "2.5", "curve"), _row("b.spe", "1")],
                     settings=dict(DEFAULTS, eff_var="7"))
    config1, config2 = state.to_config([{}] * 5, [dict(DEFAULTS)])
    assert [(r.get("efficiency"), r.get("eff_mode")) for r in config1] == [
        ("2.5", "curve"), ("1", "scalar")] + [(None, None)] * 3
    back = GuiState.from_config(config1, config2)
    assert [(r.efficiency, r.eff_mode) for r in back.rows] == [
        ("2.5", "curve"), ("1", "scalar")]


@pytest.mark.parametrize("value, expected", [
    (2, "2"), (0.5, "0.5"), ("3", "3"), (True, None), ([1], None),
    ({"x": 1}, None), (None, None), ("  ", None)])
def test_row_efficiency_is_hardened(value, expected):
    parts = configfile.usable_parts(
        {"config1": [{"file_path": "a.spe", "efficiency": value}],
         "config2": [dict(DEFAULTS, eff_var="2")]}, DEFAULTS)
    assert parts[0][0]["efficiency"] == expected
    # unusable -> the row takes eff_var, never a crash
    row = GuiState.from_config(*parts).rows[0]
    assert row.efficiency == (expected or "2")


@pytest.mark.parametrize("value, expected", [
    ("curve", "curve"), (" CURVE ", "curve"), ("Scalar", "scalar"),
    ("kurve", None), (1, None), (None, None)])
def test_row_mode_is_hardened(value, expected):
    parts = configfile.usable_parts(
        {"config1": [{"file_path": "a.spe", "eff_mode": value}],
         "config2": [dict(DEFAULTS)]}, DEFAULTS)
    assert parts[0][0]["eff_mode"] == expected
    assert GuiState.from_config(*parts, legacy_mode="scalar").rows[0].eff_mode \
        == (expected or "scalar")


def test_efficiency_curves_are_hardened():
    raw = {"a": {"curve": INV_E, "points": [{"energy_kev": 1.0}, 3]},
           "b": "kaputt", "c": {"curve": "x", "points": "y"}}
    assert configfile.efficiency_curve_map(raw) == {
        "a": {"curve": INV_E, "points": [{"energy_kev": 1.0}]},
        "c": {"curve": None, "points": []}}
    assert configfile.efficiency_curve_map(["x"]) == {}


def test_a_hand_written_config_with_unusable_values_loads(_isolated_config):
    data = _old_config("2")
    data["config1"][0].update(efficiency=[1], eff_mode=7)
    data["config1"][1].update(efficiency=4, eff_mode="Curve")
    data["efficiency_curves"] = {"x": 5, user_roi_key("a.spe"): {"curve": INV_E}}
    _put(_isolated_config, data)
    state = config_bridge.load_state()
    assert [(r.efficiency, r.eff_mode) for r in state.rows] == [
        ("2", "scalar"), ("4", "curve")]
    assert state.efficiency_curves == {
        user_roi_key("a.spe"): {"curve": INV_E, "points": []}}


def test_merge_takes_or_empties_the_curves():
    incoming = {"config1": [], "config2": [dict(DEFAULTS)],
                "efficiency_curves": {"k": {"curve": INV_E, "points": []}}}
    current = {"efficiency_curves": {"alt": {"curve": QUARTER, "points": []}}}
    assert configfile.merge_config(current, incoming, DEFAULTS)[
        "efficiency_curves"] == {"k": {"curve": INV_E, "points": []}}
    del incoming["efficiency_curves"]
    assert configfile.merge_config(current, incoming, DEFAULTS)[
        "efficiency_curves"] == {}


def _full_state(pair):
    a, b = pair
    state = _state([_row(a, "2", "curve"), _row(b, "0.5", "scalar")],
                   eff_var="3")
    state.set_own_efficiency_curve(a, INV_E, [{"energy_kev": 5.0,
                                               "efficiency": 0.2}])
    state.efficiency = {"mode": "curve", "curve": QUARTER, "points": []}
    return state


def _efficiency_of(state):
    return ([(r.file_path, r.efficiency, r.eff_mode) for r in state.rows],
            state.efficiency_curves, state.efficiency,
            state.settings["eff_var"])


def test_save_state_and_load_state_carry_everything(pair):
    state = _full_state(pair)
    config_bridge.save_state(state)
    assert _efficiency_of(config_bridge.load_state()) == _efficiency_of(state)


def test_sessions_carry_rows_and_curves(pair):
    state = _full_state(pair)
    config_bridge.save_session("s", state)
    assert _efficiency_of(config_bridge.load_session("s")) == _efficiency_of(state)


def test_a_session_without_curves_keeps_the_stored_ones(pair, _isolated_config):
    state = _full_state(pair)
    config_bridge.save_state(state)
    data = configfile.read_object(_isolated_config)
    data["sessions"] = {"alt": {"config1": [{"file_path": pair[0]}],
                                "config2": [dict(DEFAULTS, eff_var="5")]}}
    _put(_isolated_config, data)
    loaded = config_bridge.load_session("alt")
    assert loaded.efficiency_curves == state.efficiency_curves
    assert [(r.efficiency, r.eff_mode) for r in loaded.rows] == [("5", "curve")]


def test_save_configuration_as_and_previous_json_carry_the_fields(pair, tmp_path):
    state = _full_state(pair)
    template = str(tmp_path / "vorlage.json")
    config_bridge.export_config(template, state)
    data = configfile.read_object(template)
    assert [(r["efficiency"], r["eff_mode"]) for r in data["config1"]
            if r.get("file_path")] == [("2", "curve"), ("0.5", "scalar")]
    assert data["efficiency_curves"] == state.efficiency_curves
    # applying another template keeps this state in plotConfig.previous.json
    other = str(tmp_path / "andere.json")
    config_bridge.export_config(other, _state([_row(pair[1])]))
    config_bridge.apply_config_file(other, current_state=state)
    previous = configfile.read_object(config_bridge.previous_config_path())
    assert previous["efficiency_curves"] == state.efficiency_curves
    assert [(r["efficiency"], r["eff_mode"]) for r in previous["config1"]
            if r.get("file_path")] == [("2", "curve"), ("0.5", "scalar")]
    # ... and applying the template brings its curves back
    config_bridge.apply_config_file(template)
    assert _efficiency_of(config_bridge.load_state()) == _efficiency_of(state)


# =========================================================================== #
# the one resolution point
# =========================================================================== #
def test_resolution_scalar_own_shared_missing(pair):
    a, b = pair
    state = _state([_row(a, "2"), _row(b, "3", "curve")])
    r = [driver.resolve_efficiency(state, row) for row in state.rows]
    assert (r[0].source, r[0].scalar, r[0].text) == ("scalar", 2.0, "2")
    assert r[1].source == "missing" and r[1].curve is None and r[1].scalar == 3.0
    state.efficiency = {"curve": QUARTER}
    assert driver.resolve_efficiency(state, state.rows[1]).source == "shared"
    state.set_own_efficiency_curve(b, INV_E)
    own = driver.resolve_efficiency(state, state.rows[1])
    assert own.source == "own" and own.curve.eval(4.0) == pytest.approx(0.25)
    # a file not in the list gets the efficiency for new spectra
    state.settings["eff_var"] = "6"
    assert driver.resolve_efficiency(state, None).scalar == 6.0


@pytest.mark.parametrize("text", ["abc", "", "0", "nan", "inf", "-2", "-0",
                                  "-1e-3", "2,5"])
def test_an_unusable_scalar_counts_as_one(text):
    state = _state([_row("a.spe", text)])
    eff = driver.resolve_efficiency(state, state.rows[0])
    assert (eff.scalar, eff.text) == (1.0, "1")


# --------------------------------------------------------------------------- #
# a divisor <= 0 counts as 1 everywhere — never as a sign flip
# --------------------------------------------------------------------------- #
def test_subtract_with_a_negative_efficiency_subtracts_as_with_one(pair):
    a, b = pair
    for aligned in (False, True):
        neg = driver.subtract_spectra(_state([_row(a), _row(b, "-2")]),
                                      energy_aligned=aligned)
        one = driver.subtract_spectra(_state([_row(a), _row(b, "1")]),
                                      energy_aligned=aligned)
        assert neg[2] == one[2]
        assert "efficiency-corrected" not in neg[1][10][3]
    # channel-wise by hand: 1..8 - (8..1) * 0.5 -> -3 -2 0 2 3 4 6 8
    assert driver.subtract_spectra(_state([_row(a), _row(b, "-2")]))[2] == \
        [-3, -2, 0, 2, 3, 4, 6, 8]


def test_add_with_a_negative_efficiency_writes_no_negative_counts(pair):
    a, b = pair
    for aligned in (False, True):
        result = driver.add_spectra(_state([_row(a), _row(b, "-1")]),
                                    energy_aligned=aligned)
        assert min(result[2]) >= 0
        assert result[2] == driver.add_spectra(
            _state([_row(a), _row(b)]), energy_aligned=aligned)[2]
    # channel-wise by hand: 1..8 + 8..1 = 9 everywhere
    assert driver.add_spectra(_state([_row(a), _row(b, "-1")]))[2] == [9] * 8


def test_a_negative_efficiency_counts_as_one_in_plot_csv_and_rois(pair, tmp_path):
    a, b = pair
    neg, one = _state([_row(a, "-2"), _row(b)]), _state([_row(a), _row(b)])
    files = neg.enabled_filenames()
    assert driver.build_data_columns(neg, files) == driver.build_data_columns(one, files)
    assert driver.build_data_columns(neg, files)[0] == [1.0, 2.0, 3.0, 4.0, 5.0,
                                                        6.0, 7.0, 8.0]
    assert driver.roi_raw(neg)["calculated_string"] == \
        driver.roi_raw(one)["calculated_string"]
    driver.csv_export(neg)
    lines = _lines(str(tmp_path / "mini.csv"))
    assert ", efficiency: 1, " in lines[0] and lines[2] == "0 0.0 1 1.0"
    p = _peak_spe(str(tmp_path / "peak.spe"))
    row = driver.roi_analysis(_state([_row(p, "-2")], displayroi=True))[0]
    assert (row["efficiency"], row["net_eff"]) == (1.0, 160.0)


def test_a_curve_value_at_or_below_zero_leaves_the_channel_alone(pair, monkeypatch):
    """A log-log curve itself is always > 0; the rule still holds for any
    curve value: <= 0 (or not finite) -> the channel stays uncorrected — in
    the rule "raw" (A062; the other rules leave such a channel empty,
    tests/test_eff_outside.py). E = ch on mini: ch 0 (E = 0) is not
    evaluated."""
    a, _b = pair
    state = _state([_row(a, "1", "curve")], eff_outside="raw")
    state.set_own_efficiency_curve(a, INV_E)
    values = [None, -0.5, 0.0, float("inf"), None, 2.0, -3.0, 0.25]
    monkeypatch.setattr(EffCurve, "eval", lambda self, e, extrapolate=False:
                        values[int(round(e))])
    assert driver.efficiency_divisors(state, [a]) == [
        [None, None, None, None, None, 2.0, None, 0.25]]
    # 1, 2, 3, 4, 5, 6/2, 7, 8/0.25
    assert driver.build_data_columns(state, [a])[0] == [1.0, 2.0, 3.0, 4.0, 5.0,
                                                        3.0, 7.0, 32.0]


def test_core_treats_a_divisor_at_or_below_zero_as_one(pair):
    from plotspe.core.spectrum_math import divisor_at, is_neutral_efficiency
    assert [divisor_at(d, 0) for d in (-2, 0, None, 2)] == [1.0, 1.0, 1.0, 2.0]
    assert divisor_at([3.0, -1.0], 1) == 1.0 and divisor_at([3.0, -1.0], 0) == 3.0
    assert is_neutral_efficiency(-5) and is_neutral_efficiency([None, 0, -1, 1])
    a, b = pair
    assert combine_spectra([a, b], [1, -1])[0] == [9] * 8


def test_efficiency_notes_name_curve_rows_without_any_curve(pair):
    a, b = pair
    state = _state([_row(a, "2", "curve"), _row(b, "1")])
    notes = driver.efficiency_notes(state)
    assert list(notes) == [0] and "mini.spe" in notes[0] and "divided by 2" in notes[0]
    state.efficiency = {"curve": QUARTER}
    assert driver.efficiency_notes(state) == {}


# =========================================================================== #
# plot: both engines, halved not quartered
# =========================================================================== #
def _two(pair, e1="1", e2="2"):
    a, b = pair
    return _state([_row(a, e1), _row(b, e2, color="#00aa00")])


def test_data_columns_divide_each_spectrum_by_its_own_efficiency(pair):
    state = _two(pair)
    cols = driver.build_data_columns(state, state.enabled_filenames())
    assert cols[0] == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]      # /1
    assert cols[1] == [4.0, 3.5, 3.0, 2.5, 2.0, 1.5, 1.0, 0.5]      # 8..1 / 2


@pytest.mark.parametrize("plotway", ["Single plot energy", "Single plot channels",
                                     "Multiple plots energy"])
@pytest.mark.parametrize("displayroi", [False, True])
def test_gnuplot_plot_expressions_divide_by_one(pair, plotway, displayroi):
    state = _two(pair, "3", "2")
    state.settings.update(plotway=plotway, displayroi=displayroi)
    text = "\n".join(driver.build_gp_commands(state, "d.csv"))
    assert "/1.0" in text
    assert "/2.0" not in text and "/3.0" not in text and "/2)" not in text


def test_matplotlib_series_are_the_data_columns(pair):
    state = _two(pair)
    series = driver.build_plot_series(state)["series"]
    assert series[0]["y"] == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
    assert series[1]["y"] == [4.0, 3.5, 3.0, 2.5, 2.0, 1.5, 1.0, 0.5]


def _gnuplot_available():
    try:
        return subprocess.run([gnuplot_executable(), "--version"],
                              capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@pytest.mark.skipif(not _gnuplot_available(), reason="gnuplot not installed")
def test_gnuplot_plots_the_same_y_values_as_matplotlib(pair, tmp_path):
    """gnuplot itself evaluates the plot (``set table``): the second spectrum
    is exactly halved (4, 3.5, … — not 2, 1.75, … as with the double
    division), and gnuplot's y values equal the matplotlib series."""
    state = _two(pair)
    data = str(tmp_path / "d.csv")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(
            state, state.enabled_filenames())))
    table = str(tmp_path / "table.txt")
    cmds = [c for c in driver.build_gp_commands(state, data.replace("\\", "/"))
            if not c.startswith("set terminal")]
    proc = run_script(['set table "%s"' % table.replace("\\", "/")] + cmds
                      + ["unset table"], cwd=str(tmp_path), timeout=60)
    assert proc.returncode == 0, proc.stderr
    blocks, current = [], []
    with open(table, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if not parts or line.startswith("#"):
                if current:
                    blocks.append(current)
                    current = []
                continue
            current.append(float(parts[1]))
    if current:
        blocks.append(current)
    # A019: Filled steps closes the last channel with a one-row box
    blocks = [b for b in blocks if len(b) > 1]
    mpl = [s["y"] for s in driver.build_plot_series(state)["series"]]
    assert blocks == mpl
    assert blocks[1] == [4.0, 3.5, 3.0, 2.5, 2.0, 1.5, 1.0, 0.5]


def test_curve_per_spectrum_own_and_shared(pair):
    """Spectrum A in curve mode with its OWN curve eps = 1/E, spectrum B in
    curve mode without one -> the SHARED curve eps = 0.25 (both valid 1..100
    keV; outside, the counts stay: the rule "raw", A062)."""
    a, b = pair
    state = _state([_row(a, "1", "curve"), _row(b, "1", "curve")],
                   eff_outside="raw")
    state.set_own_efficiency_curve(a, INV_E)
    state.efficiency = {"curve": QUARTER}
    cols = driver.build_data_columns(state, state.enabled_filenames())
    # A (E = ch): ch0 E=0 -> stays 1; ch k: c / (1/k) = c*k = (k+1)*k
    assert cols[0] == pytest.approx([1, 2, 6, 12, 20, 30, 42, 56])
    # B (E = 2 ch): ch0 E=0 -> stays 8; else c / 0.25 = 4c
    assert cols[1] == pytest.approx([8, 28, 24, 20, 16, 12, 8, 4])
    # without A's own curve both are divided by the shared one
    state.remove_own_efficiency_curve(a)
    cols = driver.build_data_columns(state, state.enabled_filenames())
    assert cols[0] == pytest.approx([1, 8, 12, 16, 20, 24, 28, 32])


def test_curve_mode_without_any_curve_uses_the_scalar(pair):
    a, b = pair
    state = _state([_row(a, "2", "curve")])
    cols = driver.build_data_columns(state, state.enabled_filenames())
    assert cols[0] == [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0]


# --------------------------------------------------------------------------- #
# efficiency neutrality: with every efficiency 1 (or the inherited eff_var)
# the 12 matrix configurations give exactly the committed data files
# (tests/golden/gp_data — the numbers; the scripts themselves are checked by
# content in tests/test_gp_script_content.py since A029)
# --------------------------------------------------------------------------- #
M1, M2 = "mini.spe", "mini2.spe"
MATRIX = [
    ("single_energy_filledsteps",   {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "displayroi": True},  [M1]),
    ("single_channels_steps_noroi", {"plotway": "Single plot channels", "plotstyle": "Steps",          "displayroi": False}, [M1]),
    ("single_energy_standard",      {"plotway": "Single plot energy",   "plotstyle": "Standard",       "displayroi": False}, [M1]),
    ("single_energy_standardfilled",{"plotway": "Single plot energy",   "plotstyle": "Standard filled","displayroi": True},  [M1]),
    ("single_energy_impulses",      {"plotway": "Single plot energy",   "plotstyle": "Impulses",       "displayroi": False}, [M1]),
    ("single_energy_log_grid",      {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "logcheck": True, "gridcheck": True, "logx": True}, [M1]),
    ("single_energy_pdf",           {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "outputradio": "pdf"}, [M1]),
    ("single_energy_png",           {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "outputradio": "png"}, [M1]),
    ("multiple_energy_two",         {"plotway": "Multiple plots energy","plotstyle": "Filled steps",   "displayroi": True},  [M1, M2]),
    ("multiple_channels_two",       {"plotway": "Multiple plots channels","plotstyle": "Steps",        "displayroi": False}, [M1, M2]),
    ("two_offset_eff",              {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "offset_var": "1", "eff_var": "2", "divliv_var": True}, [M1, M2]),
    ("secondary_axes",              {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "showx2": True, "showy2": True, "x2label": "E2", "y2label": "C2"}, [M1]),
]
_PALETTE = ["#0000ff", "#00aa00", "#ff8800", "#aa00aa", "#008888"]


def _harness_state(tmp_path, name, over, files):
    """The state the golden capture builds (gp_capture.py: defaults, fixed
    colours, the harness settings) — loaded the way the program loads it:
    the config rows carry no efficiency, so they take eff_var."""
    settings = dict(DEFAULTS, automation_var="Auto gp-export", outputname=name,
                    displayroi=True, roicolor="#ff0000", file_count="5")
    settings.update(over)
    config1 = [{"file_path": os.path.join(FIXTURES, f),
                "button_color": _PALETTE[i], "dropdown_value": "line",
                "small_text": ""} for i, f in enumerate(files)]
    return GuiState.from_config(config1, [settings])


@pytest.mark.parametrize("name, over, files", MATRIX, ids=[m[0] for m in MATRIX])
def test_matrix_data_match_the_goldens(tmp_path, monkeypatch, name, over, files):
    monkeypatch.chdir(tmp_path)
    state = _harness_state(tmp_path, name, over, files)
    expected_eff = over.get("eff_var", "1")
    assert {r.efficiency for r in state.rows} == {expected_eff}
    driver.export_gp(state)
    with open(name + ".csv", "rb") as f, \
            open(os.path.join(GOLDEN, "gp_data", name + ".csv"), "rb") as g:
        assert same_bytes(f.read(), g.read())


# =========================================================================== #
# CSV, ROI raw count, Add, Subtract — each spectrum with ITS efficiency
# =========================================================================== #
def _lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def test_csv_uses_each_files_efficiency(pair, tmp_path):
    a, b = pair
    driver.csv_export(_state([_row(a, "1"), _row(b, "2")], divliv_var=True))
    ma, mb = _lines(str(tmp_path / "mini.csv")), _lines(str(tmp_path / "mini2.csv"))
    assert ", efficiency: 1, " in ma[0] and ", efficiency: 2, " in mb[0]
    # channel energy counts counts/eps counts/(eps*live)
    assert ma[2:4] == ["0 0.0 1 1.0 0.01", "1 1.0 2 2.0 0.02"]
    assert mb[2:4] == ["0 0.0 8 4.0 0.02",           # 8/2, 8/(2*200)
                       "1 2.0 7 3.5 0.0175"]          # 7/2, 7/400


def test_csv_in_curve_mode_divides_channel_wise(pair, tmp_path):
    a, _b = pair
    state = _state([_row(a, "5", "curve")], eff_outside="raw")   # A062: as before
    state.set_own_efficiency_curve(a, INV_E)
    driver.csv_export(state)
    lines = _lines(str(tmp_path / "mini.csv"))
    assert ", efficiency: curve, " in lines[0]
    # ch0: E=0 outside -> 1 ; ch3: 4 / (1/3) = 12 ; ch7: 8 * 7 = 56
    assert [l.split()[3] for l in lines[2:]] == [
        "1.0", "2.0", "6.0", "12.0", "20.0", "30.0", "42.0", "56.0"]


def test_roi_raw_count_uses_each_files_efficiency(pair):
    a, b = pair
    report = driver.roi_raw(_state([_row(a, "1"), _row(b, "2")]))
    # mini: ROI 2-4 = 3+4+5 = 12, 5-6 = 6+7 = 13 (eps 1); mini2: 3-5 = 5+4+3
    # = 12, / 2 = 6
    assert report["calculated_string"] == (
        "mini: (2 4)= 12.0; (5 6)= 13.0;; all= 25.0\n"
        "mini2: (3 5)= 6.0;; all= 6.0\n")
    assert report["combined_string"] == (
        "mini: (2 4)= 12.0; (5 6)= 13.0;; all= 25.0\n"
        "mini2: (3 5)= 12.0;; all= 12.0\n")


def test_roi_raw_count_in_curve_mode_sums_corrected_counts(pair):
    a, _b = pair
    state = _state([_row(a, "1", "curve")])
    state.set_own_efficiency_curve(a, INV_E)
    report = driver.roi_raw(state)
    # eps = 1/E, E = ch: 2-4 -> 3*2 + 4*3 + 5*4 = 38 ; 5-6 -> 6*5 + 7*6 = 72
    assert report["calculated_string"] == "mini: (2 4)= 38.0; (5 6)= 72.0;; all= 110.0\n"


def test_add_uses_each_spectrums_efficiency(pair):
    a, b = pair
    name, temp, counts, livet, realt = driver.add_spectra(
        _state([_row(a, "1"), _row(b, "2")]))
    # 1..8 + (8..1)/2 = 5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5 -> rounded (half to even)
    assert counts == [5, 6, 6, 6, 7, 8, 8, 8]
    assert (livet, realt) == (300, 330)
    assert temp[10][3] == "DET# 1 (summed spectrum, efficiency-corrected)"


def test_add_with_every_efficiency_one_is_unchanged(pair):
    a, b = pair
    result = driver.add_spectra(_state([_row(a, "1"), _row(b, "1.0")]))
    assert result[2] == [9] * 8
    assert result[1][10][3] == "DET# 1 (summed spectrum)"


def test_subtract_uses_each_spectrums_efficiency(pair):
    a, b = pair
    name, temp, counts, livet, realt = driver.subtract_spectra(
        _state([_row(a, "2"), _row(b, "4")]))
    # shortest live 100 -> ratios 1, 0.5:  (1..8)/2 - (8..1)/4 * 0.5
    # = -0.5, 0.125, 0.75, 1.375, 2, 2.625, 3.25, 3.875 -> 0 0 1 1 2 3 3 4
    assert counts == [0, 0, 1, 1, 2, 3, 3, 4]
    assert (livet, realt) == ("100", "110")
    assert temp[10][3] == "DET# 1 (subtracted spectrum, efficiency-corrected)"


def test_subtract_with_every_efficiency_one_is_unchanged(pair):
    a, b = pair
    counts = driver.subtract_spectra(_state([_row(a), _row(b)]))[2]
    # 1..8 - (8..1)*0.5 = -3, -1.5, 0, 1.5, 3, 4.5, 6, 7.5
    assert counts == [-3, -2, 0, 2, 3, 4, 6, 8]


def test_energy_aligned_add_uses_each_spectrums_efficiency(pair):
    """mini2 (E = 2 ch, divided by 2: 4, 3.5, 3, 2.5, 2, …) resampled onto
    mini's grid (E = ch): channel j takes [j-0.5, j+0.5] keV of mini2, whose
    channel k spans [2k-1, 2k+1] with density c_k/2 per keV:
    2.0, 1.875, 1.75, 1.625, 1.5, 1.375, 1.25, 1.125."""
    a, b = pair
    result = driver.add_spectra(_state([_row(a, "1"), _row(b, "2")]),
                                energy_aligned=True)
    # 1..8 + the above = 3, 3.875, 4.75, 5.625, 6.5, 7.375, 8.25, 9.125
    assert result[2] == [3, 4, 5, 6, 6, 7, 8, 9]
    assert result[1][10][3] == (
        "DET# 1 (energy-aligned summed spectrum, efficiency-corrected)")
    plain = driver.add_spectra(_state([_row(a), _row(b)]), energy_aligned=True)
    # uncorrected resampled mini2: 4, 3.75, 3.5, … -> 5, 5.75, 6.5, …
    assert plain[2] == [5, 6, 6, 7, 8, 9, 10, 10]
    assert plain[1][10][3] == "DET# 1 (energy-aligned summed spectrum)"


def test_energy_aligned_subtract_uses_each_spectrums_efficiency(pair):
    a, b = pair
    counts = driver.subtract_spectra(_state([_row(a, "2"), _row(b, "4")]),
                                     energy_aligned=True)[2]
    # (1..8)/2 - [resampled mini2/4 = 1, 0.9375, 0.875, …] * 0.5
    # = 0, 0.53125, 1.0625, 1.59375, 2.125, 2.65625, 3.1875, 3.71875
    assert counts == [0, 1, 1, 2, 2, 3, 3, 4]


def test_core_combine_without_divisors_is_the_old_call(pair):
    a, b = pair
    assert combine_spectra([a, b])[0] == combine_spectra([a, b], [1.0, 1.0])[0] == [9] * 8
    assert subtract_spectra_core([a, b])[0] == subtract_spectra_core([a, b], [1, 1])[0]
    assert combine_spectra_aligned([a, b])[0] == combine_spectra_aligned([a, b], [1, None])[0]
    assert subtract_spectra_aligned([a, b])[0] == subtract_spectra_aligned([a, b], None)[0]


# =========================================================================== #
# .chn: the export switches to the .spe — the own curve goes with it
# =========================================================================== #
def test_chn_export_keeps_its_own_curve(tmp_path):
    chn = str(tmp_path / "mini.chn")
    shutil.copyfile(os.path.join(FIXTURES, "mini.chn"), chn)
    state = _state([_row(chn, "1", "curve")], eff_outside="raw")  # A062: as before
    state.set_own_efficiency_curve(chn, INV_E)
    with driver.exports_on_spe(state) as swap:
        assert state.rows[0].file_path.lower().endswith(".spe")
        driver.csv_export(state)
        assert driver.resolve_efficiency(state, state.rows[0]).source == "own"
    assert state.rows[0].file_path == chn
    assert list(state.efficiency_curves) == [user_roi_key(chn)]   # restored
    lines = _lines(os.path.splitext(swap.path(chn))[0] + ".csv")
    assert ", efficiency: curve, " in lines[0]
    assert [l.split()[3] for l in lines[2:]] == [
        "1.0", "2.0", "6.0", "12.0", "20.0", "30.0", "42.0", "56.0"]


# =========================================================================== #
# ROI panel: Net/eps, statistics stay raw
# =========================================================================== #
def _peak_spe(path, cal="0.0 1.0 0.0"):
    counts = [10, 10, 10, 50, 90, 50, 10, 10, 10]
    lines = ["$SPEC_ID:", "peak", "$SPEC_REM:", "DET# 1", "$DATE_MEA:",
             "01/01/2024 00:00:00", "$MEAS_TIM:", "100 110", "$DATA:", "0 8"]
    lines += ["       %d" % c for c in counts]
    lines += ["$ROI:", "1", "0 8", "$PRESETS:", "Live Time", "100", "0",
              "$ENER_FIT:", " ".join(cal.split()[:2]), "$MCA_CAL:", "3", cal,
              "$SHAPE_CAL:", "3", "1.0 0.0 0.0"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def test_roi_panel_net_over_eps_scalar(tmp_path):
    p = _peak_spe(str(tmp_path / "peak.spe"))
    # G = 250, B = 9 * (30/3 + 30/3) / 2 = 90, Net = 160;
    # var = M + (1-f)^2 (S_lo+S_hi) = 190 + 0.25*60 = 205
    one = driver.roi_analysis(_state([_row(p, "1")], displayroi=True))[0]
    assert (one["gross"], one["background"], one["net"]) == (250.0, 90.0, 160.0)
    assert one["net_sigma"] == pytest.approx(math.sqrt(205))
    assert one["net_eff"] == one["net"] and one["net_eff_sigma"] == one["net_sigma"]
    two = driver.roi_analysis(_state([_row(p, "2")], displayroi=True))[0]
    assert (two["gross"], two["background"], two["net"]) == (250.0, 90.0, 160.0)
    assert two["net_eff"] == 80.0
    assert two["net_eff_sigma"] == pytest.approx(math.sqrt(205) / 2)


def test_roi_panel_net_over_eps_at_the_centroid_energy(tmp_path):
    p = _peak_spe(str(tmp_path / "peak.spe"), cal="0.0 0.5 0.0")
    state = _state([_row(p, "1", "curve")], displayroi=True)
    state.set_own_efficiency_curve(p, INV_E)
    row = driver.roi_analysis(state)[0]
    # symmetric peak -> centroid ch 4 -> E = 2 keV -> eps = 1/2
    assert row["centroid_ch"] == pytest.approx(4.0)
    assert row["efficiency"] == pytest.approx(0.5)
    assert row["net"] == 160.0 and row["net_eff"] == pytest.approx(320.0)


def test_roi_panel_cells_show_net_over_eps(tmp_path):
    from plotspe.gui_modern.app import _ROI_COLS, _roi_cells
    p = _peak_spe(str(tmp_path / "peak.spe"))
    for eff, net_eff in (("1", "160.0"), ("4", "40.0")):
        row = driver.roi_analysis(_state([_row(p, eff)], displayroi=True))[0]
        cells = dict(zip(_ROI_COLS, _roi_cells(row)))
        assert cells["Net"] == "160.0" and cells["Net/ε"] == net_eff
    assert cells["±σ/ε"] == "%.1f" % (math.sqrt(205) / 4)


# =========================================================================== #
# automation: each argument takes its template row's efficiency
# =========================================================================== #
def test_automation_rows_take_template_efficiency_else_eff_var(pair, monkeypatch):
    import sys
    from plotspe import automation
    a, b = pair
    P.save_config([{"file_path": "x.spe", "efficiency": "4", "eff_mode": "curve"},
                   {"file_path": "", "button_color": None}],
                  [dict(DEFAULTS, eff_var="3")])
    import shutil
    a2 = shutil.copyfile(a, a[:-4] + "_kopie.spe")  # a second, distinct file (A051 reads a twice-given file once)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", a, b, a2])
    state = automation._state_from_args()
    assert [(r.efficiency, r.eff_mode) for r in state.rows] == [
        ("4", "curve"), ("3", "scalar"), ("3", "scalar")]
