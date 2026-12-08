# Kommandozeile `plotspe`

## Aufruf ohne Fenster und ohne Konfiguration

`plotspe` macht jede Aktion der Automatik (Kapitel {doc}`automatik`) zu einem
**Befehl mit eigenen Optionen** (seit A038). Anders als die Automatik braucht er
keine in *Settings › Automation at start…* gesetzte Aktion und keine
`plotConfig.json`: was zu tun ist, steht in der Kommandozeile.

```text
plotspe add a.spe b.spe -o summe
plotspe export csv a.spe --efficiency 2 --divide-livetime
plotspe rebin messungen/ --factor 4
plotspe evaluate peaks messungen/ --energies 661.7,1332.5 --format xlsx
```

Aufrufen lässt er sich auf vier Wegen, alle gleichwertig:

- `plotspe …` nach `pip install -e .[gui,mpl]` im Programmordner (die Datei
  `pyproject.toml` legt die Befehle `plotspe` und `plotspe-gui` an und holt
  NucDB v1.4.0 von GitHub mit; gnuplot kommt von Hand dazu, siehe `requirements.txt`);
- `python -m plotspe …` aus dem Programmordner, ohne Installation;
- `plotspe-cli …` im Programmpaket (`dist/plotSPE/`, neben dem Fenster
  `plotSPE`, A049; im Linux-AppImage `plotSPE-….AppImage --cli …`, A050);
- `plotspe-gui` öffnet das **Fenster** (wie `python -m plotspe.gui_modern`).

`python plotSPE.py` und das Programmpaket bleiben, wie sie waren: Dateien darauf
gezogen starten die gesetzte Automatik.

Regeln:

- **Einstellungen:** die Vorgaben des Programms. Die gespeicherte
  `plotConfig.json` wird für Einstellungen **nicht** gelesen (nur die
  Nukliddatenbank und -bibliothek dieses Rechners, wie bei der Automatik).
  `--config DATEI.json` nimmt Einstellungen, Spektrenzeilen (Farbe, Effizienz …)
  und Extras (ROIs, Kalibrierung, Nuklid-Zuordnungen, Batch-Auswertung) aus
  dieser Datei – nur für diesen Lauf, gespeichert wird nichts. `--set
  SCHLÜSSEL=WERT` und die Optionen des Befehls gehen darüber.
- **Dieselbe Rechnung:** ein Befehl baut den Arbeitszustand aus Dateien und
  Optionen und führt **den** Automatik-Modus aus; die Dateien sind Byte für Byte
  dieselben (geprüft gegen die Goldens der Automatik).
- **Nie überschreiben:** wie in der Automatik (`_2`, `_3` … oder ein `x`).
  Jede geschriebene Datei steht danach als `Written: <Pfad>` auf der Konsole.
- **Prüfen vor dem Schreiben:** ein fehlender oder unbrauchbarer
  Pflichtparameter, eine fehlende Datei, eine Datei, die kein Spektrum ist, oder
  eine unbrauchbare `--config` – dann Meldung auf **stderr**, Exit-Code 2,
  nichts geschrieben.
- **Ohne Qt:** `plotspe`, `--help` und alle Befehle laden kein PySide6;
  matplotlib nur für `plot --engine matplotlib` oder `--format pgf`, gnuplot
  nur für `plot` mit gnuplot – fehlt gnuplot, plottet matplotlib (A057). Fehlt
  ein gebrauchtes Paket, sagt der Befehl es (Exit-Code 1).
- **Sprache:** Hilfe, Meldungen und Fehler auf Englisch oder Deutsch –
  `--lang en|de` vor dem Befehl, sonst der Schlüssel `language` der
  `--config`-Datei, sonst die Umgebungsvariable `PLOTSPE_LANG`, sonst
  Englisch (`plotspe/cli.py:language_of`). Die geschriebenen Dateien und die
  Namen der Befehle und Optionen hängen nicht davon ab.

Umsetzung
: `plotspe/cli.py:main` (Einstieg, auch `python -m plotspe`),
  `plotspe/cli.py:build_parser`, `plotspe/cli.py:run`; der Zustand
  `plotspe/automation.py:state_for_run`, der Lauf
  `plotspe/automation.py:run_mode`; die Pflichtparameter prüft
  `plotspe/cli.py:_check` mit denselben Lesern wie die Automatik
  (`plotspe/core/auto_outputs.py:rebin_factor_of` …); das Fenster
  `plotspe/cli.py:gui_main`.

## Befehle und Automatik-Modi

Jeder Modus hat genau einen Befehl (mit Schaltern für die Varianten von Add und
Subtract); die Tabelle ist `plotspe/cli.py:COMMANDS`. Was jeder Modus schreibt,
steht im Kapitel {doc}`automatik`. Alle Befehle nehmen `.spe`-, `.sep`- und
`.chn`-Dateien und Textspektren (Kapitel {doc}`ueberblick`, auch ohne Endung,
wenn ein `<name>_par` daneben liegt) und, seit A048, auch Ordner (alle Spektren
direkt darin, nach Namen; die `_par`-Dateien nicht und die eigenen HDTV-Exporte
neben ihrer Quelle nicht – Kapitel {doc}`automatik`). Jede Datei zählt
einmal, auch zweimal oder einzeln und über ihren Ordner genannt; ein `.chn`
neben seiner `.spe` derselben Messung zählt als diese `.spe` (A051).
`plot --format window` ohne Bildschirm schreibt eine PNG-Datei.

| Befehl | Automatik-Modus | Optionen |
|---|---|---|
| `plot` | `Auto plot` | `--output`, `--format` (`window`, `pdf`, `png`, `pgf`), `--engine` (`gnuplot`, `matplotlib`), `--efficiency` oder `--efficiency-preset`, `--divide-livetime` |
| `export gp` | `Auto gp-export` | `--output`, `--efficiency` oder `--efficiency-preset`, `--divide-livetime` |
| `export csv` | `Auto spe-to-csv` | `--efficiency` oder `--efficiency-preset`, `--divide-livetime` |
| `export xlsx` | `Auto to xlsx` | `--efficiency` oder `--efficiency-preset` |
| `export hdtv` | `Auto to HDTV` | – |
| `export meta` | `Auto metadata export` | `--output` |
| `convert` | `Auto spe/chn convert` | – |
| `add` | `Auto add` | `--output`, `--efficiency` oder `--efficiency-preset` |
| `add --energy-aligned` | `Auto add (energy-aligned)` | `--output`, `--efficiency` oder `--efficiency-preset` |
| `subtract` | `Auto subtract (>= 0)` | `--output`, `--efficiency` oder `--efficiency-preset` |
| `subtract --keep-negatives` | `Auto subtract (neg. allowed)` | `--output`, `--efficiency` oder `--efficiency-preset` |
| `subtract --energy-aligned` | `Auto subtract (energy-aligned, >= 0)` | `--output`, `--efficiency` oder `--efficiency-preset` |
| `subtract --energy-aligned --keep-negatives` | `Auto subtract (energy-aligned, neg. allowed)` | `--output`, `--efficiency` oder `--efficiency-preset` |
| `rebin` | `Auto rebin` | `--factor` – **Pflicht**, ganze Zahl ≥ 2 |
| `calibrate` | `Auto apply energy calibration` | `--coefficients` `K0,K1[,K2]` für alle Spektren – **Pflicht**, außer `--config` bringt `energy_cal` |
| `roi-count` | `Auto ROI count` | `--output`, `--efficiency` oder `--efficiency-preset`, `--divide-livetime` |
| `find-peaks` | `Auto find peaks` | `--fwhm` (Kanäle, Vorgabe 4), `--threshold` (σ, Vorgabe 3) |
| `evaluate peaks` | `Auto peak evaluation` | `--energies` `E1,E2,…` – **Pflicht**, außer `--config` bringt sie; `--tolerance`, `--threshold`, `--fwhm`, `--width`, `--format` (`txt`, `xlsx`) |
| `evaluate rois` | `Auto ROI evaluation` | `--fwhm`, `--width`, `--format` (`txt`, `xlsx`) |
| `decay` | `Auto decay correction` | `--target` `'JJJJ-MM-TT HH:MM:SS'` – **Pflicht**, außer `--config` bringt je Spektrum eine Zielzeit; `--efficiency-preset` |

Die Optionen setzen dieselben Schlüssel wie das Fenster: `--output` →
`outputname`, `--efficiency` → Effizienz (Divisor) **jedes** Spektrums und
`eff_var`, `--efficiency-preset NAME` → die eingebaute Kurve `NAME` als gemeinsame
Kurve (`efficiency` → `preset`, mit ihren Koeffizienten) und Kurvenmodus für
**jedes** Spektrum (eine eigene Kurve aus `--config` bleibt; nicht zusammen mit
`--efficiency`), `--divide-livetime` → `divliv_var`, `--format` (plot) →
`outputradio`, `--engine` → `plot_engine`, `--factor` → `rebin_factor`,
`--fwhm`/`--threshold` (find-peaks) → `peak_fwhm`/`peak_threshold`,
`--target` → `decay_target`, `--coefficients` → `energy_cal` je Spektrum, die
Optionen von `evaluate` → `batch_eval`. Listen werden mit Komma getrennt; ein
negatives `K0` braucht das Gleichheitszeichen: `--coefficients=-1.2,0.5`.

% beispiel: kz-befehle
Beispiel
: Die Tabelle hat 20 Zeilen – für jeden der 20 Modi von `_DISPATCH` einen
  Befehl, ohne Ausnahme.

### Für alle Befehle

| Option | Wirkung |
|---|---|
| `--config` | Einstellungen, Spektrenzeilen und Extras aus dieser `.json` (Kapitel {doc}`automatik`, Abschnitt Konfiguration) |
| `--set` | eine Einstellung `SCHLÜSSEL=WERT` aus `config2[0]` (z. B. `xlabel=Energie`, `logcheck=true`); mehrfach möglich, unbekannte Schlüssel sind ein Fehler |
| `--help` | Hilfe zum Befehl (auch `plotspe --help`) |
| `--version` | nur `plotspe --version`: die Programmversion (dieselbe wie *Help › About*) |
| `--lang` | nur vor dem Befehl: Sprache der Hilfe und der Meldungen, `en` oder `de` (Vorrang vor `language` der `--config` und `PLOTSPE_LANG`) |
| `--selftest` | nur ohne Befehl: prüft die Installation (Module, Nukliddaten, gnuplot, Qt, Übersetzungen, Kurzanleitungen, Lizenz, Konfigurationsordner) – eine Zeile je Punkt `OK`/`HINWEIS`/`FEHLT`, Exit-Code 0 oder 1; siehe unten |

Die Version steht an **einer** Stelle, `plotspe/__init__.py:__version__`; About,
`--version` und `pyproject.toml` lesen sie dort.

## Exit-Codes

| Code | Bedeutung |
|---|---|
| `0` | fertig: die Ausgaben sind geschrieben (`plot`: gezeigt oder geschrieben) |
| `1` | der Lauf ist gescheitert: Fehler beim Rechnen oder Schreiben, gnuplot oder matplotlib fehlt oder scheitert, ein Python-Paket fehlt (z. B. `nucdb`); was vorher geschrieben wurde, bleibt |
| `2` | falscher Aufruf: unbekannte Option, Pflichtparameter fehlt oder ist unbrauchbar, Eingabe fehlt oder ist kein Spektrum, `--config` unbrauchbar – nichts geschrieben |
| `3` | der Lauf hatte nichts zu schreiben (z. B. jedes Spektrum übersprungen, keine ROI mit bekanntem Nuklid) – nichts geschrieben |

Umsetzung
: `plotspe/cli.py:EXIT_CODES`; ob etwas geschrieben wurde, entscheidet der
  Vergleich der Ordner vor und nach dem Lauf (`plotspe/cli.py:_new_files`).

## Selbsttest

```text
plotspe --selftest              # im Programmpaket: plotspe-cli --selftest
                                # im AppImage: plotSPE-….AppImage --selftest
plotspe --lang de --selftest
```

prüft in einem Lauf, ohne Fenster und in wenigen Sekunden, ob alles da ist,
was das Programm braucht – eine Zeile je Punkt, `OK` oder `FEHLT` (englisch
`MISSING`), Exit-Code `0` (alles OK) oder `1`. Was optional ist und fehlt,
steht als `HINWEIS` (`NOTE`) da und zählt nicht als fehlend:

| Punkt | geprüft |
|---|---|
| Module | jedes Modul von `plotspe` und `plotSPE` lässt sich importieren |
| Nukliddaten | die NucDB-Datenbank öffnet sich; Zahl der Nuklide, Datenversion, Ort |
| gnuplot | gefunden und `gnuplot --version` antwortet (ein mitgepacktes zuerst, sonst aus dem `PATH`). Fehlt es, ein `HINWEIS` mit dem Weg zur Installation – gnuplot ist optional (A056), solange matplotlib plotten kann; ohne beide `FEHLT` |
| Übersetzungen | jede Sprache des Katalogs hat alle Texte |
| Qt-eigene Texte | `qtbase_de.qm` (OK, Abbrechen … auf Deutsch) dort, wo Qt sucht |
| Kurzanleitungen | `docs/user-guide.md` und `user-guide.de.md` (bei `pip install`: `<prefix>/share/plotspe/docs/`, über die Paket-Metadaten gefunden) |
| Lizenz | `LICENSE` beim Programm (bei `pip install`: in den Paket-Metadaten) |
| Konfiguration | Pfad der `plotConfig.json`, woher er kommt, Ordner beschreibbar |
| Qt | startet mit dem Plattform-Plugin `offscreen` |

Umsetzung
: `plotspe/selftest.py:CHECKS`; auch `python plotSPE.py --selftest` und das
  Fenster-Programm des Pakets (`plotSPE --selftest`) führen ihn aus.

Fehlt gnuplot, zeichnet bei `plot` (Einstellung `plot_engine` = gnuplot)
matplotlib an seiner Stelle – mit der Konsolenzeile „gnuplot not found —
plotting with matplotlib (gnuplot is optional)“, Exit-Code `0`; die
Einstellung selbst bleibt gnuplot (`plotspe/core/plot_engine.py:effective`,
A057). Ebenso die Automatik (*Auto plot*, Dateien auf `plotSPE` gezogen).
Nur wer ausdrücklich `--engine gnuplot` angibt, bekommt Exit-Code `1` und die
Meldung, wie man gnuplot installiert (mit dem Ausweg `--engine matplotlib`);
ebenso, wenn auch matplotlib fehlt. Alle anderen Befehle brauchen gnuplot nicht.

Fehlt LaTeX (kein `latex`, das auf `--version` antwortet; für PNG auch kein
`dvipng`), zeichnet matplotlib bei eingeschaltetem `mpl_usetex` ohne LaTeX –
mit der Konsolenzeile „LaTeX not found — matplotlib sets the text without
LaTeX (the setting stays on)“ (fehlt nur `dvipng`: „dvipng not found — …“), Exit-Code `0`, die Einstellung bleibt
(`plotspe/core/plot_engine.py:mpl_settings`, A058). So führt auch der Ausweg
`--engine matplotlib` auf einem Rechner ohne TeX zu einer Datei. Ausnahme ist
`--format pgf`: ein PGF ist LaTeX-Text, matplotlib braucht dafür das TeX-System.

## Beispiele

% beispiel: kz-addieren
Beispiel
: Zwei Spektren addieren, Ergebnis `summe.spe` im aktuellen Ordner; der zweite
  Aufruf schreibt `summex.spe` statt zu überschreiben:

  ```text
  $ plotspe add mini.spe mini3.spe -o summe
  File successfully saved as: summe.spe
  Written: …/summe.spe
  $ plotspe add mini.spe mini3.spe -o summe
  File successfully saved as: summex.spe
  Written: …/summex.spe
  ```

  Exit-Code jeweils 0.

% beispiel: kz-fehler
Beispiel
: `rebin` ohne Faktor schreibt nichts, meldet auf stderr und endet mit
  Exit-Code 2:

  ```text
  $ plotspe rebin mini.spe
  plotspe: error: no rebin factor set (setting "rebin_factor" - Spectra > Rebin… or Settings > Automation at start… store it); give --factor K
  ```

% beispiel: kz-vorgabe
Beispiel
: Die eingebaute Effizienzkurve „Danieles efficiency“ (Kapitel {doc}`effizienz`,
  Abschnitt Vorgegebene Kurven) für jedes Spektrum:
  `plotspe export csv a.spe --efficiency-preset daniele`. Ein unbekannter Name
  ist ein falscher Aufruf und schreibt nichts:

  ```text
  $ plotspe export csv mini.spe --efficiency-preset foo
  plotspe: error: --efficiency-preset: unknown efficiency preset 'foo' (known: daniele)
  ```

  Exit-Code 2.

## Einen neuen Befehl ergänzen

Ein neuer Automatik-Modus (DEVGUIDE „neue Automatik-Methode“) braucht auch einen
Befehl: eine Zeile in `plotspe/cli.py:COMMANDS`, den Unterbefehl mit seinen
Optionen in `plotspe/cli.py:build_parser`, die Optionen in
`plotspe/cli.py:_settings_of` auf die Config-Schlüssel abbilden, einen
Pflichtparameter in `plotspe/cli.py:_check` prüfen – und eine Zeile in der
Tabelle oben. Sonst schlagen `tests/test_cli_a038.py` (jeder Modus hat einen
Befehl) und `tests/test_doku_a038.py` (Tabelle = Code) fehl. Ein Modus, der
keinen Befehl bekommen soll, gehört mit Begründung in
`plotspe/cli.py:NOT_A_COMMAND`.
