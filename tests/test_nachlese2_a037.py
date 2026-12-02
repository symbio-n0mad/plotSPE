"""A037 Punkt 1-2: EINE Kalibrier-Regel quer über alle Wege.

Punkt 1: der Kalibrier-Override wirkt in Plot, Add/Subtract (Warnung und
energie-ausgerichtet), Rebin und Batch-Auswertung gleich — dieselbe Datei
mit Override ergibt überall dieselbe Energie.
Punkt 2: eine Datei mit eigener linearer Kalibrierung übernimmt nie k2 der
Datei darüber; nur eine Datei ganz ohne Kalibrierung erbt (Übertrag).

Die Sollwerte sind von Hand gerechnet (Kommentare), nicht vom Code
abgeschrieben.
"""

import pytest

import plotSPE
from plotspe.core import batch_eval as B
from plotspe.core import energy_cal
from plotspe.core.spe import parse_file
from plotspe.gui_modern import driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

#: Override der Datei b: E = 0,5 + 2 c (keV); die Datei selbst sagt E = c
OVERRIDE = (0.5, 2.0, 0.0)
COUNTS_B = [10, 20, 30, 40, 50, 60, 70, 80]


def _spe(path, counts, mca=None, ener_fit=None, live=100, real=110,
         rois=("2 5",), mca_count="3"):
    zeilen = ["$SPEC_ID:", "s", "$MEAS_TIM:", "%d %d" % (live, real),
              "$DATA:", "0 %d" % (len(counts) - 1)]
    zeilen += ["       %d" % c for c in counts]
    zeilen += ["$ROI:", str(len(rois))] + list(rois)
    if ener_fit is not None:
        zeilen += ["$ENER_FIT:", ener_fit]
    if mca is not None:
        zeilen += ["$MCA_CAL:", mca_count, mca]
    path.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    return str(path)


def _state(paths, overrides=None):
    st = GuiState(rows=[SpectrumRow(file_path=p) for p in paths],
                  settings=dict(plotSPE.EXTRA_CONFIG[0], outputname="erg"))
    for path, k in (overrides or {}).items():
        st.set_energy_cal(path, k)
    return st


def _energy(koeff, ch):
    k0, k1, k2 = koeff
    return k0 + k1 * ch + k2 * ch * ch


@pytest.fixture
def paar(tmp_path, monkeypatch):
    """b (mit Override, zuerst) und a (Datei-Kalibrierung = Override von b)."""
    monkeypatch.chdir(tmp_path)
    b = _spe(tmp_path / "b.spe", COUNTS_B, mca="0.0 1.0 0.0", ener_fit="0.0 1.0")
    a = _spe(tmp_path / "a.spe", [1] * 8, mca="0.5 2.0 0.0", ener_fit="0.5 2.0")
    return b, a, _state([b, a], {b: OVERRIDE})


def _write(result):
    out, temp, cl, lv, rt = result
    plotSPE.save_output_file(out, temp, cl, lv, rt)
    return parse_file(out)


# --------------------------------------------------------------------------- #
# Punkt 1: dieselbe Energie in Plot, Add, Subtract, Rebin, Batch
# --------------------------------------------------------------------------- #
def test_plot_nimmt_override(paar):
    b, _a, st = paar
    assert driver.spectrum_view(st, b)["koeff"] == OVERRIDE
    assert driver.plot_calibrations(st, [b])[0] == OVERRIDE


def test_add_ausgerichtet_nimmt_override(paar):
    b, _a, st = paar
    # a hat genau die Kalibrierung des Overrides von b: auf b's Gitter
    # umgerechnet bleibt a, wie es ist -> Summe kanalweise (10+1, 20+1, ...).
    # Ohne Override (b: E = c) läge a ganz woanders.
    back = _write(driver.add_spectra(st, energy_aligned=True))
    assert [int(c) for c in back[9]] == [c + 1 for c in COUNTS_B]
    # die Ergebnisdatei trägt den Override des ersten Spektrums: Kanal 3
    # liegt bei 0,5 + 2*3 = 6,5 keV wie im Plot
    assert _energy(energy_cal.own_calibration(back), 3) == pytest.approx(6.5)


def test_subtract_ausgerichtet_nimmt_override(paar):
    b, _a, st = paar
    # gleiche Livetime: b - a kanalweise = (9, 19, ..., 79)
    back = _write(driver.subtract_spectra(st, energy_aligned=True))
    assert [int(c) for c in back[9]] == [c - 1 for c in COUNTS_B]
    assert energy_cal.own_calibration(back) == OVERRIDE


def test_kanalweise_warnung_vergleicht_override(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    b = _spe(tmp_path / "b.spe", COUNTS_B, mca="0.0 1.0 0.0")
    a = _spe(tmp_path / "a.spe", [1] * 8, mca="0.0 1.0 0.0")
    # gleiche Datei-Kalibrierung: keine Warnung
    w = []
    driver.add_spectra(_state([b, a]), warnings=w)
    assert w == []
    # Override von a: E = 1,2 c; bei Kanal 3 liegen 3,6 statt 3 keV, mehr als
    # ein halber Kanal (0,5 keV) daneben -> Warnung, mit den Override-Zahlen
    w = []
    driver.add_spectra(_state([b, a], {a: (0.0, 1.2, 0.0)}), warnings=w)
    assert len(w) == 1 and "0 1.2 0" in w[0]
    w = []
    driver.subtract_spectra(_state([b, a], {a: (0.0, 1.2, 0.0)}), warnings=w)
    assert len(w) == 1


def test_rebin_nimmt_override(paar):
    b, _a, st = paar
    back = _write(driver.rebin_spectrum(st, 2, path=b))
    # k0' = k0 + k1*b = 0,5 + 2*0,5 = 1,5; k1' = 2*2 = 4
    k = energy_cal.own_calibration(back)
    assert k == pytest.approx((1.5, 4.0, 0.0))
    # neuer Kanal 1 = alte Kanäle 2..3, Mitte 2,5: E = 0,5 + 2*2,5 = 5,5 keV;
    # sein oberer Rand = oberer Rand des alten Kanals 3: 0,5 + 2*3,5 = 7,5
    assert _energy(k, 1) == pytest.approx(5.5)
    assert _energy(k, 1.5) == pytest.approx(7.5)


def test_rebin_schreibt_override_auch_ohne_kalibrierblock(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    s = _spe(tmp_path / "s.spe", COUNTS_B)               # ohne Kalibrierung
    back = _write(driver.rebin_spectrum(_state([s], {s: OVERRIDE}), 2, path=s))
    assert energy_cal.own_calibration(back) == pytest.approx((1.5, 4.0, 0.0))


def test_rebin_schreibt_keine_uebertragene_kalibrierung(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    a = _spe(tmp_path / "a.spe", COUNTS_B, mca="0.5 2.0 0.0")
    s = _spe(tmp_path / "s.spe", COUNTS_B)               # erbt im Plot von a
    st = _state([a, s])
    assert driver.plot_calibrations(st, [a, s])[1] == (0.5, 2.0, 0.0)
    back = _write(driver.rebin_spectrum(st, 2, path=s))
    assert energy_cal.own_calibration(back) is None


def test_batch_nimmt_override(paar):
    b, _a, st = paar
    settings = B.EvalSettings(mode=B.MODE_ROIS)
    rows = B.evaluate_files([b], settings,
                            overrides=driver.calibration_overrides(st, [b]))
    roi = [r for r in rows if r.roi_index == 1 and r.peak_index is None][0]
    # ROI 2..5: Kanalmitten 0,5 + 2*2 = 4,5 keV und 0,5 + 2*5 = 10,5 keV
    assert roi.lo_kev == pytest.approx(4.5)
    assert roi.hi_kev == pytest.approx(10.5)
    # ohne Override: die Datei (E = c)
    rows = B.evaluate_files([b], settings)
    roi = [r for r in rows if r.roi_index == 1 and r.peak_index is None][0]
    assert roi.lo_kev == pytest.approx(2.0)


def test_automatik_batch_nimmt_override(paar, monkeypatch):
    from plotspe import automation
    b, _a, st = paar
    gesehen = {}

    def fake_run(paths, settings, fmt, **kw):
        gesehen["overrides"] = kw.get("overrides")
        return "x.txt", []

    monkeypatch.setattr(B, "run_batch", fake_run)
    st.set("automation_var", "Auto ROI evaluation")
    automation._run_batch_eval(st, "rois")
    assert gesehen["overrides"] == [OVERRIDE, None]


def test_dieselbe_energie_ueberall(paar):
    """Punkt 1: Kanal 3 der Datei b mit Override liegt in Plot, Add,
    Rebin und Batch bei derselben Energie, 0,5 + 2*3 = 6,5 keV."""
    b, _a, st = paar
    soll = 6.5
    plot = _energy(driver.spectrum_view(st, b)["koeff"], 3)
    add = _energy(energy_cal.own_calibration(
        _write(driver.add_spectra(st, energy_aligned=True))), 3)
    # Rebin x1 gibt es nicht; x2: alter Kanal 3 ist die obere Hälfte des
    # neuen Kanals 1 -> seine Mitte liegt bei j = 1 + 1/4
    rebin = _energy(energy_cal.own_calibration(
        _write(driver.rebin_spectrum(st, 2, path=b))), 1.25)
    data = B.load_spectrum(b, driver.calibration_overrides(st, [b])[0])
    batch = _energy(data.koeff, 3)
    assert plot == add == pytest.approx(soll)
    assert rebin == pytest.approx(soll)
    assert batch == pytest.approx(soll)


# --------------------------------------------------------------------------- #
# Punkt 2: k2 nie von einer anderen Datei; Übertrag nur ohne Kalibrierung
# --------------------------------------------------------------------------- #
def test_lineare_datei_erbt_kein_k2(tmp_path):
    e = _spe(tmp_path / "e.spe", COUNTS_B, mca="0.1 0.5 2e-06")
    z = _spe(tmp_path / "z.spe", COUNTS_B, mca="0.3 0.6", mca_count="2")
    st = _state([e, z])
    # Plot (auch als Strings fürs gnuplot-Skript) und Add/Rebin: (0.3, 0.6, 0)
    assert driver.plot_calibrations(st, [e, z])[1] == (0.3, 0.6, 0.0)
    prev = driver._resolve_koeff_for(st, e, parse_file(e), ("0", "1", "0"))
    assert driver._resolve_koeff_for(st, z, parse_file(z), prev) == (
        "0.3", "0.6", "0.0")
    assert [c.koeff for c in driver.calibrations_for(st, [e, z])][1] == (
        0.3, 0.6, 0.0)


def test_nur_enerfit_ist_linear(tmp_path):
    e = _spe(tmp_path / "e.spe", COUNTS_B, mca="0.1 0.5 2e-06")
    z = _spe(tmp_path / "z.spe", COUNTS_B, ener_fit="0.3 0.6")
    assert driver.plot_calibrations(_state([e, z]), [e, z])[1] == (0.3, 0.6, 0.0)


def test_mca_cal_mit_einheit(tmp_path):
    from plotspe.core.spectrum_math import koeff_of_spe
    z = _spe(tmp_path / "z.spe", COUNTS_B, mca="0.3 0.6 keV", mca_count="2",
             ener_fit="9 9")
    # die Einheit ist keine Zahl: k2 = 0, nicht der Rückfall auf $ENER_FIT
    assert koeff_of_spe(parse_file(z)) == (0.3, 0.6, 0.0)
    assert driver.plot_calibrations(_state([z]), [z])[0] == (0.3, 0.6, 0.0)


def test_uebertrag_nur_ohne_kalibrierung_ueberall(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    a = _spe(tmp_path / "a.spe", [0, 0, 10, 0, 0], mca="1.0 1.0 0.0")
    s = _spe(tmp_path / "s.spe", [0, 0, 10, 0, 0])      # ohne Kalibrierung
    st = _state([a, s])
    # s erbt im Plot die Kalibrierung von a; energie-ausgerichtet liegt s
    # damit genau auf a's Gitter: Summe kanalweise, Kanal 2 = 20 (vorher
    # rechnete Add s mit E = c und schob es einen Kanal nach unten)
    assert driver.plot_calibrations(st, [a, s])[1] == (1.0, 1.0, 0.0)
    out, _t, cl, _l, _r = driver.add_spectra(st, energy_aligned=True)
    assert cl == [0, 0, 20, 0, 0]
    w = []
    driver.add_spectra(st, warnings=w)
    assert w == []                       # dieselbe Kalibrierung wie im Plot


def test_batch_ohne_uebertrag(tmp_path):
    a = _spe(tmp_path / "a.spe", COUNTS_B, mca="1.0 1.0 0.0")
    s = _spe(tmp_path / "s.spe", COUNTS_B)
    assert B.load_spectrum(a).koeff == (1.0, 1.0, 0.0)
    assert B.load_spectrum(s).koeff is None    # Punkt 10: bleibt so


# --------------------------------------------------------------------------- #
# Die Regel selbst (Kern, GUI-frei)
# --------------------------------------------------------------------------- #
def _p(mca=None, ener=None):
    spe = [None] * 12
    spe[7] = ["3", mca] if mca is not None else []
    spe[6] = ener
    return spe


def test_regel_reihenfolge():
    r = energy_cal.resolve
    assert r(_p("1 2 3"), override=(4, 5)).koeff == (4.0, 5.0, 0.0)
    assert r(_p("1 2 3"), override=(4, 5)).source == energy_cal.SOURCE_OVERRIDE
    assert r(_p("1 2 3", "7 8")).koeff == (1.0, 2.0, 3.0)
    assert r(_p("x y", "7 8")).koeff == (7.0, 8.0, 0.0)
    assert r(_p()).koeff == energy_cal.IDENTITY
    assert not r(_p()).calibrated
    vorher = r(_p("1 2 3"))
    assert r(_p(), previous=vorher).koeff == (1.0, 2.0, 3.0)
    assert r(_p(), previous=vorher).source == energy_cal.SOURCE_CARRIED
    assert r(_p("4 5"), previous=vorher).koeff == (4.0, 5.0, 0.0)
    # Übertrag nicht über eine Datei ohne Kalibrierung am Listenanfang
    assert not energy_cal.resolve_all([_p(), _p()])[1].calibrated
    assert [c.source for c in energy_cal.resolve_all(
        [_p("1 2"), _p()], carry_over=False)] == ["file", "none"]


def test_override_kubisch_wird_nicht_gekuerzt():
    with pytest.raises(ValueError):
        energy_cal.override_koeff([1, 2, 3, 4])
    assert energy_cal.override_koeff([1, 2, 3, 0]) == (1.0, 2.0, 3.0)
    assert energy_cal.override_koeff(None) is None
