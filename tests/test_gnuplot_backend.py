"""Characterization test for the gnuplot backend's pure helper `m_str`
(column-transpose -> whitespace-delimited string). `m_str` ignores `self`, so we
call it unbound to avoid launching a real gnuplot process.
"""
from plotspe.core.gnuplot_backend import gp


def test_m_str_transposes_columns():
    assert gp.m_str(None, [[1, 2, 3], [4, 5, 6]]) == "1 4 \n2 5 \n3 6 \n"


def test_m_str_single_column():
    assert gp.m_str(None, [[1, 2]]) == "1 \n2 \n"


def test_m_str_custom_delimiter():
    assert gp.m_str(None, [[1, 2]], delimiter=",") == "1,\n2,\n"
