"""Tests for the live-preview robustness fixes (Windows 'Could not load preview
image'): the PNG-validity check, and the preview using the same bundled-aware
gnuplot as the rest of the app instead of a hard-coded PATH lookup."""

import os
import shutil

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe.gui_modern import plotting
from plotspe.core.gnuplot_backend import gnuplot_executable
from plotspe.gui_modern.state import GuiState, SpectrumRow


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_valid_png_rejects_empty_and_nonpng(tmp_path):
    empty = tmp_path / "empty.png"
    empty.write_bytes(b"")
    assert plotting._valid_png(str(empty)) is False

    notpng = tmp_path / "x.png"
    notpng.write_bytes(b"not a png at all")
    assert plotting._valid_png(str(notpng)) is False

    assert plotting._valid_png(str(tmp_path / "does_not_exist.png")) is False


def test_valid_png_accepts_real_png(tmp_path):
    png = tmp_path / "real.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
    assert plotting._valid_png(str(png)) is True


def test_preview_uses_bundled_aware_gnuplot():
    # the preview must resolve gnuplot the same way the backend does (bundled on
    # Windows via sys._MEIPASS, else PATH) — not a hard-coded "gnuplot"
    assert plotting._find_gnuplot() == gnuplot_executable()


# --------------------------------------------------------------------------- #
# Preview zoom/navigation keys (the "arrow keys no longer zoom, only +/-" fix)
# --------------------------------------------------------------------------- #
def test_nav_key_set_covers_arrows_and_plusminus():
    from PySide6.QtCore import Qt
    from plotspe.gui_modern.app import _PREVIEW_NAV_KEYS
    for k in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right,
              Qt.Key_Plus, Qt.Key_Minus):
        assert k in _PREVIEW_NAV_KEYS


def test_preview_label_claims_arrow_shortcut_override(qapp):
    from PySide6.QtCore import Qt, QEvent
    from PySide6.QtGui import QKeyEvent
    from plotspe.gui_modern.app import ModernWindow
    win = ModernWindow(GuiState(rows=[], settings=dict(P.EXTRA_CONFIG[0])))
    ev = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_Up, Qt.NoModifier)
    # accepting the ShortcutOverride is what makes macOS deliver the arrow key
    # to keyPressEvent (so the preview zoom sees it), instead of navigation
    assert win.preview_label.event(ev) is True
    assert ev.isAccepted()


def test_window_routes_navkey_when_preview_unfocused(qapp, monkeypatch):
    from PySide6.QtCore import Qt, QEvent
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication
    from plotspe.gui_modern.app import ModernWindow
    win = ModernWindow(GuiState(rows=[], settings=dict(P.EXTRA_CONFIG[0])))
    seen = {}
    monkeypatch.setattr(win, "_preview_key", lambda ev: seen.setdefault("k", ev.key()) or True)
    # no text field focused -> the window forwards the zoom key to the preview
    monkeypatch.setattr(QApplication, "focusWidget", staticmethod(lambda: None))
    win.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier))
    assert seen.get("k") == Qt.Key_Up


def test_window_does_not_route_navkey_in_text_field(qapp, monkeypatch):
    from PySide6.QtCore import Qt, QEvent
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication
    from plotspe.gui_modern.app import ModernWindow
    win = ModernWindow(GuiState(rows=[], settings=dict(P.EXTRA_CONFIG[0])))
    seen = {}
    monkeypatch.setattr(win, "_preview_key", lambda ev: seen.setdefault("k", ev.key()) or True)
    # a text field is focused -> '-'/arrows must type/select, not zoom
    monkeypatch.setattr(QApplication, "focusWidget", staticmethod(lambda: win.xlabel))
    win.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Minus, Qt.NoModifier))
    assert "k" not in seen


@pytest.mark.skipif(not shutil.which("gnuplot"), reason="preview render needs gnuplot")
def test_up_arrow_zooms_vertical_scale(qapp):
    from PySide6.QtCore import Qt, QEvent
    from PySide6.QtGui import QKeyEvent
    from plotspe.gui_modern.app import ModernWindow
    f1 = os.path.abspath("tests/fixtures/mini.spe")
    s = dict(P.EXTRA_CONFIG[0]); s["roicolor"] = "#ff0000"
    win = ModernWindow(GuiState(rows=[SpectrumRow(file_path=f1)], settings=s))
    win._refresh_preview()          # establishes the marker reference
    win.yr2.setText("")
    ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier)
    consumed = win._preview_key(ev)
    assert consumed and win.yr2.text() != ""   # vertical zoom applied
