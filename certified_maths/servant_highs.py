"""servant_highs: a servant for linear constraints that uses HiGHS and rebuilds its answer exactly.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Untrusted: a finder.  It reads the core's stated normal form (certify.linear_form: maximise c^T x subject to
A x <= b, x free) and answers in the same form as servant_lp.solve: ("optimal", x, y, value) with the dual
vector y, or ("infeasible", y) with Farkas multipliers y.  Every other outcome is a plain report,
("unbounded", why) or ("failed", why), and the core accepts nothing from a report.

HiGHS is an established solver for linear programs.  It works in floating point, so this servant treats its
answer as a suggestion.  For a best point, the servant takes the rows that HiGHS's final basis holds at their
bounds and solves them as equations exactly in fractions; the dual vector is solved on the same rows.  For a
problem with no solution, the servant takes the rows that carry HiGHS's dual ray and finds exact multipliers on
those rows.  Each answer is tested in exact arithmetic before it is returned, and an answer that fails the test
is repaired or replaced by a report.

HiGHS is optional.  The module `highspy` is imported only inside the functions that call it, and without it
every call returns a report that says how to install it.
"""
from __future__ import annotations

import math
import platform
import time
from fractions import Fraction

from . import certify as C
from . import exact_linear as EL
from . import servant_lp

NAME = "lp-highs"
VERSION = f"0.1; HiGHS through highspy, rebuilt in fractions (CPython {platform.python_version()})"

# The package's own exact simplex is used as the last resort on problems of at most this many variables and
# rows.  A problem of 12 variables and 48 rows took it about 2 seconds on a laptop.
SMALL_VARIABLES = 12
SMALL_ROWS = 48

# A row counts as holding with equality at HiGHS's point when its residual, divided by the size of its terms,
# is at most TIGHT.  A row carries HiGHS's dual ray when its entry is above RAY times the largest entry.
TIGHT = 1e-6
RAY = 1e-9
DUAL = 1e-9

# HiGHS is run with these options in turn until an exact answer is rebuilt: the dual simplex, the primal
# simplex, and the interior point method followed by crossover to a basis.  The second and third are used when
# the first ends with a status other than optimal, infeasible or unbounded, or its answer cannot be rebuilt.
STRATEGIES = ({}, {"simplex_strategy": 4}, {"solver": "ipm", "run_crossover": "on"})

NOT_INSTALLED = ("HiGHS is not installed, so this servant cannot answer. "
                 "It is installed with the command: pip install highspy")


# ---------------------------------------------------------------- HiGHS

def _highspy():
    """The highspy module, or None when it is not installed."""
    try:
        import highspy
    except ImportError:
        return None
    return highspy


def _version():
    try:
        from importlib.metadata import version
        return f"{VERSION}; highspy {version('highspy')}"
    except Exception:
        return VERSION


def _run(cost, col_lower, col_upper, rows, row_lower, row_upper, maximise, options=None):
    """Solve one linear program with HiGHS (presolve off, simplex unless options say otherwise) and return the
    solver object.  A bound of None is infinite."""
    import highspy as hs
    import numpy as np
    inf = hs.kHighsInf
    fl = lambda v, s: s * inf if v is None else float(v)
    lp = hs.HighsLp()
    lp.num_col_ = len(cost)
    lp.num_row_ = len(rows)
    lp.col_cost_ = np.array([float(v) for v in cost], dtype=np.float64)
    lp.col_lower_ = np.array([fl(v, -1) for v in col_lower], dtype=np.float64)
    lp.col_upper_ = np.array([fl(v, 1) for v in col_upper], dtype=np.float64)
    lp.row_lower_ = np.array([fl(v, -1) for v in row_lower], dtype=np.float64)
    lp.row_upper_ = np.array([fl(v, 1) for v in row_upper], dtype=np.float64)
    start, index, value = [0], [], []
    for r in rows:
        for j, a in enumerate(r):
            if a != 0:
                index.append(j)
                value.append(float(a))
        start.append(len(index))
    lp.a_matrix_.format_ = hs.MatrixFormat.kRowwise
    lp.a_matrix_.num_col_ = len(cost)
    lp.a_matrix_.num_row_ = len(rows)
    lp.a_matrix_.start_ = np.array(start, dtype=np.int32)
    lp.a_matrix_.index_ = np.array(index, dtype=np.int32)
    lp.a_matrix_.value_ = np.array(value, dtype=np.float64)
    lp.sense_ = hs.ObjSense.kMaximize if maximise else hs.ObjSense.kMinimize
    h = hs.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("presolve", "off")
    h.setOptionValue("solver", "simplex")
    for k, v in (options or {}).items():
        h.setOptionValue(k, v)
    h.passModel(lp)
    h.run()
    return h


# The readers of HiGHS's output.  Each returns plain Python values; the rest of the servant reads HiGHS only
# through them.

def _read_status(h):
    import highspy as hs
    st = h.getModelStatus()
    M = hs.HighsModelStatus
    names = {M.kOptimal: "optimal", M.kInfeasible: "infeasible", M.kUnbounded: "unbounded",
             M.kUnboundedOrInfeasible: "unbounded or infeasible"}
    return names.get(st, h.modelStatusToString(st))


def _read_row_basic(h):
    """For each row, True when HiGHS's final basis holds the row's slack as basic."""
    import highspy as hs
    return [s == hs.HighsBasisStatus.kBasic for s in h.getBasis().row_status]


def _read_col_basic(h):
    import highspy as hs
    return [s == hs.HighsBasisStatus.kBasic for s in h.getBasis().col_status]


def _read_point(h):
    return [float(v) for v in h.getSolution().col_value]


def _read_row_duals(h):
    return [float(v) for v in h.getSolution().row_dual]


def _read_ray(h):
    got = h.getDualRay()
    if not got[1]:
        return None
    return [float(v) for v in got[2]]


# ---------------------------------------------------------------- exact tests

class _Rows:
    """The rows of A and b, with each row of A also held as whole numbers and its scale, for fast exact tests."""

    def __init__(self, A, b):
        self.A, self.b = A, b
        self.whole, self.scale = [], []
        for row in A:
            m = 1
            for v in row:
                m = m * v.denominator // math.gcd(m, v.denominator)
            self.whole.append([v.numerator * (m // v.denominator) for v in row])
            self.scale.append(m)
        self.floats = [[float(v) for v in row] for row in A]
        self.fb = [float(v) for v in b]

    def slacks(self, x):
        """b_i - A_i x for every row, exactly, each multiplied by the positive number scale_i times d."""
        d = 1
        for v in x:
            d = d * v.denominator // math.gcd(d, v.denominator)
        X = [v.numerator * (d // v.denominator) for v in x]
        out = []
        for w, s, bi in zip(self.whole, self.scale, self.b):
            out.append(bi * s * d - sum(a * xv for a, xv in zip(w, X) if a))
        return out

    def near(self, pt):
        """The rows that hold with equality at the floating-point point pt, with their relative residuals."""
        out = []
        for i, (row, bi) in enumerate(zip(self.floats, self.fb)):
            ax = sum(a * p for a, p in zip(row, pt))
            size = 1.0 + abs(bi) + sum(abs(a * p) for a, p in zip(row, pt))
            r = abs(bi - ax) / size
            if r <= TIGHT:
                out.append((r, i))
        return out


def _finite(v, length):
    return v is not None and len(v) == length and all(math.isfinite(a) for a in v)


def _dual_holds(A, c, x, y, slack):
    """y >= 0, A^T y = c, and y is zero on every row with slack, all exactly."""
    if any(v < 0 for v in y):
        return False
    if any(v != 0 and s != 0 for v, s in zip(y, slack)):
        return False
    n = len(c)
    for j in range(n):
        if sum(y[i] * A[i][j] for i in range(len(A)) if y[i]) != c[j]:
            return False
    return True


def _farkas_holds(A, b, y):
    if len(y) != len(A) or any(v < 0 for v in y):
        return False
    n = len(A[0]) if A else 0
    for j in range(n):
        if sum(y[i] * A[i][j] for i in range(len(A)) if y[i]) != 0:
            return False
    return sum(yi * bi for yi, bi in zip(y, b) if yi) < 0


# ---------------------------------------------------------------- non-negative combinations, by HiGHS and exactly

def _nonneg_combination(V, t):
    """Exact z >= 0 with sum_i z_i V_i = t, from a basic solution that HiGHS finds, or None.

    HiGHS solves the equations with z >= 0 and a zero objective.  The columns its basis holds, and then the
    columns with a positive value, are each tried: the equations restricted to those columns are solved exactly,
    and the solution is kept when it is non-negative and satisfies every equation."""
    k, p = len(V), len(t)
    if k == 0:
        return None
    rows = [[V[i][j] for i in range(k)] for j in range(p)]
    h = _run([0] * k, [0] * k, [None] * k, rows, t, t, False)
    if _read_status(h) != "optimal":
        return None
    tries = []
    cb = _read_col_basic(h)
    if len(cb) == k:
        tries.append([i for i in range(k) if cb[i]])
    pt = _read_point(h)
    if _finite(pt, k):
        top = max([abs(v) for v in pt] + [1.0])
        tries.append([i for i in range(k) if pt[i] > RAY * top])
    for cols in tries:
        if not cols:
            continue
        got = EL.solve_any([[row[i] for i in cols] for row in rows], t)
        if got is None:
            continue
        zc = got[0]
        if any(v < 0 for v in zc):
            continue
        z = [Fraction(0)] * k
        for i, v in zip(cols, zc):
            z[i] = v
        if all(sum(z[i] * V[i][j] for i in range(k) if z[i]) == t[j] for j in range(p)):
            return z
    return None


# ---------------------------------------------------------------- a best point and its dual vector

def _point_from_rows(R, idx):
    A, b = R.A, R.b
    x = EL.solve([A[i] for i in idx], [b[i] for i in idx])
    if x is None:
        return None, None
    sl = R.slacks(x)
    if any(s < 0 for s in sl):
        return None, None
    return x, sl


def _optimum(R, c, h, trace):
    """An exact best point and dual vector from HiGHS's optimal basis, repaired where needed, or None."""
    A, b = R.A, R.b
    m, n = len(A), len(c)
    basic = _read_row_basic(h)
    T = [i for i in range(m) if not basic[i]] if len(basic) == m else []
    x = sl = None
    used = T
    if len(T) == n:
        x, sl = _point_from_rows(R, T)
    if x is None:
        # The repair: a maximal independent set of the tight rows, extended by rows that hold with equality at
        # HiGHS's point, until the set is square.
        trace["repair_tried"] = True
        pt = _read_point(h)
        near = R.near(pt) if _finite(pt, n) else []
        near_set = {i for _, i in near}
        orders = []
        if near:
            first = [i for i in T if i in near_set]
            orders.append(first + [i for _, i in sorted(near) if i not in set(first)])
            orders.append([i for _, i in sorted(near)])
        if T:
            orders.append(T + [i for _, i in sorted(near) if i not in set(T)])
        for order in orders:
            idx = EL.independent_rows(A, order, limit=n)
            if len(idx) == n:
                x, sl = _point_from_rows(R, idx)
                if x is not None:
                    used = idx
                    break
    if x is None:
        return None
    y = _duals(R, c, x, sl, used, h, trace)
    if y is None:
        return None
    return ("optimal", x, y, sum(ci * xi for ci, xi in zip(c, x)))


def _duals(R, c, x, sl, used, h, trace):
    """An exact dual vector y >= 0 with A^T y = c, zero on every row with slack at x, or None."""
    A = R.A
    m, n = len(A), len(c)
    if len(used) == n:
        yb = EL.solve([[A[i][j] for i in used] for j in range(n)], c)
        if yb is not None:
            y = [Fraction(0)] * m
            for i, v in zip(used, yb):
                y[i] = v
            if _dual_holds(A, c, x, y, sl):
                return y
    trace["repair_tried"] = True
    tight = [i for i in range(m) if sl[i] == 0]
    d = _read_row_duals(h)
    if _finite(d, m):
        top = max([abs(v) for v in d] + [1.0])
        guide = sorted((i for i in tight if abs(d[i]) > DUAL * top), key=lambda i: -abs(d[i]))
        idx = EL.independent_rows(A, guide)
        if idx:
            got = EL.solve_any([[A[i][j] for i in idx] for j in range(n)], c)
            if got is not None and all(v >= 0 for v in got[0]):
                y = [Fraction(0)] * m
                for i, v in zip(idx, got[0]):
                    y[i] = v
                if _dual_holds(A, c, x, y, sl):
                    return y
    z = _nonneg_combination([A[i] for i in tight], c)
    if z is not None:
        y = [Fraction(0)] * m
        for i, v in zip(tight, z):
            y[i] = v
        if _dual_holds(A, c, x, y, sl):
            return y
    return None


# ---------------------------------------------------------------- multipliers for a problem with no solution

def _farkas(R, h, trace):
    """Exact multipliers y >= 0 with y^T A = 0 and y^T b < 0, from HiGHS's dual ray, or None."""
    A, b = R.A, R.b
    m = len(A)
    n = len(A[0]) if A else 0
    ray = _read_ray(h)
    S = []
    if _finite(ray, m) and any(ray):
        top = max(abs(v) for v in ray)
        S = [i for i in range(m) if abs(ray[i]) > RAY * top]
        N = EL.nullspace([[A[i][j] for i in S] for j in range(n)], len(S))
        if len(N) == 1:
            for sign in (1, -1):
                v = [sign * a for a in N[0]]
                y = [Fraction(0)] * m
                for i, a in zip(S, v):
                    y[i] = a
                if _farkas_holds(A, b, y):
                    return y
        # The support is not minimal, or it is wrong: reduce it exactly.
        trace["repair_tried"] = True
        y = _farkas_on(R, S)
        if y is not None:
            return y
        if len(S) <= SMALL_ROWS and n <= SMALL_VARIABLES:
            got = servant_lp.solve([A[i] for i in S], [b[i] for i in S], [0] * n)
            if got[0] == "infeasible":
                y = [Fraction(0)] * m
                for i, v in zip(S, got[1]):
                    y[i] = v
                if _farkas_holds(A, b, y):
                    return y
    trace["repair_tried"] = True
    if len(S) < m:
        return _farkas_on(R, list(range(m)))
    return None


def _farkas_on(R, S):
    """Multipliers supported on the rows S, from a basic solution of y^T A_S = 0, y^T b_S = -1, y >= 0."""
    A, b = R.A, R.b
    m = len(A)
    if not S:
        return None
    V = [list(A[i]) + [b[i]] for i in S]
    n = len(A[0])
    z = _nonneg_combination(V, [Fraction(0)] * n + [Fraction(-1)])
    if z is None:
        return None
    y = [Fraction(0)] * m
    for i, v in zip(S, z):
        y[i] = v
    return y if _farkas_holds(A, b, y) else None


# ---------------------------------------------------------------- the servant

def solve(A, b, c, trace=None):
    """max c^T x s.t. A x <= b, x free.  Returns ("optimal", x, y, value) | ("infeasible", y) |
    ("unbounded", why) | ("failed", why).

    If `trace` is a dict, it receives the route taken ("basis", "repair", "ray", "reduced", "fallback" or
    "report"), whether a repair was tried, HiGHS's last status, the number of runs of HiGHS on the problem, and
    the seconds spent in HiGHS and in the exact rebuilding."""
    trace = {} if trace is None else trace
    trace.update(route="report", repair_tried=False, status=None, attempts=0, highs_seconds=0.0,
                 rebuild_seconds=0.0)
    A = [[Fraction(v) if not isinstance(v, Fraction) else v for v in row] for row in A]
    b = [Fraction(v) if not isinstance(v, Fraction) else v for v in b]
    c = [Fraction(v) if not isinstance(v, Fraction) else v for v in c]
    if _highspy() is None:
        return ("failed", NOT_INSTALLED)
    m, n = len(A), len(c)
    if m == 0 or n == 0:
        trace["route"] = "fallback"
        return _own(A, b, c, "The problem has no rows or no variables.")
    try:
        return _solve(A, b, c, trace)
    except Exception as ex:      # HiGHS is outside code, and it may fail in any way
        trace["route"] = "report"
        return ("failed", f"The servant stopped on an error: {ex!r}.")


def _own(A, b, c, why):
    res = servant_lp.solve(A, b, c)
    if res[0] in ("optimal", "infeasible"):
        return res
    if res[0] == "unbounded":
        return ("unbounded", "The package's own exact solver ends with the status 'unbounded': the objective has "
                             "no upper limit.")
    return ("failed", f"{why} The package's own exact solver gives no answer either.")


def _rebuild(R, c, h, status, trace):
    """An exact answer from one run of HiGHS, or None.  The answer of the other kind is tried when the first
    fails, since every answer is tested exactly before it is returned."""
    if status == "optimal":
        res = _optimum(R, c, h, trace)
        if res is not None:
            trace["route"] = "repair" if trace["repair_tried"] else "basis"
            return res
        y = _farkas(R, h, trace)
        if y is not None:
            trace["route"] = "repair"
            return ("infeasible", y)
        return None
    y = _farkas(R, h, trace)
    if y is not None:
        trace["route"] = "reduced" if trace["repair_tried"] else "ray"
        return ("infeasible", y)
    res = _optimum(R, c, h, trace)
    if res is not None:
        trace["route"] = "repair"
    return res


def _solve(A, b, c, trace):
    m, n = len(A), len(c)
    R = _Rows(A, b)
    seen = []
    for k, options in enumerate(STRATEGIES):
        t0 = time.perf_counter()
        h = _run(c, [None] * n, [None] * n, A, [None] * m, b, True, options)
        status = _read_status(h)
        if status == "unbounded or infeasible":
            h0 = _run([0] * n, [None] * n, [None] * n, A, [None] * m, b, True, options)
            s0 = _read_status(h0)
            if s0 == "infeasible":
                h, status = h0, "infeasible"
            elif s0 == "optimal":
                status = "unbounded"
        t1 = time.perf_counter()
        trace["highs_seconds"] += t1 - t0
        seen.append(status)
        trace["status"] = status
        trace["attempts"] = k + 1
        if status == "unbounded":
            trace["route"] = "report"
            return ("unbounded", "HiGHS ends with the status 'unbounded': the objective has no upper limit. "
                                 "The servant has no exact certificate for this case.")
        res = None
        if status in ("optimal", "infeasible"):
            res = _rebuild(R, c, h, status, trace)
        trace["rebuild_seconds"] += time.perf_counter() - t1
        if res is not None:
            return res
        if k == 0:
            trace["repair_tried"] = True
    said = ", ".join(repr(s) for s in seen)
    if n <= SMALL_VARIABLES and m <= SMALL_ROWS:
        trace["route"] = "fallback"
        return _own(A, b, c, f"HiGHS ends with the statuses {said}, and no exact certificate could be rebuilt.")
    trace["route"] = "report"
    return ("failed", f"HiGHS ends with the statuses {said}, and no exact certificate could be rebuilt. The problem "
                      f"is larger than the package's own solver takes here ({SMALL_VARIABLES} variables and "
                      f"{SMALL_ROWS} rows).")


def propose(question):
    """A proposal under the contract: form value with an `optimum` unknown, or form none (linear)."""
    D = C.compile_decl(question["laws"])
    u = question["unknowns"][0]
    held, cons = question.get("held") or {}, question.get("constraints")
    base = {"servant": NAME, "version": _version()}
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
        return {**base, "kind": "failed", "said": res[1]}
    x, y, val = res[1], res[2], res[3]
    if question["form"] in ("none", "model"):
        return {**base, "kind": "model", "claim": {v: C.q2s(xi) for v, xi in zip(lf["vars"], x)},
                "claimed_standing": "MEASURED" if slack else "EXACT",
                "certificate_object": {"point": {v: C.q2s(xi) for v, xi in zip(lf["vars"], x)}, **slack}}
    value = (val + C.parse_q(lf["c0"])) * (1 if u["optimum"] == "max" else -1)
    return {**base, "kind": "value", "claim": C.q2s(value), "claimed_standing": "EXACT",
            "certificate_object": {"x": [C.q2s(v) for v in x], "y": [C.q2s(v) for v in y]}}
