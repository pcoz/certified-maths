"""exact_linear: exact solution of linear equations in fractions.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Untrusted: a helper for servants.  Its results are checked by the core like any other servant's.

Each row of a system is first multiplied by the least common multiple of its denominators, which leaves the
solutions unchanged and gives a system of whole numbers.  Elimination then follows Bareiss's fraction-free
method: each new entry is a two-by-two cross product divided exactly by the previous pivot.  Every intermediate
entry is the determinant of a submatrix of the whole-number system, so the numbers stay as small as the answer
needs.  The only fractions formed are those of the final answer.

The functions accept entries as fractions, whole numbers or rational strings such as "3/4".
- `solve(M, r)` solves a square system M z = r.  It returns the unique solution, or None when the system has no
  unique solution.
- `nullspace(M)` returns a basis of the solutions of M z = 0, each vector in whole numbers with no common factor.
- `solve_any(M, r)` solves a system of any shape.  It returns one solution and a basis of the solutions of the
  homogeneous system, or None when the system has no solution.
- `independent_rows(rows, order)` takes rows in the order given and keeps each one that is independent of those
  already kept.
- `rank(M)` returns the rank of M.
"""
from __future__ import annotations

import math
from fractions import Fraction


def _q(v):
    return v if isinstance(v, Fraction) else Fraction(v)


def _whole_row(row):
    """The row multiplied by the least common multiple of its denominators, as whole numbers."""
    row = [_q(v) for v in row]
    m = 1
    for v in row:
        m = m * v.denominator // math.gcd(m, v.denominator)
    return [v.numerator * (m // v.denominator) for v in row]


def _primitive(v):
    """The whole-number vector divided by the greatest common divisor of its entries."""
    g = 0
    for a in v:
        g = math.gcd(g, a)
    return v if g in (0, 1) else [a // g for a in v]


def _echelon(R, ncols):
    """Fraction-free Gauss-Jordan elimination of the whole-number rows R, in place, over the first ncols columns.

    Returns the pivot columns and the last pivot d.  On return, row i of the first len(pivots) rows has d in
    column pivots[i] and zero in every other pivot column; the rows below are zero in the first ncols columns."""
    prev = 1
    k = 0
    pivots = []
    nrows = len(R)
    for col in range(ncols):
        if k == nrows:
            break
        p = None
        for i in range(k, nrows):
            a = R[i][col]
            if a != 0 and (p is None or abs(a) < abs(R[p][col])):
                p = i
        if p is None:
            continue
        R[k], R[p] = R[p], R[k]
        pr = R[k]
        pv = pr[col]
        for i in range(nrows):
            if i == k:
                continue
            ri = R[i]
            f = ri[col]
            if f == 0:
                if pv != prev:
                    R[i] = [a * pv // prev for a in ri]
            else:
                R[i] = [(a * pv - f * b) // prev for a, b in zip(ri, pr)]
        prev = pv
        pivots.append(col)
        k += 1
    return pivots, prev


def solve(M, r):
    """The unique solution of the square system M z = r, as fractions, or None when it has none.

    Bareiss's elimination to a triangular form is followed by back substitution in whole numbers: d times each
    unknown is a whole number, where d is the last pivot."""
    n = len(M)
    if n == 0:
        return []
    if any(len(row) != n for row in M) or len(r) != n:
        raise ValueError("solve needs a square system and a right-hand side of the same length")
    R = [_whole_row(list(row) + [rv]) for row, rv in zip(M, r)]
    prev = 1
    for k in range(n):
        p = None
        for i in range(k, n):
            a = R[i][k]
            if a != 0 and (p is None or abs(a) < abs(R[p][k])):
                p = i
        if p is None:
            return None
        if p != k:
            R[k], R[p] = R[p], R[k]
        pr = R[k]
        pv = pr[k]
        tail = pr[k + 1:]
        for i in range(k + 1, n):
            ri = R[i]
            f = ri[k]
            ri[k] = 0
            if f == 0 and pv == prev:
                continue
            ri[k + 1:] = [(a * pv - f * b) // prev for a, b in zip(ri[k + 1:], tail)]
        prev = pv
    d = R[n - 1][n - 1]
    X = [0] * n
    for i in range(n - 1, -1, -1):
        row = R[i]
        s = d * row[n]
        for j in range(i + 1, n):
            s -= row[j] * X[j]
        X[i] = s // row[i]
    return [Fraction(x, d) for x in X]


def nullspace(M, ncols=None):
    """A basis of the solutions of M z = 0: whole-number vectors with no common factor, one for each column
    that holds no pivot.  ncols gives the number of columns when M has no rows."""
    ncols = len(M[0]) if M else (ncols or 0)
    R = [_whole_row(row) for row in M]
    pivots, d = _echelon(R, ncols)
    free = [j for j in range(ncols) if j not in set(pivots)]
    out = []
    for f in free:
        v = [0] * ncols
        v[f] = d
        for i, pc in enumerate(pivots):
            v[pc] = -R[i][f]
        out.append([Fraction(a) for a in _primitive(v)])
    return out


def solve_any(M, r):
    """One solution of M z = r and a basis of the solutions of M z = 0, or None when M z = r has no solution.

    The solution returned sets every unknown outside the pivot columns to zero."""
    ncols = len(M[0]) if M else 0
    R = [_whole_row(list(row) + [rv]) for row, rv in zip(M, r)]
    pivots, d = _echelon(R, ncols)
    k = len(pivots)
    if any(R[i][ncols] != 0 for i in range(k, len(R))):
        return None
    z = [Fraction(0)] * ncols
    for i, pc in enumerate(pivots):
        z[pc] = Fraction(R[i][ncols], d)
    free = [j for j in range(ncols) if j not in set(pivots)]
    basis = []
    for f in free:
        v = [0] * ncols
        v[f] = d
        for i, pc in enumerate(pivots):
            v[pc] = -R[i][f]
        basis.append([Fraction(a) for a in _primitive(v)])
    return z, basis


def independent_rows(rows, order=None, limit=None):
    """The indices of a maximal independent set of rows, chosen greedily in the given order.

    Each candidate row is reduced, in whole numbers, against the rows already kept.  It is kept when something
    other than zero remains.  The search stops early when `limit` rows are kept."""
    order = range(len(rows)) if order is None else order
    kept, basis = [], []                      # basis: (pivot column, reduced whole-number row)
    for idx in order:
        v = _whole_row(rows[idx])
        for pc, b in basis:
            f = v[pc]
            if f != 0:
                p = b[pc]
                v = _primitive([a * p - f * bb for a, bb in zip(v, b)])
        pc = next((j for j, a in enumerate(v) if a != 0), None)
        if pc is not None:
            basis.append((pc, v))
            kept.append(idx)
            if limit is not None and len(kept) >= limit:
                break
    return kept


def rank(M):
    if not M:
        return 0
    R = [_whole_row(row) for row in M]
    return len(_echelon(R, len(R[0]))[0])


def transpose(M, ncols=None):
    ncols = len(M[0]) if M else (ncols or 0)
    return [[row[j] for row in M] for j in range(ncols)]
