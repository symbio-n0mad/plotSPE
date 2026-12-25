# Batch-Auswertung und Exporte

Dieses Kapitel beschreibt, was plotSPE **über viele Spektren** auswertet und was
es in **Dateien** schreibt: die Batch-Auswertung (Fenster *Analysis › Batch
evaluation…*, Automatik *Auto peak evaluation* / *Auto ROI evaluation*), den
Excel-Export mit Formeln, den HDTV-Export. Der CSV-Export und die ROI-Rohsumme
stehen im Kapitel {doc}`zaehlraten`, Add/Subtract und Rebin in
{doc}`verrechnen` und {doc}`rebinning`.

## Batch-Auswertung: zwei Modi

| Modus | Was ausgewertet wird | Zeilen |
|---|---|---|
| `peaks` | Zielenergien (keV) mit Toleranz: je Spektrum und Zielenergie der nächstgelegene gefundene Peak | eine Zeile je Zielenergie: Gauß-Fit **und** Rohstatistik eines Fensters um den Peak |
| `rois` | die ROIs der Datei (`$ROI`, zusammengefasst wie im Plot) | je ROI eine Zeile Rohstatistik, darunter je gefundenem Peak eine Unterzeile mit dem Fit (Kapitel {doc}`roi`) |

Rohstatistik heißt: `analyze_roi` unverändert (Kapitel {doc}`roi`), Raten
durch die Livetime (Kapitel {doc}`zaehlraten`). Der Fit ist
`fit_gaussians` mit linearem Untergrund (Kapitel {doc}`peaks`); Nachbarn im
Fitfenster werden mitgefittet. Kalibriert wird jedes Spektrum mit seinem
Override, sonst seiner **eigenen** Kalibrierung (`$MCA_CAL`, sonst `$ENER_FIT`;
Regel im Kapitel {doc}`energiekalibrierung`) – anders als im Plot gibt es keinen
Übertrag von einer Datei zur nächsten. Ein
`.chn` ohne Kalibrierung wird im Peak-Modus übersprungen.

Die Einstellungen (Fenster und Schlüssel `batch_eval`, Kapitel
{doc}`automatik`): erwartete FWHM 2 keV, Toleranz 3 keV (eine für alle oder je
Zielenergie), Signifikanzschwelle 3, Auswertebreite ±1,5 FWHM, mindestens 3
Kanäle je Seite, 3 Randkanäle.

Umsetzung
: `plotspe/core/batch_eval.py:EvalSettings`,
  `plotspe/core/batch_eval.py:evaluate_spectrum`,
  `plotspe/core/batch_eval.py:_peak_rows`, `plotspe/core/batch_eval.py:_roi_rows`,
  Kalibrierung `plotspe/core/energy_cal.py:resolve` und
  `plotspe/core/batch_eval.py:usable_calibration`.

## Peak-Modus: Suchfenster

$$
\mathrm{FWHM}_c = \frac{\mathrm{FWHM}_E}{k_1 + 2k_2\,c(E)},\qquad
c(E - \mathrm{tol}) \le p \le c(E + \mathrm{tol})
$$ (ba-suchfenster)

Erklärung
: Die erwartete FWHM in keV wird mit der Steigung der Kalibrierung bei der
  Zielenergie in Kanäle umgerechnet ($c(E)$: Umkehrung der Kalibrierung, Kapitel
  {doc}`energiekalibrierung`); sie bestimmt den Abstand der Peaksuche. Kandidaten
  sind die Suchtreffer $p$ (ganze Kanäle) im Toleranzfenster. Unter mehreren
  gewinnt der, dessen Energie (aus dem Fit, ohne Fit der Suchtreffer) der
  Zielenergie am nächsten liegt; bei Gleichstand auf 6 Nachkommastellen (keV)
  das größere Netto. Zwei Zielenergien, die denselben Peak treffen, bekommen
  beide einen Hinweis.

Umsetzung
: `plotspe/core/batch_eval.py:_fwhm_channels`,
  `plotspe/core/batch_eval.py:_peak_rows`, `plotspe/core/units.py:energy_to_channel`.

% beispiel: ba-suchfenster
Beispiel
: Das Spektrum aus dem Kapitel {doc}`peaks` (Kalibrierung
  $(-2;\ 0{,}5;\ 2\cdot 10^{-6})$), Zielenergie 661,66 keV mit den Vorgaben
  2 keV und 3 keV: $\mathrm{FWHM}_c$ = 3,958 Kanäle, Suchfenster
  1314,41 … 1326,28, ein Treffer: Kanal 1320.

## Peak-Modus: Fit- und Auswertefenster

$$
\begin{gathered}
h = \max\bigl(3\,\mathrm{FWHM}_c,\ m + n\bigr),\quad
[\lfloor p - h\rfloor,\ \lceil p + h\rceil];\\
s = \max(b\cdot\mathrm{FWHM},\ m),\quad
lo = \lfloor \mu - s \rfloor - n,\quad hi = \lceil \mu + s \rceil + n
\end{gathered}
$$ (ba-fenster)

Erklärung
: Links das **Fitfenster** um den Suchtreffer $p$ ($m$ = Mindestkanäle je Seite,
  $n$ = Randkanäle); liegen weitere Suchtreffer darin, werden sie mitgefittet und
  das Fenster bis 2 FWHM über sie hinaus erweitert. Rechts das
  **Auswertefenster** der Rohstatistik um den gefitteten Schwerpunkt $\mu$ mit
  der gefitteten FWHM ($b$ = Auswertebreite, Vorgabe 1,5): erst der
  Peakbereich, dann **außen** die $n$ Randkanäle – sie liegen bei Maestro
  innerhalb der ROI und sollen den Peak selbst nicht als Untergrund nehmen.
  Scheitert der Fit, gelten der Suchtreffer und die erwartete FWHM. Als
  gescheitert gilt ein Fit, der die 100 Iterationen ausschöpft, nicht endliche
  Werte, einen Schwerpunkt außerhalb des Fensters, eine Fläche $\le 0$ oder eine
  FWHM außerhalb des 0,2- bis 5-Fachen der erwarteten hat oder dessen
  Schwerpunkt weiter als $\max(\mathrm{FWHM}_c, 2)$ vom Suchtreffer wegläuft
  (Status `fit failed`). Liegt ein anderer Peak im oder nahe am Fenster, sagt
  ein Hinweis, dass das Netto verzerrt ist.

Umsetzung
: `plotspe/core/batch_eval.py:_evaluate_candidate`,
  `plotspe/core/batch_eval.py:_fit_problem`,
  `plotspe/core/batch_eval.py:FIT_HALF_WIDTH_FWHM`,
  `plotspe/core/batch_eval.py:FIT_FWHM_RANGE`.

% beispiel: ba-fenster
Beispiel
: Fitfenster 1308 … 1332, Ergebnis $\mu$ = 1320,295 und FWHM = 4,111 Kanäle;
  $s$ = 6,167, Auswertefenster `1311 1330`. Die Zeile enthält Netto
  677,3 ± 44,7 und Fitfläche 686,8 ± 34,7, Abweichung von der Zielenergie
  -0,026 keV.

## ROI-Modus

Je ROI der Datei die Rohstatistik, dann die Suchtreffer **innerhalb** der ROI
(gesucht über das ganze Spektrum, mit $\mathrm{FWHM}_c$ bei der Energie der
ROI-Mitte, ohne Kalibrierung 4 Kanäle). Treffer, deren Fitfenster
(±3 FWHM) sich überlappen, werden zusammen gefittet; jedes Fitfenster bleibt in
der ROI. Eine Unterzeile, deren Fitfläche unter 3 σ liegt, bekommt den Hinweis
„not significant“ – ein Suchtreffer bei Schwelle 3 kann Rauschen sein. Ein
Beispiel steht im Kapitel {doc}`roi` (Abschnitt „Roh und mit Peaksuche in der
ROI“).

Umsetzung
: `plotspe/core/batch_eval.py:_roi_rows`, `plotspe/core/batch_eval.py:_fit_groups`,
  `plotspe/core/batch_eval.py:SIGNIFICANCE_SIGMA`.

## Status und Hinweise

Nichts bricht eine Batch-Auswertung ab: jedes Problem wird eine Zeile mit
Status und Hinweis.

| Status | Bedeutung |
|---|---|
| `ok` | ausgewertet |
| `fit failed` | Fenster ausgewertet, Fit unbrauchbar (Grund im Hinweis) |
| `not found` | kein signifikanter Peak im Toleranzfenster (oder außerhalb des Spektrums) |
| `no calibration` | Peak-Modus ohne brauchbare Kalibrierung (keine, oder nicht steigend über das Spektrum) |
| `uncalibrated - skipped` | `.chn` ohne Energiekalibrierung im Peak-Modus |
| `no ROIs` | ROI-Modus, die Datei hat keine ROIs |
| `empty ROI` | die ROI liegt ganz außerhalb des Spektrums |
| `unreadable` | die Datei ist kein lesbares Spektrum |
| `error` | unerwarteter Fehler bei diesem Spektrum |

Umsetzung
: `plotspe/core/batch_eval.py:evaluate_files`, `plotspe/core/batch_eval.py:tally`.

## Ausgabe: Text oder Excel

Eine Datei für den ganzen Lauf, `batch_eval_<JJJJMMTT-HHMM>.txt` oder `.xlsx`,
im Ordner des ersten Spektrums; nie über eine vorhandene Datei (`_2`, `_3` …).
Beide Formate haben dieselben 32 Spalten (Datei, Modus, Ziel, Toleranz, ROI- und
Peaknummer, Grenzen in Kanälen und keV, Schwerpunkt, Abweichung, FWHM, Brutto,
Untergrund, Netto, σ, Fitfläche, σ, sechs Raten mit σ, Live-/Realtime, Beginn,
Status, Hinweis) und einen Kopf mit Programmversion, Zeit, Einstellungen und
den Definitionen in je einer Zeile.

- **Text:** tabulatorgetrennt, UTF-8, Kopfzeilen mit `#`. Gerundet wird nur
  für die Anzeige: Counts auf ganze Zahlen (`round`, half to even), Kanäle auf
  2 und Energien auf 3 Nachkommastellen, Raten auf 4 signifikante Stellen,
  Zeiten bis 10 Stellen; Dezimalpunkt.
- **Excel:** Blatt *Results* mit **voller Genauigkeit** (Zahlenformate runden
  nur die Anzeige, Kopfzeile fixiert, Autofilter) und Blatt *Parameters*. Hier
  sind alle Zellen Werte, keine Formeln.

Umsetzung
: `plotspe/core/batch_eval.py:COLUMNS`, `plotspe/core/batch_eval.py:format_value`,
  `plotspe/core/batch_eval.py:eval_text`, `plotspe/core/batch_eval.py:build_eval_workbook`,
  `plotspe/core/batch_eval.py:DEFINITIONS`, `plotspe/core/batch_eval.py:unique_output_path`,
  `plotspe/core/batch_eval.py:run_batch`.

% beispiel: ba-text
Beispiel
: 32 Spalten. Die Zeile aus dem Beispiel oben steht in der Textdatei als Schwerpunkt
  `661.634`, Netto `677`, σ `45`, Netto-Rate `1.129`, σ der Fitrate
  `0.05784`, FWHM `4.11` (Kanäle).

## Excel-Export eines Spektrums: welche Zellen Formeln sind

*Output › Export data › xlsx workbook* (Automatik *Auto to xlsx*) schreibt je
Spektrum eine Mappe, die **selbst rechnet**: außer den Rohdaten und den
Eingaben ist jede abgeleitete Zahl eine Excel-Formel über Zellen und Namen
derselben Mappe. Wer in Excel die Kalibrierung, die Effizienz, die Livetime
oder die ROI-Grenzen ändert, bekommt alle abhängigen Werte neu. Die Formeln
sind die des Programms (ROI-Statistik wie {eq}`ro-netto`, {eq}`ro-sigma`;
Effizienz wie {eq}`ef-vektor`; Zerfall wie im Kapitel {doc}`zerfall`).

| Blatt | Werte (Rohdaten, Texte) | Eingaben (gelb) | Formeln |
|---|---|---|---|
| *Parameters* | Datei, `$SPEC_ID` | Livetime, Realtime, Kalibrierung, Effizienz, Randkanäle, mit Zerfall Beginn und Zielzeit | Totzeit, Kanalzahl, benutzter Divisor |
| *Spectrum* | Kanal, Counts | – | Energie, Effizienz, Counts/ε, Rate, korrigierte Rate, Hilfsspalte Kanal·Counts |
| *ROIs* | Quelle, Nummer; mit Zerfall Nuklid, $T_{1/2}$, $p_\gamma$, Linienenergie | lo, hi (dazu $T_{1/2}$, $p_\gamma$, Linienenergie) | Brutto bis σ/ε, Hilfsspalten, ε an der Linie, λ, Messfaktor, Raten, Aktivitäten |
| *Info* | Text: was editierbar ist, Konventionen, Version | – | – |

Mit einer Effizienzkurve und der Regel `extrapolate` oder `hide` für Kanäle
außerhalb ihres Bereichs ({eq}`ef-vektor`) rechnet die Mappe dieselbe Regel:
*Parameters* bekommt die Eingaben `EffOutside` (`extrapolate`, `raw`,
`hide`), `Eff_XMin` und `Eff_XMax` (die Schranke $10^{-6}$ … 1),
*Spectrum* die Formelspalten I „Efficiency note“ (`extrapolated`, `empty`)
und J „ln eps (helper)“; ein leerer Kanal hat leere Zellen in D, E und G. Mit
`raw` ist die Mappe dieselbe wie vor A062.

Umsetzung
: `plotspe/core/xlsx_export.py:build_workbook`,
  `plotspe/core/xlsx_export.py:_parameters`, `plotspe/core/xlsx_export.py:_spectrum`,
  `plotspe/core/xlsx_export.py:_rois`, `plotspe/core/xlsx_export.py:_decay_cells`,
  `plotspe/core/xlsx_export.py:energy_formula`,
  `plotspe/core/xlsx_export.py:efficiency_formula`,
  `plotspe/core/xlsx_export.py:channel_efficiency_formula`,
  `plotspe/core/xlsx_export.py:efficiency_mark_formula`; die Werte sammelt
  `plotspe/gui_modern/driver.py:xlsx_spectra`.

% beispiel: ba-excel-zellen
Beispiel
: Eine Mappe mit Effizienzkurve, einer ROI und einer Nuklid-Zuordnung mit
  Linienenergie. Blatt *Spectrum*, Zeile 2 – Formeln: B, D, E, F, G, H;
  Werte: A, C. Blatt *ROIs*, Zeile 2 – Formeln: E, F, G, H, I, J, K, L, M, N,
  O, P, Q, R, S, T, U, V, AA, AB, AC, AD, AE, AF, AG; Werte: A, B, C, D, W, X,
  Y, Z (C, D, X, Y, Z gelb). Blatt *Parameters* – Formeln: `DeadTimePct`,
  `Channels`, `EffDivisor`; Eingaben: `MeasStart`, `LiveTime`, `RealTime`,
  `Cal_K0`, `Cal_K1`, `Cal_K2`, `EffMode`, `Eff`, `Eff_B0`, `Eff_B1`,
  `Eff_B2`, `Eff_Emin`, `Eff_Emax`, `EdgeChannels`, `TargetTime`. Ohne
  Linienenergie wird Z eine Formel (der Schwerpunkt), mit eingetragener
  Effizienz wird AA eine Eingabe.

Die Mappe speichert nur Formeln, keine berechneten Werte (openpyxl kann das
nicht). Excel rechnet beim Öffnen; LibreOffice Calc nicht von selbst – dort
Strg+Umschalt+F9 oder die Option „Recalculation on File Load: Always“
(Blatt *Info*, README).

### Zwei Formeln, die anders aussehen als im Programm

$$
\begin{gathered}
\bar c = \frac{U - B\,m - s\,w\,(w^2 - 1)/12}{N},\\
U = \sum_{i=lo}^{hi} i\,C_i,\quad m = \frac{lo + hi}{2},\quad
s = \frac{S_\mathrm{hi}/n - S_\mathrm{lo}/n}{w - n}
\end{gathered}
$$ (ba-excel-schwerpunkt)

Erklärung
: Der netto-gewichtete Schwerpunkt ({eq}`ro-schwerpunkt`) in geschlossener
  Form, weil Excel die Untergrundgerade nicht je Kanal hat: die Gerade ist
  symmetrisch zur ROI-Mitte $m$, also $\sum_i i\,b_i = B\,m + s\,w(w^2-1)/12$.
  Für $N \le 0$ wie im Programm brutto-gewichtet bzw. die Mitte.

Umsetzung
: `plotspe/core/xlsx_export.py:_ROI_COLUMNS` (Spalten J, U, V).

% beispiel: ba-excel-schwerpunkt
Beispiel
: Die ROI aus dem Kapitel {doc}`roi`: $U$ = 99351, $m$ = 107,
  $s$ = -0,0833; die Formel gibt 106,955 – derselbe Schwerpunkt wie
  `analyze_roi`.

$$
F_\text{Excel} =
\begin{cases}
\dfrac{x}{1 - e^{-x}}, & x > 10^{-4}\\[1ex]
1 + \dfrac{x}{2} + \dfrac{x^2}{12}, & x \le 10^{-4}
\end{cases}
$$ (ba-excel-zerfall)

Erklärung
: Der Messfaktor {eq}`zf-messung`: Excel hat kein `EXPM1`, und $1 - e^{-x}$
  verliert für kleine $x$ Stellen; darum die Reihe (der nächste Term ist
  $-x^4/720$). Dazu prüfen alle Zerfallsformeln im Log-Raum, ob ein Ergebnis
  darstellbar ist (`LN(DBL_MAX)` = 709,782712893383): was nicht darstellbar ist,
  bleibt eine leere Zelle statt `#NUM!` – dasselbe Urteil wie im Programm.
  Die Zeitdifferenz ist `(TargetTime-MeasStart)*86400` (Excel-Datumswerte in
  Tagen).

Umsetzung
: `plotspe/core/xlsx_export.py:_DECAY_COLUMNS` (Spalte AC),
  `plotspe/core/xlsx_export.py:LN_MAX`.

% beispiel: ba-excel-zerfall
Beispiel
: Für Cs-137 bei 3600 s Realtime ist $x \le 10^{-4}$; die Reihe gibt 1,0000013,
  wie {eq}`zf-grenzfaelle`.

## HDTV-Export

*Output › Export data › HDTV (.spc)* schreibt je Spektrum drei Dateien neben
das Spektrum:

- `<datei>-hdtv.spc`: die **rohen** Counts, eine Zahl je Zeile, dahinter die
  Zeiten als Kommentarzeilen `# Real time <s> seconds` und
  `# Live time <s> seconds` (HDTV überliest Zeilen mit `#`);
- `<datei>-hdtv.spc_cal`: die Kalibrierliste für
  `calibration position list read`, eine Zeile `<Name der .spc>: k0   k1   k2`
  je exportiertem Spektrum. HDTV nennt ein geladenes Spektrum nach seinem
  Dateinamen und wendet nur die Zeile mit diesem Namen an;
- `<datei>-hdtv.cal`: die Kalibrierung dieses Spektrums in **einer** Zeile, nur
  Zahlen (`k0 k1 k2`), für `calibration position read`.

Die Koeffizienten sind die des Plots (seit A048, dieselbe Regel wie Plot und
CSV): der Override aus *Analysis › Energy calibration…*, sonst die eigene
Kalibrierung der Datei (`$MCA_CAL`, sonst `$ENER_FIT`), sonst die des
Spektrums darüber in der Liste. Ein Spektrum ganz **ohne** Kalibrierung bekommt
keine Zeile in der Kalibrierliste und keine `.cal` – die Statuszeile bzw. die
Konsole sagt es –, damit es auch beim Wiederlesen unkalibriert bleibt (vorher
stand dort `0 1 0`, und die Datei kam als „kalibriert, Energie = Kanal“
zurück). Ohne ein einziges kalibriertes Spektrum entfällt die `.spc_cal`. Die
Effizienz geht nicht ein – HDTV rechnet mit den rohen Counts. Ist einer der
drei Namen vergeben, bekommen alle drei ein `x` mehr. Die `.spc` ist zugleich
ein Textspektrum, das plotSPE wieder liest (Kalibrierung aus der `.spc_cal`,
Zeiten aus den Kommentaren, auch mit weniger als 16 Kanälen; Kapitel
{doc}`ueberblick`). Ein Ordnerlauf nimmt sie aber nicht als weiteres Spektrum,
solange ihre Quelle daneben liegt (Kapitel {doc}`automatik`).

Umsetzung
: `plotspe/core/export.py:export_hdtv_files`,
  `plotspe/gui_modern/driver.py:export_hdtv`,
  `plotspe/gui_modern/driver.py:plot_calibrations`.

% beispiel: ba-hdtv
Beispiel
: Spektrum `a.spe` mit (5; 7; 9) Counts, Livetime 100 s und Kalibrierung
  $(1{,}2;\ 0{,}5;\ 2\cdot 10^{-6})$: die Kalibrierliste enthält
  `a.spe-hdtv.spc: 1.2   0.5   2e-06`, die `.cal` `1.2 0.5 2e-06`, die `.spc`
  die Zahlen (5; 7; 9) und `# Live time 100 seconds`.
