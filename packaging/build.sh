#!/usr/bin/env bash
# Build plotSPE (Linux/macOS): PyInstaller makes the folder dist/plotSPE/
# with the window plotSPE and the command line plotspe-cli; on Linux it then
# becomes one file dist/plotSPE-<version>-<arch>.AppImage, whose self-test
# runs at the end (A050). macOS stops at dist/plotSPE/ and dist/plotSPE.app.
#
# Usage: packaging/build.sh
#   APPIMAGETOOL=/path/to/appimagetool  use this appimagetool; otherwise it
#       is taken from PATH or downloaded once from its official release
#       into build/tools/.
# Without appimagetool (no download possible, or it fails) the folder is
# packed as dist/plotSPE-<version>-linux-<arch>.tar.gz instead.
# Exit code: 1 when the build fails, otherwise the self-test's (0 = green).
set -euo pipefail
cd "$(dirname "$0")/.."          # repo root

# Help > Documentation: the HTML handbook goes into the build when it is built
if python -c "import sphinx" 2>/dev/null; then
    python docs/handbuch/bauen.py || echo "NOTE: the handbook did not build - the program will say how to build it."
else
    echo "NOTE: Sphinx is not installed (requirements-docs.txt) - building without the HTML handbook."
fi

# gnuplot is optional and not bundled unless a gnuplot/ folder with the
# program bin/gnuplot is in the repo root (A056): the spec then takes it
# along. To bundle the installed one:
#     mkdir -p gnuplot/bin && cp "$(command -v gnuplot)" gnuplot/bin/
python packaging/collect_licenses.py --gnuplot

python -m pip install --quiet --upgrade pyinstaller
python -m PyInstaller --clean --noconfirm packaging/plotspe.spec
# every binary in the program folder has its licence in licenses/README.txt
python packaging/collect_licenses.py --check dist/plotSPE

if [ "$(uname -s)" != "Linux" ]; then
    echo
    echo "Done. Output in dist/plotSPE/:"
    ls -1 dist/plotSPE/ 2>/dev/null || true
    echo
    echo "Check it:  dist/plotSPE/plotspe-cli --selftest"
    python packaging/collect_licenses.py --gnuplot
    exit 0
fi

# --- Linux: one AppImage file ------------------------------------------------
ARCH="$(python packaging/make_package.py arch)"
TOOLS="build/tools"
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"

# FUSE mounts an AppImage; without it, it is unpacked into a temporary
# folder for each run instead (slower, same result)
if [ ! -e /dev/fuse ] || ! { command -v fusermount >/dev/null || command -v fusermount3 >/dev/null; }; then
    export APPIMAGE_EXTRACT_AND_RUN=1
    echo "NOTE: no FUSE here - AppImages are unpacked for each run (APPIMAGE_EXTRACT_AND_RUN)."
fi

find_appimagetool() {
    if [ -n "${APPIMAGETOOL:-}" ]; then
        echo "$APPIMAGETOOL"
    elif command -v appimagetool >/dev/null; then
        command -v appimagetool
    elif [ -x "$TOOLS/appimagetool-$ARCH.AppImage" ]; then
        echo "$TOOLS/appimagetool-$ARCH.AppImage"
    else
        mkdir -p "$TOOLS"
        echo "Downloading appimagetool: $TOOL_URL" >&2
        if command -v curl >/dev/null; then
            curl -fsSL -o "$TOOLS/appimagetool.part" "$TOOL_URL" || return 1
        elif command -v wget >/dev/null; then
            wget -q -O "$TOOLS/appimagetool.part" "$TOOL_URL" || return 1
        else
            echo "NOTE: neither curl nor wget to download appimagetool." >&2
            return 1
        fi
        chmod +x "$TOOLS/appimagetool.part"
        mv "$TOOLS/appimagetool.part" "$TOOLS/appimagetool-$ARCH.AppImage"
        echo "$TOOLS/appimagetool-$ARCH.AppImage"
    fi
}

PACKAGE=""
NAME=""
# a failed AppDir step (e.g. the icon) falls back to the tar.gz as well
# instead of ending the build without a package (A051)
if ! NAME="$(python packaging/make_package.py appdir --out build/AppDir)"; then
    NAME=""
    echo "NOTE: the AppDir could not be made (see above)."
elif TOOL="$(find_appimagetool)"; then
    rm -f "dist/$NAME"
    if ARCH="$ARCH" "$TOOL" --no-appstream build/AppDir "dist/$NAME"; then
        PACKAGE="dist/$NAME"
    else
        rm -f "dist/$NAME"          # no half-written AppImage left behind
        echo "NOTE: appimagetool failed (see above)."
    fi
else
    echo "NOTE: appimagetool could not be obtained (no download?)."
fi

if [ -n "$PACKAGE" ]; then
    RUN=("$PACKAGE")
else
    PACKAGE="$(python packaging/make_package.py tarball)"
    RUN=(dist/plotSPE/plotspe-cli)
    echo "NOTE: no AppImage - packed the program folder instead: $PACKAGE"
    echo "      Unpack it and start plotSPE/plotSPE (window) or plotSPE/plotspe-cli."
fi

echo
echo "Self-test of the package:  ${RUN[*]} --selftest"
set +e
"${RUN[@]}" --selftest
RESULT=$?
set -e

echo
echo "Done: $PACKAGE ($(du -h "$PACKAGE" | cut -f1))"
if [ -n "$NAME" ] && [ "$PACKAGE" = "dist/$NAME" ]; then
    echo "Start it:  $PACKAGE   (window; files may follow)"
    echo "           $PACKAGE --cli --help   (the command line plotspe-cli)"
fi
python packaging/collect_licenses.py --gnuplot
if [ $RESULT -ne 0 ]; then
    echo "The self-test found a problem (MISSING above) - the package is built, but check that first."
fi
exit $RESULT
