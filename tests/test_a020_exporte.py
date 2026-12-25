"""A020: exports compute and label consistently (golden check, part 2).

Punkt 1: ROI report with livetime division — the "Sum of all raw ROIs from
all files" is divided too, the raw heading says "(per second)", the sums are
rounded like the single values.
"""

import os

import pytest

from plotspe.core.export import build_roi_report, write_roi_report

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")
MINI2 = os.path.join(FIXTURES, "mini2.spe")


# --------------------------------------------------------------- Punkt 1
def _spe(name, live, real=None):
    """The fields of a parsed spectrum the ROI report reads."""
    spe = [None] * 12
    spe[1] = name
    spe[2] = "%s %s" % (live, real if real is not None else live)
    spe[9] = ["0"] * 16
    return spe


def _report(roi_results, lives, efficy="1", divliv=True):
    temp = [_spe("f%d" % i, lt) for i, lt in enumerate(lives)]
    roilist = [["%d %d" % (2 * j, 2 * j + 1) for j in range(len(r))]
               for r in roi_results]
    return build_roi_report(roi_results, temp, roilist, efficy, divliv)


def _written(tmp_path, report):
    path = str(tmp_path / "roi.txt")
    write_roi_report(path, report["divisionlt"], report["combined_string"],
                     report["allroi_sum"], report["calculated_string"])
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_p1_sum_of_all_files_is_divided_by_livetime(tmp_path):
    # 12 counts in 100 s, 12 counts in 200 s: 0.12 + 0.06 counts per second
    report = _report([[12], [12]], [100, 200])
    assert report["allroi_sum"] == pytest.approx(0.18)
    text = _written(tmp_path, report)
    assert "Sum of all raw ROIs from all files:\n0.18\n" in text
    assert "\n24\n" not in text                 # not the undivided raw sum


def test_p1_raw_heading_says_per_second_only_when_divided(tmp_path):
    divided = _written(tmp_path, _report([[12]], [100], divliv=True))
    assert "Raw ROI count (per second):\n" in divided
    plain = _written(tmp_path, _report([[12]], [100], divliv=False))
    assert "Raw ROI count:\n" in plain
    assert "per second" not in plain
    assert "Sum of all raw ROIs from all files:\n12\n" in plain


def test_p1_sums_are_rounded_like_the_single_values(tmp_path):
    # 10/100 + 20/100 = 0.30000000000000004 as a float sum
    report = _report([[10, 20], [10, 20]], [100, 100], efficy="1")
    assert "all= 0.3\n" in report["combined_string"]
    assert "0.30000000000000004" not in report["combined_string"]
    assert "0.30000000000000004" not in report["calculated_string"]
    assert str(report["allroi_sum"]) == "0.6"
    for msg in report["per_file_messages"]:
        assert "0.30000000000000004" not in msg
    assert "0.6000000000000001" not in _written(tmp_path, report)


def test_p1_without_division_the_report_is_unchanged(tmp_path):
    report = _report([[12, 13], [12]], [100, 200], divliv=False)
    assert report["combined_string"] == (
        "f0: (0 1)= 12.0; (2 3)= 13.0;; all= 25.0\n"
        "f1: (0 1)= 12.0;; all= 12.0\n")
    assert report["allroi_sum"] == 37
    assert report["divisionlt"] == ""


# --------------------------------------------------------------- Punkt 2
def _csv_lines(tmp_path, spe_text, divliv=False):
    from plotspe.core.export import csv_export_files
    src = tmp_path / "s.spe"
    src.write_text(spe_text, encoding="utf-8")
    csv_export_files([str(src)], "1", divliv)
    with open(str(tmp_path / "s.csv"), encoding="utf-8") as f:
        return f.read().split("\n")


def _mini_text():
    with open(MINI, encoding="utf-8") as f:
        return f.read()


def test_p2_csv_head_names_the_coefficients(tmp_path):
    head = _csv_lines(tmp_path, _mini_text())[0]
    assert head.endswith(", efficiency: 1, calibration: 0.0 1.0 0.0")
    assert "[" not in head and "\\n" not in head


def test_p2_csv_head_reads_a_real_calibration(tmp_path):
    text = _mini_text().replace("0.0 1.0 0.0", "-1.25 0.5 1e-06")
    head = _csv_lines(tmp_path, text)[0]
    assert head.endswith("calibration: -1.25 0.5 1e-06")


def test_p2_csv_head_without_mca_cal_uses_ener_fit(tmp_path):
    text = _mini_text().split("$MCA_CAL:")[0].replace("0.0 1.0", "2.0 3.0")
    head = _csv_lines(tmp_path, text)[0]
    assert head.endswith("calibration: 2.0 3.0 0.0")


def test_p2_rest_of_the_csv_is_unchanged(tmp_path):
    lines = _csv_lines(tmp_path, _mini_text(), divliv=True)
    assert lines[0].startswith("#" + str(tmp_path / "s.spe")
                               + ", live time: 100, efficiency: 1, ")
    assert lines[1] == ("#Channel Energy Counts Counts(efficiency-corrected) "
                        "Countrate(efficiency-corrected)")
    assert lines[2] == "0 0.0 1 1.0 0.01"
    assert lines[9] == "7 7.0 8 8.0 0.08"


# --------------------------------------------------------------- Punkt 3
def _copy(tmp_path, src, name, cal=None):
    """A copy of *src* as *name*, its $MCA_CAL/$ENER_FIT k1 replaced."""
    with open(src, encoding="utf-8") as f:
        text = f.read()
    if cal is not None:
        k0, k1, k2 = cal
        own = "0.0 2.0 0.0" if "0.0 2.0 0.0" in text else "0.0 1.0 0.0"
        text = text.replace(own, "%r %r %r" % (k0, k1, k2))
        text = text.replace("$ENER_FIT:\n" + own[:7], "$ENER_FIT:\n%r %r" % (k0, k1))
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_p3_calibrations_differ_by_more_than_half_a_channel():
    from plotspe.core.spectrum_math import calibrations_differ
    assert not calibrations_differ((0, 1, 0), (0, 1, 0), 8)
    assert calibrations_differ((0, 1, 0), (0, 2, 0), 8)
    assert calibrations_differ((0, 1, 0), (0.6, 1, 0), 8)        # offset 0.6 ch
    assert not calibrations_differ((0, 1, 0), (0.4, 1, 0), 8)    # 0.4 ch: quiet
    # a recalibration in the last digits over 16k channels: < 1/2 channel
    assert not calibrations_differ((1.2, 0.25, 1e-9), (1.21, 0.250001, 1e-9),
                                   16384)
    # the same gain drift is more than half a channel at the top end
    assert calibrations_differ((0, 0.25, 0), (0, 0.2502, 0), 16384)
    assert calibrations_differ((0, 1, 0), (0, 1, 1e-4), 1000)     # k2 counts
    assert calibrations_differ((5, 0, 0), (6, 0, 0), 8)           # flat ref


@pytest.mark.parametrize("which", ["add", "subtract"])
def test_p3_channelwise_core_warns_and_computes_as_before(which):
    from plotspe.core import spectrum_math as sm
    fn = sm.combine_spectra if which == "add" else sm.subtract_spectra_core
    plain = fn([MINI, MINI2])
    warnings = []
    warned = fn([MINI, MINI2], warnings=warnings)
    assert warned[0] == plain[0] and warned[2:] == plain[2:]
    assert warned[1] == plain[1]
    assert len(warnings) == 1
    text = warnings[0]
    assert text.startswith("WARNING: the spectra have different energy "
                           "calibrations")
    assert "mini.spe: 0 1 0" in text and "mini2.spe: 0 2 0" in text
    assert "Channelwise %s" % which in text
    assert '"%s (energy-aligned)"' % which.capitalize() in text


@pytest.mark.parametrize("which", ["add", "subtract"])
def test_p3_same_calibration_gives_no_warning(tmp_path, which):
    from plotspe.core import spectrum_math as sm
    fn = sm.combine_spectra if which == "add" else sm.subtract_spectra_core
    other = _copy(tmp_path, MINI2, "same.spe", cal=(0.0, 1.0, 0.0))
    warnings = []
    fn([MINI, other], warnings=warnings)
    assert warnings == []
    near = _copy(tmp_path, MINI2, "near.spe", cal=(0.0, 1.0001, 0.0))
    fn([MINI, near], warnings=warnings)
    assert warnings == []


def _auto(tmp_path, monkeypatch, mode, *files):
    import sys
    import plotSPE as P
    from plotspe import automation
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.chdir(out)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", *files])
    monkeypatch.setattr(P, "load_config", lambda: (
        [], [dict(P.EXTRA_CONFIG[0], automation_var=mode, outputname="res",
                  eff_var="1")]))
    automation.run_automation()
    with open(str(out / "res.spe"), encoding="utf-8") as f:
        return f.read()


@pytest.mark.parametrize("mode, prefix, golden", [
    ("Auto add", "Auto add: ", "add/g_add.spe"),
    ("Auto subtract (neg. allowed)", "Auto subtract: ", None)])
def test_p3_automation_warns_on_the_console(tmp_path, monkeypatch, capsys,
                                            mode, prefix, golden):
    written = _auto(tmp_path, monkeypatch, mode, MINI, MINI2)
    out = capsys.readouterr().out
    assert prefix + "WARNING: the spectra have different energy calibrations" in out
    assert "energy-aligned" in out
    if golden:      # the result file is the same as before
        with open(os.path.join(REPO, "tests", "golden", "auto", golden),
                  encoding="utf-8") as f:
            assert written == f.read()


def test_p3_automation_is_quiet_with_equal_calibrations(tmp_path, monkeypatch,
                                                         capsys):
    other = _copy(tmp_path, MINI2, "same.spe", cal=(0.0, 1.0, 0.0))
    _auto(tmp_path, monkeypatch, "Auto add", MINI, other)
    assert "WARNING" not in capsys.readouterr().out


@pytest.fixture
def gui(monkeypatch, tmp_path):
    """``gui(*paths)``: a window whose "save as …?" questions are recorded
    and answered Yes."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication, QMessageBox
    import plotSPE as P
    from plotspe.gui_modern import app as app_module
    from plotspe.gui_modern.state import GuiState, SpectrumRow
    qapp = QApplication.instance() or QApplication([])
    monkeypatch.setattr(app_module, "theme_qss",
                        lambda dark=True: qapp.styleSheet())
    asked = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda *a, **k: asked.append(a[2]) or QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(
        lambda *a, **k: pytest.fail("error box: %s" % (a[2],))))
    out = tmp_path / "gui_out"
    out.mkdir()
    monkeypatch.chdir(out)
    made = []

    def make(*paths):
        state = GuiState(
            rows=[SpectrumRow(file_path=p, color="#0000ff") for p in paths],
            settings=dict(P.EXTRA_CONFIG[0], outputname="res",
                          roicolor="#ff0000", eff_var="1"))
        win = app_module.ModernWindow(state)
        win._preview_timer.stop()
        win.statusBar().clearMessage()
        win.asked = asked
        made.append(win)
        return win

    yield make
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


@pytest.mark.parametrize("action, what", [("_act_add", "Add"),
                                          ("_act_subtract", "Subtract")])
def test_p3_window_warns_in_the_dialog_and_the_status_bar(gui, action, what):
    win = gui(MINI, MINI2)
    getattr(win, action)()
    assert win.asked[0].startswith("WARNING: the spectra have different "
                                   "energy calibrations")
    assert "save as res.spe?" in win.asked[0]
    msg = win.statusBar().currentMessage()
    assert msg.startswith("%s done — WARNING: different energy calibrations"
                          % what)
    assert "%s (energy-aligned)" % what in msg


@pytest.mark.parametrize("action", ["_act_add_aligned",
                                    "_act_subtract_aligned"])
def test_p3_window_energy_aligned_does_not_warn(gui, action):
    win = gui(MINI, MINI2)
    getattr(win, action)()
    assert "WARNING" not in win.asked[0]
    assert "WARNING" not in win.statusBar().currentMessage()


def test_p3_window_equal_calibrations_do_not_warn(gui, tmp_path):
    other = _copy(tmp_path, MINI2, "same.spe", cal=(0.0, 1.0, 0.0))
    win = gui(MINI, other)
    win._act_add()
    assert "WARNING" not in win.asked[0]
    assert win.statusBar().currentMessage() == "Add done"


# --------------------------------------------------------------- Punkt 4
def _roi_block(footer):
    n = int(footer[1])
    assert footer[0] == "$ROI:"
    return footer[2:2 + n]


@pytest.mark.parametrize("aligned", [False, True])
def test_p4_subtract_keeps_only_the_samples_rois(aligned):
    from plotspe.core import spectrum_math as sm
    fn = sm.subtract_spectra_aligned if aligned else sm.subtract_spectra_core
    _counts, temp, _lt, _rt = fn([MINI, MINI2])      # mini2: ROI 3 5
    assert _roi_block(temp[11]) == ["2 4", "5 6"]     # mini's own
    _counts, temp, _lt, _rt = fn([MINI2, MINI])
    assert _roi_block(temp[11]) == ["3 5"]


@pytest.mark.parametrize("aligned", [False, True])
def test_p4_add_keeps_the_union(aligned):
    from plotspe.core import spectrum_math as sm
    fn = sm.combine_spectra_aligned if aligned else sm.combine_spectra
    _counts, temp, _lt, _rt = fn([MINI, MINI2])
    if aligned:     # mini2's 3-5 (6..10 keV) is mini's 6-7 (A021 Punkt 1)
        assert _roi_block(temp[11]) == ["2 4", "5 7"]
    else:
        assert _roi_block(temp[11]) == ["2 6"]        # 2-4, 3-5, 5-6 merged


def test_p4_subtracted_file_has_the_samples_rois(tmp_path, monkeypatch):
    from plotspe.core.roi import find_roi
    _auto(tmp_path, monkeypatch, "Auto subtract (>= 0)", MINI, MINI2)
    assert find_roi(str(tmp_path / "out" / "res.spe")) == ["2 4", "5 6"]


# --------------------------------------------------------------- Punkt 5
def test_p5_auto_goldens_cover_the_new_cases():
    """The golden matrix (tools/regression/auto_goldens.py) holds the
    energy-aligned Add/Subtract, Subtract with another live/real ratio and
    ROI count with livetime division over unequal livetimes."""
    from tools.regression import auto_goldens as ag
    by_key = {e["key"]: e for e in ag.ENTRIES}
    # since A021 Punkt 2 through the real automation modes
    assert by_key["add_aligned"]["mode"] == "Auto add (energy-aligned)"
    assert by_key["sub_aligned"]["mode"] == (
        "Auto subtract (energy-aligned, neg. allowed)")
    assert by_key["sub_ratio"]["files"] == [ag.M1, ag.M3]
    assert by_key["roi_lt"]["over"] == {"divliv_var": True}
    for key in ("add_aligned", "sub_aligned", "sub_ratio", "roi_lt"):
        for out in by_key[key]["outputs"]:
            assert os.path.isfile(os.path.join(
                REPO, ag.GOLD, key, os.path.basename(out)))


def _parsed_times(path):
    from plotspe.core.spe import parse_file
    spe = parse_file(path)
    live, real = spe[2].split()
    return int(live), int(real), spe


def test_p5_live_and_real_ratios_differ_in_the_fixture():
    l1, r1, _ = _parsed_times(MINI)
    l3, r3, _ = _parsed_times(os.path.join(FIXTURES, "mini3.spe"))
    assert l1 / r1 != l3 / r3
    # normalising on realtime would choose differently scaled counts
    assert l3 / l1 != r3 / r1


def test_p5_subtract_normalises_on_livetime_and_rounds_half_to_even():
    from plotspe.core.spectrum_math import subtract_spectra_core
    counts, _temp, live, real = subtract_spectra_core(
        [MINI, os.path.join(FIXTURES, "mini3.spe")])
    # mini * 50/100 - mini3: -1.5, 0, 0.5, 1, 1.5, 2, 2.5, 3
    assert counts == [-2, 0, 0, 1, 2, 2, 2, 3]
    assert (live, real) == ("50", "100")


# The harness switch "[energy-aligned]" (A020 Punkt 5) gave way to the real
# automation modes in A021 Punkt 2 (tests/test_a021_nachlese.py).
