"""A033 Punkte 6 und 7: texts after the reviews of A027 and A030.

- the message of a stopped interactive gnuplot names "Show plot", not the
  old "Plot!";
- the "save as …?" questions of Add up, Subtract and the ROI report say
  where the name they write comes from (the field sits only in
  "Automation at start…");
- the user guide: "never overwrites" holds for the names plotSPE picks, not
  for "Save plot…"; "Display ROI" does not switch the user ROIs — the
  behaviour the guide now describes is pinned here.
"""
import os
import re

import pytest

from test_a020_exporte import MINI, MINI2, gui  # noqa: F401
from test_plot_roi_a019 import make_state, write_spe

from plotspe.core.gnuplot_backend import _died_message
from plotspe.gui_modern import driver, labels

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _guide():
    with open(os.path.join(REPO, "docs", "user-guide.md"),
              encoding="utf-8") as f:
        return " ".join(f.read().split())


# ------------------------------------------------------------ Punkt 6
@pytest.mark.parametrize("code", [1, None])
def test_p6_stopped_gnuplot_names_show_plot(code):
    text = _died_message(code)
    assert 'the next "Show plot" starts a new one' in text
    assert not [t for t in labels.FORBIDDEN_TERMS if t in text]


def test_p6_the_name_note_points_to_the_file_name_field():
    note = labels.OUTPUT_NAME_NOTE
    assert note == ("The name is the output name: Settings > Automation at "
                    "start… > File name (Save plot… sets it too).")
    assert not [t for t in labels.FORBIDDEN_TERMS if t in note]


def test_p6_the_field_the_note_names_exists(qapp):
    """The note's way leads somewhere: the dialog of "Automation at start…"
    has a field "File name" that holds the output name."""
    from PySide6.QtWidgets import QLabel
    import plotSPE as P
    from plotspe.gui_modern import widgets
    from plotspe.gui_modern.state import GuiState
    dlg = widgets.AutomationDialog(GuiState(
        rows=[], settings=dict(P.EXTRA_CONFIG[0], outputname="abc")))
    texts = [w.text() for w in dlg.findChildren(QLabel)]
    assert "File name" in texts
    assert dlg.outputname.text() == "abc"


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("action, question", [
    ("_act_add", "Add all spectra and save as res.spe?"),
    ("_act_subtract", "Add: subtract all further spectra from the first "
                      "and save as res.spe?"),
    ("_act_roi", "Save to res.txt?")])
def test_p6_save_questions_say_where_the_name_comes_from(gui, action,
                                                         question):
    win = gui(MINI, MINI)                 # equal calibrations: no warning
    getattr(win, action)()
    asked = win.asked[0]
    if action == "_act_subtract":
        question = question.replace("Add: ", "Subtract: ")
    assert asked.endswith(question + "\n\n" + labels.OUTPUT_NAME_NOTE)


def test_p6_guide_limits_never_overwrites():
    guide = _guide()
    assert "plotSPE never overwrites an existing output file" not in guide
    assert ("never overwrites an existing one: an `x` is appended to the "
            "name instead") in guide
    assert ("the dialog asks before it replaces an existing file") in guide


# ------------------------------------------------------------ Punkt 7
def test_p7_guide_says_display_roi_leaves_the_user_rois():
    guide = _guide()
    assert "the ROIs of the files and your user ROIs are drawn" not in guide
    assert ("Your user ROIs are shaded in the gnuplot plot whether Display "
            "ROI is on or off") in guide


@pytest.mark.parametrize("displayroi", [True, False])
def test_p7_user_rois_are_shaded_with_display_roi_on_and_off(tmp_path,
                                                             displayroi):
    """What the guide says: "Display ROI" switches the file ROIs' colour,
    the user ROI rectangles stay."""
    path = write_spe(str(tmp_path / "u.spe"), [10] * 16, [(2, 4)])
    st = make_state([path], displayroi=displayroi,
                    plotway="Single plot channels")
    st.set_user_rois(path, [(8, 9)])
    cmds = driver.build_gp_commands(st, "d.csv")
    rects = [c for c in cmds if re.match(r"set object \d+ rectangle", c)]
    assert len(rects) == 1 and "from first 7.5," in rects[0]
    plot = " ".join(c for c in cmds if c.startswith("plot "))
    assert ('linecolor rgb "#ff0000"' in plot) is displayroi
