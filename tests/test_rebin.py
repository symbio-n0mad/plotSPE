"""Tests for energy-domain resampling and channel rebinning (core/rebin.py)."""

import math

import numpy as np
import pytest

from plotspe.core.rebin import (
    resample_by_energy, rebin, rebin_calibration, _poly,
)


# --------------------------------------------------------------------------- #
# resample_by_energy
# --------------------------------------------------------------------------- #
def test_resample_identity_calibration_is_unchanged():
    counts = [3.0, 5.0, 7.0, 2.0, 9.0]
    out = resample_by_energy(counts, (0.0, 1.0, 0.0), (0.0, 1.0, 0.0), 5)
    assert np.allclose(out, counts)


def test_resample_conserves_counts_onto_finer_grid():
    counts = [10.0, 20.0, 30.0, 40.0]
    # target grid: half the channel width (k1=0.5) but the SAME energy span
    # [-0.5, 3.5] as the source, so no counts fall off the edges
    out = resample_by_energy(counts, (0.0, 1.0, 0.0), (-0.25, 0.5, 0.0), 8)
    assert abs(sum(out) - sum(counts)) < 1e-9      # counts conserved
    assert len(out) == 8


def test_resample_shifted_calibration_moves_counts():
    # a single count-block at channels 4..5; source shifted by +2 keV vs ref
    counts = [0.0] * 10
    counts[4] = counts[5] = 100.0
    out = resample_by_energy(counts, (2.0, 1.0, 0.0), (0.0, 1.0, 0.0), 10)
    # source energies 4->6 keV, 5->7 keV land on ref channels 6 and 7
    assert abs(sum(out) - 200.0) < 1e-6
    assert out[6] > 50 and out[7] > 50 and out[4] < 1e-6


def test_resample_non_monotonic_raises():
    with pytest.raises(ValueError):
        resample_by_energy([1.0, 2.0], (0.0, -1.0, 0.0), (0.0, 1.0, 0.0), 2)


# --------------------------------------------------------------------------- #
# rebin + calibration transform
# --------------------------------------------------------------------------- #
def test_rebin_sums_groups_and_drops_remainder():
    assert rebin([1, 2, 3, 4, 5, 6, 7], 2) == [3.0, 7.0, 11.0]   # 7th dropped
    assert rebin([1, 2, 3], 1) == [1.0, 2.0, 3.0]


def test_rebin_calibration_keeps_energy_linear():
    # linear cal E = 2 + 0.5*ch; rebin by 4 -> new channel j at old-centre
    koeff = (2.0, 0.5, 0.0)
    new = rebin_calibration(koeff, 4)
    # new channel j energy must equal old energy at ch = 4j + 1.5
    for j in (0, 1, 5):
        old_ch = 4 * j + (4 - 1) / 2.0
        assert abs(_poly(j, new) - _poly(old_ch, koeff)) < 1e-9


def test_rebin_calibration_keeps_energy_quadratic():
    koeff = (1.0, 0.4, 1e-4)
    factor = 3
    new = rebin_calibration(koeff, factor)
    for j in (0, 2, 7):
        old_ch = factor * j + (factor - 1) / 2.0
        assert abs(_poly(j, new) - _poly(old_ch, koeff)) < 1e-9


# --------------------------------------------------------------------------- #
# calibration-aware add/subtract (spectrum_math)
# --------------------------------------------------------------------------- #
def _write_spe(path, counts, ener_fit="0.0 1.0", live=100, real=110):
    lines = ["$SPEC_ID:", "s", "$MEAS_TIM:", "%d %d" % (live, real),
             "$DATA:", "0 %d" % (len(counts) - 1)]
    lines += ["       %d" % c for c in counts]
    lines += ["$ROI:", "1", "1 2",
              "$ENER_FIT:", ener_fit, "$MCA_CAL:", "3", ener_fit + " 0.0"]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return str(path)


def test_aligned_add_same_calibration_equals_channelwise(tmp_path):
    from plotspe.core.spectrum_math import combine_spectra, combine_spectra_aligned
    a = _write_spe(tmp_path / "a.spe", [1, 2, 3, 4, 5], ener_fit="0.0 0.5")
    b = _write_spe(tmp_path / "b.spe", [5, 4, 3, 2, 1], ener_fit="0.0 0.5")
    ch = combine_spectra([a, b])[0]
    al = combine_spectra_aligned([a, b])[0]
    assert ch == al == [6, 6, 6, 6, 6]


def test_aligned_add_shifted_calibration_moves_counts(tmp_path):
    from plotspe.core.spectrum_math import combine_spectra_aligned
    # file b has a +1 keV offset vs a (both k1=1): b's channel i lands one
    # channel higher on a's grid
    a = _write_spe(tmp_path / "a.spe", [0, 0, 10, 0, 0], ener_fit="0.0 1.0")
    b = _write_spe(tmp_path / "b.spe", [0, 0, 10, 0, 0], ener_fit="1.0 1.0")
    out = combine_spectra_aligned([a, b])[0]
    assert sum(out) == 20
    assert out[2] == 10 and out[3] == 10       # a at ch2, b shifted to ch3


def test_aligned_subtract_same_calibration_matches_core(tmp_path):
    from plotspe.core.spectrum_math import (
        subtract_spectra_core, subtract_spectra_aligned)
    a = _write_spe(tmp_path / "a.spe", [10, 10, 10], ener_fit="0.0 0.5", live=100)
    b = _write_spe(tmp_path / "b.spe", [2, 2, 2], ener_fit="0.0 0.5", live=100)
    core = subtract_spectra_core([a, b])[0]
    al = subtract_spectra_aligned([a, b])[0]
    assert list(core) == list(al) == [8, 8, 8]


def test_driver_rebin_spectrum_roundtrip(tmp_path, monkeypatch):
    import plotSPE
    from plotspe.core.spe import parse_file
    from plotspe.core.spectrum_math import koeff_of_spe
    from plotspe.gui_modern.state import GuiState, SpectrumRow
    from plotspe.gui_modern import driver
    monkeypatch.chdir(tmp_path)
    src = _write_spe(tmp_path / "s.spe", [10, 20, 30, 40, 50, 60, 70, 80],
                     ener_fit="0.0 1.0")
    st = GuiState(rows=[SpectrumRow(file_path=src)],
                  settings=dict(plotSPE.EXTRA_CONFIG[0], outputname="reb"))
    out, temp, cl, lv, rt = driver.rebin_spectrum(st, 2, path=src)
    plotSPE.save_output_file(out, temp, cl, lv, rt)
    back = parse_file(out)
    assert [int(c) for c in back[9]] == [30, 70, 110, 150]   # pairwise sums
    k = koeff_of_spe(back)
    assert abs(k[0] - 0.5) < 1e-6 and abs(k[1] - 2.0) < 1e-6  # cal transformed
    assert back[11][2].split()[:2] == ["0", "1"]             # ROI 1 2 -> 0 0..


def test_driver_rebin_cuts_rois_at_the_end_and_drops_shape_cal(tmp_path, monkeypatch):
    """A037 Punkt 3: 8 Kanäle, Faktor 3 -> 2 Kanäle (0, 1). ROI 1..2 -> 0..0;
    ROI 4..7 -> 1..2, begrenzt auf 1..1; ROI 6..7 -> 2..2 liegt ganz im
    entfallenden Rest und fällt weg (Zähler 3 -> 2). $SHAPE_CAL (Kanäle)
    steht nicht mehr in der Datei."""
    import plotSPE
    from plotspe.core.spe import parse_file
    from plotspe.gui_modern.state import GuiState, SpectrumRow
    from plotspe.gui_modern import driver
    monkeypatch.chdir(tmp_path)
    lines = ["$SPEC_ID:", "s", "$MEAS_TIM:", "100 110", "$DATA:", "0 7"]
    lines += ["       %d" % c for c in range(1, 9)]
    lines += ["$ROI:", "3", "1 2", "4 7", "6 7", "$ENER_FIT:", "0.0 1.0",
              "$MCA_CAL:", "3", "0.0 1.0 0.0", "$SHAPE_CAL:", "3", "1.0 0.0 0.0"]
    src = tmp_path / "s.spe"
    src.write_text("\n".join(lines) + "\n", encoding="utf-8")
    st = GuiState(rows=[SpectrumRow(file_path=str(src))],
                  settings=dict(plotSPE.EXTRA_CONFIG[0], outputname="reb"))
    out, temp, cl, lv, rt = driver.rebin_spectrum(st, 3, path=str(src))
    assert cl == [6, 15]
    plotSPE.save_output_file(out, temp, cl, lv, rt)
    back = parse_file(out)
    i = back[11].index("$ROI:")
    assert back[11][i + 1:i + 4] == ["2", "0 0", "1 1"]
    assert "$SHAPE_CAL:" not in back[11] and back[8] == []
    # factor 1 (Auto apply energy calibration) keeps $SHAPE_CAL and the ROIs
    foot = driver._rebin_footer(["$ROI:", "1", "6 7", "$SHAPE_CAL:", "3",
                                 "1.0 0.0 0.0"], 1, (0.0, 1.0, 0.0))
    assert foot == ["$ROI:", "1", "6 7", "$SHAPE_CAL:", "3", "1.0 0.0 0.0"]


def test_golden_rebin3_rois_cut_and_no_shape_cal():
    """Golden auto/rebin3 (A037 neu aufgenommen): mini.spe hat 8 Kanäle und die
    ROIs 2..4 und 5..6; Faktor 3 -> 2 Kanäle. Von Hand: 2//3 = 0, 4//3 = 1
    -> "0 1"; 5//3 = 1, 6//3 = 2 > 1 -> "1 1". $SHAPE_CAL fehlt."""
    import os
    from plotspe.core.spe import parse_file
    path = os.path.join(os.path.dirname(__file__), "golden", "auto", "rebin3",
                        "mini_rebin3.spe")
    spe = parse_file(path)
    i = spe[11].index("$ROI:")
    assert spe[11][i + 1:i + 4] == ["2", "0 1", "1 1"]
    assert "$SHAPE_CAL:" not in spe[11]
    # Summen 1+2+3 = 6, 4+5+6 = 15; Kanal 7..8 entfallen
    assert [int(c) for c in spe[9]] == [6, 15]


def _one_channel(tmp_path, name, count, live, ener_fit="0.0 1.0"):
    return _write_spe(tmp_path / name, [count], ener_fit=ener_fit, live=live,
                      real=live)


@pytest.mark.parametrize("aligned", [False, True])
def test_subtract_rounds_once_at_the_end(tmp_path, aligned):
    """A037 Punkt 4: A 3 Counts/1200 s, B 0/600 s, C 1/1200 s -> auf 600 s
    normiert 1,5 - 0 - 0,5 = 1 (von Hand). Nach jedem Abzug gerundet wären es
    2 (1,5 -> 2, 2 - 0,5 = 1,5 -> 2)."""
    from plotspe.core.spectrum_math import (
        subtract_spectra_core, subtract_spectra_aligned)
    files = [_one_channel(tmp_path, "a.spe", 3, 1200),
             _one_channel(tmp_path, "b.spe", 0, 600),
             _one_channel(tmp_path, "c.spe", 1, 1200)]
    sub = subtract_spectra_aligned if aligned else subtract_spectra_core
    assert list(sub(files)[0]) == [1]
