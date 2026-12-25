"""A025: the nuclide library comes from NucDB (package ``nucdb``).

* against the synthetic test database (``tests/nucdb_synthetic.py``,
  invented values, not evaluated nuclear data — ``conftest.py`` makes it
  the database found automatically): all 20 library nuclides load with
  exactly the lines and half-lives of the database by the selection rule
  (gammas only, >= 0.5 %, percent); the source and its citation come from
  the database;
* against the real database of the machine (a user's local one or the
  snapshot of the ``nucdb`` package — whichever): only what holds for
  every database — the library is what the NucDB API gives, the selection
  rule, the chains with their threshold;
* errors (no database, too new schema, damaged file, missing nuclide)
  never stop plotSPE: empty library + a sentence;
* the database of the setting "Nuclide database" is the one used;
* entries other tools write into the shared user database appear after
  ``reload_if_changed`` — written here only into a temporary overlay.

(The former comparison with plotSPE's own nuclide file of A024 — 113 of
117 lines identical — went with that file: its values were evaluated
data that must not be passed on, and the synthetic database checks the
same reading rule without them.)

Every database here is opened with an overlay in ``tmp_path`` (or the
session's temporary one from ``conftest.py``), never the real one."""
import json
import os

import pytest

import nucdb
from plotspe.core import decay, nuclides
from tests import nucdb_synthetic as syn


@pytest.fixture
def library_state():
    """Restore the configured database and the caches after a test."""
    before = nuclides.database_path()
    overlay = nuclides.OVERLAY
    yield
    nuclides.OVERLAY = overlay
    nuclides.set_database_path(before)
    nuclides.reload()


@pytest.fixture
def real_library(library_state):
    """The library read from the real database of this machine (whichever
    it is) and that database opened directly with the NucDB API."""
    path = syn.real_database()
    nuclides.set_database_path(path)
    return nuclides.load_nuclides(), nucdb.NucDB(path, overlay=nuclides.OVERLAY)


def _seconds(value, unit, sigma=None):
    return decay.half_life_seconds(value, unit, sigma)


def _cs137_main(lib):
    """The Cs-137 main line of a library."""
    return max(lib["Cs-137"].lines, key=lambda l: l.intensity_pct)


# ------------------------------------------- the synthetic database
def test_the_tests_run_on_the_synthetic_database():
    info = nuclides.database_info()
    assert info["location"] == syn.PATH and info["data_version"] == syn.DATA_VERSION
    assert str(nucdb.NucDB(overlay=False).location) == syn.PATH


def test_all_20_nuclides_and_their_lines_load():
    lib = nuclides.load_nuclides()
    assert sorted(lib) == sorted(nuclides.LIBRARY)
    assert len(lib) == 20
    assert sum(len(n.lines) for n in lib.values()) == sum(
        len(syn.library_lines(name)) for name in nuclides.LIBRARY)
    assert nuclides.library_error() is None and nuclides.library_notes() == ()


def test_lines_and_half_lives_are_those_of_the_database():
    """Line by line and half-life by half-life the numbers of the database
    (the synthetic one), no line lost, none added."""
    lib = nuclides.load_nuclides()
    for name in nuclides.LIBRARY:
        n = lib[name]
        assert [(l.energy_kev, l.intensity_pct) for l in n.lines] == [
            (e, pytest.approx(i)) for e, i in syn.library_lines(name)], name
        assert _seconds(n.half_life_value, n.half_life_unit)[0] == pytest.approx(
            syn.half_life_s(name), rel=1e-12), name
        assert n.source == syn.SOURCE and n.citation is None
        assert {l.source for l in n.lines} == {syn.SOURCE}
    bi = lib["Bi-212"]       # 61 min: shown in hours
    assert (bi.half_life_unit, bi.half_life_text) == ("h", "1.0167(17) h")


def test_selection_rule_gammas_only_at_least_half_a_percent():
    """NucDB holds X-rays (the synthetic Cd-109's K X-rays are far stronger
    than its gamma line) and weak gammas; the library has neither, and gives
    the intensities in percent."""
    db = nuclides.database()
    cd = nuclides.load_nuclides()["Cd-109"]
    xrays = [g for g in db.gammas("Cd-109") if g.fields.get("radiation") != "G"]
    assert xrays and max(g.intensity for g in xrays) > 0.5
    assert [l.energy_kev for l in cd.lines] == [88.0]
    assert cd.lines[0].intensity_pct == pytest.approx(3.5)
    weak = [g for g in db.gammas("Eu-152", radiation="G")
            if g.intensity is not None and g.intensity < nuclides.MIN_INTENSITY]
    assert [g.energy_kev for g in weak] == [1005.0]
    eu = nuclides.load_nuclides()["Eu-152"]
    assert min(l.intensity_pct for l in eu.lines) >= 0.5
    # 0.5 % lines stay in (the rule is ">= 0.5 %": the 1212-keV line)
    assert 1212.0 in [l.energy_kev for l in eu.lines]
    assert nuclides.MIN_INTENSITY == 0.005


def test_year_is_the_nucdb_year():
    """The year has one definition (nucdb.units, 365.2422 d)."""
    assert decay.UNIT_SECONDS["a"] == nucdb.units.YEAR_S == 365.2422 * 86400
    assert decay.half_life_seconds(30.0, "a")[0] == pytest.approx(
        30.0 * 365.2422 * 86400, rel=1e-15)


def test_chain_membership_matches_nucdb_chains():
    """CHAIN (plotSPE's decision) is what NucDB's chains say, ending the
    chains at practically stable nuclides as every tool does (1.2)."""
    db = nuclides.database()
    for root in set(nuclides.CHAIN.values()):
        chain = db.chain(root, stable_above_s=nucdb.PRACTICALLY_STABLE_S,
                         min_branching=nuclides.CHAIN_MIN_BRANCHING,
                         include_unknown=False)
        members = {n for n, r in nuclides.CHAIN.items() if r == root}
        assert members <= set(chain.nuclides), root
    lib = nuclides.load_nuclides()
    assert lib["Tl-208"].chain == "Th-232" and lib["Cs-137"].chain is None


def test_added_nuclides_get_their_own_series(library_state):
    """The chain of a nuclide added to the library follows only real
    branches (threshold CHAIN_MIN_BRANCHING): in the synthetic database the
    Ra-226 chain without a threshold also reaches Po-212 of the thorium
    series through a tiny branch (3e-11)."""
    db = nuclides.database()
    loose = db.chain("Ra-226", stable_above_s=nucdb.PRACTICALLY_STABLE_S,
                     min_branching=0, include_unknown=False)
    assert "Po-212" in loose.nuclides
    before = nuclides.library_names()
    added = ["Po-212", "Rn-222", "Ra-224", "Po-214"]
    try:
        nuclides.set_library(list(nuclides.LIBRARY) + added)
        lib = nuclides.load_nuclides()
        assert {n: lib[n].chain for n in added} == {
            "Po-212": "Th-232", "Rn-222": "Ra-226",
            "Ra-224": "Th-232", "Po-214": "Ra-226"}
    finally:
        nuclides.set_library(before)


def test_sources_and_display_texts():
    lib = nuclides.load_nuclides()
    cs = lib["Cs-137"]
    assert cs.half_life_text == "30.00(10) a"
    assert cs.lines[0].source == syn.SOURCE and not cs.lines[0].user
    text = nuclides.line_source_text(cs.lines[0])
    assert text == "Cs-137 662.000 keV: %s; T½ 30.00(10) a (%s); NucDB %s" % (
        syn.SOURCE, syn.SOURCE, syn.DATA_VERSION)
    info = nuclides.database_info()
    assert info["location"] and info["data_version"] and info["error"] is None
    assert info["schema_version"].split(".")[0] == "1"
    # INTEGRATION 1.4 (NucDB 1.7): the shipped data's sources; no blanket
    # licence (each source has its own terms) and no source plotSPE may not
    # pass on
    for part in ("NucDB", "ENSDF (IAEA LiveChart of Nuclides)", "NUBASE2020",
                 "AME2020", "ENDF/B-VIII.1 (NNDC)"):
        assert part in nuclides.ATTRIBUTION, part
    assert "CC BY" not in nuclides.ATTRIBUTION
    assert syn.RESTRICTED not in nuclides.ATTRIBUTION


def test_restricted_local_data_name_their_source_and_citation(tmp_path, library_state):
    """A local database with decay data of a source that must not be passed
    on (here invented: the synthetic one with restricted=True): the source
    comes from the database, and its citation is shown with every line of
    the nuclide — in the text of tooltips, the decay dialog and the
    workbook."""
    path = syn.write_database(tmp_path / "local", restricted=True)
    nuclides.set_database_path(path)
    lib = nuclides.load_nuclides()
    cs = lib[syn.RESTRICTED_NUCLIDE]
    assert cs.source == "%s (%s)" % (syn.RESTRICTED, syn.RESTRICTED_REFERENCE)
    assert cs.citation == syn.RESTRICTED_CITATION
    assert cs.lines[0].source == syn.RESTRICTED
    text = nuclides.line_source_text(cs.lines[0])
    assert text.startswith("Cs-137 662.000 keV: %s;" % syn.RESTRICTED)
    assert "Citation (%s): %s" % (cs.source, syn.RESTRICTED_CITATION) in text
    # the other nuclides: no citation, nothing added
    co = lib["Co-60"]
    assert co.citation is None and "Citation" not in nuclides.line_source_text(co.lines[0])


def test_tests_never_use_the_real_user_database():
    from nucdb.locate import default_overlay_dir
    assert nuclides.OVERLAY not in (True, None, False)
    assert os.path.abspath(str(nuclides.OVERLAY)) != os.path.abspath(
        str(default_overlay_dir()))
    assert str(nuclides.database().overlay_location) == str(nuclides.OVERLAY)


# ------------------------------------------------ the real database
def test_real_database_library_is_what_the_nucdb_api_gives(real_library):
    """Whatever database is installed: every library nuclide it has gives
    the lines NucDB returns by the selection rule (gammas, >= 0.5 %, in
    percent, sorted) and NucDB's half-life; a missing one is named."""
    lib, db = real_library
    for name in nuclides.LIBRARY:
        try:
            n = db.nuclide(name)
        except nucdb.UnknownNuclideError:
            assert name not in lib and name in nuclides.library_notes()
            continue
        expected = sorted((g.energy_kev, g.intensity * 100.0, g.source)
                          for g in db.gammas(name, radiation=nuclides.RADIATION,
                                             min_intensity=nuclides.MIN_INTENSITY)
                          if g.intensity is not None)
        got = [(l.energy_kev, l.intensity_pct, l.source) for l in lib[name].lines]
        assert len(got) == len(expected), name
        for (e, i, src), (e2, i2, src2) in zip(got, expected):
            assert (e, src) == (e2, src2) and i == pytest.approx(i2, rel=1e-12), name
        mine = lib[name]
        assert _seconds(mine.half_life_value, mine.half_life_unit)[0] == pytest.approx(
            n.half_life_s, rel=1e-12), name
        assert mine.half_life_text == n.format_half_life()
        assert mine.source.split(" (")[0] in {n.decay_source, getattr(
            n.preferred("half_life_s"), "source", None), "NucDB"}
        assert mine.citation == (n.fields.get("ddep_citation") or None)


def test_real_database_selection_rule(real_library):
    lib, db = real_library
    for name, nuc in lib.items():
        for line in nuc.lines:
            assert line.intensity_pct >= 0.5, (name, line)
        api = [g for g in db.gammas(name) if g.intensity is not None]
        kept = {l.energy_kev for l in nuc.lines}
        for g in api:
            if g.energy_kev in kept:
                continue
            assert (g.fields.get("radiation") != "G"
                    or g.intensity < nuclides.MIN_INTENSITY), (name, g.energy_kev)


def test_real_database_chains_with_threshold(real_library):
    """The chains of the real database, with plotSPE's threshold, hold the
    members of CHAIN; nuclides added to the library get the chain NucDB's
    thresholded chain gives."""
    lib, db = real_library
    chains = {root: set(db.chain(root, stable_above_s=nucdb.PRACTICALLY_STABLE_S,
                                 min_branching=nuclides.CHAIN_MIN_BRANCHING,
                                 include_unknown=False).nuclides)
              for root in nuclides.CHAIN_ROOTS}
    for name, root in nuclides.CHAIN.items():
        if name in lib:
            assert name in chains[root] and lib[name].chain == root, name
    before = nuclides.library_names()
    added = [n for n in ("Po-212", "Rn-222", "Ra-224", "Po-214")
             if n in set().union(*chains.values())]
    try:
        nuclides.set_library(list(nuclides.LIBRARY) + added)
        lib = nuclides.load_nuclides()
        for name in added:
            if name in lib:
                assert lib[name].chain is not None
                assert name in chains[lib[name].chain], name
    finally:
        nuclides.set_library(before)


# ---------------------------------------------------------------- errors
def test_no_database_at_the_path(tmp_path, library_state):
    empty = tmp_path / "nothing"
    empty.mkdir()
    with pytest.raises(nuclides.NuclideDataError, match="No NucDB"):
        nuclides.load_nuclides(str(empty))
    nuclides.set_database_path(str(empty))
    assert nuclides.load_nuclides() == {}
    assert "No NucDB nuclide database" in nuclides.library_error()
    # the library functions keep working, just without lines
    assert nuclides.assign_line(661.7).candidates == ()
    assert nuclides.match_lines([661.7], 2.0) == [[]]
    assert nuclides.find_line("Cs-137", 662.0) is None
    assert nuclides.assignment_line({"nuclide": "Cs-137", "energy_kev": 662.0}) is None
    info = nuclides.database_info()
    assert info["location"] is None and "No NucDB" in info["error"]


def test_too_new_database_is_refused_with_a_sentence(tmp_path, library_state):
    db = tmp_path / "db2"
    db.mkdir()
    with open(os.path.join(syn.PATH, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    manifest["schema_version"] = "2.0.0"
    with open(db / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f)
    with pytest.raises(nuclides.NuclideDataError, match="cannot be used"):
        nuclides.load_nuclides(str(db))
    nuclides.set_database_path(str(db))
    assert nuclides.load_nuclides() == {}
    assert "2.0.0" in nuclides.library_error()


def test_damaged_database_file(tmp_path, library_state):
    path = syn.write_database(tmp_path / "damaged")
    with open(os.path.join(path, "decay_gamma.json"), "w", encoding="utf-8") as f:
        f.write("{ not json")
    with pytest.raises(nuclides.NuclideDataError, match="could not be read"):
        nuclides.load_nuclides(path)
    nuclides.set_database_path(path)
    assert nuclides.load_nuclides() == {}
    assert "could not be read" in nuclides.library_error()


def test_missing_library_nuclide_is_left_out_and_named(tmp_path, library_state):
    path = syn.write_database(tmp_path / "small", drop=("Tc-99m",))
    nuclides.set_database_path(path)
    lib = nuclides.load_nuclides()
    assert len(lib) == 19 and "Tc-99m" not in lib
    assert nuclides.library_notes() == ("Tc-99m",)
    assert nuclides.library_error() is None


# --------------------------------------------- the database of the setting
def test_database_of_the_setting_is_used(tmp_path, library_state):
    """A database chosen in the setting replaces the automatic one: its
    numbers are the ones the library gives (here a changed Cs-137 line)."""
    def change(gams):
        for g in gams:
            if g["nuclide"] == "Cs-137" and g.get("radiation") == "G":
                g["intensity"] = 0.5

    path = syn.write_database(tmp_path / "own", change=change)
    automatic = _cs137_main(nuclides.load_nuclides())
    assert automatic.intensity_pct != pytest.approx(50.0)
    assert nuclides.set_database_path(path) is True
    assert nuclides.database_info()["location"] == path
    own = _cs137_main(nuclides.load_nuclides())
    assert (own.energy_kev, own.source) == (automatic.energy_kev, automatic.source)
    assert own.intensity_pct == pytest.approx(50.0)
    # cross-check: NucDB itself gives the same line from that database
    direct = nucdb.NucDB(path, overlay=tmp_path / "ov").gammas(
        "Cs-137", radiation=nuclides.RADIATION, min_intensity=nuclides.MIN_INTENSITY)
    assert (own.energy_kev, 0.5) in [(g.energy_kev, g.intensity) for g in direct]
    # the same path again changes nothing; empty = automatic again
    assert nuclides.set_database_path(path) is False
    nuclides.set_database_path("")
    assert nuclides.database_path() is None
    assert _cs137_main(nuclides.load_nuclides()) == automatic


# ------------------------------------------------- shared user database
def test_user_entries_of_other_tools_appear_after_reload_if_changed(
        tmp_path, library_state):
    path = syn.write_database(tmp_path / "db")
    overlay = tmp_path / "ov"
    nuclides.OVERLAY = str(overlay)
    nuclides.set_database_path(path)
    before = len(nuclides.load_nuclides()["Co-60"].lines)
    assert nuclides.reload_if_changed() is False
    # "another tool" writes a line into the (temporary) shared overlay
    other = nucdb.NucDB(path, overlay=overlay)
    other.user.add_gamma("Co-60", "1500.0(1) keV", intensity="2 %", note="test")
    assert nuclides.reload_if_changed() is True
    co = nuclides.load_nuclides()["Co-60"]
    assert len(co.lines) == before + 1
    own = [l for l in co.lines if l.user]
    assert [(l.energy_kev, l.intensity_pct) for l in own] == [(1500.0, 2.0)]
    assert "own entry" in nuclides.line_source_text(own[0])
    assert nuclides.reload_if_changed() is False


def test_preload_reads_in_the_background(library_state):
    nuclides.reload()
    thread = nuclides.preload()
    thread.join(30)
    assert not thread.is_alive()
    assert len(nuclides.load_nuclides()) == 20
