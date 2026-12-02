# Effizienzkalibrierung

Die Effizienz $\varepsilon$ sagt, welcher Bruchteil der ausgesandten
Gammaquanten einer Energie als Zählereignis im Vollenergie-Peak landet. plotSPE
verwendet sie als **Divisor**: korrigierte Counts sind Counts geteilt durch
$\varepsilon$. Die Effizienz ist eine Eigenschaft **jedes Spektrums** – eine
Zahl oder eine Kurve über der Energie.

## Das Modell: log-log-Polynom

$$
\ln \varepsilon(E) = \sum_{i=0}^{d} b_i\,(\ln E)^i
\qquad (E \text{ in keV},\ E_\mathrm{min} \le E \le E_\mathrm{max})
$$ (ef-modell)

Erklärung
: Die übliche empirische Form der Gammaspektrometrie (Gilmore, *Practical
  Gamma-ray Spectrometry*, Abschn. 7.6; in HDTV „PolyEff“, hier unabhängig
  umgesetzt). Grad 1 bis 5, Vorgabe 4. Die Kurve ist eine **Interpolation**:
  sie gilt nur zwischen der kleinsten und größten Stützstelle
  $[E_\mathrm{min}, E_\mathrm{max}]$; außerhalb, bei $E \le 0$ und dort, wo der
  Wert den Zahlenbereich verlässt, gibt es keinen Wert (kein stilles
  Extrapolieren – ein Polynom 4. Grades in $\ln E$ läuft außerhalb schnell
  weg).

Umsetzung
: `plotspe/core/efficiency.py:EffCurve.eval`,
  `plotspe/core/efficiency.py:EffCurve.in_range`; gespeichert wird die Kurve
  als JSON über `plotspe/core/efficiency.py:EffCurve.to_dict`.

% beispiel: ef-modell
Beispiel
: Mit der Kurve aus dem Fit-Beispiel unten ($b_0$ = -0,452415,
  $b_1$ = -0,355064, $b_2$ = -0,034484) ist $\varepsilon$(661,657 keV) =
  0,014801.

% beispiel: ef-bereich
Beispiel
: Dieselbe Kurve gilt von 121,78 keV bis 1408,01 keV. Bei 50 keV gibt sie
  keinen Wert; erzwungen extrapoliert wäre es 0,0936 – ein Wert, dem nichts
  zugrunde liegt.

## Fit an Stützstellen

Stützstellen $(E_i, \varepsilon_i, \sigma_{\varepsilon,i})$ kommen von Hand,
aus einer CSV-Datei oder aus ROIs einer Kalibrierquelle (unten). Durch das
Logarithmieren wird das Modell linear in den $b_i$, der Fit ist derselbe
gewichtete Polynom-Fit wie bei der Energiekalibrierung ({eq}`ek-fit`):

$$
x_i = \ln E_i,\qquad y_i = \ln \varepsilon_i,\qquad
\sigma_{y,i} = \frac{\sigma_{\varepsilon,i}}{\varepsilon_i},\qquad
\chi^2 = \sum_i \Bigl(\frac{y_i - \sum_j b_j\, x_i^j}{\sigma_{y,i}}\Bigr)^2
$$ (ef-fit)

Erklärung
: Die Unsicherheit wird in erster Ordnung in den Log-Raum übertragen. Fehlt
  $\sigma_{\varepsilon,i}$, ist das Gewicht 1 – das heißt
  $\sigma_{y,i} = 1$, also rund 100 % relative Unsicherheit. $\chi^2$ und die
  Residuen $r_i = \ln\varepsilon_i - \ln\varepsilon(E_i)$ stehen im
  Log-Raum; ein Residuum von 0,01 ist etwa 1 % Abweichung. Energien und
  Effizienzen müssen positiv sein, die Energien verschieden.

Umsetzung
: `plotspe/core/efficiency.py:fit_efficiency` über
  `plotspe/core/calibrate.py:weighted_polyfit`; Dialog
  `plotspe/gui_modern/calibration_ui.py:EfficiencyDialog._run_fit`.

% beispiel: ef-fit
Beispiel
: Fünf Stützstellen mit je 2 % Unsicherheit, Grad 2:

  | $E_i$ / keV | $\varepsilon_i$ | Residuum $r_i$ |
  |---|---|---|
  | 121,78 | 0,0520 | -0,0038 |
  | 344,28 | 0,0250 | 0,0143 |
  | 778,90 | 0,0128 | -0,0133 |
  | 964,08 | 0,0108 | -0,0080 |
  | 1408,01 | 0,0080 | 0,0108 |

  Ergebnis: $b_0$ = -0,452415, $b_1$ = -0,355064, $b_2$ = -0,034484,
  $\chi^2$ = 1,444 bei $\nu$ = 2.

## Unsicherheit der Kurve

$$
\sigma_\varepsilon(E) = \varepsilon(E)\,\sqrt{s\;\mathbf v^\mathsf{T} C\, \mathbf v},
\qquad s = \max\bigl(1,\ \chi^2/\nu\bigr),
\qquad \mathbf v = \bigl(1, \ln E, (\ln E)^2, \dots, (\ln E)^d\bigr)
$$ (ef-band)

Erklärung
: Fortpflanzung erster Ordnung der Kovarianz $C$ der $b_i$, zurück aus dem
  Log-Raum, skaliert mit $s$ wie bei der Energiekalibrierung ({eq}`ek-band`).
  Hat **keine** Stützstelle ein $\sigma_{\varepsilon,i}$, gibt es **kein**
  Band (die Gewichte 1 hießen im Log-Raum „100 % je Stützstelle“); der
  Effizienzdialog zeichnet dann nur die Kurve, sonst das $\pm 1\sigma$-Band.
  In korrigierte Counts geht diese Unsicherheit **nicht** ein (Konvention
  Punkt 9); die Aktivität nimmt sie als $\sigma_\varepsilon$ (Kapitel
  {doc}`zerfall`).

Umsetzung
: `plotspe/core/efficiency.py:EffCurve.sigma`,
  `plotspe/core/calibrate.py:band_covariance` (aus
  `plotspe/core/efficiency.py:fit_efficiency`).

% beispiel: ef-band
Beispiel
: Kurve aus dem Fit-Beispiel (2 % je Stützstelle, $\chi^2/\nu$ < 1, also
  $s = 1$): $\sigma_\varepsilon$(661,657 keV) = 0,000192, also 1,30 % von
  $\varepsilon$. Mit 1 % je Stützstelle: $\chi^2$ = 5,777, $s$ = 2,889,
  $\sigma_\varepsilon$ = 0,000163 (1,10 %; ungeskaliert 0,65 %). Ohne
  Unsicherheiten: kein Band.

## Stützstellen aus ROIs einer Kalibrierquelle

Für eine Quelle bekannter Aktivität folgt die Effizienz einer Linie aus der
Nettofläche ihrer ROI:

$$
\varepsilon = \frac{N}{A\, I_\gamma\, t_\mathrm{l}},\qquad
\frac{\sigma_\varepsilon}{\varepsilon} = \sqrt{\Bigl(\frac{\sigma_N}{N}\Bigr)^2 + \Bigl(\frac{\sigma_I}{I_\gamma}\Bigr)^2}
$$ (ef-punkte)

Erklärung
: $N$ ± $\sigma_N$ Nettofläche der ROI (ROI-Statistik), $A$ Aktivität in Bq
  **zum Messzeitpunkt**, $I_\gamma$ absolute Emissionswahrscheinlichkeit
  (Prozent/100), $t_\mathrm{l}$ Livetime. Aktivität und Livetime gelten als
  exakt; Zerfall während der Messung wird vernachlässigt (Konvention Punkt 5).
  Jeder ROI wird die nächste Linie des Nuklids zugeordnet, wenn ihr Schwerpunkt
  höchstens 3 keV davon entfernt liegt; als Energie gilt die
  Bibliotheksenergie. ROIs ohne Kalibrierung oder mit $N \le 0$ entfallen.

Umsetzung
: `plotspe/core/efficiency.py:efficiency_points_from_rois`; Dialog
  `plotspe/gui_modern/calibration_ui.py:EfficiencyDialog._from_rois`.

% beispiel: ef-punkte
Beispiel
: Cs-137-Quelle, $A$ = 5000 Bq, $t_\mathrm{l}$ = 600 s, ROI mit Schwerpunkt
  661,9 keV und $N$ = 12000 ± 150; Linie 661,657 keV mit
  $I_\gamma$ = 85,10 ± 0,20 %: $\varepsilon$ = 0,0047004,
  $\sigma_\varepsilon$ = 0,0000598 (1,272 %).

## Effizienz je Kanal

Im Kurvenmodus braucht jede Operation einen Divisor **je Kanal**. Dazu wird
jeder Kanal über die Energiekalibrierung des Spektrums (dieselbe wie im Plot,
Override eingeschlossen) auf die Kurve abgebildet:

$$
\varepsilon_c =
\begin{cases}
\varepsilon\bigl(E(c)\bigr), & E(c) > 0 \text{ und } E_\mathrm{min} \le E(c) \le E_\mathrm{max}\\
\text{neutral (Kanal bleibt unkorrigiert)}, & \text{sonst}
\end{cases}
$$ (ef-vektor)

Erklärung
: $E(c) = k_0 + k_1 c + k_2 c^2$ an der Kanalmitte ({eq}`ek-polynom`). Ein
  Kanal außerhalb der Kurve, mit $\varepsilon_c \le 0$ oder nicht endlichem
  Wert bleibt so, wie er ist (Divisor 1).

Umsetzung
: `plotspe/core/efficiency.py:efficiency_vector` (mit `fallback=None`),
  aufgerufen in `plotspe/gui_modern/driver.py:efficiency_divisors`; die
  Prüfung eines Werts in `plotspe/gui_modern/driver.py:_usable_curve_value`.

% beispiel: ef-vektor
Beispiel
: Kalibrierung $(-0{,}35;\ 0{,}5;\ 0)$, Kurve aus dem Fit-Beispiel: Kanal 1324
  liegt bei 661,65 keV, $\varepsilon_{1324}$ = 0,014801. Kanal 100 liegt bei
  49,65 keV, unter $E_\mathrm{min}$: kein Wert, der Kanal bleibt unkorrigiert.

## Teilen durch die Effizienz

$$
n'_c = \frac{n_c}{\varepsilon_c}
$$ (ef-teilen)

Erklärung
: $\varepsilon_c$ ist im Skalarmodus für alle Kanäle dieselbe Zahl, im
  Kurvenmodus {eq}`ef-vektor`. Ein Divisor $\le 0$, keine Zahl oder nicht
  endlich gilt als 1 (ein negativer würde aus einem Subtract ein Add machen);
  wäre der Quotient nicht endlich (winziger Kurvenwert), bleibt der Kanal
  unkorrigiert. Jede Zahl wird **genau einmal** geteilt: der Plot teilt in
  den Datenspalten und rundet dort auf 4 Nachkommastellen, das gnuplot-Skript
  teilt dann durch 1 (früher wurde doppelt geteilt). Add/Subtract teilen
  ungerundet und runden erst das Ergebnis (Kapitel {doc}`verrechnen`).

Umsetzung
: `plotspe/core/spectrum_math.py:divide_by_efficiency`,
  `plotspe/core/spectrum_math.py:divisor_at`,
  `plotspe/core/spectrum_math.py:_usable`,
  `plotspe/core/spectrum_math.py:corrected_count`; Plot:
  `plotspe/gui_modern/driver.py:build_data_columns`.

% beispiel: ef-teilen
Beispiel
: Skalar 0,25: 1234 Counts werden 4936,0. Je Kanal mit den Divisoren
  0,5 / kein Wert / -2 werden aus je 1000 Counts (2000; 1000; 1000) – der
  zweite Kanal liegt außerhalb der Kurve, der dritte Divisor ist unbrauchbar.

## Welche Effizienz gilt für welches Spektrum

Jede Zeile der Spektrenliste hat eine Spalte *Efficiency*: einen Divisor
(Text) und einen Modus.

| Modus | Es gilt |
|---|---|
| Skalar | der Divisor der Zeile (unbrauchbar → 1, das Feld wird rot) |
| Kurve | die **eigene** Kurve des Spektrums; sonst die **gemeinsame** Kurve; gibt es keine, der Divisor der Zeile – das Programm meldet es |

Eine eigene oder gemeinsame Kurve entsteht im Effizienzdialog (*Analysis ›
Efficiency curve…*, Ziel „this spectrum“ oder „shared“). `eff_var` und der
gespeicherte Modus sind nur noch die Vorgabe für **neu geladene** Spektren.

Wo die Effizienz eingeht: Plot, csv-Export und ROI-Rohsumme, Add/Subtract
(beide Varianten), Excel-Export (mit eigenen Formeln) und die Spalte
„Net/ε“ der ROI-Analyse. **Roh** bleiben ROI-Statistik, Peak-Fit, Rebin und
der HDTV-Export, weil sie Poisson-Counts voraussetzen.

Umsetzung
: `plotspe/gui_modern/driver.py:resolve_efficiency` (die eine
  Auflösungsstelle), `plotspe/gui_modern/driver.py:efficiency_divisors`,
  `plotspe/gui_modern/driver.py:efficiency_notes` (Meldung „curve mode, but
  there is no efficiency curve“).
