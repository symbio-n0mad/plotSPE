"""A042 Punkt 6: Aufräumpunkte nach A041.

* (a) ``PLOTSPE_LANG`` aus der Shell erreicht keinen Test (conftest): mit
  ``PLOTSPE_LANG=de`` bleiben die CLI-/Automatik-Tests grün.
* (b) Die Kommandozeile nimmt keine abgekürzten Optionen an (``--la de``
  lief englisch, weil die Sprachwahl nur ``--lang`` liest).
* (c) Die letzten englischen Konsolentexte des Kerns sind übersetzt —
  Englisch byte-gleich wie vorher: Kalibrier-Warnung bei Add/Subtract,
  Kalibrier-Gradfehler, Zusammenfassung des Umwandelns, ``.chn``-Hinweise;
  „Auto plot: … geschrieben“ in deutscher Wortstellung.
"""

import io
import os
import shutil
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout

import pytest

from plotspe import cli, i18n
from plotspe.core import chn, energy_cal, spectrum_math
from plotspe.i18n import shown
from tests import chn_bytes as cb

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINI_SPE = os.path.join(REPO, "tests", "fixtures", "mini.spe")
EN, DE = i18n.CATALOGS["en"], i18n.CATALOGS["de"]


@pytest.fixture(autouse=True)
def _english_again():
    i18n.set_language("en")
    yield
    i18n.set_language("en")


# --------------------------------------------------------------------------- #
# (a) the shell's language does not reach a test
# --------------------------------------------------------------------------- #
def test_no_test_sees_the_shell_language():
    assert i18n.ENV_VAR not in os.environ


def test_a_german_shell_leaves_the_tests_green():
    """The run that was red after A041: ``PLOTSPE_LANG=de`` in the shell.
    The child pytest runs the check above and a CLI test that compares
    English texts."""
    env = dict(os.environ, PLOTSPE_LANG="de", QT_QPA_PLATFORM="offscreen")
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "tests/test_a042_aufraeumen.py::test_no_test_sees_the_shell_language",
         "tests/test_cli_a038.py::"
         "test_no_command_and_wrong_options_are_usage_errors"],
        cwd=REPO, env=env, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stdout[-2000:]
    assert "2 passed" in run.stdout


# --------------------------------------------------------------------------- #
# (b) no abbreviated options
# --------------------------------------------------------------------------- #
def _cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


@pytest.mark.parametrize("args", [
    ("--la", "de", "add", "a.spe", "b.spe"),
    ("add", "--conf", "x.json", "a.spe", "b.spe"),
    ("rebin", "--fac", "2", "a.spe"),
])
def test_an_abbreviated_option_is_refused(args):
    """The parser itself refuses it (before, ``--la`` was read as
    ``--lang`` by argparse, but not by the language choice)."""
    full = [a.replace("--la", "--lang").replace("--conf", "--config")
            .replace("--fac", "--factor") for a in args]
    cli.build_parser().parse_args(full)          # the full name is fine
    err = io.StringIO()
    with redirect_stderr(err), pytest.raises(SystemExit) as caught:
        cli.build_parser().parse_args(list(args))
    assert caught.value.code == 2
    assert "unrecognized arguments" in err.getvalue() or \
        "invalid choice" in err.getvalue()


def test_an_abbreviated_option_is_a_usage_error_of_the_command_line():
    code, _out, err = _cli("--la", "de", "add", "a.spe", "b.spe")
    assert code == cli.EXIT_USAGE
    assert "usage: plotspe" in err


def test_the_full_option_still_chooses_the_language():
    code, _out, err = _cli("--lang", "de", "add", "--nosuch", "a.spe")
    assert code == cli.EXIT_USAGE
    assert DE["cli.argparse.usage"].strip() in err
    assert "usage:" not in err


# --------------------------------------------------------------------------- #
# (c) the console texts of the core in German, English as before
# --------------------------------------------------------------------------- #
def _calibration_warning(operation):
    spectra = [[None] * 9 + [[0] * 1024]] * 2
    return spectrum_math.calibration_warning(
        ["/x/a.spe", "/x/b.spe"], spectra, operation,
        koeffs=[(0.0, 1.0, 0.0), (5.0, 1.0, 0.0)])


def test_the_calibration_warning_is_english_as_before_and_german_shown():
    text = _calibration_warning("add")
    assert text == (
        "WARNING: the spectra have different energy calibrations (a.spe: 0 1 0; "
        "b.spe: 5 1 0). Channelwise add combines counts that lie at different "
        "energies. The result is computed channel by channel as before; to "
        "match the energies use the energy-aligned variant (menu Export > "
        "\"Add (energy-aligned)\" in the window).")
    assert "Channelwise subtract" in _calibration_warning("subtract")
    assert "\"Subtract (energy-aligned)\"" in _calibration_warning("subtract")
    i18n.set_language("de")
    german = shown(_calibration_warning("subtract"))
    assert german.startswith("WARNUNG: Die Spektren haben verschiedene "
                             "Energiekalibrierungen (a.spe: 0 1 0; b.spe: 5 1 0)")
    assert "Kanalweises Subtrahieren" in german
    assert "„Subtrahieren (energie-ausgerichtet)“" in german
    assert "WARNING" not in german and "subtract" not in german


def test_the_degree_error_is_english_as_before_and_german_shown():
    with pytest.raises(ValueError) as caught:
        energy_cal.override_koeff([1, 2, 3, 4])
    assert str(caught.value) == ("a calibration of degree 3 cannot be applied "
                                 "- at most quadratic (k0 k1 k2)")
    assert shown(caught.value, "de") == (
        "eine Kalibrierung vom Grad 3 kann nicht angewandt werden - höchstens "
        "quadratisch (k0 k1 k2)")


def _write(folder, name, data):
    path = os.path.join(str(folder), name)
    with open(path, "wb") as f:
        f.write(data)
    return path


def test_the_chn_notes_are_english_as_before_and_german_shown(tmp_path):
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())
    _path, created = chn.spe_for_export(src)
    _path, used = chn.spe_for_export(src)
    assert (created, used) == ("Created a.spe", "Used existing a.spe")
    assert shown(created, "de") == "a.spe angelegt"
    assert shown(used, "de") == "Vorhandene a.spe verwendet"


def test_the_conversion_summary_in_both_languages(tmp_path):
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())
    other = _write(tmp_path, "x.txt", b"")
    shutil.copyfile(MINI_SPE, os.path.join(str(tmp_path), "m.spe"))
    report = chn.convert_files([src, other, src])
    english = report.summary()
    assert english == (
        "Converted: 1   Skipped: 2   Errors: 0\n\n"
        "Written:\n  a.chn -> a.spe\n\n"
        "Skipped:\n  x.txt: neither .spe nor .chn - left alone\n"
        "  a.chn: a.spe already exists (same measurement)")
    assert report.summary("en") == english
    german = report.summary("de")
    assert german == (
        "Umgewandelt: 1   Übersprungen: 2   Fehler: 0\n\n"
        "Geschrieben:\n  a.chn -> a.spe\n\n"
        "Übersprungen:\n  x.txt: weder .spe noch .chn - nicht angefasst\n"
        "  a.chn: a.spe gibt es schon (gleiche Messung)")


def test_the_automation_prints_the_summary_in_its_language(tmp_path,
                                                           monkeypatch):
    from plotspe import automation
    src = _write(tmp_path, "a.chn", cb.mini_chn_bytes())
    said = []
    monkeypatch.setattr(automation._P, "_say", lambda *a: said.append(a))
    i18n.set_language("de")
    automation._run_convert(type("S", (), {
        "enabled_filenames": lambda self: [src]})(), args=[])
    assert said and said[0][0].startswith("Umgewandelt: 1   Übersprungen: 0")


def test_auto_plot_wrote_reads_german():
    assert DE["msg.console.plot_wrote"] % "Output.png" == \
        "Auto plot: Output.png geschrieben"
    assert EN["msg.console.plot_wrote"] % "Output.png" == \
        "Auto plot: wrote Output.png"
