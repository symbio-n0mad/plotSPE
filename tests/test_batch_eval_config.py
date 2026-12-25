"""A024 Punkt 1: the config key "batch_eval" — round trips.

An older plotConfig.json without the key loads and is saved back without
it (byte for byte the same); stored settings come back equal through the
config file, a template (.json) and a session; the key is one of the
modern keys (``_MODERN_KEYS``: an old separate store folds it in).

All config files hermetic (``conftest.py``)."""
import json
import os

import plotSPE as P
from plotspe.core import batch_eval as B
from plotspe.core import configfile
from plotspe.gui_modern import config_bridge
from plotspe.gui_modern.state import GuiState, SpectrumRow

DEFAULTS = P.EXTRA_CONFIG[0]
STORED = B.config_of(B.EvalSettings(
    mode="rois", energies_kev=(661.7, 1332.5), tolerance_kev=(2.0, 4.0),
    fwhm_kev=1.8, threshold=4.0, width_fwhm=2.0), "xlsx")


def _raw():
    with open(P.CONFIG_FILE, "rb") as f:
        return f.read()


def _json():
    return json.loads(_raw().decode("utf-8"))


def test_old_config_without_the_key_loads_and_saves_unchanged():
    state = GuiState(rows=[SpectrumRow(file_path="a.spe")],
                     settings=dict(DEFAULTS, outputname="alt"))
    config_bridge.save_state(state)            # as plotSPE wrote it before
    before = _raw()
    assert "batch_eval" not in _json()
    loaded = config_bridge.load_state()
    assert loaded.batch_eval is None
    assert config_bridge.get_batch_eval() is None
    config_bridge.save_state(loaded)
    assert _raw() == before


def test_classic_config_gets_no_key():
    P.save_config([], [dict(DEFAULTS)])
    config_bridge.save_state(config_bridge.load_state())
    assert "batch_eval" not in _json()


def test_stored_settings_round_trip_through_the_file():
    config_bridge.save_state(GuiState(settings=dict(DEFAULTS)))
    config_bridge.set_batch_eval(STORED)
    assert _json()["batch_eval"] == STORED
    assert config_bridge.get_batch_eval() == STORED
    state = config_bridge.load_state()
    assert state.batch_eval == STORED
    before = _raw()
    config_bridge.save_state(state)
    assert _raw() == before
    settings, fmt = B.settings_from_config(state.batch_eval)
    assert settings.tolerance_kev == (2.0, 4.0) and fmt == "xlsx"


def test_template_and_session_carry_the_settings(tmp_path):
    state = GuiState(rows=[SpectrumRow(file_path="a.spe")],
                     settings=dict(DEFAULTS), batch_eval=dict(STORED))
    config_bridge.save_state(GuiState(settings=dict(DEFAULTS)))
    template = tmp_path / "vorlage.json"
    config_bridge.export_config(str(template), state)
    with open(str(template), encoding="utf-8") as f:
        assert json.load(f)["batch_eval"] == STORED
    assert config_bridge.get_batch_eval() is None      # not stored by it
    config_bridge.apply_config_file(str(template))
    assert config_bridge.get_batch_eval() == STORED
    config_bridge.save_session("s", state)
    config_bridge.set_batch_eval(B.config_of(B.EvalSettings(), "txt"))
    assert config_bridge.load_session("s").batch_eval == STORED


def test_template_without_the_key_keeps_the_stored_settings(tmp_path):
    P.save_config([], [dict(DEFAULTS)])
    config_bridge.set_batch_eval(STORED)
    template = tmp_path / "alt.json"
    template.write_text(json.dumps({"config1": [], "config2": [dict(DEFAULTS)]}),
                        encoding="utf-8")
    config_bridge.apply_config_file(str(template))
    assert config_bridge.get_batch_eval() == STORED
    merged = configfile.merge_config({"batch_eval": {"fwhm_kev": 9}},
                                     {"config1": [], "config2": [{}],
                                      "batch_eval": STORED}, DEFAULTS)
    assert merged["batch_eval"] == STORED


def test_unusable_values_fall_back():
    with open(P.CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump({"config1": [], "config2": [dict(DEFAULTS)],
                   "batch_eval": [1, 2]}, f)
    assert config_bridge.get_batch_eval() is None
    assert config_bridge.load_state().batch_eval is None
    with open(P.CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump({"config1": [], "config2": [dict(DEFAULTS)],
                   "batch_eval": {"tolerance_kev": -1, "format": "pdf",
                                  "energies_kev": [100]}}, f)
    got = config_bridge.get_batch_eval()
    assert got["tolerance_kev"] == B.DEFAULT_TOLERANCE_KEV
    assert got["format"] == "txt" and got["energies_kev"] == [100.0]


def test_the_key_is_a_modern_key(monkeypatch):
    """An old separate store (plotSPE_modern.json) is folded in once —
    with the settings of the batch evaluation, since the key is one of
    ``_MODERN_KEYS``."""
    assert "batch_eval" in config_bridge._MODERN_KEYS
    legacy = config_bridge._LEGACY_STORE
    with open(legacy, "w", encoding="utf-8") as f:
        json.dump({"batch_eval": STORED}, f)
    monkeypatch.setattr(config_bridge, "_migrated", False)
    assert config_bridge.load_state().batch_eval == STORED
    assert os.path.exists(legacy + ".migrated")
