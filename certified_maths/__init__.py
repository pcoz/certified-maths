"""certified_maths: answers to arithmetic questions, each checked by a small trusted core before it is returned.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

The functions below are the usual way in.  Each returns a Result.

- evaluate(expression, values=None, unit=None): what is this expression worth, exactly?
- compare(left, relation, right, values=None): is this amount over, under, at least, at most or equal to that one?
- maximise(objective, constraints, values=None, solver="auto") and minimise(...): the best value of a linear
  objective within linear constraints, and where it occurs.
- impossible(constraints, values=None, solver="auto"): can these linear constraints all be met?
- worst_case(expression, ranges, fixed=None, sense="least", unit=None): the least or greatest value over every
  value of the inputs in their ranges.
- check_optimum(objective, constraints, point, dual, sense="max", values=None) and
  check_impossible(constraints, multipliers, values=None): is this answer, which came from somewhere else, right?

certified_maths.linear does the same solving and checking on matrices of fractions.  The modules certify (the
core), servants (the contract) and the servant_* solvers are the layers beneath.
"""
from .api import (Result, check_impossible, check_optimum, compare, evaluate, impossible, maximise, minimise,
                  worst_case)
from .text import TextError

RELEASE = "certified-maths-2.0"
__version__ = RELEASE.rsplit("-", 1)[1]

__all__ = ["Result", "TextError", "evaluate", "compare", "maximise", "minimise", "impossible", "worst_case",
           "check_optimum", "check_impossible"]
