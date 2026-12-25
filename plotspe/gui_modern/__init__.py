"""PySide6 frontend for plotSPE — the app's GUI, reusing ``plotspe.core``.

This package is the GUI for the .spe spectrum plotter. It never reimplements
parsing, spectrum math, exports or gnuplot-script generation; it only *drives*
the GUI-agnostic core (``plotspe.core.*``) from a plain state object. Config is
read and written via ``plotSPE.load_config`` / ``plotSPE.save_config`` (the same
``plotConfig.json`` the headless automation uses).

Public entry points::

    from plotspe.gui_modern import main            # launch the app (blocks)
    from plotspe.gui_modern.app import build_app    # build without exec (tests)

Importing this package does NOT import Qt (A038): the headless automation
and the command line (:mod:`plotspe.cli`) use ``state``, ``driver`` and
``config_bridge`` from here and must run without PySide6. ``main`` and
``build_app`` are loaded from :mod:`.app` on first use.
"""

__all__ = ["main", "build_app"]


def __getattr__(name):
    """``main``/``build_app`` (and a submodule such as ``app`` named as an
    attribute) on first use — so ``import plotspe.gui_modern`` stays
    Qt-free while ``from plotspe.gui_modern import main`` works as before."""
    import importlib
    if name in __all__:
        return getattr(importlib.import_module(".app", __name__), name)
    try:
        return importlib.import_module("." + name, __name__)
    except ModuleNotFoundError as exc:
        if exc.name != "%s.%s" % (__name__, name):
            raise
        raise AttributeError("module %r has no attribute %r"
                             % (__name__, name)) from None
