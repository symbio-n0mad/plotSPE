"""A026 — the nuclide library can be extended, "possible nuclides" of a
peak via NucDB's find_gammas, own entries of the shared user database.

Core and config only (GUI: test_nuclide_library_gui_a026.py):

* the setting "nuclide library": default = the 20 of A025, an old config
  without the key gives the default, a stored library survives a restart
  (the config file), reset removes the key; the automation reads it;
* nuclides added to the library get their lines and their chain (or none);
* the search over db.nuclides(stable=False) (T½ >= 1 s, name/element);
* own entries of other tools appear, marked;
* find_gammas restricted to the library: K-40 at its line, single/double
  escape of the strongest Tl-208 line, special lines;
* an own line for a found peak: written, replaced at the same energy
  (±1 eV), removed; without an intensity it is not offered to the decay
  correction; a busy database says "try again".

Every write goes into an overlay in tmp_path (INTEGRATION 1.6) — never the
real shared user database. The numbers are those of the synthetic test
database (``tests/nucdb_synthetic.py``, invented values); the search over
all nuclides is checked against the real database too."""
import json
import os
import sys

import pytest

import nucdb
from plotspe.core import nuclides
from plotspe.gui_modern import config_bridge
from tests import nucdb_synthetic as syn


@pytest.fixture
def library():
    """Read-only tests: the session's database (its overlay is the empty
    temporary one of conftest.py); the library setting and the database
    path restored afterwards."""
    before = (nuclides.database_path(), nuclides.library_names())
    nuclides.set_library(None)
    yield
    nuclides.set_library(before[1])
    nuclides.set_database_path(before[0])


@pytest.fixture
def lib(tmp_path):
    """The automatic database with an EMPTY overlay of this test in
    tmp_path; database, overlay, library and caches restored afterwards."""
    before = (nuclides.database_path(), nuclides.OVERLAY,
              nuclides.library_names())
    overlay = tmp_path / "ov"
    nuclides.OVERLAY = str(overlay)
    nuclides.set_database_path(None)
    nuclides.reload()
    nuclides.set_library(None)
    yield overlay
    nuclides.OVERLAY = before[1]
    nuclides.set_database_path(before[0])
    nuclides.set_library(before[2])
    nuclides.reload()


def _other_tool(overlay):
    """Another program on the same (temporary) shared user database."""
    return nucdb.NucDB(nuclides.database().location, overlay=overlay)


# --------------------------------------------------------------- the setting
def test_default_library_is_the_20_of_a025():
    assert nuclides.DEFAULT_LIBRARY == nuclides.LIBRARY
    assert len(nuclides.DEFAULT_LIBRARY) == 20


def test_old_config_without_the_key_gives_the_default(_isolated_config):
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump({"config1": [], "config2": [{}]}, f)
    assert config_bridge.get_nuclide_library() == nuclides.DEFAULT_LIBRARY
    # a hand-edited, unusable value: the default too
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump({"nuclide_library": "Co-60"}, f)
    assert config_bridge.get_nuclide_library() == nuclides.DEFAULT_LIBRARY


def test_extended_library_survives_a_restart_and_reset_removes_it(
        _isolated_config):
    extended = list(nuclides.DEFAULT_LIBRARY) + ["Cs-134", "60Co", "Rn-222"]
    config_bridge.set_nuclide_library(extended)
    with open(_isolated_config, encoding="utf-8") as f:
        stored = json.load(f)["nuclide_library"]
    # canonical names, each once, in the given order
    assert stored == list(nuclides.DEFAULT_LIBRARY) + ["Cs-134", "Rn-222"]
    # "restart": what a new start reads from the file
    assert config_bridge.get_nuclide_library() == tuple(stored)
    config_bridge.set_nuclide_library(nuclides.DEFAULT_LIBRARY)
    with open(_isolated_config, encoding="utf-8") as f:
        assert "nuclide_library" not in json.load(f)
    assert config_bridge.get_nuclide_library() == nuclides.DEFAULT_LIBRARY


def test_normalize_library():
    assert nuclides.normalize_library(["60co", "Co-60", "cs137", 5, "??"]) \
        == ("Co-60", "Cs-137")
    assert nuclides.normalize_library([]) == nuclides.DEFAULT_LIBRARY
    assert nuclides.normalize_library(None) == nuclides.DEFAULT_LIBRARY
    assert nuclides.is_default_library(list(nuclides.LIBRARY))


def test_the_automation_reads_the_extended_library(library, monkeypatch):
    from plotspe import automation
    here = os.path.dirname(os.path.abspath(__file__))
    mini = os.path.join(here, "fixtures", "mini.spe")
    config_bridge.set_nuclide_library(list(nuclides.LIBRARY) + ["Cs-134"])
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", mini])
    automation._state_from_args()
    assert "Cs-134" in nuclides.library_names()
    assert "Cs-134" in nuclides.load_nuclides()


# ------------------------------------------------------- extending the library
def test_added_nuclides_get_lines_and_their_chain(library):
    assert "Cs-134" not in nuclides.load_nuclides()
    assert nuclides.set_library(list(nuclides.LIBRARY)
                                + ["Cs-134", "Rn-222", "Ra-224", "U-238"])
    library = nuclides.load_nuclides()
    assert len(library) == 24
    cs = library["Cs-134"]
    assert cs.chain is None and [l.energy_kev for l in cs.lines] == [605.0, 796.0]
    assert library["Rn-222"].chain == "Ra-226"      # db.chain
    assert library["Ra-224"].chain == "Th-232"
    assert library["U-238"].chain is None           # in no chain plotSPE knows
    assert library["Tl-208"].chain == "Th-232"      # the default ones as before
    # the automatic assignment of the decay correction works on the library
    assert nuclides.assign_line(604.8).unique.line.nuclide == "Cs-134"


def test_removed_nuclide_is_gone_everywhere(library):
    nuclides.set_library([n for n in nuclides.LIBRARY if n != "Cs-137"])
    assert "Cs-137" not in nuclides.load_nuclides()
    assert nuclides.assign_line(661.66).candidates == ()
    assert not [c for c in nuclides.peak_candidates(661.66)
                if c.nuclide == "Cs-137"]


def test_search_over_all_nuclides_with_half_life_of_a_second(library):
    entries = nuclides.available_nuclides()
    names = {e.name for e in entries}
    assert names == syn.radioactive(1.0)
    assert all(e.half_life_s >= 1.0 for e in entries)
    assert "Po-210" in names and "Po-212" not in names     # 0.3 µs
    assert "Co-59" not in names                           # stable
    assert [e.name for e in nuclides.search_nuclides("60Co")] == ["Co-60"]
    cobalt = [e.name for e in nuclides.search_nuclides("cobalt")]
    assert "Co-60" in cobalt and "Co-57" in cobalt
    assert all(n.startswith("Co-") for n in cobalt)
    assert [e.name for e in nuclides.search_nuclides("Co")] == cobalt
    assert "Cs-137" in [e.name for e in nuclides.search_nuclides("cs13")]
    assert nuclides.search_nuclides("") == list(entries)


def test_search_over_the_real_database(library):
    """Whatever database is installed: every radioactive nuclide of at
    least a second, as NucDB lists them."""
    nuclides.set_database_path(syn.real_database())
    db = nuclides.database()
    entries = nuclides.available_nuclides()
    expected = {n.name for n in db.nuclides(stable=False)
                if n.half_life_s is not None and n.half_life_s >= 1.0}
    assert {e.name for e in entries} == expected
    assert [e.name for e in entries] == sorted(
        (e.name for e in entries), key=nucdb.names.sort_key)
    if "Co-60" in expected:
        assert [e.name for e in nuclides.search_nuclides("60Co")] == ["Co-60"]


def test_own_entries_of_other_tools_appear_marked(lib):
    nuclides.available_nuclides()
    other = _other_tool(lib)
    other.user.add_nuclide("Ts-300", half_life="2 h")
    other.user.add_value("Co-60", "half_life_s", "1900.0(4) d")
    assert nuclides.reload_if_changed() is True
    entries = {e.name: e for e in nuclides.available_nuclides()}
    assert entries["Ts-300"].user and entries["Ts-300"].own_mark == "own entry"
    assert entries["Co-60"].half_life_user
    assert entries["Co-60"].own_mark == "own half-life"
    assert entries["Cs-137"].own_mark == ""
    co = nuclides.load_nuclides()["Co-60"]
    assert co.half_life_user and co.half_life_text == "5.2020(11) a"
    assert "own value" in nuclides.line_source_text(co.lines[0])
    # an own nuclide can go into the library like any other
    nuclides.set_library(list(nuclides.LIBRARY) + ["Ts-300"])
    assert nuclides.load_nuclides()["Ts-300"].user


# ---------------------------------------------------- possible nuclides
def test_k40_at_its_line(library):
    best = nuclides.peak_candidates(1460.8)[0]
    assert (best.kind, best.nuclide) == ("decay", "K-40")
    assert best.line_kev == pytest.approx(1461.0, abs=0.01)
    assert best.intensity_pct == pytest.approx(10.7, abs=0.05)
    assert "K-40 1461.00 keV" in best.text
    tip = nuclides.candidate_source_text(best)
    assert syn.SOURCE in tip and "NucDB" in tip


@pytest.mark.parametrize("energy, kind", [(2103.0, "single_escape"),
                                          (1592.0, "double_escape")])
def test_escape_peaks_of_the_2614_kev_line(library, energy, kind):
    found = [c for c in nuclides.peak_candidates(energy)
             if c.nuclide == "Tl-208" and c.kind == kind]
    assert len(found) == 1
    c = found[0]
    assert c.line_kev == pytest.approx(2614.0, abs=0.01)
    assert c.peak_kev == pytest.approx(energy, abs=0.05)
    assert nuclides.KIND_TEXT[kind] in c.text
    assert nuclides.KIND_TEXT[kind].capitalize() in \
        nuclides.candidate_source_text(c)


def test_special_lines_annihilation_and_lead_x_rays(library):
    ann = nuclides.peak_candidates(511.0)[0]
    assert ann.kind == "special" and ann.nuclide is None
    assert ann.label == "Annihilation"
    pb = [c for c in nuclides.peak_candidates(75.0) if c.kind == "special"]
    assert pb and "Pb Kα1" in pb[0].label and "X-ray" in pb[0].text
    assert syn.SOURCE in nuclides.candidate_source_text(pb[0])
    assert [c.kind for c in nuclides.peak_candidates(1022.0)][0] == "special"


@pytest.mark.parametrize("energy", [80.0, 122.0, 351.9, 609.3, 1086.0,
                                    1460.8, 2103.5])
def test_candidates_only_from_the_library(library, energy):
    """No exotic nuclides: NucDB knows thousands with lines everywhere."""
    library = set(nuclides.load_nuclides())
    found = nuclides.peak_candidates(energy, tolerance_kev=3.0)
    assert found
    assert {c.nuclide for c in found if c.nuclide} <= library


def test_an_added_nuclide_becomes_a_candidate(library):
    assert not [c for c in nuclides.peak_candidates(604.8)
                if c.nuclide == "Cs-134"]
    nuclides.set_library(list(nuclides.LIBRARY) + ["Cs-134"])
    assert nuclides.peak_candidates(604.8)[0].nuclide == "Cs-134"


def test_no_candidates_without_energy_or_database(library, tmp_path):
    assert nuclides.peak_candidates(None) == []
    nuclides.set_database_path(str(tmp_path / "nothing"))
    assert nuclides.peak_candidates(661.7) == []


# ---------------------------------------------------- own lines (writing)
def test_add_replace_and_remove_an_own_line(lib):
    db = nuclides.database()
    assert str(db.overlay_location) == str(lib)         # never the real one
    nuclides.add_own_line("Bi-214", 1700.25, 0.04, "1.5",
                          note=nuclides.own_line_note("/x/run 7.spe"))
    own = [g for g in db.gammas("Bi-214") if g.user]
    assert [(g.energy_kev, g.energy_kev_unc, g.intensity) for g in own] == [
        (1700.25, 0.04, pytest.approx(0.015))]
    raw = db.user.emissions("gamma", "Bi-214")
    assert raw[0]["note"] == "plotSPE, run 7.spe"
    # in the library (decay correction) and among the candidates, marked
    line = [l for l in nuclides.load_nuclides()["Bi-214"].lines if l.user]
    assert [l.energy_kev for l in line] == [1700.25]
    cand = nuclides.peak_candidates(1700.25)[0]
    assert cand.user and "own entry" in cand.text
    # the same energy within 1 eV replaces it
    nuclides.add_own_line("Bi-214", 1700.2505, 0.02, "", note="again")
    own = [g for g in db.gammas("Bi-214") if g.user]
    assert [(g.energy_kev, g.intensity) for g in own] == [(1700.2505, None)]
    # ... and an own line without intensity is not offered to the decay
    # correction, but listed as own line
    assert not [l for l in nuclides.load_nuclides()["Bi-214"].lines if l.user]
    assert [l.energy_kev for l in nuclides.own_lines("Bi-214")] == [1700.2505]
    assert nuclides.remove_own_line("Bi-214", 1700.2505) == 1
    assert not [g for g in db.gammas("Bi-214") if g.user]
    assert nuclides.own_lines("Bi-214") == []
    with pytest.raises(ValueError):                 # central lines stay
        nuclides.remove_own_line("Bi-214", 609.0)


def test_unusable_entries_raise_a_value_error_and_write_nothing(lib):
    with pytest.raises(ValueError):
        nuclides.add_own_line("Bi-214", -5.0)
    with pytest.raises(ValueError):
        nuclides.add_own_line("Bi-214", 1000.0, intensity="abc")
    with pytest.raises(ValueError):
        nuclides.set_own_half_life("Co-60", "five days")
    assert not nuclides.database().user.emissions("gamma")
    assert not os.path.exists(os.path.join(str(lib), "nuclides.json"))


def test_busy_user_database_says_try_again(lib, monkeypatch):
    user = nuclides.database().user

    def locked(*a, **k):
        raise nucdb.OverlayLockedError("locked")
    monkeypatch.setattr(user, "add_gamma", locked)
    with pytest.raises(nuclides.NuclideDataError) as err:
        nuclides.add_own_line("Bi-214", 1700.0)
    assert str(err.value) == nuclides.LOCKED_TEXT
    assert "try again" in nuclides.LOCKED_TEXT


def test_own_half_life_by_units_parse_quantity(lib):
    seconds, sigma = nuclides.parse_half_life("2,1e-6 1/s")   # a decay constant
    assert seconds == pytest.approx(0.693147 / 2.1e-6, rel=1e-5)
    nuclides.set_own_half_life("Co-60", "1925.3(3) d")
    co = nuclides.load_nuclides()["Co-60"]
    assert co.half_life_user and co.half_life_unit == "a"
    assert co.half_life_value == pytest.approx(1925.3 / 365.2422, rel=1e-9)
    values = nuclides.database().nuclide("Co-60").values("half_life_s")
    own = [v for v in values if v.user]
    assert len(own) == 1 and own[0].text == "1925.3(3) d"
