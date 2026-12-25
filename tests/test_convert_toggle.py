"""A024 Punkt 5: the conversion as ONE switch, "Auto spe/chn convert".

Every ``.spe`` becomes a ``.chn``, every ``.chn`` a ``.spe`` — each file
by its extension (any letter case), mixed arguments and folders allowed
(directly in the folder, not below). The rules of each direction are those
of A003/A022 (never overwrite, a summary per file). Other files are named
in the summary, the run goes on. A file written in the run is not
converted back. Configs with the old names "Auto chn-to-spe" / "Auto
spe-to-chn" load, run as the switch and are saved with the new name.

All files live in ``tmp_path`` (config files hermetic, ``conftest.py``)."""
import json
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chn_bytes as cb  # noqa: E402

import plotSPE as P  # noqa: E402
from plotspe.core import chn, configfile  # noqa: E402
from plotspe.core.spe import parse_file  # noqa: E402

TESTS = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(TESTS, "fixtures")
GOLDEN = os.path.join(TESTS, "golden", "auto")
DEFAULTS = P.EXTRA_CONFIG[0]
MODE = "Auto spe/chn convert"
OLD_NAMES = ("Auto chn-to-spe", "Auto spe-to-chn")


def _bytes(path):
    with open(str(path), "rb") as f:
        return f.read()


def _armed(monkeypatch, mode, *args):
    P.save_config([], [dict(DEFAULTS, automation_var=mode)])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py"] + [str(a) for a in args])


@pytest.fixture
def mixed(tmp_path):
    """A loose .SPE and .Chn, and a folder "Ordner ä" with a .chn, a .spe,
    a .txt and a sub folder (must stay untouched)."""
    loose_spe = tmp_path / "lose.SPE"
    shutil.copyfile(os.path.join(FIXTURES, "mini3.spe"), str(loose_spe))
    loose_chn = tmp_path / "lose2.Chn"
    loose_chn.write_bytes(cb.mini_chn_bytes())
    folder = tmp_path / "Ordner ä"
    sub = folder / "unter"
    sub.mkdir(parents=True)
    (folder / "f.chn").write_bytes(cb.mini_chn_bytes())
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), str(folder / "g.spe"))
    (folder / "notiz.txt").write_text("nichts", encoding="utf-8")
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), str(sub / "tief.spe"))
    return loose_spe, loose_chn, folder


# --------------------------------------------------------------------------- #
# the switch: each file by its extension
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("mode", (MODE,) + OLD_NAMES)
def test_mixed_run_converts_every_file_the_other_way(mixed, tmp_path,
                                                     monkeypatch, capsys, mode):
    loose_spe, loose_chn, folder = mixed
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, mode, loose_spe, loose_chn, folder,
           tmp_path / "liesmich.txt")
    config_before = _bytes(P.CONFIG_FILE)
    assert P.should_run_automation() is True
    P.main()
    # .spe -> .chn: byte for byte what the single direction made (goldens)
    assert _bytes(tmp_path / "lose.chn") == _bytes(
        os.path.join(GOLDEN, "spe2chn", "mini3.chn"))
    assert _bytes(folder / "g.chn") == _bytes(
        os.path.join(GOLDEN, "spe2chn", "mini2.chn"))
    # .chn -> .spe
    for spe in (tmp_path / "lose2.spe", folder / "f.spe"):
        assert parse_file(str(spe))[9] == [str(c) for c in range(1, 9)]
    # nothing below the folder, nothing else in it
    assert sorted(os.listdir(str(folder / "unter"))) == ["tief.spe"]
    assert sorted(os.listdir(str(folder))) == [
        "f.chn", "f.spe", "g.chn", "g.spe", "notiz.txt", "unter"]
    assert _bytes(P.CONFIG_FILE) == config_before      # a run saves nothing
    out = capsys.readouterr().out
    assert "Automation: %s" % MODE in out
    # A031: the other file INSIDE the folder is named
    # too, like the loose one
    assert "Converted: 4   Skipped: 2   Errors: 0" in out
    assert "notiz.txt: neither .spe nor .chn - left alone" in out
    # what a .chn cannot take is still said per file
    assert "lose.SPE -> lose.chn (not stored in a .chn:" in out
    # another file is named, the run went on
    assert "liesmich.txt: neither .spe nor .chn - left alone" in out


def test_direction_follows_the_extension_not_the_mode_name(tmp_path):
    """The old name of the OTHER direction converts as well: what decides
    is the file's extension (any letter case)."""
    a = tmp_path / "A.CHN"
    a.write_bytes(cb.mini_chn_bytes())
    b = tmp_path / "B.Spe"
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), str(b))
    report = chn.convert_files([str(a), str(b)])
    assert [os.path.basename(t) for _s, t, _n in report.written] == [
        "A.spe", "B.chn"]
    assert not report.skipped and not report.failed


def test_nothing_is_overwritten(tmp_path):
    a = tmp_path / "a.chn"
    a.write_bytes(cb.mini_chn_bytes())
    mine = tmp_path / "b.chn"
    mine.write_bytes(cb.chn_bytes([5] * 8, real_ticks=50, live_ticks=50))
    b = tmp_path / "b.spe"
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), str(b))
    first = chn.convert_files([str(a)])
    spe_made = _bytes(tmp_path / "a.spe")
    again = chn.convert_files([str(a), str(b)])
    assert len(first.written) == 1
    assert _bytes(tmp_path / "a.spe") == spe_made
    assert _bytes(mine) == cb.chn_bytes([5] * 8, real_ticks=50, live_ticks=50)
    assert again.skipped == [(str(a), "a.spe already exists (same measurement)")]
    assert again.failed and "not overwritten" in again.failed[0][1]


def test_a_file_written_in_the_run_is_not_converted_back(tmp_path):
    """x.spe is named before it exists (e.g. listed together with its
    .chn): the run writes it from x.chn and does not turn it back into a
    .chn — the reason says so."""
    x_chn = tmp_path / "x.chn"
    x_chn.write_bytes(cb.mini_chn_bytes())
    x_spe = tmp_path / "x.spe"
    report = chn.convert_files([str(x_chn), str(x_spe)])
    assert [t for _s, t, _n in report.written] == [str(x_spe)]
    assert report.skipped == [(str(x_spe),
                               "written in this run - not converted back")]
    assert _bytes(x_chn) == cb.mini_chn_bytes()


def test_an_empty_folder_says_so(tmp_path, monkeypatch, capsys):
    empty = tmp_path / "leer"
    empty.mkdir()
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, MODE, empty)
    assert P.should_run_automation() is True
    P.main()
    assert "Converted: 0   Skipped: 0   Errors: 0" in capsys.readouterr().out
    assert os.listdir(str(empty)) == []


# --------------------------------------------------------------------------- #
# old mode names
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("old", OLD_NAMES)
def test_old_names_load_and_are_saved_as_the_switch(old):
    from plotspe.gui_modern import config_bridge
    P.save_config([], [dict(DEFAULTS, automation_var=old)])
    _cfg1, cfg2 = P.load_config()
    assert cfg2[0]["automation_var"] == MODE
    state = config_bridge.load_state()
    assert state.get("automation_var") == MODE
    config_bridge.save_state(state)
    with open(P.CONFIG_FILE, encoding="utf-8") as f:
        assert json.load(f)["config2"][0]["automation_var"] == MODE


@pytest.mark.parametrize("old", OLD_NAMES)
def test_old_name_in_a_json_argument_runs_the_switch(old, tmp_path,
                                                     monkeypatch, capsys):
    template = tmp_path / "vorlage.json"
    template.write_text(json.dumps({"config1": [], "config2": [
        dict(DEFAULTS, automation_var=old)]}), encoding="utf-8")
    a = tmp_path / "a.chn"
    a.write_bytes(cb.mini_chn_bytes())
    b = tmp_path / "b.spe"
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), str(b))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", str(template), str(a),
                                      str(b)])
    assert P.should_run_automation() is True
    P.main()
    assert os.path.isfile(str(tmp_path / "a.spe"))
    assert os.path.isfile(str(tmp_path / "b.chn"))
    assert "Converted: 2   Skipped: 0   Errors: 0" in capsys.readouterr().out


def test_the_mapping_leaves_other_names_alone():
    assert configfile.automation_mode_of("Auto plot") == "Auto plot"
    assert configfile.automation_mode_of("No automation") == "No automation"
    assert configfile.automation_mode_of(None) is None
    for old in OLD_NAMES:
        assert configfile.automation_mode_of(old) == MODE


# --------------------------------------------------------------------------- #
# the window: one conversion mode in the list
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("old", OLD_NAMES)
def test_dialog_lists_one_conversion_and_preselects_it_for_an_old_name(qapp, old):
    from plotspe.gui_modern.state import GuiState
    from plotspe.gui_modern.widgets import AutomationDialog
    state = GuiState(rows=[], settings=dict(DEFAULTS, automation_var=old))
    dlg = AutomationDialog(state)
    names = [dlg.mode.itemText(i) for i in range(dlg.mode.count())]
    assert [n for n in names if "spe" in n and "chn" in n] == [MODE]
    assert dlg.mode.currentText() == MODE
    dlg._apply_and_accept()
    assert state.settings["automation_var"] == MODE
