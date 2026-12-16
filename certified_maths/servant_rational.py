"""servant_rational: a servant for exact rational values, and the least over a box by its vertices.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Untrusted finder.  A plain value is computed by exact substitution.  For "the least (or greatest) of a
target over the world box" it evaluates the target exactly at every vertex of the box (up to a cap) and
proposes the best vertex with its value.  It claims EXACT; the core's check (certify.check_extremum)
certifies that the best vertex is the worst case over the whole box by the derivative signs, which this
servant does not do.
"""
from __future__ import annotations

import itertools
import platform

from . import certify as C

NAME = "rational-vertices"
VERSION = f"0.1; fractions (CPython {platform.python_version()})"


def least_vertex(D, target, held, world, sense="min", cap=16):
    D = C.compile_decl(D)
    box = D.box(held, world)
    names = sorted(box)
    if len(names) > cap:
        return None
    best = None
    for combo in itertools.product(*[sorted({box[v][0], box[v][1]}) for v in names]):
        pt = {v: C.q2s(x) for v, x in zip(names, combo)}
        val = C.value_of(D, target, {**held, **pt})
        if best is None or (val < best[0] if sense == "min" else val > best[0]):
            best = (val, pt)
    return best


def propose(question):
    D = C.compile_decl(question["laws"])
    u = question["unknowns"][0]
    held, world = question.get("held") or {}, question.get("world") or {}
    base = {"servant": NAME, "version": VERSION, "claimed_standing": "EXACT"}
    if "over" in u:
        r = least_vertex(D, u["name"], held, world, u["over"])
        if r is None:
            return {**base, "kind": "failed", "said": "too many vertices"}
        return {**base, "kind": "value", "claim": C.q2s(r[0]), "certificate_object": {"at": r[1]}}
    return {**base, "kind": "value", "claim": C.q2s(C.value_of(D, u["name"], held)), "certificate_object": {"at": {}}}
