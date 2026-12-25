"""Golden snapshot + real-data characterization for ``parse_file``.

- The committed, portable check uses a tiny SYNTHETIC ``mini.spe`` fixture and a
  golden JSON snapshot of the full parse result. This travels with the repo.
- Additional checks run against the real ``spe/`` measurement files when present
  locally (skipped otherwise, since real data is intentionally not committed).

The latin-1 cases pin CURRENT behavior: ``parse_file`` returns ``None`` because
files are opened as UTF-8. Phase 2 adds an encoding fallback; those assertions
then change on purpose.
"""
import json
from pathlib import Path

import pytest

import plotSPE as P

TESTS = Path(__file__).parent
FIXTURES = TESTS / "fixtures"
GOLDEN = TESTS / "golden" / "parse_file"
SPE = TESTS.parent / "spe"

_real_data = pytest.mark.skipif(
    not (SPE / "Tc08.Spe").exists(),
    reason="real spe/ measurement files not present (not committed)",
)


# --------------------------------------------------------------------------- #
# Synthetic, committed golden snapshot
# --------------------------------------------------------------------------- #
def test_mini_spe_matches_golden():
    parsed = P.parse_file(str(FIXTURES / "mini.spe"))
    golden = json.loads((GOLDEN / "mini.json").read_text(encoding="utf-8"))
    # index [0] is the input path itself -> compare everything else
    assert parsed is not None
    assert parsed[0].endswith("mini.spe")
    assert parsed[1:] == golden[1:]


def test_mini_spe_key_fields():
    parsed = P.parse_file(str(FIXTURES / "mini.spe"))
    assert parsed[1] == "mini"
    assert parsed[2] == "100 110"           # $MEAS_TIM
    assert parsed[3] == "0 7"               # $DATA header
    assert parsed[6] == "0.0 1.0"           # $ENER_FIT
    assert parsed[9] == ["1", "2", "3", "4", "5", "6", "7", "8"]  # counts 0..7


def test_mini_latin1_now_parses():
    # FIXED (Phase 2): latin-1/cp1252 files load via the encoding fallback.
    parsed = P.parse_file(str(FIXTURES / "mini_latin1.spe"))
    assert parsed is not None
    assert parsed[9] == ["1", "2", "3", "4", "5", "6", "7", "8"]  # same counts as mini


# --------------------------------------------------------------------------- #
# Real measurement files (local only)
# --------------------------------------------------------------------------- #
@_real_data
def test_real_tc08_structure():
    parsed = P.parse_file(str(SPE / "Tc08.Spe"))
    assert parsed is not None
    assert parsed[1] == "Tc08"
    assert parsed[2] == "7200 7231"          # live / real time
    assert parsed[3] == "0 4095"
    assert len(parsed[9]) == 4096            # no off-by-one
    assert parsed[9][:5] == ["4", "0", "0", "0", "0"]
    assert parsed[9][-5:] == ["0", "0", "0", "5", "1"]
    assert parsed[6] == "-0.515111 0.478227"


@_real_data
def test_real_tc08_roi_merge():
    merged = P.parse_and_merge_intervals(P.find_roi(str(SPE / "Tc08.Spe")))
    assert merged == ["185 295", "1374 1396", "2755 2783", "3024 3052", "3076 3104"]


@_real_data
@pytest.mark.parametrize("name", ["Ra-226.Spe", "paranuss.Spe"])
def test_real_latin1_files_now_load(name):
    # FIXED (Phase 2): these iso-8859-1 files load via the encoding fallback.
    parsed = P.parse_file(str(SPE / name))
    assert parsed is not None
    assert len(parsed) == 12
    assert len(parsed[9]) > 0  # has counts


# --------------------------------------------------------------------------- #
# A034: $DATA with a start channel other than 0; no console output
# --------------------------------------------------------------------------- #
def _offset_spe(path, first=100, n=4096):
    """A Maestro .spe whose $DATA covers the channels first..first+n-1; the
    count of channel c is c (easy to check), the ROI and the calibration
    refer to absolute channel numbers."""
    lines = ["$SPEC_ID:", "offset", "$DATE_MEA:", "01/02/2024 10:00:00",
             "$MEAS_TIM:", "100 110", "$DATA:", "%d %d" % (first, first + n - 1)]
    lines += ["%8d" % c for c in range(first, first + n)]
    lines += ["$ROI:", "1", "150 160", "$PRESETS:", "Live Time", "100", "0",
              "$ENER_FIT:", "0.0 0.5", "$MCA_CAL:", "3", "0.0 0.5 0.0 keV"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def test_data_with_start_channel_reads_each_count_at_its_channel(tmp_path):
    parsed = P.parse_file(_offset_spe(tmp_path / "offset.spe"))
    assert parsed[3] == "100 4195"                   # the $DATA line as read
    counts = parsed[9]
    # 4096 values of the file at the channels 100..4195, nothing below
    assert len(counts) == 4196
    assert counts[:100] == ["0"] * 100
    assert [int(c) for c in counts[100:]] == list(range(100, 4196))
    # the lines after the data are the footer, not counts (before: the
    # first 100 footer lines were read as channels 4096..4195)
    assert parsed[11][:3] == ["$ROI:", "1", "150 160"]
    assert parsed[11][-1] == "0.0 0.5 0.0 keV"
    assert parsed[7] == ["3\n", "0.0 0.5 0.0 keV\n"]


def test_data_with_start_channel_round_trip(tmp_path, capsys):
    parsed = P.parse_file(_offset_spe(tmp_path / "offset.spe"))
    out = str(tmp_path / "written.spe")
    P.save_output_file(out, parsed, [int(c) for c in parsed[9]], 100, 110)
    again = P.parse_file(out)
    assert again[3] == "0 4195"                      # written from channel 0
    assert again[9] == [str(int(c)) for c in parsed[9]]
    assert again[11] == parsed[11]                   # ROI, calibration kept
    # and once more: the written file is stable
    out2 = str(tmp_path / "written2.spe")
    P.save_output_file(out2, again, [int(c) for c in again[9]], 100, 110)
    assert (tmp_path / "written2.spe").read_bytes() \
        == (tmp_path / "written.spe").read_bytes()


def test_data_from_channel_0_is_read_as_before(tmp_path):
    parsed = P.parse_file(_offset_spe(tmp_path / "zero.spe", first=0, n=8))
    assert parsed[9] == ["0", "1", "2", "3", "4", "5", "6", "7"]
    assert parsed[11][0] == "$ROI:"


@pytest.mark.parametrize("text", [
    "",                                              # empty file
    "$SPEC_ID:\nkaputt\n",                         # no $DATA
    "$DATA:\nnull acht\n",                          # no channel numbers
    "$DATA:\n-5 10\n1\n",                          # below channel 0
])
def test_broken_file_gives_none_and_prints_nothing(tmp_path, capsys, text):
    path = tmp_path / "kaputt.spe"
    path.write_text(text, encoding="utf-8")
    capsys.readouterr()
    assert P.parse_file(str(path)) is None
    assert capsys.readouterr().out == ""


def test_missing_file_prints_nothing(tmp_path, capsys):
    missing = str(tmp_path / "fehlt.spe")
    assert P.parse_file(missing) is None
    assert P.parse_meta(missing) is None
    assert capsys.readouterr().out == ""
