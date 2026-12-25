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
  | Am-241 | 119,80 | 59,54 | -0,0022 |
  | Cs-137 | 1324,02 | 661,657 | 0,0001 |
  | Co-60 | 2347,12 | 1173,228 | 0,0172 |
  | Co-60 | 2665,71 | 1332,492 | -0,0151 |

  Ergebnis: $k_0$ = -0,3583 keV, $k_1$ = 0,5000039 keV/Kanal,
  $\chi^2$ = 0,000527 keV² bei $\nu$ = 2 Freiheitsgraden.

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
: Dieselben vier Punkte mit $\sigma_{E,i} = 0{,}05$ keV: $\chi^2$ = 0,211
  ($\nu$ = 2), also $s = 1$; $E(2000)$ = 999,649 keV, $\sigma_E(2000)$ =
  0,0268 keV. Mit $\sigma_{E,i} = 0{,}005$ keV streuen die Punkte mehr, als
  die σ sagen: $\chi^2$ = 21,06, $s$ = 10,532, $\sigma_E(2000)$ = 0,00870 keV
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
  der Datei `$MCA_CAL:`, `3`, `-0.35825124 0.50000387 0` und `$ENER_FIT:`,
  `-0.35825124 0.50000387`.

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

## Zweite y-Achse als Umrechnung

Die zweite y-Achse zeigt entweder eigene Spektren (Umschalter **y1 | y2** je
Zeile, A005) oder — *Plot settings › Axes › Second y axis › Shows* — eine
**Umrechnung der ersten**: dieselben Höhen in einer anderen Größe, etwa die
Zählrate links und die Aktivität rechts. Dann liegen alle Spektren auf y1; was
eine Zeile auf y2 stellt, bleibt gespeichert und gilt wieder, sobald die Achse
eigene Spektren zeigt.

$$
y_2 = f(y),\qquad f(y) = a\,y + b \quad\text{oder eine Formel in } y,\qquad
y = f^{-1}(y_2)
$$ (ek-y2-umrechnung)

Erklärung
: Die Achse rechts ist eine **Kopie von y1** (gleicher Bereich, linear oder log
  wie y1) mit einer Tick-Liste: runde Werte $y_2$, jeder an der y1-Höhe
  $y = f^{-1}(y_2)$. Für Faktor und Offset ist das exakt $y = (y_2-b)/a$
  ($a \ne 0$, auch negativ: dann fällt die Achse); für eine Formel sucht das
  Programm die Stelle zwischen zwei Stützstellen (Illinois-Verfahren) auf
  relativ $10^{-9}$ genau.

  **Formel:** Variable `y`; `+ - * /`, `^` oder `**` für Potenzen (`2^3^2` =
  512, `-y^2` = $-(y^2)$), Klammern, Zahlen mit Punkt oder Komma (`1,5*y`),
  die Konstanten `pi` und `e` und die Funktionen `sqrt exp ln log log10 sin cos
  tan asin acos atan sinh cosh tanh abs` mit je **einem** Argument (`log` ist
  wie `ln` der natürliche Logarithmus). Alles andere — andere Namen, Attribute,
  Vergleiche, Zeichenketten — lehnt das Programm ab, ohne etwas auszuführen;
  die Meldung nennt die Stelle (1 = erstes Zeichen). Wo $f$ nicht definiert
  ist (Wurzel aus Negativem, Division durch 0), gibt es keinen Wert und keinen
  Tick.

  **Monotonie:** $f$ muss auf dem **ganzen y-Bereich des Plots** streng
  monoton sein, sonst gehört zu einem Tick mehr als eine Höhe. Das Programm
  tastet $f$ an 2001 Stellen ab (bei log y logarithmisch verteilt), sucht die
  Ränder des definierten Teils auf Rechengenauigkeit und nennt, was es findet:
  eine Umkehr, eine Polstelle oder einen Sprung, einen konstanten Verlauf,
  eine Lücke. Dann zeichnet es den Plot **ohne** die zweite Achse und sagt es
  in der Statusleiste; im Dialog steht es schon beim Tippen unter dem Feld.
  Für ein nicht monotones $f$ ist eine aus y berechnete Kurve als eigenes
  Spektrum auf y2 der Weg — das kann plotSPE noch nicht.

  **Ticks:** runde Werte 1-2-5 wie auf der zweiten x-Achse ({eq}`ek-einheiten`),
  bei log y je Dekade, wenn $f$ dort in Faktoren wächst ($y^2$, $1/y$, √y);
  ln y und log10 y sind auf einer log-Achse gerade Linien und bekommen
  gleichmäßige Schritte (0, 1, 2 … 9). Auch auf einer linearen Achse gibt es Werte je
  Dekade, wenn $f$ dort mehr als sechs Dekaden überspannt (`exp(y/10)` auf 0 … 1200:
  1e1, 1e9, 1e17 … statt nur einem Tick oben) — gemessen über 5 … 95 % der Höhe, so
  dass ein Pol am Rand nicht zählt (`1000/y` auf 0 … 1200: 10, 4, 2, 1,5, 1).
  Nach jedem Schritt der Auswahl gilt: keine zwei Ticks näher als 1/16 der
  Achsenhöhe (auf log y im log-Raum); von zweien bleibt der rundere. Für Faktor und Offset sind sie gleichmäßig verteilt;
  bei einer Formel (oder log y) liegen sie ungleichmäßig und werden
  ausgedünnt, bis zwei mindestens 1/16 der Achsenhöhe auseinander liegen
  (die rundesten bleiben). Bleiben weniger als drei, versucht das Programm es
  noch einmal mit dem Wertebereich zwischen 5 % und 95 % der Höhe. Ein Tick
  genau am Rand des definierten Teils, der den einzigen Wert zwischen sich
  und dem nächsten Tick verdrängt hat, macht diesem Platz (√y auf 0 … 1200:
  5, 10, 15 … statt 0, 10, 15 …). Bleibt danach ein Stück der Achse ohne
  Tick, das breiter als ein Drittel der Höhe ist (zwischen zwei Ticks oder
  bis zum Rand des definierten Teils), wird es mit einem Schritt aufgefüllt:
  dem größten 1-2-5-Schritt, dessen Werte 1/16 Abstand halten und keine Lücke
  über einem Drittel lassen (ln y auf 1 … 1200: 6, 6,2, 6,4 … 7, nicht 6, 6,5,
  6,8, 7). Passt keiner, wird das Stück an seinem rundesten Wert in der Mitte
  geteilt und jede Hälfte für sich gefüllt (`1000/y`: 5 | 2, 1,5, 1); passt
  auch das nicht, lieber ein Tick weniger. So deckt auch ein stark
  gekrümmtes $f$ die ganze Höhe ab; für ein lineares $f$ ändert sich nichts.

  Jede Beschriftung ist $f$ an ihrer Höhe in den Stellen, die sie zeigt: ein
  runder Wert, den $f$ auf dem Bereich nicht annimmt, fällt weg, statt an den
  Rand geschoben zu werden. Zeigt eine Achse sehr große oder kleine Werte
  (ab $10^6$ oder unter $10^{-4}$), stehen alle Beschriftungen in
  Exponentform (`1e5`, `1.4e6`), nie `800000` neben `1e6`; zwei gleiche
  Beschriftungen gibt es nicht. Ändert sich $f$ auf dem Bereich weniger, als
  eine Beschriftung zeigen kann (`1+1e-10*y` auf 1000 … 1000,01), gibt es keine
  Achse, sondern den Hinweis, dass sich die Umrechnung dort kaum ändert. Läuft $f$ über (`exp(y)` auf 0 … 1200 ab
  y ≈ 709), bekommt nur der Teil Ticks, auf dem $f$ eine Zahl ist; der
  Hinweis nennt dann den größten Wert als 1.798e308. Lässt sich gar kein
  Tick berechnen (auch wenn die Rechnung ihre Zeit von 0,25 s überschreitet),
  zeichnet das Programm den Plot ohne zweite y-Achse und sagt es in der
  Statuszeile und im Dialog — es hängt und stürzt nicht.

  **y-Bereich:** gnuplot zeichnet die Achse nicht selbst um; das Programm
  rechnet den y1-Bereich vorher aus, den gnuplot von sich aus wählen würde
  (dieselbe Autoskalierung wie für die zweite x-Achse: nächster Tick linear,
  nächste Dekade log, auch die halb offenen Formen `0<*`), setzt ihn je Plot
  fest auf y1 und y2 und legt die Ticks hinein. Auch ein Teilbild ohne Ticks
  (*Multiple plots*, $f$ dort nicht monoton) setzt seinen eigenen Bereich, damit
  kein fester Bereich ins nächste Teilbild übergeht; ohne Daten im x-Bereich
  gelten die Bereichsfelder. y1 sieht deshalb genauso aus
  wie ohne Umrechnung. Richten die *Custom commands* die y-Achse selbst ein
  (`set yrange`, `set logscale y`, `set autoscale`, `set offsets` …), passt
  die Vorhersage nicht mehr: die zweite Achse entfällt mit Hinweis.

Umsetzung
: `plotspe/core/axis_transform.py:parse_formula`,
  `plotspe/core/axis_transform.py:Y2Scale`,
  `plotspe/core/axis_transform.py:Y2Axis.to_y1`,
  `plotspe/core/axis_transform.py:y2_tics`,
  `plotspe/core/units.py:axis_range`,
  `plotspe/gui_modern/driver.py:y2_conversion`.

% beispiel: ek-y2-umrechnung
Beispiel
: Faktor 0,5, Offset 3 auf dem y-Bereich 0 … 1200: Ticks 100, 200, …, 600
  an den y1-Höhen 194, 394, …, 1194; zu $y_2$ = 503 gehört y = 1000. Die
  Formel `7*sqrt(y)/sin(y)` ist auf 1 … 3 **nicht** monoton: sie fällt von
  8,3188 bei y = 1 auf 8,2233 bei y ≈ 1,166 (dort ist $\sin y = 2y\cos y$)
  und steigt dann auf 85,915 bei y = 3; die Meldung sagt „turns at y ≈ 1.167“.
  Auf 1,2 … 3 steigt sie; der Tick 20 sitzt bei y = 2,5487. Auf 1 … 4 hat
  sie bei π eine Polstelle. `sqrt(y)` auf −5 … 100: Ticks 2, 4, 6, 8, 9, 10,
  keiner unter y = 0. `1000/y` auf 20 … 1200: Ticks 50, 10, 5, 2, 1,5, 1 —
  über die ganze Höhe, nicht nur im untersten Sechstel.

## Vorgaben der zweiten y-Achse: Zählrate und Aktivität

Die beiden häufigsten Umrechnungen gibt es ohne Formel — *Plot settings › Axes
› Second y axis › Shows* „Preset: count rate of y1“ oder „Preset: activity of
y1“. Beide sind ein Faktor, $y_2 = k\,y$ (der Fall Faktor und Offset 0 von
{eq}`ek-y2-umrechnung`); plotSPE erkennt, was y1 zeigt, und rechnet nur den
fehlenden Rest:

$$
R = \frac{N}{t_\text{live}},\qquad
A = \frac{R}{\varepsilon\,I_\gamma} = \frac{N}{t_\text{live}\,\varepsilon\,I_\gamma},\qquad
k = \frac{1}{t_\text{live}^{\,[y_1 = N]}\;\varepsilon^{\,[y_1\ \text{nicht}\ \div\varepsilon]}\;I_\gamma\;u}
$$ (ek-y2-vorgaben)

Erklärung
: $N$ sind die Counts eines Kanals, $t_\text{live}$ die Livetime, $\varepsilon$
  die Vollenergie-Nachweiswahrscheinlichkeit und $I_\gamma$ die
  Emissionswahrscheinlichkeit (Gammas je Zerfall) **einer** Linie, $u$ die
  Einheit (1 für Bq, $10^3$ für kBq, $10^6$ für MBq). Die eckigen Klammern
  sagen, wann ein Teil zählt: $t_\text{live}$ nur, solange y1 Counts zeigt
  (*Divide by livetime* aus) — zeigt y1 schon Counts pro Sekunde, ist der
  Faktor der Zählrate 1, und das Programm sagt „y1 shows counts per second
  already“; $\varepsilon$ nur, solange y1 nicht schon durch die Effizienz
  geteilt ist (Zeile im Kurvenmodus mit einer Kurve oder mit einem Divisor
  ungleich 1) — sonst würde sie zweimal angewandt. Eine Kurve teilt y1
  außerhalb ihres Gültigkeitsbereichs nach der Regel `eff_outside` (Kapitel
  {doc}`effizienz`): mit `extrapolate` (Standard) durch das extrapolierte
  $\varepsilon$ – liegt die Linie ($E$ bekannt: aus der Bibliothek oder dem
  Feld E) außerhalb, ist y1 auch dort geteilt, die Achse nimmt kein eigenes
  $\varepsilon$, und der Hinweis sagt „ε an der Linie extrapoliert“; mit
  `hide` zeigt y1 dort nichts, die Achse gilt für die geteilten Kanäle. Nur
  mit `raw` bleiben die Counts außerhalb, wie sie sind: dann zeigt y1 an einer
  Linie außerhalb rohe Counts, und die Achse wendet das $\varepsilon$ ihrer
  eigenen Felder an (Zahl oder Kurve bei $E$), mit Hinweis. Die Grenze ist
  immer dieselbe, nach der die Daten geteilt werden. Ohne $E$ kann das
  Programm das nicht prüfen, nimmt ein geteiltes y1 an und sagt es. So
  geben alle Einstellungen von y1 für dasselbe Spektrum **an der gewählten
  Linie** dieselbe Aktivitätsachse.

  Alles gilt für das **erste geplottete Spektrum**: seine Livetime, seine
  Effizienz. Haben weitere Spektren eine andere Livetime, sagt die
  Statusleiste, dass die Achse für das erste gilt.

  **ε** ist eine Zahl ($0 < \varepsilon \le 1$) oder wird aus der
  Effizienzkurve des ersten Spektrums (seiner eigenen, sonst der gemeinsamen,
  Kapitel {doc}`effizienz`) bei der Energie $E$ der Linie gelesen — auch wenn
  y1 nicht durch sie geteilt ist. Liegt $E$ außerhalb des Bereichs der Kurve,
  wird extrapoliert, und der Hinweis sagt es.

  **I_γ** ist eine Zahl — wahlweise in Prozent (z. B. 80) oder als Bruchteil
  (0,8), beschriftet neben dem Feld; 80 als Bruchteil lehnt das
  Programm ab, statt eine Aktivität um den Faktor 100 falsch zu zeigen, und
  zu einem Prozentwert unter 1 fragt der Hinweis „I_γ = 0.8 % — meant
  80 %?“ (der Wert gilt trotzdem; es gibt Linien unter 1 %) — oder
  eine Linie aus der Nuklid-Bibliothek (NucDB, Kapitel {doc}`peaks`): Nuklid und
  Linie geben $I_\gamma$ und auch $E$ für die Kurve.

  Da $E$, $\varepsilon$ und $I_\gamma$ von der Energie abhängen, **gilt die
  Aktivitätsachse nur für die gewählte Linie**; andere Peaks im selben Plot
  zeigen an ihr keine Aktivität. Die Beschriftung lautet „Count rate [1/s]“
  bzw. „Activity [Bq]“ (deutsch „Zählrate“, „Aktivität“), solange
  *Automatic label* an ist. Eine Zerfallskorrektur auf einen Bezugszeitpunkt
  rechnet die Achse nicht; sie zeigt die Aktivität während der Messung. Die
  Unsicherheit der Aktivität steht ebenfalls nicht an der Achse.

Umsetzung
: `plotspe/core/y2_presets.py:rate`,
  `plotspe/core/y2_presets.py:activity`,
  `plotspe/core/y2_presets.py:igamma_of`,
  `plotspe/gui_modern/driver.py:y2_preset`,
  `plotspe/gui_modern/driver.py:any_efficiency_curve`,
  `plotspe/core/axis_transform.py:scale_of`.

% beispiel: ek-y2-vorgaben
Beispiel
: Beispielwerte: Livetime 250 s, ε = 0,02, eine Linie mit $I_\gamma$ = 80 %.
  Zeigt y1 Counts, ist $k$ = 0,2500000 Bq je Count;
  1000 Counts stehen an der Achse bei 250,00 Bq (0,25000 kBq). Zeigt y1
  Counts pro Sekunde (y = 4 1/s), ist $k$ = 62,50000, durch ε geteilt
  (y = 50000) $k$ = 0,005000000 — beide Male wieder 250,00 Bq. Die Zählrate
  derselben 1000 Counts ist $k$ = 0,004 je Count, also 4 1/s.
