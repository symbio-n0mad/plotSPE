"""Where plotSPE keeps its configuration file ``plotConfig.json`` (A049).

GUI-free; the one place that decides it (``plotSPE.CONFIG_FILE`` is its
result). The rule, the same on every platform:

1. The environment variable ``PLOTSPE_CONFIG`` names the file — it wins
   (the tests, the golden harnesses and anyone who wants a second set of
   settings use it).
2. Beside the program, as always, when its folder is writable AND
   - a ``plotConfig.json`` is already there (an existing installation
     keeps its settings), or
   - it is a source tree (run with Python, not an installed package in
     ``site-packages``), or
   - it is a portable Windows folder (the packaged program on Windows).
3. Otherwise in the user's settings folder: ``%APPDATA%\\plotSPE`` (Windows),
   ``~/Library/Application Support/plotSPE`` (macOS),
   ``$XDG_CONFIG_HOME/plotSPE`` or ``~/.config/plotSPE`` (Linux and
   others) — for the packaged program on Linux/macOS, an AppImage (mounted
   read-only), ``Program Files`` and a ``pip install`` into
   ``site-packages``, where the folder of the program is no place for
   settings. The folder is created when it is chosen.

Every argument that the running program would take from ``sys``/``os``
can be given, so the rule is tested without a frozen build.
"""

from __future__ import annotations

import os
import platform
import sys
import tempfile
from dataclasses import dataclass

#: the name of the configuration file
CONFIG_NAME = "plotConfig.json"

#: the environment variable that points the program at another file
ENV_VAR = "PLOTSPE_CONFIG"

#: the folder of plotSPE inside the user's settings folder
APP_FOLDER = "plotSPE"

#: kinds of location (:attr:`ConfigLocation.kind`)
ENVIRONMENT = "environment"
PROGRAM = "program"
USER = "user"

#: folder names of installed Python packages (a pip install, not a source tree)
_PACKAGE_FOLDERS = ("site-packages", "dist-packages")


@dataclass(frozen=True)
class ConfigLocation:
    """The configuration file in effect (``path``) and why it is there
    (``kind``: :data:`ENVIRONMENT`, :data:`PROGRAM` or :data:`USER`).
    ``unused``: a ``plotConfig.json`` beside the program that is not
    taken because its folder cannot be written (A051), else None."""
    path: str
    kind: str
    unused: str | None = None


def _slashes(path):
    # the program has always spelled this path with "/" (Windows takes it)
    return path.replace("\\", "/")


def program_dir(module_file, frozen=None, executable=None):
    """The folder of the program: beside the executable when it is frozen
    (PyInstaller), otherwise the folder of *module_file* (``plotSPE.py``)."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if frozen:
        folder = os.path.dirname(executable or sys.executable)
    else:
        folder = os.path.dirname(os.path.abspath(module_file))
    return _slashes(folder)


def user_config_dir(system=None, environ=None, home=None):
    """The user's settings folder of plotSPE on *system* (default: this
    one) — without a new dependency, by the platforms' conventions."""
    system = system or platform.system()
    env = os.environ if environ is None else environ
    home = home or os.path.expanduser("~")
    if system == "Windows":
        base = env.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
    elif system == "Darwin":
        base = os.path.join(home, "Library", "Application Support")
    else:
        base = env.get("XDG_CONFIG_HOME") or ""
        # the XDG rule: a relative value is invalid and ignored
        if not os.path.isabs(base):
            base = os.path.join(home, ".config")
    return os.path.join(base, APP_FOLDER)


def is_writable_dir(path):
    """True when a file can be created in the folder *path* — tried, not
    guessed (``os.access`` does not know Windows' access rules)."""
    if not os.path.isdir(path):
        return False
    try:
        fd, probe = tempfile.mkstemp(prefix=".plotspe-write-test-", dir=path)
    except OSError:
        return False
    os.close(fd)
    try:
        os.remove(probe)
    except OSError:
        pass
    return True


def is_package_dir(path):
    """True for the folder of an installed package (``site-packages``)."""
    name = os.path.basename(os.path.normpath(path))
    return name.lower() in _PACKAGE_FOLDERS


def keeps_config_beside_program(folder, frozen=False, system=None,
                                writable=is_writable_dir):
    """Rule point 2: True when the configuration stays in the program's
    *folder*."""
    if not writable(folder):
        return False
    if os.path.isfile(os.path.join(folder, CONFIG_NAME)):
        return True
    if frozen:
        return (system or platform.system()) == "Windows"
    return not is_package_dir(folder)


def config_location(folder, frozen=None, system=None, environ=None,
                    home=None, writable=is_writable_dir, create=True):
    """The :class:`ConfigLocation` for a program in *folder*
    (:func:`program_dir`) by the rule of this module. *create*: make the
    user's settings folder when it is chosen (a failure is left to the
    first save, which reports it)."""
    env = os.environ if environ is None else environ
    if env.get(ENV_VAR):
        return ConfigLocation(env[ENV_VAR], ENVIRONMENT)
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if keeps_config_beside_program(folder, frozen, system, writable):
        return ConfigLocation(_slashes(os.path.join(folder, CONFIG_NAME)),
                              PROGRAM)
    target = user_config_dir(system, env, home)
    if create:
        try:
            os.makedirs(target, exist_ok=True)
        except OSError:
            pass
    beside = os.path.join(folder, CONFIG_NAME)
    unused = _slashes(beside) if os.path.isfile(beside) else None
    return ConfigLocation(_slashes(os.path.join(target, CONFIG_NAME)), USER,
                          unused)


def elsewhere_note(location):
    """The note that the settings are no longer read from the
    ``plotConfig.json`` beside the program (its folder cannot be
    written), but from the user's settings folder — a ``Msg`` while
    that folder holds no configuration yet, else None (A051). So it is
    said until the program first saves its settings there (the window
    does when it closes), not at every start."""
    if location.unused is None or os.path.isfile(location.path):
        return None
    from plotspe.i18n import Msg
    return Msg("msg.core.config_elsewhere", old=location.unused,
               new=location.path)
