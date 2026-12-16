# Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.
"""Answers proposed by an outside source, such as a solver or a language model, and used only once they are checked."""
from certified_maths import check_optimum

QUESTION = "How should 40 hours be split between two products to earn the most?"
OBJECTIVE = "40*a + 30*b"
RULES = ["a + b <= 40", "20*a + 10*b <= 600", "a >= 0", "b >= 0"]

# Each proposal gives the split and one figure for each rule. The figures are what shows that no split earns more.
PROPOSALS = [
    ("the first", {"a": "30", "b": "10"}, ["40", "0", "0", "0"]),     # breaks the budget
    ("the second", {"a": "30", "b": "0"}, ["0", "2", "0", "0"]),      # allowed, and not the best
    ("the third", {"a": "20", "b": "20"}, ["20", "1", "0", "0"]),
]

print(QUESTION)
for name, point, figures in PROPOSALS:
    result = check_optimum(OBJECTIVE, RULES, point, figures)
    print("%s: %s. %s" % (name, "used" if result.answer else "refused", result.why))
