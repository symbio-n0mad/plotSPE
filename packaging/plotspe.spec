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
- licenses/ beside LICENSE and NOTICE (A054): the licence texts of everything
  the package bundles, collected by packaging/collect_licenses.py into
  build/package-licenses/ for each build, with the overview
  licenses/README.txt. A bundled distribution without any licence stops the
  build. After the analysis (A055) the libraries the program does not need
  are left out (collect_licenses.trim: the Qt plugins for GTK 3, PDF images
  and the on-screen keyboard, on Linux what every system has, with the
  links to them in the top folder), and every
  library left is assigned to its component: a Python distribution, Python,
  a named group or the system package it comes from, whose copyright file
  goes to licenses/system/. A library without one stops the build.
- bundles the NucDB nuclide database, the package data ``nucdb/data/*.json``
  (A025, NUCDB-INTEGRATION 1.2) — in the built program ``NucDB().location``
  is ``…/nucdb/data`` with 4454 nuclides.
- gnuplot only when whoever builds asks for it (A056): a ``gnuplot/`` folder in
  the repo root with the program (bin/gnuplot.exe on Windows, bin/gnuplot on
  Linux/macOS) is bundled at gnuplot/, where the program looks first
  (``sys._MEIPASS``, core/gnuplot_backend.py); without it the package
  carries no gnuplot and the program uses an installed one.
- Qt's own translations (qtbase_*.qm: OK, Cancel ... in German, A040) at the
  place PySide6 looks for them in the bundle.
- an optional icon: packaging/icon.ico (Windows) or icon.icns (macOS).
"""

import glob
import importlib.util
import os
import platform
import shutil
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

# the licence texts of everything bundled (A054): licenses/ beside LICENSE and
# NOTICE, collected fresh for each build (packaging/collect_licenses.py)
_cl_spec = importlib.util.spec_from_file_location(
    'collect_licenses', os.path.join(ROOT, 'packaging', 'collect_licenses.py'))
collect_licenses = importlib.util.module_from_spec(_cl_spec)
_cl_spec.loader.exec_module(collect_licenses)

# gnuplot is not part of the package unless whoever builds puts a gnuplot/
# folder with the program into the repo root (A056, collect_licenses.
# gnuplot_to_bundle); it then goes along unchanged, at gnuplot/
_gnuplot, _gnuplot_note = collect_licenses.gnuplot_to_bundle(ROOT)
_bundles_gnuplot = _gnuplot is not None
print(_gnuplot_note)
if _bundles_gnuplot:
    datas.append((_gnuplot, 'gnuplot'))

_bundled = ['PySide6', 'numpy', 'openpyxl', 'nucdb']   # + their dependencies
if importlib.util.find_spec('matplotlib') is not None:
    _bundled.append('matplotlib')
# of these only their own files go into the package: the PyInstaller
# bootloader, and the handbook's theme, highlighting and MathJax files
_alone = ['pyinstaller']
if os.path.isdir(_handbook):
    _alone += ['sphinx', 'alabaster', 'pygments', 'sphinx-mathjax-offline']
# texts for distributions that ship none: Qt for Python is used under
# LGPL-3.0 (the GPL-3.0 text is LICENSE), MathJax under Apache-2.0
_extra = [(_name, collect_licenses.LGPL_3) for _name in
          ('PySide6', 'PySide6_Essentials', 'PySide6_Addons', 'shiboken6')]
if os.path.isdir(_handbook):
    _extra.append(('sphinx-mathjax-offline', collect_licenses.APACHE_2))
_python_license = collect_licenses.python_license()
if _python_license:
    _extra.append(('Python', _python_license, 'PSF-2.0',
                   platform.python_version()))
else:
    print('WARNING: the licence of Python (LICENSE.txt) was not found - '
          'licenses/ lacks it')
_licenses = os.path.join(ROOT, 'build', 'package-licenses')
if os.path.isdir(_licenses):
    shutil.rmtree(_licenses)
# collected after the analysis (below), once it is known what the package
# holds: the libraries of the build system, and any further distribution
# that something imports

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
    # Left out as well (A055): readline (only an interactive Python prompt
    # uses it; it would bring the GNU readline and ncurses libraries), and
    # optional imports the program never reaches, installed beside it only
    # for the handbook: yaml (numpy.show_config), charset_normalizer (f2py),
    # jinja2 with markupsafe (pyparsing's railroad diagrams), certifi
    # (matplotlib reading URLs).
    excludes=['tkinter', '_tkinter', 'Tkinter', 'FixTk', 'tcl', 'tk', 'pandas',
              'readline', 'yaml', 'charset_normalizer', 'jinja2', 'markupsafe',
              'certifi'],
    noarchive=False,
)

# entry_plotspe.py launches the modern PySide6 GUI (the only GUI), or runs a
# headless batch action when started with .spe args + a stored automation
# method. The classic tkinter GUI was removed.
a = Analysis([os.path.join(ROOT, 'packaging', 'entry_plotspe.py')], **_analysis)
# entry_cli.py: the command line plotspe-cli (A049)
c = Analysis([os.path.join(ROOT, 'packaging', 'entry_cli.py')], **_analysis)

# leave out what the program does not need and what every system has (A055,
# collect_licenses.trim): the libraries a file links are read from the file
if sys.platform.startswith('linux'):
    _imports = collect_licenses.elf_needed
else:
    from PyInstaller.depend import bindepend

    def _imports(path):
        return [_name for _name, _full in bindepend.get_imports(path)]
_left_out = {}
for _an in (a, c):
    _an.binaries, _out = collect_licenses.trim(_an.binaries, _imports)
    _left_out.update(_out)
# the links PyInstaller puts into the top folder go under the datas; those to
# a library left out (and kept by neither analysis) would point at nothing
_gone = set(_left_out) - {_dest for _an in (a, c) for _dest, _src, _kind in _an.binaries}
for _an in (a, c):
    _an.datas, _out = collect_licenses.drop_links(_an.datas, _gone)
    _left_out.update(_out)
for _name, _why in sorted(_left_out.items()):
    print('NOTE: left out of the package: %s - %s' % (_name, _why))

# the licences: of the distributions named above with their dependencies,
# and of every other distribution a file of the package comes from
_sources = [_src for _an in (a, c) for _toc in (_an.pure, _an.binaries, _an.datas)
            for _dest, _src, _kind in _toc]
_more = [_name for _name in collect_licenses.distributions_of(_sources)
         if collect_licenses.normalize(_name) not in
         {collect_licenses.normalize(_n) for _n in _bundled + _alone}]
_license_entries = collect_licenses.collect(
    _bundled + _alone + _more, _licenses, alone=_alone + _more, extra=_extra,
    gnuplot_dir=_gnuplot if _bundles_gnuplot else None)
# every library that stays is assigned to its component; licenses/ is
# complete now and goes into the package
_exe = '.exe' if sys.platform == 'win32' else ''
collect_licenses.collect_binaries(
    list(dict.fromkeys(a.binaries + c.binaries)), _licenses, _license_entries,
    programs=['plotSPE' + _exe, 'plotspe-cli' + _exe])
a.datas += collect_licenses.as_datas(_licenses)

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
