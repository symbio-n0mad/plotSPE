"""A050: the build scripts turn the built folder into what is handed on.

* ``packaging/make_package.py`` (called by build.sh/build.bat): the AppDir
  of the AppImage (AppRun starts the window, ``--cli`` or a link named
  plotspe-cli the command line; desktop file; icon), the Windows zip and
  the Linux tar.gz - file names carry the version of plotspe/__init__.py,
  settings left by a test run are never packed.
* ``.github/workflows/package.yml``: valid YAML, both jobs (ubuntu-22.04
  AppImage, windows-latest zip) with a self-test step and their artifacts,
  a release only for a tag.
* the public export takes ``.github/`` along (otherwise the workflow
  never reaches GitHub).

The real build (PyInstaller, appimagetool) is not run here: it takes
minutes and downloads; the order's report shows a real run.
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile

import pytest

import plotspe

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGING = os.path.join(REPO, "packaging")
WORKFLOW = os.path.join(REPO, ".github", "workflows", "package.yml")

_spec = importlib.util.spec_from_file_location(
    "make_package", os.path.join(PACKAGING, "make_package.py"))
mp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mp)

_POSIX = pytest.mark.skipif(sys.platform == "win32",
                            reason="AppRun is a POSIX shell script")


def _fake_dist(tmp_path, programs):
    """A stand-in for dist/plotSPE/: tiny programs that say who they are,
    the libraries folder, and a settings file a test run left behind."""
    dist = tmp_path / "dist" / "plotSPE"
    (dist / "_internal" / "docs").mkdir(parents=True)
    (dist / "_internal" / "docs" / "user-guide.md").write_text(
        "guide", encoding="utf-8")
    for name in programs:
        path = dist / name
        path.write_text('#!/bin/sh\necho "%s $*"\n' % name, encoding="utf-8")
        path.chmod(0o755)
    (dist / "plotConfig.json").write_text("{}", encoding="utf-8")
    return dist


def _run(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, timeout=60,
                          encoding="utf-8", **kw)


# --- names ------------------------------------------------------------------

def test_the_version_comes_from_the_package():
    assert mp.read_version() == plotspe.__version__
    assert mp.appimage_name("2.0", "x86_64") == "plotSPE-2.0-x86_64.AppImage"
    assert mp.zip_name("2.0") == "plotSPE-2.0-windows.zip"
    assert mp.tarball_name("2.0", "aarch64") == \
        "plotSPE-2.0-linux-aarch64.tar.gz"


def test_the_version_command_prints_it(capsys):
    assert mp.main(["version"]) == 0
    assert capsys.readouterr().out.strip() == plotspe.__version__


@pytest.mark.parametrize("machine, arch", [
    ("x86_64", "x86_64"), ("AMD64", "x86_64"), ("arm64", "aarch64"),
    ("aarch64", "aarch64"), ("riscv64", "riscv64")])
def test_the_machine_is_named_like_appimages_do(machine, arch):
    assert mp.machine_arch(machine) == arch


# --- AppImage ---------------------------------------------------------------

@pytest.fixture
def appdir(tmp_path):
    dist = _fake_dist(tmp_path, ("plotSPE", "plotspe-cli"))
    return mp.make_appdir(str(dist), str(tmp_path / "AppDir"))


@_POSIX
def test_apprun_starts_the_window_or_the_command_line(appdir, tmp_path):
    apprun = os.path.join(appdir, "AppRun")
    assert os.access(apprun, os.X_OK)
    env = dict(os.environ)
    env.pop("ARGV0", None)
    window = _run([apprun, "a.spe", "b c.spe"], env=env, cwd=str(tmp_path))
    assert window.stdout.strip() == "plotSPE a.spe b c.spe"
    cli = _run([apprun, "--cli", "--selftest"], env=env)
    assert cli.stdout.strip() == "plotspe-cli --selftest"
    # the AppImage runtime names the link it was started through in ARGV0
    env["ARGV0"] = "/home/me/bin/plotspe-cli"
    linked = _run([apprun, "plot", "x.spe"], env=env)
    assert linked.stdout.strip() == "plotspe-cli plot x.spe"
    env["ARGV0"] = "/home/me/plotSPE-2.0-x86_64.AppImage"
    assert _run([apprun, "--selftest"], env=env).stdout.strip() == \
        "plotSPE --selftest"


def test_the_appdir_has_desktop_file_and_icon(appdir):
    with open(os.path.join(appdir, "plotspe.desktop"), encoding="utf-8") as f:
        desktop = f.read().splitlines()
    assert desktop[0] == "[Desktop Entry]"
    for line in ("Type=Application", "Name=plotSPE", "Exec=plotSPE %F",
                 "Icon=plotspe", "Terminal=false"):
        assert line in desktop, line
    icon = os.path.join(appdir, "plotspe.png")
    with open(icon, "rb") as f:
        head = f.read(24)
    assert head.startswith(b"\x89PNG\r\n\x1a\n")
    width = int.from_bytes(head[16:20], "big")
    height = int.from_bytes(head[20:24], "big")
    assert (width, height) == (256, 256)
    if hasattr(os, "readlink"):
        assert os.readlink(os.path.join(appdir, ".DirIcon")) == "plotspe.png"
    validate = shutil.which("desktop-file-validate")
    if validate:
        result = _run([validate, os.path.join(appdir, "plotspe.desktop")])
        assert result.returncode == 0, result.stdout + result.stderr


def test_the_appdir_holds_the_program_without_left_settings(appdir):
    program = os.path.join(appdir, "usr", "lib", "plotSPE")
    assert sorted(os.listdir(program)) == ["_internal", "plotSPE",
                                           "plotspe-cli"]
    assert os.path.isfile(os.path.join(program, "_internal", "docs",
                                       "user-guide.md"))


def test_the_appdir_refuses_a_folder_without_the_programs(tmp_path):
    dist = _fake_dist(tmp_path, ("plotSPE",))
    with pytest.raises(FileNotFoundError, match="plotspe-cli"):
        mp.make_appdir(str(dist), str(tmp_path / "AppDir"))
    assert not os.path.exists(tmp_path / "AppDir")


# --- Windows zip, Linux tar.gz ---------------------------------------------

def test_the_windows_zip_is_one_portable_folder(tmp_path, capsys):
    dist = _fake_dist(tmp_path, ("plotSPE.exe", "plotspe-cli.exe"))
    assert mp.main(["zip", "--dist", str(dist)]) == 0
    out = capsys.readouterr().out.strip()
    expected = tmp_path / "dist" / ("plotSPE-%s-windows.zip"
                                    % plotspe.__version__)
    assert out == str(expected)
    with zipfile.ZipFile(str(expected)) as z:
        names = sorted(z.namelist())
    assert names == ["plotSPE/_internal/docs/user-guide.md",
                     "plotSPE/plotSPE.exe", "plotSPE/plotspe-cli.exe"]


def test_the_zip_needs_the_windows_programs(tmp_path, capsys):
    dist = _fake_dist(tmp_path, ("plotSPE", "plotspe-cli"))
    assert mp.main(["zip", "--dist", str(dist)]) == 1
    assert "plotSPE.exe" in capsys.readouterr().err


def test_the_tarball_keeps_the_programs_executable(tmp_path):
    dist = _fake_dist(tmp_path, ("plotSPE", "plotspe-cli"))
    out = mp.make_tarball(str(dist), str(tmp_path / "p.tar.gz"))
    with tarfile.open(out) as t:
        members = {m.name: m for m in t.getmembers()}
    assert sorted(members) == ["plotSPE/_internal/docs/user-guide.md",
                               "plotSPE/plotSPE", "plotSPE/plotspe-cli"]
    if sys.platform != "win32":
        assert members["plotSPE/plotspe-cli"].mode & 0o111


# --- the build scripts ------------------------------------------------------

def _read(path, newline=None):
    with open(path, encoding="utf-8", newline=newline) as f:
        return f.read()


def test_build_sh_is_valid_and_makes_and_checks_the_appimage():
    path = os.path.join(PACKAGING, "build.sh")
    text = _read(path)
    bash = shutil.which("bash")
    if bash and sys.platform != "win32":
        result = _run([bash, "-n", path])
        assert result.returncode == 0, result.stderr
    assert "make_package.py appdir" in text
    assert "make_package.py tarball" in text
    assert "github.com/AppImage/appimagetool/releases/download" in text
    assert '--selftest' in text


def test_build_bat_keeps_crlf_and_makes_and_checks_the_zip():
    text = _read(os.path.join(PACKAGING, "build.bat"), newline="")
    assert "\r\n" in text and "\n" not in text.replace("\r\n", "")
    assert "make_package.py zip" in text
    assert "plotspe-cli.exe --selftest" in text


# --- GitHub Actions ---------------------------------------------------------

@pytest.fixture(scope="module")
def workflow():
    yaml = pytest.importorskip("yaml")
    with open(WORKFLOW, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _runs(job):
    return "\n".join(step.get("run", "") for step in job["steps"])


def _uses(job):
    return [step.get("uses", "") for step in job["steps"]]


def test_the_workflow_runs_on_demand_and_for_tags(workflow):
    # YAML 1.1 reads the key "on" as True
    trigger = workflow.get("on", workflow.get(True))
    assert "workflow_dispatch" in trigger
    assert trigger["push"]["tags"] == ["v*"]
    assert workflow["permissions"] == {"contents": "read"}


@pytest.mark.parametrize("job, runner, script, artifact", [
    ("linux", "ubuntu-22.04", "packaging/build.sh", "AppImage"),
    ("windows", "windows-latest", "packaging\\build.bat", "windows.zip")])
def test_both_jobs_build_check_and_upload(workflow, job, runner, script,
                                          artifact):
    spec = workflow["jobs"][job]
    assert spec["runs-on"] == runner
    runs = _runs(spec)
    assert script in runs
    selftests = [s for s in spec["steps"] if "--selftest" in s.get("run", "")]
    assert selftests and all(s.get("name") for s in selftests)
    python = [s for s in spec["steps"]
              if s.get("uses", "").startswith("actions/setup-python")]
    version = tuple(int(p) for p in
                    str(python[0]["with"]["python-version"]).split("."))
    assert version >= (3, 11)
    upload = [s for s in spec["steps"]
              if s.get("uses", "").startswith("actions/upload-artifact")]
    assert len(upload) == 1 and artifact in upload[0]["with"]["path"]
    assert upload[0]["with"]["if-no-files-found"] == "error"


def test_the_windows_job_bundles_no_gnuplot(workflow):
    # gnuplot is optional (A056): the zip carries none, its self-test runs
    # without gnuplot on PATH
    runs = _runs(workflow["jobs"]["windows"])
    assert "choco" not in runs and "gnuplot\\bin" not in runs
    assert "-Destination gnuplot" not in runs
    selftest = [s for s in workflow["jobs"]["windows"]["steps"]
                if "--selftest" in s.get("run", "")]
    assert len(selftest) == 1
    assert "-notmatch 'gnuplot'" in selftest[0]["run"]


def test_only_a_tag_makes_a_release(workflow):
    jobs = workflow["jobs"]
    release = [name for name, spec in jobs.items()
               if "gh release" in _runs(spec)]
    assert release == ["release"]
    spec = jobs["release"]
    assert "refs/tags/v" in spec["if"]
    assert sorted(spec["needs"]) == ["linux", "windows"]
    assert "--draft" in _runs(spec)
    assert spec["permissions"] == {"contents": "write"}
    for name in ("linux", "windows"):
        assert "permissions" not in jobs[name]
