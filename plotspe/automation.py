"""Headless batch automation (the classic drag-onto-exe workflow).

The classic tkinter GUI ran the automation modes by building the full GUI,
populating it from the command-line ``.spe`` arguments and then firing the
matching menu action before ``sys.exit()``. With the tkinter GUI removed, the
same batch actions run here without any GUI toolkit: the spectrum arguments are
turned into a :class:`~plotspe.gui_modern.state.GuiState` and dispatched to the
very same :mod:`plotspe.gui_modern.driver` functions the modern GUI uses, so a
batch run produces byte-identical output to clicking the action by hand.

Reached only when the program is started WITH spectrum arguments AND an
``automation_var`` other than "No automation" — see
``plotSPE.should_run_automation``. No arguments, or "No automation", opens the
modern GUI instead.

A ``.json`` configuration among the arguments is applied for this run only:
its method and settings are used, nothing is saved (a batch run never writes
``plotConfig.json``).
"""

from __future__ import annotations

import os
import sys

import plotSPE as _P
from plotspe.core import auto_outputs, chn, configfile, decay, filetypes
from plotspe.core.configfile import show_roi_of, y_axis_of
from plotspe.core.gnuplot_backend import (
    GnuplotTimeout, gp, gp_path, remove_quietly, run_script, run_script_writing,
    screen_available, write_temp_data)
from plotspe.core.gnuplot_script import timeout_message
from plotspe.gui_modern import config_bridge, driver
from plotspe import i18n
from plotspe.i18n import shown, tr
from plotspe.gui_modern.state import (
    APPLY_CAL_MODE, DECAY_MODE, FIND_PEAKS_MODE, REBIN_MODE, GuiState,
    SpectrumRow, efficiency_mode_or_none, next_default_color)


def _state_from_args():
    """Build the working state for a batch run.

    Mirrors the classic startup: the i-th spectrum command-line argument
    takes the i-th stored ``config1`` row, so its per-spectrum colour, line style
    and legend label carry over (the classic path overwrote ``config1[i].file_path``
    with the passed file and kept the rest). Every argument becomes one enabled
    row — there is no upper limit. User ROIs / calibration / efficiency come from
    the modern store, exactly as :func:`config_bridge.load_state` loads them.

    With a ``.json`` configuration among the arguments (of several, the last
    one counts) all of this comes from that configuration instead, applied by
    the same :func:`config_bridge.apply_config_file` the GUI uses — in memory
    only (``persist=False``). An unusable ``.json`` raises ``ConfigError``."""
    _spectra, config_args, _other = filetypes.split_inputs(sys.argv[1:])
    applied = None
    if config_args:
        if len(config_args) > 1:
            print(tr("msg.console.configs_given") % len(config_args))
        store = config_bridge.apply_config_file(config_args[-1], persist=False)
        applied = config_bridge.state_from_store(store)
        config1, config2 = store["config1"], store["config2"]
    else:
        config1, config2 = _P.load_config()
    settings = dict(config2[0]) if config2 else {}
    # a conversion mode takes a folder as its files (A022)
    args = _P.automation_inputs(
        sys.argv[1:], settings.get("automation_var", "No automation"))
    return state_for_run(args, config1, config2, applied)


def run_settings(config2):
    """The settings of a run: ``config2[0]`` over the program's defaults
    (``plotSPE.EXTRA_CONFIG``) — a key the configuration lacks (written by
    hand, or older than the key) takes its default for this run (A051:
    without ``offset_var`` "Auto plot" failed with ``float(None)``). Only
    the run gets them; the stored file is not touched."""
    import copy
    settings = copy.deepcopy(_P.EXTRA_CONFIG[0])
    if config2 and isinstance(config2[0], dict):
        settings.update(config2[0])
    return settings


def state_for_run(args, config1, config2, applied=None):
    """The working state of a run over the spectrum paths *args* (folders
    already expanded): the settings of ``config2[0]``, the i-th ``config1``
    row as the template of the i-th spectrum, the extras (user ROIs,
    calibration, efficiency, nuclide assignments, times, batch evaluation)
    from the state *applied* — or, without one, from the stored config. The
    automation (``_state_from_args``) and the command line
    (:mod:`plotspe.cli`, A038) build their state here."""
    settings = run_settings(config2)
    state = GuiState(rows=[], settings=settings)
    if applied is not None:
        state.user_rois = applied.user_rois
        state.energy_cal = applied.energy_cal
        state.energy_cal_points = applied.energy_cal_points
        state.efficiency = applied.efficiency
        state.efficiency_curves = applied.efficiency_curves
        state.nuclide_assignments = applied.nuclide_assignments
        state.measurement_times = applied.measurement_times
        state.batch_eval = applied.batch_eval
    else:
        state.user_rois = config_bridge.get_user_rois()
        state.energy_cal = config_bridge.get_energy_cal()
        state.energy_cal_points = config_bridge.get_energy_cal_points()
        state.efficiency = config_bridge.get_efficiency()
        state.efficiency_curves = config_bridge.get_efficiency_curves()
        state.nuclide_assignments = config_bridge.get_nuclide_assignments()
        state.measurement_times = config_bridge.get_measurement_times()
        state.batch_eval = config_bridge.get_batch_eval()
    # the nuclide database of this computer's setting (A025; a template
    # does not carry it)
    from plotspe.core import nuclides
    nuclides.set_database_path(config_bridge.get_nuclide_database())
    # ... and its nuclide library (A026: the extended library counts in a
    # batch run as in the window)
    nuclides.set_library(config_bridge.get_nuclide_library())
    # efficiency per argument (A004): the template row's own value and mode;
    # a template row without them (older config, blank slot, no slot) takes
    # eff_var and the mode for new spectra — an old config runs as before
    new_text, new_mode = state.new_spectrum_efficiency()
    for i, arg in enumerate(args):
        tmpl = config1[i] if i < len(config1) else {}
        eff = tmpl.get("efficiency")
        state.rows.append(SpectrumRow(
            file_path=arg,
            color=tmpl.get("button_color") or next_default_color(state.rows),
            line_style=tmpl.get("dropdown_value", "line") or "line",
            label=tmpl.get("small_text", "") or "",
            efficiency=eff if isinstance(eff, str) and eff.strip() else new_text,
            eff_mode=efficiency_mode_or_none(tmpl.get("eff_mode")) or new_mode,
            # y axis (A005) from the template row; without one: primary
            y_axis=y_axis_of(tmpl.get("y_axis")),
            # ROI switch (A030) from the template row; without one: on
            show_roi=show_roi_of(tmpl.get("show_roi")),
        ))
    return state


# Upper bound for an "Auto plot" to a pdf/png file. Generous: a batch run has
# no GUI waiting on it, it only must not hang for ever (see _run_plot).
AUTO_PLOT_TIMEOUT_S = 300

# The file an "Auto plot" for the window writes where no window can be shown
# (A051): PNG, the same the matplotlib engine writes for the window target —
# opens in every image viewer and browser.
NO_SCREEN_TARGET = "png"


def _run_plot(state):
    """Auto plot: write the data file and run gnuplot once over the driver's
    command list. pdf/png terminals write the output file; an interactive
    terminal keeps the window open until it is closed.

    With the matplotlib engine selected — or standing in for a missing
    gnuplot (A057, said on the console) — or a PGF output target, which only
    matplotlib can make, the plot is rendered to ``<outputname>.<ext>`` via the
    matplotlib backend instead.

    Without a screen (:func:`~plotspe.core.gnuplot_backend.screen_available`,
    A051) the gnuplot window would wait for ever: the plot goes to a PNG
    file instead (output name by the rule of the png target), said on the
    console with its path.

    Returns True when the plot was made (the command line's exit code,
    A038), False when not."""
    files = state.enabled_filenames()
    if not files:
        return False
    from plotspe.core import plot_engine
    target = state.get("outputradio")
    # matplotlib also where it stands in for a missing gnuplot (A057)
    engine = plot_engine.effective(state.settings)
    no_screen = False
    if (target == "interactive window"
            and engine != plot_engine.MATPLOTLIB
            and not screen_available()):
        no_screen = True
        state = state.copy()        # the caller's state keeps its target
        state.set("outputradio", NO_SCREEN_TARGET)
        target = NO_SCREEN_TARGET
        print(tr("msg.console.plot_no_screen"))
    if target == "pgf" or engine == plot_engine.MATPLOTLIB:
        from plotspe.core import mpl_backend
        from plotspe.core.fsutil import ensure_unique_filename
        if not mpl_backend.matplotlib_available():
            print(tr("msg.console.plot_no_mpl"))
            return False
        if plot_engine.stands_in(state.settings):
            print(tr("msg.console.gnuplot_stand_in"))
        ext = {"pgf": ".pgf", "pdf": ".pdf", "png": ".png"}.get(target, ".png")
        path = ensure_unique_filename((state.get("outputname") or "Output") + ext)
        # no LaTeX here: the text without it, the setting stays (A058)
        missing = plot_engine.latex_missing(state.settings, ext)
        if missing:
            print(tr({"latex": "msg.console.no_latex",
                      "dvipng": "msg.console.no_dvipng"}[missing]))
        mpl_backend.save(driver.build_plot_series(state),
                         plot_engine.mpl_settings(state.settings, ext), path)
        print(tr("msg.console.plot_wrote") % path)
        return True
    cols = driver.build_data_columns(state, files)
    g = gp.__new__(gp)  # m_str only, no subprocess
    # a data file of its own per run (removed afterwards): a batch started
    # while the GUI or another batch plots must not swap their data
    data_file = write_temp_data(g.m_str(cols), prefix="plotspe_auto_")
    try:
        cmds = driver.build_gp_commands(state, gp_path(data_file))
        timeout = AUTO_PLOT_TIMEOUT_S
        if state.get("outputradio") == "interactive window":
            # a one-shot gnuplot would close the window immediately; hold it
            # open — and wait as long as the user keeps it open (no timeout)
            cmds = cmds + ["pause mouse close"]
            timeout = None
        # One run over a script file, not over stdin: on Windows gnuplot loses
        # characters from the pipe after `set terminal pdf/pngcairo`, so
        # `set output` never took effect. Output names resolve against the cwd.
        try:
            # a failed run removes the output files it started (A010)
            proc, outputs, missing = run_script_writing(
                cmds, os.getcwd(), timeout=timeout, runner=run_script)
        except GnuplotTimeout:
            # e.g. a `pause -1` in the custom commands: on Windows it waits
            # for ever with stdin closed — a batch run must not hang (the
            # custom commands are named only when there are some, A015)
            raise RuntimeError(timeout_message(
                AUTO_PLOT_TIMEOUT_S, state.get("customcommands")))
    finally:
        remove_quietly(data_file)
    # print() stays silent where a windowed exe has no console (stdout None)
    if proc.stdout:
        print(proc.stdout, end="")
    if proc.stderr:
        print(proc.stderr, end="", file=sys.stderr)
    if proc.returncode != 0:
        print(tr("msg.console.plot_gnuplot_failed") % proc.returncode)
    if missing:
        # where the plot should have gone (A010)
        print(tr("msg.console.plot_not_written")
              % ", ".join(os.path.abspath(p) for p in missing))
    ok = proc.returncode == 0 and not missing
    if ok and no_screen:
        # the user asked for a window: where the plot went instead
        for path in outputs:
            print(tr("msg.console.plot_wrote") % os.path.abspath(path))
    return ok


def _say_warnings(prefix, warnings):
    """Calibration warnings of a channelwise Add/Subtract (A020) on the
    console — the result is written as before."""
    for text in warnings:
        _P._say("%s: %s" % (prefix, shown(text)))


def _run_add(state, energy_aligned=False):
    warnings, notes = [], []
    result = driver.add_spectra(state, energy_aligned=energy_aligned,
                                warnings=warnings, notes=notes)
    _say_warnings("Auto add", warnings + notes)
    if result is None:
        print(tr("msg.console.add_too_few"))
        return
    output_name, temp_list, countlist, livet, realt = result
    _P.save_output_file(output_name, temp_list, countlist, livet, realt)


def _run_subtract(state, keep_negatives, energy_aligned=False):
    warnings, notes = [], []
    result = driver.subtract_spectra(state, energy_aligned=energy_aligned,
                                     warnings=warnings, notes=notes)
    _say_warnings("Auto subtract", warnings + notes)
    if result is None:
        print(tr("msg.console.subtract_too_few"))
        return
    output_name, temp_list, countlist, livet, realt = result
    countlist = _P.check_and_handle_negatives(
        countlist, automatisch=True, subzero=keep_negatives)
    _P.save_output_file(output_name, temp_list, countlist, livet, realt)


def _run_roi(state):
    report = driver.roi_raw(state)
    # ROIs with channels without a usable efficiency (A062)
    _say_warnings("Auto ROI count", report.get("eff_notes", []))
    driver.write_roi_report_file(report)


def _run_metadata(state):
    """Auto metadata export: the report of Spectra > Show metadata… as
    ``<outputname>.txt``; its path on the console like every batch output
    (A031 — before it said nothing)."""
    report = driver.metadata(state)
    driver.write_metadata_file(report)
    _P._say(tr("msg.console.saved") % os.path.abspath(report["output_name"]))


def _run_hdtv(state):
    """Auto to HDTV: one line per written file, like the other batch outputs
    (A012 — since A011 dropped the debug lines it said
    nothing at all)."""
    notes = []
    for path in driver.export_hdtv(state, notes=notes) or ():
        _P._say(tr("msg.console.saved") % path)
    _say_warnings("Auto to HDTV", notes)    # uncalibrated spectra (A048)


def _other_arguments(args=None):
    """The command-line arguments that are neither spectrum nor
    configuration (folders replaced by their spectra first) and the other
    files inside a folder argument (A031: before only the
    loose ones were named): a conversion names them in its summary instead
    of passing them by silently. *args*: the arguments of the run (default:
    the command line)."""
    if args is None:
        args = sys.argv[1:]
    expanded = filetypes.expand_folders(args, filetypes.SPECTRUM)
    loose = [a for a in filetypes.split_inputs(expanded)[2]
             if not os.path.isdir(a)]
    return loose + filetypes.other_files_in_folders(args, filetypes.SPECTRUM)


def _run_convert(state, args=None):
    """Auto spe/chn convert (A024; before: "Auto chn-to-spe" and "Auto
    spe-to-chn", whose names still run this): every ``.chn`` argument gets
    a ``.spe`` next to it, every ``.spe`` a ``.chn`` — by the file's
    extension, mixed arguments and folders allowed, nothing overwritten, a
    file written in this run not converted back (``chn.convert_files``).
    Other arguments are named in the summary, which goes to the console
    (with what each ``.chn`` could not take)."""
    report = chn.convert_files(state.enabled_filenames()
                               + _other_arguments(args))
    _P._say(report.summary(i18n.get_language()))
    return report


def _run_batch_eval(state, mode):
    """Auto peak evaluation / Auto ROI evaluation (A024): the batch
    evaluation (``core.batch_eval``) of all spectra of the run with the
    settings of the config key ``"batch_eval"`` (the dialog
    Analysis > Batch evaluation… stores them; missing = the defaults of
    A023), ONE result file ``batch_eval_<YYYYMMDD-HHMM>.txt|.xlsx`` next to
    the first spectrum, never over an existing one. Its path goes to the
    console, and every spectrum that was skipped (uncalibrated .chn,
    unreadable). Peak mode without target energies writes nothing and
    says so."""
    from plotspe.core import batch_eval
    name = state.get("automation_var")
    settings, fmt = batch_eval.settings_from_config(state.batch_eval, mode=mode)
    try:
        paths = state.enabled_filenames()
        path, rows = batch_eval.run_batch(
            paths, settings, fmt,
            overrides=driver.calibration_overrides(state, paths))
    except batch_eval.NothingToEvaluate as exc:
        _P._say(tr("msg.console.nothing_written") % (name, shown(exc)))
        return None
    for row in rows:
        if row.status in (batch_eval.STATUS_UNCALIBRATED,
                          batch_eval.STATUS_UNREADABLE):
            _P._say("%s: %s: %s" % (name, row.file, row.status))
    counts = batch_eval.tally(rows)
    _P._say(tr("msg.console.batch_summary")
            % (name, len(set(r.path for r in rows)), len(rows),
               counts["found"], counts["not_found"], counts["other"]))
    _P._say(tr("msg.console.saved") % os.path.abspath(path))
    return path


# --------------------------------------------------------------------------- #
# A031: the actions that were only in the window
# --------------------------------------------------------------------------- #
def _missing(name, exc):
    """A required parameter is missing or unusable: say so, write nothing."""
    _P._say(tr("msg.console.nothing_written") % (name, shown(exc)))


def _write_spe(result):
    output_name, temp_list, countlist, livet, realt = result
    _P.save_output_file(output_name, temp_list, countlist, livet, realt)
    return output_name


def _run_rebin(state):
    """Auto rebin (A031): every spectrum rebinned by the factor of the
    setting ``rebin_factor`` (Spectra > Rebin… stores it) into
    ``<name>_rebin<factor>.spe`` next to it — energy calibration and ROIs
    transformed as in the window. No factor: nothing written. Returns the
    written paths."""
    name = "Auto rebin"
    try:
        factor = auto_outputs.rebin_factor_of(state.get("rebin_factor"))
    except auto_outputs.MissingParameter as exc:
        _missing(name, exc)
        return []
    written = []
    for path in state.enabled_filenames():
        result = driver.rebin_spectrum(
            state, factor, path=path,
            output_name=auto_outputs.next_to(path, "_rebin%d.spe" % factor))
        if result is None or not result[2]:
            _P._say(tr("msg.console.rebin_skipped") % (name, path, factor))
            continue
        written.append(_write_spe(result))
    return written


def _run_apply_calibration(state):
    """Auto apply energy calibration (A031): every spectrum with a stored
    energy-calibration override (Analysis > Energy calibration… > Apply, or
    a .json carrying ``energy_cal``) is written as ``<name>_cal.spe`` next
    to it with that calibration in the file. Spectra without one are named
    and left alone; none at all: nothing written."""
    name = "Auto apply energy calibration"
    paths = state.enabled_filenames()
    if not any(state.energy_cal_for(p) for p in paths):
        _missing(name, tr("msg.console.no_stored_cal"))
        return []
    written = []
    for path in paths:
        if state.energy_cal_for(path) is None:
            _P._say(tr("msg.console.no_cal_skipped") % (name, path))
            continue
        result = driver.calibrated_spectrum(
            state, path, auto_outputs.next_to(path, "_cal.spe"))
        if result is None:
            _P._say(tr("msg.console.unreadable_skipped") % (name, path))
            continue
        written.append(_write_spe(result))
    return written


def _run_find_peaks(state):
    """Auto find peaks (A031): the peak search of Analysis > Find peaks
    over every spectrum with the settings ``peak_fwhm``/``peak_threshold``,
    ONE peak list ``peaks_<YYYYMMDD-HHMM>.txt`` next to the first spectrum:
    channel, energy and the ROI the window would add (centre +- 5
    channels). Returns its path (None: nothing written)."""
    from plotspe.core.peaks import find_peaks
    from plotspe.core.roi_stats import channel_to_kev
    name = "Auto find peaks"
    try:
        fwhm, threshold = auto_outputs.peak_search_of(state.settings)
    except auto_outputs.MissingParameter as exc:
        _missing(name, exc)
        return None
    paths = state.enabled_filenames()
    if not paths:
        _missing(name, tr("msg.console.no_spectra"))
        return None
    results = []
    for path in paths:
        view = driver.spectrum_view(state, path)
        if view is None or view["path"] != path:
            results.append((path, [], "not readable"))
            continue
        counts = view["counts"]
        peaks = []
        for channel in find_peaks(counts, fwhm=fwhm, threshold=threshold):
            energy = (channel_to_kev(channel, view["koeff"])
                      if view["calibrated"] else None)
            lo, hi = auto_outputs.peak_roi(channel, len(counts))
            peaks.append((channel, energy, lo, hi))
        results.append((path, peaks, None))
    out = auto_outputs.run_output_path(paths[0], auto_outputs.PEAKS_STEM,
                                       _now())
    auto_outputs.write_new_text(out, auto_outputs.peak_list_text(
        results, fwhm, threshold))
    _P._say(tr("msg.console.peaks_summary") % (
        name, len(results), sum(len(p) for _p, p, _n in results)))
    _P._say(tr("msg.console.saved") % os.path.abspath(out))
    return out


def _decay_target(state, path, default):
    """The target time of spectrum *path*: its stored one (decay dialog),
    else *default* (setting ``decay_target``), else None."""
    stored = (state.measurement_time_for(path) or {}).get("target")
    if stored:
        try:
            return decay.parse_timestamp(stored)
        except decay.DecayError:
            pass
    return default


def _run_decay(state):
    """Auto decay correction (A031): count rate and activity at a target
    time for every ROI of every spectrum (file ROIs and stored user ROIs,
    the ROI panel's net areas) whose nuclide is known — stored in the decay
    dialog, else the unambiguous automatic assignment. Target time: the
    spectrum's stored one, else the setting ``decay_target`` — without
    either the spectrum is named and left out. ONE table
    ``decay_<YYYYMMDD-HHMM>.txt`` next to the first spectrum; nothing is
    written when no ROI could be evaluated. Returns its path or None."""
    from plotspe.core import nuclides
    name = "Auto decay correction"
    try:
        default = auto_outputs.decay_target_of(state.get("decay_target"))
    except auto_outputs.MissingParameter as exc:
        _missing(name, exc)
        return None
    paths = state.enabled_filenames()
    targets = {p: _decay_target(state, p, default) for p in paths}
    if not paths or not any(targets.values()):
        _missing(name, tr("msg.console.no_target"))
        return None
    for path in paths:
        if targets[path] is None:
            _P._say(tr("msg.console.no_target_skipped") % (name, path))
    rows, evaluated = [], 0
    for r in driver.roi_analysis(state):
        path = r["path"]
        if targets.get(path) is None:
            continue
        key = decay.area_key(r["lo"], r["hi"])
        stored = state.assignment_for(path, key)
        line, _auto = driver.decay_line(state, path, key, r["centroid_kev"])
        args = (path, r["lo"], r["hi"], r["net"], r["net_sigma"])
        if line is None:
            rows.append(auto_outputs.decay_row(
                *args, note="no nuclide assigned (not unambiguous - assign "
                            "it in the decay dialog)"))
            continue
        how = ("stored" if stored and nuclides.assignment_line(stored)
               is not None else "automatic")
        try:
            ev = driver.decay_evaluate(
                state, path, r["net"], r["net_sigma"], line,
                target=targets[path],
                efficiency=(stored or {}).get("efficiency"),
                efficiency_sigma=(stored or {}).get("efficiency_sigma"),
                centroid_kev=r["centroid_kev"])
        except decay.DecayError as exc:
            rows.append(auto_outputs.decay_row(*args, line=line, how=how,
                                               note=str(exc)))
            continue
        rows.append(auto_outputs.decay_row(*args, line=line, how=how,
                                           evaluated=ev))
        evaluated += 1
    if not evaluated:
        _missing(name, tr("msg.console.no_known_nuclide"))
        return None
    out = auto_outputs.run_output_path(paths[0], auto_outputs.DECAY_STEM,
                                       _now())
    auto_outputs.write_new_text(out, auto_outputs.decay_text(
        rows, sum(1 for p in paths if targets[p] is not None)))
    _P._say(tr("msg.console.decay_summary") % (name, len(rows), evaluated))
    _P._say(tr("msg.console.saved") % os.path.abspath(out))
    return out


def _now():
    """The time of a run (a function, so a test can fix it)."""
    from datetime import datetime
    return datetime.now()


# automation_var value -> handler. Mirrors ``handle_dropdown_selection`` in the
# old tkinter ``main()`` one-for-one. The direct driver actions are resolved
# through ``driver.*`` at call time (not captured here) so they stay patchable.
_DISPATCH = {
    "Auto plot": _run_plot,
    "Auto gp-export": lambda s: driver.export_gp(s),
    "Auto ROI count": _run_roi,
    "Auto add": _run_add,
    "Auto subtract (>= 0)": lambda s: _run_subtract(s, keep_negatives=False),
    "Auto subtract (neg. allowed)": lambda s: _run_subtract(s, keep_negatives=True),
    "Auto spe-to-csv": lambda s: driver.csv_export(s),
    "Auto to xlsx": lambda s: driver.make_xlsx(s),
    "Auto to HDTV": _run_hdtv,
    "Auto metadata export": _run_metadata,
    # A024: one conversion mode, each file by its extension (the old names
    # of a config are mapped onto it: configfile.automation_mode_of)
    configfile.CONVERT_MODE: _run_convert,
    # A024: the batch evaluation, settings from the config key "batch_eval"
    "Auto peak evaluation": lambda s: _run_batch_eval(s, "peaks"),
    "Auto ROI evaluation": lambda s: _run_batch_eval(s, "rois"),
    # the Export menu's energy-aligned variants (A021 Punkt 2)
    "Auto add (energy-aligned)": lambda s: _run_add(s, energy_aligned=True),
    "Auto subtract (energy-aligned, >= 0)": lambda s: _run_subtract(
        s, keep_negatives=False, energy_aligned=True),
    "Auto subtract (energy-aligned, neg. allowed)": lambda s: _run_subtract(
        s, keep_negatives=True, energy_aligned=True),
    # A031: what was only in the window (parameters from the config)
    REBIN_MODE: _run_rebin,
    APPLY_CAL_MODE: _run_apply_calibration,
    FIND_PEAKS_MODE: _run_find_peaks,
    DECAY_MODE: _run_decay,
}

# Modes that make files from spectra: they run on real .spe files — a .chn
# argument gets its .spe next to it first (driver.exports_on_spe).
_SPE_EXPORT_MODES = frozenset({
    "Auto gp-export", "Auto add", "Auto subtract (>= 0)",
    "Auto subtract (neg. allowed)", "Auto spe-to-csv", "Auto to xlsx",
    "Auto to HDTV", "Auto add (energy-aligned)",
    "Auto subtract (energy-aligned, >= 0)",
    "Auto subtract (energy-aligned, neg. allowed)",
    REBIN_MODE, APPLY_CAL_MODE,
})


def console_language(args=None):
    """The language of the automation's console lines (A041): the key
    ``language`` of the run's configuration — the ``.json`` among the
    arguments (of several, the last one), else the stored
    ``plotConfig.json`` (the window's choice) —, else the environment
    variable ``PLOTSPE_LANG``, else English (:func:`plotspe.i18n.choose_language`).
    The written files are English whatever the language."""
    if args is None:
        args = sys.argv[1:]
    config_args = filetypes.split_inputs(args)[1]
    stored = None
    try:
        data = configfile.read_object(config_args[-1] if config_args
                                      else config_bridge.config_path())
        if isinstance(data, dict):
            stored = data.get("language")
    except Exception:  # noqa: BLE001 — an unreadable config is said later
        stored = None
    return i18n.choose_language(config=stored)


def run_automation():
    """Run the automation action over the command-line spectra, then
    return. Any exception is printed rather than raised so a batch of files
    started from a file manager does not pop an unhandled-exception dialog.
    The console lines are in :func:`console_language` (A041); the language
    before is restored afterwards. Returns the exit code of the program:
    1 when the mode needs gnuplot and it is missing (A049,
    :func:`gnuplot_problem`), else 0."""
    previous = i18n.get_language()
    i18n.set_language(console_language())
    try:
        _say_config_elsewhere()
        return _run_automation()
    finally:
        i18n.set_language(previous)


def _say_config_elsewhere():
    """A ``plotConfig.json`` beside the program that is not read (its
    folder cannot be written, A051): say where the settings come from now —
    only when the run uses the stored settings (no ``.json`` among the
    arguments)."""
    from plotspe.core import config_location
    if filetypes.split_inputs(sys.argv[1:])[1]:
        return
    note = config_location.elsewhere_note(_P.CONFIG_LOCATION)
    if note is not None:
        _P._say(shown(note))


def gnuplot_problem(state, mode):
    """Why *mode* cannot run here because gnuplot is missing (a ``Msg``
    that says how to install it), or None (A049). Only "Auto plot" with
    the gnuplot engine needs gnuplot; a PGF file or the matplotlib engine
    do not, nor does any other mode (the gp export only writes the
    script). Where matplotlib stands in for a missing gnuplot (A057:
    gnuplot chosen, matplotlib installed) nothing is missing either — so
    this only stops "Auto plot" when neither engine is there."""
    if mode != "Auto plot":
        return None
    from plotspe.core import plot_engine
    if (state.get("outputradio") == "pgf"
            or plot_engine.effective(state.settings) == plot_engine.MATPLOTLIB):
        return None
    from plotspe.core import gnuplot_backend
    return gnuplot_backend.missing_gnuplot()


def _run_automation():
    try:
        state = _state_from_args()
    except config_bridge.ConfigError as exc:
        print(tr("msg.console.config_not_applied") % shown(exc))
        return 0
    # an old mode name runs as its new one (A024; configfile normalises a
    # loaded config already — this covers a state made otherwise)
    mode = configfile.automation_mode_of(
        state.get("automation_var", "No automation"))
    state.set("automation_var", mode)
    handler = _DISPATCH.get(mode)
    if handler is None:
        # a mode this program does not know (written by hand, from a newer
        # version): say so instead of a run that does nothing (A051)
        print(tr("msg.console.unknown_mode") % mode)
        return 1
    print(tr("msg.console.mode") % mode)
    problem = gnuplot_problem(state, mode)
    if problem is not None:
        # said before anything is written, with what to do (A049)
        print(tr("msg.console.error") % (mode, shown(problem)))
        return 1
    try:
        run_mode(state, mode)
    except Exception as exc:  # noqa: BLE001 — batch runs must not crash-dialog
        print(tr("msg.console.error") % (mode, shown(exc)))
    return 0


#: the modes whose outputs are divided by the spectra's efficiency (A044: a
#: chosen preset that cannot be used stops them before anything is written)
_EFFICIENCY_MODES = frozenset({
    "Auto plot", "Auto gp-export", "Auto ROI count", "Auto add",
    "Auto subtract (>= 0)", "Auto subtract (neg. allowed)",
    "Auto spe-to-csv", "Auto to xlsx", "Auto add (energy-aligned)",
    "Auto subtract (energy-aligned, >= 0)",
    "Auto subtract (energy-aligned, neg. allowed)", DECAY_MODE,
})


def efficiency_problem(state, mode):
    """Why *mode* cannot run with the efficiency of *state* (a ``Msg``), or
    None. The one case (A044): a built-in curve chosen as the shared curve
    (``efficiency["preset"]``) that cannot be used — unknown name, no stored
    curve — while a spectrum in curve mode without its own curve needs it;
    the run would otherwise divide such a spectrum by its scalar without a
    word."""
    if mode not in _EFFICIENCY_MODES:
        return None
    from plotspe.core import efficiency_presets
    problem = efficiency_presets.problem(
        (getattr(state, "efficiency", None) or {}).get("preset"))
    if problem is None:
        return None
    needs = any(r.eff_mode == "curve"
                and state.own_efficiency_curve_dict(r.file_path) is None
                for r in state.rows if r.enabled and r.file_path.strip())
    return problem if needs else None


def run_mode(state, mode, args=None, prefix="Automation"):
    """Run the automation mode *mode* (a key of :data:`_DISPATCH`) over the
    spectra of *state* and return what its handler returns. The modes that
    make files from spectra run on real ``.spe`` files (a ``.chn`` gets
    its ``.spe`` next to it first; the note goes to the console with
    *prefix*). *args*: the arguments of the run (the conversion names the
    other files among them; default: the command line). Exceptions are
    raised — the automation prints them, the command line (A038) turns
    them into its exit code. A chosen efficiency preset that cannot be used
    (:func:`efficiency_problem`) writes nothing and says so."""
    problem = efficiency_problem(state, mode)
    if problem is not None:
        _missing(state.get("automation_var") or mode, problem)
        return None
    # a text spectrum without calibration or times, with decimals (A045):
    # the same notes as the window's status bar, on the console
    from plotspe.core import textspec
    for row in state.rows:
        if row.enabled and row.file_path.strip():
            for note in textspec.notes(row.file_path):
                print("%s:" % prefix, shown(note))
    # an efficiency curve outside its validity range (A062): which spectra
    # are divided by an extrapolated ε where, which channels stay empty —
    # the same note as the window's status bar
    if mode in _EFFICIENCY_MODES:
        note = driver.eff_outside_note(state)
        if note is not None:
            print("%s:" % prefix, shown(note))
    handler = _DISPATCH[mode]
    if args is not None and mode == configfile.CONVERT_MODE:
        handler = lambda s: _run_convert(s, args)  # noqa: E731
    if mode in _SPE_EXPORT_MODES:
        with driver.exports_on_spe(state) as swap:
            for note in swap.notes:
                print("%s:" % prefix, shown(note))
            return handler(state)
    return handler(state)
