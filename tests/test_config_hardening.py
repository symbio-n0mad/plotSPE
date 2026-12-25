"""The program's own config file and saved sessions are made safe like a
template (A002).

- Valid JSON with values the program cannot use (``"xlabel": 100``,
  ``"gridcheck": "false"``, ``"sessions": []``) no longer stops the start:
  such values are corrected, nothing else changes.
- What cannot be corrected that way (``"config1": [1, 2]``, ``"config2":
  "x"``) is treated like a broken file: kept as ``corrupt-``, reported, start
  with the defaults.
- A sound config comes back unchanged — the golden-harness configs, a config
  of the tkinter era, a config as the modern GUI writes it.
- Yes/no values written as text are read as the word they are.
- A saved session loads completely or not at all.

Everything lives in the hermetic per-test config folder (``conftest.py``);
no window is shown (offscreen)."""
import copy
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe.core import configfile
from plotspe.gui_modern import config_bridge
from plotspe.gui_modern.state import GuiState, SpectrumRow

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINI = os.path.join(REPO, "tests", "fixtures", "mini.spe")
DEFAULTS = P.EXTRA_CONFIG[0]


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def _put(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _rescued(cfg):
    folder = os.path.dirname(cfg)
    return [n for n in os.listdir(folder) if ".corrupt-" in n]


# --------------------------------------------------------------------------- #
# sound configs stay exactly as they are
# --------------------------------------------------------------------------- #
_PALETTE = ["#0000ff", "#00aa00", "#ff8800", "#aa00aa", "#008888"]


def _harness_config(overrides):
    """What tools/regression/gp_capture.py and auto_capture.py save."""
    cfg1 = [dict(d) for d in P.DEFAULT_CONFIG]
    for i, d in enumerate(cfg1):
        d["button_color"] = _PALETTE[i % len(_PALETTE)]
    cfg2 = [dict(DEFAULTS)]
    cfg2[0].update({"automation_var": "Auto gp-export", "outputname": "g",
                    "displayroi": True, "roicolor": "#ff0000", "file_count": "5"})
    cfg2[0].update(overrides)
    return {"config1": cfg1, "config2": cfg2}


def _tkinter_config():
    """A config of the tkinter era: five fixed rows without ``enabled``,
    settings without the matplotlib/engine keys, a legacy key."""
    settings = {k: v for k, v in DEFAULTS.items()
                if not k.startswith("mpl_") and k != "plot_engine"}
    settings.update(xlabel="Kanal", logcheck=True, roicolor="#00ff00",
                    alter_schluessel="bleibt")
    rows = [{"file_path": "", "button_color": None, "dropdown_value": "line",
             "small_text": ""} for _ in range(5)]
    rows[0].update(file_path="/Users/seb/Messung/Ra226.SPE",
                   button_color="#ff0000", small_text="Ra")
    return {"config1": rows, "config2": [settings]}


def _modern_config():
    """As the modern GUI writes it: rows with ``enabled``, all extras."""
    return {
        "config1": [{"file_path": MINI, "button_color": "#0000ff",
                     "dropdown_value": "points", "small_text": "",
                     "enabled": False}],
        "config2": [dict(DEFAULTS, gridcheck=True, xrange1="10")],
        "recent_files": [MINI], "sessions": {"s": {"config1": [],
                                                    "config2": [dict(DEFAULTS)]}},
        "user_rois": {MINI: [[1, 4]]}, "energy_cal": {MINI: [0.0, 1.0, 0.0]},
        "energy_cal_points": {}, "efficiency": {"mode": "scalar"},
        "ui": {"dark": True, "geometry": [1, 2, 3, 4]},
    }


_Y2_KEYS = ("y2range1", "y2range2", "logy2", "y2tics")


def _before_a005_config():
    """As the modern GUI wrote it before A005: rows with their own
    efficiency but no ``y_axis``, settings without the y2 keys."""
    data = _modern_config()
    data["config1"][0].update(efficiency="2", eff_mode="scalar")
    data["config2"] = [{k: v for k, v in DEFAULTS.items() if k not in _Y2_KEYS}]
    return data


_X2_KEYS = ("x2_unit", "x2tics", "x2label_auto")


def _before_a006_config():
    """As the modern GUI wrote it before A006: with the y2 keys, without
    the keys of the second x axis."""
    data = _modern_config()
    data["config1"][0].update(efficiency="2", eff_mode="scalar", y_axis=2)
    data["config2"] = [{k: v for k, v in DEFAULTS.items() if k not in _X2_KEYS}]
    data["config2"][0].update(showx2=True, x2label="Wellenlänge")
    return data


SOUND_CONFIGS = {
    "harness single_energy_log_grid": _harness_config(
        {"logcheck": True, "gridcheck": True, "logx": True}),
    "harness two_offset_eff": _harness_config(
        {"offset_var": "1", "eff_var": "2", "divliv_var": True}),
    "harness secondary_axes": _harness_config(
        {"showx2": True, "showy2": True, "x2label": "E2", "y2label": "C2"}),
    "tkinter era": _tkinter_config(),
    "modern": _modern_config(),
    "before A005": _before_a005_config(),
    "before A006": _before_a006_config(),
}


@pytest.mark.parametrize("name", SOUND_CONFIGS)
def test_sound_configs_are_read_unchanged(_isolated_config, name):
    data = SOUND_CONFIGS[name]
    _put(_isolated_config, data)
    assert P.config_parts(copy.deepcopy(data)) == (data["config1"], data["config2"])
    assert P.load_config() == (data["config1"], data["config2"])
    assert configfile.read_stored(_isolated_config) == data
    assert configfile.rescue_unreadable(_isolated_config) is None


@pytest.mark.parametrize("name", SOUND_CONFIGS)
def test_sound_configs_load_and_save_to_the_same_content(_isolated_config, name):
    """GUI load -> save: what was stored comes back. As ever, the modern GUI
    writes ``enabled`` for each row and keeps the number of slots, but
    re-creates the blank ones (no file) with its own blank values; every
    spectrum row, every setting and every extra is unchanged. Since A004
    each spectrum row also gets its own ``efficiency``/``eff_mode`` — the
    values it inherited (``eff_var`` and the stored global mode) — and
    since A005 its ``y_axis`` (1 = primary, as before). Settings an older
    config lacks (the y2 keys) are not added by loading and saving."""
    data = SOUND_CONFIGS[name]
    _put(_isolated_config, data)
    config_bridge.save_state(config_bridge.load_state())
    stored = configfile.read_object(_isolated_config)
    new_fields = ("enabled", "efficiency", "eff_mode", "y_axis")

    def spectra(rows):
        return [{k: v for k, v in r.items() if k not in new_fields}
                for r in rows if r.get("file_path")]

    for key, value in data.items():
        if key == "config1":
            assert spectra(stored[key]) == spectra(value)
            assert len(stored[key]) == len(value)
            inherited = [(r.get("efficiency", data["config2"][0]["eff_var"]),
                          r.get("eff_mode",
                                data.get("efficiency", {}).get("mode", "scalar")))
                         for r in value if r.get("file_path")]
            assert [(r["efficiency"], r["eff_mode"]) for r in stored[key]
                    if r.get("file_path")] == inherited
            # A005: every spectrum row keeps its axis (primary if none)
            assert [r["y_axis"] for r in stored[key] if r.get("file_path")]                 == [r.get("y_axis", 1) for r in value if r.get("file_path")]
            # blank slots carry none: an automation argument there takes eff_var
            assert all("efficiency" not in r and "y_axis" not in r
                       for r in stored[key] if not r.get("file_path"))
        else:
            assert stored[key] == value, key


def test_harness_config_written_by_save_config_is_read_back_unchanged(_isolated_config):
    """The automation goldens run on exactly this: save_config, then main()
    -> load_config."""
    data = _harness_config({"plotway": "Multiple plots channels",
                            "plotstyle": "Steps", "displayroi": False})
    P.save_config(data["config1"], data["config2"])
    before = _bytes(_isolated_config)
    assert P.load_config() == (data["config1"], data["config2"])
    assert _bytes(_isolated_config) == before


# --------------------------------------------------------------------------- #
# unusable values in the program's own file
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def start(qapp, monkeypatch):
    """``start()`` builds the window like the program start; no modal
    dialog may open; windows are disposed of afterwards."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QMessageBox, QInputDialog
    from plotspe.gui_modern import app as app_module

    def forbidden(*args, **kwargs):
        raise AssertionError("a modal dialog was opened")

    for name in ("warning", "critical", "information", "question", "about"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(forbidden))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(forbidden))
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    made = []

    def _start(argv=()):
        win = app_module.build_app(list(argv))
        made.append(win)
        return win

    yield _start
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


def test_unusable_values_are_corrected_and_the_program_starts(_isolated_config, start):
    data = {
        "config1": [{"file_path": MINI, "button_color": 7, "dropdown_value": None,
                     "small_text": 12, "enabled": "false"},
                    {"file_path": 5}],
        "config2": [dict(DEFAULTS, xlabel=100, ylabel=["?"], gridcheck="false",
                         logcheck="TRUE", displayroi="vielleicht", eff_var=2)],
        "sessions": [], "recent_files": "kein Verzeichnis", "ui": [],
        "user_rois": ["x"], "energy_cal": {MINI: "kaputt"},
        "energy_cal_points": {MINI: 3}, "efficiency": "curve",
    }
    _put(_isolated_config, data)
    win = start()
    assert _rescued(_isolated_config) == []
    assert win.xlabel.text() == "100"
    assert win.ylabel.text() == DEFAULTS["ylabel"]
    assert win.grid.isChecked() is False
    assert win.logscale.isChecked() is True
    assert win.displayroi.isChecked() is DEFAULTS["displayroi"]
    assert win.eff.text() == "2"
    assert [r.file_path for r in win.state.rows] == [MINI]
    row = win.state.rows[0]
    assert row.enabled is False and row.label == "" and row.line_style == "line"
    assert win.state.user_rois == {} and win.state.energy_cal == {}
    assert win.state.efficiency == {}
    assert config_bridge.list_sessions() == []
    assert config_bridge.get_recent_files() == []
    # writing works, too: the unusable extras are replaced, the rest stays
    config_bridge.add_recent_files([MINI])
    config_bridge.set_ui_prefs(dark=False)
    config_bridge.save_session("neu", win.state)
    assert config_bridge.list_sessions() == ["neu"]
    assert config_bridge.get_ui_pref("dark") is False
    assert len(config_bridge.get_recent_files()) == 1
    win.close()
    stored = configfile.read_object(_isolated_config)
    assert stored["config2"][0]["xlabel"] == "100"
    assert stored["config2"][0]["gridcheck"] is False


@pytest.mark.parametrize("classic", [
    {"config1": [1, 2], "config2": [dict(DEFAULTS)]},
    {"config1": [], "config2": "x"},
    {"config1": {"file_path": "a.spe"}, "config2": [dict(DEFAULTS)]},
    {"config1": [], "config2": []},
    {"config1": [], "config2": [["xlabel", "x"]]},
    {"config2": [dict(DEFAULTS)]},
], ids=["config1-numbers", "config2-text", "config1-object", "config2-empty",
        "config2-list", "config1-missing"])
def test_an_unusable_classic_part_is_kept_aside_and_the_program_starts(
        _isolated_config, start, classic):
    data = dict(classic, sessions={"teuer": {"config1": [],
                                             "config2": [dict(DEFAULTS)]}})
    _put(_isolated_config, data)
    raw = _bytes(_isolated_config)
    assert P.load_config() == (P.DEFAULT_CONFIG, P.EXTRA_CONFIG)  # reading only
    assert _rescued(_isolated_config) == []
    win = start()
    rescued = _rescued(_isolated_config)
    assert len(rescued) == 1
    assert _bytes(os.path.join(os.path.dirname(_isolated_config), rescued[0])) == raw
    assert rescued[0] in win.statusBar().currentMessage()
    assert win.state.rows == [] and win.xlabel.text() == DEFAULTS["xlabel"]


def test_a_file_with_only_the_modern_extras_is_not_broken(_isolated_config, start):
    _put(_isolated_config, {"recent_files": [MINI], "ui": {"dark": True}})
    win = start()
    assert _rescued(_isolated_config) == []
    assert win.xlabel.text() == DEFAULTS["xlabel"]
    assert config_bridge.get_recent_files() == [MINI]


# --------------------------------------------------------------------------- #
# yes/no values written as text
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("text, expected", [
    ("false", False), ("False", False), (" FALSE ", False), ("0", False),
    ("no", False), ("off", False), ("", False),
    ("true", True), ("TRUE", True), ("1", True), ("yes", True), ("on", True),
])
def test_yes_no_text_in_a_template_is_read_as_the_word(text, expected):
    incoming = {"config1": [{"file_path": "a.spe", "enabled": text}],
                "config2": [{"gridcheck": text, "displayroi": text}]}
    merged = configfile.merge_config({}, incoming, DEFAULTS)
    assert merged["config2"][0]["gridcheck"] is expected
    assert merged["config2"][0]["displayroi"] is expected
    assert merged["config1"][0]["enabled"] is expected


def test_yes_no_values_that_are_no_word_fall_back_to_the_default():
    incoming = {"config1": [{"file_path": "a.spe", "enabled": "kaputt"}],
                "config2": [{"gridcheck": "vielleicht", "displayroi": [1],
                             "logcheck": 1, "logx": None, "showx1": False}]}
    merged = configfile.merge_config({}, incoming, DEFAULTS)
    settings = merged["config2"][0]
    assert settings["gridcheck"] is DEFAULTS["gridcheck"]
    assert settings["displayroi"] is DEFAULTS["displayroi"]
    assert merged["config1"][0]["enabled"] is True
    # what bool() reads correctly stays exactly as written
    assert settings["logcheck"] == 1 and settings["logx"] is None
    assert settings["showx1"] is False


# --------------------------------------------------------------------------- #
# sessions load completely or not at all
# --------------------------------------------------------------------------- #
def _choose_session(monkeypatch, name):
    from PySide6.QtWidgets import QInputDialog
    monkeypatch.setattr(QInputDialog, "getItem",
                        staticmethod(lambda *a, **k: (name, True)))


def test_a_hand_written_session_from_a_template_loads_completely(
        _isolated_config, start, monkeypatch, tmp_path):
    template = tmp_path / "vorlage.json"
    template.write_text(json.dumps({
        "config1": [], "config2": [dict(DEFAULTS)],
        "sessions": {"handarbeit": {
            "config1": [{"file_path": MINI, "small_text": 3, "enabled": "false"}],
            "config2": [{"xlabel": 100, "gridcheck": "false", "logcheck": "true"}],
            "user_rois": {MINI: [[2, 6]]}}}}), encoding="utf-8")
    win = start([str(template)])
    stored = configfile.read_object(_isolated_config)["sessions"]["handarbeit"]
    assert stored["config2"][0]["xlabel"] == "100"          # made safe on the way in
    _choose_session(monkeypatch, "handarbeit")
    win.grid.setChecked(True)
    win._load_session()
    assert win.windowTitle() == "plotSPE — handarbeit"
    assert win.xlabel.text() == "100"
    assert win.grid.isChecked() is False
    assert win.logscale.isChecked() is True
    assert [r.file_path for r in win.state.rows] == [MINI]
    assert win.state.rows[0].enabled is False and win.state.rows[0].label == ""
    assert [[tuple(iv) for iv in v] for v in win.state.user_rois.values()] == [[(2, 6)]]


def test_a_session_stored_with_unusable_values_loads_completely(_isolated_config, start,
                                                               monkeypatch):
    """A session already in the config file (hand-edited, older version) is
    made safe when it is loaded."""
    _put(_isolated_config, {
        "config1": [], "config2": [dict(DEFAULTS)],
        "sessions": {"alt": {"config1": [{"file_path": MINI, "button_color": 1}],
                             "config2": [{"xlabel": 7.5, "divliv_var": "no"}],
                             "user_rois": ["kaputt"], "energy_cal": [],
                             "energy_cal_points": {MINI: "x"}, "efficiency": [1]}}})
    win = start()
    _choose_session(monkeypatch, "alt")
    win.divliv.setChecked(True)
    win._load_session()
    assert win.windowTitle() == "plotSPE — alt"
    assert win.xlabel.text() == "7.5"
    assert win.divliv.isChecked() is False
    assert win.state.user_rois == {}
    loaded = config_bridge.load_session("alt")
    assert loaded.energy_cal == {} and loaded.energy_cal_points == {}
    assert loaded.efficiency == {}


@pytest.mark.parametrize("session", [
    {"config1": "x", "config2": [{}]},
    {"config1": [], "config2": []},
    {"config1": [3], "config2": [{}]},
    [],
    "nur Text",
], ids=["config1-text", "config2-empty", "config1-numbers", "list", "text"])
def test_an_unusable_session_changes_nothing_and_says_so(_isolated_config, start,
                                                        monkeypatch, session):
    _put(_isolated_config, {"config1": [{"file_path": MINI}],
                            "config2": [dict(DEFAULTS, xlabel="bleibt")],
                            "sessions": {"kaputt": session}})
    win = start()
    assert config_bridge.load_session("kaputt") is None
    _choose_session(monkeypatch, "kaputt")
    win._load_session()
    assert win.xlabel.text() == "bleibt"
    assert [r.file_path for r in win.state.rows] == [MINI]
    assert win.windowTitle() == "plotSPE"
    assert "kaputt" in win.statusBar().currentMessage()
    assert "no usable configuration" in win.statusBar().currentMessage()
