"""A043 — plotSPE is released under GPL-3.0-or-later.

* `LICENSE` is the full text of the GNU GPL version 3, `NOTICE` carries the
  copyright line and the MIT notice of the third-party code (pyGnuplot);
* the head of `plotSPE.py` is the standard GPL notice ("either version 3 of
  the License, or (at your option) any later version"), no MIT text left;
* `pyproject.toml`, `plotspe.__license__`, README, Help > About (en/de) and
  the handbook's `conf.py` name GPL-3.0-or-later;
* "MIT" appears only in NOTICE and on the lines crediting pyGnuplot;
* copyright lines name only "Sebastian" - the family name appears nowhere
  (checked with the exporter's helper, which is a development tool and not
  part of the published tree; there the export has checked it already).
"""
import ast
import os
import re
import sys

import pytest

import plotspe

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPDX = "GPL-3.0-or-later"


def _read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


def test_licence_file_is_the_gpl3():
    text = _read("LICENSE")
    head = [ln.strip() for ln in text.splitlines()[:2]]
    assert head == ["GNU GENERAL PUBLIC LICENSE", "Version 3, 29 June 2007"]
    assert "TERMS AND CONDITIONS" in text
    assert "END OF TERMS AND CONDITIONS" in text
    assert "How to Apply These Terms to Your New Programs" in text
    assert len(text) > 30000                     # the full text, not a stub


def test_notice_names_the_copyright_and_the_pygnuplot_licence():
    text = _read("NOTICE")
    assert "Copyright (C) 2024 Sebastian\n" in text
    assert SPDX in text and "LICENSE" in text
    assert "Ben Schneider" in text and "pyGnuplot" in text
    assert "MIT License" in text
    assert "Permission is hereby granted, free of charge" in text
    assert "plotspe/core/gnuplot_backend.py" in text
    assert os.path.isfile(os.path.join(REPO, "plotspe", "core",
                                       "gnuplot_backend.py"))


def test_head_of_plotspe_py_is_the_gpl_notice():
    lines = _read("plotSPE.py").splitlines()
    head = "\n".join(lines[:25])
    assert lines[1] == "# Copyright (C) 2024 Sebastian"
    flat = " ".join(ln.lstrip("# ").strip() for ln in lines[:25])
    assert ("either version 3 of the License, or (at your option) any "
            "later version") in flat
    assert "GNU General Public License" in flat and "WITHOUT ANY WARRANTY" in flat
    assert "SPDX-License-Identifier: GPL-3.0-or-later" in head
    assert "pyGnuplot" in head and "NOTICE" in head
    whole = _read("plotSPE.py")
    assert "Permission is hereby granted" not in whole
    assert "MIT Lizenz" not in whole


def _pyproject():
    if sys.version_info >= (3, 11):
        import tomllib
    else:                                         # pragma: no cover
        tomllib = pytest.importorskip("tomli")
    with open(os.path.join(REPO, "pyproject.toml"), "rb") as f:
        return tomllib.load(f)


def test_pyproject_package_and_readme_name_the_gpl():
    data = _pyproject()
    project = data["project"]
    assert project["license"] == SPDX
    assert set(project["license-files"]) == {"LICENSE", "NOTICE"}
    # PEP 639: an SPDX expression and licence classifiers do not go together
    assert not [c for c in project.get("classifiers", [])
                if c.startswith("License ::")]
    assert plotspe.__license__ == SPDX and plotspe.__author__ == "Sebastian"
    readme = _read("README.md")
    assert "## License" in readme and SPDX in readme
    assert "[LICENSE](LICENSE)" in readme and "[NOTICE](NOTICE)" in readme
    assert "Author: Sebastian (MIT)" not in readme


def test_handbook_copyright_names_the_gpl():
    tree = ast.parse(_read("docs", "handbuch", "conf.py"))
    values = {t.id: node.value.value for node in tree.body
              if isinstance(node, ast.Assign)
              for t in node.targets if isinstance(t, ast.Name)
              and isinstance(node.value, ast.Constant)}
    assert values["author"] == "Sebastian"
    assert SPDX in values["copyright"] and "Sebastian" in values["copyright"]
    assert "MIT" not in values["copyright"]


@pytest.mark.parametrize("language, words", [
    ("en", ("License: GPL-3.0-or-later", "Author: Sebastian",
            "GNU GPL, version 3 or later", "NO WARRANTY")),
    ("de", ("Lizenz: GPL-3.0-or-later", "Autor: Sebastian",
            "GNU GPL, Version 3 oder später", "GEWÄHRLEISTUNG")),
])
def test_about_names_the_gpl_and_no_warranty(monkeypatch, language, words):
    from plotspe import i18n
    from plotspe.core import gnuplot_backend
    from plotspe.gui_modern import app
    monkeypatch.setattr(gnuplot_backend, "gnuplot_version",
                        lambda *a, **k: "gnuplot 9.9")
    i18n.set_language(language)
    try:
        text = app.ModernWindow._about_html(None)
    finally:
        i18n.set_language("en")
    for word in words:
        assert word in text
    assert "MIT License" not in text
    # MIT only for the third-party line (pyGnuplot)
    for para in re.findall(r"<p>(.*?)</p>", text, re.S):
        if "MIT" in para:
            assert "pyGnuplot" in para


#: the published files that are not tests (tests may name "MIT" to check
#: its absence); NOTICE is the one place for the MIT text
_SOURCES = ("plotSPE.py", "plotspe", "packaging", "README.md",
            "pyproject.toml", "conftest.py", "requirements.txt",
            "requirements-docs.txt", "tools/regression", "docs/handbuch",
            "docs/user-guide.md", "docs/user-guide.de.md",
            "docs/DEVGUIDE.md", "docs/CODE_MAP.md", "docs/CONVENTIONS.md")
_TEXT = (".py", ".md", ".txt", ".toml", ".spec", ".sh", ".bat", ".json")
_THIRD_PARTY_TEXTS = os.path.join(REPO, "packaging", "licenses")


def _source_files():
    for entry in _SOURCES:
        path = os.path.join(REPO, *entry.split("/"))
        if os.path.isfile(path):
            yield path
            continue
        for folder, dirs, files in os.walk(path):
            # packaging/licenses/ holds the third-party licence texts word for
            # word (A054/A055): other projects' licences, not a claim of ours
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "_build")
                       and os.path.join(folder, d) != _THIRD_PARTY_TEXTS]
            for name in files:
                if name.lower().endswith(_TEXT):
                    yield os.path.join(folder, name)


def test_mit_only_in_notice_and_on_the_pygnuplot_lines():
    offending = []
    count = 0
    for path in _source_files():
        count += 1
        with open(path, encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                if re.search(r"\bMIT\b", line) and not (
                        "pyGnuplot" in line or "Ben Schneider" in line):
                    offending.append("%s:%d: %s" % (
                        os.path.relpath(path, REPO), number, line.strip()))
    assert count > 50                     # the walk really found the sources
    assert offending == []


def test_the_family_name_appears_nowhere():
    exporter = pytest.importorskip(
        "tools.export_public",
        reason="development tool, not in the published tree (the export "
               "checked the tree already)")
    assert exporter.family_name_hits_in_repo(REPO) == []
    # the check itself sees the name in its three spellings
    for variant in exporter.FAMILY_NAME_VARIANTS:
        assert exporter.has_family_name("x Sebastian %s x" % variant.title())
    assert not exporter.has_family_name("Sebastian")
