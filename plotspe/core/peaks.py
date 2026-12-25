"""Peak search and Gaussian peak fitting for gamma spectra — pure NumPy, no
SciPy/ROOT.

Two independent tools:

Peak search (:func:`find_peaks`)
    Mariscotti's generalized second-difference method (M. A. Mariscotti,
    *Nucl. Instrum. Methods* 50 (1967) 309): a spectrum is convolved with the
    second difference of a Gaussian of the expected width; a peak shows up as a
    significant negative excursion of that transform. A channel is reported as a
    peak when the smoothed second difference S drops below ``-threshold`` times
    its Poisson standard deviation F and is a local minimum of S. This finds
    peak *positions*; the fit below quantifies them.

Gaussian fit (:func:`fit_gaussians`)
    One or more Gaussians on a polynomial background, fitted by weighted
    Levenberg-Marquardt (Poisson weights ``w = 1/max(count, 1)``). The model is

        f(x) = sum_j c_j x^j  +  sum_k A_k * exp(-0.5 ((x - mu_k)/sigma_k)^2)

    with the background degree and the number of peaks chosen by the caller.
    Returned per peak: centroid ``mu``, ``sigma`` (=> FWHM = 2*sqrt(2 ln2)*sigma),
    area ``A*sigma*sqrt(2 pi)`` and 1-sigma uncertainties from the covariance
    matrix ``(J^T W J)^-1`` scaled by ``max(1, chi2/ndf)`` (never below
    the counting statistics). Channels are the native
    x; energies are the caller's job (via ``core.calibrate``).

The implementation is deliberately small and hand-tested against synthetic
peaks with known parameters (see ``tests/test_peaks.py``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

_FWHM_PER_SIGMA = 2.0 * math.sqrt(2.0 * math.log(2.0))  # 2.3548...


class PeakFitError(ValueError):
    """Raised when a peak fit cannot be set up or does not converge."""


# --------------------------------------------------------------------------- #
# Peak search (Mariscotti generalized second difference)
# --------------------------------------------------------------------------- #
def find_peaks(counts, fwhm=4.0, threshold=3.0, smooth_passes=1):
    """Channel positions of peaks in ``counts`` via Mariscotti's method.

    ``fwhm`` is the expected peak FWHM in channels (sets the second-difference
    width ``w = round(fwhm)``, min 2). ``threshold`` is the significance in units
    of the Poisson std of the transform (typical 2-4). Each ``smooth_passes``
    beyond the first smooths the second-difference kernel with a moving-average
    window of the peak width to suppress statistical noise (Mariscotti's z
    smoothing; 1 = no extra smoothing, usually enough). Returns a sorted list of
    integer channel numbers, one per detected peak (local minima of S below the
    threshold). An empty list means nothing significant was found.
    """
    y = np.asarray(counts, dtype=float)
    n = y.size
    w = max(2, int(round(fwhm)))
    if n < 2 * w + 1:
        return []

    # Second-difference kernel [1, -2, 1] widened to the peak scale, then
    # optionally box-smoothed to average down the noise. (Convolving the
    # kernel with ITSELF would build a fourth difference and flip the sign
    # at the peak centre — that is not Mariscotti's smoothing.)
    base = np.zeros(2 * w + 1)
    base[0] = 1.0
    base[w] = -2.0
    base[2 * w] = 1.0
    k = base
    box = np.ones(w) / w
    for _ in range(max(0, smooth_passes - 1)):
        k = np.convolve(k, box)

    # S = generalized second difference; F = its Poisson standard deviation.
    S = np.convolve(y, k, mode="same")
    var = np.convolve(np.maximum(y, 1.0), k * k, mode="same")
    F = np.sqrt(np.maximum(var, 1e-12))

    signif = -S / F  # positive at a peak (S is negative there)
    # the convolution's zero-padded edges produce large artefacts within a
    # kernel half-width of each end; ignore that border
    border = (k.size - 1) // 2 + 1
    peaks = []
    for i in range(border, n - border):
        if signif[i] >= threshold and signif[i] >= signif[i - 1] \
                and signif[i] > signif[i + 1]:
            peaks.append(i)
    # merge detections closer than the width w to their strongest channel
    merged = []
    for p in peaks:
        if merged and p - merged[-1] < w:
            if signif[p] > signif[merged[-1]]:
                merged[-1] = p
        else:
            merged.append(p)
    return merged


# --------------------------------------------------------------------------- #
# Gaussian-on-background fit (Levenberg-Marquardt)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class GaussPeak:
    """One fitted Gaussian. Channels are native; ``*_sigma`` are 1-sigma
    uncertainties from the covariance matrix."""
    centroid: float
    centroid_sigma: float
    amplitude: float
    amplitude_sigma: float
    sigma: float
    sigma_sigma: float
    fwhm: float
    fwhm_sigma: float
    area: float
    area_sigma: float


@dataclass(frozen=True)
class PeakFitResult:
    peaks: tuple                      # tuple[GaussPeak], centroids in channels
    background: tuple                 # poly coeffs c0..c_deg in (x - x_offset)
    x_offset: int                     # background is expressed in (channel - x_offset)
    chi2: float
    ndf: int
    iterations: int
    converged: bool
    lo: int
    hi: int

    def evaluate(self, channels):
        """The fitted model (background + all Gaussians) at ``channels``."""
        x = np.asarray(channels, dtype=float)
        t = x - self.x_offset
        y = np.zeros_like(x)
        for j, c in enumerate(self.background):
            y = y + c * t ** j
        for p in self.peaks:
            y = y + p.amplitude * np.exp(
                -0.5 * ((x - p.centroid) / p.sigma) ** 2)
        return y


def _design_gauss(x, params, n_peaks, bg_deg):
    """Model value f(x) and Jacobian columns for the current parameters.

    ``params`` layout: [c0..c_bg_deg, (A, mu, sigma) * n_peaks]."""
    x = np.asarray(x, dtype=float)
    nb = bg_deg + 1
    f = np.zeros_like(x)
    for j in range(nb):
        f += params[j] * x ** j
    cols = [x ** j for j in range(nb)]
    for k in range(n_peaks):
        A, mu, sig = params[nb + 3 * k: nb + 3 * k + 3]
        u = (x - mu) / sig
        g = np.exp(-0.5 * u * u)
        f += A * g
        cols.append(g)                       # d/dA
        cols.append(A * g * u / sig)         # d/dmu
        cols.append(A * g * u * u / sig)     # d/dsigma
    J = np.column_stack(cols)
    return f, J


def _at_minimum(A, g, chi2, tol):
    """True when chi-square cannot be lowered noticeably from the point where
    the normal matrix *A* (``J^T W J``) and the gradient half *g*
    (``J^T W r``) were taken: the full Gauss-Newton step would lower
    chi-square by ``g^T A^+ g``; at most ``tol * max(1, chi2)`` is
    numerical noise. A fit stuck at a bound or on a degenerate model keeps a
    large predicted decrease and stays unconverged (A034)."""
    try:
        d = np.linalg.lstsq(A, g, rcond=None)[0]
    except np.linalg.LinAlgError:
        return False
    pred = float(g @ d)
    return math.isfinite(pred) and pred <= tol * max(1.0, chi2)


def fit_gaussians(counts, lo, hi, peak_channels, bg_degree=1,
                  max_iter=100, tol=1e-6):
    """Fit ``len(peak_channels)`` Gaussians on a degree-``bg_degree`` polynomial
    background to ``counts[lo:hi+1]`` (inclusive channel window).

    ``peak_channels`` are the starting centroid guesses (e.g. from
    :func:`find_peaks` or a ROI centroid). Returns a :class:`PeakFitResult`.
    Raises :class:`PeakFitError` for a degenerate window (the window must hold
    more points than the ``3*n_peaks + bg_degree + 1`` free parameters).
    ``converged`` reports whether LM reached ``tol`` before ``max_iter`` --
    LM stands in the minimum: the Gauss-Newton step predicts no noticeable
    decrease of chi-square (:func:`_at_minimum`), checked after a
    negligible step (A037: a tiny step alone may be strong damping far from
    the minimum) or when no step lowers chi-square any more (A034). The fit is still returned
    either way so the caller can decide. Amplitudes are
    deliberately NOT constrained positive: fitting a dip (e.g. in a difference
    spectrum) yields a negative amplitude and area.
    """
    y = np.asarray(counts, dtype=float)
    lo = max(0, int(lo))
    hi = min(len(y) - 1, int(hi))
    n_params = 3 * len(peak_channels) + bg_degree + 1
    if hi - lo + 1 <= n_params:
        raise PeakFitError("fit window too small for the requested model")
    # fit in a window-local frame t = channel - x0 CENTERED on the window, so
    # the background's constant and slope columns are decorrelated and well
    # conditioned (t runs -halfwidth..+halfwidth, not ~thousands)
    x0 = (lo + hi) // 2
    ts = np.arange(lo, hi + 1, dtype=float) - x0
    ys = y[lo:hi + 1]
    weights = 1.0 / np.maximum(ys, 1.0)      # Poisson

    nb = bg_degree + 1
    n_peaks = len(peak_channels)
    # starting values: background from the window edges, peaks from the guesses
    edge = max(1, (hi - lo) // 10)
    b_lo = float(np.mean(ys[:edge]))
    b_hi = float(np.mean(ys[-edge:]))
    params = np.zeros(nb + 3 * n_peaks)
    params[0] = 0.5 * (b_lo + b_hi)          # background at the window centre
    if bg_degree >= 1 and (hi - lo) > 0:
        params[1] = (b_hi - b_lo) / (hi - lo)
    sigma0 = max(1.0, (hi - lo) / (4.0 * max(1, n_peaks)))
    for k, pc in enumerate(peak_channels):
        pc_t = float(pc - x0)
        amp_idx = min(max(int(round(pc - lo)), 0), len(ys) - 1)
        bg_here = params[0] + (params[1] * pc_t if bg_degree >= 1 else 0.0)
        amp0 = max(1.0, float(ys[amp_idx]) - bg_here)
        params[nb + 3 * k: nb + 3 * k + 3] = [amp0, pc_t, sigma0]

    width = hi - lo
    sig_max = max(3.0, 2.0 * width)
    mu_lo, mu_hi = -1.5 * width, 1.5 * width   # centred frame

    def chi2_of(p):
        f, _ = _design_gauss(ts, p, n_peaks, bg_deg=bg_degree)
        r = f - ys
        c = float(np.sum(weights * r * r))
        return c if math.isfinite(c) else math.inf

    def sane(p):
        for k in range(n_peaks):
            sig = p[nb + 3 * k + 2]
            mu = p[nb + 3 * k + 1]
            if not (1e-3 < sig < sig_max) or not (mu_lo < mu < mu_hi):
                return False
        return True

    lam = 1.0                     # start well damped: the broad-sigma start is
    chi2 = chi2_of(params)        # nearly degenerate with the background
    converged = False
    improved = False
    small_step = False
    it = 0
    for it in range(1, max_iter + 1):
        f, J = _design_gauss(ts, params, n_peaks, bg_deg=bg_degree)
        r = f - ys
        JtW = J.T * weights
        A = JtW @ J
        g = JtW @ r
        step_ok = False
        for _ in range(16):
            try:
                delta = np.linalg.solve(A + lam * np.diag(np.diag(A)), g)
            except np.linalg.LinAlgError:
                lam *= 10.0
                continue
            trial = params - delta
            if not sane(trial):
                lam *= 10.0
                continue
            new_chi2 = chi2_of(trial)
            if new_chi2 <= chi2:
                step = float(np.max(np.abs(delta) / (1.0 + np.abs(params))))
                # a gain below tol * chi2 is rounding, no improvement
                improved = chi2 - new_chi2 > tol * max(1.0, chi2)
                params = trial
                chi2 = new_chi2
                lam = max(lam / 3.0, 1e-9)
                step_ok = True
                # negligible parameter change - but under strong damping
                # (large lambda after rejected trials) a step is tiny far
                # from the minimum, too: it counts only where the
                # Gauss-Newton step predicts no noticeable decrease at the
                # new point either (A037 Punkt 8)
                small_step = step < tol
                break
            lam *= 10.0
        if step_ok and small_step:
            f, J = _design_gauss(ts, params, n_peaks, bg_deg=bg_degree)
            JtW = J.T * weights
            if _at_minimum(JtW @ J, JtW @ (f - ys), chi2, tol):
                converged = True
        if not converged and (not step_ok or not improved) \
                and _at_minimum(A, g, chi2, tol):
            # no step lowers chi-square any more AND the Gauss-Newton
            # step would not lower it either: LM stands in the minimum
            converged = True
        if converged or not step_ok:
            break

    ndf = max(1, len(ts) - len(params))
    # covariance (J^T W J)^-1, scaled by max(1, chi2/ndf) (A034). With
    # Poisson weights (J^T W J)^-1 already IS the covariance of counting
    # statistics; chi2/ndf > 1 says the data scatter more than that (model
    # or background not quite right) and widens it, as before. chi2/ndf < 1
    # is chance (or a smooth background eating the scatter) and must not
    # make the result more precise than the counts allow -- before, a fit
    # with chi2/ndf = 0.39 claimed +-29 instead of +-46 (17.3.2, 661.7 keV).
    # This is the usual practice of Genie 2000 and HDTV.
    f, J = _design_gauss(ts, params, n_peaks, bg_deg=bg_degree)
    JtWJ = (J.T * weights) @ J
    try:
        cov = np.linalg.inv(JtWJ) * max(1.0, chi2 / ndf)
    except np.linalg.LinAlgError:
        cov = np.full((len(params), len(params)), np.nan)

    peaks = []
    root2pi = math.sqrt(2.0 * math.pi)
    for k in range(n_peaks):
        i = nb + 3 * k
        A_, mu_, sig_ = params[i], params[i + 1], params[i + 2]
        sA = math.sqrt(max(cov[i, i], 0.0))
        sMu = math.sqrt(max(cov[i + 1, i + 1], 0.0))
        sSig = math.sqrt(max(cov[i + 2, i + 2], 0.0))
        area = A_ * sig_ * root2pi
        # area uncertainty via error propagation incl. the A-sigma covariance
        dA, dS = sig_ * root2pi, A_ * root2pi
        var_area = (dA * dA * cov[i, i] + dS * dS * cov[i + 2, i + 2]
                    + 2.0 * dA * dS * cov[i, i + 2])
        peaks.append(GaussPeak(
            centroid=mu_ + x0, centroid_sigma=sMu,   # back to channel frame
            amplitude=A_, amplitude_sigma=sA,
            sigma=sig_, sigma_sigma=sSig,
            fwhm=_FWHM_PER_SIGMA * sig_, fwhm_sigma=_FWHM_PER_SIGMA * sSig,
            area=area, area_sigma=math.sqrt(max(var_area, 0.0))))
    peaks.sort(key=lambda p: p.centroid)
    return PeakFitResult(
        peaks=tuple(peaks), background=tuple(params[:nb]), x_offset=x0,
        chi2=chi2, ndf=ndf, iterations=it, converged=converged,
        lo=lo, hi=hi)
