"""The self-test ``plotspe --selftest`` (A049): is everything the program
needs there? For the packaged program above all (``plotspe-cli --selftest``),
for a source tree and a pip installation as well.

One line per point, ``OK`` or ``MISSING`` (German ``FEHLT``), in the
language of the command line; exit code 0 when everything is there, 1
otherwise. What is optional and not there is a ``NOTE`` (``HINWEIS``) that
does not count as missing: gnuplot, as long as matplotlib can plot (A056). Headless — the Qt check starts the platform plugin
``offscreen``, no window opens — and well below 30 seconds.

The points (:data:`CHECKS`): every module of the program imports; the NucDB
nuclide data (number of nuclides); gnuplot (its version; optional); the text catalogue
and Qt's own translations (``qtbase_<language>.qm``); the quick guides; the
licence (a packaged program: also the third-party licences); the folder of the configuration file is writable; Qt starts with
the platform plugin ``offscreen``. A check that raises counts as missing,
with the exception named.
"""

from __future__ import annotations

import os
import pkgutil
import platform
import shutil
import sys

from plotspe import i18n
from plotspe.i18n import shown, tr

#: modules that must be among the imported ones — a module list without
#: them (a bundle that lost its package data) is incomplete
ESSENTIAL_MODULES = ("plotSPE", "plotspe.cli", "plotspe.automation",
                     "plotspe.core.spe", "plotspe.gui_modern.app")

#: where the configuration is (config_location kinds) -> its catalogue key
_KIND_KEYS = {"environment": "cli.selftest.kind.environment",
              "program": "cli.selftest.kind.program",
              "user": "cli.selftest.kind.user"}

#: the QApplication the Qt check started (kept: there is one per process)
_app = []


def _say(text, out):
    """A line that never breaks the test (a windowed program has no
    console, a pipe's encoding may not take every character)."""
    try:
        print(text, file=out)
        out.flush()
    except (OSError, UnicodeError, ValueError, AttributeError):
        pass


def module_names():
    """The modules of the program: ``plotSPE`` and every module of the
    package ``plotspe`` (without the ``__main__`` ones, which run the
    program)."""
    import plotspe
    found = {"plotSPE"}
    for info in pkgutil.walk_packages(plotspe.__path__, "plotspe.",
                                      onerror=lambda name: None):
        if not info.name.endswith(".__main__"):
            found.add(info.name)
    return sorted(found)


def check_modules():
    import importlib
    names = module_names()
    failed = []
    for name in names:
        try:
            importlib.import_module(name)
        except Exception as exc:  # noqa: BLE001 — named in the line
            failed.append("%s (%s: %s)" % (name, type(exc).__name__, exc))
    failed += ["%s (not found)" % name for name in ESSENTIAL_MODULES
               if name not in names]
    if failed:
        return False, tr("cli.selftest.modules_failed", failed=len(failed),
                         count=len(names), names="; ".join(failed))
    return True, tr("cli.selftest.modules", count=len(names))


def check_nuclide_data():
    from plotspe.core import nuclides
    try:
        db = nuclides.database()
        count = len(db.nuclides(user=False))
    except nuclides.NuclideDataError as exc:
        return False, tr("cli.selftest.nucdb_failed", error=shown(exc))
    text = tr("cli.selftest.nucdb", count=count, version=db.data_version or "?",
              location=db.location)
    return count > 0, text


def check_gnuplot():
    """gnuplot answers with its version. It is optional (A056): a package
    carries it only when whoever built it bundled it, and the matplotlib
    engine plots without it - so a gnuplot that is not there is a note
    (``None``), missing only when matplotlib is not there either. A gnuplot
    that is there but gives no answer is missing (a broken one)."""
    from plotspe.core import gnuplot_backend, mpl_backend
    exe = gnuplot_backend.gnuplot_executable()
    problem = gnuplot_backend.missing_gnuplot(exe)
    if problem is not None:
        if mpl_backend.matplotlib_available():
            return None, tr("cli.selftest.gnuplot_optional",
                            problem=shown(problem))
        return False, tr("cli.selftest.gnuplot_failed", problem=shown(problem))
    version = gnuplot_backend.gnuplot_version(exe)
    if not version:
        return False, tr("cli.selftest.gnuplot_silent", exe=exe)
    return True, tr("cli.selftest.gnuplot", version=version,
                    exe=shutil.which(exe) or exe)


def check_catalog():
    english = set(i18n.CATALOGS[i18n.DEFAULT])
    lacking = [tr("cli.selftest.catalog_lacks",
                  language=i18n.LANGUAGE_NAMES.get(code, code),
                  count=len(english - set(texts)))
               for code, texts in sorted(i18n.CATALOGS.items())
               if english - set(texts)]
    if not english or lacking:
        return False, tr("cli.selftest.catalog_failed",
                         error="; ".join(lacking) or "no texts")
    return True, tr("cli.selftest.catalog", count=len(english), languages=", ".join(
        i18n.LANGUAGE_NAMES.get(code, code) for code in sorted(i18n.CATALOGS)))


def _qt_translation_files():
    return ["qtbase_%s" % code for code in sorted(i18n.CATALOGS)
            if code != i18n.DEFAULT]


def check_qt_translation():
    """Qt's own texts (OK, Cancel …, A040) in every language of the
    catalogue other than English: ``qtbase_<language>.qm`` where Qt looks
    for it (the window loads it the same way)."""
    from PySide6.QtCore import QLibraryInfo, QTranslator
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    found = []
    for name in _qt_translation_files():
        if not QTranslator().load(name, folder):
            return False, tr("cli.selftest.qt_translation_failed",
                             file=name + ".qm", folder=folder)
        found.append(os.path.join(folder, name + ".qm"))
    return True, tr("cli.selftest.qt_translation", path=", ".join(found) or "-")


def _docs_dir():
    from plotspe.gui_modern import app
    return app._docs_dir()


def check_quick_guides():
    """The quick guide of every language (Help › Quick guide, F1) — where
    the window looks for them (also in a pip installation, A051)."""
    from plotspe.gui_modern import app
    docs = app.guides_dir()
    paths = [os.path.join(docs, "user-guide.md")] + [
        os.path.join(docs, "user-guide.%s.md" % code)
        for code in sorted(i18n.CATALOGS) if code != i18n.DEFAULT]
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        return False, tr("cli.selftest.guides_failed", paths=", ".join(missing))
    return True, tr("cli.selftest.guides", paths=", ".join(paths))


def _installed_license():
    """LICENSE of an installed package (pip: in its .dist-info), or None."""
    try:
        from importlib import metadata
        files = metadata.distribution("plotspe").files or ()
    except Exception:  # noqa: BLE001 — not installed: nothing there
        return None
    for entry in files:
        if os.path.basename(str(entry)) == "LICENSE":
            path = str(entry.locate())
            if os.path.isfile(path):
                return path
    return None


def check_license():
    """The licence travels with the program (GPL, A043): LICENSE beside the
    program's data (source tree, packaged program) or in the package's
    metadata (pip installation). A packaged program also carries the
    licences of the third-party software it bundles (A054): their overview
    ``licenses/README.txt`` beside LICENSE."""
    path = os.path.join(os.path.dirname(_docs_dir()), "LICENSE")
    if getattr(sys, "frozen", False):
        if not os.path.isfile(path):
            return False, tr("cli.selftest.license_failed",
                             path=os.path.dirname(path))
        overview = os.path.join(os.path.dirname(path), "licenses", "README.txt")
        if not os.path.isfile(overview):
            return False, tr("cli.selftest.licenses_failed", path=overview)
        return True, tr("cli.selftest.license_package", path=path,
                        overview=overview)
    if os.path.isfile(path):
        return True, tr("cli.selftest.license", path=path)
    installed = _installed_license()
    if installed:
        return True, tr("cli.selftest.license", path=installed)
    return False, tr("cli.selftest.license_failed", path=os.path.dirname(path))


def check_config():
    """The configuration file can be saved: its folder exists and can be
    written. Nothing is created or changed — neither the file nor its
    folder (A051; before, the folder was created here; saving does not
    create it, so a missing one is reported)."""
    import plotSPE
    from plotspe.core import config_location
    path = plotSPE.CONFIG_FILE
    kind = tr(_KIND_KEYS.get(plotSPE.CONFIG_LOCATION.kind,
                             "cli.selftest.kind.environment"))
    folder = os.path.dirname(os.path.abspath(path))
    if not config_location.is_writable_dir(folder):
        return False, tr("cli.selftest.config_failed", path=path, kind=kind)
    return True, tr("cli.selftest.config", path=path, kind=kind)


def _offscreen_plugin_there():
    """True when Qt's platform plugin "offscreen" is installed — without
    it, starting Qt would end the whole process."""
    from PySide6.QtCore import QLibraryInfo
    folder = os.path.join(
        QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath), "platforms")
    try:
        return any("offscreen" in name for name in os.listdir(folder))
    except OSError:
        return False


def check_qt():
    """Qt starts headless with the platform plugin "offscreen" (an
    application that runs already is taken as it is)."""
    import PySide6
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        if not _offscreen_plugin_there():
            return False, tr("cli.selftest.qt_failed",
                             error="platform plugin 'offscreen' not found")
        previous = os.environ.get("QT_QPA_PLATFORM")
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        try:
            app = QApplication(["plotspe", "-platform", "offscreen"])
        finally:
            if previous is None:
                os.environ.pop("QT_QPA_PLATFORM", None)
            else:
                os.environ["QT_QPA_PLATFORM"] = previous
        _app.append(app)
    name = app.platformName()
    return bool(name), tr("cli.selftest.qt", platform=name,
                          version=PySide6.__version__)


#: the checks in the order of the output
CHECKS = (check_modules, check_nuclide_data, check_gnuplot, check_catalog,
          check_qt_translation, check_quick_guides, check_license,
          check_config, check_qt)


def run(out=None, checks=CHECKS):
    """Run *checks*, one line each on *out* (default: stdout); returns
    the exit code: 0 everything OK, 1 something missing. A check returns
    ``(ok, text)``; ``ok`` None is a note on something optional that is
    not there, which does not count as missing."""
    out = sys.stdout if out is None else out
    import plotspe
    _say(tr("cli.selftest.title", version=plotspe.__version__,
            python=platform.python_version(), system=platform.system()), out)
    ok_word, missing_word = tr("cli.selftest.ok"), tr("cli.selftest.missing")
    note_word = tr("cli.selftest.note")
    width = max(len(ok_word), len(missing_word), len(note_word))
    missing = 0
    for check in checks:
        try:
            ok, text = check()
        except Exception as exc:  # noqa: BLE001 — a failed check is missing
            ok, text = False, "%s: %s: %s" % (
                check.__name__.replace("check_", ""), type(exc).__name__,
                shown(exc))
        missing += ok is not None and not ok
        word = note_word if ok is None else ok_word if ok else missing_word
        _say("%-*s %s" % (width, word, text), out)
    _say(tr("cli.selftest.result_ok") if not missing
         else tr("cli.selftest.result_missing", count=missing), out)
    return 0 if not missing else 1
