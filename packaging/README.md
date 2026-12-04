# Packaging plotSPE into a standalone program

Builds plotSPE into **one folder** (onedir: starts fast, nothing is unpacked
at each start) with two programs that share the same libraries (A049):

| Program | What it is |
|---|---|
| `plotSPE` (`plotSPE.exe`) | the window — **no terminal window**; spectra dropped on it with a stored automation method run that batch action |
| `plotspe-cli` (`plotspe-cli.exe`) | the command line with a console, the same as `plotspe` of a pip installation (`plotspe.cli:main`) |

and then into what is handed on (A050):

| System | Result | Self-test at the end of the build |
|---|---|---|
| Linux | `dist/plotSPE-<version>-<arch>.AppImage` — one file | `plotSPE-….AppImage --selftest` |
| Windows | `dist/plotSPE-<version>-windows.zip` — a portable folder `plotSPE/` | `dist\plotSPE\plotspe-cli.exe --selftest` |
| macOS | `dist/plotSPE/` and `dist/plotSPE.app` (built on a Mac) | `dist/plotSPE/plotspe-cli --selftest` |

The version in the file names is `__version__` of `plotspe/__init__.py`.
GitHub Actions builds the AppImage and the zip on demand or for a tag
(see *GitHub Actions* below). Nothing is signed.

gnuplot runs without a console flashing (the `CREATE_NO_WINDOW` flag is set in
`core/gnuplot_backend.py` and `gui_modern/plotting.py`).

## Quick start

From the repo root, in the project venv:

```bash
# Linux / macOS
packaging/build.sh

# Windows
packaging\build.bat
```

Both scripts first build the HTML handbook (`python docs/handbuch/bauen.py`)
when Sphinx is installed (`requirements-docs.txt`) — otherwise they say so and
the program's *Help > Documentation* explains how to build it. Then:

```
pyinstaller --clean --noconfirm packaging/plotspe.spec
```

Output: `dist/plotSPE/` with `plotSPE` and `plotspe-cli` (Windows: `.exe`),
the libraries and data in `dist/plotSPE/_internal/`; on macOS also
`dist/plotSPE.app`. After that `packaging/make_package.py` packs it: the
AppImage (Linux), the zip (Windows). The exit code of the scripts is the
self-test's: `0` when everything is there, `1` when the build failed or the
self-test reports `MISSING` (the package is built anyway — the message says
what to look at).

## The AppImage (Linux)

```bash
chmod +x plotSPE-2.0-x86_64.AppImage
./plotSPE-2.0-x86_64.AppImage                    # the window (files may follow)
./plotSPE-2.0-x86_64.AppImage --cli plot a.spe   # the command line plotspe-cli
./plotSPE-2.0-x86_64.AppImage --selftest
ln -s plotSPE-2.0-x86_64.AppImage plotspe-cli    # a link with this name is the command line
```

- `build.sh` takes `appimagetool` from `APPIMAGETOOL`, from PATH, or
  downloads it once from its official release
  (`github.com/AppImage/appimagetool`, `continuous`) into `build/tools/`.
- Without FUSE (no `/dev/fuse` or no `fusermount`) the AppImage cannot be
  mounted; `build.sh` then sets `APPIMAGE_EXTRACT_AND_RUN=1` (unpacks for
  each run, slower, same result). By hand:
  `./plotSPE-….AppImage --appimage-extract-and-run --selftest`.
- When no AppImage can be made (the AppDir step fails, no download,
  appimagetool fails — a half-written AppImage is removed), the folder
  is packed as `dist/plotSPE-<version>-linux-<arch>.tar.gz` instead, with a
  note; unpack it and start `plotSPE/plotSPE` or `plotSPE/plotspe-cli`.
- An AppImage is read-only: the settings go to `$XDG_CONFIG_HOME/plotSPE`
  (`~/.config/plotSPE`), see *Where the settings go*.
- gnuplot is **not** inside: it comes from the system (`sudo apt install
  gnuplot`), the program says so when it is missing.

## Check the build

```bash
dist/plotSPE/plotspe-cli --selftest          # Windows: dist\plotSPE\plotspe-cli.exe --selftest
dist/plotSPE/plotspe-cli --lang de --selftest
```

One line per point, `OK` or `MISSING`/`FEHLT`, exit code 0 or 1: every module
imports, the NucDB nuclide data (number of nuclides), gnuplot (version), the
text catalogue and Qt's own translations (`qtbase_de.qm`), the quick guides,
LICENSE, the folder of `plotConfig.json` is writable, Qt starts headless
(platform plugin `offscreen`). Takes a few seconds, opens no window.

## Prerequisites

- The project venv with the app's deps (`pip install -r requirements.txt`;
  pandas is not needed). `matplotlib` is optional: with it, the alternative
  plotting engine / PGF-LaTeX export is bundled. The build scripts install
  `pyinstaller` for you.
- **gnuplot 6** available:
  - Linux/macOS: gnuplot must be **on PATH at runtime** (not bundled). If it
    is missing, the window says so once at start (how to install it, the
    matplotlib engine as the way out), `plotspe-cli plot` and *Auto plot* end
    with that message and exit code 1, and the self-test reports it.
  - Windows: bundle it — see below.

## Where the settings go

`plotConfig.json` stays next to the program in a **portable Windows folder**
(writable) or when one is already there; otherwise — the packaged program on
Linux/macOS, an AppImage (read-only), `Program Files` — it goes to the user's
settings folder (`%APPDATA%\plotSPE`, `~/Library/Application Support/plotSPE`,
`$XDG_CONFIG_HOME/plotSPE` or `~/.config/plotSPE`). `PLOTSPE_CONFIG` names
another file. *Help > About* and the self-test show the path
(`plotspe/core/config_location.py`).

## Bundling gnuplot on Windows

The Windows package takes gnuplot along, so it runs without installing
anything. The program looks for `gnuplot/bin/gnuplot.exe` in the bundle
(`sys._MEIPASS`, see `core/gnuplot_backend.py`) before PATH. Before
building, put a `gnuplot/` folder in the **repo root** — the simplest way
is to copy an installed gnuplot (official installer from
gnuplot.sourceforge.net, or `choco install gnuplot`):

```
xcopy /e /i "C:\Program Files\gnuplot" gnuplot
```

```
gnuplot/
  bin/
    gnuplot.exe
    ... (the DLLs / share/ that gnuplot needs)
```

`packaging/plotspe.spec` auto-detects it and bundles it; `build.bat` says
whether it found one. If you skip this, the program still builds but needs
gnuplot on PATH at runtime (the self-test then reports `MISSING`).
gnuplot keeps its own licence (its `Copyright` file travels in the folder).

## GitHub Actions

`.github/workflows/package.yml` builds both packages on GitHub's machines:

- **when:** by hand (*Actions › Package › Run workflow*) and for every pushed
  tag `v*` (e.g. `git tag v2.0 && git push origin v2.0`);
- **Linux** (ubuntu-22.04): gnuplot from the system packages,
  `packaging/build.sh`, then the AppImage's self-test in German as an own step;
- **Windows** (windows-latest): gnuplot via Chocolatey, copied to `gnuplot/`
  and bundled, `packaging\build.bat`, then the unpacked zip's self-test
  **without** the installed gnuplot on PATH (so the bundled one is used);
- the files are attached to the run as **artifacts** (`plotSPE-linux`,
  `plotSPE-windows`); only a **tag** also makes a **draft release** with both
  files, which is published by hand after a look;
- Python 3.12; macOS is not built there.

## Icon (optional)

Put `packaging/icon.ico` (Windows) or `packaging/icon.icns` (macOS) and the
spec uses it. Generate one from `plotspe/gui_modern/assets/app_icon.svg`
(e.g. with ImageMagick / an online SVG→ICO converter).

## What gets bundled

`packaging/plotspe.spec` includes the data files the app loads by
`__file__`-relative path, keeping their package layout so they resolve under
`_MEIPASS`:

- `plotspe/gui_modern/assets/*.svg`
- `docs/user-guide.md` and `docs/user-guide.de.md` (Help > Quick guide, F1;
  a wheel carries them as data files in `<prefix>/share/plotspe/docs/`, A051)
- the HTML handbook `docs/handbuch/_build/html` (Help > Documentation), when
  it is built — the spec prints a note when it is not
- `LICENSE` (GPL-3.0-or-later) and `NOTICE` (third-party notice)
- the NucDB nuclide database (`collect_data_files("nucdb")`, the package data
  `nucdb/data/*.json`, A025; 4454 nuclides — the self-test shows the number)
- Qt's own translations `qtbase_*.qm` at `PySide6/Qt/translations`, where
  PySide6 looks for them in the bundle (OK/Cancel … in German, A040)

and collects the `plotspe` package + the `plotSPE` module. If matplotlib is
installed at build time, its backends and `mpl-data` are bundled so the
PGF/LaTeX export works from the built program.

**tkinter is deliberately excluded** (`excludes=['tkinter', '_tkinter', ...]`):
nothing imports it any more, and bundling both Qt and Tcl in one frozen exe is
exactly what broke on Windows — `init.tcl` not found when the two toolkits met.

## Notes

- Entry points are real scripts (`python -m …` cannot be an entry inside a
  frozen program): `packaging/entry_plotspe.py` (the window, or a headless
  batch action with `.spe` arguments and a stored automation method) and
  `packaging/entry_cli.py` (the command line). `entry_modern.py` is an
  equivalent GUI-only entry.
- Nothing is signed: macOS distribution would need code-signing +
  notarization, Windows may show SmartScreen warnings. The package is a
  convenience for one's own systems.
