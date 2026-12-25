# Peaksuche und Gauß-Fit

Zwei getrennte Werkzeuge: die **Peaksuche** findet Peak-*Positionen* (ganze
Kanäle), der **Gauß-Fit** vermisst einen Peak – Schwerpunkt, Breite, Fläche,
jeweils mit Unsicherheit. Beide rechnen mit den **rohen** Counts, weil die
Gewichte Poisson-Statistik voraussetzen (Konvention Punkte 6 und 9), und beide
arbeiten in Kanälen; Energien rechnet erst der Aufrufer um. Reines NumPy, kein
SciPy, kein ROOT.

Wo sie vorkommen: *Analysis › Find peaks (add ROIs)* (Suche, Treffer als ROI
± 5 Kanäle, am Spektrumrand begrenzt wie in der Automatik), *Analysis › Fit peak at marker…* mit dem Peak-Fit-Dialog, *Add
peak to nuclide…* (ROI-Karte),
die Batch-Auswertung (Kapitel {doc}`batch_exporte`) und die Automatik *Auto
find peaks*.

Durchgehendes Beispiel: 41 Kanäle (Kanal 0 … 40) mit einem Peak auf einem
leicht fallenden Untergrund, einmal als Poisson-Zufallszahlen erzeugt
(Untergrund $30 - 0{,}2\,(c - 20)$, Gauß mit Höhe 150 bei Kanal 20,3 und
$\sigma$ = 1,8) und dann festgeschrieben.

## Peaksuche

$$
S_i = y_{i-w} - 2\,y_i + y_{i+w},\qquad
F_i = \sqrt{y'_{i-w} + 4\,y'_i + y'_{i+w}},\qquad
z_i = -\frac{S_i}{F_i},\qquad y' = \max(y, 1)
$$ (pk-suche)

Erklärung
: $S$ ist eine zweite Differenz im Abstand $w = \max(2, \mathrm{round}(\mathrm{FWHM}))$,
  $F$ ihre Poisson-Standardabweichung. Ein Peak macht $S$ stark negativ, also
  $z$ groß. Kanal $i$ ist ein Peak, wenn $z_i \ge$ Schwelle und $z_i$ ein
  lokales Maximum ist ($z_i \ge z_{i-1}$, $z_i > z_{i+1}$); die ersten und
  letzten $w + 1$ Kanäle werden übergangen (dort reicht die Faltung über das
  Spektrum hinaus). Treffer, die weniger als $w$ Kanäle auseinanderliegen,
  werden zum stärkeren zusammengefasst. Vorgaben: FWHM 4 Kanäle, Schwelle 3
  (Einstellungen `peak_fwhm`, `peak_threshold`); die Batch-Auswertung rechnet
  ihre erwartete FWHM in keV mit der Steigung der Kalibrierung in Kanäle um.

Umsetzung
: `plotspe/core/peaks.py:find_peaks`; im Fenster
  `plotspe/gui_modern/driver.py:detect_peaks` und (Treffer als ROIs)
  `plotspe/gui_modern/driver.py:detect_peak_rois`, in der Automatik
  `plotspe/automation.py:_run_find_peaks` mit
  `plotspe/core/auto_outputs.py:peak_search_of` und
  `plotspe/core/auto_outputs.py:peak_roi`.

% beispiel: pk-suche
Beispiel
: $w = 4$, bei Kanal 20: $y_{16}$ = 33, $y_{20}$ = 187, $y_{24}$ = 39, also
  $S_{20}$ = -302, $F_{20}$ = 28,64 ($\sqrt{820}$) und $z_{20}$ = 10,55. Die
  Suche meldet genau Kanal 20; mit einer Schwelle knapp über 10,55 fände sie
  nichts mehr.

:::{note}
Der Code nennt das Verfahren nach Mariscotti (*Nucl. Instrum. Methods* 50
(1967) 309). Mariscottis „verallgemeinerte zweite Differenz“ glättet den
Kern zusätzlich über $w$ Kanäle; das tut `find_peaks` nur mit
`smooth_passes > 1`, und kein Aufrufer im Programm setzt das. Gerechnet wird
also mit der ungeglätteten zweiten Differenz im Abstand $w$ – sie findet die
deutlichen Peaks zuverlässig, reagiert bei wenigen Counts aber stärker auf
Rauschen als das Original.
:::

## Das Modell

$$
f(x) = \sum_{j=0}^{d} c_j\,t^j + \sum_{k} A_k\,\exp\Bigl(-\frac12\Bigl(\frac{x - \mu_k}{\sigma_k}\Bigr)^2\Bigr),
\qquad t = x - x_0,\quad x_0 = \Bigl\lfloor \frac{lo + hi}{2} \Bigr\rfloor
$$ (pk-modell)

Erklärung
: Ein oder mehrere Gauß-Peaks auf einem Polynom-Untergrund vom Grad $d$
  (Vorgabe 1, linear) im Fenster $lo \dots hi$. Der Untergrund steht in der
  fensterlokalen Koordinate $t$, damit Achsenabschnitt und Steigung nicht
  korreliert sind. Startwerte: Untergrund aus den Mittelwerten des ersten und
  letzten Zehntels des Fensters, Höhe aus dem Count am Startkanal minus
  Untergrund, $\sigma_0 = \max(1, (hi - lo)/(4\,n_\mathrm{Peaks}))$. Ein
  Schritt ist nur zulässig, solange $10^{-3} < \sigma < \max(3, 2\,(hi - lo))$
  und $\mu$ höchstens $1{,}5\,(hi - lo)$ von $x_0$ entfernt bleibt. Die Höhen
  sind **nicht** auf positive Werte beschränkt: eine Senke (etwa in einem
  Differenzspektrum) gibt eine negative Fläche. Das Fenster muss mehr Kanäle
  haben, als es freie Parameter gibt ($3\,n_\mathrm{Peaks} + d + 1$).

Umsetzung
: `plotspe/core/peaks.py:fit_gaussians`, Modellwert und Jacobi-Matrix
  `plotspe/core/peaks.py:_design_gauss`, Ergebnis
  `plotspe/core/peaks.py:PeakFitResult.evaluate`.

% beispiel: pk-modell
Beispiel
: Die Counts (28; 42; 37; 34; 29; 30; 28; 27; 28; 42; 33; 30; 25; 31; 28; 30;
  33; 52; 115; 133; 187; 165; 127; 90; 39; 21; 25; 29; 27; 30; 27; 29; 27; 35;
  26; 22; 27; 26; 30; 20; 30), Fenster 0 … 40, ein Peak mit Start bei Kanal 20,
  linearer Untergrund: $x_0$ = 20; Ergebnis $A$ = 156,68, $\mu$ = 20,292,
  $\sigma$ = 1,7367, $c_0$ = 28,30, $c_1$ = -0,1682 (Counts je Kanal).

## Gewichtete kleinste Quadrate, Levenberg-Marquardt

$$
\chi^2 = \sum_{i=lo}^{hi} \frac{\bigl(f(x_i) - y_i\bigr)^2}{\max(y_i, 1)},\qquad
\bigl(J^\mathsf{T} W J + \lambda\,\mathrm{diag}(J^\mathsf{T} W J)\bigr)\,\boldsymbol\delta = J^\mathsf{T} W\,\mathbf r,\qquad
\mathbf p \leftarrow \mathbf p - \boldsymbol\delta
$$ (pk-lm)

Erklärung
: $W = \mathrm{diag}(1/\max(y_i, 1))$ sind Poisson-Gewichte aus den Daten,
  $J$ die Jacobi-Matrix von $f$ nach den Parametern $\mathbf p$,
  $\mathbf r = f - \mathbf y$ die Residuen. Ein Schritt wird angenommen, wenn
  er die Grenzen oben einhält und $\chi^2$ nicht größer macht; dann
  $\lambda \leftarrow \max(\lambda/3, 10^{-9})$, sonst $\lambda \leftarrow 10\,\lambda$
  (höchstens 16 Versuche je Iteration). Start mit $\lambda = 1$ (gut gedämpft),
  höchstens 100 Iterationen. Freiheitsgrade $\nu = \max(1,\ n - p)$ mit $n$
  Kanälen und $p$ Parametern.

Umsetzung
: `plotspe/core/peaks.py:fit_gaussians`.

% beispiel: pk-lm
Beispiel
: Der Fit oben endet nach 10 Iterationen mit $\chi^2$ = 31,617 bei
  41 Kanälen und 5 Parametern, also $\nu$ = 36.

:::{note}
Gewichte aus den gemessenen Counts ($1/y_i$, „Neyman-$\chi^2$“) sind üblich und
einfach, schätzen eine Peakfläche aber bekanntermaßen etwas zu **klein** – je
Kanal ungefähr um einen Count des angepassten Niveaus. Bei den Zählraten
typischer Kalibrierpeaks ist das weit unter der statistischen Unsicherheit,
bei sehr schwachen Peaks (wenige Counts je Kanal) wird es merklich. Das
Programm rechnet so; Abhilfe wären Gewichte aus dem Modell oder ein
Poisson-Likelihood-Fit.
:::

## Wann der Fit als konvergiert gilt

$$
\mathbf g^\mathsf{T} A^{+}\,\mathbf g \le \mathrm{tol}\cdot\max(1, \chi^2)
\quad\text{geprüft, wenn}\quad
\max_k \frac{|\delta_k|}{1 + |p_k|} < \mathrm{tol}
\ \text{ oder kein Schritt } \chi^2 \text{ mehr senkt},
\qquad A = J^\mathsf{T} W J,\ \mathbf g = J^\mathsf{T} W\,\mathbf r,\ \mathrm{tol} = 10^{-6}
$$ (pk-konvergenz)

Erklärung
: Konvergiert heißt: der Fit steht im Minimum – auch der volle
  Gauß-Newton-Schritt würde $\chi^2$ nur um höchstens
  $\mathrm{tol}\cdot\max(1,\chi^2)$ senken ($\mathbf g^\mathsf{T} A^{+}\mathbf g$
  ist diese vorhergesagte Abnahme, $A^{+}$ die Pseudoinverse). Geprüft wird das,
  sobald ein angenommener Schritt keinen Parameter mehr merklich ändert, oder
  wenn kein Schritt $\chi^2$ um mehr als $\mathrm{tol}\cdot\max(1,\chi^2)$
  senkt (seit A034). Ein winziger Schritt allein reicht seit A037 nicht mehr:
  bei starker Dämpfung (großes $\lambda$ nach verworfenen Versuchen) ist auch
  ein Schritt weit weg vom Minimum winzig – vorher galt der Fit dann als
  konvergiert. Ein Fit, der an einer Grenze klebt oder ein entartetes Modell
  hat, behält eine große vorhergesagte Abnahme und bleibt „nicht konvergiert“.
  Das Ergebnis wird in jedem Fall zurückgegeben; der Dialog zeigt „converged“
  bzw. „did not converge“ und $\chi^2/\nu$, die Batch-Auswertung verwirft nur
  einen Fit, der die 100 Iterationen ausgeschöpft hat.

Umsetzung
: `plotspe/core/peaks.py:fit_gaussians`, `plotspe/core/peaks.py:_at_minimum`;
  Bewertung in der Batch-Auswertung `plotspe/core/batch_eval.py:_fit_problem`.

% beispiel: pk-konvergenz
Beispiel
: Der Beispielfit ist nach 10 Iterationen konvergiert (`converged = True`).
  Ein Peak, gestartet bei Kanal 22 auf dem reinen Untergrund
  $\mathrm{rd}(200\,e^{-c/6} + 5)$, $c = 0 \dots 40$: der Fit läuft
  100 Iterationen bis $\chi^2$ = 26,48 und meldet „did not converge“ – bis
  A037 meldete er nach 9 Iterationen bei $\chi^2$ ≈ 7663 „converged“.

## Kovarianz und ihre Skalierung

$$
C = \bigl(J^\mathsf{T} W J\bigr)^{-1}\cdot\max\Bigl(1,\ \frac{\chi^2}{\nu}\Bigr)
$$ (pk-kovarianz)

Erklärung
: Mit Poisson-Gewichten ist $(J^\mathsf{T} W J)^{-1}$ bereits die Kovarianz der
  Zählstatistik. $\chi^2/\nu > 1$ sagt, dass die Daten stärker streuen (Modell
  oder Untergrund passen nicht ganz) – dann werden die Unsicherheiten
  entsprechend vergrößert. $\chi^2/\nu < 1$ ist Zufall und darf das Ergebnis
  **nicht** genauer machen, als die Counts erlauben (seit A034; vorher wurde
  immer mit $\chi^2/\nu$ skaliert, ein Fit mit 0,39 gab ±29 statt ±46). So
  halten es auch Genie 2000 und HDTV. Ist $J^\mathsf{T} W J$ singulär, sind alle
  Unsicherheiten NaN.

Umsetzung
: `plotspe/core/peaks.py:fit_gaussians`.

% beispiel: pk-kovarianz
Beispiel
: Der Beispielfit hat $\chi^2/\nu$ = 0,878, der Faktor ist also 1. Dieselben
  Daten mal 4 (viermal so viele Counts, aber relativ gleich verrauscht – mehr
  Streuung, als Poisson erlaubt): $\chi^2/\nu$ = 3,51, Fläche 2728 ± 122,6.
  Ohne Skalierung stünde dort 2728 ± 65,4 (die Poisson-Unsicherheit wächst nur
  mit der Wurzel); der Faktor 1,874 ist $\sqrt{3{,}51}$.

## Fläche, Breite, Schwerpunkt

$$
\mathcal A = A\,\sigma\sqrt{2\pi},\qquad
\sigma_{\mathcal A}^2 = 2\pi\bigl(\sigma^2 C_{AA} + A^2 C_{\sigma\sigma} + 2A\sigma\, C_{A\sigma}\bigr),\qquad
\mathrm{FWHM} = 2\sqrt{2\ln 2}\,\sigma,\qquad
\sigma_\mathrm{FWHM} = 2\sqrt{2\ln 2}\,\sigma_\sigma,\qquad
\sigma_\mu = \sqrt{C_{\mu\mu}}
$$ (pk-flaeche)

Erklärung
: Die Fläche eines Gauß-Peaks (Counts) mit Fehlerfortpflanzung erster Ordnung
  **einschließlich** der Kovarianz von Höhe und Breite (sie sind stark
  antikorreliert; ohne diesen Term wäre $\sigma_{\mathcal A}$ zu groß).
  $2\sqrt{2\ln 2} \approx 2{,}3548$. Alle Werte in Kanälen bzw. Counts.

Umsetzung
: `plotspe/core/peaks.py:fit_gaussians` (Klasse
  `plotspe/core/peaks.py:GaussPeak`), Konstante
  `plotspe/core/peaks.py:_FWHM_PER_SIGMA`.

% beispiel: pk-flaeche
Beispiel
: $\mu$ = 20,292 ± 0,090 Kanäle, FWHM = 4,090 ± 0,189 Kanäle,
  Fläche = 682,1 ± 32,7 Counts.

## In Energie umrechnen

$$
E_\mu = E(\mu),\qquad
\sigma_{E_\mu} = \bigl|k_1 + 2 k_2\,\mu\bigr|\,\sigma_\mu,\qquad
\mathrm{FWHM}_E = E\bigl(\mu + \tfrac12\mathrm{FWHM}\bigr) - E\bigl(\mu - \tfrac12\mathrm{FWHM}\bigr)
$$ (pk-energie)

Erklärung
: $E$ ist die Kalibrierung des Spektrums (wie im Plot). Die Unsicherheit der
  Energie ist die des Schwerpunkts mal der Steigung dort – die Unsicherheit der
  Kalibrierung selbst geht nicht ein. *Add peak to nuclide…* schlägt so eine
  Energie ± σ vor: aus einem Gauß-Fit der ROI (ein Peak beim ROI-Schwerpunkt,
  linearer Untergrund), wenn er konvergiert und sein Schwerpunkt in der ROI
  liegt, sonst den ROI-Schwerpunkt ohne σ. Der Peak-Fit-Dialog zeigt mit
  Kalibrierung Schwerpunkt und FWHM in Kanälen und keV, aber **ohne** ihre
  Unsicherheiten (die zeigt er nur ohne Kalibrierung, in Kanälen).

Umsetzung
: `plotspe/gui_modern/driver.py:roi_peak_energy` (Energie ± σ),
  `plotspe/gui_modern/driver.py:fit_peaks_region` (Fit eines Bereichs),
  `plotspe/core/batch_eval.py:_set_fit_values` und
  `plotspe/gui_modern/peaks_ui.py:_fwhm_kev` (FWHM in keV).

% beispiel: pk-energie
Beispiel
: Dieselben Counts bei Kanal 1300 … 1340 eines Spektrums mit Kalibrierung
  $(-2;\ 0{,}5;\ 2\cdot 10^{-6})$ und ROI `1305 1335`: der Fit der ROI gibt
  $\mu$ = 1320,289 ± 0,090, also $E(\mu)$ = 661,631 ± 0,046 keV; FWHM = 4,115
  Kanäle, $\mathrm{FWHM}_E$ = 2,079 keV.

## Nuklid-Identifikation

$$
\bigl|\bar E - E_\gamma\bigr| \le 2\ \mathrm{keV}
$$ (pk-ident)

Erklärung
: Jede Linie $E_\gamma$ der Nuklidbibliothek (NucDB, Gammalinien ab 0,5 %
  Emissionswahrscheinlichkeit, Konvention Punkt 7) im Fenster um die
  **kalibrierte** Energie $\bar E$ des Peaks ist ein Kandidat, sortiert nach
  $|\Delta|$, $\Delta = \bar E - E_\gamma$. Gibt es **genau einen**, ist die
  Zuordnung eindeutig, und die Zerfallskorrektur nimmt ihn automatisch
  (Kapitel {doc}`zerfall`); sonst wählt der Benutzer. Ohne Kalibrierung gibt
  es keine Kandidaten, die Zuordnung von Hand geht immer. Für die Anzeige
  („possible nuclides“) fragt plotSPE NucDB zusätzlich nach Escape-Peaks
  ($E_\gamma - 511$ und $- 1022$ keV) und festen Sonderlinien (511 keV,
  Summenpeak 1022 keV, Pb-Röntgenfluoreszenz), nach NucDBs Bewertung sortiert –
  die automatische Zuordnung bleibt bei der einfachen Regel oben.

Umsetzung
: `plotspe/core/nuclides.py:assign_line` über
  `plotspe/core/nuclides.py:match_lines`, Fenster
  `plotspe/core/nuclides.py:ASSIGN_TOLERANCE_KEV`; Anzeige
  `plotspe/core/nuclides.py:peak_candidates`; für die Zerfallskorrektur
  `plotspe/gui_modern/driver.py:decay_line`.

% beispiel: pk-ident
Beispiel
: Fenster 2 keV, Linienwerte als Beispielwerte (erfunden, nicht aus einer
  Datenbank). Ein Peak bei 661,63 keV hat genau einen Kandidaten, Cs-137
  662,0 keV ($\Delta$ = -0,370 keV) – eindeutig. Ein Peak bei 1408,2 keV hat
  zwei: Eu-152 (1408,000 keV, $\Delta$ = 0,200 keV) und Bi-214 (1407,800 keV,
  $\Delta$ = 0,400 keV) – hier muss der Benutzer wählen.
