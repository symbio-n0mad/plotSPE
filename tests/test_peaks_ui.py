"""Integration tests for the peak search + fit wiring in the modern GUI
(driver.detect_peaks / fit_peaks_region, the Peaks menu, PeakFitDialog)."""

import math
import os

import pytest

import plotSPE
from plotspe.core.peaks import PeakFitError
from plotspe.gui_modern import config_bridge, driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


def _write_peak_spe(path, peak_ch=1234, sigma=4.0, amp=20000, bg=100, nch=4096):
    counts = [int(round(bg + amp * math.exp(-0.5 * ((i - peak_ch) / sigma) ** 2)))
              for i in range(nch)]
    lines = ["$SPEC_ID:", "pk", "$MEAS_TIM:", "100 110",
             "$DATA:", "0 %d" % (nch - 1)]
    lines += ["       %d" % c for c in counts]
    lines += ["$ENER_FIT:", "0.0 0.5", "$MCA_CAL:", "3", "0.0 0.5 0.0"]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return path


def _state(path):
    return GuiState(rows=[SpectrumRow(file_path=path, color="#1f77b4")],
                    settings=dict(plotSPE.EXTRA_CONFIG[0]))


def test_driver_detect_and_fit(tmp_path):
    spe = _write_peak_spe(str(tmp_path / "p.spe"))
    st = _state(spe)
    peaks = driver.detect_peaks(st, path=spe)
    assert any(abs(p - 1234) <= 2 for p in peaks)
    fit = driver.fit_peaks_region(st, 1210, 1258, path=spe)
    p = fit["result"].peaks[0]
    assert fit["result"].converged
    assert abs(p.centroid - 1234) < 0.3
    assert abs(p.fwhm - 2.0 * math.sqrt(2 * math.log(2)) * 4.0) < 0.5
    # area = amp * sigma * sqrt(2 pi)
    assert abs(p.area - 20000 * 4.0 * math.sqrt(2 * math.pi)) / p.area < 0.02
    assert fit["calibrated"] and fit["koeff"][1] == 0.5


def test_driver_fit_auto_peak_count(tmp_path):
    spe = _write_peak_spe(str(tmp_path / "p.spe"))
    st = _state(spe)
    # peak_channels=None -> auto-detect inside the window
    fit = driver.fit_peaks_region(st, 1200, 1268, peak_channels=None, path=spe)
    assert len(fit["result"].peaks) == 1
    assert abs(fit["result"].peaks[0].centroid - 1234) < 0.5


def test_peaks_menu_and_find_to_rois(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(config_bridge, "_MODERN_STORE", str(tmp_path / "m.json"))
    monkeypatch.setattr(config_bridge, "save_state", lambda state: None)
    spe = _write_peak_spe(str(tmp_path / "p.spe"))
    from plotspe.gui_modern.app import ModernWindow
    win = ModernWindow(_state(spe))
    win.resize(1180, 760); win.show(); qapp.processEvents()
    win._refresh_preview(); qapp.processEvents()
    # A027: peak functions live in the Analysis menu
    assert "Analysis" in [a.text().replace("&", "") for a in win.menuBar().actions()]
    # find peaks -> creates user ROIs and turns Display ROI on
    win.table.table.selectRow(0)
    win._find_peaks_to_rois()
    rois = win.state.user_rois_for(spe)
    assert rois and any(lo <= 1234 <= hi for lo, hi in rois)
    assert win.displayroi.isChecked()
    win.close()


def test_fit_at_marker_opens_dialog(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(config_bridge, "_MODERN_STORE", str(tmp_path / "m.json"))
    monkeypatch.setattr(config_bridge, "save_state", lambda state: None)
    spe = _write_peak_spe(str(tmp_path / "p.spe"))
    from plotspe.gui_modern.app import ModernWindow
    from plotspe.gui_modern.peaks_ui import PeakFitDialog
    win = ModernWindow(_state(spe))
    win.resize(1180, 760); win.show(); qapp.processEvents()
    win._refresh_preview(); qapp.processEvents()
    win._set_marker(1234)          # marker on the peak
    region = win._marker_fit_region()
    assert region is not None and region[0] <= 1234 <= region[1]
    fit = driver.fit_peaks_region(win.state, *region, path=spe)
    dlg = PeakFitDialog(fit, "t", parent=win)
    assert dlg.windowTitle() == "Peak fit"
    dlg.close(); win.close()


def test_find_peaks_rois_cut_at_the_spectrum_edges(qapp, tmp_path, monkeypatch):
    """A037 Punkt 7: Treffer bei Kanal 2 und 17 eines 20-Kanal-Spektrums ->
    ROIs 0..7 und 12..19 (Mitte +- 5, am Rand begrenzt), wie die Automatik;
    vorher -3..7 und 12..22."""
    monkeypatch.setattr(config_bridge, "_MODERN_STORE", str(tmp_path / "m.json"))
    monkeypatch.setattr(config_bridge, "save_state", lambda state: None)
    spe = _write_peak_spe(str(tmp_path / "p.spe"), peak_ch=10, sigma=1.0, nch=20)
    import plotspe.core.peaks as core_peaks
    monkeypatch.setattr(core_peaks, "find_peaks", lambda counts, **kw: [2, 17])
    st = _state(spe)
    assert driver.detect_peak_rois(st, path=spe) == [(0, 7), (12, 19)]
    from plotspe.gui_modern.app import ModernWindow
    win = ModernWindow(st)
    win.table.table.selectRow(0)
    win._find_peaks_to_rois()
    assert win.state.user_rois_for(spe) == [(0, 7), (12, 19)]
    win.close()
