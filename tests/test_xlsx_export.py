"""Excel export with formulas instead of fixed numbers (A007).

The workbook ``plotspe.core.xlsx_export`` writes is evaluated with the small
formula evaluator ``tests/xlsx_eval.py`` (a test helper, not part of the
program) and compared with the program's own values — energies, the
efficiency of every channel (scalar and curve, including the validity
limits) and the ROI statistics of ``core.roi_stats.analyze_roi``. Expected
efficiencies are computed in the test independently of the program
(``ln eps = sum b_i (ln E)^i`` written out here). Changing an input in the
workbook (K1, Eff, LiveTime, an ROI limit) and re-evaluating must change
exactly the dependent values: proof that the cells reference and do not
hold precomputed numbers.

Fixtures: ``mini.spe`` (E = ch, counts 1..8, live 100), ``mini2.spe``
(E = 2 ch, counts 8..1, live 200) and a synthetic 64-channel peak spectrum
with a quadratic calibration. Files live in ``tmp_path``; config hermetic
(``conftest.py``); no window."""
import math
import os
import shutil
import subprocess
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

openpyxl = pytest.importorskip("openpyxl")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xlsx_eval import Evaluator, XlError  # noqa: E402

import plotSPE as P  # noqa: E402
from plotspe.core import xlsx_export  # noqa: E402
from plotspe.core.efficiency import EffCurve  # noqa: E402
from plotspe.core.roi_stats import analyze_roi  # noqa: E402
from plotspe.gui_modern import driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]
TOL = dict(rel=1e-9, abs=1e-9)


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _state(rows, **settings):
    s = dict(DEFAULTS, outputname="out", roicolor="#ff0000")
    s.update(settings)
    return GuiState(rows=rows, settings=s)


def _row(path, eff="1", mode="scalar"):
    return SpectrumRow(file_path=path, color="#0000ff", efficiency=eff, eff_mode=mode)


def _curve(coeffs, lo, hi):
    return EffCurve(coeffs=tuple(coeffs), covariance=(), chi2=0.0, ndf=0,
                    e_min_kev=lo, e_max_kev=hi).to_dict()


def _eps(coeffs, lo, hi, energy):
    """The curve's divisor at *energy*, written out independently of
    core.efficiency: E > 0 and inside lo..hi, else the neutral 1."""
    if energy <= 0 or energy < lo or energy > hi:
        return 1.0
    x = math.log(energy)
    return math.exp(sum(b * x ** i for i, b in enumerate(coeffs)))


def _copy(folder, *names):
    out = []
    for name in names:
        path = os.path.join(str(folder), name)
        shutil.copyfile(os.path.join(FIXTURES, name), path)
        out.append(path)
    return out


# synthetic peak spectrum: linear background + Gaussian at ch 30, a dip
# (net < 0) at 50..54 and an all-zero stretch 44..47
K_SYN = (2.0, 1.5, 0.004)


def _synthetic_counts():
    counts = [int(round(20 + 0.5 * ch + 400 * math.exp(-(ch - 30) ** 2 / (2 * 2.5 ** 2))))
              for ch in range(64)]
    counts[44:48] = [0, 0, 0, 0]
    counts[50:55] = [100, 10, 10, 10, 100]
    return counts


SYN_ROIS = ["0 2", "10 10", "22 38", "44 47", "50 54", "60 70", "80 90"]


def _write_synthetic(path, counts=None, rois=SYN_ROIS, cal=K_SYN, live=250, real=300):
    counts = _synthetic_counts() if counts is None else counts
    lines = ["$SPEC_ID:", "synthetic peak", "$SPEC_REM:", "DET# 1",
             "$DATE_MEA:", "03/04/2024 05:06:07", "$MEAS_TIM:",
             "%d %d" % (live, real), "$DATA:", "0 %d" % (len(counts) - 1)]
    lines += ["%8d" % c for c in counts]
    lines += ["$ROI:", str(len(rois))] + list(rois)
    lines += ["$PRESETS:", "Live Time", str(live), "0"]
    if cal is not None:
        lines += ["$ENER_FIT:", "%r %r" % cal[:2],
                  "$MCA_CAL:", "3", "%r %r %r" % cal]
    lines += ["$SHAPE_CAL:", "3", "1.0 0.0 0.0"]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


def _export(state):
    """driver.make_xlsx -> list of (path, Evaluator over the saved file)."""
    paths = driver.make_xlsx(state)
    return [(p, Evaluator(openpyxl.load_workbook(p))) for p in paths]


def _set(ev, name, value):
    """Change the cell behind a defined name and return a fresh evaluator."""
    sheet, addr = ev.names[name].split("!")
    ev.wb[sheet][addr.replace("$", "")].value = value
    return Evaluator(ev.wb)


def _n(ev):
    return int(ev.name("Channels"))


def _spec_col(ev, col):
    return ev.column("Spectrum", col, 2, 1 + _n(ev))


ROI_COLS = {"gross": "E", "background": "F", "net": "G", "net_sigma": "H",
            "net_rate": "I", "centroid_ch": "J", "centroid_kev": "K",
            "efficiency": "L", "net_eff": "M", "net_eff_sigma": "N"}


def _roi_row(ev, i):
    r = 2 + i
    return {k: ev.value("ROIs", "%s%d" % (c, r)) for k, c in ROI_COLS.items()}


def _roi_count(ev):
    ws = ev.wb["ROIs"]
    return sum(1 for r in range(2, ws.max_row + 1) if ws["C%d" % r].value is not None)


# =========================================================================== #
# structure
# =========================================================================== #
def test_spectrum_columns_are_formulas_channel_and_counts_numbers(tmp_path):
    a, b = _copy(tmp_path, "mini.spe", "mini2.spe")
    (pa, ev), _ = _export(_state([_row(a), _row(b, "2")]))
    ws = ev.wb["Spectrum"]
    assert [ws.cell(1, c).value for c in range(1, 8)] == [
        "Channel", "Energy [keV]", "Counts", "Efficiency", "Counts/eff",
        "Rate [1/s]", "Corrected rate [1/s]"]
    for r in range(2, 10):
        assert ws["A%d" % r].value == r - 2
        assert ws["C%d" % r].value == r - 1          # mini: counts 1..8
        for col in "BDEFG":
            value = ws["%s%d" % (col, r)].value
            assert isinstance(value, str) and value.startswith("="), (col, r, value)
    assert ws["A10"].value is None                   # 8 channels, nothing more


def test_the_file_opens_with_names_inputs_and_recalc_on_load(tmp_path):
    a, = _copy(tmp_path, "mini.spe")
    (path, ev), = _export(_state([_row(a)]))
    assert path == os.path.abspath(str(tmp_path / "mini.xlsx"))
    wb = ev.wb
    assert wb.sheetnames == ["Parameters", "Spectrum", "ROIs", "Info"]
    for name in ("File", "SpecID", "MeasStart", "LiveTime", "RealTime",
                 "DeadTimePct", "Cal_K0", "Cal_K1", "Cal_K2", "EffMode", "Eff",
                 "EdgeChannels", "Channels", "Spec_Counts", "Spec_Channel"):
        assert name in wb.defined_names, name
    assert wb.calculation.fullCalcOnLoad is True
    assert ev.name("File") == a
    assert ev.name("SpecID") == "mini"
    assert ev.name("MeasStart").isoformat() == "2024-01-01T00:00:00"
    assert ev.name("DeadTimePct") == pytest.approx(100 * 10 / 110)
    sheet, addr = ev.names["LiveTime"].split("!")
    assert wb[sheet][addr.replace("$", "")].fill.fgColor.rgb.endswith("FFF2CC")
    info = "\n".join(str(c.value) for c in wb["Info"]["A"] if c.value)
    assert "plotSPE " in info and "Exported: " in info and "Yellow cells" in info


def test_no_external_references_and_only_the_documented_functions(tmp_path):
    s = _write_synthetic(str(tmp_path / "syn.spe"))
    state = _state([_row(s, "1", "curve")])
    state.set_own_efficiency_curve(s, _curve((-1.0, 0.3, -0.05, 0.001), 20.0, 80.0))
    state.set_user_rois(s, [(26, 34)])
    (path, ev), = _export(state)
    assert not getattr(ev.wb, "_external_links", [])
    for sheet, addr, formula in ev.all_formula_cells():
        assert "[" not in formula and ".xls" not in formula.lower(), (sheet, addr)
        ev.value(sheet, addr)        # every formula evaluates (no error value)
    assert ev.functions_used <= {"IF", "AND", "ISNUMBER", "EXP", "LN", "MAX",
                                 "MIN", "INT", "SQRT", "SUMIFS", "COUNT"}


# =========================================================================== #
# formulas reproduce the program's values
# =========================================================================== #
def test_energy_and_scalar_efficiency_match_the_program(tmp_path):
    a, b = _copy(tmp_path, "mini.spe", "mini2.spe")
    state = _state([_row(a, "1"), _row(b, "2")])
    (_pa, ea), (_pb, eb) = _export(state)
    # mini: E = ch, eps 1 ; mini2: E = 2 ch, eps 2 (by hand)
    assert _spec_col(ea, "B") == pytest.approx([0, 1, 2, 3, 4, 5, 6, 7])
    assert _spec_col(eb, "B") == pytest.approx([0, 2, 4, 6, 8, 10, 12, 14])
    assert _spec_col(eb, "D") == pytest.approx([2.0] * 8)
    assert _spec_col(eb, "E") == pytest.approx([4, 3.5, 3, 2.5, 2, 1.5, 1, 0.5])
    assert _spec_col(eb, "F") == pytest.approx([c / 200 for c in range(8, 0, -1)])
    assert _spec_col(eb, "G") == pytest.approx([c / 400 for c in range(8, 0, -1)])
    # the program's own divisors and data columns say the same
    assert driver.efficiency_divisors(state, [a, b]) == [1.0, 2.0]
    cols = driver.build_data_columns(state, [a, b])
    assert _spec_col(eb, "E") == pytest.approx([float(v) for v in cols[1]])


@pytest.mark.parametrize("text", ["0", "-2", "abc"])
def test_an_unusable_scalar_counts_as_one(tmp_path, text):
    a, = _copy(tmp_path, "mini.spe")
    (_p, ev), = _export(_state([_row(a, "2")]))
    ev = _set(ev, "Eff", float(text) if text != "abc" else text)
    assert _spec_col(ev, "D") == pytest.approx([1.0] * 8)


def test_curve_mode_with_validity_limits_matches_the_program(tmp_path):
    """eps = 1/E valid 2..6 keV on mini (E = ch): ch 0, 1 and 7 lie outside
    (divisor 1), ch 2 and ch 6 sit exactly on the limits (inside) — the rule
    "raw" (A062: the workbook as before; the other rules in
    tests/test_eff_outside.py)."""
    a, = _copy(tmp_path, "mini.spe")
    state = _state([_row(a, "5", "curve")], eff_outside="raw")
    state.set_own_efficiency_curve(a, _curve((0.0, -1.0), 2.0, 6.0))
    (_p, ev), = _export(state)
    assert ev.name("EffMode") == "curve"
    eff = _spec_col(ev, "D")
    assert eff == pytest.approx([1, 1, 1 / 2, 1 / 3, 1 / 4, 1 / 5, 1 / 6, 1], **TOL)
    assert _spec_col(ev, "E") == pytest.approx([1, 2, 6, 12, 20, 30, 42, 8], **TOL)
    program = [1.0 if v is None else v
               for v in driver.efficiency_divisors(state, [a])[0]]
    assert eff == pytest.approx(program, **TOL)
    # switched to scalar in Excel: the row's divisor 5 applies
    ev = _set(ev, "EffMode", "scalar")
    assert _spec_col(ev, "D") == pytest.approx([5.0] * 8)


def test_cubic_curve_on_a_quadratic_calibration(tmp_path):
    s = _write_synthetic(str(tmp_path / "syn.spe"))
    coeffs, lo, hi = (-1.0, 0.3, -0.05, 0.001), 20.0, 80.0
    state = _state([_row(s, "1", "curve")], eff_outside="raw")  # A062: as before
    state.efficiency = {"curve": _curve(coeffs, lo, hi)}       # shared curve
    (_p, ev), = _export(state)
    k0, k1, k2 = K_SYN
    energies = [k0 + k1 * ch + k2 * ch * ch for ch in range(64)]
    assert _spec_col(ev, "B") == pytest.approx(energies, **TOL)
    expected = [_eps(coeffs, lo, hi, e) for e in energies]
    assert any(v == 1.0 for v in expected) and any(v != 1.0 for v in expected)
    assert _spec_col(ev, "D") == pytest.approx(expected, **TOL)
    counts = _synthetic_counts()
    assert _spec_col(ev, "E") == pytest.approx(
        [c / e for c, e in zip(counts, expected)], **TOL)
    assert _spec_col(ev, "G") == pytest.approx(
        [c / e / 250 for c, e in zip(counts, expected)], **TOL)
    program = [1.0 if v is None else v
               for v in driver.efficiency_divisors(state, [s])[0]]
    assert _spec_col(ev, "D") == pytest.approx(program, **TOL)


def test_calibration_override_and_carry_over(tmp_path):
    """The override wins over the file; a file without calibration takes
    the previous file's coefficients — as the plot does."""
    a, = _copy(tmp_path, "mini.spe")
    bare = _write_synthetic(str(tmp_path / "bare.spe"), counts=[5] * 8,
                            rois=[], cal=None)
    state = _state([_row(a), _row(bare)])
    state.energy_cal = {}
    from plotspe.gui_modern.state import user_roi_key
    state.energy_cal[user_roi_key(a)] = [1.0, 0.5, 0.01]
    (_pa, ea), (_pb, eb) = _export(state)
    for ev in (ea, eb):
        assert [ev.name("Cal_K%d" % i) for i in range(3)] == [1.0, 0.5, 0.01]
        assert _spec_col(ev, "B") == pytest.approx(
            [1.0 + 0.5 * ch + 0.01 * ch * ch for ch in range(8)], **TOL)


def test_rois_match_analyze_roi_and_the_roi_analysis(tmp_path):
    s = _write_synthetic(str(tmp_path / "syn.spe"))
    coeffs, lo, hi = (-1.0, 0.3, -0.05, 0.001), 20.0, 80.0
    state = _state([_row(s, "1", "curve")])
    state.set_own_efficiency_curve(s, _curve(coeffs, lo, hi))
    state.set_user_rois(s, [(26, 34)])
    (_p, ev), = _export(state)
    counts = _synthetic_counts()
    rois = [tuple(int(v) for v in r.split()) for r in SYN_ROIS] + [(26, 34)]
    assert _roi_count(ev) == len(rois)
    ws = ev.wb["ROIs"]
    assert [ws["A%d" % (2 + i)].value for i in range(len(rois))] == ["file"] * 7 + ["user"]
    program_rows = iter(driver.roi_analysis(state))
    for i, (r_lo, r_hi) in enumerate(rois):
        got = _roi_row(ev, i)
        stats = analyze_roi(counts, r_lo, r_hi, koeff=K_SYN, livetime=250)
        if stats is None:                         # 80..90: outside the spectrum
            assert set(got.values()) == {""}, got
            continue
        eps = _eps(coeffs, lo, hi, stats.centroid_kev)
        expected = {"gross": stats.gross, "background": stats.background,
                    "net": stats.net, "net_sigma": stats.net_sigma,
                    "net_rate": stats.net_rate, "centroid_ch": stats.centroid_ch,
                    "centroid_kev": stats.centroid_kev, "efficiency": eps,
                    "net_eff": stats.net / eps, "net_eff_sigma": stats.net_sigma / eps}
        for key, value in expected.items():
            assert got[key] == pytest.approx(value, **TOL), (r_lo, r_hi, key)
        program = next(program_rows)
        assert (program["lo"], program["hi"]) == (stats.lo, stats.hi)
        for key in ROI_COLS:
            assert got[key] == pytest.approx(program[key], **TOL), (r_lo, r_hi, key)
    assert next(program_rows, None) is None


def test_roi_values_by_hand_on_mini(tmp_path):
    """mini ROI 2..4 = counts 3, 4, 5: w 3, n 1, S_lo 3, S_hi 5, B = 3*(3+5)/2
    = 12, G 12, N 0, var = 4 + (1-3/2)^2*8 = 6, centroid gross-weighted
    (2*3+3*4+4*5)/12 = 38/12. ROI 5..6 = 6, 7: w 2, n 1, B = 13, N 0, var =
    0 + 0*13 = 0, centroid (5*6+6*7)/13 = 72/13."""
    a, = _copy(tmp_path, "mini.spe")
    (_p, ev), = _export(_state([_row(a)]))
    first, second = _roi_row(ev, 0), _roi_row(ev, 1)
    assert (first["gross"], first["background"], first["net"]) == (12, 12, 0)
    assert first["net_sigma"] == pytest.approx(math.sqrt(6))
    assert first["centroid_ch"] == pytest.approx(38 / 12)
    assert first["net_rate"] == 0
    assert (second["gross"], second["background"], second["net"]) == (13, 13, 0)
    assert second["net_sigma"] == 0
    assert second["centroid_ch"] == pytest.approx(72 / 13)


def test_edge_and_empty_rois_give_no_error_values(tmp_path):
    """ROI at the spectrum's first and last channel (width 1), all zero,
    beyond the end, a user ROI of width 1 — none yields an error value
    (ROIs beyond the end that still overlap: test_rois_match_analyze_roi)."""
    counts = [0, 3, 0, 0, 0, 5, 0, 9, 4, 2]
    s = _write_synthetic(str(tmp_path / "edge.spe"), counts=counts,
                         rois=["0 0", "2 4", "9 9", "20 30"], cal=(0.0, 1.0, 0.0))
    state = _state([_row(s)])
    state.set_user_rois(s, [(5, 5)])
    (_p, ev), = _export(state)
    for sheet, addr, _f in ev.all_formula_cells():
        ev.value(sheet, addr)
    zero = _roi_row(ev, 1)                        # 2..4: all zero
    assert zero["gross"] == 0 and zero["net_sigma"] == 0
    assert zero["centroid_ch"] == 3               # midpoint
    ws = ev.wb["ROIs"]
    assert [(ws["C%d" % r].value, ws["D%d" % r].value) for r in range(2, 7)] == [
        (0, 0), (2, 4), (9, 9), (20, 30), (5, 5)]
    for i, (lo, hi) in enumerate([(0, 0), (2, 4), (9, 9)]):
        stats = analyze_roi(counts, lo, hi, koeff=(0, 1, 0), livetime=250)
        got = _roi_row(ev, i)
        for key in ("gross", "background", "net", "net_sigma", "centroid_ch"):
            assert got[key] == pytest.approx(getattr(stats, key)), (lo, hi, key)
    assert set(_roi_row(ev, 3).values()) == {""}   # 20..30: no channel
    user = _roi_row(ev, 4)
    assert (user["gross"], user["net"], user["centroid_ch"]) == (5, 0, 5)


# =========================================================================== #
# changing an input recalculates exactly what depends on it
# =========================================================================== #
def _snapshot(ev):
    return {"E": _spec_col(ev, "B"), "eff": _spec_col(ev, "D"),
            "ce": _spec_col(ev, "E"), "rate": _spec_col(ev, "F"),
            "crate": _spec_col(ev, "G"),
            "rois": [_roi_row(ev, i) for i in range(_roi_count(ev))],
            "dead": ev.name("DeadTimePct")}


def test_changing_k1_moves_energies_and_curve_efficiency_only(tmp_path):
    s = _write_synthetic(str(tmp_path / "syn.spe"))
    coeffs, lo, hi = (-1.0, 0.3, -0.05, 0.001), 20.0, 80.0
    state = _state([_row(s, "1", "curve")], eff_outside="raw")  # A062: as before
    state.set_own_efficiency_curve(s, _curve(coeffs, lo, hi))
    (_p, ev), = _export(state)
    before = _snapshot(ev)
    after = _snapshot(_set(ev, "Cal_K1", 1.2))
    k0, _k1, k2 = K_SYN
    energies = [k0 + 1.2 * ch + k2 * ch * ch for ch in range(64)]
    assert after["E"] == pytest.approx(energies, **TOL)
    assert after["eff"] == pytest.approx([_eps(coeffs, lo, hi, e) for e in energies], **TOL)
    assert after["eff"] != before["eff"]
    assert after["rate"] == before["rate"]                 # raw counts / live
    peak_b, peak_a = before["rois"][2], after["rois"][2]
    assert peak_a["gross"] == peak_b["gross"] and peak_a["net"] == peak_b["net"]
    assert peak_a["centroid_ch"] == peak_b["centroid_ch"]
    c = peak_a["centroid_ch"]
    assert peak_a["centroid_kev"] == pytest.approx(k0 + 1.2 * c + k2 * c * c, **TOL)
    assert peak_a["efficiency"] == pytest.approx(
        _eps(coeffs, lo, hi, peak_a["centroid_kev"]), **TOL)


def test_changing_eff_divides_the_corrected_values_only(tmp_path):
    a, = _copy(tmp_path, "mini.spe")
    (_p, ev), = _export(_state([_row(a, "2")]))
    before = _snapshot(ev)
    after = _snapshot(_set(ev, "Eff", 4))
    assert after["E"] == before["E"] and after["rate"] == before["rate"]
    assert after["eff"] == pytest.approx([4.0] * 8)
    assert after["ce"] == pytest.approx([c / 4 for c in range(1, 9)])
    assert after["crate"] == pytest.approx([c / 4 / 100 for c in range(1, 9)])
    for b, x in zip(before["rois"], after["rois"]):
        assert x["net"] == b["net"] and x["gross"] == b["gross"]
        assert x["efficiency"] == 4.0
        assert x["net_eff_sigma"] == pytest.approx(b["net_sigma"] / 4)


def test_changing_livetime_changes_the_rates_and_dead_time(tmp_path):
    a, = _copy(tmp_path, "mini.spe")
    (_p, ev), = _export(_state([_row(a, "2")]))
    before = _snapshot(ev)
    after = _snapshot(_set(ev, "LiveTime", 50))
    assert after["E"] == before["E"] and after["ce"] == before["ce"]
    assert after["rate"] == pytest.approx([c / 50 for c in range(1, 9)])
    assert after["crate"] == pytest.approx([c / 2 / 50 for c in range(1, 9)])
    assert after["dead"] == pytest.approx(100 * (110 - 50) / 110)
    for b, x in zip(before["rois"], after["rois"]):
        assert x["net"] == b["net"]
    # a live time of 0 leaves the rates empty instead of #DIV/0!
    zero = _snapshot(_set(ev, "LiveTime", 0))
    assert set(zero["rate"]) == {""} and set(zero["crate"]) == {""}


def test_changing_an_roi_limit_recalculates_that_roi(tmp_path):
    s = _write_synthetic(str(tmp_path / "syn.spe"))
    (_p, ev), = _export(_state([_row(s)]))
    before = _snapshot(ev)
    ev.wb["ROIs"]["D4"].value = 34                       # ROI 22..38 -> 22..34
    ev = Evaluator(ev.wb)
    after = _snapshot(ev)
    stats = analyze_roi(_synthetic_counts(), 22, 34, koeff=K_SYN, livetime=250)
    got = after["rois"][2]
    for key in ("gross", "background", "net", "net_sigma", "net_rate",
                "centroid_ch", "centroid_kev"):
        assert got[key] == pytest.approx(getattr(stats, key), **TOL), key
    assert got["gross"] != before["rois"][2]["gross"]
    assert after["rois"][:2] == before["rois"][:2]
    assert after["rois"][3:] == before["rois"][3:]
    assert after["E"] == before["E"]
    # Edge channels is an input as well
    ev = _set(ev, "EdgeChannels", 1)
    stats = analyze_roi(_synthetic_counts(), 22, 34, koeff=K_SYN, livetime=250,
                        edge_channels=1)
    assert _roi_row(ev, 2)["background"] == pytest.approx(stats.background, **TOL)


# =========================================================================== #
# driver / GUI / automation / files
# =========================================================================== #
def test_folder_with_umlaut_and_blank_and_no_leftovers(tmp_path):
    folder = tmp_path / "Daten ä ö"
    folder.mkdir()
    a, b = _copy(folder, "mini.spe", "mini2.spe")
    paths = driver.make_xlsx(_state([_row(a), _row(b)]))
    assert paths == [os.path.abspath(str(folder / "mini.xlsx")),
                     os.path.abspath(str(folder / "mini2.xlsx"))]
    assert sorted(os.listdir(str(folder))) == [
        "mini.spe", "mini.xlsx", "mini2.spe", "mini2.xlsx"]
    assert openpyxl.load_workbook(paths[0])["Spectrum"]["C2"].value == 1
    # a second export gets a unique name, the first file is untouched
    again = driver.make_xlsx(_state([_row(a)]))
    assert again == [os.path.abspath(str(folder / "minix.xlsx"))]


def test_a_failing_write_leaves_no_file(tmp_path, monkeypatch):
    folder = tmp_path / "Daten ä"
    folder.mkdir()
    a, = _copy(folder, "mini.spe")

    def broken_save(self, filename):
        with open(filename, "wb") as f:
            f.write(b"PK half a workbook")
        raise OSError("disk full")

    monkeypatch.setattr(openpyxl.Workbook, "save", broken_save)
    with pytest.raises(OSError, match="disk full"):
        driver.make_xlsx(_state([_row(a)]))
    assert os.listdir(str(folder)) == ["mini.spe"]


def test_import_of_export_loads_neither_pandas_nor_openpyxl():
    code = ("import sys, plotspe.core.export, plotspe.core.xlsx_export; "
            "print('pandas' in sys.modules, 'openpyxl' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO,
                         capture_output=True, text=True, check=True)
    assert out.stdout.split() == ["False", "False"]


def test_driver_no_longer_uses_the_csv_detour(tmp_path, monkeypatch):
    from plotspe.core import export
    monkeypatch.setattr(export, "csv_to_xlsx",
                        lambda *a, **k: pytest.fail("csv_to_xlsx called"))
    a, = _copy(tmp_path, "mini.spe")
    driver.make_xlsx(_state([_row(a)]))
    assert sorted(os.listdir(str(tmp_path))) == ["mini.spe", "mini.xlsx"]


def test_auto_to_xlsx_writes_the_formula_workbook_from_the_chn_spe(
        tmp_path, monkeypatch, capsys):
    folder = tmp_path / "Daten ä"
    folder.mkdir()
    shutil.copyfile(os.path.join(FIXTURES, "mini.chn"), str(folder / "mini.CHN"))
    monkeypatch.chdir(tmp_path)
    P.save_config([], [dict(DEFAULTS, automation_var="Auto to xlsx", outputname="out")])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", str(folder / "mini.CHN")])
    P.main()
    assert "Automation error" not in capsys.readouterr().out
    assert sorted(os.listdir(str(folder))) == ["mini.CHN", "mini.spe", "mini.xlsx"]
    ev = Evaluator(openpyxl.load_workbook(str(folder / "mini.xlsx")))
    assert ev.name("File") == str(folder / "mini.spe")
    assert _spec_col(ev, "E") == pytest.approx([float(c) for c in range(1, 9)])


def test_export_xlsx_in_the_window_writes_the_formula_workbook(tmp_path, qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from plotspe.gui_modern import app as app_module
    monkeypatch.setattr(app_module, "theme_qss", lambda dark=True: qapp.styleSheet())
    for box in ("information", "warning", "question"):
        monkeypatch.setattr(QMessageBox, box, staticmethod(
            lambda *a, **k: QMessageBox.StandardButton.Yes))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(
        lambda *a, **k: pytest.fail("error box: %s" % (a[2],))))
    folder = tmp_path / "Daten ä"
    folder.mkdir()
    a, = _copy(folder, "mini.spe")
    win = app_module.ModernWindow(_state([_row(a, "2")]))
    try:
        win._preview_timer.stop()
        win._act_xlsx()
    finally:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    ev = Evaluator(openpyxl.load_workbook(str(folder / "mini.xlsx")))
    assert _spec_col(ev, "E") == pytest.approx([c / 2 for c in range(1, 9)])


def test_16384_channels_in_a_few_seconds(tmp_path):
    spec = xlsx_export.XlsxSpectrum(
        source="big.spe", counts=list(range(16384)), live_time=100, real_time=110,
        efficiency=xlsx_export.XlsxEfficiency(
            "curve", 1.0, (-1.0, 0.3, -0.05, 0.001), 20.0, 80.0),
        rois=[("file", 100, 200)])
    start = time.perf_counter()
    path = xlsx_export.write_spectrum_workbook(spec, str(tmp_path / "big.xlsx"))
    assert time.perf_counter() - start < 20
    ws = openpyxl.load_workbook(path, read_only=True)["Spectrum"]
    assert ws.max_row == 16385
