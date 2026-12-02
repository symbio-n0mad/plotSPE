"""Baut das plotSPE-Handbuch (HTML) mit Sphinx.

    python docs/handbuch/bauen.py              # nach docs/handbuch/_build/html
    python docs/handbuch/bauen.py --neu        # alles neu (ohne Zwischenstände)
    python docs/handbuch/bauen.py --ziel DIR   # anderer Ausgabeordner

Immer mit -W (jede Warnung ist ein Fehler) und --keep-going (alle Warnungen
auf einmal sehen). Braucht die Pakete aus requirements-docs.txt im selben
Python, mit dem dieses Skript läuft. Rückgabe: der Exit-Code von Sphinx.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

QUELLE = Path(__file__).resolve().parent
ZIEL = QUELLE / "_build" / "html"


def befehl(ziel: Path, neu: bool = False) -> list[str]:
    """Die Kommandozeile für sphinx-build (Quelle = dieser Ordner)."""
    cmd = [sys.executable, "-m", "sphinx", "-W", "--keep-going", "-b", "html"]
    if neu:
        cmd.append("-E")
    return cmd + [str(QUELLE), str(ziel)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="plotSPE-Handbuch bauen")
    parser.add_argument("--ziel", type=Path, default=ZIEL,
                        help="Ausgabeordner (Vorgabe: docs/handbuch/_build/html)")
    parser.add_argument("--neu", action="store_true",
                        help="alles neu lesen und schreiben")
    args = parser.parse_args(argv)
    code = subprocess.call(befehl(args.ziel, args.neu))
    if code == 0:
        print("Handbuch: %s" % (args.ziel / "index.html"))
    return code


if __name__ == "__main__":
    sys.exit(main())
