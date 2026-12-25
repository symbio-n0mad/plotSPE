import os

from plotspe.core.fsutil import read_text_lines as _read_lines


def seconds(text):
	"""A time of ``$MEAS_TIM`` (or a channel content) as a number: an
	``int`` for a whole number (``"300"``, also ``"300.000"``), else a
	``float`` (``"22.545"``, A045: a text spectrum keeps the fractions of
	its times). Raises ``ValueError`` for no number."""
	if isinstance(text, int):
		return text
	if isinstance(text, str):
		try:
			return int(text)
		except ValueError:
			pass
	value = float(text)
	return int(value) if value.is_integer() else value


#: a channel content as a number (same rule as for times)
count_value = seconds


def format_seconds(value):
	"""Text of a time for ``$MEAS_TIM``: a whole number as before (``"300"``),
	else at most 6 decimals without trailing zeros (``"22.545"``); a text
	is returned as it is."""
	if isinstance(value, str):
		return value
	if isinstance(value, int):
		return str(value)
	value = float(value)
	if value.is_integer():
		return "%d" % value
	return ("%.6f" % value).rstrip("0").rstrip(".")


def dead_time(live, real):
	"""``(dead, longer)``: the dead time real − live (seconds, as
	numbers), never below 0 — and whether the live time is longer than the
	real time (A051: a faulty file or text spectrum showed a negative dead
	time). Only what is shown is limited; rates and sums use the times as
	given."""
	longer = live > real
	return (0 if longer else real - live), longer


def live_exceeds_real_note(name, live, real):
	"""The note for a spectrum whose live time is longer than its real
	time (a ``Msg``), shown where its dead time is shown (A051)."""
	from plotspe.i18n import Msg
	return Msg("msg.core.live_exceeds_real", name=name,
			   live=format_seconds(live), real=format_seconds(real))


def parse_file(filepath, lines=None): #spe dateien generell einlesen mit bedingungen vom anfang
	"""The parsed spectrum of *filepath* (the list layout every caller
	indexes), or None when it cannot be read. *lines* are the file's lines
	already read with ``read_text_lines`` (A011 punkt 9: callers that need
	several readers read the file once); None reads them here."""
	# Liste, die die geforderten Informationen speichert
	result = []

	# Pfad und Basisname ohne Dateiendung hinzufügen
	result.append(filepath)
	result.append(os.path.splitext(os.path.basename(filepath))[0])

	try:
		if lines is None:
			lines = _read_lines(filepath)

		# Suche nach den gewünschten Informationen
		meas_tim_index = next((i for i, line in enumerate(lines) if line.startswith("$MEAS_TIM")), None)
		data_index = next((i for i, line in enumerate(lines) if line.startswith("$DATA")), None)
		presets_index = next((i for i, line in enumerate(lines) if line.startswith("$PRESETS")), None)
		ener_fit_index = next((i for i, line in enumerate(lines) if line.startswith("$ENER_FIT")), None)
		mca_cal_index = next((i for i, line in enumerate(lines) if line.startswith("$MCA_CAL")), None)
		shape_cal_index = next((i for i, line in enumerate(lines) if line.startswith("$SHAPE_CAL")), None)

		# Zweite Einträge extrahieren
		result.append(lines[meas_tim_index + 1].strip() if meas_tim_index is not None else None)
		result.append(lines[data_index + 1].strip() if data_index is not None else None)
		result.append(data_index + 1 if data_index is not None else None)

		# Zwei Zeilen nach $PRESETS
		result.append(lines[presets_index + 1:presets_index + 3] if presets_index is not None else [])

		# Zeile nach $ENER_FIT
		result.append(lines[ener_fit_index + 1].strip() if ener_fit_index is not None else None)

		# Zwei Zeilen nach $MCA_CAL
		result.append(lines[mca_cal_index + 1:mca_cal_index + 3] if mca_cal_index is not None else [])

		# Zwei Zeilen nach $SHAPE_CAL
		result.append(lines[shape_cal_index + 1:shape_cal_index + 3] if shape_cal_index is not None else [])

		# $DATA: "first last" - the file holds last-first+1 counts for the
		# channels first..last (A034: before, a start channel other than 0
		# took last+1 lines, i.e. the $ROI block etc. as counts). result[9]
		# always starts at channel 0, so that every reader can index it by
		# the channel number that calibration and $ROI use: the channels
		# below the start hold nothing ("0"). Written back
		# (save_output_file: "0 N-1"), the file reads the same again.
		numbers = result[3].split()
		first, last = int(numbers[0]), int(numbers[1])
		if first < 0:
			raise ValueError("$DATA %r starts below channel 0" % result[3])
		start = result[4] + 1
		end = start + max(0, last - first + 1)
		result.append(["0"] * first + [line.strip() for line in lines[start:end]])
		# Bereich vor "CHANNELS" (von Anfang bis result[4])
		result.append([line.strip() for line in lines[:result[4]]])

		# Bereich nach "CHANNELS" (nach dem letzten Kanal bis zum Ende)
		result.append([line.strip() for line in lines[end:]])

	except Exception:
		# no output (A034): the callers say it in their own way (None ->
		# "could not be read", batch "unreadable"); a print here only
		# cluttered the console of the automation
		return None

	return result
def parse_meta(filepath, lines=None):
	"""*lines*: as for :func:`parse_file`."""
	# Liste, die die geforderten Informationen speichert
	result = []

	# Pfad und Basisname ohne Dateiendung hinzufügen

	try:
		if lines is None:
			lines = _read_lines(filepath)

		# Suche nach den gewünschten Informationen
		spec_id = next((i for i, line in enumerate(lines) if line.startswith("$SPEC_ID")), None)
		date_mea = next((i for i, line in enumerate(lines) if line.startswith("$DATE_MEA")), None)
		meas_tim_index = next((i for i, line in enumerate(lines) if line.startswith("$MEAS_TIM")), None)
		presets_index = next((i for i, line in enumerate(lines) if line.startswith("$PRESETS")), None)
		ener_fit_index = next((i for i, line in enumerate(lines) if line.startswith("$ENER_FIT")), None)

		# Zweite Einträge extrahieren
		result.append(lines[spec_id + 1].strip() if spec_id is not None else None)

		# Zwei Zeilen nach $PRESETS
		result.append(lines[presets_index + 1:presets_index + 3] if presets_index is not None else [])

		# Zeile nach $ENER_FIT
		result.append(lines[ener_fit_index + 1].strip() if ener_fit_index is not None else None)

		# Zwei Zeilen nach $MCA_CAL

		# Zwei Zeilen nach $SHAPE_CAL

		# Zeilen 13 bis 4108
		


	except Exception:
		return None              # quiet, as parse_file (A034)

	return result
def parse_text_file(file_path, lines=None):
	"""
	Parses a text file, extracting specific sections based on $ markers.
	Handles both single-line and multi-line sections properly.
	*lines*: as for :func:`parse_file`.
	"""
	if lines is None:
		try:
			lines = _read_lines(file_path)
		except Exception as e:
			return f"Error reading file: {e}"

	# Resultat-String-Liste
	results = []

	# Hilfsvariablen
	idx = 0
	total_lines = len(lines)

	while idx < total_lines:
		line = lines[idx].strip()

		# Abschnittskennung prüfen
		if line.startswith('$'):
			if line.startswith('$SPEC_ID:'):
				# SPEC_ID hat eine Zeile
				spec_id = lines[idx].strip().split(':', 1)[1].strip()
				idx += 1

			elif line.startswith('$SPEC_REM:'):
				# SPEC_REM ist ein mehrzeiliger Abschnitt
				rem_lines = []
				idx += 1
				while idx < total_lines and not lines[idx].strip().startswith('$'):
					rem_lines.append(lines[idx].strip())
					idx += 1
				results.append("SPEC_REM:")
				results.extend(rem_lines)

			elif line.startswith('$DATE_MEA:'):
				# DATE_MEA hat eine Zeile
				date_mea = lines[idx].strip().split(':', 1)[1].strip()
				idx += 1

			elif line.startswith('$MEAS_TIM:'):
				# MEAS_TIM hat eine Zeile
				meas_tim = lines[idx].strip().split(':', 1)[1].strip()
				idx += 1

			elif line.startswith('$PRESETS:'):
				# PRESETS ist ein mehrzeiliger Abschnitt
				presets_lines = []
				idx += 1
				while idx < total_lines and not lines[idx].strip().startswith('$'):
					idx += 1

			elif line.startswith('$ENER_FIT:'):
				# ENER_FIT hat eine Zeile
				ener_fit = lines[idx].strip().split(':', 1)[1].strip()
				idx += 1

			elif line.startswith('$MCA_CAL:'):
				# MCA_CAL hat zwei Zeilen
				mca_cal_lines = []
				idx += 1
				for _ in range(2):
					if idx < total_lines and not lines[idx].strip().startswith('$'):
						mca_cal_lines.append(lines[idx].strip())
						idx += 1
				results.append("MCA_CAL:")
				results.extend(mca_cal_lines)

			elif line.startswith('$SHAPE_CAL:'):
				# SHAPE_CAL hat zwei Zeilen
				shape_cal_lines = []
				idx += 1
				for _ in range(2):
					if idx < total_lines and not lines[idx].strip().startswith('$'):
						shape_cal_lines.append(lines[idx].strip())
						idx += 1
				results.append("SHAPE_CAL:")
				results.extend(shape_cal_lines)

			else:
				# Überspringe unbekannte Marker
				idx += 1
		else:
			# Überspringe Zeilen, die nicht mit $ beginnen
			idx += 1

	# Ergebnisse zusammenführen
	final_result = "\n".join(results)
	return final_result
