"""Excel export, decay extension (A008): ROIs with a stored nuclide
assignment get Nuclide, T1/2 [s], p_gamma, line energy, eps at the line
energy and the count rates / activities at the start and at the target time
as FORMULAS; Parameters gets MeasStart (input) and TargetTime. The formulas
are evaluated with ``tests/xlsx_eval.py`` and compared with
``core.decay`` (through ``driver.decay_evaluate``). Without an assignment
the workbook is cell for cell the A007 one.

Synthetic spectrum (as in test_decay_gui): 1024 channels, E = ch keV,
peaks at 661.7 keV (ROI 650-674) and 122.06 keV (ROI 112-132),
$DATE_MEA 11/20/2024 10:13:01, live 3500 s, real 3600 s. Library numbers: the
synthetic test database (``tests/nucdb_synthetic.py``, invented values)."""
import math
import os
import sys
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

openpyxl = pytest.importorskip("openpyxl")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xlsx_eval import Evaluator  # noqa: E402
from test_decay_gui import _write  # noqa: E402

import plotSPE as P  # noqa: E402
from plotspe.core import decay, nuclides, xlsx_export  # noqa: E402
from plotspe.core.efficiency import EffCurve  # noqa: E402
from plotspe.gui_modern import driver  # noqa: E402
from plotspe.gui_modern.state import GuiState, SpectrumRow  # noqa: E402

DEFAULTS = P.EXTRA_CONFIG[0]
WHEN = datetime(2026, 11, 17, 12, 0, 0)
CS = {"nuclide": "Cs-137", "energy_kev": 662.0}
CUSTOM = {"custom": True, "name": "X-1", "half_life": 5.0, "unit": "h",
          "half_life_sigma": None, "p_gamma_pct": 50.0, "p_gamma_sigma_pct": None,
          "energy_kev": None, "efficiency": 0.03}
STAMP = {"stamp": "2024-11-20T11:30:00", "is_end": True,
         "target": "2024-11-22T08:00:00"}
DECAY_COLS = {"nuclide": "W", "t_half": "X", "p": "Y", "line": "Z", "eps": "AA",
              "lam": "AB", "factor": "AC", "rate_start": "AD", "rate_target": "AE",
              "act_start": "AF", "act_target": "AG"}


@pytest.fixture
def spec(tmp_path):
    return _write(str(tmp_path / "tc.spe"))


def _state(path, eff="0.05", mode="scalar"):
    return GuiState(rows=[SpectrumRow(file_path=path, efficiency=eff, eff_mode=mode)],
                    settings=dict(DEFAULTS, outputname="out"))


def _book(state):
    (spec,) = driver.xlsx_spectra(state)
    return spec, xlsx_export.build_workbook(spec, version="test", when=WHEN)


def _saved(state, tmp_path):
    """Written and read back like the real export (dates come back as datetime)."""
    (path,) = driver.make_xlsx(state)
    return Evaluator(openpyxl.load_workbook(path))


def _row_of(ev, lo):
    ws = ev.wb["ROIs"]
    return next(r for r in range(2, ws.max_row + 1) if ws["C%d" % r].value == lo)


def _decay_row(ev, lo):
    r = _row_of(ev, lo)
    return {k: ev.value("ROIs", "%s%d" % (c, r)) for k, c in DECAY_COLS.items()}


def _cells(wb):
    """Every cell of a workbook: value, number format, fill, plus the names."""
    out = {}
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None or c.fill.fgColor.rgb not in (None, "00000000"):
                    out[(ws.title, c.coordinate)] = (c.value, c.number_format,
                                                     c.fill.fgColor.rgb)
    out["names"] = sorted((n, d.attr_text) for n, d in wb.defined_names.items())
    return out


def _roi(state, path, lo):
    return next(r for r in driver.roi_analysis(state) if r["lo"] == lo)


TOL = dict(rel=1e-9)
TOL_T = dict(rel=1e-8)      # Excel date serials: ~1e-5 s resolution in the time difference


# =========================================================================== #
def test_formulas_give_the_values_of_core_decay(spec, tmp_path):
    state = _state(spec)
    state.set_assignment(spec, "650-674", CS)
    state.set_assignment(spec, "112-132", CUSTOM)
    state.set_measurement_time(spec, STAMP)
    ev = _saved(state, tmp_path)
    # Parameters: MeasStart = typed end - real time, TargetTime stored
    assert ev.name("MeasStart") == datetime(2024, 11, 20, 10, 30, 0)
    assert ev.name("TargetTime") == datetime(2024, 11, 22, 8, 0, 0)
    target = datetime(2024, 11, 22, 8, 0, 0)
    # Cs-137, scalar efficiency 0.05 at the line energy
    roi = _roi(state, spec, 650)
    cs = nuclides.line_data(nuclides.find_line("Cs-137", 662.0))
    want = driver.decay_evaluate(state, spec, roi["net"], None, cs, target)
    got = _decay_row(ev, 650)
    assert got["nuclide"] == "Cs-137"
    assert got["t_half"] == pytest.approx(30.0 * 365.2422 * 86400, rel=1e-15)
    assert got["p"] == pytest.approx(0.801) and got["line"] == 662.0
    assert got["eps"] == 0.05
    res = want["result"]
    assert got["lam"] == pytest.approx(res.lam, **TOL)
    assert got["factor"] == pytest.approx(res.factor, rel=1e-12)
    assert got["rate_start"] == pytest.approx(res.rate_start.value, **TOL)
    assert got["rate_target"] == pytest.approx(res.rate_target.value, **TOL_T)
    assert got["act_start"] == pytest.approx(res.activity_start.value, **TOL)
    assert got["act_target"] == pytest.approx(res.activity_target.value, **TOL_T)
    # custom X-1 (5 h): no line energy -> the centroid's; the entered eps 0.03
    roi = _roi(state, spec, 112)
    x1 = nuclides.assignment_line(CUSTOM)
    want = driver.decay_evaluate(state, spec, roi["net"], None, x1, target,
                                 efficiency=0.03).get("result")
    got = _decay_row(ev, 112)
    assert got["line"] == pytest.approx(roi["centroid_kev"], **TOL)
    assert got["eps"] == 0.03 and got["p"] == 0.5
    for key, value in (("rate_start", want.rate_start), ("act_start", want.activity_start)):
        assert got[key] == pytest.approx(value.value, **TOL), key
    for key, value in (("rate_target", want.rate_target), ("act_target", want.activity_target)):
        assert got[key] == pytest.approx(value.value, **TOL_T), key
    # the decay is real: 5 h half-life, ~45.5 h between start and target
    assert got["rate_target"] < got["rate_start"] / 500


def test_by_hand_rate_at_start(spec, tmp_path):
    """Independent of driver/core: R0 = Net/3500 * x/(1-e^-x), x = ln2*3600/T."""
    state = _state(spec)
    state.set_assignment(spec, "112-132", CUSTOM)
    ev = _saved(state, tmp_path)
    net = ev.value("ROIs", "G%d" % _row_of(ev, 112))
    x = math.log(2) * 3600 / (5 * 3600)
    assert _decay_row(ev, 112)["rate_start"] == pytest.approx(
        net / 3500 * x / (1 - math.exp(-x)), rel=1e-12)
    assert ev.name("MeasStart") == datetime(2024, 11, 20, 10, 13, 1)     # $DATE_MEA
    assert ev.name("TargetTime") == ev.name("MeasStart")                # default
    assert _decay_row(ev, 112)["rate_target"] == pytest.approx(
        _decay_row(ev, 112)["rate_start"], rel=1e-12)


def test_curve_efficiency_at_the_line_energy(spec, tmp_path):
    state = _state(spec, eff="1", mode="curve")
    state.set_own_efficiency_curve(spec, EffCurve(
        coeffs=(0.0, -1.0), covariance=(), chi2=0.0, ndf=0,
        e_min_kev=100.0, e_max_kev=700.0).to_dict())
    state.set_assignment(spec, "650-674", CS)
    ev = _saved(state, tmp_path)
    got = _decay_row(ev, 650)
    assert got["eps"] == pytest.approx(1 / 662.0, **TOL)              # at the LINE
    assert got["eps"] == pytest.approx(driver.efficiency_at(state, spec, 662.0)[0], **TOL)
    assert got["act_start"] == pytest.approx(got["rate_start"] / (got["eps"] * 0.801), **TOL)


def test_unknown_efficiency_leaves_the_activity_empty(spec, tmp_path):
    state = _state(spec, eff="1")
    state.set_assignment(spec, "650-674", CS)
    ev = _saved(state, tmp_path)
    got = _decay_row(ev, 650)
    assert got["eps"] == 1.0 and got["rate_start"] > 0
    assert got["act_start"] == "" and got["act_target"] == ""
    assert driver.efficiency_at(state, spec, 662.0)[0] is None        # same verdict


def test_changing_inputs_recalculates(spec, tmp_path):
    state = _state(spec)
    state.set_assignment(spec, "650-674", CS)
    ev = _saved(state, tmp_path)
    r = _row_of(ev, 650)
    net = ev.value("ROIs", "G%d" % r)

    def setcell(ref, value):
        sheet, addr = (ev.names[ref].split("!") if ref in ev.names
                       else ("ROIs", ref))
        ev.wb[sheet][addr.replace("$", "")].value = value
        return Evaluator(ev.wb)

    ev = setcell("TargetTime", datetime(2054, 11, 20, 10, 13, 1))
    res = decay.decay_correct(net, None, 3500, 3600, 30.0 * 365.2422 * 86400,
                              target_offset_s=(datetime(2054, 11, 20, 10, 13, 1)
                                               - datetime(2024, 11, 20, 10, 13, 1)).total_seconds(),
                              efficiency=0.05, p_gamma=0.801)
    got = _decay_row(ev, 650)
    assert got["rate_target"] == pytest.approx(res.rate_target.value, **TOL_T)
    assert got["act_target"] == pytest.approx(res.activity_target.value, **TOL_T)
    ev = setcell("X%d" % r, 3600.0)                                       # T1/2 = 1 h
    res = decay.decay_correct(net, None, 3500, 3600, 3600.0, efficiency=0.05,
                              p_gamma=0.801)
    got = _decay_row(ev, 650)
    assert got["factor"] == pytest.approx(res.factor, rel=1e-12)
    assert got["rate_start"] == pytest.approx(res.rate_start.value, **TOL)
    assert got["rate_target"] == 0.0         # 30 years at 1 h: e^-182000 underflows to 0
    ev = setcell("MeasStart", "")
    assert _decay_row(ev, 650)["rate_target"] == ""                       # no start: empty


def test_without_an_assignment_the_workbook_is_the_a007_one(spec):
    plain = _state(spec)
    _s, reference = _book(plain)
    with_times = _state(spec)
    with_times.set_measurement_time(spec, STAMP)                  # a timestamp alone
    with_times.set_assignment(spec, "600-700#2", CS)             # a fit-only area
    s, book = _book(with_times)
    assert s.decay == {}
    assert _cells(book) == _cells(reference)
    assert "TargetTime" not in book.defined_names
    assert book["ROIs"].max_column == 22                          # A..V


def test_rows_without_assignment_stay_empty_and_no_error_values(spec, tmp_path):
    state = _state(spec)
    state.set_assignment(spec, "650-674", CS)
    state.set_user_rois(spec, [(900, 910)])
    ev = _saved(state, tmp_path)
    ws = ev.wb["ROIs"]
    r = _row_of(ev, 112)
    assert all(ws["%s%d" % (c, r)].value is None for c in DECAY_COLS.values())
    assert ws["W1"].value == "Nuclide" and ws["AG1"].value == "Activity at target [Bq]"
    for sheet, addr, _f in ev.all_formula_cells():
        ev.value(sheet, addr)
    assert ev.functions_used <= {"IF", "AND", "ISNUMBER", "EXP", "LN", "MAX",
                                 "MIN", "INT", "SQRT", "SUMIFS", "COUNT"}
    sheet, addr = ev.names["TargetTime"].split("!")
    assert ev.wb[sheet][addr.replace("$", "")].fill.fgColor.rgb.endswith("FFF2CC")
    sheet, addr = ev.names["MeasStart"].split("!")
    assert ev.wb[sheet][addr.replace("$", "")].fill.fgColor.rgb.endswith("FFF2CC")
    info = "\n".join(str(c.value) for c in ev.wb["Info"]["A"] if c.value)
    assert "Decay correction" in info


def test_no_timestamp_at_all_leaves_the_target_empty(tmp_path):
    path = _write(str(tmp_path / "nodate.spe"), date="")
    state = _state(path)
    state.set_assignment(path, "650-674", CS)
    ev = _saved(state, tmp_path)
    assert ev.name("MeasStart") in ("", None) and ev.name("TargetTime") in ("", None)
    got = _decay_row(ev, 650)
    assert got["rate_start"] > 0 and got["rate_target"] == "" and got["act_target"] == ""


def test_short_lived_far_before_gives_empty_not_an_error(spec, tmp_path):
    state = _state(spec)
    state.set_assignment(spec, "650-674", dict(CUSTOM, half_life=1.0, unit="s"))
    state.set_measurement_time(spec, {"stamp": None, "is_end": False,
                                      "target": "2024-11-19T10:13:01"})   # a day before
    ev = _saved(state, tmp_path)
    assert _decay_row(ev, 650)["rate_target"] == ""
    with pytest.raises(decay.DecayError):              # core says the same: too large
        decay.rate_at(100.0, None, 3500, 3600, 1.0, dt=-86400.0)


def test_chn_export_takes_the_assignment_to_the_spe(tmp_path):
    import shutil
    folder = tmp_path / "Daten ä"
    folder.mkdir()
    chn = str(folder / "mini.chn")
    shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "fixtures", "mini.chn"), chn)
    state = _state(chn)
    state.set_user_rois(chn, [(2, 4)])        # a .chn has no $ROI block
    state.set_assignment(chn, "2-4", CS)
    with driver.exports_on_spe(state):
        (path,) = driver.make_xlsx(state)
    ev = Evaluator(openpyxl.load_workbook(path))
    assert _decay_row(ev, 2)["nuclide"] == "Cs-137"
    assert ev.name("MeasStart") == datetime(2024, 1, 1)


@pytest.mark.parametrize("t_half", [1e12, 30.0 * 365.2422 * 86400, 3600.0, 1.0])
def test_decay_factor_is_exact_for_long_and_short_half_lives(spec, tmp_path, t_half):
    """Excel has no EXPM1: below x = 1e-4 the series keeps the factor exact
    (1 - EXP(-x) alone would lose ~1e-16/x of it)."""
    state = _state(spec)
    state.set_assignment(spec, "650-674", CS)
    ev = _saved(state, tmp_path)
    r = _row_of(ev, 650)
    ev.wb["ROIs"]["X%d" % r].value = t_half
    ev = Evaluator(ev.wb)
    lam = math.log(2) / t_half
    assert _decay_row(ev, 650)["factor"] == pytest.approx(
        decay.measurement_factor(lam, 3600.0), rel=1e-14)


def test_tc99m_two_years_later_dialog_and_workbook_agree(spec, tmp_path):
    """Target two years after the measurement — the workbook
    and core.decay give the same start activity and both 0 at the target."""
    state = _state(spec)
    state.set_assignment(spec, "112-132", {"nuclide": "Tc-99m", "energy_kev": 140.5})
    state.set_measurement_time(spec, {"stamp": None, "is_end": False,
                                      "target": "2026-11-20T10:13:01"})
    ev = _saved(state, tmp_path)
    roi = _roi(state, spec, 112)
    tc = nuclides.line_data(nuclides.find_line("Tc-99m", 140.5))
    res = driver.decay_evaluate(state, spec, roi["net"], None, tc,
                                datetime(2026, 11, 20, 10, 13, 1))["result"]
    got = _decay_row(ev, 112)
    assert res.activity_start is not None and res.activity_end is not None
    assert got["act_start"] == pytest.approx(res.activity_start.value, **TOL)
    assert got["act_target"] == 0.0 == res.activity_target.value
    assert got["rate_target"] == 0.0 == res.rate_target.value


@pytest.mark.parametrize("x", [0.99e-4, 1.01e-4])
def test_decay_factor_on_both_sides_of_the_series_threshold(spec, tmp_path, x):
    """Next to x = 1e-4 the x^2/12 term is ~8e-10 of the factor
    — the series branch must carry it (exact to 1e-14 against core), the
    direct branch is good to ~1e-16/x."""
    state = _state(spec)
    state.set_assignment(spec, "650-674", CS)
    ev = _saved(state, tmp_path)
    r = _row_of(ev, 650)
    ev.wb["ROIs"]["X%d" % r].value = math.log(2) * 3600.0 / x
    ev = Evaluator(ev.wb)
    want = 1 + x / 2 + x * x / 12 - x ** 4 / 720           # series by hand
    got = _decay_row(ev, 650)["factor"]
    assert got == pytest.approx(want, rel=1e-14 if x < 1e-4 else 1e-11)
    assert got == pytest.approx(decay.measurement_factor(x / 3600.0, 3600.0),
                                rel=1e-14 if x < 1e-4 else 1e-11)


def test_p_gamma_cell_has_no_floating_point_remainder(spec, tmp_path):
    """80.1 % / 100 = 0.8009999999999999 in binary; the cell
    holds 0.801 (the synthetic Cs-137 line)."""
    state = _state(spec)
    state.set_assignment(spec, "650-674", CS)
    ev = _saved(state, tmp_path)
    value = ev.wb["ROIs"]["Y%d" % _row_of(ev, 650)].value
    assert value == 0.801 and repr(value) == "0.801"


def test_an_entered_efficiency_of_one_is_known_in_dialog_and_workbook(spec, tmp_path):
    """eps = 1.0 typed in the dialog is a value, not the
    neutral "unknown" — the workbook gives the same activity as the dialog."""
    state = _state(spec, eff="1")
    state.set_assignment(spec, "650-674", dict(CS, efficiency=1.0))
    ev = _saved(state, tmp_path)
    got = _decay_row(ev, 650)
    roi = _roi(state, spec, 650)
    cs = nuclides.line_data(nuclides.find_line("Cs-137", 662.0))
    res = driver.decay_evaluate(state, spec, roi["net"], None, cs,
                                efficiency=1.0)["result"]
    assert got["eps"] == 1.0
    assert got["act_start"] == pytest.approx(res.activity_start.value, **TOL)
    assert got["act_start"] == pytest.approx(got["rate_start"] / 0.801, **TOL)


# =========================================================================== #
# workbook and core agree everywhere (or both give no value)
# =========================================================================== #
def _core_or_none(net, live, real, t_half, dt, eps, p):
    """core.decay without sigmas: (R_start, R_target, A_start, A_target),
    None where it gives no value."""
    try:
        res = decay.decay_correct(net, None, live, real, t_half, None, dt,
                                  eps, None, p, None)
    except decay.DecayError:
        return (None,) * 4
    return tuple(None if q is None else q.value for q in (
        res.rate_start, res.rate_target, res.activity_start, res.activity_target))


def test_tc99m_200_days_before_workbook_equals_core(spec, tmp_path):
    """Tc-99m, target 200 days before the start — the workbook's numbers
    are core.decay's (core used to raise here)."""
    state = _state(spec)
    state.set_assignment(spec, "112-132", {"nuclide": "Tc-99m", "energy_kev": 140.5})
    target = datetime(2024, 11, 20, 10, 13, 1) - timedelta(days=200)
    state.set_measurement_time(spec, {"stamp": None, "is_end": False,
                                      "target": target.isoformat()})
    ev = _saved(state, tmp_path)
    roi = _roi(state, spec, 112)
    tc = nuclides.line_data(nuclides.find_line("Tc-99m", 140.5))
    res = driver.decay_evaluate(state, spec, roi["net"], roi["net_sigma"], tc,
                                target)["result"]
    got = _decay_row(ev, 112)
    assert math.isfinite(res.rate_target.sigma)
    assert got["rate_target"] == pytest.approx(res.rate_target.value, rel=1e-7)
    assert got["act_target"] == pytest.approx(res.activity_target.value, rel=1e-7)


def test_workbook_and_core_agree_on_a_grid_of_extremes(spec, tmp_path):
    """Systematic: half-life 1e-250 s .. 1e300 s, target ~950 years before
    .. after, net area huge/tiny/negative/0, live/real tiny/huge, eps*p
    tiny/underflowing — every decay cell evaluates (no #NUM!/#DIV/0!), and
    it shows a number exactly where core.decay gives one, the same number
    (|values| < 1e-300 count as 0, core's "decayed away"). Target values
    are compared in ln space with the date resolution of Excel (~1e-6 s
    times lambda)."""
    state = _state(spec)
    state.set_assignment(spec, "650-674", CS)
    base = _saved(state, tmp_path)
    r = _row_of(base, 650)
    start = datetime(2024, 11, 20, 10, 13, 1)
    ws_p = base.wb["Parameters"]

    def put(name, value):
        sheet, addr = base.names[name].split("!")
        base.wb[sheet][addr.replace("$", "")].value = value

    checked = 0
    for t_half in (1e-250, 1e-9, 1.0, 600.0, 6.0 * 3600, 30.0 * 365.2422 * 86400, 1e300):
        for dt in (-3e10, -1e7, -200 * 86400.0, -600.0, 0.0, 3600.0, 1e7, 3e10):
            for net in (1e5, -50.0, 0.0, 1e300, 1e-300):
                for live, real in ((3500.0, 3600.0), (1e-300, 1e-300), (1e200, 1e200)):
                    for eps, p in ((0.05, 0.89), (1e-300, 1e-8), (1e-200, 1e-200)):
                        put("LiveTime", live)
                        put("RealTime", real)
                        put("MeasStart", start)
                        put("TargetTime", start + timedelta(seconds=dt))
                        ws = base.wb["ROIs"]
                        ws["X%d" % r].value = t_half
                        ws["Y%d" % r].value = p
                        ws["AA%d" % r].value = eps
                        ws["G%d" % r].value = net
                        ev = Evaluator(base.wb)
                        got = _decay_row(ev, 650)       # raises on any error value
                        want = _core_or_none(net, live, real, t_half, dt, eps, p)
                        lam = math.log(2) / t_half
                        for key, w, target in (("rate_start", want[0], False),
                                               ("rate_target", want[1], True),
                                               ("act_start", want[2], False),
                                               ("act_target", want[3], True)):
                            g = got[key]
                            where = (t_half, dt, net, live, eps, key, g, w)
                            if w is None:
                                assert g == "", where
                                continue
                            assert g != "", where
                            if abs(w) < 1e-300 or abs(g) < 1e-300:
                                assert abs(w) < 1e-290 and abs(g) < 1e-290, where
                                continue
                            tol = 1e-9 + (lam * 2e-6 if target else 0.0)
                            assert (g > 0) == (w > 0), where
                            assert abs(math.log(abs(g)) - math.log(abs(w))) <= tol, where
                        checked += 1
    assert checked == 7 * 8 * 5 * 3 * 3
    del ws_p


def test_a_custom_half_life_beyond_doubles_gives_a_note_not_a_broken_file(spec, tmp_path):
    """1e308 a = 3e315 s is no double: no decay columns for that ROI, a note
    on the Info sheet, the workbook still evaluates."""
    state = _state(spec)
    state.set_assignment(spec, "650-674", dict(CUSTOM, half_life=1e308, unit="a"))
    state.set_assignment(spec, "112-132", CS)
    ev = _saved(state, tmp_path)
    assert ev.wb["ROIs"]["W%d" % _row_of(ev, 650)].value is None
    assert _decay_row(ev, 112)["nuclide"] == "Cs-137"
    info = "\n".join(str(c.value) for c in ev.wb["Info"]["A"] if c.value)
    assert "ROI 650-674 (X-1): no decay columns" in info
    for sheet, addr, _f in ev.all_formula_cells():
        ev.value(sheet, addr)
    with pytest.raises(decay.DecayError, match="too large"):
        decay.half_life_seconds(1e308, "a")


def test_workbook_names_the_source_of_the_nuclide_data(spec):
    """A025 (INTEGRATION 1.4): a workbook with library lines says where
    their numbers come from — NucDB, its version, the line's source; a
    custom line adds nothing, a workbook without decay columns neither."""
    state = _state(spec)
    state.set_assignment(spec, "650-674", CS)
    state.set_assignment(spec, "112-132", CUSTOM)
    s, book = _book(state)
    info = nuclides.database_info()
    assert s.nuclide_sources[0].startswith(nuclides.ATTRIBUTION)
    assert info["data_version"] in s.nuclide_sources[0]
    assert s.nuclide_sources[1:] == [nuclides.line_source_text(
        nuclides.find_line("Cs-137", 662.0))]
    texts = [c.value for c in book[xlsx_export.INFO]["A"] if c.value]
    assert "- " + s.nuclide_sources[1] in texts
    assert any(nuclides.ATTRIBUTION in t for t in texts)
    only_custom = _state(spec)
    only_custom.set_assignment(spec, "112-132", CUSTOM)
    assert _book(only_custom)[0].nuclide_sources == []
