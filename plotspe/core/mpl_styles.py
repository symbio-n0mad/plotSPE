"""The looks of the matplotlib engine (A028): "gnuplot" or "modern".

GUI-free. The setting is ``mpl_style`` in the settings (config2[0]):

* ``""`` (default, also an old config without the key) — no style chosen
  yet: the plot looks as before A028 ("gnuplot");
* ``"gnuplot"`` — chosen: the look of the gnuplot plots, exactly as
  before A028 (byte-/pixel-identical files);
* ``"modern"`` — chosen: open axes, a subtle grid behind the data, a
  frameless legend, minor ticks, constrained layout, ROIs as faint bands.

The style only acts with the matplotlib engine (:func:`effective`; also where
matplotlib stands in for a missing gnuplot, A057); a PGF
file made while gnuplot is the engine keeps the gnuplot look. When the user
switches the engine to matplotlib in the GUI, a user who has not chosen a
style yet gets "modern" (:func:`after_engine_change`); a chosen style stays.

What the user sets explicitly in Plot settings (font size, line width,
legend box, size: :mod:`plotspe.core.plot_style`) wins over the style; the
style only fills in what is left at "default". Own spectrum colours, line
styles, ranges, log scales, the second axes, the ROI display and the
LaTeX/PGF settings act the same in both styles. A further style: one more
entry in :data:`LOOKS` and :data:`STYLES`.

Fonts (A052): "modern" also has its own typeface, so it differs from the
gnuplot look at first sight. Without LaTeX the first installed of
:data:`MODERN_FONTS` is used (matplotlib falls back down the list; DejaVu
Sans ships with matplotlib, so nothing can fail). With LaTeX (usetex) the
``lato`` package is put in front of the user's preamble when the TeX
installation has it, else Helvetica (``helvet``, part of every standard
TeX); a PGF file keeps the document's own fonts. A font family the user set
(other than "sans-serif") and their own preamble still win. The export uses
the same fonts as the window: what you see is what the file gets.
"""

from __future__ import annotations

GNUPLOT = "gnuplot"
MODERN = "modern"
#: the styles, in the order the GUI lists them
STYLES = (GNUPLOT, MODERN)
#: the setting's default: nothing chosen yet (= the gnuplot look)
UNCHOSEN = ""

#: Okabe-Ito — a palette that stays distinguishable with colour-vision
#: deficiencies; for spectra that come without a colour of their own
OKABE_ITO = ("#0072b2", "#e69f00", "#009e73", "#d55e00", "#cc79a7",
             "#56b4e9", "#f0e442", "#000000")

#: sans-serif fonts of the modern look, first installed one wins; the last
#: one ships with matplotlib
MODERN_FONTS = ("Lato", "Inter", "Source Sans 3", "Noto Sans", "DejaVu Sans")

#: what each style means for the backend (plotspe.core.mpl_backend). The
#: "gnuplot" values are exactly the constants the backend used before A028.
LOOKS = {
    GNUPLOT: {
        "rc": {},
        "line_width": 1.0,          # curves (plot_style line_width wins)
        "fill_alpha": 0.3,          # filled styles
        "roi_fill_alpha": 0.45,     # the ROI part of a filled style
        "roi_band_alpha": None,     # no ROI band
        "grid": {"linewidth": 0.5, "alpha": 0.6},
        "legend_frame": None,       # matplotlib's default: a box
        "open_axes": False,
        "minor_ticks": False,
        "layout": "tight",
        "palette": None,
    },
    MODERN: {
        # rcParams on top of the user's LaTeX/font settings; the per-axes
        # finish in the backend does the same explicitly (it also holds in
        # the interactive window, where the rc context has ended)
        "rc": {
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.axisbelow": True,
            "grid.color": "#b0b0b0",
            "xtick.direction": "out",
            "ytick.direction": "out",
            "xtick.minor.visible": True,
            "ytick.minor.visible": True,
            "legend.frameon": False,
            "font.sans-serif": list(MODERN_FONTS),
            "axes.prop_cycle": None,      # the palette, see rc_params()
        },
        "line_width": 1.25,
        "fill_alpha": 0.25,
        "roi_fill_alpha": 0.35,
        "roi_band_alpha": 0.12,
        "grid": {"linewidth": 0.6, "alpha": 0.5, "color": "#b0b0b0"},
        "legend_frame": False,
        "open_axes": True,
        "minor_ticks": True,
        "layout": "constrained",
        "palette": OKABE_ITO,
    },
}


def stored(settings) -> str:
    """The stored choice: ``"gnuplot"``, ``"modern"`` or ``""`` (none
    yet — also for a missing key or a value the program does not know)."""
    value = (settings or {}).get("mpl_style", UNCHOSEN)
    return value if value in STYLES else UNCHOSEN


def effective(settings) -> str:
    """The style a matplotlib plot of *settings* is drawn in: the stored one
    while matplotlib is the engine — also where it stands in for a missing
    gnuplot (A057, :func:`plotspe.core.plot_engine.effective`) —, else (and
    without a choice) "gnuplot"."""
    from plotspe.core import plot_engine
    if plot_engine.effective(settings) != plot_engine.MATPLOTLIB:
        return GNUPLOT
    return stored(settings) or GNUPLOT


def after_engine_change(stored_value, engine) -> str:
    """The stored style after the user switched the engine to *engine* in
    the GUI: a chosen style stays; without a choice, matplotlib brings
    "modern" (chosen default, 2026-11-24) and gnuplot leaves it unchosen."""
    if stored_value in STYLES:
        return stored_value
    return MODERN if engine == "matplotlib" else UNCHOSEN


def look(name) -> dict:
    """The definition of the style *name* (unknown: gnuplot)."""
    return LOOKS.get(name, LOOKS[GNUPLOT])


def rc_params(name) -> dict:
    """The rcParams of the style *name* (empty for gnuplot)."""
    rc = dict(look(name)["rc"])
    if "axes.prop_cycle" in rc:
        from cycler import cycler
        rc["axes.prop_cycle"] = cycler(color=list(look(name)["palette"]))
    return rc


_TEX_PACKAGES = {}


def _tex_has(package) -> bool:
    """Whether the TeX installation has ``package.sty`` (asked once)."""
    if package not in _TEX_PACKAGES:
        import shutil
        import subprocess
        found = False
        if shutil.which("kpsewhich"):
            try:
                out = subprocess.run(
                    ["kpsewhich", package + ".sty"], capture_output=True,
                    text=True, timeout=10).stdout
                found = bool(out.strip())
            except Exception:
                found = False
        _TEX_PACKAGES[package] = found
    return _TEX_PACKAGES[package]


def tex_font_preamble(name) -> str:
    """LaTeX lines that set the style's sans-serif font for usetex text
    (empty for gnuplot and where the TeX installation has neither package;
    then LaTeX's own sans font stays)."""
    if name != MODERN:
        return ""
    if _tex_has("lato"):
        return r"\usepackage[defaultsans]{lato}"
    if _tex_has("helvet"):
        return r"\usepackage[scaled=0.95]{helvet}"
    return ""


def fill_colors(series, name):
    """*series* with every colour set: a series' own colour stays; one
    without gets the style's palette colour of its position. The gnuplot
    style has no palette: the series come back unchanged (as before)."""
    palette = look(name)["palette"]
    if not palette:
        return series
    return [s if s.get("color") else dict(s, color=palette[i % len(palette)])
            for i, s in enumerate(series)]
