"""Generated linear problems for the tests of the HiGHS servant, each with its answer known by construction.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Every problem is "maximise c x subject to A x <= b, x free", in fractions.  This file imports none of the
package's own code.  A solvable problem has a feasible point by construction, and its objective is a non-negative
combination of its rows, so the objective is bounded above.  An impossible problem is built around planted
multipliers y >= 0 with y A = 0 and y b < 0, so it is known to have no solution.  The oracle for the best value
is refs.lp_brute, which lists every corner of the feasible region in exact arithmetic.
"""
import math
from fractions import Fraction

from refs import lp_brute

Q = Fraction


def entry(rnd, frac=False, lo=-9, hi=9):
    """A whole number in [lo, hi], or with frac a fraction with a denominator from 2 to 6 about half the time."""
    if frac and rnd.random() < 0.5:
        d = rnd.randint(2, 6)
        return Q(rnd.randint(lo * d, hi * d), d)
    return Q(rnd.randint(lo, hi))


def _row(rnd, n, frac):
    r = [entry(rnd, frac) for _ in range(n)]
    while not any(r):
        r = [entry(rnd, frac) for _ in range(n)]
    return r


def rank(rows, n):
    """The rank of a list of rows of length n, by elimination in whole numbers: each row is scaled to whole
    numbers, and each reduced row is divided by the greatest common divisor of its entries."""
    M = []
    for r in rows:
        r = [Fraction(v) for v in r]
        d = 1
        for v in r:
            d = d * v.denominator // math.gcd(d, v.denominator)
        M.append([int(v * d) for v in r])
    k = 0
    for col in range(n):
        p = next((i for i in range(k, len(M)) if M[i][col] != 0), None)
        if p is None:
            continue
        M[k], M[p] = M[p], M[k]
        pk = M[k]
        for i in range(k + 1, len(M)):
            f = M[i][col]
            if f != 0:
                row = [a * pk[col] - f * b for a, b in zip(M[i], pk)]
                g = 0
                for a in row:
                    g = math.gcd(g, a)
                M[i] = [a // g for a in row] if g > 1 else row
        k += 1
    return k


def dot(u, v):
    return sum(a * b for a, b in zip(u, v))


def value_at(c, x):
    return dot(c, x)


def feasible(A, b, x):
    return all(dot(r, x) <= bi for r, bi in zip(A, b))


def _objective_from_rows(rnd, A, rows=None):
    """c = A^T w with w >= 0 non-zero on some rows: c x = w A x <= w b on the feasible set."""
    m = len(A)
    rows = list(range(m)) if rows is None else list(rows)
    k = rnd.randint(1, len(rows))
    w = [Q(0)] * m
    for i in rnd.sample(rows, k):
        w[i] = Q(rnd.randint(1, 5))
    n = len(A[0])
    return [sum(w[i] * A[i][j] for i in range(m)) for j in range(n)], w


def solvable(rnd, n, m, frac=False, zero_slack=0.3):
    """A feasible problem of rank n whose objective is bounded above: (A, b, c, x0)."""
    while True:
        A = [_row(rnd, n, frac) for _ in range(m)]
        if rank(A[:n], n) == n or rank(A, n) == n:
            break
    x0 = [Q(rnd.randint(-5, 5)) for _ in range(n)]
    b = [dot(r, x0) + (0 if rnd.random() < zero_slack else rnd.randint(1, 20)) for r in A]
    c, _ = _objective_from_rows(rnd, A)
    if not any(c):
        c[rnd.randrange(n)] = Q(0)
    return A, b, c, x0


def corner_count(m, n):
    return math.comb(m, n)


def small_solvable(rnd, n, frac=False, max_corners=400):
    """A solvable problem of n variables with few enough rows that every corner can be listed: (A, b, c, best)."""
    kmax = 2
    while kmax < 3 * n and corner_count(n + kmax + 1, n) <= max_corners:
        kmax += 1
    m = n + rnd.randint(2, kmax)
    A, b, c, _ = solvable(rnd, n, m, frac)
    return A, b, c, lp_brute(A, b, c)


def impossible(rnd, n, k, extra, frac=False):
    """A problem with no solution, built around planted multipliers with k non-zero entries: (A, b, y).

    k - 1 rows are drawn freely.  The k-th row is chosen so that the weighted sum of the k rows is zero, and its
    bound so that the weighted sum of the bounds is negative.  Further rows of any kind are added: a row added to
    an impossible system leaves it impossible.  The rows are then shuffled, and y with them."""
    ws = [Q(rnd.randint(1, 6)) for _ in range(k)]
    rows = [_row(rnd, n, frac) for _ in range(k - 1)]
    last = [-sum(ws[i] * rows[i][j] for i in range(k - 1)) / ws[-1] for j in range(n)]
    bs = [entry(rnd, frac, -20, 20) for _ in range(k - 1)]
    gap = Q(rnd.randint(1, 30), rnd.choice((1, 1, 2, 3)))
    b_last = (-gap - sum(w * bi for w, bi in zip(ws, bs))) / ws[-1]
    planted = list(zip(rows + [last], bs + [b_last], ws))
    for _ in range(extra):
        planted.append((_row(rnd, n, frac), entry(rnd, frac, -20, 20), Q(0)))
    rnd.shuffle(planted)
    A = [r for r, _, _ in planted]
    b = [bi for _, bi, _ in planted]
    y = [w for _, _, w in planted]
    assert all(dot([y[i] for i in range(len(A))], [A[i][j] for i in range(len(A))]) == 0 for j in range(n))
    assert dot(y, b) < 0
    return A, b, y


def repeated(rnd, n, frac=False):
    """A solvable problem with rows repeated exactly and as positive multiples: (A, b, c, best)."""
    A, b, c, best = small_solvable(rnd, n, frac, max_corners=200)
    rows = list(zip(A, b))
    for i in rnd.sample(range(len(A)), rnd.randint(1, min(4, len(A)))):
        k = Q(rnd.choice((1, 1, 2, 3)), rnd.choice((1, 2)))
        rows.append(([k * v for v in A[i]], k * b[i]))
    rnd.shuffle(rows)
    return [r for r, _ in rows], [bi for _, bi in rows], c, best


def several_best(rnd, n, frac=False):
    """A solvable problem whose objective is a positive multiple of a row that holds with equality at a feasible
    point, so the best value is that row's bound times the multiple and the best set is a face: (A, b, c, best)."""
    m = n + rnd.randint(2, n + 4)
    A, b, _, x0 = solvable(rnd, n, m, frac, zero_slack=0.0)
    i = rnd.randrange(m)
    b[i] = dot(A[i], x0)
    k = Q(rnd.randint(1, 4))
    return A, b, [k * v for v in A[i]], k * b[i]


def overdetermined(rnd, n, tight_extra, frac=False):
    """A problem whose best point x0 has n + tight_extra rows holding with equality: (A, b, c, best).

    Every tight row passes through x0; the objective is a non-negative combination of tight rows, so x0 is a best
    point and the best value is c x0.  Rows with slack are added."""
    while True:
        T = [_row(rnd, n, frac) for _ in range(n + tight_extra)]
        if rank(T, n) == n:
            break
    x0 = [Q(rnd.randint(-5, 5)) for _ in range(n)]
    rows = [(r, dot(r, x0)) for r in T]
    for _ in range(rnd.randint(0, n)):
        r = _row(rnd, n, frac)
        rows.append((r, dot(r, x0) + rnd.randint(1, 20)))
    c, _ = _objective_from_rows(rnd, [r for r, _ in rows], range(len(T)))
    rnd.shuffle(rows)
    A, b = [r for r, _ in rows], [bi for _, bi in rows]
    return A, b, c, value_at(c, x0)


def unbounded(rnd, n, m, frac=False):
    """A feasible problem whose objective has no upper limit: every row r has r d <= 0 for a direction d with
    c d > 0, and a point x0 is feasible.  (A, b, c)."""
    d = _row(rnd, n, False)
    x0 = [Q(rnd.randint(-5, 5)) for _ in range(n)]
    A, b = [], []
    for _ in range(m):
        r = _row(rnd, n, frac)
        if dot(r, d) > 0:
            r = [-v for v in r]
        A.append(r)
        b.append(dot(r, x0) + rnd.randint(0, 10))
    return A, b, list(d)


def square_system(rnd, n, frac=False, singular=False):
    """A square system M z = r with a known solution z0, or, with singular, a matrix of rank below n: (M, r, z0)."""
    while True:
        M = [[entry(rnd, frac) for _ in range(n)] for _ in range(n)]
        if singular:
            if n == 1:
                M = [[Q(0)]]
            else:
                # one row becomes a combination of up to two others
                i, *others = rnd.sample(range(n), min(n, 3))
                ks = [entry(rnd, frac) for _ in others]
                M[i] = [sum(k * M[j][col] for j, k in zip(others, ks)) for col in range(n)]
            if rank(M, n) < n:
                break
        elif rank(M, n) == n:
            break
    z0 = [entry(rnd, frac) for _ in range(n)]
    return M, [dot(row, z0) for row in M], z0


def wide_system(rnd, rows, cols, rank_wanted, frac=False):
    """A rows x cols matrix of rank at most rank_wanted, as products of random factors."""
    L = [[entry(rnd, frac, -4, 4) for _ in range(rank_wanted)] for _ in range(rows)]
    R = [[entry(rnd, frac, -4, 4) for _ in range(cols)] for _ in range(rank_wanted)]
    return [[sum(L[i][k] * R[k][j] for k in range(rank_wanted)) for j in range(cols)] for i in range(rows)]


def question(A, b, c=None):
    """The problem as a question of the contract: a declaration with one dimensionless quantity per variable, one
    law per row, and with c an objective `goal` to maximise (form value); without c, form none."""
    n = len(A[0])
    names = ["v%d" % j for j in range(n)]
    s = lambda q: "%d/%d" % (q.numerator, q.denominator)

    def lin(coef):
        terms = [["*", s(a), names[j]] for j, a in enumerate(coef) if a != 0]
        if not terms:
            return "0/1"
        return terms[0] if len(terms) == 1 else ["+"] + terms

    laws = [{"name": "row%d" % i, "rel": ["<=", lin(r), s(bi)]} for i, (r, bi) in enumerate(zip(A, b))]
    decl = {"quantities": {v: "1" for v in names}, "laws": laws}
    if c is None:
        return {"form": "none", "unknowns": [{"name": v} for v in names], "held": {}, "laws": decl}
    decl["definitions"] = [{"name": "goal", "unit": "1", "expr": lin(c)}]
    return {"form": "value", "unknowns": [{"name": "goal", "optimum": "max", "vars": names}], "held": {},
            "laws": decl}


def as_strings(M):
    return [["%d/%d" % (q.numerator, q.denominator) for q in row] for row in M]


def vec_strings(v):
    return ["%d/%d" % (q.numerator, q.denominator) for q in v]
