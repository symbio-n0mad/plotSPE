# Entwickler-Leitfaden — „Wo fasse ich für Änderung X an?"

Dieser Guide ist für **dich als Alleinwarter** gedacht. Er beantwortet nicht
„wie ist alles aufgebaut" (das steht in [`CODE_MAP.md`](CODE_MAP.md)), sondern
**„ich will *diese eine Sache* ändern — wo muss ich hin und was muss ich
beachten?"**

---

## Die drei Schichten in einem Satz

```
plotspe/core/        die Rechen-Logik (Physik, Parsen, Export) — GUI-frei, getestet
plotSPE.py           Launcher + geteilte GUI-freie Helfer (Config, save_output_file)
                     + Automatik-Gate; plotspe/automation.py = Batch-Dispatch
plotspe/gui_modern/  das moderne PySide6-GUI (ruft NUR core auf, rechnet nie selbst)
```

**Faustregel:** Rechnen gehört in `core/`. Beide GUIs sind nur Knöpfe, die
`core`-Funktionen aufrufen. Wenn du eine neue *Berechnung* schreibst, kommt sie
nach `core/` (mit einem Test), und die GUIs bekommen nur den Knopf.

---

## Einrichtung: NucDB (Nukliddaten)

plotSPE braucht das Paket `nucdb` (nur Standardbibliothek, bringt die Datenbank
mit, Python ≥ 3.11). Es ist eine gewöhnliche Abhängigkeit (A046), fest auf das
Release-Tag **v1.7.1** (A061/A063) — dieselbe Zeile in `requirements.txt` und
`pyproject.toml` (`dependencies`):

```text
nucdb @ git+https://github.com/symbio-n0mad/NucDB.git@v1.7.1
```

`pip install -r requirements.txt` bzw. `pip install -e .[gui,mpl]` holt es
(dafür muss `git` da sein). **Mindestversion 1.7.1:** gegen dieses Release
ist plotSPE geprüft (`tests/test_nucdb_abhaengigkeit_a046.py` verlangt
`nucdb.__version__` ≥ dem Tag). Die Tags bis v1.4.0 enthalten noch Daten,
die nicht weitergegeben werden dürfen; ab 1.5 hat die mitgelieferte Datenbank
Linien aus ENSDF und Halbwertszeiten aus NUBASE2020. Eine lokale
NucDB-Datenbank eines Benutzers kann Daten aus Quellen enthalten, die nicht
weitergegeben werden dürfen: plotSPE nennt die Quelle, wie die Datenbank sie
angibt (`source`), und zeigt ein dort gespeichertes Zitat mit an
(`Nuclide.citation`). Ketten fragt plotSPE mit Schwelle ab
(`min_branching=CHAIN_MIN_BRANCHING`, `stable_above_s=PRACTICALLY_STABLE_S`).
Ein neueres Tag: die Zeile in beiden Dateien ändern, die NucDB-Tests laufen
lassen. **Nach dem Pull eines neuen Tags** braucht eine vorhandene Umgebung
ein Update: `pip install -r requirements.txt` (bzw. `pip install -e .[gui,mpl]`).

**Tests ohne echte Nukliddaten (A063):** Alle Tests, die Zahlen der Bibliothek
prüfen, laufen gegen die **synthetische Testdatenbank** `tests/nucdb_synthetic.py`
(erfundene, runde Werte, gekennzeichnet „synthetic test data, not evaluated
nuclear data“, Format der Spezifikation 1.6). `conftest.py` schreibt sie zu
Beginn des Laufs in einen Temp-Ordner und macht sie zur automatisch gefundenen
Datenbank (`nucdb.locate.find_database` ohne Pfad); eine Fixture setzt vor und
nach jedem Test den Datenbankpfad wieder auf „automatisch“. Eigene kleine
Datenbanken: `write_database(pfad, drop=…, change=…)`, mit `restricted=True`
eine lokale Datenbank mit Daten einer nicht weitergebbaren Quelle (Zitatfeld).
Gegen die **echte** Datenbank (`nucdb_synthetic.real_database()`: die lokale
eines Benutzers oder die des Pakets) prüfen Tests nur, was für jede Datenbank
gilt: plotSPE gibt, was die NucDB-API gibt, die Auswahlregel, Ketten mit
Schwelle. Die Tests laufen so mit jeder Datenbank und auch ganz ohne lokale.
Keine echten Zahlen in Tests, Code, Texten oder Doku — Beispiele mit runden,
erkennbar erfundenen Werten oder ausdrücklich als „Beispielwerte“;
`tools/export_public.py` lehnt eine nicht weitergebbare Quelle als Datenquelle
(Marker in jeder Schreibweise; nur die NucDB-Feldnamen der Literaturangabe und
Zeilen, die sagen, dass solche Daten nicht mitgeliefert werden, ohne sie als
Quelle zu nennen, sind erlaubt) und Dateien im Format `plotspe-nuclides-v1` ab.

**NucDB lokal:** Wer an NucDB selbst entwickelt, installiert danach dessen
Arbeitskopie an Stelle des Pakets aus dem Tag (`.venv/bin/python -m pip
install -e /pfad/zu/nc-database-editor`, nicht in die Abhängigkeitslisten schreiben);
ein erneutes `pip install -r requirements.txt` stellt das Tag wieder her.
Ob und welches `nucdb` da ist, zeigt `python -c "import nucdb;
print(nucdb.__version__)"`. PyInstaller nimmt die Daten über
`collect_data_files("nucdb")` in `packaging/plotspe.spec` mit.

---

## Die goldene Regel (bitte zuerst lesen)

Ausgaben, die **andere Programme lesen** oder **Zahlen tragen**, sind durch
**Golden-Tests** festgehalten: dieselben Eingaben liefern Byte für Byte dieselbe
Ausgabe (`.spe`/`.chn` aus Add/Subtract/Konvertierung, csv/xlsx, HDTV,
ROI-Berichte, Batch-Auswertung, die Datendatei der Plots). Die gnuplot-Skripte
selbst sind **nicht** eingefroren: `tests/test_gp_script_content.py` prüft ihren
Inhalt (jedes Spektrum geplottet, lückenlos, ROI-Stücke, Kalibrierung, Terminal
und Ausgabedatei, Achsen; das Skript läuft in gnuplot fehlerfrei; interaktiv
= Export). Nach **jeder** Änderung:

```bash
.venv/bin/python -m pytest                                 # alle Tests (inkl. Plot-Inhalt, Plot-Daten, Batch)
.venv/bin/python tools/regression/auto_goldens.py verify   # add/sub/csv/hdtv/roi/chn
```

- **Alles grün** → du hast nichts Bestehendes kaputtgemacht. Weiter.
- **Ein Golden schlägt fehl** → eine festgehaltene Ausgabe hat sich geändert.
  Ist die neue Ausgabe **korrekt** (Zahlen nachgerechnet, nichts fehlt), nimm
  das Golden neu auf (siehe unten) und begründe es in der Commit-Beschreibung mit
  einem Satz je Golden-Gruppe. Sonst: Fehler suchen, bis wieder grün. Ziel ist, dass das
  Programm korrekt arbeitet — nicht, einen alten Stand nachzubilden.

---

## Rezepte

### Ich will ein Nuklid / eine Gammalinie hinzufügen oder korrigieren
→ Die **Werte** stehen nicht mehr in plotSPE, sondern in **NucDB** (Paket
`nucdb`, A025; Vorgaben `NUCDB-SPEC.md`/`NUCDB-INTEGRATION.md` im NucDB-Projekt).
Falsche Zahlen werden dort korrigiert (neue `data_version`), nie hier.
In plotSPE steht nur die **Auswahl** in `plotspe/core/nuclides.py`: `LIBRARY`
(welche Nuklide), `CHAIN` (Kettenzugehörigkeit), `RADIATION`/`MIN_INTENSITY`
(nur γ, ab 0,5 %). Ein Nuklid aufnehmen = Name in `LIBRARY` ergänzen.
Konvention: Intensitäten pro Zerfall **des genannten Nuklids**, in Prozent.
Tests: `tests/test_nuclides.py`, `tests/test_nuclides_nucdb.py` (gegen die
synthetische Testdatenbank `tests/nucdb_synthetic.py`, siehe „Einrichtung:
NucDB“; ändert NucDB Zahlen, ändert sich an den Tests nichts). Tests öffnen die Datenbank nie mit dem
echten Overlay `~/.local/share/nucdb-user/` — `conftest.py` setzt
`nuclides.OVERLAY` auf einen Temp-Ordner; in eigenen Tests
`nucdb.NucDB(pfad, overlay=tmp_path / "ov")` oder `overlay=False`.

### Ich will die Peak-Suche / den Peak-Fit anders einstellen
→ Die **Standardwerte** stehen in **`plotspe/core/peaks.py`**
(`find_peaks(..., fwhm=4.0, threshold=3.0)`, `fit_gaussians(..., bg_degree=1)`).
Willst du sie im modernen UI **einstellbar** machen, führt der Weg über
`plotspe/gui_modern/driver.py` (`detect_peaks`, `fit_peaks_region`) zum Dialog
in `plotspe/gui_modern/peaks_ui.py`. Die Mathematik selbst (Mariscotti,
Levenberg-Marquardt) steht ausführlich kommentiert in `peaks.py`.

### Ich will eine neue Berechnung / einen neuen Export
→ Neue Funktion in ein passendes **`core/`-Modul** (oder ein neues Modul),
**mit einem Test** in `tests/`. Dann den Knopf bauen:
- klassisch: neue `def ...()` in `plotSPE.py` + `tk.Button(..., command=...)`;
- modern: neue `def _act_...()` in `plotspe/gui_modern/app.py` + eine Zeile
  `self._menu_action(exportm, "…", self._act_…)` in `_build_menu`.
Rechne **nie** in der GUI — ruf die `core`-Funktion auf.

### Ich baue eine Operation, die Counts verwendet (Effizienz je Spektrum)
→ Die Effizienz ist eine **Eigenschaft jedes Spektrums** (A004):
`SpectrumRow.efficiency` (Divisor als Text) und `SpectrumRow.eff_mode`
(`"scalar"`/`"curve"`), eigene Kurven in `GuiState.efficiency_curves`
(Schlüssel `user_roi_key(pfad)`), die gemeinsame Kurve in
`GuiState.efficiency["curve"]`. `settings["eff_var"]` und
`efficiency["mode"]` sind nur noch die Vorgabe für **neu geladene** Spektren.

- **Eine Auflösungsstelle:** `driver.resolve_efficiency(state, row)` (Skalar /
  eigene Kurve / gemeinsame Kurve / fehlend → Skalar) und
  `driver.efficiency_divisors(state, files)` → je Datei eine Zahl oder eine
  Liste je Kanal (`None` = neutral, nur mit `eff_outside` "raw";
  `efficiency.EMPTY` = kein Wert: im Plot NaN, in Add/Subtract 0, csv `nan`).
  Außerhalb des Kurvenbereichs entscheidet `core.efficiency.channel_efficiency`
  (A062: extrapoliert mit Schranke relativ zur Kurve, `plausible_bounds`:
  kleinstes ε/10 … min(1, 100·größtes ε) / raw / hide);
  `driver.efficiency_channels` liefert zusätzlich die Art je Kanal (für
  Markierung `eff_mark_spans`/`eff_mark_commands`, mpl `_draw_eff_marks`,
  Hinweis `eff_outside_note`, csv `export.efficiency_head_note`, xlsx
  `channel_efficiency_formula`). Eine neue Operation
  holt sich ihre Divisoren dort und teilt mit
  `core.spectrum_math.divide_by_efficiency` — **nie** selbst `eff_var` lesen.
- **Genau einmal teilen:** `build_data_columns` teilt; die gnuplot-Plot-Ausdrücke
  bekommen immer `1.0` (sonst Counts/ε², der Fehler des Originals).
- **Roh lassen**, was Poisson-Counts braucht (ROI-Statistik, Peak-Fit, Rebin,
  HDTV); korrigierte Werte zusätzlich ausweisen (Beispiel „Net/ε").
- **Neues Zeilenfeld?** `SpectrumRow` + `from_config`/`to_config`, Härtung in
  `configfile._row`, Tabellenspalte in `widgets.SpectrumTable`
  (`_append_widget_row` **und** `_sync_from_widgets`), Automatik
  `automation._state_from_args`.
- **Neuer Speicher je Datei?** wie `efficiency_curves`: `config_bridge`
  (`_MODERN_KEYS`, `_STORE_TYPES`, `_fill_extras`, `_extras_jsonable`,
  `load_session`), `configfile.merge_config`, und in
  `driver._PER_FILE_STORES`, damit er beim `.chn`→`.spe`-Export mitgeht.
- Tests: `tests/test_efficiency_per_spectrum.py` (Rechnung, Config, Golden-Matrix),
  `tests/test_efficiency_gui.py` (Spalte, „Apply to all", Dialog-Ziel).
- **Eingebaute Kurven (A044):** `core/efficiency_presets.py` (Tabelle `PRESETS`,
  Punkte + Koeffizienten als Konstanten). Gewählt als gemeinsame Kurve steht
  sie in `efficiency["preset"] = {"name", "curve"}` (Schlüssel **und**
  Koeffizienten; die gespeicherte Kurve gewinnt); `resolve_efficiency` nimmt
  sie vor der gefitteten gemeinsamen Kurve, Quelle `"preset"`. Neue Vorgabe:
  Eintrag in `PRESETS`, Beschreibung im Katalog (en+de), Schlüssel auch in
  `cli.EFFICIENCY_PRESETS`; Rechenprobe wie in
  `tests/test_efficiency_presets.py` (Neufit = Konstanten).
- **xlsx-Export:** die Mappe rechnet die Effizienz mit **eigenen Excel-Formeln**
  nach (`core/xlsx_export.efficiency_formula`). Ändert sich eine Regel der
  Auflösung, muss die Formel mitziehen — `tests/test_xlsx_export.py` vergleicht
  beide.
- **Rundung (bleibt so):** Add/Subtract/Rebin runden auf ganze Counts mit
  Pythons `round()`, also **„half to even"** (Banker's rounding): −1,5 → −2,
  0,5 → 0, 1,5 → 2, 2,5 → 2 — nicht „kaufmännisch". Ebenso die Reports
  (`round(x, 3)`/`round(x, 4)`, dort zusätzlich mit den üblichen
  Binär-Darstellungsfehlern). Die Goldens hängen daran
  (`tests/golden/auto/sub_ratio` zeigt −1,5 → −2 und 2,5 → 2); wer
  `math.floor(x + 0.5)` o. ä. einführt, ändert Ergebnisdateien.
  Gerundet wird **einmal, am Ende** — auch beim Subtract (A037; vorher nach
  jedem Abzug, ab drei Spektren ±1 Count daneben).
- **Subtract** nimmt Messzeiten und Metadaten des ersten Spektrums, normiert
  auf die **kürzeste Livetime** (Realtime = die des Spektrums mit der
  kürzesten Livetime) und behält **nur die ROIs des ersten Spektrums** (der
  Probe, A020); **Add** summiert die Zeiten und vereinigt die ROIs.
  Kanalweise mit verschiedener Kalibrierung: Warnung über die
  `warnings`-Liste von `combine_spectra`/`subtract_spectra_core` (A020).
- **Kalibrierung (A037):** überall dieselbe Regel, `core/energy_cal.resolve`
  (Override, eigene, Übertrag nur für Dateien ganz ohne Kalibrierung); die
  Add/Subtract-Kerne nehmen sie als `koeffs=`, der Driver holt sie mit
  `driver.calibrations_for`/`calibration_of`, die Batch-Auswertung die
  Overrides mit `driver.calibration_overrides`. Keine eigene Leseroutine für
  `$MCA_CAL`/`$ENER_FIT` mehr anlegen.

### Ich will etwas am Excel-Export ändern (A007)
→ **`plotspe/core/xlsx_export.py`** (GUI-frei; openpyxl wird erst in
`build_workbook` importiert), angebunden über `driver.xlsx_spectra` /
`driver.make_xlsx` (Kalibrierung wie der Plot, Effizienz je Spektrum, Datei- und
Benutzer-ROIs). Regeln:

- **Nur Rohdaten und Eingaben als Zahl** (Kanal, Counts, Live/Real, K0..K2,
  Effizienz, ROI-Grenzen, Randkanäle); alles Abgeleitete ist eine Formel, die auf
  Zellen oder **definierte Namen** der Mappe verweist. Excel-Namen dürfen nicht wie
  Zellbezüge aussehen — daher `Cal_K1`, `Eff_B2` statt `K1`, `B2`.
  Datum/Uhrzeit (`MeasStart`, `TargetTime`, A008) sind Excel-Datumswerte
  (Seriennummer in Tagen); eine Zeitdifferenz in Sekunden ist `(B-A)*86400`.
- **Funktionsvorrat klein halten** (heute IF, AND, ISNUMBER, EXP, LN, MAX, MIN,
  INT, SQRT, SUMIFS, COUNT; englische Namen, Komma). Wer eine neue Funktion
  braucht, bringt sie dem Test-Auswerter `tests/xlsx_eval.py` bei — der lehnt
  Unbekanntes ab.
- **Neue Parameter / ein neuer Block** (z. B. A008 Zerfall): auf *Parameters* mit
  `_ParamSheet.section(...)` / `.add(label, name, value, note, is_input)` unter den
  vorhandenen Abschnitten anhängen; eigene Tabellen als eigenes Blatt.
- **Keine Fehlerwerte:** Divisionen absichern wie die vorhandenen Formeln
  (`IF(LiveTime>0,…,"")`, leere ROI → `""`).
- **Speichern** nur über `save_workbook` (Temp-Datei + `os.replace`).
- Tests: `tests/test_xlsx_export.py` — Formeln auswerten, mit den Programmwerten
  vergleichen, Eingabe ändern und neu auswerten.

### Batch-Auswertung: Definitionen (A023)
→ **`plotspe/core/batch_eval.py`** (GUI-frei; Anbindung an Automatik und
Fenster: A024, siehe unten „Batch-Auswertung in Automatik und Fenster").
Schnittstelle: `EvalSettings` (Datenklasse,
`to_dict`/`from_dict` — `from_dict` ist tolerant: Unbekanntes wird ignoriert,
Ungültiges fällt auf den Default), `evaluate_files(pfade, settings)` → Liste von
`EvalRow`, `write_eval_text(rows, pfad, settings)` /
`write_eval_xlsx(rows, pfad, settings)` (nie überschreiben ohne
`overwrite=True`). Gerechnet wird **nur** mit den vorhandenen Funktionen
`find_peaks`, `fit_gaussians` (linearer Untergrund) und `analyze_roi` — eine
neue Formel gehört dorthin, nicht in `batch_eval`.

- **Brutto** `G` = Summe der Counts `lo..hi`; **Untergrund** `B` = Gerade durch
  die Mittel der `n` Randkanäle je Seite **innerhalb** `lo..hi` (Maestro,
  `roi_stats`); **Netto** `N = G − B`, nicht bei 0 abgeschnitten.
  **σ(N)** = exakte Poisson-Fortpflanzung inkl. Untergrundanteil
  (`roi_stats`-Docstring). **Fit-Fläche** = `A·σ·√(2π)` der Gauss-Kurve,
  σ aus der Kovarianzmatrix (`peaks`), skaliert mit `max(1, χ²/ndf)` — nie
  unter der Zählstatistik (A034). `converged` heißt: kleiner Schritt oder LM
  steht im Minimum (kein Schritt und kein Gauss-Newton-Schritt senkt χ² noch
  spürbar); nur ausgeschöpfte Iterationen sind „did not converge".
- **Raten** je Sekunde **Livetime** (nie Realtime): `N/LT ± σ(N)/LT`,
  `G/LT ± √G/LT`, `Fit/LT ± σ_Fit/LT`; ohne positive Livetime leer.
- **Peak-Modus:** Kandidaten = `find_peaks` (FWHM in Kanälen = erwartete FWHM
  in keV ÷ Steigung der Kalibrierung bei `E`) im Fenster `[E−tol, E+tol]` (keV
  → Kanal über die Kalibrierung der Datei, **kein** Übertrag von der vorigen
  Datei). Gewählt wird der Kandidat mit kleinster |E_gefunden − E| (Fit-Schwerpunkt,
  ohne Fit der Suchtreffer), bei Gleichstand (6 Nachkommastellen keV) das
  größere Netto. Fit über ±3 erwartete FWHM, Nachbartreffer darin gemeinsam.
  **Auswertefenster:** Schwerpunkt ± 1,5·FWHM (Fit-FWHM, ohne Fit die erwartete;
  mindestens 3 Kanäle je Seite), **dazu** die Randkanäle außen — so liegen die
  Untergrundkanäle neben dem Peak und nicht auf seinen Flanken. Liegt ein
  weiterer Treffer im Fenster **oder bis 1,5·FWHM davor/dahinter** (sein
  Ausläufer liegt dann in den Randkanälen), sagt das der Hinweis (Netto
  verzerrt, Fit-Fläche nehmen). Die Toleranz wählt den ganzzahligen Suchtreffer;
  liegt der Fit-Schwerpunkt dann doch außerhalb, bleibt der Status `ok` mit dem
  Hinweis „centroid outside tolerance“.
- **ROI-Modus:** je Datei-ROI (`parse_and_merge_intervals(find_roi)`, wie im
  Plot) die Werte von `analyze_roi` **unverändert**; je Treffer in der ROI eine
  Unterzeile mit Fit, Treffer mit überlappenden Fitfenstern gemeinsam. Ist die
  Fit-Fläche einer Unterzeile kleiner als 3σ, sagt der Hinweis „not significant“
  (bei Schwelle 3 findet die Suche gelegentlich Rauschen).
- **Status** statt Ausnahme: `ok`, `not found`, `fit failed` (ROI-Werte bleiben),
  `no calibration`, `no ROIs`, `empty ROI`, `unreadable`, `error`.
  Ein Fit gilt als gescheitert bei `PeakFitError`, ausgeschöpften Iterationen,
  nicht endlichen Werten, Schwerpunkt außerhalb des Fitfensters, Fläche ≤ 0
  oder FWHM außerhalb 0,2…5 × erwartet.
- **Formate:** Text = Zählwerte ganzzahlig (`round`, half to even), Kanäle 2,
  keV 3 Nachkommastellen, Raten 4 signifikante Stellen, Punkt als Dezimalzeichen;
  xlsx = volle Genauigkeit, die Zellformate runden nur die Anzeige. Spalten:
  `batch_eval.COLUMNS` (eine Tabelle für beide Ausgaben).
- **Defaults:** erwartete FWHM 2 keV (HPGe), Toleranz 3 keV, Schwelle 3,
  ±1,5 FWHM, 3 Randkanäle. Für NaI/LaBr die FWHM entsprechend groß setzen.
- Tests: `tests/test_batch_eval.py` (Numerik mit Poisson-Spektren fester Seeds,
  Pull-Verteilung), `tests/test_batch_eval_output.py` (Goldens
  `tests/golden/batch_eval/`, xlsx über den Zellinhalt; neu aufnehmen mit
  `PLOTSPE_CAPTURE_GOLDEN=1`).

### Batch-Auswertung in Automatik und Fenster (A024)
- **Einstellungen:** Config-Schlüssel `batch_eval` (in `config_bridge._MODERN_KEYS`)
  = `batch_eval.config_of(settings, format)` (`EvalSettings.to_dict()` plus
  `"format"`: `txt`/`xlsx`). Lesen tolerant mit `settings_from_config`
  (fehlt/unbrauchbar → Defaults aus A023, Text). Im Zustand
  `GuiState.batch_eval` (None = keiner gespeichert; dann schreibt
  `save_state` den Schlüssel auch nicht — eine ältere Config bleibt
  byte-gleich). `config_bridge.get_batch_eval`/`set_batch_eval`; eine Vorlage
  (`.json`) mit `batch_eval` setzt ihn, ohne bleibt der gespeicherte
  (`configfile.merge_config`).
- **Automatik:** „Auto peak evaluation"/„Auto ROI evaluation"
  (`automation._run_batch_eval`; der Automatik-Modus bestimmt den Modus, der
  gespeicherte ist nur die Vorgabe des Dialogs) → `batch_eval.run_batch`:
  `check_runnable` (keine Spektren, Peak-Modus ohne Energien →
  `NothingToEvaluate`, nichts geschrieben), `evaluate_files`, eine Datei
  `batch_eval_<JJJJMMTT-HHMM>.txt|.xlsx` im Ordner des ersten Spektrums
  (`unique_output_path`: `_2`, `_3` … statt überschreiben). Die Zeit kommt aus
  `batch_eval._now()` (Tests setzen sie fest). Ordner als Argument:
  `plotSPE.folder_kind` (jeder Modus, A048).
- **Fenster:** Analysis › *Batch evaluation…* = `gui_modern/batch_eval_ui.py`
  (`BatchEvalDialog`; Texte `labels.BATCH_EVAL`). Erst der Speichern-Dialog,
  dann die Auswertung mit `progress`-Rückruf (Statusleiste +
  `processEvents`, kein Thread), dann die Vorschau (`batch_eval.tally`).
- **Unkalibrierte `.chn`** (A024 Punkt 6b): `chn.has_energy_calibration(path)`
  (Kern; `driver.has_energy_calibration` ruft sie) — `load_spectrum` setzt dann
  `SpectrumData.uncalibrated` und `koeff = None`; Peak-Modus: eine Zeile je
  Spektrum mit Status `uncalibrated - skipped`, ROI-Modus: keV-Felder leer.
- Tests: `tests/test_batch_eval_automation.py` (Lauf über den Fixture-Ordner =
  Golden der direkten Kern-Ausgabe), `tests/test_batch_eval_gui.py` (Dialog
  offscreen → Config → Automatik), `tests/test_batch_eval_config.py`
  (Rundreisen).

### Ich will etwas an der zweiten y-Achse ändern (A005)
→ Jede Zeile hat `SpectrumRow.y_axis` (1/2, `config1`-Schlüssel `"y_axis"`,
gehärtet über `configfile.y_axis_of`: nur 1 oder 2, sonst 1); die Achse selbst
hat `config2`-Schlüssel `y2range1`/`y2range2`/`logy2`/`y2tics` (Defaults in
`EXTRA_CONFIG`) neben den alten `y2label`/`y2color`/`showy2`.

- **gnuplot:** `gnuplot_script.build_plotlines` hängt für `y_axis == 2`
  `axes x1y2` an Kurve **und** ROI-Überlagerungen; `build_setup_commands`
  bekommt `y2axis=driver.uses_y2(state)` und gibt den y2-Block
  (`y2_axis_commands`) **nur** dann aus. Ohne y2-Spektrum darf sich kein
  Zeichen ändern (Goldens; `tests/test_second_y_axis.py` prüft alle 12
  Matrix-Konfigurationen mit abweichenden y2-Einstellungen).
- **Multiple plots (A013):** vor jedem Teilplot schickt `build_gp_commands`
  `subplot_y_axis_commands` (über `driver._subplot_y_axes`): die Achse des
  Spektrums wie im Setup, die leere andere ohne Tics und Log-Skala (sonst
  warnt gnuplot, und gnuplot 6.0.2 hängt bei einer leeren Log-Achse mit nur
  einer festen Grenze). Eine leere Achse mit zwei festen Grenzen bleibt
  sichtbar; richten die Custom commands eine y-Achse selbst ein
  (`custom_sets_y_axes`: Zeichenketten und Kommentare zählen nicht, nur
  y-Formen, `nolog…` ja), bleibt alles wie vorher. *Single plot* ist davon
  nicht berührt (`tests/test_subplot_y_axes.py`).
- **Alle Spektren auf y2 (A015):** `build_setup_commands(y1axis=False)`
  (über `driver.all_on_y2`) schaltet die leere y1-Achse schon im Setup ab
  (`unset ytics`, `unset logscale y`, kein `set ytics nomirror`) — außer bei
  zwei festen y-Grenzen (`_fixed_range`, auch gnuplot-Ausdrücke). Gilt für
  Single (= Vorschau) und Multiple; die Custom commands kommen danach und
  gewinnen bei Schrift, Drehung usw. weiter — einen y1-**Bereich**, den nur
  die Custom commands setzen, zeigt das Bild bei „alle auf y2" aber nicht
  mehr (die y1-Achse ist aus; A015, so hingenommen). Sonst ändert sich in
  *Single* kein Zeichen
  (`tests/test_empty_y1_axis.py`).
- **gnuplot wird nicht fertig:** `gnuplot_script.timeout_message` nennt die
  Custom commands nur, wenn welche gesetzt sind; die Vorschau hat ihre eigene,
  kürzere Grenze (`plotting._PREVIEW_TIMEOUT_S`, 20 s), Plot!/Export 60 s.
- **Persistente interaktive gnuplot-Sitzung:** `plotting.InteractiveSession`
  schickt `Y2_RESET_COMMANDS`, wenn nach einem y2-Plot keiner mehr auf y2
  liegt — sonst blieben `set y2tics`, die Log-Skala, `ytics nomirror` stehen.
  Ebenso `range_reset_commands` (A017): war im letzten Plot eine x/y-Grenze
  gesetzt und ist jetzt ein Feld leer, kommt zuerst `set xrange [*:*]` bzw.
  `set yrange [*:*]` — `set xrange [:]` aus dem Setup (Goldens) hieße in einer
  weiterlebenden Sitzung „alte Grenze behalten".
  Was die Custom commands setzen, kann keine Reset-Liste kennen: Ändert sich
  ihr Text gegenüber dem letzten Plot, startet die Sitzung gnuplot einmal neu
  (`InteractiveSession._custom`, A018, Hinweis in der Statusleiste); bleibt er
  gleich, bleibt auch das Fenster.
- **Vorschau:** `_dark_overrides` färbt `y2tics` nur, wenn der Körper sie
  einschaltet; `PreviewMap` liest den Plotbereich aus den GPVAL-Werten und
  folgt damit dem breiteren rechten Rand von selbst (nur x).
- **matplotlib:** `mpl_backend._draw` legt y2-Serien auf `ax.twinx()`
  (`_apply_y2`), eine Legende auf der obersten Achse.
- **Oberfläche:** Umschaltknopf `widgets._AxisButton` in der Spalte
  `SpectrumTable.AXIS_COL`; Gruppe „Second y axis" im
  `PlotSettingsDialog` (Reiter Axes, A027). Die Fenster-Mindestbreite muss ≤ 1340 px bleiben
  (`tests/test_efficiency_gui.py::test_window_minimum_width_fits_1366`).

### Ich will etwas an der zweiten y-Achse als Umrechnung ändern (A059)
→ **`plotspe/core/axis_transform.py`** ist die eine Stelle, die die
Umrechnung kennt (GUI-frei). Die Einstellungen sind `config2`-Schlüssel
`y2_mode` (`"spectra"` = eigene Spektren wie A005, `"linear"`, `"formula"`;
gehärtet über `axis_transform.y2_mode_of`: unbekannt → `"spectra"`),
`y2_factor`, `y2_offset`, `y2_formula` (Texte, wie getippt; Dezimalkomma
erlaubt), `y2label_auto` (Defaults in `EXTRA_CONFIG`).

- **Kern:** `parse_formula(text)` → `Formula` (Python-`ast` mit Whitelist
  `ALLOWED_NODES`, eigener Auswerter mit numpy, nicht endliche Werte → NaN,
  nie `eval`); `scale_of(mode, factor, offset, formula)` → `Y2Scale`;
  `scale.on(lo, hi, logy)` → `Y2Axis` prüft die Monotonie auf dem y1-Bereich
  (`ok`, `problem` als `Msg`) und kehrt um (`to_y1`); `y2_tics(scale, lo, hi,
  logy)` liefert `[(y1-Höhe, Beschriftung)]` über dieselbe Tick-Regel wie die
  zweite x-Achse (`units.value_tics`, Dekaden auf log y — und linear, wenn f
  über 5 … 95 % der Höhe, wo es definiert ist, mehr als `_MANY_DECADES`
  überspannt (`_many_decades`) — nur, wenn `_grows_by_decades`); nach jeder
  Stufe `_spaced` (kein Abstand unter `_THIN_GAP`, der rundere bleibt; in
  `units` dasselbe für den gleichmäßigen Rückfall: `_spread`, `_EVEN_GAP`); bei einer Formel oder log y danach
  `_thinned` (Mindestabstand 1/16, ein Randtick weicht dem einen Wert, den er
  verdrängt hat) und `_filled`/`_fill_stretch` (jedes Stück ohne Tick breiter
  als `_FILL_GAP` = 1/3 der Höhe bekommt einen 1-2-5-Schritt, sonst Teilung am
  rundesten Mittelwert, sonst nichts). `_finished` prüft zuletzt jeden Tick
  (endlich, im Bereich, `_matches`: |f(y) − v| ≤ 1e-9·|v|, steigend, kein
  Wert doppelt) und beschriftet in einer Schreibweise je Achse (`_label`).
  `y2_tics` wirft nie und endet nach höchstens `_BUDGET_S` (0,25 s);
  `y2_tics_why` liefert zu jeder leeren Liste bei brauchbarer Achse (Fehler,
  Zeit aus, kein passender Wert, weniger als zwei Ticks auf mindestens
  `_ONE_TICK_HEIGHT` der Höhe) den Grund (`msg.core.y2.no_ticks`, bei fast
  konstantem f `msg.core.y2.too_flat`; Bereich über `range_texts`), den
  `driver.y2_conversion` je Plot als `problem` ablegt. `units.value_tics`
  begrenzt Schritte (`_MAX_STEPS`) und Dekaden (`_MAX_DECADES`, Exponent
  −323 … 308) — kein Überlauf, keine Endlosschleife.
- **Bereich je Plot:** `y2_conversion_plot_commands` setzt **immer** den
  y1-Bereich des Plots, auch ohne Ticks (Multiple: sonst bliebe der feste
  Bereich des Teilbilds davor stehen); ohne Vorhersage die Bereichsfelder.
- **Driver:** `driver.y2_conversion(state)` rechnet je Plot den y1-Bereich
  vor, den gnuplot wählen würde (`_y_curves` = die Punkte, die gnuplot je
  Plotstil liest, dann `units.axis_range`) — gegen gnuplot 6.0.2 an 1240
  Fällen gemessen (Stile, Bereiche, ROIs, Offsets, Single/Multiple, lin/log),
  `tests/test_y2_transform.py::test_the_predicted_range_is_gnuplots` prüft
  es mit echtem gnuplot. Ändert sich, wie ein Plotstil Daten zeichnet,
  muss `_y_curves` mit. Im Umrechnungsmodus liefern `uses_y2`/`all_on_y2`
  False und `_make_plotlines`/`build_plot_series` legen jede Zeile auf y1
  (`row.y_axis` bleibt). `y2_note`/`y2_rows_note` für die Statusleiste,
  `y2_status` für den Dialog.
- **gnuplot:** Setup `y2_conversion_axis_commands` (`ytics nomirror`,
  `logscale y2` wie y1), je Plot `y2_conversion_plot_commands` (fester
  y1- und y2-Bereich, `set y2tics nomirror (…)`) vor dem `plot`. Die
  interaktive Sitzung schickt danach `Y2_CONVERSION_RESET_COMMANDS`
  (`plotting.InteractiveSession._y2c_active`). Custom commands, die die
  y-Achse einrichten (`custom_sets_y_axes`, `custom_sets_autoscale`),
  schalten die Umrechnung ab.
- **matplotlib:** `mpl_backend._apply_y2conv` — Identitäts-`secondary_yaxis`
  mit einem Locator, der `y2_tics` für die aktuelle Ansicht rechnet (folgt dem
  Zoom); kein `twinx`.
- **Oberfläche:** Gruppe „Second y axis" im `PlotSettingsDialog` (Reiter
  Axes; Felder `y2mode`, `y2factor`, `y2offset`, `y2formula`, `y2auto`,
  Live-Prüfung `_check_y2` nach 250 ms); `_AxisButton.set_conversion`,
  `SpectrumTable.update_axis_buttons`.
- **Weitere Funktion in der Formel:** einen Eintrag in `FUNCTIONS`
  (`axis_transform.py`) — Name (wird in gespeicherten Formeln stehen, nie
  umbenennen), numpy-Funktion mit **einem** Argument, LaTeX für matplotlib
  (z. B. `r"\sinh"`), Text für die gnuplot-Beschriftung (nur Zeichen, die
  auch die cp1252-Pipe unter Windows kann). Parser, Fehlermeldung (die
  Liste der Namen), Beschriftung und Monotonie-Prüfung folgen von selbst.
  Dazu: den Wert in `tests/test_y2_transform.py` (`_REFERENCE`, gegen
  `math`) und die Liste im Handbuch (*Zweite y-Achse als Umrechnung*) und in
  beiden Kurzanleitungen ergänzen. Neue Konstanten: `CONSTANTS`. Eine
  Funktion mit zwei Argumenten braucht eine Regel in `_check` (bisher:
  genau eines) und in `_evaluate`.
- Tests: `tests/test_y2_transform.py` (Kern, Goldens, echte gnuplot-Läufe,
  Sitzung, Automatik), `tests/test_y2_transform_mpl.py`,
  `tests/test_y2_transform_gui.py`.

### Ich will etwas an den Vorgaben Zählrate/Aktivität der zweiten y-Achse ändern (A060)
→ Zwei weitere Werte von `y2_mode`: `"rate"` und `"activity"`
(`axis_transform.RATE`/`ACTIVITY`, in `MODES`). Beide sind ein Faktor:
`axis_transform.scale_of(mode, …, preset=…)` macht daraus ein
`Y2Scale(LINEAR, factor=k)` mit `title` (die Beschriftung, ein `Msg` —
`label()` gibt sie für beide Engines zurück). Ab da ist alles A059.

- **Rechnen:** `plotspe/core/y2_presets.py` (GUI-frei): `rate(y1, …)` und
  `activity(y1, eps, igamma, unit, …)` → `Preset(factor, unit, explain,
  notes)`; `Y1` beschreibt, was y1 zeigt (Livetime, pro Sekunde, schon durch
  ε geteilt). `igamma_of(text, unit)` (% oder Bruchteil), `efficiency_of`,
  die `*_of`-Härter der Auswahlschlüssel.
- **Aus dem State lesen:** `driver.y2_preset(state)` — erstes geplottetes
  Spektrum, `divliv_var`, `resolve_efficiency` der ersten Zeile (Divisor ≠ 1
  ⇒ y1 schon ÷ε; Kurve nach `curve_at_line(curve, E, eff_outside)` — dieselbe
  Regel wie `efficiency_divisors`: geteilt außer mit "raw" außerhalb —, ohne E
  angenommen mit Hinweis), ε aus `any_efficiency_curve` (eigene →
  Vorgabe → gemeinsame, unabhängig vom Zeilenmodus; `eval(E,
  extrapolate=True)` mit Hinweis außerhalb), I_γ und E aus
  `nuclides.find_line`. `driver.y2_scale` ruft es zuerst; Hinweise stehen in
  `y2_status` (Dialog) und `y2_preset_note` (Statusleiste, `app.py`).
- **Schlüssel** (`EXTRA_CONFIG`, gehärtet in `configfile._setting_for` über
  `_Y2_PRESET_CHOICES`): `y2_eff_mode` (`number`/`curve`), `y2_eff`,
  `y2_energy`, `y2_igamma_mode` (`number`/`library`), `y2_igamma`,
  `y2_igamma_unit` (`percent`/`fraction`), `y2_nuclide`, `y2_line` (keV),
  `y2_activity_unit` (`Bq`/`kBq`/`MBq`).
- **Dialog:** `PlotSettingsDialog._make_y2_activity`; Nuklide und Linien
  werden erst gelesen, wenn „aus der Nuklid-Bibliothek“ gewählt ist
  (`_fill_y2_library`); `_y2_probe` setzt auch die neuen Schlüssel.
- Tests: `tests/test_y2_presets.py` (Kern, Treiber, beide Engines,
  Automatik), `tests/test_y2_presets_gui.py`.

### Ich will etwas an der ROI-Anzeige je Spektrum ändern (A030)
→ Jede Zeile hat `SpectrumRow.show_roi` (`config1`-Schlüssel `"show_roi"`,
gehärtet über `configfile.show_roi_of`: fehlt/unklar = an). `to_config` schreibt
nur `"show_roi": false` — alte Configs speichern unverändert zurück.
Global `displayroi` bleibt Hauptschalter.

- **Zeichnen:** `gnuplot_script.build_plotlines` (Datei-Eintrag `show_roi`) und
  `mpl_backend._draw_series` (Reihe `show_roi`) lassen die ROI-Überlagerungen
  dieses Spektrums weg; der Treiber reicht den Haken **der Zeile** durch
  (`_make_plotlines`, `build_plot_series`), nie über einen Index.
- **ROI-Analyse:** `driver.roi_analysis` liefert `shown` (False = Datei-ROI einer
  ausgeschalteten Zeile); die Tabelle graut sie aus, die Vorschau-Klickfläche
  (`_build_roi_hit_ranges`) lässt sie weg. Nutzer-ROIs (`set object`-Rechtecke)
  hängen wie bisher an keinem der beiden Schalter.
- **Oberfläche:** Spalte `SpectrumTable.ROI_COL`, Kontextmenü der Tabelle
  (`context_menu`, Texte in `labels.TABLE`). Tests: `tests/test_roi_per_spectrum.py`.

### Ich will etwas an der zweiten x-Achse ändern / eine neue Einheit (A006)
→ **`plotspe/core/units.py`** ist die eine Stelle, die die Einheiten kennt.
Die Einstellungen sind `config2`-Schlüssel `x2_unit` (`"off"` oder ein
Einheitenschlüssel, gehärtet über `units.x2_unit_of`: unbekannt → `"off"`),
`x2tics`, `x2label_auto` (Defaults in `EXTRA_CONFIG`) neben den alten
`x2label`/`x2color`/`showx2`.

- **Neue Einheit:** einen `Unit(...)`-Eintrag in `UNITS` anhängen —
  Schlüssel (wird gespeichert, nie umbenennen), Name für die Liste,
  gnuplot-Label (enhanced text; Skriptdateien und — seit A012 — auch die
  Pipe des interaktiven Fensters sprechen UTF-8 mit `set encoding utf8`,
  `gnuplot_backend.PIPE_ENCODING`/`PIPE_SETUP`), matplotlib-Label,
  `kind` (`"linear"`: Wert = `factor·E[keV]`; `"reciprocal"`: Wert =
  `factor/E`, nur E > 0) und `factor` aus den SI-Konstanten oben im Modul.
  Mehr braucht es nicht: Liste im Dialog, Härtung, Ticks, beide Engines
  folgen. Test: den Wert für 1 keV unabhängig ausgeschrieben in
  `tests/test_units.py` (`ONE_KEV`) ergänzen.
- **Ticks:** `units.x2_tics(scale, links, rechts, logx)` liefert
  `[(x1-Position, Beschriftung)]` — runde Werte der Einheit an ihrer
  x1-Stelle. Die Engines zeichnen sie auf einer Achse, die eine **Kopie
  von x1** ist. Kein `set link x2`: in gnuplot 5.4 schaltet es die
  Autoscale-Erweiterung von x1 ab (die Primärachse würde sich ändern) und
  geht nicht mit `logscale x`. Statt dessen bekommt x2 dieselbe Skala und
  je Plot den x1-Bereich, den gnuplot zeigen wird (`units.axis_range`
  rechnet gnuplots Regel nach: linear nächstes Vielfaches des Tick-Schritts,
  log nächste Dekade; seit A010 hat jedes Spektrum alle seine Kanäle —
  `gp.m_str` füllt kürzere mit `NaN` auf, `set datafile missing NaN`
  verhindert, dass die aufgefüllten Zeilen den x-Bereich strecken).
- **Driver:** `driver.x2_axes(state)` (None = keine Einheit → kein Zeichen
  anders, Goldens), `x2_note` (Hinweis bei fehlender Kalibrierung),
  `build_gp_commands` setzt `x2_plot_commands` vor jedes `plot`,
  `build_plot_series` gibt `spec["x2"]` an matplotlib
  (`mpl_backend._apply_x2`, Identitäts-`secondary_xaxis` mit Locator).
- **Interaktives Fenster:** `plotting.InteractiveSession` schickt nach jedem
  Plot mit zweiter x-Einheit `X2_RESET_COMMANDS`.
- **Oberfläche:** Gruppe „Second x axis" im `PlotSettingsDialog` (Reiter Axes, A027).
- Tests: `tests/test_units.py`, `tests/test_second_x_axis.py` (Config,
  Goldens, echte gnuplot-Läufe), `tests/test_second_x_axis_mpl.py`,
  `tests/test_second_x_axis_gui.py`.

### Ich will etwas an der Zerfallsrechnung ändern (A008)
→ **`plotspe/core/decay.py`** (GUI-frei, nur `math`/`datetime`): Formeln und
Herleitung im Modul-Docstring, `decay_correct` (Beginn/Ende/Ziel),
`rate_at`/`activity` mit σ, `spectrum_times` (Beginn aus Benutzer-Zeitstempel
oder `$DATE_MEA`), die Speicherformen `clean_assignment` /
`clean_measurement_time`. Die automatische Zuordnung steht in
`core/nuclides.assign_line` (±2 keV, eindeutig = genau eine Linie).

- **Driver:** `decay_times`, `efficiency_at` (A004-Effizienz bei der
  Linienenergie; `None` = unbekannt), `decay_line`, `decay_evaluate`;
  `_xlsx_decay` für die Mappe.
- **Speicher:** `GuiState.nuclide_assignments` (je `user_roi_key` → je
  Bereich `"lo-hi"`/`"lo-hi#k"`) und `measurement_times` (je Spektrum
  `stamp`/`is_end`/`target`), Kette wie bei `efficiency_curves`
  (`_MODERN_KEYS`, `_STORE_TYPES`, `_fill_extras`, `_extras_jsonable`,
  `load_session`, `merge_config`, Härtung in `configfile`,
  `driver._PER_FILE_STORES`, Automatik); geschrieben mit
  `config_bridge.set_decay` (ein Vorgang).
- **Dialog:** `plotspe/gui_modern/decay_ui.py` (`DecayDialog`), Einstiege in
  `app.py` (`_act_decay`, `_open_decay`, `_decay_area_from_roi/_fit`).
- **Excel:** `xlsx_export._DECAY_COLUMNS` (W..AG) und der Abschnitt
  *Decay correction* auf *Parameters* — nur mit Zuordnung; ohne bleibt die Mappe
  zellgleich (Test). Excel hat kein `EXPM1`: der Messfaktor nimmt für
  λ·t_r ≤ 1e-4 die Reihe.
- Tests: `tests/test_decay.py` (Formeln von Hand, Grenzfälle, σ gegen
  Differenzenquotienten), `test_nuclide_assignment.py`,
  `test_decay_store.py`, `test_decay_gui.py`, `test_xlsx_decay.py`.

### Ich will etwas an der Nuklidbibliothek / Peak-Identifikation ändern (A026)
→ GUI-frei in **`plotspe/core/nuclides.py`**: die Einstellung (`set_library`,
`library_names`, `normalize_library`; Vorgabe `DEFAULT_LIBRARY` = die 20 aus
A025), Kette neuer Nuklide über `_chain_of` (NucDB-Ketten der `CHAIN_ROOTS`),
Suche `available_nuclides`/`search_nuclides`, „mögliche Nuklide“
`peak_candidates` (= `db.find_gammas` mit `nuclides=`Bibliothek, `PeakCandidate`
mit Art/Intensität/Quelle, Tooltip `candidate_source_text`), Schreiben ins
gemeinsame Overlay `add_own_line`/`remove_own_line`/`set_own_half_life`
(nur über `db.user`; `OverlayLockedError` → `LOCKED_TEXT`). `assign_line` der
Zerfallskorrektur bleibt davon unberührt.

- **Config:** Top-Level-Schlüssel `nuclide_library` (`config_bridge.
  get/set_nuclide_library`; Vorgabe = Schlüssel fehlt); gelesen in
  `app.build_app` und `automation._state_from_args`.
- **Energie eines ROI-Peaks:** `driver.roi_peak_energy` (Gauß-Fit der ROI,
  sonst Schwerpunkt; immer keV, ohne Kalibrierung `None`).
- **Dialoge:** `plotspe/gui_modern/nuclide_library_ui.py`
  (`NuclideLibraryDialog`, `AddPeakDialog`, `confirm_shared_write` — Tests
  ersetzen sie); Einstiege in `app.py` (`_open_nuclide_library`,
  `_act_add_peak_line`, Knopf in `_RoiPopup` und `roi_add_line_btn`); Texte
  in `labels.NUCLIDES`.
- **Tests schreiben nie ins echte Overlay:** `nuclides.OVERLAY = tmp_path / "ov"`
  + `nuclides.reload()` (Fixture `overlay`/`lib`); conftest leitet zusätzlich
  jede Sitzung auf einen Temp-Ordner um.
- Tests: `tests/test_nuclide_library_a026.py` (Kern, Config, Automatik),
  `tests/test_nuclide_library_gui_a026.py` (Fenster, Dialoge).

### Ich will etwas am Zoomen / Navigieren in der Vorschau ändern (A014)
→ Die Rechnung steht GUI-frei in **`plotspe/core/zoom.py`**: `wheel_factor`
(Faktor je Rastschritt, `WHEEL_STEP` 1,25, Touchpad anteilig), `value_at` /
`zoom_about` (Fenster um den Punkt unter dem Zeiger, bei Log-x im Log-Raum —
der eigentliche Zoomschritt), `wheel_window` (baut darauf auf, A017, und nimmt die Spektrumgrenzen dazu: hinein wird schmaler statt
verschoben, heraus am Rand über `shift_into` verschoben), `channel_texts`
(Kanalfelder nur so genau wie nötig), `widen_to` (Mindestbreite um den Zeiger),
`scale_full_scale` (y-Vollskala, gemeinsam mit ↑↓). In `app.py` ruft `_PreviewLabel.wheelEvent` →
`ModernWindow._preview_wheel` (nur im Plotbereich, sonst wird das Ereignis
weitergereicht) → `_wheel_zoom_x` / `_wheel_zoom_y`; die Tasten laufen über
`_preview_key` → `_zoom_x` / `_scale_y`. Beide schreiben **nur die Felder**
(`_write_xrange` in der Einheit des Plots, `yr2`; liegen alle Spektren auf
y2, schreiben ↑↓/Strg+Rad über `_write_y_max` die Einstellung `y2range2`,
A017; `*` und `/` dann `y2range2`/`logy2`, A018; eine gesetzte Untergrenze
`yr1` bzw. `y2range1` hält das Hineinzoomen davor an, `_y_min_value`) — das Neuzeichnen kommt über
die Entprellung; Ausgangsfenster sind die Felder, sonst der gezeichnete Bereich
(`PreviewMap`, nur x). Grenzen: `_MIN_X_WINDOW`, `_clamped_window` (bei Log-x ab
`_x_floor_channel`, nie 0), `_Y_SCALE_MIN/MAX`. Das Rad merkt sich sein
ungerundetes Fenster (`_wheel_x_memo`, `_wheel_y_memo`), solange die Felder
genau das zuletzt Geschriebene zeigen — sonst hingen Touchpad-Feinschritte an
der Rundung. Die Vollbild-Vorschau nimmt das Label mit, braucht also
nichts Eigenes. Neue Tasten/Gesten in `PREVIEW_SHORTCUTS` eintragen (Leiste im
Vollbild). Tests: `tests/test_zoom.py`, `tests/test_wheel_zoom.py`,
`tests/test_preview_interaction.py`.

### Ich will einen Menüpunkt / Knopf im modernen UI
→ **`plotspe/gui_modern/app.py`**, Methode **`_build_menu`**. Muster:
`self._menu_action(<menu>, "Beschriftung", self._deine_methode, "Ctrl+X")`.
⚠️ **Nie `QAction.menu()` aufrufen** (Bug in PySide 6.11.1 — der C++-QMenu wird
weggeräumt); Untermenüs immer als Referenz halten (siehe `self._menus`).

### Ich will eine neue Einstellung hinzufügen (die vollständige Kette)
Eine Einstellung lebt in `config2` (dem Settings-Dict). Alle Stationen:
1. **Default** in `plotSPE.py` → `EXTRA_CONFIG[0]` (`"mein_key": <default>`).
2. **Klassisches UI**: Widget in `main()` oder in `open_settings_window`
   (Advanced), plus Speichern in `on_closing` / `just_save`.
3. **Modernes UI**: laden in `app.py` `_sync_widgets_from_state`, schreiben in
   `_commit_state`; für Advanced-Einstellungen in
   `plotspe/gui_modern/widgets.py` `PlotSettingsDialog` (Widget im passenden
   Reiter + Eintrag `self._text_field("mein_key", …, "Graph")` u. ä. — dann
   schreibt OK ihn, „Reset tab" kennt ihn; dazu den Key in die Soll-Liste
   `tests/test_ui_layout_a027.py` `NEW_KEYS`). Seit A027 heißt der Dialog
   „Plot settings"; `AdvancedSettingsDialog` ist ein Alias.
4. **Fertig** — Speichern/Laden läuft automatisch über die geteilte
   `plotConfig.json` (siehe „Die eine Config-Datei" unten).
Als vollständiges Beispiel kannst du `plot_engine` bzw. die `mpl_*`-Keys durch den
Code verfolgen (EXTRA_CONFIG → `PlotSettingsDialog._fields` → `_apply_and_accept`) —
die gehen genau diese Kette.

### Ich will das Aussehen der erzeugten Plots ändern
→ **`plotspe/core/gnuplot_script.py`** baut die gnuplot-Befehle (Achsen, Stile,
Farben, ROI-Markierung). ⚠️ Das ist ein **golden-gelockter** Pfad: jede Änderung
verändert die `.gp`-Goldens → bewusst neu aufnehmen. Die *Vorschau* im modernen
UI (dunkel, PNG) wird in `plotspe/gui_modern/plotting.py` aus denselben Befehlen
abgeleitet — die musst du bei einer Stiländerung evtl. mitziehen.

- **Kanal-Konvention und ROIs (A019):** Kanal k belegt `[E(k−½), E(k+½)]`.
  Jedes Spektrum wird in Stücken gezeichnet (Kurve außerhalb der ROIs,
  `channel_runs`/`base_runs`, je ROI ein Overlay), jedes Stück liest mit
  `every ::a::b` nur seine Zeilen. „Filled steps“ = `fillsteps`, „Steps“ =
  `steps`, beide an den linken Rändern E(k−½), der letzte Kanal als Kasten
  bzw. Vektor; ohne Füllstil (Transparenz leer) wird Filled steps zu `steps`.
  „Standard filled“ = `filledcurves x1`. Leeres x-min und Kanal 0 halb unter 0
  → `set xrange [0<*:]` (`driver.x_starts_at_zero`). Geprüft wird das Bild
  selbst: `tests/test_plot_roi_a019.py` (gnuplot `set table` + Pixel).
- **Texte des Benutzers** (Titel, Achsenbeschriftungen, Legenden) in `"…"`
  immer durch `gnuplot_script.gp_text` (A010): schützt `"` und `\` — auch vor
  dem Enhanced-Text-Prozessor. Custom commands bleiben wörtlich.
- **Datei-Ausgaben von gnuplot** laufen über
  `gnuplot_backend.run_script_writing`: ein gescheiterter Lauf entfernt die
  Ausgaben, die er neu angelegt hat (nie eine vorhandene).
- **Spektren verschiedener Länge**: `gp.m_str` füllt mit `NaN` auf;
  `build_gp_commands` setzt dann `set datafile missing NaN` (nur dann —
  Goldens).

### Ich will das Aussehen der matplotlib-Plots ändern (A028)
→ **`plotspe/core/mpl_styles.py`**: `LOOKS` beschreibt je Stil rcParams und die
Werte, die `mpl_backend` liest (Linienbreite, Füll-Alpha, ROI-Band, Gitter,
Legendenrahmen, offene Achsen/Minor-Ticks, Layout, Palette). Ein weiterer Stil =
ein Eintrag in `LOOKS` und `STYLES` (+ Text in `labels.MPL_STYLE`). Der
gnuplot-Look ist durch Referenzen festgehalten (`tests/golden/mpl_gnuplot_style/`:
PGF byte-, PNG pixelgleich, nur mit derselben matplotlib-Version — PNG auch
derselben FreeType-Version, beide in `meta.json` — verglichen, sonst begründet übersprungen;
Bestandsliste in `tests/test_golden_bestand.py`;
neu aufnehmen mit `PLOTSPE_CAPTURE_GOLDEN=1 … pytest tests/test_mpl_styles.py -k
reference`). Regeln: der Stil wirkt nur bei Engine matplotlib
(`mpl_styles.effective`), `driver.build_plot_series` gibt ihn als
`spec["mpl_style"]` mit; Plot-settings-Werte aus `plot_style` gehen vor; die
Umschalt-Regel (matplotlib ohne Wahl → modern) ist `after_engine_change`, der
Dialog ruft sie bei jedem Engine-Wechsel. Tests: `tests/test_mpl_styles.py`.

### Ohne gnuplot: wirksame Engine und matplotlib-Vorschau (A057)

gnuplot ist optional. **Welche Engine zeichnet**, entscheidet an einer Stelle
`plotspe/core/plot_engine.py`: `chosen(settings)` (die gespeicherte Wahl),
`effective(settings)` (matplotlib auch dort, wo es für ein fehlendes gnuplot
einspringt: `stands_in`), `preview_engine()` (gnuplot, sobald es startbar ist —
egal welche Engine gewählt ist; sonst matplotlib) und `mpl_settings(settings,
target)` (A058: ohne lauffähiges LaTeX — `latex --version`, für PNG/Fenster auch
`dvipng`, je Pfad einmal gefragt — eine Kopie ohne `usetex`, bei jeder Engine;
`.pgf` bleibt, es braucht das TeX-System ohnehin; `without_latex` sagt, ob der
Hinweis fällig ist, `latex_missing`, welches Programm er nennt — `latex` oder `dvipng`). Wer eine neue
Plot-Ausgabe baut, fragt `effective`, nie `settings["plot_engine"]` direkt. Die
gespeicherte Einstellung wird nie umgeschrieben. Nutzer: `plotting.save_plot`/
`multiple_files`, `automation._run_plot`/`gnuplot_problem`,
`cli._plot_engine_problem` (ein ausdrückliches `--engine gnuplot` bleibt streng),
`app._act_show_plot`/`_update_engine_label`/`_check_gnuplot`/`_about_html`,
`mpl_styles.effective`.

- **matplotlib-Vorschau:** `plotting.render_preview_png` → `_render_mpl_preview`
  → `mpl_backend.render_preview` (ein Plot, 1800×1300 px, dunkle Leinwand über
  `_preview_rc`, Nutzer-ROIs und Hervorhebung als `axvspan`, nie LaTeX). Die
  `PreviewMap` entsteht mit `PreviewMap.from_box` aus der Achse
  (`get_window_extent`, `get_xlim`, `get_xscale`) — dieselbe Schnittstelle wie
  die gnuplot-Karte, deshalb laufen Marker, Mausrad, ⇧Ziehen und Vollbild ohne
  Änderung. Das Layout wird einmal gerechnet und eingefroren, der rechte Rand
  fest (`_steady_right_edge`): sonst wandert die Plotfläche mit der Breite der
  letzten x-Beschriftung, und der Wert unter dem Mauszeiger verrutscht beim
  Zoomen. Stufen zeichnet die Vorschau als Stufenlinie (`_stairs`,
  `spec["fast_steps"]`): `ax.stairs` braucht für 16k Kanäle ~0,4 s allein für
  die Datengrenzen; Dateien bleiben bei `stairs`.
- **Abweichungen zur gnuplot-Vorschau:** eigene gnuplot-Befehle wirken nicht; eine
  Achse ohne Bereich hat matplotlibs Rand (5 %) statt gnuplots runder Tick-Grenzen.
- **Wie gnuplot (A058):** Mit gesetztem x-Bereich skaliert y über die Daten im
  sichtbaren Fenster (`mpl_backend.visible_y_extent` → `_autoscale_y_to_view`,
  Vorschau und Dateien, y1 und y2; log-y nur Werte > 0; „Standard filled“ und
  Impulse zählen 0 mit, „Filled steps“ nicht — wie gnuplots `filledcurves`/
  `fillsteps`). Die Legende der Vorschau nennt nur Spektren mit eigenem Titel
  (`series["title"]` aus dem Treiber), Dateien behalten den Dateinamen.
- **Tests:** `tests/test_nachlese_a058.py` (Autoskala, Vorschau-Legende, TeX-Rückfall).
- **Tests:** `tests/test_ohne_gnuplot_a057.py` („kein gnuplot“ = `gnuplot_executable`
  auf eine fehlende Datei; im Unterprozess `PATH=""`). Die bestehenden
  Interaktions-Tests lassen sich mit einem PATH ohne gnuplot gegen die
  matplotlib-Vorschau fahren.

### Ich will etwas schneller machen (A011)
Erst messen: mit synthetischen Spektren (1, 4, 8 Stück) Parsen, Datenspalten,
Datendatei, Skriptbau, gnuplot-Lauf, die ganze Vorschau-Aktualisierung, Add,
Subtract und „Show metadata" einzeln stoppen (`time.perf_counter`, Median
mehrerer Läufe). Der gnuplot-Lauf
dominiert die Vorschau bei weitem. Was schon gilt:
- **Eine Datei einmal lesen:** wer mehrere Leser braucht, liest mit
  `fsutil.read_text_lines_or_none` und gibt die Zeilen an `parse_file`,
  `find_roi`, `parse_meta`, `parse_text_file` weiter (`lines=`); bei `None`
  liest jeder Leser selbst und meldet den Fehler wie immer.
- **Parse-Cache** `driver._parse_cache`: `_parse_spe` (geteilt, nicht
  verändern — Kopie wie in `rebin_spectrum`), Schlüssel Änderungszeit + Größe,
  höchstens 64 Dateien (LRU) — aber nie weniger als die Dateien der gezeichneten
  Liste (`_cache_floor`, gesetzt von `build_data_columns`, A012). Die Datei-ROIs der Vorschau kommen über
  `_file_roi_intervals` aus demselben Eintrag.
- **Datendatei der Vorschau** (`plotting._write_preview_data`): wird nur neu
  geschrieben, wenn sich die Datenspalten (`build_data_columns`) geändert
  haben — der Vergleich ist auf den Spalten selbst, eine neue Eingabe der
  Spalten ist damit automatisch abgedeckt.
- Keine `print`-Zeilen je Kanal/Zeile in Schleifen.

### Ich schreibe eine Ausgabedatei (Export, Report)
→ **`fsutil.write_text_output(path, text, encoding)`** (A010): wirft bei jedem
Fehler `fsutil.OutputError` mit dem **absoluten Pfad** im Text (der Benutzer
sieht, wohin geschrieben werden sollte — „Save as"-Ausgaben landen im
Arbeitsverzeichnis) und entfernt eine dabei neu angelegte halbe Datei. Das
Fenster zeigt den Text über `_guard` als Fehler, die Automatik gibt ihn aus.
Eine `.spe` aus Zeilen einer gelesenen Datei: Kodierung
`fsutil.output_encoding(text, quelle)` (die, mit der `read_text_lines` die
Quelle gelesen hat). Eine GUI-Aktion, die nichts getan hat (Benutzer sagt
„Nein"), gibt `False` zurück — dann keine Erfolgsmeldung.

### Ich will eine neue Automatik-Methode (Kommandozeile/Batch)
→ **`plotspe/automation.py`**: eine Funktion `_run_…(state)` und ein Eintrag in
**`_DISPATCH`** (Name → Funktion); den Namen in seine Gruppe in
`plotspe/gui_modern/state.py` `AUTOMATION_GROUPS` eintragen (A031: daraus
entstehen `AUTOMATION_MODES` und die gruppierte Auswahl im Dialog; Configs
speichern den Namen, nicht die Stelle). Parameter sind `config2[0]`-Schlüssel
(Text, Vorgabe in `plotSPE.EXTRA_CONFIG`), dieselben, die das Fenster für die
Aktion speichert; Leser mit klarer Meldung in `plotspe/core/auto_outputs.py`
(`MissingParameter` → nichts schreiben), die Felder im Dialog über
`state.AUTOMATION_PARAMETERS`. Ausgaben neben der (ersten) Datei, nie
überschreiben (`auto_outputs.numbered_path`), Pfad auf die Konsole. Die
Menüaktion in `tests/test_automation_coverage.py` einordnen (Modus oder
Grund) und einen Inhaltsbeleg (Test oder Golden) für den Modus nennen.
Erzeugt die Methode Dateien aus Spektren, gehört ihr Name auch in
`_SPE_EXPORT_MODES` (dann läuft sie auf echten `.spe`, siehe „Ein Binärformat
lesen"). Die frühere `handle_dropdown_selection` gibt es mit dem tkinter-GUI
nicht mehr. Wird ein Modus umbenannt oder mit einem anderen zusammengelegt,
den alten Namen in `configfile.LEGACY_AUTOMATION_MODES` eintragen (A024: so
laufen alte Configs weiter und werden mit dem neuen Namen gespeichert).
**Kommandozeile (A038):** jeder Modus braucht auch einen Befehl von
`plotspe` — siehe das nächste Rezept; `tests/test_cli_a038.py` ist rot, bis er
da ist. Braucht die Methode eine eigene Gebrauchsanweisung (wie
„Auto spe/chn convert": Dateien aufs Programm ziehen), einen Zweig in
`state.automation_hint` ergänzen — der Text erscheint im Dialog
„Settings > Automation at start…" (`widgets.AutomationDialog`) zur gewählten
Methode und als Tooltip des Statusleisten-Hinweises (A027; vorher ein
schwebender Hinweis auf der Vorschau, A009/A012 — der Merker
`ui.automation_hint_shown` wird seit A033 nicht mehr gelesen, bleibt in einer älteren Datei aber erhalten).

### Ich will einen neuen Unterbefehl der Kommandozeile ergänzen (A038)
→ **`plotspe/cli.py`**. Die Kommandozeile hat **keine eigene Rechnung**: ein
Befehl baut den Zustand mit `automation.state_for_run` und führt den
Automatik-Modus mit `automation.run_mode` aus. Für einen neuen Modus:
1. eine Zeile `(befehl, schalter, modus)` in **`COMMANDS`** (Unterbefehle
   englisch, klein, mit Bindestrich; Varianten eines Modus als Schalter wie
   `--energy-aligned`); soll ein Modus keinen Befehl bekommen: mit Grund in
   `NOT_A_COMMAND`;
2. den Unterbefehl in **`build_parser`** (`_command(...)`, `set_defaults(cmd=…)`,
   eigene Optionen; gemeinsame Bausteine `_output`, `_efficiency`,
   `_livetime`; Hilfetexte englisch);
3. die Optionen in **`_settings_of`** auf die `config2[0]`-Schlüssel abbilden,
   die das Fenster speichert (Extras wie `energy_cal`/`batch_eval` in `run`
   bzw. `_batch_settings`);
4. einen Pflichtparameter in **`_check`** mit dem Leser aus
   `core/auto_outputs.py` prüfen (`UsageError` → stderr, Exit 2, nichts
   geschrieben); die Option dazu in `_OPTION_OF`;
5. Tests: `tests/test_cli_a038.py` (`GOLDEN_COMMANDS` für einen neuen
   Golden der Automatik, sonst ein Eintrag in `SAME_AS_AUTOMATION`: Befehl und
   Automatik schreiben dieselben Dateien), die Tabelle im Handbuch
   (`docs/handbuch/kommandozeile.md`, geprüft von `tests/test_doku_a038.py`).

`import plotspe.cli` und `--help` laden nichts vom Programm; Kern-Importe gehören
in die Funktionen. PySide6 nie (auch `plotspe/gui_modern/__init__.py` lädt `app`
erst bei Bedarf), matplotlib nur über `mpl_backend` beim Plotten. Die Version
steht nur in `plotspe/__init__.py` (`pyproject.toml` liest sie dynamisch, About
zur Laufzeit).

### Ich will einen neuen Dateityp annehmen (neuer Dateityp)
→ **`plotspe/core/filetypes.py`** ist die **eine** Stelle, die Eingabe-Endungen
kennt. Dort die Endung (klein, mit Punkt) in das passende Tupel eintragen:

```python
SPECTRUM_EXTENSIONS = (".spe", ".sep", ".chn")   # neues Spektrenformat
CONFIG_EXTENSIONS = (".json",)                    # Konfigurationen
```

Damit erkennen **alle** Wege die Datei, ohne Groß-/Kleinschreibung: Drag & Drop
(Fenster und Tabelle), beide Dateidialoge (`dialog_filter` schreibt unter Linux
alle Schreibweisen aus), das Pfadfeld (keine Rotmarkierung), Kommandozeile und
Automatik. Mehr ist für das *Erkennen* nicht nötig.

- **Nie** irgendwo `.lower().endswith(".spe")` o. Ä. ausschreiben — immer
  `filetypes.kind_of` / `is_spectrum` / `is_config` / `split_inputs` fragen.
  `rg -n '\.spe"|\.sep"' plotSPE.py plotspe/` darf außerhalb von `filetypes.py`
  nur erzeugte Namen (`outputname + ".spe"`) und Texte finden.
- Das *Lesen* eines neuen Spektrenformats ist eine eigene Sache: der Parser
  gehört nach `plotspe/core/` (neben `spe.py`), mit Test und Fixture.
  Vorbild ist `.chn` (A003, Rezept „Ein Binärformat lesen").
- Namen, die das Programm *erzeugt* (`Output.spe`, `x.Spe-hdtv.spc`), stehen
  dort, wo geschrieben wird — `filetypes.py` erkennt nur.
- Test ergänzen: `tests/test_filetypes.py` (alle Schreibweisen, `dialog_filter`
  für `win32`/`darwin`/`linux`), die Wege prüft `tests/test_inputs.py`.

### Ein Textformat lesen (Beispiel Textspektren, A045)
→ **`plotspe/core/textspec.py`**, nach demselben Muster wie `.chn` (unten):
`fsutil.read_text_lines` gibt für `filetypes.is_text_spectrum(path)` die
`.spe`-Zeilen aus `textspec.spe_lines(path)` (Cache über Datei, `_par` und
`_cal`). Erkannt wird am **Inhalt**, aber nur mit `_par` daneben oder bekannter
Endung (`filetypes.TEXT_SPECTRUM_EXTENSIONS`), damit ein Ordner nicht jede
Datei einsammelt; `kind_of`/`expand_folders` fragen es als Rückfall. Zeiten
und Zählwerte können Bruchteile haben: `$MEAS_TIM` über `spe.seconds` lesen
und über `spe.format_seconds` schreiben, nie mit `int()`. Weniger als
`MIN_CHANNELS` Kanäle nur mit Kennzeichen (`textspec._marked`: `_cal`-Liste
nennt die Datei oder Name des HDTV-Exports mit Zeitzeile, A048). Tests:
`tests/test_textspec_a045.py`, `tests/test_nachlese_a048.py`.

### Ein Binärformat lesen (Beispiel ORTEC `.chn`)
→ **`plotspe/core/chn.py`**. Ein Binärformat bekommt **keinen** zweiten Parser,
sondern wird in die Zeilen einer Maestro-`.spe` übersetzt — alles Weitere
(`parse_file`, `find_roi`, Metadaten, Plot, Exporte) bleibt unverändert:

- **Die eine Lesestelle** ist `fsutil.read_text_lines`. Für eine `.chn`
  (`filetypes.is_chn`) liefert sie `chn.spe_lines(path)`: die `.spe`-Zeilen aus
  `chn_to_spe_lines(read_chn(path))`, im Speicher, mit Cache über
  Änderungszeit + Größe. Plotten und Vorschau legen **keine** Datei an.
- **`$SPEC_REM` hat genau drei Zeilen** (`DET#`, `DETDESC#`, `AP#`), wie
  Maestro sie schreibt. `driver.metadata` findet Datum und Messzeiten seit
  A010 über die Marker `$DATE_MEA:` / `$MEAS_TIM:` (`_date_and_times`), nicht
  mehr an festen Zeilennummern — andere Kopflängen zeigen die richtigen Werte.
- **Fehler:** `read_chn` wirft `ChnError` (ein `ValueError`) mit verständlichem
  Text. `parse_file` schluckt ihn und gibt `None` zurück; `driver.build_data_columns`,
  `roi_raw` und `metadata` melden dann den Grund (`driver._unreadable`).
- **Exporte arbeiten auf einer echten `.spe`:** Wer einen neuen Export baut,
  der aus Spektren Dateien erzeugt, klammert ihn im Fenster mit
  `self._export_guard(fn, msg)` (statt `_guard`) und in der Automatik über
  `_SPE_EXPORT_MODES`. Beides nutzt `driver.exports_on_spe(state)`: legt die
  `.spe` neben jeder aktivierten `.chn` an und lässt die Zeilen für die Dauer
  des Exports auf die `.spe` zeigen. Braucht der Export einen Pfad aus der Liste
  (Rebin: gewählte Zeile), übersetzt ihn `swap.path(p)`.
- **Welche `.spe`?** `chn.spe_for_export` → `matching_spe`: eine vorhandene
  `.spe` wird nur verwendet, wenn sie **dieselbe Messung** enthält
  (`spe_matches`: exakt gleiche Counts, Live- und Realzeit je höchstens
  ±1 s von denen der `.chn` (`TIME_TOLERANCE_S`, A010: Maestro schneidet die
  Realzeit ab) — Daten, nicht Bytes). Gesucht wird unter `X.spe` (jede Schreibweise) und
  `Xx.spe`, `Xxx.spe` … (Muster von `ensure_unique_filename`); passt keine, wird
  unter dem nächsten freien Namen geschrieben. **Nie überschreiben.** Der
  Hinweis (`swap.notes`) sagt immer, welche Datei genommen wurde; das Fenster
  zeigt ihn hinter der Erfolgsmeldung. Nicht beschreibbar → weiter im Speicher.
- **Kanal-Offset** wird gelesen, nicht geschrieben (`$DATA: 0 N-1`);
  `chn.offset_note(path)` liefert den Hinweis für Statusleiste und Metadaten.
- **Manuell:** `chn.convert_chn_files(paths)` (Menü *Spectra → Convert .chn to
  .spe…*), `chn.convert_chn_to_spe(...)` für
  einzelne Dateien (ohne `overwrite` nie überschreiben → eindeutiger Name).
- **Automatik (A024):** ein Modus „Auto spe/chn convert"
  (`configfile.CONVERT_MODE`) → `chn.convert_files(paths)`: je Datei nach
  Endung `convert_chn_files` oder `convert_spe_files`, eine im Lauf
  geschriebene Datei wird nicht zurückgewandelt, andere Endungen → „left
  alone" in der Zusammenfassung. Die alten Namen „Auto chn-to-spe"/„Auto
  spe-to-chn" bildet `configfile.automation_mode_of` ab (beim Laden über
  `_setting_for`, beim Speichern in `GuiState.to_config`, im Dialog und in
  `run_automation`); `LEGACY_AUTOMATION_MODES` ist die Stelle für künftige
  Umbenennungen.
- **Rückweg `.spe` → `.chn` (A022):** `chn.spe_to_chn(lines)` →
  `(ChnSpectrum, Hinweise)`, `chn.chn_bytes(spec)` schreibt das Layout
  (Trailer immer −102, Reserve 0, Monat wie Maestro `Nov`), `spe_to_chn_bytes`
  beides. `convert_spe_files(paths)` (Menü *Spectra → Convert .spe to .chn…*,
  Automatik „Auto spe/chn convert") überschreibt **nie**: eine vorhandene `X.chn`
  (jede Schreibweise, `existing_twin`) mit derselben Messung (`chn_matches`)
  → übersprungen, sonst Fehler. Ungültige Zählwerte → `SpeError`, keine Datei.
- **Ordner als Argument:** jeder Automatik-Modus und jeder CLI-Befehl löst
  einen Ordner über `filetypes.expand_folders` auf (`plotSPE.folder_kind`,
  A048; nicht rekursiv, sortiert; die Umwandlung nach
  `CONVERSION_MODE_KINDS`); ein neuer Modus nimmt Ordner ohne Eintrag. Das
  Fenster ebenso beim Ablegen und als Startargument (`app._inputs_from_mime`,
  `app.build_app`). Eigene HDTV-Exporte neben ihrer Quelle lässt
  `expand_folders` aus (`filetypes.own_export_source`, Liste `skipped` für die
  Konsolenzeile bzw. Statuszeile). A051: mit der Liste `twins` auch ein `.chn`
  neben seiner `.spe` derselben Messung (`filetypes.same_measurement_spe` über
  `chn.spe_matches`; nicht in der Umwandlung), und `filetypes.unique_paths`
  nimmt jede Datei einmal (Gerät + Inode, sonst normalisierter Pfad) —
  `plotSPE.automation_inputs` (Automatik, CLI) und `app._spectrum_inputs`
  (Fenster).
- **Ohne Bildschirm (A051):** `gnuplot_backend.screen_available()` (Linux:
  `DISPLAY`/`WAYLAND_DISPLAY`; `QT_QPA_PLATFORM=offscreen|minimal` überall
  ohne). `automation._run_plot` schreibt dann statt des Fensters PNG
  (`NO_SCREEN_TARGET`); Tests, die das Fenster-Skript prüfen, setzen
  `screen_available` auf True.
- **Tests:** `tests/chn_bytes.py` baut `.chn`-Bytes Feld für Feld *unabhängig*
  vom Leser; `python tests/chn_bytes.py` erzeugt `tests/fixtures/mini.chn`
  (inhaltsgleich zu `mini.spe`) neu. Gleichheit `.spe` ↔ `.chn` prüft
  `tests/test_chn_use.py`, die Exporte `tests/test_chn_export.py`, das
  Schreiben `tests/test_chn_write.py` (Golden `tests/golden/auto/spe2chn`),
  Ordner und Automatik `tests/test_batch_folders.py`.

### Ich will die Hilfe / Dokumentation ändern
→ **`docs/user-guide.md`** (englische Kurzdoku, A032) und **`docs/user-guide.de.md`**
(deutsch, A041, gleiche Überschriften). Help → „Quick guide“ (F1) zeigt die der
eingestellten Sprache offline in einem QTextBrowser (`app.py`, `_build_help_dialog`,
Pfad über `user_guide_path()`/`guides_dir()`); im PyInstaller-Paket liegen beide unter `docs/`
(`packaging/plotspe.spec`), im Wheel als Datendateien unter
`<prefix>/share/plotspe/docs/` (`pyproject.toml`, `[tool.setuptools.data-files]`,
gefunden über die Paket-Metadaten, A051). Eine neue Sprache gehört in alle drei. Neue Funktionen ergänzen in beiden einen knappen Absatz.
Help → „Documentation“ (A042) öffnet das HTML-Handbuch mit `QDesktopServices`; den
Pfad nennt nur `handbook_index_path()` (`docs/handbuch/_build/html/index.html`, wie
`bauen.py`), fehlt es, zeigt das Programm `HANDBOOK_BUILD_COMMAND`. About
(`_about_html`): Version `plotspe.__version__`, `__author__`, `__license__`
(Anzeige; der Lizenztext steht in `LICENSE`, Drittcode in `NOTICE`; im Programmpaket
zusätzlich `licenses/` mit den Lizenzen der gebündelten Fremdsoftware, gesammelt beim Bau von
`packaging/collect_licenses.py`, A054; seit A055 auch die Systembibliotheken des Baus mit
ihrem Paket-Copyright, die Qt-Fremdteile `packaging/licenses/qt-third-party.txt` — neu
schreiben mit `packaging/qt_third_party.py`, wenn sich die PySide6-Version ändert — und
`python packaging/collect_licenses.py --check dist/plotSPE` nach dem Bau; Abschnitt
*Licences in the package* in `packaging/README.md`), gnuplot über
`gnuplot_backend.gnuplot_version()`.

### Ich will das Farbschema ändern
→ `gui_modern/theme.py`: Farben (`palette`) und Stylesheet (`theme_qss`); die Wahl
(A042) `THEMES` = dark (Vorgabe) / light / system, gespeichert unter `ui.dark`
(True/False wie immer, neu `"system"`; `theme_of_pref`/`pref_of_theme`/`is_dark`).
`app.py`: `ModernWindow.theme` (Wahl) und `.dark` (was gezeigt wird, lesen alle, die
malen); `_set_theme`, `_apply_theme`, `_on_system_scheme_changed` (Qt
`styleHints().colorSchemeChanged`), `system_color_scheme()`.

### Ich will das Handbuch (HTML, Formeln) ändern
→ **`docs/handbuch/`** (A035): ausführliches deutsches Handbuch, MyST-Markdown je
Kapitel, Sphinx-Konfiguration `conf.py`. Bauen mit
`python docs/handbuch/bauen.py` (immer `-W`, jede Warnung ist ein Fehler) nach
`docs/handbuch/_build/html` (nicht im Repo); Pakete aus `requirements-docs.txt`.
MathJax kommt lokal mit (`sphinx-mathjax-offline`), das HTML lädt nichts aus dem Netz.

- **Jede Formel** (`$$ … $$ (label)`) hat danach **Erklärung**, **Umsetzung** und
  **Beispiel** (Definitionsliste). Die Umsetzung nennt die Stelle als
  `` `plotspe/core/datei.py:funktion` `` (auch `Klasse.methode`, `plotSPE.py:…`).
- **Jedes Zahlenbeispiel** bekommt davor eine Marke `% beispiel: <id>` (MyST-Kommentar,
  unsichtbar) und im Test des Kapitels (`tests/test_doku_a035.py` für Überblick bis
  Add/Subtract, `tests/test_doku_a036.py` für Zählraten bis Automatik) eine Funktion `b_<id>`, die die Zahlen
  **mit dem Code** ausrechnet und so formatiert, wie sie im Text stehen (Dezimalkomma,
  `de()`/`liste()`).
- Der Test prüft: jede genannte Funktion existiert (ast — wer eine Funktion umbenennt,
  zieht das Handbuch nach), jede Formel hat Umsetzung und Beispiel, Text und Test kennen
  dieselben Beispiele und die Zahlen stimmen, der Bau mit `-W` gelingt offline.
- Ändert sich eine Rechnung, schlägt das passende Beispiel fehl: Text **und** Test
  anpassen. Weicht der Code von der Physik ab, beschreibt das Handbuch den Code und sagt
  es in einem `:::{note}`.
- Neue Kapitel: Datei anlegen, im `toctree` von `index.md` eintragen, im Test in
  `KAPITEL` aufnehmen (bzw. eigener Test je Änderung, wie A036). Kapitel ohne Formeln, die
  den Code aufzählen (Automatik-Modi, Konfigurationsschlüssel), prüft `test_doku_a036.py` in
  beide Richtungen: ein neuer Modus oder Schlüssel ohne Zeile im Handbuch ist rot.

---

## Die eine Config-Datei

**Wo sie liegt** (A049), an **einer** Stelle berechnet:
`plotspe/core/config_location.py:config_location` (Ergebnis
`plotSPE.CONFIG_FILE`/`CONFIG_LOCATION`). `PLOTSPE_CONFIG` gewinnt; sonst neben
dem Programm, wenn der Ordner beschreibbar ist und dort schon eine
`plotConfig.json` liegt, es ein Quellbaum ist (nicht `site-packages`) oder das
gepackte Programm unter Windows (portabler Ordner); sonst der
Einstellungsordner des Benutzers (`user_config_dir`). Ob beschreibbar, wird
ausprobiert (`is_writable_dir`), nicht geraten. Liegt neben dem Programm eine
`plotConfig.json` in einem nicht beschreibbaren Ordner, steht sie in
`ConfigLocation.unused`; `elsewhere_note` gibt den Hinweis (Statuszeile,
Automatik-Konsole), bis die Datei im Benutzerordner existiert (A051). Fehlende
Einstellungen eines Laufs füllt `automation.run_settings` aus `EXTRA_CONFIG`
(nur im Speicher; Laden/Speichern fügen keine Schlüssel hinzu). Tests:
`tests/test_paket_a049.py`, `tests/test_nachlese_a051.py`.

Seit 2026-07-05 speichern **beide** GUIs in **einer** `plotConfig.json`:
- `config1` = die Spektren-Zeilen, `config2[0]` = alle Einstellungen (klassisch);
- zusätzliche Top-Level-Schlüssel (`user_rois`, `energy_cal`, `sessions`, `ui`, …)
  = die modernen Extras.

Wichtig, wenn du am Speichern etwas änderst: **beide Seiten bewahren die
Schlüssel der jeweils anderen.** `plotSPE.save_config` liest die Datei erst und
schreibt nur `config1`/`config2` zurück; `config_bridge._update_store` lässt
fremde Schlüssel in Ruhe. Wenn du einen neuen
Top-Level-Schlüssel einführst, trag ihn in `config_bridge._MODERN_KEYS` ein.

**Geschrieben wird nur über `plotspe/core/configfile.py`** — nie mit
`open(CONFIG_FILE, "w")`:

- `write_json_atomic(path, data)` schreibt in eine Temp-Datei im selben Ordner
  und tauscht sie mit `os.replace` ein. Geht dabei etwas schief, bleibt die alte
  Datei unversehrt und es bleibt keine Temp-Datei liegen.
- **Zwei Arten von Fehlern beim Lesen**, streng getrennt:
  `ConfigError` = der *Inhalt* taugt nicht (kein UTF-8, kein JSON, kein Objekt,
  klassischer Teil unbrauchbar); `ConfigUnavailable` (ein `OSError`) = die Datei
  ist gerade *nicht lesbar* (gesperrt, keine Rechte). Gelesen wird mit kurzen
  Wiederholungen. Nur ein Inhaltsfehler führt je zu `corrupt-`; bei einem
  Lesefehler wird weder umbenannt noch geschrieben.
- `load_for_update(path)` ist der erste Schritt jedes Schreibers: Inhalt **einmal**
  lesen; ist der Inhalt unbrauchbar, wird die Datei vorher als
  `plotConfig.corrupt-<JJJJMMTT-HHMMSS>.json` beiseitegelegt (nie überschrieben);
  ist sie nicht lesbar, kommt `ConfigUnavailable` und der Schreiber gibt auf.
- In `config_bridge` schreibt alles über `_update_store(change)`: ein Lesevorgang,
  `change(stored)` ändert nur den eigenen Schlüssel, ein Schreibvorgang. **Nie**
  ein separat gelesenes `store` über die Datei legen — scheitert dieses Lesen,
  wäre es fast leer.
- `config_bridge.save_state` ist **ein** Lese- und **ein** Schreibvorgang
  (Zeilen, Einstellungen, ROIs, Kalibrierung, Effizienz zusammen) und wirft bei
  Fehlschlag eine Ausnahme; die kleinen Setter (`set_ui_prefs`,
  `add_recent_files` …) melden nur per `print`.
- Konnte `load_state` die Datei beim Start nicht lesen (`unread_problem()`),
  zeigt das Fenster Defaults: `save_state` wirft dann `ConfigNotLoaded`, die
  Setter für ROIs/Kalibrierung/Effizienz schreiben nicht, Schließen und
  „Save settings" fragen erst (`overwrite_unread=True` nach Zustimmung).
- `plotSPE.load_config()` liefert **Kopien** der Defaults — wer das Ergebnis
  ändert, ändert `DEFAULT_CONFIG`/`EXTRA_CONFIG` nicht. Gelesene Werte werden
  wie bei Vorlagen gehärtet (`config_parts` → `configfile.usable_parts`): nur
  Unbrauchbares wird korrigiert, eine gültige Config kommt unverändert zurück.
  Sessions werden beim Laden genauso gehärtet.

### Eine `.json` anwenden (Vorlage)

Eine übergebene `.json` wird **angewendet**, nicht „geöffnet": das Programm
arbeitet mit ihrem Inhalt weiter und speichert wie immer in `plotConfig.json`;
die Vorlage selbst wird nie verändert. Es gibt genau **eine** Funktion dafür,
`configfile.apply_config_file` (Einstieg: `config_bridge.apply_config_file`):

1. **prüfen** (`read_config_template`: JSON-Objekt mit `config1` = Liste von
   Zeilen und `config2` = nicht leere Liste, erstes Element Objekt) — sonst
   `ConfigError` mit verständlichem Text, nichts geändert;
2. **bisherigen Stand sichern** → `plotConfig.previous.json` (wird jedes Mal
   überschrieben; diese Datei anzuwenden macht den Schritt rückgängig);
3. **zusammenführen** (`merge_config`): `config1`/`config2` ersetzen (fehlende
   `config2`-Schlüssel aus den Defaults), `user_rois`/`energy_cal`/
   `energy_cal_points`/`efficiency`/`efficiency_curves` übernehmen oder
   leeren, `sessions`
   zusammenführen (gleicher Name: die Vorlage gewinnt), `recent_files`/`ui`
   unberührt — und schreiben.

Wer ruft sie auf: das GUI über `ModernWindow._open_inputs` (Drop auf Fenster
oder Tabelle, „Add spectrum…", „Load configuration…", Startargumente — alles
derselbe Weg), die Automatik mit `persist=False` (nichts wird geschrieben).
Führst du einen neuen Top-Level-Schlüssel ein, entscheide in `merge_config`,
ob eine Vorlage ihn mitbringt, und nimm ihn in `config_bridge._state_jsonable`
auf, damit „Save configuration as…" ihn schreibt.

---

## Start-Pfad & Automatik

- Das klassische tkinter-GUI ist **entfernt** (der Toolkit-Wechsel Qt↔Tcl hat den
  eingefrorenen Windows-Build zerlegt: `init.tcl` nicht gefunden). tkinter wird
  auch nicht mehr gebündelt (`excludes` in der `.spec`).
- `plotSPE.main()` startet das moderne GUI — **außer** bei einem Automatik-Lauf
  (Spektren-Argumente + gesetzte Methode, `should_run_automation`): dann läuft der
  Batch **headless** über `plotspe.automation.run_automation` (kein Toolkit),
  ruft dieselben `driver`-Funktionen wie das GUI und beendet sich.
- Ist ein `.json`-Argument dabei, entscheidet **dessen** `automation_var`, und
  der Lauf nutzt dessen Einstellungen (bei mehreren gilt die letzte). Die
  Automatik speichert nichts: `plotConfig.json` bleibt byte-identisch. Eine
  unbrauchbare `.json` heißt: kein Batch, das GUI öffnet sich und meldet es.
- Ohne Automatik reicht `main()` Spektren- **und** `.json`-Argumente an
  `build_app` weiter; dort gehen sie durch `_open_inputs` wie ein Drop.
- Die Kommandozeile `plotspe` (`plotspe/cli.py`, auch `python -m plotspe`,
  A038) geht nicht durch `plotSPE.main`: sie liest keine gespeicherte
  Automatik, baut den Zustand aus Optionen (`automation.state_for_run`) und
  ruft `automation.run_mode`. `plotspe-gui` (`cli.gui_main`) öffnet das
  Fenster wie `python -m plotspe.gui_modern`.

---

## Golden neu aufnehmen (wenn die neue Ausgabe korrekt ist)

```bash
# add/subtract/csv/hdtv/roi/chn:
.venv/bin/python tools/regression/auto_goldens.py capture
# Plot-Datendateien (tests/golden/gp_data, alle Fälle der Matrix):
PLOTSPE_CAPTURE_GOLDEN=1 .venv/bin/python -m pytest tests/test_gp_script_content.py -k data_file
# Batch-Auswertung (A023, Text + xlsx-Zellinhalt):
PLOTSPE_CAPTURE_GOLDEN=1 .venv/bin/python -m pytest tests/test_batch_eval_output.py
```

Danach `git diff` ansehen: Stimmen die Zahlen, fehlt nichts? Dann committen.
Ändert sich nur ein gnuplot-Befehl (Aussehen), ist nichts neu aufzunehmen —
dann sagt höchstens `tests/test_gp_script_content.py`, ob der Plot noch
inhaltlich stimmt; passe dort die Prüfung an, wenn sich die Regel bewusst ändert.

---

## Wenn etwas klemmt

- **Programm startet nicht / Config kaputt** → `plotConfig.json` löschen (wird
  mit Defaults neu erzeugt). Deine Messdaten in `.spe` sind davon nie betroffen.
  Eine Config mit *unbrauchbarem Inhalt* legt das Programm selbst als
  `plotConfig.corrupt-<Datum>-<Zeit>.json` beiseite und startet mit Defaults.
  Eine nur *gesperrte* Config bleibt liegen, wie sie ist (Hinweis in Statusleiste
  und Titel, beim Schließen eine Rückfrage).
- **Falsche `.json` fallengelassen** → `plotConfig.previous.json` (liegt neben
  `plotConfig.json`) auf das Fenster ziehen: der Stand davor ist wieder da.
- **Moderne Vorschau bleibt leer** → die Fehlermeldung steht in der Vorschau und
  der Statusleiste. Ohne gnuplot zeichnet matplotlib (A057); ist gnuplot da,
  aber kaputt, zeichnet weiter gnuplot (und scheitert) — dann gnuplot reparieren
  oder aus dem PATH nehmen.
- **Test rot nach `git pull`/Update** → zuerst die vier Verify-Befehle oben
  laufen lassen; sie sagen dir, *welche* Ebene betroffen ist (Unit vs. Golden).
- **PySide-Absturz beim Menü** → prüf, ob irgendwo `QAction.menu()` aufgerufen
  wird (verboten, s. o.).

Viel Erfolg — der Kern ist klein, getestet und gut kommentiert; du musst nie das
ganze Programm verstehen, nur die eine Schicht, die deine Änderung betrifft.
