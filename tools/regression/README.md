# Regression harness

Since A029 only the outputs that **other programs read or that carry numbers**
are frozen byte for byte. The harness here drives the **current**
`plotSPE.py` headlessly (via its automation modes) and byte-compares the
output against committed golden references generated from the synthetic
fixtures in `tests/fixtures/`.
On Windows the comparison ignores CRLF vs LF (the program writes text files
with platform line ends); on macOS/Linux it is byte-exact — see `goldcmp.py`.
The harness removes only the files its own run created. If an output with
an expected name already exists (an aborted run, or a file of yours), it
stops with `STALE …` instead of deleting it — remove it and run again.

Run from the repo root with the project venv's Python (the runner gets the
same interpreter and a throw-away `PLOTSPE_CONFIG`, so the real
`plotConfig.json` is never touched):

```bash
# non-plotting features: add, subtract (>=0 / neg), spe->csv, HDTV, ROI count;
# energy-aligned add/subtract, subtract with another live/real ratio
# (fixture mini3.spe), ROI count / livetime (eff 1), "Auto spe-to-chn"
# (binary .chn, compared byte-exact everywhere)
python tools/regression/auto_goldens.py verify
```

Re-capture (only when the new output is **correct** — one sentence per golden
group in the build report):

```bash
python tools/regression/auto_goldens.py capture
```

The gnuplot plot path is no longer frozen as text: the former `.gp` and
interactive "send" goldens were replaced by content checks in
`tests/test_gp_script_content.py` (every spectrum plotted without gaps, ROI
pieces, calibration, terminal and output file, axes; the script runs in
gnuplot; interactive = export). Its data files stay byte-exact in
`tests/golden/gp_data/` (re-capture:
`PLOTSPE_CAPTURE_GOLDEN=1 python -m pytest tests/test_gp_script_content.py -k data_file`).