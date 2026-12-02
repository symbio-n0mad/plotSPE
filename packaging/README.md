# Packaging plotSPE (modern GUI) into a standalone executable

Builds the modern PySide6 GUI into one windowed executable — **no terminal
window**, and gnuplot runs without a console flashing (the
`CREATE_NO_WINDOW` flag is already set in `core/gnuplot_backend.py` and
`gui_modern/plotting.py`).

## Quick start

From the repo root, in the project venv:

```bash
# Linux / macOS
packaging/build.sh

# Windows
packaging\build.bat
```

Output in `dist/`: `plotSPE` (Linux), `plotSPE.app` (macOS), `plotSPE.exe`
(Windows). Under the hood both scripts run:

```
pyinstaller --clean --noconfirm packaging/plotspe.spec
```

## Prerequisites

- The project venv with the app's deps (`numpy openpyxl PySide6==6.11.1`;
  pandas is no longer needed). Install `matplotlib` too if you want the alternative
  plotting engine / PGF-LaTeX export bundled (optional; the app runs on gnuplot
  without it). The build scripts install `pyinstaller` for you.
- **gnuplot 6** available:
  - Linux/macOS: gnuplot must be **on PATH at runtime** (not bundled).
  - Windows: bundle it — see below.

## Bundling gnuplot on Windows

The app looks for `gnuplot/bin/gnuplot.exe` next to the frozen exe
(`sys._MEIPASS`, see `core/gnuplot_backend.py`). Before building, drop a
`gnuplot/` folder in the **repo root**:

```
gnuplot/
  bin/
    gnuplot.exe
    ... (the DLLs / share/ that gnuplot needs)
```

`packaging/plotspe.spec` auto-detects it and bundles it. If you skip this,
the exe still builds but needs gnuplot on PATH at runtime.

## Icon (optional)

Put `packaging/icon.ico` (Windows) or `packaging/icon.icns` (macOS) and the
spec uses it. Generate one from `plotspe/gui_modern/assets/app_icon.svg`
(e.g. with ImageMagick / an online SVG→ICO converter).

## What gets bundled

`packaging/plotspe.spec` includes the data files the app loads by
`__file__`-relative path, keeping their package layout so they resolve under
`_MEIPASS`:

- `plotspe/gui_modern/assets/*.svg`
- `docs/user-guide.md` (Help > Documentation, F1)
- `LICENSE` (GPL-3.0-or-later) and `NOTICE` (third-party notice), next to the program
- the NucDB nuclide database (`collect_data_files("nucdb")`, the package data
  `nucdb/data/*.json`, A025). Check in the built program: `NucDB().location`
  ends in `…/nucdb/data` and `len(NucDB().nuclides())` is 4454.

and collects the `plotspe` package + the `plotSPE` module (the modern GUI
imports it for `save_output_file`; it no longer uses tkinter). If
matplotlib is installed at build time, its backends and `mpl-data` are bundled
so the PGF/LaTeX export works from the frozen exe.

**tkinter is deliberately excluded** (`excludes=['tkinter', '_tkinter', ...]`):
nothing imports it any more, and bundling both Qt and Tcl in one frozen exe is
exactly what broke on Windows — `init.tcl` not found when the two toolkits met.

## Notes

- Entry point is `packaging/entry_plotspe.py` (a real script; `python -m
  plotspe.gui_modern` cannot be an entry inside a frozen exe). It launches the
  modern GUI, or runs a headless batch action when started with `.spe` arguments
  and a stored automation method. (`entry_modern.py` is an equivalent GUI-only
  entry.)
- macOS distribution additionally needs code-signing + notarization (Apple);
  Windows may need code-signing to avoid SmartScreen warnings. Both are
  external steps beyond this scaffold.
