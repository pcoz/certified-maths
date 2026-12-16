"""servant_boxes: a servant for constraint solving over the reals on a box, by branch-and-bound.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Untrusted finder, written in this package and outside the trusted file.  For "is there a point of the box at which
every one of these laws holds?": splits the box; a piece on which one interval evaluation refutes some law
becomes a leaf naming that law; at each piece's centre (a rational point) every law is tried exactly, and a
point where all hold is returned as a model.  If every piece is refuted the cover is returned as a "none"
with the tree as its certificate object.  It emits the cover natively, so the core's cover checker meets it
before any outside solver.

Candidates first: before any splitting, cheap points are tried, in this order -- for each law asked
whose two sides the core's extremum() can place, the vertex it reports as the greatest slack for that law
(for a law "x < t" asked as a model, the argmin of x: the worst corner of x); every corner
of the box when the box has at most CORNER_CAP free dimensions; then the midpoint of each face (the centre
with one coordinate at one end).  Each candidate is offered to the core's own model check, first as a
rational point (EXACT) and, where the laws are not rational at the point, as a degenerate box (MEASURED);
the first the core accepts is proposed as the model.  If none is accepted, the search below runs, and its
"none" path is not affected by the candidates.
"""
from __future__ import annotations

import platform
from collections import deque

from . import certify as C

NAME = "boxes-bnb"
VERSION = f"0.2; certify interval library, CPython {platform.python_version()}"


CORNER_CAP = 10                                          # corners tried only up to 2**10 = 1024 of them


def _slack_expr(rel):
    """The law's slack, whose greatest over the box is the best point for the law [rel, lhs, rhs] (lhs - rhs for
    >=, >; rhs - lhs for <=, <); None for == , which it does not place."""
    op, lhs, rhs = rel
    if op in (">=", ">"):
        return ["-", lhs, rhs]
    if op in ("<=", "<"):
        return ["-", rhs, lhs]
    return None


def candidates(D, laws, held, world, box, corner_cap=CORNER_CAP):
    """The points tried before bisecting, in order, each a {variable: Fraction} in declared units."""
    seen, out = set(), []

    def add(pt):
        key = tuple(sorted(pt.items()))
        if key not in seen:
            seen.add(key)
            out.append(pt)

    for name in laws:                                    # the vertex the core reports as the law's best (its argmin of
                                                         # the negated slack: for a law "x < t", the argmin of x)
        g = _slack_expr(D.laws[name]["rel"])
        if g is None:
            continue
        try:
            r = C.extremum(D, g, held, world, "max")
        except Exception:                                # an untrusted helper: a failure here only skips it
            continue
        am = (r.get("detail") or {}).get("argmin")
        if isinstance(am, dict) and set(am) >= set(box):
            try:
                add({v: C.parse_q(am[v]) for v in box})
            except C.Refused:
                pass
    free = [v for v, (lo, hi) in box.items() if lo != hi]
    if len(free) <= corner_cap:                          # every corner, when the dimension is small
        for bits in range(2 ** len(free)):
            pt = {v: lo for v, (lo, hi) in box.items()}
            for k, v in enumerate(free):
                pt[v] = box[v][1] if (bits >> k) & 1 else box[v][0]
            add(pt)
    centre = {v: (lo + hi) / 2 for v, (lo, hi) in box.items()}
    for v in free:                                       # each face's midpoint
        for end in box[v]:
            add({**centre, v: end})
    return out


def try_candidates(D, laws, held, world, box):
    """The first candidate the core's model check accepts: ("model", point) or ("box_model", box); else None."""
    for pt in candidates(D, laws, held, world, box):
        ps = {v: C.q2s(x) for v, x in pt.items()}
        r = C.check_model(D, laws, held, point=ps, world=world)
        if r["verdict"] == "accepted":
            return ("model", pt)
        if r["verdict"] == "undecided":                  # not rational at the point: a degenerate box instead
            bm = {v: [x, x] for v, x in ps.items()}
            r = C.check_model(D, laws, held, box_model=bm, world=world)
            if r["verdict"] == "accepted":
                return ("box_model", pt)
    return None


def search(D, laws, held, world, max_leaves=20000, max_depth=200, first=True, delta=0):
    """("model", point) | ("box_model", point) | ("none", tree, leaves) | ("timed_out", leaves).  With first=True
    the candidates (try_candidates) are offered to the core before any split.  delta: the amount, in SI units, by
    which a law may be missed."""
    delta = C.parse_q(delta)
    D = C.compile_decl(D)
    laws = list(laws or D.law_order)
    hs, box = D.held_si(held), D.box(held, world)
    if first:
        hit = try_candidates(D, laws, held, world, box)
        if hit is not None:
            return hit
    widths = {v: (hi - lo) for v, (lo, hi) in box.items()}
    root = {}
    stack = deque([(root, dict(box), 0)])               # breadth-first: no run down one boundary
    leaves = 0
    while stack:
        node, piece, depth = stack.popleft()
        refuter = None
        for name in laws:
            try:
                if C._refuted(D, D.laws[name]["rel"], hs, piece, delta):
                    refuter = name
                    break
            except C.Domain:
                continue
        if refuter is not None:
            node["leaf"] = {"refuted_by": refuter}
            leaves += 1
            continue
        centre = {v: (lo + hi) / 2 for v, (lo, hi) in piece.items()}
        env = D.env(C.EXACT, {**hs, **{v: x * D.q[v]["fac"] for v, x in centre.items()}}, {})
        try:
            if all(C._holds_exact(D.laws[n]["rel"], env, delta)[0] for n in laws):
                return ("model", centre)
        except (C.Domain, C.NotRational):
            pass
        if leaves + len(stack) >= max_leaves or depth >= max_depth:
            return ("timed_out", leaves)
        v = max(piece, key=lambda n: (piece[n][1] - piece[n][0]) / widths[n] if widths[n] else -1)
        a, b = piece[v]
        if a == b:
            return ("timed_out", leaves)
        m = (a + b) / 2
        lo_n, hi_n = {}, {}
        node.update({"split": v, "at": C.q2s(m), "lo": lo_n, "hi": hi_n})
        stack.append((lo_n, {**piece, v: (a, m)}, depth + 1))
        stack.append((hi_n, {**piece, v: (m, b)}, depth + 1))
    return ("none", root, leaves)


def propose(question):
    D = C.compile_decl(question["laws"])
    held, world = question.get("held") or {}, question.get("world") or {}
    cap = int((question.get("budget") or {}).get("steps", 20000))
    res, slack = search(D, question.get("constraints"), held, world, cap), {}
    if res[0] == "none" and question.get("delta") is not None:             # the laws may be missed by this amount
        res = search(D, question.get("constraints"), held, world, cap, first=False, delta=question["delta"])
        slack = {"delta": question["delta"]}
    base = {"servant": NAME, "version": VERSION}
    if res[0] == "model":
        pt = {v: C.q2s(x) for v, x in res[1].items()}
        return {**base, "kind": "model", "claim": pt, "claimed_standing": "MEASURED" if slack else "EXACT",
                "certificate_object": {"point": pt, **slack}}
    if res[0] == "box_model":
        pt = {v: C.q2s(x) for v, x in res[1].items()}
        bm = {v: [x, x] for v, x in pt.items()}
        return {**base, "kind": "model", "claim": pt, "claimed_standing": "MEASURED", "certificate_object": {"box": bm}}
    if res[0] == "none":
        return {**base, "kind": "none", "claim": None, "claimed_standing": "EXACT",
                "certificate_object": {"cover": res[1]}, "cost": {"leaves": res[2]}}
    return {**base, "kind": "timed_out", "cost": {"leaves": res[1]}}
