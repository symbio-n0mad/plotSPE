"""A046: NucDB is an ordinary dependency, pinned to a GitHub release tag.

``requirements.txt`` and ``pyproject.toml`` carry the same
``nucdb @ git+…@vX.Y.Z`` line (the minimum version), the installed nucdb is
at least that release, the docs name the same tag and the Python requirement
follows NucDB's (>= 3.11)."""
import re
import sys
from pathlib import Path

import pytest

import nucdb
from plotspe.core import nuclides
from tests import nucdb_synthetic as syn

REPO = Path(__file__).resolve().parents[1]
NUCDB_URL = "git+https://github.com/symbio-n0mad/NucDB.git"
_LINE = re.compile(r"^nucdb\s*@\s*(\S+)@v(\d+\.\d+\.\d+)$")


def _nucdb_lines(lines):
    out = []
    for line in lines:
        line = line.split("#")[0].strip()
        if re.match(r"nucdb\b", line, re.I):
            out.append(line)
    return out


def _requirements():
    return _nucdb_lines((REPO / "requirements.txt").read_text(
        encoding="utf-8").splitlines())


def _pyproject():
    if sys.version_info < (3, 11):
        pytest.skip("tomllib needs Python 3.11")
    import tomllib
    with open(str(REPO / "pyproject.toml"), "rb") as f:
        return tomllib.load(f)


def _version(text):
    return tuple(int(p) for p in re.findall(r"\d+", str(text))[:3])


def _pinned():
    m = _LINE.match(_requirements()[0])
    assert m, _requirements()
    return m.group(2)


def test_requirements_and_pyproject_pin_the_same_release():
    req = _requirements()
    assert len(req) == 1, req                      # active, exactly once
    dep = _nucdb_lines(_pyproject()["project"]["dependencies"])
    assert dep == req
    m = _LINE.match(req[0])
    assert m and m.group(1) == NUCDB_URL, req[0]


def test_the_pin_is_the_tested_release_and_installed_nucdb_meets_it():
    pinned = _version(_pinned())
    # A063: 1.7.1 is the release plotSPE is checked against (the tags up to
    # v1.4.0 still carry data that may not be passed on)
    assert pinned >= (1, 7, 1)
    assert _version(nucdb.__version__) >= pinned, nucdb.__version__


def test_python_requirement_follows_nucdb():
    assert _pyproject()["project"]["requires-python"] == ">=3.11"


def test_docs_name_the_pinned_tag():
    tag = "v" + _pinned()
    for name in ("README.md", "docs/DEVGUIDE.md"):
        text = (REPO / name).read_text(encoding="utf-8")
        found = re.findall(r"NucDB\.git@(v[\w.]+)", text)
        assert found and set(found) == {tag}, (name, found)
    assert "NucDB " + tag in (REPO / "docs" / "handbuch"
                              / "kommandozeile.md").read_text(encoding="utf-8")
    req = (REPO / "requirements.txt").read_text(encoding="utf-8")
    assert "sobald das Release" not in req and "bis dahin lokal" not in req


def test_the_database_still_reports_its_data_version():
    """About and the source credit (A025/A042) read these; the dependency
    must still deliver a database with a data version — the real one of this
    machine (the tests otherwise run on a synthetic one, conftest.py)."""
    real = syn.real_database()
    nuclides.set_database_path(real)
    info = nuclides.database_info()
    assert info["location"] == real and info["data_version"] and info["error"] is None
    assert info["attribution"]
    assert nucdb.NucDB(real, overlay=False).data_version == info["data_version"]
