"""A folder among the arguments of a conversion (A022 Punkt 2/3).

For the conversion a folder stands for its ``.chn`` / ``.spe`` files — not
recursive, any letter case, sorted; since A048 every other mode takes a
folder as well (its spectra). Since A024 the two conversion modes are one, "Auto spe/chn convert"
(each file by its extension); the old names "Auto chn-to-spe" and "Auto
spe-to-chn" of a config run as it, so the tests below armed with them now
convert both ways (and the batch evaluation takes folders, too). All files live in ``tmp_path``
(config files hermetic, ``conftest.py``)."""
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chn_bytes as cb  # noqa: E402

import plotSPE as P  # noqa: E402
from plotspe.core import chn, filetypes  # noqa: E402
from plotspe.core.spe import parse_file  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]


def _bytes(path):
    with open(str(path), "rb") as f:
        return f.read()


@pytest.fixture
def folder(tmp_path):
    """"Daten ä" with b.CHN, a.chn, c.Spe, d.spe, notes.txt, a sub folder
    with its own .chn/.spe (must stay untouched) and a folder named x.chn."""
    data = tmp_path / "Daten ä"
    sub = data / "unter"
    sub.mkdir(parents=True)
    (data / "x.chn").mkdir()
    for name in ("b.CHN", "a.chn"):
        (data / name).write_bytes(cb.mini_chn_bytes())
    (sub / "tief.chn").write_bytes(cb.mini_chn_bytes())
    for name in ("d.spe", "c.Spe"):
        shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), str(data / name))
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), str(sub / "tief.spe"))
    (data / "notes.txt").write_text("nichts", encoding="utf-8")
    return data


def test_expand_folders_is_flat_sorted_and_case_blind(folder, tmp_path):
    other = str(tmp_path / "einzeln.chn")
    got = filetypes.expand_folders([other, str(folder), "z.json"], filetypes.CHN)
    assert got == [other, str(folder / "a.chn"), str(folder / "b.CHN"), "z.json"]
    assert filetypes.expand_folders([str(folder)], filetypes.SPE) == [
        str(folder / "c.Spe"), str(folder / "d.spe")]
    assert filetypes.expand_folders([str(tmp_path / "fehlt")], filetypes.CHN) == [
        str(tmp_path / "fehlt")]


def test_every_mode_resolves_folders(folder):
    """A048: every automation mode takes a folder (before only the
    conversion, the batch evaluation and the modes of A031)."""
    both = [str(folder / "a.chn"), str(folder / "b.CHN"),
            str(folder / "c.Spe"), str(folder / "d.spe")]
    for mode in ("Auto chn-to-spe", "Auto spe-to-chn", "Auto spe/chn convert",
                 "Auto peak evaluation", "Auto ROI evaluation", "Auto plot",
                 "Auto add", "Auto spe-to-csv", "Auto to HDTV"):
        assert P.automation_inputs([str(folder)], mode) == both, mode
    assert P.automation_inputs([str(folder)], "No automation") == []


def _armed(monkeypatch, mode, *args):
    P.save_config([], [dict(DEFAULTS, automation_var=mode)])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py"] + [str(a) for a in args])


@pytest.mark.parametrize("mode, runs", [
    ("Auto chn-to-spe", True), ("Auto spe/chn convert", True),
    ("Auto ROI evaluation", True), ("Auto plot", True), ("Auto add", True),
    ("Auto to HDTV", True), ("No automation", False)])
def test_a_folder_alone_starts_every_mode(folder, monkeypatch, mode, runs):
    _armed(monkeypatch, mode, folder)
    assert P.should_run_automation() is runs


def test_spectra_still_start_every_mode(folder, monkeypatch):
    _armed(monkeypatch, "Auto plot", folder, folder / "a.chn")
    assert P.should_run_automation() is True


def test_auto_chn_to_spe_converts_a_folder(folder, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, "Auto chn-to-spe", folder)
    assert P.should_run_automation() is True     # never the window here
    P.main()
    assert parse_file(str(folder / "a.spe"))[9] == [str(c) for c in range(1, 9)]
    assert os.path.isfile(str(folder / "b.spe"))
    # A024: the old name runs as the switch — the folder's .spe got a .chn
    assert os.path.isfile(str(folder / "c.chn"))
    assert os.path.isfile(str(folder / "d.chn"))
    # not recursive: the sub folder's .chn got no .spe of its own
    assert _bytes(folder / "unter" / "tief.spe") == _bytes(
        os.path.join(FIXTURES, "mini2.spe"))
    assert sorted(os.listdir(str(folder / "unter"))) == ["tief.chn", "tief.spe"]
    out = capsys.readouterr().out
    assert "Automation: Auto spe/chn convert" in out
    # A031: the other file inside the folder is named in the summary
    assert "Converted: 4   Skipped: 1   Errors: 0" in out
    assert "notes.txt: neither .spe nor .chn - left alone" in out


def test_an_empty_folder_says_so(tmp_path, monkeypatch, capsys):
    empty = tmp_path / "leer"
    empty.mkdir()
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, "Auto chn-to-spe", empty)
    assert P.should_run_automation() is True
    P.main()
    assert "Converted: 0   Skipped: 0   Errors: 0" in capsys.readouterr().out
    assert os.listdir(str(empty)) == []


def test_unchanged_reader_api():
    """The existing .spe twin search kept its behaviour (now shared)."""
    assert chn.existing_spe_twin(os.path.join(FIXTURES, "mini.chn")) == \
        os.path.join(FIXTURES, "mini.spe")


# =========================================================================== #
# "Auto spe-to-chn" (A022 Punkt 3)
# =========================================================================== #
def test_one_conversion_mode_is_listed_and_dispatched():
    """A024: the two conversion modes are one; the old names are no entry
    of the dropdown any more, but a config holding them runs the switch."""
    from plotspe import automation
    from plotspe.core import configfile
    from plotspe.gui_modern.state import AUTOMATION_MODES
    assert "Auto spe/chn convert" in AUTOMATION_MODES
    assert "Auto spe-to-chn" not in AUTOMATION_MODES
    assert "Auto chn-to-spe" not in AUTOMATION_MODES
    assert "Auto spe/chn convert" in automation._DISPATCH
    assert P.CONVERSION_MODE_KINDS == {"Auto spe/chn convert": filetypes.SPECTRUM}
    for old in ("Auto spe-to-chn", "Auto chn-to-spe"):
        assert configfile.automation_mode_of(old) == "Auto spe/chn convert"


def test_the_hint_says_what_the_conversion_does():
    from plotspe.gui_modern.state import automation_hint
    text = automation_hint("Auto spe-to-chn")     # an old name: the switch
    assert text == automation_hint("Auto spe/chn convert")
    assert '"Auto spe/chn convert"' in text and ".chn next to it" in text
    assert "each .chn a .spe" in text
    assert "folder" in text and "never overwritten" in text


def test_auto_spe_to_chn_converts_files_and_folders(folder, tmp_path,
                                                    monkeypatch, capsys):
    other = folder / "d.chn"                      # another measurement
    other.write_bytes(cb.chn_bytes([5] * 8, real_ticks=50, live_ticks=50))
    loose = tmp_path / "einzeln.SPE"
    shutil.copyfile(os.path.join(FIXTURES, "mini3.spe"), str(loose))
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, "Auto spe-to-chn", loose, folder)
    config_before = _bytes(P.CONFIG_FILE)
    assert P.should_run_automation() is True     # never the window here
    P.main()
    golden = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "golden", "auto", "spe2chn")
    assert _bytes(folder / "c.chn") == _bytes(os.path.join(golden, "mini2.chn"))
    assert _bytes(tmp_path / "einzeln.chn") == _bytes(os.path.join(golden, "mini3.chn"))
    assert _bytes(other) == cb.chn_bytes([5] * 8, real_ticks=50, live_ticks=50)
    assert sorted(os.listdir(str(folder / "unter"))) == ["tief.chn", "tief.spe"]
    assert _bytes(P.CONFIG_FILE) == config_before
    out = capsys.readouterr().out
    # A024: the old name runs as the switch — the folder's .chn files got
    # their .spe as well (d.chn under another name: d.spe is no copy of it)
    assert "Automation: Auto spe/chn convert" in out
    # A031: the other file inside the folder is named in the summary
    assert "Converted: 5   Skipped: 1   Errors: 1" in out
    assert "neither .spe nor .chn - left alone" in out
    assert "a.chn -> a.spe" in out and "b.CHN -> b.spe" in out
    assert "c.Spe -> c.chn (not stored in a .chn: 1 ROI, presets (Live Time))" in out
    assert ("d.spe: d.chn already exists and holds another measurement — "
            "not overwritten") in out


def test_auto_spe_to_chn_twice_skips(tmp_path, monkeypatch, capsys):
    data = tmp_path / "d"
    data.mkdir()
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), str(data / "m.spe"))
    monkeypatch.chdir(tmp_path)
    _armed(monkeypatch, "Auto spe-to-chn", data)
    assert P.should_run_automation() is True     # never the window here
    P.main()
    first = _bytes(data / "m.chn")
    P.main()
    assert _bytes(data / "m.chn") == first
    assert "m.spe: m.chn already exists (same measurement)" in capsys.readouterr().out


def test_golden_matrix_holds_spe_to_chn():
    from tools.regression import auto_goldens as ag
    (entry,) = [e for e in ag.ENTRIES if e["key"] == "spe2chn"]
    # A024: the goldens of both directions are made by the one switch
    assert entry["mode"] == "Auto spe/chn convert"
    assert entry["files"] == [ag.M2, ag.M3]
    (back,) = [e for e in ag.ENTRIES if e["key"] == "chn2spe"]
    assert back["mode"] == "Auto spe/chn convert"
    (mixed,) = [e for e in ag.ENTRIES if e["key"] == "convert_mixed"]
    assert mixed["files"] == [ag.M3, ag.CONV]
