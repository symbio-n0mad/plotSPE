"""User ROIs (Maestro-style after-the-fact channel intervals) for the modern
GUI: data model + normalization, persistence (modern store + named sessions,
plotConfig.json untouched), the Insert/I / Delete / F2 / ⇧drag preview
interactions, the analysis-panel "U" rows, batch apply/clear, and the additive
gnuplot rectangle objects (byte-neutral without user ROIs). GUI parts run on
the offscreen Qt platform and drive the real window through Qt events."""

import json
import math
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import Qt, QEvent, QPoint, QPointF
from PySide6.QtGui import QImage, QKeyEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

import plotSPE
from plotspe.core.roi_stats import analyze_roi, channel_to_kev
from plotspe.gui_modern import config_bridge, driver, plotting
from plotspe.gui_modern.app import (
    PREVIEW_SHORTCUTS, _insert_roi_interval,
    _ROI_INSERT_FALLBACK_WIDTH,
)
from plotspe.gui_modern.state import (
    GuiState, SpectrumRow, normalize_user_rois, subtract_user_roi_channels,
    user_roi_key,
)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")
MINI2 = os.path.join(FIXTURES, "mini2.spe")


# --------------------------------------------------------------------------- #
# fixtures / helpers
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


def _settings(**overrides):
    settings = dict(plotSPE.EXTRA_CONFIG[0])
    settings.update({"outputname": "smoke", "plotway": "Single plot energy",
                     "displayroi": True, "roicolor": "#ff0000"})
    settings.update(overrides)
    return settings


def _write_peak_spe(path, nch=4096, peak_ch=1234, amp=20000, fwhm=8.0,
                    bg=100, calibrated=True):
    """A synthetic wide spectrum: flat ``bg`` counts with one Gaussian peak
    of known FWHM, two file ROIs and (optionally) a k1=0.5 calibration."""
    sigma = fwhm / (2.0 * math.sqrt(2.0 * math.log(2.0)))
    counts = [int(round(bg + amp * math.exp(-0.5 * ((i - peak_ch) / sigma) ** 2)))
              for i in range(nch)]
    lines = ["$SPEC_ID:", "peak", "$SPEC_REM:", "DET# 1",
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


def _write_flat_spe(path, nch=1024, bg=100):
    counts = [bg] * nch
    lines = ["$SPEC_ID:", "flat", "$SPEC_REM:", "DET# 1",
             "$DATE_MEA:", "01/01/2024 00:00:00",
             "$MEAS_TIM:", "100 110",
             "$DATA:", "0 %d" % (nch - 1)]
    lines += ["       %d" % c for c in counts]
    lines += ["$ROI:", "1", "200 260",
              "$PRESETS:", "Live Time", "100", "0"]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return path


def _one_file_state(path, **overrides):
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

    def make(state):
        from plotspe.gui_modern.app import ModernWindow
        win = ModernWindow(state)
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
    qapp.processEvents()


def _posf_of_channel(win, ch):
    """Preview-label QPointF over channel ``ch`` (mid plot height), float
    precision — the exact inverse of the window's click mapping."""
    m = win._preview_map
    ref = win._marker_ref
    x = float(ch) if win._channels_mode() else channel_to_kev(ch, ref["koeff"])
    ox, oy, sx, sy = win._pixmap_geometry()
    return QPointF(ox + m.px_of(x) * sx, oy + ((m.top + m.bottom) / 2.0) * sy)


def _key(win, key, mod=Qt.NoModifier):
    QTest.keyClick(win.preview_label, key, mod)


def _repeat_key(qapp, win, key, auto_repeat):
    qapp.sendEvent(win.preview_label,
                   QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier,
                             "", auto_repeat, 1))


def _shift_drag(qapp, win, ch_a, ch_b):
    """Synthesize a Shift+left-drag over the preview from channel a to b."""
    lbl = win.preview_label
    a = _posf_of_channel(win, ch_a)
    b = _posf_of_channel(win, ch_b)
    ga, gb = lbl.mapToGlobal(a), lbl.mapToGlobal(b)
    qapp.sendEvent(lbl, QMouseEvent(QEvent.MouseButtonPress, a, a, ga,
                                    Qt.LeftButton, Qt.LeftButton,
                                    Qt.ShiftModifier))
    qapp.sendEvent(lbl, QMouseEvent(QEvent.MouseMove, b, b, gb,
                                    Qt.NoButton, Qt.LeftButton,
                                    Qt.ShiftModifier))
    qapp.sendEvent(lbl, QMouseEvent(QEvent.MouseButtonRelease, b, b, gb,
                                    Qt.LeftButton, Qt.NoButton,
                                    Qt.ShiftModifier))


# --------------------------------------------------------------------------- #
# A: data model — normalization, subtraction, state helpers, config neutrality
# --------------------------------------------------------------------------- #
def test_normalize_merges_overlapping_touching_and_adjacent():
    assert normalize_user_rois([(5, 9), (1, 3)]) == [(1, 3), (5, 9)]
    assert normalize_user_rois([(1, 4), (3, 8)]) == [(1, 8)]    # overlap
    assert normalize_user_rois([(1, 4), (4, 8)]) == [(1, 8)]    # touching
    assert normalize_user_rois([(1, 4), (5, 8)]) == [(1, 8)]    # adjacent bits
    assert normalize_user_rois([(1, 3), (6, 8)]) == [(1, 3), (6, 8)]  # gap
    assert normalize_user_rois([(9, 5)]) == [(5, 9)]            # swapped ends
    assert normalize_user_rois([]) == []


def test_subtract_channels_trims_and_splits():
    ivs = [(10, 20), (30, 40)]
    assert subtract_user_roi_channels(ivs, 14, 16) == [(10, 13), (17, 20), (30, 40)]
    assert subtract_user_roi_channels(ivs, 0, 12) == [(13, 20), (30, 40)]
    assert subtract_user_roi_channels(ivs, 18, 32) == [(10, 17), (33, 40)]
    assert subtract_user_roi_channels(ivs, 0, 99) == []
    assert subtract_user_roi_channels(ivs, 22, 28) == ivs


def test_state_helpers_and_abspath_keying(tmp_path, monkeypatch):
    state = GuiState()
    monkeypatch.chdir(tmp_path)
    state.add_user_roi("a.spe", 5, 9)
    state.add_user_roi(str(tmp_path / "a.spe"), 8, 12)   # same file, abs path
    # one entry, keyed by the canonical absolute path (user_roi_key: abspath,
    # case-folded on Windows - there it is not the plain abspath spelling)
    key = user_roi_key(str(tmp_path / "a.spe"))
    assert os.path.isabs(key) and key == user_roi_key("a.spe")
    assert state.user_rois == {key: [(5, 12)]}
    assert state.user_rois_for("a.spe") == [(5, 12)]
    assert state.user_roi_at("a.spe", 7) == (5, 12)
    assert state.user_roi_at("a.spe", 13) is None
    state.remove_user_roi_channels("a.spe", 7, 8)
    assert state.user_rois_for("a.spe") == [(5, 6), (9, 12)]
    state.remove_user_roi("a.spe", (5, 6))
    assert state.user_rois_for("a.spe") == [(9, 12)]
    state.clear_user_rois("a.spe")
    assert state.user_rois == {}


def test_copy_is_deep_for_user_rois():
    state = GuiState()
    state.add_user_roi(MINI, 2, 4)
    dup = state.copy()
    dup.add_user_roi(MINI, 10, 12)
    assert state.user_rois_for(MINI) == [(2, 4)]
    assert dup.user_rois_for(MINI) == [(2, 4), (10, 12)]


def test_user_rois_never_flow_into_plot_config():
    """to_config output (what plotConfig.json is built from) is identical with
    and without user ROIs — the shared file stays byte-compatible."""
    state = GuiState(rows=[SpectrumRow(file_path=MINI)],
                     settings=dict(plotSPE.EXTRA_CONFIG[0]))
    before = state.to_config([], [])
    state.add_user_roi(MINI, 2, 5)
    assert state.to_config([], []) == before
    roundtrip = GuiState.from_config(*state.to_config([], []))
    assert roundtrip.user_rois == {}


# --------------------------------------------------------------------------- #
# B: persistence — modern store + named sessions
# --------------------------------------------------------------------------- #
def test_store_roundtrip_normalizes(tmp_path, monkeypatch):
    store = tmp_path / "modern.json"
    monkeypatch.setattr(config_bridge, "_MODERN_STORE", str(store))
    config_bridge.set_user_rois({"/a/b.spe": [(5, 9), (1, 3), (9, 14)],
                                 "/c/empty.spe": []})
    raw = json.loads(store.read_text())
    assert raw["user_rois"] == {"/a/b.spe": [[5, 9], [1, 3], [9, 14]]}
    assert config_bridge.get_user_rois() == {"/a/b.spe": [(1, 3), (5, 14)]}


def test_store_ignores_malformed_entries(tmp_path, monkeypatch):
    store = tmp_path / "modern.json"
    monkeypatch.setattr(config_bridge, "_MODERN_STORE", str(store))
    store.write_text(json.dumps({"user_rois": {
        "/good.spe": [[1, 3]], "/bad.spe": ["x", 3], "/short.spe": [[4]]}}))
    assert config_bridge.get_user_rois() == {"/good.spe": [(1, 3)]}


def test_session_roundtrip_keeps_user_rois(tmp_path, monkeypatch):
    monkeypatch.setattr(config_bridge, "_MODERN_STORE",
                        str(tmp_path / "modern.json"))
    state = GuiState(rows=[SpectrumRow(file_path=MINI)],
                     settings=dict(plotSPE.EXTRA_CONFIG[0]))
    state.add_user_roi(MINI, 3, 6)
    config_bridge.save_session("s1", state)
    loaded = config_bridge.load_session("s1")
    assert loaded.user_rois == {user_roi_key(MINI): [(3, 6)]}


def test_old_session_without_user_rois_falls_back_to_store(tmp_path, monkeypatch):
    store = tmp_path / "modern.json"
    monkeypatch.setattr(config_bridge, "_MODERN_STORE", str(store))
    state = GuiState(rows=[SpectrumRow(file_path=MINI)],
                     settings=dict(plotSPE.EXTRA_CONFIG[0]))
    config_bridge.save_session("old", state)
    data = json.loads(store.read_text())
    del data["sessions"]["old"]["user_rois"]         # simulate a pre-ROI session
    store.write_text(json.dumps(data))
    config_bridge.set_user_rois({"/kept.spe": [(1, 2)]})
    loaded = config_bridge.load_session("old")
    assert loaded.user_rois == {"/kept.spe": [(1, 2)]}


# --------------------------------------------------------------------------- #
# C: driver — analysis rows and additive gnuplot objects
# --------------------------------------------------------------------------- #
def test_roi_analysis_appends_user_rows_per_file():
    state = GuiState(rows=[SpectrumRow(file_path=MINI, color="#0000ff"),
                           SpectrumRow(file_path=MINI2, color="#00aa00")],
                     settings=_settings())
    state.add_user_roi(MINI, 0, 7)
    rows = driver.roi_analysis(state)
    assert [(r["file"], r["roi_index"], r["user"], r["lo"], r["hi"])
            for r in rows] == [
        ("mini.spe", 0, False, 2, 4), ("mini.spe", 1, False, 5, 6),
        ("mini.spe", 0, True, 0, 7), ("mini2.spe", 0, False, 3, 5),
    ]
    user = rows[2]
    ref = analyze_roi([1, 2, 3, 4, 5, 6, 7, 8], 0, 7,
                      koeff=("0", "1", "0"), livetime=100.0)
    assert (user["gross"], user["background"], user["net"], user["net_sigma"],
            user["centroid_ch"], user["net_rate"]) == (
        ref.gross, ref.background, ref.net, ref.net_sigma,
        ref.centroid_ch, ref.net_rate)
    assert user["koeff"] == (0.0, 1.0, 0.0)
    assert user["range_kev"] == (0.0, 7.0)


def test_build_gp_commands_additive_and_byte_neutral():
    state = GuiState(rows=[SpectrumRow(file_path=MINI, color="#0000ff"),
                           SpectrumRow(file_path=MINI2, color="#00aa00")],
                     settings=_settings(plotway="Single plot channels"))
    without = driver.build_gp_commands(state, "d.csv")
    assert not [c for c in without if c.startswith("set object")]
    state.add_user_roi(MINI2, 2, 6)
    with_rois = driver.build_gp_commands(state, "d.csv")
    objs = [c for c in with_rois if c.startswith("set object")]
    assert objs == [
        # A019: channels 2..6 cover 1.5..6.5
        'set object 901 rectangle from first 1.5, graph 0 to first 6.5, graph 1 '
        'fc rgb "#7c3aed" fs transparent solid 0.25 noborder behind'
    ]
    assert [c for c in with_rois if not c.startswith("set object")] == without
    # objects sit before the plot command
    assert with_rois.index(objs[0]) < next(
        i for i, c in enumerate(with_rois) if c.lstrip().startswith("plot"))


def test_user_roi_objects_use_carryover_calibration_in_energy_mode():
    state = GuiState(rows=[SpectrumRow(file_path=MINI, color="#0000ff"),
                           SpectrumRow(file_path=MINI2, color="#00aa00")],
                     settings=_settings(plotway="Single plot energy"))
    state.add_user_roi(MINI2, 2, 6)   # mini2: E = 2 * channel
    objs = [c for c in driver.build_gp_commands(state, "d.csv")
            if c.startswith("set object")]
    assert len(objs) == 1
    assert "from first 3, graph 0 to first 13, graph 1" in objs[0]  # E(1.5)..E(6.5)


def test_export_gp_with_user_rois_contains_objects(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = _one_file_state(MINI, plotway="Single plot channels",
                            outputname="withroi")
    state.add_user_roi(MINI, 1, 3)
    gp_name = driver.export_gp(state)
    text = open(gp_name).read()
    assert "set object 901 rectangle from first 0.5, graph 0 to first 3.5" in text


def test_preview_uses_dark_user_roi_color_and_highlight_stays_on_top():
    state = _one_file_state(MINI, plotway="Single plot channels")
    state.add_user_roi(MINI, 1, 3)
    cmds = plotting._preview_commands(state, "d.csv", "p.png",
                                      highlight=(MINI, 0, True))
    objs = [c for c in cmds if c.startswith("set object")]
    assert len(objs) == 2
    user = [c for c in objs if c.startswith("set object 901")][0]
    assert 'fc rgb "#b07cff"' in user
    hl = [c for c in objs if c.startswith("set object 999")][0]
    assert "from first 0.5, graph 0 to first 3.5, graph 1" in hl  # the user ROI
    # highlight id above the user rectangles -> drawn on top by gnuplot


def test_highlight_distinguishes_file_and_user_roi_with_same_index():
    state = _one_file_state(MINI, plotway="Single plot channels")
    state.add_user_roi(MINI, 0, 1)
    hl_file = plotting._highlight_object(state, (MINI, 0, False), True)
    hl_user = plotting._highlight_object(state, (MINI, 0, True), True)
    assert "from first 1.5, graph 0 to first 4.5" in hl_file   # file ROI 2..4
    assert "from first -0.5, graph 0 to first 1.5" in hl_user  # user ROI 0..1


# --------------------------------------------------------------------------- #
# D: preview render — violet rectangles visible, byte-neutral without them
# --------------------------------------------------------------------------- #
def test_preview_png_shows_violet_user_roi(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    state = _one_file_state(peak, plotway="Single plot channels")
    img_off = QImage(plotting.render_preview_png(state)).copy()
    m = plotting.last_preview_map()
    state.add_user_roi(peak, 2600, 3000)
    img_on = QImage(plotting.render_preview_png(state)).copy()

    def deltas(x_lo, x_hi):
        out = []
        for y in range(int(m.top) + 5, int(m.bottom) - 5, 9):
            for x in range(x_lo, x_hi, 4):
                po, pn = img_off.pixel(x, y), img_on.pixel(x, y)
                if po != pn:
                    out.append(tuple(((pn >> s) & 255) - ((po >> s) & 255)
                                     for s in (16, 8, 0)))  # r, g, b
        return out

    inside = deltas(int(m.px_of(2600)) + 3, int(m.px_of(3000)) - 3)
    assert len(inside) >= 50
    reds = [d[0] for d in inside]
    blues = [d[2] for d in inside]
    assert max(reds) >= 20 and max(blues) >= 30       # violet tint appeared
    assert sum(blues) / len(blues) > sum(d[1] for d in inside) / len(inside)
    # outside the user ROI nothing changed
    assert deltas(int(m.px_of(3200)), int(m.px_of(3600))) == []


def test_preview_png_byte_identical_without_user_rois(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state = _one_file_state(MINI)
    png1 = plotting.render_preview_png(state)
    first = open(png1, "rb").read()
    png2 = plotting.render_preview_png(state.copy())
    assert open(png2, "rb").read() == first


# --------------------------------------------------------------------------- #
# E: Insert / I — peak-sized ROI at the marker
# --------------------------------------------------------------------------- #
def test_insert_interval_pure_peak_and_fallback(tmp_path):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    counts = [float(c) for c in
              driver._parse_spe(peak)[9]]
    lo, hi = _insert_roi_interval(counts, 1230)      # marker off-peak by 4
    width = hi - lo + 1
    assert 18 <= width <= 30                          # ~3 x FWHM(8) = 24
    assert abs((lo + hi) / 2.0 - 1234) <= 2           # centred on the peak
    flat = [100.0] * 512
    lo, hi = _insert_roi_interval(flat, 300)
    assert hi - lo + 1 == _ROI_INSERT_FALLBACK_WIDTH  # no clean peak


def test_insert_key_creates_user_roi(make_win, tmp_path):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    win._set_marker(1230, ensure_visible=False)
    _key(win, Qt.Key_Insert)
    rois = win.state.user_rois_for(peak)
    assert len(rois) == 1
    lo, hi = rois[0]
    assert 18 <= hi - lo + 1 <= 30
    assert lo <= 1234 <= hi
    # the I key (Mac keyboards without Insert) produces the identical ROI
    win.state.clear_user_rois(peak)
    win._set_marker(1230, ensure_visible=False)
    _key(win, Qt.Key_I)
    assert win.state.user_rois_for(peak) == [(lo, hi)]


# --------------------------------------------------------------------------- #
# F: Delete — user ROIs only; file ROIs are read-only
# --------------------------------------------------------------------------- #
def test_delete_removes_user_roi_and_respects_file_rois(make_win, tmp_path):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    win.state.add_user_roi(peak, 3000, 3050)
    win._set_marker(3020, ensure_visible=False)
    _key(win, Qt.Key_Delete)
    assert win.state.user_rois_for(peak) == []
    assert "removed" in win.statusBar().currentMessage()
    # marker inside a $ROI-block ROI: nothing deleted, read-only hint
    win._set_marker(2050, ensure_visible=False)      # file ROI 2000..2100
    _key(win, Qt.Key_Backspace)
    assert win.statusBar().currentMessage() == "File ROIs are read-only"
    win._refresh_preview()
    assert [(r["lo"], r["hi"]) for r in driver.roi_analysis(win.state)
            if not r["user"]] == [(1200, 1260), (2000, 2100)]
    # marker in no ROI at all: delete is a quiet no-op
    win.statusBar().clearMessage()
    win._set_marker(500, ensure_visible=False)
    _key(win, Qt.Key_Delete)
    assert win.statusBar().currentMessage() == ""


# --------------------------------------------------------------------------- #
# G: F2 mark/unmark mode — badge, gap-free painting, bit erasing
# --------------------------------------------------------------------------- #
def test_f2_cycles_mode_and_badge(make_win, tmp_path):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    assert win._roi_edit_mode is None
    assert not win.roi_mode_badge.isVisible()
    _key(win, Qt.Key_F2)
    assert win._roi_edit_mode == "mark"
    assert win.roi_mode_badge.isVisible()
    assert win.roi_mode_badge.text() == "ROI: Marking"
    assert win.statusBar().currentMessage() == "ROI: Marking"
    _key(win, Qt.Key_F2)
    assert win._roi_edit_mode == "unmark"
    assert win.roi_mode_badge.text() == "ROI: Unmarking"
    _key(win, Qt.Key_F2)
    assert win._roi_edit_mode is None
    assert not win.roi_mode_badge.isVisible()
    assert win.statusBar().currentMessage() == "ROI: Off"


def test_mark_mode_paints_gaplessly_through_acceleration(make_win, tmp_path,
                                                         qapp):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    win._set_marker(1000, ensure_visible=False)
    _key(win, Qt.Key_F2)                              # mark mode
    _repeat_key(qapp, win, Qt.Key_Right, False)
    for _ in range(24):                               # ramps 1,2,4,8 channels
        _repeat_key(qapp, win, Qt.Key_Right, True)
    end = win._marker_ch
    assert end > 1030                                 # acceleration kicked in
    assert win.state.user_rois_for(peak) == [(1000, end)]  # ONE gap-free run


def test_unmark_mode_erases_bits_and_splits(make_win, tmp_path, qapp):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    win.state.add_user_roi(peak, 900, 1100)
    win._set_marker(1000, ensure_visible=False)
    _key(win, Qt.Key_F2)
    _key(win, Qt.Key_F2)                              # unmark mode
    _repeat_key(qapp, win, Qt.Key_Right, False)
    for _ in range(4):
        _repeat_key(qapp, win, Qt.Key_Right, True)
    assert win._marker_ch == 1005
    assert win.state.user_rois_for(peak) == [(900, 999), (1006, 1100)]


# --------------------------------------------------------------------------- #
# H: ⇧drag rubber band — exact channel roundtrip, unmark variant
# --------------------------------------------------------------------------- #
def test_shift_drag_marks_exact_range(make_win, tmp_path, qapp):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    _shift_drag(qapp, win, 700, 900)
    assert win.state.user_rois_for(peak) == [(700, 900)]
    assert win._rubber is None                        # band gone after release
    assert "marked" in win.statusBar().currentMessage()
    # dragging right-to-left works too and merges with the adjacent run
    _shift_drag(qapp, win, 699, 640)
    assert win.state.user_rois_for(peak) == [(640, 900)]


def test_shift_drag_unmarks_in_unmark_mode(make_win, tmp_path, qapp):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    win.state.add_user_roi(peak, 600, 1000)
    _key(win, Qt.Key_F2)
    _key(win, Qt.Key_F2)                              # unmark mode
    _shift_drag(qapp, win, 700, 900)
    assert win.state.user_rois_for(peak) == [(600, 699), (901, 1000)]


def test_shift_drag_shows_rubber_band_while_dragging(make_win, tmp_path, qapp):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    lbl = win.preview_label
    a = _posf_of_channel(win, 700)
    b = _posf_of_channel(win, 900)
    qapp.sendEvent(lbl, QMouseEvent(QEvent.MouseButtonPress, a, a,
                                    lbl.mapToGlobal(a), Qt.LeftButton,
                                    Qt.LeftButton, Qt.ShiftModifier))
    qapp.sendEvent(lbl, QMouseEvent(QEvent.MouseMove, b, b,
                                    lbl.mapToGlobal(b), Qt.NoButton,
                                    Qt.LeftButton, Qt.ShiftModifier))
    rub = win._rubber_rect()
    assert rub is not None
    rect, color = rub
    assert abs(rect.left() - a.x()) <= 1 and abs(rect.right() - b.x()) <= 1
    assert color.name() == "#b07cff"                  # dark-theme user_roi
    qapp.sendEvent(lbl, QMouseEvent(QEvent.MouseButtonRelease, b, b,
                                    lbl.mapToGlobal(b), Qt.LeftButton,
                                    Qt.NoButton, Qt.ShiftModifier))
    assert win._rubber_rect() is None
    # a plain (unshifted) click still just moves the marker (integer QPoint
    # clicks carry up to half a label pixel ~ a few channels of rounding)
    QTest.mouseClick(lbl, Qt.LeftButton, Qt.NoModifier,
                     _posf_of_channel(win, 300).toPoint())
    m = win._preview_map
    _, _, sx, _ = win._pixmap_geometry()
    ch_per_label_px = (m.x_max - m.x_min) / ((m.right - m.left) * sx)
    assert abs(win._marker_ch - 300) <= ch_per_label_px / 2 + 1
    assert win.state.user_rois_for(peak) == [(700, 900)]


# --------------------------------------------------------------------------- #
# I: panel, popup, ROI jumps
# --------------------------------------------------------------------------- #
def test_panel_lists_user_rows_and_popup_title(make_win, tmp_path, qapp):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    win.state.add_user_roi(peak, 3000, 3060)
    win._refresh_preview()
    qapp.processEvents()
    t = win.roi_table
    assert t.rowCount() == 3
    assert [t.item(r, 1).text() for r in range(3)] == ["1", "2", "U1"]
    assert t.item(2, 2).text() == "3000–3060"
    # values in the U row equal a direct analyze_roi over the same interval
    counts = driver._parse_spe(peak)[9]
    ref = analyze_roi(counts, 3000, 3060, koeff=("0", "0.5", "0"),
                      livetime=100.0)
    assert t.item(2, 4).text() == "%.0f" % ref.gross
    assert t.item(2, 6).text() == "%.1f" % ref.net
    # double-click on the user ROI opens the card titled "... — User ROI 1"
    QTest.mouseDClick(win.preview_label, Qt.LeftButton, Qt.NoModifier,
                      _posf_of_channel(win, 3030).toPoint())
    qapp.processEvents()
    popup = win._roi_popup
    assert popup is not None and popup.isVisible()
    title = popup.findChild(QLabel, "roiPopupTitle")
    assert title.text() == "peak.spe — User ROI 1"
    assert popup.key == (peak, 0, True)


def test_shift_arrow_jumps_include_user_rois(make_win, tmp_path):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    win.state.add_user_roi(peak, 3000, 3050)
    win._refresh_preview()
    win._set_marker(2500, ensure_visible=False)
    _key(win, Qt.Key_Right, Qt.ShiftModifier)
    assert win._marker_ch == 3000                     # start of the user ROI
    _key(win, Qt.Key_Left, Qt.ShiftModifier)
    assert win._marker_ch == 2100                     # end of file ROI 2


# --------------------------------------------------------------------------- #
# J: batch — apply to all, clear, clear on all
# --------------------------------------------------------------------------- #
def test_apply_to_all_and_clear(make_win, tmp_path):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    flat = _write_flat_spe(str(tmp_path / "flat.spe"))
    state = GuiState(rows=[SpectrumRow(file_path=peak, color="#0000ff"),
                           SpectrumRow(file_path=flat, color="#00aa00")],
                     settings=_settings(plotway="Single plot channels"))
    win = make_win(state)
    win.state.add_user_roi(peak, 300, 340)
    win.state.add_user_roi(peak, 500, 520)
    win.state.add_user_roi(flat, 320, 360)            # will merge with 300-340
    win._apply_user_rois_to_all()
    assert win.state.user_rois_for(flat) == [(300, 360), (500, 520)]
    assert win.state.user_rois_for(peak) == [(300, 340), (500, 520)]
    assert win.statusBar().currentMessage() == \
        "Applied 2 user ROIs to 1 other spectrum"
    win._clear_user_rois()                            # reference = peak (row 0)
    assert win.state.user_rois_for(peak) == []
    assert win.state.user_rois_for(flat) == [(300, 360), (500, 520)]
    win._clear_user_rois_all()
    assert win.state.user_rois == {}


def test_roi_panel_apply_button_wired(make_win, tmp_path, qapp):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    flat = _write_flat_spe(str(tmp_path / "flat.spe"))
    state = GuiState(rows=[SpectrumRow(file_path=peak, color="#0000ff"),
                           SpectrumRow(file_path=flat, color="#00aa00")],
                     settings=_settings(plotway="Single plot channels"))
    win = make_win(state)
    win.state.add_user_roi(peak, 300, 340)
    win._refresh_preview()
    qapp.processEvents()
    assert win.roi_apply_btn.isVisible()
    QTest.mouseClick(win.roi_apply_btn, Qt.LeftButton)
    assert win.state.user_rois_for(flat) == [(300, 340)]


def test_roi_menu_actions_exist(make_win, tmp_path):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak))
    from PySide6.QtGui import QAction
    texts = [a.text() for a in win.findChildren(QAction)]
    for expected in ("Apply user ROIs to all loaded spectra",
                     "Clear user ROIs", "Clear user ROIs on all"):
        assert expected in texts


# --------------------------------------------------------------------------- #
# K: persistence through the window + shortcut hint bar
# --------------------------------------------------------------------------- #
def test_window_persists_user_rois_to_modern_store(make_win, tmp_path):
    peak = _write_peak_spe(str(tmp_path / "peak.spe"))
    win = make_win(_one_file_state(peak, plotway="Single plot channels"))
    win._set_marker(1234, ensure_visible=False)
    _key(win, Qt.Key_Insert)
    raw = json.loads((tmp_path / "modern.json").read_text())
    assert user_roi_key(peak) in raw["user_rois"]
    assert config_bridge.get_user_rois()[user_roi_key(peak)] == \
        win.state.user_rois_for(peak)


def test_preview_shortcut_hint_includes_roi_editor():
    hint = " · ".join("%s %s" % pair for pair in PREVIEW_SHORTCUTS)
    assert ("Ins/I ROI at marker · Del remove ROI · F2 mark mode · "
            "⇧drag mark") in hint
