"""Deutsche Texte der Bedienoberfläche (A039).

Dieselben Schlüssel und Platzhalter wie plotspe/lang/en.py. Begriffe wie
im Handbuch (docs/handbuch): Spektrum, Kanal, Energiekalibrierung,
Effizienz, Zählrate, Schwerpunkt, Untergrund, Brutto/Netto, Livetime.
Technische Begriffe (ROI, FWHM, keV, Config-Schlüssel, Automatik-Modi)
bleiben unübersetzt.
"""

TEXTS = {
    # --- Menu titles (labels.MENUS, A027)
    "menu.file": "&Datei",
    "menu.spectra": "&Spektren",
    "menu.analysis": "&Auswertung",
    "menu.output": "Aus&gabe",
    "menu.view": "A&nsicht",
    "menu.settings": "&Einstellungen",
    "menu.help": "&Hilfe",
    # --- Submenus (labels.SUBMENUS)
    "menu.recent": "Zuletzt geöffnet",
    "menu.configuration": "Konfiguration",
    "menu.export_data": "Daten exportieren",
    # --- Menu entries (labels.ACTIONS)
    "action.add_spectra": "Spektren hinzufügen…",
    "action.open_session": "Sitzung öffnen…",
    "action.save_session": "Sitzung speichern…",
    "action.load_config": "Konfiguration laden…",
    "action.save_config_as": "Konfiguration speichern unter…",
    "action.save_default": "Als Standard speichern (plotConfig.json)",
    "action.quit": "Beenden",
    "action.add": "Addieren",
    "action.subtract": "Subtrahieren",
    "action.add_aligned": "Addieren (energie-ausgerichtet)",
    "action.subtract_aligned": "Subtrahieren (energie-ausgerichtet)",
    "action.rebin": "Rebinning…",
    "action.convert_chn": ".chn in .spe umwandeln…",
    "action.convert_spe": ".spe in .chn umwandeln…",
    "action.metadata": "Metadaten anzeigen…",
    "action.apply_rois_all": (
        "Benutzer-ROIs auf alle geladenen Spektren übertragen"),
    "action.clear_rois": "Benutzer-ROIs löschen",
    "action.clear_rois_all": "Benutzer-ROIs aller Spektren löschen",
    "action.fit_peak": "Peak am Marker fitten…",
    "action.find_peaks": "Peaks suchen (als ROIs)",
    "action.decay": "Aktivität / Zählrate zum Zeitpunkt…",
    "action.energy_cal": "Energiekalibrierung…",
    "action.efficiency": "Effizienzkurve…",
    "action.nuclide_library": "Nuklidbibliothek…",
    "action.batch_eval": "Batch-Auswertung…",
    "action.show_plot": "Plot anzeigen",
    "action.save_plot": "Plot speichern…",
    "action.export_csv": "csv (Kanal, Energie, Counts)…",
    "action.export_xlsx": "xlsx-Arbeitsmappe",
    "action.export_hdtv": "HDTV (.spc)",
    "action.roi_report": "ROI-Bericht (Roh-Counts)…",
    "action.save_gp": "gnuplot-Skript speichern (.gp)",
    "action.dark_theme": "Dunkles Farbschema",
    "action.light_theme": "Helles Farbschema",
    "action.system_theme": "Farbschema des Systems",
    "action.refresh_preview": "Vorschau aktualisieren",
    "action.auto_refresh": "Vorschau automatisch aktualisieren",
    "action.fullscreen": "Vorschau im Vollbild",
    "action.plot_settings": "Plot-Einstellungen…",
    "action.automation": "Automatik beim Start…",
    "action.quick_guide": "Kurzanleitung",
    "action.documentation": "Dokumentation",
    "action.about": "Über plotSPE",
    # --- Tooltips of menu entries and buttons (labels.TIPS)
    "tip.add_spectra": (
        "Spektren (.spe/.chn) oder eine Konfiguration (.json) zur Liste "
        "hinzufügen"),
    "tip.open_session": (
        "Den Arbeitsstand durch eine früher gespeicherte Sitzung ersetzen"),
    "tip.save_session": (
        "Den ganzen Arbeitsstand (Spektren, Einstellungen, ROIs, "
        "Kalibrierungen) unter einem Namen in plotConfig.json speichern"),
    "tip.load_config": (
        "Eine Konfigurationsdatei (.json) anwenden (Einstellungen und "
        "Spektrenliste)"),
    "tip.save_config_as": (
        "Einstellungen und Spektrenliste in eine frei gewählte .json-Datei "
        "schreiben — eine Vorlage zum späteren Anwenden; plotConfig.json "
        "bleibt unberührt"),
    "tip.save_default": (
        "Einstellungen und Spektrenliste in plotSPEs eigener plotConfig.json "
        "speichern — damit beginnt der nächste Start"),
    "tip.show_plot": (
        "Den Plot in einem interaktiven Fenster öffnen — schreibt keine Datei"),
    "tip.save_plot": (
        "Den Plot in eine Datei schreiben: PDF, PNG, PGF (LaTeX) oder ein "
        "gnuplot-Skript"),
    "tip.save_gp": (
        "Den Plot als gnuplot-Skript (.gp) mit seiner Datendatei (.csv) "
        "schreiben, zum Ausführen in gnuplot"),
    "tip.export_data": "Zahlen und Spektren in anderen Formaten",
    "tip.plot_settings": (
        "Titel, Achsen, Rahmen, Engine, eigene gnuplot-Befehle"),
    "tip.nuclide_library": (
        "Die Nuklide, die ROI-Karte, Zerfallskorrektur und "
        "Energiekalibrierung anbieten — beliebige NucDB-Nuklide hinzufügen, "
        "entfernen, zurücksetzen (A026)"),
    "tip.automation": (
        "Was geschieht, wenn plotSPE mit Dateien als Argumenten gestartet "
        "wird (z. B. Dateien auf das Programmsymbol gezogen)"),
    "tip.batch_eval": (
        "Peaks bei Zielenergien oder die in den Dateien gespeicherten ROIs "
        "über alle angehakten Spektren auswerten — eine Tabelle als Text oder "
        "Excel (A024)"),
    # --- Status texts of the main window (labels.STATUS)
    "status.automation": "Automatik beim Start",
    "status.preview": "Live-Vorschau",
    "status.engine": "plottet mit %s",
    "status.engine_style": "%s (Stil %s)",
    "status.engine_stand_in": "%s — gnuplot nicht gefunden",
    # --- Plot settings > Engine: the matplotlib style (labels.MPL_STYLE, A028)
    "dialog.mpl_style.group": "matplotlib-Stil",
    "dialog.mpl_style.label": "Stil",
    "dialog.mpl_style.gnuplot": "gnuplot-Optik",
    "dialog.mpl_style.modern": "Modern",
    "dialog.mpl_style.tip": (
        "Wie Plots der matplotlib-Engine aussehen: wie die gnuplot-Plots oder "
        "modern (offene Achsen, helles Gitter hinter den Daten, "
        "Nebenteilstriche, Legende ohne Rahmen, ROIs als helle Bänder)"),
    "dialog.mpl_style.hint": (
        "Nur für die matplotlib-Engine. Schriftgröße, Linienbreite, "
        "Legendenrahmen und -größe aus dem Reiter Graph haben Vorrang vor dem "
        "Stil; Farben, Bereiche, Achsen und die LaTeX-Einstellungen wirken in "
        "beiden Stilen gleich."),
    # --- Preview toolbar and main-window buttons (labels.BUTTONS)
    "main.button.refresh": "↻",
    "main.button.auto_refresh": "Auto",
    "main.button.show_plot": "Plot zeigen",
    "main.button.save_plot": "Plot speichern…",
    "main.button.export": "Export",
    "main.button.plot_settings": "Plot-Einstellungen…",
    # --- Spectrum table: ROI switch, context menu (labels.TABLE, A030)
    "main.table.roi_header": "ROI",
    "main.table.roi_header_tip": (
        "Die ROIs jedes Spektrums im Plot einfärben — „ROI anzeigen“ bleibt "
        "der Hauptschalter"),
    "main.table.roi_tip": (
        "Die ROIs dieses Spektrums im Plot einfärben (braucht „ROI "
        "anzeigen“). Die ROI-Auswertung listet sie in jedem Fall."),
    "main.table.show_all_rois": "ROIs aller Spektren zeigen",
    "main.table.show_all_rois_tip": "„ROI“ in jeder Zeile anhaken",
    "main.table.hide_all_rois": "ROIs aller Spektren ausblenden",
    "main.table.hide_all_rois_tip": "Haken bei „ROI“ in jeder Zeile entfernen",
    "main.table.roi_hidden_note": (
        "Im Plot nicht eingefärbt: der Schalter „ROI“ dieses Spektrums ist "
        "aus."),
    # --- Nuclides, own NucDB lines (labels.NUCLIDES, A026)
    "nuclides.possible": "Mögliche Nuklide",
    "nuclides.possible_tip": (
        "NucDB-Linien der Bibliotheksnuklide nahe dem Schwerpunkt, mit "
        "Escape-Peaks und Sonderlinien (511/1022 keV, Pb-Röntgenlinien); "
        "beste Übereinstimmung zuerst"),
    "nuclides.add_peak": "Peak zu Nuklid hinzufügen…",
    "nuclides.add_peak_tip": (
        "Diesen Peak als eigene Gammalinie eines Nuklids in der gemeinsamen "
        "NucDB-Benutzerdatenbank speichern (fragt vorher)"),
    "nuclides.add_peak_title": "Peak zu Nuklid hinzufügen",
    "nuclides.add_peak_short": "Peak zu Nuklid…",
    "nuclides.add_peak_ok": "Zu NucDB hinzufügen…",
    "nuclides.nuclide": "Nuklid",
    "nuclides.nuclide_tip": (
        "Beliebiges NucDB-Nuklid — tippen zum Suchen; die Liste beginnt mit "
        "den möglichen Nukliden des Peaks"),
    "nuclides.energy": "Energie [keV]",
    "nuclides.energy_sigma": "± σ [keV]",
    "nuclides.intensity": "Intensität [%]",
    "nuclides.intensity_placeholder": "unbekannt",
    "nuclides.intensity_tip": (
        "Emissionswahrscheinlichkeit je Zerfall in Prozent, z. B. 15.3 oder "
        "15.3(4); leer = unbekannt"),
    "nuclides.note": "Notiz",
    "nuclides.from_fit": "aus einem Gauß-Fit der ROI",
    "nuclides.from_centroid": (
        "der ROI-Schwerpunkt (der Fit konvergierte nicht)"),
    "nuclides.shared": (
        "Gespeichert in der gemeinsamen NucDB-Benutzerdatenbank: gilt für "
        "ALLE Programme, die NucDB nutzen (plotSPE, ActivityPartitioner, …)."),
    "nuclides.no_intensity": (
        "Ohne Intensität wird die Linie in der Zerfallskorrektur nicht "
        "angeboten (sie braucht eine)."),
    "nuclides.no_calibration": (
        "Peak zu Nuklid hinzufügen: das Spektrum hat keine "
        "Energiekalibrierung — die Nukliddatenbank braucht keV."),
    "nuclides.uncalibrated": "— (unkalibriert)",
    "nuclides.uncalibrated_tip": (
        "Das Spektrum hat keine Energiekalibrierung (die angezeigten Energien "
        "sind Kanäle): es werden keine Nuklide vorgeschlagen. Erst "
        "kalibrieren (Auswertung > Energiekalibrierung…)."),
    "nuclides.no_roi": (
        "Keine ROI — erst eine markieren (Einfg) oder Peaks suchen"),
    "nuclides.unknown_nuclide": "%s ist kein Nuklid der Datenbank.",
    "nuclides.bad_number": "%s: keine Zahl.",
    "nuclides.confirm_title": "Gemeinsame NucDB-Benutzerdatenbank",
    "nuclides.confirm_add": (
        "Die Linie %s zu %s in der gemeinsamen NucDB-Benutzerdatenbank "
        "hinzufügen?\n"
        "\n"
        "%s\n"
        "Eine eigene Linie von %s bei derselben Energie (±1 eV) wird ersetzt."),
    "nuclides.confirm_remove": (
        "Die eigene Linie %.3f keV von %s aus der gemeinsamen "
        "NucDB-Benutzerdatenbank entfernen?\n"
        "\n"
        "%s"),
    "nuclides.confirm_half_life": (
        "%s als eigene Halbwertszeit von %s in der gemeinsamen "
        "NucDB-Benutzerdatenbank speichern? Sie ersetzt den zentralen Wert.\n"
        "\n"
        "%s"),
    "nuclides.added": (
        "Linie %s keV von %s in der NucDB-Benutzerdatenbank gespeichert"),
    "nuclides.decay_hidden": (
        "Eigene NucDB-Linien ohne Intensität (%s keV) werden nicht angeboten "
        "— die Zerfallskorrektur braucht eine."),
    "nuclides.not_written": "Nichts geschrieben.",
    "nuclides.library_title": "Nuklidbibliothek",
    "nuclides.search": "Suche",
    "nuclides.search_placeholder": (
        "Name oder Element, z. B. Co-60, 60Co, cobalt"),
    "nuclides.available": "NucDB-Nuklide (T½ ≥ 1 s)",
    "nuclides.library": "Bibliothek",
    "nuclides.add": "Hinzufügen →",
    "nuclides.remove": "← Entfernen",
    "nuclides.reset": "Auf Standard zurücksetzen",
    "nuclides.reset_tip": "Die 20 Nuklide, die plotSPE immer hatte",
    "nuclides.library_empty": (
        "Die Bibliothek darf nicht leer sein — mindestens ein Nuklid behalten "
        "oder „Auf Standard zurücksetzen“ verwenden."),
    "nuclides.own_entry": "eigener Eintrag",
    "nuclides.own_half_life": "eigene Halbwertszeit",
    "nuclides.not_in_db": "nicht in der Datenbank",
    "nuclides.details": "Gewähltes Nuklid",
    "nuclides.chain": "Kette %s",
    "nuclides.no_chain": "keine Kette",
    "nuclides.lines": "%d Gammalinien ≥ 0.5 %%",
    "nuclides.own_lines": "Eigene Linien (NucDB-Benutzerdatenbank)",
    "nuclides.own_line_no_intensity": (
        "Intensität unbekannt — in der Zerfallskorrektur nicht angeboten"),
    "nuclides.remove_line": "Eigene Linie entfernen…",
    "nuclides.own_half_life_label": "Eigene Halbwertszeit",
    "nuclides.own_half_life_placeholder": (
        "z. B. 1925.3(3) d, 65.94 h oder eine Zerfallskonstante 2.9e-6 1/s"),
    "nuclides.save_half_life": "In Benutzerdatenbank speichern…",
    "nuclides.half_life_stored": "Eigene Halbwertszeit von %s gespeichert",
    "nuclides.line_removed": "Eigene Linie %.3f keV von %s entfernt",
    "nuclides.count": "%d von %d",
    # --- Analysis > Batch evaluation (labels.BATCH_EVAL, A024)
    "dialog.batch_eval.title": "Batch-Auswertung",
    "dialog.batch_eval.intro": (
        "Wertet alle angehakten Spektren der Liste in EINE Tabelle aus. Die "
        "Einstellungen werden gespeichert und auch von den Automatik-Modi "
        "„Auto peak evaluation“ und „Auto ROI evaluation“ verwendet."),
    "dialog.batch_eval.mode": "Was ausgewertet wird",
    "dialog.batch_eval.mode_peaks": "Peaks bei Zielenergien",
    "dialog.batch_eval.mode_peaks_tip": (
        "Je Spektrum und Zielenergie: der nächste Peak innerhalb der Toleranz "
        "— Gauß-Fit und Roh-Counts"),
    "dialog.batch_eval.mode_rois": "ROIs der Dateien",
    "dialog.batch_eval.mode_rois_tip": (
        "Jede in der Datei gespeicherte ROI ($ROI): Roh-Counts und die darin "
        "gefundenen Peaks"),
    "dialog.batch_eval.targets": "Zielenergien",
    "dialog.batch_eval.energy": "Energie [keV]",
    "dialog.batch_eval.row_tolerance": "Toleranz [keV]",
    "dialog.batch_eval.row_tolerance_tip": (
        "Optional — leer: die Toleranz für alle"),
    "dialog.batch_eval.add": "Hinzufügen",
    "dialog.batch_eval.remove": "Entfernen",
    "dialog.batch_eval.parameters": "Parameter",
    "dialog.batch_eval.tolerance": "Toleranz [keV]",
    "dialog.batch_eval.tolerance_tip": (
        "Ein Peak wird innerhalb ± dieses Werts um jede Zielenergie gesucht "
        "(Zeilen mit eigener Toleranz verwenden ihre)"),
    "dialog.batch_eval.fwhm": "Erwartete FWHM [keV]",
    "dialog.batch_eval.fwhm_tip": "Breite der Peaks, die die Suche erwartet",
    "dialog.batch_eval.threshold": "Suchschwelle",
    "dialog.batch_eval.threshold_tip": (
        "Signifikanz, die ein Treffer braucht (in Sigma)"),
    "dialog.batch_eval.width": "Auswertebreite [± FWHM]",
    "dialog.batch_eval.width_tip": (
        "Peak-Modus: die Counts werden über Schwerpunkt ± so viele FWHM "
        "summiert (plus die Untergrund-Randkanäle)"),
    "dialog.batch_eval.format": "Ausgabe",
    "dialog.batch_eval.format_txt": "Text (.txt, tabulatorgetrennt)",
    "dialog.batch_eval.format_xlsx": "Excel-Arbeitsmappe (.xlsx)",
    "dialog.batch_eval.evaluate": "Auswerten…",
    "dialog.batch_eval.evaluate_tip": (
        "Ziel der Tabelle wählen, dann die angehakten Spektren auswerten"),
    "dialog.batch_eval.close": "Schließen",
    "dialog.batch_eval.spectra": "%d angehakte Spektren",
    "dialog.batch_eval.no_spectra": (
        "Kein angehaktes Spektrum — erst Spektren hinzufügen oder anhaken."),
    "dialog.batch_eval.save_title": "Batch-Auswertung speichern",
    "dialog.batch_eval.filter_txt": "Text (*.txt)",
    "dialog.batch_eval.filter_xlsx": "Excel-Arbeitsmappe (*.xlsx)",
    "dialog.batch_eval.bad_number": "%s: keine positive Zahl.",
    "dialog.batch_eval.bad_energy": "Zielenergie %s: keine Zahl.",
    "dialog.batch_eval.progress": "Batch-Auswertung: Spektrum %d von %d — %s",
    "dialog.batch_eval.result": (
        "%d Spektren, %d Zeilen — gefunden %d, nicht gefunden %d, andere %d. "
        "Gespeichert als %s"),
    "dialog.batch_eval.done": "Batch-Auswertung gespeichert: %s",
    "dialog.batch_eval.preview": "Ergebnis",
    # --- Automation at start (labels.AUTOMATION, A027/A031)
    "dialog.automation.group": "— %s —",
    "dialog.automation.parameters": "Parameter der Aktion",
    "dialog.automation.parameters_tip": (
        "In der Konfiguration gespeichert; die Fenster, die dieselbe Aktion "
        "von Hand ausführen, verwenden (und speichern) sie auch"),
    "dialog.automation.rebin_factor": "Rebin-Faktor",
    "dialog.automation.rebin_factor_tip": (
        "Zu einem Kanal zusammengefasste Kanäle (ganze Zahl >= 2) — Spektren "
        "> Rebinning… fragt damit und speichert den gewählten"),
    "dialog.automation.rebin_factor_placeholder": "nötig, z. B. 2",
    "dialog.automation.peak_threshold": "Schwelle der Peaksuche [Sigma]",
    "dialog.automation.peak_threshold_tip": (
        "Signifikanz, die ein Peak braucht — gilt auch für Auswertung > Peaks "
        "suchen (als ROIs); leer = 3"),
    "dialog.automation.peak_threshold_placeholder": "3",
    "dialog.automation.peak_fwhm": "Erwartete Peak-FWHM [Kanäle]",
    "dialog.automation.peak_fwhm_tip": (
        "Breite der Peaks, die die Suche erwartet — gilt auch für Auswertung "
        "> Peaks suchen (als ROIs); leer = 4"),
    "dialog.automation.peak_fwhm_placeholder": "4",
    "dialog.automation.decay_target": "Zielzeit",
    "dialog.automation.decay_target_tip": (
        "Zeitpunkt, für den Zählraten und Aktivitäten berechnet werden, bei "
        "Spektren ohne eigene Zielzeit (der Zerfallsdialog speichert hier "
        "seine letzte)"),
    "dialog.automation.decay_target_placeholder": "JJJJ-MM-TT HH:MM:SS",
    "dialog.automation.required": "%s: für diese Aktion nötig.",
    "dialog.automation.not_saved": "Nicht gespeichert — %s",
    # --- Menus and entries added by A039
    "menu.language": "Sprache (Language)",
    "menu.recent_none": "(noch keine)",
    "action.lang_en": "English",
    "action.lang_de": "Deutsch",
    # --- Messages that name menu entries (A033)
    "msg.output_name_note": (
        "Der Name ist der Ausgabename: {menu} > {action} > Dateiname "
        "({save_plot} setzt ihn auch)."),
    # --- Main window: title, the Display and Analysis boxes (A039)
    "main.title_unread": " (Einstellungsdatei nicht gelesen — Standardwerte)",
    "main.spectra_group": (
        "Spektren  (Spektren oder eine .json-Konfiguration hierher ziehen)"),
    "main.display_group": "Darstellung",
    "main.plot_style": "Plotstil",
    "main.plot_mode": "Plotmodus",
    "main.x_axis": "x-Achse",
    "main.x_label": "x-Beschriftung",
    "main.x_range": "x-Bereich",
    "main.y_label": "y-Beschriftung",
    "main.y_range": "y-Bereich",
    "main.min": "min",
    "main.max": "max",
    "main.display_roi": "ROI anzeigen",
    "main.grid": "Gitter",
    "main.logscale": "y logarithmisch",
    "main.divliv": "Durch Livetime teilen",
    "main.divliv_tip": (
        "Counts je Sekunde Livetime — im Plot, in der ROI-Tabelle und in den "
        "Datenexporten"),
    "main.roi_colour": "ROI-Farbe",
    "main.plotstyle.standard": "Standard",
    "main.plotstyle.standard_filled": "Standard gefüllt",
    "main.plotstyle.steps": "Stufen",
    "main.plotstyle.filled_steps": "Gefüllte Stufen",
    "main.plotstyle.impulses": "Impulse",
    "main.plotstyle.surprise": "Überraschung",
    "main.plot_mode.single": "Ein Plot",
    "main.plot_mode.multiple": "Mehrere Plots",
    "main.plot_axis.energy": "Energie",
    "main.plot_axis.channels": "Kanäle",
    "main.analysis_group": "Auswertung",
    "main.eff_label": "Effizienz für neue Spektren",
    "main.eff_tip": (
        "Effizienz-Divisor, den ein neu geladenes Spektrum bekommt"),
    "main.eff_scalar": "Skalar",
    "main.eff_curve": "Kurve",
    "main.eff_mode_tip": (
        "Modus, den ein neu geladenes Spektrum bekommt. Skalar: durch den "
        "Wert teilen.  Kurve: kanalweise durch die eigene Effizienzkurve des "
        "Spektrums teilen, sonst durch die gemeinsame (Menü Auswertung)."),
    "main.eff_apply": "Auf alle anwenden",
    "main.eff_apply_tip": (
        "Diesen Effizienzwert und Modus in jede Spektrenzeile schreiben"),
    # A044: die gemeinsame Kurve — gefittet oder eine eingebaute Vorgabe
    "main.eff_source_label": "Gemeinsame Kurve",
    "main.eff_source_fitted": "Gefittete Kurve",
    "main.eff_source_preset": "Vorgabe: {name}",
    "main.eff_source_tip": (
        "Die Kurve jedes Spektrums im Kurvenmodus ohne eigene Kurve: die in "
        "Auswertung › Effizienzkurve… gefittete Kurve oder eine eingebaute "
        "Vorgabe (mit ihren Koeffizienten gespeichert)."),
    "main.eff_source_info": (
        "Grad {degree}, {e_min:g}–{e_max:g} keV"),
    "main.eff_source_info_tip": (
        "{name}: {description}. Gültig von {e_min:g} bis {e_max:g} keV — "
        "Kanäle außerhalb bleiben unkorrigiert."),
    # --- Main window: preview (A039)
    "main.preview_placeholder": "Hier erscheint die Vorschau.",
    "main.fullscreen_tip": "Vollbild (F11)",
    "main.inset_tip": (
        "Gesamtspektrum — klicken, um dorthin zu springen; am oberen Rand "
        "ziehen zum Verschieben, an Kanten/Ecken zum Ändern der Größe"),
    "main.selector_title": "Spektren",
    "main.roi_mark": "ROI: Markieren",
    "main.roi_unmark": "ROI: Entmarkieren",
    "main.roi_off": "ROI: Aus",
    "main.keys.wheel": "Rad",
    "main.keys.ctrl_wheel": "Strg/⌘ Rad",
    "main.keys.marker": "Marker (halten: schneller)",
    "main.keys.next_roi": "nächste ROI",
    "main.keys.y_zoom": "y-Zoom",
    "main.keys.x_zoom": "x-Zoom",
    "main.keys.x_zoom_pointer": "x-Zoom am Zeiger",
    "main.keys.pan": "verschieben",
    "main.keys.log_y": "y log",
    "main.keys.auto_y": "y auto",
    "main.keys.center": "zentrieren",
    "main.keys.full": "alles",
    "main.keys.roi_at_marker": "ROI am Marker",
    "main.keys.remove_roi": "ROI entfernen",
    "main.keys.mark_mode": "Markiermodus",
    "main.keys.mark": "markieren",
    "main.keys.exit": "Vollbild verlassen",
    "main.keys_accessible": "Tastenkürzel der Vorschau: {keys}",
    # --- Main window: ROI panel and the ROI card (A039)
    "main.roi_group": "ROI-Auswertung",
    "main.roi_group_tip": (
        "Netto = Brutto − linearer Untergrund aus den ersten/letzten 3 "
        "Kanälen der ROI"),
    "main.roi_decay": "Aktivität / Rate zur Zeit…",
    "main.roi_decay_tip": (
        "Zählrate und Aktivität der gewählten ROI zu einem beliebigen "
        "Zeitpunkt — zerfallskorrigiert ({shortcut}; Doppelklick auf eine "
        "Zeile)"),
    "main.roi_apply": "Benutzer-ROIs → alle",
    "main.roi_apply_tip": (
        "Die Benutzer-ROIs des Referenzspektrums auf jedes aktive Spektrum "
        "kopieren (dort zusammengeführt)"),
    "main.roi_col.file": "Datei",
    "main.roi_col.roi": "ROI",
    "main.roi_col.range_ch": "Bereich [ch]",
    "main.roi_col.range_kev": "Bereich [keV]",
    "main.roi_col.gross": "Brutto",
    "main.roi_col.bkg": "Untergr.",
    "main.roi_col.net": "Netto",
    "main.roi_col.sigma": "±σ",
    "main.roi_col.centroid_kev": "Schwerpunkt [keV]",
    "main.roi_col.fwhm_kev": "FWHM [keV]",
    "main.roi_col.rate": "Rate [1/s]",
    "main.roi_col.net_eff": "Netto/ε",
    "main.roi_col.net_eff_sigma": "±σ/ε",
    "main.roi_centroid_tip": "Schwerpunkt: Kanal {ch:.2f}",
    "main.roi_fwhm_tip": "FWHM: {fwhm:.2f} Kanäle",
    "main.roi_net_eff_tip": (
        "Netto geteilt durch die Effizienz dieses Spektrums ε = {eff:.6g} "
        "(Kurve: bei der Schwerpunktenergie)"),
    "main.card.title": "{file} — {kind} {n}",
    "main.card.roi": "ROI",
    "main.card.user_roi": "Benutzer-ROI",
    "main.card.centroid_ch": "Schwerpunkt [ch]",
    "main.card.background": "Untergrund",
    "main.card.net": "Netto ± σ",
    "main.card.net_eff": "Netto/ε ± σ/ε",
    "main.card.fwhm_ch": "FWHM [ch]",
    "main.card.fwhm": "FWHM",
    "main.card.net_rate": "Nettorate [1/s]",
    "main.card.assigned": "Zugeordnet (Zerfallskorrektur)",
    "main.card.decay_hint": "Aktivität / Zählrate zum Zeitpunkt…: {shortcut}",
    # --- Main window: the spectrum table (A039)
    "main.table.col_file": "Datei",
    "main.table.col_browse": "Wählen",
    "main.table.col_colour": "Farbe",
    "main.table.col_line_style": "Linienstil",
    "main.table.col_legend": "Legende",
    "main.table.col_efficiency": "Effizienz",
    "main.table.col_axis": "y",
    "main.table.axis_header_tip": (
        "y-Achse jedes Spektrums: y1 (links) oder y2 (rechts)"),
    "main.table.empty_hint": (
        "Spektren (.spe) oder eine Konfiguration (.json) hierher ziehen\n"
        "oder auf ＋ Spektrum hinzufügen klicken"),
    "main.table.add": "+ Spektrum hinzufügen",
    "main.table.remove": "- Auswahl entfernen",
    "main.table.enable_tip": "Dieses Spektrum in den Plot aufnehmen",
    "main.table.browse_tip": "Spektrendatei(en) wählen",
    "main.table.colour_tip": "Kurvenfarbe",
    "main.table.legend_placeholder": "Legende",
    "main.table.handle_tip": "Ziehen zum Umsortieren",
    "main.table.up_tip": "Nach oben",
    "main.table.down_tip": "Nach unten",
    "main.table.remove_tip": "Zeile entfernen",
    "main.table.line_style.line": "Linie",
    "main.table.line_style.dashed": "gestrichelt",
    "main.table.line_style.dotted": "gepunktet",
    "main.table.line_style.dashdotted": "Strich-Punkt",
    "main.table.line_style.dotdotdashed": "Punkt-Punkt-Strich",
    "main.table.path_placeholder": "Pfad/zum/Spektrum.Spe",
    "main.table.path_tip": "Doppelklick, um einen Dateipfad einzutippen",
    "main.table.no_file": "keine Datei — Doppelklick oder Wählen",
    "main.table.eff_mode_tip": (
        "ε = Skalarmodus: die Counts durch den Wert teilen.\n"
        "ε(E) = Kurvenmodus: kanalweise durch die eigene Effizienzkurve "
        "dieses Spektrums teilen, sonst durch die gemeinsame (Auswertung → "
        "Effizienzkurve…).\n"
        "Klicken zum Umschalten."),
    "main.table.eff_edit_tip": (
        "Effizienz dieses Spektrums: seine Counts werden durch diesen Wert "
        "geteilt (Skalarmodus ε). Muss eine positive Zahl sein; alles andere "
        "zählt als 1."),
    "main.table.eff_value_tip": "Wert: {value}\n\n{tip}",
    "main.table.axis_tip_conversion": (
        "Die zweite y-Achse zeigt eine Umrechnung von y1 (Plot-Einstellungen "
        "› Achsen): jedes Spektrum wird gegen y1 gezeichnet. Die Einstellung "
        "dieser Zeile bleibt für „Eigene Spektren“ erhalten."),
    "main.table.axis_tip": (
        "y-Achse dieses Spektrums — klicken zum Umschalten.\n"
        "y1 = Hauptachse (links): y-Bereich und logarithmische Skala des "
        "Hauptfensters.\n"
        "y2 = zweite Achse (rechts): Bereich, logarithmische Skala, "
        "Teilstriche und Beschriftung in Plot-Einstellungen → Zweite "
        "y-Achse.\n"
        "Beliebig viele Spektren können auf y2 liegen."),
    # --- Peak fit dialog (peaks_ui.PeakFitDialog, A040)
    "dialog.peak_fit.title": "Peak-Fit",
    "dialog.peak_fit.converged": "konvergiert",
    "dialog.peak_fit.not_converged": "nicht konvergiert",
    "dialog.peak_fit.peak": "Peak",
    "dialog.peak_fit.centroid": "Schwerpunkt",
    "dialog.peak_fit.fwhm": "FWHM",
    "dialog.peak_fit.net_area": "Nettofläche",
    "dialog.peak_fit.net_rate": "Nettorate",
    "dialog.peak_fit.activity": "Aktivität / Rate zur Zeit…",
    "dialog.peak_fit.activity_tip": (
        "Zählrate und Aktivität dieses Peaks zu einem beliebigen Zeitpunkt "
        "(zerfallskorrigiert)"),
    # --- Batch evaluation: columns of the result preview (A040)
    "dialog.batch_eval.col_file": "Datei",
    "dialog.batch_eval.col_target": "Ziel [keV]",
    "dialog.batch_eval.col_roi": "ROI",
    "dialog.batch_eval.col_peak": "Peak",
    "dialog.batch_eval.col_centroid": "Schwerpunkt [keV]",
    "dialog.batch_eval.col_fwhm": "FWHM [keV]",
    "dialog.batch_eval.col_net": "Netto",
    "dialog.batch_eval.col_net_sigma": "Netto-σ",
    "dialog.batch_eval.col_net_rate": "Nettorate [1/s]",
    "dialog.batch_eval.col_status": "Status",
    "dialog.batch_eval.col_note": "Hinweis",
    # --- Activity / count rate at time (decay_ui.DecayDialog, A040)
    "dialog.decay.no_stamp": "— Zeitstempel eingeben —",
    "dialog.decay.not_finite": "%s ist keine endliche Zahl",
    "dialog.decay.not_positive": "%s ist keine positive Zahl",
    "dialog.decay.negative": "%s ist negativ",
    "dialog.decay.title": "Aktivität / Zählrate zum Zeitpunkt",
    "dialog.decay.copy": "In die Zwischenablage kopieren",
    "dialog.decay.save": "Speichern",
    "dialog.decay.prefill_failed": (
        "Die gespeicherten Werte ließen sich nicht übernehmen: %s"),
    "dialog.decay.info_centroid": ", Schwerpunkt %.2f keV",
    "dialog.decay.info": (
        "<b>%s</b> — %s, Kanäle %d–%d%s<br>Nettofläche %.1f%s (%s) · "
        "Livetime %g s · Realtime %g s · Totzeit %.2f %%"),
    "dialog.decay.stamp_group": "Zeitstempel der Messung",
    "dialog.decay.stamp_is_start": "ist der Start",
    "dialog.decay.stamp_is_end": "ist das Ende",
    "dialog.decay.stamp_from_file": "Aus der Datei",
    "dialog.decay.stamp_from_file_tip": (
        "$DATE_MEA des Spektrums verwenden (der Start)"),
    "dialog.decay.nuclide": "Nuklid",
    "dialog.decay.candidates": "Kandidaten",
    "dialog.decay.custom_name": "Name",
    "dialog.decay.custom_half_life": "Halbwertszeit",
    "dialog.decay.sigma_optional": "σ (optional)",
    "dialog.decay.custom_p": "pγ in % (optional)",
    "dialog.decay.custom_energy": "Linie keV (optional)",
    "dialog.decay.name": "Name",
    "dialog.decay.eff_group": "Effizienz bei der Linienenergie",
    "dialog.decay.eff_placeholder": "ε eingeben (optional)",
    "dialog.decay.target_group": "Zielzeit",
    "dialog.decay.target_start": "Start",
    "dialog.decay.target_end": "Ende",
    "dialog.decay.target_now": "Jetzt",
    "dialog.decay.candidates_within": "%d innerhalb %g keV",
    "dialog.decay.note_stored": "gespeicherte Zuordnung",
    "dialog.decay.note_auto": (
        "automatisch zugeordnet (die einzige Linie innerhalb %g keV)"),
    "dialog.decay.note_ambiguous": (
        "mehrdeutig: %d Kandidaten — einen wählen (oder ein beliebiges "
        "Nuklid, oder Benutzerdefiniert)"),
    "dialog.decay.note_no_library": (
        "keine Nuklidbibliothek — %s Benutzerdefiniert verwenden."),
    "dialog.decay.database_empty": "die Nukliddatenbank ist leer.",
    "dialog.decay.note_no_calibration": (
        "keine Energiekalibrierung — das Nuklid wählen (oder "
        "Benutzerdefiniert)"),
    "dialog.decay.note_no_line": (
        "keine Bibliothekslinie innerhalb %g keV — das Nuklid wählen (oder "
        "Benutzerdefiniert)"),
    "dialog.decay.stamp_before_1900": (
        "$DATE_MEA liegt vor 1900 — den Zeitstempel selbst eingeben"),
    "dialog.decay.no_timestamp": "kein Zeitstempel",
    "dialog.decay.stamp_from_date_mea": (
        "aus $DATE_MEA (der Start der Messung)"),
    "dialog.decay.choose_nuclide": "ein Nuklid wählen",
    "dialog.decay.enter_half_life": (
        "die Halbwertszeit des benutzerdefinierten Nuklids eingeben"),
    "dialog.decay.p_at_most_100": (
        "die Emissionswahrscheinlichkeit ist höchstens 100 %"),
    "dialog.decay.choose_line": "eine Linie wählen",
    "dialog.decay.stamp_user": (
        "Ihre Eingabe (hat nach dem Speichern Vorrang vor $DATE_MEA)"),
    "dialog.decay.no_stamp_yet": "Kein Zeitstempel — zuerst eingeben",
    "dialog.decay.end_outside": "Das Ende liegt außerhalb des Kalenders",
    "dialog.decay.could_not_compute": "nicht berechenbar: %s",
    "dialog.decay.eff_unknown": (
        "ε %s — die Aktivität ist nicht bestimmbar; ε eingeben, um sie zu "
        "erhalten"),
    "dialog.decay.p_unknown": "pγ unbekannt",
    "dialog.decay.r_spectrum": "Spektrum: %s, %s (Kanäle %d–%d)",
    "dialog.decay.r_net_area": (
        "Nettofläche: %.6g%s (%s); Livetime %g s, Realtime %g s"),
    "dialog.decay.r_nuclide": "Nuklid: %s%s%s, T½ = %s, %s",
    "dialog.decay.r_custom": " (benutzerdefiniert)",
    "dialog.decay.r_nuclide_data": "Nukliddaten: %s",
    "dialog.decay.r_start_outside": (
        "Start: Zeitstempel minus Realtime liegt außerhalb des Kalenders — "
        "die Zielzeit braucht einen Start"),
    "dialog.decay.r_start_none": (
        "Start: kein Zeitstempel — die Zielzeit braucht einen"),
    "dialog.decay.r_start_end": (
        "Start: %s, Ende: %s (Zeitstempel angegeben als %s%s)"),
    "dialog.decay.r_outside_calendar": "außerhalb des Kalenders",
    "dialog.decay.r_given_end": "Ende",
    "dialog.decay.r_given_start": "Start",
    "dialog.decay.r_from_date_mea": ", aus $DATE_MEA",
    "dialog.decay.r_factor": "Messfaktor λ·t_real/(1−e^(−λ·t_real)) = %.7g",
    "dialog.decay.r_efficiency": "Effizienz: %s",
    "dialog.decay.r_unknown": "unbekannt (%s)",
    "dialog.decay.r_at_start": "Start",
    "dialog.decay.r_at_end": "Ende",
    "dialog.decay.r_at_target": "Zielzeit %s",
    "dialog.decay.r_not_representable": "nicht darstellbar (%s)",
    "dialog.decay.r_rate": "Zählrate bei %s: %s",
    "dialog.decay.r_not_determinable": "nicht bestimmbar (%s)",
    "dialog.decay.r_activity": "Aktivität bei %s: %s",
    "dialog.decay.r_note": "Hinweis: ",
    "dialog.decay.nothing_to_copy": "Noch nichts zu kopieren",
    "dialog.decay.copied": "In die Zwischenablage kopiert",
    "dialog.decay.not_saved": "Nicht gespeichert — %s",
    "dialog.decay.saved": "Gespeichert für %s, %s",
    # --- Activity / count rate at time: the nuclide list (A040)
    "dialog.decay.choose": "— wählen —",
    "dialog.decay.custom": "Benutzerdefiniert…",
    # --- Activity / count rate at time: the peak area (A040)
    "dialog.decay.source_roi": "ROI-Statistik",
    "dialog.decay.source_fit": "Gauß-Fit",
    "dialog.decay.peak": "Peak",
    "dialog.decay.fit_peak": "Fit-Peak %d",
    # --- Energy calibration and efficiency curve (calibration_ui, A040)
    "dialog.calibration.not_a_number": "Zeile %d: %r ist keine Zahl",
    "dialog.calibration.line_missing_colon": "Zeile %d: ':' fehlt",
    "dialog.calibration.line_not_numeric": (
        "Zeile %d: Koeffizient ist keine Zahl"),
    "dialog.calibration.line_too_few": "Zeile %d: mindestens k0 k1 nötig",
    "dialog.energy_cal.title": "Energiekalibrierung",
    "dialog.energy_cal.file": "Spektrumdatei",
    "dialog.energy_cal.centroids": "ROI-Schwerpunkte  (σ ≈ FWHM / 2.355)",
    "dialog.energy_cal.add_centroid": "Schwerpunkt als Punkt übernehmen",
    "dialog.calibration.nuclide": "Nuklid",
    "dialog.energy_cal.suggest": "Vorschlagen",
    "dialog.energy_cal.suggest_tip": (
        "Die Schwerpunkte oben mit den Linien dieses Nuklids abgleichen "
        "(Konsens der Steigung) und die Punktetabelle mit der Zuordnung "
        "füllen"),
    "dialog.energy_cal.points": "Kalibrierpunkte",
    "dialog.calibration.add_point": "Punkt hinzufügen",
    "dialog.calibration.remove_selected": "Auswahl entfernen",
    "dialog.calibration.fit_group": "Fit",
    "dialog.calibration.degree": "Grad",
    "dialog.calibration.fit": "Fitten",
    "dialog.energy_cal.import": "Kalibrierliste importieren…",
    "dialog.energy_cal.export": "Kalibrierliste exportieren…",
    "dialog.energy_cal.remove": "Override entfernen",
    "dialog.energy_cal.apply": "Anwenden",
    "dialog.energy_cal.apply_tip": (
        "Die aktuellen Punkte fitten und das Ergebnis als Kalibrier-Override "
        "dieser Datei setzen (die .spe-Datei wird nicht verändert)"),
    "dialog.calibration.close": "Schließen",
    "dialog.energy_cal.no_override": "kein Override",
    "dialog.energy_cal.override_active": "Override aktiv: ",
    "dialog.energy_cal.row_incomplete": (
        "Zeile %d: Kanal und Energie sind beide nötig"),
    "dialog.energy_cal.select_centroid": "Zuerst einen Schwerpunkt auswählen.",
    "dialog.energy_cal.centroid_added": (
        "Schwerpunkt übernommen — seine Energie in keV eingeben."),
    "dialog.energy_cal.no_library": "Keine Nuklidbibliothek: %s",
    "dialog.energy_cal.need_nuclide": (
        "Ein Nuklid und mindestens ein ROI-Schwerpunkt nötig."),
    "dialog.energy_cal.no_consensus": (
        "Kein Konsens zwischen den Schwerpunkten und den Linien von %s — die "
        "Energien von Hand zuordnen."),
    "dialog.energy_cal.matched": (
        "%d von %d Schwerpunkten den Linien von %s zugeordnet — nach Bedarf "
        "ändern, dann Fitten."),
    "dialog.calibration.fit_failed": "Fit fehlgeschlagen: %s",
    "dialog.energy_cal.residual_tip": "|Residuum| > 3 σ_fit",
    "dialog.calibration.fitted": "%d Punkte gefittet.",
    "dialog.energy_cal.no_file": "Keine Spektrumdatei ausgewählt.",
    "dialog.energy_cal.cubic": (
        "Ein Fit 3. Grades lässt sich nicht anwenden: der Plot rechnet mit "
        "der quadratischen Form (k0, k1, k2). Die Residuen hier ansehen oder "
        "mit Grad ≤ 2 neu fitten."),
    "dialog.energy_cal.applied": (
        "Override auf %s angewandt — Plot, ROI-Auswertung und Marker nutzen "
        "ihn jetzt."),
    "dialog.energy_cal.removed": (
        "Override entfernt — %s nutzt wieder die Kalibrierung der Datei."),
    "dialog.energy_cal.nothing_to_export": (
        "Noch keine Overrides zum Exportieren."),
    "dialog.energy_cal.export_title": "Kalibrierliste exportieren",
    "dialog.energy_cal.wrote_dropped": (
        "%d Kalibrierung(en) nach %s geschrieben — %d weggelassen (gleicher "
        "Dateiname in verschiedenen Ordnern)"),
    "dialog.energy_cal.wrote": "%d Kalibrierung(en) nach %s geschrieben",
    "dialog.energy_cal.import_title": "Kalibrierliste importieren",
    "dialog.energy_cal.import_failed": "Import fehlgeschlagen: %s",
    "dialog.energy_cal.imported": (
        "%d Kalibrierung(en) aus %s angewandt (über den Dateinamen "
        "zugeordnet)."),
    "dialog.energy_cal.import_cubic": (
        " Nicht angewandt - kubisch, der Plot nutzt höchstens k0 k1 k2: %s."),
    "dialog.efficiency.preview_empty": (
        "log ε über log E — fitten, um die Kurve zu sehen"),
    "dialog.efficiency.title": "Effizienzkurve",
    "dialog.efficiency.target": "Kurve für",
    "dialog.efficiency.target_own": "dieses Spektrum (%s)",
    "dialog.efficiency.target_shared": (
        "gemeinsam (alle Spektren ohne eigene Kurve)"),
    "dialog.efficiency.points": "Stützstellen",
    "dialog.efficiency.source": "Gemeinsame Kurve",
    "dialog.efficiency.load_preset": "Vorgabe-Punkte laden",
    "dialog.efficiency.load_preset_tip": (
        "Die Stützstellen der gewählten Vorgabe in die Tabelle übernehmen "
        "und ihren Grad setzen — Fitten/Anwenden speichert dann dieselbe "
        "Kurve für das Ziel (z. B. als eigene Kurve dieses Spektrums)."),
    "dialog.efficiency.preset_loaded": (
        "{count} Punkte von {name} geladen (Grad {degree}) — Anwenden "
        "speichert die Kurve für das Ziel."),
    "dialog.efficiency.preset_chosen": (
        "Gemeinsame Kurve: {name} ({e_min:g}–{e_max:g} keV)."),
    "dialog.efficiency.fitted_chosen": "Gemeinsame Kurve: die gefittete Kurve.",
    "dialog.efficiency.shared_switched": (
        " Die gefittete Kurve ist wieder die gemeinsame Kurve (statt der "
        "Vorgabe)."),
    "dialog.efficiency.import_csv": "CSV importieren…",
    "dialog.efficiency.import_csv_tip": (
        "2–3 Spalten je Zeile: Energie [keV], Effizienz[, σ] — getrennt "
        "durch Komma, Semikolon oder Leerraum"),
    "dialog.efficiency.from_rois_group": "Aus ROIs (Referenzspektrum)",
    "dialog.efficiency.activity": "Aktivität [Bq]",
    "dialog.efficiency.from_rois": "Punkte aus ROIs hinzufügen",
    "dialog.efficiency.from_rois_hint": (
        "ε = N_net / (A · I_γ · t_live); die Aktivität gilt zur Messzeit — "
        "keine Zerfallskorrektur."),
    "dialog.efficiency.preview": "Kurvenvorschau (log-log)",
    "dialog.efficiency.outside": "Außerhalb des Bereichs:",
    "dialog.efficiency.outside_extrapolate": "ε extrapolieren (im Plot markiert)",
    "dialog.efficiency.outside_raw": "Counts ungeteilt lassen",
    "dialog.efficiency.outside_hide": "nicht anzeigen",
    "dialog.efficiency.outside_tip": (
        "Was ein Kanal eines Spektrums außerhalb des Energiebereichs seiner "
        "Effizienzkurve bekommt — für jedes durch eine Kurve geteilte Spektrum.\n"
        "extrapolieren: die Kurve über ihren Bereich hinaus fortgesetzt, solange "
        "ε zwischen 1/{below:g} des kleinsten ε der Kurve in ihrem Bereich und dem "
        "{above:g}-Fachen des größten bleibt, höchstens 1 (sonst bleibt der Kanal "
        "leer); der "
        "Plot schattiert diese Bereiche, die Exporte markieren sie.\n"
        "ungeteilt lassen: die Counts bleiben, wie sie sind (früher: ein Sprung "
        "der Einheit an der Grenze).\n"
        "nicht anzeigen: außerhalb des Bereichs wird nichts gezeichnet, die "
        "Exporte lassen diese Zellen leer."),
    "dialog.efficiency.outside_chosen": "Außerhalb des Kurvenbereichs: {rule}",
    "dialog.efficiency.remove": "Kurve entfernen",
    "dialog.efficiency.remove_tip": (
        "Die gespeicherte Kurve des gewählten Ziels entfernen (dieses "
        "Spektrum oder gemeinsam)"),
    "dialog.efficiency.apply": "Kurve anwenden",
    "dialog.efficiency.apply_tip": (
        "Die aktuellen Punkte fitten und die Kurve für das gewählte Ziel "
        "speichern; sie teilt die Counts jedes Spektrums, dessen Spalte "
        "Effizienz auf „Kurve“ steht"),
    "dialog.efficiency.row_incomplete": (
        "Zeile %d: Energie und Effizienz sind beide nötig"),
    "dialog.efficiency.import_title": "Effizienzpunkte importieren",
    "dialog.efficiency.import_failed": "CSV-Import fehlgeschlagen: %s",
    "dialog.efficiency.imported": "%d Punkt(e) aus %s importiert",
    "dialog.efficiency.enter_activity": (
        "Die Aktivität der Quelle in Bq eingeben."),
    "dialog.efficiency.no_reference": "Kein Referenzspektrum vorhanden.",
    "dialog.efficiency.no_calibration": (
        "Das Referenzspektrum hat keine Energiekalibrierung — zuerst "
        "kalibrieren (Auswertung → Energiekalibrierung…)."),
    "dialog.efficiency.no_livetime": (
        "Das Referenzspektrum hat keine Livetime."),
    "dialog.efficiency.unknown_nuclide": "Unbekanntes Nuklid %r.",
    "dialog.efficiency.from_rois_failed": "Aus ROIs fehlgeschlagen: %s",
    "dialog.efficiency.no_match": (
        "Keine ROI passt zu einer Linie von %s innerhalb %g keV."),
    "dialog.efficiency.from_rois_added": (
        "%d Punkt(e) aus den ROIs von %s hinzugefügt."),
    "dialog.efficiency.valid": "%s    gültig %.6g – %.6g keV",
    "dialog.efficiency.stored_active": (
        "Kurve für %s gespeichert und aktiv (seine Spalte Effizienz steht "
        "auf Kurve)."),
    "dialog.efficiency.stored_inactive": (
        "Kurve für %s gespeichert — seine Spalte Effizienz auf „Kurve“ "
        "stellen, um sie zu nutzen."),
    "dialog.efficiency.removed_own": (
        "Kurve von %s entfernt — im Kurvenmodus nutzt es die gemeinsame "
        "Kurve (oder, ohne sie, seinen Skalar)."),
    "dialog.efficiency.removed_shared": (
        "Gemeinsame Kurve entfernt — Spektren im Kurvenmodus ohne eigene "
        "Kurve nutzen ihren Skalar."),
    # --- Energy calibration and efficiency curve: table columns (A040)
    "dialog.calibration.col_channel": "Kanal",
    "dialog.calibration.col_channel_sigma": "σ ch",
    "dialog.calibration.col_energy": "Energie [keV]",
    "dialog.calibration.col_energy_sigma": "σ E",
    "dialog.calibration.col_label": "Bezeichnung",
    "dialog.calibration.col_e_given": "E gegeben [keV]",
    "dialog.calibration.col_e_fit": "E Fit [keV]",
    "dialog.calibration.col_residual": "Residuum [keV]",
    "dialog.calibration.col_efficiency": "Effizienz",
    "dialog.calibration.col_sigma": "σ",
    "dialog.calibration.col_eps_given": "ε gegeben",
    "dialog.calibration.col_eps_fit": "ε Fit",
    "dialog.calibration.col_residual_log": "Residuum (log)",
    "dialog.efficiency.shared_stored_one": (
        "Gemeinsame Kurve gespeichert — genutzt von %d Spektrum im "
        "Kurvenmodus ohne eigene Kurve."),
    "dialog.efficiency.shared_stored": (
        "Gemeinsame Kurve gespeichert — genutzt von %d Spektren im "
        "Kurvenmodus ohne eigene Kurve."),
    # --- Plot settings and Automation at start (widgets.py, A040)
    "dialog.plot_settings.title": "Plot-Einstellungen",
    "dialog.plot_settings.graph": "Graph",
    "dialog.plot_settings.title_tip": "Titel über dem Plot (leer: keiner)",
    "dialog.plot_settings.offset_tip": (
        "Jedes Spektrum um so viel mehr nach oben verschoben als das vorige"),
    "dialog.plot_settings.xoffset_tip": (
        "Jedes Spektrum um so viel mehr nach rechts verschoben als das vorige"),
    "dialog.plot_settings.graph_title": "Titel des Graphen",
    "dialog.plot_settings.offset": "Y-Versatz / Spektrum",
    "dialog.plot_settings.xoffset": "X-Versatz / Spektrum",
    "dialog.plot_settings.offset_note": (
        "Versätze summieren sich (1. Spektrum = 0) und verfälschen die "
        "laufende ROI-Auswertung — sie pausiert, solange ein Versatz gesetzt "
        "ist."),
    "dialog.plot_settings.legend": "Legende",
    "dialog.plot_settings.placement_tip": (
        "Wo die Legende sitzt (innen = im Plot)"),
    "dialog.plot_settings.legend_show": "Legende zeigen",
    "dialog.plot_settings.legend_box_default": "Vorgabe der Engine",
    "dialog.plot_settings.legend_box_box": "Rahmen",
    "dialog.plot_settings.legend_box_none": "Kein Rahmen",
    "dialog.plot_settings.legend_box_tip": (
        "Rahmen um die Legende. Vorgabe der Engine: gnuplot keiner, "
        "matplotlib ein Rahmen (Stil modern: keiner)"),
    "dialog.plot_settings.default": "Standard",
    "dialog.plot_settings.legend_font_size_tip": (
        "Schriftgröße der Legende in pt (leer: Vorgabe der Engine)"),
    "dialog.plot_settings.placement": "Lage",
    "dialog.plot_settings.legend_frame": "Rahmen",
    "dialog.plot_settings.font_size": "Schriftgröße [pt]",
    "dialog.plot_settings.text_lines": "Text && Linien",
    "dialog.plot_settings.font_tip": (
        "Nur gnuplot: Schrift von Titel, Achsenbeschriftungen, Tics und "
        "Legende, z. B. Arial (leer: Vorgabe des Terminals). matplotlib: "
        "Schriftfamilie im Reiter Engine"),
    "dialog.plot_settings.font_size_tip": (
        "Schriftgröße von Titel, Achsenbeschriftungen und Tics in pt (leer: "
        "Vorgabe der Engine)"),
    "dialog.plot_settings.line_width_tip": (
        "Breite der Spektrenkurven (1 = Standard; ROI-Überlagerungen "
        "skalieren in matplotlib mit)"),
    "dialog.plot_settings.font": "Schrift (nur gnuplot)",
    "dialog.plot_settings.line_width": "Linienbreite",
    "dialog.plot_settings.size": "Größe gespeicherter Plots",
    "dialog.plot_settings.inch": "Zoll",
    "dialog.plot_settings.size_tip": (
        "Breite und Höhe von PDF-/PNG-/PGF-Dateien (PNG: 100 Pixel je Zoll). "
        "Leer: die Größe der Engine (gnuplot 800×600 px / 5×3 in, matplotlib "
        "6.4×4.8 in)"),
    "dialog.plot_settings.width_height": "Breite × Höhe",
    "dialog.plot_settings.axes_group": (
        "Achsenbeschriftung, Sichtbarkeit && Farben"),
    "dialog.plot_settings.show_x1": "x1-Beschriftung zeigen",
    "dialog.plot_settings.show_y1": "y1-Beschriftung zeigen",
    "dialog.plot_settings.x1_colour": "X1-Farbe",
    "dialog.plot_settings.y1_colour": "Y1-Farbe",
    "dialog.plot_settings.x2_group": "Zweite x-Achse",
    "dialog.plot_settings.x2_note": (
        "Zeigt die Positionen der x-Achse in einer anderen Einheit (oben); "
        "Ticks und Bereich folgen der x-Achse. Kanäle — und die Energien "
        "eines Kanal-Plots — kommen aus der Kalibrierung des ersten "
        "geplotteten Spektrums."),
    "dialog.plot_settings.x2_unit_tip": (
        "Aus = nur die x2-Beschriftung, wie bisher"),
    "dialog.plot_settings.x2_auto": "Automatische Beschriftung",
    "dialog.plot_settings.x2_auto_tip": (
        "Beschriftung aus der Einheit, z. B. „Wavelength [pm]“; aus: der "
        "Text X2-Beschriftung unten"),
    "dialog.plot_settings.x2tics": "X2tics",
    "dialog.plot_settings.unit": "Einheit",
    "dialog.plot_settings.show_x2": "x2-Beschriftung zeigen",
    "dialog.plot_settings.x2_colour": "X2-Farbe",
    "dialog.plot_settings.x2_label": "X2-Beschriftung",
    "dialog.plot_settings.y2_group": "Zweite y-Achse",
    "dialog.plot_settings.y2_note": (
        "Eigene Spektren: Spektren, die in der Spektrenliste auf „y2“ "
        "stehen, werden gegen diese Achse geplottet (rechts); ihre "
        "Einstellungen sind unabhängig von der y-Achse des Hauptfensters. "
        "Die Vorschau-Tasten ↑↓ * / wirken auf y1. Oder die Achse zeigt "
        "eine Umrechnung von y1 (dieselbe Höhe in einer anderen Größe)."),
    "dialog.plot_settings.min": "min",
    "dialog.plot_settings.max": "max",
    "dialog.plot_settings.autoscale_tip": (
        "Leer oder * = automatisch skalieren"),
    "dialog.plot_settings.y2_range": "Y2-Bereich",
    "dialog.plot_settings.log_y2": "Log-Skala y2",
    "dialog.plot_settings.y2tics": "Y2tics",
    "dialog.plot_settings.show_y2": "y2-Beschriftung zeigen",
    "dialog.plot_settings.y2_colour": "Y2-Farbe",
    "dialog.plot_settings.y2_label": "Y2-Beschriftung",
    "dialog.plot_settings.y2_shows": "Zeigt",
    "dialog.plot_settings.y2_mode_tip": (
        "Eigene Spektren: die Spektren, die in der Liste auf „y2“ stehen, "
        "mit Bereich und Log-Skala unten. Umrechnung: dieselbe Höhe wie y1 "
        "in einer anderen Größe — z. B. die Aktivität neben der Zählrate."),
    "dialog.plot_settings.y2_mode_spectra": "Eigene Spektren (unabhängig)",
    "dialog.plot_settings.y2_mode_linear": "Umrechnung von y1: Faktor und Versatz",
    "dialog.plot_settings.y2_mode_formula": "Umrechnung von y1: Formel",
    "dialog.plot_settings.y2_mode_rate": "Vorgabe: Zählrate von y1",
    "dialog.plot_settings.y2_mode_activity": "Vorgabe: Aktivität von y1",
    "dialog.plot_settings.y2_rate_note": (
        "Zählrate des ersten geplotteten Spektrums: y2 = y / t_live (Faktor 1, "
        "wenn y1 schon Counts pro Sekunde zeigt)."),
    "dialog.plot_settings.y2_line_only": (
        "Gilt nur für die gewählte Linie (E, ε und I_γ hängen von der Energie "
        "ab)."),
    "dialog.plot_settings.y2_eff": "Effizienz ε",
    "dialog.plot_settings.y2_eff_number": "Zahl",
    "dialog.plot_settings.y2_eff_curve": "aus der Effizienzkurve bei E",
    "dialog.plot_settings.y2_eff_tip": (
        "Vollenergie-Nachweiswahrscheinlichkeit der Linie: eine Zahl über 0 "
        "und höchstens 1, oder aus der Effizienzkurve des ersten geplotteten "
        "Spektrums (seine eigene, sonst die gemeinsame) bei der Energie E. "
        "Entfällt, wenn y1 schon durch die Effizienz geteilt ist."),
    "dialog.plot_settings.y2_energy": "E [keV]",
    "dialog.plot_settings.y2_energy_tip": (
        "Energie der Linie in keV — dort wird ε aus der Kurve gelesen (mit "
        "einer Linie aus der Bibliothek: deren Energie)"),
    "dialog.plot_settings.y2_igamma": "Emissionswahrscheinlichkeit I_γ",
    "dialog.plot_settings.y2_igamma_number": "Zahl",
    "dialog.plot_settings.y2_igamma_library": "aus der Nuklid-Bibliothek",
    "dialog.plot_settings.y2_igamma_percent": "in %",
    "dialog.plot_settings.y2_igamma_fraction": "als Bruchteil (0…1)",
    "dialog.plot_settings.y2_igamma_tip": (
        "Gammas je Zerfall der Linie: in Prozent (z. B. 80 für eine Linie mit "
        "80 %) oder als Bruchteil (0,8) — wie neben dem Feld gewählt"),
    "dialog.plot_settings.y2_nuclide": "Nuklid",
    "dialog.plot_settings.y2_line": "Linie",
    "dialog.plot_settings.y2_activity_unit": "Einheit",
    "dialog.plot_settings.y2_factor_tip": (
        "Faktor a von y2 = a·y + b — eine Zahl ungleich 0 (Dezimalpunkt oder "
        "-komma); negativ: die Achse fällt"),
    "dialog.plot_settings.y2_offset_tip": (
        "Versatz b von y2 = a·y + b (leer = 0)"),
    "dialog.plot_settings.y2_formula_tip": (
        "Eine Formel in y, dem Wert der y1-Achse, z. B. 7*sqrt(y)/sin(y).\n"
        "Zahlen mit Dezimalpunkt oder -komma, + - * / ^ (oder **), Klammern, "
        "pi, e und die Funktionen sqrt exp ln log log10 sin cos tan asin "
        "acos atan sinh cosh tanh abs — log ist der natürliche Logarithmus "
        "(wie in gnuplot), log10 der dekadische.\n"
        "Auf dem y-Bereich des Plots darf die Formel nur steigen oder nur "
        "fallen; wo sie nicht definiert ist (√ einer negativen Zahl, log "
        "von 0), hat die Achse keine Ticks."),
    "dialog.plot_settings.y2_auto": "Automatische Beschriftung",
    "dialog.plot_settings.y2_auto_tip": (
        "Beschriftung aus der Umrechnung, z. B. „0.5·y + 3“ oder die Formel; "
        "aus: der Text Y2-Beschriftung unten"),
    "dialog.plot_settings.y2_follows": (
        "Eine Umrechnung folgt der y-Achse: Bereich und Log-Skala sind die "
        "von y1, „Y2-Bereich“ und „Log-Skala y2“ gelten dann nicht."),
    "dialog.plot_settings.frame_group": "Rahmen && Ticks",
    "dialog.plot_settings.transparency_tip": (
        "Transparenz gefüllter Stile, 0 (deckend) bis 1 (nur gnuplot; "
        "matplotlib füllt mit eigenem Alpha)"),
    "dialog.plot_settings.border_width_tip": (
        "Linienbreite des Rahmens (leer: kein Rahmen)"),
    "dialog.plot_settings.xtics": "Xtics",
    "dialog.plot_settings.ytics": "Ytics",
    "dialog.plot_settings.log_x": "Log-Skala x",
    "dialog.plot_settings.transparency": "Transparenz (0-1)",
    "dialog.plot_settings.border_width": "Rahmenbreite",
    "dialog.plot_settings.border_colour": "Rahmenfarbe",
    "dialog.plot_settings.engine_group": "Engine",
    "dialog.plot_settings.engine_tip": (
        "Zeichnet „Plot anzeigen“ und „Plot speichern…“ (PGF immer mit "
        "matplotlib). Die laufende Vorschau zeichnet immer gnuplot."),
    "dialog.plot_settings.engine": "Plot-Engine",
    "dialog.plot_settings.engine_note": (
        "gnuplot ist die Vorgabe. matplotlib zeichnet dieselben Daten; "
        "PGF-Dateien für LaTeX macht immer matplotlib."),
    "dialog.plot_settings.engine_stand_in": (
        "gnuplot ist auf diesem Rechner nicht installiert: matplotlib zeichnet "
        "an seiner Stelle (auch die Live-Vorschau). Die Wahl hier bleibt — "
        "ist gnuplot installiert, plottet wieder gnuplot."),
    "dialog.plot_settings.mpl_note": (
        "Für die matplotlib-Engine und jede PGF-Datei (auch mit gnuplot als "
        "Engine)."),
    "dialog.plot_settings.texsystem_tip": (
        "TeX-Programm, das PGF-Dateien setzt"),
    "dialog.plot_settings.texsystem": "TeX-System (pgf.texsystem)",
    "dialog.plot_settings.usetex": "LaTeX für Text verwenden (text.usetex)",
    "dialog.plot_settings.usetex_tip": (
        "Nur matplotlib-Engine: PDF/PNG und das Fenster setzen ihren Text "
        "mit LaTeX. Ohne LaTeX-Installation werden sie ohne LaTeX gezeichnet "
        "(die Einstellung bleibt); ein PGF braucht immer das TeX-System"),
    "dialog.plot_settings.font_family_tip": (
        "z. B. serif, sans-serif, DejaVu Sans"),
    "dialog.plot_settings.font_family": "Schriftfamilie (font.family)",
    "dialog.plot_settings.rcfonts": "LaTeX wählt die Schriften (pgf.rcfonts)",
    "dialog.plot_settings.preamble": (
        "LaTeX-Präambel (pgf.preamble — \\usepackage usw.)"),
    "dialog.plot_settings.custom_group": "Eigene gnuplot-Befehle && Kommentar",
    "dialog.plot_settings.custom": (
        "Eigene Befehle (unverändert übergeben; gnuplot und die laufende "
        "Vorschau)"),
    "dialog.plot_settings.custom_tip": (
        "gnuplot-Befehle nach denen des Programms — sie gewinnen (z. B. set "
        "xtics 100)"),
    "dialog.plot_settings.comment": (
        "Kommentar (nur in der Konfiguration gespeichert)"),
    "dialog.plot_settings.nucdb_group": "Nukliddatenbank",
    "dialog.plot_settings.nucdb_automatic": "automatisch",
    "dialog.plot_settings.nucdb_tip": (
        "Ordner einer NucDB-Datenbank (enthält manifest.json), z. B. eine "
        "lokale Datenbank. Leer = automatisch: ein NucOffice-Datenordner, "
        "sonst die mit plotSPE gelieferte Datenbank."),
    "dialog.plot_settings.browse": "Durchsuchen…",
    "dialog.plot_settings.nucdb_auto": "Automatisch",
    "dialog.plot_settings.nucdb_auto_tip": (
        "Wieder den automatischen Ort verwenden"),
    "dialog.plot_settings.path": "Pfad",
    "dialog.plot_settings.library_hint": (
        "Die Nuklide der Bibliothek (ROI-Karte, Zerfallskorrektur, "
        "Kalibrierung): %s > %s"),
    "dialog.plot_settings.reset_tab": "Reiter auf Standard zurücksetzen",
    "dialog.plot_settings.reset_tab_tip": (
        "Die Felder dieses Reiters auf die Vorgaben des Programms setzen "
        "(wirkt mit OK)"),
    "dialog.plot_settings.nucdb_in_use": "In Gebrauch: %s (Daten %s)",
    "dialog.plot_settings.nucdb_choose": "Ordner einer NucDB-Datenbank wählen",
    "dialog.plot_settings.x2_off": "Aus",
    "dialog.plot_settings.x2_energy_only": " (nur Energie-Plots)",
    "dialog.plot_settings.choose_colour": "Farbe wählen",
    "dialog.automation.title": "Automatik beim Start",
    "dialog.automation.intro": (
        "plotSPE kann eine Aktion ohne sein Fenster ausführen, wenn es mit "
        "Spektrendateien gestartet wird — zum Beispiel mit Dateien, die auf "
        "das Programmsymbol gezogen werden. Ohne Dateien gestartet, öffnet "
        "sich das Fenster wie gewohnt."),
    "dialog.automation.action": "Aktion",
    "dialog.automation.files": "Geschriebene Dateien",
    "dialog.automation.outputname_tip": (
        "Name ohne Endung der Dateien, die Auto plot, Addieren, "
        "Subtrahieren, Rebinning, der ROI-Bericht und der Metadaten-Export "
        "schreiben (im Arbeitsordner); „Plot speichern…“ setzt ihn auch"),
    "dialog.automation.target_tip": (
        "Was „Auto plot“ erzeugt (und das Terminal eines exportierten "
        "gnuplot-Skripts)"),
    "dialog.automation.outputname": "Dateiname",
    "dialog.automation.target": "Ausgabe von Auto plot",
    # --- Plot settings: tabs, legend placements, units; Automation: targets, groups; spectrum table pickers (A040)
    "dialog.plot_settings.tab_graph": "Graph",
    "dialog.plot_settings.tab_axes": "Achsen",
    "dialog.plot_settings.tab_frame": "Rahmen && Ticks",
    "dialog.plot_settings.tab_engine": "Engine",
    "dialog.plot_settings.tab_custom": "Eigenes gnuplot",
    "dialog.plot_settings.tab_nuclides": "Nukliddaten",
    "dialog.plot_settings.key_top_left_in": "oben links innen",
    "dialog.plot_settings.key_top_right_in": "oben rechts innen",
    "dialog.plot_settings.key_top_center_in": "oben Mitte innen",
    "dialog.plot_settings.key_top_center_in_horiz": (
        "oben Mitte innen waagrecht"),
    "dialog.plot_settings.key_bottom_left_in": "unten links innen",
    "dialog.plot_settings.key_bottom_right_in": "unten rechts innen",
    "dialog.plot_settings.key_left_in": "links innen",
    "dialog.plot_settings.key_right_in": "rechts innen",
    "dialog.plot_settings.key_center_in": "Mitte innen",
    "dialog.plot_settings.key_top_left_out": "oben links außen",
    "dialog.plot_settings.key_top_center_out": "oben Mitte außen",
    "dialog.plot_settings.key_top_center_out_horiz": (
        "oben Mitte außen waagrecht"),
    "dialog.plot_settings.key_bottom_left_out": "unten links außen",
    "dialog.plot_settings.key_bottom_right_out": "unten rechts außen",
    "dialog.plot_settings.key_bottom_center_out": "unten Mitte außen",
    "dialog.plot_settings.key_outside_left": "außerhalb links",
    "dialog.plot_settings.key_outside_right": "außerhalb rechts",
    "dialog.plot_settings.unit_channels": "Kanäle",
    "dialog.plot_settings.unit_ehz": "EHz (Frequenz)",
    "dialog.plot_settings.unit_cm1": "cm⁻¹ (Wellenzahl)",
    "dialog.plot_settings.unit_nm": "nm (Wellenlänge)",
    "dialog.plot_settings.unit_pm": "pm (Wellenlänge)",
    "dialog.plot_settings.unit_angstrom": "Å (Wellenlänge)",
    "dialog.automation.target_window": "Interaktives Fenster",
    "dialog.automation.target_pdf": "PDF",
    "dialog.automation.target_png": "PNG",
    "dialog.automation.target_pgf": "PGF (LaTeX)",
    "dialog.automation.group_plot": "Plot",
    "dialog.automation.group_combine": "Spektren verrechnen",
    "dialog.automation.group_convert": "Umwandeln",
    "dialog.automation.group_evaluate": "Auswerten",
    "dialog.automation.group_export": "Export",
    "main.table.choose_files": "Spektrumdatei(en) wählen",
    "main.table.curve_colour": "Kurvenfarbe",
    # --- Automation at start: the explanation of a mode (state.automation_hint, A040)
    "dialog.automation.hint_save": (
        "Zuerst plotSPE schließen, damit die Wahl gespeichert wird. Ohne "
        "Dateien gestartet, öffnet sich plotSPE wie gewohnt."),
    "dialog.automation.writes_rebin": (
        "jedes Spektrum wird mit dem unten gesetzten Faktor (Spektren > "
        "Rebinning… speichert ihn auch) zu <name>_rebin<factor>.spe daneben "
        "zusammengefasst"),
    "dialog.automation.writes_apply_cal": (
        "jedes Spektrum mit gespeicherter Energiekalibrierung (Auswertung > "
        "Energiekalibrierung… > Anwenden) wird mit ihr als <name>_cal.spe "
        "daneben geschrieben; die übrigen werden genannt und nicht angefasst"),
    "dialog.automation.writes_find_peaks": (
        "die Peaks jedes Spektrums werden mit der unten gesetzten Schwelle "
        "und Breite gesucht (Auswertung > Peaks suchen nutzt sie auch) und "
        "EINE Peakliste peaks_<date-time>.txt neben das erste Spektrum "
        "geschrieben"),
    "dialog.automation.writes_decay": (
        "Zählrate und Aktivität jeder ROI mit bekanntem Nuklid werden zur "
        "gespeicherten Zielzeit des Spektrums berechnet, sonst zur unten "
        "gesetzten Zielzeit, und EINE Tabelle decay_<date-time>.txt wird "
        "neben das erste Spektrum geschrieben"),
    "dialog.automation.hint_convert": (
        "Automatik scharf: „%s“. .spe- und .chn-Dateien (oder einen Ordner "
        "davon) auf das Programmsymbol ziehen: jede .spe bekommt eine .chn "
        "daneben, jede .chn eine .spe — eine vorhandene Datei wird nie "
        "überschrieben — ohne dieses Fenster. %s"),
    "dialog.automation.hint_writes": (
        "Automatik scharf: „%s“. Spektren (oder einen Ordner davon) auf das "
        "Programmsymbol ziehen: %s — ohne dieses Fenster, nie über eine "
        "vorhandene Datei. %s"),
    "dialog.automation.eval_targets": (
        "den Zielenergien aus Auswertung > Batch-Auswertung…"),
    "dialog.automation.eval_rois": "den in jeder Datei gespeicherten ROIs",
    "dialog.automation.hint_eval": (
        "Automatik scharf: „%s“. Spektren (oder einen Ordner davon) auf das "
        "Programmsymbol ziehen: sie werden mit %s ausgewertet und EINE "
        "Ergebnisdatei batch_eval_<date-time> neben das erste Spektrum "
        "geschrieben, ohne dieses Fenster. %s"),
    "dialog.automation.hint_mode": (
        "Automatik scharf: „%s“. Sie läuft ohne dieses Fenster, wenn plotSPE "
        "mit Spektrendateien gestartet wird: .spe- oder .chn-Dateien (oder "
        "einen Ordner davon) auf das Programmsymbol ziehen (eine mitgezogene "
        ".json bringt ihre eigene Aktion mit). %s"),
    "dialog.automation.hint_none": (
        "Die Automatik führt eine Aktion ohne dieses Fenster aus: hier "
        "wählen, plotSPE schließen (die Wahl wird gespeichert), dann plotSPE "
        "mit Dateien starten: .spe- oder .chn-Dateien (und, wenn gewünscht, "
        "eine .json-Konfiguration) auf das Programmsymbol ziehen. Ohne "
        "Dateien gestartet, öffnet sich plotSPE wie gewohnt."),
    # --- Plot settings: the note of the second x axis (driver.x2_note, A040)
    "dialog.plot_settings.x2_who_first": "das erste Spektrum hat",
    "dialog.plot_settings.x2_who_spectra": "die Spektren haben",
    "dialog.plot_settings.x2_who_spectrum": "das Spektrum hat",
    "dialog.plot_settings.x2_no_calibration": (
        "Zweite x-Achse (%s): %s keine Energiekalibrierung (Kanal = Energie) "
        "— die Achse wird nicht gezeigt"),
    # --- File, colour and input dialogs of the window; Metadata (app.py, A040)
    "dialog.files.spectra": "Spektren",
    "dialog.files.configs": "Konfigurationen",
    "dialog.files.cal_lists": "Kalibrierlisten",
    "dialog.files.csv": "CSV-Dateien",
    "dialog.files.chn": "ORTEC-.chn-Spektren",
    "dialog.files.spe": "Maestro-.spe-Spektren",
    "dialog.files.text": "Textspektren",
    "dialog.files.and": " und ",
    "dialog.files.all": "Alle Dateien",
    "dialog.files.plot_pdf": "PDF (*.pdf)",
    "dialog.files.plot_png": "PNG-Bild (*.png)",
    "dialog.files.plot_pgf": "PGF für LaTeX (*.pgf)",
    "dialog.files.plot_gp": "gnuplot-Skript und Daten (*.gp)",
    "dialog.window.roi_colour": "ROI-Farbe",
    "dialog.window.add_spectra": (
        "Spektrumdatei(en) hinzufügen oder eine Konfiguration laden"),
    "dialog.window.rebin_title": "Rebinning",
    "dialog.window.rebin_factor": (
        "Wie viele benachbarte Kanäle zusammenfassen?"),
    "dialog.window.convert_chn": ".chn in .spe umwandeln",
    "dialog.window.convert_spe": ".spe in .chn umwandeln",
    "dialog.window.save_gp": "gnuplot-Skript speichern",
    "dialog.window.save_plot": "Plot speichern",
    "dialog.window.save_plot_multiple": (
        " — Mehrere Plots: pdf/png bekommen eine Datei je Spektrum"),
    "dialog.window.load_config": "Konfiguration laden",
    "dialog.window.save_config_as": "Konfiguration speichern unter",
    "dialog.window.save_session": "Sitzung speichern",
    "dialog.window.session_name": "Name der Sitzung:",
    "dialog.window.load_session": "Sitzung laden",
    "dialog.window.session": "Sitzung:",
    "dialog.peak_fit.heading": "%s — Fit %d–%d ch",
    "dialog.metadata.title": "Metadaten",
    "dialog.metadata.save": "In Datei speichern…",
    "dialog.metadata.writes": "In Datei speichern… schreibt {name}.",
    "dialog.metadata.summary": (
        "Alle Counts zusammen: {allcounts}\n"
        "Summe Livetime: {sum_live}   Realtime: {sum_real}\n"
        "Totzeit gesamt: {deadtime}   mittl. Totzeit-%: {deadtimep_avg:.3f}"),
    # --- Nuclides: the possible nuclides of a peak (core.nuclides.PeakCandidate, A040)
    "nuclides.kind_decay": "Zerfall",
    "nuclides.kind_single_escape": "Single-Escape",
    "nuclides.kind_double_escape": "Double-Escape",
    "nuclides.kind_special": "Sonderlinie",
    "nuclides.special_annihilation": "Annihilation",
    "nuclides.special_sum": "Summenpeak 2×511 keV",
    "nuclides.special_xray": "%s-Röntgenfluoreszenz (Abschirmung)",
    "nuclides.intensity_unknown": "Intensität unbekannt",
    "nuclides.escape_source": "%s-Peak der Linie — %s",
    # --- Messages of the window: status bar, message boxes, questions (A041)
    "msg.win.ready": "Bereit",
    "msg.win.preview_error": "Fehler in der Vorschau:\n%s",
    "msg.win.preview_failed": "Vorschau fehlgeschlagen",
    "msg.win.preview_add_file": (
        "Fügen Sie eine Spektrumdatei hinzu, um die Vorschau zu sehen."),
    "msg.win.preview_image_failed": (
        "Das Vorschaubild konnte nicht geladen werden."),
    "msg.win.preview_updated": "Vorschau aktualisiert",
    "msg.win.roi_paused": (
        "ROI-Auswertung angehalten — ein Darstellungs-Offset ist gesetzt, "
        "der die gemessenen Counts verfälschen würde."),
    "msg.win.y2_max": (
        "y2-Bereich max = %s (jedes Spektrum liegt auf y2; "
        "Plot-Einstellungen → Zweite y-Achse)"),
    "msg.win.y_max_flipped": (
        "%s-Bereich max bleibt %s: er liegt nicht über dem gesetzten "
        "%s-Bereich min %g (Bereich korrigieren oder leeren, um zu zoomen)"),
    "msg.win.y_max_floor": (
        "%s-Bereich max bleibt %s: das neue Maximum läge nicht über dem "
        "gesetzten %s-Bereich min %g (min leeren, um weiter zu zoomen)"),
    "msg.win.logscale_y2_on": (
        "Log-Skala y2 an (jedes Spektrum liegt auf y2; Plot-Einstellungen → "
        "Zweite y-Achse)"),
    "msg.win.logscale_y2_off": (
        "Log-Skala y2 aus (jedes Spektrum liegt auf y2; Plot-Einstellungen "
        "→ Zweite y-Achse)"),
    "msg.win.roi_added": "Benutzer-ROI %d–%d hinzugefügt",
    "msg.win.roi_removed": "Benutzer-ROI %d–%d entfernt",
    "msg.win.file_unreadable": "Datei nicht lesbar: %s",
    "msg.win.file_rois_readonly": "Datei-ROIs sind schreibgeschützt",
    "msg.win.no_reference": "Kein Referenzspektrum",
    "msg.win.no_user_rois": "Keine Benutzer-ROIs im Referenzspektrum",
    "msg.win.rois_applied": (
        "%d Benutzer-ROI%s übertragen auf %d weitere Spektr%s"),
    "msg.win.plural_s": "|s",
    "msg.win.plural_spectrum": "um|en",
    "msg.win.rois_cleared": "%d Benutzer-ROI%s gelöscht (Referenzspektrum)",
    "msg.win.rois_cleared_all": (
        "%d Benutzer-ROI%s in allen geladenen Spektren gelöscht"),
    "msg.win.roi_unmarked": "Benutzer-ROI-Kanäle %d–%d entmarkiert",
    "msg.win.roi_marked": "Benutzer-ROI %d–%d markiert",
    "msg.win.config_rescued": (
        "Unlesbare Konfiguration aufbewahrt als %s — Start mit den "
        "Standardwerten"),
    "msg.win.config_unread": (
        "%s — die Standardwerte werden gezeigt; die Datei bleibt erhalten "
        "und wird nicht ohne Rückfrage überschrieben"),
    "msg.win.configs_given": (
        "%d Konfigurationsdateien übergeben — die letzte gilt"),
    "msg.win.spectra_added": "%d Spektrumdatei%s hinzugefügt",
    "msg.win.plural_file": "|en",
    "msg.win.config_not_applied": (
        "Konfiguration nicht angewendet — %s. Nichts wurde geändert."),
    "msg.win.config_not_saved": (
        "Konfiguration %s nicht angewendet — Speichern fehlgeschlagen: %s"),
    "msg.win.config_applied": "Konfiguration %s angewendet (Stand davor: %s)",
    "msg.win.no_files_title": "Keine Dateien",
    "msg.win.no_files": (
        "Fügen Sie mindestens eine aktivierte Spektrumdatei hinzu."),
    "msg.win.error_title": "Fehler",
    "msg.win.metadata_shown": "Metadaten angezeigt",
    "msg.win.metadata_saved": "Metadaten gespeichert → %s",
    "msg.win.hdtv_done": "HDTV-Export fertig",
    "msg.win.same_measurement_skipped": (
        "%d .chn-Datei(en) ausgelassen — die .spe daneben enthält jeweils "
        "dieselbe Messung: %s"),
    "msg.win.duplicates_skipped": (
        "%d Datei(en) doppelt angegeben, einmal übernommen: %s"),
    "msg.win.own_exports_skipped": (
        "%d HDTV-Export(e) von plotSPE ausgelassen — das Spektrum, aus dem "
        "sie stammen, liegt daneben: %s"),
    "msg.win.csv_title": "csv exportieren",
    "msg.win.csv_question": (
        "Alle Spektren als .csv exportieren (Kanal, Energie, Counts, "
        "effizienz-/zeitkorrigierte Counts)?"),
    "msg.win.csv_done": "CSV-Export fertig",
    "msg.win.xlsx_done": "xlsx-Export fertig",
    "msg.win.add_title": "Addieren",
    "msg.win.add_too_few": (
        "Zum Addieren werden mindestens zwei Spektren gebraucht."),
    "msg.win.add_spectra_title": "Spektren addieren",
    "msg.win.add_question": "Alle Spektren addieren und als %s speichern?",
    "msg.win.add_question_aligned": (
        "Alle Spektren energie-ausgerichtet addieren und als %s speichern?"),
    "msg.win.add_done": "Addieren fertig",
    "msg.win.add_roi_notice": (
        "Addieren fertig — %d ROI(s) außerhalb des Energiebereichs des "
        "ersten Spektrums weggelassen"),
    "msg.win.cal_notice_add": (
        "Addieren fertig — WARNUNG: verschiedene Energiekalibrierungen, "
        "kanalweise verrechnet (Export > Addieren (energie-ausgerichtet) "
        "gleicht die Energien an)"),
    "msg.win.cal_notice_subtract": (
        "Subtrahieren fertig — WARNUNG: verschiedene Energiekalibrierungen, "
        "kanalweise verrechnet (Export > Subtrahieren "
        "(energie-ausgerichtet) gleicht die Energien an)"),
    "msg.win.rebin_none": "Kein Spektrum zum Rebinnen",
    "msg.win.rebin_title": "Rebinnen",
    "msg.win.rebin_question": "Um %d rebinnen und als %s speichern?",
    "msg.win.rebinned": "Gerebinnt → %s",
    "msg.win.rebin_done": "Rebinnen fertig",
    "msg.win.subtract_title": "Subtrahieren",
    "msg.win.subtract_too_few": (
        "Zum Subtrahieren werden mindestens zwei Spektren gebraucht."),
    "msg.win.subtract_spectra_title": "Spektren subtrahieren",
    "msg.win.subtract_question": (
        "Subtrahieren: alle weiteren Spektren vom ersten abziehen und als "
        "%s speichern?"),
    "msg.win.subtract_question_aligned": (
        "Energie-ausgerichtet subtrahieren: alle weiteren Spektren vom "
        "ersten abziehen und als %s speichern?"),
    "msg.win.negative_title": "Negative Counts",
    "msg.win.negative_question": (
        "Die Subtraktion ergab negative Werte. Behalten? (Nein setzt sie "
        "auf 0.)"),
    "msg.win.subtract_done": "Subtrahieren fertig",
    "msg.win.roi_raw_title": "ROI-Rohzählung",
    "msg.win.roi_save_title": "ROI-Zählungen speichern",
    "msg.win.roi_sum": "Summe aller Roh-ROIs: %s",
    "msg.win.roi_sum_per_second": "Summe aller Roh-ROIs (pro Sekunde): %s",
    "msg.win.roi_save_question": "In %s speichern?",
    "msg.win.roi_done": "ROI-Zählung fertig",
    "msg.win.converted": "%d %s-Datei%s konvertiert",
    "msg.win.plot_shown": "Plot angezeigt",
    # --- A049: gnuplot missing at the start of the window
    "msg.win.gnuplot_missing_title": "gnuplot nicht gefunden",
    "msg.win.gnuplot_missing_status": (
        "gnuplot nicht gefunden — keine Vorschau (siehe Hinweis; Hilfe › Über plotSPE)"),
    # --- A057: gnuplot missing, matplotlib draws instead
    "msg.win.gnuplot_optional": (
        "gnuplot nicht gefunden — es wird mit matplotlib gezeichnet; gnuplot "
        "ist optional (Hilfe › Über plotSPE)"),
    "msg.win.mpl_missing_title": "matplotlib nicht verfügbar",
    "msg.win.mpl_missing": (
        "Die matplotlib-Engine braucht das Paket 'matplotlib'.\nInstallieren "
        "Sie es oder stellen Sie die Engine wieder auf gnuplot."),
    "msg.win.replace_question": "%s gibt es schon.\nErsetzen?",
    "msg.win.saved": "%s gespeichert",
    "msg.win.no_latex": (
        "LaTeX nicht gefunden — matplotlib hat den Text ohne LaTeX gesetzt "
        "(die Einstellung bleibt an)"),
    "msg.win.no_dvipng": (
        "dvipng nicht gefunden — matplotlib hat den Text ohne LaTeX gesetzt "
        "(die Einstellung bleibt an)"),
    "msg.win.wrote": "Geschrieben: %s",
    "msg.win.library": "Nuklidbibliothek: %d Nuklide",
    "msg.win.library_unusable": (
        "%s Den Nuklidfunktionen fehlen die Linien der Bibliothek."),
    "msg.win.library_lacks": (
        "Der Nuklid-Datenbank fehlt %s — aus der Bibliothek weggelassen."),
    "msg.win.database": "Nuklid-Datenbank: %s (Daten %s)",
    "msg.win.nuclide_data_updated": (
        "Nukliddaten aktualisiert (NucDB-Benutzerdatenbank geändert)"),
    "msg.win.not_saved_kept": "Nicht gespeichert — %s bleibt, wie es ist",
    "msg.win.saved_config": "In plotConfig.json gespeichert",
    "msg.win.save_failed_title": "Speichern fehlgeschlagen",
    "msg.win.unread_title": "Konfigurationsdatei nicht gelesen",
    "msg.win.unread_question": (
        "plotSPE konnte seine Konfigurationsdatei beim Start nicht "
        "lesen:\n%s\n\n%s\n\nDieses Fenster ist mit den Standardeinstellungen "
        "gestartet. Soll das in der Datei Gespeicherte durch das jetzt "
        "Gezeigte ersetzt werden? Ersetzt werden %s. (%s bleiben erhalten.)"),
    "msg.win.unread_replaced": (
        "die Spektrenzeilen und alle Einstellungen, Ihre eigenen ROIs, die "
        "Energiekalibrierungen (Overrides und Kalibrierpunkte), die "
        "Effizienzen und Effizienzkurven, die Nuklidzuordnungen und die "
        "Messzeiten der Zerfallskorrektur"),
    "msg.win.unread_kept": (
        "Gespeicherte Sitzungen, zuletzt geöffnete Dateien und "
        "Fenstereinstellungen"),
    "msg.win.config_saved_as": "Konfiguration gespeichert als %s",
    "msg.win.session_saved": "Sitzung '%s' gespeichert",
    "msg.win.no_sessions": "Noch keine gespeicherten Sitzungen.",
    "msg.win.session_unusable": (
        "Sitzung '%s' enthält keine brauchbare Konfiguration — nichts wurde "
        "geändert"),
    "msg.win.efficiency_invalid": (
        "Effizienz %r ist keine positive Zahl — nicht angewendet"),
    "msg.win.efficiency_applied": (
        "Effizienz %s (%s) auf alle %d Spektren angewendet"),
    "msg.win.efficiency_preset_chosen": (
        "Gemeinsame Effizienzkurve: {name} (Grad {degree}, gültig "
        "{e_min:g}–{e_max:g} keV, Kanäle außerhalb bleiben unkorrigiert) — "
        "für jedes Spektrum im Kurvenmodus ohne eigene Kurve"),
    "msg.win.efficiency_fitted_chosen": (
        "Gemeinsame Effizienzkurve: die gefittete Kurve (Auswertung › "
        "Effizienzkurve…)"),
    "msg.win.marker_first": "Setzen Sie zuerst den Marker auf einen Peak",
    "msg.win.fit_failed": "Fit nicht möglich: %s",
    "msg.win.no_roi_decay": (
        "Keine ROI — zuerst eine markieren (Einfg) oder einen Peak fitten "
        "(Peaks → Peak am Marker fitten…)"),
    "msg.win.decay_failed": "Aktivität / Zählrate: %s",
    "msg.win.decay_saved": "Nuklidzuordnung und Zeitstempel gespeichert",
    "msg.win.find_peaks_failed": "Peaks suchen: %s",
    "msg.win.no_peaks": "Keine Peaks gefunden",
    "msg.win.peak_rois_added": "%d Peak-ROIs zu %s hinzugefügt",
    "msg.win.settings_not_saved_title": "Einstellungen nicht gespeichert",
    "msg.win.settings_not_saved": (
        "Die Einstellungen dieser Sitzung konnten nicht gespeichert werden "
        "in\n%s\n\n%s: %s"),
    # --- Texts of plotspe.core and the driver, shown in the language of the window or console (A041, i18n.Msg)
    # --- die zweite y-Achse als Umrechnung von y1 (axis_transform, A059)
    "msg.core.y2.empty": "Eine Formel in y eingeben, z. B. 7*sqrt(y)/sin(y)",
    "msg.core.y2.too_long": "Die Formel ist zu lang",
    "msg.core.y2.syntax": (
        "Die Formel ist an Stelle {pos} nicht lesbar — ein Zeichen zu viel "
        "oder zu wenig (ein Rechenzeichen, eine Klammer)?"),
    "msg.core.y2.not_allowed": (
        "„{what}“ an Stelle {pos} ist in einer Formel nicht erlaubt — "
        "erlaubt sind Zahlen, y, pi, e, + - * / ^ **, Klammern und die "
        "Funktionen {names}"),
    "msg.core.y2.number": "Die Zahl an Stelle {pos} ist zu groß",
    "msg.core.y2.call_needed": (
        "„{name}“ an Stelle {pos} ist eine Funktion — {name}(…) schreiben"),
    "msg.core.y2.unknown_name": (
        "Unbekannter Name „{name}“ an Stelle {pos} — die Variable heißt y "
        "(Konstanten: pi, e)"),
    "msg.core.y2.unknown_function": (
        "Unbekannte Funktion „{name}“ an Stelle {pos} — bekannt sind {names}"),
    "msg.core.y2.not_a_function": (
        "„{name}“ an Stelle {pos} ist keine Funktion — malnehmen braucht *, "
        "z. B. y*(…)"),
    "msg.core.y2.one_argument": (
        "{name}(…) an Stelle {pos} nimmt genau ein Argument — ein Komma ist "
        "nur zwischen zwei Ziffern ein Dezimalkomma"),
    "msg.core.y2.factor": "Der Faktor muss eine Zahl ungleich 0 sein",
    "msg.core.y2.offset": "Der Versatz muss eine Zahl sein (leer = 0)",
    "msg.core.y2.undefined": (
        "die Umrechnung ist auf dem y-Bereich {lo} … {hi} nirgends definiert"),
    "msg.core.y2.gap": (
        "die Umrechnung ist bei y ≈ {at} nicht definiert, mitten im "
        "y-Bereich {lo} … {hi} — den y-Bereich (y min/max) auf eine Seite "
        "davon eingrenzen"),
    "msg.core.y2.pole": (
        "die Umrechnung hat bei y ≈ {at} eine Polstelle oder einen Sprung, "
        "mitten im y-Bereich {lo} … {hi} — den y-Bereich (y min/max) auf "
        "eine Seite davon eingrenzen"),
    "msg.core.y2.turns": (
        "die Umrechnung ist auf dem y-Bereich {lo} … {hi} nicht monoton: sie "
        "kehrt bei y ≈ {at} um — den y-Bereich (y min/max) so eingrenzen, "
        "dass sie nur steigt oder nur fällt"),
    "msg.core.y2.constant": (
        "die Umrechnung ist ab y ≈ {at} konstant, auf dem y-Bereich {lo} … "
        "{hi} — den y-Bereich (y min/max) eingrenzen"),
    "msg.core.y2.too_flat": (
        "die Umrechnung ändert sich auf dem y-Bereich {lo} … {hi} kaum: keine "
        "Tick-Beschriftung kann ihre Werte unterscheiden"),
    "msg.core.y2.no_ticks": (
        "für die Umrechnung ließen sich auf dem y-Bereich {lo} … {hi} keine "
        "Ticks berechnen (ihre Werte sind dort zu groß oder ändern sich zu "
        "steil)"),
    "msg.core.y2.not_drawn": "Zweite y-Achse nicht gezeichnet: {why}",
    "msg.core.y2.custom": (
        "Zweite y-Achse von gnuplot nicht gezeichnet: die eigenen "
        "gnuplot-Befehle richten die y-Achse selbst ein (Bereich, Ticks, "
        "Log-Skala, Autoskala)"),
    "msg.core.y2.rows_on_y1": (
        "Die zweite y-Achse zeigt eine Umrechnung von y1 — Spektren, die auf "
        "y2 stehen, werden gegen y1 gezeichnet"),
    "msg.core.y2.ok": (
        "Die Umrechnung ist verwendbar; auf dem y-Bereich des Plots wird sie "
        "geprüft, sobald Spektren geplottet werden."),
    "msg.core.y2.ok_rises": (
        "Auf dem y-Bereich {lo} … {hi} steigt die Umrechnung von {vlo} auf "
        "{vhi}."),
    "msg.core.y2.ok_falls": (
        "Auf dem y-Bereich {lo} … {hi} fällt die Umrechnung von {vhi} auf "
        "{vlo}."),
    "msg.core.y2p.label_rate": "Zählrate [{unit}]",
    "msg.core.y2p.label_activity": "Aktivität [{unit}]",
    "msg.core.y2p.no_spectrum": (
        "Erst ein Spektrum plotten — die Vorgabe nimmt Livetime und Effizienz "
        "des ersten geplotteten Spektrums"),
    "msg.core.y2p.no_livetime": "{name} hat keine Livetime — die Vorgabe braucht sie",
    "msg.core.y2p.efficiency": (
        "Effizienz ε eingeben: eine Zahl über 0 und höchstens 1"),
    "msg.core.y2p.igamma_percent": (
        "Emissionswahrscheinlichkeit I_γ in Prozent eingeben: eine Zahl über 0 "
        "und höchstens 100"),
    "msg.core.y2p.igamma_fraction": (
        "Emissionswahrscheinlichkeit I_γ als Bruchteil eingeben: eine Zahl über "
        "0 und höchstens 1"),
    "msg.core.y2p.no_curve": (
        "{name} hat keine Effizienzkurve (weder eine eigene noch eine "
        "gemeinsame) — ε als Zahl eingeben"),
    "msg.core.y2p.no_energy": (
        "Energie E der Linie in keV eingeben — dort wird ε aus der "
        "Effizienzkurve gelesen"),
    "msg.core.y2p.eps_none": "Die Effizienzkurve gibt bei E = {e} keV keinen Wert",
    "msg.core.y2p.eps_outside": (
        "E = {e} keV liegt außerhalb des Bereichs der Effizienzkurve ({lo} … "
        "{hi} keV): ε = {eps} ist extrapoliert"),
    "msg.core.y2p.no_nuclide": "Ein Nuklid und eine seiner Linien wählen",
    "msg.core.y2p.no_line": (
        "{nuclide} hat in der Nuklid-Bibliothek keine Linie bei {e} keV"),
    "msg.core.y2p.library": "Die Nuklid-Bibliothek ist nicht verwendbar: {why}",
    "msg.core.y2p.igamma_small": "I_γ = {p} % — gemeint {q} %?",
    "msg.core.y2p.curve_not_at_line": (
        "y1 ist bei E = {e} keV nicht durch ε geteilt: die Linie liegt außerhalb "
        "der Effizienzkurve von {name} ({lo} … {hi} keV), dort bleiben die "
        "Counts, wie sie sind — ε der zweiten Achse wird angewandt"),
    "msg.core.y2p.curve_extrapolated_at_line": (
        "ε an der Linie extrapoliert: E = {e} keV liegt außerhalb der "
        "Effizienzkurve von {name} ({lo} … {hi} keV); y1 ist dort durch das "
        "extrapolierte ε geteilt, die Achse nimmt kein eigenes ε"),
    "msg.core.y2p.curve_empty_at_line": (
        "y1 hat bei E = {e} keV keinen Wert: die Linie liegt außerhalb der "
        "Effizienzkurve von {name} ({lo} … {hi} keV) und wird dort nicht "
        "gezeichnet — die Achse gilt für die durch ε geteilten Kanäle"),
    "msg.core.y2p.curve_assumed": (
        "{name} ist durch seine Effizienzkurve geteilt: die Achse nimmt an, dass "
        "y1 auch an der Linie durch ε geteilt ist — E eingeben, dann wird es "
        "geprüft"),
    "msg.core.y2p.already_rate": "y1 zeigt schon Counts pro Sekunde: Faktor 1",
    "msg.core.y2p.rate_per_eff": "y1 ist durch die Effizienz geteilt, die Rate auch",
    "msg.core.y2p.eff_already": (
        "y1 ist schon durch die Effizienz von {name} geteilt: ε wird nicht noch "
        "einmal angewandt"),
    "msg.core.y2p.other_livetimes": (
        "die Achse gilt für {name} (Livetime {t} s); {n} weitere geplottete "
        "Spektren haben eine andere Livetime"),
    "msg.core.y2p.explain_rate_1": "y2 = y (y1 zeigt Counts pro Sekunde).",
    "msg.core.y2p.explain_rate": (
        "y2 = y / t_live = y / {t} s ({name}) = {k}·y, Einheit 1/s."),
    "msg.core.y2p.explain_activity": "y2 = {formula} = {k}·y, Einheit {unit}.",
    "msg.core.y2p.notes": "Zweite y-Achse: {notes}",
    "msg.core.not_a_spectrum": (
        "{name} konnte nicht als Spektrum gelesen werden"),
    "msg.core.no_meas_tim": "{name} hat keine Live- und Echtzeit ($MEAS_TIM)",
    "msg.core.eff_missing": (
        "{name}: Kurvenmodus, aber es gibt keine Effizienzkurve (weder eine "
        "eigene noch eine gemeinsame) — geteilt durch {divisor}"),
    "msg.core.eff_extrapolated_label": "ε extrapoliert",
    "msg.core.eff_extrapolated_in": "{name}: ε extrapoliert bei {ranges}",
    "msg.core.eff_empty_channels": (
        "{name}: {n} Kanäle ohne verwendbares ε nicht gezeichnet"),
    "msg.core.eff_empty_channel_one": (
        "{name}: 1 Kanal ohne verwendbares ε nicht gezeichnet"),
    "msg.core.eff_sum_empty": (
        "{name}: {n} Kanäle mit Counts außerhalb der Effizienzkurve gingen mit 0 "
        "ein"),
    "msg.core.eff_sum_empty_one": (
        "{name}: 1 Kanal mit Counts außerhalb der Effizienzkurve ging mit 0 ein"),
    "msg.core.eff_roi_empty": (
        "{name}: ROI ({roi}) enthält {n} leere Kanäle (ohne verwendbares ε, mit "
        "0 gezählt)"),
    "msg.core.eff_roi_empty_one": (
        "{name}: ROI ({roi}) enthält 1 leeren Kanal (ohne verwendbares ε, mit 0 "
        "gezählt)"),
    "msg.core.eff_roi_outside": (
        "{name}: ROI ({roi}) liegt ganz außerhalb der Effizienzkurve: kein "
        "korrigierter Wert (0)"),
    "msg.core.eff_outside_note": (
        "Effizienzkurve außerhalb ihres Bereichs: {notes}"),
    "msg.core.no_timestamp": "kein Zeitstempel — bitte eingeben",
    "msg.core.eff_own_curve": "eigene Kurve",
    "msg.core.eff_shared_curve": "gemeinsame Kurve",
    "msg.core.eff_no_energy": (
        "{which}, aber keine Linienenergie (keine Kalibrierung)"),
    "msg.core.eff_not_covered": "{which} deckt {energy:.2f} keV nicht ab",
    "msg.core.eff_at": "{which} bei {energy:.2f} keV",
    "msg.core.eff_curve_mode_no_curve": (
        "Kurvenmodus, aber es gibt keine Kurve"),
    "msg.core.eff_scalar_one": "Skalar 1, keine Kurve",
    "msg.core.eff_unknown": "unbekannt ({why})",
    "msg.core.eff_scalar": "Skalar {value}",
    "msg.core.eff_preset_curve": "Vorgabe-Kurve {name}",
    "msg.core.override_unused": (
        "Kalibrier-Override von %s nicht verwendet: %s"),
    "msg.core.cal_needs_k0_k1": "eine Kalibrierung braucht mindestens k0 k1",
    "msg.core.not_saved_unread": (
        "{name} wurde nicht gespeichert: die Datei war beim Start von "
        "plotSPE nicht lesbar ({problem})"),
    "msg.core.not_written_while": "nicht geschrieben, solange {problem}",
    "msg.core.decay.what_net_area": "die Nettofläche",
    "msg.core.decay.what_half_life": "die Halbwertszeit",
    "msg.core.decay.what_time_difference": "die Zeitdifferenz",
    "msg.core.decay.what_live_time": "die Livetime",
    "msg.core.decay.what_real_time": "die Echtzeit",
    "msg.core.decay.what_efficiency": "die Effizienz",
    "msg.core.decay.what_p_gamma": "die Emissionswahrscheinlichkeit",
    "msg.core.decay.uncertainty_of": "die Unsicherheit von {what}",
    "msg.core.decay.not_a_number": "{what} ist keine Zahl",
    "msg.core.decay.not_finite": "{what} ist keine endliche Zahl",
    "msg.core.decay.sigma_negative": (
        "die Unsicherheit von {what} darf nicht negativ sein"),
    "msg.core.decay.unknown_unit": (
        "unbekannte Einheit der Halbwertszeit {unit!r} (s, min, h, d oder a "
        "verwenden)"),
    "msg.core.decay.half_life_positive": "die Halbwertszeit muss positiv sein",
    "msg.core.decay.half_life_too_large": (
        "die Halbwertszeit ist zu groß zum Rechnen"),
    "msg.core.decay.half_life_sigma_too_large": (
        "die Unsicherheit der Halbwertszeit ist zu groß zum Rechnen"),
    "msg.core.decay.half_life_too_short": (
        "die Halbwertszeit ist zu kurz zum Rechnen (unter {limit:g} s)"),
    "msg.core.decay.lambda_t_too_large": (
        "lambda * Echtzeit ist nicht darstellbar (zu groß)"),
    "msg.core.decay.lambda_positive": (
        "die Zerfallskonstante muss positiv sein"),
    "msg.core.decay.live_positive": (
        "die Livetime muss positiv sein (sie ist {value:g} s)"),
    "msg.core.decay.real_positive": (
        "die Echtzeit muss positiv sein (sie ist {value:g} s)"),
    "msg.core.decay.target_too_early": (
        "die Zielzeit liegt für diese Halbwertszeit zu weit vor der "
        "Messung: die Zählrate dort ist zu groß, um dargestellt zu werden"),
    "msg.core.decay.rate_too_large": (
        "die Zählrate ist nicht darstellbar (zu groß)"),
    "msg.core.decay.rate_sigma_too_large": (
        "die Unsicherheit der Zählrate ist nicht darstellbar (zu groß)"),
    "msg.core.decay.eff_not_known": "die Effizienz ist nicht bekannt",
    "msg.core.decay.p_not_known": (
        "die Emissionswahrscheinlichkeit ist nicht bekannt"),
    "msg.core.decay.eff_positive": "die Effizienz muss positiv sein",
    "msg.core.decay.p_positive": (
        "die Emissionswahrscheinlichkeit muss positiv sein"),
    "msg.core.decay.rate_negative": (
        "die Zählrate ist negativ — keine Aktivität"),
    "msg.core.decay.divisor_unusable": (
        "mit Effizienz × Emissionswahrscheinlichkeit lässt sich nicht "
        "rechnen ({eps:g} × {p:g})"),
    "msg.core.decay.activity_too_large": (
        "die Aktivität ist nicht darstellbar (zu groß)"),
    "msg.core.decay.activity_sigma_too_large": (
        "die Unsicherheit der Aktivität ist nicht darstellbar (zu groß)"),
    "msg.core.decay.dead_time_warning": (
        "Totzeit {dead} und lambda*t_real = {x:.2f}: die Korrektur "
        "nimmt einen konstanten Live-Anteil während der Messung an — bei "
        "einer stark zerfallenden Quelle und hoher Totzeit ist das nur eine "
        "Näherung."),
    "msg.core.decay.not_representable": (
        "der Wert ist nicht darstellbar ({why})"),
    "msg.core.decay.too_large": "zu groß",
    "msg.core.decay.eff_unknown_rates": "Effizienz unbekannt — nur Zählraten",
    "msg.core.decay.p_unknown_rates": (
        "Emissionswahrscheinlichkeit unbekannt — nur Zählraten"),
    "msg.core.decay.net_not_positive": (
        "die Nettofläche ist nicht positiv — keine Aktivität"),
    "msg.core.decay.decayed_away_bq": "unter {limit:g} Bq — abgeklungen",
    "msg.core.decay.decayed_away": "unter {limit:g} — abgeklungen",
    "msg.core.decay.no_date_mea": (
        "das Spektrum hat kein Messdatum ($DATE_MEA ist leer) — bitte den "
        "Zeitstempel selbst eingeben"),
    "msg.core.decay.date_mea_unreadable": (
        "das Messdatum {text!r} ist nicht als MM/DD/YYYY HH:MM:SS lesbar — "
        "bitte den Zeitstempel selbst eingeben"),
    "msg.core.decay.not_a_timestamp": (
        "{text!r} ist kein Zeitstempel (YYYY-MM-DD HH:MM:SS)"),
    "msg.core.decay.start_outside": (
        "Zeitstempel minus Echtzeit liegt außerhalb des Kalenders"),
    "msg.core.decay.no_meas_tim": (
        "das Spektrum hat keine brauchbare Live-/Echtzeit ($MEAS_TIM)"),
    "msg.core.cal.unequal": (
        "x und y müssen eindimensionale Folgen gleicher Länge sein"),
    "msg.core.cal.too_few": (
        "für einen Fit vom Grad {degree} braucht es mindestens {n} Punkte, "
        "vorhanden sind {got}"),
    "msg.core.cal.too_few_distinct": (
        "für einen Fit vom Grad {degree} braucht es mindestens {n} "
        "VERSCHIEDENE x-Werte (doppelte Punkte machen das Polynom "
        "mehrdeutig)"),
    "msg.core.cal.sigma_positive": "die Sigmas müssen positiv sein",
    "msg.core.cal.degenerate": (
        "entarteter Fit: die Kalibrierpunkte liegen für diesen Polynomgrad "
        "auf einer Linie oder zu dicht beieinander (Konditionszahl {cond})"),
    "msg.core.cal.degree": "der Grad muss 1..3 sein, ist {degree!r}",
    "msg.core.cal.invert_linear": (
        "zum Umkehren braucht es mindestens eine lineare Kalibrierung"),
    "msg.core.cal.zero_derivative": (
        "die Kalibrierung lässt sich bei {energy} keV nicht umkehren: "
        "Ableitung null bei Kanal {ch:.3f} (Extremum des Polynoms)"),
    "msg.core.cal.no_convergence": (
        "energy_to_channel({energy} keV) konvergierte nicht innerhalb von "
        "{n} Newton-Iterationen"),
    "msg.core.eff.not_stored": (
        "keine gespeicherte Effizienzkurve: format={format!r}"),
    "msg.core.eff.degree": "der Grad muss 1..5 sein, ist {degree!r}",
    "msg.core.eff.energies": "die Energien müssen > 0 sein (Log-Log-Modell)",
    "msg.core.eff.efficiencies": (
        "die Effizienzen müssen > 0 sein (Log-Log-Modell)"),
    "msg.core.eff.activity": "activity_bq muss > 0 sein",
    "msg.core.eff.live_time": "live_time_s muss > 0 sein",
    "msg.core.eff.no_lines": "nuclide_lines ist leer",
    "msg.core.eff.preset_unknown": (
        "unbekannte Effizienz-Vorgabe {name!r} (bekannt: {known})"),
    "msg.core.eff.preset.daniele.description": (
        "Ge(Li)-Detektor, gemessen mit Am-241, Ba-133, Cs-137 und Eu-152 "
        "(12 Linien, 121,78–1408 keV); log-log-Kurve neu gefittet (A044)"),
    "msg.core.eff.preset.daniele.valid_for": "gültig für Kölner Burg",
    "msg.core.auto.no_rebin_factor": (
        "kein Rebin-Faktor gesetzt (Einstellung \"rebin_factor\" - Spektren > "
        "Rebinning… oder Einstellungen > Automatik beim Start… speichern "
        "ihn)"),
    "msg.core.auto.bad_rebin_factor": (
        "Rebin-Faktor {text!r} ist keine ganze Zahl >= 2 (Einstellung "
        "\"rebin_factor\")"),
    "msg.core.auto.not_positive": (
        "{what} {text!r} ist keine positive Zahl (Einstellung \"{key}\")"),
    "msg.core.auto.what_fwhm": "FWHM der Peaksuche",
    "msg.core.auto.what_threshold": "Schwelle der Peaksuche",
    "msg.core.auto.bad_decay_target": (
        "Zielzeit {text!r} ist kein Zeitstempel YYYY-MM-DD HH:MM:SS "
        "(Einstellung \"decay_target\")"),
    "msg.core.batch.no_spectra": "keine Spektren zum Auswerten",
    "msg.core.batch.no_energies": (
        "Peak-Modus ohne Ziel-Energien - bitte in Auswertung > "
        "Batch-Auswertung… setzen (oder im Schlüssel \"batch_eval\" der "
        "Konfiguration)"),
    "msg.core.math.efficy_zero": (
        "efficy darf nicht 0 sein, um eine Division durch 0 zu vermeiden."),
    "msg.core.math.livetime_zero": (
        "livetime darf nicht 0 sein, um eine Division durch 0 zu vermeiden."),
    "msg.core.math.unexpected_type": "Unerwarteter Typ in der Liste: {kind}",
    "msg.core.roi.count_not_a_number": (
        "Das zweite Element nach '$ROI:' muss eine Zahl sein."),
    "msg.core.roi.not_a_roi_list": (
        "Die Liste muss mit '$ROI:' beginnen und mindestens zwei Elemente "
        "enthalten."),
    "msg.core.gnuplot_not_found": (
        "gnuplot konnte nicht gestartet werden (versucht: {exe!r}). "
        "Installieren Sie gnuplot und legen Sie es in den PATH, oder — für "
        "ein gebautes Programm — legen Sie vor dem Bau (packaging/build.bat "
        "oder build.sh) einen Ordner gnuplot/ (mit bin/gnuplot.exe bzw. "
        "bin/gnuplot) ins Hauptverzeichnis."),
    # --- A049: gnuplot missing — what to do, per platform
    "msg.core.gnuplot_missing": (
        "gnuplot konnte nicht gestartet werden (versucht: {exe!r}) — die "
        "Plots der gnuplot-Engine brauchen es. {install}"),
    "msg.core.gnuplot_install.windows": (
        "Installieren Sie gnuplot von http://www.gnuplot.info (das "
        "Windows-Installationsprogramm; \"Add application directory to your "
        "PATH\" ankreuzen) und starten Sie plotSPE neu."),
    "msg.core.gnuplot_install.macos": (
        "Installieren Sie gnuplot, z. B. mit Homebrew: brew install gnuplot — "
        "und starten Sie plotSPE neu."),
    "msg.core.gnuplot_install.linux": (
        "Installieren Sie gnuplot mit der Paketverwaltung Ihrer Distribution, "
        "z. B. sudo apt install gnuplot (Debian/Ubuntu) oder sudo dnf install "
        "gnuplot (Fedora) — und starten Sie plotSPE neu."),
    "msg.core.batch.not_positive": (
        "{what} muss eine positive Zahl sein, nicht {value}"),
    "msg.core.batch.what_tolerance": "Toleranz",
    "msg.core.batch.what_fwhm": "erwartete FWHM",
    "msg.core.batch.what_threshold": "Schwelle",
    "msg.core.batch.what_width": "Auswertebreite",
    "msg.core.batch.bad_mode": (
        "der Modus muss einer von {modes} sein, nicht {value}"),
    "msg.core.batch.energy_nan": "die Ziel-Energie {value} ist keine Zahl",
    "msg.core.batch.tolerance_count": (
        "{tolerances} Toleranzen für {energies} Ziel-Energien"),
    "msg.core.batch.not_whole": (
        "{name} muss eine ganze Zahl >= 1 sein, nicht {value}"),
    "msg.core.csv_to_xlsx_failed": (
        "Fehler beim Umwandeln von '{csv}' in '{xlsx}': {error}"),
    # --- A042: Help → Quick guide / Documentation / About
    "dialog.help.title": "plotSPE — Kurzanleitung",
    "dialog.help.unreadable": (
        "Die Kurzanleitung ließ sich nicht öffnen:\n%s\n(%s)"),
    "dialog.documentation.title": "plotSPE — Dokumentation",
    "dialog.documentation.missing": (
        "Die Dokumentation (das HTML-Handbuch) ist noch nicht gebaut:\n"
        "{path}\n\n"
        "Einmal im plotSPE-Ordner bauen mit\n"
        "    {command}\n"
        "(braucht die Pakete aus requirements-docs.txt). Die Kurzanleitung, "
        "Hilfe → Kurzanleitung (F1), geht auch ohne."),
    "dialog.documentation.not_opened": (
        "Die Dokumentation ließ sich nicht im Browser öffnen. Von Hand "
        "öffnen:\n{path}"),
    "dialog.about.title": "Über plotSPE",
    "dialog.about.summary": (
        "Darstellen und Verarbeiten von Gammaspektren (Maestro/GammaVision "
        ".spe)."),
    "dialog.about.author": "Autor: {author}",
    "dialog.about.license": "Lizenz: {license}",
    "dialog.about.third_party": (
        "Fremdcode: "
        "Klasse <code>gp</code> aus pyGnuplot von Ben Schneider (MIT)"),
    "dialog.about.warranty": (
        "Freie Software unter der GNU GPL, Version 3 oder später: "
        "Weitergabe und Änderung sind nach deren Bedingungen erlaubt "
        "(siehe LICENSE). OHNE JEDE GEWÄHRLEISTUNG."),
    "dialog.about.nucdb": (
        "Nukliddatenbank: <code>{location}</code><br>Datenversion {data}, "
        "Schema {schema}{automatic}"),
    "dialog.about.nucdb_automatic": " (automatisch)",
    "dialog.about.nucdb_none": "Nukliddatenbank: keine brauchbar — {error}",
    "dialog.about.gnuplot": "Plot-Programm: {version}",
    "dialog.about.gnuplot_missing": (
        "Plot-Programm: gnuplot nicht gefunden ({exe})"),
    "dialog.about.gnuplot_optional": (
        "Plot-Programm: matplotlib — gnuplot wurde nicht gefunden ({exe}). "
        "gnuplot ist optional: matplotlib zeichnet die Vorschau und alle "
        "Plots. {install}"),
    "dialog.about.docs": "Dokumentation: <a href=\"{url}\">{path}</a>",
    "dialog.about.docs_missing": (
        "Dokumentation: noch nicht gebaut — <code>{command}</code>"),
    "dialog.about.powered": "mit gnuplot und PySide6",
    # A049: where the settings are saved
    "dialog.about.config": "Einstellungen: <code>{path}</code>",
    # --- A042: the last English console texts of the core
    "msg.core.calibrations_differ": (
        "WARNUNG: Die Spektren haben verschiedene Energiekalibrierungen "
        "({listed}). Kanalweises {operation} fasst Counts zusammen, die bei "
        "verschiedenen Energien liegen. Das Ergebnis wird wie bisher Kanal "
        "für Kanal berechnet; um die Energien abzugleichen, die "
        "energie-ausgerichtete Variante nehmen (im Fenster Menü Spektren > "
        "„{menu}“)."),
    "msg.core.calibrations_differ.add": "Addieren",
    "msg.core.calibrations_differ.subtract": "Subtrahieren",
    "msg.core.calibrations_differ.menu_add": "Addieren (energie-ausgerichtet)",
    "msg.core.calibrations_differ.menu_subtract": (
        "Subtrahieren (energie-ausgerichtet)"),
    "msg.core.cal.not_applicable": (
        "eine Kalibrierung vom Grad {degree} kann nicht angewandt werden - "
        "höchstens quadratisch (k0 k1 k2)"),
    "msg.core.textspec.no_calibration": (
        "{name}: keine Energiekalibrierung (weder {par} noch ein Eintrag in "
        "{cal}) — Darstellung über Kanälen"),
    "msg.core.textspec.par_unreadable": (
        "{name}: {par} enthält keine Koeffizienten — keine Energiekalibrierung"),
    "msg.core.textspec.par_channels": (
        "{name}: {par} nennt keine Energieeinheit — keine Energiekalibrierung"),
    "msg.core.textspec.par_unit": (
        "{name}: die Kalibrierung in {par} ist in {unit}, nicht keV — nicht "
        "verwendet"),
    "msg.core.textspec.degree": (
        "{name}: eine Kalibrierung vom Grad {degree} wird nicht verwendet "
        "(höchstens quadratisch)"),
    "msg.core.textspec.no_times": (
        "{name}: keine Live-/Real-Zeit in der Datei (\"# Live time … seconds\") "
        "— 0 s angenommen"),
    "msg.core.textspec.no_live": (
        "{name}: Livetime fehlt in der Datei — Realzeit ({seconds} s) für "
        "beide verwendet (Totzeit 0)"),
    "msg.core.textspec.no_real": (
        "{name}: Realzeit fehlt in der Datei — Livetime ({seconds} s) für "
        "beide verwendet (Totzeit 0)"),
    "msg.core.live_exceeds_real": (
        "{name}: die Livetime ({live} s) ist länger als die Realzeit "
        "({real} s) — Totzeit als 0 angezeigt; die Raten rechnen mit den "
        "angegebenen Zeiten"),
    "msg.core.config_elsewhere": (
        "Die Einstellungen neben dem Programm ({old}) werden nicht gelesen: "
        "der Ordner ist nicht beschreibbar. plotSPE speichert seine "
        "Einstellungen jetzt in {new} — kopieren Sie die Datei dorthin, um "
        "sie mitzunehmen."),
    "msg.core.hdtv_uncalibrated": (
        "{name}: keine Energiekalibrierung — ohne Kalibrierung exportiert "
        "(keine Zeile in der Kalibrierliste, keine .cal)"),
    "msg.core.textspec.decimals": (
        "{name}: {n} Kanalinhalte sind keine ganzen Zahlen — als Dezimalzahlen "
        "erhalten; Add, Subtract und Rebin runden ihr Ergebnis"),
    "msg.core.chn.used_existing": "Vorhandene {name} verwendet",
    "msg.core.chn.created": "{name} angelegt",
    "msg.core.chn.differs": "{twin} weicht von {chn} ab (ältere Messung?)",
    "msg.core.chn.used_matching": "{differs} — die passende {name} verwendet",
    "msg.core.chn.exported_new": "{differs} — aus der neuen {name} exportiert",
    "msg.core.chn.in_memory": (
        "Neben {chn} ließ sich keine .spe schreiben ({error}) — die .chn wird "
        "im Speicher gelesen"),
    "msg.core.chn.in_memory_differs": (
        "{differs}; neben {chn} ließ sich keine .spe schreiben ({error}) — "
        "die .chn wird im Speicher gelesen"),
    "msg.core.chn.not_chn": "keine .chn-Datei",
    "msg.core.chn.not_spe": "keine .spe-Datei",
    "msg.core.chn.same_exists": "{name} gibt es schon (gleiche Messung)",
    "msg.core.chn.matching_exists": "{differs}; die passende {name} gibt es schon",
    "msg.core.chn.other_exists": (
        "{name} gibt es schon mit einer anderen Messung — nicht "
        "überschrieben"),
    "msg.core.chn.appeared": "{name} ist inzwischen entstanden — nicht überschrieben",
    "msg.core.chn.written_now": (
        "in diesem Lauf geschrieben - nicht zurück umgewandelt"),
    "msg.core.chn.left_alone": "weder .spe noch .chn - nicht angefasst",
    "msg.core.chn.summary": (
        "Umgewandelt: {written}   Übersprungen: {skipped}   Fehler: {failed}"),
    "msg.core.chn.written_heading": "Geschrieben:",
    "msg.core.chn.skipped_heading": "Übersprungen:",
    "msg.core.chn.failed_heading": "Fehler:",
    # --- Console lines of the automation and the command-line runs (A041)
    "msg.console.gui_unreadable_kept": (
        "[gui_modern] %s; Start mit den Standardwerten, die Datei bleibt "
        "erhalten"),
    "msg.console.gui_defaults": (
        "[gui_modern] %s; Start mit den Standardwerten"),
    "msg.console.gui_using_defaults": (
        "[gui_modern] %s; die Standardwerte werden verwendet"),
    "msg.console.gui_not_moved": (
        "[gui_modern] die unlesbare Konfiguration konnte nicht "
        "beiseitegelegt werden: %s"),
    "msg.console.gui_not_migrated": (
        "[gui_modern] der alte Speicher konnte nicht übernommen werden: %s"),
    "msg.console.gui_not_written": (
        "[gui_modern] die Konfiguration konnte nicht geschrieben werden: %s"),
    "msg.console.gui_session_unusable": (
        "[gui_modern] Sitzung %r enthält keine brauchbare Konfiguration"),
    "msg.console.energy_cal_unused": "energy_cal von %s nicht verwendet: %s",
    "msg.console.configs_given": (
        "Automatik: %d Konfigurationsdateien übergeben, die letzte gilt."),
    "msg.console.plot_no_mpl": (
        "Auto plot: die matplotlib-Engine ist gewählt, aber matplotlib ist "
        "nicht installiert."),
    "msg.console.plot_wrote": "Auto plot: %s geschrieben",
    "msg.console.no_latex": (
        "Auto plot: LaTeX nicht gefunden — matplotlib setzt den Text ohne "
        "LaTeX (die Einstellung bleibt an)."),
    "msg.console.no_dvipng": (
        "Auto plot: dvipng nicht gefunden — matplotlib setzt den Text ohne "
        "LaTeX (die Einstellung bleibt an)."),
    "msg.console.gnuplot_stand_in": (
        "Auto plot: gnuplot nicht gefunden — es wird mit matplotlib geplottet "
        "(gnuplot ist optional)."),
    "msg.console.plot_gnuplot_failed": (
        "Auto plot: gnuplot ist fehlgeschlagen (Exit-Code %d)."),
    "msg.console.plot_not_written": "Auto plot: konnte nicht schreiben: %s",
    "msg.console.add_too_few": (
        "Auto add: es werden mindestens zwei Spektren gebraucht."),
    "msg.console.subtract_too_few": (
        "Auto subtract: es werden mindestens zwei Spektren gebraucht."),
    "msg.console.saved": "Datei erfolgreich gespeichert als: %s",
    "msg.console.own_export_skipped": "übersprungen: %s (Export von %s)",
    "msg.console.same_measurement_skipped": (
        "übersprungen: %s (dieselbe Messung wie %s)"),
    "msg.console.duplicate_skipped": "doppelt angegeben, einmal verwendet: %s",
    "msg.console.plot_no_screen": (
        "Auto plot: kein Bildschirm — der Plot wird statt ins Fenster in "
        "eine PNG-Datei geschrieben (Ausgabe pdf oder png wählen, um selbst "
        "zu entscheiden)."),
    "msg.console.unknown_mode": (
        "Unbekannte Automatik %r — nichts getan. Wählen Sie eine im Fenster "
        "(Einstellungen › Automatik beim Start…) oder nutzen Sie die "
        "Kommandozeile (plotspe --help)."),
    "msg.console.nothing_written": "%s: %s - nichts geschrieben.",
    "msg.console.batch_summary": (
        "%s: %d Spektren, %d Zeilen (gefunden %d, nicht gefunden %d, andere "
        "%d)"),
    "msg.console.rebin_skipped": (
        "%s: %s: nicht lesbar oder weniger als %d Kanäle - übersprungen"),
    "msg.console.no_stored_cal": (
        "keine gespeicherte Energiekalibrierung für diese Spektren "
        "(Auswertung > Energiekalibrierung… > Anwenden speichert eine je "
        "Spektrum)"),
    "msg.console.no_cal_skipped": (
        "%s: %s: keine gespeicherte Energiekalibrierung - übersprungen"),
    "msg.console.unreadable_skipped": "%s: %s: nicht lesbar - übersprungen",
    "msg.console.no_spectra": "keine Spektren",
    "msg.console.peaks_summary": "%s: %d Spektren, %d Peaks",
    "msg.console.no_target": (
        "keine Zielzeit gesetzt (Einstellung 'decay_target' - Einstellungen "
        "> Automatik beim Start… oder der Zerfallsdialog speichern sie)"),
    "msg.console.no_target_skipped": "%s: %s: keine Zielzeit - übersprungen",
    "msg.console.no_known_nuclide": (
        "keine ROI mit bekanntem Nuklid in diesen Spektren"),
    "msg.console.decay_summary": "%s: %d ROIs, %d ausgewertet",
    "msg.console.config_not_applied": (
        "Automatik: Konfiguration nicht angewendet — %s. Nichts wurde "
        "getan."),
    "msg.console.mode": "Automatik: %s",
    "msg.console.error": "Automatik-Fehler (%s): %s",
    "msg.console.config_unusable": (
        "Warnung: Die Konfigurationsdatei ist beschädigt (%s); die "
        "Standardwerte werden verwendet."),
    "msg.console.config_unavailable": (
        "Warnung: %s; die Standardwerte werden verwendet."),
    "msg.console.third_coefficient": "dritter Kalibrierkoeffizient ungültig!",
    "msg.console.no_coefficients": (
        "Fehler: keine Zahl für die Kalibrierkoeffizienten gefunden"),
    "msg.console.csv_converted": (
        "Datei '%s' wurde erfolgreich nach '%s' konvertiert."),
    "msg.console.more_spectra": "Fehler! Es werden mehr Spektren gebraucht!",
    # --- The command line plotspe: help, errors (A041)
    "cli.exit.0": (
        "fertig: die Ausgaben sind geschrieben (plot: angezeigt oder "
        "geschrieben)"),
    "cli.exit.1": (
        "der Lauf ist fehlgeschlagen (ein Fehler beim Lauf, "
        "gnuplot/matplotlib fehlt oder scheiterte); vor dem Fehler "
        "geschriebene Ausgaben bleiben"),
    "cli.exit.2": (
        "falscher Aufruf: unbekannte Option, fehlender oder unbrauchbarer "
        "Pflichtparameter, Eingabedatei fehlt oder ist kein Spektrum, "
        "unbrauchbare --config; nichts wird geschrieben"),
    "cli.exit.3": (
        "der Lauf hatte nichts zu schreiben (z. B. jedes Spektrum "
        "übersprungen, keine ROI mit bekanntem Nuklid); nichts wird "
        "geschrieben"),
    "cli.epilog": (
        "Jeder Befehl nimmt .spe/.sep/.chn-Dateien und Textspektren, und "
        "Ordner\n(alle Spektren direkt darin, ohne die eigenen HDTV-Exporte "
        "von plotSPE).\nNichts wird je überschrieben; jede geschriebene "
        "Datei wird genannt.\n\nExit-Codes:\n"),
    "cli.inputs_folders": "Spektrumdateien (.spe, .sep, .chn) oder Ordner",
    "cli.config": (
        "Einstellungen, Spektrenzeilen und Extras (ROIs, Kalibrierung, "
        "Effizienz, Nuklidzuordnungen, Batch-Auswertung) aus dieser "
        "Konfiguration nehmen (nur für diesen Lauf)"),
    "cli.set": (
        "eine Einstellung setzen (ein Schlüssel von config2 in "
        "plotConfig.json, z. B. xlabel=Energy); wiederholbar"),
    "cli.output": (
        "Name der Ausgabe ohne Endung (%s); Vorgabe: die Einstellung "
        "outputname (Output)"),
    "cli.output_plot": "die Plot-Datei",
    "cli.efficiency": (
        "Effizienz jedes Spektrums (ein Divisor > 0); Vorgabe: 1 oder die "
        "Zeilen von --config"),
    "cli.efficiency_preset": (
        "eingebaute Effizienzkurve für jedes Spektrum (Kurvenmodus): {known}"),
    "cli.divide_livetime": "durch die Livetime teilen (Zählraten)",
    "cli.description": (
        "plotSPE auf der Kommandozeile: Gammaspektren ohne Fenster plotten, "
        "konvertieren, verrechnen, auswerten und exportieren."),
    "cli.lang": (
        "Sprache der Meldungen und der Hilfe: en oder de (Vorgabe: der "
        "Schlüssel language von --config, sonst die Umgebungsvariable "
        "PLOTSPE_LANG, sonst en)"),
    "cli.plot": "die Spektren plotten (gnuplot-Fenster oder Datei)",
    "cli.plot_format": (
        "window, pdf, png oder pgf (pgf: matplotlib); Vorgabe: die "
        "Einstellung outputradio (window)"),
    "cli.plot_engine": (
        "Plot-Engine; Vorgabe: die Einstellung plot_engine (gnuplot; "
        "matplotlib, wenn gnuplot nicht installiert ist)"),
    "cli.export": "Spektren exportieren (csv, xlsx, hdtv, meta, gp)",
    "cli.export_description": "Spektren exportieren",
    "cli.export_csv": "<name>.csv neben jedem Spektrum",
    "cli.export_xlsx": (
        "<name>.xlsx (Arbeitsmappe mit Formeln) neben jedem Spektrum"),
    "cli.export_hdtv": "<name>.spe-hdtv.spc (+ _cal) neben jedem Spektrum",
    "cli.export_meta": "die Metadaten der Spektren als <output>.txt",
    "cli.export_gp": "gnuplot-Skript <output>.gp mit seinen Daten",
    "cli.convert": "jede .spe in eine .chn, jede .chn in eine .spe, daneben",
    "cli.add": "die Spektren addieren in <output>.spe",
    "cli.subtract": (
        "erstes Spektrum minus die anderen in <output>.spe (negative Counts "
        "auf 0 gesetzt)"),
    "cli.energy_aligned": (
        "zuerst auf das Energieraster des ersten Spektrums umrechnen"),
    "cli.keep_negatives": "negative Counts behalten",
    "cli.rebin": "<name>_rebin<k>.spe neben jedem Spektrum",
    "cli.factor": "Rebin-Faktor, eine ganze Zahl >= 2 (Pflicht)",
    "cli.calibrate": (
        "<name>_cal.spe mit einer Energiekalibrierung neben jedes Spektrum "
        "schreiben"),
    "cli.coefficients": (
        "E = K0 + K1*ch + K2*ch^2 in keV für jedes Spektrum (Pflicht, außer "
        "--config speichert energy_cal); ein negatives K0 als "
        "--coefficients=-1.2,0.5"),
    "cli.roi_count": "rohe ROI-Zählungen der Spektren als <output>.txt",
    "cli.find_peaks": (
        "Peakliste peaks_<Datum-Zeit>.txt neben dem ersten Spektrum"),
    "cli.fwhm_channels": "erwartete Peak-FWHM in Kanälen (Vorgabe 4)",
    "cli.threshold": "Signifikanzschwelle in Sigma (Vorgabe 3)",
    "cli.evaluate": "Batch-Auswertung (peaks oder rois) in eine Tabelle",
    "cli.evaluate_description": (
        "Batch-Auswertung in eine Tabelle batch_eval_<Datum-Zeit>.txt/.xlsx "
        "neben dem ersten Spektrum"),
    "cli.evaluate_peaks": "jedes Spektrum bei den Ziel-Energien auswerten",
    "cli.evaluate_rois": "die in jeder Datei gespeicherten ROIs auswerten",
    "cli.energies": (
        "Ziel-Energien in keV (Pflicht, außer --config speichert sie)"),
    "cli.tolerance": "Suchfenster um jedes Ziel (Vorgabe 3 keV)",
    "cli.peak_threshold": "Schwelle der Peaksuche (Vorgabe 3)",
    "cli.fwhm_kev": "erwartete FWHM in keV (Vorgabe 2)",
    "cli.width": "Auswertebreite +- so viele FWHM (Vorgabe 1.5)",
    "cli.table_format": "Tabellenformat (Vorgabe txt)",
    "cli.decay": (
        "Zählrate und Aktivität zu einer Zielzeit je ROI mit bekanntem "
        "Nuklid: decay_<Datum-Zeit>.txt"),
    "cli.target": (
        "Zielzeit (Pflicht, außer --config speichert eine je Spektrum)"),
    "cli.no_such_input": "%s: Datei oder Ordner gibt es nicht",
    "cli.is_config": "%s ist eine Konfiguration; mit --config übergeben",
    "cli.not_a_spectrum": "%s ist keine Spektrumdatei (.spe, .sep, .chn)",
    "cli.no_spectra": "keine Spektrumdateien in %s",
    "cli.config_error": "--config: %s",
    "cli.set_syntax": "--set %s: erwartet KEY=VALUE",
    "cli.set_unknown": "--set %s: unbekannte Einstellung %r",
    "cli.set_bool": "--set %s: %s nimmt true oder false",
    "cli.numbers": "%s %s: erwartet durch Kommas getrennte Zahlen",
    "cli.no_numbers": "%s: keine Zahlen angegeben",
    "cli.output_empty": "--output: der Name ist leer",
    "cli.efficiency_invalid": "--efficiency %s: keine Zahl > 0",
    "cli.efficiency_preset_error": "--efficiency-preset: %s",
    "cli.efficiency_preset_problem": (
        "die Effizienz-Vorgabe von --config ist nicht nutzbar: %s"),
    "cli.evaluate_error": "evaluate: %s",
    "cli.too_few": "%s braucht mindestens zwei Spektren",
    "cli.no_target": "keine Zielzeit: --target 'YYYY-MM-DD HH:MM:SS' angeben",
    "cli.no_calibration": (
        "keine Energiekalibrierung: --coefficients K0,K1[,K2] angeben (oder "
        "eine --config mit energy_cal)"),
    "cli.no_energies": "keine Ziel-Energien: --energies E1,E2,... angeben",
    "cli.missing_parameter": "%s; %s angeben",
    "cli.no_matplotlib": (
        "die matplotlib-Engine braucht matplotlib (pip install matplotlib, "
        "oder das Extra plotspe[mpl])"),
    # --- A049: gnuplot missing, the self-test
    "cli.gnuplot_way_out": "Oder mit --engine matplotlib plotten.",
    "cli.selftest": (
        "die Installation prüfen (Module, Nukliddaten, gnuplot, Qt, "
        "Übersetzungen, Kurzanleitungen, Lizenz, Konfigurationsordner) und "
        "beenden: 0 = alles OK, 1 = etwas fehlt"),
    "cli.selftest.title": "plotSPE {version} Selbsttest (Python {python}, {system})",
    "cli.selftest.ok": "OK",
    "cli.selftest.missing": "FEHLT",
    "cli.selftest.note": "HINWEIS",
    "cli.selftest.modules": "Module: {count} importiert",
    "cli.selftest.modules_failed": (
        "Module: {failed} von {count} nicht importierbar — {names}"),
    "cli.selftest.nucdb": (
        "Nukliddaten: {count} Nuklide, Datenversion {version} ({location})"),
    "cli.selftest.nucdb_failed": "Nukliddaten: {error}",
    "cli.selftest.gnuplot": "gnuplot: {version} unter {exe}",
    "cli.selftest.gnuplot_silent": (
        "gnuplot: {exe} ist da, aber '{exe} --version' antwortet nicht"),
    "cli.selftest.gnuplot_failed": "gnuplot nicht nutzbar: {problem}",
    "cli.selftest.gnuplot_optional": (
        "gnuplot nicht gefunden (optional: die matplotlib-Engine plottet "
        "ohne): {problem}"),
    "cli.selftest.qt": (
        "Qt: Plattform-Plugin {platform!r} gestartet (PySide6 {version})"),
    "cli.selftest.qt_failed": "Qt: {error}",
    "cli.selftest.catalog": "Übersetzungen: {languages}, je {count} Texte",
    "cli.selftest.catalog_failed": "Übersetzungen: {error}",
    "cli.selftest.catalog_lacks": "{language} fehlen {count} Texte",
    "cli.selftest.qt_translation": "Qt-eigene Texte (OK, Abbrechen …): {path}",
    "cli.selftest.qt_translation_failed": (
        "Qt-eigene Texte: {file} nicht gefunden in {folder} — OK, Abbrechen … "
        "bleiben englisch"),
    "cli.selftest.guides": "Kurzanleitungen: {paths}",
    "cli.selftest.guides_failed": "Kurzanleitungen: nicht gefunden — {paths}",
    "cli.selftest.license": "Lizenz: {path}",
    "cli.selftest.license_failed": "Lizenz: LICENSE nicht gefunden (gesucht in {path})",
    "cli.selftest.license_package": "Lizenz: {path}; Lizenzen der Fremdsoftware: {overview}",
    "cli.selftest.licenses_failed": "Lizenz: die Lizenzen der Fremdsoftware fehlen — {path} nicht gefunden",
    "cli.selftest.config": "Konfiguration: {path} ({kind}), Ordner beschreibbar",
    "cli.selftest.config_failed": (
        "Konfiguration: {path} ({kind}) — der Ordner fehlt oder ist nicht "
        "beschreibbar, Einstellungen können nicht gespeichert werden"),
    "cli.selftest.kind.environment": "über PLOTSPE_CONFIG",
    "cli.selftest.kind.program": "neben dem Programm",
    "cli.selftest.kind.user": "Einstellungsordner des Benutzers",
    "cli.selftest.result_ok": "Ergebnis: alles OK",
    "cli.selftest.result_missing": "Ergebnis: {count} × FEHLT",
    "cli.coefficients_error": "--coefficients: %s",
    "cli.error": "plotspe: Fehler: %s",
    "cli.written": "Geschrieben: %s",
    "cli.mode_error": "%s: %s",
    "cli.no_plot": "der Plot konnte nicht erstellt werden (siehe oben)",
    "cli.nothing_written": "nichts geschrieben (siehe oben)",
    "cli.missing_package": (
        "das Python-Paket %r fehlt (%s); siehe README, 'Running from "
        "source'"),
    # --- argparse's own texts of the command line (A041)
    "cli.argparse.usage": "Aufruf: ",
    "cli.argparse.positionals": "Positionsargumente",
    "cli.argparse.options": "Optionen",
    "cli.argparse.optional_arguments": "optionale Argumente",
    "cli.argparse.help": "diese Hilfe zeigen und beenden",
    "cli.argparse.version": "die Versionsnummer zeigen und beenden",
    "cli.argparse.required": "diese Argumente fehlen: %s",
    "cli.argparse.invalid_choice": (
        "ungültige Wahl: %(value)r (Auswahl: %(choices)s)"),
    "cli.argparse.unrecognized": "unbekannte Argumente: %s",
    "cli.argparse.expected_one": "erwartet ein Argument",
    "cli.argparse.expected_at_most_one": "erwartet höchstens ein Argument",
    "cli.argparse.expected_at_least_one": "erwartet mindestens ein Argument",
    "cli.argparse.argument": "Argument %(argument_name)s: %(message)s",
    "cli.argparse.error": "%(prog)s: Fehler: %(message)s\n",
    "cli.argparse.ambiguous": (
        "mehrdeutige Option: %(option)s passt zu %(matches)s"),
    "cli.argparse.invalid_type": "ungültiger %(type)s-Wert: %(value)r",
    "cli.argparse.one_of": "eines der Argumente %s ist Pflicht",
    "cli.argparse.not_allowed": "nicht erlaubt mit Argument %s",
    "cli.argparse.ignored": "explizites Argument %r ignoriert",
    "cli.argparse.expected_n": "erwartet %s Argument",
    "cli.argparse.expected_n_plural": "erwartet %s Argumente",
    "cli.argparse.default": " (Vorgabe: %(default)s)",
}
