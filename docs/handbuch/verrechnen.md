# Spektren addieren und subtrahieren

Im Menü *Spectra* stehen vier Operationen über alle aktivierten Spektren der
Liste, in Listenreihenfolge:

| Menü | Rechnung | Automatik |
|---|---|---|
| Add up | kanalweise Summe | Auto add |
| Subtract | erstes minus alle weiteren, auf die kürzeste Livetime normiert | Auto subtract (>= 0) / (neg. allowed) |
| Add up (energy-aligned) | wie Add up, die weiteren Spektren vorher aufs Energiegitter des ersten umgerechnet | Auto add (energy-aligned) |
| Subtract (energy-aligned) | wie Subtract, ebenso umgerechnet | Auto subtract (energy-aligned, >= 0) / (…, neg. allowed) |

Für alle vier gilt: das **erste** Spektrum ist der Bezug – Kopf, Datum,
Kalibrierung und Kanalzahl des Ergebnisses stammen von ihm. Jedes Spektrum geht
durch **seine** Effizienz geteilt ein (Kapitel {doc}`effizienz`); ist jede
Effizienz 1, ist das Ergebnis genau das unkorrigierte. Ergebnisse werden auf
ganze Counts gerundet (half to even) und als neue `.spe` geschrieben
(`<outputname>.spe`, nie überschreibend).

## Addieren, kanalweise

$$
N_c = \sum_{s=1}^{S} \frac{n_{s,c}}{\varepsilon_{s,c}},\qquad
t_\mathrm{l} = \sum_s t_{\mathrm{l},s},\qquad
t_\mathrm{r} = \sum_s t_{\mathrm{r},s}
$$ (vr-add)

Erklärung
: Kanal für Kanal; alle Spektren müssen so viele Kanäle haben wie das erste
  (sonst eine Meldung, die auf die energie-ausgerichtete Variante verweist).
  Die Zeiten werden einfach summiert (eine geteilte Messung ergibt die
  Gesamtzeit; Konvention Punkt 8). Ohne Effizienzkorrektur bleibt die Summe
  ganzzahlig, mit Korrektur wird das Ergebnis gerundet und der Titel nennt
  „efficiency-corrected“. Die ROIs aller Spektren werden vereinigt.
  Unterscheiden sich die Kalibrierungen, kommt eine Warnung ({eq}`vr-warnung`),
  gerechnet wird trotzdem kanalweise.

Umsetzung
: `plotspe/core/spectrum_math.py:combine_spectra`, aufgerufen von
  `plotspe/gui_modern/driver.py:add_spectra` (holt die Divisoren über
  `plotspe/gui_modern/driver.py:efficiency_divisors`).

% beispiel: vr-add
Beispiel
: Spektrum A (100; 37; 0; 5) mit 600 s Livetime und 620 s Realtime,
  Spektrum B (37; 13; 4; 6) mit 1200 s und 1250 s, beide Effizienz 1:
  Summe (137; 50; 4; 11), Livetime 1800 s, Realtime 1870 s.

% beispiel: vr-add-eff
Beispiel
: Dieselben Spektren mit den Effizienzen 0,5 (A) und 0,25 (B): (348; 126; 16; 34).

## Subtrahieren, kanalweise

$$
r_s = \frac{t_\mathrm{l,min}}{t_{\mathrm{l},s}},\qquad
N_c = \operatorname{rd}\Bigl(r_1\frac{n_{1,c}}{\varepsilon_{1,c}} - \sum_{s=2}^{S} r_s\frac{n_{s,c}}{\varepsilon_{s,c}}\Bigr)
$$ (vr-sub)

Erklärung
: Jedes Spektrum wird erst durch seine Effizienz geteilt, dann auf die
  **kürzeste Livetime** $t_\mathrm{l,min}$ normiert ($r_s \le 1$), dann vom
  ersten abgezogen; $\operatorname{rd}$ ist das Runden half to even – **einmal,
  am Ende**, wie beim Add (bis A037 wurde nach jedem Abzug gerundet; ab drei
  Spektren lag das Ergebnis dann um einen Count daneben, Beispiel unten). Das
  Ergebnis bekommt Livetime **und Realtime des Spektrums mit der kürzesten
  Livetime** und nur die ROIs des ersten Spektrums (die Probe; die ROIs des
  abgezogenen Untergrunds markieren im Ergebnis nichts).

Umsetzung
: `plotspe/core/spectrum_math.py:subtract_spectra_core`, aufgerufen von
  `plotspe/gui_modern/driver.py:subtract_spectra`.

% beispiel: vr-sub
Beispiel
: Probe A (501; 250; 40; 3) mit 1200 s Livetime, 1230 s Realtime;
  Untergrund B (130; 100; 30; 10) mit 600 s und 615 s. Dann
  $r_A = 0{,}5$, $r_B = 1$ und $N$ = (120; 25; -10; -8), Livetime 600 s,
  Realtime 615 s. Im ersten Kanal ist $250{,}5 - 130 = 120{,}5$, gerundet
  120; im letzten $1{,}5 - 10 = -8{,}5$, gerundet -8 (half to even).

% beispiel: vr-sub-rundung
Beispiel
: Drei einkanalige Spektren: A mit 3 Counts in 1200 s, B mit 0 Counts in
  600 s, C mit 1 Count in 1200 s. Das Programm rechnet
  $0{,}5 \cdot 3 - 0 - 0{,}5 \cdot 1 = 1$ und schreibt 1. Nach jedem Abzug
  gerundet ($1{,}5 \to 2$, dann $1{,}5 \to 2$) wären es 2 gewesen.

## Negative Ergebnisse

$$
N^{+}_c = \max(N_c,\ 0)
$$ (vr-negativ)

Erklärung
: Liefert ein Subtract negative Kanäle, **fragt das Programm**, ob sie bleiben
  oder 0 werden (Konvention Punkt 8: der Benutzer entscheidet). Die
  Automatik-Modi legen es fest: „(>= 0)“ setzt auf 0, „(neg. allowed)“ lässt
  sie stehen. Add kennt keine negativen Ergebnisse.

Umsetzung
: `plotSPE.py:check_and_handle_negatives` (aufgerufen aus dem Fenster und aus
  `plotspe/automation.py:_run_subtract`).

% beispiel: vr-negativ
Beispiel
: Das Ergebnis von oben (120; 25; -10; -8) wird mit „Nein“ bzw. „(>= 0)“ zu
  (120; 25; 0; 0).

## Energie-ausgerichtet addieren und subtrahieren

Spektren mit verschiedener Verstärkung oder verschobenem Nullpunkt passen
kanalweise nicht zusammen. Die energie-ausgerichteten Varianten rechnen jedes
weitere Spektrum $s \ge 2$ (schon durch seine Effizienz geteilt) flächentreu
auf das Kanalgitter des ersten um ({eq}`rb-energie`), $R_s(c)$, und rechnen
dann wie oben:

$$
\begin{aligned}
N_c^{\mathrm{Add}} &= \operatorname{rd}\Bigl(\frac{n_{1,c}}{\varepsilon_{1,c}} + \sum_{s \ge 2} R_s(c)\Bigr)\\
N_c^{\mathrm{Sub}} &= \operatorname{rd}\Bigl(r_1\frac{n_{1,c}}{\varepsilon_{1,c}} - \sum_{s \ge 2} r_s R_s(c)\Bigr)
\end{aligned}
$$ (vr-ausgerichtet)

Erklärung
: Das erste Spektrum bleibt, wie es ist; Kanalzahlen dürfen sich
  unterscheiden. Counts eines weiteren Spektrums außerhalb des Energiebereichs
  des ersten entfallen. Zeiten, Normierung, ROIs des Subtract und die Frage
  nach negativen Werten wie bei den kanalweisen Varianten. Die Kalibrierungen
  sind die, mit denen der Plot die Spektren zeichnet – Override eingeschlossen
  (Kapitel {doc}`energiekalibrierung`).

Umsetzung
: `plotspe/core/spectrum_math.py:combine_spectra_aligned`,
  `plotspe/core/spectrum_math.py:subtract_spectra_aligned`, beide über
  `plotspe/core/rebin.py:resample_by_energy`; die Kalibrierungen holt
  `plotspe/gui_modern/driver.py:calibrations_for`.

% beispiel: vr-add-ausgerichtet
Beispiel
: A (10; 20; 30; 40) mit $E = c$ keV, B (4; 8; 12; 16) mit $E = 0{,}5 + c$
  keV. Auf das Gitter von A umgerechnet ist B (2; 6; 10; 14); die Summe ist
  (12; 26; 40; 54).

% beispiel: vr-sub-ausgerichtet
Beispiel
: A (100; 100; 100; 100) mit 1000 s Livetime minus B wie oben mit 500 s:
  $r_A = 0{,}5$, $r_B = 1$, Ergebnis (48; 44; 40; 36), Livetime 500 s.

### ROIs der weiteren Spektren

Beim energie-ausgerichteten **Add** werden die ROIs der weiteren Spektren über
die Energie auf das Gitter des ersten gelegt, bevor sie vereinigt werden. Eine
ROI `lo hi` eines Spektrums $s$ spannt die Energien $E_s(\mathrm{lo})$ bis
$E_s(\mathrm{hi})$ (Kanalmitten); auf dem Gitter des ersten wird **nach außen**
gerundet:

$$
\mathrm{lo}' = \max\{k : E_1(k) \le E_s(\mathrm{lo})\},\qquad
\mathrm{hi}' = \min\{k : E_1(k) \ge E_s(\mathrm{hi})\}
$$ (vr-roi)

Erklärung
: So verliert die ROI nichts von ihrem Energiebereich. Das Ergebnis wird auf
  $0 \dots N-1$ beschnitten; eine ROI ganz außerhalb des ersten Spektrums
  entfällt mit einem Hinweis.

Umsetzung
: `plotspe/core/spectrum_math.py:map_rois_to_grid`.

% beispiel: vr-roi
Beispiel
: ROI `6 10` eines Spektrums mit $E = 0{,}3 + c$ (also 6,3 bis 10,3 keV) auf
  dem Gitter $E = c$: `6 11`. Mit gleicher Kalibrierung bleibt sie `6 10`.

## Warnung bei verschiedenen Kalibrierungen

Kanalweise zu verrechnen ist nur sinnvoll, wenn gleiche Kanäle gleiche
Energien bedeuten. Das Programm warnt, wenn irgendein Kanal des ersten
Spektrums bei einem weiteren um mehr als einen halben Kanal verschoben liegt:

$$
\exists\, c \in \{0, \dots, N-1\}:\quad
\bigl|E_s(c) - E_1(c)\bigr| > \max\Bigl(\tfrac12\bigl|E_1(c+1) - E_1(c)\bigr|,\ 10^{-9}\bigl(|E_1(c)| + 1\bigr)\Bigr)
$$ (vr-warnung)

Erklärung
: Kleinere Unterschiede (eine Nachkalibrierung in den letzten Stellen)
  verschieben nichts um einen Kanal und bleiben still. Verglichen werden die
  Kalibrierungen des Plots (Override eingeschlossen). Die Warnung nennt die
  Dateien, ihre Koeffizienten und die energie-ausgerichtete Variante; das
  Ergebnis bleibt das kanalweise.

Umsetzung
: `plotspe/core/spectrum_math.py:calibrations_differ`,
  `plotspe/core/spectrum_math.py:calibration_warning`.

% beispiel: vr-warnung
Beispiel
: 8192 Kanäle, erstes Spektrum $E = 0{,}5\,c$. Ein zweites mit
  $E = 0{,}5001\,c$ weicht am Ende um 0,8191 keV ab, mehr als ein halber Kanal
  (0,25 keV): Warnung. Eines mit $E = 0{,}1 + 0{,}5\,c$ liegt überall 0,1 keV
  daneben: keine Warnung; mit $E = 0{,}3 + 0{,}5\,c$: Warnung.

## Unsicherheiten

Das Programm schreibt nur die Counts $N_c$; eine Unsicherheit trägt die
`.spe` nicht. Wer das Ergebnis später auswertet, sollte wissen, dass es
**keine Poisson-Zahl** mehr ist. Unter den Annahmen Poisson-verteilter
Eingangs-Counts, exakter Effizienzen und Zeiten und ohne die Rundung gilt für
die Varianz eines Kanals (Add: alle $r_s = 1$ und Plus statt Minus, was die
Varianz nicht ändert):

$$
\operatorname{Var}(N_c) = \sum_s r_s^2\, \frac{n_{s,c}}{\varepsilon_{s,c}^2}
$$ (vr-varianz)

Erklärung
: Diese Formel rechnet das Programm **nicht** aus. Die ROI-Auswertung behandelt
  jedes Spektrum, auch ein subtrahiertes, als Poisson-Spektrum
  ($\operatorname{Var} = N$) und unterschätzt dann die Unsicherheit. Beim
  energie-ausgerichteten Verrechnen kommt hinzu, dass ein umverteilter Count
  anteilig in zwei Kanälen landet: benachbarte Kanäle sind dann korreliert.
  Die Unsicherheit der Effizienz wird ebenfalls nicht fortgepflanzt
  (Konvention Punkt 9).

Umsetzung
: keine eigene Funktion; die Größen $r_s$, $n_{s,c}$, $\varepsilon_{s,c}$ sind
  die aus `plotspe/core/spectrum_math.py:subtract_spectra_core`, die
  Poisson-Annahme der Auswertung steht in
  `plotspe/core/roi_stats.py:analyze_roi`.

% beispiel: vr-varianz
Beispiel
: Erster Kanal des Subtract-Beispiels oben: $N$ = 120, aber
  $\operatorname{Var} = 0{,}5^2 \cdot 501 + 1^2 \cdot 130$ = 255,25, also
  $\sigma$ = 15,98. Als Poisson-Zahl gelesen ergäbe sich $\sqrt{120}$ = 10,95.
