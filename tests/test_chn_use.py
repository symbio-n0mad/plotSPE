"""A ``.chn`` is used like a ``.spe`` — transparently (A003).

The same spectrum as ``mini.spe`` and as ``mini.chn`` gives the same parse
result (counts, times, calibration), the same data columns and the same
gnuplot commands; plotting and the preview leave no file behind; the
metadata shows date and times. Fixtures are copied into ``tmp_path`` —
nothing is ever written into ``tests/fixtures``."""
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chn_bytes as cb  # noqa: E402

import plotSPE as P  # noqa: E402
from plotspe.core import chn, filetypes  # noqa: E402
from plotspe.core.fsutil import read_text_lines  # noqa: E402
from plotspe.core.roi import find_roi  # noqa: E402
from plotspe.core.spe import parse_file, parse_meta, parse_text_file  # noqa: E402
from plotspe.gui_modern import driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


@pytest.fixture
def pair(tmp_path):
    """``(spe, chn)``: mini.spe WITHOUT its ROI block (a .chn carries no
    ROIs) and mini.chn, each in a folder of its own, same base name."""
    a, b = tmp_path / "als spe", tmp_path / "als chn"
    a.mkdir()
    b.mkdir()
    text = _bytes(os.path.join(FIXTURES, "mini.spe")).replace(
        b"$ROI:\n2\n2 4\n5 6\n", b"$ROI:\n0\n")
    assert b"$ROI:\n0\n" in text
    spe = str(a / "mini.spe")
    with open(spe, "wb") as f:
        f.write(text)
    path = str(b / "mini.chn")
    shutil.copyfile(os.path.join(FIXTURES, "mini.chn"), path)
    return spe, path


def _state(path, **settings):
    s = dict(DEFAULTS, outputname="out", roicolor="#ff0000", eff_var="1")
    s.update(settings)
    return GuiState(rows=[SpectrumRow(file_path=path, color="#0000ff",
                                      label="L")], settings=s)


# =========================================================================== #
# the one reading place
# =========================================================================== #
def test_chn_is_a_spectrum_in_every_spelling():
    for name in ("a.chn", "A.CHN", "a.Chn", "a.cHN", r"C:\Daten ä\b.Chn", "C:/x y/c.CHN"):
        assert filetypes.is_spectrum(name) and filetypes.is_chn(name), name
    for name in ("a.spe", "a.chn.txt", "a.json", "achn"):
        assert not filetypes.is_chn(name), name


@pytest.mark.parametrize("name", ["mini.chn", "MINI.CHN", "Mini.Chn", "Meß reihe ä.cHn"])
def test_read_text_lines_gives_the_spe_lines(tmp_path, name):
    path = str(tmp_path / name)
    shutil.copyfile(os.path.join(FIXTURES, "mini.chn"), path)
    lines = read_text_lines(path)
    assert lines == [l + "\n" for l in chn.chn_to_spe_lines(chn.read_chn(path))]
    assert lines[0] == "$SPEC_ID:\n"
    assert os.listdir(str(tmp_path)) == [name]     # nothing written


def test_paths_relative_absolute_and_both_slash_styles(tmp_path, monkeypatch):
    folder = tmp_path / "Unter ordner ä"
    folder.mkdir()
    shutil.copyfile(os.path.join(FIXTURES, "mini.chn"), str(folder / "m.CHN"))
    monkeypatch.chdir(tmp_path)
    absolute = str(folder / "m.CHN")
    spellings = [os.path.join("Unter ordner ä", "m.CHN"), "Unter ordner ä/m.CHN",
                 absolute, absolute.replace("\\", "/")]
    for path in spellings:
        parsed = parse_file(path)
        assert parsed is not None, path
        assert parsed[1] == "m"
        assert parsed[9] == [str(c) for c in range(1, 9)]


def test_parse_file_same_counts_times_and_calibration(pair):
    spe, path = pair
    a, b = parse_file(spe), parse_file(path)
    assert b[1] == a[1] == "mini"
    assert b[2] == a[2] == "100 110"                   # $MEAS_TIM
    assert b[3] == a[3] == "0 7"                       # $DATA
    assert b[9] == a[9]                                # counts
    for idx in (6, ):                                  # $ENER_FIT
        assert [float(v) for v in b[idx].split()] == [float(v) for v in a[idx].split()]
    assert [float(v) for v in b[7][1].split()[:3]] == \
        [float(v) for v in a[7][1].split()[:3]]        # $MCA_CAL
    assert b[10][b[10].index("$DATE_MEA:") + 1] == "01/01/2024 00:00:00"


def test_a_chn_has_no_rois(pair):
    assert find_roi(pair[1]) == []


@pytest.mark.parametrize("settings", [
    {},
    {"divliv_var": True, "eff_var": "2", "offset_var": "3"},
])
def test_same_data_columns(pair, settings):
    spe, path = pair
    assert driver.build_data_columns(_state(path, **settings), [path]) == \
        driver.build_data_columns(_state(spe, **settings), [spe])


@pytest.mark.parametrize("settings", [
    {"plotway": "Single plot energy", "outputradio": "png"},
    {"plotway": "Single plot channels", "outputradio": "pdf", "displayroi": True},
    {"plotway": "Multiple plots energy", "outputradio": "png", "displayroi": True},
    {"plotway": "Multiple plots channels", "outputradio": "interactive window",
     "divliv_var": True, "eff_var": "2", "plotstyle": "Steps"},
])
def test_same_gnuplot_commands(pair, settings, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    spe, path = pair
    assert driver.build_gp_commands(_state(path, **settings), "data.dat") == \
        driver.build_gp_commands(_state(spe, **settings), "data.dat")


def test_marker_view_peaks_and_rebin_data_from_a_chn(pair):
    spe, path = pair
    view = driver.spectrum_view(_state(path))
    assert view["counts"] == [float(c) for c in range(1, 9)]
    assert view["livetime"] == 100.0
    assert view["koeff"] == (0.0, 1.0, 0.0)
    assert driver.detect_peaks(_state(path)) == driver.detect_peaks(_state(spe))
    result = driver.rebin_spectrum(_state(path), 2)
    assert result[2] == [3, 7, 11, 15]
    assert (result[3], result[4]) == (100, 110)


def test_user_rois_and_calibration_override_on_a_chn(pair):
    spe, path = pair
    rows = []
    for p in (spe, path):
        state = _state(p, displayroi=True)
        state.add_user_roi(p, 2, 5)
        state.set_energy_cal(p, [1.0, 2.0, 0.0])
        rows.append([{k: v for k, v in r.items() if k not in ("file", "path")}
                     for r in driver.roi_analysis(state)])
    assert rows[0] == rows[1] and len(rows[0]) == 1


# =========================================================================== #
# metadata
# =========================================================================== #
def test_metadata_shows_date_and_measuring_times(tmp_path):
    path = str(tmp_path / "Probe.chn")
    with open(path, "wb") as f:
        f.write(cb.chn_bytes([10, 20, 30], real_ticks=6001, live_ticks=5000,
                             date=b"24DEC991", time=b"2359", seconds=b"58"))
    report = driver.metadata(_state(path))
    text = report["combined_string"]
    assert "DATE_MEAS: 12/24/2099 23:59:58" in text
    assert "MEAS_TIM:live:100 real:120" in text      # 120.02 s -> 120
    assert "all counts: 60" in text
    assert (report["sum_live"], report["sum_real"]) == (100, 120)
    assert report["deadtime"] == 20
    assert parse_meta(path)[0] == "Probe"
    assert "DET# 1" in parse_text_file(path)


# =========================================================================== #
# plotting and the preview write nothing next to the .chn
# =========================================================================== #
def test_plot_data_and_commands_create_no_file(pair, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = pair[1]
    folder = os.path.dirname(path)
    before = sorted(os.listdir(folder))
    state = _state(path, displayroi=True)
    driver.build_data_columns(state, [path])
    driver.build_gp_commands(state, "x.dat")
    driver.build_plot_series(state)
    driver.roi_analysis(state)
    driver.spectrum_view(state)
    driver.metadata(state)
    assert sorted(os.listdir(folder)) == before == ["mini.chn"]


@pytest.mark.skipif(not shutil.which("gnuplot"), reason="preview render needs gnuplot")
def test_preview_creates_no_file(pair, tmp_path, monkeypatch):
    from plotspe.gui_modern import plotting
    monkeypatch.chdir(tmp_path)
    path = pair[1]
    folder = os.path.dirname(path)
    png = plotting.render_preview_png(_state(path))
    assert png and os.path.exists(png)
    assert os.listdir(folder) == ["mini.chn"]


# =========================================================================== #
# broken files: a clear message, no crash
# =========================================================================== #
@pytest.mark.parametrize("data, reason", [
    (b"\x00\x01" * 30, "file id 256, expected -1"),
    (b"\xff\xff", "only 2 bytes"),
    (cb.chn_bytes([1, 2, 3], with_trailer=False)[:-1], "cut short"),
    (b"%PDF-1.7\n" * 20, "no ORTEC .chn file"),
])
def test_broken_chn_gives_a_readable_error(tmp_path, data, reason):
    path = str(tmp_path / "kaputt.CHN")
    with open(path, "wb") as f:
        f.write(data)
    assert parse_file(path) is None           # the parser itself does not raise
    assert find_roi(path) == []
    with pytest.raises(chn.ChnError, match=reason):
        driver.build_data_columns(_state(path), [path])
    with pytest.raises(chn.ChnError, match="kaputt.CHN"):
        driver.metadata(_state(path))
    assert driver.spectrum_view(_state(path)) is None
    assert driver.roi_analysis(_state(path, displayroi=True)) == []


@pytest.mark.parametrize("kind", ["chn", "spe"])
def test_metadata_with_real_time_zero_does_not_crash(tmp_path, kind):
    """A measurement that never ran ("0 0") — no ZeroDivisionError,
    for a .chn and a .spe alike."""
    path = str(tmp_path / "null.chn")
    with open(path, "wb") as f:
        f.write(cb.chn_bytes([1, 2, 3], real_ticks=0, live_ticks=0))
    if kind == "spe":
        path = chn.convert_chn_to_spe(path)
    report = driver.metadata(_state(path))
    assert "MEAS_TIM:live:0 real:0" in report["combined_string"]
    assert "average-dead%:n/a" in report["combined_string"]
    assert "average-dead%: n/a" in report["per_file_info"][0]
    assert report["deadtimep_avg"] == 0


def test_metadata_dead_time_unchanged_for_normal_files():
    report = driver.metadata(_state(os.path.join(FIXTURES, "mini.chn")))
    assert "average-dead%:9.091" in report["combined_string"]
    assert report["deadtimep_avg"] == 9.0909


def test_chn_without_trailer_loads_uncalibrated(tmp_path):
    path = str(tmp_path / "ohne.chn")
    with open(path, "wb") as f:
        f.write(cb.chn_bytes([5, 6, 7], with_trailer=False))
    parsed = parse_file(path)
    assert parsed[9] == ["5", "6", "7"]
    assert driver.spectrum_view(_state(path))["koeff"] == (0.0, 1.0, 0.0)
    assert driver.spectrum_view(_state(path))["calibrated"] is True
