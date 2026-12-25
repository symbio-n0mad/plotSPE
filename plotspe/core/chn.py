"""ORTEC ``.chn`` spectra: read, show as ``.spe`` lines, convert to ``.spe``
and — the other way round — write a ``.chn`` from a ``.spe`` (A022).

A ``.chn`` is the binary sibling of the Maestro ASCII ``.spe``. plotSPE
reads it *transparently*: :func:`plotspe.core.fsutil.read_text_lines` hands
every reader (``parse_file``, ``find_roi``, the metadata) the lines of the
``.spe`` that :func:`chn_to_spe_lines` makes from it — in memory, no file is
written for plotting or the preview. Exports that make files from spectra run
on a real ``.spe`` next to the ``.chn`` (:func:`spe_for_export`), and the user
can convert any ``.chn`` by hand (:func:`convert_chn_files`). A Maestro
``.spe`` becomes a ``.chn`` through :func:`spe_to_chn` / :func:`chn_bytes`
(:func:`convert_spe_files` for many at once); what a ``.chn`` cannot hold
(ROIs, presets, further header lines) is named in the report.

The layout (all little-endian), from the ORTEC "Software File Structure
Manual", section CHN:

Header, 32 bytes::

    int16    file id, must be -1
    int16    MCA / detector number
    int16    segment number
    char[2]  seconds of the start time (ASCII)
    uint32   real time in 20 ms ticks
    uint32   live time in 20 ms ticks
    char[8]  start date DDMMMYY* - '*' = '1' for the 2000s, else 1900s
             (Maestro writes the month as ``Jan``/``Nov``; read in any case)
    char[4]  start time HHMM
    uint16   channel offset (first channel)
    uint16   number of channels N

Data: N x uint32 counts.

Trailer, 512 bytes — may be missing or cut short; that is no error, whatever
is missing is ``None``::

    int16    trailer id, -101 (linear) or -102 (with quadratic term)
    int16    reserved
    float32  energy calibration zero, slope, quadratic (only for -102)
    float32  shape calibration zero, slope, quadratic
    228 B    reserved
    uint8 + char[63]   detector description (length + text)
    uint8 + char[63]   sample description (length + text)
    128 B    reserved

Only the standard library is used; nothing here knows the GUI.
"""

from __future__ import annotations

import math
import os
import struct
from dataclasses import dataclass
from datetime import datetime

from plotspe import i18n
from plotspe.core import filetypes
from plotspe.core.fsutil import ensure_unique_filename
from plotspe.i18n import Msg

HEADER_SIZE = 32
TRAILER_SIZE = 512
MAX_CHANNELS = 65535           # the channel count is a uint16
# the largest file an ORTEC .chn can be; read_chn reads one byte more at most
MAX_FILE_SIZE = HEADER_SIZE + 4 * MAX_CHANNELS + TRAILER_SIZE
FILE_ID = -1
TRAILER_IDS = (-101, -102)
TICK_SECONDS = 0.02            # real/live time are counted in 20 ms ticks

_HEADER = struct.Struct("<hhh2sII8s4sHH")
_TRAILER_HEAD = struct.Struct("<hh")
_THREE_FLOATS = struct.Struct("<fff")
_FLOAT = struct.Struct("<f")
# offsets inside the trailer
_ENERGY_AT, _SHAPE_AT = 4, 16
_DETECTOR_DESC_AT, _SAMPLE_DESC_AT = 256, 320
_DESC_MAX = 63

# English month names, whatever the locale
_MONTHS = {m: i + 1 for i, m in enumerate(
    ("JAN", "FEB", "MAR", "APR", "MAY", "JUN",
     "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"))}

# The extension of the files this module WRITES (recognising input names is
# filetypes' job).
SPE_EXTENSION = ".spe"
# The fixed third $SPEC_REM line: the program that made the .spe lines.
APPLICATION_REMARK = "AP# plotSPE chn import"


class ChnError(ValueError):
    """The file is no readable ORTEC ``.chn`` (wrong id, cut short …). The
    text names the file and says what is wrong, for the user."""


@dataclass(frozen=True)
class ChnSpectrum:
    """One ``.chn`` file, read. Times are seconds (fractions kept); the
    calibrations are ``(k0, k1, k2)`` with ``E = k0 + k1*ch + k2*ch**2`` or
    ``None`` when the file carries none."""

    path: str
    detector: int
    segment: int
    start: datetime | None
    real_time: float
    live_time: float
    channel_offset: int
    counts: tuple
    energy_calibration: tuple | None
    shape_calibration: tuple | None
    detector_description: str
    sample_description: str
    trailer_id: int | None


# --------------------------------------------------------------------------- #
# reading
# --------------------------------------------------------------------------- #
def _ascii(raw):
    return raw.decode("latin-1")


def _century(mark, year):
    """1900 or 2000 for the two-digit *year*: ORTEC writes ``'1'`` for the
    2000s and ``'0'`` for the 1900s; other programs leave a blank or ``\\0``
    there — then years below 70 are taken as 20xx."""
    if mark == "1":
        return 2000
    if mark == "0":
        return 1900
    return 2000 if year < 70 else 1900


def _start_datetime(date_raw, time_raw, seconds_raw):
    """``datetime`` from the three ASCII fields, or None when they do not
    make a valid date (blank, zeros, nonsense)."""
    try:
        date, hhmm = _ascii(date_raw), _ascii(time_raw)
        day, month, year = int(date[0:2]), _MONTHS[date[2:5].upper()], int(date[5:7])
        year += _century(date[7:8], year)
        seconds = _ascii(seconds_raw).strip()
        return datetime(year, month, day, int(hhmm[0:2]), int(hhmm[2:4]),
                        int(seconds) if seconds else 0)
    except (ValueError, KeyError, IndexError):
        return None


def _calibration(trailer, offset):
    """Three float32 at *offset* of the trailer, or None when the trailer is
    too short or the numbers are unusable (not finite, slope 0)."""
    if len(trailer) < offset + _THREE_FLOATS.size:
        return None
    values = _THREE_FLOATS.unpack_from(trailer, offset)
    if not all(math.isfinite(v) for v in values):
        return None
    return values


def _windows_text(raw):
    """Bytes of a description as Windows (cp1252) text — Maestro runs on
    Windows, so ``€``/``–``/``„`` are kept (A010 punkt 19; latin-1 made them
    control characters, which :func:`clean_text` turned into blanks). The
    five bytes cp1252 leaves undefined fall back to latin-1 (C1 controls,
    then blanked)."""
    try:
        return raw.decode("cp1252")
    except UnicodeDecodeError:
        return "".join(raw[i:i + 1].decode("cp1252", errors="ignore")
                       or raw[i:i + 1].decode("latin-1")
                       for i in range(len(raw)))


def _description(trailer, offset):
    """Length byte + up to 63 characters; '' when the trailer ends before."""
    if len(trailer) < offset + 1:
        return ""
    length = min(trailer[offset], _DESC_MAX)
    text = _windows_text(bytes(trailer[offset + 1:offset + 1 + length]))
    return clean_text(text.replace("\x00", ""))


def clean_text(text):
    """One line of plain text for the ``.spe`` header: control characters
    (also CR/LF, tab) become blanks, surrounding blanks are dropped. A line
    of the fixed header layout must never break or start a new ``$`` block
    (see :func:`chn_to_spe_lines` for the leading ``$``)."""
    return "".join(" " if ord(c) < 32 or 127 <= ord(c) < 160 else c
                   for c in text).strip()


def _is_power_of_two(n):
    return n > 0 and n & (n - 1) == 0


def _channels_from_size(data):
    """The channel count of a file whose header gives 0, or None when the
    size does not tell it unambiguously (A010 punkt 19).

    - The last 512 bytes start with a trailer id (-101/-102): the channels
      lie between header and trailer.
    - Otherwise the file either has no trailer (``32 + 4N`` bytes) or a
      trailer without id (``32 + 4N + 512``). Like SpecUtils, a channel count
      that is a power of two decides: exactly one of the two readings must
      give one. Before, the trailer was always assumed, and a file without
      one silently lost its last 128 channels."""
    size = len(data)
    if size > MAX_FILE_SIZE or (size - HEADER_SIZE) % 4:
        return None
    with_trailer = (size - HEADER_SIZE - TRAILER_SIZE) // 4
    if size >= HEADER_SIZE + TRAILER_SIZE:
        tid = _TRAILER_HEAD.unpack_from(data, size - TRAILER_SIZE)[0]
        if tid in TRAILER_IDS:
            return with_trailer if with_trailer > 0 else None
    without = (size - HEADER_SIZE) // 4
    candidates = [n for n in (without, with_trailer) if _is_power_of_two(n)]
    if len(candidates) > 1:
        raise _Ambiguous(candidates)
    return candidates[0] if candidates else None


class _Ambiguous(Exception):
    """Both readings of a header-0 file give a power of two (A010:
    the error says so instead of "contains no channels")."""

    def __init__(self, counts):
        super().__init__(counts)
        self.counts = counts


def parse_chn_bytes(data, path=""):
    """Read a ``.chn`` from its bytes. See :func:`read_chn`."""
    name = os.path.basename(os.fspath(path)) or "file"
    if len(data) < HEADER_SIZE:
        raise ChnError("%s is no ORTEC .chn file: only %d bytes, the header "
                       "alone has %d" % (name, len(data), HEADER_SIZE))
    (file_id, detector, segment, seconds_raw, real_ticks, live_ticks,
     date_raw, time_raw, channel_offset, n) = _HEADER.unpack_from(data, 0)
    if file_id != FILE_ID:
        raise ChnError("%s is no ORTEC .chn file (file id %d, expected %d)"
                       % (name, file_id, FILE_ID))
    if n == 0:
        # some writers leave the field empty: the channels then fill the
        # file between header and (perhaps missing) trailer
        try:
            n = _channels_from_size(data)
        except _Ambiguous as amb:
            raise ChnError("%s: the header gives 0 channels and the number of "
                           "channels cannot be told from the file size (%d "
                           "without or %d with the 512-byte trailer)"
                           % ((name,) + tuple(amb.counts)))
        if n is None:
            raise ChnError("%s contains no channels (the header gives 0 and "
                           "the file size does not tell more)" % name)
    data_end = HEADER_SIZE + 4 * n
    if len(data) < data_end:
        raise ChnError("%s is cut short: the header announces %d channels "
                       "(%d bytes), the file has only %d bytes"
                       % (name, n, data_end, len(data)))
    counts = struct.unpack_from("<%dI" % n, data, HEADER_SIZE)

    trailer = data[data_end:data_end + TRAILER_SIZE]
    trailer_id = energy = shape = None
    detector_desc = sample_desc = ""
    if len(trailer) >= _TRAILER_HEAD.size:
        tid = _TRAILER_HEAD.unpack_from(trailer, 0)[0]
        if tid in TRAILER_IDS:
            trailer_id = tid
            energy = _calibration(trailer, _ENERGY_AT)
            if energy is not None:
                if tid == -101:      # linear: the third word is no coefficient
                    energy = (energy[0], energy[1], 0.0)
                if energy[1] == 0.0:     # slope 0 = not calibrated
                    energy = None
            shape = _calibration(trailer, _SHAPE_AT)
            detector_desc = _description(trailer, _DETECTOR_DESC_AT)
            sample_desc = _description(trailer, _SAMPLE_DESC_AT)

    return ChnSpectrum(
        path=os.fspath(path),
        detector=detector,
        segment=segment,
        start=_start_datetime(date_raw, time_raw, seconds_raw),
        real_time=real_ticks * TICK_SECONDS,
        live_time=live_ticks * TICK_SECONDS,
        channel_offset=channel_offset,
        counts=tuple(counts),
        energy_calibration=energy,
        shape_calibration=shape,
        detector_description=detector_desc,
        sample_description=sample_desc,
        trailer_id=trailer_id,
    )


def read_chn(path):
    """Read the ORTEC ``.chn`` file *path* into a :class:`ChnSpectrum`.

    Raises :class:`ChnError` when the file id is not -1 or the file is
    shorter than header + 4*N bytes. A missing or cut-short trailer is no
    error (calibrations ``None``); an unreadable start date gives
    ``start=None``. A channel count of 0 in the header is taken from the file
    size (header + 4*N + 512), else :class:`ChnError`. At most
    ``MAX_FILE_SIZE + 1`` bytes are read — a large foreign file renamed to
    ``.chn`` is not loaded whole. ``OSError`` (missing file, no access)
    passes through."""
    with open(path, "rb") as f:
        data = f.read(MAX_FILE_SIZE + 1)
    return parse_chn_bytes(data, path)


def offset_note(path):
    """A hint for the user when the ``.chn`` *path* has a channel offset
    other than 0, else None (also for any other file and unreadable ones).

    The offset is read but not applied (``$DATA`` is always ``0 N-1``):
    channel 0 of plot, ROIs and calibration is the first STORED channel.
    Whether ORTEC's calibration refers to absolute channels is open (no real
    file with an offset has been seen) — hence the hint."""
    if not filetypes.is_chn(path):
        return None
    try:
        spec = read_chn(path)
    except (OSError, ChnError):
        return None
    if spec.channel_offset == 0:
        return None
    return ("%s: channel offset %d in the file — not applied, channel 0 is "
            "the first stored channel"
            % (os.path.basename(os.fspath(path)), spec.channel_offset))


# --------------------------------------------------------------------------- #
# .spe lines
# --------------------------------------------------------------------------- #
def whole_seconds(seconds):
    """Seconds as whole seconds for ``$MEAS_TIM``: rounded half up — but a
    positive time never becomes 0 (a live time of 0 would divide by 0)."""
    whole = int(math.floor(seconds + 0.5))
    if seconds > 0 and whole == 0:
        return 1
    return whole


def _number(value):
    """Shortest text that reads back as the same float32 (``0.3`` rather
    than ``0.30000001192092896``)."""
    for digits in range(1, 10):
        text = "%.*g" % (digits, value)
        try:
            if _FLOAT.unpack(_FLOAT.pack(float(text)))[0] == value:
                return text
        except (OverflowError, struct.error):
            pass
    return repr(value)


def chn_to_spe_lines(chn):
    """The lines (without line ends) of the Maestro ASCII ``.spe`` for *chn*,
    in the layout ``spe.parse_file`` expects.

    ``$SPEC_REM`` has exactly three lines (``DET#``, ``DETDESC#``, ``AP#``),
    as Maestro writes it (``driver.metadata`` finds date and times over their
    markers). ``$MEAS_TIM`` holds whole seconds (see :func:`whole_seconds`).
    Without an energy calibration ``0 1 0`` is written (channel = energy, as
    Maestro does). The channel offset is not written: ``$DATA`` always reads
    ``0 N-1``."""
    spec_id = clean_text(chn.sample_description) or clean_text(
        os.path.splitext(os.path.basename(chn.path))[0])
    if spec_id.startswith("$"):        # would start a block of its own
        spec_id = "_" + spec_id
    n = len(chn.counts)
    k0, k1, k2 = chn.energy_calibration or (0.0, 1.0, 0.0)
    shape = chn.shape_calibration or (0.0, 0.0, 0.0)
    date = chn.start.strftime("%m/%d/%Y %H:%M:%S") if chn.start else ""
    lines = [
        "$SPEC_ID:",
        spec_id,
        "$SPEC_REM:",
        "DET# %d" % chn.detector,
        ("DETDESC# %s" % clean_text(chn.detector_description)).rstrip(),
        APPLICATION_REMARK,
        "$DATE_MEA:",
        date,
        "$MEAS_TIM:",
        "%d %d" % (whole_seconds(chn.live_time), whole_seconds(chn.real_time)),
        "$DATA:",
        "0 %d" % (n - 1),
    ]
    lines += ["%8d" % c for c in chn.counts]
    lines += [
        "$ROI:",
        "0",
        "$PRESETS:",
        "None",
        "0",
        "0",
        "$ENER_FIT:",
        "%s %s" % (_number(k0), _number(k1)),
        "$MCA_CAL:",
        "3",
        "%s %s %s keV" % (_number(k0), _number(k1), _number(k2)),
        "$SHAPE_CAL:",
        "3",
        " ".join(_number(v) for v in shape),
    ]
    return lines


_lines_cache: dict = {}
_LINES_CACHE_MAX = 64


def spe_lines(path):
    """The ``.spe`` lines (with ``"\\n"``) of the ``.chn`` *path*, as
    ``readlines()`` would give them for the converted file.

    Cached by modification time and size, so the parser, the ROI reader and
    the metadata of one refresh decode the file once. Every call returns a
    new list. :class:`ChnError` / ``OSError`` pass through (not cached)."""
    key = os.path.normcase(os.path.abspath(path))
    st = os.stat(path)
    stamp = (st.st_mtime_ns, st.st_size)
    entry = _lines_cache.get(key)
    if entry is None or entry[0] != stamp:
        lines = tuple(line + "\n" for line in chn_to_spe_lines(read_chn(path)))
        if len(_lines_cache) >= _LINES_CACHE_MAX:
            _lines_cache.clear()
        entry = (stamp, lines)
        _lines_cache[key] = entry
    return list(entry[1])


# --------------------------------------------------------------------------- #
# writing .spe files
# --------------------------------------------------------------------------- #
def default_spe_path(chn_path):
    """Same folder, same name, extension ``.spe``."""
    return os.path.splitext(os.fspath(chn_path))[0] + SPE_EXTENSION


def existing_spe_twin(chn_path):
    """The ``.spe`` of the same name next to *chn_path* if one exists — in
    any letter case of the extension (Maestro writes ``.Spe``/``.SPE``; on
    a case-sensitive file system ``X.SPE`` is not ``X.spe``) — else None."""
    return existing_twin(chn_path, SPE_EXTENSION)


def _encoded(text):
    """cp1252 like Maestro's own files (for latin-1 text the same bytes; a
    description with ``€``/``–`` stays cp1252 too — it was read as cp1252,
    A010); utf-8 only when a name needs it (both read back
    through ``read_text_lines``)."""
    try:
        return text.encode("cp1252")
    except UnicodeEncodeError:
        return text.encode("utf-8")


def _write_new(path, data, overwrite):
    """Write *data*; without *overwrite* only if *path* does not exist yet
    (``"x"``: never replaces a file appearing meanwhile). A half-written
    file is removed again, so no broken ``.spe`` is left to be used later."""
    with open(path, "wb" if overwrite else "xb") as f:
        try:
            f.write(data)
        except BaseException:
            f.close()
            try:
                os.remove(path)
            except OSError:
                pass
            raise
    return path


def _write_spe(spec, target, overwrite):
    """Write the ``.spe`` lines of *spec* to *target* (see
    :func:`convert_chn_to_spe`) and return the path written."""
    target = os.fspath(target)
    if not overwrite:
        target = ensure_unique_filename(target)
    text = "".join(line + os.linesep for line in chn_to_spe_lines(spec))
    return _write_new(target, _encoded(text), overwrite)


def convert_chn_to_spe(chn_path, spe_path=None, overwrite=False):
    """Write the ``.spe`` for the ``.chn`` *chn_path* and return its path.

    Default target: same name with ``.spe`` next to the ``.chn``. An existing
    file is replaced only with ``overwrite=True``; otherwise a free name is
    taken (``fsutil.ensure_unique_filename``: ``Xx.spe`` …). Line ends are
    the platform's, like every other ``.spe`` the program writes.
    Raises :class:`ChnError` for an unreadable ``.chn``, ``OSError`` when the
    file cannot be written."""
    target = spe_path if spe_path else default_spe_path(chn_path)
    return _write_spe(read_chn(chn_path), target, overwrite)


#: How far live and real time of a ``.spe`` twin may lie from the ``.chn``'s
#: (seconds, each): Maestro cuts the real time off, plotSPE rounds it.
TIME_TOLERANCE_S = 1.0


def spe_matches(spe_path, spec):
    """True if the ``.spe`` *spe_path* holds the measurement of the ``.chn``
    *spec*: exactly the same counts, and live and real time each within
    :data:`TIME_TOLERANCE_S` of the ``.chn``'s (A010 punkt 19: a Maestro
    ``.Spe`` with the real time cut off, not rounded, counted as another
    measurement). The data are compared, not the bytes — a Maestro ``.Spe``
    of the same measurement, with its own ROIs and calibration, matches. An
    unreadable ``.spe`` does not."""
    from plotspe.core.spe import parse_file   # spe -> fsutil -> chn
    parsed = parse_file(os.fspath(spe_path))
    if parsed is None:
        return False
    try:
        counts = [int(round(float(c))) for c in parsed[9]]
        live, real = (float(v) for v in parsed[2].split()[:2])
    except (TypeError, ValueError, IndexError, AttributeError):
        return False
    close = (abs(live - spec.live_time) <= TIME_TOLERANCE_S + 1e-9
             and abs(real - spec.real_time) <= TIME_TOLERANCE_S + 1e-9)
    return counts == list(spec.counts) and close


def matching_spe(chn_path, spec=None):
    """``(match, twin)`` for the ``.chn`` *chn_path*.

    *twin* is the ``.spe`` of the same name if one exists
    (:func:`existing_spe_twin`), else None. *match* is the first ``.spe``
    that holds the same measurement (:func:`spe_matches`) among the twin and
    the names :func:`convert_chn_to_spe` falls back to when a name is taken
    (``Xx.spe``, ``Xxx.spe`` … — the ``fsutil.ensure_unique_filename``
    pattern), else None. So a newer measurement saved under the old name is
    never exported from the old ``.spe``, and exporting it again finds the
    ``.spe`` written the first time instead of adding one more."""
    spec = read_chn(chn_path) if spec is None else spec
    twin = existing_spe_twin(chn_path)
    candidates = [twin] if twin is not None else []
    base, ext = os.path.splitext(default_spe_path(chn_path))
    name = base + "x"
    while os.path.exists(name + ext):
        candidates.append(name + ext)
        name += "x"
    for candidate in candidates:
        if os.path.isfile(candidate) and spe_matches(candidate, spec):
            return candidate, twin
    return None, twin


def _differs(twin, chn_path):
    return Msg("msg.core.chn.differs", twin=os.path.basename(twin),
               chn=os.path.basename(chn_path))


def spe_for_export(chn_path):
    """The ``.spe`` an export works on for the ``.chn`` *chn_path*:
    ``(path, note)``. *note* always says which ``.spe`` was taken.

    An existing ``.spe`` that holds the same measurement (:func:`matching_spe`)
    is used as it is. Otherwise the ``.chn`` is written to a ``.spe`` next to
    it — under the next free name if ``X.spe`` is taken, which is never
    overwritten. If it cannot be written (read-only folder …) *path* is the
    ``.chn`` itself and the export reads it in memory. An unreadable ``.chn``
    raises :class:`ChnError`. The notes are :class:`~plotspe.i18n.Msg`
    (A042): English, shown in the language of the window or console."""
    spec = read_chn(chn_path)
    match, twin = matching_spe(chn_path, spec)
    if match is not None:
        if twin is None or match == twin:
            return match, Msg("msg.core.chn.used_existing",
                              name=os.path.basename(match))
        return match, Msg("msg.core.chn.used_matching",
                          differs=_differs(twin, chn_path),
                          name=os.path.basename(match))
    try:
        written = _write_spe(spec, default_spe_path(chn_path), overwrite=False)
    except OSError as exc:
        error = exc.strerror or exc.__class__.__name__
        if twin:
            return chn_path, Msg("msg.core.chn.in_memory_differs",
                                 differs=_differs(twin, chn_path),
                                 chn=os.path.basename(chn_path), error=error)
        return chn_path, Msg("msg.core.chn.in_memory",
                             chn=os.path.basename(chn_path), error=error)
    if twin is not None:
        return written, Msg("msg.core.chn.exported_new",
                            differs=_differs(twin, chn_path),
                            name=os.path.basename(written))
    return written, Msg("msg.core.chn.created", name=os.path.basename(written))


@dataclass
class ConversionReport:
    """Outcome of :func:`convert_chn_files` / :func:`convert_spe_files`:
    ``written`` = ``(source, target, note)`` triples (*note* None, why the
    ``.spe`` got another name, or what the ``.chn`` could not take),
    ``skipped`` and ``failed`` = ``(path, reason)`` pairs."""

    written: list
    skipped: list
    failed: list

    def summary(self, language=None):
        """Readable multi-line summary for a dialog or the console, in
        *language* (A042; default English, as before — a window or the
        console passes its current language). The reasons and notes that
        are a :class:`~plotspe.i18n.Msg` follow the language; others (the
        system's error texts) are shown as they are."""
        lang = language or i18n.DEFAULT

        def text(key, **values):
            return i18n.text_of(key, lang).format(**values)

        def shown(value):
            return i18n.shown(value, lang)

        parts = [text("msg.core.chn.summary", written=len(self.written),
                      skipped=len(self.skipped), failed=len(self.failed))]
        if self.written:
            parts.append("")
            parts.append(text("msg.core.chn.written_heading"))
            parts += ["  %s -> %s%s" % (os.path.basename(c), os.path.basename(s),
                                        " (%s)" % shown(note) if note else "")
                      for c, s, note in self.written]
        if self.skipped:
            parts.append("")
            parts.append(text("msg.core.chn.skipped_heading"))
            parts += ["  %s: %s" % (os.path.basename(p), shown(why))
                      for p, why in self.skipped]
        if self.failed:
            parts.append("")
            parts.append(text("msg.core.chn.failed_heading"))
            parts += ["  %s: %s" % (os.path.basename(p), shown(why))
                      for p, why in self.failed]
        return "\n".join(parts)


def convert_chn_files(paths):
    """Convert every ``.chn`` of *paths* to a ``.spe`` next to it (the
    manual conversion and "Auto chn-to-spe").

    A ``.chn`` for which a ``.spe`` of the same measurement already exists
    (:func:`matching_spe`) is skipped — that ``.spe`` stays untouched. If
    ``X.spe`` exists but holds another measurement, it is not touched either:
    the ``.chn`` is written under the next free name and the report says so.
    Paths that are no ``.chn`` are skipped. Unreadable or unwritable files
    are reported, the others are still converted."""
    report = ConversionReport([], [], [])
    for path in paths:
        if not filetypes.is_chn(path):
            report.skipped.append((path, Msg("msg.core.chn.not_chn")))
            continue
        try:
            spec = read_chn(path)
            match, twin = matching_spe(path, spec)
            if match is not None:
                if twin is None or match == twin:
                    why = Msg("msg.core.chn.same_exists",
                              name=os.path.basename(match))
                else:
                    why = Msg("msg.core.chn.matching_exists",
                              differs=_differs(twin, path),
                              name=os.path.basename(match))
                report.skipped.append((path, why))
                continue
            written = _write_spe(spec, default_spe_path(path), overwrite=False)
            report.written.append(
                (path, written, _differs(twin, path) if twin is not None else None))
        except ChnError as exc:
            report.failed.append((path, str(exc)))
        except OSError as exc:
            report.failed.append(
                (path, exc.strerror or exc.__class__.__name__))
    return report


# --------------------------------------------------------------------------- #
# writing .chn files (A022)
# --------------------------------------------------------------------------- #
CHN_EXTENSION = ".chn"
#: The detector (MCA) number and segment written when the ``.spe`` names
#: none: ORTEC counts both from 1.
DEFAULT_DETECTOR = 1
DEFAULT_SEGMENT = 1
WRITTEN_TRAILER_ID = -102        # always with the quadratic term
_UINT32_MAX = 0xFFFFFFFF
_TICKS_PER_SECOND = 50           # 1 / TICK_SECONDS, exact
# Maestro's spelling in the .chn date (real files: "25Nov191"); the reader
# takes any letter case
_MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# $DATE_MEA as Maestro writes it (MM/DD/YYYY HH:MM:SS), also shorter
_DATE_MEA_FORMATS = ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y")
# the blocks a .chn holds (also AP#: only the program that wrote the .spe)
_KEPT_BLOCKS = ("SPEC_ID", "SPEC_REM", "DATE_MEA", "MEAS_TIM", "DATA",
                "ENER_FIT", "MCA_CAL", "SHAPE_CAL", "ROI", "PRESETS")


class SpeError(ValueError):
    """The ``.spe`` cannot become a ``.chn`` (no ``$DATA``, a count that is
    negative or no whole number, a value the format cannot hold …). The text
    names the file and says what is wrong, for the user."""


def default_chn_path(spe_path):
    """Same folder, same name, extension ``.chn``."""
    return os.path.splitext(os.fspath(spe_path))[0] + CHN_EXTENSION


def existing_twin(path, extension):
    """The file of the same name as *path* with *extension* next to it if
    one exists — in any letter case of the extension (Maestro writes
    ``.Spe``/``.Chn``; on a case-sensitive file system ``X.CHN`` is not
    ``X.chn``) — else None."""
    base = os.path.splitext(os.fspath(path))[0]
    if os.path.isfile(base + extension):
        return base + extension
    folder, stem = os.path.split(base)
    try:
        names = sorted(os.listdir(folder or "."))
    except OSError:
        return None
    for name in names:
        root, ext = os.path.splitext(name)
        if root == stem and ext.lower() == extension:
            candidate = os.path.join(folder, name)
            if os.path.isfile(candidate):
                return candidate
    return None


def _blocks(lines):
    """``{NAME: [lines]}`` of a ``.spe``: the lines after each ``$NAME:``
    up to the next ``$`` line, stripped. The first block of a name counts."""
    blocks, current = {}, None
    for raw in lines:
        line = raw.strip()
        if line.startswith("$"):
            name = line[1:].split(":", 1)[0].strip().upper()
            current = None if name in blocks else name
            if current is not None:
                blocks[current] = []
        elif current is not None:
            blocks[current].append(line)
    return blocks


def _numbers(text, at_most):
    """The leading numbers of *text* (at most *at_most*) and the rest of the
    words (a unit like ``keV``)."""
    values, words = [], text.split()
    for i, word in enumerate(words):
        if len(values) == at_most:
            return values, words[i:]
        try:
            values.append(float(word))
        except ValueError:
            return values, words[i:]
    return values, []


def _coefficients(block):
    """``(k0, k1, k2)`` and the unit from a ``$MCA_CAL``/``$SHAPE_CAL``
    block (count line, then the coefficients), or ``(None, None)``."""
    if len(block) < 2:
        return None, None
    try:
        count = int(block[0].split()[0])
    except (ValueError, IndexError):
        return None, None
    values, rest = _numbers(block[1], max(0, min(count, 3)))
    if len(values) < 2 or len(values) != min(count, 3):
        return None, None
    values += [0.0] * (3 - len(values))
    return tuple(values), " ".join(rest)


def _to_ticks(seconds):
    """Seconds as 20 ms ticks, rounded half up."""
    return int(math.floor(seconds * _TICKS_PER_SECOND + 0.5))


def _description_bytes(text, what, notes):
    """*text* as the 63 bytes at most of a ``.chn`` description: cp1252
    like the reader (``?`` for what cp1252 cannot write), cut to 63."""
    data = text.encode("cp1252", errors="replace")
    if len(text.encode("cp1252", errors="ignore")) != len(text):
        notes.append("%s: characters cp1252 cannot write became '?'" % what)
    if len(data) > _DESC_MAX:
        notes.append("%s cut to %d characters" % (what, _DESC_MAX))
        data = data[:_DESC_MAX]
    return data


def spe_to_chn(lines, path=""):
    """The ``.spe`` *lines* as a :class:`ChnSpectrum` and the list of notes
    on what the ``.chn`` loses (ROIs, presets, further header lines,
    rounding) — the counterpart of :func:`chn_to_spe_lines`.

    - ``$DATA``: first channel = channel offset, the counts as uint32. A
      count that is negative, no whole number, too large, or missing raises
      :class:`SpeError` — never a ``.chn`` with other counts.
    - ``$MEAS_TIM`` (live, real; required) become 20 ms ticks (rounded).
    - ``$DATE_MEA`` (``MM/DD/YYYY HH:MM:SS``) the start; empty or
      unreadable: no date (blank fields), with a note.
    - ``$MCA_CAL`` (linear or quadratic), else ``$ENER_FIT``; ``$SHAPE_CAL``
      if there; ``$SPEC_ID`` the sample, ``DETDESC#``/``DET#`` of
      ``$SPEC_REM`` the detector.
    The descriptions are cut to 63 characters when written
    (:func:`chn_bytes`)."""
    name = os.path.basename(os.fspath(path)) or "file"
    blocks = _blocks(lines)
    notes = []

    data = blocks.get("DATA")
    if not data:
        raise SpeError("%s is no readable .spe file: no $DATA block" % name)
    try:
        first, last = (int(v) for v in data[0].split()[:2])
    except ValueError:
        raise SpeError("%s: the $DATA line %r does not give the first and "
                       "last channel" % (name, data[0]))
    n = last - first + 1
    if not 0 <= first <= 0xFFFF:
        raise SpeError("%s: first channel %d — a .chn can hold 0 to 65535"
                       % (name, first))
    if not 1 <= n <= MAX_CHANNELS:
        raise SpeError("%s: $DATA announces %d channels — a .chn can hold "
                       "1 to %d" % (name, n, MAX_CHANNELS))
    words = [w for line in data[1:] for w in line.split()]
    if len(words) != n:
        raise SpeError("%s: $DATA announces %d channels, the file holds %d "
                       "counts" % (name, n, len(words)))
    counts = []
    for channel, word in enumerate(words, start=first):
        try:
            value = float(word)
        except ValueError:
            raise SpeError("%s: channel %d: %r is no number" % (name, channel, word))
        if not math.isfinite(value) or value != math.floor(value):
            raise SpeError("%s: channel %d: %s is no whole number of counts "
                           "(a .chn holds whole counts)" % (name, channel, word))
        if value < 0:
            raise SpeError("%s: channel %d: negative count %s (a .chn holds "
                           "no negative counts)" % (name, channel, word))
        if value > _UINT32_MAX:
            raise SpeError("%s: channel %d: %s counts — a .chn holds at most "
                           "%d" % (name, channel, word, _UINT32_MAX))
        counts.append(int(value))

    times = blocks.get("MEAS_TIM")
    try:
        live, real = (float(v) for v in times[0].split()[:2])
    except (TypeError, ValueError, IndexError):
        raise SpeError("%s: no live and real time ($MEAS_TIM)" % name)
    for what, seconds in (("live", live), ("real", real)):
        if not (math.isfinite(seconds) and 0 <= _to_ticks(seconds) <= _UINT32_MAX):
            raise SpeError("%s: %s time %s s cannot be stored in a .chn"
                           % (name, what, seconds))
        if _to_ticks(seconds) != seconds * _TICKS_PER_SECOND:
            notes.append("%s time rounded to 20 ms" % what)

    start = None
    date_text = (blocks.get("DATE_MEA") or [""])[0]
    for fmt in _DATE_MEA_FORMATS:
        try:
            start = datetime.strptime(date_text, fmt)
            break
        except ValueError:
            continue
    if start is not None and not 1900 <= start.year <= 2099:
        notes.append("start date %s outside 1900-2099 not stored" % date_text)
        start = None
    elif start is None:
        notes.append("start date %s not stored" % (
            "%r unreadable," % date_text if date_text else "missing,"))

    energy, unit = _coefficients(blocks.get("MCA_CAL") or [])
    if energy is None:
        fit, _rest = _numbers((blocks.get("ENER_FIT") or [""])[0], 2)
        energy = (fit[0], fit[1], 0.0) if len(fit) == 2 else None
    elif unit and unit.lower() != "kev":
        notes.append("energy unit %s not stored (a .chn has keV)" % unit)
    if energy is None:
        notes.append("no energy calibration")
    shape, _unit = _coefficients(blocks.get("SHAPE_CAL") or [])

    detector, detector_desc, rem_rest = DEFAULT_DETECTOR, "", 0
    for line in blocks.get("SPEC_REM", []):
        if line.startswith("DETDESC#"):
            detector_desc = line[len("DETDESC#"):].strip()
        elif line.startswith("DET#"):
            try:
                detector = int(line[len("DET#"):].split()[0])
            except (ValueError, IndexError):
                rem_rest += 1
        elif line and not line.startswith("AP#"):
            rem_rest += 1
    if not -0x8000 <= detector <= 0x7FFF:
        notes.append("detector number %d not stored" % detector)
        detector = DEFAULT_DETECTOR
    sample_desc = (blocks.get("SPEC_ID") or [""])[0]

    lost = []
    roi = blocks.get("ROI") or ["0"]
    try:
        n_roi = int(roi[0].split()[0])
    except (ValueError, IndexError):
        n_roi = 0
    if n_roi:
        lost.append("%d ROI%s" % (n_roi, "" if n_roi == 1 else "s"))
    presets = blocks.get("PRESETS") or ["None"]
    if presets and presets[0] not in ("", "None"):
        lost.append("presets (%s)" % presets[0])
    if rem_rest:
        lost.append("%d further $SPEC_REM line%s" % (rem_rest, "" if rem_rest == 1 else "s"))
    others = [b for b in blocks if b not in _KEPT_BLOCKS]
    if others:
        lost.append(", ".join("$" + b for b in others))
    if lost:
        notes.insert(0, "not stored in a .chn: " + ", ".join(lost))

    spec = ChnSpectrum(
        path=os.fspath(path), detector=detector, segment=DEFAULT_SEGMENT,
        start=start, real_time=real, live_time=live, channel_offset=first,
        counts=tuple(counts), energy_calibration=energy,
        shape_calibration=shape, detector_description=detector_desc,
        sample_description=sample_desc, trailer_id=WRITTEN_TRAILER_ID)
    # descriptions: the notes now, the bytes in chn_bytes
    _description_bytes(sample_desc, "sample description ($SPEC_ID)", notes)
    _description_bytes(detector_desc, "detector description (DETDESC#)", notes)
    return spec, notes


def _date_fields(start):
    """``(seconds, date, time)`` ASCII bytes of the header for *start*
    (blanks without a date): ``DDMmmYY`` + ``'1'`` for 2000-2099, ``'0'``
    for 1900-1999."""
    if start is None:
        return b"  ", b" " * 8, b" " * 4
    mark = "1" if start.year >= 2000 else "0"
    date = "%02d%s%02d%s" % (start.day, _MONTH_NAMES[start.month - 1],
                             start.year % 100, mark)
    return (("%02d" % start.second).encode("ascii"), date.encode("ascii"),
            ("%02d%02d" % (start.hour, start.minute)).encode("ascii"))


def chn_bytes(spec):
    """The bytes of the ORTEC ``.chn`` for *spec* (a :class:`ChnSpectrum`,
    from :func:`spe_to_chn` or :func:`read_chn`): header, counts and the
    512-byte trailer with id -102, all reserved bytes 0. Raises
    :class:`SpeError` for a value the format cannot hold."""
    name = os.path.basename(os.fspath(spec.path)) or "file"
    seconds, date, time = _date_fields(spec.start)
    try:
        header = _HEADER.pack(
            FILE_ID, spec.detector, spec.segment, seconds,
            _to_ticks(spec.real_time), _to_ticks(spec.live_time), date, time,
            spec.channel_offset, len(spec.counts))
        body = struct.pack("<%dI" % len(spec.counts), *spec.counts)
        trailer = bytearray(TRAILER_SIZE)
        _TRAILER_HEAD.pack_into(trailer, 0, WRITTEN_TRAILER_ID, 0)
        _THREE_FLOATS.pack_into(trailer, _ENERGY_AT,
                                *(spec.energy_calibration or (0.0, 0.0, 0.0)))
        _THREE_FLOATS.pack_into(trailer, _SHAPE_AT,
                                *(spec.shape_calibration or (0.0, 0.0, 0.0)))
    except (struct.error, OverflowError) as exc:
        raise SpeError("%s: a value does not fit into a .chn (%s)" % (name, exc))
    for offset, text in ((_DETECTOR_DESC_AT, spec.detector_description),
                         (_SAMPLE_DESC_AT, spec.sample_description)):
        raw = _description_bytes(text, "", [])
        trailer[offset] = len(raw)
        trailer[offset + 1:offset + 1 + len(raw)] = raw
    return header + body + bytes(trailer)


def spe_to_chn_bytes(lines, path=""):
    """The ``.chn`` bytes of the ``.spe`` *lines* and the notes on what is
    lost: ``(bytes, notes)``. See :func:`spe_to_chn`."""
    spec, notes = spe_to_chn(lines, path)
    return chn_bytes(spec), notes


def _read_spe_for_chn(spe_path):
    """``(spec, data, notes)`` for the ``.spe`` file *spe_path*."""
    from plotspe.core.fsutil import read_text_lines   # fsutil imports chn
    name = os.path.basename(os.fspath(spe_path))
    if filetypes.is_chn(spe_path):
        raise SpeError("%s is already a .chn file" % name)
    try:
        lines = read_text_lines(spe_path)
    except UnicodeError as exc:
        raise SpeError("%s cannot be read as text (%s)" % (name, exc))
    spec, notes = spe_to_chn(lines, spe_path)
    return spec, chn_bytes(spec), notes


def convert_spe_to_chn(spe_path, target=None, overwrite=False):
    """Write the ``.chn`` for the ``.spe`` *spe_path* and return its path.

    Default *target*: same name with ``.chn`` next to the ``.spe``. An
    existing target — for the default also ``X.Chn``/``X.CHN`` — is never
    replaced without ``overwrite=True``: :class:`FileExistsError`. Raises
    :class:`SpeError` for a ``.spe`` that cannot become a ``.chn`` (nothing
    is written then), ``OSError`` when the file cannot be written."""
    _spec, data, _notes = _read_spe_for_chn(spe_path)
    target = os.fspath(target) if target else default_chn_path(spe_path)
    if not overwrite:
        twin = existing_twin(target, CHN_EXTENSION) if target.lower().endswith(
            CHN_EXTENSION) else None
        if twin is not None:
            raise FileExistsError("%s already exists" % os.path.basename(twin))
    return _write_new(target, data, overwrite)


def chn_matches(chn_path, spec):
    """True if the ``.chn`` *chn_path* holds the measurement *spec*: the same
    counts, live and real time each within :data:`TIME_TOLERANCE_S` (a
    Maestro ``.Chn`` keeps 20 ms, its ``.Spe`` whole seconds)."""
    try:
        have = read_chn(chn_path)
    except (OSError, ChnError):
        return False
    return (have.counts == spec.counts
            and abs(have.live_time - spec.live_time) <= TIME_TOLERANCE_S + 1e-9
            and abs(have.real_time - spec.real_time) <= TIME_TOLERANCE_S + 1e-9)


def convert_spe_files(paths):
    """Write a ``.chn`` next to every ``.spe`` of *paths* ("Auto spe-to-chn",
    Export > Convert .spe to .chn…).

    An existing ``.chn`` of the same name (any letter case) is never
    touched: if it holds the same measurement (:func:`chn_matches`) the
    ``.spe`` is skipped, otherwise it is an error for that file. A ``.spe``
    that cannot become a ``.chn`` (:class:`SpeError`) is an error and
    writes nothing. What the ``.chn`` cannot hold is the note of the written
    file. Paths that are no ``.spe`` are skipped; the others are still
    converted."""
    report = ConversionReport([], [], [])
    for path in paths:
        if not filetypes.is_spe(path):
            report.skipped.append((path, Msg("msg.core.chn.not_spe")))
            continue
        try:
            spec, data, notes = _read_spe_for_chn(path)
            target = default_chn_path(path)
            twin = existing_twin(target, CHN_EXTENSION)
            if twin is not None:
                if chn_matches(twin, spec):
                    report.skipped.append((path, Msg(
                        "msg.core.chn.same_exists",
                        name=os.path.basename(twin))))
                else:
                    report.failed.append((path, Msg(
                        "msg.core.chn.other_exists",
                        name=os.path.basename(twin))))
                continue
            written = _write_new(target, data, overwrite=False)
            report.written.append((path, written, "; ".join(notes) or None))
        except SpeError as exc:
            report.failed.append((path, str(exc)))
        except FileExistsError:
            report.failed.append((path, Msg(
                "msg.core.chn.appeared",
                name=os.path.basename(default_chn_path(path)))))
        except OSError as exc:
            report.failed.append(
                (path, exc.strerror or exc.__class__.__name__))
    return report


def convert_files(paths):
    """Convert every spectrum of *paths* into the other format, each file by
    its extension in any letter case ("Auto spe/chn convert", A024): a
    ``.chn`` gets a ``.spe`` (:func:`convert_chn_files`), a ``.spe`` a
    ``.chn`` (:func:`convert_spe_files`) — the rules of each direction
    unchanged, nothing is ever overwritten. The paths may be mixed; ONE
    report for the run.

    A file this run has written is not converted back, should it be among
    *paths* (a path named before its file existed): it is skipped with that
    reason. A path that is neither ``.spe`` nor ``.chn`` is skipped with a
    note — the others are still converted."""
    report = ConversionReport([], [], [])
    made = set()

    def key(path):
        return os.path.normcase(os.path.abspath(os.fspath(path)))

    for path in paths:
        if key(path) in made:
            report.skipped.append((path, Msg("msg.core.chn.written_now")))
            continue
        if filetypes.is_chn(path):
            one = convert_chn_files([path])
        elif filetypes.is_spe(path):
            one = convert_spe_files([path])
        else:
            report.skipped.append((path, Msg("msg.core.chn.left_alone")))
            continue
        made.update(key(target) for _source, target, _note in one.written)
        report.written += one.written
        report.skipped += one.skipped
        report.failed += one.failed
    return report


def has_energy_calibration(path):
    """Whether the ``.chn`` *path* carries an energy calibration of its own
    (A026, moved into the core by A024): an uncalibrated ``.chn`` is
    shown with E = channel (:func:`chn_to_spe_lines`), which is no
    calibration — told by the reader's marker ``energy_calibration is
    None``, not by comparing coefficients. False for an unreadable file;
    None for a path that is no ``.chn`` (its calibration is in its text)."""
    if not filetypes.is_chn(path):
        return None
    try:
        return read_chn(path).energy_calibration is not None
    except (ChnError, OSError, ValueError):
        return False
