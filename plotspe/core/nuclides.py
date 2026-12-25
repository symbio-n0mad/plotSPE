"""Gamma-line library of common calibration/check sources + peak-line
matching (pure, GUI-free).

Data
----
The nuclide data come from **NucDB** (package ``nucdb`` 1.7, specification 1.6,
``NUCDB-SPEC.md`` / ``NUCDB-INTEGRATION.md`` section 2 "plotSPE"); plotSPE
keeps no nuclide data file of its own (A025). The database is found as the
package says (specification 2: the path of the setting "Nuclide database",
else a NucOffice data folder, else the snapshot shipped inside ``nucdb``)
and opened ONCE per path; the gamma lines are read on first use (~1.5 s,
:func:`preload` does it in the background).

Which nuclides and lines — plotSPE's decisions, applied identically to
every nuclide:

* the nuclides of the setting "nuclide library" (A026, :func:`set_library`;
  default :data:`LIBRARY`, the 20 sources plotSPE always had), with the
  chain membership :data:`CHAIN` — a nuclide the user added is looked up in
  the NucDB chains of :data:`CHAIN_ROOTS` (:func:`_chain_of`);
* gamma lines only (``radiation="G"``: X-rays and annihilation excluded)
  with an emission probability of at least :data:`MIN_INTENSITY` (0.5 %) —
  the spectroscopically relevant lines, not an exhaustive dump. NucDB keeps
  intensities as fractions; the library gives percent.
* lines of the shared user database (NucDB overlay, specification 8) are
  included like the central ones (``GammaLine.user``). plotSPE writes there
  only on the user's explicit confirmation (A026): an own line for a peak
  found here (:func:`add_own_line`), an own half-life
  (:func:`set_own_half_life`).

Intensities are per decay of the LISTED nuclide, not per decay of a
chain parent: e.g. Tl-208's strongest line is emitted in nearly every
Tl-208 decay, but Tl-208 itself is fed in only about a third of the
Th-232-chain decays (the Bi-212 alpha branch) — that branching is
deliberately NOT folded in. Chain membership is exposed via ``Nuclide.chain`` ("Ra-226" for
Pb-214/Bi-214, "Th-232" for Ac-228/Pb-212/Bi-212/Tl-208).

Half-lives: ``half_life_value``/``half_life_unit`` in the unit
``nucdb.units.auto_time_unit`` picks (e.g. ``12.5 a``, ``1.5 h``; example values)
— converted by ``nucdb.units`` only; ``half_life_text`` is the display form
of ``Nuclide.format_half_life()`` (``"12.50(10) a"``).

Errors: a database that cannot be used (wrong path, incompatible schema,
damaged file) never stops plotSPE. :func:`load_nuclides` then gives an empty
library and :func:`library_error` says why (one sentence for the user); a
library nuclide the chosen database lacks is left out and named by
:func:`library_notes`. With an explicit ``path`` argument the error is
raised as :class:`NuclideDataError` instead.

Sources must be named (INTEGRATION 1.4; each source has its own terms, CC BY
4.0 covers only NucDB's own share): :data:`ATTRIBUTION`, the source of each
value in :func:`line_source_text`, :func:`database_info`. plotSPE ships no
nuclide data and fixes no source: the source of a value is the source key
the database gives (``source``, ``decay_source``). A user's local NucDB
database may hold data of a source that must not be passed on; when the
database stores a citation for a nuclide's decay data (NucDB's
``ddep_citation`` field), it is kept in ``Nuclide.citation`` and shown with
every line of the nuclide (:func:`line_source_text`).

Line matching
-------------
:func:`match_lines` is a plain nearest-in-energy lookup: for each given
centroid energy it returns all library lines within ``tolerance_kev``,
sorted by ``|delta|`` (for ROI-card display).

:func:`assign_line` (A008) is the automatic nuclide assignment of a peak
for the decay correction (``core.decay``): the candidates within
:data:`ASSIGN_TOLERANCE_KEV` of the calibrated centroid; exactly one
candidate makes the assignment unambiguous, otherwise the user chooses.
:func:`assignment_line` turns a stored assignment (a library line by
nuclide + energy, or a custom entry) back into the data the correction
needs.

:func:`suggest_calibration` matches UNCALIBRATED peak channels against
one nuclide's lines by slope consensus — the peak/line association model
used in HDTV's energy-calibration wizard (GPLv2), implemented
independently here:

1. every (peak channel ``ch``, library line ``E``) pair proposes the
   linear-calibration slope ``s = E / ch`` (keV/channel);
2. for each candidate slope, the pairs within ``|s_j - s_i| <=
   tolerance`` are greedily assigned ONE-TO-ONE (closest slope first,
   each peak and each line at most once) — counting assignable pairs
   rather than raw cluster members keeps a single peak that happens to
   match several library lines (or vice versa) from inflating a wrong
   cluster;
3. the candidate with the most assigned pairs wins (ties: smallest
   summed |slope - candidate| distance), and its assignment is the
   result.

This assumes an approximately proportional calibration ``E ~ s*ch``: a
constant offset ``k0`` spreads the true pairs' slopes by ``k0 / ch``, so
``tolerance`` (an ABSOLUTE slope window in keV/channel, default 0.02)
must cover that spread — fine for the usual small offsets and peaks
above a few hundred channels; increase it for coarse or strongly offset
calibrations. Fewer than 2 consensus pairs mean "no consensus" and give
an empty result. The returned :class:`~plotspe.core.calibrate.CalPoint`
list (channel + matched line energy, energies carrying the library
sigmas) feeds directly into
:func:`plotspe.core.calibrate.fit_energy_calibration`.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass

import nucdb
from nucdb import units as _units

from plotspe.i18n import tr

from .calibrate import CalPoint
from .decay import UNITS, LineData, clean_assignment, custom_line

#: The nuclides of plotSPE's library (INTEGRATION 2.2) — a plotSPE decision,
#: and the default of the setting "nuclide library" (A026: the user may add
#: any NucDB nuclide, :func:`set_library`).
LIBRARY = ("Am-241", "Cd-109", "Co-57", "Ba-133", "Cs-137", "Mn-54", "Y-88",
           "Zn-65", "Co-60", "Na-22", "Eu-152", "K-40", "Ra-226", "Pb-214",
           "Bi-214", "Ac-228", "Pb-212", "Bi-212", "Tl-208", "Tc-99m")
#: Decay-chain membership shown with a nuclide (informative only).
CHAIN = {"Ra-226": "Ra-226", "Pb-214": "Ra-226", "Bi-214": "Ra-226",
         "Ac-228": "Th-232", "Pb-212": "Th-232", "Bi-212": "Th-232",
         "Tl-208": "Th-232"}
#: Chains follow only branches of at least this share (INTEGRATION 0/3.2):
#: without a threshold they also follow cluster decays and merely assumed
#: NUBASE branches — e.g. Po-212 (Th-232 series) would end up in the Ra-226
#: chain of the distributed database.
CHAIN_MIN_BRANCHING = 1e-6
#: The default library (the setting's value when a config has none).
DEFAULT_LIBRARY = LIBRARY
#: The chains a nuclide added to the library is looked up in (A026): the
#: roots :data:`CHAIN` names; a nuclide in none of them has no chain.
CHAIN_ROOTS = tuple(sorted(set(CHAIN.values())))
#: Nuclides offered for the library: radioactive, half-life at least this
#: (seconds) — shorter-lived ones are no source one measures.
MIN_LIBRARY_HALF_LIFE_S = 1.0
#: Selection rule: gamma lines (NucDB ``radiation``) ...
RADIATION = "G"
#: ... with at least this emission probability per decay (fraction).
MIN_INTENSITY = 0.005

#: The source credit every NucDB tool gives (INTEGRATION 1.4, wording of
#: NucDB 1.7); the source of a single value: :func:`line_source_text`.
ATTRIBUTION = ("Nuclide data: NucDB, after ENSDF (IAEA LiveChart of Nuclides), "
               "NUBASE2020, AME2020 and ENDF/B-VIII.1 (NNDC).")

#: The ``overlay`` argument every database is opened with: True = the
#: shared user database of all tools. The test suite points it at a
#: temporary folder (tests never touch the real one, INTEGRATION 1.6).
OVERLAY = True

#: Default absolute slope window (keV/channel) of `suggest_calibration`.
SLOPE_TOLERANCE = 0.02


class NuclideDataError(RuntimeError):
    """The nuclide database cannot be used; ``str(exc)`` is a sentence for
    the user."""


@dataclass(frozen=True)
class GammaLine:
    """One gamma line: energy/intensity with the library 1-sigma
    uncertainties (``None`` where the evaluation gives none). ``intensity``
    is percent per decay of ``nuclide`` (module docstring). ``source`` is
    the NucDB source key of the line (e.g. ``"ENSDF-LiveChart"``), ``user`` marks an
    entry of the shared user database."""

    nuclide: str
    energy_kev: float
    energy_sigma_kev: float | None
    intensity_pct: float
    intensity_sigma_pct: float | None
    source: str | None = None
    user: bool = False


@dataclass(frozen=True)
class Nuclide:
    """One nuclide: half-life (value + unit, e.g. ``12.5 a``),
    decay-chain membership (``None`` for standalone sources), the source of
    its decay data in ``source`` (the database's source key, with the
    evaluation reference when the database gives one) and the gamma
    ``lines`` sorted by energy; ``half_life_text`` is the half-life for
    display (with its uncertainty), ``half_life_source`` the source key of
    the half-life; ``citation`` the citation the database stores for the
    decay data (or None) — to be shown with them."""

    name: str
    half_life_value: float
    half_life_unit: str
    half_life_sigma: float | None
    chain: str | None
    source: str
    lines: tuple[GammaLine, ...]
    half_life_text: str | None = None
    half_life_source: str | None = None
    #: A026: the nuclide itself is an entry of the shared user database
    #: (created in some tool), resp. its half-life is an own value there
    user: bool = False
    half_life_user: bool = False
    citation: str | None = None


@dataclass(frozen=True)
class LineMatch:
    """One candidate line for a centroid: ``delta_kev = centroid - line``."""

    centroid_kev: float
    line: GammaLine
    delta_kev: float


# --------------------------------------------------------------------------- #
# the database
# --------------------------------------------------------------------------- #
_LOCK = threading.RLock()
_db_path = None      # the configured database (None: automatic)
_DB = {}             # path key -> opened NucDB
_CACHE = {}          # path key -> {name: Nuclide}
_ERROR = {}          # path key -> why it cannot be used
_NOTES = {}          # path key -> library nuclides the database lacks
_CHAINS = {}         # path key -> {chain root: its member names}
_AVAILABLE = {}      # path key -> the nuclides offered for the library
_library = DEFAULT_LIBRARY   # the setting "nuclide library" (A026)


def _key(path):
    """The cache key of a database path: None = automatic."""
    if path is None or not str(path).strip():
        return None
    return os.path.abspath(os.path.expanduser(str(path).strip()))


def _forget():
    _DB.clear()
    _CACHE.clear()
    _ERROR.clear()
    _NOTES.clear()
    _CHAINS.clear()
    _AVAILABLE.clear()


def _drop_read(key):
    """Forget what was read from database *key* (not the opened database):
    the library and the nuclide list are read again on next use — after the
    library setting or the shared user database changed."""
    _CACHE.pop(key, None)
    _NOTES.pop(key, None)
    _AVAILABLE.pop(key, None)


# --------------------------------------------------------------------------- #
# the setting "nuclide library" (A026)
# --------------------------------------------------------------------------- #
def normalize_library(names):
    """A library setting as a tuple of canonical nuclide names in the given
    order, each once; names NucDB cannot read are left out. None (or no
    usable name at all, or not a list) gives the default library — an old
    config without the setting, or a damaged one, runs as before."""
    if isinstance(names, str) or not isinstance(names, (list, tuple)):
        return DEFAULT_LIBRARY
    out = []
    for name in names:
        if not isinstance(name, str):
            continue
        try:
            canon = nucdb.names.normalize(name.strip())
        except (nucdb.NuclideNameError, ValueError):
            continue
        if canon not in out:
            out.append(canon)
    return tuple(out) if out else DEFAULT_LIBRARY


def set_library(names):
    """Use *names* as the nuclide library (the setting, see
    :func:`normalize_library`). A change drops the loaded library of every
    database — the next access reads the new one. Returns whether it
    changed."""
    global _library
    library = normalize_library(names)
    with _LOCK:
        if library == _library:
            return False
        _library = library
        _CACHE.clear()
        _NOTES.clear()
        return True


def library_names():
    """The nuclides of the library setting, in order (some may be missing
    in the database in use: :func:`library_notes`)."""
    return _library


def is_default_library(names):
    """Whether *names* is the default library (then the config needs no
    entry)."""
    return normalize_library(names) == DEFAULT_LIBRARY


def set_database_path(path):
    """Use the database at *path* (the setting "Nuclide database"; empty or
    None = automatic). A change drops everything loaded — the next access
    reads the new database. Returns whether the path changed."""
    global _db_path
    key = _key(path)
    with _LOCK:
        if key == _db_path:
            return False
        _db_path = key
        _forget()
        return True


def database_path():
    """The configured database path (None: automatic)."""
    return _db_path


def reload():
    """Forget everything loaded (also a remembered failure): the next access
    opens and reads the database again."""
    with _LOCK:
        _forget()


def _describe(exc, key):
    where = key or "the automatic location"
    if isinstance(exc, nucdb.IncompatibleSchemaError):
        return ("The nuclide database cannot be used by this plotSPE: %s"
                % exc)
    if isinstance(exc, FileNotFoundError):
        return ("No NucDB nuclide database at %s (a NucDB folder contains "
                "manifest.json)." % where)
    if isinstance(exc, nucdb.OverlayLockedError):
        return ("The shared NucDB user database is being written by another "
                "program — please try again in a moment.")
    return ("The nuclide database at %s could not be read (%s: %s)."
            % (where, type(exc).__name__, exc))


# what opening or reading a database can raise besides a missing nuclide
_DB_ERRORS = (nucdb.IncompatibleSchemaError, nucdb.OverlayLockedError,
              OSError, ValueError, RuntimeError)


def database(path=None):
    """The opened :class:`nucdb.NucDB` — of *path*, else of the configured
    database. Opened once per path (that only reads the manifest); raises
    :class:`NuclideDataError` when it cannot be used."""
    key = _key(path) if path is not None else _db_path
    with _LOCK:
        db = _DB.get(key)
        if db is None:
            try:
                db = nucdb.NucDB(key, overlay=OVERLAY)
            except _DB_ERRORS as e:
                raise NuclideDataError(_describe(e, key)) from e
            _DB[key] = db
        return db


def _pct(fraction):
    """A NucDB fraction (0…1) in percent — converted by ``nucdb.units``."""
    return None if fraction is None else _units.from_base(fraction, "%",
                                                          "fraction")


def _from_nucdb(db, name):
    """The :class:`Nuclide` *name* of *db* by the selection rule of the
    module docstring (INTEGRATION 2.2 point 1)."""
    n = db.nuclide(name)
    seconds = n.half_life_s
    if seconds is None or not 0 < seconds < float("inf"):
        raise nucdb.UnknownNuclideError("%s has no half-life" % name)
    unit = _units.auto_time_unit(seconds)
    if unit not in UNITS:           # shorter than a second
        unit = "s"
    sigma_s = n.half_life_unc_s
    lines = tuple(sorted(
        (GammaLine(nuclide=name, energy_kev=g.energy_kev,
                   energy_sigma_kev=g.energy_kev_unc,
                   intensity_pct=_pct(g.intensity),
                   intensity_sigma_pct=_pct(g.intensity_unc),
                   source=g.source, user=bool(g.user))
         for g in db.gammas(name, radiation=RADIATION,
                            min_intensity=MIN_INTENSITY)
         if g.intensity is not None),
        key=lambda l: l.energy_kev))
    preferred = n.preferred("half_life_s")
    # the source as the database names it (decay data, else the half-life)
    key = (n.decay_source or (preferred.source if preferred is not None else None)
           or "NucDB")
    reference = n.fields.get("ddep_reference")
    citation = n.fields.get("ddep_citation")
    return Nuclide(
        name=name,
        half_life_value=n.half_life(unit),
        half_life_unit=unit,
        half_life_sigma=(None if sigma_s is None
                         else _units.from_base(sigma_s, unit, "time")),
        chain=_chain_of(db, name),
        source="%s (%s)" % (key, reference) if reference else key,
        lines=lines,
        half_life_text=n.format_half_life(),
        half_life_source=None if preferred is None else preferred.source,
        user=bool(n.user),
        half_life_user=bool(preferred is not None and preferred.user),
        citation=str(citation).strip() if citation and str(citation).strip() else None,
    )


def _chain_of(db, name):
    """The chain a library nuclide belongs to: :data:`CHAIN` for the
    default ones; any other nuclide is looked up in the NucDB chains of
    :data:`CHAIN_ROOTS` (ended at practically stable nuclides and without
    branches below :data:`CHAIN_MIN_BRANCHING`, as every tool does) — e.g. Rn-222 -> "Ra-226", Ra-224 -> "Th-232"; None when it
    is in none (A026)."""
    if name in CHAIN:
        return CHAIN[name]
    key = _key(getattr(db, "location", None))
    chains = _CHAINS.setdefault(key, {})
    for root in CHAIN_ROOTS:
        if root not in chains:
            try:
                chains[root] = frozenset(db.chain(
                    root, stable_above_s=nucdb.PRACTICALLY_STABLE_S,
                    min_branching=CHAIN_MIN_BRANCHING,
                    include_unknown=False).nuclides)
            except (KeyError, *_DB_ERRORS):
                chains[root] = frozenset()
        if name in chains[root]:
            return root
    return None


def _build(db):
    library, missing = {}, []
    for name in _library:
        try:
            library[name] = _from_nucdb(db, name)
        except (nucdb.UnknownNuclideError, nucdb.NuclideNameError):
            missing.append(name)
    return library, tuple(missing)


def load_nuclides(path=None):
    """The nuclide library as ``{name: Nuclide}`` (cached per database).

    ``path`` None: the configured database (:func:`set_database_path`,
    automatic by default). Then nothing is raised: a database that cannot be
    used gives ``{}`` and :func:`library_error` says why. With an explicit
    ``path`` that failure raises :class:`NuclideDataError`.
    """
    explicit = path is not None
    key = _key(path) if explicit else _db_path
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
        if not explicit and key in _ERROR:
            return {}
        try:
            library, missing = _build(database(path))
        except NuclideDataError as e:
            if explicit:
                raise
            _ERROR[key] = str(e)
            return {}
        except _DB_ERRORS as e:
            message = _describe(e, key)
            if explicit:
                raise NuclideDataError(message) from e
            _ERROR[key] = message
            return {}
        _CACHE[key] = library
        _NOTES[key] = missing
        return library


def library_error():
    """Why the configured database cannot be used (a sentence), or None —
    after :func:`load_nuclides` tried it."""
    with _LOCK:
        return _ERROR.get(_db_path)


def library_notes():
    """The library nuclides the configured database lacks (left out)."""
    with _LOCK:
        return _NOTES.get(_db_path, ())


def preload():
    """Read the configured library in a background thread (the first read
    takes ~1.5 s), so that the first ROI card does not wait for it."""
    thread = threading.Thread(target=load_nuclides, name="nucdb-preload",
                              daemon=True)
    thread.start()
    return thread


def reload_if_changed():
    """Take over changes another program made to the shared user database
    (``NucDB.reload_if_changed``, INTEGRATION 1.6) — cheap, for the window's
    activation. Returns whether the library was dropped to be read again."""
    with _LOCK:
        db = _DB.get(_db_path)
        if db is None:
            return False
        try:
            changed = db.reload_if_changed()
        except OSError:
            return False
        if changed:
            _drop_read(_db_path)
            _ERROR.pop(_db_path, None)
        return changed


def database_info():
    """What "About" shows (INTEGRATION 1.3/1.4): ``location``,
    ``data_version``, ``schema_version`` of the configured database (None
    when it cannot be opened), ``setting`` (the configured path or None),
    ``error`` (why it cannot be used, or None) and ``attribution``."""
    info = {"location": None, "data_version": None, "schema_version": None,
            "setting": _db_path, "error": None, "attribution": ATTRIBUTION}
    try:
        db = database()
    except NuclideDataError as e:
        info["error"] = str(e)
        return info
    info.update(location=str(db.location), data_version=db.data_version,
                schema_version=db.schema_version, error=library_error())
    return info


def line_source_text(line):
    """Where a library line's numbers come from — for a tooltip or an
    export header: line source, half-life source, the citation the database
    stores for the nuclide's decay data (if any), the database version."""
    nuc = load_nuclides().get(line.nuclide)
    parts = ["%s %.3f keV: %s%s" % (line.nuclide, line.energy_kev,
                                    line.source or "?",
                                    " (own entry, NucDB user database)"
                                    if line.user else "")]
    if nuc is not None:
        parts.append("T½ %s (%s%s)" % (nuc.half_life_text or "%g %s" % (
            nuc.half_life_value, nuc.half_life_unit), nuc.half_life_source
            or nuc.source, ", own value" if nuc.half_life_user else ""))
        if nuc.citation and not line.user:
            parts.append("Citation (%s): %s" % (nuc.source, nuc.citation))
    try:
        version = database().data_version
    except NuclideDataError:
        version = None
    parts.append("NucDB %s" % version if version else "NucDB")
    return "; ".join(parts)


# --------------------------------------------------------------------------- #
# choosing library nuclides (A026)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class NuclideEntry:
    """A nuclide the library dialog offers: canonical ``name``, element
    symbol and English element name, half-life in seconds and for display
    (``half_life_text``, e.g. ``"12.50(10) a"``), ``user``: the nuclide is an
    own entry of the shared user database (e.g. created in
    ActivityPartitioner), ``half_life_user``: its half-life is an own
    value there."""

    name: str
    symbol: str
    element: str
    half_life_s: float
    half_life_text: str
    user: bool = False
    half_life_user: bool = False

    @property
    def own_mark(self):
        """"own entry" / "own half-life" / "" — the mark the dialog shows."""
        if self.user:
            return "own entry"
        if self.half_life_user:
            return "own half-life"
        return ""


def available_nuclides(min_half_life_s=MIN_LIBRARY_HALF_LIFE_S):
    """Every radioactive nuclide of the configured database (central and
    own entries, ``db.nuclides(stable=False)``) with a half-life of at least
    *min_half_life_s*, sorted by Z, A, isomer. Read once per database (the
    default filter); raises :class:`NuclideDataError` when no database can be
    used."""
    with _LOCK:
        cached = (_AVAILABLE.get(_db_path)
                  if min_half_life_s == MIN_LIBRARY_HALF_LIFE_S else None)
        if cached is not None:
            return cached
        db = database()
        try:
            elements = {e.symbol: (e.name_en or e.symbol)
                        for e in db.elements().values()}
            out = []
            for n in db.nuclides(stable=False):
                seconds = n.half_life_s
                if seconds is None or not seconds >= min_half_life_s:
                    continue
                preferred = n.preferred("half_life_s")
                out.append(NuclideEntry(
                    name=n.name, symbol=n.symbol,
                    element=elements.get(n.symbol, n.symbol),
                    half_life_s=seconds, half_life_text=n.format_half_life(),
                    user=bool(n.user),
                    half_life_user=bool(preferred is not None
                                        and preferred.user)))
        except _DB_ERRORS as e:
            raise NuclideDataError(_describe(e, _db_path)) from e
        out.sort(key=lambda entry: nucdb.names.sort_key(entry.name))
        result = tuple(out)
        if min_half_life_s == MIN_LIBRARY_HALF_LIFE_S:
            _AVAILABLE[_db_path] = result
        return result


def search_nuclides(query, entries=None):
    """The *entries* (default: :func:`available_nuclides`) a search text
    finds: part of the name ("co-6", "co60"), any way NucDB reads a name
    ("60Co"), an element symbol ("Co": all its nuclides) or the start of
    the English element name ("cobalt"). Empty text: all, in order."""
    if entries is None:
        entries = available_nuclides()
    text = str(query or "").strip().lower()
    if not text:
        return list(entries)
    try:
        canon = nucdb.names.normalize(text)
    except (nucdb.NuclideNameError, ValueError):
        canon = None
    flat = text.replace("-", "").replace(" ", "")
    by_symbol = [e for e in entries if e.symbol.lower() == text]
    if by_symbol:                     # "Co": cobalt, not also copper
        return by_symbol

    def found(entry):
        name = entry.name.lower()
        return (entry.name == canon or text in name
                or flat in name.replace("-", "")
                or entry.element.lower().startswith(text))
    return [e for e in entries if found(e)]


def canonical_nuclide(text):
    """The canonical name of the nuclide *text* names ("60co" -> "Co-60")
    when the configured database knows it (central or own entry), else
    None."""
    try:
        canon = nucdb.names.normalize(str(text or "").strip())
    except (nucdb.NuclideNameError, ValueError):
        return None
    try:
        return canon if database().has_nuclide(canon) else None
    except (NuclideDataError, *_DB_ERRORS):
        return None


def nuclide_chain(name):
    """The chain a nuclide would get in the library (:func:`_chain_of`), or
    None (no chain, or no usable database)."""
    try:
        db = database()
    except NuclideDataError:
        return None
    with _LOCK:
        return _chain_of(db, name)


# --------------------------------------------------------------------------- #
# "possible nuclides" of a peak (A026, NUCDB-SPEC 5 "find_gammas")
# --------------------------------------------------------------------------- #
#: what a candidate is, for display (``nucdb.LineMatch.kind``)
KIND_TEXT = {"decay": "decay", "single_escape": "single escape",
             "double_escape": "double escape", "special": "special line"}

#: the catalogue keys of the kinds and of the names of NucDB's fixed special
#: lines (``special_lines.json``): shown in the current language (A040;
#: English as before: KIND_TEXT, "Annihilation", "Sum peak 2×511 keV",
#: "%s X-ray fluorescence (shielding)")
_KIND_KEYS = {"decay": "nuclides.kind_decay",
              "single_escape": "nuclides.kind_single_escape",
              "double_escape": "nuclides.kind_double_escape",
              "special": "nuclides.kind_special"}
_SPECIAL_KEYS = {"annihilation": "nuclides.special_annihilation",
                 "sum": "nuclides.special_sum",
                 "xray_fluorescence": "nuclides.special_xray"}


def kind_text(kind):
    """What a candidate is, in the current language ("single escape")."""
    key = _KIND_KEYS.get(kind)
    return tr(key) if key else KIND_TEXT.get(kind, kind)


@dataclass(frozen=True)
class PeakCandidate:
    """One "possible nuclide" of a peak (a :class:`nucdb.LineMatch` in
    plotSPE's terms): ``kind`` ("decay", "single_escape", "double_escape",
    "special"), the ``nuclide`` (None for a special line), ``peak_kev`` =
    where the peak is expected, ``line_kev`` = the emitted line (for an
    escape peak its full-energy line), ``delta_kev`` = centroid -
    ``peak_kev``, ``intensity_pct`` of the line (None: unknown), its
    ``source`` and ``user`` mark, NucDB's ``score``; ``label`` names a
    special line, ``description`` is NucDB's text about it."""

    kind: str
    nuclide: str | None
    peak_kev: float
    line_kev: float | None
    delta_kev: float
    intensity_pct: float | None
    source: str | None
    user: bool
    score: float
    label: str | None = None
    description: str | None = None

    @property
    def text(self):
        """The short display form, e.g. (example values) "K-40 1461.00 keV
        · 10.70 % (Δ0.02)", "Tl-208 2614.00 keV, single escape 2103.00
        (Δ0.01)", "Pb Kα1 X-ray fluorescence (shielding) 75.00 keV (Δ0.00)"."""
        delta = "(Δ%.2f)" % abs(self.delta_kev)
        own = " · " + tr("nuclides.own_entry") if self.user else ""
        if self.kind == "special":
            return "%s %.2f keV %s" % (self.label, self.peak_kev, delta)
        if self.kind == "decay":
            what = ("%.4g %%" % self.intensity_pct
                    if self.intensity_pct is not None
                    else tr("nuclides.intensity_unknown"))
            return "%s %.2f keV · %s%s %s" % (self.nuclide, self.line_kev,
                                              what, own, delta)
        return "%s %.2f keV, %s %.2f%s %s" % (
            self.nuclide, self.line_kev, kind_text(self.kind), self.peak_kev,
            own, delta)


def _special_label(line):
    kind = getattr(line, "kind", None)
    text = tr(_SPECIAL_KEYS[kind]) if kind in _SPECIAL_KEYS else None
    if text is None:
        return (kind or "special line").replace("_", " ")
    if "%s" in text:
        # NucDB: "Pb Kα1 – <description>" -> "Pb Kα1"
        head = (line.description or "").split(" – ")[0].strip()
        return text % (head or line.origin or "")
    return text


def peak_candidates(centroid_kev, tolerance_kev=None, limit=None):
    """The possible nuclides of a peak at the CALIBRATED *centroid_kev*
    (NUCDB-SPEC 5): ``db.find_gammas`` restricted to the nuclides of the
    library (no exotic ones), with lines from :data:`MIN_INTENSITY` on like
    the library (own lines without an intensity stay in), plus single/
    double escape peaks of the library lines and NucDB's fixed special lines
    (511/1022 keV, Pb X-ray fluorescence) — best score first, at most
    *limit*. Window: *tolerance_kev* (default :data:`ASSIGN_TOLERANCE_KEV`).
    Empty when *centroid_kev* is None or no database can be used.

    Display only — the automatic assignment of the decay correction stays
    :func:`assign_line` (one unambiguous library line, INTEGRATION 2.2)."""
    if centroid_kev is None:
        return []
    tol = ASSIGN_TOLERANCE_KEV if tolerance_kev is None else float(tolerance_kev)
    library = load_nuclides()
    try:
        db = database()
        matches = db.find_gammas(float(centroid_kev), tol,
                                 nuclides=list(library),
                                 min_intensity=MIN_INTENSITY)
    except (NuclideDataError, *_DB_ERRORS):
        return []
    out = []
    for m in matches:
        line = m.line
        if m.kind == "special":
            out.append(PeakCandidate(
                kind="special", nuclide=None, peak_kev=m.energy_kev,
                line_kev=line.energy_kev, delta_kev=m.delta_kev,
                intensity_pct=None, source=line.source, user=False,
                score=m.score, label=_special_label(line),
                description=line.description))
            continue
        out.append(PeakCandidate(
            kind=m.kind, nuclide=line.nuclide, peak_kev=m.energy_kev,
            line_kev=line.energy_kev, delta_kev=m.delta_kev,
            intensity_pct=_pct(line.intensity), source=line.source,
            user=bool(line.user), score=m.score))
    return out if limit is None else out[:int(limit)]


def candidate_source_text(candidate):
    """Where a candidate's numbers come from — for its tooltip (NUCDB-SPEC 5
    rule 6): the line's source (own entry marked), the half-life source and
    the database version; for a special line NucDB's description."""
    if candidate.kind == "special":
        try:
            version = database().data_version
        except NuclideDataError:
            version = None
        return "%s: %s (%s); NucDB %s" % (
            candidate.label, candidate.description or "",
            candidate.source or "?", version or "")
    line = GammaLine(nuclide=candidate.nuclide,
                     energy_kev=candidate.line_kev, energy_sigma_kev=None,
                     intensity_pct=candidate.intensity_pct,
                     intensity_sigma_pct=None, source=candidate.source,
                     user=candidate.user)
    text = line_source_text(line)
    if candidate.kind != "decay":
        kind = kind_text(candidate.kind)
        text = tr("nuclides.escape_source") % (kind[:1].upper() + kind[1:],
                                               text)
    return text


# --------------------------------------------------------------------------- #
# own entries in the shared user database (A026, NUCDB-SPEC 8)
# --------------------------------------------------------------------------- #
#: what a busy shared user database is told to the user
LOCKED_TEXT = ("The shared NucDB user database is being written by another "
               "program — please try again in a moment.")


def _user_db():
    """The writer of the configured database's user database (``db.user``)."""
    return database().user


def _written():
    """After a write: the library and the nuclide list are read again (the
    database itself sees its own write at once)."""
    with _LOCK:
        _drop_read(_db_path)


def _write(action):
    try:
        return action()
    except nucdb.OverlayLockedError as e:
        raise NuclideDataError(LOCKED_TEXT) from e


def own_lines(nuclide):
    """The own gamma lines of *nuclide* in the shared user database — all
    of them, also those without an intensity (which the library leaves out:
    the decay correction needs one), as :class:`GammaLine` with
    ``intensity_pct`` None when unknown; sorted by energy."""
    try:
        lines = database().gammas(nuclide)
    except (NuclideDataError, KeyError, *_DB_ERRORS):
        return []
    return sorted((GammaLine(nuclide=g.nuclide, energy_kev=g.energy_kev,
                             energy_sigma_kev=g.energy_kev_unc,
                             intensity_pct=_pct(g.intensity),
                             intensity_sigma_pct=_pct(g.intensity_unc),
                             source=g.source, user=True)
                   for g in lines if g.user),
                  key=lambda l: l.energy_kev)


def intensity_input(text):
    """An entered emission probability in percent ("15.3", "15,3(4)",
    "15.3 %") as NucDB reads it (a text with "%"); empty = None
    (unknown)."""
    text = str(text or "").strip()
    if not text:
        return None
    return text if "%" in text else text + " %"


def add_own_line(nuclide, energy_kev, energy_sigma_kev=None, intensity=None,
                 note=None):
    """Write a peak found in plotSPE as an own gamma line of *nuclide* into
    the shared user database (``db.user.add_gamma``, INTEGRATION 2.2 point
    7) — for ALL tools; the caller asks the user first. *energy_kev* /
    *energy_sigma_kev* in keV, *intensity* as :func:`intensity_input` takes
    it (None: unknown — such a line is not offered in the decay
    correction). An own line at the same energy (±1 eV) is replaced.

    Raises ``ValueError`` (a sentence) for an unusable entry and
    :class:`NuclideDataError` when the database is busy (:data:`LOCKED_TEXT`)
    or cannot be used. Returns the written record."""
    energy = float(energy_kev)
    sigma = None if energy_sigma_kev is None else float(energy_sigma_kev)
    record = _write(lambda: _user_db().add_gamma(
        nuclide, energy, energy_unc=sigma,
        intensity=intensity_input(intensity), note=note or None))
    _written()
    return record


def remove_own_line(nuclide, energy_kev):
    """Remove an own gamma line of *nuclide* at *energy_kev* (±1 eV) from
    the shared user database; central lines cannot be removed (ValueError).
    Returns how many were removed."""
    count = _write(lambda: _user_db().remove_gamma(nuclide,
                                                   float(energy_kev)))
    _written()
    return count


def parse_half_life(text):
    """An entered half-life — or decay constant — in any unit NucDB knows
    (``nucdb.units.parse_quantity``, NUCDB-SPEC 6a): ``(seconds, sigma or
    None)``; ``ValueError`` (a sentence) when it cannot be read."""
    q = _units.parse_quantity(str(text or "").strip(), kind="half_life")
    if not 0 < q.value < float("inf"):
        raise ValueError("A half-life must be positive and finite.")
    return q.value, q.unc


def set_own_half_life(nuclide, text):
    """Write an own half-life of *nuclide* into the shared user database
    (``db.user.add_value(name, "half_life_s", text)``): it overrides the
    central value in ALL tools; the caller asks the user first. *text* as
    :func:`parse_half_life` reads it (the entered text is kept). Errors as
    :func:`add_own_line`."""
    parse_half_life(text)
    _write(lambda: _user_db().add_value(nuclide, "half_life_s",
                                        str(text).strip()))
    _written()


def own_line_note(spectrum_path):
    """The note an own line from plotSPE gets by default:
    ``"plotSPE, <spectrum file>"``."""
    name = os.path.basename(str(spectrum_path or "")) or "?"
    return "plotSPE, %s" % name


def _resolve(nuclides, db=None):
    """Normalize a nuclide filter (None / names / Nuclide objects) to a
    list of Nuclide objects; unknown names raise ``KeyError``."""
    library = db if db is not None else load_nuclides()
    if nuclides is None:
        return list(library.values())
    resolved = []
    for n in nuclides:
        if isinstance(n, Nuclide):
            resolved.append(n)
        else:
            resolved.append(library[n])  # KeyError with the name is fine
    return resolved


def lines_between(e_min, e_max, nuclides=None):
    """All library gamma lines with ``e_min <= E <= e_max`` (keV),
    sorted by energy. ``nuclides`` optionally restricts to an iterable of
    names or :class:`Nuclide` objects (default: whole library)."""
    lo, hi = float(e_min), float(e_max)
    hits = [line
            for nuc in _resolve(nuclides)
            for line in nuc.lines
            if lo <= line.energy_kev <= hi]
    hits.sort(key=lambda l: l.energy_kev)
    return hits


def match_lines(centroids_kev, tolerance_kev, nuclides=None):
    """Candidate library lines for each centroid energy.

    Returns one list per centroid (parallel to ``centroids_kev``), each
    holding the :class:`LineMatch` es with ``|centroid - E| <=
    tolerance_kev`` sorted by ``|delta|`` (best first) — intended for the
    ROI-card "possible nuclides" display. ``nuclides`` as in
    :func:`lines_between`.
    """
    tol = float(tolerance_kev)
    if tol < 0:
        raise ValueError("tolerance_kev must be >= 0")
    all_lines = [line for nuc in _resolve(nuclides) for line in nuc.lines]
    results = []
    for centroid in centroids_kev:
        c = float(centroid)
        matches = [LineMatch(centroid_kev=c, line=line,
                             delta_kev=c - line.energy_kev)
                   for line in all_lines
                   if abs(c - line.energy_kev) <= tol]
        matches.sort(key=lambda m: abs(m.delta_kev))
        results.append(matches)
    return results


#: Default window (keV) of the automatic nuclide assignment of a peak (A008)
#: — the same 2 keV the ROI card lists its candidates in.
ASSIGN_TOLERANCE_KEV = 2.0


@dataclass(frozen=True)
class AutoAssignment:
    """Result of :func:`assign_line`: ``candidates`` = every library line
    within the tolerance, best first; ``unique`` = the one candidate when
    there is exactly one (the assignment is unambiguous), else None — the
    user picks from ``candidates`` (or assigns manually)."""

    centroid_kev: float | None
    candidates: tuple
    unique: LineMatch | None

    @property
    def ambiguous(self):
        return len(self.candidates) > 1


def assign_line(centroid_kev, tolerance_kev=ASSIGN_TOLERANCE_KEV, nuclides=None):
    """Automatic nuclide assignment of a peak from its CALIBRATED centroid
    (keV) via :func:`match_lines`: "unambiguous" means exactly one library
    line within ``tolerance_kev``. ``centroid_kev`` None (no calibration)
    gives no candidates — the manual assignment works without one."""
    if centroid_kev is None:
        return AutoAssignment(None, (), None)
    (matches,) = match_lines([centroid_kev], tolerance_kev, nuclides)
    return AutoAssignment(float(centroid_kev), tuple(matches),
                          matches[0] if len(matches) == 1 else None)


def line_data(line, db=None):
    """The :class:`plotspe.core.decay.LineData` of a library
    :class:`GammaLine` (half-life of its nuclide, energy, emission
    probability)."""
    nuc = (db if db is not None else load_nuclides())[line.nuclide]
    return LineData(nuc.name, nuc.half_life_value, nuc.half_life_unit,
                    nuc.half_life_sigma, line.energy_kev, line.intensity_pct,
                    line.intensity_sigma_pct, library=True)


def library_assignment(line):
    """The stored form of an assignment to a library line (the data itself
    is looked up again when used, so a corrected library applies)."""
    return {"nuclide": line.nuclide, "energy_kev": line.energy_kev}


def find_line(nuclide, energy_kev, db=None):
    """The library line of *nuclide* at *energy_kev* (within 1 eV), or
    None when the nuclide or the line is not (or no longer) in the
    library."""
    nuc = (db if db is not None else load_nuclides()).get(nuclide)
    if nuc is None:
        return None
    for line in nuc.lines:
        if abs(line.energy_kev - float(energy_kev)) <= 1e-3:
            return line
    return None


def assignment_line(entry, db=None):
    """The :class:`~plotspe.core.decay.LineData` of a stored assignment
    (:func:`plotspe.core.decay.clean_assignment` shapes), or None when it is
    unusable or names a line the library does not have."""
    entry = clean_assignment(entry)
    if entry is None:
        return None
    if entry.get("custom"):
        return custom_line(entry)
    line = find_line(entry["nuclide"], entry["energy_kev"], db)
    return None if line is None else line_data(line, db)


def suggest_calibration(peak_channels, nuclide, tolerance=SLOPE_TOLERANCE,
                        min_matches=2):
    """Associate uncalibrated peak channels with one nuclide's lines by
    slope consensus (algorithm + assumptions in the module docstring).

    Parameters
    ----------
    peak_channels : sequence of numbers
        Peak positions in channels (e.g. ROI centroids); non-positive
        channels are ignored. Extra peaks that belong to no line (escape
        peaks, background) are tolerated — they simply stay unassigned.
    nuclide : str or :class:`Nuclide`
        The source the spectrum is assumed to show.
    tolerance : float
        Absolute slope window in keV/channel (:data:`SLOPE_TOLERANCE`).
    min_matches : int
        Minimum consensus size (default 2); below it the result is [].

    Returns a list of :class:`~plotspe.core.calibrate.CalPoint` sorted by
    channel — ``channel`` = peak position (``channel_sigma`` None),
    ``energy_kev``/``energy_sigma`` = matched library line, ``label`` =
    "<nuclide> <energy> keV" — ready for ``fit_energy_calibration``.
    """
    tol = float(tolerance)
    if tol <= 0:
        raise ValueError("tolerance must be > 0")
    (nuc,) = _resolve([nuclide])

    candidates = [(line.energy_kev / ch, float(ch), line)
                  for ch in (float(c) for c in peak_channels) if ch > 0
                  for line in nuc.lines]
    if not candidates:
        return []

    def assign(s0):
        """One-to-one greedy assignment of the pairs within ``tol`` of
        slope ``s0``, closest slope first (module docstring, step 2)."""
        members = [c for c in candidates if abs(c[0] - s0) <= tol]
        used_channels, used_lines, chosen = set(), set(), []
        for slope, ch, line in sorted(members, key=lambda c: abs(c[0] - s0)):
            if ch in used_channels or id(line) in used_lines:
                continue
            used_channels.add(ch)
            used_lines.add(id(line))
            chosen.append((slope, ch, line))
        return chosen

    best, best_key = None, None
    for s0, _, _ in candidates:
        chosen = assign(s0)
        key = (-len(chosen), sum(abs(s - s0) for s, _, _ in chosen))
        if best_key is None or key < best_key:
            best, best_key = chosen, key

    if len(best) < int(min_matches):
        return []
    points = [CalPoint(
        channel=ch, channel_sigma=None,
        energy_kev=line.energy_kev, energy_sigma=line.energy_sigma_kev,
        label=f"{nuc.name} {line.energy_kev:g} keV")
        for _, ch, line in best]
    points.sort(key=lambda p: p.channel)
    return points
