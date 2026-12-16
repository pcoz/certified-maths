"""linear: the lower layer for linear constraints held as matrices.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

For a program that already holds its problem as "maximise c x subject to A x <= b, x free", with entries as
fractions, whole numbers or rational strings such as "3/4".  Each function returns exactly the object that the
function below it returns, without changing it.

- solve(A, b, c, solver="auto") is servant_lp.solve or servant_highs.solve: ("optimal", x, y, value),
  ("infeasible", y), or a report, ("unbounded", ...) or ("failed", ...).  solver="own" selects the package's own
  exact simplex, solver="highs" the HiGHS solver, and solver="auto" HiGHS when highspy can be imported and the
  own solver otherwise.  trace, a dict, receives the HiGHS route and times when HiGHS is used.
- check_optimum(A, b, c, x, y, c0="0") is certify.check_lp_optimum.
- check_impossible(A, b, y) is certify.check_farkas.
- solver_name(solver) gives the solver that solver="auto", "own" or "highs" selects: "HiGHS" or "own".
"""
from __future__ import annotations

from . import certify as C
from . import servant_highs, servant_lp

__all__ = ["solve", "check_optimum", "check_impossible", "solver_name"]

SOLVERS = ("auto", "own", "highs")


def solver_name(solver="auto"):
    if solver not in SOLVERS:
        raise ValueError('solver is "auto", "own" or "highs", not %r' % (solver,))
    if solver == "auto":
        return "HiGHS" if servant_highs._highspy() is not None else "own"
    return "HiGHS" if solver == "highs" else "own"


def solve(A, b, c, solver="auto", trace=None):
    """max c^T x subject to A x <= b, x free, by the solver chosen."""
    if solver_name(solver) == "HiGHS":
        return servant_highs.solve(A, b, c, trace)
    return servant_lp.solve(A, b, c)


def check_optimum(A, b, c, x, y, c0="0"):
    """The core's check of a best point x with its supporting vector y."""
    return C.check_lp_optimum(A, b, c, x, y, c0)


def check_impossible(A, b, y):
    """The core's check of multipliers y showing that A x <= b has no solution."""
    return C.check_farkas(A, b, y)
