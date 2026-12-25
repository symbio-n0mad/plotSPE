"""Tests for dropping .spe files onto the app (the 'Spectra' area).

Dropping spectrum files onto the window adds them to the list; non-.spe files
and other drags are ignored."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class _FakeDrop:
    """Minimal stand-in for a QDropEvent carrying a QMimeData."""

    def __init__(self, mime):
        self._mime = mime
        self.accepted = False
        self.ignored = False

    def mimeData(self):
        return self._mime

    def acceptProposedAction(self):
        self.accepted = True

    def ignore(self):
        self.ignored = True


def _mime(paths):
    from PySide6.QtCore import QMimeData, QUrl
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(p) for p in paths])
    return m


def _win(qapp):
    from plotspe.gui_modern.app import ModernWindow
    from plotspe.gui_modern.state import GuiState
    import plotSPE as P
    return ModernWindow(GuiState(rows=[], settings=dict(P.EXTRA_CONFIG[0])))


def test_window_accepts_drops(qapp):
    assert _win(qapp).acceptDrops() is True


def test_drop_spe_files_adds_rows(qapp):
    win = _win(qapp)
    f1 = os.path.abspath("tests/fixtures/mini.spe")
    f2 = os.path.abspath("tests/fixtures/mini2.spe")
    ev = _FakeDrop(_mime([f1, f2]))
    win.dropEvent(ev)
    win._commit_state()
    assert ev.accepted and not ev.ignored
    assert [r.file_path for r in win.state.rows] == [f1, f2]


def _unnormal(path):
    """*path* spelled the way Qt or a user might hand it in: forward slashes
    (Qt on Windows) plus a redundant ``sub/..`` and a doubled separator."""
    d, name = os.path.split(path)
    return d.replace("\\", "/") + "//sub/../" + name


def test_normalize_spectrum_path_rules():
    from plotspe.gui_modern.state import normalize_spectrum_path
    assert normalize_spectrum_path("a//b/../c.spe") == os.path.join("a", "c.spe")
    assert normalize_spectrum_path("C:/x/y.Spe") == os.sep.join(["C:", "x", "y.Spe"])
    canonical = os.path.join(os.path.abspath(os.sep), "home", "u", "a.spe")
    assert normalize_spectrum_path(canonical) == canonical  # POSIX: untouched
    assert normalize_spectrum_path("") == ""
    assert normalize_spectrum_path("   ") == "   "


def test_added_paths_are_normalized_rows_and_recent_files(qapp):
    """Drop / dialog / recent-files all add through _add_spectrum_path; the
    row AND the recent-files entry carry the normalized path."""
    from plotspe.gui_modern import config_bridge
    win = _win(qapp)
    f1 = os.path.abspath("tests/fixtures/mini.spe")
    win._add_spectrum_path(_unnormal(f1))
    assert [r.file_path for r in win.state.rows] == [f1]
    assert config_bridge.get_recent_files()[0] == f1


def test_recent_files_hold_each_file_once():
    """Old stores hold unnormalized spellings (on Windows ``C:/…`` from Qt);
    adding the normalized path must not leave a second entry behind."""
    from plotspe.gui_modern import config_bridge
    f1 = os.path.abspath("tests/fixtures/mini.spe")
    f2 = os.path.abspath("tests/fixtures/mini2.spe")
    config_bridge._write_store({"recent_files": [_unnormal(f1), f2]})
    config_bridge.add_recent_files([f1])
    assert config_bridge.get_recent_files() == [f1, f2]
    # a new unnormalized spelling is stored normalized, still once
    config_bridge.add_recent_files([_unnormal(f2)])
    assert config_bridge.get_recent_files() == [f2, f1]
    # same file in another letter case: one entry where the OS folds case
    config_bridge.add_recent_files([f1.upper()])
    folds = os.path.normcase(f1.upper()) == os.path.normcase(f1)
    assert len(config_bridge.get_recent_files()) == (2 if folds else 3)


def test_hand_typed_path_is_normalized(qapp):
    from plotspe.gui_modern.state import SpectrumRow
    win = _win(qapp)
    win.table.add_row(SpectrumRow())
    cell = win.table.table.cellWidget(0, 1)
    f2 = os.path.abspath("tests/fixtures/mini2.spe")
    cell.set_path(_unnormal(f2))
    assert cell.path() == f2
    assert [r.file_path for r in win.state.rows] == [f2]


def test_rows_from_command_line_or_config_are_normalized(qapp):
    """Rows the window starts with (command line, loaded config/session)."""
    from plotspe.gui_modern.app import ModernWindow
    from plotspe.gui_modern.state import GuiState, SpectrumRow
    import plotSPE as P
    f1 = os.path.abspath("tests/fixtures/mini.spe")
    win = ModernWindow(GuiState(rows=[SpectrumRow(file_path=_unnormal(f1))],
                                settings=dict(P.EXTRA_CONFIG[0])))
    assert [r.file_path for r in win.state.rows] == [f1]


def test_drop_ignores_non_spe(qapp, tmp_path):
    win = _win(qapp)
    other = tmp_path / "notes.txt"
    other.write_text("x")
    ev = _FakeDrop(_mime([str(other)]))
    win.dropEvent(ev)
    win._commit_state()
    assert ev.ignored
    assert win.state.rows == []


def test_spe_paths_from_mime_is_case_blind(qapp):
    from plotspe.gui_modern.app import _spe_paths_from_mime
    paths = _spe_paths_from_mime(_mime(["/a/X.SPE", "/b/y.Sep", "/c/z.txt"]))
    assert paths == ["/a/X.SPE", "/b/y.Sep"]
