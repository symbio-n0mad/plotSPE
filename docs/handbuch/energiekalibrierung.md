# Energiekalibrierung

Die Energiekalibrierung ordnet jedem Kanal eine Energie zu. plotSPE liest sie
aus der Datei, kann sie aus Kalibrierpunkten neu bestimmen (Fit) und als
eigene Kalibrierung eines Spektrums anwenden (Override). Ohne jede
Kalibrierung gilt Kanal = Energie.

## Das Polynom

$$
E(c) = \sum_{j=0}^{d} k_j\, c^j = k_0 + k_1\, c + k_2\, c^2 \;\bigl[+\, k_3\, c^3\bigr]
$$ (ek-polynom)

Erklärung
: $c$ ist die Kanalnummer (die Kanal**mitte**, Bruchteile erlaubt), $E$ die
  Energie in keV. Die Koeffizienten stehen aufsteigend $(k_0, k_1, k_2)$ –
  dieselbe Reihenfolge wie in `$MCA_CAL` und `$ENER_FIT`. Plot, Vorschau,
  ROI-Auswertung, Effizienz je Kanal, Add/Subtract und Rebin rechnen mit
  höchstens drei Koeffizienten; einen kubischen Fit ($k_3$) zeigt nur der
  Kalibrierdialog, anwenden lässt er sich nicht.

Umsetzung
: `plotspe/core/calibrate.py:_polyval` (Horner-Schema, jeder Grad; benutzt
  von `plotspe/core/calibrate.py:CalFit.predict`),
  `plotspe/core/units.py:channel_to_energy`, `plotspe/core/rebin.py:_poly`;
  im gnuplot-Skript steht dasselbe Polynom als Ausdruck
  (`plotspe/core/gnuplot_script.py:build_plotlines`).

% beispiel: ek-polynom
Beispiel
: $k_0 = 1{,}2$ keV, $k_1 = 0{,}5$ keV/Kanal, $k_2 = 0{,}000002$ keV/Kanal²:
  $E(1000) = 1{,}2 + 500 + 2$ = 503,2 keV.

## Woher die Koeffizienten kommen

Jedes Spektrum bekommt seine Koeffizienten einzeln, nach **einer** Regel, die
überall gilt: Plot, Vorschau, ROI-Auswertung, Marker, Effizienz je Kanal,
csv/xlsx, Add/Subtract (die Kalibrierungswarnung und das energie-ausgerichtete
Umrechnen), Rebin und Batch-Auswertung.

| Rang | Quelle |
|---|---|
| 1 | Override aus dem Kalibrierdialog ($k_0, k_1, k_2$) |
| 2 | `$MCA_CAL` ($k_0, k_1$ und $k_2$, wenn die Datei eine dritte Zahl hat, sonst $k_2 = 0$) |
| 3 | `$ENER_FIT` ($k_0, k_1$; $k_2 = 0$) |
| 4 | hat die Datei gar keine Kalibrierung: die ganze Kalibrierung der Datei darüber in der Liste (Übertrag); bei der ersten $(0, 1, 0)$ |

Eine Datei mit eigener linearer Kalibrierung ist linear kalibriert: sie
übernimmt nie den quadratischen Term einer anderen Datei. Nur eine Datei ganz
ohne Kalibrierung erbt (Rang 4, so verhielt sich schon die ursprüngliche
Version). Den Übertrag gibt es nicht in der Batch-Auswertung – dort steht
jedes Spektrum für sich –, und Rebin schreibt eine übertragene Kalibrierung
nicht in die neue Datei, nur die eigene oder den Override.

Umsetzung
: die Regel `plotspe/core/energy_cal.py:resolve` (Rang 2 und 3:
  `plotspe/core/energy_cal.py:own_calibration`), über eine Liste
  `plotspe/core/energy_cal.py:resolve_all`; im Fenster und in der Automatik
  `plotspe/gui_modern/driver.py:calibrations_for`,
  `plotspe/gui_modern/driver.py:calibration_of` und
  `plotspe/gui_modern/driver.py:_resolve_koeff_for` (Override über
  `plotspe/gui_modern/driver.py:_override_of`).

% beispiel: ek-uebertrag
Beispiel
: Die erste Datei hat `$MCA_CAL` `0.1 0.5 2e-06`, die zweite nur zwei
  Koeffizienten `0.3 0.6`, die dritte gar keine Kalibrierung. Die zweite
  rechnet überall mit `(0.3, 0.6, 0.0)` – $k_2$ der ersten geht nicht über –,
  die dritte mit `(0.3, 0.6, 0.0)`, der Kalibrierung der zweiten (Übertrag).

:::{note}
Bis A037 gab es zwei Wege: Add/Subtract, Rebin, die Kalibrierungswarnung und
die Batch-Auswertung lasen nur die Datei (ohne Override), und der Plot übernahm
für eine Datei mit nur $k_0, k_1$ den Term $k_2$ der Datei darüber. Ein
Override wirkte also nicht überall, und dieselbe Datei konnte im Plot und im
Add/Subtract verschiedene Energien haben. Beides ist behoben.
:::

## Kanalmitte und Kanalrand

Kanal $c$ reicht von $c - \tfrac12$ bis $c + \tfrac12$. Seine Energiegrenzen,
die Mitte des Energieintervalls und seine Breite sind:

$$
\begin{aligned}
E^{\pm}_c &= E\bigl(c \pm \tfrac12\bigr)\\
\bar E_c &= \tfrac12\bigl(E^-_c + E^+_c\bigr) = k_0 + k_1\, c + k_2\bigl(c^2 + \tfrac14\bigr)\\
\Delta E_c &= E^+_c - E^-_c = k_1 + 2 k_2\, c
\end{aligned}
$$ (ek-rand)

Erklärung
: Linien- und Punktdarstellung setzen den Zählwert an $E(c)$, die Kanalmitte.
  Die Stufendarstellung („Steps“) beginnt jede Stufe am linken Rand $E^-_c$,
  die Balkendarstellung zeichnet Balken mit Mitte $\bar E_c$ und Breite
  $\Delta E_c$ – bei quadratischer Kalibrierung liegt $\bar E_c$ um
  $k_2/4$ über $E(c)$. Rebinning und das energie-ausgerichtete Verrechnen
  rechnen mit den Rändern (Kapitel {doc}`rebinning`).

Umsetzung
: `plotspe/core/rebin.py:_channel_edges` (alle $N+1$ Ränder eines Spektrums),
  `plotspe/core/gnuplot_script.py:build_plotlines` (Ausdrücke `left`,
  `centre`, `width`).

% beispiel: ek-rand
Beispiel
: Mit der Kalibrierung von oben und $c = 1000$: $E^-_c$ = 502,948 keV,
  $E^+_c$ = 503,452 keV, Balkenmitte $\bar E_c$ = 503,2000005 keV (also
  0,0000005 keV über $E(1000)$), Breite $\Delta E_c$ = 0,504 keV.

## Fit aus Kalibrierpunkten

Ein Kalibrierpunkt speichert beide Achsen roh: Kanal $c_i$ (mit optionaler
Unsicherheit $\sigma_{c,i}$) und Energie $E_i$ (mit optionaler Unsicherheit
$\sigma_{E,i}$). Gefittet wird mit gewichteten linearen kleinsten Quadraten:

$$
\begin{aligned}
\chi^2(\mathbf k) &= \sum_{i=1}^{n} w_i^2 \Bigl(E_i - \sum_{j=0}^{d} k_j\, c_i^j\Bigr)^2,
  \qquad w_i = 1/\sigma_{E,i}\ \ (\text{ohne } \sigma_{E,i}\text{: } w_i = 1)\\
\hat{\mathbf k} &= \bigl(V^\mathsf{T} W V\bigr)^{-1} V^\mathsf{T} W\, \mathbf E,
  \qquad C = \bigl(V^\mathsf{T} W V\bigr)^{-1},
  \qquad V_{ij} = c_i^{\,j},\ \ W = \operatorname{diag}(w_i^2)\\
\nu &= n - (d + 1)
\end{aligned}
$$ (ek-fit)

Erklärung
: Nur die Energie-Unsicherheit gewichtet; die Kanal-Unsicherheit wird
  gespeichert, geht aber nicht in den Fit (Konvention Punkt 4 in
  `docs/CONVENTIONS.md`: Schwerpunktfehler von Bruchteilen eines Kanals
  ändern die Kurve kaum, eine echte x-Fehler-Behandlung bräuchte einen anderen
  Minimierer). Grad 1 bis 3; nötig sind mindestens $d+1$ Punkte mit
  verschiedenen Kanälen. Numerisch wird mit $u = c/\max|c|$ skaliert gelöst und
  exakt zurückgerechnet ($k_j = a_j/s^j$); eine Konditionszahl über $10^{10}$
  (Punkte fast deckungsgleich) bricht mit einer Meldung ab. Die Residuen sind
  $r_i = E_i - E(c_i)$; der Dialog färbt einen Punkt rot, wenn
  $|r_i| > 3\,\sigma_E(c_i)$ ({eq}`ek-band`; nur, wenn es ein Band gibt).

Umsetzung
: `plotspe/core/calibrate.py:fit_energy_calibration` (Grad, Punkte, Residuen),
  `plotspe/core/calibrate.py:weighted_polyfit` (der Fit selbst, auch für die
  Effizienz), `plotspe/core/calibrate.py:CONDITION_LIMIT`; Dialog
  `plotspe/gui_modern/calibration_ui.py:EnergyCalibrationDialog._run_fit`.

% beispiel: ek-fit
Beispiel
: Vier Linien, ohne Energie-Unsicherheit, Grad 1:

  | Linie | Kanal $c_i$ | $E_i$ / keV | Residuum $r_i$ / keV |
  |---|---|---|---|
  | Am-241 | 119,80 | 59,5409 | -0,0020 |
  | Cs-137 | 1324,02 | 661,657 | -0,0002 |
  | Co-60 | 2347,12 | 1173,228 | 0,0172 |
  | Co-60 | 2665,71 | 1332,492 | -0,0149 |

  Ergebnis: $k_0$ = -0,3575 keV, $k_1$ = 0,5000035 keV/Kanal,
  $\chi^2$ = 0,000523 keV² bei $\nu$ = 2 Freiheitsgraden.

## Unsicherheit der Kalibrierkurve

$$
\sigma_E(c) = \sqrt{s\;\mathbf v(c)^\mathsf{T}\, C\, \mathbf v(c)},\qquad
s = \max\bigl(1,\ \chi^2/\nu\bigr),\qquad
\mathbf v(c) = \bigl(1, c, c^2, \dots, c^d\bigr)
$$ (ek-band)

Erklärung
: Fortpflanzung erster Ordnung der Koeffizienten-Kovarianz $C$ aus
  {eq}`ek-fit`, skaliert mit $s$ wie beim Peak-Fit: streuen die Punkte mehr,
  als ihre $\sigma_{E,i}$ sagen ($\chi^2/\nu > 1$), wird das Band breiter;
  schmaler als die eingegebenen Unsicherheiten wird es nie ($\nu = 0$:
  $s = 1$). Hat **kein** Punkt eine Energie-Unsicherheit, gibt es **kein**
  Band – mit $w_i = 1$ hieße es „1 keV je Punkt“ und bedeutete nichts; der
  Dialog färbt dann auch keine Punkte rot.

Umsetzung
: `plotspe/core/calibrate.py:CalFit.predict_sigma`,
  `plotspe/core/calibrate.py:band_covariance`.

% beispiel: ek-band
Beispiel
: Dieselben vier Punkte mit $\sigma_{E,i} = 0{,}05$ keV: $\chi^2$ = 0,209
  ($\nu$ = 2), also $s = 1$; $E(2000)$ = 999,650 keV, $\sigma_E(2000)$ =
  0,0268 keV. Mit $\sigma_{E,i} = 0{,}005$ keV streuen die Punkte mehr, als
  die σ sagen: $\chi^2$ = 20,91, $s$ = 10,455, $\sigma_E(2000)$ = 0,00867 keV
  (ungeskaliert wären es 0,00268 keV). Ohne Energie-Unsicherheit: kein Band.

## Umkehrung: Energie → Kanal

Für die Umkehrung gibt es zwei Wege. Der allgemeine, für Polynome jeden Grades,
ist das Newton-Verfahren:

$$
c_0 = \frac{E - k_0}{k_1},\qquad
c_{n+1} = c_n - \frac{E(c_n) - E}{E'(c_n)},\qquad
E'(c) = \sum_{j \ge 1} j\, k_j\, c^{\,j-1}
$$ (ek-newton)

Erklärung
: Abbruch, sobald $|E(c_n) - E| \le 10^{-9}$ keV, höchstens 20 Schritte;
  verschwindet $E'$ (Scheitel des Polynoms) oder konvergiert es nicht, kommt
  eine Fehlermeldung. Dieser Weg steht im Kern für gefittete Kalibrierungen
  bereit (`CalFit.energy_to_channel`); die Programmteile, die eine
  angewendete Kalibrierung umkehren, nehmen die geschlossene Formel
  {eq}`ek-wurzel`.

Umsetzung
: `plotspe/core/calibrate.py:energy_to_channel`,
  `plotspe/core/calibrate.py:CalFit.energy_to_channel`.

% beispiel: ek-newton
Beispiel
: Kalibrierung von oben, $E = 503{,}2$ keV: Startwert $c_0$ = 1004,0, nach
  wenigen Schritten $c$ = 1000,000.

Für eine höchstens quadratische Kalibrierung löst das Programm direkt, mit der
Wurzel, die der linearen Lösung am nächsten liegt, in einer Form ohne
Auslöschung:

$$
c = \frac{2\,(E - k_0)}{k_1 + \operatorname{sgn}(k_1)\sqrt{k_1^2 + 4 k_2 (E - k_0)}}
$$ (ek-wurzel)

Erklärung
: Für $k_2 = 0$ ist das genau $(E - k_0)/k_1$. Unter dem Scheitel der Parabel
  (negative Diskriminante) oder bei $k_1 = k_2 = 0$ gibt es keinen Kanal
  (kein Wert). Benutzt von der zweiten x-Achse in Kanälen und von der
  Batch-Auswertung (Suchfenster in keV → Kanäle).

Umsetzung
: `plotspe/core/units.py:energy_to_channel` (aufgerufen u. a. von
  `plotspe/core/units.py:X2Scale.to_x2` und
  `plotspe/core/batch_eval.py:_fwhm_channels`, `plotspe/core/batch_eval.py:_peak_rows`).

% beispiel: ek-wurzel
Beispiel
: Kalibrierung von oben, $E = 503{,}2$ keV: $c$ = 1000,000.

## Eine eigene Kalibrierung anwenden (Override)

*Analysis › Energy calibration…* fittet die Punkte und speichert mit **Apply**
die Koeffizienten als Override **dieses** Spektrums
(`plotspe/gui_modern/state.py:GuiState.set_energy_cal`; ein linearer Fit wird
mit $k_2 = 0$ auf drei Zahlen ergänzt, ein kubischer abgelehnt). Die Datei
bleibt unverändert; Plot, ROI-Auswertung, Marker, Add/Subtract, Rebin und
Batch-Auswertung folgen sofort (Rangfolge oben). **Remove override** nimmt ihn zurück. Overrides lassen sich als Liste
im HDTV-Format `name: k0 k1 k2` exportieren und importieren
(`plotspe/gui_modern/calibration_ui.py:write_cal_list`,
`plotspe/gui_modern/calibration_ui.py:read_cal_list`); beim Import zählt der
Dateiname mit oder ohne Endung. Ein Eintrag mit kubischem Term ($k_3 \ne 0$)
wird wie ein kubischer Fit **nicht** angewendet; die Meldung nennt die
betroffenen Dateien (bis A037 wurde er still auf $(k_0, k_1, k_2)$ gekürzt).

In eine Datei geschrieben wird ein Override nur mit dem Automatik-Modus „Auto
apply energy calibration“: Counts, Zeiten und Kopf bleiben, `$ENER_FIT`
($k_0\ k_1$) und `$MCA_CAL` ($k_0\ k_1\ k_2$) werden ersetzt oder angehängt,
jede Zahl mit 8 signifikanten Stellen.

Umsetzung
: `plotspe/gui_modern/driver.py:calibrated_spectrum`,
  `plotspe/gui_modern/driver.py:_fmt_coeffs`,
  `plotspe/gui_modern/driver.py:_rebin_footer` (mit Faktor 1: ROIs bleiben).

% beispiel: ek-anwenden
Beispiel
: Der Fit von oben als Override angewendet und geschrieben ergibt im Fußteil
  der Datei `$MCA_CAL:`, `3`, `-0.35747807 0.50000353 0` und `$ENER_FIT:`,
  `-0.35747807 0.50000353`.

## Andere Einheiten auf der zweiten x-Achse

Die zweite x-Achse zeigt dieselben Positionen in einer anderen Einheit. Neben
den Energieeinheiten (eV … GeV, J) und Kanälen ({eq}`ek-wurzel`) sind das
Wellenlänge, Frequenz und Wellenzahl:

$$
\lambda = \frac{hc}{E},\qquad f = \frac{E}{h},\qquad \tilde\nu = \frac{E}{hc}
$$ (ek-einheiten)

Erklärung
: Konstanten exakt nach SI 2019 ($h$, $c$, $e$); daraus
  $hc = 1{,}2398420$ keV·nm. Die Wellenlänge gibt es nur für $E > 0$. Auf einem
  Kanal-Plot geht jede Einheit erst über die Kalibrierung ({eq}`ek-polynom`).

Umsetzung
: `plotspe/core/units.py:Unit.from_kev`, `plotspe/core/units.py:HC_KEV_NM`,
  `plotspe/core/units.py:X2Scale.to_x2`.

% beispiel: ek-einheiten
Beispiel
: $hc$ = 1,2398420 keV·nm. Für $E = 661{,}657$ keV (Cs-137):
  $\lambda$ = 1,8738 pm, $f$ = 159,99 EHz.
