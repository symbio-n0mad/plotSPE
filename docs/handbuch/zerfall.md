# Zerfallskorrektur

Eine gemessene Peakfläche sagt, wie viele Gammaquanten einer Linie während der
Messung gezählt wurden. Die Zerfallskorrektur rechnet daraus die **Zählrate**
und – mit Effizienz und Emissionswahrscheinlichkeit – die **Aktivität** zu
einem beliebigen Zeitpunkt: zu Beginn der Messung, an ihrem Ende und zu einer
Zielzeit davor oder danach. Festgelegt als Konvention Punkt 10
(`docs/CONVENTIONS.md`).

Wo: *Analysis › Activity / count rate at time…* (Strg+T), Knopf und
Doppelklick im ROI-Panel, der Knopf im Peak-Fit-Dialog, die Automatik *Auto
decay correction* (Kapitel {doc}`automatik`) und die Zerfallsspalten der
Excel-Mappe (Kapitel {doc}`batch_exporte`).

**Ein** Nuklid, keine Ketten: Mutter-Tochter-Gleichgewichte, Summations- und
Selbstabsorptionskorrekturen gibt es nicht.

Durchgehendes Beispiel mit Beispielwerten (erfunden, nicht aus einer
Datenbank): ein Tc-99m mit $T_{1/2}$ = 6,0 ± 0,0010 h, Linie 140,5 keV,
$p_\gamma$ = 89,0(2) %, Nettofläche $N$ = 50000 ± 300,
Livetime 3500 s, Realtime 3600 s, Effizienz bei der Linienenergie
0,0185 ± 0,0004, Zielzeit 24 h nach Messbeginn.

## Zerfallskonstante

$$
\lambda = \frac{\ln 2}{T_{1/2}},\qquad
\frac{\sigma_\lambda}{\lambda} = \frac{\sigma_T}{T_{1/2}}
$$ (zf-lambda)

Erklärung
: Die Halbwertszeit wird in Sekunden umgerechnet – Einheiten s, min, h, d und
  a, das Jahr als 365,2422 d (tropisches Jahr wie in NUBASE2020; definiert
  nur in `nucdb.units`). Halbwertszeiten unter $10^{-200}$ s lehnt das Programm
  ab (sie würden $\lambda$ unendlich machen; kein bekanntes Nuklid ist kürzer
  als etwa $10^{-22}$ s).

Umsetzung
: `plotspe/core/decay.py:half_life_seconds`,
  `plotspe/core/decay.py:decay_constant`,
  `plotspe/core/decay.py:MIN_HALF_LIFE`; die Bibliotheksdaten liefert
  `plotspe/core/nuclides.py:line_data`.

% beispiel: zf-lambda
Beispiel
: 6,0 ± 0,0010 h sind $T$ = 21600,00 s mit $\sigma_T$ = 3,6 s, also
  $\lambda$ = $3{,}2090 \cdot 10^{-5}$ 1/s. Zum Vergleich: 1 a = 31556926 s
  (365,2422 d).

## Zerfall während der Messung

$$
N = \frac{t_\mathrm{l}}{t_\mathrm{r}} \int_0^{t_\mathrm{r}} R(t_0)\,e^{-\lambda t}\,\mathrm dt
\quad\Longrightarrow\quad
R(t_0) = \frac{N}{t_\mathrm{l}}\,F,\qquad
F = \frac{x}{1 - e^{-x}},\quad x = \lambda\,t_\mathrm{r}
$$ (zf-messung)

Erklärung
: Die Messung beginnt bei $t_0$ und dauert die Realtime $t_\mathrm{r}$; davon
  ist der Detektor die Livetime $t_\mathrm{l}$ bereit. **Annahme:** der
  Live-Anteil $t_\mathrm{l}/t_\mathrm{r}$ bleibt während der Messung gleich
  (die Totzeit ändert sich nicht, während die Quelle zerfällt). $F \ge 1$ ist
  der Messfaktor: um so viel liegt die Rate zu Beginn über dem Mittel der
  Messung. Ohne Zerfall ($x \to 0$) ist $F = 1$ und $R(t_0) = N/t_\mathrm{l}$
  (Kapitel {doc}`zaehlraten`). Die Nettofläche $N$ kommt aus der ROI-Analyse
  (Kapitel {doc}`roi`) oder einem Gauß-Fit (Kapitel {doc}`peaks`); sie wird
  nicht geklemmt, ein negatives $N$ gibt eine negative Rate.

Umsetzung
: `plotspe/core/decay.py:measurement_factor` (als $x/(-\mathrm{expm1}(-x))$,
  für kleine $x$ ohne Stellenverlust), `plotspe/core/decay.py:rate_at`.

% beispiel: zf-messung
Beispiel
: $N$ = 50000, $t_\mathrm{l}$ = 3500 s, $t_\mathrm{r}$ = 3600 s: $x$ = 0,11552,
  $F$ = 1,05887, $R(t_0)$ = 15,1268 1/s – ohne Korrektur wären es
  14,2857 1/s.

## Rate zu einem anderen Zeitpunkt

$$
R(t) = R(t_0)\,e^{-\lambda\,(t - t_0)}
$$ (zf-zeit)

Erklärung
: $t$ darf vor, während oder nach der Messung liegen; das Ende der Messung ist
  $t_0 + t_\mathrm{r}$. Beginn, Ende und Zielzeit werden **unabhängig**
  gerechnet: was sich für einen Zeitpunkt nicht darstellen lässt (Grenzfälle
  unten), betrifft nur diesen.

Umsetzung
: `plotspe/core/decay.py:rate_at` (Argument `dt` $= t - t_0$),
  `plotspe/core/decay.py:decay_correct` (alle drei Zeitpunkte).

% beispiel: zf-zeit
Beispiel
: Am Ende der Messung $R(t_0 + t_\mathrm{r})$ = 13,4764 1/s, einen Tag nach
  Beginn $R(t_0 + 24\ \mathrm{h})$ = 0,94542 1/s.

## Aktivität

$$
A(t) = \frac{R(t)}{\varepsilon\,p_\gamma}
$$ (zf-aktivitaet)

Erklärung
: $\varepsilon$ ist die Vollenergie-Effizienz **bei der Linienenergie** (unten),
  $p_\gamma$ die Emissionswahrscheinlichkeit je Zerfall des genannten Nuklids
  (Bibliothek in Prozent, hier als Bruch). Eine Aktivität gibt es nur, wenn
  $\varepsilon$ und $p_\gamma$ bekannt und positiv sind und die **Nettofläche**
  positiv ist – sonst nur Zählraten, mit einem Satz, warum.

Umsetzung
: `plotspe/core/decay.py:activity`, `plotspe/core/decay.py:decay_correct`;
  Dialog `plotspe/gui_modern/driver.py:decay_evaluate`.

% beispiel: zf-aktivitaet
Beispiel
: Mit $\varepsilon$ = 0,0185 und $p_\gamma$ = 0,890: $A(t_0)$ = 918,72 Bq,
  $A(t_0 + t_\mathrm{r})$ = 818,49 Bq, $A(t_0 + 24\ \mathrm{h})$ = 57,420 Bq.

## Unsicherheiten

$$
\begin{gathered}
\sigma_R^2 = \Bigl(\frac{F\,e^{-\lambda\Delta t}}{t_\mathrm{l}}\Bigr)^2\sigma_N^2
+ \Bigl(R(t)\,\frac{\sigma_T}{T_{1/2}}\,\bigl(g(x) - \lambda\Delta t\bigr)\Bigr)^2,\qquad
g(x) = 1 - \frac{x}{e^x - 1},\\
\Bigl(\frac{\sigma_A}{A}\Bigr)^2 = \Bigl(\frac{\sigma_R}{R}\Bigr)^2 + \Bigl(\frac{\sigma_\varepsilon}{\varepsilon}\Bigr)^2 + \Bigl(\frac{\sigma_p}{p_\gamma}\Bigr)^2
\end{gathered}
$$ (zf-unsicherheit)

Erklärung
: Erste Ordnung, unkorreliert, $\Delta t = t - t_0$. Der zweite Summand ist
  $R\,\sigma_\lambda\,\partial\ln R/\partial\lambda$ mit
  $\partial\ln R/\partial\lambda = (g(x) - \lambda\Delta t)/\lambda$ – die
  Halbwertszeit wirkt über den Messfaktor und über den Zerfall bis zur
  Zielzeit; für eine Zielzeit lange nach der Messung überwiegt sie. Die absolute
  Form gilt auch für $N = 0$. Live- und Realtime gelten als exakt. Summiert
  wird mit `math.hypot` (kein Überlauf beim Quadrieren). Ist nur die
  **Unsicherheit** nicht darstellbar, bleibt der Wert ohne sie stehen, mit
  einem Hinweis.

Umsetzung
: `plotspe/core/decay.py:rate_at`, `plotspe/core/decay.py:_g`,
  `plotspe/core/decay.py:dln_rate_dlambda`, `plotspe/core/decay.py:activity`,
  `plotspe/core/decay.py:_without_sigma_if_needed`.

% beispiel: zf-unsicherheit
Beispiel
: $g(x)$ = 0,05665, für die Zielzeit
  $\partial \ln R/\partial\lambda$ = -84635 s. Mit $\sigma_N$ = 300:
  $R(t_0)$ = 15,1268 ± 0,0908 1/s und
  $R(t_0 + 24\ \mathrm{h})$ = 0,94542 ± 0,00569 1/s. Mit
  $\sigma_\varepsilon$ = 0,0004 und $\sigma_p$ = 0,002:
  $A(t_0)$ = 918,72 ± 20,72 Bq, $A(t_0 + 24\ \mathrm{h})$ = 57,420 ± 1,295 Bq
  (die 2,2 % der Effizienz überwiegen).

## Grenzfälle

$$
\begin{gathered}
x \to 0:\quad F \to 1 + \frac{x}{2},\quad g(x) \approx \frac{x}{2} - \frac{x^2}{12} + \frac{x^4}{720}\ (x < 10^{-4});\\
-\lambda\Delta t > 700:\ \text{kein Wert};\qquad
|R|, |A| < 10^{-300}:\ 0
\end{gathered}
$$ (zf-grenzfaelle)

Erklärung
: Für langlebige Nuklide ist $x$ winzig; $F$ wird mit `expm1` genau, $g$ mit
  seiner Reihe. Für sehr kurzlebige ($x \gg 1$) bleibt alles endlich
  ($F \to x$, $g \to 1$). Eine Zielzeit so weit **vor** der Messung, dass der
  Exponent $-\lambda\Delta t$ über 700 läge, bekommt keinen Wert (die Rate wäre
  nicht darstellbar); Beginn und Ende bleiben. Eine Rate oder Aktivität, die
  lange **nach** der Messung unter $10^{-300}$ abgeklungen ist, wird als 0 mit
  „decayed away“ gezeigt. Ob es eine Aktivität gibt, entscheidet die
  Nettofläche ($> 0$), nicht die Rate.

Umsetzung
: `plotspe/core/decay.py:measurement_factor`, `plotspe/core/decay.py:_g`,
  `plotspe/core/decay.py:MAX_EXPONENT`, `plotspe/core/decay.py:NEGLIGIBLE`,
  `plotspe/core/decay.py:decay_correct`.

% beispiel: zf-grenzfaelle
Beispiel
: Ein langlebiges Nuklid (Beispielwert 30,0 a, etwa Cs-137), 3600 s Realtime:
  $x$ = $2{,}636 \cdot 10^{-6}$, $F$ = 1,0000013. Das Tc-99m mit einer Zielzeit
  300 d vor der Messung: Exponent 832, Hinweis
  `the target time lies too far before the measurement for this half-life: the count rate there is too large to be represented`.
  Zielzeit 2 a nach der Messung: Rate und Aktivität 0, Hinweis
  `below 1e-300 Bq — decayed away`. Untere Grenze der Halbwertszeit 1e-200 s.

## Hinweis bei hoher Totzeit

$$
1 - \frac{t_\mathrm{l}}{t_\mathrm{r}} > 0{,}10 \quad\text{und}\quad \lambda\,t_\mathrm{r} > 0{,}10
$$ (zf-totzeit)

Erklärung
: Sind beide Bedingungen erfüllt, zeigt der Dialog einen Hinweis: die Annahme
  eines konstanten Live-Anteils ist dann nur eine Näherung (eine stark
  zerfallende Quelle hat am Anfang mehr Totzeit als am Ende). Gerechnet wird
  trotzdem.

Umsetzung
: `plotspe/core/decay.py:dead_time_warning`,
  `plotspe/core/decay.py:DEAD_FRACTION_WARN`,
  `plotspe/core/decay.py:DECAY_X_WARN`.

% beispiel: zf-totzeit
Beispiel
: Tc-99m, 3000 s Livetime in 3600 s Realtime: Totzeit 16,7 %, $x$ = 0,116 –
  Hinweis `Dead time 16.7 % and lambda*t_real = 0.12` … Für Cs-137 in derselben
  Messung kein Hinweis, ebenso für Tc-99m mit 3500 s Livetime.

## Welche Effizienz

$$
\varepsilon =
\begin{cases}
\text{der eingetragene Wert} & \text{wenn im Dialog eingetragen}\\
\varepsilon(E_\gamma) \pm \sigma_\varepsilon(E_\gamma) & \text{Kurvenmodus, } E_\gamma \text{ im Kurvenbereich}\\
\varepsilon_\mathrm{Skalar} & \text{Skalarmodus, } \varepsilon_\mathrm{Skalar} \ne 1\\
\text{unbekannt} & \text{sonst}
\end{cases}
$$ (zf-effizienz)

Erklärung
: Die Effizienz des Spektrums (Kapitel {doc}`effizienz`), im Kurvenmodus an der
  **Linienenergie** $E_\gamma$ – nicht am Schwerpunkt wie bei Net/ε (Kapitel
  {doc}`roi`); eine eigene Linie ohne Energie nimmt den Schwerpunkt. Die
  Unsicherheit ist die des Kurvenbands (Gl. {eq}`ef-band`); hat die Kurve
  kein Band (keine Stützstelle mit σ), geht die Effizienz ohne Unsicherheit
  ein. Ein Skalar hat keine Unsicherheit; der
  Skalar 1 ohne Kurve heißt „unbekannt“ (dann nur Zählraten). Ein im Dialog
  eingetragener Wert gilt immer, auch 1, und wird je Peak gespeichert.

Umsetzung
: `plotspe/gui_modern/driver.py:efficiency_at`,
  `plotspe/gui_modern/driver.py:decay_evaluate`,
  `plotspe/core/efficiency.py:EffCurve.sigma`.

% beispiel: zf-effizienz
Beispiel
: Spektrum im Kurvenmodus mit der eigenen Kurve aus dem Kapitel
  {doc}`effizienz`: eine Linie bei 662 keV (Beispielwert) gibt
  $\varepsilon$ = 0,014795 ± 0,000192, Text `own curve at 662.00 keV`. Eine Linie
  bei 60 keV liegt außerhalb: `own curve does not cover 60.00 keV`. Ein
  Spektrum im Skalarmodus mit 1: `unknown (scalar 1, no curve)`.

## Zeitpunkte und Zeitstempel

Der Messbeginn $t_0$ ist der Zeitstempel, den der Benutzer im Dialog einträgt
(als Beginn **oder** Ende der Messung, dann $t_0 = $ Ende $- t_\mathrm{r}$),
sonst `$DATE_MEA` der Datei (Maestro schreibt dort den Beginn,
`MM/DD/YYYY HH:MM:SS`). Der eingetragene Stempel und die Zielzeit werden je
Spektrum gespeichert (Schlüssel `measurement_times`, Kapitel
{doc}`automatik`). Alle Zeiten sind die **naive Ortszeit** des Messrechners,
ohne Zeitzone: eine Sommerzeitumstellung zwischen Messung und Zielzeit wird
nicht korrigiert. Ein `.chn` mit unlesbarem Datum hat keinen Beginn – dann
muss er eingetragen werden.

Umsetzung
: `plotspe/core/decay.py:spectrum_times`, `plotspe/core/decay.py:start_from_stamp`,
  `plotspe/core/decay.py:parse_date_mea`, `plotspe/core/decay.py:seconds_between`,
  `plotspe/gui_modern/driver.py:decay_times`.

% beispiel: zf-zeitstempel
Beispiel
: `$DATE_MEA` = `11/30/2026 14:00:00` und ein eingetragenes Ende
  `2026-11-30T15:00:00` bei 3600 s Realtime meinen denselben Beginn
  `2026-11-30T14:00:00`.

:::{note}
Die Effizienz-Stützstellen aus ROIs (Kapitel {doc}`effizienz`, Gl.
{eq}`ef-punkte`) vernachlässigen den Zerfall während der Messung weiterhin
(Konvention Punkt 5). Für eine kurzlebige Kalibrierquelle wäre dort derselbe
Faktor $F$ nötig.
:::
