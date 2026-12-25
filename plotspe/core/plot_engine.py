"""Which engine draws a plot (A057): the chosen one, or matplotlib in place
of a gnuplot that is not there.

GUI-free. The setting is ``plot_engine`` in the settings (config2[0]):
"gnuplot" (default) or "matplotlib". gnuplot is optional (A056): when it is
the chosen engine but cannot be started (:func:`plotspe.core.gnuplot_backend.gnuplot_found`)
and matplotlib is installed, every plot — the live preview, "Show plot",
"Save plot…", "Auto plot" and ``plotspe plot`` — is drawn with matplotlib
instead (:func:`effective`), with a calm note, never an error.

LaTeX likewise (A058): "Use LaTeX for text" is on by default, but a
matplotlib plot without a LaTeX that runs is drawn without it
(:func:`mpl_settings`), with a calm note — whichever engine was chosen.

The stored setting is never changed by this: whoever installs gnuplot later
gets their choice back at the next plot. Nothing is cached either — the
check is a file/PATH lookup (no process is started), cheap enough for every
plot.
"""

from __future__ import annotations

import shutil
import subprocess

GNUPLOT = "gnuplot"
MATPLOTLIB = "matplotlib"


def chosen(settings) -> str:
    """The engine stored in *settings*: "matplotlib", else "gnuplot" (also
    for a missing key or a value the program does not know)."""
    value = (settings or {}).get("plot_engine", GNUPLOT)
    return MATPLOTLIB if value == MATPLOTLIB else GNUPLOT


def gnuplot_found() -> bool:
    """Whether gnuplot can be started here (a bundled one or one on PATH)."""
    from plotspe.core import gnuplot_backend
    return gnuplot_backend.gnuplot_found()


def matplotlib_found() -> bool:
    """Whether matplotlib can be imported."""
    from plotspe.core import mpl_backend
    return mpl_backend.matplotlib_available()


def stands_in(settings) -> bool:
    """True when matplotlib draws in place of the chosen gnuplot: gnuplot
    is chosen, cannot be started, and matplotlib is there."""
    return (chosen(settings) == GNUPLOT and not gnuplot_found()
            and matplotlib_found())


def effective(settings) -> str:
    """The engine that draws the plots of *settings*: the chosen one, or
    matplotlib in place of a missing gnuplot (:func:`stands_in`). Without
    both engines it stays "gnuplot" — the plot then fails with the message
    how to install gnuplot, as before."""
    if chosen(settings) == MATPLOTLIB or stands_in(settings):
        return MATPLOTLIB
    return GNUPLOT


def preview_engine() -> str:
    """The engine of the live preview: gnuplot whenever it can be started
    (whatever engine is chosen — the gnuplot preview stays as it was), else
    matplotlib when it is there. Without both: "gnuplot" (its error is
    shown in the preview area)."""
    if gnuplot_found() or not matplotlib_found():
        return GNUPLOT
    return MATPLOTLIB


#: program path -> whether it answered ``--version`` (asked once per path
#: and run: a TeX installed while the program runs is found at the next
#: plot under its new path, a broken one is not asked again)
_RUNS = {}


def _runs(program) -> bool:
    """Whether *program* is on PATH and runs (``program --version`` exits
    with 0 within 20 s; no console window on Windows)."""
    exe = shutil.which(program)
    if exe is None:
        return False
    if exe not in _RUNS:
        try:
            proc = subprocess.run(
                [exe, "--version"], capture_output=True, timeout=20,
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _RUNS[exe] = proc.returncode == 0
        except (OSError, subprocess.SubprocessError, ValueError):
            _RUNS[exe] = False
    return _RUNS[exe]


def tex_found() -> bool:
    """Whether LaTeX can be run here: matplotlib's ``usetex`` runs
    ``latex`` for every text (on PATH and answering ``--version``)."""
    return _runs("latex")


def dvipng_found() -> bool:
    """Whether ``dvipng`` runs — what matplotlib's ``usetex`` needs in
    addition to LaTeX for pixel pictures (PNG, the interactive window)."""
    return _runs("dvipng")


#: what a matplotlib plot is drawn for (:func:`mpl_settings`): a file
#: extension (".pdf", ".png", ".pgf") or the interactive window
WINDOW = "window"


def without_latex(settings, target=WINDOW) -> bool:
    """True when a matplotlib plot of *settings* for *target* (a file
    extension or :data:`WINDOW`) is drawn without LaTeX although "Use LaTeX
    for text" (``mpl_usetex``, on by default) is on: there is no LaTeX
    that runs (for PNG and the window also no ``dvipng``). The plot must
    not fail for a missing TeX (A058; e.g. the Windows zip without TeX),
    whichever engine was chosen. A ``.pgf`` is never changed: it is LaTeX
    text for a LaTeX document, and matplotlib needs the chosen TeX system
    to write it anyway."""
    return latex_missing(settings, target) is not None


def latex_missing(settings, target=WINDOW):
    """Why a matplotlib plot of *settings* for *target* is drawn without
    LaTeX (:func:`without_latex`): the program that does not run here —
    "latex", or "dvipng" (LaTeX runs, but PNG and the window need it too)
    —, else None (LaTeX is used, or "Use LaTeX for text" is off). The
    callers name it in their note."""
    if not (settings or {}).get("mpl_usetex", True):
        return None
    if str(target).lower() == ".pgf":
        return None
    if not tex_found():
        return "latex"
    if str(target).lower() != ".pdf" and not dvipng_found():
        return "dvipng"
    return None


def mpl_settings(settings, target=WINDOW):
    """The settings matplotlib draws a plot of *settings* for *target* with:
    *settings* themselves, or — where LaTeX is on but cannot run here
    (:func:`without_latex`) — a copy with LaTeX off. The stored settings
    are never changed; who installs TeX gets LaTeX text at the next plot.
    The callers say it calmly (status bar, console)."""
    if without_latex(settings, target):
        return dict(settings, mpl_usetex=False)
    return settings
