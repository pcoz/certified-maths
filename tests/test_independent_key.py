"""The package against a key made by a second implementation that shares no code with it (the folder independent/).

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

The instances are flights under a bounded wind, the plans are altered instances with a claimed margin, and key.json
holds the answers that independent/reference.py gives.  Decimal strings of those files become exact fractions here.
"""
import json
import pathlib
import subprocess
import sys
from decimal import Decimal
from fractions import Fraction

import energy_margin as EM
from certified_maths import certify as C, servant_boxes, servant_numerics, servant_rational, servants as S
from planted import Planted

HERE = pathlib.Path(__file__).resolve().parent / "independent"
TOLERANCE = {"relative": "1/1000000000"}     # the claimed margins are rounded decimals, right to one part in 10^9
CLAUSES = {"reserve": "reserve", "wind_limit": "wind-limit"}      # any other law is a floor, the key's "cliff"


def _read(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


INSTANCES, PLANS, KEY = _read("instances.json"), _read("plans.json"), _read("key.json")
LEAST = {**KEY["least_margin_constant"], **KEY["least_margin_cubic"]}


def _q(s):
    s = str(s).strip()
    return Fraction(s) if "/" in s else Fraction(Decimal(s))


def _s(s):
    return C.q2s(_q(s))


def _ends(b):
    """A bound as two ends: an exact value gives the same end twice."""
    return (C.parse_q(b[0]), C.parse_q(b[1])) if isinstance(b, list) else (C.parse_q(b),) * 2


def _cubic(inst):
    return inst.get("form", "constant") == "cubic"


def _need(inst):
    return _q(inst["r"]) * _q(inst["E0"])


def _declaration(inst):
    """The instance as energy_margin.py declares it."""
    out = {k: _s(inst[k]) for k in ("E0", "r", "va", "W", "c")}
    if _cubic(inst):
        out["a"], out["b"] = _s(inst["a"]), _s(inst["b"])
        out["waypoints"] = [(_s(x), _s(y)) for x, y in inst["waypoints"]]
        out["legs"] = [{"dh": _s(leg["dh"])} for leg in inst["legs"]]
    else:
        out["P"] = _s(inst["P"])
        out["legs"] = [{"d": _s(leg["d"]), "dh": _s(leg["dh"])} for leg in inst["legs"]]
    if "h0" in inst and any("f" in leg for leg in inst["legs"]):
        out["h0"] = _s(inst["h0"])
        out["floors"] = [_s(leg.get("f", "-1000000")) for leg in inst["legs"]]
    return EM.declaration(out)


def _value(inst):
    decl, held, world = _declaration(inst)
    return {"form": "value", "unknowns": [{"name": "margin", "over": "min"}], "held": held, "laws": decl,
            "world": world, "line": "value " + inst["id"]}


def _bound(inst):
    return {**_value(inst), "form": "bound", "line": "bound " + inst["id"],
            "would_settle": {"width": "1/100", "max_leaves": 8, "threshold": C.q2s(_need(inst))}}


def _none(inst):
    """Is there a wind at which the reserve fails?"""
    decl, held, world = _declaration(inst)
    laws = {**decl, "laws": decl["laws"] + [{"name": "fails", "rel": ["<", "margin", ["*", "r", "E0"]]}]}
    return {"form": "none", "unknowns": [{"name": v} for v in world], "held": held, "laws": laws, "world": world,
            "constraints": ["fails"], "line": "none " + inst["id"], "budget": {"steps": 20000}}


def test_the_generator_writes_the_same_files_again(tmp_path):
    for name in ("generate.py", "reference.py"):
        (tmp_path / name).write_bytes((HERE / name).read_bytes())
    run = subprocess.run([sys.executable, "-B", str(tmp_path / "generate.py")], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    for name in ("instances.json", "plans.json", "key.json"):
        assert (tmp_path / name).read_bytes() == (HERE / name).read_bytes(), name


def test_the_files_have_their_sizes():
    assert len(INSTANCES) == 41 and len(PLANS) == 123
    assert len(KEY["least_margin_constant"]) == 21 and len(KEY["least_margin_cubic"]) == 20


def test_least_margin_at_constant_power_is_the_key_s_exactly():
    done = 0
    for inst in INSTANCES:
        if _cubic(inst):
            continue
        q, key = _value(inst), LEAST[inst["id"]]
        o = S.check(q, S.ask(servant_rational, q))
        assert o["verdict"] == "accepted" and o["earned"] == "EXACT", inst["id"]
        assert C.parse_q(o["bound"]) == _q(key["least_margin"]), inst["id"]
        at = o["core"]["detail"]["argmin"]
        assert [C.parse_q(at["w%d" % (n + 1)]) for n in range(len(inst["legs"]))] == [_q(w) for w in key["worst_wind"]]
        done += 1
    assert done == 21


def test_least_margin_of_the_cubic_model_lies_in_the_interval():
    done = 0
    for inst in INSTANCES:
        if not _cubic(inst):
            continue
        key = LEAST[inst["id"]]
        least, err = _q(key["least_margin"]), _q(key["least_margin_error_bound_Wh"])
        decl, held, world = _declaration(inst)
        r = C.extremum(decl, "margin", held, world)
        assert r["verdict"] == "accepted", inst["id"]
        lo, hi = _ends(r["bound"])
        assert lo - err <= least <= hi + err, inst["id"]
        q = _bound(inst)
        o = S.check(q, S.ask(servant_numerics, q))
        if o["verdict"] == "accepted":
            lo, hi = _ends(o["bound"])
            assert lo - err <= least <= hi + err, inst["id"]
        done += 1
    assert done == 20


def test_a_wind_that_breaks_the_reserve_is_found_or_shown_not_to_exist():
    found = none = 0
    for inst in INSTANCES:
        q = _none(inst)
        p = S.ask(servant_boxes, q)
        o = S.check(q, p)
        assert o["verdict"] == "accepted", inst["id"]
        exists = KEY["converse"][inst["id"]]["failing_wind_exists"]
        assert p["kind"] == ("model" if exists else "none"), inst["id"]
        found += p["kind"] == "model"
        none += p["kind"] == "none"
    assert (found, none) == (20, 21)


def test_a_plan_is_accepted_when_it_is_lawful_and_its_claimed_margin_is_right():
    accepted = unlawful = wrong_claim = 0
    for plan in PLANS:
        decl, held, world = _declaration(plan)
        o = S.check_outcome({"form": "check", "unknowns": [], "held": held, "laws": decl, "world": world,
                             "tolerance": TOLERANCE,
                             "outcome": {"held": {}, "claims": {"margin": _s(plan["claimed_margin"])},
                                         "proposer": "plan"}})
        key = KEY["plans"][plan["id"]]
        right = key["lawful"] and key["claimed_margin_right"]
        assert (o["verdict"] == "accepted") == right, plan["id"]
        accepted += right
        if key["lawful"]:
            wrong_claim += not right
            continue
        unlawful += 1
        short = {}
        for b in o["broken"]:
            clause, (lo, hi) = CLAUSES.get(b["law"], "cliff"), _ends(b["amount"])
            if clause not in short or hi > short[clause][1]:
                short[clause] = (lo, hi)
        assert key["clause_broken"] in short, plan["id"]
        want, (lo, hi) = _q(key["shortfall"]), short[key["clause_broken"]]
        slack = Fraction(1, 10 ** 9) * max(abs(want), 1)
        assert lo - slack <= want <= hi + slack, plan["id"]
    assert (accepted, wrong_claim, unlawful) == (28, 13, 82)


def test_every_planted_wrong_answer_is_refused_and_nothing_else():
    ids = KEY["planted"]
    cubic = {i["id"] for i in INSTANCES if _cubic(i)}
    plan = {}
    for i in ids["planted_wrong_value_instances"]:       # a cubic margin is an interval, so its wrong value is a shift
        plan[("bound " if i in cubic else "value ") + i] = "shifted" if i in cubic else "wrong_value"
    for i in ids["planted_narrow_interval_instances"]:
        plan["bound " + i] = "narrow"
    for n, i in enumerate(ids["planted_none_instances"]):
        plan["none " + i] = "forged_none_split" if n % 2 else "forged_none_leaf"
    assert len(plan) == 33
    servant, refused, accepted = Planted(plan), set(), 0
    for inst in INSTANCES:
        least, need = _q(LEAST[inst["id"]]["least_margin"]), _need(inst)
        for q in ([] if _cubic(inst) else [_value(inst)]) + [_bound(inst), _none(inst)]:
            p = S.ask(servant, q)
            o = S.check(q, p)
            if o["verdict"] == "refused":
                refused.add(q["line"])
                continue
            assert o["verdict"] == "accepted", q["line"]
            accepted += 1
            if q["form"] == "none":
                assert (p["kind"] == "none") == (least >= need), q["line"]
            else:
                lo, hi = _ends(o["bound"])
                assert lo <= least <= hi, q["line"]
    assert refused == set(plan) and accepted == 70
