# plotSPE

Processing and plotting of Maestro / GammaVision `.Spe` gamma-spectrum files,
built on Python and gnuplot.

![plotSPE main window: Eu-152 calibration spectrum, energy axis, log scale](docs/images/screenshot-main.png)

*Eu-152 calibration spectrum (1800 s) in the live preview. With "Find peaks" the
peaks become ROIs and the ROI analysis lists gross, background, net, uncertainty
and centroid for each:*

![ROI analysis after peak search](docs/images/screenshot-rois.png)

plotSPE is best used as a standalone **executable** for comfortable plotting and
processing of ASCII spectra in `.spe` format, but it also runs fine as a Python 3
script. The executable bundles **Python (with all required modules)**, which
explains the comparatively large file size. **gnuplot** is optional and not
included: install it for the gnuplot engine. Without it matplotlib draws
the live preview and every plot.

---

## The interface

plotSPE has **one** graphical interface: a modern PySide6 GUI with grouped
panels, an **inline live plot preview**, an interactive gnuplot window, dark/light
themes, per-spectrum enable + drag-to-reorder, drag & drop of `.spe` files, and
session save/load. It sits on a GUI-agnostic, unit-tested `plotspe/` core.

> **Note on the old tkinter UI:** earlier versions also shipped a classic tkinter
> interface you could switch to. It has been **removed**. Bundling both the Qt
> and Tcl/Tk toolkits in one frozen Windows executable broke Tcl initialisation
> (`init.tcl not found`) whenever the two were used in the same run, so the
> classic UI was dropped and the modern GUI is now the only interface.

A short user guide is built in: **Help > Quick guide** (F1) shows
[`docs/user-guide.md`](docs/user-guide.md) (German:
[`docs/user-guide.de.md`](docs/user-guide.de.md)) offline.
**Help > Documentation** opens the detailed handbook in the browser once it is
built (`python docs/handbuch/bauen.py`, into `docs/handbuch/_build/html/`).

**Language:** the interface speaks English (default) or German —
**View > Language > English / Deutsch** switches the menus and the main
window at once and stores the choice as the key `"language"` (`"en"` /
`"de"`) in `plotConfig.json`; without the key everything is English as
before. All texts come from one catalogue, `plotspe/i18n.py` with
`plotspe/lang/en.py` and `de.py` (A039). Output files (csv, xlsx, spe,
gnuplot scripts, reports) stay English in either language. Every dialog
opened after the switch speaks the new language too (with Qt's own OK /
Cancel buttons); lists in the dialogs show the words of the language but
store the English values, and the names of the automation modes stay
English (they are configuration values). Status bar, messages and
questions follow the language too (A041); the console of the automation
speaks the `language` of its configuration (else the environment variable
`PLOTSPE_LANG`, else English) and the command line takes `--lang en|de`
(see *Command line*). The user guide exists in German too:
[`docs/user-guide.de.md`](docs/user-guide.de.md).

## Running from source

Requires **Python ≥ 3.11** (NucDB needs it), **git** (NucDB is installed
from its GitHub release tag `v1.7.1`) and, for the gnuplot engine,
**gnuplot** on the `PATH` (optional: without it matplotlib draws the preview
and the plots). An older NucDB (up to 1.6) from an earlier checkout is
updated by running `pip install -r requirements.txt` again after the pull.

```bash
pip install -r requirements.txt           # everything, incl. NucDB v1.7.1 and pytest
# or by hand:
pip install PySide6 numpy openpyxl "nucdb @ git+https://github.com/symbio-n0mad/NucDB.git@v1.7.1"   # required
pip install matplotlib                    # optional: matplotlib engine / PGF export
python -m plotspe.gui_modern              # launch the GUI
# or
python plotSPE.py                         # same launcher (also runs CLI automation)
```

Only `plotSPE.py` (and the executable) runs the *Automation*: started with
files, `python -m plotspe.gui_modern` always opens the window with those files.

**As a package** (A038): `pip install -e ".[gui,mpl]"` in the repo folder
installs plotSPE with the commands `plotspe` (command line, below) and
`plotspe-gui` (the window). Extras: `gui` (PySide6), `mpl` (matplotlib),
`docs` (Sphinx for the handbook), `test` (pytest). NucDB comes along as a
dependency (release tag `v1.7.1` from GitHub, A046/A061/A063); gnuplot is not a pip
package and is installed separately. The version is kept in one place,
`plotspe/__init__.py`.

## Command line (`plotspe`)

Every automation mode is also a command with explicit options — no automation
has to be set in the window and no configuration is needed (A038):

```bash
plotspe add a.spe b.spe -o sum                    # sum.spe
plotspe subtract --keep-negatives a.spe bg.spe -o net
plotspe export csv a.spe --efficiency 2 --divide-livetime
plotspe convert measurements/                     # every .spe <-> .chn
plotspe rebin measurements/ --factor 4
plotspe calibrate a.spe --coefficients=-1.2,0.5,0
plotspe evaluate peaks measurements/ --energies 661.7,1332.5 --format xlsx
plotspe decay a.spe --target "2026-12-01 12:00:00" --config assignments.json
plotspe plot a.spe b.spe --format pdf -o figure  # gnuplot; --engine matplotlib
plotspe --help; plotspe rebin --help; plotspe --version
```

`python -m plotspe …` does the same without installing. The commands use the
program's defaults, not the stored `plotConfig.json`; `--config file.json`
brings the settings, spectrum rows and extras (ROIs, calibration, nuclide
assignments, batch evaluation) of a configuration for that run, `--set
KEY=VALUE` and the options override them. They run the very same code as the
automation (byte-identical outputs), never overwrite a file and print every
written path. They need neither Qt nor (except for plotting with it)
matplotlib. Help, messages and errors are English or German: `plotspe --lang
de …` (else the key `language` of the `--config` file, else the environment
variable `PLOTSPE_LANG`, else English); the written files do not depend on
the language.

| Command | Automation mode |
|---|---|
| `plot` | Auto plot |
| `export gp` / `csv` / `xlsx` / `hdtv` / `meta` | Auto gp-export / spe-to-csv / to xlsx / to HDTV / metadata export |
| `convert` | Auto spe/chn convert |
| `add` [`--energy-aligned`] | Auto add [(energy-aligned)] |
| `subtract` [`--energy-aligned`] [`--keep-negatives`] | the four Auto subtract modes |
| `rebin --factor K` | Auto rebin |
| `calibrate --coefficients K0,K1[,K2]` | Auto apply energy calibration |
| `roi-count` | Auto ROI count |
| `find-peaks` | Auto find peaks |
| `evaluate peaks --energies …` / `evaluate rois` | Auto peak / ROI evaluation |
| `decay --target …` | Auto decay correction |

Exit codes: `0` done, `1` the run failed (or gnuplot/matplotlib/a package
missing), `2` wrong call — unknown option, missing required parameter, input
missing or not a spectrum, unusable `--config`; nothing written — `3`
nothing to write. The full reference (all options) is the handbook chapter
*Kommandozeile* (`docs/handbuch/kommandozeile.md`).

## Program package

A program that runs without Python — built with PyInstaller, see
[`packaging/README.md`](packaging/README.md):

- **Linux:** `packaging/build.sh` makes one file
  `dist/plotSPE-<version>-x86_64.AppImage`: start it for the window,
  `plotSPE-….AppImage --cli …` is the command line. gnuplot comes from the
  system (or is bundled from a `gnuplot/` folder in the repo root).
- **Windows:** `packaging\build.bat` makes `dist/plotSPE-<version>-windows.zip`,
  a portable folder with the window `plotSPE.exe` and the command line
  `plotspe-cli.exe`; gnuplot only when a `gnuplot/` folder is in the repo
  root (optional).
- **macOS:** `packaging/build.sh` makes `dist/plotSPE.app` and `dist/plotSPE/`.
- **GitHub Actions** builds the AppImage and the zip on demand and for a tag
  `v*` (`.github/workflows/package.yml`; neither package includes gnuplot).

Each build ends with the self-test (`--selftest`: modules, nuclide data,
gnuplot, translations, settings folder, Qt). tkinter is deliberately **not**
bundled; nothing is signed.

## Configuration file

On first start the program loads **default settings**. On normal exit (window
close) all current settings are written to `plotConfig.json`. Settings are
saved **only** on a clean exit, not on a forced kill. If something is
misconfigured, just delete `plotConfig.json` to reset to defaults.

Where it is (A049; *Help > About* and `plotspe --selftest` show the path):

- **next to the program** when you run it from the source tree, from a
  portable Windows folder, or when a `plotConfig.json` is already there —
  as long as that folder can be written;
- otherwise in your **user settings folder**: `%APPDATA%\plotSPE` (Windows),
  `~/Library/Application Support/plotSPE` (macOS),
  `$XDG_CONFIG_HOME/plotSPE` or `~/.config/plotSPE` (Linux) — for the
  packaged program on Linux/macOS, a read-only AppImage, `Program Files` and
  a `pip install` into `site-packages`;
- the environment variable `PLOTSPE_CONFIG` names another file and wins
  (the tests use it).

`plotConfig.json` is and stays the **one** file the program saves into. It is
protected against loss:

- **Atomic writes.** The new content is written to a temporary file beside it
  and swapped in at once. A crash, a full disk or a power cut in the middle of
  saving leaves the previous file intact. If saving fails when you close the
  window, a dialog says so (with the reason) instead of dropping the settings
  silently.
- **A damaged file is kept.** If the content of `plotConfig.json` is unusable
  (not JSON, or not a plotSPE configuration), it is moved aside as
  `plotConfig.corrupt-<date>-<time>.json` before anything new is written, and
  the status bar tells you once. The program then starts from defaults; your
  sessions, ROIs and calibrations are still in the kept file. Single values
  the program cannot use (say a number where a text belongs, or `"false"`
  written as text) are simply corrected.
- **A locked file is left alone.** If `plotConfig.json` cannot be *read* for a
  moment (another plotSPE window is just saving, a virus scanner holds it),
  the program waits briefly and tries again. If it still cannot read it at
  start, the window opens with defaults, says so in the status bar and the
  title, and the file is **not** overwritten: closing the window or *Save
  settings* first asks whether to replace the stored settings with the ones
  shown (the default answer keeps the file).

### Loading a configuration (`.json` as input)

Any plotSPE configuration file can be **applied** to the running or starting
program — the program then works with its content and keeps saving to its own
`plotConfig.json` as before. The file you hand over is a *template*: it is only
read, never changed.

- **Drag & drop** a `.json` onto the window or the *Spectra* list (the same
  area that takes spectra). Dropping a mix applies the configuration first and
  then adds the spectra; of several configurations the last one counts.
- **File → Add spectrum…** shows spectra *and* `.json` files;
  **File → Load configuration…** shows configurations only.
- **Command line / drag onto the executable:** `plotSPE x.json a.spe b.SPE`
  applies `x.json` and then adds both spectra (see also *Automation*).
- **File → Save configuration as…** writes the current state (spectrum rows,
  all settings, user ROIs, energy calibrations, efficiency) to a `.json` of
  your choice **without touching `plotConfig.json`** — this is how templates
  are made. Saved sessions, recent files and window layout are not part of a
  template; they stay in `plotConfig.json`.

What "applied" means: the spectrum rows and all settings are replaced; user
ROIs, energy calibrations and the efficiency curves (shared and per spectrum)
are taken from the file (and are empty if the file has none); sessions stored in the file are added to yours
(same name: the file's wins); recent files and the window layout stay as they
are. Settings an older file does not know yet get their default value.

**Safety net:** before a configuration is applied, the state you had is saved
as `plotConfig.previous.json` next to `plotConfig.json` (overwritten each
time). Dropped the wrong file? Drop `plotConfig.previous.json` and you are back.
(One thing is not undone: sessions the dropped file added stay in your session
list; sessions of the same name that it replaced come back.)

A file that is not a plotSPE configuration (broken JSON, some other `.json`)
changes **nothing**; the status bar says what is wrong with it.

File extensions are recognised **without regard to upper/lower case**
everywhere — `.spe`, `.SPE`, `.Spe`, `.sep`, `.chn`, `.CHN`, `.json`, `.JSON`, … — in drag &
drop, the file dialogs, the path field, on the command line and in automation.

---

## Working with spectra

**Spectra panel.** Add spectrum files in three ways:

- click **+ Add spectrum** (or **File → Add spectrum…**, Ctrl+O) and pick one or
  more `.spe`/`.sep`/`.chn` files;
- **drag & drop** `.spe`/`.sep`/`.chn` files straight onto the *Spectra* area — each is
  added to the list and becomes plottable immediately;
- pass files on the command line / drag them onto the executable (see *Automation*).

The extension may be written in any letter case (`.spe`, `.SPE`, `.Spe`, …).
The same three ways also take a **`.json` configuration**, which is applied
instead of being added to the list — see *Configuration file → Loading a
configuration*.

**ORTEC `.chn` files** (the binary format of Maestro/GammaVision) are used
exactly like `.spe` files: plot, preview, marker, ROIs, calibration, peaks,
add/subtract/rebin and metadata all work on them directly. Plotting and the
preview read the `.chn` in memory and create no file. As soon as an **export
that makes files from spectra** runs (csv, xlsx, HDTV, Add, Subtract, the
energy-aligned variants, Rebin, the gnuplot script), a `.spe` of the same name is
written **next to the `.chn`** and the export works on it — output names are
derived from the `.spe`, as for every other export. An existing `.spe` of that
name is **never overwritten**: it is used if it holds the **same measurement**
(same counts, same live and real time in whole seconds — e.g. Maestro's own
`.Spe` of that measurement, with its ROIs). If it holds another measurement
(say, an older one saved under the same name), the export writes the `.chn` to
a new `Xx.spe` instead (`Xxx.spe` … if that name is taken, too) and uses it;
exporting the same measurement again finds that file and adds no further one.
The status bar always says which `.spe` the export used, after the export's
own confirmation. If the folder is not writable, the export reads the `.chn`
in memory and the status bar says so. To convert `.chn` files yourself, use
**Export → Convert .chn to .spe…** (several files at once; a summary lists
what was written, what was skipped because a `.spe` of the same measurement
already exists, and what could not be read).

What the `.spe` made from a `.chn` contains: counts, start date/time, live and
real time, energy calibration (`$MCA_CAL`/`$ENER_FIT`; without one `0 1 0`,
i.e. channel = energy, as Maestro writes it), shape calibration, detector
number and description, and the sample description as `$SPEC_ID` (else the
file name). A `.chn` stores times in 20 ms steps, a `.spe` in whole seconds:
the times are **rounded** to whole seconds (a positive time never becomes 0).
A `.chn` carries no ROIs. A channel offset stored in the `.chn` is not applied
(channel 0 is the first stored channel); a file with an offset other than 0 is
pointed out when it is added and in *Show metadata*. Control characters in the
descriptions are written as blanks. The `.chn` reader was checked against the published
format description, not yet against a file from a real instrument — please
report a file it reads wrongly.

**The other way: `.spe` → `.chn`** (*Spectra → Convert .spe to .chn…*, or the
automation *Auto spe/chn convert*). The `.chn` is written next to the `.spe` with
the same name; an existing `.chn` (also `X.Chn`/`X.CHN`) is never overwritten —
if it holds the same measurement the `.spe` is skipped, otherwise the summary
reports it as an error. What goes in: the counts (`$DATA`; its first channel
becomes the channel offset), live and real time in 20 ms steps (rounded),
the start date/time from `$DATE_MEA` (the month written as Maestro does, e.g.
`25Nov191`), the energy calibration from `$MCA_CAL` (linear or quadratic,
else `$ENER_FIT`), the shape calibration from `$SHAPE_CAL` (else 0), the
detector number and description from `DET#`/`DETDESC#` and the sample
description from `$SPEC_ID` (each cut to 63 characters, Windows code page;
characters it cannot hold become `?`). What a `.chn` cannot hold — ROIs,
presets, further header lines — is lost; the summary names it for each file.
A `.spe` whose counts are negative or not whole numbers, or that cannot be
read, gives **no** `.chn` and one line in the summary. A `.chn` converted to
`.spe` and back gives the same file except for what the `.spe` rounds or does
not carry (times to whole seconds, the channel offset, reserved bytes of the
trailer, an empty sample description becomes the file name).

**Text spectra** (one channel content per line, comments with `#`, `!` or
`//`, at least 16 channels — fewer when the calibration list `<name>_cal`
names the file or it is named like the HDTV export and carries a time line)
are read in memory like a `.chn`, but never written as a `.spe`: outputs are
named after them. Live and real time come from the comments
`# Live time … seconds` / `# Real time … seconds` (only one of them given: it
stands for both, dead time 0, with a note), the energy
calibration from `<name>_par` beside the file (line 1 `c0 c1 c2`, line 2
`Energy [keV]`) or, without one, from the HDTV calibration list `<name>_cal`.
Such a file counts as a spectrum only when it looks like one **and** has its
`_par` beside it or ends in `.spc`/`.txt`/`.asc` — a file without an ending
is taken this way, its `_par` never. The `.spc` of the HDTV export is such a
file, so plotSPE reads its own HDTV export back.

For each spectrum you can set the **colour**, the **line style** (solid, dashed,
dotted, dash-dotted, …), a **legend label**, its own **efficiency** (see
*Normalisation*), its **y axis** (**y1** | **y2**, see below), whether its
**ROIs** are coloured (the *ROI* checkbox; right-click the list to switch all
at once), an **enable/disable** checkbox, and reorder rows by dragging.

**Axes and display.** Set `x label` / `y label`, `x range` / `y range` (min:max,
blank = auto), toggle **grid**, **log scale** (y), **Display ROI** (highlights the
`$ROI` regions Maestro stored, in a chosen colour; the main switch over the
per-spectrum *ROI* checkboxes). Title, axis labels and
legend texts appear **literally** in the gnuplot plot as in matplotlib — a
Windows path with `\`, quotes `"` and all. Consequently gnuplot's own escapes
such as `\n` (line break) or octal escapes (`\316\274`) no longer work there;
the enhanced markup `_ ^ { } @ & ~` (sub-/superscript …) still does. *Custom
commands* are sent verbatim, escapes included.

**Zooming in the preview.** Turn the **mouse wheel** over the plot area of the
preview: the x axis zooms about the point under the pointer (wheel forward =
in, back = out; with *Logscale x* in log space), touchpads zoom in fine steps.
**Ctrl+wheel** (macOS: **⌘+wheel**) zooms y like the ↑↓ keys: it scales the
`y range` maximum (32 … 2³⁰) and leaves the minimum alone. The `x range` /
`y range` fields always show the result and the preview redraws from them (in a
channel plot with decimals where whole channels would move the point under the
pointer). Zooming in never moves the point under the pointer over the data —
where gnuplot's autoscaled axis reaches beyond the data, the window narrows a little more
instead of being shifted; zooming out at an end of the spectrum shifts the
window back onto it, and on a log x axis it never reaches 0. The narrowest x
window is 8 channels, as with the `+`/`−` keys. An x range typed mirrored
(larger value first) stays mirrored — with the wheel, `+`/`−`, keypad 5 and a
click into the full-spectrum view. Over the axis labels, the
margins and the small full-spectrum view the wheel does nothing. It works the
same in full screen (F11). While every spectrum is on y2 (the y1 axis is
then switched off), Ctrl+wheel and ↑↓ scale the y2 range maximum instead — the
axis you see; it lives in *Plot settings → Axes → Second y axis*, the status bar
shows the new value. Alt+F7 or clearing the fields shows the full spectrum again.
Your own `set xrange` / `set yrange` in the *Custom commands* win over the range
fields — the wheel and the zoom keys still write the fields, but the picture
keeps the custom range.

**Two independent y axes.** The small **y1 | y2** toggle in the *y* column of
the spectrum list puts a spectrum on the primary axis (**y1**, left) or the
secondary axis (**y2**, right); any number of spectra — also all of them — can
be on y2. The secondary axis has its own range, log scale and ticks, plus its
label, colour and visibility, in *Plot settings → Axes → Second y axis*; the `y
range` and *Logscale y* of the main window belong to y1 only. Both engines
draw it: gnuplot plots those spectra with `axes x1y2` (their ROI highlights
too), matplotlib on a twin axes with one common legend. As long as no plotted
spectrum is on y2, the plot is exactly as before (y2 settings are ignored);
with one on y2, the y1 ticks are no longer mirrored on the right border. If
every spectrum is on y2, the left axis stays without ticks. In *Multiple
plots* each spectrum gets its own plot; the plot of a y2 spectrum uses the y2
range, log scale and label. The preview keys ↑↓ (F5/F6), `*` and `/` and
Ctrl+wheel act on y1 — while every spectrum is on y2 on y2 instead (its range
maximum and log scale in *Plot settings*). With a range minimum set, ↑,
Ctrl+wheel and `*` never set a maximum at or below it: the axis stays as it
is (`*` then leaves the log scale alone too) and ↑/`*` say so in the status
bar. ↑ writes whole numbers. Old configurations put
every spectrum on y1.

**Second x axis in another unit.** *Plot settings → Axes → Second x axis → Unit*
adds a second x axis on top that shows the same positions in another unit;
the primary x axis stays energy in keV (or channels). Ticks, range and —
with *Automatic label* — the label (e.g. "Wavelength [pm]") follow
automatically, also with *Logscale x*, a set x range and in *Multiple plots*
(each plot its own). On an energy plot the units are channels and every unit
of the table below; on a channel plot every unit of the table (the energy
from the calibration). Channels — and the energies on a channel plot — come
from the energy calibration of the **first plotted spectrum** (a calibration
set in the Calibration dialog wins over the file's own; the quadratic term
is inverted exactly; in *Multiple plots* each plot uses its spectrum). The
calibration is taken to be in keV, as Maestro writes `$MCA_CAL`. A spectrum
without calibration (channel = energy) gets no such axis — the status bar
and the dialog say so. A wavelength has no value at E ≤ 0: there are simply
no ticks there. *Unit = Off* is the plain x2 label as before. The second
axis follows the x range and ticks set in the main window and *Advanced
settings*; `set xrange`, `set xtics <step>` or `set autoscale xfix` in
*Custom commands* change the x axis behind the program's back and can shift
the second axis.

| Unit | value at energy E [keV] |
|---|---|
| eV, keV, MeV, GeV | 1000·E, E, 0.001·E, 10⁻⁶·E |
| J | 1.602176634·10⁻¹⁶ · E |
| fJ | 0.1602176634 · E |
| EHz (frequency E/h) | 0.241798924 · E |
| cm⁻¹ (wavenumber E/(hc)) | 8.06554394·10⁶ · E |
| nm, pm, Å (wavelength hc/E) | 1.23984198 / E, 1239.84198 / E, 12.3984198 / E |
| Channels | the channel ch with E = k0 + k1·ch + k2·ch² |

Constants exact (SI 2019): h = 6.62607015·10⁻³⁴ J s, c = 299792458 m/s,
e = 1.602176634·10⁻¹⁹ C.

**Normalisation.** *Divide by livetime* shows count rate (1/s) instead of raw
counts; a y (or y2) label left at the standard `Counts` then reads `Counts/s`
(your own label text is never changed).

**Efficiency is a property of each spectrum.** The *Efficiency* column of the
spectrum list holds, per spectrum, the value its counts are divided by and a
small **Scalar | Curve** toggle button (**ε** = scalar, **ε(E)** = curve; click
to switch). *Scalar* divides by the value (red while it is not a positive
number — also 0 or a negative value; such a value counts as 1). *Curve* divides channel by channel
by an energy-dependent efficiency curve (*Calibration → Efficiency curve…*):
the spectrum's **own** curve if it has one, otherwise the **shared** curve; if
there is neither, the value is used and the switch turns red with a note in the
status bar. Channels outside the curve's fitted energy range stay uncorrected.
(Detector efficiency is energy-dependent, so a single scalar is an
approximation — use a curve for accuracy.)

- *Efficiency for new spectra* (Display area) is the value and mode a newly
  added spectrum gets; **Apply to all** writes them into every row (only
  while the value is a positive number).
- In the efficiency dialog, *Curve for* chooses the target: **this spectrum**
  (the selected/first spectrum's own curve) or **shared** (every spectrum in
  curve mode without a curve of its own). *Remove curve* acts on that target.
- **Shared curve** (Analysis box and efficiency dialog, A044) makes a built-in
  curve the shared curve instead of the fitted one: **Danieles efficiency**
  (Ge(Li) detector, Am-241/Ba-133/Cs-137/Eu-152, 12 lines 121.78–1408 keV,
  refitted log-log degree 2). It is stored with key and coefficients; the
  fitted curve stays stored. *Load preset points* in the dialog copies its
  points (e.g. to make it one spectrum's own curve). Command line:
  `--efficiency-preset daniele` (handbook chapter *Effizienzkalibrierung*).
- Each spectrum is corrected **once**: plot (gnuplot and matplotlib show the
  same values), csv/xlsx, ROI raw count, Add and Subtract all use the
  spectrum's own efficiency, so spectra with different efficiencies can be
  processed together. (Until A004 the gnuplot plot divided by the scalar twice,
  showing counts/ε²; it now shows counts/ε like matplotlib.)
- A configuration written by an older version gives every spectrum the old
  single value (`eff_var`) and mode. The plot then looks as before (except
  for the fixed double division in gnuplot). Two things compute differently
  than before: **csv and ROI raw count** in the old global *curve* mode now
  divide channel by channel by the curve (before, they divided by the single
  value even in curve mode); **Add and Subtract** are efficiency-corrected as
  soon as the inherited `eff_var` is not 1 **or the old global curve mode with
  a stored curve** is inherited — then channel by channel by the curve, even
  with `eff_var = 1` (before, they always used raw
  counts — with `eff_var = 2` a sum now comes out halved, and its title says
  *efficiency-corrected*). Efficiency values, modes and the per-spectrum
  curves are saved in `plotConfig.json`, in sessions and in configurations
  saved with *Save configuration as…*.
- The **ROI analysis** keeps Gross, Bkg, Net and σ in raw counts (Poisson
  statistics) and adds **Net/ε ± σ/ε** — ε of that spectrum, for a curve at
  the ROI's centroid energy.
- Left in raw counts on purpose: **Export HDTV** (HDTV applies its own
  efficiency), **Rebin** (it writes a measured spectrum with Poisson counts)
  and the **peak fit** (its weights assume Poisson counts).

**Count rate and activity at any time (decay correction).** *Peaks → Activity
/ count rate at time…* (Ctrl+T), the button above the ROI analysis, a
double-click on an ROI row or the button of a peak in the peak-fit dialog
open a dialog for one peak (ROI net area or fitted area):

- **Timestamp** — prefilled from the spectrum's `$DATE_MEA` (the start of the
  measurement), editable, and you choose whether it is the **start** or the
  **end** of the measurement. Without a date in the file (e.g. a `.chn` with an
  unreadable date) the dialog asks for one. Your entry is saved per spectrum
  and takes precedence over the file.
- **Nuclide** — assigned automatically when exactly one library line lies
  within 2 keV of the calibrated centroid, otherwise you pick one of the
  candidates, any nuclide of the library, or **Custom…** (name, half-life with
  unit and σ, emission probability in % with σ) — custom works without a
  calibration. The assignment is saved per spectrum and peak region.
- **Efficiency** — the spectrum's own (scalar, or its curve at the **line
  energy**). If it is unknown (scalar 1, no curve) only count rates are given
  and the activity says *not determinable*; you can type a value.
- **Target time** — any date and time, quick buttons *Start*, *End*, *Now*.
- **Result** — count rate (1/s) and activity (Bq with prefix) at the start, the
  end and the target time with uncertainties, and the measurement factor.
  The three times are independent: long after the measurement a value decays
  to 0 (*decayed away*), a target too far before it has no value — start and
  end stay. *Copy to clipboard*; *Save* stores assignment, timestamp and target.
  A timestamp you typed keeps its value when you switch *start*/*end* (only
  its meaning changes); the file's timestamp moves to the other end of the
  same measurement.

**Nuclide library and own NucDB lines (A026).** *Analysis → Nuclide library…*
adds any NucDB nuclide (T½ ≥ 1 s, search by name or element) to the library,
removes one or resets to the 20 default nuclides; the choice is saved
(plotConfig.json, key `nuclide_library`; also read by the automation). The ROI
card lists the **possible nuclides** of a calibrated ROI from NucDB's
`find_gammas` restricted to the library: decay lines, single/double escape
peaks and the special lines 511/1022 keV and Pb X-rays, with the source as
tooltip. **Add peak to nuclide…** (ROI card, *Peak to nuclide…* above the ROI
analysis) stores a found peak — energy ± σ from a fit of the ROI, intensity
optional — as an own line in the shared NucDB user database after a
confirmation; all NucDB tools see it (*own entry*). Own lines can be removed and
an own half-life stored in the library dialog. Lines without intensity are not
offered for the decay correction.

Formulas: R(t₀) = N/t_live · λt_real/(1 − e^(−λt_real)), R(t) = R(t₀)·e^(−λ(t−t₀)),
A = R/(ε·p_γ); the live fraction is assumed constant during the measurement,
times are the local time of the measuring computer (no time zones), 1 a =
365.2422 d. Details: `docs/CONVENTIONS.md`, point 10. Assignments and
timestamps are kept in `plotConfig.json`, in sessions and in configurations
saved with *Save configuration as…*.

**Plot style / mode.** The plot style (Standard, Steps, Filled steps, Impulses,
…), the **Plot mode** (single graph vs. one subplot per spectrum) and the **X
axis** (Energy vs. Channels) — the last two are separate dropdowns for clarity.
Channel k always covers `[E(k−½), E(k+½)]` (channels: `[k−½, k+½]`), in
gnuplot and matplotlib alike; *Standard filled* fills down to the x axis.

**Fixed in A019 (visible change).** Before, the plot did not show ROIs the
way they are counted: with an odd number of ROIs the curve was not cut out
under them (mixed colour), the ROI colour covered one channel too few (a
1-channel ROI was invisible), the energy plot was shifted by half a channel
against the channel plot and its last channel was missing, and *Standard
filled* closed the curve into a polygon instead of filling to the axis. Now a
ROI `lo hi` is drawn exactly on the channels lo..hi that *ROI count* sums, the
curve itself leaves them out; with the `x range` minimum blank the axis
still starts at 0 when only half of channel 0 would lie below it. *Steps* is drawn as a line
again on gnuplot 6 too (there it used to be filled like *Filled steps*). With
the line styles (*Standard*, *Standard filled*) a channel is the point at its
centre: the ROI is the curve piece from its first to its last channel.

---

## Plotting engine (gnuplot / matplotlib)

**Settings → Plot settings… → Engine** chooses how *Show plot* and *Save
plot…* render (the preview's title shows it, e.g. "Live preview · plots with
gnuplot"):

- **gnuplot** — the default and the main focus. Renders the inline preview, the
  interactive window, and PDF/PNG output.
- **matplotlib** — an alternative engine, added mainly to export **`.pgf`** for
  direct embedding in LaTeX documents. It also renders PDF/PNG and an interactive
  matplotlib window.

The **inline preview is always drawn with gnuplot** (a fast preview); the chosen
engine is used for the actual export / interactive plot.

### Show plot and Save plot…

The toolbar above the preview (and the **Output** menu) has two plot actions:

- **Show plot** (Ctrl+R) opens the interactive window of the chosen engine and
  never writes a file.
- **Save plot…** (Ctrl+Shift+S) asks for name and format — **PDF**, **PNG**,
  **PGF (LaTeX)** or **gnuplot script (.gp)** — and writes exactly that file.
  **PGF** always uses matplotlib (only it can produce `.pgf`); with the
  matplotlib engine PDF/PNG go through matplotlib as well. With *Multiple
  plots* and gnuplot, PDF/PNG give one file per spectrum in the chosen folder.

The output of the automation *Auto plot* is set in **Settings → Automation at
start…** (*Auto plot output*, *File name*).

### matplotlib style: gnuplot look or modern (A028)

*Plot settings → Engine → matplotlib style* (active only with the
matplotlib engine) chooses how matplotlib plots look:

| gnuplot look | Modern |
|---|---|
| ![gnuplot look](docs/mpl-style-gnuplot.png) | ![modern style](docs/mpl-style-modern.png) |

- **gnuplot look** — like the gnuplot plots; exactly the matplotlib output
  from before A028.
- **Modern** — open axes (no top/right frame, except where a second axis
  sits), a light grid behind the data (when *Grid* is on), minor ticks
  outside, a legend without frame, ROIs additionally as light bands,
  constrained layout, and its own typeface (Lato, else Inter, Source Sans 3,
  Noto Sans or DejaVu Sans; with LaTeX the `lato` package, else Helvetica;
  a PGF file keeps the fonts of your document). Window and export look the same.

Switching the engine to matplotlib selects *Modern* while no style has been
chosen; a chosen style (also the gnuplot look) stays when the engine is
switched back and forth. Configurations without the setting keep the gnuplot
look, also in the automation. The *Graph* settings (line width, legend frame,
font size, size) win over the style; colours, line styles, ranges, log
scales, second axes, ROI display and the LaTeX/PGF settings act the same in
both styles, in the window and in PDF/PNG/PGF. The style is only active with
the matplotlib engine: a PGF saved while gnuplot is the engine keeps the
gnuplot look. Config key: `mpl_style` in `config2` (`""` = not chosen,
`"gnuplot"`, `"modern"`).

### Look of the plot (A027)

*Plot settings → Graph* sets the **legend** (show, placement, frame, font
size), the **font** (gnuplot) and **font size**, the **line width** of the
curves and the **size of saved plots** (width × height in cm or inch; PNG at
100 pixels per inch). Both engines honour them; blank fields keep each
engine's default, so older configurations draw exactly as before. *Custom
commands* still come last and win.

### PGF / LaTeX export

Choose **Save plot…** with the format **PGF** to write a `.pgf`, ready to
`\input{}` into a LaTeX document.
The matplotlib rcParams are **fully user-configurable** in *Plot settings →
Engine → matplotlib · PGF/LaTeX*:

- **TeX system** (`pgf.texsystem`): `pdflatex` / `xelatex` / `lualatex`
- **Use LaTeX for text** (`text.usetex`)
- **Font family** (`font.family`)
- **Let LaTeX pick fonts** (`pgf.rcfonts`)
- **LaTeX preamble** (`pgf.preamble`): your `\usepackage{…}` lines and commands

These map directly to:

```python
plt.rcParams.update({
    "pgf.texsystem": "pdflatex",
    "text.usetex": True,
    "font.family": "sans-serif",
    "pgf.rcfonts": False,
    "pgf.preamble": r"""
        \usepackage{amsmath}
        \usepackage{amssymb}
        \usepackage{siunitx}
        \usepackage{xcolor}
        \providecommand{\mathdefault}[1]{#1}
    """,
})
```

Every axis also gets a `StrMethodFormatter("{x:g}")` tick formatter, the
equivalent of the `\mathdefault` workaround, so the generated `.pgf` compiles
without LaTeX errors. PGF export requires a working TeX installation; if the TeX
system is missing the app reports a clear message. PDF/PNG and the window with
*Use LaTeX* are drawn without LaTeX where none is installed (said in the status
bar or on the console; the setting stays on).

---

## Spectrum actions (Spectra menu, Output › Export data)

Since A027 the actions of the former *Batch actions* box live in the menus:
the data exports in **Output › Export data** (also the **Export** button of the
preview toolbar), combining and converting in the **Spectra** menu. They apply
to all enabled spectra:

- **Show metadata** (*Spectra* menu) — opens a scrollable window with the full per-file metadata:
  the spectrum fields (channels, counts, dates, ROIs, live/real/dead time) **and
  all metadata the operating system provides** for each file (size, permissions,
  owner/group, inode, creation/modification/access times, and platform extras such
  as birth time). A **Save to file…** button writes it out.
- **Export for HDTV** — 1-column ASCII for HDTV (with an efficiency file).
- **Convert to .csv** — channel, energy, counts and corrected counts as a
  table (each file with its own efficiency; the head line names the value, or
  `curve`). The file is **UTF-8** (no BOM): open it in Excel via *Data › From
  Text/CSV* with file origin UTF-8, so a path with umlauts in the head line
  reads correctly.
- **Export to .xlsx** — one Excel workbook per spectrum next to it
  (`<name>.xlsx`) that computes everything with **formulas**, so you can change
  the inputs in Excel and every dependent value recalculates:
  - *Parameters* — live/real time, dead time, the energy calibration K0..K2 (the
    one plotSPE plots with, override included), the spectrum's efficiency
    (scalar, or curve coefficients B0..Bn with their validity range) and the
    ROI edge channels. Inputs are yellow; each cell has a defined name
    (`LiveTime`, `Cal_K1`, `Eff`, …) you can use in your own formulas.
  - *Spectrum* — per channel: channel and counts (raw data), energy,
    efficiency, counts/ε, rate and corrected rate (formulas).
  - *ROIs* — the file's ROIs and your user ROIs: change `lo`/`hi` and Gross,
    Background, Net, σ, net rate, centroid (channel/keV), ε and Net/ε follow
    (same conventions as the ROI analysis; no FWHM).
  - *Info* — what is editable, the conventions, program version and time.
  - **Decay correction** — ROIs with a saved nuclide assignment get the columns
    Nuclide, T1/2 [s], p_gamma, line energy, ε at the line energy and the count
    rate / activity at the start and at `TargetTime` as formulas; *Parameters*
    gets `TargetTime` and `MeasStart` becomes an input (both Excel date/time
    values). Without an assignment the workbook is unchanged.

  The file stores formulas only (openpyxl cannot store computed results next
  to them). **Excel** computes the values on opening. **LibreOffice Calc** does
  not by default (for .xlsx files it uses stored results, and there are none):
  after opening press **Ctrl+Shift+F9** (recalculate hard), or once set
  *Tools › Options › LibreOffice Calc › Formula › Recalculation on File Load ›
  Excel 2007 and newer: Always recalculate*. A tool that only reads stored
  values sees numbers after the workbook was opened, recalculated and saved
  once. (The workbook layout replaced the plain value table of earlier
  versions.)
- **Add** — sum all spectra channel-by-channel (live/real time added too; useful
  for interrupted long measurements).
- **Subtract** — subtract the other spectra from the first (background
  subtraction; negative counts optionally kept or clamped to 0). The result
  keeps only the first spectrum's (the sample's) ROIs; *Add* keeps the ROIs
  of all spectra merged. The energy-aligned *Add* first moves the further
  spectra's ROIs onto the first spectrum's channels by energy (bounds between
  two channels rounded outward, so a ROI keeps its whole energy range); a ROI
  outside its energy range is left out, with a note.
- Add and Subtract (also the energy-aligned variants) take **each spectrum
  divided by its own efficiency**. With every efficiency 1 the result is
  exactly as before; otherwise the result's title says
  *efficiency-corrected*. The result is rounded to whole counts as always —
  with a large divisor (ε ≫ 1) small count rates can round away.
- Channelwise Add and Subtract of spectra whose own energy calibrations
  differ (some channel more than half a channel apart in energy) compute as
  before but **warn**: in the window in the "save as …?" question and in the
  status bar, in the automation on the console. The energy-aligned variants
  (*Spectra › Add up/Subtract (energy-aligned)*) match the energies instead.
- **Rebin** — combine adjacent channels and transform the energy calibration.
- **ROI raw count** — sum the raw counts inside the Maestro-defined ROIs (the
  corrected part divides each file by its own efficiency; for a curve, the
  channel-wise corrected counts are summed).
- **Save gnuplot script (.gp)** (*Output* menu, or *Save plot…* as `.gp`) —
  write the gnuplot script + data file.
- **Convert .chn to .spe…** — convert any ORTEC `.chn` files you pick to a
  `.spe` next to each (an existing `.spe` is never overwritten — if it holds
  another measurement, the new one is written as `Xx.spe`).
- **Convert .spe to .chn…** — the other way: a `.chn` next to each `.spe` you
  pick (an existing `.chn` is never overwritten; see *Working with spectra*
  for what a `.chn` holds).

The exports that make files from spectra run on a real `.spe`: for a `.chn` in
the list the `.spe` next to it is created first (see *Working with spectra*).

**Fixed in A020 (changed output files).** If you process these files further,
note:

- *ROI raw count* with *divide by livetime*: the line under *Sum of all raw
  ROIs from all files* is now the sum of the divided values (counts per
  second), like the lines above it — before, it was the undivided sum of the
  raw counts. The raw block is headed *Raw ROI count (per second)* then
  (without the division it stays *Raw ROI count*). All sums (`all=` and the
  total) are rounded to 3 decimals like the single values, so no more
  `0.30000000000000004`.
- *Convert to .csv*: the head line names the file's calibration as the three
  coefficients, `calibration: 0.0 1.0 0.0` — before, it showed the raw
  `$MCA_CAL` lines as a Python list (`calibration: ['3\n', '0.0 1.0 0.0\n']`).
  The rest of the head and all data lines are unchanged.

---

## Automation (headless batch)

Every batch action can run without opening the GUI:

1. Choose an action in **Settings → Automation at start…** (the dialog
   explains it and holds the file name and the *Auto plot output*).
2. Configure the settings you need.
3. Close the program (to save the configuration).
4. Restart with `.spe` (or `.chn`) files as arguments — on Windows, drag the
   files onto the executable; from source, `python plotSPE.py <files>`
   (`python -m plotspe.gui_modern <files>` never starts the automation, it
   opens the window with the files).

The selected action then runs **headlessly** and the program exits (an
interactive *Auto plot* keeps its window open). With no `.spe` arguments, or with
*No automation*, the GUI opens as usual. Automation honours the plotting engine,
so *Auto plot* with the matplotlib engine / PGF target writes `.pgf`/`.pdf`/`.png`
directly.

While an action is set, the status bar of the window shows it (its tooltip
explains it, a click opens the dialog). To switch the automation off, choose *No automation* and close the
program.

The n-th file argument takes the n-th stored spectrum row as its template —
colour, line style, label and **efficiency (value and mode)**. An argument
without a stored spectrum row (or with a row from an older version) gets the
*efficiency for new spectra*.

*Auto spe/chn convert* (A024; before: two modes) converts every file passed
into the other format, by its extension: a `.chn` becomes a `.spe` next to
it — an existing `.spe` is never overwritten (another measurement under that
name: written as `Xx.spe`) — and a `.spe` becomes a `.chn` (an existing
`.chn` is never overwritten). `.spe` and `.chn` may be passed together; a
file written in the run is not converted back; other files are named in the
summary, which also says for each `.chn` what it could not take. A
configuration with the former names *Auto chn-to-spe* / *Auto spe-to-chn*
runs as this mode (and is saved with the new name). The export actions
(gp-export, add, subtract, csv, xlsx, HDTV) create the `.spe` next to each
`.chn` argument first, exactly like in the window. The conversion and the
batch evaluation — since A048 every automation mode — also accept a
**folder**: dragged onto the executable (or passed as an argument), it stands
for every spectrum directly in it — not in its sub folders — in name order;
other files in it are named in the summary of the conversion. plotSPE's own
HDTV exports (`<name>-hdtv.spc`) whose source lies beside them are skipped with
a console line (`skipped: … (export of …)`) — they hold the same measurement
again; named on its own, such a file is read. A folder dropped on the window
adds its spectra the same way.

**Batch evaluation** (A024; the evaluation itself: A023, see
`docs/DEVGUIDE.md`). *Auto peak evaluation* evaluates every spectrum at the
target energies, *Auto ROI evaluation* the ROIs stored in each file. Both
write ONE table for the whole run, `batch_eval_<YYYYMMDD-HHMM>.txt` (or
`.xlsx`), into the folder of the first spectrum — never over an existing
file (`_2`, `_3`, … appended) — and print its path. The settings are those
of **Analysis → Batch evaluation…** in the window, stored under the key
`batch_eval` of `plotConfig.json` (missing: the defaults — FWHM 2 keV,
tolerance 3 keV, threshold 3, ±1.5 FWHM). A `.json` passed along may bring
its own, e.g.

```json
{
  "config1": [],
  "config2": [{"automation_var": "Auto peak evaluation"}],
  "batch_eval": {"energies_kev": [661.7, 1173.2, 1332.5],
                 "tolerance_kev": 2.0, "fwhm_kev": 2.0, "format": "xlsx"}
}
```

`plotSPE peaks.json Messungen/` then evaluates every spectrum in the folder
`Messungen` at the three energies. Peak evaluation without target energies
writes nothing and says so; a `.chn` without an energy calibration is listed
as *uncalibrated - skipped* (its energies would be channel numbers).

*Auto add (energy-aligned)*, *Auto subtract (energy-aligned, >= 0)* and
*Auto subtract (energy-aligned, neg. allowed)* do what *Spectra › Add up/Subtract
(energy-aligned)* does in the window: every further spectrum is first
resampled onto the energy grid of the first one.

**All modes and their parameters** (A031: every important action of the menu
also runs as automation — the Soll list is `tests/test_automation_coverage.py`).
The dialog shows them in groups; a configuration stores the mode's *name*
(`automation_var`), old names keep working. Parameters are settings of
`config2[0]` (text), the same keys the windows use and store; a `.json`
passed along may bring its own. A missing or unusable **required** parameter
writes nothing and says so on the console; no output ever overwrites a file
(a counter `_2`, `_3`, … or, for the classic outputs, an `x` is appended),
and every written path is printed.

| Group | Mode | Writes | Parameters (config key) |
|---|---|---|---|
| Plot | Auto plot | the plot: window, `<outputname>.pdf/.png/.pgf` | `outputradio`, `outputname`, `plot_engine` and all plot settings |
| Plot | Auto gp-export | `<outputname>.gp` + data `.csv` | `outputname`, plot settings |
| Combine spectra | Auto add | `<outputname>.spe` | `outputname`, efficiencies |
| Combine spectra | Auto subtract (>= 0) / (neg. allowed) | `<outputname>.spe` (first minus the others) | `outputname`, efficiencies |
| Combine spectra | Auto add (energy-aligned) | `<outputname>.spe` on the first spectrum's energy grid | `outputname`, efficiencies |
| Combine spectra | Auto subtract (energy-aligned, >= 0) / (…, neg. allowed) | as above | `outputname`, efficiencies |
| Combine spectra | Auto rebin | `<name>_rebin<k>.spe` next to each spectrum (calibration and ROIs transformed) | `rebin_factor` — **required**, whole number >= 2 (*Spectra › Rebin…* stores it) |
| Convert | Auto spe/chn convert | each `.spe` → `.chn`, each `.chn` → `.spe`, next to it | — |
| Convert | Auto apply energy calibration | `<name>_cal.spe` next to each spectrum with a stored calibration (`$ENER_FIT`/`$MCA_CAL` replaced) | `energy_cal` (*Analysis › Energy calibration… › Apply*, per spectrum) — **required**; spectra without one are named and skipped |
| Evaluate | Auto ROI count | `<outputname>.txt` (raw ROI counts) | `outputname`, `divliv_var`, efficiencies |
| Evaluate | Auto peak evaluation | `batch_eval_<date-time>.txt/.xlsx` next to the first spectrum | `batch_eval` — target energies **required** |
| Evaluate | Auto ROI evaluation | `batch_eval_<date-time>.txt/.xlsx` (gross, net ± σ, rates per file ROI) | `batch_eval` |
| Evaluate | Auto find peaks | `peaks_<date-time>.txt` next to the first spectrum: channel, energy, ROI (± 5 channels) per peak | `peak_threshold` (sigma, empty = 3), `peak_fwhm` (channels, empty = 4) — *Analysis › Find peaks* uses them too |
| Evaluate | Auto decay correction | `decay_<date-time>.txt` next to the first spectrum: per ROI with a known nuclide count rate and activity at the start and at the target time | `decay_target` (`YYYY-MM-DD HH:MM:SS`; a spectrum's own stored target wins) — **required** unless every spectrum has one; nuclide: the stored assignment, else the unambiguous automatic one |
| Export | Auto spe-to-csv | `<name>.csv` next to each spectrum (with efficiency/time-corrected counts) | `eff_var`/efficiencies, `divliv_var` |
| Export | Auto to xlsx | `<name>.xlsx` next to each spectrum | efficiencies, decay assignments |
| Export | Auto to HDTV | `<name>.spe-hdtv.spc` (counts, times as `#` comments), `.spc_cal` (calibration list keyed by the `.spc` name) and `.cal` (one line `k0 k1 k2` for `calibration position read`) next to each spectrum — the calibration of the plot (override, own, carried over); an uncalibrated spectrum gets no list line and no `.cal` | — |
| Export | Auto metadata export | `<outputname>.txt` | `outputname` |

**Automation with a configuration file.** Pass a `.json` configuration together
with the spectra — `plotSPE batch.json a.spe b.SPE`, or drag all of them onto
the executable — and **that file's** automation action and settings are used
for this run (of several `.json` files the last one counts). This lets you keep
one template per batch job (made with *File → Save configuration as…*) without
changing what the program has stored: a batch run never writes
`plotConfig.json`. If the `.json` says *No automation*, or cannot be used, no
batch runs — the GUI opens instead (and reports an unusable file in the status
bar).

---

## Plot settings

*Settings → Plot settings…* (before A027: *Advanced settings*), in tabs.
**Graph:** graph title; **Y offset** and **X offset per spectrum** (shift
overlapping curves apart); legend (show, placement, frame, font size), font,
font size, line width and the size of saved plots. **Axes:** x1/y1 axis labels, colours and visibility;
**Second x axis** (unit — off, channels, energy, frequency, wavenumber or
wavelength, see *Working with spectra* —, automatic label, ticks, label,
colour, visibility);
**Second y axis** (range min:max — blank or `*` = autoscale —, log scale,
ticks, label, colour, visibility; used for the spectra switched to y2);
**Frame & ticks:** graph transparency; border colour/width; x/y ticks;
log-scale x. **Custom gnuplot:** custom gnuplot commands (sent verbatim — leave out an own `set encoding …`:
plotSPE sends its scripts as UTF-8 with `set encoding utf8`, and under Windows
another encoding garbles output file names with umlauts, e.g. in *Multiple
plots*); a free-text comment stored in the config;
**Engine:** the plotting engine, the **matplotlib style** (gnuplot look or
modern) and the **matplotlib · PGF/LaTeX** rcParams described above. **Nuclide data:** the nuclide database (the library itself: *Analysis → Nuclide library…*). Each tab has *Reset
tab to defaults*; fields that do not apply to the chosen engine are greyed
out.

---

## Error handling

The program rarely shows explicit error dialogs. Instead, invalid or critical
fields are highlighted in **red** and it still attempts the requested action, which
allows deliberate "misconfiguration" for advanced or experimental use.

---

## Project structure (for developers)

```
plotSPE.py             launcher + shared, GUI-free helpers (config load/save,
                       save_output_file) and the automation gate
pyproject.toml         the package (pip install -e .), commands plotspe/plotspe-gui
plotspe/
  automation.py        headless batch dispatch (the drag-onto-exe workflow)
  cli.py               the command line plotspe (every automation mode a command)
  __main__.py          python -m plotspe = the command line
  core/                GUI-agnostic, importable, unit-tested logic:
    spe.py             .spe parsing (utf-8 / cp1252 / latin-1 tolerant)
    chn.py             ORTEC .chn reading, .spe lines, conversion to .spe
                       and from .spe (writing .chn)
    textspec.py        text spectra (one count per line, <name>_par), .spe lines
    roi.py             ROI intervals: merge, range sums
    spectrum_math.py   add / subtract / efficiency / livetime / offset
    export.py          .spe / CSV / HDTV / ROI-report writers
    xlsx_export.py     Excel workbook of formulas (openpyxl, loaded on use)
    decay.py           count rate / activity at any time (decay correction)
    nuclides.py        gamma-line library from NucDB (package nucdb), line matching,
                       possible nuclides (find_gammas), own NucDB lines (A026)
    gnuplot_script.py  gnuplot command + plot-line generation
    gnuplot_backend.py thin gnuplot-subprocess wrapper
    mpl_backend.py     matplotlib engine (PGF/LaTeX export, pdf/png, interactive)
    mpl_styles.py      looks of the matplotlib engine (gnuplot look, modern)
    fsutil.py          filesystem helpers + OS metadata dump
    filetypes.py       the one place that recognises input files (extensions)
    configfile.py      atomic config writes, rescue of a damaged config,
                       applying a passed .json configuration
    validation.py      shared input-field validation
    units.py           units and tick marks of the second x axis
  gui_modern/          the PySide6 interface (drives core/)
docs/user-guide.md     short English user guide (Help > Quick guide, F1; German: user-guide.de.md)
docs/CODE_MAP.md       architecture map + refactor notes
tests/                 pytest characterization tests + fixtures + golden files
tools/regression/      headless behaviour-lock harness (see its README)
```

## Tests

```bash
pip install pytest
python -m pytest                                # logic, GUI, gnuplot script content + plot data
python tools/regression/auto_goldens.py verify   # add/subtract/csv/hdtv/roi/chn outputs
```

---

## License

Copyright (C) 2024 Sebastian.

plotSPE is free software: you can redistribute it and/or modify it under the
terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version (`GPL-3.0-or-later`). It is distributed in the hope that it will be
useful, but WITHOUT ANY WARRANTY. The full text is in [LICENSE](LICENSE).

Includes code derived from Ben Schneider's pyGnuplot `gp` class (MIT, 2018);
its licence text is in [NOTICE](NOTICE). Partly AI-assisted — the main goal is
fulfilled: *it works!*
