"""Turn the built folder dist/plotSPE/ into what is handed on (A050).

    python packaging/make_package.py version
    python packaging/make_package.py arch
    python packaging/make_package.py appdir  [--dist DIR] [--out DIR]
    python packaging/make_package.py zip     [--dist DIR] [--out FILE]
    python packaging/make_package.py tarball [--dist DIR] [--out FILE]

* ``version`` prints the version from plotspe/__init__.py (the one place
  it is kept), for the file names; ``arch`` the machine as AppImages
  name it (x86_64, aarch64 ...).
* ``appdir`` lays out an AppDir for appimagetool (Linux): the program
  folder under usr/lib/plotSPE, an ``AppRun`` that starts the window -
  or the command line with ``--cli`` as the first argument or when
  started through a link named plotspe-cli -, ``plotspe.desktop`` and the
  icon (assets/app_icon.svg as a 256 px PNG). Prints the name the AppImage
  gets: plotSPE-<version>-<arch>.AppImage.
* ``zip`` packs the folder as plotSPE-<version>-windows.zip (one folder
  plotSPE/ inside, so unpacking gives a portable program folder).
* ``tarball`` packs it as plotSPE-<version>-linux-<arch>.tar.gz - the
  fallback when no AppImage can be made.

Settings files a test run may have left in the program folder
(plotConfig*.json) are never packed. Standard library only, except the
icon, which PySide6 (needed to build anyway) draws.
"""
import argparse
import fnmatch
import os
import platform
import re
import shutil
import sys
import tarfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist", "plotSPE")
ICON_SVG = os.path.join(ROOT, "plotspe", "gui_modern", "assets", "app_icon.svg")
NAME = "plotSPE"
ICON_NAME = "plotspe"
ICON_SIZE = 256

#: files in the program folder that are not part of the program
NOT_PACKED = ("plotConfig*.json", "*.corrupt-*.json")

#: Linux names of the machine (uname -m) that AppImages use
_ARCH = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64",
         "aarch64": "aarch64", "i686": "i686", "i386": "i686",
         "armv7l": "armhf"}

DESKTOP = """[Desktop Entry]
Type=Application
Name=plotSPE
GenericName=Gamma spectrum plotter
GenericName[de]=Gammaspektren-Plotter
Comment=Plot and evaluate gamma spectra (Maestro/GammaVision .spe)
Comment[de]=Gammaspektren plotten und auswerten (Maestro/GammaVision .spe)
Exec=plotSPE %F
Icon=plotspe
Terminal=false
Categories=Science;Physics;
"""

#: the AppImage's entry: the window, or the command line with --cli (or
#: through a link named plotspe-cli); files and the working folder are
#: passed on unchanged
APPRUN = """#!/bin/sh
# plotSPE AppImage: starts the window plotSPE, or the command line
# plotspe-cli with --cli as the first argument (or through a link named
# plotspe-cli). The working folder stays the caller's.
HERE="$(dirname "$(readlink -f "$0")")"
APP="$HERE/usr/lib/plotSPE"
case "$(basename "${ARGV0:-$0}")" in
    plotspe-cli*) exec "$APP/plotspe-cli" "$@" ;;
esac
if [ "$1" = "--cli" ]; then
    shift
    exec "$APP/plotspe-cli" "$@"
fi
exec "$APP/plotSPE" "$@"
"""


def read_version(root=ROOT):
    """__version__ from plotspe/__init__.py, read as text (no import)."""
    path = os.path.join(root, "plotspe", "__init__.py")
    with open(path, encoding="utf-8") as f:
        match = re.search(r"^__version__\s*=\s*[\"']([^\"']+)[\"']",
                          f.read(), re.M)
    if not match:
        raise ValueError("no __version__ in %s" % path)
    return match.group(1)


def machine_arch(machine=None):
    """The architecture as AppImages name it (x86_64, aarch64 ...)."""
    machine = (machine or platform.machine()).lower()
    return _ARCH.get(machine, machine)


def appimage_name(version, arch):
    return "%s-%s-%s.AppImage" % (NAME, version, arch)


def zip_name(version):
    return "%s-%s-windows.zip" % (NAME, version)


def tarball_name(version, arch):
    return "%s-%s-linux-%s.tar.gz" % (NAME, version, arch)


def _packed(rel):
    return not any(fnmatch.fnmatch(os.path.basename(rel), pat)
                   for pat in NOT_PACKED)


def program_files(dist):
    """The files of the program folder (relative, "/"), sorted."""
    if not os.path.isdir(dist):
        raise FileNotFoundError("no program folder %s - build it first "
                                "(PyInstaller)" % dist)
    found = []
    for folder, dirs, files in os.walk(dist):
        dirs.sort()
        for name in sorted(files):
            rel = os.path.relpath(os.path.join(folder, name), dist)
            rel = rel.replace(os.sep, "/")
            if _packed(rel):
                found.append(rel)
    return found


def _require(dist, programs):
    """Stop early when the folder is not the built program."""
    missing = [p for p in programs
               if not os.path.isfile(os.path.join(dist, p))]
    if missing:
        raise FileNotFoundError("%s is missing in %s" % (", ".join(missing),
                                                          dist))


def _copy_program(dist, target):
    """Copy the program folder; hard links where possible (no second copy
    of some hundred MB on the same disk)."""
    for rel in program_files(dist):
        src = os.path.join(dist, *rel.split("/"))
        dst = os.path.join(target, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.islink(src):
            os.symlink(os.readlink(src), dst)
            continue
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)


def render_icon(svg, png, size=ICON_SIZE):
    """Draw the SVG icon as a square PNG (PySide6, no window)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    renderer = QSvgRenderer(svg)
    if not renderer.isValid():
        raise ValueError("cannot read the icon %s" % svg)
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    if not image.save(png, "PNG"):
        raise OSError("cannot write %s" % png)
    return png


def _write(path, text, mode=None):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    if mode is not None:
        os.chmod(path, mode)


def make_appdir(dist, appdir, icon_svg=ICON_SVG):
    """Lay out the AppDir for appimagetool; the folder must not exist."""
    if os.path.exists(appdir):
        raise FileExistsError("AppDir exists already: %s" % appdir)
    _require(dist, ("plotSPE", "plotspe-cli"))
    program = os.path.join(appdir, "usr", "lib", NAME)
    os.makedirs(program)
    _copy_program(dist, program)
    _write(os.path.join(appdir, "AppRun"), APPRUN, 0o755)
    _write(os.path.join(appdir, ICON_NAME + ".desktop"), DESKTOP)
    icon = os.path.join(appdir, ICON_NAME + ".png")
    render_icon(icon_svg, icon)
    os.symlink(ICON_NAME + ".png", os.path.join(appdir, ".DirIcon"))
    # the usual places too, for desktops that integrate the AppImage
    apps = os.path.join(appdir, "usr", "share", "applications")
    themed = os.path.join(appdir, "usr", "share", "icons", "hicolor",
                          "%dx%d" % (ICON_SIZE, ICON_SIZE), "apps")
    os.makedirs(apps)
    os.makedirs(themed)
    _write(os.path.join(apps, ICON_NAME + ".desktop"), DESKTOP)
    shutil.copy2(icon, os.path.join(themed, ICON_NAME + ".png"))
    return appdir


def make_zip(dist, out):
    """The program folder as a zip with one folder plotSPE/ inside."""
    _require(dist, ("plotSPE.exe", "plotspe-cli.exe"))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in program_files(dist):
            z.write(os.path.join(dist, *rel.split("/")), NAME + "/" + rel)
    return out


def make_tarball(dist, out):
    """The program folder as a tar.gz with one folder plotSPE/ inside
    (executable bits kept)."""
    _require(dist, ("plotSPE", "plotspe-cli"))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with tarfile.open(out, "w:gz") as t:
        for rel in program_files(dist):
            t.add(os.path.join(dist, *rel.split("/")), NAME + "/" + rel,
                  recursive=False)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Pack the built program folder dist/plotSPE/.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="print the version")
    sub.add_parser("arch", help="print the machine (x86_64, aarch64 ...)")
    for name, what in (("appdir", "the AppDir for appimagetool"),
                       ("zip", "the Windows zip"),
                       ("tarball", "the Linux tar.gz")):
        p = sub.add_parser(name, help="make " + what)
        p.add_argument("--dist", default=DIST,
                       help="the program folder (default: dist/plotSPE)")
        p.add_argument("--out", help="where it goes")
    args = parser.parse_args(argv)
    version = read_version()
    if args.command == "version":
        print(version)
        return 0
    if args.command == "arch":
        print(machine_arch())
        return 0
    out_dir = os.path.dirname(os.path.abspath(args.dist))
    try:
        if args.command == "appdir":
            appdir = args.out or os.path.join(ROOT, "build", "AppDir")
            if os.path.isdir(appdir):
                shutil.rmtree(appdir)
            make_appdir(args.dist, appdir)
            print(appimage_name(version, machine_arch()))
        elif args.command == "zip":
            out = args.out or os.path.join(out_dir, zip_name(version))
            print(make_zip(args.dist, out))
        else:
            out = args.out or os.path.join(
                out_dir, tarball_name(version, machine_arch()))
            print(make_tarball(args.dist, out))
    except (OSError, ValueError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
