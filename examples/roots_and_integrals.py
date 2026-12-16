# Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.
"""The lower layer: a root and an integral, each found by a servant and checked by the core."""
from certified_maths import certify, servant_numerics, servants

SQUARE = {"quantities": {"x": "1"}, "definitions": [{"name": "f", "unit": "1", "expr": ["-", ["pow", "x", 2], "2"]}]}


def show(name, question):
    proposal = servants.ask(servant_numerics, question)
    outcome = servants.check(question, proposal)
    lo, hi = (float(certify.parse_q(end)) for end in outcome["bound"])
    print("%s: %s as %s, between %.6f and %.6f" % (name, outcome["verdict"], outcome["earned"], lo, hi))
    return proposal


root = {"form": "bound", "unknowns": [{"name": "f", "root": {"var": "x"}}], "held": {}, "laws": SQUARE,
        "world": {"x": ["1", "2"]}, "would_settle": {"width": "1/1000000"}}
proposal = show("The root of x*x - 2 between 1 and 2", root)

area = {"form": "bound", "unknowns": [{"name": "f", "integral": {"var": "x"}}], "held": {}, "laws": SQUARE,
        "world": {"x": ["2", "3"]}}
show("The integral of x*x - 2 from 2 to 3", area)

# A proposal that has been tampered with is refused, and the refusal says why.
wrong = dict(proposal, claim=["3/2", "8/5"])
print("A wrong root:", servants.check(root, wrong)["verdict"])
