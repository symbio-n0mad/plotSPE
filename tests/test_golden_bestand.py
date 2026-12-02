"""A029: the golden inventory after the clean-up.

Kept byte-exact (other programs read them or they carry numbers):
``auto`` (Add/Subtract .spe, csv, HDTV, ROI reports, .chn), ``batch_eval``,
``parse_file``, ``gp_data`` (the plotted numbers). Added by A028:
``mpl_gnuplot_style`` — the matplotlib output of before A028 (PGF byte-,
PNG pixel-exact, with the matplotlib/FreeType versions in ``meta.json``),
which the "gnuplot" style must keep (``tests/test_mpl_styles.py``). Removed: ``gp`` (gnuplot
script texts) and ``send`` (interactive command streams) — checked by
content in ``tests/test_gp_script_content.py``. This test notices a kept
golden that went missing with the clean-up, and a removed group coming back
unchecked."""
import json
import os

from tests.test_gp_script_content import MATRIX
from tools.regression import auto_goldens as ag

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN = os.path.join(REPO, "tests", "golden")


#: the reference cases of tests/golden/mpl_gnuplot_style (A028)
MPL_STYLE_CASES = ["impulses_style_settings", "single_roi_grid",
                   "steps_y2_log", "x2_multiple_steps"]


def _files(*teile):
    d = os.path.join(GOLDEN, *teile)
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


def test_kept_groups_are_complete():
    for e in ag.ENTRIES:
        for out in e["outputs"]:
            p = os.path.join(GOLDEN, "auto", e["key"], os.path.basename(out))
            assert os.path.isfile(p) and os.path.getsize(p) > 0, p
    assert _files("batch_eval") == ["peaks.txt", "peaks.xlsx.json",
                                    "rois.txt", "rois.xlsx.json"]
    assert _files("parse_file") == ["mini.json"]
    assert _files("gp_data") == sorted(name + ".csv" for name, _, _ in MATRIX)
    assert _files("mpl_gnuplot_style") == sorted(
        ["meta.json"] + [c + ext for c in MPL_STYLE_CASES
                         for ext in (".pgf", ".png")])
    for name in _files("mpl_gnuplot_style"):
        p = os.path.join(GOLDEN, "mpl_gnuplot_style", name)
        assert os.path.getsize(p) > 0, p
    with open(os.path.join(GOLDEN, "mpl_gnuplot_style", "meta.json"),
              encoding="utf-8") as f:
        meta = json.load(f)
    assert meta.get("matplotlib") and meta.get("freetype"), meta


def test_only_the_known_groups_exist():
    assert sorted(os.listdir(GOLDEN)) == ["auto", "batch_eval", "gp_data",
                                          "mpl_gnuplot_style", "parse_file"]
