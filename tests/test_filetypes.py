"""plotspe.core.filetypes — the one place that recognises input files (A002).

Extensions are compared without regard to letter case, for every supported
type, and the same answer is given for relative and absolute paths, with
spaces and umlauts, in ``C:/…`` and ``C:\\…`` spelling."""
import itertools
import pathlib
import re

import pytest

from plotspe.core import filetypes as ft


def _spellings(extension):
    """Every upper/lower spelling of *extension*, computed independently of
    the module under test (``.spe`` -> 8, ``.json`` -> 16)."""
    return ["".join(c) for c in itertools.product(
        *[(ch.lower(), ch.upper()) if ch.isalpha() else (ch,) for ch in extension])]


# relative, absolute, spaces, umlauts, both Windows spellings, a UNC share
STEMS = [
    "a",
    "Messung 1",
    "Bödenprobe ä",
    "unter ordner/Größe Zählrate",
    "/home/example/Meßdaten/Ra-226",
    "C:/Users/Jörg Müller/Eigene Dateien/Probe 7",
    r"C:\Users\Jörg Müller\Eigene Dateien\Probe 7",
    r"\\server\freigabe\Ordner mit Leerzeichen\x",
    "./rel/../x",
    "name.with.dots",
]


@pytest.mark.parametrize("extension", [".spe", ".sep", ".chn"])
def test_every_spelling_of_a_spectrum_extension_is_a_spectrum(extension):
    spellings = _spellings(extension)
    assert len(spellings) == 8
    for stem in STEMS:
        for ext in spellings:
            path = stem + ext
            assert ft.kind_of(path) == "spectrum", path
            assert ft.is_spectrum(path) and not ft.is_config(path), path


def test_every_spelling_of_json_is_a_config():
    spellings = _spellings(".json")
    assert len(spellings) == 16
    for stem in STEMS:
        for ext in spellings:
            path = stem + ext
            assert ft.kind_of(path) == "config", path
            assert ft.is_config(path) and not ft.is_spectrum(path), path


@pytest.mark.parametrize("name", [
    "x.Spe-hdtv.spc",          # an HDTV export made from x.Spe
    "Tc10x.Spe-hdtv.spc",
    "notes.spe.txt",
    "plotConfig.json.bak",
    "a.txt", "a.csv", "a.gp", "a.spc", "a.chn.txt", "a.chnx",
    "spe", "json", "Spe", "",
    "a.spe ",                  # trailing blank: not the extension
    "a.spe/",                  # a folder
    "a.spex", "a.jsonl",
])
def test_other_names_are_neither(name):
    assert ft.kind_of(name) is None
    assert not ft.is_spectrum(name)
    assert not ft.is_config(name)


def test_pathlike_is_accepted():
    assert ft.kind_of(pathlib.PurePosixPath("/a/b/C.SPE")) == "spectrum"
    assert ft.kind_of(pathlib.PureWindowsPath(r"C:\a b\Ä.Json")) == "config"


def test_split_inputs_keeps_the_order_within_each_kind():
    args = ["b.SPE", "x.json", "notes.txt", "a.spe", "--flag", "Y.Json",
            r"C:\Daten ä\c.Sep", "x.Spe-hdtv.spc"]
    spectra, configs, rest = ft.split_inputs(args)
    assert spectra == ["b.SPE", "a.spe", r"C:\Daten ä\c.Sep"]
    assert configs == ["x.json", "Y.Json"]
    assert rest == ["notes.txt", "--flag", "x.Spe-hdtv.spc"]
    assert ft.split_inputs([]) == ([], [], [])


def _patterns(filter_string):
    """(patterns of the first filter, the second filter) of a Qt filter."""
    first, second = filter_string.split(";;")
    return re.match(r"^[^()]+ \((.*)\)$", first).group(1).split(" "), second


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_dialog_filter_on_case_blind_platforms(platform):
    patterns, second = _patterns(ft.dialog_filter(platform))
    assert patterns == ["*.spe", "*.sep", "*.chn", "*.json"]
    assert second == "All files (*)"


def test_dialog_filter_on_linux_spells_out_every_case():
    patterns, second = _patterns(ft.dialog_filter("linux"))
    expected = {"*" + s for ext in (".spe", ".sep", ".chn", ".json")
                for s in _spellings(ext)}
    assert set(patterns) == expected
    assert len(patterns) == len(expected) == 8 + 8 + 8 + 16      # no duplicates
    for must in ("*.spe", "*.SPE", "*.Spe", "*.sPe", "*.SEP", "*.chn", "*.CHN",
                 "*.Chn", "*.Json", "*.JSON"):
        assert must in patterns
    assert second == "All files (*)"


@pytest.mark.parametrize("platform", ["win32", "darwin", "linux"])
def test_dialog_filter_for_one_kind(platform):
    spectra, second = _patterns(ft.dialog_filter(platform, kinds=("spectrum",)))
    assert "*.spe" in spectra and "*.sep" in spectra and "*.chn" in spectra
    assert not any(p.lower() == "*.json" for p in spectra)
    assert second == "All files (*)"
    configs, _ = _patterns(ft.dialog_filter(platform, kinds=("config",)))
    assert {p.lower() for p in configs} == {"*.json"}


def test_dialog_filter_defaults_to_the_running_platform(monkeypatch):
    monkeypatch.setattr(ft.sys, "platform", "linux")
    assert "*.SPE" in ft.dialog_filter()
    monkeypatch.setattr(ft.sys, "platform", "win32")
    assert "*.SPE" not in ft.dialog_filter()


def test_a_new_extension_is_one_line(monkeypatch):
    """Extending SPECTRUM_EXTENSIONS is all a new spectrum type needs
    (the recipe A003 follows for ``.chn``)."""
    monkeypatch.setattr(ft, "SPECTRUM_EXTENSIONS", (".spe", ".sep", ".chn"))
    assert ft.is_spectrum("Probe.CHN")
    assert ft.split_inputs(["a.Chn", "b.json"]) == (["a.Chn"], ["b.json"], [])
    assert "*.chn" in ft.dialog_filter("win32")
    assert "*.cHn" in ft.dialog_filter("linux")


def test_chn_is_a_spectrum_and_its_own_kind_for_dialogs():
    """A003: ``.chn`` is a spectrum (every route takes it); ``is_chn`` picks
    it out for the reader, ``kind_of`` never names the dialog-only kind."""
    for ext in _spellings(".chn"):
        assert ft.kind_of("a" + ext) == "spectrum"
        assert ft.is_chn("a" + ext) and ft.is_chn(pathlib.PureWindowsPath("C:/x y/a" + ext))
    for name in ("a.spe", "a.SEP", "a.json", "a.chn.spe", "a.chn ", "chn"):
        assert not ft.is_chn(name), name
    assert ft.dialog_filter("win32", kinds=(ft.CHN,)) ==         "ORTEC .chn spectra (*.chn);;All files (*)"
    patterns, _ = _patterns(ft.dialog_filter("linux", kinds=(ft.CHN,)))
    assert set(patterns) == {"*" + s for s in _spellings(".chn")}
