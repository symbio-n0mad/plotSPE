"""A031 — the actions that were only in the window, now also as automation
modes: "Auto rebin", "Auto apply energy calibration", "Auto find peaks",
"Auto decay correction".

Each mode: a fixture spectrum in, the output file checked for its CONTENT
against values worked out here independently of the program (sums of the
raw channel lines, the calibration polynomial, where the peaks were put,
the decay law). Parameters come from the config keys the windows store; a
missing one writes nothing and says so; an existing output is never
overwritten (a counter is appended); the path goes to the console.

All files live in ``tmp_path`` (config files hermetic, ``conftest.py``)."""
import json
import math
import os
import shutil
import sys
from datetime import datetime

import pytest

import plotSPE as P
from plotspe import automation
from plotspe.core import decay
from plotspe.gui_modern import config_bridge
from plotspe.gui_modern.state import GuiState, user_roi_key

DEFAULTS = P.EXTRA_CONFIG[0]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINI = os.path.join(REPO, "tests", "fixtures", "mini.spe")
WHEN = datetime(2026, 12, 1, 9, 30)


@pytest.fixture
def fixed(monkeypatch):
    monkeypatch.setattr(automation, "_now", lambda: WHEN)


def _armed(monkeypatch, mode, *args, **settings):
    P.save_config([], [dict(DEFAULTS, automation_var=mode, **settings)])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py"] + [str(a) for a in args])


def _names(folder):
    return sorted(os.listdir(str(folder)))


def _lines(path):
    with open(str(path), encoding="utf-8") as f:
        return f.read().splitlines()


def _block(lines, marker, n=1):
    i = lines.index(marker)
    return lines[i + 1:i + 1 + n]


def _counts(lines):
    i = lines.index("$DATA:")
    first, last = (int(v) for v in lines[i + 1].split())
    return [int(v) for v in lines[i + 2:i + 2 + last - first + 1]]


def _write_spe(path, counts, cal="0 1 0", meas="100 100", rois=(),
               date="01/01/2026 10:00:00"):
    lines = ["$SPEC_ID:", "a031", "$DATE_MEA:", date, "$MEAS_TIM:", meas,
             "$DATA:", "0 %d" % (len(counts) - 1)]
    lines += ["%8d" % c for c in counts]
    lines += ["$ROI:", str(len(rois))] + ["%d %d" % r for r in rois]
    if cal is not None:
        lines += ["$ENER_FIT:", " ".join(cal.split()[:2]),
                  "$MCA_CAL:", "3", cal + " keV"]
    with open(str(path), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return str(path)


def _gauss(n, peaks, background=0.0):
    out = []
    for ch in range(n):
        v = background
        for area, mu, sigma in peaks:
            v += area / (sigma * math.sqrt(2 * math.pi)) * math.exp(
                -0.5 * ((ch - mu) / sigma) ** 2)
        out.append(int(round(v)))
    return out


# --------------------------------------------------------------------------- #
# Auto rebin
# --------------------------------------------------------------------------- #
def test_rebin_sums_the_channels_and_keeps_the_energies(tmp_path, monkeypatch,
                                                        capsys):
    src = tmp_path / "a.spe"
    shutil.copyfile(MINI, str(src))
    _armed(monkeypatch, "Auto rebin", src, rebin_factor="3")
    P.main()
    out = tmp_path / "a_rebin3.spe"
    assert _names(tmp_path) == ["a.spe", "a_rebin3.spe"]
    old, new = _lines(src), _lines(out)
    raw = _counts(old)
    # every 3 adjacent raw channel lines summed, a last incomplete group
    # dropped
    expected = [sum(raw[3 * j:3 * j + 3]) for j in range(len(raw) // 3)]
    assert _counts(new) == expected
    # channel j of the result has the energy of the centre of old channels
    # 3j..3j+2, i.e. of old channel 3j+1
    k_old = [float(v) for v in _block(old, "$MCA_CAL:", 2)[1].split()[:3]]
    k_new = [float(v) for v in _block(new, "$MCA_CAL:", 2)[1].split()[:3]]

    def energy(k, ch):
        return k[0] + k[1] * ch + k[2] * ch * ch
    for j in (0, 5, len(expected) - 1):
        assert energy(k_new, j) == pytest.approx(energy(k_old, 3 * j + 1),
                                                 rel=1e-6)
    text = capsys.readouterr().out
    assert "File successfully saved as: %s" % str(out) in text


def test_rebin_without_a_factor_writes_nothing(tmp_path, monkeypatch, capsys):
    src = tmp_path / "a.spe"
    shutil.copyfile(MINI, str(src))
    _armed(monkeypatch, "Auto rebin", src)            # rebin_factor ""
    P.main()
    assert _names(tmp_path) == ["a.spe"]
    text = capsys.readouterr().out
    assert "no rebin factor set" in text and "nothing written" in text


@pytest.mark.parametrize("factor", ["1", "2.5", "zwei"])
def test_rebin_with_an_unusable_factor_writes_nothing(tmp_path, monkeypatch,
                                                      capsys, factor):
    src = tmp_path / "a.spe"
    shutil.copyfile(MINI, str(src))
    _armed(monkeypatch, "Auto rebin", src, rebin_factor=factor)
    P.main()
    assert _names(tmp_path) == ["a.spe"]
    assert "not a whole number >= 2" in capsys.readouterr().out


def test_rebin_never_overwrites(tmp_path, monkeypatch):
    src = tmp_path / "a.spe"
    shutil.copyfile(MINI, str(src))
    (tmp_path / "a_rebin2.spe").write_text("meins", encoding="utf-8")
    _armed(monkeypatch, "Auto rebin", src, rebin_factor="2")
    P.main()
    assert _names(tmp_path) == ["a.spe", "a_rebin2.spe", "a_rebin2_2.spe"]
    assert (tmp_path / "a_rebin2.spe").read_text(encoding="utf-8") == "meins"


def test_rebin_factor_from_a_json_argument(tmp_path, monkeypatch):
    """The parameter travels with a .json configuration like every other
    setting: its factor counts, not the stored one."""
    src = tmp_path / "a.spe"
    shutil.copyfile(MINI, str(src))
    cfg = tmp_path / "vorlage.json"
    cfg.write_text(json.dumps({"config1": [], "config2": [dict(
        DEFAULTS, automation_var="Auto rebin", rebin_factor="4")]}),
        encoding="utf-8")
    _armed(monkeypatch, "Auto rebin", src, cfg, rebin_factor="2")
    P.main()
    assert "a_rebin4.spe" in _names(tmp_path)
    assert "a_rebin2.spe" not in _names(tmp_path)


@pytest.mark.parametrize("where", ["json", "bare-json", "config"])
def test_rebin_factor_as_a_number_in_a_hand_written_config(tmp_path, monkeypatch,
                                                           where):
    """A037 Punkt 9: ``"rebin_factor": 3`` (a number, not the text the
    window stores) counts like ``"3"`` - in a .json argument and in the
    configuration itself."""
    src = tmp_path / "a.spe"
    shutil.copyfile(MINI, str(src))
    if where == "json":
        cfg = tmp_path / "vorlage.json"
        cfg.write_text(json.dumps({"config1": [], "config2": [dict(
            DEFAULTS, automation_var="Auto rebin", rebin_factor=3)]}),
            encoding="utf-8")
        _armed(monkeypatch, "Auto rebin", src, cfg, rebin_factor="2")
    elif where == "bare-json":                  # only the two keys
        cfg = tmp_path / "vorlage.json"
        cfg.write_text(json.dumps({"config1": [], "config2": [dict(
            automation_var="Auto rebin", rebin_factor=3)]}), encoding="utf-8")
        _armed(monkeypatch, "Auto rebin", src, cfg, rebin_factor="2")
    else:
        _armed(monkeypatch, "Auto rebin", src, rebin_factor=3)
    P.main()
    assert "a_rebin3.spe" in _names(tmp_path)


# --------------------------------------------------------------------------- #
# Auto apply energy calibration
# --------------------------------------------------------------------------- #
def test_apply_calibration_writes_the_stored_one_into_the_file(
        tmp_path, monkeypatch, capsys):
    src = tmp_path / "a.spe"
    other = tmp_path / "b.spe"
    shutil.copyfile(MINI, str(src))
    shutil.copyfile(MINI, str(other))
    _armed(monkeypatch, "Auto apply energy calibration", src, other)
    config_bridge.set_energy_cal({user_roi_key(str(src)): [1.0, 0.5, 0.001]})
    P.main()
    assert _names(tmp_path) == ["a.spe", "a_cal.spe", "b.spe"]
    old, new = _lines(src), _lines(tmp_path / "a_cal.spe")
    assert _counts(new) == _counts(old)
    assert _block(new, "$MEAS_TIM:") == _block(old, "$MEAS_TIM:")
    assert _block(new, "$ENER_FIT:") == ["1 0.5"]
    assert _block(new, "$MCA_CAL:", 2) == ["3", "1 0.5 0.001"]
    # read back by the program: channel 100 at 1 + 0.5*100 + 0.001*100^2
    from plotspe.gui_modern import driver
    state = GuiState(rows=[], settings=dict(DEFAULTS))
    from plotspe.gui_modern.state import SpectrumRow
    state.rows = [SpectrumRow(file_path=str(tmp_path / "a_cal.spe"))]
    view = driver.spectrum_view(state)
    from plotspe.core.roi_stats import channel_to_kev
    assert channel_to_kev(100, view["koeff"]) == pytest.approx(61.0)
    text = capsys.readouterr().out
    assert "b.spe: no stored energy calibration - skipped" in text
    assert "File successfully saved as: %s" % str(tmp_path / "a_cal.spe") in text


def test_apply_calibration_adds_the_blocks_to_an_uncalibrated_file(
        tmp_path, monkeypatch):
    src = _write_spe(tmp_path / "u.spe", [5, 6, 7, 8], cal=None)
    _armed(monkeypatch, "Auto apply energy calibration", src)
    config_bridge.set_energy_cal({user_roi_key(src): [2.0, 3.0, 0.0]})
    P.main()
    new = _lines(tmp_path / "u_cal.spe")
    assert _counts(new) == [5, 6, 7, 8]
    assert _block(new, "$ENER_FIT:") == ["2 3"]
    assert _block(new, "$MCA_CAL:", 2) == ["3", "2 3 0"]


def test_apply_calibration_without_any_writes_nothing(tmp_path, monkeypatch,
                                                      capsys):
    src = tmp_path / "a.spe"
    shutil.copyfile(MINI, str(src))
    _armed(monkeypatch, "Auto apply energy calibration", src)
    P.main()
    assert _names(tmp_path) == ["a.spe"]
    assert "no stored energy calibration" in capsys.readouterr().out


def test_apply_calibration_never_overwrites(tmp_path, monkeypatch):
    src = tmp_path / "a.spe"
    shutil.copyfile(MINI, str(src))
    (tmp_path / "a_cal.spe").write_text("meins", encoding="utf-8")
    _armed(monkeypatch, "Auto apply energy calibration", src)
    config_bridge.set_energy_cal({user_roi_key(str(src)): [1.0, 0.5, 0.0]})
    P.main()
    assert _names(tmp_path) == ["a.spe", "a_cal.spe", "a_cal_2.spe"]
    assert (tmp_path / "a_cal.spe").read_text(encoding="utf-8") == "meins"


# --------------------------------------------------------------------------- #
# Auto find peaks
# --------------------------------------------------------------------------- #
#: two Gaussians (area, centre, sigma) on a flat 20: a strong one at
#: channel 300 and a weak one at 700; with "0 0.5 0" keV they sit at
#: 150 and 350 keV
PEAKS = [(20000.0, 300, 2.0), (600.0, 700, 2.0)]


def _peak_rows(path):
    lines = [l for l in _lines(path) if not l.startswith("#")]
    assert lines[0].split("\t") == ["File", "Peak channel", "Energy [keV]",
                                    "ROI from [ch]", "ROI to [ch]", "Note"]
    return [l.split("\t") for l in lines[1:]]


def test_find_peaks_lists_the_peaks_where_they_were_put(tmp_path, monkeypatch,
                                                        capsys, fixed):
    a = _write_spe(tmp_path / "a.spe", _gauss(1024, PEAKS, 20.0),
                   cal="0 0.5 0")
    flat = _write_spe(tmp_path / "flat.spe", [20] * 1024, cal="0 0.5 0")
    _armed(monkeypatch, "Auto find peaks", a, flat)
    P.main()
    out = tmp_path / "peaks_20261201-0930.txt"
    assert _names(tmp_path) == ["a.spe", "flat.spe", out.name]
    rows = _peak_rows(out)
    assert rows == [
        ["a.spe", "300", "150.000", "295", "305", ""],
        ["a.spe", "700", "350.000", "695", "705", ""],
        ["flat.spe", "", "", "", "", "no peaks found"]]
    head = _lines(out)
    assert "# Significance threshold [sigma]: 3" in head
    assert "# Expected FWHM [channels]: 4" in head
    assert "File successfully saved as: %s" % str(out) in capsys.readouterr().out


def test_find_peaks_takes_the_threshold_of_the_config(tmp_path, monkeypatch,
                                                      fixed):
    """The weak peak is about 6 sigma significant: a threshold of 20 from
    the config leaves only the strong one."""
    a = _write_spe(tmp_path / "a.spe", _gauss(1024, PEAKS, 20.0),
                   cal="0 0.5 0")
    _armed(monkeypatch, "Auto find peaks", a, peak_threshold="20",
           peak_fwhm="4")
    P.main()
    rows = _peak_rows(tmp_path / "peaks_20261201-0930.txt")
    assert [r[1] for r in rows] == ["300"]
    assert "# Significance threshold [sigma]: 20" in _lines(
        tmp_path / "peaks_20261201-0930.txt")


def test_an_old_config_without_the_new_keys_runs(tmp_path, monkeypatch,
                                                 fixed):
    """A config from before A031 has none of the parameter keys: the peak
    search runs with the window's defaults (as "Find peaks" always did)."""
    a = _write_spe(tmp_path / "a.spe", _gauss(1024, PEAKS, 20.0),
                   cal="0 0.5 0")
    old = {k: v for k, v in DEFAULTS.items()
           if k not in ("rebin_factor", "peak_threshold", "peak_fwhm",
                        "decay_target")}
    P.save_config([], [dict(old, automation_var="Auto find peaks")])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", a])
    P.main()
    rows = _peak_rows(tmp_path / "peaks_20261201-0930.txt")
    assert [r[1] for r in rows] == ["300", "700"]


def test_find_peaks_with_an_unusable_parameter_writes_nothing(
        tmp_path, monkeypatch, capsys, fixed):
    a = _write_spe(tmp_path / "a.spe", _gauss(1024, PEAKS, 20.0))
    _armed(monkeypatch, "Auto find peaks", a, peak_threshold="-1")
    P.main()
    assert _names(tmp_path) == ["a.spe"]
    text = capsys.readouterr().out
    assert "peak search threshold" in text and "nothing written" in text


def test_find_peaks_never_overwrites_and_takes_a_folder(tmp_path, monkeypatch,
                                                        fixed):
    folder = tmp_path / "Messung"
    folder.mkdir()
    _write_spe(folder / "a.spe", _gauss(1024, PEAKS, 20.0), cal=None)
    (folder / "peaks_20261201-0930.txt").write_text("meins", encoding="utf-8")
    _armed(monkeypatch, "Auto find peaks", folder)
    P.main()
    assert _names(folder) == ["a.spe", "peaks_20261201-0930.txt",
                              "peaks_20261201-0930_2.txt"]
    assert (folder / "peaks_20261201-0930.txt").read_text(
        encoding="utf-8") == "meins"
    rows = _peak_rows(folder / "peaks_20261201-0930_2.txt")
    assert [r[1] for r in rows] == ["300", "700"]
    # without calibration in channels only, said so
    assert rows[0][2] == "" and rows[0][5] == "no energy calibration"


# --------------------------------------------------------------------------- #
# Auto decay correction
# --------------------------------------------------------------------------- #
#: a peak of known area on NO background in the ROI 100-120: net = gross
DECAY_COUNTS = _gauss(512, [(10000.0, 110, 1.5)])
N_NET = sum(DECAY_COUNTS[100:121])
HALF_LIFE_S = 3600.0
LIVE = REAL = 100.0


def _line_entry(**extra):
    entry = decay.custom_assignment(decay.LineData(
        "Test-1", 1.0, "h", None, 110.0, 50.0, None, library=False))
    entry.update(extra)
    return entry


def _with_assignment(path, target=None):
    state = GuiState(rows=[], settings=dict(DEFAULTS))
    state.set_assignment(path, decay.area_key(100, 120),
                         _line_entry(efficiency=0.1))
    if target:
        state.set_measurement_time(path, {"stamp": None, "is_end": False,
                                          "target": target})
    config_bridge.set_decay(state)


def _decay_rows(path):
    lines = [l for l in _lines(path) if not l.startswith("#")]
    head = lines[0].split("\t")
    return [dict(zip(head, l.split("\t"))) for l in lines[1:]], lines[0]


def _expected(dt_s):
    """The decay law by hand: rate at the start = N / t_live times the
    correction for the decay during the measurement lam*t_r/(1-e^-lam*t_r),
    then e^-lam*dt; activity = rate / (efficiency * emission probability)."""
    lam = math.log(2) / HALF_LIFE_S
    rate0 = N_NET / LIVE * lam * REAL / (1 - math.exp(-lam * REAL))
    rate = rate0 * math.exp(-lam * dt_s)
    return rate0, rate, rate0 / (0.1 * 0.5), rate / (0.1 * 0.5)


def test_decay_correction_at_the_target_of_the_config(tmp_path, monkeypatch,
                                                      capsys, fixed):
    a = _write_spe(tmp_path / "a.spe", DECAY_COUNTS, rois=[(100, 120)])
    _armed(monkeypatch, "Auto decay correction", a,
           decay_target="2026-01-01 11:00:00")      # one half-life later
    _with_assignment(a)
    P.main()
    out = tmp_path / "decay_20261201-0930.txt"
    assert _names(tmp_path) == ["a.spe", out.name]
    rows, _head = _decay_rows(out)
    assert len(rows) == 1
    row = rows[0]
    rate0, rate, act0, act = _expected(3600.0)
    assert rate == pytest.approx(rate0 / 2)          # one half-life
    assert row["File"] == "a.spe" and row["ROI [ch]"] == "100-120"
    assert row["Nuclide"] == "Test-1" and row["Assignment"] == "stored"
    assert float(row["Net"]) == pytest.approx(N_NET, rel=1e-6)
    assert row["Start"] == "2026-01-01 10:00:00"
    assert row["Target"] == "2026-01-01 11:00:00"
    assert float(row["Rate at start [1/s]"]) == pytest.approx(rate0, rel=1e-5)
    assert float(row["Rate at target [1/s]"]) == pytest.approx(rate, rel=1e-5)
    assert float(row["Activity at start [Bq]"]) == pytest.approx(act0, rel=1e-5)
    assert float(row["Activity at target [Bq]"]) == pytest.approx(act, rel=1e-5)
    assert "File successfully saved as: %s" % str(out) in capsys.readouterr().out


def test_decay_the_spectrums_own_target_wins(tmp_path, monkeypatch, fixed):
    a = _write_spe(tmp_path / "a.spe", DECAY_COUNTS, rois=[(100, 120)])
    _armed(monkeypatch, "Auto decay correction", a,
           decay_target="2026-01-01 11:00:00")
    _with_assignment(a, target="2026-01-01 12:00:00")   # two half-lives
    P.main()
    rows, _head = _decay_rows(tmp_path / "decay_20261201-0930.txt")
    _r0, rate, _a0, _act = _expected(7200.0)
    assert rows[0]["Target"] == "2026-01-01 12:00:00"
    assert float(rows[0]["Rate at target [1/s]"]) == pytest.approx(rate,
                                                                   rel=1e-5)


def test_decay_without_a_target_writes_nothing(tmp_path, monkeypatch, capsys,
                                               fixed):
    a = _write_spe(tmp_path / "a.spe", DECAY_COUNTS, rois=[(100, 120)])
    _armed(monkeypatch, "Auto decay correction", a)      # decay_target ""
    _with_assignment(a)
    P.main()
    assert _names(tmp_path) == ["a.spe"]
    text = capsys.readouterr().out
    assert "no target time set" in text and "nothing written" in text


def test_decay_with_an_unusable_target_writes_nothing(tmp_path, monkeypatch,
                                                      capsys, fixed):
    a = _write_spe(tmp_path / "a.spe", DECAY_COUNTS, rois=[(100, 120)])
    _armed(monkeypatch, "Auto decay correction", a, decay_target="morgen")
    _with_assignment(a)
    P.main()
    assert _names(tmp_path) == ["a.spe"]
    assert "is not a timestamp" in capsys.readouterr().out


def test_decay_without_a_nuclide_writes_nothing(tmp_path, monkeypatch,
                                                capsys, fixed):
    """No stored assignment and no calibrated library line near the
    centroid: there is nothing to evaluate."""
    a = _write_spe(tmp_path / "a.spe", DECAY_COUNTS, rois=[(100, 120)],
                   cal=None)
    _armed(monkeypatch, "Auto decay correction", a,
           decay_target="2026-01-01 11:00:00")
    P.main()
    assert _names(tmp_path) == ["a.spe"]
    assert "no ROI with a known nuclide" in capsys.readouterr().out


def test_decay_never_overwrites(tmp_path, monkeypatch, fixed):
    a = _write_spe(tmp_path / "a.spe", DECAY_COUNTS, rois=[(100, 120)])
    (tmp_path / "decay_20261201-0930.txt").write_text("meins",
                                                      encoding="utf-8")
    _armed(monkeypatch, "Auto decay correction", a,
           decay_target="2026-01-01 11:00:00")
    _with_assignment(a)
    P.main()
    assert _names(tmp_path) == ["a.spe", "decay_20261201-0930.txt",
                                "decay_20261201-0930_2.txt"]
    assert (tmp_path / "decay_20261201-0930.txt").read_text(
        encoding="utf-8") == "meins"


# --------------------------------------------------------------------------- #
# Auto metadata export (a mode of before; its content test for the Soll list)
# --------------------------------------------------------------------------- #
def test_metadata_export_writes_the_numbers_of_the_file(tmp_path, monkeypatch,
                                                         capsys):
    a = tmp_path / "a.spe"
    shutil.copyfile(MINI, str(a))
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, "Auto metadata export", a, outputname="meta")
    P.main()
    raw = _lines(a)
    counts = _counts(raw)
    live, real = (int(v) for v in _block(raw, "$MEAS_TIM:")[0].split())
    text = "\n".join(_lines(tmp_path / "meta.txt"))
    assert "channels: %d" % len(counts) in text
    assert "all counts: %d" % sum(counts) in text
    assert "MEAS_TIM:live:%d real:%d" % (live, real) in text
    assert "dead:%d average-dead%%:%s" % (
        real - live, round(100 * (real - live) / real, 3)) in text
    assert "All counts together:\n%d" % sum(counts) in text
    # A031: the path on the console, like every other batch output
    assert "File successfully saved as: %s" % str(tmp_path / "meta.txt") \
        in capsys.readouterr().out


# --------------------------------------------------------------------------- #
# A031: other files in a folder of the conversion are named
# --------------------------------------------------------------------------- #
def test_conversion_names_other_files_inside_a_folder(tmp_path, monkeypatch,
                                                      capsys):
    folder = tmp_path / "Ordner"
    folder.mkdir()
    shutil.copyfile(MINI, str(folder / "a.spe"))
    (folder / "notiz.txt").write_text("x", encoding="utf-8")
    (folder / "unter").mkdir()
    loose = tmp_path / "lose.dat"
    loose.write_text("x", encoding="utf-8")
    _armed(monkeypatch, "Auto spe/chn convert", folder, loose)
    P.main()
    text = capsys.readouterr().out
    assert "notiz.txt" in text and "lose.dat" in text
    assert "unter" not in text.replace("Ordner", "")
    assert (folder / "a.chn").exists()
