"""Applying a passed ``.json`` configuration — the GUI-free core (A002, part 2).

``plotspe.core.configfile.apply_config_file`` is the one function behind the
drop, the menu, the program start and the automation: check the template,
keep the previous state as ``plotConfig.previous.json``, merge by the rules,
write. These tests exercise it without any GUI."""
import copy
import json
import os

import pytest

import plotSPE as P
from plotspe.core import configfile
from plotspe.gui_modern import config_bridge
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key

DEFAULTS = P.EXTRA_CONFIG[0]


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def _write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        if isinstance(data, str):
            f.write(data)
        else:
            json.dump(data, f)
    return str(path)


def _row(path, label="", color="#112233", style="dashed"):
    return {"file_path": path, "button_color": color, "dropdown_value": style,
            "small_text": label, "enabled": True}


# what is stored before a template arrives
CURRENT = {
    "config1": [_row("alt1.spe", "alt"), _row("alt2.spe")],
    "config2": [dict(DEFAULTS, xlabel="alt x", automation_var="No automation")],
    "user_rois": {"/alt/a.spe": [[1, 2]]},
    "energy_cal": {"/alt/a.spe": [0.0, 1.0, 0.0]},
    "energy_cal_points": {"/alt/a.spe": [{"channel": 1.0, "energy_kev": 2.0}]},
    "efficiency": {"mode": "curve", "curve": {"k": 1}},
    "sessions": {"nur alt": {"config1": [], "config2": [{"xlabel": "s-alt"}]},
                 "beide": {"config1": [], "config2": [{"xlabel": "s-alt"}]}},
    "recent_files": ["r1.spe", "r2.spe"],
    "ui": {"dark": False, "geometry": [1, 2, 3, 4]},
    "fremder_schluessel": {"bleibt": True},
}

# a complete template
TEMPLATE = {
    "config1": [_row("neu1.SPE", "eins", "#abcdef", "dotted"),
                _row("C:/Daten ä/neu 2.Spe", "zwei")],
    "config2": [{"xlabel": "neu x", "automation_var": "Auto add",
                 "gridcheck": True, "alter_schluessel": "bleibt"}],
    "user_rois": {"/neu/n.spe": [[10, 20], [30, 40]]},
    "energy_cal": {"/neu/n.spe": [1.5, 0.5, 0.0]},
    "energy_cal_points": {"/neu/n.spe": [
        {"channel": 100.0, "channel_sigma": None, "energy_kev": 661.66,
         "energy_sigma": None, "label": "Cs-137"}]},
    "efficiency": {"mode": "scalar", "curve": None, "points": []},
    "sessions": {"nur neu": {"config1": [], "config2": [{"xlabel": "s-neu"}]},
                 "beide": {"config1": [], "config2": [{"xlabel": "s-neu"}]}},
    "recent_files": ["soll-nicht.spe"],
    "ui": {"dark": True, "geometry": [9, 9, 9, 9]},
}


# --------------------------------------------------------------------------- #
# validity
# --------------------------------------------------------------------------- #
INVALID = {
    "not json": '{"config1": [], "config2": [{}',
    "plain text": "Hallo, ich bin keine Konfiguration",
    "json list": "[1, 2, 3]",
    "json string": '"config1"',
    "empty object": "{}",
    "other json": '{"name": "package", "version": "1.0"}',
    "config1 missing": '{"config2": [{}]}',
    "config1 not a list": '{"config1": {"file_path": "a.spe"}, "config2": [{}]}',
    "config1 not rows": '{"config1": ["a.spe", 3], "config2": [{}]}',
    "config2 missing": '{"config1": []}',
    "config2 empty": '{"config1": [], "config2": []}',
    "config2 not a list": '{"config1": [], "config2": {"xlabel": "x"}}',
    "config2[0] not an object": '{"config1": [], "config2": ["x"]}',
    "empty file": "",
    "blank file": "  \n ",
}


@pytest.mark.parametrize("case", sorted(INVALID))
def test_invalid_templates_are_refused_with_a_message_naming_the_file(tmp_path, case):
    path = _write(tmp_path / "Vorlage ä.Json", INVALID[case])
    before = _bytes(path)
    with pytest.raises(configfile.ConfigError) as err:
        configfile.read_config_template(path)
    assert "Vorlage ä.Json" in str(err.value)
    assert _bytes(path) == before


def test_missing_template_and_folder_are_refused(tmp_path):
    with pytest.raises(configfile.ConfigError) as err:
        configfile.read_config_template(str(tmp_path / "gibt es nicht.json"))
    assert "gibt es nicht.json" in str(err.value)
    folder = tmp_path / "ordner.json"
    folder.mkdir()
    with pytest.raises(configfile.ConfigError):
        configfile.read_config_template(str(folder))


def test_binary_garbage_is_refused(tmp_path):
    path = tmp_path / "x.json"
    path.write_bytes(b"\xff\xfe\x00\x01\x02")
    with pytest.raises(configfile.ConfigError):
        configfile.read_config_template(str(path))


def test_minimal_and_full_templates_are_accepted(tmp_path):
    minimal = {"config1": [], "config2": [{}]}
    assert configfile.read_config_template(
        _write(tmp_path / "a.json", minimal)) == minimal
    assert configfile.read_config_template(
        _write(tmp_path / "b.JSON", TEMPLATE)) == TEMPLATE
    # written by a Windows editor: UTF-8 with byte-order mark
    bom = tmp_path / "c.json"
    bom.write_bytes(b"\xef\xbb\xbf" + json.dumps(minimal).encode("utf-8"))
    assert configfile.read_config_template(str(bom)) == minimal


# --------------------------------------------------------------------------- #
# merge rules
# --------------------------------------------------------------------------- #
def test_merge_follows_the_rules_and_modifies_neither_input():
    current, template = copy.deepcopy(CURRENT), copy.deepcopy(TEMPLATE)
    merged = configfile.merge_config(current, template, DEFAULTS)
    assert current == CURRENT and template == TEMPLATE          # pure

    # config1 / config2 replace the working state
    assert merged["config1"] == TEMPLATE["config1"]
    settings = merged["config2"][0]
    assert settings["xlabel"] == "neu x"
    assert settings["automation_var"] == "Auto add"
    assert settings["gridcheck"] is True
    assert settings["alter_schluessel"] == "bleibt"             # unknown key kept
    # ... settings the template lacks come from the DEFAULTS, not from before
    assert settings["ylabel"] == DEFAULTS["ylabel"]
    assert settings["plotstyle"] == DEFAULTS["plotstyle"]
    assert set(DEFAULTS) <= set(settings)
    assert len(merged["config2"]) == 1

    # the extras are taken over
    for key in ("user_rois", "energy_cal", "energy_cal_points", "efficiency"):
        assert merged[key] == TEMPLATE[key], key

    # sessions: added, same name -> the template's wins
    assert merged["sessions"] == {
        "nur alt": CURRENT["sessions"]["nur alt"],
        "nur neu": TEMPLATE["sessions"]["nur neu"],
        "beide": TEMPLATE["sessions"]["beide"],
    }

    # untouched
    assert merged["recent_files"] == CURRENT["recent_files"]
    assert merged["ui"] == CURRENT["ui"]
    assert merged["fremder_schluessel"] == CURRENT["fremder_schluessel"]

    # no shared objects: changing the result changes neither input
    merged["config1"][0]["file_path"] = "x"
    merged["user_rois"]["/neu/n.spe"].append([1, 1])
    merged["sessions"]["beide"]["config2"][0]["xlabel"] = "x"
    merged["config2"][0]["xlabel"] = "x"
    assert current == CURRENT and template == TEMPLATE


@pytest.mark.parametrize("key", ["user_rois", "energy_cal", "energy_cal_points",
                                 "efficiency"])
def test_an_extra_the_template_lacks_becomes_empty(key):
    template = copy.deepcopy(TEMPLATE)
    del template[key]
    merged = configfile.merge_config(CURRENT, template, DEFAULTS)
    assert merged[key] == {}
    assert CURRENT[key]                                         # there was something


def test_template_without_sessions_keeps_the_existing_ones():
    template = {"config1": [], "config2": [{}]}
    merged = configfile.merge_config(CURRENT, template, DEFAULTS)
    assert merged["sessions"] == CURRENT["sessions"]
    assert merged["config1"] == []
    assert merged["config2"] == [dict(DEFAULTS)]
    # nothing stored at all yet
    fresh = configfile.merge_config({}, template, DEFAULTS)
    assert "sessions" not in fresh and "recent_files" not in fresh


def test_hand_written_values_cannot_break_the_program():
    """Numbers where the program expects text become text; nonsense falls
    back to the default or is dropped — the result always loads."""
    template = {
        "config1": [{"file_path": 5, "small_text": None, "dropdown_value": 7,
                     "button_color": ["rot"]},
                    {"file_path": "ok.spe"}],
        "config2": [{"xrange1": 100, "xrange2": 2000.5, "eff_var": 2,
                     "xlabel": None, "ylabel": ["a"], "roicolor": 7,
                     "gridcheck": {"a": 1}, "logcheck": True,
                     "bordercolor": "#ff0000"}],
        "user_rois": ["keine", "zuordnung"],
        "energy_cal": {"/a.spe": "x", "/b.spe": [1.0, 2.0]},
        "energy_cal_points": {"/a.spe": [5, {"channel": 1.0, "energy_kev": 2.0}],
                              "/b.spe": 7},
        "efficiency": [1, 2],
        "sessions": {"gut": {"config1": [], "config2": [{}]}, "kaputt": 5},
    }
    merged = configfile.merge_config(CURRENT, template, DEFAULTS)
    s = merged["config2"][0]
    assert (s["xrange1"], s["xrange2"], s["eff_var"]) == ("100", "2000.5", "2")
    assert s["xlabel"] == DEFAULTS["xlabel"] and s["ylabel"] == DEFAULTS["ylabel"]
    assert s["roicolor"] is None and s["bordercolor"] == "#ff0000"
    assert s["gridcheck"] == DEFAULTS["gridcheck"] and s["logcheck"] is True
    assert merged["config1"][0] == {"file_path": "", "small_text": "",
                                    "dropdown_value": "line", "button_color": None}
    assert merged["user_rois"] == {} and merged["efficiency"] == {}
    assert merged["energy_cal"] == {"/b.spe": [1.0, 2.0]}
    assert merged["energy_cal_points"] == {
        "/a.spe": [{"channel": 1.0, "energy_kev": 2.0}]}
    assert set(merged["sessions"]) == {"nur alt", "beide", "gut"}
    # and the whole thing becomes a working state without an exception
    state = config_bridge.state_from_store(merged)
    assert [r.file_path for r in state.rows] == ["ok.spe"]
    assert state.energy_cal == {"/b.spe": [1.0, 2.0, 0.0]}


# --------------------------------------------------------------------------- #
# apply_config_file: check -> previous -> merge -> write
# --------------------------------------------------------------------------- #
@pytest.fixture
def cfg(tmp_path):
    """A stored config in its own folder; returns its path."""
    folder = tmp_path / "programm"
    folder.mkdir()
    return _write(folder / "plotConfig.json", CURRENT)


def test_apply_writes_the_merged_config_and_keeps_the_previous_state(cfg, tmp_path):
    template = _write(tmp_path / "vorlage.json", TEMPLATE)
    template_before = _bytes(template)
    result = configfile.apply_config_file(template, cfg, DEFAULTS)
    assert result == configfile.merge_config(CURRENT, TEMPLATE, DEFAULTS)
    assert configfile.read_object(cfg) == result
    previous = os.path.join(os.path.dirname(cfg), "plotConfig.previous.json")
    assert configfile.previous_path(cfg) == previous
    assert configfile.read_object(previous) == CURRENT          # the state before
    assert _bytes(template) == template_before                  # template untouched
    assert sorted(os.listdir(os.path.dirname(cfg))) == [
        "plotConfig.json", "plotConfig.previous.json"]


def test_applying_the_previous_file_undoes_the_step(cfg, tmp_path):
    template = _write(tmp_path / "vorlage.json", TEMPLATE)
    configfile.apply_config_file(template, cfg, DEFAULTS)
    previous = configfile.previous_path(cfg)
    back = configfile.apply_config_file(previous, cfg, DEFAULTS)
    for key in ("config1", "config2", "user_rois", "energy_cal",
                "energy_cal_points", "efficiency", "recent_files", "ui"):
        assert back[key] == CURRENT[key], key
    # previous.json now holds the state that was just replaced: a redo
    assert configfile.read_object(previous)["config2"][0]["xlabel"] == "neu x"
    again = configfile.apply_config_file(previous, cfg, DEFAULTS)
    assert again["config2"][0]["xlabel"] == "neu x"


@pytest.mark.parametrize("case", sorted(INVALID))
def test_an_invalid_template_changes_nothing(cfg, tmp_path, case):
    before = _bytes(cfg)
    template = _write(tmp_path / "kaputt.json", INVALID[case])
    saved = []
    with pytest.raises(configfile.ConfigError):
        configfile.apply_config_file(template, cfg, DEFAULTS,
                                     save_current=lambda: saved.append(1))
    assert saved == []                         # not even the working state was saved
    assert _bytes(cfg) == before
    assert os.listdir(os.path.dirname(cfg)) == ["plotConfig.json"]


def test_persist_false_touches_nothing_on_disk(cfg, tmp_path):
    before = _bytes(cfg)
    template = _write(tmp_path / "vorlage.json", TEMPLATE)
    saved = []
    result = configfile.apply_config_file(template, cfg, DEFAULTS, persist=False,
                                          save_current=lambda: saved.append(1))
    assert result == configfile.merge_config(CURRENT, TEMPLATE, DEFAULTS)
    assert saved == []
    assert _bytes(cfg) == before
    assert os.listdir(os.path.dirname(cfg)) == ["plotConfig.json"]


def test_the_working_state_is_saved_before_the_previous_file_is_written(cfg, tmp_path):
    template = _write(tmp_path / "vorlage.json", TEMPLATE)
    unsaved = dict(CURRENT, config2=[dict(DEFAULTS, xlabel="noch nicht gespeichert")])

    def save_current():
        assert not os.path.exists(configfile.previous_path(cfg))
        _write(cfg, unsaved)

    configfile.apply_config_file(template, cfg, DEFAULTS, save_current=save_current)
    previous = configfile.read_object(configfile.previous_path(cfg))
    assert previous["config2"][0]["xlabel"] == "noch nicht gespeichert"


def test_first_start_without_config_file_keeps_the_defaults_as_previous(tmp_path):
    cfg = str(tmp_path / "plotConfig.json")
    template = _write(tmp_path / "vorlage.json", TEMPLATE)
    configfile.apply_config_file(template, cfg, DEFAULTS)
    previous = configfile.read_object(configfile.previous_path(cfg))
    assert configfile.config_problem(previous) is None          # can be applied
    assert previous == {"config1": [], "config2": [dict(DEFAULTS)]}
    assert configfile.read_object(cfg)["config2"][0]["xlabel"] == "neu x"


def test_unreadable_stored_config_is_rescued_when_a_template_is_applied(tmp_path):
    cfg = str(tmp_path / "plotConfig.json")
    with open(cfg, "wb") as f:
        f.write(b"{ kaputt")
    template = _write(tmp_path / "vorlage.json", TEMPLATE)
    configfile.apply_config_file(template, cfg, DEFAULTS)
    rescued = [n for n in os.listdir(tmp_path) if ".corrupt-" in n]
    assert len(rescued) == 1
    assert _bytes(os.path.join(str(tmp_path), rescued[0])) == b"{ kaputt"
    assert configfile.read_object(cfg)["config1"] == TEMPLATE["config1"]


def test_previous_file_follows_a_redirected_config(tmp_path):
    cfg = _write(tmp_path / "Meine Einstellung ä.JSON", CURRENT)
    template = _write(tmp_path / "v.json", TEMPLATE)
    configfile.apply_config_file(template, cfg, DEFAULTS)
    assert os.path.exists(str(tmp_path / "Meine Einstellung ä.previous.JSON"))


@pytest.mark.parametrize("name", [
    "vorlage.json", "VORLAGE.JSON", "Vorlage.Json", "vorlage.jSoN",
    os.path.join("Unter Ordner ä", "Meine Größe Zählrate.json"),
])
def test_template_paths_relative_absolute_spaces_umlauts_both_slashes(
        cfg, tmp_path, monkeypatch, name):
    """Qt hands out ``C:/…`` on Windows, the shell ``C:\\…``; a command line
    may name the file relative to the working directory."""
    work = tmp_path / "arbeit"
    (work / os.path.dirname(name)).mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(work)
    _write(name, TEMPLATE)
    absolute = os.path.abspath(name)
    before = _bytes(cfg)
    for spelling in (name, name.replace(os.sep, "/"), absolute,
                     absolute.replace("\\", "/"),
                     os.path.join(".", name)):
        _write(cfg, CURRENT)
        result = configfile.apply_config_file(spelling, cfg, DEFAULTS)
        assert result["config2"][0]["xlabel"] == "neu x", spelling
        assert configfile.read_object(cfg) == result
    assert before  # (the stored config was replaced each time)


# --------------------------------------------------------------------------- #
# the config_bridge entry point and the state built from a config
# --------------------------------------------------------------------------- #
def _working_state():
    a = os.path.abspath("tests/fixtures/mini.spe")
    b = os.path.abspath("tests/fixtures/mini2.spe")
    state = GuiState(
        rows=[SpectrumRow(file_path=a, color="#123456", line_style="dotted",
                          label="Probe ä"),
              SpectrumRow(file_path=b, color="#654321", enabled=False)],
        settings=dict(DEFAULTS, xlabel="Kanal", gridcheck=True,
                      title_var="Größe", customcommands="set key off",
                      automation_var="Auto ROI count"))
    state.add_user_roi(a, 10, 20)
    state.add_user_roi(b, 3, 4)
    state.set_energy_cal(a, [1.0, 0.5, 0.001])
    state.set_cal_points(a, [{"channel": 100.0, "channel_sigma": 0.5,
                              "energy_kev": 661.66, "energy_sigma": None,
                              "label": "Cs-137"}])
    state.efficiency = {"mode": "curve", "curve": {"coeffs": [1.0, 2.0]},
                        "points": [{"energy_kev": 100.0, "efficiency": 0.1}]}
    return state


def _same_state(got, want):
    assert got.rows == want.rows
    assert got.settings == want.settings
    assert got.user_rois == want.user_rois
    assert got.energy_cal == want.energy_cal
    assert got.energy_cal_points == want.energy_cal_points
    assert got.efficiency == want.efficiency


def test_export_then_apply_restores_the_working_state(_isolated_config, tmp_path):
    """Save configuration as… -> apply: rows, settings, ROIs, calibrations,
    efficiency come back; plotConfig.json is not touched by the export."""
    state = _working_state()
    config_bridge.add_recent_files(["vorher.spe"])
    config_bridge.set_ui_prefs(dark=False)
    before = _bytes(_isolated_config)
    template = str(tmp_path / "Meine Vorlage ä.json")
    config_bridge.export_config(template, state)
    assert _bytes(_isolated_config) == before                   # export: no touch
    assert configfile.config_problem(configfile.read_object(template)) is None

    # the program moves on to something else entirely ...
    config_bridge.save_state(GuiState(rows=[SpectrumRow(file_path="anders.spe")],
                                      settings=dict(DEFAULTS, xlabel="anders")))
    config_bridge.set_user_rois({"/anders.spe": [(1, 2)]})
    # ... and the template brings the state back
    store = config_bridge.apply_config_file(template)
    _same_state(config_bridge.load_state(), state)
    _same_state(config_bridge.state_from_store(store), state)
    assert config_bridge.get_recent_files() == ["vorher.spe"]
    assert config_bridge.get_ui_pref("dark") is False
    assert os.path.exists(config_bridge.previous_config_path())


def test_bridge_apply_saves_the_running_state_first(_isolated_config, tmp_path):
    template = _write(tmp_path / "v.json", TEMPLATE)
    running = _working_state()
    config_bridge.apply_config_file(template, current_state=running)
    previous = configfile.read_object(config_bridge.previous_config_path())
    _same_state(config_bridge.state_from_store(previous), running)
    loaded = config_bridge.load_state()
    assert loaded.settings["xlabel"] == "neu x"
    assert loaded.user_rois == {"/neu/n.spe": [(10, 20), (30, 40)]}


def test_bridge_apply_without_persist_leaves_the_config_byte_identical(
        _isolated_config, tmp_path):
    config_bridge.save_state(_working_state())
    before = _bytes(_isolated_config)
    template = _write(tmp_path / "v.json", TEMPLATE)
    store = config_bridge.apply_config_file(template, persist=False)
    assert store["config2"][0]["automation_var"] == "Auto add"
    assert _bytes(_isolated_config) == before
    assert os.listdir(os.path.dirname(_isolated_config)) == ["plotConfig.json"]


def test_bridge_apply_refuses_an_invalid_file_and_changes_nothing(
        _isolated_config, tmp_path):
    config_bridge.save_state(_working_state())
    before = _bytes(_isolated_config)
    bad = _write(tmp_path / "kaputt.json", '{"config1": []')
    with pytest.raises(config_bridge.ConfigError):
        config_bridge.apply_config_file(bad, current_state=GuiState())
    assert _bytes(_isolated_config) == before
    assert os.listdir(os.path.dirname(_isolated_config)) == ["plotConfig.json"]


def test_user_roi_keys_of_a_template_address_the_same_files(_isolated_config, tmp_path):
    """ROIs exported for a file are found again for that file after applying
    (the per-file key is the normalized absolute path)."""
    state = _working_state()
    a = state.rows[0].file_path
    template = str(tmp_path / "v.json")
    config_bridge.export_config(template, state)
    config_bridge.apply_config_file(template)
    loaded = config_bridge.load_state()
    assert loaded.user_rois_for(a) == [(10, 20)]
    assert loaded.energy_cal_for(a) == [1.0, 0.5, 0.001]
    assert user_roi_key(a) in loaded.energy_cal_points
