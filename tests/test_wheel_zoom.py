"""Mouse-wheel zoom in the preview (A014), offscreen with real gnuplot
renders: synthetic ``QWheelEvent`` on the preview label -> range fields.

The wheel zooms x about the point under the pointer (energy and channel
plots, linear and log x), Ctrl+wheel the y full scale; outside the plot
area or without a preview nothing happens; fast wheeling builds on the
written fields; fullscreen behaves the same."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication

from plotspe.core import zoom
from plotspe.core.roi_stats import channel_to_kev
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow
from tests.test_preview_interaction import (  # noqa: F401  (fixtures)
    _big_state, _key, _settings, _write_big_spe, make_win, qapp)


# ------------------------------------------------------------------ helpers
def _label_pos_of_x(win, x, frac_y=0.5):
    """Preview-label point (float) over the axis value ``x`` of the rendered
    picture — computed independently of the window's own mapping."""
    m = win._preview_map
    px = m.px_of(x)
    py = m.top + frac_y * (m.bottom - m.top)
    pm = win.preview_label.pixmap()
    dpr = pm.devicePixelRatio() or 1.0
    disp_w, disp_h = pm.width() / dpr, pm.height() / dpr
    return QPointF(
        (win.preview_label.width() - disp_w) / 2.0
        + px * disp_w / win._preview_src.width(),
        (win.preview_label.height() - disp_h) / 2.0
        + py * disp_h / win._preview_src.height())


def _wheel(win, pos, dy=120, mods=Qt.NoModifier, dx=0, pixel=QPoint(0, 0),
           target=None):
    """Send one wheel event to the preview label; returns its accepted
    flag (False = passed on)."""
    target = target or win.preview_label
    pos = QPointF(pos)
    ev = QWheelEvent(pos, target.mapToGlobal(pos), pixel, QPoint(dx, dy),
                     Qt.NoButton, mods, Qt.NoScrollPhase, False)
    QApplication.instance().sendEvent(target, ev)
    return ev.isAccepted()


def _fields(win):
    return win.xr1.text(), win.xr2.text(), win.yr1.text(), win.yr2.text()


def _xwin(win):
    return float(win.xr1.text()), float(win.xr2.text())


def _frac_of(win, pos):
    """Pointer position across the plot area (0..1) of the picture."""
    m = win._preview_map
    png = win._png_pixel_at(pos)
    return (png[0] - m.left) / (m.right - m.left)


@pytest.fixture
def big(tmp_path):
    return _write_big_spe(str(tmp_path / "big.spe"))   # E = 0.5 * channel


# ----------------------------------------------- criterion 1: x about pointer
def test_wheel_zooms_x_about_the_pointer_channels(make_win, big, qapp):
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("0")
    win.xr2.setText("4095")
    win._refresh_preview()
    pos = _label_pos_of_x(win, 1000.0)
    assert _wheel(win, pos, 120)                     # forward = in
    lo, hi = _xwin(win)
    assert hi - lo == pytest.approx(4095 * 0.8, abs=1.0)
    # 1000 stays where the pointer is — not a zoom about the centre
    frac = _frac_of(win, pos)
    assert zoom.value_at(lo, hi, frac) == pytest.approx(1000.0, abs=1.0)
    assert (lo + hi) / 2.0 != pytest.approx(2047.5, abs=50)
    assert win._preview_timer.isActive()             # re-render scheduled
    # the new picture (real gnuplot) has 1000 under the same pointer
    win._refresh_preview()
    m = win._preview_map
    assert (m.x_min, m.x_max) == pytest.approx((lo, hi))
    assert m.x_at(win._png_pixel_at(pos)[0]) == pytest.approx(1000.0, abs=1.5)
    assert win.yr1.text() == "" and win.yr2.text() == ""


def test_wheel_back_zooms_out(make_win, big):
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("1000")
    win.xr2.setText("2000")
    win._refresh_preview()
    pos = _label_pos_of_x(win, 1250.0)
    assert _wheel(win, pos, -120)                    # back = out
    lo, hi = _xwin(win)
    assert hi - lo == pytest.approx(1250.0, abs=1.0)
    assert zoom.value_at(lo, hi, _frac_of(win, pos)) == pytest.approx(
        1250.0, abs=1.0)


def test_wheel_zooms_x_about_the_pointer_energy(make_win, big):
    win = make_win(_big_state(big, plotway="Single plot energy"))
    assert win.xr1.text() == ""                      # autoscaled picture
    m = win._preview_map
    # gnuplot autoscales to 0..2500 keV, the spectrum ends at 2047.5 keV:
    # 200 keV is a pointer whose zoomed window still fits (no clamping)
    pos = _label_pos_of_x(win, 200.0)                # keV
    frac = _frac_of(win, pos)
    assert _wheel(win, pos, 120)
    lo, hi = _xwin(win)                              # fields in keV
    assert zoom.value_at(lo, hi, frac) == pytest.approx(200.0, abs=0.05)
    assert hi - lo == pytest.approx((m.x_max - m.x_min) * 0.8, rel=1e-3)
    win._refresh_preview()
    assert win._preview_map.x_at(win._png_pixel_at(pos)[0]) == \
        pytest.approx(200.0, abs=0.5)
    # a second notch elsewhere, now inside the spectrum
    pos = _label_pos_of_x(win, 1500.0)
    frac = _frac_of(win, pos)
    assert _wheel(win, pos, 120)
    lo, hi = _xwin(win)
    assert zoom.value_at(lo, hi, frac) == pytest.approx(1500.0, abs=0.05)


@pytest.mark.parametrize("logx", [{"logx": True},
                                  {"customcommands": "set logscale x"}])
def test_wheel_zooms_log_x_in_log_space(make_win, big, logx):
    win = make_win(_big_state(big, plotway="Single plot channels", **logx))
    win.xr1.setText("10")
    win.xr2.setText("4000")
    win._refresh_preview()
    assert win._preview_map.logx
    pos = _label_pos_of_x(win, 100.0)
    frac = _frac_of(win, pos)
    for _ in range(3):
        assert _wheel(win, pos, 120)
    lo, hi = _xwin(win)
    assert zoom.value_at(lo, hi, frac, log=True) == pytest.approx(100.0,
                                                                  rel=0.02)
    # the linear rule would have put another channel under the pointer
    assert abs(zoom.value_at(lo, hi, frac) - 100.0) > 10
    win._refresh_preview()
    assert win._preview_map.x_at(win._png_pixel_at(pos)[0]) == \
        pytest.approx(100.0, rel=0.02)


# ---------------------------------------------- criterion 3: reversible
@pytest.mark.parametrize("plotway", ["Single plot channels",
                                     "Single plot energy"])
def test_n_in_n_out_returns_to_the_start(make_win, big, plotway):
    win = make_win(_big_state(big, plotway=plotway))
    if "channels" in plotway:
        win.xr1.setText("500"), win.xr2.setText("3500")
    else:
        win.xr1.setText("250"), win.xr2.setText("1750")
    win._refresh_preview()
    start = _xwin(win)
    pos = _label_pos_of_x(win, sum(start) / 2.0 + (start[1] - start[0]) / 7)
    for _ in range(4):
        _wheel(win, pos, 120)
    assert _xwin(win)[1] - _xwin(win)[0] < (start[1] - start[0]) / 2
    for _ in range(4):
        _wheel(win, pos, -120)
    lo, hi = _xwin(win)
    tol = 3.0 if "channels" in plotway else 0.5      # whole channels
    assert (lo, hi) == pytest.approx(start, abs=tol)


# ------------------------------------- criterion 1 / limits of the zoom keys
def test_minimum_window_and_clamping(make_win, big):
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("100")
    win.xr2.setText("110")
    win._refresh_preview()
    _wheel(win, _label_pos_of_x(win, 105.0), 120 * 5)
    lo, hi = _xwin(win)
    assert hi - lo == pytest.approx(8, abs=1)        # _MIN_X_WINDOW
    assert lo <= 105 <= hi
    # far out: clamped onto 0..last like the keys
    win.xr1.setText("0")
    win.xr2.setText("4095")
    win._refresh_preview()
    _wheel(win, _label_pos_of_x(win, 3000.0), -120 * 3)
    assert _xwin(win) == (0.0, 4095.0)


def test_fast_wheeling_builds_on_the_written_fields(make_win, big):
    """Several notches before the next render: each one starts from the
    fields, not from the (older) picture."""
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("0")
    win.xr2.setText("4095")
    win._refresh_preview()
    pos = _label_pos_of_x(win, 1000.0)
    _wheel(win, pos, 120)
    first = _xwin(win)
    _wheel(win, pos, 120)                            # no render in between
    lo, hi = _xwin(win)
    assert hi - lo == pytest.approx(4095 * 0.64, abs=2.0)
    assert zoom.value_at(lo, hi, _frac_of(win, pos)) == pytest.approx(
        1000.0, abs=1.5)
    assert (lo, hi) != first


def test_touchpad_fine_steps_and_pixel_delta(make_win, big):
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("0")
    win.xr2.setText("4000")
    win._refresh_preview()
    pos = _label_pos_of_x(win, 2000.0)
    _wheel(win, pos, 30)                             # a quarter notch
    lo, hi = _xwin(win)
    assert hi - lo == pytest.approx(4000 * 1.25 ** -0.25, abs=1.0)
    # angle-less touchpad event: pixel delta counts
    win.xr1.setText("0"), win.xr2.setText("4000")
    assert _wheel(win, pos, 0, pixel=QPoint(0, 120))
    lo, hi = _xwin(win)
    assert hi - lo == pytest.approx(3200, abs=1.0)
    # a purely horizontal swipe does not zoom
    win.xr1.setText("0"), win.xr2.setText("4000")
    assert not _wheel(win, pos, 0, dx=120)
    assert _xwin(win) == (0.0, 4000.0)


# ------------------------------------------------ criterion 2: Ctrl+wheel = y
def test_ctrl_wheel_zooms_y_full_scale(make_win, big):
    win = make_win(_big_state(big, plotway="Single plot channels"))
    pos = _label_pos_of_x(win, 1000.0)
    assert _wheel(win, pos, 120, Qt.ControlModifier)
    # empty field: starts like ↑↓ (power-of-two step above the visible
    # maximum 15201 = 16384), forward grows the peaks
    assert win.yr2.text() == str(round(16384 * 0.8))
    assert _wheel(win, pos, -120, Qt.ControlModifier)
    assert win.yr2.text() == "16384"
    assert (win.xr1.text(), win.xr2.text(), win.yr1.text()) == ("", "", "")
    win.yr2.setText("33")
    _wheel(win, pos, 120 * 3, Qt.ControlModifier)
    assert win.yr2.text() == "32"                    # lower bound of ↑↓


def test_ctrl_wheel_with_every_spectrum_on_y2_leaves_y1_alone(make_win, big):
    """A015: the y1 axis is switched off then — a y1 range would change
    nothing visible, so the y1 fields stay as they are; since A017 the y2
    range max is zoomed instead (see the A017 tests) and the status bar
    says where it is set."""
    state = GuiState(rows=[SpectrumRow(file_path=big, color="#0000ff",
                                       y_axis=2)],
                     settings=_settings(plotway="Single plot channels"))
    win = make_win(state)
    before = _fields(win)
    assert _wheel(win, _label_pos_of_x(win, 1000.0), 120, Qt.ControlModifier)
    assert _fields(win) == before
    assert "y2" in win.statusBar().currentMessage()
    # the plain wheel still zooms x
    assert _wheel(win, _label_pos_of_x(win, 1000.0), 120)
    assert win.xr1.text() != ""


# --------------------------------- criterion 4: outside / without a preview
def test_outside_the_plot_area_nothing_happens(make_win, big):
    win = make_win(_big_state(big, plotway="Single plot channels"))
    m = win._preview_map
    before = _fields(win)
    inside = _label_pos_of_x(win, 1000.0)
    # left of the plot area (y tic labels), below it (x tic labels), corner
    ox, oy, sx, sy = win._pixmap_geometry()
    for pos in (QPointF(ox + (m.left - 20) * sx, inside.y()),
                QPointF(inside.x(), oy + (m.bottom + 20) * sy),
                QPointF(1, 1)):
        assert not _wheel(win, pos, 120)
        assert not _wheel(win, pos, 120, Qt.ControlModifier)
    assert _fields(win) == before


def test_without_a_preview_nothing_happens(make_win, big):
    win = make_win(_big_state(big, plotway="Single plot channels"))
    pos = _label_pos_of_x(win, 1000.0)
    win._clear_preview("nothing")
    assert not _wheel(win, pos, 120)
    assert not _wheel(win, pos, 120, Qt.ControlModifier)
    assert _fields(win) == ("", "", "", "")


# --------------------------------------------------- Umfang 4: fullscreen
def test_wheel_zoom_in_fullscreen(make_win, big, qapp):
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win._toggle_fullscreen()
    qapp.processEvents()
    assert win._fullscreen_win is not None
    win._refresh_preview()
    pos = _label_pos_of_x(win, 1000.0)
    assert _wheel(win, pos, 120)
    assert win.xr1.text() != ""
    assert _wheel(win, pos, 120, Qt.ControlModifier)
    assert win.yr2.text() != ""
    # the fullscreen host itself (margins, hint bar) does not zoom
    before = _fields(win)
    _wheel(win, QPointF(2, 2), 120, target=win._fullscreen_win)
    assert _fields(win) == before


# --------------------------------------------------- Umfang 6: the key bar
def test_shortcut_bar_names_the_wheel():
    from plotspe.gui_modern.app import PREVIEW_SHORTCUTS
    descs = dict(PREVIEW_SHORTCUTS)
    assert descs["wheel"] == "x-zoom at pointer"
    assert descs["Ctrl/⌘ wheel"] == "y-zoom"


# =========================================================================== #
# A014: each measured in the picture gnuplot draws AFTER the wheel
# (re-rendered), as a user sees it. A fixed y range keeps the y tic labels
# (and with them the plot area) in place, so only the x window decides what
# lies under the pointer.
# =========================================================================== #
def _under_pointer(win, pos):
    """Re-render and read the axis value under ``pos`` from the new map."""
    win._refresh_preview()
    m = win._preview_map
    return m.x_at(win._png_pixel_at(pos)[0])


def _offset_spe(tmp_path):
    """Like big.spe, but calibrated E = 1024 + 2.7·ch (data 1024 ... 12080.5
    keV): gnuplot autoscales from 0, so the picture pads BOTH ends."""
    path = _write_big_spe(str(tmp_path / "offset.spe"))
    with open(path, encoding="utf-8") as f:
        text = f.read()
    text = text.replace("$ENER_FIT:\n0.0 0.5", "$ENER_FIT:\n1024.0 2.7")
    text = text.replace("$MCA_CAL:\n3\n0.0 0.5 0.0", "$MCA_CAL:\n3\n1024.0 2.7 0.0")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


@pytest.mark.parametrize("plotway, x, tol", [
    ("Single plot energy", 750.0, 0.5),
    ("Single plot energy", 1250.0, 0.5),
    ("Single plot energy", 1625.0, 0.5),
    ("Single plot energy", 2000.0, 0.5),
    ("Single plot channels", 2925.0, 1.5),
    ("Single plot channels", 3600.0, 1.5),
])
def test_b1_first_notch_in_the_autoscaled_picture_keeps_the_anchor(
        make_win, big, plotway, x, tol):
    """gnuplot pads the x axis beyond the data (0..2500 keV / 0..4500
    channels for data up to 2047.5 keV / 4095); the first notch used to be
    shifted back onto the data — up to 18 % of the plot width."""
    win = make_win(_big_state(big, plotway=plotway, yrange2="20000"))
    m = win._preview_map
    assert m.x_max > (2047.5 if "energy" in plotway else 4095.0)  # padded
    pos = _label_pos_of_x(win, x)
    assert _wheel(win, pos, 120)
    lo, hi = _xwin(win)
    assert hi - lo < 0.8 * (m.x_max - m.x_min) + 1.0      # zoomed in
    assert _under_pointer(win, pos) == pytest.approx(x, abs=tol)


@pytest.mark.parametrize("q", [0.5, 0.7])
def test_b1_padding_on_both_ends(make_win, tmp_path, q):
    """Calibration offset (as with a real alpha spectrum): the picture
    starts at 0 keV, the data at 1024 keV — both ends padded."""
    win = make_win(_big_state(_offset_spe(tmp_path),
                              plotway="Single plot energy", yrange2="20000"))
    m = win._preview_map
    assert m.x_min < 1024.0
    x = m.x_min + q * (m.x_max - m.x_min)
    pos = _label_pos_of_x(win, x)
    assert _wheel(win, pos, 120)
    assert _under_pointer(win, pos) == pytest.approx(x, abs=1.0)


@pytest.mark.parametrize("plotway, start, x", [
    ("Single plot channels", ("10", "4000"), 100.0),
    ("Single plot energy", ("5", "2000"), 50.0),
])
def test_b2_log_x_out_to_the_edge_and_back_in(make_win, big, plotway, start,
                                              x):
    """Zooming out on a log x axis up to the edge wrote 0 into the
    field; the next notch in then zoomed linearly on a log picture and put a
    value hundreds of channels away under the pointer."""
    win = make_win(_big_state(big, plotway=plotway, logx=True,
                              yrange2="20000"))
    win.xr1.setText(start[0])
    win.xr2.setText(start[1])
    win._refresh_preview()
    pos = _label_pos_of_x(win, x)
    assert _wheel(win, pos, -120 * 3)                 # out to the edge
    assert float(win.xr1.text()) > 0                  # never 0 on log x
    before = _under_pointer(win, pos)
    assert win._preview_map.logx
    assert _wheel(win, pos, 120)                      # one notch back in
    assert float(win.xr1.text()) > 0
    assert _under_pointer(win, pos) == pytest.approx(before, rel=0.02)


def test_b2_log_x_field_with_zero_zooms_the_picture(make_win, big):
    """A 0 typed (or written by an older key zoom) on a log x axis: the
    wheel zooms what gnuplot drew, in log space."""
    win = make_win(_big_state(big, plotway="Single plot channels", logx=True,
                              yrange2="20000"))
    win.xr1.setText("0")
    win.xr2.setText("4095")
    win._refresh_preview()
    pos = _label_pos_of_x(win, 100.0)
    assert _wheel(win, pos, 120)
    assert float(win.xr1.text()) > 0
    assert _under_pointer(win, pos) == pytest.approx(100.0, rel=0.02)


def test_b2_zoom_out_key_on_log_x_never_writes_zero(make_win, big):
    """The same clamping helper serves the − / F7 key (``_zoom_x``): on a
    log x axis its window now ends at channel 1, not 0."""
    win = make_win(_big_state(big, plotway="Single plot channels", logx=True))
    win.xr1.setText("10")
    win.xr2.setText("1000")
    win._refresh_preview()
    for _ in range(4):
        _key(win, Qt.Key_Minus)
    assert (win.xr1.text(), win.xr2.text()) == ("1", "4095")


@pytest.mark.parametrize("width, delta", [(40, 8), (40, 4), (100, 8)])
def test_b3_fine_steps_do_not_stick_at_whole_channels(make_win, big, width,
                                                       delta):
    """Many small touchpad deltas (sum 240 = two notches) on a narrow
    channel window used to start from the rounded fields each time — no
    zoom at all, or a wandering anchor."""
    win = make_win(_big_state(big, plotway="Single plot channels",
                              yrange2="20000"))
    win.xr1.setText("1000")
    win.xr2.setText(str(1000 + width))
    win._refresh_preview()
    a = 1000 + 0.7 * width
    pos = _label_pos_of_x(win, a)
    for _ in range(240 // delta):
        assert _wheel(win, pos, delta)
    lo, hi = _xwin(win)
    assert hi - lo == pytest.approx(0.64 * width, abs=1.0)
    assert _under_pointer(win, pos) == pytest.approx(a, abs=1.0)


def test_n3_fine_y_steps_on_a_small_full_scale(make_win, big):
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.yr2.setText("100")
    pos = _label_pos_of_x(win, 1000.0)
    for _ in range(60):
        _wheel(win, pos, 4, Qt.ControlModifier)
    assert win.yr2.text() == "64"                     # 100 · 0.8²


def test_memo_is_dropped_when_the_fields_change(make_win, big):
    """The unrounded window only carries on while the fields still show
    what the wheel wrote — a typed range is taken as typed."""
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win.xr1.setText("1000")
    win.xr2.setText("1040")
    win._refresh_preview()
    pos = _label_pos_of_x(win, 1020.0)
    _wheel(win, pos, 8)
    win.xr1.setText("2000")
    win.xr2.setText("3000")
    _wheel(win, pos, 120)
    lo, hi = _xwin(win)
    assert hi - lo == pytest.approx(800, abs=1)


def test_n1_mirrored_fields_stay_mirrored(make_win, big):
    """Fields 3000/1000 draw a mirrored axis; the wheel keeps it and the
    value under the pointer."""
    win = make_win(_big_state(big, plotway="Single plot channels",
                              yrange2="20000"))
    win.xr1.setText("3000")
    win.xr2.setText("1000")
    win._refresh_preview()
    assert win._preview_map.x_min > win._preview_map.x_max
    pos = _label_pos_of_x(win, 1500.0)
    assert _wheel(win, pos, 120)
    assert float(win.xr1.text()) > float(win.xr2.text())
    assert _under_pointer(win, pos) == pytest.approx(1500.0, abs=1.5)


@pytest.mark.parametrize("plotway, fields, x, logx", [
    ("Single plot energy", ("1500", "500"), 800.0, False),
    ("Single plot channels", ("3000", "100"), 300.0, True),
    ("Single plot energy", ("1500", "50"), 150.0, True),
    ("Single plot channels", ("1012", "1000"), 1004.0, False),  # 8-ch floor
])
def test_a017_mirrored_axis_in_and_out(make_win, big, plotway, fields, x,
                                       logx):
    """A017 Punkt 1: mirrored fields in an energy plot, on a log x
    axis and at the narrowest window — every notch in keeps the value under
    the pointer in the re-rendered picture, in and out the fields stay
    mirrored (the larger value first)."""
    win = make_win(_big_state(big, plotway=plotway, logx=logx,
                              yrange2="20000"))
    win.xr1.setText(fields[0])
    win.xr2.setText(fields[1])
    win._refresh_preview()
    assert win._preview_map.x_min > win._preview_map.x_max   # drawn mirrored
    pos = _label_pos_of_x(win, x)
    for _ in range(3):
        assert _wheel(win, pos, 120)
        assert float(win.xr1.text()) > float(win.xr2.text())
        assert _under_pointer(win, pos) == pytest.approx(x, rel=0.01)
    for _ in range(3):
        assert _wheel(win, pos, -120)
        assert float(win.xr1.text()) > float(win.xr2.text())


def test_a017_mirrored_picture_without_usable_fields(make_win, big):
    """A017 Punkt 1: with fields the wheel cannot use (a 0 on a log x axis)
    the orientation comes from the picture (``PreviewMap``: gnuplot reports
    the LEFT end as ``GPVAL_X_MIN``, larger on a mirrored axis)."""
    win = make_win(_big_state(big, plotway="Single plot channels", logx=True,
                              yrange2="20000"))
    win.xr1.setText("3000")
    win.xr2.setText("100")
    win._refresh_preview()
    win.xr2.setText("0")              # typed, not yet drawn
    assert _wheel(win, _label_pos_of_x(win, 300.0), 120)
    assert float(win.xr1.text()) > float(win.xr2.text()) > 0


def _all_on_y2_win(make_win, big, **settings):
    state = GuiState(rows=[SpectrumRow(file_path=big, color="#0000ff",
                                       y_axis=2)],
                     settings=_settings(plotway="Single plot channels",
                                        **settings))
    return make_win(state)


def _picture(win):
    win._refresh_preview()
    return win._preview_src.toImage()


@pytest.mark.parametrize("how", ["keys", "ctrl wheel"])
def test_a017_y_zoom_with_every_spectrum_on_y2_zooms_y2(make_win, big, how):
    """A017 Punkt 2: every spectrum on y2 — y1 is switched off
    (A015), so ↑↓ and Ctrl+wheel scale the y2 range max, the axis one
    sees: the picture changes, the y1 fields stay empty."""
    win = _all_on_y2_win(make_win, big)
    before = _picture(win)
    pos = _label_pos_of_x(win, 1000.0)
    if how == "keys":
        _key(win, Qt.Key_Up)                 # peaks bigger: 16384 / 2
        assert win.state.get("y2range2") == "8192"
        _key(win, Qt.Key_Down)
        _key(win, Qt.Key_Down)
        assert win.state.get("y2range2") == "32768"
    else:
        assert _wheel(win, pos, 120, Qt.ControlModifier)
        assert win.state.get("y2range2") == str(round(16384 * 0.8))
    assert (win.yr1.text(), win.yr2.text()) == ("", "")
    assert "y2" in win.statusBar().currentMessage()
    assert "set y2range [*:%s]" % win.state.get("y2range2") in \
        driver.build_gp_commands(win.state, "d.csv")
    assert win._preview_timer.isActive()     # re-render scheduled
    assert _picture(win) != before           # and it looks different


def test_a017_y_zoom_on_y2_starts_from_the_y2_field_and_fine_steps(make_win,
                                                                    big):
    """The y2 range max set in Advanced settings is where it starts; fine
    Ctrl+wheel steps carry on unrounded (as on y1)."""
    win = _all_on_y2_win(make_win, big, y2range2="100")
    pos = _label_pos_of_x(win, 1000.0)
    for _ in range(60):
        _wheel(win, pos, 4, Qt.ControlModifier)
    assert win.state.get("y2range2") == "64"
    _key(win, Qt.Key_Down)
    assert win.state.get("y2range2") == "128"


def test_a017_y_zoom_with_a_y1_spectrum_stays_on_y1(make_win, big, tmp_path):
    """One spectrum on y1, one on y2: y1 is visible, the y zoom stays
    there and y2 is left alone."""
    other = _write_big_spe(str(tmp_path / "other.spe"))
    state = GuiState(rows=[SpectrumRow(file_path=big, color="#0000ff"),
                           SpectrumRow(file_path=other, color="#ff0000",
                                       y_axis=2)],
                     settings=_settings(plotway="Single plot channels",
                                        y2range2="500"))
    win = make_win(state)
    _key(win, Qt.Key_Up)
    assert win.yr2.text() != ""
    assert _wheel(win, _label_pos_of_x(win, 1000.0), 120, Qt.ControlModifier)
    assert win.state.get("y2range2") == "500"


@pytest.mark.parametrize("width", [1366, 1600])
def test_b4_fullscreen_key_bar_fits_the_screen(make_win, big, qapp, width):
    """With the real theme the one-line key bar needed ~1740 px; on
    narrower screens its last entries (⇧drag, F11/Esc exit) were cut off.
    It now wraps: the fullscreen window fits and the bar shows all lines."""
    from plotspe.gui_modern.app import PREVIEW_SHORTCUTS
    from plotspe.gui_modern.theme import theme_qss
    old_qss = qapp.styleSheet()
    qapp.setStyleSheet(theme_qss(dark=True))
    try:
        win = make_win(_big_state(big, plotway="Single plot channels"))
        win._toggle_fullscreen()
        qapp.processEvents()
        fs = win._fullscreen_win
        fs.showNormal()
        fs.resize(width, 860)
        qapp.processEvents()
        hint = fs.hint_label
        assert fs.width() <= width
        assert hint.geometry().right() < fs.width()
        assert hint.height() >= hint.heightForWidth(hint.width())
        text = hint.text().replace("\u2060", "")    # word joiners (A017)
        for key, desc in PREVIEW_SHORTCUTS:
            assert key in text and desc in text
    finally:
        qapp.setStyleSheet(old_qss)


# -------------------------------------------------- A017 Punkt 6: key bar
def _line_breaks(html, font, width):
    """Plain text of the rich-text bar and where Qt starts its lines when
    laid out *width* px wide (the label's own text layout, rebuilt)."""
    from PySide6.QtGui import QTextDocument
    doc = QTextDocument()
    doc.setDefaultFont(font)
    doc.setDocumentMargin(0)
    doc.setHtml(html)
    doc.setTextWidth(width)
    doc.documentLayout().documentSize()          # lays the text out
    block = doc.begin()
    layout = block.layout()
    starts = [layout.lineAt(i).textStart() for i in range(layout.lineCount())]
    assert doc.blockCount() == 1
    return block.text(), starts


def _torn_entries(text, starts):
    """Line starts that do not follow the plain space after a separator dot
    — the only place the bar may wrap (every entry is unbreakable)."""
    return [text[max(p - 6, 0):p] + "|" + text[p:p + 6]
            for p in starts[1:] if text[p - 1] != " "]


def test_a017_key_bar_never_wraps_inside_an_entry(make_win, big, qapp):
    """At 1366 px Qt broke the bar after the "/" of "Ins/I" (the
    nowrap entries only protect their spaces). At 1366 px with the real
    theme — and at every width from a few entries per line up to one line —
    lines start only between entries."""
    from plotspe.gui_modern.app import PREVIEW_SHORTCUTS, _fullscreen_hint_html
    from plotspe.gui_modern.theme import theme_qss
    old_qss = qapp.styleSheet()
    qapp.setStyleSheet(theme_qss(dark=True))
    try:
        win = make_win(_big_state(big, plotway="Single plot channels"))
        win._toggle_fullscreen()
        qapp.processEvents()
        fs = win._fullscreen_win
        fs.showNormal()
        fs.resize(1366, 768)
        qapp.processEvents()
        hint = fs.hint_label
        font = hint.font()
        html = hint.text()
        text, starts = _line_breaks(html, font, hint.contentsRect().width())
        assert text.count(" ") == len(PREVIEW_SHORTCUTS) - 1
        assert len(starts) >= 2                       # it does wrap there
        assert _torn_entries(text, starts) == []
        one_line = _line_breaks(html, font, 10 ** 5)[1]
        assert one_line == [0]
        for width in range(500, 2000, 7):          # wider than any entry
            text, starts = _line_breaks(html, font, width)
            assert _torn_entries(text, starts) == [], width
        assert html == _fullscreen_hint_html(True)
    finally:
        qapp.setStyleSheet(old_qss)


# ----------------------------------------- A018 Punkt 2: * and / on y2, floor
def test_a018_slash_and_star_act_on_y2_when_every_spectrum_is_on_y2(
        make_win, big):
    """Every spectrum on y2: / toggles the y2 log scale, * sets the y2 range
    max (visible maximum + 5 %) and switches the y2 log scale off — the
    axis one sees; the y1 settings stay as they were."""
    win = _all_on_y2_win(make_win, big)
    before = _picture(win)
    _key(win, Qt.Key_Slash)
    assert win.state.get("logy2") is True
    assert not win.logscale.isChecked()
    assert "set logscale y2" in driver.build_gp_commands(win.state, "d.csv")
    assert "y2" in win.statusBar().currentMessage()
    assert win._preview_timer.isActive()
    assert _picture(win) != before
    _key(win, Qt.Key_Asterisk)
    mx = win._visible_counts_max()
    assert win.state.get("y2range2") == str(int(round(mx * 1.05)))
    assert win.state.get("logy2") is False
    assert (win.yr1.text(), win.yr2.text()) == ("", "")
    assert not win.logscale.isChecked()
    _key(win, Qt.Key_Slash)
    _key(win, Qt.Key_Slash)
    assert win.state.get("logy2") is False


def test_a018_slash_and_star_stay_on_y1_with_a_y1_spectrum(make_win, big,
                                                           tmp_path):
    other = _write_big_spe(str(tmp_path / "other.spe"))
    state = GuiState(rows=[SpectrumRow(file_path=big, color="#0000ff"),
                           SpectrumRow(file_path=other, color="#ff0000",
                                       y_axis=2)],
                     settings=_settings(plotway="Single plot channels",
                                        y2range2="500"))
    win = make_win(state)
    _key(win, Qt.Key_Slash)
    assert win.logscale.isChecked()
    assert win.state.get("logy2", False) is False
    _key(win, Qt.Key_Asterisk)
    assert not win.logscale.isChecked() and win.yr2.text() != ""
    assert win.state.get("y2range2") == "500"


@pytest.mark.parametrize("axis", ["y1", "y2"])
@pytest.mark.parametrize("how", ["keys", "ctrl wheel"])
def test_a018_zoom_in_never_brings_the_max_down_to_a_set_min(make_win, big,
                                                            axis, how):
    """A set range minimum (y min field, or the y2 range min while every
    spectrum is on y2): ↑ and Ctrl+wheel stop before the maximum reaches
    it — the axis must not turn upside down; ↓ still zooms out."""
    if axis == "y2":
        win = _all_on_y2_win(make_win, big, y2range1="5000",
                             y2range2="8192")

        def max_(): return float(win.state.get("y2range2"))
    else:
        win = make_win(_big_state(big, plotway="Single plot channels",
                                  yrange1="5000", yrange2="8192"))

        def max_(): return float(win.yr2.text())
    pos = _label_pos_of_x(win, 1000.0)
    for _ in range(12):
        if how == "keys":
            _key(win, Qt.Key_Up)
        else:
            _wheel(win, pos, 120, Qt.ControlModifier)
        assert max_() > 5000
    assert max_() < 8192 or how == "keys"     # the first wheel steps went in
    _key(win, Qt.Key_Down)
    assert max_() > 8192 or how == "ctrl wheel"


def test_a018_full_scale_floor_table():
    f = zoom.scale_full_scale
    assert f(8192, 0.5, 32, 2 ** 30, floor=5000) == 8192      # stops
    assert f(8192, 0.5, 32, 2 ** 30, floor=4000) == 4096
    assert f(8192, 0.5, 32, 2 ** 30, floor=4096) == 8192      # equal: flat
    assert f(8192, 2.0, 32, 2 ** 30, floor=9000) == 16384     # out: free
    assert f(100, 0.5, 32, 2 ** 30) == 50
    assert f(64, 0.5, 32, 2 ** 30, floor=-10) == 32


# ----------------- A018 Punkt 3: zoom keys, 5 and the inset keep a mirror
@pytest.mark.parametrize("plotway", ["Single plot channels",
                                     "Single plot energy"])
@pytest.mark.parametrize("how", ["plus", "minus", "five", "inset"])
def test_a018_keys_keep_mirrored_x_fields(make_win, big, plotway, how):
    """x fields typed mirrored (larger first): +/−, keypad 5 and a click
    into the full-spectrum view move/zoom the window but keep it mirrored,
    like the wheel (A014) — before, they wrote it sorted."""
    hi, lo = ("3000", "1000") if "channels" in plotway else ("1500", "500")
    win = make_win(_big_state(big, plotway=plotway, xrange1=hi, xrange2=lo,
                              yrange2="20000"))
    win._refresh_preview()
    assert win._preview_map.x_min > win._preview_map.x_max   # drawn mirrored
    win._set_marker(1500, ensure_visible=False)
    width = abs(float(hi) - float(lo))
    if how == "plus":
        _key(win, Qt.Key_Plus)
        assert abs(float(win.xr1.text()) - float(win.xr2.text())) == \
            pytest.approx(width / 2, rel=0.01)
    elif how == "minus":
        _key(win, Qt.Key_Minus)
        assert abs(float(win.xr1.text()) - float(win.xr2.text())) == \
            pytest.approx(width * 2, rel=0.01)
    elif how == "five":
        win._set_marker(2500, ensure_visible=False)
        _key(win, Qt.Key_5)
    else:
        win.spectrum_inset.navigate.emit(2500)
    assert float(win.xr1.text()) > float(win.xr2.text())
    if how in ("five", "inset"):         # moved: centred on channel 2500
        mid = (float(win.xr1.text()) + float(win.xr2.text())) / 2
        assert mid == pytest.approx(2500 if "channels" in plotway else 1250,
                                    rel=0.01)
    win._refresh_preview()
    assert win._preview_map.x_min > win._preview_map.x_max   # still mirrored


def test_a018_keys_keep_a_sorted_window_sorted(make_win, big):
    win = make_win(_big_state(big, plotway="Single plot channels",
                              xrange1="1000", xrange2="3000"))
    win._set_marker(1500, ensure_visible=False)
    _key(win, Qt.Key_Plus)
    _key(win, Qt.Key_5)
    assert float(win.xr1.text()) < float(win.xr2.text())


# --------------------------------------- A018 Punkt 6: key bar, screen reader
def test_a018_key_bar_is_read_without_word_joiners(make_win, big):
    """The bar's rich text glues every entry with WORD JOINERs (A017); the
    accessible name/description give assistive technology the same list as
    plain text, without them."""
    from plotspe.gui_modern.app import PREVIEW_SHORTCUTS
    win = make_win(_big_state(big, plotway="Single plot channels"))
    win._toggle_fullscreen()
    hint = win._fullscreen_win.hint_label
    assert "\u2060" in hint.text()                    # the picture: glued
    for spoken in (hint.accessibleName(), hint.accessibleDescription()):
        assert spoken and "\u2060" not in spoken
        for key, desc in PREVIEW_SHORTCUTS:
            assert "%s %s" % (key, desc) in spoken
    assert hint.accessibleName() == " · ".join(
        "%s %s" % pair for pair in PREVIEW_SHORTCUTS)


def test_a018_key_bar_escapes_after_gluing(monkeypatch):
    """An entry with an HTML special character stays one whole entity in
    the rich text (escaped after the word joiners went in)."""
    from plotspe.gui_modern import app
    monkeypatch.setattr(app, "PREVIEW_SHORTCUTS", [("A&B", "x<y")])
    text = app._fullscreen_hint_html(True)
    assert "&amp;" in text and "&lt;" in text
    assert "&\u2060amp" not in text and "A\u2060&amp;\u2060B" in text
