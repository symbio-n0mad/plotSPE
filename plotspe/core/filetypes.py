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
# only for file dialogs (energy calibration, efficiency points)
CALIBRATION_LIST_EXTENSIONS = (".cal", ".txt")
TABLE_EXTENSIONS = (".csv", ".txt")

SPECTRUM = "spectrum"
CONFIG = "config"
CALIBRATION_LIST = "calibration list"
TABLE = "table"
CHN = "ORTEC chn"
SPE = "Maestro spe"

# kind -> caption used in file dialogs
# the captions of the kinds in the file dialogs (catalogue keys, A040)
_CAPTIONS = {SPECTRUM: "dialog.files.spectra", CONFIG: "dialog.files.configs",
             CALIBRATION_LIST: "dialog.files.cal_lists",
             TABLE: "dialog.files.csv", CHN: "dialog.files.chn",
             SPE: "dialog.files.spe"}
# the kinds of INPUT file, in the order kind_of() tests them
_INPUT_KINDS = (SPECTRUM, CONFIG)
# kind -> name of the module-level tuple holding its extensions (looked up
# when needed, so a changed tuple counts at once)
_EXTENSION_TUPLES = {SPECTRUM: "SPECTRUM_EXTENSIONS", CONFIG: "CONFIG_EXTENSIONS",
                     CALIBRATION_LIST: "CALIBRATION_LIST_EXTENSIONS",
                     TABLE: "TABLE_EXTENSIONS", CHN: "CHN_EXTENSIONS",
                     SPE: "SPE_EXTENSIONS"}

# Platforms whose native file dialogs match name filters case-blind anyway.
_CASE_BLIND_DIALOGS = ("win32", "cygwin", "darwin")


def extensions_of(kind):
    """The lower-case extensions (with dot) of one kind of file."""
    return globals()[_EXTENSION_TUPLES[kind]]


def kind_of(path):
    """``"spectrum"``, ``"config"`` or ``None`` for a file name or path.

    Decided by the END of the name, compared in lower case: ``A.SPE`` and
    ``a.spe`` are the same kind, while ``x.Spe-hdtv.spc`` or ``notes.spe.txt``
    are neither. Existence and content are not checked — a path still being
    typed, or one from another computer, is classified all the same."""
    name = os.fspath(path) if isinstance(path, os.PathLike) else str(path)
    name = name.lower()
    for kind in _INPUT_KINDS:
        if name.endswith(tuple(extensions_of(kind))):
            return kind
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


def split_inputs(paths):
    """Sort *paths* into ``(spectra, configs, rest)``, each in the order given.

    ``rest`` holds everything that is neither (other files, option-like
    arguments); callers decide whether to ignore or report it."""
    spectra, configs, rest = [], [], []
    for path in paths:
        kind = kind_of(path)
        (spectra if kind == SPECTRUM else configs if kind == CONFIG else rest).append(path)
    return spectra, configs, rest


def expand_folders(paths, kind):
    """*paths* with every existing folder replaced by its files of *kind*
    (A022: a folder among the arguments of a conversion), in place.

    Not recursive: only the files directly in the folder; matched by the
    END of the name in any letter case, sorted by name (case-blind first,
    so the order is the same on every platform). Other paths stay as they
    are, in their order; an unreadable folder gives nothing."""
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
        found = [e for e in entries if e.lower().endswith(extensions)
                 and os.path.isfile(os.path.join(name, e))]
        out += [os.path.join(name, e)
                for e in sorted(found, key=lambda e: (e.lower(), e))]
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
        other = [e for e in entries if not e.lower().endswith(extensions)
                 and os.path.isfile(os.path.join(name, e))]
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


def dialog_filter(platform=None, kinds=(SPECTRUM, CONFIG)):
    """Qt file-dialog filter string for the given *kinds*: the supported
    files first, ``All files (*)`` as the second filter. An extension two
    kinds share is listed once."""
    captions = [tr(_CAPTIONS[kind]) for kind in kinds]
    # "Spectra and configurations" — in the current language: English
    # writes the further captions in lower case, German nouns keep their
    # capital ("Spektren und Konfigurationen")
    if i18n.get_language() == "en":
        captions[1:] = [c.lower() for c in captions[1:]]
    caption = tr("dialog.files.and").join(captions)
    patterns = list(dict.fromkeys(dialog_patterns(kinds, platform)))
    return "%s (%s);;%s (*)" % (caption, " ".join(patterns),
                               tr("dialog.files.all"))
