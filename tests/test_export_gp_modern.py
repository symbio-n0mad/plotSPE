"""The modern GUI's "Export .gp" must write a runnable pair: the .gp script AND
the data file the script references. The tkinter path writes both (the script
in ``export_gp``, the data file via ``plo.save`` inside ``try_plotgo``); these
tests lock the modern driver to the same behaviour: the data file byte-for-byte
against the committed golden (``tests/golden/gp_data``), the script by content
(``tests/test_gp_script_content.py``; the byte-exact .gp goldens went in A029).
"""
import os
import re

import plotSPE
from plotspe.core.gnuplot_backend import gp
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow
from tools.regression.goldcmp import same_bytes

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
GOLDEN = os.path.join(REPO, "tests", "golden")


def _two_offset_eff_state():
    """The "two_offset_eff" config of the plot matrix (tests/test_gp_script_content.py)
    (offset + efficiency + livetime division over both fixtures), expressed as
    a GuiState with the same deterministic row colours the capture used."""
    settings = dict(plotSPE.EXTRA_CONFIG[0])
    settings.update({
        "outputname": "two_offset_eff",
        "plotway": "Single plot energy",
        "plotstyle": "Filled steps",
        "offset_var": "1",
        "eff_var": "2",
        "divliv_var": True,
        "displayroi": True,
        "roicolor": "#ff0000",
    })
    # The harness config has no per-row efficiency (written before A004), so
    # on loading every row inherits eff_var = "2" (test_efficiency_per_spectrum
    # checks that inheritance) — that is the state built here.
    rows = [
        SpectrumRow(file_path=os.path.join(FIXTURES, "mini.spe"), color="#0000ff",
                    efficiency="2"),
        SpectrumRow(file_path=os.path.join(FIXTURES, "mini2.spe"), color="#00aa00",
                    efficiency="2"),
    ]
    return GuiState(rows=rows, settings=settings)


def test_export_gp_writes_script_and_referenced_data_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = _two_offset_eff_state()

    gp_name = driver.export_gp(state)

    assert os.path.exists(gp_name)
    with open(gp_name) as f:
        gp_text = f.read()

    referenced = set(re.findall(r'"([^"]+\.csv)"', gp_text))
    assert referenced == {"two_offset_eff.csv"}
    assert os.path.exists("two_offset_eff.csv")

    with open("two_offset_eff.csv") as f:
        data = f.read()
    cols = driver.build_data_columns(state, state.enabled_filenames())
    assert data == gp.m_str(None, cols)


def test_export_gp_matches_the_data_golden_and_content(tmp_path, monkeypatch):
    from tests.test_gp_script_content import MATRIX, check_plot_script
    monkeypatch.chdir(tmp_path)

    gp_name = driver.export_gp(_two_offset_eff_state())

    with open(gp_name, encoding="utf-8") as f:
        lines = f.read().splitlines()
    _, over, files = [m for m in MATRIX if m[0] == "two_offset_eff"][0]
    check_plot_script(lines, "two_offset_eff", over, files)
    # byte-exact on POSIX; line-end neutral on Windows, where the program
    # writes text files with CRLF (workshop decision A001)
    with open("two_offset_eff.csv", "rb") as f:
        csv_bytes = f.read()
    with open(os.path.join(GOLDEN, "gp_data", "two_offset_eff.csv"), "rb") as f:
        assert same_bytes(csv_bytes, f.read())
