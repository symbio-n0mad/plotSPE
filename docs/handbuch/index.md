# plotSPE – Handbuch

Dieses Handbuch beschreibt, **was plotSPE rechnet und wo es das tut**. Es
richtet sich an Anwender, die eine Zahl im Programm nachvollziehen wollen, und
an alle, die den Code pflegen. Die kurze englische Bedienhilfe im Programm
(Help → Quick guide, F1: `docs/user-guide.md`, deutsch `docs/user-guide.de.md`)
erklärt dagegen die Knöpfe. Im Programm öffnet Help → Documentation dieses
Handbuch, sobald es gebaut ist.

## So ist jede Formel aufgebaut

Jede Formel steht als nummerierte Gleichung da und hat dieselben drei Teile:

Erklärung
: was die Größen bedeuten, welche Annahmen gelten, welche Grenzfälle das
  Programm abfängt.

Umsetzung
: die Stelle im Code als `Datei:Funktion`, z. B.
  `plotspe/core/calibrate.py:fit_energy_calibration`. Die Doku-Tests
  (`tests/test_doku_a035.py`, `tests/test_doku_a036.py`,
  `tests/test_doku_a038.py`) prüfen, dass jede hier genannte Funktion
  existiert; wird sie umbenannt, schlagen sie fehl.

Beispiel
: ein Zahlenbeispiel, das mit dem Code nachgerechnet ist. Dieselben Tests rechnen
  jedes Beispiel mit den genannten Funktionen nach und vergleichen mit dem Text.

Weicht der Code von dem ab, was man physikalisch erwarten würde, beschreibt das
Handbuch den **Code** und sagt es in einem Hinweis dazu.

Zahlen stehen mit Dezimalkomma; Zeilen, die das Programm so in eine Datei
schreibt, stehen als Code mit Dezimalpunkt.

```{toctree}
:maxdepth: 2
:caption: Inhalt

ueberblick
energiekalibrierung
effizienz
rebinning
verrechnen
zaehlraten
roi
peaks
zerfall
batch_exporte
automatik
kommandozeile
```
