"""A056: gnuplot is no longer packed by default.

* The program finds a bundled gnuplot on every platform
  (``gnuplot/bin/gnuplot.exe`` on Windows, ``gnuplot/bin/gnuplot`` on
  Linux/macOS under ``sys._MEIPASS``), otherwise "gnuplot" from PATH.
* The build takes gnuplot along only when a folder ``gnuplot/`` with the
  program is in the repo root (``collect_licenses.gnuplot_to_bundle``,
  used by the spec and, through ``--gnuplot``, by build.sh/build.bat).
* The workflow installs no gnuplot for the Windows zip; the release note
  says it is not included.
* NOTICE, packaging/README.md and the quick guides call gnuplot optional.

Paths are faked; the real build is not run here (see the build report).
"""
import importlib.util
import os
import subprocess
import sys

import pytest

from plotspe.core import gnuplot_backend

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGING = os.path.join(REPO, "packaging")

_spec = importlib.util.spec_from_file_location(
    "collect_licenses", os.path.join(PACKAGING, "collect_licenses.py"))
cl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cl)


def _read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


def _program(root, name):
    path = root / "gnuplot" / "bin" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"gnuplot")
    return str(path)


# --- the program finds a bundled gnuplot --------------------------------------

@pytest.mark.parametrize("system, name", [
    ("Linux", "gnuplot"), ("Darwin", "gnuplot"), ("Windows", "gnuplot.exe")])
def test_a_bundled_gnuplot_comes_first_on_every_platform(tmp_path, system, name):
    exe = _program(tmp_path, name)
    assert gnuplot_backend.bundled_gnuplot(str(tmp_path), system) == exe
    assert gnuplot_backend.gnuplot_executable(str(tmp_path), system) == exe


@pytest.mark.parametrize("system, other", [
    ("Linux", "gnuplot.exe"), ("Windows", "gnuplot")])
def test_without_the_program_of_this_platform_gnuplot_comes_from_path(
        tmp_path, system, other):
    assert gnuplot_backend.gnuplot_executable(str(tmp_path), system) == "gnuplot"
    _program(tmp_path, other)                  # the other platform's program
    assert gnuplot_backend.bundled_gnuplot(str(tmp_path), system) is None
    assert gnuplot_backend.gnuplot_executable(str(tmp_path), system) == "gnuplot"


def test_the_built_program_looks_in_its_bundle_on_linux(tmp_path, monkeypatch):
    # a frozen program: sys._MEIPASS is the folder of its libraries and data
    exe = _program(tmp_path, "gnuplot")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(gnuplot_backend.platform, "system", lambda: "Linux")
    assert gnuplot_backend.gnuplot_executable() == exe
    assert gnuplot_backend.gnuplot_found()
    assert gnuplot_backend.missing_gnuplot() is None


def test_the_built_program_looks_in_its_bundle_on_windows(tmp_path, monkeypatch):
    exe = _program(tmp_path, "gnuplot.exe")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(gnuplot_backend.platform, "system", lambda: "Windows")
    assert gnuplot_backend.gnuplot_executable() == exe


# --- the build bundles gnuplot only when asked to ----------------------------

def test_without_a_gnuplot_folder_nothing_is_bundled(tmp_path):
    for system in ("Linux", "Windows", "Darwin"):
        folder, note = cl.gnuplot_to_bundle(str(tmp_path), system)
        assert folder is None
        assert note.startswith("NOTE: gnuplot is not bundled (optional)")
        assert "matplotlib" in note


@pytest.mark.parametrize("system, name", [
    ("Linux", "gnuplot"), ("Darwin", "gnuplot"), ("Windows", "gnuplot.exe")])
def test_a_gnuplot_folder_with_the_program_is_bundled(tmp_path, system, name):
    _program(tmp_path, name)
    folder, note = cl.gnuplot_to_bundle(str(tmp_path), system)
    assert folder == str(tmp_path / "gnuplot")
    assert note.startswith("gnuplot: bundling") and "bin/" + name in note
    # the build and the program agree on where the program lies
    assert gnuplot_backend.bundled_gnuplot(folder[:-len("gnuplot") - 1],
                                           system) is not None


@pytest.mark.parametrize("system, other", [
    ("Linux", "gnuplot.exe"), ("Windows", "gnuplot")])
def test_a_gnuplot_folder_without_the_program_is_not_bundled(
        tmp_path, system, other):
    (tmp_path / "gnuplot").mkdir()
    folder, note = cl.gnuplot_to_bundle(str(tmp_path), system)
    assert folder is None and "NOT bundled" in note
    _program(tmp_path, other)
    folder, note = cl.gnuplot_to_bundle(str(tmp_path), system)
    assert folder is None and "NOT bundled" in note


def _note(root):
    proc = subprocess.run(
        [sys.executable, os.path.join(PACKAGING, "collect_licenses.py"),
         "--gnuplot", str(root)], capture_output=True, text=True,
        encoding="utf-8", timeout=60)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


def test_the_build_scripts_say_whether_gnuplot_is_bundled(tmp_path):
    assert _note(tmp_path).startswith("NOTE: gnuplot is not bundled")
    _program(tmp_path, "gnuplot.exe" if sys.platform == "win32" else "gnuplot")
    assert _note(tmp_path).startswith("gnuplot: bundling")
    for script in ("build.sh", "build.bat"):
        text = _read("packaging", script)
        assert "collect_licenses.py --gnuplot" in text, script
        assert "must be on PATH" not in text and "need gnuplot on PATH" not in text


def test_the_spec_bundles_gnuplot_only_through_the_rule():
    spec = _read("packaging", "plotspe.spec")
    assert "collect_licenses.gnuplot_to_bundle(ROOT)" in spec
    assert "_bundles_gnuplot = _gnuplot is not None" in spec
    assert "os.path.isdir(_gnuplot)" not in spec
    assert "datas.append((_gnuplot, 'gnuplot'))" in spec


def test_the_programs_of_a_bundled_gnuplot_folder_belong_to_gnuplot(tmp_path):
    # PyInstaller takes the program (and the libraries) in a bundled gnuplot
    # folder as binaries; the gnuplot component holds the whole folder, its
    # libraries outside the folder go to their system packages as usual
    program = tmp_path / "src" / "gnuplot" / "bin" / "gnuplot"
    program.parent.mkdir(parents=True)
    program.write_bytes(b"\x7fELF")
    lib = tmp_path / "usr" / "libcairo.so.2"
    lib.parent.mkdir()
    lib.write_bytes(b"\x7fELF")
    binaries = [("gnuplot/bin/gnuplot", str(program), "BINARY"),
                ("libcairo.so.2", str(lib), "BINARY")]
    asked = []

    def owner(path):
        asked.append(path)
        return None

    def gnuplot():
        entry = cl.Entry("gnuplot", "", "gnuplot licence", "gnuplot")
        entry.libraries = ["gnuplot/"]
        return entry
    with pytest.raises(cl.LicenseMissing) as caught:   # libcairo: no package
        cl.collect_binaries(binaries, str(tmp_path / "out"), [gnuplot()],
                            python_dirs=[], owner=owner, system="linux")
    assert "libcairo.so.2" in str(caught.value)
    assert asked == [str(lib)]                          # not the program
    entries = cl.collect_binaries(binaries[:1], str(tmp_path / "out"),
                                  [gnuplot()], python_dirs=[], owner=owner,
                                  system="linux")
    assert [e.libraries for e in entries] == [["gnuplot/"]]
    # without a gnuplot component the program belongs to nothing
    with pytest.raises(cl.LicenseMissing) as caught:
        cl.collect_binaries(binaries[:1], str(tmp_path / "out2"), [],
                            python_dirs=[], owner=lambda p: None, system="linux")
    assert "gnuplot/bin/gnuplot" in str(caught.value)


def test_a_library_of_the_gnuplot_folder_outside_it_is_gnuplot_s(tmp_path):
    # Windows: PyInstaller may put a DLL of gnuplot/bin also beside the
    # programs, as a dependency of gnuplot.exe - it is still gnuplot's
    folder = tmp_path / "gnuplot"
    exe = _program(tmp_path, "gnuplot.exe")
    dll = folder / "bin" / "libcairo-2.dll"
    dll.write_bytes(b"MZ")
    (folder / "Copyright").write_text("gnuplot copyright", encoding="utf-8")
    out = tmp_path / "out"
    entries = cl.collect([], str(out), gnuplot_dir=str(folder))
    entries = cl.collect_binaries(
        [("gnuplot/bin/gnuplot.exe", exe, "BINARY"),
         ("libcairo-2.dll", str(dll), "BINARY")],
        str(out), entries, python_dirs=[], owner=lambda p: None,
        system="win32")
    gnuplot = [e for e in entries if e.name == "gnuplot"][0]
    assert gnuplot.libraries == ["gnuplot/", "libcairo-2.dll"]
    assert set(cl.listed_libraries(str(out / "licenses" / "README.txt"))) >= {
        "gnuplot/", "libcairo-2.dll"}


# --- workflow and texts --------------------------------------------------------

def test_the_workflow_installs_no_gnuplot_to_bundle():
    text = _read(".github", "workflows", "package.yml")
    assert "choco" not in text
    assert "Destination gnuplot" not in text
    assert "gnuplot is not included" in text            # the release note


def test_the_texts_call_gnuplot_optional():
    notice = _read("NOTICE")
    assert "Only in the Windows package" not in notice
    readme = _read("packaging", "README.md")
    assert "## Bundling gnuplot (optional, Windows and Linux)" in readme
    assert "Bundling gnuplot on Windows" not in readme
    assert "via Chocolatey" not in readme                # not in the workflow
    en = _read("docs", "user-guide.md")
    de = _read("docs", "user-guide.de.md")
    assert "gnuplot must be installed" not in en
    assert "the Windows executable brings" not in en
    assert "gnuplot muss installiert sein" not in de
    assert "bringt sein\neigenes mit" not in de
    assert "gnuplot is optional" in en
    assert "gnuplot ist optional" in de
