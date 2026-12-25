"""Export > Convert .spe to .chn… (A022 Punkt 4), offscreen.

Uses the window fixture of ``test_chn_export`` (every question "Yes", the
message boxes collected in ``win.shown``). All files live in ``tmp_path``."""
import os
import shutil
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chn_bytes as cb  # noqa: E402
from test_chn_export import (  # noqa: E402,F401  (pytest fixtures)
    FIXTURES, _action_texts, qapp, win_for)

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "golden", "auto", "spe2chn")


def _bytes(path):
    with open(str(path), "rb") as f:
        return f.read()


def _menu_order(win):
    """The texts of the Export menu, in order (never QAction.menu())."""
    for menu in win._menus:
        texts = [a.text() for a in menu.actions()]
        if "Convert .chn to .spe…" in texts:
            return texts
    return []


def test_menu_item_sits_next_to_the_chn_item(win_for):
    win = win_for()
    texts = _menu_order(win)
    i = texts.index("Convert .chn to .spe…")
    assert texts[i + 1] == "Convert .spe to .chn…"


def test_convert_spe_menu_converts_the_picked_files(tmp_path, win_for, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    data = tmp_path / "Daten ä"
    data.mkdir()
    shutil.copyfile(os.path.join(FIXTURES, "mini2.spe"), str(data / "a.Spe"))
    shutil.copyfile(os.path.join(FIXTURES, "mini3.spe"), str(data / "b.spe"))
    (data / "b.chn").write_bytes(cb.chn_bytes([7] * 8))   # another measurement
    with open(str(data / "neg.spe"), "w", encoding="utf-8") as f:
        f.write("$MEAS_TIM:\n1 1\n$DATA:\n0 1\n5\n-2\n")
    picked = {}

    def fake_open(parent, title, start, flt, **kwargs):
        picked["title"], picked["filter"] = title, flt
        return [str(data / "a.Spe").replace("\\", "/"), str(data / "b.spe"),
                str(data / "neg.spe")], ""

    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(fake_open))
    win = win_for()
    win._act_convert_spe()
    assert picked["title"] == "Convert .spe to .chn"
    assert "*.spe" in picked["filter"].lower() and "*.chn" not in picked["filter"].lower()
    assert _bytes(data / "a.chn") == _bytes(os.path.join(GOLDEN, "mini2.chn"))
    assert _bytes(data / "b.chn") == cb.chn_bytes([7] * 8)
    assert not os.path.exists(str(data / "neg.chn"))
    (summary,) = win.shown
    assert summary.startswith("Converted: 1   Skipped: 0   Errors: 2")
    assert "a.Spe -> a.chn (not stored in a .chn: 1 ROI, presets (Live Time))" in summary
    assert "b.spe: b.chn already exists and holds another measurement" in summary
    assert "neg.spe: neg.spe: channel 1: negative count -2" in summary
    assert win.statusBar().currentMessage() == "Converted 1 .spe file"


def test_convert_spe_menu_cancelled_does_nothing(tmp_path, win_for, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        staticmethod(lambda *a, **k: ([], "")))
    win = win_for()
    win._act_convert_spe()
    assert win.shown == []
    assert "Convert .spe to .chn…" in _action_texts(win)


def test_auto_spe_to_chn_is_kept_in_the_window(win_for):
    win = win_for(automation_var="Auto spe-to-chn")
    assert win.state.get("automation_var") == "Auto spe-to-chn"
    win._commit_state()
    assert win.state.settings["automation_var"] == "Auto spe-to-chn"
