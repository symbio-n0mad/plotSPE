"""Hermetic test bench (A001): no test touches the user's real plotConfig.json.

The root ``conftest.py`` points ``plotSPE.CONFIG_FILE`` and the modern store
at a per-test temp file, and the ``PLOTSPE_CONFIG`` environment variable
redirects the config of a freshly started program (subprocesses, harness
runners)."""
import json
import os
import subprocess
import sys

import plotSPE
from plotspe.gui_modern import config_bridge

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# where the program keeps its config when nothing redirects it (source run)
REAL_CONFIG = os.path.join(os.path.dirname(os.path.abspath(plotSPE.__file__)),
                           "plotConfig.json")


def _same_path(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _snapshot(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return f.read()


def test_config_writes_land_in_the_test_config_not_the_real_one(_isolated_config):
    before = _snapshot(REAL_CONFIG)
    # both config handles point at THIS test's own file (the conftest fixture)
    assert plotSPE.CONFIG_FILE == _isolated_config
    assert config_bridge._MODERN_STORE == _isolated_config
    assert not _same_path(plotSPE.CONFIG_FILE, REAL_CONFIG)

    marker = os.path.join("hermetic", "probe.spe")
    config_bridge.add_recent_files([marker])
    plotSPE.save_config([{"file_path": marker}], [dict(plotSPE.EXTRA_CONFIG[0])])

    assert _snapshot(REAL_CONFIG) == before
    with open(plotSPE.CONFIG_FILE, encoding="utf-8") as f:
        stored = json.load(f)
    assert stored["recent_files"][0] == marker
    assert stored["config1"][0]["file_path"] == marker
    assert config_bridge.get_recent_files()[0] == marker


def test_every_test_gets_a_fresh_config():
    # the previous test wrote recent files; this one must not see them
    assert config_bridge.get_recent_files() == []
    assert os.environ.get("PLOTSPE_CONFIG") == plotSPE.CONFIG_FILE


def _config_paths_in_fresh_process(env):
    code = ("import plotSPE\n"
            "from plotspe.gui_modern import config_bridge\n"
            "print(plotSPE.CONFIG_FILE)\n"
            "print(config_bridge._MODERN_STORE)\n")
    proc = subprocess.run([sys.executable, "-c", code], cwd=REPO, env=env,
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.splitlines()[-2:]


def test_plotspe_config_env_redirects_the_config(tmp_path):
    target = str(tmp_path / "elsewhere.json")
    env = dict(os.environ, PLOTSPE_CONFIG=target)
    assert _config_paths_in_fresh_process(env) == [target, target]


def test_without_plotspe_config_the_config_stays_beside_the_program():
    env = dict(os.environ)
    env.pop("PLOTSPE_CONFIG", None)
    cfg, store = _config_paths_in_fresh_process(env)
    assert _same_path(cfg, REAL_CONFIG)
    assert store == cfg
