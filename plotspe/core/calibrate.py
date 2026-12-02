"""Energy calibration for gamma spectra: polynomial channel->keV fits
(pure, GUI-free; numpy-based).

Model and conventions
---------------------
The calibration is a polynomial in the channel number ``ch``::

    E(ch) = k0 + k1*ch + k2*ch**2 + ... + kd*ch**d      [keV]

with coefficients stored ascending ``(k0, .., kd)`` — the SAME convention
as the ``$ENER_FIT``/``$MCA_CAL`` coefficients that ``parse_file`` yields
and that ``core.gnuplot_script``/``core.roi_stats`` consume (there with
the fixed degree 2). A polynomial calibration with iterative inversion is
also the model used in HDTV (GPLv2); it is implemented independently
here.

Calibration points deliberately store BOTH axes raw (channel and energy,
each with an optional uncertainty): keeping the uncalibrated positions
next to the calibrated ones makes the calibration reproducible and
re-fittable later (the same design principle as HDTV's fitxml storage of
calibrated + uncalibrated values).

Weighted least-squares fit
--------------------------
Standard weighted linear least squares on the polynomial design
(Vandermonde) matrix ``V`` with ``V[i, j] = ch_i**j`` (see e.g.
P. R. Bevington & D. K. Robinson, "Data Reduction and Error Analysis for
the Physical Sciences", 3rd ed., McGraw-Hill 2003, Ch. 6-7)::

    w_i   = 1 / sigma_E,i          (missing sigma -> w_i = 1)
    k     = argmin  sum_i  w_i**2 * (E_i - sum_j k_j ch_i**j)**2
    C     = (V^T W V)^-1           with  W = diag(w_i**2)   (covariance)
    chi2  = sum_i (w_i * r_i)**2   with  r_i = E_i - E_fit(ch_i)
    ndf   = n_points - (degree + 1)

Only the ENERGY uncertainties enter the fit. A channel uncertainty
(centroid error) is stored on the point but NOT propagated into the
weights: a proper treatment of x-errors needs a different minimizer
(effective-variance or ODR; HDTV switches minimizers for exactly this),
and for calibration practice — centroid errors of small fractions of a
channel — the effect on the fitted curve is negligible.

Numerically the system is solved via ``numpy.linalg.lstsq`` on the
weighted design matrix, with the channel axis internally rescaled to
``u = ch / max|ch|`` so that a cubic over a 16k-channel range stays well
conditioned; the coefficients and covariance are transformed back
EXACTLY (``k_j = a_j / s**j``, ``C_k = D C_a D`` with
``D = diag(s**-j)``), so the public result is always in raw-channel
units. Rank deficiency or a condition number beyond ~1e10 of the scaled
design (collinear or duplicated channels) raises
:class:`CalibrationError`.

Uncertainty band of the fitted curve — first-order propagation of the
coefficient covariance ``C`` along the gradient
``v(ch) = (1, ch, ch**2, ..., ch**d)``::

    sigma_E(ch) = sqrt( v(ch)^T  C_band  v(ch) )
    C_band      = max(1, chi2/ndf) * C        (ndf = 0: C)

The scale (A037, :func:`band_covariance`; the peak fit does the same since
A034) widens the band when the points scatter more than their sigmas say,
and never narrows it below them. Without ANY energy sigma there is no
band (``predict_sigma`` gives None): the unit weights would make it a band
"for 1 keV per point", which means nothing.

Inversion keV -> channel
------------------------
Newton's method on ``f(ch) = E(ch) - E`` with the linear-calibration
starting value ``ch0 = (E - k0) / k1`` and at most ``max_iter`` (20)
iterations — the same simple iterative-inversion concept HDTV uses for
its energy calibrations. For a monotonic calibration over the spectrum
range (the physically sane case) this converges in a few steps; a
vanishing derivative or non-convergence raises :class:`CalibrationError`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from plotspe.i18n import Msg

#: Condition-number limit of the (rescaled, weighted) design matrix above
#: which the fit is rejected as degenerate/collinear.
CONDITION_LIMIT = 1e10


class CalibrationError(ValueError):
    """A calibration fit or inversion could not be performed."""


@dataclass(frozen=True)
class CalPoint:
    """One calibration point with BOTH axes stored raw (see module
    docstring): ``channel`` (+ optional ``channel_sigma``, stored but not
    used by the fit) and ``energy_kev`` (+ optional ``energy_sigma`` used
    as the fit weight ``1/sigma``). ``label`` is free text, e.g. the
    matched nuclide line."""

    channel: float
    channel_sigma: float | None
    energy_kev: float
    energy_sigma: float | None
    label: str = ""


@dataclass(frozen=True)
class CalResidual:
    """Per-point fit residual: ``residual = given - fitted`` (keV)."""

    channel: float
    given_kev: float
    fitted_kev: float
    residual_kev: float


@dataclass(frozen=True)
class CalFit:
    """Result of :func:`fit_energy_calibration`. ``coeffs`` are ascending
    ``(k0, .., kd)`` in raw-channel units (module docstring), ``covariance``
    the matching (d+1)x(d+1) coefficient covariance, scaled with
    ``max(1, chi2/ndf)`` (:func:`band_covariance`) — empty when no point had
    an energy sigma (then there is no band)."""

    coeffs: tuple[float, ...]
    covariance: tuple[tuple[float, ...], ...]
    chi2: float
    ndf: int
    residuals: tuple[CalResidual, ...]
    points: tuple[CalPoint, ...] = field(repr=False, default=())

    @property
    def degree(self) -> int:
        return len(self.coeffs) - 1

    def predict(self, channel):
        """Energy in keV at (fractional) ``channel``."""
        return _polyval(self.coeffs, float(channel))

    def predict_sigma(self, channel):
        """1-sigma uncertainty of the fitted curve at ``channel``:
        ``sqrt(v^T C v)`` with ``v = (1, ch, .., ch**d)`` and the band
        covariance (module docstring) — None when the fit has none (no
        energy sigma given)."""
        if not self.covariance:
            return None
        v = np.array([float(channel) ** j for j in range(len(self.coeffs))])
        var = float(v @ np.asarray(self.covariance) @ v)
        return float(np.sqrt(max(var, 0.0)))

    def energy_to_channel(self, energy_kev, tol_kev=1e-9, max_iter=20):
        """Invert the calibration via Newton (module docstring)."""
        return energy_to_channel(self.coeffs, energy_kev,
                                 tol_kev=tol_kev, max_iter=max_iter)


def _polyval(coeffs, x):
    """Evaluate an ascending-coefficient polynomial at ``x`` (Horner)."""
    result = 0.0
    for c in reversed(coeffs):
        result = result * x + c
    return result


def weighted_polyfit(x, y, sigma=None, degree=1):
    """Weighted linear LS polynomial fit (module-docstring formulas).

    Parameters
    ----------
    x, y : sequences of numbers
        Abscissae and ordinates.
    sigma : sequence of (number or None), or None
        1-sigma uncertainties of ``y``; ``None`` entries (or ``sigma=None``
        altogether) mean weight 1.
    degree : int
        Polynomial degree; needs ``len(x) >= degree + 1`` points.

    Returns ``(coeffs, covariance, chi2, ndf, fitted)`` with ``coeffs``
    ascending ``(k0, .., kd)``, ``covariance`` the (d+1)x(d+1) matrix
    ``(V^T W V)^-1`` and ``fitted`` the model values at ``x``. Raises
    :class:`CalibrationError` on too few points, non-positive sigmas or a
    degenerate (collinear / duplicated-x) design.

    This is the shared LS engine of :func:`fit_energy_calibration` and
    ``core.efficiency.fit_efficiency``.
    """
    x = np.asarray([float(v) for v in x], dtype=float)
    y = np.asarray([float(v) for v in y], dtype=float)
    ncoef = int(degree) + 1
    if x.shape != y.shape or x.ndim != 1:
        raise CalibrationError(Msg("msg.core.cal.unequal"))
    if len(x) < ncoef:
        raise CalibrationError(Msg("msg.core.cal.too_few", n=ncoef,
                                   degree=degree, got=len(x)))
    if len(np.unique(x)) < ncoef:
        raise CalibrationError(Msg("msg.core.cal.too_few_distinct", n=ncoef,
                                   degree=degree))

    if sigma is None:
        w = np.ones_like(x)
    else:
        sig = [1.0 if s is None else float(s) for s in sigma]
        if any(s <= 0 for s in sig):
            raise CalibrationError(Msg("msg.core.cal.sigma_positive"))
        w = 1.0 / np.asarray(sig)

    # Rescale x to ~[-1, 1] for conditioning; transform back exactly below.
    scale = float(np.max(np.abs(x))) or 1.0
    u = x / scale
    design = np.vander(u, ncoef, increasing=True) * w[:, None]

    sv = np.linalg.svd(design, compute_uv=False)
    if sv[-1] == 0.0 or sv[0] / sv[-1] > CONDITION_LIMIT:
        raise CalibrationError(Msg(
            "msg.core.cal.degenerate",
            cond="inf" if sv[-1] == 0.0 else "%.2e" % (sv[0] / sv[-1])))

    a, *_ = np.linalg.lstsq(design, y * w, rcond=None)
    cov_a = np.linalg.inv(design.T @ design)

    # Exact back-transform: k_j = a_j / scale**j, C_k = D C_a D.
    d = scale ** (-np.arange(ncoef, dtype=float))
    coeffs = a * d
    cov = cov_a * np.outer(d, d)

    fitted = np.vander(u, ncoef, increasing=True) @ a
    chi2 = float(np.sum((w * (y - fitted)) ** 2))
    ndf = len(x) - ncoef
    return (tuple(float(c) for c in coeffs),
            tuple(tuple(float(c) for c in row) for row in cov),
            chi2, ndf, fitted)


def band_covariance(covariance, chi2, ndf, sigmas):
    """The coefficient covariance a band is drawn with (A037 Punkt 6):
    ``max(1, chi2/ndf) * C`` (``ndf = 0``: ``C``), or ``()`` — no band — when
    *sigmas* holds no uncertainty at all (every entry None): with unit
    weights ``C`` would describe "1 unit per point" and mean nothing."""
    if sigmas is None or all(s is None for s in sigmas):
        return ()
    factor = max(1.0, float(chi2) / ndf) if ndf > 0 else 1.0
    return tuple(tuple(float(v) * factor for v in row) for row in covariance)


def fit_energy_calibration(points, degree=1):
    """Fit ``E(ch) = k0 + k1*ch + ... + kd*ch**d`` to calibration points.

    Parameters
    ----------
    points : sequence of :class:`CalPoint`
        At least ``degree + 1`` points with distinct channels. Energy
        sigmas weight the fit (missing -> 1.0); channel sigmas are carried
        along but not used (module docstring).
    degree : int
        Polynomial degree, 1..3.

    Returns a :class:`CalFit`; raises :class:`CalibrationError` on invalid
    degree, too few / collinear points.
    """
    if not 1 <= int(degree) <= 3:
        raise CalibrationError(Msg("msg.core.cal.degree", degree=degree))
    points = tuple(points)
    coeffs, cov, chi2, ndf, fitted = weighted_polyfit(
        x=[p.channel for p in points],
        y=[p.energy_kev for p in points],
        sigma=[p.energy_sigma for p in points],
        degree=degree,
    )
    residuals = tuple(
        CalResidual(channel=float(p.channel), given_kev=float(p.energy_kev),
                    fitted_kev=float(f), residual_kev=float(p.energy_kev - f))
        for p, f in zip(points, fitted))
    cov = band_covariance(cov, chi2, ndf, [p.energy_sigma for p in points])
    return CalFit(coeffs=coeffs, covariance=cov, chi2=chi2, ndf=ndf,
                  residuals=residuals, points=points)


def energy_to_channel(coeffs, energy_kev, tol_kev=1e-9, max_iter=20):
    """Invert ``E(ch)`` for one energy via Newton's method.

    ``coeffs`` are ascending ``(k0, .., kd)``. Starts from the linear
    solution ``(E - k0) / k1`` (0 when ``k1`` is 0) and iterates
    ``ch -= (E(ch) - E) / E'(ch)`` until ``|E(ch) - E| <= tol_kev``,
    at most ``max_iter`` times (HDTV-style iterative inversion, see
    module docstring). Raises :class:`CalibrationError` when the
    derivative vanishes or the iteration does not converge (e.g. an
    energy outside the monotonic branch of the calibration).
    """
    coeffs = tuple(float(c) for c in coeffs)
    if len(coeffs) < 2:
        raise CalibrationError(Msg("msg.core.cal.invert_linear"))
    energy = float(energy_kev)
    deriv = tuple(j * c for j, c in enumerate(coeffs))[1:]

    ch = (energy - coeffs[0]) / coeffs[1] if coeffs[1] != 0.0 else 0.0
    for _ in range(int(max_iter)):
        f = _polyval(coeffs, ch) - energy
        if abs(f) <= tol_kev:
            return ch
        df = _polyval(deriv, ch)
        if df == 0.0:
            raise CalibrationError(Msg("msg.core.cal.zero_derivative",
                                       energy=energy, ch=ch))
        ch -= f / df
    raise CalibrationError(Msg("msg.core.cal.no_convergence", energy=energy,
                               n=max_iter))
