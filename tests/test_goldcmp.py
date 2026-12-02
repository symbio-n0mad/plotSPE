"""The shared golden-comparison helper (tools/regression/goldcmp.py, A001):
line-end neutral on Windows only, byte-exact on macOS/Linux; and the
hermetic environment for the harness runners."""
import os
import shutil
import sys

from tools.regression.goldcmp import (
    existing, remove_new_files, runner_env, same_bytes, same_file, snapshot)


def test_remove_new_files_spares_what_was_there_before(tmp_path):
    """Harness clean-up: only the run's own files go — a user's
    *.csv/*.png/*.gp beside them survive (no wildcard deletion)."""
    for name in ("notizen.csv", "foto.png", "alt.gp"):
        (tmp_path / name).write_text("user")
    (tmp_path / "keepdir").mkdir()
    before = snapshot([str(tmp_path)])
    for name in ("run.gp", "run.csv", "tmp.dat"):
        (tmp_path / name).write_text("harness")
    (tmp_path / "newdir").mkdir()          # directories are never removed
    removed = remove_new_files(before)
    assert sorted(os.path.basename(p) for p in removed) == ["run.csv", "run.gp", "tmp.dat"]
    assert sorted(os.listdir(str(tmp_path))) == [
        "alt.gp", "foto.png", "keepdir", "newdir", "notizen.csv"]


def test_existing_lists_only_present_paths(tmp_path):
    (tmp_path / "a.gp").write_text("x")
    assert existing([str(tmp_path / "a.gp"), str(tmp_path / "b.gp")]) == [
        str(tmp_path / "a.gp")]


def test_line_end_rule_depends_on_platform():
    assert same_bytes(b"a\nb\n", b"a\nb\n")
    # CRLF output vs LF golden: equal on Windows, a difference on POSIX
    assert same_bytes(b"a\r\nb\r\n", b"a\nb\n") is (sys.platform == "win32")
    # content differences and lone CRs always count
    assert not same_bytes(b"a\r\nb\r\n", b"a\nc\n")
    assert not same_bytes(b"a\rb\n", b"ab\n")


def test_same_file(tmp_path):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_bytes(b"x\r\ny\r\n")
    b.write_bytes(b"x\ny\n")
    assert same_file(str(a), str(b)) is (sys.platform == "win32")
    b.write_bytes(b"x\r\ny\r\n")
    assert same_file(str(a), str(b))


def test_runner_env_points_config_at_a_fresh_temp_file():
    base = {"KEEP": "1", "PLOTSPE_CONFIG": "/real/plotConfig.json"}
    env, tmp = runner_env(base)
    try:
        assert env["KEEP"] == "1"
        assert os.path.dirname(env["PLOTSPE_CONFIG"]) == tmp
        assert os.path.isdir(tmp) and os.listdir(tmp) == []
        assert base["PLOTSPE_CONFIG"] == "/real/plotConfig.json"  # copy only
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
