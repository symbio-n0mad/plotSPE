"""A021: Nachlese aus A019 und A020.

Punkt 1: energy-aligned Add moves the ROIs of the further spectra onto the
first spectrum's channel grid by energy (before: their channel numbers).
"""

import os

import pytest

from test_a020_exporte import FIXTURES, MINI, MINI2, REPO, _auto, gui  # noqa: F401
from test_a020_tasten import _y1_win, big  # noqa: F401
from tests.test_preview_interaction import _key, make_win, qapp  # noqa: F401
from tests.test_wheel_zoom import _all_on_y2_win

from plotspe.core import spectrum_math as sm


def _with(tmp_path, name, cal, rois, src=MINI2):
    """A copy of *src* (mini2: 2 keV/channel, ROI 3 5) as *name* with the
    calibration (k0, k1, k2) and the ROI lines *rois*."""
    with open(src, encoding="utf-8") as f:
        text = f.read()
    k0, k1, k2 = cal
    text = text.replace("0.0 2.0 0.0", "%r %r %r" % (k0, k1, k2))
    text = text.replace("$ENER_FIT:\n0.0 2.0", "$ENER_FIT:\n%r %r" % (k0, k1))
    text = text.replace("$ROI:\n1\n3 5\n",
                        "$ROI:\n%d\n%s" % (len(rois), "".join(r + "\n" for r in rois)))
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def _roi_block(footer):
    assert footer[0] == "$ROI:"
    return footer[2:2 + int(footer[1])]


# --------------------------------------------------------------- Punkt 1
def test_p1_map_rois_by_energy():
    ref = (0.0, 1.0, 0.0)                      # mini: E = k, 8 channels
    # 2 keV/channel: channels 3..5 lie at 6..10 keV -> 6..7 (cut at the end)
    assert sm.map_rois_to_grid(["3 5", "1 2"], (0.0, 2.0, 0.0), ref, 8) \
        == ["6 7", "2 4"]
    # shifted by 2 keV: channel 1 is at 3 keV
    assert sm.map_rois_to_grid(["1 2"], (2.0, 1.0, 0.0), ref, 8) == ["3 4"]
    # below the grid: cut at channel 0
    assert sm.map_rois_to_grid(["2 5"], (-4.0, 1.0, 0.0), ref, 8) == ["0 1"]
    # between two channels the bounds round outward (A034; before: to the
    # channel whose interval holds the energy, here "2 2")
    assert sm.map_rois_to_grid(["1 1"], (0.5, 1.0, 0.0), ref, 8) == ["1 2"]
    # quadratic reference: 0.5 keV/ch + 0.01 keV/ch^2; 10 keV lies at
    # channel (-50 + sqrt(6500)) / 2 = 15.31 -> 15..16 (A034, before 15 15)
    assert sm.map_rois_to_grid(["10 10"], (0.0, 1.0, 0.0),
                               (0.0, 0.5, 0.01), 100) == ["15 16"]
    # a descending reference calibration: the result stays lo <= hi
    assert sm.map_rois_to_grid(["1 2"], (0.0, 1.0, 0.0), (7.0, -1.0, 0.0),
                               8) == ["5 6"]


def test_p1_roi_outside_the_grid_is_left_out_with_a_note():
    warnings = []
    out = sm.map_rois_to_grid(["0 1", "3 4"], (100.0, 1.0, 0.0),
                              (0.0, 1.0, 0.0), 8, name="/x/far.spe",
                              warnings=warnings)
    assert out == []
    assert len(warnings) == 2
    assert warnings[0] == ("ROI 0-1 of far.spe lies outside the energy range "
                           "of the first spectrum and is left out")
    # without a list nothing fails
    assert sm.map_rois_to_grid(["0 1"], (100.0, 1.0, 0.0), (0.0, 1.0, 0.0),
                               8) == []


def test_p1_aligned_add_puts_the_second_rois_on_the_right_channels(tmp_path):
    # mini: E = k, ROIs 2-4 and 5-6. mini2: E = 2k, ROI 3-5 = 6..10 keV
    _c, temp, _l, _r = sm.combine_spectra_aligned([MINI, MINI2])
    assert _roi_block(temp[11]) == ["2 4", "5 7"]      # 6..10 keV -> 6..7
    # shifted calibration: E = k - 3, ROI 3-5 = 0..2 keV -> channels 0..2
    shifted = _with(tmp_path, "shifted.spe", (-3.0, 1.0, 0.0), ["3 5"])
    _c, temp, _l, _r = sm.combine_spectra_aligned([MINI, shifted])
    assert _roi_block(temp[11]) == ["0 4", "5 6"]
    # 0.5 keV/channel: 1-1 (0.5 keV) -> 0..1 (outward, A034),
    # 14-15 (7..7.5 keV) -> 7..8, cut to 7
    fine = _with(tmp_path, "fine.spe", (0.0, 0.5, 0.0), ["1 1", "14 15"])
    _c, temp, _l, _r = sm.combine_spectra_aligned([MINI, fine])
    assert _roi_block(temp[11]) == ["0 1", "2 4", "5 6", "7 7"]


def test_p1_aligned_add_leaves_out_a_roi_beyond_the_first_spectrum(tmp_path):
    far = _with(tmp_path, "far.spe", (0.0, 2.0, 0.0), ["5 6", "1 1"])
    warnings = []
    _c, temp, _l, _r = sm.combine_spectra_aligned([MINI, far],
                                                  warnings=warnings)
    assert _roi_block(temp[11]) == ["2 4", "5 6"]      # 1-1 = 2 keV -> 2, 5-6 gone
    assert warnings == ["ROI 5-6 of far.spe lies outside the energy range of "
                        "the first spectrum and is left out"]


def test_p1_window_names_left_out_rois_in_the_dialog_and_status(gui, tmp_path):
    far = _with(tmp_path, "far.spe", (0.0, 2.0, 0.0), ["5 6"])
    win = gui(MINI, far)
    win._act_add_aligned()
    assert win.asked[0].startswith("ROI 5-6 of far.spe lies outside")
    assert win.statusBar().currentMessage() == (
        "Add done — 1 ROI(s) outside the first spectrum's energy range left out")


def test_p1_window_aligned_add_without_dropped_roi_says_done(gui):
    win = gui(MINI, MINI2)
    win._act_add_aligned()
    assert "outside" not in win.asked[0]
    assert win.statusBar().currentMessage() == "Add done"


# --------------------------------------------------------------- Punkt 2
ALIGNED_MODES = [
    ("Auto add (energy-aligned)", "_act_add_aligned", None),
    ("Auto subtract (energy-aligned, >= 0)", "_act_subtract_aligned", False),
    ("Auto subtract (energy-aligned, neg. allowed)", "_act_subtract_aligned",
     True),
]


def test_p2_modes_are_appended_and_dispatched():
    from plotspe import automation
    from plotspe.gui_modern.state import AUTOMATION_MODES
    from plotspe.gui_modern.state import AUTOMATION_GROUPS
    names = [m for m, _a, _k in ALIGNED_MODES]
    # A031: the dropdown shows the modes grouped (configs store the NAME):
    # the energy-aligned ones stand with Add/Subtract
    groups = dict(AUTOMATION_GROUPS)
    for name in names:
        assert name in AUTOMATION_MODES
        assert name in groups["Combine spectra"]
    for name in names:
        assert name in automation._DISPATCH
        assert name in automation._SPE_EXPORT_MODES


@pytest.mark.parametrize("mode, action, keep", ALIGNED_MODES)
def test_p2_each_mode_writes_the_same_file_as_the_window(
        tmp_path, monkeypatch, gui, mode, action, keep):
    from PySide6.QtWidgets import QMessageBox
    win = gui(MINI, MINI2)          # writes into gui_out (the cwd now)
    asked = win.asked

    def answer(*a, **k):
        asked.append(a[2])
        if a[1] == "Negative counts":
            return QMessageBox.Yes if keep else QMessageBox.No
        return QMessageBox.Yes
    monkeypatch.setattr(QMessageBox, "question", staticmethod(answer))
    getattr(win, action)()
    with open(str(tmp_path / "gui_out" / "res.spe"), encoding="utf-8") as f:
        window = f.read()
    auto = _auto(tmp_path, monkeypatch, mode, MINI, MINI2)     # into out/
    assert auto == window
    assert "energy-aligned" in auto
    from plotspe.core.spectrum_math import (combine_spectra_aligned,
                                            subtract_spectra_aligned)
    fn = combine_spectra_aligned if keep is None else subtract_spectra_aligned
    counts = fn([MINI, MINI2])[0]
    if keep is False:
        counts = [max(c, 0) for c in counts]
    from plotspe.core.spe import parse_file
    assert [int(c) for c in parse_file(str(tmp_path / "out" / "res.spe"))[9]] \
        == counts
    if keep is not None:      # mini - mini2 aligned starts below 0
        assert counts[0] == (-1 if keep else 0)


def test_p2_aligned_mode_says_left_out_rois_on_the_console(
        tmp_path, monkeypatch, capsys):
    far = _with(tmp_path, "far.spe", (0.0, 2.0, 0.0), ["5 6"])
    _auto(tmp_path, monkeypatch, "Auto add (energy-aligned)", MINI, far)
    out = capsys.readouterr().out
    assert ("Auto add: ROI 5-6 of far.spe lies outside the energy range of "
            "the first spectrum and is left out") in out


def test_p2_help_texts_name_the_modes():
    # A032: the user guide replaces the help texts
    with open(os.path.join(REPO, "docs", "user-guide.md"),
              encoding="utf-8") as f:
        guide = f.read()
    for mode, _a, _k in ALIGNED_MODES:
        assert "| %s |" % mode in guide, mode
    assert "energy grid of the first one" in " ".join(guide.split())


@pytest.mark.parametrize("mode", ["Auto add", "Auto subtract (>= 0)",
                                  "Auto spe/chn convert",
                                  "Auto add (energy-aligned)",
                                  "Auto subtract (energy-aligned, >= 0)"])
def test_p2_configs_keep_and_load_the_mode(mode):
    """Old configs (known names) and new ones load into the dropdown and are
    stored back unchanged."""
    import plotSPE as P
    from plotspe.gui_modern import app as app_module
    from plotspe.gui_modern import config_bridge
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    state = config_bridge.state_from_store(
        {"config1": [], "config2": [dict(P.EXTRA_CONFIG[0],
                                         automation_var=mode)]})
    assert state.settings["automation_var"] == mode
    win = app_module.ModernWindow(state)
    try:
        win._preview_timer.stop()
        assert win.state.get("automation_var") == mode
    finally:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()


# --------------------------------------------------------------- Punkt 3
@pytest.mark.parametrize("divliv, label", [
    (True, "Sum of all raw ROIs (per second): 0.25\n"),
    (False, "Sum of all raw ROIs: 25\n")])
def test_p3_roi_dialog_labels_the_sum_like_the_report(gui, divliv, label):
    win = gui(MINI)                        # ROIs 2-4 (12), 5-6 (13); 100 s
    win.divliv.setChecked(divliv)
    win._act_roi()
    question = win.asked[-1]
    assert question.startswith(label)
    # A033 Punkt 6: then where the name "res" is set
    from plotspe.gui_modern import labels
    assert question.endswith("Save to res.txt?\n\n" + labels.OUTPUT_NAME_NOTE)


# --------------------------------------------------------------- Punkt 4
@pytest.mark.parametrize("axis", ["y1", "y2"])
@pytest.mark.parametrize("top", ["2000", "5000"])
def test_p4_down_leaves_a_flipped_axis_alone(make_win, big, axis, top):
    """A max at or below the min, set by hand: ↓ (and F5) writes nothing and
    says why — before, 2000 became 4000, still below the min 5000."""
    from PySide6.QtCore import Qt
    if axis == "y1":
        win = _y1_win(make_win, big, yrange1="5000", yrange2=top)

        def max_(): return win.yr2.text()
        name = "y"
    else:
        win = _all_on_y2_win(make_win, big, y2range1="5000", y2range2=top)

        def max_(): return win.state.get("y2range2")
        name = "y2"
    for key in (Qt.Key_Down, Qt.Key_F5):
        _key(win, key)
        assert max_() == top
        assert win.statusBar().currentMessage() == (
            "%s range max stays %s: it is not above the set %s range min 5000 "
            "(fix or clear the range to zoom)" % (name, top, name))


def test_p4_down_still_zooms_out_a_normal_axis(make_win, big):
    from PySide6.QtCore import Qt
    win = _y1_win(make_win, big, yrange1="5000", yrange2="5001")
    _key(win, Qt.Key_Down)
    assert win.yr2.text() == "10002"
    win = _y1_win(make_win, big, yrange2="2000")          # no min
    _key(win, Qt.Key_Down)
    assert win.yr2.text() == "4000"


# --------------------------------------------------------------- Punkt 5
@pytest.mark.parametrize("divliv", [True, False])
def test_p5_report_heading_without_rois(tmp_path, divliv):
    from plotspe.core.export import build_roi_report, write_roi_report
    report = build_roi_report([], [], [], "1", divliv)
    path = str(tmp_path / "roi.txt")
    write_roi_report(path, report["divisionlt"], report["combined_string"],
                     report["allroi_sum"], report["calculated_string"])
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if divliv:
        assert text.startswith("Results have been divided by livetime\n\n"
                               "Raw ROI count (per second):\n")
    else:
        assert text.startswith("\nRaw ROI count:\n")
        assert "per second" not in text and "divided" not in text


# --------------------------------------------------------- Punkt 6
from test_plot_roi_a019 import (BASE, ROI, curves, defined_rows,  # noqa: E402
                                make_state, needs_gnuplot, preview, reddish,
                                rgb, write_spe)

ALL_STYLES = ["Filled steps", "Steps", "Standard", "Standard filled",
              "Impulses"]


def whole_roi_spectrum(tmp_path, n=24):
    counts = [40 + (k * 7) % 13 for k in range(n)]
    return write_spe(str(tmp_path / "w.spe"), counts, [(0, n - 1)],
                     (1.5, 0.8, 0.004))


@needs_gnuplot
@pytest.mark.parametrize("way", ["Single plot energy", "Single plot channels"])
@pytest.mark.parametrize("style", ALL_STYLES)
@pytest.mark.parametrize("y2", [False, True])
def test_p6_whole_spectrum_roi_keeps_the_legend_entry(tmp_path, way, style,
                                                      y2):
    st = make_state([whole_roi_spectrum(tmp_path)], plotway=way,
                    plotstyle=style, transparency="0.5")
    if y2:
        st.rows[0].y_axis = 2
    cs = curves(st, tmp_path)
    titled = [c for c in cs if c["title"] == "s0"]
    assert len(titled) == 1                    # the legend entry is there
    assert titled[0]["color"] == BASE
    # ... but the spectrum's own colour draws nothing: no mixed colour
    assert not any(defined_rows(c) for c in cs if c["color"] == BASE)
    assert set().union(*(defined_rows(c) for c in cs if c["color"] == ROI)) \
        == set(range(24))
    if y2:
        assert " axes x1y2 " in titled[0]["text"]


@needs_gnuplot
def test_p6_png_standard_filled_has_no_mixed_colour_under_the_roi(
        tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    st = make_state([whole_roi_spectrum(tmp_path)], plotstyle="Standard filled",
                    plotway="Single plot channels", yrange1="0",
                    transparency="0.5")
    img, m = preview(st)
    for k in (3, 10, 17):
        r, g, b = rgb(img, m.px_of(k), m.bottom - 4)
        # only the half transparent ROI red on the background (grey: g == b);
        # before, the blue curve fill under it gave b >> g (136, 9, 75)
        assert r > g + 80 and abs(g - b) < 12, (k, (r, g, b))


@pytest.mark.parametrize("style", ALL_STYLES[:4])
def test_p6_matplotlib_keeps_the_legend_without_drawing_the_curve(tmp_path,
                                                                  style):
    import math
    from matplotlib.colors import to_hex
    from plotspe.core import mpl_backend
    from plotspe.gui_modern import driver
    spec = driver.build_plot_series(make_state(
        [whole_roi_spectrum(tmp_path)], plotstyle=style, mpl_usetex=False))
    ax = mpl_backend._build_figure(spec).axes[0]
    legend = ax.get_legend()
    assert legend is not None
    assert [t.get_text() for t in legend.get_texts()] == ["s0"]
    for line in ax.lines:                      # no curve piece in s0's colour
        if to_hex(line.get_color()) == BASE:
            assert len(line.get_xdata()) == 0
    for coll in ax.collections:
        cols = [to_hex(c) for c in coll.get_facecolor()] + \
               [to_hex(c) for c in coll.get_edgecolor()]
        if BASE in cols:
            assert not any(len(p.vertices) for p in coll.get_paths())
    from matplotlib.patches import StepPatch
    for p in ax.patches:
        if isinstance(p, StepPatch) and to_hex(p.get_edgecolor()) == BASE:
            assert all(math.isnan(v) for v in p.get_data().values)


# --------------------------------------------------------- Punkt 7
ONE = [(6, 6), (12, 15)]         # a 1-channel ROI next to a longer one


def one_channel_spectrum(tmp_path, n=24):
    counts = [40 + (k * 7) % 13 for k in range(n)]
    counts[6] = 300                                    # the ROI channel
    return write_spe(str(tmp_path / "o.spe"), counts, ONE, (1.5, 0.8, 0.004))


@needs_gnuplot
@pytest.mark.parametrize("way", ["Single plot energy", "Single plot channels"])
@pytest.mark.parametrize("style", ["Standard", "Standard filled"])
def test_p7_one_channel_roi_is_a_vertical_line(tmp_path, way, style):
    cs = curves(make_state([one_channel_spectrum(tmp_path)], plotway=way,
                           plotstyle=style), tmp_path)
    overlays = [c for c in cs if c["color"] == ROI]
    assert [c["style"] for c in overlays] == ["impulses",
                                             "filledcurves" if "filled" in style
                                             else "lines"]
    assert defined_rows(overlays[0]) == {6}
    (row,) = [r for r in overlays[0]["rows"] if r[-1] != "u"]
    want_x = 6 if "channels" in way else 1.5 + 0.8 * 6 + 0.004 * 36
    assert row[0] == pytest.approx(want_x) and row[1] == pytest.approx(300)


@needs_gnuplot
@pytest.mark.parametrize("style", ["Standard", "Standard filled"])
def test_p7_png_shows_the_one_channel_roi(tmp_path, monkeypatch, style):
    monkeypatch.chdir(tmp_path)
    st = make_state([one_channel_spectrum(tmp_path)], plotstyle=style,
                    plotway="Single plot channels", yrange1="0")
    img, m = preview(st)
    # a column through channel 6, from the axis up to the peak: red pixels
    reds = [py for py in range(int(m.top), int(m.bottom))
            if reddish(rgb(img, m.px_of(6), py))]
    assert len(reds) > 0.5 * (m.bottom - m.top) * 300 / 330, len(reds)


@pytest.mark.parametrize("style", ["Standard", "Standard filled"])
def test_p7_matplotlib_draws_the_one_channel_roi_as_vline(tmp_path, style):
    from matplotlib.colors import to_hex
    from plotspe.core import mpl_backend
    from plotspe.gui_modern import driver
    spec = driver.build_plot_series(make_state(
        [one_channel_spectrum(tmp_path)], plotstyle=style, mpl_usetex=False))
    s = spec["series"][0]
    ax = mpl_backend._build_figure(spec).axes[0]
    vlines = []
    for coll in ax.collections:
        if not hasattr(coll, "get_segments"):     # a filled area
            continue
        if ROI in [to_hex(c) for c in coll.get_edgecolor()]:
            for seg in coll.get_segments():
                (x0, y0), (x1, y1) = seg[0], seg[-1]
                if abs(x0 - x1) < 1e-9:
                    vlines.append((x0, min(y0, y1), max(y0, y1)))
    assert (pytest.approx(s["x"][6]), 0, pytest.approx(300)) in vlines


# --------------------------------------------------------- Punkt 8
@pytest.mark.parametrize("style", ["Filled steps", "Steps", "Standard",
                                   "Standard filled", "Impulses"])
def test_p8_matplotlib_cuts_a_roi_beyond_the_end(tmp_path, style):
    """ROI 18-30 on a 24-channel spectrum: drawn on 18..23 (gnuplot: the
    same), not left out."""
    from matplotlib.colors import to_hex
    from plotspe.core import mpl_backend
    from plotspe.gui_modern import driver
    counts = [40 + (k * 7) % 13 for k in range(24)]
    path = write_spe(str(tmp_path / "e.spe"), counts, [(18, 30)])
    spec = driver.build_plot_series(make_state([path], plotstyle=style,
                                               mpl_usetex=False))
    s = spec["series"][0]
    ax = mpl_backend._build_figure(spec).axes[0]
    xs = []
    for line in ax.lines:
        if to_hex(line.get_color()) == ROI:
            xs += list(line.get_xdata())
    from matplotlib.patches import StepPatch
    for p in ax.patches:
        if isinstance(p, StepPatch) and to_hex(p.get_edgecolor()) == ROI:
            e = list(p.get_data().edges)
            xs += [(a + b) / 2 for a, b in zip(e, e[1:])]
    for coll in ax.collections:
        if hasattr(coll, "get_segments") and \
                ROI in [to_hex(c) for c in coll.get_edgecolor()]:
            xs += [seg[0][0] for seg in coll.get_segments()]
    if "steps" in style.lower():
        assert sorted(xs) == pytest.approx(list(s["x"][18:24]))
    else:
        assert set(map(float, s["x"][18:24])) <= set(map(float, xs))


# --------------------------------------------------------------- A034 Punkt 4
def _long_mini(tmp_path, n=16):
    """mini (E = k keV, ROIs 2-4 and 5-6) with *n* channels, so that the
    ROI of mini2 (6..10 keV) fits in without being cut."""
    with open(MINI, encoding="utf-8") as f:
        lines = f.read().split("\n")
    i = lines.index("$DATA:")
    lines[i + 1] = "0 %d" % (n - 1)
    lines[i + 2:i + 2] = ["       1"] * (n - 8)
    path = tmp_path / "long_mini.spe"
    path.write_text("\n".join(lines), encoding="utf-8")
    return str(path)


def test_a034_mini2_roi_lands_at_its_energy_in_the_sum(tmp_path):
    # mini2: E = 2k, ROI 3-5 = 6..10 keV -> channels 6..10 of the first
    # spectrum (E = k): 6..10 keV in the sum, not channels 3..5
    first = _long_mini(tmp_path)
    _c, temp, _l, _r = sm.combine_spectra_aligned([first, MINI2])
    assert _roi_block(temp[11]) == ["2 4", "5 10"]   # 5-6 joins 6-10
    # and on the 8-channel mini itself 6..10 keV is cut at channel 7
    _c, temp, _l, _r = sm.combine_spectra_aligned([MINI, MINI2])
    assert _roi_block(temp[11]) == ["2 4", "5 7"]


def test_a034_bounds_between_channels_round_outward(tmp_path):
    first = _long_mini(tmp_path)
    # E = 0.3 + 2k: ROI 3-5 spans 6.3..10.3 keV -> 6..11 (nothing lost;
    # rounded to the nearest channel it would be 6..10 and cut 10.3 keV off)
    odd = _with(tmp_path, "odd.spe", (0.3, 2.0, 0.0), ["3 5"])
    _c, temp, _l, _r = sm.combine_spectra_aligned([first, odd])
    assert _roi_block(temp[11]) == ["2 4", "5 11"]
    # E = -0.3 + 2k: 5.7..9.7 keV -> 5..10
    assert sm.map_rois_to_grid(["4 4"], (-0.3, 2.0, 0.0), (0.0, 1.0, 0.0),
                               16) == ["7 8"]                # 7.7 keV
    assert sm.map_rois_to_grid(["3 5"], (-0.3, 2.0, 0.0), (0.0, 1.0, 0.0),
                               16) == ["5 10"]


def test_a034_outward_rounding_on_a_descending_grid():
    # reference E = 15 - k (16 channels): 6.3..10.3 keV lie between the
    # channels 8.7 and 4.7 -> 4..9
    assert sm.map_rois_to_grid(["3 5"], (0.3, 2.0, 0.0), (15.0, -1.0, 0.0),
                               16) == ["4 9"]


def test_a034_roi_touching_the_grid_edge_stays_inside():
    ref = (0.0, 1.0, 0.0)                     # grid -0.5 .. 7.5 keV
    # 7.4 keV (inside the last channel's interval) -> 7 7
    assert sm.map_rois_to_grid(["0 0"], (7.4, 1.0, 0.0), ref, 8) == ["7 7"]
    # -0.4 keV (inside channel 0's interval) -> 0 0
    assert sm.map_rois_to_grid(["0 0"], (-0.4, 1.0, 0.0), ref, 8) == ["0 0"]
    # 7.5 keV and -0.6 keV lie outside -> left out
    assert sm.map_rois_to_grid(["0 0"], (7.5, 1.0, 0.0), ref, 8) == []
    assert sm.map_rois_to_grid(["0 0"], (-0.6, 1.0, 0.0), ref, 8) == []
