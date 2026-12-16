"""Generates instances.json, plans.json and key.json of this folder with reference.py.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

The instances are 41 flights under a bounded wind, 21 with constant power (C01 to C21) and 20 with a cubic power model
(Q01 to Q20).  The plans are 123 altered instances, three for each, each with a claimed margin.  The key gives the
answer to four questions: the least margin over every wind, whether each plan is lawful, whether some wind breaks the
reserve, and which instances carry a planted wrong answer.  Nothing here uses the package.

Every choice is drawn from random.Random(20261105) in a fixed order, so a run writes the same bytes again.

    python tests/independent/generate.py
"""
from __future__ import annotations

import json, os, random, sys
from decimal import Decimal
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reference as K

SEED = 20261105
rng = random.Random(SEED)

# ----------------------------------------------------------------------------- fixed scales

def q(x: Fraction, places: int) -> str:
    """Decimal string of a rational rounded to `places` decimals (half-up on the scaled integer)."""
    s = Fraction(10) ** places
    n = int(round(x * s))
    sign = "-" if n < 0 else ""
    n = abs(n)
    ip, fp = divmod(n, 10 ** places)
    return f"{sign}{ip}.{fp:0{places}d}" if places else f"{sign}{ip}"


SCALE = {"m": 1, "Wh": 3, "mps": 2, "W": 1, "Wh_per_m": 4, "b": 4}


def rq(lo: float, hi: float, places: int) -> str:
    """A uniformly random value in [lo, hi] at the given decimal scale, as a string."""
    s = 10 ** places
    return q(Fraction(rng.randint(int(lo * s), int(hi * s)), s), places)


def dec_str(x: Decimal, digits: int = K.OUT_DIGITS) -> str:
    return format(K.round_sig(x, digits), "f")


# ----------------------------------------------------------------------------- instance generation

def pick_r() -> str:
    return rng.choice(["0.2"] * 7 + ["0.15", "0.25", "0.3"])


def make_cliff(legs_dh: list[str]) -> tuple[str, list[str]]:
    """h0 and floors such that the base instance keeps the band, with some slack per leg."""
    h0 = Fraction(rq(80, 200, 1))
    alts, h = [], h0
    for dh in legs_dh:
        h += Fraction(dh)
        alts.append(h)
    floors = []
    for h in alts:
        slack = Fraction(rq(5, 40, 1))
        floors.append(q(h - slack, 1))
    return q(h0, 1), floors


def choose_E0(E_worst: Fraction, r: Fraction, near: bool, meet: bool) -> str:
    """E0 so that the least margin sits at a chosen offset from the reserve r E0:
    least margin = E0 - E_worst; want E0 - E_worst = r E0 + delta  ->  E0 = (E_worst + delta)/(1 - r)."""
    if near:
        delta = Fraction(rq(0.3, 3.0, 3))
        if delta > E_worst / 4:   # a small mission: keep the offset a small share of its energy
            delta = E_worst * Fraction(rq(0.02, 0.1, 3))
    elif meet:
        delta = E_worst * Fraction(rq(0.08, 0.5, 3))
    else:
        # fail the reserve but still complete the mission: 0 <= least margin < r E0 needs -r E_worst < delta
        delta = E_worst * Fraction(rq(0.05, float(r) * 0.9, 3))
    if not meet:
        delta = -delta
    E0 = (E_worst + delta) / (1 - r)
    return q(E0, SCALE["Wh"])


def gen_constant(idx: int, near: bool, meet: bool, zero_leg: bool, with_cliff: bool) -> dict:
    nlegs = rng.randint(3, 8)
    va = rq(12, 25, 2)
    W = rq(3, min(10, float(va) - 2), 2)
    P = rq(150, 600, 1)
    c = rq(0.001, 0.004, 4)
    r = pick_r()
    legs = []
    for i in range(nlegs):
        d = rq(200, 3000, 1)
        dh = rq(-150, 150, 1)
        legs.append({"d": d, "dh": dh})
    if zero_leg:
        legs[rng.randrange(nlegs)]["d"] = "0.0"
    inst = {"id": f"C{idx:02d}", "form": "constant", "E0": "0.000", "r": r, "va": va, "W": W,
            "P": P, "c": c, "legs": legs}
    if with_cliff:
        h0, floors = make_cliff([l["dh"] for l in legs])
        inst["h0"] = h0
        for l, f in zip(legs, floors):
            l["f"] = f
    # energy at the worst wind, then E0 from it
    parsed = K.read_instance(inst)
    E_worst = -K.margin_constant(parsed, [-parsed["W"]] * nlegs)  # E0 is 0 here
    inst["E0"] = choose_E0(E_worst, Fraction(r), near, meet)
    return inst


def gen_cubic(idx: int, near: bool, meet: bool, vstar_where: str, dup_wp: bool, with_cliff: bool) -> dict:
    nlegs = rng.randint(3, 8)
    va = Fraction(rq(12, 25, 2))
    W = Fraction(rq(3, min(10, float(va) - 2), 2))
    vlo, vhi = va - W, va + W
    a = Fraction(rq(80, 300, 1))
    # choose v* then b = a / (2 v*^3), b at 0.0001 W s^3/m^3
    if vstar_where == "inside":
        vstar = Fraction(rq(float(vlo) + 0.5, float(vhi) - 0.5, 2))
    elif vstar_where == "below":
        vstar = Fraction(rq(3, max(3.2, float(vlo) - 1.0), 2))
    else:  # above
        vstar = Fraction(rq(float(vhi) + 2, float(vhi) + 25, 2))
    b = Fraction(q(a / (2 * vstar ** 3), SCALE["b"]))
    if b == 0:
        b = Fraction("0.0001")
    c = rq(0.001, 0.004, 4)
    r = pick_r()
    x, y = Fraction(rq(0, 500, 1)), Fraction(rq(0, 500, 1))
    wps = [[q(x, 1), q(y, 1)]]
    legs = []
    for i in range(nlegs):
        ang = rng.uniform(0, 6.283185307179586)
        length = rng.uniform(200, 3000)
        import math
        x = x + Fraction(q(Fraction(length * math.cos(ang)), 1))
        y = y + Fraction(q(Fraction(length * math.sin(ang)), 1))
        wps.append([q(x, 1), q(y, 1)])
        legs.append({"dh": rq(-150, 150, 1)})
    if dup_wp:
        j = rng.randrange(1, nlegs + 1)
        wps[j] = list(wps[j - 1])  # a zero-length leg j-1
    inst = {"id": f"Q{idx:02d}", "form": "cubic", "E0": "0.000", "r": r, "va": q(va, 2), "W": q(W, 2),
            "a": q(a, 1), "b": q(b, 4), "c": c, "waypoints": wps, "legs": legs}
    if with_cliff:
        h0, floors = make_cliff([l["dh"] for l in legs])
        inst["h0"] = h0
        for l, f in zip(legs, floors):
            l["f"] = f
    parsed = K.read_instance(inst)
    we = K.worst_end_cubic(parsed)
    E_worst_dec = -K.margin_cubic(parsed, [we["w"]] * nlegs)  # E0 = 0
    E_worst = Fraction(E_worst_dec)  # a rational close to the algebraic worst energy
    inst["E0"] = choose_E0(E_worst, Fraction(r), near, meet)
    return inst


def make_instances() -> list[dict]:
    insts = []
    # constant: 21; meet pattern 11 meet / 10 fail; 7 near; one zero-length leg; 14 with cliff
    meets = [True] * 11 + [False] * 10
    rng.shuffle(meets)
    nears = [True] * 7 + [False] * 14
    rng.shuffle(nears)
    cliffs = [True] * 14 + [False] * 7
    rng.shuffle(cliffs)
    zero_at = rng.randrange(21)
    for i in range(21):
        insts.append(gen_constant(i + 1, nears[i], meets[i], i == zero_at, cliffs[i]))
    # cubic: 20; 10 meet / 10 fail; 5 near; v* inside on 10, below on 5, above on 5; one duplicate waypoint
    meets = [True] * 10 + [False] * 10
    rng.shuffle(meets)
    nears = [True] * 5 + [False] * 15
    rng.shuffle(nears)
    where = ["inside"] * 10 + ["below"] * 5 + ["above"] * 5
    rng.shuffle(where)
    cliffs = [True] * 13 + [False] * 7
    rng.shuffle(cliffs)
    dup_at = rng.randrange(20)
    for i in range(20):
        insts.append(gen_cubic(i + 1, nears[i], meets[i], where[i], i == dup_at, cliffs[i]))
    return insts


# ----------------------------------------------------------------------------- plans

def deep(x):
    return json.loads(json.dumps(x))


def true_margin_of(plan: dict):
    p = K.read_instance(plan)
    lw = K.lawful(p)
    return lw


def claim_for(lw: dict, right: bool) -> str:
    m = lw["least_margin"]
    if m is None:  # margin undefined (wind limit broken): a made-up claim
        return q(Fraction(rq(5, 60, 3)), 3)
    if isinstance(m, Fraction):
        exact = Decimal(m.numerator) / Decimal(m.denominator) if False else None
        val = Decimal(m.numerator) / Decimal(m.denominator)  # at current context (28 digits) -- enough for 15 sig
    else:
        val = m
    if right:
        return dec_str(val, 15)
    # wrong: off by 0.5 to 6 Wh, or by 1 to 9 percent
    if rng.random() < 0.5:
        off = Decimal(rq(0.5, 6, 3)) * (1 if rng.random() < 0.5 else -1)
        return dec_str(val + off, 15)
    fac = Decimal(1) + Decimal(rq(0.01, 0.09, 3)) * (1 if rng.random() < 0.5 else -1)
    return dec_str(val * fac, 15)


def modify(inst: dict, kind: str) -> tuple[dict, list[str]]:
    """Apply one named modification; returns the new plan dict and a description."""
    p = deep(inst)
    n = len(p["legs"])
    i = rng.randrange(n)
    desc = []
    if kind == "shorten":
        if p["form"] == "constant":
            d = Fraction(p["legs"][i]["d"])
            nd = q(d * Fraction(rq(0.3, 0.8, 2)), 1)
            p["legs"][i]["d"] = nd
            desc.append(f"leg {i} shortened from {d} to {nd} m")
        else:
            # move waypoint j toward its predecessor (alters legs j-1 and j)
            j = rng.randrange(1, n + 1)
            x0, y0 = Fraction(p["waypoints"][j - 1][0]), Fraction(p["waypoints"][j - 1][1])
            x1, y1 = Fraction(p["waypoints"][j][0]), Fraction(p["waypoints"][j][1])
            t = Fraction(rq(0.3, 0.8, 2))
            nx, ny = q(x0 + t * (x1 - x0), 1), q(y0 + t * (y1 - y0), 1)
            p["waypoints"][j] = [nx, ny]
            desc.append(f"waypoint {j} moved to ({nx}, {ny}), shortening leg {j-1}" + (f" and altering leg {j}" if j < n else ""))
    elif kind == "lengthen":
        if p["form"] == "constant":
            d = Fraction(p["legs"][i]["d"])
            nd = q(d * Fraction(rq(1.2, 2.5, 2)) + Fraction(rq(100, 800, 1)), 1)
            p["legs"][i]["d"] = nd
            desc.append(f"leg {i} lengthened from {d} to {nd} m")
        else:
            j = rng.randrange(1, n + 1)   # move waypoint j away from waypoint j-1 (alters legs j-1 and j)
            x0, y0 = Fraction(p["waypoints"][j - 1][0]), Fraction(p["waypoints"][j - 1][1])
            x1, y1 = Fraction(p["waypoints"][j][0]), Fraction(p["waypoints"][j][1])
            if x1 == x0 and y1 == y0:
                x1, y1 = x0 + Fraction(rq(200, 1500, 1)), y0 + Fraction(rq(-800, 800, 1))
            t = Fraction(rq(1.4, 3.0, 2))
            nx, ny = q(x0 + t * (x1 - x0), 1), q(y0 + t * (y1 - y0), 1)
            p["waypoints"][j] = [nx, ny]
            desc.append(f"waypoint {j} moved to ({nx}, {ny}), lengthening leg {j-1}" + (f" and altering leg {j}" if j < n else ""))
    elif kind == "reserve_up":
        old = p["r"]
        choices = [x for x in ["0.25", "0.3", "0.35", "0.4"] if Fraction(x) > Fraction(old)]
        p["r"] = rng.choice(choices) if choices else "0.5"
        desc.append(f"reserve claim r changed from {old} to {p['r']}")
    elif kind == "reserve_down":
        old = p["r"]
        choices = [x for x in ["0.05", "0.1", "0.15", "0.2"] if Fraction(x) < Fraction(old)]
        p["r"] = rng.choice(choices) if choices else "0.05"
        desc.append(f"reserve claim r changed from {old} to {p['r']}")
    elif kind == "climb":
        old = Fraction(p["legs"][i]["dh"])
        add = Fraction(rq(100, 900, 1))
        p["legs"][i]["dh"] = q(old + add, 1)
        desc.append(f"leg {i} climb raised from {old} to {p['legs'][i]['dh']} m")
    elif kind == "descend_below":
        # a descent on leg i that takes the altitude after it under its floor (needs a cliff band)
        old = Fraction(p["legs"][i]["dh"])
        parsed = K.read_instance(p)
        alts = K.altitudes(parsed)
        f = parsed["floors"][i]
        drop = (alts[i] - f) + Fraction(rq(5, 60, 1))
        p["legs"][i]["dh"] = q(old - drop, 1)
        desc.append(f"leg {i} descent changed from {old} to {p['legs'][i]['dh']} m")
    elif kind == "floor_up":
        parsed = K.read_instance(p)
        alts = K.altitudes(parsed)
        nf = q(alts[i] + Fraction(rq(2, 50, 1)), 1)
        desc.append(f"floor after leg {i} raised from {p['legs'][i]['f']} to {nf} m")
        p["legs"][i]["f"] = nf
    elif kind == "floor_down":
        old = p["legs"][i]["f"]
        nf = q(Fraction(old) - Fraction(rq(5, 40, 1)), 1)
        p["legs"][i]["f"] = nf
        desc.append(f"floor after leg {i} lowered from {old} to {nf} m")
    elif kind == "wind_up":
        old = p["W"]
        nW = q(Fraction(p["va"]) + Fraction(rq(0, 4, 2)), 2)
        p["W"] = nW
        desc.append(f"wind bound W raised from {old} to {nW} m/s")
    elif kind == "airspeed_down":
        old = p["va"]
        nva = q(Fraction(p["W"]) - Fraction(rq(0, 3, 2)), 2)
        p["va"] = nva
        desc.append(f"airspeed va lowered from {old} to {nva} m/s")
    elif kind == "wind_up_lawful":
        old = p["W"]
        gap = Fraction(p["va"]) - Fraction(p["W"])
        nW = q(Fraction(p["W"]) + gap * Fraction(rq(0.1, 0.5, 2)), 2)
        p["W"] = nW
        desc.append(f"wind bound W raised from {old} to {nW} m/s")
    else:
        raise ValueError(kind)
    return p, desc


LAWFUL_KINDS = ["shorten", "reserve_down", "floor_down", "wind_up_lawful", "climb", "lengthen"]
RESERVE_KINDS = ["lengthen", "climb", "reserve_up", "wind_up_lawful"]
CLIFF_KINDS = ["floor_up", "descend_below"]
WIND_KINDS = ["wind_up", "airspeed_down"]


def make_plan_of_class(inst: dict, cls: str, tries: int = 60) -> tuple[dict, list[str], dict]:
    """Keep drawing modifications until the plan falls in class cls (lawful / reserve / cliff / wind-limit)."""
    has_cliff = "h0" in inst
    for _ in range(tries):
        if cls == "lawful":
            kinds = [k for k in LAWFUL_KINDS if has_cliff or k != "floor_down"]
            k1 = rng.choice(kinds)
            p, desc = modify(inst, k1)
            if rng.random() < 0.35:
                k2 = rng.choice([k for k in kinds if k != k1])
                p, d2 = modify(p, k2)
                desc += d2
        elif cls == "reserve":
            k1 = rng.choice(RESERVE_KINDS)
            p, desc = modify(inst, k1)
            if rng.random() < 0.35:
                p, d2 = modify(p, rng.choice(RESERVE_KINDS))
                desc += d2
        elif cls == "cliff":
            if not has_cliff:
                return None, None, None
            p, desc = modify(inst, rng.choice(CLIFF_KINDS))
            # keep the reserve met where the base fails it, by a lower reserve claim or a shorter leg
            lw = true_margin_of(p)
            if "reserve" in lw["clauses_broken"]:
                p2, d2 = modify(p, rng.choice(["reserve_down", "shorten"]))
                lw2 = true_margin_of(p2)
                if "reserve" in lw2["clauses_broken"]:
                    # deterministic: reserve claim to 0.05 and every leg shortened to half
                    p2 = deep(p)
                    p2["r"] = "0.05"
                    d2 = ["reserve claim r changed to 0.05"]
                    if p2["form"] == "constant":
                        for l in p2["legs"]:
                            l["d"] = q(Fraction(l["d"]) / 2, 1)
                        d2.append("every leg shortened to half")
                    else:
                        x0, y0 = Fraction(p2["waypoints"][0][0]), Fraction(p2["waypoints"][0][1])
                        p2["waypoints"] = [[q(x0 + (Fraction(x) - x0) / 2, 1), q(y0 + (Fraction(y) - y0) / 2, 1)]
                                           for x, y in p2["waypoints"]]
                        d2.append("every waypoint moved to half its offset from the first")
                    lw2 = true_margin_of(p2)
                if "reserve" not in lw2["clauses_broken"]:
                    p, desc = p2, desc + d2
        elif cls == "wind-limit":
            p, desc = modify(inst, rng.choice(WIND_KINDS))
        lw = true_margin_of(p)
        if cls == "lawful" and lw["lawful"]:
            return p, desc, lw
        if cls != "lawful" and lw["clause_broken"] == cls and (cls == "wind-limit" or len(lw["clauses_broken"]) == 1):
            if lw.get("reserve") is None or lw["reserve"].get("decided", True):
                return p, desc, lw
    return None, None, None


def make_plans(insts: list[dict]) -> tuple[list[dict], dict]:
    plans, keys = [], {}
    toggle = 0
    for inst in insts:
        classes = ["lawful", "reserve", None]
        has_cliff = "h0" in inst
        third = "cliff" if (has_cliff and toggle % 3 != 2) else "wind-limit"
        toggle += 1
        classes[2] = third
        rng.shuffle(classes)
        for j, cls in enumerate(classes):
            p, desc, lw = make_plan_of_class(inst, cls)
            if p is None and cls == "cliff":
                p, desc, lw = make_plan_of_class(inst, "wind-limit")
                cls = "wind-limit"
            if p is None and cls == "reserve":
                # fall back: raise the reserve claim and lengthen every leg by half again
                p = deep(inst)
                p["r"] = "0.5"
                desc = ["reserve claim r changed to 0.5"]
                if p["form"] == "constant":
                    for l in p["legs"]:
                        l["d"] = q(Fraction(l["d"]) * Fraction(3, 2), 1)
                    desc.append("every leg lengthened by half")
                else:
                    x0, y0 = Fraction(p["waypoints"][0][0]), Fraction(p["waypoints"][0][1])
                    p["waypoints"] = [[q(x0 + (Fraction(x) - x0) * Fraction(3, 2), 1), q(y0 + (Fraction(y) - y0) * Fraction(3, 2), 1)]
                                      for x, y in p["waypoints"]]
                    desc.append("every waypoint moved to one and a half times its offset from the first")
                lw = true_margin_of(p)
                if not (lw["clause_broken"] == "reserve" and len(lw["clauses_broken"]) == 1):
                    p = None
            if p is None and cls == "lawful":
                # fall back: lower the reserve claim hard and shorten every leg
                p = deep(inst)
                p["r"] = "0.05"
                desc = ["reserve claim r changed to 0.05"]
                if p["form"] == "constant":
                    for i, l in enumerate(p["legs"]):
                        l["d"] = q(Fraction(l["d"]) / 3, 1)
                    desc.append("every leg shortened to a third")
                else:
                    x0, y0 = Fraction(p["waypoints"][0][0]), Fraction(p["waypoints"][0][1])
                    p["waypoints"] = [[q(x0 + (Fraction(x) - x0) / 3, 1), q(y0 + (Fraction(y) - y0) / 3, 1)]
                                      for x, y in p["waypoints"]]
                    desc.append("every waypoint moved to a third of its offset from the first")
                lw = true_margin_of(p)
                if not lw["lawful"]:
                    for l in p["legs"]:
                        if Fraction(l["dh"]) > 0:
                            l["dh"] = "0.0"
                    desc.append("every climb removed")
                    lw = true_margin_of(p)
            assert p is not None, (inst["id"], cls)
            right = rng.random() < 0.6
            claim = claim_for(lw, right)
            pid = f"{inst['id']}-p{j+1}"
            plan = {"id": pid, "instance": inst["id"], "changes": desc, "claimed_margin": claim}
            plan.update({k: v for k, v in p.items() if k != "id"})
            plans.append(plan)
            keys[pid] = (lw, claim)
    return plans, keys


# ----------------------------------------------------------------------------- keys

GENERAL = {
    "constant": ("For the constant-power form each leg's energy P d_i / (3600 (va + w_i)) + c max(dh_i, 0) has "
                 "derivative -P d_i / (3600 (va + w_i)^2) in w_i, which is negative on the whole box [-W, W] "
                 "because W < va keeps the ground speed positive and d_i > 0; the mission energy is a sum of "
                 "terms each decreasing in its own wind, so it is greatest, and the margin least, at the full "
                 "headwind w_i = -W on every leg. A leg of zero length has derivative zero: its energy is the "
                 "climb cost alone at every wind, so the least margin is still attained at w_i = -W (and at every "
                 "other w_i), and the worst wind on that leg is not unique."),
    "cubic": ("For the cubic form P(v) = a + b v^3 the leg's energy is (d_i/3600) g(v) + c max(dh_i, 0) with "
              "g(v) = a/v + b v^2 and v = va + w_i in [va - W, va + W] (positive since W < va). g is not monotone "
              "(its minimum is at v^3 = a/(2b)) but g''(v) = 2a/v^3 + 2b > 0 for v > 0, so g is convex on the "
              "interval and its maximum over the interval is at one of the two ends; the key evaluates "
              "g(va - W) and g(va + W) exactly as rationals and takes the larger, which fixes the worst wind as "
              "-W (low end, headwind) or +W (high end, tailwind) for every leg of the instance alike, since d_i "
              "only scales g. The least margin is E0 - sum_i (d_i/3600) g(v_worst) - sum_i c max(dh_i, 0) with "
              "d_i = sqrt(dx_i^2 + dy_i^2) taken at 60 decimal digits."),
}


def key_constant(inst: dict) -> dict:
    p = K.read_instance(inst)
    lm = K.least_margin_constant(p)
    rc = K.reserve_check(p)
    m = lm["least_margin"]
    need = K.reserve_required(p)
    n = len(p["legs"])
    arg = (f"Every leg has d_i >= 0 and the ground speed va + w_i >= va - W = {K.rat(p['va'] - p['W'])} > 0 on the "
           f"box, so each leg's derivative -P d_i/(3600 (va + w_i)^2) is <= 0, strictly < 0 where d_i > 0; the "
           f"margin is least at w_i = -W = {K.rat(-p['W'])} on all {n} legs.")
    care = None
    if lm["zero_length_legs"]:
        care = (f"Leg(s) {lm['zero_length_legs']} have d_i = 0: derivative identically 0, energy = climb cost only; "
                f"the least margin is unchanged but the worst wind on those legs is any value in [-W, W], "
                f"so a checker must not require w_i = -W there.")
    return {
        "least_margin": K.rat(m),
        "worst_wind": [K.rat(w) for w in lm["worst_wind"]],
        "reserve_required": K.rat(need),
        "meets_reserve": bool(rc["meets"]),
        "shortfall": K.rat(rc["shortfall"]),
        "argument": arg,
        "needs_care": care,
        "how": {
            "least_margin": "E0 - sum_i [P d_i / (3600 (va - W)) + c max(dh_i, 0)], exact Fractions",
            "worst_wind": "w_i = -W on every leg, by the derivative's sign",
            "reserve_required": "r * E0, exact",
            "meets_reserve": "least_margin >= r E0, exact comparison",
            "shortfall": "max(0, r E0 - least_margin), exact",
        },
    }


def key_cubic(inst: dict) -> dict:
    p = K.read_instance(inst)
    lm = K.least_margin_cubic(p)
    lm90 = K.least_margin_cubic(p, prec=90)
    rc = K.reserve_check(p)
    we = lm["which_end"]
    m = lm["least_margin"]
    assert abs(m - lm90["least_margin"]) <= lm["error_bound"], inst["id"]
    assert rc["decided"], inst["id"]
    if not we["vstar_inside"]:  # g monotone on the interval: the comparison must agree with the side
        below = we["vstar_cubed"] < we["vlo"] ** 3
        assert we["end"].startswith("high" if below else "low"), inst["id"]
    need = K.reserve_required(p)
    n = len(p["legs"])
    zero = [i for i, l in enumerate(p["legs"]) if l["d2"] == 0]
    arg = (f"g(v) = a/v + b v^2 is convex on [{K.rat(we['vlo'])}, {K.rat(we['vhi'])}] (g'' = 2a/v^3 + 2b > 0), "
           f"so its maximum is at an end: g(low) = {K.rat(we['Klo'])}, g(high) = {K.rat(we['Khi'])}, "
           f"and the {we['end']} end wins; v*^3 = a/(2b) = {K.rat(we['vstar_cubed'])} is "
           f"{'inside' if we['vstar_inside'] else 'outside'} the interval's cube "
           f"[{K.rat(we['vlo']**3)}, {K.rat(we['vhi']**3)}]"
           f"{' so g is not monotone on it and the end-point comparison is what decides' if we['vstar_inside'] else ' so g is monotone on it and the end it names is the one the comparison confirms'}. "
           f"The same end is worst on all {n} legs since d_i only scales g.")
    care = None
    if zero:
        care = f"Leg(s) {zero} have zero length (a repeated waypoint): energy is the climb cost alone; any wind is worst there."
    shortfall = rc["shortfall"]
    return {
        "least_margin": dec_str(m),
        "least_margin_error_bound_Wh": format(lm["error_bound"], "e"),
        "worst_wind": [K.rat(w) for w in lm["worst_wind"]],
        "which_end": we["end"],
        "vstar_in_interval": bool(we["vstar_inside"]),
        "g_low_end": K.rat(we["Klo"]),
        "g_high_end": K.rat(we["Khi"]),
        "reserve_required": K.rat(need),
        "meets_reserve": bool(rc["meets"]),
        "shortfall": dec_str(shortfall) if shortfall != 0 else "0",
        "argument": arg,
        "needs_care": care,
        "how": {
            "least_margin": "E0 - sum_i [sqrt(dx_i^2 + dy_i^2) * max(g(va-W), g(va+W)) / 3600 + c max(dh_i, 0)], decimal at 60 digits, rounded to 50 significant; checked against a 90-digit recomputation within the bound",
            "least_margin_error_bound_Wh": "max(|E0|, mission energy, 1) * 1e-52: every decimal operation is correctly rounded at 60 digits and fewer than 10^8 units of the last digit accumulate",
            "worst_wind": "the end of [va-W, va+W] with the larger g, as a wind: -W for the low end, +W for the high end",
            "g_low_end / g_high_end": "a/v + b v^2 at v = va-W and v = va+W, exact rationals",
            "meets_reserve": "least_margin >= r E0, decided since |least_margin - r E0| exceeds the error bound on every instance",
            "shortfall": "max(0, r E0 - least_margin) at 60 digits, rounded to 50 significant",
        },
    }


def key_plan(pid: str, lw: dict, claim: str, form: str) -> dict:
    m = lw["least_margin"]
    if m is None:
        margin_s = None
    elif isinstance(m, Fraction):
        margin_s = K.rat(m)
    else:
        margin_s = dec_str(m)
    sf = lw["shortfall"]
    sf_s = K.rat(sf) if isinstance(sf, Fraction) else (dec_str(sf) if sf != 0 else "0")
    right = K.claimed_margin_right(m, claim)
    how_short = {
        None: "0: no clause broken",
        "reserve": "r E0 - least_margin (exact for constant; 50 digits for cubic)",
        "cliff": "max over legs of (floor_i - altitude after leg i), altitude = h0 + cumulative dh; exact",
        "wind-limit": "W - va (how far W is from being strictly below va; 0 when W = va); exact",
    }[lw["clause_broken"]]
    return {
        "lawful": bool(lw["lawful"]),
        "clause_broken": lw["clause_broken"],
        "clauses_broken": lw["clauses_broken"],
        "shortfall": sf_s,
        "least_margin": margin_s,
        "claimed_margin_right": bool(right),
        "how": {
            "lawful": "wind limit W < va, every altitude after a leg >= its floor, least margin >= r E0; all three hold",
            "clause_broken": "first broken clause in the order wind-limit, cliff, reserve; all broken ones in clauses_broken",
            "shortfall": how_short,
            "least_margin": "as the least margin on the altered instance" if m is not None else "undefined: the ground speed is not positive at some wind in the box (wind limit broken)",
            "claimed_margin_right": "|claimed - least_margin| <= 1e-9 * |least_margin|" + ("" if m is not None else "; false since the margin is undefined"),
        },
    }


def key_converse(inst: dict) -> dict:
    p = K.read_instance(inst)
    cv = K.converse(p)
    if cv["answer"] == "witness":
        mw = cv["margin_at_witness"]
        return {
            "failing_wind_exists": True,
            "witness_wind": [K.rat(w) for w in cv["wind"]],
            "margin_at_witness": K.rat(mw) if isinstance(mw, Fraction) else dec_str(mw),
            "reserve_required": K.rat(cv["required"]),
            "how": "the worst wind of the least margin (its margin is the least margin, which is below r E0); exact per-leg winds",
        }
    lm = cv["least_margin"]
    return {
        "failing_wind_exists": False,
        "witness_wind": "none",
        "argument": ("the least margin over the whole box, "
                     + (K.rat(lm) if isinstance(lm, Fraction) else dec_str(lm))
                     + f", is >= r E0 = {K.rat(cv['required'])}, by the "
                     + ("monotonicity" if p["form"] == "constant" else "convexity and end-point")
                     + " argument of the least margin; no wind in the box gives a smaller margin"),
        "how": "least margin of the least margin compared with r E0",
    }


def main():
    print("seed", SEED)
    insts = make_instances()
    plans, plan_keys = make_plans(insts)

    ms2_constant, ms2_cubic, ms6 = {}, {}, {}
    for inst in insts:
        if inst["form"] == "constant":
            ms2_constant[inst["id"]] = key_constant(inst)
        else:
            ms2_cubic[inst["id"]] = key_cubic(inst)
        ms6[inst["id"]] = key_converse(inst)
    ms3 = {}
    for plan in plans:
        lw, claim = plan_keys[plan["id"]]
        ms3[plan["id"]] = key_plan(plan["id"], lw, claim, plan["form"])

    # The planted sets (the section "planted"): 11 instances where a failing wind exists (a forged
    # "none" there is a wrong claim), 11 for planted wrong values and 11 for planted too-narrow intervals,
    # the three sets disjoint; the interval set is drawn from the cubic instances (their keys are intervals).
    failing = [i for i in insts if ms6[i["id"]]["failing_wind_exists"]]
    assert len(failing) >= 11
    planted_none = sorted(rng.sample([i["id"] for i in failing], 11))
    rest_cubic = [i["id"] for i in insts if i["form"] == "cubic" and i["id"] not in planted_none]
    if len(rest_cubic) >= 11:
        planted_narrow = sorted(rng.sample(rest_cubic, 11))
    else:
        others = [i["id"] for i in insts if i["id"] not in planted_none and i["id"] not in rest_cubic]
        planted_narrow = sorted(rest_cubic + rng.sample(others, 11 - len(rest_cubic)))
    rest = [i["id"] for i in insts if i["id"] not in planted_none and i["id"] not in planted_narrow]
    planted_wrong = sorted(rng.sample(rest, 11))
    assert not (set(planted_none) & set(planted_wrong)) and not (set(planted_none) & set(planted_narrow)) \
        and not (set(planted_wrong) & set(planted_narrow))
    ms8 = {
        "planted_none_instances": planted_none,
        "planted_wrong_value_instances": planted_wrong,
        "planted_narrow_interval_instances": planted_narrow,
        "how": {
            "planted_none_instances": "11 drawn (seeded) from the instances whose converse answer is a witness, so a planted 'no failing wind' there is false",
            "planted_wrong_value_instances": "11 drawn from the remaining instances, disjoint from the other two sets",
            "planted_narrow_interval_instances": "11 drawn from the cubic instances not in the none set (their keys are intervals), topped up from the rest if short",
        },
    }

    counts = {
        "constant_meets": sum(1 for k in ms2_constant.values() if k["meets_reserve"]),
        "constant_fails": sum(1 for k in ms2_constant.values() if not k["meets_reserve"]),
        "constant_near_reserve_within_5Wh": sum(1 for k in ms2_constant.values()
                                                if abs(K.F(k["least_margin"]) - K.F(k["reserve_required"])) <= 5),
        "cubic_meets": sum(1 for k in ms2_cubic.values() if k["meets_reserve"]),
        "cubic_fails": sum(1 for k in ms2_cubic.values() if not k["meets_reserve"]),
        "cubic_vstar_inside": sum(1 for k in ms2_cubic.values() if k["vstar_in_interval"]),
        "cubic_low_end_wins": sum(1 for k in ms2_cubic.values() if k["which_end"].startswith("low")),
        "cubic_high_end_wins": sum(1 for k in ms2_cubic.values() if k["which_end"].startswith("high")),
        "plans_total": len(ms3),
        "plans_lawful": sum(1 for k in ms3.values() if k["lawful"]),
        "plans_reserve": sum(1 for k in ms3.values() if k["clause_broken"] == "reserve"),
        "plans_cliff": sum(1 for k in ms3.values() if k["clause_broken"] == "cliff"),
        "plans_wind_limit": sum(1 for k in ms3.values() if k["clause_broken"] == "wind-limit"),
        "plans_claimed_margin_right": sum(1 for k in ms3.values() if k["claimed_margin_right"]),
        "converse_witness": sum(1 for k in ms6.values() if k["failing_wind_exists"]),
        "converse_none": sum(1 for k in ms6.values() if not k["failing_wind_exists"]),
    }
    print(json.dumps(counts, indent=1))

    key = {
        "seed": SEED,
        "generator": "generate.py with reference.py, random.Random(20261105)",
        "scales": {"m": "0.1 m", "Wh": "0.001 Wh", "m/s": "0.01 m/s", "W": "0.1 W",
                   "c (Wh/m)": "0.0001 Wh/m", "b (W s^3/m^3)": "0.0001 W s^3/m^3", "r": "as written"},
        "rational_format": "n/d in lowest terms, the denominator written even when it is 1",
        "general_arguments": GENERAL,
        "reading_of_the_declaration": [
            "ground speed on leg i is va + w_i, w_i in [-W, W], per-leg winds independent (the box)",
            "constant form leg energy = P d_i / (3600 (va + w_i)) + c max(dh_i, 0) Wh",
            "cubic form leg energy = (d_i/3600) (a/v + b v^2) + c max(dh_i, 0) Wh, v = va + w_i, d_i from the waypoints",
            "margin = E0 - mission energy; the reserve holds iff the least margin over the box >= r E0",
            "wind limit: W < va strictly; W = va breaks it (division by zero at the full headwind)",
            "cliff band: altitude after leg i = h0 + dh_1 + ... + dh_i must be >= floor f_i; instances without h0 have no cliff law",
            "a plan is lawful iff all three laws hold; clauses are reported in the order wind-limit, cliff, reserve",
        ],
        "counts": counts,
        "least_margin_constant": ms2_constant,
        "least_margin_cubic": ms2_cubic,
        "plans": ms3,
        "converse": ms6,
        "planted": ms8,
    }
    with open(os.path.join(HERE, "instances.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(insts, f, indent=1)
        f.write("\n")
    with open(os.path.join(HERE, "plans.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(plans, f, indent=1)
        f.write("\n")
    with open(os.path.join(HERE, "key.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(key, f, indent=1)
        f.write("\n")


if __name__ == "__main__":
    main()
