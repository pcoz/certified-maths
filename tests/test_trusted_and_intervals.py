"""The trusted file's imports, the interval library's size, and every admitted operation against independent
references: the exact range in fractions, and mpmath's 200-bit interval arithmetic (used when mpmath is
installed; the test is skipped without it)."""
import ast
import math
import os
import random
import sys
from fractions import Fraction

import pytest

from certified_maths import certify as C

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "certified_maths")
TRUSTED = ["certify.py"]
SEED = 5905
N = 3000


def _imports(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name, 0
        elif isinstance(node, ast.ImportFrom):
            yield (node.module or ""), node.level
            if node.level and not node.module:
                for a in node.names:
                    yield a.name, node.level


def test_the_trusted_file_imports_the_standard_library_only():
    seen = 0
    for f in TRUSTED:
        p = os.path.join(HERE, f)
        seen += 1
        for mod, level in _imports(p):
            top = mod.split(".")[0]
            assert not level, f"{f} imports .{mod}"
            assert top in sys.stdlib_module_names or top == "__future__", f"{f} imports {mod}"
    assert seen >= 1


def test_nothing_trusted_imports_a_servant():
    src = open(os.path.join(HERE, "certify.py"), encoding="utf-8").read()
    for bad in ("servant", "numpy", "mpmath", "highspy"):
        assert f"import {bad}" not in src and f"from {bad}" not in src and f"from .{bad}" not in src


def test_interval_library_under_400_lines():
    lines = open(os.path.join(HERE, "certify.py"), encoding="utf-8").read().splitlines()
    a = next(i for i, l in enumerate(lines) if l.startswith("# ==== interval library"))
    b = next(i for i, l in enumerate(lines) if l.startswith("# ==== end interval library"))
    body = [l for l in lines[a + 1:b] if l.strip() and not l.strip().startswith("#")]
    print(f"interval library: {len(body)} non-blank, non-comment lines")
    assert len(body) < 400


def _rand_iv(rng, pos=False, nonzero=False):
    while True:
        e = rng.choice([1e-3, 1, 10, 1e3, 1e8])
        a, b = rng.uniform(-e, e), rng.uniform(-e, e)
        if pos:
            a, b = abs(a), abs(b)
        a, b = min(a, b), max(a, b)
        if rng.random() < 0.1:
            b = a
        if nonzero and a <= 0 <= b:
            continue
        return C.Iv(a, b)


def _exact_range(op, x, y=None, n=None):
    X = [Fraction(x.lo), Fraction(x.hi)]
    if op in ("add", "sub", "mul", "div"):
        Y = [Fraction(y.lo), Fraction(y.hi)]
        f = {"add": lambda a, b: a + b, "sub": lambda a, b: a - b, "mul": lambda a, b: a * b,
             "div": lambda a, b: a / b}[op]
        vals = [f(a, b) for a in X for b in Y]
    elif op == "pow":
        pts = X + ([Fraction(0)] if X[0] < 0 < X[1] else [])
        vals = [p ** n for p in pts]
    elif op == "min":
        Y = [Fraction(y.lo), Fraction(y.hi)]
        return min(X[0], Y[0]), min(X[1], Y[1])
    elif op == "max":
        Y = [Fraction(y.lo), Fraction(y.hi)]
        return max(X[0], Y[0]), max(X[1], Y[1])
    elif op == "abs":
        pts = X + ([Fraction(0)] if X[0] < 0 < X[1] else [])
        vals = [abs(p) for p in pts]
    return min(vals), max(vals)


def _contains(core, lo, hi):
    return Fraction(core.lo) <= lo and hi <= Fraction(core.hi)


@pytest.mark.parametrize("op", ["add", "sub", "mul", "div", "pow", "min", "max", "abs"])
def test_ops_contain_the_exact_range(op):
    rng = random.Random(SEED + hash(op) % 1000)
    misses = 0
    for _ in range(N):
        x = _rand_iv(rng)
        y = _rand_iv(rng, nonzero=(op == "div"))
        n = rng.choice([2, 3, 4, 5, -1, -2]) if op == "pow" else None
        if op == "pow" and n < 0 and x.lo <= 0 <= x.hi:
            with pytest.raises(C.Domain):
                C.iv_pow(x, n)
            continue
        core = {"add": lambda: C.iv_add(x, y), "sub": lambda: C.iv_sub(x, y), "mul": lambda: C.iv_mul(x, y),
                "div": lambda: C.iv_div(x, y), "pow": lambda: C.iv_pow(x, n), "min": lambda: C.iv_min(x, y),
                "max": lambda: C.iv_max(x, y), "abs": lambda: C.iv_abs(x)}[op]()
        lo, hi = _exact_range(op, x, y, n)
        misses += not _contains(core, lo, hi)
    assert misses == 0


def test_sqrt_contains_the_truth_exactly():
    """lo^2 <= x.lo and hi^2 >= x.hi, checked in exact rationals: the enclosure contains sqrt of the range."""
    rng = random.Random(SEED + 1)
    misses = 0
    for _ in range(N):
        x = _rand_iv(rng, pos=True)
        s = C.iv_sqrt(x)
        misses += not (Fraction(s.lo) ** 2 <= Fraction(x.lo) and Fraction(s.hi) ** 2 >= Fraction(x.hi) and s.lo >= 0)
        q = Fraction(rng.randint(0, 10 ** 9), rng.randint(1, 10 ** 6))
        r = C.iv_sqrt(C.Iv(q, q))                       # rational ends: integer square roots
        misses += not (r.lo ** 2 <= q <= r.hi ** 2)
    assert misses == 0
    with pytest.raises(C.Domain):
        C.iv_sqrt(C.Iv(-1.0, 4.0))


def test_widening_is_outward_even_when_exact():
    s = C.iv_add(C.Iv(1.0, 1.0), C.Iv(1.0, 1.0))
    assert s.lo < 2.0 < s.hi                            # widened after every rounded operation
    assert C.iv_q(Fraction(1, 3), False).lo < Fraction(1, 3) < C.iv_q(Fraction(1, 3), False).hi
    with pytest.raises(C.Domain):
        C.iv_div(C.Iv(1.0, 2.0), C.Iv(-1.0, 1.0))


mpmath = pytest.importorskip("mpmath")


def _mpf_q(t):
    """An mpmath raw mpf (sign, mantissa, exponent, bitcount), finite, as an exact Fraction."""
    sign, man, exp, _ = t
    v = Fraction(man) * (Fraction(2) ** exp)
    return -v if sign else v


@pytest.mark.parametrize("op", ["add", "sub", "mul", "div", "pow", "sqrt", "abs"])
def test_ops_contain_mpmath_200_bit(op):
    """The bar: 0 cases where the core's interval fails to contain mpmath's (200-bit, so mpmath's interval
    lies within a 2**-200 relative distance of the true range)."""
    iv = mpmath.iv
    iv.prec = 200
    rng = random.Random(SEED + 7 + hash(op) % 1000)
    misses = 0
    for _ in range(N // 3):
        x = _rand_iv(rng, pos=(op == "sqrt"))
        y = _rand_iv(rng, nonzero=(op == "div"))
        n = rng.choice([2, 3, 4, 5])
        X, Y = iv.mpf([x.lo, x.hi]), iv.mpf([y.lo, y.hi])
        core, ref = {"add": (lambda: C.iv_add(x, y), lambda: X + Y), "sub": (lambda: C.iv_sub(x, y), lambda: X - Y),
                     "mul": (lambda: C.iv_mul(x, y), lambda: X * Y), "div": (lambda: C.iv_div(x, y), lambda: X / Y),
                     "pow": (lambda: C.iv_pow(x, n), lambda: X ** n), "sqrt": (lambda: C.iv_sqrt(x), lambda: iv.sqrt(X)),
                     "abs": (lambda: C.iv_abs(x), lambda: abs(X))}[op]
        c, r = core(), ref()
        rlo, rhi = _mpf_q(r._mpi_[0]), _mpf_q(r._mpi_[1])
        misses += not (Fraction(c.lo) <= rlo and rhi <= Fraction(c.hi))
    assert misses == 0
