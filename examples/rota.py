# Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.
"""A rota that cannot be covered, the evidence of it, and the cheapest rota once a fourth person joins."""
from certified_maths import check_impossible, impossible, minimise

RULES = ["ann + bob + cat >= 30", "ann <= 8", "bob <= 8", "cat <= 8", "ann >= 0", "bob >= 0", "cat >= 0"]

first = impossible(RULES)
print("Impossible:", first.answer)
print(first.why)

# The evidence is one figure for each rule. Anyone who holds the rules can check it.
print("Figures:", [str(m) for m in first.evidence["multipliers"]])
print("Checked again:", check_impossible(RULES, **first.evidence).answer)

with_dan = ["ann + bob + cat + dan >= 30"] + RULES[1:] + ["dan <= 8", "dan >= 0"]
best = minimise("15*ann + 14*bob + 16*cat + 20*dan", with_dan)
print(best.why)
