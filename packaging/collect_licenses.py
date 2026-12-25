"""Collect the licence texts of everything a program package bundles (A054, A055).

A program package (AppImage, Windows zip, macOS app) carries the Python
interpreter, Qt/PySide6, numpy, matplotlib … beside plotSPE itself; each of
them asks that its licence travels with every copy. The spec
(``packaging/plotspe.spec``) calls :func:`collect` before each build; it
writes ``<target>/licenses/``, which goes into the package beside
``LICENSE`` and ``NOTICE``:

* one folder per component, ``<name>-<version>/``, with its licence files;
* ``README.txt``: per component name, version, licence (from its metadata)
  and the files.

Where the files come from (checked on the real wheels):

1. the ``License-File`` entries of the metadata (core metadata 2.2+): the
   files under ``*.dist-info/licenses/`` (or directly in ``*.dist-info/``
   for older wheels) — numpy, for example, lists 17 there, among them the
   licences of the libraries it bundles (OpenBLAS, libgfortran);
2. otherwise the files in ``*.dist-info/`` whose name starts with
   LICENSE, LICENCE, COPYING or NOTICE (matplotlib, alabaster: older
   wheels without ``License-File``; matplotlib's file also holds the
   licences of its fonts, DejaVu and STIX among them);
3. otherwise, when the ``License`` field of the metadata is a whole licence
   text (several lines), that text as ``LICENSE-from-metadata.txt``.

Files elsewhere in a distribution are not taken: only these places are
where a distribution declares its licence. A distribution with neither a
file nor a licence named in its metadata stops the build
(:class:`LicenseMissing`): an incomplete package is not handed on by
accident. One with a licence named but no file (PySide6, shiboken6,
sphinx-mathjax-offline) is a warning and a note in README.txt — unless the
build supplies the text (``extra``), which the spec does for these.

Dependencies are followed through ``Requires-Dist`` (environment markers
evaluated for this interpreter, extras never taken, distributions that are
not installed skipped); ``alone`` names distributions of which only their
own files go into the package (the PyInstaller bootloader, the handbook's
static files), so their dependencies are not followed. Qt for Python gets the
list of the third-party components inside Qt (``licenses/qt-third-party.txt``,
written from Qt's sources by ``packaging/qt_third_party.py``).

After PyInstaller's analysis (A055):

* :func:`trim` leaves out what the program does not need and what every
  system has anyway: a few Qt plugins (``LEFT_OUT_PLUGINS``), on Linux the
  libraries of the AppImage exclude list (``LINUX_SYSTEM_LIBRARIES``), and
  every library then needed by nothing that stays; :func:`drop_links`
  then drops the links to them that PyInstaller files under the data files;
* :func:`collect_binaries` assigns every bundled library to a component:
  to the Python distribution that installed it, to Python itself, to a group
  named by rule (the Microsoft C++ runtime on Windows), or to the system
  package it comes from (Linux: ``dpkg``/``rpm``, macOS: Homebrew), whose
  copyright file goes to ``licenses/system/<package>-<version>/``;
  README.txt names the libraries of each component. A library without any
  of these stops the build (:class:`LicenseMissing`);
* :func:`check_bundle` checks a built program folder: every binary in it is
  named in licenses/README.txt, and no link in it points at nothing
  (:func:`dead_links`; ``python packaging/collect_licenses.py --check
  dist/plotSPE``).

Standard library only: importable and testable without PyInstaller.
"""
import importlib.metadata as metadata
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import sysconfig
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))

#: the upstream copyright and permission notice of gnuplot (file
#: ``Copyright`` of its source tree, unchanged)
GNUPLOT_COPYRIGHT = os.path.join(HERE, "licenses", "gnuplot-Copyright.txt")
#: the texts the build supplies for distributions that ship none
LGPL_3 = os.path.join(HERE, "licenses", "LGPL-3.0.txt")
APACHE_2 = os.path.join(HERE, "licenses", "Apache-2.0.txt")
#: the third-party components inside Qt with their licences (written from
#: Qt's sources by qt_third_party.py); goes with Qt for Python
QT_THIRD_PARTY = os.path.join(HERE, "licenses", "qt-third-party.txt")
#: the distributions that carry the Qt libraries; the first one collected
#: gets QT_THIRD_PARTY
QT_DISTRIBUTIONS = ("pyside6-essentials", "pyside6")

#: a licence file in a .dist-info folder (rule 2)
LICENSE_NAME = re.compile(r"^(LICEN[CS]E|COPYING|NOTICE)", re.I)
#: a licence file in a bundled gnuplot folder: Copyright, COPYING*,
#: license*, *LICENSE*
GNUPLOT_LICENSE_NAME = re.compile(r"^(copyright|copying)|licen[cs]e", re.I)

README = "README.txt"
#: the file a licence text from the metadata is written to (rule 3)
METADATA_TEXT = "LICENSE-from-metadata.txt"


class LicenseMissing(Exception):
    """A bundled distribution has neither a licence file nor a licence in
    its metadata, or a bundled library belongs to no component with a
    licence."""

    def __init__(self, name, reason=None):
        super().__init__(
            "%s: %s - the package would be incomplete" % (name, reason or (
                "no licence file and no licence in its metadata; supply "
                "the text (extra) or leave the distribution out")))
        self.name = name


@dataclass
class Entry:
    """One component in licenses/: its files are relative to licenses/
    (``/`` separators); ``kept`` are licence files that stay where they are
    in the program folder (relative to it)."""
    name: str
    version: str = ""
    license: str = ""
    folder: str = ""
    files: list = field(default_factory=list)
    kept: list = field(default_factory=list)
    note: str = ""
    #: the bundled libraries and programs of the component (their names in
    #: the package, relative to the folder that holds licenses/; a name
    #: ending in / is a whole folder)
    libraries: list = field(default_factory=list)
    #: a library of the build system: its package, version, distribution
    #: and source package
    package: str = ""
    system: bool = False
    #: the real paths of the files the distribution installed (not written)
    paths: set = field(default_factory=set, repr=False)


def _warn(text):
    print("WARNING: " + text, file=sys.stderr)


def normalize(name):
    """The name of a distribution as pip compares them (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _folder_name(text):
    return re.sub(r"[^A-Za-z0-9._+-]+", "_", text).strip("_") or "_"


# --- Requires-Dist -----------------------------------------------------------

def marker_environment():
    """The values of the environment markers for this interpreter; extras
    are never wanted (``extra`` is empty)."""
    impl = sys.implementation
    version = impl.version
    impl_version = "%d.%d.%d" % version[:3]
    if version.releaselevel != "final":
        impl_version += version.releaselevel[0] + str(version.serial)
    return {
        "python_version": "%d.%d" % sys.version_info[:2],
        "python_full_version": platform.python_version(),
        "sys_platform": sys.platform,
        "platform_system": platform.system(),
        "platform_machine": platform.machine(),
        "platform_release": platform.release(),
        "platform_version": platform.version(),
        "platform_python_implementation": platform.python_implementation(),
        "implementation_name": impl.name,
        "implementation_version": impl_version,
        "os_name": os.name,
        "extra": "",
    }


_TOKEN = re.compile(r"""\s*(?:(?P<str>'[^']*'|"[^"]*")"""
                    r"""|(?P<op>===|==|!=|~=|<=|>=|<|>|\(|\))"""
                    r"""|(?P<word>[A-Za-z_][A-Za-z0-9_.]*))""")
_VERSION_VARS = {"python_version", "python_full_version",
                 "implementation_version", "platform_release"}


def _tokens(text):
    pos, out = 0, []
    text = text.strip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            raise ValueError("cannot read the marker %r" % text)
        pos = m.end()
        if m.group("str") is not None:
            out.append(("str", m.group("str")[1:-1]))
        elif m.group("op") is not None:
            out.append(("op", m.group("op")))
        else:
            out.append(("word", m.group("word")))
    return out


def _version(text):
    parts = re.findall(r"\d+", text.split("+")[0])
    return tuple(int(p) for p in parts) if parts else None


def _compare(left, op, right, versions):
    if op == "in":
        return left in right
    if op == "not in":
        return left not in right
    if versions:
        lv, rv = _version(left), _version(right)
        if lv is not None and rv is not None:
            if op == "~=":
                return lv >= rv and lv[:max(len(rv) - 1, 1)] == rv[:max(len(rv) - 1, 1)]
            length = max(len(lv), len(rv))
            left, right = (lv + (0,) * (length - len(lv)),
                           rv + (0,) * (length - len(rv)))
    if op in ("==", "==="):
        return left == right
    if op == "!=":
        return left != right
    if op == "<":
        return left < right
    if op == "<=":
        return left <= right
    if op == ">":
        return left > right
    if op in (">=", "~="):
        return left >= right
    raise ValueError("unknown comparison %r" % op)


def evaluate_marker(text, environment=None):
    """True when the environment marker *text* (PEP 508: comparisons joined
    by ``and``/``or``, parentheses) holds for *environment* (default:
    :func:`marker_environment`)."""
    env = marker_environment() if environment is None else environment
    tokens = _tokens(text)
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else (None, None)

    def take():
        nonlocal pos
        pos += 1
        return tokens[pos - 1]

    def value():
        kind, text_ = take()
        if kind == "str":
            return text_, None
        if kind == "word":
            return env.get(text_, ""), text_
        raise ValueError("a value expected in the marker")

    def comparison():
        if peek() == ("op", "("):
            take()
            result = disjunction()
            if take() != ("op", ")"):
                raise ValueError("')' expected in the marker")
            return result
        left, lname = value()
        kind, op = take()
        if kind == "word" and op == "not" and peek() == ("word", "in"):
            take()
            op = "not in"
        elif not (kind == "op" or (kind == "word" and op == "in")):
            raise ValueError("a comparison expected in the marker")
        right, rname = value()
        versions = lname in _VERSION_VARS or rname in _VERSION_VARS
        return _compare(left, op, right, versions)

    def conjunction():
        result = comparison()
        while peek() == ("word", "and"):
            take()
            result = comparison() and result
        return result

    def disjunction():
        result = conjunction()
        while peek() == ("word", "or"):
            take()
            result = conjunction() or result
        return result

    result = disjunction()
    if pos != len(tokens):
        raise ValueError("cannot read the marker %r" % text)
    return result


def required_name(requirement, environment=None):
    """The distribution a ``Requires-Dist`` line asks for here, or None
    when its marker does not hold (an extra, another platform)."""
    spec, _sep, marker = requirement.partition(";")
    if marker.strip() and not evaluate_marker(marker, environment):
        return None
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", spec)
    return m.group(1) if m else None


# --- distributions -------------------------------------------------------------

def _index(path=None):
    """normalized name -> distribution; the first one found wins, as for
    ``importlib.metadata.distribution``."""
    found = {}
    dists = (metadata.distributions(path=list(path)) if path is not None
             else metadata.distributions())
    for dist in dists:
        name = dist.metadata["Name"]
        if name:
            found.setdefault(normalize(name), dist)
    return found


def resolve(top_level, *, alone=(), path=None, warn=_warn):
    """The distributions to collect: *top_level* and, except for those in
    *alone*, what they require here, recursively; in the order met."""
    index = _index(path)
    alone = {normalize(n) for n in alone}
    top = {normalize(n) for n in top_level}
    env = marker_environment()
    found, followed = {}, set()
    todo = [(n, normalize(n) not in alone) for n in top_level]
    while todo:
        name, follow = todo.pop(0)
        key = normalize(name)
        dist = index.get(key)
        if dist is None:
            if key in top:
                warn("%s is not installed - not collected" % name)
            continue
        found.setdefault(key, dist)
        if follow and key not in followed:
            followed.add(key)
            for requirement in dist.requires or ():
                dep = required_name(requirement, env)
                if dep:
                    todo.append((dep, True))
    return list(found.values())


def license_of(meta):
    """The licence a distribution names: ``License-Expression``, otherwise
    a one-line ``License``, otherwise the licence classifiers; "" when
    none. A ``License`` of several lines is a licence text, not a name."""
    expression = (meta.get("License-Expression") or "").strip()
    if expression:
        return expression
    text = (meta.get("License") or "").strip()
    if text and "\n" not in text and text.upper() != "UNKNOWN":
        return text
    classifiers = [c.split(" :: ")[-1].strip()
                   for c in meta.get_all("Classifier") or ()
                   if c.startswith("License ::")]
    return "; ".join(classifiers)


def _dist_info(dist):
    """The .dist-info folder of *dist* (a path), or None."""
    path = getattr(dist, "_path", None)
    if path is not None and str(path).endswith(".dist-info"):
        return str(path)
    for entry in dist.files or ():
        first = entry.parts[0] if entry.parts else ""
        if first.endswith(".dist-info"):
            return str(dist.locate_file(first))
    return None


def license_files(dist):
    """(source path, name relative to the component's folder) of the
    licence files of *dist* (rules 1 and 2 of the module's text)."""
    info = _dist_info(dist)
    if info is None or not os.path.isdir(info):
        return []
    found = []
    for declared in dist.metadata.get_all("License-File") or ():
        rel = declared.replace("\\", "/").lstrip("/")
        for base in (os.path.join(info, "licenses"), info):
            source = os.path.join(base, *rel.split("/"))
            if os.path.isfile(source):
                found.append((source, rel))
                break
    if found:
        return found
    for name in sorted(os.listdir(info)):
        source = os.path.join(info, name)
        if os.path.isfile(source) and LICENSE_NAME.match(name):
            found.append((source, name))
    licenses = os.path.join(info, "licenses")
    for folder, _dirs, files in os.walk(licenses):
        for name in files:
            source = os.path.join(folder, name)
            found.append((source, os.path.relpath(source, licenses)
                          .replace(os.sep, "/")))
    return sorted(found, key=lambda pair: pair[1])


def python_license():
    """LICENSE.txt of the running Python (the interpreter the package
    bundles), or None: in the standard library folder (Linux, macOS), at
    the prefix (Windows)."""
    version = "python%d.%d" % sys.version_info[:2]
    candidates = [os.path.join(sysconfig.get_path("stdlib"), "LICENSE.txt"),
                  os.path.join(sys.base_prefix, "LICENSE.txt"),
                  os.path.join(sys.base_prefix, "lib", version, "LICENSE.txt"),
                  os.path.join(sys.base_prefix, "Lib", "LICENSE.txt")]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def gnuplot_license_files(gnuplot_dir):
    """The licence files inside a bundled gnuplot folder (Copyright,
    COPYING*, license*, *LICENSE*), relative to it with ``/``, sorted."""
    found = []
    for folder, _dirs, files in os.walk(gnuplot_dir):
        for name in files:
            if GNUPLOT_LICENSE_NAME.search(name):
                rel = os.path.relpath(os.path.join(folder, name), gnuplot_dir)
                found.append(rel.replace(os.sep, "/"))
    return sorted(found)


#: where a build finds the gnuplot it takes along: gnuplot/bin/<program>
#: in the repo root (the same layout the program looks for, A056)
GNUPLOT_PROGRAM = {"Windows": "gnuplot.exe"}


def gnuplot_to_bundle(root, system=None):
    """The gnuplot folder a build takes along (A056), with the line the build
    prints: ``(folder, note)``. The folder is ``<root>/gnuplot`` when it
    holds the program, ``bin/gnuplot.exe`` on Windows, ``bin/gnuplot`` on
    Linux/macOS (*system*: default this one) - otherwise None: the package
    carries no gnuplot, the program uses an installed one (or the matplotlib
    engine). gnuplot is never bundled unless whoever builds puts it there."""
    import platform
    system = system or platform.system()
    program = GNUPLOT_PROGRAM.get(system, "gnuplot")
    folder = os.path.join(root, "gnuplot")
    if os.path.isfile(os.path.join(folder, "bin", program)):
        return folder, ("gnuplot: bundling %s (bin/%s) - it goes into the "
                        "package at gnuplot/, its licence to licenses/gnuplot/"
                        % (folder, program))
    if os.path.isdir(folder):
        return None, ("NOTE: %s holds no bin/%s - gnuplot is NOT bundled."
                      % (folder, program))
    return None, ("NOTE: gnuplot is not bundled (optional): the program uses "
                  "an installed gnuplot, or the matplotlib engine. To bundle "
                  "it, put a folder gnuplot/ with bin/%s into the repo root "
                  "(packaging/README.md)." % program)


# --- collect -----------------------------------------------------------------

def _copy(source, target_root, folder, rel):
    target = os.path.join(target_root, folder, *rel.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(source, target)
    return folder + "/" + rel


def _installed_paths(dist):
    """The real paths of the files *dist* installed (from its RECORD)."""
    found = set()
    for entry in dist.files or ():
        try:
            found.add(os.path.realpath(str(dist.locate_file(entry))))
        except (OSError, ValueError):
            pass
    return found


def collect(top_level, target_dir, *, extra=(), alone=(), gnuplot_dir=None,
            gnuplot_copyright=GNUPLOT_COPYRIGHT, qt_third_party=QT_THIRD_PARTY,
            path=None, warn=_warn):
    """Write ``<target_dir>/licenses/`` (emptied first) for the
    distributions *top_level* and their dependencies (see :func:`resolve`)
    and return the entries (:class:`Entry`), as listed in its README.txt.

    *extra*: (name, licence file[, licence[, version]]) — a text for a
    collected distribution of that name (one that ships none), otherwise a
    component of its own (the Python interpreter). *gnuplot_dir*: the gnuplot
    folder the package bundles at ``gnuplot/``: gnuplot's copyright notice
    goes to ``licenses/gnuplot/``, the licence files inside the folder (they
    stay there) are listed. *qt_third_party*: the list of Qt's third-party
    components, given to the first of QT_DISTRIBUTIONS collected. *path*:
    where to look for distributions (default ``sys.path``).

    Raises :class:`LicenseMissing` for a distribution with neither a licence
    file nor a licence in its metadata."""
    root = os.path.join(target_dir, "licenses")
    if os.path.isdir(root):
        shutil.rmtree(root)
    os.makedirs(root)
    supplied = {}
    standalone = []
    dists = sorted(resolve(top_level, alone=alone, path=path, warn=warn),
                   key=lambda d: normalize(d.metadata["Name"]))
    names = {normalize(d.metadata["Name"]) for d in dists}
    qt_holder = next((n for n in QT_DISTRIBUTIONS if n in names), None)
    for item in extra:
        name, source = item[0], item[1]
        if not os.path.isfile(source):
            raise FileNotFoundError("licence text for %s not found: %s"
                                    % (name, source))
        if normalize(name) in names:
            supplied.setdefault(normalize(name), []).append(source)
        else:
            standalone.append(item)

    entries = []
    for dist in dists:
        meta = dist.metadata
        name, version = meta["Name"], dist.version
        entry = Entry(name, version, license_of(meta),
                      _folder_name("%s-%s" % (name, version)))
        entry.paths = _installed_paths(dist)
        for source, rel in license_files(dist):
            entry.files.append(_copy(source, root, entry.folder, rel))
        text = (meta.get("License") or "").strip()
        if not entry.files and "\n" in text:
            target = os.path.join(root, entry.folder, METADATA_TEXT)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                f.write(text + "\n")
            entry.files.append(entry.folder + "/" + METADATA_TEXT)
            entry.license = entry.license or "see " + METADATA_TEXT
        for source in supplied.get(normalize(name), ()):
            had_files = bool(entry.files)
            entry.files.append(_copy(source, root, entry.folder,
                                     os.path.basename(source)))
            if not had_files:
                entry.note = ("the distribution ships no licence file; the "
                              "text of its licence is supplied by the build")
        if not entry.files:
            if not entry.license:
                raise LicenseMissing(name)
            entry.note = ("the distribution ships no licence file; licence "
                          "from its metadata only")
            warn("%s %s: no licence file, only the licence %r in its metadata"
                 % (name, version, entry.license))
        if normalize(name) == qt_holder:
            if not os.path.isfile(qt_third_party):
                raise FileNotFoundError("the list of Qt's third-party components "
                                        "is missing: %s" % qt_third_party)
            entry.files.append(_copy(qt_third_party, root, entry.folder,
                                     os.path.basename(qt_third_party)))
        entries.append(entry)

    for item in standalone:
        name, source = item[0], item[1]
        licence = item[2] if len(item) > 2 else ""
        version = item[3] if len(item) > 3 else ""
        folder = _folder_name("%s-%s" % (name, version) if version else name)
        entry = Entry(name, version, licence, folder)
        entry.files.append(_copy(source, root, folder, os.path.basename(source)))
        entries.append(entry)

    if gnuplot_dir is not None:
        entry = Entry("gnuplot", "", "gnuplot licence (Copyright 1986 - 1993, "
                      "1998, 2004 Thomas Williams, Colin Kelley)", "gnuplot")
        entry.files.append(_copy(gnuplot_copyright, root, "gnuplot",
                                 os.path.basename(gnuplot_copyright)))
        entry.kept = ["gnuplot/" + rel
                      for rel in gnuplot_license_files(gnuplot_dir)]
        entry.libraries = ["gnuplot/"]
        # a library of the folder that PyInstaller also puts beside the
        # programs (a dependency of gnuplot.exe found next to it) is gnuplot's
        entry.paths = {os.path.normcase(os.path.realpath(os.path.join(folder, name)))
                       for folder, _dirs, files in os.walk(gnuplot_dir)
                       for name in files}
        if entry.kept:
            entry.note = ("the folder gnuplot/ as it was bundled (the program "
                          "unchanged); the licence files in it stay there, "
                          "libraries it takes from the build system are "
                          "listed below with their packages")
        else:
            entry.note = "no licence file found in the bundled folder gnuplot/"
            warn("the bundled gnuplot folder %s holds no licence file "
                 "(Copyright, COPYING, license ...)" % gnuplot_dir)
        entries.append(entry)

    write_readme(os.path.join(root, README), entries)
    return entries


# --- leaving out (A055) --------------------------------------------------------

#: Qt plugins the packages leave out: (plugin type, name without the lib
#: prefix and the suffix, why). Each would bring libraries the program does
#: not use.
LEFT_OUT_PLUGINS = (
    ("platformthemes", "qgtk3",
     "the GTK 3 platform theme (GNOME-like desktops): it brings GTK 3, GDK, "
     "cairo, Pango, ATK and their libraries; Qt uses its own GNOME theme "
     "instead"),
    ("imageformats", "qpdf",
     "PDF as an image format: it brings Qt PDF (PDFium); the program reads "
     "no PDF images"),
    ("platforminputcontexts", "qtvirtualkeyboardplugin",
     "Qt's on-screen keyboard: it brings Qt Quick and Qt QML"),
)

#: libraries every Linux desktop has, which an AppImage must not bring (a
#: bundled copy can clash with the system's graphics drivers or fonts): the
#: exclude list of the AppImage project
#: (https://github.com/AppImageCommunity/pkg2appimage, file "excludelist");
#: PyInstaller leaves out glibc by itself
LINUX_SYSTEM_LIBRARIES = frozenset((
    "ld-linux.so.2", "ld-linux-x86-64.so.2", "libanl.so.1",
    "libBrokenLocale.so.1", "libcidn.so.1", "libc.so.6", "libdl.so.2",
    "libm.so.6", "libmvec.so.1", "libnss_compat.so.2", "libnss_dns.so.2",
    "libnss_files.so.2", "libnss_hesiod.so.2", "libnss_nisplus.so.2",
    "libnss_nis.so.2", "libpthread.so.0", "libresolv.so.2", "librt.so.1",
    "libthread_db.so.1", "libutil.so.1", "libstdc++.so.6", "libGL.so.1",
    "libEGL.so.1", "libGLdispatch.so.0", "libGLX.so.0", "libOpenGL.so.0",
    "libdrm.so.2", "libglapi.so.0", "libgbm.so.1", "libxcb.so.1",
    "libX11.so.6", "libX11-xcb.so.1", "libwayland-client.so.0",
    "libasound.so.2", "libfontconfig.so.1", "libfreetype.so.6",
    "libharfbuzz.so.0", "libcom_err.so.2", "libexpat.so.1", "libgcc_s.so.1",
    "libgpg-error.so.0", "libICE.so.6", "libSM.so.6", "libusb-1.0.so.0",
    "libuuid.so.1", "libz.so.1", "libjack.so.0", "libpipewire-0.3.so.0",
    "libxcb-dri3.so.0", "libxcb-dri2.so.0", "libfribidi.so.0",
    "libgmp.so.10",
))

#: why a library of LINUX_SYSTEM_LIBRARIES is left out
ON_EVERY_LINUX = "part of every Linux system (AppImage exclude list)"


def left_out_plugin(name):
    """Why the plugin *name* (its name in the package) is left out, or None."""
    rel = name.replace("\\", "/")
    for kind, plugin, why in LEFT_OUT_PLUGINS:
        if re.search(r"(^|/)plugins/%s/(lib)?%s\.(so|dll|dylib)$"
                     % (re.escape(kind), re.escape(plugin)), rel, re.I):
            return why
    return None


def elf_needed(path):
    """The libraries an ELF file links (its DT_NEEDED entries); [] for a
    file that is no ELF file."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"\x7fELF":
        return []
    bits64 = data[4] == 2
    end = "<" if data[5] == 1 else ">"
    if bits64:
        shoff, = struct.unpack_from(end + "Q", data, 0x28)
        shentsize, shnum = struct.unpack_from(end + "HH", data, 0x3A)
        header, dyn = end + "IIQQQQI", end + "qQ"
    else:
        shoff, = struct.unpack_from(end + "I", data, 0x20)
        shentsize, shnum = struct.unpack_from(end + "HH", data, 0x2E)
        header, dyn = end + "IIIIIII", end + "iI"
    sections = []
    for i in range(shnum):
        _n, kind, _f, _a, offset, size, link = struct.unpack_from(
            header, data, shoff + i * shentsize)
        sections.append((kind, offset, size, link))
    needed = []
    step = struct.calcsize(dyn)
    for kind, offset, size, link in sections:
        if kind != 6:                       # SHT_DYNAMIC
            continue
        strings = sections[link][1]
        for pos in range(offset, offset + size - step + 1, step):
            tag, value = struct.unpack_from(dyn, data, pos)
            if tag == 0:                    # DT_NULL
                break
            if tag == 1:                    # DT_NEEDED
                start = strings + value
                needed.append(data[start:data.index(b"\0", start)]
                              .decode("utf-8", "replace"))
    return needed


def trim(toc, imports, *, system=None):
    """Leave out of *toc* (PyInstaller's binaries: (name in the package,
    source, type)) the plugins of LEFT_OUT_PLUGINS, on Linux the libraries
    of LINUX_SYSTEM_LIBRARIES, and then, again and again, every library that
    only left-out files need. *imports(source)* names the libraries a file
    links (file names); a file it cannot read counts as needing everything.

    Returns (kept, left_out): the entries that stay, in their order, and
    (name, why) for the others."""
    system = system or sys.platform
    fold = str.lower if system in ("win32", "darwin") else str
    out = {}
    for dest, _source, _kind in toc:
        why = left_out_plugin(dest)
        if (why is None and system.startswith("linux")
                and os.path.basename(dest) in LINUX_SYSTEM_LIBRARIES):
            why = ON_EVERY_LINUX
        if why:
            out[dest] = why
    files = [(d, s, k) for d, s, k in toc if k != "SYMLINK"]
    needs = {}
    for dest, source, _kind in files:
        try:
            needs[dest] = {fold(os.path.basename(n)) for n in imports(source)}
        except Exception:                   # unreadable: keep what it may need
            needs[dest] = None
    changed = True
    while changed:
        changed = False
        for dest, _source, kind in files:
            if dest in out or kind != "BINARY":
                continue
            name = fold(os.path.basename(dest))
            needers = [d for d, names in needs.items()
                       if d != dest and (names is None or name in names)]
            if needers and all(d in out for d in needers):
                out[dest] = "needed only by what is left out (%s)" % ", ".join(
                    sorted(os.path.basename(d) for d in needers)[:3])
                changed = True
    kept, links = drop_links([entry for entry in toc if entry[0] not in out], out)
    out.update(links)
    return kept, sorted(out.items())


def drop_links(toc, gone):
    """*toc* without its SYMLINK entries (name, target relative to the
    link's folder, "SYMLINK") that point at a name of *gone* or at such a
    link. PyInstaller links the libraries of subfolders into the top folder
    of the package and files these links under the data files (Analysis.datas);
    a link to a library left out would point at nothing.

    Returns (kept, left_out): the entries that stay, in their order, and
    (name, why) for the links dropped."""
    gone = {d.replace(os.sep, "/") for d in gone}
    links = {}
    changed = True
    while changed:
        changed = False
        for dest, source, kind in toc:
            name = dest.replace(os.sep, "/")
            if kind != "SYMLINK" or dest in links or name in gone:
                continue
            target = os.path.normpath(os.path.join(os.path.dirname(dest), source))
            if target.replace(os.sep, "/") in gone:
                links[dest] = "a link to %s" % source
                gone.add(name)
                changed = True
    kept = [entry for entry in toc if entry[0] not in links]
    return kept, sorted(links.items())


# --- whose library is it? (A055) -----------------------------------------------

#: the C/C++ runtime of Microsoft Visual C++ (and the Universal CRT) on Windows
MSVC_RUNTIME = re.compile(r"^(vcruntime\d+(_\d+)?|msvcp\d+(_\w+)?|concrt\d+|"
                          r"vccorlib\d+|vcomp\d+|ucrtbase|api-ms-win-[\w.-]+)\.dll$",
                          re.I)
MSVC_GROUP = "Microsoft Visual C++ runtime"
MSVC_NOTE = ("the C/C++ runtime of Microsoft Visual C++, which Python and Qt are "
             "built with: Microsoft's Distributable Code, passed on unchanged "
             "with programs for Windows (its conditions are stated in the "
             "licence of Python's Windows build, in the folder Python-* here)")
#: on macOS: libraries of the system itself (PyInstaller does not bundle them)
MACOS_SYSTEM = ("/usr/lib/", "/System/Library/")
MACOS_GROUP = "macOS system libraries"
#: a library of Python itself on any system
PYTHON_LIBRARY = re.compile(r"^(lib)?python\d[\d.]*(m|d|t)?\.(so[\d.]*|dll|dylib)$|"
                            r"^python\d+\.dll$", re.I)


@dataclass
class SystemPackage:
    """The system package a library comes from."""
    name: str
    version: str
    files: list                 # its licence/copyright files (paths)
    license: str = ""
    source: str = ""            # source package and version
    distribution: str = ""


def _run(args):
    """stdout of *args*, or None when it cannot run or fails."""
    try:
        result = subprocess.run(args, capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
    except OSError:
        return None
    return result.stdout if result.returncode == 0 else None


def distribution_name(os_release="/etc/os-release"):
    """PRETTY_NAME of /etc/os-release ("Ubuntu 22.04.5 LTS"), or ""."""
    try:
        with open(os_release, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return ""
    m = re.search(r'^PRETTY_NAME=(["\']?)(.*)\1\s*$', text, re.M)
    return m.group(2) if m else ""


def _path_variants(path):
    """*path* and its other names on systems where /lib is /usr/lib."""
    found = []
    for p in (path, os.path.realpath(path)):
        p = p.replace(os.sep, "/")
        found.append(p)
        for short in ("/lib/", "/lib64/", "/lib32/", "/bin/", "/sbin/"):
            if p.startswith(short):
                found.append("/usr" + p)
            elif p.startswith("/usr" + short):
                found.append(p[4:])
    return list(dict.fromkeys(found))


def dep5_licenses(path):
    """The licence names of a Debian copyright file in the machine-readable
    format (its "License:" lines, each once), or ""."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    if not re.match(r"^Format:", text):
        return ""
    names = re.findall(r"^License:[ \t]*(\S[^\n]*?)[ \t]*$", text, re.M)
    return ", ".join(dict.fromkeys(names))


def dpkg_owner(path, *, run=_run, doc_root="/usr/share/doc", distribution=""):
    """The Debian/Ubuntu package that installed *path*, or None."""
    out = None
    for candidate in _path_variants(path):
        out = run(["dpkg-query", "-S", candidate])
        if out:
            break
    package = None
    for line in (out or "").splitlines():
        if line.startswith("diversion "):
            continue
        names, sep, _rest = line.partition(": ")
        if sep:
            package = names.split(",")[0].strip()
            break
    if not package:
        return None
    info = run(["dpkg-query", "-W", "-f",
                "${Package}\t${Version}\t${source:Package}\t${source:Version}\n",
                package])
    if not info:
        return None
    fields = info.splitlines()[0].split("\t")
    name, version = fields[0], fields[1]
    source = " ".join(f for f in fields[2:4] if f)
    copyright_file = os.path.join(doc_root, name, "copyright")
    files = [copyright_file] if os.path.isfile(copyright_file) else []
    return SystemPackage(name, version, files, dep5_licenses(copyright_file),
                         source, distribution)


def rpm_owner(path, *, run=_run, distribution=""):
    """The RPM package that installed *path*, or None."""
    out = None
    for candidate in _path_variants(path):
        out = run(["rpm", "-qf", "--qf",
                   "%{NAME}\t%{VERSION}-%{RELEASE}\t%{SOURCERPM}\t%{LICENSE}\n",
                   candidate])
        if out:
            break
    if not out:
        return None
    fields = out.splitlines()[0].split("\t")
    if len(fields) < 4:
        return None
    name, version, source, licence = fields[:4]
    listed = run(["rpm", "-qL", name]) or ""
    files = [p for p in listed.splitlines() if p and os.path.isfile(p)]
    return SystemPackage(name, version, files, licence, source, distribution)


def homebrew_owner(path):
    """The Homebrew formula (Cellar/<name>/<version>/) of *path*, or None."""
    real = os.path.realpath(path).replace(os.sep, "/")
    m = re.match(r"^(.*/Cellar/([^/]+)/([^/]+))/", real)
    if not m:
        return None
    folder = m.group(1)
    files = [os.path.join(folder, n) for n in sorted(os.listdir(folder))
             if os.path.isfile(os.path.join(folder, n))
             and re.match(r"^(LICEN[CS]E|COPYING|COPYRIGHT|NOTICE)", n, re.I)]
    return SystemPackage(m.group(2), m.group(3), files, "",
                         "Homebrew formula %s %s" % (m.group(2), m.group(3)),
                         "Homebrew")


def package_owner(path, *, system=None, run=_run, which=shutil.which,
                  os_release="/etc/os-release"):
    """The system package *path* comes from (Linux: dpkg, otherwise rpm;
    macOS: Homebrew), or None."""
    system = system or sys.platform
    if system.startswith("linux"):
        distribution = distribution_name(os_release)
        if which("dpkg-query"):
            found = dpkg_owner(path, run=run, distribution=distribution)
            if found:
                return found
        if which("rpm"):
            return rpm_owner(path, run=run, distribution=distribution)
        return None
    if system == "darwin":
        return homebrew_owner(path)
    return None


def _under(path, folder):
    if not folder:
        return False
    folder = os.path.normcase(os.path.realpath(folder))
    path = os.path.normcase(path)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _in_site_packages(path):
    parts = re.split(r"[\\/]", path.lower())
    return "site-packages" in parts or "dist-packages" in parts


def distributions_of(files, *, path=None):
    """The names of the installed distributions the *files* (paths) belong
    to, in the order met: what a package holds besides the distributions
    named for it (an optional import, say), so that their licences go with
    it, too."""
    owner = {}
    for dist in _index(path).values():
        for p in _installed_paths(dist):
            owner.setdefault(os.path.normcase(p), dist.metadata["Name"])
    found = []
    for f in files:
        if not f or not os.path.isabs(f):
            continue
        name = owner.get(os.path.normcase(os.path.realpath(f)))
        if name and name not in found:
            found.append(name)
    return found


def python_folders(system=None):
    """Folders whose libraries belong to Python itself: the standard library
    and its extension modules; on Windows and macOS (and for a Python of its
    own prefix) the whole installation."""
    system = system or sys.platform
    folders = [sysconfig.get_path("stdlib"),
               sysconfig.get_config_var("DESTSHARED")]
    prefix = os.path.realpath(sys.base_prefix)
    if system in ("win32", "darwin") or prefix not in ("/usr", "/usr/local", "/"):
        folders.append(prefix)
    return [f for f in folders if f]


def collect_binaries(binaries, target_dir, entries, *, programs=(),
                     python_dirs=None, owner=None, system=None):
    """Assign every library of *binaries* (PyInstaller's: (name in the
    package, source, type)) to a component, write the licences of system
    packages to ``<target_dir>/licenses/system/`` and README.txt anew.
    *entries*: those :func:`collect` returned (they get their libraries);
    *programs*: the program files (PyInstaller's bootloader with plotSPE),
    named with the PyInstaller entry. Returns all entries.

    The order: the Python distribution that installed the file; Python
    itself (*python_dirs*, default :func:`python_folders`, and its shared
    library); on Windows the Microsoft C++ runtime; on macOS the system's
    own libraries; then the system package (*owner*, default
    :func:`package_owner`). Raises :class:`LicenseMissing` for a library
    that none of them takes or a package without a licence file."""
    system = system or sys.platform
    owner = owner or (lambda p: package_owner(p, system=system))
    python_dirs = python_folders(system) if python_dirs is None else python_dirs
    root = os.path.join(target_dir, "licenses")
    os.makedirs(root, exist_ok=True)
    entries = list(entries)
    by_path = {}
    for entry in entries:
        for p in entry.paths:
            by_path.setdefault(os.path.normcase(p), entry)
    by_name = {normalize(e.name): e for e in entries}
    # a component listed as a whole folder ("gnuplot/") holds every file in
    # it - PyInstaller takes the programs and libraries of a bundled gnuplot
    # folder as binaries, too (A056)
    folders = tuple(lib for e in entries for lib in e.libraries
                    if lib.endswith("/"))
    groups, packages = {}, {}

    def group(name, licence, note):
        if name not in groups:
            groups[name] = Entry(name, "", licence, note=note)
            entries.append(groups[name])
        return groups[name]

    for dest, source, kind in binaries:
        if kind == "SYMLINK":
            continue
        rel = dest.replace("\\", "/")
        if rel.startswith(folders):
            continue
        real = os.path.normcase(os.path.realpath(source))
        base = os.path.basename(real)
        entry = by_path.get(real)
        if entry is None and not _in_site_packages(real) and (
                PYTHON_LIBRARY.match(base)
                or any(_under(real, d) for d in python_dirs)):
            entry = by_name.get("python")
            if entry is None:
                raise LicenseMissing(rel, "a library of Python, but the licence "
                                     "of Python (LICENSE.txt) was not found")
        if entry is None and system == "win32" and MSVC_RUNTIME.match(base):
            entry = group(MSVC_GROUP, "Microsoft Visual C++ Redistributable",
                          MSVC_NOTE)
        if entry is None and system == "darwin" and real.startswith(MACOS_SYSTEM):
            entry = group(MACOS_GROUP, "Apple", "part of macOS itself")
        if entry is None:
            package = owner(source)
            if package is None:
                raise LicenseMissing(rel, "from %s, which belongs to no Python "
                                     "distribution and no system package"
                                     % source)
            key = (package.name, package.version)
            entry = packages.get(key)
            if entry is None:
                if not package.files:
                    raise LicenseMissing(rel, "the package %s %s has no licence "
                                         "or copyright file" % key)
                folder = "system/" + _folder_name("%s-%s" % key)
                entry = Entry(package.name, package.version,
                              package.license or "see the copyright file",
                              folder, system=True)
                entry.package = ", ".join(p for p in (
                    package.distribution,
                    "source package " + package.source if package.source else "")
                    if p)
                for path in package.files:
                    entry.files.append(_copy(path, root, folder,
                                             os.path.basename(path)))
                packages[key] = entry
                entries.append(entry)
        if rel not in entry.libraries:
            entry.libraries.append(rel)
    if programs:
        holder = by_name.get("pyinstaller") or group(
            "plotSPE programs", "GPL-3.0-or-later (LICENSE)",
            "PyInstaller's bootloader with plotSPE")
        holder.libraries.extend(p for p in programs if p not in holder.libraries)
        holder.note = holder.note or ("its bootloader starts the programs "
                                      + ", ".join(programs))
    write_readme(os.path.join(root, README), entries)
    return entries


def as_datas(target_dir):
    """The files of ``<target_dir>/licenses/`` as PyInstaller data entries
    (name in the package, source, "DATA")."""
    root = os.path.join(target_dir, "licenses")
    found = []
    for folder, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(folder, name)
            found.append((os.path.join("licenses", os.path.relpath(path, root)),
                          path, "DATA"))
    return found


# --- checking a built program folder (A055) ------------------------------------

_MACHO = (b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe",
          b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")


def is_binary(path):
    """True for a program or library: ELF, Mach-O, or a Windows .exe/.dll/.pyd."""
    try:
        with open(path, "rb") as f:
            head = f.read(4)
    except OSError:
        return False
    if head == b"\x7fELF" or head in _MACHO:
        return True
    return head[:2] == b"MZ" and path.lower().endswith((".exe", ".dll", ".pyd"))


def listed_libraries(readme):
    """The libraries README.txt assigns to a component (its "Libraries:"
    lines)."""
    with open(readme, encoding="utf-8") as f:
        lines = f.read().splitlines()
    found, inside = [], False
    for line in lines:
        if line.startswith(LIBRARIES):
            inside = True
            found.append(line[len(LIBRARIES):].strip())
        elif inside and line.startswith(" " * len(LIBRARIES)) and line.strip():
            found.append(line.strip())
        else:
            inside = False
    return found


def check_bundle(dist_dir):
    """The binaries in the program folder *dist_dir* that licenses/README.txt
    assigns to no component (relative to the folder that holds licenses/;
    files outside it by their name) - [] when every one is assigned.
    Raises FileNotFoundError without licenses/README.txt."""
    readmes = []
    for folder, dirs, files in os.walk(dist_dir):
        dirs.sort()
        if os.path.basename(folder) == "licenses" and README in files:
            readmes.append(os.path.join(folder, README))
    if not readmes:
        raise FileNotFoundError("no licenses/%s in %s" % (README, dist_dir))
    readme = min(readmes, key=len)
    base = os.path.dirname(os.path.dirname(readme))
    listed = set(listed_libraries(readme))
    prefixes = tuple(name for name in listed if name.endswith("/"))
    real_dist = os.path.realpath(dist_dir)
    missing = []
    for folder, dirs, files in os.walk(dist_dir):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(folder, name)
            if os.path.islink(path) and _under(os.path.realpath(path), real_dist):
                continue                    # the file it points to is checked
            if not is_binary(path):
                continue
            rel = os.path.relpath(path, base).replace(os.sep, "/")
            if rel.startswith("../"):
                rel = name
            if rel not in listed and not rel.startswith(prefixes):
                missing.append(rel)
    return missing


def dead_links(dist_dir):
    """The symbolic links in the program folder *dist_dir* that point at
    nothing, as (path relative to *dist_dir*, target) - [] when there is none."""
    dead = []
    for folder, dirs, files in os.walk(dist_dir):
        dirs.sort()
        for name in sorted(dirs + files):
            path = os.path.join(folder, name)
            if os.path.islink(path) and not os.path.exists(path):
                dead.append((os.path.relpath(path, dist_dir).replace(os.sep, "/"),
                             os.readlink(path)))
    return sorted(dead)


#: the label of the lines that name a component's libraries in README.txt
LIBRARIES = "Libraries: "


def _labelled(label, values, width):
    return ["%s%s" % (label.ljust(width) if i == 0 else " " * width, value)
            for i, value in enumerate(values)]


def write_readme(path, entries):
    """The overview licenses/README.txt."""
    lines = [
        "Licences of the third-party software in this program package",
        "=" * 60,
        "",
        "plotSPE itself is licensed under GPL-3.0-or-later (file LICENSE);",
        "NOTICE names the third-party parts and where to get their sources.",
        "This folder holds the licence texts of everything else the package",
        "bundles, one folder per component. Whoever passes the package on",
        "passes LICENSE, NOTICE and this folder on unchanged.",
        "",
        "\"Libraries:\" names the libraries and programs of a component in the",
        "program folder (relative to the folder that holds this one).",
        "",
    ]
    system_head = False
    for entry in entries:
        if entry.system and not system_head:
            system_head = True
            lines += [
                "Libraries of the build system",
                "-" * 29,
                "The libraries below come unchanged from the packages of the system",
                "the package was built on; each names its package, version and",
                "distribution, and the source package its source code is built from",
                "(the distribution's source archive, see NOTICE). Each lies as a file",
                "of its own in the program folder and can be replaced.",
                "",
            ]
        title = ("%s %s" % (entry.name, entry.version)).strip()
        lines += [title, "-" * len(title),
                  "Licence: %s" % (entry.license or "(not named)")]
        if entry.package:
            lines.append("Package: %s %s (%s)" % (entry.name, entry.version,
                                                 entry.package))
        for i, name in enumerate(entry.files):
            lines.append("%s %s" % ("Files:  " if i == 0 else "        ", name))
        for i, name in enumerate(entry.kept):
            lines.append("%s %s" % ("In the program folder:" if i == 0
                                    else " " * 22, name))
        if entry.note:
            lines.append("Note:    " + entry.note)
        lines += _labelled(LIBRARIES, sorted(entry.libraries), len(LIBRARIES))
        lines.append("")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "--gnuplot" and len(args) <= 2:
        # the build scripts: is gnuplot bundled? (A056; the repo root by default)
        root = args[1] if len(args) == 2 else os.path.dirname(HERE)
        print(gnuplot_to_bundle(root)[1])
        return 0
    if len(args) == 2 and args[0] == "--check":
        # after a build: python packaging/collect_licenses.py --check dist/plotSPE
        missing = check_bundle(args[1])
        for rel in missing:
            print("NOT IN licenses/README.txt: " + rel, file=sys.stderr)
        if missing:
            print("%d binaries of the package have no licence assigned"
                  % len(missing), file=sys.stderr)
        dead = dead_links(args[1])
        for rel, target in dead:
            print("A LINK TO NOTHING: %s -> %s" % (rel, target), file=sys.stderr)
        if missing or dead:
            return 1
        print("licences: every binary in %s is assigned in licenses/README.txt,"
              " no link points at nothing" % args[1])
        return 0
    if len(args) < 2 or args[0].startswith("-"):
        # a look without building: python packaging/collect_licenses.py OUT NAME...
        print("usage: collect_licenses.py OUT_DIR DISTRIBUTION...\n"
              "       collect_licenses.py --check PROGRAM_FOLDER\n"
              "       collect_licenses.py --gnuplot [REPO_ROOT]", file=sys.stderr)
        return 2
    for e in collect(args[1:], args[0]):
        print("%-28s %-12s %s (%d files)" % (e.name, e.version, e.license,
                                            len(e.files)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
