import math
import re

from plotspe.core.gnuplot_backend import gp_path


# The characters that make a cairo/libgd terminal run a text through its
# enhanced-text processor (gnuplot 5.4: without one of them the text is drawn
# as it is, the svg terminal always processes).
ENHANCED_MARKUP = frozenset("_^{}@&~")


def gp_text(text):
	"""*text* (title, axis label, legend entry) spelled for the inside of a
	double-quoted gnuplot string, so that it appears in the plot as typed
	(A010 punkt 3).

	A ``"`` would end the string and break the script; it becomes ``\\"``.
	A backslash first passes gnuplot's string parser (``\\\\`` -> ``\\``).
	The program's terminals (pngcairo, pdfcairo, wxt, png) hand a text to the
	enhanced-text processor only when it contains one of
	:data:`ENHANCED_MARKUP` — and that processor takes a single ``\\`` as its
	own escape. So: a text with markup gets each ``\\`` four times, any
	other text twice (checked with gnuplot 5.4.4 in pngcairo, pdfcairo and
	png: ``C:\\temp\\neu`` appears as it is, with and without ``_x``).
	Consequence: gnuplot's own escapes (``\\n``, octal ``\\316``) no longer work
	in titles, labels and legends — the text is literal, as in matplotlib.
	Text without ``"`` and ``\\`` is returned unchanged (goldens); the markup
	``_ ^ { } @ & ~`` still works. The custom commands are NOT passed through
	here — sent verbatim."""
	backslash = "\\\\\\\\" if ENHANCED_MARKUP.intersection(text) else "\\\\"
	return text.replace("\\", backslash).replace('"', '\\"')


# Spectra of different length: the data file pads the shorter ones with NaN
# (``gnuplot_backend.gp.m_str``). As "missing", such a row is skipped whole —
# otherwise its x (computed from the row number) would still widen the x
# autoscale to the longest spectrum's channels for EVERY curve (gnuplot 5.4).
# Only emitted when lengths differ, so equal spectra (the goldens) are
# unchanged (A010 punkt 24).
MISSING_DATA_COMMAND = "set datafile missing NaN"


# The y label as it comes (EXTRA_CONFIG) and what it says once the counts
# are divided by the livetime (A019 punkt 5).
COUNTS_LABEL = "Counts"
COUNTS_PER_SECOND_LABEL = "Counts/s"


def livetime_label(label, divliv):
	"""The y (or y2) axis label to show: the standard ``Counts`` becomes
	``Counts/s`` while the counts are divided by the livetime; any other
	text is the user's own and stays as it is."""
	if divliv and label == COUNTS_LABEL:
		return COUNTS_PER_SECOND_LABEL
	return label


def get_gnuplot_command(selection):
	"""Map a key-placement selection (one of 17 options) to its ``set key ...``
	gnuplot command. Pure: no tk reads, no globals. Extracted verbatim from the
	former nested closure in ``try_plotgo``."""
	match selection:
		case "top left in":
			return "set key inside top left"
		case "top right in":
			return "set key inside top right"
		case "top center in":
			return "set key inside top center"
		case "top center in horiz":
			return "set key inside top center horizontal"
		case "bottom left in":
			return "set key inside bottom left"
		case "bottom right in":
			return "set key inside bottom right"
		case "left in":
			return "set key inside left"
		case "right in":
			return "set key inside right"
		case "center in":
			return "set key inside center"
		case "top left out":
			return "set key outside top left"
		case "top center out":
			return "set key outside top center"
		case "top center out horiz":
			return "set key outside top center horizontal"
		case "bottom left out":
			return "set key outside bottom left"
		case "bottom right out":
			return "set key outside bottom right"
		case "bottom center out":
			return "set key outside bottom center"
		case "outside left":
			return "set key outside left"
		case "outside right":
			return "set key outside right"
		case _:
			return "# Invalid selection"


# How a plot style shows a channel decides how a ROI is cut out (A019 G2).
# Every spectrum is drawn in pieces, each piece reading only its own rows of
# the data file (``every ::a::b``, A019): the curve itself on the
# channels outside the ROIs, each ROI as an overlay in the ROI colour on
# top. A step style draws channel k from point k to point k+1, so a piece of
# the channels a..b reads the rows a..b+1 (row b+1 only closes channel b;
# the last channel, which has no next row, gets a closing piece of its own).
# A connecting style (lines, filled curve) shows a channel as the point at
# its centre: the overlay is the curve piece a..b, the curve is drawn in
# pieces (:func:`base_runs`) that end at a and start again at b, so the line
# goes on without a gap and no ROI piece is drawn twice. Every other style
# (impulses, points, boxes ...) draws each point on its own.
#
# Channel convention (A019 G3): channel k covers [E(k-1/2), E(k+1/2)] in the
# energy plot exactly as [k-1/2, k+1/2] in the channel plot. The step styles
# ("fillsteps" = Filled steps, "steps" = Steps) are fed the left borders
# E(k-1/2) — one filled area per piece, no seams between the channels;
# the last channel closes with a box (fillsteps) or a vector (steps).
# "boxes" (only a "Surprise" style) gets every channel's centre and width.
STEP_STYLES = frozenset(("steps", "fillsteps"))
CONNECT_STYLES = frozenset(("lines", "linespoints", "filledcurves"))


def style_kind(plottingstyle):
	"""``"steps"``, ``"bins"``, ``"connect"`` or ``"points"`` for a gnuplot
	style token (the first word of it)."""
	token = (plottingstyle or "").split()[0] if plottingstyle else ""
	if token in STEP_STYLES:
		return "steps"
	if token == "boxes":
		return "bins"
	if token in CONNECT_STYLES:
		return "connect"
	return "points"


def roi_bounds(roi):
	"""``(lo, hi)`` of a merged ROI string ``"lo hi"`` (inclusive channels)."""
	lo, hi = roi.split()[:2]
	return int(lo), int(hi)


def channel_runs(rois, count_len):
	"""The channel ranges ``(first, last)`` (inclusive) outside every ROI —
	the pieces a spectrum's own curve is drawn in (every ROI is cut out,
	however many, A019 G1)."""
	inside = set()
	for lo, hi in rois:
		inside.update(range(lo, hi + 1))
	runs, start = [], None
	for k in range(count_len):
		if k in inside:
			if start is not None:
				runs.append((start, k - 1))
				start = None
		elif start is None:
			start = k
	if start is not None:
		runs.append((start, count_len - 1))
	return runs


def base_runs(rois, count_len):
	"""Connecting styles: the pieces ``(first, last)`` (inclusive points) of
	the base curve — every segment k -> k+1 except those inside one ROI
	(both ends in the same ROI, they belong to its overlay). Single points
	(the inside of a ROI) are no piece. Empty when one ROI covers the whole
	spectrum: the caller then keeps the legend entry with an empty piece
	(A021 Punkt 6; before, the whole curve was drawn under the ROI and
	mixed its fill with the ROI's)."""
	inside = set()
	for lo, hi in rois:
		inside.update(range(lo, hi))            # segment k -> k+1, k = lo..hi-1
	runs, start = [], 0
	for k in range(max(count_len - 1, 0)):
		if k in inside:
			if k > start:
				runs.append((start, k))
			start = k + 1
	if count_len - 1 > start:
		runs.append((start, count_len - 1))
	return runs


def build_plotlines(channelja, files, data_filename, efficy, plottingstyle,
                    displayroi, roi_color, roilist, logx=False):
	"""Build the per-file plot fragments and the multi-plot cut indices.

	Pure string builder extracted from the former nested ``make_plotlines``
	closure. Returns ``(plotlines, gpc_indices)``. No tk reads, no globals.

	Per spectrum: first its own curve (the first piece carries the legend
	title), then one overlay per ROI in the ROI colour on top of it (A019).
	The curve leaves out the ROI channels — every ROI, however many — so a
	ROI channel is drawn in the ROI colour only, never mixed with the curve
	colour; ROI ``lo hi`` means the channels lo..hi inclusive, as the ROI
	count sums them. Each piece reads only its rows (``every``).

	Parameters
	----------
	channelja : bool
		True -> plot against channels, False -> plot against energy.
	files : list of dict
		One entry per spectrum, in order, each with keys:
		``dashtype`` (str), ``color`` (str per-file line color),
		``label`` (str legend title), ``count_len`` (int, len of counts list),
		``koeff`` (tuple/list ``(koeff0, koeff1, koeff2)`` as strings, the
		energy-calibration coefficients already resolved by the caller).
		Optional ``y_axis``: 2 puts the curve and its ROI overlays on the
		secondary y axis (``axes x1y2``, A005); anything else = primary.
		Optional ``show_roi``: False leaves this spectrum's ROI overlays
		out even with *displayroi* (the row's "ROI" switch, A030) — it is
		drawn as without ROIs; missing = True.
	data_filename : str
		The gnuplot data file name used in the ``"<file>" using ...`` fragments.
	efficy : number
		Efficiency divisor.
	plottingstyle : str
		gnuplot ``with <style>`` token.
	displayroi : bool
		Whether ROI overlays are drawn at all (the global main switch; a
		file's own ``show_roi`` can only switch its overlays off).
	roi_color : str
		Line color for ROI overlay fragments.
	roilist : list of list of str
		Per-file merged ROI interval strings (``"lo hi"``), same order as files.
	logx : bool
		Log x axis: a box whose left border E(k-1/2) is not positive is left
		out — it cannot be drawn there (as before A019 a channel with
		E <= 0). A step's left border is undefined there anyway.
	"""
	plotlines = []
	gpc_indices = []
	kind = style_kind(plottingstyle)
	# "Standard filled" (A019 G4): fill down to the x axis (on a log y axis
	# to the bottom of the plot; with "axes x1y2" the same keyword), not the
	# closed polygon from the first to the last point
	drawn_as = plottingstyle
	if (plottingstyle or "").strip() == "filledcurves":
		drawn_as = "filledcurves x1"
	for i, f in enumerate(files):
		dashtype = f["dashtype"]
		color = f["color"]
		label = f["label"]
		koeff0, koeff1, koeff2 = f["koeff"]
		last = f["count_len"] - 1
		# Secondary y axis (A005): the curve AND its ROI overlays go on y2.
		axes = ' axes x1y2' if f.get("y_axis") == 2 else ''
		# Optional per-spectrum display x-offset: shifts the whole curve along x
		# for readability. ``X(expr)`` returns the x-column expression unchanged
		# when there is no offset and adds the offset otherwise.
		xoff = str(f.get("x_offset", "") or "")
		def X(expr, _xoff=xoff):
			try:
				if not _xoff or float(_xoff) == 0.0:
					return expr
			except (TypeError, ValueError):
				return expr
			return '((' + expr + ')+(' + _xoff + '))'
		if channelja:
			def x_of(c):
				return c
		else:
			def x_of(c, k0=koeff0, k1=koeff1, k2=koeff2):
				return k0 + '+' + k1 + '*' + c + '+' + k2 + '*' + c + '**2'

		def left(c):
			"""Left border E(c-1/2) of channel c (an expression)."""
			return x_of('(' + c + '-0.5)')

		def centre(c):
			"""Centre of [E(c-1/2), E(c+1/2)] - a box (A019 G3)."""
			if channelja:
				x = c
			else:
				x = koeff0 + '+' + koeff1 + '*' + c + '+' + koeff2 + '*(' + c + '**2+0.25)'
			if logx:
				x = '((' + left(c) + ') > 0 ? (' + x + ') : 1/0)'
			return x

		def width(c):
			return '1' if channelja else koeff1 + '+2*' + koeff2 + '*' + c

		y = '$' + str(i+1) + '/' + str(efficy)

		# line width (A027, plot_style): only when set — else unchanged
		lw = (' linewidth ' + str(f["linewidth"])) if f.get("linewidth") else ''

		def look(line_color, title, style=drawn_as, _lw=lw):
			return (axes + ' with ' + style + ' linecolor rgb "' + line_color
			        + '"' + _lw + ' dashtype ' + dashtype + ' title "' + title + '"')

		def rows(a, b):
			"""``"<file>" [every ::a::b] using `` and the channel expression
			of a row: only the rows a..b are read (A019)."""
			if a == 0 and b >= last:
				return '"' + data_filename + '" using ', '$0'
			return ('"' + data_filename + '" every ::%d::%d using ' % (a, b),
			        '($0+%d)' % a if a else '$0')

		def piece(a, b, line_color, title):
			"""The plot elements drawing the channels a..b of this spectrum."""
			out = []
			if kind == "steps":
				head, c = rows(a, min(b + 1, last))
				if b > a or b < last:            # at least one step to draw
					out.append(head + '(' + X(left(c)) + '):(' + y + ')'
					           + look(line_color, title))
					title = ""
				if b >= last:
					# the last channel has no next row to step to: its own
					# box (filled) or the top line (steps)
					n = str(last)
					if drawn_as.startswith("fillsteps"):
						out.append('"' + data_filename + '" every ::' + n + '::' + n
						           + ' using (' + X(centre(n)) + '):(' + y + '):('
						           + width(n) + ')' + look(line_color, title, "boxes"))
					else:
						out.append('"' + data_filename + '" every ::' + n + '::' + n
						           + ' using (' + X(left(n)) + '):(' + y + '):('
						           + x_of('(' + n + '+0.5)') + '-(' + left(n)
						           + ')):(0)' + look(line_color, title,
						                             "vectors nohead"))
			elif kind == "bins":
				head, c = rows(a, b)
				out.append(head + '(' + X(centre(c)) + '):(' + y + '):('
				           + width(c) + ')' + look(line_color, title))
			else:
				head, c = rows(a, b)
				x = x_of('column(0)') if c == '$0' and (a, b) == (0, last) else x_of(c)
				out.append(head + '(' + X(x) + '):(' + y + ')' + look(line_color, title))
			return out

		rois = []
		if displayroi and f.get("show_roi", True) is not False:
			rois = [(lo, min(hi, last)) for lo, hi in map(roi_bounds, roilist[i])
			        if lo <= last]
		if kind == "connect" and rois:
			runs = base_runs(rois, f["count_len"])
		else:
			runs = channel_runs(rois, f["count_len"])
		title = gp_text(label)
		for a, b in runs:
			plotlines += piece(a, b, color, title)
			title = ""
		if not runs:
			# the ROIs cover the whole spectrum: an empty piece (no row is
			# defined) keeps the spectrum's legend entry (A021 Punkt 6)
			plotlines.append('"' + data_filename + '" every ::0::0 using '
			                 '(1/0):(1/0)' + look(color, title))
		for lo, hi in rois:
			if kind == "connect" and lo == hi:
				# a line through one point draws nothing: a 1-channel ROI
				# is a vertical line in the ROI colour (A021 Punkt 7)
				head, c = rows(lo, hi)
				plotlines.append(head + '(' + X(x_of(c)) + '):(' + y + ')'
				                 + look(roi_color, "", "impulses"))
				continue
			plotlines += piece(lo, hi, roi_color, "")
		gpc_indices.append(len(plotlines))
	return plotlines, gpc_indices


def build_setup_commands(*, plotway, outputradio, outputname, transparency,
                         title, key_placement, borderwidth, bordercolor,
                         xtics, ytics, logx, xrange1, xrange2, yrange1, yrange2,
                         gridcheck, logcheck, showx1, showy1, showx2, showy2,
                         xlabel, ylabel, x2label, y2label,
                         x1color, y1color, x2color, y2color,
                         customcommands, ensure_unique_filename,
                         y2axis=False, y2range1="", y2range2="", logy2=False,
                         y2tics=True, x2axis=False, y2grid=False,
                         y1axis=True, style_commands=(), png_size=None,
                         pdf_size=None, y2conv=False):
	"""Assemble the terminal/style/title/key/border/tics/logscale/ranges/labels/
	x2/y2/custom setup command list, exactly as the former inline block in
	``try_plotgo`` did.

	Secondary y axis (A005): ONLY when *y2axis* (some plotted spectrum is on
	y2) the y2 block follows the y1 log scale — ``set ytics nomirror`` (if
	y1 tics are on), ``set y2tics``/``unset y2tics``, ``set y2range [..]``
	(a blank bound is ``*`` = autoscale) and ``set logscale y2``/``unset
	logscale y2``; with *y2grid* (grid on and EVERY plotted spectrum on y2,
	A012) also ``set grid y2tics`` — the empty y1 axis has no tics, so the
	grid would have no horizontal lines (matplotlib draws them at the y2
	ticks). Without it not one character changes (goldens).

	Empty y1 axis (A015): *y1axis* False means every plotted spectrum is on
	y2. Unless its range has two fixed bounds (then gnuplot shows the scale
	without a warning), the empty y1 axis gets no tics and no log scale —
	``unset ytics``, ``unset logscale y``, no ``set ytics nomirror``. With
	them gnuplot warned ("y axis range undefined"), and gnuplot 6.0.2 hangs
	on an empty log axis with tics and one fixed bound. The custom commands
	come later and still win. With *y1axis* True not one character changes.

	Second x axis in another unit (A006): ONLY when *x2axis* (the second x
	axis shows a unit) its setup part :func:`x2_axis_commands` follows the
	y2 block; the caller puts :func:`x2_plot_commands` before each ``plot``.
	Without it not one character changes (goldens).

	Second y axis as a conversion of y1 (A059): ONLY with *y2conv* its
	setup part :func:`y2_conversion_axis_commands` follows the y2 block (no
	spectrum is on y2 then); the caller puts
	:func:`y2_conversion_plot_commands` before each ``plot``. Without it not
	one character changes.

	Plot style (A027, :mod:`plotspe.core.plot_style`): *style_commands*
	(fonts, legend) come right before the custom commands, *png_size* /
	*pdf_size* replace the file terminals' size. With their defaults not
	one character changes.

	Pure apart from the injected ``ensure_unique_filename`` callable (used for
	the Single-plot terminal output-file names, matching the original behavior).
	Those names go through ``gp_path`` (backslash -> ``/``), so an absolute
	Windows output name stays a valid gnuplot string; others are unchanged.
	Returns the list of gnuplot command strings (order-preserving)."""
	gp_commands = []

	if 'Single' in plotway:  # falls multiple findet sich weiter unten beim plot-cmd
		if outputradio == "png":
			gp_commands.append("set terminal pngcairo size " + (png_size or "800,600") + " enhanced")
			gp_commands.append('set output "' + gp_path(ensure_unique_filename(outputname + '.png')) + '"')
		elif outputradio == "pdf":
			gp_commands.append("set terminal pdf" + (" size " + pdf_size if pdf_size else ""))
			gp_commands.append('set output "' + gp_path(ensure_unique_filename(outputname + '.pdf')) + '"')
		elif outputradio == "interactive window":
			gp_commands.append("set terminal wxt")

	if transparency != "":
		try:
			gp_commands.append('set style fill transparent solid ' + str(1-round(float(transparency)-math.floor(float(transparency)), 2)) + ' noborder')  # TRANSPARENCYYYYY
		except:
			print("FEHLERTRANSPARENZEINGABE")
	# title is always emitted (an empty string renders as no title); the former
	# `unset title` branch was unreachable due to a tautological condition.
	try:
		gp_commands.append('set title "' + gp_text(title) + '"')
	except Exception:
		print("errorTITLEentry")
	gp_commands.append(get_gnuplot_command(key_placement))

	if borderwidth == "":
		gp_commands.append('unset border')  # (A011: without a debug print)
	else:
		gp_commands.append('set border')
		# a number as a number (A019 punkt 6); anything else stays quoted as
		# before, so gnuplot says what is wrong with it
		try:
			float(borderwidth)
			width = borderwidth.strip()
		except (TypeError, ValueError):
			width = '"' + borderwidth + '"'
		gp_commands.append('set border linewidth ' + width + ' linecolor rgb "' + bordercolor + '"')

	if xtics:
		gp_commands.append("set xtics")
	else:
		gp_commands.append("unset xtics")
	if not y1axis and not _fixed_range(yrange1, yrange2):
		# the empty y1 axis (A015): no tics, no log scale
		ytics = False
		logcheck = False
	if ytics:
		gp_commands.append("set ytics")
	else:
		gp_commands.append("unset ytics")
	if logx:
		gp_commands.append("set logscale x")
	else:
		gp_commands.append("unset logscale x")
	gp_commands.append("set xrange [" + xrange1 + ":" + xrange2 + ']')
	gp_commands.append("set yrange [" + yrange1 + ":" + yrange2 + ']')

	if gridcheck == True:
		gp_commands.append("set grid")
	else:
		gp_commands.append("unset grid")

	if logcheck == True:
		gp_commands.append("set logscale y")
	else:
		gp_commands.append("unset logscale y")

	if y2axis:
		gp_commands += y2_axis_commands(ytics, y2tics, y2range1, y2range2, logy2,
		                                grid=y2grid)

	if y2conv:
		gp_commands += y2_conversion_axis_commands(ytics, logcheck == True)

	if x2axis:
		gp_commands += x2_axis_commands(xtics, logx)

	if showx1 == False:
		gp_commands.append("unset xlabel")
	else:
		gp_commands.append('set xlabel "' + gp_text(xlabel) + '" textcolor rgb "' + x1color + '"')

	if showy1 == False:
		gp_commands.append("unset ylabel")
	else:
		gp_commands.append('set ylabel "' + gp_text(ylabel) + '" textcolor rgb "' + y1color + '"')

	if showy2 == False:
		gp_commands.append("unset y2label")
	else:
		gp_commands.append('set y2label "' + gp_text(y2label) + '" textcolor rgb "' + y2color + '"')

	if showx2 == False:
		gp_commands.append("unset x2label")
	else:
		gp_commands.append('set x2label "' + gp_text(x2label) + '" textcolor rgb "' + x2color + '"')

	gp_commands += list(style_commands)
	gp_commands.append(customcommands)

	if 'Multiple' in plotway:
		if outputradio == "png":
			gp_commands.append("set terminal pngcairo size " + (png_size or "800,600") + " enhanced")
		elif outputradio == "pdf":
			gp_commands.append("set terminal pdf" + (" size " + pdf_size if pdf_size else ""))

	return gp_commands


def _range_bound(value):
	"""A y2 range bound as gnuplot gets it: blank -> ``*`` (autoscale).
	Spelled out (not ``[:]``), so a persistent interactive gnuplot returns
	to autoscale instead of keeping the previous range."""
	text = "" if value is None else str(value).strip()
	return text or "*"


def y2_axis_commands(ytics, y2tics, y2range1, y2range2, logy2, grid=False):
	"""The secondary-y-axis block of :func:`build_setup_commands` (A005).

	``set ytics nomirror`` keeps the y1 tics off the right border, which now
	belongs to y2 — only while y1 tics are on (it would switch them on).
	*grid* (A012): horizontal grid lines at the y2 tics (``set grid
	y2tics``) — when the grid is on and no plotted spectrum is on y1."""
	cmds = []
	if ytics:
		cmds.append("set ytics nomirror")
	if y2tics:
		cmds.append("set y2tics")
	else:
		cmds.append("unset y2tics")
	cmds.append("set y2range [" + _range_bound(y2range1) + ":"
	            + _range_bound(y2range2) + "]")
	if logy2 == True:
		cmds.append("set logscale y2")
	else:
		cmds.append("unset logscale y2")
	if grid:
		cmds.append("set grid y2tics")
	return cmds


# Undoes "set grid y2tics" in a persistent interactive gnuplot (A012) — also
# sent on its own when the next plot still uses y2 but no longer gets the grid
# there (a spectrum came back to y1, or the grid was switched off).
Y2_GRID_RESET = "set grid noy2tics"

# Sent to a persistent interactive gnuplot before the next plot when the
# previous one used y2 and this one does not, so no y2 setting lingers there
# (``plotting.InteractiveSession``). A fresh gnuplot never needs it.
Y2_RESET_COMMANDS = ("set ytics mirror", "unset y2tics", "unset logscale y2",
                     "set y2range [*:*]", Y2_GRID_RESET)


# A bound gnuplot autoscales: ``*`` alone or in the extended forms
# ``lo<*``, ``*<hi``, ``lo<*<hi`` — a ``*`` between operands (``2*10``,
# ``2**10``) is a product.
_AUTOSCALE_BOUND = re.compile(r"(?:^|<)\s*\*\s*(?:<|$)")


def _fixed_bound(value):
	"""True when gnuplot takes a range bound as fixed: not blank and not
	autoscaled — a number or any other expression (``2**10``, ``pi``;
	A015: before, only numbers counted)."""
	text = "" if value is None else str(value).strip()
	return bool(text) and _AUTOSCALE_BOUND.search(text) is None


def _fixed_range(lo, hi):
	"""True when both bounds of a range field are fixed: gnuplot then
	shows that axis — a scale without data — even in a plot that draws
	nothing on it, and warns about nothing."""
	return _fixed_bound(lo) and _fixed_bound(hi)


def subplot_y_axis_commands(on_y2, ytics, y2tics, logy, logy2,
                            yrange=("", ""), y2range=("", "")):
	"""Multiple plots with a second y axis (A013): right before the ``plot``
	of one spectrum, the two y axes as THAT plot needs them.

	The axis the spectrum is drawn on (y2 with *on_y2*) is set up as in
	:func:`build_setup_commands` (``set ytics nomirror`` / ``set y2tics``,
	its log scale); the other one stays empty, so its tics and its log scale
	are switched off — gnuplot warned about such an axis ("y2 axis range
	undefined"; gnuplot 6 also "Too many axis ticks"), and gnuplot 6.0.2
	hangs on an empty log axis with one fixed bound. An empty axis with both
	bounds fixed (*yrange*, *y2range*) is left as it is: gnuplot shows its
	scale (as before A013) without a warning. Nothing is sent for a switch
	that is off anyway (*ytics*, *y2tics*, *logy*, *logy2* false). Every
	plot gets the whole state, so the order of the plots does not matter.
	Only commands gnuplot 5.4 knows."""
	y1_on = not on_y2 or _fixed_range(*yrange)
	y2_on = on_y2 or _fixed_range(*y2range)
	cmds = []
	if ytics:
		cmds.append("set ytics nomirror" if y1_on else "unset ytics")
	if logy:
		cmds.append("set logscale y" if y1_on else "unset logscale y")
	if y2tics:
		cmds.append("set y2tics" if y2_on else "unset y2tics")
	if logy2:
		cmds.append("set logscale y2" if y2_on else "unset logscale y2")
	return cmds


# Custom commands that set up a y axis themselves: its tics (``unset ytics``
# would reset their font, rotation, offset, colour), its range or its log
# scale — gnuplot's abbreviations (``set yt``, ``set y2r``, ``set log``) and
# old spellings (``set noytics``, ``set nologscale y2``) included:
# - y tics and ranges: ``ytics``, ``y2tics``, ``ydtics``/``ymtics`` (time
#   tics), ``yrange``, ``y2range`` and every abbreviation (a word that
#   starts with ``yt``, ``y2t``, ``yr``, ...); ``set tics`` is every axis;
# - the log scale, unless it names only other axes (``set logscale x``);
# - ``set nonlinear y`` / ``y2`` (the axis mapping);
# - ``set link y2`` and ``load``/``call`` (a script: unknown content), also
#   ``eval``/``evaluate`` with anything but one quoted string — a quoted
#   string is checked as the command it holds (A017); ``eval`` only as a
#   whole word and not behind a comment sign (A018).
# ``mytics``, ``xtics``, ``x2tics`` do not count (``unset ytics`` leaves
# the minor tics alone), nor the functions ``log(x)``/``log10(x)`` (A017).
# Text in quotes (a label "Yttrium-88") and comments are blanked out first.
# Anything else that looks like it is enough (better one subplot too many as
# before A013 than a custom setting lost).
# ``eval`` and its abbreviations up to ``evaluate`` — a whole word only:
# ``evalue = 3`` is a variable (A018).
_EVAL_WORD = r"eval(?:u(?:a(?:t(?:e)?)?)?)?"

_CUSTOM_Y_AXIS = re.compile(
	r"\b(?:no)?y2?(?:[dm]?t|r)"
	r"|\b(?:no)?tic"
	r"|\b(?:no)?log\w*\b(?![ \t]+(?:x2?|z|cb|r)+\b)(?![ \t]*\()"
	r"|\b(?:no)?nonl\w*[ \t]+y"
	r"|\b(?:no)?link[ \t]+y"
	r"|\b(?:load|call|" + _EVAL_WORD + r")\b", re.IGNORECASE)

# A quoted string of gnuplot: "…" with backslash escapes, '…' with ''.
_QUOTED_RE = r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\n]|\'\')*\''
_QUOTED = re.compile(_QUOTED_RE)
# a quoted string (kept) or a comment: ``#`` outside quotes to the line end
_QUOTED_OR_COMMENT = re.compile("(" + _QUOTED_RE + ")|#[^\n]*")

# ``eval "set ytics 5"``: the command is the string — its content is put in
# its place (on a line of its own) before the quotes are blanked (A017).
_EVAL_STRING = re.compile(
	r"\b" + _EVAL_WORD + r"[ \t]+(" + _QUOTED_RE + r")[ \t]*(?=;|#|$)",
	re.IGNORECASE | re.MULTILINE)


def _unquote(text):
	"""The value of one gnuplot string literal (``"…"`` or ``'…'``)."""
	if text.startswith("'"):
		return text[1:-1].replace("''", "'")
	return re.sub(r"\\(.)", r"\1", text[1:-1])


def _custom_code(customcommands):
	"""The custom commands without what gnuplot does not run as a command:
	quoted text becomes ``""``, a ``#`` outside quotes ends the line; the
	string of an ``eval "…"`` counts as the command it holds."""
	code = str(customcommands or "")
	# comments go first: ``# eval "set ytics 5"`` runs nothing (A018);
	# the "#" inside a string is no comment
	code = _QUOTED_OR_COMMENT.sub(
		lambda m: m.group(1) if m.group(1) is not None else "", code)
	code = _EVAL_STRING.sub(lambda m: "\n" + _unquote(m.group(1)) + "\n",
	                        code)
	code = _QUOTED.sub('""', code)
	return "\n".join(line.split("#", 1)[0] for line in code.splitlines())


def has_custom_commands(customcommands):
	"""True when the custom commands hold more than comments and blanks."""
	return bool(_custom_code(customcommands).strip())


def custom_sets_y_axes(customcommands):
	"""True when the custom commands may touch the y axes themselves — then
	:func:`subplot_y_axis_commands` is not used and Multiple plots stay as
	they were before A013 (the custom commands come after the setup)."""
	return _CUSTOM_Y_AXIS.search(_custom_code(customcommands)) is not None


# Custom commands that change how gnuplot autoscales: ``set autoscale``
# (any abbreviation: ``set auto``, ``set autosc y``) and ``set offsets``.
_CUSTOM_AUTOSCALE = re.compile(r"\b(?:no)?auto\w*|\boffsets?\b", re.IGNORECASE)


def custom_sets_autoscale(customcommands):
	"""True when the custom commands may change gnuplot's autoscale
	(``set autoscale``, ``set offsets``; quoted text and comments do not
	count) — with :func:`custom_sets_y_axes` the test whether the y range
	the program computes is the one gnuplot draws (A059)."""
	return _CUSTOM_AUTOSCALE.search(_custom_code(customcommands)) is not None


def timeout_message(seconds, customcommands):
	"""What to tell the user when gnuplot did not finish within *seconds*
	(A015): the custom commands are named only when there are some (not
	just comments) — a ``pause`` there waits for ever; always the axis
	settings, where gnuplot 6 can loop (an empty log axis with tics and
	only one fixed bound — the custom commands may set one up)."""
	head = "gnuplot did not finish within %s s" % seconds
	axes = ("the axis ranges and log scales (gnuplot can hang on a log "
	        "axis with only one fixed bound)")
	if has_custom_commands(customcommands):
		return (head + " — check the custom commands in Plot settings "
		        "(a 'pause' waits for input that never comes) and " + axes)
	return head + " — check " + axes


def x2_axis_commands(xtics, logx):
	"""The setup part of the second x axis in another unit (A006).

	The x2 axis is an exact copy of x1 that carries the tick marks of the
	unit (:func:`x2_plot_commands`, before each ``plot``). ``set link x2``
	would keep the copy by itself, but in gnuplot 5.4 it switches off the
	autoscale extension of x1 to the next tick (the primary axis would
	change) and it is refused together with ``set logscale x``; so x2 gets
	the same scale (``set logscale x2`` on a log x1 axis) and, per plot, the
	x1 range gnuplot will show. ``set xtics nomirror`` (only while x1 tics
	are on — it would switch them on) frees the top border for the x2
	ticks."""
	cmds = []
	if xtics:
		cmds.append("set xtics nomirror")
	if logx:
		cmds.append("set logscale x2")
	return cmds


def x2_plot_commands(x2tics, x2range, tics):
	"""The per-plot part of the second x axis (A006), right before its
	``plot`` command: ``set x2range`` = the x1 range of this plot (computed
	like gnuplot by ``plotspe.core.units.axis_range``) and the tick marks
	*tics* = ``[(x1_position, label), …]`` (``units.x2_tics``). With
	*x2tics* off, no range or no tick, the top border stays empty."""
	if not (x2tics and x2range and tics):
		return ["unset x2tics"]
	return ["set x2range [%.12g:%.12g]" % tuple(x2range),
	        "set x2tics nomirror ("
	        + ", ".join('"%s" %.12g' % (label, pos) for pos, label in tics)
	        + ")"]


def y2_conversion_axis_commands(ytics, logy):
	"""The setup part of the second y axis as a conversion of y1 (A059).

	As the second x axis in another unit (:func:`x2_axis_commands`), the
	y2 axis is an exact copy of y1 carrying the tick marks of the
	conversion (:func:`y2_conversion_plot_commands`, before each ``plot``):
	the same scale (``set logscale y2`` on a log y axis) and, per plot, the
	same range — no ``set link y2`` (gnuplot 5.4 refuses it together with a
	log scale and drops the autoscale extension of y1). ``set ytics
	nomirror`` (only while the y1 tics are on) frees the right border."""
	cmds = []
	if ytics:
		cmds.append("set ytics nomirror")
	if logy:
		cmds.append("set logscale y2")
	return cmds


def y2_conversion_plot_commands(y2tics, yrange, tics, fields=("", "")):
	"""The per-plot part of the second y axis as a conversion (A059), right
	before its ``plot``: the y1 range of this plot — computed like gnuplot
	(``driver.y2_conversion``) and set as a fixed range, so gnuplot draws
	exactly the range the ticks were computed for —, the same range on y2
	and the tick marks *tics* = ``[(y1_position, label), …]``
	(``axis_transform.y2_tics``).

	Every plot sets its own y1 range, ticks or not: with Multiple plots a
	fixed range would otherwise stay for the next plot and cut its data
	off. Without a computed range (no data in the x range) it is the range
	*fields* ``(yrange1, yrange2)``, a blank bound as ``*`` (autoscale). With
	*y2tics* off, no range or no tick (the conversion is not usable on this
	range) the right border stays empty."""
	if yrange:
		lo, hi = (v + 0.0 for v in yrange)      # no "-0"
		cmds = ["set yrange [%.15g:%.15g]" % (lo, hi)]
	else:
		lo_f, hi_f = fields
		cmds = ["set yrange [%s:%s]" % ("*" if _blank(lo_f) else str(lo_f).strip(),
		                                "*" if _blank(hi_f) else str(hi_f).strip())]
	if not (y2tics and yrange and tics):
		return cmds + ["unset y2tics"]
	return cmds + [
		"set y2range [%.15g:%.15g]" % (lo, hi),
		"set y2tics nomirror ("
		+ ", ".join('"%s" %.15g' % (label, pos + 0.0) for pos, label in tics)
		+ ")"]


# Sent to a persistent interactive gnuplot before the next plot when the
# previous one had the second y axis as a conversion (A059): its ticks,
# range, log scale, "ytics nomirror" and the fixed y1 range must not
# linger (the setup writes a blank y bound as "[:]" = keep the old one).
Y2_CONVERSION_RESET_COMMANDS = ("set ytics mirror", "unset y2tics",
                                "unset logscale y2", "set y2range [*:*]",
                                "set yrange [*:*]")


# Sent to a persistent interactive gnuplot before the next plot when the
# previous one had a second x axis in another unit (A006), so nothing of it
# lingers ("set xtics nomirror", the x2 log scale, range and ticks).
# The persistent interactive gnuplot (A017): the setup writes a blank range
# bound as ``set xrange [:]`` (goldens), which in a gnuplot that lives on
# means "keep the previous bound" — an emptied field must give autoscale
# there too, as in a fresh gnuplot. ``range_reset_commands`` says which of
# these to send first; the y2/x2 ranges have their own resets.
RANGE_RESET_COMMANDS = {"x": "set xrange [*:*]", "y": "set yrange [*:*]"}


def _blank(value):
	return value is None or not str(value).strip()


def range_reset_commands(previous, current):
	"""Reset commands for a gnuplot that plotted with the range fields
	*previous* before and now gets *current* (each ``{"x": (lo, hi), "y":
	(lo, hi)}``; *previous* None = a fresh gnuplot): an axis is reset to
	autoscale when a bound was set before and a bound is blank now — only
	then would gnuplot keep a stale bound. Otherwise nothing (the command
	stream stays as it was)."""
	if not previous:
		return []
	cmds = []
	for axis in ("x", "y"):
		was = previous.get(axis, ("", ""))
		now = current.get(axis, ("", ""))
		if (not all(_blank(v) for v in was)
				and any(_blank(v) for v in now)):
			cmds.append(RANGE_RESET_COMMANDS[axis])
	return cmds


X2_RESET_COMMANDS = ("set xtics mirror", "unset x2tics", "unset logscale x2",
                     "set x2range [*:*]")


def generate_plots_with_counts(plotlines, gpc_indices):
	# Startpunkt setzen
	current_index = 0
	results = []
	
	# Erste Anzahl aus gpc_indices hinzufügen
	for i, count in enumerate(gpc_indices):
		# Anzahl der Elemente ermitteln
		num_elements = count - current_index if i > 0 else count
		# Elemente extrahieren und an den Plot-String anhängen
		plot_string = "plot " + ", ".join(plotlines[current_index:current_index + num_elements])
		results.append(plot_string)
		# Index aktualisieren
		current_index += num_elements
	
	# Den Rest von plotlines hinzufügen
	if current_index < len(plotlines):
		plot_string = "plot " + ", ".join(plotlines[current_index:])
		results.append(plot_string)
	
	return results 
def process_nested_list(nested_list, prefixes):
	"""
	Flatten a nested list, remove line breaks from all elements,
	prepend each element with a unique prefix from a given list, and return a single concatenated string.

	Parameters:
		nested_list (list): A list that may contain other lists or strings with line breaks.
		prefixes (list): A list of prefixes, each corresponding to an element in the flattened list.

	Returns:
		str: A single string with all processed elements concatenated.
	"""
	flat_list = []

	# Flatten the list
	for item in nested_list:
		if isinstance(item, list):
			flat_list.extend(item)  # Add elements of sublist
		else:
			flat_list.append(item)  # Add single element

	# Ensure prefixes list matches the number of elements in the flat list
	if len(prefixes) != len(flat_list):
		raise ValueError("The number of prefixes must match the number of elements in the nested list.")

	# Remove line breaks and prepend each element with its corresponding prefix
	processed_list = [prefix + str(element).strip() for prefix, element in zip(prefixes, flat_list)]

	# Combine all elements into a single string
	return "".join(processed_list)
