"""Built-in efficiency curve "Danieles efficiency" (A044).

* The constants of ``plotspe.core.efficiency_presets`` are the fit: the twelve
  points fitted again with ``fit_efficiency`` give the stored coefficients
  (relative 1e-9); the points themselves follow from the raw values of the
  measurement (net count rate, emission probability, decay-corrected
  activity); the three left-out low-energy points are not used.
* The degree (2) is the one the model comparison of 1..4 picks (AIC, BIC,
  leave-one-out).
* Chosen as the shared curve it corrects plot data, csv, xlsx and the decay
  correction — checked against values computed here by hand from the
  formula, not through the program's evaluation.
* Stored with key AND coefficients; old configurations load unchanged;
  stored coefficients win; an unknown preset writes nothing in the
  automation and is a wrong call on the command line.

Everything runs in ``tmp_path`` and the hermetic config of ``conftest.py``."""
import json
import math
import os
import shutil

import pytest

import plotSPE as P
from plotspe import automation, cli
from plotspe.core import efficiency_presets as EP
from plotspe.core.efficiency import EffPoint, EfficiencyError, fit_efficiency
from plotspe.gui_modern import config_bridge, driver
from plotspe.gui_modern.state import GuiState, SpectrumRow

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
DEFAULTS = P.EXTRA_CONFIG[0]
D = EP.DANIELE


@pytest.fixture(autouse=True)
def _nuclide_setting_back(monkeypatch):
    """A run (automation, command line) sets the nuclide database and library
    of the hermetic config — global state: put it back afterwards."""
    from plotspe.core import nuclides
    monkeypatch.setattr(nuclides, "_db_path", nuclides._db_path)
    monkeypatch.setattr(nuclides, "_library", nuclides._library)

# written out by hand (not read from the module): ln eps = B0 + B1 x + B2 x^2
B0, B1, B2 = -3.1120469591203426, 1.008835668814892, -0.15791218200020943


def eps_by_hand(e_kev):
    x = math.log(e_kev)
    return math.exp(B0 + B1 * x + B2 * x * x)


# =========================================================================== #
# the constants are the fit of the measured points
# =========================================================================== #
def test_the_preset_is_offered_under_its_name():
    assert list(EP.PRESETS) == ["daniele"]
    assert D.name == "Danieles efficiency" and EP.get("Daniele") is D
    assert cli.EFFICIENCY_PRESETS == tuple(EP.PRESETS)
    # the description is in the catalogue, in both languages
    from plotspe import i18n
    for lang in ("en", "de"):
        assert D.description_key in i18n.CATALOGS[lang]
    assert "Ge(Li)" in i18n.text_of(D.description_key, "en")


def test_the_coefficients_are_the_refit_of_the_twelve_points():
    curve = fit_efficiency(D.points, degree=D.degree)
    assert D.degree == 2 and len(D.coeffs) == 3
    for stored, fitted in zip(D.coeffs, curve.coeffs):
        assert stored == pytest.approx(fitted, rel=1e-9, abs=0)
    assert D.chi2 == pytest.approx(curve.chi2, rel=1e-9) and D.ndf == curve.ndf == 9
    assert D.coeffs == (B0, B1, B2)
    # unweighted (no point sigma): no covariance, no band
    assert D.curve().covariance == () and D.curve().sigma(661.657) is None


def test_validity_range_is_the_range_of_the_points():
    curve = D.curve()
    assert (curve.e_min_kev, curve.e_max_kev) == (121.78, 1408.0)
    assert curve.in_range(121.78) and curve.in_range(1408.0)
    assert not curve.in_range(121.7) and not curve.in_range(1408.1)
    assert curve.eval(100.0) is None and curve.eval(1500.0) is None


def test_the_left_out_points_are_not_used():
    energies = [p.energy_kev for p in D.points]
    assert len(energies) == 12 and len(set(energies)) == 12
    assert {p.energy_kev for p in D.excluded} == {59.54, 80.99, 160.61}
    assert not {p.energy_kev for p in D.excluded} & set(energies)
    # with them the curve would be a different one
    wrong = fit_efficiency(D.points + D.excluded, degree=2)
    assert abs(wrong.coeffs[0] - B0) > 1.0


# raw values of the measurement (300 s per source): gross counts and
# background counts of the line, emission probability; activity A0 on the
# reference date, decay constant lambda [1/s], time to the measurement [s]
_CI = 3.7e10
_SOURCES = {
    "Am-241": (11.84e-6 * _CI, 5.076e-11, 1550448000),
    "Ba-133": (10.49e-6 * _CI, 2.0813e-9, 1550448000),
    "Cs-137": (11.66e-6 * _CI, 7.3e-10, 1550448000),
    "Eu-152": (85800.0, 1.6246e-9, 1468800000),
}
_RAW = [  # energy, source, gross, background, I_gamma
    (121.78, "Eu-152", 102132, 64, 0.2853),
    (244.6974, "Eu-152", 15756, 22, 0.0755),
    (276.399, "Ba-133", 30134, 29, 0.0716),
    (302.85, "Ba-133", 69424, 13, 0.1834),
    (356.0129, "Ba-133", 191889, 18, 0.6205),
    (383.8485, "Ba-133", 32267, 8, 0.0894),
    (661.657, "Cs-137", 1255081, 5, 0.851),
    (867.38, "Eu-152", 3220, 2, 0.0423),
    (964.057, "Eu-152", 7982, 3, 0.1551),
    (1085.837, "Eu-152", 7672, 0, 0.1011),
    (1112.076, "Eu-152", 6971, 0, 0.1367),
    (1408.0, "Eu-152", 7346, 2, 0.2087),
    (59.54, "Am-241", 3534115, 65, 0.359),
    (80.99, "Ba-133", 223575, 64, 0.3555),
    (160.61, "Ba-133", 17565, 70, 0.00638),
]


def test_the_points_follow_from_the_raw_values():
    """eps = R / (I * A0 * exp(-lambda t)), R = (gross - background) / 300 s."""
    stored = {p.energy_kev: p for p in D.points + D.excluded}
    for energy, source, gross, background, intensity in _RAW:
        a0, lam, t = _SOURCES[source]
        eps = (gross - background) / 300.0 / (intensity * a0 * math.exp(-lam * t))
        assert stored[energy].efficiency == pytest.approx(eps, rel=1e-12)
        assert stored[energy].label == "%s %g keV" % (source, energy)


def _rss(points, degree):
    return fit_efficiency(points, degree=degree).chi2


def test_degree_two_is_the_choice_of_the_model_comparison():
    pts, n = list(D.points), len(D.points)
    aic, bic, loo = {}, {}, {}
    for d in range(1, 5):
        k = d + 1
        rss = _rss(pts, d)
        aic[d] = n * math.log(rss / n) + 2 * k
        bic[d] = n * math.log(rss / n) + k * math.log(n)
        err = 0.0
        for i, p in enumerate(pts):
            rest = fit_efficiency(pts[:i] + pts[i + 1:], degree=d)
            err += (math.log(p.efficiency)
                    - math.log(rest.eval(p.energy_kev, extrapolate=True))) ** 2
        loo[d] = math.sqrt(err / n)
    assert min(aic, key=aic.get) == min(bic, key=bic.get) \
        == min(loo, key=loo.get) == D.degree


def test_a_number_by_hand():
    # ln 661.657 = 6.49474..., eps = exp(-3.11205 + 1.00884*6.49474 - 0.15791*6.49474^2)
    assert D.curve().eval(661.657) == pytest.approx(0.0399181, abs=5e-8)
    assert D.curve().eval(661.657) == pytest.approx(eps_by_hand(661.657), rel=1e-12)


# =========================================================================== #
# storing a choice
# =========================================================================== #
def test_selection_stores_key_and_coefficients():
    entry = EP.selection("daniele")
    assert entry["name"] == "daniele"
    assert entry["curve"]["coeffs"] == [B0, B1, B2]
    assert entry["curve"]["e_min_kev"] == 121.78
    assert json.loads(json.dumps(entry)) == entry


def test_stored_coefficients_win_over_the_table():
    entry = EP.selection("daniele")
    entry["curve"]["coeffs"] = [math.log(0.5), 0.0, 0.0]
    assert EP.curve_of(entry).eval(500.0) == pytest.approx(0.5)
    # a bare name (hand-written) takes the table
    assert EP.curve_of("daniele").coeffs == D.coeffs
    assert EP.curve_of({"name": "daniele"}).coeffs == D.coeffs


def test_unknown_preset_is_named_with_the_known_ones():
    with pytest.raises(EfficiencyError) as info:
        EP.get("foo")
    assert str(info.value) == "unknown efficiency preset 'foo' (known: daniele)"
    assert EP.curve_of({"name": "foo"}) is None
    assert EP.problem({"name": "foo"}) is not None
    assert EP.problem(None) is None and EP.problem(EP.selection("daniele")) is None
    # an unknown name WITH a stored curve still computes
    entry = dict(EP.selection("daniele"), name="foo")
    assert EP.problem(entry) is None and EP.display_name(entry) == "foo"


# =========================================================================== #
# the preset corrects plot, csv, xlsx, decay
# =========================================================================== #
@pytest.fixture
def spe(tmp_path):
    """mini.spe (counts 1..8, live 100 s) copied into tmp_path."""
    path = str(tmp_path / "mini.spe")
    shutil.copyfile(os.path.join(FIXTURES, "mini.spe"), path)
    return path


def _state(path, mode="curve", eff="1"):
    state = GuiState(rows=[SpectrumRow(file_path=path, efficiency=eff,
                                       eff_mode=mode)],
                     settings=dict(DEFAULTS, outputname="out", displayroi=False,
                                   plotway="Single plot energy"))
    # E = 100 + 200 ch: ch 0 = 100 keV (below), 1..6 = 300..1300, 7 = 1500 (above)
    state.set_energy_cal(path, [100.0, 200.0])
    return state


def _expected(raw=False):
    """counts / eps_by_hand(E) — outside 121.78 … 1408 keV the extrapolated
    curve (the default rule, A062; eps 0.05 … 0.1 is plausible) or, with
    *raw*, the counts as they are."""
    out = []
    for ch in range(8):
        e, counts = 100.0 + 200.0 * ch, ch + 1
        inside = 121.78 <= e <= 1408.0
        out.append(counts / eps_by_hand(e) if inside or not raw else counts)
    return out


def test_choosing_the_preset_corrects_the_plot_data(spe):
    state = _state(spe)
    before = driver.build_data_columns(state, state.enabled_filenames())[0]
    assert before == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]   # no curve: scalar 1
    state.set_efficiency_preset("daniele")
    eff = driver.resolve_efficiency(state, state.rows[0])
    assert (eff.source, eff.preset) == ("preset", "Danieles efficiency")
    cols = driver.build_data_columns(state, state.enabled_filenames())[0]
    assert cols == pytest.approx(_expected(), abs=1e-4)
    # ch 0 (100 keV) and ch 7 (1500 keV) lie outside the range: divided by
    # the extrapolated curve (A062) — with the rule "raw" unchanged
    assert cols[0] == pytest.approx(1 / eps_by_hand(100.0), abs=1e-4)
    assert cols[7] == pytest.approx(8 / eps_by_hand(1500.0), abs=1e-4)
    state.set("eff_outside", "raw")
    cols = driver.build_data_columns(state, state.enabled_filenames())[0]
    assert cols == pytest.approx(_expected(raw=True), abs=1e-4)
    assert cols[0] == 1.0 and cols[7] == 8.0


def test_a_scalar_row_ignores_the_preset(spe):
    state = _state(spe, mode="scalar", eff="2")
    state.set_efficiency_preset("daniele")
    assert driver.build_data_columns(state, state.enabled_filenames())[0][:2] \
        == [0.5, 1.0]


def test_an_own_curve_is_not_overwritten_by_the_preset(spe):
    from plotspe.core.efficiency import EffCurve
    state = _state(spe)
    own = EffCurve(coeffs=(math.log(0.25),), covariance=(), chi2=0.0, ndf=0,
                   e_min_kev=1.0, e_max_kev=5000.0).to_dict()
    state.set_own_efficiency_curve(spe, own)
    state.set_efficiency_preset("daniele")
    assert driver.resolve_efficiency(state, state.rows[0]).source == "own"
    assert state.own_efficiency_curve_dict(spe) == own
    cols = driver.build_data_columns(state, state.enabled_filenames())[0]
    assert cols == pytest.approx([4.0 * c for c in range(1, 9)])


def test_the_fitted_shared_curve_stays_stored_and_returns(spe):
    from plotspe.core.efficiency import EffCurve
    state = _state(spe)
    fitted = EffCurve(coeffs=(math.log(0.5),), covariance=(), chi2=0.0, ndf=0,
                      e_min_kev=1.0, e_max_kev=5000.0).to_dict()
    state.set_efficiency_curve(fitted)
    state.set_efficiency_preset("daniele")
    assert driver.resolve_efficiency(state, state.rows[0]).source == "preset"
    state.set_efficiency_preset(None)
    assert state.efficiency_curve_dict() == fitted
    assert driver.resolve_efficiency(state, state.rows[0]).source == "shared"


def _lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def test_csv_divides_by_the_preset(spe, tmp_path):
    state = _state(spe)
    state.set_efficiency_preset("daniele")
    driver.csv_export(state)
    lines = _lines(str(tmp_path / "mini.csv"))
    values = [float(l.split()[3]) for l in lines[2:]]
    assert values == pytest.approx(_expected(), rel=1e-3)
    assert lines[2 + 3].split()[:3] == ["3", "700.0", "4"]


def test_xlsx_carries_the_preset_coefficients(spe):
    state = _state(spe)
    state.set_efficiency_preset("daniele")
    spec = driver.xlsx_spectra(state)[0]
    assert spec.efficiency.mode == "curve"
    assert tuple(spec.efficiency.coeffs) == (B0, B1, B2)
    assert (spec.efficiency.e_min_kev, spec.efficiency.e_max_kev) == (121.78, 1408.0)
    assert any("Danieles efficiency" in n for n in spec.notes)


def test_the_decay_correction_takes_the_preset_at_the_line_energy(spe):
    state = _state(spe)
    state.set_efficiency_preset("daniele")
    eps, sigma, text = driver.efficiency_at(state, spe, 661.657)
    assert eps == pytest.approx(eps_by_hand(661.657), rel=1e-12)
    assert sigma is None
    assert text == "preset curve Danieles efficiency at 661.66 keV"
    eps, _s, text = driver.efficiency_at(state, spe, 59.54)
    assert eps is None and "does not cover 59.54 keV" in text


def test_an_unusable_preset_is_missing_never_another_curve(spe):
    from plotspe.core.efficiency import EffCurve
    state = _state(spe)
    state.set_efficiency_curve(EffCurve(
        coeffs=(math.log(0.5),), covariance=(), chi2=0.0, ndf=0,
        e_min_kev=1.0, e_max_kev=5000.0).to_dict())
    state.efficiency["preset"] = {"name": "foo"}
    assert driver.resolve_efficiency(state, state.rows[0]).source == "missing"
    assert driver.efficiency_notes(state)


# =========================================================================== #
# configuration: old ones unchanged, round trip with the preset
# =========================================================================== #
def test_an_old_config_loads_unchanged(_isolated_config):
    data = {"config1": [{"file_path": "a.spe", "efficiency": "2",
                         "eff_mode": "scalar"}],
            "config2": [dict(DEFAULTS)],
            "efficiency": {"mode": "curve", "curve": None}}
    with open(_isolated_config, "w", encoding="utf-8") as f:
        json.dump(data, f)
    state = config_bridge.load_state()
    assert state.efficiency_preset() is None
    assert GuiState(rows=[]).efficiency_mode() == "scalar"
    assert [(r.efficiency, r.eff_mode) for r in state.rows] == [("2", "scalar")]
    assert driver.resolve_efficiency(state, state.rows[0]).source == "scalar"


def test_config_round_trip_with_the_preset(spe, _isolated_config):
    state = _state(spe)
    state.set_efficiency_preset("daniele")
    state.set_efficiency_mode("curve")
    config_bridge.save_state(state)
    stored = json.load(open(_isolated_config, encoding="utf-8"))["efficiency"]
    assert stored["preset"]["name"] == "daniele"
    assert stored["preset"]["curve"]["coeffs"] == [B0, B1, B2]
    back = config_bridge.load_state()
    assert back.efficiency_preset() == EP.selection("daniele")
    assert driver.resolve_efficiency(back, back.rows[0]).source == "preset"
    # a session carries it too
    config_bridge.save_session("s", state)
    assert config_bridge.load_session("s").efficiency_preset() \
        == EP.selection("daniele")


# =========================================================================== #
# automation and command line
# =========================================================================== #
def test_the_efficiency_modes_are_automation_modes():
    assert automation._EFFICIENCY_MODES <= set(automation._DISPATCH)
    assert "Auto rebin" not in automation._EFFICIENCY_MODES


def test_automation_with_an_unknown_preset_writes_nothing(spe, tmp_path, capsys):
    state = _state(spe)
    state.efficiency["preset"] = {"name": "foo"}
    state.set("automation_var", "Auto spe-to-csv")
    assert automation.run_mode(state, "Auto spe-to-csv") is None
    assert not os.path.exists(str(tmp_path / "mini.csv"))
    out = capsys.readouterr().out
    assert "unknown efficiency preset 'foo' (known: daniele)" in out
    assert "nothing written" in out
    # a mode without efficiency is not stopped by it
    assert automation.efficiency_problem(state, "Auto rebin") is None


def test_automation_with_the_preset_from_the_config(spe, tmp_path):
    state = _state(spe)
    state.efficiency["preset"] = EP.selection("daniele")
    automation.run_mode(state, "Auto spe-to-csv")
    values = [float(l.split()[3]) for l in _lines(str(tmp_path / "mini.csv"))[2:]]
    assert values == pytest.approx(_expected(), rel=1e-3)


def _calibrated(tmp_path):
    """mini.spe with the calibration E = 100 + 200 ch in the file."""
    with open(os.path.join(FIXTURES, "mini.spe"), encoding="utf-8") as f:
        text = f.read()
    text = text.replace("$ENER_FIT:\n0.0 1.0", "$ENER_FIT:\n100.0 200.0")
    text = text.replace("$MCA_CAL:\n3\n0.0 1.0 0.0", "$MCA_CAL:\n3\n100.0 200.0 0.0")
    path = tmp_path / "cal.spe"
    path.write_text(text, encoding="utf-8")
    return path


def test_cli_efficiency_preset(tmp_path, monkeypatch, capsys):
    _calibrated(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["export", "csv", "cal.spe", "--efficiency-preset",
                     "daniele"]) == 0
    values = [float(l.split()[3]) for l in _lines(str(tmp_path / "cal.csv"))[2:]]
    assert values == pytest.approx(_expected(), rel=1e-3)
    assert "efficiency: curve" in _lines(str(tmp_path / "cal.csv"))[0]


def test_cli_unknown_preset_is_a_wrong_call(tmp_path, monkeypatch, capsys):
    _calibrated(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["export", "csv", "cal.spe", "--efficiency-preset",
                     "foo"]) == cli.EXIT_USAGE
    err = capsys.readouterr().err
    assert "--efficiency-preset: unknown efficiency preset 'foo' (known: daniele)" in err
    assert os.listdir(str(tmp_path)) == ["cal.spe"]
    # not together with a scalar
    assert cli.main(["export", "csv", "cal.spe", "--efficiency", "2",
                     "--efficiency-preset", "daniele"]) == cli.EXIT_USAGE
    assert os.listdir(str(tmp_path)) == ["cal.spe"]


def test_cli_config_with_an_unusable_preset_writes_nothing(tmp_path, monkeypatch,
                                                           capsys):
    _calibrated(tmp_path)
    monkeypatch.chdir(tmp_path)
    config = {"config1": [{"file_path": "cal.spe", "efficiency": "1",
                           "eff_mode": "curve"}],
              "config2": [dict(DEFAULTS)],
              "efficiency": {"preset": {"name": "foo"}}}
    (tmp_path / "c.json").write_text(json.dumps(config), encoding="utf-8")
    assert cli.main(["export", "csv", "cal.spe", "--config", "c.json"]) \
        == cli.EXIT_USAGE
    assert "unknown efficiency preset 'foo'" in capsys.readouterr().err
    assert sorted(os.listdir(str(tmp_path))) == ["c.json", "cal.spe"]


@pytest.mark.parametrize("command", [
    ["plot"], ["export", "gp"], ["export", "csv"], ["export", "xlsx"],
    ["add"], ["subtract"], ["roi-count"], ["decay"]])
def test_every_efficiency_command_has_the_option(command):
    parser = cli.build_parser()
    for part in command:
        action = next(a for a in parser._actions
                      if isinstance(a, __import__("argparse")._SubParsersAction))
        parser = action.choices[part]
    assert "--efficiency-preset" in {s for a in parser._actions
                                     for s in a.option_strings}
