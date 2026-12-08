"""A054: every program package carries the licences of what it bundles.

* ``packaging/collect_licenses.py`` collects, for the distributions the
  package bundles and what they require, their licence files into
  ``licenses/<name>-<version>/`` with the overview ``licenses/README.txt``;
  a distribution with neither a file nor a licence in its metadata stops
  the build, one with a licence but no file is a warning.
* with a bundled ``gnuplot/`` folder: gnuplot's copyright notice to
  ``licenses/gnuplot/``, the licence files of the folder listed.
* ``NOTICE`` carries gnuplot's notice word for word and the licences
  of the bundled parts as their metadata name them.
* the self-test of a packaged program checks ``licenses/README.txt``.

A055: the libraries outside the Python distributions.

* ``trim`` leaves out Qt plugins the program does not need, on Linux the
  libraries every system has, and what only left-out files need.
* ``collect_binaries`` assigns every bundled library to a distribution,
  to Python, to a group named by rule (Windows, macOS) or to its system
  package (dpkg, rpm, Homebrew: faked here), whose licence is copied; a
  library without any stops the build. ``check_bundle`` checks a built
  program folder against licenses/README.txt.
* Qt's third-party components (``packaging/licenses/qt-third-party.txt``,
  written from Qt's sources by ``packaging/qt_third_party.py``) go with
  Qt for Python.

The synthetic distributions are ``*.dist-info`` folders in a temporary
folder, read through ``importlib.metadata`` like installed ones.
"""
import importlib.metadata
import importlib.util
import os
import re
import sys

import pytest

from plotspe import i18n, selftest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGING = os.path.join(REPO, "packaging")

_spec = importlib.util.spec_from_file_location(
    "collect_licenses", os.path.join(PACKAGING, "collect_licenses.py"))
cl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cl)


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def make_dist(root, name, version="1.0", *, headers=(), requires=(),
              licenses=None, info_files=None):
    """A distribution ``<name>-<version>.dist-info`` in *root*:
    *licenses* {relative path: text} under dist-info/licenses/,
    *info_files* {name: text} directly in the dist-info folder."""
    info = os.path.join(str(root), "%s-%s.dist-info" % (name, version))
    os.makedirs(info)
    lines = ["Metadata-Version: 2.4", "Name: " + name, "Version: " + version]
    lines += ["%s: %s" % pair for pair in headers]
    lines += ["Requires-Dist: " + r for r in requires]
    with open(os.path.join(info, "METADATA"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n\n")
    for rel, text in (licenses or {}).items():
        path = os.path.join(info, "licenses", *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    for rel, text in (info_files or {}).items():
        with open(os.path.join(info, rel), "w", encoding="utf-8") as f:
            f.write(text)
    return info


@pytest.fixture
def site(tmp_path):
    """A folder of synthetic distributions."""
    folder = tmp_path / "site"
    folder.mkdir()
    return folder


def _collect(site, tmp_path, names, **kw):
    warnings = []
    out = tmp_path / "out"
    entries = cl.collect(names, str(out), path=[str(site)],
                         warn=warnings.append, **kw)
    return entries, warnings, out / "licenses"


def _names(entries):
    return sorted(e.name for e in entries)


# --- collect -----------------------------------------------------------------

def test_the_license_files_of_a_distribution_are_collected(site, tmp_path):
    make_dist(site, "appmain", headers=[("License-Expression", "MIT"),
                                        ("License-File", "LICENSE"),
                                        ("License-File", "sub/COPYING")],
              licenses={"LICENSE": "MIT text", "sub/COPYING": "sub text"})
    entries, warnings, out = _collect(site, tmp_path, ["appmain"])
    assert _names(entries) == ["appmain"] and not warnings
    entry = entries[0]
    assert entry.version == "1.0" and entry.license == "MIT"
    assert entry.files == ["appmain-1.0/LICENSE", "appmain-1.0/sub/COPYING"]
    assert _read(out / "appmain-1.0" / "LICENSE") == "MIT text"
    assert _read(out / "appmain-1.0" / "sub" / "COPYING") == "sub text"
    readme = _read(out / "README.txt")
    assert "appmain 1.0\n" in readme
    assert "Licence: MIT\n" in readme
    assert "Files:   appmain-1.0/LICENSE\n" in readme
    assert "appmain-1.0/sub/COPYING" in readme
    assert "LICENSE, NOTICE and this folder" in readme


def test_older_wheels_have_their_license_in_the_dist_info(site, tmp_path):
    """No License-File (matplotlib, alabaster): LICENSE* in the dist-info."""
    make_dist(site, "oldstyle", headers=[
        ("Classifier", "License :: OSI Approved :: BSD License")],
        info_files={"LICENSE.rst": "bsd", "RECORD": "", "WHEEL": "x"})
    entries, warnings, out = _collect(site, tmp_path, ["oldstyle"])
    assert entries[0].license == "BSD License"
    assert entries[0].files == ["oldstyle-1.0/LICENSE.rst"]
    assert not warnings


def test_dependencies_are_followed_extras_and_missing_ones_skipped(
        site, tmp_path):
    make_dist(site, "appmain", headers=[("License", "MIT")],
              licenses={"LICENSE": "m"},
              requires=["helper>=1", 'docsonly; extra == "docs"',
                        "otheros; sys_platform == 'no-such-platform'",
                        'newpython; python_version >= "3"',
                        "notinstalled"])
    make_dist(site, "helper", headers=[("License", "BSD")],
              requires=["deeper"], info_files={"LICENSE": "b"})
    make_dist(site, "deeper", headers=[("License", "MIT")],
              info_files={"COPYING": "d"})
    for name in ("docsonly", "otheros", "newpython"):
        make_dist(site, name, headers=[("License", "MIT")],
                  info_files={"LICENSE": name})
    entries, warnings, out = _collect(site, tmp_path, ["appmain"])
    assert _names(entries) == ["appmain", "deeper", "helper", "newpython"]
    assert not warnings                      # a missing dependency is no matter
    assert (out / "deeper-1.0" / "COPYING").is_file()
    assert not (out / "docsonly-1.0").exists()


def test_alone_takes_a_distribution_without_its_dependencies(site, tmp_path):
    make_dist(site, "bootloader", headers=[("License", "GPL")],
              licenses={"COPYING.txt": "g"}, requires=["buildtool"])
    make_dist(site, "buildtool", headers=[("License", "MIT")],
              licenses={"LICENSE": "m"})
    entries, _w, _out = _collect(site, tmp_path, ["bootloader"],
                                 alone=["bootloader"])
    assert _names(entries) == ["bootloader"]
    entries, _w, _out = _collect(site, tmp_path, ["bootloader"])
    assert _names(entries) == ["bootloader", "buildtool"]


def test_a_distribution_without_any_license_stops_the_build(site, tmp_path):
    make_dist(site, "appmain", headers=[("License", "MIT")],
              licenses={"LICENSE": "m"}, requires=["bare-pkg"])
    make_dist(site, "bare-pkg", headers=[("Summary", "nothing")])
    with pytest.raises(cl.LicenseMissing) as caught:
        _collect(site, tmp_path, ["appmain"])
    assert caught.value.name == "bare-pkg"
    assert "bare-pkg" in str(caught.value)


def test_a_license_named_without_a_file_is_a_warning(site, tmp_path):
    make_dist(site, "nameonly", headers=[("License", "Apache License 2.0")])
    entries, warnings, out = _collect(site, tmp_path, ["nameonly"])
    assert entries[0].files == [] and entries[0].license == "Apache License 2.0"
    assert len(warnings) == 1 and "nameonly" in warnings[0]
    readme = _read(out / "README.txt")
    assert "Licence: Apache License 2.0" in readme
    assert "ships no licence file" in readme


def test_a_license_text_in_the_metadata_becomes_a_file(site, tmp_path):
    info = make_dist(site, "textonly")
    # License with continuation lines = a whole licence text
    meta = os.path.join(info, "METADATA")
    text = _read(meta).replace(
        "Version: 1.0\n", "Version: 1.0\nLicense: Line one\n        Line two\n")
    with open(meta, "w", encoding="utf-8") as f:
        f.write(text)
    entries, warnings, out = _collect(site, tmp_path, ["textonly"])
    assert entries[0].files == ["textonly-1.0/" + cl.METADATA_TEXT]
    assert "Line two" in _read(out / "textonly-1.0" / cl.METADATA_TEXT)
    assert not warnings


def test_extra_supplies_a_text_or_adds_a_component(site, tmp_path):
    make_dist(site, "qtlike", headers=[("License", "LGPL-3.0-only")])
    lgpl = tmp_path / "LGPL-3.0.txt"
    lgpl.write_text("lgpl text", encoding="utf-8")
    python = tmp_path / "LICENSE.txt"
    python.write_text("psf text", encoding="utf-8")
    entries, warnings, out = _collect(
        site, tmp_path, ["qtlike"],
        extra=[("qtlike", str(lgpl)), ("Python", str(python), "PSF-2.0", "3.99")])
    assert not warnings
    by_name = {e.name: e for e in entries}
    assert by_name["qtlike"].files == ["qtlike-1.0/LGPL-3.0.txt"]
    assert "supplied by the build" in by_name["qtlike"].note
    assert by_name["Python"].files == ["Python-3.99/LICENSE.txt"]
    assert by_name["Python"].license == "PSF-2.0"
    assert _read(out / "Python-3.99" / "LICENSE.txt") == "psf text"


def test_the_target_is_emptied_first(site, tmp_path):
    make_dist(site, "appmain", headers=[("License", "MIT")],
              licenses={"LICENSE": "m"})
    stale = tmp_path / "out" / "licenses" / "old-0.1"
    stale.mkdir(parents=True)
    _collect(site, tmp_path, ["appmain"])
    assert not stale.exists()


def test_real_distributions_of_this_environment():
    """numpy and openpyxl as installed: files found, et_xmlfile (which
    openpyxl requires) followed."""
    import tempfile
    with tempfile.TemporaryDirectory() as out:
        entries = cl.collect(["numpy", "openpyxl"], out, warn=lambda t: None)
        by_name = {cl.normalize(e.name): e for e in entries}
        for name in ("numpy", "openpyxl", "et-xmlfile"):
            assert by_name[name].files, name
            for rel in by_name[name].files:
                assert os.path.isfile(os.path.join(out, "licenses", *rel.split("/")))
        assert "BSD-3-Clause" in by_name["numpy"].license
        readme = _read(os.path.join(out, "licenses", "README.txt"))
        assert "et_xmlfile" in readme


# --- markers -------------------------------------------------------------------

ENV = dict(cl.marker_environment(), python_version="3.12",
           python_full_version="3.12.4", sys_platform="linux",
           platform_python_implementation="CPython")


@pytest.mark.parametrize("marker, expected", [
    ('python_version < "3.11"', False),
    ("python_version >= '3.9'", True),
    ('python_version > "3.9"', True),                 # 3.12 > 3.9 as versions
    ("sys_platform == 'win32'", False),
    ('extra == "docs"', False),
    ('platform_python_implementation == "CPython" and extra == "woff"', False),
    ('(sys_platform == "linux" or sys_platform == "darwin") and extra == "tests"', False),
    ('sys_platform == "linux" or sys_platform == "darwin"', True),
    ('"linux" in sys_platform', True),
    ('python_full_version ~= "3.12.0"', True),
])
def test_markers(marker, expected):
    assert cl.evaluate_marker(marker, ENV) is expected


def test_the_required_name():
    assert cl.required_name("et-xmlfile", ENV) == "et-xmlfile"
    assert cl.required_name("numpy>=1.25", ENV) == "numpy"
    assert cl.required_name("pyvips[binary]>=2.2; extra == 'chart'", ENV) is None
    assert cl.required_name("tomli>=2.0.1; python_version < '3.11'", ENV) is None


# --- gnuplot -----------------------------------------------------------------

def _fake_gnuplot(tmp_path, with_licences=True):
    folder = tmp_path / "gnuplot"
    (folder / "bin").mkdir(parents=True)
    (folder / "bin" / "gnuplot.exe").write_bytes(b"MZ")
    (folder / "bin" / "libcairo-2.dll").write_bytes(b"MZ")
    if with_licences:
        (folder / "Copyright").write_text("gnuplot copyright", encoding="utf-8")
        (folder / "license").mkdir()
        (folder / "license" / "LICENSE-cairo.txt").write_text("c", encoding="utf-8")
        (folder / "share").mkdir()
        (folder / "share" / "COPYING.lua").write_text("l", encoding="utf-8")
    return folder


def test_a_bundled_gnuplot_folder_gets_its_notice(site, tmp_path):
    make_dist(site, "appmain", headers=[("License", "MIT")],
              licenses={"LICENSE": "m"})
    folder = _fake_gnuplot(tmp_path)
    entries, warnings, out = _collect(site, tmp_path, ["appmain"],
                                      gnuplot_dir=str(folder))
    assert not warnings
    copied = out / "gnuplot" / "gnuplot-Copyright.txt"
    assert _read(copied) == _read(cl.GNUPLOT_COPYRIGHT)
    gnuplot = [e for e in entries if e.name == "gnuplot"][0]
    assert gnuplot.kept == ["gnuplot/Copyright", "gnuplot/license/LICENSE-cairo.txt",
                            "gnuplot/share/COPYING.lua"]
    readme = _read(out / "README.txt")
    assert "gnuplot/gnuplot-Copyright.txt" in readme
    for kept in gnuplot.kept:
        assert kept in readme
    assert "Thomas Williams, Colin Kelley" in readme


def test_a_gnuplot_folder_without_licences_is_a_warning(site, tmp_path):
    make_dist(site, "appmain", headers=[("License", "MIT")],
              licenses={"LICENSE": "m"})
    folder = _fake_gnuplot(tmp_path, with_licences=False)
    entries, warnings, out = _collect(site, tmp_path, ["appmain"],
                                      gnuplot_dir=str(folder))
    assert len(warnings) == 1 and "gnuplot" in warnings[0]
    assert (out / "gnuplot" / "gnuplot-Copyright.txt").is_file()
    assert "no licence file found" in _read(out / "README.txt")


def test_without_gnuplot_there_is_no_gnuplot_entry(site, tmp_path):
    make_dist(site, "appmain", headers=[("License", "MIT")],
              licenses={"LICENSE": "m"})
    entries, _w, out = _collect(site, tmp_path, ["appmain"])
    assert "gnuplot" not in _names(entries)
    assert not (out / "gnuplot").exists()
    assert "gnuplot" not in _read(out / "README.txt")


def test_the_gnuplot_notice_is_the_upstream_text():
    text = _read(cl.GNUPLOT_COPYRIGHT)
    assert text.startswith("/*[\n * Copyright 1986 - 1993, 1998, 2004   "
                           "Thomas Williams, Colin Kelley\n")
    assert "Permission to modify the software is granted" in text
    assert text.endswith("]*/\n")


def test_the_supplied_texts_are_there():
    assert "GNU LESSER GENERAL PUBLIC LICENSE" in _read(cl.LGPL_3)
    assert "Version 3, 29 June 2007" in _read(cl.LGPL_3)
    assert "Apache License" in _read(cl.APACHE_2)
    assert "Version 2.0, January 2004" in _read(cl.APACHE_2)


def test_python_s_own_license_is_found():
    path = cl.python_license()
    assert path is not None and os.path.isfile(path)
    assert "PYTHON SOFTWARE FOUNDATION LICENSE" in _read(path).upper()


# --- the spec ------------------------------------------------------------------

def test_the_spec_collects_the_licenses_into_the_package():
    spec = _read(os.path.join(PACKAGING, "plotspe.spec"))
    assert "collect_licenses.collect(" in spec
    # after the analysis: trimmed, every library assigned, then into the package
    analysis = spec.index("c = Analysis(")
    for call in ("collect_licenses.trim(", "collect_licenses.distributions_of(",
                 "collect_licenses.collect(", "collect_licenses.collect_binaries(",
                 "a.datas += collect_licenses.as_datas(_licenses)"):
        assert spec.index(call) > analysis, call
    assert spec.index("collect_licenses.trim(") < spec.index(
        "collect_licenses.collect_binaries(") < spec.index("as_datas(")
    assert "gnuplot_dir=_gnuplot if _bundles_gnuplot else None" in spec
    for name in ("'readline'", "'yaml'", "'jinja2'", "'certifi'",
                 "'charset_normalizer'"):
        assert name in spec, name
    for name in ("'PySide6'", "'numpy'", "'openpyxl'", "'nucdb'",
                 "'matplotlib'", "'pyinstaller'", "'sphinx-mathjax-offline'"):
        assert name in spec, name


# --- NOTICE --------------------------------------------------------------------

def test_notice_carries_the_gnuplot_notice_word_for_word():
    notice = _read(os.path.join(REPO, "NOTICE"))
    assert "Program packages\n================" in notice
    assert _read(cl.GNUPLOT_COPYRIGHT) in notice
    # gnuplot only when whoever built the package bundled it (A056)
    assert "Only in the Windows package" not in notice
    assert "only when gnuplot was bundled by\nwhoever built the package" in notice


def test_notice_names_the_sources_of_the_lgpl_parts():
    notice = _read(os.path.join(REPO, "NOTICE"))
    assert "https://download.qt.io/official_releases/qt/" in notice
    assert "https://download.qt.io/official_releases/QtForPython/" in notice
    pinned = re.search(r"^PySide6==(\S+)", _read(os.path.join(REPO, "requirements.txt")),
                       re.M).group(1)
    assert "PySide6 %s" % pinned in notice
    assert "LICENSE, NOTICE and the folder\nlicenses/ on with it, unchanged" in notice


@pytest.mark.parametrize("dist, word", [
    ("PySide6", "LGPL-3.0-only"), ("shiboken6", "LGPL-3.0-only"),
    ("numpy", "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"),
    ("openpyxl", "MIT"), ("et_xmlfile", "MIT"), ("nucdb", "GPL-3.0-or-later"),
    ("matplotlib", "Python Software Foundation License"),
    ("sphinx", "BSD-2-Clause"), ("pygments", "BSD-2-Clause"),
])
def test_notice_names_the_licences_of_the_metadata(dist, word):
    try:
        meta = importlib.metadata.metadata(dist)
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("%s is not installed" % dist)
    assert word in cl.license_of(meta)
    assert word in _read(os.path.join(REPO, "NOTICE"))


# --- the self-test -------------------------------------------------------------

@pytest.fixture
def packaged(tmp_path, monkeypatch):
    """A packaged program simulated: frozen, its data folder *tmp_path*
    with LICENSE."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "LICENSE").write_text("GPL", encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(selftest, "_docs_dir", lambda: str(tmp_path / "docs"))
    i18n.set_language("en")
    return tmp_path


def test_the_selftest_of_a_package_finds_the_licenses(packaged):
    (packaged / "licenses").mkdir()
    (packaged / "licenses" / "README.txt").write_text("x", encoding="utf-8")
    ok, text = selftest.check_license()
    assert ok
    assert str(packaged / "LICENSE") in text
    assert "third-party licences" in text
    assert str(packaged / "licenses" / "README.txt") in text


def test_the_selftest_of_a_package_misses_the_licenses(packaged):
    ok, text = selftest.check_license()
    assert not ok
    assert "third-party licences are missing" in text
    assert os.path.join("licenses", "README.txt") in text
    i18n.set_language("de")
    try:
        ok, text = selftest.check_license()
    finally:
        i18n.set_language("en")
    assert not ok and "Lizenzen der Fremdsoftware fehlen" in text


def test_the_selftest_from_source_needs_only_license(tmp_path, monkeypatch):
    (tmp_path / "docs").mkdir()
    (tmp_path / "LICENSE").write_text("GPL", encoding="utf-8")
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(selftest, "_docs_dir", lambda: str(tmp_path / "docs"))
    i18n.set_language("en")
    ok, text = selftest.check_license()
    assert ok and text == "licence: %s" % (tmp_path / "LICENSE")


# --- A055: Qt's third-party components -----------------------------------------

_qt_spec = importlib.util.spec_from_file_location(
    "qt_third_party", os.path.join(PACKAGING, "qt_third_party.py"))
qt = importlib.util.module_from_spec(_qt_spec)
_qt_spec.loader.exec_module(qt)


def test_the_qt_list_is_there_for_the_pinned_qt():
    text = _read(cl.QT_THIRD_PARTY)
    version = qt.pinned_version()
    assert text.startswith("Third-party components in Qt %s\n" % version)
    for module in qt.MODULES:
        assert "%s-everywhere-src-%s.tar.xz (sha256 " % (module, version) in text
    assert "https://download.qt.io/official_releases/qt/" in text
    # every component names its text, and every named text is there
    head, texts = text.split("\nLicence texts\n-------------\n")
    named = set(re.findall(r"\[([^\]\n]+)\] below", head))
    present = set(re.findall(r"^\[([^\]\n]+)\]\n~+\n", texts, re.M))
    assert named and named == present
    for name in ("HarfBuzz-NG", "LibPNG", "PCRE2", "Data Compression Library (zlib)",
                 "MD4C", "Freetype 2", "XSVG", "WebP (libwebp)", "ICU "):
        assert "\n" + name in head, name


def test_the_qt_list_is_written_word_for_word_from_the_attributions(tmp_path):
    module = tmp_path / "qtbase-everywhere-src-9.9.9"
    lib = module / "src" / "3rdparty" / "foo"
    lib.mkdir(parents=True)
    (module / "LICENSES").mkdir()
    (module / "LICENSES" / "MIT.txt").write_text("MIT text\nline two\n",
                                                 encoding="utf-8")
    (lib / "COPYING").write_text("foo's own licence\n", encoding="utf-8")
    (lib / "qt_attribution.json").write_text(
        '[{"Id": "foo", "Name": "Foo", "Version": "1.2", "QtUsage": "Used in Qt Gui.",'
        ' "License": "MIT License", "LicenseId": "MIT", "LicenseFiles":'
        ' ["COPYING", "../../../LICENSES/MIT.txt"],'
        ' "Copyright": ["Copyright (c) 2020 Foo", "Copyright (c) 2021 Bar"]},'
        ' {"Id": "footool", "Name": "Foo tool", "QtParts": ["tools"],'
        ' "License": "MIT", "LicenseFile": "COPYING", "Copyright": "x"}]',
        encoding="utf-8")
    test = module / "src" / "testlib" / "3rdparty" / "bar"
    test.mkdir(parents=True)
    (test / "qt_attribution.json").write_text(
        '{"Id": "bar", "Name": "Bar", "License": "MIT", "LicenseFile": "x"}',
        encoding="utf-8")
    text = qt.build_text("9.9.9", {"qtbase": str(module)},
                         archives={"qtbase": ("qtbase.tar.xz", "abc")})
    assert text.startswith("Third-party components in Qt 9.9.9\n")
    assert "qtbase.tar.xz (sha256 abc)" in text
    assert "\nFoo 1.2\n" in text
    assert "Copyright:  Copyright (c) 2020 Foo\n              Copyright (c) 2021 Bar" in text
    assert ("[qtbase/src/3rdparty/foo/COPYING]\n" + "~" * 33 + "\nfoo's own licence\n") in text
    assert "[qtbase/LICENSES/MIT.txt]" in text and "MIT text\nline two\n" in text
    assert "Foo tool" not in text and "\nBar" not in text      # tools, Qt Test
    assert "qtbase/footool: not part of the libraries (tools)" in text
    assert "qtbase/bar: Qt Test is not bundled" in text


def test_the_script_writes_the_head_and_icu_lines_of_the_list(tmp_path):
    """qt_third_party.py writes the checked-in file again byte for byte; what
    needs no Qt archive is compared here: the head with the archives and
    their checksums, and the ICU component."""
    text = _read(cl.QT_THIRD_PARTY)
    version = text.split("\n", 1)[0].rsplit(" ", 1)[1]
    archives = {m: tuple(re.search(r"^  (%s-\S+) \(sha256 (\w+)\)$" % m, text, re.M).groups())
                for m in qt.MODULES}
    icu_version = re.search(r"^ICU \(International Components for Unicode\) (\S+)$",
                            text, re.M).group(1)
    icu_archive, icu_sha = re.search(r"^ICU: the file LICENSE of (\S+) \(sha256 (\w+)\),$",
                                     text, re.M).groups()
    licence = tmp_path / "LICENSE"
    licence.write_text(text.split("[icu/LICENSE]\n", 1)[1].split("\n", 1)[1],
                       encoding="utf-8")
    made = qt.build_text(version, {}, archives=archives,
                         icu=(icu_version, str(licence), icu_archive, icu_sha))
    head = made[:made.index("Not listed, as the packages do not contain them:")]
    assert text.startswith(head)
    block = made[made.index("ICU (International"):]
    block = block[:block.index("\n\n") + 1]
    assert "\n" + block + "\n" in text
    assert "  Homepage:   https://icu.unicode.org/\n" in block


def test_a_missing_licence_file_of_qt_stops_the_list(tmp_path):
    module = tmp_path / "qtsvg"
    module.mkdir()
    (module / "qt_attribution.json").write_text(
        '{"Id": "x", "Name": "X", "License": "MIT", "LicenseFile": "nope"}',
        encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        qt.build_text("1.0", {"qtsvg": str(module)})


def test_qt_for_python_gets_the_qt_list(site, tmp_path):
    make_dist(site, "PySide6", headers=[("License", "LGPL-3.0-only")],
              requires=["PySide6_Essentials"])
    make_dist(site, "PySide6_Essentials", headers=[("License", "LGPL-3.0-only")])
    lgpl = tmp_path / "LGPL-3.0.txt"
    lgpl.write_text("lgpl", encoding="utf-8")
    listing = tmp_path / "qt-third-party.txt"
    listing.write_text("qt list", encoding="utf-8")
    entries, warnings, out = _collect(
        site, tmp_path, ["PySide6"], qt_third_party=str(listing),
        extra=[("PySide6", str(lgpl)), ("PySide6_Essentials", str(lgpl))])
    by_name = {e.name: e for e in entries}
    assert "PySide6_Essentials-1.0/qt-third-party.txt" in by_name["PySide6_Essentials"].files
    assert not any("qt-third-party" in f for f in by_name["PySide6"].files)
    assert _read(out / "PySide6_Essentials-1.0" / "qt-third-party.txt") == "qt list"
    assert not warnings
    # without the Essentials wheel PySide6 itself carries it; without Qt nothing
    entries, _w, _o = _collect(site, tmp_path, ["PySide6"], alone=["PySide6"],
                               qt_third_party=str(listing),
                               extra=[("PySide6", str(lgpl))])
    assert "PySide6-1.0/qt-third-party.txt" in entries[0].files
    make_dist(site, "plain", headers=[("License", "MIT")], licenses={"LICENSE": "m"})
    entries, _w, out = _collect(site, tmp_path, ["plain"], qt_third_party=str(listing))
    assert entries[0].files == ["plain-1.0/LICENSE"]


def test_the_real_collection_carries_the_qt_list():
    import tempfile
    with tempfile.TemporaryDirectory() as out:
        entries = cl.collect(["PySide6"], out, warn=lambda t: None,
                             extra=[(n, cl.LGPL_3) for n in
                                    ("PySide6", "PySide6_Essentials",
                                     "PySide6_Addons", "shiboken6")])
        files = [f for e in entries for f in e.files]
        assert any(f.endswith("/qt-third-party.txt") for f in files)
        assert "qt-third-party.txt" in _read(os.path.join(out, "licenses", "README.txt"))


# --- A055: leaving out -----------------------------------------------------------

def _imports(table):
    return lambda source: table[source]


def test_trim_leaves_out_the_plugins_and_what_only_they_need():
    toc = [
        ("PySide6/Qt/plugins/platformthemes/libqgtk3.so", "s/libqgtk3.so", "BINARY"),
        ("PySide6/Qt/plugins/imageformats/libqpdf.so", "s/libqpdf.so", "BINARY"),
        ("PySide6/Qt/plugins/imageformats/libqsvg.so", "s/libqsvg.so", "BINARY"),
        ("PySide6/Qt/plugins/platforms/libqxcb.so", "s/libqxcb.so", "BINARY"),
        ("libgtk-3.so.0", "s/libgtk-3.so.0", "BINARY"),
        ("libcairo.so.2", "s/libcairo.so.2", "BINARY"),
        ("libglib-2.0.so.0", "s/libglib-2.0.so.0", "BINARY"),
        ("PySide6/Qt/lib/libQt6Pdf.so.6", "s/libQt6Pdf.so.6", "BINARY"),
        ("libQt6Pdf.so.6", "PySide6/Qt/lib/libQt6Pdf.so.6", "SYMLINK"),
        ("PySide6/Qt/lib/libQt6Gui.so.6", "s/libQt6Gui.so.6", "BINARY"),
        ("libQt6Gui.so.6", "PySide6/Qt/lib/libQt6Gui.so.6", "SYMLINK"),
        ("libstdc++.so.6", "s/libstdc++.so.6", "BINARY"),
        ("libpng16.so.16", "s/libpng16.so.16", "BINARY"),
        ("libfreetype.so.6", "s/libfreetype.so.6", "BINARY"),
        ("libunused.so.1", "s/libunused.so.1", "BINARY"),
        ("numpy/_core/x.so", "s/x.so", "EXTENSION"),
    ]
    imports = _imports({
        "s/libqgtk3.so": ["libgtk-3.so.0", "libcairo.so.2", "libglib-2.0.so.0", "libQt6Gui.so.6"],
        "s/libqpdf.so": ["libQt6Pdf.so.6", "libQt6Gui.so.6"],
        "s/libqsvg.so": ["libQt6Gui.so.6"],
        "s/libqxcb.so": ["libQt6Gui.so.6"],
        "s/libgtk-3.so.0": ["libcairo.so.2", "libglib-2.0.so.0"],
        "s/libcairo.so.2": ["libpng16.so.16", "libfreetype.so.6"],
        "s/libglib-2.0.so.0": [],
        "s/libQt6Pdf.so.6": ["libQt6Gui.so.6"],
        "s/libQt6Gui.so.6": ["libglib-2.0.so.0", "libfreetype.so.6", "libstdc++.so.6"],
        "s/libstdc++.so.6": [], "s/libpng16.so.16": [], "s/libfreetype.so.6": ["libpng16.so.16"],
        "s/libunused.so.1": [], "s/x.so": ["libstdc++.so.6"],
    })
    kept, out = cl.trim(toc, imports, system="linux")
    gone = dict(out)
    assert set(gone) == {
        "PySide6/Qt/plugins/platformthemes/libqgtk3.so",
        "PySide6/Qt/plugins/imageformats/libqpdf.so",
        "libgtk-3.so.0", "libcairo.so.2",             # only the GTK theme needs them
        "PySide6/Qt/lib/libQt6Pdf.so.6", "libQt6Pdf.so.6",   # and its link
        "libstdc++.so.6", "libfreetype.so.6",         # every Linux has them
        "libpng16.so.16",                             # only cairo/freetype needed it
    }
    assert "GTK 3" in gone["PySide6/Qt/plugins/platformthemes/libqgtk3.so"]
    assert gone["libstdc++.so.6"] == cl.ON_EVERY_LINUX
    assert "libqgtk3.so" in gone["libgtk-3.so.0"]
    kept_names = [d for d, _s, _k in kept]
    # glib stays (Qt needs it), so do a library nobody links (loaded at run
    # time) and the extension modules; the order is kept
    assert kept_names == [d for d, _s, _k in toc if d not in gone]
    assert "libglib-2.0.so.0" in kept_names and "libunused.so.1" in kept_names


def test_the_links_to_what_is_left_out_go_too():
    """PyInstaller files the links of the top folder under the data files:
    those to a library left out go (also a link to such a link), the
    others and every other data file stay."""
    datas = [
        ("libQt6Pdf.so.6", "PySide6/Qt/lib/libQt6Pdf.so.6", "SYMLINK"),
        ("libQt6Gui.so.6", "PySide6/Qt/lib/libQt6Gui.so.6", "SYMLINK"),
        ("pdf.so", "libQt6Pdf.so.6", "SYMLINK"),
        ("PySide6/Qt/lib/libQt6Pdf.so", "libQt6Pdf.so.6", "SYMLINK"),
        ("PySide6/Qt/lib/libQt6Gui.so", "libQt6Gui.so.6", "SYMLINK"),
        ("licenses/README.txt", "s/README.txt", "DATA"),
    ]
    kept, out = cl.drop_links(datas, ["PySide6/Qt/lib/libQt6Pdf.so.6"])
    assert [d for d, _w in out] == ["PySide6/Qt/lib/libQt6Pdf.so", "libQt6Pdf.so.6", "pdf.so"]
    assert dict(out)["libQt6Pdf.so.6"] == "a link to PySide6/Qt/lib/libQt6Pdf.so.6"
    assert kept == [datas[1], datas[4], datas[5]]
    assert cl.drop_links(datas, []) == (datas, [])


def test_the_spec_drops_the_links_to_what_is_left_out():
    spec = _read(os.path.join(PACKAGING, "plotspe.spec"))
    assert "_an.datas, _out = collect_licenses.drop_links(_an.datas, _gone)" in spec
    assert spec.index("collect_licenses.drop_links(") > spec.index("collect_licenses.trim(")


def test_trim_on_windows_and_macos():
    toc = [("PySide6/plugins/imageformats/qpdf.dll", "s/qpdf.dll", "BINARY"),
           ("PySide6/plugins/platforminputcontexts/QtVirtualKeyboardPlugin.dll",
            "s/vk.dll", "BINARY"),
           ("PySide6/Qt6Pdf.dll", "s/Qt6Pdf.dll", "BINARY"),
           ("PySide6/Qt6Gui.dll", "s/Qt6Gui.dll", "BINARY"),
           ("PySide6/plugins/imageformats/qsvg.dll", "s/qsvg.dll", "BINARY"),
           ("libstdc++.so.6", "s/libstdc++.so.6", "BINARY")]
    imports = _imports({"s/qpdf.dll": ["QT6PDF.DLL", "Qt6Gui.dll"], "s/vk.dll": [],
                        "s/qsvg.dll": ["qt6gui.dll"],
                        "s/Qt6Pdf.dll": ["Qt6Gui.dll"], "s/Qt6Gui.dll": [],
                        "s/libstdc++.so.6": []})
    kept, out = cl.trim(toc, imports, system="win32")
    assert [d for d, _w in out] == ["PySide6/Qt6Pdf.dll",
                                    "PySide6/plugins/imageformats/qpdf.dll",
                                    "PySide6/plugins/platforminputcontexts/QtVirtualKeyboardPlugin.dll"]
    assert ("libstdc++.so.6", "s/libstdc++.so.6", "BINARY") in kept   # only Linux
    kept, out = cl.trim([("PySide6/Qt/plugins/imageformats/libqpdf.dylib", "s", "BINARY")],
                        _imports({"s": []}), system="darwin")
    assert kept == [] and len(out) == 1


def test_trim_keeps_what_an_unreadable_file_may_need():
    toc = [("PySide6/Qt/plugins/imageformats/libqpdf.so", "s/qpdf", "BINARY"),
           ("libQt6Pdf.so.6", "s/pdf", "BINARY"),
           ("libodd.so", "s/odd", "BINARY")]

    def imports(source):
        if source == "s/odd":
            raise OSError("cannot read")
        return {"s/qpdf": ["libQt6Pdf.so.6"], "s/pdf": []}[source]
    kept, out = cl.trim(toc, imports, system="linux")
    assert [d for d, _w in out] == ["PySide6/Qt/plugins/imageformats/libqpdf.so"]


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="ELF files on Linux")
def test_elf_needed_reads_the_linked_libraries(tmp_path):
    import numpy
    folder = os.path.join(os.path.dirname(numpy.__file__), "_core")
    ext = [n for n in os.listdir(folder) if n.startswith("_multiarray_umath")][0]
    needed = cl.elf_needed(os.path.join(folder, ext))
    assert "libc.so.6" in needed
    assert all(n and "/" not in n for n in needed)
    text = tmp_path / "x.txt"
    text.write_text("no ELF", encoding="utf-8")
    assert cl.elf_needed(str(text)) == []


# --- A055: whose library is it? ----------------------------------------------------

def _fake_run(table):
    calls = []

    def run(args):
        calls.append(args)
        return table.get(tuple(args))
    run.calls = calls
    return run


def test_dpkg_finds_the_package_and_its_copyright(tmp_path):
    doc = tmp_path / "doc" / "libgtk-3-0"
    doc.mkdir(parents=True)
    (doc / "copyright").write_text(
        "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n\n"
        "Files: *\nCopyright: someone\nLicense: LGPL-2.1+\n\n"
        "Files: gdk/*\nLicense: LGPL-2.1+\n\nFiles: x/*\nLicense: Expat\n",
        encoding="utf-8")
    fmt = "${Package}\t${Version}\t${source:Package}\t${source:Version}\n"
    run = _fake_run({
        # merged /usr: dpkg knows the file under /usr/lib only
        ("dpkg-query", "-S", "/usr/lib/x86_64-linux-gnu/libgtk-3.so.0"):
            "diversion by foo from: /usr/lib/x\n"
            "libgtk-3-0:amd64: /usr/lib/x86_64-linux-gnu/libgtk-3.so.0\n",
        ("dpkg-query", "-W", "-f", fmt, "libgtk-3-0:amd64"):
            "libgtk-3-0\t3.24.33-1ubuntu2\tgtk+3.0\t3.24.33-1ubuntu2\n",
    })
    found = cl.dpkg_owner("/lib/x86_64-linux-gnu/libgtk-3.so.0", run=run,
                          doc_root=str(tmp_path / "doc"),
                          distribution="Ubuntu 22.04.5 LTS")
    assert (found.name, found.version) == ("libgtk-3-0", "3.24.33-1ubuntu2")
    assert found.source == "gtk+3.0 3.24.33-1ubuntu2"
    assert found.files == [str(doc / "copyright")]
    assert found.license == "LGPL-2.1+, Expat"
    assert found.distribution == "Ubuntu 22.04.5 LTS"
    assert cl.dpkg_owner("/opt/own/libx.so", run=_fake_run({})) is None


def test_rpm_finds_the_package_and_its_licence_files(tmp_path):
    licence = tmp_path / "COPYING"
    licence.write_text("lgpl", encoding="utf-8")
    run = _fake_run({
        ("rpm", "-qf", "--qf",
         "%{NAME}\t%{VERSION}-%{RELEASE}\t%{SOURCERPM}\t%{LICENSE}\n",
         "/usr/lib64/libglib-2.0.so.0"):
            "glib2\t2.80.4-1.fc41\tglib2-2.80.4-1.fc41.src.rpm\tLGPL-2.1-or-later\n",
        ("rpm", "-qL", "glib2"): "%s\n/usr/share/licenses/glib2/missing\n" % licence,
    })
    found = cl.rpm_owner("/usr/lib64/libglib-2.0.so.0", run=run, distribution="Fedora")
    assert (found.name, found.version, found.license) == (
        "glib2", "2.80.4-1.fc41", "LGPL-2.1-or-later")
    assert found.source == "glib2-2.80.4-1.fc41.src.rpm"
    assert found.files == [str(licence)]


def test_homebrew_finds_the_formula(tmp_path):
    cellar = tmp_path / "Cellar" / "libpng" / "1.6.43"
    (cellar / "lib").mkdir(parents=True)
    (cellar / "LICENSE").write_text("png", encoding="utf-8")
    (cellar / "README").write_text("r", encoding="utf-8")
    lib = cellar / "lib" / "libpng16.16.dylib"
    lib.write_bytes(b"\xcf\xfa\xed\xfe")
    found = cl.homebrew_owner(str(lib))
    assert (found.name, found.version) == ("libpng", "1.6.43")
    assert found.files == [os.path.join(os.path.realpath(str(cellar)), "LICENSE")]
    assert cl.homebrew_owner(str(tmp_path / "elsewhere.dylib")) is None


def test_package_owner_asks_dpkg_then_rpm(tmp_path):
    release = tmp_path / "os-release"
    release.write_text('NAME="X"\nPRETTY_NAME="Ubuntu 22.04.5 LTS"\n', encoding="utf-8")
    assert cl.distribution_name(str(release)) == "Ubuntu 22.04.5 LTS"
    run = _fake_run({})
    assert cl.package_owner("/lib/libx.so", system="linux", run=run,
                            which=lambda n: "/usr/bin/" + n,
                            os_release=str(release)) is None
    asked = [c[0] for c in run.calls]
    assert "dpkg-query" in asked and "rpm" in asked
    assert asked.index("dpkg-query") < asked.index("rpm")
    run = _fake_run({})
    cl.package_owner("/lib/libx.so", system="linux", run=run, which=lambda n: None)
    assert run.calls == []
    assert cl.package_owner("C:/x/y.dll", system="win32", run=run) is None


def _site_dist(site, name, files):
    """A distribution whose RECORD lists *files* (created) in *site*."""
    for rel in files:
        path = os.path.join(str(site), *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"\x7fELF")
    make_dist(site, name, headers=[("License", "MIT")], licenses={"LICENSE": "m"},
              info_files={"RECORD": "".join("%s,,\n" % r for r in files)})


def _package(tmp_path, name="libfoo1", version="1.0-1"):
    copyright_file = tmp_path / ("copyright-" + name)
    copyright_file.write_text("foo copyright", encoding="utf-8")
    return cl.SystemPackage(name, version, [str(copyright_file)], "LGPL-2.1+",
                            "foo " + version, "Ubuntu 22.04.5 LTS")


def test_every_library_is_assigned_and_system_licences_copied(site, tmp_path):
    _site_dist(site, "wheelpkg", ["wheelpkg/_ext.so", "wheelpkg.libs/libbundled.so.1"])
    python = tmp_path / "LICENSE.txt"
    python.write_text("psf", encoding="utf-8")
    entries, _w, out = _collect(site, tmp_path, ["wheelpkg"],
                                extra=[("Python", str(python), "PSF-2.0", "3.12.4")])
    stdlib = tmp_path / "py" / "lib-dynload"
    stdlib.mkdir(parents=True)
    (stdlib / "_ssl.so").write_bytes(b"\x7fELF")
    system_lib = tmp_path / "usr" / "libfoo.so.1"
    system_lib.parent.mkdir()
    system_lib.write_bytes(b"\x7fELF")
    other_lib = tmp_path / "usr" / "libfoo-extra.so.1"
    other_lib.write_bytes(b"\x7fELF")
    package = _package(tmp_path)
    asked = []

    def owner(path):
        asked.append(path)
        return package
    binaries = [
        ("wheelpkg/_ext.so", str(site / "wheelpkg" / "_ext.so"), "EXTENSION"),
        ("wheelpkg.libs/libbundled.so.1", str(site / "wheelpkg.libs" / "libbundled.so.1"), "BINARY"),
        ("libbundled.so.1", "wheelpkg.libs/libbundled.so.1", "SYMLINK"),
        ("python3.12/lib-dynload/_ssl.so", str(stdlib / "_ssl.so"), "EXTENSION"),
        ("libfoo.so.1", str(system_lib), "BINARY"),
        ("libfoo-extra.so.1", str(other_lib), "BINARY"),
    ]
    entries = cl.collect_binaries(binaries, str(tmp_path / "out"), entries,
                                  programs=["plotSPE"], python_dirs=[str(tmp_path / "py")],
                                  owner=owner, system="linux")
    by_name = {e.name: e for e in entries}
    assert sorted(by_name["wheelpkg"].libraries) == ["wheelpkg.libs/libbundled.so.1",
                                                     "wheelpkg/_ext.so"]
    assert by_name["Python"].libraries == ["python3.12/lib-dynload/_ssl.so"]
    foo = by_name["libfoo1"]
    assert foo.system and foo.libraries == ["libfoo.so.1", "libfoo-extra.so.1"]
    assert foo.files == ["system/libfoo1-1.0-1/copyright-libfoo1"]
    assert _read(out / "system" / "libfoo1-1.0-1" / "copyright-libfoo1") == "foo copyright"
    assert asked == [str(system_lib), str(other_lib)]          # only those
    assert by_name["plotSPE programs"].libraries == ["plotSPE"]
    readme = _read(out / "README.txt")
    assert "Libraries of the build system" in readme
    assert readme.index("Libraries of the build system") < readme.index("libfoo1 1.0-1")
    assert ("Package: libfoo1 1.0-1 (Ubuntu 22.04.5 LTS, source package foo 1.0-1)"
            in readme)
    assert "Licence: LGPL-2.1+" in readme
    assert "Libraries: libfoo-extra.so.1\n           libfoo.so.1\n" in readme
    assert set(cl.listed_libraries(str(out / "README.txt"))) == {
        "wheelpkg.libs/libbundled.so.1", "wheelpkg/_ext.so",
        "python3.12/lib-dynload/_ssl.so", "libfoo.so.1", "libfoo-extra.so.1", "plotSPE"}


def test_a_library_of_no_package_stops_the_build(site, tmp_path):
    lib = tmp_path / "libown.so"
    lib.write_bytes(b"\x7fELF")
    with pytest.raises(cl.LicenseMissing) as caught:
        cl.collect_binaries([("libown.so", str(lib), "BINARY")], str(tmp_path / "out"),
                            [], python_dirs=[], owner=lambda p: None, system="linux")
    assert caught.value.name == "libown.so"
    assert "no system package" in str(caught.value)


def test_a_package_without_licence_file_stops_the_build(tmp_path):
    lib = tmp_path / "libx.so"
    lib.write_bytes(b"\x7fELF")
    bare = cl.SystemPackage("libx1", "2", [], "", "x 2", "Ubuntu")
    with pytest.raises(cl.LicenseMissing) as caught:
        cl.collect_binaries([("libx.so", str(lib), "BINARY")], str(tmp_path / "out"),
                            [], python_dirs=[], owner=lambda p: bare, system="linux")
    assert "libx1 2 has no licence" in str(caught.value)


def test_a_library_in_site_packages_is_no_part_of_python(tmp_path):
    lib = tmp_path / "venv" / "site-packages" / "x" / "_x.so"
    lib.parent.mkdir(parents=True)
    lib.write_bytes(b"\x7fELF")
    python = cl.Entry("Python", "3.12", "PSF-2.0", "Python-3.12", files=["x"])
    with pytest.raises(cl.LicenseMissing):
        cl.collect_binaries([("x/_x.so", str(lib), "EXTENSION")], str(tmp_path / "out"),
                            [python], python_dirs=[str(tmp_path / "venv")],
                            owner=lambda p: None, system="linux")


def test_windows_runtime_and_python_dlls(tmp_path):
    prefix = tmp_path / "Python312"
    (prefix / "DLLs").mkdir(parents=True)
    for name in ("python312.dll", "vcruntime140.dll", "DLLs/libcrypto-3.dll"):
        (prefix / name).write_bytes(b"MZ")
    system32 = tmp_path / "System32"
    system32.mkdir()
    (system32 / "MSVCP140.dll").write_bytes(b"MZ")
    (system32 / "other.dll").write_bytes(b"MZ")
    python = cl.Entry("Python", "3.12", "PSF-2.0", "Python-3.12", files=["x"])
    binaries = [("python312.dll", str(prefix / "python312.dll"), "BINARY"),
                ("vcruntime140.dll", str(prefix / "vcruntime140.dll"), "BINARY"),
                ("libcrypto-3.dll", str(prefix / "DLLs" / "libcrypto-3.dll"), "BINARY"),
                ("msvcp140.dll", str(system32 / "MSVCP140.dll"), "BINARY")]
    entries = cl.collect_binaries(binaries, str(tmp_path / "out"), [python],
                                  programs=["plotSPE.exe", "plotspe-cli.exe"],
                                  python_dirs=[str(prefix)], system="win32",
                                  owner=lambda p: None)
    by_name = {e.name: e for e in entries}
    # the Python installation brings its runtime and DLLs (its licence covers them)
    assert sorted(by_name["Python"].libraries) == ["libcrypto-3.dll", "python312.dll",
                                                   "vcruntime140.dll"]
    assert by_name[cl.MSVC_GROUP].libraries == ["msvcp140.dll"]
    assert "Distributable Code" in by_name[cl.MSVC_GROUP].note
    with pytest.raises(cl.LicenseMissing):
        cl.collect_binaries([("other.dll", str(system32 / "other.dll"), "BINARY")],
                            str(tmp_path / "out"), [python], python_dirs=[str(prefix)],
                            system="win32", owner=lambda p: None)


def test_macos_system_libraries_and_homebrew(tmp_path):
    cellar = tmp_path / "Cellar" / "libpng" / "1.6.43"
    (cellar / "lib").mkdir(parents=True)
    (cellar / "LICENSE").write_text("png", encoding="utf-8")
    lib = cellar / "lib" / "libpng16.16.dylib"
    lib.write_bytes(b"\xcf\xfa\xed\xfe")
    entries = cl.collect_binaries(
        [("libpng16.16.dylib", str(lib), "BINARY"),
         ("libSystem.B.dylib", "/usr/lib/libSystem.B.dylib", "BINARY")],
        str(tmp_path / "out"), [], python_dirs=[], system="darwin",
        owner=cl.homebrew_owner)
    by_name = {e.name: e for e in entries}
    assert by_name["libpng"].files == ["system/libpng-1.6.43/LICENSE"]
    assert by_name[cl.MACOS_GROUP].libraries == ["libSystem.B.dylib"]


def test_the_bundled_distributions_are_found(site, tmp_path):
    _site_dist(site, "optional", ["optional/__init__.py", "optional/_c.so"])
    _site_dist(site, "other", ["other/x.py"])
    files = [str(site / "optional" / "_c.so"), str(site / "optional" / "__init__.py"),
             "relative/name.py", str(tmp_path / "elsewhere.py")]
    assert cl.distributions_of(files, path=[str(site)]) == ["optional"]


# --- A055: checking a built program folder -----------------------------------------

def _program_folder(tmp_path, listed):
    dist = tmp_path / "dist" / "plotSPE"
    internal = dist / "_internal"
    (internal / "licenses").mkdir(parents=True)
    (internal / "sub").mkdir()
    (internal / "gnuplot" / "bin").mkdir(parents=True)
    (dist / "plotSPE").write_bytes(b"\x7fELF prog")
    (internal / "libfoo.so.1").write_bytes(b"\x7fELF lib")
    (internal / "sub" / "_ext.so").write_bytes(b"\x7fELF ext")
    (internal / "sub" / "data.txt").write_text("text", encoding="utf-8")
    (internal / "gnuplot" / "bin" / "gnuplot.exe").write_bytes(b"MZ exe")
    (internal / "lib.dylib").write_bytes(b"\xcf\xfa\xed\xfe")
    (internal / "notes.dll").write_text("MZ but text named dll", encoding="utf-8")
    os.symlink(os.path.join("sub", "_ext.so"), str(internal / "_ext.so"))
    entries = [cl.Entry("x", "1", "MIT", libraries=list(listed))]
    cl.write_readme(str(internal / "licenses" / "README.txt"), entries)
    return dist


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_check_bundle_names_every_unassigned_binary(tmp_path):
    dist = _program_folder(tmp_path, ["libfoo.so.1", "plotSPE", "gnuplot/"])
    assert cl.check_bundle(str(dist)) == ["lib.dylib", "notes.dll", "sub/_ext.so"]
    dist = _program_folder(tmp_path / "2", ["libfoo.so.1", "plotSPE", "gnuplot/",
                                            "sub/_ext.so", "lib.dylib", "notes.dll"])
    assert cl.check_bundle(str(dist)) == []
    assert cl.main(["--check", str(dist)]) == 0
    dist = _program_folder(tmp_path / "3", ["libfoo.so.1"])
    assert cl.main(["--check", str(dist)]) == 1


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_check_finds_links_to_nothing(tmp_path, capsys):
    dist = _program_folder(tmp_path, ["libfoo.so.1", "plotSPE", "gnuplot/",
                                      "sub/_ext.so", "lib.dylib", "notes.dll"])
    assert cl.dead_links(str(dist)) == []
    os.symlink(os.path.join("PySide6", "Qt", "lib", "libQt6Pdf.so.6"),
               str(dist / "_internal" / "libQt6Pdf.so.6"))
    os.symlink("gone", str(dist / "_internal" / "sub" / "olddir"))
    assert cl.dead_links(str(dist)) == [
        ("_internal/libQt6Pdf.so.6", os.path.join("PySide6", "Qt", "lib", "libQt6Pdf.so.6")),
        ("_internal/sub/olddir", "gone")]
    capsys.readouterr()
    assert cl.main(["--check", str(dist)]) == 1
    err = capsys.readouterr().err
    assert "A LINK TO NOTHING: _internal/libQt6Pdf.so.6 -> " in err
    assert "NOT IN" not in err


def test_check_bundle_needs_the_readme(tmp_path):
    with pytest.raises(FileNotFoundError):
        cl.check_bundle(str(tmp_path))


def test_the_build_scripts_check_the_package():
    sh = _read(os.path.join(PACKAGING, "build.sh"))
    bat = _read(os.path.join(PACKAGING, "build.bat"))
    assert sh.index("python packaging/collect_licenses.py --check dist/plotSPE") > \
        sh.index("PyInstaller")
    assert "python packaging\\collect_licenses.py --check dist\\plotSPE" in bat


def test_notice_names_the_sources_of_the_system_libraries():
    notice = _read(os.path.join(REPO, "NOTICE"))
    assert "licenses/system/" in notice
    assert "qt-third-party.txt" in notice
    assert "source package" in notice
