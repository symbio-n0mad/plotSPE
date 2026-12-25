"""Excel export of one spectrum as a self-contained workbook of FORMULAS
(pure, GUI-free; openpyxl is imported only when a workbook is written).

Nothing in the workbook is a number the program computed, except the raw
data (channel numbers, counts) and the input quantities (live/real time,
energy calibration, efficiency, ROI limits, edge channels). Every derived
value is an Excel formula that references cells or defined names of the
same workbook, so the user can change e.g. the energy calibration or the
efficiency in Excel and every dependent value recalculates. The workbook
asks for a full recalculation on load (``fullCalcOnLoad``) — Excel obeys,
LibreOffice Calc does not by default (for .xlsx it shows stored results, and
openpyxl stores none — it cannot write a cached value next to a formula,
checked with openpyxl 3.1.5: ``<f>…</f><v></v>``); the Info sheet and the
README tell the user to recalculate there (Ctrl+Shift+F9, or the option
"Recalculation on File Load: Always"; A010 punkt 26). A program that only
reads stored values sees the results after the file was opened,
recalculated and saved once.

Sheets
------
``Parameters``  one labelled cell per quantity, each with a defined name
                (column "Name"); the cells that feed formulas are inputs
                (yellow). Sections are separated, so later blocks can be
                appended below (:class:`_ParamSheet`).
``Spectrum``    one row per channel: Channel (value), Energy, Counts
                (value), Efficiency, Counts/eps, Rate, Corrected rate and
                the helper Channel*Counts (for the ROI centroid).
``ROIs``        one row per ROI (file ROIs, then user ROIs): lo/hi are
                inputs, every statistic is a formula over the Spectrum sheet.
``Info``        what can be edited, conventions, program version, time.

Formulas — the program's rules, cell by cell
--------------------------------------------
Energy (``core.roi_stats.channel_to_kev``)::

    E = Cal_K0 + Cal_K1*ch + Cal_K2*ch^2

Efficiency of a channel (A004, ``gui_modern.driver.efficiency_divisors``):
scalar mode the divisor ``EffDivisor = IF(ISNUMBER(Eff),IF(Eff>0,Eff,1),1)``
(a divisor that is no positive number counts as 1); curve mode
``ln eps = sum B_i (ln E)^i`` (``core.efficiency``), evaluated only for
``E > 0`` inside ``Eff_Emin..Eff_Emax`` — elsewhere the neutral 1::

    IF(EffMode="curve",
       IF(AND(E>0,E>=Eff_Emin,E<=Eff_Emax),EXP(Eff_B0+Eff_B1*LN(E)+..),1),
       EffDivisor)

Outside the validity range (A062, config2 ``eff_outside`` other than "raw"):
the Spectrum sheet follows the program's rule
(``core.efficiency.channel_efficiency``) — Parameters gets ``EffOutside``
("extrapolate", "raw", "hide") and the plausible range of an extrapolated
eps ``Eff_XMin..Eff_XMax`` (the program's bounds of this curve,
``core.efficiency.plausible_bounds``) as inputs; the helper column J holds
``ln eps``, column D the divisor (:func:`channel_efficiency_formula`: empty
where the channel has no value, the extrapolated curve tested in ln space),
E and G stay empty there, and column I "Efficiency note" says
"extrapolated"/"empty". With "raw" the workbook is the one before A062.
The ROI efficiency at the centroid (column L) keeps the formula above.

ROI statistics (``core.roi_stats.analyze_roi``, conventions in its module
docstring): limits clipped to ``0..Channels-1``, ``w = hi-lo+1``,
``n = MAX(1,MIN(EdgeChannels,INT(w/2)))``, Gross/edge sums as SUMIFS over
the channel column, ``B = w*(S_lo/n+S_hi/n)/2``, ``N = G-B``,
``sigma = SQRT(MAX(G-S_lo-S_hi+(1-w/(2n))^2*(S_lo+S_hi),0))`` (0 for
``w = 1``), the net-weighted centroid in closed form (the background line
through the two edge-window averages is symmetric about the ROI centre
``m``, so ``sum ch*b = B*m + slope*w*(w^2-1)/12`` with
``slope = (S_hi/n-S_lo/n)/(w-n)``), Net rate = N/LiveTime, eps at the
centroid energy, Net/eps and sigma/eps. An ROI without channels (outside
the spectrum) shows empty cells instead of an error value.

Decay correction (A008, ``core.decay``) — only for ROIs with a stored
nuclide assignment; without any the workbook is exactly the A007 one.
Parameters gets ``TargetTime`` (input) below the other sections and
``MeasStart`` (the start of the measurement: the user's timestamp, else
``$DATE_MEA``) becomes an input. Both are Excel date/time values (serial
days), so the time difference in seconds is ``(TargetTime-MeasStart)*86400``.
ROIs gets per assigned ROI: Nuclide, T1/2 [s] and p_gamma (fraction) and
the line energy as inputs, eps at the line energy (the efficiency formula
above, or the value the user entered for the line), and::

    lambda   = LN(2)/T
    factor   = x/(1-EXP(-x)),  x = lambda*RealTime
               (for x <= 1e-4 the series 1 + x/2 + x^2/12: Excel has no
               EXPM1, and 1-EXP(-x) loses digits for small x)
    R_start  = Net/LiveTime*factor
    R_target = R_start*EXP(-lambda*(TargetTime-MeasStart)*86400)
    A        = R/(eps*p_gamma)

An activity is empty when eps is the neutral 1 of the efficiency formula
(efficiency unknown: scalar 1, outside the curve — an eps the user entered
counts as known, also 1), p_gamma is unknown or Net <= 0; a target rate is
empty without both times or when its exponent exceeds
``core.decay.MAX_EXPONENT`` (700, as in the dialog). Every product that
could overflow is tested in ln space first (``ln`` of the largest double,
709.782712893383…): what cannot be represented is an empty cell, never #NUM! — the
same verdict as ``core.decay``. A half-life below
``core.decay.MIN_HALF_LIFE`` gives empty cells.

Functions used: IF, AND, ISNUMBER, EXP, LN, MAX, MIN, INT, SQRT, SUMIFS,
COUNT — all in the language-neutral file form (English names, comma).
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from datetime import datetime

from plotspe.core.decay import MAX_EXPONENT, MIN_HALF_LIFE

# ln of the largest double (1.797e308): a product whose ln exceeds it cannot
# be represented — the formulas test that in ln space instead of letting
# Excel answer #NUM! (same verdict as core.decay, which checks
# isfinite). ln(DBL_MAX) = 709.78271289338399…, written to 15 digits and
# rounded DOWN, so no value the test lets through overflows (A012: before
# 709.78 left a 0.3 % band at the end of the range empty)
LN_MAX = "709.782712893383"
from plotspe.core.roi_stats import EDGE_CHANNELS
from plotspe.core.fsutil import output_error

# sheet names (referenced by the defined names)
PARAMS, SPECTRUM, ROIS, INFO = "Parameters", "Spectrum", "ROIs", "Info"

# first data row of Spectrum and ROIs (row 1 = column heads)
FIRST_ROW = 2

_INPUT_FILL = "FFF2CC"     # light yellow: editable input
_HEAD_FILL = "D9E1F2"      # light blue: column heads / section titles


@dataclass(frozen=True)
class XlsxEfficiency:
    """The efficiency a spectrum is exported with. ``mode`` "scalar"
    (divide by ``scalar``) or "curve" (``ln eps = sum coeffs[i] (ln E)^i``,
    valid ``e_min_kev..e_max_kev``; ``scalar`` is the row's divisor, used
    when the mode cell is switched to "scalar" in Excel)."""

    mode: str = "scalar"
    scalar: float = 1.0
    coeffs: tuple = ()
    e_min_kev: float | None = None
    e_max_kev: float | None = None
    #: the rule outside the validity range (A062, config2 ``eff_outside``):
    #: "raw" — the workbook exactly as before A062 —, "extrapolate", "hide"
    outside: str = "raw"

    @property
    def has_curve(self):
        return self.mode == "curve" and len(self.coeffs) > 0

    @property
    def rules_outside(self):
        """True when the Spectrum sheet carries the rule outside the range
        (A062): a curve and a rule other than "raw"."""
        return self.has_curve and self.outside != "raw"


@dataclass(frozen=True)
class XlsxNuclide:
    """The nuclide line an ROI is assigned to (A008): half-life in seconds,
    emission probability as a fraction (None: unknown), line energy in keV
    (None: the ROI's centroid energy is used) and an efficiency the user
    entered for the line (None: the spectrum's own, at the line energy)."""

    name: str
    half_life_s: float
    p_gamma: float | None = None
    energy_kev: float | None = None
    efficiency: float | None = None


@dataclass
class XlsxSpectrum:
    """Everything one workbook is made of — plain values, no GUI state.
    ``rois`` is a list of ``(kind, lo, hi)`` with kind "file" or "user".
    ``decay`` maps an index into ``rois`` to its :class:`XlsxNuclide`
    (A008); with any, ``target_time`` (datetime or None) is the target of
    the decay correction and ``measured`` the start of the measurement
    (``measured_note`` says where it comes from)."""

    source: str
    counts: list
    live_time: float
    real_time: float
    koeff: tuple = (0.0, 1.0, 0.0)
    efficiency: XlsxEfficiency = field(default_factory=XlsxEfficiency)
    rois: list = field(default_factory=list)
    spec_id: str | None = None
    measured: object = None          # datetime, or the raw text, or None
    edge_channels: int = EDGE_CHANNELS
    notes: list = field(default_factory=list)
    decay: dict = field(default_factory=dict)
    target_time: object = None
    measured_note: str | None = None
    #: where the nuclide data of the decay columns come from (A025: NucDB
    #: version + the source of each library line), one text per entry
    nuclide_sources: list = field(default_factory=list)


# --------------------------------------------------------------------------- #
# from a parsed .spe (plotspe.core.spe.parse_file) to plain values
# --------------------------------------------------------------------------- #
def _number(text):
    """A count / time as int when it is integral, else float."""
    value = float(text)
    return int(value) if value.is_integer() else value


def header_value(spe, key):
    """The line after ``$<key>:`` in the header of a parsed .spe, or None."""
    lines = spe[10] if len(spe) > 10 and spe[10] else []
    tag = "$%s:" % key
    for i, line in enumerate(lines):
        if line.strip() == tag and i + 1 < len(lines):
            return lines[i + 1].strip()
    return None


def measurement_start(text):
    """Maestro's ``$DATE_MEA`` (``mm/dd/yyyy hh:mm:ss``) as a datetime, or
    the text itself when it does not read as that (None stays None)."""
    if not text:
        return None
    for fmt in ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y"):
        try:
            return datetime.strptime(text.strip(), fmt)
        except ValueError:
            continue
    return text


def spectrum_from_spe(spe, koeff, efficiency, rois, notes=()):
    """An :class:`XlsxSpectrum` from a ``parse_file`` result and what the
    caller resolved (calibration, efficiency, ROIs)."""
    times = (spe[2] or "0 0").split()
    live = _number(times[0]) if times else 0
    real = _number(times[1]) if len(times) > 1 else 0
    return XlsxSpectrum(
        source=spe[0], counts=[_number(c) for c in spe[9]],
        live_time=live, real_time=real,
        koeff=tuple(float(k) for k in koeff), efficiency=efficiency,
        rois=list(rois), spec_id=header_value(spe, "SPEC_ID"),
        measured=measurement_start(header_value(spe, "DATE_MEA")),
        notes=list(notes))


# --------------------------------------------------------------------------- #
# formulas
# --------------------------------------------------------------------------- #
def energy_formula(channel_ref):
    return "Cal_K0+Cal_K1*{0}+Cal_K2*{0}^2".format(channel_ref)


def efficiency_formula(energy_ref, eff):
    """The divisor at the energy in ``energy_ref`` (module docstring)."""
    if not eff.has_curve:
        return "EffDivisor"
    terms = ["Eff_B0"]
    for i in range(1, len(eff.coeffs)):
        terms.append("Eff_B%d*LN(%s)%s" % (i, energy_ref,
                                           "" if i == 1 else "^%d" % i))
    curve = ("IF(AND({e}>0,{e}>=Eff_Emin,{e}<=Eff_Emax),EXP({poly}),1)"
             .format(e=energy_ref, poly="+".join(terms)))
    return 'IF(EffMode="curve",%s,EffDivisor)' % curve


def log_efficiency_formula(energy_ref, eff):
    """``ln eps`` of the curve at the energy in *energy_ref*, "" for E <= 0 —
    the helper column of the Spectrum sheet (A062)."""
    terms = ["Eff_B0"]
    for i in range(1, len(eff.coeffs)):
        terms.append("Eff_B%d*LN(%s)%s" % (i, energy_ref,
                                           "" if i == 1 else "^%d" % i))
    return 'IF({e}>0,{poly},"")'.format(e=energy_ref, poly="+".join(terms))


def channel_efficiency_formula(energy_ref, ln_ref):
    """The divisor of a Spectrum channel with the rule outside the curve's
    range (A062, ``core.efficiency.channel_efficiency``): *energy_ref* the
    energy, *ln_ref* its ``ln eps`` (:func:`log_efficiency_formula`).
    Inside ``Eff_Emin..Eff_Emax`` the curve; outside with ``EffOutside``
    "extrapolate" the extrapolated curve when it lies within
    ``Eff_XMin..Eff_XMax`` (tested in ln space), else empty; "hide" empty;
    "raw" 1 (the counts stay). E <= 0 and a value that cannot be
    represented: empty (1 with "raw")."""
    blank = 'IF(EffOutside="raw",1,"")'
    inside = ("IF(AND({l}<={m},{l}>=-{m}),EXP({l}),{b})"
              .format(l=ln_ref, m=LN_MAX, b=blank))
    outside = ('IF(EffOutside="extrapolate",IF(AND({l}>=LN(Eff_XMin),'
               '{l}<=LN(Eff_XMax)),EXP({l}),""),{b})'
               .format(l=ln_ref, b=blank))
    curve = ('IF({l}="",{b},IF(AND({e}>=Eff_Emin,{e}<=Eff_Emax),{i},{o}))'
             .format(l=ln_ref, e=energy_ref, b=blank, i=inside, o=outside))
    return 'IF(EffMode="curve",%s,EffDivisor)' % curve


def efficiency_mark_formula(energy_ref, eff_ref):
    """The marking of a Spectrum channel (A062): "extrapolated" where the
    divisor *eff_ref* is the extrapolated curve, "empty" where the channel
    has no value, "raw" outside the range with the rule "raw", else ""."""
    return ('IF(EffMode="curve",IF({d}="","empty",IF(AND({e}>=Eff_Emin,'
            '{e}<=Eff_Emax),"",IF(EffOutside="extrapolate","extrapolated",'
            '"raw"))),"")'.format(d=eff_ref, e=energy_ref))


# --------------------------------------------------------------------------- #
# workbook
# --------------------------------------------------------------------------- #
class _Styles:
    def __init__(self):
        from openpyxl.styles import Font, PatternFill
        self.bold = Font(bold=True)
        self.title = Font(bold=True, size=13)
        self.input = PatternFill("solid", fgColor=_INPUT_FILL)
        self.head = PatternFill("solid", fgColor=_HEAD_FILL)


class _ParamSheet:
    """The Parameters sheet: sections of labelled, named cells. Columns:
    A quantity, B value, C unit/note, D defined name. ``add`` returns the
    absolute address of the value cell; new sections append below."""

    def __init__(self, wb, ws, styles):
        self.wb, self.ws, self.st = wb, ws, styles
        ws["A1"] = "plotSPE - spectrum parameters"
        ws["A1"].font = styles.title
        ws["A2"] = "Yellow cells are inputs: change them and every dependent value is recalculated."
        self.row = 3

    def section(self, title):
        self.row += 1
        for col, text in zip("ABCD", (title, "Value", "Unit / note", "Name")):
            cell = self.ws["%s%d" % (col, self.row)]
            cell.value = text
            cell.font = self.st.bold
            cell.fill = self.st.head
        self.row += 1

    def add(self, label, name, value, note="", is_input=False, fmt=None,
            text=False):
        """*text*: *value* is plain text from the file (``$SPEC_ID``, the
        path, an unreadable ``$DATE_MEA``) — stored as a string even when it
        starts with ``=`` (openpyxl would write it as a formula; A010
        punkt 26)."""
        from openpyxl.workbook.defined_name import DefinedName
        r = self.row
        ws = self.ws
        ws["A%d" % r] = label
        cell = ws["B%d" % r]
        cell.value = value
        if text and isinstance(value, str):
            cell.data_type = "s"
        if is_input:
            cell.fill = self.st.input
        if fmt:
            cell.number_format = fmt
        ws["C%d" % r] = note
        ws["D%d" % r] = name
        ref = "%s!$B$%d" % (PARAMS, r)
        self.wb.defined_names[name] = DefinedName(name, attr_text=ref)
        self.row += 1
        return ref


def _define(wb, name, ref):
    from openpyxl.workbook.defined_name import DefinedName
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


def _parameters(wb, ws, spec, st):
    p = _ParamSheet(wb, ws, st)
    eff = spec.efficiency
    p.section("Measurement")
    p.add("File", "File", spec.source, text=True)
    p.add("$SPEC_ID", "SpecID", spec.spec_id or "", text=True)
    measured = spec.measured
    note = ("from $DATE_MEA" if isinstance(measured, datetime) else
            "$DATE_MEA (not readable as a date)" if measured else "")
    if spec.decay and spec.measured_note:
        note = spec.measured_note
    p.add("Measurement start", "MeasStart",
          measured if measured is not None else "", note,
          is_input=bool(spec.decay),
          fmt="yyyy-mm-dd hh:mm:ss" if isinstance(measured, datetime) else None,
          text=True)
    p.add("Live time", "LiveTime", spec.live_time, "s", is_input=True)
    p.add("Real time", "RealTime", spec.real_time, "s", is_input=True)
    if spec.live_time > spec.real_time:
        # a live time longer than the real time (faulty file): the dead
        # time is shown as 0, not negative (A051); the rates keep the times
        p.add("Dead time", "DeadTimePct",
              '=IF(RealTime>0,MAX(0,100*(RealTime-LiveTime)/RealTime),"")',
              "% of the real time (formula); live time > real time: "
              "shown as 0", fmt="0.000")
    else:
        p.add("Dead time", "DeadTimePct",
              '=IF(RealTime>0,100*(RealTime-LiveTime)/RealTime,"")',
              "% of the real time (formula)", fmt="0.000")
    p.add("Channels", "Channels", "=COUNT(Spec_Channel)",
          "number of channels (formula)")

    p.section("Energy calibration  E = K0 + K1*ch + K2*ch^2")
    for i, k in enumerate(spec.koeff):
        p.add("K%d" % i, "Cal_K%d" % i, float(k),
              ("keV", "keV per channel", "keV per channel^2")[i], is_input=True)

    p.section("Efficiency")
    if eff.has_curve:
        p.add("Mode", "EffMode", "curve",
              'type "curve" or "scalar"', is_input=True)
    else:
        p.add("Mode", "EffMode", "scalar", "this spectrum has no efficiency curve")
    p.add("Efficiency (scalar)", "Eff", eff.scalar,
          "divisor of the counts in scalar mode", is_input=True)
    p.add("Divisor used (scalar)", "EffDivisor",
          "=IF(ISNUMBER(Eff),IF(Eff>0,Eff,1),1)",
          "a value that is no positive number counts as 1 (formula)")
    if eff.has_curve:
        for i, b in enumerate(eff.coeffs):
            p.add("B%d" % i, "Eff_B%d" % i, float(b),
                  "ln eps = sum B_i (ln E)^i" if i == 0 else "", is_input=True)
        p.add("Valid from", "Eff_Emin", float(eff.e_min_kev), "keV", is_input=True)
        if eff.rules_outside:
            from plotspe.core.efficiency import (
                EXTRAPOLATION_ABOVE, EXTRAPOLATION_BELOW, EffCurve,
                plausible_bounds)
            bounds = plausible_bounds(EffCurve(
                coeffs=tuple(float(b) for b in eff.coeffs), covariance=(),
                chi2=0.0, ndf=0, e_min_kev=float(eff.e_min_kev),
                e_max_kev=float(eff.e_max_kev))) or (1.0, 0.0)
            p.add("Valid to", "Eff_Emax", float(eff.e_max_kev),
                  "keV; outside: the rule below", is_input=True)
            p.add("Outside the range", "EffOutside", eff.outside,
                  'type "extrapolate" (the curve, marked), "raw" (eps = 1, '
                  'counts stay) or "hide" (empty)', is_input=True)
            p.add("Extrapolated from", "Eff_XMin", bounds[0],
                  "an extrapolated eps below this: empty (the program: the "
                  "smallest eps of the curve in its range / %g)"
                  % EXTRAPOLATION_BELOW, is_input=True)
            p.add("Extrapolated to", "Eff_XMax", bounds[1],
                  "an extrapolated eps above this: empty (the program: the "
                  "largest eps in the range x %g, at most 1)"
                  % EXTRAPOLATION_ABOVE, is_input=True)
        else:
            p.add("Valid to", "Eff_Emax", float(eff.e_max_kev),
                  "keV; outside, eps = 1 (counts stay)", is_input=True)

    p.section("ROI analysis")
    p.add("Edge channels", "EdgeChannels", int(spec.edge_channels),
          "background channels at each ROI end (Maestro default 3)", is_input=True)

    if spec.decay:
        target = spec.target_time
        p.section("Decay correction (ROIs with a nuclide)")
        p.add("Target time", "TargetTime",
              target if target is not None else "",
              "date/time of the 'at target' rates and activities (ROIs sheet)",
              is_input=True,
              fmt="yyyy-mm-dd hh:mm:ss" if isinstance(target, datetime) else None)

    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 46
    ws.column_dimensions["D"].width = 14
    return p


_SPECTRUM_HEADS = [
    ("Channel", 9, None), ("Energy [keV]", 14, "0.000"), ("Counts", 11, None),
    ("Efficiency", 13, "0.000000"), ("Counts/eff", 14, "0.0000"),
    ("Rate [1/s]", 14, "0.000000"), ("Corrected rate [1/s]", 20, "0.000000"),
    ("Channel*Counts (helper)", 22, None),
]

# column letter -> defined name of the column range
_SPECTRUM_NAMES = {"A": "Spec_Channel", "B": "Spec_Energy", "C": "Spec_Counts",
                   "D": "Spec_Eff", "E": "Spec_CountsEff",
                   "H": "Spec_ChCounts"}


#: the columns of the rule outside the curve's range (A062): the marking
#: and the helper ln eps
_SPECTRUM_RULE_HEADS = [
    ("Efficiency note", 15, None), ("ln eps (helper)", 15, "0.000000"),
]


def _spectrum(wb, ws, spec, st):
    eff = spec.efficiency
    heads = _SPECTRUM_HEADS + (_SPECTRUM_RULE_HEADS if eff.rules_outside
                               else [])
    for col, (head, width, _fmt) in zip("ABCDEFGHIJ", heads):
        cell = ws["%s1" % col]
        cell.value = head
        cell.font = st.bold
        cell.fill = st.head
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    fmts = [h[2] for h in heads]
    for i, counts in enumerate(spec.counts):
        r = FIRST_ROW + i
        a, b, c, d, e, j = ("%s%d" % (col, r) for col in "ABCDEJ")
        if eff.rules_outside:
            # A062: a channel without a value is empty in D, E and G; I
            # marks it, J holds ln eps
            values = (
                i,
                "=" + energy_formula(a),
                counts,
                "=" + channel_efficiency_formula(b, j),
                '=IF(%s="","",%s/%s)' % (d, c, d),
                '=IF(LiveTime>0,%s/LiveTime,"")' % c,
                '=IF(LiveTime>0,IF(%s="","",%s/LiveTime),"")' % (e, e),
                "=%s*%s" % (a, c),
                "=" + efficiency_mark_formula(b, d),
                "=" + log_efficiency_formula(b, eff),
            )
        else:
            values = (
                i,
                "=" + energy_formula(a),
                counts,
                "=" + efficiency_formula(b, eff),
                "=%s/%s" % (c, d),
                '=IF(LiveTime>0,%s/LiveTime,"")' % c,
                '=IF(LiveTime>0,%s/LiveTime,"")' % e,
                "=%s*%s" % (a, c),
            )
        for k, value in enumerate(values):
            cell = ws.cell(row=r, column=k + 1, value=value)
            if fmts[k]:
                cell.number_format = fmts[k]
    last = FIRST_ROW + max(len(spec.counts), 1) - 1
    for col, name in _SPECTRUM_NAMES.items():
        _define(wb, name, "%s!$%s$%d:$%s$%d" % (SPECTRUM, col, FIRST_ROW, col, last))


# ROIs sheet: (column, head, width, number format, formula template). The
# template is formatted with the row's cell addresses by column letter
# (``{C}`` = lo, ``{Q}`` = width, ...) and ``{eff}`` = eps at the centroid.
_ROI_COLUMNS = [
    ("A", "Source", 8, None, None),
    ("B", "No.", 5, None, None),
    ("C", "lo (channel)", 12, None, None),
    ("D", "hi (channel)", 12, None, None),
    ("E", "Gross", 12, "0", '=IF({Q}<1,"",SUMIFS(Spec_Counts,Spec_Channel,">="&{O},Spec_Channel,"<="&{P}))'),
    ("F", "Background", 12, "0.00", '=IF({Q}<1,"",{Q}*({S}/{R}+{T}/{R})/2)'),
    ("G", "Net", 12, "0.00", '=IF({Q}<1,"",{E}-{F})'),
    ("H", "sigma(Net)", 12, "0.00", '=IF({Q}<1,"",IF({Q}=1,0,SQRT(MAX({E}-{S}-{T}+(1-{Q}/(2*{R}))^2*({S}+{T}),0))))'),
    ("I", "Net rate [1/s]", 14, "0.000000", '=IF({Q}<1,"",IF(LiveTime>0,{G}/LiveTime,""))'),
    ("J", "Centroid [ch]", 13, "0.000", '=IF({Q}<1,"",IF({G}>0,({U}-{F}*({O}+{P})/2-{V}*{Q}*({Q}^2-1)/12)/{G},IF({E}>0,{U}/{E},({O}+{P})/2)))'),
    ("K", "Centroid [keV]", 14, "0.000", '=IF({Q}<1,"",' + energy_formula("{J}") + ')'),
    ("L", "Efficiency", 12, "0.000000", '=IF({Q}<1,"",{eff})'),
    ("M", "Net/eff", 13, "0.00", '=IF({Q}<1,"",{G}/{L})'),
    ("N", "sigma/eff", 13, "0.00", '=IF({Q}<1,"",{H}/{L})'),
    # helpers
    ("O", "lo used", 9, None, "=MAX(INT({C}),0)"),
    ("P", "hi used", 9, None, "=MIN(INT({D}),Channels-1)"),
    ("Q", "width w", 9, None, "={P}-{O}+1"),
    ("R", "edge n", 9, None, '=IF({Q}<1,"",MAX(1,MIN(INT(EdgeChannels),INT({Q}/2))))'),
    ("S", "S_lo", 10, None, '=IF({Q}<1,"",SUMIFS(Spec_Counts,Spec_Channel,">="&{O},Spec_Channel,"<="&{O}+{R}-1))'),
    ("T", "S_hi", 10, None, '=IF({Q}<1,"",SUMIFS(Spec_Counts,Spec_Channel,">="&{P}-{R}+1,Spec_Channel,"<="&{P}))'),
    ("U", "sum ch*C", 12, None, '=IF({Q}<1,"",SUMIFS(Spec_ChCounts,Spec_Channel,">="&{O},Spec_Channel,"<="&{P}))'),
    ("V", "bkg slope", 12, "0.0000", '=IF({Q}<1,"",IF({Q}>{R},({T}/{R}-{S}/{R})/({Q}-{R}),0))'),
]


# Decay columns of the ROIs sheet (A008), only for ROIs with a nuclide.
_DECAY_COLUMNS = [
    ("W", "Nuclide", 12, None, None),
    ("X", "T1/2 [s]", 14, "0.000E+00", None),
    ("Y", "p_gamma", 10, "0.0000", None),
    ("Z", "Line [keV]", 11, "0.000", None),
    ("AA", "eps (line)", 12, "0.000000", None),
    ("AB", "lambda [1/s]", 13, "0.000E+00",
     '=IF(ISNUMBER({X}),IF({X}>={minhl},LN(2)/{X},""),"")'),
    ("AC", "Decay factor", 12, "0.000000",
     '=IF(AND(ISNUMBER({AB}),RealTime>0),IF(LN({AB})+LN(RealTime)>{lnmax},"",'
     'IF({AB}*RealTime>0.0001,'
     '{AB}*RealTime/(1-EXP(-{AB}*RealTime)),'
     '1+{AB}*RealTime/2+({AB}*RealTime)^2/12)),"")'),
    ("AD", "Rate at start [1/s]", 18, "0.000000",
     '=IF(AND(ISNUMBER({AC}),ISNUMBER({G})),IF(LiveTime>0,IF({G}=0,0,'
     'IF(LN(MAX({G},-{G}))-LN(LiveTime)+LN({AC})>{lnmax},"",'
     '{G}/LiveTime*{AC})),""),"")'),
    ("AE", "Rate at target [1/s]", 19, "0.000000",
     '=IF(AND(ISNUMBER({AD}),ISNUMBER(MeasStart),ISNUMBER(TargetTime)),'
     'IF(-{AB}*(TargetTime-MeasStart)*86400>{maxexp},"",IF({AD}=0,0,'
     'IF(LN(MAX({AD},-{AD}))-{AB}*(TargetTime-MeasStart)*86400>{lnmax},"",'
     '{AD}*EXP(-{AB}*(TargetTime-MeasStart)*86400)))),"")'),
    ("AF", "Activity at start [Bq]", 20, "0.000",
     '=IF(AND(ISNUMBER({AD}),ISNUMBER({AA}),ISNUMBER({Y})),'
     'IF(AND({AA}>0,{known}{Y}>0,{AA}*{Y}>0,{G}>0),IF({AD}=0,0,'
     'IF(LN({AD})-LN({AA}*{Y})>{lnmax},"",{AD}/({AA}*{Y}))),""),"")'),
    ("AG", "Activity at target [Bq]", 21, "0.000",
     '=IF(AND(ISNUMBER({AE}),ISNUMBER({AA}),ISNUMBER({Y})),'
     'IF(AND({AA}>0,{known}{Y}>0,{AA}*{Y}>0,{G}>0),IF({AE}=0,0,'
     'IF(LN({AE})-LN({AA}*{Y})>{lnmax},"",{AE}/({AA}*{Y}))),""),"")'),
]


def _decay_cells(ws, refs, nuclide, spec, st):
    """The decay columns of one ROI row with a nuclide (inputs yellow).
    ``{known}``: a formula efficiency of exactly 1 is the neutral "unknown";
    an efficiency the user ENTERED is known whatever its value (also 1, as
    in the decay dialog). p_gamma is written to 12 significant digits
    (80.1 % / 100 is 0.8009999999999999 in binary)."""
    ws[refs["W"]] = nuclide.name
    known = "" if nuclide.efficiency is not None else "%s<>1," % refs["AA"]
    refs = dict(refs, known=known, maxexp="%g" % MAX_EXPONENT,
                minhl="%g" % MIN_HALF_LIFE, lnmax=LN_MAX)
    inputs = [("X", float(nuclide.half_life_s)),
              ("Y", "" if nuclide.p_gamma is None
               else float("%.12g" % nuclide.p_gamma))]
    if nuclide.energy_kev is None:
        ws[refs["Z"]] = "=" + refs["K"]          # no line energy: the centroid's
    else:
        inputs.append(("Z", float(nuclide.energy_kev)))
    if nuclide.efficiency is not None:
        inputs.append(("AA", float(nuclide.efficiency)))
    else:
        ws[refs["AA"]] = '=IF(ISNUMBER({Z}),{eff},"")'.format(
            Z=refs["Z"], eff=efficiency_formula(refs["Z"], spec.efficiency))
    for col, value in inputs:
        ws[refs[col]] = value
        ws[refs[col]].fill = st.input
    for col, _head, _width, fmt, tpl in _DECAY_COLUMNS:
        if tpl is not None:
            ws[refs[col]] = tpl.format(**refs)
        if fmt:
            ws[refs[col]].number_format = fmt


def _rois(wb, ws, spec, st):
    columns = _ROI_COLUMNS + (_DECAY_COLUMNS if spec.decay else [])
    for col, head, width, _fmt, _tpl in columns:
        cell = ws["%s1" % col]
        cell.value = head
        cell.font = st.bold
        cell.fill = st.head
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "E2"
    counter = {}
    for i, (kind, lo, hi) in enumerate(spec.rois):
        r = FIRST_ROW + i
        refs = {col: "%s%d" % (col, r) for col, *_ in columns}
        refs["eff"] = efficiency_formula(refs["K"], spec.efficiency)
        counter[kind] = counter.get(kind, 0) + 1
        ws[refs["A"]] = kind
        ws[refs["B"]] = counter[kind]
        for col, value in (("C", int(lo)), ("D", int(hi))):
            ws[refs[col]] = value
            ws[refs[col]].fill = st.input
        for col, _head, _width, fmt, tpl in _ROI_COLUMNS:
            if tpl is None:
                continue
            cell = ws[refs[col]]
            cell.value = tpl.format(**refs)
            if fmt:
                cell.number_format = fmt
        if i in spec.decay:
            _decay_cells(ws, refs, spec.decay[i], spec, st)


def _info(ws, spec, st, version, when):
    eff = spec.efficiency
    lines = [
        ("plotSPE - Excel export with formulas", st.title),
        ("", None),
        ("Source: %s" % spec.source, None),
        ("Program: plotSPE %s" % version, None),
        ("Exported: %s" % when.strftime("%Y-%m-%d %H:%M:%S"), None),
        ("", None),
        ("What you can edit", st.bold),
        ("Yellow cells are inputs. Every other value is an Excel formula and "
         "recalculates when an input changes:", None),
        ("- Parameters: live/real time, energy calibration K0..K2, efficiency "
         "(scalar%s), edge channels." % (", mode, curve coefficients B0..Bn and "
                                         "validity range" if eff.has_curve else ""), None),
        ("- ROIs: the limits lo/hi of each ROI (add a row by copying one).", None),
        ("- Spectrum: the counts are raw data (editable as well).", None),
        ("", None),
        ("Conventions", st.bold),
        ("- Energy E = K0 + K1*ch + K2*ch^2 (keV). The calibration is the one "
         "plotSPE plots with (calibration override included).", None),
        (("- Efficiency: scalar mode divides by Eff (a value that is no positive "
          "number counts as 1). Curve mode: ln eps = sum B_i (ln E)^i inside the "
          "validity range; outside it the rule EffOutside: \"extrapolate\" the "
          "curve beyond its range while eps stays within Eff_XMin..Eff_XMax "
          "(else the channel is empty), \"hide\" empty, \"raw\" eps = 1 "
          "(counts stay). E <= 0: empty (raw: 1). The Spectrum column "
          "\"Efficiency note\" marks extrapolated and empty channels.")
         if eff.rules_outside else
         ("- Efficiency: scalar mode divides by Eff (a value that is no positive "
          "number counts as 1). Curve mode: ln eps = sum B_i (ln E)^i, only for "
          "E > 0 inside the validity range; elsewhere eps = 1 (counts stay)."),
         None),
        ("- ROI statistics as in plotSPE's ROI analysis (Maestro convention): "
         "straight-line background through the averages of n edge channels "
         "inside the ROI at each end, Net = Gross - Background (not clamped), "
         "sigma by Poisson propagation, net-weighted centroid; Net/eff with eps "
         "at the centroid energy. The FWHM is not part of the workbook.", None),
        ("- Rates divide by the live time (empty for a live time <= 0).", None),
        ("", None),
        ("Note", st.bold),
        ("The file stores formulas only. Excel computes the values when the "
         "workbook is opened (full recalculation on load).", None),
        ("LibreOffice Calc does NOT recalculate on opening by default: press "
         "Ctrl+Shift+F9 (recalculate hard) after opening, or set Tools > "
         "Options > LibreOffice Calc > Formula > Recalculation on File Load > "
         "Excel 2007 and newer: Always recalculate.", None),
        ("A program that only reads stored values sees them after the "
         "workbook was opened, recalculated and saved once.", None),
    ]
    if spec.decay:
        lines[-5:-5] = [          # before the Note section
            ("- Decay correction (ROIs with a nuclide, columns W..AG): "
             "R_start = Net/LiveTime * lambda*RealTime/(1-EXP(-lambda*RealTime)) "
             "with lambda = LN(2)/T1/2 (constant live fraction assumed), "
             "R_target = R_start*EXP(-lambda*(TargetTime-MeasStart)*86400), "
             "activity = R/(eps*p_gamma) with eps at the line energy; empty when "
             "the efficiency is unknown (the neutral 1), p_gamma is unknown or "
             "Net <= 0. MeasStart and TargetTime are date/time inputs on "
             "Parameters (local time of the measuring computer, no time zone).",
             None)]
        lines[-5:-5] = [("- " + text, None)
                        for text in getattr(spec, "nuclide_sources", ())]
    for note in spec.notes:
        lines.append(("- " + note, None))
    for i, (text, font) in enumerate(lines, start=1):
        cell = ws.cell(row=i, column=1, value=text)
        if font is not None:
            cell.font = font
    ws.column_dimensions["A"].width = 120


def build_workbook(spec, version=None, when=None):
    """The openpyxl ``Workbook`` for one :class:`XlsxSpectrum`."""
    from openpyxl import Workbook
    if version is None:
        from plotspe import __version__ as version
    when = when or datetime.now()
    st = _Styles()
    wb = Workbook()
    params = wb.active
    params.title = PARAMS
    _parameters(wb, params, spec, st)
    _spectrum(wb, wb.create_sheet(SPECTRUM), spec, st)
    _rois(wb, wb.create_sheet(ROIS), spec, st)
    _info(wb.create_sheet(INFO), spec, st, version, when)
    wb.calculation.fullCalcOnLoad = True
    return wb


def save_workbook(wb, path):
    """Save *wb* to *path* without ever leaving a half-written file: it is
    written to a temporary file in the same folder and moved into place;
    on any error the temporary file is removed and the error raised."""
    folder = os.path.dirname(os.path.abspath(path))
    # created with open(..., "xb"), not tempfile.mkstemp: mkstemp makes the
    # file 0600, and os.replace kept that — on macOS/Linux the workbook was
    # readable by its owner only. Now the permissions are those of any
    # newly created file (umask), like configfile.write_json_atomic (A010)
    tmp = None
    for _ in range(100):
        candidate = os.path.join(folder, ".~plotspe-%s.xlsx.part"
                                 % secrets.token_hex(6))
        try:
            with open(candidate, "xb"):
                pass
        except FileExistsError:
            continue
        except OSError as exc:
            raise output_error(exc, path) from exc
        tmp = candidate
        break
    if tmp is None:
        raise output_error(FileExistsError("no free temporary name"), path)
    try:
        wb.save(tmp)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return path


def write_spectrum_workbook(spec, path, version=None, when=None):
    """Build and save the workbook of *spec* at *path* (returned)."""
    return save_workbook(build_workbook(spec, version=version, when=when), path)
