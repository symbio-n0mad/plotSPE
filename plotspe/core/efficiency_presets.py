"""Built-in efficiency curves (A044): measured detector efficiencies that
ship with the program and can be chosen instead of fitting one's own curve.

A preset is an ordinary log-log efficiency curve
(:class:`plotspe.core.efficiency.EffCurve`, model in that module's docstring)
plus where it comes from: its support points, the polynomial degree, the
validity range (the energy range of the points) and a description. The
coefficients are written here as constants so the program needs neither the
measurement nor a fit at run time; ``tests/test_efficiency_presets.py`` fits
the points again with :func:`plotspe.core.efficiency.fit_efficiency` and
compares — the constants are the fit, nothing else.

"daniele" — "Danieles efficiency"
---------------------------------
Ge(Li) detector, calibrated with point sources of Am-241, Ba-133, Cs-137 and
Eu-152 (activities on their reference dates, decay-corrected to the
measurement date, 300 s per source). Each point is::

    eps = R / (I_gamma * A(t)),    A(t) = A0 * exp(-lambda * t)

with ``R`` the net peak count rate (counts/s, background rate subtracted),
``I_gamma`` the emission probability and ``A(t)`` the activity at the
measurement. The twelve lines between 121.78 and 1408 keV form the curve;
three low-energy points of the same evaluation (59.54 keV Am-241, 80.99 and
160.61 keV Ba-133) were left out by the evaluation itself and are kept here
only as :attr:`EfficiencyPreset.excluded` (not fitted).

The points carry no uncertainties, so the fit is unweighted and the curve
has no covariance and no uncertainty band (rule of
:func:`plotspe.core.efficiency.fit_efficiency`). Degree 2: among degrees 1-4
it has the smallest residual standard deviation in log space (0.157 against
0.172 / 0.165 / 0.176), the smallest AIC and BIC and the smallest
leave-one-out prediction error; degree 1 misses the bend at low energy
(-17 % at 121.78 keV), degrees 3 and 4 only follow the scatter (degree 4
predicts a left-out point with an rms error of 1.4 in log space). The
scatter of the points (about 16 % rms) is the accuracy of this curve.

Storing a choice
----------------
:func:`selection` is what the program stores when a preset is chosen (the
``"preset"`` entry of the shared efficiency settings): the preset's key AND
its curve. :func:`curve_of` reads such an entry back — the stored curve wins
over the table here, so a saved configuration computes the same even if a
preset is changed in a later version; only an entry without a usable curve
is looked up by its key.
"""

from __future__ import annotations

from dataclasses import dataclass

from plotspe.i18n import Msg

from .efficiency import EffCurve, EfficiencyError, EffPoint


@dataclass(frozen=True)
class EfficiencyPreset:
    """One built-in efficiency curve (module docstring).

    ``key`` is what configurations and the command line use, ``name`` the
    name shown (the same in every language), ``description_key`` the
    catalogue key of the description (detector, sources, evaluation),
    ``valid_for_key`` that of a short note on where the curve is valid
    (shown under the choice in the window; empty: none)."""

    key: str
    name: str
    description_key: str
    degree: int
    coeffs: tuple
    chi2: float
    ndf: int
    points: tuple
    excluded: tuple = ()
    valid_for_key: str = ""

    @property
    def e_min_kev(self) -> float:
        return min(p.energy_kev for p in self.points)

    @property
    def e_max_kev(self) -> float:
        return max(p.energy_kev for p in self.points)

    def curve(self) -> EffCurve:
        """The preset as an :class:`EffCurve` (no covariance: the points
        carry no uncertainties); valid from the lowest to the highest
        point energy."""
        return EffCurve(coeffs=tuple(self.coeffs), covariance=(),
                        chi2=self.chi2, ndf=self.ndf,
                        e_min_kev=self.e_min_kev, e_max_kev=self.e_max_kev)


def _points(pairs, source):
    return tuple(EffPoint(energy_kev=e, efficiency=eps,
                          label="%s %g keV" % (source[e], e))
                 for e, eps in pairs)


# energy (keV) -> source of the line (labels of the support points)
_DANIELE_SOURCE = {
    59.54: "Am-241", 80.99: "Ba-133", 121.78: "Eu-152", 160.61: "Ba-133",
    244.6974: "Eu-152", 276.399: "Ba-133", 302.85: "Ba-133",
    356.0129: "Ba-133", 383.8485: "Ba-133", 661.657: "Cs-137",
    867.38: "Eu-152", 964.057: "Eu-152", 1085.837: "Eu-152",
    1112.076: "Eu-152", 1408.0: "Eu-152",
}

DANIELE = EfficiencyPreset(
    key="daniele",
    name="Danieles efficiency",
    description_key="msg.core.eff.preset.daniele.description",
    valid_for_key="msg.core.eff.preset.daniele.valid_for",
    degree=2,
    coeffs=(-3.1120469591203426, 1.008835668814892, -0.15791218200020943),
    chi2=0.22114667230979906,
    ndf=9,
    points=_points((
        (121.78, 0.1511117389833519),
        (244.6974, 0.08802429680850424),
        (276.399, 0.09100653959403131),
        (302.85, 0.08191736270470829),
        (356.0129, 0.06692903220703156),
        (383.8485, 0.07810167961377984),
        (661.657, 0.03533988838860507),
        (867.38, 0.0321333528184696),
        (964.057, 0.021729365117116987),
        (1085.837, 0.032052935433738945),
        (1112.076, 0.0215395654964927),
        (1408.0, 0.014863482949557765),
    ), _DANIELE_SOURCE),
    excluded=_points((
        (59.54, 0.08103690711172662),
        (80.99, 0.136083756291146),
        (160.61, 0.593526699238905),
    ), _DANIELE_SOURCE),
)

#: every built-in preset by key, in the order the program offers them
PRESETS = {p.key: p for p in (DANIELE,)}


def get(key) -> EfficiencyPreset:
    """The preset *key* (case does not matter); :class:`EfficiencyError` for
    a missing or unknown name (the message lists the known ones)."""
    name = "" if key is None else str(key).strip()
    preset = PRESETS.get(name.lower())
    if preset is None:
        raise EfficiencyError(Msg("msg.core.eff.preset_unknown", name=name,
                                  known=", ".join(PRESETS)))
    return preset


def selection(key) -> dict:
    """What is stored when the preset *key* is chosen: ``{"name": key,
    "curve": EffCurve.to_dict()}`` (module docstring)."""
    preset = get(key)
    return {"name": preset.key, "curve": preset.curve().to_dict()}


def name_of(entry) -> str:
    """The key a stored entry names ("" for none); a bare string is a key
    too (a hand-written configuration)."""
    if isinstance(entry, str):
        return entry.strip()
    if isinstance(entry, dict) and isinstance(entry.get("name"), str):
        return entry["name"].strip()
    return ""


def curve_of(entry):
    """The :class:`EffCurve` of a stored preset entry: its stored curve
    when usable, else the curve of the preset it names; None when neither
    exists (an unknown name without a curve, an empty entry)."""
    if isinstance(entry, dict) and isinstance(entry.get("curve"), dict):
        try:
            return EffCurve.from_dict(entry["curve"])
        except (EfficiencyError, KeyError, TypeError, ValueError):
            pass
    try:
        return get(name_of(entry)).curve()
    except EfficiencyError:
        return None


def problem(entry):
    """Why a stored preset entry cannot be used (a :class:`Msg`), or None —
    also None for no entry at all (no preset chosen)."""
    if not entry or curve_of(entry) is not None:
        return None
    return Msg("msg.core.eff.preset_unknown", name=name_of(entry),
               known=", ".join(PRESETS))


def display_name(entry) -> str:
    """The name shown for a stored entry: the preset's name, or the stored
    key itself for a preset this version does not know."""
    key = name_of(entry)
    preset = PRESETS.get(key.lower())
    return preset.name if preset is not None else key
