"""A026 in the window (offscreen): the nuclide library dialog in Analysis,
the "possible nuclides" of the ROI card, "Add peak to nuclide…" of the ROI
card and the ROI panel, own lines and an own half-life from the library
dialog — written only after the confirmation, never into the real shared
user database (every writing test has its own overlay in tmp_path).

Synthetic spectrum: 4096 channels, E = 2 + 0.5·ch keV (channel numbers are
NOT keV), flat background 20, Gaussian peaks at 1460.8 keV (K-40,
ROI 2900-2935) and 1700.3 keV (no library line, ROI 3380-3414). Library
numbers: the synthetic test database (``tests/nucdb_synthetic.py``)."""
import json
import math
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

import nucdb  # noqa: E402
import plotSPE as P  # noqa: E402
from plotspe.core import nuclides  # noqa: E402
from plotspe.gui_modern import config_bridge, driver, labels  # noqa: E402
from plotspe.gui_modern import nuclide_library_ui as ui  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402
from tests import nucdb_synthetic as syn  # noqa: E402

T = labels.NUCLIDES
K0, K1 = 2.0, 0.5
PEAKS = (1460.8, 1700.3)


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def track(qapp, monkeypatch):
    """No modal dialog may open (the confirmation is replaced per test);
    windows/dialogs are disposed of."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QMessageBox
    from plotspe.gui_modern import app as app_module

    def forbidden(*args, **kwargs):
        raise AssertionError("a modal dialog was opened")
    for name in ("warning", "critical", "information", "question", "about"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(forbidden))
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    made = []
    yield made.append
    for w in made:
        if hasattr(w, "_preview_timer"):
            w._preview_timer.stop()
        w.close()
        w.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


@pytest.fixture
def restore():
    """Library setting and database path as before the test."""
    before = (nuclides.database_path(), nuclides.OVERLAY,
              nuclides.library_names())
    yield
    changed_overlay = nuclides.OVERLAY != before[1]
    nuclides.OVERLAY = before[1]
    nuclides.set_library(before[2])
    nuclides.set_database_path(before[0])
    if changed_overlay:
        nuclides.reload()


@pytest.fixture
def overlay(tmp_path, restore):
    """An empty shared user database of this test (never the real one)."""
    path = tmp_path / "ov"
    nuclides.OVERLAY = str(path)
    nuclides.reload()
    assert str(nuclides.database().overlay_location) == str(path)
    return path


@pytest.fixture
def answers(monkeypatch):
    """The confirmation: answers given in order; the questions asked."""
    asked, given = [], []

    def confirm(parent, text):
        asked.append(text)
        return given.pop(0)
    monkeypatch.setattr(ui, "confirm_shared_write", confirm)
    return given, asked


def _counts():
    c = [20.0] * 4096
    for energy in PEAKS:
        center = (energy - K0) / K1
        for ch in range(int(center) - 20, int(center) + 21):
            c[ch] += 800.0 * math.exp(-(ch - center) ** 2 / (2 * 3.0 ** 2))
    return [int(round(x)) for x in c]


def _write(path, cal=True):
    counts = _counts()
    lines = ["$SPEC_ID:", "synthetic", "$SPEC_REM:", "DET# 1",
             "$DATE_MEA:", "11/20/2024 10:13:01", "$MEAS_TIM:", "3500 3600",
             "$DATA:", "0 %d" % (len(counts) - 1)]
    lines += ["%8d" % c for c in counts]
    lines += ["$ROI:", "2", "2900 2935", "3380 3414"]
    if cal:
        lines += ["$ENER_FIT:", "%g %g" % (K0, K1), "$MCA_CAL:", "3",
                  "%g %g 0.0 keV" % (K0, K1)]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


@pytest.fixture
def spec(tmp_path):
    return _write(str(tmp_path / "a026.spe"))


@pytest.fixture
def win(track, spec):
    from plotspe.gui_modern.app import ModernWindow
    state = GuiState(rows=[SpectrumRow(file_path=spec)],
                     settings=dict(P.EXTRA_CONFIG[0], displayroi=True))
    w = ModernWindow(state)
    track(w)
    w._preview_timer.stop()
    w.captured = []
    w._exec_dialog = lambda dlg: (w.captured.append(dlg), track(dlg), False)[2]
    w._update_roi_panel()
    return w


def _row(win, lo):
    return next(r for r in win._roi_rows if r["lo"] == lo)


def _add_dialog(win, lo):
    win._act_add_peak_line(_row(win, lo))
    return win.captured[-1]


def _own(name):
    return [(g.energy_kev, g.intensity) for g in nuclides.database().gammas(name)
            if g.user]


# --------------------------------------------------------------- the menu
def test_analysis_menu_opens_the_library_dialog(win):
    analysis = [m for m in win._menus if m.title() == labels.MENUS["analysis"]][0]
    act = [a for a in analysis.actions()
           if a.text() == labels.ACTIONS["nuclide_library"]]
    assert len(act) == 1
    act[0].trigger()
    assert isinstance(win.captured[-1], ui.NuclideLibraryDialog)


# ------------------------------------------------------- library dialog
def test_library_dialog_search_add_remove_reset(track, restore):
    dlg = ui.NuclideLibraryDialog(nuclides.DEFAULT_LIBRARY)
    track(dlg)
    assert dlg.library == list(nuclides.DEFAULT_LIBRARY)
    dlg.search.setText("cobalt")
    shown = dlg.visible_names()
    assert "Co-60" in shown and all(n.startswith("Co-") for n in shown)
    dlg.search.setText("134cs")
    assert dlg.visible_names() == ["Cs-134"]
    dlg.available_list.clearSelection()
    for i in range(dlg.available_list.count()):
        item = dlg.available_list.item(i)
        item.setSelected(not item.isHidden())
    dlg.add_btn.click()
    assert dlg.library[-1] == "Cs-134"
    lib_items = [dlg.library_list.item(i)
                 for i in range(dlg.library_list.count())]
    lib_items[[i.data(256) for i in lib_items].index("Cs-137")].setSelected(True)
    dlg.remove_btn.click()
    assert "Cs-137" not in dlg.library and "Cs-134" in dlg.library
    dlg.reset_btn.click()
    assert dlg.library == list(nuclides.DEFAULT_LIBRARY)


def test_library_choice_is_stored_used_and_survives_a_restart(
        win, track, restore, _isolated_config):
    def accept(dlg):
        dlg.library = list(nuclides.DEFAULT_LIBRARY) + ["Cs-134"]
        win.captured.append(dlg)
        track(dlg)
        return True
    win._exec_dialog = accept
    win._open_nuclide_library()
    assert "Cs-134" in nuclides.load_nuclides()
    with open(_isolated_config, encoding="utf-8") as f:
        assert json.load(f)["nuclide_library"][-1] == "Cs-134"
    # restart: the module forgets, the start reads the config again
    nuclides.set_library(None)
    from plotspe.gui_modern import app as app_module
    track(app_module.build_app([]))
    assert nuclides.library_names()[-1] == "Cs-134"
    # reset to the default removes the key
    win._set_nuclide_library(nuclides.DEFAULT_LIBRARY)
    with open(_isolated_config, encoding="utf-8") as f:
        assert "nuclide_library" not in json.load(f)


def test_own_entries_are_marked_in_the_library_dialog(track, overlay):
    other = nucdb.NucDB(nuclides.database().location, overlay=overlay)
    other.user.add_nuclide("Ts-300", half_life="2 h")
    other.user.add_value("Co-57", "half_life_s", "270.5 d")
    nuclides.reload_if_changed()
    dlg = ui.NuclideLibraryDialog(nuclides.DEFAULT_LIBRARY)
    track(dlg)
    texts = {dlg.available_list.item(i).data(256):
             dlg.available_list.item(i).text()
             for i in range(dlg.available_list.count())}
    assert texts["Ts-300"].endswith(T["own_entry"])
    assert texts["Co-57"].endswith(T["own_half_life"])
    assert T["own_entry"] not in texts["Co-60"]


# ------------------------------------------------------ the ROI card
def test_roi_card_shows_possible_nuclides_with_source_and_the_button(win):
    from PySide6.QtWidgets import QLabel, QPushButton
    from plotspe.gui_modern.app import _RoiPopup
    card = _RoiPopup(win, _row(win, 2900))
    try:
        labels_ = {w.text(): w.toolTip() for w in card.findChildren(QLabel)}
        assert T["possible"] in labels_
        k40 = [t for t in labels_ if t.startswith("K-40 1461.00 keV")]
        assert k40 and syn.SOURCE in labels_[k40[0]] and "NucDB" in labels_[k40[0]]
        button = [b for b in card.findChildren(QPushButton)
                  if b.text() == T["add_peak"]]
        assert len(button) == 1
        button[0].click()
    finally:
        card.deleteLater()
    dlg = win.captured[-1]
    assert isinstance(dlg, ui.AddPeakDialog) and dlg.row["lo"] == 2900
    assert dlg.nuclide_text() == "K-40"                  # find_gammas proposal


def test_roi_panel_button_uses_the_selected_roi(win):
    from plotspe.gui_modern.app import _roi_key
    win._roi_highlight = _roi_key(_row(win, 3380))
    win.roi_add_line_btn.click()
    assert win.captured[-1].row["lo"] == 3380
    assert win.roi_add_line_btn.parent() is win.roi_decay_btn.parent()
    assert win.roi_add_line_btn.toolTip() == T["add_peak_tip"]


def test_the_panel_button_does_not_widen_the_window(win):
    win.roi_group.show()
    with_button = win.minimumSizeHint().width()
    win.roi_add_line_btn.hide()
    without = win.minimumSizeHint().width()
    win.roi_add_line_btn.show()
    assert with_button == without


# ------------------------------------------------- Add peak to nuclide…
def test_energy_is_proposed_in_kev_from_a_fit_of_the_roi(win):
    dlg = _add_dialog(win, 3380)
    energy = float(dlg.energy_edit.text())
    assert energy == pytest.approx(PEAKS[1], abs=0.05)   # keV, not channel 3396
    sigma = float(dlg.sigma_edit.text())
    assert 0 < sigma < 0.1
    proposal = driver.roi_peak_energy(win.state, _row(win, 3380))
    assert proposal["source"] == "Gaussian fit"
    assert proposal["energy_kev"] == pytest.approx(PEAKS[1], abs=0.05)
    assert dlg.note_edit.text() == "plotSPE, a026.spe"
    assert dlg.intensity_edit.text() == ""


def test_no_intensity_hint(win):
    dlg = _add_dialog(win, 3380)
    assert dlg.intensity_hint.isVisibleTo(dlg)
    dlg.intensity_edit.setText("2.5")
    assert not dlg.intensity_hint.isVisibleTo(dlg)


def test_nothing_is_written_without_the_confirmation(win, overlay, answers):
    given, asked = answers
    dlg = _add_dialog(win, 3380)
    dlg.nuclide_combo.setEditText("Bi-214")
    given.append(False)
    assert dlg.add() is False
    assert len(asked) == 1 and "all tools" in asked[0].lower()
    assert "Bi-214" in asked[0]
    assert dlg.message.text() == T["not_written"]
    assert _own("Bi-214") == []
    assert not os.path.exists(os.path.join(str(overlay), "decay_gamma.json"))


def test_peak_added_replaced_and_removed(win, overlay, answers, track):
    given, asked = answers
    dlg = _add_dialog(win, 3380)
    dlg.nuclide_combo.setEditText("Bi-214")
    dlg.intensity_edit.setText("1,5")
    given.append(True)
    assert dlg.add() is True
    energy = float(dlg.energy_edit.text())
    assert _own("Bi-214") == [(energy, pytest.approx(0.015))]
    raw = nuclides.database().user.emissions("gamma", "Bi-214")
    assert raw[0]["note"] == "plotSPE, a026.spe"
    assert raw[0]["energy_kev_unc"] == pytest.approx(float(dlg.sigma_edit.text()))
    line = [g for g in nuclides.database().gammas("Bi-214") if g.user][0]
    assert line.user                                     # "own entry"
    # the ROI card now proposes the own line, marked
    from plotspe.gui_modern.app import _nuclide_candidates
    assert any("Bi-214" in t and "own entry" in t
               for t in _nuclide_candidates(energy))
    # again, 0.5 eV higher, without intensity: replaces it
    dlg = _add_dialog(win, 3380)
    dlg.nuclide_combo.setEditText("Bi-214")
    dlg.energy_edit.setText("%.4f" % (energy + 0.0005))
    given.append(True)
    assert dlg.add() is True
    assert _own("Bi-214") == [(pytest.approx(energy + 0.0005), None)]
    # remove from the library dialog: not without the confirmation
    lib = ui.NuclideLibraryDialog(nuclides.DEFAULT_LIBRARY)
    track(lib)
    item = [lib.library_list.item(i) for i in range(lib.library_list.count())
            if lib.library_list.item(i).data(256) == "Bi-214"][0]
    lib.library_list.setCurrentItem(item)
    assert lib.own_lines_list.count() == 1
    assert T["own_line_no_intensity"] in lib.own_lines_list.item(0).text()
    given.append(False)
    lib.remove_line_btn.click()
    assert len(_own("Bi-214")) == 1
    given.append(True)
    lib.remove_line_btn.click()
    assert _own("Bi-214") == []
    assert lib.own_lines_list.count() == 0


def test_busy_database_says_try_again(win, overlay, answers, monkeypatch):
    given, _asked = answers
    user = nuclides.database().user

    def locked(*a, **k):
        raise nucdb.OverlayLockedError("busy")
    monkeypatch.setattr(user, "add_gamma", locked)
    dlg = _add_dialog(win, 3380)
    dlg.nuclide_combo.setEditText("Bi-214")
    given.append(True)
    assert dlg.add() is False
    assert "try again" in dlg.message.text()
    assert dlg.result() == 0


def test_unknown_nuclide_or_bad_energy_asks_nothing(win, overlay, answers):
    given, asked = answers
    dlg = _add_dialog(win, 3380)
    dlg.nuclide_combo.setEditText("Xx-999")
    assert dlg.add() is False and asked == []
    assert "Xx-999" in dlg.message.text()
    dlg.nuclide_combo.setEditText("Bi-214")
    dlg.energy_edit.setText("abc")
    assert dlg.add() is False and asked == []


def test_uncalibrated_spectrum_says_so(track, tmp_path):
    from plotspe.gui_modern.app import ModernWindow
    path = _write(str(tmp_path / "raw.spe"), cal=False)
    w = ModernWindow(GuiState(rows=[SpectrumRow(file_path=path)],
                              settings=dict(P.EXTRA_CONFIG[0], displayroi=True)))
    track(w)
    w._preview_timer.stop()
    w.captured = []
    w._exec_dialog = lambda dlg: w.captured.append(dlg)
    w._update_roi_panel()
    w._act_add_peak_line()
    assert w.captured == []
    assert "energy calibration" in w.statusBar().currentMessage()


# -------------------------------------------------- own half-life
def test_own_half_life_from_the_library_dialog(track, overlay, answers):
    given, asked = answers
    dlg = ui.NuclideLibraryDialog(nuclides.DEFAULT_LIBRARY)
    track(dlg)
    item = [dlg.library_list.item(i) for i in range(dlg.library_list.count())
            if dlg.library_list.item(i).data(256) == "Co-60"][0]
    dlg.library_list.setCurrentItem(item)
    dlg.half_life_edit.setText("five days")
    dlg.half_life_btn.click()
    assert asked == [] and dlg.message.text()            # not readable
    dlg.half_life_edit.setText("1900.0(4) d")
    given.append(False)
    dlg.half_life_btn.click()
    assert "5.202" in asked[-1]                            # shown converted
    assert not nuclides.load_nuclides()["Co-60"].half_life_user
    given.append(True)
    dlg.half_life_btn.click()
    co = nuclides.load_nuclides()["Co-60"]
    assert co.half_life_user and co.half_life_text == "5.2020(11) a"
    assert T["own_half_life"] in dlg.details.text()


# ------------------------------------------- decay correction hint
def test_own_line_without_intensity_is_not_offered_to_the_decay_dialog(
        win, overlay):
    from plotspe.gui_modern.app import _decay_area_from_roi
    from plotspe.gui_modern.decay_ui import DecayDialog
    nuclides.add_own_line("K-40", 1700.3, 0.02, None)
    nuclides.add_own_line("K-40", 1710.0, 0.02, "3")
    dlg = DecayDialog(win.state, _decay_area_from_roi(_row(win, 2900)))
    win.captured.append(dlg)
    dlg.nuclide_combo.setCurrentText("K-40")
    offered = [dlg.line_combo.itemData(i).energy_kev
               for i in range(dlg.line_combo.count())]
    assert 1710.0 in offered and 1700.3 not in offered
    assert dlg.own_line_note.isVisibleTo(dlg)
    assert "1700.300" in dlg.own_line_note.text()
    dlg.nuclide_combo.setCurrentText("Cs-137")
    assert not dlg.own_line_note.isVisibleTo(dlg)
    dlg.deleteLater()


# =========================================================================== #
# A spectrum without a real energy calibration — an
# uncalibrated .chn is shown with E = channel, but its "keV" are channels:
# no proposals, no energy for the shared database, nothing written
# =========================================================================== #
def _chn(tmp_path, name, cal):
    from plotspe.core import chn
    spe = _write(str(tmp_path / (name + "_src.spe")), cal=cal)
    with open(spe, encoding="utf-8") as f:
        lines = f.read().splitlines()
    data, _notes = chn.spe_to_chn_bytes(lines, spe)
    path = str(tmp_path / (name + ".chn"))
    with open(path, "wb") as f:
        f.write(data)
    assert (chn.read_chn(path).energy_calibration is None) is (not cal)
    return path


def _chn_window(track, path):
    from plotspe.gui_modern.app import ModernWindow
    state = GuiState(rows=[SpectrumRow(file_path=path)],
                     settings=dict(P.EXTRA_CONFIG[0], displayroi=True))
    state.set_user_rois(path, [(3380, 3414)])
    w = ModernWindow(state)
    track(w)
    w._preview_timer.stop()
    w.captured = []
    w._exec_dialog = lambda dlg: (w.captured.append(dlg), track(dlg), False)[2]
    w._update_roi_panel()
    return w


def test_uncalibrated_chn_gives_no_energy_no_proposal_and_writes_nothing(
        track, tmp_path, overlay, answers):
    from PySide6.QtWidgets import QLabel, QPushButton
    from plotspe.gui_modern.app import _RoiPopup
    path = _chn(tmp_path, "raw", cal=False)
    w = _chn_window(track, path)
    row = _row(w, 3380)
    # the display stays as before: E = channel
    assert row["centroid_kev"] == pytest.approx(row["centroid_ch"])
    assert driver.has_energy_calibration(w.state, path) is False
    assert driver.roi_peak_energy(w.state, row) is None
    card = _RoiPopup(w, row)
    try:
        texts = [lab.text() for lab in card.findChildren(QLabel)]
        assert T["uncalibrated"] in texts
        assert not any("keV ·" in t or "escape" in t for t in texts)
        button = [b for b in card.findChildren(QPushButton)
                  if b.text() == T["add_peak"]]
        assert len(button) == 1 and not button[0].isEnabled()
    finally:
        card.deleteLater()
    w._act_add_peak_line(row)
    w._roi_highlight = None
    w.roi_add_line_btn.click()
    assert w.captured == []                              # no dialog at all
    assert "energy calibration" in w.statusBar().currentMessage()
    assert _own("Bi-214") == []
    assert not os.path.exists(os.path.join(str(overlay), "decay_gamma.json"))


def test_calibrated_chn_and_a_calibration_override_still_give_kev(
        track, tmp_path):
    from plotspe.gui_modern.state import user_roi_key
    path = _chn(tmp_path, "cal", cal=True)
    w = _chn_window(track, path)
    assert driver.has_energy_calibration(w.state, path) is True
    energy = driver.roi_peak_energy(w.state, _row(w, 3380))
    assert energy["energy_kev"] == pytest.approx(PEAKS[1], abs=0.05)
    # an uncalibrated .chn calibrated in plotSPE (override) counts
    raw = _chn(tmp_path, "raw", cal=False)
    w = _chn_window(track, raw)
    w.state.energy_cal[user_roi_key(raw)] = [K0, K1, 0.0]
    w._update_roi_panel()
    assert driver.has_energy_calibration(w.state, raw) is True
    energy = driver.roi_peak_energy(w.state, _row(w, 3380))
    assert energy["energy_kev"] == pytest.approx(PEAKS[1], abs=0.05)


def test_an_empty_library_is_refused_with_a_hint(track):
    dlg = ui.NuclideLibraryDialog(nuclides.DEFAULT_LIBRARY)
    track(dlg)
    dlg.remove_names(list(dlg.library))
    assert dlg.library == [] and dlg.library_list.count() == 0
    dlg.accept()
    assert dlg.result() == 0                             # not accepted
    assert dlg.message.text() == T["library_empty"]
    dlg.reset_btn.click()
    dlg.accept()
    assert dlg.result() == 1                             # accepted
