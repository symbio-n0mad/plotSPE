"""Optional second x axis in another unit or in channels (A006, a user's
wish) — settings, gnuplot command lists, real gnuplot runs, preview and
the persistent interactive gnuplot.

- settings ``x2_unit`` / ``x2tics`` / ``x2label_auto``: defaults, hardening,
  ``merge_config``, sessions, *Save configuration as…*, ``previous``; an
  old config without the keys loads and plots exactly as before;
- ``x2_unit = "off"``: every golden command list byte-identical (all 12
  matrix configurations, even with non-default x2 settings);
- with a unit: the x2 axis is a copy of x1 (gnuplot's own GPVAL numbers:
  x2 range = x1 range, x1 range as without the second axis) that carries
  the unit's ticks; every unit renders without a gnuplot error — linear and
  log x, an x1 range from 0 and below, Single and Multiple, preview/PNG/PDF,
  with a second y axis (A005), file ROIs and user ROIs;
- channels as x2 lie on the calibration (linear and quadratic, file and
  override); without a calibration (channel = energy) a note instead.

The matplotlib engine is in ``test_second_x_axis_mpl.py``, the dialog in
``test_second_x_axis_gui.py``. Everything runs in ``tmp_path`` and the
hermetic config of ``conftest.py``."""
import json
import math
import os
import re
import shutil
import subprocess
import sys

import pytest

import plotSPE as P
from plotspe.core import configfile
from plotspe.core.gnuplot_backend import gp, gnuplot_executable, run_script
from plotspe.core.gnuplot_script import X2_RESET_COMMANDS, Y2_RESET_COMMANDS
from plotspe.gui_modern import config_bridge, driver, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key
from tools.regression.goldcmp import same_bytes

from tests.test_efficiency_per_spectrum import MATRIX, _harness_state

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
GOLDEN = os.path.join(REPO, "tests", "golden")
DEFAULTS = P.EXTRA_CONFIG[0]
X2_KEYS = ("x2_unit", "x2tics", "x2label_auto")
ALL_UNITS = ["channels", "eV", "keV", "MeV", "GeV", "J", "fJ", "EHz", "cm-1",
             "nm", "pm", "angstrom"]
CAL1 = (0.0, 0.7, 1e-5)      # quadratic, E(0) = 0 (k0 = 0)
CAL2 = (-0.3, 1.4, 0.0)      # linear, E < 0 at channel 0


def _write_spe(path, n, koeff, peak=0.4):
    """A synthetic Maestro .spe: n channels, one peak, one ROI, the
    calibration *koeff* in $ENER_FIT/$MCA_CAL."""
    counts = [int(1000 * math.exp(-((c - n * peak) / (n * 0.02)) ** 2)
                  + 50 + c % 7) for c in range(n)]
    lines = ["$SPEC_ID:", "syn", "$SPEC_REM:", "DET# 1", "$DATE_MEA:",
             "01/01/2024 00:00:00", "$MEAS_TIM:", "100 110", "$DATA:",
             "0 %d" % (n - 1)]
    lines += ["%8d" % c for c in counts]
    lines += ["$ROI:", "1", "%d %d" % (int(n * (peak - 0.02)), int(n * (peak + 0.02))),
              "$PRESETS:", "Live Time", "100", "0", "$ENER_FIT:",
              "%r %r" % koeff[:2], "$MCA_CAL:", "3", "%r %r %r" % koeff]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


@pytest.fixture
def spectra(tmp_path):
    """syn1 (4096 channels, CAL1), syn2 (2048 channels, CAL2) and a copy of
    mini.spe (no calibration: channel = energy) in tmp_path."""
    a = _write_spe(str(tmp_path / "syn1.spe"), 4096, CAL1)
    b = _write_spe(str(tmp_path / "syn2.spe"), 2048, CAL2, peak=0.6)
    c = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), c)
    return a, b, c


def _settings(**over):
    s = dict(DEFAULTS, outputname="out", roicolor="#ff0000",
             plotway="Single plot energy", displayroi=True, showx2=True)
    s.update(over)
    return s


def _row(path, axis=1, color="#0000ff", **kw):
    return SpectrumRow(file_path=path, color=color, y_axis=axis, **kw)


def _state(rows, **settings):
    return GuiState(rows=rows, settings=_settings(**settings))


def _tics_of(cmd):
    """``[(position, label)]`` of a ``set x2tics … (…)`` command."""
    return [(float(pos), label) for label, pos in
            re.findall(r'"([^"]*)" ([-+0-9.eE]+)', cmd)]


def _x2_lines(cmds):
    return [c for c in cmds if "x2" in c or c == "set xtics nomirror"]


# =========================================================================== #
# settings
# =========================================================================== #
def test_defaults():
    assert DEFAULTS["x2_unit"] == "off"
    assert DEFAULTS["x2tics"] is True
    assert DEFAULTS["x2label_auto"] is True


@pytest.mark.parametrize("value, expected", [
    ("pm", "pm"), (" nm ", "nm"), ("channels", "channels"), ("off", "off"),
    ("Wellenlänge", "off"), ("PM", "off"), (3, "off"), (None, "off"),
    (True, "off"), (["pm"], "off"), ({"u": "pm"}, "off")])
def test_x2_unit_is_hardened(value, expected):
    template = {"config1": [], "config2": [dict(DEFAULTS, x2_unit=value)]}
    assert configfile.usable_parts(template, DEFAULTS)[1][0]["x2_unit"] == expected
    merged = configfile.merge_config({}, template, DEFAULTS)
    assert merged["config2"][0]["x2_unit"] == expected


@pytest.mark.parametrize("key, value, expected", [
    ("x2tics", "false", False), ("x2tics", "no", False), ("x2tics", "TRUE", True),
    ("x2tics", [1], True), ("x2label_auto", "false", False),
    ("x2label_auto", "off", False), ("x2label_auto", "kaputt", True),
    ("x2label_auto", {"a": 1}, True)])
def test_x2_flags_are_hardened(key, value, expected):
    template = {"config1": [], "config2": [dict(DEFAULTS, **{key: value})]}
    assert configfile.usable_parts(template, DEFAULTS)[1][0][key] == expected
    assert configfile.merge_config({}, template, DEFAULTS)["config2"][0][key] == expected


def test_stored_config_is_hardened_on_loading(_isolated_config, spectra):
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump({"config1": [{"file_path": spectra[0]}],
                   "config2": [dict(DEFAULTS, x2_unit="lightyears",
                                    x2label_auto="false")]}, f)
    state = config_bridge.load_state()
    assert state.settings["x2_unit"] == "off"
    assert state.settings["x2label_auto"] is False


def _old_config(spectrum):
    """Before A006: settings without the x2 keys, x2 label shown."""
    return {"config1": [{"file_path": spectrum, "button_color": "#0000ff",
                         "dropdown_value": "line", "small_text": ""}],
            "config2": [dict({k: v for k, v in DEFAULTS.items()
                              if k not in X2_KEYS},
                             roicolor="#ff0000", showx2=True, x2label="E2")]}


def test_old_config_loads_and_plots_as_before(_isolated_config, spectra):
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(_old_config(spectra[0]), f)
    state = config_bridge.load_state()
    assert not any(k in state.settings for k in X2_KEYS)
    cmds = driver.build_gp_commands(state, "d.csv")
    assert 'set x2label "E2" textcolor rgb "#000000"' in cmds
    assert _x2_lines(cmds) == ['set x2label "E2" textcolor rgb "#000000"']
    # saving does not add the keys either
    config_bridge.save_state(state)
    stored = configfile.read_object(_isolated_config)
    assert not any(k in stored["config2"][0] for k in X2_KEYS)


def test_merge_fills_missing_x2_settings_from_the_defaults(spectra):
    merged = configfile.merge_config({}, _old_config(spectra[0]), DEFAULTS)
    assert {k: merged["config2"][0][k] for k in X2_KEYS} == {
        "x2_unit": "off", "x2tics": True, "x2label_auto": True}


def _x2_state(spectra):
    return _state([_row(spectra[0]), _row(spectra[1])], x2_unit="pm",
                  x2tics=False, x2label_auto=False, x2label="λ",
                  x2color="#123456")


def _x2_of(state):
    return {k: state.settings[k] for k in X2_KEYS + ("x2label", "x2color")}


def test_save_state_and_load_state_carry_x2_settings(spectra):
    state = _x2_state(spectra)
    config_bridge.save_state(state)
    assert _x2_of(config_bridge.load_state()) == _x2_of(state)


def test_sessions_carry_x2_settings(spectra):
    state = _x2_state(spectra)
    config_bridge.save_session("Wellenlänge", state)
    assert _x2_of(config_bridge.load_session("Wellenlänge")) == _x2_of(state)


def test_save_configuration_as_and_previous_json_carry_x2(spectra, tmp_path):
    state = _x2_state(spectra)
    template = str(tmp_path / "vorlage.json")
    config_bridge.export_config(template, state)
    data = configfile.read_object(template)
    assert {k: data["config2"][0][k] for k in _x2_of(state)} == _x2_of(state)
    other = str(tmp_path / "andere.json")
    config_bridge.export_config(other, _state([_row(spectra[0])]))
    config_bridge.apply_config_file(other, current_state=state)
    previous = configfile.read_object(config_bridge.previous_config_path())
    assert previous["config2"][0]["x2_unit"] == "pm"
    config_bridge.apply_config_file(template)
    assert _x2_of(config_bridge.load_state()) == _x2_of(state)


# =========================================================================== #
# golden neutrality
# =========================================================================== #
def _script_of(tmp_path, state):
    """The exported script of *state* (bytes), written aside in tmp_path/ref
    so the names in the compared export stay the same."""
    ref = tmp_path / "ref"
    ref.mkdir(exist_ok=True)
    here = os.getcwd()
    os.chdir(str(ref))
    try:
        with open(driver.export_gp(state), "rb") as f:
            return f.read()
    finally:
        os.chdir(here)


@pytest.mark.parametrize("name, over, files", MATRIX, ids=[m[0] for m in MATRIX])
def test_x2_off_leaves_every_golden_unchanged(tmp_path, monkeypatch, name, over,
                                              files):
    """All 12 matrix configurations with NON-default x2 settings but
    ``x2_unit = "off"``: not one character differs from the same
    configuration with the default x2 settings; the data is the golden."""
    monkeypatch.chdir(tmp_path)
    plain = _script_of(tmp_path, _harness_state(tmp_path, name, over, files))
    state = _harness_state(tmp_path, name, over, files)
    state.settings.update(x2_unit="off", x2tics=False, x2label_auto=False)
    gp_name = driver.export_gp(state)
    with open(gp_name, "rb") as f:
        assert f.read() == plain
    with open(name + ".csv", "rb") as f, \
            open(os.path.join(GOLDEN, "gp_data", name + ".csv"), "rb") as g:
        assert same_bytes(f.read(), g.read())


def test_secondary_axes_golden_with_x2_settings_but_no_unit(tmp_path, monkeypatch):
    """The golden of the plain x2 label (``secondary_axes``): with every x2
    setting but ``x2_unit`` changed — and with channels on a channel plot,
    which is no second unit — byte-identical."""
    monkeypatch.chdir(tmp_path)
    name, over, files = [m for m in MATRIX if m[0] == "secondary_axes"][0]
    plain = driver.build_gp_commands(_harness_state(tmp_path, name, over, files),
                                     "secondary_axes.csv")
    assert 'set x2label "E2" textcolor rgb "#000000"' in plain
    for extra in ({"x2tics": False, "x2label_auto": True},
                  {"x2_unit": "channels", "plotway": "Single plot channels"}):
        state = _harness_state(tmp_path, name, over, files)
        state.settings.update(extra)
        cmds = driver.build_gp_commands(state, "secondary_axes.csv")
        if "plotway" in extra:
            assert _x2_lines(cmds) == ['set x2label "E2" textcolor rgb "#000000"']
            continue
        assert cmds == plain


# =========================================================================== #
# command lists
# =========================================================================== #
def test_block_and_ticks_in_the_command_list(spectra):
    a, b, _ = spectra
    off = driver.build_gp_commands(_state([_row(a), _row(b)]), "d.csv")
    on = driver.build_gp_commands(_state([_row(a), _row(b)], x2_unit="pm"), "d.csv")
    # the setup part right after the y log scale, range and ticks right
    # before the plot, the unit's label in place of the x2label text
    i = on.index("unset logscale y")
    assert on[i + 1] == "set xtics nomirror"
    plot_at = next(k for k, c in enumerate(on) if c.startswith("plot "))
    # syn2 starts at -0.3 keV; since A010 (punkt 24) the data file keeps
    # every channel of syn1 (syn2 padded), so the range reaches further
    assert on[plot_at - 2] == "set x2range [-500:3500]"
    assert on[plot_at - 1].startswith("set x2tics nomirror (")
    assert 'set x2label "Wavelength [pm]" textcolor rgb "#000000"' in on
    # everything else is the command list without the second unit
    rest = [c for c in on if c not in ("set xtics nomirror",)
            and not c.startswith(("set x2range", "set x2tics", "set x2label"))]
    assert rest == [c for c in off if not c.startswith("set x2label")]
    # ticks: round wavelengths, each at its energy (independent constant)
    tics = _tics_of(on[plot_at - 1])
    assert len(tics) >= 4
    for pos, label in tics:
        assert 0 < pos <= 3500
        assert pos * float(label) == pytest.approx(1239.841984, rel=1e-8)


def test_label_switches(spectra):
    a = spectra[0]
    auto = driver.build_gp_commands(_state([_row(a)], x2_unit="cm-1"), "d.csv")
    assert 'set x2label "Wavenumber [cm^{-1}]" textcolor rgb "#000000"' in auto
    own = driver.build_gp_commands(_state([_row(a)], x2_unit="cm-1",
                                          x2label_auto=False, x2label="k"), "d.csv")
    assert 'set x2label "k" textcolor rgb "#000000"' in own
    hidden = driver.build_gp_commands(_state([_row(a)], x2_unit="cm-1",
                                             showx2=False), "d.csv")
    assert "unset x2label" in hidden
    assert any(c.startswith("set x2tics nomirror (") for c in hidden)


def test_tics_switches(spectra):
    a = spectra[0]
    no_x2tics = driver.build_gp_commands(_state([_row(a)], x2_unit="eV",
                                                x2tics=False), "d.csv")
    assert "unset x2tics" in no_x2tics
    assert not [c for c in no_x2tics if c.startswith(("set x2tics", "set x2range"))]
    assert "set xtics nomirror" in no_x2tics
    no_xtics = driver.build_gp_commands(_state([_row(a)], x2_unit="eV",
                                               xtics=False), "d.csv")
    assert "unset xtics" in no_xtics and "set xtics nomirror" not in no_xtics


def test_log_x_gets_a_log_x2_with_the_decade_range(spectra):
    cmds = driver.build_gp_commands(_state([_row(spectra[0])], x2_unit="keV",
                                           logx=True), "d.csv")
    assert "set logscale x2" in cmds
    # data 0.7 … 3034 keV -> gnuplot shows 0.1 … 10000
    assert "set x2range [0.1:10000]" in cmds


def test_x2_channels_need_a_calibration(spectra):
    """Channels as x2 over a spectrum without calibration (channel = energy):
    no second axis, a note instead; the same for every unit on a channel
    plot."""
    _, _, mini = spectra
    for unit, way in (("channels", "Single plot energy"),
                      ("pm", "Single plot channels")):
        state = _state([_row(mini)], x2_unit=unit, plotway=way, x2label="E2")
        cmds = driver.build_gp_commands(state, "d.csv")
        assert _x2_lines(cmds) == ['set x2label "E2" textcolor rgb "#000000"']
        assert "no energy calibration" in driver.x2_note(state)
        assert not driver.x2_active(state)
    # energy units on an energy plot need none
    state = _state([_row(mini)], x2_unit="pm")
    assert driver.x2_active(state) and driver.x2_note(state) is None


def _independent_channel(koeff, energy):
    """The channel of *energy* by bisection (independent of the module)."""
    k0, k1, k2 = koeff
    lo, hi = -10.0, 20000.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if k0 + k1 * mid + k2 * mid * mid < energy:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


@pytest.mark.parametrize("source", ["file", "override"])
@pytest.mark.parametrize("koeff", [(0.5, 0.3, 0.0), (-1.2, 0.29, 4e-6)])
def test_channels_lie_on_the_calibration(spectra, source, koeff):
    """Channels as x2 (energy plot): every tick label ch sits at E(ch) —
    linear and quadratic, from the file or from a calibration override; at
    least three support points."""
    a, b, _ = spectra
    if source == "file":
        _write_spe(a, 4096, koeff)
        state = _state([_row(a), _row(b)], x2_unit="channels")
    else:
        state = _state([_row(a), _row(b)], x2_unit="channels")
        state.energy_cal = {user_roi_key(a): list(koeff)}
    cmds = driver.build_gp_commands(state, "d.csv")
    tics = _tics_of([c for c in cmds if c.startswith("set x2tics nomirror")][0])
    assert len(tics) >= 3
    k0, k1, k2 = koeff
    for pos, label in tics:
        ch = float(label)
        assert ch == int(ch)
        assert pos == pytest.approx(k0 + k1 * ch + k2 * ch * ch, rel=1e-9, abs=1e-9)


@pytest.mark.parametrize("koeff", [(0.5, 0.3, 0.0), (-1.2, 0.29, 4e-6)])
def test_energies_on_a_channel_plot_lie_on_the_calibration(spectra, koeff):
    """keV as x2 of a channel plot: each tick E sits at the channel of E —
    the quadratic term inverted (checked by bisection)."""
    a, b, _ = spectra
    _write_spe(a, 4096, koeff)
    cmds = driver.build_gp_commands(
        _state([_row(a), _row(b)], x2_unit="keV", plotway="Single plot channels"),
        "d.csv")
    tics = _tics_of([c for c in cmds if c.startswith("set x2tics nomirror")][0])
    assert len(tics) >= 3
    for pos, label in tics:
        assert pos == pytest.approx(_independent_channel(koeff, float(label)),
                                    abs=1e-6)


@pytest.mark.parametrize("output", ["interactive window", "png", "pdf"])
def test_multiple_plots_each_get_their_own_axis(spectra, output, tmp_path,
                                                monkeypatch):
    """Multiple plots: before each plot the range and ticks of ITS spectrum
    (own data range, own calibration for channels)."""
    monkeypatch.chdir(tmp_path)
    a, b, _ = spectra
    cmds = driver.build_gp_commands(
        _state([_row(a), _row(b)], x2_unit="channels",
               plotway="Multiple plots energy", outputradio=output), "d.csv")
    plots = [i for i, c in enumerate(cmds) if c.startswith("plot ")]
    assert len(plots) == 2
    ticks = []
    for i in plots:
        assert cmds[i - 2].startswith("set x2range [")
        ticks.append(_tics_of(cmds[i - 1]))
    for (k0, k1, k2), tics in zip((CAL1, CAL2), ticks):
        for pos, label in tics:
            ch = float(label)
            assert pos == pytest.approx(k0 + k1 * ch + k2 * ch * ch, abs=1e-9)
    assert cmds[plots[0] - 2] != cmds[plots[1] - 2]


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


def _no_gnuplot_error(proc):
    """Return code 0, no error and no warning. (Until A013 a y axis without
    data in a Multiple subplot made gnuplot warn "y2? axis range undefined"
    and was allowed here; each subplot now keeps only its own y axis.)"""
    assert proc.returncode == 0, proc.stderr
    text = (proc.stderr or "").lower()
    assert "error" not in text, proc.stderr
    assert "warning" not in text, proc.stderr


def _gnuplot_ranges(state, tmp_path):
    """gnuplot's own x and x2 ranges after plotting *state* (Single)."""
    data = str(tmp_path / "d.csv").replace("\\", "/")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(
            state, state.enabled_filenames())))
    out = str(tmp_path / "r.png").replace("\\", "/")
    cmds = [c for c in driver.build_gp_commands(state, data)
            if not c.startswith("set terminal")]
    proc = run_script(["set terminal pngcairo", 'set output "%s"' % out] + cmds
                      + ["unset output", 'set print "-"',
                         'print "RANGES ", GPVAL_X_MIN, " ", GPVAL_X_MAX, " ", '
                         'GPVAL_X2_MIN, " ", GPVAL_X2_MAX'],
                      cwd=str(tmp_path), timeout=60)
    _no_gnuplot_error(proc)
    line = [l for l in proc.stdout.splitlines() if l.startswith("RANGES")][0]
    return tuple(float(v) for v in line.split()[1:])


_RANGES = [("", ""), ("0", ""), ("", "2500"), ("-50", "1200"), ("3000", "100")]


@needs_gnuplot
@pytest.mark.parametrize("unit", ALL_UNITS)
@pytest.mark.parametrize("logx", [False, True])
def test_every_unit_renders_and_x2_copies_x1(spectra, tmp_path, unit, logx):
    """Every unit, linear and log x, x1 from 0 (k0 = 0) and below 0, open,
    half-open, fixed and reversed ranges: gnuplot renders without error or
    warning, its x2 range IS the x1 range, and the x1 range is the one the
    plot has without the second axis (the primary axis is unchanged)."""
    a, b, _ = spectra
    for xr in _RANGES:
        if logx and xr == ("-50", "1200"):
            xr = ("0", "1200")
        kw = dict(plotstyle="Standard", logx=logx, xrange1=xr[0], xrange2=xr[1])
        plain = _gnuplot_ranges(_state([_row(a), _row(b)], **kw), tmp_path)
        x1lo, x1hi, x2lo, x2hi = _gnuplot_ranges(
            _state([_row(a), _row(b)], x2_unit=unit, **kw), tmp_path)
        assert (x1lo, x1hi) == plain[:2], xr
        assert (x2lo, x2hi) == pytest.approx((x1lo, x1hi), rel=1e-9), xr


@needs_gnuplot
@pytest.mark.parametrize("unit", [u for u in ALL_UNITS if u != "channels"])
@pytest.mark.parametrize("logx", [False, True])
def test_every_unit_on_a_channel_plot_renders(spectra, tmp_path, unit, logx):
    a, b, _ = spectra
    kw = dict(plotstyle="Steps", logx=logx, plotway="Single plot channels")
    plain = _gnuplot_ranges(_state([_row(a), _row(b)], **kw), tmp_path)
    got = _gnuplot_ranges(_state([_row(a), _row(b)], x2_unit=unit, **kw), tmp_path)
    assert got[:2] == plain[:2]
    assert got[2:] == pytest.approx(got[:2], rel=1e-9)


@pytest.fixture
def capture_runs(monkeypatch):
    runs = []
    real = plotting.run_script

    def run(cmds, **kw):
        proc = real(cmds, **kw)
        runs.append((cmds, proc))
        return proc
    monkeypatch.setattr(plotting, "run_script", run)
    return runs


def _rois_everywhere(state, spectra):
    state.user_rois = {user_roi_key(spectra[0]): [(100, 300)],
                       user_roi_key(spectra[1]): [(50, 80)]}
    return state


@needs_gnuplot
@pytest.mark.parametrize("output, magic", [("png", b"\x89PNG"), ("pdf", b"%PDF")])
@pytest.mark.parametrize("plotway", ["Single plot energy", "Multiple plots energy",
                                     "Multiple plots channels"])
@pytest.mark.parametrize("unit, logx", [("nm", False), ("channels", True),
                                        ("MeV", True), ("cm-1", False)])
def test_png_and_pdf_with_y2_and_rois(spectra, tmp_path, monkeypatch,
                                      capture_runs, output, magic, plotway,
                                      unit, logx):
    """File output, Single and Multiple, together with a second y axis
    (A005), file ROIs and user ROIs: no gnuplot error or warning."""
    monkeypatch.chdir(tmp_path)
    a, b, _ = spectra
    state = _rois_everywhere(_state([_row(a, 1), _row(b, 2)], x2_unit=unit,
                                    logx=logx, outputradio=output,
                                    plotway=plotway, logy2=True), spectra)
    outputs = plotting.plot_to_file(state)
    assert len(outputs) == (1 if plotway.startswith("Single") else 2)
    for path in outputs:
        with open(path, "rb") as f:
            assert f.read(4) == magic
    cmds, proc = capture_runs[-1]
    _no_gnuplot_error(proc)
    assert "set ytics nomirror" in cmds and "set y2tics" in cmds
    if not (unit == "channels" and "channels" in plotway):
        assert "set xtics nomirror" in cmds
        assert sum(c.startswith("set x2tics nomirror (") for c in cmds) == len(outputs)


@needs_gnuplot
@pytest.mark.parametrize("unit", ["pm", "channels", "EHz"])
@pytest.mark.parametrize("logx", [False, True])
def test_preview_renders_with_y2_and_rois(spectra, tmp_path, monkeypatch,
                                          capture_runs, unit, logx):
    monkeypatch.chdir(tmp_path)
    a, b, _ = spectra
    state = _rois_everywhere(_state([_row(a, 1), _row(b, 2)], x2_unit=unit,
                                    logx=logx), spectra)
    png = plotting.render_preview_png(state, highlight=(a, 0))
    assert plotting._valid_png(png)
    _no_gnuplot_error(capture_runs[-1][1])
    assert plotting.last_preview_map() is not None


@needs_gnuplot
def test_both_second_axes_keep_their_ranges(spectra, tmp_path):
    """x2 (unit) and y2 (A005) at once: x2 = x1, y2 independent of y1."""
    a, b, _ = spectra
    state = _state([_row(a, 1), _row(b, 2)], x2_unit="angstrom",
                   plotstyle="Standard", y2range1="1", y2range2="5000",
                   logy2=True)
    data = str(tmp_path / "d.csv").replace("\\", "/")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(state, [a, b])))
    cmds = [c for c in driver.build_gp_commands(state, data)
            if not c.startswith("set terminal")]
    proc = run_script(["set terminal pngcairo", 'set output "%s"'
                       % str(tmp_path / "b.png").replace("\\", "/")] + cmds
                      + ["unset output", 'set print "-"',
                         'print "R ", GPVAL_X_MIN, " ", GPVAL_X_MAX, " ", '
                         'GPVAL_X2_MIN, " ", GPVAL_X2_MAX, " ", GPVAL_Y2_MIN, '
                         '" ", GPVAL_Y2_MAX'], cwd=str(tmp_path), timeout=60)
    _no_gnuplot_error(proc)
    r = [float(v) for v in [l for l in proc.stdout.splitlines()
                            if l.startswith("R ")][0].split()[1:]]
    assert r[2:4] == pytest.approx(r[0:2])
    assert r[4:6] == [1.0, 5000.0]


# --------------------------------------------------------------------------- #
# preview: dark x2 ticks, click mapping
# --------------------------------------------------------------------------- #
def test_dark_overrides_colour_x2_tics(spectra):
    a = spectra[0]
    head = lambda st: plotting._preview_commands(st, "d.csv", "p.png")  # noqa: E731
    fg = 'textcolor rgb "%s"' % plotting._PREVIEW_FG
    on = head(_state([_row(a)], x2_unit="pm"))
    plot_at = next(i for i, c in enumerate(on) if c.startswith("plot"))
    tics_at = next(i for i, c in enumerate(on) if c.startswith("set x2tics nomirror ("))
    assert "set x2tics " + fg in on[tics_at + 1:plot_at]
    assert "set x2label " + fg in on[:plot_at]
    # x2 ticks off / no unit: never switched on by the restyle
    for st in (_state([_row(a)], x2_unit="pm", x2tics=False),
               _state([_row(a)], x2_unit="off")):
        assert not [c for c in head(st) if c.startswith("set x2tics")]


@needs_gnuplot
@pytest.mark.parametrize("logx", [False, True])
def test_preview_mapping_with_x2_ticks(spectra, tmp_path, monkeypatch, logx):
    """With x2 ticks the plot area starts lower; the mapping printed by
    gnuplot follows: same x range and left/right edges, top moved down, a
    pixel maps back to the same x."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.chdir(tmp_path)
    a, b, _ = spectra
    kw = dict(displayroi=False, plotstyle="Standard", logx=logx, showx2=False)
    plotting.render_preview_png(_state([_row(a), _row(b)], **kw))
    plain = plotting.last_preview_map()
    plotting.render_preview_png(_state([_row(a), _row(b)], x2_unit="pm", **kw))
    m = plotting.last_preview_map()
    assert m.top > plain.top + 10                     # room for the x2 ticks
    assert (m.x_min, m.x_max) == (plain.x_min, plain.x_max)
    assert abs(m.left - plain.left) < 2 and abs(m.right - plain.right) < 2
    assert m.logx == logx
    for x in (m.x_min, (m.x_min + m.x_max) / 2, m.x_max):
        assert m.x_at(m.px_of(x)) == pytest.approx(x)


# --------------------------------------------------------------------------- #
# the persistent interactive gnuplot
# --------------------------------------------------------------------------- #
class _FakeGp:
    def __init__(self):
        self.cmds = []

    def alive(self):                    # A010: the session checks it
        return True

    def c(self, command):
        command.encode("cp1252")        # the pipe's encoding on Windows
        self.cmds.append(command)

    def save(self, data, filename="tmp.dat", delimiter=" "):
        pass


def test_interactive_window_resets_the_x2_axis(spectra, monkeypatch):
    """After every plot with a second unit the persistent gnuplot gets
    X2_RESET_COMMANDS first; the first plot of a session and plots after
    one without a unit send nothing extra (send goldens)."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b, _ = spectra
    session = plotting.InteractiveSession()
    off = _state([_row(a), _row(b)])
    lin = _state([_row(a), _row(b)], x2_unit="angstrom")
    log = _state([_row(a), _row(b)], x2_unit="pm", logx=True)
    session.plot(off)
    fake = session._gp
    data = fake.cmds[-1].split('"')[1]
    assert fake.cmds == driver.build_gp_commands(off, data)
    for state, reset in ((log, False), (lin, True), (lin, True), (off, True),
                         (off, False)):
        fake.cmds.clear()
        session.plot(state)
        prefix = list(X2_RESET_COMMANDS) if reset else []
        assert fake.cmds == prefix + driver.build_gp_commands(state, data)
    assert X2_RESET_COMMANDS == ("set xtics mirror", "unset x2tics",
                                 "unset logscale x2", "set x2range [*:*]")


@needs_gnuplot
def test_interactive_sequence_in_one_gnuplot(spectra, tmp_path, monkeypatch):
    """The command stream a persistent gnuplot gets for off -> log x2 ->
    linear x2 -> off (with y2 in between), played into ONE gnuplot (png
    instead of wxt): no error; afterwards nothing of the x2 axis is left
    (gnuplot's own ``show`` output)."""
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    a, b, _ = spectra
    data = str(tmp_path / "d.csv").replace("\\", "/")
    with open(data, "w", encoding="utf-8") as f:
        f.write(gp.m_str(None, driver.build_data_columns(
            _state([_row(a), _row(b)]), [a, b])))
    session = plotting.InteractiveSession()
    stream = []
    for st in (_state([_row(a), _row(b)]),
               _state([_row(a), _row(b, 2)], x2_unit="pm", logx=True),
               _state([_row(a), _row(b)], x2_unit="channels"),
               _state([_row(a), _row(b)])):
        session.plot(st)
        cmds = session._gp.cmds
        session._gp.cmds = []
        stream += [c.replace(c.split('"')[1], data) if c.startswith("plot ") else c
                   for c in cmds if not c.startswith("set terminal")]
    proc = run_script(["set terminal pngcairo", 'set output "%s"'
                       % str(tmp_path / "s.png").replace("\\", "/")] + stream
                      + ['set print "-"', "show x2tics", "show logscale",
                         "show xtics", "show x2range"], cwd=str(tmp_path),
                      timeout=60)
    _no_gnuplot_error(proc)
    shown = proc.stdout + proc.stderr
    assert "x2-axis tics:	OFF" in shown, shown
    assert "logscaling on none" in shown, shown
    assert "x-axis tics:	on border and mirrored on opposite border" in shown, shown
    assert re.search(r"set x2range \[ \* : \* \]", shown), shown


# =========================================================================== #
# automation
# =========================================================================== #
def test_auto_gp_export_writes_the_second_axis(tmp_path, spectra):
    cfg = str(tmp_path / "cfg" / "plotConfig.json")
    os.makedirs(os.path.dirname(cfg))
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump({"config1": [{"file_path": "", "button_color": None}],
                   "config2": [dict(DEFAULTS, automation_var="Auto gp-export",
                                    outputname=str(tmp_path / "auto"),
                                    roicolor="#ff0000", x2_unit="nm")]}, f)
    env = dict(os.environ, PLOTSPE_CONFIG=cfg, QT_QPA_PLATFORM="offscreen",
               PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, os.path.join(REPO, "plotSPE.py"),
                           spectra[0]], env=env, cwd=str(tmp_path),
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    with open(str(tmp_path / "auto.gp"), encoding="utf-8") as f:
        text = f.read()
    assert 'set x2label "Wavelength [nm]"' not in text  # showx2 is off
    assert "set xtics nomirror" in text
    assert re.search(r'set x2tics nomirror \("[0-9.e-]+" ', text)


# =========================================================================== #
# x tics off and the bounded autoscale syntax
# =========================================================================== #
_B1_CASES = [
    # (logx, xtics, xrange1, xrange2, plotway)
    (False, False, "", "", "Single plot energy"),
    (False, False, "", "", "Single plot channels"),
    (False, False, "0", "", "Single plot energy"),
    (False, False, "", "*<1500", "Single plot energy"),
    (False, True, "0<*", "", "Single plot energy"),
    (False, True, "", "*<1500", "Single plot energy"),
    (False, True, "*<100", "1000<*", "Single plot energy"),
    (False, True, "0<*<2000", "", "Single plot energy"),
    (False, True, "-100<*", "*<5000", "Single plot channels"),
    (False, False, "0<*", "*<1500", "Single plot energy"),
    (True, True, "1<*", "", "Single plot energy"),
    (True, False, "", "", "Single plot energy"),
    (True, True, "", "*<2000", "Single plot energy"),
    (True, False, "2<*", "*<2500", "Single plot energy"),
]


@needs_gnuplot
@pytest.mark.parametrize("logx, xtics, lo, hi, way", _B1_CASES)
@pytest.mark.parametrize("unit", ["keV", "nm"])
def test_x2_follows_x1_with_xtics_off_and_bounded_ranges(spectra, tmp_path, unit,
                                                         logx, xtics, lo, hi, way):
    """With "Xtics" off gnuplot does not extend x1 to the next tick, and
    the range fields allow ``0<*`` / ``*<1500`` / ``0<*<2000``: the x2 range
    the program predicts IS gnuplot's x1 range (GPVAL of the real run), and
    x1 is as without the second axis."""
    a, b, _ = spectra
    if way.endswith("channels") and unit == "nm":
        unit = "pm"
    kw = dict(plotstyle="Standard", logx=logx, xtics=xtics, xrange1=lo,
              xrange2=hi, plotway=way)
    plain = _gnuplot_ranges(_state([_row(a), _row(b)], **kw), tmp_path)
    state = _state([_row(a), _row(b)], x2_unit=unit, **kw)
    got = _gnuplot_ranges(state, tmp_path)
    assert got[:2] == plain[:2]
    assert driver.x2_axes(state)["plots"][0]["range"] == pytest.approx(got[:2],
                                                                      rel=1e-9)
    assert got[2:] == pytest.approx(got[:2], rel=1e-9)


# =========================================================================== #
# wavelength in a peak zoom, channels within 0 … n−1
# =========================================================================== #
@needs_gnuplot
@pytest.mark.parametrize("lo, hi", [("640", "700"), ("1440", "1480"),
                                    ("1218.49", "1708.03")])
def test_wavelength_ticks_in_a_peak_zoom(spectra, tmp_path, lo, hi):
    a, b, _ = spectra
    state = _state([_row(a), _row(b)], x2_unit="pm", xrange1=lo, xrange2=hi,
                   plotstyle="Standard")
    cmds = driver.build_gp_commands(state, "d.csv")
    tics = _tics_of([c for c in cmds if c.startswith("set x2tics nomirror (")][0])
    assert len(tics) >= 3
    for pos, label in tics:
        assert float(lo) <= pos <= float(hi)
        assert pos * float(label) == pytest.approx(1239.841984, rel=1e-8)
    got = _gnuplot_ranges(state, tmp_path)          # renders, x2 = x1
    assert got[2:] == pytest.approx(got[:2])


def test_channel_ticks_only_within_the_spectrum(spectra):
    a, b, _ = spectra                     # syn1: 4096 channels, starts at 0 keV
    for way in ("Single plot energy", "Multiple plots energy"):
        state = _state([_row(a), _row(b)], x2_unit="channels", plotway=way,
                       xrange1="-800", xrange2="3800")
        cmds = driver.build_gp_commands(state, "d.csv")
        lists = [_tics_of(c) for c in cmds if c.startswith("set x2tics nomirror (")]
        assert lists
        for tics, n in zip(lists, (4096, 2048)):
            assert len(tics) >= 3
            assert all(0 <= float(lbl) <= n - 1 for _, lbl in tics), tics


# =========================================================================== #
# Multiple with mixed calibration
# =========================================================================== #
@pytest.mark.parametrize("output", ["interactive window", "png"])
def test_multiple_with_mixed_calibration(spectra, output, tmp_path, monkeypatch):
    """The uncalibrated spectrum's plot gets neither ticks nor the unit
    label, the calibrated one both; no note (the axis IS shown)."""
    monkeypatch.chdir(tmp_path)
    a, _, mini = spectra
    state = _state([_row(mini), _row(a)], x2_unit="channels",
                   plotway="Multiple plots energy", outputradio=output)
    cmds = driver.build_gp_commands(state, "d.csv")
    plots = [i for i, c in enumerate(cmds) if c.startswith("plot ")]
    assert cmds[plots[0] - 2:plots[0]] == ["unset x2tics", "unset x2label"]
    assert cmds[plots[1] - 1] == 'set x2label "Channel" textcolor rgb "#000000"'
    assert cmds[plots[1] - 2].startswith("set x2tics nomirror (")
    assert driver.x2_note(state) is None
    # every spectrum uncalibrated: no axis, a note
    none = _state([_row(mini), _row(mini)], x2_unit="channels",
                  plotway="Multiple plots energy")
    assert not driver.x2_active(none)
    assert "no spectrum has no energy calibration" not in driver.x2_note(none)
    assert "no energy calibration" in driver.x2_note(none)
    # all calibrated: no label switching (as before)
    both = _state([_row(a), _row(spectra[1])], x2_unit="channels",
                  plotway="Multiple plots energy")
    assert "unset x2label" not in driver.build_gp_commands(both, "d.csv")


@needs_gnuplot
def test_multiple_with_mixed_calibration_renders(spectra, tmp_path, monkeypatch,
                                                 capture_runs):
    monkeypatch.chdir(tmp_path)
    a, _, mini = spectra
    state = _state([_row(mini), _row(a)], x2_unit="channels",
                   plotway="Multiple plots energy", outputradio="png")
    assert len(plotting.plot_to_file(state)) == 2
    _no_gnuplot_error(capture_runs[-1][1])
