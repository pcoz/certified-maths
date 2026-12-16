"""The closed-form key of the energy margin in energy_margin.py, derived separately.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Imports nothing from certified_maths: a second implementation from the formulas alone, in watt-hours.

The derivation.  Constant power: a leg's energy is P d / (3600 (va + w)) + c max(dh, 0) Wh; its derivative in
w is -P d / (3600 (va + w)^2) < 0 wherever va + w > 0, so the energy falls as the tailwind rises and the
worst wind on every leg is the full headwind w = -W.  The least margin is
    E0 - sum_i [ P d_i / (3600 (va - W)) + c max(dh_i, 0) ],
a rational number for rational inputs.  Power model P(v) = a + b v^3 at ground speed v: the leg's energy is
(d / 3600)(a / v + b v^2) + c max(dh, 0) Wh, whose second derivative in v is (d / 3600)(2 a / v^3 + 2 b) > 0
for v > 0: convex, so its greatest over [va - W, va + W] is at one end, and the key evaluates both ends.
With d = sqrt(dx^2 + dy^2) the margin is algebraic; it is computed here in decimal at 50 significant
digits (the declared precision of the reference).
"""
from __future__ import annotations

from decimal import Decimal, getcontext
from fractions import Fraction

PRECISION = 50


def _f(s):
    return Fraction(s)


def _dec(s):
    q = _f(s)
    return Decimal(q.numerator) / Decimal(q.denominator)


def least_margin_constant(inst):
    E0, va, W, P, c = (_f(inst[k]) for k in ("E0", "va", "W", "P", "c"))
    if W >= va:
        return None
    total = Fraction(0)
    for leg in inst["legs"]:
        total += P * _f(leg["d"]) / (3600 * (va - W)) + c * max(_f(leg["dh"]), Fraction(0))
    return E0 - total


def least_margin_cubic(inst):
    getcontext().prec = PRECISION
    E0, va, W, a, b, c = (_dec(inst[k]) for k in ("E0", "va", "W", "a", "b", "c"))
    if W >= va:
        return None
    pts = [(_dec(x), _dec(y)) for x, y in inst["waypoints"]]
    total = Decimal(0)
    for i, leg in enumerate(inst["legs"], 1):
        d = ((pts[i][0] - pts[i - 1][0]) ** 2 + (pts[i][1] - pts[i - 1][1]) ** 2).sqrt()
        worst = max(d * (a / v + b * v * v) / 3600 for v in (va - W, va + W))
        total += worst + c * max(_dec(leg["dh"]), Decimal(0))
    return E0 - total


def outcome_key(inst):
    """(lawful, {law: shortfall as a Fraction}) for a constant-power outcome: the reserve over every wind
    (shortfall in Wh), the wind limit, and the cliff band (shortfall in m)."""
    broken = {}
    if _f(inst["W"]) >= _f(inst["va"]):
        broken["wind_limit"] = _f(inst["W"]) - _f(inst["va"])
    else:
        least = least_margin_constant(inst)
        need = _f(inst["r"]) * _f(inst["E0"])
        if least < need:
            broken["reserve"] = need - least
    if "floors" in inst:
        alt = _f(inst["h0"])
        for i, (leg, fl) in enumerate(zip(inst["legs"], inst["floors"]), 1):
            alt += _f(leg["dh"])
            if alt < _f(fl):
                broken[f"band{i}"] = _f(fl) - alt
    return (not broken), broken
