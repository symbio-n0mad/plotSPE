# plotSPE - processing and plotting of Maestro/GammaVision .spe gamma spectra
# Copyright (C) 2024 Sebastian
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Contains code derived from Ben Schneider's pyGnuplot (the gp class, (c) 2018, MIT)
# - thank you! It lives on in plotspe/core/gnuplot_backend.py; its licence text is
# in the file NOTICE.

import copy
import json
import sys
import os
import subprocess

# Re-export moved core functions so existing callers (tests, the modern GUI and
# the headless automation dispatch) still resolve these names at module scope.
from plotspe.core.roi import prepend_roi_list, trim_roi_list, merge_intervals, parse_and_merge_intervals, find_roi_index, find_roi, sum_values_by_ranges
from plotspe.core.spe import parse_file, parse_meta, parse_text_file
from plotspe.core.spectrum_math import divide_nested_lists_by_efficy, divide_list_by_efficy, divide_list_by_livetime, add_to_list_elements, combine_spectra, subtract_spectra_core
from plotspe.core.gnuplot_script import generate_plots_with_counts, process_nested_list, get_gnuplot_command, build_plotlines, build_setup_commands
from plotspe.core.fsutil import ensure_unique_filename, write_to_file, get_file_metadata_string
from plotspe.core.export import csv_to_xlsx, csv_export_files, build_roi_report, write_roi_report, export_hdtv_files
from plotspe.core.gnuplot_backend import gp
from plotspe.core.validation import is_valid_range_bound, is_valid_offset, is_valid_efficiency, is_valid_probability, is_valid_border_width, is_loadable_spe_name
from plotspe.core import config_location, configfile, filetypes
from plotspe.i18n import shown, tr

# Import-time default only: the length of DEFAULT_CONFIG's blank template and
# the initial value before main() replaces it with the user's file_count. NOT an
# upper limit — main() grows config1 to whatever file_count asks for.
file_choose_lines = 100

gp_script_list = ["""reset
set angle radians

a = 4.5     
k = 15      
set title "Logarithmic spiral"
n = 20      

N = n * k

x(t) = (t>0 ? a*cos(t)/sqrt(t) : 1/0)
y(t) = (t>0 ? a*sin(t)/sqrt(t) : 1/0)



set terminal wxt size 900, 480 font 'Times New Roman, 20'
set nokey

set parametric
set size ratio -1
set samples 1e4
set tics font ', 16'
set xlabel '{/:Italic x}'
set ylabel '{/:Italic y}'
set xrange [-4:12]
set yrange [-4:4]
set xtics 2
set ytics 2
set grid

do for [i=0:N] {
 
    h = pi/n * i                  
    set trange [0:h]
    plot x(t), y(t) lw 1 lc 6, x(h), y(h) with points pt 7 ps 1 lc 6
    pause 0.05                    
}
""","""reset
set angle radians

#=================== Parameter ====================
a = 4.5     # Coefficient of lituus
k = 15      # 0 ≦ θ ≦ k*pi [rad]
n = 20      # Resolution
N = n * k

#=================== Function ====================
# Curve
x(t) = (t>0 ? a*cos(t)/sqrt(t) : 1/0)
y(t) = (t>0 ? a*sin(t)/sqrt(t) : 1/0)


#=================== Plot Setup ====================
set terminal wxt size 900, 480 font 'Times New Roman, 20'
set nokey

set parametric
set size ratio -1
set samples 1e4
set tics font ', 16'
set xlabel '{/:Italic x}'
set ylabel '{/:Italic y}'
set xrange [-4:12]
set yrange [-4:4]
set xtics 2
set ytics 2
set grid

#=================== Animation Loop ====================
do for [i=0:N] {
    h = pi/n * i                  # [rad]
    set trange [0:h]
    plot x(t), y(t) lw 1 lc 6, x(h), y(h) with points pt 7 ps 1 lc 6
    pause 0.05                    # Verzögerung zwischen Frames (50 ms)
}
""","""reset
set term wxt size 800,600 enhanced font 'Verdana,10'
set xrange [-10:10]
set yrange [-2:2]
set grid
set xlabel "X"
set ylabel "Amplitude"

do for [t=0:100] {
    plot sin(x - t/10.0) with lines lw 2 lc rgb "blue" title "Welle", \
         cos(x - t/10.0) with lines lw 2 lc rgb "red" title "Phase verschoben"
    pause 0.05
}
""","""reset
set term wxt size 1024,768 enhanced font 'Verdana,10'

# Einstellungen für die Ansicht
set zeroaxis
set isosamples 100
set hidden3d

# Frame-Parameter
angle_x = 45
frame_index = 0

# Interaktive Anzeige
do for [frame_index=0:359] {
    set view angle_x, frame_index % 360
    splot [-2*pi:2*pi][-2*pi:2*pi] sin((x + frame_index / 100.0)**2 + (y)**2) / ((x + frame_index / 100.0)**2 + (y)**2) with lines
    pause 0.1
}
""","""reset
set term wxt size 800,600 enhanced font 'Verdana,10'
set xrange [-10:10]
set yrange [-10:10]
set zrange [-1:1]
set hidden3d
set isosamples 50
set ticslevel 0
set xlabel "X"
set ylabel "Y"
set zlabel "Amplitude"

do for [angle=0:360:5] {
    set view 60, angle
    splot sin(sqrt(x**2 + y**2) - angle/30.0) / sqrt(x**2 + y**2) with lines lc rgb "dark-green" title "Rotierende Welle"
    pause 0.1
}
""","""# Setting ----------------------------------------
reset
set nokey
set term wxt size 854,480 enhanced font 'Times New Roman,18'

set xr[-40:40]
set yr[-40:40]
set xl 'x' font 'Times New Roman:Italic, 20'
set yl 'y' font 'Times New Roman:Italic, 20'
set tics font 'Times New Roman,18'

set size ratio -1
set grid

# Parameter ----------------------------------------
m1  = 1.0              # mass of bob
m2  = 1.5
l1  = 23.0             # length of link
l2  = 16.0
g  = 9.81              # gravitational acceleration
dt   = 0.01            # step
M  = m2 / (m1+m2)      # coefficient
l  = l2 / l1
omega2 = g / l1
dx  = dt/6
limit = 4000           # loop limit
R  = 1                 # radius of bob
r  = 0.1               # radius of trajectory

# Runge-Kutta 4th ----------------------------------------
f1(a, b, c, d) = c     # theta1'
f2(a, b, c, d) = d     # theta2'
f3(a, b, c, d) = (omega2*l*(-sin(a)+M*cos(a-b)*sin(b))-M*l*(c**2*cos(a-b)+l*d**2)*sin(a-b)) / (l-M*l*(cos(a-b))**2)
f4(a, b, c, d) = (omega2*cos(a-b)*sin(a)-omega2*sin(b)+(c**2+M*l*d**2*cos(a-b))*sin(a-b)) / (l-M*l*(cos(a-b))**2)


# Plot ----------------------------------------
# Initial Value
x1 = 3.5*pi/6         # theta1
x2 = 4.5*pi/6         # theta2
x3 = 0.0              # theta1'
x4 = 0.0              # theta2'
t  = 0.0              # time

# Initialize interactive display
do for [i = 1:limit] {
    # Calculate using Runge-Kutta 4th
    t = t + dt
    k11 = f1(x1, x2, x3, x4)
    k12 = f2(x1, x2, x3, x4)
    k13 = f3(x1, x2, x3, x4)
    k14 = f4(x1, x2, x3, x4)
    k21 = f1(x1+dt/2*k11, x2+dt/2*k12, x3+dt/2*k13, x4+dt/2*k14 )
    k22 = f2(x1+dt/2*k11, x2+dt/2*k12, x3+dt/2*k13, x4+dt/2*k14 )
    k23 = f3(x1+dt/2*k11, x2+dt/2*k12, x3+dt/2*k13, x4+dt/2*k14 )
    k24 = f4(x1+dt/2*k11, x2+dt/2*k12, x3+dt/2*k13, x4+dt/2*k14 )
    k31 = f1(x1+dt/2*k21, x2+dt/2*k22, x3+dt/2*k23, x4+dt/2*k24 )
    k32 = f2(x1+dt/2*k21, x2+dt/2*k22, x3+dt/2*k23, x4+dt/2*k24 )
    k33 = f3(x1+dt/2*k21, x2+dt/2*k22, x3+dt/2*k23, x4+dt/2*k24 )
    k34 = f4(x1+dt/2*k21, x2+dt/2*k22, x3+dt/2*k23, x4+dt/2*k24 )
    k41 = f1(x1+dt*k31,  x2+dt*k32,  x3+dt*k33,  x4+dt*k34 )
    k42 = f2(x1+dt*k31,  x2+dt*k32,  x3+dt*k33,  x4+dt*k34 )
    k43 = f3(x1+dt*k31,  x2+dt*k32,  x3+dt*k33,  x4+dt*k34 )
    k44 = f4(x1+dt*k31,  x2+dt*k32,  x3+dt*k33,  x4+dt*k34 )

    # Update angle and angular velocity
    x1 = x1 + dx * (k11 + 2*k21 + 2*k31 + k41)
    x2 = x2 + dx * (k12 + 2*k22 + 2*k32 + k42)
    x3 = x3 + dx * (k13 + 2*k23 + 2*k33 + k43)
    x4 = x4 + dx * (k14 + 2*k24 + 2*k34 + k44)

    # Draw links
    set arrow 1 nohead lw 2 from 0, 0 to l1*sin(x1), -l1*cos(x1) lc -1
    set arrow 2 nohead lw 2 from l1*sin(x1), -l1*cos(x1) to l1*sin(x1)+l2*sin(x2), -(l1*cos(x1)+l2*cos(x2)) lc -1

    # Draw bobs
    set object 1 circle at l1*sin(x1), -l1*cos(x1) fc rgb "blue" size R fs solid front
    set object 2 circle at l1*sin(x1)+l2*sin(x2), -(l1*cos(x1)+l2*cos(x2)) fc rgb "red" size R fs solid front

	plot 0
    # Redraw every 10 steps
    if (i % 10 == 0) {
        replot
    }
}
""","""set xyplane at -1.5
set view 70, 125
set grid lw 2
unset key

i=10
iy_min=-10
y_min=-10
y_max=20
while (i<200){
splot [-2:2][y_min:y_max][-1.5:1.5] sample \
                               [a=iy_min:i:0.2] '+' using (cos(a)):(a):(sin(a)) lt 5 lc rgb 'purple' lw 3,\
                               [a=iy_min:i:0.1] '' using (cos(a)):(y_min):(sin(a)) w l lw 2, \
                               [a=iy_min:i:0.1] '' using (-2):(a):(sin(a)) w l lw 2, \
                               [a=iy_min:i:0.1] '' using (cos(a)):(a):(-1.5) w l lw 2, \
                               [c=iy_min:i] '' using (cos(i)):(c):(sin(i)) w l lc rgb 'dark-green',\
                               [e=-2:cos(i)] '' using (e):(i):(sin(i)) w l lc rgb 'dark-blue',\
                               [f=-1.5:sin(i)] '' using (cos(i)):(i):(f) w l lc rgb 'dark-orange'
#                               [e=-2:1] '' using (e):(0):(0) w l lc rgb 'dark-red',\
#                               [f=-10:0] '' using (1):(f):(0) w l lc rgb 'dark-red'
i=i+0.098
y_min=y_min+0.1
y_max=y_max+0.1
pause 0.01
}

pause -1"""]

custom_commands = """#set label 1 sprintf("Ra-Da") at graph .401, graph 0.3 tc rgb "blue"
#set arrow from graph -0.05, graph 0.175 to -10, 3*3 lt 1 lc rgb "blue"
#set object 1 circle at 500,100 size 250"""

# Default LaTeX preamble for the matplotlib PGF export engine. Editable by the
# user in Plot settings; the exact block the author asked to ship with.
MPL_DEFAULT_PREAMBLE = r"""\usepackage{amsmath}
\usepackage{amssymb}
\usepackage{siunitx}
\usepackage{xcolor}
\providecommand{\mathdefault}[1]{#1}"""

# The folder of the program: beside the executable when frozen, otherwise
# beside this file.
app_path = config_location.program_dir(__file__)
# Datei zum Speichern der Konfiguration (A049): PLOTSPE_CONFIG (the test
# suite and the golden harnesses point it elsewhere), beside the program
# (source tree, portable Windows folder, an existing file) or the user's
# settings folder (packaged program, AppImage, Program Files, pip install)
# - the rule is plotspe.core.config_location
CONFIG_LOCATION = config_location.config_location(app_path)
CONFIG_FILE = CONFIG_LOCATION.path

tmp_file = os.path.join(app_path, 'tmp.dat')
tmp_file = tmp_file.replace("\\","/")
# Standardwerte
DEFAULT_CONFIG = [
	{
		"file_path": "",
		"button_color": None,  # Zufällige Farbe wird bei Start gesetzt
		"dropdown_value": "line",
		"small_text": ""
	}
	for _ in range(file_choose_lines)
]

EXTRA_CONFIG = [
	{
		"xlabel": "Energy [keV]",
		"x2label": "Energy [keV]",
		"xrange1": "",  # 
		"xrange2": "",  # 
		"ylabel": "Counts",  # 
		"y2label": "Counts",  # 
		"yrange1": "",  #
		"yrange2": "",  
		"gridcheck": False,
		"logcheck": False,
		"logx": False,
		"ytics": True,
		"xtics": True,
		"showx1": True,
		"showy1": True,
		"showx2": False,
		"showy2": False,
		"plotstyle": "Filled steps",
		"outputradio": "interactive window",
		"plotway" : "Single plot energy",
		"outputname" : "Output",
		"displayroi" : True,
		"roicolor" : None,
		"bordercolor" : "#000000",
		"xcolor" : "#000000",
		"ycolor" : "#000000",
		"x1color" : "#000000",
		"y2color" : "#000000",
		"x2color" : "#000000",
		"y1color" : "#000000",
		"trans_var": "0.5",
		"transparency": "0.5",
		"eff_var": "1",
		"title_var": "",
		"key_placement": "top right in",
		"border_var": "1",
		"borderwidth": "1",
		"file_count": "5",
		"offset_var": "0",
		"xoffset_var": "0",
		"divliv_var": False,
		"automation_var": "No automation",
		"customcommands": custom_commands,
		"comment_var": "This standard text may be replaced by an arbitrary text, is stored in the json config file and may be used as a comment field!",
		# Plotting engine: "gnuplot" (default, the main focus) or "matplotlib"
		# (alternative engine, enables .pgf export for LaTeX). The matplotlib
		# rcParams below are fully user-editable in Plot settings.
		"plot_engine": "gnuplot",
		"mpl_texsystem": "pdflatex",
		"mpl_usetex": True,
		"mpl_font_family": "sans-serif",
		"mpl_rcfonts": False,
		"mpl_preamble": MPL_DEFAULT_PREAMBLE,
		# Look of the matplotlib engine (A028, plotspe/core/mpl_styles.py):
		# "" = not chosen yet (drawn as "gnuplot", as before), "gnuplot" or
		# "modern"; switching the engine to matplotlib in the GUI brings
		# "modern" while nothing is chosen.
		"mpl_style": "",
		# Second y axis (A005): range (blank = autoscale, like yrange1/2),
		# log scale and ticks — used only while some spectrum is on y2.
		"y2range1": "",
		"y2range2": "",
		"logy2": False,
		"y2tics": True,
		# Second x axis (A006): "off" (only the x2 label, as before) or a unit
		# of plotspe.core.units; its ticks and — with x2label_auto — its label
		# come from the unit (x2label is the text when x2label_auto is off).
		"x2_unit": "off",
		"x2tics": True,
		"x2label_auto": True,
		# Second y axis as a conversion of y1 (A059, plotspe/core/axis_transform.py):
		# "spectra" (its own spectra, as before), "linear" (y2 = factor*y + offset)
		# or "formula" (y2 = f(y), e.g. "7*sqrt(y)/sin(y)"); with y2label_auto the
		# label comes from the conversion (y2label is the text when it is off).
		# y2range1/2 and logy2 do not apply then (the axis follows y1).
		"y2_mode": "spectra",
		"y2_factor": "1",
		"y2_offset": "0",
		"y2_formula": "",
		"y2label_auto": True,
		# A060: presets of the conversion (plotspe/core/y2_presets.py), y2_mode
		# "rate" (y / t_live) or "activity" (y / (t_live·eps·I_gamma) of one
		# line, in y2_activity_unit Bq/kBq/MBq) — of the first plotted
		# spectrum. eps: y2_eff_mode "number" (y2_eff) or "curve" (at y2_energy
		# keV); I_gamma: y2_igamma_mode "number" (y2_igamma, y2_igamma_unit
		# "percent" or "fraction") or "library" (y2_nuclide, line y2_line keV).
		"y2_eff_mode": "number",
		"y2_eff": "",
		"y2_energy": "",
		"y2_igamma_mode": "number",
		"y2_igamma": "",
		"y2_igamma_unit": "percent",
		"y2_nuclide": "",
		"y2_line": "",
		"y2_activity_unit": "Bq",
		# A062: what a channel OUTSIDE the validity range of an efficiency
		# curve gets (plotspe/core/efficiency.py:channel_efficiency):
		# "extrapolate" (the curve extrapolated, bounded to plausible values,
		# marked in plots and exports), "raw" (the counts stay, as before)
		# or "hide" (not drawn, empty in the exports).
		"eff_outside": "extrapolate",
		# Plot style (A027, plotspe/core/plot_style.py): blank/default =
		# the plot as before; fonts, curve width, legend, file size.
		"font_family": "",
		"font_size": "",
		"legend_font_size": "",
		"line_width": "",
		"legend_show": True,
		"legend_box": "default",
		"plot_width": "",
		"plot_height": "",
		"plot_size_unit": "cm",
		# Parameters of the automation modes of A031 (text, like the other
		# settings; plotspe.core.auto_outputs reads them): the factor of
		# Spectra > Rebin… ("" = not set: "Auto rebin" writes nothing), the
		# peak search of Analysis > Find peaks (sigma, channels; "" = 3 and 4
		# as always) and the target time of the decay correction
		# (YYYY-MM-DD HH:MM:SS; the decay dialog stores its last one).
		"rebin_factor": "",
		"peak_threshold": "",
		"peak_fwhm": "",
		"decay_target": "",
	}
]

# Konfiguration laden
def load_config():
	"""``(config1, config2)`` from the config file — or, when there is no
	usable one, fresh COPIES of the defaults: a caller may change what it gets
	without altering ``DEFAULT_CONFIG``/``EXTRA_CONFIG`` for the rest of the run.

	A file whose content is unusable is reported and left alone here; it is
	moved aside as ``plotConfig.corrupt-<date>.json`` once the configuration is
	next saved. A file that cannot be read right now (locked) is reported and
	left alone, too (see :mod:`plotspe.core.configfile`)."""
	try:
		return config_parts(configfile.read_object(CONFIG_FILE))
	except configfile.ConfigError as e:
		# one line in the console language (A041; before: a German and an
		# English line)
		print(tr("msg.console.config_unusable") % shown(e))
	except configfile.ConfigUnavailable as e:
		print(tr("msg.console.config_unavailable") % shown(e))
	return copy.deepcopy(DEFAULT_CONFIG), copy.deepcopy(EXTRA_CONFIG)


def config_parts(configs):
	"""``(config1, config2)`` of the config object *configs* (the content of
	the config file; ``None`` = no file), made safe the way a template is:
	values the program cannot use (``"xlabel": 100``, ``"gridcheck": "false"``)
	are corrected, nothing else changes — a sound config comes back equal to
	what is stored. Fresh copies of the defaults when it has no classic part
	yet (no file, or only the modern extras). Raises ``ConfigError`` when the
	classic part is there but unusable (``"config1": [1, 2]``)."""
	if configs is None or ("config1" not in configs and "config2" not in configs):
		return copy.deepcopy(DEFAULT_CONFIG), copy.deepcopy(EXTRA_CONFIG)
	parts = configfile.usable_parts(configs, EXTRA_CONFIG[0])
	if parts is None:
		raise configfile.ConfigError(
			"not a usable plotSPE configuration: %s" % configfile.config_problem(configs))
	return parts



# Konfiguration speichern
def save_config(config1,config2):
	# Start from whatever is already on disk so extra top-level keys the modern
	# GUI stores in the SAME file (user_rois, energy_cal, ui, sessions, ...) are
	# preserved — the classic part only owns config1/config2. An unreadable
	# file is moved aside first, and the write is atomic (old file or new file,
	# never half of one) — see plotspe.core.configfile.
	configs = configfile.load_for_update(CONFIG_FILE)
	configs["config1"] = config1
	configs["config2"] = config2
	configfile.write_json_atomic(CONFIG_FILE, configs, indent=4)


def handle_arguments(unlimited=False):
	# Überprüfen, ob keine Argumente vorhanden sind
	noargs = len(sys.argv) == 1

	# Filtere ungültige Argumente (z. B. eingebundene Datei); Endungen ohne
	# Groß-/Kleinschreibung, siehe plotspe.core.filetypes
	valid_args = filetypes.split_inputs(sys.argv[1:])[0]

	# In automation mode (``unlimited``) every passed spectrum is processed here,
	# so no splitting. Interactively, at most ``file_choose_lines`` spectra fit the
	# input grid and any extras are handed to a fresh instance.
	if not unlimited and len(valid_args) > file_choose_lines:
		new_args = valid_args[file_choose_lines:]
		subprocess.Popen([sys.executable, __file__] + new_args)
		valid_args = valid_args[:file_choose_lines]  # Begrenze die aktuellen Argumente
	sys.argv = [sys.argv[0]] + valid_args
	return noargs




def _say(*args):
	"""``print`` that can never break a write: the console of a windowed exe
	is missing, a pipe's encoding may not take every character."""
	try:
		print(*args)
	except (OSError, UnicodeError, ValueError, AttributeError):
		pass


def save_output_file(unique_output_name, temp_list, countlist, livet, realt):
	"""Write an Add/Subtract/Rebin result as a Maestro ``.spe``.

	The header/footer lines are those of the master spectrum (``temp_list``,
	the ``parse_file`` layout) with ``$MEAS_TIM``/``Live Time`` replaced.
	Encoding (A010 punkt 6): the one the master file was read with
	(``fsutil.output_encoding``) — what ``read_text_lines`` read comes out
	unchanged (a latin-1 header stays latin-1, a UTF-8 one UTF-8); before, the
	locale decided (Windows cp1252: a UTF-8 header with e.g. "Δ" broke the
	write off). Line ends are the platform's, as before.

	A failed write raises ``fsutil.OutputError`` naming the absolute path
	(the folder it should have gone to) and leaves no half-written file —
	before, the error was only printed and the GUI said "Add done".

	Console output: the one line "File successfully saved as: …" (A011
	punkt 8 — before, one debug line per header line and per channel, more
	than 16 000 for a 16k spectrum)."""
	from plotspe.core import fsutil
	from plotspe.core.spe import format_seconds
	parts = []
	write = parts.append
	# Schreiben der Elemente von temp_list[10] in einzelnen Zeilen
	skip_next = False
	if len(temp_list) > 10:
		if isinstance(temp_list[10], list):
			for line in temp_list[10]:
				if skip_next:
					skip_next = False
					continue

				write(line + "\n")

				if line == "$MEAS_TIM:":
					write("%s %s\n" % (format_seconds(livet), format_seconds(realt)))
					skip_next = True
		else:
			write(temp_list[10] + "\n")

	# Schreiben des Inhalts von countlist mit 7 führenden Leerzeichen
	if countlist:
		write('0 ' + str(len(countlist)-1) + '\n')
		for count in countlist:
			write("       " + str(count) + "\n")

	# Schreiben der Elemente von temp_list[11] in einzelnen Zeilen
	if len(temp_list) > 11:
		if isinstance(temp_list[11], list):
			for line in temp_list[11]:
				if skip_next:
					skip_next = False
					continue
				write(line + "\n")

				if line == "Live Time":
					write(format_seconds(livet) + "\n")
					skip_next = True
		else:
			write(temp_list[11] + "\n")

	text = "".join(parts)
	source = temp_list[0] if temp_list and isinstance(temp_list[0], str) else None
	fsutil.write_text_output(unique_output_name, text,
							 encoding=fsutil.output_encoding(text, source))
	_say(tr("msg.console.saved") % unique_output_name)

def check_and_handle_negatives(countlist, automatisch = False, subzero = False):
	"""Clamp negative counts to 0 unless ``subzero`` keeps them.

	The subtract workflows decide via ``subzero`` (the GUI asks the user first
	and passes the answer in; the headless automation passes the mode's fixed
	choice). ``automatisch`` is retained for call-site compatibility and no
	longer changes behaviour — there is no interactive prompt here."""
	if any(value < 0 for value in countlist) and not subzero:
		countlist = [max(value, 0) for value in countlist]
	return countlist


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
# Automation modes that convert files: a folder among the arguments stands
# for its files of that kind (A022; not recursive). Since A024 one mode
# converts both ways (each file by its extension), so a folder gives its
# .spe AND .chn files; a config with the old names "Auto chn-to-spe" /
# "Auto spe-to-chn" runs as this mode (configfile.automation_mode_of).
CONVERSION_MODE_KINDS = {
	configfile.CONVERT_MODE: filetypes.SPECTRUM,
}
NO_AUTOMATION = "No automation"


def folder_kind(mode):
	"""The kind of file a folder among the arguments of the automation
	*mode* stands for — every mode takes folders (A048; before only the
	conversion, the batch evaluation and the modes of A031, and a folder
	for any other mode opened the window instead of running) —, or None
	for "No automation". An old mode name counts as its new one."""
	mode = configfile.automation_mode_of(mode)
	if not mode or mode == NO_AUTOMATION:
		return None
	return CONVERSION_MODE_KINDS.get(mode, filetypes.SPECTRUM)


def automation_inputs(args, mode):
	"""The spectrum arguments of an automation run in *mode*: a folder
	becomes its files of that kind (``filetypes.expand_folders``,
	:func:`folder_kind`). plotSPE's own HDTV exports inside a folder are
	left out, each with a console line (A048).

	A051: every file only once, at its first place (named twice, or named
	and inside a folder given as well — a Subtract never takes a spectrum
	from itself), and a folder gives a ``.chn`` with its ``.spe`` of the
	same measurement only once (the ``.spe``) — except in the conversion,
	which works on files; each with a console line."""
	kind = folder_kind(mode)
	if kind is not None:
		skipped = []
		twins = None if configfile.automation_mode_of(mode) in CONVERSION_MODE_KINDS else []
		args = filetypes.expand_folders(args, kind, skipped=skipped, twins=twins)
		for export, source in skipped:
			_say(tr("msg.console.own_export_skipped")
				 % (export, os.path.basename(source)))
		for chn_path, spe_path in twins or ():
			_say(tr("msg.console.same_measurement_skipped")
				 % (chn_path, os.path.basename(spe_path)))
	duplicates = []
	spectra = filetypes.unique_paths(filetypes.split_inputs(args)[0], duplicates)
	for path in duplicates:
		_say(tr("msg.console.duplicate_skipped") % path)
	return spectra


def should_run_automation():
	"""True when the program was launched WITH spectrum arguments AND an
	automation method other than 'No automation' — the headless batch path (see
	:mod:`plotspe.automation`). Without spectrum arguments, or with 'No
	automation', the modern GUI opens instead.

	The method is the stored one — unless a ``.json`` configuration is among
	the arguments: then ITS ``automation_var`` decides (of several, the last
	one counts). Nothing is written here. A ``.json`` that cannot be used
	means no batch run: the GUI opens and reports it.

	A folder among the arguments counts like a spectrum (every mode takes
	folders, :func:`folder_kind`, A048) — the run starts even when the
	folder holds no file of that kind (the summary says so)."""
	spe_args, config_args, rest = filetypes.split_inputs(sys.argv[1:])
	folders = [a for a in rest if os.path.isdir(a)]
	if not spe_args and not folders:
		return False
	if config_args:
		try:
			applied = configfile.apply_config_file(
				config_args[-1], CONFIG_FILE, EXTRA_CONFIG[0], persist=False)
		except configfile.ConfigError:
			return False
		cfg2 = applied["config2"]
	else:
		_, cfg2 = load_config()
	settings = cfg2[0] if cfg2 else {}
	mode = configfile.automation_mode_of(
		settings.get("automation_var", NO_AUTOMATION))
	if mode == NO_AUTOMATION:
		return False
	return bool(spe_args) or folder_kind(mode) is not None


def main():
	"""Program entry point.

	With spectrum arguments and an automation method (see
	:func:`should_run_automation`), run that batch action headlessly (no GUI
	toolkit) and return. Otherwise launch the modern PySide6 GUI, passing the
	spectrum and configuration arguments through: a ``.json`` is applied,
	then the spectra become rows of the list.

	The classic tkinter GUI was removed in 2026-07: switching between the Qt and
	tkinter toolkits inside one frozen Windows exe broke Tcl initialisation
	(``init.tcl`` not found), and the author chose to keep only the modern GUI.

	Returns the exit code: the automation's (1 when its mode needs gnuplot
	and gnuplot is missing, A049) or the window's. ``--selftest`` runs the
	self-test of the command line instead (A049, also in the packaged
	program).
	"""
	if "--selftest" in sys.argv[1:]:
		from plotspe import cli
		return cli.main(sys.argv[1:])
	if should_run_automation():
		from plotspe.automation import run_automation
		return run_automation()
	# a folder opens with its spectra (A048), like a folder dropped on
	# the window
	inputs = [a for a in sys.argv[1:]
			  if filetypes.kind_of(a) or os.path.isdir(a)]
	from plotspe.gui_modern.app import main as modern_main
	return modern_main(inputs)


if __name__ == "__main__":
	sys.exit(main())
