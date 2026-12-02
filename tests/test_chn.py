"""ORTEC ``.chn``: reading, ``.spe`` lines, conversion (A003).

The ``.chn`` bytes come from ``tests/chn_bytes.py``, which packs every field
on its own from the format description — independent of the reader under
test. Checked against the format description only, not against a real file
from an ORTEC instrument (none is available)."""
import os
import struct
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chn_bytes as cb  # noqa: E402

from plotspe.core import chn  # noqa: E402
from plotspe.core.chn import ChnError, read_chn  # noqa: E402
from plotspe.core.spe import parse_file  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
MINI_CHN = os.path.join(FIXTURES, "mini.chn")
MINI_SPE = os.path.join(FIXTURES, "mini.spe")


def _write(folder, name, data):
    path = os.path.join(str(folder), name)
    with open(path, "wb") as f:
        f.write(data)
    return path


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


# =========================================================================== #
# the committed fixture
# =========================================================================== #
def test_fixture_is_the_one_the_helper_builds():
    """tests/fixtures/mini.chn is reproducible: ``python tests/chn_bytes.py``."""
    assert _bytes(MINI_CHN) == cb.mini_chn_bytes()


def test_mini_chn_reads_like_mini_spe():
    spec = read_chn(MINI_CHN)
    assert spec.counts == (1, 2, 3, 4, 5, 6, 7, 8)
    assert spec.live_time == pytest.approx(100.0)
    assert spec.real_time == pytest.approx(110.0)
    assert spec.start == datetime(2024, 1, 1, 0, 0, 0)
    assert spec.energy_calibration == (0.0, 1.0, 0.0)
    assert spec.shape_calibration == (1.0, 0.0, 0.0)
    assert spec.detector == 1 and spec.segment == 1
    assert spec.channel_offset == 0
    assert spec.trailer_id == -102
    assert spec.sample_description == "mini"
    assert spec.detector_description == ""


# =========================================================================== #
# header fields
# =========================================================================== #
def test_little_endian_everywhere(tmp_path):
    """Values whose bytes differ in every position: a big-endian (or mixed)
    reading gives other numbers."""
    data = cb.chn_bytes([0x01020304, 7], detector=0x0102, segment=0x0203,
                        real_ticks=0x00010002, live_ticks=0x00000102,
                        channel_offset=0x0100,
                        trailer_kwargs=dict(energy=(1.5, 0.25, 0.0)))
    spec = read_chn(_write(tmp_path, "le.chn", data))
    assert spec.counts == (0x01020304, 7)
    assert spec.detector == 0x0102 and spec.segment == 0x0203
    assert spec.real_time == pytest.approx(0x00010002 * 0.02)
    assert spec.live_time == pytest.approx(0x00000102 * 0.02)
    assert spec.channel_offset == 0x0100
    assert spec.energy_calibration == (1.5, 0.25, 0.0)


def test_times_are_20_ms_ticks_with_fractions_kept(tmp_path):
    data = cb.chn_bytes([1], real_ticks=5501, live_ticks=1)
    spec = read_chn(_write(tmp_path, "t.chn", data))
    assert spec.real_time == pytest.approx(110.02)
    assert spec.live_time == pytest.approx(0.02)


@pytest.mark.parametrize("date, century_year", [
    (b"15MAR241", 2024),   # '1' = 2000s
    (b"15MAR240", 1924),   # anything else = 1900s
    (b"15MAR99 ", 1999),
    (b"15mar991", 2099),   # month in any case
    # other programs (PeakEasy …) leave a blank or \0: decided by the year
    (b"15MAR24\0", 2024),
    (b"15MAR24 ", 2024),
    (b"15MAR69\0", 2069),
    (b"15MAR70\0", 1970),
    (b"15MAR99\0", 1999),
    (b"15MAR700", 1970),   # '0' stays 1900s
    (b"15MAR691", 2069),   # '1' stays 2000s
])
def test_start_date_and_century(tmp_path, date, century_year):
    data = cb.chn_bytes([1], date=date, time=b"1342", seconds=b"07")
    spec = read_chn(_write(tmp_path, "d.chn", data))
    assert spec.start == datetime(century_year, 3, 15, 13, 42, 7)


@pytest.mark.parametrize("date, time, seconds", [
    (b"\0" * 8, b"\0" * 4, b"\0\0"),   # unknown (zeros)
    (b"00000000", b"0000", b"00"),
    (b"31FEB241", b"1200", b"00"),     # no such day
    (b"01XYZ241", b"1200", b"00"),     # no such month
    (b"01JAN241", b"2561", b"00"),     # no such time
    (b"        ", b"    ", b"  "),
])
def test_unreadable_start_date_is_none(tmp_path, date, time, seconds):
    data = cb.chn_bytes([1, 2], date=date, time=time, seconds=seconds)
    spec = read_chn(_write(tmp_path, "d.chn", data))
    assert spec.start is None
    assert spec.counts == (1, 2)


# =========================================================================== #
# trailer
# =========================================================================== #
def test_trailer_102_has_a_quadratic_term(tmp_path):
    data = cb.chn_bytes([1], trailer_kwargs=dict(
        trailer_id=-102, energy=(-1.25, 0.5, 0.001), shape=(1.0, 0.03, 0.0),
        detector_desc=b"HPGe 40%", sample_desc=b"Probe 7"))
    spec = read_chn(_write(tmp_path, "c.chn", data))
    assert spec.trailer_id == -102
    k0, k1, k2 = spec.energy_calibration
    assert (k0, k1) == (-1.25, 0.5)
    assert k2 == pytest.approx(0.001)
    assert spec.shape_calibration == pytest.approx((1.0, 0.03, 0.0))
    assert spec.detector_description == "HPGe 40%"
    assert spec.sample_description == "Probe 7"


def test_trailer_101_is_linear(tmp_path):
    """-101: the third energy word is no coefficient — ignored."""
    data = cb.chn_bytes([1], trailer_kwargs=dict(
        trailer_id=-101, energy=(2.0, 0.75, 123.0)))
    spec = read_chn(_write(tmp_path, "c.chn", data))
    assert spec.trailer_id == -101
    assert spec.energy_calibration == (2.0, 0.75, 0.0)


def test_without_trailer_the_file_is_uncalibrated(tmp_path):
    spec = read_chn(_write(tmp_path, "n.chn",
                           cb.chn_bytes([4, 5, 6], with_trailer=False)))
    assert spec.counts == (4, 5, 6)
    assert spec.trailer_id is None
    assert spec.energy_calibration is None and spec.shape_calibration is None
    assert spec.detector_description == spec.sample_description == ""
    lines = chn.chn_to_spe_lines(spec)
    assert lines[lines.index("$MCA_CAL:") + 2] == "0 1 0 keV"
    assert lines[lines.index("$ENER_FIT:") + 1] == "0 1"


@pytest.mark.parametrize("keep, energy, shape", [
    (2, None, None),          # only the id
    (10, None, None),         # energy cut in the middle
    (16, True, None),         # energy complete, shape missing
    (28, True, True),         # both complete, descriptions missing
    (300, True, True),
])
def test_cut_short_trailer_is_no_error(tmp_path, keep, energy, shape):
    full = cb.chn_bytes([1, 2], trailer_kwargs=dict(
        energy=(1.0, 2.0, 0.0), shape=(3.0, 4.0, 0.0), sample_desc=b"S"))
    data = full[:32 + 8 + keep]
    spec = read_chn(_write(tmp_path, "c.chn", data))
    assert spec.counts == (1, 2)
    assert (spec.energy_calibration == (1.0, 2.0, 0.0)) is bool(energy)
    assert (spec.shape_calibration == (3.0, 4.0, 0.0)) is bool(shape)
    assert spec.sample_description == ""


def test_unknown_trailer_id_counts_as_no_trailer(tmp_path):
    data = cb.chn_bytes([1], trailer_kwargs=dict(trailer_id=-7))
    spec = read_chn(_write(tmp_path, "c.chn", data))
    assert spec.trailer_id is None and spec.energy_calibration is None


def test_slope_zero_is_no_calibration(tmp_path):
    data = cb.chn_bytes([1], trailer_kwargs=dict(energy=(0.0, 0.0, 0.0)))
    assert read_chn(_write(tmp_path, "c.chn", data)).energy_calibration is None


def test_description_length_is_capped_at_63(tmp_path):
    data = bytearray(cb.chn_bytes([1], trailer_kwargs=dict(
        sample_desc=b"A" * 63)))
    data[32 + 4 + 320] = 200          # nonsense length byte
    spec = read_chn(_write(tmp_path, "c.chn", bytes(data)))
    assert spec.sample_description == "A" * 63


# =========================================================================== #
# errors
# =========================================================================== #
def test_wrong_file_id(tmp_path):
    path = _write(tmp_path, "w.chn", cb.chn_bytes([1], file_id=-2))
    with pytest.raises(ChnError, match=r"w\.chn is no ORTEC \.chn file \(file id -2"):
        read_chn(path)


def test_shorter_than_the_header(tmp_path):
    path = _write(tmp_path, "s.chn", b"\xff\xff\x01")
    with pytest.raises(ChnError, match="only 3 bytes"):
        read_chn(path)


def test_cut_short_data(tmp_path):
    data = cb.chn_bytes([1, 2, 3, 4], with_trailer=False)[:-3]
    path = _write(tmp_path, "cut.chn", data)
    with pytest.raises(ChnError, match="cut short: the header announces 4 channels"):
        read_chn(path)


def test_foreign_file_with_chn_extension(tmp_path):
    path = _write(tmp_path, "foreign.CHN", b"%PDF-1.4 this is no spectrum at all" * 4)
    with pytest.raises(ChnError, match="no ORTEC .chn file"):
        read_chn(path)


@pytest.mark.parametrize("data", [
    cb.chn_bytes([]),                          # header + trailer only
    cb.chn_bytes([], with_trailer=False),      # header only
    cb.chn_bytes([]) [:-100],                  # header + part of a trailer
])
def test_zero_channels_and_nothing_to_derive_them_from(tmp_path, data):
    path = _write(tmp_path, "zero.chn", data)
    with pytest.raises(ChnError, match="zero.chn contains no channels"):
        read_chn(path)


def test_zero_in_the_header_takes_the_channel_count_from_the_file_size(tmp_path):
    """Some writers leave N empty (as SpecUtils notes): the channels are
    what lies between header and 512-byte trailer."""
    full = cb.chn_bytes([7, 8, 9, 10], trailer_kwargs=dict(energy=(1.0, 2.0, 0.0)))
    data = bytearray(full)
    data[30:32] = b"\0\0"                     # N = 0 in the header
    spec = read_chn(_write(tmp_path, "n0.chn", bytes(data)))
    assert spec.counts == (7, 8, 9, 10)
    assert spec.energy_calibration == (1.0, 2.0, 0.0)
    assert spec.trailer_id == -102


def test_at_most_one_byte_more_than_the_largest_chn_is_read(tmp_path, monkeypatch):
    """A big foreign file renamed to .chn is not read whole."""
    path = _write(tmp_path, "gross.chn", b"\x00\x01" * 400000)   # 800 kB
    sizes = []
    real_open = open

    class _Counting:
        def __init__(self, f):
            self._f = f

        def read(self, *size):
            sizes.append(size)
            return self._f.read(*size)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._f.close()

    monkeypatch.setattr(chn, "open", lambda p, m: _Counting(real_open(p, m)),
                        raising=False)
    with pytest.raises(ChnError, match="no ORTEC .chn file"):
        read_chn(path)
    assert sizes == [(32 + 4 * 65535 + 512 + 1,)]
    # a valid header in front of a huge file: the data are read all the same
    _write(tmp_path, "gross.chn", cb.chn_bytes([1, 2]) + b"\0" * 400000)
    assert read_chn(path).counts == (1, 2)
    # N = 0 and larger than any .chn can be: nothing to derive
    data = bytearray(cb.chn_bytes([1, 2]) + b"\0" * 400000)
    data[30:32] = b"\0\0"
    _write(tmp_path, "gross.chn", bytes(data))
    with pytest.raises(ChnError, match="contains no channels"):
        read_chn(path)


def test_a_channel_offset_is_read_but_not_written(tmp_path):
    """Festlegung 9: ``$DATA`` is always ``0 N-1`` —
    parse_file reads the second number as the channel count - 1."""
    path = _write(tmp_path, "off.chn", cb.chn_bytes([4, 5, 6], channel_offset=1000))
    spec = read_chn(path)
    assert spec.channel_offset == 1000
    lines = chn.chn_to_spe_lines(spec)
    assert lines[lines.index("$DATA:") + 1] == "0 2"
    assert parse_file(path)[9] == ["4", "5", "6"]
    assert chn.offset_note(path) == (
        "off.chn: channel offset 1000 in the file — not applied, channel 0 is "
        "the first stored channel")
    assert chn.offset_note(MINI_CHN) is None
    assert chn.offset_note(MINI_SPE) is None
    assert chn.offset_note(str(tmp_path / "fehlt.chn")) is None


@pytest.mark.parametrize("sample, spec_id", [
    (b"$DATA: 0 7", "_$DATA: 0 7"),            # would start a block
    (b"Probe\r\n$MEAS_TIM:\r\n1 1", "Probe  $MEAS_TIM:  1 1"),
    (b"\tTab\x7fund\x0bmehr ", "Tab und mehr"),
])
def test_descriptions_never_break_the_header_layout(tmp_path, sample, spec_id):
    """Control characters become blanks, a leading $ is defused — the
    written .spe keeps the fixed layout (metadata reads fixed lines)."""
    data = cb.chn_bytes(list(range(1, 9)), live_ticks=5000, real_ticks=5500,
                        trailer_kwargs=dict(sample_desc=sample,
                                            detector_desc=b"HPGe\r\nzwei"))
    src = _write(tmp_path, "d.chn", data)
    lines = chn.chn_to_spe_lines(read_chn(src))
    assert lines[1] == spec_id
    assert lines[4] == "DETDESC# HPGe  zwei"
    for path in (src, chn.convert_chn_to_spe(src)):
        parsed = parse_file(path)
        assert parsed is not None, path
        assert parsed[9] == [str(c) for c in range(1, 9)]
        assert parsed[10][7] == "01/01/2024 00:00:00"
        assert parsed[10][9] == "100 110"


def test_a_file_name_starting_with_dollar(tmp_path):
    src = _write(tmp_path, "$DATA.chn", cb.chn_bytes([3, 4], with_trailer=False))
    assert chn.chn_to_spe_lines(read_chn(src))[1] == "_$DATA"
    assert parse_file(src)[9] == ["3", "4"]


# =========================================================================== #
# .spe lines
# =========================================================================== #
def test_spe_lines_layout():
    lines = chn.chn_to_spe_lines(read_chn(MINI_CHN))
    assert lines[:12] == [
        "$SPEC_ID:", "mini",
        "$SPEC_REM:", "DET# 1", "DETDESC#", "AP# plotSPE chn import",
        "$DATE_MEA:", "01/01/2024 00:00:00",
        "$MEAS_TIM:", "100 110",
        "$DATA:", "0 7",
    ]
    assert lines[12:20] == ["%8d" % c for c in range(1, 9)]
    assert lines[20:] == [
        "$ROI:", "0",
        "$PRESETS:", "None", "0", "0",
        "$ENER_FIT:", "0 1",
        "$MCA_CAL:", "3", "0 1 0 keV",
        "$SHAPE_CAL:", "3", "1 0 0",
    ]


def test_exactly_three_spec_rem_lines_put_date_and_times_where_metadata_reads():
    """driver.metadata reads parsed[10][7] (date) and parsed[10][9] (times)."""
    spec = read_chn(MINI_CHN)
    head = chn.chn_to_spe_lines(spec)[:10]
    rem = head[head.index("$SPEC_REM:") + 1:head.index("$DATE_MEA:")]
    assert len(rem) == 3
    assert head[7] == "01/01/2024 00:00:00"
    assert head[9] == "100 110"


def test_spec_id_falls_back_to_the_file_name(tmp_path):
    path = _write(tmp_path, "Probe 12.Chn", cb.chn_bytes([1], with_trailer=False))
    assert chn.chn_to_spe_lines(read_chn(path))[1] == "Probe 12"


@pytest.mark.parametrize("seconds, whole", [
    (0.0, 0), (0.02, 1), (0.49, 1), (0.5, 1), (1.49, 1), (1.5, 2),
    (12.5, 13), (99.98, 100), (110.02, 110),
])
def test_whole_seconds(seconds, whole):
    assert chn.whole_seconds(seconds) == whole


def test_meas_tim_rounds_and_a_positive_time_never_becomes_zero(tmp_path):
    data = cb.chn_bytes([1], live_ticks=1, real_ticks=625)   # 0.02 s, 12.5 s
    lines = chn.chn_to_spe_lines(read_chn(_write(tmp_path, "t.chn", data)))
    assert lines[lines.index("$MEAS_TIM:") + 1] == "1 13"


def test_calibration_numbers_are_short_and_exact():
    spec = chn.ChnSpectrum(
        path="x.chn", detector=2, segment=1, start=None, real_time=1.0,
        live_time=1.0, channel_offset=0, counts=(1,),
        energy_calibration=struct.unpack("<fff", struct.pack("<fff", 0.3, -1.5e-5, 0.0)),
        shape_calibration=None, detector_description="", sample_description="",
        trailer_id=-102)
    lines = chn.chn_to_spe_lines(spec)
    assert lines[lines.index("$MCA_CAL:") + 2] == "0.3 -1.5e-05 0 keV"
    assert lines[lines.index("$DATE_MEA:") + 1] == ""


# =========================================================================== #
# convert_chn_to_spe
# =========================================================================== #
def test_convert_writes_the_spe_next_to_the_chn_and_reads_back(tmp_path):
    src = _write(tmp_path, "Messung ä.CHN", cb.mini_chn_bytes())
    out = chn.convert_chn_to_spe(src)
    assert out == os.path.join(str(tmp_path), "Messung ä.spe")
    back = parse_file(out)
    ref = parse_file(MINI_SPE)
    assert back[2] == ref[2] == "100 110"
    assert back[3] == ref[3] == "0 7"
    assert back[9] == ref[9]
    assert [float(v) for v in back[7][1].split()[:3]] == \
        [float(v) for v in ref[7][1].split()[:3]]
    assert back[10][7] == "01/01/2024 00:00:00"
    assert back[10][9] == "100 110"


def test_convert_never_overwrites_without_overwrite(tmp_path):
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())
    existing = _write(tmp_path, "a.spe", b"meins")
    out = chn.convert_chn_to_spe(src)
    assert out == os.path.join(str(tmp_path), "ax.spe")
    assert _bytes(existing) == b"meins"
    assert parse_file(out)[9] == [str(c) for c in range(1, 9)]
    # with overwrite the named file is replaced
    assert chn.convert_chn_to_spe(src, existing, overwrite=True) == existing
    assert parse_file(existing)[9] == [str(c) for c in range(1, 9)]


def test_convert_to_an_explicit_target(tmp_path):
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())
    target = os.path.join(str(tmp_path), "unter ordner", "b.spe")
    os.makedirs(os.path.dirname(target))
    assert chn.convert_chn_to_spe(src, target) == target
    assert os.path.isfile(target)


def test_convert_of_a_broken_chn_writes_nothing(tmp_path):
    src = _write(tmp_path, "kaputt.chn", b"\x00" * 40)
    with pytest.raises(ChnError):
        chn.convert_chn_to_spe(src)
    assert os.listdir(str(tmp_path)) == ["kaputt.chn"]


def test_a_failed_write_leaves_no_half_file(tmp_path, monkeypatch):
    """A disk that fills up while writing: the half file is removed again
    (an export would otherwise use the broken .spe from then on)."""
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())
    real_open = open

    class _Failing:
        def __init__(self, f):
            self._f = f

        def read(self, *size):
            return self._f.read(*size)

        def write(self, data):
            self._f.write(data[:10])
            raise OSError(28, "No space left on device")

        def close(self):
            self._f.close()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._f.close()

    monkeypatch.setattr(chn, "open", lambda p, m: _Failing(real_open(p, m)),
                        raising=False)
    with pytest.raises(OSError):
        chn.convert_chn_to_spe(src)
    assert os.listdir(str(tmp_path)) == ["a.chn"]


def test_non_latin_names_are_written_as_utf8(tmp_path):
    data = cb.chn_bytes([3], with_trailer=False)
    src = _write(tmp_path, "Probe Ω.chn", data)
    out = chn.convert_chn_to_spe(src)
    assert parse_file(out)[10][1] == "Probe Ω"


def test_latin1_descriptions_round_trip(tmp_path):
    data = cb.chn_bytes([3], trailer_kwargs=dict(
        sample_desc="Bodenprobe Gärten".encode("latin-1"),
        detector_desc="Detektor µ".encode("latin-1")))
    out = chn.convert_chn_to_spe(_write(tmp_path, "b.chn", data))
    assert b"G\xe4rten" in _bytes(out)            # latin-1, as Maestro writes
    back = parse_file(out)
    assert back[10][1] == "Bodenprobe Gärten"
    assert back[10][4] == "DETDESC# Detektor µ"


# =========================================================================== #
# spe_for_export / convert_chn_files
# =========================================================================== #
def test_spe_for_export_creates_the_twin_once(tmp_path):
    src = _write(tmp_path, "a.Chn", cb.mini_chn_bytes())
    path, note = chn.spe_for_export(src)
    assert path == os.path.join(str(tmp_path), "a.spe")
    assert note == "Created a.spe"
    before = _bytes(path), os.stat(path).st_mtime_ns
    again, note2 = chn.spe_for_export(src)
    assert again == path and note2 == "Used existing a.spe"
    assert (_bytes(path), os.stat(path).st_mtime_ns) == before


def test_spe_for_export_uses_a_matching_spe_untouched(tmp_path):
    """mini.spe is the same measurement as mini.chn, with its own ROIs and
    another calibration spelling (as Maestro would write it): used."""
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())
    mine = _write(tmp_path, "a.spe", _bytes(MINI_SPE))
    stamp = os.stat(mine).st_mtime_ns
    assert chn.spe_for_export(src) == (mine, "Used existing a.spe")
    assert _bytes(mine) == _bytes(MINI_SPE)
    assert os.stat(mine).st_mtime_ns == stamp
    assert sorted(os.listdir(str(tmp_path))) == ["a.chn", "a.spe"]


# X.spe from an OLDER measurement saved under the same name
def _older(counts=(9, 9, 9, 9, 9, 9, 9, 9), live=100, real=110):
    """A Maestro-style .spe written here by hand (not by the module under
    test, and built lazily enough not to depend on it at collection)."""
    lines = ["$SPEC_ID:", "a", "$SPEC_REM:", "DET# 1", "$DATE_MEA:",
             "01/01/2024 00:00:00", "$MEAS_TIM:", "%d %d" % (live, real),
             "$DATA:", "0 %d" % (len(counts) - 1)]
    lines += ["%8d" % c for c in counts]
    lines += ["$ROI:", "0", "$ENER_FIT:", "0 1", "$MCA_CAL:", "3", "0 1 0 keV"]
    return ("\n".join(lines) + "\n").encode("latin-1")


@pytest.mark.parametrize("older", [
    _older(),                                   # other counts
    _older(counts=(1, 2, 3, 4, 5, 6, 7, 8, 0)),  # one channel more
    # other live / real time: more than the 1 s tolerance (A010 punkt 19)
    _older(counts=(1, 2, 3, 4, 5, 6, 7, 8), live=98),   # other live time
    _older(counts=(1, 2, 3, 4, 5, 6, 7, 8), real=112),  # other real time
    b"$SPEC_ID:\nvon Maestro\n",                # no spectrum at all
])
def test_a_differing_spe_is_never_used_nor_overwritten(tmp_path, older):
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())
    old = _write(tmp_path, "a.spe", older)
    path, note = chn.spe_for_export(src)
    assert path == os.path.join(str(tmp_path), "ax.spe")
    assert note == ("a.spe differs from a.chn (older measurement?) — "
                    "exported from new ax.spe")
    assert _bytes(old) == older
    assert parse_file(path)[9] == [str(c) for c in range(1, 9)]
    # the same new measurement exported again: no further file
    again, note2 = chn.spe_for_export(src)
    assert again == path
    assert note2 == ("a.spe differs from a.chn (older measurement?) — "
                     "used matching ax.spe")
    assert sorted(os.listdir(str(tmp_path))) == ["a.chn", "a.spe", "ax.spe"]


def test_the_first_matching_candidate_is_used(tmp_path):
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())
    _write(tmp_path, "a.spe", _older())
    _write(tmp_path, "ax.spe", _older(counts=(5,) * 8))
    match = _write(tmp_path, "axx.spe", _bytes(MINI_SPE))
    assert chn.matching_spe(src) == (match, os.path.join(str(tmp_path), "a.spe"))
    assert chn.spe_for_export(src)[0] == match
    # none matches: the next free name
    os.remove(match)
    path, _ = chn.spe_for_export(src)
    assert path == os.path.join(str(tmp_path), "axx.spe")
    assert parse_file(path)[9] == [str(c) for c in range(1, 9)]


def test_spe_matches_compares_data_not_bytes(tmp_path):
    spec = read_chn(MINI_CHN)
    assert chn.spe_matches(MINI_SPE, spec)                  # ROIs, "0.0 1.0 0.0"
    assert not chn.spe_matches(os.path.join(FIXTURES, "mini2.spe"), spec)
    assert not chn.spe_matches(str(tmp_path / "fehlt.spe"), spec)
    # rounded times: 100.4 s live / 109.6 s real read as 100 / 110
    near = chn.parse_chn_bytes(cb.chn_bytes(list(range(1, 9)), live_ticks=5020,
                                            real_ticks=5480), "n.chn")
    assert chn.spe_matches(MINI_SPE, near)


def test_existing_twin_in_another_letter_case(tmp_path):
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())
    mine = _write(tmp_path, "a.SPE", b"x")
    twin = chn.existing_spe_twin(src)
    assert twin is not None and os.path.samefile(twin, mine)
    assert sorted(os.listdir(str(tmp_path))) == ["a.SPE", "a.chn"]


def test_spe_for_export_in_a_read_only_folder_goes_on_in_memory(tmp_path, monkeypatch):
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())

    def refuse(path, data, overwrite):
        raise PermissionError(13, "Permission denied", path)

    monkeypatch.setattr(chn, "_write_new", refuse)
    path, note = chn.spe_for_export(src)
    assert path == src
    assert note == ("Could not write a .spe next to a.chn (Permission denied) "
                    "— reading the .chn in memory")
    assert os.listdir(str(tmp_path)) == ["a.chn"]
    _write(tmp_path, "a.spe", _older())
    path, note = chn.spe_for_export(src)
    assert path == src
    assert note.startswith("a.spe differs from a.chn (older measurement?); "
                           "Could not write")


@pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 0)() == 0,
                    reason="POSIX folder permissions (root ignores them)")
def test_spe_for_export_in_a_really_read_only_folder(tmp_path):
    folder = tmp_path / "ro"
    folder.mkdir()
    src = _write(folder, "a.chn", cb.mini_chn_bytes())
    os.chmod(str(folder), 0o555)
    try:
        path, note = chn.spe_for_export(src)
    finally:
        os.chmod(str(folder), 0o755)
    assert path == src and "in memory" in note
    assert os.listdir(str(folder)) == ["a.chn"]


def test_convert_chn_files_reports_written_skipped_and_errors(tmp_path):
    good = _write(tmp_path, "gut.CHN", cb.mini_chn_bytes())
    same = _write(tmp_path, "da.chn", cb.mini_chn_bytes())
    same_spe = _write(tmp_path, "da.spe", _bytes(MINI_SPE))
    newer = _write(tmp_path, "neu.chn", cb.mini_chn_bytes())
    older = _write(tmp_path, "neu.spe", b"meins")
    broken = _write(tmp_path, "kaputt.chn", b"\x01\x00" * 30)
    other = _write(tmp_path, "notiz.txt", b"x")
    report = chn.convert_chn_files([good, same, newer, broken, other])
    assert report.written == [
        (good, os.path.join(str(tmp_path), "gut.spe"), None),
        (newer, os.path.join(str(tmp_path), "neux.spe"),
         "neu.spe differs from neu.chn (older measurement?)")]
    assert report.skipped == [(same, "da.spe already exists (same measurement)"),
                              (other, "not a .chn file")]
    assert [p for p, _ in report.failed] == [broken]
    assert "no ORTEC .chn file" in report.failed[0][1]
    assert _bytes(older) == b"meins" and _bytes(same_spe) == _bytes(MINI_SPE)
    text = report.summary()
    assert text.startswith("Converted: 2   Skipped: 2   Errors: 1")
    assert "gut.CHN -> gut.spe\n" in text and "kaputt.chn:" in text
    assert "neu.chn -> neux.spe (neu.spe differs from neu.chn (older measurement?))" in text
    # converted again: the new .spe is found, nothing written
    again = chn.convert_chn_files([newer])
    assert again.written == []
    assert again.skipped == [(newer, "neu.spe differs from neu.chn (older "
                                     "measurement?); matching neux.spe already exists")]


# =========================================================================== #
# the line cache
# =========================================================================== #
def test_spe_lines_decodes_once_until_the_file_changes(tmp_path, monkeypatch):
    src = _write(tmp_path, "c.chn", cb.mini_chn_bytes())
    calls = []
    real = chn.read_chn
    monkeypatch.setattr(chn, "read_chn", lambda p: calls.append(p) or real(p))
    first = chn.spe_lines(src)
    first.append("changed by a caller")
    second = chn.spe_lines(src)
    assert len(calls) == 1
    assert second[-1] != "changed by a caller"
    assert second[1] == "mini\n"
    _write(tmp_path, "c.chn", cb.chn_bytes([9, 9, 9]))
    os.utime(src, ns=(1, 1))     # another stamp also on coarse file systems
    third = chn.spe_lines(src)
    assert len(calls) == 2
    assert third[third.index("$DATA:\n") + 1] == "0 2\n"


def test_spe_lines_reads_a_same_size_new_measurement(tmp_path, monkeypatch):
    """A detector writes the same size every time (32 + 4*N + 512) —
    a new measurement with a new modification time must be read anew."""
    src = _write(tmp_path, "c.chn", cb.mini_chn_bytes())
    os.utime(src, ns=(10 ** 18, 10 ** 18))
    assert chn.spe_lines(src)[12] == "%8d\n" % 1
    size = os.path.getsize(src)
    _write(tmp_path, "c.chn", cb.chn_bytes([50] * 8, live_ticks=5000,
                                           real_ticks=5500, trailer_kwargs=dict(
                                               sample_desc=b"mini")))
    assert os.path.getsize(src) == size
    os.utime(src, ns=(10 ** 18 + 2 * 10 ** 9, 10 ** 18 + 2 * 10 ** 9))
    assert chn.spe_lines(src)[12] == "%8d\n" % 50
