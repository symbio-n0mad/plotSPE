"""Parameters and text outputs of the automation modes added by A031
("Auto rebin", "Auto apply energy calibration", "Auto find peaks", "Auto
decay correction") — GUI-free, used by :mod:`plotspe.automation`.

The parameters come from the same config keys the windows store
(``config2[0]``): ``rebin_factor`` (Spectra > Rebin…), ``peak_threshold`` /
``peak_fwhm`` (Analysis > Find peaks), ``decay_target`` (the decay dialog's
target time) — all as text, like the other settings. The readers below say
in plain words what is wrong; a missing or unusable required parameter is
:class:`MissingParameter` (the automation then writes nothing).

The outputs follow the batch evaluation (A024): ONE tab-separated text file
per run next to the first spectrum, named ``<stem><YYYYMMDD-HHMM>.txt``, or
one file per spectrum next to it — never over an existing file
(:func:`numbered_path`: ``_2``, ``_3`` … appended).
"""

from __future__ import annotations

import math
import os
from datetime import datetime

from plotspe.core import decay
from plotspe.core.fsutil import write_text_output
from plotspe.i18n import Msg

#: time stamp of a run's output name (as ``batch_eval_<stamp>``)
STAMP = "%Y%m%d-%H%M"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

#: the defaults of "Find peaks" (what the window always used; A031 made
#: them settings): kernel width in channels, significance in sigma
DEFAULT_PEAK_FWHM = 4.0
DEFAULT_PEAK_THRESHOLD = 3.0
#: a found peak becomes the ROI centre +- this many channels (the window's
#: "Find peaks (add ROIs)" since its start)
PEAK_ROI_HALF_WIDTH = 5

#: stems of the run outputs
PEAKS_STEM = "peaks_"
DECAY_STEM = "decay_"


class MissingParameter(ValueError):
    """A required parameter of an automation mode is not set or unusable;
    ``str(exc)`` says which and where it is set. Nothing is written."""


# --------------------------------------------------------------------------- #
# parameters
# --------------------------------------------------------------------------- #
def _text(value):
    if value is None or isinstance(value, bool):
        return ""
    return str(value).strip()


def _number(text):
    try:
        return float(text)
    except ValueError:
        return float("nan")


def rebin_factor_of(value):
    """The rebin factor of the setting ``rebin_factor``: a whole number
    >= 2. Raises :class:`MissingParameter` when it is empty or unusable."""
    text = _text(value)
    if not text:
        raise MissingParameter(Msg("msg.core.auto.no_rebin_factor"))
    number = _number(text)
    if not (math.isfinite(number) and number == int(number) and number >= 2):
        raise MissingParameter(Msg("msg.core.auto.bad_rebin_factor",
                                   text=text))
    return int(number)


def _positive(value, default, key, what):
    text = _text(value)
    if not text:
        return default
    number = _number(text)
    if not (math.isfinite(number) and number > 0):
        raise MissingParameter(Msg("msg.core.auto.not_positive",
                                   what=Msg(what), text=text, key=key))
    return number


def peak_search_of(settings):
    """``(fwhm, threshold)`` of "Find peaks" from the settings ``peak_fwhm``
    (expected peak width in channels) and ``peak_threshold`` (significance
    in sigma). Empty or missing: the defaults the window always used (4
    channels, 3 sigma); an unusable value raises :class:`MissingParameter`."""
    fwhm = _positive(settings.get("peak_fwhm"), DEFAULT_PEAK_FWHM,
                     "peak_fwhm", "msg.core.auto.what_fwhm")
    threshold = _positive(settings.get("peak_threshold"),
                          DEFAULT_PEAK_THRESHOLD, "peak_threshold",
                          "msg.core.auto.what_threshold")
    return fwhm, threshold


def decay_target_of(value):
    """The target time of the setting ``decay_target`` (ISO
    ``YYYY-MM-DD HH:MM:SS``) as a datetime, None when it is empty. An
    unusable text raises :class:`MissingParameter`."""
    text = _text(value)
    if not text:
        return None
    try:
        return decay.parse_timestamp(text)
    except decay.DecayError:
        raise MissingParameter(Msg("msg.core.auto.bad_decay_target",
                                   text=text)) from None


def peak_roi(channel, n_channels, half_width=PEAK_ROI_HALF_WIDTH):
    """``(lo, hi)`` of the ROI around a found peak: centre +- *half_width*
    channels, inside the spectrum."""
    last = max(int(n_channels) - 1, 0)
    return (max(0, int(channel) - half_width),
            min(last, int(channel) + half_width))


# --------------------------------------------------------------------------- #
# output names
# --------------------------------------------------------------------------- #
def numbered_path(path):
    """*path* when no file is there, else ``<stem>_2<ext>``, ``_3`` … — the
    first free one: an existing file is never overwritten."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists("%s_%d%s" % (stem, n, ext)):
        n += 1
    return "%s_%d%s" % (stem, n, ext)


def run_output_path(first_spectrum, stem, when, ext=".txt"):
    """The one output file of a run: ``<stem><YYYYMMDD-HHMM><ext>`` in the
    folder of *first_spectrum*, numbered when it exists."""
    folder = os.path.dirname(os.path.abspath(first_spectrum))
    return numbered_path(os.path.join(
        folder, "%s%s%s" % (stem, when.strftime(STAMP), ext)))


def next_to(path, suffix):
    """``<path without extension><suffix>`` next to *path* (absolute),
    numbered when it exists — e.g. ``a_rebin2.spe`` for ``a.spe``."""
    return numbered_path(os.path.splitext(os.path.abspath(path))[0] + suffix)


# --------------------------------------------------------------------------- #
# text tables
# --------------------------------------------------------------------------- #
def num(value, digits=6):
    """A number with *digits* significant digits, ``""`` for None."""
    if value is None:
        return ""
    return "%.*g" % (digits, float(value))


def _version(version):
    if version is None:
        from plotspe import __version__ as version
    return version


def table_text(title, parameters, head, rows, version=None, when=None):
    """``#`` lines (program, time, *parameters* as (label, text)), the
    tab-separated *head* line and one line per row (lists of texts);
    ``\n`` line ends."""
    when = when or datetime.now()
    lines = ["# Program: plotSPE %s - %s" % (_version(version), title),
             "# Written: %s" % when.strftime(DATE_FORMAT)]
    lines += ["# %s: %s" % (label, text) for label, text in parameters]
    lines.append("\t".join(head))
    lines += ["\t".join(str(c) for c in row) for row in rows]
    return "\n".join(lines) + "\n"


def write_new_text(path, text):
    """Write *text* (UTF-8) to *path*, which must not exist yet."""
    if os.path.exists(path):
        raise FileExistsError("%s already exists - not overwritten"
                              % os.path.abspath(path))
    write_text_output(path, text, encoding="utf-8")
    return path


PEAK_HEAD = ("File", "Peak channel", "Energy [keV]", "ROI from [ch]",
             "ROI to [ch]", "Note")


def peak_list_text(results, fwhm, threshold, version=None, when=None):
    """The peak list of "Auto find peaks". *results*: per spectrum
    ``(path, peaks, note)`` with *peaks* a list of
    ``(channel, energy_kev or None, lo, hi)``; a spectrum without peaks (or
    an unreadable one, *note*) gets one line with its name and the note."""
    rows = []
    for path, peaks, note in results:
        name = os.path.basename(path)
        if not peaks:
            rows.append([name, "", "", "", "", note or "no peaks found"])
            continue
        for channel, energy, lo, hi in peaks:
            rows.append([name, "%d" % channel,
                         "" if energy is None else "%.3f" % energy,
                         "%d" % lo, "%d" % hi,
                         "" if energy is not None else "no energy calibration"])
    found = sum(len(p) for _path, p, _n in results)
    parameters = [
        ("Expected FWHM [channels]", num(fwhm)),
        ("Significance threshold [sigma]", num(threshold)),
        ("ROI", "peak channel +- %d channels" % PEAK_ROI_HALF_WIDTH),
        ("Spectra", "%d" % len(results)),
        ("Peaks", "%d" % found),
    ]
    return table_text("find peaks", parameters, PEAK_HEAD, rows,
                      version=version, when=when)


DECAY_HEAD = (
    "File", "ROI [ch]", "Nuclide", "Line [keV]", "Assignment", "Net",
    "Net sigma", "Start", "Target", "Rate at start [1/s]", "sigma",
    "Rate at target [1/s]", "sigma", "Efficiency", "Activity at start [Bq]",
    "sigma", "Activity at target [Bq]", "sigma", "Note")


def _q(quantity):
    """(value, sigma) texts of a :class:`~plotspe.core.decay.Quantity`."""
    if quantity is None:
        return ["", ""]
    return [num(quantity.value), num(quantity.sigma)]


def decay_row(path, lo, hi, net, net_sigma, line=None, how="", evaluated=None,
              note=""):
    """One line of the decay table. *evaluated* is what
    ``driver.decay_evaluate`` returns (None: no values, *note* says why)."""
    row = [os.path.basename(path), "%d-%d" % (lo, hi),
           line.name if line is not None else "",
           num(line.energy_kev) if (line is not None
                                    and line.energy_kev is not None) else "",
           how, num(net), num(net_sigma)]
    notes = [note] if note else []
    if evaluated is None:
        return row + [""] * 11 + ["; ".join(notes)]
    res = evaluated["result"]
    times = evaluated["times"]
    target_ok = evaluated["target_ok"]
    start = times.start.strftime(DATE_FORMAT) if times.start else ""
    target = (evaluated["target"].strftime(DATE_FORMAT)
              if target_ok and evaluated["target"] else "")
    eps, _eps_sigma, eps_text = evaluated["efficiency"]
    row += [start, target]
    row += _q(res.rate_start)
    row += _q(res.rate_target if target_ok else None)
    row.append("%s (%s)" % (num(eps), eps_text) if eps is not None
               else eps_text)
    row += _q(res.activity_start)
    row += _q(res.activity_target if target_ok else None)
    if not target_ok:
        notes.append(times.problem or "no start time - no target values")
    if res.activity_note:
        notes.append(res.activity_note)
    if res.warning:
        notes.append(res.warning)
    notes += [n for n in res.notes if n]
    return row + ["; ".join(notes)]


def decay_text(rows, n_spectra, version=None, when=None):
    """The table of "Auto decay correction" (rows of :func:`decay_row`)."""
    parameters = [
        ("Target time", "the spectrum's stored target time (decay dialog), "
                        "else the setting decay_target"),
        ("Nuclide", "the stored assignment of the ROI, else the unambiguous "
                    "automatic one"),
        ("Spectra", "%d" % n_spectra),
        ("ROIs", "%d" % len(rows)),
    ]
    return table_text("decay correction", parameters, DECAY_HEAD, rows,
                      version=version, when=when)
