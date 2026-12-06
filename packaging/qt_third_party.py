"""Write packaging/licenses/qt-third-party.txt from Qt's own sources (A055).

Qt contains code of other projects (FreeType, HarfBuzz, libpng, PCRE2 …).
The Qt libraries in the PySide6 wheels carry no list of them; Qt names them
in the files ``qt_attribution.json`` of its source tree, beside the licence
files they point to. This script reads them from the official source
archives of the Qt modules the program packages bundle and writes, word for
word, every component with its copyright lines and the licence texts:

    python packaging/qt_third_party.py --download DIR     # fetch and write
    python packaging/qt_third_party.py --sources DIR      # already unpacked

The Qt version is the one PySide6 is pinned to in requirements.txt (Qt for
Python x.y.z carries Qt x.y.z). Run it again whenever that pin changes; a
test compares the version in the file with the pin.

The Linux wheels also ship ICU (libicu*.so.NN) beside the Qt libraries; its
licence comes from the ICU source archive of that version (``--icu``).

Standard library only.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tarfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TARGET = os.path.join(HERE, "licenses", "qt-third-party.txt")

#: the Qt modules whose libraries and plugins are in the program packages
#: (QtCore, QtGui, QtWidgets, QtNetwork, QtDBus, QtOpenGL and the platform
#: plugins are Qt Base; Qt SVG; the image formats TIFF, WebP, TGA, WBMP,
#: ICNS; Qt Wayland)
MODULES = ("qtbase", "qtsvg", "qtimageformats", "qtwayland")
QT_URL = ("https://download.qt.io/official_releases/qt/{major_minor}/{version}/"
          "submodules/{module}-everywhere-src-{version}.tar.xz")
ICU_URL = ("https://github.com/unicode-org/icu/releases/download/"
           "release-{dashed}/icu4c-{underscored}-src.tgz")

#: components of these modules that are not in the packages, with the reason
#: (they are named in the file's head)
LEFT_OUT = {
    "sqlite": "Qt SQL is not bundled",
    "android-native-style": "Android only",
    "android-gradle-wrapper": "Android build tool",
    "dejayvu": "WebAssembly only",
    "extra-cmake-modules": "build tool",
    "kwin": "build tool",
}
#: source folders whose components are not in the packages (Qt Test)
LEFT_OUT_PATHS = {
    "src/testlib/": "Qt Test is not bundled",
    "src/testinternal/": "Qt's own test tooling",
}


def pinned_version(requirements=None):
    """The PySide6 version pinned in requirements.txt (= the Qt version)."""
    path = requirements or os.path.join(REPO, "requirements.txt")
    with open(path, encoding="utf-8") as f:
        m = re.search(r"^PySide6==(\S+)", f.read(), re.M)
    if not m:
        raise ValueError("PySide6 is not pinned in %s" % path)
    return m.group(1)


def _list(value):
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


def components(module_dir, module):
    """(entry, folder of its qt_attribution.json relative to *module_dir*)
    for every component of the module that the packages contain, sorted by
    the folder; and the components left out as (id, reason)."""
    found, left_out = [], []
    for folder, dirs, files in os.walk(module_dir):
        dirs.sort()
        if "qt_attribution.json" not in files:
            continue
        rel = os.path.relpath(folder, module_dir).replace(os.sep, "/") + "/"
        with open(os.path.join(folder, "qt_attribution.json"), encoding="utf-8") as f:
            data = json.loads(f.read(), strict=False)
        for entry in data if isinstance(data, list) else [data]:
            parts = entry.get("QtParts") or ["libs"]
            reason = LEFT_OUT.get(entry.get("Id"))
            if reason is None and "libs" not in parts:
                reason = "not part of the libraries (%s)" % ", ".join(parts)
            for prefix, why in LEFT_OUT_PATHS.items():
                if reason is None and rel.startswith(prefix):
                    reason = why
            if reason:
                left_out.append((entry.get("Id") or entry.get("Name"), reason))
            else:
                found.append((entry, rel))
    found.sort(key=lambda pair: (pair[1], pair[0].get("Id") or ""))
    return found, left_out


def _licence_files(entry, module_dir, rel):
    folder = os.path.join(module_dir, *rel.strip("/").split("/")) if rel.strip("/") else module_dir
    names = _list(entry.get("LicenseFiles")) or _list(entry.get("LicenseFile"))
    paths = []
    for name in names:
        path = os.path.normpath(os.path.join(folder, *name.split("/")))
        if not os.path.isfile(path):
            raise FileNotFoundError("%s: licence file %s not found" % (entry.get("Id"), path))
        paths.append(path)
    return paths


def _read(path):
    with open(path, encoding="utf-8", errors="strict") as f:
        return f.read().rstrip("\n") + "\n"


def build_text(version, sources, *, archives=None, icu=None):
    """The text of qt-third-party.txt. *sources*: module -> unpacked source
    folder; *archives*: module -> (file name, sha256) for the head;
    *icu*: (version, LICENSE path, archive name, sha256) or None."""
    archives = archives or {}
    blocks, texts, left = [], {}, []
    for module in MODULES:
        if module not in sources:
            continue
        module_dir = sources[module]
        found, left_out = components(module_dir, module)
        left += [(module, i, r) for i, r in left_out]
        for entry, rel in found:
            keys = []
            for path in _licence_files(entry, module_dir, rel):
                key = "%s/%s" % (module, os.path.relpath(path, module_dir).replace(os.sep, "/"))
                texts.setdefault(key, _read(path))
                keys.append(key)
            lines = ["%s%s" % (entry.get("Name"), (" " + entry["Version"]) if entry.get("Version") else ""),
                     "  Qt module:  %s, %s" % (module, rel.rstrip("/"))]
            if entry.get("QtUsage"):
                lines.append("  Used:       " + " ".join(entry["QtUsage"].split()))
            if entry.get("Homepage"):
                lines.append("  Homepage:   " + entry["Homepage"])
            lines.append("  Licence:    %s (%s)" % (entry.get("License", ""), entry.get("LicenseId", "")))
            for i, key in enumerate(keys):
                lines.append(("  Text:       " if i == 0 else "              ") + "[%s] below" % key)
            for i, line in enumerate(_list(entry.get("Copyright"))):
                for j, part in enumerate(line.splitlines()):
                    lead = "  Copyright:  " if i == 0 and j == 0 else "              "
                    lines.append(lead + part.strip())
            if entry.get("CopyrightFile"):
                path = os.path.normpath(os.path.join(module_dir, *rel.strip("/").split("/"),
                                                     *entry["CopyrightFile"].split("/")))
                key = "%s/%s" % (module, os.path.relpath(path, module_dir).replace(os.sep, "/"))
                texts.setdefault(key, _read(path))
                lines.append("  Copyright:  [%s] below" % key)
            blocks.append("\n".join(lines))
    if icu:
        icu_version, icu_licence, icu_archive, icu_sha = icu
        key = "icu/LICENSE"
        texts[key] = _read(icu_licence)
        blocks.append("\n".join([
            "ICU (International Components for Unicode) %s" % icu_version,
            "  Shipped:    beside the Qt libraries of the Linux wheels (libicuuc, libicui18n,",
            "              libicudata); used by Qt Core",
            "  Homepage:   https://icu.unicode.org/",
            "  Licence:    Unicode, Inc. License Agreement - Data Files and Software, and the",
            "              third-party licences that follow it in the same file",
            "  Text:       [%s] below" % key]))

    head = [
        "Third-party components in Qt %s" % version,
        "=" * len("Third-party components in Qt %s" % version),
        "",
        "Qt contains code of other projects. The program packages of plotSPE carry",
        "the Qt libraries and plugins of Qt for Python (PySide6) %s; this file" % version,
        "lists the third-party components of the Qt modules in them (%s)," % ", ".join(MODULES),
        "with the copyright lines and the licence texts word for word as Qt's",
        "sources state them.",
        "",
        "Source: the files qt_attribution.json and the licence files they name in",
        "the official source archives of Qt %s:" % version,
    ]
    for module in MODULES:
        if module in archives:
            name, sha = archives[module]
            head.append("  %s (sha256 %s)" % (name, sha))
    major_minor = ".".join(version.split(".")[:2])
    head.append("  from https://download.qt.io/official_releases/qt/%s/%s/submodules/"
                % (major_minor, version))
    if icu:
        head += ["ICU: the file LICENSE of %s (sha256 %s)," % (icu[2], icu[3]),
                 "  from https://github.com/unicode-org/icu/releases"]
    head += ["", "Not listed, as the packages do not contain them:"]
    for module, ident, reason in left:
        head.append("  %s/%s: %s" % (module, ident, reason))
    head += ["", "Written by packaging/qt_third_party.py.", ""]

    out = head + ["Components", "----------", ""]
    out += [block + "\n" for block in blocks]
    out += ["Licence texts", "-------------", ""]
    for key in sorted(texts):
        out += ["[%s]" % key, "~" * (len(key) + 2), texts[key]]
    return "\n".join(out).rstrip("\n") + "\n"


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url, folder):
    target = os.path.join(folder, url.rsplit("/", 1)[1])
    if not os.path.isfile(target):
        print("downloading " + url)
        with urllib.request.urlopen(url) as response, open(target + ".part", "wb") as f:
            while True:
                chunk = response.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        os.replace(target + ".part", target)
    return target


def _unpack(archive, folder, wanted):
    """Unpack the members of *archive* for which wanted(name) is true."""
    with tarfile.open(archive) as tar:
        members = [m for m in tar.getmembers() if m.isfile() and wanted(m.name)]
        tar.extractall(folder, members=members, filter="data")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--download", metavar="DIR",
                        help="fetch the Qt source archives (and ICU) into DIR")
    parser.add_argument("--sources", metavar="DIR",
                        help="DIR holds <module>-everywhere-src-<version>/ (and icu/LICENSE)")
    parser.add_argument("--version", help="Qt version (default: the PySide6 pin)")
    parser.add_argument("--icu", help="ICU version of the Linux wheels, e.g. 73.2")
    parser.add_argument("--out", default=TARGET)
    args = parser.parse_args(argv)
    version = args.version or pinned_version()
    folder = args.download or args.sources
    if not folder:
        parser.error("--download DIR or --sources DIR")
    archives, sources = {}, {}
    for module in MODULES:
        name = "%s-everywhere-src-%s" % (module, version)
        if args.download:
            url = QT_URL.format(major_minor=".".join(version.split(".")[:2]),
                                version=version, module=module)
            archive = _download(url, folder)
            archives[module] = (os.path.basename(archive), _sha256(archive))
            _unpack(archive, folder, lambda n: (
                n.endswith("qt_attribution.json") or "/LICENSES/" in n
                or "/3rdparty/" in n or re.search(r"/(LICEN[CS]E|COPYING|README)[^/]*$", n)))
        sources[module] = os.path.join(folder, name)
    icu = None
    if args.icu:
        dashed, underscored = args.icu.replace(".", "-"), args.icu.replace(".", "_")
        licence = os.path.join(folder, "icu", "LICENSE")
        archive_name = "icu4c-%s-src.tgz" % underscored
        sha = ""
        if args.download:
            archive = _download(ICU_URL.format(dashed=dashed, underscored=underscored), folder)
            _unpack(archive, folder, lambda n: n == "icu/LICENSE")
            sha = _sha256(archive)
        elif os.path.isfile(os.path.join(folder, archive_name)):
            sha = _sha256(os.path.join(folder, archive_name))
        icu = (args.icu, licence, archive_name, sha)
    if not archives:
        for module in MODULES:
            archive = os.path.join(folder, "%s-everywhere-src-%s.tar.xz" % (module, version))
            if os.path.isfile(archive):
                archives[module] = (os.path.basename(archive), _sha256(archive))
    text = build_text(version, sources, archives=archives, icu=icu)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("written: %s (%d bytes)" % (args.out, len(text.encode("utf-8"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
