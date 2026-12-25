"""A031 in the window: "Automation at start…" shows the modes grouped and
the parameters of the chosen mode; the windows that do the same action by
hand use (and store) the same config keys — Rebin… its factor, Find peaks
its threshold and width, the decay dialog its target time; the metadata
export says where its file name is set (like Add up/Subtract/ROI report).

Offscreen; no modal dialog is opened (fixtures of test_decay_gui)."""
import os
from datetime import datetime

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

import plotSPE as P  # noqa: E402
from plotspe.gui_modern import labels  # noqa: E402
from plotspe.gui_modern.state import (  # noqa: E402
    AUTOMATION_GROUPS, AUTOMATION_MODES, AUTOMATION_PARAMETERS, GuiState,
    automation_hint)
from tests.test_decay_gui import (  # noqa: E402,F401
    _area, _dialog, _state, qapp, spec, track, win)

DEFAULTS = P.EXTRA_CONFIG[0]


def _automation_dialog(track, **settings):
    from plotspe.gui_modern.widgets import AutomationDialog
    state = GuiState(rows=[], settings=dict(DEFAULTS, **settings))
    dlg = AutomationDialog(state)
    track(dlg)
    return state, dlg


# --------------------------------------------------------------------------- #
# the dialog
# --------------------------------------------------------------------------- #
def test_modes_are_grouped_and_the_headings_cannot_be_chosen(track):
    _state_, dlg = _automation_dialog(track)
    model = dlg.mode.model()
    texts = [dlg.mode.itemText(i) for i in range(dlg.mode.count())]
    headings = [labels.AUTOMATION["group"] % g for g, _m in AUTOMATION_GROUPS]
    assert [g for g, _m in AUTOMATION_GROUPS] == [
        "Plot", "Combine spectra", "Convert", "Evaluate", "Export"]
    # every mode once, in the group order, under its heading
    assert dlg.mode_names() == AUTOMATION_MODES
    for (group, modes), head in zip(AUTOMATION_GROUPS, headings):
        i = texts.index(head)
        assert not model.item(i).isEnabled()
        assert not model.item(i).isSelectable()
        assert texts[i + 1:i + 1 + len(modes)] == modes
    assert len(texts) == len(AUTOMATION_MODES) + len(AUTOMATION_GROUPS)


@pytest.mark.parametrize("mode", AUTOMATION_MODES)
def test_only_the_parameters_of_the_chosen_mode_are_shown(track, mode):
    _state_, dlg = _automation_dialog(track, automation_var=mode)
    assert dlg.mode.currentText() == mode
    assert dlg.explanation.text() == automation_hint(mode)
    wanted = AUTOMATION_PARAMETERS.get(mode, ())
    for key, field in dlg.param_fields.items():
        assert dlg._param_form.isRowVisible(field) == (key in wanted), key
    assert dlg.parameters.isVisibleTo(dlg) == bool(wanted)


def test_ok_stores_the_parameters_under_their_config_keys(track):
    state, dlg = _automation_dialog(track, rebin_factor="2")
    assert dlg.param_fields["rebin_factor"].text() == "2"
    dlg.mode.setCurrentText("Auto rebin")
    dlg.param_fields["rebin_factor"].setText(" 5 ")
    dlg.param_fields["peak_threshold"].setText("6")
    dlg.param_fields["decay_target"].setText("2026-12-24 18:00:00")
    dlg._apply_and_accept()
    s = state.settings
    assert s["automation_var"] == "Auto rebin"
    assert (s["rebin_factor"], s["peak_threshold"], s["decay_target"]) == (
        "5", "6", "2026-12-24 18:00:00")


@pytest.mark.parametrize("mode, key, value, says", [
    ("Auto rebin", "rebin_factor", "", "required"),
    ("Auto rebin", "rebin_factor", "1", "whole number >= 2"),
    ("Auto find peaks", "peak_fwhm", "breit", "not a positive number"),
    ("Auto decay correction", "decay_target", "morgen", "not a timestamp"),
])
def test_an_unusable_parameter_is_not_stored(track, mode, key, value, says):
    state, dlg = _automation_dialog(track)
    before = dict(state.settings)
    dlg.mode.setCurrentText(mode)
    dlg.param_fields[key].setText(value)
    dlg._apply_and_accept()
    assert state.settings == before
    assert says in dlg.param_error.text()
    assert dlg.result() == 0                      # still open


@pytest.mark.parametrize("key, value, says", [
    ("peak_threshold", "abc", "not a positive number"),
    ("peak_fwhm", "-1", "not a positive number"),
    ("decay_target", "morgen", "not a timestamp"),
])
def test_a_hidden_unusable_parameter_is_not_stored_either(track, key, value,
                                                          says):
    """A037 Punkt 9: the field belongs to another mode (hidden) - still
    checked, nothing stored, the dialog says which setting."""
    state, dlg = _automation_dialog(track)
    before = dict(state.settings)
    dlg.mode.setCurrentText("Auto plot")
    assert key not in dlg.shown_parameters()
    dlg.param_fields[key].setText(value)
    dlg._apply_and_accept()
    assert state.settings == before
    assert says in dlg.param_error.text() and key in dlg.param_error.text()
    assert dlg.result() == 0


# --------------------------------------------------------------------------- #
# the windows use the same keys
# --------------------------------------------------------------------------- #
def test_rebin_asks_with_the_stored_factor_and_stores_the_chosen(win,
                                                                 monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    asked = []

    def get_int(parent, title, text, value, *a, **k):
        asked.append(value)
        return 7, True
    monkeypatch.setattr(QInputDialog, "getInt", staticmethod(get_int))
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: QMessageBox.No))
    win.state.set("rebin_factor", "4")
    win._act_rebin()
    assert asked == [4]
    assert win.state.get("rebin_factor") == "7"
    win.state.set("rebin_factor", "")           # nothing stored: 2 as before
    win._act_rebin()
    assert asked == [4, 2]


def test_find_peaks_uses_the_stored_search_parameters(win, monkeypatch):
    from plotspe.gui_modern import driver
    seen = []
    monkeypatch.setattr(driver, "detect_peaks",
                        lambda state, path=None, **kw: seen.append(kw) or [])
    win._find_peaks_to_rois()
    assert seen[-1] == {"fwhm": 4.0, "threshold": 3.0}   # as always
    win.state.set("peak_threshold", "20")
    win.state.set("peak_fwhm", "6")
    win._find_peaks_to_rois()
    assert seen[-1] == {"fwhm": 6.0, "threshold": 20.0}
    win.state.set("peak_threshold", "x")
    win._find_peaks_to_rois()
    assert len(seen) == 2                       # not searched, said why
    assert "peak search threshold" in win.statusBar().currentMessage()


def test_the_decay_dialog_stores_its_target_for_the_automation(track, spec):
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 650))
    from plotspe.gui_modern.decay_ui import _qdt
    dlg.target_edit.setDateTime(_qdt(datetime(2024, 12, 24, 18, 0, 0)))
    assert dlg.save() is True
    assert state.get("decay_target") == "2024-12-24T18:00:00"
    from plotspe.core import auto_outputs
    assert auto_outputs.decay_target_of(state.get("decay_target")) == \
        datetime(2024, 12, 24, 18, 0, 0)


def test_metadata_export_says_where_its_name_is_set(win):
    win.state.set("outputname", "Messreihe")
    win._act_metadata()
    dlg = win.captured[-1]
    text = dlg.name_note.text()
    assert text.startswith("Save to file… writes Messreihe.txt.")
    assert text.endswith(labels.OUTPUT_NAME_NOTE)
