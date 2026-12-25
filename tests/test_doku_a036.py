"""A036: die Auswertungs-Kapitel des HTML-Handbuchs (docs/handbuch) stimmen
mit dem Code überein — Fortsetzung von A035 mit derselben Methode.

* Jede Stelle ``Datei.py:Funktion`` in den A036-Kapiteln nennt eine Funktion,
  Klasse, Methode oder Konstante, die es im Code gibt (per ast, ohne Import) —
  wird sie umbenannt, ist dieser Test rot.
* Jede Formel (``$$ … $$``) der A036-Kapitel nennt ihre Umsetzung und hat ein
  Zahlenbeispiel.
* Jedes Zahlenbeispiel (Markierung ``% beispiel: <id>`` im Markdown, für den
  Leser unsichtbar) wird hier mit dem Code nachgerechnet; die Zahlen müssen so
  im Text stehen (Beispiel im Text = Testwert). Text und Test kennen dieselben
  Beispiele.
* Tabellen, die den Code aufzählen (Automatik-Modi, Konfigurationsschlüssel,
  Formelzellen der Excel-Mappe), sind vollständig und nennen nichts, was es
  nicht gibt.
* Die neuen Kapitel bauen mit ``sphinx-build -W`` offline (MathJax lokal) —
  übersprungen, wenn Sphinx fehlt.

Die Hilfsfunktionen (Verweisprüfung, Zahlformat, Beispiel-.spe) kommen aus
``tests/test_doku_a035.py``, damit A035 und A036 nach denselben Regeln prüfen.
"""

import importlib.util
import math
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HANDBUCH = ROOT / "docs" / "handbuch"


def _lade_a035():
    """tests/test_doku_a035.py als Modul (unter eigenem Namen, damit pytest
    seine Tests nicht ein zweites Mal sammelt)."""
    spec = importlib.util.spec_from_file_location(
        "_doku_a035_hilfen", Path(__file__).with_name("test_doku_a035.py"))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


A035 = _lade_a035()
de, liste, _spe, _definiert = A035.de, A035.liste, A035._spe, A035._definiert
REF, MARKER, FORMEL, BLOCKENDE = A035.REF, A035.MARKER, A035.FORMEL, A035.BLOCKENDE

KAPITEL = ("zaehlraten.md", "roi.md", "peaks.md", "zerfall.md", "batch_exporte.md")
#: Kapitel ohne Formeln (Tabellen über den Code)
TABELLEN_KAPITEL = ("automatik.md",)


def _text(name):
    return (HANDBUCH / name).read_text(encoding="utf-8")


# --------------------------------------------------------------------------- #
# Quellen und Verweise
# --------------------------------------------------------------------------- #
def test_kapitel_im_inhaltsverzeichnis():
    index = _text("index.md")
    for name in KAPITEL + TABELLEN_KAPITEL:
        assert (HANDBUCH / name).is_file(), name
        assert "\n" + name[:-3] + "\n" in index, "%s fehlt im toctree" % name


def test_genannte_funktionen_existieren():
    verweise = {(d, q) for name in KAPITEL + TABELLEN_KAPITEL
                for d, q in REF.findall(_text(name))}
    assert len(verweise) >= 5
    fehlt = sorted("%s:%s" % v for v in verweise if not _definiert(*v))
    assert not fehlt, "im Handbuch genannt, im Code nicht definiert: %s" % fehlt


@pytest.mark.parametrize("name", KAPITEL)
def test_jede_formel_nennt_umsetzung_und_beispiel(name):
    text = _text(name)
    formeln = list(FORMEL.finditer(text))
    assert formeln, name
    for k, m in enumerate(formeln):
        ende = formeln[k + 1].start() if k + 1 < len(formeln) else len(text)
        abschnitt = text[m.end():ende]
        kopf = m.group(0).splitlines()[1][:60]
        assert "Umsetzung" in abschnitt and REF.search(abschnitt), (name, kopf)
        assert MARKER.search(abschnitt), (name, kopf)


# --------------------------------------------------------------------------- #
# Zahlenbeispiele: im Code nachgerechnet, so im Text
# --------------------------------------------------------------------------- #
BEISPIELE = {}


def beispiel(fn):
    BEISPIELE[fn.__name__[2:].replace("_", "-")] = fn
    return fn


def sig(wert, stellen):
    """Zahl mit *stellen* signifikanten Ziffern und Dezimalkomma."""
    return ("%.*g" % (stellen, wert)).replace(".", ",")


def zehner(wert, stellen):
    """Zahl in Zehnerpotenz-Schreibweise, wie sie in einer Formel steht:
    ``$3{,}2054 \\cdot 10^{-5}$``."""
    mantisse, exponent = ("%.*e" % (stellen - 1, wert)).split("e")
    return "$%s \\cdot 10^{%d}$" % (mantisse.replace(".", "{,}"), int(exponent))


# --- gemeinsame Beispieldaten ---------------------------------------------- #
#: eine ROI von 15 Kanälen (Kanal 100 … 114) mit einem Peak auf Untergrund
ROI_KANAELE = [22, 18, 20, 25, 40, 90, 160, 200, 150, 85, 38, 24, 19, 21, 17]
ROI_LO, ROI_HI, ROI_LIVE = 100, 114, 600
K_ROI = (1.2, 0.5, 2e-6)


def _roi_counts():
    return [0] * ROI_LO + ROI_KANAELE + [0] * 10


def _roi_stats():
    from plotspe.core.roi_stats import analyze_roi
    return analyze_roi(_roi_counts(), ROI_LO, ROI_HI, koeff=K_ROI,
                       livetime=ROI_LIVE)


# --- Livetime und Zählraten -------------------------------------------------- #
@beispiel
def b_zr_rate(tmp_path):
    from plotspe.core import batch_eval
    s = _roi_stats()
    zeile = batch_eval.EvalRow(file="a", path="a", mode="roi")
    batch_eval._set_roi_values(zeile, s, float(ROI_LIVE))
    assert zeile.net_rate == s.net_rate
    return ["$N$ = %s ± %s" % (de(s.net, 1), de(s.net_sigma, 2)),
            "%d s" % ROI_LIVE,
            "$R$ = %s ± %s 1/s" % (de(zeile.net_rate, 4), de(zeile.net_rate_sigma, 4))]


@beispiel
def b_zr_brutto(tmp_path):
    from plotspe.core import batch_eval
    s = _roi_stats()
    zeile = batch_eval.EvalRow(file="a", path="a", mode="roi")
    batch_eval._set_roi_values(zeile, s, float(ROI_LIVE))
    return ["$G$ = %d" % s.gross,
            "$R_G$ = %s ± %s 1/s" % (de(zeile.gross_rate, 4),
                                     de(zeile.gross_rate_sigma, 4))]


@beispiel
def b_zr_csv(tmp_path):
    from plotspe.core.export import csv_export_files
    pfad = _spe(tmp_path / "a.spe", [0, 7, 1234, 3], 600, 620,
                koeff=(1.2, 0.5, 2e-6))
    csv_export_files([pfad], "0.25", True)
    zeilen = (tmp_path / "a.csv").read_text(encoding="utf-8").splitlines()
    assert zeilen[1] == ("#Channel Energy Counts Counts(efficiency-corrected) "
                         "Countrate(efficiency-corrected)")
    return ["1234 Counts", "$\\varepsilon$ = 0,25", "600 s",
            "`%s`" % zeilen[2 + 2]]


@beispiel
def b_zr_roisumme(tmp_path):
    from plotspe.core.export import build_roi_report
    from plotspe.core.roi import sum_values_by_ranges
    from plotspe.core.spe import parse_file
    pfad = _spe(tmp_path / "a.spe", [5, 100, 250, 120, 8, 40, 41], 600, 620)
    spe = parse_file(pfad)
    rois = ["1 3", "5 6"]
    roh = sum_values_by_ranges(rois, spe[9])
    bericht = build_roi_report([roh], [spe], [rois], ["0.5"], True)
    return ["(%d; %d) Counts" % tuple(roh),
            "`%s`" % bericht["combined_string"].strip(),
            "`%s`" % bericht["calculated_string"].strip()]


# --- ROI-Auswertung ------------------------------------------------------------ #
@beispiel
def b_ro_grenzen(tmp_path):
    from plotspe.core.roi_stats import analyze_roi
    s = _roi_stats()
    kurz = analyze_roi(_roi_counts(), 100, 103)
    eins = analyze_roi(_roi_counts(), 107, 107)
    ende = analyze_roi(_roi_counts(), 110, 200)
    assert analyze_roi(_roi_counts(), 300, 310) is None
    return ["$w$ = %d" % (s.hi - s.lo + 1), "$n$ = %d" % s.edge_channels,
            "`100 103`", "$n$ = %d" % kurz.edge_channels,
            "$n$ = %d" % eins.edge_channels, "$N$ = %s" % de(eins.net, 0),
            "`110 200`", "bis Kanal %d" % ende.hi,
            "%d Kanälen" % len(_roi_counts())]


@beispiel
def b_ro_netto(tmp_path):
    from plotspe.core.roi_stats import analyze_roi
    s = _roi_stats()
    n = s.edge_channels
    s_lo, s_hi = sum(ROI_KANAELE[:n]), sum(ROI_KANAELE[-n:])
    assert s.background == pytest.approx(15 * (s_lo / n + s_hi / n) / 2)
    senke = analyze_roi([50, 50, 50, 30, 20, 30, 50, 50, 50], 0, 8)
    return [liste(ROI_KANAELE), "$G$ = %d" % s.gross,
            "$S_\\mathrm{lo}$ = %d" % s_lo, "$S_\\mathrm{hi}$ = %d" % s_hi,
            "$B$ = %s" % de(s.background, 1), "$N$ = %s" % de(s.net, 1),
            "(50; 50; 50; 30; 20; 30; 50; 50; 50)",
            "$N$ = %s" % de(senke.net, 0)]


@beispiel
def b_ro_sigma(tmp_path):
    s = _roi_stats()
    n, w = s.edge_channels, s.hi - s.lo + 1
    rand = sum(ROI_KANAELE[:n]) + sum(ROI_KANAELE[-n:])
    innen = s.gross - rand
    f = w / (2.0 * n)
    var = innen + (1 - f) ** 2 * rand
    assert math.sqrt(var) == pytest.approx(s.net_sigma)
    covell = math.sqrt(s.gross + s.background * f)
    return ["$M$ = %d" % innen, "$f$ = %s" % de(f, 1),
            "$\\mathrm{var}(N)$ = %s" % de(var, 2),
            "$\\sigma_N$ = %s" % de(s.net_sigma, 2), de(covell, 2)]


@beispiel
def b_ro_schwerpunkt(tmp_path):
    from plotspe.core.roi_stats import _background_profile
    s = _roi_stats()
    n = s.edge_channels
    b = _background_profile([float(c) for c in ROI_KANAELE], n,
                            sum(ROI_KANAELE[:n]) / n, sum(ROI_KANAELE[-n:]) / n)
    assert sum(b) == pytest.approx(s.background)
    return ["Kanal %s" % de(ROI_LO + (n - 1) / 2, 0),
            "Kanal %s" % de(ROI_HI - (n - 1) / 2, 0),
            "$b_{%d}$ = %s" % (ROI_LO + 7, de(b[7], 3)),
            "$\\bar c$ = %s" % de(s.centroid_ch, 3)]


@beispiel
def b_ro_fwhm(tmp_path):
    from plotspe.core.roi_stats import _background_profile, _half_max_crossings
    s = _roi_stats()
    n = s.edge_channels
    region = [float(c) for c in ROI_KANAELE]
    b = _background_profile(region, n, sum(region[:n]) / n, sum(region[-n:]) / n)
    y = [c - u for c, u in zip(region, b)]
    links, rechts = _half_max_crossings(y, ROI_LO)
    return ["$y_\\mathrm{max}$ = %s" % de(max(y), 3),
            "Kanal %d" % (ROI_LO + y.index(max(y))),
            "$x_\\mathrm{l}$ = %s" % de(links, 3),
            "$x_\\mathrm{r}$ = %s" % de(rechts, 3),
            "FWHM = %s Kanäle" % de(s.fwhm_ch, 3)]


@beispiel
def b_ro_kev(tmp_path):
    s = _roi_stats()
    return ["%s keV" % de(s.lo_kev, 3), "%s keV" % de(s.hi_kev, 3),
            "%s keV" % de(s.centroid_kev, 3), "%s keV" % de(s.fwhm_kev, 3)]


@beispiel
def b_ro_neteff(tmp_path):
    from plotspe.gui_modern import driver
    s = _roi_stats()
    skalar = driver.SpectrumEfficiency("scalar", "0.5", 0.5, None, "scalar")
    kurve = driver.SpectrumEfficiency("curve", "1", 1.0, A035._eff_kurve(), "own")
    k_innen = (600.0, 0.5, 0.0)
    e_innen = driver._roi_efficiency(kurve, s.centroid_ch, k_innen)
    assert driver._roi_efficiency(kurve, s.centroid_ch, K_ROI) == 1.0
    assert driver._roi_efficiency(skalar, s.centroid_ch, K_ROI) == 0.5
    return ["%s ± %s" % (de(s.net / 0.5, 1), de(s.net_sigma / 0.5, 2)),
            "%s keV" % de(600.0 + 0.5 * s.centroid_ch, 2),
            "$\\varepsilon$ = %s" % de(e_innen, 6),
            "%s ± %s" % (de(s.net / e_innen, 0), de(s.net_sigma / e_innen, 0)),
            "%s keV" % de(s.centroid_kev, 2)]


@beispiel
def b_ro_roh_und_peaks(tmp_path):
    from plotspe.core import batch_eval
    daten = _batch_spektrum()
    zeilen = batch_eval.evaluate_spectrum(daten, batch_eval.EvalSettings(mode="rois"))
    roi, peak = zeilen
    assert (roi.mode, peak.mode) == ("roi", "roi peak")
    return ["`%d %d`" % (roi.lo, roi.hi),
            "$N$ = %s ± %s" % (de(roi.net, 0), de(roi.net_sigma, 1)),
            "%s ± %s" % (de(peak.fit_area, 1), de(peak.fit_area_sigma, 1)),
            "Kanal %s" % de(peak.centroid_ch, 2), "%s keV" % de(peak.centroid_kev, 2),
            "`%s`" % roi.note]


# --- Peaksuche und Gauß-Fit ---------------------------------------------------- #
#: 41 Kanäle mit einem Peak (Poisson-Zufallszahlen, einmal erzeugt und hier
#: festgeschrieben: Untergrund 30 - 0,2 (c - 20), Gauß A = 150, mu = 20,3, s = 1,8)
PEAK_KANAELE = [28, 42, 37, 34, 29, 30, 28, 27, 28, 42, 33, 30, 25, 31, 28, 30,
                33, 52, 115, 133, 187, 165, 127, 90, 39, 21, 25, 29, 27, 30, 27,
                29, 27, 35, 26, 22, 27, 26, 30, 20, 30]
K_PEAK = (-2.0, 0.5, 2e-6)
PEAK_OFFSET = 1300


def _batch_spektrum():
    """2048 Kanäle: konstant 30, bei 1300 … 1340 der Peak-Ausschnitt; eine
    ROI 1305 … 1335 in der Datei."""
    from plotspe.core import batch_eval
    counts = ([30.0] * PEAK_OFFSET + [float(v) for v in PEAK_KANAELE]
              + [30.0] * (2048 - PEAK_OFFSET - len(PEAK_KANAELE)))
    return batch_eval.SpectrumData(path="probe.spe", counts=counts, koeff=K_PEAK,
                                   live_time=600.0, real_time=620.0,
                                   rois=[(1305, 1335)])


def _peak_fit(faktor=1):
    from plotspe.core.peaks import fit_gaussians
    return fit_gaussians([faktor * v for v in PEAK_KANAELE], 0, 40, [20])


def _peak_datei(tmp_path):
    """Das Batch-Spektrum als .spe (600 s / 620 s, Kalibrierung K_PEAK, ROI
    1305 … 1335) und ein GuiState mit dieser einen Zeile."""
    from plotspe.gui_modern.state import GuiState, SpectrumRow
    daten = _batch_spektrum()
    pfad = _spe(tmp_path / "probe.spe", [int(c) for c in daten.counts], 600, 620,
                koeff=K_PEAK, rois=((1305, 1335),))
    return pfad, GuiState(rows=[SpectrumRow(file_path=pfad)])


@beispiel
def b_pk_suche(tmp_path):
    from plotspe.core.peaks import find_peaks
    y, w = PEAK_KANAELE, 4
    s = y[20 - w] - 2 * y[20] + y[20 + w]
    f = math.sqrt(y[20 - w] + 4 * y[20] + y[20 + w])
    z = -s / f
    assert find_peaks(y, fwhm=w, threshold=3.0) == [20]
    # die Formel ist die des Codes: knapp unter z gefunden, knapp darüber nicht
    assert find_peaks(y, fwhm=w, threshold=z - 1e-9) == [20]
    assert find_peaks(y, fwhm=w, threshold=z + 1e-9) == []
    return ["$y_{16}$ = %d" % y[16], "$y_{20}$ = %d" % y[20],
            "$y_{24}$ = %d" % y[24], "$S_{20}$ = %d" % s,
            "$F_{20}$ = %s" % de(f, 2), "$z_{20}$ = %s" % de(z, 2),
            "Kanal 20"]


@beispiel
def b_pk_modell(tmp_path):
    r = _peak_fit()
    p = r.peaks[0]
    c0, c1 = r.background
    return [liste(PEAK_KANAELE), "$x_0$ = %d" % r.x_offset,
            "$A$ = %s" % de(p.amplitude, 2), "$\\mu$ = %s" % de(p.centroid, 3),
            "$\\sigma$ = %s" % de(p.sigma, 4), "$c_0$ = %s" % de(c0, 2),
            "$c_1$ = %s" % de(c1, 4)]


@beispiel
def b_pk_lm(tmp_path):
    r = _peak_fit()
    return ["%d Iterationen" % r.iterations, "$\\chi^2$ = %s" % de(r.chi2, 3),
            "41 Kanälen", "5 Parametern", "$\\nu$ = %d" % r.ndf]


@beispiel
def b_pk_kovarianz(tmp_path):
    r1, r4 = _peak_fit(), _peak_fit(4)
    p1, p4 = r1.peaks[0], r4.peaks[0]
    q1, q4 = r1.chi2 / r1.ndf, r4.chi2 / r4.ndf
    assert q1 < 1 < q4
    # das Vierfache: Fläche x4, ungeskalierte sigma x2, dann x sqrt(chi2/ndf)
    assert p4.area == pytest.approx(4 * p1.area, rel=1e-6)
    assert p4.area_sigma == pytest.approx(2 * p1.area_sigma * math.sqrt(q4), rel=1e-6)
    return ["$\\chi^2/\\nu$ = %s" % de(q1, 3),
            "$\\chi^2/\\nu$ = %s" % de(q4, 2),
            "%s ± %s" % (de(p4.area, 0), de(p4.area_sigma, 1)),
            "%s ± %s" % (de(4 * p1.area, 0), de(2 * p1.area_sigma, 1)),
            "Faktor %s" % de(math.sqrt(q4), 3)]


@beispiel
def b_pk_flaeche(tmp_path):
    r = _peak_fit()
    p = r.peaks[0]
    assert p.area == pytest.approx(p.amplitude * p.sigma * math.sqrt(2 * math.pi))
    assert r.converged
    return ["$\\mu$ = %s ± %s" % (de(p.centroid, 3), de(p.centroid_sigma, 3)),
            "FWHM = %s ± %s" % (de(p.fwhm, 3), de(p.fwhm_sigma, 3)),
            "Fläche = %s ± %s" % (de(p.area, 1), de(p.area_sigma, 1))]


@beispiel
def b_pk_energie(tmp_path):
    from plotspe.core import batch_eval
    from plotspe.gui_modern import driver
    pfad, state = _peak_datei(tmp_path)
    (roi,) = driver.roi_analysis(state)
    vorschlag = driver.roi_peak_energy(state, roi)
    assert vorschlag["source"] == "Gaussian fit"
    fit = driver.fit_peaks_region(state, roi["lo"], roi["hi"],
                                  peak_channels=[int(round(roi["centroid_ch"]))],
                                  path=pfad)
    p = fit["result"].peaks[0]
    zeile = batch_eval.EvalRow(file="a", path="a", mode="peak")
    batch_eval._set_fit_values(zeile, p, K_PEAK, 600.0)
    return ["`1305 1335`", "$\\mu$ = %s ± %s" % (de(p.centroid, 3), de(p.centroid_sigma, 3)),
            "$E(\\mu)$ = %s ± %s keV" % (de(vorschlag["energy_kev"], 3),
                                          de(vorschlag["sigma_kev"], 3)),
            "FWHM = %s Kanäle" % de(p.fwhm, 3),
            "$\\mathrm{FWHM}_E$ = %s keV" % de(zeile.fwhm_kev, 3)]


def _nuklide():
    """Eine kleine Bibliothek mit Beispielwerten (erfunden, keine
    ausgewerteten Daten)."""
    from plotspe.core.nuclides import GammaLine, Nuclide

    def nuk(name, *linien):
        return Nuclide(name, 1.0, "a", None, None, "Beispielwerte", tuple(
            GammaLine(name, e, None, i, None) for e, i in linien))
    return [nuk("Cs-137", (662.0, 80.0)), nuk("Eu-152", (1408.0, 21.0)),
            nuk("Bi-214", (1407.8, 2.4), (609.0, 45.0))]


@beispiel
def b_pk_ident(tmp_path):
    from plotspe.core.nuclides import ASSIGN_TOLERANCE_KEV, assign_line
    eindeutig = assign_line(661.63, nuclides=_nuklide())
    zwei = assign_line(1408.2, nuclides=_nuklide())
    keins = assign_line(1000.0, nuclides=_nuklide())
    assert eindeutig.unique is not None and zwei.unique is None
    assert not keins.candidates
    return ["%s keV" % de(ASSIGN_TOLERANCE_KEV, 0),
            "661,63 keV", "%s %s keV" % (eindeutig.unique.line.nuclide,
                                         de(eindeutig.unique.line.energy_kev, 1)),
            "$\\Delta$ = %s keV" % de(eindeutig.unique.delta_kev, 3),
            "1408,2 keV",
            " und ".join("%s (%s keV, $\\Delta$ = %s keV)" % (
                m.line.nuclide, de(m.line.energy_kev, 3), de(m.delta_kev, 3))
                for m in zwei.candidates)]


@beispiel
def b_pk_konvergenz(tmp_path):
    import math
    from plotspe.core.peaks import fit_gaussians
    r = _peak_fit()
    assert r.converged
    y = [int(round(200 * math.exp(-c / 6.0) + 5)) for c in range(41)]
    d = fit_gaussians(y, 0, 40, [22])
    assert not d.converged                      # A037: nicht im Minimum
    return ["%d Iterationen" % r.iterations, "`converged = True`",
            "läuft %d Iterationen" % d.iterations,
            "$\\chi^2$ = " + de(d.chi2, 2)]


# --- Zerfallskorrektur --------------------------------------------------------- #
#: Tc-99m mit Beispielwerten (erfunden): 6,0(10) h, 140,5 keV, 89,0(2) %
ZF = dict(net=50000, net_sigma=300, live=3500, real=3600, eps=0.0185,
          eps_sigma=0.0004, p=0.89, p_sigma=0.002, ziel=86400)


def _tc99m():
    from plotspe.core import decay
    return decay.half_life_seconds(6.0, "h", 0.0010)


def _zf_ergebnis(ziel=ZF["ziel"]):
    from plotspe.core import decay
    t, s_t = _tc99m()
    return decay.decay_correct(ZF["net"], ZF["net_sigma"], ZF["live"], ZF["real"],
                               t, s_t, ziel, ZF["eps"], ZF["eps_sigma"],
                               ZF["p"], ZF["p_sigma"])


@beispiel
def b_zf_lambda(tmp_path):
    from plotspe.core import decay
    t, s_t = _tc99m()
    lam = decay.decay_constant(t)
    jahr = decay.half_life_seconds(1, "a")[0]
    return ["6,0 ± 0,0010 h", "$T$ = %s s" % de(t, 2), "$\\sigma_T$ = %s s" % de(s_t, 1),
            "$\\lambda$ = %s 1/s" % zehner(lam, 5),
            "1 a = %s s" % de(jahr, 0), "%s d" % de(jahr / 86400, 4)]


@beispiel
def b_zf_messung(tmp_path):
    from plotspe.core import decay
    t, _s = _tc99m()
    lam = decay.decay_constant(t)
    x = lam * ZF["real"]
    f = decay.measurement_factor(lam, ZF["real"])
    r = _zf_ergebnis()
    assert r.factor == f
    return ["$N$ = %d" % ZF["net"], "$t_\\mathrm{l}$ = %d s" % ZF["live"],
            "$t_\\mathrm{r}$ = %d s" % ZF["real"], "$x$ = %s" % de(x, 5),
            "$F$ = %s" % de(f, 5), "$R(t_0)$ = %s 1/s" % de(r.rate_start.value, 4),
            "%s 1/s" % de(ZF["net"] / ZF["live"], 4)]


@beispiel
def b_zf_zeit(tmp_path):
    r = _zf_ergebnis()
    return ["$R(t_0 + t_\\mathrm{r})$ = %s 1/s" % de(r.rate_end.value, 4),
            "$R(t_0 + 24\\ \\mathrm{h})$ = %s 1/s" % de(r.rate_target.value, 5)]


@beispiel
def b_zf_aktivitaet(tmp_path):
    r = _zf_ergebnis()
    return ["$\\varepsilon$ = %s" % de(ZF["eps"], 4), "$p_\\gamma$ = %s" % de(ZF["p"], 3),
            "$A(t_0)$ = %s Bq" % de(r.activity_start.value, 2),
            "$A(t_0 + t_\\mathrm{r})$ = %s Bq" % de(r.activity_end.value, 2),
            "$A(t_0 + 24\\ \\mathrm{h})$ = %s Bq" % de(r.activity_target.value, 3)]


@beispiel
def b_zf_unsicherheit(tmp_path):
    from plotspe.core import decay
    t, _s = _tc99m()
    lam = decay.decay_constant(t)
    r = _zf_ergebnis()
    g = decay._g(lam * ZF["real"])
    abl = decay.dln_rate_dlambda(lam, ZF["real"], ZF["ziel"])
    return ["$g(x)$ = %s" % de(g, 5),
            "$\\partial \\ln R/\\partial\\lambda$ = %s s" % de(abl, 0),
            "$\\sigma_N$ = %d" % ZF["net_sigma"],
            "$R(t_0)$ = %s ± %s 1/s" % (de(r.rate_start.value, 4), de(r.rate_start.sigma, 4)),
            "$R(t_0 + 24\\ \\mathrm{h})$ = %s ± %s 1/s" % (
                de(r.rate_target.value, 5), de(r.rate_target.sigma, 5)),
            "$\\sigma_\\varepsilon$ = %s" % de(ZF["eps_sigma"], 4),
            "$\\sigma_p$ = %s" % de(ZF["p_sigma"], 3),
            "$A(t_0)$ = %s ± %s Bq" % (de(r.activity_start.value, 2), de(r.activity_start.sigma, 2)),
            "$A(t_0 + 24\\ \\mathrm{h})$ = %s ± %s Bq" % (
                de(r.activity_target.value, 3), de(r.activity_target.sigma, 3))]


@beispiel
def b_zf_grenzfaelle(tmp_path):
    from plotspe.core import decay
    t, s_t = decay.half_life_seconds(30.0, "a", 0.1)
    lam = decay.decay_constant(t)
    f = decay.measurement_factor(lam, 3600)
    vorher = _zf_ergebnis(-300 * 86400)
    nachher = _zf_ergebnis(2 * 365.2422 * 86400)
    assert vorher.rate_target is None and vorher.rate_start is not None
    assert nachher.rate_target.value == 0.0 and nachher.activity_target.value == 0.0
    exponent = decay.decay_constant(_tc99m()[0]) * 300 * 86400
    return ["$x$ = %s" % zehner(lam * 3600, 4), "$F$ = %s" % de(f, 7),
            "300 d", "%s" % de(exponent, 0), "`%s`" % vorher.notes[2],
            "2 a", "`%s`" % nachher.notes[2],
            "%g s" % decay.MIN_HALF_LIFE]


@beispiel
def b_zf_totzeit(tmp_path):
    from plotspe.core import decay
    lam_tc = decay.decay_constant(_tc99m()[0])
    lam_cs = decay.decay_constant(decay.half_life_seconds(30.0, "a")[0])
    hinweis = decay.dead_time_warning(3000, 3600, lam_tc)
    assert hinweis and decay.dead_time_warning(3000, 3600, lam_cs) is None
    assert decay.dead_time_warning(3500, 3600, lam_tc) is None
    return ["3000 s", "3600 s", "%s %%" % de(100 * (1 - 3000 / 3600), 1),
            "%s" % de(lam_tc * 3600, 3), "`%s`" % hinweis.split(":")[0]]


@beispiel
def b_zf_effizienz(tmp_path):
    from plotspe.gui_modern import driver
    from plotspe.gui_modern.state import GuiState, SpectrumRow
    pfad = _spe(tmp_path / "a.spe", [1, 2, 3, 4], 100, 100)
    kurve = A035._eff_kurve()
    state = GuiState(rows=[SpectrumRow(file_path=pfad, eff_mode="curve")])
    state.set_own_efficiency_curve(pfad, kurve.to_dict())
    eps, s_eps, text = driver.efficiency_at(state, pfad, 662.0)
    aussen = driver.efficiency_at(state, pfad, 60.0)
    skalar1 = driver.efficiency_at(
        GuiState(rows=[SpectrumRow(file_path=pfad)]), pfad, 662.0)
    assert aussen[0] is None and skalar1[0] is None
    return ["662 keV", "$\\varepsilon$ = %s ± %s" % (de(eps, 6), de(s_eps, 6)),
            "`%s`" % text, "60 keV", "`%s`" % aussen[2], "`%s`" % skalar1[2]]


@beispiel
def b_zf_zeitstempel(tmp_path):
    from datetime import datetime
    from plotspe.core import decay
    ende = datetime(2026, 11, 30, 15, 0, 0)
    beginn = decay.start_from_stamp(ende, 3600, stamp_is_end=True)
    mea = decay.parse_date_mea("11/30/2026 14:00:00")
    assert beginn == mea
    return ["`11/30/2026 14:00:00`", "`%s`" % decay.format_timestamp(ende),
            "`%s`" % decay.format_timestamp(beginn)]


# --- Batch-Auswertung und Exporte -------------------------------------------- #
def _batch_peakzeile():
    from plotspe.core import batch_eval
    einst = batch_eval.EvalSettings(mode="peaks", energies_kev=(661.66,),
                                    tolerance_kev=3.0)
    (zeile,) = batch_eval.evaluate_spectrum(_batch_spektrum(), einst)
    return einst, zeile


@beispiel
def b_ba_suchfenster(tmp_path):
    from plotspe.core import batch_eval
    from plotspe.core.units import energy_to_channel
    einst = batch_eval.EvalSettings()
    fwhm = batch_eval._fwhm_channels(K_PEAK, 661.66, einst.fwhm_kev)
    c_lo = energy_to_channel(K_PEAK, 661.66 - 3.0)
    c_hi = energy_to_channel(K_PEAK, 661.66 + 3.0)
    treffer = [p for p in batch_eval.find_peaks(_batch_spektrum().counts,
                                                fwhm=max(2, round(fwhm)))
               if c_lo <= p <= c_hi]
    return ["%s keV" % de(einst.fwhm_kev, 0), "%s keV" % de(einst.tolerance_kev, 0),
            "$\\mathrm{FWHM}_c$ = %s" % de(fwhm, 3),
            "%s … %s" % (de(c_lo, 2), de(c_hi, 2)),
            "Kanal %s" % ", ".join(str(p) for p in treffer)]


@beispiel
def b_ba_fenster(tmp_path):
    einst, z = _batch_peakzeile()
    assert z.status == "ok"
    seite = max(einst.width_fwhm * z.fwhm_ch, einst.min_side_channels)
    assert z.lo == math.floor(z.centroid_ch - seite) - einst.edge_channels
    assert z.hi == math.ceil(z.centroid_ch + seite) + einst.edge_channels
    return ["$\\mu$ = %s" % de(z.centroid_ch, 3), "FWHM = %s" % de(z.fwhm_ch, 3),
            "$s$ = %s" % de(seite, 3), "`%d %d`" % (z.lo, z.hi),
            "Netto %s ± %s" % (de(z.net, 1), de(z.net_sigma, 1)),
            "Fitfläche %s ± %s" % (de(z.fit_area, 1), de(z.fit_area_sigma, 1)),
            "%s keV" % de(z.deviation_kev, 3)]


@beispiel
def b_ba_text(tmp_path):
    from plotspe.core import batch_eval
    _einst, z = _batch_peakzeile()
    werte = {name: batch_eval.format_value(getattr(z, name), art)
             for _kopf, name, art in batch_eval.COLUMNS}
    return ["%d Spalten" % len(batch_eval.COLUMNS)] + [
        "`%s`" % werte[n] for n in ("centroid_kev", "net", "net_sigma",
                                     "net_rate", "fit_rate_sigma", "fwhm_ch")]


#: die Formelzellen der Excel-Mappe, wie sie im Text stehen
def _mappe():
    from plotspe.core import xlsx_export as xl
    spec = xl.XlsxSpectrum(
        source="a.spe", counts=[0] * ROI_LO + ROI_KANAELE + [0] * 10,
        live_time=600, real_time=620, koeff=K_ROI,
        efficiency=xl.XlsxEfficiency("curve", 1.0, (-0.45, -0.36, -0.03), 100.0, 1500.0),
        rois=[("file", ROI_LO, ROI_HI)], decay={0: xl.XlsxNuclide(
            "Tc-99m", 21600.0, 0.89, 140.5)})
    return xl.build_workbook(spec, version="x")


def _ist_formel(zelle):
    return isinstance(zelle.value, str) and zelle.value.startswith("=")


@beispiel
def b_ba_excel_zellen(tmp_path):
    from openpyxl.utils import get_column_letter
    wb = _mappe()

    def spalten(blatt, formel):
        ws = wb[blatt]
        return [get_column_letter(c) for c in range(1, ws.max_column + 1)
                if _ist_formel(ws.cell(row=2, column=c)) == formel
                and ws.cell(row=2, column=c).value is not None]

    def namen(formel=None, eingabe=None):
        out = []
        for name, dn in wb.defined_names.items():
            blatt, adresse = dn.attr_text.split("!")
            if blatt != "Parameters":
                continue
            zelle = wb[blatt][adresse.replace("$", "")]
            gelb = zelle.fill.fgColor.rgb.endswith("FFF2CC")
            if formel is not None and _ist_formel(zelle) == formel and not gelb:
                out.append(name)
            if eingabe and gelb:
                out.append(name)
        return out
    return ["Formeln: " + ", ".join(spalten("Spectrum", True)),
            "Werte: " + ", ".join(spalten("Spectrum", False)),
            "Formeln: " + ", ".join(spalten("ROIs", True)),
            "Werte: " + ", ".join(spalten("ROIs", False)),
            "Formeln: " + ", ".join("`%s`" % n for n in namen(formel=True)),
            "Eingaben: " + ", ".join("`%s`" % n for n in namen(eingabe=True))]


@beispiel
def b_ba_excel_schwerpunkt(tmp_path):
    from plotspe.core import xlsx_export as xl
    s = _roi_stats()
    n, w = s.edge_channels, s.hi - s.lo + 1
    u = sum((ROI_LO + i) * c for i, c in enumerate(ROI_KANAELE))
    m = (s.lo + s.hi) / 2
    steigung = (sum(ROI_KANAELE[-n:]) / n - sum(ROI_KANAELE[:n]) / n) / (w - n)
    excel = (u - s.background * m - steigung * w * (w * w - 1) / 12) / s.net
    assert excel == pytest.approx(s.centroid_ch, abs=1e-9)
    formel = dict((c[0], c[4]) for c in xl._ROI_COLUMNS)["J"]
    assert "{V}*{Q}*({Q}^2-1)/12" in formel
    return ["$U$ = %d" % u, "$m$ = %s" % de(m, 0), "$s$ = %s" % de(steigung, 4),
            "%s" % de(excel, 3)]


@beispiel
def b_ba_excel_zerfall(tmp_path):
    from plotspe.core import decay
    from plotspe.core import xlsx_export as xl
    formel = dict((c[0], c[4]) for c in xl._DECAY_COLUMNS)["AC"]
    assert "IF({AB}*RealTime>0.0001," in formel
    assert "1+{AB}*RealTime/2+({AB}*RealTime)^2/12" in formel
    lam = decay.decay_constant(decay.half_life_seconds(30.0, "a")[0])
    x = lam * 3600
    reihe = 1 + x / 2 + x * x / 12
    assert reihe == pytest.approx(decay.measurement_factor(lam, 3600), rel=1e-15)
    return ["$x \\le 10^{-4}$", de(reihe, 7)]


@beispiel
def b_ba_hdtv(tmp_path):
    from plotspe.core.export import export_hdtv_files
    pfad = _spe(tmp_path / "a.spe", [5, 7, 9], 100, 100, koeff=K_ROI)
    export_hdtv_files([pfad])
    cal = (tmp_path / "a.spe-hdtv.spc_cal").read_text(encoding="utf-8").strip()
    one = (tmp_path / "a.spe-hdtv.cal").read_text(encoding="utf-8").strip()
    lines = (tmp_path / "a.spe-hdtv.spc").read_text(encoding="utf-8").splitlines()
    spc = [z for z in lines if not z.startswith("#")]
    live = [z for z in lines if z.startswith("# Live")]
    return ["`%s`" % " ".join(cal.split()), "`%s`" % one,
            "(%s)" % "; ".join(spc), "`%s`" % live[0]]


# --- Automatik und Konfiguration (Tabellen über den Code) ------------------- #
def _abschnitt(text, kopf):
    """Der Text unter der Überschrift *kopf* bis zur nächsten gleich hohen."""
    start = text.index(kopf)
    ebene = kopf.split(" ")[0]
    rest = text[start + len(kopf):]
    m = re.search(r"^%s " % re.escape(ebene), rest, re.M)
    return rest[:m.start()] if m else rest


def _zellen(abschnitt, spalte):
    """Die ``Code``-Einträge der Tabellenspalte *spalte* (0-basiert)."""
    out = []
    for zeile in abschnitt.splitlines():
        if not zeile.startswith("|") or zeile.startswith("|---"):
            continue
        teile = [t.strip() for t in zeile.strip("|").split("|")]
        if len(teile) > spalte:
            out += re.findall(r"`([^`]+)`", teile[spalte])
    return out


def _modi_im_text():
    return _zellen(_abschnitt(_text("automatik.md"), "### Alle Modi"), 0)


def _zeilenschluessel():
    from plotspe.gui_modern.state import GuiState, SpectrumRow
    config1, _c2 = GuiState(rows=[SpectrumRow(file_path="x.spe", show_roi=False)]
                            ).to_config([], [{}])
    return list(config1[0])


def _schluessel_im_text(kopf, spalte):
    return _zellen(_abschnitt(_text("automatik.md"), kopf), spalte)


@beispiel
def b_au_modi(tmp_path):
    from plotspe import automation
    modi = _modi_im_text()
    assert sorted(modi) == sorted(automation._DISPATCH), (
        sorted(set(modi) ^ set(automation._DISPATCH)))
    assert len(modi) == len(set(modi))
    return ["%d Modi" % len(automation._DISPATCH)]


@beispiel
def b_au_schluessel(tmp_path):
    import plotSPE
    from plotspe.gui_modern import config_bridge
    zeilen = _schluessel_im_text("### `config1`", 0)
    einst = _schluessel_im_text("### `config2[0]`", 1)
    weitere = _schluessel_im_text("### Weitere Schlüssel", 0)
    assert sorted(zeilen) == sorted(_zeilenschluessel())
    assert sorted(einst) == sorted(plotSPE.EXTRA_CONFIG[0]), (
        sorted(set(einst) ^ set(plotSPE.EXTRA_CONFIG[0])))
    assert sorted(weitere) == sorted(config_bridge._MODERN_KEYS)
    return ["%d Zeilenschlüssel" % len(zeilen), "%d Einstellungen" % len(einst),
            "%d weitere" % len(weitere)]


def test_alte_modusnamen_stimmen():
    from plotspe.core import configfile
    text = " ".join(_text("automatik.md").split())
    for alt, neu in configfile.LEGACY_AUTOMATION_MODES.items():
        assert "`%s`" % alt in text and "`%s`" % neu in text


def _bloecke():
    bloecke = {}
    for name in KAPITEL + TABELLEN_KAPITEL:
        text = _text(name)
        for m in MARKER.finditer(text):
            rest = text[m.end():]
            ende = BLOCKENDE.search(rest)
            assert m.group(1) not in bloecke, "Beispiel %s doppelt" % m.group(1)
            bloecke[m.group(1)] = rest[:ende.start()] if ende else rest
    return bloecke


def test_text_und_test_kennen_dieselben_beispiele():
    assert set(_bloecke()) == set(BEISPIELE)


def test_beispiel_ids_eindeutig_ueber_das_ganze_handbuch():
    alle = []
    for p in HANDBUCH.glob("*.md"):
        alle += MARKER.findall(p.read_text(encoding="utf-8"))
    doppelt = sorted({b for b in alle if alle.count(b) > 1})
    assert not doppelt, doppelt


@pytest.mark.parametrize("bid", sorted(BEISPIELE))
def test_beispiel_stimmt_mit_code(bid, tmp_path):
    block = _bloecke().get(bid)
    assert block is not None, "Beispiel %s fehlt im Text" % bid
    block = " ".join(block.split())        # Zeilenumbrüche zählen nicht
    for erwartet in BEISPIELE[bid](tmp_path):
        assert erwartet in block, "%s: %r steht nicht im Beispiel" % (bid, erwartet)


# --------------------------------------------------------------------------- #
# Bau: -W, offline
# --------------------------------------------------------------------------- #
@pytest.mark.skipif(not A035._sphinx_da(), reason="Sphinx/myst/mathjax-offline "
                    "fehlen (requirements-docs.txt)")
def test_bau_ohne_warnungen_und_offline(tmp_path):
    ziel = tmp_path / "html"
    lauf = subprocess.run(
        [sys.executable, str(HANDBUCH / "bauen.py"), "--neu", "--ziel", str(ziel)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=600)
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert "WARNING" not in lauf.stderr.upper().replace("WARNINGS", ""), lauf.stderr
    extern = re.compile(r"^(?:[a-z][a-z0-9+.-]*:)?//", re.I)
    for name in KAPITEL + TABELLEN_KAPITEL:
        html = (ziel / (name[:-3] + ".html")).read_text(encoding="utf-8")
        quellen = (re.findall(r"<(?:script|img|iframe|source)\b[^>]*\ssrc=\"([^\"]*)\"", html)
                   + re.findall(r"<link\b[^>]*\shref=\"([^\"]*)\"", html))
        for url in quellen:
            assert not extern.match(url), (name, url)
        if name in KAPITEL:
            assert "_static/mathjax/tex-chtml.js" in html, name
            assert 'class="math' in html, name
    # A036 Punkt 9 (html_show_sphinx = False): kein "Powered by Sphinx" im Fuß
    fuss = (ziel / "index.html").read_text(encoding="utf-8")
    assert "Powered by" not in fuss and "sphinx-doc.org" not in fuss
