# Livetime und Zählraten

Eine **Zählrate** ist eine Zahl von Counts geteilt durch die **Livetime**
$t_\mathrm{l}$ – die Zeit, in der der Analysator Impulse annehmen konnte
(Kapitel {doc}`ueberblick`, Abschnitt „Livetime, Realtime und Totzeit“). Durch
die Livetime zu teilen gleicht die Totzeit aus: zwei Messungen derselben Quelle
mit verschiedener Totzeit geben dieselbe Rate. Die Realtime braucht nur die
Zerfallskorrektur (Kapitel {doc}`zerfall`).

Wo plotSPE Zählraten zeigt oder schreibt:

| Stelle | Größe | Unsicherheit |
|---|---|---|
| ROI-Analyse (Panel), Spalte *Net rate* | Netto / $t_\mathrm{l}$ | – (σ nur für die Fläche) |
| Peak-Fit-Dialog, *Net rate* | Fitfläche / $t_\mathrm{l}$ | – |
| Batch-Auswertung, Spalten *… rate* | Brutto, Netto, Fitfläche / $t_\mathrm{l}$ | ja, Gl. {eq}`zr-rate`, {eq}`zr-brutto` |
| CSV-Export mit *divide by livetime* | Counts / ($\varepsilon\,t_\mathrm{l}$) je Kanal | – |
| ROI-Rohsumme mit *divide by livetime* | ROI-Summe / $t_\mathrm{l}$ | – |
| Excel-Mappe, *Rate*, *Net rate* | Counts bzw. Netto / `LiveTime` (Formeln) | – |
| Zerfallskorrektur | Rate zu Beginn, Ende, Zielzeit | ja (Kapitel {doc}`zerfall`) |

Die Livetime gilt überall als **exakt** (Maestro schreibt ganze Sekunden).
Fehlt sie oder ist sie nicht positiv, gibt es **keine** Rate (leeres Feld,
leere Zelle) statt einer Division durch 0.

## Zählrate und ihre Unsicherheit

$$
R = \frac{X}{t_\mathrm{l}},\qquad \sigma_R = \frac{\sigma_X}{t_\mathrm{l}}
$$ (zr-rate)

Erklärung
: $X$ ist eine Fläche in Counts – die Nettofläche $N$ einer ROI (Kapitel
  {doc}`roi`) oder die Fläche eines Gauß-Fits (Kapitel {doc}`peaks`) – mit
  ihrer Unsicherheit $\sigma_X$. Weil $t_\mathrm{l}$ exakt ist, überträgt sich
  die relative Unsicherheit unverändert. Gerechnet wird mit den **rohen**
  Counts: eine Effizienzkorrektur steckt in keiner dieser Raten (Net/ε ist eine
  eigene Spalte, Kapitel {doc}`roi`).

Umsetzung
: ROI-Analyse: `plotspe/core/roi_stats.py:analyze_roi` (Feld `net_rate`);
  Batch-Auswertung: `plotspe/core/batch_eval.py:_set_roi_values` (Netto) und
  `plotspe/core/batch_eval.py:_set_fit_values` (Fitfläche); die Livetime prüft
  `plotspe/core/batch_eval.py:_live`. Der Peak-Fit-Dialog teilt in
  `plotspe/gui_modern/peaks_ui.py:PeakFitDialog`.

% beispiel: zr-rate
Beispiel
: Die ROI aus dem Kapitel {doc}`roi` hat $N$ = 636,5 ± 32,79 Counts in
  600 s Livetime: $R$ = 1,0608 ± 0,0547 1/s.

## Bruttorate

$$
R_G = \frac{G}{t_\mathrm{l}},\qquad
\sigma_{R_G} = \frac{\sqrt{\max(G, 0)}}{t_\mathrm{l}}
$$ (zr-brutto)

Erklärung
: $G$ ist die Bruttosumme der ROI (Poisson: $\mathrm{var}(G) = G$). Das
  $\max$ fängt Spektren mit negativen Counts ab (ein Subtract-Ergebnis „mit
  negativen Werten“), für die das Poisson-Modell ohnehin nicht gilt. Nur die
  Batch-Auswertung gibt die Bruttorate aus.

Umsetzung
: `plotspe/core/batch_eval.py:_set_roi_values`.

% beispiel: zr-brutto
Beispiel
: Dieselbe ROI: $G$ = 929 Counts in 600 s, $R_G$ = 1,5483 ± 0,0508 1/s.

## Zählraten im CSV-Export

$$
n'_c = \frac{n_c}{\varepsilon_c},\qquad
r_c = \frac{n_c}{\varepsilon_c\, t_\mathrm{l}}
$$ (zr-csv)

Erklärung
: Der CSV-Export (*Output › Export data › csv (channel, energy, counts)…*) schreibt je Kanal
  $c$ eine Zeile `Kanal Energie Counts n'_c` und – mit dem Schalter *divide by
  livetime* – zusätzlich $r_c$. $\varepsilon_c$ ist der Divisor des Spektrums
  (Skalar, oder im Kurvenmodus je Kanal; ein unbrauchbarer Divisor gilt als 1,
  Kapitel {doc}`effizienz`). Gerundet wird mit Pythons `round`: die Energie
  auf 3, $n'_c$ und $r_c$ auf 4 Nachkommastellen; die Counts stehen so da, wie
  sie in der Datei stehen. Die Kopfzeile nennt Livetime, Effizienz
  (`curve` im Kurvenmodus) und Kalibrierung.

Umsetzung
: `plotspe/core/export.py:csv_export_files`, Divisor je Kanal
  `plotspe/core/export.py:_channel_divisor`; aufgerufen über
  `plotspe/gui_modern/driver.py:csv_export`.

% beispiel: zr-csv
Beispiel
: Kanal 2 mit 1234 Counts, $\varepsilon$ = 0,25, 600 s Livetime,
  Kalibrierung $(1{,}2;\ 0{,}5;\ 2\cdot 10^{-6})$: die Zeile lautet
  `2 2.2 1234 4936.0 8.2267`.

## ROI-Rohsumme

$$
S_j = \frac{1}{t}\sum_{c=lo_j}^{hi_j} n_c,\qquad
S'_j = \frac{1}{t}\sum_{c=lo_j}^{hi_j} \frac{n_c}{\varepsilon_c},\qquad
t = \begin{cases} t_\mathrm{l} & \text{mit } \textit{divide by livetime}\\ 1 & \text{sonst}\end{cases}
$$ (zr-roisumme)

Erklärung
: Der ROI-Bericht (*Output › Export data › ROI report (raw counts)…*,
  Automatik *Auto ROI count*) summiert je Datei die Counts jeder ROI $j$ des
  `$ROI`-Blocks (zusammengefasst wie im Plot), **ohne** Untergrundabzug. Im
  Skalarmodus ist $S'_j = S_j/\varepsilon$, im Kurvenmodus die Summe der
  kanalweise korrigierten Counts. Jeder Wert wird auf 3 Nachkommastellen
  gerundet; `all=` ist die Summe der gerundeten Werte einer Datei, wieder
  gerundet. Die Summe über alle Dateien ist mit *divide by livetime* die Summe
  der Raten (seit A020), sonst die Summe der Roh-Counts.

Umsetzung
: `plotspe/core/export.py:build_roi_report` (Rundung, Summen),
  `plotspe/core/roi.py:sum_values_by_ranges` (Rohsumme je ROI),
  `plotspe/core/export.py:_corrected_range_sums` (Kurvenmodus); aufgerufen
  über `plotspe/gui_modern/driver.py:roi_raw`, geschrieben von
  `plotspe/core/export.py:write_roi_report`.

% beispiel: zr-roisumme
Beispiel
: Eine Datei `a` mit den ROIs `1 3` und `5 6`, (470; 81) Counts, 600 s
  Livetime, Effizienz 0,5, *divide by livetime* an. Rohzeile:
  `a: (1 3)= 0.783; (5 6)= 0.135;; all= 0.918`, korrigiert:
  `a: (1 3)= 1.567; (5 6)= 0.27;; all= 1.837` (das doppelte Semikolon steht
  so in der Datei).

:::{note}
`plotspe/core/roi.py:sum_values_by_ranges` schneidet die Summe mit `int()` ab.
Bei den ganzzahligen Counts einer Messdatei ist das ohne Wirkung; ein Spektrum
mit Nachkommastellen in den Counts (von Hand erzeugt) verlöre dort bis zu
1 Count je ROI.
:::

## Was nicht in einer Zählrate steckt

- **Keine Unsicherheit** im CSV-Export, in der ROI-Rohsumme und in den
  Excel-Spalten *Rate* – dort stehen nur Werte.
- **Kein Zerfall:** eine Rate ist der Mittelwert über die Messung. Die Rate zu
  einem bestimmten Zeitpunkt (Beginn, Ende, Zielzeit) liefert erst die
  Zerfallskorrektur (Kapitel {doc}`zerfall`).
- **Ergebnis-Spektren:** Die Rate eines addierten oder subtrahierten Spektrums
  rechnet mit dessen Livetime (Summe bzw. kürzeste Livetime, Kapitel
  {doc}`verrechnen`); ihre Unsicherheit behandelt das Programm, als wären die
  Counts Poisson-verteilt – für eine Differenz zu klein (siehe dort).
