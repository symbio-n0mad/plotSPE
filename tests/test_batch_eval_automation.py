"""A024: the batch evaluation as automation ("Auto peak evaluation", "Auto
ROI evaluation").

The settings come from the config key "batch_eval" (or a .json argument),
one result file ``batch_eval_<YYYYMMDD-HHMM>.txt|.xlsx`` for all spectra
of the run lands in the folder of the first spectrum, never over an
existing file; a folder argument stands for its spectra. The run over the
fixture folder writes the SAME file as the direct core call — the goldens
of A023/A034 (``tests/golden/batch_eval``), with the time fixed.

All files live in ``tmp_path`` (config files hermetic, ``conftest.py``)."""
import json
import os
import shutil
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chn_bytes as cb  # noqa: E402

import plotSPE as P  # noqa: E402
import plotspe  # noqa: E402
from plotspe.core import batch_eval as B  # noqa: E402
from plotspe.gui_modern import config_bridge  # noqa: E402
from tests.test_batch_eval_output import (  # noqa: E402
    GOLDEN, PEAK_SETTINGS, ROI_SETTINGS, VERSION, WHEN, _inputs)

DEFAULTS = P.EXTRA_CONFIG[0]
PEAK_MODE = "Auto peak evaluation"
ROI_MODE = "Auto ROI evaluation"


@pytest.fixture
def fixed(monkeypatch):
    """The time and the version of the goldens."""
    monkeypatch.setattr(B, "_now", lambda: WHEN)
    monkeypatch.setattr(plotspe, "__version__", VERSION)


@pytest.fixture
def spectra(tmp_path):
    """The golden inputs of A023 in one folder "Messung ä" (sorted by name
    they are in the golden's order: a, b, c, peak)."""
    folder = tmp_path / "Messung ä"
    folder.mkdir()
    paths = _inputs(folder)
    shutil.copyfile(paths[-1], str(folder / "peak.spe"))
    return folder


def _armed(monkeypatch, mode, *args, batch=None):
    P.save_config([], [dict(DEFAULTS, automation_var=mode)])
    if batch is not None:
        config_bridge.set_batch_eval(batch)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py"] + [str(a) for a in args])


def _results(folder):
    return sorted(n for n in os.listdir(str(folder)) if n.startswith("batch_eval_"))


def _text(path):
    with open(str(path), encoding="utf-8") as f:      # universal newlines
        return f.read()


def _golden(name):
    return (GOLDEN / name).read_bytes().decode("utf-8")


# --------------------------------------------------------------------------- #
# the run over a folder = the direct core call (golden)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("mode, settings, golden", [
    (PEAK_MODE, PEAK_SETTINGS, "peaks.txt"),
    (ROI_MODE, ROI_SETTINGS, "rois.txt")])
def test_folder_run_writes_the_golden(spectra, tmp_path, monkeypatch, capsys,
                                      fixed, mode, settings, golden):
    # the stored mode is the OTHER one: the automation mode decides
    other = "rois" if settings.mode == "peaks" else "peaks"
    stored = B.config_of(settings, "txt")
    stored["mode"] = other
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, mode, spectra, batch=stored)
    config_before = open(P.CONFIG_FILE, "rb").read()
    assert P.should_run_automation() is True
    P.main()
    assert _results(spectra) == ["batch_eval_20261124-1200.txt"]
    out = spectra / "batch_eval_20261124-1200.txt"
    assert _text(out) == _golden(golden)
    # the same as the direct core call
    direct = tmp_path / "direct.txt"
    B.write_eval_text(B.evaluate_files(
        [str(spectra / n) for n in ("a.spe", "b.spe", "c.spe", "peak.spe")],
        settings), str(direct), settings, version=VERSION, when=WHEN)
    assert _text(out) == _text(direct)
    assert open(P.CONFIG_FILE, "rb").read() == config_before   # saves nothing
    text = capsys.readouterr().out
    assert "Automation: %s" % mode in text
    assert "File successfully saved as: %s" % os.path.abspath(str(out)) in text


def test_never_overwrites_a_counter_is_appended(spectra, tmp_path, monkeypatch,
                                                fixed):
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, PEAK_MODE, spectra,
           batch=B.config_of(PEAK_SETTINGS, "txt"))
    first = spectra / "batch_eval_20261124-1200.txt"
    first.write_text("meins", encoding="utf-8")
    P.main()
    P.main()
    assert _results(spectra) == ["batch_eval_20261124-1200.txt",
                                 "batch_eval_20261124-1200_2.txt",
                                 "batch_eval_20261124-1200_3.txt"]
    assert _text(first) == "meins"
    assert _text(spectra / "batch_eval_20261124-1200_2.txt") == _golden("peaks.txt")


def test_output_goes_next_to_the_first_spectrum(spectra, tmp_path, monkeypatch,
                                                fixed):
    elsewhere = tmp_path / "anders"
    elsewhere.mkdir()
    first = elsewhere / "erst.spe"
    shutil.copyfile(str(spectra / "peak.spe"), str(first))
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, PEAK_MODE, first, spectra,
           batch=B.config_of(PEAK_SETTINGS, "txt"))
    P.main()
    assert _results(elsewhere) == ["batch_eval_20261124-1200.txt"]
    assert _results(spectra) == []
    text = _text(elsewhere / "batch_eval_20261124-1200.txt")
    assert "# Spectra: 5" in text


def test_xlsx_format_from_the_config(spectra, tmp_path, monkeypatch, fixed):
    openpyxl = pytest.importorskip("openpyxl")
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, ROI_MODE, spectra,
           batch=B.config_of(ROI_SETTINGS, "xlsx"))
    P.main()
    assert _results(spectra) == ["batch_eval_20261124-1200.xlsx"]
    wb = openpyxl.load_workbook(str(spectra / "batch_eval_20261124-1200.xlsx"))
    assert wb.sheetnames == [B.RESULTS_SHEET, B.PARAMETERS_SHEET]
    rows = B.evaluate_files([str(spectra / n) for n in
                             ("a.spe", "b.spe", "c.spe", "peak.spe")], ROI_SETTINGS)
    assert wb[B.RESULTS_SHEET].max_row == 1 + len(rows)


def test_peak_mode_without_energies_writes_nothing(spectra, tmp_path,
                                                   monkeypatch, capsys, fixed):
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, PEAK_MODE, spectra)            # no "batch_eval" key
    P.main()
    assert _results(spectra) == []
    out = capsys.readouterr().out
    assert ("Auto peak evaluation: peak mode without target energies" in out
            and "nothing written." in out)


def test_roi_mode_without_stored_settings_takes_the_defaults(
        spectra, tmp_path, monkeypatch, fixed):
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, ROI_MODE, spectra)             # an older config
    P.main()
    text = _text(spectra / "batch_eval_20261124-1200.txt")
    assert "# Mode: rois" in text
    assert "# Expected FWHM [keV]: %g" % B.DEFAULT_FWHM_KEV in text


@pytest.mark.parametrize("tol, status", [(0.05, "not found"), (3.0, "ok")])
def test_tolerance_and_energies_come_from_the_config(spectra, tmp_path,
                                                     monkeypatch, fixed, tol,
                                                     status):
    """The line at 500 keV searched at 500.6 keV: a tolerance too narrow
    means "not found", a wide one finds it — the stored value counts."""
    settings = B.EvalSettings(mode="peaks", energies_kev=(500.6,),
                              tolerance_kev=tol)
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, PEAK_MODE, spectra / "a.spe",
           batch=B.config_of(settings, "txt"))
    P.main()
    text = _text(spectra / "batch_eval_20261124-1200.txt")
    assert "# Target energies [keV]: 500.6" in text
    assert "# Tolerance [keV]: %g" % tol in text
    (line,) = [ln for ln in text.splitlines() if ln.startswith("a.spe")]
    assert "\t%s\t" % status in line


def test_a_json_argument_brings_its_settings(spectra, tmp_path, monkeypatch,
                                             fixed):
    template = tmp_path / "auswertung.json"
    template.write_text(json.dumps({
        "config1": [], "config2": [dict(DEFAULTS, automation_var=PEAK_MODE)],
        "batch_eval": B.config_of(PEAK_SETTINGS, "txt")}), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    P.save_config([], [dict(DEFAULTS)])               # stored: no automation
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", str(template), str(spectra)])
    assert P.should_run_automation() is True
    P.main()
    assert _text(spectra / "batch_eval_20261124-1200.txt") == _golden("peaks.txt")
    assert config_bridge.get_batch_eval() is None      # nothing stored


# --------------------------------------------------------------------------- #
# A024 Punkt 6b: an uncalibrated .chn in peak mode
# --------------------------------------------------------------------------- #
def _uncalibrated_chn(path):
    # the reader's marker: an all-zero energy calibration = none
    path.write_bytes(cb.chn_bytes([3] * 64, trailer_kwargs={
        "energy": (0.0, 0.0, 0.0)}))
    return path


def test_uncalibrated_chn_is_skipped_per_spectrum(spectra, tmp_path,
                                                  monkeypatch, capsys, fixed):
    from plotspe.core import chn
    raw = _uncalibrated_chn(spectra / "roh.chn")
    assert chn.read_chn(str(raw)).energy_calibration is None
    assert chn.has_energy_calibration(str(raw)) is False
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, PEAK_MODE, raw, spectra / "peak.spe",
           batch=B.config_of(PEAK_SETTINGS, "txt"))
    P.main()
    text = _text(spectra / "batch_eval_20261124-1200.txt")
    rows = [ln.split("\t") for ln in text.splitlines()
            if ln.startswith("roh.chn")]
    assert len(rows) == 1                     # one row, not one per target
    head = [h for h, _f, _k in B.COLUMNS]
    row = dict(zip(head, rows[0]))
    assert row["Status"] == "uncalibrated - skipped"
    assert row["Centroid [keV]"] == "" and row["Target [keV]"] == ""
    out = capsys.readouterr().out
    assert "Auto peak evaluation: roh.chn: uncalibrated - skipped" in out


def test_uncalibrated_chn_in_roi_mode_has_no_kev(tmp_path):
    raw = _uncalibrated_chn(tmp_path / "roh.chn")
    data = B.load_spectrum(str(raw))
    assert data.uncalibrated and data.koeff is None
    calibrated = tmp_path / "kal.chn"
    calibrated.write_bytes(cb.mini_chn_bytes())
    assert not B.load_spectrum(str(calibrated)).uncalibrated


# --------------------------------------------------------------------------- #
# A024 Punkt 6a: a broken $ROI block says nothing on the console
# --------------------------------------------------------------------------- #
def test_broken_roi_block_is_quiet_and_noted(tmp_path, capsys):
    from plotspe.core.roi import find_roi
    src = (GOLDEN.parent.parent / "fixtures" / "peak.spe").read_text(
        encoding="utf-8")
    broken = tmp_path / "kaputt.spe"
    broken.write_text(src.replace("$ROI:\n", "$ROI:\nzwei\n", 1)
                      if "$ROI:\n" in src else src + "$ROI:\nzwei\n",
                      encoding="utf-8")
    assert find_roi(str(broken)) == []
    with pytest.raises(ValueError):
        find_roi(str(broken), strict=True)
    rows = B.evaluate_files([str(broken)], ROI_SETTINGS)
    assert capsys.readouterr().out == ""
    assert "the $ROI block is not readable" in rows[0].note


# --------------------------------------------------------------------------- #
# the pieces of the run
# --------------------------------------------------------------------------- #
def test_settings_from_config_tolerant():
    s, fmt = B.settings_from_config(None)
    assert s == B.EvalSettings() and fmt == "txt"
    s, fmt = B.settings_from_config({"tolerance_kev": "x", "format": ".XLSX",
                                     "energies_kev": [100]}, mode="rois")
    assert s.mode == "rois" and s.tolerance_kev == B.DEFAULT_TOLERANCE_KEV
    assert s.energies_kev == (100.0,) and fmt == "xlsx"
    back = B.settings_from_config(B.config_of(PEAK_SETTINGS, "xlsx"))
    assert back == (PEAK_SETTINGS, "xlsx")


def test_unique_output_path(tmp_path):
    when = datetime(2026, 1, 2, 3, 4, 59)
    p = B.unique_output_path(str(tmp_path), "xlsx", when)
    assert os.path.basename(p) == "batch_eval_20260102-0304.xlsx"
    open(p, "w").close()
    assert os.path.basename(B.unique_output_path(str(tmp_path), "xlsx", when)) \
        == "batch_eval_20260102-0304_2.xlsx"
    assert os.path.basename(B.unique_output_path(str(tmp_path), "txt", when)) \
        == "batch_eval_20260102-0304.txt"


def test_tally():
    rows = [B.EvalRow(file="x", path="x", mode="peak", status=s) for s in (
        B.STATUS_OK, B.STATUS_FIT_FAILED, B.STATUS_NOT_FOUND, B.STATUS_NO_ROIS,
        B.STATUS_UNCALIBRATED, B.STATUS_UNREADABLE)]
    assert B.tally(rows) == {"found": 2, "not_found": 2, "other": 2}
