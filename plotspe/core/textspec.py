"""Gamma spectra as plain text: one channel content per line (A045).

The layout (as written by an older acquisition program and by plotSPE's own
HDTV export)::

    0.000                       <- channel 0
    12.000                      <- channel 1
    ...
    # Real time 338.210 seconds <- comment lines, anywhere
    # Live time 300.000 seconds

Comments start with ``#``, ``!`` or ``//`` (the comment markers of HDTV's
text spectra) and may stand anywhere, also behind a number. Every other
line holds exactly ONE number; at least :data:`MIN_CHANNELS` of them — or
fewer when the file's calibration list names it or it is named like the
HDTV export and carries a time comment (A048).

The energy calibration comes from a file next to the spectrum:

* ``<name>_par``: line 1 the coefficients c0 c1 c2 (the words up to the
  first one that is no number, e.g. ``-2.709000 0.252002 0 -``), line 2 the
  unit (``Energy [keV]``). Unit keV -> calibrated; no unit line or a unit
  "channel" -> uncalibrated; any other unit is not used (with a note).
* else ``<name>_cal``: an HDTV calibration list, lines
  ``<spectrum file name>: c0 c1 c2`` (what the HDTV export writes next to
  its ``.spc``); the line whose name is this file's name counts.

Such a file is read *transparently*, like a binary ``.chn``:
:func:`plotspe.core.fsutil.read_text_lines` hands every reader the lines of
a Maestro ``.spe`` made from it in memory (:func:`spe_lines`), so plot,
ROIs, peaks, Add/Subtract, Rebin, the batch evaluation and every export work
with it as with a ``.spe``. Which files are taken for such spectra (and
never a ``_par`` file itself) is decided by
:func:`plotspe.core.filetypes.is_text_spectrum`.

Channel contents that are whole numbers (``12.000``) become whole numbers;
others are kept as decimals (the results of Add/Subtract/Rebin are rounded
as always). Live and real time come from the comments ``Live time … seconds``
/ ``Real time … seconds``, with their fractions; when only one of them is
given, it stands for both (dead time 0, with a note, A048).

GUI-free.
"""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass

from plotspe.i18n import Msg

#: suffix of the calibration file next to a spectrum (``<name>_par``)
PARTNER_SUFFIX = "_par"
#: suffix of an HDTV calibration list next to a spectrum (``<name>_cal``)
LIST_SUFFIX = "_cal"
#: fewer data lines are no spectrum (a list of coefficients, a short table)
#: — unless the file is marked as one (:func:`_marked`, A048)
MIN_CHANNELS = 16
#: larger files are not looked into (a 1M-channel spectrum is ~10 MB)
MAX_FILE_SIZE = 64 * 1024 * 1024
COMMENT_MARKERS = ("#", "!", "//")

_TIME = re.compile(r"\b(live|real)\s+time\s*[:=]?\s*([-+0-9.eE]+)",
                   re.IGNORECASE)

#: the name of the spectrum file of plotSPE's HDTV export:
#: ``<source>-hdtv.spc``, ``<source>-hdtvx.spc`` … (any letter case)
_HDTV_EXPORT = re.compile(r"^(?P<source>.+)-hdtvx*\.spc$", re.IGNORECASE)


def hdtv_source(path):
    """The path of the spectrum the HDTV export *path* was made from
    (``a.spe-hdtv.spc`` → ``a.spe``, in the same folder), or None when
    the name is no such export's. Only the name is looked at."""
    path = os.fspath(path)
    found = _HDTV_EXPORT.match(os.path.basename(path))
    if found is None:
        return None
    return os.path.join(os.path.dirname(path), found.group("source"))


class TextSpectrumError(ValueError):
    """The file is no text spectrum (or cannot be read as one)."""


@dataclass(frozen=True)
class TextSpectrum:
    """What :func:`read` found. *counts*: one text per channel, a whole
    number as an integer text (``"12"``), else the number as written.
    *live_time*/*real_time*: seconds (float) or None. *calibration*: the
    coefficient texts ``(c0, c1, c2)`` in keV or None. *notes*:
    :class:`~plotspe.i18n.Msg` hints for the user."""

    path: str
    counts: tuple
    comments: tuple
    live_time: object
    real_time: object
    calibration: object
    decimals: int
    notes: tuple


def partner_path(path):
    """``<path>_par``: the calibration file of the spectrum *path*."""
    return os.fspath(path) + PARTNER_SUFFIX


def list_path(path):
    """``<path>_cal``: the HDTV calibration list next to *path*."""
    return os.fspath(path) + LIST_SUFFIX


def _strip_comment(line):
    """*line* without its comment, and the comment text (or None)."""
    cut = [i for i in (line.find(m) for m in COMMENT_MARKERS) if i >= 0]
    if not cut:
        return line, None
    at = min(cut)
    return line[:at], line[at:]


def _number(token):
    """The finite float of *token*, or None."""
    try:
        value = float(token)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _read_text(path):
    """The text of *path*, or None when it is no candidate: missing, a
    folder, empty, larger than :data:`MAX_FILE_SIZE`, or binary (a NUL
    byte)."""
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > MAX_FILE_SIZE:
            return None
        with open(path, "rb") as f:
            data = f.read(MAX_FILE_SIZE + 1)
    except (OSError, ValueError, TypeError):
        return None
    if not data or b"\0" in data:
        return None
    return data.decode("latin-1")


def _parse(text):
    """``(counts, comments)`` of the text of a file — the number texts of
    the data lines and the comment texts — or None when a data line holds
    no single finite number or there is none. Whether there are enough
    of them decides :func:`_enough`."""
    counts, comments = [], []
    for raw in text.splitlines():
        data, comment = _strip_comment(raw)
        if comment is not None:
            comments.append(comment.strip())
        words = data.split()
        if not words:
            continue
        if len(words) != 1 or _number(words[0]) is None:
            return None
        counts.append(words[0])
    if not counts:
        return None
    return counts, comments


def _listed(path):
    """True if the HDTV calibration list ``<path>_cal`` beside *path* has a
    line for it (``<name>: …``)."""
    name = os.path.basename(path)
    for line in _lines_of(list_path(path)) or ():
        key, sep, _rest = line.partition(":")
        if sep and key.strip() == name:
            return True
    return False


def _marked(path, comments):
    """True if *path* is marked as a spectrum beyond its content (A048):
    its calibration list ``<name>_cal`` names it, or it is named like
    plotSPE's HDTV export (``*-hdtv.spc``) and carries a time comment.
    Such a file is a spectrum with fewer than :data:`MIN_CHANNELS`
    channels, too (the export of a short spectrum is read back)."""
    if _listed(path):
        return True
    return (hdtv_source(path) is not None
            and any(_TIME.search(c) for c in comments))


def _enough(path, parsed):
    """True if the ``(counts, comments)`` *parsed* of *path* are enough
    for a spectrum: :data:`MIN_CHANNELS` channels, or fewer in a marked
    file (:func:`_marked`)."""
    counts, comments = parsed
    return len(counts) >= MIN_CHANNELS or _marked(path, comments)


def _stamp(path):
    try:
        st = os.stat(path)
    except (OSError, ValueError, TypeError):
        return None
    return (st.st_mtime_ns, st.st_size)


_recognised: dict = {}
_CACHE_MAX = 256


def recognise(path):
    """True if the file *path* looks like a text spectrum (see the module
    text); False for anything else, also for a file that cannot be read.
    Cached by modification time and size: the path cell and the input
    checks ask often."""
    path = os.fspath(path)
    if _stamp(path) is None:
        return False
    # the calibration list can make a short file a spectrum (_marked)
    stamp = (_stamp(path), _stamp(list_path(path)))
    key = os.path.normcase(os.path.abspath(path))
    hit = _recognised.get(key)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    text = _read_text(path)
    parsed = _parse(text) if text is not None else None
    ok = parsed is not None and _enough(path, parsed)
    if len(_recognised) >= _CACHE_MAX:
        _recognised.clear()
    _recognised[key] = (stamp, ok)
    return ok


def _times(comments):
    """``(live, real)`` seconds from the comment texts (None each when not
    given)."""
    found = {}
    for comment in comments:
        for what, value in _TIME.findall(comment):
            number = _number(value)
            if number is not None and number >= 0:
                found.setdefault(what.lower(), number)
    return found.get("live"), found.get("real")


def _lines_of(path):
    """The lines of a small side file (calibration), or None."""
    try:
        with open(path, "r", encoding="latin-1") as f:
            return f.read(1 << 20).splitlines()
    except (OSError, ValueError):
        return None


def _usable(coeffs, name, notes):
    """*coeffs* (texts, at least two) as ``(c0, c1, c2)``, or None with a
    note when a cubic or higher term is not 0 (never cut silently)."""
    if any(float(c) != 0.0 for c in coeffs[3:]):
        notes.append(Msg("msg.core.textspec.degree", name=name,
                         degree=len(coeffs) - 1))
        return None
    return tuple((list(coeffs) + ["0", "0"])[:3])


def _from_partner(path, name, notes):
    """The calibration from ``<path>_par``: coefficient texts or None
    (with a note when the file is there but gives none); False when there
    is no such file."""
    lines = _lines_of(partner_path(path))
    if lines is None:
        return False
    par = os.path.basename(partner_path(path))
    coeffs = []
    for word in (lines[0].split() if lines else []):
        if _number(word) is None:
            break
        coeffs.append(word)
    unit = lines[1].strip() if len(lines) > 1 else ""
    if len(coeffs) < 2:
        notes.append(Msg("msg.core.textspec.par_unreadable", name=name, par=par))
        return None
    low = unit.lower()
    if "kev" in low:
        return _usable(coeffs, name, notes)
    if not unit or "channel" in low:
        notes.append(Msg("msg.core.textspec.par_channels", name=name, par=par))
        return None
    notes.append(Msg("msg.core.textspec.par_unit", name=name, par=par,
                     unit=unit))
    return None


def _from_list(path, name, notes):
    """The calibration of *path* from ``<path>_cal`` (HDTV calibration
    list: ``<name>: c0 c1 …``, every word a number, else the line is not
    used — as HDTV reads it), or None."""
    lines = _lines_of(list_path(path))
    if lines is None:
        return None
    for line in lines:
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        if key.strip() != name:
            continue
        words = rest.split()
        if len(words) >= 2 and all(_number(w) is not None for w in words):
            return _usable(words, name, notes)
    return None


def read(path):
    """The :class:`TextSpectrum` of the file *path*. Raises
    :class:`TextSpectrumError` when the file is no text spectrum."""
    from plotspe.core.spe import format_seconds
    path = os.fspath(path)
    name = os.path.basename(path)
    text = _read_text(path)
    parsed = _parse(text) if text is not None else None
    if parsed is None or not _enough(path, parsed):
        raise TextSpectrumError(Msg("msg.core.not_a_spectrum", name=name))
    raw, comments = parsed
    counts, decimals = [], 0
    for token in raw:
        value = float(token)
        if value.is_integer():
            counts.append("%d" % value)
        else:
            counts.append(token)
            decimals += 1
    notes = []
    calibration = _from_partner(path, name, notes)
    if calibration is False:
        calibration = _from_list(path, name, notes)
        if calibration is None and not notes:
            notes.append(Msg("msg.core.textspec.no_calibration", name=name,
                             par=os.path.basename(partner_path(path)),
                             cal=os.path.basename(list_path(path))))
    live, real = _times(comments)
    # one time missing (A048): the other one stands for it — dead time 0,
    # never negative; both missing: 0 as in a .spe without times
    if live is None and real is None:
        notes.append(Msg("msg.core.textspec.no_times", name=name))
    elif live is None:
        live = real
        notes.append(Msg("msg.core.textspec.no_live", name=name,
                         seconds=format_seconds(real)))
    elif real is None:
        real = live
        notes.append(Msg("msg.core.textspec.no_real", name=name,
                         seconds=format_seconds(live)))
    if decimals:
        notes.append(Msg("msg.core.textspec.decimals", name=name, n=decimals))
    return TextSpectrum(path=path, counts=tuple(counts),
                        comments=tuple(comments), live_time=live,
                        real_time=real, calibration=calibration,
                        decimals=decimals, notes=tuple(notes))


def spe_text_lines(spec):
    """The lines (without line ends) of the Maestro ``.spe`` for the
    :class:`TextSpectrum` *spec*, in the layout ``spe.parse_file``
    expects. ``$SPEC_REM`` holds the file's comment lines; a missing time
    is 0; without a calibration there is no ``$ENER_FIT``/``$MCA_CAL``
    (the spectrum counts as uncalibrated, :mod:`plotspe.core.energy_cal`)."""
    from plotspe.core.spe import format_seconds
    spec_id = os.path.basename(spec.path)
    if spec_id.startswith("$"):        # would start a block of its own
        spec_id = "_" + spec_id
    rem = [c for c in spec.comments if c and not c.startswith("$")]
    lines = ["$SPEC_ID:", spec_id, "$SPEC_REM:"] + rem + [
        "$DATE_MEA:",
        "",
        "$MEAS_TIM:",
        "%s %s" % (format_seconds(spec.live_time or 0),
                   format_seconds(spec.real_time or 0)),
        "$DATA:",
        "0 %d" % (len(spec.counts) - 1),
    ]
    lines += ["%8s" % c for c in spec.counts]
    lines += ["$ROI:", "0", "$PRESETS:", "None", "0", "0"]
    if spec.calibration is not None:
        c0, c1, c2 = spec.calibration
        lines += ["$ENER_FIT:", "%s %s" % (c0, c1),
                  "$MCA_CAL:", "3", "%s %s %s keV" % (c0, c1, c2)]
    return lines


_lines_cache: dict = {}


def _stamps(path):
    """What :func:`spe_lines` depends on: the file and its two side files."""
    return (_stamp(path), _stamp(partner_path(path)), _stamp(list_path(path)))


def _cached(path):
    """``(lines, spec)`` of *path*, cached by modification time and size of
    the file and its calibration files."""
    path = os.fspath(path)
    key = os.path.normcase(os.path.abspath(path))
    stamps = _stamps(path)
    entry = _lines_cache.get(key)
    if entry is None or entry[0] != stamps:
        spec = read(path)
        lines = tuple(line + "\n" for line in spe_text_lines(spec))
        if len(_lines_cache) >= _CACHE_MAX:
            _lines_cache.clear()
        entry = (stamps, lines, spec)
        _lines_cache[key] = entry
    return entry[1], entry[2]


def spe_lines(path):
    """The ``.spe`` lines (with ``"\\n"``) of the text spectrum *path*,
    as ``readlines()`` would give them for a converted file. Every call
    returns a new list. :class:`TextSpectrumError` passes through."""
    return list(_cached(path)[0])


def notes(path):
    """The hints for the user on the text spectrum *path* (no calibration,
    no times, decimal channel contents …) as a list of
    :class:`~plotspe.i18n.Msg` — empty for any other file and for an
    unreadable one."""
    from plotspe.core import filetypes
    if not filetypes.is_text_spectrum(path):
        return []
    try:
        return list(_cached(path)[1].notes)
    except (TextSpectrumError, OSError):
        return []

