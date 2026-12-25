"""Safe reading, writing and applying of the program's JSON configuration.

GUI-free. Three jobs:

* **Never lose the config.** :func:`write_json_atomic` writes into a temp file
  beside the target and swaps it in with ``os.replace`` — a crash, a full disk
  or a serialisation error mid-write leaves the previous file untouched. An
  existing file whose CONTENT is unusable is moved aside as
  ``<name>.corrupt-<date>-<time>.json`` before anything is written in its place
  (:func:`load_for_update`), never silently overwritten. A file that merely
  cannot be READ right now (locked, no permission — :class:`ConfigUnavailable`)
  is neither moved nor written: it may be perfectly sound.
* **Recognise a configuration.** :func:`read_config_template` reads a ``.json``
  handed to the program and says in plain words why it cannot be used.
* **Apply a configuration.** :func:`apply_config_file` is the ONE way a passed
  ``.json`` becomes the working configuration — the GUI (drop, menu), the
  program start and the headless automation all call it.

The config layout itself (``config1`` rows, ``config2[0]`` settings, further
top-level keys for the modern extras) is unchanged.
"""

from __future__ import annotations

import copy
import errno
import json
import os
import re
import secrets
import shutil
import time

from plotspe.core.decay import (
    clean_assignment, clean_measurement_time, is_area_key,
)
from plotspe.core.units import x2_unit_of
from plotspe.core.axis_transform import y2_mode_of


class ConfigError(ValueError):
    """The CONTENT of a configuration file cannot be used (not UTF-8, not
    JSON, not an object, not a plotSPE configuration). ``str(exc)`` is a
    complete, user-readable sentence naming the file. Only such a file is
    ever moved aside as ``corrupt-``."""


class ConfigUnavailable(OSError):
    """A configuration file exists but cannot be READ right now — locked by
    another process (Windows sharing violation while a second instance saves,
    a virus scanner), no permission, an I/O error. Nothing is known about its
    content, so it is neither moved aside nor overwritten: whoever gets this
    must not write. ``str(exc)`` is a user-readable sentence naming the
    file."""


# --------------------------------------------------------------------------- #
# Reading
# --------------------------------------------------------------------------- #
# Pauses before retrying to open a config file that could not be opened: on
# Windows another plotSPE swapping in its new config (os.replace) or a scanner
# blocks the file for a few milliseconds.
_READ_RETRY_DELAYS = (0.05, 0.1, 0.2, 0.4)


def _read_text(path):
    for delay in _READ_RETRY_DELAYS + (None,):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                return f.read()
        except FileNotFoundError:
            raise
        except OSError:
            if delay is None:
                raise
            time.sleep(delay)


def read_object(path):
    """The JSON object stored in *path*.

    ``None`` when there is nothing to read (no such file, or an empty one —
    the leftover of an interrupted write by an older version). Raises
    :class:`ConfigError` when the content is unusable: not UTF-8, not JSON,
    or JSON that is not an object; :class:`ConfigUnavailable` when the file
    cannot be read at all (after a few short retries). A UTF-8 byte-order
    mark (Windows editors) is tolerated."""
    name = os.path.basename(os.fspath(path))
    try:
        text = _read_text(path)
    except FileNotFoundError:
        return None
    except UnicodeDecodeError:
        raise ConfigError("%s is not a UTF-8 text file" % name) from None
    except OSError as e:
        raise ConfigUnavailable("%s cannot be read right now (%s)"
                                % (name, e.strerror or e)) from e
    if not text.strip():
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ConfigError("%s is not valid JSON (line %d, column %d: %s)"
                          % (name, e.lineno, e.colno, e.msg)) from None
    except (ValueError, RecursionError) as e:
        raise ConfigError("%s is not valid JSON (%s)" % (name, e)) from None
    if not isinstance(data, dict):
        raise ConfigError("%s does not contain a JSON object" % name)
    return data


# --------------------------------------------------------------------------- #
# Writing
# --------------------------------------------------------------------------- #
# Pauses before retrying os.replace after a PermissionError: on Windows the
# swap fails while another process (a second instance reading the config, a
# virus scanner, an indexer) holds the target open for a moment.
_REPLACE_RETRY_DELAYS = (0.05, 0.1, 0.2, 0.4)


def write_json_atomic(path, data, indent=4):
    """Write *data* as JSON to *path* so that the file is always either the
    complete old or the complete new content.

    The text goes into a temp file in the same folder (same volume, so the
    swap is a rename), is flushed to disk and then replaces the target in one
    step. On ANY failure — data that cannot be serialised, disk full, a
    write-protected or locked target — the previous file stays exactly as it
    was, no temp file is left behind, and the error is raised.

    A write-protected target is refused on every platform (POSIX would let
    the rename through because only the folder's permission counts). A
    symbolic link is written through, not replaced by a plain file."""
    path = os.fspath(path)
    if os.path.islink(path):
        path = os.path.realpath(path)
    if os.path.exists(path) and not os.access(path, os.W_OK):
        raise PermissionError(errno.EACCES, "file is write-protected", path)
    tmp = "%s.%d-%s.tmp" % (path, os.getpid(), secrets.token_hex(4))
    try:
        # "x": the temp file must be new; text mode with the platform's line
        # endings, exactly like the plain open(path, "w") this replaces
        with open(tmp, "x", encoding="utf-8") as f:
            json.dump(data, f, indent=indent)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass  # some network/virtual file systems cannot sync
        if os.path.exists(path):
            try:
                shutil.copymode(path, tmp)  # keep the file's permissions
            except OSError:
                pass
        _replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# A temp file of write_json_atomic that a hard-killed write left behind
# ("<config>.<pid>-<8 hex>.tmp") is removed at the next program start — only
# this pattern, and only when it is older than this (a second instance may
# be writing right now; a write takes milliseconds). A012 punkt 18.
STALE_TEMP_AGE_S = 300


def remove_stale_temp_files(path, max_age_s=STALE_TEMP_AGE_S, now=None):
    """Remove the leftover temp files of :func:`write_json_atomic` for the
    config *path* (``<name>.<pid>-<8 hex digits>.tmp`` in its folder) whose
    last change is more than *max_age_s* seconds ago. Nothing else is
    touched; a file that cannot be removed is skipped. Returns the removed
    paths."""
    path = os.fspath(path)
    folder = os.path.dirname(os.path.abspath(path))
    pattern = re.compile(re.escape(os.path.basename(path))
                         + r"\.\d+-[0-9a-f]{8}\.tmp\Z")
    now = time.time() if now is None else now
    removed = []
    try:
        names = os.listdir(folder)
    except OSError:
        return removed
    for name in names:
        if not pattern.match(name):
            continue
        full = os.path.join(folder, name)
        try:
            if not os.path.isfile(full) or now - os.path.getmtime(full) <= max_age_s:
                continue
            os.remove(full)
        except OSError:
            continue
        removed.append(full)
    return removed


def _replace(src, dst):
    for delay in _REPLACE_RETRY_DELAYS:
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(delay)
    os.replace(src, dst)


def _sibling(path, tag):
    """``<stem>.<tag><ext>`` beside *path*: ``plotConfig.json`` + ``previous``
    -> ``plotConfig.previous.json``."""
    root, ext = os.path.splitext(os.fspath(path))
    return "%s.%s%s" % (root, tag, ext)


def previous_path(config_path):
    """Where the working state from before the last applied configuration is
    kept (overwritten each time)."""
    return _sibling(config_path, "previous")


# (config path as given, where its unreadable predecessor went) — read once by
# the GUI to tell the user, see take_rescued().
_RESCUED = []


def stored_problem(data):
    """``None`` if *data* (the content of the program's OWN config file) can
    be used: the classic part (``config1``/``config2``) is either absent — a
    file holding only the modern extras so far — or a valid configuration
    (:func:`config_problem`). Otherwise what is wrong with it."""
    if "config1" not in data and "config2" not in data:
        return None
    return config_problem(data)


def read_stored(path):
    """The content of the program's own config file *path* (``None`` when
    there is none), checked like a template: raises :class:`ConfigError`
    when its content cannot be used (:func:`read_object`,
    :func:`stored_problem`) and :class:`ConfigUnavailable` when it cannot be
    read right now."""
    data = read_object(path)
    if data is not None:
        problem = stored_problem(data)
        if problem:
            raise ConfigError("%s is not a usable plotSPE configuration: %s"
                              % (os.path.basename(os.fspath(path)), problem))
    return data


def rescue_unreadable(path, now=None):
    """If the CONTENT of *path* cannot be used as the program's config
    (:func:`read_stored` raises :class:`ConfigError`), move the file aside as
    ``<stem>.corrupt-<YYYYMMDD-HHMMSS><ext>`` and return that new path;
    otherwise return ``None`` and touch nothing.

    A file that cannot be read at all is NOT moved — it may be perfectly
    sound and only locked for a moment: :class:`ConfigUnavailable` is raised
    instead. Raises ``OSError`` as well when the file cannot be moved. In both
    cases the caller must not write, so the file is never overwritten."""
    path = os.fspath(path)
    try:
        read_stored(path)
        return None
    except ConfigError:
        pass
    stamp = time.strftime("%Y%m%d-%H%M%S", now or time.localtime())
    target, n = _sibling(path, "corrupt-" + stamp), 1
    while os.path.exists(target):
        n += 1
        target = _sibling(path, "corrupt-%s-%d" % (stamp, n))
    os.replace(path, target)
    _RESCUED.append((path, target))
    return target


def take_rescued(path):
    """The rescue copies made for *path* since the last call (each reported
    once), oldest first."""
    path = os.fspath(path)
    mine = [target for source, target in _RESCUED if source == path]
    _RESCUED[:] = [(s, t) for s, t in _RESCUED if s != path]
    return mine


def load_for_update(path):
    """The JSON object in *path* as the starting point for rewriting the file
    (``{}`` when there is none) — read ONCE; the writer changes what it owns
    in it and writes the whole object back. The step every config writer
    starts with:

    * a file whose content is unusable is moved aside first
      (:func:`rescue_unreadable`), so the write that follows cannot destroy
      it;
    * a file that cannot be read right now raises :class:`ConfigUnavailable`
      — the writer must give up, nothing is moved or written."""
    try:
        return read_stored(path) or {}
    except ConfigError:
        if rescue_unreadable(path) is None:
            # sound by now (another instance replaced it): start from that
            return read_stored(path) or {}
        return {}


# --------------------------------------------------------------------------- #
# A passed .json as configuration
# --------------------------------------------------------------------------- #
def config_problem(data):
    """``None`` if *data* is a usable program configuration, else what is
    wrong with it (a phrase completing "<file> is not a plotSPE
    configuration: …")."""
    if not isinstance(data, dict):
        return "it does not contain a JSON object"
    config1, config2 = data.get("config1"), data.get("config2")
    if not isinstance(config1, list):
        return "'config1' (the spectrum rows) is missing"
    if not all(isinstance(row, dict) for row in config1):
        return "'config1' holds something other than spectrum rows"
    if not isinstance(config2, list) or not config2 or not isinstance(config2[0], dict):
        return "'config2' (the settings) is missing or empty"
    return None


def read_config_template(path):
    """Read and check a configuration ``.json`` handed to the program.

    Returns its content. Raises :class:`ConfigError` (message names the file
    and the reason) when it does not exist, is empty, is not JSON, or is not
    a plotSPE configuration. The file is only read, never changed."""
    name = os.path.basename(os.fspath(path))
    if not os.path.isfile(path):
        raise ConfigError("%s does not exist" % name)
    data = read_object(path)
    if data is None:
        raise ConfigError("%s is empty" % name)
    problem = config_problem(data)
    if problem:
        raise ConfigError("%s is not a plotSPE configuration: %s" % (name, problem))
    return data


def _row(entry):
    """One ``config1`` row of a template, with the fields the program reads
    as text made text (a template may be hand-written)."""
    row = copy.deepcopy(entry)
    for key, fallback in (("file_path", ""), ("small_text", ""),
                          ("dropdown_value", "line")):
        if key in row and not isinstance(row[key], str):
            row[key] = fallback
    if "button_color" in row and not isinstance(row["button_color"], str):
        row["button_color"] = None
    if "enabled" in row:
        row["enabled"] = _flag(row["enabled"], True)
    if "efficiency" in row:
        row["efficiency"] = _efficiency_text(row["efficiency"])
    if "eff_mode" in row:
        mode = row["eff_mode"]
        mode = mode.strip().lower() if isinstance(mode, str) else None
        row["eff_mode"] = mode if mode in ("scalar", "curve") else None
    if "y_axis" in row:
        row["y_axis"] = y_axis_of(row["y_axis"])
    if "show_roi" in row:
        row["show_roi"] = show_roi_of(row["show_roi"])
    return row


def y_axis_of(value):
    """The y axis a spectrum row is plotted on (A005): ``1`` (primary) or
    ``2`` (secondary). A hand-written ``2``, ``2.0`` or ``"2"`` is 2, the
    same for 1; anything else — missing, yes/no, another number, text — is
    the primary axis 1."""
    if isinstance(value, bool):
        return 1
    if isinstance(value, (int, float)):
        return 2 if value == 2 else 1
    if isinstance(value, str):
        return 2 if value.strip() == "2" else 1
    return 1


def show_roi_of(value):
    """Whether a spectrum row's ROIs are coloured in the plot (A030, the
    row's "ROI" switch; the global "Display ROI" stays the main switch).
    Missing (a config written before A030), ``null`` or anything that is
    no clear yes/no is *on* — an old config looks exactly as before; a
    hand-written ``"false"``/``"no"``/``0`` is off. A blank text ``""`` says
    nothing either, so it is *on* too (A033 Punkt 8; before, it counted as
    the "no" of :func:`_flag` — that reading stays for ``enabled``, whose
    blank meant off in the original program, ``bool("")``)."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return True
    flag = _flag(value, True)
    if isinstance(flag, (int, float)):
        return bool(flag)
    return True


def _efficiency_text(value):
    """A row's own efficiency divisor as the program keeps it — text, like
    ``eff_var``: a hand-written number becomes its text (``2`` -> ``"2"``),
    anything else (yes/no, a list, an object, blank) becomes ``None``, which
    the program reads as "not set" (the row takes ``eff_var``)."""
    if isinstance(value, str):
        return value if value.strip() else None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return None


_NO_DEFAULT = object()
_TRUE_WORDS = ("true", "1", "yes", "on")
_FALSE_WORDS = ("false", "0", "no", "off", "")


def _flag(value, default):
    """A yes/no value as the program reads it (``bool(value)``): a
    hand-written ``"false"`` would be ``True`` there, so text is read as the
    word it is; a word that is no yes/no, a list or an object fall back to
    *default*. Booleans, numbers and ``null`` stay exactly as they are."""
    if isinstance(value, str):
        word = value.strip().lower()
        return True if word in _TRUE_WORDS else False if word in _FALSE_WORDS else default
    if isinstance(value, (list, dict)):
        return default
    return value


def _setting(value, default):
    """One ``config2`` value of a template, type-matched to the program's
    default for that key: text settings stay text (a hand-written ``100``
    becomes ``"100"``), yes/no settings stay yes/no (``"false"`` is false,
    :func:`_flag`), anything unusable falls back to the default. Keys the
    program has no default for pass through unchanged."""
    if default is _NO_DEFAULT:
        return copy.deepcopy(value)
    if isinstance(default, bool):
        return _flag(value, default)
    if isinstance(default, str):
        if isinstance(value, str):
            return value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        return default
    if default is None:  # a colour that may be unset
        return value if isinstance(value, str) else None
    if isinstance(value, (list, dict)):
        return copy.deepcopy(default)
    return value


#: the automation mode that converts .spe <-> .chn, each file by its
#: extension (A024: one switch instead of two modes)
CONVERT_MODE = "Auto spe/chn convert"
#: automation names a config may still hold -> the mode they run as now.
#: The direction of the two old conversion modes follows from each file's
#: extension anyway (A024).
LEGACY_AUTOMATION_MODES = {
    "Auto chn-to-spe": CONVERT_MODE,
    "Auto spe-to-chn": CONVERT_MODE,
}


def automation_mode_of(value):
    """The automation mode a stored ``automation_var`` runs as: an old
    name (:data:`LEGACY_AUTOMATION_MODES`) becomes its new one, anything
    else stays as it is — so a config written before A024 loads, runs and
    is saved back with the new name."""
    if isinstance(value, str):
        return LEGACY_AUTOMATION_MODES.get(value, value)
    return value


def _y2_preset_choices():
    from plotspe.core import y2_presets
    return {"y2_eff_mode": y2_presets.eff_mode_of,
            "y2_igamma_mode": y2_presets.igamma_mode_of,
            "y2_igamma_unit": y2_presets.igamma_unit_of,
            "y2_activity_unit": y2_presets.activity_unit_of}


#: the choices among the presets of the second y axis (A060): a stored value
#: the program does not know becomes the default
_Y2_PRESET_CHOICES = _y2_preset_choices()


def _setting_for(key, value, default_settings):
    """:func:`_setting` of the ``config2`` key *key*; the unit of the second
    x axis (A006) must also be one the program knows (else ``"off"``), the
    mode of the second y axis too (else ``"spectra"``, A059) and the choices
    of its presets (A060) and the rule outside an efficiency curve's range
    (else ``"extrapolate"``, A062), an old
    automation name becomes its new one (A024)."""
    value = _setting(value, default_settings.get(key, _NO_DEFAULT))
    if key == "x2_unit":
        value = x2_unit_of(value)
    elif key == "y2_mode":
        value = y2_mode_of(value)
    elif key in _Y2_PRESET_CHOICES:
        value = _Y2_PRESET_CHOICES[key](value)
    elif key == "eff_outside":
        from plotspe.core.efficiency import outside_mode_of
        value = outside_mode_of(value)
    elif key == "automation_var":
        value = automation_mode_of(value)
    return value


def _path_map(value, items_are_objects=False):
    """A per-file mapping (path -> list) of a template; anything else is
    dropped, a missing or malformed mapping is empty."""
    if not isinstance(value, dict):
        return {}
    out = {}
    for path, entries in value.items():
        if not isinstance(entries, list):
            continue
        if items_are_objects:
            entries = [e for e in entries if isinstance(e, dict)]
        out[str(path)] = copy.deepcopy(entries)
    return out


def efficiency_curve_map(value):
    """The per-spectrum efficiency curves (``efficiency_curves``, A004) of a
    configuration, made safe: path -> ``{"curve": object or None, "points":
    [objects]}``; entries of another shape are dropped, a missing or
    malformed mapping is empty."""
    if not isinstance(value, dict):
        return {}
    out = {}
    for path, entry in value.items():
        if not isinstance(entry, dict):
            continue
        curve = entry.get("curve")
        points = entry.get("points")
        out[str(path)] = {
            "curve": copy.deepcopy(curve) if isinstance(curve, dict) else None,
            "points": [copy.deepcopy(p) for p in points if isinstance(p, dict)]
            if isinstance(points, list) else [],
        }
    return out


def nuclide_assignment_map(value):
    """The nuclide assignments of a configuration (``nuclide_assignments``,
    A008), made safe: path -> {area key ``"lo-hi"``/``"lo-hi#k"`` ->
    assignment} (:func:`plotspe.core.decay.clean_assignment`); unusable
    keys and assignments are dropped, a spectrum left without any too, a
    missing or malformed mapping is empty."""
    if not isinstance(value, dict):
        return {}
    out = {}
    for path, areas in value.items():
        if not isinstance(areas, dict):
            continue
        clean = {}
        for key, entry in areas.items():
            entry = clean_assignment(entry)
            if is_area_key(key) and entry is not None:
                clean[key] = entry
        if clean:
            out[str(path)] = clean
    return out


def measurement_time_map(value):
    """The user's timestamps per spectrum (``measurement_times``, A008),
    made safe: path -> ``{"stamp", "is_end", "target"}``
    (:func:`plotspe.core.decay.clean_measurement_time`); unusable entries
    are dropped, a missing or malformed mapping is empty."""
    if not isinstance(value, dict):
        return {}
    out = {}
    for path, entry in value.items():
        entry = clean_measurement_time(entry)
        if entry is not None:
            out[str(path)] = entry
    return out


def usable_parts(data, default_settings):
    """``(config1, config2)`` of the configuration or session *data*, made
    safe for the program the same way a template is (:func:`_row`,
    :func:`_setting`): only values the program cannot use are changed, keys
    are neither added nor removed — a sound configuration comes back equal to
    what is stored. ``None`` when *data* is no usable configuration at all
    (:func:`config_problem`). *data* is not modified."""
    if config_problem(data):
        return None
    config1 = [_row(entry) for entry in data["config1"]]
    settings = {key: _setting_for(key, value, default_settings)
                for key, value in data["config2"][0].items()}
    return config1, [settings] + copy.deepcopy(data["config2"][1:])


def _usable_session(session, default_settings):
    """A copy of *session* whose rows and settings the program can load
    (:func:`usable_parts`); ``None`` when it is no session at all."""
    parts = usable_parts(session, default_settings)
    if parts is None:
        return None
    out = copy.deepcopy(session)
    out["config1"], out["config2"] = parts
    return out


def merge_config(current, incoming, default_settings):
    """The config that results from applying the template *incoming* to the
    stored config *current*. Pure: neither argument is modified.

    * ``config1`` and ``config2`` are replaced by the template's; settings the
      template lacks (older configs) come from *default_settings*.
    * ``user_rois``, ``energy_cal``, ``energy_cal_points``, ``efficiency``,
      ``efficiency_curves``, ``nuclide_assignments`` and
      ``measurement_times`` are taken from the template — a key it lacks
      becomes empty.
    * ``batch_eval`` (A024) is taken from the template when it has one;
      otherwise the current one stays.
    * ``sessions`` of the template are added to the existing ones; with the
      same name the template's wins.
    * Everything else — ``recent_files``, ``ui`` (window geometry, theme …)
      and keys this function does not know — stays as it is in *current*."""
    merged = copy.deepcopy(current) if isinstance(current, dict) else {}
    merged["config1"] = [_row(entry) for entry in incoming["config1"]]
    settings = copy.deepcopy(dict(default_settings))
    for key, value in incoming["config2"][0].items():
        settings[key] = _setting_for(key, value, default_settings)
    merged["config2"] = [settings] + copy.deepcopy(incoming["config2"][1:])
    merged["user_rois"] = _path_map(incoming.get("user_rois"))
    merged["energy_cal"] = _path_map(incoming.get("energy_cal"))
    merged["energy_cal_points"] = _path_map(incoming.get("energy_cal_points"),
                                            items_are_objects=True)
    efficiency = incoming.get("efficiency")
    merged["efficiency"] = (copy.deepcopy(efficiency)
                            if isinstance(efficiency, dict) else {})
    merged["efficiency_curves"] = efficiency_curve_map(
        incoming.get("efficiency_curves"))
    merged["nuclide_assignments"] = nuclide_assignment_map(
        incoming.get("nuclide_assignments"))
    merged["measurement_times"] = measurement_time_map(
        incoming.get("measurement_times"))
    # the settings of the batch evaluation (A024): a template that brings
    # them sets them; one without keeps the current ones (they are no part
    # of the spectra a template describes, and an older template has none)
    if isinstance(incoming.get("batch_eval"), dict):
        merged["batch_eval"] = copy.deepcopy(incoming["batch_eval"])
    sessions = incoming.get("sessions")
    if isinstance(sessions, dict):
        usable = {str(name): _usable_session(session, default_settings)
                  for name, session in sessions.items()
                  if config_problem(session) is None}
        if usable:
            kept = merged.get("sessions")
            merged["sessions"] = dict(kept if isinstance(kept, dict) else {}, **usable)
    return merged


def apply_config_file(template_path, config_path, default_settings,
                      persist=True, save_current=None, indent=2):
    """Apply the configuration ``.json`` *template_path* to the program's
    config file *config_path*; returns the resulting config object.

    The steps, in this order:

    1. **Check** the template (:func:`read_config_template`). An invalid one
       raises :class:`ConfigError` here — nothing has been touched yet.
    2. **Save the previous state.** *save_current* (the running GUI passes a
       function writing its working state to *config_path*) is called, then
       the stored config is written to :func:`previous_path` — applying that
       file again undoes the step.
    3. **Merge** (:func:`merge_config`) and write the result to *config_path*.

    With ``persist=False`` (the headless automation: a batch run saves
    nothing) only steps 1 and 3 run and nothing on disk changes — the merged
    config is just returned. The template itself is never modified."""
    incoming = read_config_template(template_path)
    if persist:
        if save_current is not None:
            save_current()
        current = load_for_update(config_path)
        _write_previous(config_path, current, default_settings, indent)
    else:
        try:
            current = read_object(config_path) or {}
        except (ConfigError, ConfigUnavailable):
            current = {}  # only recent files / ui / sessions come from it
    merged = merge_config(current, incoming, default_settings)
    if persist:
        write_json_atomic(config_path, merged, indent=indent)
    return merged


def _write_previous(config_path, store, defaults, indent):
    """Keep *store* (the config before a template is applied) beside the
    config file, completed to a config that can itself be applied."""
    previous = dict(store)
    previous.setdefault("config1", [])
    previous.setdefault("config2", [copy.deepcopy(dict(defaults))])
    write_json_atomic(previous_path(config_path), previous, indent=indent)
