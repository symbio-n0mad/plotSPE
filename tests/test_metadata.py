"""Tests for 'Show metadata': all OS-provided fields + the modern dialog again
showing the per-file metadata (it had regressed to summary numbers only)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from plotspe.core.fsutil import get_file_metadata_string


def test_os_metadata_has_all_fields(tmp_path):
    f = tmp_path / "sample.spe"
    f.write_text("hello")
    out = get_file_metadata_string(str(f))
    # the classic set is kept verbatim...
    for label in ("File:", "Size:", "Creation Time:", "Last Modification Time:",
                  "Last Access Time:"):
        assert label in out
    # ...and the rest of what the OS exposes is now added too
    for label in ("Permissions:", "Owner:", "Group:", "Inode:",
                  "Device:", "Hard links:"):
        assert label in out
    # the value block is multi-line (one field per line), not a single line
    assert out.count("\n") >= 6


def test_os_metadata_survives_missing_owner_names(tmp_path):
    # must not raise even if pwd/grp lookups fail — just numeric fallback
    f = tmp_path / "x.spe"
    f.write_text("data")
    assert "Owner:" in get_file_metadata_string(str(f))


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_metadata_dialog_shows_per_file_metadata(qapp):
    """Regression: the modern 'Show metadata' dialog must display the full
    per-file metadata (combined_string), not just the summary numbers."""
    from PySide6.QtWidgets import QTextEdit
    from plotspe.gui_modern.app import ModernWindow
    from plotspe.gui_modern.state import GuiState
    import plotSPE as P

    win = ModernWindow(GuiState(rows=[], settings=dict(P.EXTRA_CONFIG[0])))
    captured = {}
    win._exec_dialog = lambda dlg: captured.setdefault("dlg", dlg)

    marker = "File: /some/where/spectrum.Spe\nPermissions: -rw-r--r--"
    report = {"combined_string": marker + "\n", "output_name": "Output.txt"}
    win._show_metadata_dialog(report, "All counts together: 42")

    edit = captured["dlg"].findChild(QTextEdit)
    text = edit.toPlainText()
    assert "Permissions:" in text            # per-file metadata is shown
    assert "spectrum.Spe" in text
    assert "All counts together: 42" in text  # summary still present
