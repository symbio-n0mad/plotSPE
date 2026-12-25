"""A035: das HTML-Handbuch (docs/handbuch) stimmt mit dem Code überein.

* Jede Stelle ```Datei.py:Funktion``` im Handbuch nennt eine Funktion, Klasse,
  Methode oder Konstante, die es im Code gibt (per ast, ohne Import) — wird
  sie umbenannt, ist dieser Test rot.
* Jede Formel (``$$ … $$``) der A035-Kapitel nennt ihre Umsetzung und hat ein
  Zahlenbeispiel.
* Jedes Zahlenbeispiel (Markierung ``% beispiel: <id>`` im Markdown, für den
  Leser unsichtbar) wird hier mit dem Code nachgerechnet; die Zahlen müssen so
  im Text stehen (Beispiel im Text = Testwert). Text und Test kennen dieselben
  Beispiele.
* Das Handbuch baut mit ``sphinx-build -W`` (über ``bauen.py``) und lädt nichts
  aus dem Netz (MathJax lokal) — übersprungen, wenn Sphinx fehlt.
"""

import ast
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HANDBUCH = ROOT / "docs" / "handbuch"
KAPITEL = ("ueberblick.md", "energiekalibrierung.md", "effizienz.md",
           "rebinning.md", "verrechnen.md")

REF = re.compile(r"`((?:plotspe/[\w/]+|plotSPE)\.py):([A-Za-z_][\w.]*)`")
MARKER = re.compile(r"^% beispiel: ([\w-]+)[ \t]*$", re.M)
FORMEL = re.compile(r"^\$\$[ \t]*\n.*?^\$\$.*?$", re.M | re.S)
# ein Beispielblock endet an der nächsten Markierung, Formel oder Überschrift
BLOCKENDE = re.compile(r"^(?:% beispiel:|\$\$|#)", re.M)


def _text(name):
    return (HANDBUCH / name).read_text(encoding="utf-8")


def _quellen():
    return sorted(p for p in HANDBUCH.rglob("*.md") if "_build" not in p.parts)


def _definiert(datei, qualname):
    """True, wenn *qualname* (``f``, ``Klasse.methode``, ``KONSTANTE``) in
    *datei* definiert ist."""
    baum = ast.parse((ROOT / datei).read_text(encoding="utf-8"))
    koerper = baum.body
    teile = qualname.split(".")
    for i, teil in enumerate(teile):
        treffer = None
        for knoten in koerper:
            if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef,
                                   ast.ClassDef)) and knoten.name == teil:
                treffer = knoten
            elif i == len(teile) - 1 and isinstance(knoten, ast.Assign):
                if any(isinstance(t, ast.Name) and t.id == teil
                       for t in knoten.targets):
                    treffer = knoten
            elif (i == len(teile) - 1 and isinstance(knoten, ast.AnnAssign)
                  and isinstance(knoten.target, ast.Name)
                  and knoten.target.id == teil):
                treffer = knoten
        if treffer is None:
            return False
        koerper = getattr(treffer, "body", [])
    return True


# --------------------------------------------------------------------------- #
# Quellen und Verweise
# --------------------------------------------------------------------------- #
def test_geruest_vorhanden():
    for name in ("conf.py", "index.md", "bauen.py"):
        assert (HANDBUCH / name).is_file(), name
    index = _text("index.md")
    for name in KAPITEL:
        assert (HANDBUCH / name).is_file(), name
        assert "\n" + name[:-3] + "\n" in index, "%s fehlt im toctree" % name
    assert (ROOT / "requirements-docs.txt").is_file()
    assert "docs/handbuch/_build/" in (ROOT / ".gitignore").read_text(encoding="utf-8")


def test_genannte_funktionen_existieren():
    verweise = {(d, q) for p in _quellen() for d, q in REF.findall(
        p.read_text(encoding="utf-8"))}
    assert len(verweise) >= 5
    fehlt = sorted("%s:%s" % v for v in verweise if not _definiert(*v))
    assert not fehlt, "im Handbuch genannt, im Code nicht definiert: %s" % fehlt


def test_verweis_pruefung_erkennt_umbenennung():
    assert _definiert("plotspe/core/calibrate.py", "CalFit.predict_sigma")
    assert _definiert("plotspe/core/calibrate.py", "CONDITION_LIMIT")
    assert not _definiert("plotspe/core/calibrate.py", "CalFit.predict_sigmas")
    assert not _definiert("plotspe/core/calibrate.py", "fit_energy_calib")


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
def de(wert, stellen):
    """Zahl mit Dezimalkomma, wie sie im Handbuch steht."""
    return ("%.*f" % (stellen, wert)).replace(".", ",")


def liste(werte, stellen=0):
    return "(" + "; ".join(de(w, stellen) for w in werte) + ")"


BEISPIELE = {}


def beispiel(fn):
    BEISPIELE[fn.__name__[2:].replace("_", "-")] = fn
    return fn


@beispiel
def b_ue_totzeit(tmp_path):
    from plotspe.gui_modern import driver
    return ["3540 s", "3600 s", de(driver._dead_percent(3540, 3600, 3), 3) + " %"]


# --- Energiekalibrierung ---------------------------------------------------- #
K_BSP = (1.2, 0.5, 2e-6)
PUNKTE = ((119.80, 59.54), (1324.02, 661.657), (2347.12, 1173.228),
          (2665.71, 1332.492))


def _cal_fit(sigma=None, grad=1):
    from plotspe.core.calibrate import CalPoint, fit_energy_calibration
    return fit_energy_calibration(
        [CalPoint(c, None, e, sigma) for c, e in PUNKTE], degree=grad)


def _spe(pfad, counts, live, real, koeff=(0.0, 1.0, 0.0), rois=()):
    """Eine kleine .spe wie Maestro sie schreibt."""
    zeilen = ["$SPEC_ID:", "beispiel", "$SPEC_REM:", "DET# 1", "$DATE_MEA:",
              "01/01/2024 00:00:00", "$MEAS_TIM:", "%d %d" % (live, real),
              "$DATA:", "0 %d" % (len(counts) - 1)]
    zeilen += ["%8d" % c for c in counts]
    zeilen += ["$ROI:", str(len(rois))] + ["%d %d" % r for r in rois]
    zeilen += ["$PRESETS:", "Live Time", str(live), "0",
               "$ENER_FIT:", "%r %r" % tuple(koeff[:2]),
               "$MCA_CAL:", "3", "%r %r %r" % tuple(koeff),
               "$SHAPE_CAL:", "3", "1.0 0.0 0.0"]
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    return str(pfad)


@beispiel
def b_ek_polynom(tmp_path):
    from plotspe.core import calibrate, rebin, units
    e = calibrate._polyval(K_BSP, 1000)
    assert e == pytest.approx(units.channel_to_energy(K_BSP, 1000))
    assert e == pytest.approx(float(rebin._poly(1000, K_BSP)))
    return [de(e, 1) + " keV"]


@beispiel
def b_ek_uebertrag(tmp_path):
    from plotspe.core import energy_cal
    from plotspe.core.spectrum_math import koeff_of_spe
    from plotspe.gui_modern import driver
    erste = [None] * 12
    erste[7], erste[6] = ["3", "0.1 0.5 2e-06"], "0.1 0.5"
    zweite = [None] * 12
    zweite[7], zweite[6] = ["2", "0.3 0.6"], "0.3 0.6"
    dritte = [None] * 12
    dritte[7] = []
    cals = energy_cal.resolve_all([erste, zweite, dritte])
    # der Plot (Strings fürs gnuplot-Skript) rechnet mit denselben Zahlen
    plot = driver._resolve_koeff_for(None, "x.spe", zweite, driver._resolve_koeff_for(
        None, "x.spe", erste, ("0", "1", "0")))
    assert tuple(float(k) for k in plot) == cals[1].koeff == koeff_of_spe(zweite)
    assert cals[2].source == energy_cal.SOURCE_CARRIED
    return ["`0.1 0.5 2e-06`", "`0.3 0.6`", "`%r`" % (cals[1].koeff,),
            "`%r`" % (cals[2].koeff,)]


@beispiel
def b_ek_rand(tmp_path):
    from plotspe.core import rebin
    raender = rebin._channel_edges(1001, K_BSP)
    links, rechts = float(raender[1000]), float(raender[1001])
    k0, k1, k2 = K_BSP
    mitte = k0 + k1 * 1000 + k2 * (1000 ** 2 + 0.25)
    assert mitte == pytest.approx((links + rechts) / 2, abs=1e-9)
    assert rechts - links == pytest.approx(k1 + 2 * k2 * 1000)
    return [de(links, 3) + " keV", de(rechts, 3) + " keV",
            de(mitte, 7) + " keV", de(mitte - 503.2, 7) + " keV",
            de(rechts - links, 3) + " keV"]


@beispiel
def b_ek_fit(tmp_path):
    fit = _cal_fit()
    werte = [de(r.residual_kev, 4) for r in fit.residuals]
    werte += [de(c, 2) for c, _ in PUNKTE]
    return werte + ["$k_0$ = " + de(fit.coeffs[0], 4) + " keV",
                    "$k_1$ = " + de(fit.coeffs[1], 7) + " keV/Kanal",
                    "$\\chi^2$ = " + de(fit.chi2, 6) + " keV²",
                    "$\\nu$ = %d" % fit.ndf]


@beispiel
def b_ek_band(tmp_path):
    fit = _cal_fit(sigma=0.05)
    eng = _cal_fit(sigma=0.005)
    assert fit.chi2 / fit.ndf < 1                     # s = 1: ungeskaliert
    # A037: ein Zehntel der σ -> ungeskaliert ein Zehntel des Bandes, dann
    # mal sqrt(s) mit s = χ²/ν (von Hand, nicht aus dem Code)
    s = eng.chi2 / eng.ndf
    roh = fit.predict_sigma(2000) / 10
    assert eng.predict_sigma(2000) == pytest.approx(roh * s ** 0.5)
    assert _cal_fit().predict_sigma(2000) is None     # ohne σ: kein Band
    return ["$\\chi^2$ = " + de(fit.chi2, 3), "($\\nu$ = %d)" % fit.ndf,
            "$E(2000)$ = " + de(fit.predict(2000), 3) + " keV",
            "$\\sigma_E(2000)$ = " + de(fit.predict_sigma(2000), 4) + " keV",
            "$\\chi^2$ = " + de(eng.chi2, 2), "$s$ = " + de(s, 3),
            "$\\sigma_E(2000)$ = " + de(eng.predict_sigma(2000), 5) + " keV",
            de(roh, 5) + " keV", "kein Band"]


@beispiel
def b_ek_newton(tmp_path):
    from plotspe.core.calibrate import energy_to_channel
    start = (503.2 - K_BSP[0]) / K_BSP[1]
    return ["$c_0$ = " + de(start, 1),
            "$c$ = " + de(energy_to_channel(K_BSP, 503.2), 3)]


@beispiel
def b_ek_wurzel(tmp_path):
    from plotspe.core.units import energy_to_channel
    return ["$c$ = " + de(energy_to_channel(K_BSP, 503.2), 3)]


@beispiel
def b_ek_anwenden(tmp_path):
    from plotspe.gui_modern import driver
    from plotspe.gui_modern.state import GuiState
    pfad = _spe(tmp_path / "a.spe", [1, 2, 3, 4], 100, 110)
    state = GuiState()
    state.set_energy_cal(pfad, _cal_fit().coeffs)
    _name, spe, _counts, _live, _real = driver.calibrated_spectrum(
        state, pfad, "out.spe")
    fuss = spe[11]
    mca = fuss[fuss.index("$MCA_CAL:") + 2]
    ener = fuss[fuss.index("$ENER_FIT:") + 1]
    assert fuss[fuss.index("$MCA_CAL:") + 1] == "3"
    return ["`%s`" % mca, "`%s`" % ener]


@beispiel
def b_ek_einheiten(tmp_path):
    from plotspe.core import units
    return ["$hc$ = " + de(units.HC_KEV_NM, 7) + " keV·nm",
            "$\\lambda$ = " + de(units.unit("pm").from_kev(661.657), 4) + " pm",
            "$f$ = " + de(units.unit("EHz").from_kev(661.657), 2) + " EHz"]


@beispiel
def b_ek_y2_umrechnung(tmp_path):
    import math
    from plotspe.core import axis_transform as T
    lin = T.scale_of("linear", "0,5", "3")
    tics = T.y2_tics(lin, 0.0, 1200.0)
    assert [lbl for _, lbl in tics] == ["100", "200", "300", "400", "500", "600"]
    f = T.parse_formula("7*sqrt(y)/sin(y)")
    a, b = 1.0, 1.5                    # sin y = 2y cos y, unabhängig gesucht
    for _ in range(80):
        m = 0.5 * (a + b)
        a, b = (m, b) if math.sin(m) - 2 * m * math.cos(m) < 0 else (a, m)
    formel = T.Y2Scale(T.FORMULA, formula=f)
    kipp = formel.on(1.0, 3.0).problem
    pol = formel.on(1.0, 4.0).problem
    assert pol.key == "msg.core.y2.pole"
    assert float(pol.values["at"]) == pytest.approx(math.pi, abs=0.01)
    tick20 = dict((lbl, y) for y, lbl in T.y2_tics(formel, 1.2, 3.0))["20"]
    wurzel = T.y2_tics(T.Y2Scale(T.FORMULA, formula=T.parse_formula("sqrt(y)")),
                       -5.0, 100.0)
    return ["an den y1-Höhen %s, %s, …, %s" % (de(tics[0][0], 0),
                                               de(tics[1][0], 0),
                                               de(tics[-1][0], 0)),
            "gehört y = " + de(lin.on(0, 1200).to_y1(503.0), 0),
            "fällt von " + de(float(f(1.0)), 4) + " bei y = 1",
            "auf " + de(float(f(a)), 4) + " bei y ≈ " + de(a, 3),
            "steigt dann auf " + de(float(f(3.0)), 3) + " bei y = 3",
            "„turns at y ≈ " + kipp.values["at"] + "“",
            "der Tick 20 sitzt bei y = " + de(tick20, 4),
            "Ticks " + ", ".join(lbl for _, lbl in wurzel) + ", keiner unter",
            "Ticks " + ", ".join(lbl.replace(".", ",") for _, lbl in T.y2_tics(
                T.Y2Scale(T.FORMULA, formula=T.parse_formula("1000/y")),
                20.0, 1200.0)) + " —"]

@beispiel
def b_ek_y2_vorgaben(tmp_path):
    from plotspe.core import nuclides
    from plotspe.core import y2_presets as Y
    # Beispielwerte: eine Linie mit I_γ = 80 % (eine Zahl, nicht aus einer
    # Datenbank)
    ig = 0.8
    counts = Y.activity(Y.Y1("a", 250.0), 0.02, ig).factor
    rate = Y.activity(Y.Y1("a", 250.0, per_second=True), 0.02, ig).factor
    eff = Y.activity(Y.Y1("a", 250.0, efficiency="0.02"), None, ig).factor
    kbq = Y.activity(Y.Y1("a", 250.0), 0.02, ig, "kBq").factor
    assert rate * 4 == pytest.approx(counts * 1000)
    assert eff * 50000 == pytest.approx(counts * 1000)
    return ["$I_\\gamma$ = " + de(ig * 100, 0) + " %",
            "ist $k$ = " + de(counts, 7) + " Bq je Count",
            "bei " + de(counts * 1000, 2) + " Bq (" + de(kbq * 1000, 5) + " kBq)",
            "(y = 4 1/s), ist $k$ = " + de(rate, 5),
            "(y = 50000) $k$ = " + de(eff, 9),
            "wieder " + de(rate * 4, 2) + " Bq",
            "ist $k$ = " + de(Y.rate(Y.Y1("a", 250.0)).factor, 3)
            + " je Count, also " + de(Y.rate(Y.Y1("a", 250.0)).factor * 1000, 0)
            + " 1/s"]


# --- Effizienz --------------------------------------------------------------- #
EFF_PUNKTE = ((121.78, 0.0520), (344.28, 0.0250), (778.90, 0.0128),
              (964.06, 0.0108), (1408.01, 0.0080))


def _eff_kurve(mit_sigma=True):
    from plotspe.core.efficiency import EffPoint, fit_efficiency
    return fit_efficiency([EffPoint(e, f, 0.02 * f if mit_sigma else None)
                           for e, f in EFF_PUNKTE], degree=2)


@beispiel
def b_ef_modell(tmp_path):
    kurve = _eff_kurve()
    b = ["$b_%d$ = %s" % (i, de(v, 6)) for i, v in enumerate(kurve.coeffs)]
    return b + ["= " + de(kurve.eval(661.657), 6)]


@beispiel
def b_ef_bereich(tmp_path):
    kurve = _eff_kurve()
    assert kurve.eval(50.0) is None
    return [de(kurve.e_min_kev, 2) + " keV", de(kurve.e_max_kev, 2) + " keV",
            de(kurve.eval(50.0, extrapolate=True), 4)]


@beispiel
def b_ef_fit(tmp_path):
    kurve = _eff_kurve()
    werte = [de(r.residual_log, 4) for r in kurve.residuals]
    werte += ["$b_%d$ = %s" % (i, de(v, 6)) for i, v in enumerate(kurve.coeffs)]
    return werte + ["$\\chi^2$ = " + de(kurve.chi2, 3), "$\\nu$ = %d" % kurve.ndf]


@beispiel
def b_ef_band(tmp_path):
    from plotspe.core.efficiency import EffPoint, fit_efficiency
    kurve = _eff_kurve()
    eng = fit_efficiency([EffPoint(e, f, 0.01 * f) for e, f in EFF_PUNKTE],
                         degree=2)
    e = 661.657
    sig = kurve.sigma(e)
    assert kurve.chi2 / kurve.ndf < 1                  # s = 1
    # halbe σ -> halbes ungeskaliertes Band, dann mal sqrt(χ²/ν) (A037)
    s = eng.chi2 / eng.ndf
    rel_roh = 100 * sig / kurve.eval(e) / 2
    assert 100 * eng.sigma(e) / eng.eval(e) == pytest.approx(rel_roh * s ** 0.5)
    assert _eff_kurve(mit_sigma=False).sigma(e) is None
    return ["= " + de(sig, 6), de(100 * sig / kurve.eval(e), 2) + " %",
            "$\\chi^2$ = " + de(eng.chi2, 3), "$s$ = " + de(s, 3),
            "= " + de(eng.sigma(e), 6),
            "(" + de(100 * eng.sigma(e) / eng.eval(e), 2) + " %",
            "ungeskaliert " + de(rel_roh, 2) + " %", "kein Band"]


@beispiel
def b_ef_punkte(tmp_path):
    from plotspe.core.efficiency import efficiency_points_from_rois
    (p,) = efficiency_points_from_rois(
        [{"centroid_kev": 661.9, "net": 12000.0, "net_sigma": 150.0}],
        5000.0, 600.0, [{"energy_kev": 661.657, "intensity_pct": 85.10,
                         "intensity_sigma_pct": 0.20}])
    assert p.energy_kev == 661.657
    return ["$\\varepsilon$ = " + de(p.efficiency, 7),
            "$\\sigma_\\varepsilon$ = " + de(p.sigma, 7),
            "(" + de(100 * p.sigma / p.efficiency, 3) + " %)"]


@beispiel
def b_ef_vektor(tmp_path):
    from plotspe.core.efficiency import EMPTY, channel_efficiencies
    koeff = (-0.35, 0.5, 0.0)
    kurve = _eff_kurve()
    vektor, arten = channel_efficiencies(kurve, koeff, 2000, "extrapolate")
    assert arten[100] == "extrapolated" and vektor[1] is EMPTY
    assert channel_efficiencies(kurve, koeff, 2000, "raw")[0][100] is None
    assert channel_efficiencies(kurve, koeff, 2000, "hide")[0][100] is EMPTY
    return [de(koeff[0] + koeff[1] * 1324, 2) + " keV",
            "= " + de(vektor[1324], 6),
            de(koeff[0] + koeff[1] * 100, 2) + " keV",
            "= " + de(vektor[100], 6),
            de(koeff[0] + koeff[1], 2) + " keV",
            "= " + de(kurve.eval(0.15, extrapolate=True), 3)]


@beispiel
def b_ef_teilen(tmp_path):
    from plotspe.core.spectrum_math import divide_by_efficiency
    (skalar,) = divide_by_efficiency([1234], 0.25)
    je_kanal = divide_by_efficiency([1000, 1000, 1000], [0.5, None, -2.0])
    return [de(skalar, 1), liste(je_kanal)]


# --- Vorgegebene Kurven (A044) ---------------------------------------------- #
def _vorgabe():
    from plotspe.core import efficiency_presets
    return efficiency_presets.DANIELE


def _keV(e):
    return ("%.4f" % e).rstrip("0").rstrip(".").replace(".", ",")


@beispiel
def b_ef_vorgabe_punkt(tmp_path):
    import math
    a0, lam, t = 11.66e-6 * 3.7e10, 7.3e-10, 1550448000
    rate = (1255081 - 5) / 300.0
    a_t = a0 * math.exp(-lam * t)
    eps = rate / (0.851 * a_t)
    (punkt,) = [p for p in _vorgabe().points if p.energy_kev == 661.657]
    assert eps == pytest.approx(punkt.efficiency, rel=1e-12)
    return ["$R$ = " + de(rate, 3), "$A_0$ = %d Bq" % round(a0),
            "$A(t)$ = " + de(a_t, 1) + " Bq", "$\\varepsilon$ = " + de(eps, 6)]


@beispiel
def b_ef_vorgabe_punkte(tmp_path):
    from plotspe.core.efficiency import fit_efficiency
    vorgabe = _vorgabe()
    kurve = fit_efficiency(vorgabe.points, degree=vorgabe.degree)
    zeilen = ["| %s | %s | %s | %s |" % (_keV(p.energy_kev), p.label.split()[0],
                                        de(p.efficiency, 4), de(r.residual_log, 3))
              for p, r in zip(vorgabe.points, kurve.residuals)]
    assert len(zeilen) == 12
    import math
    s = math.sqrt(kurve.chi2 / kurve.ndf)
    groesst = max(kurve.residuals, key=lambda r: abs(r.residual_log))
    return zeilen + ["etwa %d %%" % round(100 * s),
                     "%s keV, +%d %%" % (_keV(groesst.energy_kev),
                                         round(100 * math.expm1(groesst.residual_log)))]


@beispiel
def b_ef_vorgabe_grad(tmp_path):
    import math
    from plotspe.core.efficiency import fit_efficiency
    vorgabe = _vorgabe()
    punkte, n = list(vorgabe.points), len(vorgabe.points)
    zeilen, aic = [], {}
    for grad in range(1, 5):
        k = grad + 1
        kurve = fit_efficiency(punkte, degree=grad)
        rss = kurve.chi2
        aic[grad] = n * math.log(rss / n) + 2 * k
        bic = n * math.log(rss / n) + k * math.log(n)
        fehler = 0.0
        for i, p in enumerate(punkte):
            rest = fit_efficiency(punkte[:i] + punkte[i + 1:], degree=grad)
            fehler += (math.log(p.efficiency) - math.log(
                rest.eval(p.energy_kev, extrapolate=True))) ** 2
        zeilen.append("| %d | %s | %s | %s | %s |" % (
            grad, de(math.sqrt(rss / kurve.ndf), 3), de(aic[grad], 1),
            de(bic, 1), de(math.sqrt(fehler / n), 3)))
    assert min(aic, key=aic.get) == vorgabe.degree == 2
    return zeilen + ["Gewählt ist Grad %d" % vorgabe.degree]


@beispiel
def b_ef_vorgabe_kurve(tmp_path):
    kurve = _vorgabe().curve()
    assert kurve.eval(59.54) is None
    (weg,) = [p for p in _vorgabe().excluded if p.energy_kev == 59.54]
    return (["$b_%d$ = %s" % (i, de(v, 6)) for i, v in enumerate(kurve.coeffs)]
            + ["von %s keV bis %s keV" % (_keV(kurve.e_min_kev), _keV(kurve.e_max_kev)),
               "(662 keV) = " + de(kurve.eval(662.0), 6),
               "(1332 keV) = " + de(kurve.eval(1332.0), 6),
               de(kurve.eval(59.54, extrapolate=True), 4),
               "Messwert war " + de(weg.efficiency, 4)])


# --- Rebinning --------------------------------------------------------------- #
SIEBEN = (3, 5, 2, 7, 1, 4, 6)


def _rebin_datei(tmp_path, counts, faktor, koeff=(0.0, 1.0, 0.0), rois=()):
    from plotspe.gui_modern import driver
    from plotspe.gui_modern.state import GuiState, SpectrumRow
    pfad = _spe(tmp_path / "r.spe", counts, 100, 110, koeff, rois)
    state = GuiState(rows=[SpectrumRow(file_path=pfad)])
    _name, spe, zaehl, _l, _r = driver.rebin_spectrum(
        state, faktor, path=pfad, output_name=str(tmp_path / "o.spe"))
    fuss = spe[11]
    roi = fuss[fuss.index("$ROI:") + 2] if rois else None
    return zaehl, fuss, roi


@beispiel
def b_rb_summe(tmp_path):
    from plotspe.core.rebin import rebin
    zaehl, _fuss, _roi = _rebin_datei(tmp_path, SIEBEN, 3)
    assert zaehl == [round(v) for v in rebin(SIEBEN, 3)]
    return [liste(SIEBEN), liste(zaehl)]


@beispiel
def b_rb_kalibrierung(tmp_path):
    from plotspe.core.rebin import _poly, rebin_calibration
    k = rebin_calibration(K_BSP, 4)
    assert _poly(250, k) == pytest.approx(float(_poly(1001.5, K_BSP)))
    _z, fuss, _roi = _rebin_datei(tmp_path, [0] * 1100, 4, koeff=K_BSP)
    mca = fuss[fuss.index("$MCA_CAL:") + 2]
    assert "$SHAPE_CAL:" not in fuss          # A037: weggelassen
    return ["$k'_0$ = " + de(k[0], 7) + " keV",
            "$k'_1$ = " + de(k[1], 6) + " keV/Kanal",
            "$k'_2$ = " + de(k[2], 6) + " keV/Kanal²",
            de(float(_poly(250, k)), 3) + " keV", "`%s`" % mca]


@beispiel
def b_rb_rois(tmp_path):
    _z, _f, roi = _rebin_datei(tmp_path, [0] * 1100, 4, rois=[(1000, 1011)])
    return ["`1000 1011`", "`%s`" % roi]


@beispiel
def b_rb_roi_ende(tmp_path):
    zaehl, fuss, roi = _rebin_datei(tmp_path, SIEBEN, 3, rois=[(4, 6), (6, 6)])
    i = fuss.index("$ROI:")
    # von Hand: 4//3 = 1, 6//3 = 2 > m-1 = 1 -> "1 1"; 6//3 = 2 > 1 -> entfällt
    assert len(zaehl) == 2 and fuss[i + 1:i + 3] == ["1", "1 1"]
    assert fuss[i + 3] == "$PRESETS:"
    return ["`4 6`", "`6 6`", "`%s`" % roi, "`1 2`",
            "zählt danach %s" % fuss[i + 1]]


@beispiel
def b_rb_energie(tmp_path):
    from plotspe.core.rebin import _channel_edges, resample_by_energy
    quelle, ziel = (0.0, 1.0, 0.0), (0.25, 1.0, 0.0)
    werte = [float(v) for v in resample_by_energy([10, 20, 30, 40], quelle, ziel, 4)]
    rq, rz = _channel_edges(4, quelle), _channel_edges(4, ziel)
    return [liste([10, 20, 30, 40]),
            "(Ränder %s … %s keV)" % (de(rq[0], 1), de(rq[-1], 1)),
            "(Ränder %s … %s keV)" % (de(rz[0], 2), de(rz[-1], 2)),
            liste(werte, 1), de(sum(werte), 1) + " Counts",
            de(100 - sum(werte), 1) + " Counts"]


# --- Add/Subtract ------------------------------------------------------------ #
def _add_ab(tmp_path, divisoren=None):
    from plotspe.core.spectrum_math import combine_spectra
    a = _spe(tmp_path / "a.spe", [100, 37, 0, 5], 600, 620)
    b = _spe(tmp_path / "b.spe", [37, 13, 4, 6], 1200, 1250)
    return combine_spectra([a, b], divisoren)


def _sub_ab(tmp_path):
    from plotspe.core.spectrum_math import subtract_spectra_core
    a = _spe(tmp_path / "a.spe", [501, 250, 40, 3], 1200, 1230)
    b = _spe(tmp_path / "b.spe", [130, 100, 30, 10], 600, 615)
    return subtract_spectra_core([a, b])


@beispiel
def b_vr_add(tmp_path):
    zaehl, _ref, live, real = _add_ab(tmp_path)
    return ["(100; 37; 0; 5) mit 600 s Livetime und 620 s Realtime",
            "(37; 13; 4; 6) mit 1200 s und 1250 s",
            "Summe " + liste(zaehl), "Livetime %d s" % live, "Realtime %d s" % real]


@beispiel
def b_vr_add_eff(tmp_path):
    zaehl, ref, _l, _r = _add_ab(tmp_path, [0.5, 0.25])
    assert "efficiency-corrected" in ref[10][3]
    return ["0,5 (A)", "0,25 (B)", liste(zaehl)]


@beispiel
def b_vr_sub(tmp_path):
    zaehl, _ref, live, real = _sub_ab(tmp_path)
    return ["(501; 250; 40; 3) mit 1200 s Livetime, 1230 s Realtime",
            "(130; 100; 30; 10) mit 600 s und 615 s",
            "$N$ = " + liste(zaehl), "Livetime %s s" % live,
            "Realtime %s s" % real, "gerundet %d" % zaehl[0],
            "gerundet %d" % zaehl[3]]


@beispiel
def b_vr_sub_rundung(tmp_path):
    from plotspe.core.spectrum_math import subtract_spectra_core
    dateien = [_spe(tmp_path / ("%s.spe" % n), [c], t, t)
               for n, c, t in (("a", 3, 1200), ("b", 0, 600), ("c", 1, 1200))]
    (n,), _ref, _l, _r = subtract_spectra_core(dateien)
    assert 0.5 * 3 - 0 - 0.5 * 1 == 1 == n        # A037: einmal gerundet
    return ["3 Counts in 1200 s", "0 Counts in 600 s", "1 Count in 1200 s",
            "schreibt %d" % n]


@beispiel
def b_vr_negativ(tmp_path):
    import plotSPE
    zaehl = _sub_ab(tmp_path)[0]
    assert plotSPE.check_and_handle_negatives(zaehl, subzero=True) == zaehl
    return [liste(zaehl), liste(plotSPE.check_and_handle_negatives(zaehl))]


@beispiel
def b_vr_add_ausgerichtet(tmp_path):
    from plotspe.core.rebin import resample_by_energy
    from plotspe.core.spectrum_math import combine_spectra_aligned
    a = _spe(tmp_path / "a.spe", [10, 20, 30, 40], 100, 100)
    b = _spe(tmp_path / "b.spe", [4, 8, 12, 16], 100, 100, koeff=(0.5, 1.0, 0.0))
    zaehl, _ref, _l, _r = combine_spectra_aligned([a, b])
    b_neu = [float(v) for v in resample_by_energy([4, 8, 12, 16], (0.5, 1.0, 0.0),
                                                  (0.0, 1.0, 0.0), 4)]
    return ["A (10; 20; 30; 40)", "B (4; 8; 12; 16)", "ist B " + liste(b_neu),
            liste(zaehl)]


@beispiel
def b_vr_sub_ausgerichtet(tmp_path):
    from plotspe.core.spectrum_math import subtract_spectra_aligned
    a = _spe(tmp_path / "a.spe", [100] * 4, 1000, 1000)
    b = _spe(tmp_path / "b.spe", [4, 8, 12, 16], 500, 500, koeff=(0.5, 1.0, 0.0))
    zaehl, _ref, live, _r = subtract_spectra_aligned([a, b])
    return ["(100; 100; 100; 100) mit 1000 s", "mit 500 s",
            "Ergebnis " + liste(zaehl), "Livetime %s s" % live]


@beispiel
def b_vr_roi(tmp_path):
    from plotspe.core.spectrum_math import map_rois_to_grid
    (verschoben,) = map_rois_to_grid(["6 10"], (0.3, 1.0, 0.0), (0.0, 1.0, 0.0), 20)
    (gleich,) = map_rois_to_grid(["6 10"], (0.0, 1.0, 0.0), (0.0, 1.0, 0.0), 20)
    return ["`6 10`", "$E = c$: `%s`" % verschoben, "bleibt sie `%s`" % gleich]


@beispiel
def b_vr_warnung(tmp_path):
    from plotspe.core.spectrum_math import calibrations_differ
    ref = (0.0, 0.5, 0.0)
    assert calibrations_differ(ref, (0.0, 0.5001, 0.0), 8192)
    assert not calibrations_differ(ref, (0.1, 0.5, 0.0), 8192)
    assert calibrations_differ(ref, (0.3, 0.5, 0.0), 8192)
    return ["8192 Kanäle", "um " + de(0.0001 * 8191, 4) + " keV ab",
            "(" + de(0.5 / 2, 2) + " keV): Warnung"]


@beispiel
def b_vr_varianz(tmp_path):
    import math
    zaehl = _sub_ab(tmp_path)[0]
    r_a, r_b = 600 / 1200, 600 / 600
    var = r_a ** 2 * 501 + r_b ** 2 * 130
    return ["$N$ = %d" % zaehl[0], "= " + de(var, 2), "$\\sigma$ = " + de(math.sqrt(var), 2),
            "= " + de(math.sqrt(zaehl[0]), 2)]


def _bloecke():
    bloecke = {}
    for name in KAPITEL:
        text = _text(name)
        for m in MARKER.finditer(text):
            rest = text[m.end():]
            ende = BLOCKENDE.search(rest)
            assert m.group(1) not in bloecke, "Beispiel %s doppelt" % m.group(1)
            bloecke[m.group(1)] = rest[:ende.start()] if ende else rest
    return bloecke


def test_text_und_test_kennen_dieselben_beispiele():
    assert set(_bloecke()) == set(BEISPIELE)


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
def _sphinx_da():
    return all(importlib.util.find_spec(m) is not None
               for m in ("sphinx", "myst_parser", "sphinx-mathjax-offline"))


@pytest.mark.skipif(not _sphinx_da(), reason="Sphinx/myst/mathjax-offline fehlen "
                    "(requirements-docs.txt)")
def test_bau_ohne_warnungen_und_offline(tmp_path):
    ziel = tmp_path / "html"
    lauf = subprocess.run(
        [sys.executable, str(HANDBUCH / "bauen.py"), "--neu", "--ziel", str(ziel)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=600)
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert "WARNING" not in lauf.stderr.upper().replace("WARNINGS", ""), lauf.stderr
    assert (ziel / "_static" / "mathjax" / "tex-chtml.js").is_file()
    extern = re.compile(r"^(?:[a-z][a-z0-9+.-]*:)?//", re.I)
    for seite in ziel.rglob("*.html"):
        html = seite.read_text(encoding="utf-8")
        quellen = (re.findall(r"<(?:script|img|iframe|source)\b[^>]*\ssrc=\"([^\"]*)\"", html)
                   + re.findall(r"<link\b[^>]*\shref=\"([^\"]*)\"", html))
        for url in quellen:
            assert not extern.match(url), (seite.name, url)
    for name in KAPITEL:
        html = (ziel / (name[:-3] + ".html")).read_text(encoding="utf-8")
        assert "_static/mathjax/tex-chtml.js" in html, name
        assert 'class="math' in html, name
