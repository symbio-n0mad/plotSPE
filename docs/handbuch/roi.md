# ROI-Auswertung

Eine **ROI** (Region of Interest) ist ein Kanalbereich $lo \dots hi$,
**beide Grenzen eingeschlossen** – aus dem `$ROI`-Block der Datei oder im
Fenster gezogen (Kapitel {doc}`ueberblick`). Die ROI-Analyse (Panel *ROI
analysis*, Excel-Blatt *ROIs*, Batch-Auswertung, Zerfallskorrektur) rechnet für
jede ROI Brutto, Untergrund, Netto, dessen Unsicherheit, Schwerpunkt und
Halbwertsbreite. Die Konvention ist die von ORTEC MAESTRO (Handbuch MAESTRO v7,
Abschn. 4.3.5.1, Gl. (17)–(18)); der gerade Untergrund geht auf Covell zurück
(*Anal. Chem.* 31 (1959) 1785). Festgelegt ist sie in
`docs/CONVENTIONS.md` (Punkte 1–3).

Alle Größen dieses Kapitels sind **Roh-Counts**: keine Effizienz, keine
Livetime – die Statistik setzt Poisson-verteilte Counts voraus. Nur die Spalten
*Net rate* (Kapitel {doc}`zaehlraten`) und *Net/ε* (unten) rechnen weiter.

Durchgehendes Beispiel: 15 Kanäle, Kanal 100 bis 114, Livetime 600 s,
Kalibrierung $(1{,}2;\ 0{,}5;\ 2\cdot 10^{-6})$.

## Grenzen und Randfenster

$$
w = hi - lo + 1,\qquad n = \max\bigl(1,\ \min(n_0,\ \lfloor w/2 \rfloor)\bigr)
$$ (ro-grenzen)

Erklärung
: Zuerst werden die Grenzen auf das Spektrum geschnitten ($lo \ge 0$,
  $hi \le$ letzter Kanal); liegt die ROI ganz außerhalb, gibt es keine Zeile.
  $n$ ist die Zahl der **Randkanäle je Seite**, die den Untergrund bestimmen.
  Sie liegen **innerhalb** der ROI (Maestro). Vorgabe $n_0 = 3$ (Maestros
  Voreinstellung, fest; die Batch-Auswertung und die Excel-Mappe lassen ihn
  einstellen); bei kurzen ROIs wird $n$ so verkleinert, dass beide Fenster
  hineinpassen.

Umsetzung
: `plotspe/core/roi_stats.py:analyze_roi`, Vorgabe
  `plotspe/core/roi_stats.py:EDGE_CHANNELS`.

% beispiel: ro-grenzen
Beispiel
: Die Beispiel-ROI hat $w$ = 15, also $n$ = 3. Eine ROI `100 103` ($w = 4$)
  bekommt $n$ = 2, eine ROI aus einem Kanal $n$ = 1 – dort sind beide
  Randfenster derselbe Kanal und immer $N$ = 0. Eine ROI `110 200` in einem
  Spektrum mit 125 Kanälen wird bis Kanal 124 ausgewertet.

## Brutto, Untergrund, Netto

$$
G = \sum_{i=lo}^{hi} C_i,\qquad
B = w\,\frac{S_\mathrm{lo}/n + S_\mathrm{hi}/n}{2},\qquad
N = G - B
$$ (ro-netto)

Erklärung
: $C_i$ sind die Counts, $S_\mathrm{lo}$ die Summe der ersten $n$, $S_\mathrm{hi}$
  die der letzten $n$ Kanäle der ROI. Der Untergrund ist das Trapez unter der
  Geraden durch die beiden Randmittelwerte, über die volle Breite $w$. Das
  Netto wird **nicht** auf 0 geklemmt: negativ heißt, das Innere der ROI liegt
  unter der Verbindungslinie ihrer Ränder (eine Senke, eine Compton-Kante) –
  das ist Information, kein Fehler (Konvention Punkt 2).

Umsetzung
: `plotspe/core/roi_stats.py:analyze_roi`; dieselben Formeln als Excel-Formeln in
  `plotspe/core/xlsx_export.py:_ROI_COLUMNS` (Kapitel {doc}`batch_exporte`).

% beispiel: ro-netto
Beispiel
: Counts (22; 18; 20; 25; 40; 90; 160; 200; 150; 85; 38; 24; 19; 21; 17):
  $G$ = 929, $S_\mathrm{lo}$ = 60, $S_\mathrm{hi}$ = 57,
  $B = 15 \cdot (20 + 19)/2$, also $B$ = 292,5 und $N$ = 636,5. Eine ROI über
  eine Senke (50; 50; 50; 30; 20; 30; 50; 50; 50) gibt $N$ = -70.

## Unsicherheit des Nettos

$$
\begin{gathered}
f = \frac{w}{2n},\qquad M = G - S_\mathrm{lo} - S_\mathrm{hi},\qquad
N = M + (1 - f)\,(S_\mathrm{lo} + S_\mathrm{hi}),\\
\sigma_N = \sqrt{\max\bigl(M + (1-f)^2\,(S_\mathrm{lo} + S_\mathrm{hi}),\ 0\bigr)}
\end{gathered}
$$ (ro-sigma)

Erklärung
: Weil die Randfenster Teil der Bruttosumme sind, sind $G$ und $B$
  korreliert. Zerlegt man $G$ in das Innere $M$ und die Randsummen, sind die
  Summanden unabhängig, und mit $\mathrm{var}(X) = X$ (Poisson) folgt die
  Formel exakt. Das ist **nicht** die Lehrbuchform
  $\mathrm{var}(N) = G + B\,w/(2n)$ – die setzt Untergrundfenster *außerhalb*
  der Summe voraus und wäre hier zu groß (Konvention Punkt 3). Die Varianz wird
  bei 0 abgeschnitten (Spektren mit negativen Counts); für $w = 1$ ist
  $\sigma_N = 0$.

Umsetzung
: `plotspe/core/roi_stats.py:analyze_roi`.

% beispiel: ro-sigma
Beispiel
: $M$ = 812, $f$ = 2,5, $\mathrm{var}(N) = 812 + 1{,}5^2 \cdot 117$
  = 1075,25, also $\mathrm{var}(N)$ = 1075,25 und $\sigma_N$ = 32,79. Die
  Lehrbuchform gäbe 40,75.

## Schwerpunkt

$$
b_i = \bar S_\mathrm{lo} + \frac{\bar S_\mathrm{hi} - \bar S_\mathrm{lo}}{x_\mathrm{hi} - x_\mathrm{lo}}\,(i - x_\mathrm{lo}),\qquad
\bar c =
\begin{cases}
\dfrac{\sum_i i\,(C_i - b_i)}{\sum_i (C_i - b_i)}, & N > 0\\[1ex]
\dfrac{\sum_i i\,C_i}{G}, & N \le 0,\ G > 0\\[1ex]
(lo + hi)/2, & \text{sonst}
\end{cases}
$$ (ro-schwerpunkt)

Erklärung
: $\bar S = S/n$ sind die Randmittelwerte, verankert in der Mitte ihres Fensters,
  $x_\mathrm{lo} = lo + (n-1)/2$ und $x_\mathrm{hi} = hi - (n-1)/2$ („midpoint
  fractional channel“ bei Maestro). Die Gerade $b_i$ ist symmetrisch zur
  ROI-Mitte, deshalb ist $\sum_i b_i = B$. Der Schwerpunkt ist der
  netto-gewichtete mittlere Kanal; ohne positives Netto der brutto-gewichtete,
  bei einer leeren ROI die Mitte.

Umsetzung
: `plotspe/core/roi_stats.py:_background_profile`,
  `plotspe/core/roi_stats.py:_centroid`.

% beispiel: ro-schwerpunkt
Beispiel
: Die Gerade geht durch 20 bei Kanal 101 und durch 19 bei Kanal 113; in
  der ROI-Mitte ist $b_{107}$ = 19,500. Schwerpunkt $\bar c$ = 106,955.

## Halbwertsbreite

$$
x_\mathrm{l} = i + \frac{y_\mathrm{max}/2 - y_i}{y_{i+1} - y_i},\qquad
x_\mathrm{r} = j - \frac{y_\mathrm{max}/2 - y_j}{y_{j-1} - y_j},\qquad
\mathrm{FWHM} = x_\mathrm{r} - x_\mathrm{l}
$$ (ro-fwhm)

Erklärung
: $y_i = C_i - b_i$ ist das untergrundbereinigte Profil, $y_\mathrm{max}$ sein
  Maximum. Von dort aus wird nach links und rechts der erste Kanal $i$ bzw.
  $j$ gesucht, dessen $y$ unter $y_\mathrm{max}/2$ fällt, und zwischen ihm und
  seinem inneren Nachbarn linear interpoliert (Maestro: „linearly
  interpolated“). Kein Gauß-Fit. Ohne sauberen Peak – $y_\mathrm{max} \le 0$
  oder eine Seite fällt in der ROI nicht unter die halbe Höhe – gibt es keine
  FWHM.

Umsetzung
: `plotspe/core/roi_stats.py:_half_max_crossings`.

% beispiel: ro-fwhm
Beispiel
: $y_\mathrm{max}$ = 180,500 bei Kanal 107; $x_\mathrm{l}$ = 105,284,
  $x_\mathrm{r}$ = 108,621, FWHM = 3,337 Kanäle.

## Energien

$$
E_\mathrm{lo} = E(lo),\quad E_\mathrm{hi} = E(hi),\quad
\bar E = E(\bar c),\quad
\mathrm{FWHM}_E = E(x_\mathrm{r}) - E(x_\mathrm{l})
$$ (ro-kev)

Erklärung
: $E(x) = k_0 + k_1 x + k_2 x^2$ mit der Kalibrierung, mit der das Spektrum
  geplottet wird (Override und Übertrag eingeschlossen, Kapitel
  {doc}`energiekalibrierung`). Die FWHM wird an den beiden Halbwertsstellen
  umgerechnet – unter quadratischer Kalibrierung genau, anders als
  $k_1 \cdot \mathrm{FWHM}$. Ohne Kalibrierung bleiben alle keV-Felder leer.

Umsetzung
: `plotspe/core/roi_stats.py:analyze_roi` mit
  `plotspe/core/roi_stats.py:channel_to_kev`; die Kalibrierung sucht
  `plotspe/gui_modern/driver.py:roi_analysis` zusammen.

% beispiel: ro-kev
Beispiel
: Kalibrierung $(1{,}2;\ 0{,}5;\ 2\cdot 10^{-6})$: die ROI reicht von
  51,220 keV bis 58,226 keV, der Schwerpunkt liegt bei 54,700 keV, die FWHM ist
  1,670 keV.

:::{note}
$E_\mathrm{lo}$ und $E_\mathrm{hi}$ sind die Energien der **Mitten** der
Randkanäle. Der Plot zeichnet eine ROI dagegen von Rand zu Rand,
$E(lo - \tfrac12)$ bis $E(hi + \tfrac12)$
(`plotspe/core/roi_stats.py:roi_span_x`). Beide Angaben sind richtig, meinen
aber Verschiedenes; die Tabellen nennen die Mitten.
:::

## Netto durch Effizienz

$$
\frac{N}{\varepsilon},\qquad \frac{\sigma_N}{\varepsilon}
$$ (ro-neteff)

Erklärung
: Die einzigen effizienzkorrigierten Spalten der ROI-Analyse. $\varepsilon$ ist
  die Effizienz des Spektrums (Kapitel {doc}`effizienz`): im Skalarmodus der
  Divisor der Zeile, im Kurvenmodus die Kurve **beim Schwerpunkt**
  $\varepsilon(\bar E)$, mit der Plot-Kalibrierung umgerechnet. Liegt
  $\bar E$ außerhalb der Kurve, gilt das neutrale $\varepsilon = 1$ (wie im
  Plot). $\varepsilon$ gilt als exakt – seine Unsicherheit geht nicht ein
  (Konvention Punkt 9).

Umsetzung
: `plotspe/gui_modern/driver.py:roi_analysis` (Felder `net_eff`,
  `net_eff_sigma`), `plotspe/gui_modern/driver.py:_roi_efficiency`.

% beispiel: ro-neteff
Beispiel
: Skalar 0,5: Net/ε = 1273,0 ± 65,58. Kurve aus dem Kapitel {doc}`effizienz`
  und eine Kalibrierung, die den Schwerpunkt auf 653,48 keV legt:
  $\varepsilon$ = 0,014950, Net/ε = 42576 ± 2193. Mit der Beispielkalibrierung
  liegt der Schwerpunkt bei 54,70 keV, unter dem Kurvenbereich: dort wird durch
  1 geteilt.

## Roh und mit Peaksuche in der ROI

Die ROI-Analyse oben ist die **Rohauswertung**: sie kennt keine Peaks, nur
Kanäle. Die Batch-Auswertung im ROI-Modus (Kapitel {doc}`batch_exporte`)
setzt die **Peaksuche** dazu: je ROI eine Zeile mit der Rohauswertung, darunter
je gefundenem Peak eine Unterzeile mit dem Gauß-Fit (Kapitel {doc}`peaks`).
Gesucht wird über das ganze Spektrum – eine Suche nur in der ROI wäre an deren
Rändern blind –, behalten werden die Treffer innerhalb der ROI. Peaks, deren
Fitfenster sich überlappen, werden gemeinsam gefittet, jedes Fitfenster bleibt
in der ROI.

Die beiden Flächen messen Verschiedenes: das Roh-Netto ist alles über der
Randgeraden (auch ein zweiter, kleiner Peak, auch Ausläufer), die Fitfläche nur
der Gauß über einem linearen Untergrund im Fitfenster.

% beispiel: ro-roh-und-peaks
Beispiel
: Ein Spektrum mit einem Peak und der ROI `1305 1335` (Daten aus dem Kapitel
  {doc}`peaks`, Kalibrierung $(-2;\ 0{,}5;\ 2\cdot 10^{-6})$, 600 s). Rohzeile:
  $N$ = 703 ± 65,7, Hinweis `1 peak found in the ROI`. Unterzeile: Fitfläche
  686,8 ± 34,7, Schwerpunkt Kanal 1320,30 = 661,63 keV. Die Fitfläche ist
  genauer, weil der Untergrund aus dem ganzen Fitfenster bestimmt wird statt
  aus 2 × 3 Randkanälen.
