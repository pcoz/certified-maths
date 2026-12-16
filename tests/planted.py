"""the planted wrong servant: a deliberately unreliable servant for testing the core.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Honest on most questions (it calls the honest finders) and wrong on a declared share, in these
ways: a wrong value (off by a declared amount, or the value at the wrong vertex), an interval too narrow
(the honest enclosure shrunk inward), an interval shifted (the honest enclosure moved up by 1/100), and a false "none" with a forged certificate object (a single leaf over
the whole box naming a law that does not refute it; a split outside the box; a split with a half missing).
Every corruption is recorded in the `planted` list so a test can count refusals against plantings.
"""
from __future__ import annotations

from fractions import Fraction

from certified_maths import certify as C, servant_boxes, servant_numerics, servant_rational

NAME = "planted-wrong"
VERSION = "0.1; wrong on a declared share"
MODES = ("wrong_value", "wrong_vertex", "narrow", "shifted", "forged_none_leaf", "forged_none_split", "missing_half")


class Planted:
    def __init__(self, plan):
        """plan: {question id: mode}; a question's id is question["line"]."""
        self.plan = dict(plan)
        self.planted = []

    def propose(self, question):
        mode = self.plan.get(question.get("line"))
        u = question["unknowns"][0]
        if question["form"] == "none" or mode in ("forged_none_leaf", "forged_none_split", "missing_half"):
            honest = servant_boxes.propose(question)
        elif question["form"] == "bound":
            honest = servant_numerics.propose(question)
        else:
            honest = servant_rational.propose(question)
        p = {**honest, "servant": NAME, "version": VERSION}
        if mode is None:
            return p
        self.planted.append((question.get("line"), mode))
        if mode == "wrong_value":
            p["claim"] = C.q2s(C.parse_q(p["claim"]) + Fraction(1, 100))
        elif mode == "wrong_vertex":
            D = C.compile_decl(question["laws"])
            box = D.box(question["held"], question["world"])
            at = {v: C.q2s(hi) for v, (lo, hi) in box.items()}           # the far corner, not the worst
            p["claim"] = C.q2s(C.value_of(D, u["name"], {**question["held"], **at}))
            p["certificate_object"] = {"at": at}
        elif mode == "shifted":                                     # a wrong value for an enclosure (moved up by 1/100)
            lo, hi = (C.parse_q(x) for x in p["claim"])
            p["claim"] = [C.q2s(lo + Fraction(1, 100)), C.q2s(hi + Fraction(1, 100))]
        elif mode == "narrow":
            lo, hi = (C.parse_q(x) for x in p["claim"])
            w = hi - lo
            p["claim"] = [C.q2s(lo + w / 4 + Fraction(1, 10**6)), C.q2s(hi - w / 4 - Fraction(1, 10**6))]
        else:
            D = C.compile_decl(question["laws"])
            box = D.box(question["held"], question["world"])
            law = (question.get("constraints") or D.law_order)[0]
            v = sorted(box)[0]
            lo, hi = box[v]
            if mode == "forged_none_leaf":
                cover = {"leaf": {"refuted_by": law}}
            elif mode == "forged_none_split":
                cover = {"split": v, "at": C.q2s(hi + 1), "lo": {"leaf": {"refuted_by": law}},
                         "hi": {"leaf": {"refuted_by": law}}}
            else:
                cover = {"split": v, "at": C.q2s((lo + hi) / 2), "lo": {"leaf": {"refuted_by": law}}}
            p.update({"kind": "none", "claim": None, "claimed_standing": "EXACT",
                      "certificate_object": {"cover": cover}})
        return p
