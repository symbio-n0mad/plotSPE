#!/usr/bin/env bash
# Build the modern plotSPE GUI into a standalone app (Linux/macOS).
# Usage: packaging/build.sh
set -euo pipefail
cd "$(dirname "$0")/.."          # repo root

python -m pip install --quiet --upgrade pyinstaller
python -m PyInstaller --clean --noconfirm packaging/plotspe.spec

echo
echo "Done. Output in dist/:"
ls -1 dist/ 2>/dev/null || true
echo
echo "Linux: dist/plotSPE   ·   macOS: dist/plotSPE.app"
echo "gnuplot must be on PATH at runtime (not bundled on Linux/macOS)."
