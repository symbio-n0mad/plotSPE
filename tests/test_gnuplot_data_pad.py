"""A010 punkt 24: gnuplot-Datendatei und Dauer-Pipe.

- Spektren unterschiedlicher Länge werden in der Datendatei mit ``NaN``
  aufgefüllt statt alle auf das kürzeste gekürzt (4096 + 2048 Kanäle: der Peak
  des langen fehlte im gnuplot-Bild); gleich lange Spektren byte-gleich.
- Der Lesefaden der interaktiven Pipe dekodiert robust (``errors="replace"``)
  und stirbt nicht an Bytes außerhalb der Locale-Kodierung.
- Ein gestorbener gnuplot-Dauerprozess wird erkannt, verständlich gemeldet
  und beim nächsten "Plot!" durch einen neuen ersetzt.
Kein Fenster: die Sitzungstests benutzen einen gnuplot-Ersatz."""
import io
import os
import queue
import re
import shutil

import pytest

import plotSPE as P
from plotspe.core import gnuplot_backend
from plotspe.core.gnuplot_backend import (
    GnuplotDied, gnuplot_executable, gp, gp_path, run_script)
from plotspe.gui_modern import driver, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow

HAS_GNUPLOT = (shutil.which(gnuplot_executable()) is not None
               or os.path.exists(gnuplot_executable()))
needs_gnuplot = pytest.mark.skipif(not HAS_GNUPLOT, reason="gnuplot not installed")


def _m_str(data):
    return gp.__new__(gp).m_str(data)


def test_shorter_columns_are_padded_not_cut():
    assert _m_str([[1, 2, 3], [4]]) == "1 4 \n2 NaN \n3 NaN \n"
    assert _m_str([[1], [4, 5]]) == "1 4 \nNaN 5 \n"


def test_equal_lengths_are_unchanged():
    assert _m_str([[1, 2], [3.5, 4.25]]) == "1 3.5 \n2 4.25 \n"
    assert _m_str([["7", "8"]]) == "7 \n8 \n"


def _spe(path, counts):
    lines = ["$SPEC_ID:", "x", "$SPEC_REM:", "DET# 1", "$DATE_MEA:",
             "01/01/2024 00:00:00", "$MEAS_TIM:", "100 110", "$DATA:",
             "0 %d" % (len(counts) - 1)] + ["%8d" % c for c in counts] + [
             "$ROI:", "0", "$ENER_FIT:", "0 1", "$MCA_CAL:", "3", "0 1 0 keV"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return str(path)


@needs_gnuplot
@pytest.mark.parametrize("way", ["Single plot channels", "Single plot energy"])
def test_real_gnuplot_draws_every_channel_of_both(tmp_path, way):
    long = [10] * 40
    long[35] = 900                                        # the peak beyond 20
    a = _spe(tmp_path / "lang.spe", long)
    b = _spe(tmp_path / "kurz.spe", [5] * 20)
    st = GuiState(rows=[SpectrumRow(file_path=a, color="#0000ff"),
                        SpectrumRow(file_path=b, color="#00aa00")],
                  settings=dict(P.EXTRA_CONFIG[0], roicolor="#ff0000", eff_var="1",
                                plotway=way, outputradio="interactive window",
                                displayroi=False))
    data = tmp_path / "d.csv"
    data.write_text(_m_str(driver.build_data_columns(st, st.enabled_filenames())),
                    encoding="utf-8")
    table = tmp_path / "t.dat"
    cmds = [c for c in driver.build_gp_commands(st, gp_path(str(data)))
            if c != "set terminal wxt"]
    at = next(i for i, c in enumerate(cmds) if c.startswith("plot "))
    cmds[at:at] = ["set terminal unknown", 'set table "%s"' % gp_path(str(table))]
    cmds += ["unset table", 'set print "-"', "print GPVAL_X_MAX, GPVAL_Y_MAX"]
    proc = run_script(cmds, cwd=str(tmp_path), timeout=60)
    assert proc.returncode == 0, proc.stderr
    blocks = [b for b in re.split(r"\n\s*\n", table.read_text(encoding="utf-8"))
              if re.search(r"^\s*[-\d]", b, re.M)]
    points = [[l.split() for l in blk.splitlines()
               if l.strip() and not l.startswith("#")] for blk in blocks]
    # drawn = not undefined; with the axis floor at 0 (A019) the left
    # border of channel 0 (x = -0.5) is "o" (out of range, clipped)
    inside = [[p for p in blk if p[-1] != "u"] for blk in points]
    # A019: Filled steps closes the last channel with a one-row box
    inside = [blk for blk in inside if len(blk) > 1]
    assert [len(blk) for blk in inside] == [40, 20]      # before: [20, 20]
    assert max(float(p[1]) for p in inside[0]) == 900.0   # the peak is drawn
    x_max, y_max = (float(v) for v in proc.stdout.split()[-2:])
    assert x_max >= 39 and y_max >= 900


@needs_gnuplot
def test_padded_rows_do_not_widen_the_x_range(tmp_path):
    """The short spectrum has the steeper calibration: its padded rows
    (x from the row number) must not stretch the x axis to 400 keV."""
    a = _spe(tmp_path / "lang.spe", [10] * 40)                 # 0..39 keV
    b = str(tmp_path / "kurz.spe")
    _spe(b, [5] * 20)
    with open(b, encoding="utf-8") as f:
        text = f.read().replace("0 1 0 keV", "0 10 0 keV").replace("$ENER_FIT:\n0 1", "$ENER_FIT:\n0 10")
    with open(b, "w", encoding="utf-8") as f:
        f.write(text)                                          # 0..190 keV
    st = GuiState(rows=[SpectrumRow(file_path=a, color="#0000ff"),
                        SpectrumRow(file_path=b, color="#00aa00")],
                  settings=dict(P.EXTRA_CONFIG[0], roicolor="#ff0000", eff_var="1",
                                plotway="Single plot energy",
                                outputradio="interactive window", displayroi=False))
    data = tmp_path / "d.csv"
    data.write_text(_m_str(driver.build_data_columns(st, st.enabled_filenames())),
                    encoding="utf-8")
    cmds = [c for c in driver.build_gp_commands(st, gp_path(str(data)))
            if c != "set terminal wxt"]
    assert "set datafile missing NaN" in cmds
    proc = run_script(["set terminal unknown"] + cmds
                      + ['set print "-"', "print GPVAL_X_MAX"], cwd=str(tmp_path),
                      timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert float(proc.stdout.split()[-1]) == 200.0           # not 400


def test_equal_lengths_get_no_missing_command():
    mini = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "mini.spe")
    st = GuiState(rows=[SpectrumRow(file_path=mini, color="#0000ff")] * 2,
                  settings=dict(P.EXTRA_CONFIG[0], roicolor="#ff0000"))
    assert "set datafile missing NaN" not in driver.build_gp_commands(st, "d.csv")


def test_x2_prediction_takes_every_channel(tmp_path):
    a = _spe(tmp_path / "lang.spe", [1] * 40)
    b = _spe(tmp_path / "kurz.spe", [1] * 20)
    st = GuiState(rows=[SpectrumRow(file_path=a, color="#0000ff"),
                        SpectrumRow(file_path=b, color="#00aa00")],
                  settings=dict(P.EXTRA_CONFIG[0], plotway="Single plot channels"))
    cols = driver._x_columns(st)
    # A019: the default style (Filled steps) draws channel c over
    # [c-1/2, c+1/2] - the prediction takes the n+1 borders of every channel
    assert [len(c[1]) for c in cols] == [41, 21]
    # ... the axis starts at 0 (A019): the left border of channel 0
    assert (cols[0][1][0], cols[0][1][-1]) == (0.0, 39.5)


# --------------------------------------------------------------------------- #
# the pipe reader
# --------------------------------------------------------------------------- #
def test_reader_survives_bytes_the_locale_does_not_know(monkeypatch):
    monkeypatch.setattr(gnuplot_backend, "PIPE_ENCODING", "cp1252")
    pipe = io.TextIOWrapper(io.BytesIO(b"erste\n\x81\x8d\x9d kaputt \xff\nletzte\r\n"),
                            encoding="cp1252")
    q = queue.Queue()
    gp.__new__(gp).enqueue_std(pipe, q)                  # before: UnicodeDecodeError
    lines = []
    while not q.empty():
        lines.append(q.get())
    assert lines[0] == "erste\n" and lines[-1] == "letzte\n"
    assert len(lines) == 3 and "kaputt" in lines[1]


# --------------------------------------------------------------------------- #
# a gnuplot that has stopped
# --------------------------------------------------------------------------- #
@needs_gnuplot
def test_a_killed_gnuplot_raises_a_readable_error():
    g = gp()
    g.p.kill()
    g.p.wait(timeout=10)
    assert not g.alive()
    with pytest.raises(GnuplotDied, match="gnuplot has stopped"):
        for _ in range(50):            # the pipe may take a write or two
            g.c("print 1")


class _Stdin:
    def __init__(self, proc):
        self.proc = proc

    def write(self, text):
        if self.proc.code is not None:
            raise BrokenPipeError(32, "Broken pipe")
        self.proc.sent.append(text.rstrip("\n"))

    def flush(self):
        if self.proc.code is not None:
            raise BrokenPipeError(32, "Broken pipe")


class _Proc:
    def __init__(self):
        self.code = None
        self.sent = []
        self.stdin = _Stdin(self)

    def poll(self):
        return self.code

    def kill(self):
        self.code = -9


class _FakeGp(gp):
    """The real gp methods over a pretend process (no gnuplot, no window)."""
    made = []

    def __init__(self):
        self.p = _Proc()
        _FakeGp.made.append(self)

    def save(self, data, filename="tmp.dat", delimiter=" "):
        pass


@pytest.fixture
def session(monkeypatch, tmp_path):
    _FakeGp.made = []
    monkeypatch.setattr(plotting, "gp", _FakeGp)
    mini = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "mini.spe")
    st = GuiState(rows=[SpectrumRow(file_path=mini, color="#0000ff")],
                  settings=dict(P.EXTRA_CONFIG[0], roicolor="#ff0000", eff_var="1",
                                outputradio="interactive window"))
    return plotting.InteractiveSession(), st


def test_a_stopped_gnuplot_is_replaced_at_the_next_plot(session):
    sess, st = session
    sess.plot(st)
    first = _FakeGp.made[0]
    assert first.p.sent and sess.take_note() is None
    first.p.code = 1                                      # window process crashed
    sess.plot(st)                                         # before: BrokenPipeError
    assert len(_FakeGp.made) == 2
    assert _FakeGp.made[1].p.sent == first.p.sent         # same plot, fresh gnuplot
    assert sess.take_note() == ("gnuplot had stopped (exit code 1) — a new "
                                "gnuplot was started")
    assert sess.take_note() is None


def test_dying_while_sending_is_reported_and_the_next_plot_restarts(session, monkeypatch):
    sess, st = session
    sess.plot(st)
    first = _FakeGp.made[0]
    monkeypatch.setattr(first, "alive", lambda: True)     # dies unnoticed
    first.p.code = 3
    with pytest.raises(GnuplotDied, match=r"gnuplot has stopped \(exit code 3\)"):
        sess.plot(st)
    sess.plot(st)
    assert len(_FakeGp.made) == 2 and _FakeGp.made[1].p.sent
