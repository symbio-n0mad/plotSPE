"""Characterization ("golden") tests for the PURE, importable functions of the
original ``plotSPE.py``.

These pin the CURRENT behavior before any refactor. During Phase 1 the imports
move to ``plotspe.core.*`` but the asserted values must stay identical — that is
the proof that no functionality was lost. A few tests deliberately document known
BUGS (marked ``# BUG (Phase 2)``); those specific assertions get updated when the
bug is fixed, on purpose and in isolation.
"""
import pytest

import plotSPE as P


# --------------------------------------------------------------------------- #
# ROI intervals
# --------------------------------------------------------------------------- #
def test_merge_intervals_overlapping():
    assert P.merge_intervals([(5, 10), (1, 3), (2, 6)]) == [(1, 10)]


def test_merge_intervals_adjacent_not_merged():
    # touching but not overlapping (3 > 2) stays separate
    assert P.merge_intervals([(1, 2), (3, 4)]) == [(1, 2), (3, 4)]


def test_merge_intervals_empty():
    assert P.merge_intervals([]) == []


def test_merge_intervals_mutates_input_in_place():
    # documents the in-place .sort() side effect (to be removed in refactor)
    data = [(5, 6), (1, 2)]
    P.merge_intervals(data)
    assert data == [(1, 2), (5, 6)]


def test_parse_and_merge_intervals():
    assert P.parse_and_merge_intervals(["185 195", "245 263", "190 200"]) == [
        "185 200",
        "245 263",
    ]


def test_parse_and_merge_intervals_empty():
    assert P.parse_and_merge_intervals([]) == []


# --------------------------------------------------------------------------- #
# $ROI: block prepend / trim
# --------------------------------------------------------------------------- #
def test_prepend_roi_list():
    assert P.prepend_roi_list(["1 2", "3 4"]) == ["$ROI:", "2", "1 2", "3 4"]


def test_prepend_roi_list_empty():
    assert P.prepend_roi_list([]) == ["$ROI:", "0"]


def test_trim_roi_list_returns_tail_after_block():
    block = P.prepend_roi_list(["1 2"]) + ["FOOTER-A", "FOOTER-B"]
    assert P.trim_roi_list(block) == ["FOOTER-A", "FOOTER-B"]


def test_trim_roi_list_bad_input_raises():
    with pytest.raises(ValueError):
        P.trim_roi_list(["not-roi", "1", "1 2"])
    with pytest.raises(ValueError):
        P.trim_roi_list([])


def test_find_roi_index():
    assert P.find_roi_index(["a", "$ROI:", "b"]) == 1
    assert P.find_roi_index(["a", "b"]) == -1


# --------------------------------------------------------------------------- #
# process_nested_list  (flatten one level, strip, prefix, join)
# --------------------------------------------------------------------------- #
def test_process_nested_list():
    out = P.process_nested_list(["a", ["b", "c"]], ["1:", "2:", "3:"])
    assert out == "1:a2:b3:c"


def test_process_nested_list_strips_elements():
    assert P.process_nested_list(["  x\n"], [">"]) == ">x"


def test_process_nested_list_length_mismatch_raises():
    with pytest.raises(ValueError):
        P.process_nested_list(["a", "b"], ["only-one"])


# --------------------------------------------------------------------------- #
# gnuplot multi-plot command assembly
# --------------------------------------------------------------------------- #
def test_generate_plots_with_counts_split():
    lines = ["a", "b", "c", "d", "e"]
    assert P.generate_plots_with_counts(lines, [2, 4]) == [
        "plot a, b",
        "plot c, d",
        "plot e",
    ]


def test_generate_plots_with_counts_single_group():
    assert P.generate_plots_with_counts(["a", "b"], [2]) == ["plot a, b"]


# --------------------------------------------------------------------------- #
# spectrum math: efficiency / livetime / offset
# --------------------------------------------------------------------------- #
def test_divide_list_by_efficy_is_not_rounded():
    # NB: unlike the other two dividers, this one does NOT round
    assert P.divide_list_by_efficy([10, 20], 4) == [2.5, 5.0]


def test_divide_list_by_efficy_zero_raises_valueerror():
    with pytest.raises(ValueError):
        P.divide_list_by_efficy([1, 2], 0)


def test_divide_list_by_livetime_rounds_to_4():
    assert P.divide_list_by_livetime(["10", "20"], 8) == [1.25, 2.5]


def test_divide_list_by_livetime_zero_raises_valueerror():
    with pytest.raises(ValueError):
        P.divide_list_by_livetime([1], 0)


def test_divide_nested_lists_by_efficy_rounds_to_4():
    assert P.divide_nested_lists_by_efficy([["10", "20"]], 4) == [[2.5, 5.0]]


def test_divide_nested_lists_by_efficy_zero_raises_valueerror():
    # FIXED (Phase 2): now guards /0 with ValueError like the sibling dividers.
    with pytest.raises(ValueError):
        P.divide_nested_lists_by_efficy([[1]], 0)


def test_add_to_list_elements_integer_offset():
    assert P.add_to_list_elements([1, 2, 3], 5) == [6, 7, 8]


def test_add_to_list_elements_fractional_offset():
    # FIXED (Phase 2): a fractional offset is applied, not truncated to int.
    assert P.add_to_list_elements([1, 2, 3], 2.9) == pytest.approx([3.9, 4.9, 5.9])


def test_add_to_list_elements_integer_offset_stays_int():
    # integer offsets keep integer results (no 6 -> 6.0 in data files)
    assert P.add_to_list_elements([1, 2, 3], 2.0) == [3, 4, 5]


# --------------------------------------------------------------------------- #
# negative-count handling (deterministic automated branch only)
# --------------------------------------------------------------------------- #
def test_check_negatives_clamped_when_not_kept():
    assert P.check_and_handle_negatives([-1, 2, -3], automatisch=True, subzero=False) == [0, 2, 0]


def test_check_negatives_kept_when_subzero_true():
    assert P.check_and_handle_negatives([-1, 2, -3], automatisch=True, subzero=True) == [-1, 2, -3]


def test_check_negatives_no_negatives_unchanged():
    assert P.check_and_handle_negatives([0, 1, 2], automatisch=True) == [0, 1, 2]


def test_subtract_spectra_core_single_file_returns_none():
    # regression: the error branch fell through to the metadata code and
    # died with UnboundLocalError instead of returning None like combine
    import os
    from plotspe.core.spectrum_math import subtract_spectra_core
    mini = os.path.join(os.path.dirname(__file__), "fixtures", "mini.spe")
    assert subtract_spectra_core([mini]) is None
