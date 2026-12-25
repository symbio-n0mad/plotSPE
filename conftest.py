import os
import sys

import pytest

# Make the original single-file module importable as `plotSPE` for the
# characterization tests. Removed once the package refactor lands.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path_factory, monkeypatch):
    """Hermetic test bench: no test may read or write the user's real
    ``plotConfig.json`` (nor fold in a real legacy ``plotSPE_modern.json``).

    Every test gets its own config file in a fresh temp directory:
    ``plotSPE.CONFIG_FILE`` and ``config_bridge._MODERN_STORE`` point there,
    the legacy store points at a non-existent file beside it, and
    ``PLOTSPE_CONFIG`` carries the path into subprocesses a test starts.
    Tests that redirect these themselves still win (their monkeypatch runs
    after this fixture). The directory is not ``tmp_path`` itself, so tests
    that inspect their ``tmp_path`` see no extra file.

    Nor may the shell's language reach a test (A042):
    ``PLOTSPE_LANG`` (the console language, README and quick guide offer
    it) is removed for every test and the subprocesses it starts — a test
    that wants a language sets it itself."""
    cfg = str(tmp_path_factory.mktemp("plotspe_cfg") / "plotConfig.json")
    monkeypatch.delenv("PLOTSPE_LANG", raising=False)
    monkeypatch.setenv("PLOTSPE_CONFIG", cfg)
    import plotSPE
    from plotspe.gui_modern import config_bridge
    monkeypatch.setattr(plotSPE, "CONFIG_FILE", cfg)
    monkeypatch.setattr(config_bridge, "_MODERN_STORE", cfg)
    monkeypatch.setattr(config_bridge, "_LEGACY_STORE",
                        os.path.join(os.path.dirname(cfg), "plotSPE_modern.json"))
    yield cfg


_NUCDB_OVERLAY = None
_NUCDB_TEMP = None
_NUCDB_PATCHED = []


def _install_synthetic_database(folder):
    """Make the synthetic test database (``tests/nucdb_synthetic.py``:
    invented values, not evaluated nuclear data) the one NucDB finds
    automatically in this test process — the database the expected numbers
    of the tests belong to, whatever database is installed on the machine.
    The real one stays reachable for the tests that check only what holds
    for every database (``nucdb_synthetic.real_database()``)."""
    import nucdb
    import nucdb.db
    import nucdb.locate
    from tests import nucdb_synthetic
    try:
        nucdb_synthetic._REAL = str(nucdb.NucDB(overlay=False).location)
    except (OSError, ValueError, RuntimeError):
        nucdb_synthetic._REAL = None      # no database at all on the machine
    path = nucdb_synthetic.write_database(os.path.join(folder, "nucdb"))
    nucdb_synthetic.PATH = path
    real_find = nucdb.locate.find_database

    def find_database(path_arg=None):
        return real_find(path if path_arg is None else path_arg)

    for module in (nucdb.locate, nucdb.db):
        _NUCDB_PATCHED.append((module, module.find_database))
        module.find_database = find_database


def pytest_configure(config):
    """No test may write into (or depend on) the real shared NucDB user
    database ``~/.local/share/nucdb-user`` (INTEGRATION 1.6): every database
    plotSPE opens during the run gets an empty overlay folder of its own —
    set before any test module is imported.

    Tolerant of a code state without the NucDB library (a cross-check runs
    these tests against the base, where ``nuclides`` has no ``reload``): the
    overlay is redirected whenever the module is there; only what exists is
    called.

    The test database is the synthetic one (:func:`_install_synthetic_database`)."""
    global _NUCDB_OVERLAY, _NUCDB_TEMP
    import tempfile
    try:
        from plotspe.core import nuclides
    except ImportError:           # e.g. nucdb missing: no database is opened
        return
    _NUCDB_OVERLAY = tempfile.mkdtemp(prefix="plotspe-nucdb-overlay-")
    nuclides.OVERLAY = _NUCDB_OVERLAY
    _NUCDB_TEMP = tempfile.mkdtemp(prefix="plotspe-nucdb-synthetic-")
    _install_synthetic_database(_NUCDB_TEMP)
    if hasattr(nuclides, "reload"):
        nuclides.reload()


@pytest.fixture(autouse=True)
def _synthetic_nuclide_database():
    """Every test starts on the automatic database — the synthetic one
    (:func:`_install_synthetic_database`) — and a database another test set
    (``nuclides.set_database_path``) is put back afterwards."""
    try:
        from plotspe.core import nuclides
    except ImportError:
        yield None
        return
    nuclides.set_database_path(None)
    yield
    nuclides.set_database_path(None)


def pytest_unconfigure(config):
    import shutil
    while _NUCDB_PATCHED:
        module, original = _NUCDB_PATCHED.pop()
        module.find_database = original
    for folder in (_NUCDB_OVERLAY, _NUCDB_TEMP):
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
