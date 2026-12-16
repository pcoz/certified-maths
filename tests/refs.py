"""Independent references for the tests: imports nothing from certified_maths.

A 50-digit decimal evaluator of the declared equation form (unitless: every quantity in its own unit), a
brute-force LP by vertex enumeration in fractions, and random expression trees."""
import itertools
import random
from decimal import Decimal, getcontext
from fractions import Fraction

PREC = 50


def dec(q):
    getcontext().prec = PREC
    q = Fraction(q)
    return Decimal(q.numerator) / Decimal(q.denominator)


def dev(e, env):
    """Evaluate in Decimal at PREC digits; env maps names to Decimal."""
    getcontext().prec = PREC
    if isinstance(e, str):
        if e.lstrip("-").replace("/", "").isdigit():
            return dec(Fraction(e))
        return env[e]
    op, args = e[0], e[1:]
    if op == "pow":
        return dev(args[0], env) ** int(args[1])
    v = [dev(a, env) for a in args]
    if op == "+":
        return sum(v[1:], v[0])
    if op == "*":
        r = v[0]
        for x in v[1:]:
            r *= x
        return r
    if op == "-":
        return v[0] - v[1]
    if op == "/":
        return v[0] / v[1]
    if op == "neg":
        return -v[0]
    if op == "abs":
        return abs(v[0])
    if op == "sqrt":
        return v[0].sqrt()
    if op == "min":
        return min(v)
    if op == "max":
        return max(v)
    raise ValueError(op)


def fev(e, env):
    """Evaluate exactly in fractions (no sqrt)."""
    if isinstance(e, str):
        if e.lstrip("-").replace("/", "").isdigit():
            return Fraction(e)
        return env[e]
    op, args = e[0], e[1:]
    if op == "pow":
        return fev(args[0], env) ** int(args[1])
    v = [fev(a, env) for a in args]
    return {"+": lambda: sum(v[1:], v[0]), "*": lambda: v[0] * (v[1] if len(v) == 2 else fev(["*"] + args[1:], env)),
            "-": lambda: v[0] - v[1], "/": lambda: v[0] / v[1], "neg": lambda: -v[0], "abs": lambda: abs(v[0]),
            "min": lambda: min(v), "max": lambda: max(v)}[op]()


def lp_brute(A, b, c):
    """max c x s.t. A x <= b by every vertex (A has n columns; requires the feasible set to have a vertex)."""
    m, n = len(A), len(c)
    best = None
    for rows in itertools.combinations(range(m), n):
        M = [list(A[i]) + [b[i]] for i in rows]
        # Gauss
        ok = True
        for col in range(n):
            piv = next((i for i in range(col, n) if M[i][col] != 0), None)
            if piv is None:
                ok = False
                break
            M[col], M[piv] = M[piv], M[col]
            p = M[col][col]
            M[col] = [x / p for x in M[col]]
            for i in range(n):
                if i != col and M[i][col] != 0:
                    f = M[i][col]
                    M[i] = [a - f * bb for a, bb in zip(M[i], M[col])]
        if not ok:
            continue
        x = [M[i][n] for i in range(n)]
        if all(sum(A[i][j] * x[j] for j in range(n)) <= b[i] for i in range(m)):
            v = sum(ci * xi for ci, xi in zip(c, x))
            if best is None or v > best:
                best = v
    return best


def rq(rng, lo, hi, den=8):
    return Fraction(rng.randint(lo * den, hi * den), den)


def s(q):
    q = Fraction(q)
    return f"{q.numerator}/{q.denominator}"


def rand_expr(rng, depth=3, names=("x", "y")):
    """A random expression of the admitted set, defined everywhere (divisions by 1 + e^2; sqrt of 1 + e^2)."""
    if depth == 0 or rng.random() < 0.25:
        return rng.choice(list(names) + [s(rq(rng, -3, 3))])
    k = rng.choice(["+", "-", "*", "div", "pow", "sqrt", "abs", "min", "max", "neg"])
    a = rand_expr(rng, depth - 1, names)
    if k in ("+", "-", "*", "min", "max"):
        return [k, a, rand_expr(rng, depth - 1, names)]
    if k == "div":
        return ["/", a, ["+", "1", ["pow", rand_expr(rng, depth - 1, names), 2]]]
    if k == "pow":
        return ["pow", a, str(rng.choice([2, 3]))]
    if k == "sqrt":
        return ["sqrt", ["+", "1", ["pow", a, 2]]]
    return [k, a]
