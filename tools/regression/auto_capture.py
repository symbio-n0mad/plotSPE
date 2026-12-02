"""Run one automation mode of plotSPE.py headlessly and report which output
files it creates (in repo root and tests/fixtures). Used to (a) discover output
naming and (b) capture golden outputs for the non-plotting features so Zone-B
refactoring stays behavior-verified.

Usage: auto_capture.py <mode> <outputname> <cfg2_overrides_json> <file.spe> [...]
"""
import sys
import os
import glob
import json

import pathlib
REPO = str(pathlib.Path(__file__).resolve().parents[2])
os.chdir(REPO)
sys.path.insert(0, REPO)
# Never touch the real plotConfig.json: the harnesses pass PLOTSPE_CONFIG; a
# hand-started runner gets a throw-away config. Must precede `import plotSPE`.
if not os.environ.get("PLOTSPE_CONFIG"):
    import tempfile
    os.environ["PLOTSPE_CONFIG"] = os.path.join(tempfile.mkdtemp(prefix="plotspe_cfg_"), "plotConfig.json")
import plotSPE as P  # noqa: E402

mode = sys.argv[1]
outputname = sys.argv[2]
overrides = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
files = sys.argv[4:]

_PALETTE = ["#0000ff", "#00aa00", "#ff8800", "#aa00aa", "#008888"]
cfg1 = [dict(d) for d in P.DEFAULT_CONFIG]
for i, d in enumerate(cfg1):
    d["button_color"] = _PALETTE[i % len(_PALETTE)]
cfg2 = [dict(P.EXTRA_CONFIG[0])]
cfg2[0].update({
    "automation_var": mode,
    "outputname": outputname,
    "displayroi": True,
    "roicolor": "#ff0000",
    "eff_var": "1",
    "file_count": "5",
})
cfg2[0].update(overrides)
P.save_config(cfg1, cfg2)

WATCH = [".", "tests/fixtures", "tests/fixtures/convert"]
before = {d: set(os.listdir(d)) for d in WATCH}

sys.argv = ["plotSPE.py"] + files
try:
    P.main()
except SystemExit:
    pass

for d in WATCH:
    new = sorted(set(os.listdir(d)) - before[d])
    for n in new:
        print(f"NEW  {os.path.join(d, n)}")
