"""A010 punkt 26: Excel-Mappe.

- Info-Blatt und README versprachen, dass auch LibreOffice beim Öffnen
  rechnet; in der Grundeinstellung tut es das nicht (es nimmt für .xlsx die
  gespeicherten Ergebnisse, openpyxl schreibt keine). Jetzt steht dort, was
  der Benutzer tun muss (Strg+Umschalt+F9 bzw. die Option).
- ``$SPEC_ID`` (und ein unlesbarer ``$DATE_MEA``) mit führendem ``=`` wird als
  Text gespeichert, nicht als Formel.
- Dateirechte wie bei einer normal angelegten Datei (umask) — vorher 0600 von
  der Temp-Datei aus ``tempfile.mkstemp``."""
import os
import stat
import sys
import zipfile

import pytest

openpyxl = pytest.importorskip("openpyxl")

import plotSPE as P  # noqa: E402
from plotspe.core import xlsx_export  # noqa: E402
from plotspe.gui_modern import driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _spe(path, spec_id="probe", date="01/01/2024 00:00:00"):
    lines = ["$SPEC_ID:", spec_id, "$SPEC_REM:", "DET# 1", "$DATE_MEA:", date,
             "$MEAS_TIM:", "100 110", "$DATA:", "0 3", "       1", "       2",
             "       3", "       4", "$ROI:", "0", "$ENER_FIT:", "0 1",
             "$MCA_CAL:", "3", "0 1 0 keV"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return str(path)


def _export(path):
    st = GuiState(rows=[SpectrumRow(file_path=path, color="#0000ff")],
                  settings=dict(P.EXTRA_CONFIG[0], outputname="o"))
    out, = driver.make_xlsx(st)
    return out


def _cell(wb, name):
    sheet, addr = wb.defined_names[name].attr_text.split("!")
    return wb[sheet][addr.replace("$", "")]


@pytest.mark.parametrize("spec_id", ["=Probe 1", "=A1*2", "=SUM(1,2)"])
def test_spec_id_with_a_leading_equal_sign_is_text(tmp_path, spec_id):
    out = _export(_spe(tmp_path / "s.spe", spec_id=spec_id))
    cell = _cell(openpyxl.load_workbook(out), "SpecID")
    assert cell.value == spec_id and cell.data_type == "s"
    with zipfile.ZipFile(out) as z:
        sheet = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "<f>%s</f>" % spec_id[1:] not in sheet


def test_unreadable_date_mea_with_equal_sign_is_text(tmp_path):
    out = _export(_spe(tmp_path / "d.spe", date="=heute"))
    cell = _cell(openpyxl.load_workbook(out), "MeasStart")
    assert cell.value == "=heute" and cell.data_type == "s"


def test_formulas_stay_formulas(tmp_path):
    out = _export(_spe(tmp_path / "f.spe"))
    cell = _cell(openpyxl.load_workbook(out), "DeadTimePct")
    assert cell.data_type == "f" and str(cell.value).startswith("=IF(")


def test_info_sheet_tells_how_libreoffice_recalculates(tmp_path):
    out = _export(_spe(tmp_path / "i.spe"))
    text = "\n".join(str(r[0].value or "") for r in openpyxl.load_workbook(out)["Info"].iter_rows())
    assert "Excel or LibreOffice computes" not in text
    assert "LibreOffice Calc does NOT recalculate on opening by default" in text
    assert "Ctrl+Shift+F9" in text and "Recalculation on File Load" in text


def test_readme_tells_it_too():
    with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
        readme = f.read()
    assert "Excel or LibreOffice computes the values on" not in readme
    assert "Ctrl+Shift+F9" in readme


def test_decay_note_stays_in_the_conventions():
    """With decay columns the decay line goes before the "Note" block (its
    position moved with the longer note)."""
    from datetime import datetime
    from types import SimpleNamespace
    ws = openpyxl.Workbook().active
    spec = SimpleNamespace(source="x.spe", notes=[], decay={0: object()},
                           efficiency=xlsx_export.XlsxEfficiency("scalar", 1.0))
    xlsx_export._info(ws, spec, xlsx_export._Styles(), "v", datetime(2024, 1, 1))
    lines = [str(r[0].value or "") for r in ws.iter_rows()]
    decay = next(i for i, t in enumerate(lines) if t.startswith("- Decay correction"))
    assert lines.index("Conventions") < decay < lines.index("Note")


def test_no_mkstemp_and_no_temp_file_left(tmp_path, monkeypatch):
    """The 0600 came from tempfile.mkstemp: the workbook is saved without it."""
    import tempfile

    def refuse(*a, **k):
        raise AssertionError("mkstemp makes the file 0600")
    monkeypatch.setattr(tempfile, "mkstemp", refuse)
    out = _export(_spe(tmp_path / "m.spe"))
    assert sorted(os.listdir(str(tmp_path))) == ["m.spe", "m.xlsx"]
    assert os.path.basename(out) == "m.xlsx"


def test_permissions_are_those_of_a_normal_new_file(tmp_path):
    out = _export(_spe(tmp_path / "p.spe"))
    plain = tmp_path / "plain.bin"
    with open(plain, "wb"):
        pass
    assert stat.S_IMODE(os.stat(out).st_mode) == stat.S_IMODE(os.stat(plain).st_mode)
