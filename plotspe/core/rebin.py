"""Energy-domain resampling and channel rebinning — pure NumPy.

:func:`resample_by_energy` redistributes a spectrum's counts from its own
energy calibration onto a target grid by energy overlap, conserving total
counts. It is the basis of calibration-aware add/subtract: two spectra taken
at different gains are first put on a common energy grid before their channels
are combined.

:func:`rebin` sums groups of adjacent channels; :func:`rebin_calibration`
transforms a quadratic energy calibration so a rebinned channel keeps its
energy.

Both assume a monotonically increasing channel->energy map over the range
(k1 > 0, the normal case); a non-monotonic calibration raises ``ValueError``.
"""

from __future__ import annotations

import numpy as np


def _poly(ch, koeff):
    """E(ch) = k0 + k1*ch + k2*ch^2 for scalar or array ``ch``."""
    k0, k1, k2 = (float(koeff[0]), float(koeff[1]),
                  float(koeff[2]) if len(koeff) > 2 else 0.0)
    ch = np.asarray(ch, dtype=float)
    return k0 + k1 * ch + k2 * ch * ch


def _channel_edges(n, koeff):
    """Energies at the ``n+1`` channel boundaries (-0.5 .. n-0.5)."""
    return _poly(np.arange(n + 1, dtype=float) - 0.5, koeff)


def resample_by_energy(counts, koeff_src, koeff_ref, n_out):
    """Redistribute ``counts`` (source spectrum with calibration ``koeff_src``)
    onto ``n_out`` channels of the ``koeff_ref`` grid, integrating the source
    over each output channel's energy range (partial bins included).

    Counts are conserved for the overlapping energy range: counts whose energy
    falls outside the target grid are dropped (correctly). Returns a list of
    ``n_out`` floats. Raises ``ValueError`` for a non-monotonic calibration.
    """
    counts = np.asarray(counts, dtype=float)
    n_src = counts.size
    src_e = _channel_edges(n_src, koeff_src)
    out_e = _channel_edges(n_out, koeff_ref)
    if np.any(np.diff(src_e) <= 0) or np.any(np.diff(out_e) <= 0):
        raise ValueError("resample_by_energy needs monotonic increasing energy")
    # cumulative counts as a function of energy (uniform density within a bin):
    # integral over [a, b] = interp(b) - interp(a) on the (edge, cumulative) map
    cum = np.concatenate([[0.0], np.cumsum(counts)])
    cum_at = np.interp(out_e, src_e, cum)          # clamps outside the source
    return list(np.diff(cum_at))


def rebin(counts, factor):
    """Sum every ``factor`` adjacent channels. Trailing channels that do not
    fill a full group are dropped. Returns a list of ``len(counts)//factor``
    values."""
    factor = int(factor)
    if factor < 1:
        raise ValueError("rebin factor must be >= 1")
    counts = np.asarray(counts, dtype=float)
    m = counts.size // factor
    if m == 0:
        return []
    return list(counts[:m * factor].reshape(m, factor).sum(axis=1))


def rebin_calibration(koeff, factor):
    """The energy calibration for a spectrum rebinned by ``factor``, so channel
    ``j`` of the result has the energy of the centre of old channels
    ``[j*factor, (j+1)*factor-1]``. Returns a ``(k0, k1, k2)`` triple.

    Old channel = ``factor*j + b`` with ``b = (factor-1)/2``; substituting into
    ``k0 + k1*ch + k2*ch^2`` and collecting in ``j`` gives the new coefficients.
    """
    factor = int(factor)
    k0, k1, k2 = (float(koeff[0]), float(koeff[1]),
                  float(koeff[2]) if len(koeff) > 2 else 0.0)
    a = float(factor)
    b = (factor - 1) / 2.0
    return (k0 + k1 * b + k2 * b * b,
            a * (k1 + 2.0 * k2 * b),
            k2 * a * a)
