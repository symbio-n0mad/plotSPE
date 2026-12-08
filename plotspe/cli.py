"""The command line ``plotspe`` (A038): every automation mode as a command
with explicit options — no automation has to be armed in
``plotConfig.json`` and no configuration is needed.

    plotspe add a.spe b.spe -o sum
    plotspe export csv a.spe --efficiency 2 --divide-livetime
    plotspe rebin messungen/ --factor 4
    plotspe evaluate peaks messungen/ --energies 661.7,1332.5 --format xlsx

Each command builds the working state of a run from its files and options
(:func:`plotspe.automation.state_for_run`) and runs THE automation mode
(:func:`plotspe.automation.run_mode`): the same driver/core functions, the
same output files, byte for byte. The table command -> mode is
:data:`COMMANDS`; every mode of ``automation._DISPATCH`` has a command (or a
reason in :data:`NOT_A_COMMAND`, ``tests/test_cli_a038.py``).

Settings: the program's defaults (``plotSPE.EXTRA_CONFIG``) — the stored
``plotConfig.json`` is NOT read for them (only the nuclide database and
library of this computer are, like the automation does). ``--config
FILE.json`` takes the settings, spectrum rows and extras of that file instead
(applied for this run only, nothing is saved); ``--set KEY=VALUE`` and the
options of a command override them.

Rules as in the automation: nothing is overwritten (a counter or ``x`` is
appended), every written path is printed, a missing or unusable required
parameter or input writes nothing and says so on stderr. Exit codes:
:data:`EXIT_CODES`.

Importing this module (and ``--help``/``--version``) loads neither Qt nor
the program's core; a command loads the core, never PySide6, and
matplotlib only for ``plot --engine matplotlib``/``--format pgf``.

Language (A041): help, messages and errors in English or German —
``--lang en|de`` > the key ``language`` of the ``--config`` file > the
environment variable ``PLOTSPE_LANG`` > English (:func:`language_of`). The
texts are in the catalogue (``cli.*``), argparse's own ones (``usage:``,
``options``, its errors) too (:func:`_argparse_texts`). The written files do
not depend on it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import contextmanager

from plotspe import i18n
from plotspe.i18n import shown, tr

#: exit codes of the command line
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_NOTHING = 3

#: exit code -> the catalogue key of its meaning (A041)
_EXIT_KEYS = {EXIT_OK: "cli.exit.0", EXIT_ERROR: "cli.exit.1",
              EXIT_USAGE: "cli.exit.2", EXIT_NOTHING: "cli.exit.3"}

#: exit code -> its meaning (English; the help shows the language's)
EXIT_CODES = {code: i18n.text_of(key, i18n.DEFAULT)
              for code, key in _EXIT_KEYS.items()}

#: the languages of the command line (A041: every language of the catalogue)
LANGUAGES = tuple(sorted(i18n.CATALOGS))

#: command -> automation mode: (command, flags, mode). Flags select the
#: variant of add/subtract.
COMMANDS = (
    ("plot", "", "Auto plot"),
    ("export gp", "", "Auto gp-export"),
    ("export csv", "", "Auto spe-to-csv"),
    ("export xlsx", "", "Auto to xlsx"),
    ("export hdtv", "", "Auto to HDTV"),
    ("export meta", "", "Auto metadata export"),
    ("convert", "", "Auto spe/chn convert"),
    ("add", "", "Auto add"),
    ("add", "--energy-aligned", "Auto add (energy-aligned)"),
    ("subtract", "", "Auto subtract (>= 0)"),
    ("subtract", "--keep-negatives", "Auto subtract (neg. allowed)"),
    ("subtract", "--energy-aligned", "Auto subtract (energy-aligned, >= 0)"),
    ("subtract", "--energy-aligned --keep-negatives",
     "Auto subtract (energy-aligned, neg. allowed)"),
    ("rebin", "", "Auto rebin"),
    ("calibrate", "", "Auto apply energy calibration"),
    ("roi-count", "", "Auto ROI count"),
    ("find-peaks", "", "Auto find peaks"),
    ("evaluate peaks", "", "Auto peak evaluation"),
    ("evaluate rois", "", "Auto ROI evaluation"),
    ("decay", "", "Auto decay correction"),
)

#: automation modes without a command, with the reason (none: every mode
#: has one)
NOT_A_COMMAND = {}

_MODE_OF = {(command, flags): mode for command, flags, mode in COMMANDS}

PLOT_MODE = "Auto plot"
#: --format of plot -> the setting "outputradio"
PLOT_FORMATS = {"window": "interactive window", "pdf": "pdf", "png": "png",
                "pgf": "pgf"}


class UsageError(Exception):
    """A wrong call: said on stderr, exit code EXIT_USAGE, nothing written."""


# --------------------------------------------------------------------------- #
# the parser
# --------------------------------------------------------------------------- #
def _version():
    import plotspe
    return plotspe.__version__


def _epilog():
    import textwrap
    codes = "\n".join(
        textwrap.fill(tr(key), 76, initial_indent="  %d  " % code,
                      subsequent_indent="     ")
        for code, key in sorted(_EXIT_KEYS.items()))
    return tr("cli.epilog") + codes


def _inputs(sp):
    # every command takes folders (A048)
    sp.add_argument(
        "inputs", nargs="+", metavar="FILE_OR_FOLDER",
        help=tr("cli.inputs_folders"))
    sp.add_argument("--config", metavar="JSON", help=tr("cli.config"))
    sp.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help=tr("cli.set"))


def _output(sp, what):
    sp.add_argument("-o", "--output", metavar="NAME",
                    help=tr("cli.output") % what)


#: the keys of the built-in efficiency curves (A044) for the help text —
#: the same as ``plotspe.core.efficiency_presets.PRESETS`` (a test checks),
#: written out here so the help loads nothing of the program's core
EFFICIENCY_PRESETS = ("daniele",)


def _efficiency(sp, scalar=True):
    """``--efficiency`` (a scalar divisor) and/or ``--efficiency-preset`` (a
    built-in curve, A044) — not both at once."""
    where = sp.add_mutually_exclusive_group() if scalar else sp
    if scalar:
        where.add_argument("--efficiency", metavar="E",
                           help=tr("cli.efficiency"))
    where.add_argument("--efficiency-preset", metavar="NAME",
                       help=tr("cli.efficiency_preset",
                               known=", ".join(EFFICIENCY_PRESETS)))


def _livetime(sp):
    sp.add_argument("--divide-livetime", action="store_true",
                    help=tr("cli.divide_livetime"))


def _command(sub, name, help_text):
    sp = sub.add_parser(name, help=help_text, description=help_text)
    _inputs(sp)
    return sp


class _Parser(argparse.ArgumentParser):
    """argparse without abbreviated options (A042): the
    language and the configuration are read from ``--lang``/``--config``
    before the parser exists (:func:`language_of`), so an abbreviation
    such as ``--la de`` would be accepted and still run in English. The
    subcommands are of this class too (argparse makes them of the parent's
    class)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)


def build_parser():
    """The argparse parser of ``plotspe`` (light: imports nothing of the
    program) — its help in the current language (argparse's own texts:
    build and use it inside :func:`_argparse_texts`)."""
    parser = _Parser(
        prog="plotspe", description=tr("cli.description"),
        epilog=_epilog(), formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version",
                        version="plotspe %s" % _version())
    parser.add_argument("--lang", choices=LANGUAGES, default=None,
                        help=tr("cli.lang"))
    parser.add_argument("--selftest", action="store_true",
                        help=tr("cli.selftest"))
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    sp = _command(sub, "plot", tr("cli.plot"))
    sp.set_defaults(cmd="plot")
    _output(sp, tr("cli.output_plot"))
    sp.add_argument("--format", choices=sorted(PLOT_FORMATS),
                    help=tr("cli.plot_format"))
    sp.add_argument("--engine", choices=("gnuplot", "matplotlib"),
                    help=tr("cli.plot_engine"))
    _efficiency(sp)
    _livetime(sp)

    export = sub.add_parser("export", help=tr("cli.export"),
                            description=tr("cli.export_description"))
    exp = export.add_subparsers(dest="kind", metavar="KIND")
    exp.required = True
    sp = _command(exp, "csv", tr("cli.export_csv"))
    sp.set_defaults(cmd="export csv")
    _efficiency(sp)
    _livetime(sp)
    sp = _command(exp, "xlsx", tr("cli.export_xlsx"))
    sp.set_defaults(cmd="export xlsx")
    _efficiency(sp)
    sp = _command(exp, "hdtv", tr("cli.export_hdtv"))
    sp.set_defaults(cmd="export hdtv")
    sp = _command(exp, "meta", tr("cli.export_meta"))
    sp.set_defaults(cmd="export meta")
    _output(sp, ".txt")
    sp = _command(exp, "gp", tr("cli.export_gp"))
    sp.set_defaults(cmd="export gp")
    _output(sp, ".gp")
    _efficiency(sp)
    _livetime(sp)

    sp = _command(sub, "convert", tr("cli.convert"))
    sp.set_defaults(cmd="convert")

    for name, key in (("add", "cli.add"), ("subtract", "cli.subtract")):
        sp = _command(sub, name, tr(key))
        sp.set_defaults(cmd=name)
        _output(sp, ".spe")
        _efficiency(sp)
        sp.add_argument("--energy-aligned", action="store_true",
                        help=tr("cli.energy_aligned"))
        if name == "subtract":
            sp.add_argument("--keep-negatives", action="store_true",
                            help=tr("cli.keep_negatives"))

    sp = _command(sub, "rebin", tr("cli.rebin"))
    sp.set_defaults(cmd="rebin")
    sp.add_argument("--factor", metavar="K", help=tr("cli.factor"))

    sp = _command(sub, "calibrate", tr("cli.calibrate"))
    sp.set_defaults(cmd="calibrate")
    sp.add_argument("--coefficients", metavar="K0,K1[,K2]",
                    help=tr("cli.coefficients"))

    sp = _command(sub, "roi-count", tr("cli.roi_count"))
    sp.set_defaults(cmd="roi-count")
    _output(sp, ".txt")
    _efficiency(sp)
    _livetime(sp)

    sp = _command(sub, "find-peaks", tr("cli.find_peaks"))
    sp.set_defaults(cmd="find-peaks")
    sp.add_argument("--fwhm", metavar="CHANNELS", help=tr("cli.fwhm_channels"))
    sp.add_argument("--threshold", metavar="SIGMA", help=tr("cli.threshold"))

    evaluate = sub.add_parser("evaluate", help=tr("cli.evaluate"),
                              description=tr("cli.evaluate_description"))
    ev = evaluate.add_subparsers(dest="kind", metavar="KIND")
    ev.required = True
    for name, key in (("peaks", "cli.evaluate_peaks"),
                      ("rois", "cli.evaluate_rois")):
        sp = _command(ev, name, tr(key))
        sp.set_defaults(cmd="evaluate " + name)
        if name == "peaks":
            sp.add_argument("--energies", metavar="E1,E2,...",
                            help=tr("cli.energies"))
            sp.add_argument("--tolerance", metavar="KEV",
                            help=tr("cli.tolerance"))
            sp.add_argument("--threshold", metavar="SIGMA",
                            help=tr("cli.peak_threshold"))
        sp.add_argument("--fwhm", metavar="KEV", help=tr("cli.fwhm_kev"))
        sp.add_argument("--width", metavar="FWHM", help=tr("cli.width"))
        sp.add_argument("--format", choices=("txt", "xlsx"),
                        help=tr("cli.table_format"))

    sp = _command(sub, "decay", tr("cli.decay"))
    sp.set_defaults(cmd="decay")
    sp.add_argument("--target", metavar="'YYYY-MM-DD HH:MM:SS'",
                    help=tr("cli.target"))
    _efficiency(sp, scalar=False)
    return parser


#: argparse's own texts (it looks them up through gettext, its module
#: globals ``_`` and ``ngettext``) -> their catalogue key (A041). A text not
#: listed here stays as argparse has it.
_ARGPARSE_TEXTS = {
    "usage: ": "cli.argparse.usage",
    "positional arguments": "cli.argparse.positionals",
    "options": "cli.argparse.options",
    "optional arguments": "cli.argparse.optional_arguments",
    "show this help message and exit": "cli.argparse.help",
    "show program's version number and exit": "cli.argparse.version",
    "the following arguments are required: %s": "cli.argparse.required",
    "invalid choice: %(value)r (choose from %(choices)s)":
        "cli.argparse.invalid_choice",
    "unrecognized arguments: %s": "cli.argparse.unrecognized",
    "expected one argument": "cli.argparse.expected_one",
    "expected at most one argument": "cli.argparse.expected_at_most_one",
    "expected at least one argument": "cli.argparse.expected_at_least_one",
    "argument %(argument_name)s: %(message)s": "cli.argparse.argument",
    "%(prog)s: error: %(message)s\n": "cli.argparse.error",
    "ambiguous option: %(option)s could match %(matches)s":
        "cli.argparse.ambiguous",
    "invalid %(type)s value: %(value)r": "cli.argparse.invalid_type",
    "one of the arguments %s is required": "cli.argparse.one_of",
    "not allowed with argument %s": "cli.argparse.not_allowed",
    "ignored explicit argument %r": "cli.argparse.ignored",
    "expected %s argument": "cli.argparse.expected_n",
    "expected %s arguments": "cli.argparse.expected_n_plural",
    " (default: %(default)s)": "cli.argparse.default",
}


@contextmanager
def _argparse_texts():
    """argparse speaks the current language while the parser is built and
    used: its module globals ``_``/``ngettext`` look the texts of
    :data:`_ARGPARSE_TEXTS` up in the catalogue (English: nothing changes);
    the originals are back afterwards."""
    gettext = getattr(argparse, "_", None)
    plural = getattr(argparse, "ngettext", None)
    if i18n.get_language() == i18n.DEFAULT or gettext is None or plural is None:
        yield
        return

    def translated(text):
        key = _ARGPARSE_TEXTS.get(text)
        return tr(key) if key else gettext(text)

    def translated_plural(singular, many, n):
        return translated(singular if n == 1 else many)
    argparse._, argparse.ngettext = translated, translated_plural
    try:
        yield
    finally:
        argparse._, argparse.ngettext = gettext, plural


def _option_value(argv, name):
    """The value of the option *name* in *argv* (the last one; ``NAME
    VALUE`` or ``NAME=VALUE``), None without it — read before the parser is
    built, so its help is in the language already."""
    value = None
    for i, arg in enumerate(argv):
        if arg == "--":
            break
        if arg == name and i + 1 < len(argv):
            value = argv[i + 1]
        elif arg.startswith(name + "="):
            value = arg[len(name) + 1:]
    return value


def _config_language(path):
    """The key ``language`` of the configuration *path* (None when there is
    none or the file cannot be read — that error is said by the run)."""
    if not path:
        return None
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data.get("language") if isinstance(data, dict) else None


def language_of(argv, environ=None):
    """The language of a run with the arguments *argv* (A041): ``--lang``
    > the key ``language`` of the ``--config`` file > ``PLOTSPE_LANG`` >
    English."""
    return i18n.choose_language(
        _option_value(argv, "--lang"),
        _config_language(_option_value(argv, "--config")), environ)


def mode_of(args):
    """The automation mode a parsed command line runs."""
    flags = []
    if getattr(args, "energy_aligned", False):
        flags.append("--energy-aligned")
    if getattr(args, "keep_negatives", False):
        flags.append("--keep-negatives")
    return _MODE_OF[(args.cmd, " ".join(flags))]


# --------------------------------------------------------------------------- #
# running a command
# --------------------------------------------------------------------------- #
def _spectra(inputs, mode):
    """The spectrum paths of *inputs* (folders expanded like in the
    automation: every command takes folders, A048). Raises UsageError for
    a missing input or a file that is no spectrum."""
    import plotSPE
    from plotspe.core import filetypes
    for path in inputs:
        if not os.path.exists(path):
            raise UsageError(tr("cli.no_such_input") % path)
        if os.path.isdir(path):
            continue
        elif filetypes.is_config(path):
            raise UsageError(tr("cli.is_config") % path)
        elif not filetypes.is_spectrum(path):
            raise UsageError(tr("cli.not_a_spectrum") % path)
    spectra = plotSPE.automation_inputs(list(inputs), mode)
    if not spectra:
        raise UsageError(tr("cli.no_spectra") % ", ".join(inputs))
    return spectra


def _configuration(path):
    """``(config1, config2, extras)`` of the run: the program's defaults,
    or the configuration *path* applied to an empty config (nothing on
    disk changes, the stored plotConfig.json does not enter)."""
    import copy
    import plotSPE
    from plotspe.core import configfile
    from plotspe.gui_modern import config_bridge
    from plotspe.gui_modern.state import GuiState
    defaults = plotSPE.EXTRA_CONFIG[0]
    if not path:
        return [], [copy.deepcopy(defaults)], GuiState()
    try:
        store = configfile.merge_config(
            {}, configfile.read_config_template(path), defaults)
    except configfile.ConfigError as exc:
        raise UsageError(tr("cli.config_error") % shown(exc)) from None
    return (store["config1"], store["config2"],
            config_bridge.state_from_store(store))


_TRUE = ("1", "true", "yes", "on")
_FALSE = ("0", "false", "no", "off")


def _apply_sets(settings, pairs):
    """``--set KEY=VALUE``: a known setting, made the type of its
    default like a value of a configuration file."""
    import plotSPE
    from plotspe.core import configfile
    defaults = plotSPE.EXTRA_CONFIG[0]
    for pair in pairs:
        key, sep, value = pair.partition("=")
        key = key.strip()
        if not sep or not key:
            raise UsageError(tr("cli.set_syntax") % pair)
        if key not in defaults:
            raise UsageError(tr("cli.set_unknown") % (pair, key))
        if isinstance(defaults[key], bool):
            low = value.strip().lower()
            if low not in _TRUE + _FALSE:
                raise UsageError(tr("cli.set_bool") % (pair, key))
            value = low in _TRUE
        settings[key] = configfile._setting_for(key, value, defaults)


def _numbers(text, option):
    try:
        values = [float(v) for v in text.replace(";", ",").split(",")
                  if v.strip()]
    except ValueError:
        raise UsageError(tr("cli.numbers") % (option, text)) from None
    if not values:
        raise UsageError(tr("cli.no_numbers") % option)
    return values


def _settings_of(args, mode, settings):
    """The options of the command into the settings (config2[0])."""
    _apply_sets(settings, args.set)
    settings["automation_var"] = mode
    output = getattr(args, "output", None)
    if output is not None:
        if not output.strip():
            raise UsageError(tr("cli.output_empty"))
        settings["outputname"] = output
    if getattr(args, "efficiency", None) is not None:
        from plotspe.core.validation import is_valid_efficiency
        if not is_valid_efficiency(args.efficiency):
            raise UsageError(tr("cli.efficiency_invalid") % args.efficiency)
        settings["eff_var"] = args.efficiency
    if getattr(args, "divide_livetime", False):
        settings["divliv_var"] = True
    if getattr(args, "format", None) and args.cmd == "plot":
        settings["outputradio"] = PLOT_FORMATS[args.format]
    if getattr(args, "engine", None):
        settings["plot_engine"] = args.engine
    if getattr(args, "factor", None) is not None:
        settings["rebin_factor"] = args.factor
    if args.cmd == "find-peaks":
        if args.fwhm is not None:
            settings["peak_fwhm"] = args.fwhm
        if args.threshold is not None:
            settings["peak_threshold"] = args.threshold
    if getattr(args, "target", None) is not None:
        settings["decay_target"] = args.target


def _batch_settings(args, state):
    """The options of ``evaluate`` into ``state.batch_eval`` (over the
    stored ones of --config)."""
    from dataclasses import replace
    from plotspe.core import batch_eval
    settings, fmt = batch_eval.settings_from_config(state.batch_eval)
    changes = {}
    if getattr(args, "energies", None) is not None:
        changes["energies_kev"] = tuple(_numbers(args.energies, "--energies"))
    for option, field in (("tolerance", "tolerance_kev"), ("fwhm", "fwhm_kev"),
                          ("threshold", "threshold"), ("width", "width_fwhm")):
        value = getattr(args, option, None)
        if value is not None:
            changes[field] = _numbers(value, "--" + option)[0]
    try:
        settings = replace(settings, **changes)
    except (TypeError, ValueError) as exc:
        raise UsageError(tr("cli.evaluate_error") % shown(exc)) from None
    state.batch_eval = batch_eval.config_of(settings, args.format or fmt)


#: the option that gives the parameter a reader of the automation missed
_OPTION_OF = {"Auto rebin": "--factor K",
              "Auto find peaks": "--fwhm CHANNELS / --threshold SIGMA",
              "Auto decay correction": "--target 'YYYY-MM-DD HH:MM:SS'"}


def _use_preset(state, name):
    """``--efficiency-preset NAME`` (A044): the built-in curve becomes the
    shared curve and every spectrum is corrected in curve mode (its divisor
    stays as the fallback) — what the window's "Shared curve" and "Apply to
    all" with Curve store. A spectrum with its own curve (from --config)
    keeps it. An unknown name is a wrong call."""
    from plotspe.core.efficiency import EfficiencyError
    try:
        state.set_efficiency_preset(name)
    except EfficiencyError as exc:
        raise UsageError(tr("cli.efficiency_preset_error") % shown(exc)) \
            from None
    state.set_efficiency_mode("curve")
    for row in state.rows:
        row.eff_mode = "curve"


def _check(mode, state, spectra):
    """A required parameter of *mode* that is missing or unusable: raise
    UsageError (the same readers as the automation, before anything is
    written)."""
    from plotspe import automation
    from plotspe.core import auto_outputs
    problem = automation.efficiency_problem(state, mode)
    if problem is not None:
        raise UsageError(tr("cli.efficiency_preset_problem") % shown(problem))
    try:
        if mode.startswith(("Auto add", "Auto subtract")) and len(spectra) < 2:
            raise UsageError(tr("cli.too_few") % mode)
        if mode == "Auto rebin":
            auto_outputs.rebin_factor_of(state.get("rebin_factor"))
        elif mode == "Auto find peaks":
            auto_outputs.peak_search_of(state.settings)
        elif mode == "Auto decay correction":
            default = auto_outputs.decay_target_of(state.get("decay_target"))
            if not any(automation._decay_target(state, p, default)
                       for p in spectra):
                raise UsageError(tr("cli.no_target"))
        elif mode == "Auto apply energy calibration":
            if not any(state.energy_cal_for(p) for p in spectra):
                raise UsageError(tr("cli.no_calibration"))
        elif mode == "Auto peak evaluation":
            from plotspe.core import batch_eval
            settings, _fmt = batch_eval.settings_from_config(state.batch_eval)
            if not settings.energies_kev:
                raise UsageError(tr("cli.no_energies"))
    except auto_outputs.MissingParameter as exc:
        raise UsageError(tr("cli.missing_parameter")
                         % (shown(exc), _OPTION_OF[mode])) from None


def _plot_engine_problem(state, strict=False):
    """Why the plot cannot be made here (engine missing), or None.

    gnuplot as the stored setting but not installed: matplotlib stands in
    (A057, said on the console by the run) — no problem. Only an explicit
    ``--engine gnuplot`` (*strict*) insists on gnuplot."""
    from plotspe.core import plot_engine
    target = state.get("outputradio")
    engine = (plot_engine.chosen(state.settings) if strict
              else plot_engine.effective(state.settings))
    if target == "pgf" or engine == plot_engine.MATPLOTLIB:
        from plotspe.core import mpl_backend
        if not mpl_backend.matplotlib_available():
            return tr("cli.no_matplotlib")
        return None
    from plotspe.core import gnuplot_backend, mpl_backend
    problem = gnuplot_backend.missing_gnuplot()
    if problem is None:
        return None
    # how to install it, and the way out when there is one (A049)
    text = shown(problem)
    if mpl_backend.matplotlib_available():
        text += " " + tr("cli.gnuplot_way_out")
    return text


def _watched(inputs, spectra, settings):
    """The folders a run can write into: the working folder (outputname),
    the folder of the output name, the folders of the spectra and the
    folder arguments."""
    dirs = {os.getcwd(),
            os.path.dirname(os.path.abspath(settings.get("outputname")
                                            or "Output"))}
    dirs.update(os.path.dirname(os.path.abspath(p)) for p in spectra)
    dirs.update(os.path.abspath(p) for p in inputs if os.path.isdir(p))
    return sorted(d for d in dirs if os.path.isdir(d))


def _snapshot(dirs):
    out = {}
    for d in dirs:
        try:
            out[d] = set(os.listdir(d))
        except OSError:
            out[d] = set()
    return out


def _new_files(before):
    new = []
    for d, names in before.items():
        try:
            now = os.listdir(d)
        except OSError:
            continue
        new += [os.path.join(d, n) for n in sorted(set(now) - names)
                if os.path.isfile(os.path.join(d, n))]
    return new


def _error(text):
    try:
        sys.stdout.flush()          # the run's own lines first
        print(tr("cli.error") % shown(text), file=sys.stderr)
    except (OSError, UnicodeError, ValueError, AttributeError):
        pass


def run(args):
    """Run the parsed command *args*; returns the exit code."""
    mode = mode_of(args)
    try:
        spectra = _spectra(args.inputs, mode)
        config1, config2, extras = _configuration(args.config)
        settings = dict(config2[0]) if config2 else {}
        _settings_of(args, mode, settings)
        config2 = [settings] + list(config2[1:])
        from plotspe import automation
        state = automation.state_for_run(spectra, config1, config2, extras)
        if getattr(args, "efficiency", None) is not None:
            state.apply_efficiency_to_all(args.efficiency, "scalar")
        if getattr(args, "efficiency_preset", None) is not None:
            _use_preset(state, args.efficiency_preset)
        if getattr(args, "coefficients", None) is not None:
            coeffs = _numbers(args.coefficients, "--coefficients")
            for path in spectra:
                try:
                    state.set_energy_cal(path, coeffs)
                except ValueError as exc:
                    raise UsageError(tr("cli.coefficients_error")
                                     % shown(exc)) from None
        if args.cmd.startswith("evaluate "):
            _batch_settings(args, state)
        _check(mode, state, spectra)
    except UsageError as exc:
        _error(exc)
        return EXIT_USAGE
    if mode == PLOT_MODE:
        problem = _plot_engine_problem(
            state, strict=getattr(args, "engine", None) == "gnuplot")
        if problem:
            _error(problem)
            return EXIT_ERROR
    before = _snapshot(_watched(args.inputs, spectra, state.settings))
    try:
        result = automation.run_mode(state, mode, args=list(args.inputs),
                                     prefix="plotspe")
    except Exception as exc:  # noqa: BLE001 — becomes the exit code
        _error(tr("cli.mode_error") % (mode, shown(exc)))
        for path in _new_files(before):
            print(tr("cli.written") % path)
        return EXIT_ERROR
    written = _new_files(before)
    for path in written:
        print(tr("cli.written") % path)
    if mode == PLOT_MODE and not result:
        _error(tr("cli.no_plot"))
        return EXIT_ERROR
    if not written and not (mode == PLOT_MODE and state.get("outputradio")
                            == "interactive window"):
        _error(tr("cli.nothing_written"))
        return EXIT_NOTHING
    return EXIT_OK


def main(argv=None):
    """Entry point of ``plotspe`` and ``python -m plotspe``; returns the
    exit code. The run speaks :func:`language_of` its arguments; the
    language before is restored afterwards (A041)."""
    argv = sys.argv[1:] if argv is None else list(argv)
    previous = i18n.get_language()
    i18n.set_language(language_of(argv))
    try:
        with _argparse_texts():
            return _main(argv)
    finally:
        i18n.set_language(previous)


def _main(argv):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:          # --help, --version, a wrong call
        code = exc.code
        return code if isinstance(code, int) else (EXIT_OK if code is None
                                                   else EXIT_USAGE)
    if args.selftest:                   # A049
        from plotspe import selftest
        return selftest.run()
    if args.command is None:
        parser.print_help(sys.stderr)
        return EXIT_USAGE
    try:
        return run(args)
    except ModuleNotFoundError as exc:    # e.g. nucdb not installed
        _error(tr("cli.missing_package") % (exc.name, exc))
        return EXIT_ERROR


def gui_main():
    """Entry point of ``plotspe-gui``: the window, like ``python -m
    plotspe.gui_modern`` (files on the command line are loaded; no
    automation)."""
    from plotspe.gui_modern.app import main as window
    return window(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
