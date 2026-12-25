"""A010 punkt 20: die Spalte "Energy" des CSV-Exports rechnet mit derselben
Kalibrier-Auflösung wie der Plot (Override, Übertrag) — die Count-Spalten
(Effizienzkurve bei E) taten das seit A004 schon. Vorher zeigte ein Override
(5 % steiler) in "Energy" die Datei-Kalibrierung, und eine unkalibrierte
Datei nach einer kalibrierten die Kanalnummer. Ohne Override und ohne
Übertrag bleibt die Datei byte-gleich (Goldens ``csv``/``csv_eff``)."""
import os

import pytest

import plotSPE as P
from plotspe.core.efficiency import EffCurve
from plotspe.core.fsutil import read_text_lines
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key


def _spe(path, n=600, cal="10.0 0.5 0.0", ener_fit=None):
    lines = ["$SPEC_ID:", os.path.basename(path), "$SPEC_REM:", "DET# 1",
             "$DATE_MEA:", "01/01/2024 00:00:00", "$MEAS_TIM:", "100 110",
             "$DATA:", "0 %d" % (n - 1)]
    lines += ["%8d" % (100 + (c % 7)) for c in range(n)]
    lines += ["$ROI:", "0", "$PRESETS:", "Live Time", "100", "0"]
    if ener_fit:
        lines += ["$ENER_FIT:", ener_fit]
    if cal:
        lines += ["$MCA_CAL:", "3", cal + " keV"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return str(path)


def _state(*paths, **extra):
    st = GuiState(rows=[SpectrumRow(file_path=p, color="#0000ff") for p in paths],
                  settings=dict(P.EXTRA_CONFIG[0], outputname="o", eff_var="1"))
    for k, v in extra.items():
        setattr(st, k, v)
    return st


def _rows(csv_path):
    return [l.split() for l in read_text_lines(csv_path) if not l.startswith("#")]


def test_override_is_used_for_the_energy_column(tmp_path):
    src = _spe(tmp_path / "a.spe")
    st = _state(src, energy_cal={user_roi_key(src): [10.0, 0.525, 0.0]})
    driver.csv_export(st)
    rows = _rows(str(tmp_path / "a.csv"))
    assert rows[300][1] == str(round(10.0 + 300 * 0.525, 3))     # 167.5, not 160.0
    assert rows[0][1] == "10.0"


def test_carry_over_reaches_an_uncalibrated_file(tmp_path):
    a = _spe(tmp_path / "a.spe")
    b = _spe(tmp_path / "b.spe", cal=None)
    driver.csv_export(_state(a, b))
    assert _rows(str(tmp_path / "b.csv"))[300][1] == "160.0"     # not "300"


def test_energy_and_efficiency_columns_agree_with_an_override(tmp_path):
    src = _spe(tmp_path / "a.spe")
    curve = EffCurve(coeffs=(-3.0, 0.1), covariance=(), chi2=0.0, ndf=0,
                     e_min_kev=1.0, e_max_kev=1000.0)
    st = _state(src, energy_cal={user_roi_key(src): [10.0, 0.525, 0.0]})
    st.rows[0].eff_mode = "curve"
    st.efficiency_curves = {user_roi_key(src): {"curve": curve.to_dict()}}
    driver.csv_export(st)
    for ch, energy, counts, corrected in _rows(str(tmp_path / "a.csv"))[::97]:
        eps = curve.eval(float(energy))
        assert float(corrected) == pytest.approx(int(counts) / eps, abs=1e-4)


def test_without_override_and_carry_over_unchanged(tmp_path):
    """An uncalibrated first file keeps the integer channel energies ("5",
    not "5.0") and a calibrated one its own values — as before."""
    a = _spe(tmp_path / "a.spe", cal=None)
    b = _spe(tmp_path / "b.spe", ener_fit="1.0 2.0", cal=None)
    driver.csv_export(_state(a, b))
    assert _rows(str(tmp_path / "a.csv"))[5][1] == "5"
    assert _rows(str(tmp_path / "b.csv"))[5][1] == "11.0"
    assert driver.plot_calibrations(_state(a, b), [a, b]) == [None, (1.0, 2.0, 0.0)]


def test_head_line_names_the_plot_calibration_where_it_differs(tmp_path):
    """With an override (or carry-over) the head line says which
    calibration the energy column uses; otherwise it is unchanged."""
    src = _spe(tmp_path / "a.spe")
    driver.csv_export(_state(src, energy_cal={user_roi_key(src): [10.0, 0.525, 0.0]}))
    head = read_text_lines(str(tmp_path / "a.csv"))[0]
    assert head.rstrip("\r\n").endswith(", calibration (plot): 10.0 0.525 0.0")
    plain = _spe(tmp_path / "b.spe")
    driver.csv_export(_state(plain))
    assert "(plot)" not in read_text_lines(str(tmp_path / "b.csv"))[0]
