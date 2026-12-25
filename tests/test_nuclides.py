"""Checks for ``plotspe.core.nuclides``: the line library read from NucDB
(schema + anchor lines; the NucDB side in ``test_nuclides_nucdb.py``) and
the matching helpers, including the HDTV-style slope-consensus calibration
suggestion with synthetic peaks.

The numbers are those of the synthetic test database
(``tests/nucdb_synthetic.py``, invented values, not evaluated nuclear
data) that ``conftest.py`` installs for every test."""
import pytest

from plotspe.core.calibrate import CalPoint, fit_energy_calibration
from plotspe.core.nuclides import (
    GammaLine,
    LineMatch,
    Nuclide,
    lines_between,
    load_nuclides,
    match_lines,
    suggest_calibration,
)

REQUIRED_NUCLIDES = [
    "Eu-152", "Ba-133", "Co-60", "Co-57", "Cs-137", "Na-22", "Mn-54",
    "Y-88", "Zn-65", "Cd-109", "Am-241", "K-40",
    "Ra-226", "Pb-214", "Bi-214",          # Ra-226 chain
    "Ac-228", "Pb-212", "Bi-212", "Tl-208",  # Th-232 chain
]

# Anchor lines (keV) of the synthetic database, tolerance 0.5 keV.
ANCHORS = {
    "Cs-137": [662.0],
    "Co-60": [1173.0, 1332.0],
    "K-40": [1461.0],
    "Tl-208": [2614.0],
    "Bi-214": [609.0, 1764.0],
    "Pb-214": [352.0],
    "Am-241": [60.0],
    "Eu-152": [122.0, 1408.0],
}


def line_energy(nuc, target):
    return min((l.energy_kev for l in nuc.lines),
               key=lambda e: abs(e - target))


# ------------------------------------------------------------ data integrity

def test_library_comes_from_nucdb():
    """A025: no nuclide data file of plotSPE's own any more."""
    import os
    from plotspe.core import nuclides
    here = os.path.dirname(os.path.abspath(nuclides.__file__))
    assert not os.path.exists(os.path.join(here, "data", "nuclides.json"))
    assert nuclides.database_info()["location"]


def test_all_required_nuclides_present():
    db = load_nuclides()
    for name in REQUIRED_NUCLIDES:
        assert name in db, f"{name} missing from the library"


def test_schema_and_mandatory_fields():
    for name, nuc in load_nuclides().items():
        assert isinstance(nuc, Nuclide) and nuc.name == name
        assert nuc.half_life_value > 0
        assert nuc.half_life_unit in ("a", "d", "h", "min", "s")
        assert nuc.half_life_sigma is None or nuc.half_life_sigma > 0
        assert nuc.source  # per-nuclide evaluation reference
        assert nuc.half_life_text  # display form (format_half_life)
        assert len(nuc.lines) >= 1
        energies = [l.energy_kev for l in nuc.lines]
        assert energies == sorted(energies)
        for line in nuc.lines:
            assert isinstance(line, GammaLine) and line.nuclide == name
            assert line.source  # the source of every line is known
            assert line.energy_kev > 0
            assert line.intensity_pct >= 0.5  # the documented selection cut
            assert (line.energy_sigma_kev is None
                    or line.energy_sigma_kev > 0)
            assert (line.intensity_sigma_pct is None
                    or line.intensity_sigma_pct > 0)


def test_anchor_lines_within_half_kev():
    db = load_nuclides()
    for name, anchors in ANCHORS.items():
        for target in anchors:
            assert line_energy(db[name], target) == pytest.approx(
                target, abs=0.5), f"{name} anchor {target} keV"


def test_known_values_exact():
    db = load_nuclides()
    cs = db["Cs-137"]
    # synthetic: one gamma line of 80.1 %, T1/2 30.0(1) a (the K X-ray of the
    # database is not a library line)
    assert [l.energy_kev for l in cs.lines] == [662.0]
    assert cs.lines[0].intensity_pct == pytest.approx(80.1)
    assert cs.half_life_value == pytest.approx(30.0)  # years
    assert cs.half_life_unit == "a"
    co = db["Co-60"]
    # the 0.008 % line of the database is below the 0.5 % cut
    assert [l.energy_kev for l in co.lines] == [1173.0, 1332.0]


def test_tc99m_is_in_the_library():
    """A008: Tc-99m (a user measures it) — in the synthetic database
    T1/2 = 6.00(1) h and one line above the 0.5 % cut: 140.50(1) keV,
    89.0(5) %; the source is the database's."""
    tc = load_nuclides()["Tc-99m"]
    assert (tc.half_life_value, tc.half_life_unit, tc.half_life_sigma) == (6.0, "h", 0.01)
    assert [(l.energy_kev, l.energy_sigma_kev, l.intensity_pct, l.intensity_sigma_pct)
            for l in tc.lines] == [(140.5, 0.01, 89.0, 0.5)]
    assert tc.source == "SYNTHETIC"  # the source key of the database
    assert tc.chain is None


def test_chain_membership():
    db = load_nuclides()
    for name in ("Pb-214", "Bi-214"):
        assert db[name].chain == "Ra-226"
    for name in ("Ac-228", "Pb-212", "Bi-212", "Tl-208"):
        assert db[name].chain == "Th-232"
    for name in ("Cs-137", "Co-60", "Eu-152"):
        assert db[name].chain is None


def test_load_nuclides_is_cached():
    assert load_nuclides() is load_nuclides()


# ------------------------------------------------------------- lines_between

def test_lines_between_is_sorted_and_bounded():
    lines = lines_between(600, 700)
    energies = [l.energy_kev for l in lines]
    assert energies == sorted(energies)
    assert all(600 <= e <= 700 for e in energies)
    assert 662.0 in energies                      # Cs-137
    assert 609.0 in energies and 665.0 in energies  # Bi-214


def test_lines_between_nuclide_filter():
    only_cs = lines_between(0, 3000, nuclides=["Cs-137"])
    assert [(l.nuclide, l.energy_kev) for l in only_cs] == [
        ("Cs-137", 662.0)]
    as_object = lines_between(0, 3000,
                              nuclides=[load_nuclides()["Cs-137"]])
    assert as_object == only_cs
    with pytest.raises(KeyError):
        lines_between(0, 3000, nuclides=["Xx-999"])


# --------------------------------------------------------------- match_lines

def test_match_lines_sorted_by_abs_delta():
    # Around 1119 keV three library lines compete:
    # Bi-214 1120, Zn-65 1116, Eu-152 1112.
    (matches,) = match_lines([1119.0], tolerance_kev=10.0)
    assert [(m.line.nuclide, m.line.energy_kev) for m in matches] == [
        ("Bi-214", 1120.0), ("Zn-65", 1116.0), ("Eu-152", 1112.0)]
    deltas = [abs(m.delta_kev) for m in matches]
    assert deltas == sorted(deltas)
    assert matches[0].delta_kev == pytest.approx(1119.0 - 1120.0)
    assert all(isinstance(m, LineMatch) for m in matches)


def test_match_lines_one_result_list_per_centroid():
    near_cs, nothing = match_lines([662.4, 40000.0], tolerance_kev=1.5)
    assert near_cs[0].line.nuclide == "Cs-137"
    assert near_cs[0].line.energy_kev == 662.0
    assert nothing == []


def test_match_lines_respects_nuclide_filter_and_tolerance():
    (matches,) = match_lines([662.0], tolerance_kev=1.5,
                             nuclides=["Co-60"])
    assert matches == []
    with pytest.raises(ValueError):
        match_lines([662.0], tolerance_kev=-1)


# ------------------------------------------------- suggest_calibration (HDTV)

# Synthetic spectrum: true calibration E = 0.5 * ch (keV), five real
# Eu-152 peaks + two impostors that match no Eu-152 line at that slope.
EU_LINES = [122.0, 344.0, 779.0, 964.0, 1408.0]
TRUE_SLOPE = 0.5
REAL_PEAKS = [e / TRUE_SLOPE for e in EU_LINES]
IMPOSTORS = [40.0, 1000.0]


def test_consensus_matching_finds_all_real_peaks_and_skips_impostors():
    points = suggest_calibration(REAL_PEAKS + IMPOSTORS, "Eu-152",
                                 tolerance=0.02)
    assert [p.energy_kev for p in points] == EU_LINES
    assert [p.channel for p in points] == REAL_PEAKS  # sorted by channel
    for peak in IMPOSTORS:
        assert peak not in [p.channel for p in points]
    for p in points:
        assert isinstance(p, CalPoint)
        assert p.channel_sigma is None
        assert p.energy_sigma is not None and p.energy_sigma > 0
        assert p.label.startswith("Eu-152 ")


def test_consensus_points_feed_directly_into_the_calibration_fit():
    points = suggest_calibration(REAL_PEAKS + IMPOSTORS, "Eu-152",
                                 tolerance=0.02)
    fit = fit_energy_calibration(points, degree=1)
    assert fit.coeffs == pytest.approx((0.0, TRUE_SLOPE), abs=1e-6)
    assert fit.chi2 == pytest.approx(0.0, abs=1e-9)


def test_consensus_survives_peak_jitter():
    jitter = [-0.4, 0.3, -0.2, 0.5, 0.1]
    peaks = [ch + d for ch, d in zip(REAL_PEAKS, jitter)]
    points = suggest_calibration(peaks, "Eu-152", tolerance=0.02)
    assert [p.energy_kev for p in points] == EU_LINES


def test_no_consensus_returns_empty():
    # A single peak can never form a >= 2 consensus ...
    assert suggest_calibration([1324.0], "Cs-137", tolerance=0.02) == []
    # ... and two peaks competing for the SAME single line neither
    # (each line is assigned at most once).
    assert suggest_calibration([1324.0, 1324.1], "Cs-137",
                               tolerance=0.02) == []
    # ... unless the caller lowers min_matches explicitly.
    single = suggest_calibration([1324.0], "Cs-137", tolerance=0.02,
                                 min_matches=1)
    assert [p.energy_kev for p in single] == [662.0]


def test_suggest_calibration_input_validation():
    assert suggest_calibration([], "Cs-137") == []
    assert suggest_calibration([0.0, -5.0], "Cs-137") == []  # ch > 0 only
    with pytest.raises(ValueError):
        suggest_calibration([100.0], "Cs-137", tolerance=0.0)
    with pytest.raises(KeyError):
        suggest_calibration([100.0], "Xx-999")
