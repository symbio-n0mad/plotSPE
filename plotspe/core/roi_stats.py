"""ROI statistics for Maestro/GammaVision gamma spectra (pure, GUI-free).

Conventions and formulas
------------------------
The background and gross-area definitions follow the ROI convention of
ORTEC MAESTRO (MAESTRO v7 Software User's Manual, ORTEC part A65-B32,
Section 4.3.5.1 "Calculation", Eqs. (17)-(18)); the straight-line
background method goes back to D. F. Covell, Anal. Chem. 31 (1959) 1785.

An ROI spans the channels ``lo .. hi`` inclusive, ``w = hi - lo + 1``
channels wide. ``n`` background (edge) channels are taken at each end of
the ROI, *inside* it; ``n`` defaults to :data:`EDGE_CHANNELS` (3,
Maestro's default) and is shrunk to ``max(1, min(n, w // 2))`` for short
ROIs so both edge windows fit into the ROI.

With ``C_i`` the counts in channel ``i``:

Gross area (manual Eq. 18)::

    G = sum(C_i for i in lo..hi)

Background (manual Eq. 17) — a straight line from the average of the
first ``n`` channels to the average of the last ``n`` channels of the
ROI, integrated over the full ROI width::

    S_lo = sum(C_i for i in lo..lo+n-1)          # low edge window
    S_hi = sum(C_i for i in hi-n+1..hi)          # high edge window
    B    = (S_lo + S_hi) * w / (2*n)
         = w * (S_lo/n + S_hi/n) / 2             # trapezoid of the two averages

Net area::

    N = G - B

``N`` is deliberately NOT clamped at 0: a negative net area means the
ROI interior lies below the straight line through its edges, which is
real information (e.g. an ROI sitting in a dip or on a Compton edge).

Net-area uncertainty — exact Poisson error propagation of ``N = G - B``.
Because the edge windows are part of the gross sum, ``G`` and ``B`` are
correlated; splitting ``G`` into the interior sum ``M = G - S_lo - S_hi``
(independent of the edge sums) and writing ``f = w / (2*n)`` gives::

    N        = M + (1 - f) * (S_lo + S_hi)
    var(N)   = M + (1 - f)**2 * (S_lo + S_hi)    # var(X) = X for Poisson X
    sigma(N) = sqrt(max(var(N), 0))

The variance is clamped at 0: spectra containing negative counts (e.g. a
subtracted spectrum saved with "keep negatives") can drive the Poisson
variance estimate negative, where the Poisson model does not apply anyway.

For ``w == 1`` the two edge windows are the same single channel and
``N`` is identically 0, so ``sigma`` is 0. Note the difference to the
classic Covell/textbook expression ``var = G + B*w/(2n)``, which assumes
background windows *outside* the summed region: the ``(1 - f)**2`` term
is the covariance-corrected version for Maestro's inside-the-ROI edge
windows. (Maestro's own Peak Info popup reports a net area over the
*interior* channels only, manual Eqs. (19)-(21); this module keeps the
full-width ``G - B`` convention that plotSPE's "ROI raw count" feature
is based on.)

Centroid — net-weighted mean channel of the background-subtracted
profile ``y_i = C_i - b_i``. The background line ``b`` passes through
the two edge-window averages, anchored at the midpoint fractional
channels ``lo + (n-1)/2`` and ``hi - (n-1)/2`` of the windows (the
manual's "midpoint fractional channel"); by symmetry ``sum(b_i) == B``::

    centroid = sum(i * y_i) / sum(y_i)           if N > 0
             = sum(i * C_i) / sum(C_i)           if N <= 0 (gross-weighted)
             = (lo + hi) / 2                     if additionally G == 0

FWHM — full width at half maximum of the background-subtracted profile,
linearly interpolated (the manual's "reported widths are linearly
interpolated between the background-subtracted channels"; no Gaussian
fit here). With ``p`` the channel of the profile maximum ``y_max``: walk
outward from ``p`` to the first channel whose ``y`` drops below
``y_max / 2`` on each side and interpolate the half-maximum crossing
between that channel and its inward neighbour. ``None`` when there is no
clean peak: ``y_max <= 0``, or either side never falls below the half
maximum inside the ROI.

Energy calibration — Maestro's quadratic mapping ``E(x) = k0 + k1*x +
k2*x**2`` (channel -> keV). Range limits and centroid map pointwise; the
FWHM in keV is ``E(x_right) - E(x_left)`` evaluated at the two
half-maximum crossings (exact under a quadratic calibration, unlike the
small-slope approximation ``k1 * fwhm_ch``).

Count rate — ``net_rate = N / livetime`` (1/s), ``None`` when the
livetime is missing or not positive. No efficiency correction is applied
anywhere in this module; all values are raw-count statistics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

EDGE_CHANNELS = 3


@dataclass(frozen=True)
class RoiStats:
    """Statistics of one ROI, as defined in the module docstring. ``lo``/``hi``
    are the analyzed (clipped) channel limits and ``edge_channels`` the
    effective ``n``; the keV fields are None without calibration
    coefficients, ``fwhm_*`` is None without a clean peak and ``net_rate``
    is None without a positive livetime."""

    lo: int
    hi: int
    edge_channels: int
    gross: float
    background: float
    net: float
    net_sigma: float
    centroid_ch: float
    fwhm_ch: float | None
    net_rate: float | None
    lo_kev: float | None
    hi_kev: float | None
    centroid_kev: float | None
    fwhm_kev: float | None


def channel_to_kev(channel, koeff):
    """Energy at (fractional) ``channel`` for calibration coefficients
    ``koeff = (k0, k1, k2)``, given as numbers or the strings the driver
    resolves from ``parse_file``: ``E = k0 + k1*ch + k2*ch**2``."""
    k0, k1, k2 = (float(k) for k in koeff)
    x = float(channel)
    return k0 + k1 * x + k2 * x * x


def roi_span_x(lo, hi, koeff, channels):
    """The x range a ROI lo..hi (inclusive channels) covers in the plot
    (A019): channel k occupies [k-1/2, k+1/2], in the energy plot
    [E(k-1/2), E(k+1/2)] — so ``(x(lo-1/2), x(hi+1/2))``; a 1-channel ROI
    has the full channel width."""
    if channels:
        return lo - 0.5, hi + 0.5
    return channel_to_kev(lo - 0.5, koeff), channel_to_kev(hi + 0.5, koeff)


def _background_profile(region, n, avg_lo, avg_hi):
    """Per-channel straight-line background over ``region`` (index 0 =
    ROI ``lo``), anchored at the midpoint fractional channels of the two
    edge windows. Constant when the anchors coincide (single-channel ROI)."""
    w = len(region)
    x_lo = (n - 1) / 2.0
    x_hi = (w - 1) - (n - 1) / 2.0
    if x_hi == x_lo:
        return [(avg_lo + avg_hi) / 2.0] * w
    slope = (avg_hi - avg_lo) / (x_hi - x_lo)
    return [avg_lo + slope * (i - x_lo) for i in range(w)]


def _centroid(region, profile, lo, net, gross):
    """Weighted mean channel: net-weighted, falling back to gross-weighted
    for non-positive net areas, and to the ROI midpoint for an all-zero ROI."""
    if net > 0:
        weights = profile
        total = sum(profile)
    elif gross > 0:
        weights = region
        total = gross
    else:
        return lo + (len(region) - 1) / 2.0
    return sum((lo + i) * y for i, y in enumerate(weights)) / total


def _half_max_crossings(profile, lo):
    """``(x_left, x_right)`` half-maximum crossings of the background-
    subtracted profile in fractional channels, or None without a clean peak."""
    peak = max(range(len(profile)), key=profile.__getitem__)
    y_max = profile[peak]
    if y_max <= 0:
        return None
    half = y_max / 2.0

    x_left = None
    for i in range(peak - 1, -1, -1):
        if profile[i] < half:
            x_left = (lo + i) + (half - profile[i]) / (profile[i + 1] - profile[i])
            break
    if x_left is None:
        return None

    x_right = None
    for j in range(peak + 1, len(profile)):
        if profile[j] < half:
            x_right = (lo + j) - (half - profile[j]) / (profile[j - 1] - profile[j])
            break
    if x_right is None:
        return None
    return x_left, x_right


def analyze_roi(counts, lo, hi, koeff=None, livetime=None,
                edge_channels=EDGE_CHANNELS):
    """Compute the statistics of one ROI over ``counts``.

    Parameters
    ----------
    counts : sequence of numbers or numeric strings
        Channel contents from channel 0 upward (``parse_file(...)[9]``).
    lo, hi : int
        ROI channel limits, inclusive; clipped to the counts range.
    koeff : (k0, k1, k2) of numbers/strings, or None
        Energy-calibration coefficients; None leaves every keV field None.
    livetime : number or None
        Live time in seconds for ``net_rate``; None or <= 0 leaves it None.
    edge_channels : int
        Background points per ROI edge (default :data:`EDGE_CHANNELS`),
        shrunk to fit short ROIs as described in the module docstring.

    Returns a :class:`RoiStats`, or None when the clipped ROI is empty
    (no counts, or no overlap between ``lo..hi`` and the counts range).
    """
    lo = max(int(lo), 0)
    hi = min(int(hi), len(counts) - 1)
    if len(counts) == 0 or lo > hi:
        return None
    w = hi - lo + 1
    n = max(1, min(int(edge_channels), w // 2))

    region = [float(c) for c in counts[lo:hi + 1]]
    gross = sum(region)
    s_lo = sum(region[:n])
    s_hi = sum(region[-n:])
    avg_lo = s_lo / n
    avg_hi = s_hi / n
    background = w * (avg_lo + avg_hi) / 2.0
    net = gross - background

    if w == 1:
        net_sigma = 0.0
    else:
        f = w / (2.0 * n)
        interior = gross - s_lo - s_hi
        var = interior + (1.0 - f) ** 2 * (s_lo + s_hi)
        net_sigma = math.sqrt(max(var, 0.0))

    profile = [c - b for c, b in
               zip(region, _background_profile(region, n, avg_lo, avg_hi))]
    centroid = _centroid(region, profile, lo, net, gross)
    crossings = _half_max_crossings(profile, lo)
    fwhm = crossings[1] - crossings[0] if crossings else None

    try:
        lt = float(livetime) if livetime is not None else 0.0
    except (TypeError, ValueError):
        lt = 0.0
    net_rate = net / lt if lt > 0 else None

    lo_kev = hi_kev = centroid_kev = fwhm_kev = None
    if koeff is not None:
        lo_kev = channel_to_kev(lo, koeff)
        hi_kev = channel_to_kev(hi, koeff)
        centroid_kev = channel_to_kev(centroid, koeff)
        if crossings:
            fwhm_kev = (channel_to_kev(crossings[1], koeff)
                        - channel_to_kev(crossings[0], koeff))

    return RoiStats(
        lo=lo, hi=hi, edge_channels=n,
        gross=gross, background=background, net=net, net_sigma=net_sigma,
        centroid_ch=centroid, fwhm_ch=fwhm, net_rate=net_rate,
        lo_kev=lo_kev, hi_kev=hi_kev,
        centroid_kev=centroid_kev, fwhm_kev=fwhm_kev,
    )
