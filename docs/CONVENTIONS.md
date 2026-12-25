# Fachliche Konventionen

Physikalische Konventionen der Analyse-Funktionen von plotSPE (ROI-Statistik,
Kalibrierung, Effizienz, Peak-Fit, Add/Subtract, Zerfallskorrektur): was das
Programm rechnet, mit Formeln und Quellen. Die Umsetzung im Code beschreibt das
Handbuch (`docs/handbuch/`).

Das reine **Plotten** und der ursprüngliche Rechenkern sind durch Golden-Tests
**byte-identisch** zur alten Version abgesichert; die Punkte unten betreffen die
neueren Analyse-Funktionen.

---

## Überblick

- **1** ROI-Untergrund = 3 Randkanäle innerhalb der ROI, gerade Linie (Maestro-Konvention)
- **2** Negatives Netto wird **nicht** auf 0 geklemmt (ROI-Statistik)
- **3** Netto-Unsicherheit: kovarianzkorrigierte σ-Formel (Randfenster liegen *in* der ROI)
- **4** Energie-Kalibrierung: Polynom Grad 1–3, gewichtet nur über Energie-Unsicherheit
- **5** Effizienz: log-log-Polynom Grad 4, nur Interpolation, Zerfall während Messung vernachlässigt
- **6** Peak-Suche (Mariscotti) + Gauß-Fit auf Polynom-Untergrund, feste Standardparameter
- **7** Nuklid-DB: 20 Nuklide aus NucDB (Quelle je Wert aus der Datenbank), Schnitt ≥ 0,5 %, Intensität pro Zerfall des *genannten* Nuklids
- **8** Add/Subtract: Zeiten einfach summiert, Metadaten vom **ersten** (Master-)Spektrum; **Benutzer wählt** bei negativen Subtraktions-Ergebnissen (behalten / auf 0)
- **9** Effizienz je Spektrum (A004): einmal angewandt, auch in Add/Subtract; ROI-Statistik roh + „Net/ε"
- **10** Zählrate/Aktivität zu einem beliebigen Zeitpunkt (A008): Zerfall während der Messung, konstanter Live-Anteil, naive Ortszeit, 1 a = 365,2422 d; Tc-99m ergänzt

---

## 1 · ROI-Untergrund (gerade Linie, 3 Randkanäle)

**Wo:** ROI-Analyse-Panel, jede Netto-/Gross-/Untergrund-Zahl.

**Formel** (ROI von Kanal `lo..hi`, `w = hi−lo+1` Kanäle breit, `n` Randkanäle
pro Seite *innerhalb* der ROI):

```
Brutto  G = Σ C_i                       (i = lo..hi)
Unterg. B = w · (S_lo/n + S_hi/n) / 2   (Trapez aus den beiden Randmitteln)
Netto   N = G − B
```

**Default:** `n = 3` Randkanäle (Maestro-Default); bei sehr schmalen ROIs auf
`max(1, min(n, w//2))` verkleinert, damit beide Randfenster passen.

**Konfigurierbar?** Aktuell **fest auf 3** verdrahtet (nicht im GUI einstellbar).

**Grundlage:** ORTEC MAESTRO v7 User's Manual, Abschn. 4.3.5.1, Gl. (17)–(18);
gerade-Linien-Untergrund nach Covell, *Anal. Chem.* 31 (1959) 1785.

---

## 2 · Negatives Netto wird nicht geklemmt

**Wo:** ROI-Statistik (`N = G − B`).

Ein **negatives** Netto bleibt in der ROI-Analyse **stehen** (nicht auf 0
gesetzt). Es bedeutet, dass das ROI-Innere unter der Verbindungslinie seiner
Ränder liegt — z. B. eine ROI in einer Senke oder auf einer Compton-Kante. Das
ist echte Information, kein Fehler.

> Hinweis: Beim **Subtract** ganzer Spektren entscheidet der **Benutzer**
> (Punkt 8), ob negative Kanäle bleiben oder jeweils durch 0
> ersetzt werden (Dialog im Subtract-Ablauf, in der Automatik die Modi
> „… (>= 0)“ bzw. „… (neg. allowed)“; `plotSPE.check_and_handle_negatives`).
> Das betrifft nur diese eine Operation, nicht die ROI-Statistik.
> *(Stand nachgetragen mit A036.)*

---

## 3 · Netto-Unsicherheit (kovarianzkorrigierte σ)

**Wo:** ROI-Analyse, Spalte σ (Netto).

Weil die Randfenster **Teil der Bruttosumme** sind, sind `G` und `B`
korreliert. Mit `f = w/(2n)`:

```
var(N)   = M + (1 − f)² · (S_lo + S_hi)     (M = Innensumme ohne Ränder)
σ(N)     = √var(N)
```

Das ist **nicht** die klassische Lehrbuch-/Covell-Form `var = G + B·w/(2n)` —
die gilt für Untergrundfenster **außerhalb** der Summe. Da die (Maestro-)
Randfenster **innerhalb** der ROI liegen, ist die kovarianzkorrigierte Form die
korrekte. Poisson-Annahme: `var(X) = X`.

---

## 4 · Energie-Kalibrierung (Kanal → keV)

**Wo:** Menü „Calibration", Energie-Fit.

```
E(ch) = k0 + k1·ch + … + kd·ch^d           [keV]
```

- **Fit:** gewichtete lineare kleinste Quadrate. Gewicht `w_i = 1/σ_E,i`
  (fehlende Energie-Unsicherheit → Gewicht 1).
- **Kanal-Unsicherheit** (Centroid-Fehler) wird **gespeichert, aber nicht** in
  die Gewichte propagiert — bei Centroid-Fehlern von Bruchteilen eines Kanals
  vernachlässigbar; eine saubere x-Fehler-Behandlung bräuchte einen anderen
  Minimierer.
- **Default-Grad:** wählbar **1–3** (linear/quadratisch/kubisch).
- **Inversion keV → Kanal:** Newton-Verfahren.

**Grundlage:** Bevington & Robinson, *Data Reduction and Error Analysis*, 3. Aufl.,
Kap. 6–7. (Modell wie in HDTV, hier unabhängig implementiert.)

---

## 5 · Effizienz-Kurve (Peak-Effizienz über Energie)

**Wo:** Menü „Calibration", Effizienz-Kurve.

```
ln ε(E) = Σ b_i · (ln E)^i          (E in keV)      — log-log-Polynom
```

- **Default-Grad:** **4** (wählbar 1–5).
- **Nur Interpolation:** außerhalb des gefitteten Energiebereichs gibt die Kurve
  bewusst nichts zurück (kein Extrapolieren — ein log-log-Polynom driftet dort
  schnell weg).
- **Effizienzpunkte aus ROI-Netto** einer bekannten Quelle:
  ```
  ε = N_netto / (A · I_γ · t_live)
  ```
  Dabei: `A` = Aktivität [Bq], `I_γ` = absolute Emissionsintensität (Intensität %/100),
  `t_live` = Live-Zeit [s].
- **Angenommen exakt:** Aktivität und Live-Zeit; **Zerfall während der Messung
  wird vernachlässigt.**

**Grundlage:** Gilmore, *Practical Gamma-ray Spectrometry*, 2. Aufl., Abschn. 7.6
(log-log-Polynom, „PolyEff" wie in HDTV, hier unabhängig implementiert).

---

## 6 · Peak-Suche und Gauß-Fit

**Wo:** Menü „Peaks" (Peak am Marker fitten / Peaks finden → ROIs).

**Peak-Suche** — Mariscotti, generalisierte zweite Differenz:
- Erwartete Peakbreite **FWHM ≈ 4 Kanäle**, Signifikanzschwelle **≈ 3σ**.
- Diese Standardwerte sind aktuell **fest** (nicht im Dialog editierbar).

**Gauß-Fit** — eine/mehrere Gaußkurven auf Polynom-Untergrund, gewichteter
Levenberg-Marquardt, Poisson-Gewichte `w = 1/max(count, 1)`:
```
f(x) = Σ c_j x^j  +  Σ A_k · exp(−½·((x−μ_k)/σ_k)²)
FWHM = 2·√(2 ln2) · σ  ≈ 2,3548 · σ
Fläche = A · σ · √(2π)
```
- **Untergrund-Grad Default: 1** (linear).

**Grundlage:** Mariscotti, *Nucl. Instrum. Methods* 50 (1967) 309.

---

## 7 · Nuklid-Datenbank

**Wo:** Nuklid-Kandidaten (Doppelklick-Info-Karte, Kalibrier-Linien).

- **20 Nuklide** gängiger Kalibrier-/Prüfquellen (seit A008 mit **Tc-99m**).
- **Quelle:** seit A025 **NucDB** (Paket `nucdb`); plotSPE bringt keine eigenen
  Nukliddaten mit (A063). Die Quelle jedes Werts ist die, die die Datenbank
  angibt (`source`); speichert eine lokale Datenbank ein Zitat zu den
  Zerfallsdaten eines Nuklids, steht es bei jeder seiner Linien. Tests laufen
  gegen eine synthetische Testdatenbank mit erfundenen Werten
  (`tests/nucdb_synthetic.py`), Beispiele in Doku und Texten nennen runde
  Beispielwerte.
- **Intensitätsschnitt:** nur γ-Linien mit **≥ 0,5 %** je Zerfall; Röntgenlinien
  ausgeschlossen.
- **Wichtige Konvention:** Intensitäten sind **pro Zerfall des genannten
  Nuklids**, **nicht** pro Zerfall des Ketten-Elternteils (Beispiel: Tl-208
  entsteht nur in etwa einem Drittel der Th-232-Ketten­zerfälle — diese Verzweigung ist
  **nicht** eingerechnet).

---

## 8 · Add / Subtract von Spektren ⚠️ Verhaltensänderung

**Wo:** Export-Menü, „Add" und „Subtract".

Hier weicht das Verhalten **bewusst** von der Original-Version ab:

- **Zeiten** (Live/Real) werden beim Add **einfach aufsummiert** — die
  Original-Version zählte sie in einer verschachtelten Schleife mehrfach; das
  war vermutlich unbeabsichtigt.
- **Metadaten/Kalibrierung/ROIs** des Ergebnisses stammen jetzt vom **ersten
  (Master-)Spektrum** — im Original von der zuletzt verarbeiteten Datei.
- **Energie-ausgerichtet:** jedes weitere Spektrum wird vor dem
  Addieren/Subtrahieren auf das **Energiegitter des ersten** umgerechnet
  (`resample_by_energy`), damit Spektren mit unterschiedlicher Verstärkung bei
  gleicher **Energie** zusammenpassen.
- **Subtract:** Normierung auf die **kürzeste** Live-Zeit.
- **Negative Ergebnisse:** Wenn eine Subtraktion
  negative Kanäle liefert, **fragt das Programm den Benutzer**, ob die negativen
  Werte bleiben oder jeweils durch 0 ersetzt werden — in **beiden** GUIs
  (klassisch: Ja/Nein-Dialog bzw. die Automatik-Modi „Auto subtract (>= 0)" /
  „(neg. allowed)"; modern: derselbe Dialog im Subtract-Ablauf). Die
  Entscheidung liegt also beim Benutzer, nicht beim Entwickler.

---

## 9 · Effizienz als Eigenschaft jedes Spektrums ⚠️ Verhaltensänderung (A004)

**Wo:** Spektrentabelle, Spalte *Efficiency*; alles, was Counts verwendet.

Die Effizienzkorrektur ist (seit A004) keine globale Einstellung mehr, sondern gehört zum Spektrum; alle Operationen mit Counts verwenden die des
jeweiligen Spektrums.

- **Je Spektrum** ein Divisor ε (Skalar) oder der Kurvenmodus: kanalweise
  `c / ε(E(ch))` mit der Energiekalibrierung, mit der das Spektrum geplottet wird.
  Im Kurvenmodus gilt die **eigene** Kurve des Spektrums, sonst die **gemeinsame**;
  gibt es keine, wird mit dem Skalar gerechnet (das Programm meldet es).
  Außerhalb des gefitteten Energiebereichs bleibt ein Kanal unkorrigiert (ε = 1,
  wie bisher — kein Extrapolieren, Punkt 5).
- **Einmalige Anwendung:** jede Zahl wird genau einmal durch ε geteilt. Der
  gnuplot-Plot hat seit dem Original **doppelt** geteilt (Counts/ε²); er zeigt
  jetzt Counts/ε, wie matplotlib.
- **Add / Subtract** (kanalweise und energie-ausgerichtet): jedes Spektrum geht
  durch **seine** ε geteilt ein — erst korrigieren, dann (bei Subtract) auf die
  kürzeste Live-Zeit normieren bzw. (energie-ausgerichtet) aufs Energiegitter des
  ersten Spektrums umrechnen, dann rechnen. Das Ergebnis wird wie immer auf ganze
  Counts gerundet; der Titel nennt dann „efficiency-corrected". Mit lauter ε = 1
  ist das Ergebnis byte-gleich zu vorher. **Achtung:** bei großem Divisor (ε ≫ 1)
  können kleine Zählraten wegrunden; eine Effizienz-Unsicherheit wird nicht
  fortgepflanzt.
- **ROI-Analyse:** Gross, Bkg, Net, σ bleiben Roh-Counts (Poisson-Statistik,
  Punkte 1–3). Neu: **Net/ε ± σ/ε** — im Kurvenmodus mit ε bei der
  Zentroid-Energie (ε gilt als exakt).
- **ROI raw count / CSV:** je Datei ihre ε; im Kurvenmodus die Summe der kanalweise
  korrigierten Counts.
- **Bewusst roh:** HDTV-Export (HDTV macht seine eigene Effizienzkalibrierung),
  Rebin (schreibt ein Messspektrum mit Poisson-Counts) und Peak-Fit (Gewichte
  `1/count` setzen Poisson-Counts voraus).
- **Ungültiger Wert:** ein Divisor ≤ 0, keine Zahl oder nicht endlich wird rot
  markiert und rechnet als 1 (ein negatives ε würde z. B. Subtract in eine
  Addition verkehren); ein Kurvenwert ≤ 0 oder nicht endlich (absurde
  Koeffizienten) lässt den Kanal unkorrigiert, ebenso ein Kanal, dessen Quotient
  c/ε nicht mehr endlich wäre (A012).
- **Alte Configs:** jede Zeile erbt einmalig den bisherigen globalen Wert
  (`eff_var`) und Modus. Was das heißt, genau:
  - **Plot** (beide Engines) wie vorher — bis auf die behobene Doppelteilung im
    gnuplot-Plot (Counts/ε statt Counts/ε²).
  - **CSV und ROI raw count** im alten, globalen **Kurvenmodus**: bisher teilten
    sie trotzdem durch den Skalar `eff_var`; jetzt teilen sie kanalweise durch die
    Kurve (Kanäle außerhalb des Kurvenbereichs bleiben unkorrigiert). Im
    Skalarmodus wie vorher.
  - **Add und Subtract** rechnen effizienzkorrigiert, sobald ein `eff_var ≠ 1`
    **oder der alte globale Kurvenmodus mit gespeicherter Kurve** geerbt wird
    (bisher rechneten sie immer mit Roh-Counts): mit `eff_var = 2` halbiert sich
    z. B. eine Summe; der Titel sagt „efficiency-corrected". Im Kurvenmodus mit
    Kurve teilen sie kanalweise durch die Kurve — auch bei `eff_var = 1`. Nur mit
    `eff_var = 1` im Skalarmodus (oder im Kurvenmodus ohne Kurve) wie vorher.

---

## 10 · Zählrate und Aktivität zu einem beliebigen Zeitpunkt (A008)

**Wo:** Menü *Peaks → Activity / count rate at time…* (Strg+T), Knopf und
Doppelklick im ROI-Panel, Peak-Fit-Dialog; Excel-Export (Blatt *ROIs*).

Ein Nuklid, keine Ketten. Messung ab t₀ über die Realzeit t_r mit Livezeit t_l,
Nettofläche N (ROI-Statistik oder Gauß-Fit), λ = ln 2 / T½:

```
R(t0)  = N/t_l · λ·t_r / (1 − e^(−λ·t_r))      Messfaktor F = λ·t_r / (1 − e^(−λ·t_r)) ≥ 1
R(t)   = R(t0) · e^(−λ·(t − t0))               t vor oder nach der Messung; Ende = t0 + t_r
A(t)   = R(t) / (ε · p_γ)                      ε bei der Linienenergie, p_γ je Zerfall
(σ_R/R)² = (σ_N/N)² + (∂lnR/∂λ · σ_λ)²,  σ_λ/λ = σ_T/T
∂lnR/∂λ = 1/λ − t_r·e^(−λ·t_r)/(1 − e^(−λ·t_r)) − (t − t0)
(σ_A/A)² = (σ_R/R)² + (σ_ε/ε)² + (σ_p/p)²      (unkorreliert, 1. Ordnung)
```

- **Annahme konstanter Live-Anteil:** die Totzeit (t_l/t_r) ändert sich während
  der Messung nicht. Bei hoher Totzeit (> 10 %) **und** starkem Zerfall während
  der Messung (λ·t_r > 0,1) zeigt der Dialog einen Hinweis — dann ist die
  Korrektur nur eine Näherung.
- **Zeitstempel:** `$DATE_MEA` ist der Messbeginn (Maestro). Eine Eingabe im
  Dialog — wahlweise als Beginn oder Ende der Messung (Beginn = Ende − t_r) — wird
  je Spektrum gespeichert und hat Vorrang. Zeiten sind die **naive Ortszeit** des
  Messrechners, ohne Zeitzone; eine Sommerzeit-Umstellung zwischen Messung und
  Zielzeitpunkt wird nicht korrigiert.
- **Jahr:** 1 a = 365,2422 d (tropisches Jahr, `nucdb.units`). Einheiten s, min, h, d, a.
- **Effizienz:** die des Spektrums (Punkt 9), im Kurvenmodus bei der
  **Linienenergie** (nicht beim Zentroid); unbekannt (Skalar 1 ohne Kurve,
  Energie außerhalb der Kurve) → nur Zählraten, die Aktivität heißt „nicht
  bestimmbar"; ein Wert kann im Dialog eingetragen werden — ein eingetragener
  Wert gilt immer als bekannt, auch 1. Live- und Realzeit gelten als exakt.
- **Nuklid-Zuordnung:** automatisch, wenn genau eine Bibliothekslinie innerhalb
  ±2 keV des kalibrierten Zentroids liegt; sonst Auswahl. Immer manuell möglich
  (jede Linie der Datenbank oder „Custom": Name, T½ mit Einheit und σ, p_γ in %
  mit σ) — auch ohne Kalibrierung. Gespeichert je Spektrum und Peakbereich.
- **Numerik:** für λ·t_r → 0 stabil (Grenzwert N/t_l); sehr kurzlebige Nuklide
  bleiben endlich. Beginn, Ende und Ziel werden **unabhängig** gerechnet: ein
  Ziel so weit vor der Messung, dass der Exponent λ·(t₀ − t) über 700 läge,
  bekommt keinen Wert (mit Begründung), Beginn und Ende bleiben; eine Rate oder
  Aktivität, die lange nach der Messung unter 1e-300 abgeklungen ist, wird als 0
  mit dem Hinweis „decayed away" gezeigt. Ob eine Aktivität bestimmbar ist,
  entscheidet die **Nettofläche** (> 0), nicht die Rate.
- **Excel:** dieselben Formeln für ROIs mit Zuordnung; `MeasStart`/`TargetTime`
  als Excel-Datum.
- **Nicht enthalten:** Zerfallsketten, Mutter-Tochter-Gleichgewichte,
  Summations- und Selbstabsorptionskorrekturen. Die Effizienzpunkte aus ROIs
  (Punkt 5) vernachlässigen den Zerfall während der Messung weiterhin.

---

## Weitere Dokumente

*Referenzdokumente im Repo: `docs/DEVGUIDE.md` (Entwickler-Leitfaden),
`docs/CODE_MAP.md` (Architektur), `docs/handbuch/` (Formeln und ihre Umsetzung).*
