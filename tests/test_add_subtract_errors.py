"""A010 punkte 4, 5 und 19 (letzter Spiegelstrich): Add/Subtract mit zu
wenigen oder unterschiedlich langen Spektren, keine Erfolgsmeldung nach
einem verneinten "save as …?".

- Subtract mit weniger als zwei Spektren: derselbe freundliche Hinweis wie
  bei Add (GUI) bzw. eine Zeile (Automatik) — vorher ein ``TypeError``.
- Kanalweises Add/Subtract mit unterschiedlicher Kanalzahl: eine klare
  Meldung, keine Datei — vorher ``IndexError`` bzw. eine halb richtige Datei
  (ungerundete Restkanäle). Die energie-ausgerichteten Varianten rechnen
  weiter auf das Gitter des ersten Spektrums um.
- "save as …?" mit Nein: nichts geschrieben, also kein "Add done".

Alles in ``tmp_path``; kein Fenster (offscreen), Dialoge gepatcht."""
import os
import shutil
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe import automation

from plotspe.core.spectrum_math import (
    ChannelCountError, combine_spectra, combine_spectra_aligned,
    subtract_spectra_aligned, subtract_spectra_core)
from plotspe.core.spe import parse_file
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]
MESSAGE = ("spectra have different channel counts (8 vs 4: mini.spe, "
           "kurz.spe) — use the energy-aligned variant")


@pytest.fixture
def files(tmp_path, monkeypatch):
    """cwd = tmp_path/out; mini.spe (8 channels), mini2.spe (8), kurz.spe (4)."""
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.chdir(out)
    mini = str(tmp_path / "mini.spe")
    mini2 = str(tmp_path / "mini2.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), mini)
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), mini2)
    kurz = str(tmp_path / "kurz.spe")
    with open(kurz, "w", encoding="utf-8") as f:
        f.write("$SPEC_ID:\nkurz\n$SPEC_REM:\nDET# 1\n$DATE_MEA:\n"
                "01/01/2024 00:00:00\n$MEAS_TIM:\n100 110\n$DATA:\n0 3\n"
                "       5\n       5\n       5\n       5\n$ROI:\n0\n"
                "$PRESETS:\nLive Time\n100\n0\n$ENER_FIT:\n0.0 1.0\n"
                "$MCA_CAL:\n3\n0 1 0 keV\n")
    return {"mini": mini, "mini2": mini2, "kurz": kurz, "out": str(out)}


def _state(*paths, **settings):
    s = dict(DEFAULTS, outputname="res", roicolor="#ff0000", eff_var="1")
    s.update(settings)
    return GuiState(rows=[SpectrumRow(file_path=p, color="#0000ff") for p in paths],
                    settings=s)


# --------------------------------------------------------------------------- #
# core: different channel counts
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("core", [combine_spectra, subtract_spectra_core])
def test_channelwise_core_refuses_a_shorter_later_spectrum(files, core):
    """Before: Add was silently fine, Subtract kept channels 4..7 as
    unrounded floats."""
    with pytest.raises(ChannelCountError) as info:
        core([files["mini"], files["kurz"]])
    assert str(info.value) == MESSAGE


@pytest.mark.parametrize("core", [combine_spectra, subtract_spectra_core])
def test_channelwise_core_refuses_a_longer_later_spectrum(files, core):
    """Before: IndexError."""
    with pytest.raises(ChannelCountError, match=r"\(4 vs 8: kurz.spe, mini.spe\)"):
        core([files["kurz"], files["mini"]])


def test_the_error_is_a_value_error_with_the_wording_of_the_order(files):
    assert issubclass(ChannelCountError, ValueError)
    with pytest.raises(ValueError, match="different channel counts"):
        combine_spectra([files["mini"], files["mini2"], files["kurz"]])


def test_equal_lengths_are_unchanged(files):
    counts, _, live, real = combine_spectra([files["mini"], files["mini2"]])
    assert counts == [9] * 8 and (live, real) == (300, 330)
    counts, _, live, real = subtract_spectra_core([files["mini"], files["mini2"]])
    assert counts == [-3, -2, 0, 2, 3, 4, 6, 8] and live == "100"


def test_energy_aligned_variants_still_take_different_lengths(files):
    counts, _, _, _ = combine_spectra_aligned([files["mini"], files["kurz"]])
    assert len(counts) == 8
    counts, _, _, _ = subtract_spectra_aligned([files["mini"], files["kurz"]])
    assert len(counts) == 8


# --------------------------------------------------------------------------- #
# driver + automation
# --------------------------------------------------------------------------- #
def test_driver_subtract_with_one_spectrum_gives_none(files):
    assert driver.subtract_spectra(_state(files["mini"])) is None
    assert driver.subtract_spectra(_state()) is None
    assert driver.add_spectra(_state(files["mini"])) is None


@pytest.mark.parametrize("mode", ["Auto subtract (>= 0)",
                                  "Auto subtract (neg. allowed)"])
def test_automation_subtract_with_one_spectrum_says_so(files, monkeypatch,
                                                      capsys, mode):
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", files["mini"]])
    monkeypatch.setattr(P, "load_config", lambda: (
        [], [dict(DEFAULTS, automation_var=mode, outputname="res")]))
    automation.run_automation()
    out = capsys.readouterr().out
    assert "Auto subtract: need at least two spectra." in out
    assert "error" not in out.lower()
    assert os.listdir(files["out"]) == []


@pytest.mark.parametrize("mode", ["Auto add", "Auto subtract (>= 0)"])
def test_automation_with_different_lengths_writes_nothing(files, monkeypatch,
                                                         capsys, mode):
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", files["mini"], files["kurz"]])
    monkeypatch.setattr(P, "load_config", lambda: (
        [], [dict(DEFAULTS, automation_var=mode, outputname="res")]))
    automation.run_automation()
    assert MESSAGE in capsys.readouterr().out
    assert os.listdir(files["out"]) == []


# --------------------------------------------------------------------------- #
# window
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, monkeypatch):
    """``window(*paths, answer=Yes)``: a window whose questions get *answer*;
    information boxes and error boxes are recorded, never shown."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from plotspe.gui_modern import app as app_module

    monkeypatch.setattr(app_module, "theme_qss", lambda dark=True: qapp.styleSheet())
    boxes = {"info": [], "error": [], "answer": QMessageBox.Yes}
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: boxes["answer"]))
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: boxes["info"].append(a[2])))
    monkeypatch.setattr(QMessageBox, "critical",
                        staticmethod(lambda *a, **k: boxes["error"].append(a[2])))
    monkeypatch.setattr(QInputDialog, "getInt", staticmethod(lambda *a, **k: (2, True)))
    made = []

    def make(*paths, answer=QMessageBox.Yes):
        boxes["answer"] = answer
        win = app_module.ModernWindow(_state(*paths))
        win._preview_timer.stop()
        win.statusBar().clearMessage()
        win.boxes = boxes
        made.append(win)
        return win

    yield make
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


@pytest.mark.parametrize("action", ["_act_subtract", "_act_subtract_aligned"])
def test_window_subtract_with_one_spectrum_gives_the_hint(files, window, action):
    win = window(files["mini"])
    getattr(win, action)()
    assert win.boxes["error"] == []                      # before: TypeError box
    assert win.boxes["info"] == ["Need at least two spectra to subtract."]
    assert "done" not in win.statusBar().currentMessage()
    assert os.listdir(files["out"]) == []


def test_window_add_with_one_spectrum_says_no_done(files, window):
    win = window(files["mini"])
    win._act_add()
    assert win.boxes["info"] == ["Need at least two spectra to add."]
    assert "done" not in win.statusBar().currentMessage()


@pytest.mark.parametrize("action", ["_act_add", "_act_subtract"])
def test_window_different_lengths_show_the_message_and_write_nothing(
        files, window, action):
    win = window(files["mini"], files["kurz"])
    getattr(win, action)()
    assert win.boxes["error"] == [MESSAGE]
    assert "done" not in win.statusBar().currentMessage()
    assert os.listdir(files["out"]) == []


@pytest.mark.parametrize("action, done", [
    ("_act_add", "Add done"), ("_act_subtract", "Subtract done"),
    ("_act_add_aligned", "Add done"), ("_act_subtract_aligned", "Subtract done"),
    ("_act_rebin", "Rebin done")])
def test_no_success_message_when_save_as_is_answered_no(files, window, action, done):
    from PySide6.QtWidgets import QMessageBox
    win = window(files["mini"], files["mini2"], answer=QMessageBox.No)
    getattr(win, action)()
    assert os.listdir(files["out"]) == []
    assert win.statusBar().currentMessage() != done
    assert "done" not in win.statusBar().currentMessage()
    assert win.boxes["error"] == []


@pytest.mark.parametrize("action, done, out", [
    ("_act_add", "Add done", "res.spe"), ("_act_subtract", "Subtract done", "res.spe"),
    ("_act_rebin", "Rebin done", "res_rebin2.spe")])
def test_success_message_when_save_as_is_answered_yes(files, window, action, done, out):
    win = window(files["mini"], files["mini2"])
    getattr(win, action)()
    assert os.listdir(files["out"]) == [out]
    # mini/mini2 differ in calibration: Add/Subtract append a warning (A020)
    assert win.statusBar().currentMessage().startswith(done)
    assert parse_file(os.path.join(files["out"], out)) is not None
