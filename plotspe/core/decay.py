"""Count rate and activity of one gamma line at any point in time — decay
correction of a measured peak area (A008; pure, GUI-free; standard library
plus ``nucdb.units``).

Physics
-------
A single nuclide (no decay chains) with half-life ``T`` decays with the
decay constant::

    lambda = ln 2 / T

A measurement starts at ``t0`` and runs for the real (clock) time ``t_r``;
the detector is live for ``t_l <= t_r`` of it. The peak's net area is
``N`` (ROI statistics or Gaussian fit). The count rate falls during the
measurement, ``R(t0 + t) = R(t0) * exp(-lambda*t)``. ASSUMPTION: the live
fraction ``t_l/t_r`` is constant during the measurement (the dead time does
not change while the source decays), so the counts registered are::

    N = (t_l/t_r) * integral_0^t_r R(t0) exp(-lambda t) dt
      = (t_l/t_r) * R(t0) * (1 - exp(-lambda t_r)) / lambda

and therefore the rate at the start of the measurement::

    R(t0) = (N / t_l) * F,     F = lambda t_r / (1 - exp(-lambda t_r))

``F >= 1`` is the *measurement factor* (decay during the measurement). At
any other time ``t`` — before, during or after the measurement::

    R(t) = R(t0) * exp(-lambda (t - t0))

the end of the measurement is ``t0 + t_r``. With the full-energy-peak
efficiency ``eps`` at the line energy and the emission probability
``p_gamma`` (per decay) the activity is::

    A(t) = R(t) / (eps * p_gamma)

Uncertainties — uncorrelated, first order. With ``x = lambda t_r`` and
``dt = t - t0``::

    d ln R(t) / d lambda = 1/lambda - t_r exp(-x) / (1 - exp(-x)) - dt
                         = (g(x) - lambda dt) / lambda,
    g(x) = 1 - x exp(-x) / (1 - exp(-x)) = 1 - x / (exp(x) - 1)

    sigma_lambda / lambda = sigma_T / T

    sigma_R^2 = (F exp(-lambda dt) / t_l)^2 sigma_N^2
                + (R(t) * (sigma_T/T) * (g(x) - lambda dt))^2

(for ``N != 0`` that is ``(sigma_R/R)^2 = (sigma_N/N)^2 + (d ln R/d lambda
* sigma_lambda)^2``; the absolute form also holds for ``N = 0``) and for
the activity additionally ``(sigma_eps/eps)^2 + (sigma_p/p)^2``. Live and
real time count as exact.

Numerics: ``F = x / (-expm1(-x))`` and ``g`` are evaluated so that they stay
exact for ``x -> 0`` (limits ``F -> 1``, i.e. ``R(t0) -> N/t_l``, and
``g -> x/2``) and finite for a very short-lived nuclide (``x >> 1``:
``F -> x``, ``g -> 1``). Nothing returns ``inf`` or ``nan``: a value that
cannot be represented (for instance the rate of a very short-lived nuclide
calculated back to long before the measurement) raises
:class:`DecayError` with a sentence saying why. Uncertainties are added
with ``math.hypot`` (no overflow from squaring; Python's ``**`` raises
``OverflowError`` instead of giving ``inf``), and every result is checked
with ``isfinite``. :func:`decay_correct` computes start, end and target
independently: whatever cannot be represented touches only its time.

Half-life units: ``s``, ``min``, ``h``, ``d`` and ``a``, converted to
seconds by ``nucdb.units`` (A025) — the year (``a``) is defined there only
(365.2422 d, the tropical year of NUBASE2020 and DDEP; NucDB specification
6a).

Times are the "naive" local time of the measuring computer, as Maestro
writes ``$DATE_MEA`` (``MM/DD/YYYY HH:MM:SS``, the START of the
measurement). There is no time zone logic: a timestamp and a target time
are compared as written (a daylight-saving change in between is not
corrected).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from nucdb import units as _units

from plotspe.i18n import Msg

#: The half-life units plotSPE offers, in the order a selector lists them.
UNITS = ("s", "min", "h", "d", "a")

#: Seconds per half-life unit — from ``nucdb.units`` (the one place that
#: defines the year).
UNIT_SECONDS = {u: _units.factor(u, "time") for u in UNITS}

# below this x = lambda*t_r, g(x) is evaluated from its Taylor series
_SERIES_X = 1e-4

#: Dead-time warning: the constant-live-fraction assumption is shaky when
#: the dead time exceeds this fraction of the real time ...
DEAD_FRACTION_WARN = 0.10
#: ... and the source decays noticeably during the measurement (x above this).
DECAY_X_WARN = 0.10

#: Largest exponent ``-lambda*(t - t0)`` a target time may need (the Excel
#: workbook uses the same limit): beyond it the rate is too large to be
#: shown — a target that far before the measurement gets no value.
MAX_EXPONENT = 700.0
#: Rates and activities below this are "decayed away" and shown as 0.
NEGLIGIBLE = 1e-300
#: Shortest half-life computed with (s): far below every known nuclide
#: (~1e-22 s), it keeps lambda and lambda*t_r finite (the workbook uses the
#: same limit).
MIN_HALF_LIFE = 1e-200


class DecayError(ValueError):
    """The input cannot give a decay-corrected value; ``str(exc)`` is a
    complete sentence for the user."""


@dataclass(frozen=True)
class Quantity:
    """A value with its 1-sigma uncertainty (``sigma`` None: not known)."""

    value: float
    sigma: float | None = None

    @property
    def relative(self):
        """``sigma / |value|`` or None."""
        if self.sigma is None or self.value == 0:
            return None
        return self.sigma / abs(self.value)


# --------------------------------------------------------------------------- #
# numbers
# --------------------------------------------------------------------------- #
#: the quantities the messages name (A041: the English phrase the callers
#: pass -> its catalogue text, so a message reads in the window's language)
_WHAT = {
    "the net area": "msg.core.decay.what_net_area",
    "the half-life": "msg.core.decay.what_half_life",
    "the time difference": "msg.core.decay.what_time_difference",
    "the live time": "msg.core.decay.what_live_time",
    "the real time": "msg.core.decay.what_real_time",
    "the efficiency": "msg.core.decay.what_efficiency",
    "the emission probability": "msg.core.decay.what_p_gamma",
}


def _what(what):
    key = _WHAT.get(what) if not isinstance(what, Msg) else None
    return Msg(key) if key else what


def _finite(value, what):
    what = _what(what)
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise DecayError(Msg("msg.core.decay.not_a_number", what=what)) from None
    if not math.isfinite(value):
        raise DecayError(Msg("msg.core.decay.not_finite", what=what))
    return value


def _optional_sigma(sigma, what):
    """A 1-sigma uncertainty: None stays None, else a number >= 0."""
    if sigma is None:
        return None
    what = _what(what)
    sigma = _finite(sigma, Msg("msg.core.decay.uncertainty_of", what=what))
    if sigma < 0:
        raise DecayError(Msg("msg.core.decay.sigma_negative", what=what))
    return sigma


def half_life_seconds(value, unit, sigma=None):
    """``(T, sigma_T)`` in seconds for a half-life given as *value* in
    *unit* (``s``, ``min``, ``h``, ``d``, ``a``); ``sigma`` (same unit) may be
    None. Raises :class:`DecayError` for an unknown unit or ``T <= 0``."""
    if unit not in UNIT_SECONDS:
        raise DecayError(Msg("msg.core.decay.unknown_unit", unit=unit))
    value = _finite(value, "the half-life")
    if value <= 0:
        raise DecayError(Msg("msg.core.decay.half_life_positive"))
    sigma = _optional_sigma(sigma, "the half-life")
    seconds = _units.to_base(value, unit, "time")
    if not math.isfinite(seconds):
        raise DecayError(Msg("msg.core.decay.half_life_too_large"))
    sigma_s = None if sigma is None else _units.to_base(sigma, unit, "time")
    if sigma_s is not None and not math.isfinite(sigma_s):
        raise DecayError(Msg("msg.core.decay.half_life_sigma_too_large"))
    return seconds, sigma_s


def decay_constant(half_life_s):
    """``lambda = ln 2 / T`` in 1/s; ``T`` in seconds, positive and at
    least :data:`MIN_HALF_LIFE`."""
    half_life_s = _finite(half_life_s, "the half-life")
    if half_life_s <= 0:
        raise DecayError(Msg("msg.core.decay.half_life_positive"))
    if half_life_s < MIN_HALF_LIFE:
        raise DecayError(Msg("msg.core.decay.half_life_too_short",
                             limit=MIN_HALF_LIFE))
    return math.log(2.0) / half_life_s


def measurement_factor(lam, real_time):
    """``F = lambda t_r / (1 - exp(-lambda t_r))`` — the factor by which
    the rate at the start exceeds the mean rate of the measurement
    (exactly 1 for ``lambda t_r = 0``)."""
    x = float(lam) * float(real_time)
    if x == 0.0:
        return 1.0
    if not math.isfinite(x):
        raise DecayError(Msg("msg.core.decay.lambda_t_too_large"))
    return x / -math.expm1(-x)


def _g(x):
    """``g(x) = 1 - x/(e^x - 1)`` (module docstring), stable for every
    ``x >= 0``: Taylor series ``x/2 - x^2/12 + x^4/720`` for small x,
    ``1 - x e^-x / (1 - e^-x)`` otherwise (no overflow for large x)."""
    if x < _SERIES_X:
        return x / 2.0 - x * x / 12.0 + x ** 4 / 720.0
    return 1.0 - x * math.exp(-x) / -math.expm1(-x)


def dln_rate_dlambda(lam, real_time, dt):
    """``d ln R(t) / d lambda`` for ``dt = t - t0`` seconds (module
    docstring) — exposed for tests and documentation."""
    lam = float(lam)
    if lam <= 0:
        raise DecayError(Msg("msg.core.decay.lambda_positive"))
    return (_g(lam * float(real_time)) - lam * float(dt)) / lam


def _check_times(live_time, real_time):
    live = _finite(live_time, "the live time")
    real = _finite(real_time, "the real time")
    if live <= 0:
        raise DecayError(Msg("msg.core.decay.live_positive", value=live))
    if real <= 0:
        raise DecayError(Msg("msg.core.decay.real_positive", value=real))
    return live, real


def rate_at(net, net_sigma, live_time, real_time, half_life_s,
            half_life_sigma_s=None, dt=0.0):
    """The count rate (1/s) of the line ``dt`` seconds after the START of
    the measurement (``dt`` negative: before it), corrected for the decay
    during the measurement, as a :class:`Quantity`. *net* may be zero or
    negative (the ROI net area is not clamped); ``net_sigma`` and
    ``half_life_sigma_s`` may be None (then the uncertainty is only what is
    known — both None gives ``sigma`` None)."""
    net = _finite(net, "the net area")
    net_sigma = _optional_sigma(net_sigma, "the net area")
    live, real = _check_times(live_time, real_time)
    lam = decay_constant(half_life_s)
    t_sigma = _optional_sigma(half_life_sigma_s, "the half-life")
    dt = _finite(dt, "the time difference")
    factor = measurement_factor(lam, real)
    if -lam * dt > MAX_EXPONENT:
        raise DecayError(Msg("msg.core.decay.target_too_early"))
    decay = math.exp(-lam * dt)
    scale = factor * decay / live
    rate = net / live * factor * decay       # the workbook's order (overflow alike)
    if not math.isfinite(rate):
        raise DecayError(Msg("msg.core.decay.rate_too_large"))
    if rate == 0.0:
        rate = 0.0                  # underflow: no "-0" for a negative net
    if net_sigma is None and t_sigma is None:
        return Quantity(rate, None)
    # hypot, not "** 2": squaring a large term raises OverflowError
    term_n = 0.0 if net_sigma is None else scale * net_sigma
    term_t = (0.0 if t_sigma is None else
              rate * (t_sigma / float(half_life_s)) * (_g(lam * real) - lam * dt))
    sigma = math.hypot(term_n, term_t)
    if not math.isfinite(sigma):
        raise DecayError(Msg("msg.core.decay.rate_sigma_too_large"))
    return Quantity(rate, sigma)


def activity(rate, efficiency, efficiency_sigma=None, p_gamma=None,
             p_gamma_sigma=None):
    """``A = R / (eps * p_gamma)`` in Bq as a :class:`Quantity`.

    *rate* is a :class:`Quantity` (from :func:`rate_at`); *efficiency* and
    *p_gamma* are fractions (``p_gamma`` per decay, 0.885 for 88.5 %).
    Raises :class:`DecayError` when ``eps <= 0``, ``p_gamma <= 0`` or the
    rate is negative. Whether the NET AREA is positive is the caller's
    check (:func:`decay_correct` does it once): a rate that decayed to 0
    long after the measurement gives 0 Bq, not an error."""
    if efficiency is None:
        raise DecayError(Msg("msg.core.decay.eff_not_known"))
    if p_gamma is None:
        raise DecayError(Msg("msg.core.decay.p_not_known"))
    eps = _finite(efficiency, "the efficiency")
    p = _finite(p_gamma, "the emission probability")
    if eps <= 0:
        raise DecayError(Msg("msg.core.decay.eff_positive"))
    if p <= 0:
        raise DecayError(Msg("msg.core.decay.p_positive"))
    if rate.value < 0:
        raise DecayError(Msg("msg.core.decay.rate_negative"))
    eps_sigma = _optional_sigma(efficiency_sigma, "the efficiency")
    p_sigma = _optional_sigma(p_gamma_sigma, "the emission probability")
    divisor = eps * p
    if divisor == 0.0 or not math.isfinite(divisor):
        raise DecayError(Msg("msg.core.decay.divisor_unusable", eps=eps, p=p))
    value = rate.value / divisor
    if not math.isfinite(value):
        raise DecayError(Msg("msg.core.decay.activity_too_large"))
    parts = [r for r in (rate.relative,
                         None if eps_sigma is None else eps_sigma / eps,
                         None if p_sigma is None else p_sigma / p)
             if r is not None]
    if not parts:
        return Quantity(value, None)
    sigma = abs(value) * math.hypot(*parts)
    if not math.isfinite(sigma):
        raise DecayError(Msg("msg.core.decay.activity_sigma_too_large"))
    return Quantity(value, sigma)


def dead_time_warning(live_time, real_time, lam):
    """A hint (text) when the constant-live-fraction assumption is doubtful:
    the dead time is large (> :data:`DEAD_FRACTION_WARN` of the real time)
    AND the source decays noticeably during the measurement
    (``lambda t_r`` > :data:`DECAY_X_WARN`) — else None."""
    try:
        live, real = _check_times(live_time, real_time)
    except DecayError:
        return None
    dead = 1.0 - live / real
    x = float(lam) * real
    if dead > DEAD_FRACTION_WARN and x > DECAY_X_WARN:
        return Msg("msg.core.decay.dead_time_warning",
                   dead="%.1f %%" % (100.0 * dead), x=x)
    return None


# --------------------------------------------------------------------------- #
# everything at once: start, end, target
# --------------------------------------------------------------------------- #
def _reason(exc):
    """The sentence for a value that could not be computed."""
    if isinstance(exc, DecayError):
        message = exc.args[0] if len(exc.args) == 1 else None
        return message if isinstance(message, Msg) else str(exc)
    return Msg("msg.core.decay.not_representable",
               why=(Msg("msg.core.decay.too_large")
                    if isinstance(exc, OverflowError) else type(exc).__name__))


def _without_sigma_if_needed(compute):
    """``(Quantity or None, note)``: ``compute(True)`` (with the
    uncertainties); when only the UNCERTAINTY cannot be represented, the
    value without it (``compute(False)``) and a note saying so — the value
    itself is as good as ever and the workbook shows it too. Nothing
    escapes but the reason."""
    try:
        return compute(True), None
    except (DecayError, ArithmeticError) as e:
        first = _reason(e)
    try:
        value = compute(False)
    except (DecayError, ArithmeticError) as e:
        return None, _reason(e)
    return Quantity(value.value, None), first


@dataclass(frozen=True)
class DecayResult:
    """What :func:`decay_correct` computes. Rates in 1/s, activities in Bq.
    The three times are independent: ``notes`` holds per time (start, end,
    target) why its value is missing or what it means (None: nothing to
    say) — a target rate is None when it cannot be represented (too far
    before the measurement), a rate/activity that decayed away is 0.
    ``activity_note`` says why there is no activity at all (efficiency or
    emission probability unknown, net area not positive)."""

    lam: float
    factor: float
    rate_start: Quantity
    rate_end: Quantity
    rate_target: Quantity | None
    activity_start: Quantity | None
    activity_end: Quantity | None
    activity_target: Quantity | None
    activity_note: str | None
    warning: str | None
    notes: tuple = (None, None, None)


def decay_correct(net, net_sigma, live_time, real_time, half_life_s,
                  half_life_sigma_s=None, target_offset_s=0.0,
                  efficiency=None, efficiency_sigma=None, p_gamma=None,
                  p_gamma_sigma=None):
    """Rates at the start, the end (``t0 + t_r``) and the target time
    (``target_offset_s`` seconds after the start) and — with a known
    efficiency and emission probability — the activities at the same three
    times. Invalid times or half-life raise :class:`DecayError`; a missing
    or unusable efficiency/emission probability or a net area <= 0 only
    leaves the activities None (``activity_note``). Each time is computed
    on its own: a target that cannot be represented, or a rate that
    decayed away, touches only that time (``notes``)."""
    # the INPUT is checked once (an unusable one is an error for all) ...
    live, real = _check_times(live_time, real_time)
    lam = decay_constant(half_life_s)
    measurement_factor(lam, real)
    net_value = _finite(net, "the net area")
    _optional_sigma(net_sigma, "the net area")
    _optional_sigma(half_life_sigma_s, "the half-life")
    target_offset_s = _finite(target_offset_s, "the time difference")
    # ... then each time on its own: what cannot be represented (an
    # overflow of any kind) touches only its time
    rates, notes = [], [None, None, None]
    for i, dt in enumerate((0.0, real, target_offset_s)):
        r, notes[i] = _without_sigma_if_needed(
            lambda s: rate_at(net, net_sigma if s else None, live, real,
                              half_life_s, half_life_sigma_s if s else None, dt))
        rates.append(r)
    acts, note = [None, None, None], None
    if efficiency is None:
        note = Msg("msg.core.decay.eff_unknown_rates")
    elif p_gamma is None:
        note = Msg("msg.core.decay.p_unknown_rates")
    elif not net_value > 0:
        note = Msg("msg.core.decay.net_not_positive")
    else:
        try:                                 # unusable efficiency / p_gamma: all
            activity(Quantity(0.0), efficiency, efficiency_sigma, p_gamma,
                     p_gamma_sigma)
        except DecayError as e:
            note = _reason(e)
        else:
            for i, r in enumerate(rates):
                if r is None:
                    continue
                a, why = _without_sigma_if_needed(
                    lambda s: activity(r if s else Quantity(r.value), efficiency,
                                       efficiency_sigma if s else None, p_gamma,
                                       p_gamma_sigma if s else None))
                if a is None:
                    notes[i] = why
                    continue
                if why:
                    notes[i] = why
                if abs(a.value) < NEGLIGIBLE:
                    a = Quantity(0.0, a.sigma)
                    notes[i] = Msg("msg.core.decay.decayed_away_bq",
                                   limit=NEGLIGIBLE)
                acts[i] = a
    # a rate below NEGLIGIBLE is shown as 0 — only now, the activity above
    # was computed from its true value (a tiny rate over a tiny eps*p)
    for i, r in enumerate(rates):
        if r is not None and abs(r.value) < NEGLIGIBLE and net_value != 0.0:
            rates[i] = Quantity(0.0, r.sigma)
            if notes[i] is None:
                notes[i] = Msg("msg.core.decay.decayed_away", limit=NEGLIGIBLE)
    return DecayResult(
        lam=lam, factor=measurement_factor(lam, real),
        rate_start=rates[0], rate_end=rates[1], rate_target=rates[2],
        activity_start=acts[0], activity_end=acts[1], activity_target=acts[2],
        activity_note=note, warning=dead_time_warning(live, real, lam),
        notes=tuple(notes))


# --------------------------------------------------------------------------- #
# timestamps
# --------------------------------------------------------------------------- #
_DATE_MEA_FORMATS = ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y")
_ISO_FORMATS = ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M")


def parse_date_mea(text):
    """Maestro's ``$DATE_MEA`` value (``MM/DD/YYYY HH:MM:SS``, also without
    seconds or without a time — midnight —, the formats the Excel export
    reads too) as a naive :class:`datetime`. Raises :class:`DecayError` for
    anything else (blank — e.g. a ``.chn`` with an unreadable date —, a
    date that does not exist, garbage)."""
    if not isinstance(text, str) or not text.strip():
        raise DecayError(Msg("msg.core.decay.no_date_mea"))
    for fmt in _DATE_MEA_FORMATS:
        try:
            return datetime.strptime(text.strip(), fmt)
        except ValueError:
            continue
    raise DecayError(Msg("msg.core.decay.date_mea_unreadable",
                         text=text.strip()))


def parse_timestamp(text):
    """A stored timestamp (ISO ``YYYY-MM-DDTHH:MM:SS``, also with a blank
    instead of ``T`` and without seconds) as a naive datetime; raises
    :class:`DecayError` otherwise."""
    if isinstance(text, str):
        for fmt in _ISO_FORMATS:
            try:
                return datetime.strptime(text.strip(), fmt)
            except ValueError:
                continue
    raise DecayError(Msg("msg.core.decay.not_a_timestamp", text=text))


def format_timestamp(when):
    """The stored form of a timestamp: ISO, whole seconds."""
    return when.replace(microsecond=0).isoformat(timespec="seconds")


def start_from_stamp(stamp, real_time, stamp_is_end=False):
    """The start of the measurement for a timestamp that is the start
    (default) or the END of the measurement (``stamp - t_r``); a real time
    that leaves the calendar raises :class:`DecayError`."""
    if not stamp_is_end:
        return stamp
    shifted = add_seconds(stamp, -float(real_time))
    if shifted is None:
        raise DecayError(Msg("msg.core.decay.start_outside"))
    return shifted


def add_seconds(when, seconds):
    """``when + seconds`` or None when that leaves the calendar (years
    1..9999) or the seconds are not a usable number."""
    try:
        return when + timedelta(seconds=float(seconds))
    except (OverflowError, ValueError, TypeError):
        return None


def seconds_between(start, when):
    """``when - start`` in seconds (naive datetimes, no time zones)."""
    return (when - start).total_seconds()


@dataclass(frozen=True)
class MeasurementTimes:
    """Start, live and real time of one spectrum. ``start`` None means no
    usable timestamp (neither the user's nor ``$DATE_MEA``); ``source`` is
    "user" or "metadata" (or None); ``problem`` says why there is none."""

    start: datetime | None
    live_time: float
    real_time: float
    source: str | None
    problem: str | None = None

    @property
    def end(self):
        if self.start is None:
            return None
        return add_seconds(self.start, self.real_time)


def _header_value(spe, key):
    lines = spe[10] if len(spe) > 10 and spe[10] else []
    tag = "$%s:" % key
    for i, line in enumerate(lines):
        if line.strip() == tag:
            return lines[i + 1].strip() if i + 1 < len(lines) else ""
    return None


def spectrum_times(spe, stamp=None, stamp_is_end=False):
    """:class:`MeasurementTimes` of a ``plotspe.core.spe.parse_file``
    result: live/real time from ``$MEAS_TIM``; the start from *stamp* (the
    user's entry, a datetime that is the start or — ``stamp_is_end`` — the
    end of the measurement) or else from ``$DATE_MEA``. Raises
    :class:`DecayError` when ``$MEAS_TIM`` is missing or not two numbers."""
    try:
        live_text, real_text = (spe[2] or "").split()[:2]
        live, real = float(live_text), float(real_text)
    except (TypeError, ValueError, IndexError):
        raise DecayError(Msg("msg.core.decay.no_meas_tim")) from None
    if stamp is not None:
        try:
            start = start_from_stamp(stamp, real, stamp_is_end)
        except DecayError as e:
            return MeasurementTimes(None, live, real, None, _reason(e))
        return MeasurementTimes(start, live, real, "user")
    try:
        start = parse_date_mea(_header_value(spe, "DATE_MEA"))
    except DecayError as e:
        return MeasurementTimes(None, live, real, None, _reason(e))
    return MeasurementTimes(start, live, real, "metadata")


# --------------------------------------------------------------------------- #
# the line a peak is assigned to, and how it is stored
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class LineData:
    """The nuclide data a decay correction needs: name, half-life (value in
    *unit*, optional sigma), the line energy (keV; None for a custom
    nuclide without one) and its emission probability in percent (optional
    sigma; None = unknown, no activity). ``library`` tells a line of the
    nuclide library from a custom ("manual") entry."""

    name: str
    half_life: float
    unit: str
    half_life_sigma: float | None
    energy_kev: float | None
    p_gamma_pct: float | None
    p_gamma_sigma_pct: float | None
    library: bool = True

    def half_life_s(self):
        """``(T, sigma_T)`` in seconds."""
        return half_life_seconds(self.half_life, self.unit, self.half_life_sigma)

    @property
    def p_gamma(self):
        return None if self.p_gamma_pct is None else self.p_gamma_pct / 100.0

    @property
    def p_gamma_sigma(self):
        return (None if self.p_gamma_sigma_pct is None
                else self.p_gamma_sigma_pct / 100.0)


def area_key(lo, hi, peak=None):
    """The key a nuclide assignment is stored under within one spectrum:
    the peak region ``"lo-hi"`` in channels (an ROI, or the window of a
    peak fit), and ``"lo-hi#k"`` for the k-th peak (1-based) of a fit with
    several peaks in one window."""
    key = "%d-%d" % (int(lo), int(hi))
    return key if peak is None else "%s#%d" % (key, int(peak))


def is_area_key(key):
    """True for a key :func:`area_key` makes."""
    return isinstance(key, str) and _AREA_KEY.fullmatch(key) is not None


_AREA_KEY = re.compile(r"[0-9]+-[0-9]+(#[1-9][0-9]*)?")


def _positive(value):
    """A finite positive number, else None (yes/no is no number)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) and value > 0 else None


def _sigma_value(value):
    """A finite number >= 0, else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) and value >= 0 else None


def clean_assignment(value):
    """A stored nuclide assignment made safe (config file, template,
    session); None when it is unusable. Two shapes:

    * library line: ``{"nuclide": "Tc-99m", "energy_kev": 140.511}``;
    * custom: ``{"custom": true, "name": .., "half_life": >0, "unit": s|min|
      h|d|a, "half_life_sigma": >=0|null, "p_gamma_pct": (0, 100]|null,
      "p_gamma_sigma_pct": >=0|null, "energy_kev": >0|null}``.

    Both may carry an efficiency the user entered for the line
    (``"efficiency"`` > 0, ``"efficiency_sigma"`` >= 0). Unusable optional
    fields become null / are dropped; a missing or unusable required field
    drops the whole assignment."""
    if not isinstance(value, dict):
        return None
    if value.get("custom") is True:
        half_life = _positive(value.get("half_life"))
        unit = value.get("unit")
        if half_life is None or unit not in UNIT_SECONDS:
            return None
        name = value.get("name")
        p = _positive(value.get("p_gamma_pct"))
        out = {"custom": True,
               "name": name.strip() if isinstance(name, str) and name.strip()
               else "Custom",
               "half_life": half_life, "unit": unit,
               "half_life_sigma": _sigma_value(value.get("half_life_sigma")),
               "p_gamma_pct": p if p is not None and p <= 100.0 else None,
               "p_gamma_sigma_pct": _sigma_value(value.get("p_gamma_sigma_pct")),
               "energy_kev": _positive(value.get("energy_kev"))}
    else:
        name = value.get("nuclide")
        energy = _positive(value.get("energy_kev"))
        if not (isinstance(name, str) and name.strip()) or energy is None:
            return None
        out = {"nuclide": name.strip(), "energy_kev": energy}
    eff = _positive(value.get("efficiency"))
    if eff is not None:
        out["efficiency"] = eff
        sigma = _sigma_value(value.get("efficiency_sigma"))
        if sigma is not None:
            out["efficiency_sigma"] = sigma
    return out


def custom_assignment(line):
    """The stored form of a custom :class:`LineData`."""
    return clean_assignment({
        "custom": True, "name": line.name, "half_life": line.half_life,
        "unit": line.unit, "half_life_sigma": line.half_life_sigma,
        "p_gamma_pct": line.p_gamma_pct,
        "p_gamma_sigma_pct": line.p_gamma_sigma_pct,
        "energy_kev": line.energy_kev})


def custom_line(entry):
    """The :class:`LineData` of a cleaned custom assignment."""
    return LineData(entry["name"], entry["half_life"], entry["unit"],
                    entry["half_life_sigma"], entry["energy_kev"],
                    entry["p_gamma_pct"], entry["p_gamma_sigma_pct"],
                    library=False)


def clean_measurement_time(value):
    """A stored per-spectrum timestamp made safe: ``{"stamp": ISO|null,
    "is_end": bool, "target": ISO|null}`` — ``stamp`` is the user's
    timestamp (start, or end with ``is_end``), ``target`` the last target
    time. Unreadable times become null; None when nothing usable is left."""
    if not isinstance(value, dict):
        return None
    out = {}
    for key in ("stamp", "target"):
        try:
            out[key] = format_timestamp(parse_timestamp(value.get(key)))
        except DecayError:
            out[key] = None
    out["is_end"] = value.get("is_end") is True
    if out["stamp"] is None and out["target"] is None:
        return None
    return out


# --------------------------------------------------------------------------- #
# display
# --------------------------------------------------------------------------- #
_PREFIXES = ((1e12, "T"), (1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""),
             (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"))


def format_with_prefix(quantity, unit, digits=4):
    """``"1.234 kBq ± 0.012 kBq"`` — value (and sigma) scaled to an SI
    prefix that keeps the value between 1 and 1000."""
    value = quantity.value
    scale, prefix = 1.0, ""
    if value != 0:
        for s, p in _PREFIXES:
            if abs(value) >= s:
                scale, prefix = s, p
                break
        else:
            scale, prefix = _PREFIXES[-1]
    text = "%.*g %s%s" % (digits, value / scale, prefix, unit)
    if quantity.sigma is not None:
        text += " ± %.*g %s%s" % (2, quantity.sigma / scale, prefix, unit)
    return text
