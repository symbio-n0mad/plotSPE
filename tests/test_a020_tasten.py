"""A020 Punkt 6: ``*`` (autoscale maximum) and ↑
never set a maximum at or below the set range minimum (y1 and y2); on a
conflict the axis stays as it is and the status bar says why. ↑ writes
whole numbers (no "5000.5" just above the minimum)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import Qt

from tests.test_preview_interaction import (  # noqa: F401  (fixtures)
    _big_state, _key, _settings, _write_big_spe, make_win, qapp)
from tests.test_wheel_zoom import _all_on_y2_win


@pytest.fixture
def big(tmp_path):
    # flat 100 counts, one peak of 15201 at channel 1234
    return _write_big_spe(str(tmp_path / "big.spe"))


def _y1_win(make_win, big, **settings):
    return make_win(_big_state(big, plotway="Single plot channels",
                               **settings))


def _without_peak(win):
    """x window without the peak: the visible maximum is 100 counts."""
    win.xr1.setText("2000")
    win.xr2.setText("3000")


# ---------------------------------------------------------------- *
def test_star_below_the_y1_min_leaves_the_axis(make_win, big):
    win = _y1_win(make_win, big, yrange1="5000", yrange2="8192")
    _without_peak(win)
    win.logscale.setChecked(True)
    _key(win, Qt.Key_Asterisk)              # 100 * 1.05 = 105 <= 5000
    assert (win.yr1.text(), win.yr2.text()) == ("5000", "8192")
    assert win.logscale.isChecked()         # nothing changed at all
    msg = win.statusBar().currentMessage()
    assert "y range max stays 8192" in msg and "range min 5000" in msg


def test_star_below_the_y2_min_leaves_the_axis(make_win, big):
    """y2range1=5000, visible max far below — before,
    * wrote y2range2 = 105 and the y2 axis was mirrored."""
    win = _all_on_y2_win(make_win, big, y2range1="5000", logy2=True)
    _without_peak(win)
    _key(win, Qt.Key_Asterisk)
    assert win.state.get("y2range1") == "5000"
    assert (win.state.get("y2range2", "") or "") == ""
    assert win.state.get("logy2") is True
    msg = win.statusBar().currentMessage()
    assert msg.startswith("y2 range max stays *") and "y2 range min 5000" in msg


def test_star_equal_to_the_min_counts_as_conflict(make_win, big):
    win = _y1_win(make_win, big, yrange1="105")
    _without_peak(win)
    _key(win, Qt.Key_Asterisk)
    assert win.yr2.text() == ""


def test_star_above_the_min_still_autoscales(make_win, big):
    win = _y1_win(make_win, big, yrange1="50", yrange2="8192")
    _without_peak(win)
    win.logscale.setChecked(True)
    _key(win, Qt.Key_Asterisk)
    assert win.yr2.text() == "105"
    assert not win.logscale.isChecked()


# -------------------------------------------------------------- ↑
@pytest.mark.parametrize("axis", ["y1", "y2"])
def test_up_does_not_write_a_rest_just_above_the_min(make_win, big, axis):
    """10001 with minimum 5000 — before, ↑ wrote
    "5000.5" (a practically flat axis)."""
    if axis == "y1":
        win = _y1_win(make_win, big, yrange1="5000", yrange2="10001")

        def max_(): return win.yr2.text()
    else:
        win = _all_on_y2_win(make_win, big, y2range1="5000",
                             y2range2="10001")

        def max_(): return win.state.get("y2range2")
    _key(win, Qt.Key_Up)
    assert max_() == "10001"
    assert "range max stays 10001" in win.statusBar().currentMessage()
    _key(win, Qt.Key_Down)                  # zooming out stays free
    assert max_() == "20002"


@pytest.mark.parametrize("start, after", [("10001", "5000"), ("333", "166"),
                                          ("99.5", "50"), ("1001", "500")])
def test_up_writes_whole_numbers(make_win, big, start, after):
    win = _y1_win(make_win, big, yrange2=start)
    _key(win, Qt.Key_Up)
    assert win.yr2.text() == after
    assert "." not in win.yr2.text()


def test_up_still_stops_before_the_min_and_steps_above_it(make_win, big):
    win = _y1_win(make_win, big, yrange1="5000", yrange2="20001")
    _key(win, Qt.Key_Up)                    # 10000.5 -> 10000 > 5000
    assert win.yr2.text() == "10000"
    _key(win, Qt.Key_Up)                    # 5000 <= 5000: stays
    assert win.yr2.text() == "10000"


# ------------------------------------------------- ↓ on a flipped axis
# A033 Punkt 5 (A020 Beobachtung 3, built in A021 Punkt 4 —
# ModernWindow._scale_y / _y_axis_flipped): the whole matrix y1/y2, each
# linear and log — the max stays, nothing new with Max <= Min is written,
# the log scale stays as it is, and the status bar says why (like *).
def _flip_win(make_win, big, axis, log, top, bottom="5000"):
    """A window whose zoom axis (y1, or y2 with every spectrum on it) has
    the range *bottom*..*top* and the log scale *log*; returns the window
    and readers of that axis' max and log switch."""
    if axis == "y1":
        win = _y1_win(make_win, big, yrange1=bottom, yrange2=top)
        win.logscale.setChecked(log)
        return win, (lambda: win.yr2.text()), win.logscale.isChecked
    win = _all_on_y2_win(make_win, big, y2range1=bottom, y2range2=top,
                         logy2=log)
    return (win, (lambda: win.state.get("y2range2")),
            (lambda: win.state.get("logy2") is True))


@pytest.mark.parametrize("axis", ["y1", "y2"])
@pytest.mark.parametrize("log", [False, True])
@pytest.mark.parametrize("top", ["2000", "5000", "4999.5"])
def test_a033_down_on_a_flipped_axis_writes_nothing(make_win, big, axis, log,
                                                    top):
    win, max_, log_on = _flip_win(make_win, big, axis, log, top)
    name = "y" if axis == "y1" else "y2"
    for key in (Qt.Key_Down, Qt.Key_F5, Qt.Key_Down):
        _key(win, key)
        assert max_() == top                   # no new Max <= Min
        assert log_on() is log                 # the log scale stays
        assert win.statusBar().currentMessage() == (
            "%s range max stays %s: it is not above the set %s range min 5000 "
            "(fix or clear the range to zoom)" % (name, top, name))


@pytest.mark.parametrize("axis", ["y1", "y2"])
@pytest.mark.parametrize("log", [False, True])
def test_a033_down_still_zooms_out_a_normal_axis(make_win, big, axis, log):
    """The counter-check: just above the min, ↓ doubles the max (linear and
    log) — the check only stops a flipped axis."""
    win, max_, log_on = _flip_win(make_win, big, axis, log, "5001")
    _key(win, Qt.Key_Down)
    assert max_() == "10002"
    assert log_on() is log
