"""A010 punkt 19: ``.chn``-Feinschliff.

- Ein ``.spe``-Zwilling "passt", wenn die Counts exakt gleich sind und Live-
  und Realzeit je höchstens 1 s von denen der ``.chn`` abweichen (Maestro
  schneidet die Realzeit ab, plotSPE rundet) — vorher galt eine Maestro-``.Spe``
  mit abgeschnittener Zeit als andere Messung (unnötige ``Xx.spe``).
- N = 0 im Kopf ohne Anhang: keine Kanäle mehr verloren (vorher fehlten still
  128); eindeutig ist eine Zweierpotenz, sonst ``ChnError``.
- Beschreibungen: cp1252-Sonderzeichen (``€``, ``–``, ``„``) bleiben erhalten,
  nur echte Steuerzeichen werden zu Leerzeichen.
(Der letzte Spiegelstrich — keine Erfolgsmeldung nach verneintem "save as …?"
— steht in ``test_add_subtract_errors.py``.)"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chn_bytes as cb  # noqa: E402

from plotspe.core import chn  # noqa: E402
from plotspe.core.chn import ChnError, read_chn  # noqa: E402
from plotspe.core.fsutil import read_text_lines  # noqa: E402
from plotspe.core.spe import parse_file  # noqa: E402

COUNTS = [3, 1, 4, 1, 5, 9, 2, 6]


def _write(folder, name, data):
    path = str(folder / name)
    with open(path, "wb") as f:
        f.write(data)
    return path


def _twin(folder, name, counts, live, real):
    lines = ["$SPEC_ID:", "maestro", "$SPEC_REM:", "DET# 1", "DETDESC# x",
             "AP# GammaVision", "$DATE_MEA:", "01/01/2024 00:00:00",
             "$MEAS_TIM:", "%s %s" % (live, real), "$DATA:", "0 %d" % (len(counts) - 1)]
    lines += ["%8d" % c for c in counts]
    lines += ["$ROI:", "1", "2 4", "$ENER_FIT:", "0 1"]
    path = str(folder / name)
    with open(path, "w", encoding="latin-1") as f:
        f.write("\n".join(lines) + "\n")
    return path


@pytest.fixture
def measurement(tmp_path):
    """probe.chn: live 90.4 s (4520 ticks), real 100.62 s (5031 ticks)."""
    return _write(tmp_path, "probe.chn", cb.chn_bytes(
        COUNTS, live_ticks=4520, real_ticks=5031))


@pytest.mark.parametrize("live, real", [
    ("90", "100"),          # Maestro: cut off
    ("90", "101"),          # plotSPE: rounded half up
    ("91", "101"),          # rounded up, both
    ("89.5", "101.6"),      # within 1 s
])
def test_twin_with_times_within_one_second_matches(tmp_path, measurement, live, real):
    twin = _twin(tmp_path, "probe.spe", COUNTS, live, real)
    assert chn.spe_matches(twin, read_chn(measurement))
    path, note = chn.spe_for_export(measurement)
    assert path == twin and note == "Used existing probe.spe"
    assert sorted(os.listdir(str(tmp_path))) == ["probe.chn", "probe.spe"]


@pytest.mark.parametrize("live, real", [("90", "102"), ("88", "100"), ("92", "100")])
def test_twin_with_times_further_off_is_another_measurement(tmp_path, measurement,
                                                           live, real):
    twin = _twin(tmp_path, "probe.spe", COUNTS, live, real)
    assert not chn.spe_matches(twin, read_chn(measurement))


def test_other_counts_stay_another_measurement(tmp_path, measurement):
    other = list(COUNTS)
    other[3] += 1
    twin = _twin(tmp_path, "probe.spe", other, "90", "100")
    assert not chn.spe_matches(twin, read_chn(measurement))
    path, note = chn.spe_for_export(measurement)
    assert os.path.basename(path) == "probex.spe"
    assert "differs" in note


def _without_n(data):
    data = bytearray(data)
    data[30:32] = b"\0\0"
    return bytes(data)


def test_n0_without_trailer_keeps_every_channel(tmp_path):
    counts = list(range(1, 1025))                         # 1024 channels
    path = _write(tmp_path, "ohne.chn",
                  _without_n(cb.chn_bytes(counts, with_trailer=False)))
    spec = read_chn(path)
    assert spec.counts == tuple(counts)                   # before: 128 lost
    assert spec.trailer_id is None
    assert parse_file(path)[9] == [str(c) for c in counts]


def test_n0_with_a_trailer_without_id(tmp_path):
    counts = [7] * 256
    trailer = b"\0" * 512
    path = _write(tmp_path, "nullen.chn",
                  _without_n(cb.chn_bytes(counts, with_trailer=False) + trailer))
    assert read_chn(path).counts == tuple(counts)


def test_n0_with_a_trailer_id_still_uses_the_trailer(tmp_path):
    counts = [1, 2, 3]                                    # no power of two
    path = _write(tmp_path, "mit.chn", _without_n(cb.chn_bytes(
        counts, trailer_kwargs=dict(energy=(1.0, 2.0, 0.0)))))
    spec = read_chn(path)
    assert spec.counts == (1, 2, 3)
    assert spec.energy_calibration == (1.0, 2.0, 0.0)


@pytest.mark.parametrize("n", [300, 1000])
def test_n0_ambiguous_size_is_an_error(tmp_path, n):
    """No trailer id and no power of two: nothing can be told (before: the
    channels minus 128 were taken silently)."""
    path = _write(tmp_path, "unklar.chn",
                  _without_n(cb.chn_bytes([1] * n, with_trailer=False)))
    with pytest.raises(ChnError, match="contains no channels"):
        read_chn(path)


def test_cp1252_characters_in_descriptions_survive(tmp_path):
    sample = b"Probe \x80 5 \x96 Nr. \x84A\x93"          # € – „ “ in cp1252
    path = _write(tmp_path, "d.chn", cb.chn_bytes(
        COUNTS, live_ticks=5000, real_ticks=5500,
        trailer_kwargs=dict(sample_desc=sample, detector_desc=b"HPGe \x96 \xe4\x81x")))
    spec = read_chn(path)
    assert spec.sample_description == "Probe € 5 – Nr. „A“"
    assert spec.detector_description == "HPGe – ä x"      # 0x81: undefined -> blank
    lines = chn.chn_to_spe_lines(spec)
    assert lines[1] == "Probe € 5 – Nr. „A“"
    assert lines[4] == "DETDESC# HPGe – ä x"
    written = chn.convert_chn_to_spe(path)
    text = [line.rstrip("\r\n") for line in read_text_lines(written)]
    assert text[1] == "Probe € 5 – Nr. „A“" and text[4] == "DETDESC# HPGe – ä x"


def test_real_control_characters_still_become_blanks(tmp_path):
    path = _write(tmp_path, "c.chn", cb.chn_bytes(
        COUNTS, trailer_kwargs=dict(sample_desc=b"a\tb\x7fc\x0bd\r\ne")))
    assert read_chn(path).sample_description == "a b c d  e"


def test_a_converted_spe_keeps_cp1252_bytes(tmp_path):
    """Read as cp1252, written as cp1252 (before: the whole
    file UTF-8 as soon as a description had a euro sign)."""
    path = _write(tmp_path, "e.chn", cb.chn_bytes(
        COUNTS, trailer_kwargs=dict(sample_desc=b"Probe \x80 5 \x96 \xe4")))
    with open(chn.convert_chn_to_spe(path), "rb") as f:
        data = f.read()
    assert b"Probe \x80 5 \x96 \xe4" in data
    assert "Probe € 5 – ä".encode("utf-8") not in data


def test_n0_with_two_possible_counts_says_so(tmp_path):
    """256 channels without trailer could as well be 128 with
    one — the error names both instead of "contains no channels"."""
    path = _write(tmp_path, "zwei.chn",
                  _without_n(cb.chn_bytes([1] * 256, with_trailer=False)))
    with pytest.raises(ChnError, match=r"cannot be told from the file size "
                                       r"\(256 without or 128 with"):
        read_chn(path)
