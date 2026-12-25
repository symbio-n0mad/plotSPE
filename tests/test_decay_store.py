"""Decay correction (A008): what the driver resolves and what is stored.

- Timestamp: the user's entry (per spectrum) wins over ``$DATE_MEA``; a
  timestamp given as the end equals the corresponding start.
- Efficiency at the line energy from the spectrum's own efficiency (A004);
  unknown (scalar 1, no curve, outside the curve) -> rates only.
- Nuclide assignment per spectrum and peak area, timestamp per spectrum:
  they survive a program restart (save_state/load_state), sessions,
  "Save configuration as…", plotConfig.previous.json, applying a template,
  the automation and the .chn -> .spe switch of the exports. Unusable
  stored values are dropped, never a crash; a sound older config saves
  back with the same content plus the (empty) new keys.

Library numbers: the synthetic test database (``tests/nucdb_synthetic.py``,
invented values). Fixtures: ``mini.spe`` (live 100 s, real 110 s, $DATE_MEA 01/01/2024
00:00:00, E = ch) and ``mini.chn`` (same measurement). Hermetic config
(``conftest.py``)."""
import copy
import json
import math
import os
import shutil
import sys
from datetime import datetime

import pytest

import plotSPE as P
from plotspe.core import configfile, decay, nuclides
from plotspe.core.decay import LineData
from plotspe.core.efficiency import EffCurve
from plotspe.gui_modern import config_bridge, driver
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]
TC = nuclides.line_data(nuclides.find_line("Tc-99m", 140.5))
TC_STORED = {"nuclide": "Tc-99m", "energy_kev": 140.5}
CUSTOM = {"custom": True, "name": "Mo-99", "half_life": 66.0, "unit": "h",
          "half_life_sigma": 0.01, "p_gamma_pct": 12.0,
          "p_gamma_sigma_pct": 0.2, "energy_kev": None, "efficiency": 0.03}
STAMP = {"stamp": "2024-01-02T03:04:05", "is_end": True,
         "target": "2024-01-03T00:00:00"}


@pytest.fixture
def mini(tmp_path):
    path = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), path)
    return path


def _state(rows, **settings):
    return GuiState(rows=rows, settings=dict(DEFAULTS, outputname="out", **settings))


def _row(path, eff="1", mode="scalar"):
    return SpectrumRow(file_path=path, efficiency=eff, eff_mode=mode)


def _curve(coeffs, lo, hi, cov=()):
    return EffCurve(coeffs=tuple(coeffs), covariance=cov, chi2=0.0, ndf=0,
                    e_min_kev=lo, e_max_kev=hi).to_dict()


def _decay_state(path):
    state = _state([_row(path, "0.05")])
    state.set_assignment(path, "2-4", TC_STORED)
    state.set_assignment(path, "5-6#2", CUSTOM)
    state.set_measurement_time(path, STAMP)
    return state


def _decay_of(state):
    return state.nuclide_assignments, state.measurement_times


# =========================================================================== #
# times
# =========================================================================== #
def test_times_come_from_date_mea_without_a_user_entry(mini):
    t = driver.decay_times(_state([_row(mini)]), mini)
    assert (t.start, t.live_time, t.real_time, t.source) == (
        datetime(2024, 1, 1), 100.0, 110.0, "metadata")


def test_the_users_timestamp_wins_and_end_means_start_minus_real_time(mini):
    state = _state([_row(mini)])
    state.set_measurement_time(mini, {"stamp": "2024-01-02T03:04:05", "is_end": True,
                                      "target": None})
    t = driver.decay_times(state, mini)
    # end 03:04:05 - 110 s = 03:02:15
    assert (t.start, t.source) == (datetime(2024, 1, 2, 3, 2, 15), "user")
    as_start = driver.decay_times(state, mini, stamp=datetime(2024, 1, 2, 3, 2, 15))
    assert as_start.start == t.start and as_start.end == datetime(2024, 1, 2, 3, 4, 5)
    target = datetime(2024, 1, 5, 12, 0, 0)
    a = driver.decay_evaluate(state, mini, 50.0, 7.0, TC, target)
    b = driver.decay_evaluate(state, mini, 50.0, 7.0, TC, target,
                              stamp=datetime(2024, 1, 2, 3, 2, 15))
    assert a["result"] == b["result"]


def test_a_chn_without_readable_date_asks_for_the_timestamp(tmp_path):
    """A .chn whose date fields are blank gives an empty $DATE_MEA in its
    .spe lines: no start, a clear problem text; a user entry fixes it."""
    sys.path.insert(0, os.path.join(REPO, "tests"))
    import chn_bytes
    path = str(tmp_path / "nodate.chn")
    with open(path, "wb") as f:
        f.write(chn_bytes.chn_bytes([1, 2, 3, 4], date=b"        ", time=b"    ",
                                    real_ticks=50 * 110, live_ticks=50 * 100))
    state = _state([_row(path)])
    t = driver.decay_times(state, path)
    assert t.start is None and "enter the timestamp" in t.problem
    ev = driver.decay_evaluate(state, path, 10.0, 3.0, TC, datetime(2024, 1, 1))
    assert ev["target_ok"] is False                     # no target rate without a start
    assert ev["result"].rate_start.value > 0           # the start rate needs no date
    state.set_measurement_time(path, {"stamp": "2024-01-01T08:00:00", "is_end": False,
                                      "target": None})
    assert driver.decay_times(state, path).start == datetime(2024, 1, 1, 8)


# =========================================================================== #
# efficiency at the line energy
# =========================================================================== #
def test_efficiency_scalar_curve_and_unknown(mini):
    state = _state([_row(mini, "1")])
    assert driver.efficiency_at(state, mini, 140.5)[0] is None        # scalar 1
    state.rows[0].efficiency = "abc"                                   # counts as 1
    assert driver.efficiency_at(state, mini, 140.5)[0] is None
    state.rows[0].efficiency = "0.04"
    assert driver.efficiency_at(state, mini, 140.5)[:2] == (0.04, None)
    state.rows[0].eff_mode = "curve"                                   # no curve
    eps, _s, text = driver.efficiency_at(state, mini, 140.5)
    assert eps == 0.04 and text == "scalar 0.04"
    state.rows[0].efficiency = "1"
    assert "no curve" in driver.efficiency_at(state, mini, 140.5)[2]
    # own curve eps = 1/E valid 100..200 keV, with a covariance
    state.set_own_efficiency_curve(mini, _curve((0.0, -1.0), 100.0, 200.0,
                                                ((1e-4, 0.0), (0.0, 0.0))))
    eps, sigma, text = driver.efficiency_at(state, mini, 140.5)
    assert eps == pytest.approx(1 / 140.5, rel=1e-12)
    assert sigma == pytest.approx(eps * 0.01, rel=1e-9)      # sqrt(1e-4) relative
    assert text.startswith("own curve")
    assert driver.efficiency_at(state, mini, 662.0)[0] is None        # outside
    assert driver.efficiency_at(state, mini, None)[0] is None          # no energy


def test_the_activity_uses_eps_at_the_line_not_at_the_centroid(mini):
    """Curve eps = 1/E (100..200 keV): Tc-99m line 140.5 keV, centroid
    150 keV (a poorly calibrated peak) -> eps = 1/140.5; a custom line
    without energy falls back to the centroid: eps = 1/150."""
    state = _state([_row(mini, "1", "curve")])
    state.set_own_efficiency_curve(mini, _curve((0.0, -1.0), 100.0, 200.0))
    ev = driver.decay_evaluate(state, mini, 50.0, None, TC, centroid_kev=150.0)
    assert ev["efficiency"][0] == pytest.approx(1 / 140.5, rel=1e-12)
    assert ev["result"].activity_start.value == pytest.approx(
        ev["result"].rate_start.value * 140.5 / 0.89, rel=1e-12)
    custom = LineData("X", 1.0, "d", None, None, 50.0, None, library=False)
    ev = driver.decay_evaluate(state, mini, 50.0, None, custom, centroid_kev=150.0)
    assert ev["efficiency"][0] == pytest.approx(1 / 150.0, rel=1e-12)


def test_without_known_efficiency_rates_but_no_activity(mini):
    state = _state([_row(mini, "1")])
    ev = driver.decay_evaluate(state, mini, 50.0, 7.0, TC, datetime(2024, 1, 2))
    res = ev["result"]
    assert res.rate_start.value > 0 and res.rate_target.value > 0
    assert res.activity_start is None and res.activity_target is None
    assert "efficiency unknown" in res.activity_note
    assert ev["efficiency"][0] is None and "scalar 1" in ev["efficiency"][2]
    # a value entered in the dialog makes the activity determinable
    ev = driver.decay_evaluate(state, mini, 50.0, 7.0, TC, datetime(2024, 1, 2),
                               efficiency=0.02, efficiency_sigma=0.001)
    assert ev["result"].activity_start.value == pytest.approx(
        ev["result"].rate_start.value / (0.02 * 0.89), rel=1e-12)


def test_decay_evaluate_numbers_by_hand(mini):
    """mini: N = 50, t_l = 100 s, t_r = 110 s, start 2024-01-01 00:00:00;
    Tc-99m, target 2024-01-01 12:00:00 = 43200 s later; eps 0.05 (scalar)."""
    state = _state([_row(mini, "0.05")])
    ev = driver.decay_evaluate(state, mini, 50.0, None, TC, datetime(2024, 1, 1, 12))
    lam = math.log(2) / (6.0 * 3600)
    r0 = 50.0 / 100.0 * (lam * 110) / (1 - math.exp(-lam * 110))
    res = ev["result"]
    assert res.rate_start.value == pytest.approx(r0, rel=1e-12)
    assert res.rate_end.value == pytest.approx(r0 * math.exp(-lam * 110), rel=1e-12)
    assert res.rate_target.value == pytest.approx(r0 * math.exp(-lam * 43200), rel=1e-12)
    assert res.activity_target.value == pytest.approx(
        r0 * math.exp(-lam * 43200) / (0.05 * 0.89), rel=1e-12)


def test_decay_line_stored_wins_over_automatic(mini):
    state = _state([_row(mini)])
    line, auto = driver.decay_line(state, mini, "2-4", 661.9)
    assert line.name == "Cs-137" and auto.unique is not None       # automatic, unique
    line, auto = driver.decay_line(state, mini, "2-4", 122.06)
    assert line is None and auto.ambiguous                          # choose
    state.set_assignment(mini, "2-4", CUSTOM)
    line, _ = driver.decay_line(state, mini, "2-4", 661.9)
    assert (line.name, line.library) == ("Mo-99", False)
    line, _ = driver.decay_line(state, mini, "2-4", None)           # no calibration
    assert line.name == "Mo-99"


# =========================================================================== #
# storage
# =========================================================================== #
def test_restart_keeps_assignments_and_timestamps(mini):
    state = _decay_state(mini)
    config_bridge.save_state(state)
    loaded = config_bridge.load_state()
    assert _decay_of(loaded) == _decay_of(state)
    assert loaded.assignment_for(mini, "2-4") == TC_STORED
    assert loaded.measurement_time_for(mini) == STAMP


def test_set_decay_writes_both_in_one_write(mini, monkeypatch):
    written, real = [], configfile.write_json_atomic
    monkeypatch.setattr(configfile, "write_json_atomic",
                        lambda p, d, indent=4: (written.append(p), real(p, d, indent=indent)))
    state = _decay_state(mini)
    config_bridge.set_decay(state)
    assert len(written) == 1
    assert config_bridge.get_nuclide_assignments() == state.nuclide_assignments
    assert config_bridge.get_measurement_times() == state.measurement_times


def test_sessions_carry_them(mini):
    state = _decay_state(mini)
    config_bridge.save_session("s", state)
    assert _decay_of(config_bridge.load_session("s")) == _decay_of(state)


def test_a_session_without_them_keeps_the_stored_ones(mini, _isolated_config):
    state = _decay_state(mini)
    config_bridge.save_state(state)
    data = configfile.read_object(_isolated_config)
    data["sessions"] = {"alt": {"config1": [{"file_path": mini}],
                                "config2": [dict(DEFAULTS)]}}
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(data, f)
    assert _decay_of(config_bridge.load_session("alt")) == _decay_of(state)


def test_save_configuration_as_previous_and_apply_carry_them(mini, tmp_path):
    state = _decay_state(mini)
    template = str(tmp_path / "vorlage.json")
    config_bridge.export_config(template, state)
    data = configfile.read_object(template)
    assert data["nuclide_assignments"] == state.nuclide_assignments
    assert data["measurement_times"] == state.measurement_times
    other = str(tmp_path / "andere.json")
    config_bridge.export_config(other, _state([_row(mini)]))
    config_bridge.apply_config_file(other, current_state=state)
    previous = configfile.read_object(config_bridge.previous_config_path())
    assert previous["nuclide_assignments"] == state.nuclide_assignments
    assert previous["measurement_times"] == state.measurement_times
    assert _decay_of(config_bridge.load_state()) == ({}, {})       # the other one's
    config_bridge.apply_config_file(template)
    assert _decay_of(config_bridge.load_state()) == _decay_of(state)


def test_merge_takes_or_empties_them():
    incoming = {"config1": [], "config2": [dict(DEFAULTS)],
                "nuclide_assignments": {"k": {"2-4": TC_STORED}},
                "measurement_times": {"k": STAMP}}
    current = {"nuclide_assignments": {"alt": {"1-2": TC_STORED}},
               "measurement_times": {"alt": STAMP}}
    merged = configfile.merge_config(current, incoming, DEFAULTS)
    assert merged["nuclide_assignments"] == {"k": {"2-4": TC_STORED}}
    assert merged["measurement_times"] == {"k": STAMP}
    del incoming["nuclide_assignments"], incoming["measurement_times"]
    merged = configfile.merge_config(current, incoming, DEFAULTS)
    assert merged["nuclide_assignments"] == {} and merged["measurement_times"] == {}


def test_unusable_stored_values_are_dropped_never_a_crash(mini, _isolated_config):
    data = {"config1": [{"file_path": mini}], "config2": [dict(DEFAULTS)],
            "nuclide_assignments": {
                "a": {"2-4": TC_STORED, "x-y": TC_STORED, "5-6": {"nuclide": 3}},
                "b": "kaputt", "c": {"1-2": None}},
            "measurement_times": {"a": STAMP, "b": {"stamp": "gestern"}, "c": 5}}
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(data, f)
    state = config_bridge.load_state()
    assert state.nuclide_assignments == {"a": {"2-4": TC_STORED}}
    assert state.measurement_times == {"a": STAMP}
    for broken in ([], "x", 7, None):
        assert configfile.nuclide_assignment_map(broken) == {}
        assert configfile.measurement_time_map(broken) == {}


def _a007_config(path):
    """As the modern GUI wrote it after A007: every extra but the A008 keys."""
    return {"config1": [{"file_path": path, "button_color": "#0000ff",
                         "dropdown_value": "line", "small_text": "",
                         "enabled": True, "efficiency": "2", "eff_mode": "scalar",
                         "y_axis": 1}],
            "config2": [dict(DEFAULTS)],
            "recent_files": [path], "sessions": {}, "user_rois": {path: [[1, 4]]},
            "energy_cal": {}, "energy_cal_points": {}, "efficiency": {"mode": "scalar"},
            "efficiency_curves": {}, "ui": {"dark": True}}


def test_an_a007_config_saves_back_with_the_same_content_plus_empty_new_keys(
        mini, _isolated_config):
    data = _a007_config(mini)
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(data, f)
    config_bridge.save_state(config_bridge.load_state())
    stored = configfile.read_object(_isolated_config)
    assert {k: v for k, v in stored.items()
            if k not in ("nuclide_assignments", "measurement_times")} == data
    assert stored["nuclide_assignments"] == {} and stored["measurement_times"] == {}


def test_an_a008_config_saves_back_unchanged(mini, _isolated_config):
    data = _a007_config(mini)
    data["nuclide_assignments"] = {user_roi_key(mini): {"2-4": TC_STORED,
                                                        "5-6#2": CUSTOM}}
    data["measurement_times"] = {user_roi_key(mini): STAMP}
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(data, f)
    config_bridge.save_state(config_bridge.load_state())
    assert configfile.read_object(_isolated_config) == data


def test_the_automation_reads_them_from_the_store_and_from_a_template(
        mini, tmp_path, monkeypatch):
    from plotspe import automation
    state = _decay_state(mini)
    config_bridge.save_state(state)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", mini])
    assert _decay_of(automation._state_from_args()) == _decay_of(state)
    template = str(tmp_path / "t.json")
    other = copy.deepcopy(state)
    other.set_assignment(mini, "2-4", CUSTOM)
    config_bridge.export_config(template, other)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", template, mini])
    assert _decay_of(automation._state_from_args()) == _decay_of(other)


def test_chn_exports_carry_assignment_and_timestamp_to_the_spe(tmp_path):
    chn = str(tmp_path / "mini.chn")
    shutil.copyfile(os.path.join(FIXTURES, "mini.chn"), chn)
    state = _state([_row(chn)])
    state.set_assignment(chn, "2-4", TC_STORED)
    state.set_measurement_time(chn, STAMP)
    with driver.exports_on_spe(state) as swap:
        spe = swap.path(chn)
        assert spe.lower().endswith(".spe")
        assert state.assignment_for(spe, "2-4") == TC_STORED
        assert state.measurement_time_for(spe) == STAMP
    assert list(state.nuclide_assignments) == [user_roi_key(chn)]   # restored
    assert list(state.measurement_times) == [user_roi_key(chn)]


def test_state_copy_is_deep_for_the_new_stores(mini):
    state = _decay_state(mini)
    clone = state.copy()
    clone.set_assignment(mini, "2-4", None)
    clone.measurement_times[user_roi_key(mini)]["is_end"] = False
    assert state.assignment_for(mini, "2-4") == TC_STORED
    assert state.measurement_time_for(mini)["is_end"] is True
    state.set_assignment(mini, "2-4", None)
    state.set_assignment(mini, "5-6#2", None)
    assert state.nuclide_assignments == {}                 # empty spectra drop out
