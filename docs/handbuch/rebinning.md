# Rebinning

*Spectra › Rebin…* fasst je $f$ benachbarte Kanäle zu einem zusammen und
schreibt das Ergebnis als neue `.spe` (`<outputname>_rebin<f>.spe`; die
Automatik „Auto rebin“ schreibt `<name>_rebin<f>.spe` neben jedes Spektrum).
Die Kalibrierung und die ROIs werden mit umgerechnet, sodass ein Peak bei
derselben Energie bleibt. Daneben gibt es das **Umverteilen auf ein anderes
Energiegitter**, auf dem das energie-ausgerichtete Add/Subtract beruht; es
steht am Ende dieses Kapitels.

## Kanäle zusammenfassen

$$
n'_j = \sum_{i=0}^{f-1} n_{f j + i},\qquad j = 0, \dots, m-1,\qquad m = \Bigl\lfloor \frac{N}{f} \Bigr\rfloor
$$ (rb-summe)

Erklärung
: $f \ge 2$ ist der Rebin-Faktor (ganze Zahl), $N$ die Kanalzahl. Kanäle am
  Ende, die keine volle Gruppe mehr füllen, **entfallen**. Die Summe ganzer
  Counts ist wieder ganzzahlig (gerundet wird trotzdem, half to even). Eine
  Summe von Poisson-Zahlen ist wieder Poisson-verteilt, $\sigma(n'_j) =
  \sqrt{n'_j}$ – deshalb rechnet Rebin mit **rohen** Counts, ohne Effizienz.
  Livetime und Realtime bleiben, der Titel bekommt „(rebinned x$f$)“.
  Gerebinnt wird das in der Liste gewählte Spektrum (sonst das erste
  aktivierte).

Umsetzung
: `plotspe/core/rebin.py:rebin`, aufgerufen von
  `plotspe/gui_modern/driver.py:rebin_spectrum`; Automatik
  `plotspe/automation.py:_run_rebin`.

% beispiel: rb-summe
Beispiel
: Sieben Kanäle (3; 5; 2; 7; 1; 4; 6), $f = 3$: ergibt (10; 12), der siebte
  Kanal (6 Counts) entfällt.

## Die Kalibrierung mitnehmen

Neuer Kanal $j$ umfasst die alten Kanäle $fj \dots fj + f - 1$; seine Mitte
liegt beim alten Kanal $c = f j + b$ mit $b = (f-1)/2$. Eingesetzt in
$E(c) = k_0 + k_1 c + k_2 c^2$ und nach Potenzen von $j$ sortiert:

$$
k'_0 = k_0 + k_1 b + k_2 b^2,\qquad
k'_1 = f\,(k_1 + 2 k_2 b),\qquad
k'_2 = k_2 f^2,\qquad b = \frac{f-1}{2}
$$ (rb-kalibrierung)

Erklärung
: Das ist exakt dasselbe Polynom, nur in der neuen Kanalnummer: es gilt
  $E'(j) = E(fj + b)$ für jedes $j$, auch für die Ränder
  ($E'(j - \tfrac12) = E(fj - \tfrac12)$). Geschrieben werden `$ENER_FIT`
  ($k'_0\ k'_1$) und `$MCA_CAL` ($k'_0\ k'_1\ k'_2$) mit 8 signifikanten
  Stellen. Die Ausgangskalibrierung ist die, mit der das Spektrum geplottet
  wird (Kapitel {doc}`energiekalibrierung`): sein Override, sonst seine
  eigene – ein Override wird auch in eine Datei ohne eigene Kalibrierblöcke
  geschrieben. Hat das Spektrum nur eine von der Datei darüber übertragene
  Kalibrierung, schreibt Rebin keine. `$SHAPE_CAL` (die FWHM über dem Kanal,
  in Kanälen) **fehlt** in der neuen Datei: plotSPE rechnet nicht mit ihr, und
  ihre Bedeutung in den neuen Kanälen ließ sich nicht gegen Maestro prüfen –
  eine fehlende Formkalibrierung ist zulässig, eine falsche würden andere
  Programme glauben.

Umsetzung
: `plotspe/core/rebin.py:rebin_calibration`,
  `plotspe/gui_modern/driver.py:_rebin_footer`,
  `plotspe/gui_modern/driver.py:calibration_of`.

% beispiel: rb-kalibrierung
Beispiel
: $k = (1{,}2;\ 0{,}5;\ 0{,}000002)$, $f = 4$: $b = 1{,}5$,
  $k'_0$ = 1,9500045 keV, $k'_1$ = 2,000024 keV/Kanal,
  $k'_2$ = 0,000032 keV/Kanal². Der neue Kanal 250 liegt bei 503,956 keV –
  genau bei der Energie des alten Kanals 1001,5, der Mitte der alten Kanäle
  1000 bis 1003. In der Datei steht `1.9500045 2.000024 3.2e-05`.

## ROIs

$$
\mathrm{lo}' = \Bigl\lfloor \frac{\mathrm{lo}}{f} \Bigr\rfloor,\qquad
\mathrm{hi}' = \min\Bigl(\Bigl\lfloor \frac{\mathrm{hi}}{f} \Bigr\rfloor,\ m - 1\Bigr)
$$ (rb-rois)

Erklärung
: Jede ROI `lo hi` der Datei wird auf die neuen Kanäle abgebildet, in die ihre
  Randkanäle fallen; sie wird dadurch eher breiter, nie schmaler. Reicht sie
  in die Kanäle, die am Ende entfallen, endet sie beim letzten Kanal $m-1$ des
  Ergebnisses; liegt sie ganz darin ($\mathrm{lo}' > m-1$), entfällt sie, und
  der `$ROI`-Block zählt eine ROI weniger.
  Benutzer-ROIs (die nur in der Konfiguration stehen) werden nicht übertragen.

Umsetzung
: `plotspe/gui_modern/driver.py:_rebin_rois` (aus
  `plotspe/gui_modern/driver.py:_rebin_footer`).

% beispiel: rb-rois
Beispiel
: ROI `1000 1011` mit $f = 4$ wird `250 252`.

% beispiel: rb-roi-ende
Beispiel
: Die sieben Kanäle von oben mit den ROIs `4 6` und `6 6`, $f = 3$: das
  Ergebnis hat zwei Kanäle (0 und 1). `4 6` wird `1 1` (ohne Begrenzung
  `1 2`), `6 6` liegt ganz im entfallenden Kanal und entfällt; der
  `$ROI`-Block zählt danach 1.

## Umverteilen auf ein anderes Energiegitter (flächentreu)

Um ein Spektrum auf das Kanalgitter eines anderen zu bringen (anderes
Verstärkungsverhältnis, anderer Nullpunkt), verteilt plotSPE die Counts nach
Energie-Überlapp um. Innerhalb eines Quellkanals gelten die Counts als
gleichmäßig über seine Energiebreite verteilt. Mit den Kanalrändern
$E^\mathrm{q}_{i\pm 1/2}$ der Quelle und $E^\mathrm{z}_{j\pm 1/2}$ des Ziels
({eq}`ek-rand`):

$$
\begin{aligned}
S\bigl(E^\mathrm{q}_{i - 1/2}\bigr) &= \sum_{k < i} n_k
  \qquad (\text{dazwischen linear, außerhalb festgehalten})\\
N_j &= S\bigl(E^\mathrm{z}_{j + 1/2}\bigr) - S\bigl(E^\mathrm{z}_{j - 1/2}\bigr)
\end{aligned}
$$ (rb-energie)

Erklärung
: $S(E)$ ist die Summe der Counts unterhalb von $E$, stückweise linear über
  die Ränder der Quelle. So landet jeder Count in genau einem Zielkanal
  (anteilig, wo ein Quellkanal zwei Zielkanäle überlappt): die Fläche bleibt
  erhalten, soweit sich die Energiebereiche überlappen. Counts außerhalb des
  Zielgitters entfallen. Das Ergebnis sind Gleitkommazahlen; gerundet wird
  erst das fertige Add/Subtract. Beide Kalibrierungen müssen über das
  Spektrum steigend sein, sonst bricht es mit einer Meldung ab.

Umsetzung
: `plotspe/core/rebin.py:resample_by_energy` (mit
  `plotspe/core/rebin.py:_channel_edges`), benutzt von
  `plotspe/core/spectrum_math.py:combine_spectra_aligned` und
  `plotspe/core/spectrum_math.py:subtract_spectra_aligned`.

% beispiel: rb-energie
Beispiel
: Quelle (10; 20; 30; 40) mit $E = c$ (Ränder -0,5 … 3,5 keV), Ziel mit
  $E = 0{,}25 + c$ (Ränder -0,25 … 3,75 keV), 4 Kanäle: ergibt
  (12,5; 22,5; 32,5; 30,0), zusammen 97,5 Counts. Die fehlenden 2,5 Counts
  lagen in Quellkanal 0 unterhalb von -0,25 keV, also außerhalb des Ziels.
