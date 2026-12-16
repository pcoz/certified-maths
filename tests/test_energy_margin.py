"""The energy margin under a bounded wind (the least margin at constant
power, the cubic power model's enclosure, the outcome check of plans, the converse question of a failing wind,
the planted wrong servant, and a threshold straddle).  The keys come from a separate
derivation in a separate file, energy_margin_key.py."""
import os
import re
from decimal import Decimal
from fractions import Fraction

from certified_maths import certify as C, servants as S, servant_boxes, servant_numerics, servant_rational
from planted import Planted
import energy_margin as EM
import energy_margin_key as K

CONSTANT = [EM.WORKED] + EM.instances(seed=59, n=20)
CUBIC = EM.instances(seed=59, n=20, cubic=True)


def _q(inst, form="value", over="min", line=None, **kw):
    decl, held, world = EM.declaration(inst)
    q = {"form": form, "unknowns": [{"name": "margin", "over": over}], "held": held, "laws": decl,
         "world": world, "line": line}
    q.update(kw)
    return q


def test_constant_power_least_margin_equals_the_key():
    hits = 0
    for i, inst in enumerate(CONSTANT):
        q = _q(inst, line=f"c{i}")
        p = S.ask(servant_rational, q)
        o = S.check(q, p)
        key = K.least_margin_constant(inst)
        assert o["verdict"] == "accepted" and o["earned"] == "EXACT"
        assert C.parse_q(o["bound"]) == key and o["bound"] == C.q2s(key)
        st = o["core"]["detail"]["structure"]
        assert all(("monotone" in s and "lower end" in s) or s == "a point" for s in st.values())
        link = S.binding_record(i, q, p, o)
        assert S.validate_link(link) is None and link["bound"] == {"margin_least": C.q2s(key)}
        hits += 1
    print(f"constant power: {hits} of {len(CONSTANT)} equal to the key, EXACT, worst case certified by sign")
    assert hits == 21


def test_worked_instance_value():
    r = C.extremum(EM.declaration(EM.WORKED)[0], "margin", *EM.declaration(EM.WORKED)[1:])
    # 240 W over (3000 + 4500 + 2400) m at 10 m/s ground speed = 66 Wh, climb 50 m at 1/50 Wh/m = 1 Wh
    assert r["bound"] == "53/1" and r["detail"]["argmin"] == {"w1": "-5/1", "w2": "-5/1", "w3": "-5/1"}


def test_cubic_form_enclosed_with_convexity_certified():
    decisive = convex_cases = 0
    for i, inst in enumerate(CUBIC):
        decl, held, world = EM.declaration(inst)
        key = Fraction(K.least_margin_cubic(inst))
        r = C.extremum(decl, "margin", held, world)
        assert r["verdict"] == "accepted"
        b = r["bound"]
        lo, hi = (Fraction(b[0]), Fraction(b[1])) if isinstance(b, list) else (C.parse_q(b),) * 2
        assert lo <= key <= hi and hi - lo < Fraction(1, 10 ** 12)
        convex_cases += any("concave" in s for s in r["detail"]["structure"].values())
        q = _q(inst, form="bound", line=f"k{i}", would_settle={"width": "1/100", "max_leaves": 120,
                                                                "threshold": C.q2s(C.parse_q(inst["r"]) * C.parse_q(inst["E0"]))})
        p = S.ask(servant_numerics, q)
        o = S.check(q, p)
        assert o["verdict"] in ("accepted", "undecided") or o["earned"] == "MEASURED"
        if o["verdict"] == "accepted":
            blo, bhi = (C.parse_q(x) for x in o["bound"])
            assert blo <= key <= bhi
            decisive += o["threshold"]["verdict"] == "accepted"
    print(f"cubic: 20 of 20 keys inside the core's bound; {convex_cases} with a leg not monotone and its "
          f"convexity certified; the numerics servant's enclosure decided the reserve on {decisive} of 20")
    assert convex_cases >= 1


def test_planted_sign_change_cubic_box_containing_the_optimum():
    """The ground-speed box contains v^3 = a / (2 b): the derivative's sign is not definite (the sign check
    must not certify monotonicity), and the convexity check certifies the worst at an end."""
    a, b = Fraction(160), Fraction(1, 50)                 # v* = (a / 2b)^(1/3) = 4000^(1/3) ~ 15.87 m/s
    inst = {"E0": "50", "r": "1/5", "va": "16", "W": "6", "c": "1/100", "a": "160", "b": "1/50",
            "waypoints": [("0", "0"), ("3000", "4000")], "legs": [{"dh": "0"}]}
    decl, held, world = EM.declaration(inst)
    r = C.extremum(decl, "margin", held, world)
    s = r["detail"]["structure"]["w1"]
    assert r["verdict"] == "accepted" and "not monotone" in s and "concave" in s
    key = K.least_margin_cubic(inst)                      # d = 5000 exactly: the margin is rational here
    assert r["standing"] == "EXACT" and C.parse_q(r["bound"]) == Fraction(key).limit_denominator(10 ** 12)


def _plan(inst, **chg):
    out = {**inst, **{k: v for k, v in chg.items() if k != "legs"}}
    if "legs" in chg:
        out["legs"] = chg["legs"]
    return out


def test_outcome_check_lawful_and_unlawful_against_the_key():
    """The outcome check on generated plans: the servant's (as generated), a scripted proposer wrong on a
    declared share (every third plan: the reserve broken by a smaller battery, the wind limit broken, or a
    cliff floor raised above the route), and hand-written plans."""
    plans = []
    for i, inst in enumerate(CONSTANT):
        n = len(inst["legs"])
        base = _plan(inst, h0="100", floors=["50"] * n)
        plans.append(("servant", base))
        if i % 3 == 0:
            plans.append(("scripted", _plan(base, E0=C.q2s(C.parse_q(inst["E0"]) / 3))))
        elif i % 3 == 1:
            plans.append(("scripted", _plan(base, W=inst["va"])))
        else:
            fl = ["50"] * n
            fl[-1] = "400"
            plans.append(("scripted", _plan(base, floors=fl)))
    plans.append(("hand", _plan(EM.WORKED, h0="20", floors=["60", "40", "40"])))      # band 1 short by 10 m
    plans.append(("hand", _plan(EM.WORKED, h0="20", floors=["70", "50", "50"])))      # every band met: lawful
    plans.append(("hand", _plan(EM.WORKED, E0="60", h0="20", floors=["70", "50", "50"])))  # reserve short
    wrong_acc = refused_scripted = scripted = agree = 0
    for who, inst in plans:
        decl, held, world = EM.declaration(inst)
        q = {"form": "check", "unknowns": [], "held": held, "laws": decl, "world": world,
             "outcome": {"held": {}, "proposer": who}}
        o = S.check_outcome(q)
        lawful, broken = K.outcome_key(inst)
        if o["verdict"] == "accepted" and not lawful:
            wrong_acc += 1
        assert o["verdict"] == ("accepted" if lawful else "refused"), (who, broken, o)
        if not lawful:
            got = {b["law"]: C.parse_q(b["amount"]) for b in o["broken"]}
            assert got == broken, (got, broken)          # the same laws, the same shortfalls
            agree += 1
        if who == "scripted":
            scripted += 1
            refused_scripted += o["verdict"] == "refused"
    print(f"outcomes: {len(plans)} checked; {agree} unlawful with laws and shortfalls equal to the key; "
          f"scripted refused {refused_scripted} of {scripted}; wrong acceptances {wrong_acc}")
    assert wrong_acc == 0


def test_claimed_margin_checked_in_the_outcome():
    decl, held, world = EM.declaration(EM.WORKED)
    q = {"form": "check", "unknowns": [], "held": held, "laws": decl, "world": world,
         "outcome": {"held": {}, "claims": {"margin": "53/1"}, "proposer": "hand"}}
    assert S.check_outcome(q)["verdict"] == "accepted"
    q["outcome"]["claims"] = {"margin": "66/1"}           # the margin at zero wind, claimed as the least
    o = S.check_outcome(q)
    assert o["verdict"] == "refused" and o["claims_wrong"][0]["amount"] == "13/1"


def test_converse_is_there_a_wind_that_fails_the_reserve():
    wrong = timeouts = models = nones = 0
    for i, inst in enumerate(CONSTANT):
        decl, held, world = EM.declaration(inst)
        decl = {**decl, "laws": decl["laws"] + [{"name": "fails", "rel": ["<", "margin", ["*", "r", "E0"]]}]}
        q = {"form": "none", "unknowns": [{"name": v} for v in world], "held": held, "laws": decl,
             "world": world, "constraints": ["fails"], "budget": {"steps": 20000}}
        p = S.ask(servant_boxes, q)
        o = S.check(q, p)
        fails = K.least_margin_constant(inst) < C.parse_q(inst["r"]) * C.parse_q(inst["E0"])
        if o["verdict"] == "accepted":
            if p["kind"] == "model":
                models += 1
                wrong += not fails
            else:
                nones += 1
                wrong += fails
        else:
            timeouts += o["verdict"] == "report"
    print(f"converse: {models} witness winds, {nones} certificates of absence, {timeouts} left as reports; wrong {wrong}")
    assert wrong == 0


def test_planted_wrong_servant_ms8():
    """The planted wrong servant on the generated instances: three questions per instance (the least by value, its enclosure, a
    none for the failing wind); a declared share planted wrong in each way.  The forged nones are planted on
    instances where the key says a failing wind exists, so each "none" is false (on an instance where the
    reserve holds, a single-leaf cover is a valid certificate and the core rightly accepts it, so a forged
    none planted there would not be wrong)."""
    failing = [i for i in range(1, 17) if K.least_margin_constant(CONSTANT[i])
               < C.parse_q(CONSTANT[i]["r"]) * C.parse_q(CONSTANT[i]["E0"])]
    assert len(failing) >= 4
    plan = {"v1": "wrong_value", "v4": "wrong_value", "v7": "wrong_vertex", "v10": "wrong_vertex",
            "b2": "narrow", "b5": "narrow", "b8": "narrow",
            f"n{failing[0]}": "forged_none_leaf", f"n{failing[1]}": "forged_none_leaf",
            f"n{failing[2]}": "forged_none_split", f"n{failing[3]}": "missing_half"}
    ps = Planted(plan)
    refused, accepted_wrong, accepted, reports = set(), 0, 0, 0
    total = 0
    for i, inst in enumerate(CONSTANT[1:17], 1):
        key = K.least_margin_constant(inst)
        need = C.parse_q(inst["r"]) * C.parse_q(inst["E0"])
        decl, held, world = EM.declaration(inst)
        qs = [("v", _q(inst, line=f"v{i}")),
              ("b", _q(inst, form="bound", line=f"b{i}", would_settle={"width": "1/100", "max_leaves": 120}))]
        dn = {**decl, "laws": decl["laws"] + [{"name": "fails", "rel": ["<", "margin", ["*", "r", "E0"]]}]}
        qs.append(("n", {"form": "none", "unknowns": [{"name": v} for v in world], "held": held, "laws": dn,
                         "world": world, "constraints": ["fails"], "line": f"n{i}", "budget": {"steps": 20000}}))
        for kind, q in qs:
            total += 1
            p = S.ask(ps, q)
            o = S.check(q, p)
            if o["verdict"] == "refused":
                refused.add(q["line"])
                why = o["request"]["why"]
                assert why["step"] or why["law"], o
            elif o["verdict"] == "accepted":
                accepted += 1
                if kind == "v":
                    accepted_wrong += C.parse_q(o["bound"]) != key
                elif kind == "b":
                    lo, hi = (C.parse_q(x) for x in o["bound"])
                    accepted_wrong += not (lo <= key <= hi)
                else:
                    accepted_wrong += (p["kind"] == "none") == (key < need)
            else:
                reports += 1
    print(f"planted: {total} questions, {len(plan)} planted; refused {len(refused)}; accepted {accepted} with "
          f"{accepted_wrong} wrong; {reports} reports")
    assert accepted_wrong == 0
    assert refused == set(plan)                            # the refused share equals the planted share


def test_straddling_enclosure_is_undecided():
    inst = CUBIC[0]
    key = Fraction(K.least_margin_cubic(inst))
    t = C.q2s(key.limit_denominator(1000))
    q = _q(inst, form="bound", line="s", would_settle={"width": "1/1", "max_leaves": 1, "threshold": t})
    o = S.check(q, S.ask(servant_numerics, q))
    lo, hi = (C.parse_q(x) for x in o["bound"])
    if lo <= C.parse_q(t) <= hi:
        assert o["threshold"]["verdict"] == "undecided"
        assert o["request"]["threshold"] == t and o["request"]["ends"] == o["bound"]


def test_the_general_code_names_no_energy_wind_or_drone():
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "certified_maths")
    bad = re.compile(r"\b(energy|wind|drone|battery|headwind|tailwind)\b", re.I)
    for f in os.listdir(here):
        if f.endswith(".py"):
            src = open(os.path.join(here, f), encoding="utf-8").read()
            assert not bad.search(src), f"{f} names the declaration's subject"
