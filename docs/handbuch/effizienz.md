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
  Wert den Zahlenbereich verlässt, gibt `eval` keinen Wert (kein stilles
  Extrapolieren – ein Polynom 4. Grades in $\ln E$ läuft außerhalb schnell
  weg). Was ein Spektrum außerhalb bekommt, regelt die Einstellung
  `eff_outside` – extrapoliert, beschränkt und markiert ({eq}`ef-vektor`).

Umsetzung
: `plotspe/core/efficiency.py:EffCurve.eval`,
  `plotspe/core/efficiency.py:EffCurve.in_range`; gespeichert wird die Kurve
  als JSON über `plotspe/core/efficiency.py:EffCurve.to_dict`.

% beispiel: ef-modell
Beispiel
: Mit der Kurve aus dem Fit-Beispiel unten ($b_0$ = -0,452368,
  $b_1$ = -0,355078, $b_2$ = -0,034483) ist $\varepsilon$(661,657 keV) =
  0,014801.

% beispiel: ef-bereich
Beispiel
: Dieselbe Kurve gilt von 121,78 keV bis 1408,01 keV. Bei 50 keV gibt sie
  keinen Wert; extrapoliert ist es 0,0936 – keine Messung liegt dort, darum
  markiert das Programm jeden so geteilten Bereich.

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
  | 964,06 | 0,0108 | -0,0080 |
  | 1408,01 | 0,0080 | 0,0108 |

  Ergebnis: $b_0$ = -0,452368, $b_1$ = -0,355078, $b_2$ = -0,034483,
  $\chi^2$ = 1,445 bei $\nu$ = 2.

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
  $\varepsilon$. Mit 1 % je Stützstelle: $\chi^2$ = 5,780, $s$ = 2,890,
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
\varepsilon\bigl(E(c)\bigr), & E_\mathrm{min} \le E(c) \le E_\mathrm{max}\\
\varepsilon\bigl(E(c)\bigr) \text{ extrapoliert}, & \text{außerhalb, Regel extrapolate und } \varepsilon_\downarrow \le \varepsilon \le \varepsilon_\uparrow\\
\text{neutral (Kanal bleibt unkorrigiert)}, & \text{außerhalb, Regel raw}\\
\text{leer}, & \text{sonst}
\end{cases}
$$ (ef-vektor)

Erklärung
: $E(c) = k_0 + k_1 c + k_2 c^2$ an der Kanalmitte ({eq}`ek-polynom`). Was
  ein Kanal **außerhalb** des Bereichs der Kurve bekommt, ist eine Einstellung
  für alle Kurven: im Effizienzdialog unter der Kurvenvorschau *Outside the
  range* (Schlüssel `eff_outside`, wirkt sofort):

  | Regel | Kanal außerhalb |
  |---|---|
  | *extrapolate ε (marked in the plot)* – `extrapolate`, Standard | durch die über ihren Bereich fortgesetzte Kurve geteilt, solange $\varepsilon_\downarrow \le \varepsilon \le \varepsilon_\uparrow$ (Schranke unten); sonst leer |
  | *leave the counts undivided* – `raw` | unkorrigiert – das Verhalten vor A062 |
  | *do not show* – `hide` | leer |

  So springt die Einheit an der Grenze nicht mehr: vorher war innen durch
  $\varepsilon$ geteilt und außen roh – ein Peak an der Grenze war halb
  geteilt, und eine Aktivitätsachse ({doc}`energiekalibrierung`) zeigte ein
  Vielfaches. Auch eine Konfiguration von vor A062 (ohne den Schlüssel)
  extrapoliert – eine bewusste Änderung; `raw` stellt das alte Verhalten her.

  **Schranke:** Ein extrapoliertes $\varepsilon$ muss in
  $[\varepsilon_\downarrow, \varepsilon_\uparrow]$ liegen, gemessen an der
  Kurve selbst: $\varepsilon_\downarrow = \varepsilon_\mathrm{klein}/10$ und
  $\varepsilon_\uparrow = \min(1;\ 100\,\varepsilon_\mathrm{groß})$, mit dem
  kleinsten und größten $\varepsilon$ der Kurve in ihrem Bereich (an den
  Enden oder wo die Ableitung des Polynoms verschwindet – exakt, nicht
  abgetastet). Eine Vollenergie-Effizienz ist eine Wahrscheinlichkeit
  (höchstens 1). Nach unten entscheidet die y-Skala: eine Kurve, die zu
  kleinen Energien abfällt (bei HPGe unterhalb des Maximums üblich), liefert
  nahe 0 keV extrapoliert $\varepsilon$ bis $10^{-6}$ und kleiner – ein
  Kanal würde mit einer Million multipliziert und überragte jeden echten Peak.
  Mit einem Zehntel des kleinsten gemessenen Werts wird ein Kanal außerhalb
  höchstens zehnmal so stark geteilt wie der am stärksten geteilte innerhalb.
  Nachgemessen: eine kubische Kurve 120–1400 keV ($\varepsilon$ 0,0138 bis
  0,0388) wird unter etwa 6 keV leer (vorher erst unter 0,7 keV, mit
  $\varepsilon$ = 1,9·10⁻⁶ bei 0,75 keV); die Vorgabe „Danieles efficiency“
  ($\varepsilon$ 0,0166 bis 0,148) bleibt bis 0,15 keV extrapoliert (dort
  0,0037). Ein größeres $\varepsilon$ senkt die Counts nur, darum oben das
  weitere 100-Fache. Ein Polynom in $\ln E$, das außerhalb wegläuft, gibt so
  keinen absurden Wert, sondern einen leeren Kanal. Innerhalb des Bereichs gilt die Kurve ohne
  Schranke – sie ist die Messung. Leer sind in `extrapolate` und `hide` auch
  Kanäle mit $E \le 0$ und solche, deren Wert keine positive endliche Zahl ist;
  in `raw` bleiben sie unkorrigiert.

  **Leer** heißt: im Plot eine Lücke (beide Engines), im csv-Export `nan` in
  den korrigierten Spalten, im Excel-Export eine leere Zelle; in Add/Subtract
  und der ROI-Rohsumme zählt ein leerer Kanal 0 – und beide sagen es: Add und
  Subtract nennen je Spektrum, wie viele Kanäle mit Counts so mit 0 eingingen
  (Rückfrage, Statusleiste, Automatik-Konsole), der ROI-Bericht nennt je ROI
  die leeren Kanäle, eine ROI ganz außerhalb ausdrücklich (Fenster und
  Abschnitt „Notes“ der Berichtsdatei).

  **Markierung** (nur `extrapolate`): der Plot schattiert die x-Bereiche mit
  extrapoliertem $\varepsilon$ dezent grau, mit der kleinen senkrechten
  Beschriftung „ε extrapolated“ (deutsch „ε extrapoliert“) – in gnuplot und
  matplotlib, in Vorschau und Dateien, im Multiple-Plot je Teilplot mit den
  Bereichen seines Spektrums, auf den x-Bereich des Plots beschnitten. Die
  Statusleiste (Automatik: die Konsole) nennt Spektren und Bereiche, etwa
  „Efficiency curve outside its range: a.spe: ε extrapolated at E < 100 keV,
  E > 2000 keV“, und wie viele Kanäle leer bleiben. Die csv-Kopfzeile hängt
  an, für welche Kanäle extrapoliert wurde und welche leer sind; die
  Excel-Mappe rechnet dieselbe Regel mit eigenen Formeln (Parameter
  `EffOutside`, `Eff_XMin`, `Eff_XMax`, Spalte „Efficiency note“, Kapitel
  {doc}`batch_exporte`). Die Effizienz einer ROI an ihrem Schwerpunkt
  (Spalte „Net/ε“) folgt dieser Regel nicht: dort gilt außerhalb weiter das
  neutrale $\varepsilon = 1$.

Umsetzung
: `plotspe/core/efficiency.py:channel_efficiency`,
  `plotspe/core/efficiency.py:channel_efficiencies`,
  `plotspe/core/efficiency.py:plausible_extrapolation`,
  `plotspe/core/efficiency.py:plausible_bounds`, die Regel aus der
  Einstellung `plotspe/core/efficiency.py:outside_mode_of`; aufgerufen in
  `plotspe/gui_modern/driver.py:efficiency_channels` (und damit
  `plotspe/gui_modern/driver.py:efficiency_divisors`). Markierung:
  `plotspe/gui_modern/driver.py:eff_mark_spans`,
  `plotspe/gui_modern/driver.py:eff_mark_commands`,
  `plotspe/core/mpl_backend.py:_draw_eff_marks`; Hinweis:
  `plotspe/gui_modern/driver.py:eff_outside_note`; Exporte:
  `plotspe/core/export.py:efficiency_head_note`,
  `plotspe/core/xlsx_export.py:channel_efficiency_formula`.

% beispiel: ef-vektor
Beispiel
: Kalibrierung $(-0{,}35;\ 0{,}5;\ 0)$, Kurve aus dem Fit-Beispiel: Kanal 1324
  liegt bei 661,65 keV, $\varepsilon_{1324}$ = 0,014801. Kanal 100 liegt bei
  49,65 keV, unter $E_\mathrm{min}$: mit `extrapolate` $\varepsilon_{100}$ =
  0,093970 (markiert), mit `raw` bleibt er unkorrigiert, mit `hide` ist er
  leer. Kanal 1 liegt bei 0,15 keV: extrapoliert wäre $\varepsilon$ = 1,102 –
  mehr als 1, der Kanal bleibt leer.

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
| Kurve | die **eigene** Kurve des Spektrums; sonst die **gemeinsame** Kurve – die gefittete oder die gewählte eingebaute Vorgabe (unten); gibt es keine, der Divisor der Zeile – das Programm meldet es |

Eine eigene oder gemeinsame Kurve entsteht im Effizienzdialog (*Analysis ›
Efficiency curve…*, Ziel „this spectrum“ oder „shared“). Statt der gefitteten
gemeinsamen Kurve lässt sich eine eingebaute Kurve wählen (*Shared curve*,
Abschnitt Vorgegebene Kurven). `eff_var` und der gespeicherte Modus sind nur
noch die Vorgabe für **neu geladene** Spektren; Standard ist *Scalar*.

Wo die Effizienz eingeht: Plot, csv-Export und ROI-Rohsumme, Add/Subtract
(beide Varianten), Excel-Export (mit eigenen Formeln) und die Spalte
„Net/ε“ der ROI-Analyse. **Roh** bleiben ROI-Statistik, Peak-Fit, Rebin und
der HDTV-Export, weil sie Poisson-Counts voraussetzen.

Umsetzung
: `plotspe/gui_modern/driver.py:resolve_efficiency` (die eine
  Auflösungsstelle), `plotspe/gui_modern/driver.py:efficiency_divisors`,
  `plotspe/gui_modern/driver.py:efficiency_notes` (Meldung „curve mode, but
  there is no efficiency curve“).

## Vorgegebene Kurven

plotSPE bringt eine gemessene Effizienzkurve mit, die man wählen kann, ohne
Stützstellen einzugeben (seit A044): **„Danieles efficiency“** (Schlüssel
`daniele`). Ge(Li)-Detektor, kalibriert mit Punktquellen Am-241, Ba-133,
Cs-137 und Eu-152, je 300 s gemessen; die Aktivitäten zum Referenzdatum
(1.6.1975, Eu-152 1.1.1978) sind auf den Messtag (18.7.2024) zerfallskorrigiert.

$$
\varepsilon_i = \frac{R_i}{I_{\gamma,i}\, A(t)},\qquad
R_i = \frac{N_\mathrm{brutto} - N_\mathrm{Untergrund}}{300\ \mathrm{s}},\qquad
A(t) = A_0\, e^{-\lambda t}
$$ (ef-vorgabe-punkt)

Erklärung
: $R_i$ Netto-Zählrate der Linie (Untergrund abgezogen), $I_{\gamma,i}$
  Emissionswahrscheinlichkeit, $A_0$ Aktivität zum Referenzdatum, $\lambda$
  Zerfallskonstante, $t$ Zeit bis zur Messung. Die zwölf Linien zwischen
  121,78 und 1408 keV bilden die Kurve. Drei Werte derselben Auswertung
  (59,54 keV Am-241, 80,99 und 160,61 keV Ba-133) hat die Auswertung selbst
  weggelassen – sie gehören **nicht** zur Kurve. Die Punkte haben keine
  Unsicherheiten: der Fit ist ungewichtet, die Kurve hat **kein** Band
  ({eq}`ef-band`).

Umsetzung
: Die Punkte und die Koeffizienten stehen als Konstanten in
  `plotspe/core/efficiency_presets.py:DANIELE`; ein Test rechnet die Punkte aus
  den Rohwerten nach und fittet sie mit
  `plotspe/core/efficiency.py:fit_efficiency` neu (Ergebnis = Konstanten).

% beispiel: ef-vorgabe-punkt
Beispiel
: Cs-137, 661,657 keV: 1255081 Counts brutto, 5 Untergrund, also
  $R$ = 4183,587 s⁻¹; $A_0$ = 11,66 µCi, also $A_0$ = 431420 Bq,
  $\lambda$ = 7,3·10⁻¹⁰ s⁻¹, $t$ = 1550448000 s, also
  $A(t)$ = 139108,6 Bq; mit $I_\gamma$ = 0,851 wird
  $\varepsilon$ = 0,035340.

% beispiel: ef-vorgabe-punkte
Beispiel
: Die zwölf Stützstellen und ihre Residuen $r_i$ (Log-Raum) im Fit 2. Grades:

  | $E_i$ / keV | Quelle | $\varepsilon_i$ | Residuum $r_i$ |
  |---|---|---|---|
  | 121,78 | Eu-152 | 0,1511 | 0,019 |
  | 244,6974 | Eu-152 | 0,0880 | -0,090 |
  | 276,399 | Ba-133 | 0,0910 | 0,035 |
  | 302,85 | Ba-133 | 0,0819 | 0,001 |
  | 356,0129 | Ba-133 | 0,0669 | -0,069 |
  | 383,8485 | Ba-133 | 0,0781 | 0,150 |
  | 661,657 | Cs-137 | 0,0353 | -0,122 |
  | 867,38 | Eu-152 | 0,0321 | 0,077 |
  | 964,057 | Eu-152 | 0,0217 | -0,193 |
  | 1085,837 | Eu-152 | 0,0321 | 0,336 |
  | 1112,076 | Eu-152 | 0,0215 | -0,033 |
  | 1408 | Eu-152 | 0,0149 | -0,111 |

  Die Punkte streuen um etwa 16 % um die Kurve (am stärksten 1085,837 keV,
  +40 %) – das ist die Genauigkeit dieser Kurve.

% beispiel: ef-vorgabe-grad
Beispiel
: Gewählt ist Grad 2: Vergleich der Grade 1 bis 4 über dieselben zwölf
  Punkte – Reststreuung $s = \sqrt{\chi^2/\nu}$ im Log-Raum, AIC und BIC
  ($n \ln(\chi^2/n) + 2k$ bzw. $+ k \ln n$, $k$ = Zahl der Koeffizienten) und
  der Vorhersagefehler, wenn man jeden Punkt einmal weglässt (LOO, rms im
  Log-Raum):

  | Grad | $s$ | AIC | BIC | LOO |
  |---|---|---|---|---|
  | 1 | 0,172 | -40,4 | -39,5 | 0,197 |
  | 2 | 0,157 | -41,9 | -40,5 | 0,175 |
  | 3 | 0,165 | -40,1 | -38,1 | 0,205 |
  | 4 | 0,176 | -38,1 | -35,7 | 1,417 |

  Grad 2 ist in allen vier Spalten am besten. Grad 1 (eine Gerade im
  log-log-Bild) verfehlt die Krümmung bei kleinen Energien, Grad 3 und 4
  folgen nur der Streuung (Grad 4, die Vorgabe des Fit-Dialogs, sagt einen
  weggelassenen Punkt sehr schlecht vorher).

% beispiel: ef-vorgabe-kurve
Beispiel
: Die Kurve ({eq}`ef-modell`, Grad 2): $b_0$ = -3,112047, $b_1$ = 1,008836,
  $b_2$ = -0,157912; gültig von 121,78 keV bis 1408 keV.
  $\varepsilon$(662 keV) = 0,039897, $\varepsilon$(1332 keV) =
  0,017818. Bei 59,54 keV gibt sie keinen Wert (erzwungen extrapoliert
  0,1966 – der weggelassene Messwert war 0,0810).

So wird sie benutzt: im Hauptfenster im Kasten *Analysis* unter
*Efficiency for new spectra* die Zeile *Shared curve* auf „Preset: Danieles
efficiency“ stellen (Standard bleibt *Fitted curve*), dann *Curve* und
*Apply to all* – oder im Effizienzdialog dieselbe Auswahl. Die Kurve gilt für
jedes Spektrum im Kurvenmodus **ohne eigene** Kurve; eine eigene Kurve bleibt
unberührt, die gefittete gemeinsame Kurve bleibt gespeichert und gilt wieder,
sobald *Fitted curve* gewählt ist. Gespeichert (Konfiguration, Sitzung) wird
der Schlüssel **und** die Kurve mit ihren Koeffizienten (`efficiency` →
`preset`); geladen wird mit den gespeicherten Koeffizienten, eine spätere
Änderung der Vorgabe ändert also keine gespeicherte Auswertung. *Load preset
points* im Effizienzdialog übernimmt die zwölf Punkte samt Grad in die Tabelle
– so wird dieselbe Kurve die eigene Kurve eines Spektrums. Ohne Fenster:
Kommandozeile `--efficiency-preset daniele` (Kapitel {doc}`kommandozeile`),
Automatik über den Schlüssel `preset` (Kapitel {doc}`automatik`).

Umsetzung
: `plotspe/core/efficiency_presets.py:selection` (was gespeichert wird),
  `plotspe/core/efficiency_presets.py:curve_of` (gespeicherte Koeffizienten
  vor der Tabelle), `plotspe/gui_modern/driver.py:resolve_efficiency` (eigene
  Kurve, sonst Vorgabe, sonst gefittete Kurve),
  `plotspe/gui_modern/app.py:ModernWindow._on_eff_source_change`,
  `plotspe/gui_modern/calibration_ui.py:EfficiencyDialog._load_preset`.
