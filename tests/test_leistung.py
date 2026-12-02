"""A011 — Leistung: unnötige Arbeit streichen (Punkte 8–11 des A010-Blatts).

- 8: eine geschriebene ``.spe`` gibt eine Zeile auf stdout aus (vorher eine je
  Kopfzeile und je Kanal), HDTV-Export und ``build_setup_commands`` keine
  Debug-Zeilen;
- 9: Add/Subtract (kanalweise und energie-ausgerichtet), „Show metadata", der
  ROI-Report, die xlsx-Spektren und die Vorschau lesen jede Datei einmal —
  gezählt wird, wie oft die Datei zum Lesen geöffnet wird;
- 10: die Vorschau schreibt ihre Datendatei nur neu, wenn sich die
  Datenspalten geändert haben — jede Eingabe, die sie bestimmt, schreibt neu,
  ein reiner Label-/Bereichswechsel nicht; das PNG ist dasselbe;
- 11: der Parse-Cache des Treibers hält höchstens 64 Dateien, verdrängt die
  am längsten nicht benutzte, liest eine geänderte Datei (gleiche Größe,
  neue Änderungszeit) neu.

Alles im ``tmp_path`` und der hermetischen Config aus ``conftest.py``."""
import builtins
import io
import math
import os
import re
import shutil
import sys

import pytest

import plotSPE as P
from plotspe.core import export, gnuplot_script, spectrum_math
from plotspe.core.spe import parse_file
from plotspe.gui_modern import driver, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow, user_roi_key

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]


def _write_spe(path, n=16384, seed=0, roi=True, live=3600, real=3700):
    """Synthetic Maestro .spe (UTF-8, LF): n channels, a peak, an ROI, the
    calibration in $ENER_FIT/$MCA_CAL."""
    counts = [int(2000 * math.exp(-((c - n * (0.3 + 0.1 * seed)) / (n * 0.01)) ** 2))
              + 30 + (c * (seed + 3)) % 9 for c in range(n)]
    lines = ["$SPEC_ID:", "syn %d" % seed, "$SPEC_REM:", "DET# 1", "DETDESC# x",
             "AP# Maestro", "$DATE_MEA:", "01/02/2024 10:00:00", "$MEAS_TIM:",
             "%d %d" % (live + seed, real + seed), "$DATA:", "0 %d" % (n - 1)]
    lines += ["%8d" % c for c in counts]
    if roi:
        lo = int(n * (0.28 + 0.1 * seed))
        lines += ["$ROI:", "1", "%d %d" % (lo, lo + n // 25)]
    lines += ["$PRESETS:", "Live Time", str(live), "0", "$ENER_FIT:",
              "-0.25 0.1835", "$MCA_CAL:", "3", "-0.25 0.1835 0 keV"]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


def _state(paths, **over):
    settings = dict(DEFAULTS, outputname="out", roicolor="#ff0000",
                    plotway="Single plot energy", outputradio="interactive window",
                    displayroi=True)
    settings.update(over)
    rows = [SpectrumRow(file_path=p, color="#0000ff", label="S%d" % i)
            for i, p in enumerate(paths)]
    return GuiState(rows=rows, settings=settings)


# =========================================================================== #
# Punkt 8 — keine Debug-Ausgaben
# =========================================================================== #
def test_a_written_spe_prints_one_line(tmp_path, capsys):
    src = _write_spe(str(tmp_path / "a.spe"))
    temp_list = parse_file(src)
    capsys.readouterr()
    out = str(tmp_path / "out.spe")
    P.save_output_file(out, temp_list, [int(c) for c in temp_list[9]], 3600, 3700)
    printed = capsys.readouterr().out
    assert printed.splitlines() == ["File successfully saved as: " + out]
    # the file itself is the same: header, times, every channel, footer
    again = parse_file(out)
    assert again[9] == [str(int(c)) for c in temp_list[9]]
    assert again[10] == temp_list[10] and again[11] == temp_list[11]


def test_add_and_subtract_of_16k_spectra_print_one_line_each(tmp_path, capsys,
                                                             monkeypatch):
    monkeypatch.chdir(tmp_path)
    paths = [_write_spe(str(tmp_path / ("s%d.spe" % i)), seed=i) for i in range(2)]
    state = _state(paths)
    for op in (driver.add_spectra, driver.subtract_spectra):
        name, temp_list, countlist, livet, realt = op(state)
        countlist = P.check_and_handle_negatives(countlist)
        capsys.readouterr()
        P.save_output_file(name, temp_list, countlist, livet, realt)
        assert len(capsys.readouterr().out.splitlines()) == 1


def test_hdtv_export_prints_nothing(tmp_path, capsys):
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    capsys.readouterr()
    export.export_hdtv_files([src])
    assert capsys.readouterr().out == ""
    with open(src + "-hdtv.spc_cal", encoding="utf-8") as f:
        assert f.read() == "mini.spe-hdtv.spc_cal: 0.0   1.0   0.0\n"
    assert os.path.getsize(src + "-hdtv.spc") > 0


def _setup(**over):
    kw = dict(plotway="Single plot energy", outputradio="interactive window",
              outputname="x", transparency="", title="t",
              key_placement="top right in", borderwidth="", bordercolor="#000000",
              xtics=True, ytics=True, logx=False, xrange1="", xrange2="",
              yrange1="", yrange2="", gridcheck=False, logcheck=False,
              showx1=False, showy1=False, showx2=False, showy2=False,
              xlabel="", ylabel="", x2label="", y2label="",
              x1color="#000000", y1color="#000000", x2color="#000000",
              y2color="#000000", customcommands="",
              ensure_unique_filename=lambda name: name)
    kw.update(over)
    return gnuplot_script.build_setup_commands(**kw)


def test_setup_without_border_prints_nothing(capsys):
    capsys.readouterr()
    cmds = _setup(borderwidth="")
    assert "unset border" in cmds and "set border" not in cmds
    assert capsys.readouterr().out == ""
    cmds = _setup(borderwidth="2")
    assert "unset border" not in cmds and "set border" in cmds


# =========================================================================== #
# helpers: how often a file is opened for reading
# =========================================================================== #
@pytest.fixture
def reads(monkeypatch):
    """Counter ``{normalized path: number of opens for reading}`` for every
    ``open`` while the test runs (text or binary, ``"r…"`` modes)."""
    counts = {}
    real_open = builtins.open

    def counting_open(file, mode="r", *args, **kwargs):
        if isinstance(file, (str, bytes, os.PathLike)) and str(mode).startswith("r"):
            key = os.path.normcase(os.path.abspath(os.fsdecode(file)))
            counts[key] = counts.get(key, 0) + 1
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", counting_open)

    class Reads:
        def of(self, path):
            return counts.get(os.path.normcase(os.path.abspath(path)), 0)

        def clear(self):
            counts.clear()
    return Reads()


# =========================================================================== #
# Punkt 11 — Parse-Cache begrenzt
# =========================================================================== #
@pytest.fixture
def small_files(tmp_path):
    """70 small distinct spectra (copies of mini.spe with own counts)."""
    with open(os.path.join(FIXTURES, "mini.spe"), encoding="utf-8") as f:
        text = f.read()
    out = []
    for i in range(70):
        p = str(tmp_path / ("m%02d.spe" % i))
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace("$SPEC_ID:\n", "$SPEC_ID:\nfile %02d " % i, 1))
        out.append(p)
    return out


@pytest.fixture
def empty_cache(monkeypatch):
    monkeypatch.setattr(driver, "_parse_cache", type(driver._parse_cache)())
    return driver._parse_cache


def test_cache_holds_at_most_64_files(small_files, empty_cache, reads):
    for p in small_files:
        driver._parse_spe(p)
    assert len(empty_cache) == 64
    assert driver._PARSE_CACHE_MAX == 64
    reads.clear()
    for p in small_files[-64:]:          # the 64 most recent: no read
        assert driver._parse_spe(p) == parse_file(p)
    reads.clear()
    for p in small_files[-64:]:
        driver._parse_spe(p)
    assert sum(reads.of(p) for p in small_files) == 0
    driver._parse_spe(small_files[0])     # dropped: read again, same result
    assert reads.of(small_files[0]) == 1
    assert len(empty_cache) == 64


def test_cache_drops_the_least_recently_used(small_files, empty_cache, reads):
    first = small_files[:64]
    for p in first:
        driver._parse_spe(p)
    driver._parse_spe(first[0])           # used again: now the most recent
    driver._parse_spe(small_files[64])    # one more: first[1] goes
    reads.clear()
    driver._parse_spe(first[0])
    assert reads.of(first[0]) == 0
    driver._parse_spe(first[1])
    assert reads.of(first[1]) == 1


def test_a_changed_file_of_the_same_size_is_read_again(tmp_path, empty_cache):
    p = _write_spe(str(tmp_path / "a.spe"), n=64)
    before = driver._parse_spe(p)
    st = os.stat(p)
    with open(p, encoding="utf-8") as f:
        text = f.read()
    changed = text.replace("syn 0", "syn 9")      # same length
    assert len(changed) == len(text) and changed != text
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(changed)
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
    assert os.stat(p).st_size == st.st_size
    after = driver._parse_spe(p)
    assert after[10][1] == "syn 9" and before[10][1] == "syn 0"


def test_dropped_entries_break_nothing(small_files, empty_cache, tmp_path,
                                       monkeypatch):
    """Rebin works on copies (A003): a rebin before and after its file was
    dropped from the cache gives the same result, the cache stays as read."""
    monkeypatch.chdir(tmp_path)
    target = small_files[0]
    state = _state([target], outputname="r")
    first = driver.rebin_spectrum(state, 2)
    for p in small_files[1:]:
        driver._parse_spe(p)
    assert target not in empty_cache
    second = driver.rebin_spectrum(state, 2)
    assert first[1:] == second[1:]
    assert driver._parse_spe(target) == parse_file(target)
    third = driver.rebin_spectrum(state, 2)      # now from the cache again
    assert third[1:] == first[1:]


# =========================================================================== #
# Punkt 9 — jede Datei einmal lesen
# =========================================================================== #
@pytest.fixture
def three(tmp_path):
    return [_write_spe(str(tmp_path / ("t%d.spe" % i)), n=2048, seed=i)
            for i in range(3)]


@pytest.mark.parametrize("core", [
    spectrum_math.combine_spectra, spectrum_math.subtract_spectra_core,
    spectrum_math.combine_spectra_aligned, spectrum_math.subtract_spectra_aligned])
def test_add_and_subtract_read_each_file_once(three, reads, core):
    expected = core(list(three))
    reads.clear()
    result = core(list(three))
    assert [reads.of(p) for p in three] == [1, 1, 1]
    assert result == expected


def test_add_and_subtract_results_are_those_of_separate_reads(three):
    """The shared lines give the same result as parsing every file anew."""
    from plotspe.core.roi import find_roi, parse_and_merge_intervals
    countlist, ref, livet, realt = spectrum_math.subtract_spectra_core(list(three))
    spes = [parse_file(p) for p in three]
    times = [int(s[2].split()[0]) for s in spes]
    ratios = [min(times) / t for t in times]
    expect = [float(c) * ratios[0] for c in spes[0][9]]
    for k in (1, 2):
        expect = [e - float(c) * ratios[k]
                  for e, c in zip(expect, spes[k][9])]
    expect = [int(round(e)) for e in expect]     # once, at the end (A037)
    assert countlist == expect
    assert livet == str(min(times))
    # Subtract keeps only the first (sample) spectrum's ROIs (A020 Punkt 4)
    rois = parse_and_merge_intervals(find_roi(three[0]))
    assert ref[11][:2 + len(rois)] == ["$ROI:", str(len(rois))] + rois


def _without_access_time(report):
    """*report* (``driver.metadata``) with the "Last Access Time" values
    blanked: reading a file may move its atime (strictatime, relatime after
    a write), so two reports seconds apart may differ there and only there
    (A016). How often each file is read is what the test is about."""
    def blank(value):
        if isinstance(value, str):
            return re.sub(r"Last Access Time: [^\n]*", "Last Access Time: -",
                          value)
        if isinstance(value, list):
            return [blank(v) for v in value]
        return value
    return {key: blank(value) for key, value in report.items()}


def test_metadata_reads_each_file_once(three, reads, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    state = _state(three)
    expected = driver.metadata(state)
    reads.clear()
    again = driver.metadata(state)
    assert [reads.of(p) for p in three] == [1, 1, 1]
    # the access time is there (each file once) — only its value may move
    assert again["combined_string"].count("Last Access Time: ") == len(three)
    assert _without_access_time(again) == _without_access_time(expected)


def test_roi_report_and_xlsx_read_each_file_once(three, reads, monkeypatch,
                                                 tmp_path):
    monkeypatch.chdir(tmp_path)
    state = _state(three)
    report = driver.roi_raw(state)
    spectra = driver.xlsx_spectra(state)
    reads.clear()
    assert driver.roi_raw(state) == report
    assert [reads.of(p) for p in three] == [1, 1, 1]
    reads.clear()
    again = driver.xlsx_spectra(state)
    assert [reads.of(p) for p in three] == [1, 1, 1]
    assert [s.rois for s in again] == [s.rois for s in spectra]


def test_a_refresh_with_unchanged_files_reads_none(three, reads, empty_cache):
    """Plot lines, plot series and ROI analysis take the file ROIs from the
    parse cache — before, every refresh read each file again (find_roi)."""
    state = _state(three)
    cmds = driver.build_gp_commands(state, "data.csv")
    series = driver.build_plot_series(state)
    rows = driver.roi_analysis(state)
    reads.clear()
    assert driver.build_gp_commands(state, "data.csv") == cmds
    assert driver.build_plot_series(state) == series
    assert driver.roi_analysis(state) == rows
    assert [reads.of(p) for p in three] == [0, 0, 0]
    # the file ROIs are there (one per file, as find_roi reads them)
    assert [(r["path"], r["lo"], r["hi"]) for r in rows if not r["user"]] == [
        (p,) + tuple(int(v) for v in iv.split())
        for p in three for iv in driver.parse_and_merge_intervals(
            driver.find_roi(p))]
    assert len(rows) == 3


@pytest.mark.parametrize("tail", [
    None,                                         # no $ROI block
    ["$ROI:", "2", "10 20", "15 30"],             # two, overlapping
    ["$ROI:", "x", "10 20"],                      # count not a number
    ["$ROI:", "3", "10 20"],                      # fewer lines than counted
    ["$ROI:"],                                    # cut off after the marker
])
def test_cached_rois_are_those_of_the_file(tmp_path, empty_cache, capsys, tail):
    from plotspe.core.roi import find_roi, parse_and_merge_intervals
    p = _write_spe(str(tmp_path / "r.spe"), n=64, roi=False)
    if tail is not None:
        with open(p, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(tail) + "\n")
    capsys.readouterr()
    try:
        expected = parse_and_merge_intervals(find_roi(p))
    except Exception as e:                        # the same error both ways
        expected = type(e)
    want_out = capsys.readouterr().out
    try:
        got = driver._file_roi_intervals(p)
    except Exception as e:
        got = type(e)
    assert got == expected
    assert capsys.readouterr().out == want_out


def test_an_unreadable_file_fails_as_before(tmp_path, capsys):
    from plotspe.core.fsutil import read_text_lines_or_none
    missing = str(tmp_path / "fehlt.spe")
    ok = _write_spe(str(tmp_path / "da.spe"), n=64)
    assert read_text_lines_or_none(missing) is None
    with pytest.raises(TypeError):
        spectrum_math.subtract_spectra_core([ok, missing])
    out = capsys.readouterr().out
    # find_roi quiet since A024 Punkt 6a, parse_file since A034
    assert "Fehler beim Verarbeiten der Datei" not in out
    assert "Fehler beim Verarbeiten von " not in out
    with pytest.raises(ValueError, match="could not be read"):
        driver.metadata(_state([ok, missing]))


# =========================================================================== #
# Punkt 10 — die Vorschau schreibt die Datendatei nur bei geänderten Daten
# =========================================================================== #
from plotspe.core.efficiency import EffCurve           # noqa: E402
from plotspe.core.gnuplot_backend import gp            # noqa: E402

CURVE = EffCurve(coeffs=(0.0, -1.0), covariance=(), chi2=0.0, ndf=0,
                 e_min_kev=1.0, e_max_kev=5000.0).to_dict()   # eps = 1/E


class _Done:
    returncode = 0
    stdout = ""
    stderr = ""


@pytest.fixture
def fake_gnuplot(monkeypatch):
    """``run_script`` stand-in for the preview: writes a small "PNG" to the
    script's output (the data file is what these tests look at)."""
    def fake_run_script(cmds, cwd=None, timeout=None):
        head = 'set output "'
        out = next(c for c in cmds if c.startswith(head))[len(head):-1]
        with open(out, "wb") as f:
            f.write(plotting._PNG_MAGIC + b"fake")
        return _Done()
    monkeypatch.setattr(plotting, "run_script", fake_run_script)


@pytest.fixture
def spectra3(tmp_path):
    return [_write_spe(str(tmp_path / ("p%d.spe" % i)), n=2048, seed=i)
            for i in range(3)]


def _data_file():
    return os.path.join(plotting._preview_workdir(), "data.csv")


_OLD_NS = 1_000_000_000_000_000_000           # September 2001


def _refresh_rewrites(state):
    """Render the preview of *state*; True when that wrote the data file
    (its modification time is set far back before)."""
    data = _data_file()
    if os.path.exists(data):
        os.utime(data, ns=(_OLD_NS, _OLD_NS))
    assert plotting.render_preview_png(state)
    return os.stat(data).st_mtime_ns != _OLD_NS


def _data_text(state):
    """What a fresh write of the data file for *state* holds."""
    return gp.__new__(gp).m_str(
        driver.build_data_columns(state, state.enabled_filenames()))


def _holds_the_data_of(state):
    with open(_data_file(), encoding="utf-8") as f:
        return f.read() == _data_text(state)


def test_an_unchanged_refresh_does_not_rewrite_the_data_file(spectra3,
                                                             fake_gnuplot):
    state = _state(spectra3[:2])
    plotting.render_preview_png(state)
    assert not _refresh_rewrites(state)
    assert not _refresh_rewrites(state.copy())
    assert _holds_the_data_of(state)


def _set(key, value):
    def change(state, paths):
        state.settings[key] = value
    change.__name__ = "%s=%s" % (key, value)
    return change


def _row(attr, value, i=1):
    def change(state, paths):
        setattr(state.rows[i], attr, value)
    change.__name__ = "row%d.%s=%s" % (i, attr, value)
    return change


def _override(state, paths):
    state.energy_cal[user_roi_key(paths[0])] = [1.0, 0.25, 0.0]


@pytest.mark.parametrize("change", [
    _set("title_var", "Neuer Titel"), _set("xlabel", "E"), _set("ylabel", "N"),
    _set("xrange1", "10"), _set("xrange2", "200"), _set("yrange1", "1"),
    _set("yrange2", "9999"), _set("logcheck", True), _set("logx", True),
    _set("gridcheck", True), _set("plotstyle", "Steps"),
    _set("key_placement", "top left in"), _set("plotway", "Single plot channels"),
    _set("displayroi", False), _set("xoffset_var", "50"),
    _row("label", "anders"), _row("color", "#123456"), _row("line_style", "dashed"),
    _row("y_axis", 2),
    _override,                   # scalar efficiency: the counts do not change
], ids=lambda f: f.__name__)
def test_label_range_and_style_changes_do_not_rewrite(spectra3, fake_gnuplot,
                                                      change):
    state = _state(spectra3[:2])
    plotting.render_preview_png(state)
    change(state, spectra3)
    assert not _refresh_rewrites(state)
    assert _holds_the_data_of(state)


def _add_spectrum(state, paths):
    state.rows.append(SpectrumRow(file_path=paths[2], color="#00ff00"))


def _disable(state, paths):
    state.rows[1].enabled = False


def _swap(state, paths):
    state.rows.reverse()


def _curve_mode(state, paths):
    state.rows[0].eff_mode = "curve"
    state.set_own_efficiency_curve(paths[0], CURVE)


def _shared_curve(state, paths):
    state.rows[1].eff_mode = "curve"
    state.efficiency = {"mode": "curve", "curve": CURVE, "points": []}


def _other_curve(state, paths):
    state.set_own_efficiency_curve(paths[0], EffCurve(
        coeffs=(0.5, -1.0), covariance=(), chi2=0.0, ndf=0,
        e_min_kev=1.0, e_max_kev=5000.0).to_dict())


def _file_changed(state, paths):
    """Same size, one count more in the first channel, new modification time."""
    p = paths[1]
    st = os.stat(p)
    with open(p, encoding="utf-8") as f:
        lines = f.read().split("\n")
    first = lines.index("$DATA:") + 2
    old = lines[first]
    lines[first] = str(int(old) + 1).rjust(len(old))
    assert len(lines[first]) == len(old) and lines[first] != old
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 3_000_000_000))
    assert os.stat(p).st_size == st.st_size


@pytest.mark.parametrize("prepare, change", [
    (None, _add_spectrum),
    (None, _disable),
    (None, _swap),
    (None, _row("efficiency", "2")),
    (None, _row("efficiency", "0.5", i=0)),
    (None, _curve_mode),
    (None, _shared_curve),
    (_curve_mode, _override),
    (_curve_mode, _other_curve),
    (None, _set("divliv_var", True)),
    (None, _set("offset_var", "5")),
    (None, _file_changed),
], ids=["spectrum-added", "row-disabled", "order", "efficiency",
        "efficiency-first", "curve-own", "curve-shared",
        "calibration-override-in-curve-mode", "other-curve", "livetime",
        "y-offset", "file-changed"])
def test_every_data_change_rewrites(spectra3, fake_gnuplot, prepare, change):
    state = _state(spectra3[:2])
    if prepare is not None:
        prepare(state, spectra3)
    plotting.render_preview_png(state)
    assert _holds_the_data_of(state)
    before = _data_text(state)
    change(state, spectra3)
    assert _refresh_rewrites(state)
    assert _holds_the_data_of(state)
    assert _data_text(state) != before
    assert not _refresh_rewrites(state)          # and then not again


def test_a_lost_or_foreign_data_file_is_written_again(spectra3, fake_gnuplot):
    state = _state(spectra3[:2])
    plotting.render_preview_png(state)
    os.remove(_data_file())
    plotting.render_preview_png(state)
    assert _holds_the_data_of(state)
    with open(_data_file(), "w", encoding="utf-8") as f:
        f.write("1 2\n")                         # another size: not trusted
    plotting.render_preview_png(state)
    assert _holds_the_data_of(state)


def _png_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def test_real_preview_png_is_the_same_without_the_rewrite(spectra3, monkeypatch):
    """gnuplot draws the same image from the kept data file: unchanged, and
    after a title/range change compared with a forced fresh write."""
    state = _state(spectra3[:2])
    first = _png_bytes(plotting.render_preview_png(state))
    assert not _refresh_rewrites(state)
    assert _png_bytes(plotting.render_preview_png(state)) == first
    state.settings.update(title_var="Anderer Titel", xrange1="20", xrange2="300")
    data = _data_file()
    os.utime(data, ns=(_OLD_NS, _OLD_NS))
    kept = _png_bytes(plotting.render_preview_png(state))
    assert os.stat(data).st_mtime_ns == _OLD_NS            # not rewritten
    monkeypatch.setattr(plotting, "_last_data", None)      # forget: write anew
    fresh = _png_bytes(plotting.render_preview_png(state))
    assert os.stat(data).st_mtime_ns != _OLD_NS
    assert kept == fresh and kept != first
