"""Input-validation predicates shared by every frontend.

Pure boolean checks so both the tkinter GUI and the modern GUI colour input
fields consistently and correctly. gnuplot expects a '.' decimal separator, so a
locale decimal comma is intentionally rejected (float() already does this).
"""

import math

from plotspe.core.filetypes import is_spectrum


def is_float(s):
    """True if ``s`` parses as a real number (sign / decimal / exponent)."""
    try:
        float(s)
        return True
    except (ValueError, TypeError):
        return False


def is_blank(s):
    """True for None or whitespace-only input (an empty field = 'auto')."""
    return s is None or str(s).strip() == ""


def is_valid_range_bound(s):
    """Axis range bound (xrange/yrange): blank (=auto), any real number, or
    gnuplot's ``*`` autoscale marker (optionally with ``<`` limits, e.g.
    ``*<100``, ``0<*`` or both, ``0<*<100``). Sign, decimal point and
    exponent are allowed."""
    if is_blank(s) or is_float(s):
        return True
    t = str(s).strip()
    if t == "*":
        return True
    # gnuplot autoscale-with-limit forms: '*<b', 'a<*' and 'a<*<b' (A012)
    if "<" in t:
        parts = [p.strip() for p in t.split("<")]
        if len(parts) == 2 and "*" in parts and all(
                p == "*" or is_float(p) for p in parts):
            return True
        if (len(parts) == 3 and parts[1] == "*"
                and is_float(parts[0]) and is_float(parts[2])):
            return True
    return False


def is_valid_offset(s):
    """Plot offset (x/y offset per spectrum): blank (=none) or a real number.
    Unlike an axis bound, ``*`` is not meaningful here."""
    return is_blank(s) or is_float(s)


def is_valid_efficiency(s):
    """Detector efficiency is a divisor: any positive, FINITE real number
    (often > 1). ``inf``/``1e400`` are marked invalid because they are
    computed as 1 like every other unusable divisor (A012 punkt 21)."""
    return is_float(s) and float(s) > 0 and math.isfinite(float(s))


def is_valid_probability(s):
    """A value in [0, 1], e.g. fill transparency."""
    return is_float(s) and 0.0 <= float(s) <= 1.0


def is_valid_border_width(s):
    """Border line width: blank (=unset border) or a real number."""
    return is_blank(s) or is_float(s)


def is_loadable_spe_name(path):
    """True if the name looks like a spectrum file we can open. Format check only:
    encoding (latin-1 etc.) and existence are handled at load time, so a valid
    Maestro ``.Spe`` or a path still being typed is not wrongly flagged red."""
    return is_spectrum(path)
