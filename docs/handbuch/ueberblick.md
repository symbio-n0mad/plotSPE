# Überblick

plotSPE liest Gammaspektren, stellt sie dar und rechnet mit ihnen:
Energie- und Effizienzkalibrierung, Rebinning, Addieren und Subtrahieren
ganzer Spektren, ROI- und Peak-Auswertung, Zerfallskorrektur und Exporte.
Dieses Kapitel beschreibt, wie ein Spektrum im Programm aussieht, welche Zeiten
es trägt und welche fachlichen Festlegungen überall gelten.

## Wer rechnet was

Das Programm hat drei Schichten. Gerechnet wird nur in der untersten:

| Schicht | Ort | Aufgabe |
|---|---|---|
| Kern | `plotspe/core/` | Physik, Parsen, Export – ohne Oberfläche, mit Tests |
| Treiber | `plotspe/gui_modern/driver.py` | sucht für jedes Spektrum die gültige Kalibrierung und Effizienz zusammen und ruft den Kern |
| Oberfläche, Automatik | `plotspe/gui_modern/app.py`, `plotspe/automation.py` | Knöpfe und Batch-Läufe; beide rufen dieselben Treiberfunktionen |

Wer also wissen will, *womit* gerechnet wird (welche Kalibrierung, welche
Effizienz), schaut in den Treiber; *wie* gerechnet wird, steht im Kern.

## Das Datenmodell: ein Spektrum

Eine Maestro-/GammaVision-Datei (`.spe`) ist Text in Blöcken, die mit einer
Marke beginnen: `$SPEC_ID`, `$DATE_MEA`, `$MEAS_TIM`, `$DATA` (die
Zählwerte), `$ROI`, `$ENER_FIT`, `$MCA_CAL`, `$SHAPE_CAL` usw. Eine
`.chn`-Datei (Maestro binär) wird beim Lesen im Speicher in genau diese Zeilen
übersetzt (`plotspe/core/chn.py:spe_lines`), sodass jeder Leser nur das eine
Format kennt; die einzige Lesestelle ist `plotspe/core/fsutil.py:read_text_lines`.

Ebenso ein **Textspektrum** (A045, `plotspe/core/textspec.py:spe_lines`): eine
Zahl je Zeile (Kanal 0, 1, …), Kommentare mit `#`, `!` oder `//`, mindestens
16 Kanäle – weniger nur, wenn die Kalibrierliste `<name>_cal` die Datei nennt
oder sie wie der HDTV-Export `*-hdtv.spc` heißt und eine Zeitzeile trägt
(A048: so liest sich auch der Export eines kurzen Spektrums wieder). Die Zeiten
stehen in Kommentaren `# Live time 300.000 seconds` und
`# Real time 338.210 seconds` (mit Nachkommastellen übernommen; fehlt eine der
beiden, gilt die vorhandene für beide – Totzeit 0, mit Hinweis –, fehlen beide,
0 s mit Hinweis), die
Kalibrierung in der Nachbardatei `<name>_par` (Zeile 1 `c0 c1 c2`, Zeile 2 die
Einheit `Energy [keV]`; ohne keV-Einheit unkalibriert) oder, ohne `_par`, in
der HDTV-Kalibrierliste `<name>_cal` (Zeile `<name>: c0 c1 c2`). Als Spektrum
gilt eine solche Datei nur, wenn ihr Inhalt so aussieht **und** sie ein `_par`
neben sich hat oder auf `.spc`, `.txt` oder `.asc` endet; die `_par`-Dateien
selbst sind nie Spektren (`plotspe/core/filetypes.py:is_text_spectrum`).
Ganzzahlige Zählwerte (`12.000`) werden ganze Zahlen; andere bleiben
Dezimalzahlen, Add, Subtract und Rebin runden erst ihr Ergebnis.

Gelesen wird mit `plotspe/core/spe.py:parse_file`. Das Ergebnis ist eine Liste,
deren Plätze das ganze Programm benutzt:

| Platz | Inhalt |
|---|---|
| 0, 1 | Pfad, Dateiname ohne Endung |
| 2 | Zeile nach `$MEAS_TIM`: `"<Livetime> <Realtime>"` in Sekunden |
| 3, 4 | Zeile nach `$DATA` (`"erster letzter"` Kanal), Zeilennummer dieser Zeile |
| 5 | zwei Zeilen nach `$PRESETS` |
| 6 | Zeile nach `$ENER_FIT` (lineare Kalibrierung `k0 k1`) |
| 7 | zwei Zeilen nach `$MCA_CAL` (Grad, dann `k0 k1 k2`) |
| 8 | zwei Zeilen nach `$SHAPE_CAL` |
| 9 | die Zählwerte als Text, **Platz = Kanalnummer** |
| 10, 11 | alle Zeilen vor bzw. nach dem Zählwertblock |

Kanal `c` ist also `spektrum[9][c]`. Beginnt der `$DATA`-Block nicht bei
Kanal 0 (`$DATA: 5 1023`), stehen auf den Plätzen 0 … 4 Nullen; so gilt die
Kanalnummer, auf die sich Kalibrierung und `$ROI` beziehen, für jeden Leser
gleich. Geschrieben wird ein Spektrum immer als `0 N-1`
(`plotSPE.py:save_output_file`).

Zählwerte sind ganze Zahlen; was das Programm als neues Spektrum schreibt
(Add, Subtract, Rebin), wird auf ganze Counts gerundet – mit Pythons
`round()`, also **„half to even“**: 2,5 → 2, 3,5 → 4, −1,5 → −2. Ein Beispiel
dafür steht im Kapitel {doc}`verrechnen`.

### ROIs

Der Block `$ROI` enthält die Anzahl der ROIs und dann je Zeile `"lo hi"`:
die Kanäle `lo` bis `hi` **einschließlich**. Gelesen werden sie mit
`plotspe/core/roi.py:find_roi` und zu nicht überlappenden Bereichen
zusammengefasst (`plotspe/core/roi.py:parse_and_merge_intervals`). ROIs, die
der Benutzer im Fenster zieht, liegen nicht in der Datei, sondern in der
Konfiguration (`plotspe/gui_modern/state.py:GuiState`, Schlüssel
`user_rois`).

### Kanäle: Mitte und Rand

Die Kanalnummer `c` bezeichnet die **Mitte** eines Kanals; der Kanal reicht von
`c − ½` bis `c + ½`. Die Energiekalibrierung wird an der Mitte ausgewertet,
die Ränder braucht man für Balkendarstellungen, Rebinning und das
energie-ausgerichtete Verrechnen. Die Formeln dazu stehen im Kapitel
{doc}`energiekalibrierung`.

## Livetime, Realtime und Totzeit

`$MEAS_TIM` enthält zwei Zahlen in Sekunden: die **Livetime** $t_\mathrm{l}$
(die Zeit, in der der Analysator Impulse annehmen konnte) und die **Realtime**
$t_\mathrm{r}$ (die Uhrzeit-Dauer der Messung). Maestro schreibt beide als
ganze Sekunden. Die Differenz ist die Totzeit; „Show metadata“ zeigt sie in
Prozent der Realtime:

$$
\tau = 100\,\% \cdot \frac{t_\mathrm{r} - t_\mathrm{l}}{t_\mathrm{r}}
$$ (ue-totzeit)

Erklärung
: Gerundet auf drei Nachkommastellen. Eine Realtime von 0 (eine Messung, die
  nie lief, `$MEAS_TIM: 0 0`) gibt keinen Wert („n/a“) statt einer Division
  durch 0. Ist die Livetime länger als die Realtime (eine fehlerhafte Datei),
  zeigen „Show metadata“, der Zerfallsdialog und der xlsx-Export die Totzeit
  als 0 mit einem Hinweis statt negativ (A051); die Raten rechnen weiter mit
  den angegebenen Zeiten.

Umsetzung
: `plotspe/gui_modern/driver.py:_dead_percent` (aufgerufen über
  `plotspe/gui_modern/driver.py:_dead_text` in
  `plotspe/gui_modern/driver.py:metadata`).

% beispiel: ue-totzeit
Beispiel
: Livetime 3540 s, Realtime 3600 s: $\tau = 100\,\% \cdot 60/3600$ =
  1,667 %.

Wofür welche Zeit gilt:

- **Livetime:** Zählraten (Counts je Sekunde Livetime), die Normierung beim
  Subtrahieren (Kapitel {doc}`verrechnen`), Effizienzpunkte aus ROIs
  (Kapitel {doc}`effizienz`).
- **Realtime:** die Zerfallskorrektur (Zerfall während der Messung), weil der
  Zerfall in Uhrzeit abläuft.
- Beim Addieren werden beide Zeiten summiert, beim Subtrahieren gelten die
  Zeiten des Spektrums mit der kürzesten Livetime.

## Sprache der Oberfläche

Die Oberfläche spricht Englisch (Standard) oder Deutsch: *View › Language*
(deutsch *Ansicht › Sprache*) schaltet Menüs und Hauptfenster sofort um und
merkt sich die Wahl im Konfigurationsschlüssel `language` (Kapitel
{doc}`automatik`); fehlt er, ist alles Englisch wie bisher. Alle Texte stehen
in einem Katalog, `plotspe/i18n.py:tr` mit den Sprachdateien
`plotspe/lang/en.py` und `plotspe/lang/de.py`. Die Dialoge folgen der
Sprache beim nächsten Öffnen — sie sind modal, während einer offen ist,
lässt sich die Sprache nicht umschalten —, die Standardknöpfe (OK,
Abbrechen …) übersetzt Qt selbst. Auswahllisten zeigen die Wörter der
Sprache, gespeichert wird der englische Wert (`"top right in"`, `"nobox"`);
die Namen der Automatik-Modi bleiben englisch, weil sie Config-Werte sind.
Gerechnet wird in beiden
Sprachen gleich, und was das Programm in Dateien schreibt (csv, xlsx, spe,
gnuplot-Skripte, Berichte), bleibt englisch. Statusleiste, Meldungen und
Rückfragen folgen der Sprache ebenso (A041), die Konsole der Automatik und
die Kommandozeile auch (`--lang en|de`, Umgebungsvariable `PLOTSPE_LANG`;
Kapitel {doc}`automatik` und {doc}`kommandozeile`). Die Kurzanleitung gibt es
englisch und deutsch (`docs/user-guide.md`, `docs/user-guide.de.md`). Dieses
Handbuch nennt die Menüs mit ihren englischen Namen.

## Fachliche Festlegungen

Die physikalischen Konventionen sind in `docs/CONVENTIONS.md`
festgelegt. Für die Kapitel dieses Handbuchs gelten vor allem:

- **Energiekalibrierung:** Polynom in der Kanalnummer, Grad 1 bis 3,
  gewichtet nur mit der Energie-Unsicherheit; angewendet werden höchstens
  quadratische Kalibrierungen (Kapitel {doc}`energiekalibrierung`).
- **Effizienz:** log-log-Polynom (Vorgabe Grad 4), gilt nur zwischen den
  Stützstellen. Die Effizienz gehört zum **Spektrum**: jede Zahl wird genau
  einmal durch die Effizienz ihres Spektrums geteilt (Kapitel {doc}`effizienz`).
- **Roh bleiben**, was Poisson-Statistik voraussetzt: ROI-Statistik, Peak-Fit,
  Rebin und der HDTV-Export rechnen mit unkorrigierten Counts.
- **Add/Subtract:** Zeiten summiert bzw. auf die kürzeste Livetime normiert,
  Metadaten und Kalibrierung vom ersten Spektrum; ob negative Ergebnisse einer
  Subtraktion bleiben oder 0 werden, entscheidet der Benutzer (Kapitel
  {doc}`verrechnen`).
- **Rundung:** half to even (siehe oben).
