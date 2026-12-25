# plotSPE — User guide

A short tour of the program. Reading time: about ten minutes.

## What moved where (since A027)

The window follows the workflow now: **load → look → evaluate → output**.
Every function has one place in the menu bar
(*File · Spectra · Analysis · Output · View · Settings · Help*).

| Before | Now |
|---|---|
| *Plot!* with *Output* = interactive window | **Show plot** (toolbar, *Output* menu, Ctrl+R) — never writes a file |
| *Plot!* with *Output* = PDF / PNG / PGF, name in *Save as (no extension)* | **Save plot...** (toolbar, *Output* menu, Ctrl+Shift+S) — choose name and format in the dialog |
| *Export .gp* | **Output > Save gnuplot script (.gp)** or *Save plot...* as `.gp` |
| *Batch actions* box, *Export* menu: Export csv / xlsx / HDTV, ROI raw count | **Export** button of the preview toolbar, or **Output > Export data** |
| *Export* menu: Add, Subtract, Rebin, Convert, Show metadata | **Spectra** menu (*Add up*, *Subtract*, ...) |
| *ROI*, *Peaks*, *Calibration* menus | **Analysis** menu |
| *Plot > Refresh preview* | **View > Refresh preview** (or **↻** in the toolbar) |
| *Advanced settings...* button | **Settings > Plot settings...** (the button in *Display* stays, renamed), now in tabs: *Graph · Axes · Frame & ticks · Engine · Custom gnuplot · Nuclide data* |
| *Engine* drop-down in *Display* | **Plot settings > Engine**; the preview's title shows it ("plots with gnuplot") |
| *Automation* drop-down and its one-time note | **Settings > Automation at start...** (with the explanation, the file name and the Auto plot output); a note in the status bar while one is set |
| *Output* targets and *Save as (no extension)* for Auto plot | **Settings > Automation at start...** (*Auto plot output*, *File name*) |
| *File > Save settings to plotConfig.json* | **File > Configuration > Save as default (plotConfig.json)** |
| *File > Add spectrum... / Load session...* | **File > Add spectra... / Open session...** |
| *Efficiency for new spectra* in *Display* | box **Analysis** under *Display* |
<!-- /moved -->

## What plotSPE is

plotSPE plots and processes gamma spectra: Maestro/GammaVision `.spe` files
(ASCII) and ORTEC `.chn` files (binary). It draws them with **gnuplot**
(default) or **matplotlib** (for `.pgf`/LaTeX), shows a live preview with a
Maestro-style marker, analyses ROIs and peaks, calibrates energy and
efficiency, corrects for decay and exports to csv, xlsx, HDTV and gnuplot
scripts. Every action can also run without the window ("Automation").

gnuplot is optional: with it, it draws the live preview and the plots of the
gnuplot engine (the default). Install it for that (on the `PATH`; the
program packages do not include it). Without gnuplot **matplotlib draws
everything**: the live preview (with marker, wheel zoom, ROI clicks and
full screen as usual), *Show plot*, *Save plot...*, *Auto plot* and
`plotspe plot`. The window says so once at start in the status bar; the
preview's title then reads "plots with matplotlib … — gnuplot not found".
Your engine choice is kept: once gnuplot is installed, it plots again.
Likewise LaTeX: with *Use LaTeX for text* on (the default) but no LaTeX
installed, matplotlib sets the text without LaTeX and says so in the status
bar (or on the console); the setting stays on. Only a **PGF** needs the TeX
system in any case.
Your settings are saved in `plotConfig.json` — where, shows
*Help > About*; `plotspe --selftest` checks the installation.
File extensions are recognised in any letter case (`.spe`, `.SPE`,
`.Spe`, `.chn`, `.json`, ...). A file plotSPE names itself (Add up,
Subtract, Rebin, the ROI report, the data exports, Auto plot) never overwrites an
existing one: an `x` is appended to the name instead. Where you pick the
file in a save dialog (**Save plot...**, **Save configuration as...**), the
dialog asks before it replaces an existing file.

## Loading spectra

- **+ Add spectrum** or **File > Add spectra...** (Ctrl+O), or
  **File > Recent files**.
- **Drag & drop** `.spe`/`.chn` files onto the *Spectra* area.
- Start the program with files as arguments (drag them onto the executable).

Each row of the *Spectra* list has an enable checkbox, colour, line style,
legend label, efficiency (see below), a **y1 | y2** toggle for the second
y axis and a **ROI** checkbox (colour this spectrum's ROIs, see *ROIs and
peaks*). Drag rows to reorder them. A `.chn` is used like a `.spe`; exports
that write files first create a `.spe` next to it (an existing `.spe` is
never overwritten).

## The preview, the marker and the keys

The *Live preview* is drawn with gnuplot — without gnuplot with matplotlib
(in the chosen matplotlib style; gnuplot's *Custom commands* do not apply
there, and an axis without a set range has matplotlib's small margin
instead of gnuplot's round tick values; like gnuplot's, the legend lists only
spectra with a legend label of their own). Zoomed in (an x range set), the y
axis scales over the data in view, with both engines. With **Auto-refresh** on it
follows every change (also **View > Auto-refresh preview**); otherwise press
**↻** (**View > Refresh preview**, Ctrl+Shift+R). The button **⛶** or **F11**
(**View > Full-screen preview**) shows the preview full screen (Esc leaves it). Click into the
plot to set the **marker**; the keys act on the preview only, never on input
fields.

| Key | Action |
|---|---|
| ← / → | move the marker (accelerates when held) |
| Shift+← / Shift+→ | jump to the previous / next ROI |
| PgUp / PgDn, Home / End | move the marker by 1/16 of the view, to the first / last channel |
| ↑ / F6, ↓ / F5 | y maximum smaller / larger |
| + / F8, − / F7 | zoom x in / out |
| 5 (keypad) | centre the view on the marker |
| `*` | auto-scale y |
| `/` | toggle log y |
| Alt+F7 | show the full spectrum again |
| Insert or I | add a user ROI around the peak at the marker |
| Delete / Backspace | delete the user ROI at the marker |
| F2 | ROI marking mode: Off → Marking → Unmarking (←/→ then paints or erases channels) |
| F11 | full screen on / off |

**Mouse wheel** over the plot zooms x about the pointer; **Ctrl+wheel**
(macOS: Cmd) scales the y maximum. The *x range* / *y range* fields always show
the result; clearing them shows everything. y-keys and Ctrl+wheel act on y1,
or on y2 while every spectrum is on y2. Your own `set xrange`/`set yrange` in
*Custom commands* wins over the fields.

## Plotting

The box **Display** shapes the plot: **Plot style** (Standard, Steps, Filled
steps, Impulses, Surprise, ...), **Plot mode** (Single plot = all spectra in
one graph, Multiple plots = one per spectrum), **X axis** (Energy or
Channels), the axis labels and ranges
(`min:max`, blank = auto), Grid, Logscale y, Divide by livetime (also for the
ROI table and the data exports) and Display ROI with its colour.

The toolbar above the preview has the output:

- **Show plot** (Ctrl+R or Ctrl+Return) opens the plot in an interactive
  window (gnuplot's own window, or matplotlib's). It never writes a file.
- **Save plot...** (Ctrl+Shift+S) asks for file name and format: **PDF**,
  **PNG**, **PGF** (LaTeX, always made with matplotlib) or a **gnuplot
  script** (`.gp`, with its data file `.csv` beside it). Exactly the chosen
  file is written; it proposes the last folder, format and name. With
  *Multiple plots* and gnuplot, PDF/PNG give one file per spectrum, named
  after the spectrum, in the chosen folder.
- **Export** holds the data exports (see below).

**Plot settings...** (button in *Display*, or **Settings > Plot settings...**)
holds the rest of the plot's look, in tabs:

| Tab | Settings |
|---|---|
| Graph | title, x/y offsets per spectrum; **legend** (show, placement, frame, font size); **font** (gnuplot only) and **font size**; **line width**; **size of saved plots** (width × height in cm or inch; PNG at 100 pixels per inch) |
| Axes | axis label visibility and colours, the **Second x axis** (a second unit on top: channels, keV, wavelength, ...), the **Second y axis** (own spectra with range, log scale, label — or a conversion of y1, see below) |
| Frame & ticks | border width and colour, transparency, x/y tics, log x |
| Engine | **Plot engine** (gnuplot, the default, or matplotlib) for *Show plot* and *Save plot...*; the **matplotlib style** (*gnuplot look* or *Modern*, see below); the matplotlib/PGF settings (TeX system, Use LaTeX for text, font family, preamble) |
| Custom gnuplot | *Custom commands* (sent to gnuplot unchanged and last, so they win; leave out an own `set encoding`) and a comment |
| Nuclide data | the nuclide database (see *Decay correction*) |

Blank style fields keep the engine's own default, so an older configuration
draws exactly as before. Fields that do not apply to the chosen engine are
greyed out. **Reset tab to defaults** sets the fields of one tab back (applied
with OK). The live preview is drawn with gnuplot (without gnuplot with
matplotlib) and shows legend, fonts and line width; the size applies to
saved files.
Title, labels and legend texts appear literally (also `\` and quotes), so
gnuplot escapes such as `\n` or octal escapes no longer work there;
sub-/superscript with `_ ^ { }` still works.

Invalid fields turn **red**; plotSPE still tries the action.

**matplotlib style** (*Plot settings > Engine*, active only with the
matplotlib engine): the *gnuplot look* draws like the gnuplot plots;
*Modern* draws open axes, a light grid behind the data (when Grid is on),
minor ticks, a legend without frame, the ROIs also as light bands and a
modern sans-serif typeface (Lato where installed). PDF and PNG are written
exactly as the window shows them.
Switching the engine to matplotlib selects *Modern* as long as you have not
chosen a style; a style you chose stays when you switch the engine back and
forth. Older configurations keep the gnuplot look. What you set on the
*Graph* tab (line width, legend frame, font size, size) wins over the style;
colours, ranges, axes, ROI display and the LaTeX/PGF settings work the same
in both. The preview's title shows it, e.g. "plots with matplotlib (modern
style)". A PGF saved while gnuplot is the engine keeps the gnuplot look.

### Second y axis as a conversion of y1

The second y axis can show spectra of its own (the **y1 | y2** toggle per
row) or a **conversion of the first axis** — the same heights in another
quantity, say counts on the left and activity on the right. Choose it in
*Plot settings › Axes › Second y axis › Shows*:

- **Factor and offset:** y2 = a · y + b (a ≠ 0; negative a gives a falling
  axis). Example: a count rate in 1/s on y1 and an activity on y2 with
  efficiency 2 % and emission probability 85 %: a = 1/(0.02 · 0.85) = 58.8,
  b = 0.
- **Formula:** a function of `y`, e.g. `7*sqrt(y)/sin(y)` — `+ - * /`, `^`
  for powers, brackets, a decimal point or comma, `pi`, `e` and `sqrt exp ln
  log log10 sin cos tan asin acos atan sinh cosh tanh abs` (`log` is the
  natural logarithm). Nothing else is accepted, and nothing is run.

**Presets** — without a formula:

- **Preset: count rate of y1:** y2 = y / t_live of the first plotted
  spectrum ("Count rate [1/s]"); factor 1 when y1 shows counts per second
  already (*Divide by livetime*).
- **Preset: activity of y1:** y2 = y / (t_live · ε · I_γ) of **one** gamma
  line ("Activity [Bq]", or kBq/MBq). I_γ is a number — in % or as a
  fraction, as chosen beside the field — or a line from the nuclide library
  (nuclide and line also give its energy E). ε is a number or is read from the
  efficiency curve of the first spectrum at E (a hint if E lies outside the
  curve's range). plotSPE sees what y1 shows and applies only the rest: no
  live time when y1 is per second, no ε when y1 is divided by the efficiency
  already at the line (outside its range a curve divides by the extrapolated
  ε — hint "ε extrapolated at the line"; only with *leave the counts
  undivided* is ε applied to a line outside, with a hint). An I_γ below 1 % gets the hint
  "meant … %?". The axis holds for the chosen line only, and for the first plotted
  spectrum (a hint when others have another live time). Example (example
  values): 250 s, ε = 0.02, I_γ = 80 %: 1000 counts are 250 Bq.

The axis follows y1 (its range and log scale come from y1; the y2 range
fields are greyed out); every spectrum is drawn on y1 and the y1 | y2 toggles
are greyed out — what a row is set to is kept for *Own spectra*. **Automatic
label** writes the conversion as the y2 label (e.g. "0.5·y + 3"); without it
the *Y2 label* text is used. Ticks are round values of the conversion, each at
the height it belongs to; they follow zooming.

A formula must rise or fall throughout the y range of the plot.
`7*sqrt(y)/sin(y)` on y = 1 … 3 does not (it falls until y ≈ 1.17, then
rises), and on 1 … 4 it has a pole at π. The check under the field says so
while you type, and the plot is drawn without the second axis with a note in
the status bar — narrow the y range (e.g. 1.2 … 3). Where the formula is not
defined (`sqrt(y)` below 0) there are simply no ticks. Own *Custom commands*
that set up the y axis (`set yrange`, `set logscale y`, …) switch the
conversion off, with a note. Details: the manual, chapter *Energy calibration
› Second y axis as a conversion* and *› Presets of the second y axis*.

## Exporting data

**Output > Export data** and the **Export** button of the preview toolbar
work on all enabled spectra:

- **csv** — channel, energy, counts, corrected counts (UTF-8; in Excel open
  via *Data > From Text/CSV*).
- **xlsx workbook** — one workbook per spectrum that computes with formulas
  (in LibreOffice press Ctrl+Shift+F9 once).
- **HDTV** — one-column ASCII for HDTV.
- **ROI report (raw counts)** — gross counts in the ROIs stored in the files.
- **Show metadata...** (also **Spectra > Show metadata...**) — header fields,
  ROIs, times and the file system's data; *Save to file...*.

The gnuplot script is a plot file: **Output > Save gnuplot script (.gp)**.

## Combining and converting spectra (Spectra menu)

- **Add up** — channel by channel; live and real time are added; ROIs merged.
- **Subtract** — the others from the first (background subtraction), scaled
  to the measurement time; you choose whether negative counts are kept.
- **Add up (energy-aligned)** / **Subtract (energy-aligned)** — further
  spectra are first resampled onto the energy grid of the first one. Plain
  Add up/Subtract warn when the calibrations differ.
- **Rebin...** — combine n adjacent channels, calibration transformed.
- **Convert .chn to .spe...** / **Convert .spe to .chn...** — next to each
  file; existing files are never overwritten.

Results are new `.spe` files named after the output name (the last name used in *Save plot...*, or the *File name* in *Settings > Automation at start...*); each spectrum is divided by its own efficiency
first (with efficiency 1 nothing changes).

## Calibration and efficiency

**Analysis > Energy calibration...** fits an energy calibration (degree
1–3) for one spectrum from ROI centroids, manual channel/energy pairs or
nuclide suggestions. It is applied as an override; the file itself is never
changed. Calibration lists can be exported and imported (HDTV format).

**Analysis > Efficiency curve...** fits a log-log efficiency curve from
manual points, a CSV file or ROI net areas, for *this spectrum* or as the
*shared* curve.

Each spectrum row has an **Efficiency** value and a **ε | ε(E)** toggle:
scalar (divide by the value) or curve (divide channel by channel by the
spectrum's own curve, else the shared one). *Efficiency for new spectra* and
**Apply to all** set it for all rows. *Divide by livetime* shows count rates.

**Shared curve** (box *Analysis*, also in the efficiency dialog) chooses the
shared curve: the fitted one or a built-in preset — **Danieles efficiency**
(Ge(Li) detector, 12 lines 121.78–1408 keV, log-log degree 2; outside that
range see below). Choose it, set *Curve* and press **Apply
to all**. It is stored with its coefficients; on the command line:
`--efficiency-preset daniele`.

**Outside the curve's range** (efficiency dialog, below the curve preview;
key `eff_outside`) decides what a channel outside the energy range of its
curve gets: *extrapolate ε (marked in the plot)* (default, also for older
configurations) divides by the curve continued beyond its range as long as ε
stays between a tenth of the curve's smallest ε in its range and 100 times
its largest, at most 1 (otherwise the channel is left empty) — the plot
shades these ranges grey with a small "ε extrapolated", the status bar (in
the automation the console) names spectra and ranges, the CSV head line and
the xlsx column "Efficiency note" mark the channels; *leave the counts
undivided* is the behaviour before (a jump of the unit at the limit); *do not
show* draws nothing outside and leaves those cells empty. An empty channel
counts 0 in Add/Subtract and the ROI raw sums — both say so (Add/Subtract: how
many channels with counts went in as 0; the ROI report: the empty channels of
each ROI, a ROI wholly outside the curve by name).

## ROIs and peaks

With **Display ROI** on, the ROIs of the files are coloured in the plot and
the **ROI analysis** table lists Gross, Bkg, Net, σ and Net/ε per ROI, your
user ROIs included (background: linear from the first/last 3 channels).
Click a row to highlight the ROI. Your user ROIs are shaded in the gnuplot
plot whether Display ROI is on or off (matplotlib does not draw them).
User ROIs come from Insert/I, F2 marking or **Analysis > Find peaks
(add ROIs)**; **Analysis > Apply user ROIs to all loaded spectra** (or the
button *Apply user ROIs to all*) copies them, **Analysis > Clear user ROIs
(on all)** removes them.

**ROIs per spectrum.** The **ROI** checkbox of a row decides whether that
spectrum's ROIs are coloured in the plot — e.g. only on the measurement, not
on the background — in the preview, *Show plot*, *Save plot* (every format)
and *Auto plot*. **Display ROI** stays the main switch: off, no spectrum's
ROIs are coloured. Right-click the *Spectra* list for **Show ROIs of all
spectra** / **Hide ROIs of all spectra**. The ROI analysis still lists the
ROIs of a switched-off spectrum, greyed out (the evaluation does not depend
on the colouring). The switch is saved with the configuration and sessions;
an older configuration shows every spectrum's ROIs as before.

**Analysis > Fit peak at marker...** fits Gaussian(s) around the marker and shows
centroid, net area and FWHM (channels and keV).

## Decay correction

**Analysis > Activity / count rate at time...** (Ctrl+T), the button above the
ROI analysis, a double-click on an ROI row or the button in the peak-fit
dialog opens the decay dialog for one peak. It needs the measurement time
stamp (from the file, editable; start or end), a nuclide (suggested from the
library, any library nuclide or *Custom...*) and the efficiency. It gives
count rate and activity (Bq) at start, end and any target time, with
uncertainties. *Save* stores the assignment per spectrum.

### Nuclide data

The nuclide library (half-lives and gamma lines of 20 common calibration and
check sources: gamma lines of at least 0.5 % per decay, X-rays excluded) comes
from **NucDB**, the nuclide database shared by the NucOffice tools. The result
of the decay dialog, the tooltips of its line lists and the *Info* sheet of an
Excel workbook with decay columns name the source of each value.

- **Settings > Plot settings... > Nuclide database** chooses the database:
  empty (*Automatic*) uses a NucOffice data folder if there is one, else the
  database that comes with plotSPE; *Browse...* picks another NucDB folder
  (one that contains `manifest.json`, e.g. a local database). The change
  applies at once; the status bar says which database is in use.
- **Help > About** shows the database in use (folder, data version) and the
  source credit — next to the program version, the licence, the gnuplot
  version and where the documentation is.
- If the chosen database cannot be used (wrong folder, a newer format,
  damaged file), plotSPE still starts: the status bar says why, the nuclide
  lists are empty, and *Custom...* in the decay dialog still works.
- Own lines or half-lives other NucOffice tools put into the shared NucDB user
  database appear when you switch back to the plotSPE window.

### Nuclide library

**Analysis > Nuclide library...** chooses which nuclides plotSPE offers (ROI
card, decay dialog, energy calibration). The left list holds every NucDB
nuclide with a half-life of at least 1 s; search by name or element (*Co-60*,
*60Co*, *cobalt*). *Add →* / *← Remove* (or a double-click) change the
library, *Reset to default* brings back the 20 nuclides plotSPE always had (an
empty library is not accepted).
A nuclide you add gets its chain (e.g. Rn-222: Ra-226 chain) or none. The
library is saved in plotConfig.json (key *nuclide_library*) and is also used
by the automation; an older configuration without it uses the 20.

Entries of the shared NucDB user database are marked *own entry* (a nuclide
created e.g. in ActivityPartitioner) or *own half-life*. For the selected
nuclide the dialog lists its own lines (*Remove own line...*) and can store an
own half-life — typed with its unit, e.g. *1925.3(3) d*, or as a decay
constant (*2.9e-6 1/s*).

### Possible nuclides and adding a peak to a nuclide

The ROI card (double-click an ROI in the preview) lists the **possible
nuclides** of a calibrated ROI: NucDB lines of the library nuclides within
2 keV, best match first — decay lines with their intensity, **single/double
escape** peaks (e.g. 2103/1592 keV of the 2614-keV line of Tl-208) and the
special lines 511 keV, 1022 keV and the Pb X-rays of the shielding. The
tooltip names the source. The automatic assignment of the decay dialog stays
as it was (exactly one library line within 2 keV).

**Add peak to nuclide...** (button in the ROI card; *Peak to nuclide...* above
the ROI analysis for the selected ROI) stores a peak you found as an own line
of a nuclide: nuclide (type to search; the list proposes the possible
nuclides), energy ± σ (from a Gaussian fit of the ROI, else its centroid —
always in keV, so the spectrum needs an energy calibration: for an
uncalibrated spectrum, e.g. a .chn without calibration that is shown with
energy = channel, the card says *uncalibrated*, proposes no nuclides and the
button is off), intensity in %
(optional) and a note (*plotSPE, <spectrum>*). It is written only after you
confirm, into the **shared** NucDB user database: every NucDB tool sees it,
marked *own entry*. A second line at the same energy (±1 eV) replaces the
first. A line without intensity is not offered in the decay dialog (it needs
one; the dialog says so). If another program is writing the database at that
moment, plotSPE asks you to try again.

Nuclide data: NucDB, after ENSDF (IAEA LiveChart of Nuclides), NUBASE2020,
AME2020 and ENDF/B-VIII.1 (NNDC). Each source has its own terms; CC BY 4.0
covers only NucDB's own share. plotSPE ships no nuclide data of its own: a
line names the source its database gives. A local NucDB database may hold data
of a source that must not be passed on; its citation, when the database stores
one, is shown with the line (tooltip, decay dialog, Excel export).

## Batch evaluation

**Analysis > Batch evaluation...** evaluates all ticked spectra into one
table:

- **Peaks at target energies** — list the energies (keV); per spectrum and
  energy the closest peak within the tolerance is fitted (centroid, FWHM, fit
  area) and its counts are summed (gross, background, net ± σ, rates per
  second of live time). A row may have its own tolerance; empty = the
  tolerance for all.
- **ROIs of the files** — every ROI stored in a file: raw counts, and the
  peaks found inside it.

Set the expected FWHM, the search threshold and the evaluation width
(± FWHM), choose *Text* or *Excel*, then **Evaluate...**: choose where the
table goes (proposed: `batch_eval_<date-time>` next to the first spectrum);
the status bar counts the spectra; afterwards the dialog shows the rows and
how many peaks/ROIs were found and not found. The settings are stored and are
what the automation modes *Auto peak evaluation* / *Auto ROI evaluation* use.
A `.chn` without an energy calibration is listed as *uncalibrated - skipped*
in peak mode (its energies would be channel numbers); a spectrum that cannot
be read gets a row *unreadable* — the run always completes. The definitions
(gross, net, σ) are in the head of the table.

## Automation

Choose an action in **Settings > Automation at start...**: the dialog explains
the chosen action and holds the **File name** (without extension) of what
automation writes and the **Auto plot output** (interactive window, PDF, PNG,
PGF). Then **close plotSPE** (this saves the choice) and then start plotSPE with files: drag
`.spe`/`.chn` files onto the program icon. The action runs without the window
and the program exits (an interactive plot stays open). Started without files,
plotSPE opens as usual. A `.json` configuration dragged along brings its own
action and settings for that run; nothing is saved. Automation runs only via
the executable or `python plotSPE.py`, not `python -m plotspe.gui_modern`.
While an action is set, the status bar shows it (its tooltip has the
explanation; a click opens the dialog). To switch automation off, choose *No automation* and close
plotSPE.

Every important action of the menus can run this way; the dialog lists the
modes in groups. Modes marked *parameter* show their fields in the dialog
(**Parameters of the action**); the window uses the same values when you do
the action by hand.

| Group | Mode | What it does |
|---|---|---|
| | No automation | the window opens as usual |
| Plot | Auto plot | plots with the stored settings to the *Auto plot output* |
| Plot | Auto gp-export | writes the gnuplot script + data |
| Combine spectra | Auto add | adds the spectra |
| Combine spectra | Auto subtract (>= 0) | subtracts, negative counts set to 0 |
| Combine spectra | Auto subtract (neg. allowed) | subtracts, negative counts kept |
| Combine spectra | Auto add (energy-aligned) | energy-aligned add |
| Combine spectra | Auto subtract (energy-aligned, >= 0) | energy-aligned subtract, negatives set to 0 |
| Combine spectra | Auto subtract (energy-aligned, neg. allowed) | energy-aligned subtract, negatives kept |
| Combine spectra | Auto rebin | each spectrum rebinned into `<name>_rebin<factor>.spe` next to it. *Parameter:* **Rebin factor** (required; *Spectra > Rebin...* remembers its last one) |
| Convert | Auto spe/chn convert | each `.spe` → `.chn`, each `.chn` → `.spe`, next to the file (mixed files and folders: all `.spe`/`.chn` directly in them) |
| Convert | Auto apply energy calibration | each spectrum with a calibration applied in *Analysis > Energy calibration...* is written with it as `<name>_cal.spe` next to it; the others are named and skipped |
| Evaluate | Auto ROI count | ROI raw count report |
| Evaluate | Auto peak evaluation | batch evaluation at the target energies — one table `batch_eval_<date-time>` (see *Batch evaluation*; a folder: all spectra in it) |
| Evaluate | Auto ROI evaluation | batch evaluation of the ROIs stored in the files (gross, net, rates) — one table (a folder: all spectra in it) |
| Evaluate | Auto find peaks | one peak list `peaks_<date-time>.txt` next to the first spectrum: channel, energy and ROI of every peak. *Parameters:* **Peak search threshold** (empty = 3) and **Expected peak FWHM** in channels (empty = 4) — *Analysis > Find peaks* uses them too |
| Evaluate | Auto decay correction | one table `decay_<date-time>.txt`: count rate and activity of every ROI with a known nuclide (assigned in the decay dialog, or unambiguous) at the start and at the target time. *Parameter:* **Target time** `YYYY-MM-DD HH:MM:SS` — used for spectra without their own target (the decay dialog stores its last one here) |
| Export | Auto spe-to-csv | csv export (with efficiency/time-corrected counts) |
| Export | Auto to xlsx | xlsx export |
| Export | Auto to HDTV | HDTV export |
| Export | Auto metadata export | writes the metadata |

A required parameter that is missing or unusable: nothing is written and the
console says why. No mode ever overwrites a file (a number is appended), and
every written file is printed. The console speaks the language chosen in
**View > Language** (that of a `.json` dragged along, if it has one; else
the environment variable `PLOTSPE_LANG`; else English); the files written
are the same in every language.

The n-th file takes the n-th stored spectrum row as template (colour, label,
efficiency).

Every file counts once: given twice, or on its own and again through its
folder, it is used at its first place (a subtract never takes a spectrum from
itself); a `.chn` beside its `.spe` of the same measurement counts as that
`.spe`. Without a screen (e.g. over ssh) *Auto plot* to the window writes a
PNG file instead and names it. An unknown mode does nothing and says so.

**Converting.** *Auto spe/chn convert* turns every `.spe` into a `.chn` and
every `.chn` into a `.spe` — the direction follows each file's extension, so
`.spe` and `.chn` files (and folders) may be dragged together. An existing
file is never overwritten; the summary lists every file (what a `.chn` cannot
hold, files that were skipped, other files that were left alone). A
configuration with the former modes *Auto chn-to-spe* or *Auto spe-to-chn*
runs as this mode and is saved with the new name.

**Batch evaluation.** *Auto peak evaluation* and *Auto ROI evaluation* use the
settings of **Analysis > Batch evaluation...** (or the `batch_eval` part of a
`.json` dragged along) and write ONE table `batch_eval_<YYYYMMDD-HHMM>.txt`
(or `.xlsx`) next to the first spectrum; a second run in the same minute adds
`_2`, `_3`, ... Its path is printed. Without target energies the peak
evaluation writes nothing and says so.

## Command line

Without the window, every automation action is also a command of its own
(`plotspe`, or `python -m plotspe` in the program folder), with its
parameters as options — nothing has to be set in *Settings > Automation at
start...*:

```
plotspe add a.spe b.spe -o sum
plotspe rebin measurements/ --factor 4
plotspe evaluate peaks measurements/ --energies 661.7,1332.5
```

`plotspe --help` lists the commands, `plotspe <command> --help` their
options. The program's default settings are used (`--config file.json` takes
those of a configuration). Nothing is overwritten, every written file is
printed; a missing parameter writes nothing (exit code 2). Help, messages
and errors come in English or German: `plotspe --lang de ...` (else the
key `language` of the `--config` file, else the environment variable
`PLOTSPE_LANG`, else English). `plotspe-gui` opens this window. More:
README, section *Command line*.

## Configuration and sessions

All settings are saved to **`plotConfig.json`** next to the program when the
window is closed (written atomically; a damaged file is kept aside as
`plotConfig.corrupt-....json`). Delete it to start from defaults.

There are three ways to keep a state:

- **File > Configuration > Save as default (plotConfig.json)** saves at once
  what the next start begins with.
- **File > Configuration > Save configuration as...** writes a template
  `.json` (spectra, settings, user ROIs, calibrations, efficiencies) without
  touching `plotConfig.json`. **File > Configuration > Load configuration...**
  or dropping a `.json` applies one; the previous state is kept as
  `plotConfig.previous.json`.
- **File > Save session...** (Ctrl+S) / **Open session...** (Ctrl+L) store
  named snapshots inside `plotConfig.json`.

**View** switches between dark and light theme or follows the operating
system (**System theme**: dark or light as the system is set, also when it
changes while plotSPE runs; where the system does not say, dark). Dark stays
the default. **View > Language**
between English and Deutsch (German) — at once, kept for the next start.
Menus, dialogs, the status bar and the messages follow; the files plotSPE
writes are the same in every language. This guide in German:
`docs/user-guide.de.md`.

**Help > Quick guide** (F1) shows this guide in the language of the window.
**Help > Documentation** opens the detailed handbook (German, with the
formulas) in your browser; it is built once with
`python docs/handbuch/bauen.py` — until then the entry says so.

## File formats

| Format | Read | Written by |
|---|---|---|
| `.spe` (Maestro ASCII) | yes | Add up, Subtract, Rebin, Convert .chn to .spe |
| `.chn` (ORTEC binary) | yes | Convert .spe to .chn (ROIs and presets are lost) |
| `.json` (configuration) | yes | Save configuration as..., plotConfig.json |
| `.csv` | — | Export data > csv (UTF-8, no BOM) |
| `.xlsx` | — | Export data > xlsx workbook |
| HDTV `.txt` | — | Export data > HDTV |
| `.gp` + data | — | Save plot... / Save gnuplot script (.gp) |
| `.pdf`, `.png`, `.pgf` | — | Save plot... |

More detail: `README.md` in the program folder or repository.
