"""Text and xlsx output of the batch evaluation (A023), frozen as goldens.

The text golden is compared exactly (line ends normalised: the file is
written in text mode, CRLF under Windows); the workbook by its CELL CONTENT
(``tests/golden/batch_eval/*.json``), never by bytes — an .xlsx is a zip
with timestamps. Numbers in the workbook are compared to 1e-9 relative:
the fit's linear algebra may differ in the last bits between platforms.

Re-record (only for an intended change, see docs/DEVGUIDE.md):
``PLOTSPE_CAPTURE_GOLDEN=1 python -m pytest tests/test_batch_eval_output.py``
"""
import json
import os
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from plotspe.core import batch_eval as B
from plotspe.core.fsutil import OutputError

TESTS = Path(__file__).parent
GOLDEN = TESTS / "golden" / "batch_eval"
FIXTURES = TESTS / "fixtures"
CAPTURE = os.environ.get("PLOTSPE_CAPTURE_GOLDEN") == "1"
WHEN = datetime(2026, 11, 24, 12, 0, 0)
VERSION = "test"


def _spectrum(path, peaks, seed, cal="0.0 0.5 0.0", meas="1000 1020",
              rois=(), n=2048):
    ch = np.arange(n, dtype=float)
    lam = 40.0 + 0.005 * ch
    for area, mu, sigma in peaks:
        lam = lam + area / (sigma * np.sqrt(2 * np.pi)) * np.exp(
            -0.5 * ((ch - mu) / sigma) ** 2)
    counts = np.random.default_rng(seed).poisson(lam)
    lines = ["$SPEC_ID:", "golden", "$DATE_MEA:", "11/24/2026 09:30:00",
             "$MEAS_TIM:", meas, "$DATA:", "0 %d" % (n - 1)]
    lines += ["%8d" % c for c in counts]
    lines += ["$ROI:", str(len(rois))] + ["%d %d" % r for r in rois]
    if cal is not None:
        lines += ["$MCA_CAL:", "3", cal + " keV"]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def _inputs(folder):
    a = _spectrum(folder / "a.spe",
                  [(8000.0, 1000.0, 2.0), (3000.0, 1323.6, 2.2),
                   (2500.0, 1500.0, 2.0), (2000.0, 1511.0, 2.0)], seed=41,
                  rois=[(985, 1015), (1480, 1530), (1700, 1720)])
    b = _spectrum(folder / "b.spe", [(5000.0, 1000.0, 2.0)], seed=42,
                  cal=None, meas="0 0", rois=[(985, 1015)])
    c = _spectrum(folder / "c.spe", [(4000.0, 1002.0, 2.0)], seed=43,
                  rois=[])
    return [a, b, c, str(FIXTURES / "peak.spe")]


PEAK_SETTINGS = B.EvalSettings(
    mode="peaks", energies_kev=(28.0, 500.0, 661.7, 750.0, 755.5, 1460.8),
    tolerance_kev=(3.0, 2.0, 2.0, 2.0, 3.0, 2.0), fwhm_kev=2.0)
ROI_SETTINGS = B.EvalSettings(mode="rois", fwhm_kev=2.0)
CASES = {"peaks": PEAK_SETTINGS, "rois": ROI_SETTINGS}


def _rows(tmp_path, case):
    return B.evaluate_files(_inputs(tmp_path), CASES[case])


# --------------------------------------------------------------------------- #
# text
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("case", sorted(CASES))
def test_text_output_matches_the_golden(tmp_path, case):
    out = tmp_path / ("%s.txt" % case)
    B.write_eval_text(_rows(tmp_path, case), str(out), CASES[case],
                      version=VERSION, when=WHEN)
    text = out.read_text(encoding="utf-8")         # universal newlines
    golden = GOLDEN / ("%s.txt" % case)
    if CAPTURE:
        golden.parent.mkdir(parents=True, exist_ok=True)
        golden.write_bytes(text.encode("utf-8"))
    assert text == golden.read_bytes().decode("utf-8")


def test_text_layout(tmp_path):
    rows = _rows(tmp_path, "peaks")
    text = B.eval_text(rows, PEAK_SETTINGS, version=VERSION, when=WHEN)
    lines = text.split("\n")
    assert text.endswith("\n")
    head = [ln for ln in lines if ln.startswith("#")]
    assert head[0] == "# Program: plotSPE test - batch evaluation"
    assert "# Written: 2026-11-24 12:00:00" in head
    assert "# Target energies [keV]: 28, 500, 661.7, 750, 755.5, 1460.8" in head
    assert "# Tolerance [keV]: 3, 2, 2, 2, 3, 2" in head
    table = [ln for ln in lines if ln and not ln.startswith("#")]
    assert table[0].split("\t") == [h for h, _, _ in B.COLUMNS]
    assert len(table) == 1 + len(rows)
    for ln in table:
        assert len(ln.split("\t")) == len(B.COLUMNS)


def test_text_numbers():
    f = B.format_value
    assert (f(2.5, "count"), f(3.5, "count"), f(-1.5, "count")) == ("2", "4", "-2")
    assert f(1234.5678, "kev") == "1234.568"
    assert f(1001.234, "ch") == "1001.23"
    assert f(0.000123456, "rate") == "0.0001235"
    assert f(12.3456, "rate") == "12.35"
    assert f(79204.72, "time") == "79204.72"
    assert f(datetime(2024, 3, 3, 8, 0), "date") == "2024-03-03 08:00:00"
    assert f(None, "count") == "" and f(float("nan"), "kev") == ""
    assert f("a\tb\nc", "text") == "a b c"
    assert f(7, "int") == "7"


def test_text_is_not_overwritten(tmp_path):
    out = tmp_path / "r.txt"
    out.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        B.write_eval_text([], str(out), PEAK_SETTINGS)
    assert out.read_text(encoding="utf-8") == "keep"
    B.write_eval_text([], str(out), PEAK_SETTINGS, overwrite=True)
    assert out.read_text(encoding="utf-8").startswith("# Program: plotSPE")


def test_text_write_error_names_the_path(tmp_path):
    target = tmp_path / "missing" / "r.txt"
    with pytest.raises(OutputError) as exc:
        B.write_eval_text([], str(target), PEAK_SETTINGS)
    assert str(target.parent) in str(exc.value)
    assert not target.exists()


# --------------------------------------------------------------------------- #
# xlsx (compared by cell content)
# --------------------------------------------------------------------------- #
def _sheet_content(ws):
    out = []
    for row in ws.iter_rows():
        values = []
        for cell in row:
            v = cell.value
            if isinstance(v, datetime):
                v = {"datetime": v.isoformat()}
            values.append(v)
        while values and values[-1] is None:
            values.pop()
        out.append(values)
    return out


def _workbook_content(path):
    from openpyxl import load_workbook
    wb = load_workbook(path)
    res = wb[B.RESULTS_SHEET]
    return {
        "sheets": wb.sheetnames,
        "Results": _sheet_content(res),
        "Parameters": _sheet_content(wb[B.PARAMETERS_SHEET]),
        "freeze_panes": res.freeze_panes,
        "auto_filter": res.auto_filter.ref,
        # per column: the format of its first filled data cell
        "number_formats": [next((c.number_format for c in col[1:]
                                 if c.value is not None), None)
                           for col in res.iter_cols()],
    }


def _assert_same(actual, expected, where="workbook"):
    if isinstance(expected, float) or isinstance(actual, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), where
        assert actual == pytest.approx(expected, rel=1e-9, abs=1e-12), where
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), where
        for i, (a, e) in enumerate(zip(actual, expected)):
            _assert_same(a, e, "%s[%d]" % (where, i))
    elif isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), where
        for k in expected:
            _assert_same(actual[k], expected[k], "%s.%s" % (where, k))
    else:
        assert actual == expected, where


def _dump(content):
    """JSON with one line per sheet row (readable diffs)."""
    def one(v):
        return json.dumps(v, ensure_ascii=False)
    parts = []
    for key, value in content.items():
        if key in ("Results", "Parameters"):
            inner = ",\n".join("  " + one(r) for r in value)
            parts.append(' %s: [\n%s\n ]' % (one(key), inner))
        else:
            parts.append(" %s: %s" % (one(key), one(value)))
    return "{\n" + ",\n".join(parts) + "\n}\n"


@pytest.mark.parametrize("case", sorted(CASES))
def test_xlsx_output_matches_the_golden(tmp_path, case):
    out = tmp_path / ("%s.xlsx" % case)
    B.write_eval_xlsx(_rows(tmp_path, case), str(out), CASES[case],
                      version=VERSION, when=WHEN)
    content = json.loads(json.dumps(_workbook_content(str(out))))
    golden = GOLDEN / ("%s.xlsx.json" % case)
    if CAPTURE:
        golden.write_text(_dump(content), encoding="utf-8")
    _assert_same(content, json.loads(golden.read_text(encoding="utf-8")))


def test_xlsx_cells_are_numbers_and_match_the_rows(tmp_path):
    from openpyxl import load_workbook
    rows = _rows(tmp_path, "peaks")
    out = tmp_path / "r.xlsx"
    B.write_eval_xlsx(rows, str(out), PEAK_SETTINGS, version=VERSION, when=WHEN)
    ws = load_workbook(str(out))[B.RESULTS_SHEET]
    heads = [c.value for c in ws[1]]
    assert heads == [h for h, _, _ in B.COLUMNS]
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref == "A1:AF%d" % (len(rows) + 1)
    col = {name: i + 1 for i, (_, name, _) in enumerate(B.COLUMNS)}
    checked = 0
    for r, row in enumerate(rows, start=2):
        for name in ("net", "net_sigma", "net_rate", "fit_area", "centroid_kev",
                     "lo", "live_time"):
            value = ws.cell(row=r, column=col[name]).value
            expected = getattr(row, name)
            if expected is None:
                assert value is None
            else:
                # openpyxl writes 16 significant digits (Excel keeps 15)
                assert isinstance(value, (int, float))
                assert value == pytest.approx(expected, rel=1e-15)
                checked += 1
        assert ws.cell(row=r, column=col["status"]).value == row.status
        start = ws.cell(row=r, column=col["start"]).value
        assert start == row.start
    assert checked > 20


def test_xlsx_is_not_overwritten(tmp_path):
    out = tmp_path / "r.xlsx"
    out.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        B.write_eval_xlsx([], str(out), PEAK_SETTINGS)
    assert out.read_bytes() == b"keep"
    B.write_eval_xlsx([], str(out), PEAK_SETTINGS, overwrite=True)
    from openpyxl import load_workbook
    assert load_workbook(str(out)).sheetnames == ["Results", "Parameters"]
    assert not [p for p in os.listdir(tmp_path) if p.endswith(".part")]
