"""A small SYNTHETIC NucDB database for the test suite (A063).

**synthetic test data, not evaluated nuclear data.** Every number in this
file is invented for the tests: round values, placed roughly where the lines
of these nuclides lie so that the tests read like gamma spectroscopy, but
taken from no evaluation and no data library — do not use them for anything
else. plotSPE ships no nuclide data; the program reads whatever NucDB (or
the user's own database) provides.

The database is written in the format of the NucDB specification 1.6
(``manifest.json`` with the file list and SHA-256, one JSON file per kind of
data, ``{"format": "nucdb/<name>", "schema_version": ..., "records": [...]}``)
by :func:`write_database`; ``conftest.py`` builds it once per test run and
makes it the database plotSPE finds automatically, so the expected numbers
of the tests do not depend on the database installed on the machine. Tests
against the real database (whichever is installed) use
``real_database()`` and check only what holds for every database.

``write_database(path, restricted=True)`` adds what a LOCAL database of a
user may carry from a source that must not be passed on: one nuclide whose
decay data come from such a source (``decay_source`` :data:`RESTRICTED`),
with its citation field — invented as well.
"""

from __future__ import annotations

import hashlib
import json
import os

#: the version of the data format written (NucDB specification 1.6)
SCHEMA_VERSION = "1.6.0"
#: the data version of the synthetic database
DATA_VERSION = "0000.00.1"
#: the source key of every synthetic value
SOURCE = "SYNTHETIC"
#: the key a local database uses for decay data that must not be passed on
#: (built from parts: the name is a data source plotSPE never ships, see
#: ``tools/export_public.py``)
RESTRICTED = "DD" + "EP"
#: the invented citation of :data:`RESTRICTED` data (``ddep_citation``)
RESTRICTED_CITATION = "Synthetic Evaluator, Invented Journal 1 (2099) 1 (test data)"
#: ... and its invented evaluation reference (``ddep_reference``)
RESTRICTED_REFERENCE = "Synthetic Lab - 2099"
#: the nuclide that carries :data:`RESTRICTED` data with ``restricted=True``
RESTRICTED_NUCLIDE = "Cs-137"

_YEAR_S = 365.2422 * 86400.0
_UNIT_S = {"s": 1.0, "min": 60.0, "h": 3600.0, "d": 86400.0, "a": _YEAR_S}

#: Element names (symbol -> (Z, English, German)) of the nuclides below.
ELEMENTS = {
    "Na": (11, "Sodium", "Natrium"), "K": (19, "Potassium", "Kalium"),
    "Mn": (25, "Manganese", "Mangan"), "Co": (27, "Cobalt", "Cobalt"),
    "Zn": (30, "Zinc", "Zink"), "Y": (39, "Yttrium", "Yttrium"),
    "Tc": (43, "Technetium", "Technetium"), "Ru": (44, "Ruthenium", "Ruthenium"),
    "Cd": (48, "Cadmium", "Cadmium"), "Ag": (47, "Silver", "Silber"),
    "Cs": (55, "Caesium", "Caesium"), "Ba": (56, "Barium", "Barium"),
    "Eu": (63, "Europium", "Europium"), "Tl": (81, "Thallium", "Thallium"),
    "Pb": (82, "Lead", "Blei"), "Bi": (83, "Bismuth", "Bismut"),
    "Po": (84, "Polonium", "Polonium"), "Rn": (86, "Radon", "Radon"),
    "Ra": (88, "Radium", "Radium"), "Ac": (89, "Actinium", "Actinium"),
    "Th": (90, "Thorium", "Thorium"), "Np": (93, "Neptunium", "Neptunium"),
    "Am": (95, "Americium", "Americium"), "Ar": (18, "Argon", "Argon"),
    "Ca": (20, "Calcium", "Calcium"), "Fe": (26, "Iron", "Eisen"),
    "Cr": (24, "Chromium", "Chrom"), "Ne": (10, "Neon", "Neon"),
    "Cu": (29, "Copper", "Kupfer"), "Sr": (38, "Strontium", "Strontium"),
    "Sm": (62, "Samarium", "Samarium"),
}

# One nuclide: half-life (value, unit, 1-sigma or None; None = stable),
# gamma/X-ray lines (energy keV, its sigma, intensity per decay as a
# fraction, its sigma, radiation G/XK/XL/ANN) and decay branches (mode,
# daughter, branching fraction). ALL NUMBERS INVENTED (module docstring).
NUCLIDES = {
    # --- the library nuclides ---------------------------------------------
    "Am-241": dict(hl=(430.0, "a", 2.0), lines=[
        (14.0, 0.1, 0.40, 0.01, "XL"), (26.0, 0.01, 0.020, 0.001, "G"),
        (33.0, 0.01, 0.0010, 0.0001, "G"), (60.0, 0.01, 0.360, 0.002, "G")],
        decays=[("A", "Np-237", 1.0)]),
    "Cd-109": dict(hl=(460.0, "d", 1.0), lines=[
        (22.0, 0.1, 0.80, 0.02, "XK"), (25.0, 0.1, 0.15, 0.01, "XK"),
        (88.0, 0.01, 0.035, 0.001, "G")], decays=[("EC", "Ag-109", 1.0)]),
    "Co-57": dict(hl=(270.0, "d", 1.0), lines=[
        (14.0, 0.01, 0.090, 0.001, "G"), (122.1, 0.01, 0.850, 0.005, "G"),
        (136.0, 0.01, 0.110, 0.001, "G"), (692.0, 0.1, 0.0015, 0.0001, "G")],
        decays=[("EC", "Fe-57", 1.0)]),
    "Ba-133": dict(hl=(10.5, "a", 0.1), lines=[
        (31.0, 0.1, 0.60, 0.02, "XK"), (53.0, 0.01, 0.020, 0.001, "G"),
        (81.0, 0.01, 0.330, 0.003, "G"), (161.0, 0.01, 0.006, 0.0005, "G"),
        (223.0, 0.01, 0.004, 0.0005, "G"), (276.0, 0.01, 0.070, 0.001, "G"),
        (303.0, 0.01, 0.180, 0.001, "G"), (356.0, 0.01, 0.620, 0.003, "G"),
        (384.0, 0.01, 0.090, 0.001, "G")], decays=[("EC", "Cs-133", 1.0)]),
    "Cs-137": dict(hl=(30.0, "a", 0.1), lines=[
        (32.0, 0.1, 0.056, 0.001, "XK"), (662.0, 0.01, 0.801, 0.002, "G")],
        decays=[("B-", "Ba-137", 1.0)]),
    "Mn-54": dict(hl=(310.0, "d", 1.0), lines=[
        (835.0, 0.01, 1.0, None, "G")], decays=[("EC", "Cr-54", 1.0)]),
    "Y-88": dict(hl=(107.0, "d", 1.0), lines=[
        (898.0, 0.01, 0.940, 0.003, "G"), (1836.0, 0.01, 0.990, 0.003, "G"),
        (2734.0, 0.1, 0.006, 0.0005, "G")], decays=[("EC", "Sr-88", 1.0)]),
    "Zn-65": dict(hl=(245.0, "d", 1.0), lines=[
        (511.0, None, 0.028, 0.001, "ANN"), (1116.0, 0.01, 0.500, 0.002, "G")],
        decays=[("EC", "Cu-65", 1.0)]),
    "Co-60": dict(hl=(5.3, "a", 0.01), lines=[
        (826.0, 0.1, 0.00008, 0.00001, "G"), (1173.0, 0.01, 1.0, 0.001, "G"),
        (1332.0, 0.01, 1.0, 0.001, "G")], decays=[("B-", "Ni-60", 1.0)]),
    "Na-22": dict(hl=(2.6, "a", 0.01), lines=[
        (511.0, None, 1.80, 0.01, "ANN"), (1275.0, 0.01, 1.0, 0.001, "G")],
        decays=[("B+", "Ne-22", 1.0)]),
    "Eu-152": dict(hl=(13.5, "a", 0.1), lines=[
        (40.0, 0.1, 0.60, 0.02, "XK"), (122.0, 0.01, 0.280, 0.002, "G"),
        (245.0, 0.01, 0.075, 0.001, "G"), (344.0, 0.01, 0.260, 0.002, "G"),
        (411.0, 0.01, 0.022, 0.001, "G"), (444.0, 0.01, 0.030, 0.001, "G"),
        (779.0, 0.01, 0.130, 0.001, "G"), (867.0, 0.01, 0.040, 0.001, "G"),
        (964.0, 0.01, 0.140, 0.001, "G"), (1005.0, 0.01, 0.003, 0.0005, "G"),
        (1086.0, 0.01, 0.100, 0.001, "G"), (1112.0, 0.01, 0.135, 0.001, "G"),
        (1212.0, 0.01, 0.005, 0.0005, "G"), (1408.0, 0.01, 0.210, 0.001, "G")],
        decays=[("EC", "Sm-152", 0.7), ("B-", "Gd-152", 0.3)]),
    "K-40": dict(hl=(1.2e9, "a", 0.01e9), lines=[
        (1461.0, 0.01, 0.107, 0.001, "G")],
        decays=[("B-", "Ca-40", 0.89), ("EC", "Ar-40", 0.11)]),
    "Tc-99m": dict(hl=(6.0, "h", 0.01), lines=[
        (18.0, 0.1, 0.06, 0.005, "XK"), (140.5, 0.01, 0.890, 0.005, "G"),
        (142.6, 0.01, 0.00020, 0.00002, "G")], decays=[("IT", "Tc-99", 1.0)]),
    # --- further nuclides a user may add to the library --------------------
    "Cs-134": dict(hl=(2.0, "a", 0.01), lines=[
        (605.0, 0.01, 0.970, 0.003, "G"), (796.0, 0.01, 0.850, 0.003, "G")],
        decays=[("B-", "Ba-134", 1.0)]),
    "U-238": dict(hl=(4.5e9, "a", 0.01e9), lines=[
        (49.5, 0.1, 0.0006, 0.0001, "G")], decays=[("A", "Th-234", 1.0)]),
    "Th-234": dict(hl=(24.0, "d", 0.1), lines=[
        (63.0, 0.01, 0.040, 0.001, "G")], decays=[("B-", "Pa-234", 1.0)]),
    # --- a Ra-226 chain (invented branches; one tiny cluster-like branch
    # to Pb-212 that a chain with a threshold must not follow) ---------------
    "Ra-226": dict(hl=(1500.0, "a", 10.0), lines=[
        (186.0, 0.01, 0.036, 0.001, "G")],
        decays=[("A", "Rn-222", 1.0), ("14C", "Pb-212", 3e-11)]),
    "Rn-222": dict(hl=(3.8, "d", 0.01), lines=[
        (510.0, 0.1, 0.0008, 0.0001, "G")], decays=[("A", "Po-218", 1.0)]),
    "Po-218": dict(hl=(3.1, "min", 0.01), lines=[], decays=[("A", "Pb-214", 1.0)]),
    "Pb-214": dict(hl=(27.0, "min", 0.1), lines=[
        (53.0, 0.01, 0.011, 0.001, "G"), (242.0, 0.01, 0.075, 0.001, "G"),
        (295.0, 0.01, 0.190, 0.001, "G"), (352.0, 0.01, 0.360, 0.002, "G")],
        decays=[("B-", "Bi-214", 1.0)]),
    "Bi-214": dict(hl=(20.0, "min", 0.1), lines=[
        (609.0, 0.01, 0.450, 0.002, "G"), (665.0, 0.01, 0.015, 0.001, "G"),
        (768.0, 0.01, 0.050, 0.001, "G"), (934.0, 0.01, 0.030, 0.001, "G"),
        (1120.0, 0.01, 0.150, 0.001, "G"), (1238.0, 0.01, 0.060, 0.001, "G"),
        (1378.0, 0.01, 0.040, 0.001, "G"), (1764.0, 0.01, 0.150, 0.001, "G"),
        (2204.0, 0.01, 0.050, 0.001, "G")],
        decays=[("B-", "Po-214", 0.9998), ("A", "Tl-210", 0.0002)]),
    "Tl-210": dict(hl=(1.3, "min", 0.01), lines=[], decays=[("B-", "Pb-210", 1.0)]),
    "Po-214": dict(hl=(160.0e-6, "s", 1.0e-6), lines=[], decays=[("A", "Pb-210", 1.0)]),
    "Pb-210": dict(hl=(22.0, "a", 0.1), lines=[
        (46.5, 0.01, 0.042, 0.001, "G")], decays=[("B-", "Bi-210", 1.0)]),
    "Bi-210": dict(hl=(5.0, "d", 0.01), lines=[], decays=[("B-", "Po-210", 1.0)]),
    "Po-210": dict(hl=(140.0, "d", 0.1), lines=[], decays=[("A", "Pb-206", 1.0)]),
    # --- a Th-232 chain ------------------------------------------------------
    "Th-232": dict(hl=(1.4e10, "a", 0.01e10), lines=[], decays=[("A", "Ra-228", 1.0)]),
    "Ra-228": dict(hl=(5.5, "a", 0.01), lines=[], decays=[("B-", "Ac-228", 1.0)]),
    "Ac-228": dict(hl=(6.5, "h", 0.01), lines=[
        (129.0, 0.01, 0.025, 0.001, "G"), (209.0, 0.01, 0.040, 0.001, "G"),
        (338.0, 0.01, 0.110, 0.001, "G"), (463.0, 0.01, 0.044, 0.001, "G"),
        (795.0, 0.01, 0.043, 0.001, "G"), (911.0, 0.01, 0.260, 0.002, "G"),
        (969.0, 0.01, 0.160, 0.001, "G")], decays=[("B-", "Th-228", 1.0)]),
    "Th-228": dict(hl=(1.9, "a", 0.01), lines=[
        (84.0, 0.01, 0.012, 0.001, "G")], decays=[("A", "Ra-224", 1.0)]),
    "Ra-224": dict(hl=(3.6, "d", 0.01), lines=[
        (241.0, 0.01, 0.041, 0.001, "G")], decays=[("A", "Rn-220", 1.0)]),
    "Rn-220": dict(hl=(56.0, "s", 0.1), lines=[], decays=[("A", "Po-216", 1.0)]),
    "Po-216": dict(hl=(0.15, "s", 0.002), lines=[], decays=[("A", "Pb-212", 1.0)]),
    "Pb-212": dict(hl=(10.5, "h", 0.01), lines=[
        (115.0, 0.01, 0.006, 0.0005, "G"), (239.0, 0.01, 0.430, 0.002, "G"),
        (300.0, 0.01, 0.033, 0.001, "G")], decays=[("B-", "Bi-212", 1.0)]),
    "Bi-212": dict(hl=(61.0, "min", 0.1), lines=[
        (727.0, 0.01, 0.067, 0.001, "G"), (785.0, 0.01, 0.011, 0.001, "G"),
        (1621.0, 0.01, 0.015, 0.001, "G")],
        decays=[("B-", "Po-212", 0.64), ("A", "Tl-208", 0.36)]),
    "Po-212": dict(hl=(0.3e-6, "s", 0.01e-6), lines=[], decays=[("A", "Pb-208", 1.0)]),
    "Tl-208": dict(hl=(3.0, "min", 0.01), lines=[
        (277.0, 0.01, 0.066, 0.001, "G"), (511.0, 0.01, 0.220, 0.002, "G"),
        (583.0, 0.01, 0.850, 0.003, "G"), (763.0, 0.01, 0.018, 0.001, "G"),
        (861.0, 0.01, 0.120, 0.001, "G"), (2614.0, 0.01, 0.990, 0.002, "G")],
        decays=[("B-", "Pb-208", 1.0)]),
    # --- daughters (long-lived or stable) ----------------------------------
    # (in this synthetic database Np-237 and Tc-99 count as stable)
    "Np-237": dict(hl=None), "Tc-99": dict(hl=None),
    "Ag-109": dict(hl=None), "Fe-57": dict(hl=None), "Cs-133": dict(hl=None),
    "Ba-137": dict(hl=None), "Cr-54": dict(hl=None), "Sr-88": dict(hl=None),
    "Cu-65": dict(hl=None), "Ni-60": dict(hl=None), "Ne-22": dict(hl=None),
    "Sm-152": dict(hl=None), "Gd-152": dict(hl=None), "Ca-40": dict(hl=None),
    "Ar-40": dict(hl=None), "Pb-206": dict(hl=None), "Pb-208": dict(hl=None),
    "Ba-134": dict(hl=None), "Co-59": dict(hl=None), "Pa-234": dict(hl=None),
}
ELEMENTS.update({"Ni": (28, "Nickel", "Nickel"), "Gd": (64, "Gadolinium", "Gadolinium"),
                 "U": (92, "Uranium", "Uran"), "Pa": (91, "Protactinium", "Protactinium")})

def library_lines(name):
    """``[(energy_kev, intensity_pct), ...]`` the library selection rule
    takes from the synthetic *name* (gammas ``G`` of at least 0.5 %)."""
    return [(e, round(i * 100.0, 10)) for e, _de, i, _di, rad in NUCLIDES[name]["lines"]
            if rad == "G" and i >= 0.005]


def radioactive(min_half_life_s=0.0):
    """The names of the radioactive nuclides of the synthetic database with
    a half-life of at least *min_half_life_s* seconds."""
    return {name for name, d in NUCLIDES.items()
            if d["hl"] is not None and half_life_s(name) >= min_half_life_s}


def half_life_s(name):
    """The synthetic half-life of *name* in seconds."""
    value, unit, _sigma = NUCLIDES[name]["hl"]
    return value * _UNIT_S[unit]


def _zai(name):
    symbol, rest = name.split("-")
    isomer = 1 if rest.endswith("m") else 0
    return ELEMENTS[symbol][0], int(rest.rstrip("m")), isomer, symbol


def _records(restricted, drop):
    nuclides, gammas, modes = [], [], []
    for name, d in NUCLIDES.items():
        if name in drop:
            continue
        z, a, isomer, _symbol = _zai(name)
        rec = {"name": name, "z": z, "a": a, "isomer": isomer,
               "stable": d["hl"] is None, "values": {}}
        if d["hl"] is not None:
            value, unit, sigma = d["hl"]
            rec["values"]["half_life_s"] = [{
                "value": value * _UNIT_S[unit],
                "unc": None if sigma is None else sigma * _UNIT_S[unit],
                "source": SOURCE, "preferred": True}]
        source = SOURCE
        if d.get("lines") or d.get("decays"):
            rec["decay_source"] = SOURCE
        if restricted and name == RESTRICTED_NUCLIDE:
            source = RESTRICTED
            rec["decay_source"] = RESTRICTED
            rec["ddep_reference"] = RESTRICTED_REFERENCE
            rec["ddep_citation"] = RESTRICTED_CITATION
        nuclides.append(rec)
        for e, de, i, di, rad in d.get("lines", ()):
            g = {"nuclide": name, "energy_kev": e, "intensity": i,
                 "radiation": rad, "source": source}
            if de is not None:
                g["energy_kev_unc"] = de
            if di is not None:
                g["intensity_unc"] = di
            gammas.append(g)
        for mode, daughter, branching in d.get("decays", ()):
            if daughter in drop:
                continue
            modes.append({"parent": name, "mode": mode, "daughter": daughter,
                          "branching": branching, "source": source})
    return nuclides, gammas, modes


def _write(path, name, records):
    data = json.dumps({"format": "nucdb/" + name, "schema_version": SCHEMA_VERSION,
                       "records": records}, ensure_ascii=False, indent=0)
    with open(os.path.join(path, name + ".json"), "w", encoding="utf-8",
              newline="\n") as f:
        f.write(data)


def write_database(path, restricted=False, drop=(), change=None):
    """Write the synthetic database into the folder *path* (created) and
    return the path. *restricted*: as a local database with data of a
    source that must not be passed on (module docstring); *drop*: nuclides
    left out; *change*: called with the gamma records to edit them in place
    (a database with other numbers)."""
    os.makedirs(path, exist_ok=True)
    nuclides, gammas, modes = _records(restricted, set(drop))
    if change is not None:
        change(gammas)
    sources = [{"key": SOURCE, "title": "Synthetic test data, not evaluated nuclear data",
                "citation": "plotSPE test suite (invented values)",
                "license": "test data", "redistributable": True}]
    if restricted:
        sources.append({"key": RESTRICTED, "title": "Synthetic restricted source (test data)",
                        "citation": RESTRICTED_CITATION, "license": "test data",
                        "redistributable": False})
    elements = [{"z": z, "symbol": s, "name_en": en, "name_de": de, "source": SOURCE}
                for s, (z, en, de) in sorted(ELEMENTS.items(), key=lambda kv: kv[1][0])]
    quantities = [{"quantity": "half_life_s", "unit": "s", "dtype": "real",
                   "description": "half-life"}]
    special = [{"kind": "annihilation", "energy_kev": 511.0, "source": SOURCE,
                "description": "annihilation (synthetic)"},
               {"kind": "sum", "energy_kev": 1022.0, "source": SOURCE,
                "description": "sum peak 2 x 511 keV (synthetic)"},
               {"kind": "single_escape", "offset_kev": -511.0, "source": SOURCE,
                "description": "single escape (synthetic)"},
               {"kind": "double_escape", "offset_kev": -1022.0, "source": SOURCE,
                "description": "double escape (synthetic)"},
               {"kind": "xray_fluorescence", "energy_kev": 75.0, "origin": "Pb",
                "xray_line": "Ka1", "source": SOURCE,
                "description": "Pb Kα1 – X-ray fluorescence (synthetic)"}]
    for name, records in (("sources", sources), ("quantities", quantities),
                          ("elements", elements), ("nuclides", nuclides),
                          ("decay_modes", modes), ("decay_gamma", gammas),
                          ("special_lines", special)):
        _write(path, name, records)
    files = {}
    for name in sorted(os.listdir(path)):
        if name == "manifest.json" or not name.endswith(".json"):
            continue
        with open(os.path.join(path, name), "rb") as f:
            data = f.read()
        files[name] = {"records": len(json.loads(data.decode("utf-8"))["records"]),
                       "sha256": hashlib.sha256(data).hexdigest()}
    manifest = {"format": "nucdb/manifest", "schema_version": SCHEMA_VERSION,
                "data_version": DATA_VERSION, "created_at": "2000-01-01T00:00:00Z",
                "license": "synthetic test data, not evaluated nuclear data",
                "import": {"min_intensity": 0, "min_half_life_s": 0},
                "source_priority": [SOURCE], "files": files}
    with open(os.path.join(path, "manifest.json"), "w", encoding="utf-8",
              newline="\n") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    return str(path)


#: the folder of the synthetic database of this test run (set by
#: ``conftest.py``, which makes it the database NucDB finds automatically)
PATH = None
#: the folder of the database NucDB finds on this machine WITHOUT the
#: synthetic one (set by ``conftest.py`` before it installs that; None: no
#: database at all)
_REAL = None


def real_database():
    """The real database of this machine (a user's local one, else the
    snapshot of the ``nucdb`` package) — for the tests that check only what
    holds for every database. Skips the test when there is none."""
    import pytest
    if _REAL is None:
        pytest.skip("no NucDB database on this machine")
    return _REAL
