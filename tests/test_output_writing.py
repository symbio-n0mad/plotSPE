"""A010 punkte 6 und 7: Ausgabedateien verlustfrei und mit ehrlichen Fehlern.

- ``save_output_file`` (Add/Subtract/Rebin-``.spe``) schreibt in der
  Kodierung, mit der ``read_text_lines`` die Quelle gelesen hat: eine
  latin-1/cp1252-Kopfzeile kommt Byte für Byte so heraus, eine UTF-8-Kopfzeile
  mit Zeichen außerhalb cp1252 ebenso (vorher entschied die Locale: unter
  Windows brach "Δ" das Schreiben ab, unter macOS/Linux wurde latin-1 zu UTF-8).
- ``fsutil.write_to_file`` (CSV) schreibt UTF-8 und verschluckt keinen Fehler.
- Ein Schreibfehler ist eine ``fsutil.OutputError``, deren Text den absoluten
  Pfad nennt (wohin geschrieben werden sollte); GUI zeigt ihn als Fehler (kein
  "… done"), die Automatik gibt ihn aus; keine halbe Datei bleibt liegen.

Alles in ``tmp_path``; kein Fenster (offscreen), Dialoge gepatcht."""
import os
import shutil
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import plotSPE as P
from plotspe import automation
from plotspe.core import export, fsutil
from plotspe.core.fsutil import OutputError, read_text_lines
from plotspe.core.spe import parse_file
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


def _state(*paths, **settings):
    s = dict(DEFAULTS, outputname="res", roicolor="#ff0000", eff_var="1")
    s.update(settings)
    return GuiState(rows=[SpectrumRow(file_path=p, color="#0000ff") for p in paths],
                    settings=s)


def _head(data):
    """The bytes before the data block (line ends folded to LF)."""
    data = data.replace(b"\r\n", b"\n")
    return data[:data.index(b"$MEAS_TIM:")]


def _spe_with_remark(path, remark_bytes):
    """mini.spe with *remark_bytes* as its $SPEC_REM line."""
    data = _bytes(os.path.join(FIXTURES, "mini.spe")).replace(b"\r\n", b"\n")
    data = data.replace(b"DET# 1\n", remark_bytes + b"\n", 1)
    with open(path, "wb") as f:
        f.write(data)
    return str(path)


@pytest.fixture
def cwd(tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.chdir(out)
    return out


# --------------------------------------------------------------------------- #
# encoding: what read_text_lines read comes out again
# --------------------------------------------------------------------------- #
def test_latin1_round_trip_add_with_itself(tmp_path, cwd):
    """Pflichttest: mini_latin1.spe laden -> Add mit sich selbst -> die
    Kopfzeile mit Umlaut ist unverändert lesbar, Byte für Byte latin-1."""
    src = str(tmp_path / "mini_latin1.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini_latin1.spe"), src)
    name, temp, counts, live, real = driver.add_spectra(_state(src, src))
    P.save_output_file(name, temp, counts, live, real)
    out = _bytes(name)
    head_src = _head(_bytes(src))
    assert head_src.endswith(b"DET# 1 \xe4hnlich\n$DATE_MEA:\n01/01/2024 00:00:00\n")
    assert _head(out) == head_src.replace(
        b"\xe4hnlich\n", b"\xe4hnlich (summed spectrum)\n")   # latin-1, not UTF-8
    lines = [line.rstrip("\r\n") for line in read_text_lines(name)]
    assert lines[3] == "DET# 1 ähnlich (summed spectrum)"
    assert parse_file(name)[9] == [str(2 * c) for c in range(1, 9)]


@pytest.mark.parametrize("remark", [
    "DET# Δ-Detektor č".encode("utf-8"),       # UTF-8 beyond cp1252
    "DET# 5 € – ü".encode("cp1252"),            # cp1252-only characters
    "DET# 7 Größe".encode("utf-8"),
])
def test_header_bytes_survive_add_subtract_and_rebin(tmp_path, cwd, remark):
    src = _spe_with_remark(tmp_path / "quelle.spe", remark)
    text_before = read_text_lines(src)[3].rstrip("\n")
    for make in (lambda s: driver.add_spectra(s),
                 lambda s: driver.subtract_spectra(s),
                 lambda s: driver.rebin_spectrum(s, 2)):
        name, temp, counts, live, real = make(_state(src, src))
        P.save_output_file(name, temp, counts, live, real)
        head_src = _head(_bytes(src))
        assert _head(_bytes(name)).startswith(
            head_src[:head_src.index(remark) + len(remark)]), name
        assert read_text_lines(name)[3].rstrip("\r\n").startswith(text_before), name


def test_golden_like_ascii_output_is_unchanged(tmp_path, cwd):
    """An ASCII spectrum (every golden) gives the same bytes as before:
    the header lines, ``0 N``, the counts with 7 blanks, the footer."""
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    name, temp, counts, live, real = driver.add_spectra(_state(src, src))
    P.save_output_file(name, temp, counts, live, real)
    text = _bytes(name).replace(b"\r\n", b"\n").decode("ascii")
    assert text.startswith("$SPEC_ID:\nmini\n$SPEC_REM:\nDET# 1 (summed spectrum)\n"
                           "$DATE_MEA:\n01/01/2024 00:00:00\n$MEAS_TIM:\n200 220\n"
                           "$DATA:\n0 7\n       2\n       4\n")
    assert "\nLive Time\n200\n" in text


def test_output_encoding_rules():
    assert fsutil.output_encoding("abc") == "latin-1"
    assert fsutil.output_encoding("€") == "utf-8"            # no source
    assert fsutil.output_encoding("x", os.path.join(FIXTURES, "mini_latin1.spe")) == "cp1252"
    assert fsutil.output_encoding("Δ", os.path.join(FIXTURES, "mini_latin1.spe")) == "utf-8"
    assert fsutil.text_encoding(os.path.join(FIXTURES, "mini.spe")) == "utf-8"
    assert fsutil.text_encoding(os.path.join(FIXTURES, "mini.chn")) is None
    assert fsutil.text_encoding("gibt-es-nicht.spe") is None


# --------------------------------------------------------------------------- #
# write errors: an exception that says where, no half file
# --------------------------------------------------------------------------- #
def test_save_output_file_raises_and_names_the_absolute_path(tmp_path, cwd):
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    _, temp, counts, live, real = driver.add_spectra(_state(src, src))
    target = os.path.join("fehlt", "res.spe")             # relative, folder missing
    with pytest.raises(OutputError) as info:
        P.save_output_file(target, temp, counts, live, real)
    assert os.path.abspath(target) in str(info.value)
    assert str(info.value).startswith("could not write ")
    assert info.value.filename == os.path.abspath(target)
    assert os.listdir(str(cwd)) == []


def test_write_to_file_is_utf8_and_raises(tmp_path):
    path = str(tmp_path / "x.csv")
    fsutil.write_to_file(path, "#C:/Daten Δ/€.spe\n1 2\n")
    assert _bytes(path).replace(b"\r\n", b"\n") == "#C:/Daten Δ/€.spe\n1 2\n".encode("utf-8")
    fsutil.write_to_file(path, "3 4\n")                    # still appends
    assert _bytes(path).replace(b"\r\n", b"\n").endswith(b"1 2\n3 4\n")
    with pytest.raises(OutputError, match="could not write"):
        fsutil.write_to_file(str(tmp_path / "fehlt" / "y.csv"), "1\n")


def test_a_failing_write_leaves_no_file_behind(tmp_path):
    path = str(tmp_path / "halb.csv")
    with pytest.raises(OutputError):
        fsutil.write_to_file(path, "1 2\n\udc80 kaputt\n")   # lone surrogate
    assert not os.path.exists(path)
    # a file that was there before is never removed
    with open(path, "w", encoding="utf-8") as f:
        f.write("alt\n")
    with pytest.raises(OutputError):
        fsutil.write_to_file(path, "\udc80")
    assert os.path.exists(path)


def test_save_as_outputs_name_the_folder(tmp_path, cwd, monkeypatch):
    """Punkt 7: .gp/.csv, metadata and ROI report into a folder that cannot
    be written: the error says the absolute path."""
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    state = _state(src, outputname=os.path.join("fehlt", "res"))
    with pytest.raises(OutputError) as info:
        driver.export_gp(state)
    assert os.path.abspath(os.path.join("fehlt", "res.gp")) in str(info.value)
    report = driver.metadata(state)
    with pytest.raises(OutputError) as info:
        driver.write_metadata_file(report)
    assert os.path.abspath(os.path.join("fehlt", "res.txt")) in str(info.value)
    report = driver.roi_raw(state)
    with pytest.raises(OutputError) as info:
        driver.write_roi_report_file(report)
    assert os.path.abspath(os.path.join("fehlt", "res.txt")) in str(info.value)
    assert os.listdir(str(cwd)) == []


def test_matplotlib_save_into_a_protected_folder_names_it(tmp_path, cwd, monkeypatch):
    pytest.importorskip("matplotlib")
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.figure import Figure
    from plotspe.core import mpl_backend

    def refuse(self, path, *a, **k):
        raise PermissionError(13, "Permission denied", path)
    monkeypatch.setattr(Figure, "savefig", refuse)
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    state = _state(src, plot_engine="matplotlib")
    with pytest.raises(OutputError) as info:
        mpl_backend.save(driver.build_plot_series(state), state.settings, "res.png")
    assert os.path.abspath("res.png") in str(info.value)
    assert "Permission denied" in str(info.value)


def test_automation_reports_the_write_error(tmp_path, cwd, monkeypatch, capsys):
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    # a second file: the same one twice counts once (A051)
    other = str(tmp_path / "mini_b.spe")
    shutil.copyfile(src, other)
    monkeypatch.setattr(sys, "argv", ["plotSPE.py", src, other])
    monkeypatch.setattr(P, "load_config", lambda: ([], [dict(
        DEFAULTS, automation_var="Auto add",
        outputname=os.path.join("fehlt", "res"))]))
    automation.run_automation()
    out = capsys.readouterr().out
    assert ("Automation error (Auto add): could not write %s"
            % os.path.abspath(os.path.join("fehlt", "res.spe"))) in out


# --------------------------------------------------------------------------- #
# window: an error box with the path, no "… done"
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, monkeypatch):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QMessageBox
    from plotspe.gui_modern import app as app_module

    monkeypatch.setattr(app_module, "theme_qss", lambda dark=True: qapp.styleSheet())
    errors = []
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "critical",
                        staticmethod(lambda *a, **k: errors.append(a[2])))
    made = []

    def make(*paths, **settings):
        win = app_module.ModernWindow(_state(*paths, **settings))
        win._preview_timer.stop()
        win.statusBar().clearMessage()
        win.errors = errors
        made.append(win)
        return win

    yield make
    for win in made:
        win._preview_timer.stop()
        win.close()
        win.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)
    qapp.processEvents()


@pytest.mark.parametrize("action", ["_act_add", "_act_subtract"])
def test_window_shows_a_failed_spe_write_as_an_error(tmp_path, cwd, window, action):
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    win = window(src, src, outputname=os.path.join("fehlt", "res"))
    getattr(win, action)()
    target = os.path.abspath(os.path.join("fehlt", "res.spe"))
    assert len(win.errors) == 1
    assert win.errors[0].startswith("could not write %s — " % target)
    assert "done" not in win.statusBar().currentMessage()


def test_window_shows_a_failed_csv_write_as_an_error(tmp_path, cwd, window, monkeypatch):
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    blocked = str(tmp_path / "gesperrt" / "mini.csv")
    monkeypatch.setattr(export, "ensure_unique_filename", lambda name: blocked)
    win = window(src)
    win._act_csv()
    assert win.errors and win.errors[0].startswith("could not write %s" % blocked)
    assert "CSV export done" not in win.statusBar().currentMessage()


def test_readme_and_help_say_the_csv_is_utf8():
    """Festlegung 3: CSV is UTF-8 — how to open it in Excel."""
    readme = os.path.join(os.path.dirname(FIXTURES), "..", "README.md")
    with open(readme, encoding="utf-8") as f:
        text = f.read()
    assert "**UTF-8** (no BOM)" in text and "From" in text
    guide = os.path.join(os.path.dirname(FIXTURES), "..", "docs",
                         "user-guide.md")
    with open(guide, encoding="utf-8") as f:
        assert "From Text/CSV" in f.read()     # A032: replaces help_texts


def test_window_metadata_save_shows_a_failed_write(tmp_path, cwd, window):
    """In the metadata dialog, "Save to file…" shows a failed write —
    before, the OutputError went to sys.excepthook only (no box, dialog
    stayed open)."""
    from PySide6.QtWidgets import QDialogButtonBox
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    win = window(src, outputname=os.path.join("fehlt", "res"))
    shown = {}
    win._exec_dialog = lambda dlg: shown.setdefault("dlg", dlg)
    hooked = []
    old_hook = sys.excepthook
    sys.excepthook = lambda *exc: hooked.append(exc)
    try:
        win._act_metadata()
        dlg = shown["dlg"]
        save = next(b for b in dlg.findChild(QDialogButtonBox).buttons()
                    if b.text().startswith("Save to file"))
        save.click()
    finally:
        sys.excepthook = old_hook
    target = os.path.abspath(os.path.join("fehlt", "res.txt"))
    assert hooked == []
    assert len(win.errors) == 1
    assert win.errors[0].startswith("could not write %s — " % target)
    assert dlg.result() == 0                                  # still open
    assert not win.statusBar().currentMessage().startswith("Saved metadata")


def test_window_metadata_save_still_saves(tmp_path, cwd, window):
    from PySide6.QtWidgets import QDialogButtonBox
    src = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), src)
    win = window(src, outputname="meta")
    shown = {}
    win._exec_dialog = lambda dlg: shown.setdefault("dlg", dlg)
    win._act_metadata()
    next(b for b in shown["dlg"].findChild(QDialogButtonBox).buttons()
         if b.text().startswith("Save to file")).click()
    assert win.errors == []
    assert os.path.isfile("meta.txt")
    assert win.statusBar().currentMessage() == "Saved metadata → meta.txt"
