"""Nuclide assignment of a peak for the decay correction (A008).

Automatic: the library lines within 2 keV of the calibrated centroid;
exactly one is an unambiguous assignment, several mean the user picks.
Manual: any library line or a custom entry, also without a calibration.
Stored assignments are made safe like every other config value.

The library numbers are those of the synthetic test database
(``tests/nucdb_synthetic.py``, invented values); custom entries are
invented as well."""
import math

import pytest

from plotspe.core import decay, nuclides
from plotspe.core.decay import LineData
from tests import nucdb_synthetic as syn


# --------------------------------------------------------------- automatic
@pytest.mark.parametrize("centroid, nuclide, energy", [
    (661.8, "Cs-137", 662.0),     # Cs-137 test line, 0.2 keV off
    (1173.3, "Co-60", 1173.0),     # Co-60 test lines
    (1332.8, "Co-60", 1332.0),
    (140.3, "Tc-99m", 140.5),
])
def test_automatic_assignment_hits_the_test_lines(centroid, nuclide, energy):
    a = nuclides.assign_line(centroid)
    assert a.unique is not None and not a.ambiguous
    assert (a.unique.line.nuclide, a.unique.line.energy_kev) == (nuclide, energy)
    assert a.unique.delta_kev == pytest.approx(centroid - energy)


def test_ambiguous_peak_gives_a_choice_best_first():
    """122.06 keV: Co-57 122.1 (delta 0.04) and Eu-152 122.0 (0.06)."""
    a = nuclides.assign_line(122.06)
    assert a.unique is None and a.ambiguous
    assert [(m.line.nuclide, m.line.energy_kev) for m in a.candidates] == [
        ("Co-57", 122.1), ("Eu-152", 122.0)]


def test_no_calibration_or_nothing_near_gives_no_candidates():
    assert nuclides.assign_line(None).candidates == ()
    nothing = nuclides.assign_line(5000.0)
    assert nothing.candidates == () and nothing.unique is None
    assert nuclides.ASSIGN_TOLERANCE_KEV == 2.0
    # a wider window can make a unique peak ambiguous
    assert nuclides.assign_line(661.9, tolerance_kev=5.0).ambiguous   # + Bi-214 665.0


# ------------------------------------------------------- library line data
def test_line_data_of_tc99m():
    line = nuclides.find_line("Tc-99m", 140.5)
    data = nuclides.line_data(line)
    assert data == LineData("Tc-99m", 6.0, "h", 0.01, 140.5, 89.0, 0.5, True)
    assert data.half_life_s() == pytest.approx((6.0 * 3600, 0.01 * 3600))
    assert data.p_gamma == pytest.approx(0.89) and data.p_gamma_sigma == pytest.approx(0.005)


def test_stored_library_assignment_round_trip():
    line = nuclides.find_line("Co-60", 1332.0)
    stored = nuclides.library_assignment(line)
    assert stored == {"nuclide": "Co-60", "energy_kev": 1332.0}
    data = nuclides.assignment_line(stored)
    assert (data.name, data.unit, data.energy_kev) == ("Co-60", "a", 1332.0)
    # a nuclide or line the library no longer has: no data (never a crash)
    assert nuclides.assignment_line({"nuclide": "Xx-1", "energy_kev": 1.0}) is None
    assert nuclides.assignment_line({"nuclide": "Co-60", "energy_kev": 1000.0}) is None


# ----------------------------------------------------------------- manual
def test_custom_assignment_works_without_calibration():
    line = LineData("Mo-99", 66.0, "h", 0.01, None, 12.0, 0.2, library=False)
    stored = decay.custom_assignment(line)
    assert stored == {"custom": True, "name": "Mo-99", "half_life": 66.0,
                      "unit": "h", "half_life_sigma": 0.01, "p_gamma_pct": 12.0,
                      "p_gamma_sigma_pct": 0.2, "energy_kev": None}
    back = nuclides.assignment_line(stored)
    assert back == line
    # and it computes: rate at the start of a 1 h measurement
    t, s = back.half_life_s()
    r = decay.rate_at(1000.0, None, 3500.0, 3600.0, t, s)
    x = math.log(2) / (66.0 * 3600) * 3600
    assert r.value == pytest.approx(1000 / 3500 * x / (1 - math.exp(-x)), rel=1e-12)


def test_custom_without_emission_probability_gives_only_rates():
    stored = decay.custom_assignment(LineData("X", 2.0, "d", None, None, None, None, False))
    data = nuclides.assignment_line(stored)
    assert data.p_gamma is None
    t, s = data.half_life_s()
    res = decay.decay_correct(100.0, 10.0, 50.0, 60.0, t, s, efficiency=0.1,
                              p_gamma=data.p_gamma)
    assert res.activity_start is None and "emission probability" in res.activity_note


# --------------------------------------------------------------- hardening
@pytest.mark.parametrize("value, expected", [
    ({"nuclide": "Cs-137", "energy_kev": 662.0},
     {"nuclide": "Cs-137", "energy_kev": 662.0}),
    ({"nuclide": " Cs-137 ", "energy_kev": 662.0, "efficiency": 0.02,
      "efficiency_sigma": "x"},
     {"nuclide": "Cs-137", "energy_kev": 662.0, "efficiency": 0.02}),
    ({"nuclide": "Cs-137", "energy_kev": "661"}, None),
    ({"nuclide": "", "energy_kev": 661.0}, None),
    ({"nuclide": "Cs-137"}, None),
    ({"custom": True, "name": 5, "half_life": 2, "unit": "d",
      "half_life_sigma": -1, "p_gamma_pct": 150, "efficiency": -2},
     {"custom": True, "name": "Custom", "half_life": 2.0, "unit": "d",
      "half_life_sigma": None, "p_gamma_pct": None, "p_gamma_sigma_pct": None,
      "energy_kev": None}),
    ({"custom": True, "half_life": 0, "unit": "d"}, None),
    ({"custom": True, "half_life": 1, "unit": "years"}, None),
    ({"custom": "yes", "half_life": 1, "unit": "d"}, None),
    ({"custom": True, "half_life": True, "unit": "d"}, None),
    ("Cs-137", None), (None, None), ([1], None),
])
def test_stored_assignments_are_made_safe(value, expected):
    assert decay.clean_assignment(value) == expected


@pytest.mark.parametrize("value, expected", [
    ({"stamp": "2024-11-20T10:13:01", "is_end": True},
     {"stamp": "2024-11-20T10:13:01", "is_end": True, "target": None}),
    ({"stamp": "2024-11-20 10:13", "is_end": "yes", "target": "kaputt"},
     {"stamp": "2024-11-20T10:13:00", "is_end": False, "target": None}),
    ({"stamp": None, "target": "2025-01-01T00:00:00"},
     {"stamp": None, "is_end": False, "target": "2025-01-01T00:00:00"}),
    ({"stamp": "11/20/2024 10:13:01"}, None),
    ({"is_end": True}, None), ("2024-11-20T10:13:01", None), (7, None),
])
def test_stored_timestamps_are_made_safe(value, expected):
    assert decay.clean_measurement_time(value) == expected


@pytest.mark.parametrize("key, ok", [
    ("2-4", True), ("120-180#2", True), ("0-0", True), ("2-4#0", False),
    ("4", False), ("a-b", False), ("-1-4", False), ("2-4#", False),
    ("２-４", False), (5, False), ("2-4 ", False)])
def test_area_keys(key, ok):
    assert decay.is_area_key(key) is ok


def test_area_key_format():
    assert decay.area_key(2, 4) == "2-4"
    assert decay.area_key(120, 180, peak=2) == "120-180#2"


# ------------------------------------------------- A025: data from NucDB
def test_stored_assignment_gets_the_numbers_of_the_database_in_use(tmp_path):
    """A stored assignment names only nuclide + energy: it gets the numbers
    of the database in use — another database (re-evaluated values), other
    numbers (INTEGRATION 2.3)."""
    stored = {"nuclide": "Pb-212", "energy_kev": 239.0}
    data = nuclides.assignment_line(stored)
    assert (data.half_life, data.unit, data.half_life_sigma) == (10.5, "h", 0.01)
    assert (data.p_gamma_pct, data.p_gamma_sigma_pct) == (43.0, 0.2)
    assert data.half_life_s()[0] == pytest.approx(10.5 * 3600)

    def change(gammas):
        for g in gammas:
            if g["nuclide"] == "Pb-212" and g["energy_kev"] == 239.0:
                g["intensity"], g["intensity_unc"] = 0.44, 0.003

    nuclides.set_database_path(syn.write_database(tmp_path / "re", change=change))
    data = nuclides.assignment_line(stored)
    assert (data.p_gamma_pct, data.p_gamma_sigma_pct) == (44.0, 0.3)


def test_unusable_database_leaves_custom_assignments_working(tmp_path):
    before = nuclides.database_path()
    try:
        nuclides.set_database_path(str(tmp_path))       # no database there
        assert nuclides.assign_line(661.9).unique is None
        custom = {"custom": True, "name": "Mo-99", "half_life": 66.0,
                  "unit": "h", "half_life_sigma": None, "p_gamma_pct": 12.0,
                  "p_gamma_sigma_pct": None, "energy_kev": 740.0}
        assert nuclides.assignment_line(custom).name == "Mo-99"
        assert nuclides.assignment_line(
            {"nuclide": "Cs-137", "energy_kev": 662.0}) is None
    finally:
        nuclides.set_database_path(before)
