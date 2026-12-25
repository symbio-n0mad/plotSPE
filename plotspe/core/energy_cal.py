"""Which energy calibration a spectrum is used with — THE one rule (A037).

Plot, preview, ROI analysis, marker, efficiency per channel, csv/xlsx,
Add/Subtract (channelwise warning and energy-aligned), Rebin and the batch
evaluation all ask :func:`resolve` (or :func:`resolve_all` for a list of
spectra). Before A037 the plot path (``driver._resolve_koeff``) and the
Add/Subtract/Rebin path (``spectrum_math.koeff_of_spe``) used two different
rules for the same file, and only the plot path knew the calibration
override of the Calibration dialog.

The rule, for one spectrum in a list (in this order):

1. its **override** (Analysis > Energy calibration… > Apply; the caller
   looks it up and hands it in) — ``(k0, k1, k2)``;
2. its **own** calibration: ``$MCA_CAL`` (``k0 k1`` and ``k2`` when the
   file has a third number, else ``k2 = 0``), else ``$ENER_FIT``
   (``k0 k1``, ``k2 = 0``) — a file that has its own linear calibration
   is linear: it never takes a quadratic term from another file;
3. a file with **no** calibration at all takes the whole calibration of the
   spectrum above it in the list (carry-over, the behaviour of the original
   version) — only where the caller asks for it (``carry_over``; the batch
   evaluation does not: there every spectrum stands for itself);
4. else none: the identity ``(0, 1, 0)`` (channel = energy).

GUI-free; the window's driver and the automation call it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from plotspe.i18n import Msg

#: channel = energy: the calibration of a spectrum that has none
IDENTITY = (0.0, 1.0, 0.0)

#: where a resolved calibration comes from (:attr:`Calibration.source`)
SOURCE_OVERRIDE = "override"
SOURCE_FILE = "file"
SOURCE_CARRIED = "carried"
SOURCE_NONE = "none"


@dataclass(frozen=True)
class Calibration:
    """The calibration one spectrum is used with: ``koeff`` = ``(k0, k1,
    k2)`` as floats, ``source`` one of the ``SOURCE_*`` values."""

    koeff: tuple
    source: str

    @property
    def calibrated(self) -> bool:
        """True unless no calibration exists for this spectrum or any
        spectrum above it (the identity then merely echoes channels)."""
        return self.source != SOURCE_NONE

    @property
    def belongs_to_file(self) -> bool:
        """True when the calibration is this spectrum's own or its
        override — what may be written into a file made from it (Rebin);
        a carried-over one belongs to another spectrum."""
        return self.source in (SOURCE_OVERRIDE, SOURCE_FILE)


def _numbers(text, at_most=3):
    """The leading numbers of a coefficient line (``"1 0.5 0 keV"`` →
    ``[1.0, 0.5, 0.0]``), at most *at_most*; stops at the first token that
    is no finite number."""
    out = []
    for token in str(text).split()[:at_most]:
        try:
            value = float(token)
        except ValueError:
            break
        if not math.isfinite(value):
            break
        out.append(value)
    return out


def own_calibration(spe):
    """The spectrum's own ``(k0, k1, k2)`` from a ``parse_file`` result —
    ``$MCA_CAL`` (``spe[7][1]``) first, then ``$ENER_FIT`` (``spe[6]``) —
    or None when it has neither with at least two numbers. A missing third
    number means a linear calibration: ``k2 = 0``."""
    try:
        nums = _numbers(spe[7][1])
    except (IndexError, TypeError):
        nums = []
    if len(nums) < 2:
        try:
            nums = _numbers(spe[6], at_most=2) if spe[6] is not None else []
        except (IndexError, TypeError):
            nums = []
    if len(nums) < 2:
        return None
    return (nums[0], nums[1], nums[2] if len(nums) > 2 else 0.0)


def override_koeff(coeffs):
    """A stored override (ascending coefficients) as ``(k0, k1, k2)``
    floats, a shorter one padded with 0 — or None for none (missing,
    empty). More than three coefficients with a non-zero cubic (or
    higher) term raise ``ValueError``: the program calculates with at
    most a quadratic calibration and never cuts one silently."""
    if not coeffs:
        return None
    k = [float(c) for c in coeffs]
    if any(c != 0.0 for c in k[3:]):
        raise ValueError(Msg("msg.core.cal.not_applicable",
                             degree=len(k) - 1))
    return tuple((k + [0.0, 0.0, 0.0])[:3])


def resolve(spe, override=None, previous=None):
    """The :class:`Calibration` of one parsed spectrum *spe*.

    *override*: the spectrum's override (any form :func:`override_koeff`
    takes) or None. *previous*: the :class:`Calibration` of the spectrum
    above it in the list — None for the first one or where nothing is
    carried over."""
    k = override_koeff(override)
    if k is not None:
        return Calibration(k, SOURCE_OVERRIDE)
    own = own_calibration(spe)
    if own is not None:
        return Calibration(own, SOURCE_FILE)
    if previous is not None and previous.calibrated:
        return Calibration(tuple(previous.koeff), SOURCE_CARRIED)
    return Calibration(IDENTITY, SOURCE_NONE)


def resolve_all(spectra, overrides=None, carry_over=True):
    """:func:`resolve` over parsed *spectra* in list order: one
    :class:`Calibration` each. *overrides*: one entry per spectrum (None
    = none) or None for no overrides at all. With *carry_over* a spectrum
    without any calibration takes the one above it (rule 3)."""
    spectra = list(spectra)
    if overrides is None:
        overrides = [None] * len(spectra)
    out = []
    previous = None
    for spe, override in zip(spectra, overrides):
        cal = resolve(spe, override, previous if carry_over else None)
        out.append(cal)
        previous = cal
    return out


def koeffs(calibrations):
    """The ``koeff`` of each :class:`Calibration`."""
    return [c.koeff for c in calibrations]
