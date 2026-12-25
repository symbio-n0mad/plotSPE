"""The text catalogue of the user interface (A039): English and German.

GUI-free on purpose — no Qt import — so the command line (:mod:`plotspe.cli`,
A041) and the headless automation can use it as well as the window.

* :func:`tr` gives the text of a key in the current language:
  ``tr("action.quit")`` -> ``"Quit"`` or ``"Beenden"``. Named placeholders
  are filled with ``str.format``: ``tr("main.roi_decay_tip",
  shortcut="Ctrl+T")``. A text that its caller fills with ``%`` (the bundled
  texts of :mod:`plotspe.gui_modern.labels`) keeps its ``%s``/``%d`` — the
  tests check that both languages carry the same placeholders.
* A key the current language lacks falls back to English, a key English
  lacks to the key itself — a missing text never stops the program.
* The current language is held here (:func:`set_language`,
  :func:`get_language`); the window reads it from the configuration key
  ``language`` at start (``config_bridge.get_language``), missing = English.

The texts live in Python modules, one per language
(``plotspe/lang/en.py``, ``plotspe/lang/de.py``): imported like any module,
they need no file path and PyInstaller bundles them with the package
(``collect_submodules('plotspe')`` in ``packaging/plotspe.spec``).

Keys are grouped by where the text is shown: ``menu.*`` (menu titles),
``action.*`` (menu entries), ``tip.*`` (their tooltips), ``status.*``,
``main.*`` (main window), ``dialog.*`` (dialogs), ``nuclides.*``,
``msg.*`` (messages: ``msg.win.*`` status bar and message boxes of the
window, ``msg.console.*`` the console lines of the automation,
``msg.core.*`` texts of :mod:`plotspe.core` and the driver), ``cli.*`` (the
command line).

A041 — messages of the core and the console:

* :class:`Msg` is a text of the program's core that a window or a console
  shows in its language, while files, logs and ``str()`` get the English
  text: it IS that English ``str`` and carries its key and values;
  :func:`shown` gives the text in the current language (also of an
  exception whose message is a ``Msg``). So an output file stays English
  whatever the language — a ``Msg`` written into it is its English text.
* :func:`choose_language`: the language of the console (command line and
  automation): the option ``--lang`` > the key ``language`` of the run's
  configuration > the environment variable ``PLOTSPE_LANG`` > English.
"""

from __future__ import annotations

import os

from plotspe.lang import de as _de
from plotspe.lang import en as _en

#: the default language — and the one every other falls back to
DEFAULT = "en"

#: language code -> its texts
CATALOGS = {"en": _en.TEXTS, "de": _de.TEXTS}

#: the languages offered, each named in its own language (never translated)
LANGUAGE_NAMES = {"en": "English", "de": "Deutsch"}

#: the environment variable that names the language of the console
ENV_VAR = "PLOTSPE_LANG"

_current = DEFAULT


def normalize_language(value):
    """The language code of *value* ("de", "DE", "de_DE", " de-AT "), or
    ``None`` when it names no language of the catalogue (also for a value
    that is no text at all, e.g. from a hand-edited configuration)."""
    if not isinstance(value, str):
        return None
    code = value.strip().lower().replace("-", "_").split("_", 1)[0]
    return code if code in CATALOGS else None


def set_language(code) -> str:
    """Make *code* the current language; an unknown one means English.
    Returns the language now in effect."""
    global _current
    _current = normalize_language(code) or DEFAULT
    return _current


def get_language() -> str:
    """The current language code (``"en"`` or ``"de"``)."""
    return _current


def text_of(key: str, language: str | None = None) -> str:
    """The raw catalogue text of *key* in *language* (default: the current
    one), unfilled: the language's own, else English, else the key."""
    texts = CATALOGS.get(language or _current) or CATALOGS[DEFAULT]
    if key in texts:
        return texts[key]
    return CATALOGS[DEFAULT].get(key, key)


def tr(key: str, **values) -> str:
    """The text of *key* in the current language, its named placeholders
    (``{name}``) filled from *values*."""
    text = text_of(key)
    return text.format(**values) if values else text


def choose_language(option=None, config=None, environ=None) -> str:
    """The language of a console run (A041): the first usable of the
    option ``--lang`` (*option*), the key ``language`` of the run's
    configuration (*config*) and the environment variable
    ``PLOTSPE_LANG`` (*environ*, default ``os.environ``) — else English.
    An unusable value is passed over, never an error."""
    env = os.environ if environ is None else environ
    for value in (option, config, env.get(ENV_VAR)):
        code = normalize_language(value)
        if code:
            return code
    return DEFAULT


def _filled(text, values, language):
    if not values:
        return text
    return text.format(**{k: (v.text(language) if isinstance(v, Msg) else v)
                          for k, v in values.items()})


class Msg(str):
    """A message of the program's core (A041): the English text of *key*
    filled with *values* — that is the ``str`` itself, so a file, a log or
    a caller that compares texts gets English as before — plus *key* and
    *values*, so :func:`shown` (a window, the console) gives it in the
    current language. A value that is a ``Msg`` itself is shown in the
    same language."""

    def __new__(cls, key, /, **values):
        self = super().__new__(cls, _filled(text_of(key, DEFAULT), values,
                                            DEFAULT))
        self.key = key
        self.values = values
        return self

    def text(self, language=None) -> str:
        """The message in *language* (default: the current one)."""
        return _filled(text_of(self.key, language), self.values, language)

    def __reduce__(self):
        return (_message, (self.key, self.values))


def _message(key, values):
    return Msg(key, **values)


def shown(value, language=None) -> str:
    """What a window or the console shows of *value* in *language*
    (default: the current one): a :class:`Msg` in that language, an
    exception by its message (a ``Msg`` message in that language), all
    else as ``str()``."""
    if isinstance(value, Msg):
        return value.text(language)
    if isinstance(value, BaseException):
        args = value.args
        if len(args) == 1 and isinstance(args[0], Msg):
            return args[0].text(language)
    return str(value)
