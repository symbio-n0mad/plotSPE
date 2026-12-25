"""A031 — the Soll list: every entry of the menu (A027) is either
automatable, with the automation mode(s) that do the same without the
window, or not, with the reason (only purely interactive things: marker,
zoom, view, dialogs to try things out, settings, assigning a peak to a
nuclide).

Checked against the real program: the menu entries are the Soll list of
tests/test_ui_layout_a027.py (which that file checks against the window);
every mode named here must be in the dispatch table of the automation and
in the dialog's mode list; every mode of the dispatch table needs evidence
that its OUTPUT is right — a named content test or a golden of the
automation harness (tools/regression/auto_goldens.py).

The principle (A031): a new menu entry makes test_ui_layout_a027 fail until
it is in its Soll list, and then this test until it is classified here — a
new action gets a mode or a reason. (That the principle is written down in the
developers' working rules is checked by test_ws_grundsatz_a031.py, which needs
those rules and is not part of the published tree.)"""
import os
import re

import pytest

from plotspe import automation
from plotspe.gui_modern.state import AUTOMATION_GROUPS, AUTOMATION_MODES
from tests.test_ui_layout_a027 import SOLL
from tools.regression import auto_goldens

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: menu method -> the modes doing it without the window (automatable), or
#: the reason why there is none (a str)
AUTOMATABLE = {
    # File: what the window loads/keeps — the automation takes its files and
    # a .json configuration as arguments instead
    "_add_spectra_dialog": "loads files into the window; the automation "
                           "takes them as arguments",
    "_load_session": "working state of the window",
    "_save_session": "working state of the window",
    "_load_config_dialog": "a .json among the arguments is applied",
    "_save_config_as": "writes the configuration the automation reads",
    "_save_config": "writes the configuration the automation reads",
    # Spectra
    "_act_add": ("Auto add",),
    "_act_subtract": ("Auto subtract (>= 0)", "Auto subtract (neg. allowed)"),
    "_act_add_aligned": ("Auto add (energy-aligned)",),
    "_act_subtract_aligned": ("Auto subtract (energy-aligned, >= 0)",
                              "Auto subtract (energy-aligned, neg. allowed)"),
    "_act_rebin": ("Auto rebin",),                                   # A031
    "_act_convert_chn": ("Auto spe/chn convert",),
    "_act_convert_spe": ("Auto spe/chn convert",),
    "_act_metadata": ("Auto metadata export",),
    # Analysis
    "_apply_user_rois_to_all": "edits the user ROIs of the window "
                               "(interactive); the automation uses the "
                               "stored ones",
    "_clear_user_rois": "edits the user ROIs of the window (interactive)",
    "_clear_user_rois_all": "edits the user ROIs of the window (interactive)",
    "_fit_peak_at_marker": "needs the marker (interactive); the headless "
                           "fit report is Auto peak evaluation",
    "_find_peaks_to_rois": ("Auto find peaks",),                     # A031
    # the nuclide assignment itself is interactive (exception); the mode
    # uses the stored or the unambiguous automatic one
    "_act_decay": ("Auto decay correction",),                        # A031
    # the calibration dialog itself is interactive (fitting points); its
    # result applied to the files is the mode
    "_open_energy_cal": ("Auto apply energy calibration",),          # A031
    # the curve dialog is interactive; the efficiency-corrected output is
    # in the csv/xlsx export
    "_open_efficiency": ("Auto spe-to-csv", "Auto to xlsx"),
    "_open_nuclide_library": "a setting (the library the other actions use)",
    "_open_batch_eval": ("Auto peak evaluation", "Auto ROI evaluation"),
    # Output
    "_act_show_plot": ("Auto plot",),          # target "interactive window"
    "_act_save_plot": ("Auto plot", "Auto gp-export"),   # pdf/png/pgf, .gp
    "_act_csv": ("Auto spe-to-csv",),
    "_act_xlsx": ("Auto to xlsx",),
    "_act_hdtv": ("Auto to HDTV",),
    # the net values of the ROIs (ROI panel) are in Auto ROI evaluation
    "_act_roi": ("Auto ROI count", "Auto ROI evaluation"),
    "_act_export_gp": ("Auto gp-export",),
    # View, Settings, Help: what the window shows and how it is set up
    "_set_theme": "view",
    "_refresh_preview": "view",
    "_on_autorefresh_action": "view",
    "_toggle_fullscreen": "view",
    "_set_language": "view (language of the window, A039)",
    "_open_settings": "a settings dialog (the automation uses its settings)",
    "_open_automation_dialog": "sets up the automation itself",
    "_open_help": "help",
    "_open_documentation": "help (opens the HTML handbook, A042)",
    "_open_about": "help",
}

#: mode -> evidence that its output is right: "tests/<file>.py::<test>" or
#: "golden:<key>" of the automation harness
EVIDENCE = {
    "Auto plot": ["tests/test_ui_layout_a027.py::"
                  "test_old_config_with_pdf_target_loads_keeps_it_and_auto_plots_pdf"],
    "Auto gp-export": ["tests/test_gp_script_content.py::"
                       "test_auto_gp_export_writes_the_same_script_and_data"],
    "Auto add": ["golden:add"],
    "Auto subtract (>= 0)": ["golden:sub0"],
    "Auto subtract (neg. allowed)": ["golden:subneg", "golden:sub_ratio"],
    "Auto add (energy-aligned)": ["golden:add_aligned"],
    "Auto subtract (energy-aligned, >= 0)": [
        "tests/test_a021_nachlese.py::"
        "test_p2_each_mode_writes_the_same_file_as_the_window"],
    "Auto subtract (energy-aligned, neg. allowed)": ["golden:sub_aligned"],
    "Auto rebin": ["tests/test_automation_a031.py::"
                   "test_rebin_sums_the_channels_and_keeps_the_energies",
                   "golden:rebin3"],
    "Auto spe/chn convert": ["golden:convert_mixed"],
    "Auto apply energy calibration": [
        "tests/test_automation_a031.py::"
        "test_apply_calibration_writes_the_stored_one_into_the_file"],
    "Auto ROI count": ["golden:roi", "golden:roi_lt"],
    "Auto peak evaluation": ["tests/test_batch_eval_automation.py::"
                             "test_folder_run_writes_the_golden"],
    "Auto ROI evaluation": ["tests/test_batch_eval_automation.py::"
                            "test_folder_run_writes_the_golden"],
    "Auto find peaks": ["tests/test_automation_a031.py::"
                        "test_find_peaks_lists_the_peaks_where_they_were_put"],
    "Auto decay correction": [
        "tests/test_automation_a031.py::"
        "test_decay_correction_at_the_target_of_the_config"],
    "Auto spe-to-csv": ["golden:csv", "golden:csv_eff"],
    "Auto to xlsx": ["tests/test_xlsx_export.py::"
                     "test_auto_to_xlsx_writes_the_formula_workbook_from_the_chn_spe"],
    "Auto to HDTV": ["golden:hdtv"],
    "Auto metadata export": ["tests/test_automation_a031.py::"
                             "test_metadata_export_writes_the_numbers_of_the_file"],
}


def _modes(entry):
    return entry if isinstance(entry, tuple) else ()


def test_every_menu_entry_is_classified():
    menu = {name for _menu, name, _keys in SOLL}
    assert set(AUTOMATABLE) == menu
    for name, entry in AUTOMATABLE.items():
        assert isinstance(entry, tuple) and entry or (
            isinstance(entry, str) and entry.strip()), name


@pytest.mark.parametrize("name", sorted(
    n for n, e in AUTOMATABLE.items() if isinstance(e, tuple)))
def test_every_automatable_entry_has_its_modes(name):
    for mode in AUTOMATABLE[name]:
        assert mode in automation._DISPATCH, mode
        assert mode in AUTOMATION_MODES, mode


def test_the_window_only_actions_of_the_order_have_modes():
    """The actions A031 found only in the window (Bestand 2026-11-25)."""
    for name, mode in [("_act_rebin", "Auto rebin"),
                       ("_find_peaks_to_rois", "Auto find peaks"),
                       ("_act_decay", "Auto decay correction"),
                       ("_open_energy_cal", "Auto apply energy calibration")]:
        assert mode in _modes(AUTOMATABLE[name])


def test_modes_list_dispatch_and_groups_agree():
    modes = [m for _g, ms in AUTOMATION_GROUPS for m in ms]
    assert len(modes) == len(set(modes))            # each in one group
    assert ["No automation"] + modes == AUTOMATION_MODES
    assert set(modes) == set(automation._DISPATCH)


def test_every_mode_has_evidence_of_a_right_output():
    assert set(EVIDENCE) == set(automation._DISPATCH)
    goldens = {e["key"]: e["mode"] for e in auto_goldens.ENTRIES}
    for mode, refs in EVIDENCE.items():
        assert refs, mode
        for ref in refs:
            if ref.startswith("golden:"):
                assert goldens.get(ref[7:]) == mode, ref
                continue
            path, func = ref.split("::")
            with open(os.path.join(REPO, path), encoding="utf-8") as f:
                assert re.search(r"^def %s\(" % re.escape(func), f.read(),
                                 re.M), ref
