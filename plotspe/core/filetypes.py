"""The ONE place that knows which input files plotSPE accepts.

Two kinds of input exist: *spectra* (measurement files that become rows of the
spectrum list) and *configurations* (a ``.json`` holding a complete program
configuration that is applied). Every part of the program that has to decide
"what is this file?" — drag & drop, file dialogs, the path cell, the command
line, the headless automation — asks this module, so an extension is spelled
exactly once and is recognised without regard to upper/lower case everywhere
(``.spe``, ``.SPE``, ``.Spe``, ``.sPe`` …).

Adding a file type is one line: append its extension to the matching tuple
below (see ``docs/DEVGUIDE.md``, recipe "neuer Dateityp").

The other files the program opens or writes through a dialog (calibration
lists, efficiency tables) are no *inputs* — :func:`kind_of` never names them —
but their dialog filters come from here as well (:func:`dialog_filter`), so
every dialog shows every spelling of its extensions on every platform.

Only *recognising* names lives here. Names the program *creates*
(``Output.spe``, ``Tc10x.Spe-hdtv.spc`` …) are spelled where they are written.
"""

from __future__ import annotations

import itertools
import os
import sys

from plotspe import i18n
from plotspe.i18n import tr

# Lower-case, with the leading dot.
SPECTRUM_EXTENSIONS = (".spe", ".sep", ".chn")
CONFIG_EXTENSIONS = (".json",)
# the binary ORTEC spectra among SPECTRUM_EXTENSIONS: read through
# plotspe.core.chn, converted to .spe for exports and on request
CHN_EXTENSIONS = (".chn",)
# the ASCII (Maestro) spectra among SPECTRUM_EXTENSIONS: what is written to a
# .chn on request (A022)
SPE_EXTENSIONS = (".spe", ".sep")
# plain-text spectra, one channel content per line (A045, read through
# plotspe.core.textspec). NOT among SPECTRUM_EXTENSIONS: a ".txt" is a
# spectrum only when its content is one (is_text_spectrum); a file of any
# other name or none when it looks like one and has its "<name>_par" beside it
TEXT_SPECTRUM_EXTENSIONS = (".spc", ".txt", ".asc")
# only for file dialogs (energy calibration, efficiency points)
CALIBRATION_LIST_EXTENSIONS = (".cal", ".txt")
TABLE_EXTENSIONS = (".csv", ".txt")

SPECTRUM = "spectrum"
CONFIG = "config"
CALIBRATION_LIST = "calibration list"
TABLE = "table"
CHN = "ORTEC chn"
SPE = "Maestro spe"
TEXT_SPECTRUM = "text spectrum"

# kind -> caption used in file dialogs
# the captions of the kinds in the file dialogs (catalogue keys, A040)
_CAPTIONS = {SPECTRUM: "dialog.files.spectra", CONFIG: "dialog.files.configs",
             CALIBRATION_LIST: "dialog.files.cal_lists",
             TABLE: "dialog.files.csv", CHN: "dialog.files.chn",
             SPE: "dialog.files.spe", TEXT_SPECTRUM: "dialog.files.text"}
# the kinds of INPUT file, in the order kind_of() tests them
_INPUT_KINDS = (SPECTRUM, CONFIG)
# kind -> name of the module-level tuple holding its extensions (looked up
# when needed, so a changed tuple counts at once)
_EXTENSION_TUPLES = {SPECTRUM: "SPECTRUM_EXTENSIONS", CONFIG: "CONFIG_EXTENSIONS",
                     CALIBRATION_LIST: "CALIBRATION_LIST_EXTENSIONS",
                     TABLE: "TABLE_EXTENSIONS", CHN: "CHN_EXTENSIONS",
                     SPE: "SPE_EXTENSIONS",
                     TEXT_SPECTRUM: "TEXT_SPECTRUM_EXTENSIONS"}

# Platforms whose native file dialogs match name filters case-blind anyway.
_CASE_BLIND_DIALOGS = ("win32", "cygwin", "darwin")


def extensions_of(kind):
    """The lower-case extensions (with dot) of one kind of file."""
    return globals()[_EXTENSION_TUPLES[kind]]


def kind_of(path):
    """``"spectrum"``, ``"config"`` or ``None`` for a file name or path.

    Decided by the END of the name, compared in lower case: ``A.SPE`` and
    ``a.spe`` are the same kind, while ``x.Spe-hdtv.spc`` or ``notes.spe.txt``
    are neither. For these names existence and content are not checked — a
    path still being typed, or one from another computer, is classified all
    the same.

    Any other name is a spectrum only when the file exists and is a text
    spectrum (:func:`is_text_spectrum`, A045: the content decides)."""
    name = os.fspath(path) if isinstance(path, os.PathLike) else str(path)
    low = name.lower()
    for kind in _INPUT_KINDS:
        if low.endswith(tuple(extensions_of(kind))):
            return kind
    if is_text_spectrum(name):
        return SPECTRUM
    return None


def is_spectrum(path) -> bool:
    """True if the name is that of a spectrum file (any letter case)."""
    return kind_of(path) == SPECTRUM


def is_config(path) -> bool:
    """True if the name is that of a configuration file (any letter case)."""
    return kind_of(path) == CONFIG


def is_chn(path) -> bool:
    """True if the name is that of a binary ORTEC ``.chn`` spectrum (any
    letter case). Such a spectrum is read through :mod:`plotspe.core.chn`."""
    name = os.fspath(path) if isinstance(path, os.PathLike) else str(path)
    return name.lower().endswith(tuple(extensions_of(CHN)))


def is_spe(path) -> bool:
    """True if the name is that of an ASCII Maestro spectrum (``.spe``,
    ``.sep``; any letter case) — the spectra that are no ``.chn``."""
    name = os.fspath(path) if isinstance(path, os.PathLike) else str(path)
    return name.lower().endswith(tuple(extensions_of(SPE)))


def is_text_spectrum(path) -> bool:
    """True if *path* is a plain-text spectrum (A045, read through
    :mod:`plotspe.core.textspec`): an existing file whose name is none of
    the spectrum/configuration extensions and does not end in ``_par``
    (a calibration file, never a spectrum), that has its ``<name>_par``
    beside it or a name ending in one of :data:`TEXT_SPECTRUM_EXTENSIONS`
    (any letter case) — and whose content is one
    (:func:`plotspe.core.textspec.recognise`). Any other file, however it
    looks inside, is none: a folder is never searched for every file."""
    from plotspe.core import textspec
    name = os.fspath(path) if isinstance(path, os.PathLike) else str(path)
    low = name.lower()
    if not name or low.endswith(tuple(SPECTRUM_EXTENSIONS + CONFIG_EXTENSIONS)):
        return False
    if low.endswith(textspec.PARTNER_SUFFIX):
        return False
    if not (low.endswith(TEXT_SPECTRUM_EXTENSIONS)
            or os.path.isfile(textspec.partner_path(name))):
        return False
    return textspec.recognise(name)


def own_export_source(path):
    """The source spectrum of *path* when *path* is an output of plotSPE
    that a folder run must not take as a spectrum of its own (A048): an
    HDTV export ``<source>-hdtv.spc`` (``-hdtvx.spc`` …) whose source
    file lies beside it — the same measurement again, read back. None
    for any other file (also for an export whose source is gone: then it
    is the only copy and counts)."""
    from plotspe.core import textspec
    source = textspec.hdtv_source(path)
    if source is None or not os.path.isfile(source):
        return None
    return source


def file_identity(path):
    """What makes two paths the same file: device and inode of an existing
    file (also a second spelling, a link, another letter case on a
    case-blind file system), else the normalised absolute path."""
    name = os.fspath(path) if isinstance(path, os.PathLike) else str(path)
    try:
        st = os.stat(name)
    except (OSError, ValueError):
        st = None
    if st is not None and st.st_ino:
        return ("file", st.st_dev, st.st_ino)
    return ("path", os.path.normcase(os.path.realpath(name)))


def unique_paths(paths, duplicates=None):
    """*paths* with every file only once, at its first place (A051: a file
    named twice, or named and inside a folder given as well, would be
    added twice or subtracted from itself). Each path left out is appended
    to the list *duplicates* (if given)."""
    seen, out = set(), []
    for path in paths:
        key = file_identity(path)
        if key in seen:
            if duplicates is not None:
                duplicates.append(path)
            continue
        seen.add(key)
        out.append(path)
    return out


def same_measurement_spe(chn_path, spe_path):
    """True when the ``.spe`` *spe_path* holds the measurement of the
    ``.chn`` *chn_path* (``chn.spe_matches``: the same counts, live and
    real time within a second) — the conversion of one into the other, or
    Maestro's two files of one measurement. An unreadable file: False."""
    from plotspe.core import chn
    try:
        return chn.spe_matches(spe_path, chn.read_chn(chn_path))
    except Exception:  # noqa: BLE001 — unreadable: not the same
        return False


def _twins_of(folder, entries):
    """``{chn entry: spe entry}`` of *entries* (files of *folder*): a
    ``.chn`` whose ``.spe``/``.sep`` of the same name (extension in any
    letter case) holds the same measurement (:func:`same_measurement_spe`)."""
    spes = {}
    for entry in entries:
        stem, ext = os.path.splitext(entry)
        if ext.lower() in SPE_EXTENSIONS:
            spes.setdefault(stem, entry)
    out = {}
    for entry in entries:
        stem, ext = os.path.splitext(entry)
        if ext.lower() in CHN_EXTENSIONS and stem in spes:
            if same_measurement_spe(os.path.join(folder, entry),
                                    os.path.join(folder, spes[stem])):
                out[entry] = spes[stem]
    return out


def _of_kind(folder, entry, kind, extensions):
    """True if *entry* of *folder* is a file of *kind* (by the end of its
    name; a spectrum also when it is a text spectrum)."""
    full = os.path.join(folder, entry)
    if not os.path.isfile(full):
        return False
    if entry.lower().endswith(extensions):
        return True
    return kind == SPECTRUM and is_text_spectrum(full)


def split_inputs(paths):
    """Sort *paths* into ``(spectra, configs, rest)``, each in the order given.

    ``rest`` holds everything that is neither (other files, option-like
    arguments); callers decide whether to ignore or report it."""
    spectra, configs, rest = [], [], []
    for path in paths:
        kind = kind_of(path)
        (spectra if kind == SPECTRUM else configs if kind == CONFIG else rest).append(path)
    return spectra, configs, rest


def expand_folders(paths, kind, skipped=None, twins=None):
    """*paths* with every existing folder replaced by its files of *kind*
    (A022: a folder among the arguments of a conversion), in place.

    Not recursive: only the files directly in the folder; matched by the
    END of the name in any letter case (spectra: also the text spectra,
    :func:`is_text_spectrum`), sorted by name (case-blind first,
    so the order is the same on every platform). Other paths stay as they
    are, in their order; an unreadable folder gives nothing.

    Spectra: a folder never gives plotSPE's own HDTV exports of spectra
    beside them (:func:`own_export_source`, A048) — they would count the
    same measurement twice. Each one left out is appended to the list
    *skipped* (if given) as ``(export, source)``. A file named on its own
    is never left out.

    *twins* (a list, A051): a folder gives a ``.chn`` only once with its
    ``.spe`` of the same name that holds the same measurement
    (:func:`same_measurement_spe`) — the ``.spe`` is taken (it is what
    every export works on, and it carries the ROIs); each ``.chn`` left out
    is appended as ``(chn, spe)``. Without the list both count (the
    conversion works on files, not measurements)."""
    extensions = tuple(extensions_of(kind))
    out = []
    for path in paths:
        name = os.fspath(path) if isinstance(path, os.PathLike) else str(path)
        if not os.path.isdir(name):
            out.append(path)
            continue
        try:
            entries = os.listdir(name)
        except OSError:
            continue
        found = [e for e in entries if _of_kind(name, e, kind, extensions)]
        pairs = (_twins_of(name, found)
                 if twins is not None and kind == SPECTRUM else {})
        for entry in sorted(found, key=lambda e: (e.lower(), e)):
            full = os.path.join(name, entry)
            if entry in pairs:
                twins.append((full, os.path.join(name, pairs[entry])))
                continue
            source = own_export_source(full) if kind == SPECTRUM else None
            if source is not None:
                if skipped is not None:
                    skipped.append((full, source))
                continue
            out.append(full)
    return out


def other_files_in_folders(paths, kind):
    """The files directly in the folders among *paths* that are NOT of
    *kind* (A031: what a conversion over a folder leaves alone — its
    summary names them like loose other arguments), sorted like
    :func:`expand_folders`; subfolders and unreadable folders give
    nothing."""
    extensions = tuple(extensions_of(kind))
    out = []
    for path in paths:
        name = os.fspath(path) if isinstance(path, os.PathLike) else str(path)
        if not os.path.isdir(name):
            continue
        try:
            entries = os.listdir(name)
        except OSError:
            continue
        other = [e for e in entries if os.path.isfile(os.path.join(name, e))
                 and not _of_kind(name, e, kind, extensions)]
        out += [os.path.join(name, e)
                for e in sorted(other, key=lambda e: (e.lower(), e))]
    return out


def _case_variants(extension):
    """Every upper/lower spelling of *extension*, lower case first
    (``.spe`` -> ``.spe .spE .sPe .sPE .Spe .SpE .SPe .SPE``)."""
    choices = [(c.lower(), c.upper()) if c.lower() != c.upper() else (c,)
               for c in extension]
    return ["".join(combo) for combo in itertools.product(*choices)]


def dialog_patterns(kinds=(SPECTRUM, CONFIG), platform=None):
    """The ``*.ext`` patterns a file dialog needs to show every file of the
    given *kinds* on *platform* (default: the running one).

    Windows and macOS dialogs ignore letter case, so one pattern per extension
    is enough there. Elsewhere (Linux/GTK …) the match is case-sensitive, and
    a filter of ``*.spe`` would hide ``RA226.SPE`` — so every spelling is
    written out."""
    platform = sys.platform if platform is None else platform
    patterns = []
    for kind in kinds:
        for extension in extensions_of(kind):
            if platform in _CASE_BLIND_DIALOGS:
                patterns.append("*" + extension)
            else:
                patterns.extend("*" + v for v in _case_variants(extension))
    return patterns


def hide_filter_details(platform=None):
    """True where the file dialogs should show only the caption of a filter,
    not its patterns: where :func:`dialog_patterns` writes out every
    spelling (Linux/GTK …), the filter field would otherwise be 32 patterns
    wide (A012 punkt 18; ``QFileDialog.HideNameFilterDetails``)."""
    platform = sys.platform if platform is None else platform
    return platform not in _CASE_BLIND_DIALOGS


def dialog_filter(platform=None, kinds=(SPECTRUM, CONFIG), text_spectra=False):
    """Qt file-dialog filter string for the given *kinds*: the supported
    files first, ``All files (*)`` as the second filter. An extension two
    kinds share is listed once.

    *text_spectra* (A045): a filter "Text spectra" (``.spc .txt .asc``)
    before "All files" — a text spectrum without such an ending (one with
    its ``_par`` beside it) is picked through "All files"."""
    captions = [tr(_CAPTIONS[kind]) for kind in kinds]
    # "Spectra and configurations" — in the current language: English
    # writes the further captions in lower case, German nouns keep their
    # capital ("Spektren und Konfigurationen")
    if i18n.get_language() == "en":
        captions[1:] = [c.lower() for c in captions[1:]]
    caption = tr("dialog.files.and").join(captions)
    patterns = list(dict.fromkeys(dialog_patterns(kinds, platform)))
    text = ""
    if text_spectra:
        text = "%s (%s);;" % (tr(_CAPTIONS[TEXT_SPECTRUM]), " ".join(
            dict.fromkeys(dialog_patterns((TEXT_SPECTRUM,), platform))))
    return "%s (%s);;%s%s (*)" % (caption, " ".join(patterns), text,
                                 tr("dialog.files.all"))
