"""certify: the trusted checking core.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

This is the package's one trusted file: an answer counts only once a check here has accepted it.  It imports
the standard library only, so that it can be read and audited on its own, and a test reads the import lines to
hold it to that.  It never imports a servant.

The core only checks.  Every checker takes a proposal's claim and its certificate object and returns a
verdict dict:

    {"verdict": "accepted" | "refused" | "undecided",
     "standing": "EXACT" | "MEASURED" | "UNDECIDED" | None,     (None on a refusal: nothing is earned)
     "check": <what the core did>, "bound": <"n/d" | ["lo", "hi"] | dict | None>,
     "refusal": None | {"checked", "why": {"law", "given", "amount", "step", "detail"}, "would_settle"},
     "request": None | {"why", "would_settle", ...},
     "detail": {...}}

Rationals travel as "n/d" strings in lowest terms.  Inside, quantities are carried in SI through the
unit table (exact rational factors over the seven SI base dimensions); values are reported back in the
declared unit of what was asked.

The declared equation form: an expression is a rational string ("3/2", "-4"), a declared
name, or a list [op, arg, ...] with op among + - * / neg pow min max abs sqrt ("+", "*", "min", "max" take
two or more arguments; "pow" takes an integer literal exponent).  The literal "0" takes any dimension; every
other literal is dimensionless.  A law is [rel, lhs, rhs] with rel among <= >= < > ==.

The interval library is the section between the two "==== interval library" markers below; it rounds
outward by one ulp (math.nextafter) after every rounded operation.  Its preconditions: IEEE-754 binary64
floats (CPython's float), no extended precision (CPython on x86-64 and ARM64 computes in SSE2/NEON
binary64), flush-to-zero off (CPython never sets it), no fused multiply-add contraction (the interpreter
performs each operation separately).  Negation, abs, min and max are exact in IEEE-754 and are not widened.
Intervals with Fraction ends are exact (no rounding); their square root is enclosed by integer square roots.
"""
from __future__ import annotations

import hashlib
import itertools
import math
import re
from fractions import Fraction

__all__ = [
    "Refused", "Domain", "NotRational", "NotDifferentiable", "parse_q", "q2s", "unit", "Decl",
    "compile_decl", "value_of", "check_value", "check_model", "check_farkas", "check_lp_optimum",
    "linear_form", "extremum", "check_extremum", "check_bound", "check_root", "check_integral",
    "check_none", "check_outcome", "exhaust", "decide_threshold", "walk_cover", "core_id",
]

# ---------------------------------------------------------------- rationals

_QRE = re.compile(r"^-?[0-9]+(/[0-9]+)?$")
_INTRE = re.compile(r"^-?[0-9]+$")


class Refused(Exception):
    """A refusal: what was checked, the law broken, the given values, the amount, and the step."""

    def __init__(self, checked, law=None, given=None, amount=None, step=None, detail="", would_settle=None):
        super().__init__(f"{checked}: {law or ''} {step or ''} {detail}".strip())
        self.checked, self.law, self.given, self.amount = checked, law, given, amount
        self.step, self.detail, self.would_settle = step, detail, would_settle

    def as_refusal(self):
        return {"checked": self.checked,
                "why": {"law": self.law, "given": self.given, "amount": self.amount,
                        "step": self.step, "detail": self.detail},
                "would_settle": self.would_settle}


class Domain(Exception):
    """An operation met an argument outside its domain (division by zero, square root below zero)."""


class NotRational(Exception):
    """An exact evaluation met a value that is not rational (the square root of a non-square)."""


class NotDifferentiable(Exception):
    """The derivative rules cannot enclose a derivative here."""


def parse_q(s):
    """A rational from "n/d" (lowest terms, d > 0) or "n", or a Python int or Fraction; never a float."""
    if isinstance(s, Fraction):
        return s
    if isinstance(s, bool) or not isinstance(s, (str, int)):
        raise Refused("rational form", detail=f"{s!r} is not a rational string 'n/d'; "
                                                   "a floating-point number binds nothing")
    if isinstance(s, int):
        return Fraction(s)
    if not _QRE.match(s):
        raise Refused("rational form", detail=f"{s!r} is not a rational string 'n/d'")
    if "/" in s:
        n, d = (int(p) for p in s.split("/"))
        if d == 0:
            raise Refused("rational form", detail=f"{s!r} has a zero denominator")
        if math.gcd(n, d) != 1:
            raise Refused("rational form", detail=f"{s!r} is not in lowest terms")
        return Fraction(n, d)
    return Fraction(int(s))


def q2s(q):
    q = Fraction(q)
    return f"{q.numerator}/{q.denominator}"


def _qf(x):
    """A float or Fraction end as an exact "n/d" string (floats convert exactly); None for an infinite end."""
    if isinstance(x, float) and math.isinf(x):
        return None
    return q2s(Fraction(x))


# ---------------------------------------------------------------- units

_DIMS = ("m", "kg", "s", "A", "K", "mol", "cd")


def _d(**k):
    return tuple(k.get(n, 0) for n in _DIMS)


_UNITS = {
    "1": (1, _d()), "rad": (1, _d()),
    "m": (1, _d(m=1)), "km": (1000, _d(m=1)), "cm": (Fraction(1, 100), _d(m=1)), "mm": (Fraction(1, 1000), _d(m=1)),
    "kg": (1, _d(kg=1)), "g": (Fraction(1, 1000), _d(kg=1)),
    "s": (1, _d(s=1)), "min": (60, _d(s=1)), "h": (3600, _d(s=1)), "Hz": (1, _d(s=-1)),
    "A": (1, _d(A=1)), "K": (1, _d(K=1)), "mol": (1, _d(mol=1)), "cd": (1, _d(cd=1)),
    "N": (1, _d(m=1, kg=1, s=-2)), "Pa": (1, _d(m=-1, kg=1, s=-2)),
    "J": (1, _d(m=2, kg=1, s=-2)), "Wh": (3600, _d(m=2, kg=1, s=-2)), "kWh": (3600000, _d(m=2, kg=1, s=-2)),
    "W": (1, _d(m=2, kg=1, s=-3)), "kW": (1000, _d(m=2, kg=1, s=-3)),
    "V": (1, _d(m=2, kg=1, s=-3, A=-1)), "C": (1, _d(A=1, s=1)), "Ah": (3600, _d(A=1, s=1)),
    "mAh": (Fraction(18, 5), _d(A=1, s=1)),
}


def unit(s):
    """(factor to SI as a Fraction, dimension exponents) for a unit string such as "Wh", "m/s", "W*s^3/m^3"."""
    if s in (None, "", "1"):
        return Fraction(1), _d()
    if not isinstance(s, str):
        raise Refused("unit table", detail=f"unit {s!r} is not a string")
    fac, dims = Fraction(1), [0] * 7
    for i, part in enumerate(s.split("/")):
        sign = 1 if i == 0 else -1
        for f in part.split("*"):
            name, _, p = f.strip().partition("^")
            if p and not _INTRE.match(p):
                raise Refused("unit table", detail=f"unit power {f!r} is not an integer")
            k = int(p) if p else 1
            if name not in _UNITS:
                raise Refused("unit table", detail=f"unit {name!r} is not in the table")
            uf, ud = _UNITS[name]
            fac *= Fraction(uf) ** (sign * k)
            dims = [a + sign * k * b for a, b in zip(dims, ud)]
    return fac, tuple(dims)


def _dimstr(d):
    if d == "poly":
        return "any (the literal 0)"
    s = "*".join(f"{n}^{e}" if e != 1 else n for n, e in zip(_DIMS, d) if e)
    return s or "1"


class _DimMismatch(Exception):
    pass


class _DimAlg:
    """The dimension algebra: checks a law by adding exponents."""
    P = "poly"

    def const(self, q):
        return self.P if q == 0 else _d()

    def _same(self, a, b, what):
        if a == self.P:
            return b
        if b == self.P or a == b:
            return a
        raise _DimMismatch(f"{what} of {_dimstr(a)} and {_dimstr(b)}")

    def add(self, a, b): return self._same(a, b, "a sum")
    def sub(self, a, b): return self._same(a, b, "a difference")
    def min(self, a, b): return self._same(a, b, "min")
    def max(self, a, b): return self._same(a, b, "max")
    def neg(self, a): return a
    def abs(self, a): return a

    def mul(self, a, b):
        return self.P if self.P in (a, b) else tuple(x + y for x, y in zip(a, b))

    def div(self, a, b):
        return self.P if self.P in (a, b) else tuple(x - y for x, y in zip(a, b))

    def pow(self, a, n):
        return self.P if a == self.P else tuple(x * n for x in a)

    def sqrt(self, a):
        if a == self.P:
            return a
        if any(x % 2 for x in a):
            raise _DimMismatch(f"a square root of {_dimstr(a)}, an odd exponent")
        return tuple(x // 2 for x in a)


# ---------------------------------------------------------------- the evaluator, over any algebra

_ADMITTED = {"+", "-", "*", "/", "neg", "pow", "min", "max", "abs", "sqrt"}
_ARITY = {"+": (2, None), "*": (2, None), "min": (2, None), "max": (2, None), "-": (2, 2), "/": (2, 2),
          "neg": (1, 1), "abs": (1, 1), "sqrt": (1, 1)}
_RELS = {"<=", ">=", "<", ">", "=="}


def ev(e, env, A):
    """Evaluate an expression of the declared equation form in the algebra A, names looked up in env."""
    if isinstance(e, str):
        if _QRE.match(e):
            return A.const(parse_q(e))
        try:
            return env[e]
        except KeyError:
            raise Refused("evaluation", detail=f"name {e!r} is neither declared nor given") from None
    if isinstance(e, int) and not isinstance(e, bool):
        return A.const(Fraction(e))
    if not isinstance(e, (list, tuple)) or not e:
        raise Refused("declared equation form", detail=f"{e!r} is not an expression")
    op = e[0]
    if op not in _ADMITTED:
        raise Refused("declared equation form",
                      detail=f"function {op!r} is outside the admitted set: {sorted(_ADMITTED)}")
    if op == "pow":
        if len(e) != 3:
            raise Refused("declared equation form", detail="pow takes a base and an exponent")
        n = e[2]
        if isinstance(n, str) and _INTRE.match(n):
            n = int(n)
        elif not (isinstance(n, int) and not isinstance(n, bool)):
            raise Refused("declared equation form",
                          detail=f"exponent {n!r} is not a dimensionless integer literal; "
                                 "a dimensioned or computed exponent is refused")
        return A.pow(ev(e[1], env, A), n)
    lo, hi = _ARITY[op]
    if len(e) - 1 < lo or (hi is not None and len(e) - 1 > hi):
        raise Refused("declared equation form", detail=f"{op!r} given {len(e) - 1} arguments")
    args = [ev(a, env, A) for a in e[1:]]
    if op in ("+", "*", "min", "max"):
        f = {"+": A.add, "*": A.mul, "min": A.min, "max": A.max}[op]
        r = args[0]
        for a in args[1:]:
            r = f(r, a)
        return r
    if op == "-":
        return A.sub(*args)
    if op == "/":
        return A.div(*args)
    return {"neg": A.neg, "abs": A.abs, "sqrt": A.sqrt}[op](args[0])


class _Exact:
    """Exact rational arithmetic over fractions.Fraction."""

    def const(self, q): return q
    def add(self, a, b): return a + b
    def sub(self, a, b): return a - b
    def mul(self, a, b): return a * b
    def neg(self, a): return -a
    def abs(self, a): return abs(a)
    def min(self, a, b): return min(a, b)
    def max(self, a, b): return max(a, b)

    def box(self, lo, hi, name):
        if lo != hi:
            raise Refused("evaluation", detail=f"{name} is a range, not a value")
        return lo

    def div(self, a, b):
        if b == 0:
            raise Domain("division by zero")
        return a / b

    def pow(self, a, n):
        if n < 0 and a == 0:
            raise Domain("a negative power of zero")
        return a ** n

    def sqrt(self, a):
        if a < 0:
            raise Domain("the square root of a negative number")
        n, d = math.isqrt(a.numerator), math.isqrt(a.denominator)
        if n * n == a.numerator and d * d == a.denominator:
            return Fraction(n, d)
        raise NotRational(f"the square root of {a} is not rational")


EXACT = _Exact()

# ==== interval library ====
_INF = math.inf


def _dn(x):
    return x if type(x) is Fraction else math.nextafter(x, -_INF)


def _up(x):
    return x if type(x) is Fraction else math.nextafter(x, _INF)


class Iv:
    """A closed interval [lo, hi].  Fraction ends are exact; float ends are outward-rounded."""
    __slots__ = ("lo", "hi")

    def __init__(self, lo, hi):
        if lo != lo:
            lo = -_INF
        if hi != hi:
            hi = _INF
        if lo > hi:
            raise Domain(f"an empty interval [{lo}, {hi}]")
        self.lo, self.hi = lo, hi

    def __repr__(self):
        return f"[{self.lo}, {self.hi}]"

    def is_zero(self):
        return self.lo == 0 and self.hi == 0

    def contains(self, x):
        return self.lo <= x <= self.hi


def iv_q(q, exact):
    """The tightest interval of the arithmetic around the rational q."""
    q = Fraction(q)
    if exact:
        return Iv(q, q)
    try:
        f = float(q)
    except OverflowError:
        return Iv(-_INF, -1.7e308) if q < 0 else Iv(1.7e308, _INF)
    fq = Fraction(f) if not math.isinf(f) else None
    lo = f if fq is not None and fq <= q else math.nextafter(f, -_INF)
    hi = f if fq is not None and fq >= q else math.nextafter(f, _INF)
    return Iv(lo, hi)


def iv_add(a, b):
    return Iv(_dn(a.lo + b.lo), _up(a.hi + b.hi))


def iv_sub(a, b):
    return Iv(_dn(a.lo - b.hi), _up(a.hi - b.lo))


def iv_neg(a):
    return Iv(-a.hi, -a.lo)


def _zero(x):
    return Fraction(0) if type(x) is Fraction else 0.0


def _m(x, y):
    return _zero(x) if (x == 0 or y == 0) else x * y


def iv_mul(a, b):
    if a.is_zero() or b.is_zero():
        z = _zero(a.lo)
        return Iv(z, z)
    ps = [_m(a.lo, b.lo), _m(a.lo, b.hi), _m(a.hi, b.lo), _m(a.hi, b.hi)]
    return Iv(_dn(min(ps)), _up(max(ps)))


def iv_div(a, b):
    if b.lo <= 0 <= b.hi:
        raise Domain(f"division by an interval containing zero {b}")
    qs = [a.lo / b.lo, a.lo / b.hi, a.hi / b.lo, a.hi / b.hi]
    if any(q != q for q in qs):
        return Iv(-_INF, _INF)
    return Iv(_dn(min(qs)), _up(max(qs)))


def _pw(x, n, down):
    """x ** n for x >= 0 and n >= 1, rounded down or up."""
    if type(x) is Fraction:
        return x ** n
    r = 1.0
    for _ in range(n):
        r = math.nextafter(r * x, -_INF if down else _INF)
    return r


def iv_pow(a, n):
    one = Fraction(1) if type(a.lo) is Fraction else 1.0
    if n == 0:
        return Iv(one, one)
    if n < 0:
        return iv_div(Iv(one, one), iv_pow(a, -n))
    if a.lo >= 0:
        return Iv(_pw(a.lo, n, True), _pw(a.hi, n, False))
    if a.hi <= 0:
        if n % 2:
            return Iv(-_pw(-a.lo, n, False), -_pw(-a.hi, n, True))
        return Iv(_pw(-a.hi, n, True), _pw(-a.lo, n, False))
    if n % 2:
        return Iv(-_pw(-a.lo, n, False), _pw(a.hi, n, False))
    return Iv(_zero(a.lo), _pw(max(-a.lo, a.hi), n, False))


SQRT_BITS = 64


def _qsqrt(q, up):
    """A rational bound on sqrt(q) for a rational q >= 0, within 2**-SQRT_BITS / denominator."""
    s = (q.numerator * q.denominator) << (2 * SQRT_BITS)
    r = math.isqrt(s)
    if up and r * r != s:
        r += 1
    return Fraction(r, q.denominator << SQRT_BITS)


def iv_sqrt(a):
    if a.lo < 0:
        raise Domain(f"the square root of an interval reaching below zero {a}")
    lo = _qsqrt(a.lo, False) if type(a.lo) is Fraction else max(0.0, _dn(math.sqrt(a.lo)))
    if type(a.hi) is Fraction:
        hi = _qsqrt(a.hi, True)
    else:
        hi = _up(math.sqrt(a.hi))
    return Iv(lo, hi)


def iv_min(a, b):
    return Iv(min(a.lo, b.lo), min(a.hi, b.hi))


def iv_max(a, b):
    return Iv(max(a.lo, b.lo), max(a.hi, b.hi))


def iv_abs(a):
    if a.lo >= 0:
        return a
    if a.hi <= 0:
        return iv_neg(a)
    return Iv(_zero(a.lo), max(-a.lo, a.hi))


def iv_hull(a, b):
    return Iv(min(a.lo, b.lo), max(a.hi, b.hi))


CHIP = False    # With CHIP = False the box-model check and the piece enclosures evaluate in rational-ended intervals (exact
                # where the argument is an exact square, 0 among them), so an exact 0 is never widened by an ulp; a widened 0
                # made, for example, the square root of a sum of zeros a domain fault.  CHIP = True selects the float library
                # with one-ulp widening instead, for a target that computes in floating point only.


def _check_alg():
    return IvAlg(not CHIP)


class IvAlg:
    """Interval arithmetic as an algebra for ev(): exact=True for Fraction ends, False for floats."""

    def __init__(self, exact):
        self.exact = exact

    def const(self, q): return iv_q(q, self.exact)

    def box(self, lo, hi, name):
        a, b = iv_q(lo, self.exact), iv_q(hi, self.exact)
        return Iv(a.lo, b.hi)

    add, sub, mul = staticmethod(iv_add), staticmethod(iv_sub), staticmethod(iv_mul)
    div, neg, pow = staticmethod(iv_div), staticmethod(iv_neg), staticmethod(iv_pow)
    sqrt, abs = staticmethod(iv_sqrt), staticmethod(iv_abs)
    min, max = staticmethod(iv_min), staticmethod(iv_max)
# ==== end interval library ====


# ---------------------------------------------------------------- derivatives: hyper-dual jets over intervals

class _J:
    """f, df/da, df/db and d2f/da db, each an interval enclosure over the box."""
    __slots__ = ("v", "a", "b", "ab")

    def __init__(self, v, a, b, ab):
        self.v, self.a, self.b, self.ab = v, a, b, ab

    def flat(self):
        return self.a.is_zero() and self.b.is_zero() and self.ab.is_zero()


class _JetAlg:
    """Forward differentiation of the expression tree in two directions a and b (a == b gives f'')."""

    def __init__(self, exact, va, vb):
        self.I, self.va, self.vb, self.same = IvAlg(exact), va, vb, va == vb
        self.z = self.I.const(Fraction(0))
        self.one = self.I.const(Fraction(1))

    def const(self, q):
        return _J(self.I.const(q), self.z, self.z, self.z)

    def box(self, lo, hi, name):
        return _J(self.I.box(lo, hi, name), self.one if name == self.va else self.z,
                  self.one if name == self.vb else self.z, self.z)

    def add(self, f, g):
        return _J(iv_add(f.v, g.v), iv_add(f.a, g.a), iv_add(f.b, g.b), iv_add(f.ab, g.ab))

    def sub(self, f, g):
        return _J(iv_sub(f.v, g.v), iv_sub(f.a, g.a), iv_sub(f.b, g.b), iv_sub(f.ab, g.ab))

    def neg(self, f):
        return _J(iv_neg(f.v), iv_neg(f.a), iv_neg(f.b), iv_neg(f.ab))

    def mul(self, f, g):
        M, A = iv_mul, iv_add
        ab = A(A(M(f.ab, g.v), M(f.a, g.b)), A(M(f.b, g.a), M(f.v, g.ab)))
        return _J(M(f.v, g.v), A(M(f.a, g.v), M(f.v, g.a)), A(M(f.b, g.v), M(f.v, g.b)), ab)

    def _chain(self, f, v, d1, d2):
        return _J(v, iv_mul(d1, f.a), iv_mul(d1, f.b),
                  iv_add(iv_mul(iv_mul(d2, f.a), f.b), iv_mul(d1, f.ab)))

    def div(self, f, g):
        r = iv_div(self.one, g.v)
        d1 = iv_neg(iv_mul(r, r))
        d2 = iv_mul(self.I.const(Fraction(2)), iv_mul(iv_mul(r, r), r))
        return self.mul(f, self._chain(g, r, d1, d2))

    def pow(self, f, n):
        if n == 0:
            return self.const(Fraction(1))
        if n == 1:
            return f
        d1 = iv_mul(self.I.const(Fraction(n)), iv_pow(f.v, n - 1))
        d2 = iv_mul(self.I.const(Fraction(n * (n - 1))), iv_pow(f.v, n - 2))
        return self._chain(f, iv_pow(f.v, n), d1, d2)

    def sqrt(self, f):
        s = iv_sqrt(f.v)
        if f.flat():
            return _J(s, self.z, self.z, self.z)
        if s.lo <= 0:
            raise Domain("the square root is not differentiable where its argument reaches zero")
        d1 = iv_div(self.one, iv_mul(self.I.const(Fraction(2)), s))
        d2 = iv_neg(iv_div(self.one, iv_mul(self.I.const(Fraction(4)), iv_mul(s, f.v))))
        return self._chain(f, s, d1, d2)

    def _kink(self, v, f, g, convex_kink):
        """Both branches where the argument straddles a kink: the first
        derivative is the hull of the two branches' (sound for monotonicity: the function is Lipschitz with
        its derivative almost everywhere one of the two); the second derivative is left unbounded on both
        sides, so no convexity or concavity is certified through a straddled kink (the min of two convex
        pieces need not be convex); the claim then goes to the box servant.  Two constant branches stay
        constant."""
        if f.flat() and g.flat():
            return _J(v, self.z, self.z, self.z)
        return _J(v, iv_hull(f.a, g.a), iv_hull(f.b, g.b), Iv(-_INF, _INF))

    def min(self, f, g):
        if f.v.hi <= g.v.lo:
            return f
        if g.v.hi <= f.v.lo:
            return g
        return self._kink(iv_min(f.v, g.v), f, g, False)

    def max(self, f, g):
        if f.v.lo >= g.v.hi:
            return f
        if g.v.lo >= f.v.hi:
            return g
        return self._kink(iv_max(f.v, g.v), f, g, True)

    def abs(self, f):
        if f.v.lo >= 0:
            return f
        if f.v.hi <= 0:
            return self.neg(f)
        return self.max(f, self.neg(f))


# ---------------------------------------------------------------- declarations

class _Env(dict):
    """Names to values in one algebra; definitions are evaluated lazily, on first reference."""

    def __init__(self, decl, A, vals):
        super().__init__(vals)
        self.decl, self.A = decl, A

    def __missing__(self, k):
        d = self.decl.defmap.get(k)
        if d is None:
            raise KeyError(k)
        v = ev(d["expr"], self, self.A)
        self[k] = v
        return v


class Decl:
    """A compiled declaration: quantities with units, ordered definitions, named laws; units checked."""

    def __init__(self, d):
        if not isinstance(d, dict):
            raise Refused("declaration", detail="a declaration is an object")
        self.source = d
        self.q = {}
        for name, u in (d.get("quantities") or {}).items():
            ustr = u.get("unit") if isinstance(u, dict) else u
            fac, dims = unit(ustr)
            self.q[name] = {"unit": ustr or "1", "fac": fac, "dims": dims}
        denv = {n: v["dims"] for n, v in self.q.items()}
        self.defmap, self.defs = {}, []
        for item in d.get("definitions") or []:
            name = item.get("name")
            if name in self.q or name in self.defmap:
                raise Refused("declaration", law=name, detail="a name declared twice")
            fac, dims = unit(item.get("unit"))
            got = self._dims(item.get("expr"), denv, name)
            if got != _DimAlg.P and got != dims:
                raise Refused("units", law=name,
                              detail=f"the expression has dimension {_dimstr(got)}, "
                                     f"the declared unit {item.get('unit')!r} is {_dimstr(dims)}")
            rec = {"name": name, "expr": item["expr"], "unit": item.get("unit") or "1", "fac": fac, "dims": dims}
            self.defmap[name] = rec
            self.defs.append(rec)
            denv[name] = dims
        self.laws, self.law_order = {}, []
        for item in d.get("laws") or []:
            name, rel = item.get("name"), item.get("rel")
            if not isinstance(name, str) or not name:
                raise Refused("declaration", detail=f"a law has no name: {rel!r}")
            if name in self.laws:
                raise Refused("declaration", law=name, detail="two laws have this name")
            if not (isinstance(rel, (list, tuple)) and len(rel) == 3 and rel[0] in _RELS):
                raise Refused("declared equation form", law=name, detail=f"{rel!r} is not a law [rel, lhs, rhs]")
            dl, dr = self._dims(rel[1], denv, name), self._dims(rel[2], denv, name)
            try:
                dims = _DimAlg()._same(dl, dr, "the two sides")
            except _DimMismatch as ex:
                raise Refused("units", law=name, detail=f"unit mismatch: {ex}") from None
            ru = item.get("unit")
            if ru is None:
                ru = next((self._unit_of(s) for s in (rel[1], rel[2]) if self._unit_of(s)), None)
            fac, udims = unit(ru)
            if dims != _DimAlg.P and udims != dims:
                fac, ru = Fraction(1), _dimstr(dims) + " (SI)"
            self.laws[name] = {"name": name, "rel": rel, "fac": fac, "unit": ru or "1", "dims": dims}
            self.law_order.append(name)

    def _unit_of(self, s):
        if isinstance(s, str):
            if s in self.q:
                return self.q[s]["unit"]
            if s in self.defmap:
                return self.defmap[s]["unit"]
        return None

    def _dims(self, e, denv, law):
        try:
            return ev(e, denv, _DimAlg())
        except _DimMismatch as ex:
            raise Refused("units", law=law, detail=f"unit mismatch: {ex}") from None
        except Refused as ex:
            ex.law = ex.law or law
            raise

    def dims_of(self, e, law=None):
        denv = {n: v["dims"] for n, v in self.q.items()}
        denv.update({n: v["dims"] for n, v in self.defmap.items()})
        return self._dims(e, denv, law)

    def target_unit(self, target):
        """(factor, unit string) of what is asked: a definition's or quantity's declared unit, else SI."""
        if isinstance(target, str) and (target in self.defmap or target in self.q):
            r = self.defmap.get(target) or self.q[target]
            return r["fac"], r["unit"]
        return Fraction(1), _dimstr(self.dims_of(target)) + " (SI)"

    def held_si(self, held):
        out = {}
        for n, v in (held or {}).items():
            if n not in self.q:
                raise Refused("given", detail=f"{n!r} is given but not declared as a quantity")
            out[n] = parse_q(v) * self.q[n]["fac"]
        return out

    def box(self, held, world):
        """The world's bounds in each variable's declared unit; an end is "n/d" or an expression in the given."""
        hs, out = self.held_si(held), {}
        for v, ends in (world or {}).items():
            if v not in self.q:
                raise Refused("world", detail=f"{v!r} is bounded but not declared as a quantity")
            if not (isinstance(ends, (list, tuple)) and len(ends) == 2):
                raise Refused("world", detail=f"the bound of {v!r} is not [lo, hi]")
            r = []
            for e in ends:
                if isinstance(e, (str, int)) and (isinstance(e, int) or _QRE.match(e)):
                    r.append(parse_q(e))
                    continue
                dims = self.dims_of(e, law=f"bound of {v}")
                if dims != _DimAlg.P and dims != self.q[v]["dims"]:
                    raise Refused("units", law=f"bound of {v}", detail="a bound's unit is not the variable's")
                try:
                    r.append(ev(e, hs, EXACT) / self.q[v]["fac"])
                except (Domain, NotRational) as ex:
                    raise Refused("world", law=f"bound of {v}", detail=f"the bound has no exact value: {ex}") from None
            if r[0] > r[1]:
                raise Refused("world", detail=f"the bound of {v!r} is empty: {r[0]} > {r[1]}")
            out[v] = tuple(r)
        return out

    def env(self, A, held_si, piece):
        """Values for evaluation: the given as constants, the piece's variables as boxes (SI)."""
        vals = {n: A.const(q) for n, q in held_si.items() if n not in piece}
        for v, (lo, hi) in piece.items():
            f = self.q[v]["fac"]
            vals[v] = A.box(lo * f, hi * f, v)
        return _Env(self, A, vals)


def compile_decl(d):
    return d if isinstance(d, Decl) else Decl(d)


def core_id():
    """The core's identity for a link's checked_by: the hash of this file."""
    with open(__file__, "rb") as fh:
        return "core@" + hashlib.sha256(fh.read()).hexdigest()[:16]


# ---------------------------------------------------------------- verdicts

def _ok(standing, check, bound, **detail):
    return {"verdict": "accepted", "standing": standing, "check": check, "bound": bound,
            "refusal": None, "request": None, "detail": detail}


def _no(check, ex, **detail):
    return {"verdict": "refused", "standing": None, "check": check, "bound": None,
            "refusal": ex.as_refusal(), "request": None, "detail": detail}


def _und(check, why, would_settle, **detail):
    req = {"why": why, "would_settle": would_settle}
    req.update(detail.pop("request_fields", {}))
    return {"verdict": "undecided", "standing": "UNDECIDED", "check": check, "bound": None,
            "refusal": None, "request": req, "detail": detail}


def _pt(point):
    return {k: q2s(v) for k, v in point.items()}


def _out(x, fac):
    """A value in SI (Fraction or Iv) to the declared unit."""
    if isinstance(x, Iv):
        if fac == 1:
            return x
        return iv_div(x, iv_q(fac, type(x.lo) is Fraction))
    return x / fac


def _bstr(x):
    return [_qf(x.lo), _qf(x.hi)] if isinstance(x, Iv) else q2s(x)


def _only_completes(chk, D, held, given):
    """Evidence may give figures for what a question leaves open.  It may not name what the declaration does not
    hold, nor give another figure for a quantity that the question fixes.  given: {name: (lo, hi)}."""
    for v, (a, b) in given.items():
        if v not in D.q:
            raise Refused(chk, step="the question", given={v: [q2s(a), q2s(b)]},
                          detail=f"the evidence gives a figure for {v!r}, which is not a declared quantity")
        if v in held and not (a == b == parse_q(held[v])):
            raise Refused(chk, step="the question", law=f"the figure given for {v}", given={v: [q2s(a), q2s(b)]},
                          detail=f"the evidence changes {v}, which the question fixes at {q2s(parse_q(held[v]))}")


# ---------------------------------------------------------------- substitution: values and models

def value_of(decl, target, held):
    """The exact value of target at the given (in target's declared unit); raises NotRational if irrational."""
    D = compile_decl(decl)
    fac, _ = D.target_unit(target)
    return ev(target, D.env(EXACT, D.held_si(held), {}), EXACT) / fac


def check_value(decl, target, held, claim):
    """A claimed rational value, checked by substitution in exact rationals.  EXACT."""
    chk = "substitution, rational"
    try:
        D = compile_decl(decl)
        c = parse_q(claim)
        v = value_of(D, target, held)
    except Refused as ex:
        return _no(chk, ex)
    except NotRational as ex:
        return _und(chk, str(ex), "an enclosure (a bound with its cover of pieces)")
    except Domain as ex:
        return _no(chk, Refused(chk, law=str(target), detail=str(ex)))
    if c != v:
        return _no(chk, Refused(chk, law=str(target), given=held, amount=q2s(c - v),
                                detail=f"the claim exceeds the value by the amount (value {q2s(v)})"))
    return _ok("EXACT", chk, q2s(v))


def _law_diff(rel):
    """g with the law holding iff g >= 0 (or > 0 when strict); for == both directions."""
    op, l, r = rel
    if op in (">=", ">"):
        return [(["-", l, r], op == ">")]
    if op in ("<=", "<"):
        return [(["-", r, l], op == "<")]
    return [(["-", l, r], False), (["-", r, l], False)]


def _holds_exact(rel, env, delta=Fraction(0)):
    """(holds, amount short) for one law at a point, exactly; delta relaxes it (a delta-weakened law)."""
    short = Fraction(0)
    ok = True
    for g, strict in _law_diff(rel):
        gv = ev(g, env, EXACT) + delta
        if gv < 0 or (strict and gv == 0):
            ok = False
            short = max(short, -gv)
    return ok, short


def _among(chk, given, choices):
    """Where a question gives the choices for a quantity, evidence takes one of them.  given: {name: (lo, hi)}."""
    for v, (a, b) in given.items():
        if v in (choices or {}) and not (a == b and a in {parse_q(x) for x in choices[v]}):
            raise Refused(chk, step="the question", law=f"the choices for {v}", given={v: [q2s(a), q2s(b)]},
                          detail=f"the evidence gives {v} a figure that is not one of the question's choices")


def check_model(decl, laws, held, point=None, box_model=None, world=None, delta=None, choices=None):
    """A model checked by substitution: a rational point (EXACT) or a small box over which every law holds
    (MEASURED, the box).  A delta-sat point that holds only the delta-weakened laws earns MEASURED with delta.
    choices: {name: [value, ...]}, for quantities that may take only those values."""
    chk = "substitution, rational" if box_model is None else "substitution, interval over the box"
    try:
        D = compile_decl(decl)
        laws = list(laws or D.law_order)
        hs = D.held_si(held)
        bx = D.box(held, world) if world else {}
        if box_model is not None:
            piece = {v: (parse_q(a), parse_q(b)) for v, (a, b) in box_model.items()}
            for v, (a, b) in piece.items():
                if a > b:
                    raise Refused(chk, step="the box", given={v: [q2s(a), q2s(b)]}, detail="an empty interval")
            _only_completes(chk, D, held or {}, piece)
            _among(chk, piece, choices)
            for v, (a, b) in piece.items():
                if v in bx and not (bx[v][0] <= a <= b <= bx[v][1]):
                    raise Refused(chk, law=f"world bound of {v}", given={v: [q2s(a), q2s(b)]},
                                  detail="the model's box leaves the world")
            A = _check_alg()
            env = D.env(A, hs, piece)
            for name in laws:
                for g, strict in _law_diff(D.laws[name]["rel"]):
                    try:
                        gi = ev(g, env, A)
                    except Domain as ex:
                        raise Refused(chk, law=name, detail=str(ex)) from None
                    if not (gi.lo > 0 or (gi.lo >= 0 and not strict)):
                        raise Refused(chk, law=name, given={k: [q2s(a), q2s(b)] for k, (a, b) in piece.items()},
                                      detail=f"the law is not shown to hold over the whole box ({gi})")
            return _ok("MEASURED", chk, {k: [q2s(a), q2s(b)] for k, (a, b) in piece.items()})
        pt = {v: parse_q(x) for v, x in (point or {}).items()}
        _only_completes(chk, D, held or {}, {v: (x, x) for v, x in pt.items()})
        _among(chk, {v: (x, x) for v, x in pt.items()}, choices)
        for v, x in pt.items():
            if v in bx and not (bx[v][0] <= x <= bx[v][1]):
                raise Refused(chk, law=f"world bound of {v}", given=_pt(pt), detail="the model leaves the world")
        env = D.env(EXACT, {**hs, **{v: x * D.q[v]["fac"] for v, x in pt.items() if v in D.q}}, {})
        broken = []
        for name in laws:
            try:
                ok, short = _holds_exact(D.laws[name]["rel"], env)
            except Domain as ex:
                raise Refused(chk, law=name, given=_pt(pt), detail=str(ex)) from None
            if not ok:
                broken.append((name, short))
        if not broken:
            return _ok("EXACT", chk, _pt(pt))
        if delta is not None:
            dq = parse_q(delta)
            if all(_holds_exact(D.laws[n]["rel"], env, dq)[0] for n, _ in broken):
                return {**_ok("MEASURED", "substitution, rational; held only delta-weakened", _pt(pt),
                              delta=q2s(dq), weakened=[n for n, _ in broken]),
                        "request": {"why": "a model of the weakened problem only",
                                    "would_settle": "a model of the constraints as declared"}}
        name, short = broken[0]
        L = D.laws[name]
        raise Refused(chk, law=name, given=_pt(pt), amount=q2s(short / L["fac"]),
                      detail=f"short by the amount in {L['unit']}; laws broken: {[n for n, _ in broken]}")
    except Refused as ex:
        return _no(chk, ex)
    except NotRational as ex:
        return _und(chk, str(ex), "an interval model (a small box) or a rational point")


# ---------------------------------------------------------------- linear constraints: Farkas and the dual

def _mat(A):
    return [[parse_q(x) for x in row] for row in A]


def _vec(v):
    return [parse_q(x) for x in v]


def check_farkas(A, b, y):
    """'No x with A x <= b' (x free), by multipliers: y >= 0, y^T A = 0, y^T b < 0.  EXACT."""
    chk = "Farkas multipliers, rational"
    try:
        A, b, y = _mat(A), _vec(b), _vec(y)
        if len(y) != len(A) or len(b) != len(A):
            raise Refused(chk, step="shape", detail="y, b and the rows of A differ in length")
        for i, yi in enumerate(y):
            if yi < 0:
                raise Refused(chk, step="y >= 0", law=f"row {i}", amount=q2s(yi), detail="a multiplier is negative")
        for j in range(len(A[0]) if A else 0):
            s = sum(y[i] * A[i][j] for i in range(len(A)))
            if s != 0:
                raise Refused(chk, step="y^T A = 0", law=f"column {j}", amount=q2s(s),
                              detail="the combination of the rows leaves this column")
        s = sum(yi * bi for yi, bi in zip(y, b))
        if s >= 0:
            raise Refused(chk, step="y^T b < 0", amount=q2s(s), detail="the combination of the bounds is not negative")
    except Refused as ex:
        return _no(chk, ex)
    return _ok("EXACT", chk, "none", combination=q2s(s))


def check_lp_optimum(A, b, c, x, y, c0="0"):
    """'max c^T x + c0 subject to A x <= b' (x free) at x*, by the dual: A x* <= b, y >= 0, A^T y = c,
    b^T y = c^T x*.  Weak duality then bounds every feasible point.  EXACT, the value c^T x* + c0."""
    chk = "LP optimum by the dual, rational"
    try:
        A, b, c, x, y, c0 = _mat(A), _vec(b), _vec(c), _vec(x), _vec(y), parse_q(c0)
        m, n = len(A), len(c)
        if len(b) != m or len(y) != m or len(x) != n or any(len(r) != n for r in A):
            raise Refused(chk, step="shape", detail="the shapes of A, b, c, x and y do not agree")
        for i in range(m):
            ax = sum(A[i][j] * x[j] for j in range(n))
            if ax > b[i]:
                raise Refused(chk, step="A x <= b", law=f"row {i}", amount=q2s(ax - b[i]),
                              detail="the model breaks this row by the amount")
        for i, yi in enumerate(y):
            if yi < 0:
                raise Refused(chk, step="y >= 0", law=f"row {i}", amount=q2s(yi), detail="a dual value is negative")
        for j in range(n):
            s = sum(A[i][j] * y[i] for i in range(m))
            if s != c[j]:
                raise Refused(chk, step="A^T y = c", law=f"column {j}", amount=q2s(s - c[j]),
                              detail="the dual does not reproduce the objective in this column")
        by, cx = sum(bi * yi for bi, yi in zip(b, y)), sum(ci * xi for ci, xi in zip(c, x))
        if by != cx:
            raise Refused(chk, step="b^T y = c^T x", amount=q2s(by - cx), detail="a duality gap of the amount")
    except Refused as ex:
        return _no(chk, ex)
    return _ok("EXACT", chk, q2s(cx + c0))


class _Aff:
    """Affine forms {var: coefficient, "": constant} over the declared-unit variables."""

    def __init__(self, D, variables):
        self.D, self.vars = D, set(variables)

    def const(self, q): return {"": q}

    @staticmethod
    def _c(a):
        return set(a) <= {""}

    def add(self, a, b):
        r = dict(a)
        for k, v in b.items():
            r[k] = r.get(k, 0) + v
        return r

    def neg(self, a): return {k: -v for k, v in a.items()}
    def sub(self, a, b): return self.add(a, self.neg(b))

    def mul(self, a, b):
        if self._c(a):
            a, b = b, a
        if not self._c(b):
            raise Refused("linear form", detail="a product of two unknowns is not linear")
        k = b.get("", Fraction(0))
        return {n: v * k for n, v in a.items()}

    def div(self, a, b):
        if not self._c(b) or b.get("", 0) == 0:
            raise Refused("linear form", detail="division by an unknown or by zero is not linear")
        return {n: v / b[""] for n, v in a.items()}

    def pow(self, a, n):
        if n == 1:
            return a
        if not self._c(a):
            raise Refused("linear form", detail="a power of an unknown is not linear")
        return {"": EXACT.pow(a.get("", Fraction(0)), n)}

    def _const_only(self, f, *xs):
        if not all(self._c(x) for x in xs):
            raise Refused("linear form", detail="sqrt, abs, min and max of an unknown are not linear")
        return {"": f(*[x.get("", Fraction(0)) for x in xs])}

    def sqrt(self, a): return self._const_only(EXACT.sqrt, a)
    def abs(self, a): return self._const_only(abs, a)
    def min(self, a, b): return self._const_only(min, a, b)
    def max(self, a, b): return self._const_only(max, a, b)


def linear_form(decl, held, variables, laws=None, objective=None, sense="max", world=None, delta=None):
    """The stated normal form: maximise c^T x (+ c0) subject to A x <= b, x free, in the variables' declared
    units and the laws' SI units.  Rows in law order; a <= law is one row, >= is negated, == is two rows
    (the law, then the law reversed); a strict inequality is not admitted (declare it non-strict with a
    declared slack).  Minimising is maximising the negated objective (c and c0 negated).  world: the range of any of
    the variables, as two further rows for each, in the order of the variables (the upper end, then the lower).
    delta: the amount, in SI units, by which each law may be missed; the ranges may not."""
    D = compile_decl(decl)
    variables = list(variables)
    for v in variables:
        if v not in D.q:
            raise Refused("linear form", detail=f"{v!r} is not a declared quantity")
    hs = D.held_si(held)
    alg = _Aff(D, variables)
    vals = {n: {"": q} for n, q in hs.items() if n not in variables}
    vals.update({v: {v: D.q[v]["fac"]} for v in variables})
    env = _Env(D, alg, vals)
    A, b, rows = [], [], []
    for name in (laws or D.law_order):
        op, l, r = D.laws[name]["rel"]
        if op in ("<", ">"):
            raise Refused("linear form", law=name, detail="a strict inequality is not admitted in the normal form")
        g = ev(["-", l, r], env, alg)
        forms = {"<=": [(g, name)], ">=": [(alg.neg(g), name)], "==": [(g, name), (alg.neg(g), name + " (reversed)")]}[op]
        for gg, nm in forms:
            A.append([gg.get(v, Fraction(0)) for v in variables])
            b.append(-gg.get("", Fraction(0)) + parse_q(delta or 0))
            rows.append(nm)
    box = D.box(held, world)
    for v in variables:
        if v in box:
            for k, end, nm in ((1, box[v][1], "upper end"), (-1, -box[v][0], "lower end")):
                A.append([Fraction(k if u == v else 0) for u in variables])
                b.append(end)
                rows.append(f"the range of {v}, {nm}")
    c, c0 = [Fraction(0)] * len(variables), Fraction(0)
    if objective is not None:
        fac, _ = D.target_unit(objective)
        o = ev(objective, env, alg)
        o = {k: v / fac for k, v in o.items()}
        s = 1 if sense == "max" else -1
        c = [s * o.get(v, Fraction(0)) for v in variables]
        c0 = s * o.get("", Fraction(0))
    S = lambda M: [[q2s(x) for x in row] for row in M]
    return {"A": S(A), "b": [q2s(x) for x in b], "c": [q2s(x) for x in c], "c0": q2s(c0),
            "vars": variables, "rows": rows, "sense": sense}


# ---------------------------------------------------------------- the worst case over a box

def extremum(decl, target, held, world, sense="min", cap=12, arith="rational"):
    """The least (or greatest) of target over the world box, found and certified by the core alone when the
    derivative signs allow: a coordinate whose first partial derivative over the whole box has a definite
    sign is fixed at the end the sign names (monotone); a coordinate whose second partial derivative is <= 0
    over the box (for the least; >= 0 for the greatest) has its extreme at one of its ends; if the mixed
    partials among those coordinates are zero over the box the target is separable in them and each end is
    chosen by one comparison, else the ends are enumerated (up to 2**cap vertices).  The derivative
    intervals are computed by forward differentiation of the expression tree, in rational-ended interval
    arithmetic (arith="rational", the square root enclosed by integer square roots) or in the outward-rounded
    float library (arith="float"); a definite sign is a proof either way.  The value at the extreme vertex is
    exact when it is rational (EXACT) and an enclosure otherwise (MEASURED).  Returns a verdict with
    detail["argmin"] (a vertex, declared units), detail["placed"] and detail["structure"].  The target at argmin is at
    most the upper end of the bound (for the greatest, at least its lower end).  placed says whether argmin was shown to
    be where the extreme lies: values known only as enclosures may overlap, and their order is then not known.
    detail["places"] lists every vertex at which the extreme may lie."""
    chk = "worst case over the box: derivative signs, then the value at the vertex"
    try:
        D = compile_decl(decl)
        hs, box = D.held_si(held), D.box(held, world)
        fac, ustr = D.target_unit(target)
        expr = target if sense == "min" else ["neg", target]
        exact_iv = arith != "float"
        names = sorted(box)
        fixed, concave, structure = {}, [], {}
        try:
            ev(expr, D.env(IvAlg(exact_iv), hs, box), IvAlg(exact_iv))   # continuity: no domain fault on the box
        except Domain as ex:
            return _und(chk, f"the target is not shown defined over the whole box: {ex}",
                        "a narrower box, or a cover from a constraint servant")
        for v in names:
            lo, hi = box[v]
            if lo == hi:
                fixed[v] = lo
                structure[v] = "a point"
                continue
            J = _JetAlg(exact_iv, v, v)
            try:
                j = ev(expr, D.env(J, hs, box), J)
            except (Domain, NotDifferentiable) as ex:
                return _und(chk, f"no derivative enclosure in {v}: {ex}",
                            "a cover from a constraint servant showing no point of the box below a claimed value")
            if j.a.lo >= 0:
                fixed[v], structure[v] = lo, f"monotone (derivative in {_bstr(j.a)}), the lower end"
            elif j.a.hi <= 0:
                fixed[v], structure[v] = hi, f"monotone (derivative in {_bstr(j.a)}), the upper end"
            elif j.ab.hi <= 0:
                concave.append(v)
                structure[v] = (f"not monotone (derivative in {_bstr(j.a)}); "
                                f"{'concave' if sense == 'min' else 'convex'} (second derivative in "
                                f"{_bstr(j.ab if sense == 'min' else iv_neg(j.ab))}), an end")
            else:
                return _und(chk, f"in {v} the derivative changes sign over the box ({_bstr(j.a)}) and the "
                                 f"second derivative is not of one sign ({_bstr(j.ab)})",
                            "a cover from a constraint servant showing no point of the box below a claimed "
                            "value, with a point attaining it",
                            structure=structure)
        separable = True
        for a, b2 in itertools.combinations(concave, 2):
            J = _JetAlg(exact_iv, a, b2)
            try:
                j = ev(expr, D.env(J, hs, box), J)
            except (Domain, NotDifferentiable):
                separable = False
                break
            if not j.ab.is_zero():
                separable = False
                break

        def fval(pt):
            env_pt = {v: (x, x) for v, x in pt.items()}
            try:
                return ev(expr, D.env(EXACT, {**hs, **{v: x * D.q[v]["fac"] for v, x in pt.items()}}, {}), EXACT)
            except NotRational:
                return ev(expr, D.env(IvAlg(True), hs, env_pt), IvAlg(True))

        def lo_of(x): return x.lo if isinstance(x, Iv) else x
        def hi_of(x): return x.hi if isinstance(x, Iv) else x

        choices = {}
        base = dict(fixed)
        for v in concave:
            base[v] = box[v][0]
        if separable:
            for v in concave:
                fl, fh = fval({**base, v: box[v][0]}), fval({**base, v: box[v][1]})
                if hi_of(fl) <= lo_of(fh):
                    choices[v] = [box[v][0]]
                elif hi_of(fh) <= lo_of(fl):
                    choices[v] = [box[v][1]]
                else:
                    choices[v] = [box[v][0], box[v][1]]
        else:
            choices = {v: [box[v][0], box[v][1]] for v in concave}
        nv = 1
        for v in concave:
            nv *= len(choices[v])
        if nv > 2 ** cap:
            return _und(chk, f"{nv} vertices to compare, above the cap 2**{cap}; not searched beyond",
                        "a cover from a constraint servant", structure=structure)
        best, arg, vals, pts = None, None, [], []
        for combo in itertools.product(*[choices[v] for v in concave]):
            pt = {**fixed, **dict(zip(concave, combo))}
            fv = fval(pt)
            vals.append(fv)
            pts.append(pt)
            if best is None or hi_of(fv) < hi_of(best) or (hi_of(fv) == hi_of(best) and lo_of(fv) < lo_of(best)):
                best, arg = fv, pt
        placed = all(p is arg or hi_of(best) <= lo_of(x) for x, p in zip(vals, pts))
        places = [arg] if placed else [p for x, p in zip(vals, pts) if lo_of(x) <= hi_of(best)]
        if all(not isinstance(x, Iv) for x in vals):
            least, standing = best, "EXACT"
        else:
            least = Iv(min(lo_of(x) for x in vals), min(hi_of(x) for x in vals))
            standing = "MEASURED"
        if sense != "min":
            least = iv_neg(least) if isinstance(least, Iv) else -least
        res = _out(least, fac)
        return _ok(standing, chk, _bstr(res), argmin=_pt(arg), placed=placed, places=[_pt(p) for p in places],
                   structure=structure,
                   separable=separable, vertices=nv, unit=ustr, sense=sense)
    except Refused as ex:
        return _no(chk, ex)


def check_extremum(decl, target, held, world, claim, at=None, sense="min", **kw):
    """A claimed least (or greatest) over the box with the point claimed to attain it."""
    r = extremum(decl, target, held, world, sense, **kw)
    if r["verdict"] != "accepted":
        return r
    chk = r["check"]
    try:
        D = compile_decl(decl)
        box = D.box(held, world)
        if r["standing"] == "EXACT":
            c = parse_q(claim)
            true = parse_q(r["bound"])
            if c != true:
                raise Refused(chk, law=str(target), given=r["detail"]["argmin"], amount=q2s(c - true),
                              detail=f"the claimed {'least' if sense == 'min' else 'greatest'} differs from the "
                                     f"value at the worst point by the amount (certified {r['bound']})")
            if at is not None:
                pt = {v: parse_q(x) for v, x in at.items()}
                if set(pt) != set(box) or any(not (box[v][0] <= pt[v] <= box[v][1]) for v in box):
                    raise Refused(chk, step="the claimed point", given=_pt(pt), detail="not a point of the box")
                if value_of(D, target, {**held, **_pt(pt)}) != true:
                    raise Refused(chk, step="the claimed point", given=_pt(pt),
                                  amount=q2s(value_of(D, target, {**held, **_pt(pt)}) - true),
                                  detail=f"the target at the claimed point is not the worst; the worst is at "
                                         f"{r['detail']['argmin']}")
        else:
            lo, hi = (parse_q(x) for x in claim)
            blo, bhi = (Fraction(x) for x in (r["bound"]))
            if not (lo <= blo and bhi <= hi):
                raise Refused(chk, law=str(target), given=r["detail"]["argmin"],
                              detail=f"the claimed interval does not contain the certified enclosure {r['bound']}")
            if at is not None:
                pt = {v: parse_q(x) for v, x in at.items()}
                if not r["detail"]["placed"] or _pt(pt) != r["detail"]["argmin"]:
                    raise Refused(chk, step="the claimed point", given=_pt(pt),
                                  detail="the value was enclosed, and the point claimed was not shown to be where it lies")
            r = dict(r, bound=[q2s(lo), q2s(hi)])
    except Refused as ex:
        return _no(chk, ex)
    return r


# ---------------------------------------------------------------- covers

def walk_cover(cover, box, cap=200000):
    """The pieces of a cover certificate, checked to cover the box.  Two forms: a bisection tree
    {"split": var, "at": "n/d", "lo": node, "hi": node} | {"leaf": {...}}, which covers by construction
    once every split is checked; or {"pieces": [{"box": {var: [lo, hi]}, ...}, ...]}, checked by a grid of
    every boundary: each grid cell's centre must lie in some piece and every piece inside the box.
    Returns [(step, piece box, leaf data)]."""
    out = []
    if isinstance(cover, dict) and "pieces" in cover:
        pieces = cover["pieces"]
        if not isinstance(pieces, list) or not pieces:
            raise Refused("cover", step="pieces", detail="no pieces")
        for i, p in enumerate(pieces):
            pb = p.get("box") if isinstance(p, dict) else None
            if not isinstance(pb, dict) or set(pb) != set(box):
                raise Refused("cover", step=f"piece {i}", detail="a piece must bound every variable of the box")
            pq = {v: (parse_q(a), parse_q(b2)) for v, (a, b2) in pb.items()}
            for v, (a, b2) in pq.items():
                if not (box[v][0] <= a <= b2 <= box[v][1]):
                    raise Refused("cover", step=f"piece {i}", detail=f"the piece leaves the box in {v}")
            out.append((f"piece {i}", pq, p))
            if len(out) > cap:
                raise Refused("cover", step=f"piece {i}", detail="the piece cap is reached; not checked beyond")
        names = sorted(box)
        cuts = {v: sorted({box[v][0], box[v][1]} | {pc[v][0] for _, pc, _ in out} | {pc[v][1] for _, pc, _ in out})
                for v in names}
        cells = 1
        for v in names:
            cells *= max(1, len(cuts[v]) - 1)
        if cells > cap:
            raise Refused("cover", step="grid", detail=f"{cells} grid cells, above the cap; not checked beyond")
        for combo in itertools.product(*[list(zip(cuts[v][:-1], cuts[v][1:])) or [(box[v][0], box[v][1])]
                                         for v in names]):
            mid = {v: (a + b2) / 2 for v, (a, b2) in zip(names, combo)}
            if not any(all(pc[v][0] <= mid[v] <= pc[v][1] for v in names) for _, pc, _ in out):
                raise Refused("cover", step="the cover",
                              given={v: [q2s(a), q2s(b2)] for v, (a, b2) in zip(names, combo)},
                              detail="this part of the box is in no piece: a piece is missing")
        return out
    stack = [(cover, dict(box), "root")]
    while stack:
        node, piece, path = stack.pop()
        if not isinstance(node, dict):
            raise Refused("cover", step=path, detail="a node is not an object")
        if "split" in node:
            v = node["split"]
            if v not in piece:
                raise Refused("cover", step=path, detail=f"a split on {v!r}, which is not a variable of the box")
            if "lo" not in node or "hi" not in node:
                raise Refused("cover", step=path, detail="a split without both of its halves: a piece is missing")
            at = parse_q(node.get("at"))
            lo, hi = piece[v]
            if not (lo <= at <= hi):
                raise Refused("cover", step=path, detail=f"a split of {v} at {q2s(at)}, outside [{q2s(lo)}, {q2s(hi)}]")
            stack.append((node["hi"], {**piece, v: (at, hi)}, path + "/hi"))
            stack.append((node["lo"], {**piece, v: (lo, at)}, path + "/lo"))
        elif "leaf" in node:
            out.append((path, piece, node["leaf"] or {}))
            if len(out) > cap:
                raise Refused("cover", step=path, detail="the leaf cap is reached; not checked beyond")
        else:
            raise Refused("cover", step=path, detail="a node is neither a split nor a leaf")
    return out


def _piece_enclosure(D, expr, hs, piece, fac, form=None):
    """The core's own enclosure of expr over a piece: naive outward evaluation, intersected with the
    mean-value form when the leaf asks for it.  Raises Domain."""
    A = _check_alg()
    naive = _out(ev(expr, D.env(A, hs, piece), A), fac)
    if form != "mean_value":
        return naive
    centre = {v: ((lo + hi) / 2, (lo + hi) / 2) for v, (lo, hi) in piece.items()}
    mv = _out(ev(expr, D.env(A, hs, centre), A), fac)
    for v, (lo, hi) in piece.items():
        if lo == hi:
            continue
        J = _JetAlg(not CHIP, v, v)
        try:
            g = ev(expr, D.env(J, hs, piece), J).a
        except NotDifferentiable:
            return naive
        c = (lo + hi) / 2
        f = D.q[v]["fac"]
        dx = Iv(iv_q((lo - c) * f, not CHIP).lo, iv_q((hi - c) * f, not CHIP).hi)
        mv = iv_add(mv, _out(iv_mul(g, dx), fac))
    lo, hi = max(naive.lo, mv.lo), min(naive.hi, mv.hi)
    return Iv(lo, hi) if lo <= hi else naive


def check_bound(decl, target, held, world, claim, cover, of="range"):
    """An interval claim on target over the box ("range": every value; "min"/"max": the least/greatest),
    checked from its decomposition: the pieces cover the box, the core evaluates target on each piece in its
    own outward-rounded arithmetic, and the claim must contain the union.  MEASURED, the claim."""
    chk = f"bound by a cover of pieces ({of}), outward-rounded"
    try:
        D = compile_decl(decl)
        hs, box = D.held_si(held), D.box(held, world)
        fac, ustr = D.target_unit(target)
        lo_c, hi_c = (parse_q(x) for x in claim)
        if lo_c > hi_c:
            raise Refused(chk, step="claim", detail="an empty interval")
        pieces = walk_cover(cover, box)
        encs = []
        for step, piece, leaf in pieces:
            try:
                e = _piece_enclosure(D, target, hs, piece, fac, leaf.get("form") if isinstance(leaf, dict) else None)
            except Domain as ex:
                raise Refused(chk, step=step, given={v: [q2s(a), q2s(b)] for v, (a, b) in piece.items()},
                              detail=f"the target is not defined over this piece: {ex}") from None
            encs.append((step, piece, e))
        if of == "range":
            ulo, uhi = min(e.lo for _, _, e in encs), max(e.hi for _, _, e in encs)
        elif of == "min":
            ulo, uhi = min(e.lo for _, _, e in encs), min(e.hi for _, _, e in encs)
        elif of == "max":
            ulo, uhi = max(e.lo for _, _, e in encs), max(e.hi for _, _, e in encs)
        else:
            raise Refused(chk, step="of", detail=f"unknown bound kind {of!r}")
        if math.isinf(ulo) or math.isinf(uhi) or Fraction(ulo) < lo_c or Fraction(uhi) > hi_c:
            side_lo = math.isinf(ulo) or Fraction(ulo) < lo_c
            culprit = (min if side_lo else max)(encs, key=lambda t: t[2].lo if side_lo else t[2].hi)
            amt = (lo_c - Fraction(ulo)) if (side_lo and not math.isinf(ulo)) else (
                Fraction(uhi) - hi_c if not side_lo and not math.isinf(uhi) else None)
            raise Refused(chk, law=str(target), step=culprit[0],
                          given={v: [q2s(a), q2s(b)] for v, (a, b) in culprit[1].items()},
                          amount=q2s(amt) if amt is not None else None,
                          detail=f"the claim is narrower than the pieces' union [{_qf(ulo)}, {_qf(uhi)}] "
                                 f"on the {'lower' if side_lo else 'upper'} side; this piece reaches beyond it")
    except Refused as ex:
        return _no(chk, ex)
    return _ok("MEASURED", chk, [q2s(lo_c), q2s(hi_c)], union=[_qf(ulo), _qf(uhi)], pieces=len(encs), unit=ustr)


# ---------------------------------------------------------------- roots

def _sign_at(D, expr, hs, var, x):
    """The sign of expr at var = x: exact where rational, else by a rational-ended enclosure; 0 if unknown."""
    f = D.q[var]["fac"]
    try:
        v = ev(expr, D.env(EXACT, {**hs, var: x * f}, {}), EXACT)
        return (v > 0) - (v < 0), q2s(v)
    except NotRational:
        e = ev(expr, D.env(IvAlg(True), hs, {var: (x, x)}), IvAlg(True))
        return (1 if e.lo > 0 else -1 if e.hi < 0 else 0), _bstr(e)


def check_root(decl, target, var, held, enclosure, newton_at=None, within=None):
    """A claimed enclosure [l, u] of a root of target in var.  Precondition: target evaluates over [l, u]
    with no domain fault (so it is continuous there).  By end signs: definite and opposite at l and u.  By an
    interval-Newton step at m in [l, u]: 0 not in f'([l, u]) and N = m - f(m)/f'([l, u]) inside (l, u),
    which also proves the root unique.  MEASURED, the enclosure.  within: the range (lo, hi) in which a root is
    asked for; the enclosure must lie inside it."""
    chk = "root by end signs" if newton_at is None else "root by an interval-Newton step"
    try:
        D = compile_decl(decl)
        if var not in D.q:
            raise Refused(chk, detail=f"{var!r} is not a declared quantity")
        hs = {k: v for k, v in D.held_si(held).items() if k != var}
        l, u = (parse_q(x) for x in enclosure)
        if l > u:
            raise Refused(chk, step="enclosure", detail="an empty enclosure")
        if within is not None and not (parse_q(within[0]) <= l and u <= parse_q(within[1])):
            raise Refused(chk, step="the question", given={var: [q2s(l), q2s(u)]},
                          detail=f"the enclosure leaves the range asked about, [{q2s(parse_q(within[0]))}, "
                                 f"{q2s(parse_q(within[1]))}]")
        try:
            ev(target, D.env(IvAlg(True), hs, {var: (l, u)}), IvAlg(True))
        except Domain as ex:
            raise Refused(chk, step="continuity on the enclosure", detail=f"a domain fault on [l, u]: {ex}") from None
        if newton_at is None:
            sl, vl = _sign_at(D, target, hs, var, l)
            su, vu = _sign_at(D, target, hs, var, u)
            if sl == 0 or su == 0 or sl == su:
                raise Refused(chk, step="end signs", given={var: [q2s(l), q2s(u)]},
                              detail=f"the signs at the ends are not definite and opposite (f(l) {vl}, f(u) {vu})")
        else:
            m = parse_q(newton_at)
            if not (l <= m <= u):
                raise Refused(chk, step="Newton point", detail="m is not in the enclosure")
            J = _JetAlg(True, var, var)
            try:
                dv = ev(target, D.env(J, hs, {var: (l, u)}), J).a
            except NotDifferentiable as ex:
                raise Refused(chk, step="derivative", detail=str(ex)) from None
            f = D.q[var]["fac"]
            dv = iv_div(dv, iv_q(Fraction(1) / f, True)) if f != 1 else dv     # d/d(declared var)
            if dv.lo <= 0 <= dv.hi:
                raise Refused(chk, step="derivative", detail=f"f' over the enclosure contains zero ({_bstr(dv)})")
            fm = ev(target, D.env(IvAlg(True), hs, {var: (m, m)}), IvAlg(True))
            N = iv_sub(iv_q(m, True), iv_div(fm, dv))
            if not (l < N.lo and N.hi < u):
                raise Refused(chk, step="Newton contraction", given={var: [q2s(l), q2s(u)]},
                              detail=f"the Newton image {_bstr(N)} is not strictly inside the enclosure")
    except Refused as ex:
        return _no(chk, ex)
    except Domain as ex:
        return _no(chk, Refused(chk, detail=str(ex)))
    return _ok("MEASURED", chk, [q2s(l), q2s(u)], unit=D.q[var]["unit"])


# ---------------------------------------------------------------- validated quadrature

def check_integral(decl, integrand, var, held, points, claim, enclosures=None, over=None):
    """The integral of integrand over var from points[0] to points[-1], checked piece by piece: the points
    strictly increase; on each piece the core encloses the integrand outward (and, where the servant gave a
    piece enclosure, that enclosure must contain the core's) and multiplies by the piece's width outward;
    the outward sum must lie within the claim.  The value is in the integrand's unit times var's unit.
    MEASURED, the claim.  over: the range (lo, hi) the integral is asked over; the points must run from the one end
    to the other."""
    chk = "integral by a partition, outward-rounded"
    try:
        D = compile_decl(decl)
        if var not in D.q:
            raise Refused(chk, detail=f"{var!r} is not a declared quantity")
        hs = {k: v for k, v in D.held_si(held).items() if k != var}
        fac, ustr = D.target_unit(integrand)
        ts = [parse_q(t) for t in points]
        if len(ts) < 2:
            raise Refused(chk, step="partition", detail="fewer than two points")
        for i in range(len(ts) - 1):
            if not ts[i] < ts[i + 1]:
                raise Refused(chk, step=f"partition point {i + 1}", detail="the points do not strictly increase")
        if over is not None and (ts[0], ts[-1]) != (parse_q(over[0]), parse_q(over[1])):
            raise Refused(chk, step="the question", given={var: [q2s(ts[0]), q2s(ts[-1])]},
                          detail=f"the points do not run over the range asked about, [{q2s(parse_q(over[0]))}, "
                                 f"{q2s(parse_q(over[1]))}]")
        lo_c, hi_c = (parse_q(x) for x in claim)
        if enclosures is not None and len(enclosures) != len(ts) - 1:
            raise Refused(chk, step="pieces", detail="one enclosure per piece is required")
        total = Iv(0.0, 0.0)
        for i in range(len(ts) - 1):
            a, b = ts[i], ts[i + 1]
            try:
                fe = _piece_enclosure(D, integrand, hs, {var: (a, b)}, fac)
            except Domain as ex:
                raise Refused(chk, step=f"piece {i}", detail=f"the integrand is not defined on it: {ex}") from None
            if enclosures is not None:
                el, eh = (parse_q(x) for x in enclosures[i])
                if math.isinf(fe.lo) or math.isinf(fe.hi) or Fraction(fe.lo) < el or Fraction(fe.hi) > eh:
                    raise Refused(chk, step=f"piece {i}", given={var: [q2s(a), q2s(b)]},
                                  detail=f"the servant's enclosure [{q2s(el)}, {q2s(eh)}] does not contain the "
                                         f"core's [{_qf(fe.lo)}, {_qf(fe.hi)}]")
            total = iv_add(total, iv_mul(fe, iv_q(b - a, False)))
        if math.isinf(total.lo) or math.isinf(total.hi) or Fraction(total.lo) < lo_c or Fraction(total.hi) > hi_c:
            raise Refused(chk, law=str(integrand), step="the sum",
                          detail=f"the claim [{q2s(lo_c)}, {q2s(hi_c)}] does not contain the outward sum "
                                 f"[{_qf(total.lo)}, {_qf(total.hi)}]")
    except Refused as ex:
        return _no(chk, ex)
    return _ok("MEASURED", chk, [q2s(lo_c), q2s(hi_c)], sum=[_qf(total.lo), _qf(total.hi)],
               pieces=len(ts) - 1, unit=f"{ustr}*{D.q[var]['unit']}")


# ---------------------------------------------------------------- none on a box, by a cover of refuted pieces

def _refuted(D, rel, hs, piece, delta=Fraction(0)):
    """True when the law is missed by more than delta at every point of the piece, by one outward interval
    evaluation."""
    A = IvAlg(False)
    env = D.env(A, hs, piece)
    for g, strict in _law_diff(rel):
        gi = ev(g, env, A)
        if gi.hi < -delta or (strict and gi.hi <= -delta):
            return True
    return False


def check_none(decl, laws, held, world, cover, delta=None):
    """'No point of the box satisfies every one of the laws', by a cover whose every leaf names a law that
    one interval evaluation over the leaf refutes.  EXACT at the declared extent.  delta: the amount by which a law
    may be missed and the point still count."""
    chk = "none by a cover of refuted pieces, outward-rounded"
    try:
        D = compile_decl(decl)
        laws = list(laws or D.law_order)
        hs, box = D.held_si(held), D.box(held, world)
        pieces = walk_cover(cover, box)
        for step, piece, leaf in pieces:
            name = leaf.get("refuted_by") if isinstance(leaf, dict) else None
            if name not in laws:
                raise Refused(chk, step=step, detail=f"the leaf names {name!r}, which is not one of the laws asked")
            try:
                ok = _refuted(D, D.laws[name]["rel"], hs, piece, parse_q(delta or 0))
            except Domain as ex:
                ok = False
                why = str(ex)
            else:
                why = "one interval evaluation does not exclude it"
            if not ok:
                raise Refused(chk, law=name, step=step, given={v: [q2s(a), q2s(b)] for v, (a, b) in piece.items()},
                              detail=f"this leaf is not refuted by {name}: {why}")
    except Refused as ex:
        return _no(chk, ex)
    return _ok("EXACT", chk, "none", leaves=len(pieces))


def exhaust(decl, laws, held, choices, cap=100000, delta=None):
    """The core's own exhaustion over a finite domain below its cap: a model or a none, EXACT.  delta: the amount by
    which a law may be missed and the point still count."""
    chk = "exhaustion over a finite domain, rational"
    try:
        D = compile_decl(decl)
        laws = list(laws or D.law_order)
        names = sorted(choices)
        for v in names:
            if v not in D.q or v in (held or {}):
                raise Refused(chk, step="the question", given={v: choices[v]},
                              detail=f"{v} has choices, and it is " + (
                                  "fixed as well" if v in D.q else "not a declared quantity"))
        n = 1
        for v in names:
            n *= len(choices[v])
        if n > cap:
            return _und(chk, f"{n} points, above the core's cap {cap}; not searched beyond",
                        "a certificate of absence (a cover or multipliers)")
        hs = D.held_si(held)
        for combo in itertools.product(*[[parse_q(x) for x in choices[v]] for v in names]):
            pt = dict(zip(names, combo))
            env = D.env(EXACT, {**hs, **{v: x * D.q[v]["fac"] for v, x in pt.items()}}, {})
            try:
                if all(_holds_exact(D.laws[m]["rel"], env, parse_q(delta or 0))[0] for m in laws):
                    return _ok("EXACT", chk, _pt(pt), kind="model", searched=n)
            except Domain:
                continue
            except NotRational as ex:
                return _und(chk, str(ex), "a certificate of absence (a cover or multipliers)")
    except Refused as ex:
        return _no(chk, ex)
    return _ok("EXACT", chk, "none", kind="none", searched=n)


# ---------------------------------------------------------------- the outcome check

def parse_tolerance(t):
    """A declared tolerance for claimed values: {"relative": "n/d", "absolute": "n/d"},
    either or both, each a non-negative rational string; the absolute part is in the claimed target's
    declared unit.  Returns (absolute, relative) as Fractions, or None when no tolerance is declared."""
    if t is None:
        return None
    if not isinstance(t, dict) or not t or set(t) - {"relative", "absolute"}:
        raise Refused("tolerance", detail=f"{t!r} is not {{'relative': 'n/d', 'absolute': 'n/d'}} (either or both)")
    a, r = parse_q(t.get("absolute", "0")), parse_q(t.get("relative", "0"))
    if a < 0 or r < 0:
        raise Refused("tolerance", detail="a tolerance is not negative")
    return a, r


def _within(c, lo, hi, tol):
    """A scalar claim c against a certified value or enclosure [lo, hi] under (absolute, relative): the
    allowed distance at a true value v is max(absolute, relative * |v|).  'accepted' when every v in
    [lo, hi] is within it of c (so the claim is right within the tolerance whatever the true value is),
    'refused' when none is, 'undecided' otherwise (the enclosure too wide to tell).  Also the largest
    distance from c to the enclosure, the realised bound."""
    a, r = tol
    allowed = lambda m: max(a, r * m)
    far = max(abs(c - lo), abs(c - hi))
    near = Fraction(0) if lo <= c <= hi else min(abs(c - lo), abs(c - hi))
    mag_min = Fraction(0) if lo <= 0 <= hi else min(abs(lo), abs(hi))
    mag_max = max(abs(lo), abs(hi))
    if far <= allowed(mag_min):
        return "accepted", far
    if near > allowed(mag_max):
        return "refused", far
    return "undecided", far


def check_outcome(decl, held, world, laws=None, claims=None, tolerance=None):
    """A proposed outcome (the given, including the plan's quantities) certified against every law over the
    whole world box: each law's least slack over the box is found and certified by extremum(); a law whose
    least slack is negative is broken, named, with the worst point and the shortfall in the law's unit.
    claims: {target: "n/d" | ["lo", "hi"]}, each a claimed least over the box, checked against the
    certified least.  Accepted (lawful) EXACT or MEASURED; refused naming every broken law; undecided where
    a law's slack could not be certified.
    tolerance: {"relative": "n/d", "absolute": "n/d"}, from the caller or else the
    declaration's own "tolerance".  With none declared a claim must be exact (equal to a certified value, or
    an interval containing the certified enclosure).  With one, a claim within it of the certified value or
    enclosure is accepted and the claim's standing is MEASURED with the tolerance as its bound; the certified
    value keeps its own standing.  detail["claims"] records, per target, the claim, the certified value and
    its standing, and the claim's standing and bound."""
    chk = "outcome: every law over the world box"
    try:
        if tolerance is None and isinstance(decl, dict):
            tolerance = decl.get("tolerance")
        elif tolerance is None and isinstance(decl, Decl) and isinstance(decl.source, dict):
            tolerance = decl.source.get("tolerance")
        tol = parse_tolerance(tolerance)
        D = compile_decl(decl)
        laws = list(laws or D.law_order)
        broken, undecided, held_laws = [], [], {}
        standing = "EXACT"
        for name in laws:
            L = D.laws[name]
            least_all = None
            for g, strict in _law_diff(L["rel"]):
                r = extremum(D, g, held, world, "min")
                if r["verdict"] != "accepted":
                    undecided.append({"law": name, "why": (r["request"] or {}).get("why") or r["refusal"]})
                    least_all = None
                    break
                b = r["bound"]
                lo = Fraction(b[0]) if isinstance(b, list) else parse_q(b)
                hi = Fraction(b[1]) if isinstance(b, list) else lo
                if isinstance(b, list):
                    standing = "MEASURED"
                if hi < 0 or (strict and hi <= 0):
                    broken.append({"law": name, "given": r["detail"]["argmin"],
                                   "amount": q2s(-hi / L["fac"]) if not isinstance(b, list) else
                                   [q2s(-hi / L["fac"]), q2s(-lo / L["fac"])], "unit": L["unit"]})
                    least_all = None
                    break
                if lo < 0 or (strict and lo <= 0):
                    undecided.append({"law": name, "why": f"the least slack {b} straddles zero"})
                    least_all = None
                    break
                least_all = b if least_all is None else least_all
            if least_all is not None:
                held_laws[name] = least_all
        claim_faults, claim_rec = [], {}
        tol_rec = None if tol is None else {k: q2s(v) for k, v in
                                            (("absolute", tol[0]), ("relative", tol[1])) if k in (tolerance or {})}
        for target, c in (claims or {}).items():
            r = extremum(D, target, held, world, "min")
            if r["verdict"] != "accepted":
                undecided.append({"claim": target, "why": (r["request"] or {}).get("why")})
                continue
            cert_exact = isinstance(r["bound"], str)
            clo, chi = ((parse_q(r["bound"]),) * 2 if cert_exact else (parse_q(r["bound"][0]), parse_q(r["bound"][1])))
            if isinstance(c, (list, tuple)) and (len(c) != 2 or parse_q(c[0]) > parse_q(c[1])):
                raise Refused(chk, step="the claim", law=f"claimed least of {target}", given={target: list(c)},
                              detail="the claimed interval is empty, or does not have two ends")
            rec = {"claim": c, "certified": r["bound"], "certified_standing": r["standing"],
                   "standing": None, "bound": None}
            claim_rec[target] = rec
            if cert_exact and not isinstance(c, list) and parse_q(c) == clo:
                rec["standing"] = r["standing"]                 # exact and equal: the claim is the certified value
                continue
            if tol is None:                                      # no tolerance declared: exactly as before
                if cert_exact and not isinstance(c, list):
                    if parse_q(c) != parse_q(r["bound"]):
                        claim_faults.append({"law": f"claimed least of {target}", "given": r["detail"]["argmin"],
                                             "amount": q2s(parse_q(c) - parse_q(r["bound"])), "certified": r["bound"]})
                        continue
                else:
                    lo, hi = (parse_q(x) for x in c) if isinstance(c, list) else (parse_q(c), parse_q(c))
                    if not (lo <= clo and chi <= hi):
                        claim_faults.append({"law": f"claimed least of {target}", "certified": r["bound"]})
                        continue
                rec["standing"] = "MEASURED" if isinstance(c, list) else r["standing"]
                rec["bound"] = c if isinstance(c, list) else None
                continue
            if isinstance(c, list):                              # a claimed interval, widened by the tolerance
                plo, phi = parse_q(c[0]), parse_q(c[1])
                mag_min = Fraction(0) if clo <= 0 <= chi else min(abs(clo), abs(chi))
                t = max(tol[0], tol[1] * mag_min)
                if plo - t <= clo and chi <= phi + t:
                    rec["standing"], rec["bound"] = "MEASURED", {"interval": c, "tolerance": tol_rec}
                else:
                    claim_faults.append({"law": f"claimed least of {target}", "certified": r["bound"],
                                         "tolerance": tol_rec})
                continue
            cq = parse_q(c)
            v, far = _within(cq, clo, chi, tol)
            if v == "accepted":
                rec["standing"], rec["bound"] = "MEASURED", {"tolerance": tol_rec, "within": q2s(far)}
            elif v == "refused":
                near = clo if abs(cq - clo) <= abs(cq - chi) else chi
                claim_faults.append({"law": f"claimed least of {target}", "given": r["detail"].get("argmin"),
                                     "amount": q2s(cq - near), "certified": r["bound"], "tolerance": tol_rec})
            else:
                undecided.append({"claim": target, "why": f"the certified enclosure {r['bound']} is too wide to "
                                                          f"tell whether the claim {c} is within the tolerance "
                                                          f"{tol_rec}", "tolerance": tol_rec})
        if broken or claim_faults:
            first = (broken or claim_faults)[0]
            ex = Refused(chk, law=first["law"], given=first.get("given"), amount=first.get("amount"),
                         detail=f"laws broken: {[b['law'] for b in broken]}; claims wrong: "
                                f"{[c['law'] for c in claim_faults]}")
            return _no(chk, ex, broken=broken, claims_wrong=claim_faults, held=held_laws, undecided=undecided,
                       claims=claim_rec)
        if undecided:
            if any("tolerance" in u for u in undecided):
                return _und(chk, "a claim within the declared tolerance is not decided at the enclosure's width",
                            "a narrower enclosure of the claimed target (or a cover or a narrower box for a law)",
                            undecided=undecided, held=held_laws, claims=claim_rec)
            return _und(chk, "a law's least slack over the box is not certified", "a cover or a narrower box",
                        undecided=undecided, held=held_laws, claims=claim_rec)
        return _ok(standing, chk, held_laws, claims=claim_rec)
    except Refused as ex:
        return _no(chk, ex)


# ---------------------------------------------------------------- deciding a threshold

def decide_threshold(bound, threshold, holds_if=">="):
    """Whether a certified value or interval meets a threshold: decided only when the whole interval lies
    on one side; a straddle is UNDECIDED with the threshold, the ends, the width and what would settle it."""
    t = parse_q(threshold)
    lo, hi = ((parse_q(bound[0]), parse_q(bound[1])) if isinstance(bound, (list, tuple))
              else (parse_q(bound), parse_q(bound)))
    test = {">=": (lambda x: x >= t), ">": (lambda x: x > t), "<=": (lambda x: x <= t), "<": (lambda x: x < t)}[holds_if]
    if test(lo) and test(hi):
        return {"verdict": "accepted", "holds": True, "bound": bound}
    if not test(lo) and not test(hi):
        return {"verdict": "accepted", "holds": False, "bound": bound}
    return _und("threshold", f"the interval straddles the threshold {q2s(t)}",
                "an enclosure with both ends on one side of the threshold, or an exact value from a rational servant",
                request_fields={"threshold": q2s(t), "ends": [q2s(lo), q2s(hi)], "width": q2s(hi - lo)})
