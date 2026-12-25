"""PyInstaller entry point of the command line ``plotspe-cli`` (A049).

The same as the command ``plotspe`` of a pip installation
(``plotspe.cli:main``) — built with a console, beside the windowed
``plotSPE`` in the same folder: ``plotspe-cli --selftest`` checks the
packaged program, ``plotspe-cli plot a.spe -o bild`` and the other commands
work as documented. A real script file so PyInstaller has a concrete entry
to analyse.
"""

import sys

from plotspe.cli import main

if __name__ == "__main__":
    sys.exit(main())
