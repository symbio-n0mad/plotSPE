"""A029: the gnuplot scripts are checked by CONTENT, not byte by byte.

Until A029 the 18 exported .gp scripts (``tests/golden/gp``) and the three
interactive command streams (``tests/golden/send``) were frozen byte for byte.
That froze the wording of an old state: any deliberate change to a plot
command needed a re-capture. Since A029 the plot path is checked by what
matters for a correct plot:

- the data file (``tests/golden/gp_data``) stays byte-exact — it carries the
  numbers (counts, /livetime, /efficiency, offset);
- every spectrum is plotted (one data column each) in its colour, without
  gaps from the first to the last channel, in the chosen style, on the
  spectrum's own calibration (energy plots) or on channels;
- every ROI of a spectrum is a piece in the ROI colour (only with
  "Display ROI"), starting at its first channel;
- the right terminal and output file (interactive / png / pdf), log scales,
  grid, labels and fixed axis ranges as set;
- the script runs in a real gnuplot without an error (png/pdf: the image is
  written);
- the interactive path sends the same commands and the same data as the
  export (parity) and the "Auto gp-export" automation writes the same pair.

Fixture facts used below are read off the files by hand: ``mini.spe`` 8
channels, ROIs 2-4 and 5-6, E = 0 + 1 ch; ``mini2.spe`` 8 channels, ROI 3-5,
E = 0 + 2 ch; ``peak.spe`` 64 channels, ROIs 10-10, 25-35, 48-49,
E = 1.5 + 0.8 ch + 0.004 ch^2.

Re-capture of the data goldens (only after a deliberate, correct change):
``PLOTSPE_CAPTURE_GOLDEN=1 python -m pytest tests/test_gp_script_content.py``.
"""
import os
import re
import shutil
import sys

import pytest

import plotSPE as P
from plotspe.core.gnuplot_backend import gnuplot_executable, run_script
from plotspe.gui_modern import driver, plotting
from tools.regression.goldcmp import same_bytes

from tests.test_efficiency_per_spectrum import _harness_state

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
GP_DATA = os.path.join(REPO, "tests", "golden", "gp_data")
CAPTURE = os.environ.get("PLOTSPE_CAPTURE_GOLDEN") == "1"

needs_gnuplot = pytest.mark.skipif(
    shutil.which(gnuplot_executable()) is None
    and not os.path.exists(gnuplot_executable()), reason="gnuplot not installed")

M1, M2, PK = "mini.spe", "mini2.spe", "peak.spe"
# (channels, ROIs (first, last channel), calibration prefix in the x expression)
FIXTURE_FACTS = {
    M1: (8, [(2, 4), (5, 6)], "0.0+1.0*"),
    M2: (8, [(3, 5)], "0.0+2.0*"),
    PK: (64, [(10, 10), (25, 35), (48, 49)], "1.5+0.8*"),
}
PALETTE = ["#0000ff", "#00aa00", "#ff8800", "#aa00aa", "#008888"]
ROI_COLOR = "#ff0000"

# The plot configurations of the former .gp goldens (until A029), plus
# Multiple + png/pdf (A034: one file per spectrum, named after it)
MATRIX = [
    ("single_energy_filledsteps",   {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "displayroi": True},  [M1]),
    ("single_channels_steps_noroi", {"plotway": "Single plot channels", "plotstyle": "Steps",          "displayroi": False}, [M1]),
    ("single_energy_standard",      {"plotway": "Single plot energy",   "plotstyle": "Standard",       "displayroi": False}, [M1]),
    ("single_energy_standardfilled",{"plotway": "Single plot energy",   "plotstyle": "Standard filled","displayroi": True},  [M1]),
    ("single_energy_impulses",      {"plotway": "Single plot energy",   "plotstyle": "Impulses",       "displayroi": False}, [M1]),
    ("single_energy_log_grid",      {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "logcheck": True, "gridcheck": True, "logx": True}, [M1]),
    ("single_energy_pdf",           {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "outputradio": "pdf"}, [M1]),
    ("single_energy_png",           {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "outputradio": "png"}, [M1]),
    ("multiple_energy_two",         {"plotway": "Multiple plots energy","plotstyle": "Filled steps",   "displayroi": True},  [M1, M2]),
    ("multiple_channels_two",       {"plotway": "Multiple plots channels","plotstyle": "Steps",        "displayroi": False}, [M1, M2]),
    ("two_offset_eff",              {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "offset_var": "1", "eff_var": "2", "divliv_var": True}, [M1, M2]),
    ("secondary_axes",              {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "showx2": True, "showy2": True, "x2label": "E2", "y2label": "C2"}, [M1]),
    ("peak_energy_filledsteps_roi", {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "displayroi": True},  [PK]),
    ("peak_energy_standardfilled_roi", {"plotway": "Single plot energy", "plotstyle": "Standard filled", "displayroi": True}, [PK]),
    ("peak_energy_steps_roi",       {"plotway": "Single plot energy",   "plotstyle": "Steps",          "displayroi": True},  [PK]),
    ("peak_channels_steps_roi",     {"plotway": "Single plot channels", "plotstyle": "Steps",          "displayroi": True},  [PK]),
    ("peak_multiple_energy",        {"plotway": "Multiple plots energy","plotstyle": "Filled steps",   "displayroi": True},  [PK, M2]),
    ("peak_energy_logy",            {"plotway": "Single plot energy",   "plotstyle": "Filled steps",   "displayroi": True, "logcheck": True}, [PK]),
    ("multiple_energy_png",         {"plotway": "Multiple plots energy","plotstyle": "Filled steps",   "displayroi": True, "outputradio": "png"}, [M1, M2]),
    ("multiple_channels_pdf",       {"plotway": "Multiple plots channels","plotstyle": "Steps",        "displayroi": False, "outputradio": "pdf"}, [M1, M2]),
]
_IDS = [m[0] for m in MATRIX]

# gnuplot styles a plot style may use (the main one first): the last channel
# of a step plot is its own box/vector, a 1-channel ROI of a filled curve an
# impulse
STYLES = {
    "Filled steps": ("fillsteps", "boxes"),
    "Steps": ("steps", "vectors"),
    "Standard": ("lines",),
    "Standard filled": ("filledcurves", "impulses"),
    "Impulses": ("impulses",),
}
INTERACTIVE_TERMINALS = ("wxt", "qt", "x11", "windows", "aqua")


# --------------------------------------------------------------------------- #
# reading a script
# --------------------------------------------------------------------------- #
_SEGMENT = re.compile(r'(?:^plot |, )(?="[^"]*" )')


def segments(plot_line):
    """The pieces of one ``plot`` command as dicts: data file, channel range
    (``every ::a::b``, None = all), data column, style, colour, x expression."""
    out = []
    for part in [p for p in _SEGMENT.split(plot_line) if p]:
        m_file = re.match(r'"([^"]*)"', part)
        m_every = re.search(r"\bevery ::(\d+)::(\d+)", part)
        m_col = re.search(r"\(\$(\d+)/", part)
        m_style = re.search(r"\bwith (\w+)", part)
        m_color = re.search(r'linecolor rgb "(#[0-9a-fA-F]{6})"', part)
        assert m_file and m_col and m_style and m_color, part
        out.append({
            "file": m_file.group(1),
            "range": (int(m_every.group(1)), int(m_every.group(2))) if m_every else None,
            "column": int(m_col.group(1)),
            "style": m_style.group(1),
            "color": m_color.group(1).lower(),
            "using": part.split(" using ", 1)[1].split(" with ", 1)[0],
        })
    return out


def plot_lines(lines):
    return [ln for ln in lines if ln.startswith("plot ")]


def _gapless(ranges, n):
    """Closed channel intervals that chain from 0 to n-1 without a gap."""
    reach = -1
    for a, b in sorted(ranges):
        if a > max(reach, 0) or b > n - 1:
            return False
        reach = max(reach, b)
    return reach == n - 1


def check_plot_script(lines, name, over, files, data_name=None):
    """All content checks of one exported script (*lines* without line ends).
    Raises AssertionError with the reason."""
    data_name = data_name or name + ".csv"
    settings = dict(P.EXTRA_CONFIG[0], displayroi=True)
    settings.update(over)
    multiple = settings["plotway"].startswith("Multiple")
    energy = settings["plotway"].endswith("energy")
    output = settings.get("outputradio", "interactive window")
    styles = STYLES[settings["plotstyle"]]

    # --- terminal and output file ---------------------------------------
    terms = [ln for ln in lines if ln.startswith("set terminal")]
    if output in ("png", "pdf"):
        assert len(terms) == 1 and terms[0].split()[2].startswith(output), terms
        assert lines[-1] == "unset output", lines[-1]
        if multiple:
            # one file per spectrum, named after it, opened right before
            # its plot and closed right after it
            outs = [ln for ln in lines if ln.startswith("set output")]
            assert len(outs) == len(files), outs
            for k, i in enumerate(i for i, ln in enumerate(lines)
                                  if ln.startswith("plot ")):
                assert lines[i - 1] == 'set output "%s.%s"' % (
                    os.path.splitext(files[k])[0], output), lines[i - 1]
                assert lines[i + 1] == "unset output", lines[i + 1]
        else:
            assert 'set output "%s.%s"' % (name, output) in lines, lines
    else:
        assert not any(ln.startswith("set output") for ln in lines)
        assert all(t.split()[2] in INTERACTIVE_TERMINALS for t in terms), terms
        # Multiple: one window per spectrum, opened right before its plot
        want = len(files) if multiple else 1
        assert len(terms) == want, terms
        if multiple:
            for k, i in enumerate(i for i, ln in enumerate(lines)
                                  if ln.startswith("plot ")):
                assert lines[i - 1] == "set terminal %s %d" % (
                    terms[0].split()[2], k + 1), lines[i - 1]

    # --- axes ------------------------------------------------------------
    assert ("set logscale y" if settings.get("logcheck") else "unset logscale y") in lines
    assert ("set logscale x" if settings.get("logx") else "unset logscale x") in lines
    assert ("set grid" if settings.get("gridcheck") else "unset grid") in lines
    assert sum(ln.startswith("set xrange") for ln in lines) == 1
    assert sum(ln.startswith("set yrange") for ln in lines) == 1
    ylabel = [ln for ln in lines if ln.startswith("set ylabel")]
    assert len(ylabel) == 1
    assert ylabel[0].startswith('set ylabel "%s"' % (
        "Counts/s" if settings.get("divliv_var") else "Counts")), ylabel
    for axis in ("x2", "y2"):
        if settings.get("show" + axis):
            assert any(ln.startswith('set %slabel "%s"' % (axis, settings[axis + "label"]))
                       for ln in lines), axis
        else:
            assert "unset %slabel" % axis in lines

    # --- the plotted series ----------------------------------------------
    plots = plot_lines(lines)
    assert len(plots) == (len(files) if multiple else 1), plots
    per_column = {}
    for k, pl in enumerate(plots):
        for seg in segments(pl):
            assert seg["file"] == data_name, seg
            if multiple:
                assert seg["column"] == k + 1, (k, seg)
            per_column.setdefault(seg["column"], []).append(seg)
    assert sorted(per_column) == list(range(1, len(files) + 1)), sorted(per_column)

    for col, segs in per_column.items():
        n, rois, cal = FIXTURE_FACTS[files[col - 1]]
        own = [s for s in segs if s["color"] == PALETTE[col - 1]]
        roi = [s for s in segs if s["color"] == ROI_COLOR]
        assert len(own) + len(roi) == len(segs), "foreign colour in %s" % segs
        assert own, "spectrum %d has no piece in its colour" % col
        assert {s["style"] for s in segs} <= set(styles), (styles, segs)
        assert any(s["style"] == styles[0] for s in segs), (styles, segs)
        # every channel is drawn, the pieces chain without a gap
        ranges = [s["range"] or (0, n - 1) for s in segs]
        assert _gapless(ranges, n), (col, sorted(ranges))
        # energy: the spectrum's own calibration; channels: none
        for s in segs:
            assert (cal in s["using"]) == energy, (cal, s["using"])
        # ROI pieces: one per ROI, from its first channel, only if displayed
        steps_like = styles[0] in ("fillsteps", "steps", "filledcurves")
        if settings.get("displayroi") and steps_like:
            starts = sorted(s["range"][0] for s in roi)
            assert starts == [lo for lo, _ in rois], (col, starts, rois)
            for s in roi:
                hi = dict(rois)[s["range"][0]]
                assert s["range"][1] in (hi, hi + 1), (s["range"], hi)
        else:
            assert not roi, roi


def _export(tmp_path, monkeypatch, name, over, files):
    monkeypatch.chdir(tmp_path)
    state = _harness_state(tmp_path, name, over, files)
    gp_name = driver.export_gp(state)
    with open(gp_name, encoding="utf-8") as f:
        lines = f.read().splitlines()
    return state, gp_name, lines


# --------------------------------------------------------------------------- #
# the configurations
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name, over, files", MATRIX, ids=_IDS)
def test_exported_script_has_the_right_content(tmp_path, monkeypatch, name,
                                               over, files):
    _, _, lines = _export(tmp_path, monkeypatch, name, over, files)
    check_plot_script(lines, name, over, files)


@pytest.mark.parametrize("name, over, files", MATRIX, ids=_IDS)
def test_exported_data_file_matches_the_golden(tmp_path, monkeypatch, name,
                                               over, files):
    """The data file carries the plotted numbers: byte-exact."""
    _export(tmp_path, monkeypatch, name, over, files)
    golden = os.path.join(GP_DATA, name + ".csv")
    with open(name + ".csv", "rb") as f:
        data = f.read()
    if CAPTURE:
        with open(golden, "wb") as g:
            g.write(data)
    with open(golden, "rb") as g:
        assert same_bytes(data, g.read())


@needs_gnuplot
@pytest.mark.parametrize("name, over, files", MATRIX, ids=_IDS)
def test_exported_script_runs_in_gnuplot(tmp_path, monkeypatch, name, over,
                                         files):
    """Run the script in a real gnuplot: no error; a png/pdf target writes
    its image. An interactive terminal is swapped for gnuplot's null
    terminal (no window in a test)."""
    _, _, lines = _export(tmp_path, monkeypatch, name, over, files)
    run = [("set terminal unknown"
            if ln.startswith("set terminal") and ln.split()[2] in INTERACTIVE_TERMINALS
            else ln) for ln in lines]
    proc = run_script(run, cwd=str(tmp_path), timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "error" not in proc.stderr.lower(), proc.stderr
    output = over.get("outputradio")
    if output in ("png", "pdf"):
        multiple = over["plotway"].startswith("Multiple")
        stems = [os.path.splitext(f)[0] for f in files] if multiple else [name]
        for stem in stems:
            with open(str(tmp_path / ("%s.%s" % (stem, output))), "rb") as f:
                head = f.read(8)
            assert head.startswith(b"\x89PNG" if output == "png" else b"%PDF"), head


# --------------------------------------------------------------------------- #
# the checks themselves catch the faults they are there for
# --------------------------------------------------------------------------- #
def _lines_of(tmp_path, monkeypatch, name):
    _, over, files = [m for m in MATRIX if m[0] == name][0]
    _, _, lines = _export(tmp_path, monkeypatch, name, over, files)
    return lines, over, files


def _drop_segment(plot_line, needle):
    parts = [p for p in _SEGMENT.split(plot_line) if p]
    kept = [p for p in parts if needle not in p]
    assert len(kept) == len(parts) - 1
    return "plot " + ", ".join(kept)


@pytest.mark.parametrize("fault", ["roi_missing", "gap", "terminal", "column",
                                   "calibration", "color", "log"])
def test_the_content_check_notices_a_broken_script(tmp_path, monkeypatch, fault):
    lines, over, files = _lines_of(tmp_path, monkeypatch, "peak_energy_steps_roi")
    check_plot_script(lines, "peak_energy_steps_roi", over, files)   # sound
    i = next(k for k, ln in enumerate(lines) if ln.startswith("plot "))
    bad = list(lines)
    if fault == "roi_missing":
        bad[i] = _drop_segment(bad[i], "every ::25::36")
    elif fault == "gap":
        bad[i] = _drop_segment(bad[i], "every ::36::48")
    elif fault == "terminal":
        bad[0] = "set terminal pngcairo"
    elif fault == "column":
        bad[i] = bad[i].replace("($1/", "($2/", 1)
    elif fault == "calibration":
        bad[i] = bad[i].replace("1.5+0.8*", "0.0+1.0*")
    elif fault == "color":
        bad[i] = bad[i].replace('"#0000ff"', '"#00aa00"', 1)
    elif fault == "log":
        bad[bad.index("unset logscale y")] = "set logscale y"
    assert bad != lines
    with pytest.raises(AssertionError):
        check_plot_script(bad, "peak_energy_steps_roi", over, files)


def test_the_content_check_notices_a_lost_window_or_file(tmp_path, monkeypatch):
    lines, over, files = _lines_of(tmp_path, monkeypatch, "multiple_energy_two")
    check_plot_script(lines, "multiple_energy_two", over, files)
    second = [ln for ln in lines if ln != "set terminal wxt 2"]
    with pytest.raises(AssertionError):
        check_plot_script(second, "multiple_energy_two", over, files)
    lines, over, files = _lines_of(tmp_path, monkeypatch, "single_energy_png")
    check_plot_script(lines, "single_energy_png", over, files)
    wrong = [ln.replace('"single_energy_png.png"', '"anders.png"') for ln in lines]
    with pytest.raises(AssertionError):
        check_plot_script(wrong, "single_energy_png", over, files)
    # Multiple + png: the second spectrum's file lost, or both in one file
    lines, over, files = _lines_of(tmp_path, monkeypatch, "multiple_energy_png")
    check_plot_script(lines, "multiple_energy_png", over, files)
    lost = [ln for ln in lines if ln != 'set output "mini2.png"']
    with pytest.raises(AssertionError):
        check_plot_script(lost, "multiple_energy_png", over, files)
    one = [ln.replace('"mini2.png"', '"mini.png"') for ln in lines]
    with pytest.raises(AssertionError):
        check_plot_script(one, "multiple_energy_png", over, files)


# --------------------------------------------------------------------------- #
# fixed axis ranges reach the script
# --------------------------------------------------------------------------- #
def test_fixed_axis_ranges_are_written(tmp_path, monkeypatch):
    name, over, files = MATRIX[0]
    over = dict(over, xrange1="1", xrange2="6", yrange1="0.5", yrange2="9")
    _, _, lines = _export(tmp_path, monkeypatch, name, over, files)
    check_plot_script(lines, name, over, files)
    assert "set xrange [1:6]" in lines
    assert "set yrange [0.5:9]" in lines


# --------------------------------------------------------------------------- #
# interactive path and automation give what the export gives
# --------------------------------------------------------------------------- #
class _RecordingGp:
    def __init__(self):
        self.cmds, self.saves = [], []

    def alive(self):
        return True

    def c(self, command):
        self.cmds.append(command)

    def r(self, *a, **k):
        return []

    def save(self, data, filename="tmp.dat", delimiter=" "):
        self.saves.append((filename, data))


SEND = ["single_energy_filledsteps", "multiple_energy_two",
        "single_channels_steps_noroi", "peak_multiple_energy"]


@pytest.mark.parametrize("name", SEND)
def test_interactive_plot_sends_what_the_export_writes(tmp_path, monkeypatch, name):
    """The live gnuplot gets the export's commands (data file name aside)
    and the export's numbers."""
    from plotspe.core.gnuplot_backend import gp
    _, over, files = [m for m in MATRIX if m[0] == name][0]
    state, gp_name, lines = _export(tmp_path, monkeypatch, name, over, files)
    with open(name + ".csv", encoding="utf-8") as f:
        exported_data = f.read()

    monkeypatch.setattr(plotting, "gp", _RecordingGp)
    session = plotting.InteractiveSession()
    session.plot(state)
    rec = session._gp
    assert len(rec.saves) == 1
    filename, data = rec.saves[0]
    assert gp.m_str(None, data) == exported_data
    sent = "\n".join(rec.cmds).splitlines()
    data_ref = filename.replace("\\", "/")
    sent = [ln.replace('"%s"' % data_ref, '"%s.csv"' % name) for ln in sent]
    assert sent == lines
    check_plot_script(sent, name, over, files)


def test_auto_gp_export_writes_the_same_script_and_data(tmp_path, monkeypatch):
    """The "Auto gp-export" automation (as the old harness ran it: saved
    config + spectra as arguments) writes a correct pair."""
    name, over, files = [m for m in MATRIX if m[0] == "two_offset_eff"][0]
    monkeypatch.chdir(tmp_path)
    cfg1 = [dict(d) for d in P.DEFAULT_CONFIG]
    for i, d in enumerate(cfg1):
        d["button_color"] = PALETTE[i % len(PALETTE)]
    cfg2 = [dict(P.EXTRA_CONFIG[0], automation_var="Auto gp-export",
                 outputname=name, displayroi=True, roicolor=ROI_COLOR,
                 file_count="5", **over)]
    P.save_config(cfg1, cfg2)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py"] + [
        os.path.join(FIXTURES, f) for f in files])
    try:
        P.main()
    except SystemExit:
        pass
    with open(name + ".gp", encoding="utf-8") as f:
        lines = f.read().splitlines()
    check_plot_script(lines, name, over, files)
    with open(name + ".csv", "rb") as f, \
            open(os.path.join(GP_DATA, name + ".csv"), "rb") as g:
        assert same_bytes(f.read(), g.read())


def test_plot_scripts_are_not_frozen_as_text():
    """A029 decision: the script texts and the interactive command streams
    are no goldens any more (only their data is) — a byte-exact copy coming
    back would freeze the wording again. Also the reason this file fails on
    the state before A029 (Rücknahme-Probe): there both still existed."""
    golden = os.path.join(REPO, "tests", "golden")
    assert not os.path.exists(os.path.join(golden, "gp"))
    assert not os.path.exists(os.path.join(golden, "send"))
