"""A045 — plain-text spectra (one channel content per line, times in
comment lines, calibration in ``<name>_par``) are read like a ``.spe``, and
the HDTV export follows HDTV's own reading rules.

Synthetic files in the layout of the real ones (64 channels instead of
8192; no measured data in the repository). Everything lives in
``tmp_path`` (config files hermetic, ``conftest.py``)."""
import json
import os
import sys

import pytest

import plotSPE as P
from plotspe.core import energy_cal, export, filetypes, textspec
from plotspe.core.fsutil import read_text_lines
from plotspe.core.roi import sum_values_by_ranges
from plotspe.core.spe import format_seconds, parse_file, seconds
from plotspe.core.spectrum_math import combine_spectra, subtract_spectra_core
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

DEFAULTS = P.EXTRA_CONFIG[0]
N = 64
#: a small spectrum with a peak at channel 40
COUNTS = [10 + (i * 7) % 5 for i in range(N)]
COUNTS[39:42] = [60, 150, 70]
PAR = "-2.709000 0.252002 0 -\nEnergy [keV]\n"


def _nagel(folder, name, counts=COUNTS, live="300.000", real="338.210",
           par=PAR, fmt="%.3f"):
    """A text spectrum as the acquisition program writes it: one count
    per line (%.3f), five comment lines, ``<name>_par`` beside it."""
    path = os.path.join(str(folder), name)
    lines = [fmt % c if not isinstance(c, str) else c for c in counts]
    lines += ["# Triggers 5294.000 per second",
              "# Events 5174.000 per second"]
    if real is not None:
        lines.append("# Real time %s seconds" % real)
    if live is not None:
        lines.append("# Live time %s seconds" % live)
    lines.append("# Computer time 0.000 seconds")
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    if par is not None:
        with open(path + "_par", "w", encoding="ascii", newline="\n") as f:
            f.write(par)
    return path


def _state(*paths, **settings):
    s = dict(DEFAULTS, outputname="out", roicolor="#ff0000", eff_var="1")
    s.update(settings)
    return GuiState(rows=[SpectrumRow(file_path=p, color="#0000ff", label="L")
                          for p in paths], settings=s)


# --------------------------------------------------------------------------- #
# reading
# --------------------------------------------------------------------------- #
def test_counts_times_and_calibration_arrive(tmp_path):
    path = _nagel(tmp_path, "1")
    spe = parse_file(path)
    assert spe[9] == [str(c) for c in COUNTS]          # 12.000 -> "12"
    assert spe[2] == "300 338.21"                      # live real
    cal = energy_cal.resolve(spe)
    assert cal.source == energy_cal.SOURCE_FILE
    assert cal.koeff == (-2.709, 0.252002, 0.0)        # c0 c1 c2, in order
    assert spe[1] == "1"


def test_live_time_divides_the_plot_and_fractions_are_kept(tmp_path):
    path = _nagel(tmp_path, "test", live="22.545", real="25.140")
    assert parse_file(path)[2] == "22.545 25.14"
    cols = driver.build_data_columns(_state(path, divliv_var=True), [path])
    flat = [v for row in cols for v in (row if isinstance(row, list) else [row])]
    assert pytest.approx(150 / 22.545, abs=1e-4) in flat
    # int() of "22.545" broke before; whole seconds would be 2 % off
    report = driver.metadata(_state(path))
    assert "dead:2.595" in report["combined_string"]
    assert report["sum_live"] == pytest.approx(22.545)


def test_rate_of_the_real_layout(tmp_path):
    """Live 300 s / real 338.21 s as in the real files: counts / 300."""
    path = _nagel(tmp_path, "1")
    cols = driver.build_data_columns(_state(path, divliv_var=True), [path])
    flat = [v for row in cols for v in (row if isinstance(row, list) else [row])]
    assert pytest.approx(0.5) in flat                  # 150 / 300


@pytest.mark.parametrize("par, note", [
    ("-2.709000 0.252002 0 -\n", "msg.core.textspec.par_channels"),
    ("0 1 0 -\nchannel\n", "msg.core.textspec.par_channels"),
    ("1 0.5 0 -\nEnergy [MeV]\n", "msg.core.textspec.par_unit"),
    ("- -\nEnergy [keV]\n", "msg.core.textspec.par_unreadable"),
])
def test_par_without_kev_gives_no_calibration(tmp_path, par, note):
    path = _nagel(tmp_path, "x", par=par)
    spe = parse_file(path)
    assert energy_cal.resolve(spe).source == energy_cal.SOURCE_NONE
    assert [n.key for n in textspec.notes(path)] == [note]


def test_known_ending_without_par_is_read_uncalibrated_with_a_note(tmp_path):
    path = _nagel(tmp_path, "probe.SPC", par=None)
    assert filetypes.kind_of(path) == filetypes.SPECTRUM
    spe = parse_file(path)
    assert spe[9] == [str(c) for c in COUNTS]
    assert energy_cal.resolve(spe).source == energy_cal.SOURCE_NONE
    assert [n.key for n in textspec.notes(path)] == [
        "msg.core.textspec.no_calibration"]


def test_calibration_list_beside_the_spectrum(tmp_path):
    """Without ``_par``: the HDTV calibration list ``<name>_cal``, the
    line with this file's name (other lines and malformed ones ignored)."""
    path = _nagel(tmp_path, "a-hdtv.spc", par=None)
    with open(path + "_cal", "w", encoding="utf-8") as f:
        f.write("other.spc: 9.0   9.0   9.0\n"
                "a-hdtv.spc: 1.5   - 0\n"
                "a-hdtv.spc: 1.5   0.25   0.001\n")
    cal = energy_cal.resolve(parse_file(path))
    assert cal.koeff == (1.5, 0.25, 0.001)
    assert textspec.notes(path) == []


def test_decimal_counts_are_kept_and_results_rounded_half_to_even(tmp_path):
    counts = list(COUNTS)
    counts[0], counts[1] = 1.25, 2.5
    a = _nagel(tmp_path, "a", counts=counts)
    b = _nagel(tmp_path, "b", counts=counts, live="300.001", real="338.2")
    spe = parse_file(a)
    assert spe[9][:3] == ["1.250", "2.500", str(COUNTS[2])]
    assert [n.key for n in textspec.notes(a)] == ["msg.core.textspec.decimals"]
    countlist, _ref, livet, realt = combine_spectra([a, b])
    assert countlist[:3] == [2, 5, 2 * COUNTS[2]]          # 2.5 -> 2, 5.0
    assert format_seconds(livet) == "600.001"
    assert format_seconds(realt) == "676.41"
    countlist, _ref, livet, _realt = subtract_spectra_core([a, b])
    assert livet == "300.000" or seconds(livet) == 300
    # ROI sums of decimal contents: rounded once (1.25 + 2.5 = 3.75 -> 4)
    assert sum_values_by_ranges(["0 1"], spe[9]) == [4]


def test_add_writes_fractional_times(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    a = _nagel(tmp_path, "a", live="22.545", real="25.140")
    b = _nagel(tmp_path, "b", live="300.001", real="338.210")
    countlist, ref, livet, realt = combine_spectra([a, b])
    P.save_output_file("sum.spe", ref, countlist, livet, realt)
    out = parse_file(str(tmp_path / "sum.spe"))
    assert out[2] == "322.546 363.35"
    assert out[9] == [str(2 * c) for c in COUNTS]


def test_names_with_spaces_and_brackets(tmp_path):
    path = _nagel(tmp_path, "Nadel (100 s)", live="120.830", real="121.318")
    assert filetypes.kind_of(path) == filetypes.SPECTRUM
    spe = parse_file(path)
    assert spe[1] == "Nadel (100 s)" and spe[2] == "120.83 121.318"


@pytest.mark.parametrize("body", [
    "! header\n{}\n",
    "// header\n{}\n",
    "{}\n# Live time 1 seconds\n",
])
def test_comment_variants(tmp_path, body):
    data = "\n".join("%d   # ch %d" % (c, i) if i == 3 else str(c)
                      for i, c in enumerate(COUNTS))
    path = tmp_path / "k.txt"
    path.write_text(body.format(data), encoding="utf-8")
    assert filetypes.kind_of(str(path)) == filetypes.SPECTRUM
    assert parse_file(str(path))[9] == [str(c) for c in COUNTS]


# --------------------------------------------------------------------------- #
# what is no spectrum
# --------------------------------------------------------------------------- #
def _write(path, text, mode="w"):
    if mode == "wb":
        with open(str(path), "wb") as f:
            f.write(text)
    else:
        with open(str(path), "w", encoding="utf-8") as f:
            f.write(text)
    return str(path)


def test_false_alarms(tmp_path):
    numbers = "".join("%d\n" % c for c in COUNTS)
    spectrum = _nagel(tmp_path, "1")
    cases = {
        "par file itself": spectrum + "_par",
        "README": _write(tmp_path / "README", "This folder holds\nspectra\n"),
        "README with _par": _write(tmp_path / "notes", "free text\n" * 20),
        "json": _write(tmp_path / "a.json", "{}"),
        "two columns": _write(tmp_path / "eff.txt",
                              "".join("%d %d\n" % (i, c)
                                      for i, c in enumerate(COUNTS))),
        "too short": _write(tmp_path / "coeffs.txt", "1\n0.5\n0\n"),
        "empty": _write(tmp_path / "leer.spc", ""),
        "binary": _write(tmp_path / "bin.asc", b"1\n2\n\0" * 40, "wb"),
        "numbers, no ending, no _par": _write(tmp_path / "zahlen", numbers),
        "csv": _write(tmp_path / "x.csv", numbers),
        "missing": str(tmp_path / "gibtsnicht.spc"),
        "folder": str(tmp_path),
    }
    _write(tmp_path / "notes_par", PAR)
    # a "_par" name is a calibration file even when it holds numbers and
    # has a "_par" of its own
    cases["numbers named _par"] = _write(tmp_path / "x_par", numbers)
    _write(tmp_path / "x_par_par", PAR)
    for what, path in cases.items():
        assert not filetypes.is_text_spectrum(path), what
        assert filetypes.kind_of(path) != filetypes.SPECTRUM or \
            path.endswith(".json"), what
    assert filetypes.kind_of(cases["json"]) == filetypes.CONFIG
    # a .spe stays a .spe: the content is never asked for
    assert filetypes.is_text_spectrum(str(tmp_path / "x.spe")) is False


def test_folder_gives_the_spectra_never_the_par_files(tmp_path):
    for name in ("2", "10", "Nadel (100 s)"):
        _nagel(tmp_path, name)
    _write(tmp_path / "README", "Spektren von 2024\n")
    _write(tmp_path / "zahlen", "".join("%d\n" % c for c in COUNTS))
    found = filetypes.expand_folders([str(tmp_path)], filetypes.SPECTRUM)
    assert [os.path.basename(p) for p in found] == ["10", "2", "Nadel (100 s)"]
    other = filetypes.other_files_in_folders([str(tmp_path)], filetypes.SPECTRUM)
    assert sorted(os.path.basename(p) for p in other) == sorted(
        ["10_par", "2_par", "Nadel (100 s)_par", "README", "zahlen"])
    spectra, configs, rest = filetypes.split_inputs(
        [str(tmp_path / "2"), str(tmp_path / "2_par"), str(tmp_path / "README")])
    assert [os.path.basename(p) for p in spectra] == ["2"]
    assert [os.path.basename(p) for p in rest] == ["2_par", "README"]


def test_drop_takes_the_text_spectrum_not_its_par(tmp_path):
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtWidgets import QApplication
    from plotspe.gui_modern.app import _inputs_from_mime
    QApplication.instance() or QApplication([])
    path = _nagel(tmp_path, "Nadel (100 s)")
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(p) for p in (path, path + "_par")])
    spectra, configs = _inputs_from_mime(mime)
    assert [os.path.normcase(os.path.abspath(p)) for p in spectra] == [
        os.path.normcase(os.path.abspath(path))]
    assert configs == []


def test_dialog_filter_offers_text_spectra():
    flt = filetypes.dialog_filter("win32", kinds=(filetypes.SPECTRUM,),
                                  text_spectra=True)
    assert flt.split(";;") == ["Spectra (*.spe *.sep *.chn)",
                               "Text spectra (*.spc *.txt *.asc)",
                               "All files (*)"]


# --------------------------------------------------------------------------- #
# the processing chain
# --------------------------------------------------------------------------- #
def test_plot_roi_rebin_and_peaks(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = _nagel(tmp_path, "1")
    state = _state(path)
    commands = driver.build_gp_commands(state, "data.dat")
    assert commands
    view = driver.spectrum_view(state)
    assert view["calibrated"] is True
    assert view["koeff"] == (-2.709, 0.252002, 0.0)
    name, spe, countlist, livet, realt = driver.rebin_spectrum(state, 2)
    assert countlist[20] == 150 + 70           # channels 40 and 41
    assert (livet, realt) == (300, 338.21)
    P.save_output_file(name, spe, countlist, livet, realt)
    assert parse_file(str(tmp_path / name))[2] == "300 338.21"
    # nothing beside the spectrum but its _par and the rebinned result
    assert sorted(os.listdir(str(tmp_path))) == sorted(["1", "1_par", name])


def test_batch_evaluation_reads_it(tmp_path):
    from plotspe.core import batch_eval
    path = _nagel(tmp_path, "1")
    data = batch_eval.load_spectrum(path)
    assert data.live_time == 300.0 and data.real_time == pytest.approx(338.21)
    assert data.koeff is not None and data.koeff[1] == pytest.approx(0.252002)


def test_automation_over_a_folder(tmp_path, monkeypatch):
    """"Auto rebin" over a folder: each text spectrum, never its _par."""
    data = tmp_path / "Nagel"
    data.mkdir()
    for name in ("1", "Nadel (100 s)"):
        _nagel(data, name)
    _write(data / "README", "free text\n")
    before = set(os.listdir(str(data)))
    cfg = tmp_path / "run.json"
    cfg.write_text(json.dumps({"config1": [], "config2": [dict(
        DEFAULTS, automation_var="Auto rebin", rebin_factor="2",
        outputname="out")]}), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", str(cfg), str(data)])
    P.main()
    made = sorted(set(os.listdir(str(data))) - before) + sorted(
        set(os.listdir(str(tmp_path))) - {"run.json", "Nagel"})
    assert len(made) == 2, made
    for out in made:
        full = os.path.join(str(data), out)
        if not os.path.exists(full):
            full = os.path.join(str(tmp_path), out)
        spe = parse_file(full)
        assert spe[2] == "300 338.21"
        assert len(spe[9]) == N // 2


def test_automation_says_what_a_text_spectrum_lacks(tmp_path, monkeypatch,
                                                    capsys):
    from plotspe import automation
    path = _nagel(tmp_path, "probe.spc", par=None, live=None, real=None)
    monkeypatch.chdir(tmp_path)
    automation.run_mode(_state(path), "Auto spe-to-csv")
    out = capsys.readouterr().out
    assert "Automation: probe.spc: no energy calibration" in out
    assert "Automation: probe.spc: no live/real time in the file" in out


def test_cli_exports_a_text_spectrum(tmp_path, monkeypatch):
    from plotspe import cli
    path = _nagel(tmp_path, "Nadel (100 s)")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["export", "csv", path]) == cli.EXIT_OK
    assert any(n.endswith(".csv") for n in os.listdir(str(tmp_path)))


# --------------------------------------------------------------------------- #
# HDTV export
# --------------------------------------------------------------------------- #
def _hdtv_txtfile(path):
    """``hdtv.util.TxtFile``: lines without ``#`` comments, stripped,
    empty ones dropped."""
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line:
                out.append(line)
    return out


def _hdtv_cal_from_file(path):
    """HDTV ``CalFromFile`` (``calibration position read``): a line with
    more than one word holds all coefficients (each must be a float — a
    "-" raises), else one coefficient per line."""
    coeffs = []
    for line in _hdtv_txtfile(path):
        words = line.split()
        if len(words) > 1:
            return [float(w) for w in words]
        coeffs.append(float(line))
    return coeffs


def _hdtv_cals_from_list(path):
    """HDTV ``CalsFromList``: ``name: c0 c1 …`` per line; a line that
    does not parse is ignored."""
    cals = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                name, rest = line.split(":", 1)
                cals[name.strip()] = [float(w) for w in rest.split()]
            except ValueError:
                continue
    return cals


def test_hdtv_list_is_keyed_by_the_spectrum_and_cal_is_one_line(tmp_path):
    a = _nagel(tmp_path, "1")
    b = _nagel(tmp_path, "Nadel (100 s)", par="1.5 0.5 0.001 -\nEnergy [keV]\n")
    written = export.export_hdtv_files([a, b])
    assert [os.path.basename(p) for p in written] == [
        "1-hdtv.spc_cal", "1-hdtv.spc", "1-hdtv.cal",
        "Nadel (100 s)-hdtv.spc_cal", "Nadel (100 s)-hdtv.spc",
        "Nadel (100 s)-hdtv.cal"]
    cals = _hdtv_cals_from_list(a + "-hdtv.spc_cal")
    # HDTV names a loaded spectrum os.path.basename(file) and applies only
    # the line of that name
    assert cals == {"1-hdtv.spc": [-2.709, 0.252002, 0.0],
                    "Nadel (100 s)-hdtv.spc": [1.5, 0.5, 0.001]}
    for spectrum, want in ((a, [-2.709, 0.252002, 0.0]), (b, [1.5, 0.5, 0.001])):
        cal = spectrum + "-hdtv.cal"
        with open(cal, encoding="utf-8") as f:
            text = f.read()
        assert text.count("\n") == 1 and ":" not in text and "-hdtv" not in text
        assert _hdtv_cal_from_file(cal) == want
    # the .spc: one number per line, then the times as comments
    assert _hdtv_txtfile(a + "-hdtv.spc") == [str(c) for c in COUNTS]
    with open(a + "-hdtv.spc", encoding="utf-8") as f:
        tail = f.read().splitlines()[-2:]
    assert tail == ["# Real time 338.21 seconds", "# Live time 300 seconds"]


def test_hdtv_names_never_overwrite_and_stay_together(tmp_path):
    a = _nagel(tmp_path, "1")
    _write(a + "-hdtv.cal", "keep\n")
    written = export.export_hdtv_files([a])
    assert [os.path.basename(p) for p in written] == [
        "1-hdtvx.spc_cal", "1-hdtvx.spc", "1-hdtvx.cal"]
    with open(a + "-hdtv.cal", encoding="utf-8") as f:
        assert f.read() == "keep\n"
    assert _hdtv_cals_from_list(a + "-hdtvx.spc_cal") == {
        "1-hdtvx.spc": [-2.709, 0.252002, 0.0]}


@pytest.mark.parametrize("source", ["text", "spe"])
def test_round_trip(tmp_path, source):
    """The exported .spc read back by plotSPE: the same counts, times and
    calibration (from the calibration list beside it)."""
    if source == "text":
        src = _nagel(tmp_path, "test", live="22.545", real="25.140")
    else:
        src = str(tmp_path / "m.spe")
        lines = ["$SPEC_ID:", "m", "$SPEC_REM:", "DET# 1", "$DATE_MEA:",
                 "01/01/2024 00:00:00", "$MEAS_TIM:", "22.545 25.14", "$DATA:",
                 "0 %d" % (N - 1)] + ["%8d" % c for c in COUNTS] + [
                 "$ROI:", "0", "$ENER_FIT:", "-2.709 0.252002",
                 "$MCA_CAL:", "3", "-2.709 0.252002 0 keV"]
        _write(src, "\n".join(lines) + "\n")
    before = parse_file(src)
    spc = export.export_hdtv_files([src])[1]
    assert filetypes.kind_of(spc) == filetypes.SPECTRUM
    after = parse_file(spc)
    assert after[9] == before[9]
    assert after[2] == "22.545 25.14"
    assert energy_cal.resolve(after).koeff == energy_cal.resolve(before).koeff
    assert textspec.notes(spc) == []


def test_read_text_lines_gives_spe_lines(tmp_path):
    path = _nagel(tmp_path, "1")
    lines = read_text_lines(path)
    assert lines[:3] == ["$SPEC_ID:\n", "1\n", "$SPEC_REM:\n"]
    assert "$MEAS_TIM:\n" in lines and "300 338.21\n" in lines
    assert "-2.709000 0.252002 0 keV\n" in lines


def test_seconds_helpers():
    assert seconds("300") == 300 and isinstance(seconds("300"), int)
    assert seconds("300.000") == 300 and isinstance(seconds("300.000"), int)
    assert seconds("22.545") == 22.545
    assert seconds(22.5) == 22.5
    assert format_seconds(300) == "300"
    assert format_seconds(22.545 + 300.001) == "322.546"
    assert format_seconds(45.0) == "45"
    assert format_seconds("12") == "12"
    with pytest.raises(ValueError):
        seconds("x")
