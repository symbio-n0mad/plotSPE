"""Dialog "Activity / count rate at time…" (A008), offscreen.

The dialog is built directly (never ``exec``-ed: no modal dialog on the
desktop); the window's entry points are checked by catching the dialog in
``_exec_dialog``. Values the dialog shows come from ``driver``/``core``
(tested in test_decay.py / test_decay_store.py); here: prefill from
``$DATE_MEA``, start <-> end, automatic/ambiguous/custom assignment,
entered efficiency, target buttons, saving (state + config file +
restart), clipboard, and the entries from the Peaks menu, the ROI panel,
the ROI card and the peak-fit dialog.

Synthetic spectrum: 1024 channels, E = ch keV, flat background 20 with
Gaussian peaks at 661.7 keV (Cs-137 only within 2 keV) and 122.06 keV
(Co-57 and Eu-152 within 2 keV), ROIs 650-674 and 112-132, $DATE_MEA
11/20/2024 10:13:01, live 3500 s, real 3600 s. Library numbers: the synthetic
test database (``tests/nucdb_synthetic.py``, invented values)."""
import math
import os
import re
import shutil
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

import plotSPE as P  # noqa: E402
from plotspe.core import configfile, decay, nuclides  # noqa: E402
from plotspe.gui_modern import config_bridge, driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key  # noqa: E402
from tests import nucdb_synthetic as syn  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]
START = datetime(2024, 11, 20, 10, 13, 1)
REAL = 3600.0


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def track(qapp, monkeypatch):
    """No modal dialog may open; windows/dialogs are disposed of; the
    application style sheet stays as it is (see test_inputs.track)."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QMessageBox, QInputDialog
    from plotspe.gui_modern import app as app_module

    def forbidden(*args, **kwargs):
        raise AssertionError("a modal dialog was opened")

    for name in ("warning", "critical", "information", "question", "about"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(forbidden))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(forbidden))
    monkeypatch.setattr(app_module, "theme_qss", lambda dark=True: qapp.styleSheet())
    made = []
    yield made.append
    for w in made:
        if hasattr(w, "_preview_timer"):
            w._preview_timer.stop()
        w.close()
        w.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


def _counts():
    c = [20] * 1024
    for center, height in ((661.7, 900.0), (122.06, 600.0)):
        for ch in range(int(center) - 15, int(center) + 16):
            c[ch] += int(round(height * math.exp(-(ch - center) ** 2 / (2 * 2.0 ** 2))))
    return c


def _write(path, date="11/20/2024 10:13:01", cal=True):
    counts = _counts()
    lines = ["$SPEC_ID:", "synthetic", "$SPEC_REM:", "DET# 1", "DETDESC# x", "AP# x",
             "$DATE_MEA:", date, "$MEAS_TIM:", "3500 3600", "$DATA:",
             "0 %d" % (len(counts) - 1)]
    lines += ["%8d" % c for c in counts]
    lines += ["$ROI:", "2", "650 674", "112 132", "$PRESETS:", "Live Time", "3500", "0"]
    if cal:
        lines += ["$ENER_FIT:", "0.0 1.0", "$MCA_CAL:", "3", "0.0 1.0 0.0 keV"]
    lines += ["$SHAPE_CAL:", "3", "1.0 0.0 0.0"]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


@pytest.fixture
def spec(tmp_path):
    return _write(str(tmp_path / "tc.spe"))


def _state(path, eff="1"):
    return GuiState(rows=[SpectrumRow(file_path=path, efficiency=eff)],
                    settings=dict(DEFAULTS, outputname="out", displayroi=True))


def _area(state, path, lo):
    from plotspe.gui_modern.app import _decay_area_from_roi
    row = next(r for r in driver.roi_analysis(state) if r["path"] == path and r["lo"] == lo)
    return _decay_area_from_roi(row)


def _dialog(track, state, area):
    from plotspe.gui_modern.decay_ui import DecayDialog
    dlg = DecayDialog(state, area)
    track(dlg)
    return dlg


def _rate(text, label):
    m = re.search(r"Count rate at %s[^\n]*?: ([0-9.e+-]+) 1/s" % label, text)
    return float(m.group(1)) if m else None


# =========================================================================== #
# prefill, start <-> end
# =========================================================================== #
def test_prefilled_from_date_mea_and_unique_assignment(track, spec):
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 650))
    assert dlg.stamp() == (START, False)
    assert "$DATE_MEA" in dlg.stamp_note.text()
    assert dlg.nuclide_combo.currentText() == "Cs-137"
    assert dlg.line_combo.currentData().energy_kev == 662.0
    assert "automatically" in dlg.assign_note.text()
    assert dlg.target_time() == START                     # default target: the start
    text = dlg.result_text()
    assert "Nuclide: Cs-137 662.000 keV" in text
    assert "not determinable" in text and "efficiency unknown" in text   # scalar 1
    # the numbers are driver.decay_evaluate's
    area = _area(state, spec, 650)
    ev = driver.decay_evaluate(state, spec, area["net"], area["net_sigma"],
                               nuclides.line_data(nuclides.find_line("Cs-137", 662.0)))
    assert _rate(text, "start") == pytest.approx(ev["result"].rate_start.value, rel=1e-4)


def test_switching_start_end_keeps_the_numbers(track, spec):
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 650))
    dlg.target_edit.setDateTime(dlg.target_edit.dateTime().addSecs(86400))
    before = dlg.result_text()
    dlg.stamp_end_radio.setChecked(True)
    assert dlg.stamp() == (START + timedelta(seconds=REAL), True)
    assert dlg.start_time() == START
    after = dlg.result_text()
    assert [_rate(before, k) for k in ("start", "end", "target")] == \
        [_rate(after, k) for k in ("start", "end", "target")]
    assert "given as the end" in after
    # a timestamp typed as the END: start = end - real time
    from plotspe.gui_modern.decay_ui import _qdt
    dlg.stamp_edit.setDateTime(_qdt(datetime(2024, 11, 21, 9, 0, 0)))
    assert dlg.start_time() == datetime(2024, 11, 21, 8, 0, 0)
    assert "your entry" in dlg.stamp_note.text()
    dlg.stamp_start_radio.setChecked(True)     # typed: the text stays
    assert dlg.stamp() == (datetime(2024, 11, 21, 9, 0, 0), False)
    assert dlg.start_time() == datetime(2024, 11, 21, 9, 0, 0)


def test_a_typed_timestamp_keeps_its_text_when_the_meaning_changes(track, spec):
    """Type the END time first (radio still "start"), then
    choose "is the end": the field keeps 12:00:00 and the start becomes
    12:00:00 - 1 h = 11:00:00 (before: the field jumped to 13:00:00 and the
    start stayed 12:00:00)."""
    from plotspe.gui_modern.decay_ui import _qdt
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 650))
    dlg.stamp_edit.setDateTime(_qdt(datetime(2024, 11, 21, 12, 0, 0)))
    dlg.stamp_end_radio.setChecked(True)
    assert dlg.stamp() == (datetime(2024, 11, 21, 12, 0, 0), True)
    assert dlg.start_time() == datetime(2024, 11, 21, 11, 0, 0)
    assert "given as the end" in dlg.result_text()


@pytest.mark.parametrize("date, start", [
    ("06/15/1999 08:00:00", datetime(1999, 6, 15, 8, 0, 0)),
    ("01/01/1900 00:00:00", datetime(1900, 1, 1, 0, 0, 0))])
def test_dates_from_1900_on_are_timestamps(track, tmp_path, date, start):
    """A $DATE_MEA before 2000 is a timestamp (the field was
    clamped to 2000-01-01 = "no timestamp" before)."""
    path = _write(str(tmp_path / "old.spe"), date=date)
    state = _state(path)
    dlg = _dialog(track, state, _area(state, path, 650))
    assert dlg.stamp() == (start, False)
    assert dlg.stamp_edit.text() != "— enter the timestamp —"
    assert "$DATE_MEA" in dlg.stamp_note.text()
    assert "Start: %s" % start.strftime("%Y-%m-%d %H:%M:%S") in dlg.result_text()


def test_ambiguous_peak_needs_a_choice(track, spec):
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 112))
    assert dlg.nuclide_combo.currentText() == "— choose —"
    assert "ambiguous" in dlg.assign_note.text()
    assert dlg.result_text() == "" and "choose a nuclide" in dlg.result_label.text()
    assert dlg.candidate_combo.count() == 3             # header + Co-57 + Eu-152
    dlg.candidate_combo.setCurrentIndex(2)               # Eu-152 122.0
    assert dlg.nuclide_combo.currentText() == "Eu-152"
    assert dlg.line_combo.currentData().energy_kev == 122.0
    assert "Nuclide: Eu-152 122.000 keV" in dlg.result_text()


def test_custom_nuclide_without_calibration(track, tmp_path):
    path = _write(str(tmp_path / "nocal.spe"), cal=False)
    state = _state(path, eff="0.04")
    area = _area(state, path, 650)
    assert area["centroid_kev"] is None
    dlg = _dialog(track, state, area)
    assert "no energy calibration" in dlg.assign_note.text()
    assert not dlg.candidate_combo.isEnabled()
    dlg.nuclide_combo.setCurrentText("Custom…")
    assert not dlg.custom_box.isHidden()
    dlg.custom_name.setText("Mo-99")
    dlg.custom_half_life.setText("66,5")              # decimal comma accepted
    dlg.custom_unit.setCurrentText("h")
    dlg.custom_p.setText("12.5")
    text = dlg.result_text()
    assert "Nuclide: Mo-99 (custom), T½ = 66.5 h, pγ = 12.5 %" in text
    # by hand: R0 = N/t_l * F, A = R0 / (0.04 * 0.125)
    lam = math.log(2) / (66.5 * 3600)
    r0 = area["net"] / 3500 * lam * REAL / (1 - math.exp(-lam * REAL))
    assert _rate(text, "start") == pytest.approx(r0, rel=1e-4)
    assert "Activity at start: " in text and "not determinable" not in text
    ev = dlg.evaluate()
    assert ev["result"].activity_start.value == pytest.approx(r0 / (0.04 * 0.125), rel=1e-12)
    dlg.custom_half_life.setText("-3")
    assert dlg.result_text() == "" and "positive" in dlg.result_label.text()


def test_entered_efficiency_gives_the_activity(track, spec):
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 650))
    assert "cannot be determined" in dlg.eff_label.text()
    dlg.eff_edit.setText("0.02")
    dlg.eff_sigma_edit.setText("0.001")
    ev = dlg.evaluate()
    assert ev["efficiency"][:2] == (0.02, 0.001)
    act = ev["result"].activity_start
    assert act.value == pytest.approx(ev["result"].rate_start.value / (0.02 * 0.801), rel=1e-12)
    assert "Activity at start: " in dlg.result_text() and "Bq" in dlg.result_text()


def test_target_buttons(track, spec):
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 650))
    dlg.target_end_btn.click()
    assert dlg.target_time() == START + timedelta(seconds=REAL)
    dlg.target_start_btn.click()
    assert dlg.target_time() == START
    before = datetime.now().replace(microsecond=0)
    dlg.target_now_btn.click()
    assert before <= dlg.target_time() <= datetime.now() + timedelta(seconds=1)


def test_spectrum_without_date_asks_for_the_timestamp(track, tmp_path):
    path = _write(str(tmp_path / "nodate.spe"), date="")
    state = _state(path)
    dlg = _dialog(track, state, _area(state, path, 650))
    assert dlg.stamp() == (None, False)
    assert dlg.stamp_edit.text() == "— enter the timestamp —"
    assert "enter the timestamp" in dlg.stamp_note.text()
    assert "no timestamp" in dlg.result_text()
    assert _rate(dlg.result_text(), "target") is None and _rate(dlg.result_text(), "start")
    from plotspe.gui_modern.decay_ui import _qdt
    dlg.stamp_edit.setDateTime(_qdt(START))
    dlg.target_edit.setDateTime(_qdt(START + timedelta(hours=5)))
    assert _rate(dlg.result_text(), "target") is not None


# =========================================================================== #
# save, restart, clipboard
# =========================================================================== #
def test_save_stores_assignment_and_timestamp_and_they_survive_a_restart(track, spec):
    state = _state(spec)
    area = _area(state, spec, 650)
    dlg = _dialog(track, state, area)
    saved = []
    dlg._on_saved = lambda: saved.append(True)
    from plotspe.gui_modern.decay_ui import _qdt
    dlg.stamp_end_radio.setChecked(True)
    dlg.stamp_edit.setDateTime(_qdt(datetime(2024, 11, 20, 11, 30, 0)))   # typed end
    dlg.target_edit.setDateTime(_qdt(datetime(2024, 12, 24, 18, 0, 0)))
    dlg.eff_edit.setText("0.02")
    assert dlg.save() is True and saved == [True]
    assert state.assignment_for(spec, "650-674") == {
        "nuclide": "Cs-137", "energy_kev": 662.0, "efficiency": 0.02}
    assert state.measurement_time_for(spec) == {
        "stamp": "2024-11-20T11:30:00", "is_end": True, "target": "2024-12-24T18:00:00"}
    # written to the config file: a restart has it, and the dialog prefills it
    loaded = config_bridge.load_state()
    assert loaded.nuclide_assignments == state.nuclide_assignments
    assert loaded.measurement_times == state.measurement_times
    again = _dialog(track, loaded, area)
    assert again.stamp() == (datetime(2024, 11, 20, 11, 30, 0), True)
    assert again.start_time() == datetime(2024, 11, 20, 10, 30, 0)
    assert again.target_time() == datetime(2024, 12, 24, 18, 0, 0)
    assert again.eff_edit.text() == "0.02"
    assert again.assign_note.text() == "stored assignment"
    # the user's timestamp now takes precedence over $DATE_MEA everywhere
    assert driver.decay_times(loaded, spec).start == datetime(2024, 11, 20, 10, 30, 0)


def test_saved_custom_assignment_and_reset_to_the_file(track, spec):
    state = _state(spec)
    area = _area(state, spec, 112)
    dlg = _dialog(track, state, area)
    dlg.nuclide_combo.setCurrentText("Custom…")
    dlg.custom_half_life.setText("2")
    dlg.custom_unit.setCurrentText("d")
    assert dlg.save()
    assert state.assignment_for(spec, "112-132")["custom"] is True
    assert state.measurement_time_for(spec) == {
        "stamp": None, "is_end": False, "target": "2024-11-20T10:13:01"}   # file's stamp
    again = _dialog(track, state, area)
    assert again.nuclide_combo.currentText() == "Custom…"
    assert again.custom_half_life.text() == "2.0" and again.custom_unit.currentText() == "d"
    # a typed timestamp, then "From file": nothing of the user's is stored
    from plotspe.gui_modern.decay_ui import _qdt
    again.stamp_edit.setDateTime(_qdt(datetime(2025, 1, 1)))
    again.reset_stamp()
    assert again.stamp() == (START, False)
    again.save()
    assert state.measurement_time_for(spec)["stamp"] is None


def test_nothing_is_saved_without_a_nuclide(track, spec):
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 112))
    assert dlg.save() is False and "choose a nuclide" in dlg.status_label.text()
    assert state.nuclide_assignments == {} and state.measurement_times == {}


def test_copy_puts_the_result_on_the_clipboard(track, qapp, spec):
    state = _state(spec, eff="0.05")
    dlg = _dialog(track, state, _area(state, spec, 650))
    qapp.clipboard().setText("")
    dlg.copy_to_clipboard()
    assert qapp.clipboard().text() == dlg.result_text()
    assert "Count rate at start" in qapp.clipboard().text()
    assert "Activity at end" in qapp.clipboard().text()
    assert dlg.status_label.text() == "Copied to the clipboard"


def test_dead_time_hint_for_short_lived_and_high_dead_time(track, tmp_path):
    path = _write(str(tmp_path / "dead.spe"))
    with open(path, encoding="utf-8") as f:
        text = f.read().replace("3500 3600", "3000 3600")         # 16.7 % dead
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    state = _state(path)
    dlg = _dialog(track, state, _area(state, path, 650))
    dlg.nuclide_combo.setCurrentText("Custom…")
    dlg.custom_half_life.setText("10")
    dlg.custom_unit.setCurrentText("min")                         # x = 4.2
    assert "constant live fraction" in dlg.warning_label.text()
    dlg.custom_unit.setCurrentText("a")
    assert dlg.warning_label.text() == ""


# =========================================================================== #
# entry points in the window
# =========================================================================== #
@pytest.fixture
def win(track, spec):
    from plotspe.gui_modern.app import ModernWindow
    w = ModernWindow(_state(spec))
    track(w)
    w._preview_timer.stop()
    w.captured = []
    w._exec_dialog = lambda dlg: (w.captured.append(dlg), track(dlg))
    return w


def test_peaks_menu_has_the_action_with_its_shortcut(win):
    # A027: the Peaks menu became part of "Analysis"
    peaks = [m for m in win._menus if m.title() == "&Analysis"][0]
    act = [a for a in peaks.actions() if a.text() == "Activity / count rate at time…"]
    assert len(act) == 1 and act[0].shortcut().toString() == "Ctrl+T"
    act[0].trigger()
    assert len(win.captured) == 1                 # first ROI without a selection
    assert win.captured[0].area["key"] == "112-132"


def test_roi_panel_button_and_double_click_use_the_selected_roi(win, spec):
    from plotspe.gui_modern.app import _roi_key
    win._update_roi_panel()
    rows = win._roi_rows
    assert [r["lo"] for r in rows] == [112, 650]
    win._roi_highlight = _roi_key(rows[1])
    win.roi_decay_btn.click()
    assert win.captured[-1].area["key"] == "650-674"
    assert win.captured[-1].area["label"] == "ROI 2"
    win._on_roi_row_double_clicked(0)
    assert win.captured[-1].area["key"] == "112-132"
    assert win._roi_highlight == _roi_key(rows[0])


def test_marker_in_an_roi_selects_it(win):
    win._update_roi_panel()
    win._roi_highlight = None
    win._marker_ref = driver.spectrum_view(win.state)
    win._marker_ch = 120
    win._act_decay()
    assert win.captured[-1].area["key"] == "112-132"


def test_no_roi_says_so(track, tmp_path):
    from plotspe.gui_modern.app import ModernWindow
    path = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), path)
    state = _state(path)
    w = ModernWindow(state)
    track(w)
    w._preview_timer.stop()
    w.captured = []
    w._exec_dialog = lambda dlg: w.captured.append(dlg)
    state.rows[0].file_path = str(tmp_path / "missing.spe")
    w._act_decay()
    assert w.captured == [] and "No ROI" in w.statusBar().currentMessage()


def test_roi_card_shows_the_assignment_and_the_shortcut(win, spec):
    from PySide6.QtWidgets import QLabel
    from plotspe.gui_modern.app import _RoiPopup
    win._update_roi_panel()
    row = [r for r in win._roi_rows if r["lo"] == 650][0]

    def texts(card):
        return [w.text() for w in card.findChildren(QLabel)]

    card = _RoiPopup(win, row)
    try:
        assert any("Ctrl+T" in t for t in texts(card))
        assert not any("Assigned" in t for t in texts(card))
    finally:
        card.deleteLater()
    win.state.set_assignment(spec, "650-674", {"nuclide": "Cs-137", "energy_kev": 662.0})
    card = _RoiPopup(win, row)
    try:
        assert "Cs-137 662.00 keV" in texts(card)
    finally:
        card.deleteLater()


def test_peak_fit_dialog_opens_the_decay_dialog_for_the_fitted_peak(win, spec):
    from plotspe.gui_modern.peaks_ui import PeakFitDialog
    fit = driver.fit_peaks_region(win.state, 650, 674, path=spec)
    assert fit["path"] == spec
    opened = []
    dlg = PeakFitDialog(fit, "fit", parent=win, on_activity=lambda i, p: opened.append((i, p)))
    win.captured.append(dlg)
    assert len(dlg.activity_buttons) == len(fit["result"].peaks) == 1
    dlg.activity_buttons[0].click()
    assert opened == [(1, fit["result"].peaks[0])]
    # the window's own wiring: _fit_peak_at_marker -> button -> decay dialog
    win._marker_ref = driver.spectrum_view(win.state, spec)
    win._marker_ch = 662
    win._fit_peak_at_marker()
    fit_dlg = win.captured[-1]
    fit_dlg.activity_buttons[0].click()
    decay_dlg = win.captured[-1]
    pk = fit["result"].peaks[0]
    assert decay_dlg.area["source"] == "Gaussian fit"
    assert decay_dlg.area["key"] == "650-674"
    assert decay_dlg.area["net"] == pytest.approx(pk.area)
    assert decay_dlg.area["centroid_kev"] == pytest.approx(pk.centroid)   # E = ch
    assert decay_dlg.nuclide_combo.currentText() == "Cs-137"


def test_window_minimum_width_unchanged_by_the_roi_panel_button(win):
    """The new button sits in the ROI panel's tool row (right side); the
    left panel, which sets the window's minimum width, is untouched."""
    assert win.roi_decay_btn.parent() is win.roi_apply_btn.parent()


def test_target_now_long_after_a_tc_measurement_keeps_start_and_end(track, spec):
    """A real Tc-99m measurement of 2024-11-20, "Now" = today:
    the target rate of Tc-99m decays to 0, the activities at the start and
    the end stay and the target says why it is 0."""
    state = _state(spec, eff="0.05")
    dlg = _dialog(track, state, _area(state, spec, 112))
    dlg.nuclide_combo.setCurrentText("Tc-99m")
    dlg.target_now_btn.click()
    assert dlg.target_time() - START > timedelta(days=270)
    text = dlg.result_text()
    start = re.search(r"Activity at start: (.*)", text).group(1)
    end = re.search(r"Activity at end: (.*)", text).group(1)
    assert "Bq" in start and "not determinable" not in start
    assert "Bq" in end and "not determinable" not in end
    target = re.search(r"Activity at target[^\n]*?: (.*)", text).group(1)
    assert target.startswith("0 Bq") and "decayed away" in target
    assert "net area is not positive" not in text


def test_target_far_before_keeps_start_and_end(track, spec):
    """A custom 1 s nuclide, target one day before: no target value, the
    start activity stays."""
    from plotspe.gui_modern.decay_ui import _qdt
    state = _state(spec, eff="0.05")
    dlg = _dialog(track, state, _area(state, spec, 112))
    dlg.nuclide_combo.setCurrentText("Custom…")
    dlg.custom_half_life.setText("1")
    dlg.custom_unit.setCurrentText("s")
    dlg.custom_p.setText("50")
    dlg.target_edit.setDateTime(_qdt(START - timedelta(days=1)))
    text = dlg.result_text()
    assert re.search(r"Count rate at target[^\n]*?: not representable \(the target "
                     r"time lies too far before", text)
    assert "Bq" in re.search(r"Activity at start: (.*)", text).group(1)


def _write_doublet(path):
    """Two peaks (645 and 665 keV, E = ch) inside ONE ROI 630-680."""
    counts = [20] * 1024
    for center in (645.0, 665.0):
        for ch in range(int(center) - 15, int(center) + 16):
            counts[ch] += int(round(800 * math.exp(-(ch - center) ** 2 / (2 * 2.0 ** 2))))
    lines = ["$SPEC_ID:", "doublet", "$SPEC_REM:", "DET# 1", "DETDESC# x", "AP# x",
             "$DATE_MEA:", "11/20/2024 10:13:01", "$MEAS_TIM:", "3500 3600", "$DATA:",
             "0 1023"] + ["%8d" % c for c in counts]
    lines += ["$ROI:", "1", "630 680", "$ENER_FIT:", "0.0 1.0", "$MCA_CAL:", "3",
              "0.0 1.0 0.0 keV", "$SHAPE_CAL:", "3", "1.0 0.0 0.0"]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


def test_multi_peak_fit_gives_each_peak_its_own_key(track, tmp_path):
    """A fit of two peaks in one window stores each peak under
    "lo-hi#k" (a single-peak fit under "lo-hi", tested above)."""
    from plotspe.gui_modern.app import ModernWindow
    path = _write_doublet(str(tmp_path / "doublet.spe"))
    w = ModernWindow(_state(path, eff="0.05"))
    track(w)
    w._preview_timer.stop()
    w.captured = []
    w._exec_dialog = lambda dlg: (w.captured.append(dlg), track(dlg))
    w._marker_ref = driver.spectrum_view(w.state, path)
    w._marker_ch = 655
    w._fit_peak_at_marker()
    fit_dlg = w.captured[-1]
    assert len(fit_dlg.activity_buttons) == 2
    areas = []
    for btn in fit_dlg.activity_buttons:
        btn.click()
        areas.append(w.captured[-1].area)
    assert [a["key"] for a in areas] == ["630-680#1", "630-680#2"]
    assert [round(a["centroid_kev"]) for a in areas] == [645, 665]
    dec = w.captured[-1]
    dec.nuclide_combo.setCurrentText("Custom…")
    dec.custom_half_life.setText("3")
    assert dec.save()
    assert list(w.state.assignments_for(path)) == ["630-680#2"]


def test_shortcut_text_is_the_platforms(win, spec):
    """The card and the tooltip name the shortcut as the
    platform writes it (Cmd on macOS) — QKeySequence's native text."""
    from PySide6.QtGui import QKeySequence
    from PySide6.QtWidgets import QLabel
    from plotspe.gui_modern import app as app_module
    native = QKeySequence("Ctrl+T").toString(QKeySequence.NativeText)
    assert app_module._shortcut_text("Ctrl+T") == native
    win._update_roi_panel()
    card = app_module._RoiPopup(win, win._roi_rows[0])
    try:
        assert ("Activity / count rate at time…: %s" % native
                in [w.text() for w in card.findChildren(QLabel)])
    finally:
        card.deleteLater()
    assert native in win.roi_decay_btn.toolTip()


# =========================================================================== #
# overflow before the measurement and a date before 1900
# =========================================================================== #
def test_tc99m_target_200_days_before_shows_the_new_numbers(track, spec):
    """Tc-99m with the ROI's sigma, target 200 days before the start
    (exponent 554): the dialog shows the target rate — before, the
    sigma overflowed, the slot raised and the label kept the OLD numbers."""
    from plotspe.gui_modern.decay_ui import _qdt
    state = _state(spec, eff="0.05")
    dlg = _dialog(track, state, _area(state, spec, 112))
    dlg.nuclide_combo.setCurrentText("Tc-99m")
    target = START - timedelta(days=200)
    dlg.target_edit.setDateTime(_qdt(target))
    label = dlg.result_label.text()
    assert "Count rate at target %s" % target.strftime("%Y-%m-%d %H:%M:%S") in label
    rate = _rate(dlg.result_text(), "target")
    lam = math.log(2) / (6.0 * 3600)
    assert rate == pytest.approx(_rate(dlg.result_text(), "start")
                                 * math.exp(lam * 200 * 86400), rel=1e-4)
    assert " ± " in re.search(r"Count rate at target[^\n]*", dlg.result_text()).group(0)


def test_custom_one_second_ten_minutes_before_and_reopening_after_save(track, spec):
    """Custom T1/2 = 1 s, target 10 min before (exponent 416), saved —
    the dialog opens again (before, its constructor raised) and shows it."""
    from plotspe.gui_modern.decay_ui import _qdt
    state = _state(spec, eff="0.05")
    area = _area(state, spec, 112)
    dlg = _dialog(track, state, area)
    dlg.nuclide_combo.setCurrentText("Custom…")
    dlg.custom_half_life.setText("1")
    dlg.custom_unit.setCurrentText("s")
    dlg.custom_half_life_sigma.setText("0.01")
    dlg.custom_p.setText("50")
    target = START - timedelta(minutes=10)
    dlg.target_edit.setDateTime(_qdt(target))
    assert _rate(dlg.result_text(), "target") is not None
    assert dlg.save()
    again = _dialog(track, state, area)              # must not raise
    assert again.target_time() == target
    assert _rate(again.result_text(), "target") is not None
    assert "Count rate at target" in again.result_label.text()


def test_any_failure_clears_the_result_instead_of_keeping_it(track, spec, monkeypatch):
    state = _state(spec, eff="0.05")
    dlg = _dialog(track, state, _area(state, spec, 650))
    assert dlg.result_text()

    def broken(*args, **kwargs):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(driver, "decay_evaluate", broken)
    dlg.target_now_btn.click()
    assert dlg.result_text() == ""
    assert "could not compute: kaputt" in dlg.result_label.text()


def test_a_date_before_1900_is_not_used_silently(track, tmp_path):
    """The field asks for a timestamp (date before 1900) — then there
    is no start and no target rate, not a computation from 1850."""
    path = _write(str(tmp_path / "old.spe"), date="01/01/1850 00:00:00")
    state = _state(path)
    dlg = _dialog(track, state, _area(state, path, 650))
    assert dlg.stamp() == (None, False) and "before 1900" in dlg.stamp_note.text()
    text = dlg.result_text()
    assert "Start: no timestamp" in text
    assert _rate(text, "target") is None and _rate(text, "start") is not None


def test_extreme_entries_never_escape_from_the_dialog(track, spec, monkeypatch):
    """Systematic: absurd half-lives, sigmas, efficiencies and
    targets at the calendar's ends — every entry ends in a result or a
    message, no exception leaves a slot (Qt would only print it and keep
    stale numbers)."""
    import sys
    from plotspe.gui_modern.decay_ui import _qdt
    escaped = []
    monkeypatch.setattr(sys, "excepthook", lambda *a: escaped.append(a))
    state = _state(spec, eff="0.05")
    dlg = _dialog(track, state, _area(state, spec, 650))
    dlg.nuclide_combo.setCurrentText("Custom…")
    dlg.custom_p.setText("50")
    for hl, unit in (("1e-300", "s"), ("1e-150", "s"), ("1", "s"), ("1e400", "a"),
                     ("1e308", "a"), ("6", "h")):
        dlg.custom_half_life.setText(hl)
        dlg.custom_unit.setCurrentText(unit)
        for sigma in ("", "1e300", "1e400", "nan"):
            dlg.custom_half_life_sigma.setText(sigma)
            for eps in ("", "1e-300", "1e300", "inf"):
                dlg.eff_edit.setText(eps)
                for target in (datetime(1, 1, 1), datetime(1900, 1, 1),
                               START - timedelta(days=200), START,
                               datetime(9999, 12, 31, 23, 59, 59)):
                    dlg.target_edit.setDateTime(_qdt(target))
                    text = dlg.result_text()
                    assert text or dlg.result_label.text().startswith("—"), (hl, sigma, eps)
                    for number in re.findall(r"[-+]?\b(?:inf|nan)\b", text):
                        pytest.fail("%s in %r" % (number, text))
    dlg.stamp_end_radio.setChecked(True)
    dlg.stamp_edit.setDateTime(_qdt(datetime(1900, 1, 1, 0, 0, 1)))   # end - t_r < 1900
    dlg.target_end_btn.click()
    dlg.target_start_btn.click()
    dlg.copy_to_clipboard()
    assert dlg.save() in (True, False)
    assert escaped == []


# =========================================================================== #
# A025: nuclide data from NucDB — sources, setting, About, activation
# =========================================================================== #
@pytest.fixture
def nucdb_setting():
    """Restore the configured nuclide database after a test."""
    before = nuclides.database_path()
    yield
    nuclides.set_database_path(before)
    nuclides.reload()


def test_decay_dialog_names_the_nucdb_source(track, spec):
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 650))
    assert dlg.nuclide_combo.currentText() == "Cs-137"      # unique, automatic
    from PySide6.QtCore import Qt
    tip = dlg.line_combo.itemData(dlg.line_combo.currentIndex(), Qt.ToolTipRole)
    assert syn.SOURCE in tip and "NucDB" in tip
    tip = dlg.candidate_combo.itemData(1, Qt.ToolTipRole)
    assert tip.startswith("Cs-137 662.000 keV: %s" % syn.SOURCE)
    text = dlg.result_text()
    assert "T½ = 30.00(10) a" in text                        # format_half_life
    assert re.search(r"Nuclide data: Cs-137 662\.000 keV: %s; .*NucDB" % syn.SOURCE, text)
    assert "Citation" not in text


def test_decay_dialog_shows_the_citation_of_restricted_local_data(
        track, spec, tmp_path, nucdb_setting):
    """A local database with decay data of a source that must not be passed
    on (synthetic, restricted=True): the source the database names and its
    citation are in the tooltip and in the result text."""
    from PySide6.QtCore import Qt
    nuclides.set_database_path(syn.write_database(tmp_path / "local", restricted=True))
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 650))
    assert dlg.nuclide_combo.currentText() == syn.RESTRICTED_NUCLIDE
    citation = "Citation (%s (%s)): %s" % (syn.RESTRICTED, syn.RESTRICTED_REFERENCE,
                                          syn.RESTRICTED_CITATION)
    tip = dlg.line_combo.itemData(dlg.line_combo.currentIndex(), Qt.ToolTipRole)
    assert tip.startswith("Cs-137 662.000 keV: %s;" % syn.RESTRICTED) and citation in tip
    assert citation in dlg.result_text()


def test_decay_dialog_without_a_usable_database(track, spec, tmp_path, nucdb_setting):
    nuclides.set_database_path(str(tmp_path))                 # no database there
    state = _state(spec)
    dlg = _dialog(track, state, _area(state, spec, 650))
    assert "no nuclide library" in dlg.assign_note.text()
    assert "No NucDB" in dlg.assign_note.text()
    assert dlg.nuclide_combo.findText("Cs-137") < 0
    assert dlg.nuclide_combo.findText("Custom…") >= 0          # Custom still works


def test_about_shows_location_version_and_credit(win):
    info = nuclides.database_info()
    html = win._about_html()
    assert info["location"] in html and info["data_version"] in html
    assert "ENSDF" in html and "NUBASE2020" in html


def test_settings_switch_the_nuclide_database(win, tmp_path, nucdb_setting):
    """The setting "Nuclide database": stored in the config, used at once,
    the status bar says which database (or why none) is in use."""
    from plotspe.gui_modern.widgets import AdvancedSettingsDialog
    dlg = AdvancedSettingsDialog(win.state, win, nuclide_database="")
    assert dlg.nucdb_path.text() == "" and dlg.nucdb_path.placeholderText() == "automatic"
    assert "In use: " + nuclides.database_info()["location"] in dlg.nucdb_info.text()
    dlg.nucdb_path.setText("  %s  " % tmp_path)
    dlg._apply_and_accept()
    assert dlg.nuclide_database == str(tmp_path)
    dlg.deleteLater()

    def accept_with(path):
        def run(d):
            d.nuclide_database = path
            win.captured.append(d)
            return True
        return run

    win._exec_dialog = accept_with(str(tmp_path))
    win._open_settings()
    assert config_bridge.get_nuclide_database() == str(tmp_path)
    assert nuclides.database_path() == str(tmp_path)
    assert nuclides.load_nuclides() == {}
    assert "No NucDB" in win.statusBar().currentMessage()
    win._exec_dialog = accept_with("")                         # automatic again
    win._open_settings()
    assert config_bridge.get_nuclide_database() == ""
    assert nuclides.database_path() is None
    assert len(nuclides.load_nuclides()) == 20
    assert win.statusBar().currentMessage().startswith("Nuclide database: ")


def test_stored_setting_is_applied_at_start(track, tmp_path, nucdb_setting):
    from plotspe.gui_modern import app as app_module
    config_bridge.set_nuclide_database(str(tmp_path))
    track(app_module.build_app([]))
    assert nuclides.database_path() == str(tmp_path)
    # a template applied later does not carry or reset this computer's setting
    assert config_bridge.get_nuclide_database() == str(tmp_path)


def test_activation_takes_over_changes_of_the_user_database(win, monkeypatch):
    from PySide6.QtCore import QEvent
    calls = []
    monkeypatch.setattr(nuclides, "reload_if_changed",
                        lambda: calls.append(1) or True)
    monkeypatch.setattr(win, "isActiveWindow", lambda: True)
    win.changeEvent(QEvent(QEvent.ActivationChange))
    assert calls == [1]
    assert "user database changed" in win.statusBar().currentMessage()
