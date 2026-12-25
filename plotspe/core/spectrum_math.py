import bisect
import itertools
import math
import os

from plotspe.core.roi import prepend_roi_list, trim_roi_list, parse_and_merge_intervals, find_roi
from plotspe.core.spe import format_seconds, parse_file, seconds, count_value
from plotspe.core.rebin import resample_by_energy, _channel_edges
from plotspe.core.fsutil import read_text_lines_or_none
from plotspe.core import energy_cal
from plotspe.core.efficiency import EMPTY, is_empty
from plotspe.i18n import Msg, tr

# Add and Subtract read each file ONCE and hand its lines to both readers,
# parse_file and find_roi (A011 punkt 9 — before two or three reads per
# file). A file that cannot be read gives None: then each reader reads it
# itself and fails exactly as before.


# --------------------------------------------------------------------------- #
# Per-spectrum efficiency (A004)
# --------------------------------------------------------------------------- #
# A spectrum's efficiency DIVISOR is either one number (scalar mode) or one
# value per channel (curve mode, ``core.efficiency.efficiency_vector`` with
# ``fallback=None``: a ``None`` entry is a channel outside the curve's validity
# range and stays uncorrected — the neutral divisor 1.0). ``None`` as a whole
# means "no correction". A divisor <= 0 (or not finite) is never physical —
# a negative one would turn Subtract into an addition — and counts as the
# neutral 1.0 everywhere (A004). An entry ``efficiency.EMPTY`` (A062) is a
# channel without a usable efficiency (outside the curve with "hide", an
# implausible extrapolation): it has no corrected value — in a summed or
# subtracted spectrum it counts 0.
def _usable(value):
    """*value* as a usable divisor, or 1.0 (:data:`EMPTY` stays)."""
    if value is None:
        return 1.0
    if is_empty(value):
        return EMPTY
    value = float(value)
    return value if value > 0.0 and math.isfinite(value) else 1.0


def divisor_at(divisor, channel):
    """The divisor that applies to *channel* (1.0 for a neutral entry,
    :data:`EMPTY` for a channel without a usable efficiency)."""
    if isinstance(divisor, (list, tuple)):
        return _usable(divisor[channel] if channel < len(divisor) else None)
    return _usable(divisor)


def is_neutral_efficiency(divisor):
    """True when *divisor* changes no channel: none, 1, or a per-channel
    list whose every entry is neutral or 1 (an empty channel is a change)."""
    if isinstance(divisor, (list, tuple)):
        return all(not is_empty(v) and _usable(v) == 1.0 for v in divisor)
    return _usable(divisor) == 1.0


def corrected_count(count, divisor):
    """``count / divisor`` — or the count itself where the quotient is not
    finite (a tiny but positive curve value, e.g. 1e-310 from an absurdly
    steep curve, would give ``inf``): such a channel stays uncorrected like
    one with an unusable divisor, so Add/Subtract never end in an
    ``OverflowError`` (A012 punkt 21). A channel without a usable efficiency
    (*divisor* :data:`EMPTY`, A062) counts 0."""
    if is_empty(divisor):
        return 0.0
    value = float(count) / divisor
    return value if math.isfinite(value) else float(count)


def divide_by_efficiency(counts, divisor):
    """``counts[i] / divisor(i)`` as floats, unrounded (a channel whose
    quotient is not finite stays uncorrected, :func:`corrected_count`)."""
    return [corrected_count(c, divisor_at(divisor, i))
            for i, c in enumerate(counts)]


def _efficiency_title(title, divisors):
    """The result title gets "efficiency-corrected" when any spectrum went
    in with an efficiency other than 1 — and only then."""
    if divisors and not all(is_neutral_efficiency(d) for d in divisors):
        return title[:-1] + ", efficiency-corrected)"
    return title


def koeff_of_spe(spe):
    """Own energy calibration (k0, k1, k2) of a parsed spectrum
    (:func:`plotspe.core.energy_cal.own_calibration`), else the identity
    (0, 1, 0) meaning channel == energy. No override, no carry-over: what
    the file itself says."""
    own = energy_cal.own_calibration(spe)
    return energy_cal.IDENTITY if own is None else own


def _koeffs(parsed, koeffs):
    """The calibration of each parsed spectrum: *koeffs* as given (the
    window's driver resolves them like the plot, overrides included —
    A037), else the one rule of :mod:`plotspe.core.energy_cal` without
    overrides (own calibration, carry-over from the spectrum above)."""
    if koeffs is not None:
        return [tuple(float(k) for k in koeff) for koeff in koeffs]
    return energy_cal.koeffs(energy_cal.resolve_all(parsed))


def _divisors(divisors, n):
    """*divisors* per file (or all neutral when None)."""
    return list(divisors) if divisors is not None else [None] * n


class ChannelCountError(ValueError):
    """Channelwise Add/Subtract of spectra with different channel counts
    (A010 punkt 5): before, a longer later file raised an ``IndexError`` and
    a shorter subtrahend left the rest of the channels unrounded in the
    output. The text is meant for the user."""


def check_channel_counts(names, lengths):
    """Raise :class:`ChannelCountError` unless every spectrum has as many
    channels as the first one (*names* and *lengths* in the same order)."""
    for name, n in zip(names[1:], lengths[1:]):
        if n != lengths[0]:
            raise ChannelCountError(
                "spectra have different channel counts (%d vs %d: %s, %s) — "
                "use the energy-aligned variant"
                % (lengths[0], n, os.path.basename(str(names[0])),
                   os.path.basename(str(name))))


def _energy(koeff, channel):
    k0, k1, k2 = koeff
    return k0 + k1 * channel + k2 * channel * channel


def calibrations_differ(ref_koeff, koeff, n):
    """True when a spectrum with calibration *koeff* puts some channel of
    ``0 .. n-1`` more than half a channel (of the reference calibration
    *ref_koeff* at that channel) away in energy from the reference: then a
    channelwise Add/Subtract combines counts that lie at visibly different
    energies. Smaller differences (a recalibration in the last digits)
    shift nothing by a channel and stay quiet (A020 Punkt 3)."""
    if tuple(map(float, ref_koeff)) == tuple(map(float, koeff)):
        return False
    for ch in range(max(int(n), 1)):
        e_ref = _energy(ref_koeff, ch)
        half = abs(_energy(ref_koeff, ch + 1) - e_ref) / 2.0
        noise = 1e-9 * (abs(e_ref) + 1.0)
        if abs(_energy(koeff, ch) - e_ref) > max(half, noise):
            return True
    return False


def _koeff_text(koeff):
    return " ".join("%g" % float(k) for k in koeff)


def calibration_warning(names, spectra, operation, koeffs=None):
    """The warning for a channelwise Add/Subtract (*operation* "add" or
    "subtract") of parsed *spectra* whose energy calibrations differ
    (:func:`calibrations_differ`) — or None. *koeffs*: the calibration of
    each spectrum (:func:`_koeffs`; the window passes the plot's, override
    included). The result is computed as before; the text names the files,
    their calibrations and the energy-aligned variant (A020 Punkt 3)."""
    koeffs = _koeffs(spectra, koeffs)
    ref_koeff = koeffs[0]
    n = len(spectra[0][9])
    odd = [(name, k) for name, k in zip(names[1:], koeffs[1:])
           if calibrations_differ(ref_koeff, k, n)]
    if not odd:
        return None
    if operation == "add":
        verb = Msg("msg.core.calibrations_differ.add")
        menu = Msg("msg.core.calibrations_differ.menu_add")
    else:
        verb = Msg("msg.core.calibrations_differ.subtract")
        menu = Msg("msg.core.calibrations_differ.menu_subtract")
    listed = "; ".join("%s: %s" % (os.path.basename(str(name)), _koeff_text(k))
                       for name, k in [(names[0], ref_koeff)] + odd)
    # a Msg (A042): English as before, the window and the console show it
    # in their language
    return Msg("msg.core.calibrations_differ", listed=listed,
               operation=verb, menu=menu)


def _noise(energy):
    """Rounding noise of an energy computed from a calibration."""
    return 1e-9 * (abs(energy) + 1.0)


def map_rois_to_grid(rois, koeff, ref_koeff, n, name=None, warnings=None):
    """ROIs (``"lo hi"`` strings) of a spectrum with calibration *koeff*,
    moved onto the *n*-channel grid of the reference calibration *ref_koeff*
    (A021 Punkt 1): the ROI spans the centre energies ``E(lo)`` .. ``E(hi)``
    of its first and last channel. Between two reference channels the bounds
    are rounded OUTWARD (A034): the lower one down to the last reference
    channel whose centre lies at or below it, the upper one up to the first
    whose centre lies at or above it, so the ROI loses nothing of its energy
    range (6..10 keV stays 6..10 keV, 6.3..10.3 keV becomes 6..11 on a
    1 keV grid). The result is cut to ``0 .. n-1``. A ROI that lies wholly
    outside the grid (``E_ref(-1/2) .. E_ref(n-1/2)``) is dropped, with a
    note in *warnings* (a list, may be None) naming file *name*."""
    edges = [float(e) for e in _channel_edges(n, ref_koeff)]
    centres = [float(_energy(ref_koeff, k)) for k in range(n)]
    descending = len(edges) > 1 and edges[-1] < edges[0]
    if descending:
        edges, centres = edges[::-1], centres[::-1]
    out = []
    for text in rois:
        lo, hi = (int(v) for v in text.split())
        e_a, e_b = sorted((_energy(koeff, lo), _energy(koeff, hi)))
        if e_b < edges[0] or e_a >= edges[-1]:
            a, b = 1, 0                               # wholly outside
        else:
            a = bisect.bisect_right(centres, e_a + _noise(e_a)) - 1
            b = bisect.bisect_left(centres, e_b - _noise(e_b))
            if descending:
                a, b = n - 1 - b, n - 1 - a
            a, b = max(a, 0), min(b, n - 1)
        if a > b:
            if warnings is not None:
                warnings.append(
                    "ROI %d-%d of %s lies outside the energy range of the "
                    "first spectrum and is left out"
                    % (lo, hi, os.path.basename(str(name))))
            continue
        out.append("%d %d" % (a, b))
    return out


def combine_spectra_aligned(flnmlst, divisors=None, warnings=None, koeffs=None):
    """Energy-aware ``Add``: every spectrum is resampled onto the FIRST file's
    energy grid (:func:`plotspe.core.rebin.resample_by_energy`) before the
    counts are summed, so spectra taken at different gains add up at matching
    energies. Output metadata/calibration/ROIs are the reference file's; times
    are summed. Returns ``(countlist, temp_list, livet, realt)`` like
    :func:`combine_spectra`, or None for <2 files.

    *divisors* (one per file, see :func:`divisor_at`) divides each spectrum
    by its own efficiency BEFORE it is resampled and summed; None or all
    neutral gives exactly the uncorrected result.

    The ROIs of the further spectra are moved onto the first file's channel
    grid by energy (:func:`map_rois_to_grid`, A021 Punkt 1) before they are
    joined; a ROI outside that grid is left out with a note in *warnings*.

    *koeffs* (A037): the calibration of each file as :func:`_koeffs` takes
    it — the window passes the plot's, override included."""
    if len(flnmlst) < 2:
        print(tr("msg.console.more_spectra"))
        return None
    divisors = _divisors(divisors, len(flnmlst))
    texts = [read_text_lines_or_none(f) for f in flnmlst]
    parsed = [parse_file(f, t) for f, t in zip(flnmlst, texts)]
    koeffs = _koeffs(parsed, koeffs)
    ref = parsed[0]
    ref_koeff = koeffs[0]
    n = len(ref[9])
    countlist = divide_by_efficiency(ref[9], divisors[0])
    livet = seconds(ref[2].split()[0])
    realt = seconds(ref[2].split()[1])
    roilist = [parse_and_merge_intervals(find_roi(flnmlst[0], texts[0]))]
    for k, filenm in enumerate(flnmlst[1:], start=1):
        spe = parsed[k]
        resampled = resample_by_energy(
            divide_by_efficiency(spe[9], divisors[k]), koeffs[k],
            ref_koeff, n)
        for i in range(n):
            countlist[i] += resampled[i]
        livet += seconds(spe[2].split()[0])
        realt += seconds(spe[2].split()[1])
        roilist.append(parse_and_merge_intervals(map_rois_to_grid(
            find_roi(filenm, texts[k]), koeffs[k], ref_koeff, n,
            name=filenm, warnings=warnings)))
    countlist = [int(round(c)) for c in countlist]
    temp_list = ref
    roilist_clean = parse_and_merge_intervals(
        list(itertools.chain.from_iterable(roilist)))
    temp_list[11] = prepend_roi_list(roilist_clean) + trim_roi_list(temp_list[11])
    temp_list[10][3] = str(temp_list[10][3]) + _efficiency_title(
        " (energy-aligned summed spectrum)", divisors)
    return countlist, temp_list, livet, realt


def subtract_spectra_aligned(flnmlst, divisors=None, koeffs=None):
    """Energy-aware ``Subtract``: like :func:`subtract_spectra_core` (normalize
    to the shortest livetime, subtract the rest from the first, round once at
    the end), but each
    subtracted spectrum is first resampled onto the FIRST file's energy grid.
    Output uses the reference (first) file's metadata. Returns
    ``(countlist, temp_list, livet, realt)``; the negative clamp stays in the
    GUI layer, as for the channelwise path. *divisors* and *koeffs* as for
    :func:`combine_spectra_aligned`."""
    if len(flnmlst) < 2:
        print(tr("msg.console.more_spectra"))
        return None
    divisors = _divisors(divisors, len(flnmlst))
    texts = [read_text_lines_or_none(f) for f in flnmlst]
    parsed = [parse_file(f, t) for f, t in zip(flnmlst, texts)]
    times = [seconds(p[2].split()[0]) for p in parsed]
    reals = [p[2].split()[1] for p in parsed]
    min_index = times.index(min(times))
    livet = format_seconds(times[min_index])
    realt = reals[min_index]
    ratios = [float(times[min_index]) / float(t) for t in times]
    koeffs = _koeffs(parsed, koeffs)
    ref = parsed[0]
    ref_koeff = koeffs[0]
    n = len(ref[9])
    countlist = [c * ratios[0]
                 for c in divide_by_efficiency(ref[9], divisors[0])]
    roilist = [parse_and_merge_intervals(find_roi(flnmlst[0], texts[0]))]
    for k in range(1, len(flnmlst)):
        spe = parsed[k]
        resampled = resample_by_energy(
            divide_by_efficiency(spe[9], divisors[k]), koeffs[k],
            ref_koeff, n)
        for i in range(n):
            countlist[i] -= resampled[i] * ratios[k]
    # rounded ONCE, at the end (A037 Punkt 4; like Add)
    countlist = [int(round(c)) for c in countlist]
    temp_list = ref
    # only the sample's (first) ROIs: those of the subtracted background
    # mark nothing in the result (A020 Punkt 4)
    temp_list[11] = prepend_roi_list(roilist[0]) + trim_roi_list(temp_list[11])
    temp_list[10][3] = str(temp_list[10][3]) + _efficiency_title(
        " (energy-aligned subtracted spectrum)", divisors)
    return countlist, temp_list, livet, realt


def divide_nested_lists_by_efficy(nested_lists, efficy):
	"""
	Diese Funktion teilt jede Zahl in allen inneren Listen durch den gegebenen Wert efficy,
	ohne dabei die Listenstruktur zu verändern.

	Parameter:
		nested_lists (list): Eine Liste, die andere Listen enthält, wobei jede innere Liste nur Zahlen enthält.
		efficy (float): Der Wert, durch den jede Zahl geteilt werden soll.

	Rückgabewert:
		list: Eine neue Liste mit der gleichen Struktur wie `nested_lists`, aber die Zahlen wurden durch efficy geteilt.
	"""
	if float(efficy) == 0:
		raise ValueError(Msg("msg.core.math.efficy_zero"))
	efficy = float(efficy)
	# Rekursiv durch jede innere Liste iterieren und Elemente durch efficy teilen
	return [[round(float(x) / efficy,4) for x in inner_list] for inner_list in nested_lists]
def divide_list_by_efficy(number_list, efficy):
	"""
	Teilt alle numerischen Elemente einer Liste (auch verschachtelte Listen) durch den Wert von efficy.

	Parameter:
		number_list (list): Die Liste der Zahlen oder verschachtelten Listen, die verarbeitet werden sollen.
		efficy (float): Der Wert, durch den die Zahlen geteilt werden.

	Returns:
		list: Eine Liste gleicher Struktur mit den berechneten Werten.
	"""
	if efficy == 0:
		raise ValueError(Msg("msg.core.math.efficy_zero"))

	def process_element(element):
		# Rekursiv verschachtelte Listen verarbeiten
		if isinstance(element, list):
			return [process_element(sub_element) for sub_element in element]
		elif isinstance(element, (int, float)):  # Nur numerische Typen verarbeiten
			return element / efficy
		else:
			raise TypeError(Msg("msg.core.math.unexpected_type", kind=type(element)))
	
	return [process_element(item) for item in number_list]
def divide_list_by_livetime(number_list, livetime):
	"""
	Teilt alle Elemente einer Liste von Zahlen durch den Wert von efficy.

	Parameter:
		number_list (list of float): Die Liste der Zahlen, die geteilt werden sollen.
		efficy (float): Der Wert, durch den die Zahlen geteilt werden.

	Returns:
		list of float: Eine neue Liste mit den berechneten Werten.
	"""
	if livetime == 0:
		raise ValueError(Msg("msg.core.math.livetime_zero"))
	livetime = float(livetime)
	return [round(float(x) / livetime,4) for x in number_list]
def add_to_list_elements(input_list, value_to_add):
	"""
	Erhöht alle Werte einer Liste um eine gegebene Zahl.

	:param input_list: List of numbers (int or float)
	:param value_to_add: Number to add to each element of the list
	:return: New list with updated values
	"""
	value = float(value_to_add)
	if value.is_integer():
		value = int(value)  # keep integer offsets integer (no 6 -> 6.0)
	return [element + value for element in input_list]


def combine_spectra(flnmlst, divisors=None, warnings=None, koeffs=None):
	"""
	Reine Rechenkern-Funktion des "Add"-Vorgangs: liest alle Dateien aus flnmlst,
	summiert deren Counts kanalweise auf, summiert die Messzeiten und fasst die
	ROIs zusammen. Verändert das temp_list-Datenmodell (ROI-Block + Titel) genau
	wie zuvor die GUI-Closure.

	Parameter:
		flnmlst (list): Liste der Dateipfade (mindestens zwei fuer eine Addition).
		divisors (list | None): je Datei ihre Effizienz (Zahl oder je Kanal,
			siehe :func:`divisor_at`). Jedes Spektrum geht durch SEINE Effizienz
			geteilt in die Summe ein; die Summe wird auf ganze Counts gerundet und
			der Titel nennt "efficiency-corrected". None oder lauter 1: exakt die
			bisherige ganzzahlige Summe.

	Returns:
		tuple | None: (countlist, temp_list, livet, realt), oder None wenn weniger
		als zwei Dateien uebergeben wurden (dann findet keine Addition statt).

	Raises:
		ChannelCountError: ein Spektrum hat eine andere Kanalzahl als das
		erste (kanalweise geht das nicht; die energie-ausgerichtete Variante
		rechnet auf das Gitter des ersten um).

	``warnings`` (A020): eine Liste, an die der Text von
	:func:`calibration_warning` angehaengt wird, wenn sich die
	Kalibrierungen unterscheiden; das Ergebnis bleibt dasselbe.
	``koeffs`` (A037): je Datei die Kalibrierung, mit der der Plot sie
	zeichnet (Override eingeschlossen); None = die Regel von
	:mod:`plotspe.core.energy_cal` ohne Override.
	"""
	roilist = []
	roilist_clean = []
	countlist = []
	livet = 0
	realt = 0

	if len(flnmlst) < 2:  # for addition more than one needed
		print(tr("msg.console.more_spectra"))
		return None

	divisors = _divisors(divisors, len(flnmlst))
	corrected = not all(is_neutral_efficiency(d) for d in divisors)
	ref = None  # output metadata comes from the FIRST (master) spectrum
	parsed = []
	for k, filenm in enumerate(flnmlst):  # Für jede Datei
		lines = read_text_lines_or_none(filenm)  # one read for both readers
		roilist.append(parse_and_merge_intervals(find_roi(filenm, lines)))
		temp_list = parse_file(filenm, lines)
		parsed.append(temp_list)
		if ref is None:
			ref = temp_list
			countlist = [0] * len(temp_list[9])
		else:  # channelwise: every spectrum as long as the first (A010)
			check_channel_counts([flnmlst[0], filenm],
								 [len(ref[9]), len(temp_list[9])])

		# Werte von temp_list[9] in countlist aufsummieren
		if corrected:  # each spectrum divided by ITS efficiency
			for i, value in enumerate(divide_by_efficiency(temp_list[9], divisors[k])):
				countlist[i] += value
		else:
			for i in range(len(temp_list[9])):
				countlist[i] += count_value(temp_list[9][i])
		# jede Messzeit GENAU EINMAL summieren (Split-Messung -> Gesamtzeit)
		meas = temp_list[2].split()
		livet += seconds(meas[0])
		realt += seconds(meas[1])

	# rounded to whole counts, like every other result (whole numbers stay
	# as they are; decimal channel contents of a text spectrum, A045, and
	# efficiency-corrected ones are rounded once, half to even)
	countlist = [int(round(c)) for c in countlist]
	if warnings is not None:  # before ref is changed below
		text = calibration_warning(flnmlst, parsed, "add", koeffs)
		if text:
			warnings.append(text)
	roilist_clean = parse_and_merge_intervals(list(itertools.chain.from_iterable(roilist)))
	ref[11] = prepend_roi_list(roilist_clean) + trim_roi_list(ref[11])
	ref[10][3] = str(ref[10][3]) + _efficiency_title(" (summed spectrum)", divisors)

	return countlist, ref, livet, realt


def subtract_spectra_core(flnmlst, divisors=None, warnings=None, koeffs=None):
	"""
	Reine Rechenkern-Funktion des "Subtract"-Vorgangs: liest alle Dateien aus
	flnmlst, normalisiert alle Counts auf die kuerzeste Livetime, subtrahiert alle
	weiteren Spektren vom ersten und rundet (einmal, am Ende). Fasst die ROIs zusammen und veraendert
	das temp_list-Datenmodell (ROI-Block + Titel) wie zuvor die GUI-Closure.

	Der Clamp negativer Werte bleibt bewusst ausserhalb (in der GUI-Adapter-Schicht
	via check_and_handle_negatives), damit die Semantik identisch bleibt.

	Parameter:
		flnmlst (list): Liste der Dateipfade (mindestens zwei fuer eine Subtraktion).
		divisors (list | None): je Datei ihre Effizienz wie bei
			:func:`combine_spectra` — jedes Spektrum geht durch SEINE Effizienz
			geteilt ein (vor der Livetime-Normierung, gerundet wie bisher).
			None oder lauter 1: exakt das bisherige Ergebnis.

	Returns:
		tuple: (countlist, temp_list, livet, realt), oder None bei weniger als
		zwei Dateien.

	Raises:
		ChannelCountError: wie bei :func:`combine_spectra`.

	``warnings``, ``koeffs``: wie bei :func:`combine_spectra` (A020, A037).
	"""
	countlist = []
	roilist = []
	roilist_clean = []
	timelist = []
	realtimelist = []

	if len(flnmlst) < 2:  # for addition more than one needed
		print(tr("msg.console.more_spectra"))
		return None
	else:
		ratiolist = []
		lengths = []
		parsed = []  # each file read and parsed once (A011), used below

		for filenm in flnmlst:  # Für jede Datei
			lines = read_text_lines_or_none(filenm)
			roilist.append(parse_and_merge_intervals(find_roi(filenm, lines)))
			temp_list = parse_file(filenm, lines)
			parsed.append(temp_list)
			meas = temp_list[2].split()
			timelist.append(meas[0])
			realtimelist.append(meas[1])
			lengths.append(len(temp_list[9]))
		# channelwise: every spectrum as long as the first (A010)
		check_channel_counts(flnmlst, lengths)
		if warnings is not None:
			text = calibration_warning(flnmlst, parsed, "subtract", koeffs)
			if text:
				warnings.append(text)

		timelist_int = list(map(seconds, timelist))
		# Index der kleinsten Zahl
		min_index = timelist_int.index(min(timelist_int))
		# Index der größten Zahl
		max_index = timelist_int.index(max(timelist_int))

		livet = timelist[min_index]
		realt = realtimelist[min_index]  # realtime of the reference (shortest-livetime) spectrum

		for i, filenm in enumerate(flnmlst):  # Für jede Datei

			ratiolist.append(float(timelist[min_index]) / float(timelist[i]))

		divisors = _divisors(divisors, len(flnmlst))
		corrected = not all(is_neutral_efficiency(d) for d in divisors)
		ref = parsed[0]  # output metadata = the master (first) spectrum
		countlist = ref[9]
		if corrected:  # each spectrum divided by ITS efficiency
			countlist = divide_by_efficiency(countlist, divisors[0])
		for n, element in enumerate(countlist):
			countlist[n] = float(countlist[n]) * ratiolist[0]

		for k, filenm in enumerate(flnmlst):  # Für jede Datei

			if (k > 0):
				spe = parsed[k]
				counts = spe[9]
				if corrected:
					counts = divide_by_efficiency(counts, divisors[k])
				for i in range(len(counts)):
					countlist[i] = float(countlist[i]) - float(counts[i]) * ratiolist[k]
		# erst am Ende gerundet, wie Add (A037 Punkt 4: vorher nach jedem
		# Abzug - ab drei Spektren lag das Ergebnis dann um 1 Count daneben)
		countlist = [int(round(c)) for c in countlist]

	# only the sample's (first) ROIs: those of the subtracted background
	# mark nothing in the result; Add keeps the union (A020 Punkt 4)
	ref[11] = prepend_roi_list(roilist[0]) + trim_roi_list(ref[11])
	ref[10][3] = str(ref[10][3]) + _efficiency_title(" (subtracted spectrum)", divisors)

	return countlist, ref, livet, realt
