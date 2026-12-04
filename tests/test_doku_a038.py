"""A038: das Handbuch-Kapitel ``kommandozeile.md`` stimmt mit dem Code
überein — nach der Methode von A035/A036.

* Jede Stelle ``Datei.py:Funktion`` des Kapitels gibt es im Code (ast, ohne
  Import).
* Die Befehlstabelle ist ``cli.COMMANDS``: jede Zeile (Befehl mit Schaltern,
  Modus) und nichts sonst; die Optionen jeder Zeile sind genau die des
  Unterbefehls im Parser (ohne die gemeinsamen und die Varianten-Schalter).
* Die Tabelle der gemeinsamen Optionen nennt genau die gemeinsamen und die
  des Hauptbefehls; die Tabelle der Exit-Codes genau ``cli.EXIT_CODES``.
* Jedes Beispiel (``% beispiel: <id>``) wird hier mit dem Code nachgerechnet
  bzw. ausgeführt; Text und Test kennen dieselben Beispiele.
* Das Kapitel baut mit ``sphinx-build -W`` offline (übersprungen ohne
  Sphinx).
"""

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from plotspe import automation, cli

ROOT = Path(__file__).resolve().parents[1]
HANDBUCH = ROOT / "docs" / "handbuch"
KAPITEL = "kommandozeile.md"


def _lade_a035():
    spec = importlib.util.spec_from_file_location(
        "_doku_a035_hilfen_a038", Path(__file__).with_name("test_doku_a035.py"))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


A035 = _lade_a035()
REF, MARKER, BLOCKENDE, _definiert = (A035.REF, A035.MARKER, A035.BLOCKENDE,
                                      A035._definiert)


def _text():
    return (HANDBUCH / KAPITEL).read_text(encoding="utf-8")


def _abschnitt(kopf):
    text = _text()
    start = text.index(kopf)
    rest = text[start + len(kopf):]
    m = re.search(r"^#+ ", rest, re.M)          # bis zur nächsten Überschrift
    return rest[:m.start()] if m else rest


def _zeilen(abschnitt):
    """Die Tabellenzeilen als Zellenlisten (ohne Kopf und Trenner)."""
    out = []
    for zeile in abschnitt.splitlines():
        if zeile.startswith("|") and not zeile.startswith("|---"):
            out.append([t.strip() for t in zeile.strip().strip("|").split("|")])
    return out[1:]


def _code(zelle):
    return re.findall(r"`([^`]+)`", zelle)


def _optionen(zelle):
    return {c for c in _code(zelle) if c.startswith("--")}


# --------------------------------------------------------------------------- #
# Kapitel und Verweise
# --------------------------------------------------------------------------- #
def test_kapitel_im_inhaltsverzeichnis():
    index = (HANDBUCH / "index.md").read_text(encoding="utf-8")
    assert "\n" + KAPITEL[:-3] + "\n" in index


def test_genannte_funktionen_existieren():
    verweise = set(REF.findall(_text()))
    assert len(verweise) >= 8
    fehlt = sorted("%s:%s" % v for v in verweise if not _definiert(*v))
    assert not fehlt, "im Handbuch genannt, im Code nicht definiert: %s" % fehlt


# --------------------------------------------------------------------------- #
# Tabellen gegen den Code
# --------------------------------------------------------------------------- #
def _befehlstabelle():
    return [(_code(z[0])[0], _code(z[1])[0], z[2])
            for z in _zeilen(_abschnitt("## Befehle und Automatik-Modi"))]


#: die Optionen, die jeder Unterbefehl hat (eigene Tabelle) und die
#: Schalter, die die Varianten wählen (in der Spalte Befehl)
GEMEINSAM = {"--config", "--set", "--help"}
SCHALTER = {"--energy-aligned", "--keep-negatives"}


def _unterparser(befehl):
    parser = cli.build_parser()
    for teil in befehl.split():
        aktion = next(a for a in parser._actions
                      if isinstance(a, __import__("argparse")._SubParsersAction))
        parser = aktion.choices[teil]
    return parser


def _parser_optionen(parser):
    return {s for a in parser._actions for s in a.option_strings
            if s.startswith("--")}


def test_befehlstabelle_ist_commands():
    tabelle = _befehlstabelle()
    im_text = [(b, m) for b, m, _o in tabelle]
    im_code = [(("%s %s" % (c, f)).strip(), m) for c, f, m in cli.COMMANDS]
    assert sorted(im_text) == sorted(im_code), sorted(set(im_text) ^ set(im_code))
    assert len(im_text) == len(set(im_text))
    assert {m for _b, m in im_text} == set(automation._DISPATCH)


def test_optionen_je_befehl_wie_im_parser():
    for befehl, _modus, optionen in _befehlstabelle():
        name = " ".join(t for t in befehl.split() if not t.startswith("--"))
        erwartet = _parser_optionen(_unterparser(name)) - GEMEINSAM - SCHALTER
        # --config darf als Erklärung vorkommen ("außer --config bringt …")
        assert _optionen(optionen) - GEMEINSAM == erwartet, befehl
        # die Schalter der Zeile gibt es im Parser
        assert set(befehl.split()[len(name.split()):]) <= _parser_optionen(
            _unterparser(name)), befehl


def test_gemeinsame_optionen():
    zeilen = _zeilen(_abschnitt("### Für alle Befehle"))
    im_text = {_code(z[0])[0] for z in zeilen}
    haupt = _parser_optionen(cli.build_parser())
    for befehl in {c for c, _f, _m in cli.COMMANDS}:
        assert GEMEINSAM <= _parser_optionen(_unterparser(befehl)), befehl
    assert im_text == GEMEINSAM | haupt


def test_exit_codes():
    zeilen = _zeilen(_abschnitt("## Exit-Codes"))
    assert sorted(int(_code(z[0])[0]) for z in zeilen) == sorted(cli.EXIT_CODES)
    assert (cli.EXIT_OK, cli.EXIT_ERROR, cli.EXIT_USAGE, cli.EXIT_NOTHING) == (
        0, 1, 2, 3)


# --------------------------------------------------------------------------- #
# Beispiele
# --------------------------------------------------------------------------- #
BEISPIELE = {}


def beispiel(fn):
    BEISPIELE[fn.__name__[2:].replace("_", "-")] = fn
    return fn


@beispiel
def b_kz_befehle(tmp_path, monkeypatch, capsys):
    zeilen = len(_befehlstabelle())
    assert zeilen == len(automation._DISPATCH) and not cli.NOT_A_COMMAND
    return ["%d Zeilen" % zeilen, "%d Modi" % len(automation._DISPATCH)]


def _lauf(tmp_path, capsys, *argv):
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    hier = os.path.abspath(str(tmp_path))
    zeilen = (captured.out + captured.err).replace(hier, "…").splitlines()
    return code, zeilen


@beispiel
def b_kz_addieren(tmp_path, monkeypatch, capsys):
    for name in ("mini.spe", "mini3.spe"):
        shutil.copyfile(str(ROOT / "tests" / "fixtures" / name),
                        str(tmp_path / name))
    monkeypatch.chdir(tmp_path)
    erwartet = []
    for _ in range(2):
        argv = ["add", "mini.spe", "mini3.spe", "-o", "summe"]
        code, zeilen = _lauf(tmp_path, capsys, *argv)
        assert code == 0
        erwartet += ["$ plotspe " + " ".join(argv)] + zeilen
    assert sorted(os.listdir(str(tmp_path)))[-2:] == ["summe.spe", "summex.spe"]
    return erwartet + ["Exit-Code jeweils 0"]


@beispiel
def b_kz_fehler(tmp_path, monkeypatch, capsys):
    shutil.copyfile(str(ROOT / "tests" / "fixtures" / "mini.spe"),
                    str(tmp_path / "mini.spe"))
    monkeypatch.chdir(tmp_path)
    code, zeilen = _lauf(tmp_path, capsys, "rebin", "mini.spe")
    assert code == cli.EXIT_USAGE == 2
    assert os.listdir(str(tmp_path)) == ["mini.spe"]
    return ["$ plotspe rebin mini.spe"] + zeilen + ["Exit-Code 2"]


@beispiel
def b_kz_vorgabe(tmp_path, monkeypatch, capsys):
    shutil.copyfile(str(ROOT / "tests" / "fixtures" / "mini.spe"),
                    str(tmp_path / "mini.spe"))
    monkeypatch.chdir(tmp_path)
    argv = ["export", "csv", "mini.spe", "--efficiency-preset", "foo"]
    code, zeilen = _lauf(tmp_path, capsys, *argv)
    assert code == cli.EXIT_USAGE == 2
    assert os.listdir(str(tmp_path)) == ["mini.spe"]
    assert "--efficiency-preset daniele" in " ".join(_bloecke()["kz-vorgabe"].split())
    return ["$ plotspe " + " ".join(argv)] + zeilen + ["Exit-Code 2"]


def _bloecke():
    text = _text()
    bloecke = {}
    for m in MARKER.finditer(text):
        rest = text[m.end():]
        ende = BLOCKENDE.search(rest)
        bloecke[m.group(1)] = rest[:ende.start()] if ende else rest
    return bloecke


def test_text_und_test_kennen_dieselben_beispiele():
    assert set(_bloecke()) == set(BEISPIELE)


@pytest.mark.parametrize("bid", sorted(BEISPIELE))
def test_beispiel_stimmt_mit_code(bid, tmp_path, monkeypatch, capsys):
    block = " ".join(_bloecke()[bid].split())
    for erwartet in BEISPIELE[bid](tmp_path, monkeypatch, capsys):
        erwartet = " ".join(erwartet.split())
        assert erwartet in block, "%s: %r steht nicht im Beispiel" % (bid,
                                                                     erwartet)


# --------------------------------------------------------------------------- #
# Bau: -W, offline
# --------------------------------------------------------------------------- #
@pytest.mark.skipif(not A035._sphinx_da(), reason="Sphinx/myst/mathjax-offline "
                    "fehlen (requirements-docs.txt)")
def test_bau_ohne_warnungen_und_offline(tmp_path):
    ziel = tmp_path / "html"
    lauf = subprocess.run(
        [sys.executable, str(HANDBUCH / "bauen.py"), "--neu", "--ziel", str(ziel)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=600)
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert "WARNING" not in lauf.stderr.upper().replace("WARNINGS", ""), lauf.stderr
    html = (ziel / "kommandozeile.html").read_text(encoding="utf-8")
    extern = re.compile(r"^(?:[a-z][a-z0-9+.-]*:)?//", re.I)
    quellen = (re.findall(r"<(?:script|img|iframe|source)\b[^>]*\ssrc=\"([^\"]*)\"",
                          html)
               + re.findall(r"<link\b[^>]*\shref=\"([^\"]*)\"", html))
    for url in quellen:
        assert not extern.match(url), url
    assert "Befehle und Automatik-Modi" in html and "Exit-Codes" in html
