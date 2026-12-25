import math
import os

from plotspe.core.spe import format_seconds, parse_file, seconds
from plotspe.core.fsutil import ensure_unique_filename, write_text_output, write_to_file
from plotspe.i18n import Msg, tr
from plotspe.core.efficiency import EMPTY, EXTRAPOLATED, NO_VALUE, is_empty, kind_runs

# pandas/openpyxl are NOT imported here: the program's xlsx export is
# plotspe.core.xlsx_export (openpyxl, loaded when a workbook is written);
# csv_to_xlsx below loads pandas only when it is called (A007).


def _calibration_coeffs(spedata):
	"""Ermittelt die Kalibrierkoeffizienten (k0, k1, k2) als Floats aus einem
	geparsten Spektrum genau wie zuvor die GUI-Closures: erst aus $MCA_CAL
	([7][1]), sonst aus $ENER_FIT ([6]); ohne beide (0, 1, 0). Nur noch der
	CSV-Export nutzt sie (A051: der String-Zweig des frueheren HDTV-Exports
	hatte keinen Aufrufer mehr)."""
	koeff0 = 0
	koeff1 = 1
	koeff2 = 0
	try:
		float(spedata[7][1].split()[1])
		koeff0 = (float(spedata[7][1].split()[0]))
		koeff1 = (float(spedata[7][1].split()[1]))
		try:
			koeff2 = (float(spedata[7][1].split()[2]))
		except:
			print(tr("msg.console.third_coefficient"))
	except:
		try:
			koeff0 = (float(spedata[6].split()[0]))
			koeff1 = (float(spedata[6].split()[1]))
		except:
			print(tr("msg.console.no_coefficients"))
	return koeff0, koeff1, koeff2

def _per_file(efficy, n):
	"""The efficiency of each of *n* files: one value for all (the former
	single field) or already one per file (A004)."""
	if isinstance(efficy, (list, tuple)):
		return list(efficy)
	return [efficy] * n


def _channel_divisor(efficy, j):
	"""Divisor of channel *j*: a scalar text, or a per-channel list (curve
	mode; a None entry = outside the curve's range, neutral 1.0; an entry
	``EMPTY`` — no usable efficiency, A062 — stays ``EMPTY``). A divisor
	<= 0 is never physical and counts as 1.0 (A004)."""
	if isinstance(efficy, (list, tuple)):
		value = efficy[j] if j < len(efficy) else None
		if value is None:
			return 1.0
		if is_empty(value):
			return EMPTY
	else:
		value = efficy
	value = float(value)
	return value if value > 0.0 and math.isfinite(value) else 1.0


def _coeff_text(koeffs):
	"""``k0 k1 k2`` as the CSV head line names them (``repr`` of the
	floats, like the "calibration (plot)" note)."""
	return " ".join("%r" % float(k) for k in koeffs)


def _run_text(runs):
	return ", ".join("%d-%d" % (a, b) if b > a else "%d" % a for a, b in runs)


def efficiency_head_note(kinds, koeffs, e_min_kev, e_max_kev):
	"""What the CSV head line adds for a spectrum divided by an efficiency
	curve (A062): where it is EXTRAPOLATED (below/above the validity range
	*e_min_kev* … *e_max_kev*, by channel ranges) and which channels have no
	usable efficiency (their corrected counts are ``nan``) — "" when there is
	neither: the "raw" rule and a curve covering the spectrum write the head
	line as before. *kinds* per channel
	(``core.efficiency.channel_efficiencies``), *koeffs* the calibration of
	the energy column. In the head line, so a reader that skips the two
	head lines keeps working."""
	if not kinds:
		return ""
	k0, k1, k2 = (float(k) for k in koeffs)
	below, above = [], []
	for a, b in kind_runs(kinds, EXTRAPOLATED):
		(below if k0 + k1 * a + k2 * a * a < e_min_kev else above).append((a, b))
	parts = []
	if below:
		parts.append("E < %g keV (channels %s)" % (e_min_kev, _run_text(below)))
	if above:
		parts.append("E > %g keV (channels %s)" % (e_max_kev, _run_text(above)))
	note = ""
	if parts:
		note += (", efficiency extrapolated for %s, curve valid %g ... %g keV"
				 % (" and ".join(parts), e_min_kev, e_max_kev))
	empty = kind_runs(kinds, NO_VALUE)
	if empty:
		note += (", no usable efficiency (corrected counts nan): channels %s"
				 % _run_text(empty))
	return note


def csv_export_files(flnmlst, efficy, divliv, calibrations=None, notes=None):
	"""GUI-agnostischer Rechenkern des CSV-Exports. Liest alle Spektren aus
	``flnmlst``, schreibt fuer jedes eine ``<basename>.csv`` (eindeutiger Name)
	mit Kanal/Energie/Counts/effizienzkorrigierten Counts (und optional
	livetime-normierten Counts, wenn ``divliv`` True ist). ``efficy`` ist der
	Effizienz-Divisor als String (wie ``eff_var.get()``) — oder, je Spektrum
	(A004), eine Liste mit einem Eintrag je Datei: der Divisor als String oder,
	im Kurvenmodus, eine Liste je Kanal (``None`` = ausserhalb der Kurve,
	neutral 1.0; die Kopfzeile nennt dann ``efficiency: curve``). ``divliv``
	ist der "divide by livetime"-Schalter als bool.

	Ein Kanal-Eintrag ``EMPTY`` (kein verwendbares ε, A062) schreibt ``nan``
	in die korrigierten Spalten; ``notes`` je Datei der Zusatz der Kopfzeile —
	welche Kanäle extrapoliert oder leer sind (:func:`efficiency_head_note`).

	``calibrations`` (A010 punkt 20): je Datei die Kalibrierung ``(k0, k1,
	k2)`` (Floats), mit der der Plot sie zeichnet (Override, Uebertrag), oder
	None — dann die eigene der Datei wie bisher. So rechnet die Spalte
	"Energy" mit derselben Kalibrierung wie die Count-Spalten und der Plot.

	Liest keine tk-Widgets und keine Modul-Globals; schreibt die Dateien direkt.
	"""
	spedatalist = []
	divlivt = ''
	if (divliv == True):
		divlivt = 'Countrate(efficiency-corrected)'
	for filen in flnmlst:
		spedatalist.append(parse_file(filen))
	efficies = _per_file(efficy, len(flnmlst))
	for i, filenm in enumerate(flnmlst):
		eff = efficies[i]
		eff_text = "curve" if isinstance(eff, (list, tuple)) else eff
		# write next to the source .spe (like the HDTV export), not into the cwd:
		# [0] is the full input path, [1] only the bare basename
		dateiname = ensure_unique_filename(
			os.path.splitext(spedatalist[i][0])[0] + '.csv')
		own = _calibration_coeffs(spedatalist[i])
		lines = []
		# the file's own coefficients k0 k1 k2 (A020: before, the Python
		# list of the raw $MCA_CAL lines, "['3\\n', '0.0 1.0 0.0\\n']")
		lines.append("#" + str(spedatalist[i][0]) + ", live time: " + spedatalist[i][2].split()[0] + ", efficiency: " + eff_text + ", calibration: " + _coeff_text(own) + "\n")
		lines.append("#Channel Energy Counts Counts(efficiency-corrected) " + divlivt + "\n")
		plot_cal = calibrations[i] if calibrations is not None else None
		if plot_cal is None:
			koeff0, koeff1, koeff2 = own
		else:
			koeff0, koeff1, koeff2 = (float(k) for k in plot_cal)
			if (koeff0, koeff1, koeff2) != tuple(float(k) for k in own):
				# override or carry-over: the head line says which
				# calibration the energy column uses (A010)
				lines[0] = lines[0][:-1] + ", calibration (plot): %r %r %r\n" % (
					koeff0, koeff1, koeff2)

		if notes is not None and i < len(notes) and notes[i]:
			# where the efficiency curve is extrapolated or empty (A062)
			lines[0] = lines[0][:-1] + notes[i] + "\n"
		for j, counts in enumerate(spedatalist[i][9]):
			divisor = _channel_divisor(eff, j)
			stri = ''
			stri += str(j)
			stri += ' ' #koeff0 koeff1 koeff2 HERE
			stri += str(round(koeff0 + j*koeff1 + j*j*koeff2,3))
			stri += ' '
			stri += spedatalist[i][9][j]
			stri += ' '
			if is_empty(divisor):
				# no usable efficiency (A062): no corrected value
				stri += 'nan'
				if (divliv == True):
					stri += ' nan'
				stri += '\n'
				lines.append(stri)
				continue
			stri += str(round(float(spedatalist[i][9][j]) / divisor,4))
			if (divliv == True):
				stri += ' '
				stri += str(round(float(spedatalist[i][9][j]) / (divisor*float(spedatalist[i][2].split()[0])),4))
			stri += '\n'
			lines.append(stri)
		write_to_file(dateiname, ''.join(lines))


def _corrected_range_sums(range_list, counts, divisors):
	"""Sum of the efficiency-corrected counts ``c / eps(ch)`` over each
	inclusive channel range ``"lo hi"`` (curve mode of the ROI report); a
	channel without a usable efficiency (A062) adds nothing."""
	sums = []
	for range_pair in range_list:
		start, end = map(int, range_pair.split())
		total = 0
		for j in range(start, min(end, len(counts) - 1) + 1):
			divisor = _channel_divisor(divisors, j)
			if not is_empty(divisor):
				total += float(counts[j]) / divisor
		sums.append(total)
	return sums


def roi_efficiency_notes(name, range_list, counts, divisors):
	"""The notes of the ROI report on channels without a usable efficiency
	(A062) for one spectrum: per ROI that contains such channels (they add
	nothing to its corrected sum) a message — "lies wholly outside" when
	every channel of the ROI is one. Empty for a scalar efficiency and in
	the "raw" rule (no channel is empty there)."""
	notes = []
	if not isinstance(divisors, (list, tuple)):
		return notes
	for range_pair in range_list:
		start, end = map(int, range_pair.split())
		channels = range(start, min(end, len(counts) - 1) + 1)
		n = sum(1 for j in channels if is_empty(_channel_divisor(divisors, j)))
		roi = range_pair.strip()
		if n and n == len(channels):
			notes.append(Msg("msg.core.eff_roi_outside", name=name, roi=roi))
		elif n == 1:
			notes.append(Msg("msg.core.eff_roi_empty_one", name=name, roi=roi))
		elif n:
			notes.append(Msg("msg.core.eff_roi_empty", name=name, roi=roi, n=n))
	return notes


def build_roi_report(roi_results, temp_list, roilist, efficy, divliv):
	"""GUI-agnostischer Rechenkern des ROI-Rohzaehl-Reports. Erzeugt aus den
	geparsten Spektren-Daten dieselben Strings wie zuvor ``create_and_save_string``:
	die zu speichernden ``combined_string`` (roh) und ``calculated_string``
	(effizienz-/zeitkorrigiert), den ``divisionlt``-Hinweis, die Gesamtsumme
	``allroi_sum`` sowie fuer jede Datei die Info-Text-Zeile ``per_file_messages``
	(genau der Text, den der Adapter an ``messagebox.showinfo`` uebergibt)
	und ``eff_notes`` (A062, :func:`roi_efficiency_notes`): je ROI mit
	Kanälen ohne verwendbares ε ein Hinweis.

	``efficy`` ist der Effizienz-Divisor als String (wie ``eff_var.get()``) —
	oder je Datei (A004) eine Liste: der Divisor als String oder im
	Kurvenmodus eine Liste je Kanal; dann ist der korrigierte Wert die Summe
	der kanalweise korrigierten Counts ``c / eps(E(ch))``. ``divliv`` ist der
	"divide by livetime"-Schalter als bool.

	Liest keine tk-Widgets und keine Modul-Globals.
	"""
	efficies = _per_file(efficy, len(roi_results))
	combined_string = ""
	calculated_string = ""
	# the heading depends on the switch alone, not on the last file of the
	# loop (A021 Punkt 5: with no file the report said "Raw ROI count:"
	# under a division)
	divisionlt = 'Results have been divided by livetime\n' if divliv == True else ''
	per_file_messages = []
	livetdiv = 1
	raw_sums = []
	eff_notes = []
	for i in range(len(roi_results)):
		say_string = ""
		say_string2 = ""
		combined_string += f"{temp_list[i][1]}:"
		calculated_string += f"{temp_list[i][1]}:"
		say_string += f"{temp_list[i][1]}:"
		say_string2 += f"{temp_list[i][1]}:"
		if (divliv == True):
			livetdiv = temp_list[i][2].split()[0]
		roisum = []
		roisum2 = []
		eff = efficies[i]
		curve_sums = (_corrected_range_sums(roilist[i], temp_list[i][9], eff)
					  if isinstance(eff, (list, tuple)) else None)
		eff_notes += roi_efficiency_notes(
			os.path.basename(str(temp_list[i][1])), roilist[i],
			temp_list[i][9], eff)
		for j in range(len(roi_results[i])):
			if curve_sums is None:
				tResult2 = round(float(roi_results[i][j])/(float(eff)*float(livetdiv)),3)#efficiency corrected
			else:  # curve: sum of the channel-wise corrected counts
				tResult2 = round(curve_sums[j]/float(livetdiv),3)
			combined_string += f" ({roilist[i][j]})= {round(float(roi_results[i][j])/float(livetdiv),3)};"
			calculated_string += f" ({roilist[i][j]})= {tResult2};"
			tResult1 = round(float(roi_results[i][j])/float(livetdiv),3)#efficiency corrected
			roisum.append(tResult1)
			roisum2.append(tResult2)

			say_string += f" ({roilist[i][j]})= {tResult1};"
			say_string2 += f" ({roilist[i][j]})= {tResult2};"

		combined_string += "; all= "
		calculated_string += "; all= "
		say_string += "; all= "
		say_string2 += "; all= "
		# the sums rounded like the single values (A020: no
		# 0.30000000000000004 from summing rounded floats)
		file_sum = round(sum(roisum), 3)
		file_sum2 = round(sum(roisum2), 3)
		raw_sums.append(file_sum)
		combined_string += str(file_sum)
		calculated_string += str(file_sum2)
		say_string += str(file_sum)
		say_string2 += str(file_sum2)
		combined_string += "\n"
		calculated_string += "\n"
		say_string += "\n"
		say_string2 += "\n"
		per_file_messages.append(divisionlt + "Raw ROIs:\n" + say_string + "\n" + "Efficiency corrected ROIs:\n"  + say_string2)

	if divliv == True:
		# divided by livetime: the sum of the divided values (counts per
		# second), like the lines above it — before, the raw counts were
		# summed undivided under results that were divided (A020)
		allroi_sum = round(sum(raw_sums), 3)
	else:
		allroi_sum = 0
		for rlist in roi_results:
			allroi_sum += sum(rlist)

	return {
		"combined_string": combined_string,
		"calculated_string": calculated_string,
		"divisionlt": divisionlt,
		"allroi_sum": allroi_sum,
		"per_file_messages": per_file_messages,
		"eff_notes": eff_notes,
	}


def write_roi_report(filename, divisionlt, combined_string, allroi_sum,
					 calculated_string, notes=()):
	"""Schreibt den ROI-Rohzaehl-Report in ``filename`` – exakt dasselbe
	Dateilayout wie zuvor ``create_and_save_string``. UTF-8 (wie der
	Metadaten-Report; vorher die Locale); ein Schreibfehler ist eine
	``fsutil.OutputError`` mit dem absoluten Pfad, eine halbe Datei bleibt
	nicht liegen (A010). *notes* (A062: ROIs mit leeren Kanälen) stehen,
	wenn es welche gibt, am Ende unter „Notes:“ — englisch wie der Rest der
	Datei; ohne sie ist die Datei byte-gleich zu vorher."""
	# divided by livetime the raw values are count rates (A020)
	raw_head = "Raw ROI count (per second):\n" if divisionlt else "Raw ROI count:\n"
	write_text_output(filename, "".join([
		divisionlt,
		"\n",
		raw_head,
		combined_string.strip(),
		"\nSum of all raw ROIs from all files:\n",
		str(allroi_sum),
		"\n\nEfficiency/time correct ROI count:\n",
		calculated_string.strip(),
	] + (["\n\nNotes:\n", "\n".join(str(n) for n in notes)] if notes else [])),
		encoding="utf-8")

	# the path line of every written output (A041; before the one German
	# line of the program, "String erfolgreich in '…' gespeichert.")
	print(tr("msg.console.saved") % os.path.abspath(filename))


#: the files of the HDTV export: spectrum, calibration list, calibration
HDTV_EXTENSIONS = ('.spc', '.spc_cal', '.cal')


def _hdtv_base(path, taken=()):
	"""The common stem of the HDTV files of the spectrum *path*:
	``<path>-hdtv``, with an ``x`` appended until none of
	``<stem>.spc``, ``<stem>.spc_cal``, ``<stem>.cal`` exists — the three
	files of one spectrum always share the stem, an existing file is never
	written into. *taken*: stems already given to other spectra of the same
	run (a file named twice)."""
	stem = path + '-hdtv'
	while stem in taken or any(os.path.exists(stem + ext)
							   for ext in HDTV_EXTENSIONS):
		stem += 'x'
	return stem


def export_hdtv_files(flnmlst, calibrations=None, notes=None):
	"""GUI-agnostischer Rechenkern des HDTV-Exports. Schreibt fuer jede
	Eingabedatei neben sie (A045, nach dem HDTV-Quelltext):

	* ``<in>-hdtv.spc``: die Counts, einer je Zeile, dahinter die Zeiten als
	  Kommentarzeilen ``# Real time <s> seconds`` / ``# Live time <s> seconds``
	  (HDTV ueberliest ``#`` an jeder Stelle; plotSPE liest sie wieder,
	  :mod:`plotspe.core.textspec`);
	* ``<in>-hdtv.spc_cal``: die Kalibrierliste aller Spektren fuer
	  ``calibration position list read`` — je Spektrum eine Zeile
	  ``<Name der .spc>: c0   c1   c2``; HDTV nennt ein geladenes Spektrum
	  nach dem Dateinamen (``os.path.basename``) und wendet nur Zeilen an,
	  deren Name dazu passt (vor A045 stand dort der Name der Kalibrierdatei
	  selbst — HDTV fand keine Zuordnung);
	* ``<in>-hdtv.cal``: die Kalibrierung dieses Spektrums in EINER Zeile,
	  nur Zahlen (``c0 c1 c2``), fuer ``calibration position read``.

	Die Kalibrierung (A048): *calibrations* je Datei ``(k0, k1, k2)`` oder
	None fuer "unkalibriert" — die des Plots (Override, eigene, Uebertrag;
	:mod:`plotspe.core.energy_cal`, so uebergibt sie der Treiber); ohne
	*calibrations* die eigene der Datei. Ein unkalibriertes Spektrum bekommt
	keine Zeile in der Liste und keine ``.cal`` (vorher ``0 1 0``, das beim
	Wiederlesen als "kalibriert, E = Kanal" zurueckkam); dafuer ein Hinweis
	(:class:`~plotspe.i18n.Msg`) in der Liste *notes*, wenn gegeben. Ohne
	ein einziges kalibriertes Spektrum entfaellt auch die ``.spc_cal``.

	Ist einer der drei Namen schon vergeben, bekommen alle drei ein ``x``
	mehr (:func:`_hdtv_base`). Geschrieben wird wie beim CSV-Export ueber
	``write_to_file`` (UTF-8, ein Schreibfehler ist eine ``OutputError``
	mit dem absoluten Pfad, eine dabei neu angelegte halbe Datei wird
	entfernt). Gibt die geschriebenen Dateien zurueck (absolute Pfade, je
	Spektrum ``.spc_cal``, ``.spc``, ``.cal``, soweit geschrieben). Ein
	Spektrum, das sich nicht lesen laesst, ist ein Fehler (vor dem ersten
	Schreiben).
	"""
	from plotspe.core import energy_cal
	entries = []
	taken = set()
	for i, spefile in enumerate(flnmlst):
		spe = parse_file(spefile)
		if spe is None:
			raise ValueError(Msg("msg.core.not_a_spectrum",
								 name=os.path.basename(spefile)))
		stem = _hdtv_base(spe[0], taken)
		taken.add(stem)
		if calibrations is None:
			cal = energy_cal.resolve(spe)
			cal = cal.koeff if cal.calibrated else None
		else:
			cal = calibrations[i]
		koeff = None if cal is None else [str(float(k)) for k in cal]
		if koeff is None and notes is not None:
			notes.append(Msg("msg.core.hdtv_uncalibrated",
							 name=os.path.basename(spe[0])))
		entries.append((spe, stem, koeff))
	cal_list = ''.join('%s: %s\n' % (os.path.basename(stem + '.spc'),
									  '   '.join(koeff))
					   for _spe, stem, koeff in entries if koeff is not None)
	written = []
	for spe, stem, koeff in entries:
		times = ''
		try:
			live, real = (format_seconds(seconds(t))
						  for t in (spe[2] or '').split()[:2])
			times = '# Real time %s seconds\n# Live time %s seconds\n' % (real, live)
		except ValueError:
			pass       # no $MEAS_TIM: only the counts
		exts = ['.spc']
		if cal_list:
			write_to_file(stem + '.spc_cal', cal_list)
			exts.insert(0, '.spc_cal')
		write_to_file(stem + '.spc', ''.join(str(c) + '\n' for c in spe[9]) + times)
		if koeff is not None:
			write_to_file(stem + '.cal', ' '.join(koeff) + '\n')
			exts.append('.cal')
		written += [os.path.abspath(stem + ext) for ext in exts]
	return written

def csv_to_xlsx(csv_filename, xlsx_filename=None):
    """
    Converts a space-delimited CSV file to an XLSX file in the same directory as the input file.

    No longer used by the program (A007: the xlsx export is
    :mod:`plotspe.core.xlsx_export`, a workbook of formulas); kept as a
    helper. pandas is imported only here, when it is called.
    
    Parameters:
        csv_filename (str): The name of the CSV file to convert. Should include the .csv extension.
        xlsx_filename (str): The name of the output XLSX file. If None, the output will have the same 
                             name as the input CSV file, but with a .xlsx extension.
                             
    Returns:
        str: Path to the created XLSX file.
    """
    #import os
    
    # Import necessary modules
    try:
        import pandas as pd
    except ImportError:
        raise ImportError("The 'pandas' library is required but not installed. Install it with 'pip install pandas'.")
    
    try:
        from openpyxl import Workbook
    except ImportError:
        raise ImportError("The 'openpyxl' library is required but not installed. Install it with 'pip install openpyxl'.")
    
    # Ensure the input file exists
    if not os.path.isfile(csv_filename):
        raise FileNotFoundError(f"The file '{csv_filename}' was not found in the current directory.")
    
    # Determine the output XLSX filename
    input_dir = os.path.dirname(csv_filename) or os.getcwd()
    if xlsx_filename is None:
        xlsx_filename = os.path.join(input_dir, os.path.splitext(os.path.basename(csv_filename))[0] + ".xlsx")
    elif not os.path.dirname(xlsx_filename):
        # a bare name -> put it next to the CSV; a name that already carries a
        # directory is used as-is (avoids doubling the path)
        xlsx_filename = os.path.join(input_dir, xlsx_filename)
    
    # Load CSV into a DataFrame and save it as XLSX
    try:
        df = pd.read_csv(csv_filename, delimiter=r'\s+', engine='python')
        df.to_excel(xlsx_filename, index=False, engine='openpyxl')
    except Exception as e:
        raise RuntimeError(Msg("msg.core.csv_to_xlsx_failed", csv=csv_filename,
                               xlsx=xlsx_filename, error=e))
    
    print(tr("msg.console.csv_converted") % (csv_filename, xlsx_filename))
    return os.path.abspath(xlsx_filename)
