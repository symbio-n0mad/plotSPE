# Automatik und Konfiguration

## Automatik: jede wichtige Aktion ohne Fenster

plotSPE kann jede wichtige Aktion **ohne** Fenster ausführen (Grundsatz seit
A031): eine Aktion in *Settings › Automation at start…* wählen, Programm
schließen (das speichert die Einstellung), dann mit Spektren als Argumenten
starten – `python plotSPE.py a.spe b.SPE`, unter Windows die Dateien auf das
Programm ziehen. Die Aktion läuft, schreibt ihre Dateien, nennt jeden Pfad auf
der Konsole und beendet das Programm. Die Konsole spricht die Sprache des
Schlüssels `language` (aus dem mitgegebenen `.json`, sonst aus
`plotConfig.json`), ohne ihn die der Umgebungsvariablen `PLOTSPE_LANG`,
sonst Englisch (`plotspe/automation.py:console_language`); die Dateien sind
in jeder Sprache dieselben. Ohne gesetzte Aktion und ohne
Konfiguration geht dasselbe als Befehl der Kommandozeile (Kapitel
{doc}`kommandozeile`). `python -m plotspe.gui_modern` startet nie
eine Automatik. Ein mitgegebenes `.json` bringt seine eigene Aktion und seine
Einstellungen nur für diesen Lauf mit (`plotConfig.json` bleibt unberührt).

Allgemeine Regeln:

- Das n-te Datei-Argument nimmt die n-te gespeicherte Spektrenzeile als Vorlage
  (Farbe, Linie, Beschriftung, **Effizienz** mit Modus); ohne Zeile gilt die
  Effizienz für neue Spektren.
- Parameter kommen aus denselben Schlüsseln, die das Fenster speichert
  (`config2[0]`, Text; eine Zahl in einer handgeschriebenen `.json`, etwa
  `"rebin_factor": 3`, gilt wie der Text `"3"`). Fehlt ein
  **Pflicht**-Parameter oder ist er unbrauchbar, wird nichts geschrieben und
  die Konsole sagt, was fehlt. Der Dialog *Settings › Automation at start…*
  zeigt nur die Parameter des gewählten Modus, prüft beim OK aber **alle**
  ausgefüllten (auch die verborgenen der anderen Modi, die das Fenster ebenfalls
  liest) und speichert nichts, solange einer unbrauchbar ist.
- Die gemeinsame Effizienzkurve kann eine **eingebaute Vorgabe** sein (seit
  A044, Schlüssel `efficiency` → `preset`, Kapitel {doc}`effizienz`): sie gilt
  in der Automatik wie im Fenster, gerechnet wird mit den gespeicherten
  Koeffizienten. Ist die Vorgabe nicht nutzbar (unbekannter Name ohne
  gespeicherte Kurve) und braucht ein Spektrum im Kurvenmodus ohne eigene
  Kurve sie, schreiben die Modi, die durch die Effizienz teilen, **nichts** und
  die Konsole nennt den Namen und die bekannten Vorgaben
  (`plotspe/automation.py:efficiency_problem`).
- Keine Ausgabe überschreibt eine Datei: `_2`, `_3` … oder (klassische
  Ausgaben) ein angehängtes `x`.
- Ein `.chn` wird für die Aktionen, die aus Spektren Dateien machen, zuerst als
  `.spe` daneben geschrieben. Jeder Modus nimmt auch einen **Ordner** (seit
  A048; alle `.spe`/`.chn` direkt darin, nach Namen, und die Textspektren darin
  – Kapitel {doc}`ueberblick`; ihre `_par`-Dateien nicht). Subtract zieht dann
  vom ersten Spektrum (nach Namen, oder dem einzeln davor genannten) die
  übrigen ab.
- Ein Ordner gibt die **eigenen HDTV-Exporte** (`<name>-hdtv.spc`, auch
  `-hdtvx.spc` …) nicht als Spektren, solange ihre Quelle `<name>` daneben liegt:
  sie enthielten dieselbe Messung noch einmal. Die Konsole nennt jede mit
  `skipped: <Pfad> (export of <name>)` (`plotSPE.py:automation_inputs`,
  `plotspe/core/filetypes.py:own_export_source`). Einzeln genannt wird eine
  solche Datei gelesen. Platzhalter wie `*` nennen jede Datei einzeln – für
  einen Lauf über alle Spektren eines Ordners den Ordner übergeben.
- **Jede Datei zählt einmal** (A051): zweimal genannt, oder einzeln und noch
  einmal über ihren Ordner, wird sie an ihrer ersten Stelle verwendet; die
  Konsole sagt `given twice, used once: <Pfad>`. Ein Subtract zieht ein
  Spektrum also nie von sich selbst ab (`plotspe/core/filetypes.py:unique_paths`).
- Liegen in einem Ordner `X.spe` und `X.chn` mit **derselben Messung**
  (gleiche Counts, Live- und Realzeit auf 1 s gleich – die Umwandlung der einen
  in die andere oder Maestros zwei Dateien einer Messung), zählt sie einmal: als
  `X.spe` (darauf arbeiten die Exporte ohnehin, und sie trägt die ROIs). Die
  Konsole sagt `skipped: <Pfad>.chn (same measurement as X.spe)`. Mit anderen
  Counts zählen beide; die Umwandlung `Auto spe/chn convert` nimmt immer beide
  (`plotspe/core/filetypes.py:same_measurement_spe`).
- `Auto plot` mit dem Ziel **Fenster** ohne Bildschirm (Linux ohne `DISPLAY`/
  `WAYLAND_DISPLAY`, z. B. über ssh oder in einem Container, oder Qt mit
  `QT_QPA_PLATFORM=offscreen`) schreibt den Plot als **PNG** nach der Regel
  des png-Ziels (`<outputname>.png`, bei *Multiple plots* je Spektrum) und
  nennt Grund und Pfad auf der Konsole – gnuplot würde sonst ewig auf sein
  Fenster warten (A051, `plotspe/core/gnuplot_backend.py:screen_available`).
- Ein **unbekannter** Modusname (von Hand geschrieben, aus einer neueren
  Version) tut nichts und sagt es: `Unknown automation '…' — nothing done`,
  Exit-Code 1.
- Fehlt in der Konfiguration eine Einstellung (von Hand geschrieben, älter als
  der Schlüssel), nimmt der Lauf ihre Vorgabe; die Datei bleibt unverändert
  (`plotspe/automation.py:run_settings`).
- Ein Textspektrum wird wie ein `.chn` im Speicher gelesen, aber für Exporte
  **nicht** als `.spe` geschrieben: die Ausgaben heißen nach ihm
  (`Nadel (100 s).csv`).

Umsetzung
: `plotspe/automation.py:run_automation`, Zuordnung Modus → Aktion
  `plotspe/automation.py:_DISPATCH`, Parameter
  `plotspe/core/auto_outputs.py:rebin_factor_of`,
  `plotspe/core/auto_outputs.py:peak_search_of`,
  `plotspe/core/auto_outputs.py:decay_target_of`; die Soll-Liste Menü → Modus
  steht in `tests/test_automation_coverage.py`.

### Alle Modi

Gespeichert wird der **Name** des Modus (`automation_var`); `No automation`
schaltet die Automatik aus. Die alten Namen `Auto chn-to-spe` und
`Auto spe-to-chn` laufen als `Auto spe/chn convert`.

#### Plot

| Modus | Schreibt | Parameter (Schlüssel) |
|---|---|---|
| `Auto plot` | den Plot: Fenster, `<outputname>.pdf/.png/.pgf` | `outputradio`, `outputname`, `plot_engine`, alle Plot-Einstellungen |
| `Auto gp-export` | `<outputname>.gp` und Daten-`.csv` | `outputname`, Plot-Einstellungen |

#### Spektren verrechnen

| Modus | Schreibt | Parameter (Schlüssel) |
|---|---|---|
| `Auto add` | `<outputname>.spe` | `outputname`, Effizienzen |
| `Auto subtract (>= 0)` | `<outputname>.spe` (erstes minus die anderen, negative → 0) | `outputname`, Effizienzen |
| `Auto subtract (neg. allowed)` | wie oben, negative bleiben | `outputname`, Effizienzen |
| `Auto add (energy-aligned)` | `<outputname>.spe` auf dem Energiegitter des ersten | `outputname`, Effizienzen |
| `Auto subtract (energy-aligned, >= 0)` | wie oben, Subtraktion, negative → 0 | `outputname`, Effizienzen |
| `Auto subtract (energy-aligned, neg. allowed)` | wie oben, negative bleiben | `outputname`, Effizienzen |
| `Auto rebin` | `<name>_rebin<k>.spe` neben jedem Spektrum | `rebin_factor` – **Pflicht**, ganze Zahl ≥ 2 |

#### Konvertieren

| Modus | Schreibt | Parameter (Schlüssel) |
|---|---|---|
| `Auto spe/chn convert` | jedes `.spe` → `.chn`, jedes `.chn` → `.spe` | – |
| `Auto apply energy calibration` | `<name>_cal.spe` je Spektrum mit gespeicherter Kalibrierung | `energy_cal` – **Pflicht** (je Spektrum) |

#### Auswerten

| Modus | Schreibt | Parameter (Schlüssel) |
|---|---|---|
| `Auto ROI count` | `<outputname>.txt` (ROI-Rohsumme, Kapitel {doc}`zaehlraten`) | `outputname`, `divliv_var`, Effizienzen |
| `Auto peak evaluation` | `batch_eval_<Zeit>.txt/.xlsx` (Kapitel {doc}`batch_exporte`) | `batch_eval` – Zielenergien **Pflicht** |
| `Auto ROI evaluation` | `batch_eval_<Zeit>.txt/.xlsx` | `batch_eval` |
| `Auto find peaks` | `peaks_<Zeit>.txt`: Kanal, Energie, ROI ± 5 Kanäle je Peak | `peak_threshold` (leer = 3), `peak_fwhm` (leer = 4 Kanäle) |
| `Auto decay correction` | `decay_<Zeit>.txt`: je ROI mit bekanntem Nuklid Rate und Aktivität zu Beginn und zur Zielzeit (Kapitel {doc}`zerfall`) | `decay_target` – **Pflicht**, außer jedes Spektrum hat eine eigene Zielzeit |

#### Exportieren

| Modus | Schreibt | Parameter (Schlüssel) |
|---|---|---|
| `Auto spe-to-csv` | `<name>.csv` je Spektrum | Effizienzen, `divliv_var` |
| `Auto to xlsx` | `<name>.xlsx` je Spektrum | Effizienzen, Nuklid-Zuordnungen |
| `Auto to HDTV` | `<name>.spe-hdtv.spc`, `.spc_cal` (Kalibrierliste) und `.cal` (eine Zeile) je Spektrum | – |
| `Auto metadata export` | `<outputname>.txt` | `outputname` |

`<Zeit>` ist `JJJJMMTT-HHMM` des Laufs; die Dateien eines ganzen Laufs liegen
im Ordner des ersten Spektrums.

% beispiel: au-modi
Beispiel
: Die Tabelle nennt 20 Modi – genau die, die `_DISPATCH` kennt.

## Konfiguration: `plotConfig.json`

`plotConfig.json` ist die **eine** Datei, in die das Programm speichert. Sie liegt
neben dem Programm, wenn es aus dem Quellbaum oder einem portablen
Windows-Ordner läuft oder dort schon eine `plotConfig.json` liegt (und der Ordner
beschreibbar ist); sonst – Programmpaket unter Linux/macOS, AppImage,
`Program Files`, `pip install` – im Einstellungsordner des Benutzers
(`%APPDATA%\plotSPE`, `~/Library/Application Support/plotSPE`,
`$XDG_CONFIG_HOME/plotSPE` bzw. `~/.config/plotSPE`). Die Umgebungsvariable
`PLOTSPE_CONFIG` nennt eine andere Datei und hat Vorrang (Tests und Goldens
nutzen sie). Wo sie gerade liegt, zeigen *Help › About* und
`plotspe --selftest` (A049, `plotspe/core/config_location.py`). Liegt neben dem
Programm eine `plotConfig.json` in einem Ordner, der nicht beschreibbar ist,
sagen Statuszeile bzw. Konsole beim Start, dass sie nicht gelesen wird und wo
die Einstellungen jetzt liegen – bis dort zum ersten Mal gespeichert wurde
(A051); wer die alten Einstellungen mitnehmen will, kopiert die Datei dorthin. Geschrieben wird atomar (Temp-Datei, dann
ersetzen); ein unbrauchbarer Inhalt wird als `plotConfig.corrupt-<Zeit>.json`
beiseitegelegt, eine gerade gesperrte Datei nie überschrieben. Ein `.json` als
Eingabe ist eine **Vorlage**: es wird angewandt, aber nie geändert; vorher wird
der bisherige Zustand als `plotConfig.previous.json` gesichert.

Aufbau: `config1` (die Spektrenzeilen), `config2[0]` (alle Einstellungen, Text
oder Wahrheitswerte) und weitere Schlüssel auf oberster Ebene (die Extras der
modernen Oberfläche). Fehlt ein Schlüssel – eine ältere Datei –, gilt seine
Vorgabe.

Umsetzung
: Vorgaben `plotSPE.py:EXTRA_CONFIG` und `plotSPE.py:DEFAULT_CONFIG`;
  Lesen/Schreiben `plotSPE.py:save_config`,
  `plotspe/core/configfile.py:write_json_atomic`,
  `plotspe/core/configfile.py:load_for_update`; die Extras
  `plotspe/gui_modern/config_bridge.py:_MODERN_KEYS`; Zeilen und Einstellungen
  `plotspe/gui_modern/state.py:GuiState.to_config`.

### `config1`: eine Zeile je Spektrum

| Schlüssel | Bedeutung |
|---|---|
| `file_path` | Pfad des Spektrums (leer: freie Zeile) |
| `button_color` | Farbe der Kurve |
| `dropdown_value` | Linienart (`line`, …) |
| `small_text` | Beschriftung in der Legende |
| `enabled` | Zeile angehakt |
| `efficiency` | Effizienz des Spektrums: Divisor als Text (Kapitel {doc}`effizienz`) |
| `eff_mode` | `scalar` oder `curve` |
| `y_axis` | 1 oder 2 (zweite y-Achse) |
| `show_roi` | nur `false` wird geschrieben: ROIs dieser Zeile nicht einfärben |

### `config2[0]`: Einstellungen

| Gruppe | Schlüssel |
|---|---|
| Achsen, Beschriftung | `xlabel`, `x2label`, `ylabel`, `y2label`, `xrange1`, `xrange2`, `yrange1`, `yrange2`, `y2range1`, `y2range2`, `logcheck`, `logx`, `logy2`, `gridcheck`, `xtics`, `ytics`, `x2tics`, `y2tics`, `showx1`, `showy1`, `showx2`, `showy2`, `x2_unit`, `x2label_auto`, `y2_mode`, `y2_factor`, `y2_offset`, `y2_formula`, `y2label_auto`, `y2_eff_mode`, `y2_eff`, `y2_energy`, `y2_igamma_mode`, `y2_igamma`, `y2_igamma_unit`, `y2_nuclide`, `y2_line`, `y2_activity_unit` |
| Farben, Rahmen | `xcolor`, `ycolor`, `x1color`, `y1color`, `x2color`, `y2color`, `bordercolor`, `border_var`, `borderwidth`, `trans_var`, `transparency`, `roicolor`, `displayroi` |
| Plot | `plotstyle`, `plotway`, `title_var`, `key_placement`, `offset_var`, `xoffset_var`, `customcommands`, `font_family`, `font_size`, `legend_font_size`, `line_width`, `legend_show`, `legend_box`, `plot_width`, `plot_height`, `plot_size_unit` |
| Ausgabe | `outputradio`, `outputname`, `file_count` |
| Engine | `plot_engine`, `mpl_style`, `mpl_texsystem`, `mpl_usetex`, `mpl_font_family`, `mpl_rcfonts`, `mpl_preamble` |
| Rechnen | `eff_var` (Effizienz für neue Spektren), `eff_outside` (außerhalb des Bereichs einer Effizienzkurve: extrapolate, raw oder hide), `divliv_var` (durch die Livetime teilen) |
| Automatik | `automation_var`, `rebin_factor`, `peak_threshold`, `peak_fwhm`, `decay_target` |
| Sonstiges | `comment_var` (freier Kommentar) |

### Weitere Schlüssel (oberste Ebene)

| Schlüssel | Inhalt |
|---|---|
| `user_rois` | gezogene ROIs je Spektrum (Kanalpaare) |
| `energy_cal` | Kalibrier-Override je Spektrum `[k0, k1, k2]` (Kapitel {doc}`energiekalibrierung`) |
| `energy_cal_points` | die Kalibrierpunkte, aus denen der Override gefittet wurde |
| `efficiency` | gemeinsame Effizienzkurve, ihre Stützstellen, der Modus für neue Spektren und die gewählte eingebaute Vorgabe (`preset`: Name und Kurve) |
| `efficiency_curves` | die eigene Kurve je Spektrum |
| `nuclide_assignments` | Nuklid-Zuordnung je Spektrum und Peakbereich (`"lo-hi"`, `"lo-hi#k"`), ggf. mit eingetragener Effizienz (Kapitel {doc}`zerfall`) |
| `measurement_times` | eingetragener Zeitstempel (Beginn oder Ende) und letzte Zielzeit je Spektrum |
| `batch_eval` | Einstellungen der Batch-Auswertung und Ausgabeformat (Kapitel {doc}`batch_exporte`) |
| `nuclide_database` | Pfad der Nukliddatenbank (leer: die von NucDB gefundene) |
| `nuclide_library` | die Nuklide der Bibliothek |
| `language` | Sprache der Oberfläche, `en` oder `de` (fehlt: Englisch) |
| `sessions` | gespeicherte Sitzungen |
| `recent_files` | zuletzt geöffnete Dateien (höchstens 12) |
| `ui` | Fensterlage und Oberflächen-Einstellungen |

Sitzungen, zuletzt geöffnete Dateien und die Fensterlage gehören nicht zu einer
Vorlage (*File › Save configuration as…*); sie bleiben in `plotConfig.json`.

% beispiel: au-schluessel
Beispiel
: Die Tabellen nennen 9 Zeilenschlüssel, 86 Einstellungen und 14 weitere
  Schlüssel – genau die, die das Programm schreibt.
