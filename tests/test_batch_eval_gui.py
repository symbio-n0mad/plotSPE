"""A024 Punkt 3: Analysis > "Batch evaluation…", offscreen.

Values typed into the dialog -> the config key "batch_eval" -> the
automation reads them (the same table); "Evaluate…" asks for the file,
evaluates the ticked spectra and writes it (the golden of A023 for the
golden inputs), the preview shows the rows and the found/not found count.

All files live in ``tmp_path`` (config files hermetic, ``conftest.py``)."""
import os
import shutil
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
import plotspe
from plotspe.core import batch_eval as B
from plotspe.gui_modern import config_bridge, labels
from plotspe.gui_modern.state import GuiState, SpectrumRow
from tests.test_batch_eval_output import (
    GOLDEN, PEAK_SETTINGS, VERSION, WHEN, _inputs)

DEFAULTS = P.EXTRA_CONFIG[0]
T = labels.BATCH_EVAL
NAMES = ("a.spe", "b.spe", "c.spe", "peak.spe")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def fixed(monkeypatch):
    monkeypatch.setattr(B, "_now", lambda: WHEN)
    monkeypatch.setattr(plotspe, "__version__", VERSION)


@pytest.fixture
def spectra(tmp_path):
    folder = tmp_path / "Messung"
    folder.mkdir()
    paths = _inputs(folder)
    shutil.copyfile(paths[-1], str(folder / "peak.spe"))
    return folder


@pytest.fixture
def make_win(qapp, monkeypatch):
    from PySide6.QtCore import QEvent
    from plotspe.gui_modern import app as app_module
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    made = []

    def make(paths):
        win = app_module.ModernWindow(GuiState(
            rows=[SpectrumRow(file_path=str(p)) for p in paths],
            settings=dict(DEFAULTS)))
        win._preview_timer.stop()
        made.append(win)
        return win

    yield make
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


def _answer_save(monkeypatch, path, seen=None):
    from PySide6.QtWidgets import QFileDialog

    def answer(parent, title, start, filters, selected="", **kw):
        if seen is not None:
            seen.append((title, start, filters, selected))
        return str(path) if path else "", selected
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(answer))


def _open(win, monkeypatch, act):
    """Trigger the menu entry; *act(dialog)* runs instead of exec()."""
    got = []

    def run(dlg):
        got.append(dlg)
        act(dlg)
        return 1
    monkeypatch.setattr(win, "_exec_dialog", run)
    win._actions["batch_eval"].trigger()
    assert len(got) == 1
    return got[0]


def _type_golden_settings(dlg):
    """PEAK_SETTINGS of the golden, typed in: the energies with their own
    tolerance, except 500 and 750 keV, which take the one for all (2)."""
    dlg.mode_peaks.setChecked(True)
    while dlg.targets.rowCount():
        dlg.targets.removeRow(0)
    for e, t in zip(PEAK_SETTINGS.energies_kev, PEAK_SETTINGS.tolerance_kev):
        r = dlg.add_target()
        dlg.targets.item(r, 0).setText("%g" % e)
        if e not in (500.0, 750.0):
            dlg.targets.item(r, 1).setText(("%g" % t).replace(".", ","))
    dlg.tolerance.setText("2")
    dlg.fwhm.setText("2,0")                    # a decimal comma is fine
    dlg.threshold.setText("%g" % PEAK_SETTINGS.threshold)
    dlg.width.setText("%g" % PEAK_SETTINGS.width_fwhm)
    dlg.format.setCurrentIndex(dlg.format.findData("txt"))


def _text(path):
    with open(str(path), encoding="utf-8") as f:
        return f.read()


# --------------------------------------------------------------------------- #
def test_menu_entry_in_analysis(make_win, spectra):
    win = make_win([spectra / n for n in NAMES])
    act = win._actions["batch_eval"]
    assert act.text() == "Batch evaluation…" == labels.ACTIONS["batch_eval"]
    analysis = [m for m in win._menus if m.title() == labels.MENUS["analysis"]]
    assert act in analysis[0].actions()


def test_values_to_config_to_automation_and_file(make_win, spectra, tmp_path,
                                                 monkeypatch, fixed, capsys):
    out = tmp_path / "ergebnis.txt"
    seen, status = [], []
    _answer_save(monkeypatch, out, seen)
    win = make_win([spectra / n for n in NAMES])
    monkeypatch.setattr(win.statusBar(), "showMessage",
                        lambda text, ms=0: status.append(text))

    def act(dlg):
        _type_golden_settings(dlg)
        assert dlg.evaluate() == str(out)
    dlg = _open(win, monkeypatch, act)
    # the file: the golden of the direct core call
    assert _text(out) == (GOLDEN / "peaks.txt").read_bytes().decode("utf-8")
    # the save dialog proposed batch_eval_<time> next to the first spectrum
    title, start, filters, selected = seen[0]
    assert title == T["save_title"]
    assert start == os.path.join(str(spectra), "batch_eval_20261124-1200.txt")
    assert selected == T["filter_txt"]
    # progress per spectrum in the status bar, then where it went
    assert [s for s in status if s.startswith("Batch evaluation: spectrum")] \
        == [T["progress"] % (i + 1, 4, n) for i, n in enumerate(NAMES)]
    assert status[-1] == T["done"] % str(out)
    # preview: every row, found / not found
    counts = B.tally(dlg.rows)
    assert dlg.result.rowCount() == len(dlg.rows) > 0
    assert dlg.summary.text() == T["result"] % (
        4, len(dlg.rows), counts["found"], counts["not_found"],
        counts["other"], str(out))
    assert counts["found"] > 0 and counts["not_found"] > 0
    # the settings: in the window's state and the config file ...
    stored = B.config_of(PEAK_SETTINGS, "txt")
    assert win.state.batch_eval == stored
    assert config_bridge.get_batch_eval() == stored
    # ... where the automation reads them: the same table
    P.save_config([], [dict(DEFAULTS, automation_var="Auto peak evaluation")])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", str(spectra)])
    P.main()
    assert _text(spectra / "batch_eval_20261124-1200.txt") == _text(out)


def test_xlsx_and_roi_mode(make_win, spectra, tmp_path, monkeypatch, fixed):
    pytest.importorskip("openpyxl")
    out = tmp_path / "rois"                    # no extension: the filter's
    _answer_save(monkeypatch, out)
    win = make_win([spectra / n for n in NAMES])

    def act(dlg):
        dlg.mode_rois.setChecked(True)
        assert not dlg.targets_box.isEnabled()
        dlg.format.setCurrentIndex(dlg.format.findData("xlsx"))
        dlg.evaluate()
    dlg = _open(win, monkeypatch, act)
    assert dlg.written == str(out) + ".xlsx" and os.path.isfile(dlg.written)
    assert config_bridge.get_batch_eval()["mode"] == "rois"
    assert config_bridge.get_batch_eval()["format"] == "xlsx"


def test_stored_settings_fill_the_dialog(make_win, spectra, monkeypatch):
    config_bridge.set_batch_eval(B.config_of(B.EvalSettings(
        mode="peaks", energies_kev=(661.7, 1332.5), tolerance_kev=4.0,
        fwhm_kev=1.5, threshold=5.0, width_fwhm=2.5), "xlsx"))
    win = make_win([spectra / "a.spe"])
    win.state = config_bridge.load_state()      # as at program start
    win.state.rows = [SpectrumRow(file_path=str(spectra / "a.spe"))]

    def act(dlg):
        assert dlg.mode_peaks.isChecked()
        assert [dlg.targets.item(r, 0).text()
                for r in range(dlg.targets.rowCount())] == ["661.7", "1332.5"]
        assert [dlg.targets.item(r, 1).text()
                for r in range(dlg.targets.rowCount())] == ["", ""]
        assert (dlg.tolerance.text(), dlg.fwhm.text(), dlg.threshold.text(),
                dlg.width.text()) == ("4", "1.5", "5", "2.5")
        assert dlg.format.currentData() == "xlsx"
        assert dlg.spectra.text() == T["spectra"] % 1
    _open(win, monkeypatch, act)


def test_bad_values_are_said_and_nothing_is_written(make_win, spectra, tmp_path,
                                                    monkeypatch):
    out = tmp_path / "nie.txt"
    _answer_save(monkeypatch, out)
    win = make_win([spectra / "a.spe"])

    def act(dlg):
        dlg.add_target(661.7)
        dlg.fwhm.setText("breit")
        assert dlg.evaluate() is None
        assert dlg.message.text() == T["bad_number"] % T["fwhm"]
        dlg.fwhm.setText("2")
        dlg.targets.item(0, 1).setText("-1")
        assert dlg.evaluate() is None
        assert "not a positive number" in dlg.message.text()
    _open(win, monkeypatch, act)
    assert not out.exists()
    assert config_bridge.get_batch_eval() is None


def test_peak_mode_without_energies_and_cancel(make_win, spectra, tmp_path,
                                               monkeypatch):
    seen = []
    _answer_save(monkeypatch, "", seen)         # the save dialog: cancelled
    win = make_win([spectra / "a.spe"])

    def act(dlg):
        assert dlg.evaluate() is None           # no target energies
        assert "peak mode without target energies" in dlg.message.text()
        assert seen == []                       # not even asked
        dlg.add_target(500)
        assert dlg.evaluate() is None           # cancelled
        assert len(seen) == 1 and dlg.rows == []
        assert not dlg.result_box.isVisibleTo(dlg)
    _open(win, monkeypatch, act)
    assert os.listdir(str(tmp_path)) == ["Messung"]
    # the settings were stored all the same
    assert config_bridge.get_batch_eval()["energies_kev"] == [500.0]


def test_no_ticked_spectrum(make_win, monkeypatch):
    win = make_win([])

    def act(dlg):
        assert not dlg.evaluate_btn.isEnabled()
        assert dlg.spectra.text() == T["no_spectra"]
    _open(win, monkeypatch, act)


def test_close_stores_the_settings(make_win, spectra, monkeypatch):
    win = make_win([spectra / "a.spe"])

    def act(dlg):
        dlg.mode_rois.setChecked(True)
        dlg.threshold.setText("4,5")
        dlg.close_btn.click()
    _open(win, monkeypatch, act)
    got = config_bridge.get_batch_eval()
    assert got["mode"] == "rois" and got["threshold"] == 4.5
    assert win.state.batch_eval == got
