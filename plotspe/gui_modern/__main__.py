"""``python -m plotspe.gui_modern`` -> launch the modern GUI.

Takes command-line files like files dropped onto the window: a ``.json``
configuration is applied first, then spectrum files (``.spe``/``.sep``, any
letter case — see ``plotspe.core.filetypes``) become rows. So
``python -m plotspe.gui_modern foo.Spe`` opens with foo loaded, and
``python -m plotspe.gui_modern vorlage.json foo.SPE`` applies the template
first."""

import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
