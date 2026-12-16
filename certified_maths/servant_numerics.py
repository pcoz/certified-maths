"""servant_numerics: a servant for validated numerics by subdivision (untrusted finder).

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Encloses an expression over a box by splitting the box (best-first on the piece that sets the bound) and
returns the enclosure with its decomposition, a bisection tree, as the certificate object; encloses a root by
bisection on signs; encloses an integral on a uniform partition.  It may use the core's interval library;
its results count only after the core re-checks them.
"""
from __future__ import annotations

import itertools
import platform
from fractions import Fraction

from . import certify as C

NAME = "numerics-bisect"
VERSION = f"0.1; certify interval library, CPython {platform.python_version()}"


def _enc(D, target, hs, piece, fac, form):
    try:
        return C._piece_enclosure(D, target, hs, piece, fac, form)
    except C.Domain:
        return C.Iv(-C._INF, C._INF)


def enclose(D, target, held, world, of="range", width="1/1000", max_leaves=4000, form="mean_value"):
    """(claim [lo, hi] as Fractions, the cover tree, leaves) for target over the box."""
    D = C.compile_decl(D)
    hs, box = D.held_si(held), D.box(held, world)
    fac, _ = D.target_unit(target)
    tol = C.parse_q(width)
    widths = {v: (hi - lo) for v, (lo, hi) in box.items()}
    root = {"leaf": {"form": form}}
    leaves = {0: (root, dict(box), _enc(D, target, hs, box, fac, form))}
    ids = itertools.count(1)

    def bound():
        e = [t[2] for t in leaves.values()]
        if of == "min":
            return min(x.lo for x in e), min(x.hi for x in e)
        if of == "max":
            return max(x.lo for x in e), max(x.hi for x in e)
        return min(x.lo for x in e), max(x.hi for x in e)

    turn = 0
    while len(leaves) < max_leaves:
        lo, hi = bound()
        if hi - lo <= tol:
            break
        if of == "min":
            key = min(leaves, key=lambda k: leaves[k][2].lo)
        elif of == "max":
            key = max(leaves, key=lambda k: leaves[k][2].hi)
        else:
            turn ^= 1
            key = (min(leaves, key=lambda k: leaves[k][2].lo) if turn
                   else max(leaves, key=lambda k: leaves[k][2].hi))
        node, piece, enc = leaves[key]
        v = max(piece, key=lambda n: (piece[n][1] - piece[n][0]) / widths[n] if widths[n] else -1)
        a, b = piece[v]
        if a == b:
            break                                    # the piece that sets the bound is a point: no finer split
        del leaves[key]
        m = (a + b) / 2
        lo_n, hi_n = {"leaf": {"form": form}}, {"leaf": {"form": form}}
        node.clear()
        node.update({"split": v, "at": C.q2s(m), "lo": lo_n, "hi": hi_n})
        for child, pc in ((lo_n, {**piece, v: (a, m)}), (hi_n, {**piece, v: (m, b)})):
            leaves[next(ids)] = (child, pc, _enc(D, target, hs, pc, fac, form))
    lo, hi = bound()
    return (Fraction(lo), Fraction(hi)), root, len(leaves)


def root_enclosure(D, target, var, held, lo, hi, width="1/1000000", max_steps=200):
    """Bisection on exact or enclosed signs; returns (l, u) or None."""
    D = C.compile_decl(D)
    hs = {k: v for k, v in D.held_si(held).items() if k != var}
    l, u = C.parse_q(lo), C.parse_q(hi)
    sl, _ = C._sign_at(D, target, hs, var, l)
    su, _ = C._sign_at(D, target, hs, var, u)
    if sl == 0 or su == 0 or sl == su:
        return None
    for _ in range(max_steps):
        if u - l <= C.parse_q(width):
            break
        m = (l + u) / 2
        sm, _ = C._sign_at(D, target, hs, var, m)
        if sm == 0:
            # exact zero or an unresolved sign: shrink around m
            eps = (u - l) / 1024
            return (m - eps, m + eps)
        if sm == sl:
            l = m
        else:
            u = m
    return (l, u)


def integrate(D, integrand, var, held, a, b, pieces=64):
    """A uniform partition with the integrand's enclosure per piece; the outward sum as the claim."""
    D = C.compile_decl(D)
    hs = {k: v for k, v in D.held_si(held).items() if k != var}
    fac, _ = D.target_unit(integrand)
    a, b = C.parse_q(a), C.parse_q(b)
    ts = [a + (b - a) * Fraction(i, pieces) for i in range(pieces + 1)]
    total, encs = C.Iv(0.0, 0.0), []
    for i in range(pieces):
        e = C._piece_enclosure(D, integrand, hs, {var: (ts[i], ts[i + 1])}, fac)
        encs.append([C._qf(e.lo), C._qf(e.hi)])
        total = C.iv_add(total, C.iv_mul(e, C.iv_q(ts[i + 1] - ts[i], False)))
    return (Fraction(total.lo), Fraction(total.hi)), [C.q2s(t) for t in ts], encs


def propose(question):
    D = C.compile_decl(question["laws"])
    u = question["unknowns"][0]
    held, world = question.get("held") or {}, question.get("world") or {}
    ws = question.get("would_settle") or {}
    base = {"servant": NAME, "version": VERSION, "claimed_standing": "MEASURED"}
    if "integral" in u:
        var = u["integral"]["var"]
        lo, hi = D.box(held, {var: world[var]})[var]
        (cl, ch), pts, encs = integrate(D, u["name"], var, held, lo, hi, int(ws.get("pieces", 64)))
        return {**base, "kind": "bound", "claim": [C.q2s(cl), C.q2s(ch)],
                "certificate_object": {"points": pts, "enclosures": encs}}
    if "root" in u:
        var = u["root"]["var"]
        lo, hi = D.box(held, {var: world[var]})[var]
        r = root_enclosure(D, u["name"], var, held, lo, hi, ws.get("width", "1/1000000"))
        if r is None:
            return {**base, "kind": "failed", "said": "no sign change at the search interval's ends"}
        return {**base, "kind": "bound", "claim": [C.q2s(r[0]), C.q2s(r[1])], "certificate_object": {"method": "signs"}}
    (cl, ch), tree, n = enclose(D, u["name"], held, world, u.get("over", "range"), ws.get("width", "1/1000"),
                                int(ws.get("max_leaves", 4000)))
    return {**base, "kind": "bound", "claim": [C.q2s(cl), C.q2s(ch)], "certificate_object": {"cover": tree},
            "cost": {"leaves": n}}
