"""Units of the optional second x axis (A006) — GUI-free, pure Python.

The primary x axis stays what it is: energy in keV (from the spectrum's
calibration ``E(ch) = k0 + k1*ch + k2*ch**2``, keV as written in
``$ENER_FIT``/``$MCA_CAL``) or channels. The second x axis shows the SAME
positions in another unit:

* energy: eV, keV, MeV, GeV, J, fJ — linear in E,
* frequency: EHz — ``f = E/h`` (linear),
* wavenumber: cm⁻¹ — ``1/λ = E/(hc)`` (linear),
* wavelength: nm, pm, Å — ``λ = hc/E`` (falling, only for E > 0),
* channels (when x1 is energy) — through the calibration of the first
  plotted spectrum, the quadratic term inverted exactly.

When x1 is channels, the energy units come from the same calibration
(``E(ch)``) and all of the above follow from E.

Constants are the exact SI 2019 values. The tick marks are computed here,
not by the plotting engine: :func:`x2_tics` picks round values of the second
unit and returns where they sit on the x1 axis. Both engines draw these marks
on an axis that is an exact copy of x1 (gnuplot: ``set link x2`` / the same
log range; matplotlib: an identity ``secondary_xaxis``), so a label always
sits exactly on the x1 position it belongs to — linear or log x1, ranges
reaching E <= 0 included (no tick where a unit is undefined).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# --------------------------------------------------------------------------- #
# Constants (SI 2019, exact)
# --------------------------------------------------------------------------- #
H = 6.62607015e-34          # Planck constant [J s]
C = 299792458.0             # speed of light [m/s]
E_CHARGE = 1.602176634e-19  # elementary charge [C]

#: 1 keV in joule
KEV_IN_J = 1e3 * E_CHARGE
#: h*c in keV*nm (1.239841984... keV nm)
HC_KEV_NM = H * C / KEV_IN_J * 1e9

#: the value of the second axis meaning "no second axis unit"
OFF = "off"
#: the calibration-based unit on an energy plot
CHANNELS = "channels"


@dataclass(frozen=True)
class Unit:
    """One unit of the second x axis.

    ``kind`` is ``"linear"`` (``value = factor * E_keV``), ``"reciprocal"``
    (``value = factor / E_keV``, defined only for E > 0) or ``"channels"``
    (through a calibration, see :class:`X2Scale`). ``label`` is the gnuplot
    axis label (enhanced text), ``mpl_label`` the matplotlib one (mathtext /
    LaTeX); ``name`` is what the unit list shows."""

    key: str
    name: str
    label: str
    mpl_label: str
    kind: str
    factor: float = 1.0

    def from_kev(self, e_kev):
        """The value in this unit of the energy *e_kev* [keV]; None where
        the unit is undefined (wavelength at E <= 0)."""
        if self.kind == "linear":
            return self.factor * e_kev
        if self.kind == "reciprocal":
            return self.factor / e_kev if e_kev > 0 else None
        raise ValueError("unit %r needs a calibration" % self.key)

    def to_kev(self, value):
        """The energy [keV] of *value* in this unit; None where undefined."""
        if self.kind == "linear":
            return value / self.factor
        if self.kind == "reciprocal":
            return self.factor / value if value > 0 else None
        raise ValueError("unit %r needs a calibration" % self.key)

    @property
    def increasing(self):
        """Whether the unit grows with the energy (wavelength falls)."""
        return self.kind != "reciprocal"


def _energy(key, factor):
    return Unit(key, key, "Energy [%s]" % key, "Energy [%s]" % key,
                "linear", factor)


#: Every unit of the second x axis, in the order of the unit list.
UNITS = (
    Unit(CHANNELS, "Channels", "Channel", "Channel", "channels"),
    _energy("eV", 1e3),
    _energy("keV", 1.0),
    _energy("MeV", 1e-3),
    _energy("GeV", 1e-6),
    _energy("J", KEV_IN_J),
    _energy("fJ", KEV_IN_J * 1e15),
    Unit("EHz", "EHz (frequency)", "Frequency [EHz]", "Frequency [EHz]",
         "linear", KEV_IN_J / H / 1e18),
    Unit("cm-1", "cm⁻¹ (wavenumber)", "Wavenumber [cm^{-1}]",
         "Wavenumber [cm$^{-1}$]", "linear", KEV_IN_J / (H * C) / 100.0),
    Unit("nm", "nm (wavelength)", "Wavelength [nm]", "Wavelength [nm]",
         "reciprocal", HC_KEV_NM),
    Unit("pm", "pm (wavelength)", "Wavelength [pm]", "Wavelength [pm]",
         "reciprocal", HC_KEV_NM * 1e3),
    Unit("angstrom", "Å (wavelength)", "Wavelength [Å]", "Wavelength [Å]",
         "reciprocal", HC_KEV_NM * 10.0),
)

_BY_KEY = {u.key: u for u in UNITS}


def unit(key):
    """The :class:`Unit` with *key* (KeyError for an unknown one)."""
    return _BY_KEY[key]


def x2_unit_of(value):
    """The stored ``x2_unit`` setting as the program uses it: a known unit
    key (exact spelling, surrounding blanks ignored — ``"MeV"`` is not
    ``"meV"``) or :data:`OFF` for anything else (missing, unknown text, a
    number, yes/no)."""
    if isinstance(value, str) and value.strip() in _BY_KEY:
        return value.strip()
    return OFF


def units_for(channel_x1):
    """The unit keys offered for the second x axis: on an energy plot every
    unit (channels through the calibration); on a channel plot every unit
    but channels (the energies through the calibration)."""
    return [u.key for u in UNITS if not (channel_x1 and u.key == CHANNELS)]


def effective_unit(value, channel_x1):
    """The unit the second x axis really shows: :func:`x2_unit_of`, and
    :data:`OFF` for channels on a channel plot."""
    key = x2_unit_of(value)
    if key == CHANNELS and channel_x1:
        return OFF
    return key


def needs_calibration(key, channel_x1):
    """Whether *key* on this x1 axis goes through the energy calibration:
    channels on an energy plot, every unit on a channel plot."""
    return key != OFF and (channel_x1 or key == CHANNELS)


# --------------------------------------------------------------------------- #
# Calibration
# --------------------------------------------------------------------------- #
def channel_to_energy(koeff, ch):
    """``E(ch) = k0 + k1*ch + k2*ch**2`` [keV]."""
    k0, k1, k2 = koeff
    return k0 + k1 * ch + k2 * ch * ch


def energy_to_channel(koeff, e_kev):
    """The channel of the energy *e_kev* under the quadratic calibration
    *koeff* — the root next to the linear solution, in the cancellation-free
    form ``ch = 2(E-k0) / (k1 + sign(k1)·sqrt(k1² + 4·k2·(E-k0)))`` (exactly
    ``(E-k0)/k1`` for ``k2 = 0``). None where there is no such channel
    (below the vertex of the parabola, or ``k1 = k2 = 0``)."""
    k0, k1, k2 = koeff
    d = e_kev - k0
    if k2 == 0.0:
        return d / k1 if k1 != 0.0 else None
    disc = k1 * k1 + 4.0 * k2 * d
    if disc < 0.0:
        return None
    q = k1 + math.copysign(math.sqrt(disc), k1 if k1 != 0.0 else 1.0)
    if q == 0.0:
        return None
    return 2.0 * d / q


def is_real_calibration(koeff):
    """False for the identity "calibration" ``E = ch`` (no calibration in
    the file: channel = energy) and for one that cannot be inverted
    (``k1 = 0``)."""
    k0, k1, k2 = (float(k) for k in koeff)
    if k1 == 0.0:
        return False
    return not (k0 == 0.0 and k1 == 1.0 and k2 == 0.0)


# --------------------------------------------------------------------------- #
# The mapping x1 -> x2
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class X2Scale:
    """The mapping of one plot's x1 axis onto its second x axis.

    *key* the unit, *channel_x1* whether x1 is channels, *koeff* the float
    calibration ``(k0, k1, k2)`` of the first plotted spectrum (used when
    :func:`needs_calibration`), *channels* its number of channels (channels
    as the second unit are labelled only within 0 … channels−1; None = no
    such limit)."""

    key: str
    channel_x1: bool = False
    koeff: tuple = (0.0, 1.0, 0.0)
    channels: int = None

    @property
    def unit(self):
        return unit(self.key)

    def to_x2(self, x1):
        """The second-axis value at the x1 position *x1*, or None."""
        u = self.unit
        if self.channel_x1:
            return u.from_kev(channel_to_energy(self.koeff, x1))
        if u.kind == "channels":
            return energy_to_channel(self.koeff, x1)
        return u.from_kev(x1)

    def to_x1(self, value):
        """The x1 position of the second-axis value *value*, or None."""
        u = self.unit
        if not self.channel_x1 and u.kind == "channels":
            return channel_to_energy(self.koeff, value)
        e = u.to_kev(value)
        if e is None:
            return None
        if self.channel_x1:
            return energy_to_channel(self.koeff, e)
        return e

    def label(self, engine="gnuplot"):
        """The automatic axis label (gnuplot enhanced text or matplotlib)."""
        return self.unit.mpl_label if engine == "matplotlib" else self.unit.label


# --------------------------------------------------------------------------- #
# Ranges and tick marks
# --------------------------------------------------------------------------- #
def quantize_normal_tics(span, guide=20.0):
    """gnuplot's tick step for a linear axis spanning *span* (its
    ``quantize_normal_tics``): a 1-2-5 step giving about 5 to 10 ticks."""
    power = 10.0 ** math.floor(math.log10(span))
    xnorm = span / power
    posns = guide / xnorm
    if posns > 40:
        tics = 0.05
    elif posns > 20:
        tics = 0.1
    elif posns > 10:
        tics = 0.2
    elif posns > 4:
        tics = 0.5
    elif posns > 2:
        tics = 1.0
    elif posns > 0.5:
        tics = 2.0
    else:
        tics = math.ceil(xnorm)
    return tics * power


def _number(text):
    try:
        value = float(str(text).strip().replace(",", "."))
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _bound(text):
    """A range bound as gnuplot reads it: ``(value, lower, upper)`` —
    *value* the fixed number, or None for an autoscaled end (blank, ``*``,
    anything unreadable); *lower*/*upper* the limits of gnuplot's extended
    syntax for an autoscaled end (``0<*``: not below 0, ``*<1500``: not
    above 1500, ``0<*<2000``: both), else None."""
    if text is None:
        return None, None, None
    value = _number(text)
    if value is not None:
        return value, None, None
    parts = [p.strip() for p in str(text).split("<")]
    if "*" not in parts or len(parts) > 3:
        return None, None, None
    star = parts.index("*")
    lower = _number(parts[star - 1]) if star >= 1 else None
    upper = _number(parts[star + 1]) if star + 1 < len(parts) else None
    return None, lower, upper


def _clamp(value, lower, upper):
    if lower is not None and value < lower:
        value = lower
    if upper is not None and value > upper:
        value = upper
    return value


def axis_range(data_lo, data_hi, bound_lo, bound_hi, logx, xtics=True):
    """The x1 range gnuplot shows for data from *data_lo* to *data_hi* with
    the range bounds *bound_lo*/*bound_hi* (text, blank = autoscale), as
    ``(left, right)`` — None when there is no data to scale on.

    An autoscaled end is the data value, held within the limits of the
    extended syntax (``0<*``, ``*<1500``), then extended like gnuplot does —
    on a log axis to the next full decade, on a linear axis to the next
    multiple of gnuplot's tick step, but only while the x tics are on
    (*xtics*; gnuplot skips the extension without them) — and, on a linear
    axis, held within the limits again. On a log axis a bound <= 0 counts as 0.1 (gnuplot's
    own replacement). Checked against gnuplot 5.4.4 (``GPVAL_X_MIN/MAX``)."""
    lo, lo_min, lo_max = _bound(bound_lo)
    hi, hi_min, hi_max = _bound(bound_hi)
    if logx:
        if lo is not None and lo <= 0:
            lo = 0.1
        if hi is not None and hi <= 0:
            hi = 0.1
    if lo is not None and hi is not None:
        return lo, hi
    if data_lo is None or data_hi is None:
        return None
    dlo, dhi = min(data_lo, data_hi), max(data_lo, data_hi)
    if logx:
        if dhi <= 0:
            return None
        dlo = dlo if dlo > 0 else dhi
    if lo is None:
        dlo = _clamp(dlo, lo_min, lo_max)
    if hi is None:
        dhi = _clamp(dhi, hi_min, hi_max)
    if logx:
        # the decade extension is not held within the limits again
        # (measured: "*<2000" over data up to 2865 shows 10000)
        if lo is None:
            lo = 10.0 ** math.floor(math.log10(dlo))
        if hi is None:
            hi = 10.0 ** math.ceil(math.log10(dhi))
        return lo, hi
    left = lo if lo is not None else dlo
    right = hi if hi is not None else dhi
    span = abs(right - left)
    if span == 0 or not xtics:
        return left, right
    step = quantize_normal_tics(span)
    if lo is None:
        lo = _clamp(math.floor(dlo / step) * step, lo_min, lo_max)
    if hi is None:
        hi = _clamp(math.ceil(dhi / step) * step, hi_min, hi_max)
    return lo, hi


def format_tic(value):
    """The label of a tick value: up to 6 significant digits, no trailing
    zeros, a compact exponent (``1.5e6``, ``1e-16``)."""
    text = "%g" % float("%.12g" % value)
    if "e" in text:
        mant, exp = text.split("e")
        sign = "-" if exp.startswith("-") else ""
        text = "%se%s%s" % (mant, sign, exp.lstrip("+-").lstrip("0") or "0")
    return text


# priority tiers of the mantissas on a logarithmic or reciprocal axis: the
# roundest values first, finer ones only where there is room
_MANTISSA_TIERS = ((1.0,), (5.0,), (2.0,), (3.0, 4.0, 6.0, 8.0))
# least distance of two ticks, as a fraction of the axis length
_MIN_GAP = 1.0 / 8.0
_SAMPLES = 201
# fewer round 1/2/5… values than this in the window -> evenly spaced ticks
_FEW_TICS = 3
# at most this many evenly spaced values, and decades per pass (an f whose
# values reach the float limit must not loop for ever)
_MAX_STEPS = 1000
_MAX_DECADES = 40
#: the least distance of evenly spaced ticks where they stand in for the
#: decades (of the axis height)
_EVEN_GAP = 1.0 / 16.0


def x2_tics(scale, left, right, logx=False):
    """The tick marks of the second x axis on the x1 range *left*..*right*:
    a list of ``(x1_position, label)``, ordered by position.

    The labels are round values of the second unit, the positions where
    these values lie on x1 (:meth:`X2Scale.to_x1`). Linear units on a linear
    x1 axis get evenly spaced ticks (gnuplot's step rule on the x2 span);
    wavelengths and every unit on a log x1 axis get round 1/2/5… values per
    decade, at least 1/8 of the axis apart — and where that gives fewer than
    three (a narrow window), evenly spaced ticks again. No tick where the unit is
    undefined (wavelength at E <= 0, a channel below the vertex of the
    calibration), at a fraction of a channel or outside the range."""
    lo, hi = min(left, right), max(left, right)
    if not (math.isfinite(lo) and math.isfinite(hi)) or hi <= lo:
        return []
    if logx and lo <= 0:
        return []

    def t(x):  # position on the drawn axis, 0..1
        if logx:
            return (math.log10(x) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))
        return (x - lo) / (hi - lo)

    def x_at(frac):
        if logx:
            return 10.0 ** (math.log10(lo) + frac * (math.log10(hi) - math.log10(lo)))
        return lo + frac * (hi - lo)

    values = []
    for i in range(_SAMPLES):
        try:
            v = scale.to_x2(x_at(i / (_SAMPLES - 1)))
        except (ArithmeticError, ValueError):
            v = None
        if v is not None and math.isfinite(v):
            values.append(v)
    if not values:
        return []
    eps = 1e-9 * (hi - lo) if not logx else 0.0
    # channels are whole numbers: no tick at a fraction of a channel
    whole = scale.unit.kind == "channels"

    def place(v):
        if whole and scale.channels is not None and not 0 <= v <= scale.channels - 1:
            return None
        try:
            x = scale.to_x1(v)
        except (ArithmeticError, ValueError):
            return None
        if x is None or not math.isfinite(x):
            return None
        if logx and x <= 0:
            return None
        if x < lo - eps or x > hi + eps:
            return None
        return x

    return value_tics(values, place, t,
                      decades=logx or scale.unit.kind == "reciprocal",
                      whole=whole)


def value_tics(values, place, t, decades=False, whole=False):
    """The tick marks of an axis that shows another quantity than the
    axis it copies (the second x axis, A006; the second y axis as a
    conversion, A059): a list of ``(position, label)``, ordered by position.

    *values* are the quantity's values at positions sampled densely over
    the axis (only their range and sign count), *place* maps a value to
    its position on the copied axis (None: not on the axis, undefined
    there), *t* a position to its place on the drawn axis, 0..1.

    Without *decades*: evenly spaced round values (gnuplot's step rule on
    the span of the values). With *decades* (a log axis, a reciprocal
    unit): round 1/2/5… values per decade, at least 1/8 of the axis apart —
    and where that gives fewer than three (a narrow window), evenly spaced
    ticks again. *whole*: only whole numbers (channels)."""
    if not values:
        return []
    vmin, vmax = min(values), max(values)

    def evenly():
        # gnuplot's step rule on the span of the unit's values
        out = []
        if vmax <= vmin:
            return out
        step = quantize_normal_tics(vmax - vmin)
        if whole:
            step = max(1.0, round(step))
        k = math.ceil(vmin / step - 1e-9)
        top = vmax + 1e-9 * step
        if not math.isfinite(top):          # values up to the float limit
            top = vmax
        for _ in range(_MAX_STEPS):
            if not k * step <= top:
                break
            v = float("%.12g" % (k * step))
            x = place(v) if math.isfinite(v) else None
            if x is not None:
                out.append((x, format_tic(v)))
            k += 1
        return sorted(out)

    if not decades:
        return evenly()

    vpos = [v for v in values if v > 0 and math.isfinite(v)]
    if not vpos:
        return []
    # decades a float can hold (10.0 ** 309 overflows)
    dlo = max(math.floor(math.log10(min(vpos))) - 1, -323)
    dhi = min(math.ceil(math.log10(max(vpos))) + 1, 308)
    # values over very many decades (exp(y) on a log axis): every n-th
    # decade, powers of ten only — the axis holds about ten ticks anyway
    stride = max(1, math.ceil((dhi - dlo) / _MAX_DECADES))
    tiers = _MANTISSA_TIERS if stride == 1 else ((1.0,),)
    taken = []
    for tier in tiers:
        for d in range(dlo, dhi + 1, stride):
            for m in tier:
                v = float("%.12g" % (m * 10.0 ** d))
                if whole and v != round(v):
                    continue
                x = place(v)
                if x is None:
                    continue
                tx = t(x)
                if all(abs(tx - t(p)) >= _MIN_GAP for p, _ in taken):
                    taken.append((x, format_tic(v)))
    if len(taken) < _FEW_TICS:
        # a narrow window (a peak zoom: 640…700 keV holds no 1/2/3/4/5/6/8
        # pm value): the values are nearly linear there — the step rule,
        # counted only as far as its ticks keep apart (f crowding evenly
        # spaced values into one end gives many ticks, but one label)
        even = _spread(evenly(), t, _EVEN_GAP)
        if len(even) > len(taken):
            return even
    return sorted(taken)


def _spread(tics, t, gap):
    """*tics* with no two closer than *gap* on the drawn axis (*t*): of
    two too close the rounder value stays (fewer significant digits)."""
    def roundness(label):
        try:
            mant = ("%.11e" % abs(float(label))).split("e")[0]
        except ValueError:
            return 99
        return len(mant.replace(".", "").rstrip("0"))
    taken = []
    for x, label in sorted(tics, key=lambda xl: roundness(xl[1])):
        tx = t(x)
        if all(abs(tx - tp) >= gap - 1e-9 for tp, _, _ in taken):
            taken.append((tx, x, label))
    return sorted((x, label) for _, x, label in taken)
