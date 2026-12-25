"""Window arithmetic for zooming the preview with the mouse wheel (A014).

GUI-free: the window converts the wheel event and the pointer position into
the numbers these functions take, and writes their result into the range
fields (``ModernWindow._write_xrange`` / the y-range max field), exactly like
the zoom keys.

Terms
    *window*  the visible axis interval ``(lo, hi)`` in the plot's axis unit
              (channels or keV) — or in channels for :func:`widen_to`.
    *frac*    the pointer's position across the plot area, 0 at the left
              border, 1 at the right border (pixels, so on a log x axis it
              is a fraction of the log interval).
    *factor*  new width / old width: < 1 zooms in, > 1 zooms out.
"""

from __future__ import annotations

import math

# QWheelEvent.angleDelta() of one notch of a classic mouse wheel (eighths of
# a degree: 15 degrees) — touchpads deliver fractions of it.
WHEEL_NOTCH = 120

# Width change per notch: back widens by this factor, forward narrows by its
# inverse (0.8) — so n notches forward and n back give the start window.
WHEEL_STEP = 1.25


def wheel_factor(delta, step=WHEEL_STEP, notch=WHEEL_NOTCH):
    """Zoom factor for a wheel *delta* (``angleDelta().y()``): positive =
    wheel forward = zoom in (factor < 1), negative = out, 0 = 1.0. Fine
    touchpad deltas count pro rata, and factors of consecutive deltas
    multiply to the factor of their sum."""
    return float(step) ** (-float(delta) / float(notch))


def value_at(lo, hi, frac, log=False):
    """The axis value at *frac* (0..1, clamped) of the window ``(lo, hi)`` —
    on a log axis (``0 < lo, hi``) interpolated in log space, as gnuplot
    places it. The point :func:`zoom_about` keeps in place."""
    lo, hi = float(lo), float(hi)
    frac = min(max(float(frac), 0.0), 1.0)
    if log and lo > 0 and hi > 0:
        a, b = math.log(lo), math.log(hi)
        return math.exp(a + frac * (b - a))
    return lo + frac * (hi - lo)


def zoom_about(lo, hi, frac, factor, log=False):
    """The zoom step itself — :func:`wheel_window` scales every window
    through it (A017) and adds only the spectrum bounds.

    Scale the window ``(lo, hi)`` by *factor* about the point at *frac* of
    it: that point stays at the same position on the axis (screen), the
    rest stretches or shrinks around it. With *log* (a log axis; needs
    ``0 < lo < hi``) the scaling happens on the log of the values, so the
    point under the pointer stays put there too — the window is scaled
    multiplicatively. Returns the new ``(lo, hi)``.

    A log window that is not positive falls back to the linear rule (the
    plot cannot be log there either)."""
    lo, hi = float(lo), float(hi)
    factor = float(factor)
    anchor = value_at(lo, hi, frac, log=log)
    if log and lo > 0 and hi > 0:
        a, b, c = math.log(lo), math.log(hi), math.log(anchor)
        return (math.exp(c + (a - c) * factor),
                math.exp(c + (b - c) * factor))
    return anchor + (lo - anchor) * factor, anchor + (hi - anchor) * factor


def shift_into(lo, hi, lowest, highest):
    """The window ``(lo, hi)`` shifted (width kept, at most the bounds' width)
    so that it lies within ``lowest .. highest`` — the clamping of the zoom
    keys, also used for zooming out at an edge."""
    lo, hi = float(lo), float(hi)
    lowest, highest = float(lowest), float(highest)
    width = min(hi - lo, highest - lowest)
    lo = min(max(lo, lowest), highest - width)
    return lo, lo + width


def wheel_window(lo, hi, frac, factor, bounds, log=False):
    """The window after one wheel event (A014): ``(lo, hi)`` scaled by
    *factor* about the point at *frac*, kept on the spectrum ``bounds =
    (lowest, highest)`` (axis units; with *log* both > 0, and the whole
    rule works on the log of the values).

    Zooming in keeps the point under the pointer EXACTLY in place — the
    window is not shifted. A new window that would reach
    beyond the spectrum gets narrower instead, so that it fits with the
    pointer at the same place: ``w' = min(f·w, (hi_b − a)/(1 − frac),
    (a − lo_b)/frac)``. That extra narrowing is limited to one more step of
    the same size (``w' >= f²·w``) — with the pointer right next to the end
    of the data the formula would otherwise jump to a tiny window in one
    notch; the window then still reaches a little beyond the data and fits
    after the next notch or two. Only when the point under the pointer lies
    outside the spectrum (the pointer over gnuplot's padding) is the
    window shifted onto the spectrum.

    Zooming out grows about the pointer and is then shifted onto the
    spectrum (at most its full width) — at an edge the point under the
    pointer moves, there is no other way."""
    lo, hi = float(lo), float(hi)
    factor = float(factor)
    frac = min(max(float(frac), 0.0), 1.0)
    b_lo, b_hi = (float(b) for b in bounds)
    use_log = bool(log) and min(lo, hi, b_lo, b_hi) > 0
    if use_log:
        fwd, back = math.log, math.exp
    else:
        def fwd(v):
            return v

        def back(v):
            return v
    if factor == 1.0:
        return lo, hi
    u_lo, u_hi, ub_lo, ub_hi = fwd(lo), fwd(hi), fwd(b_lo), fwd(b_hi)
    width = u_hi - u_lo
    ua = u_lo + frac * width
    if ub_hi <= ub_lo:          # no usable bounds: plain zoom
        return zoom_about(lo, hi, frac, factor, log=use_log)
    if factor < 1.0 and ub_lo <= ua <= ub_hi:
        new = factor * width
        cap = new
        if frac < 1.0:
            cap = min(cap, (ub_hi - ua) / (1.0 - frac))
        if frac > 0.0:
            cap = min(cap, (ua - ub_lo) / frac)
        new = max(cap, factor * factor * width)
        # the same zoom about the pointer, just a little further
        return zoom_about(lo, hi, frac, new / width if width else factor,
                          log=use_log)
    n_lo, n_hi = zoom_about(lo, hi, frac, factor, log=use_log)
    n_lo, n_hi = shift_into(fwd(n_lo), fwd(n_hi), ub_lo, ub_hi)
    return back(n_lo), back(n_hi)


def channel_texts(lo, hi, frac, log=False, tolerance=0.002, max_decimals=3):
    """Field texts of a channel window ``(lo, hi)`` written by the wheel:
    whole channels where that moves the point at *frac* by at most
    *tolerance* of the window (on a log axis: of its log width), else as
    few decimals as needed (A014: the picture is drawn from the
    rounded fields — on a narrow window, and on a log axis near channel 1,
    whole channels would put another value under the pointer)."""
    lo, hi = float(lo), float(hi)
    point = value_at(lo, hi, frac, log=log)
    for d in range(max_decimals + 1):
        r_lo, r_hi = round(lo, d), round(hi, d)
        if r_hi <= r_lo or (log and r_lo <= 0):
            continue
        if log and point > 0:
            moved = (math.log(point / r_lo) / math.log(r_hi / r_lo))
        else:
            moved = (point - r_lo) / (r_hi - r_lo)
        if abs(moved - min(max(float(frac), 0.0), 1.0)) <= tolerance:
            break
    if d == 0:
        return str(int(r_lo)), str(int(r_hi))

    def fmt(v):
        return ("%.*f" % (d, v)).rstrip("0").rstrip(".")
    return fmt(r_lo), fmt(r_hi)


def widen_to(lo, hi, min_width, anchor):
    """The window ``(lo, hi)`` widened to at least *min_width*, the *anchor*
    keeping its relative position in it (the zoom keys' minimum window,
    applied about the pointer instead of the centre). Wide enough windows
    come back unchanged."""
    lo, hi = float(lo), float(hi)
    width = hi - lo
    if width >= min_width:
        return lo, hi
    frac = (float(anchor) - lo) / width if width > 0 else 0.5
    frac = min(max(frac, 0.0), 1.0)
    lo = float(anchor) - frac * min_width
    return lo, lo + min_width


def scale_full_scale(current, factor, lowest, highest, floor=None):
    """The y full scale (yrange maximum) times *factor*, kept within
    ``lowest .. highest`` — the rule of the ↑↓ keys (Maestro's 32 .. 2**30),
    shared by them and Ctrl+wheel. *floor* is a set range minimum: a step
    in that would bring the maximum down to it or below stops instead —
    the axis must not turn upside down (A018); zooming out stays free."""
    new = min(max(float(current) * float(factor), float(lowest)),
              float(highest))
    if floor is not None and new <= floor and new < float(current):
        return float(current)
    return new
