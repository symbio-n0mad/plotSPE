from plotspe.core.fsutil import read_text_lines
from plotspe.i18n import Msg


def prepend_roi_list(input_list):
	# Erstelle eine neue Liste mit "$ROI:", der Länge der Eingabeliste und den Elementen der Eingabeliste
	result_list = ["$ROI:", str(len(input_list))] + input_list
	return result_list
def trim_roi_list(input_list):
	# Überprüfen, ob die Liste "$ROI:" enthält und das Format passt
	if len(input_list) > 1 and input_list[0] == "$ROI:":
		try:
			num_elements = int(input_list[1])  # Zahl nach "$ROI:" lesen
			remove_count = num_elements + 2   # Anzahl der zu entfernenden Elemente
			return input_list[remove_count:]  # Liste ab dem entsprechenden Index zurückgeben
		except ValueError:
			raise ValueError(Msg("msg.core.roi.count_not_a_number"))
	else:
		raise ValueError(Msg("msg.core.roi.not_a_roi_list"))
def merge_intervals(intervals):
	"""
	Fasst sich überschneidende Intervalle zusammen und sortiert die Liste aufsteigend.

	Args:
		intervals (list): Eine Liste von Zahlenpaaren [(x1, y1), (x2, y2), ...].

	Returns:
		list: Eine Liste der zusammengefassten und sortierten Intervalle.
	"""
	if not intervals:
		return []

	# Sortiere die Intervalle nach dem ersten Wert
	intervals.sort(key=lambda x: x[0])

	merged = [intervals[0]]

	for current in intervals[1:]:
		previous = merged[-1]
		# Überprüfen, ob sich die Intervalle überschneiden
		if current[0] <= previous[1]:
			# Zusammenfassen der Intervalle
			merged[-1] = (previous[0], max(previous[1], current[1]))
		else:
			# Kein Überschneiden, Intervall hinzufügen
			merged.append(current)

	return merged
def parse_and_merge_intervals(interval_strings):
	"""
	Wandelt eine Liste von Strings (Zahlenpaaren) in echte Intervalle um, überprüft auf Überschneidungen,
	fasst diese zusammen und gibt die Liste als Strings zurück.

	Args:
		interval_strings (list): Eine Liste von Strings, z. B. ['185 195', '245 263', ...]

	Returns:
		list: Eine sortierte Liste der zusammengefassten Intervalle als Strings ['x1 y1', 'x2 y2', ...].
	"""
	# Strings in Zahlenpaare umwandeln
	intervals = [tuple(map(int, s.split())) for s in interval_strings]
	
	# Funktion zur Verschmelzung aufrufen
	merged_intervals = merge_intervals(intervals)

	# Konvertiere die Tupel zurück in Strings
	return [f"{x[0]} {x[1]}" for x in merged_intervals]
def sum_values_by_ranges(range_list, long_list):
	"""
	Addiert Werte aus long_list basierend auf den Bereichsangaben in range_list.

	:param range_list: Liste von Zahlenpaaren als Strings, z. B. ['185 195', '245 263']
	:param long_list: Liste von Zahlenwerten (oder Strings, die Zahlen darstellen).
	:return: Eine Liste mit Summen, entsprechend den Zahlenbereichen in range_list.
	"""
	result = []
	# Sicherstellen, dass long_list numerische Werte enthält
	numeric_list = [float(x) for x in long_list]  # Optional `float` oder `int` wählen
	for range_pair in range_list:
		start, end = map(int, range_pair.split())  # Zahlenpaare in start und end aufteilen
		# whole counts; decimal channel contents (text spectra, A045) rounded
		# once, half to even
		result.append(int(round(sum(numeric_list[start:end + 1]))))
	return result
def find_roi_index(lines):
	"""
	Sucht in einer Liste nach der ersten Zeile mit "$ROI:" und gibt deren Index zurück.

	Args:
		lines (list): Eine Liste von Strings, in der gesucht wird.

	Returns:
		int: Der Index der ersten Zeile mit "$ROI:", oder -1, falls sie nicht gefunden wurde.
	"""
	try:
		return lines.index("$ROI:")
	except ValueError:
		return -1
def find_roi(file_path, lines=None, strict=False):
	"""
	Liest den ROI-Bereich aus einer Datei basierend auf der Zeile mit "$ROI:".

	Args:
		file_path (str): Der Pfad zur Textdatei.
		lines (list | None): die schon mit ``read_text_lines`` gelesenen Zeilen
			der Datei (A011 punkt 9: einmal lesen, mehrere Leser); None liest hier.
		strict (bool): ein unlesbarer ``$ROI``-Block (oder eine unlesbare
			Datei) wirft ``ValueError`` (bzw. ``OSError``) - fuer Aufrufer,
			die es dem Benutzer auf ihre Weise sagen (Batch-Auswertung, A024).

	Returns:
		list: Eine Liste mit den eingelesenen Zeilen im ROI-Bereich; ohne
		*strict* eine leere Liste, wenn Datei oder Block nicht lesbar sind -
		ohne Konsolenausgabe (A024 Punkt 6a, wie ``parse_file`` seit A034:
		die Aufrufer sagen es auf ihre Weise, ein print verstopfte nur die
		Konsole der Automatik).
	"""
	roi_lines = []

	try:
		if lines is None:
			lines = read_text_lines(file_path)

		# Suche nach der Zeile mit "$ROI:"
		for i, line in enumerate(lines):
			if line.strip() == "$ROI:":
				# Nächste Zeile enthält die Anzahl
				count = int(lines[i + 1].strip())
				# ROI-Bereich einlesen
				roi_lines = lines[i + 2:i + 2 + count]
				break

	except IndexError:
		if strict:
			raise ValueError("the $ROI block ends before its count") from None
		return []
	except (IOError, ValueError):
		if strict:
			raise
		return []

	return [line.strip() for line in roi_lines]
