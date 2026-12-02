"""Offscreen smoke tests for the Maestro/GammaVision-style preview
interactivity of the modern GUI: marker (click + keyboard), marker info line,
x/y zoom keys, full-spectrum inset (navigate/move/resize/persist), fullscreen
mode, the F5 -> Ctrl+Shift+R menu remap, the ROI value card and the
no-horizontal-scroll left panel. Everything runs on the offscreen Qt platform
and drives the real window through Qt events."""

import os
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import Qt, QEvent, QPoint, QPointF
from PySide6.QtGui import QAction, QImage, QKeyEvent, QKeySequence, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea

import plotSPE
from plotspe.core.roi_stats import channel_to_kev
from plotspe.gui_modern import config_bridge, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")

MINI = os.path.join(FIXTURES, "mini.spe")
MINI2 = os.path.join(FIXTURES, "mini2.spe")


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


def _settings(**overrides):
    settings = dict(plotSPE.EXTRA_CONFIG[0])
    settings.update({"outputname": "smoke", "plotway": "Single plot energy",
                     "displayroi": True, "roicolor": "#ff0000"})
    settings.update(overrides)
    return settings


def _mini_state(**overrides):
    return GuiState(rows=[SpectrumRow(file_path=MINI, color="#0000ff"),
                          SpectrumRow(file_path=MINI2, color="#00aa00")],
                    settings=_settings(**overrides))


def _write_big_spe(path, nch=4096, peak_ch=1234, peak=15201, calibrated=True):
    """A synthetic wide spectrum: flat 100 counts with one tall peak, two
    ROIs, and (optionally) a k1=0.5 calibration."""
    counts = [100] * nch
    counts[peak_ch] = peak
    lines = ["$SPEC_ID:", "big", "$SPEC_REM:", "DET# 1",
             "$DATE_MEA:", "01/01/2024 00:00:00",
             "$MEAS_TIM:", "100 110",
             "$DATA:", "0 %d" % (nch - 1)]
    lines += ["       %d" % c for c in counts]
    lines += ["$ROI:", "2", "1200 1260", "2000 2100",
              "$PRESETS:", "Live Time", "100", "0"]
    if calibrated:
        lines += ["$ENER_FIT:", "0.0 0.5",
                  "$MCA_CAL:", "3", "0.0 0.5 0.0",
                  "$SHAPE_CAL:", "3", "1.0 0.0 0.0"]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return path


def _big_state(path, **overrides):
    return GuiState(rows=[SpectrumRow(file_path=path, color="#0000ff")],
                    settings=_settings(**overrides))


@pytest.fixture
def make_win(qapp, tmp_path, monkeypatch):
    """Factory building a shown ModernWindow with a rendered preview; the
    modern store and cwd point into tmp_path and the shared plotConfig.json
    is never written."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config_bridge, "_MODERN_STORE",
                        str(tmp_path / "modern.json"))
    monkeypatch.setattr(config_bridge, "save_state", lambda state: None)
    created = []

    def make(state=None):
        from plotspe.gui_modern.app import ModernWindow
        win = ModernWindow(state if state is not None else _mini_state())
        win.resize(1180, 760)
        win.show()
        qapp.processEvents()
        win._refresh_preview()
        qapp.processEvents()
        created.append(win)
        return win

    yield make
    for win in created:
        if win._fullscreen_win is not None:
            win._exit_fullscreen()
        win._preview_timer.stop()
        win.close()
        # A029: really delete the window. A closed window stays alive, and
        # every later qapp.setStyleSheet() re-polishes all of them — the
        # key-bar tests of test_wheel_zoom took ~270 s each in the suite.
        win.deleteLater()
    qapp.processEvents()
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def _label_pos_of_channel(win, ch):
    """Preview-label point over channel ``ch`` (mid plot height) — the
    inverse of the window's click mapping, computed independently."""
    m = win._preview_map
    ref = win._marker_ref
    x = float(ch) if win._channels_mode() else channel_to_kev(ch, ref["koeff"])
    px = m.px_of(x)
    py = (m.top + m.bottom) / 2.0
    pm = win.preview_label.pixmap()
    dpr = pm.devicePixelRatio() or 1.0
    disp_w = pm.width() / dpr
    disp_h = pm.height() / dpr
    lx = (win.preview_label.width() - disp_w) / 2.0 \
        + px * disp_w / win._preview_src.width()
    ly = (win.preview_label.height() - disp_h) / 2.0 \
        + py * disp_h / win._preview_src.height()
    return QPoint(round(lx), round(ly))


def _click_channel(win, ch):
    QTest.mouseClick(win.preview_label, Qt.LeftButton, Qt.NoModifier,
                     _label_pos_of_channel(win, ch))


def _key(win, key, mod=Qt.NoModifier):
    QTest.keyClick(win.preview_label, key, mod)


def _drag(widget, from_local, delta):
    """Synthesize a press-move-release drag on ``widget`` (QTest.mouseMove
    does not deliver buttoned moves on the offscreen platform)."""
    start_local = QPointF(from_local)
    start_global = widget.mapToGlobal(start_local)
    end_global = start_global + QPointF(*delta)
    app = QApplication.instance()
    app.sendEvent(widget, QMouseEvent(
        QEvent.MouseButtonPress, start_local, start_local, start_global,
        Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
    app.sendEvent(widget, QMouseEvent(
        QEvent.MouseMove, start_local, start_local, end_global,
        Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
    app.sendEvent(widget, QMouseEvent(
        QEvent.MouseButtonRelease, start_local, start_local, end_global,
        Qt.LeftButton, Qt.NoButton, Qt.NoModifier))


# --------------------------------------------------------------------------- #
# A: marker — click, overlay geometry, resize robustness
# --------------------------------------------------------------------------- #
def test_click_sets_marker_energy_mode(make_win):
    win = make_win()
    assert win._marker_ch == 0  # marker exists from the start
    for ch in (0, 3, 7):
        _click_channel(win, ch)
        assert win._marker_ch == ch
    geo = win._marker_line_geometry()
    assert geo is not None
    x, y1, y2 = geo
    assert abs(x - _label_pos_of_channel(win, 7).x()) < 2
    assert y2 > y1  # spans the plot height, top to bottom


def test_click_sets_marker_channels_mode(make_win):
    win = make_win(_mini_state(plotway="Single plot channels"))
    for ch in (0, 6):
        _click_channel(win, ch)
        assert win._marker_ch == ch


def test_marker_mapping_survives_resize(make_win, qapp):
    win = make_win()
    win.resize(900, 700)
    qapp.processEvents()
    _click_channel(win, 5)
    assert win._marker_ch == 5
    x, y1, y2 = win._marker_line_geometry()
    assert abs(x - _label_pos_of_channel(win, 5).x()) < 2
    assert 0 <= y1 < y2 <= win.preview_label.height()


def test_click_no_longer_toggles_roi_highlight(make_win):
    win = make_win()
    _click_channel(win, 3)  # channel 3 lies inside mini.spe's first ROI
    assert win._roi_highlight is None
    assert win._marker_ch == 3


# --------------------------------------------------------------------------- #
# B: marker info line
# --------------------------------------------------------------------------- #
def test_marker_info_format_calibrated(make_win):
    win = make_win()
    _click_channel(win, 3)
    assert win.marker_info.text() == "Marker: 3  3.00 keV  4 Cnts"


def test_marker_info_grouping(make_win, tmp_path):
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big))
    win._set_marker(1234, ensure_visible=False)
    assert win.marker_info.text() == "Marker: 1,234  617.00 keV  15,201 Cnts"


def test_marker_info_uncalibrated_has_no_energy(make_win, tmp_path):
    raw = _write_big_spe(str(tmp_path / "raw.spe"), calibrated=False)
    win = make_win(_big_state(raw))
    win._set_marker(1234, ensure_visible=False)
    assert win.marker_info.text() == "Marker: 1,234  15,201 Cnts"


def test_reference_spectrum_follows_table_selection(make_win, qapp):
    win = make_win()
    win.table.table.selectRow(1)
    qapp.processEvents()
    assert win._marker_ref["path"] == MINI2
    win._set_marker(1, ensure_visible=False)
    # mini2's own calibration (k1=2) applies through the carry-over
    assert win.marker_info.text() == "Marker: 1  2.00 keV  7 Cnts"


# --------------------------------------------------------------------------- #
# C: keyboard
# --------------------------------------------------------------------------- #
def test_arrows_home_end(make_win):
    win = make_win()
    _key(win, Qt.Key_Right)
    assert win._marker_ch == 1
    _key(win, Qt.Key_Left)
    _key(win, Qt.Key_Left)          # clamped at 0
    assert win._marker_ch == 0
    _key(win, Qt.Key_End)
    assert win._marker_ch == 7
    _key(win, Qt.Key_Right)         # clamped at the last channel
    assert win._marker_ch == 7
    _key(win, Qt.Key_Home)
    assert win._marker_ch == 0


def test_page_keys_step_sixteenth_of_window(make_win, tmp_path):
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big, plotway="Single plot channels"))
    lo, hi, _ = win._visible_channel_span()
    step = max(1, round((hi - lo) / 16.0))
    _key(win, Qt.Key_PageUp)
    assert win._marker_ch == step
    _key(win, Qt.Key_PageDown)
    assert win._marker_ch == 0
    win.xr1.setText("1000")
    win.xr2.setText("1512")
    win._set_marker(1200, ensure_visible=False)
    _key(win, Qt.Key_PageUp)
    assert win._marker_ch == 1200 + 32


def test_marker_pans_view_at_window_edge(make_win, tmp_path):
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("0")
    win.xr2.setText("1000")
    win._set_marker(1000, ensure_visible=False)
    _key(win, Qt.Key_Right)
    assert win._marker_ch == 1001
    assert (win.xr1.text(), win.xr2.text()) == ("501", "1501")


def test_pan_and_zoom_convert_kev_fields_in_energy_mode(make_win, tmp_path):
    big = _write_big_spe(str(tmp_path / "big.spe"))  # E = 0.5 * channel
    win = make_win(_big_state(big, plotway="Single plot energy"))
    win.xr1.setText("0")
    win.xr2.setText("500")           # keV -> channels 0..1000
    win._set_marker(1000, ensure_visible=False)
    _key(win, Qt.Key_Right)          # pan: centre on channel 1001
    assert win._marker_ch == 1001
    assert (win.xr1.text(), win.xr2.text()) == ("250.5", "750.5")
    _key(win, Qt.Key_Plus)           # halve around the marker, in keV
    lo, hi = float(win.xr1.text()), float(win.xr2.text())
    assert abs((lo + hi) / 2.0 - 1001 * 0.5) < 0.01
    assert abs((hi - lo) - 500 * 0.5) < 0.01


def test_shift_arrows_jump_between_rois(make_win, tmp_path):
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big, plotway="Single plot channels"))
    _key(win, Qt.Key_Right, Qt.ShiftModifier)
    assert win._marker_ch == 1200    # start of next ROI
    _key(win, Qt.Key_Right, Qt.ShiftModifier)
    assert win._marker_ch == 2000
    _key(win, Qt.Key_Right, Qt.ShiftModifier)
    assert win._marker_ch == 2000    # no further ROI
    _key(win, Qt.Key_Left, Qt.ShiftModifier)
    assert win._marker_ch == 1260    # end of previous ROI


def test_y_scale_halve_double_with_bounds(make_win):
    win = make_win()
    _key(win, Qt.Key_F5)             # empty field -> power-of-two base 32, x2
    assert win.yr2.text() == "64"
    _key(win, Qt.Key_Down)           # Down == F5
    assert win.yr2.text() == "128"
    _key(win, Qt.Key_Up)             # Up == F6
    assert win.yr2.text() == "64"
    win.yr2.setText("32")
    _key(win, Qt.Key_F6)
    assert win.yr2.text() == "32"    # lower bound
    win.yr2.setText(str(2 ** 30))
    _key(win, Qt.Key_F5)
    assert win.yr2.text() == str(2 ** 30)  # upper bound
    assert win.yr1.text() == ""      # yrange min is never touched


def test_x_zoom_in_out_and_full_view(make_win, tmp_path):
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("0")
    win.xr2.setText("4095")
    win._set_marker(1000, ensure_visible=False)
    _key(win, Qt.Key_Plus)           # halve, centred on the marker, clamped
    assert (win.xr1.text(), win.xr2.text()) == ("0", "2048")
    _key(win, Qt.Key_F7)             # double, clamped to 0..last
    assert (win.xr1.text(), win.xr2.text()) == ("0", "4095")
    _key(win, Qt.Key_F8)             # F8 == +
    assert (win.xr1.text(), win.xr2.text()) == ("0", "2048")
    _key(win, Qt.Key_F7, Qt.AltModifier)  # Alt+F7: full view
    assert (win.xr1.text(), win.xr2.text(),
            win.yr1.text(), win.yr2.text()) == ("", "", "", "")


def test_keypad_center_slash_asterisk(make_win, tmp_path):
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("0")
    win.xr2.setText("1023")
    win._set_marker(2000, ensure_visible=False)
    _key(win, Qt.Key_5)              # center on the marker, width kept
    lo, hi = float(win.xr1.text()), float(win.xr2.text())
    assert abs((lo + hi) / 2.0 - 2000) <= 1
    assert abs((hi - lo) - 1023) <= 1
    assert not win.logscale.isChecked()
    _key(win, Qt.Key_Slash)
    assert win.logscale.isChecked()
    _key(win, Qt.Key_Asterisk)       # auto: log off, max of VISIBLE counts
    assert not win.logscale.isChecked()
    assert win.yr2.text() == "105"   # peak is outside the window: 100 * 1.05
    _key(win, Qt.Key_F7, Qt.AltModifier)
    _key(win, Qt.Key_Asterisk)       # full view includes the peak
    assert win.yr2.text() == str(round(15201 * 1.05))


# --------------------------------------------------------------------------- #
# Shortcut remap: F5..F8 belong to the preview
# --------------------------------------------------------------------------- #
def test_menu_refresh_uses_ctrl_shift_r_and_fkeys_are_free(make_win):
    win = make_win()
    actions = win.findChildren(QAction)
    refresh = [a for a in actions if a.text() == "Refresh preview"]
    assert len(refresh) == 1
    assert QKeySequence("Ctrl+Shift+R") in refresh[0].shortcuts()
    taken = {QKeySequence(k).toString()
             for a in actions for k in a.shortcuts()}
    for fkey in ("F5", "F6", "F7", "F8", "F9"):
        assert fkey not in taken


# --------------------------------------------------------------------------- #
# D: full-spectrum inset
# --------------------------------------------------------------------------- #
def test_inset_visible_with_default_placement(make_win):
    win = make_win()
    inset = win.spectrum_inset
    assert inset.isVisible()
    # default: top-right INSIDE the plot area (clear of the axis labels)
    ox, oy, sx, sy = win._pixmap_geometry()
    m = win._preview_map
    plot_right = ox + m.right * sx
    plot_top = oy + m.top * sy
    assert abs(inset.geometry().right() - (plot_right - 2)) <= 2
    assert abs(inset.geometry().top() - (plot_top + 2)) <= 2


def test_inset_click_navigates(make_win, tmp_path):
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("0")
    win.xr2.setText("1023")
    inset = win.spectrum_inset
    pt = QPoint(round(inset._x_of_channel(2047)),
                round(inset._plot_rect().center().y()))
    expected = inset._channel_at_x(pt.x())
    QTest.mouseClick(inset, Qt.LeftButton, Qt.NoModifier, pt)
    lo, hi = float(win.xr1.text()), float(win.xr2.text())
    assert abs((lo + hi) / 2.0 - expected) <= 1
    assert abs((hi - lo) - 1023) <= 1


def test_inset_pinned_top_right_resize_persists_size(make_win, qapp):
    win = make_win()
    inset = win.spectrum_inset
    before = inset.geometry()
    # the inset is pinned to the plot's top-right corner: a move-drag snaps
    # back (position is not user-controllable), only the SIZE is remembered
    _drag(inset, QPoint(before.width() // 2, 5), (-40, 25))  # try to move
    assert inset.geometry() == before                         # snapped back
    # pinned top-right, so grow from the bottom-LEFT corner (leftwards/down)
    _drag(inset, QPoint(3, before.height() - 3), (-30, 18))
    resized = inset.geometry()
    assert (resized.width(), resized.height()) == (before.width() + 30,
                                                   before.height() + 18)
    # still flush in the top-right corner, and only the size is persisted
    assert resized.right() == before.right()
    assert config_bridge.get_ui_pref("inset_size") == [
        resized.width(), resized.height()]


# --------------------------------------------------------------------------- #
# E: fullscreen
# --------------------------------------------------------------------------- #
def test_fullscreen_roundtrip_button_f11_esc(make_win, qapp):
    from plotspe.gui_modern.app import PREVIEW_SHORTCUTS
    win = make_win()
    QTest.mouseClick(win.fullscreen_btn, Qt.LeftButton)
    qapp.processEvents()
    fs = win._fullscreen_win
    assert fs is not None
    assert win.preview_unit.window() is fs
    # the hint bar is rich text now; every shortcut key + description appears
    hint = fs.hint_label.text().replace("\u2060", "")  # word joiners (A017)
    for key, desc in PREVIEW_SHORTCUTS:
        assert key in hint and desc in hint
    # marker keys and overlay keep working in fullscreen
    _key(win, Qt.Key_Right)
    assert win._marker_ch == 1
    assert win._marker_line_geometry() is not None
    _key(win, Qt.Key_Escape)
    qapp.processEvents()
    assert win._fullscreen_win is None
    assert win.preview_unit.window() is win
    # F11 enters, the button leaves
    _key(win, Qt.Key_F11)
    qapp.processEvents()
    assert win._fullscreen_win is not None
    QTest.mouseClick(win.fullscreen_btn, Qt.LeftButton)
    qapp.processEvents()
    assert win._fullscreen_win is None
    assert win.preview_unit.window() is win


def test_fullscreen_esc_closes_popup_first(make_win, qapp):
    win = make_win()
    win._toggle_fullscreen()
    qapp.processEvents()
    QTest.mouseDClick(win.preview_label, Qt.LeftButton, Qt.NoModifier,
                      _label_pos_of_channel(win, 3))
    qapp.processEvents()
    assert win._roi_popup is not None and win._roi_popup.isVisible()
    _key(win, Qt.Key_Escape)
    assert not win._roi_popup.isVisible()
    assert win._fullscreen_win is not None  # popup went first, still fullscreen
    _key(win, Qt.Key_Escape)
    qapp.processEvents()
    assert win._fullscreen_win is None


# --------------------------------------------------------------------------- #
# ROI value card: intact, centroid leads
# --------------------------------------------------------------------------- #
def test_roi_double_click_popup_intact_and_centroid_first(make_win, qapp):
    win = make_win()
    QTest.mouseDClick(win.preview_label, Qt.LeftButton, Qt.NoModifier,
                      _label_pos_of_channel(win, 3))
    qapp.processEvents()
    popup = win._roi_popup
    assert popup is not None and popup.isVisible()
    labels = [p[0] for p in popup.pairs]
    assert labels == ["Centroid [keV]", "Range [ch]", "Range [keV]", "Gross",
                      "Background", "Net ± σ", "Net/ε ± σ/ε", "FWHM",
                      "Net rate [1/s]"]
    primary = [w for w in popup.findChildren(type(win.marker_info))
               if w.property("roiPopupRole") == "primary"]
    assert len(primary) == 1
    assert primary[0].text() == popup.pairs[0][1]


# --------------------------------------------------------------------------- #
# F: renderer untouched — identical state, identical PNG
# --------------------------------------------------------------------------- #
def test_preview_png_byte_identical_for_identical_state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = _mini_state()
    png1 = plotting.render_preview_png(state)
    with open(png1, "rb") as f:
        first = f.read()
    png2 = plotting.render_preview_png(state)
    with open(png2, "rb") as f:
        second = f.read()
    assert first == second


# --------------------------------------------------------------------------- #
# G: click mapping == marker painting (shared geometry), HiDPI scale 1 and 2
# --------------------------------------------------------------------------- #
_SCALE_SCRIPT = r"""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
repo, tmp, factor = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, repo)
os.chdir(tmp)
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
app = QApplication([])
from plotspe.gui_modern import config_bridge
config_bridge._MODERN_STORE = os.path.join(tmp, "modern.json")
config_bridge.save_state = lambda state: None
from tests.test_preview_interaction import (
    _write_big_spe, _big_state, _label_pos_of_channel)
from plotspe.gui_modern.app import ModernWindow

big = _write_big_spe(os.path.join(tmp, "big.spe"))
win = ModernWindow(_big_state(big, plotway="Single plot channels"))
win.resize(1180, 760)
win.show(); app.processEvents()
win._refresh_preview(); app.processEvents()
assert win.preview_label.devicePixelRatioF() == float(factor)

m = win._preview_map
ox, oy, sx, sy = win._pixmap_geometry()
ch_per_px = (m.x_max - m.x_min) / ((m.right - m.left) * sx)
for ch in (100, 1234, 2000, 3500):
    pos = _label_pos_of_channel(win, ch)
    QTest.mouseClick(win.preview_label, Qt.LeftButton, Qt.NoModifier, pos)
    assert abs(win._marker_ch - ch) <= ch_per_px / 2 + 1, (factor, ch, win._marker_ch)
    x, y1, y2 = win._marker_line_geometry()
    assert abs(x - pos.x()) <= 1.5, (factor, ch, x, pos.x())
print("OK")
"""


@pytest.mark.parametrize("factor", ["1", "2"])
def test_click_paint_roundtrip_at_scale(tmp_path, factor):
    """A synthetic click at a known data position must land the marker on
    that channel AND paint the line exactly at the clicked x — with the
    device pixel ratio forced to 1 and to 2 (Retina simulation). Runs in a
    subprocess because QT_SCALE_FACTOR is read at QApplication creation."""
    env = dict(os.environ, QT_SCALE_FACTOR=factor)
    proc = subprocess.run(
        [sys.executable, "-c", _SCALE_SCRIPT, REPO, str(tmp_path), factor],
        env=env, capture_output=True, text=True, cwd=REPO, timeout=120)
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "OK" in proc.stdout


def test_click_beyond_data_end_snaps_marker_to_last_channel(make_win, tmp_path):
    """gnuplot's autoscale extends the x axis past the last channel; a click
    into that dead zone snaps the marker to the data end (the painted line
    then deliberately sits LEFT of the click — there is no data there)."""
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big, plotway="Single plot channels"))
    m = win._preview_map
    last = len(win._marker_ref["counts"]) - 1
    if m.x_max <= last + 1:
        pytest.skip("axis was not autoextended beyond the data")
    ox, oy, sx, sy = win._pixmap_geometry()
    lx = ox + m.px_of((last + m.x_max) / 2.0) * sx
    ly = oy + ((m.top + m.bottom) / 2.0) * sy
    QTest.mouseClick(win.preview_label, Qt.LeftButton, Qt.NoModifier,
                     QPoint(round(lx), round(ly)))
    assert win._marker_ch == last
    x, _, _ = win._marker_line_geometry()
    assert x < lx - 2


# --------------------------------------------------------------------------- #
# H: layout stability — constant label size hints, activation roundtrip
# --------------------------------------------------------------------------- #
def test_preview_label_size_hints_do_not_track_pixmap(make_win, qapp):
    win = make_win()
    lbl = win.preview_label
    hints = (lbl.sizeHint(), lbl.minimumSizeHint())
    win.resize(1500, 900)
    qapp.processEvents()
    win._refresh_preview()
    qapp.processEvents()
    assert (lbl.sizeHint(), lbl.minimumSizeHint()) == hints
    assert lbl.minimumSizeHint().width() < lbl.pixmap().width()
    # ...so the window lays out cleanly again at its original size and the
    # right panel (with the ⛶ button) stays inside the visible window
    win.resize(1180, 760)
    qapp.processEvents()
    right = win._splitter.widget(1)
    assert right.geometry().right() < win.width()
    btn_right = (win.fullscreen_btn.mapTo(win, QPoint(0, 0)).x()
                 + win.fullscreen_btn.width())
    assert btn_right <= win.width()


def test_layout_and_scaling_survive_deactivate_activate(make_win, qapp):
    win = make_win()
    before = (win._splitter.sizes(), win.preview_label.size(),
              win.preview_label.pixmap().size(),
              win.spectrum_inset.geometry())
    for et in (QEvent.WindowDeactivate, QEvent.ApplicationDeactivate,
               QEvent.ApplicationStateChange):
        qapp.sendEvent(win, QEvent(et))
    qapp.processEvents()
    for et in (QEvent.ApplicationActivate, QEvent.WindowActivate,
               QEvent.ApplicationStateChange):
        qapp.sendEvent(win, QEvent(et))
    qapp.processEvents()
    after = (win._splitter.sizes(), win.preview_label.size(),
             win.preview_label.pixmap().size(),
             win.spectrum_inset.geometry())
    assert after == before


def _wait_for(condition, timeout=30.0):
    """Let the event loop run in short steps until *condition* holds (wait
    for the event, not a fixed time — as in test_feinschliff, A016)."""
    import time
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            return False
        QTest.qWait(10)
    return True


def test_marker_line_keeps_its_height_without_marker(qapp, tmp_path, monkeypatch):
    """Clearing the marker must not change the marker line's height: on
    Windows an empty QLabel is 2 px taller than one with text, which nudged
    the whole preview layout on every marker set/clear.

    Load-proof (A018): the window starts its 400 ms preview
    debounce on construction; under load the start-up render came before
    the first look and the marker was already there. The timer is stopped
    (the render is the test's own step), the test waits for the shown
    window instead of a single event pass."""
    from plotspe.gui_modern.app import ModernWindow
    monkeypatch.chdir(tmp_path)
    win = ModernWindow(_mini_state())
    try:
        win._preview_timer.stop()
        win.resize(1180, 760)
        win.show()
        assert _wait_for(lambda: win.isVisible()
                         and win.marker_info.isVisible())
        win._preview_timer.stop()
        qapp.processEvents()
        assert not win.marker_info.text().strip()      # no marker yet
        without_marker = win.marker_info.sizeHint().height()
        win._refresh_preview()
        assert _wait_for(
            lambda: win.marker_info.text().startswith("Marker:"))
        assert win.marker_info.sizeHint().height() == without_marker
        win._marker_ch = None
        win._update_marker_info()
        assert not win.marker_info.text().strip()
        assert win.marker_info.sizeHint().height() == without_marker
    finally:
        win._preview_timer.stop()
        win.close()
        qapp.processEvents()


def test_fullscreen_exit_rescales_pixmap_to_label(make_win, qapp):
    win = make_win()
    win._toggle_fullscreen()
    qapp.processEvents()
    win._exit_fullscreen()
    qapp.processEvents()
    lbl = win.preview_label
    pm = lbl.pixmap()
    dpr = pm.devicePixelRatio() or 1.0
    assert pm.width() / dpr <= lbl.width()
    assert pm.height() / dpr <= lbl.height()


# --------------------------------------------------------------------------- #
# I: the ⛶ button stays clickable above the (draggable) inset
# --------------------------------------------------------------------------- #
def test_fullscreen_button_stays_above_inset(make_win, qapp):
    win = make_win()
    btn = win.fullscreen_btn
    cont = win.preview_container
    # park the inset over the button (users drag it into the calm
    # bottom-right corner), then let a marker sync re-raise the overlays
    win.spectrum_inset.setGeometry(cont.width() - 230, cont.height() - 130,
                                   220, 120)
    win._sync_marker()
    qapp.processEvents()
    assert win.spectrum_inset.geometry().contains(btn.geometry())
    assert cont.childAt(btn.geometry().center()) is btn
    QTest.mouseClick(btn, Qt.LeftButton)
    qapp.processEvents()
    assert win._fullscreen_win is not None
    win._exit_fullscreen()
    qapp.processEvents()


# --------------------------------------------------------------------------- #
# J: grid — active in the preview script and actually visible in the render
# --------------------------------------------------------------------------- #
def _grid_commands(state):
    cmds = plotting._preview_commands(state, "d.csv", "x.png")
    plot_at = next(i for i, c in enumerate(cmds)
                   if c.lstrip().startswith("plot"))
    return cmds[:plot_at]


def test_grid_active_and_solid_in_preview_script():
    head = _grid_commands(_mini_state(gridcheck=True))
    on_at = max(i for i, c in enumerate(head) if c == "set grid")
    assert not [c for c in head[on_at:] if c.startswith("unset grid")]
    restyle = [i for i, c in enumerate(head)
               if c.startswith("set grid linetype 1 linewidth 2 linecolor")]
    assert restyle and restyle[-1] > on_at
    head_off = _grid_commands(_mini_state(gridcheck=False))
    assert "unset grid" in head_off
    assert not [c for c in head_off if c.startswith("set grid linetype")]


def test_grid_renders_visible_lines(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    img_off = QImage(plotting.render_preview_png(
        _mini_state(gridcheck=False))).copy()
    m = plotting.last_preview_map()
    img_on = QImage(plotting.render_preview_png(
        _mini_state(gridcheck=True))).copy()
    diff_columns = set()
    max_delta = 0
    for y in range(int(m.top) + 3, int(m.bottom) - 3, 7):
        for x in range(int(m.left) + 3, int(m.right) - 3, 2):
            po, pn = img_off.pixel(x, y), img_on.pixel(x, y)
            if po != pn:
                diff_columns.add(x)
                delta = max(abs(((pn >> s) & 255) - ((po >> s) & 255))
                            for s in (0, 8, 16))
                max_delta = max(max_delta, delta)
    assert len(diff_columns) >= 3   # several vertical grid lines appeared
    assert max_delta >= 16          # clearly distinguishable from the canvas


# --------------------------------------------------------------------------- #
# K: held ←/→ accelerates non-linearly, resets on release/direction change
# --------------------------------------------------------------------------- #
def test_arrow_hold_accelerates_caps_and_resets(make_win, tmp_path, qapp):
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big, plotway="Single plot channels"))
    lbl = win.preview_label
    win._set_marker(0, ensure_visible=False)

    def press(auto_repeat, key=Qt.Key_Right):
        qapp.sendEvent(lbl, QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier,
                                      "", auto_repeat, 1))

    steps, prev = [], win._marker_ch
    press(False)
    steps.append(win._marker_ch - prev)
    prev = win._marker_ch
    for _ in range(14):
        press(True)
        steps.append(win._marker_ch - prev)
        prev = win._marker_ch
    assert steps == [1] * 5 + [2] * 5 + [4] * 5  # doubles every 5 repeats
    for _ in range(60):                          # long hold: saturates
        press(True)
    prev = win._marker_ch
    press(True)
    assert win._marker_ch - prev == 64           # capped at 64 channels
    prev = win._marker_ch
    press(False)                                 # release + fresh press
    assert win._marker_ch - prev == 1
    prev = win._marker_ch
    press(True, Qt.Key_Left)                     # direction change resets
    assert win._marker_ch - prev == -1


def test_arrow_cap_limited_by_visible_window(make_win, tmp_path, qapp):
    big = _write_big_spe(str(tmp_path / "big.spe"))
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("1000")
    win.xr2.setText("1160")                      # window of 160 -> cap 20
    win._set_marker(1010, ensure_visible=False)
    lbl = win.preview_label
    qapp.sendEvent(lbl, QKeyEvent(QEvent.KeyPress, Qt.Key_Right,
                                  Qt.NoModifier, "", False, 1))
    for _ in range(40):
        qapp.sendEvent(lbl, QKeyEvent(QEvent.KeyPress, Qt.Key_Right,
                                      Qt.NoModifier, "", True, 1))
    prev = win._marker_ch
    qapp.sendEvent(lbl, QKeyEvent(QEvent.KeyPress, Qt.Key_Right,
                                  Qt.NoModifier, "", True, 1))
    assert win._marker_ch - prev == 20


# --------------------------------------------------------------------------- #
# Left panel: everything visible, no horizontal scrolling
# --------------------------------------------------------------------------- #
def test_left_panel_never_scrolls_horizontally(make_win, qapp):
    win = make_win()
    scroll = win._splitter.widget(0)
    assert isinstance(scroll, QScrollArea)
    assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
    assert not scroll.horizontalScrollBar().isVisible()
    # minimum derives from the content (spectrum table >= 660) + scrollbar
    assert scroll.minimumWidth() >= 660
    assert win._splitter.sizes()[0] >= scroll.minimumWidth()
    # a restored splitter position below the minimum is clamped by Qt
    win._splitter.setSizes([100, 1000])
    qapp.processEvents()
    assert win._splitter.sizes()[0] >= scroll.minimumWidth()


# --------------------------------------------------------------------------- #
# Fullscreen spectrum selector + emphasis dimming (preview-only)
# --------------------------------------------------------------------------- #
def test_emphasis_override_is_none_when_empty(make_win, qapp):
    win = make_win()
    assert win._emphasis == set()
    assert win._emphasis_color_override() is None


def test_emphasis_dims_non_selected_and_is_preview_only(make_win, qapp):
    from plotspe.gui_modern import driver
    win = make_win()
    files = win.state.enabled_filenames()
    assert len(files) == 2
    # emphasize only the first file
    win._emphasis = {os.path.abspath(files[0])}
    override = win._emphasis_color_override()
    assert override is not None
    assert files[0] not in override           # emphasized keeps its colour
    assert files[1] in override               # the other is dimmed
    # exports are never touched: no-override command list is byte-identical
    plain = driver.build_gp_commands(win.state, "d.csv")
    same = driver.build_gp_commands(win.state, "d.csv", color_override=None)
    assert plain == same
    dimmed = driver.build_gp_commands(win.state, "d.csv",
                                      color_override=override)
    assert dimmed != plain                    # the preview colour changed
    assert override[files[1]] in " ".join(dimmed)


def test_selector_lists_and_toggles_in_both_modes(make_win, qapp):
    win = make_win()
    sel = win.spectrum_selector
    # the selector shows in the NORMAL preview when >1 spectrum is loaded
    assert sel.isVisible() and sel.spectrum_count() == 2
    assert sel._rows_box.count() == 2                 # panel + rows are built
    assert sel.testAttribute(Qt.WA_StyledBackground)  # background paints
    files = win.state.enabled_filenames()
    win._toggle_emphasis(files[0])
    assert os.path.abspath(files[0]) in win._emphasis
    win._toggle_emphasis(files[0])
    assert win._emphasis == set()
    # emphasis persists across fullscreen; the same selector rides along
    win._emphasis = {os.path.abspath(files[0])}
    QTest.mouseClick(win.fullscreen_btn, Qt.LeftButton)
    qapp.processEvents()
    assert win.spectrum_selector is sel and sel.isVisible()
    win._exit_fullscreen()
    qapp.processEvents()
    assert win._emphasis == {os.path.abspath(files[0])}  # not reset
    assert win.spectrum_selector is sel


def test_selector_row_click_keeps_row_and_focus(make_win, qapp):
    # a real mouse click must recolour the row IN PLACE, never delete it (that
    # dropped the app out of focus); the same widget object survives the click
    win = make_win()
    win._emphasis = set()
    sel = win.spectrum_selector
    row0 = sel._rows_box.itemAt(0).widget()
    QTest.mouseClick(row0, Qt.LeftButton, Qt.NoModifier, QPoint(20, 8))
    qapp.processEvents()
    files = win.state.enabled_filenames()
    assert os.path.abspath(files[0]) in win._emphasis
    assert sel._rows_box.count() == 2 and sel.isVisible()
    assert sel._rows_box.itemAt(0).widget() is row0   # same widget, not rebuilt
    assert win.preview_label.hasFocus()


def test_emphasis_dropped_with_its_file(make_win, qapp):
    # regression: removing the emphasized file left the emphasis set behind,
    # dimming every remaining spectrum with no UI way back (the selector
    # hides itself below two spectra)
    win = make_win()
    key = os.path.abspath(MINI)
    win._toggle_emphasis(MINI)
    qapp.processEvents()
    assert key in win._emphasis
    win.state.rows = [r for r in win.state.rows
                      if os.path.abspath(r.file_path) != key]
    win.table.reload()
    win._refresh_preview()
    assert not win._emphasis
    assert win._emphasis_color_override() is None


def test_roi_edit_mode_resets_without_reference(make_win, qapp):
    # regression: with every spectrum gone the F2 badge floated over the
    # empty preview and the mode was stuck until a file was loaded again
    win = make_win()
    win._cycle_roi_edit_mode()
    assert win._roi_edit_mode == "mark"
    win.state.rows = []
    win.table.reload()
    win._sync_marker()
    qapp.processEvents()
    assert win._roi_edit_mode is None
    assert not win.roi_mode_badge.isVisible()
