# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for plotSPE (Windows / Linux / macOS).

Build from the repo root:  pyinstaller --clean --noconfirm packaging/plotspe.spec
(or use packaging/build.sh / build.bat, which build the HTML handbook first).
Output lands in dist/plotSPE/ (macOS: dist/plotSPE.app).

What it does:
- one folder (onedir: starts fast, nothing is unpacked at each start) with
  two programs sharing the same libraries (A049):
  plotSPE - the window (windowed, no terminal window; with spectra and a
  stored automation method it runs that batch action), and
  plotspe-cli - the command line with a console (``plotspe.cli:main``, the
  same as ``plotspe`` of a pip installation); ``plotspe-cli --selftest``
  checks the built program.
- bundles the data files the app loads by ``__file__``-relative path
  (gui_modern/assets/*, docs/user-guide.md and user-guide.de.md for Help >
  Quick guide, the built handbook for Help > Documentation when it exists,
  LICENSE and NOTICE),
  keeping their layout so they resolve under PyInstaller's _MEIPASS.
- bundles the NucDB nuclide database, the package data ``nucdb/data/*.json``
  (A025, NUCDB-INTEGRATION 1.2) — in the built program ``NucDB().location``
  is ``…/nucdb/data`` with 4454 nuclides.
- on Windows, if a ``gnuplot/`` folder (with bin/gnuplot.exe) exists at the repo
  root at build time, it is bundled at gnuplot/ so the app finds it via
  ``sys._MEIPASS`` (see core/gnuplot_backend.py). On Linux/macOS gnuplot is used
  from PATH at runtime, so nothing is bundled.
- Qt's own translations (qtbase_*.qm: OK, Cancel ... in German, A040) at the
  place PySide6 looks for them in the bundle.
- an optional icon: packaging/icon.ico (Windows) or icon.icns (macOS).
"""

import glob
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = os.path.dirname(SPECPATH)                       # repo root (spec is in packaging/)

datas = [
    (os.path.join(ROOT, 'plotspe', 'gui_modern', 'assets'),
     os.path.join('plotspe', 'gui_modern', 'assets')),
    # Help > Quick guide (F1) reads them relative to the package (A032;
    # the German one A041/A042)
    (os.path.join(ROOT, 'docs', 'user-guide.md'), 'docs'),
    (os.path.join(ROOT, 'docs', 'user-guide.de.md'), 'docs'),
    # the GPL asks for the licence to travel with the program (A043)
    (os.path.join(ROOT, 'LICENSE'), '.'),
    (os.path.join(ROOT, 'NOTICE'), '.'),
]

# Help > Documentation (A042) opens the HTML handbook at the same place as in
# the source tree (app.handbook_index_path) - taken along when it is built
# (python docs/handbuch/bauen.py); otherwise the entry says how to build it
_handbook = os.path.join(ROOT, 'docs', 'handbuch', '_build', 'html')
if os.path.isdir(_handbook):
    datas.append((_handbook, os.path.join('docs', 'handbuch', '_build', 'html')))
else:
    print('NOTE: the HTML handbook is not built - Help > Documentation of this '
          'build will say how to build it. Build it first with: '
          'python docs/handbuch/bauen.py (needs requirements-docs.txt)')

# Qt's own texts (OK, Cancel, Yes, No ...) in the window's language (A040):
# qtbase_<language>.qm, taken along explicitly to where PySide6 looks for them
# in the bundle (QLibraryInfo TranslationsPath = PySide6/Qt/translations)
try:
    from PySide6.QtCore import QLibraryInfo
    _qt_translations = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    for _qm in sorted(glob.glob(os.path.join(_qt_translations, 'qtbase_*.qm'))):
        datas.append((_qm, os.path.join('PySide6', 'Qt', 'translations')))
except ImportError:
    pass

# the nuclide data come from the nucdb package (A025): its database is package
# data, which PyInstaller only takes along when told
datas += collect_data_files('nucdb')

# bundle a local gnuplot/ folder if present (mainly for the Windows build)
_gnuplot = os.path.join(ROOT, 'gnuplot')
if os.path.isdir(_gnuplot):
    datas.append((_gnuplot, 'gnuplot'))

# our package + the plotSPE module the modern GUI imports (save_output_file,
# config load/save) and the headless automation dispatch.
hiddenimports = collect_submodules('plotspe') + ['plotSPE']

# matplotlib is the alternative plotting engine (PGF/LaTeX export). It is
# imported lazily inside plotspe.core.mpl_backend, so name its backends
# explicitly for PyInstaller's static analysis; the matplotlib hook bundles the
# mpl-data files. If matplotlib is not installed at build time we simply skip it
# — the app still runs on gnuplot, and the engine reports itself unavailable.
try:
    import matplotlib  # noqa: F401
    hiddenimports += [
        'matplotlib',
        'matplotlib.backends.backend_agg',
        'matplotlib.backends.backend_pdf',
        'matplotlib.backends.backend_pgf',
        'matplotlib.backends.backend_qtagg',
    ]
except ImportError:
    pass

# pick an icon if the platform's format is provided
_icon = None
for _name in (('icon.icns',) if sys.platform == 'darwin' else ('icon.ico',)):
    _cand = os.path.join(ROOT, 'packaging', _name)
    if os.path.isfile(_cand):
        _icon = _cand

_analysis = dict(
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # tkinter is deliberately EXCLUDED: nothing imports it any more, and bundling
    # both Qt and Tcl in one frozen exe is exactly what broke on Windows
    # (init.tcl not found when switching toolkits). Excluding it also shrinks the
    # build.
    # pandas is EXCLUDED as well (A007): the xlsx export writes its workbook
    # with openpyxl directly. Only the unused legacy helper
    # core.export.csv_to_xlsx still imports pandas inside the function, which
    # PyInstaller's analysis would otherwise follow and bundle.
    excludes=['tkinter', '_tkinter', 'Tkinter', 'FixTk', 'tcl', 'tk', 'pandas'],
    noarchive=False,
)

# entry_plotspe.py launches the modern PySide6 GUI (the only GUI), or runs a
# headless batch action when started with .spe args + a stored automation
# method. The classic tkinter GUI was removed.
a = Analysis([os.path.join(ROOT, 'packaging', 'entry_plotspe.py')], **_analysis)
# entry_cli.py: the command line plotspe-cli (A049)
c = Analysis([os.path.join(ROOT, 'packaging', 'entry_cli.py')], **_analysis)

exe = EXE(
    PYZ(a.pure),
    a.scripts,
    [],
    exclude_binaries=True,  # onedir: the libraries go into COLLECT
    name='plotSPE',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # windowed: no terminal window
    disable_windowed_traceback=False,
    icon=_icon,
)

exe_cli = EXE(
    PYZ(c.pure),
    c.scripts,
    [],
    exclude_binaries=True,
    name='plotspe-cli',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,           # the command line: its output in the terminal
    icon=_icon,
)

# one folder dist/plotSPE/ with both programs; what both need is there once
coll = COLLECT(
    exe, a.binaries, a.datas,
    exe_cli, c.binaries, c.datas,
    strip=False,
    upx=True,
    name='plotSPE',
)

# macOS: also wrap it as a .app bundle
if sys.platform == 'darwin':
    app = BUNDLE(
        coll,
        name='plotSPE.app',
        icon=_icon,
        bundle_identifier='de.plotspe.modern',
    )
