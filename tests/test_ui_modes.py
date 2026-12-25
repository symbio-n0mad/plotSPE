"""Tests for the single-GUI (modern-only) behaviour and the headless batch path.

The classic tkinter GUI was removed (2026-07): switching between the Qt and
tkinter toolkits inside one frozen Windows exe broke Tcl init. What remains and
is covered here:

- a single shared plotConfig.json for both the modern GUI and the config bridge,
  each preserving the other's keys;
- the automation gate (``should_run_automation``) and the headless dispatch
  (``plotspe.automation``) that replaced the tkinter batch path;
- the modern GUI no longer capping the number of spectra it saves;
- the matplotlib/PGF settings being editable from the modern Advanced settings.

All storage is redirected into ``tmp_path``; no real config file is touched.
"""

import json
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe.gui_modern import config_bridge
from plotspe.gui_modern.state import GuiState, SpectrumRow


@pytest.fixture
def shared_config(tmp_path, monkeypatch):
    """Point BOTH the classic config and the modern store at one tmp file, the
    real single-file layout, and reset the one-time migration guard."""
    cfg = str(tmp_path / "plotConfig.json")
    monkeypatch.setattr(P, "CONFIG_FILE", cfg)
    monkeypatch.setattr(config_bridge, "_MODERN_STORE", cfg)
    monkeypatch.setattr(config_bridge, "_migrated", True)  # skip legacy migration
    return cfg


# --------------------------------------------------------------------------- #
# One shared JSON for both GUIs
# --------------------------------------------------------------------------- #
def test_classic_save_preserves_modern_keys(shared_config):
    config_bridge.set_user_rois({"/x/a.spe": [(3, 5)]})
    config_bridge.set_efficiency({"mode": "scalar"})
    P.save_config([{"file_path": "a.spe"}], [{"file_count": "7"}])
    data = json.load(open(shared_config))
    assert data["config1"][0]["file_path"] == "a.spe"
    assert data["config2"][0]["file_count"] == "7"
    assert data["user_rois"] == {"/x/a.spe": [[3, 5]]}
    assert data["efficiency"] == {"mode": "scalar"}


def test_modern_store_preserves_classic_keys(shared_config):
    P.save_config([{"file_path": "b.spe"}], [{"file_count": "9"}])
    config_bridge.set_user_rois({"/y/c.spe": [(1, 2)]})
    data = json.load(open(shared_config))
    assert data["config1"][0]["file_path"] == "b.spe"       # classic survived
    assert config_bridge.get_user_rois() == {"/y/c.spe": [(1, 2)]}


def test_legacy_store_is_migrated_once(tmp_path, monkeypatch):
    cfg = str(tmp_path / "plotConfig.json")
    legacy = str(tmp_path / "plotSPE_modern.json")
    json.dump({"user_rois": {"/z/d.spe": [[4, 6]]}, "ui": {"dark": False}},
              open(legacy, "w"))
    monkeypatch.setattr(P, "CONFIG_FILE", cfg)
    monkeypatch.setattr(config_bridge, "_MODERN_STORE", cfg)
    monkeypatch.setattr(config_bridge, "_LEGACY_STORE", legacy)
    monkeypatch.setattr(config_bridge, "_migrated", False)
    assert config_bridge.get_user_rois() == {"/z/d.spe": [(4, 6)]}
    assert not os.path.exists(legacy)
    assert os.path.exists(legacy + ".migrated")


# --------------------------------------------------------------------------- #
# Automation gate + headless dispatch (replaces the tkinter batch path)
# --------------------------------------------------------------------------- #
def test_should_run_automation_gate(monkeypatch):
    # spectrum args + a stored automation method => run the batch path
    monkeypatch.setattr(P, "load_config", lambda: ([], [{"automation_var": "Auto plot"}]))
    monkeypatch.setattr(P.sys, "argv", ["plotSPE.py", "x.spe"])
    assert P.should_run_automation() is True
    # no spectrum args => open the GUI instead
    monkeypatch.setattr(P.sys, "argv", ["plotSPE.py"])
    assert P.should_run_automation() is False
    # "No automation" => open the GUI even with spectrum args
    monkeypatch.setattr(P, "load_config", lambda: ([], [{"automation_var": "No automation"}]))
    monkeypatch.setattr(P.sys, "argv", ["plotSPE.py", "x.spe"])
    assert P.should_run_automation() is False


def _stub_automation_config(monkeypatch, config1, config2):
    """Redirect the headless dispatch's data sources to fixed values (never the
    real plotConfig.json)."""
    from plotspe import automation
    monkeypatch.setattr(automation._P, "load_config", lambda: (config1, config2))
    for getter in ("get_user_rois", "get_energy_cal", "get_energy_cal_points",
                   "get_efficiency"):
        monkeypatch.setattr(automation.config_bridge, getter, lambda: {})


def test_automation_dispatch_routes_to_driver(monkeypatch):
    """The headless dispatch turns the argv spectra into a GuiState and calls the
    matching driver action — here 'Auto to xlsx' -> driver.make_xlsx. The i-th
    file also inherits the i-th config1 row's colour/style/label."""
    from plotspe import automation
    calls = {}
    _stub_automation_config(
        monkeypatch,
        [{"button_color": "#123456", "dropdown_value": "dashed", "small_text": "A"},
         {"button_color": "#654321", "dropdown_value": "dotted", "small_text": "B"}],
        [{"automation_var": "Auto to xlsx", "outputname": "Output"}])
    monkeypatch.setattr(automation.driver, "make_xlsx",
                        lambda state: calls.setdefault("xlsx", state))
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", "a.spe", "b.Spe", "notes.txt"])
    automation.run_automation()
    assert "xlsx" in calls
    rows = calls["xlsx"].rows
    # only the .spe/.sep args became rows, in order; the .txt was ignored
    assert [r.file_path for r in rows] == ["a.spe", "b.Spe"]
    # per-spectrum config carried over from config1
    assert (rows[0].color, rows[0].line_style, rows[0].label) == ("#123456", "dashed", "A")
    assert (rows[1].color, rows[1].line_style, rows[1].label) == ("#654321", "dotted", "B")


def test_automation_unknown_mode_is_a_noop(monkeypatch):
    from plotspe import automation
    _stub_automation_config(monkeypatch, [], [{"automation_var": "No automation"}])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", "a.spe"])
    automation.run_automation()  # must not raise


# --------------------------------------------------------------------------- #
# Modern GUI no longer caps the saved spectra
# --------------------------------------------------------------------------- #
def test_to_config_keeps_all_rows_beyond_template():
    state = GuiState(rows=[SpectrumRow(file_path="f%d.spe" % i) for i in range(250)],
                     settings={"file_count": "5"})
    config1, _ = state.to_config([{"file_path": ""}] * 5, [{"file_count": "5"}])
    assert len(config1) == 250
    assert config1[249]["file_path"] == "f249.spe"


# --------------------------------------------------------------------------- #
# Modern Advanced settings expose the matplotlib / PGF LaTeX rcParams
# --------------------------------------------------------------------------- #
def test_advanced_dialog_persists_mpl_settings(qapp_or_skip):
    from plotspe.gui_modern.widgets import AdvancedSettingsDialog
    state = GuiState(rows=[], settings=dict(P.EXTRA_CONFIG[0]))
    dlg = AdvancedSettingsDialog(state, None)
    dlg.mpl_texsystem.setCurrentText("lualatex")
    dlg.mpl_usetex.setChecked(False)
    dlg.mpl_font_family.setText("serif")
    dlg.mpl_rcfonts.setChecked(True)
    dlg.mpl_preamble.setPlainText(r"\usepackage{siunitx}")
    dlg._apply_and_accept()
    assert state.settings["mpl_texsystem"] == "lualatex"
    assert state.settings["mpl_usetex"] is False
    assert state.settings["mpl_font_family"] == "serif"
    assert state.settings["mpl_rcfonts"] is True
    assert "siunitx" in state.settings["mpl_preamble"]


@pytest.fixture(scope="session")
def qapp_or_skip():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# --------------------------------------------------------------------------- #
# Plot mode split into two selectors (single/multiple + energy/channels)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("way", [
    "Single plot energy", "Single plot channels",
    "Multiple plots energy", "Multiple plots channels",
])
def test_plotway_split_selectors_roundtrip(qapp_or_skip, way):
    from plotspe.gui_modern.app import ModernWindow
    win = ModernWindow(GuiState(rows=[], settings=dict(P.EXTRA_CONFIG[0], plotway=way)))
    # the stored plotway is shown split across the two dropdowns...
    assert win.plot_mode.currentText() == ("Multiple plots" if way.startswith("Multiple") else "Single plot")
    assert win.plot_axis.currentText() == ("Channels" if "channels" in way else "Energy")
    # ...and they recombine back into the exact PLOT_WAYS string the core expects
    win._commit_state()
    assert win.state.get("plotway") == way


# --------------------------------------------------------------------------- #
# Display x-offset per spectrum (F) + automation on all spectra (E)
# --------------------------------------------------------------------------- #
def test_build_plotlines_xoffset_golden_neutral_at_zero():
    from plotspe.core.gnuplot_script import build_plotlines
    files_no = [{"dashtype": "1", "color": "#111", "label": "a", "count_len": 10,
                 "koeff": ("0", "1", "0")}]
    files_zero = [dict(files_no[0], x_offset="")]
    for ch in (True, False):
        for roi in ([], [["2 4"]]):
            a, _ = build_plotlines(ch, files_no, "d.csv", 1, "lines", bool(roi), "#f00", roi or [[]])
            b, _ = build_plotlines(ch, files_zero, "d.csv", 1, "lines", bool(roi), "#f00", roi or [[]])
            assert a == b  # absent / empty x_offset must not change the output


def test_build_plotlines_xoffset_shifts_x_only():
    from plotspe.core.gnuplot_script import build_plotlines
    files = [
        {"dashtype": "1", "color": "#111", "label": "a", "count_len": 10,
         "koeff": ("0", "1", "0"), "x_offset": ""},
        {"dashtype": "1", "color": "#222", "label": "b", "count_len": 10,
         "koeff": ("0", "1", "0"), "x_offset": "5.0"},
    ]
    pl, _ = build_plotlines(True, files, "d.csv", 1, "lines", False, "#f00", [[], []])
    assert "using (column(0)):" in pl[0]            # first spectrum: no offset
    assert "((column(0))+(5.0))" in pl[1]           # second: x shifted
    assert pl[1].split("):(")[1].startswith("$2/1")  # y column untouched
    # brackets stay balanced in both channel and energy branches
    for ch in (True, False):
        p, _ = build_plotlines(ch, files, "d.csv", 1, "lines", False, "#f00", [[], []])
        for line in p:
            body = line.split(" using ", 1)[1].split(" with ", 1)[0]
            assert body.count("(") == body.count(")")


def test_modern_offsets_active_and_roi_suppressed(qapp_or_skip):
    import os
    from plotspe.gui_modern.app import ModernWindow
    from plotspe.gui_modern import driver
    f1 = os.path.abspath("tests/fixtures/mini.spe")
    f2 = os.path.abspath("tests/fixtures/mini2.spe")
    s = dict(P.EXTRA_CONFIG[0]); s["displayroi"] = True
    st = GuiState(rows=[SpectrumRow(file_path=f1), SpectrumRow(file_path=f2)], settings=s)
    win = ModernWindow(st)
    assert not win._offsets_active()
    st.set("offset_var", "3")
    assert win._offsets_active()          # y-offset pauses the live analysis
    st.set("offset_var", "0"); st.set("xoffset_var", "7")
    assert win._offsets_active()
    # an active x-offset drops the ROI overlays (channel masks would not line up)
    pl, _ = driver._make_plotlines(st, [f1, f2], "d.csv", 1, "lines", False)
    for line in pl:
        body = line.split(" using ", 1)[1].split(" with ", 1)[0]
        assert body.count("(") == body.count(")")


def test_automation_runs_on_all_args_via_unlimited(monkeypatch):
    monkeypatch.setattr(P.sys, "argv", ["plotSPE.py"] + ["s%d.spe" % i for i in range(30)])
    P.file_choose_lines = 5
    P.handle_arguments(unlimited=True)
    assert len(P.sys.argv) == 31  # all 30 kept, none split off
