"""Energy-dependent full-energy-peak efficiency: log-log polynomial fit,
evaluation with an uncertainty band, and the per-channel efficiency
vector (pure, GUI-free; numpy-based).

Model
-----
The efficiency curve is the standard empirical parametrization of gamma
spectrometry, a polynomial in log-log space::

    ln eps(E) = sum_{i=0..d}  b_i * (ln E)**i        (E in keV)

with default degree 4 (parametrizable 1..5). See G. Gilmore,
"Practical Gamma-ray Spectrometry", 2nd ed., Wiley 2008, Sec. 7.6.3
(interpolated efficiency curves, log-log polynomial); the same model is
used in HDTV (GPLv2) as "PolyEff" — implemented independently here.

Fit
---
Taking logs makes the model linear in the coefficients, so the fit is a
weighted linear least-squares fit of ``y = ln eps`` against ``x = ln E``
using the shared engine :func:`plotspe.core.calibrate.weighted_polyfit`
(formulas documented there). The measured 1-sigma uncertainties are
transported to log space to first order::

    sigma_ln_eps = sigma_eps / eps        (missing sigma -> weight 1)

``chi2``/``ndf`` and the per-point residuals are reported in log space
(the space the fit runs in); a residual of 0.01 is ~1 % in efficiency.

Uncertainty band — first-order propagation of the coefficient
covariance ``C`` along the gradient ``v(E) = (1, x, x**2, .., x**d)``
with ``x = ln E``, mapped back from log space::

    sigma_ln_eps(E) = sqrt( v^T C_band v ),   C_band = max(1, chi2/ndf) * C
    sigma_eps(E)    = eps(E) * sigma_ln_eps(E)

(A037, :func:`plotspe.core.calibrate.band_covariance`: scaled like the
energy calibration and the peak fit; without ANY point sigma the curve has
no covariance and no band — unit weights in log space would mean "100 %"
per point.)

Validity range
--------------
A fitted curve is an INTERPOLATION: it is valid only between the lowest
and highest fitted energy (``e_min_kev``/``e_max_kev``). ``eval`` and
``sigma`` return None outside that range instead of silently
extrapolating (a log-log polynomial of degree 4 diverges quickly);
callers that really want extrapolation must pass ``extrapolate=True``.
Dividing a spectrum channel by channel (A062), the program extrapolates
outside the range by default — bounded to plausible values and marked in
plots and exports (:func:``channel_efficiency``, :data:``OUTSIDE_MODES``).

Efficiency points from ROI net areas
------------------------------------
For a calibration source of known activity, the full-energy-peak
efficiency at line energy ``E`` follows from the ROI net area
(Gilmore Sec. 7.6.1)::

    eps = N_net / (A * I_gamma * t_live)

with ``N_net`` net counts (``core.roi_stats`` convention), ``A`` the
source activity in Bq, ``I_gamma`` the absolute emission intensity
(``intensity_pct / 100``) and ``t_live`` the live time in seconds.
Uncertainty — uncorrelated first-order propagation over net area and
intensity (activity and live time are taken as exact; decay during the
measurement is neglected)::

    sigma_eps / eps = sqrt( (sigma_N / N)**2 + (sigma_I / I)**2 )

Per-channel efficiency vector
-----------------------------
:func:`efficiency_vector` maps every channel through the energy
calibration ``E(ch) = k0 + k1*ch + k2*ch**2`` (the ``koeff`` convention
of ``parse_file``/``core.gnuplot_script``/``core.roi_stats``) and
evaluates the curve, yielding the per-channel DIVISOR vector that
replaces the single scalar efficiency of ``core.spectrum_math``.
Channels whose energy is <= 0 or outside the curve's validity get the
``fallback`` value — default 1.0, i.e. "leave the counts untouched"
for a divisor (pass ``fallback=None`` to mark them instead).

Serialisation
-------------
``EffCurve.to_dict``/``from_dict`` round-trip the fitted curve
(coefficients, covariance, chi2/ndf, validity range) through plain JSON
types for storage in the modern GUI's JSON config. Residuals and input
points are NOT serialized (recomputable from the data they came from).
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field

import numpy as np

from plotspe.i18n import Msg

from .calibrate import band_covariance, weighted_polyfit

_FORMAT = "plotspe-efficiency-loglog-poly-v1"


class EfficiencyError(ValueError):
    """An efficiency fit or evaluation could not be performed."""


@dataclass(frozen=True)
class EffPoint:
    """One measured efficiency point: absolute full-energy-peak
    efficiency ``efficiency`` at ``energy_kev``, optional 1-sigma
    ``sigma`` (used as fit weight, module docstring)."""

    energy_kev: float
    efficiency: float
    sigma: float | None = None
    label: str = ""


@dataclass(frozen=True)
class EffResidual:
    """Per-point fit residual in LOG space:
    ``residual = ln(given) - ln(fitted)`` (~ relative deviation)."""

    energy_kev: float
    given: float
    fitted: float
    residual_log: float


@dataclass(frozen=True)
class EffCurve:
    """Fitted efficiency curve ``ln eps = sum b_i (ln E)**i`` with its
    coefficient covariance and validity range (module docstring)."""

    coeffs: tuple[float, ...]
    covariance: tuple[tuple[float, ...], ...]
    chi2: float
    ndf: int
    e_min_kev: float
    e_max_kev: float
    residuals: tuple[EffResidual, ...] = field(repr=False, default=())

    @property
    def degree(self) -> int:
        return len(self.coeffs) - 1

    def in_range(self, energy_kev) -> bool:
        """True when ``energy_kev`` lies inside the fitted (interpolation)
        range — the only region where the curve is trustworthy."""
        try:
            e = float(energy_kev)
        except (TypeError, ValueError):
            return False
        return self.e_min_kev <= e <= self.e_max_kev

    def eval(self, energy_kev, extrapolate=False):
        """Efficiency at ``energy_kev``; None for E <= 0, — unless
        ``extrapolate`` — outside the validity range (module docstring), and
        where the curve leaves the float range (absurd coefficients: the
        value would overflow; A012 punkt 21/27) — no usable efficiency, the
        callers leave such a channel uncorrected."""
        e = float(energy_kev)
        if e <= 0.0 or (not extrapolate and not self.in_range(e)):
            return None
        x = math.log(e)
        ln_eps = 0.0
        for b in reversed(self.coeffs):
            ln_eps = ln_eps * x + b
        try:
            value = math.exp(ln_eps)
        except OverflowError:
            return None
        return value if math.isfinite(value) else None

    def sigma(self, energy_kev, extrapolate=False):
        """1-sigma uncertainty of the curve at ``energy_kev``
        (``eps * sqrt(v^T C v)``); None where :meth:`eval` is None or the
        curve carries no covariance (bare-coefficients curves)."""
        eps = self.eval(energy_kev, extrapolate=extrapolate)
        if eps is None or not self.covariance:
            return None
        x = math.log(float(energy_kev))
        v = np.array([x ** i for i in range(len(self.coeffs))])
        var = float(v @ np.asarray(self.covariance) @ v)
        return eps * math.sqrt(max(var, 0.0))

    def to_dict(self):
        """JSON-ready plain-type representation (module docstring)."""
        return {
            "format": _FORMAT,
            "degree": self.degree,
            "coeffs": list(self.coeffs),
            "covariance": [list(row) for row in self.covariance],
            "chi2": self.chi2,
            "ndf": self.ndf,
            "e_min_kev": self.e_min_kev,
            "e_max_kev": self.e_max_kev,
        }

    @classmethod
    def from_dict(cls, data):
        """Inverse of :meth:`to_dict` (residuals come back empty)."""
        if data.get("format") != _FORMAT:
            raise EfficiencyError(Msg("msg.core.eff.not_stored",
                                      format=data.get("format")))
        return cls(
            coeffs=tuple(float(c) for c in data["coeffs"]),
            covariance=tuple(tuple(float(c) for c in row)
                             for row in data["covariance"]),
            chi2=float(data["chi2"]),
            ndf=int(data["ndf"]),
            e_min_kev=float(data["e_min_kev"]),
            e_max_kev=float(data["e_max_kev"]),
        )


def fit_efficiency(points, degree=4):
    """Fit the log-log polynomial to measured efficiency points.

    Parameters
    ----------
    points : sequence of :class:`EffPoint`
        At least ``degree + 1`` points with distinct energies; energies
        and efficiencies must be > 0 (log model). Point sigmas weight the
        fit as ``sigma_eps / eps`` (missing -> weight 1).
    degree : int
        Polynomial degree in ``ln E``, 1..5 (default 4).

    Returns an :class:`EffCurve`; raises :class:`EfficiencyError` on an
    invalid degree, non-positive inputs or a degenerate point set.
    """
    if not 1 <= int(degree) <= 5:
        raise EfficiencyError(Msg("msg.core.eff.degree", degree=degree))
    points = tuple(points)
    if any(p.energy_kev <= 0 for p in points):
        raise EfficiencyError(Msg("msg.core.eff.energies"))
    if any(p.efficiency <= 0 for p in points):
        raise EfficiencyError(Msg("msg.core.eff.efficiencies"))

    x = [math.log(p.energy_kev) for p in points]
    y = [math.log(p.efficiency) for p in points]
    sigma_log = [None if p.sigma is None else p.sigma / p.efficiency
                 for p in points]
    try:
        coeffs, cov, chi2, ndf, fitted = weighted_polyfit(
            x, y, sigma=sigma_log, degree=degree)
    except ValueError as exc:          # CalibrationError is a ValueError
        message = exc.args[0] if len(exc.args) == 1 else None
        raise EfficiencyError(message if isinstance(message, Msg)
                              else str(exc)) from exc

    residuals = tuple(
        EffResidual(energy_kev=float(p.energy_kev), given=float(p.efficiency),
                    fitted=float(math.exp(f)), residual_log=float(yy - f))
        for p, yy, f in zip(points, y, fitted))
    cov = band_covariance(cov, chi2, ndf, sigma_log)
    return EffCurve(coeffs=coeffs, covariance=cov, chi2=chi2, ndf=ndf,
                    e_min_kev=min(p.energy_kev for p in points),
                    e_max_kev=max(p.energy_kev for p in points),
                    residuals=residuals)


def efficiency_points_from_rois(roi_rows, activity_bq, live_time_s,
                                nuclide_lines, tolerance_kev=3.0):
    """Turn analyzed ROIs of a known calibration source into
    :class:`EffPoint` s via ``eps = N_net / (A * I_gamma * t_live)``
    (formula + error propagation in the module docstring).

    Parameters
    ----------
    roi_rows : iterable
        ROI results with ``net``, ``net_sigma`` and ``centroid_kev``
        attributes (e.g. ``core.roi_stats.RoiStats``) or mappings with
        those keys. Rows without a keV centroid (no calibration), with a
        non-positive net area (log model) or without a matching line are
        skipped.
    activity_bq, live_time_s : float
        Source activity (Bq, at measurement time) and live time (s);
        both must be > 0.
    nuclide_lines : iterable
        The source's lines: objects with ``energy_kev``,
        ``intensity_pct``, ``intensity_sigma_pct`` (e.g.
        ``core.nuclides.GammaLine``) or mappings with those keys.
    tolerance_kev : float
        Max |centroid - line| distance for the nearest-line association.

    Returns a list of :class:`EffPoint` (energy = LIBRARY line energy,
    the better-known value) sorted by energy.
    """
    activity = float(activity_bq)
    live_time = float(live_time_s)
    if activity <= 0:
        raise EfficiencyError(Msg("msg.core.eff.activity"))
    if live_time <= 0:
        raise EfficiencyError(Msg("msg.core.eff.live_time"))

    def get(obj, name):
        return obj[name] if isinstance(obj, dict) else getattr(obj, name)

    lines = [(float(get(l, "energy_kev")), float(get(l, "intensity_pct")),
              get(l, "intensity_sigma_pct")) for l in nuclide_lines]
    if not lines:
        raise EfficiencyError(Msg("msg.core.eff.no_lines"))

    points = []
    for row in roi_rows:
        centroid = get(row, "centroid_kev")
        net = get(row, "net")
        net_sigma = get(row, "net_sigma")
        if centroid is None or net is None or float(net) <= 0.0:
            continue
        centroid, net = float(centroid), float(net)
        energy, intensity, int_sigma = min(
            lines, key=lambda l: abs(l[0] - centroid))
        if abs(energy - centroid) > float(tolerance_kev):
            continue
        eps = net / (activity * (intensity / 100.0) * live_time)
        rel2 = (float(net_sigma) / net) ** 2 if net_sigma is not None else 0.0
        if int_sigma is not None:
            rel2 += (float(int_sigma) / intensity) ** 2
        points.append(EffPoint(energy_kev=energy, efficiency=eps,
                               sigma=eps * math.sqrt(rel2),
                               label=f"{energy:g} keV"))
    points.sort(key=lambda p: p.energy_kev)
    return points


def efficiency_vector(curve_or_coeffs, koeff_energy_cal, n_channels,
                      fallback=1.0):
    """Per-channel efficiency: the divisor vector for count spectra.

    Parameters
    ----------
    curve_or_coeffs : :class:`EffCurve` or sequence of numbers
        A fitted curve (evaluated with its validity range) or bare
        log-log coefficients ``(b0, .., bd)`` (no range known -> every
        E > 0 is evaluated).
    koeff_energy_cal : (k0, k1, k2)
        Energy calibration ``E = k0 + k1*ch + k2*ch**2``, numbers or the
        strings the driver resolves from ``parse_file`` (same convention
        as ``core.gnuplot_script`` / ``core.roi_stats``).
    n_channels : int
        Vector length (channels 0 .. n_channels-1).
    fallback : float or None
        Value for channels with E <= 0 or outside the curve's validity
        range. Default 1.0 — the neutral DIVISOR (counts unchanged);
        pass None to mark such channels instead (module docstring).

    Returns a plain list of length ``n_channels``.
    """
    if isinstance(curve_or_coeffs, EffCurve):
        evaluate = curve_or_coeffs.eval
    else:
        curve = EffCurve(coeffs=tuple(float(c) for c in curve_or_coeffs),
                         covariance=(), chi2=0.0, ndf=0,
                         e_min_kev=-math.inf, e_max_kev=math.inf)
        evaluate = curve.eval

    k0, k1, k2 = (float(k) for k in koeff_energy_cal)
    out = []
    for ch in range(int(n_channels)):
        energy = k0 + k1 * ch + k2 * ch * ch
        eps = evaluate(energy) if energy > 0.0 else None
        out.append(fallback if eps is None else eps)
    return out



# --------------------------------------------------------------------------- #
# Outside the validity range: extrapolate and mark (A062)
# --------------------------------------------------------------------------- #
#: what a channel OUTSIDE the curve's validity range gets (config2 key
#: ``eff_outside``): the extrapolated curve (default; shown as extrapolated),
#: its raw counts (the behaviour before A062: a jump of the unit at the
#: limit), or no value at all (not drawn, an empty cell)
EXTRAPOLATE = "extrapolate"
RAW = "raw"
HIDE = "hide"
OUTSIDE_MODES = (EXTRAPOLATE, RAW, HIDE)

#: the plausible range of an EXTRAPOLATED efficiency, relative to the
#: curve's own values in its validity range (:func:``plausible_bounds``): at
#: least a tenth of the smallest ε of the range, at most 100 times its
#: largest — and never above 1 (a full-energy-peak efficiency is a
#: probability). Below, a curve that falls towards small energies (usual for
#: HPGe below its maximum) would multiply channels near 0 keV by up to a
#: million and outgrow every real peak of the spectrum (and the y autoscale);
#: a tenth of the smallest measured value lets such a channel come out at
#: most ten times as high as the most-divided channel inside the range. A
#: larger ε only lowers the counts, hence the wider factor above. Outside
#: these bounds a log-log polynomial has run away; such a channel gets no
#: value instead of an absurd one. Inside the fitted range the curve is the
#: user's measurement and is not bounded.
EXTRAPOLATION_BELOW = 10.0
EXTRAPOLATION_ABOVE = 100.0
PLAUSIBLE_MAX = 1.0

#: kinds of a channel (:func:``channel_efficiency``)
INSIDE = "inside"              # inside the validity range: the curve
EXTRAPOLATED = "extrapolated"  # outside, the extrapolated (plausible) curve
NEUTRAL = "neutral"            # "raw": the counts stay as they are
NO_VALUE = "empty"             # no usable efficiency: the channel is empty


class _Empty:
    """The divisor of a channel without a usable efficiency (A062): its
    value is empty — not drawn, an empty cell. Deliberately no number:
    ``float(EMPTY)`` raises, so no caller divides by it unawares."""

    __slots__ = ()

    def __repr__(self):
        return "EMPTY"

    def __reduce__(self):
        return "EMPTY"


#: the divisor of an empty channel (:class:``_Empty``)
EMPTY = _Empty()


def is_empty(divisor):
    """True for the divisor :data:``EMPTY``."""
    return divisor is EMPTY


def outside_mode_of(value):
    """The stored ``eff_outside`` as the program uses it: one of
    :data:``OUTSIDE_MODES``; anything else — an old config without the key
    included — is :data:``EXTRAPOLATE``."""
    if isinstance(value, str) and value.strip().lower() in OUTSIDE_MODES:
        return value.strip().lower()
    return EXTRAPOLATE


def _usable_value(value):
    if value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if value > 0.0 and math.isfinite(value) else None


def range_extremes(curve):
    """``(smallest, largest)`` efficiency of *curve* inside its validity
    range — exact: ``ln eps`` is a polynomial in ``ln E``, so the extremes
    lie at the ends or where its derivative vanishes. None when the range has
    no finite positive ends or the curve no usable value there."""
    try:
        lo, hi = float(curve.e_min_kev), float(curve.e_max_kev)
    except (TypeError, ValueError):
        return None
    if not (0.0 < lo <= hi and math.isfinite(hi)):
        return None
    return _range_extremes(tuple(float(b) for b in curve.coeffs), lo, hi)


@functools.lru_cache(maxsize=64)
def _range_extremes(coeffs, lo, hi):
    xa, xb = math.log(lo), math.log(hi)
    xs = [xa, xb]
    if len(coeffs) > 2:
        # roots of d(ln eps)/d(ln E) = sum i b_i x^(i-1), highest power first
        deriv = [i * coeffs[i] for i in range(len(coeffs) - 1, 0, -1)]
        for r in np.roots(deriv):
            if abs(r.imag) < 1e-9 and xa < r.real < xb:
                xs.append(float(r.real))
    curve = EffCurve(coeffs=coeffs, covariance=(), chi2=0.0, ndf=0,
                     e_min_kev=lo, e_max_kev=hi)
    values = [_usable_value(curve.eval(min(max(math.exp(x), lo), hi)))
              for x in xs]
    values = [v for v in values if v is not None]
    return (min(values), max(values)) if values else None


def plausible_bounds(curve):
    """``(lowest, highest)`` efficiency an extrapolation of *curve* may give:
    its smallest ε in the range / :data:``EXTRAPOLATION_BELOW`` and
    min(:data:``PLAUSIBLE_MAX``, largest ε · :data:``EXTRAPOLATION_ABOVE``)
    (:func:``range_extremes``) — None when the curve has no usable range
    (then nothing is extrapolated)."""
    ext = range_extremes(curve)
    if ext is None:
        return None
    smallest, largest = ext
    return (smallest / EXTRAPOLATION_BELOW,
            min(PLAUSIBLE_MAX, largest * EXTRAPOLATION_ABOVE))


def plausible_extrapolation(value, bounds):
    """True when an extrapolated efficiency *value* may be used: within
    *bounds* (:func:``plausible_bounds`` of its curve)."""
    value = _usable_value(value)
    if value is None or bounds is None:
        return False
    return bounds[0] <= value <= bounds[1]


def channel_efficiency(curve, energy_kev, outside=RAW):
    """``(divisor, kind)`` of a channel at *energy_kev* (A062) for the curve
    *curve* (an :class:``EffCurve``) and the rule *outside*
    (:data:``OUTSIDE_MODES``):

    * inside the validity range: the curve (:data:``INSIDE``);
    * outside, :data:``EXTRAPOLATE``: the extrapolated curve when it is
      plausible (:func:``plausible_extrapolation``, :data:``EXTRAPOLATED``),
      else :data:``EMPTY``;
    * outside, :data:``HIDE``: :data:``EMPTY``;
    * :data:``RAW`` — exactly as before A062 —: None (the neutral divisor,
      the counts stay) outside, for E <= 0 and where the curve gives no
      usable value.

    E <= 0 and a value that is no positive finite number (an absurd curve
    overflowing) are :data:``EMPTY`` in the other two modes: never raw counts
    beside divided ones."""
    outside = outside_mode_of(outside)
    blank = (None, NEUTRAL) if outside == RAW else (EMPTY, NO_VALUE)
    try:
        e = float(energy_kev)
    except (TypeError, ValueError):
        return blank
    if not (e > 0.0 and math.isfinite(e)):
        return blank
    if curve.in_range(e):
        value = _usable_value(curve.eval(e))
        return (value, INSIDE) if value is not None else blank
    if outside != EXTRAPOLATE:
        return blank
    value = curve.eval(e, extrapolate=True)
    if plausible_extrapolation(value, plausible_bounds(curve)):
        return float(value), EXTRAPOLATED
    return blank


def _as_curve(curve_or_coeffs):
    if isinstance(curve_or_coeffs, EffCurve):
        return curve_or_coeffs
    return EffCurve(coeffs=tuple(float(c) for c in curve_or_coeffs),
                    covariance=(), chi2=0.0, ndf=0,
                    e_min_kev=-math.inf, e_max_kev=math.inf)


def channel_efficiencies(curve_or_coeffs, koeff_energy_cal, n_channels,
                         outside=RAW):
    """``(divisors, kinds)``: :func:``channel_efficiency`` of every channel
    0 … n_channels-1 at ``E = k0 + k1*ch + k2*ch**2`` (as
    :func:``efficiency_vector``). In the :data:``RAW`` mode the divisors are
    exactly ``efficiency_vector(…, fallback=None)`` with every value that is
    no positive finite number as None — the per-channel divisor of every
    program part before A062."""
    curve = _as_curve(curve_or_coeffs)
    k0, k1, k2 = (float(k) for k in koeff_energy_cal)
    divisors, kinds = [], []
    for ch in range(int(n_channels)):
        value, kind = channel_efficiency(curve, k0 + k1 * ch + k2 * ch * ch,
                                         outside)
        divisors.append(value)
        kinds.append(kind)
    return divisors, kinds


def kind_runs(kinds, kind=EXTRAPOLATED):
    """The channel ranges ``[(lo, hi)]`` (inclusive) where *kinds* is *kind*
    — the stretches a plot marks as extrapolated."""
    runs = []
    start = None
    for ch, k in enumerate(list(kinds) + [None]):
        if k == kind and start is None:
            start = ch
        elif k != kind and start is not None:
            runs.append((start, ch - 1))
            start = None
    return runs
