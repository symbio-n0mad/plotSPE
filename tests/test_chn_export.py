"""Exports from a ``.chn`` run on a real ``.spe`` next to it; manual
conversion; "Auto chn-to-spe" (A003).

Every export that makes files from spectra (CSV, xlsx, HDTV, Add, Subtract,
the energy-aligned variants, Rebin, ``.gp``) first creates the ``.spe`` next
to each ``.chn`` — an existing one is used, never overwritten — and the
output names derive from the ``.spe``. Plotting, the ROI count and the
metadata create no ``.spe``. All files live in ``tmp_path``; no window is
shown (offscreen), config files are hermetic (``conftest.py``)."""
import os
import shutil
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chn_bytes as cb  # noqa: E402

import plotSPE as P  # noqa: E402
from plotspe import automation  # noqa: E402
from plotspe.core import chn  # noqa: E402
from plotspe.core.fsutil import read_text_lines  # noqa: E402
from plotspe.core.spe import parse_file  # noqa: E402
from plotspe.gui_modern import driver  # noqa: E402
from plotspe.gui_modern.state import (  # noqa: E402
    AUTOMATION_MODES, GuiState, SpectrumRow, user_roi_key)

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def _listing(folder):
    return sorted(os.listdir(str(folder)))


@pytest.fixture
def work(tmp_path, monkeypatch):
    """cwd = tmp_path/out; the spectra in "tmp_path/Daten ä" (blank, umlaut):
    mini.CHN (the .chn of mini.spe) and zwei.chn (other counts)."""
    out = tmp_path / "out"
    data = tmp_path / "Daten ä"
    out.mkdir()
    data.mkdir()
    shutil.copyfile(os.path.join(FIXTURES, "mini.chn"), str(data / "mini.CHN"))
    with open(str(data / "zwei.chn"), "wb") as f:
        f.write(cb.chn_bytes([1, 1, 1, 1, 1, 1, 1, 1], real_ticks=5500,
                             live_ticks=5000, trailer_kwargs=dict(
                                 energy=(0.0, 1.0, 0.0))))
    monkeypatch.chdir(out)
    return data


def _state(*paths, **settings):
    s = dict(DEFAULTS, outputname="out", roicolor="#ff0000", eff_var="1")
    s.update(settings)
    return GuiState(rows=[SpectrumRow(file_path=p, color="#0000ff") for p in paths],
                    settings=s)


# =========================================================================== #
# driver.exports_on_spe
# =========================================================================== #
def test_exports_on_spe_creates_the_spe_and_restores_the_list(work):
    a, b = str(work / "mini.CHN"), str(work / "zwei.chn")
    state = _state(a, b)
    with driver.exports_on_spe(state) as swap:
        assert state.enabled_filenames() == [str(work / "mini.spe"),
                                             str(work / "zwei.spe")]
        assert swap.notes == ["Created mini.spe", "Created zwei.spe"]
        assert swap.path(a) == str(work / "mini.spe")
        assert swap.path("other.spe") == "other.spe"
    assert state.enabled_filenames() == [a, b]
    assert _listing(work) == ["mini.CHN", "mini.spe", "zwei.chn", "zwei.spe"]
    assert parse_file(str(work / "mini.spe"))[9] == [str(c) for c in range(1, 9)]


def test_existing_matching_spe_is_used_and_left_untouched(work):
    a = str(work / "mini.CHN")
    mine = str(work / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), mine)   # same measurement
    before = _bytes(mine), os.stat(mine).st_mtime_ns
    state = _state(a)
    with driver.exports_on_spe(state) as swap:
        assert state.enabled_filenames() == [mine]
        assert swap.notes == ["Used existing mini.spe"]
    assert (_bytes(mine), os.stat(mine).st_mtime_ns) == before


def test_an_older_spe_of_the_same_name_is_not_exported(work):
    """mini.spe holds another measurement (mini2) — the export takes
    the .chn's data from a new minix.spe; mini.spe stays byte-identical."""
    a = str(work / "mini.CHN")
    old = str(work / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), old)
    before = _bytes(old)
    state = _state(a)
    with driver.exports_on_spe(state) as swap:
        assert state.enabled_filenames() == [str(work / "minix.spe")]
        assert swap.notes == ["mini.spe differs from mini.CHN (older measurement?)"
                              " — exported from new minix.spe"]
        driver.csv_export(state)
    assert _bytes(old) == before
    # read like a spectrum: the CSV is written in the platform's code page
    rows = [l.split() for l in read_text_lines(str(work / "minix.csv"))
            if not l.startswith("#")]
    assert [r[2] for r in rows] == [str(c) for c in range(1, 9)]


def test_disabled_rows_and_spe_rows_are_left_alone(work):
    a, b = str(work / "mini.CHN"), str(work / "zwei.chn")
    spe = os.path.join(FIXTURES, "mini2.spe")
    state = _state(spe, a, b)
    state.rows[2].enabled = False
    with driver.exports_on_spe(state):
        assert [r.file_path for r in state.rows] == [spe, str(work / "mini.spe"), b]
    assert _listing(work) == ["mini.CHN", "mini.spe", "zwei.chn"]


def test_read_only_folder_exports_from_memory(work, monkeypatch):
    a = str(work / "mini.CHN")

    def refuse(path, data, overwrite):
        raise PermissionError(13, "Permission denied", path)

    monkeypatch.setattr(chn, "_write_new", refuse)
    state = _state(a, outputname="Summe")
    with driver.exports_on_spe(state) as swap:
        assert state.enabled_filenames() == [a]
        assert len(swap.notes) == 1 and "in memory" in swap.notes[0]
        driver.csv_export(state)        # goes on (reads the .chn in memory)
    assert "mini.spe" not in _listing(work)


def test_broken_chn_stops_the_export_with_a_clear_error(work):
    bad = str(work / "kaputt.chn")
    with open(bad, "wb") as f:
        f.write(b"\x00" * 50)
    state = _state(str(work / "mini.CHN"), bad)
    with pytest.raises(chn.ChnError, match="kaputt.chn is no ORTEC"):
        with driver.exports_on_spe(state):
            pytest.fail("the export must not run")
    assert state.enabled_filenames() == [str(work / "mini.CHN"), bad]


def test_user_rois_and_calibration_follow_the_chn_for_the_export(work):
    a = str(work / "mini.CHN")
    state = _state(a, displayroi=True)
    state.add_user_roi(a, 2, 4)
    state.set_energy_cal(a, [1.0, 2.0, 0.0])
    plain = driver.build_gp_commands(state, "d.dat")
    spe_key = user_roi_key(str(work / "mini.spe"))
    with driver.exports_on_spe(state):
        assert driver.build_gp_commands(state, "d.dat") == plain
    assert spe_key not in state.user_rois and spe_key not in state.energy_cal
    assert state.user_rois_for(a) == [(2, 4)]


# =========================================================================== #
# every export action of the window
# =========================================================================== #
@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win_for(qapp, monkeypatch):
    """A window over the given rows; every question is answered "Yes", the
    rebin factor is 2, an error box fails the test. The theme style sheet is
    left as it is (see test_inputs.track)."""
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from plotspe.gui_modern import app as app_module

    monkeypatch.setattr(app_module, "theme_qss", lambda dark=True: qapp.styleSheet())
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: QMessageBox.Yes))
    shown = []
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: shown.append(a[2])))
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: shown.append(a[2])))

    def error(*args, **kwargs):
        raise AssertionError("error box: %s" % (args[2],))

    monkeypatch.setattr(QMessageBox, "critical", staticmethod(error))
    monkeypatch.setattr(QInputDialog, "getInt", staticmethod(lambda *a, **k: (2, True)))
    made = []

    def make(*paths, **settings):
        win = app_module.ModernWindow(_state(*paths, **settings))
        win._preview_timer.stop()
        win.shown = shown
        made.append(win)
        return win

    yield make
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


@pytest.mark.parametrize("action, outputs", [
    ("_act_csv", ["Daten ä/mini.csv", "Daten ä/zwei.csv"]),
    ("_act_xlsx", ["Daten ä/mini.xlsx", "Daten ä/zwei.xlsx"]),
    ("_act_hdtv", ["Daten ä/mini.spe-hdtv.spc", "Daten ä/mini.spe-hdtv.spc_cal",
                   "Daten ä/zwei.spe-hdtv.spc", "Daten ä/zwei.spe-hdtv.spc_cal"]),
    ("_act_add", ["out/out.spe"]),
    ("_act_subtract", ["out/out.spe"]),
    ("_act_add_aligned", ["out/out.spe"]),
    ("_act_subtract_aligned", ["out/out.spe"]),
    ("_act_rebin", ["out/out_rebin2.spe"]),
    ("_act_export_gp", ["out/out.gp", "out/out.csv"]),
])
def test_every_export_action_works_on_the_spe_next_to_the_chn(
        work, win_for, action, outputs, monkeypatch):
    if action == "_act_xlsx":
        # the folder with an umlaut works since A007 (no intermediate CSV)
        pytest.importorskip("openpyxl")
    root = os.path.dirname(str(work))
    if action == "_act_export_gp":
        # A027: "Save gnuplot script (.gp)" asks for the file name
        from PySide6.QtWidgets import QFileDialog
        monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(
            lambda *a, **k: (os.path.join(root, "out", "out.gp"), "")))
    a, b = str(work / "mini.CHN"), str(work / "zwei.chn")
    win = win_for(a, b)
    getattr(win, action)()
    for out in outputs:
        assert os.path.isfile(os.path.join(root, out)), out
    assert {"mini.spe", "zwei.spe"} <= set(_listing(work))
    assert [r.file_path for r in win.state.rows] == [a, b]     # list unchanged
    message = win.statusBar().currentMessage()
    assert "Created mini.spe" in message
    assert (message.split(" · ")[0].endswith("done")
            or message.startswith(("Exported", "Saved")))


def test_export_results_match_the_same_export_from_a_spe(work, win_for):
    """Add over the .chn pair writes the same counts and times as Add over
    the .spe files made from them."""
    a, b = str(work / "mini.CHN"), str(work / "zwei.chn")
    win_for(a, b)._act_add()
    first = parse_file("out.spe")
    win_for(str(work / "mini.spe"), str(work / "zwei.spe"), outputname="ref")._act_add()
    second = parse_file("ref.spe")
    assert first[9] == second[9] == [str(c + 1) for c in range(1, 9)]
    assert first[2] == second[2] == "200 220"


def test_rebin_takes_the_selected_chn(work, win_for):
    a, b = str(work / "mini.CHN"), str(work / "zwei.chn")
    win = win_for(a, b)
    win.table.table.setCurrentCell(1, 1)
    assert win._selected_row_path() == b
    win._act_rebin()
    assert parse_file("out_rebin2.spe")[9] == ["2", "2", "2", "2"]


def test_existing_spe_survives_an_export_action(work, win_for):
    mine = str(work / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), mine)
    before = _bytes(mine)
    win = win_for(str(work / "mini.CHN"))
    win._act_hdtv()
    assert _bytes(mine) == before
    with open(str(work / "minix.spe-hdtv.spc"), encoding="utf-8") as f:
        assert [z for z in f.read().splitlines() if not z.startswith("#")] \
            == [str(c) for c in range(1, 9)]
    assert win.statusBar().currentMessage() == (
        "HDTV export done · mini.spe differs from mini.CHN (older measurement?)"
        " — exported from new minix.spe")


def test_new_measurement_under_the_old_name(work, win_for):
    """A realistic scenario: export, save a NEW measurement as the same
    .chn, export again. The second export has the new data, the first .spe
    is untouched, and a third export adds no further file."""
    a = str(work / "mini.CHN")
    win_for(a)._act_csv()
    first_spe = _bytes(str(work / "mini.spe"))
    with open(a, "wb") as f:
        f.write(cb.chn_bytes([100] * 8, real_ticks=5500, live_ticks=5000))
    win = win_for(a, outputname="zwei")
    assert driver.spectrum_view(win.state)["counts"] == [100.0] * 8
    win._act_csv()
    assert _bytes(str(work / "mini.spe")) == first_spe
    # read like a spectrum: the CSV is written in the platform's code page
    rows = [l.split() for l in read_text_lines(str(work / "minix.csv"))
            if not l.startswith("#")]
    assert [r[2] for r in rows] == ["100"] * 8
    assert win.statusBar().currentMessage().startswith(
        "CSV export done · mini.spe differs from mini.CHN")
    before = _listing(work)
    win._act_csv()
    assert [n for n in _listing(work) if n.endswith(".spe")] == ["mini.spe", "minix.spe"]
    assert win.statusBar().currentMessage() == (
        "CSV export done · mini.spe differs from mini.CHN (older measurement?)"
        " — used matching minix.spe")
    assert set(_listing(work)) - set(before) == {"minixx.csv"}


def test_plot_preview_roi_count_and_metadata_create_no_spe(work, win_for):
    a = str(work / "mini.CHN")
    win = win_for(a, displayroi=True, outputname="r")
    win._refresh_preview()
    win._update_roi_panel()
    driver.write_roi_report_file(driver.roi_raw(win.state))
    driver.metadata(win.state)
    assert _listing(work) == ["mini.CHN", "zwei.chn"]


# =========================================================================== #
# Export > Convert .chn to .spe…
# =========================================================================== #
def _action_texts(win):
    # never QAction.menu() (PySide 6.11.1): the window keeps its menus
    return {a.text() for m in win._menus for a in m.actions()}


def test_convert_menu_converts_the_picked_files(work, win_for, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    mine = str(work / "zwei.spe")
    with open(mine, "wb") as f:
        f.write(b"meins")
    same = str(work / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), same)
    bad = str(work / "kaputt.Chn")
    with open(bad, "wb") as f:
        f.write(b"nonsense" * 10)
    picked = {}

    def fake_open(parent, title, start, flt, **kwargs):  # A012: options=
        picked["filter"] = flt
        return [str(work / "mini.CHN").replace("\\", "/"), str(work / "zwei.chn"), bad], ""

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(fake_open))
    win = win_for()
    assert "Convert .chn to .spe…" in _action_texts(win)
    win._act_convert_chn()
    assert "*.chn" in picked["filter"].lower() and "*.spe" not in picked["filter"]
    assert _bytes(same) == _bytes(os.path.join(FIXTURES, "mini.spe"))
    assert _bytes(mine) == b"meins"
    assert parse_file(str(work / "zweix.spe"))[9] == ["1"] * 8
    assert not os.path.exists(str(work / "kaputt.spe"))
    (summary,) = win.shown
    assert summary.startswith("Converted: 1   Skipped: 1   Errors: 1")
    assert "mini.CHN: mini.spe already exists (same measurement)" in summary
    assert "zwei.chn -> zweix.spe (zwei.spe differs from zwei.chn (older measurement?))" in summary
    assert "kaputt.Chn" in summary


def test_convert_menu_cancelled_does_nothing(work, win_for, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: ([], "")))
    win = win_for()
    win._act_convert_chn()
    assert win.shown == [] and _listing(work) == ["mini.CHN", "zwei.chn"]


def test_drop_of_a_chn_adds_and_shows_it(work, win_for):
    from test_inputs import _drop
    win = win_for()
    path = str(work / "mini.CHN").replace("\\", "/")
    ev = _drop(win, [path])
    assert ev.accepted
    win._commit_state()
    assert [r.file_path for r in win.state.rows] == [os.path.normpath(path)]
    view = driver.spectrum_view(win.state)
    assert view["counts"] == [float(c) for c in range(1, 9)]
    assert _listing(work) == ["mini.CHN", "zwei.chn"]


# =========================================================================== #
# automation
# =========================================================================== #
def test_auto_chn_to_spe_mode_is_appended():
    """configs store the mode's NAME; the known modes keep their order (A024
    put the batch evaluation next to the ROI count and made the two
    conversions one switch)."""
    # A031: the dropdown is grouped (configs store the NAME, the order is
    # the groups'); every mode of before is still there
    assert AUTOMATION_MODES[0] == "No automation"
    for name in ["Auto plot", "Auto gp-export", "Auto ROI count",
                 "Auto peak evaluation", "Auto ROI evaluation",
                 "Auto add", "Auto subtract (>= 0)",
                 "Auto subtract (neg. allowed)", "Auto spe-to-csv",
                 "Auto to xlsx", "Auto to HDTV", "Auto metadata export",
                 "Auto spe/chn convert"]:
        assert name in AUTOMATION_MODES
    assert set(AUTOMATION_MODES) - {"No automation"} == set(automation._DISPATCH)
    # the conversion stands in the dialog's group "Convert"
    from plotspe.gui_modern.state import AUTOMATION_GROUPS
    assert "Auto spe/chn convert" in dict(AUTOMATION_GROUPS)["Convert"]


def test_auto_chn_to_spe_converts_the_arguments(work, monkeypatch, capsys):
    mine = str(work / "zwei.spe")
    with open(mine, "wb") as f:
        f.write(b"meins")
    P.save_config([], [dict(DEFAULTS, automation_var="Auto chn-to-spe")])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", str(work / "mini.CHN"),
                                      str(work / "zwei.chn"),
                                      os.path.join(FIXTURES, "mini.spe")])
    config_before = _bytes(P.CONFIG_FILE)
    assert P.should_run_automation() is True
    P.main()
    assert parse_file(str(work / "mini.spe"))[9] == [str(c) for c in range(1, 9)]
    assert _bytes(mine) == b"meins"
    assert parse_file(str(work / "zweix.spe"))[9] == ["1"] * 8
    assert _bytes(P.CONFIG_FILE) == config_before
    text = capsys.readouterr().out
    # A024: the old name runs as the switch; the fixture mini.spe would get
    # a .chn — its mini.chn exists already (same measurement), skipped
    assert "Automation: Auto spe/chn convert" in text
    assert "Converted: 2   Skipped: 1   Errors: 0" in text
    assert "mini.spe: mini.chn already exists (same measurement)" in text
    assert "zwei.spe differs from zwei.chn (older measurement?)" in text


def test_auto_chn_to_spe_is_kept_in_the_window(qapp, monkeypatch):
    from plotspe.gui_modern import app as app_module
    monkeypatch.setattr(app_module, "theme_qss", lambda dark=True: qapp.styleSheet())
    win = app_module.ModernWindow(_state(automation_var="Auto chn-to-spe"))
    try:
        assert win.state.get("automation_var") == "Auto chn-to-spe"
        win._commit_state()
        assert win.state.settings["automation_var"] == "Auto chn-to-spe"
        # A024: it shows and is saved as the mode it runs as
        assert win.automation_status.text().endswith("Auto spe/chn convert")
        assert win.state.to_config([], [])[1][0]["automation_var"] == \
            "Auto spe/chn convert"
    finally:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()


@pytest.mark.parametrize("mode, outputs", [
    ("Auto to HDTV", ["Daten ä/mini.spe-hdtv.spc"]),
    ("Auto spe-to-csv", ["Daten ä/mini.csv"]),
    ("Auto to xlsx", ["Daten ä/mini.xlsx", "Daten ä/zwei.xlsx"]),
    ("Auto add", ["out/out.spe"]),
    ("Auto subtract (>= 0)", ["out/out.spe"]),
    ("Auto gp-export", ["out/out.gp"]),
])
def test_automation_exports_run_on_the_spe(work, monkeypatch, capsys, mode, outputs):
    P.save_config([], [dict(DEFAULTS, automation_var=mode, outputname="out")])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", str(work / "mini.CHN"),
                                      str(work / "zwei.chn")])
    P.main()
    root = os.path.dirname(str(work))
    for out in outputs:
        assert os.path.isfile(os.path.join(root, out)), out
    assert {"mini.spe", "zwei.spe"} <= set(_listing(work))
    text = capsys.readouterr().out
    assert "Automation: Created mini.spe" in text
    assert "Automation error" not in text


@pytest.mark.parametrize("mode", ["Auto ROI count", "Auto metadata export"])
def test_automation_reports_create_no_spe(work, monkeypatch, capsys, mode):
    P.save_config([], [dict(DEFAULTS, automation_var=mode, outputname="out")])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", str(work / "mini.CHN")])
    P.main()
    assert os.path.isfile("out.txt")
    assert _listing(work) == ["mini.CHN", "zwei.chn"]
    assert "Automation error" not in capsys.readouterr().out


def test_automation_with_a_broken_chn_reports_and_does_not_crash(work, monkeypatch, capsys):
    bad = str(work / "kaputt.chn")
    with open(bad, "wb") as f:
        f.write(b"\x01" * 64)
    P.save_config([], [dict(DEFAULTS, automation_var="Auto to HDTV")])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", bad])
    P.main()
    text = capsys.readouterr().out
    assert "Automation error (Auto to HDTV): kaputt.chn is no ORTEC .chn file" in text
    assert _listing(work) == ["kaputt.chn", "mini.CHN", "zwei.chn"]


def test_a_channel_offset_is_reported_on_loading_and_in_the_metadata(work, win_for):
    """The offset is read but not applied — the user is told when the
    file is added and in "Show metadata"."""
    path = str(work / "off.chn")
    with open(path, "wb") as f:
        f.write(cb.chn_bytes([4, 5, 6], channel_offset=1000))
    win = win_for()
    win._open_inputs([path])
    message = win.statusBar().currentMessage()
    assert message.startswith("Added 1 spectrum file · off.chn: channel offset 1000")
    report = driver.metadata(win.state)
    assert "\noff.chn: channel offset 1000 in the file — not applied" in report["combined_string"]
    assert "off.chn: channel offset 1000" in report["per_file_info"][0]
    win._open_inputs([str(work / "mini.CHN")])
    assert "offset" not in win.statusBar().currentMessage()


# =========================================================================== #
# Rebin works on a copy of the cached parse result (point 9)
# =========================================================================== #
@pytest.mark.parametrize("name", ["roi.spe", "mini.CHN"])
def test_rebin_three_times_gives_three_times_the_same_output(work, name):
    """driver.rebin_spectrum wrote into _parse_spe's shared result: the
    second rebin of the same file halved the ROIs again and appended
    "(rebinned x2)" once more. Now every rebin is the same — .spe and .chn."""
    if name == "roi.spe":
        shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), str(work / name))
    path = str(work / name)
    state = _state(path)
    outputs = []
    for _ in range(3):
        output_name, temp_list, countlist, livet, realt = driver.rebin_spectrum(state, 2)
        P.save_output_file(output_name, temp_list, countlist, livet, realt)
        outputs.append(_bytes(output_name))
    assert outputs[0] == outputs[1] == outputs[2]
    out = parse_file("out_rebin2xx.spe")
    assert out[9] == ["3", "7", "11", "15"]
    assert out[10][3].endswith(" (rebinned x2)")
    assert "(rebinned x2) (rebinned x2)" not in out[10][3]
    if name == "roi.spe":
        assert out[11][out[11].index("$ROI:"):][:4] == ["$ROI:", "2", "1 2", "2 3"]
    assert driver._parse_spe(path) == parse_file(path)     # cache untouched
