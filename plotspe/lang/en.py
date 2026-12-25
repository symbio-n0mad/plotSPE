"""English texts of the user interface (A039) — the reference language
and the default.

Every key here must exist in every other language (plotspe/lang/de.py),
with the same placeholders. The texts of plotspe/gui_modern/labels.py
(A027-A031) moved here unchanged; their keys are the section prefix
plus the old dict key (labels.ACTIONS['quit'] -> 'action.quit').
"""

TEXTS = {
    # --- Menu titles (labels.MENUS, A027)
    "menu.file": "&File",
    "menu.spectra": "&Spectra",
    "menu.analysis": "&Analysis",
    "menu.output": "&Output",
    "menu.view": "&View",
    "menu.settings": "&Settings",
    "menu.help": "&Help",
    # --- Submenus (labels.SUBMENUS)
    "menu.recent": "Recent files",
    "menu.configuration": "Configuration",
    "menu.export_data": "Export data",
    # --- Menu entries (labels.ACTIONS)
    "action.add_spectra": "Add spectra…",
    "action.open_session": "Open session…",
    "action.save_session": "Save session…",
    "action.load_config": "Load configuration…",
    "action.save_config_as": "Save configuration as…",
    "action.save_default": "Save as default (plotConfig.json)",
    "action.quit": "Quit",
    "action.add": "Add up",
    "action.subtract": "Subtract",
    "action.add_aligned": "Add up (energy-aligned)",
    "action.subtract_aligned": "Subtract (energy-aligned)",
    "action.rebin": "Rebin…",
    "action.convert_chn": "Convert .chn to .spe…",
    "action.convert_spe": "Convert .spe to .chn…",
    "action.metadata": "Show metadata…",
    "action.apply_rois_all": "Apply user ROIs to all loaded spectra",
    "action.clear_rois": "Clear user ROIs",
    "action.clear_rois_all": "Clear user ROIs on all",
    "action.fit_peak": "Fit peak at marker…",
    "action.find_peaks": "Find peaks (add ROIs)",
    "action.decay": "Activity / count rate at time…",
    "action.energy_cal": "Energy calibration…",
    "action.efficiency": "Efficiency curve…",
    "action.nuclide_library": "Nuclide library…",
    "action.batch_eval": "Batch evaluation…",
    "action.show_plot": "Show plot",
    "action.save_plot": "Save plot…",
    "action.export_csv": "csv (channel, energy, counts)…",
    "action.export_xlsx": "xlsx workbook",
    "action.export_hdtv": "HDTV (.spc)",
    "action.roi_report": "ROI report (raw counts)…",
    "action.save_gp": "Save gnuplot script (.gp)",
    "action.dark_theme": "Dark theme",
    "action.light_theme": "Light theme",
    "action.system_theme": "System theme",
    "action.refresh_preview": "Refresh preview",
    "action.auto_refresh": "Auto-refresh preview",
    "action.fullscreen": "Full-screen preview",
    "action.plot_settings": "Plot settings…",
    "action.automation": "Automation at start…",
    "action.quick_guide": "Quick guide",
    "action.documentation": "Documentation",
    "action.about": "About",
    # --- Tooltips of menu entries and buttons (labels.TIPS)
    "tip.add_spectra": (
        "Add .spe/.chn spectra (or a .json configuration) to the list"),
    "tip.open_session": "Replace the working state by a session saved before",
    "tip.save_session": (
        "Store the whole working state (spectra, settings, ROIs, "
        "calibrations) under a name inside plotConfig.json"),
    "tip.load_config": (
        "Apply a .json configuration file (settings and spectrum list)"),
    "tip.save_config_as": (
        "Write settings and spectrum list to a .json file of your choice — a "
        "template to apply later; plotConfig.json is not touched"),
    "tip.save_default": (
        "Store settings and spectrum list in plotSPE's own plotConfig.json — "
        "what the next start begins with"),
    "tip.show_plot": "Open the plot in an interactive window — writes no file",
    "tip.save_plot": (
        "Write the plot to a file: PDF, PNG, PGF (LaTeX) or a gnuplot script"),
    "tip.save_gp": (
        "Write the plot as a gnuplot script (.gp) with its data file (.csv) "
        "to run in gnuplot"),
    "tip.export_data": "Numbers and spectra in other formats",
    "tip.plot_settings": "Title, axes, frame, engine, custom gnuplot commands",
    "tip.nuclide_library": (
        "The nuclides the ROI card, the decay correction and the energy "
        "calibration offer — add any nuclide of NucDB, remove, reset (A026)"),
    "tip.automation": (
        "What happens when plotSPE is started with files as arguments (e.g. "
        "files dropped on the program icon)"),
    "tip.batch_eval": (
        "Evaluate peaks at target energies, or the ROIs stored in the files, "
        "over all ticked spectra — one table as text or Excel (A024)"),
    # --- Status texts of the main window (labels.STATUS)
    "status.automation": "Automation at start",
    "status.preview": "Live preview",
    "status.engine": "plots with %s",
    "status.engine_style": "%s (%s style)",
    "status.engine_stand_in": "%s — gnuplot not found",
    # --- Plot settings > Engine: the matplotlib style (labels.MPL_STYLE, A028)
    "dialog.mpl_style.group": "matplotlib style",
    "dialog.mpl_style.label": "Style",
    "dialog.mpl_style.gnuplot": "gnuplot look",
    "dialog.mpl_style.modern": "Modern",
    "dialog.mpl_style.tip": (
        "How plots of the matplotlib engine look: like the gnuplot plots, or "
        "modern (open axes, light grid behind the data, minor ticks, legend "
        "without frame, ROIs as light bands)"),
    "dialog.mpl_style.hint": (
        "matplotlib engine only. Font size, line width, legend frame and size "
        "set on the Graph tab win over the style; colours, ranges, axes and "
        "the LaTeX settings work the same in both styles."),
    # --- Preview toolbar and main-window buttons (labels.BUTTONS)
    "main.button.refresh": "↻",
    "main.button.auto_refresh": "Auto-refresh",
    "main.button.show_plot": "Show plot",
    "main.button.save_plot": "Save plot…",
    "main.button.export": "Export",
    "main.button.plot_settings": "Plot settings…",
    # --- Spectrum table: ROI switch, context menu (labels.TABLE, A030)
    "main.table.roi_header": "ROI",
    "main.table.roi_header_tip": (
        'Colour the ROIs of each spectrum in the plot — "Display ROI" stays '
        "the main switch"),
    "main.table.roi_tip": (
        "Colour this spectrum's ROIs in the plot (needs \"Display ROI\" on). "
        "The ROI analysis lists them either way."),
    "main.table.show_all_rois": "Show ROIs of all spectra",
    "main.table.show_all_rois_tip": 'Tick "ROI" in every row',
    "main.table.hide_all_rois": "Hide ROIs of all spectra",
    "main.table.hide_all_rois_tip": 'Untick "ROI" in every row',
    "main.table.roi_hidden_note": (
        'Not coloured in the plot: the "ROI" switch of this spectrum is off.'),
    # --- Nuclides, own NucDB lines (labels.NUCLIDES, A026)
    "nuclides.possible": "Possible nuclides",
    "nuclides.possible_tip": (
        "NucDB lines of the library's nuclides near the centroid, with escape "
        "peaks and special lines (511/1022 keV, Pb X-rays); best match first"),
    "nuclides.add_peak": "Add peak to nuclide…",
    "nuclides.add_peak_tip": (
        "Store this peak as an own gamma line of a nuclide in the shared "
        "NucDB user database (asks first)"),
    "nuclides.add_peak_title": "Add peak to nuclide",
    "nuclides.add_peak_short": "Peak to nuclide…",
    "nuclides.add_peak_ok": "Add to NucDB…",
    "nuclides.nuclide": "Nuclide",
    "nuclides.nuclide_tip": (
        "Any NucDB nuclide — type to search; the list starts with the "
        "possible nuclides of the peak"),
    "nuclides.energy": "Energy [keV]",
    "nuclides.energy_sigma": "± σ [keV]",
    "nuclides.intensity": "Intensity [%]",
    "nuclides.intensity_placeholder": "unknown",
    "nuclides.intensity_tip": (
        "Emission probability per decay in percent, e.g. 15.3 or 15.3(4); "
        "empty = unknown"),
    "nuclides.note": "Note",
    "nuclides.from_fit": "from a Gaussian fit of the ROI",
    "nuclides.from_centroid": "the ROI centroid (the fit did not converge)",
    "nuclides.shared": (
        "Stored in the shared NucDB user database: it applies to ALL tools "
        "that use NucDB (plotSPE, ActivityPartitioner, …)."),
    "nuclides.no_intensity": (
        "Without an intensity the line is not offered in the decay correction "
        "(it needs one)."),
    "nuclides.no_calibration": (
        "Add peak to nuclide: the spectrum has no energy calibration — the "
        "nuclide database needs keV."),
    "nuclides.uncalibrated": "— (uncalibrated)",
    "nuclides.uncalibrated_tip": (
        "The spectrum has no energy calibration (energies shown are "
        "channels): no nuclides are proposed. Calibrate it first (Analysis > "
        "Energy calibration…)."),
    "nuclides.no_roi": "No ROI — mark one (Ins) or find peaks first",
    "nuclides.unknown_nuclide": "%s is not a nuclide of the database.",
    "nuclides.bad_number": "%s: not a number.",
    "nuclides.confirm_title": "Shared NucDB user database",
    "nuclides.confirm_add": (
        "Add the line %s to %s in the shared NucDB user database?\n"
        "\n"
        "%s\n"
        "An own line of %s at the same energy (±1 eV) is replaced."),
    "nuclides.confirm_remove": (
        "Remove the own line %.3f keV of %s from the shared NucDB user "
        "database?\n"
        "\n"
        "%s"),
    "nuclides.confirm_half_life": (
        "Store %s as own half-life of %s in the shared NucDB user database? "
        "It overrides the central value.\n"
        "\n"
        "%s"),
    "nuclides.added": "Line %s keV of %s stored in the NucDB user database",
    "nuclides.decay_hidden": (
        "Own NucDB lines without an intensity (%s keV) are not offered — the "
        "decay correction needs one."),
    "nuclides.not_written": "Nothing written.",
    "nuclides.library_title": "Nuclide library",
    "nuclides.search": "Search",
    "nuclides.search_placeholder": "name or element, e.g. Co-60, 60Co, cobalt",
    "nuclides.available": "NucDB nuclides (T½ ≥ 1 s)",
    "nuclides.library": "Library",
    "nuclides.add": "Add →",
    "nuclides.remove": "← Remove",
    "nuclides.reset": "Reset to default",
    "nuclides.reset_tip": "The 20 nuclides plotSPE always had",
    "nuclides.library_empty": (
        "The library cannot be empty — keep at least one nuclide, or use "
        '"Reset to default".'),
    "nuclides.own_entry": "own entry",
    "nuclides.own_half_life": "own half-life",
    "nuclides.not_in_db": "not in the database",
    "nuclides.details": "Selected nuclide",
    "nuclides.chain": "chain %s",
    "nuclides.no_chain": "no chain",
    "nuclides.lines": "%d gamma lines ≥ 0.5 %%",
    "nuclides.own_lines": "Own lines (NucDB user database)",
    "nuclides.own_line_no_intensity": (
        "intensity unknown — not offered in the decay correction"),
    "nuclides.remove_line": "Remove own line…",
    "nuclides.own_half_life_label": "Own half-life",
    "nuclides.own_half_life_placeholder": (
        "e.g. 1925.3(3) d, 65.94 h or a decay constant 2.9e-6 1/s"),
    "nuclides.save_half_life": "Store in user database…",
    "nuclides.half_life_stored": "Own half-life of %s stored",
    "nuclides.line_removed": "Own line %.3f keV of %s removed",
    "nuclides.count": "%d of %d",
    # --- Analysis > Batch evaluation (labels.BATCH_EVAL, A024)
    "dialog.batch_eval.title": "Batch evaluation",
    "dialog.batch_eval.intro": (
        "Evaluates all ticked spectra of the list into ONE table. The "
        'settings are stored and also used by the automation modes "Auto peak '
        'evaluation" and "Auto ROI evaluation".'),
    "dialog.batch_eval.mode": "What is evaluated",
    "dialog.batch_eval.mode_peaks": "Peaks at target energies",
    "dialog.batch_eval.mode_peaks_tip": (
        "Per spectrum and target energy: the closest peak within the "
        "tolerance — Gaussian fit and raw counts"),
    "dialog.batch_eval.mode_rois": "ROIs of the files",
    "dialog.batch_eval.mode_rois_tip": (
        "Every ROI stored in the file ($ROI): raw counts, and the peaks found "
        "inside it"),
    "dialog.batch_eval.targets": "Target energies",
    "dialog.batch_eval.energy": "Energy [keV]",
    "dialog.batch_eval.row_tolerance": "Tolerance [keV]",
    "dialog.batch_eval.row_tolerance_tip": (
        "Optional — empty: the tolerance for all"),
    "dialog.batch_eval.add": "Add",
    "dialog.batch_eval.remove": "Remove",
    "dialog.batch_eval.parameters": "Parameters",
    "dialog.batch_eval.tolerance": "Tolerance [keV]",
    "dialog.batch_eval.tolerance_tip": (
        "A peak is searched within ± this of each target energy (rows with "
        "their own tolerance use theirs)"),
    "dialog.batch_eval.fwhm": "Expected FWHM [keV]",
    "dialog.batch_eval.fwhm_tip": "Width of the peaks the search expects",
    "dialog.batch_eval.threshold": "Search threshold",
    "dialog.batch_eval.threshold_tip": (
        "Significance a search hit needs (in sigma)"),
    "dialog.batch_eval.width": "Evaluation width [± FWHM]",
    "dialog.batch_eval.width_tip": (
        "Peak mode: the counts are summed over centroid ± this many FWHM "
        "(plus the background edge channels)"),
    "dialog.batch_eval.format": "Output",
    "dialog.batch_eval.format_txt": "Text (.txt, tab-separated)",
    "dialog.batch_eval.format_xlsx": "Excel workbook (.xlsx)",
    "dialog.batch_eval.evaluate": "Evaluate…",
    "dialog.batch_eval.evaluate_tip": (
        "Choose where the table goes, then evaluate the ticked spectra"),
    "dialog.batch_eval.close": "Close",
    "dialog.batch_eval.spectra": "%d ticked spectra",
    "dialog.batch_eval.no_spectra": (
        "No ticked spectrum — add or tick spectra first."),
    "dialog.batch_eval.save_title": "Save batch evaluation",
    "dialog.batch_eval.filter_txt": "Text (*.txt)",
    "dialog.batch_eval.filter_xlsx": "Excel workbook (*.xlsx)",
    "dialog.batch_eval.bad_number": "%s: not a positive number.",
    "dialog.batch_eval.bad_energy": "Target energy %s: not a number.",
    "dialog.batch_eval.progress": "Batch evaluation: spectrum %d of %d — %s",
    "dialog.batch_eval.result": (
        "%d spectra, %d rows — found %d, not found %d, other %d. Saved as %s"),
    "dialog.batch_eval.done": "Batch evaluation saved: %s",
    "dialog.batch_eval.preview": "Result",
    # --- Automation at start (labels.AUTOMATION, A027/A031)
    "dialog.automation.group": "— %s —",
    "dialog.automation.parameters": "Parameters of the action",
    "dialog.automation.parameters_tip": (
        "Stored in the configuration; the windows that do the same action by "
        "hand use (and store) them too"),
    "dialog.automation.rebin_factor": "Rebin factor",
    "dialog.automation.rebin_factor_tip": (
        "Channels combined into one (a whole number >= 2) — Spectra > Rebin… "
        "asks with it and stores the chosen one"),
    "dialog.automation.rebin_factor_placeholder": "required, e.g. 2",
    "dialog.automation.peak_threshold": "Peak search threshold [sigma]",
    "dialog.automation.peak_threshold_tip": (
        "Significance a peak needs — also used by Analysis > Find peaks (add "
        "ROIs); empty = 3"),
    "dialog.automation.peak_threshold_placeholder": "3",
    "dialog.automation.peak_fwhm": "Expected peak FWHM [channels]",
    "dialog.automation.peak_fwhm_tip": (
        "Width of the peaks the search expects — also used by Analysis > Find "
        "peaks (add ROIs); empty = 4"),
    "dialog.automation.peak_fwhm_placeholder": "4",
    "dialog.automation.decay_target": "Target time",
    "dialog.automation.decay_target_tip": (
        "Time the count rates and activities are computed for, for spectra "
        "without a target of their own (the decay dialog stores its last one "
        "here)"),
    "dialog.automation.decay_target_placeholder": "YYYY-MM-DD HH:MM:SS",
    "dialog.automation.required": "%s: required for this action.",
    "dialog.automation.not_saved": "Not saved — %s",
    # --- Menus and entries added by A039
    "menu.language": "Language",
    "menu.recent_none": "(none yet)",
    "action.lang_en": "English",
    "action.lang_de": "Deutsch",
    # --- Messages that name menu entries (A033)
    "msg.output_name_note": (
        "The name is the output name: {menu} > {action} > File name "
        "({save_plot} sets it too)."),
    # --- Main window: title, the Display and Analysis boxes (A039)
    "main.title_unread": " (settings file not read — showing defaults)",
    "main.spectra_group": (
        "Spectra  (drag && drop spectra or a .json configuration here)"),
    "main.display_group": "Display",
    "main.plot_style": "Plot style",
    "main.plot_mode": "Plot mode",
    "main.x_axis": "X axis",
    "main.x_label": "x label",
    "main.x_range": "x range",
    "main.y_label": "y label",
    "main.y_range": "y range",
    "main.min": "min",
    "main.max": "max",
    "main.display_roi": "Display ROI",
    "main.grid": "Grid",
    "main.logscale": "Logscale y",
    "main.divliv": "Divide by livetime",
    "main.divliv_tip": (
        "Counts per second of livetime — in the plot, the ROI table and the "
        "data exports"),
    "main.roi_colour": "ROI colour",
    "main.plotstyle.standard": "Standard",
    "main.plotstyle.standard_filled": "Standard filled",
    "main.plotstyle.steps": "Steps",
    "main.plotstyle.filled_steps": "Filled steps",
    "main.plotstyle.impulses": "Impulses",
    "main.plotstyle.surprise": "Surprise",
    "main.plot_mode.single": "Single plot",
    "main.plot_mode.multiple": "Multiple plots",
    "main.plot_axis.energy": "Energy",
    "main.plot_axis.channels": "Channels",
    "main.analysis_group": "Analysis",
    "main.eff_label": "Efficiency for new spectra",
    "main.eff_tip": "Efficiency divisor a newly loaded spectrum gets",
    "main.eff_scalar": "Scalar",
    "main.eff_curve": "Curve",
    "main.eff_mode_tip": (
        "Mode a newly loaded spectrum gets. Scalar: divide by the value.  "
        "Curve: divide channel-wise by the spectrum's own efficiency curve, "
        "else the shared one (Analysis menu)."),
    "main.eff_apply": "Apply to all",
    "main.eff_apply_tip": (
        "Write this efficiency value and mode into every spectrum row"),
    # A044: the shared curve — fitted, or a built-in preset
    "main.eff_source_label": "Shared curve",
    "main.eff_source_fitted": "Fitted curve",
    "main.eff_source_preset": "Preset: {name}",
    "main.eff_source_tip": (
        "The curve of every spectrum in curve mode without a curve of its "
        "own: the curve fitted in Analysis › Efficiency curve…, or a "
        "built-in preset (stored with its coefficients)."),
    "main.eff_source_info": (
        "degree {degree}, {e_min:g}–{e_max:g} keV"),
    "main.eff_source_info_tip": (
        "{name}: {description}. Valid from {e_min:g} to {e_max:g} keV — "
        "channels outside stay uncorrected."),
    # --- Main window: preview (A039)
    "main.preview_placeholder": "Preview will appear here.",
    "main.fullscreen_tip": "Full screen (F11)",
    "main.inset_tip": (
        "Full spectrum view — click to jump there, drag the top edge to move, "
        "edges/corners to resize"),
    "main.selector_title": "Spectra",
    "main.roi_mark": "ROI: Marking",
    "main.roi_unmark": "ROI: Unmarking",
    "main.roi_off": "ROI: Off",
    "main.keys.wheel": "wheel",
    "main.keys.ctrl_wheel": "Ctrl/⌘ wheel",
    "main.keys.marker": "marker (hold: faster)",
    "main.keys.next_roi": "next ROI",
    "main.keys.y_zoom": "y-zoom",
    "main.keys.x_zoom": "x-zoom",
    "main.keys.x_zoom_pointer": "x-zoom at pointer",
    "main.keys.pan": "pan",
    "main.keys.log_y": "log y",
    "main.keys.auto_y": "auto y",
    "main.keys.center": "center",
    "main.keys.full": "full",
    "main.keys.roi_at_marker": "ROI at marker",
    "main.keys.remove_roi": "remove ROI",
    "main.keys.mark_mode": "mark mode",
    "main.keys.mark": "mark",
    "main.keys.exit": "exit",
    "main.keys_accessible": "Keyboard shortcuts of the preview: {keys}",
    # --- Main window: ROI panel and the ROI card (A039)
    "main.roi_group": "ROI analysis",
    "main.roi_group_tip": (
        "Net = Gross − linear background from first/last 3 channels of the ROI"),
    "main.roi_decay": "Activity / rate at time…",
    "main.roi_decay_tip": (
        "Count rate and activity of the selected ROI at any time — "
        "decay-corrected ({shortcut}; double-click a row)"),
    "main.roi_apply": "Apply user ROIs to all",
    "main.roi_apply_tip": (
        "Copy the reference spectrum's user ROIs to every enabled spectrum "
        "(merged there)"),
    "main.roi_col.file": "File",
    "main.roi_col.roi": "ROI",
    "main.roi_col.range_ch": "Range [ch]",
    "main.roi_col.range_kev": "Range [keV]",
    "main.roi_col.gross": "Gross",
    "main.roi_col.bkg": "Bkg",
    "main.roi_col.net": "Net",
    "main.roi_col.sigma": "±σ",
    "main.roi_col.centroid_kev": "Centroid [keV]",
    "main.roi_col.fwhm_kev": "FWHM [keV]",
    "main.roi_col.rate": "Rate [1/s]",
    "main.roi_col.net_eff": "Net/ε",
    "main.roi_col.net_eff_sigma": "±σ/ε",
    "main.roi_centroid_tip": "Centroid: channel {ch:.2f}",
    "main.roi_fwhm_tip": "FWHM: {fwhm:.2f} channels",
    "main.roi_net_eff_tip": (
        "Net divided by this spectrum's efficiency ε = {eff:.6g} (curve: at "
        "the centroid energy)"),
    "main.card.title": "{file} — {kind} {n}",
    "main.card.roi": "ROI",
    "main.card.user_roi": "User ROI",
    "main.card.centroid_ch": "Centroid [ch]",
    "main.card.background": "Background",
    "main.card.net": "Net ± σ",
    "main.card.net_eff": "Net/ε ± σ/ε",
    "main.card.fwhm_ch": "FWHM [ch]",
    "main.card.fwhm": "FWHM",
    "main.card.net_rate": "Net rate [1/s]",
    "main.card.assigned": "Assigned (decay correction)",
    "main.card.decay_hint": "Activity / count rate at time…: {shortcut}",
    # --- Main window: the spectrum table (A039)
    "main.table.col_file": "File",
    "main.table.col_browse": "Browse",
    "main.table.col_colour": "Colour",
    "main.table.col_line_style": "Line style",
    "main.table.col_legend": "Legend label",
    "main.table.col_efficiency": "Efficiency",
    "main.table.col_axis": "y",
    "main.table.axis_header_tip": (
        "y axis of each spectrum: y1 (left) or y2 (right)"),
    "main.table.empty_hint": (
        "Drop spectra (.spe) or a configuration (.json) here\n"
        "or click ＋ Add spectrum"),
    "main.table.add": "+ Add spectrum",
    "main.table.remove": "- Remove selected",
    "main.table.enable_tip": "Include this spectrum in the plot",
    "main.table.browse_tip": "Choose spectrum file(s)",
    "main.table.colour_tip": "Curve colour",
    "main.table.legend_placeholder": "Legend",
    "main.table.handle_tip": "Drag to reorder",
    "main.table.up_tip": "Move up",
    "main.table.down_tip": "Move down",
    "main.table.remove_tip": "Remove row",
    "main.table.line_style.line": "line",
    "main.table.line_style.dashed": "dashed",
    "main.table.line_style.dotted": "dotted",
    "main.table.line_style.dashdotted": "dashdotted",
    "main.table.line_style.dotdotdashed": "dotdotdashed",
    "main.table.path_placeholder": "path/to/spectrum.Spe",
    "main.table.path_tip": "Double-click to type a file path",
    "main.table.no_file": "no file — double-click or Browse",
    "main.table.eff_mode_tip": (
        "ε = scalar mode: divide the counts by the value.\n"
        "ε(E) = curve mode: divide channel-wise by this spectrum's own "
        "efficiency curve, else by the shared one (Calibration → Efficiency "
        "curve…).\n"
        "Click to switch."),
    "main.table.eff_edit_tip": (
        "Efficiency of this spectrum: its counts are divided by this value "
        "(scalar mode ε). Must be a positive number; anything else counts as "
        "1."),
    "main.table.eff_value_tip": "Value: {value}\n\n{tip}",
    "main.table.axis_tip_conversion": (
        "The second y axis shows a conversion of y1 (Plot settings › Axes): "
        "every spectrum is drawn on y1. The setting of this row is kept for "
        "“Own spectra”."),
    "main.table.axis_tip": (
        "y axis of this spectrum — click to switch.\n"
        "y1 = primary axis (left): y range and log scale of the main window.\n"
        "y2 = secondary axis (right): range, log scale, ticks and label in "
        "Plot settings → Second y axis.\n"
        "Any number of spectra can be on y2."),
    # --- Peak fit dialog (peaks_ui.PeakFitDialog, A040)
    "dialog.peak_fit.title": "Peak fit",
    "dialog.peak_fit.converged": "converged",
    "dialog.peak_fit.not_converged": "did not converge",
    "dialog.peak_fit.peak": "Peak",
    "dialog.peak_fit.centroid": "Centroid",
    "dialog.peak_fit.fwhm": "FWHM",
    "dialog.peak_fit.net_area": "Net area",
    "dialog.peak_fit.net_rate": "Net rate",
    "dialog.peak_fit.activity": "Activity / rate at time…",
    "dialog.peak_fit.activity_tip": (
        "Count rate and activity of this peak at any time (decay-corrected)"),
    # --- Batch evaluation: columns of the result preview (A040)
    "dialog.batch_eval.col_file": "File",
    "dialog.batch_eval.col_target": "Target [keV]",
    "dialog.batch_eval.col_roi": "ROI",
    "dialog.batch_eval.col_peak": "Peak",
    "dialog.batch_eval.col_centroid": "Centroid [keV]",
    "dialog.batch_eval.col_fwhm": "FWHM [keV]",
    "dialog.batch_eval.col_net": "Net",
    "dialog.batch_eval.col_net_sigma": "Net sigma",
    "dialog.batch_eval.col_net_rate": "Net rate [1/s]",
    "dialog.batch_eval.col_status": "Status",
    "dialog.batch_eval.col_note": "Note",
    # --- Activity / count rate at time (decay_ui.DecayDialog, A040)
    "dialog.decay.no_stamp": "— enter the timestamp —",
    "dialog.decay.not_finite": "%s is not a finite number",
    "dialog.decay.not_positive": "%s is not a positive number",
    "dialog.decay.negative": "%s is negative",
    "dialog.decay.title": "Activity / count rate at time",
    "dialog.decay.copy": "Copy to clipboard",
    "dialog.decay.save": "Save",
    "dialog.decay.prefill_failed": "Could not take over the stored values: %s",
    "dialog.decay.info_centroid": ", centroid %.2f keV",
    "dialog.decay.info": (
        "<b>%s</b> — %s, channels %d–%d%s<br>Net area %.1f%s (%s) · live %g "
        "s · real %g s · dead time %.2f %%"),
    "dialog.decay.stamp_group": "Timestamp of the measurement",
    "dialog.decay.stamp_is_start": "is the start",
    "dialog.decay.stamp_is_end": "is the end",
    "dialog.decay.stamp_from_file": "From file",
    "dialog.decay.stamp_from_file_tip": (
        "Use $DATE_MEA of the spectrum (the start)"),
    "dialog.decay.nuclide": "Nuclide",
    "dialog.decay.candidates": "Candidates",
    "dialog.decay.custom_name": "name",
    "dialog.decay.custom_half_life": "half-life",
    "dialog.decay.sigma_optional": "σ (optional)",
    "dialog.decay.custom_p": "pγ in % (optional)",
    "dialog.decay.custom_energy": "line keV (optional)",
    "dialog.decay.name": "Name",
    "dialog.decay.eff_group": "Efficiency at the line energy",
    "dialog.decay.eff_placeholder": "enter ε (optional)",
    "dialog.decay.target_group": "Target time",
    "dialog.decay.target_start": "Start",
    "dialog.decay.target_end": "End",
    "dialog.decay.target_now": "Now",
    "dialog.decay.candidates_within": "%d within %g keV",
    "dialog.decay.note_stored": "stored assignment",
    "dialog.decay.note_auto": (
        "assigned automatically (the only line within %g keV)"),
    "dialog.decay.note_ambiguous": (
        "ambiguous: %d candidates — choose one (or any nuclide, or Custom)"),
    "dialog.decay.note_no_library": "no nuclide library — %s Use Custom.",
    "dialog.decay.database_empty": "the nuclide database is empty.",
    "dialog.decay.note_no_calibration": (
        "no energy calibration — choose the nuclide (or Custom)"),
    "dialog.decay.note_no_line": (
        "no library line within %g keV — choose the nuclide (or Custom)"),
    "dialog.decay.stamp_before_1900": (
        "$DATE_MEA lies before 1900 — enter the timestamp yourself"),
    "dialog.decay.no_timestamp": "no timestamp",
    "dialog.decay.stamp_from_date_mea": (
        "from $DATE_MEA (the start of the measurement)"),
    "dialog.decay.choose_nuclide": "choose a nuclide",
    "dialog.decay.enter_half_life": (
        "enter the half-life of the custom nuclide"),
    "dialog.decay.p_at_most_100": "the emission probability is at most 100 %",
    "dialog.decay.choose_line": "choose a line",
    "dialog.decay.stamp_user": (
        "your entry (takes precedence over $DATE_MEA once saved)"),
    "dialog.decay.no_stamp_yet": "No timestamp — enter it first",
    "dialog.decay.end_outside": "The end lies outside the calendar",
    "dialog.decay.could_not_compute": "could not compute: %s",
    "dialog.decay.eff_unknown": (
        "ε %s — the activity cannot be determined; enter ε to get it"),
    "dialog.decay.p_unknown": "pγ unknown",
    "dialog.decay.r_spectrum": "Spectrum: %s, %s (channels %d–%d)",
    "dialog.decay.r_net_area": "Net area: %.6g%s (%s); live %g s, real %g s",
    "dialog.decay.r_nuclide": "Nuclide: %s%s%s, T½ = %s, %s",
    "dialog.decay.r_custom": " (custom)",
    "dialog.decay.r_nuclide_data": "Nuclide data: %s",
    "dialog.decay.r_start_outside": (
        "Start: the timestamp minus the real time lies outside the calendar "
        "— the target time needs a start"),
    "dialog.decay.r_start_none": (
        "Start: no timestamp — the target time needs one"),
    "dialog.decay.r_start_end": (
        "Start: %s, end: %s (timestamp given as the %s%s)"),
    "dialog.decay.r_outside_calendar": "outside the calendar",
    "dialog.decay.r_given_end": "end",
    "dialog.decay.r_given_start": "start",
    "dialog.decay.r_from_date_mea": ", from $DATE_MEA",
    "dialog.decay.r_factor": (
        "Measurement factor λ·t_real/(1−e^(−λ·t_real)) = %.7g"),
    "dialog.decay.r_efficiency": "Efficiency: %s",
    "dialog.decay.r_unknown": "unknown (%s)",
    "dialog.decay.r_at_start": "start",
    "dialog.decay.r_at_end": "end",
    "dialog.decay.r_at_target": "target %s",
    "dialog.decay.r_not_representable": "not representable (%s)",
    "dialog.decay.r_rate": "Count rate at %s: %s",
    "dialog.decay.r_not_determinable": "not determinable (%s)",
    "dialog.decay.r_activity": "Activity at %s: %s",
    "dialog.decay.r_note": "Note: ",
    "dialog.decay.nothing_to_copy": "Nothing to copy yet",
    "dialog.decay.copied": "Copied to the clipboard",
    "dialog.decay.not_saved": "Not saved — %s",
    "dialog.decay.saved": "Saved for %s, %s",
    # --- Activity / count rate at time: the nuclide list (A040)
    "dialog.decay.choose": "— choose —",
    "dialog.decay.custom": "Custom…",
    # --- Activity / count rate at time: the peak area (A040)
    "dialog.decay.source_roi": "ROI statistics",
    "dialog.decay.source_fit": "Gaussian fit",
    "dialog.decay.peak": "peak",
    "dialog.decay.fit_peak": "fit peak %d",
    # --- Energy calibration and efficiency curve (calibration_ui, A040)
    "dialog.calibration.not_a_number": "row %d: %r is not a number",
    "dialog.calibration.line_missing_colon": "line %d: missing ':'",
    "dialog.calibration.line_not_numeric": "line %d: non-numeric coefficient",
    "dialog.calibration.line_too_few": "line %d: need at least k0 k1",
    "dialog.energy_cal.title": "Energy calibration",
    "dialog.energy_cal.file": "Spectrum file",
    "dialog.energy_cal.centroids": "ROI centroids  (σ ≈ FWHM / 2.355)",
    "dialog.energy_cal.add_centroid": "Add centroid as point",
    "dialog.calibration.nuclide": "Nuclide",
    "dialog.energy_cal.suggest": "Suggest",
    "dialog.energy_cal.suggest_tip": (
        "Match the centroids above against this nuclide's lines (slope "
        "consensus) and fill the points table with the assignment"),
    "dialog.energy_cal.points": "Calibration points",
    "dialog.calibration.add_point": "Add point",
    "dialog.calibration.remove_selected": "Remove selected",
    "dialog.calibration.fit_group": "Fit",
    "dialog.calibration.degree": "Degree",
    "dialog.calibration.fit": "Fit",
    "dialog.energy_cal.import": "Import cal list…",
    "dialog.energy_cal.export": "Export cal list…",
    "dialog.energy_cal.remove": "Remove override",
    "dialog.energy_cal.apply": "Apply",
    "dialog.energy_cal.apply_tip": (
        "Fit the current points and set the result as this file's "
        "calibration override (the .spe file is not modified)"),
    "dialog.calibration.close": "Close",
    "dialog.energy_cal.no_override": "no override",
    "dialog.energy_cal.override_active": "override active: ",
    "dialog.energy_cal.row_incomplete": (
        "row %d: channel and energy are both required"),
    "dialog.energy_cal.select_centroid": "Select a centroid first.",
    "dialog.energy_cal.centroid_added": (
        "Centroid added — enter its energy in keV."),
    "dialog.energy_cal.no_library": "No nuclide library: %s",
    "dialog.energy_cal.need_nuclide": (
        "Need a nuclide and at least one ROI centroid."),
    "dialog.energy_cal.no_consensus": (
        "No consensus between the centroids and %s lines — assign the "
        "energies manually."),
    "dialog.energy_cal.matched": (
        "%d of %d centroids matched to %s lines — edit as needed, then Fit."),
    "dialog.calibration.fit_failed": "Fit failed: %s",
    "dialog.energy_cal.residual_tip": "|residual| > 3 σ_fit",
    "dialog.calibration.fitted": "Fitted %d points.",
    "dialog.energy_cal.no_file": "No spectrum file selected.",
    "dialog.energy_cal.cubic": (
        "A degree-3 fit cannot be applied: the plot pipeline uses the "
        "quadratic (k0, k1, k2) convention. Inspect the residuals here or "
        "refit with degree ≤ 2."),
    "dialog.energy_cal.applied": (
        "Override applied to %s — plot, ROI analysis and marker now use it."),
    "dialog.energy_cal.removed": (
        "Override removed — %s uses its own file calibration again."),
    "dialog.energy_cal.nothing_to_export": "No overrides to export yet.",
    "dialog.energy_cal.export_title": "Export calibration list",
    "dialog.energy_cal.wrote_dropped": (
        "Wrote %d calibration(s) to %s — %d dropped (same file name in "
        "different folders)"),
    "dialog.energy_cal.wrote": "Wrote %d calibration(s) to %s",
    "dialog.energy_cal.import_title": "Import calibration list",
    "dialog.energy_cal.import_failed": "Import failed: %s",
    "dialog.energy_cal.imported": (
        "Applied %d calibration(s) from %s (matched by basename)."),
    "dialog.energy_cal.import_cubic": (
        " Not applied - cubic, the plot pipeline uses at most k0 k1 k2: %s."),
    "dialog.efficiency.preview_empty": "log ε vs log E — fit to see the curve",
    "dialog.efficiency.title": "Efficiency curve",
    "dialog.efficiency.target": "Curve for",
    "dialog.efficiency.target_own": "this spectrum (%s)",
    "dialog.efficiency.target_shared": (
        "shared (all spectra without their own curve)"),
    "dialog.efficiency.points": "Support points",
    "dialog.efficiency.source": "Shared curve",
    "dialog.efficiency.load_preset": "Load preset points",
    "dialog.efficiency.load_preset_tip": (
        "Put the support points of the chosen preset into the table and "
        "set its degree — Fit/Apply then stores the same curve for the "
        "target (e.g. as this spectrum's own curve)."),
    "dialog.efficiency.preset_loaded": (
        "{count} points of {name} loaded (degree {degree}) — Apply stores "
        "the curve for the target."),
    "dialog.efficiency.preset_chosen": (
        "Shared curve: {name} ({e_min:g}–{e_max:g} keV)."),
    "dialog.efficiency.fitted_chosen": "Shared curve: the fitted curve.",
    "dialog.efficiency.shared_switched": (
        " The fitted curve is the shared curve again (instead of the "
        "preset)."),
    "dialog.efficiency.import_csv": "Import CSV…",
    "dialog.efficiency.import_csv_tip": (
        "2-3 columns per line: energy [keV], efficiency[, σ] — comma, "
        "semicolon or whitespace separated"),
    "dialog.efficiency.from_rois_group": "From ROIs (reference spectrum)",
    "dialog.efficiency.activity": "Activity [Bq]",
    "dialog.efficiency.from_rois": "Add points from ROIs",
    "dialog.efficiency.from_rois_hint": (
        "ε = N_net / (A · I_γ · t_live); the activity is taken at "
        "measurement time — no decay correction."),
    "dialog.efficiency.preview": "Curve preview (log-log)",
    "dialog.efficiency.outside": "Outside the range:",
    "dialog.efficiency.outside_extrapolate": "extrapolate ε (marked in the plot)",
    "dialog.efficiency.outside_raw": "leave the counts undivided",
    "dialog.efficiency.outside_hide": "do not show",
    "dialog.efficiency.outside_tip": (
        "What a spectrum channel outside the energy range of its efficiency "
        "curve gets — for every spectrum divided by a curve.\n"
        "extrapolate: the curve continued beyond its range, as long as ε stays "
        "between 1/{below:g} of the curve's smallest ε in its range and {above:g} "
        "times its largest, at most 1 (otherwise the channel is left empty); the "
        "plot shades these ranges, the exports mark them.\n"
        "leave undivided: the counts stay as they are (before: a jump of the "
        "unit at the limit).\n"
        "do not show: nothing is drawn outside the range, the exports leave "
        "those cells empty."),
    "dialog.efficiency.outside_chosen": "Outside the curve's range: {rule}",
    "dialog.efficiency.remove": "Remove curve",
    "dialog.efficiency.remove_tip": (
        "Remove the stored curve of the chosen target (this spectrum or "
        "shared)"),
    "dialog.efficiency.apply": "Apply curve",
    "dialog.efficiency.apply_tip": (
        "Fit the current points and store the curve for the chosen target; "
        "it divides the counts of every spectrum whose Efficiency column is "
        "set to \"Curve\""),
    "dialog.efficiency.row_incomplete": (
        "row %d: energy and efficiency are both required"),
    "dialog.efficiency.import_title": "Import efficiency points",
    "dialog.efficiency.import_failed": "CSV import failed: %s",
    "dialog.efficiency.imported": "Imported %d point(s) from %s",
    "dialog.efficiency.enter_activity": "Enter the source activity in Bq.",
    "dialog.efficiency.no_reference": "No reference spectrum available.",
    "dialog.efficiency.no_calibration": (
        "The reference spectrum has no energy calibration — calibrate first "
        "(Calibration → Energy calibration…)."),
    "dialog.efficiency.no_livetime": (
        "The reference spectrum has no live time."),
    "dialog.efficiency.unknown_nuclide": "Unknown nuclide %r.",
    "dialog.efficiency.from_rois_failed": "From ROIs failed: %s",
    "dialog.efficiency.no_match": "No ROI matched a %s line within %g keV.",
    "dialog.efficiency.from_rois_added": (
        "Added %d point(s) from the ROIs of %s."),
    "dialog.efficiency.valid": "%s    valid %.6g – %.6g keV",
    "dialog.efficiency.stored_active": (
        "Curve stored for %s and active (its Efficiency column is set to "
        "Curve)."),
    "dialog.efficiency.stored_inactive": (
        "Curve stored for %s — set its Efficiency column to \"Curve\" to use "
        "it."),
    "dialog.efficiency.removed_own": (
        "Curve of %s removed — in curve mode it uses the shared curve (or, "
        "without one, its scalar)."),
    "dialog.efficiency.removed_shared": (
        "Shared curve removed — spectra in curve mode without a curve of "
        "their own use their scalar."),
    # --- Energy calibration and efficiency curve: table columns (A040)
    "dialog.calibration.col_channel": "Channel",
    "dialog.calibration.col_channel_sigma": "σ ch",
    "dialog.calibration.col_energy": "Energy [keV]",
    "dialog.calibration.col_energy_sigma": "σ E",
    "dialog.calibration.col_label": "Label",
    "dialog.calibration.col_e_given": "E given [keV]",
    "dialog.calibration.col_e_fit": "E fit [keV]",
    "dialog.calibration.col_residual": "Residual [keV]",
    "dialog.calibration.col_efficiency": "Efficiency",
    "dialog.calibration.col_sigma": "σ",
    "dialog.calibration.col_eps_given": "ε given",
    "dialog.calibration.col_eps_fit": "ε fit",
    "dialog.calibration.col_residual_log": "Residual (log)",
    "dialog.efficiency.shared_stored_one": (
        "Shared curve stored — used by %d spectrum in curve mode without a "
        "curve of their own."),
    "dialog.efficiency.shared_stored": (
        "Shared curve stored — used by %d spectra in curve mode without a "
        "curve of their own."),
    # --- Plot settings and Automation at start (widgets.py, A040)
    "dialog.plot_settings.title": "Plot settings",
    "dialog.plot_settings.graph": "Graph",
    "dialog.plot_settings.title_tip": "Title above the plot (blank: none)",
    "dialog.plot_settings.offset_tip": (
        "Each spectrum shifted up by this much more than the one before"),
    "dialog.plot_settings.xoffset_tip": (
        "Each spectrum shifted right by this much more than the one before"),
    "dialog.plot_settings.graph_title": "Graph title",
    "dialog.plot_settings.offset": "Y-offset / spectrum",
    "dialog.plot_settings.xoffset": "X-offset / spectrum",
    "dialog.plot_settings.offset_note": (
        "Display offsets are cumulative (1st spectrum = 0) and distort the "
        "live ROI analysis — it is paused while an offset is set."),
    "dialog.plot_settings.legend": "Legend",
    "dialog.plot_settings.placement_tip": (
        "Where the legend sits (in = inside the plot)"),
    "dialog.plot_settings.legend_show": "Show legend",
    "dialog.plot_settings.legend_box_default": "Engine default",
    "dialog.plot_settings.legend_box_box": "Box",
    "dialog.plot_settings.legend_box_none": "No box",
    "dialog.plot_settings.legend_box_tip": (
        "Frame around the legend. Engine default: gnuplot none, matplotlib a "
        "box (modern style: none)"),
    "dialog.plot_settings.default": "default",
    "dialog.plot_settings.legend_font_size_tip": (
        "Font size of the legend in pt (blank: engine default)"),
    "dialog.plot_settings.placement": "Placement",
    "dialog.plot_settings.legend_frame": "Frame",
    "dialog.plot_settings.font_size": "Font size [pt]",
    "dialog.plot_settings.text_lines": "Text && lines",
    "dialog.plot_settings.font_tip": (
        "gnuplot only: font of title, axis labels, tics and legend, e.g. "
        "Arial (blank: terminal default). matplotlib: font family on the "
        "Engine tab"),
    "dialog.plot_settings.font_size_tip": (
        "Font size of title, axis labels and tics in pt (blank: engine "
        "default)"),
    "dialog.plot_settings.line_width_tip": (
        "Width of the spectrum curves (1 = default; ROI overlays scale along "
        "in matplotlib)"),
    "dialog.plot_settings.font": "Font (gnuplot only)",
    "dialog.plot_settings.line_width": "Line width",
    "dialog.plot_settings.size": "Size of saved plots",
    "dialog.plot_settings.inch": "inch",
    "dialog.plot_settings.size_tip": (
        "Width and height of PDF/PNG/PGF files (PNG: 100 pixels per inch). "
        "Blank: the engine's size (gnuplot 800×600 px / 5×3 in, matplotlib "
        "6.4×4.8 in)"),
    "dialog.plot_settings.width_height": "Width × height",
    "dialog.plot_settings.axes_group": "Axes labels, visibility && colours",
    "dialog.plot_settings.show_x1": "Show x1 label",
    "dialog.plot_settings.show_y1": "Show y1 label",
    "dialog.plot_settings.x1_colour": "X1 colour",
    "dialog.plot_settings.y1_colour": "Y1 colour",
    "dialog.plot_settings.x2_group": "Second x axis",
    "dialog.plot_settings.x2_note": (
        "Shows the positions of the x axis in another unit (top side); ticks "
        "and range follow the x axis. Channels — and the energies on a "
        "channel plot — come from the calibration of the first plotted "
        "spectrum."),
    "dialog.plot_settings.x2_unit_tip": "Off = only the x2 label, as before",
    "dialog.plot_settings.x2_auto": "Automatic label",
    "dialog.plot_settings.x2_auto_tip": (
        "Label from the unit, e.g. “Wavelength [pm]”; off: the X2 label text "
        "below"),
    "dialog.plot_settings.x2tics": "X2tics",
    "dialog.plot_settings.unit": "Unit",
    "dialog.plot_settings.show_x2": "Show x2 label",
    "dialog.plot_settings.x2_colour": "X2 colour",
    "dialog.plot_settings.x2_label": "X2 label",
    "dialog.plot_settings.y2_group": "Second y axis",
    "dialog.plot_settings.y2_note": (
        "Own spectra: spectra switched to “y2” in the spectrum list are "
        "plotted against this axis (right side); its settings are "
        "independent of the y axis of the main window. The preview keys "
        "↑↓ * / act on y1. Or the axis shows a conversion of y1 (the same "
        "height in another quantity)."),
    "dialog.plot_settings.min": "min",
    "dialog.plot_settings.max": "max",
    "dialog.plot_settings.autoscale_tip": "Blank or * = autoscale",
    "dialog.plot_settings.y2_range": "Y2 range",
    "dialog.plot_settings.log_y2": "Logscale y2",
    "dialog.plot_settings.y2tics": "Y2tics",
    "dialog.plot_settings.show_y2": "Show y2 label",
    "dialog.plot_settings.y2_colour": "Y2 colour",
    "dialog.plot_settings.y2_label": "Y2 label",
    "dialog.plot_settings.y2_shows": "Shows",
    "dialog.plot_settings.y2_mode_tip": (
        "Own spectra: the spectra set to “y2” in the list, with the range "
        "and log scale below. Conversion: the same height as y1 in another "
        "quantity — e.g. activity beside the count rate."),
    "dialog.plot_settings.y2_mode_spectra": "Own spectra (independent)",
    "dialog.plot_settings.y2_mode_linear": "Conversion of y1: factor and offset",
    "dialog.plot_settings.y2_mode_formula": "Conversion of y1: formula",
    "dialog.plot_settings.y2_mode_rate": "Preset: count rate of y1",
    "dialog.plot_settings.y2_mode_activity": "Preset: activity of y1",
    "dialog.plot_settings.y2_rate_note": (
        "Count rate of the first plotted spectrum: y2 = y / t_live (factor 1 "
        "when y1 shows counts per second already)."),
    "dialog.plot_settings.y2_line_only": (
        "Applies only to the chosen line (E, ε and I_γ depend on the energy)."),
    "dialog.plot_settings.y2_eff": "Efficiency ε",
    "dialog.plot_settings.y2_eff_number": "number",
    "dialog.plot_settings.y2_eff_curve": "from the efficiency curve at E",
    "dialog.plot_settings.y2_eff_tip": (
        "Full-energy peak efficiency at the line: a number above 0 and at "
        "most 1, or read from the efficiency curve of the first plotted "
        "spectrum (its own, else the shared one) at the energy E. Not used "
        "when y1 is divided by the efficiency already."),
    "dialog.plot_settings.y2_energy": "E [keV]",
    "dialog.plot_settings.y2_energy_tip": (
        "Energy of the line in keV — where ε is read from the curve (with a "
        "line from the library: its energy)"),
    "dialog.plot_settings.y2_igamma": "Emission probability I_γ",
    "dialog.plot_settings.y2_igamma_number": "number",
    "dialog.plot_settings.y2_igamma_library": "from the nuclide library",
    "dialog.plot_settings.y2_igamma_percent": "in %",
    "dialog.plot_settings.y2_igamma_fraction": "as a fraction (0…1)",
    "dialog.plot_settings.y2_igamma_tip": (
        "Gammas per decay of the line: in percent (e.g. 80 for a line of "
        "80 %) or as a fraction (0.8) — as chosen beside the field"),
    "dialog.plot_settings.y2_nuclide": "Nuclide",
    "dialog.plot_settings.y2_line": "Line",
    "dialog.plot_settings.y2_activity_unit": "Unit",
    "dialog.plot_settings.y2_factor_tip": (
        "Factor a of y2 = a·y + b — a number other than 0 (decimal point or "
        "comma); negative: the axis falls"),
    "dialog.plot_settings.y2_offset_tip": "Offset b of y2 = a·y + b (blank = 0)",
    "dialog.plot_settings.y2_formula_tip": (
        "A formula in y, the value of the y1 axis, e.g. 7*sqrt(y)/sin(y).\n"
        "Numbers with decimal point or comma, + - * / ^ (or **), brackets, "
        "pi, e and the functions sqrt exp ln log log10 sin cos tan asin acos "
        "atan sinh cosh tanh abs — log is the natural logarithm (as in "
        "gnuplot), log10 the decadic one.\n"
        "On the y range of the plot the formula must only rise or only "
        "fall; where it is undefined (√ of a negative number, log of 0) "
        "the axis has no ticks."),
    "dialog.plot_settings.y2_auto": "Automatic label",
    "dialog.plot_settings.y2_auto_tip": (
        "Label from the conversion, e.g. “0.5·y + 3” or the formula; off: "
        "the Y2 label text below"),
    "dialog.plot_settings.y2_follows": (
        "A conversion follows the y axis: its range and log scale are those "
        "of y1, so “Y2 range” and “Logscale y2” do not apply."),
    "dialog.plot_settings.frame_group": "Frame && ticks",
    "dialog.plot_settings.transparency_tip": (
        "Transparency of filled styles, 0 (opaque) to 1 (gnuplot only; "
        "matplotlib fills with its own alpha)"),
    "dialog.plot_settings.border_width_tip": (
        "Line width of the frame (blank: no frame)"),
    "dialog.plot_settings.xtics": "Xtics",
    "dialog.plot_settings.ytics": "Ytics",
    "dialog.plot_settings.log_x": "Logscale x",
    "dialog.plot_settings.transparency": "Transparency (0-1)",
    "dialog.plot_settings.border_width": "Border width",
    "dialog.plot_settings.border_colour": "Border colour",
    "dialog.plot_settings.engine_group": "Engine",
    "dialog.plot_settings.engine_tip": (
        "Draws “Show plot” and “Save plot…” (PGF always with matplotlib). "
        "The live preview is always drawn with gnuplot."),
    "dialog.plot_settings.engine": "Plot engine",
    "dialog.plot_settings.engine_note": (
        "gnuplot is the default. matplotlib draws the same data; PGF files "
        "for LaTeX are always made with matplotlib."),
    "dialog.plot_settings.engine_stand_in": (
        "gnuplot is not installed on this computer: matplotlib draws in its "
        "place (the live preview too). The choice here is kept — once "
        "gnuplot is installed, it plots again."),
    "dialog.plot_settings.mpl_note": (
        "For the matplotlib engine and every PGF file (also with gnuplot as "
        "engine)."),
    "dialog.plot_settings.texsystem_tip": (
        "TeX program that typesets PGF files"),
    "dialog.plot_settings.texsystem": "TeX system (pgf.texsystem)",
    "dialog.plot_settings.usetex": "Use LaTeX for text (text.usetex)",
    "dialog.plot_settings.usetex_tip": (
        "matplotlib engine only: PDF/PNG and the window set their text with "
        "LaTeX. Without a LaTeX installation they are drawn without it (the "
        "setting stays); a PGF always needs the TeX system"),
    "dialog.plot_settings.font_family_tip": (
        "e.g. serif, sans-serif, DejaVu Sans"),
    "dialog.plot_settings.font_family": "Font family (font.family)",
    "dialog.plot_settings.rcfonts": "Let LaTeX pick fonts (pgf.rcfonts)",
    "dialog.plot_settings.preamble": (
        "LaTeX preamble (pgf.preamble — \\usepackage etc.)"),
    "dialog.plot_settings.custom_group": "Custom gnuplot commands && comment",
    "dialog.plot_settings.custom": (
        "Custom commands (sent verbatim; gnuplot and the live preview)"),
    "dialog.plot_settings.custom_tip": (
        "gnuplot commands after the program's own — they win (e.g. set xtics "
        "100)"),
    "dialog.plot_settings.comment": "Comment (stored in config only)",
    "dialog.plot_settings.nucdb_group": "Nuclide database",
    "dialog.plot_settings.nucdb_automatic": "automatic",
    "dialog.plot_settings.nucdb_tip": (
        "Folder of a NucDB database (contains manifest.json), e.g. a local "
        "database. Empty = automatic: a NucOffice data folder, else the "
        "database shipped with plotSPE."),
    "dialog.plot_settings.browse": "Browse…",
    "dialog.plot_settings.nucdb_auto": "Automatic",
    "dialog.plot_settings.nucdb_auto_tip": "Use the automatic location again",
    "dialog.plot_settings.path": "Path",
    "dialog.plot_settings.library_hint": (
        "The nuclides of the library (ROI card, decay correction, "
        "calibration): %s > %s"),
    "dialog.plot_settings.reset_tab": "Reset tab to defaults",
    "dialog.plot_settings.reset_tab_tip": (
        "Set the fields of this tab to the program's defaults (applied with "
        "OK)"),
    "dialog.plot_settings.nucdb_in_use": "In use: %s (data %s)",
    "dialog.plot_settings.nucdb_choose": "Choose a NucDB database folder",
    "dialog.plot_settings.x2_off": "Off",
    "dialog.plot_settings.x2_energy_only": " (energy plots only)",
    "dialog.plot_settings.choose_colour": "Choose colour",
    "dialog.automation.title": "Automation at start",
    "dialog.automation.intro": (
        "plotSPE can run one action without its window when it is started "
        "with spectrum files — for example files dragged onto the program "
        "icon. Started without files, the window opens as usual."),
    "dialog.automation.action": "Action",
    "dialog.automation.files": "Files written",
    "dialog.automation.outputname_tip": (
        "Name without extension of the files Auto plot, Add up, Subtract, "
        "Rebin, the ROI report and the metadata export write (in the working "
        "folder); “Save plot…” sets it too"),
    "dialog.automation.target_tip": (
        "What “Auto plot” makes (and the terminal of an exported gnuplot "
        "script)"),
    "dialog.automation.outputname": "File name",
    "dialog.automation.target": "Auto plot output",
    # --- Plot settings: tabs, legend placements, units; Automation: targets, groups; spectrum table pickers (A040)
    "dialog.plot_settings.tab_graph": "Graph",
    "dialog.plot_settings.tab_axes": "Axes",
    "dialog.plot_settings.tab_frame": "Frame && ticks",
    "dialog.plot_settings.tab_engine": "Engine",
    "dialog.plot_settings.tab_custom": "Custom gnuplot",
    "dialog.plot_settings.tab_nuclides": "Nuclide data",
    "dialog.plot_settings.key_top_left_in": "top left in",
    "dialog.plot_settings.key_top_right_in": "top right in",
    "dialog.plot_settings.key_top_center_in": "top center in",
    "dialog.plot_settings.key_top_center_in_horiz": "top center in horiz",
    "dialog.plot_settings.key_bottom_left_in": "bottom left in",
    "dialog.plot_settings.key_bottom_right_in": "bottom right in",
    "dialog.plot_settings.key_left_in": "left in",
    "dialog.plot_settings.key_right_in": "right in",
    "dialog.plot_settings.key_center_in": "center in",
    "dialog.plot_settings.key_top_left_out": "top left out",
    "dialog.plot_settings.key_top_center_out": "top center out",
    "dialog.plot_settings.key_top_center_out_horiz": "top center out horiz",
    "dialog.plot_settings.key_bottom_left_out": "bottom left out",
    "dialog.plot_settings.key_bottom_right_out": "bottom right out",
    "dialog.plot_settings.key_bottom_center_out": "bottom center out",
    "dialog.plot_settings.key_outside_left": "outside left",
    "dialog.plot_settings.key_outside_right": "outside right",
    "dialog.plot_settings.unit_channels": "Channels",
    "dialog.plot_settings.unit_ehz": "EHz (frequency)",
    "dialog.plot_settings.unit_cm1": "cm⁻¹ (wavenumber)",
    "dialog.plot_settings.unit_nm": "nm (wavelength)",
    "dialog.plot_settings.unit_pm": "pm (wavelength)",
    "dialog.plot_settings.unit_angstrom": "Å (wavelength)",
    "dialog.automation.target_window": "Interactive window",
    "dialog.automation.target_pdf": "PDF",
    "dialog.automation.target_png": "PNG",
    "dialog.automation.target_pgf": "PGF (LaTeX)",
    "dialog.automation.group_plot": "Plot",
    "dialog.automation.group_combine": "Combine spectra",
    "dialog.automation.group_convert": "Convert",
    "dialog.automation.group_evaluate": "Evaluate",
    "dialog.automation.group_export": "Export",
    "main.table.choose_files": "Choose spectrum file(s)",
    "main.table.curve_colour": "Curve colour",
    # --- Automation at start: the explanation of a mode (state.automation_hint, A040)
    "dialog.automation.hint_save": (
        "Close plotSPE first so the choice is saved. Started without files, "
        "plotSPE opens as usual."),
    "dialog.automation.writes_rebin": (
        "each spectrum is rebinned by the factor set below (Spectra > Rebin… "
        "stores it, too) into <name>_rebin<factor>.spe next to it"),
    "dialog.automation.writes_apply_cal": (
        "each spectrum with a stored energy calibration (Analysis > Energy "
        "calibration… > Apply) is written with it as <name>_cal.spe next to "
        "it; the others are named and left alone"),
    "dialog.automation.writes_find_peaks": (
        "the peaks of every spectrum are searched with the threshold and "
        "width set below (Analysis > Find peaks uses them, too) and ONE peak "
        "list peaks_<date-time>.txt is written next to the first spectrum"),
    "dialog.automation.writes_decay": (
        "count rate and activity of every ROI with a known nuclide are "
        "computed at the spectrum's stored target time, else the target time "
        "set below, and ONE table decay_<date-time>.txt is written next to "
        "the first spectrum"),
    "dialog.automation.hint_convert": (
        "Automation armed: \"%s\". Drag .spe and .chn files (or a folder of "
        "them) onto the program icon: each .spe gets a .chn next to it, each "
        ".chn a .spe — an existing file is never overwritten — without this "
        "window. %s"),
    "dialog.automation.hint_writes": (
        "Automation armed: \"%s\". Drag spectra (or a folder of them) onto "
        "the program icon: %s — without this window, never over an existing "
        "file. %s"),
    "dialog.automation.eval_targets": (
        "the target energies of Analysis > Batch evaluation…"),
    "dialog.automation.eval_rois": "the ROIs stored in each file",
    "dialog.automation.hint_eval": (
        "Automation armed: \"%s\". Drag spectra (or a folder of them) onto "
        "the program icon: they are evaluated with %s and ONE result file "
        "batch_eval_<date-time> is written next to the first spectrum, "
        "without this window. %s"),
    "dialog.automation.hint_mode": (
        "Automation armed: \"%s\". It runs without this window when plotSPE "
        "is started with spectrum files: drag .spe or .chn files (or a "
        "folder of them) onto the program icon (a .json dragged along brings "
        "its own action). %s"),
    "dialog.automation.hint_none": (
        "Automation runs an action without this window: choose it here, "
        "close plotSPE (the choice is saved), then start plotSPE with files: "
        "drag .spe or .chn files (and, if you like, a .json configuration) "
        "onto the program icon. Started without files, plotSPE opens as "
        "usual."),
    # --- Plot settings: the note of the second x axis (driver.x2_note, A040)
    "dialog.plot_settings.x2_who_first": "the first spectrum has",
    "dialog.plot_settings.x2_who_spectra": "the spectra have",
    "dialog.plot_settings.x2_who_spectrum": "the spectrum has",
    "dialog.plot_settings.x2_no_calibration": (
        "Second x axis (%s): %s no energy calibration (channel = energy) — "
        "the axis is not shown"),
    # --- File, colour and input dialogs of the window; Metadata (app.py, A040)
    "dialog.files.spectra": "Spectra",
    "dialog.files.configs": "Configurations",
    "dialog.files.cal_lists": "Calibration lists",
    "dialog.files.csv": "CSV files",
    "dialog.files.chn": "ORTEC .chn spectra",
    "dialog.files.spe": "Maestro .spe spectra",
    "dialog.files.text": "Text spectra",
    "dialog.files.and": " and ",
    "dialog.files.all": "All files",
    "dialog.files.plot_pdf": "PDF (*.pdf)",
    "dialog.files.plot_png": "PNG image (*.png)",
    "dialog.files.plot_pgf": "PGF for LaTeX (*.pgf)",
    "dialog.files.plot_gp": "gnuplot script and data (*.gp)",
    "dialog.window.roi_colour": "ROI colour",
    "dialog.window.add_spectra": (
        "Add spectrum file(s) or load a configuration"),
    "dialog.window.rebin_title": "Rebin",
    "dialog.window.rebin_factor": "Combine how many adjacent channels?",
    "dialog.window.convert_chn": "Convert .chn to .spe",
    "dialog.window.convert_spe": "Convert .spe to .chn",
    "dialog.window.save_gp": "Save gnuplot script",
    "dialog.window.save_plot": "Save plot",
    "dialog.window.save_plot_multiple": (
        " — Multiple plots: pdf/png get one file per spectrum"),
    "dialog.window.load_config": "Load configuration",
    "dialog.window.save_config_as": "Save configuration as",
    "dialog.window.save_session": "Save session",
    "dialog.window.session_name": "Session name:",
    "dialog.window.load_session": "Load session",
    "dialog.window.session": "Session:",
    "dialog.peak_fit.heading": "%s — fit %d–%d ch",
    "dialog.metadata.title": "Metadata",
    "dialog.metadata.save": "Save to file…",
    "dialog.metadata.writes": "Save to file… writes {name}.",
    "dialog.metadata.summary": (
        "All counts together: {allcounts}\n"
        "Summed livetime: {sum_live}   realtime: {sum_real}\n"
        "Overall deadtime: {deadtime}   avg dead%: {deadtimep_avg:.3f}"),
    # --- Nuclides: the possible nuclides of a peak (core.nuclides.PeakCandidate, A040)
    "nuclides.kind_decay": "decay",
    "nuclides.kind_single_escape": "single escape",
    "nuclides.kind_double_escape": "double escape",
    "nuclides.kind_special": "special line",
    "nuclides.special_annihilation": "Annihilation",
    "nuclides.special_sum": "Sum peak 2×511 keV",
    "nuclides.special_xray": "%s X-ray fluorescence (shielding)",
    "nuclides.intensity_unknown": "intensity unknown",
    "nuclides.escape_source": "%s peak of the line — %s",
    # --- Messages of the window: status bar, message boxes, questions (A041)
    "msg.win.ready": "Ready",
    "msg.win.preview_error": "Preview error:\n%s",
    "msg.win.preview_failed": "Preview failed",
    "msg.win.preview_add_file": "Add a spectrum file to see the preview.",
    "msg.win.preview_image_failed": "Could not load preview image.",
    "msg.win.preview_updated": "Preview updated",
    "msg.win.roi_paused": (
        "ROI analysis paused — a display offset is set, which would distort "
        "the measured counts."),
    "msg.win.y2_max": (
        "y2 range max = %s (every spectrum is on y2; Plot settings → Second "
        "y axis)"),
    "msg.win.y_max_flipped": (
        "%s range max stays %s: it is not above the set %s range min %g "
        "(fix or clear the range to zoom)"),
    "msg.win.y_max_floor": (
        "%s range max stays %s: the new maximum would not be above the set "
        "%s range min %g (clear the min to zoom further)"),
    "msg.win.logscale_y2_on": (
        "Logscale y2 on (every spectrum is on y2; Plot settings → Second y "
        "axis)"),
    "msg.win.logscale_y2_off": (
        "Logscale y2 off (every spectrum is on y2; Plot settings → Second y "
        "axis)"),
    "msg.win.roi_added": "User ROI %d–%d added",
    "msg.win.roi_removed": "User ROI %d–%d removed",
    "msg.win.file_unreadable": "File not readable: %s",
    "msg.win.file_rois_readonly": "File ROIs are read-only",
    "msg.win.no_reference": "No reference spectrum",
    "msg.win.no_user_rois": "No user ROIs on the reference spectrum",
    "msg.win.rois_applied": "Applied %d user ROI%s to %d other spectr%s",
    "msg.win.plural_s": "|s",
    "msg.win.plural_spectrum": "um|a",
    "msg.win.rois_cleared": "Cleared %d user ROI%s (reference spectrum)",
    "msg.win.rois_cleared_all": "Cleared %d user ROI%s on all loaded spectra",
    "msg.win.roi_unmarked": "User ROI channels %d–%d unmarked",
    "msg.win.roi_marked": "User ROI %d–%d marked",
    "msg.win.config_rescued": (
        "Unreadable configuration kept as %s — starting from defaults"),
    "msg.win.config_unread": (
        "%s — showing defaults; the file is kept and will not be "
        "overwritten without asking"),
    "msg.win.configs_given": (
        "%d configuration files given — the last one counts"),
    "msg.win.spectra_added": "Added %d spectrum file%s",
    "msg.win.plural_file": "|s",
    "msg.win.config_not_applied": (
        "Configuration not applied — %s. Nothing was changed."),
    "msg.win.config_not_saved": (
        "Configuration %s not applied — could not save: %s"),
    "msg.win.config_applied": "Configuration %s applied (state before: %s)",
    "msg.win.no_files_title": "No files",
    "msg.win.no_files": "Add at least one enabled spectrum file.",
    "msg.win.error_title": "Error",
    "msg.win.metadata_shown": "Metadata shown",
    "msg.win.metadata_saved": "Saved metadata → %s",
    "msg.win.hdtv_done": "HDTV export done",
    "msg.win.same_measurement_skipped": (
        "%d .chn file(s) left out — the .spe beside each holds the same "
        "measurement: %s"),
    "msg.win.duplicates_skipped": "%d file(s) given twice, taken once: %s",
    "msg.win.own_exports_skipped": (
        "%d HDTV export(s) of plotSPE left out — the spectrum they were made "
        "from lies beside them: %s"),
    "msg.win.csv_title": "Export csv",
    "msg.win.csv_question": (
        "Export all spectra as .csv (channel, energy, counts, "
        "efficiency/time-corrected counts)?"),
    "msg.win.csv_done": "CSV export done",
    "msg.win.xlsx_done": "xlsx export done",
    "msg.win.add_title": "Add",
    "msg.win.add_too_few": "Need at least two spectra to add.",
    "msg.win.add_spectra_title": "Add spectra",
    "msg.win.add_question": "Add all spectra and save as %s?",
    "msg.win.add_question_aligned": (
        "Energy-aligned add all spectra and save as %s?"),
    "msg.win.add_done": "Add done",
    "msg.win.add_roi_notice": (
        "Add done — %d ROI(s) outside the first spectrum's energy range "
        "left out"),
    "msg.win.cal_notice_add": (
        "Add done — WARNING: different energy calibrations, combined "
        "channel by channel (Export > Add (energy-aligned) matches the "
        "energies)"),
    "msg.win.cal_notice_subtract": (
        "Subtract done — WARNING: different energy calibrations, combined "
        "channel by channel (Export > Subtract (energy-aligned) matches the "
        "energies)"),
    "msg.win.rebin_none": "No spectrum to rebin",
    "msg.win.rebin_title": "Rebin",
    "msg.win.rebin_question": "Rebin by %d and save as %s?",
    "msg.win.rebinned": "Rebinned → %s",
    "msg.win.rebin_done": "Rebin done",
    "msg.win.subtract_title": "Subtract",
    "msg.win.subtract_too_few": "Need at least two spectra to subtract.",
    "msg.win.subtract_spectra_title": "Subtract spectra",
    "msg.win.subtract_question": (
        "Subtract: subtract all further spectra from the first and save as "
        "%s?"),
    "msg.win.subtract_question_aligned": (
        "Energy-aligned subtract: subtract all further spectra from the "
        "first and save as %s?"),
    "msg.win.negative_title": "Negative counts",
    "msg.win.negative_question": (
        "Subtraction produced negative values. Keep them? (No sets them to "
        "0.)"),
    "msg.win.subtract_done": "Subtract done",
    "msg.win.roi_raw_title": "ROI raw count",
    "msg.win.roi_save_title": "Save ROI counts",
    "msg.win.roi_sum": "Sum of all raw ROIs: %s",
    "msg.win.roi_sum_per_second": "Sum of all raw ROIs (per second): %s",
    "msg.win.roi_save_question": "Save to %s?",
    "msg.win.roi_done": "ROI count done",
    "msg.win.converted": "Converted %d %s file%s",
    "msg.win.plot_shown": "Plot shown",
    # --- A049: gnuplot missing at the start of the window
    "msg.win.gnuplot_missing_title": "gnuplot not found",
    "msg.win.gnuplot_missing_status": (
        "gnuplot not found — no preview (see the note; Help › About)"),
    # --- A057: gnuplot missing, matplotlib draws instead
    "msg.win.gnuplot_optional": (
        "gnuplot not found — plots are drawn with matplotlib; gnuplot is "
        "optional (Help › About)"),
    "msg.win.mpl_missing_title": "matplotlib not available",
    "msg.win.mpl_missing": (
        "The matplotlib engine needs the 'matplotlib' package.\nInstall it, "
        "or switch the engine back to gnuplot."),
    "msg.win.replace_question": "%s already exists.\nReplace it?",
    "msg.win.saved": "Saved %s",
    "msg.win.no_latex": (
        "LaTeX not found — matplotlib set the text without LaTeX (the "
        "setting stays on)"),
    "msg.win.no_dvipng": (
        "dvipng not found — matplotlib set the text without LaTeX (the "
        "setting stays on)"),
    "msg.win.wrote": "Wrote %s",
    "msg.win.library": "Nuclide library: %d nuclides",
    "msg.win.library_unusable": (
        "%s The nuclide functions have no library lines."),
    "msg.win.library_lacks": (
        "The nuclide database lacks %s — left out of the library."),
    "msg.win.database": "Nuclide database: %s (data %s)",
    "msg.win.nuclide_data_updated": (
        "Nuclide data updated (NucDB user database changed)"),
    "msg.win.not_saved_kept": "Not saved — %s is kept as it is",
    "msg.win.saved_config": "Saved to plotConfig.json",
    "msg.win.save_failed_title": "Save failed",
    "msg.win.unread_title": "Configuration file not read",
    "msg.win.unread_question": (
        "plotSPE could not read its configuration file when it "
        "started:\n%s\n\n%s\n\nThis window started from the default settings. "
        "Replace what is stored in the file with what is shown now? That "
        "replaces %s. (%s are kept.)"),
    "msg.win.unread_replaced": (
        "the spectrum rows and all settings, your own ROIs, the energy "
        "calibrations (overrides and calibration points), the efficiencies "
        "and efficiency curves, the nuclide assignments and the measurement "
        "times of the decay correction"),
    "msg.win.unread_kept": (
        "Saved sessions, recent files and window preferences"),
    "msg.win.config_saved_as": "Configuration saved as %s",
    "msg.win.session_saved": "Session '%s' saved",
    "msg.win.no_sessions": "No saved sessions yet.",
    "msg.win.session_unusable": (
        "Session '%s' holds no usable configuration — nothing was changed"),
    "msg.win.efficiency_invalid": (
        "Efficiency %r is not a positive number — not applied"),
    "msg.win.efficiency_applied": (
        "Efficiency %s (%s) applied to all %d spectra"),
    "msg.win.efficiency_preset_chosen": (
        "Shared efficiency curve: {name} (degree {degree}, valid "
        "{e_min:g}–{e_max:g} keV, channels outside stay uncorrected) — "
        "for every spectrum in curve mode without a curve of its own"),
    "msg.win.efficiency_fitted_chosen": (
        "Shared efficiency curve: the fitted curve (Analysis › Efficiency "
        "curve…)"),
    "msg.win.marker_first": "Set the marker on a peak first",
    "msg.win.fit_failed": "Could not fit: %s",
    "msg.win.no_roi_decay": (
        "No ROI — mark one (Ins) or fit a peak (Peaks → Fit peak at "
        "marker…) first"),
    "msg.win.decay_failed": "Activity / count rate: %s",
    "msg.win.decay_saved": "Nuclide assignment and timestamp saved",
    "msg.win.find_peaks_failed": "Find peaks: %s",
    "msg.win.no_peaks": "No peaks found",
    "msg.win.peak_rois_added": "Added %d peak ROIs to %s",
    "msg.win.settings_not_saved_title": "Settings not saved",
    "msg.win.settings_not_saved": (
        "The settings of this session could not be saved to\n%s\n\n%s: %s"),
    # --- Texts of plotspe.core and the driver, shown in the language of the window or console (A041, i18n.Msg)
    # --- the second y axis as a conversion of y1 (axis_transform, A059)
    "msg.core.y2.empty": "Enter a formula in y, e.g. 7*sqrt(y)/sin(y)",
    "msg.core.y2.too_long": "The formula is too long",
    "msg.core.y2.syntax": (
        "The formula cannot be read at position {pos} — a character too "
        "many or too few (an operator, a bracket)?"),
    "msg.core.y2.not_allowed": (
        "“{what}” at position {pos} is not allowed in a formula — allowed "
        "are numbers, y, pi, e, + - * / ^ **, brackets and the functions "
        "{names}"),
    "msg.core.y2.number": "The number at position {pos} is too large",
    "msg.core.y2.call_needed": (
        "“{name}” at position {pos} is a function — write {name}(…)"),
    "msg.core.y2.unknown_name": (
        "Unknown name “{name}” at position {pos} — the variable is called y "
        "(constants: pi, e)"),
    "msg.core.y2.unknown_function": (
        "Unknown function “{name}” at position {pos} — known are {names}"),
    "msg.core.y2.not_a_function": (
        "“{name}” at position {pos} is no function — a multiplication needs "
        "*, e.g. y*(…)"),
    "msg.core.y2.one_argument": (
        "{name}(…) at position {pos} takes exactly one argument — a comma "
        "is only a decimal comma between two digits"),
    "msg.core.y2.factor": "The factor must be a number other than 0",
    "msg.core.y2.offset": "The offset must be a number (blank = 0)",
    "msg.core.y2.undefined": (
        "the conversion is not defined anywhere on the y range {lo} … {hi}"),
    "msg.core.y2.gap": (
        "the conversion is undefined at y ≈ {at}, inside the y range {lo} … "
        "{hi} — narrow the y range (y min/max) to one side of it"),
    "msg.core.y2.pole": (
        "the conversion has a pole or jump at y ≈ {at}, inside the y range "
        "{lo} … {hi} — narrow the y range (y min/max) to one side of it"),
    "msg.core.y2.turns": (
        "the conversion is not monotonic on the y range {lo} … {hi}: it "
        "turns at y ≈ {at} — narrow the y range (y min/max) so that it only "
        "rises or only falls"),
    "msg.core.y2.constant": (
        "the conversion is constant from y ≈ {at} on the y range {lo} … "
        "{hi} — narrow the y range (y min/max)"),
    "msg.core.y2.too_flat": (
        "the conversion hardly changes on the y range {lo} … {hi}: no tick "
        "labels can tell its values apart"),
    "msg.core.y2.no_ticks": (
        "no tick marks could be computed for the conversion on the y range "
        "{lo} … {hi} (its values are too large or change too steeply there)"),
    "msg.core.y2.not_drawn": "Second y axis not drawn: {why}",
    "msg.core.y2.custom": (
        "Second y axis not drawn by gnuplot: the custom gnuplot commands set "
        "up the y axis themselves (range, ticks, log scale, autoscale)"),
    "msg.core.y2.rows_on_y1": (
        "The second y axis shows a conversion of y1 — spectra set to y2 are "
        "drawn on y1"),
    "msg.core.y2.ok": (
        "The conversion can be used; it is checked on the y range of the "
        "plot once spectra are plotted."),
    "msg.core.y2.ok_rises": (
        "On the y range {lo} … {hi} the conversion rises from {vlo} to "
        "{vhi}."),
    "msg.core.y2.ok_falls": (
        "On the y range {lo} … {hi} the conversion falls from {vhi} to "
        "{vlo}."),
    "msg.core.y2p.label_rate": "Count rate [{unit}]",
    "msg.core.y2p.label_activity": "Activity [{unit}]",
    "msg.core.y2p.no_spectrum": (
        "Plot a spectrum first — the preset takes the live time and the "
        "efficiency of the first plotted spectrum"),
    "msg.core.y2p.no_livetime": "{name} has no live time — the preset needs it",
    "msg.core.y2p.efficiency": (
        "Enter the efficiency ε: a number above 0 and at most 1"),
    "msg.core.y2p.igamma_percent": (
        "Enter the emission probability I_γ in percent: a number above 0 and "
        "at most 100"),
    "msg.core.y2p.igamma_fraction": (
        "Enter the emission probability I_γ as a fraction: a number above 0 "
        "and at most 1"),
    "msg.core.y2p.no_curve": (
        "{name} has no efficiency curve (neither its own nor a shared one) — "
        "enter ε as a number"),
    "msg.core.y2p.no_energy": (
        "Enter the energy E of the line in keV — ε is read from the "
        "efficiency curve there"),
    "msg.core.y2p.eps_none": "The efficiency curve gives no value at E = {e} keV",
    "msg.core.y2p.eps_outside": (
        "E = {e} keV lies outside the range of the efficiency curve ({lo} … "
        "{hi} keV): ε = {eps} is extrapolated"),
    "msg.core.y2p.no_nuclide": "Choose a nuclide and one of its lines",
    "msg.core.y2p.no_line": "{nuclide} has no line at {e} keV in the nuclide library",
    "msg.core.y2p.library": "The nuclide library cannot be used: {why}",
    "msg.core.y2p.igamma_small": "I_γ = {p} % — meant {q} %?",
    "msg.core.y2p.curve_not_at_line": (
        "y1 is not divided by ε at E = {e} keV: the line lies outside the "
        "efficiency curve of {name} ({lo} … {hi} keV), where the counts stay "
        "as they are — ε of the second axis is applied"),
    "msg.core.y2p.curve_extrapolated_at_line": (
        "ε extrapolated at the line: E = {e} keV lies outside the efficiency "
        "curve of {name} ({lo} … {hi} keV); y1 is divided by the extrapolated "
        "ε there, the axis takes no ε of its own"),
    "msg.core.y2p.curve_empty_at_line": (
        "y1 has no value at E = {e} keV: the line lies outside the efficiency "
        "curve of {name} ({lo} … {hi} keV) and is not drawn there — the axis "
        "holds for the channels divided by ε"),
    "msg.core.y2p.curve_assumed": (
        "{name} is divided by its efficiency curve: the axis assumes y1 is "
        "divided by ε at the line too — enter E to have it checked"),
    "msg.core.y2p.already_rate": "y1 shows counts per second already: factor 1",
    "msg.core.y2p.rate_per_eff": "y1 is divided by the efficiency, so is the rate",
    "msg.core.y2p.eff_already": (
        "y1 is divided by the efficiency of {name} already: ε is not applied "
        "again"),
    "msg.core.y2p.other_livetimes": (
        "the axis holds for {name} (live time {t} s); {n} other plotted "
        "spectra have another live time"),
    "msg.core.y2p.explain_rate_1": "y2 = y (y1 shows counts per second).",
    "msg.core.y2p.explain_rate": (
        "y2 = y / t_live = y / {t} s ({name}) = {k}·y in 1/s."),
    "msg.core.y2p.explain_activity": "y2 = {formula} = {k}·y in {unit}.",
    "msg.core.y2p.notes": "Second y axis: {notes}",
    "msg.core.not_a_spectrum": "{name} could not be read as a spectrum",
    "msg.core.no_meas_tim": "{name} has no live and real time ($MEAS_TIM)",
    "msg.core.eff_missing": (
        "{name}: curve mode, but there is no efficiency curve (neither its "
        "own nor a shared one) — divided by {divisor}"),
    "msg.core.eff_extrapolated_label": "ε extrapolated",
    "msg.core.eff_extrapolated_in": "{name}: ε extrapolated at {ranges}",
    "msg.core.eff_empty_channels": "{name}: {n} channels without a usable ε not drawn",
    "msg.core.eff_empty_channel_one": "{name}: 1 channel without a usable ε not drawn",
    "msg.core.eff_sum_empty": (
        "{name}: {n} channels with counts outside the efficiency curve went in as 0"),
    "msg.core.eff_sum_empty_one": (
        "{name}: 1 channel with counts outside the efficiency curve went in as 0"),
    "msg.core.eff_roi_empty": (
        "{name}: ROI ({roi}) contains {n} channels without a usable ε, counted 0"),
    "msg.core.eff_roi_empty_one": (
        "{name}: ROI ({roi}) contains 1 channel without a usable ε, counted 0"),
    "msg.core.eff_roi_outside": (
        "{name}: ROI ({roi}) lies wholly outside the efficiency curve: no "
        "corrected value (0)"),
    "msg.core.eff_outside_note": "Efficiency curve outside its range: {notes}",
    "msg.core.no_timestamp": "no timestamp — enter one",
    "msg.core.eff_own_curve": "own curve",
    "msg.core.eff_shared_curve": "shared curve",
    "msg.core.eff_no_energy": "{which}, but no line energy (no calibration)",
    "msg.core.eff_not_covered": "{which} does not cover {energy:.2f} keV",
    "msg.core.eff_at": "{which} at {energy:.2f} keV",
    "msg.core.eff_curve_mode_no_curve": "curve mode, but there is no curve",
    "msg.core.eff_scalar_one": "scalar 1, no curve",
    "msg.core.eff_unknown": "unknown ({why})",
    "msg.core.eff_scalar": "scalar {value}",
    "msg.core.eff_preset_curve": "preset curve {name}",
    "msg.core.override_unused": "Calibration override of %s not used: %s",
    "msg.core.cal_needs_k0_k1": "a calibration needs at least k0 k1",
    "msg.core.not_saved_unread": (
        "{name} was not saved: it could not be read when plotSPE started "
        "({problem})"),
    "msg.core.not_written_while": "not written while {problem}",
    "msg.core.decay.what_net_area": "the net area",
    "msg.core.decay.what_half_life": "the half-life",
    "msg.core.decay.what_time_difference": "the time difference",
    "msg.core.decay.what_live_time": "the live time",
    "msg.core.decay.what_real_time": "the real time",
    "msg.core.decay.what_efficiency": "the efficiency",
    "msg.core.decay.what_p_gamma": "the emission probability",
    "msg.core.decay.uncertainty_of": "the uncertainty of {what}",
    "msg.core.decay.not_a_number": "{what} is not a number",
    "msg.core.decay.not_finite": "{what} is not a finite number",
    "msg.core.decay.sigma_negative": (
        "the uncertainty of {what} must not be negative"),
    "msg.core.decay.unknown_unit": (
        "unknown half-life unit {unit!r} (use s, min, h, d or a)"),
    "msg.core.decay.half_life_positive": "the half-life must be positive",
    "msg.core.decay.half_life_too_large": (
        "the half-life is too large to compute with"),
    "msg.core.decay.half_life_sigma_too_large": (
        "the uncertainty of the half-life is too large to compute with"),
    "msg.core.decay.half_life_too_short": (
        "the half-life is too short to compute with (below {limit:g} s)"),
    "msg.core.decay.lambda_t_too_large": (
        "lambda * real time cannot be represented (too large)"),
    "msg.core.decay.lambda_positive": "the decay constant must be positive",
    "msg.core.decay.live_positive": (
        "the live time must be positive (it is {value:g} s)"),
    "msg.core.decay.real_positive": (
        "the real time must be positive (it is {value:g} s)"),
    "msg.core.decay.target_too_early": (
        "the target time lies too far before the measurement for this "
        "half-life: the count rate there is too large to be represented"),
    "msg.core.decay.rate_too_large": (
        "the count rate cannot be represented (too large)"),
    "msg.core.decay.rate_sigma_too_large": (
        "the uncertainty of the count rate cannot be represented (too "
        "large)"),
    "msg.core.decay.eff_not_known": "the efficiency is not known",
    "msg.core.decay.p_not_known": "the emission probability is not known",
    "msg.core.decay.eff_positive": "the efficiency must be positive",
    "msg.core.decay.p_positive": "the emission probability must be positive",
    "msg.core.decay.rate_negative": "the count rate is negative — no activity",
    "msg.core.decay.divisor_unusable": (
        "efficiency × emission probability cannot be computed with ({eps:g} "
        "× {p:g})"),
    "msg.core.decay.activity_too_large": (
        "the activity cannot be represented (too large)"),
    "msg.core.decay.activity_sigma_too_large": (
        "the uncertainty of the activity cannot be represented (too large)"),
    "msg.core.decay.dead_time_warning": (
        "Dead time {dead} and lambda*t_real = {x:.2f}: the correction "
        "assumes a constant live fraction during the measurement — with a "
        "strongly decaying source and a high dead time that is only an "
        "approximation."),
    "msg.core.decay.not_representable": (
        "the value cannot be represented ({why})"),
    "msg.core.decay.too_large": "too large",
    "msg.core.decay.eff_unknown_rates": (
        "efficiency unknown — only count rates"),
    "msg.core.decay.p_unknown_rates": (
        "emission probability unknown — only count rates"),
    "msg.core.decay.net_not_positive": (
        "the net area is not positive — no activity"),
    "msg.core.decay.decayed_away_bq": "below {limit:g} Bq — decayed away",
    "msg.core.decay.decayed_away": "below {limit:g} — decayed away",
    "msg.core.decay.no_date_mea": (
        "the spectrum has no measurement date ($DATE_MEA is empty) — enter "
        "the timestamp yourself"),
    "msg.core.decay.date_mea_unreadable": (
        "the measurement date {text!r} is not readable as MM/DD/YYYY "
        "HH:MM:SS — enter the timestamp yourself"),
    "msg.core.decay.not_a_timestamp": (
        "{text!r} is not a timestamp (YYYY-MM-DD HH:MM:SS)"),
    "msg.core.decay.start_outside": (
        "timestamp minus real time lies outside the calendar"),
    "msg.core.decay.no_meas_tim": (
        "the spectrum has no usable live/real time ($MEAS_TIM)"),
    "msg.core.cal.unequal": "x and y must be 1-d sequences of equal length",
    "msg.core.cal.too_few": (
        "need at least {n} points for a degree-{degree} fit, got {got}"),
    "msg.core.cal.too_few_distinct": (
        "need at least {n} DISTINCT x values for a degree-{degree} fit "
        "(duplicate points make the polynomial ambiguous)"),
    "msg.core.cal.sigma_positive": "sigmas must be positive",
    "msg.core.cal.degenerate": (
        "degenerate fit: calibration points are collinear or too clustered "
        "for this polynomial degree (condition number {cond})"),
    "msg.core.cal.degree": "degree must be 1..3, got {degree!r}",
    "msg.core.cal.invert_linear": (
        "need at least a linear calibration to invert"),
    "msg.core.cal.zero_derivative": (
        "cannot invert calibration at {energy} keV: zero derivative at "
        "channel {ch:.3f} (extremum of the polynomial)"),
    "msg.core.cal.no_convergence": (
        "energy_to_channel({energy} keV) did not converge within {n} Newton "
        "iterations"),
    "msg.core.eff.not_stored": (
        "not a stored efficiency curve: format={format!r}"),
    "msg.core.eff.degree": "degree must be 1..5, got {degree!r}",
    "msg.core.eff.energies": "energies must be > 0 (log-log model)",
    "msg.core.eff.efficiencies": "efficiencies must be > 0 (log-log model)",
    "msg.core.eff.activity": "activity_bq must be > 0",
    "msg.core.eff.live_time": "live_time_s must be > 0",
    "msg.core.eff.no_lines": "nuclide_lines is empty",
    "msg.core.eff.preset_unknown": (
        "unknown efficiency preset {name!r} (known: {known})"),
    "msg.core.eff.preset.daniele.description": (
        "Ge(Li) detector, measured with Am-241, Ba-133, Cs-137 and Eu-152 "
        "(12 lines, 121.78–1408 keV); log-log curve refitted (A044)"),
    "msg.core.eff.preset.daniele.valid_for": "valid for Kölner Burg",
    "msg.core.auto.no_rebin_factor": (
        "no rebin factor set (setting \"rebin_factor\" - Spectra > Rebin… or "
        "Settings > Automation at start… store it)"),
    "msg.core.auto.bad_rebin_factor": (
        "rebin factor {text!r} is not a whole number >= 2 (setting "
        "\"rebin_factor\")"),
    "msg.core.auto.not_positive": (
        "{what} {text!r} is not a positive number (setting \"{key}\")"),
    "msg.core.auto.what_fwhm": "peak search FWHM",
    "msg.core.auto.what_threshold": "peak search threshold",
    "msg.core.auto.bad_decay_target": (
        "decay target time {text!r} is not a timestamp YYYY-MM-DD HH:MM:SS "
        "(setting \"decay_target\")"),
    "msg.core.batch.no_spectra": "no spectra to evaluate",
    "msg.core.batch.no_energies": (
        "peak mode without target energies - set them in Analysis > Batch "
        "evaluation… (or in the \"batch_eval\" key of the configuration)"),
    "msg.core.math.efficy_zero": "efficy must not be 0 (no division by 0)",
    "msg.core.math.livetime_zero": "livetime must not be 0 (no division by 0)",
    "msg.core.math.unexpected_type": "unexpected type in the list: {kind}",
    "msg.core.roi.count_not_a_number": (
        "the second element after '$ROI:' must be a number"),
    "msg.core.roi.not_a_roi_list": (
        "the list must start with '$ROI:' and hold at least two elements"),
    "msg.core.gnuplot_not_found": (
        "gnuplot could not be started (tried {exe!r}). Install gnuplot and "
        "put it on PATH, or — for a built program — bundle it by placing a "
        "gnuplot/ folder (with bin/gnuplot.exe or bin/gnuplot) in the repo "
        "root before building (packaging/build.bat or build.sh)."),
    # --- A049: gnuplot missing — what to do, per platform
    "msg.core.gnuplot_missing": (
        "gnuplot could not be started (tried {exe!r}) — the plots of the "
        "gnuplot engine need it. {install}"),
    "msg.core.gnuplot_install.windows": (
        "Install gnuplot from http://www.gnuplot.info (the Windows "
        "installer; tick \"Add application directory to your PATH\"), then "
        "start plotSPE again."),
    "msg.core.gnuplot_install.macos": (
        "Install gnuplot, e.g. with Homebrew: brew install gnuplot — then "
        "start plotSPE again."),
    "msg.core.gnuplot_install.linux": (
        "Install gnuplot with the package manager of your distribution, e.g. "
        "sudo apt install gnuplot (Debian/Ubuntu) or sudo dnf install gnuplot "
        "(Fedora) — then start plotSPE again."),
    "msg.core.batch.not_positive": (
        "{what} must be a positive number, not {value}"),
    "msg.core.batch.what_tolerance": "tolerance",
    "msg.core.batch.what_fwhm": "expected FWHM",
    "msg.core.batch.what_threshold": "threshold",
    "msg.core.batch.what_width": "evaluation width",
    "msg.core.batch.bad_mode": "mode must be one of {modes}, not {value}",
    "msg.core.batch.energy_nan": "target energy {value} is not a number",
    "msg.core.batch.tolerance_count": (
        "{tolerances} tolerances for {energies} target energies"),
    "msg.core.batch.not_whole": (
        "{name} must be a whole number >= 1, not {value}"),
    "msg.core.csv_to_xlsx_failed": (
        "An error occurred while converting '{csv}' to '{xlsx}': {error}"),
    # --- A042: Help → Quick guide / Documentation / About
    "dialog.help.title": "plotSPE — Quick guide",
    "dialog.help.unreadable": "The user guide could not be opened:\n%s\n(%s)",
    "dialog.documentation.title": "plotSPE — Documentation",
    "dialog.documentation.missing": (
        "The documentation (the HTML handbook) has not been built yet:\n"
        "{path}\n\n"
        "Build it once in the plotSPE folder with\n"
        "    {command}\n"
        "(it needs the packages of requirements-docs.txt). The quick guide, "
        "Help → Quick guide (F1), works without it."),
    "dialog.documentation.not_opened": (
        "The documentation could not be opened in a browser. Open it by "
        "hand:\n{path}"),
    "dialog.about.title": "About plotSPE",
    "dialog.about.summary": (
        "Plotting and processing of Maestro/GammaVision .spe gamma spectra."),
    "dialog.about.author": "Author: {author}",
    "dialog.about.license": "License: {license}",
    "dialog.about.third_party": (
        "Third-party: pyGnuplot <code>gp</code> class by Ben Schneider (MIT)"),
    "dialog.about.warranty": (
        "Free software under the GNU GPL, version 3 or later: you may "
        "redistribute and modify it under its terms (see LICENSE). It "
        "comes with ABSOLUTELY NO WARRANTY."),
    "dialog.about.nucdb": (
        "Nuclide database: <code>{location}</code><br>data version {data}, "
        "schema {schema}{automatic}"),
    "dialog.about.nucdb_automatic": " (automatic)",
    "dialog.about.nucdb_none": "Nuclide database: none usable — {error}",
    "dialog.about.gnuplot": "Plot engine: {version}",
    "dialog.about.gnuplot_missing": "Plot engine: gnuplot not found ({exe})",
    "dialog.about.gnuplot_optional": (
        "Plot engine: matplotlib — gnuplot was not found ({exe}). gnuplot is "
        "optional: matplotlib draws the preview and every plot. {install}"),
    "dialog.about.docs": "Documentation: <a href=\"{url}\">{path}</a>",
    "dialog.about.docs_missing": (
        "Documentation: not built yet — <code>{command}</code>"),
    "dialog.about.powered": "powered by gnuplot + PySide6",
    # A049: where the settings are saved
    "dialog.about.config": "Settings: <code>{path}</code>",
    # --- A042: the last English console texts of the core
    "msg.core.calibrations_differ": (
        "WARNING: the spectra have different energy calibrations ({listed}). "
        "Channelwise {operation} combines counts that lie at different "
        "energies. The result is computed channel by channel as before; to "
        "match the energies use the energy-aligned variant (menu Export > "
        "\"{menu}\" in the window)."),
    "msg.core.calibrations_differ.add": "add",
    "msg.core.calibrations_differ.subtract": "subtract",
    "msg.core.calibrations_differ.menu_add": "Add (energy-aligned)",
    "msg.core.calibrations_differ.menu_subtract": "Subtract (energy-aligned)",
    "msg.core.cal.not_applicable": (
        "a calibration of degree {degree} cannot be applied - at most "
        "quadratic (k0 k1 k2)"),
    "msg.core.textspec.no_calibration": (
        "{name}: no energy calibration (neither {par} nor an entry in {cal}) "
        "— shown over channels"),
    "msg.core.textspec.par_unreadable": (
        "{name}: {par} holds no coefficients — no energy calibration"),
    "msg.core.textspec.par_channels": (
        "{name}: {par} gives no energy unit — no energy calibration"),
    "msg.core.textspec.par_unit": (
        "{name}: the calibration in {par} is in {unit}, not keV — not used"),
    "msg.core.textspec.degree": (
        "{name}: a calibration of degree {degree} is not used (at most "
        "quadratic)"),
    "msg.core.textspec.no_times": (
        "{name}: no live/real time in the file (\"# Live time … seconds\") "
        "— 0 s is used"),
    "msg.core.textspec.no_live": (
        "{name}: live time missing in the file — the real time ({seconds} s) "
        "is used for both (dead time 0)"),
    "msg.core.textspec.no_real": (
        "{name}: real time missing in the file — the live time ({seconds} s) "
        "is used for both (dead time 0)"),
    "msg.core.live_exceeds_real": (
        "{name}: the live time ({live} s) is longer than the real time "
        "({real} s) — dead time shown as 0; the rates use the times as given"),
    "msg.core.config_elsewhere": (
        "The settings beside the program ({old}) are not read: that folder "
        "cannot be written. plotSPE keeps its settings in {new} now — copy "
        "the file there to take them along."),
    "msg.core.hdtv_uncalibrated": (
        "{name}: no energy calibration — exported without one (no line in "
        "the calibration list, no .cal)"),
    "msg.core.textspec.decimals": (
        "{name}: {n} channel contents are no whole numbers — kept as "
        "decimals; Add, Subtract and Rebin round their results"),
    "msg.core.chn.used_existing": "Used existing {name}",
    "msg.core.chn.created": "Created {name}",
    "msg.core.chn.differs": "{twin} differs from {chn} (older measurement?)",
    "msg.core.chn.used_matching": "{differs} — used matching {name}",
    "msg.core.chn.exported_new": "{differs} — exported from new {name}",
    "msg.core.chn.in_memory": (
        "Could not write a .spe next to {chn} ({error}) — reading the .chn "
        "in memory"),
    "msg.core.chn.in_memory_differs": (
        "{differs}; Could not write a .spe next to {chn} ({error}) — reading "
        "the .chn in memory"),
    "msg.core.chn.not_chn": "not a .chn file",
    "msg.core.chn.not_spe": "not a .spe file",
    "msg.core.chn.same_exists": "{name} already exists (same measurement)",
    "msg.core.chn.matching_exists": "{differs}; matching {name} already exists",
    "msg.core.chn.other_exists": (
        "{name} already exists and holds another measurement — not "
        "overwritten"),
    "msg.core.chn.appeared": "{name} appeared meanwhile — not overwritten",
    "msg.core.chn.written_now": "written in this run - not converted back",
    "msg.core.chn.left_alone": "neither .spe nor .chn - left alone",
    "msg.core.chn.summary": (
        "Converted: {written}   Skipped: {skipped}   Errors: {failed}"),
    "msg.core.chn.written_heading": "Written:",
    "msg.core.chn.skipped_heading": "Skipped:",
    "msg.core.chn.failed_heading": "Errors:",
    # --- Console lines of the automation and the command-line runs (A041)
    "msg.console.gui_unreadable_kept": (
        "[gui_modern] %s; starting from defaults, the file is kept"),
    "msg.console.gui_defaults": "[gui_modern] %s; starting from defaults",
    "msg.console.gui_using_defaults": "[gui_modern] %s; using defaults",
    "msg.console.gui_not_moved": (
        "[gui_modern] could not move the unreadable config aside: %s"),
    "msg.console.gui_not_migrated": (
        "[gui_modern] could not migrate legacy store: %s"),
    "msg.console.gui_not_written": (
        "[gui_modern] could not write config store: %s"),
    "msg.console.gui_session_unusable": (
        "[gui_modern] session %r holds no usable configuration"),
    "msg.console.energy_cal_unused": "energy_cal of %s not used: %s",
    "msg.console.configs_given": (
        "Automation: %d configuration files given, the last one counts."),
    "msg.console.plot_no_mpl": (
        "Auto plot: matplotlib engine requested but matplotlib is not "
        "installed."),
    "msg.console.plot_wrote": "Auto plot: wrote %s",
    "msg.console.no_latex": (
        "Auto plot: LaTeX not found — matplotlib sets the text without "
        "LaTeX (the setting stays on)."),
    "msg.console.no_dvipng": (
        "Auto plot: dvipng not found — matplotlib sets the text without "
        "LaTeX (the setting stays on)."),
    "msg.console.gnuplot_stand_in": (
        "Auto plot: gnuplot not found — plotting with matplotlib (gnuplot "
        "is optional)."),
    "msg.console.plot_gnuplot_failed": (
        "Auto plot: gnuplot failed (exit code %d)."),
    "msg.console.plot_not_written": "Auto plot: could not write %s",
    "msg.console.add_too_few": "Auto add: need at least two spectra.",
    "msg.console.subtract_too_few": (
        "Auto subtract: need at least two spectra."),
    "msg.console.saved": "File successfully saved as: %s",
    "msg.console.own_export_skipped": "skipped: %s (export of %s)",
    "msg.console.same_measurement_skipped": (
        "skipped: %s (same measurement as %s)"),
    "msg.console.duplicate_skipped": "given twice, used once: %s",
    "msg.console.plot_no_screen": (
        "Auto plot: no screen here — the plot goes to a PNG file instead of "
        "the window (choose pdf or png as output to decide yourself)."),
    "msg.console.unknown_mode": (
        "Unknown automation %r — nothing done. Choose one in the window "
        "(Settings › Automation at start…) or use the command line "
        "(plotspe --help)."),
    "msg.console.nothing_written": "%s: %s - nothing written.",
    "msg.console.batch_summary": (
        "%s: %d spectra, %d rows (found %d, not found %d, other %d)"),
    "msg.console.rebin_skipped": (
        "%s: %s: not readable or fewer than %d channels - skipped"),
    "msg.console.no_stored_cal": (
        "no stored energy calibration for these spectra (Analysis > Energy "
        "calibration… > Apply stores one per spectrum)"),
    "msg.console.no_cal_skipped": (
        "%s: %s: no stored energy calibration - skipped"),
    "msg.console.unreadable_skipped": "%s: %s: not readable - skipped",
    "msg.console.no_spectra": "no spectra",
    "msg.console.peaks_summary": "%s: %d spectra, %d peaks",
    "msg.console.no_target": (
        "no target time set (setting 'decay_target' - Settings > Automation "
        "at start… or the decay dialog store it)"),
    "msg.console.no_target_skipped": "%s: %s: no target time - skipped",
    "msg.console.no_known_nuclide": (
        "no ROI with a known nuclide in these spectra"),
    "msg.console.decay_summary": "%s: %d ROIs, %d evaluated",
    "msg.console.config_not_applied": (
        "Automation: configuration not applied — %s. Nothing was done."),
    "msg.console.mode": "Automation: %s",
    "msg.console.error": "Automation error (%s): %s",
    "msg.console.config_unusable": (
        "The configuration file is unusable (%s); using defaults."),
    "msg.console.config_unavailable": "%s; using defaults.",
    "msg.console.third_coefficient": "third calibration coefficient invalid!",
    "msg.console.no_coefficients": (
        "Error: No number for calibration coefficients found"),
    "msg.console.csv_converted": (
        "File '%s' has been successfully converted to '%s'."),
    "msg.console.more_spectra": "Error! More spectra needed!",
    # --- The command line plotspe: help, errors (A041)
    "cli.exit.0": "done: the outputs are written (plot: shown or written)",
    "cli.exit.1": (
        "the run failed (an error while running, gnuplot/matplotlib missing "
        "or failed); outputs written before the error stay"),
    "cli.exit.2": (
        "wrong call: unknown option, missing or unusable required "
        "parameter, input file missing or not a spectrum, unusable "
        "--config; nothing is written"),
    "cli.exit.3": (
        "the run had nothing to write (e.g. every spectrum skipped, no ROI "
        "with a known nuclide); nothing is written"),
    "cli.epilog": (
        "Every command takes .spe/.sep/.chn files and text spectra, and "
        "folders\n(all spectra directly in them, without plotSPE's own HDTV "
        "exports).\nNothing is ever overwritten; every written file is "
        "printed.\n\nexit codes:\n"),
    "cli.inputs_folders": "spectrum files (.spe, .sep, .chn) or folders",
    "cli.config": (
        "take settings, spectrum rows and extras (ROIs, calibration, "
        "efficiency, nuclide assignments, batch evaluation) from this "
        "configuration (applied for this run only)"),
    "cli.set": (
        "set one setting (a key of config2 in plotConfig.json, e.g. "
        "xlabel=Energy); may be repeated"),
    "cli.output": (
        "name of the output without extension (%s); default: the setting "
        "outputname (Output)"),
    "cli.output_plot": "the plot file",
    "cli.efficiency": (
        "efficiency of every spectrum (a divisor > 0); default: 1 or the "
        "rows of --config"),
    "cli.efficiency_preset": (
        "built-in efficiency curve for every spectrum (curve mode): {known}"),
    "cli.divide_livetime": "divide by the live time (count rates)",
    "cli.description": (
        "plotSPE on the command line: plot, convert, combine, evaluate and "
        "export gamma spectra without the window."),
    "cli.lang": (
        "language of the messages and the help: en or de (default: the key "
        "language of --config, else the environment variable PLOTSPE_LANG, "
        "else en)"),
    "cli.plot": "plot the spectra (gnuplot window or file)",
    "cli.plot_format": (
        "window, pdf, png or pgf (pgf: matplotlib); default: the setting "
        "outputradio (window)"),
    "cli.plot_engine": (
        "plotting engine; default: the setting plot_engine (gnuplot; "
        "matplotlib when gnuplot is not installed)"),
    "cli.export": "export spectra (csv, xlsx, hdtv, meta, gp)",
    "cli.export_description": "export spectra",
    "cli.export_csv": "<name>.csv next to each spectrum",
    "cli.export_xlsx": "<name>.xlsx (formula workbook) next to each spectrum",
    "cli.export_hdtv": "<name>.spe-hdtv.spc (+ _cal) next to each spectrum",
    "cli.export_meta": "the metadata of the spectra as <output>.txt",
    "cli.export_gp": "gnuplot script <output>.gp with its data",
    "cli.convert": "each .spe into a .chn, each .chn into a .spe, next to it",
    "cli.add": "add the spectra into <output>.spe",
    "cli.subtract": (
        "first spectrum minus the others into <output>.spe (negative counts "
        "set to 0)"),
    "cli.energy_aligned": (
        "resample onto the energy grid of the first spectrum first"),
    "cli.keep_negatives": "keep negative counts",
    "cli.rebin": "<name>_rebin<k>.spe next to each spectrum",
    "cli.factor": "rebin factor, a whole number >= 2 (required)",
    "cli.calibrate": (
        "write <name>_cal.spe with an energy calibration next to each "
        "spectrum"),
    "cli.coefficients": (
        "E = K0 + K1*ch + K2*ch^2 in keV for every spectrum (required "
        "unless --config stores energy_cal); a negative K0 as "
        "--coefficients=-1.2,0.5"),
    "cli.roi_count": "raw ROI counts of the spectra as <output>.txt",
    "cli.find_peaks": (
        "peak list peaks_<date-time>.txt next to the first spectrum"),
    "cli.fwhm_channels": "expected peak FWHM in channels (default 4)",
    "cli.threshold": "significance threshold in sigma (default 3)",
    "cli.evaluate": "batch evaluation (peaks or rois) into one table",
    "cli.evaluate_description": (
        "batch evaluation into one table batch_eval_<date-time>.txt/.xlsx "
        "next to the first spectrum"),
    "cli.evaluate_peaks": "evaluate every spectrum at the target energies",
    "cli.evaluate_rois": "evaluate the ROIs stored in each file",
    "cli.energies": (
        "target energies in keV (required unless --config stores them)"),
    "cli.tolerance": "search window around each target (default 3 keV)",
    "cli.peak_threshold": "peak search threshold (default 3)",
    "cli.fwhm_kev": "expected FWHM in keV (default 2)",
    "cli.width": "evaluation width +- this many FWHM (default 1.5)",
    "cli.table_format": "table format (default txt)",
    "cli.decay": (
        "count rate and activity at a target time per ROI with a known "
        "nuclide: decay_<date-time>.txt"),
    "cli.target": (
        "target time (required unless --config stores one per spectrum)"),
    "cli.no_such_input": "%s: no such file or folder",
    "cli.is_config": "%s is a configuration; pass it with --config",
    "cli.not_a_spectrum": "%s is not a spectrum file (.spe, .sep, .chn)",
    "cli.no_spectra": "no spectrum files in %s",
    "cli.config_error": "--config: %s",
    "cli.set_syntax": "--set %s: expected KEY=VALUE",
    "cli.set_unknown": "--set %s: unknown setting %r",
    "cli.set_bool": "--set %s: %s takes true or false",
    "cli.numbers": "%s %s: expected numbers separated by commas",
    "cli.no_numbers": "%s: no numbers given",
    "cli.output_empty": "--output: the name is empty",
    "cli.efficiency_invalid": "--efficiency %s: not a number > 0",
    "cli.efficiency_preset_error": "--efficiency-preset: %s",
    "cli.efficiency_preset_problem": (
        "the efficiency preset of --config cannot be used: %s"),
    "cli.evaluate_error": "evaluate: %s",
    "cli.too_few": "%s needs at least two spectra",
    "cli.no_target": "no target time: give --target 'YYYY-MM-DD HH:MM:SS'",
    "cli.no_calibration": (
        "no energy calibration: give --coefficients K0,K1[,K2] (or a "
        "--config with energy_cal)"),
    "cli.no_energies": "no target energies: give --energies E1,E2,...",
    "cli.missing_parameter": "%s; give %s",
    "cli.no_matplotlib": (
        "the matplotlib engine needs matplotlib (pip install matplotlib, or "
        "the extra plotspe[mpl])"),
    # --- A049: gnuplot missing, the self-test
    "cli.gnuplot_way_out": "Or plot with --engine matplotlib.",
    "cli.selftest": (
        "check the installation (modules, nuclide data, gnuplot, Qt, "
        "translations, quick guides, licence, configuration folder) and exit: "
        "0 = everything OK, 1 = something is missing"),
    "cli.selftest.title": "plotSPE {version} self-test (Python {python}, {system})",
    "cli.selftest.ok": "OK",
    "cli.selftest.missing": "MISSING",
    "cli.selftest.note": "NOTE",
    "cli.selftest.modules": "modules: {count} imported",
    "cli.selftest.modules_failed": (
        "modules: {failed} of {count} could not be imported — {names}"),
    "cli.selftest.nucdb": (
        "nuclide data: {count} nuclides, data version {version} ({location})"),
    "cli.selftest.nucdb_failed": "nuclide data: {error}",
    "cli.selftest.gnuplot": "gnuplot: {version} at {exe}",
    "cli.selftest.gnuplot_silent": (
        "gnuplot: {exe} is there but '{exe} --version' gave no answer"),
    "cli.selftest.gnuplot_failed": "gnuplot not usable: {problem}",
    "cli.selftest.gnuplot_optional": (
        "gnuplot not found (optional: the matplotlib engine plots without "
        "it): {problem}"),
    "cli.selftest.qt": "Qt: platform plugin {platform!r} started (PySide6 {version})",
    "cli.selftest.qt_failed": "Qt: {error}",
    "cli.selftest.catalog": "translations: {languages}, {count} texts each",
    "cli.selftest.catalog_failed": "translations: {error}",
    "cli.selftest.catalog_lacks": "{language} lacks {count} texts",
    "cli.selftest.qt_translation": "Qt's own texts (OK, Cancel …): {path}",
    "cli.selftest.qt_translation_failed": (
        "Qt's own texts: {file} not found in {folder} — OK, Cancel … stay "
        "English"),
    "cli.selftest.guides": "quick guides: {paths}",
    "cli.selftest.guides_failed": "quick guides: not found — {paths}",
    "cli.selftest.license": "licence: {path}",
    "cli.selftest.license_failed": "licence: LICENSE not found (looked in {path})",
    "cli.selftest.license_package": "licence: {path}; third-party licences: {overview}",
    "cli.selftest.licenses_failed": "licence: the third-party licences are missing — {path} not found",
    "cli.selftest.config": "configuration: {path} ({kind}), folder writable",
    "cli.selftest.config_failed": (
        "configuration: {path} ({kind}) — the folder is missing or not "
        "writable, settings cannot be saved"),
    "cli.selftest.kind.environment": "set by PLOTSPE_CONFIG",
    "cli.selftest.kind.program": "beside the program",
    "cli.selftest.kind.user": "user settings folder",
    "cli.selftest.result_ok": "Result: everything OK",
    "cli.selftest.result_missing": "Result: {count} × MISSING",
    "cli.coefficients_error": "--coefficients: %s",
    "cli.error": "plotspe: error: %s",
    "cli.written": "Written: %s",
    "cli.mode_error": "%s: %s",
    "cli.no_plot": "the plot could not be made (see above)",
    "cli.nothing_written": "nothing written (see above)",
    "cli.missing_package": (
        "the Python package %r is missing (%s); see README, 'Running from "
        "source'"),
    # --- argparse's own texts of the command line (A041)
    "cli.argparse.usage": "usage: ",
    "cli.argparse.positionals": "positional arguments",
    "cli.argparse.options": "options",
    "cli.argparse.optional_arguments": "optional arguments",
    "cli.argparse.help": "show this help message and exit",
    "cli.argparse.version": "show program's version number and exit",
    "cli.argparse.required": "the following arguments are required: %s",
    "cli.argparse.invalid_choice": (
        "invalid choice: %(value)r (choose from %(choices)s)"),
    "cli.argparse.unrecognized": "unrecognized arguments: %s",
    "cli.argparse.expected_one": "expected one argument",
    "cli.argparse.expected_at_most_one": "expected at most one argument",
    "cli.argparse.expected_at_least_one": "expected at least one argument",
    "cli.argparse.argument": "argument %(argument_name)s: %(message)s",
    "cli.argparse.error": "%(prog)s: error: %(message)s\n",
    "cli.argparse.ambiguous": (
        "ambiguous option: %(option)s could match %(matches)s"),
    "cli.argparse.invalid_type": "invalid %(type)s value: %(value)r",
    "cli.argparse.one_of": "one of the arguments %s is required",
    "cli.argparse.not_allowed": "not allowed with argument %s",
    "cli.argparse.ignored": "ignored explicit argument %r",
    "cli.argparse.expected_n": "expected %s argument",
    "cli.argparse.expected_n_plural": "expected %s arguments",
    "cli.argparse.default": " (default: %(default)s)",
}
