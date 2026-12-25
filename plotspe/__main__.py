"""``python -m plotspe`` -> the command line (:mod:`plotspe.cli`, A038).

The window: ``python -m plotspe.gui_modern``; the launcher with the
drag-and-drop automation: ``plotSPE.py``."""

import sys

from plotspe.cli import main

if __name__ == "__main__":
    sys.exit(main())
