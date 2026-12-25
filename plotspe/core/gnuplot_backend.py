"""Minimal gnuplot backend: a thin wrapper around a gnuplot subprocess.

Replaces Ben Schneider's pyGnuplot `gp` class (MIT, 2018; licence in NOTICE)
with only the surface the app actually uses: `c()` to send a command and
`save()` to write column data (via `m_str`). The constructor launches gnuplot (a bundled one via
sys._MEIPASS when the package carries it, otherwise from PATH) and drains its stdout/stderr on reader threads
so writes never block. The 9 unused pyGnuplot methods were dropped.

The persistent pipe serves only the interactive window. Everything that writes
a file (preview PNG, "Plot!" to pdf/png, "Auto plot") runs gnuplot once over a
script file via :func:`run_script`; :func:`gp_path` spells paths for gnuplot
string literals.
"""
import itertools
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from subprocess import PIPE, Popen
from threading import Thread
from time import sleep  # noqa: F401  (kept for API parity with pyGnuplot)
from queue import Queue, Empty

# On Windows, gnuplot.exe is a console program: launched from a --noconsole /
# --windowed PyInstaller build it would flash its own console window. This flag
# suppresses that; it is 0 (a no-op) on Linux/macOS.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Data-file value of a channel a shorter spectrum does not have (m_str).
MISSING_VALUE = "NaN"


def bundled_gnuplot(base, system=None):
	"""The gnuplot program of a folder ``gnuplot/`` under *base* —
	``gnuplot/bin/gnuplot.exe`` on Windows, ``gnuplot/bin/gnuplot`` on
	Linux/macOS (*system*: default this one) — or None when it is not there.
	The packages carry gnuplot only when whoever built them put such a
	folder into the repo root (A056)."""
	system = system or platform.system()
	name = "gnuplot.exe" if system == "Windows" else "gnuplot"
	path = os.path.join(base, "gnuplot", "bin", name)
	return path if os.path.isfile(path) else None


def gnuplot_executable(base=None, system=None):
	"""Path/name of the gnuplot binary to launch.

	A gnuplot bundled with the built program (PyInstaller: under
	``sys._MEIPASS``, see :func:`bundled_gnuplot`) comes first, on every
	platform (A056); otherwise "gnuplot" from PATH — so a package without
	gnuplot or a plain source run uses an installed one. *base* and *system*
	stand in for the bundle folder and the platform (tests).
	"""
	if base is None:
		base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
	return bundled_gnuplot(base, system) or "gnuplot"


def gnuplot_version(executable=None, timeout=5.0):
	"""The first line of ``gnuplot --version`` (e.g. "gnuplot 6.0
	patchlevel 2") for Help > About (A042) — or None when gnuplot cannot be
	run (missing, failed, too slow). Without a console window on Windows."""
	exe = executable or gnuplot_executable()
	try:
		run = subprocess.run(
			[exe, "--version"], stdin=subprocess.DEVNULL,
			stdout=subprocess.PIPE, stderr=subprocess.PIPE,
			timeout=timeout, creationflags=NO_WINDOW)
	except (OSError, subprocess.SubprocessError):
		return None
	if run.returncode != 0:
		return None
	text = run.stdout.decode("utf-8", "replace").strip()
	return text.splitlines()[0].strip() if text else None


def gnuplot_found(executable=None):
	"""True when gnuplot can be started: *executable* (default:
	:func:`gnuplot_executable`) is a file or a program on PATH. Nothing is
	run — fast enough for every start of the program (A049)."""
	exe = executable or gnuplot_executable()
	return bool(os.path.isfile(exe) or shutil.which(exe))


def install_hint(system=None):
	"""How to install gnuplot on *system* (default: this one), as a
	message of the catalogue (A049)."""
	from plotspe.i18n import Msg
	system = system or platform.system()
	return Msg({"Windows": "msg.core.gnuplot_install.windows",
				"Darwin": "msg.core.gnuplot_install.macos"}.get(
					system, "msg.core.gnuplot_install.linux"))


def missing_gnuplot(executable=None):
	"""The message that gnuplot cannot be started and how to install it
	(a ``Msg``) — or None when :func:`gnuplot_found`. The window says it
	once at start, the command line and the automation instead of
	running a mode that needs gnuplot (A049)."""
	from plotspe.i18n import Msg
	exe = executable or gnuplot_executable()
	if gnuplot_found(exe):
		return None
	return Msg("msg.core.gnuplot_missing", exe=exe, install=install_hint())


#: values of QT_QPA_PLATFORM that draw on no screen
_NO_SCREEN_QT_PLATFORMS = ("offscreen", "minimal")


def screen_available(environ=None, system=None):
	"""True when a window of gnuplot can be shown here (A051): on Windows
	and macOS always; elsewhere (Linux, BSD …) only with a display
	(``DISPLAY`` or ``WAYLAND_DISPLAY``). Qt told to draw on no screen
	(``QT_QPA_PLATFORM=offscreen``/``minimal``, a headless run) counts as
	none on every system. Without a screen gnuplot's window terminal waits
	for a window that never comes — "Auto plot" then writes a file
	instead (``automation._run_plot``)."""
	env = os.environ if environ is None else environ
	system = system or platform.system()
	qpa = (env.get("QT_QPA_PLATFORM") or "").split(":")[0].strip().lower()
	if qpa in _NO_SCREEN_QT_PLATFORMS:
		return False
	if system in ("Windows", "Darwin"):
		return True
	return bool(env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"))


def _not_found_message(executable):
	from plotspe.i18n import Msg
	return Msg("msg.core.gnuplot_not_found", exe=executable)


class GnuplotTimeout(RuntimeError):
	""":func:`run_script` exceeded its timeout (the process was killed)."""


class GnuplotDied(RuntimeError):
	"""The persistent gnuplot of the interactive window has stopped."""


def _died_message(code):
	return ("gnuplot has stopped (%s) — the next \"Show plot\" starts a new one"
			% ("exit code %s" % code if code is not None else "pipe closed"))


# Encoding of the persistent pipe (interactive window): UTF-8 both ways, and
# the session starts with "set encoding utf8" (PIPE_SETUP) — like every script
# file (SCRIPT_HEADER). Before A012 the locale's: under Windows (cp1252) a
# title with "Δ" could not even be sent (A010).
PIPE_ENCODING = "utf-8"
PIPE_SETUP = "set encoding utf8"


def gp_path(path):
	"""*path* spelled for use inside a gnuplot string literal.

	gnuplot reads a backslash in ``"…"`` as an escape (``"C:\\Users\\x"`` turns
	into ``C:Usersx``), so every path the program puts into a script must use
	forward slashes — which Windows accepts as separators too. POSIX paths
	contain no backslashes, so they pass through unchanged."""
	return os.fspath(path).replace("\\", "/")


def write_temp_data(text, prefix="plotspe_data_"):
	"""Write *text* (gnuplot column data) to a NEW uniquely named temp file
	and return its path. Each one-shot run gets its own file, so two program
	instances plotting at the same time never overwrite each other's data;
	the caller removes the file after the run."""
	fd, path = tempfile.mkstemp(prefix=prefix, suffix=".csv")
	with os.fdopen(fd, "w", encoding="utf-8") as f:
		f.write(text)
	return path


def remove_quietly(path):
	"""Delete *path*, ignoring a file that is already gone or locked."""
	try:
		os.remove(path)
	except OSError:
		pass


# First line of every run_script script: the file is written as UTF-8, and
# gnuplot must know it (Windows otherwise decodes file names as ANSI).
SCRIPT_HEADER = "set encoding utf8\n"


def run_script(commands, cwd=None, timeout=None):
	"""Run gnuplot once over *commands* (a list of command lines or one text)
	and return the :class:`subprocess.CompletedProcess` (``returncode``,
	``stdout``, ``stderr`` as text).

	The commands are written as UTF-8 with LF line ends into a temporary script
	file which gnuplot is started with — never piped into its stdin: on Windows
	gnuplot drops characters from the stdin pipe right after switching to a
	file terminal (``set terminal pngcairo`` + ``set output …`` arrives as
	``t output …``, so the image goes to stdout instead of the file). Started
	on a script file it behaves the same on every platform.

	The script starts with ``set encoding utf8`` (:data:`SCRIPT_HEADER`),
	because it IS UTF-8: without the line, Windows gnuplot reads relative file
	names as ANSI and ``set output "Größe.png"`` writes ``GrÃ¶ÃŸe.png``.
	Rendered titles/labels are unaffected by the line. Commands that follow
	(e.g. user custom commands) may still change the encoding.

	stdin is the null device. That does NOT make a ``pause -1`` in user
	commands return: on Windows gnuplot then waits until *timeout* — so pass
	one for file output.

	*cwd* is the working directory relative output names resolve against.
	A missing gnuplot raises a :class:`RuntimeError`, an exceeded *timeout*
	(seconds) a :class:`GnuplotTimeout` (also a ``RuntimeError``), both with
	a readable message. The script file is removed afterwards."""
	if isinstance(commands, str):
		text = commands
	else:
		text = "\n".join(commands)
	text = SCRIPT_HEADER + text
	if not text.endswith("\n"):
		text += "\n"
	fd, script = tempfile.mkstemp(prefix="plotspe_", suffix=".gp")
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(text.encode("utf-8"))
		executable = gnuplot_executable()
		try:
			return subprocess.run(
				[executable, script], cwd=cwd, stdin=subprocess.DEVNULL,
				stdout=subprocess.PIPE, stderr=subprocess.PIPE,
				encoding="utf-8", errors="replace",
				creationflags=NO_WINDOW,  # hide gnuplot's console on Windows
				timeout=timeout)
		except FileNotFoundError:
			raise RuntimeError(_not_found_message(executable))
		except subprocess.TimeoutExpired:
			raise GnuplotTimeout("gnuplot did not finish within %s s" % timeout)
	finally:
		remove_quietly(script)


_SET_OUTPUT = 'set output "'


def output_names(commands):
	"""File names the ``set output "…"`` commands of *commands* write to."""
	names = []
	for cmd in commands:
		for raw in cmd.splitlines():
			line = raw.strip()
			if line.startswith(_SET_OUTPUT) and line.endswith('"'):
				names.append(line[len(_SET_OUTPUT):-1])
	return names


def run_script_writing(commands, cwd, timeout=None, runner=None):
	""":func:`run_script` for a script that writes output files (pdf/png):
	returns ``(proc, outputs, missing)`` — the absolute paths its
	``set output`` commands name (relative to *cwd*) and those of them that
	are missing or empty afterwards.

	A failed run (exit code not 0, a missing or empty output, a timeout)
	removes every output file that did NOT exist before the run: gnuplot
	creates the file at ``set output`` and an error afterwards (e.g. in the
	custom commands) left an empty or half image behind, and the next
	"Plot!" wrote ``…x.png`` (A010 punkt 14). A file that existed before the
	run is never touched. A timeout is raised again after the clean-up.
	*runner* replaces :func:`run_script` (the callers pass their own module
	name, so a test can wrap it)."""
	outputs = [os.path.join(cwd, name) for name in output_names(
		commands if not isinstance(commands, str) else [commands])]
	before = {p for p in outputs if os.path.exists(p)}

	def clean():
		for p in outputs:
			if p not in before:
				remove_quietly(p)

	try:
		proc = (runner or run_script)(commands, cwd=cwd, timeout=timeout)
	except GnuplotTimeout:
		clean()
		raise
	missing = [p for p in outputs
			   if not os.path.isfile(p) or os.path.getsize(p) == 0]
	if proc.returncode != 0 or missing:
		clean()
	return proc, outputs, missing


class gp(object):
	def __init__(self):
		self.gnuplot_address = gnuplot_executable()

		try:
			self.p = Popen([self.gnuplot_address], stdin=PIPE, stderr=PIPE, stdout=PIPE,
						   bufsize=1, shell=False, universal_newlines=True,
						   encoding=PIPE_ENCODING,
						   creationflags=NO_WINDOW)  # hide gnuplot's console on Windows
		except FileNotFoundError:
			raise RuntimeError(_not_found_message(self.gnuplot_address))
		self.q_err = Queue()
		self.t_err = Thread(target=self.enqueue_std, args=(self.p.stderr, self.q_err))
		self.t_err.daemon = True
		self.t_err.start()
		self.q_out = Queue()
		self.t_out = Thread(target=self.enqueue_std, args=(self.p.stdout, self.q_out))
		self.t_out.daemon = True
		self.t_out.start()
		self.c(PIPE_SETUP)  # the pipe speaks UTF-8 (A012)
		self.r()  # clear return buffer

	def enqueue_std(self, out, queue):
		"""Drain one output pipe of gnuplot into *queue* until it closes.

		Reads BYTES and decodes each line itself with ``errors="replace"``
		(:data:`PIPE_ENCODING`): a byte the codec does not
		know killed the thread before, the pipe then filled up and the next
		write to gnuplot could hang (A010 punkt 24). Never raises."""
		raw = getattr(out, "buffer", out)
		try:
			while True:
				line = raw.readline()
				if not line:
					break
				if isinstance(line, bytes):
					line = line.decode(PIPE_ENCODING, errors="replace")
				queue.put(line.replace("\r\n", "\n"))
		except (OSError, ValueError):
			pass                       # pipe closed under us: just stop
		finally:
			try:
				out.close()
			except (OSError, ValueError):
				pass

	def alive(self):
		"""True while the gnuplot process runs."""
		return self.p.poll() is None

	def c(self, command):
		"""Send one command. A gnuplot that has stopped (window process
		crashed, ended) raises :class:`GnuplotDied` with a readable text
		instead of a bare ``BrokenPipeError`` (A010 punkt 24)."""
		try:
			self.p.stdin.write(command + '\n')
			self.p.stdin.flush()
		except OSError as exc:         # BrokenPipeError, EINVAL on Windows
			raise GnuplotDied(_died_message(self.p.poll())) from exc

	def r(self, vtype=str, timeout=0.05):
		lines = []
		while True:
			try:
				line = self.q_err.get(timeout=timeout)
				lines.append(vtype(line.strip()))
			except Empty:
				break
		return lines

	def m_str(self, data, delimiter=' '):
		''' turn data into string format 
		this string format can be used when sending data to gnuplot
		usually via: plot "-" u 1:2 w lp

		Spectra of different length are padded with ``NaN`` (gnuplot skips
		such a point) instead of all being cut to the shortest — the peak
		of a 4096-channel spectrum beside a 2048-channel one was missing
		from the gnuplot image (A010 punkt 24). Equal lengths: unchanged.
		A float NaN in the data is written as that missing value too.'''
		xy = list(itertools.zip_longest(*data, fillvalue=MISSING_VALUE))
		parts = []
		for i in xy:
			for j in i:
				# an empty value (NaN: a channel without a usable
				# efficiency, A062) is the same missing value
				parts.append((MISSING_VALUE if isinstance(j, float) and j != j
							  else str(j)) + delimiter)
			parts.append('\n')
		return ''.join(parts)

	def save(self, data, filename='tmp.dat', delimiter=' '):
		'''
		saves numbers arrays and text into filename (default = 'tmp.dat)
		(assumes equal sizes and 2D data sets)
		>>> s(data, filename='tmp.dat')  # overwrites/creates tmp.dat
		'''
		with open(filename, 'w') as f:
			filestr = self.m_str(data, delimiter=delimiter)
			f.write(filestr)
			f.close()  # write the rest and close
