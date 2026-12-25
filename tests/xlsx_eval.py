"""A small Excel formula evaluator — a TEST helper for the formula workbook
of ``plotspe.core.xlsx_export`` (A007); it does not belong to the program.

Supports what the export uses and nothing more: numbers, text, cell
references (``A5``, ``$A$5``, ``Sheet!A5``, ranges ``A2:A9``), defined names,
the operators ``+ - * / ^ &`` and comparisons, unary minus, parentheses and
the functions IF, AND, ISNUMBER, EXP, LN, MAX, MIN, INT, SQRT, SUMIFS,
COUNT. A date/time cell (``datetime``, A008) is the number Excel stores:
serial days since 1899-12-30. Excel's rules where they matter here: unary minus binds tighter than
``^``; IF evaluates only the chosen branch; text compares case-insensitively
and above any number; arithmetic on text gives #VALUE!; an empty cell is 0.
An error value is raised as :class:`XlError`. A function or a name the
helper does not know raises too — so a workbook that uses more than the
documented set fails its test instead of being half evaluated.

Tokens come from ``openpyxl.formula.Tokenizer``."""
import math
import re
from datetime import datetime

from openpyxl.formula import Tokenizer
from openpyxl.utils.datetime import to_excel
from openpyxl.utils.cell import get_column_letter, range_boundaries


class XlError(Exception):
    """An Excel error value (#DIV/0!, #NUM!, #VALUE!, #NAME?, #REF!)."""


_BINARY = {"=": 1, "<>": 1, "<": 1, ">": 1, "<=": 1, ">=": 1,
           "&": 2, "+": 3, "-": 3, "*": 4, "/": 4, "^": 5}


class Range:
    def __init__(self, values):
        self.values = values


def _num(v):
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, datetime):
        return float(to_excel(v))          # Excel's serial date/time number
    raise XlError("#VALUE!")


def _text(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        f = float(v)
        return str(int(f)) if f.is_integer() else repr(f)
    return str(v)


def _rank(v):
    if isinstance(v, bool):
        return 2
    if isinstance(v, str):
        return 1
    return 0


def _compare(op, a, b):
    if a is None:
        a = "" if isinstance(b, str) else 0.0
    if b is None:
        b = "" if isinstance(a, str) else 0.0
    ra, rb = _rank(a), _rank(b)
    if ra != rb:
        key_a, key_b = ra, rb
    elif ra == 1:
        key_a, key_b = a.lower(), b.lower()
    else:
        key_a, key_b = _num(a), _num(b)
    return {"=": key_a == key_b, "<>": key_a != key_b, "<": key_a < key_b,
            ">": key_a > key_b, "<=": key_a <= key_b,
            ">=": key_a >= key_b}[op]


def _truth(v):
    if isinstance(v, str):
        raise XlError("#VALUE!")
    return _num(v) != 0.0


_CRITERION = re.compile(r"^(>=|<=|<>|>|<|=)?(.*)$")


def _matches(value, criterion):
    op, rest = _CRITERION.match(_text(criterion)).groups()
    op = op or "="
    try:
        target = float(rest)
    except ValueError:
        return isinstance(value, str) and _compare(op, value, rest)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    return _compare(op, float(value), target)


class Evaluator:
    """Evaluate the formulas of an openpyxl workbook (loaded with formulas,
    i.e. ``data_only=False``). Results are cached; build a new evaluator
    after changing a cell."""

    def __init__(self, wb):
        self.wb = wb
        self.names = {name: dn.attr_text for name, dn in wb.defined_names.items()}
        self.cache = {}
        self.functions_used = set()

    # ----------------------------------------------------------------- cells
    def value(self, sheet, addr):
        key = (sheet, addr.replace("$", "").upper())
        if key in self.cache:
            value = self.cache[key]
            if isinstance(value, XlError):
                raise value
            return value
        raw = self.wb[sheet][key[1]].value
        try:
            if isinstance(raw, str) and raw.startswith("="):
                value = self.formula(sheet, raw)
            else:
                value = raw
        except XlError as exc:
            self.cache[key] = exc
            raise
        self.cache[key] = value
        return value

    def name(self, name):
        """The value of a defined name (a single cell or a Range)."""
        return self._ref(None, name)

    def _ref(self, sheet, text):
        if "!" in text:
            sheet, text = text.rsplit("!", 1)
            sheet = sheet.strip("'")
        elif text in self.names:
            return self._ref(None, self.names[text])
        elif re.fullmatch(r"\$?[A-Za-z]{1,3}\$?\d+(:\$?[A-Za-z]{1,3}\$?\d+)?", text) is None:
            raise XlError("#NAME? (%s)" % text)
        if sheet is None or sheet not in self.wb.sheetnames:
            raise XlError("#REF! (%s)" % text)
        if ":" in text:
            min_col, min_row, max_col, max_row = range_boundaries(text.replace("$", ""))
            values = []
            for r in range(min_row, max_row + 1):
                for c in range(min_col, max_col + 1):
                    values.append(self.value(sheet, "%s%d" % (get_column_letter(c), r)))
            return Range(values)
        return self.value(sheet, text)

    # --------------------------------------------------------------- parsing
    def formula(self, sheet, text):
        items = [t for t in Tokenizer(text).items if t.type != "WHITE-SPACE"]
        self._items, self._pos = items, 0
        node = self._expr(0)
        if self._pos != len(items):
            raise ValueError("unparsed rest in %r" % text)
        value = self._eval(sheet, node)
        if isinstance(value, Range):
            raise XlError("#VALUE! (range as a value)")
        return value

    def _peek(self):
        return self._items[self._pos] if self._pos < len(self._items) else None

    def _next(self):
        tok = self._items[self._pos]
        self._pos += 1
        return tok

    def _expr(self, min_prec):
        left = self._unary()
        while True:
            tok = self._peek()
            if tok is None or tok.type != "OPERATOR-INFIX":
                return left
            prec = _BINARY[tok.value]
            if prec < min_prec:
                return left
            self._next()
            right = self._expr(prec + 1)          # left-associative
            left = ("bin", tok.value, left, right)

    def _unary(self):
        tok = self._peek()
        if tok is not None and tok.type == "OPERATOR-PREFIX":
            self._next()
            operand = self._unary()
            return ("neg", operand) if tok.value == "-" else operand
        return self._primary()

    def _primary(self):
        tok = self._next()
        if tok.type == "OPERAND":
            if tok.subtype == "NUMBER":
                return ("lit", float(tok.value))
            if tok.subtype == "TEXT":
                return ("lit", tok.value[1:-1].replace('""', '"'))
            if tok.subtype == "LOGICAL":
                return ("lit", tok.value.upper() == "TRUE")
            if tok.subtype == "RANGE":
                return ("ref", tok.value)
            raise XlError(tok.value)
        if tok.type == "FUNC" and tok.subtype == "OPEN":
            name = tok.value[:-1].upper()
            args = []
            if self._peek().type == "FUNC" and self._peek().subtype == "CLOSE":
                self._next()
                return ("fn", name, args)
            while True:
                args.append(self._expr(0))
                sep = self._next()
                if sep.type == "FUNC" and sep.subtype == "CLOSE":
                    return ("fn", name, args)
                if sep.type != "SEP":
                    raise ValueError("unexpected %r" % sep.value)
        if tok.type == "PAREN" and tok.subtype == "OPEN":
            node = self._expr(0)
            close = self._next()
            if close.type != "PAREN":
                raise ValueError("missing )")
            return node
        raise ValueError("unexpected token %r" % tok.value)

    # ------------------------------------------------------------ evaluation
    def _eval(self, sheet, node):
        kind = node[0]
        if kind == "lit":
            return node[1]
        if kind == "ref":
            return self._ref(sheet, node[1])
        if kind == "neg":
            return -_num(self._scalar(sheet, node[1]))
        if kind == "bin":
            op = node[1]
            a = self._scalar(sheet, node[2])
            b = self._scalar(sheet, node[3])
            if op == "&":
                return _text(a) + _text(b)
            if op in ("=", "<>", "<", ">", "<=", ">="):
                return _compare(op, a, b)
            x, y = _num(a), _num(b)
            if op == "+":
                return x + y
            if op == "-":
                return x - y
            if op == "*":
                return x * y
            if op == "/":
                if y == 0.0:
                    raise XlError("#DIV/0!")
                return x / y
            if op == "^":
                try:
                    result = x ** y
                except (OverflowError, ZeroDivisionError):
                    raise XlError("#NUM!")
                if isinstance(result, complex):
                    raise XlError("#NUM!")
                return result
        if kind == "fn":
            return self._call(sheet, node[1], node[2])
        raise ValueError(node)

    def _scalar(self, sheet, node):
        value = self._eval(sheet, node)
        if isinstance(value, Range):
            if len(value.values) != 1:
                raise XlError("#VALUE! (range in a scalar context)")
            return value.values[0]
        return value

    def _call(self, sheet, name, args):
        self.functions_used.add(name)
        ev = lambda node: self._scalar(sheet, node)  # noqa: E731
        if name == "IF":
            if _truth(ev(args[0])):
                return ev(args[1])
            return ev(args[2]) if len(args) > 2 else False
        if name == "AND":
            return all([_truth(ev(a)) for a in args])
        if name == "ISNUMBER":
            v = ev(args[0])
            return isinstance(v, (int, float, datetime)) and not isinstance(v, bool)
        if name == "EXP":
            try:
                return math.exp(_num(ev(args[0])))
            except OverflowError:
                raise XlError("#NUM!")
        if name == "LN":
            x = _num(ev(args[0]))
            if x <= 0:
                raise XlError("#NUM!")
            return math.log(x)
        if name == "SQRT":
            x = _num(ev(args[0]))
            if x < 0:
                raise XlError("#NUM!")
            return math.sqrt(x)
        if name == "INT":
            return float(math.floor(_num(ev(args[0]))))
        if name in ("MAX", "MIN"):
            values = [_num(ev(a)) for a in args]
            return max(values) if name == "MAX" else min(values)
        if name == "COUNT":
            rng = self._eval(sheet, args[0])
            values = rng.values if isinstance(rng, Range) else [rng]
            return float(sum(1 for v in values
                             if isinstance(v, (int, float)) and not isinstance(v, bool)))
        if name == "SUMIFS":
            total = self._eval(sheet, args[0])
            pairs = [(self._eval(sheet, args[i]), ev(args[i + 1]))
                     for i in range(1, len(args), 2)]
            result = 0.0
            for k, v in enumerate(total.values):
                if all(_matches(rng.values[k], crit) for rng, crit in pairs):
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        result += float(v)
            return result
        raise XlError("#NAME? (function %s)" % name)

    # ------------------------------------------------------------- helpers
    def all_formula_cells(self):
        """``(sheet, address, formula)`` of every formula cell."""
        for ws in self.wb.worksheets:
            for row in ws.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        yield ws.title, cell.coordinate, cell.value

    def column(self, sheet, col, first, last):
        return [self.value(sheet, "%s%d" % (col, r)) for r in range(first, last + 1)]
