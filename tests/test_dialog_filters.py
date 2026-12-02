"""Every file dialog shows every spelling of its extensions (A002).

User wish 8 covers "all supported file formats": besides spectra and
configurations also the calibration lists (``.cal``/``.txt``) and the
efficiency tables (``.csv``/``.txt``). Their filters come from
``filetypes.dialog_filter`` as well — on Windows/macOS the dialogs ignore case
(one pattern per extension, as before), on Linux every spelling is written
out so ``ENERGY.CAL`` or ``EFF.CSV`` are not hidden. None of them is an input
file: ``kind_of`` still names only spectra and configurations."""
import itertools
import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe.core import filetypes as ft
from plotspe.gui_modern.state import GuiState, SpectrumRow


def _spellings(extension):
    return ["".join(c) for c in itertools.product(
        *[(ch.lower(), ch.upper()) if ch.isalpha() else (ch,) for ch in extension])]


def _patterns(filter_string):
    first, second = filter_string.split(";;")
    caption, inner = re.match(r"^([^()]+) \((.*)\)$", first).groups()
    return caption, inner.split(" "), second


KINDS = [(ft.CALIBRATION_LIST, "Calibration lists", (".cal", ".txt")),
         (ft.TABLE, "CSV files", (".csv", ".txt"))]


@pytest.mark.parametrize("kind, caption, extensions", KINDS)
@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_case_blind_platforms_keep_the_filter_as_it_was(platform, kind, caption,
                                                        extensions):
    assert ft.dialog_filter(platform, kinds=(kind,)) == "%s (%s);;All files (*)" % (
        caption, " ".join("*" + e for e in extensions))


@pytest.mark.parametrize("kind, caption, extensions", KINDS)
def test_linux_lists_every_spelling(kind, caption, extensions):
    got_caption, patterns, second = _patterns(ft.dialog_filter("linux", kinds=(kind,)))
    expected = ["*" + s for e in extensions for s in _spellings(e)]
    assert got_caption == caption
    assert patterns == expected and len(set(patterns)) == len(patterns) == 16
    for must in ("*" + extensions[0].upper(), "*" + extensions[0].title(),
                 "*.TXT", "*.Txt"):
        assert must in patterns
    assert second == "All files (*)"


def test_a_shared_extension_is_listed_once_and_captions_read_well():
    caption, patterns, _ = _patterns(
        ft.dialog_filter("win32", kinds=(ft.CALIBRATION_LIST, ft.TABLE)))
    assert caption == "Calibration lists and csv files"
    assert patterns == ["*.cal", "*.txt", "*.csv"]
    assert _patterns(ft.dialog_filter("win32"))[0] == "Spectra and configurations"


@pytest.mark.parametrize("name", ["ENERGY.CAL", "eff.csv", "liste.TXT", "a.Cal"])
def test_calibration_lists_and_tables_are_no_input_files(name):
    assert ft.kind_of(name) is None
    assert ft.split_inputs([name]) == ([], [], [name])


# --------------------------------------------------------------------------- #
# the dialogs use them
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def seen(monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    filters = []

    def fake(parent, title, start, flt, *args, **kwargs):
        filters.append(flt)
        return "", ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(fake))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(fake))
    return filters


@pytest.mark.parametrize("platform", ["linux", "win32", "darwin"])
def test_calibration_and_efficiency_dialogs_show_every_spelling(qapp, seen, monkeypatch,
                                                                platform):
    from plotspe.gui_modern.calibration_ui import (
        EnergyCalibrationDialog, EfficiencyDialog)
    monkeypatch.setattr(ft.sys, "platform", platform)
    state = GuiState(rows=[SpectrumRow(file_path="a.spe")],
                     settings=dict(P.EXTRA_CONFIG[0]))
    state.set_energy_cal("a.spe", [0.0, 1.0])
    cal = EnergyCalibrationDialog(state)
    eff = EfficiencyDialog(state)
    try:
        cal._export_cal_list()
        cal._import_cal_list()
        eff._import_csv()
    finally:
        cal.deleteLater()
        eff.deleteLater()
    calibration = ft.dialog_filter(platform, kinds=(ft.CALIBRATION_LIST,))
    table = ft.dialog_filter(platform, kinds=(ft.TABLE,))
    assert seen == [calibration, calibration, table]
    if platform == "linux":
        assert "*.CAL" in seen[0] and "*.cAl" in seen[0] and "*.TXT" in seen[0]
        assert "*.CSV" in seen[2] and "*.Csv" in seen[2]
