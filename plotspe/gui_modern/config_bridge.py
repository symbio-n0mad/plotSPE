"""Bridge to the shared config + a couple of modern-only persistence helpers.

The modern GUI reads and writes the SAME ``plotConfig.json`` as the tkinter GUI,
through ``plotSPE.load_config`` / ``plotSPE.save_config`` (config1 = per-file
rows, config2[0] = settings). Importing ``plotSPE`` is safe: its ``main()`` only
runs under ``if __name__ == '__main__'``; at import time it just defines
constants and functions.

Modern-only data (recent files, saved sessions, user ROIs, calibration
overrides, efficiency, UI prefs) lives in the SAME ``plotConfig.json`` under
extra top-level keys, so there is a single settings file for both GUIs. The
classic ``save_config`` preserves those keys (it only owns config1/config2) and
``_update_store`` preserves config1/config2 in turn. A one-time
migration folds an older separate ``plotSPE_modern.json`` in and renames it.

Every write goes through :func:`_update_store` and from there through
:mod:`plotspe.core.configfile`: ONE read, the change, ONE atomic write (old
file or new file, never half of one). A file whose content is unusable is
moved aside instead of overwritten; a file that cannot be read right now
(locked) is not written at all. :func:`save_state` is a single write.
:func:`apply_config_file` applies a ``.json`` handed to the program (drop,
menu, command line, automation) and :func:`export_config` writes such a
template.

If the GUI could not read an existing config file when it loaded its state
(:func:`load_state`), the window shows defaults that are NOT the user's
settings. Until the file has been read, nothing that mirrors the window's
working state is written over it (:func:`save_state` raises
:class:`ConfigNotLoaded`, the ROI/calibration/efficiency setters skip) — see
:func:`unread_problem`.
"""

from __future__ import annotations

import json
import os

import plotSPE as _P  # module-level import has no side effects (main() is guarded)
from plotspe.core import configfile
from plotspe.i18n import Msg, shown, tr
from plotspe.core.configfile import ConfigError, ConfigUnavailable  # noqa: F401 — re-exported for the GUI

from .state import GuiState, normalize_spectrum_path, normalize_user_rois

# Modern extras now live in the shared config file itself (single-file storage).
# Tests still monkeypatch this to an isolated path.
_MODERN_STORE = _P.CONFIG_FILE
# The pre-merge location, next to the config file (= app_path unless
# PLOTSPE_CONFIG redirects the config); folded in once (see
# _migrate_legacy_store).
_LEGACY_STORE = os.path.join(os.path.dirname(_P.CONFIG_FILE), "plotSPE_modern.json")
# Top-level keys of the classic part (rows and settings).
_CLASSIC_KEYS = ("config1", "config2")
_MODERN_KEYS = ("recent_files", "sessions", "user_rois", "energy_cal",
                "energy_cal_points", "efficiency", "efficiency_curves", "ui",
                "nuclide_assignments", "measurement_times",
                "nuclide_database", "nuclide_library", "batch_eval",
                "language")
_MAX_RECENT = 12
_migrated = False
# config path -> why it could not be read when the GUI loaded its state (see
# load_state); and the reasons not yet shown to the user (take_unread_notice)
_UNREAD = {}
_UNREAD_NOTICES = {}


class ConfigNotLoaded(ConfigUnavailable):
    """The config file could not be read when the GUI loaded its state: the
    window started from defaults, and writing them would replace the user's
    real settings. Raised by :func:`save_state` unless the user agreed."""


def load_state() -> GuiState:
    """Load the shared config — ONE read of the file — and return it as a
    :class:`GuiState` (rows, settings, user ROIs, calibration overrides and
    points, efficiency).

    A file that cannot be read right now (locked by a second instance that
    is just saving, no permission …) gives a state of defaults and is
    remembered (:func:`unread_problem`): the file is then neither moved aside
    nor overwritten with those defaults. A successful read clears that."""
    _migrate_legacy_store()
    path = _MODERN_STORE
    try:
        store = configfile.read_object(path) or {}
        _UNREAD.pop(path, None)
        _UNREAD_NOTICES.pop(path, None)
    except ConfigUnavailable as e:
        print(tr("msg.console.gui_unreadable_kept") % shown(e))
        _UNREAD[path] = _UNREAD_NOTICES[path] = str(e)
        store = {}
    except ConfigError as e:  # moved aside at start, or at the next write
        print(tr("msg.console.gui_defaults") % shown(e))
        store = {}
    return state_from_store(store)


def unread_problem():
    """Why the config file in effect could not be read when the GUI loaded
    its state — ``None`` once it has been read (or there was none)."""
    return _UNREAD.get(_MODERN_STORE)


def take_unread_notice():
    """:func:`unread_problem`, but each reason only once — for the status
    bar."""
    return _UNREAD_NOTICES.pop(_MODERN_STORE, None)


def _classic_parts(store: dict):
    """``(config1, config2)`` of a config object, made safe
    (``plotSPE.config_parts``); defaults when there is no usable classic
    part."""
    try:
        return _P.config_parts(store)
    except ConfigError as e:
        print(tr("msg.console.gui_using_defaults") % shown(e))
        return _P.config_parts(None)


def state_from_store(store: dict) -> GuiState:
    """The :class:`GuiState` a complete config object describes — what
    :func:`load_state` returns for the config file, built from an in-memory
    config instead (the headless automation runs on an applied ``.json``
    without writing it anywhere). Values the program cannot use are made
    safe on the way (``plotSPE.config_parts``)."""
    state = GuiState.from_config(*_classic_parts(store),
                                 legacy_mode=_mode_of(store.get("efficiency")))
    _fill_extras(state, store)
    return state


def _mode_of(efficiency):
    """The stored global efficiency mode — what rows of a config written
    before A004 inherit (see :meth:`GuiState.from_config`)."""
    return efficiency.get("mode") if isinstance(efficiency, dict) else None


def _fill_extras(state: GuiState, store: dict) -> None:
    """Put the modern extras of *store* (user ROIs, calibration overrides and
    points, efficiency, per-spectrum efficiency curves) into *state*,
    normalized like the single getters."""
    state.user_rois = _user_rois_from_jsonable(store.get("user_rois", {}))
    state.energy_cal = _energy_cal_from_jsonable(store.get("energy_cal", {}))
    state.energy_cal_points = _cal_points_from_jsonable(
        store.get("energy_cal_points", {}))
    eff = store.get("efficiency", {})
    state.efficiency = dict(eff) if isinstance(eff, dict) else {}
    state.efficiency_curves = configfile.efficiency_curve_map(
        store.get("efficiency_curves"))
    state.nuclide_assignments = configfile.nuclide_assignment_map(
        store.get("nuclide_assignments"))
    state.measurement_times = configfile.measurement_time_map(
        store.get("measurement_times"))
    state.batch_eval = _batch_eval_of(store.get("batch_eval"))


def _batch_eval_of(value):
    """The stored ``batch_eval`` settings (A024) as the program keeps them:
    a dict as written by ``batch_eval.config_of`` — read tolerantly, an
    unusable value is the defaults — or None when there is none."""
    if not isinstance(value, dict):
        return None
    from plotspe.core import batch_eval
    return batch_eval.config_of(*batch_eval.settings_from_config(value))


def _extras_jsonable(state: GuiState) -> dict:
    """The modern extras of *state* as config keys (config file, template,
    session). ``batch_eval`` only when the state has settings of the batch
    evaluation: an older config is written back without the key."""
    extras = _extras_core(state)
    if getattr(state, "batch_eval", None) is not None:
        extras["batch_eval"] = _batch_eval_of(state.batch_eval)
    return extras


def _extras_core(state: GuiState) -> dict:
    return {
        "user_rois": _user_rois_jsonable(getattr(state, "user_rois", {})),
        "energy_cal": _energy_cal_jsonable(getattr(state, "energy_cal", {})),
        "energy_cal_points": _cal_points_jsonable(
            getattr(state, "energy_cal_points", {})),
        "efficiency": dict(getattr(state, "efficiency", {}) or {}),
        "efficiency_curves": configfile.efficiency_curve_map(
            getattr(state, "efficiency_curves", {}) or {}),
        "nuclide_assignments": configfile.nuclide_assignment_map(
            getattr(state, "nuclide_assignments", {}) or {}),
        "measurement_times": configfile.measurement_time_map(
            getattr(state, "measurement_times", {}) or {}),
    }


def _state_jsonable(state: GuiState, stored: dict) -> dict:
    """The complete working state as config keys: ``config1``/``config2`` (on
    top of the *stored* config as template, so keys the GUI does not surface
    — legacy config2 keys, extra config1 slots — survive) plus the modern
    extras."""
    tmpl1, tmpl2 = _classic_parts(stored)
    config1, config2 = state.to_config(tmpl1, tmpl2)
    return dict({"config1": config1, "config2": config2},
                **_extras_jsonable(state))


def save_state(state: GuiState, overwrite_unread: bool = False) -> None:
    """Persist a :class:`GuiState` into the shared ``plotConfig.json`` — rows,
    settings, user ROIs, calibration overrides and efficiency in ONE read and
    ONE write (atomic: the file is the old or the new state, never a mix).

    Raises (``OSError`` …) when the file cannot be read or written, so the
    caller can tell the user instead of losing the settings silently. Raises
    :class:`ConfigNotLoaded` without touching the file while the file could
    not be read when the GUI loaded its state (:func:`unread_problem`) —
    unless *overwrite_unread* (the user agreed); a successful write then
    ends that condition."""
    problem = unread_problem()
    if problem and not overwrite_unread:
        raise ConfigNotLoaded(Msg("msg.core.not_saved_unread",
                                  name=os.path.basename(_MODERN_STORE),
                                  problem=problem))
    _update_store(lambda stored: stored.update(_state_jsonable(state, stored)),
                  strict=True)
    _UNREAD.pop(_MODERN_STORE, None)
    _UNREAD_NOTICES.pop(_MODERN_STORE, None)


def export_config(path, state: GuiState) -> None:
    """Write the working state as a stand-alone configuration ``.json`` to
    *path* ("Save configuration as…") — a template that can be applied later
    by drop, menu, command line or automation. ``plotConfig.json`` is not
    touched. Saved sessions, recent files and window preferences stay in the
    program's own file and are not part of a template."""
    configfile.write_json_atomic(path, _state_jsonable(state, _raw_read()),
                                 indent=2)


def apply_config_file(path, current_state: GuiState | None = None,
                      persist: bool = True) -> dict:
    """Apply the configuration ``.json`` *path* — the one entry point for the
    GUI (drop, menu), the program start and the headless automation; the work
    is :func:`plotspe.core.configfile.apply_config_file`.

    Returns the resulting config object; raises :class:`ConfigError` (nothing
    changed) when *path* is not a usable configuration. With *current_state*
    the running GUI's working state is saved first, so that it is what
    ``plotConfig.previous.json`` keeps — except while the config file could
    not be read at start (:func:`unread_problem`): the window then shows
    defaults, and the file's own content is what ``previous`` must keep.
    ``persist=False`` changes nothing on disk (automation)."""
    save_current = None
    if current_state is not None and not unread_problem():
        save_current = lambda: save_state(current_state)  # noqa: E731
    return configfile.apply_config_file(
        path, _MODERN_STORE, _P.EXTRA_CONFIG[0], persist=persist,
        save_current=save_current)


def config_path() -> str:
    """The config file in effect (``plotConfig.json``)."""
    return _MODERN_STORE


def previous_config_path() -> str:
    """``plotConfig.previous.json`` beside the config file in effect."""
    return configfile.previous_path(_MODERN_STORE)


def rescue_unreadable_config():
    """Move a config file with unusable content aside now (program start)
    instead of at the first write; returns the rescue path or ``None``. A
    file that cannot be read right now is left alone (:func:`load_state`
    notices it)."""
    try:
        return configfile.rescue_unreadable(_MODERN_STORE)
    except ConfigUnavailable:
        return None
    except OSError as e:
        print(tr("msg.console.gui_not_moved") % shown(e))
        return None


def remove_stale_temp_files() -> list:
    """Program start: remove temp files a hard-killed write of the config
    left behind (:func:`plotspe.core.configfile.remove_stale_temp_files`,
    A012 punkt 18). Returns the removed paths."""
    return configfile.remove_stale_temp_files(_MODERN_STORE)


def take_rescue_notices() -> list:
    """Paths an unreadable config file was moved to since the last call —
    each is reported to the user once."""
    return configfile.take_rescued(_MODERN_STORE)


def default_settings() -> dict:
    """A fresh copy of the tkinter DEFAULT settings dict (config2[0])."""
    return dict(_P.EXTRA_CONFIG[0])


# --------------------------------------------------------------------------- #
# Modern-only store: recent files + named sessions (feature 3)
# --------------------------------------------------------------------------- #
def _migrate_legacy_store() -> None:
    """Once per run: if an old separate ``plotSPE_modern.json`` exists, fold its
    modern keys into the shared config (without overwriting keys already there)
    and rename it to ``.migrated`` so it is not folded in again."""
    global _migrated
    if _migrated:
        return
    _migrated = True
    # Only migrate the real shared config; when a test points _MODERN_STORE at
    # an isolated tmp file, never touch the user's actual plotSPE_modern.json.
    if _MODERN_STORE != _P.CONFIG_FILE or not os.path.exists(_LEGACY_STORE):
        return
    try:
        with open(_LEGACY_STORE, "r", encoding="utf-8") as f:
            legacy = json.load(f)
        if not isinstance(legacy, dict):
            return

        def fold_in(stored):
            for key in _MODERN_KEYS:
                if key in legacy:
                    stored.setdefault(key, legacy[key])
        _update_store(fold_in, strict=True)
        os.replace(_LEGACY_STORE, _LEGACY_STORE + ".migrated")
    except Exception as e:
        print(tr("msg.console.gui_not_migrated") % shown(e))


def _raw_read() -> dict:
    """The config file's content for READING; ``{}`` when it is missing,
    unusable or cannot be read right now (the file is left alone here — see
    _update_store)."""
    try:
        return configfile.read_object(_MODERN_STORE) or {}
    except (ConfigError, ConfigUnavailable):
        return {}


# top-level key -> the type its value must have to be used
_STORE_TYPES = {"recent_files": list, "sessions": dict, "ui": dict,
                "user_rois": dict, "energy_cal": dict,
                "energy_cal_points": dict, "efficiency": dict,
                "efficiency_curves": dict, "nuclide_assignments": dict,
                "measurement_times": dict, "nuclide_database": str,
                "nuclide_library": list, "batch_eval": dict,
                "language": str}


def _section(store: dict, key: str):
    """``store[key]`` — replaced by an empty one first when it is missing or
    of a type the program cannot use (a hand-edited file)."""
    if not isinstance(store.get(key), _STORE_TYPES[key]):
        store[key] = _STORE_TYPES[key]()
    return store[key]


def _read_store() -> dict:
    """The config file's content for the getters: always ``recent_files``
    (text entries only) and ``sessions``; extras of an unusable type are
    empty. Only read — writers use :func:`_update_store`."""
    _migrate_legacy_store()
    store = _raw_read()
    for key in _STORE_TYPES:
        if key in store or key in ("recent_files", "sessions"):
            _section(store, key)
    store["recent_files"] = [p for p in store["recent_files"]
                             if isinstance(p, str)]
    return store


def _update_store(change, strict: bool = False,
                  mirrors_window: bool = False) -> None:
    """THE way the config file gets written from here: ONE read of the file
    (``configfile.load_for_update``), ``change(stored)`` alters what the
    caller owns in that object, ONE atomic write of the whole object — keys
    the caller does not manage survive exactly as read.

    * Unusable content is moved aside first, never overwritten.
    * A file that cannot be read right now is not written at all — nothing
      ever lays a half-empty object over a sound but locked file.
    * *mirrors_window*: the change copies a part of the window's working
      state (user ROIs, calibration, efficiency) over the stored one. That
      is skipped while the file could not be read at start
      (:func:`unread_problem`) — the window's part is then built on
      defaults, not on the user's data.

    A failure is printed and swallowed — the small setters run inside GUI
    event handlers — unless *strict*, where it is raised."""
    try:
        problem = unread_problem() if mirrors_window else None
        if problem:
            raise ConfigNotLoaded(Msg("msg.core.not_written_while",
                                      problem=problem))
        stored = configfile.load_for_update(_MODERN_STORE)
        change(stored)
        configfile.write_json_atomic(_MODERN_STORE, stored, indent=2)
    except Exception as e:
        if strict:
            raise
        print(tr("msg.console.gui_not_written") % shown(e))


def _write_store(keys: dict, strict: bool = False) -> None:
    """Set the top-level *keys* in the config file (one read, one write via
    :func:`_update_store`); every other key stays as read."""
    _update_store(lambda stored: stored.update(keys), strict=strict)


def get_recent_files() -> list[str]:
    return _read_store().get("recent_files", [])


def add_recent_files(paths) -> None:
    """Put *paths* at the top of "Recent files" (newest first, at most
    ``_MAX_RECENT``). Every entry — new and already stored — is spelled with
    the same :func:`normalize_spectrum_path` the spectrum list uses, and one
    file appears once: on Windows ``C:/x.spe``, ``C:\\x.spe`` and ``c:\\X.spe``
    are the same entry (compared via ``normcase``)."""
    # the last of *paths* ends up on top, as before; then the stored entries
    newest_first = [p for p in reversed(list(paths)) if p]

    def change(stored):
        recent, seen = [], set()
        for p in newest_first + _section(stored, "recent_files"):
            if not p or not isinstance(p, str):
                continue
            p = normalize_spectrum_path(p)
            key = os.path.normcase(p)
            if key not in seen:
                seen.add(key)
                recent.append(p)
        stored["recent_files"] = recent[:_MAX_RECENT]
    _update_store(change)


def list_sessions() -> list[str]:
    return sorted(_read_store().get("sessions", {}).keys())


def save_session(name: str, state: GuiState) -> None:
    """Save the full working state under ``name`` (rows + settings + the
    user-ROI mapping + calibration overrides/points + efficiency settings)."""
    def change(stored):
        config1, config2 = state.to_config(*_classic_parts(stored))
        _section(stored, "sessions")[name] = dict(
            {"config1": config1, "config2": config2},
            **_extras_jsonable(state))
    _update_store(change)


def load_session(name: str) -> GuiState | None:
    """The saved session *name* as a :class:`GuiState` — ``None`` when there
    is none or it holds no usable configuration. Values the program cannot
    use are made safe first (as for the config file itself), so a session
    always loads completely or not at all."""
    store = _read_store()
    data = store["sessions"].get(name)
    if not isinstance(data, dict):
        return None
    parts = configfile.usable_parts(data, _P.EXTRA_CONFIG[0])
    if parts is None:
        print(tr("msg.console.gui_session_unusable") % (name,))
        return None
    eff = data["efficiency"] if "efficiency" in data else store.get("efficiency")
    state = GuiState.from_config(*parts, legacy_mode=_mode_of(eff))
    if "user_rois" in data:
        state.user_rois = _user_rois_from_jsonable(data["user_rois"])
    else:  # sessions predating user ROIs: keep the store's current mapping
        state.user_rois = _user_rois_from_jsonable(store.get("user_rois"))
    # Sessions predating the calibration feature keep the store's mappings,
    # exactly like the user-ROI fallback above.
    state.energy_cal = _energy_cal_from_jsonable(
        data["energy_cal"] if "energy_cal" in data else store.get("energy_cal"))
    state.energy_cal_points = _cal_points_from_jsonable(
        data["energy_cal_points"] if "energy_cal_points" in data
        else store.get("energy_cal_points"))
    state.efficiency = dict(eff) if isinstance(eff, dict) else {}
    # sessions predating per-spectrum curves keep the store's, like above
    state.efficiency_curves = configfile.efficiency_curve_map(
        data["efficiency_curves"] if "efficiency_curves" in data
        else store.get("efficiency_curves"))
    # sessions predating the decay correction (A008) keep the store's too
    state.nuclide_assignments = configfile.nuclide_assignment_map(
        data["nuclide_assignments"] if "nuclide_assignments" in data
        else store.get("nuclide_assignments"))
    state.measurement_times = configfile.measurement_time_map(
        data["measurement_times"] if "measurement_times" in data
        else store.get("measurement_times"))
    # sessions predating the batch evaluation (A024) keep the store's too
    state.batch_eval = _batch_eval_of(
        data["batch_eval"] if "batch_eval" in data else store.get("batch_eval"))
    return state


def set_extras(state: GuiState) -> None:
    """Store the per-file extras of *state* — user ROIs, calibration
    overrides and points, shared efficiency, per-spectrum efficiency curves,
    nuclide assignments and timestamps (A008) —
    in ONE read and ONE write (loading a session, A004). Like the
    single setters it mirrors the window and so is skipped while the config
    file could not be read at start."""
    extras = _extras_jsonable(state)
    _update_store(lambda stored: stored.update(extras), mirrors_window=True)


def delete_session(name: str) -> None:
    _update_store(lambda stored: _section(stored, "sessions").pop(name, None))


# --------------------------------------------------------------------------- #
# Modern-only user ROIs: per-file channel intervals set after the measurement.
# Stored OUTSIDE the .spe files (measurement data stays untouched) and outside
# plotConfig.json (byte-compatibility with the tkinter GUI), under the store's
# top-level "user_rois" key: {"<absolute path>": [[lo, hi], ...], ...}.
# --------------------------------------------------------------------------- #
def _user_rois_jsonable(user_rois) -> dict:
    return {path: [[int(lo), int(hi)] for lo, hi in intervals]
            for path, intervals in user_rois.items() if intervals}


def _user_rois_from_jsonable(raw) -> dict:
    out = {}
    for path, intervals in (raw.items() if isinstance(raw, dict) else ()):
        try:
            merged = normalize_user_rois(
                (int(pair[0]), int(pair[1])) for pair in intervals)
        except (TypeError, ValueError, IndexError):
            continue
        if merged:
            out[str(path)] = merged
    return out


def get_user_rois() -> dict:
    """The stored user-ROI mapping, normalized (malformed entries dropped)."""
    return _user_rois_from_jsonable(_read_store().get("user_rois", {}))


def set_user_rois(user_rois) -> None:
    """Replace the stored user-ROI mapping (single read, single write)."""
    mapping = _user_rois_jsonable(user_rois)
    _update_store(lambda stored: stored.update(user_rois=mapping),
                  mirrors_window=True)


# --------------------------------------------------------------------------- #
# Modern-only energy-calibration overrides + fit points. Stored OUTSIDE the
# .spe files (measurement data stays untouched) and outside plotConfig.json,
# under the store's top-level keys:
#   "energy_cal":        {"<absolute path>": [k0, k1, k2], ...}
#   "energy_cal_points": {"<absolute path>": [{"channel": .., ...}, ...], ...}
# --------------------------------------------------------------------------- #
_POINT_KEYS = ("channel", "channel_sigma", "energy_kev", "energy_sigma",
               "label")


def _energy_cal_jsonable(energy_cal) -> dict:
    return {path: [float(k) for k in coeffs]
            for path, coeffs in (energy_cal or {}).items() if coeffs}


def _energy_cal_from_jsonable(raw) -> dict:
    """The stored overrides as ``{path: [k0, k1, k2]}``. An entry that is
    no list of at least two numbers is left out — so is one with a cubic
    term other than 0 (only a hand-edited file has one), with a note on the
    console instead of being cut to three coefficients (A037 Punkt 5)."""
    from plotspe.core.energy_cal import override_koeff
    out = {}
    for path, coeffs in (raw.items() if isinstance(raw, dict) else ()):
        if not isinstance(coeffs, list) or len(coeffs) < 2:
            continue
        try:
            k = override_koeff(coeffs)
        except (TypeError, ValueError) as exc:
            print(tr("msg.console.energy_cal_unused") % (path, shown(exc)))
            continue
        out[str(path)] = list(k)
    return out


def _cal_points_jsonable(cal_points) -> dict:
    out = {}
    for path, points in (cal_points or {}).items():
        rows = [{key: p.get(key) for key in _POINT_KEYS} for p in points]
        if rows:
            out[str(path)] = rows
    return out


def _cal_points_from_jsonable(raw) -> dict:
    out = {}
    for path, points in (raw.items() if isinstance(raw, dict) else ()):
        rows = []
        for p in (points if isinstance(points, list) else ()):
            try:
                rows.append({
                    "channel": float(p["channel"]),
                    "channel_sigma": (None if p.get("channel_sigma") is None
                                      else float(p["channel_sigma"])),
                    "energy_kev": float(p["energy_kev"]),
                    "energy_sigma": (None if p.get("energy_sigma") is None
                                     else float(p["energy_sigma"])),
                    "label": str(p.get("label") or ""),
                })
            except (TypeError, ValueError, KeyError):
                continue
        if rows:
            out[str(path)] = rows
    return out


def get_energy_cal() -> dict:
    """The stored calibration-override mapping (malformed entries dropped)."""
    return _energy_cal_from_jsonable(_read_store().get("energy_cal", {}))


def set_energy_cal(energy_cal) -> None:
    mapping = _energy_cal_jsonable(energy_cal)
    _update_store(lambda stored: stored.update(energy_cal=mapping),
                  mirrors_window=True)


def get_energy_cal_points() -> dict:
    return _cal_points_from_jsonable(
        _read_store().get("energy_cal_points", {}))


def set_energy_cal_points(cal_points) -> None:
    mapping = _cal_points_jsonable(cal_points)
    _update_store(lambda stored: stored.update(energy_cal_points=mapping),
                  mirrors_window=True)


# --------------------------------------------------------------------------- #
# Modern-only SHARED efficiency settings, under the store's "efficiency" key:
# {"mode": "scalar"|"curve", "curve": EffCurve.to_dict()|None, "points": [...]}
# "curve" is the shared curve, "mode" the mode new spectra get (A004).
# --------------------------------------------------------------------------- #
def get_efficiency() -> dict:
    eff = _read_store().get("efficiency", {})
    return dict(eff) if isinstance(eff, dict) else {}


def set_efficiency(efficiency) -> None:
    settings = dict(efficiency or {})
    _update_store(lambda stored: stored.update(efficiency=settings),
                  mirrors_window=True)


# Each spectrum's OWN efficiency curve (A004), under "efficiency_curves":
# {"<user_roi_key(path)>": {"curve": EffCurve.to_dict()|None, "points": [...]}}
def get_efficiency_curves() -> dict:
    return configfile.efficiency_curve_map(
        _read_store().get("efficiency_curves", {}))


def set_efficiency_curves(efficiency_curves) -> None:
    mapping = configfile.efficiency_curve_map(efficiency_curves)
    _update_store(lambda stored: stored.update(efficiency_curves=mapping),
                  mirrors_window=True)


# --------------------------------------------------------------------------- #
# Modern-only UI preferences (window geometry, splitter, theme, ...)
# An old "help_language" key (multilingual help, removed in A032) is simply
# never read again.
# --------------------------------------------------------------------------- #
def get_ui_pref(key: str, default=None):
    """Read one UI preference from the modern store's ``ui`` section."""
    return _read_store().get("ui", {}).get(key, default)


def set_ui_prefs(**prefs) -> None:
    """Merge the given UI preferences into the modern store (single read,
    single write)."""
    _update_store(lambda stored: _section(stored, "ui").update(prefs))


# The marker of the former one-time automation note (A009,
# "ui.automation_hint_shown") is no longer read since A027 removed the
# note; an older file keeps it untouched under "ui" (A033: its reader and
# writer, used only by tests any more, are gone).


# --------------------------------------------------------------------------- #
# The language of the user interface (A039): top-level key "language" —
# "en" or "de". Missing (an older config) or unusable = English, so an old
# config looks exactly as before. Like the nuclide database a setting of
# this computer: templates and sessions do not carry it.
# --------------------------------------------------------------------------- #
def get_language() -> str:
    """The stored language code; ``"en"`` when the config has none or one
    plotSPE does not know."""
    from plotspe import i18n
    return i18n.normalize_language(_read_store().get("language")) or i18n.DEFAULT


def set_language(code) -> None:
    """Store the language *code* (normalized; an unknown one as English);
    one read, one write, a failure is printed, never raised."""
    from plotspe import i18n
    value = i18n.normalize_language(code) or i18n.DEFAULT
    _update_store(lambda stored: stored.update(language=value))


# --------------------------------------------------------------------------- #
# The nuclide database (A025): top-level key "nuclide_database" — the path of
# a NucDB folder, "" = automatic (NUCDB-SPEC 2). A setting of this computer:
# templates and sessions do not carry it (configfile.merge_config keeps keys
# it does not know as they are).
# --------------------------------------------------------------------------- #
def get_nuclide_database() -> str:
    """The configured nuclide database path ("" = automatic)."""
    value = _read_store().get("nuclide_database", "")
    return value.strip() if isinstance(value, str) else ""


def set_nuclide_database(path) -> None:
    """Store the nuclide database path ("" or None = automatic); one read,
    one write, a failure is printed, never raised."""
    value = str(path or "").strip()
    _update_store(lambda stored: stored.update(nuclide_database=value))


# --------------------------------------------------------------------------- #
# The nuclide library (A026): top-level key "nuclide_library" — the list of
# the library's nuclide names. Missing (an older config, or the default
# chosen again) = the default library (core.nuclides.DEFAULT_LIBRARY). Like
# the database a setting of this computer, read by the window AND by the
# automation/batch start (plotspe.automation).
# --------------------------------------------------------------------------- #
def get_nuclide_library():
    """The stored library as a tuple of names — the default library when
    the config has none (or an unusable one)."""
    from plotspe.core import nuclides
    return nuclides.normalize_library(_read_store().get("nuclide_library"))


def set_nuclide_library(names) -> None:
    """Store the library; the default library removes the key (so a reset
    leaves the file as an older plotSPE wrote it)."""
    from plotspe.core import nuclides
    library = nuclides.normalize_library(names)

    def store(stored):
        if library == nuclides.DEFAULT_LIBRARY:
            stored.pop("nuclide_library", None)
        else:
            stored["nuclide_library"] = list(library)
    _update_store(store)


# --------------------------------------------------------------------------- #
# Decay correction (A008): the nuclide assignment of each peak area and the
# user's timestamp of each spectrum, under the top-level keys
#   "nuclide_assignments": {"<user_roi_key>": {"lo-hi": {...}, ...}, ...}
#   "measurement_times":   {"<user_roi_key>": {"stamp", "is_end", "target"}}
# --------------------------------------------------------------------------- #
def get_nuclide_assignments() -> dict:
    return configfile.nuclide_assignment_map(
        _read_store().get("nuclide_assignments", {}))


def get_measurement_times() -> dict:
    return configfile.measurement_time_map(
        _read_store().get("measurement_times", {}))


def set_decay(state: GuiState) -> None:
    """Store the nuclide assignments and timestamps of *state* — ONE read,
    ONE write; mirrors the window like the other per-file setters (skipped
    while the config file could not be read at start)."""
    assignments = configfile.nuclide_assignment_map(state.nuclide_assignments)
    times = configfile.measurement_time_map(state.measurement_times)
    _update_store(lambda stored: stored.update(
        nuclide_assignments=assignments, measurement_times=times),
        mirrors_window=True)


# --------------------------------------------------------------------------- #
# The batch evaluation (A024): top-level key "batch_eval" — target energies,
# tolerance, FWHM, threshold, evaluation width, output format and the mode
# the dialog starts with (batch_eval.config_of). Missing (an older config) =
# the defaults of A023; read by the window's dialog AND by the automation
# modes "Auto peak evaluation"/"Auto ROI evaluation". A .json configuration
# can bring its own (configfile.merge_config).
# --------------------------------------------------------------------------- #
def get_batch_eval():
    """The stored settings as a dict (``batch_eval.config_of``), or None
    when the config has none (or an unusable or empty value)."""
    return _batch_eval_of(_read_store().get("batch_eval") or None)


def set_batch_eval(value) -> None:
    """Store the settings (a dict as from ``batch_eval.config_of``) — one
    read, one write; a failure is printed, never raised."""
    value = _batch_eval_of(value)
    if value is None:
        return
    _update_store(lambda stored: stored.update(batch_eval=value))
