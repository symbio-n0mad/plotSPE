# plotSPE — Kurzanleitung

Ein kurzer Rundgang durch das Programm. Lesezeit: etwa zehn Minuten.

## Was wohin gewandert ist (seit A027)

Das Fenster folgt jetzt dem Arbeitsablauf: **laden → ansehen → auswerten → ausgeben**.
Jede Funktion hat genau einen Platz in der Menüleiste
(*Datei · Spektren · Auswertung · Ausgabe · Ansicht · Einstellungen · Hilfe*).

| Früher | Jetzt |
|---|---|
| *Plot!* mit *Output* = interaktives Fenster | **Plot anzeigen** (Werkzeugleiste, Menü *Ausgabe*, Strg+R) — schreibt nie eine Datei |
| *Plot!* mit *Output* = PDF / PNG / PGF, Name in *Save as (no extension)* | **Plot speichern…** (Werkzeugleiste, Menü *Ausgabe*, Strg+Umschalt+S) — Name und Format im Dialog wählen |
| *Export .gp* | **Ausgabe > gnuplot-Skript speichern (.gp)** oder *Plot speichern…* als `.gp` |
| Kasten *Batch actions*, Menü *Export*: Export csv / xlsx / HDTV, ROI raw count | Knopf **Export** der Vorschau-Werkzeugleiste oder **Ausgabe > Daten exportieren** |
| Menü *Export*: Add, Subtract, Rebin, Convert, Show metadata | Menü **Spektren** (*Addieren*, *Subtrahieren*, …) |
| Menüs *ROI*, *Peaks*, *Calibration* | Menü **Auswertung** |
| *Plot > Refresh preview* | **Ansicht > Vorschau aktualisieren** (oder **↻** in der Werkzeugleiste) |
| Knopf *Advanced settings…* | **Einstellungen > Plot-Einstellungen…** (der Knopf in *Darstellung* bleibt, umbenannt), jetzt in Reitern: *Graph · Achsen · Rahmen & Ticks · Engine · Eigenes gnuplot · Nukliddaten* |
| Auswahl *Engine* in *Darstellung* | **Plot-Einstellungen > Engine**; der Titel der Vorschau nennt sie („plottet mit gnuplot“) |
| Auswahl *Automation* und ihr einmaliger Hinweis | **Einstellungen > Automatik beim Start…** (mit Erklärung, Dateiname und Ausgabe von Auto plot); ein Hinweis in der Statusleiste, solange eine gesetzt ist |
| Ausgabeziele *Output* und *Save as (no extension)* für Auto plot | **Einstellungen > Automatik beim Start…** (*Ausgabe von Auto plot*, *Dateiname*) |
| *File > Save settings to plotConfig.json* | **Datei > Konfiguration > Als Standard speichern (plotConfig.json)** |
| *File > Add spectrum… / Load session…* | **Datei > Spektren hinzufügen… / Sitzung öffnen…** |
| *Efficiency for new spectra* in *Darstellung* | Kasten **Auswertung** unter *Darstellung* |
<!-- /moved -->

## Was plotSPE ist

plotSPE plottet und verarbeitet Gammaspektren: Maestro/GammaVision-Dateien `.spe`
(ASCII) und ORTEC-Dateien `.chn` (binär). Es zeichnet sie mit **gnuplot**
(Vorgabe) oder **matplotlib** (für `.pgf`/LaTeX), zeigt eine Live-Vorschau mit
einem Marker wie in Maestro, wertet ROIs und Peaks aus, kalibriert Energie und
Effizienz, korrigiert den Zerfall und exportiert nach csv, xlsx, HDTV und als
gnuplot-Skript. Jede Aktion kann auch ohne Fenster laufen („Automatik“).

gnuplot ist optional: ist es da, zeichnet es die Live-Vorschau und die
Plots der gnuplot-Engine (der Vorgabe). Dafür installieren Sie es (im
`PATH`; die Programmpakete enthalten es nicht). Ohne gnuplot **zeichnet
matplotlib alles**: die Live-Vorschau (mit Marker, Mausrad-Zoom, ROI-Klick
und Vollbild wie gewohnt), *Plot anzeigen*, *Plot speichern…*, *Auto plot*
und `plotspe plot`. Das Fenster sagt es einmal beim Start in der
Statuszeile; der Titel der Vorschau lautet dann „plottet mit matplotlib … —
gnuplot nicht gefunden“. Ihre Engine-Wahl bleibt gespeichert: ist gnuplot
installiert, plottet wieder gnuplot.
Ebenso LaTeX: Ist *LaTeX für Text* an (die Vorgabe), aber kein LaTeX
installiert, setzt matplotlib den Text ohne LaTeX und sagt es in der
Statuszeile (oder auf der Konsole); die Einstellung bleibt an. Nur ein **PGF**
braucht das TeX-System in jedem Fall.
Die Einstellungen speichert das Programm in `plotConfig.json` —
wo, zeigt *Hilfe > Über plotSPE*; `plotspe --selftest` prüft die Installation.
Dateiendungen werden in jeder Schreibweise erkannt (`.spe`, `.SPE`,
`.Spe`, `.chn`, `.json`, …). Eine Datei, die plotSPE selbst benennt (Addieren,
Subtrahieren, Rebinning, der ROI-Bericht, die Datenexporte, Auto plot), überschreibt nie
eine vorhandene: stattdessen wird ein `x` an den Namen gehängt. Wo Sie die
Datei in einem Speichern-Dialog wählen (**Plot speichern…**, **Konfiguration
speichern unter…**), fragt der Dialog, bevor er eine vorhandene Datei ersetzt.

## Spektren laden

- **+ Spektrum hinzufügen** oder **Datei > Spektren hinzufügen…** (Strg+O), oder
  **Datei > Zuletzt geöffnet**.
- **Ziehen & Ablegen** von `.spe`/`.chn`-Dateien auf den Bereich *Spektren*.
- Das Programm mit Dateien als Argumenten starten (auf das Programm ziehen).

Jede Zeile der Liste *Spektren* hat ein Häkchen zum Aktivieren, Farbe, Linienstil,
Legendentext, Effizienz (siehe unten), einen Umschalter **y1 | y2** für die zweite
y-Achse und ein Häkchen **ROI** (die ROIs dieses Spektrums einfärben, siehe *ROIs und
Peaks*). Zeilen lassen sich zum Umsortieren ziehen. Eine `.chn` wird wie eine `.spe`
benutzt; Exporte, die Dateien schreiben, legen zuerst eine `.spe` daneben an (eine
vorhandene `.spe` wird nie überschrieben).

## Die Vorschau, der Marker und die Tasten

Die *Live-Vorschau* zeichnet gnuplot — ohne gnuplot matplotlib (im gewählten
matplotlib-Stil; die eigenen gnuplot-Befehle – Reiter *Eigenes gnuplot* – wirken dort nicht, und eine
Achse ohne gesetzten Bereich hat den kleinen Rand von matplotlib statt der
runden Tick-Werte von gnuplot; wie bei gnuplot nennt die Legende nur Spektren mit
eigenem Legendentext). Hineingezoomt (ein x-Bereich gesetzt) skaliert die
y-Achse über die sichtbaren Daten, bei beiden Engines. Mit **Auto** folgt sie
jeder Änderung (auch **Ansicht > Vorschau automatisch aktualisieren**); sonst
**↻** drücken (**Ansicht > Vorschau aktualisieren**, Strg+Umschalt+R). Der Knopf **⛶** oder **F11**
(**Ansicht > Vorschau im Vollbild**) zeigt die Vorschau im Vollbild (Esc verlässt es). Ein Klick in den
Plot setzt den **Marker**; die Tasten wirken nur auf die Vorschau, nie auf
Eingabefelder.

| Taste | Wirkung |
|---|---|
| ← / → | Marker bewegen (wird beim Halten schneller) |
| Umschalt+← / Umschalt+→ | zur vorigen / nächsten ROI springen |
| Bild↑ / Bild↓, Pos1 / Ende | Marker um 1/16 der Ansicht bewegen, zum ersten / letzten Kanal |
| ↑ / F6, ↓ / F5 | y-Maximum kleiner / größer |
| + / F8, − / F7 | x hinein / heraus zoomen |
| 5 (Ziffernblock) | Ansicht auf den Marker zentrieren |
| `*` | y automatisch skalieren |
| `/` | y logarithmisch an/aus |
| Alt+F7 | wieder das ganze Spektrum zeigen |
| Einfg oder I | eine Benutzer-ROI um den Peak am Marker anlegen |
| Entf / Rücktaste | die Benutzer-ROI am Marker löschen |
| F2 | ROI-Markiermodus: Aus → Markieren → Entmarkieren (←/→ malen oder löschen dann Kanäle) |
| F11 | Vollbild an / aus |

Das **Mausrad** über dem Plot zoomt x um den Mauszeiger; **Strg+Mausrad**
(macOS: Cmd) skaliert das y-Maximum. Die Felder *x-Bereich* / *y-Bereich* zeigen immer
das Ergebnis; leere Felder zeigen alles. y-Tasten und Strg+Mausrad wirken auf y1,
oder auf y2, solange jedes Spektrum auf y2 liegt. Ein eigenes `set xrange`/`set yrange` in
*Eigene Befehle* hat Vorrang vor den Feldern.

## Plotten

Der Kasten **Darstellung** formt den Plot: **Plotstil** (Standard, Stufen, Gefüllte
Stufen, Impulse, Überraschung, …), **Plotmodus** (Ein Plot = alle Spektren in
einem Graphen, Mehrere Plots = einer je Spektrum), **x-Achse** (Energie oder
Kanäle), die Achsenbeschriftungen und Bereiche
(`min:max`, leer = automatisch), Gitter, y logarithmisch, Durch Livetime teilen (auch für die
ROI-Tabelle und die Datenexporte) und ROI anzeigen mit seiner Farbe.

Die Werkzeugleiste über der Vorschau enthält die Ausgabe:

- **Plot anzeigen** (Strg+R oder Strg+Eingabe) öffnet den Plot in einem interaktiven
  Fenster (dem eigenen Fenster von gnuplot oder dem von matplotlib). Es schreibt nie eine Datei.
- **Plot speichern…** (Strg+Umschalt+S) fragt nach Dateiname und Format: **PDF**,
  **PNG**, **PGF** (LaTeX, immer mit matplotlib erzeugt) oder ein **gnuplot-Skript**
  (`.gp`, mit seiner Datendatei `.csv` daneben). Genau die gewählte
  Datei wird geschrieben; vorgeschlagen werden der letzte Ordner, das letzte Format und der letzte Name. Mit
  *Mehrere Plots* und gnuplot ergeben PDF/PNG eine Datei je Spektrum, benannt
  nach dem Spektrum, im gewählten Ordner.
- **Export** enthält die Datenexporte (siehe unten).

**Plot-Einstellungen…** (Knopf in *Darstellung* oder **Einstellungen > Plot-Einstellungen…**)
enthält das übrige Aussehen des Plots, in Reitern:

| Reiter | Einstellungen |
|---|---|
| Graph | Titel, x/y-Versatz je Spektrum; **Legende** (zeigen, Lage, Rahmen, Schriftgröße); **Schrift** (nur gnuplot) und **Schriftgröße**; **Linienbreite**; **Größe gespeicherter Plots** (Breite × Höhe in cm oder Zoll; PNG mit 100 Pixeln je Zoll) |
| Achsen | Sichtbarkeit und Farben der Achsenbeschriftungen, die **zweite x-Achse** (eine zweite Einheit oben: Kanäle, keV, Wellenlänge, …), die **zweite y-Achse** (eigene Spektren mit Bereich, Log-Skala, Beschriftung — oder eine Umrechnung von y1, siehe unten) |
| Rahmen & Ticks | Rahmenbreite und -farbe, Transparenz, x/y-Ticks, x logarithmisch |
| Engine | **Plot-Engine** (gnuplot, die Vorgabe, oder matplotlib) für *Plot anzeigen* und *Plot speichern…*; der **matplotlib-Stil** (*gnuplot-Look* oder *Modern*, siehe unten); die matplotlib/PGF-Einstellungen (TeX-System, LaTeX für Text, Schriftfamilie, Präambel) |
| Eigenes gnuplot | *Eigene Befehle* (unverändert und zuletzt an gnuplot geschickt, sie haben also Vorrang; ein eigenes `set encoding` weglassen) und ein Kommentar |
| Nukliddaten | die Nuklid-Datenbank (siehe *Zerfallskorrektur*) |

Leere Stilfelder behalten die Vorgabe der Engine, eine ältere Konfiguration
zeichnet also genau wie bisher. Felder, die für die gewählte Engine nicht gelten, sind
ausgegraut. **Reiter auf Standard zurücksetzen** setzt die Felder eines Reiters zurück (wirksam
mit OK). Die Live-Vorschau zeichnet gnuplot (ohne gnuplot matplotlib) und zeigt
Legende, Schriften und Linienbreite; die Größe gilt für gespeicherte Dateien.
Titel, Beschriftungen und Legendentexte erscheinen wörtlich (auch `\` und Anführungszeichen),
gnuplot-Escapes wie `\n` oder oktale Escapes wirken dort also nicht mehr;
Tief-/Hochstellung mit `_ ^ { }` wirkt weiterhin.

Ungültige Felder werden **rot**; plotSPE versucht die Aktion trotzdem.

**matplotlib-Stil** (*Plot-Einstellungen > Engine*, nur mit der
matplotlib-Engine aktiv): der *gnuplot-Look* zeichnet wie die gnuplot-Plots;
*Modern* zeichnet offene Achsen, ein helles Gitter hinter den Daten (wenn Gitter an ist),
kleine Ticks, eine Legende ohne Rahmen und die ROIs zusätzlich als helle Bänder.
Wird die Engine auf matplotlib umgestellt, ist *Modern* gewählt, solange Sie keinen Stil
gewählt haben; ein gewählter Stil bleibt, wenn Sie die Engine hin- und herschalten.
Ältere Konfigurationen behalten den gnuplot-Look. Was Sie im Reiter
*Graph* einstellen (Linienbreite, Legendenrahmen, Schriftgröße, Größe), hat Vorrang vor dem Stil;
Farben, Bereiche, Achsen, ROI-Anzeige und die LaTeX/PGF-Einstellungen wirken gleich
in beiden. Der Titel der Vorschau nennt ihn, z. B. „plottet mit matplotlib (Stil
modern)“. Eine PGF, die gespeichert wird, während gnuplot die Engine ist, behält den gnuplot-Look.

### Zweite y-Achse als Umrechnung der ersten

Die zweite y-Achse kann eigene Spektren zeigen (Umschalter **y1 | y2** je
Zeile) oder eine **Umrechnung der ersten Achse** — dieselben Höhen in einer
anderen Größe, etwa links Counts und rechts die Aktivität. Auswahl in
*Plot settings › Axes › Second y axis › Shows*:

- **Faktor und Offset:** y2 = a · y + b (a ≠ 0; ein negatives a gibt eine
  fallende Achse). Beispiel: Zählrate in 1/s auf y1, Aktivität auf y2 bei
  2 % Effizienz und 85 % Emissionswahrscheinlichkeit: a = 1/(0,02 · 0,85) =
  58,8, b = 0.
- **Formel:** eine Funktion von `y`, z. B. `7*sqrt(y)/sin(y)` — `+ - * /`,
  `^` für Potenzen, Klammern, Dezimalpunkt oder -komma, `pi`, `e` und `sqrt
  exp ln log log10 sin cos tan asin acos atan sinh cosh tanh abs` (`log` ist
  der natürliche Logarithmus). Mehr nimmt das Programm nicht an, und es führt
  nichts aus.

**Vorgaben** — ohne Formel:

- **Vorgabe Zählrate (Preset: count rate of y1):** y2 = y / t_live des ersten
  geplotteten Spektrums („Count rate [1/s]“); Faktor 1, wenn y1 schon Counts
  pro Sekunde zeigt (*Divide by livetime*).
- **Vorgabe Aktivität (Preset: activity of y1):** y2 = y / (t_live · ε · I_γ)
  **einer** Gammalinie („Activity [Bq]“ oder kBq/MBq). I_γ ist eine Zahl — in %
  oder als Bruchteil, wie neben dem Feld gewählt — oder eine Linie aus der
  Nuklid-Bibliothek (Nuklid und Linie geben auch die Energie E). ε ist eine
  Zahl oder wird aus der Effizienzkurve des ersten Spektrums bei E gelesen
  (mit Hinweis, wenn E außerhalb ihres Bereichs liegt). plotSPE erkennt, was
  y1 zeigt, und rechnet nur den Rest: keine Livetime, wenn y1 pro Sekunde ist,
  kein ε, wenn y1 an der Linie schon durch die Effizienz geteilt ist (außerhalb
  ihres Bereichs teilt eine Kurve durch das extrapolierte ε — Hinweis „ε an der
  Linie extrapoliert“; nur mit *Counts ungeteilt lassen* wird für eine Linie
  außerhalb ε angewandt, mit Hinweis). Ein I_γ unter 1 % bekommt den Hinweis „meant … %?“. Die Achse gilt nur für
  die gewählte Linie und für das erste geplottete Spektrum (Hinweis, wenn
  andere eine andere Livetime haben). Beispiel (Beispielwerte): 250 s, ε = 0,02,
  I_γ = 80 %: 1000 Counts sind 250 Bq.

Die Achse folgt y1 (Bereich und Log-Skala kommen von y1; die y2-Bereichsfelder
sind ausgegraut); alle Spektren liegen auf y1, die Umschalter y1 | y2 sind
ausgegraut — was eine Zeile eingestellt hat, bleibt für *Own spectra*
erhalten. **Automatic label** schreibt die Umrechnung als y2-Beschriftung
(z. B. „0.5·y + 3“); ohne den Haken gilt der Text *Y2 label*. Die Ticks sind
runde Werte der Umrechnung an der Höhe, zu der sie gehören; sie folgen dem
Zoom.

Eine Formel muss auf dem ganzen y-Bereich des Plots steigen oder fallen.
`7*sqrt(y)/sin(y)` tut das auf y = 1 … 3 nicht (sie fällt bis y ≈ 1,17 und
steigt dann), auf 1 … 4 hat sie bei π eine Polstelle. Die Prüfung unter dem
Feld sagt es schon beim Tippen, und der Plot entsteht ohne die zweite Achse,
mit Hinweis in der Statusleiste — dann den y-Bereich einengen (z. B.
1,2 … 3). Wo die Formel nicht definiert ist (`sqrt(y)` unter 0), gibt es
einfach keine Ticks. Richten eigene *Custom commands* die y-Achse ein
(`set yrange`, `set logscale y`, …), entfällt die Umrechnung mit Hinweis.
Einzelheiten: das Handbuch, Kapitel *Energiekalibrierung › Zweite y-Achse als
Umrechnung* und *› Vorgaben der zweiten y-Achse*.

## Daten exportieren

**Ausgabe > Daten exportieren** und der Knopf **Export** der Vorschau-Werkzeugleiste
wirken auf alle aktivierten Spektren:

- **csv** — Kanal, Energie, Counts, korrigierte Counts (UTF-8; in Excel öffnen
  über *Daten > Aus Text/CSV*).
- **xlsx-Arbeitsmappe** — eine Arbeitsmappe je Spektrum, die mit Formeln rechnet
  (in LibreOffice einmal Strg+Umschalt+F9 drücken).
- **HDTV** — einspaltiges ASCII für HDTV.
- **ROI-Bericht (Roh-Counts)** — Brutto-Counts in den in den Dateien gespeicherten ROIs.
- **Metadaten anzeigen…** (auch **Spektren > Metadaten anzeigen…**) — Kopffelder,
  ROIs, Zeiten und die Angaben des Dateisystems; *In Datei speichern…*.

Das gnuplot-Skript ist eine Plot-Datei: **Ausgabe > gnuplot-Skript speichern (.gp)**.

## Spektren verrechnen und umwandeln (Menü Spektren)

- **Addieren** — Kanal für Kanal; Live- und Echtzeit werden addiert; ROIs zusammengeführt.
- **Subtrahieren** — die anderen vom ersten (Untergrundabzug), skaliert
  auf die Messzeit; Sie wählen, ob negative Counts bleiben.
- **Addieren (energie-ausgerichtet)** / **Subtrahieren (energie-ausgerichtet)** — weitere
  Spektren werden zuerst auf das Energieraster des ersten umgerechnet. Einfaches
  Addieren/Subtrahieren warnt, wenn die Kalibrierungen verschieden sind.
- **Rebinning…** — n benachbarte Kanäle zusammenfassen, Kalibrierung umgerechnet.
- **.chn in .spe umwandeln…** / **.spe in .chn umwandeln…** — neben jede
  Datei; vorhandene Dateien werden nie überschrieben.

Ergebnisse sind neue `.spe`-Dateien, benannt nach dem Ausgabenamen (dem zuletzt in *Plot speichern…* benutzten Namen oder dem *Dateinamen* in *Einstellungen > Automatik beim Start…*); jedes Spektrum wird zuerst durch seine eigene Effizienz
geteilt (mit Effizienz 1 ändert sich nichts).

## Kalibrierung und Effizienz

**Auswertung > Energiekalibrierung…** fittet eine Energiekalibrierung (Grad
1–3) für ein Spektrum aus ROI-Schwerpunkten, Kanal/Energie-Paaren von Hand oder
Nuklid-Vorschlägen. Sie wird als Override angewendet; die Datei selbst wird nie
geändert. Kalibrierlisten lassen sich exportieren und importieren (HDTV-Format).

**Auswertung > Effizienzkurve…** fittet eine Log-Log-Effizienzkurve aus
Punkten von Hand, einer CSV-Datei oder ROI-Nettoflächen, für *dieses Spektrum* oder als
*gemeinsame* Kurve.

Jede Spektrenzeile hat einen Wert **Effizienz** und einen Umschalter **ε | ε(E)**:
Skalar (durch den Wert teilen) oder Kurve (Kanal für Kanal durch die
eigene Kurve des Spektrums teilen, sonst durch die gemeinsame). *Effizienz für neue Spektren* und
**Auf alle anwenden** setzen sie für alle Zeilen. *Durch Livetime teilen* zeigt Zählraten.

**Gemeinsame Kurve** (Kasten *Auswertung*, auch im Effizienzdialog) wählt die
gemeinsame Kurve: die gefittete oder eine eingebaute Vorgabe — **Danieles
efficiency** (Ge(Li)-Detektor, 12 Linien 121,78–1408 keV, log-log Grad 2;
außerhalb siehe unten). Wählen, *Kurve* einstellen und **Auf
alle anwenden**. Gespeichert wird sie mit ihren Koeffizienten; auf der
Kommandozeile: `--efficiency-preset daniele`.

**Außerhalb des Bereichs** (Effizienzdialog, unter der Kurvenvorschau;
Schlüssel `eff_outside`) regelt, was ein Kanal außerhalb des Energiebereichs
seiner Kurve bekommt: *ε extrapolieren (im Plot markiert)* (Standard, auch für
ältere Konfigurationen) teilt durch die über ihren Bereich fortgesetzte Kurve,
solange ε zwischen einem Zehntel des kleinsten ε der Kurve in ihrem Bereich und
dem 100-Fachen des größten bleibt, höchstens 1 (sonst bleibt der Kanal leer) — der Plot
schattiert diese Bereiche grau mit einem kleinen „ε extrapoliert“, die
Statusleiste (in der Automatik die Konsole) nennt Spektren und Bereiche, die
csv-Kopfzeile und die xlsx-Spalte „Efficiency note“ markieren die Kanäle;
*Counts ungeteilt lassen* ist das bisherige Verhalten (ein Sprung der Einheit
an der Grenze); *nicht anzeigen* zeichnet außerhalb nichts und lässt diese
Zellen leer. Ein leerer Kanal zählt in Add/Subtract und den ROI-Rohsummen 0 —
beide sagen es (Add/Subtract: wie viele Kanäle mit Counts mit 0 eingingen; der
ROI-Bericht: die leeren Kanäle je ROI, eine ROI ganz außerhalb der Kurve
ausdrücklich).

## ROIs und Peaks

Mit **ROI anzeigen** an werden die ROIs der Dateien im Plot eingefärbt, und
die Tabelle **ROI-Auswertung** listet Brutto, Untergrund, Netto, σ und Netto/ε je ROI, Ihre
Benutzer-ROIs eingeschlossen (Untergrund: linear aus den ersten/letzten 3 Kanälen).
Ein Klick auf eine Zeile hebt die ROI hervor. Ihre Benutzer-ROIs werden im gnuplot-Plot
schattiert, ob ROI anzeigen an oder aus ist (matplotlib zeichnet sie nicht).
Benutzer-ROIs entstehen mit Einfg/I, F2-Markieren oder **Auswertung > Peaks suchen
(als ROIs)**; **Auswertung > Benutzer-ROIs auf alle geladenen Spektren übertragen** (oder der
Knopf *Benutzer-ROIs → alle*) kopiert sie, **Auswertung > Benutzer-ROIs löschen
(aller Spektren)** entfernt sie.

**ROIs je Spektrum.** Das Häkchen **ROI** einer Zeile entscheidet, ob die
ROIs dieses Spektrums im Plot eingefärbt werden — z. B. nur in der Messung, nicht
im Untergrund — in der Vorschau, *Plot anzeigen*, *Plot speichern* (jedes Format)
und *Auto plot*. **ROI anzeigen** bleibt der Hauptschalter: aus, werden keine
ROIs eingefärbt. Ein Rechtsklick in die Liste *Spektren* bietet **ROIs aller
Spektren zeigen** / **ROIs aller Spektren ausblenden**. Die ROI-Auswertung listet die
ROIs eines ausgeschalteten Spektrums weiterhin, ausgegraut (die Auswertung hängt nicht
vom Einfärben ab). Der Schalter wird mit der Konfiguration und den Sitzungen gespeichert;
eine ältere Konfiguration zeigt wie bisher die ROIs jedes Spektrums.

**Auswertung > Peak am Marker fitten…** fittet Gauß-Kurve(n) um den Marker und zeigt
Schwerpunkt, Nettofläche und FWHM (Kanäle und keV).

## Zerfallskorrektur

**Auswertung > Aktivität / Zählrate zum Zeitpunkt…** (Strg+T), der Knopf über der
ROI-Auswertung, ein Doppelklick auf eine ROI-Zeile oder der Knopf im Peak-Fit-Dialog
öffnet den Zerfallsdialog für einen Peak. Er braucht den Zeitstempel der Messung
(aus der Datei, änderbar; Beginn oder Ende), ein Nuklid (vorgeschlagen aus der
Bibliothek, jedes Nuklid der Bibliothek oder *Benutzerdefiniert…*) und die Effizienz. Er liefert
Zählrate und Aktivität (Bq) zu Beginn, am Ende und zu jeder Zielzeit, mit
Unsicherheiten. *Speichern* legt die Zuordnung je Spektrum ab.

### Nukliddaten

Die Nuklidbibliothek (Halbwertszeiten und Gammalinien von 20 üblichen Kalibrier- und
Prüfquellen: Gammalinien ab 0,5 % je Zerfall, ohne Röntgenlinien) kommt
aus **NucDB**, der Nuklid-Datenbank, die die NucOffice-Werkzeuge teilen. Das Ergebnis
des Zerfallsdialogs, die Tooltips seiner Linienlisten und das Blatt *Info* einer
Excel-Arbeitsmappe mit Zerfallsspalten nennen die Quelle jedes Werts.

- **Einstellungen > Plot-Einstellungen… > Nuklid-Datenbank** wählt die Datenbank:
  leer (*Automatisch*) nimmt einen NucOffice-Datenordner, wenn es einen gibt, sonst die
  Datenbank, die mit plotSPE kommt; *Durchsuchen…* wählt einen anderen NucDB-Ordner
  (einen mit `manifest.json`, z. B. eine lokale Datenbank). Die Änderung
  wirkt sofort; die Statusleiste nennt die benutzte Datenbank.
- **Hilfe > Über plotSPE** zeigt die benutzte Datenbank (Ordner, Datenversion) und die
  Quellenangabe — neben Programmversion, Lizenz, gnuplot-Version und dem Ort der
  Dokumentation.
- Ist die gewählte Datenbank nicht brauchbar (falscher Ordner, neueres Format,
  beschädigte Datei), startet plotSPE trotzdem: die Statusleiste sagt warum, die Nuklid-
  Listen sind leer, und *Benutzerdefiniert…* im Zerfallsdialog funktioniert weiterhin.
- Eigene Linien oder Halbwertszeiten, die andere NucOffice-Werkzeuge in die gemeinsame
  NucDB-Benutzerdatenbank eintragen, erscheinen, wenn Sie zum plotSPE-Fenster zurückkehren.

### Nuklidbibliothek

**Auswertung > Nuklidbibliothek…** wählt, welche Nuklide plotSPE anbietet (ROI-Karte,
Zerfallsdialog, Energiekalibrierung). Die linke Liste enthält jedes NucDB-Nuklid
mit einer Halbwertszeit ab 1 s; Suche nach Name oder Element (*Co-60*,
*60Co*, *cobalt*). *Hinzufügen →* / *← Entfernen* (oder ein Doppelklick) ändern die
Bibliothek, *Auf Standard zurücksetzen* holt die 20 Nuklide zurück, die plotSPE immer hatte (eine
leere Bibliothek wird nicht angenommen).
Ein hinzugefügtes Nuklid bekommt seine Kette (z. B. Rn-222: Ra-226-Kette) oder keine. Die
Bibliothek wird in plotConfig.json gespeichert (Schlüssel *nuclide_library*) und auch
von der Automatik benutzt; eine ältere Konfiguration ohne sie nimmt die 20.

Einträge der gemeinsamen NucDB-Benutzerdatenbank sind als *eigener Eintrag* (ein Nuklid,
z. B. in ActivityPartitioner angelegt) oder *eigene Halbwertszeit* markiert. Für das gewählte
Nuklid listet der Dialog seine eigenen Linien (*Eigene Linie entfernen…*) und kann eine
eigene Halbwertszeit speichern — mit Einheit eingegeben, z. B. *1925.3(3) d*, oder als Zerfalls-
konstante (*2.9e-6 1/s*).

### Mögliche Nuklide und einen Peak zu einem Nuklid hinzufügen

Die ROI-Karte (Doppelklick auf eine ROI in der Vorschau) listet die **möglichen
Nuklide** einer kalibrierten ROI: NucDB-Linien der Bibliotheksnuklide innerhalb von
2 keV, die beste Übereinstimmung zuerst — Zerfallslinien mit ihrer Intensität, **Single-/Double-
Escape**-Peaks (z. B. 2103/1592 keV der 2614-keV-Linie von Tl-208) und die
besonderen Linien 511 keV, 1022 keV und die Pb-Röntgenlinien der Abschirmung. Der
Tooltip nennt die Quelle. Die automatische Zuordnung des Zerfallsdialogs bleibt,
wie sie war (genau eine Bibliothekslinie innerhalb von 2 keV).

**Peak zu Nuklid hinzufügen…** (Knopf in der ROI-Karte; *Peak zu Nuklid…* über
der ROI-Auswertung für die gewählte ROI) speichert einen gefundenen Peak als eigene Linie
eines Nuklids: Nuklid (zum Suchen tippen; die Liste schlägt die möglichen
Nuklide vor), Energie ± σ (aus einem Gauß-Fit der ROI, sonst ihr Schwerpunkt —
immer in keV, das Spektrum braucht also eine Energiekalibrierung: bei einem
unkalibrierten Spektrum, z. B. einer .chn ohne Kalibrierung, die mit
Energie = Kanal gezeigt wird, sagt die Karte *unkalibriert*, schlägt keine Nuklide vor und der
Knopf ist aus), Intensität in %
(optional) und eine Notiz (*plotSPE, <Spektrum>*). Geschrieben wird erst, wenn Sie
bestätigen, in die **gemeinsame** NucDB-Benutzerdatenbank: jedes NucDB-Werkzeug sieht sie,
markiert als *eigener Eintrag*. Eine zweite Linie bei derselben Energie (±1 eV) ersetzt die
erste. Eine Linie ohne Intensität wird im Zerfallsdialog nicht angeboten (er braucht
eine; der Dialog sagt das). Schreibt gerade ein anderes Programm in die Datenbank,
bittet plotSPE, es noch einmal zu versuchen.

Nukliddaten: NucDB, nach ENSDF (IAEA LiveChart of Nuclides), NUBASE2020,
AME2020 und ENDF/B-VIII.1 (NNDC). Jede Quelle hat eigene Bedingungen; unter
CC BY 4.0 steht nur der eigene Anteil von NucDB. plotSPE bringt keine eigenen
Nukliddaten mit: eine Linie nennt die Quelle, die ihre Datenbank angibt. Eine
lokale NucDB-Datenbank kann Daten einer Quelle enthalten, die nicht weitergegeben
werden darf; deren Zitat, wenn die Datenbank eines speichert, steht bei der Linie
(Tooltip, Zerfallsdialog, Excel-Export).

## Batch-Auswertung

**Auswertung > Batch-Auswertung…** wertet alle angehakten Spektren in eine
Tabelle aus:

- **Peaks bei Ziel-Energien** — die Energien (keV) auflisten; je Spektrum und
  Energie wird der nächste Peak innerhalb der Toleranz gefittet (Schwerpunkt, FWHM,
  Fitfläche) und seine Counts summiert (Brutto, Untergrund, Netto ± σ, Raten je
  Sekunde Livetime). Eine Zeile darf ihre eigene Toleranz haben; leer = die
  Toleranz für alle.
- **ROIs der Dateien** — jede in einer Datei gespeicherte ROI: Roh-Counts und die
  darin gefundenen Peaks.

Erwartete FWHM, Suchschwelle und Auswertebreite
(± FWHM) einstellen, *Text* oder *Excel* wählen, dann **Auswerten…**: wählen, wohin die
Tabelle kommt (vorgeschlagen: `batch_eval_<Datum-Zeit>` neben dem ersten Spektrum);
die Statusleiste zählt die Spektren; danach zeigt der Dialog die Zeilen und
wie viele Peaks/ROIs gefunden und nicht gefunden wurden. Die Einstellungen werden gespeichert und sind
das, was die Automatik-Modi *Auto peak evaluation* / *Auto ROI evaluation* benutzen.
Eine `.chn` ohne Energiekalibrierung wird im Peak-Modus als *uncalibrated - skipped*
gelistet (ihre Energien wären Kanalnummern); ein Spektrum, das sich nicht
lesen lässt, bekommt eine Zeile *unreadable* — der Lauf geht immer zu Ende. Die Definitionen
(Brutto, Netto, σ) stehen im Kopf der Tabelle.

## Automatik

Wählen Sie eine Aktion in **Einstellungen > Automatik beim Start…**: der Dialog erklärt
die gewählte Aktion und enthält den **Dateinamen** (ohne Endung) dessen, was die
Automatik schreibt, und die **Ausgabe von Auto plot** (interaktives Fenster, PDF, PNG,
PGF). Dann **plotSPE schließen** (das speichert die Wahl) und plotSPE mit Dateien starten:
`.spe`/`.chn`-Dateien auf das Programmsymbol ziehen. Die Aktion läuft ohne Fenster,
und das Programm endet (ein interaktiver Plot bleibt offen). Ohne Dateien gestartet,
öffnet sich plotSPE wie gewohnt. Eine mitgezogene `.json`-Konfiguration bringt ihre eigene
Aktion und Einstellungen für diesen Lauf mit; gespeichert wird nichts. Die Automatik läuft nur über
das Programm oder `python plotSPE.py`, nicht über `python -m plotspe.gui_modern`.
Solange eine Aktion gesetzt ist, zeigt die Statusleiste sie (ihr Tooltip enthält die
Erklärung; ein Klick öffnet den Dialog). Zum Abschalten *No automation* wählen und
plotSPE schließen.

Jede wichtige Aktion der Menüs kann so laufen; der Dialog listet die
Modi in Gruppen. Mit *Parameter* markierte Modi zeigen ihre Felder im Dialog
(**Parameter der Aktion**); das Fenster nimmt dieselben Werte, wenn Sie die
Aktion von Hand ausführen.

| Gruppe | Modus | Was er tut |
|---|---|---|
| | No automation | das Fenster öffnet sich wie gewohnt |
| Plot | Auto plot | plottet mit den gespeicherten Einstellungen in die *Ausgabe von Auto plot* |
| Plot | Auto gp-export | schreibt das gnuplot-Skript + Daten |
| Spektren verrechnen | Auto add | addiert die Spektren |
| Spektren verrechnen | Auto subtract (>= 0) | subtrahiert, negative Counts auf 0 gesetzt |
| Spektren verrechnen | Auto subtract (neg. allowed) | subtrahiert, negative Counts bleiben |
| Spektren verrechnen | Auto add (energy-aligned) | energie-ausgerichtetes Addieren |
| Spektren verrechnen | Auto subtract (energy-aligned, >= 0) | energie-ausgerichtetes Subtrahieren, Negative auf 0 gesetzt |
| Spektren verrechnen | Auto subtract (energy-aligned, neg. allowed) | energie-ausgerichtetes Subtrahieren, Negative bleiben |
| Spektren verrechnen | Auto rebin | jedes Spektrum umgebinnt in `<name>_rebin<faktor>.spe` daneben. *Parameter:* **Rebin-Faktor** (Pflicht; *Spektren > Rebinning…* merkt sich den letzten) |
| Umwandeln | Auto spe/chn convert | jede `.spe` → `.chn`, jede `.chn` → `.spe`, neben der Datei (Dateien und Ordner gemischt: alle `.spe`/`.chn` direkt darin) |
| Umwandeln | Auto apply energy calibration | jedes Spektrum mit einer in *Auswertung > Energiekalibrierung…* angewendeten Kalibrierung wird damit als `<name>_cal.spe` daneben geschrieben; die anderen werden genannt und übersprungen |
| Auswerten | Auto ROI count | ROI-Bericht der Roh-Counts |
| Auswerten | Auto peak evaluation | Batch-Auswertung bei den Ziel-Energien — eine Tabelle `batch_eval_<Datum-Zeit>` (siehe *Batch-Auswertung*; ein Ordner: alle Spektren darin) |
| Auswerten | Auto ROI evaluation | Batch-Auswertung der in den Dateien gespeicherten ROIs (Brutto, Netto, Raten) — eine Tabelle (ein Ordner: alle Spektren darin) |
| Auswerten | Auto find peaks | eine Peakliste `peaks_<Datum-Zeit>.txt` neben dem ersten Spektrum: Kanal, Energie und ROI jedes Peaks. *Parameter:* **Peak-Suchschwelle** (leer = 3) und **Erwartete Peak-FWHM** in Kanälen (leer = 4) — *Auswertung > Peaks suchen* nimmt sie auch |
| Auswerten | Auto decay correction | eine Tabelle `decay_<Datum-Zeit>.txt`: Zählrate und Aktivität jeder ROI mit bekanntem Nuklid (im Zerfallsdialog zugeordnet oder eindeutig) zu Beginn und zur Zielzeit. *Parameter:* **Zielzeit** `YYYY-MM-DD HH:MM:SS` — für Spektren ohne eigene Zielzeit (der Zerfallsdialog legt seine letzte hier ab) |
| Export | Auto spe-to-csv | csv-Export (mit effizienz-/zeitkorrigierten Counts) |
| Export | Auto to xlsx | xlsx-Export |
| Export | Auto to HDTV | HDTV-Export |
| Export | Auto metadata export | schreibt die Metadaten |

Fehlt ein Pflichtparameter oder ist er unbrauchbar: nichts wird geschrieben, und die
Konsole sagt warum. Kein Modus überschreibt je eine Datei (eine Nummer wird angehängt), und
jede geschriebene Datei wird ausgegeben. Die Konsole spricht die in
**Ansicht > Sprache** gewählte Sprache (die einer mitgezogenen `.json`, wenn sie eine hat; sonst
die Umgebungsvariable `PLOTSPE_LANG`; sonst Englisch); die geschriebenen Dateien
sind in jeder Sprache dieselben.

Die n-te Datei nimmt die n-te gespeicherte Spektrenzeile als Vorlage (Farbe, Legendentext,
Effizienz).

Jede Datei zählt einmal: zweimal oder einzeln und noch einmal über ihren Ordner
angegeben, wird sie an ihrer ersten Stelle verwendet (ein Subtract zieht ein
Spektrum nie von sich selbst ab); eine `.chn` neben ihrer `.spe` derselben Messung
zählt als diese `.spe`. Ohne Bildschirm (z. B. über ssh) schreibt *Auto plot* ins
Fenster stattdessen eine PNG-Datei und nennt sie. Ein unbekannter Modus tut nichts
und sagt es.

**Umwandeln.** *Auto spe/chn convert* macht aus jeder `.spe` eine `.chn` und
aus jeder `.chn` eine `.spe` — die Richtung folgt der Endung jeder Datei, also dürfen
`.spe`- und `.chn`-Dateien (und Ordner) zusammen gezogen werden. Eine vorhandene
Datei wird nie überschrieben; die Zusammenfassung listet jede Datei (was eine `.chn` nicht
aufnehmen kann, übersprungene Dateien, andere Dateien, die liegen blieben). Eine
Konfiguration mit den früheren Modi *Auto chn-to-spe* oder *Auto spe-to-chn*
läuft als dieser Modus und wird mit dem neuen Namen gespeichert.

**Batch-Auswertung.** *Auto peak evaluation* und *Auto ROI evaluation* nehmen die
Einstellungen von **Auswertung > Batch-Auswertung…** (oder den Teil `batch_eval` einer
mitgezogenen `.json`) und schreiben EINE Tabelle `batch_eval_<YYYYMMDD-HHMM>.txt`
(oder `.xlsx`) neben das erste Spektrum; ein zweiter Lauf in derselben Minute hängt
`_2`, `_3`, … an. Ihr Pfad wird ausgegeben. Ohne Ziel-Energien schreibt die Peak-
Auswertung nichts und sagt das.

## Kommandozeile

Ohne Fenster ist jede Automatik-Aktion auch ein eigener Befehl
(`plotspe` oder `python -m plotspe` im Programmordner), mit ihren
Parametern als Optionen — nichts muss in *Einstellungen > Automatik beim
Start…* gesetzt sein:

```
plotspe add a.spe b.spe -o sum
plotspe rebin measurements/ --factor 4
plotspe evaluate peaks measurements/ --energies 661.7,1332.5
```

`plotspe --help` listet die Befehle, `plotspe <Befehl> --help` ihre
Optionen. Es gelten die Vorgabe-Einstellungen des Programms (`--config datei.json` nimmt
die einer Konfiguration). Nichts wird überschrieben, jede geschriebene Datei wird
ausgegeben; ein fehlender Parameter schreibt nichts (Exit-Code 2). Hilfe, Meldungen
und Fehler gibt es auf Englisch oder Deutsch: `plotspe --lang de ...` (sonst der
Schlüssel `language` der `--config`-Datei, sonst die Umgebungsvariable
`PLOTSPE_LANG`, sonst Englisch). `plotspe-gui` öffnet dieses Fenster. Mehr:
README, Abschnitt *Command line*.

## Konfiguration und Sitzungen

Alle Einstellungen werden beim Schließen des Fensters in **`plotConfig.json`** neben dem Programm
gespeichert (atomar geschrieben; eine beschädigte Datei wird als
`plotConfig.corrupt-....json` beiseitegelegt). Löschen Sie sie, um mit den Vorgaben zu beginnen.

Es gibt drei Wege, einen Stand aufzuheben:

- **Datei > Konfiguration > Als Standard speichern (plotConfig.json)** speichert sofort,
  womit der nächste Start beginnt.
- **Datei > Konfiguration > Konfiguration speichern unter…** schreibt eine Vorlage
  `.json` (Spektren, Einstellungen, Benutzer-ROIs, Kalibrierungen, Effizienzen), ohne
  `plotConfig.json` anzufassen. **Datei > Konfiguration > Konfiguration laden…**
  oder das Ablegen einer `.json` wendet eine an; der vorige Stand wird als
  `plotConfig.previous.json` aufgehoben.
- **Datei > Sitzung speichern…** (Strg+S) / **Sitzung öffnen…** (Strg+L) legen
  benannte Momentaufnahmen in `plotConfig.json` ab.

**Ansicht** schaltet zwischen dunklem und hellem Farbschema um oder folgt dem
Betriebssystem (**Farbschema des Systems**: dunkel oder hell, wie das System eingestellt
ist, auch wenn es während des Laufs wechselt; sagt das System nichts, dunkel). Dunkel
bleibt die Vorgabe. **Ansicht > Sprache**
zwischen English und Deutsch — sofort, behalten für den nächsten Start.
Menüs, Dialoge, die Statusleiste und die Meldungen folgen; die Dateien, die plotSPE
schreibt, sind in jeder Sprache dieselben. Diese Anleitung auf Englisch:
`docs/user-guide.md`.

**Hilfe > Kurzanleitung** (F1) zeigt diese Anleitung in der Sprache des Fensters.
**Hilfe > Dokumentation** öffnet das ausführliche Handbuch (mit den Formeln) im
Browser; es wird einmal mit `python docs/handbuch/bauen.py` gebaut — bis dahin sagt
der Eintrag das.

## Dateiformate

| Format | Gelesen | Geschrieben von |
|---|---|---|
| `.spe` (Maestro ASCII) | ja | Addieren, Subtrahieren, Rebinning, .chn in .spe umwandeln |
| `.chn` (ORTEC binär) | ja | .spe in .chn umwandeln (ROIs und Presets gehen verloren) |
| `.json` (Konfiguration) | ja | Konfiguration speichern unter…, plotConfig.json |
| `.csv` | — | Daten exportieren > csv (UTF-8, ohne BOM) |
| `.xlsx` | — | Daten exportieren > xlsx-Arbeitsmappe |
| HDTV `.txt` | — | Daten exportieren > HDTV |
| `.gp` + Daten | — | Plot speichern… / gnuplot-Skript speichern (.gp) |
| `.pdf`, `.png`, `.pgf` | — | Plot speichern… |

Mehr Einzelheiten: `README.md` im Programmordner oder Repository (englisch).
