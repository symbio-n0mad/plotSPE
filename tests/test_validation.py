"""Tests for the shared input-validation predicates (the red-highlight bug fix)."""
from plotspe.core import validation as V


def test_range_bound_accepts_reals_and_blank():
    for s in ["", "  ", "0", "100", "-10", "+5", "12.5", "1e3", "1E4", "-0.5", "100 "]:
        assert V.is_valid_range_bound(s), s


def test_range_bound_rejects_garbage_and_locale_comma():
    for s in ["abc", "1,5", "1.2.3", "--1", "kev"]:
        assert not V.is_valid_range_bound(s), s


def test_efficiency_is_any_positive_real():
    for s in ["1", "0.5", "2", "250", "1.2"]:
        assert V.is_valid_efficiency(s), s
    for s in ["0", "-1", "", "abc", "1,2"]:
        assert not V.is_valid_efficiency(s), s


def test_probability_is_zero_to_one():
    for s in ["0", "0.5", "1", "0.99"]:
        assert V.is_valid_probability(s), s
    for s in ["1.5", "-0.1", "2", "", "abc"]:
        assert not V.is_valid_probability(s), s


def test_border_width_blank_or_real():
    assert V.is_valid_border_width("")
    assert V.is_valid_border_width("2")
    assert V.is_valid_border_width("-1")
    assert not V.is_valid_border_width("x")


def test_loadable_spe_name_format_only():
    for p in ["a.spe", "A.Spe", "b.SPE", "c.sep", "/path/to/Ra-226.Spe"]:
        assert V.is_loadable_spe_name(p), p
    for p in ["a.txt", "spe", "note.spe.txt"]:
        assert not V.is_loadable_spe_name(p), p


def test_range_bound_accepts_gnuplot_autoscale_star():
    # '*' (and *<limit / limit<*) is valid gnuplot autoscale syntax for an axis
    # bound and must not be flagged red
    for s in ["*", "*<100", "0<*", " * ", "", "3.5", "-2e3"]:
        assert V.is_valid_range_bound(s), s
    for s in ["abc", "*x", "1<2<3", "**"]:
        assert not V.is_valid_range_bound(s), s


def test_offset_is_number_only_not_star():
    # an offset is a real displacement; '*' is not meaningful there
    assert V.is_valid_offset("") and V.is_valid_offset("5") and V.is_valid_offset("-1.5")
    assert not V.is_valid_offset("*")
    assert not V.is_valid_offset("abc")
