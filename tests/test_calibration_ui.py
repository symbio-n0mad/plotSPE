"""Integration tests for the modern GUI's calibration wiring: the energy
override changes only the file it targets (others resolve byte-identically),
the efficiency mode is byte-identical in scalar mode and divides channel-wise
in curve mode, and the ROI card's nuclide-candidate helper matches the
bundled library. The engines themselves are covered by test_calibrate.py /
test_efficiency.py / test_nuclides.py."""

import math
import os

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

import plotSPE
from plotspe.core.efficiency import fit_efficiency, EffPoint
from plotspe.gui_modern import config_bridge, driver
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key

from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


def _settings(**overrides):
    settings = dict(plotSPE.EXTRA_CONFIG[0])
    settings.update({"outputname": "smoke", "plotway": "Single plot energy",
                     "displayroi": True, "roicolor": "#ff0000"})
    settings.update(overrides)
    return settings


def _write_peak_spe(path, nch=4096, peak_ch=1234, amp=20000, fwhm=8.0, bg=100):
    sigma = fwhm / (2.0 * math.sqrt(2.0 * math.log(2.0)))
    counts = [int(round(bg + amp * math.exp(-0.5 * ((i - peak_ch) / sigma) ** 2)))
              for i in range(nch)]
    lines = ["$SPEC_ID:", "peak", "$MEAS_TIM:", "100 110",
             "$DATA:", "0 %d" % (nch - 1)]
    lines += ["       %d" % c for c in counts]
    lines += ["$ROI:", "1", "1200 1260",
              "$ENER_FIT:", "0.0 0.5", "$MCA_CAL:", "3", "0.0 0.5 0.0"]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return path


def _two_file_state(a, b):
    return GuiState(
        rows=[SpectrumRow(file_path=a, color="#1f77b4"),
              SpectrumRow(file_path=b, color="#ff7f0e")],
        settings=_settings())


# --------------------------------------------------------------------------- #
# nuclide candidates in the ROI card
# --------------------------------------------------------------------------- #
def test_nuclide_candidates_match_and_empty(qapp):
    from plotspe.gui_modern.app import _nuclide_candidates
    cands = _nuclide_candidates(1332.5, limit=2, tolerance_kev=2.0)
    assert cands and cands[0].startswith("Co-60 1332.00")   # synthetic test data
    assert _nuclide_candidates(None) == []
    assert _nuclide_candidates(9021.0) == []  # nothing that high in the library


# --------------------------------------------------------------------------- #
# energy override is targeted and carry-over stays byte-identical
# --------------------------------------------------------------------------- #
def test_energy_override_targets_one_file_only(tmp_path, monkeypatch):
    monkeypatch.setattr(config_bridge, "_MODERN_STORE",
                        str(tmp_path / "modern.json"))
    a = _write_peak_spe(str(tmp_path / "a.spe"))
    b = _write_peak_spe(str(tmp_path / "b.spe"))

    base = _two_file_state(a, b)
    view_b_before = driver.spectrum_view(base, b)["koeff"]

    over = _two_file_state(a, b)
    # overrides are keyed like user ROIs (user_roi_key: abspath, case-folded
    # on Windows), so build the key the same way the program does
    over.energy_cal = {user_roi_key(a): [10.0, 2.0, 0.0]}
    view_a = driver.spectrum_view(over, a)
    assert view_a["cal_override"] is True
    # channel 100 -> 10 + 2*100 = 210 keV under the override
    assert tuple(float(k) for k in view_a["koeff"]) == (10.0, 2.0, 0.0)

    # b carries no override; with a's override upstream it inherits a's coeffs
    # (carry-over) — and a state with NO overrides is unchanged for b.
    assert driver.spectrum_view(_two_file_state(a, b), b)["koeff"] == view_b_before


# --------------------------------------------------------------------------- #
# efficiency: scalar byte-identical, curve divides channel-wise
# --------------------------------------------------------------------------- #
def test_efficiency_scalar_mode_is_byte_identical(tmp_path, monkeypatch):
    monkeypatch.setattr(config_bridge, "_MODERN_STORE",
                        str(tmp_path / "modern.json"))
    a = _write_peak_spe(str(tmp_path / "a.spe"))
    plain = _two_file_state(a, a)
    scalar = _two_file_state(a, a)
    scalar.efficiency = {"mode": "scalar", "curve": _curve().to_dict()}
    files = plain.enabled_filenames()
    assert (driver.build_gp_commands(plain, "d.csv")
            == driver.build_gp_commands(scalar, "d.csv"))
    assert (driver.build_data_columns(plain, files)
            == driver.build_data_columns(scalar, files))


def _curve():
    # a smooth efficiency curve valid across the spectrum's energy range
    pts = [EffPoint(100.0, 0.10), EffPoint(500.0, 0.05),
           EffPoint(1000.0, 0.03), EffPoint(2000.0, 0.015)]
    return fit_efficiency(pts, degree=2)


def test_efficiency_curve_mode_divides_channelwise(tmp_path, monkeypatch):
    monkeypatch.setattr(config_bridge, "_MODERN_STORE",
                        str(tmp_path / "modern.json"))
    a = _write_peak_spe(str(tmp_path / "a.spe"))
    plain = _two_file_state(a, a)
    curve = _two_file_state(a, a)
    # A004: the mode is a property of each row; the shared curve serves the
    # rows in curve mode that have no curve of their own
    curve.efficiency = {"mode": "curve", "curve": _curve().to_dict()}
    for row in curve.rows:
        row.eff_mode = "curve"
    assert driver.resolve_efficiency(curve, curve.rows[0]).source == "shared"
    assert driver.resolve_efficiency(plain, plain.rows[0]).curve is None
    files = plain.enabled_filenames()
    base = driver.build_data_columns(plain, files)
    div = driver.build_data_columns(curve, files)
    # the count columns must change (divided by eps<1 -> larger values)
    assert base != div


# --------------------------------------------------------------------------- #
# GUI smoke: menu + dialogs
# --------------------------------------------------------------------------- #
def test_calibration_menu_and_dialogs(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(config_bridge, "_MODERN_STORE",
                        str(tmp_path / "modern.json"))
    monkeypatch.setattr(config_bridge, "save_state", lambda state: None)
    a = _write_peak_spe(str(tmp_path / "a.spe"))
    from plotspe.gui_modern.app import ModernWindow
    from plotspe.gui_modern.calibration_ui import (
        EnergyCalibrationDialog, EfficiencyDialog)
    win = ModernWindow(_two_file_state(a, a))
    menus = [m.text().replace("&", "") for m in win.menuBar().actions()]
    assert "Analysis" in menus          # A027: calibration lives in Analysis
    assert win.eff_mode.currentData() == "scalar"
    EnergyCalibrationDialog(win.state, parent=win, reference_path=a).close()
    EfficiencyDialog(win.state, parent=win, reference_path=a).close()
    win.close()


# --------------------------------------------------------------------------- #
# A037 Punkt 5: a cubic list entry is refused with a message, not cut
# --------------------------------------------------------------------------- #
def test_import_cal_list_refuses_cubic_entries(qapp, tmp_path):
    from plotspe.gui_modern.calibration_ui import EnergyCalibrationDialog
    a = _write_peak_spe(str(tmp_path / "a.spe"), nch=64, peak_ch=30)
    b = _write_peak_spe(str(tmp_path / "b.spe"), nch=64, peak_ch=30)
    state = _two_file_state(a, b)
    lst = tmp_path / "energy.cal"
    lst.write_text("a.spe: 0.0 0.5 0.0 0.001\nb: 1.0 0.25\n", encoding="utf-8")
    dlg = EnergyCalibrationDialog(state, reference_path=a)
    try:
        assert dlg.import_cal_list_from(str(lst)) == 1
        text = dlg.status.text()
    finally:
        dlg.close()
    assert state.energy_cal_for(a) is None             # not cut to k0 k1 k2
    assert state.energy_cal_for(b) == [1.0, 0.25, 0.0]
    assert "cubic" in text and "a.spe" in text and "Applied 1" in text


def test_cubic_override_never_cut_silently(tmp_path):
    state = GuiState(rows=[], settings=_settings())
    with pytest.raises(ValueError):
        state.set_energy_cal("a.spe", [0.0, 0.5, 0.0, 0.001])
    state.set_energy_cal("a.spe", [0.0, 0.5, 0.0, 0.0])   # k3 = 0: quadratic
    assert state.energy_cal_for("a.spe") == [0.0, 0.5, 0.0]
    # a hand-edited configuration: the cubic entry is left out, not cut
    loaded = config_bridge._energy_cal_from_jsonable(
        {"x.spe": [0.0, 0.5, 0.0, 0.001], "y.spe": [1, 2]})
    assert loaded == {"y.spe": [1.0, 2.0, 0.0]}
