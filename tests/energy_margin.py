"""A worked declaration for the tests: the energy margin of a drone's route under a bounded wind.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

The package itself names no energy, wind or drone: the core and the servants see quantities, laws and a box.

Quantities (with units): battery capacity E0 (Wh); reserve share r; per leg i its climb dh_i (m) and length
d_i (m); airspeed va (m/s); the wind bound W (m/s); the climb cost c (Wh/m); and either a constant power P
(W), or a ground-speed power model P(v) = a + b v^3 (a in W, b in W*s^3/m^3), in which form the leg lengths
come from waypoint coordinates (x_k, y_k) (m), d_i = sqrt(dx^2 + dy^2).  The wind's component along leg i,
w_i, lies in [-W, W] (the world box).

Laws: ground speed va + w_i; constant power: leg energy P d_i / (va + w_i) + c max(dh_i, 0); power model:
d_i (a / v_i + b v_i^2) + c max(dh_i, 0) with v_i = va + w_i; the margin is E0 minus the sum; reserve:
margin >= r E0; wind limit: va > W.  Optional cliff band: the altitude after leg i, h0 plus the climbs so
far, at or above a declared floor f_i.

Instances are generated from a declared seed at a fixed decimal scale (metres to 0.1 m, watt-hours to
0.001 Wh, speeds to 0.01 m/s, power to 0.1 W).  Their answers come from
energy_margin_key.py.  The folder independent/ holds a second set of instances with a key of its own.
"""
from __future__ import annotations

import random
from fractions import Fraction

from certified_maths.certify import q2s


def _sum(terms):
    return ["+", *terms] if len(terms) > 1 else ["+", terms[0], "0"]


def declaration(inst):
    """(the declaration, the given, the world) for one instance; inst values are "n/d" strings."""
    n = len(inst["legs"])
    cubic = "a" in inst
    q = {"E0": "Wh", "r": "1", "va": "m/s", "W": "m/s", "c": "Wh/m"}
    if cubic:
        q.update({"a": "W", "b": "W*s^3/m^3"})
    else:
        q["P"] = "W"
    held = {k: inst[k] for k in q}
    defs, laws = [], []
    for i, leg in enumerate(inst["legs"], 1):
        q[f"dh{i}"] = "m"
        q[f"w{i}"] = "m/s"
        held[f"dh{i}"] = leg["dh"]
        climb = ["*", "c", ["max", f"dh{i}", "0"]]
        if cubic:
            for k in (i - 1, i):
                q.setdefault(f"x{k}", "m")
                q.setdefault(f"y{k}", "m")
                held[f"x{k}"], held[f"y{k}"] = inst["waypoints"][k]
            defs.append({"name": f"d{i}", "unit": "m",
                         "expr": ["sqrt", ["+", ["pow", ["-", f"x{i}", f"x{i-1}"], 2],
                                           ["pow", ["-", f"y{i}", f"y{i-1}"], 2]]]})
            defs.append({"name": f"v{i}", "unit": "m/s", "expr": ["+", "va", f"w{i}"]})
            fly = ["*", f"d{i}", ["+", ["/", "a", f"v{i}"], ["*", "b", ["pow", f"v{i}", 2]]]]
        else:
            q[f"d{i}"] = "m"
            held[f"d{i}"] = leg["d"]
            fly = ["/", ["*", "P", f"d{i}"], ["+", "va", f"w{i}"]]
        defs.append({"name": f"e{i}", "unit": "Wh", "expr": ["+", fly, climb]})
    defs.append({"name": "spent", "unit": "Wh", "expr": _sum([f"e{i}" for i in range(1, n + 1)])})
    defs.append({"name": "margin", "unit": "Wh", "expr": ["-", "E0", "spent"]})
    laws.append({"name": "reserve", "rel": [">=", "margin", ["*", "r", "E0"]]})
    laws.append({"name": "wind_limit", "rel": [">", "va", "W"]})
    if "floors" in inst:
        q["h0"] = "m"
        held["h0"] = inst["h0"]
        for i, f in enumerate(inst["floors"], 1):
            q[f"floor{i}"] = "m"
            held[f"floor{i}"] = f
            defs.append({"name": f"alt{i}", "unit": "m", "expr": _sum(["h0"] + [f"dh{k}" for k in range(1, i + 1)])})
            laws.append({"name": f"band{i}", "rel": [">=", f"alt{i}", f"floor{i}"]})
    decl = {"quantities": q, "definitions": defs, "laws": laws}
    world = {f"w{i}": [["neg", "W"], "W"] for i in range(1, n + 1)}
    return decl, held, world


def _r(rng, lo, hi, scale):
    return q2s(Fraction(rng.randint(int(lo * scale), int(hi * scale)), scale))


def instances(seed=59, n=20, cubic=False):
    """n instances from the declared seed; E0 is placed so that some instances hold the reserve and some do
    not (the generator uses a float estimate only to place E0; the key is exact and apart)."""
    rng = random.Random(seed * 1000 + (7 if cubic else 0))
    out = []
    for _ in range(n):
        k = rng.randint(1, 6)
        va = _r(rng, 10, 25, 100)
        W = _r(rng, 0, 0.8 * float(Fraction(va)), 100)
        inst = {"r": "1/5", "va": va, "W": W, "c": _r(rng, 0.001, 0.05, 1000)}
        legs = [{"dh": _r(rng, -200, 300, 10)} for _ in range(k)]
        vlo, vhi = float(Fraction(va)) - float(Fraction(W)), float(Fraction(va)) + float(Fraction(W))
        if cubic:
            inst["a"] = _r(rng, 50, 300, 10)
            inst["b"] = _r(rng, 0.005, 0.05, 1000)
            pts = [(Fraction(0), Fraction(0))]
            for _ in range(k):
                x, y = pts[-1]
                pts.append((x + Fraction(rng.randint(-60000, 60000), 10), y + Fraction(rng.randint(-60000, 60000), 10)))
            inst["waypoints"] = [(q2s(x), q2s(y)) for x, y in pts]
            a, b = float(Fraction(inst["a"])), float(Fraction(inst["b"]))
            est = sum(((float(pts[i][0] - pts[i - 1][0]) ** 2 + float(pts[i][1] - pts[i - 1][1]) ** 2) ** 0.5)
                      * max(a / v + b * v * v for v in (vlo, vhi)) / 3600 for i in range(1, k + 1))
        else:
            inst["P"] = _r(rng, 80, 600, 10)
            for leg in legs:
                leg["d"] = _r(rng, 500, 8000, 10)
            est = sum(float(Fraction(inst["P"])) * float(Fraction(l["d"])) / (3600 * vlo) for l in legs)
        est += sum(float(Fraction(inst["c"])) * max(float(Fraction(l["dh"])), 0) for l in legs)
        inst["E0"] = _r(rng, est * 1.0, est * 1.6 + 1, 1000)
        inst["legs"] = legs
        out.append(inst)
    return out


WORKED = {   # the worked instance: three legs, constant power
    "E0": "120", "r": "1/5", "va": "15", "W": "5", "P": "240", "c": "1/50",
    "legs": [{"d": "3000", "dh": "50"}, {"d": "4500", "dh": "-20"}, {"d": "2400", "dh": "0"}],
}
