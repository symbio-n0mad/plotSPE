"""A041: Meldungen, Kurzanleitung und Kommandozeile zweisprachig.

* Statusleiste, Meldungsfenster und Rückfragen des Fensters, die Konsole der
  Automatik und die Kommandozeile sprechen die eingestellte Sprache;
  Englisch bleibt die Vorgabe und bleibt byte-gleich (der Kern liefert
  :class:`plotspe.i18n.Msg`: ein englischer `str` mit Schlüssel).
* Dateien bleiben in jeder Sprache dieselben (englisch).
* `plotspe --lang en|de`; Vorrang `--lang` > `language` der `--config` >
  `PLOTSPE_LANG` > en; Hilfe und argparse-Fehler zweisprachig.
* `docs/user-guide.de.md` hat dieselbe Überschriftenfolge wie
  `docs/user-guide.md`.
* Kein deutsches Literal mehr in `plotspe/` (und `plotSPE.py`) außerhalb von
  `lang/de.py`; keine englische Meldung als Literal in den umgestellten
  Aufrufen (Ausnahmen begründet).
"""

import ast
import copy
import io
import json
import os
import pickle
import re
import shutil
import sys
from contextlib import redirect_stderr, redirect_stdout

import pytest

import plotSPE as P
from plotspe import automation, cli, i18n
from plotspe.i18n import Msg, shown
from plotspe.gui_modern import config_bridge
from plotspe.gui_modern.state import GuiState
from tests.test_ui_layout_a027 import make_win, qapp  # noqa: F401

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")
EN, DE = i18n.CATALOGS["en"], i18n.CATALOGS["de"]


@pytest.fixture(autouse=True)
def _english_again(monkeypatch):
    """Language, Qt translation and PLOTSPE_LANG are global: every test
    starts and ends in English without the variable."""
    monkeypatch.delenv(i18n.ENV_VAR, raising=False)
    i18n.set_language("en")
    yield
    i18n.set_language("en")
    if "PySide6" in sys.modules:
        from plotspe.gui_modern.app import install_qt_translation
        install_qt_translation("en")


# --------------------------------------------------------------------------- #
# Msg: English str, shown in the language
# --------------------------------------------------------------------------- #
def test_a_core_message_is_english_and_shown_in_the_language():
    from plotspe.core import decay
    with pytest.raises(decay.DecayError) as info:
        decay.half_life_seconds(1, "y")
    exc = info.value
    english = "unknown half-life unit 'y' (use s, min, h, d or a)"
    assert str(exc) == english                     # files, logs: as before
    i18n.set_language("de")
    assert str(exc) == english                     # str stays English
    assert shown(exc) == DE["msg.core.decay.unknown_unit"].format(unit="y")
    assert shown(exc) != english and shown(exc, "en") == english


def test_a_message_inside_a_message_is_shown_in_the_same_language():
    from plotspe.core.batch_eval import EvalSettings
    with pytest.raises(ValueError) as info:
        EvalSettings(fwhm_kev=-1)
    assert str(info.value) == ("expected FWHM must be a positive number, "
                               "not -1.0")
    german = shown(info.value, "de")
    assert german == "erwartete FWHM muss eine positive Zahl sein, nicht -1.0"


def test_msg_survives_copy_and_pickle():
    m = Msg("msg.core.batch.not_positive",
            what=Msg("msg.core.batch.what_width"), value="0")
    for twin in (copy.deepcopy(m), pickle.loads(pickle.dumps(m))):
        assert twin == m and twin.key == m.key
        assert twin.text("de") == m.text("de") != str(m)


def test_plain_values_are_shown_as_they_are():
    assert shown("plain") == "plain"
    assert shown(ValueError("x", "y")) == str(ValueError("x", "y"))
    assert shown(OSError(2, "No such file")) == "[Errno 2] No such file"


# --------------------------------------------------------------------------- #
# the window
# --------------------------------------------------------------------------- #
def test_window_messages_follow_the_language(make_win, monkeypatch):
    from plotspe.gui_modern import app as app_module
    seen = []
    monkeypatch.setattr(app_module.QMessageBox, "warning",
                        lambda parent, title, text, *a: seen.append(
                            (title, text)))
    win = make_win(GuiState(rows=[], settings=dict(P.EXTRA_CONFIG[0])))
    win._files_or_warn()
    win.language_actions["de"].trigger()
    win._files_or_warn()
    assert seen == [("No files", "Add at least one enabled spectrum file."),
                    (DE["msg.win.no_files_title"], DE["msg.win.no_files"])]
    win._marker_ref = None
    win._apply_user_rois_to_all()                   # a status message
    assert win.statusBar().currentMessage() == DE["msg.win.no_reference"]
    win.language_actions["en"].trigger()
    win._apply_user_rois_to_all()
    assert win.statusBar().currentMessage() == "No reference spectrum"


# --------------------------------------------------------------------------- #
# the console of the automation
# --------------------------------------------------------------------------- #
def _automation(tmp_path, monkeypatch, mode, files, config_language=None):
    store = tmp_path / "plotConfig.json"
    data = {"config1": [], "config2": [dict(P.EXTRA_CONFIG[0])]}
    if config_language:
        data["language"] = config_language
    store.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(config_bridge, "config_path", lambda: str(store))
    monkeypatch.setattr(P, "load_config", lambda: ([], [dict(
        P.EXTRA_CONFIG[0], automation_var=mode, outputname="res")]))
    monkeypatch.setattr(sys, "argv", ["plotSPE.py"] + files)
    monkeypatch.chdir(tmp_path)
    out = io.StringIO()
    with redirect_stdout(out):
        automation.run_automation()
    assert i18n.get_language() == "en"           # restored afterwards
    return out.getvalue()


@pytest.mark.parametrize("how", ["env", "config"])
def test_the_automation_console_speaks_german(tmp_path, monkeypatch, how):
    spe = str(tmp_path / "a.spe")
    shutil.copyfile(MINI, spe)
    if how == "env":
        monkeypatch.setenv(i18n.ENV_VAR, "de")
    out = _automation(tmp_path, monkeypatch, "Auto add", [spe],
                      config_language="de" if how == "config" else None)
    assert DE["msg.console.mode"] % "Auto add" in out
    assert DE["msg.console.add_too_few"] in out
    assert "need at least two spectra" not in out


def test_the_automation_console_is_english_by_default(tmp_path, monkeypatch):
    spe = str(tmp_path / "a.spe")
    shutil.copyfile(MINI, spe)
    out = _automation(tmp_path, monkeypatch, "Auto add", [spe])
    assert "Automation: Auto add" in out
    assert "Auto add: need at least two spectra." in out


def test_the_written_files_do_not_depend_on_the_language(tmp_path,
                                                         monkeypatch):
    written = {}
    for lang in ("en", "de"):
        folder = tmp_path / lang
        folder.mkdir()
        a, b = str(folder / "a.spe"), str(folder / "b.spe")
        shutil.copyfile(MINI, a)
        shutil.copyfile(MINI, b)
        if lang == "de":
            monkeypatch.setenv(i18n.ENV_VAR, "de")
        _automation(folder, monkeypatch, "Auto add", [a, b])
        written[lang] = (folder / "res.spe").read_bytes()
    assert written["en"] == written["de"]


def test_the_roi_report_line_is_english_unless_german(tmp_path, monkeypatch):
    """The German legacy line of the ROI report ('String erfolgreich …')
    is English by default now, German with de; the file is the same."""
    from plotspe.core import export
    monkeypatch.chdir(tmp_path)
    lines = {}
    for lang in ("en", "de"):
        i18n.set_language(lang)
        out = io.StringIO()
        with redirect_stdout(out):
            export.write_roi_report("r_%s.txt" % lang, "", "1 2", "3", "4")
        lines[lang] = out.getvalue()
    assert lines["en"] == "File successfully saved as: %s\n" % (
        tmp_path / "r_en.txt")
    assert lines["de"] == DE["msg.console.saved"] % (tmp_path / "r_de.txt") \
        + "\n"
    assert ((tmp_path / "r_en.txt").read_bytes()
            == (tmp_path / "r_de.txt").read_bytes())


# --------------------------------------------------------------------------- #
# the command line
# --------------------------------------------------------------------------- #
def _cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv)
    assert i18n.get_language() == "en"           # restored afterwards
    return code, out.getvalue(), err.getvalue()


def test_language_precedence(tmp_path):
    de_cfg, en_cfg = tmp_path / "de.json", tmp_path / "en.json"
    de_cfg.write_text('{"language": "de"}', encoding="utf-8")
    en_cfg.write_text('{"language": "en"}', encoding="utf-8")
    env_de = {i18n.ENV_VAR: "de"}
    assert cli.language_of(["add", "a.spe"], {}) == "en"
    assert cli.language_of(["add", "a.spe"], env_de) == "de"
    assert cli.language_of(["add", "--config", str(en_cfg)], env_de) == "en"
    assert cli.language_of(["add", "--config=%s" % de_cfg], {}) == "de"
    assert cli.language_of(["--lang", "en", "add", "--config", str(de_cfg)],
                           env_de) == "en"
    assert cli.language_of(["--lang=de", "add"], {}) == "de"
    # an unusable value is passed over, never an error
    assert cli.language_of(["add", "--config", str(tmp_path / "no.json")],
                           {i18n.ENV_VAR: "xx"}) == "en"


def test_cli_errors_in_german(tmp_path, monkeypatch):
    missing = str(tmp_path / "nope.spe")
    code, _out, err = _cli(["--lang", "de", "add", missing])
    assert code == cli.EXIT_USAGE
    assert err == DE["cli.error"] % (DE["cli.no_such_input"] % missing) + "\n"
    monkeypatch.setenv(i18n.ENV_VAR, "de")
    code, _out, err = _cli(["nosuch"])
    assert code == cli.EXIT_USAGE
    assert err.startswith(DE["cli.argparse.usage"]) and "plotspe: Fehler:" in err
    code, _out, err = _cli(["--lang", "en", "add", missing])
    assert err == "plotspe: error: %s: no such file or folder\n" % missing


def test_cli_help_in_both_languages(monkeypatch):
    code, out_en, _ = _cli(["add", "--help"])
    assert code == 0 and out_en.startswith("usage: plotspe add")
    assert "show this help message and exit" in out_en
    code, out_de, _ = _cli(["--lang", "de", "add", "--help"])
    assert code == 0 and out_de.startswith("Aufruf: plotspe add")
    assert DE["cli.argparse.help"] in out_de and DE["cli.add"] in out_de
    assert DE["cli.argparse.options"] + ":" in out_de
    for english in ("usage:", "options:", "show this help", "add the spectra"):
        assert english not in out_de
    code, top, _ = _cli(["--lang", "de", "--help"])
    assert DE["cli.exit.2"].split()[0] in top and "Exit-Codes" in top


def test_argparse_is_left_as_it_was():
    import argparse
    before = (argparse._, argparse.ngettext)
    _cli(["--lang", "de", "add", "--help"])
    assert (argparse._, argparse.ngettext) == before


# --------------------------------------------------------------------------- #
# the short guide in German
# --------------------------------------------------------------------------- #
def _headings(name):
    with open(os.path.join(REPO, "docs", name), encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return [m.group(1) for m in re.finditer(r"^(#+) ", text, re.M)]


def test_the_german_guide_has_the_same_headings():
    english, german = _headings("user-guide.md"), _headings("user-guide.de.md")
    assert len(english) > 15
    assert german == english


# --------------------------------------------------------------------------- #
# no German literal outside de.py, no English message literal
# --------------------------------------------------------------------------- #
_GERMAN = re.compile(r"[äöüÄÖÜß]|\b(und|oder|nicht|mit|für|Datei|Spektren|"
                     r"Kanal|Einstellungen|Auswertung|Vorschau|erfolgreich|"
                     r"gespeichert|Fehler|Warnung|keine|ist|wird|werden|"
                     r"Konfiguration|der|die|das|ein|eine)\b")

#: (file, enclosing name) -> why a German literal may stay there
_GERMAN_ALLOWED = {
    ("plotSPE.py", "gp_script_list"):
        "gnuplot example scripts (fit templates) written into the user's "
        "script — file content, not a message",
}


def _python_files():
    yield "plotSPE.py"
    for folder, _dirs, files in os.walk(os.path.join(REPO, "plotspe")):
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.relpath(os.path.join(folder, name), REPO)


def _tree(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        tree = ast.parse(f.read(), rel)
    docs, owner = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            body = node.body
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)):
                docs.add(id(body[0].value))
        if isinstance(node, (ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef, ast.Assign)):
            name = (node.name if not isinstance(node, ast.Assign) else
                    getattr(node.targets[0], "id", None))
            for sub in ast.walk(node):
                owner.setdefault(id(sub), name)
    return tree, docs, owner


def test_no_german_literal_outside_de_py():
    """German texts live in plotspe/lang/de.py only; docstrings and comments
    may quote German (the Handbuch is German)."""
    found = []
    for rel in _python_files():
        if rel.replace(os.sep, "/") == "plotspe/lang/de.py":
            continue
        tree, docs, _owner_of = _tree(rel)
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[id(child)] = node
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                    and id(node) not in docs
                    and _GERMAN.search(node.value.replace("Kölner Burg", ""))):
                up, names = node, set()
                while id(up) in parents:
                    up = parents[id(up)]
                    if isinstance(up, (ast.FunctionDef, ast.ClassDef)):
                        names.add(up.name)
                    elif isinstance(up, ast.Assign):
                        names.add(getattr(up.targets[0], "id", None))
                if any((rel, n) in _GERMAN_ALLOWED for n in names):
                    continue
                found.append((rel, node.lineno, node.value[:60]))
    assert not found


#: the files whose messages A041 put into the catalogue
_CONVERTED = ["plotSPE.py", "plotspe/automation.py", "plotspe/cli.py",
              "plotspe/gui_modern/app.py", "plotspe/gui_modern/driver.py",
              "plotspe/gui_modern/state.py",
              "plotspe/gui_modern/config_bridge.py",
              "plotspe/core/export.py", "plotspe/core/roi.py",
              "plotspe/core/decay.py", "plotspe/core/calibrate.py",
              "plotspe/core/efficiency.py", "plotspe/core/auto_outputs.py",
              "plotspe/core/batch_eval.py", "plotspe/core/spectrum_math.py",
              "plotspe/core/gnuplot_backend.py"]

#: calls that put a message on the screen or the console, or raise one a
#: window or the console shows (and every help= of the parser)
_MESSAGE_CALLS = {"showMessage", "information", "warning", "critical",
                  "question", "about", "print", "_say", "_error",
                  "UsageError", "ValueError", "RuntimeError", "DecayError",
                  "MissingParameter", "NothingToEvaluate", "ConfigNotLoaded"}

#: (file, function) -> why an English literal may stay
_ENGLISH_ALLOWED = {
    ("plotspe/core/roi.py", "find_roi"):
        "parser detail of a damaged file, never shown on its own",
    ("plotspe/core/batch_eval.py", "load_spectrum"):
        "the note of an unreadable spectrum is a cell of the batch table "
        "(file content, English)",
    ("plotspe/core/batch_eval.py", "format_value"):
        "a programming error (unknown column kind), not a user message",
}

_WORDS = re.compile(r"[A-Za-z]{3,} [A-Za-z]{2,}|^[A-Z][a-z]{2,}")


def _literals(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mod, ast.Add)):
        return _literals(node.left) + _literals(node.right)
    if isinstance(node, ast.JoinedStr):
        return ["".join(v.value for v in node.values
                        if isinstance(v, ast.Constant))]
    if isinstance(node, ast.IfExp):
        return _literals(node.body) + _literals(node.orelse)
    return []


def test_no_english_message_literal_in_the_converted_files():
    """Every message of the converted files comes from the catalogue (tr or
    Msg) — no literal with words in a call that shows or raises one."""
    found = []
    for rel in _CONVERTED:
        tree, _docs, _o = _tree(rel)
        functions = [n for n in ast.walk(tree)
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        inside = {}
        for fn in functions:
            for sub in ast.walk(fn):
                inside[id(sub)] = fn.name       # innermost wins (walked later)
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call):
                continue
            name = (getattr(call.func, "attr", None)
                    or getattr(call.func, "id", None))
            args = [k.value for k in call.keywords if k.arg == "help"]
            if name in _MESSAGE_CALLS:
                args += list(call.args)
            where = (rel, inside.get(id(call), "<module>"))
            if where in _ENGLISH_ALLOWED:
                continue
            for arg in args:
                for text in _literals(arg):
                    if _WORDS.search(text):
                        found.append((rel, call.lineno, text[:60]))
    assert not found


def test_the_message_keys_are_complete_in_german():
    """Every message key (msg.*, cli.*) has its own German text, except
    those that are the same in both languages by nature."""
    same_by_nature = {        # an option or command name and the error
        "cli.config_error", "cli.evaluate_error", "cli.coefficients_error",
        "cli.efficiency_preset_error"}
    keys = [k for k in EN if k.startswith(("msg.", "cli."))]
    assert len(keys) > 300
    same = [k for k in keys if EN[k] == DE[k] and k not in same_by_nature
            and re.search(r"[a-z]{4,}", re.sub(r"%\w|\{\w+\}", "", EN[k]))]
    assert not same
