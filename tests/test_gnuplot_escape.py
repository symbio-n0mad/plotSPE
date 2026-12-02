"""A010 punkt 3: Titel, Achsenbeschriftungen und Legendentexte mit ``"`` oder
``\\`` zerstören das gnuplot-Skript nicht mehr und erscheinen wörtlich.

``gnuplot_script.gp_text`` schützt den String-Parser (``\\"``, ``\\\\``) und —
nur bei Texten mit Enhanced-Markup ``_ ^ { } @ & ~``, denn nur solche gibt ein
cairo-/libgd-Terminal an den Enhanced-Prozessor — auch dessen Escape
(die frühere Vierfach-Regel galt nur für SVG). Texte ohne
``"``/``\\`` bleiben byte-gleich (Goldens); die Custom commands werden nicht
angefasst. Mit echtem gnuplot über den Programmpfad ``plot_to_file`` nach
**pdfcairo** geprüft: der Text wird aus dem PDF-Inhaltsstrom gelesen."""
import os
import re
import shutil
import zlib

import pytest

import plotSPE as P
from plotspe.core.gnuplot_backend import gnuplot_executable
from plotspe.core.gnuplot_script import gp_text
from plotspe.gui_modern import driver, plotting
from plotspe.gui_modern.state import GuiState, SpectrumRow

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
MINI = os.path.join(FIXTURES, "mini.spe")
BS = "\\"
PATH_LABEL = "C:" + BS + "Messung" + BS + "neu" + BS + "probe.spe"
QUOTED = 'Probe "A" 5' + BS
TITLE = 'Titel "x" ' + BS + "temp"
needs_gnuplot = pytest.mark.skipif(
    shutil.which(gnuplot_executable()) is None
    and not os.path.exists(gnuplot_executable()), reason="gnuplot not installed")


def _state(**settings):
    s = dict(P.EXTRA_CONFIG[0], roicolor="#ff0000", eff_var="1",
             outputradio="interactive window", plotway="Single plot energy",
             displayroi=False, showx2=True, showy2=True)
    s.update(settings)
    return GuiState(rows=[SpectrumRow(file_path=MINI, color="#0000ff", label=PATH_LABEL),
                          SpectrumRow(file_path=MINI, color="#00aa00", label=QUOTED)],
                    settings=s)


def test_gp_text_leaves_plain_text_unchanged():
    for text in ("", "Energy [keV]", "Counts", "a_b^{c} @&~", "Größe €", "'single'"):
        assert gp_text(text) == text


def test_gp_text_doubles_a_backslash_without_markup():
    assert gp_text('a"b') == 'a' + BS + '"b'
    assert gp_text("C:" + BS + "x") == "C:" + BS * 2 + "x"
    assert gp_text(BS + '"') == BS * 2 + BS + '"'
    assert gp_text("Zeile" + BS + "n2") == "Zeile" + BS * 2 + "n2"


@pytest.mark.parametrize("mark", list("_^{}@&~"))
def test_gp_text_quadruples_it_with_enhanced_markup(mark):
    assert gp_text("C:" + BS + "x" + mark) == "C:" + BS * 4 + "x" + mark


def test_script_lines_are_escaped_custom_commands_are_not():
    custom = 'set label 1 "' + BS + 'n raw"'
    cmds = driver.build_gp_commands(
        _state(title_var=TITLE, xlabel='X "1"', ylabel="Y" + BS, x2label='E"2',
               y2label=BS + "C2_{x}", customcommands=custom), "d.dat")
    assert 'set title "Titel ' + BS + '"x' + BS + '" ' + BS * 2 + 'temp"' in cmds
    assert any(c.startswith('set xlabel "X ' + BS + '"1' + BS + '"" ') for c in cmds)
    assert any(c.startswith('set ylabel "Y' + BS * 2 + '" ') for c in cmds)
    assert any(c.startswith('set x2label "E' + BS + '"2" ') for c in cmds)
    assert any(c.startswith('set y2label "' + BS * 4 + 'C2_{x}" ') for c in cmds)
    assert custom in cmds                                   # verbatim
    plot = next(c for c in cmds if c.startswith("plot "))
    assert ('title "C:' + BS * 2 + 'Messung' + BS * 2 + 'neu' + BS * 2
            + 'probe.spe"') in plot
    assert 'title "Probe ' + BS + '"A' + BS + '" 5' + BS * 2 + '"' in plot


def test_plain_texts_give_the_same_commands_as_before():
    """Without " and \\ not one character changes (as in the goldens)."""
    st = _state(title_var="Spektrum", xlabel="Energy [keV]", ylabel="Counts")
    for row in st.rows:
        row.label = "mini_{1}"
    cmds = driver.build_gp_commands(st, "d.dat")
    assert 'set title "Spektrum"' in cmds
    assert 'title "mini_{1}"' in next(c for c in cmds if c.startswith("plot "))


def _pdf_unescape(raw):
    """A PDF literal string's bytes: ``\\\\``, ``\\(``, ``\\)``, ``\\ddd``."""
    out = bytearray()
    i = 0
    while i < len(raw):
        c = raw[i]
        if c == 0x5C and i + 1 < len(raw):                  # backslash
            m = re.match(rb"[0-7]{1,3}", raw[i + 1:i + 4])
            if m:
                out.append(int(m.group(), 8))
                i += 1 + len(m.group())
                continue
            nxt = raw[i + 1:i + 2]
            out += {b"n": b"\n", b"r": b"\r", b"t": b"\t"}.get(nxt, nxt)
            i += 2
            continue
        out.append(c)
        i += 1
    return bytes(out)


def _text_operators(raw):
    """The literal strings of each ``Tj`` / ``TJ`` operator of a content
    stream, in order. A small tokenizer instead of a regular expression: a
    string is read up to ITS closing parenthesis (escapes, balanced inner
    parentheses), so a ``]`` or ``)`` inside it — cairo writes
    ``[(Ener)5(gy [k)8(eV])]TJ`` for "Energy [keV]" — no longer ends the
    array (A012)."""
    i, n, pending = 0, len(raw), []
    while i < n:
        c = raw[i:i + 1]
        if c == b"(":
            depth, j, buf = 1, i + 1, bytearray()
            while j < n:
                ch = raw[j:j + 1]
                if ch == b"\\":
                    buf += raw[j:j + 2]
                    j += 2
                    continue
                if ch == b"(":
                    depth += 1
                elif ch == b")":
                    depth -= 1
                    if depth == 0:
                        break
                buf += ch
                j += 1
            pending.append(bytes(buf))
            i = j + 1
        elif c.isalpha() or c in (b"'", b'"'):
            j = i + 1
            while j < n and raw[j:j + 1].isalnum():
                j += 1
            if raw[i:j] in (b"Tj", b"TJ"):
                yield pending
            pending = []                       # any other operator: drop
            i = j
        else:
            i += 1


def pdf_texts(path):
    """Every ``(…) Tj`` / ``[(…) …] TJ`` string of a cairo PDF, joined per
    operator and decoded (cairo writes the text of the standard fonts as
    literal strings)."""
    with open(path, "rb") as f:
        data = f.read()
    texts = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            raw = zlib.decompress(m.group(1))
        except zlib.error:
            continue
        for parts in _text_operators(raw):
            texts.append(b"".join(_pdf_unescape(p) for p in parts).decode("latin-1"))
    return texts


@needs_gnuplot
def test_real_gnuplot_pdf_shows_them_literally(tmp_path, monkeypatch):
    """Through the program's own "Plot!" path to pdf (pdfcairo — the
    cairo text path of pngcairo and wxt as well)."""
    monkeypatch.chdir(tmp_path)
    marked = "C:" + BS + "temp" + BS + "neu_x"                # markup: subscript x
    st = _state(outputradio="pdf", outputname="bild", title_var=TITLE,
                xlabel='X "1"', ylabel="Y" + BS, x2label=marked)
    out, = plotting.plot_to_file(st)
    texts = pdf_texts(out)
    joined = "\n".join(texts)
    for expected in (TITLE, 'X "1"', "Y" + BS, PATH_LABEL, QUOTED):
        assert expected in texts, (expected, texts)
    assert "C:" + BS + "temp" + BS + "neu" in texts          # before the subscript
    assert BS * 2 not in joined                               # no doubled backslash


@needs_gnuplot
def test_gnuplot_escapes_appear_literally(tmp_path, monkeypatch):
    """Festlegung: gnuplot's own escapes no longer work in
    titles, labels and legends — the text shows as typed."""
    monkeypatch.chdir(tmp_path)
    title = "Zeile 1" + BS + "nZeile 2 " + BS + "316" + BS + "274s"
    out, = plotting.plot_to_file(_state(outputradio="pdf", outputname="esc",
                                        title_var=title))
    assert title in pdf_texts(out)


def test_readme_and_help_say_that_gnuplot_escapes_no_longer_work():
    """The literal rule is documented (README, help en/de)."""
    with open(os.path.join(os.path.dirname(FIXTURES), "..", "README.md"),
              encoding="utf-8") as f:
        readme = f.read()
    assert "no longer work there" in readme and "octal escapes" in readme
    with open(os.path.join(os.path.dirname(FIXTURES), "..", "docs",
                           "user-guide.md"), encoding="utf-8") as f:
        guide = " ".join(f.read().split())      # A032: replaces help_texts
    assert "octal escapes no longer work there" in guide
