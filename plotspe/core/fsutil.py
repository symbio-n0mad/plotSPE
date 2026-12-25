import os
import stat as _stat
from datetime import datetime


def read_text_lines(filepath):
	"""Read a text file's lines, tolerating non-UTF-8 encodings. Maestro /
	GammaVision .spe files are frequently latin-1 / cp1252; utf-8 is tried first,
	then cp1252, then latin-1 (which maps every byte and never fails).

	A binary ORTEC ``.chn`` gives the lines of the ``.spe`` made from it (in
	memory, cached — see :mod:`plotspe.core.chn`), so every spectrum reader
	takes it like a ``.spe``. An unreadable ``.chn`` raises ``ChnError``.
	A plain-text spectrum (A045, :func:`filetypes.is_text_spectrum`) gives
	the lines of a ``.spe`` made from it the same way
	(:mod:`plotspe.core.textspec`)."""
	from plotspe.core import chn, filetypes, textspec  # chn imports this module
	if filetypes.is_chn(filepath):
		return chn.spe_lines(filepath)
	if filetypes.is_text_spectrum(filepath):
		return textspec.spe_lines(filepath)
	for enc in ("utf-8", "cp1252", "latin-1"):
		try:
			with open(filepath, "r", encoding=enc) as f:
				return f.readlines()
		except UnicodeDecodeError:
			continue
	with open(filepath, "r", encoding="latin-1") as f:
		return f.readlines()


def read_text_lines_or_none(filepath):
	""":func:`read_text_lines`, or None when the file cannot be read.

	For callers that hand the lines of one file to several readers
	(``parse_file``, ``find_roi``, ``parse_meta`` …) so the file is read once
	(A011 punkt 9). On None each reader reads the file itself — and reports
	the failure exactly as it always did."""
	try:
		return read_text_lines(filepath)
	except Exception:
		return None


# The encodings read_text_lines tries, in its order.
TEXT_ENCODINGS = ("utf-8", "cp1252", "latin-1")


def text_encoding(filepath):
	"""The encoding :func:`read_text_lines` decodes *filepath* with (the
	first of :data:`TEXT_ENCODINGS` that decodes the whole file), or None for
	a ``.chn`` or a text spectrum (their lines are made in memory) and a
	file that cannot be read.
	Writing lines read from the file back in this encoding gives the same
	bytes (A010 punkt 6)."""
	from plotspe.core import filetypes
	try:
		if filetypes.is_chn(filepath) or filetypes.is_text_spectrum(filepath):
			return None
		with open(filepath, "rb") as f:
			data = f.read()
	except (OSError, TypeError, ValueError):
		return None
	for enc in TEXT_ENCODINGS:
		try:
			data.decode(enc)
			return enc
		except UnicodeDecodeError:
			continue
	return "latin-1"


def output_encoding(text, source=None):
	"""The encoding a text file of the program is written with when it
	carries lines read from the spectrum *source* (``.spe`` made by Add,
	Subtract, Rebin): the encoding the source was read with
	(:func:`text_encoding`), so what was read comes out unchanged — a
	latin-1/cp1252 Maestro header stays latin-1/cp1252, a UTF-8 one UTF-8.
	Without a readable source (a ``.chn`` read in memory) latin-1 like
	Maestro's own files (``chn._encoded``). UTF-8 whenever the text does not
	fit (it always reads back through :func:`read_text_lines`)."""
	enc = text_encoding(source) if source else None
	for candidate in (enc or "latin-1", "utf-8"):
		try:
			text.encode(candidate)
			return candidate
		except UnicodeEncodeError:
			continue
	return "utf-8"


class OutputError(OSError):
	"""An output file could not be written. The text says WHERE (the
	absolute path — outputs with a "Save as" name go to the current working
	directory, A010 punkt 7) and why; meant to be shown to the user as it
	is (``str()`` is just that text)."""

	def __str__(self):
		return self.strerror or super().__str__()


def output_error(exc, path):
	""":class:`OutputError` for the failed write of *path* (``exc`` the
	original error)."""
	why = getattr(exc, "strerror", None) or str(exc) or type(exc).__name__
	where = os.path.abspath(os.fspath(path))
	return OutputError(getattr(exc, "errno", None) or 0,
					   "could not write %s — %s" % (where, why), where)


def describe_error(exc):
	"""Text for the user: an :class:`OutputError` by its message (it names
	the file), anything else as ``Type: message``."""
	if isinstance(exc, OutputError):
		return str(exc)
	return "%s: %s" % (type(exc).__name__, exc)


def write_text_output(path, text, encoding="utf-8", mode="w"):
	"""Write *text* to the output file *path* (text mode: the platform's
	line ends, as every text output of the program).

	Any failure raises :class:`OutputError` naming the absolute path, and a
	file this call created is removed again — no empty or half-written
	output stays behind (a file that existed before is never removed)."""
	existed = os.path.exists(path)
	created = False
	try:
		with open(path, mode, encoding=encoding) as f:
			created = not existed
			f.write(text)
	except (OSError, UnicodeError, ValueError) as exc:
		if created:
			try:
				os.remove(path)
			except OSError:
				pass
		raise output_error(exc, path) from exc
	return path


def ensure_unique_filename(filename):
	# Get the file name without extension and the extension itself
	base, ext = os.path.splitext(filename)
	
	# Loop to check and modify the filename
	while os.path.exists(filename):
		base += "x"  # Append "b" to the base name
		filename = base + ext  # Combine with the original extension
	
	return filename
def write_to_file(file_path, content):
	"""
	Schreibt den angegebenen Inhalt in eine Textdatei.

	:param file_path: Pfad zur Textdatei, z.B. "example.txt"
	:param content: Der Inhalt, der in die Datei geschrieben werden soll (String).

	Haengt an (``"a"``) wie bisher, aber als UTF-8 (der CSV-Kopf enthaelt den
	vollen Pfad - unter Windows schlug cp1252 an manchem Zeichen fehl) und
	ohne Fehler zu verschlucken: ein Schreibfehler ist eine
	:class:`OutputError` (mit dem absoluten Pfad), eine dabei neu angelegte
	Datei wird wieder entfernt (A010 punkt 6/7). Vorher meldete das Programm
	"CSV export done", obwohl keine Datei entstand.
	"""
	write_text_output(file_path, content, encoding="utf-8", mode="a")
def _fmt_time(epoch):
	"""Epoch seconds -> human-readable local timestamp (blank on failure)."""
	try:
		return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")
	except (OverflowError, OSError, ValueError):
		return str(epoch)


def _owner_group(stats):
	"""(owner, group) resolved to names on POSIX, or numeric uid/gid strings —
	the ``pwd``/``grp`` modules do not exist on Windows."""
	uid, gid = getattr(stats, "st_uid", None), getattr(stats, "st_gid", None)
	owner, group = ("" if uid is None else str(uid)), ("" if gid is None else str(gid))
	try:
		import pwd
		owner = "%s (%s)" % (uid, pwd.getpwuid(uid).pw_name)
	except (ImportError, KeyError, TypeError):
		pass
	try:
		import grp
		group = "%s (%s)" % (gid, grp.getgrgid(gid).gr_name)
	except (ImportError, KeyError, TypeError):
		pass
	return owner, group


def get_file_metadata_string(filename):
	"""Return ALL metadata the operating system exposes for ``filename`` as a
	readable multi-line string.

	Beyond the size and the creation/modification/access times, this now dumps
	every ``st_*`` field ``os.stat`` reports on the running platform — including
	the OS-specific extras (``st_birthtime``/``st_flags``/``st_gen`` on
	macOS/BSD, ``st_file_attributes``/``st_reparse_tag`` on Windows) — so nothing
	the OS provides is hidden. Human-friendly labels come first; a final sweep
	adds any remaining raw ``st_*`` attribute not already shown."""
	stats = os.stat(filename)
	mode = getattr(stats, "st_mode", 0)
	owner, group = _owner_group(stats)

	# Friendly, labelled fields (the classic set kept verbatim + the rest).
	lines = [
		"File: %s" % filename,
		"Size: %s bytes" % stats.st_size,
		"Creation Time: %s" % _fmt_time(stats.st_ctime),
		"Last Modification Time: %s" % _fmt_time(stats.st_mtime),
		"Last Access Time: %s" % _fmt_time(stats.st_atime),
		"Permissions: %s (%s)" % (_stat.filemode(mode), oct(_stat.S_IMODE(mode))),
		"Owner: %s   Group: %s" % (owner, group),
		"Inode: %s   Device: %s   Hard links: %s"
		% (stats.st_ino, stats.st_dev, stats.st_nlink),
	]
	if hasattr(stats, "st_birthtime"):
		lines.append("Birth Time: %s" % _fmt_time(stats.st_birthtime))
	if getattr(stats, "st_blocks", None) is not None:
		lines.append("Blocks: %s   Block size: %s"
					 % (stats.st_blocks, getattr(stats, "st_blksize", "")))

	# Everything the OS provides that the labelled block did not already cover:
	# the platform-specific st_* extras, in a stable order. The _ns variants are
	# skipped (they duplicate the float times shown above) and the fields already
	# rendered above are excluded so nothing is listed twice.
	shown = {"st_size", "st_ctime", "st_mtime", "st_atime", "st_mode",
			 "st_uid", "st_gid", "st_ino", "st_dev", "st_nlink",
			 "st_birthtime", "st_blocks", "st_blksize"}
	extra = []
	for attr in sorted(a for a in dir(stats) if a.startswith("st_")):
		if attr in shown or attr.endswith("_ns"):
			continue
		try:
			value = getattr(stats, attr)
		except AttributeError:
			continue
		extra.append("%s: %s" % (attr, value))
	if extra:
		lines.append("Other OS metadata: " + "   ".join(extra))

	return "\n".join(lines)
