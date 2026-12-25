"""PyInstaller entry point for plotSPE.

Launches the modern PySide6 GUI (the only GUI since the tkinter interface was
removed). When started with ``.spe``/``.sep`` arguments and a stored automation
method, ``plotSPE.main`` runs that batch action headlessly instead. A real
script file so PyInstaller has a concrete entry to analyse — ``-m`` module
launch does not work inside a frozen exe.
"""

import sys

import plotSPE

if __name__ == "__main__":
    sys.exit(plotSPE.main())
