"""Two independent y axes with a switch per spectrum (A005, a user's wish).

Every spectrum row carries ``y_axis`` (1 = primary, 2 = secondary); the
secondary axis has its own range, log scale and ticks (``config2`` keys
``y2range1``/``y2range2``/``logy2``/``y2tics``) next to the label, colour and
visibility it always had (``y2label``/``y2color``/``showy2``).

- data model: row field, config/session round trip, hardening, ``merge_config``,
  old configs (no ``y_axis``, no y2 keys) load on y1 with the defaults;
- gnuplot: ``axes x1y2`` for exactly the spectra on y2 (curve AND ROI
  overlays), the y2 block ONLY while some plotted spectrum is on y2 — without
  one not a single character changes (all 12 golden matrix configurations,
  even with non-default y2 settings);
- real gnuplot: preview, PNG, PDF and Multiple mode render without a gnuplot
  error; y1 and y2 ranges/log scales are independent (gnuplot's own GPVAL
  numbers); the preview's click mapping follows the wider right margin;
- the persistent interactive gnuplot forgets the y2 settings again.

The GUI switch and the matplotlib engine are in ``test_second_y_axis_gui.py``
and ``test_second_y_axis_mpl.py``. Everything runs in ``tmp_path`` and the
hermetic config of ``conftest.py``."""
import json
import os
import re
import shutil
import subprocess

import pytest

import plotSPE as P
from plotspe.core import configfile
from plotspe.core.gnuplot_backend import gp, gnuplot_executable, run_script
from plotspe.core.gnuplot_script import Y2_RESET_COMMANDS, build_plotlines
from plotspe.gui_modern import config_bridge, driver, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow
from tools.regression.goldcmp import same_bytes

from tests.test_efficiency_per_spectrum import MATRIX, _harness_state

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
GOLDEN = os.path.join(REPO, "tests", "golden")
DEFAULTS = P.EXTRA_CONFIG[0]
Y2_KEYS = ("y2range1", "y2range2", "logy2", "y2tics")
Y2_BLOCK = ["set ytics nomirror", "set y2tics", "set y2range [*:*]",
            "unset logscale y2"]


def _settings(**over):
    s = dict(DEFAULTS, outputname="out", roicolor="#ff0000",
             plotway="Single plot energy", displayroi=True)
    s.update(over)
    return s


@pytest.fixture
def trio(tmp_path):
    """mini.spe, mini2.spe and a third spectrum (a copy of mini) in tmp_path."""
    paths = []
    for name, src in (("mini.spe", "mini.spe"), ("mini2.spe", "mini2.spe"),
                      ("mini3.spe", "mini.spe")):
        dst = str(tmp_path / name)
        shutil.copyfile(os.path.join(FIXTURES, src), dst)
        paths.append(dst)
    return paths


def _row(path, axis=1, color="#0000ff", **kw):
    return SpectrumRow(file_path=path, color=color, y_axis=axis, **kw)


def _state(rows, **settings):
    return GuiState(rows=rows, settings=_settings(**settings))


def _fragments(plot_line, data="d.csv"):
    """The plot fragments of one ``plot …`` command, in order."""
    assert plot_line.startswith("plot ")
    # A019: a piece reads only its rows - '"d.csv" every ::a::b using'
    parts = re.split('(?="' + re.escape(data) + '" (?:every \\S+ )?using)',
                     plot_line[len("plot "):])
    return [p.rstrip(", ") for p in parts if p.strip()]


def _column(fragment):
    """Data column (1-based spectrum index) a fragment plots."""
    return int(re.search(r"\$(\d+)/1\.0", fragment).group(1))


def _plot_lines(cmds):
    return [c for c in cmds if c.startswith("plot ")]


def _without_y2(cmds):
    """The command list as it would be without the y2 additions."""
    return [c.replace(" axes x1y2", "") for c in cmds if c not in Y2_BLOCK]


# =========================================================================== #
# data model
# =========================================================================== #
def test_row_y_axis_round_trip_and_blank_slots_carry_none():
    state = GuiState(rows=[_row("a.spe", 2), _row("b.spe", 1)],
                     settings=dict(DEFAULTS))
    config1, config2 = state.to_config([{}] * 4, [dict(DEFAULTS)])
    assert [r.get("y_axis") for r in config1] == [2, 1, None, None]
    back = GuiState.from_config(config1, config2)
    assert [r.y_axis for r in back.rows] == [2, 1]
    assert [r.y_axis for r in back.copy().rows] == [2, 1]


def test_defaults_of_the_second_axis():
    assert (DEFAULTS["y2range1"], DEFAULTS["y2range2"]) == ("", "")
    assert DEFAULTS["logy2"] is False and DEFAULTS["y2tics"] is True
    assert SpectrumRow().y_axis == 1


def _old_config():
    """Before A005: rows without ``y_axis``, settings without the y2 keys."""
    return {"config1": [{"file_path": os.path.join(FIXTURES, "mini.spe"),
                         "button_color": "#0000ff", "dropdown_value": "line",
                         "small_text": "", "efficiency": "1",
                         "eff_mode": "scalar"},
                        {"file_path": os.path.join(FIXTURES, "mini2.spe"),
                         "button_color": "#00aa00", "dropdown_value": "line",
                         "small_text": ""}],
            "config2": [dict({k: v for k, v in DEFAULTS.items()
                             if k not in Y2_KEYS}, roicolor="#ff0000")]}


def test_old_config_loads_on_the_primary_axis(_isolated_config):
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(_old_config(), f)
    state = config_bridge.load_state()
    assert [r.y_axis for r in state.rows] == [1, 1]
    assert not any(k in state.settings for k in Y2_KEYS)
    # plots exactly as before: no y2 block, no "axes" (and no KeyError)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert not [c for c in cmds if "y2tics" in c or "y2range" in c
                or "logscale y2" in c or "axes" in c]
    # switching a row to y2 then uses the defaults of the missing keys
    state.rows[1].y_axis = 2
    assert [c for c in driver.build_gp_commands(state, "d.csv")
            if c in Y2_BLOCK] == Y2_BLOCK


@pytest.mark.parametrize("value, expected", [
    (2, 2), (2.0, 2), ("2", 2), (" 2 ", 2), (1, 1), ("1", 1), (3, 1), (0, 1),
    (-2, 1), (True, 1), (False, 1), ("y2", 1), ("zwei", 1), (None, 1),
    ([2], 1), ({"axis": 2}, 1)])
def test_row_y_axis_is_hardened(value, expected):
    parts = configfile.usable_parts(
        {"config1": [{"file_path": "a.spe", "y_axis": value}],
         "config2": [dict(DEFAULTS)]}, DEFAULTS)
    assert parts[0][0]["y_axis"] == expected
    assert GuiState.from_config(*parts).rows[0].y_axis == expected
    # merge_config (applying a .json) hardens the same way
    merged = configfile.merge_config(
        {}, {"config1": [{"file_path": "a.spe", "y_axis": value}],
             "config2": [dict(DEFAULTS)]}, DEFAULTS)
    assert merged["config1"][0]["y_axis"] == expected


def test_a_row_without_y_axis_gets_none_added_by_hardening():
    parts = configfile.usable_parts(
        {"config1": [{"file_path": "a.spe"}], "config2": [dict(DEFAULTS)]},
        DEFAULTS)
    assert "y_axis" not in parts[0][0]


@pytest.mark.parametrize("key, value, expected", [
    ("logy2", "false", False), ("logy2", "TRUE", True), ("logy2", "kaputt", False),
    ("logy2", [1], False), ("y2tics", "false", False), ("y2tics", "no", False),
    ("y2tics", "nein", True), ("y2tics", {"a": 1}, True),
    ("y2range1", 5, "5"), ("y2range1", "*", "*"), ("y2range2", 1e3, "1000.0"),
    ("y2range2", True, ""), ("y2range2", ["1"], "")])
def test_y2_settings_are_hardened(key, value, expected):
    template = {"config1": [], "config2": [dict(DEFAULTS, **{key: value})]}
    parts = configfile.usable_parts(template, DEFAULTS)
    assert parts[1][0][key] == expected
    assert configfile.merge_config({}, template, DEFAULTS)["config2"][0][key] == expected


def test_merge_fills_missing_y2_settings_from_the_defaults():
    template = _old_config()
    merged = configfile.merge_config({}, template, DEFAULTS)
    assert {k: merged["config2"][0][k] for k in Y2_KEYS} == {
        "y2range1": "", "y2range2": "", "logy2": False, "y2tics": True}


def _y2_state(trio):
    a, b, c = trio
    return _state([_row(a, 1), _row(b, 2), _row(c, 2)],
                  y2range1="1", y2range2="1e4", logy2=True, y2tics=False,
                  logcheck=False)


def _axes_of(state):
    return ([(r.file_path, r.y_axis) for r in state.rows],
            {k: state.settings[k] for k in Y2_KEYS})


def test_save_state_and_load_state_carry_axes_and_y2_settings(trio):
    state = _y2_state(trio)
    config_bridge.save_state(state)
    assert _axes_of(config_bridge.load_state()) == _axes_of(state)


def test_sessions_carry_axes_and_y2_settings(trio):
    state = _y2_state(trio)
    config_bridge.save_session("zwei Achsen", state)
    assert _axes_of(config_bridge.load_session("zwei Achsen")) == _axes_of(state)


def test_save_configuration_as_and_previous_json_carry_axes(trio, tmp_path):
    state = _y2_state(trio)
    template = str(tmp_path / "vorlage.json")
    config_bridge.export_config(template, state)
    data = configfile.read_object(template)
    assert [r["y_axis"] for r in data["config1"] if r.get("file_path")] == [1, 2, 2]
    assert {k: data["config2"][0][k] for k in Y2_KEYS} == _axes_of(state)[1]
    other = str(tmp_path / "andere.json")
    config_bridge.export_config(other, _state([_row(trio[0])]))
    config_bridge.apply_config_file(other, current_state=state)
    previous = configfile.read_object(config_bridge.previous_config_path())
    assert [r["y_axis"] for r in previous["config1"] if r.get("file_path")] == [1, 2, 2]
    config_bridge.apply_config_file(template)
    assert _axes_of(config_bridge.load_state()) == _axes_of(state)


def test_automation_rows_take_the_template_axis(trio, monkeypatch):
    import sys
    from plotspe import automation
    a, b, c = trio
    P.save_config([{"file_path": "x.spe", "y_axis": 2},
                   {"file_path": "y.spe", "y_axis": "kaputt"},
                   {"file_path": "", "button_color": None}],
                  [dict(DEFAULTS)])
    import shutil
    a2 = shutil.copyfile(a, a[:-4] + "_kopie.spe")  # a second, distinct file (A051 reads a twice-given file once)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", a, b, c, a2])
    state = automation._state_from_args()
    assert [r.y_axis for r in state.rows] == [2, 1, 1, 1]


# =========================================================================== #
# gnuplot command lists
# =========================================================================== #
@pytest.mark.parametrize("name, over, files", MATRIX, ids=[m[0] for m in MATRIX])
def test_no_spectrum_on_y2_leaves_every_golden_unchanged(tmp_path, monkeypatch,
                                                         name, over, files):
    """All 12 matrix configurations, with NON-default y2 settings and one
    extra spectrum on y2 that is disabled: not one character differs from
    the same configuration without them (command list), and the data is the
    committed golden."""
    from tests.test_second_x_axis import _script_of
    monkeypatch.chdir(tmp_path)
    plain = _script_of(tmp_path, _harness_state(tmp_path, name, over, files))
    state = _harness_state(tmp_path, name, over, files)
    state.settings.update(y2range1="3", y2range2="7", logy2=True, y2tics=False)
    state.rows.append(SpectrumRow(file_path=os.path.join(FIXTURES, "mini2.spe"),
                                  enabled=False, y_axis=2))
    gp_name = driver.export_gp(state)
    with open(gp_name, "rb") as f:
        assert f.read() == plain
    with open(name + ".csv", "rb") as f, \
            open(os.path.join(GOLDEN, "gp_data", name + ".csv"), "rb") as g:
        assert same_bytes(f.read(), g.read())


@pytest.mark.parametrize("plotway", ["Single plot energy", "Single plot channels"])
@pytest.mark.parametrize("displayroi", [True, False])
def test_one_of_two_on_y2_gets_axes_x1y2_with_its_roi_overlays(trio, plotway,
                                                               displayroi):
    a, b, _ = trio
    one = _state([_row(a, 1), _row(b, 2)], plotway=plotway, displayroi=displayroi)
    cmds = driver.build_gp_commands(one, "d.csv")
    frags = _fragments(_plot_lines(cmds)[0])
    # A019 (Filled steps in pieces, last channel its own box):
    # mini: curve 0-1 + box 7 + 2 overlays, mini2: curve 0-2, 6-7 + box 7
    # + 1 overlay (ROIs on); without ROIs curve + box each
    assert len(frags) == (8 if displayroi else 4)
    for frag in frags:
        on_y2 = _column(frag) == 2
        assert ("axes x1y2" in frag) == on_y2, frag
        if on_y2:   # right after the "using" spec, before "with"
            assert re.search(r"\) axes x1y2 with \w+ linecolor", frag), frag
    # the y2 block, right after the y1 log scale and before the labels
    at = cmds.index("unset logscale y")
    assert cmds[at + 1:at + 5] == Y2_BLOCK
    assert cmds[at + 5].startswith("set xlabel")
    # everything else exactly as without y2
    both_y1 = _state([_row(a, 1), _row(b, 1)], plotway=plotway,
                     displayroi=displayroi)
    assert _without_y2(cmds) == driver.build_gp_commands(both_y1, "d.csv")


def test_three_on_y2_and_all_on_y2(trio):
    a, b, c = trio
    some = _state([_row(a, 1), _row(b, 2), _row(c, 2), _row(a, 2)])
    frags = _fragments(_plot_lines(driver.build_gp_commands(some, "d.csv"))[0])
    assert {_column(f) for f in frags if "axes x1y2" in f} == {2, 3, 4}
    assert {_column(f) for f in frags if "axes x1y2" not in f} == {1}
    every = _state([_row(a, 2), _row(b, 2), _row(c, 2)])
    cmds = driver.build_gp_commands(every, "d.csv")
    frags = _fragments(_plot_lines(cmds)[0])
    assert len(frags) == 12 and all("axes x1y2" in f for f in frags)  # A019
    # A015: the empty y1 axis has no tics, so no "set ytics nomirror"
    assert [c for c in cmds if c in Y2_BLOCK] == Y2_BLOCK[1:]
    assert "unset ytics" in cmds and "set ytics" not in cmds


@pytest.mark.parametrize("plotway", ["Multiple plots energy", "Multiple plots channels"])
@pytest.mark.parametrize("output", ["interactive window", "png", "pdf"])
def test_multiple_plots_each_subplot_on_its_axis(trio, plotway, output, tmp_path,
                                                 monkeypatch):
    """Multiple mode: one plot per spectrum; the y2 settings are set once in
    the setup and the subplot of a y2 spectrum plots on y2."""
    monkeypatch.chdir(tmp_path)
    a, b, c = trio
    state = _state([_row(a, 1), _row(b, 2), _row(c, 1)], plotway=plotway,
                   outputradio=output, logy2=True, y2range1="1", y2range2="100")
    cmds = driver.build_gp_commands(state, "d.csv")
    plots = _plot_lines(cmds)
    assert len(plots) == 3
    assert ["axes x1y2" in p for p in plots] == [False, True, False]
    assert all(f.count("axes x1y2") == 1 for f in _fragments(plots[1])
               if "axes" in f)
    assert cmds.index("set logscale y2") < cmds.index(plots[0])
    assert "set y2range [1:100]" in cmds


@pytest.mark.parametrize("logcheck, logy2", [(False, True), (True, False),
                                             (True, True), (False, False)])
def test_log_scales_are_independent(trio, logcheck, logy2):
    a, b, _ = trio
    cmds = driver.build_gp_commands(
        _state([_row(a, 1), _row(b, 2)], logcheck=logcheck, logy2=logy2), "d.csv")
    assert ("set logscale y" in cmds) == logcheck
    assert ("unset logscale y" in cmds) == (not logcheck)
    assert ("set logscale y2" in cmds) == logy2
    assert ("unset logscale y2" in cmds) == (not logy2)


@pytest.mark.parametrize("lo, hi, expected", [
    ("", "", "set y2range [*:*]"), ("1", "1e4", "set y2range [1:1e4]"),
    (" 0 ", "*", "set y2range [0:*]"), ("*<100", "", "set y2range [*<100:*]"),
    ("-5", "  ", "set y2range [-5:*]")])
def test_y2_range_is_passed_on(trio, lo, hi, expected):
    a, b, _ = trio
    cmds = driver.build_gp_commands(
        _state([_row(a, 1), _row(b, 2)], yrange1="2", yrange2="9",
               y2range1=lo, y2range2=hi), "d.csv")
    assert expected in cmds
    assert "set yrange [2:9]" in cmds          # y1 untouched


def test_tics_switches(trio):
    a, b, _ = trio
    no_y1 = driver.build_gp_commands(
        _state([_row(a, 1), _row(b, 2)], ytics=False), "d.csv")
    assert "unset ytics" in no_y1
    assert "set ytics nomirror" not in no_y1   # would switch y1 tics on again
    no_y2 = driver.build_gp_commands(
        _state([_row(a, 1), _row(b, 2)], y2tics=False), "d.csv")
    assert "unset y2tics" in no_y2 and "set y2tics" not in no_y2


def test_build_plotlines_puts_axes_on_curve_and_overlays():
    files = [{"dashtype": "1", "color": "#000000", "label": "x",
              "count_len": 8, "koeff": ("0", "1", "0"), "y_axis": 2}]
    for channelja in (True, False):
        lines, _ = build_plotlines(channelja, files, "d", 1.0, "lines", True,
                                   "#ff0000", [["2 4", "5 6"]])
        # A019: a "lines" curve is drawn in pieces between the ROIs
        # (0-2, 4-5, 6-7) plus the two overlays — every one on y2
        assert len(lines) == 5 and all(" axes x1y2 with lines " in l
                                       for l in lines)
        files[0]["y_axis"] = 1
        lines1, _ = build_plotlines(channelja, files, "d", 1.0, "lines", True,
                                    "#ff0000", [["2 4", "5 6"]])
        assert not any("axes" in l for l in lines1)
        files[0]["y_axis"] = 2


# =========================================================================== #
# real gnuplot
# =========================================================================== #
def _gnuplot_available():
    try:
        return subprocess.run([gnuplot_executable(), "--version"],
                              capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


needs_gnuplot = pytest.mark.skipif(not _gnuplot_available(),
                                   reason="gnuplot not installed")


@pytest.fixture
def capture_runs(monkeypatch):
    """Every gnuplot run of ``plotting`` (preview and file output)."""
    runs = []
    real = plotting.run_script

    def run(cmds, **kw):
        proc = real(cmds, **kw)
        runs.append(proc)
        return proc
    monkeypatch.setattr(plotting, "run_script", run)
    return runs


def _no_gnuplot_error(proc):
    """Return code 0, no error and no warning — since A015 also with every
    spectrum on y2 (the empty y1 axis has no tics and no log scale)."""
    assert proc.returncode == 0, proc.stderr
    text = (proc.stderr or "").lower()
    assert "error" not in text and "warning" not in text, proc.stderr


_CASES = {
    "one of two on y2": lambda t: [_row(t[0], 1), _row(t[1], 2)],
    "all on y2": lambda t: [_row(t[0], 2), _row(t[1], 2), _row(t[2], 2)],
    "three on y2": lambda t: [_row(t[0], 1), _row(t[1], 2), _row(t[2], 2),
                              _row(t[0], 2)],
}


@needs_gnuplot
@pytest.mark.parametrize("case", list(_CASES))
@pytest.mark.parametrize("logs", [(False, True), (True, False)])
def test_preview_renders_without_gnuplot_error(trio, tmp_path, monkeypatch,
                                                capture_runs, case, logs):
    monkeypatch.chdir(tmp_path)
    state = _state(_CASES[case](trio), logcheck=logs[0], logy2=logs[1])
    png = plotting.render_preview_png(state)
    assert plotting._valid_png(png)
    # the preview is a Single plot
    _no_gnuplot_error(capture_runs[-1])
    assert plotting.last_preview_map() is not None


@needs_gnuplot
@pytest.mark.parametrize("output, magic", [("png", b"\x89PNG"), ("pdf", b"%PDF")])
@pytest.mark.parametrize("plotway", ["Single plot energy", "Multiple plots channels"])
@pytest.mark.parametrize("case", list(_CASES))
def test_png_and_pdf_render_without_gnuplot_error(trio, tmp_path, monkeypatch,
                                                  capture_runs, output, magic,
                                                  plotway, case):
    monkeypatch.chdir(tmp_path)
    state = _state(_CASES[case](trio), outputradio=output, plotway=plotway,
                   logy2=True, y2range1="0.5", y2range2="20")
    outputs = plotting.plot_to_file(state)
    assert len(outputs) == (1 if plotway.startswith("Single")
                            else len(state.rows))
    for path in outputs:
        with open(path, "rb") as f:
            assert f.read(4) == magic
    _no_gnuplot_error(capture_runs[-1])


def _gnuplot_axis_ranges(state, tmp_path):
    """gnuplot's own y and y2 ranges after plotting *state*."""
    data = str(tmp_path / "d.csv").replace("\\", "/")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(
            state, state.enabled_filenames())))
    out = str(tmp_path / "r.png").replace("\\", "/")
    cmds = [c for c in driver.build_gp_commands(state, data)
            if not c.startswith("set terminal")]
    proc = run_script(["set terminal pngcairo", 'set output "%s"' % out] + cmds
                      + ["unset output", 'set print "-"',
                         'print "RANGES ", GPVAL_Y_MIN, " ", GPVAL_Y_MAX, " ", '
                         'GPVAL_Y2_MIN, " ", GPVAL_Y2_MAX'],
                      cwd=str(tmp_path), timeout=60)
    _no_gnuplot_error(proc)
    line = [l for l in proc.stdout.splitlines() if l.startswith("RANGES")][0]
    return tuple(float(v) for v in line.split()[1:])


@needs_gnuplot
def test_gnuplot_axes_are_independent(trio, tmp_path):
    """mini (counts 1..8) on y1, mini2 (counts 8..1) on y2, Standard lines:
    autoscaled, a linear axis ends at 8, a log axis at 10 — whichever axis
    is logarithmic, the other one is not; fixed ranges stay each axis' own."""
    a, b, _ = trio
    rows = lambda: [_row(a, 1), _row(b, 2)]  # noqa: E731
    lin_log = _gnuplot_axis_ranges(_state(rows(), plotstyle="Standard",
                                          displayroi=False, logcheck=False,
                                          logy2=True), tmp_path)
    assert (lin_log[1], lin_log[3]) == (8.0, 10.0)
    log_lin = _gnuplot_axis_ranges(_state(rows(), plotstyle="Standard",
                                          displayroi=False, logcheck=True,
                                          logy2=False), tmp_path)
    assert (log_lin[1], log_lin[3]) == (10.0, 8.0)
    fixed = _gnuplot_axis_ranges(_state(rows(), plotstyle="Standard",
                                        displayroi=False, yrange1="0",
                                        yrange2="20", y2range1="2",
                                        y2range2="50"), tmp_path)
    assert fixed == (0.0, 20.0, 2.0, 50.0)


# --------------------------------------------------------------------------- #
# preview: dark styling of y2 and the click mapping with the wider margin
# --------------------------------------------------------------------------- #
def test_dark_overrides_colour_y2_tics_and_label(trio):
    a, b, _ = trio
    head = lambda st: plotting._preview_commands(  # noqa: E731
        st, "d.csv", "p.png")
    with_y2 = head(_state([_row(a, 1), _row(b, 2)], showy2=True))
    fg = 'textcolor rgb "%s"' % plotting._PREVIEW_FG
    plot_at = next(i for i, c in enumerate(with_y2) if c.startswith("plot"))
    overrides = with_y2[with_y2.index("set y2label \"Counts\" textcolor rgb "
                                      "\"#000000\"") + 1:plot_at]
    assert "set y2tics " + fg in overrides
    assert "set y2label " + fg in overrides
    assert "set ytics " + fg in overrides
    # y2 tics off: never switched back on by the restyle
    off = head(_state([_row(a, 1), _row(b, 2)], y2tics=False))
    assert not [c for c in off if c.startswith("set y2tics")]
    # without y2 the preview script is exactly as before (no y2tics line)
    none = head(_state([_row(a, 1), _row(b, 1)]))
    assert not [c for c in none if "y2tics" in c]


def _border_column_is_bright(img, x, top, bottom):
    """True when the column x is the light preview border all the way down
    the middle of the plot area."""
    fg = (0xd6, 0xdb, 0xe3)
    hits = 0
    rows = range(int(top + (bottom - top) * 0.2), int(bottom - (bottom - top) * 0.2), 9)
    for y in rows:
        best = 0
        for dx in (-1, 0, 1):
            p = img.pixel(x + dx, y)
            rgb = ((p >> 16) & 255, (p >> 8) & 255, p & 255)
            if all(abs(c - f) < 60 for c, f in zip(rgb, fg)):
                best = 1
        hits += best
    return hits == len(list(rows))


@needs_gnuplot
def test_preview_mapping_follows_the_wider_right_margin(trio, tmp_path, monkeypatch):
    """With y2 tics the plot area ends further left; the mapping printed by
    gnuplot moves with it: the right border line sits at ``map.right``, x
    of a pixel maps back to the same data x, and the x range is unchanged."""
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.chdir(tmp_path)
    a, b, _ = trio
    kw = dict(plotway="Single plot channels", displayroi=False, plotstyle="Standard")
    plotting.render_preview_png(_state([_row(a, 1), _row(b, 1)], **kw))
    plain = plotting.last_preview_map()
    png = plotting.render_preview_png(_state([_row(a, 1), _row(b, 2)],
                                             y2range1="0", y2range2="100000",
                                             **kw))
    m = plotting.last_preview_map()
    assert m.right < plain.right - 20                 # the margin grew
    assert (m.x_min, m.x_max) == (plain.x_min, plain.x_max)
    assert abs(m.left - plain.left) < 2
    img = QImage(png)
    assert _border_column_is_bright(img, round(m.right), m.top, m.bottom)
    assert not _border_column_is_bright(img, round(plain.right), m.top, m.bottom)
    for x in (m.x_min, (m.x_min + m.x_max) / 2, m.x_max):
        assert m.x_at(m.px_of(x)) == pytest.approx(x)
    assert m.x_at(m.right) == pytest.approx(m.x_max)


# --------------------------------------------------------------------------- #
# the persistent interactive gnuplot
# --------------------------------------------------------------------------- #
class _FakeGp:
    def __init__(self):
        self.cmds = []

    def alive(self):                    # A010: the session checks it
        return True

    def c(self, command):
        self.cmds.append(command)

    def save(self, data, filename="tmp.dat", delimiter=" "):
        pass


def test_interactive_window_forgets_the_y2_settings(trio, monkeypatch):
    """A plot without y2 after one with y2 first resets the y2 settings in
    the persistent gnuplot (it would keep "set y2tics", the log scale …);
    the first plot of a session and plots that keep y2 send nothing extra."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b, _ = trio
    session = plotting.InteractiveSession()
    y1 = _state([_row(a, 1), _row(b, 1)])
    y2 = _state([_row(a, 1), _row(b, 2)], logy2=True)
    session.plot(y1)
    fake = session._gp
    data = fake.cmds[-1].split('"')[1]
    assert fake.cmds == driver.build_gp_commands(y1, data)
    for state, reset in ((y2, False), (y2, False), (y1, True), (y1, False)):
        fake.cmds.clear()
        session.plot(state)
        prefix = list(Y2_RESET_COMMANDS) if reset else []
        assert fake.cmds == prefix + driver.build_gp_commands(state, data)
    # A012 punkt 23: the grid at the y2 tics is undone as well
    assert Y2_RESET_COMMANDS == ("set ytics mirror", "unset y2tics",
                                 "unset logscale y2", "set y2range [*:*]",
                                 "set grid noy2tics")


# =========================================================================== #
# a missing ROI colour no longer breaks the automation
# =========================================================================== #
def _run_program(tmp_path, *args):
    env = dict(os.environ, PLOTSPE_CONFIG=str(tmp_path / "cfg" / "plotConfig.json"),
               QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
    return subprocess.run([__import__("sys").executable,
                           os.path.join(REPO, "plotSPE.py"), *args],
                          cwd=str(tmp_path), env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          timeout=180)


def _roi_case(tmp_path, mode, roicolor_key):
    """mini.spe (two $ROI ranges) + a minimal template whose settings
    lack ``roicolor`` (``missing``) or have it null (``null``)."""
    os.makedirs(tmp_path / "cfg", exist_ok=True)
    spe = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), spe)
    settings = {"automation_var": mode, "outputname": "auto",
                "displayroi": True, "outputradio": "png"}
    if roicolor_key == "null":
        settings["roicolor"] = None
    template = str(tmp_path / "vorlage.json")
    with open(template, "w", encoding="utf-8") as f:
        json.dump({"config1": [{"file_path": spe}], "config2": [settings]}, f)
    return spe, template


@pytest.mark.parametrize("roicolor_key", ["missing", "null"])
def test_auto_gp_export_without_roi_colour_writes_the_script(tmp_path, roicolor_key):
    spe, template = _roi_case(tmp_path, "Auto gp-export", roicolor_key)
    proc = _run_program(tmp_path, spe, template)
    assert "Automation error" not in proc.stdout, proc.stdout
    with open(tmp_path / "auto.gp", encoding="utf-8") as f:
        script = f.read()
    plot = [l for l in script.splitlines() if l.startswith("plot ")][0]
    # the two ROI overlays in the fallback colour, as matplotlib draws them
    assert plot.count('linecolor rgb "#ff0000" dashtype 1 title ""') == 2


def test_stored_config_with_null_roi_colour_runs_the_automation(tmp_path):
    os.makedirs(tmp_path / "cfg")
    spe = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), spe)
    with open(tmp_path / "cfg" / "plotConfig.json", "w", encoding="utf-8") as f:
        json.dump({"config1": [{"file_path": ""}],
                   "config2": [dict(DEFAULTS, automation_var="Auto gp-export",
                                    outputname="auto", roicolor=None)]}, f)
    proc = _run_program(tmp_path, spe)
    assert "Automation error" not in proc.stdout, proc.stdout
    assert os.path.getsize(tmp_path / "auto.gp") > 0


@needs_gnuplot
def test_auto_plot_without_roi_colour_renders(tmp_path):
    spe, template = _roi_case(tmp_path, "Auto plot", "missing")
    proc = _run_program(tmp_path, spe, template)
    assert "Automation error" not in proc.stdout, proc.stdout
    with open(tmp_path / "auto.png", "rb") as f:
        assert f.read(4) == b"\x89PNG"


def test_roi_colour_fallback_only_replaces_a_missing_colour(trio):
    a, _, _ = trio
    for value, expected in ((None, "#ff0000"), ("#00ff00", "#00ff00")):
        state = _state([_row(a)], roicolor=value)
        plot = _plot_lines(driver.build_gp_commands(state, "d.csv"))[0]
        assert plot.count('linecolor rgb "%s" dashtype 1 title ""' % expected) == 2
    state = _state([_row(a)])
    del state.settings["roicolor"]
    assert '"#ff0000" dashtype 1 title ""' in _plot_lines(
        driver.build_gp_commands(state, "d.csv"))[0]
