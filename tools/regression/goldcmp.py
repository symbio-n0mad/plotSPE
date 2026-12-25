"""Golden comparison shared by the tests and the regression harnesses.

The program writes its text outputs in text mode, i.e. with the platform's
line ends (CRLF on Windows, LF on macOS/Linux); the committed goldens were
recorded with LF. Decision for the workshop (A001): the program's write
behaviour stays as it is, and the comparison is line-end neutral ON WINDOWS
ONLY (``\\r\\n`` -> ``\\n`` on both sides). On POSIX it stays byte-exact, so
a stray CR there is still caught.

Also home of the harnesses' hermetic helpers: :func:`runner_env` (throw-away
config for the runner subprocesses) and :func:`snapshot` /
:func:`remove_new_files` / :func:`existing` — a harness removes only the files
its own run created, never files that were there before (no wildcards).
"""
import os
import sys
import tempfile

# Line-end neutral comparison only where the platform writes CRLF.
EOL_NEUTRAL = sys.platform == "win32"


def comparable(data):
    """*data* (bytes) as compared against a golden: CRLF folded to LF on
    Windows, unchanged elsewhere."""
    if EOL_NEUTRAL:
        return data.replace(b"\r\n", b"\n")
    return data


def same_bytes(a, b):
    """True when two byte strings match under the golden rule above."""
    return comparable(a) == comparable(b)


def same_file(path_a, path_b):
    """True when two files match under the golden rule above."""
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        return same_bytes(fa.read(), fb.read())


def runner_env(base=None):
    """Environment for a harness's runner subprocesses: a copy of *base*
    (default ``os.environ``) whose ``PLOTSPE_CONFIG`` points at a throw-away
    config file, so the runners' ``save_config`` never touches the real
    ``plotConfig.json``. Returns ``(env, temp_dir)``; the caller removes
    *temp_dir* when done."""
    tmp = tempfile.mkdtemp(prefix="plotspe_harness_")
    env = dict(os.environ if base is None else base)
    env["PLOTSPE_CONFIG"] = os.path.join(tmp, "plotConfig.json")
    return env, tmp


def snapshot(dirs):
    """``{dir: set of entry names}`` — taken before a harness run, so
    :func:`remove_new_files` can tell the run's own files from the user's."""
    return {d: set(os.listdir(d)) for d in dirs}


def remove_new_files(before):
    """Delete the regular files that appeared in the snapshot's directories
    since *before* was taken; everything that existed then stays untouched.
    Returns the removed paths."""
    removed = []
    for d, names in before.items():
        for name in sorted(set(os.listdir(d)) - names):
            path = os.path.join(d, name)
            if os.path.isfile(path):
                os.remove(path)
                removed.append(path)
    return removed


def existing(paths):
    """The *paths* that already exist. A harness refuses to run over them
    instead of deleting them: they may be the user's files, and a leftover
    would change the generated names (``ensure_unique_filename`` appends
    ``x``) and so the compared output."""
    return [p for p in paths if os.path.exists(p)]
