"""A second implementation of the energy margin, used to make key.json.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Written from the text of the declaration alone.  It shares no code with the package and imports none of it.
Exact arithmetic throughout: fractions.Fraction for every rational quantity; decimal at
60 digits only where a square root is needed (the cubic form's leg lengths from waypoints).

The declaration, as read
------------------------
Quantities: E0 (Wh) battery capacity; r reserve share; per leg i: d_i (m) length, dh_i (m) climb;
va (m/s) airspeed; P (W) power at va (constant form) or P(v) = a + b v^3 (cubic form, v the
ground speed, a in W, b in W s^3/m^3); c (Wh/m) climb cost; W (m/s) wind bound, with W < va.
Cliff band: h0 (m) the altitude at the start; f_i (m) the floor the altitude
after leg i must be at or above (altitude after leg i = h0 + dh_1 + ... + dh_i).

Laws: ground speed on leg i is va + w_i with w_i in [-W, W];
  constant form: leg energy = P d_i / (3600 (va + w_i)) + c max(dh_i, 0)       [Wh]
  cubic form:    leg energy = (d_i/3600) (a/v + b v^2) + c max(dh_i, 0), v = va + w_i
mission energy = sum over legs; margin = E0 - mission energy;
the reserve holds iff margin >= r E0 for every wind in the box;
the wind limit holds iff W < va; the cliff band holds iff every altitude after a leg is >= its floor.

Worst case
----------
Constant form: d(leg energy)/dw_i = -P d_i / (3600 (va + w_i)^2) < 0 for d_i > 0 wherever va + w_i > 0,
so each leg's energy is strictly decreasing in its wind and the mission energy is greatest at the
full headwind w_i = -W on every leg. A leg with d_i = 0 has derivative 0: its energy is the same for
every wind, so the worst case is still attained at w_i = -W (and at every other wind too).
Cubic form: g(v) = a/v + b v^2 has g''(v) = 2a/v^3 + 2b > 0 for v > 0, so g is convex on
[va - W, va + W] and its maximum over the interval is at one of the two ends; the key evaluates
both ends and takes the larger. Which end wins depends only on (a, b, va, W), so it is the same on
every leg of an instance; d_i >= 0 only scales it.
"""
from __future__ import annotations

from decimal import Decimal, Context, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from typing import Any

PREC = 60          # working precision for the cubic form
OUT_DIGITS = 50    # significant digits reported in the key


# ----------------------------------------------------------------------------- parsing

def F(x: Any) -> Fraction:
    """Exact rational from a decimal string / int / Fraction."""
    if isinstance(x, Fraction):
        return x
    if isinstance(x, int):
        return Fraction(x)
    if isinstance(x, str) and "/" in x:
        n, d = x.split("/")
        return Fraction(int(n), int(d))
    return Fraction(str(x))


def rat(x: Fraction) -> str:
    """'n/d' in lowest terms (Fraction keeps lowest terms; the denominator is written even when 1)."""
    x = Fraction(x)
    return f"{x.numerator}/{x.denominator}"


def read_instance(inst: dict) -> dict:
    """Parse one instance (or plan) into Fractions. Returns a new dict."""
    form = inst["form"]
    out = {
        "id": inst.get("id"),
        "form": form,
        "E0": F(inst["E0"]),
        "r": F(inst["r"]),
        "va": F(inst["va"]),
        "W": F(inst["W"]),
        "c": F(inst["c"]),
    }
    if form == "constant":
        out["P"] = F(inst["P"])
        out["legs"] = [{"d": F(l["d"]), "dh": F(l["dh"])} for l in inst["legs"]]
    elif form == "cubic":
        out["a"] = F(inst["a"])
        out["b"] = F(inst["b"])
        wps = [(F(x), F(y)) for x, y in inst["waypoints"]]
        assert len(wps) == len(inst["legs"]) + 1, "legs are between consecutive waypoints"
        out["waypoints"] = wps
        legs = []
        for i, l in enumerate(inst["legs"]):
            dx = wps[i + 1][0] - wps[i][0]
            dy = wps[i + 1][1] - wps[i][1]
            legs.append({"d2": dx * dx + dy * dy, "dh": F(l["dh"])})
        out["legs"] = legs
    else:
        raise ValueError(form)
    if "h0" in inst and inst["h0"] is not None:
        out["h0"] = F(inst["h0"])
        out["floors"] = [None if l.get("f") is None else F(l["f"]) for l in inst["legs"]]
    else:
        out["h0"] = None
        out["floors"] = [None] * len(inst["legs"])
    return out


# ----------------------------------------------------------------------------- laws, constant form

def climb_cost(c: Fraction, dh: Fraction) -> Fraction:
    return c * max(dh, Fraction(0))


def leg_energy_constant(P: Fraction, d: Fraction, c: Fraction, dh: Fraction, va: Fraction, w: Fraction) -> Fraction:
    v = va + w
    if v <= 0:
        raise ValueError("ground speed not positive")
    return P * d / (3600 * v) + climb_cost(c, dh)


def margin_constant(inst: dict, winds: list[Fraction]) -> Fraction:
    """E0 minus the mission energy at the given per-leg winds (exact)."""
    assert len(winds) == len(inst["legs"])
    total = Fraction(0)
    for l, w in zip(inst["legs"], winds):
        total += leg_energy_constant(inst["P"], l["d"], inst["c"], l["dh"], inst["va"], w)
    return inst["E0"] - total


def leg_energy_derivative_constant(P: Fraction, d: Fraction, va: Fraction, w: Fraction) -> Fraction:
    """d/dw of the constant-form leg energy: -P d / (3600 (va + w)^2)."""
    v = va + w
    return -P * d / (3600 * v * v)


def least_margin_constant(inst: dict) -> dict:
    """Least margin over the wind box [-W, W]^n, with the worst wind and the per-leg argument."""
    W = inst["W"]
    n = len(inst["legs"])
    worst = [-W] * n
    m = margin_constant(inst, worst)
    care = []
    for i, l in enumerate(inst["legs"]):
        if l["d"] == 0:
            care.append(i)
    return {"least_margin": m, "worst_wind": worst, "zero_length_legs": care}


# ----------------------------------------------------------------------------- laws, cubic form

def dec_sqrt(x: Fraction, prec: int = PREC) -> Decimal:
    """sqrt of a non-negative rational at the given precision (correctly rounded by decimal)."""
    ctx = Context(prec=prec, rounding=ROUND_HALF_EVEN)
    num = Decimal(x.numerator)
    den = Decimal(x.denominator)
    with localcontext(ctx):
        return (num / den).sqrt()


def dec(x: Fraction, prec: int = PREC) -> Decimal:
    ctx = Context(prec=prec, rounding=ROUND_HALF_EVEN)
    with localcontext(ctx):
        return Decimal(x.numerator) / Decimal(x.denominator)


def K_cubic(a: Fraction, b: Fraction, v: Fraction) -> Fraction:
    """Energy per metre times 3600 at ground speed v: a/v + b v^2 (exact rational)."""
    if v <= 0:
        raise ValueError("ground speed not positive")
    return a / v + b * v * v


def leg_lengths(inst: dict, prec: int = PREC) -> list[Decimal]:
    return [dec_sqrt(l["d2"], prec) for l in inst["legs"]]


def margin_cubic(inst: dict, winds: list[Fraction], prec: int = PREC) -> Decimal:
    """E0 minus the mission energy at the given winds, at `prec` digits."""
    assert len(winds) == len(inst["legs"])
    ctx = Context(prec=prec, rounding=ROUND_HALF_EVEN)
    with localcontext(ctx):
        total = Decimal(0)
        for l, w in zip(inst["legs"], winds):
            K = K_cubic(inst["a"], inst["b"], inst["va"] + w)
            d = dec_sqrt(l["d2"], prec)
            total += d * dec(K, prec) / Decimal(3600) + dec(climb_cost(inst["c"], l["dh"]), prec)
        return dec(inst["E0"], prec) - total


def worst_end_cubic(inst: dict) -> dict:
    """Which end of [va-W, va+W] maximises a/v + b v^2 (convex, so the max is at an end)."""
    va, W, a, b = inst["va"], inst["W"], inst["a"], inst["b"]
    vlo, vhi = va - W, va + W
    Klo, Khi = K_cubic(a, b, vlo), K_cubic(a, b, vhi)
    if Klo > Khi:
        end, w = "low (headwind)", -W
    elif Khi > Klo:
        end, w = "high (tailwind)", W
    else:
        end, w = "tie (both ends equal)", -W
    # v* = (a/(2b))^(1/3): v* in [vlo, vhi] iff vlo^3 <= a/(2b) <= vhi^3
    vstar3 = a / (2 * b)
    inside = (vlo ** 3 <= vstar3 <= vhi ** 3)
    return {"vlo": vlo, "vhi": vhi, "Klo": Klo, "Khi": Khi, "end": end, "w": w,
            "vstar_cubed": vstar3, "vstar_inside": inside}


def least_margin_cubic(inst: dict, prec: int = PREC) -> dict:
    we = worst_end_cubic(inst)
    n = len(inst["legs"])
    worst = [we["w"]] * n
    m = margin_cubic(inst, worst, prec)
    # a conservative error bound on m: every decimal operation is correctly rounded at `prec`
    # digits; at most ~5 operations per leg plus the final subtraction, each contributing at
    # most one unit in the `prec`-th digit of a quantity no larger than max(E0, mission energy).
    E_mission = dec(inst["E0"], prec) - m
    scale = max(abs(dec(inst["E0"], prec)), abs(E_mission), Decimal(1))
    bound = scale * Decimal(10) ** (-(prec - 8))  # 1e-52 relative at prec 60; very loose
    return {"least_margin": m, "worst_wind": worst, "which_end": we, "error_bound": bound}


def round_sig(x: Decimal, digits: int = OUT_DIGITS) -> Decimal:
    ctx = Context(prec=digits, rounding=ROUND_HALF_EVEN)
    return ctx.plus(x)


# ----------------------------------------------------------------------------- the question, both forms

def least_margin(inst: dict) -> dict:
    if inst["form"] == "constant":
        return least_margin_constant(inst)
    return least_margin_cubic(inst)


def reserve_required(inst: dict) -> Fraction:
    return inst["r"] * inst["E0"]


def wind_limit_ok(inst: dict) -> bool:
    return inst["W"] < inst["va"]


def altitudes(inst: dict) -> list[Fraction] | None:
    if inst["h0"] is None:
        return None
    alts, h = [], inst["h0"]
    for l in inst["legs"]:
        h = h + l["dh"]
        alts.append(h)
    return alts


def cliff_check(inst: dict) -> dict:
    """Largest amount by which an altitude after a leg falls below its floor (0 if none)."""
    alts = altitudes(inst)
    if alts is None:
        return {"ok": True, "shortfall": Fraction(0), "legs_below": []}
    short = Fraction(0)
    below = []
    for i, (h, f) in enumerate(zip(alts, inst["floors"])):
        if f is not None and h < f:
            below.append(i)
            short = max(short, f - h)
    return {"ok": not below, "shortfall": short, "legs_below": below}


def reserve_check(inst: dict) -> dict:
    """Does the least margin meet r E0? Exact for the constant form; decimal with a bound for the cubic."""
    lm = least_margin(inst)
    need = reserve_required(inst)
    if inst["form"] == "constant":
        m = lm["least_margin"]
        meets = m >= need
        short = max(Fraction(0), need - m)
        return {"meets": meets, "shortfall": short, "least_margin": m, "detail": lm, "decided": True}
    m = lm["least_margin"]
    bound = lm["error_bound"]
    gap = m - dec(need)  # positive when met
    decided = abs(gap) > bound
    meets = gap >= 0
    short = max(Decimal(0), -gap)
    return {"meets": meets, "shortfall": short, "least_margin": m, "detail": lm, "decided": decided,
            "error_bound": bound}


def lawful(inst: dict) -> dict:
    """The outcome check: is the plan lawful under every law? Which clause breaks, by how much?

    Clauses are judged in the order wind-limit, cliff, reserve; the first broken one is
    `clause_broken`, and every broken one is listed in `clauses_broken`. The reserve cannot be
    judged when the wind limit is broken (the ground speed is not positive on some wind), so
    then only the wind-limit clause is judged and the margin is undefined."""
    out = {"lawful": True, "clause_broken": None, "clauses_broken": [], "shortfall": Fraction(0),
           "least_margin": None, "margin_defined": True}
    if not wind_limit_ok(inst):
        out["lawful"] = False
        out["clauses_broken"].append("wind-limit")
        out["clause_broken"] = "wind-limit"
        out["shortfall"] = inst["W"] - inst["va"]  # how far W is from being below va
        out["margin_defined"] = False
        cc = cliff_check(inst)
        if not cc["ok"]:
            out["clauses_broken"].append("cliff")
        out["cliff"] = cc
        return out
    cc = cliff_check(inst)
    rc = reserve_check(inst)
    out["least_margin"] = rc["least_margin"]
    out["cliff"] = cc
    out["reserve"] = rc
    if not cc["ok"]:
        out["lawful"] = False
        out["clauses_broken"].append("cliff")
    if not rc["meets"]:
        out["lawful"] = False
        out["clauses_broken"].append("reserve")
    if out["clauses_broken"]:
        out["clause_broken"] = out["clauses_broken"][0]
        out["shortfall"] = cc["shortfall"] if out["clause_broken"] == "cliff" else rc["shortfall"]
    return out


def converse(inst: dict) -> dict:
    """Is there a wind in the box under which the margin fails the reserve? Witness or none."""
    rc = reserve_check(inst)
    if not rc["meets"]:
        return {"answer": "witness", "wind": rc["detail"]["worst_wind"], "margin_at_witness": rc["least_margin"],
                "required": reserve_required(inst)}
    return {"answer": "none", "least_margin": rc["least_margin"], "required": reserve_required(inst)}


def claimed_margin_right(true_margin, claimed: str, rel: Fraction = Fraction(1, 10 ** 9)) -> bool:
    """|claimed - true| <= 1e-9 * max(|true|, tiny). Exact for Fractions; decimal for the cubic form."""
    if true_margin is None:
        return False
    if isinstance(true_margin, Fraction):
        cl = F(claimed)
        return abs(cl - true_margin) <= rel * max(abs(true_margin), Fraction(1, 10 ** 6))
    cl = Decimal(claimed)
    with localcontext(Context(prec=PREC)):
        return abs(cl - true_margin) <= Decimal("1e-9") * max(abs(true_margin), Decimal("1e-6"))
