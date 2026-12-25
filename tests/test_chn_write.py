"""Writing ORTEC ``.chn`` from Maestro ``.spe`` (A022).

The fields are checked byte by byte at the offsets of the format
description (``tests/chn_bytes.py`` builds the expected bytes without the
module under test); round trips ``.chn -> .spe -> .chn`` and
``.spe -> .chn -> .spe``; the error cases write nothing and give one clear
report line. All files live in ``tmp_path`` — never in ``spe/``."""
import os
import shutil
import struct
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chn_bytes as cb  # noqa: E402

from plotspe.core import chn  # noqa: E402
from plotspe.core.fsutil import read_text_lines  # noqa: E402
from plotspe.core.spe import parse_file  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")
GOLDEN = os.path.join(HERE, "golden", "auto", "spe2chn")
T = 32 + 4 * 8          # where the trailer starts for 8 channels


def _spe(*, spec_id="probe", rem=("DET# 1", "DETDESC# Ge 1", "AP# test"),
         date="01/01/2024 00:00:00", times="100 110", data="0 7",
         counts=(1, 2, 3, 4, 5, 6, 7, 8), roi=("0",), presets=("None", "0", "0"),
         ener_fit="0.0 1.0", mca_cal=("3", "0.0 1.0 0.0 keV"),
         shape_cal=("3", "1.0 0.0 0.0"), extra=()):
    """The lines of a .spe in Maestro's layout; ``None`` leaves a block out."""
    lines = []

    def block(name, body):
        if body is not None:
            lines.append("$%s:" % name)
            lines.extend([body] if isinstance(body, str) else list(body))
    block("SPEC_ID", spec_id)
    block("SPEC_REM", rem)
    block("DATE_MEA", date)
    block("MEAS_TIM", times)
    if data is not None:
        block("DATA", [data] + ["%8s" % c for c in counts])
    block("ROI", roi)
    block("PRESETS", presets)
    block("ENER_FIT", ener_fit)
    block("MCA_CAL", mca_cal)
    block("SHAPE_CAL", shape_cal)
    lines.extend(extra)
    return [line + "\n" for line in lines]


def _bytes(**kwargs):
    data, _notes = chn.spe_to_chn_bytes(_spe(**kwargs), "probe.spe")
    return data


def _write(path, lines):
    with open(str(path), "w", encoding="utf-8", newline="") as f:
        f.writelines(lines)
    return str(path)


def _read(path):
    with open(str(path), "rb") as f:
        return f.read()


# =========================================================================== #
# header, field by field
# =========================================================================== #
def test_header_layout_and_counts():
    data = _bytes(counts=(0, 1, 70000, 4294967295, 5, 6, 7, 8))
    assert len(data) == 32 + 4 * 8 + 512
    assert struct.unpack_from("<hhh", data, 0) == (-1, 1, 1)
    assert struct.unpack_from("<HH", data, 28) == (0, 8)
    assert struct.unpack_from("<8I", data, 32) == (0, 1, 70000, 4294967295, 5, 6, 7, 8)


@pytest.mark.parametrize("times, live, real", [
    ("100 110", 5000, 5500),            # whole seconds: 50 ticks each
    ("1.234 2.5", 62, 125),             # 61.7 -> 62 (rounded), 125 exact
    ("0 0", 0, 0),
    ("79205 79205", 3960250, 3960250),
])
def test_times_become_20_ms_ticks(times, live, real):
    data = _bytes(times=times)
    assert struct.unpack_from("<I", data, 8)[0] == real     # real time first
    assert struct.unpack_from("<I", data, 12)[0] == live


def test_rounded_times_are_noted():
    _data, notes = chn.spe_to_chn_bytes(_spe(times="1.234 2.5"))
    assert "live time rounded to 20 ms" in notes
    assert not any("real time" in n for n in notes)


@pytest.mark.parametrize("date, seconds, field, hhmm, back", [
    ("02/15/2024 13:45:07", b"07", b"15Feb241", b"1345", datetime(2024, 2, 15, 13, 45, 7)),
    ("11/25/2019 11:12:34", b"34", b"25Nov191", b"1112", datetime(2019, 11, 25, 11, 12, 34)),
    ("12/31/1999 23:59:59", b"59", b"31Dec990", b"2359", datetime(1999, 12, 31, 23, 59, 59)),
    ("01/01/2000 00:00", b"00", b"01Jan001", b"0000", datetime(2000, 1, 1)),
    ("07/04/1985", b"00", b"04Jul850", b"0000", datetime(1985, 7, 4)),
])
def test_start_date_time_and_century_mark(date, seconds, field, hhmm, back):
    """DDMmmYY + '1' for the 2000s, '0' for the 1900s (Maestro's spelling
    of the month, as in the real files: ``25Nov191``)."""
    data = _bytes(date=date)
    assert data[6:8] == seconds
    assert data[16:24] == field
    assert data[24:28] == hhmm
    assert chn.parse_chn_bytes(data).start == back


@pytest.mark.parametrize("date", [None, "", "gestern", "13/45/2024 00:00:00",
                                  "01/01/1890 00:00:00"])
def test_missing_or_unusable_date_gives_blanks_and_a_note(date):
    data, notes = chn.spe_to_chn_bytes(_spe(date=date))
    assert data[6:8] == b"  " and data[16:28] == b" " * 12
    assert chn.parse_chn_bytes(data).start is None
    assert any("start date" in n for n in notes)


def test_channel_offset_from_the_first_data_channel():
    data = _bytes(data="100 107")
    assert struct.unpack_from("<HH", data, 28) == (100, 8)
    assert chn.parse_chn_bytes(data).channel_offset == 100


def test_detector_number_from_det():
    assert struct.unpack_from("<h", _bytes(rem=("DET# 3",)), 2)[0] == 3
    assert struct.unpack_from("<h", _bytes(rem=None), 2)[0] == chn.DEFAULT_DETECTOR


# =========================================================================== #
# trailer
# =========================================================================== #
def _energy(data, n=8):
    return struct.unpack_from("<fff", data, 32 + 4 * n + 4)


def test_trailer_id_is_minus_102_and_reserved_bytes_are_zero():
    data = _bytes()
    assert struct.unpack_from("<hh", data, T) == (-102, 0)
    trailer = data[T:]
    assert trailer[28:256] == b"\0" * 228
    assert trailer[384:512] == b"\0" * 128


def test_quadratic_calibration_keeps_the_trailer_id_minus_102():
    data = _bytes(mca_cal=("3", "-5.151109E-001 4.782269E-001 -8.190270E-009"))
    assert struct.unpack_from("<h", data, T)[0] == -102
    assert _energy(data) == struct.unpack(
        "<fff", struct.pack("<fff", -0.5151109, 0.4782269, -8.19027e-9))
    # the reader takes the quadratic term only from a -102 trailer
    assert chn.parse_chn_bytes(data).energy_calibration[2] == pytest.approx(-8.19027e-9)


@pytest.mark.parametrize("kwargs", [
    dict(mca_cal=("2", "1.5 0.25 keV")),                 # MCA_CAL with 2 terms
    dict(mca_cal=None, ener_fit="1.5 0.25"),             # only ENER_FIT
    dict(mca_cal=("3", "kaputt"), ener_fit="1.5 0.25"),  # unreadable MCA_CAL
])
def test_linear_calibration(kwargs):
    data = _bytes(**kwargs)
    assert struct.unpack_from("<h", data, T)[0] == -102
    assert _energy(data) == (1.5, 0.25, 0.0)


def test_no_calibration_is_zero_and_noted():
    data, notes = chn.spe_to_chn_bytes(_spe(mca_cal=None, ener_fit=None))
    assert _energy(data) == (0.0, 0.0, 0.0)
    assert "no energy calibration" in notes
    assert chn.parse_chn_bytes(data).energy_calibration is None


def test_other_energy_unit_is_noted():
    _data, notes = chn.spe_to_chn_bytes(_spe(mca_cal=("3", "0 0.001 0 MeV")))
    assert any("MeV" in n for n in notes)


def test_shape_calibration_or_zero():
    data = _bytes(shape_cal=("3", "2.5 0.125 -0.5"))
    assert struct.unpack_from("<fff", data, T + 16) == (2.5, 0.125, -0.5)
    assert struct.unpack_from("<fff", _bytes(shape_cal=None), T + 16) == (0.0, 0.0, 0.0)


def test_descriptions_cp1252_length_byte_and_63_characters():
    data = _bytes(spec_id="Probe € 5", rem=("DET# 1", "DETDESC# Ge – Zähler"))
    trailer = data[T:]
    assert trailer[256] == len("Ge – Zähler")
    assert trailer[257:257 + trailer[256]] == "Ge – Zähler".encode("cp1252")
    assert trailer[320] == 9
    assert trailer[321:330] == b"Probe \x80 5"
    assert trailer[330:384] == b"\0" * 54
    spec = chn.parse_chn_bytes(data)
    assert spec.sample_description == "Probe € 5"
    assert spec.detector_description == "Ge – Zähler"


def test_long_and_unwritable_descriptions_are_cut_and_noted():
    long_id = "x" * 70
    data, notes = chn.spe_to_chn_bytes(_spe(spec_id=long_id,
                                            rem=("DETDESC# Ω-Detektor",)))
    trailer = data[T:]
    assert trailer[320] == 63 and trailer[321:384] == b"x" * 63
    assert trailer[257:257 + trailer[256]] == b"?-Detektor"
    assert any("sample description" in n and "63" in n for n in notes)
    assert any("detector description" in n and "'?'" in n for n in notes)


def test_losses_are_named_once_per_file():
    _data, notes = chn.spe_to_chn_bytes(_spe(
        roi=("2", "2 4", "5 6"), presets=("Live Time", "100", "0"),
        rem=("DET# 1", "DETDESC# Ge", "AP# Maestro", "Bemerkung"),
        extra=["$EXTRA_INFO:", "something"]))
    assert notes[0] == ("not stored in a .chn: 2 ROIs, presets (Live Time), "
                        "1 further $SPEC_REM line, $EXTRA_INFO")
    _data, plain = chn.spe_to_chn_bytes(_spe())
    assert plain == []


# =========================================================================== #
# round trips
# =========================================================================== #
def _maestro_chn():
    """A .chn as Maestro writes it (month 'Nov', descriptions, quadratic
    calibration, shape) — reserved bytes 0."""
    return cb.chn_bytes(
        [0, 3, 17, 4294967295, 12, 0, 1, 99],
        detector=2, segment=1, seconds=b"34", real_ticks=79205 * 50,
        live_ticks=79200 * 50, date=b"25Nov191", time=b"1112",
        trailer_kwargs=dict(
            trailer_id=-102, energy=(0.5642180442810059, 0.5080995559692383,
                                     -2.5e-07),
            shape=(2.8978660106658936, 0.0, 0.0),
            detector_desc="BJÖRN-PC Model 928".encode("cp1252"),
            sample_desc="Rückstellprobe".encode("cp1252")))


def test_round_trip_chn_spe_chn_is_byte_equal():
    original = _maestro_chn()
    lines = chn.chn_to_spe_lines(chn.parse_chn_bytes(original, "x.chn"))
    again, notes = chn.spe_to_chn_bytes(lines, "x.spe")
    assert again == original
    assert notes == []


def test_round_trip_of_the_mini_fixture_differs_only_in_the_month_case():
    """tests/fixtures/mini.chn spells the month 'JAN' (format manual);
    plotSPE writes Maestro's 'Jan' — the only difference."""
    original = _read(os.path.join(FIXTURES, "mini.chn"))
    lines = chn.chn_to_spe_lines(chn.parse_chn_bytes(original, "mini.chn"))
    again, _notes = chn.spe_to_chn_bytes(lines)
    assert again[:19] + again[21:] == original[:19] + original[21:]
    assert (original[19:21], again[19:21]) == (b"AN", b"an")


def test_round_trip_through_files(tmp_path):
    src = tmp_path / "probe.chn"
    src.write_bytes(_maestro_chn())
    spe = chn.convert_chn_to_spe(str(src))
    os.remove(str(src))
    written = chn.convert_spe_to_chn(spe)
    assert written == str(src)
    assert _read(written) == _maestro_chn()


def test_round_trip_spe_chn_spe_keeps_the_measurement():
    """Everything a .chn holds comes back; ROIs and presets are the
    documented losses (named in the notes)."""
    path = os.path.join(FIXTURES, "mini.spe")
    before = parse_file(path)
    data, notes = chn.spe_to_chn_bytes(read_text_lines(path), path)
    assert notes == ["not stored in a .chn: 2 ROIs, presets (Live Time)"]
    lines = [l + "\n" for l in chn.chn_to_spe_lines(chn.parse_chn_bytes(data, path))]
    after = parse_file(path, lines)
    assert after[9] == before[9]                        # counts
    assert after[2] == before[2]                        # live real
    assert after[3] == before[3]                        # $DATA
    def nums(text, n=3):
        return [float(v) for v in text.split()[:n]]
    assert nums(after[6], 2) == nums(before[6], 2)      # ENER_FIT
    assert nums(after[7][1]) == nums(before[7][1])      # MCA_CAL
    assert nums(after[8][1]) == nums(before[8][1])      # SHAPE_CAL
    assert lines[lines.index("$DATE_MEA:\n") + 1] == "01/01/2024 00:00:00\n"
    assert lines[1] == "mini\n" and lines[3] == "DET# 1\n"


@pytest.mark.parametrize("name", ["mini2", "mini3"])
def test_written_chn_matches_the_golden(name):
    """The goldens of "Auto spe-to-chn" (tools/regression/auto_goldens.py,
    checked by hand: offsets as in the format description)."""
    path = os.path.join(FIXTURES, name + ".spe")
    data, _notes = chn.spe_to_chn_bytes(read_text_lines(path), path)
    assert data == _read(os.path.join(GOLDEN, name + ".chn"))


# =========================================================================== #
# errors: no file, one clear line
# =========================================================================== #
@pytest.mark.parametrize("kwargs, says", [
    (dict(counts=(1, 2, -3, 4, 5, 6, 7, 8)), "channel 2: negative count -3"),
    (dict(counts=(1, 2, 3, 4.5, 5, 6, 7, 8)), "channel 3: 4.5 is no whole number"),
    (dict(counts=(1, 2, 3, 4, 5, 6, 7, "x")), "channel 7: 'x' is no number"),
    (dict(counts=(1, 2, 3, 4, 5, 6, 7, 2 ** 32)), "at most 4294967295"),
    (dict(counts=(1, 2, 3)), "$DATA announces 8 channels, the file holds 3"),
    (dict(data=None), "no $DATA block"),
    (dict(data="null sieben"), "does not give the first and last channel"),
    (dict(times=None), "no live and real time"),
    (dict(times="-5 10"), "live time -5.0 s cannot be stored"),
])
def test_bad_spe_writes_nothing_and_says_why(tmp_path, kwargs, says):
    bad = _write(tmp_path / "bad.spe", _spe(**kwargs))
    report = chn.convert_spe_files([bad])
    assert report.written == [] and report.skipped == []
    ((path, why),) = report.failed
    assert path == bad and says in why and "bad.spe" in why
    assert os.listdir(str(tmp_path)) == ["bad.spe"]
    with pytest.raises(chn.SpeError):
        chn.convert_spe_to_chn(bad)
    assert os.listdir(str(tmp_path)) == ["bad.spe"]


def test_whole_numbers_written_as_floats_are_counts(tmp_path):
    ok = _write(tmp_path / "ok.spe", _spe(counts=("1.0", "2", "3e0", 4, 5, 6, 7, 8)))
    report = chn.convert_spe_files([ok])
    assert len(report.written) == 1
    assert chn.read_chn(str(tmp_path / "ok.chn")).counts[:3] == (1, 2, 3)


def test_existing_target_with_another_measurement_is_kept(tmp_path):
    spe = _write(tmp_path / "a.spe", _spe())
    other = tmp_path / "a.Chn"          # Maestro's spelling of the extension
    other.write_bytes(cb.chn_bytes([9] * 8, real_ticks=5500, live_ticks=5000))
    before = _read(other)
    report = chn.convert_spe_files([spe])
    assert report.written == [] and report.skipped == []
    assert report.failed == [(spe, "a.Chn already exists and holds another "
                                   "measurement — not overwritten")]
    assert _read(other) == before
    assert sorted(os.listdir(str(tmp_path))) == ["a.Chn", "a.spe"]
    with pytest.raises(FileExistsError):
        chn.convert_spe_to_chn(spe)
    assert _read(other) == before


def test_existing_target_with_the_same_measurement_is_skipped(tmp_path):
    spe = _write(tmp_path / "a.spe", _spe())
    first = chn.convert_spe_files([spe])
    assert [w[1] for w in first.written] == [str(tmp_path / "a.chn")]
    written = _read(tmp_path / "a.chn")
    again = chn.convert_spe_files([spe])
    assert again.written == [] and again.failed == []
    assert again.skipped == [(spe, "a.chn already exists (same measurement)")]
    assert _read(tmp_path / "a.chn") == written


def test_overwrite_and_own_target(tmp_path):
    spe = _write(tmp_path / "a.spe", _spe())
    (tmp_path / "a.chn").write_bytes(b"alt")
    assert chn.convert_spe_to_chn(spe, overwrite=True) == str(tmp_path / "a.chn")
    assert _read(tmp_path / "a.chn") == _bytes()
    target = str(tmp_path / "sub_b.chn")
    assert chn.convert_spe_to_chn(spe, target) == target
    with pytest.raises(FileExistsError):
        chn.convert_spe_to_chn(spe, target)


def test_report_of_a_mixed_batch(tmp_path):
    good = _write(tmp_path / "gut.SPE", _spe(roi=("1", "2 3")))
    bad = _write(tmp_path / "neg.spe", _spe(counts=(1, -1, 1, 1, 1, 1, 1, 1)))
    shutil.copyfile(os.path.join(FIXTURES, "mini.chn"), str(tmp_path / "m.chn"))
    report = chn.convert_spe_files([good, bad, str(tmp_path / "m.chn"),
                                    str(tmp_path / "fehlt.spe")])
    assert [w[:2] for w in report.written] == [(good, str(tmp_path / "gut.chn"))]
    assert report.skipped == [(str(tmp_path / "m.chn"), "not a .spe file")]
    assert [p for p, _ in report.failed] == [bad, str(tmp_path / "fehlt.spe")]
    text = report.summary()
    assert text.startswith("Converted: 1   Skipped: 1   Errors: 2")
    assert "gut.SPE -> gut.chn (not stored in a .chn: 1 ROI)" in text
    assert "neg.spe: neg.spe: channel 1: negative count -1" in text
    assert not os.path.exists(str(tmp_path / "neg.chn"))
