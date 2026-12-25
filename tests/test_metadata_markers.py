"""A010 punkt 2: "Show metadata" finds date and live/real time over the
markers ``$DATE_MEA:`` / ``$MEAS_TIM:`` instead of fixed line numbers
(``parsed[10][7]`` / ``[9]`` held only for exactly three ``$SPEC_REM``
lines)."""
import os

import pytest

import plotSPE as P
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")


def _spe(path, rem_lines, date="03/04/2025 05:06:07", times="300 345"):
    lines = ["$SPEC_ID:", "probe", "$SPEC_REM:"] + list(rem_lines) + [
        "$DATE_MEA:", date, "$MEAS_TIM:", times, "$DATA:", "0 3",
        "       10", "       20", "       30", "       40",
        "$ROI:", "0", "$PRESETS:", "Live Time", "300", "0",
        "$ENER_FIT:", "0.0 1.0", "$MCA_CAL:", "3", "0 1 0 keV"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return str(path)


def _report(*paths):
    state = GuiState(rows=[SpectrumRow(file_path=p, color="#0000ff") for p in paths],
                     settings=dict(P.EXTRA_CONFIG[0], outputname="meta"))
    return driver.metadata(state)


def test_maestro_standard_three_rem_lines(tmp_path):
    path = _spe(tmp_path / "std.spe", ["DET# 1", "DETDESC# HPGe", "AP# Maestro"])
    rep = _report(path)
    text = rep["combined_string"]
    assert "\nDATE_MEAS: 03/04/2025 05:06:07\n" in text
    assert "\nMEAS_TIM:live:300 real:345\ndead:45 average-dead%:13.043\n" in text
    assert " DATE_MEAS: 03/04/2025 05:06:07 " in rep["per_file_info"][0]
    assert " MEAS_TIM:live:300 real:345 dead: 45 " in rep["per_file_info"][0]
    assert (rep["sum_live"], rep["sum_real"], rep["deadtime"]) == (300, 345, 45)


@pytest.mark.parametrize("rem", [[], ["DET# 1"], ["a", "b", "c", "d", "e"]])
def test_other_header_lengths_give_the_right_values(tmp_path, rem):
    """Fewer or more $SPEC_REM lines: before, IndexError or a remark line
    shown as the date (and times read from the wrong line)."""
    path = _spe(tmp_path / "anders.spe", rem)
    rep = _report(path)
    text = rep["combined_string"]
    assert "\nDATE_MEAS: 03/04/2025 05:06:07\n" in text
    assert "\nMEAS_TIM:live:300 real:345\n" in text
    assert (rep["sum_live"], rep["sum_real"], rep["deadtime"]) == (300, 345, 45)


def test_the_mini_fixture_with_one_rem_line():
    """tests/fixtures/mini.spe has one $SPEC_REM line: IndexError before."""
    rep = _report(MINI)
    assert "\nDATE_MEAS: 01/01/2024 00:00:00\n" in rep["combined_string"]
    assert "\nMEAS_TIM:live:100 real:110\n" in rep["combined_string"]
    assert (rep["sum_live"], rep["sum_real"]) == (100, 110)


def test_a_header_without_date_shows_it_empty(tmp_path):
    path = tmp_path / "ohne.spe"
    with open(path, "w", encoding="utf-8") as f:
        f.write("$SPEC_ID:\nx\n$MEAS_TIM:\n10 12\n$DATA:\n0 1\n 1\n 2\n"
                "$PRESETS:\nNone\n0\n$ENER_FIT:\n0 1\n")
    rep = _report(str(path))
    assert "\nDATE_MEAS: \n" in rep["combined_string"]
    assert (rep["sum_live"], rep["sum_real"]) == (10, 12)


def test_an_empty_date_is_not_the_next_marker(tmp_path):
    """An empty "$DATE_MEA:" directly followed by "$MEAS_TIM:"."""
    path = tmp_path / "leer.spe"
    with open(path, "w", encoding="utf-8") as f:
        f.write("$SPEC_ID:\nx\n$DATE_MEA:\n$MEAS_TIM:\n10 12\n$DATA:\n0 1\n 1\n 2\n"
                "$PRESETS:\nNone\n0\n$ENER_FIT:\n0 1\n")
    rep = _report(str(path))
    assert "\nDATE_MEAS: \n" in rep["combined_string"]
    assert (rep["sum_live"], rep["sum_real"]) == (10, 12)
