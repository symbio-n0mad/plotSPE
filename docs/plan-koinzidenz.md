# Plan: Gamma-Gamma-Koinzidenzen (z. B. Clover-Detektor)

**Stand:** 2026-12-24 — auf Eis gelegt; ob und wann der Plan aufgegriffen
wird, ist offen. Die Auftrags- und Etappennummern unten sind vorläufig
(inzwischen anders vergeben). Die offenen Fragen werden vor einer
Umsetzung noch einmal besprochen; Programmcode gibt es dazu nicht.

**Ziel:** Koinzidenzmatrizen laden, ansehen, Gates setzen, Untergrund
abziehen und Peaks, Koinzidenzraten und Verzweigungsverhältnisse mit
Unsicherheit auswerten.

## Entschieden

- Erst fertige Matrizen, danach Listmode-Rohdaten. Beides wird gebaut.
- Erst Koinzidenzen, danach Winkelkorrelation W(θ). Beides wird gebaut.
- Leitlinie: im Zweifel eine Funktion mehr.

## Offene Fragen (vor oder bei der Umsetzung)

1. `stats.txt`: Ist `1/FOEL` der Totzeitfaktor, also
   Livetime = Duration ÷ (1/FOEL)? Betrifft nur die Livetime in A059.
2. Gibt es Listmode-Rohdaten, und in welchem Format? (vor Etappe 16)
3. Welche Zeitfenster stecken hinter `prompt` und `bg` in einer
   `GG.root`-Datei?
4. Reicht eine relative Effizienz je Kristall, oder werden absolute
   Aktivitäten gebraucht? (vor A068)
5. Nur Clover, oder auch frei angeordnete Einzeldetektoren mit eigenen
   Winkeln? (vor Etappe 16)

## Ausgangslage (an Beispieldaten geprüft, die nicht im Repository liegen)

- Eine `GG.root`-Datei enthält sechs TH2I-Matrizen: GG (Energie gegen
  Energie) und TSC (Summenenergie gegen Einzelenergie), jeweils `prompt`,
  `bg` und `sub`.
- Bei 1 keV je Kanal haben sie 10001² oder 15001² Kanäle, also 400 bzw.
  900 MB je Matrix, wenn man sie dicht in den Speicher lädt. plotSPE soll
  auf Rechnern mit 4 GB Arbeitsspeicher nutzbar bleiben.
- `sub` = `prompt` − `bg` mit dem Faktor k = 1. Die mitgelieferten
  Textspektren (`A0.txt` … `B3.txt`, Summengates, Projektionen) liest
  plotSPE schon, aber ohne Kalibrierung (`list.cal`) und Livetime
  (`stats.txt`).
- Es fehlen: ein 2D-Datenmodell, eine 2D-Ansicht, Gates und ein Peakfit
  mit eigener Varianz.

## Etappe 12: Daten einlesen

- **A059** `core/textspec.py`: `list.cal` und `stats.txt` im selben
  Ordner erkennen. Das nützt sofort, auch ohne Matrizen.
- **A060** neu `core/matrix.py`: dünn besetzte Matrix mit Achsen, Art
  (GG/TSC, symmetrisch/asymmetrisch) und Herkunft, nur mit numpy.
- **A061** neu `core/root_th2.py`: eigener TH2-Leser, der die
  zlib-Blöcke einzeln entpackt. `uproot` würde die ganze Matrix laden
  und weitere Pakete mitbringen.

## Etappe 13: Rechnen, Kommandozeile, Automatik

- **A062** neu `core/coincidence.py`: Projektionen, Gates auf x, y und
  Summenenergie, Untergrund-Gates links und rechts.
- Varianz aus `prompt` und `bg` (P + k²·B), nicht aus der fertigen
  `sub`-Matrix. Negative Nettowerte bleiben erhalten.
- Im TSC-Summengate stammen beide Peaks aus denselben Ereignissen; sie
  zählen deshalb nicht als zwei unabhängige Messungen.
- **A063** `plotspe project` und `plotspe gate` sowie der
  Automatik-Modus „Auto coincidence gates“. Ausgabe: `.spe`, csv, xlsx.
- Warnung vor Streu-Artefakten, wenn Gate plus Peak eine bekannte Linie
  ergibt (z. B. K-40 bei 1460,8 keV). Nachweisgrenze für jedes Gate.

## Etappe 14: Fenster

- **A064** neu `gui_modern/coincidence_ui.py`: eigenes Fenster mit
  2D-Karte (logarithmische Farbskala, Zoom, Fadenkreuz) und Projektionen.
  Läuft auch ohne gnuplot.
- **A065** Gates mit der Maus ziehen, benennen und speichern
  (Config-Schlüssel `coincidence`); das Gate-Spektrum erscheint live.
- **A066** Gate-Spektrum in die Spektrenliste übernehmen, Matrixbild als
  png/pdf, Texte deutsch und englisch.

## Etappe 15: Auswertung

- **A067** `core/peaks.py`: Fit mit übergebener Varianz, optional mit
  niederenergetischem Ausläufer (Tailing).
- **A068** Koinzidenzrate und Verzweigungsverhältnis über
  Σ ε_i(E1)·ε_j(E2) aller Kristallpaare, mit Effizienzkurve je Kristall.
  Gegenprobe GG gegen TSC.
- **A069** Kaskadenliste (E1, E2, Nuklid) zum Vorschlagen von Gates.
  NucDB liefert Linien, aber keine Kaskaden.
- **A070** Handbuchkapitel mit Formeln, Kurzanleitung, Testliste.

## Etappe 16: Rohdaten und Winkel

- Listmode: Zeitspektrum, frei wählbares Koinzidenzfenster (z. B. 60 ns),
  Zufallsfenster, Add-back je Clover, Matrizen bauen. Add-back braucht
  Einzelereignisse.
- Winkelkorrelation W(θ) mit Geometriekorrektur.

## Prüfung

- Künstliche Matrizen mit bekannter Kaskade: Fläche und Unsicherheit
  müssen stimmen.
- Die mitgelieferten Textspektren müssen sich aus der Matrix kanalgenau
  reproduzieren lassen (Projektionen im Rahmen ihrer gespeicherten
  Stellen). Echte Messdaten bleiben lokal und kommen nie ins Repository.
- Speicherziel: eine 15001²-Matrix mit unter 1 GB laden.
- Je Auftrag gezielte Tests, je Etappe die volle Suite.
