"""servant_lp: a servant for linear constraints: an exact rational simplex.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Untrusted: a finder.  It reads the core's stated normal form (certify.linear_form: maximise c^T x subject to
A x <= b, x free) and returns either the optimum x* with its dual vector y (y >= 0, A^T y = c, b^T y = c^T x*)
or, on an infeasible system, Farkas multipliers y (y >= 0, y^T A = 0, y^T b < 0).  The core checks either in
a product and a sum.  Two-phase tableau simplex over fractions.Fraction with Bland's rule; the duals are read
by solving B^T y = c_B on the final basis.
"""
from __future__ import annotations

import platform
from fractions import Fraction

from . import certify as C

NAME = "lp-rational"
VERSION = f"0.1; fractions (CPython {platform.python_version()})"


def _solve(M, r):
    """Solve M z = r exactly (M square, non-singular) by Gauss-Jordan elimination."""
    n = len(M)
    T = [list(M[i]) + [r[i]] for i in range(n)]
    for col in range(n):
        piv = next(i for i in range(col, n) if T[i][col] != 0)
        T[col], T[piv] = T[piv], T[col]
        p = T[col][col]
        T[col] = [x / p for x in T[col]]
        for i in range(n):
            if i != col and T[i][col] != 0:
                f = T[i][col]
                T[i] = [a - f * b for a, b in zip(T[i], T[col])]
    return [T[i][n] for i in range(n)]


def _simplex(T, rhs, basis, obj, allowed):
    """Maximise obj . z over the tableau (rows T, right-hand side rhs, basis per row), Bland's rule,
    entering columns restricted to `allowed`.  Returns "optimal" or "unbounded"; T, rhs, basis updated."""
    m = len(T)
    while True:
        enter = None
        for j in allowed:
            if j in basis:
                continue
            rc = obj[j] - sum(obj[basis[i]] * T[i][j] for i in range(m))
            if rc > 0:
                enter = j
                break
        if enter is None:
            return "optimal"
        best = None
        for i in range(m):
            if T[i][enter] > 0:
                ratio = rhs[i] / T[i][enter]
                if best is None or ratio < best[0] or (ratio == best[0] and basis[i] < basis[best[1]]):
                    best = (ratio, i)
        if best is None:
            return "unbounded"
        _pivot(T, rhs, basis, best[1], enter)


def _pivot(T, rhs, basis, r, c):
    p = T[r][c]
    T[r] = [x / p for x in T[r]]
    rhs[r] /= p
    for i in range(len(T)):
        if i != r and T[i][c] != 0:
            f = T[i][c]
            T[i] = [a - f * b for a, b in zip(T[i], T[r])]
            rhs[i] -= f * rhs[r]
    basis[r] = c


def solve(A, b, c):
    """max c^T x s.t. A x <= b, x free.  Returns ("optimal", x, y, value) | ("infeasible", y) | ("unbounded",)."""
    A = [[Fraction(v) for v in row] for row in A]
    b, c = [Fraction(v) for v in b], [Fraction(v) for v in c]
    m, n = len(A), len(c)
    N = 2 * n + m                                   # x+, x-, slack
    M = [A[i] + [-v for v in A[i]] + [Fraction(int(k == i)) for k in range(m)] for i in range(m)]
    sigma = [1 if b[i] >= 0 else -1 for i in range(m)]
    T = [[sigma[i] * v for v in M[i]] + [Fraction(int(k == i)) for k in range(m)] for i in range(m)]
    rhs = [sigma[i] * b[i] for i in range(m)]
    basis = [N + i for i in range(m)]
    obj1 = [Fraction(0)] * N + [Fraction(-1)] * m   # maximise minus the artificials' sum
    _simplex(T, rhs, basis, obj1, range(N + m))
    infeas = sum(rhs[i] for i in range(m) if basis[i] >= N)
    if infeas > 0:
        # duals of the phase-1 minimisation: B1^T u' = c1_B with c1 = 1 on the artificials
        B1 = [[([sigma[i] * v for v in M[i]] + [Fraction(int(k == i)) for k in range(m)])[j] for i in range(m)]
              for j in basis]
        cB = [Fraction(1) if j >= N else Fraction(0) for j in basis]
        u1 = _solve(B1, cB)
        y = [-sigma[i] * u1[i] for i in range(m)]
        return ("infeasible", y)
    for i in range(m):                               # drive any zero-level artificial out of the basis
        if basis[i] >= N:
            j = next((j for j in range(N) if T[i][j] != 0 and j not in basis), None)
            if j is not None:
                _pivot(T, rhs, basis, i, j)
    if any(bj >= N for bj in basis):
        return ("failed",)                           # cannot happen with full-row-rank [A, -A, I]
    obj2 = c + [-v for v in c] + [Fraction(0)] * m + [Fraction(0)] * m
    if _simplex(T, rhs, basis, obj2, range(N)) == "unbounded":
        return ("unbounded",)
    z = [Fraction(0)] * N
    for i, j in enumerate(basis):
        z[j] = rhs[i]
    x = [z[j] - z[n + j] for j in range(n)]
    B = [[M[i][j] for i in range(m)] for j in basis]
    y = _solve(B, [obj2[j] for j in basis])
    return ("optimal", x, y, sum(ci * xi for ci, xi in zip(c, x)))


def propose(question):
    """A proposal under the contract: form value with an `optimum` unknown, or form none (linear)."""
    D = C.compile_decl(question["laws"])
    u = question["unknowns"][0]
    held, cons = question.get("held") or {}, question.get("constraints")
    base = {"servant": NAME, "version": VERSION}
    if question["form"] == "value" and "optimum" in u:
        lf = C.linear_form(D, held, u["vars"], cons, objective=u["name"], sense=u["optimum"],
                           world=question.get("world"))
    else:
        vars_ = [x["name"] for x in question["unknowns"]]
        lf = C.linear_form(D, held, vars_, cons, world=question.get("world"))
    q = lambda v: [C.parse_q(s) for s in v]
    res, slack = solve([q(r) for r in lf["A"]], q(lf["b"]), q(lf["c"])), {}
    if res[0] == "infeasible" and question.get("delta") is not None:       # the laws may be missed by this amount
        lf = C.linear_form(D, held, lf["vars"], cons, world=question.get("world"), delta=question["delta"])
        res, slack = solve([q(r) for r in lf["A"]], q(lf["b"]), q(lf["c"])), {"delta": question["delta"]}
    if res[0] == "infeasible":
        return {**base, "kind": "none", "claim": None, "claimed_standing": "EXACT",
                "certificate_object": {"farkas": [C.q2s(v) for v in res[1]]}}
    if res[0] != "optimal":
        return {**base, "kind": "failed", "said": res[0]}
    x, y, val = res[1], res[2], res[3]
    if question["form"] in ("none", "model"):
        return {**base, "kind": "model", "claim": {v: C.q2s(xi) for v, xi in zip(lf["vars"], x)},
                "claimed_standing": "MEASURED" if slack else "EXACT",
                "certificate_object": {"point": {v: C.q2s(xi) for v, xi in zip(lf["vars"], x)}, **slack}}
    value = (val + C.parse_q(lf["c0"])) * (1 if u["optimum"] == "max" else -1)
    return {**base, "kind": "value", "claim": C.q2s(value), "claimed_standing": "EXACT",
            "certificate_object": {"x": [C.q2s(v) for v in x], "y": [C.q2s(v) for v in y]}}
