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
- gnuplot is **not** inside unless you bundle it (see *Bundling gnuplot*):
  it comes from the system (`sudo apt install gnuplot`); the program says so
  when it is missing.

## Check the build

```bash
dist/plotSPE/plotspe-cli --selftest          # Windows: dist\plotSPE\plotspe-cli.exe --selftest
dist/plotSPE/plotspe-cli --lang de --selftest
```

One line per point, `OK` or `MISSING`/`FEHLT`, exit code 0 or 1 (what is
optional and not there is a `NOTE`/`HINWEIS` and does not count): every module
imports, the NucDB nuclide data (number of nuclides), gnuplot (version;
optional while matplotlib can plot), the
text catalogue and Qt's own translations (`qtbase_de.qm`), the quick guides,
LICENSE (in the built program also `licenses/README.txt`, see *Licences in
the package*), the folder of `plotConfig.json` is writable, Qt starts headless
(platform plugin `offscreen`). Takes a few seconds, opens no window.

## Prerequisites

- The project venv with the app's deps (`pip install -r requirements.txt`;
  pandas is not needed). `matplotlib` is optional: with it, the alternative
  plotting engine / PGF-LaTeX export is bundled. The build scripts install
  `pyinstaller` for you.
- **gnuplot** is optional (A056): the packages carry none unless you bundle
  it (see below). At runtime the program takes a bundled gnuplot first, then
  gnuplot 6 on PATH. Without it there is no live preview, and the matplotlib
  engine draws *Show plot*, *Save plot...* and *Auto plot* — so build with
  `matplotlib` installed. The window says so once at start (how to install
  it, the matplotlib engine as the way out), `plotspe-cli plot` and *Auto
  plot* with the gnuplot engine end with that message and exit code 1, and
  the self-test notes it (`NOTE`, exit code 0 when matplotlib is there).

## Where the settings go

`plotConfig.json` stays next to the program in a **portable Windows folder**
(writable) or when one is already there; otherwise — the packaged program on
Linux/macOS, an AppImage (read-only), `Program Files` — it goes to the user's
settings folder (`%APPDATA%\plotSPE`, `~/Library/Application Support/plotSPE`,
`$XDG_CONFIG_HOME/plotSPE` or `~/.config/plotSPE`). `PLOTSPE_CONFIG` names
another file. *Help > About* and the self-test show the path
(`plotspe/core/config_location.py`).

## Bundling gnuplot (optional, Windows and Linux)

The packages do **not** include gnuplot (A056): the matplotlib engine plots
without it, and an installed gnuplot (on PATH) is used when there is one.
Whoever wants gnuplot inside the package — for the live preview on a machine
without gnuplot — puts a `gnuplot/` folder with the program into the **repo
root** before building; `packaging/plotspe.spec` then takes it along to
`gnuplot/` in the package, where the program looks first (`sys._MEIPASS`,
`bundled_gnuplot` in `core/gnuplot_backend.py`), before PATH. Both build
scripts say at the start and at the end whether gnuplot is bundled
(`python packaging/collect_licenses.py --gnuplot`); without the folder the
package is built without gnuplot, the self-test then shows a `NOTE`.

**Windows** — copy an installed gnuplot (official installer from
gnuplot.sourceforge.net, or `choco install gnuplot`) with its DLLs:

```
xcopy /e /i "C:\Program Files\gnuplot" gnuplot
```

```
gnuplot/
  bin/
    gnuplot.exe
    ... (the DLLs / share/ that gnuplot needs)
```

**Linux** — copy the program of the installed gnuplot and the copyright
file of its package:

```bash
mkdir -p gnuplot/bin
cp "$(command -v gnuplot)" gnuplot/bin/
cp /usr/share/doc/gnuplot-qt/copyright gnuplot/      # Debian/Ubuntu; or gnuplot-nox, gnuplot-x11
```

PyInstaller takes the libraries the program links (cairo, Pango, Lua, libgd
and, for gnuplot-qt, Qt 5 and wxWidgets) along into the package like those of
plotSPE; `collect_licenses.py` assigns each to its system package with its
copyright file, as for every library of the build system (see *Licences in the
package*). The packaged program starts gnuplot with the libraries of the
package (the bootloader's `LD_LIBRARY_PATH`); what every Linux system has
(the C runtime, X11 …) comes from the system. gnuplot-nox links the fewest
libraries; gnuplot-qt makes the AppImage about 40 MB larger. Its data files
(`/usr/share/gnuplot`: help, PostScript prologues) do not go along; the cairo
terminals of the preview and the PDF/PNG plots do not use them.

**macOS** — the same layout (`gnuplot/bin/gnuplot`) is found; not tried on a
Mac.

gnuplot keeps its own licence: its copyright notice goes to
`licenses/gnuplot/` and into `NOTICE`, the licence files of the folder stay
in it (see *Licences in the package*).

## GitHub Actions

`.github/workflows/package.yml` builds both packages on GitHub's machines:

- **when:** by hand (*Actions › Package › Run workflow*) and for every pushed
  tag `v*` (e.g. `git tag v2.0 && git push origin v2.0`);
- **Linux** (ubuntu-22.04): an installed gnuplot (system packages) for the
  self-test, none bundled,
  `packaging/build.sh`, then the AppImage's self-test in German as an own step;
- **Windows** (windows-latest): no gnuplot, `packaging\build.bat`, then the
  unpacked zip's self-test **without** gnuplot on PATH (a `NOTE`, no failure);
- the files are attached to the run as **artifacts** (`plotSPE-linux`,
  `plotSPE-windows`); only a **tag** also makes a **draft release** with both
  files, which is published by hand after a look;
- Python 3.12; macOS is not built there.

## Licences in the package

Every package carries, beside `LICENSE` and `NOTICE`, a folder `licenses/`
with the licence texts of everything it bundles, so that whoever passes it on
meets their licences without further work. `packaging/collect_licenses.py`
(standard library only) collects them for each build into
`build/package-licenses/`, which the spec empties first, after PyInstaller's
analysis (then it is known what the package holds):

- the distributions the package bundles — PySide6 (with shiboken6 and the
  Essentials/Addons wheels), numpy, openpyxl, nucdb, matplotlib when it is
  installed — and, recursively, what they require on this system
  (`Requires-Dist`, environment markers evaluated, extras never taken,
  distributions that are not installed skipped); of `pyinstaller` (its
  bootloader) and, with the built handbook, of `sphinx`, `alabaster`,
  `pygments` and `sphinx-mathjax-offline` only their own licence, since only
  their files land in the package; and any other distribution a file of the
  package comes from (an optional import), with its own licence only;
- per distribution its licence files: the `License-File` entries of its
  metadata (`*.dist-info/licenses/`), otherwise the `LICENSE*`, `LICENCE*`,
  `COPYING*`, `NOTICE*` files of its `*.dist-info`, otherwise a licence
  text in its metadata; to `licenses/<name>-<version>/`;
- texts the wheels do not ship: LGPL-3.0 for Qt for Python
  (`packaging/licenses/LGPL-3.0.txt`), Apache-2.0 for MathJax
  (`packaging/licenses/Apache-2.0.txt`); the licence of Python itself
  (`LICENSE.txt` of the building interpreter; a warning when it is not found);
- with a bundled `gnuplot/` folder: gnuplot's copyright notice
  `packaging/licenses/gnuplot-Copyright.txt` (the file `Copyright` of the
  gnuplot source tree, unchanged) to `licenses/gnuplot/`; the licence files
  inside the folder (`Copyright`, `COPYING*`, `license*`, `*LICENSE*`) stay
  where they are and are listed — a warning in the build log when it has
  none. Without the folder there is no gnuplot entry;
- Qt's third-party components (FreeType, HarfBuzz, libpng, PCRE2, zlib …,
  and ICU of the Linux wheels) with their copyright lines and licence texts:
  `packaging/licenses/qt-third-party.txt`, to the folder of
  PySide6_Essentials. It is written word for word from the files
  `qt_attribution.json` of the official Qt source archives (qtbase, qtsvg,
  qtimageformats, qtwayland) by
  `python packaging/qt_third_party.py --download <folder> --icu <version>`;
  run that again when the PySide6 pin changes (a test compares the
  versions; the ICU version is that of `libicuuc.so.NN` in the wheel);
- every library the package bundles that belongs to no distribution: the
  libraries of Python itself go with Python's licence; on Windows the
  Microsoft C++ runtime is a group of its own; on Linux the package the
  library comes from is asked of `dpkg` (otherwise `rpm`), on macOS of
  Homebrew, and its copyright/licence files go to
  `licenses/system/<package>-<version>/`, with package, version,
  distribution and source package in README.txt (NOTICE says where their
  sources are). **A library that none of these takes stops the build.**

Before that the spec leaves out what the program does not use
(`collect_licenses.trim`, listed as `NOTE: left out …` in the build log):
the Qt plugins for the GTK 3 theme (it brought GTK, cairo, Pango, ATK …;
Qt then uses its own GNOME theme), PDF images (Qt PDF) and the on-screen
keyboard (Qt Quick/QML); on Linux the libraries of the AppImage exclude
list, which every system has (C/C++ runtime, X11, fontconfig, FreeType,
zlib …); and every library then needed only by what was left out. The
modules `readline`, `yaml`, `charset_normalizer`, `jinja2`, `markupsafe` and
`certifi` are excluded: optional imports the program never reaches.

`licenses/README.txt` lists per component name, version, licence (the
`License-Expression` of its metadata, otherwise `License`, otherwise its
classifiers) and the files. **A bundled distribution with neither a licence
file nor a licence named in its metadata stops the build** with its name, as
does a library without a licence:
better no package than an incomplete one handed on by accident. One that
names its licence but ships no file is a warning and a note in README.txt.
README.txt also names, per component, its libraries and programs in the
program folder (`Libraries:`). After PyInstaller the build scripts run
`python packaging/collect_licenses.py --check dist/plotSPE`: every program
and library in the folder must be named there, and no symbolic link may
point at nothing (such as one to a library left out), otherwise the build
fails.
The self-test of a built program checks that `licenses/README.txt` is
there.

**Passing a package on:** pass `LICENSE`, `NOTICE` and `licenses/` on with
it, unchanged — they are inside the AppImage, the zip and the app anyway.
`NOTICE` also says where the source code of the LGPL parts (Qt, Qt for
Python, the system libraries of the Linux package) is to be had.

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
- `licenses/`: the licence texts of all bundled third-party software with the
  overview `licenses/README.txt` (see *Licences in the package*)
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
