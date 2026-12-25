"""Presets of the second y axis as a conversion of y1 (A060) — GUI-free.

The two conversions asked for most, without typing a formula: the **count
rate** and the **activity** of the plotted spectrum. Both are a factor,
``f(y) = k·y`` — the exact factor case of :mod:`plotspe.core.axis_transform`
(:class:`~plotspe.core.axis_transform.Y2Scale` ``LINEAR`` with offset 0):

* count rate ``R = N / t_live`` — ``k = 1/t_live``; when y1 already shows
  counts per second (*Divide by livetime*), ``k = 1``;
* activity ``A = R / (ε · I_γ)`` of ONE gamma line — ``k = 1/(ε · I_γ)``,
  times ``1/t_live`` while y1 shows counts; ε drops out when y1 is already
  divided by the efficiency. In Bq, kBq or MBq.

What y1 shows comes from the settings of the FIRST plotted spectrum
(:class:`Y1`); the caller (the driver) reads it, this module only computes.
Every problem — no live time, no usable ε or I_γ — is a
:class:`~plotspe.core.axis_transform.FormulaError` with a message, as for a
factor that cannot be used, so the axis is left out with a note; hints that
do not stop the axis (y1 shows a rate already, other live times, ε
extrapolated) are :attr:`Preset.notes`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from plotspe.core.axis_transform import (ACTIVITY, RATE, FormulaError,
                                         number_of, short_number)
from plotspe.i18n import Msg

#: the presets (values of the config2 key ``y2_mode``, beside A059's modes)
PRESETS = (RATE, ACTIVITY)

#: where ε comes from (``y2_eff_mode``): a number, or the efficiency curve
EFF_NUMBER = "number"
EFF_CURVE = "curve"
EFF_MODES = (EFF_NUMBER, EFF_CURVE)

#: where I_γ comes from (``y2_igamma_mode``): a number, or the nuclide library
IGAMMA_NUMBER = "number"
IGAMMA_LIBRARY = "library"
IGAMMA_MODES = (IGAMMA_NUMBER, IGAMMA_LIBRARY)

#: how a typed I_γ is meant (``y2_igamma_unit``): percent or a fraction
PERCENT = "percent"
FRACTION = "fraction"
IGAMMA_UNITS = (PERCENT, FRACTION)

#: the activity units (``y2_activity_unit``) and their size in Bq
ACTIVITY_UNITS = {"Bq": 1.0, "kBq": 1e3, "MBq": 1e6}


def _choice(value, choices, default):
    if isinstance(value, str) and value.strip() in choices:
        return value.strip()
    return default


def eff_mode_of(value):
    """The stored ``y2_eff_mode``: one of :data:`EFF_MODES`, else a number."""
    return _choice(value, EFF_MODES, EFF_NUMBER)


def igamma_mode_of(value):
    """The stored ``y2_igamma_mode``: one of :data:`IGAMMA_MODES`, else a
    number."""
    return _choice(value, IGAMMA_MODES, IGAMMA_NUMBER)


def igamma_unit_of(value):
    """The stored ``y2_igamma_unit``: one of :data:`IGAMMA_UNITS`, else
    percent."""
    return _choice(value, IGAMMA_UNITS, PERCENT)


def activity_unit_of(value):
    """The stored ``y2_activity_unit``: Bq, kBq or MBq, else Bq."""
    return _choice(value, tuple(ACTIVITY_UNITS), "Bq")


@dataclass(frozen=True)
class Y1:
    """What y1 shows for the first plotted spectrum: its *name* (for the
    notes), its live time in s (None: unknown), *per_second* (the counts
    are divided by the live time) and *efficiency* — how they are divided
    by the efficiency already (a text: the divisor or "curve"), None when
    they are not."""

    name: str
    livetime_s: float | None
    per_second: bool = False
    efficiency: str | None = None


@dataclass(frozen=True)
class Preset:
    """A preset worked out: the factor *k* of ``f(y) = k·y``, the *unit*
    of the axis (``1/s``, ``Bq`` …), *explain* (how k comes about, a
    :class:`Msg`) and *notes* (hints that do not stop the axis)."""

    kind: str
    factor: float
    unit: str
    explain: Msg
    notes: tuple = field(default_factory=tuple)

    def label_msg(self):
        """The automatic axis label: "Count rate [1/s]", "Activity [kBq]"."""
        key = ("msg.core.y2p.label_rate" if self.kind == RATE
               else "msg.core.y2p.label_activity")
        return Msg(key, unit=self.unit)


def igamma_of(text, unit=PERCENT):
    """The emission probability typed as *text*, as a fraction 0 < I ≤ 1:
    *unit* :data:`PERCENT` (``85.1`` = 85.1 %) or :data:`FRACTION`
    (``0.851``). :class:`FormulaError` for anything else."""
    value = number_of(text)
    if igamma_unit_of(unit) == PERCENT:
        value = None if value is None else value / 100.0
        key = "msg.core.y2p.igamma_percent"
    else:
        key = "msg.core.y2p.igamma_fraction"
    if value is None or not 0.0 < value <= 1.0:
        raise FormulaError(Msg(key))
    return value


def igamma_hint(text, unit=PERCENT):
    """A hint for an I_γ typed in percent below 1 (``0.851`` %: meant 85.1 %?)
    — the value is taken all the same (there are lines under 1 %); None
    otherwise."""
    value = number_of(text)
    if igamma_unit_of(unit) != PERCENT or value is None \
            or not 0.0 < value < 1.0:
        return None
    return Msg("msg.core.y2p.igamma_small", p=short_number(value),
               q=short_number(value * 100.0))


def efficiency_of(text):
    """ε typed as *text*: a number 0 < ε ≤ 1, else :class:`FormulaError`."""
    value = number_of(text)
    if value is None or not 0.0 < value <= 1.0:
        raise FormulaError(Msg("msg.core.y2p.efficiency"))
    return value


def _livetime(y1):
    t = y1.livetime_s
    if t is None or not (math.isfinite(t) and t > 0):
        raise FormulaError(Msg("msg.core.y2p.no_livetime", name=y1.name))
    return t


def _livetime_notes(y1, others):
    """The hint that other plotted spectra were measured for another live
    time (the axis holds for the first one), while the factor uses it."""
    t = y1.livetime_s
    differ = [o for o in others
              if o is None or not math.isclose(o, t, rel_tol=1e-9)]
    if not differ:
        return ()
    return (Msg("msg.core.y2p.other_livetimes", name=y1.name,
                t=short_number(t), n=len(differ)),)


def rate(y1, other_livetimes=()):
    """The count-rate preset for y1 (:class:`Y1`): ``k = 1/t_live``, or 1
    when y1 shows counts per second already. *other_livetimes*: those of
    the other plotted spectra (a hint when they differ)."""
    notes = []
    if y1.per_second:
        notes.append(Msg("msg.core.y2p.already_rate"))
        k = 1.0
        explain = Msg("msg.core.y2p.explain_rate_1")
    else:
        t = _livetime(y1)
        k = 1.0 / t
        explain = Msg("msg.core.y2p.explain_rate", t=short_number(t),
                      name=y1.name, k=short_number(k))
        notes.extend(_livetime_notes(y1, other_livetimes))
    if y1.efficiency is not None:
        notes.append(Msg("msg.core.y2p.rate_per_eff"))
    return Preset(RATE, k, "1/s", explain, tuple(notes))


def activity(y1, efficiency, igamma, unit="Bq", other_livetimes=(),
             notes=()):
    """The activity preset for y1 (:class:`Y1`) and one gamma line:
    ``k = 1/(ε·I_γ)`` [·1/t_live while y1 shows counts] in *unit* (Bq, kBq,
    MBq). *efficiency* ε (0 < ε ≤ 1; not used — may be None — when y1 is
    divided by the efficiency already), *igamma* I_γ as a fraction (0 < I ≤
    1, :func:`igamma_of`). *notes*: hints of the caller (ε extrapolated)."""
    unit = activity_unit_of(unit)
    notes = list(notes)
    parts = []
    k = 1.0
    if not y1.per_second:
        t = _livetime(y1)
        k /= t
        parts.append(short_number(t) + " s")
        notes.extend(_livetime_notes(y1, other_livetimes))
    if y1.efficiency is None:
        if efficiency is None or not (0.0 < efficiency <= 1.0):
            raise FormulaError(Msg("msg.core.y2p.efficiency"))
        k /= efficiency
        parts.append("ε " + short_number(efficiency))
    else:
        notes.append(Msg("msg.core.y2p.eff_already", name=y1.name))
    if igamma is None or not (0.0 < igamma <= 1.0):
        raise FormulaError(Msg("msg.core.y2p.igamma_percent"))
    k /= igamma
    parts.append("I_γ " + short_number(igamma))
    k /= ACTIVITY_UNITS[unit]
    formula = "y / (" + " · ".join(parts) + ")"
    if unit != "Bq":
        formula += " / " + short_number(ACTIVITY_UNITS[unit])
    explain = Msg("msg.core.y2p.explain_activity", formula=formula,
                  k=short_number(k), unit=unit)
    return Preset(ACTIVITY, k, unit, explain, tuple(notes))
