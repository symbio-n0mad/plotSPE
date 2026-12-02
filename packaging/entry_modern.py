"""PyInstaller entry point for the modern plotSPE GUI.

Equivalent to ``python -m plotspe.gui_modern`` — a real script file so
PyInstaller has a concrete entry to analyse (``-m`` module launch does not work
inside a frozen exe)."""

import sys

from plotspe.gui_modern.app import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
