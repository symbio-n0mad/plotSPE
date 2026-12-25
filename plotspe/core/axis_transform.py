"""The second y axis as a conversion of the first (A059) — GUI-free.

Instead of spectra of its own, the right y axis can show the SAME height in
another quantity: the value f(y) of the left axis value y. Two kinds:

* factor and offset, ``f(y) = a·y + b`` (a ≠ 0) — exact, no formula;
* a formula in ``y`` (:func:`parse_formula`): numbers (decimal point or
  decimal comma — no function takes two arguments), ``+ - * / ^ **``,
  brackets, the constants ``pi`` and ``e`` and the functions of
  :data:`FUNCTIONS` (``log`` is the natural logarithm, as in gnuplot and
  Python; ``log10`` the decadic one). The text is read with Python's
  :mod:`ast` and only a white list of nodes is accepted; it is never run
  by ``eval``. A formula is evaluated with numpy, element-wise; where it is
  undefined (√ of a negative number, ÷ 0, log of 0 or less, an overflow)
  the value is NaN, without warnings.

On one shown y1 range (:meth:`Y2Scale.on`) f must be finite and strictly
monotonic — checked on a dense sampling of the range, linear or
logarithmic like the y axis. Undefined only at one end (√y on a range from
−5) is fine: the axis is labelled where f is defined. A turning point, a
pole or a gap inside the range means no second axis, and
:attr:`Y2Axis.problem` says why (an :class:`~plotspe.i18n.Msg`).

:func:`y2_tics` gives the tick marks: round values of f at their y1
position (the inverse of f, found numerically on the monotonic range).
Both engines draw them on an axis that is an exact copy of y1, as the
second x axis in another unit does (:mod:`plotspe.core.units`, whose tick
rule :func:`~plotspe.core.units.value_tics` is used here too).
"""

from __future__ import annotations

import ast
import math
import time
from dataclasses import dataclass

import numpy as np

from plotspe.core import units
from plotspe.i18n import Msg, shown

#: the modes of the second y axis (config2 key ``y2_mode``)
SPECTRA = "spectra"      # its own spectra (A005), as before
LINEAR = "linear"        # factor and offset of y1
FORMULA = "formula"      # a formula f(y) of y1
# A060: presets — a factor worked out from the spectrum (plotspe.core.y2_presets)
RATE = "rate"            # the count rate: y / t_live
ACTIVITY = "activity"    # the activity of one gamma line: y / (t_live·ε·I_γ)
MODES = (SPECTRA, LINEAR, FORMULA, RATE, ACTIVITY)


def y2_mode_of(value):
    """The stored ``y2_mode`` as the program uses it: one of :data:`MODES`
    (blanks and case ignored), anything else (missing, unknown text, a
    number) is :data:`SPECTRA` — the axis as before A059."""
    if isinstance(value, str) and value.strip().lower() in MODES:
        return value.strip().lower()
    return SPECTRA


def number_of(text):
    """A number typed in a field (decimal point or comma), or None."""
    if isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        return float(text) if math.isfinite(text) else None
    try:
        value = float(str(text).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


# --------------------------------------------------------------------------- #
# The formula
# --------------------------------------------------------------------------- #
#: the functions a formula may use: name -> (numpy function, LaTeX, enhanced)
FUNCTIONS = {
    "sqrt": (np.sqrt, None, None),
    "exp": (np.exp, r"\exp", "exp"),
    "ln": (np.log, r"\ln", "ln"),
    "log": (np.log, r"\ln", "log"),
    "log10": (np.log10, r"\log_{10}", "log_{10}"),
    "sin": (np.sin, r"\sin", "sin"),
    "cos": (np.cos, r"\cos", "cos"),
    "tan": (np.tan, r"\tan", "tan"),
    "asin": (np.arcsin, r"\arcsin", "asin"),
    "acos": (np.arccos, r"\arccos", "acos"),
    "atan": (np.arctan, r"\arctan", "atan"),
    "sinh": (np.sinh, r"\sinh", "sinh"),
    "cosh": (np.cosh, r"\cosh", "cosh"),
    "tanh": (np.tanh, r"\tanh", "tanh"),
    "abs": (np.abs, None, None),
}

#: the constants a formula may use
CONSTANTS = {"pi": math.pi, "e": math.e}

#: the variable: the value of the y1 axis
VARIABLE = "y"

_BINARY = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply,
           ast.Div: np.divide, ast.Pow: np.power}
_UNARY = {ast.UAdd: np.positive, ast.USub: np.negative}

#: the nodes a formula may consist of (anything else is refused)
ALLOWED_NODES = (ast.Expression, ast.Constant, ast.Name, ast.BinOp,
                 ast.UnaryOp, ast.Call)


class FormulaError(ValueError):
    """A formula (or a factor/offset) that cannot be used: the message (a
    :class:`Msg`) names the place (1-based character position) and what is
    wrong; :attr:`position` is that place, or None."""

    def __init__(self, message, position=None):
        super().__init__(message)
        self.position = position


def _function_names():
    return ", ".join(FUNCTIONS)


def _prepare(text):
    """The formula as Python reads it, and for each of its characters the
    position in *text*: ``^`` is the power ``**``, a comma between two
    digits a decimal point (``1,5`` = 1.5)."""
    out, where = [], []
    for i, ch in enumerate(text):
        if ch == "^":
            out += ["*", "*"]
            where += [i, i]
        elif (ch == "," and 0 < i < len(text) - 1 and text[i - 1].isdigit()
              and text[i + 1].isdigit()):
            out.append(".")
            where.append(i)
        else:
            out.append(ch)
            where.append(i)
    return "".join(out), where


class Formula:
    """A checked formula f(y): call it with a number or a numpy array of y
    values; NaN where it is undefined. Make one with :func:`parse_formula`."""

    def __init__(self, text, tree):
        self.text = text
        self._tree = tree

    def __call__(self, y):
        y = np.asarray(y, dtype=float)
        with np.errstate(all="ignore"):
            return _evaluate(self._tree, y)

    def label(self, engine="gnuplot"):
        """The formula written for an axis label: gnuplot enhanced text
        (powers raised, ``·`` for ``*``; only characters every pipe and font
        has) or, for matplotlib, mathtext between ``$`` (works with and
        without LaTeX)."""
        if engine == "matplotlib":
            return "$" + _latex(self._tree)[0] + "$"
        return _enhanced(self._tree)[0]


def _finite(value):
    """NaN for what is not a finite number (an undefined step stays
    undefined: 1/(1/0) is no number either)."""
    return np.where(np.isfinite(value), value, np.nan)


def _evaluate(node, y):
    if isinstance(node, ast.Expression):
        return _evaluate(node.body, y)
    if isinstance(node, ast.Constant):
        return np.full(y.shape, float(node.value))
    if isinstance(node, ast.Name):
        if node.id == VARIABLE:
            return _finite(y)
        return np.full(y.shape, CONSTANTS[node.id])
    if isinstance(node, ast.BinOp):
        return _finite(_BINARY[type(node.op)](_evaluate(node.left, y),
                                              _evaluate(node.right, y)))
    if isinstance(node, ast.UnaryOp):
        return _UNARY[type(node.op)](_evaluate(node.operand, y))
    if isinstance(node, ast.Call):
        return _finite(FUNCTIONS[node.func.id][0](_evaluate(node.args[0], y)))
    raise TypeError("unchecked formula node %r" % type(node).__name__)


def _check(node, where, text):
    """Raise :class:`FormulaError` for anything but the white list
    (:data:`ALLOWED_NODES`, the operators, names and functions above)."""
    def pos(n):
        col = getattr(n, "col_offset", 0) or 0
        return (where[col] if col < len(where) else len(text)) + 1

    def segment(n):
        col = getattr(n, "col_offset", 0) or 0
        a = where[col] if col < len(where) else len(text)
        end = getattr(n, "end_col_offset", None)
        b = (where[end - 1] + 1) if end and end - 1 < len(where) else len(text)
        seg = text[a:b].strip() or text[a:a + 1]
        return seg if len(seg) <= 24 else seg[:23] + "…"

    def refused(n):
        return FormulaError(Msg("msg.core.y2.not_allowed", what=segment(n),
                                pos=pos(n), names=_function_names()), pos(n))

    if not isinstance(node, ALLOWED_NODES):
        raise refused(node)
    if isinstance(node, ast.Expression):
        _check(node.body, where, text)
    elif isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise refused(node)
        try:
            value = float(node.value)
        except OverflowError:
            value = math.inf
        if not math.isfinite(value):
            raise FormulaError(Msg("msg.core.y2.number", pos=pos(node)), pos(node))
    elif isinstance(node, ast.Name):
        if node.id in FUNCTIONS:
            raise FormulaError(Msg("msg.core.y2.call_needed", name=node.id,
                                   pos=pos(node)), pos(node))
        if node.id != VARIABLE and node.id not in CONSTANTS:
            raise FormulaError(Msg("msg.core.y2.unknown_name", name=node.id,
                                   pos=pos(node)), pos(node))
    elif isinstance(node, ast.BinOp):
        if type(node.op) not in _BINARY:
            raise refused(node)
        _check(node.left, where, text)
        _check(node.right, where, text)
    elif isinstance(node, ast.UnaryOp):
        if type(node.op) not in _UNARY:
            raise refused(node)
        _check(node.operand, where, text)
    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise refused(node)
        name = node.func.id
        if name not in FUNCTIONS:
            key = ("msg.core.y2.not_a_function"
                   if name == VARIABLE or name in CONSTANTS
                   else "msg.core.y2.unknown_function")
            raise FormulaError(Msg(key, name=name, pos=pos(node),
                                   names=_function_names()), pos(node))
        if len(node.args) != 1 or node.keywords or any(
                isinstance(a, ast.Starred) for a in node.args):
            raise FormulaError(Msg("msg.core.y2.one_argument", name=name,
                                   pos=pos(node)), pos(node))
        _check(node.args[0], where, text)
    else:
        # a node of the white list without a rule of its own: its parts
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.expr):
                _check(child, where, text)


def parse_formula(text):
    """The :class:`Formula` of *text* — or :class:`FormulaError` with a
    message that names the place and the problem (also for anything the
    white list does not hold: attributes, subscripts, ``lambda``, names
    other than ``y``/``pi``/``e``, a function with two arguments)."""
    text = "" if text is None else str(text)
    if not text.strip():
        raise FormulaError(Msg("msg.core.y2.empty"))
    if len(text) > 500:
        raise FormulaError(Msg("msg.core.y2.too_long"))
    prepared, where = _prepare(text)
    # the leading blanks would be an indentation error
    lead = len(prepared) - len(prepared.lstrip())
    try:
        tree = ast.parse(prepared.strip(), mode="eval")
    except SyntaxError as exc:
        col = (exc.offset or 1) - 1 + lead
        position = (where[col] if 0 <= col < len(where) else len(text)) + 1
        if text.rstrip()[-1] in "+-*/^(,.":
            # something is missing at the end (Python points elsewhere)
            position = len(text.rstrip()) + 1
        raise FormulaError(Msg("msg.core.y2.syntax", pos=position),
                           position) from None
    except (ValueError, RecursionError, MemoryError):
        raise FormulaError(Msg("msg.core.y2.syntax", pos=1), 1) from None
    if lead:
        for node in ast.walk(tree):
            if hasattr(node, "col_offset"):
                node.col_offset += lead
                if getattr(node, "end_col_offset", None) is not None:
                    node.end_col_offset += lead
    try:
        _check(tree, where, text)
    except RecursionError:
        raise FormulaError(Msg("msg.core.y2.too_long")) from None
    return Formula(text.strip(), tree)


# precedence of the nodes for the labels: higher binds tighter
def _prec(node):
    if isinstance(node, ast.BinOp):
        return {ast.Add: 1, ast.Sub: 1, ast.Mult: 2, ast.Div: 2,
                ast.Pow: 4}[type(node.op)]
    if isinstance(node, ast.UnaryOp):
        return 3
    return 5


def _number_text(value):
    return units.format_tic(float(value))


def _enhanced(node):
    """(text, precedence) of *node* in gnuplot enhanced text."""
    if isinstance(node, ast.Expression):
        return _enhanced(node.body)
    if isinstance(node, ast.Constant):
        return _number_text(node.value), 5
    if isinstance(node, ast.Name):
        return node.id, 5
    if isinstance(node, ast.UnaryOp):
        inner, p = _enhanced(node.operand)
        if p < 3:
            inner = "(" + inner + ")"
        return ("-" if isinstance(node.op, ast.USub) else "+") + inner, 3
    if isinstance(node, ast.BinOp):
        me = _prec(node)
        left, lp = _enhanced(node.left)
        right, rp = _enhanced(node.right)
        if isinstance(node.op, ast.Pow):
            if lp <= me:
                left = "(" + left + ")"
            return left + "^{" + right + "}", me
        if lp < me:
            left = "(" + left + ")"
        if rp < me or (rp == me and isinstance(node.op, (ast.Sub, ast.Div))):
            right = "(" + right + ")"
        sign = {ast.Add: " + ", ast.Sub: " - ", ast.Mult: "·",
                ast.Div: "/"}[type(node.op)]
        return left + sign + right, me
    if isinstance(node, ast.Call):
        name = node.func.id
        arg = _enhanced(node.args[0])[0]
        if name in ("sqrt", "abs"):
            return name + "(" + arg + ")", 5
        return FUNCTIONS[name][2] + "(" + arg + ")", 5
    return "?", 5


def _latex(node):
    """(text, precedence) of *node* as LaTeX math (mathtext)."""
    if isinstance(node, ast.Expression):
        return _latex(node.body)
    if isinstance(node, ast.Constant):
        text = _number_text(node.value)
        if "e" in text:
            mant, exp = text.split("e")
            return mant + r"\cdot 10^{" + exp + "}", 2
        return text, 5
    if isinstance(node, ast.Name):
        return {"pi": r"\pi"}.get(node.id, node.id), 5
    if isinstance(node, ast.UnaryOp):
        inner, p = _latex(node.operand)
        if p < 3:
            inner = r"\left(" + inner + r"\right)"
        return ("-" if isinstance(node.op, ast.USub) else "+") + inner, 3
    if isinstance(node, ast.BinOp):
        me = _prec(node)
        left, lp = _latex(node.left)
        right, rp = _latex(node.right)
        if isinstance(node.op, ast.Pow):
            if lp <= me:
                left = r"\left(" + left + r"\right)"
            return left + "^{" + right + "}", me
        if isinstance(node.op, ast.Div):
            return r"\frac{" + left + "}{" + right + "}", 5
        if lp < me:
            left = r"\left(" + left + r"\right)"
        if rp < me or (rp == me and isinstance(node.op, ast.Sub)):
            right = r"\left(" + right + r"\right)"
        sign = {ast.Add: " + ", ast.Sub: " - ",
                ast.Mult: r" \cdot "}[type(node.op)]
        return left + sign + right, me
    if isinstance(node, ast.Call):
        name = node.func.id
        arg = _latex(node.args[0])[0]
        if name == "sqrt":
            return r"\sqrt{" + arg + "}", 5
        if name == "abs":
            return r"\left|" + arg + r"\right|", 5
        return FUNCTIONS[name][1] + r"\left(" + arg + r"\right)", 5
    return "?", 5


# --------------------------------------------------------------------------- #
# The mapping y1 -> y2
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Y2Scale:
    """The conversion shown on the second y axis: ``kind`` :data:`LINEAR`
    (``factor·y + offset``) or :data:`FORMULA` (*formula*, a
    :class:`Formula`). Make one with :func:`scale_of`."""

    kind: str
    factor: float = 1.0
    offset: float = 0.0
    formula: Formula = None
    #: the automatic label of a preset (A060: "Activity [Bq]"), a Msg — shown
    #: in the current language; None: from the factor or the formula
    title: str = None

    def values(self, y):
        """f of the y1 values *y* (array), NaN where undefined."""
        y = np.asarray(y, dtype=float)
        if self.kind == LINEAR:
            with np.errstate(all="ignore"):
                return _finite(self.factor * y + self.offset)
        return self.formula(y)

    def to_y2(self, y1):
        """The second-axis value at the y1 position *y1*, or None."""
        v = float(self.values(y1))
        return v if math.isfinite(v) else None

    def to_y1(self, value, lo, hi, logy=False):
        """The y1 position of the second-axis value *value* on the shown
        range *lo*..*hi*, or None (see :meth:`Y2Axis.to_y1`)."""
        return self.on(lo, hi, logy).to_y1(value)

    def on(self, lo, hi, logy=False):
        """The conversion on one shown y1 range: a :class:`Y2Axis`."""
        return Y2Axis(self, lo, hi, logy)

    def label(self, engine="gnuplot"):
        """The automatic axis label: ``0.5·y + 3`` or the formula
        (gnuplot enhanced text; for matplotlib mathtext). A preset has
        its own (:attr:`title`, plain text for both engines)."""
        if self.title:
            return shown(self.title)
        if self.kind == FORMULA:
            return self.formula.label(engine)
        mpl = engine == "matplotlib"
        times = r" \cdot " if mpl else "·"
        if self.factor == 1:
            text = "y"
        elif self.factor == -1:
            text = "-y"
        else:
            text = units.format_tic(self.factor) + times + "y"
        if self.offset:
            text += ((" + " if self.offset > 0 else " - ")
                     + units.format_tic(abs(self.offset)))
        return "$" + text + "$" if mpl else text


def scale_of(mode, factor="1", offset="0", formula="", preset=None):
    """The :class:`Y2Scale` of the settings, or None for :data:`SPECTRA`.
    :class:`FormulaError` for a formula that cannot be used, a factor that
    is no number other than 0, an offset that is no number (blank = 0).
    A preset (:data:`RATE`, :data:`ACTIVITY`) is the factor of *preset* (a
    :class:`plotspe.core.y2_presets.Preset`, worked out by the caller) with
    its label."""
    mode = y2_mode_of(mode)
    if mode == SPECTRA:
        return None
    if mode in (RATE, ACTIVITY):
        if preset is None or not (math.isfinite(preset.factor)
                                  and preset.factor > 0):
            raise FormulaError(Msg("msg.core.y2.factor"))
        return Y2Scale(LINEAR, factor=preset.factor, offset=0.0,
                       title=preset.label_msg())
    if mode == LINEAR:
        a = number_of(factor)
        if a is None or a == 0:
            raise FormulaError(Msg("msg.core.y2.factor"))
        text = "" if offset is None else str(offset)
        b = number_of(text) if text.strip() else 0.0
        if b is None:
            raise FormulaError(Msg("msg.core.y2.offset"))
        return Y2Scale(LINEAR, factor=a, offset=b)
    return Y2Scale(FORMULA, formula=parse_formula(formula))


#: samples of a shown y1 range for the monotony check
_SAMPLES = 2001


def range_texts(lo, hi):
    """*lo* and *hi* for a message, with as many digits (4 … 12) as it
    takes to tell them apart (1000 … 1000.01, not 1000 … 1000)."""
    lo, hi = min(lo, hi), max(lo, hi)
    for digits in range(4, 13):
        a, b = short_number(lo, digits), short_number(hi, digits)
        if a != b:
            return a, b
    return a, b


def short_number(value, digits=4):
    """A y value for a message: 4 significant digits (the largest float
    as 1.798e308 — rounded up it would read inf)."""
    rounded = float("%.*g" % (digits, value))
    if math.isfinite(rounded) or not math.isfinite(value):
        return units.format_tic(rounded)
    mant, exp = ("%.*e" % (digits - 1, value)).split("e")
    return "%se%d" % (mant.rstrip("0").rstrip("."), int(exp))


class Y2Axis:
    """A :class:`Y2Scale` on one shown y1 range *lo*..*hi* (linear or log
    like the y axis, *logy*).

    :attr:`ok` — f is finite and strictly monotonic on the range (where it
    is defined: undefined only at an end is fine); otherwise
    :attr:`problem` says why (a :class:`Msg`; None for an empty range).
    :attr:`increasing`, and :attr:`defined` = ``(first, last)``, the part of
    the range where f is defined."""

    def __init__(self, scale, lo, hi, logy=False):
        self.scale = scale
        self.logy = bool(logy)
        self.lo, self.hi = min(lo, hi), max(lo, hi)
        self.ok = False
        self.problem = None
        self.increasing = True
        self.defined = None
        self._ys = self._vs = None
        if not (math.isfinite(self.lo) and math.isfinite(self.hi)) \
                or self.hi <= self.lo or (self.logy and self.lo <= 0):
            return
        if scale.kind == LINEAR:
            self.ok = True
            self.increasing = scale.factor > 0
            self.defined = (self.lo, self.hi)
            return
        self._check()

    # ---------------------------------------------------------- sampling
    def _grid(self):
        if self.logy:
            return np.logspace(math.log10(self.lo), math.log10(self.hi),
                               _SAMPLES)
        return np.linspace(self.lo, self.hi, _SAMPLES)

    def _value(self, y):
        v = float(self.scale.values(y))
        return v if math.isfinite(v) else None

    def _edge(self, inside, outside):
        """The last point from *inside* (f defined) towards *outside*
        (undefined) where f is still defined — to float precision, so a
        range from −5 gets its tick at √0 = 0."""
        for _ in range(1100):
            mid = 0.5 * (inside + outside)
            if mid == inside or mid == outside:
                break
            if self._value(mid) is None:
                outside = mid
            else:
                inside = mid
        return inside

    def _check(self):
        grid = self._grid()
        vs = self.scale.values(grid)
        ok = np.isfinite(vs)
        span = dict(lo=short_number(self.lo), hi=short_number(self.hi))
        if not ok.any():
            self.problem = Msg("msg.core.y2.undefined", **span)
            return
        idx = np.flatnonzero(ok)
        first, last = int(idx[0]), int(idx[-1])
        if last - first + 1 != len(idx):
            gap = int(np.flatnonzero(~ok[first:last + 1])[0]) + first
            self.problem = Msg("msg.core.y2.gap", at=short_number(grid[gap]),
                               **span)
            return
        ys = [float(v) for v in grid[first:last + 1]]
        vs = [float(v) for v in vs[first:last + 1]]
        # undefined at an end: the defined part reaches to its very edge
        if first > 0:
            y = self._edge(ys[0], float(grid[first - 1]))
            if y != ys[0]:
                ys.insert(0, y)
                vs.insert(0, self._value(y))
        if last < _SAMPLES - 1:
            y = self._edge(ys[-1], float(grid[last + 1]))
            if y != ys[-1]:
                ys.append(y)
                vs.append(self._value(y))
        ys, vs = np.array(ys), np.array(vs)
        if len(vs) < 2:
            self.problem = Msg("msg.core.y2.undefined", **span)
            return
        d = np.diff(vs)
        sign = np.sign(d)
        if (sign == 0).any() or (sign != sign[0]).any():
            self.problem = self._why(ys, vs, d, sign, span)
            return
        up = sign[0] > 0
        self.ok = True
        self.increasing = bool(up)
        self.defined = (float(ys[0]), float(ys[-1]))
        self._ys, self._vs = ys, vs

    @staticmethod
    def _why(ys, vs, d, sign, span):
        """The message for f that is not strictly monotonic on the
        samples: a pole (a jump against the trend, or values far beyond
        the others) first, else where f is constant, else where it turns."""
        mag = np.abs(d)
        moving = mag[mag > 0]
        typical = float(np.median(moving)) if moving.size else 1e-300
        size = float(np.median(np.abs(vs))) or 1e-300
        changes = [k for k in range(len(d))
                   if sign[k] == 0 or (k and sign[k] != sign[k - 1])]
        for k in changes:
            # a jump against the trend: the diff at a change of direction
            # between two moving pieces
            if not k or sign[k] == 0 or sign[k - 1] == 0:
                continue
            for j in (k - 1, k):
                if mag[j] > 1e3 * typical or max(abs(vs[j]), abs(vs[j + 1])) > 1e3 * size:
                    at = short_number(0.5 * (ys[j] + ys[j + 1]))
                    return Msg("msg.core.y2.pole", at=at, **span)
        k = changes[0]
        at = short_number(0.5 * (ys[k] + ys[k + 1]))
        key = "msg.core.y2.constant" if sign[k] == 0 else "msg.core.y2.turns"
        return Msg(key, at=at, **span)

    # ---------------------------------------------------------- mapping
    def value_range(self):
        """``(lowest, highest)`` value of f on the range (None if not ok)."""
        if not self.ok:
            return None
        if self.scale.kind == LINEAR:
            a = self.scale.factor * self.lo + self.scale.offset
            b = self.scale.factor * self.hi + self.scale.offset
            return min(a, b), max(a, b)
        return float(self._vs.min()), float(self._vs.max())

    def sampled_values(self):
        """f at positions spread over the range (the tick rule's input)."""
        if not self.ok:
            return []
        if self.scale.kind == LINEAR:
            return [float(v) for v in self.scale.values(self._grid()[::10])]
        return [float(v) for v in self._vs]

    def to_y2(self, y1):
        """f at *y1*, or None (undefined or not ok)."""
        if not self.ok:
            return None
        return self.scale.to_y2(y1)

    def to_y1(self, value):
        """The y1 position where f takes *value* on this range, or None
        (not ok, or *value* is not taken there). Factor and offset are
        inverted exactly, a formula numerically between the two samples
        that bracket *value* (Illinois method, never leaving the bracket)."""
        if not self.ok or value is None or not math.isfinite(value):
            return None
        if self.scale.kind == LINEAR:
            y = (value - self.scale.offset) / self.scale.factor
            span = self.hi - self.lo
            if self.lo - 1e-12 * span <= y <= self.hi + 1e-12 * span:
                return y
            return None
        vs, ys = self._vs, self._ys
        if not self.increasing:
            vs, ys = vs[::-1], ys[::-1]
        if value < vs[0] or value > vs[-1]:
            return None
        i = int(np.searchsorted(vs, value))
        if vs[i] == value:
            return float(ys[i])
        a, b = float(ys[i - 1]), float(ys[i])
        fa, fb = float(vs[i - 1]) - value, float(vs[i]) - value
        side = 0
        for _ in range(200):
            c = (a * fb - b * fa) / (fb - fa)
            if not (min(a, b) < c < max(a, b)):
                c = 0.5 * (a + b)
                if c == a or c == b:
                    break
            fc = self._value(c)
            if fc is None:
                return None
            fc -= value
            if fc == 0:
                return c
            if (fc > 0) == (fb > 0):
                b, fb = c, fc
                if side == -1:
                    fa *= 0.5
                side = -1
            else:
                a, fa = c, fc
                if side == 1:
                    fb *= 0.5
                side = 1
            if abs(b - a) <= 4e-16 * max(abs(a), abs(b), 1e-300):
                break
        return b if abs(fb) < abs(fa) else a


# fewer than this least distance of two ticks (fraction of the axis) is
# thinned out for evenly spaced values at uneven positions
_THIN_GAP = 1.0 / 16.0
# fewer ticks than this: try the step of the bulk of the values
_FEW = 3
# a stretch of the axis without a tick wider than this part of its height
# (between two ticks, or a tick and an end of where f is defined) is filled
# with evenly spaced round values of f — one step for the whole stretch
_FILL_GAP = 1.0 / 3.0
#: where f is defined on less of the axis height than this, one tick will
#: do (exp(y) on 0 … 1e6: a number only below y ≈ 709); else at least two
_ONE_TICK_HEIGHT = 0.25
#: f changing by less than this (relative) on the range is "constant"
_FLAT = 1e-10
#: f spanning more than this factor on a linear axis gets values per decade
_MANY_DECADES = 1e6
# at most this many values in one filled stretch
_FILL_MAX = 12
# the ticks are computed within this time (seconds); an f whose values
# span hundreds of decades ends with what it has instead of freezing the
# window (the dialog's live check and the mouse wheel compute ticks)
_BUDGET_S = 0.25
# labels in exponent form from here on (for the whole axis: one notation)
_EXP_HIGH, _EXP_LOW = 1e6, 1e-4


class _OutOfTime(Exception):
    """The time for the ticks is up (:data:`_BUDGET_S`)."""


def y2_tics(scale, lo, hi, logy=False):
    """The tick marks of the second y axis as a conversion on the y1 range
    *lo*..*hi*: `[(y1_position, label)]`, ordered by position — none when
    the conversion is not usable there (:attr:`Y2Axis.ok`). Never raises
    and ends within about :data:`_BUDGET_S` (see :func:`y2_tics_why`).

    The labels are round values of f (:func:`plotspe.core.units.value_tics`:
    gnuplot's step rule; on a log y axis, while f is positive, 1/2/5… per
    decade with the step rule as fallback), each at the y1 position where f
    takes it — falling f included. Where f is undefined, no tick; a value f
    does not take on the range is left out, never moved to an edge. Evenly
    spaced values whose positions crowd (a curved f, a log y axis) are
    thinned out, the roundest values kept; wide stretches left without a
    tick get evenly spaced values of their own. Every label is checked
    against f at its position, shows as many digits as its value needs
    (no two equal labels) and the whole axis uses one notation (`800000`
    and `1e6` do not stand side by side: `8e5`, `1e6`). *scale* may also
    be a :class:`Y2Axis` already checked on that range."""
    return y2_tics_why(scale, lo, hi, logy)[0]


def y2_tics_why(scale, lo, hi, logy=False):
    """`(tics, problem)`: :func:`y2_tics` and why there are none — the
    axis's own :attr:`Y2Axis.problem`, or a :class:`~plotspe.i18n.Msg` when
    there are none for another reason — computing them failed (an f that
    overflows in a way no check foresaw), ran out of time (:data:`_BUDGET_S`)
    or found no round value that fits: then no axis and a note, never an
    exception, so the plot is drawn without it."""
    try:
        axis = scale if isinstance(scale, Y2Axis) else scale.on(lo, hi, logy)
        if not axis.ok:
            return [], axis.problem
        tics = _tics(axis, _clock() + _BUDGET_S)
        t = _axis_t(axis)
        height = abs(t(axis.defined[1]) - t(axis.defined[0]))
        if len(tics) >= 2 or (tics and height < _ONE_TICK_HEIGHT):
            return tics, None
        vmin, vmax = axis.value_range()
        if vmax - vmin <= _FLAT * max(abs(vmin), abs(vmax)):
            # f all but constant: no label of 12 digits tells two apart
            lo_s, hi_s = range_texts(lo, hi)
            return [], Msg("msg.core.y2.too_flat", lo=lo_s, hi=hi_s)
    except Exception:           # out of time (_OutOfTime) or a failure
        pass
    # never silently empty: an axis without ticks says why
    lo_s, hi_s = range_texts(lo, hi)
    return [], Msg("msg.core.y2.no_ticks", lo=lo_s, hi=hi_s)


def _clock():
    return time.perf_counter()


def _axis_t(axis):
    """Position y → its place 0…1 on the drawn axis (log space on log y)."""
    a, b = axis.lo, axis.hi
    if axis.logy:
        la, lb = math.log10(a), math.log10(b)
        return lambda y: (math.log10(y) - la) / (lb - la)
    return lambda y: (y - a) / (b - a)


def _tics(axis, deadline):
    log_axis = axis.logy
    t = _axis_t(axis)

    vmin, vmax = axis.value_range()
    if not (math.isfinite(vmin) and math.isfinite(vmax)):
        return []
    # the value each position was found for (labels come at the end)
    placed = {}

    def place(v):
        if _clock() > deadline:
            raise _OutOfTime()
        if v is None or not math.isfinite(v):
            return None
        # relative to the value: f spanning many decades must not pull a
        # round value below its lowest one onto the edge
        tol = 1e-9 * abs(v)
        if v < vmin - tol or v > vmax + tol:
            return None
        y = axis.to_y1(min(max(v, vmin), vmax))
        if y is None or not math.isfinite(y) or (log_axis and y <= 0):
            return None
        placed[y] = v
        return y

    try:
        tics = _candidates(axis, place, t, vmin, vmax)
    except _OutOfTime:
        raise                       # out of time: y2_tics_why reports it
    ends = (t(axis.defined[0]), t(axis.defined[1]))
    tics = _spaced([(y, placed[y]) for y, _ in tics], t)
    if log_axis or axis.scale.kind == FORMULA:
        try:
            tics = _filled(tics, axis, place, t, ends)
        except _OutOfTime:
            pass
    return _finished(axis, _spaced(tics, t), vmin, vmax)


def _matches(axis, y, v, vmin, vmax):
    """f at *y* is the value *v* (to 1e-9 of it; a 0 to 1e-9 of the
    values' size — 0 lies between them then)."""
    fy = axis.to_y2(y)
    if fy is None or not math.isfinite(fy):
        return False
    size = abs(v) if v != 0 else max(abs(vmin), abs(vmax))
    return abs(fy - v) <= 1e-9 * size


def _candidates(axis, place, t, vmin, vmax):
    """The round values of the step rule (or per decade), thinned."""
    values = axis.sampled_values()
    ends = (t(axis.defined[0]), t(axis.defined[1]))
    if axis.logy and vmax < 0:
        # all values negative: the 1/2/5… rule on their magnitude
        return units.value_tics([-v for v in values], lambda v: place(-v), t,
                                decades=True)
    # per decade on a log axis, and on a linear one where f spans so many
    # decades over the bulk of the axis (exp(y)) that evenly spaced values
    # all crowd at its top — measured over 5 … 95 % of the height, so that
    # a pole at an end (1000/y from y = 0) does not count
    decades = (vmin > 0 and (axis.logy or _many_decades(axis, t))
               and _grows_by_decades(axis, t))
    tics = units.value_tics(values, place, t, decades=decades)
    if not decades and (axis.logy or axis.scale.kind == FORMULA):
        tics = _thinned(tics, t, vmax - vmin, ends)
        if len(tics) < _FEW and len(values) > 20:
            # f runs away at an end (log y from y = 0): the step from the
            # values over the bulk of the axis, not from the run-away ones
            q = np.percentile(values, [5, 95])
            bulk = [v for v in values if q[0] <= v <= q[1]]
            more = _thinned(units.value_tics(bulk, place, t), t,
                            float(q[1] - q[0]), ends)
            if len(more) > len(tics):
                tics = more
    return tics


def _many_decades(axis, t):
    """f spans more than :data:`_MANY_DECADES` over the bulk of where it
    is defined on the axis (5 … 95 % of that height), all positive there."""
    if axis._ys is None:
        return False
    u = np.array([t(float(y)) for y in axis._ys])
    v = np.asarray(axis._vs, dtype=float)
    d0, d1 = sorted((t(axis.defined[0]), t(axis.defined[1])))
    if not d1 > d0:
        return False
    u = (u - d0) / (d1 - d0)
    bulk = v[(u >= 0.05) & (u <= 0.95) & np.isfinite(v)]
    if bulk.size < 2 or (bulk <= 0).any():
        return False
    return float(bulk.max()) > _MANY_DECADES * float(bulk.min())


def _roundness(value):
    """Sort key, roundest first: fewer significant digits, then a last
    digit 1, 5, 2 before the others (1e5 before 5e5 before 2e5 before 3e5)."""
    if value == 0:
        return (0, 0)
    mant = ("%.11e" % abs(value)).split("e")[0].replace(".", "").rstrip("0")
    return (len(mant), {"1": 0, "5": 1, "2": 2}.get(mant[-1], 3))


def _spaced(tics, t):
    """*tics* (`(position, value)`) with no two closer than
    :data:`_THIN_GAP` of the axis height (*t*: position → 0…1, log space on
    a log axis): of two too close the rounder value stays. Applied after
    every step of the selection — whatever a step produced (a pole at an
    end crowding values into one pixel), the labels never overlap."""
    taken = []
    for y, v in sorted(tics, key=lambda yv: _roundness(yv[1])):
        u = t(y)
        if all(abs(u - w) >= _THIN_GAP - 1e-9 for w, _, _ in taken):
            taken.append((u, y, v))
    return sorted((y, v) for _, y, v in taken)


def _grows_by_decades(axis, t):
    """On a log y axis: does f grow by factors along the axis (y², 1/y,
    √y — round values per decade fit) rather than by steps (ln y, log10 y
    are straight lines on a log axis — evenly spaced values fit)? Whichever
    of f and log10 f is closer to a straight line over the axis."""
    if axis.scale.kind != FORMULA or axis._ys is None:
        return True
    u = np.array([t(float(y)) for y in axis._ys])
    v = np.asarray(axis._vs, dtype=float)
    if v.size < 3 or (v <= 0).any():
        return True

    def straightness(w):
        w = (w - w.min()) / ((w.max() - w.min()) or 1.0)
        fit = np.polyval(np.polyfit(u, w, 1), u)
        return float(np.abs(w - fit).max())
    with np.errstate(all="ignore"):
        return straightness(np.log10(v)) <= straightness(v)


def _thinned(tics, t, span, ends=()):
    """Evenly spaced tick values whose positions lie closer than
    :data:`_THIN_GAP`: the roundest (multiples of 10, 5, 2 steps) first.
    Then a tick right at an end of where f is defined (*ends*, positions
    0…1 on the axis) that pushed out the single value between it and the
    next tick gives way to that value, when it fits: √y on 0 … 1200 shows
    5, 10, 15 … rather than 0, 10, 15 …, which reads as "5 is missing"."""
    if len(tics) < 2 or not (span > 0) or not math.isfinite(span):
        return tics
    step = units.quantize_normal_tics(span)

    def rank(label):
        k = round(float(label) / step)
        return 0 if k % 10 == 0 else 1 if k % 5 == 0 else 2 if k % 2 == 0 else 3
    taken = []
    for pos, label in sorted(tics, key=lambda pl: rank(pl[1])):
        if all(abs(t(pos) - t(p)) >= _THIN_GAP for p, _ in taken):
            taken.append((pos, label))
    taken.sort()
    for end, near in ((0, 1), (-1, -2)):
        if len(taken) < 2 or not any(abs(t(taken[end][0]) - e) < 1e-6
                                     for e in ends):
            continue
        lo, hi = sorted((taken[end][0], taken[near][0]))
        between = [pl for pl in tics if lo < pl[0] < hi]
        if len(between) == 1 and \
                abs(t(between[0][0]) - t(taken[near][0])) >= _THIN_GAP:
            taken[end] = between[0]
    return sorted(taken)


def _steps_below(span):
    """1-2-5 steps smaller than *span*, the largest first (three decades)."""
    top = math.floor(math.log10(span))
    for exp in range(top, top - 4, -1):
        for m in (5.0, 2.0, 1.0):
            s = m * 10.0 ** exp
            if s < span:
                yield s


def _filled(tics, axis, place, t, ends):
    """*tics* (`(position, value)`) with evenly spaced round values in
    every stretch of the axis wider than :data:`_FILL_GAP` (between two
    ticks, or a tick and an end of where f is defined): a curved f —
    1000/y, ln y on a linear axis — would leave most of the axis empty,
    the evenly spaced values crowding at its steep end.

    One step for a stretch (ln y: 6, 6.2, 6.4 … 7, not 6, 6.5, 6.8, 7): the
    largest 1-2-5 step whose values keep :data:`_THIN_GAP` from each other
    and from the ticks around and leave no part wider than
    :data:`_FILL_GAP`. Where no step does, the stretch is split at the
    roundest value in its middle half and each part gets a step of its own
    (1000/y: 5 | 2, 1.5, 1); where that does not fit either, the step that
    comes closest — or nothing (a tick fewer rather than an uneven run). A
    linear f has no such stretch."""
    a, b = axis.lo, axis.hi

    def value_at(u):
        if axis.logy:
            y = 10.0 ** (math.log10(a) + u * (math.log10(b) - math.log10(a)))
        else:
            y = a + u * (b - a)
        return axis.to_y2(y)
    lo_t, hi_t = sorted(min(max(e, 0.0), 1.0) for e in ends)
    tics = sorted(tics)
    points = ([(lo_t, value_at(lo_t), False)]
              + [(min(max(t(y), 0.0), 1.0), v, True) for y, v in tics]
              + [(hi_t, value_at(hi_t), False)])
    added = []
    for (u0, v0, tick0), (u1, v1, tick1) in zip(points, points[1:]):
        if u1 - u0 > _FILL_GAP + 1e-9 and v0 is not None and v1 is not None:
            added += _fill_stretch((u0, v0, tick0), (u1, v1, tick1), place, t,
                                   value_at)
    return sorted(tics + added)


def _fill_stretch(start, end, place, t, value_at, depth=0):
    (u0, v0, tick0), (u1, v1, tick1) = start, end
    lo_v, hi_v = sorted((v0, v1))
    span = hi_v - lo_v
    if not (math.isfinite(span) and span > 0):
        return []
    best = None
    for s in _steps_below(span):
        k0, k1 = math.floor(lo_v / s) + 1, math.ceil(hi_v / s) - 1
        if k1 - k0 + 1 > _FILL_MAX:
            break                       # finer steps only give more values
        if k1 < k0:
            continue
        values = [float("%.12g" % (k * s)) for k in range(k0, k1 + 1)]
        values = [v for v in values if lo_v < v < hi_v]
        found = [(place(v), v) for v in values]
        if not values or any(y is None for y, _ in found):
            continue
        us = sorted(t(y) for y, _ in found)
        if any(q - p < _THIN_GAP for p, q in zip(us, us[1:])):
            continue
        if (tick0 and us[0] - u0 < _THIN_GAP) or (tick1 and u1 - us[-1] < _THIN_GAP):
            continue
        edges = [u0] + us + [u1]
        widest = max(q - p for p, q in zip(edges, edges[1:]))
        if widest <= _FILL_GAP + 1e-9:
            return found
        if best is None or widest < best[0]:
            best = (widest, found)
    if depth < 3:
        # no one step covers the stretch: split it at its roundest middle
        # value, each part with its own step
        width = u1 - u0
        w0, w1 = value_at(u0 + width / 4.0), value_at(u1 - width / 4.0)
        mid = value_at(0.5 * (u0 + u1))
        if None not in (w0, w1, mid):
            v = _roundest(min(w0, w1), max(w0, w1), mid)
            y = place(v) if v is not None else None
            if y is not None:
                um = t(y)
                out = [(y, v)]
                for part in (((u0, v0, tick0), (um, v, True)),
                             ((um, v, True), (u1, v1, tick1))):
                    if part[1][0] - part[0][0] > _FILL_GAP + 1e-9:
                        out += _fill_stretch(part[0], part[1], place, t,
                                             value_at, depth + 1)
                return out
    return best[1] if best is not None else []


def _roundest(v0, v1, near):
    """The roundest number in [*v0*, *v1*] (a multiple of the largest
    1-2-5 step that has one there), the one nearest *near*; None for an
    empty interval."""
    span = v1 - v0
    if not (math.isfinite(span) and span > 0):
        return None
    top = math.floor(math.log10(span)) + 1
    for exp in range(top, top - 3, -1):
        for m in (5.0, 2.0, 1.0):
            s = m * 10.0 ** exp
            k_lo, k_hi = math.ceil(v0 / s), math.floor(v1 / s)
            if k_lo <= k_hi:
                k = min(max(round(near / s), k_lo), k_hi)
                return float("%.12g" % (k * s))
    return None


def _finished(axis, tics, vmin, vmax):
    """Checked, ordered and labelled: each position on the range with f
    taking its value there, positions strictly rising, no value twice;
    labels with the digits their values need (round values: few), in one
    notation for the whole axis."""
    a, b = axis.lo, axis.hi
    slack = 1e-12 * (b - a)
    kept = []
    for y, v in sorted(tics):
        if not (math.isfinite(y) and math.isfinite(v)):
            continue
        if y < a - slack or y > b + slack:
            continue
        y = min(max(y, a), b)
        if not _matches(axis, y, v, vmin, vmax):
            continue
        if kept and (y <= kept[-1][0] or any(v == w for _, w in kept)):
            continue
        kept.append((y, v))
    exponent = any(v != 0 and not (_EXP_LOW <= abs(v) < _EXP_HIGH)
                   for _, v in kept)
    out, seen = [], set()
    for y, v in kept:
        label = _label(v, exponent)
        if label not in seen:
            seen.add(label)
            out.append((y, label))
    return out


def _label(value, exponent):
    """*value* (a round number) as a tick label: up to 12 significant
    digits, no trailing zeros; with *exponent* as `8e5`, `1.4e6`, `1e-5`."""
    if value == 0:
        return "0"
    if not exponent:
        text = "%.12g" % value
        if "e" not in text:
            return text
    mant, exp = ("%.11e" % value).split("e")
    mant = mant.rstrip("0").rstrip(".")
    return "%se%d" % (mant, int(exp))


# --------------------------------------------------------------------------- #
# The y range gnuplot shows
# --------------------------------------------------------------------------- #
def y_extent(curves, x_lo=None, x_hi=None, logx=False, logy=False):
    """The lowest and highest y gnuplot autoscales y over, or None.

    *curves*: per plotted element ``(xs, ys, to_zero)`` — the x and y of
    the points gnuplot reads, and whether the style counts y = 0 in
    (impulses, ``filledcurves x1``). Points count with *x_lo* <= x <= *x_hi*
    (the x range of the plot; None = all); on a log x axis only x > 0, on a
    log y axis only y > 0."""
    lo_all, hi_all = math.inf, -math.inf
    for xs, ys, to_zero in curves:
        x = np.asarray(xs, dtype=float)
        y = np.asarray(ys, dtype=float)
        keep = np.isfinite(x) & np.isfinite(y)
        if x_lo is not None and x_hi is not None:
            a, b = min(x_lo, x_hi), max(x_lo, x_hi)
            keep &= (x >= a) & (x <= b)
        if logx:
            keep &= x > 0
        sel = y[keep]
        if to_zero and sel.size:
            sel = np.append(sel, 0.0)
        if logy:
            sel = sel[sel > 0]
        if sel.size:
            lo_all = min(lo_all, float(sel.min()))
            hi_all = max(hi_all, float(sel.max()))
    if lo_all > hi_all:
        return None
    return lo_all, hi_all
