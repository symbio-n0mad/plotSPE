"""Plot style settings added with A027 (Plot settings, tab "Graph"):
fonts, line width, legend on/off and its box, plot size.

GUI-free. Each setting has a default that means "as before A027" (blank or
``"default"``): with every default not one gnuplot command and not one
matplotlib parameter changes. Both engines read the same keys:

==================  =======================================  ==============
key                 meaning                                  engines
==================  =======================================  ==============
font_family         font of title, axis labels, tics, key    gnuplot only
                    (matplotlib: ``mpl_font_family``)
font_size           pt, title/axis labels/tics               both
legend_font_size    pt, legend (key)                         both
line_width          width of the spectrum curves             both
legend_show         legend on/off                            both
legend_box          "default" / "box" / "nobox"              both
plot_width,         size of the written plot file            both
plot_height         (blank = engine default)
plot_size_unit      "cm" or "in"                             both
==================  =======================================  ==============

PNG pixels = inches x :data:`PNG_DPI` (gnuplot's 800x600 default is 8x6 in
at 100 dpi, matplotlib's default figure dpi is 100 as well).
"""

from __future__ import annotations

#: the defaults — every one keeps the plot as it was before A027
STYLE_DEFAULTS = {
    "font_family": "",
    "font_size": "",
    "legend_font_size": "",
    "line_width": "",
    "legend_show": True,
    "legend_box": "default",
    "plot_width": "",
    "plot_height": "",
    "plot_size_unit": "cm",
}

LEGEND_BOX = ("default", "box", "nobox")
SIZE_UNITS = ("cm", "in")
PNG_DPI = 100
_CM_PER_IN = 2.54


def number(value):
    """A positive number from a field text (``","`` as decimal point
    allowed), else None — blank or nonsense means "engine default"."""
    try:
        x = float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    if x != x or x <= 0 or x == float("inf"):
        return None
    return x


def _get(settings, key):
    value = settings.get(key, STYLE_DEFAULTS[key])
    return STYLE_DEFAULTS[key] if value is None else value


def _num_text(x):
    return ("%g" % x)


def legend_box(settings):
    box = _get(settings, "legend_box")
    return box if box in LEGEND_BOX else "default"


def legend_shown(settings):
    return _get(settings, "legend_show") is not False


def size_inches(settings):
    """(width, height) in inches, or None when either is blank/invalid."""
    w = number(_get(settings, "plot_width"))
    h = number(_get(settings, "plot_height"))
    if w is None or h is None:
        return None
    if _get(settings, "plot_size_unit") != "in":
        w, h = w / _CM_PER_IN, h / _CM_PER_IN
    return w, h


def gnuplot_size(settings, terminal):
    """The ``size …`` of a gnuplot file terminal (``"png"`` or ``"pdf"``),
    or None for the terminal's own size."""
    inches = size_inches(settings)
    if inches is None:
        return None
    w, h = inches
    if terminal == "png":
        return "%d,%d" % (round(w * PNG_DPI), round(h * PNG_DPI))
    if _get(settings, "plot_size_unit") == "in":
        return "%sin,%sin" % (_num_text(round(w, 4)), _num_text(round(h, 4)))
    return "%scm,%scm" % (_num_text(round(w * _CM_PER_IN, 4)),
                          _num_text(round(h * _CM_PER_IN, 4)))


def _gp_font(family, size):
    from plotspe.core.gnuplot_script import gp_text
    text = (family or "") + ("," + _num_text(size) if size else "")
    return '"' + gp_text(text) + '"'


def gnuplot_commands(settings):
    """The gnuplot commands of the style settings — empty with every
    default. They follow the key/label/tics setup and come before the
    custom commands (those still win)."""
    out = []
    family = str(_get(settings, "font_family") or "").strip()
    size = number(_get(settings, "font_size"))
    if family or size:
        font = _gp_font(family, size)
        for what in ("title", "xlabel", "ylabel", "x2label", "y2label", "tics"):
            out.append("set %s font %s" % (what, font))
    key_size = number(_get(settings, "legend_font_size"))
    if family or key_size:
        out.append("set key font %s" % _gp_font(family, key_size or size))
    box = legend_box(settings)
    if box == "box":
        out.append("set key box")
    elif box == "nobox":
        out.append("set key nobox")
    if not legend_shown(settings):
        out.append("unset key")
    return out


#: undo every style command in a gnuplot that lives on (the interactive
#: window): fonts back to the terminal's, the key without box (gnuplot's
#: default). "unset key" needs none: the key placement command that every
#: plot sends switches the key on again.
STYLE_RESET_COMMANDS = (
    'set title font ""', 'set xlabel font ""', 'set ylabel font ""',
    'set x2label font ""', 'set y2label font ""', 'set tics font ""',
    'set key font ""', 'set key nobox',
)


def line_width(settings):
    """The curve width as a number, or None (engine default)."""
    return number(_get(settings, "line_width"))


def mpl_style(settings):
    """What the matplotlib backend needs (``spec["style"]``)."""
    return {
        "font_size": number(_get(settings, "font_size")),
        "legend_font_size": number(_get(settings, "legend_font_size")),
        "line_width": line_width(settings),
        "legend_show": legend_shown(settings),
        "legend_box": legend_box(settings),
        "size_in": size_inches(settings),
    }
