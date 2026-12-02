"""Batch evaluation of peaks and ROIs over many spectra (A023; pure, GUI-free).

Two ways to say what is evaluated (:attr:`EvalSettings.mode`):

``"peaks"``
    The user names target energies (keV) and a tolerance. Per spectrum and
    target ``E`` the peak search (:func:`plotspe.core.peaks.find_peaks`) runs
    with the expected FWHM; its candidates inside ``[E - tol, E + tol]``
    (converted to channels with the file's calibration) are evaluated, and the
    one whose energy is closest to ``E`` is reported (a tie: the larger net
    area). Evaluated means: a Gaussian fit (:func:`fit_gaussians`, linear
    background, neighbouring candidates in the fit window fitted together) for
    centroid, FWHM and fit area, and the raw ROI statistics
    (:func:`plotspe.core.roi_stats.analyze_roi`) over the evaluation window
    around the centroid — gross, background, net +- sigma, rates.

``"rois"``
    Every ROI stored in the file (``$ROI``, merged like the plot does) gets
    one row with the raw ROI statistics, followed by one sub-row per peak the
    search finds inside the ROI, all found peaks of the ROI fitted together.

Nothing here raises for a bad spectrum: every problem becomes a row with a
status (:data:`STATUS_*`) and a note, so a batch over a folder always
yields a complete table. The definitions (how gross/net/sigma/rates are
computed) are in ``docs/DEVGUIDE.md``, "Batch-Auswertung: Definitionen (A023)".

The evaluation window of a peak (peak mode): the peak region
``centroid +- width_fwhm * FWHM`` (at least ``min_side_channels`` per side;
the FWHM is the fitted one, the expected one when the fit failed), widened
by ``edge_channels`` on each side — those outer channels are the background
edge windows of ``analyze_roi`` (Maestro's convention puts them INSIDE the
ROI, so they must lie outside the peak region, else the peak's own tails
would be taken as background).
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field, fields, replace
from datetime import datetime

from plotspe.core.peaks import PeakFitError, find_peaks, fit_gaussians
from plotspe.core.roi_stats import EDGE_CHANNELS, analyze_roi
from plotspe.core.units import channel_to_energy, energy_to_channel
from plotspe.i18n import Msg

MODE_PEAKS = "peaks"
MODE_ROIS = "rois"
MODES = (MODE_PEAKS, MODE_ROIS)

# row kinds (EvalRow.mode)
ROW_PEAK = "peak"
ROW_ROI = "roi"
ROW_ROI_PEAK = "roi peak"

STATUS_OK = "ok"
STATUS_NOT_FOUND = "not found"
STATUS_FIT_FAILED = "fit failed"
STATUS_NO_CALIBRATION = "no calibration"
STATUS_NO_ROIS = "no ROIs"
STATUS_UNREADABLE = "unreadable"
STATUS_EMPTY_ROI = "empty ROI"
STATUS_ERROR = "error"
#: a .chn without an energy calibration in peak mode (A024 Punkt 6b): its
#: "energies" would be channel numbers — one row per spectrum, nothing
#: evaluated
STATUS_UNCALIBRATED = "uncalibrated - skipped"

#: expected FWHM default (keV): an HPGe detector of the usual class has
#: 1.0-1.4 keV at 122 keV, 1.3-1.6 keV at 662 keV and 1.7-2.1 keV at
#: 1332 keV; 2 keV is on the safe (broad) side over the whole range.
DEFAULT_FWHM_KEV = 2.0
#: tolerance default (keV): 1.5-2 FWHM. The real spectra of the lab show
#: calibration drifts up to 2.6 keV at 1461 keV (K-40); the closest
#: candidate wins, so a neighbouring line is taken only when the right one
#: is missing.
DEFAULT_TOLERANCE_KEV = 3.0
DEFAULT_THRESHOLD = 3.0
DEFAULT_WIDTH_FWHM = 1.5
DEFAULT_MIN_SIDE = 3
#: expected FWHM in channels when the spectrum has no calibration (ROI
#: mode): the default of ``find_peaks``
UNCALIBRATED_FWHM_CH = 4.0
#: half width of the fit window in expected FWHMs (+-3 FWHM = +-7 sigma:
#: the whole peak plus enough background on both sides for the linear term)
FIT_HALF_WIDTH_FWHM = 3.0
#: a fitted FWHM outside this factor range of the expected one is no
#: usable fit of the searched peak (fitted noise or a merged multiplet)
FIT_FWHM_RANGE = (0.2, 5.0)
FIT_MAX_ITER = 100
#: a ROI sub-row whose fit area is below this many sigma says so
SIGNIFICANCE_SIGMA = 3.0
#: two candidates whose distances to the target agree to this many decimals
#: (keV) are a tie — then the larger net area wins
TIE_DECIMALS = 6


# --------------------------------------------------------------------------- #
# settings
# --------------------------------------------------------------------------- #
def _positive(value, what):
    """*value* as a positive float; *what* is the catalogue key of its
    name (A041: the error is a :class:`Msg`)."""
    value = float(value)
    if not (math.isfinite(value) and value > 0.0):
        raise ValueError(Msg("msg.core.batch.not_positive", what=Msg(what),
                             value=repr(value)))
    return value


@dataclass(frozen=True)
class EvalSettings:
    """What a batch evaluation does. ``tolerance_kev`` is one number for all
    targets or one per target (same length as ``energies_kev``).
    Construction normalises (numbers to float, lists to tuples) and raises
    ``ValueError`` for an invalid value; :meth:`from_dict` is the tolerant
    reader for stored settings."""

    mode: str = MODE_PEAKS
    energies_kev: tuple = ()
    tolerance_kev: object = DEFAULT_TOLERANCE_KEV
    fwhm_kev: float = DEFAULT_FWHM_KEV
    threshold: float = DEFAULT_THRESHOLD
    width_fwhm: float = DEFAULT_WIDTH_FWHM
    min_side_channels: int = DEFAULT_MIN_SIDE
    edge_channels: int = EDGE_CHANNELS

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(Msg("msg.core.batch.bad_mode", modes=str(MODES),
                                 value=repr(self.mode)))
        energies = tuple(float(e) for e in self.energies_kev)
        for e in energies:
            if not math.isfinite(e):
                raise ValueError(Msg("msg.core.batch.energy_nan",
                                     value=repr(e)))
        set_ = object.__setattr__
        set_(self, "energies_kev", energies)
        tol = self.tolerance_kev
        if isinstance(tol, (list, tuple)):
            tol = tuple(_positive(t, "msg.core.batch.what_tolerance")
                        for t in tol)
            if len(tol) != len(energies):
                raise ValueError(Msg("msg.core.batch.tolerance_count",
                                     tolerances=len(tol),
                                     energies=len(energies)))
        else:
            tol = _positive(tol, "msg.core.batch.what_tolerance")
        set_(self, "tolerance_kev", tol)
        set_(self, "fwhm_kev", _positive(self.fwhm_kev,
                                         "msg.core.batch.what_fwhm"))
        set_(self, "threshold", _positive(self.threshold,
                                          "msg.core.batch.what_threshold"))
        set_(self, "width_fwhm", _positive(self.width_fwhm,
                                           "msg.core.batch.what_width"))
        for name in ("min_side_channels", "edge_channels"):
            value = getattr(self, name)
            if isinstance(value, bool) or int(value) != value or int(value) < 1:
                raise ValueError(Msg("msg.core.batch.not_whole", name=name,
                                     value=repr(value)))
            set_(self, name, int(value))

    def tolerance_for(self, index):
        """The tolerance (keV) of target number *index*."""
        tol = self.tolerance_kev
        return tol[index] if isinstance(tol, tuple) else tol

    def to_dict(self):
        """A JSON-ready dict (lists, numbers, text) — :meth:`from_dict`
        reads it back to an equal object."""
        out = {}
        for f in fields(self):
            value = getattr(self, f.name)
            out[f.name] = list(value) if isinstance(value, tuple) else value
        return out

    @classmethod
    def from_dict(cls, data):
        """Settings from a stored dict. Tolerant: unknown keys are ignored,
        a missing or invalid value falls back to its default (a config file
        written by hand must not stop the program). Per-target tolerances
        that do not match the energies fall back to the default as well."""
        if not isinstance(data, dict):
            return cls()
        kwargs = {}
        for f in fields(cls):
            if f.name not in data:
                continue
            value = data[f.name]
            try:
                cls(**{f.name: value})          # validate this field alone
            except (TypeError, ValueError):
                if f.name != "tolerance_kev":
                    continue
            kwargs[f.name] = value
        try:
            return cls(**kwargs)
        except (TypeError, ValueError):
            kwargs.pop("tolerance_kev", None)
            try:
                return cls(**kwargs)
            except (TypeError, ValueError):
                return cls()

    def describe(self):
        """``(label, value text)`` pairs for the parameter block of the
        outputs (text head, xlsx sheet "Parameters")."""
        def num(v):
            return "%g" % v
        tol = self.tolerance_kev
        rows = [("Mode", self.mode)]
        if self.mode == MODE_PEAKS:
            rows.append(("Target energies [keV]",
                         ", ".join(num(e) for e in self.energies_kev) or "-"))
            rows.append(("Tolerance [keV]",
                         ", ".join(num(t) for t in tol)
                         if isinstance(tol, tuple) else num(tol)))
        rows += [
            ("Expected FWHM [keV]", num(self.fwhm_kev)),
            ("Significance threshold", num(self.threshold)),
            ("Evaluation width", "+-%s FWHM around the centroid, at least %d "
             "channels per side" % (num(self.width_fwhm), self.min_side_channels)),
            ("Background edge channels", "%d per side" % self.edge_channels),
        ]
        return rows


# --------------------------------------------------------------------------- #
# one spectrum, as the evaluation needs it
# --------------------------------------------------------------------------- #
@dataclass
class SpectrumData:
    """Counts and metadata of one spectrum. ``koeff`` is the float triple
    ``(k0, k1, k2)`` or None (no usable calibration); ``rois`` the merged
    file ROIs as ``(lo, hi)``; times None when unknown."""

    path: str
    counts: list
    koeff: tuple | None = None
    live_time: float | None = None
    real_time: float | None = None
    start: datetime | None = None
    rois: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    #: True for a .chn without an energy calibration of its own (shown with
    #: E = channel, A026): ``koeff`` is None then (A024 Punkt 6b)
    uncalibrated: bool = False

    @property
    def name(self):
        return os.path.basename(self.path)


def usable_calibration(koeff, n_channels):
    """*koeff* as floats when it maps the channels ``0..n-1`` strictly
    increasing onto energies (invertible), else None."""
    if koeff is None:
        return None
    try:
        k = tuple(float(c) for c in koeff)
    except (TypeError, ValueError):
        return None
    if len(k) != 3 or not all(math.isfinite(c) for c in k):
        return None
    last = max(n_channels - 1, 0)
    if k[1] <= 0.0 and k[2] == 0.0:
        return None
    if k[1] <= 0.0 or k[1] + 2.0 * k[2] * last <= 0.0:
        return None
    return k


def load_spectrum(path, override=None):
    """:class:`SpectrumData` of the ``.spe``/``.chn`` at *path*. Raises
    ``ValueError`` (or ``OSError``) with the reason when it is no
    readable spectrum.

    The calibration follows the one rule of :mod:`plotspe.core.energy_cal`
    without carry-over (in a batch every spectrum stands for itself):
    *override* (the spectrum's calibration override, A037) first, then the
    file's own ``$MCA_CAL``/``$ENER_FIT`` (a linear one with k2 = 0)."""
    from plotspe.core import chn, energy_cal
    from plotspe.core.decay import DecayError, spectrum_times
    from plotspe.core.fsutil import read_text_lines
    from plotspe.core.roi import find_roi, parse_and_merge_intervals
    from plotspe.core.spe import parse_file

    lines = read_text_lines(path)
    spe = parse_file(path, lines)
    if spe is None:
        raise ValueError("not readable as a spectrum")
    try:
        counts = [float(c) for c in spe[9]]
    except (TypeError, ValueError):
        raise ValueError("the counts are not numbers") from None
    if not counts:
        raise ValueError("the spectrum has no channels")
    data = SpectrumData(path=path, counts=counts)
    cal = energy_cal.resolve(spe, override)
    raw = cal.koeff if cal.calibrated else None
    if cal.source != energy_cal.SOURCE_OVERRIDE and \
            chn.has_energy_calibration(path) is False:
        # the "calibration" of an uncalibrated .chn is E = channel (A024
        # Punkt 6b): no keV from it
        data.uncalibrated = True
        raw = None
    data.koeff = usable_calibration(raw, len(counts))
    if raw is not None and data.koeff is None:
        data.notes.append("calibration %s is not increasing over the "
                          "spectrum" % " ".join("%g" % k for k in raw))
    try:
        times = spectrum_times(spe)
        data.live_time, data.real_time, data.start = (
            times.live_time, times.real_time, times.start)
    except DecayError:
        data.notes.append("no live/real time ($MEAS_TIM)")
    try:
        data.rois = [tuple(int(v) for v in iv.split())
                     for iv in parse_and_merge_intervals(
                         find_roi(path, lines, strict=True))]
    except (ValueError, TypeError):
        data.notes.append("the $ROI block is not readable")
        data.rois = []
    return data


# --------------------------------------------------------------------------- #
# result rows
# --------------------------------------------------------------------------- #
@dataclass
class EvalRow:
    """One line of the result table. Energies in keV, positions in
    (fractional) channels, counts raw, rates per second of live time;
    None = empty (not defined for this row)."""

    file: str
    path: str
    mode: str
    status: str = STATUS_OK
    note: str = ""
    target_kev: float | None = None
    tolerance_kev: float | None = None
    roi_index: int | None = None          # 1-based number of the file ROI
    peak_index: int | None = None         # 1-based number of the peak in its ROI
    lo: int | None = None
    hi: int | None = None
    lo_kev: float | None = None
    hi_kev: float | None = None
    centroid_ch: float | None = None
    centroid_kev: float | None = None
    deviation_kev: float | None = None
    fwhm_ch: float | None = None
    fwhm_kev: float | None = None
    gross: float | None = None
    background: float | None = None
    net: float | None = None
    net_sigma: float | None = None
    fit_area: float | None = None
    fit_area_sigma: float | None = None
    gross_rate: float | None = None
    gross_rate_sigma: float | None = None
    net_rate: float | None = None
    net_rate_sigma: float | None = None
    fit_rate: float | None = None
    fit_rate_sigma: float | None = None
    live_time: float | None = None
    real_time: float | None = None
    start: datetime | None = None

    def add_note(self, text):
        self.note = "%s; %s" % (self.note, text) if self.note else text


def _new_row(data, mode, **kw):
    return EvalRow(file=data.name, path=data.path, mode=mode,
                   live_time=data.live_time, real_time=data.real_time,
                   start=data.start, **kw)


def _live(data):
    lt = data.live_time
    return lt if lt is not None and math.isfinite(lt) and lt > 0 else None


def _set_roi_values(row, stats, live):
    """The raw ROI statistics of *stats* into *row* (unchanged values of
    ``analyze_roi``) and the rates derived from them."""
    row.lo, row.hi = stats.lo, stats.hi
    row.lo_kev, row.hi_kev = stats.lo_kev, stats.hi_kev
    row.gross, row.background = stats.gross, stats.background
    row.net, row.net_sigma = stats.net, stats.net_sigma
    if live is not None:
        row.gross_rate = stats.gross / live
        row.gross_rate_sigma = math.sqrt(max(stats.gross, 0.0)) / live
        row.net_rate = stats.net / live
        row.net_rate_sigma = stats.net_sigma / live


def _set_fit_values(row, peak, koeff, live):
    """Centroid, FWHM and area of a fitted :class:`GaussPeak` into *row*."""
    centroid, fwhm = float(peak.centroid), float(peak.fwhm)
    area, area_sigma = float(peak.area), float(peak.area_sigma)
    row.centroid_ch, row.fwhm_ch = centroid, fwhm
    row.fit_area, row.fit_area_sigma = area, area_sigma
    if koeff is not None:
        row.centroid_kev = channel_to_energy(koeff, centroid)
        half = fwhm / 2.0
        row.fwhm_kev = (channel_to_energy(koeff, centroid + half)
                        - channel_to_energy(koeff, centroid - half))
    if live is not None:
        row.fit_rate = area / live
        row.fit_rate_sigma = area_sigma / live


def _fwhm_channels(koeff, energy_kev, fwhm_kev):
    """The expected FWHM in channels at *energy_kev*: ``fwhm_kev`` divided
    by the calibration's slope there."""
    ch = energy_to_channel(koeff, energy_kev)
    slope = koeff[1] + 2.0 * koeff[2] * (ch if ch is not None else 0.0)
    return fwhm_kev / slope if slope > 0 else UNCALIBRATED_FWHM_CH


def _fit_problem(result, lo, hi, expected_fwhm, peaks=None):
    """Why *result* (a :class:`PeakFitResult`) is no usable fit, or None.

    ``converged`` False alone is no failure: ``fit_gaussians`` also reports
    it when LM gets stuck before ``max_iter`` (a fit standing in the
    minimum says converged since A034); only running out of iterations is.
    Nonsense ends up in the checks of the values below."""
    if not result.converged and result.iterations >= FIT_MAX_ITER:
        return "did not converge"
    for p in (peaks if peaks is not None else result.peaks):
        values = (p.centroid, p.fwhm, p.area, p.area_sigma, p.centroid_sigma)
        if not all(math.isfinite(v) for v in values):
            return "no finite result"
        if not lo <= p.centroid <= hi:
            return "centroid outside the fit window"
        if p.area <= 0.0:
            return "area not positive"
        ratio = p.fwhm / expected_fwhm
        if not FIT_FWHM_RANGE[0] <= ratio <= FIT_FWHM_RANGE[1]:
            return "FWHM %.3g channels far from the expected %.3g" % (
                p.fwhm, expected_fwhm)
    return None


def _fit(counts, lo, hi, guesses):
    """``fit_gaussians`` with linear background; None and the reason when it
    cannot be set up or raises (a fit never stops a batch)."""
    try:
        return fit_gaussians(counts, lo, hi, guesses, bg_degree=1,
                             max_iter=FIT_MAX_ITER), None
    except (PeakFitError, ValueError, ArithmeticError, FloatingPointError) as exc:
        return None, str(exc) or exc.__class__.__name__


class _PeakSearch:
    """``find_peaks`` over one spectrum, cached per kernel width (its result
    depends on ``round(fwhm)`` only)."""

    def __init__(self, counts, threshold):
        self.counts = counts
        self.threshold = threshold
        self._cache = {}

    def peaks(self, fwhm_ch):
        w = max(2, int(round(fwhm_ch)))
        if w not in self._cache:
            self._cache[w] = find_peaks(self.counts, fwhm=w,
                                        threshold=self.threshold)
        return self._cache[w]


# --------------------------------------------------------------------------- #
# peak mode
# --------------------------------------------------------------------------- #
@dataclass
class _Candidate:
    channel: int
    row: EvalRow
    energy: float          # energy used for the choice (fit, else ROI centroid)


def _evaluate_candidate(data, search, channel, fwhm_ch, settings, live):
    """Fit and ROI statistics of the search hit *channel*: an
    :class:`EvalRow` of mode ``peak`` without target fields."""
    counts, koeff = data.counts, data.koeff
    n = len(counts)
    row = _new_row(data, ROW_PEAK)
    half = max(FIT_HALF_WIDTH_FWHM * fwhm_ch,
               settings.min_side_channels + settings.edge_channels)
    f_lo = max(0, int(math.floor(channel - half)))
    f_hi = min(n - 1, int(math.ceil(channel + half)))
    guesses = [p for p in search.peaks(fwhm_ch) if f_lo <= p <= f_hi]
    if channel not in guesses:
        guesses.append(channel)
    guesses.sort()
    # a neighbour fitted together must lie in the window with its tails,
    # a half-cut neighbour at the window edge derails the fit
    f_lo = max(0, min(f_lo, int(math.floor(guesses[0] - 2.0 * fwhm_ch))))
    f_hi = min(n - 1, max(f_hi, int(math.ceil(guesses[-1] + 2.0 * fwhm_ch))))
    result, problem = _fit(counts, f_lo, f_hi, guesses)
    peak = None
    if result is not None:
        peak = min(result.peaks, key=lambda p: abs(p.centroid - channel))
        problem = _fit_problem(result, f_lo, f_hi, fwhm_ch, [peak])
        if problem is None and abs(peak.centroid - channel) > max(fwhm_ch, 2.0):
            problem = "fitted centroid moved away from the search hit"
    if problem is None:
        centre, width = peak.centroid, peak.fwhm
        _set_fit_values(row, peak, koeff, live)
    else:
        centre, width = float(channel), fwhm_ch
        row.status = STATUS_FIT_FAILED
        row.add_note("fit: %s" % problem)
    side = max(settings.width_fwhm * width, settings.min_side_channels)
    lo = int(math.floor(centre - side)) - settings.edge_channels
    hi = int(math.ceil(centre + side)) + settings.edge_channels
    stats = analyze_roi(counts, lo, hi, koeff=koeff, livetime=live,
                        edge_channels=settings.edge_channels)
    if (stats.lo, stats.hi) != (lo, hi):
        row.add_note("evaluation window clipped at the spectrum end")
    # a neighbour up to width x FWHM OUTSIDE the window still puts its tail
    # into the background edge channels (A023)
    reach = settings.width_fwhm * width
    others = [p for p in search.peaks(fwhm_ch)
              if stats.lo - reach <= p <= stats.hi + reach
              and abs(p - centre) > 1.0]
    if others:
        row.add_note("another peak at or near the evaluation window (channel "
                     "%s): the net area is biased, compare the fit area"
                     % ", ".join(str(p) for p in others))
    _set_roi_values(row, stats, live)
    if problem is not None:
        row.centroid_ch, row.centroid_kev = stats.centroid_ch, stats.centroid_kev
        row.fwhm_ch, row.fwhm_kev = stats.fwhm_ch, stats.fwhm_kev
    # the choice uses the fitted centroid; without a fit the search hit
    # itself (the ROI centroid of a window around a failed fit may be
    # pulled anywhere by a neighbour)
    energy = (row.centroid_kev if problem is None
              else channel_to_energy(koeff, float(channel)))
    return _Candidate(channel, row, energy)


def _peak_rows(data, settings):
    """Peak mode for one spectrum: one row per target energy."""
    rows = []
    koeff = data.koeff
    live = _live(data)
    if data.uncalibrated:
        row = _new_row(data, ROW_PEAK, status=STATUS_UNCALIBRATED)
        row.add_note("the .chn has no energy calibration (its energies "
                     "would be channel numbers)")
        return [row]
    if koeff is None:
        for i, e in enumerate(settings.energies_kev):
            row = _new_row(data, ROW_PEAK, status=STATUS_NO_CALIBRATION,
                           target_kev=e, tolerance_kev=settings.tolerance_for(i))
            row.add_note("the spectrum has no usable energy calibration")
            rows.append(row)
        return rows
    n = len(data.counts)
    search = _PeakSearch(data.counts, settings.threshold)
    evaluated = {}                    # (channel, fwhm width) -> _Candidate
    chosen = {}                       # candidate channel -> first target index
    for i, e in enumerate(settings.energies_kev):
        tol = settings.tolerance_for(i)
        fwhm_ch = _fwhm_channels(koeff, e, settings.fwhm_kev)
        c_lo = energy_to_channel(koeff, e - tol)
        c_hi = energy_to_channel(koeff, e + tol)
        cands = []
        if c_lo is not None and c_hi is not None:
            cands = [p for p in search.peaks(fwhm_ch)
                     if c_lo <= p <= c_hi]
        if not cands:
            row = _new_row(data, ROW_PEAK, status=STATUS_NOT_FOUND,
                           target_kev=e, tolerance_kev=tol)
            e_lo = channel_to_energy(koeff, 0)
            e_hi = channel_to_energy(koeff, n - 1)
            if e + tol < e_lo or e - tol > e_hi:
                row.add_note("outside the spectrum (%.3f..%.3f keV)" % (e_lo, e_hi))
            else:
                row.add_note("no significant peak within +-%g keV" % tol)
            rows.append(row)
            continue
        options = []
        for p in cands:
            key = (p, max(2, int(round(fwhm_ch))))
            if key not in evaluated:
                evaluated[key] = _evaluate_candidate(
                    data, search, p, fwhm_ch, settings, live)
            options.append(evaluated[key])
        best = min(options, key=lambda c: (
            round(abs(c.energy - e), TIE_DECIMALS)
            if c.energy is not None else math.inf,
            -(c.row.net if c.row.net is not None else -math.inf)))
        row = EvalRow(**{f.name: getattr(best.row, f.name)
                         for f in fields(EvalRow)})
        row.target_kev, row.tolerance_kev = e, tol
        if row.centroid_kev is not None:
            row.deviation_kev = row.centroid_kev - e
            # the tolerance selects the integer search hit; the reported
            # centroid may lie a little beyond it (A023)
            if abs(row.deviation_kev) > tol:
                row.add_note("centroid outside tolerance (deviation %+.3f keV, "
                             "tolerance %g keV)" % (row.deviation_kev, tol))
        if len(cands) > 1:
            row.add_note("%d candidates within the tolerance, the closest "
                         "taken" % len(cands))
        if best.channel in chosen:
            first = chosen[best.channel]
            row.add_note("same peak as target %g keV"
                         % settings.energies_kev[first])
            rows[first].add_note("same peak as target %g keV" % e)
        else:
            chosen[best.channel] = i
        rows.append(row)
    return rows


# --------------------------------------------------------------------------- #
# ROI mode
# --------------------------------------------------------------------------- #
def _roi_rows(data, settings):
    """ROI mode for one spectrum: per file ROI a row with the raw statistics
    (``analyze_roi`` unchanged), then one sub-row per peak found in it."""
    if not data.rois:
        row = _new_row(data, ROW_ROI, status=STATUS_NO_ROIS)
        row.add_note("the file has no ROIs ($ROI block)")
        return [row]
    rows = []
    counts, koeff = data.counts, data.koeff
    live = _live(data)
    search = _PeakSearch(counts, settings.threshold)
    for j, (lo, hi) in enumerate(data.rois, start=1):
        row = _new_row(data, ROW_ROI, roi_index=j)
        stats = analyze_roi(counts, lo, hi, koeff=koeff, livetime=live,
                            edge_channels=settings.edge_channels)
        if stats is None:
            row.lo, row.hi = lo, hi
            row.status = STATUS_EMPTY_ROI
            row.add_note("ROI %d..%d lies outside the spectrum (0..%d)"
                         % (lo, hi, len(counts) - 1))
            rows.append(row)
            continue
        _set_roi_values(row, stats, live)
        row.centroid_ch, row.centroid_kev = stats.centroid_ch, stats.centroid_kev
        row.fwhm_ch, row.fwhm_kev = stats.fwhm_ch, stats.fwhm_kev
        if (stats.lo, stats.hi) != (lo, hi):
            row.add_note("ROI %d..%d clipped to the spectrum" % (lo, hi))
        rows.append(row)

        # the search runs over the whole spectrum and keeps the hits inside
        # the ROI: searching the ROI alone would blind its border channels
        if koeff is not None:
            centre = channel_to_energy(koeff, (stats.lo + stats.hi) / 2.0)
            fwhm_ch = _fwhm_channels(koeff, centre, settings.fwhm_kev)
        else:
            fwhm_ch = UNCALIBRATED_FWHM_CH
        found = [p for p in search.peaks(fwhm_ch) if stats.lo <= p <= stats.hi]
        if not found:
            row.add_note("no peak found in the ROI")
            continue
        row.add_note("%d peak%s found in the ROI"
                     % (len(found), "" if len(found) == 1 else "s"))
        k = 0
        for group, f_lo, f_hi in _fit_groups(found, fwhm_ch, stats.lo, stats.hi):
            result, problem = _fit(counts, f_lo, f_hi, group)
            if result is not None:
                problem = _fit_problem(result, f_lo, f_hi, fwhm_ch)
            for g, channel in enumerate(group):
                k += 1
                sub = _new_row(data, ROW_ROI_PEAK, roi_index=j, peak_index=k,
                               lo=stats.lo, hi=stats.hi,
                               lo_kev=stats.lo_kev, hi_kev=stats.hi_kev)
                if problem is None:
                    _set_fit_values(sub, result.peaks[g], koeff, live)
                    # a search hit at threshold 3 can be noise (A023)
                    if sub.fit_area < SIGNIFICANCE_SIGMA * sub.fit_area_sigma:
                        sub.add_note("not significant (fit area < %g sigma)"
                                     % SIGNIFICANCE_SIGMA)
                else:
                    sub.status = STATUS_FIT_FAILED
                    sub.add_note("fit: %s" % problem)
                    sub.centroid_ch = float(channel)
                    if koeff is not None:
                        sub.centroid_kev = channel_to_energy(koeff, float(channel))
                if len(group) > 1:
                    sub.add_note("fitted together with %d neighbour%s"
                                 % (len(group) - 1, "" if len(group) == 2 else "s"))
                rows.append(sub)
    return rows


def _fit_groups(found, fwhm_ch, lo, hi):
    """The search hits of one ROI as fit groups ``(hits, f_lo, f_hi)``: hits
    whose fit windows (+-``FIT_HALF_WIDTH_FWHM`` FWHM) overlap are fitted
    together (they influence each other), the others alone — one linear
    background under a whole wide ROI full of lines would not hold. Every
    window stays inside the ROI."""
    half = FIT_HALF_WIDTH_FWHM * fwhm_ch
    groups = []
    for p in found:
        if groups and p - groups[-1][-1] <= 2.0 * half:
            groups[-1].append(p)
        else:
            groups.append([p])
    return [(g, max(lo, int(math.floor(g[0] - half))),
             min(hi, int(math.ceil(g[-1] + half)))) for g in groups]


# --------------------------------------------------------------------------- #
# the batch
# --------------------------------------------------------------------------- #
def evaluate_spectrum(data, settings):
    """The result rows of one :class:`SpectrumData` under *settings*."""
    if settings.mode == MODE_PEAKS:
        rows = _peak_rows(data, settings)
    else:
        rows = _roi_rows(data, settings)
    live = _live(data)
    extra = list(data.notes)
    if live is None:
        extra.append("no positive live time - rates empty")
    if data.koeff is None and settings.mode == MODE_ROIS:
        extra.append("no energy calibration - keV fields empty")
    for row in rows:
        for text in extra:
            row.add_note(text)
    return rows


def evaluate_files(paths, settings, progress=None, overrides=None):
    """Evaluate every spectrum in *paths* (in that order) and return all
    rows. A file that cannot be read gives one row with status
    ``unreadable`` and the reason; nothing raises for a single file.
    *progress*, if given, is called as ``progress(index, count, path)``
    before each file (the window's status bar, A024). *overrides*: one
    calibration override per path (None = none), or None for none at all
    (A037: the batch uses the same calibration as the plot)."""
    rows = []
    paths = list(paths)
    overrides = list(overrides) if overrides is not None else [None] * len(paths)
    for index, path in enumerate(paths):
        if progress is not None:
            progress(index, len(paths), path)
        try:
            data = load_spectrum(path, overrides[index])
        except Exception as exc:          # noqa: BLE001 - one bad file
            rows.append(EvalRow(file=os.path.basename(path), path=path,
                                mode=(ROW_PEAK if settings.mode == MODE_PEAKS
                                      else ROW_ROI),
                                status=STATUS_UNREADABLE,
                                note=str(exc) or exc.__class__.__name__))
            continue
        try:
            rows.extend(evaluate_spectrum(data, settings))
        except Exception as exc:          # noqa: BLE001 - never stop a batch
            rows.append(_new_row(data, ROW_PEAK if settings.mode == MODE_PEAKS
                                 else ROW_ROI, status=STATUS_ERROR,
                                 note="evaluation failed: %s" % exc))
    return rows




# --------------------------------------------------------------------------- #
# output: the columns (shared by the text file and the workbook)
# --------------------------------------------------------------------------- #
#: ``(head, EvalRow field, kind)`` in output order. The kind decides the
#: text format (:func:`format_value`) and the Excel number format.
COLUMNS = (
    ("File", "file", "text"),
    ("Mode", "mode", "text"),
    ("Target [keV]", "target_kev", "kev"),
    ("Tolerance [keV]", "tolerance_kev", "kev"),
    ("ROI", "roi_index", "int"),
    ("Peak", "peak_index", "int"),
    ("Lo [ch]", "lo", "int"),
    ("Hi [ch]", "hi", "int"),
    ("Lo [keV]", "lo_kev", "kev"),
    ("Hi [keV]", "hi_kev", "kev"),
    ("Centroid [ch]", "centroid_ch", "ch"),
    ("Centroid [keV]", "centroid_kev", "kev"),
    ("Deviation [keV]", "deviation_kev", "kev"),
    ("FWHM [ch]", "fwhm_ch", "ch"),
    ("FWHM [keV]", "fwhm_kev", "kev"),
    ("Gross", "gross", "count"),
    ("Background", "background", "count"),
    ("Net", "net", "count"),
    ("Net sigma", "net_sigma", "count"),
    ("Fit area", "fit_area", "count"),
    ("Fit area sigma", "fit_area_sigma", "count"),
    ("Gross rate [1/s]", "gross_rate", "rate"),
    ("Gross rate sigma [1/s]", "gross_rate_sigma", "rate"),
    ("Net rate [1/s]", "net_rate", "rate"),
    ("Net rate sigma [1/s]", "net_rate_sigma", "rate"),
    ("Fit rate [1/s]", "fit_rate", "rate"),
    ("Fit rate sigma [1/s]", "fit_rate_sigma", "rate"),
    ("Live time [s]", "live_time", "time"),
    ("Real time [s]", "real_time", "time"),
    ("Start", "start", "date"),
    ("Status", "status", "text"),
    ("Note", "note", "text"),
)

DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

#: the definitions in one line each, for the head of both outputs
DEFINITIONS = (
    "Gross = sum of the counts lo..hi; Background = straight line through the "
    "averages of the edge channels at both ends INSIDE lo..hi (Maestro); "
    "Net = Gross - Background (not clamped at 0).",
    "Net sigma: Poisson propagation incl. the background part; Fit area: "
    "Gaussian on a linear background (weighted least squares), sigma from "
    "its covariance.",
    "Rates are per second of LIVE time (empty without a positive live time); "
    "Gross rate sigma = sqrt(Gross)/live time.",
    "Peak mode: lo..hi = centroid +- width x FWHM plus the edge channels; "
    "Deviation = found - target energy.",
)


def format_value(value, kind):
    """*value* as text for the text output: counts whole numbers (Python's
    ``round``, half to even — A020), channels 2 and energies 3 decimals,
    rates 4 significant digits, times up to 10 digits, dates
    ``YYYY-MM-DD HH:MM:SS``; None is empty. Decimal point always ``.``."""
    if value is None:
        return ""
    if kind == "text":
        return " ".join(str(value).split())       # no tab/newline in a cell
    if kind == "date":
        return value.strftime(DATE_FORMAT)
    if kind == "int":
        return "%d" % value
    value = float(value)
    if not math.isfinite(value):
        return ""
    if kind == "count":
        return "%d" % round(value)
    if kind == "ch":
        return "%.2f" % value
    if kind == "kev":
        return "%.3f" % value
    if kind == "rate":
        return "%.4g" % value
    if kind == "time":
        return "%.10g" % value
    raise ValueError("unknown column kind %r" % kind)


def _program_version(version):
    if version is None:
        from plotspe import __version__ as version
    return version


def _parameter_lines(settings, rows, version, when):
    """``(label, text)`` pairs of the head block / Parameters sheet."""
    files = []
    for r in rows:
        if r.path not in files:
            files.append(r.path)
    out = [("Program", "plotSPE %s - batch evaluation" % version),
           ("Written", when.strftime(DATE_FORMAT))]
    out += settings.describe()
    out.append(("Spectra", "%d" % len(files)))
    out.append(("Result rows", "%d" % len(rows)))
    return out


def _refuse_overwrite(path, overwrite):
    if not overwrite and os.path.exists(path):
        raise FileExistsError("%s already exists - not overwritten"
                              % os.path.abspath(path))


def eval_text(rows, settings, version=None, when=None):
    """The text of :func:`write_eval_text` (tab-separated, ``\\n`` line
    ends): ``#`` comment lines with the parameters, program version and
    definitions, one head line, one line per row."""
    version = _program_version(version)
    when = when or datetime.now()
    lines = ["# %s: %s" % (label, text) for label, text
             in _parameter_lines(settings, rows, version, when)]
    lines += ["# " + text for text in DEFINITIONS]
    lines.append("# Format: counts rounded to whole numbers (half to even), "
                 "rates 4 significant digits, energies keV with 3 decimals; "
                 "the .xlsx output has the full precision.")
    lines.append("\t".join(head for head, _, _ in COLUMNS))
    for row in rows:
        lines.append("\t".join(format_value(getattr(row, name), kind)
                               for _, name, kind in COLUMNS))
    return "\n".join(lines) + "\n"


def write_eval_text(rows, path, settings, overwrite=False, version=None,
                    when=None):
    """Write the result table as a UTF-8 tab-separated text file at *path*
    (returned). An existing file is kept (``FileExistsError``) unless
    *overwrite*; a failure is a ``fsutil.OutputError`` naming the path and
    leaves no half file."""
    from plotspe.core.fsutil import write_text_output
    _refuse_overwrite(path, overwrite)
    return write_text_output(path, eval_text(rows, settings, version, when),
                             encoding="utf-8")


# --------------------------------------------------------------------------- #
# output: Excel workbook
# --------------------------------------------------------------------------- #
RESULTS_SHEET = "Results"
PARAMETERS_SHEET = "Parameters"

#: Excel number format per column kind — display only, the cell holds the
#: full-precision number
XLSX_FORMATS = {
    "int": "0", "count": "0", "ch": "0.00", "kev": "0.000",
    "rate": "0.000E+00", "time": "General", "date": "yyyy-mm-dd hh:mm:ss",
}


def _cell_value(value, kind):
    """The value a cell gets: numbers as numbers (never as text), dates as
    date/time, None and non-finite numbers as an empty cell."""
    if value is None:
        return None
    if kind == "text":
        return " ".join(str(value).split()) or None
    if kind == "date":
        return value
    if kind == "int":
        return int(value)
    value = float(value)
    return value if math.isfinite(value) else None


def build_eval_workbook(rows, settings, version=None, when=None):
    """The openpyxl ``Workbook`` of the result table: sheet "Results" (one
    head row, fixed, with an auto filter over the table) and sheet
    "Parameters" (the parameter block, the definitions, the formats)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    version = _program_version(version)
    when = when or datetime.now()
    bold = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="D9E1F2")

    wb = Workbook()
    ws = wb.active
    ws.title = RESULTS_SHEET
    for col, (head, _, _) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=col, value=head)
        cell.font = bold
        cell.fill = head_fill
        ws.column_dimensions[get_column_letter(col)].width = max(10, len(head) + 2)
    for r, row in enumerate(rows, start=2):
        for col, (_, name, kind) in enumerate(COLUMNS, start=1):
            value = _cell_value(getattr(row, name), kind)
            if value is None:
                continue
            cell = ws.cell(row=r, column=col, value=value)
            if kind in XLSX_FORMATS:
                cell.number_format = XLSX_FORMATS[kind]
    last = get_column_letter(len(COLUMNS))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = "A1:%s%d" % (last, max(1, len(rows) + 1))
    ws.column_dimensions["A"].width = max(
        [12] + [len(r.file) + 2 for r in rows])
    ws.column_dimensions[last].width = 60

    ps = wb.create_sheet(PARAMETERS_SHEET)
    line = 1
    for label, text in _parameter_lines(settings, rows, version, when):
        ps.cell(row=line, column=1, value=label).font = bold
        ps.cell(row=line, column=2, value=text)
        line += 1
    line += 1
    ps.cell(row=line, column=1, value="Definitions").font = bold
    for text in DEFINITIONS:
        ps.cell(row=line, column=2, value=text)
        line += 1
    ps.cell(row=line, column=2, value="Numbers are stored with full precision; "
            "the cell formats only round the display.")
    ps.column_dimensions["A"].width = 26
    ps.column_dimensions["B"].width = 120
    return wb


def write_eval_xlsx(rows, path, settings, overwrite=False, version=None,
                    when=None):
    """Write the result workbook at *path* (returned). An existing file is
    kept (``FileExistsError``) unless *overwrite*; saved through
    ``xlsx_export.save_workbook`` (temporary file, then moved: never a half
    workbook)."""
    from plotspe.core.xlsx_export import save_workbook
    _refuse_overwrite(path, overwrite)
    return save_workbook(build_eval_workbook(rows, settings, version, when), path)


# --------------------------------------------------------------------------- #
# stored settings, the result file of a run, the run itself (A024)
# --------------------------------------------------------------------------- #
FORMAT_TEXT = "txt"
FORMAT_XLSX = "xlsx"
OUTPUT_FORMATS = (FORMAT_TEXT, FORMAT_XLSX)
#: the result file of a run: ``batch_eval_<YYYYMMDD-HHMM>.<format>``
OUTPUT_STEM = "batch_eval_"
OUTPUT_STAMP = "%Y%m%d-%H%M"


class NothingToEvaluate(ValueError):
    """A batch run that cannot start (no spectra, peak mode without target
    energies): nothing is written. ``str(exc)`` says why, for the user."""


def output_format_of(value):
    """``"txt"`` or ``"xlsx"`` for a stored output format (any letter
    case, a leading dot allowed); anything else is the text format."""
    if isinstance(value, str):
        word = value.strip().lower().lstrip(".")
        if word in OUTPUT_FORMATS:
            return word
    return FORMAT_TEXT


def settings_from_config(data, mode=None):
    """``(EvalSettings, format)`` from the config value ``"batch_eval"``
    (a dict: :meth:`EvalSettings.to_dict` plus ``"format"``). Missing or
    unusable values take the defaults of A023 and the text format — an
    older config without the key evaluates with the defaults. *mode*
    (``"peaks"``/``"rois"``), if given, replaces the stored mode: the
    automation mode decides, the stored one is the dialog's choice."""
    settings = EvalSettings.from_dict(data)
    if mode is not None and mode != settings.mode:
        settings = replace(settings, mode=mode)
    fmt = output_format_of(data.get("format") if isinstance(data, dict)
                           else None)
    return settings, fmt


def config_of(settings, fmt):
    """The config value ``"batch_eval"`` of *settings* and the output
    format *fmt* — what :func:`settings_from_config` reads back."""
    out = settings.to_dict()
    out["format"] = output_format_of(fmt)
    return out


def output_name(fmt, when):
    """``batch_eval_<YYYYMMDD-HHMM>.<fmt>`` of the time *when*."""
    return "%s%s.%s" % (OUTPUT_STEM, when.strftime(OUTPUT_STAMP),
                        output_format_of(fmt))


def unique_output_path(folder, fmt, when):
    """The path of the result file in *folder*: :func:`output_name`, and
    when that exists (two runs in one minute) ``_2``, ``_3`` … appended —
    an existing file is never overwritten."""
    stem, ext = os.path.splitext(output_name(fmt, when))
    path = os.path.join(folder, stem + ext)
    n = 2
    while os.path.exists(path):
        path = os.path.join(folder, "%s_%d%s" % (stem, n, ext))
        n += 1
    return path


def write_eval(rows, path, settings, fmt, overwrite=False, version=None,
               when=None):
    """:func:`write_eval_text` or :func:`write_eval_xlsx` by *fmt*."""
    writer = (write_eval_xlsx if output_format_of(fmt) == FORMAT_XLSX
              else write_eval_text)
    return writer(rows, path, settings, overwrite=overwrite, version=version,
                  when=when)


def check_runnable(paths, settings):
    """Raise :class:`NothingToEvaluate` when a run over *paths* cannot
    start: no spectra, or peak mode without target energies."""
    if not list(paths):
        raise NothingToEvaluate(Msg("msg.core.batch.no_spectra"))
    if settings.mode == MODE_PEAKS and not settings.energies_kev:
        raise NothingToEvaluate(Msg("msg.core.batch.no_energies"))


def tally(rows):
    """``{"found", "not_found", "other"}``: the result rows with a peak or
    ROI evaluated (status ok, or the fit failed but the window was
    evaluated), without one (not found, no ROIs), and the rest (no or
    no usable calibration, unreadable, error) — the window's summary."""
    out = {"found": 0, "not_found": 0, "other": 0}
    for row in rows:
        if row.status in (STATUS_OK, STATUS_FIT_FAILED):
            out["found"] += 1
        elif row.status in (STATUS_NOT_FOUND, STATUS_NO_ROIS):
            out["not_found"] += 1
        else:
            out["other"] += 1
    return out


def _now():
    """The time of a run (a function, so a test can fix it)."""
    return datetime.now()


def run_batch(paths, settings, fmt, folder=None, when=None, version=None,
              progress=None, overrides=None):
    """The batch run of the automation (A024): evaluate *paths* and write
    ONE result file for all of them — ``batch_eval_<YYYYMMDD-HHMM>`` in
    *folder* (default: the folder of the first spectrum, like the other
    batch outputs), never over an existing file (:func:`unique_output_path`).
    Returns ``(path, rows)``. Raises :class:`NothingToEvaluate` (nothing
    written) when the run cannot start; a write failure is the writer's
    ``OutputError``. *overrides* as for :func:`evaluate_files`."""
    paths = list(paths)
    check_runnable(paths, settings)
    when = when or _now()
    rows = evaluate_files(paths, settings, progress=progress,
                          overrides=overrides)
    if folder is None:
        folder = os.path.dirname(os.path.abspath(paths[0]))
    path = unique_output_path(folder, fmt, when)
    return write_eval(rows, path, settings, fmt, version=version,
                      when=when), rows
