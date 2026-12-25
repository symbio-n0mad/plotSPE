# plotSPE.py — Code Map & Refactor Reference

> Dense reference distilled from a full three-lens analysis of the original
> `plotSPE.py` (v3.1.1, 4017 lines). Drives the refactor into a modular package.
> Line numbers refer to the **original** single-file `plotSPE.py` (v3.1.1).

## 1. What the app is

tkinter + gnuplot desktop app to process and plot Maestro/GammaVision `.spe`
gamma-spectrum files. (Today: a PySide6 program, packaged for Windows, macOS and
Linux with Python but without gnuplot — gnuplot is optional since A056, and
without it matplotlib draws the preview and the plots, A057:
`plotspe/core/plot_engine.py`.) Author: Sebastian; licence GPL-3.0-or-later (`LICENSE`).
Contains Ben Schneider's pyGnuplot `gp` class (MIT, see `NOTICE`). Program
packages also carry `licenses/` (third-party licences, collected by
`packaging/collect_licenses.py`, A054; since A055 also the system libraries
of the build and Qt's third-party components, `packaging/qt_third_party.py`).

## 2. The core problem

- The entire GUI **and** most processing logic live inside one ~2560-line
  `main()` (starts L1455) as nested closures that read tkinter widgets directly.
- Reusable algorithms are split across two zones:
  - **Zone A (module top level, ~L585–1447):** standalone functions, lift as-is.
  - **Zone B (nested in `main()`, ~L1467–2707):** real add/subtract/export/plot
    workflows are closures reading `widgets`, `widgets_extra`, `config2`,
    `eff_var`, `title_var`… → must be untangled: extract pure computation,
    inject plain args.
- **Dual source-of-truth trap:** main-window fields are read live from tk vars;
  advanced-settings fields are read from the `config2[0]` dict (only updated when
  the settings dialog's Apply/Okay runs). The shared core must expose ONE state
  object both GUIs read/write.

## 3. Target structure

```
plotspe/
  core/
    spe.py            # parse_file, parse_meta, parse_text_file, find_roi, is_utf8 + Spectrum dataclass
    textspec.py       # A045: text spectra (one count per line, times in # comments, <name>_par / <name>_cal calibration) -> .spe lines in memory
    roi.py            # prepend/trim_roi_list, merge_intervals, parse_and_merge_intervals, sum_values_by_ranges
    spectrum_math.py  # divide-by-efficy/livetime, add_to_list_elements, negative-clamp, add/subtract algos
    efficiency.py     # log-log efficiency curve (fit, band, per-channel vector); A062: channel_efficiency - outside the range extrapolate (bound relative to the curve: smallest eps/10 … min(1, 100·largest)) / raw / hide, EMPTY
    export.py         # save_output_file, csv core, csv_to_xlsx (unused since A007), HDTV core, metadata strings, ensure_unique_filename
    xlsx_export.py    # A007: Excel workbook of formulas per spectrum (Parameters/Spectrum/ROIs/Info), atomic save
    batch_eval.py     # A023: batch evaluation of peaks (target energies) and file ROIs over many spectra, text/xlsx table; A024: config key batch_eval (settings_from_config/config_of), run_batch (one batch_eval_<time> file)
    decay.py          # A008: decay correction - rate/activity at any time, sigma, $DATE_MEA, stored assignment shapes; time units via nucdb.units (A025)
    nuclides.py       # gamma-line library from NucDB (package nucdb, A025): LIBRARY/CHAIN, selection rule, errors, sources; line matching, assign_line, suggest_calibration
    zoom.py           # A014: preview wheel zoom - window about the pointer (lin/log), minimum width, y full scale
    axis_transform.py # A059: second y axis as a conversion of y1 - safe formula parser, Y2Scale/Y2Axis (monotony, inverse), y2_tics, y_extent
    y2_presets.py    # A060: presets of that conversion - count rate y/t_live, activity y/(t_live·eps·I_gamma) of one line
    gnuplot_script.py # get_gnuplot_command, generate_plots_with_counts, make_plotlines fragment builder (pure)
    gnuplot_backend.py# slim gp replacement (c/save + m_str, OS-aware launch)
    plot_engine.py    # A057: which engine draws - the chosen one, or matplotlib for a missing gnuplot (setting kept)
    mpl_backend.py    # matplotlib engine (pdf/png/pgf, window); A057: render_preview = the live preview without gnuplot
    config.py         # load/save + schema model
  gui_tk/             # existing GUI, refactored to call core
  gui_modern/         # new PySide6 GUI (additive, via toggle button)
                      #   batch_eval_ui.py: Analysis > Batch evaluation… dialog (A024)
  __main__.py         # entry, arg handling, automation dispatch
```

## 4. `parse_file()` return-list schema (L942–997) — the de-facto data model

Positional list indexed by magic number across the whole app. Replace with a
dataclass. Layout:

| idx | content |
|----|---------|
| 0 | filepath |
| 1 | basename (no ext) |
| 2 | `$MEAS_TIM` line (`"<live> <real>"`) |
| 3 | `$DATA` header line (`"0 N"`) |
| 4 | data-start line index |
| 5 | 2 lines after `$PRESETS` |
| 6 | `$ENER_FIT` line (calibration fallback) |
| 7 | 2 lines after `$MCA_CAL` (primary calibration `E=k0+k1·ch+k2·ch²` via `[7][1].split()`) |
| 8 | 2 lines after `$SHAPE_CAL` |
| 9 | counts list (strings, channel 0..N) |
| 10 | all lines BEFORE data block (mutated by save/add/subtract) |
| 11 | all lines AFTER data block (mutated by save/add/subtract) |

`.spe` fields parsed: `$SPEC_ID`, `$SPEC_REM`, `$DATE_MEA`, `$MEAS_TIM`,
`$DATA`, `$PRESETS`, `$ENER_FIT`, `$MCA_CAL`, `$SHAPE_CAL`, `$ROI`, literal
`"Live Time"`. Two parsers exist: `parse_file` (positional) and
`parse_text_file`/`parse_meta` (marker state-machine).

## 5. Config schema (persisted as JSON `{config1, config2}`)

**config1** — per-file rows (`DEFAULT_CONFIG` L526–534), 100 dicts:
`file_path` (str), `button_color` (hex/None→random), `dropdown_value`
(`line/dashed/dotted/dashdotted/dotdotdashed`→dashtype 1..5), `small_text`
(legend label).

**config2** — global settings (`EXTRA_CONFIG` L536–582), single dict `config2[0]`.
Keys: `xlabel/x2label`, `xrange1/2`, `ylabel/y2label`, `yrange1/2`, `gridcheck`,
`logcheck`, `logx`, `xtics/ytics`, `showx1/showy1/showx2/showy2`, `plotstyle`
(Standard/Standard filled/Steps/Filled steps/Impulses/Surprise), `outputradio`
(pdf/png/interactive window), `plotway` (Single/Multiple × energy/channels),
`outputname`, `displayroi`, `roicolor` (hex/None→random), `bordercolor`,
`x1color/y1color/x2color/y2color` (xcolor/ycolor unused), `transparency`,
`eff_var`, `title_var`, `key_placement` (17 options), `borderwidth`,
`file_count` (files/window, applied next start), `offset_var` (y-offset/spectrum),
`divliv_var` (count rate), `automation_var`, `customcommands`, `comment_var`.
Legacy/unused: `trans_var`, `border_var`.

## 6. Mutable globals to eliminate (Phase 1)

| global | def | role | fix |
|--------|-----|------|-----|
| `livet`, `realt` | L42–43 | covert channel add/subtract → save_output_file | return values / params |
| `exportGPfile` | L44 | mode switch in try_plotgo (send vs collect cmds) | parameter / return shape |
| `tmp_file` | L522 | data-file path; reassigned in export_gp and left as bare `"tmp.dat"` (path bug) | explicit path arg |
| `file_choose_lines` | L28 | rows; used at import (100) but reassigned at runtime from config | decouple import-const from config count |

## 7. `gp` class replacement (L47–221) — tiny surface

Only **two methods are ever called**: `c(command)` (write+flush a line) and
`save(data, filename)` (transpose columns via `m_str` → whitespace file, L2583).
Call sites: L2583 (save), L2586/2636/2648-2665/2672/3562 (c). Everything else
(`r/a/enqueue_std/plot/fit/fit2d/get_variables/empty_plot/ps/pdf/quit`) is
**unused**. `ps`/`pdf` reference `self.default_term` which is never set → latent
AttributeError; do NOT carry into replacement. Instance `plo = gp()` created L1461,
never quit. Launch (L59): `Popen([gnuplot_path], stdin/stderr/stdout=PIPE,
bufsize=1, universal_newlines=True)`. gnuplot path: Windows → bundled
`_MEIPASS/gnuplot/bin/gnuplot.exe`; else → `"gnuplot"` on PATH.

## 8. Bug list → Phase 2 (all to be fixed, each test-covered)

Red-highlight (false positives on valid input):
1. **xrange/yrange** use `str.isnumeric()` (L1552/1555, bound 3812–3815) → rejects
   negatives, decimals, `+`, `1e3`, spaces, locale comma `12,5`. Most common.
2. **efficiency** clamped `0≤x≤1` (L1575/1578, bound 3811) but efficiency is a
   **divisor**, legitimately >1. Wrong rule (copied from transparency).
3. **file path** `is_utf8` (L3674–3676) flags latin-1/cp1252 `.Spe` and
   not-yet-existing paths red though they load fine.

Other bugs:
4. **y1/y2 color swap** on save (settings on_closing L2790–2793 & just_save
   L2817–2820) — y1↔y2 crossed.
5. **offset `int()` truncation** (`add_to_list_elements` L1229) → non-integer
   `offset_var` truncated to 0; y-offset feature broken for fractional values.
6. **`divide_nested_lists_by_efficy`** (L1181) no `/0` guard (other two have it).
7. **tautological title guard** (L2467) `!= "" or != " "` always True → `unset
   title` unreachable.
8. **`is_utf8`** (L1441) bare except falls through returning `None` not `False`.
9. **`tmp_file` reset** (`export_gp` L2158) set to bare `"tmp.dat"`, loses
   `app_path` prefix.
10. **subtract realt** (L2085) author-acknowledged wrong (`realt=livetime`).
11. **`number1_entry` bound to `title_var`** not `number1_var` (L2845); `on_closing`
    copies stale `number1_var` into title (L2772) → can wipe title. Settings Cancel
    is non-atomic (color/title edits persist).
12. `parse_file` count read off-by-one risk (L985) — verify against golden fixture.

Dead code to drop: `gp_script_list2` (L226), commented `handle_arguments`
(L631–662), `create_executable` (L1128), `export_csv` dup (L1916), `zzz` (L3618),
commented `csv_to_xlsx` (L1250), `modify_list_of_lists` (L1079), `ON_POSIX`,
`find_roi_index` (no live caller). Mixed tab/space indentation to unify.

## 9. Automation (headless via CLI args, `handle_dropdown_selection` L1477)

`.spe`/`.sep` args → `config1[i].file_path`; `automation_var` modes: No automation,
Auto plot, Auto gp-export, Auto ROI count, Auto add, Auto subtract (≥0),
Auto subtract (neg. allowed), Auto spe-to-csv, Auto to xlsx, Auto to HDTV,
Auto metadata export, Auto peak evaluation, Auto ROI evaluation (A024, the
batch evaluation), Auto spe/chn convert (A024: one mode for both directions,
the former Auto chn-to-spe / Auto spe-to-chn of a config run as it; the
every mode takes a folder argument since A048, without plotSPE's own HDTV exports beside their source), Auto add (energy-aligned), Auto
subtract (energy-aligned, >= 0), Auto subtract (energy-aligned, neg. allowed)
(A021). All (except interactive Auto plot) run headless then
`sys.exit()` → config NOT saved in automation runs. Overflow (>file_choose_lines
files) spawns a new process (`handle_arguments` L610). **`Auto gp-export` writes
the full gnuplot command list to a `.gp` file → this is the golden reference for
verifying the plotting refactor byte-for-byte.**

## 10. Preserve verbatim

Help/license/easter-egg block (removed in A032; the help is now
`docs/user-guide.md`): `open_help_window` L3019–3615 (multilingual
`help_texts` L3061–3537, the old `licence` text L3210, easter-egg mechanics). Packaging:
`app_path`/`CONFIG_FILE`/`tmp_file` next to exe (frozen) or script (dev);
`sys._MEIPASS` for bundled gnuplot; PyInstaller `.bat` builds live in the
distributed `WindowsExecutable` folder (not in repo).

## 11. Safety net (Phase 0)

Golden/characterization tests first: pure functions (roi merge, intervals,
divide_*, generate_plots_with_counts, get_gnuplot_command, process_nested_list,
prepend/trim round-trip, negative-clamp) + a `parse_file` snapshot against a real
`.spe` fixture + captured `.gp` references. Refactor must keep all green and `.gp`
byte-identical.
