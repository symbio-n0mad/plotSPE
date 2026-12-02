"""A025: the nuclide library comes from NucDB (package ``nucdb``).

* all 20 library nuclides load, 113 of the 117 lines of the former
  ``plotspe/core/data/nuclides.json`` (kept as ``tests/data/
  nuclides_plotspe_v1.json``) are identical, the 4 others and the changed
  half-lives exactly as NUCDB-INTEGRATION 2.3 says;
* the selection rule (gammas only, >= 0.5 %, percent);
* errors (no database, too new schema, damaged file, missing nuclide)
  never stop plotSPE: empty library + a sentence;
* the database of the setting "Nuclide database" is the one used;
* entries other tools write into the shared user database appear after
  ``reload_if_changed`` — written here only into a temporary overlay.

Every database here is opened with an overlay in ``tmp_path`` (or the
session's temporary one from ``conftest.py``), never the real one."""
import json
import os
import shutil

import pytest

import nucdb
from plotspe.core import decay, nuclides

HERE = os.path.dirname(os.path.abspath(__file__))
OLD_FILE = os.path.join(HERE, "data", "nuclides_plotspe_v1.json")
PACKAGE_DATA = os.path.join(os.path.dirname(os.path.abspath(nucdb.__file__)), "data")


@pytest.fixture
def library_state():
    """Restore the configured database and the caches after a test."""
    before = nuclides.database_path()
    overlay = nuclides.OVERLAY
    yield
    nuclides.OVERLAY = overlay
    nuclides.set_database_path(before)
    nuclides.reload()


def _old():
    with open(OLD_FILE, encoding="utf-8") as f:
        return json.load(f)["nuclides"]


def _seconds(value, unit, sigma=None):
    return decay.half_life_seconds(value, unit, sigma)


def _write(path, name, records, schema_version="1.2.0"):
    with open(os.path.join(path, name + ".json"), "w", encoding="utf-8") as f:
        json.dump({"format": "nucdb/" + name, "schema_version": schema_version,
                   "records": records}, f)


@pytest.fixture(scope="module")
def small_db_records():
    """The records of the package database the library needs (the
    library nuclides and their gamma lines) — to build small test
    databases from instead of copying 32 MB."""
    wanted = set(nuclides.LIBRARY)
    out = {}
    for name, key in (("nuclides", "name"), ("decay_gamma", "nuclide")):
        with open(os.path.join(PACKAGE_DATA, name + ".json"), encoding="utf-8") as f:
            out[name] = [r for r in json.load(f)["records"] if r.get(key) in wanted]
    return out


def _small_db(path, records, drop=(), change=None):
    """A small NucDB at *path*: the package manifest/sources plus the
    library records (without the nuclides in *drop*; *change* edits the
    gamma records in place)."""
    os.makedirs(path, exist_ok=True)
    for name in ("manifest", "sources", "quantities"):
        shutil.copy(os.path.join(PACKAGE_DATA, name + ".json"), path)
    nucs = [dict(r) for r in records["nuclides"] if r["name"] not in drop]
    gams = [dict(r) for r in records["decay_gamma"] if r["nuclide"] not in drop]
    if change:
        change(gams)
    _write(path, "nuclides", nucs)
    _write(path, "decay_gamma", gams)
    return str(path)


# ----------------------------------------------------------- the numbers
def test_all_20_nuclides_and_117_lines_load():
    lib = nuclides.load_nuclides()
    assert sorted(lib) == sorted(nuclides.LIBRARY) == sorted(_old())
    assert len(lib) == 20
    assert sum(len(n.lines) for n in lib.values()) == 117
    assert nuclides.library_error() is None and nuclides.library_notes() == ()


def _line_tuple(l):
    return (l.energy_kev, l.energy_sigma_kev, l.intensity_pct, l.intensity_sigma_pct)


def test_113_of_117_lines_identical_the_4_others_as_integration_2_3():
    """Line by line against the former plotSPE file: same energies (no line
    lost, none added), 113 identical in all four numbers; the differences
    are exactly the DDEP-2025 re-evaluations of K-40 and Pb-212."""
    lib = nuclides.load_nuclides()
    identical, changed = 0, {}
    for name, entry in _old().items():
        new = {l.energy_kev: l for l in lib[name].lines}
        old = {l["energy_kev"]: l for l in entry["lines"]}
        assert sorted(new) == sorted(old), name
        for energy, l in old.items():
            before = (l["energy_kev"], l["energy_sigma_kev"], l["intensity_pct"],
                      l["intensity_sigma_pct"])
            after = _line_tuple(new[energy])
            if after == before:
                identical += 1
            else:
                changed[(name, energy)] = (before[2], after[2])
    assert identical == 113
    assert changed == {("K-40", 1460.822): (10.55, 10.34),
                       ("Pb-212", 115.183): (0.624, 0.586),
                       ("Pb-212", 238.632): (43.6, 43.26),
                       ("Pb-212", 300.089): (3.18, 3.238)}


def test_half_lives_identical_except_k40_pb212_cd109():
    """In seconds: all equal but the three of INTEGRATION 2.3. Bi-212 is now
    given in hours (1.009 h = 60.54 min) — the same half-life."""
    lib = nuclides.load_nuclides()
    differ = {}
    for name, entry in _old().items():
        hl = entry["half_life"]
        old_s = _seconds(hl["value"], hl["unit"])[0]
        n = lib[name]
        new_s = _seconds(n.half_life_value, n.half_life_unit)[0]
        if new_s != pytest.approx(old_s, rel=1e-12):
            differ[name] = new_s
    assert sorted(differ) == ["Cd-109", "K-40", "Pb-212"]
    k40, pb, cd = lib["K-40"], lib["Pb-212"], lib["Cd-109"]
    assert (k40.half_life_value, k40.half_life_unit) == (1.2522e9, "a")
    assert (pb.half_life_value, pb.half_life_unit, pb.half_life_sigma) == (10.63, "h", 0.007)
    # DDEP gives 1.2646 a for Cd-109: 461.885 d with the tropical year
    assert (cd.half_life_value, cd.half_life_unit) == (1.2646, "a")
    assert differ["Cd-109"] / 86400 == pytest.approx(461.885, abs=5e-4)
    bi = lib["Bi-212"]
    assert (bi.half_life_value, bi.half_life_unit, bi.half_life_sigma) == (1.009, "h", 0.001)


def test_selection_rule_gammas_only_at_least_half_a_percent():
    """NucDB holds X-rays (Cd-109's Ag K X-rays are far stronger than its
    88-keV gamma) and weak gammas; the library has neither, and gives the
    intensities in percent."""
    db = nuclides.database()
    cd = nuclides.load_nuclides()["Cd-109"]
    xrays = [g for g in db.gammas("Cd-109") if g.fields.get("radiation") != "G"]
    assert xrays and max(g.intensity for g in xrays) > 0.5
    assert [l.energy_kev for l in cd.lines] == [88.0336]
    assert cd.lines[0].intensity_pct == pytest.approx(3.66)
    weak = [g for g in db.gammas("Eu-152", radiation="G")
            if g.intensity is not None and g.intensity < nuclides.MIN_INTENSITY]
    assert weak
    eu = nuclides.load_nuclides()["Eu-152"]
    assert min(l.intensity_pct for l in eu.lines) >= 0.5
    # 0.5 % lines stay in (the rule is ">= 0.5 %")
    assert len(eu.lines) == len([g for g in db.gammas("Eu-152", radiation="G")
                                 if g.intensity is not None and g.intensity >= 0.005])
    assert nuclides.MIN_INTENSITY == 0.005


def test_year_is_the_nucdb_year():
    """The year has one definition (nucdb.units, 365.2422 d)."""
    assert decay.UNIT_SECONDS["a"] == nucdb.units.YEAR_S == 365.2422 * 86400
    assert decay.half_life_seconds(30.018, "a")[0] == pytest.approx(
        30.018 * 365.2422 * 86400, rel=1e-15)


def test_chain_membership_matches_nucdb_chains():
    """CHAIN (plotSPE's decision) is what NucDB's chains say, ending the
    chains at practically stable nuclides as every tool does (1.2)."""
    db = nuclides.database()
    for root in set(nuclides.CHAIN.values()):
        chain = db.chain(root, stable_above_s=nucdb.PRACTICALLY_STABLE_S,
                         include_unknown=False)
        members = {n for n, r in nuclides.CHAIN.items() if r == root}
        assert members <= set(chain.nuclides), root
    lib = nuclides.load_nuclides()
    assert lib["Tl-208"].chain == "Th-232" and lib["Cs-137"].chain is None


def test_sources_and_display_texts():
    lib = nuclides.load_nuclides()
    cs = lib["Cs-137"]
    assert cs.half_life_text == "30.018(22) a"
    assert cs.lines[0].source == "DDEP" and not cs.lines[0].user
    text = nuclides.line_source_text(cs.lines[0])
    assert "DDEP" in text and "30.018(22) a" in text and "NucDB" in text
    info = nuclides.database_info()
    assert info["location"] and info["data_version"] and info["error"] is None
    assert info["schema_version"].split(".")[0] == "1"
    assert "CC BY 4.0" in nuclides.ATTRIBUTION and "DDEP" in nuclides.ATTRIBUTION


def test_tests_never_use_the_real_user_database():
    from nucdb.locate import default_overlay_dir
    assert nuclides.OVERLAY not in (True, None, False)
    assert os.path.abspath(str(nuclides.OVERLAY)) != os.path.abspath(
        str(default_overlay_dir()))
    assert str(nuclides.database().overlay_location) == str(nuclides.OVERLAY)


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
    assert nuclides.find_line("Cs-137", 661.6553) is None
    assert nuclides.assignment_line({"nuclide": "Cs-137", "energy_kev": 661.6553}) is None
    info = nuclides.database_info()
    assert info["location"] is None and "No NucDB" in info["error"]


def test_too_new_database_is_refused_with_a_sentence(tmp_path, library_state):
    db = tmp_path / "db2"
    db.mkdir()
    with open(os.path.join(PACKAGE_DATA, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    manifest["schema_version"] = "2.0.0"
    with open(db / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f)
    with pytest.raises(nuclides.NuclideDataError, match="cannot be used"):
        nuclides.load_nuclides(str(db))
    nuclides.set_database_path(str(db))
    assert nuclides.load_nuclides() == {}
    assert "2.0.0" in nuclides.library_error()


def test_damaged_database_file(tmp_path, small_db_records, library_state):
    path = _small_db(tmp_path / "damaged", small_db_records)
    with open(os.path.join(path, "decay_gamma.json"), "w", encoding="utf-8") as f:
        f.write("{ not json")
    with pytest.raises(nuclides.NuclideDataError, match="could not be read"):
        nuclides.load_nuclides(path)
    nuclides.set_database_path(path)
    assert nuclides.load_nuclides() == {}
    assert "could not be read" in nuclides.library_error()


def test_missing_library_nuclide_is_left_out_and_named(tmp_path, small_db_records,
                                                       library_state):
    path = _small_db(tmp_path / "small", small_db_records, drop=("Tc-99m",))
    nuclides.set_database_path(path)
    lib = nuclides.load_nuclides()
    assert len(lib) == 19 and "Tc-99m" not in lib
    assert nuclides.library_notes() == ("Tc-99m",)
    assert nuclides.library_error() is None


# --------------------------------------------- the database of the setting
def test_database_of_the_setting_is_used(tmp_path, small_db_records, library_state):
    """A database chosen in the setting replaces the automatic one: its
    numbers are the ones the library gives (here a changed Cs-137 line)."""
    def change(gams):
        for g in gams:
            if g["nuclide"] == "Cs-137" and g.get("radiation") == "G" \
                    and abs(g["energy_kev"] - 661.6553) < 1e-6:
                g["intensity"] = 0.5

    path = _small_db(tmp_path / "own", small_db_records, change=change)
    assert nuclides.load_nuclides()["Cs-137"].lines[0].intensity_pct == pytest.approx(85.01)
    assert nuclides.set_database_path(path) is True
    assert nuclides.database_info()["location"] == path
    assert nuclides.load_nuclides()["Cs-137"].lines[0].intensity_pct == pytest.approx(50.0)
    # the same path again changes nothing; empty = automatic again
    assert nuclides.set_database_path(path) is False
    nuclides.set_database_path("")
    assert nuclides.database_path() is None
    assert nuclides.load_nuclides()["Cs-137"].lines[0].intensity_pct == pytest.approx(85.01)


# ------------------------------------------------- shared user database
def test_user_entries_of_other_tools_appear_after_reload_if_changed(
        tmp_path, small_db_records, library_state):
    path = _small_db(tmp_path / "db", small_db_records)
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
