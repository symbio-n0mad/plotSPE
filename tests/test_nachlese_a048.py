"""A048 — after A045: folder runs, the HDTV export and text spectra.

1. A folder never gives plotSPE's own HDTV exports of spectra beside them
   (the same measurement twice); a file named on its own is still read.
2. The HDTV export takes the calibration of the plot (override, own,
   carry-over); an uncalibrated spectrum is exported without one and reads
   back as uncalibrated.
3. Only one of live/real time in a text spectrum: it stands for both
   (dead time 0, never negative), with a precise note (en + de).
4. Every automation mode takes a folder; "Auto to HDTV" over a folder runs
   headless (a subprocess with a time limit: a window would hang it).
5. An exported .spc with fewer than 16 channels is read back.

Everything lives in ``tmp_path`` (config files hermetic, ``conftest.py``)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

import plotSPE as P
from plotspe import automation, cli, i18n
from plotspe.core import energy_cal, export, filetypes, textspec
from plotspe.core.spe import parse_file
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

DEFAULTS = P.EXTRA_CONFIG[0]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
N = 32
PAR = "-2.709000 0.252002 0 -\nEnergy [keV]\n"


def _text_spectrum(folder, name, counts, live="300.000", real="338.210",
                   par=PAR):
    """A text spectrum (one count per line, times as comments) with its
    ``<name>_par`` beside it (none for *par* None)."""
    path = os.path.join(str(folder), name)
    lines = ["%.3f" % c for c in counts]
    if real is not None:
        lines.append("# Real time %s seconds" % real)
    if live is not None:
        lines.append("# Live time %s seconds" % live)
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    if par is not None:
        with open(path + "_par", "w", encoding="ascii", newline="\n") as f:
            f.write(par)
    return path


def _counts(k):
    return [k + (i * 3) % 7 for i in range(N)]


def _state(*paths, **settings):
    s = dict(DEFAULTS, outputname="out", roicolor="#ff0000", eff_var="1")
    s.update(settings)
    return GuiState(rows=[SpectrumRow(file_path=p, color="#0000ff", label="L")
                          for p in paths], settings=s)


def _names(paths):
    return [os.path.basename(p) for p in paths]


@pytest.fixture
def measured(tmp_path):
    """A folder "Messung ä" with three text spectra 1, 2, 10 (calibrated
    through their _par) and a .spe — then HDTV-exported once."""
    folder = tmp_path / "Messung ä"
    folder.mkdir()
    paths = [_text_spectrum(folder, name, _counts(k))
             for k, name in ((1, "1"), (2, "2"), (5, "10"))]
    spe = str(folder / "a.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), spe)
    return folder, paths, spe


# --------------------------------------------------------------------------- #
# 1. a folder run does not count the own exports
# --------------------------------------------------------------------------- #
def test_folder_after_an_hdtv_export_gives_each_spectrum_once(measured):
    folder, paths, spe = measured
    before = filetypes.expand_folders([str(folder)], filetypes.SPECTRUM)
    assert _names(before) == ["1", "10", "2", "a.spe"]
    export.export_hdtv_files(paths + [spe])
    assert filetypes.is_spectrum(str(folder / "1-hdtv.spc"))   # readable
    skipped = []
    after = filetypes.expand_folders([str(folder)], filetypes.SPECTRUM,
                                     skipped=skipped)
    assert after == before
    assert [(os.path.basename(e), os.path.basename(s)) for e, s in skipped] == [
        ("1-hdtv.spc", "1"), ("10-hdtv.spc", "10"), ("2-hdtv.spc", "2"),
        ("a.spe-hdtv.spc", "a.spe")]
    # the files a conversion would name as "left alone" do not grow either
    others = filetypes.other_files_in_folders([str(folder)], filetypes.SPECTRUM)
    assert not any(n.endswith("-hdtv.spc") for n in _names(others))


def test_add_over_the_folder_counts_nothing_twice(measured, tmp_path,
                                                  monkeypatch, capsys):
    folder, paths, spe = measured
    os.remove(spe)                       # Add needs equal channel numbers
    export.export_hdtv_files(paths)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["add", str(folder), "-o", "summe"]) == 0
    out = capsys.readouterr().out
    for name in ("1", "2", "10"):
        assert "skipped: %s (export of %s)" % (
            os.path.join(str(folder), name + "-hdtv.spc"), name) in out
    total = parse_file(str(tmp_path / "summe.spe"))
    want = [sum(c) for c in zip(_counts(1), _counts(2), _counts(5))]
    assert [int(c) for c in total[9]] == want
    assert total[2].split()[0] == "900"          # three live times, not six


def test_the_skip_line_is_german_too(measured, monkeypatch, capsys):
    folder, paths, _spe = measured
    export.export_hdtv_files(paths[:1])
    previous = i18n.get_language()
    i18n.set_language("de")
    try:
        got = P.automation_inputs([str(folder)], "Auto add")
    finally:
        i18n.set_language(previous)
    assert "1-hdtv.spc" not in _names(got)
    assert "übersprungen: %s (Export von 1)" % os.path.join(
        str(folder), "1-hdtv.spc") in capsys.readouterr().out


def test_an_export_named_on_its_own_is_read(measured, tmp_path, monkeypatch):
    folder, paths, _spe = measured
    export.export_hdtv_files(paths[:1])
    spc = str(folder / "1-hdtv.spc")
    assert P.automation_inputs([spc], "Auto add") == [spc]
    assert P.automation_inputs([paths[0], spc], "Auto add") == [paths[0], spc]
    monkeypatch.chdir(tmp_path)
    assert cli.main(["export", "csv", spc]) == 0
    assert os.path.isfile(str(folder / "1-hdtv.csv"))


def test_an_export_whose_source_is_gone_counts(measured):
    folder, paths, _spe = measured
    export.export_hdtv_files(paths[:1])
    os.remove(paths[0])
    os.remove(paths[0] + "_par")
    got = filetypes.expand_folders([str(folder)], filetypes.SPECTRUM)
    assert "1-hdtv.spc" in _names(got)


def test_a_dropped_folder_gives_its_spectra_without_the_exports(measured):
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtWidgets import QApplication
    from plotspe.gui_modern.app import _inputs_from_mime, _skipped_note
    QApplication.instance() or QApplication([])
    folder, paths, spe = measured
    export.export_hdtv_files(paths + [spe])
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(folder))])
    skipped = []
    spectra, configs = _inputs_from_mime(mime, skipped)
    assert _names(spectra) == ["1", "10", "2", "a.spe"]
    assert configs == [] and len(skipped) == 4
    assert _skipped_note(skipped).startswith("4 HDTV export(s) of plotSPE")


def test_the_window_opens_a_folder_argument(measured, monkeypatch):
    """Started with a folder and no automation, the window lists its
    spectra (before: an empty window) and says what it left out."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    from plotspe.gui_modern import app as app_module
    qapp = QApplication.instance() or QApplication([])
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    folder, paths, spe = measured
    export.export_hdtv_files(paths)
    win = app_module.build_app([str(folder)])
    try:
        assert _names(r.file_path for r in win.state.rows) == [
            "1", "10", "2", "a.spe"]
        assert "3 HDTV export(s) of plotSPE left out" in (
            win.statusBar().currentMessage())
    finally:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
        qapp.sendPostedEvents(None, QEvent.DeferredDelete)
        qapp.processEvents()


# --------------------------------------------------------------------------- #
# 2. HDTV export: the plot's calibration, none for an uncalibrated spectrum
# --------------------------------------------------------------------------- #
def _list_of(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_hdtv_export_writes_the_override(measured):
    _folder, paths, _spe = measured
    state = _state(paths[0])
    state.set_energy_cal(paths[0], [1.5, 0.25, 0.001])
    written = driver.export_hdtv(state)
    assert _names(written) == ["1-hdtv.spc_cal", "1-hdtv.spc", "1-hdtv.cal"]
    assert _list_of(paths[0] + "-hdtv.spc_cal") == "1-hdtv.spc: 1.5   0.25   0.001\n"
    assert _list_of(paths[0] + "-hdtv.cal") == "1.5 0.25 0.001\n"
    # and plotSPE reads the override back with the export
    back = energy_cal.resolve(parse_file(paths[0] + "-hdtv.spc"))
    assert back.koeff == (1.5, 0.25, 0.001)


def test_uncalibrated_spectrum_is_exported_without_calibration(tmp_path):
    raw = _text_spectrum(tmp_path, "roh.spc", _counts(3), par=None)
    notes = []
    written = export.export_hdtv_files([raw], notes=notes)
    assert _names(written) == ["roh.spc-hdtv.spc"]          # no list, no .cal
    assert not os.path.exists(raw + "-hdtv.spc_cal")
    assert not os.path.exists(raw + "-hdtv.cal")
    assert [n.key for n in notes] == ["msg.core.hdtv_uncalibrated"]
    assert notes[0].text("de").startswith("roh.spc: keine Energiekalibrierung")
    spc = raw + "-hdtv.spc"
    assert textspec.read(spc).calibration is None
    assert energy_cal.resolve(parse_file(spc)).calibrated is False


def test_mixed_list_names_only_the_calibrated(measured, tmp_path):
    _folder, paths, _spe = measured
    raw = _text_spectrum(tmp_path, "roh.spc", _counts(3), par=None)
    state = _state(raw, paths[0])
    notes = []
    driver.export_hdtv(state, notes=notes)
    want = "1-hdtv.spc: -2.709   0.252002   0.0\n"
    assert _list_of(raw + "-hdtv.spc_cal") == want
    assert _list_of(paths[0] + "-hdtv.spc_cal") == want
    assert not os.path.exists(raw + "-hdtv.cal")
    assert len(notes) == 1
    assert energy_cal.resolve(parse_file(raw + "-hdtv.spc")).calibrated is False


def test_carry_over_follows_the_plot(measured, tmp_path):
    """The plot draws an uncalibrated spectrum below a calibrated one with
    that one's calibration (carry-over, A037): the export writes the same."""
    _folder, paths, _spe = measured
    raw = _text_spectrum(tmp_path, "roh.spc", _counts(3), par=None)
    notes = []
    driver.export_hdtv(_state(paths[0], raw), notes=notes)
    assert _list_of(raw + "-hdtv.cal") == "-2.709 0.252002 0.0\n"
    assert notes == []


def test_automation_names_the_uncalibrated_spectrum(tmp_path, monkeypatch,
                                                    capsys):
    raw = _text_spectrum(tmp_path, "roh.spc", _counts(3), par=None)
    monkeypatch.chdir(tmp_path)
    automation.run_mode(_state(raw, automation_var="Auto to HDTV"),
                        "Auto to HDTV")
    out = capsys.readouterr().out
    assert "Auto to HDTV: roh.spc: no energy calibration — exported without" in out


# --------------------------------------------------------------------------- #
# 3. only one time in a text spectrum
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("live, real, times, key, de", [
    ("300.000", None, "300 300", "msg.core.textspec.no_real",
     "x.spc: Realzeit fehlt in der Datei — Livetime (300 s) für beide"),
    (None, "338.210", "338.21 338.21", "msg.core.textspec.no_live",
     "x.spc: Livetime fehlt in der Datei — Realzeit (338.21 s) für beide"),
    (None, None, "0 0", "msg.core.textspec.no_times", "x.spc: keine Live-"),
])
def test_one_time_stands_for_both(tmp_path, live, real, times, key, de):
    path = _text_spectrum(tmp_path, "x.spc", _counts(1), live=live, real=real)
    spec = textspec.read(path)
    assert [n.key for n in spec.notes] == [key]
    assert spec.notes[0].text("de").startswith(de)
    spe = parse_file(path)
    assert spe[2] == times
    live_s, real_s = (float(t) for t in spe[2].split())
    assert real_s - live_s == 0                       # dead time 0


def test_dead_time_in_the_metadata_is_zero(tmp_path):
    path = _text_spectrum(tmp_path, "x.spc", _counts(1), live=None)
    report = driver.metadata(_state(path))
    assert "dead:0" in report["combined_string"].replace(" ", "")
    assert "dead:-" not in report["combined_string"].replace(" ", "")


# --------------------------------------------------------------------------- #
# 4. every automation mode takes a folder; headless, never a window
# --------------------------------------------------------------------------- #
def test_every_dispatched_mode_takes_folders():
    for mode in automation._DISPATCH:
        assert P.folder_kind(mode) == filetypes.SPECTRUM, mode
    assert P.folder_kind("No automation") is None
    assert P.folder_kind("Auto chn-to-spe") == filetypes.SPECTRUM


def _run_program(args, cfg, cwd, timeout=60):
    env = dict(os.environ, PLOTSPE_CONFIG=str(cfg), QT_QPA_PLATFORM="offscreen",
               PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, os.path.join(REPO, "plotSPE.py")]
                          + [str(a) for a in args], env=env, cwd=str(cwd),
                          capture_output=True, text=True, encoding="utf-8",
                          timeout=timeout)


def test_auto_to_hdtv_with_a_folder_runs_headless(measured, tmp_path):
    folder, _paths, _spe = measured
    cfg = tmp_path / "cfg" / "plotConfig.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps({"config1": [], "config2": [
        dict(DEFAULTS, automation_var="Auto to HDTV")]}), encoding="utf-8")
    proc = _run_program([folder], cfg, tmp_path)        # raises on a hang
    assert proc.returncode == 0, proc.stderr
    assert "Automation: Auto to HDTV" in proc.stdout, proc.stdout
    names = sorted(os.listdir(str(folder)))
    for source in ("1", "2", "10", "a.spe"):
        for ext in (".spc", ".spc_cal", ".cal"):
            assert source + "-hdtv" + ext in names, names
    # a second run: the sources again (never over the first export), the
    # exports of the first run are skipped, not exported themselves
    proc = _run_program([folder], cfg, tmp_path)
    assert proc.returncode == 0, proc.stderr
    names = sorted(os.listdir(str(folder)))
    assert "1-hdtvx.spc" in names
    assert not any("-hdtv.spc-hdtv" in n for n in names), names
    assert "skipped: %s (export of 1)" % os.path.join(
        str(folder), "1-hdtv.spc") in proc.stdout


def test_cli_export_hdtv_takes_a_folder(measured, tmp_path, monkeypatch):
    folder, _paths, _spe = measured
    monkeypatch.chdir(tmp_path)
    assert cli.main(["export", "hdtv", str(folder)]) == 0
    assert os.path.isfile(str(folder / "10-hdtv.cal"))


# --------------------------------------------------------------------------- #
# 5. a short export is read back
# --------------------------------------------------------------------------- #
def test_short_export_is_read_back(tmp_path):
    spe = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), spe)   # 8 channels
    export.export_hdtv_files([spe])
    spc = spe + "-hdtv.spc"
    assert filetypes.is_spectrum(spc)
    back = parse_file(spc)
    assert back[9] == parse_file(spe)[9]
    assert back[2] == parse_file(spe)[2]
    assert energy_cal.resolve(back).koeff == (0.0, 1.0, 0.0)
    assert energy_cal.resolve(back).calibrated


def test_short_files_need_a_mark(tmp_path):
    def short(name, extra=""):
        path = str(tmp_path / name)
        with open(path, "w", encoding="ascii") as f:
            f.write("".join("%d\n" % c for c in range(1, 9)) + extra)
        return path
    # no mark: a short list of numbers is no spectrum (as before)
    assert not filetypes.is_spectrum(short("werte.txt"))
    assert not filetypes.is_spectrum(short("werte.spc", "# Live time 5 seconds\n"))
    # named like the export, but without a time comment: none either
    assert not filetypes.is_spectrum(short("b-hdtv.spc"))
    # named like the export with a time comment, or named by its list
    assert filetypes.is_spectrum(short("c-hdtv.spc", "# Live time 5 seconds\n"))
    d = short("d.spc")
    with open(d + "_cal", "w", encoding="ascii") as f:
        f.write("d.spc: 1 2 0\n")
    assert filetypes.is_spectrum(d)
    assert textspec.read(d).calibration == ("1", "2", "0")
