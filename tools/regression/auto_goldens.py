"""Capture/verify golden OUTPUT FILES for the non-plotting automation modes
(add, subtract, csv, hdtv, roi-count) from the synthetic fixtures. Broadens the
safety net beyond the .gp plot scripts so the Zone-B closure refactor stays
behavior-verified.

Usage: auto_goldens.py capture   # store goldens under tests/golden/auto/
       auto_goldens.py verify    # re-run and byte-compare against goldens
"""
import os
import sys
import json
import shutil
import difflib
import subprocess

import pathlib
REPO = str(pathlib.Path(__file__).resolve().parents[2])
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)
from tools.regression.goldcmp import (  # noqa: E402
    existing, remove_new_files, runner_env, same_file, snapshot)
RUNNER = os.path.join(HERE, "auto_capture.py")
# the interpreter running this harness (any OS / venv layout)
PY = sys.executable
M1 = "tests/fixtures/mini.spe"
M2 = "tests/fixtures/mini2.spe"
# livetime 50 / realtime 100 (mini: 100/110): another live/real ratio (A020)
M3 = "tests/fixtures/mini3.spe"
# A024: the conversion's own folder: a .chn and a .spe without their
# counterparts (the folder is also an argument of the mixed run)
CONV = "tests/fixtures/convert"
CONV_CHN = CONV + "/conv_a.chn"
CONVERT = "Auto spe/chn convert"
GOLD = "tests/golden/auto"
#: the folders whose new files a run makes (and the harness removes)
WATCH = [".", "tests/fixtures", CONV]

ENTRIES = [
    {"key": "add",    "mode": "Auto add",                     "outputname": "g_add",    "files": [M1, M2], "outputs": ["g_add.spe"]},
    {"key": "sub0",   "mode": "Auto subtract (>= 0)",         "outputname": "g_sub0",   "files": [M1, M2], "outputs": ["g_sub0.spe"]},
    {"key": "subneg", "mode": "Auto subtract (neg. allowed)", "outputname": "g_subneg", "files": [M1, M2], "outputs": ["g_subneg.spe"]},
    # csv/xlsx now land next to the source .spe (like HDTV), so the expected
    # outputs carry the tests/fixtures/ path; the file CONTENT is unchanged.
    {"key": "csv",    "mode": "Auto spe-to-csv",              "outputname": "g_csv",    "files": [M1, M2], "outputs": ["tests/fixtures/mini.csv", "tests/fixtures/mini2.csv"]},
    {"key": "hdtv",   "mode": "Auto to HDTV",                 "outputname": "g_hdtv",   "files": [M1],     "outputs": ["tests/fixtures/mini.spe-hdtv.spc", "tests/fixtures/mini.spe-hdtv.spc_cal", "tests/fixtures/mini.spe-hdtv.cal"]},
    {"key": "roi",    "mode": "Auto ROI count",               "outputname": "g_roi",    "files": [M1, M2], "outputs": ["g_roi.txt"]},
    # variants exercising efficiency != 1 and livetime division
    {"key": "csv_eff",    "mode": "Auto spe-to-csv", "outputname": "g_csv_eff",    "files": [M1],     "outputs": ["tests/fixtures/mini.csv"], "over": {"eff_var": "2", "divliv_var": True}},
    {"key": "roi_eff",    "mode": "Auto ROI count",  "outputname": "g_roi_eff",    "files": [M1, M2], "outputs": ["g_roi_eff.txt"], "over": {"eff_var": "2", "divliv_var": True}},
    # A020 Punkt 5: energy-aligned Add/Subtract (mini2 has 2 keV/channel,
    # mini 1 keV/channel), Subtract of spectra with different live/real
    # ratios (normalised to the shortest LIVEtime; half-to-even rounding,
    # -1.5 -> -2, 2.5 -> 2), ROI count divided by unequal livetimes (eff 1)
    {"key": "add_aligned", "mode": "Auto add (energy-aligned)", "outputname": "g_add_al", "files": [M1, M2], "outputs": ["g_add_al.spe"]},
    {"key": "sub_aligned", "mode": "Auto subtract (energy-aligned, neg. allowed)", "outputname": "g_sub_al", "files": [M1, M2], "outputs": ["g_sub_al.spe"]},
    {"key": "sub_ratio",   "mode": "Auto subtract (neg. allowed)", "outputname": "g_sub_ratio", "files": [M1, M3], "outputs": ["g_sub_ratio.spe"]},
    {"key": "roi_lt",      "mode": "Auto ROI count", "outputname": "g_roi_lt",    "files": [M1, M3], "outputs": ["g_roi_lt.txt"], "over": {"divliv_var": True}},
    # A022: .spe -> .chn next to each .spe (binary; mini.chn exists already,
    # so mini2/mini3). Checked by hand against the format description.
    # A024: run by the one conversion mode now (captured with "Auto
    # spe-to-chn"/"Auto chn-to-spe" before the switch, byte-identical since)
    {"key": "spe2chn",     "mode": CONVERT, "outputname": "g_spe2chn",  "files": [M2, M3], "outputs": ["tests/fixtures/mini2.chn", "tests/fixtures/mini3.chn"]},
    # .chn -> .spe (a .chn without a .spe beside it, in its own folder)
    {"key": "chn2spe",     "mode": CONVERT, "outputname": "g_chn2spe",  "files": [CONV_CHN], "outputs": ["tests/fixtures/convert/conv_a.spe"]},
    # A024: a mixed run — a loose .spe and a folder with a .chn and a .spe:
    # every file into the other format
    # A031: "Auto rebin" — a .spe other programs read; content checked in
    # tests/test_automation_a031.py (sums of 3 channels, centre energies)
    {"key": "rebin3", "mode": "Auto rebin", "outputname": "g_rebin3", "files": [M1], "outputs": ["tests/fixtures/mini_rebin3.spe"], "over": {"rebin_factor": "3"}},
    {"key": "convert_mixed", "mode": CONVERT, "outputname": "g_conv_mixed", "files": [M3, CONV], "outputs": ["tests/fixtures/mini3.chn", "tests/fixtures/convert/conv_a.spe", "tests/fixtures/convert/conv_b.chn"]},
]
# outputs compared byte for byte on every platform (no line ends to fold)
BINARY_EXTENSIONS = (".chn",)


def _same(out, dest):
    if out.lower().endswith(BINARY_EXTENSIONS):
        with open(out, "rb") as fa, open(dest, "rb") as fb:
            return fa.read() == fb.read()
    return same_file(out, dest)  # line-end neutral on Windows only


def _show_diff(out, dest):
    if out.lower().endswith(BINARY_EXTENSIONS):
        with open(out, "rb") as fa, open(dest, "rb") as fb:
            a, b = fb.read(), fa.read()
        at = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
        print("    sizes golden %d / current %d, differing bytes at %s"
              % (len(a), len(b), at[:20]))
        return
    a = open(dest, encoding="utf-8").read().splitlines()
    b = open(out, encoding="utf-8").read().splitlines()
    for l in difflib.unified_diff(a, b, "golden", "current", lineterm=""):
        print("   ", l)


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "verify"
    os.chdir(REPO)
    # Never delete what this run did not create: refuse to start over
    # leftovers (an aborted run, or the user's own files with these names).
    stale = existing(sorted({o for e in ENTRIES for o in e["outputs"]}))
    if stale:
        print("STALE outputs would change the generated names; remove them "
              "first (the harness deletes only its own outputs):")
        for p in stale:
            print("   ", p)
        sys.exit(1)
    env, cfg_dir = runner_env()  # the real plotConfig.json stays untouched
    before = snapshot(WATCH)
    fails = []
    for e in ENTRIES:
        subprocess.run([PY, RUNNER, e["mode"], e["outputname"], json.dumps(e.get("over", {})), *e["files"]],
                       capture_output=True, text=True, env=env)
        for out in e["outputs"]:
            dest = os.path.join(GOLD, e["key"], os.path.basename(out))
            if action == "capture":
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                if os.path.exists(out):
                    shutil.copyfile(out, dest)
                    print(f"saved  {dest}")
                else:
                    print(f"MISSING output {out}")
                    fails.append(e["key"])
            else:
                if not os.path.exists(out):
                    print(f"MISSING {out}")
                    fails.append(e["key"])
                elif not os.path.exists(dest):
                    # a new entry not captured yet: report, do not crash
                    # (a crash would leave the run's outputs behind)
                    print(f"NO GOLDEN {dest}")
                    fails.append(e["key"])
                elif _same(out, dest):
                    print(f"OK   {out}")
                else:
                    print(f"DIFF {out}")
                    _show_diff(out, dest)
                    fails.append(e["key"])
        remove_new_files(before)  # only what this run created
    shutil.rmtree(cfg_dir, ignore_errors=True)
    print(f"\n=== auto {action}: fails={fails} ===")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
