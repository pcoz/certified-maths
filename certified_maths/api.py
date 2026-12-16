"""api: the interface: plain functions that answer a developer's questions, each with a Result.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Untrusted: a front end.  Each function reads its question, writes it as a declaration in the core's form, finds an
answer with the existing solvers or with the core's own search, and hands the answer to the contract
(servants.check), which has the core check it.  A Result reports only what the core accepted.  Nothing here makes
a verdict, and certify.py is not changed by this file.

Two pieces of work are done here and not in the core.
- Units that the core's table does not hold, such as currencies, are carried as labels.  An amount's unit is split
  into the part the table holds, which the core checks and converts, and labels, which this file tracks.  Two
  amounts with the same labels compare as numbers; different labels are refused.  Labels are never converted.
- The sentences of a Result.  Each is written from the core's verdict in plain words.

The functions
- evaluate(expression, values=None, unit=None)
- compare(left, relation, right, values=None)
- maximise(objective, constraints, values=None, solver="auto") and minimise(...)
- impossible(constraints, values=None, solver="auto")
- worst_case(expression, ranges, fixed=None, sense="least", unit=None)
- check_optimum(objective, constraints, point, dual, sense="max", values=None)
- check_impossible(constraints, multipliers, values=None)
"""
from __future__ import annotations

import decimal
import platform
import re
from fractions import Fraction

from . import certify as C
from . import linear as L
from . import servant_highs, servant_lp
from . import servants as S
from . import text as T

__all__ = ["Result", "evaluate", "compare", "maximise", "minimise", "impossible", "worst_case", "check_optimum",
           "check_impossible"]

NAME = "interface"
VERSION = "2.0; CPython %s" % platform.python_version()
_DIMS = ("m", "kg", "s", "A", "K", "mol", "cd")
_ZERO = (0,) * 7
_LOW_RELS = {"<=", ">=", "<", ">", "=="}
_OPS = {"+", "-", "*", "/", "neg", "pow", "min", "max", "abs", "sqrt"}
_MAX_DECIMALS = 12
_SIG = 12


# ---------------------------------------------------------------- the Result

class Result:
    """The answer to one question.

    answer    the value, True or False, or None where there is no answer
    known     "exactly", "within" (the true value lies in interval), "not known" or "refused"
    interval  the two ends (lo, hi), where known is "within" or where a comparison could not be decided
    where     for a best value or a worst case, the point at which it occurs, as {name: value}
    evidence  the figures that support the answer, in the form check_optimum or check_impossible accepts
    why       one or two plain sentences: what was established, what failed, or what would settle it
    record    the full record of the check, as the package's contract makes it
    unit      the unit of answer and interval, or None
    """
    __slots__ = ("answer", "known", "interval", "where", "evidence", "why", "record", "unit")

    def __init__(self, answer=None, known="refused", interval=None, where=None, evidence=None, why="", record=None,
                 unit=None):
        self.answer, self.known, self.interval, self.where = answer, known, interval, where
        self.evidence, self.why, self.record, self.unit = evidence, why, record, unit

    def __repr__(self):
        parts = ["answer=%s" % (_show(self.answer) if isinstance(self.answer, Fraction) else repr(self.answer)),
                 "known=%r" % self.known]
        if self.unit:
            parts.append("unit=%r" % self.unit)
        if self.interval is not None:
            parts.append("interval=(%s, %s)" % (_show_end(self.interval[0], False), _show_end(self.interval[1], True)))
        if self.where:
            parts.append("where={%s}" % ", ".join("%r: %s" % (k, _show(v)) for k, v in self.where.items()))
        return "Result(%s,\n       why=%r)" % (", ".join(parts), self.why)

    def to_dict(self):
        """Every field, with each fraction written as text ("7/12"), so that the dict can be written as JSON."""
        return {k: _plain(getattr(self, k)) for k in self.__slots__}


def _plain(x):
    if isinstance(x, bool) or x is None or isinstance(x, (int, str, float)):
        return x
    if isinstance(x, Fraction):
        return T.rational_text(x)
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return str(x)


class _Fault(Exception):
    """The question cannot be answered as asked: the sentence, and what goes into the record."""

    def __init__(self, why, record=None):
        super().__init__(why)
        self.why, self.record = why, record or {}


class _NotKnown(Exception):
    def __init__(self, why, record=None, interval=None, unit=None):
        super().__init__(why)
        self.why, self.record, self.interval, self.unit = why, record or {}, interval, unit


def _refused(why, record=None):
    return Result(None, "refused", why=why, record=record or {})


def _guard(fn):
    """Faults in reading or answering a question become a Result; nothing else is caught."""
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except T.TextError as ex:
            return _refused(ex.sentence, {"fault": ex.fault, "position": ex.position})
        except _Fault as ex:
            return _refused(ex.why, ex.record)
        except _NotKnown as ex:
            return Result(None, "not known", interval=ex.interval, why=ex.why, record=ex.record, unit=ex.unit)
    run.__name__, run.__doc__, run.__qualname__ = fn.__name__, fn.__doc__, fn.__qualname__
    return run


# ---------------------------------------------------------------- numbers in sentences

def _decimal(q, places):
    n = q.numerator * 10 ** places // q.denominator
    sign = "-" if n < 0 else ""
    digits = str(abs(n)).rjust(places + 1, "0")
    whole, frac = digits[:-places] if places else digits, digits[-places:] if places else ""
    frac = frac.rstrip("0")
    return sign + whole + ("." + frac if frac else "")


def _places(q):
    """The number of decimal places that q needs, or None when its decimal does not end."""
    d, twos, fives = q.denominator, 0, 0
    while d % 2 == 0:
        d, twos = d // 2, twos + 1
    while d % 5 == 0:
        d, fives = d // 5, fives + 1
    return max(twos, fives) if d == 1 else None


def _show(q):
    """A number as a reader writes it: 7, 2.75, -0.5, or 7/12 when its decimal would not end."""
    q = Fraction(q)
    if q.denominator == 1:
        return str(q.numerator)
    k = _places(q)
    if k is not None and k <= _MAX_DECIMALS:
        return _decimal(q, k)
    return "%d/%d" % (q.numerator, q.denominator)


def _show_end(q, up):
    """An end of an interval: exact when it is short, else rounded outwards to 12 significant figures."""
    q = Fraction(q)
    k = _places(q)
    if (k is not None and k <= _MAX_DECIMALS) or q.denominator <= 1000:
        return _show(q)
    if q == 0:
        return "0"
    a = abs(q)
    e = len(str(a.numerator)) - len(str(a.denominator))
    while Fraction(10) ** e > a:
        e -= 1
    while Fraction(10) ** (e + 1) <= a:
        e += 1
    places = max(_SIG - 1 - e, 0)
    scaled = q * 10 ** places
    n = -((-scaled.numerator) // scaled.denominator) if up else scaled.numerator // scaled.denominator
    return _decimal(Fraction(n, 10 ** places), places)


def _amount(q, unit, up=None):
    s = _show(q) if up is None else _show_end(q, up)
    return "%s %s" % (s, unit) if unit else s


def _and(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _at(point, units=None):
    units = units or {}
    return _and("%s = %s" % (k, _amount(v, units.get(k))) for k, v in point.items())


# ---------------------------------------------------------------- units

class _Unit:
    """A unit as written, split into the part the core's table holds and labels."""
    __slots__ = ("text", "si", "labels", "dims", "fac")

    def __init__(self, text):
        self.text = text if text not in (None, "", "1") else None
        if self.text is None:
            self.si, self.labels, self.dims, self.fac = "1", (), _ZERO, Fraction(1)
            return
        if not isinstance(text, str) or not T._UNIT.fullmatch(text):
            raise _Fault('The unit "%s" cannot be read; a unit is a name, or names joined by "*" and "/", such as '
                         'kg or m/s^2.' % (text,))
        si, labels, sign = [], {}, 1
        for sep, name, power in re.findall(r"([*/]?)([A-Za-z_]\w*)(?:\^(-?\d+))?", text):
            if sep == "/":
                sign = -1
            k = sign * int(power or 1)
            try:
                C.unit(name)
                si.append("%s^%d" % (name, k))
            except C.Refused:
                labels[name] = labels.get(name, 0) + k
        self.si = "*".join(si) or "1"
        self.labels = tuple(sorted((n, k) for n, k in labels.items() if k))
        self.fac, self.dims = C.unit(self.si)


class _UV:
    """The unit of a value during the check of units: dimensions, labels, text, and whether it is the literal 0."""
    __slots__ = ("dims", "labels", "text", "poly")

    def __init__(self, dims=_ZERO, labels=(), text=None, poly=False):
        self.dims, self.labels, self.poly = tuple(dims), tuple(labels), poly
        self.text = text if (self.dims != _ZERO or self.labels) else None

    @property
    def key(self):
        return self.dims, self.labels

    @classmethod
    def of(cls, u):
        return cls(u.dims, u.labels, u.text)


class _Clash(Exception):
    def __init__(self, a, b):
        super().__init__("units")
        self.a, self.b = a, b


class _OddRoot(Exception):
    def __init__(self, text):
        super().__init__("root")
        self.text = text


def _merge(a, b, sign):
    out = dict(a)
    for n, k in b:
        out[n] = out.get(n, 0) + sign * k
    return tuple(sorted((n, k) for n, k in out.items() if k))


def _wrap(t):
    return "(%s)" % t if t and ("*" in t or "/" in t) else t


class _UnitAlg:
    """The check of units over an expression, for the evaluator of the core's form (certify.ev)."""

    def const(self, q):
        return _UV(poly=(q == 0))

    def _same(self, a, b):
        if a.poly:
            return b
        if b.poly or a.key == b.key:
            return a
        raise _Clash(a, b)

    add = sub = min = max = _same

    def neg(self, a):
        return a

    abs = neg

    def mul(self, a, b):
        if a.poly or b.poly:
            return _UV(poly=True)
        text = "*".join(t for t in (a.text, b.text) if t)
        return _UV(tuple(x + y for x, y in zip(a.dims, b.dims)), _merge(a.labels, b.labels, 1), text or None)

    def div(self, a, b):
        if a.poly:
            return _UV(poly=True)
        text = ("%s/%s" % (a.text or "1", _wrap(b.text))) if b.text else a.text
        return _UV(tuple(x - y for x, y in zip(a.dims, b.dims)), _merge(a.labels, b.labels, -1), text)

    def pow(self, a, n):
        if a.poly:
            return a
        return _UV(tuple(x * n for x in a.dims), tuple((k, v * n) for k, v in a.labels if v * n),
                   "%s^%d" % (_wrap(a.text), n) if a.text else None)

    def sqrt(self, a):
        if a.poly or (a.dims == _ZERO and not a.labels):
            return a
        if any(x % 2 for x in a.dims) or any(v % 2 for _, v in a.labels):
            raise _OddRoot(a.text)
        return _UV(tuple(x // 2 for x in a.dims), tuple((k, v // 2) for k, v in a.labels), "sqrt(%s)" % a.text)


def _units_text(dims, labels):
    parts = ["%s^%d" % (n, e) if e != 1 else n for n, e in zip(_DIMS, dims) if e]
    parts += ["%s^%d" % (n, e) if e != 1 else n for n, e in labels]
    return "*".join(parts) or None


def _clash_sentence(ex, tail, side=False):
    a, b = ex.a, ex.b
    if a.text is None or b.text is None:
        u = a.text or b.text
        if side:
            return "One side has the unit %s and the other has no unit, %s." % (u, tail)
        return "One part has the unit %s and another has no unit, %s." % (u, tail)
    if a.dims != b.dims:
        return "The units %s and %s measure different things, %s." % (a.text, b.text, tail)
    return "The units %s and %s are different, and the package does not convert between them, %s." % (
        a.text, b.text, tail)


# ---------------------------------------------------------------- reading values and expressions

class _Val:
    """A value given for a name: lo and hi (equal for a single value) in the unit written."""
    __slots__ = ("lo", "hi", "unit")

    def __init__(self, lo, hi, unit):
        self.lo, self.hi, self.unit = lo, hi, unit

    @property
    def point(self):
        return self.lo == self.hi


def _looks_like_unit(x):
    if not isinstance(x, str):
        return False
    try:
        T.parse_number(x)
        return False
    except T.TextError:
        return bool(T._UNIT.fullmatch(x.strip()))


def _value(name, v):
    """A value for a name: a number, an amount ("1200 GBP" or ("1200", "GBP")), or a range ((lo, hi) or
    (lo, hi, unit))."""
    if isinstance(v, (tuple, list)):
        if len(v) == 2 and _looks_like_unit(v[1]):
            q = T.parse_number(v[0], name)
            return _Val(q, q, _Unit(v[1].strip()))
        if len(v) in (2, 3):
            lo, hi = T.parse_number(v[0], name), T.parse_number(v[1], name)
            unit = _Unit(v[2].strip() if len(v) == 3 and isinstance(v[2], str) else None)
            if len(v) == 3 and not isinstance(v[2], str):
                raise _Fault("The unit of the range given for %s is not text." % name)
            if lo > hi:
                raise _Fault("The range given for %s runs from %s down to %s; its first end must not be above its "
                             "second." % (name, _show(lo), _show(hi)))
            return _Val(lo, hi, unit)
        raise _Fault("The value given for %s has %d parts; a range has two ends and may have a unit after them."
                     % (name, len(v)))
    if isinstance(v, str):
        form = T.parse_expression(v)
        if isinstance(form, tuple):
            q = Fraction(form[0])
            return _Val(q, q, _Unit(form[1]))
        if isinstance(form, str) and not T._NAME.fullmatch(form):
            q = Fraction(form)
            return _Val(q, q, _Unit(None))
        raise _Fault('The value given for %s, "%s", is not a number or an amount.' % (name, v.strip()))
    q = T.parse_number(v, name)
    return _Val(q, q, _Unit(None))


def _read_values(values, what="values"):
    if values is None:
        return {}
    if not isinstance(values, dict):
        raise _Fault("The %s are given as %s; they are a dict from each name to its value." % (
            what, type(values).__name__))
    out = {}
    for k, v in values.items():
        if not isinstance(k, str) or not T._NAME.fullmatch(k):
            raise _Fault("The name %r in the %s is not a name; a name is letters, digits and underscores, beginning "
                         "with a letter or an underscore." % (k, what))
        out[k] = _value(k, v)
    return out


def _norm(form):
    """The structured form checked and written in the package's own way."""
    if isinstance(form, bool):
        raise _Fault("The structured form holds %r, which is not a number." % form)
    if isinstance(form, float):
        raise T._float_error(form)
    if isinstance(form, (int, Fraction, decimal.Decimal)):
        return T.rational_text(T.parse_number(form))
    if isinstance(form, str):
        return T.parse_expression(form)
    if isinstance(form, tuple):
        if len(form) == 2 and _looks_like_unit(form[1]):
            return (T.rational_text(T.parse_number(form[0])), form[1].strip())
        raise _Fault("The structured form holds %r; an amount in it is the pair (value, unit)." % (form,))
    if isinstance(form, list) and form:
        op = form[0]
        if not isinstance(op, str) or op not in _OPS:
            raise _Fault('The structured form names the operation "%s", which is not one of %s.' % (
                op, " ".join(sorted(_OPS))))
        if op == "pow":
            if len(form) != 3 or isinstance(form[2], bool) or not (
                    isinstance(form[2], int) or (isinstance(form[2], str) and re.fullmatch(r"-?\d+", form[2]))):
                raise _Fault("The structured form has a power that is not a whole number: %r." % (form,))
            return ["pow", _norm(form[1]), int(form[2])]
        return [op] + [_norm(a) for a in form[1:]]
    raise _Fault("The structured form holds %r, which is not a number, a name, an amount or an operation." % (form,))


def _names(form, out=None):
    out = [] if out is None else out
    if isinstance(form, list):
        for a in (form[1:2] if form[0] == "pow" else form[1:]):
            _names(a, out)
    elif isinstance(form, str) and T._NAME.fullmatch(form) and form not in out:
        out.append(form)
    return out


def _is_literal(form):
    return isinstance(form, tuple) or (isinstance(form, str) and not T._NAME.fullmatch(form))


class _Side:
    """One side of a question: an expression, or an amount or a range given as a tuple."""
    __slots__ = ("text", "form", "val", "lifted", "literal", "tuple")

    def __init__(self, x, what="the expression"):
        self.val, self.tuple = None, isinstance(x, tuple)
        if self.tuple:
            self.val = _value(what, x)
            self.form = None
            u = self.val.unit.text
            self.text = (_amount(self.val.lo, u) if self.val.point else
                         "the range from %s to %s" % (_amount(self.val.lo, u), _amount(self.val.hi, u)))
            self.literal = self.val.point
        elif isinstance(x, str):
            self.form = T.parse_expression(x)
            self.text = " ".join(x.split())
            self.literal = _is_literal(self.form)
        else:
            self.form = _norm(x)
            self.text = T.to_text(self.form)
            self.literal = _is_literal(self.form)
        self.lifted = None


class _Prep:
    """A declaration in the core's form, built up from the values and amounts of a question."""

    def __init__(self, vals):
        self.vals = vals
        self.quantities, self.held, self.world, self.uenv = {}, {}, {}, {}
        self.definitions, self.leaves = [], []
        self.n = 0

    def add(self, name, val):
        self.quantities[name] = val.unit.si
        self.uenv[name] = _UV.of(val.unit)
        if val.point:
            self.held[name] = T.rational_text(val.lo)
        else:
            self.world[name] = [T.rational_text(val.lo), T.rational_text(val.hi)]

    def use(self, names):
        for n in names:
            if n not in self.quantities:
                self.add(n, self.vals[n])

    def lift(self, form, leaves):
        """The form with each amount replaced by a new name held at its value; units of the leaves collected."""
        if isinstance(form, tuple):
            self.n += 1
            name = "@a%d" % self.n
            u = _Unit(form[1])
            q = Fraction(form[0])
            self.add(name, _Val(q, q, u))
            leaves.append(u)
            return name
        if isinstance(form, list):
            if form[0] == "pow":
                return ["pow", self.lift(form[1], leaves), form[2]]
            return [form[0]] + [self.lift(a, leaves) for a in form[1:]]
        if isinstance(form, str) and T._NAME.fullmatch(form) and form in self.vals:
            leaves.append(self.vals[form].unit)
        return form

    def side(self, s, leaves):
        if s.tuple:
            self.n += 1
            name = "@s%d" % self.n
            self.add(name, s.val)
            leaves.append(s.val.unit)
            s.lifted = name
        else:
            s.lifted = self.lift(s.form, leaves)
        return s.lifted

    def units(self, form):
        return C.ev(form, self.uenv, _UnitAlg())

    def define(self, name, form, si):
        self.definitions.append({"name": name, "expr": form, "unit": si})

    def decl(self):
        return {"quantities": dict(self.quantities), "definitions": list(self.definitions)}


def _result_unit(uv, leaves, asked):
    """The unit an answer is given in: the one asked for, else the first unit written with the answer's
    dimensions and labels, else one built from them."""
    if asked is not None:
        u = _Unit(asked)
        if not uv.poly and (u.dims, u.labels) != uv.key:
            raise _Fault("The answer is in %s and cannot be given in %s." % (uv.text or "no unit", u.text or "no unit"))
        return u.si, u.text
    if uv.poly:
        return "1", None
    for u in leaves:
        if (u.dims, u.labels) == uv.key:
            return u.si, u.text
    return _units_text(uv.dims, ()) or "1", _units_text(uv.dims, uv.labels)


# ---------------------------------------------------------------- the core's value of a target, through the contract

_DOMAIN = (("division", "it divides by zero", "it may divide by zero"),
           ("negative power of zero", "it raises zero to a negative power", "it may raise zero to a negative power"),
           ("square root", "it takes the square root of a negative number",
            "it may take the square root of a negative number"))


def _domain(msg, may=False):
    for key, now, maybe in _DOMAIN:
        if key in msg:
            return maybe if may else now
    return "it may leave the values where it is defined" if may else "it leaves the values where it is defined"


def _proposal(kind, claim, standing, cert):
    return {"servant": NAME, "version": VERSION, "kind": kind, "claim": claim, "claimed_standing": standing,
            "certificate_object": cert}


def _checked(question, proposal):
    out = S.check(question, proposal)
    return out, {"question": question, "proposal": proposal, "outcome": out,
                 "binding": S.binding_record(1, question, proposal, out)}


class _Value:
    """The core's checked value of one target: lo == hi for an exact value."""
    __slots__ = ("lo", "hi", "kind", "record", "inner")

    def __init__(self, lo, hi, kind, record, inner=None):
        """inner: two values between which every value was shown to be taken, the ends apart, or None."""
        self.lo, self.hi, self.kind, self.record, self.inner = lo, hi, kind, record, inner

    @property
    def exact(self):
        return self.kind == "exact"

    @property
    def reached(self):
        """Whether both ends are values that the side takes, and not only an interval that holds them."""
        return self.inner == (self.lo, self.hi)

    def takes_both(self, op):
        """Whether some value was shown to stand in the relation to 0, and some other value not to."""
        if self.inner is None or self.inner[0] >= self.inner[1]:
            return False
        a, b = self.inner
        if op in ("==", "!="):
            return a <= 0 <= b
        return len({{">": x > 0, ">=": x >= 0, "<": x < 0, "<=": x <= 0}[op] for x in (a, b)}) == 2


def _ends(bound):
    if isinstance(bound, list):
        return Fraction(bound[0]), Fraction(bound[1])
    q = C.parse_q(bound)
    return q, q


def _enclose(prep, decl, target, world):
    """The core's interval arithmetic over the whole of each range, checked by the core as a bound."""
    D = C.compile_decl(decl)
    A = C.IvAlg(True)
    box = D.box(prep.held, world)
    iv = C.ev(target, D.env(A, D.held_si(prep.held), box), A)
    fac = D.target_unit(target)[0]
    if fac != 1:
        iv = C.iv_div(iv, C.iv_q(fac, True))
    claim = [C.q2s(iv.lo), C.q2s(iv.hi)]
    q = {"form": "bound", "unknowns": [{"name": target, "over": "range"}], "held": prep.held, "laws": decl,
         "world": world}
    out, rec = _checked(q, _proposal("bound", claim, "MEASURED",
                                     {"cover": {"pieces": [{"box": {v: list(e) for v, e in world.items()}}]}}))
    if out["verdict"] != "accepted":
        raise _Fault("The value cannot be worked out.", rec)
    return _ends(out["bound"]) + (rec,)


def _uses(form, names, out):
    if isinstance(form, list):
        for a in (form[1:2] if form[0] == "pow" else form[1:]):
            _uses(a, names, out)
    elif isinstance(form, str) and form in names:
        out.add(form)
    return out


def _place(r):
    """The evidence for an extreme found by the core: the point at which it lies, where that was shown."""
    return {"at": r["detail"]["argmin"]} if r["detail"]["placed"] else {}


def _core_value(prep, target):
    """The checked value or range of a defined target.  Only the ranges of the names the target uses are part of
    its question."""
    decl = prep.decl()
    expr = next(d["expr"] for d in prep.definitions if d["name"] == target)
    world = {k: v for k, v in prep.world.items() if k in _uses(expr, prep.world, set())}
    if not world:
        try:
            v = C.value_of(decl, target, prep.held)
        except C.NotRational:
            lo, hi, rec = _enclose(prep, decl, target, {})
            return _Value(lo, hi, "irrational", rec)
        q = {"form": "value", "unknowns": [{"name": target}], "held": prep.held, "laws": decl}
        out, rec = _checked(q, _proposal("value", C.q2s(v), "EXACT", {}))
        if out["verdict"] != "accepted":
            raise _Fault("The value cannot be worked out.", rec)
        return _Value(v, v, "exact", rec)
    ends, inner, recs = [], [], {}
    for sense in ("min", "max"):
        r = C.extremum(decl, target, prep.held, world, sense)
        if r["verdict"] != "accepted":
            recs[sense] = {"core": r}
            break
        q = {"form": "value", "unknowns": [{"name": target, "over": sense}], "held": prep.held, "laws": decl,
             "world": world}
        out, rec = _checked(q, _proposal("value", r["bound"], r["standing"], _place(r)))
        recs[sense] = rec
        if out["verdict"] != "accepted":
            break
        lo, hi = _ends(out["bound"])
        ends.append(lo if sense == "min" else hi)
        inner.append(hi if sense == "min" else lo)       # the least value is at most this, the greatest at least this
    if len(ends) == 2:
        return _Value(ends[0], ends[1], "range", {"least": recs["min"], "greatest": recs["max"]}, tuple(inner))
    lo, hi, rec = _enclose(prep, decl, target, world)
    return _Value(lo, hi, "range", {"enclosure": rec, "search": recs})


def _value_of(prep, target, text):
    """_core_value, with a fault of the arithmetic written as a sentence about the text."""
    try:
        return _core_value(prep, target)
    except C.Domain as ex:
        if prep.world:
            raise _NotKnown("The value of %s is not known: within the ranges given %s. Narrower ranges would settle "
                            "it." % (text, _domain(str(ex), may=True)), {"fault": str(ex)})
        raise _Fault("The value of %s cannot be worked out: %s." % (text, _domain(str(ex))), {"fault": str(ex)})
    except C.Refused as ex:
        raise _Fault("The value of %s cannot be worked out: %s." % (text, ex.detail or ex.checked),
                     {"refusal": ex.as_refusal()})


def _missing_sentence(missing, subject):
    if len(missing) == 1:
        return "The value of %s is not given, so %s is not known. Giving %s a value would settle it." % (
            missing[0], subject, missing[0])
    names = _and(missing)
    return "The values of %s are not given, so %s is not known. Giving %s values would settle it." % (
        names, subject, names)


def _prepared(prep, side, tail, leaves, side_word=False):
    """The lifted form of a side, with its units checked."""
    form = prep.side(side, leaves)
    try:
        uv = prep.units(form)
    except _Clash as ex:
        raise _Fault(_clash_sentence(ex, tail, side_word))
    except _OddRoot as ex:
        raise _Fault("The square root of %s is not a unit, %s." % (ex.text, tail))
    return form, uv


# ---------------------------------------------------------------- evaluate

@_guard
def evaluate(expression, values=None, unit=None):
    """What is this expression worth, exactly?  values gives a number, an amount or a range for each name.
    unit names the unit of the answer; without it the answer is in the first unit written that fits."""
    side = _Side(expression)
    vals = _read_values(values)
    missing = [n for n in _names(side.form or "") if n not in vals]
    if missing:
        raise _NotKnown(_missing_sentence(missing, side.text), {"missing": missing})
    prep = _Prep(vals)
    prep.use(_names(side.form or ""))
    leaves = []
    form, uv = _prepared(prep, side, "so %s cannot be worked out" % side.text, leaves)
    si, shown = _result_unit(uv, leaves, unit)
    prep.define("@result", form, si)
    v = _value_of(prep, "@result", side.text)
    if v.exact:
        return Result(v.lo, "exactly", why="The value of %s is %s." % (side.text, _amount(v.lo, shown)),
                      record=v.record, unit=shown)
    ends = "%s and %s" % (_amount(v.lo, shown, False), _amount(v.hi, shown, True))
    if v.kind == "irrational":
        why = "The value of %s is not a fraction; it lies between %s." % (side.text, ends)
    else:
        ranged = [n for n in _names(side.form or "") if not vals[n].point] or ["the amount"]
        if side.tuple:
            why = "The amount lies between %s." % ends
        elif len(ranged) == 1:
            why = "The value of %s lies between %s for every value of %s in its range." % (side.text, ends, ranged[0])
        else:
            why = "The value of %s lies between %s for all values of %s in their ranges." % (
                side.text, ends, _and(ranged))
        if not v.reached:
            why += " The package has not shown that these ends are reached, so the values may cover less."
    return Result(None, "within", interval=(v.lo, v.hi), why=why, record=v.record, unit=shown)


# ---------------------------------------------------------------- compare

_WORDS = {"over": ">", "above": ">", "more than": ">", "greater than": ">", "under": "<", "below": "<",
          "less than": "<", "at least": ">=", "at most": "<=", "equal to": "==", "equals": "==",
          "not equal to": "!=", ">": ">", "<": "<", ">=": ">=", "<=": "<=", "=": "==", "==": "==", "!=": "!="}
_WORD_OF = {">": "over", "<": "under", ">=": "at least", "<=": "at most", "==": "equal to", "!=": "not equal to"}
_FLIP = {">": "<", "<": ">", ">=": "<=", "<=": ">=", "==": "==", "!=": "!="}


def _relation(relation):
    key = " ".join(str(relation).split()).lower() if isinstance(relation, str) else relation
    if not isinstance(key, str) or key not in _WORDS:
        raise _Fault('The relation "%s" is not one the package knows; it knows over, under, at least, at most, equal '
                     'to, not equal to, and the symbols >, <, >=, <=, = and !=.' % (relation,))
    op = _WORDS[key]
    word = key if key[0].isalpha() else _WORD_OF[op]
    return op, word


def _decide(bound, op):
    """True, False or None (not decided), from the core's decision on the difference and 0."""
    if op in ("==", "!="):
        a, b = C.decide_threshold(bound, "0", ">="), C.decide_threshold(bound, "0", "<=")
        ha = None if a["verdict"] == "undecided" else a["holds"]
        hb = None if b["verdict"] == "undecided" else b["holds"]
        eq = False if (ha is False or hb is False) else (True if (ha and hb) else None)
        got = eq if (op == "==" or eq is None) else (not eq)
        return got, [a, b]
    d = C.decide_threshold(bound, "0", op)
    return (None if d["verdict"] == "undecided" else d["holds"]), [d]


def _point_desc(side, v, unit, start, subject=False):
    """A side with one value: the amount itself, or "the value of <text>, <amount>", with a comma after it when
    the side is the subject of a verb."""
    if side.literal:
        return _amount(v.lo, unit)
    return "%s value of %s, %s%s" % ("The" if start else "the", side.text, _amount(v.lo, unit), "," if subject else "")


def _range_desc(side, v, unit):
    ends = "%s and %s" % (_amount(v.lo, unit, False), _amount(v.hi, unit, True))
    if side.tuple:
        return "value between %s" % ends
    return "value of %s, which lies between %s," % (side.text, ends)


def _not_reached(side, v, unit, question):
    """The sentence for a side known only to lie in an interval, whose ends were not shown to be values of it."""
    return ("The value of %s was shown to lie between %s and %s. That interval may be wider than the values it takes, and "
            "whether %s is not known. A closer interval%s may settle it." % (
                side.text, _amount(v.lo, unit, False), _amount(v.hi, unit, True), question,
                "" if v.kind == "irrational" else ", from narrower ranges,"))


@_guard
def compare(left, relation, right, values=None):
    """Is this amount over, under, at least, at most or equal to that one?  Each side is an expression or an
    amount, as text or in the structured form, or a range given as (lo, hi) or (lo, hi, unit)."""
    op, word = _relation(relation)
    ls, rs = _Side(left, "the left side"), _Side(right, "the right side")
    vals = _read_values(values)
    names = _names(ls.form or "") + [n for n in _names(rs.form or "") if n not in _names(ls.form or "")]
    missing = [n for n in names if n not in vals]
    if missing:
        raise _NotKnown(_missing_sentence(missing, "whether %s is %s %s" % (ls.text, word, rs.text)),
                        {"missing": missing})
    prep = _Prep(vals)
    prep.use(names)
    lleaves, rleaves = [], []
    lf, lu = _prepared(prep, ls, "so %s cannot be worked out" % ls.text, lleaves)
    rf, ru = _prepared(prep, rs, "so %s cannot be worked out" % rs.text, rleaves)
    tail = "so %s cannot be compared with %s" % (ls.text, rs.text)
    try:
        du = _UnitAlg().sub(lu, ru)
    except _Clash as ex:
        raise _Fault(_clash_sentence(ex, tail, side=True))
    lsi, lshown = _result_unit(lu, lleaves, None)
    rsi, rshown = _result_unit(ru, rleaves, None)
    if lu.poly and not ru.poly:
        lshown = rshown
    if ru.poly and not lu.poly:
        rshown = lshown
    prep.define("@left", lf, lsi if not lu.poly else rsi)
    prep.define("@right", rf, rsi if not ru.poly else lsi)
    prep.define("@difference", ["-", lf, rf], lsi if not lu.poly else rsi)     # in the unit shown for a side
    lv = _value_of(prep, "@left", ls.text)
    rv = _value_of(prep, "@right", rs.text)
    dv = _value_of(prep, "@difference", "%s - (%s)" % (ls.text, rs.text))
    bound = C.q2s(dv.lo) if dv.exact else [C.q2s(dv.lo), C.q2s(dv.hi)]
    got, decisions = _decide(bound, op)
    record = {"left": lv.record, "right": rv.record, "difference": dv.record, "decision": decisions,
              "relation": op}
    lrange, rrange = not lv.exact, not rv.exact
    shared = [n for n in _names(ls.form or "") if n in _names(rs.form or "") and not vals[n].point]
    if lrange and rrange and shared:                 # the two sides move together: what is known is their difference
        over = "For every value of %s in %s" % (_and(shared), "its range" if len(shared) == 1 else "their ranges")
        if any(n not in shared and not vals[n].point for n in names):
            over += ", whatever the other values are"
        dunit = lshown or rshown
        gap = ("is %s" % _amount(dv.lo, dunit) if dv.lo == dv.hi else
               "lies between %s and %s" % (_amount(dv.lo, dunit, False), _amount(dv.hi, dunit, True)))
        gap = "The first less the second %s" % gap
        if got is not None:
            rel = word if got else ("equal to" if op == "!=" else "not " + word)
            return Result(got, "exactly", record=record,
                          why="%s, %s is %s %s. %s." % (over, ls.text, rel, rs.text, gap))
        why = "Whether %s is %s %s is not known. %s%s. Narrower ranges may settle it." % (
            ls.text, word, rs.text, gap, "" if dv.reached else ", and may cover less")
        return Result(None, "not known", interval=(lv.lo, lv.hi), why=why, record=record, unit=lshown)
    if got is not None:
        if not lrange and not rrange:
            subject = _point_desc(ls, lv, lshown, True, True)
            obj = _point_desc(rs, rv, rshown, False)
            if op == "!=":
                why = "%s is %s %s." % (subject, word if got else "equal to", obj)
            else:
                why = "%s is %s%s %s." % (subject, "" if got else "not ", word, obj)
        elif lrange and not rrange:
            why = "%s %s is %s %s." % ("Every" if got else "No", _range_desc(ls, lv, lshown), word,
                                       _point_desc(rs, rv, rshown, False))
        elif rrange and not lrange:
            why = "%s is %s%s %s %s." % (_point_desc(ls, lv, lshown, True, True), "" if got else "not ", word,
                                         "every" if got else "any", _range_desc(rs, rv, rshown).rstrip(","))
        else:
            why = "%s %s is %s %s %s." % ("Every" if got else "No", _range_desc(ls, lv, lshown), word,
                                          "every" if got else "any", _range_desc(rs, rv, rshown).rstrip(","))
        return Result(got, "exactly", why=why, record=record)
    if lrange and not rrange:
        subj = "The amount" if ls.tuple else "The value of %s" % ls.text
        t = _point_desc(rs, rv, rshown, False)
        why = ("%s lies between %s and %s, a range that includes values %s %s and values that are not, so whether "
               "it is %s %s is not known. A narrower range in which every value, or no value, is %s %s would settle "
               "it." % (subj, _amount(lv.lo, lshown, False), _amount(lv.hi, lshown, True), word, t, word, t, word, t))
        if not ls.tuple and not dv.takes_both(op):
            why = _not_reached(ls, lv, lshown, "it is %s %s" % (word, t))
        interval, unit = (lv.lo, lv.hi), lshown
    elif rrange and not lrange:
        subj = "The amount" if rs.tuple else "The value of %s" % rs.text
        t = _point_desc(ls, lv, lshown, False)
        ts = _point_desc(ls, lv, lshown, False, True)
        flipped = _WORD_OF[_FLIP[op]]
        why = ("%s lies between %s and %s, a range that includes values %s %s and values that are not, so whether "
               "%s is %s it is not known. A narrower range in which every value, or no value, is %s %s would settle "
               "it." % (subj, _amount(rv.lo, rshown, False), _amount(rv.hi, rshown, True), flipped, t, ts, word,
                        flipped, t))
        if not rs.tuple and not dv.takes_both(op):
            why = _not_reached(rs, rv, rshown, "%s is %s it" % (ts, word))
        interval, unit = (rv.lo, rv.hi), rshown
    else:
        first = "The amount on the left" if ls.tuple else "The value of %s" % ls.text
        second = "the amount on the right" if rs.tuple else "the value of %s" % rs.text
        why = ("%s lies between %s and %s and %s lies between %s and %s, so whether the first is %s the second is "
               "not known. Narrower ranges in which every pair of values, or no pair, has the first %s the second "
               "would settle it." % (first, _amount(lv.lo, lshown, False), _amount(lv.hi, lshown, True), second,
                                     _amount(rv.lo, rshown, False), _amount(rv.hi, rshown, True), word, word))
        if not any(not vals[n].point for n in names) and not ls.tuple and not rs.tuple:
            why = why[:why.index(" Narrower ranges")] + " The package could not enclose them closely enough to tell."
        interval, unit = (lv.lo, lv.hi), lshown
    return Result(None, "not known", interval=interval, why=why, record=record, unit=unit)


# ---------------------------------------------------------------- linear constraints

_NOT_LINEAR = (("product of two unknowns", "it multiplies two unknowns"),
               ("division by an unknown", "it divides by an unknown, or by zero"),
               ("power of an unknown", "it raises an unknown to a power"),
               ("sqrt, abs, min and max", "it applies sqrt, abs, min or max to an unknown"))


class _LP:
    """A linear question: the declaration, the unknowns, the rows of the core's normal form and what each row
    came from."""

    def __init__(self, objective, constraints, values, sense):
        self.sense = sense
        self.items = _read_constraints(constraints)
        self.obj_text, self.obj = (None, None)
        if objective is not None:
            side = _Side(objective)
            if side.tuple:
                raise _Fault("The objective is given as a tuple; it is an expression, such as 3*x + 2*y.")
            self.obj_text, self.obj = side.text, side.form
        vals = _read_values(values)
        for k, v in vals.items():
            if not v.point:
                raise _Fault("The value given for %s is a range; maximise, minimise and impossible take single "
                             "numbers." % k)
            if v.unit.text:
                raise _Fault("The value given for %s has the unit %s; maximise, minimise and impossible take numbers "
                             "without units." % (k, v.unit.text))
        names = _names(self.obj) if self.obj is not None else []
        for _, law in self.items:
            for n in _names(law[1]) + _names(law[2]):
                if n not in names:
                    names.append(n)
        self.vars = [n for n in names if n not in vals]
        self.held = {k: T.rational_text(v.lo) for k, v in vals.items() if k in names}
        for text, law in self.items:
            self._no_amounts(text, law)
            if law[0] in ("<", ">"):
                raise _Fault("The constraint %s is strict, and only <=, >= and = are supported here." % text)
        if self.obj is not None:
            self._no_amounts(self.obj_text, self.obj, "objective")
        if not self.vars:
            raise _Fault("The objective and the constraints name no unknown, so there is nothing to choose.")
        quantities = {n: "1" for n in self.vars}
        quantities.update({k: "1" for k in self.held})
        self.decl = {"quantities": quantities,
                     "laws": [{"name": "@c%d" % k, "rel": law} for k, (_, law) in enumerate(self.items)]}
        if self.obj is not None:
            self.decl["definitions"] = [{"name": "@objective", "expr": self.obj, "unit": "1"}]
        for k, (text, _) in enumerate(self.items):
            self._linear(text, ["@c%d" % k], "constraint")
        if self.obj is not None:
            self._linear(self.obj_text, None, "objective")
        self.lf = C.linear_form(self.decl, self.held, self.vars, None,
                                objective="@objective" if self.obj is not None else None, sense=sense)
        self.rows = []
        for name in self.lf["rows"]:
            k = int(name[2:].split(" ")[0])
            self.rows.append((k, name.endswith("(reversed)")))
        self.sign = 1 if sense == "max" else -1

    def _no_amounts(self, text, form, what="constraint"):
        found = []

        def walk(f):
            if isinstance(f, tuple):
                found.append(f)
            elif isinstance(f, list):
                for a in f[1:]:
                    walk(a)
        walk(form)
        if not found:
            return
        v, u = found[0]
        if T._NAME.fullmatch(u):
            try:
                C.unit(u)
            except C.Refused:
                raise _Fault('The %s %s has "%s %s", which reads as the amount %s with the unit %s; a product is '
                             'written with "*", as in %s*%s.' % (what, text, v, u, v, u, v, u))
        raise _Fault("The %s %s has the amount %s %s, and maximise, minimise and impossible take numbers without "
                     "units." % (what, text, _show(Fraction(v)), u))

    def _linear(self, text, laws, what):
        try:
            if laws is None:
                C.linear_form(self.decl, self.held, self.vars, None, objective="@objective")
            else:
                C.linear_form(self.decl, self.held, self.vars, laws)
        except C.Refused as ex:
            phrase = next((p for key, p in _NOT_LINEAR if key in (ex.detail or "")), ex.detail)
            raise _Fault("The %s %s is not linear: %s." % (what, text, phrase))
        except C.Domain as ex:
            raise _Fault("The %s %s cannot be worked out: %s." % (what, text, _domain(str(ex))))

    def matrices(self):
        q = lambda v: [C.parse_q(s) for s in v]
        return [q(r) for r in self.lf["A"]], q(self.lf["b"]), q(self.lf["c"])

    def per_law(self, y):
        """The figure for each constraint from the figure for each row: an equality's is its row's less its
        reversed row's."""
        out = [Fraction(0)] * len(self.items)
        for (k, rev), v in zip(self.rows, y):
            out[k] += -Fraction(v) if rev else Fraction(v)
        return out

    def per_row(self, figures):
        if not isinstance(figures, (list, tuple)):
            raise _Fault("The figures are given as %s; they are a list with one figure for each constraint."
                         % type(figures).__name__)
        if len(figures) != len(self.items):
            raise _Fault("There are %d constraints and %d figures; each constraint needs one figure." % (
                len(self.items), len(figures)))
        f = [T.parse_number(v, "constraint %d" % (k + 1)) for k, v in enumerate(figures)]
        out = []
        for k, rev in self.rows:
            if self.items[k][1][0] == "==":
                out.append(max(-f[k], 0) if rev else max(f[k], 0))
            else:
                out.append(f[k])
        return out

    def question(self):
        return {"form": "value", "unknowns": [{"name": "@objective", "optimum": self.sense, "vars": self.vars}],
                "held": self.held, "laws": self.decl}

    def none_question(self):
        return {"form": "none", "unknowns": [{"name": v} for v in self.vars], "held": self.held, "laws": self.decl}

    def law_text(self, row):
        return self.items[self.rows[row][0]][0]


def _read_constraints(constraints):
    if isinstance(constraints, str):
        pieces = [p for p in re.split(r"[;\n]", constraints) if p.strip()]
    elif isinstance(constraints, (list, tuple)):
        if len(constraints) == 3 and isinstance(constraints[0], str) and constraints[0].strip() in T.RELATIONS:
            pieces = [list(constraints)]
        else:
            pieces = list(constraints)
    else:
        raise _Fault("The constraints are given as %s; they are a list of constraints, or text with one constraint "
                     "on each line." % type(constraints).__name__)
    items = []
    for p in pieces:
        if isinstance(p, str):
            laws = T.parse_constraints(p)
            if len(laws) == 1:
                items.append((" ".join(p.split()), laws[0]))
            else:
                items += [(T.to_text(law), law) for law in laws]
        elif isinstance(p, (list, tuple)) and len(p) == 3 and isinstance(p[0], str) and p[0] in T.RELATIONS:
            law = [T.RELATIONS[p[0]], _norm(p[1]), _norm(p[2])]
            items.append((T.to_text(law), law))
        else:
            raise _Fault("The constraint %r is neither text nor a relation [rel, left, right]." % (p,))
    return items


def _solver(solver):
    try:
        return L.solver_name(solver)
    except ValueError:
        raise _Fault('The solver "%s" is not one of "auto", "own" and "highs".' % (solver,))


def _servant(name):
    if name == "HiGHS":
        return servant_highs.NAME, servant_highs._version()
    return servant_lp.NAME, servant_lp.VERSION


def _run(lp, name, objective):
    """The solver's answer as a proposal, and the contract's check of it.  Returns (kind, outcome, record)."""
    A, b, c = lp.matrices()
    if not objective:
        c = [Fraction(0)] * len(c)
    trace = {}
    res = L.solve(A, b, c, solver="highs" if name == "HiGHS" else "own", trace=trace)
    who, ver = _servant(name)
    base = {"servant": who, "version": ver}
    record = {"solver": name}
    if name == "HiGHS":
        record["route"] = trace.get("route")
    if res[0] == "infeasible":
        p = {**base, "kind": "none", "claim": None, "claimed_standing": "EXACT",
             "certificate_object": {"farkas": [C.q2s(v) for v in res[1]]}}
        out, rec = _checked(lp.none_question(), p)
        record.update(rec)
        return "infeasible", res, out, record
    if res[0] == "optimal":
        x, y, val = res[1], res[2], res[3]
        if objective:
            value = (val + C.parse_q(lp.lf["c0"])) * lp.sign
            p = {**base, "kind": "value", "claim": C.q2s(value), "claimed_standing": "EXACT",
                 "certificate_object": {"x": [C.q2s(v) for v in x], "y": [C.q2s(v) for v in y]}}
            out, rec = _checked(lp.question(), p)
        else:
            pt = {v: C.q2s(xi) for v, xi in zip(lp.vars, x)}
            p = {**base, "kind": "model", "claim": pt, "claimed_standing": "EXACT",
                 "certificate_object": {"point": pt}}
            out, rec = _checked(lp.none_question(), p)
        record.update(rec)
        return "optimal", res, out, record
    p = {**base, "kind": "failed", "said": res[1] if len(res) > 1 else res[0]}
    q = lp.question() if objective else lp.none_question()
    out, rec = _checked(q, p)
    record.update(rec)
    return res[0], res, out, record


def _figures(values):
    return [T.rational_text(v) for v in values]


def _impossible_why(lp, multipliers, combination, so):
    why = ("With each written as an upper limit, adding %s in the proportions %s gives 0 <= %s, which is false%s."
           % (so[0], _and(_show(v) for v in multipliers), _show(C.parse_q(combination)), so[1]))
    if any(v < 0 for v in multipliers):
        why += " A negative proportion belongs to an equality, which can be added either way round."
    return why


def _optimise(objective, constraints, values, solver, sense):
    lp = _LP(objective, constraints, values, sense)
    name = _solver(solver)
    best = "greatest" if sense == "max" else "least"
    if name == "HiGHS" and servant_highs._highspy() is None:
        raise _NotKnown("HiGHS is not installed, so it cannot answer. It is installed with the command pip install "
                        "highspy.", {"solver": name})
    kind, res, out, record = _run(lp, name, True)
    if out["verdict"] != "accepted" and kind in ("optimal", "infeasible") and name == "HiGHS" and solver == "auto":
        kind, res, out, record = _run(lp, "own", True)
    if kind == "optimal" and out["verdict"] == "accepted":
        where = dict(zip(lp.vars, res[1]))
        value = C.parse_q(out["bound"])
        why = "The %s value of %s within the constraints is %s, at %s." % (best, lp.obj_text, _show(value), _at(where))
        evidence = {"point": {k: T.rational_text(v) for k, v in where.items()}, "dual": _figures(lp.per_law(res[2])),
                    "sense": sense}
        return Result(value, "exactly", where=where, evidence=evidence, why=why, record=record)
    if kind == "infeasible" and out["verdict"] == "accepted":
        mult = lp.per_law(res[1])
        why = "The constraints cannot all be met, so %s has no %s value. %s" % (
            lp.obj_text, best, _impossible_why(lp, mult, out["core"]["detail"]["combination"], ("them", "")))
        return Result(None, "exactly", evidence={"multipliers": _figures(mult)}, why=why, record=record)
    if kind == "unbounded":
        raise _NotKnown("The solver reports that %s has no %s limit within the constraints. The package has no check "
                        "for that kind of answer, so it is not established." % (
                            lp.obj_text, "upper" if sense == "max" else "lower"), record)
    if kind in ("optimal", "infeasible"):
        raise _NotKnown("The solver's answer did not pass the check, so the %s value of %s is not known." % (
            best, lp.obj_text), record)
    raise _NotKnown("The solver gave no answer that could be checked, so the %s value of %s is not known.%s" % (
        best, lp.obj_text, ' Choosing solver="own" may settle it.' if name == "HiGHS" else ""), record)


@_guard
def maximise(objective, constraints, values=None, solver="auto"):
    """What is the greatest value of a linear objective within linear constraints, and where?  The unknowns are
    the names that values does not give; they may take any value the constraints allow, negative ones included.
    solver is "auto" (HiGHS when it is installed, else the package's own solver), "own" or "highs"."""
    return _optimise(objective, constraints, values, solver, "max")


@_guard
def minimise(objective, constraints, values=None, solver="auto"):
    """What is the least value of a linear objective within linear constraints, and where?  As maximise."""
    return _optimise(objective, constraints, values, solver, "min")


@_guard
def impossible(constraints, values=None, solver="auto"):
    """Can these linear constraints all be met?  answer is True when they cannot, with the multipliers that show
    it in evidence, and False when they can, with a point that meets them all in where."""
    lp = _LP(None, constraints, values, "max")
    name = _solver(solver)
    if name == "HiGHS" and servant_highs._highspy() is None:
        raise _NotKnown("HiGHS is not installed, so it cannot answer. It is installed with the command pip install "
                        "highspy.", {"solver": name})
    kind, res, out, record = _run(lp, name, False)
    if out["verdict"] != "accepted" and kind in ("optimal", "infeasible") and name == "HiGHS" and solver == "auto":
        kind, res, out, record = _run(lp, "own", False)
    if kind == "infeasible" and out["verdict"] == "accepted":
        mult = lp.per_law(res[1])
        why = "The constraints cannot all be met. " + _impossible_why(
            lp, mult, out["core"]["detail"]["combination"], ("them", ""))
        return Result(True, "exactly", evidence={"multipliers": _figures(mult)}, why=why, record=record)
    if kind == "optimal" and out["verdict"] == "accepted":
        where = dict(zip(lp.vars, res[1]))
        return Result(False, "exactly", where=where, why="The constraints can all be met, for example at %s." %
                      _at(where), record=record)
    raise _NotKnown("The solver gave no answer that could be checked, so whether the constraints can all be met is "
                    "not known.", record)


# ---------------------------------------------------------------- checking answers from elsewhere

def _sense(sense):
    s = {"max": "max", "maximum": "max", "greatest": "max", "maximise": "max", "maximize": "max",
         "min": "min", "minimum": "min", "least": "min", "minimise": "min", "minimize": "min"}.get(
             sense if isinstance(sense, str) else None)
    if s is None:
        raise _Fault('The sense "%s" is not "max" or "min".' % (sense,))
    return s


@_guard
def check_optimum(objective, constraints, point, dual, sense="max", values=None):
    """Is this best point, which came from somewhere else, right?  point gives a value for each unknown; dual
    gives one figure for each constraint (an equality's figure may be negative).  A Result's evidence from
    maximise or minimise can be passed as it is: check_optimum(objective, constraints, **result.evidence)."""
    sense = _sense(sense)
    lp = _LP(objective, constraints, values, sense)
    if not isinstance(point, dict):
        raise _Fault("The point is given as %s; it is a dict from each unknown to its value." % type(point).__name__)
    for k in point:
        if k not in lp.vars:
            raise _Fault("The point gives a value for %s, which is not an unknown of the problem." % k)
    for v in lp.vars:
        if v not in point:
            raise _Fault("The point gives no value for %s." % v)
    x = [T.parse_number(point[v], v) for v in lp.vars]
    y = lp.per_row(dual)
    c, c0 = [C.parse_q(v) for v in lp.lf["c"]], C.parse_q(lp.lf["c0"])
    cx = sum(ci * xi for ci, xi in zip(c, x))
    p = _proposal("value", C.q2s((cx + c0) * lp.sign), "EXACT",
                  {"x": [C.q2s(v) for v in x], "y": [C.q2s(v) for v in y]})
    out, record = _checked(lp.question(), p)
    where = dict(zip(lp.vars, x))
    more = "more" if sense == "max" else "less"
    if out["verdict"] == "accepted":
        why = ("At the point %s, %s is %s, and the figures show that no point meeting the constraints gives %s."
               % (_at(where), lp.obj_text, _show((cx + c0) * lp.sign), more))
        return Result(True, "exactly", where=where, why=why, record=record)
    w = (out["request"] or {}).get("why") or {}
    step, amount, law = w.get("step"), w.get("amount"), w.get("law") or ""
    if step == "A x <= b":
        why = "The point breaks the constraint %s by %s." % (lp.law_text(int(law.split()[1])), _show(C.parse_q(amount)))
    elif step == "y >= 0":
        why = ("The figure given for the constraint %s is %s, and a figure for an inequality cannot be negative."
               % (lp.law_text(int(law.split()[1])), _show(C.parse_q(amount))))
    elif step == "A^T y = c":
        j = int(law.split()[1])
        has = c[j] * lp.sign
        why = "The figures do not match the objective: for %s they give %s where the objective has %s." % (
            lp.vars[j], _show((c[j] + C.parse_q(amount)) * lp.sign), _show(has))
    elif step == "b^T y = c^T x":
        by = cx + C.parse_q(amount)
        why = ("The figures show only that no point gives %s than %s, and the point gives %s, so they do not show that "
               "the point is the best." % (more, _show((by + c0) * lp.sign), _show((cx + c0) * lp.sign)))
    else:
        why = "The point and the figures do not pass the check: %s." % (w.get("detail") or "no reason was given")
    return Result(None, "refused", where=where, why=why, record=record)


@_guard
def check_impossible(constraints, multipliers, values=None):
    """Do these multipliers, which came from somewhere else, show that the constraints cannot all be met?  One
    multiplier for each constraint (an equality's may be negative).  A Result's evidence from impossible can be
    passed as it is: check_impossible(constraints, **result.evidence)."""
    lp = _LP(None, constraints, values, "max")
    y = lp.per_row(multipliers)
    p = _proposal("none", None, "EXACT", {"farkas": [C.q2s(v) for v in y]})
    out, record = _checked(lp.none_question(), p)
    if out["verdict"] == "accepted":
        why = _impossible_why(lp, lp.per_law(y), out["core"]["detail"]["combination"],
                              ("the constraints", ", so they cannot all be met"))
        return Result(True, "exactly", evidence={"multipliers": _figures(lp.per_law(y))}, why=why, record=record)
    w = (out["request"] or {}).get("why") or {}
    step, amount, law = w.get("step"), w.get("amount"), w.get("law") or ""
    if step == "y >= 0":
        why = ("The proportion given for the constraint %s is %s, and a proportion for an inequality cannot be "
               "negative." % (lp.law_text(int(law.split()[1])), _show(C.parse_q(amount))))
    elif step == "y^T A = 0":
        why = ("Adding the constraints in these proportions leaves %s*%s on the left, so it does not show that they "
               "cannot all be met." % (_show(C.parse_q(amount)), lp.vars[int(law.split()[1])]))
    elif step == "y^T b < 0":
        why = ("Adding the constraints in these proportions gives 0 <= %s, which is true, so it does not show that "
               "they cannot all be met." % _show(C.parse_q(amount)))
    else:
        why = "The multipliers do not pass the check: %s." % (w.get("detail") or "no reason was given")
    return Result(None, "refused", why=why, record=record)


# ---------------------------------------------------------------- the worst case over ranges

def _worst_unknown(r, best, text):
    """A sentence for the core's word that the worst case is not established, with what would settle it."""
    why = (r.get("request") or {}).get("why") or ""
    head = "The %s value of %s over the ranges given is not known: " % (best, text)
    m = re.match(r"in (\S+) the derivative changes sign", why)
    if m:
        v = m.group(1)
        return head + ("over the range of %s, the expression was not shown to only rise, only fall, or curve one way. "
                       "Narrower ranges for %s would settle it." % (v, v))
    m = re.match(r"no derivative enclosure in (\S+?):", why)
    if m:
        v = m.group(1)
        return head + ("the rate at which it changes with %s could not be bounded over the range. Narrower ranges for "
                       "%s would settle it." % (v, v))
    if why.startswith("the target is not shown defined"):
        return head + "%s somewhere in the ranges. Narrower ranges would settle it." % _domain(why, may=True)
    m = re.match(r"(\d+) vertices to compare", why)
    if m:
        return head + ("%s combinations of the ends of the ranges would have to be compared, more than the %d allowed. "
                       "Fewer ranges would settle it." % (m.group(1), 2 ** 12))
    return head + "the search did not settle it. Narrower ranges would settle it."


@_guard
def worst_case(expression, ranges, fixed=None, sense="least", unit=None):
    """What is the least, or greatest, value of this expression over every value of the inputs in these ranges?
    ranges gives (lo, hi) or (lo, hi, unit) for each uncertain input; fixed gives a number or an amount for each
    other name.  sense is "least" or "greatest"."""
    core_sense = _sense(sense)
    best = "least" if core_sense == "min" else "greatest"
    side = _Side(expression)
    if side.tuple:
        raise _Fault("The expression is given as a tuple; worst_case takes an expression, such as 10 - 2*x.")
    if not isinstance(ranges, dict) or not ranges:
        raise _Fault("The ranges are a dict from each uncertain input to its two ends, such as {\"x\": (\"1\", \"3\")}.")
    rvals = {}
    for k, v in ranges.items():
        if not isinstance(k, str) or not T._NAME.fullmatch(k):
            raise _Fault("The name %r in the ranges is not a name." % (k,))
        rvals[k] = _value(k, tuple(v) if isinstance(v, list) else v)
    fvals = _read_values(fixed, "fixed values")
    for k, v in fvals.items():
        if k in rvals:
            raise _Fault("%s is given both a range and a fixed value." % k)
        if not v.point:
            raise _Fault("The fixed value given for %s is a range; ranges go in ranges." % k)
    vals = {**fvals, **rvals}
    missing = [n for n in _names(side.form) if n not in vals]
    if missing:
        subject = "the %s value of %s" % (best, side.text)
        raise _NotKnown(_missing_sentence(missing, subject).replace("a value would", "a value or a range would"),
                        {"missing": missing})
    prep = _Prep(vals)
    names = _names(side.form)
    names += [n for n in rvals if n not in names]          # every range given is part of the question
    prep.use(names)
    leaves = []
    form, uv = _prepared(prep, side, "so %s cannot be worked out" % side.text, leaves)
    si, shown = _result_unit(uv, leaves, unit)
    prep.define("@result", form, si)
    decl = prep.decl()
    units = {n: vals[n].unit.text for n in names}
    r = C.extremum(decl, "@result", prep.held, prep.world, core_sense)
    if r["verdict"] == "undecided":
        raise _NotKnown(_worst_unknown(r, best, side.text), {"core": r})
    if r["verdict"] == "refused":
        detail = (r["refusal"] or {}).get("why", {}).get("detail") or "the ranges cannot be used"
        raise _Fault("The %s value of %s cannot be worked out: %s." % (best, side.text, detail), {"core": r})
    q = {"form": "value", "unknowns": [{"name": "@result", "over": core_sense}], "held": prep.held, "laws": decl,
         "world": prep.world}
    out, record = _checked(q, _proposal("value", r["bound"], r["standing"], _place(r)))
    if out["verdict"] != "accepted":
        raise _NotKnown("The %s value of %s over the ranges given did not pass the check, so it is not known."
                        % (best, side.text), record)
    where = {k: C.parse_q(v) for k, v in r["detail"]["argmin"].items()}
    place = ", at %s" % _at(where, units) if where else ""          # nothing ranges: the value is the same everywhere
    if not r["detail"]["placed"]:
        where, places = None, r["detail"]["places"]
        place = ". It lies at one of %d points, and the package could not tell which" % len(places)
        if len(places) <= 4:
            place += ": " + " or ".join(_at({k: C.parse_q(v) for k, v in p.items()}, units) for p in places)
    if out["earned"] == "EXACT":
        v = C.parse_q(out["bound"])
        why = "The %s value of %s over the ranges given is %s%s." % (best, side.text, _amount(v, shown), place)
        return Result(v, "exactly", where=where, why=why, record=record, unit=shown)
    lo, hi = _ends(out["bound"])
    why = "The %s value of %s over the ranges given lies between %s and %s%s." % (
        best, side.text, _amount(lo, shown, False), _amount(hi, shown, True), place)
    return Result(None, "within", interval=(lo, hi), where=where, why=why, record=record, unit=shown)
