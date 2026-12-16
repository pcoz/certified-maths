"""Answers to neighbouring questions, judged by a reading of the question that shares no code with the package.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

A question is generated: one or two quantities, each fixed, ranging over an interval, given choices or left open, two
or three laws, and one of every kind of thing to ask.  Sound answers are found for it and for questions that differ
from it in one respect: another figure, another range, other choices, a law changed or gone, another thing asked.  All
of them are offered as answers to the first question.  Whatever is accepted must be true of it.

The judge (`true_of`) reads the question by itself: it evaluates expressions with Python's fractions at the points of a
grid that keeps to what the question says of each quantity.  Where an answer is accepted as exact it also asks that the
answer be reached: at the point offered with it, or at an end of every range.  It can show an accepted answer to be false.
It never uses the package to do so.
"""
import copy
import itertools
import random
from fractions import Fraction as F

from certified_maths import certify as C, servant_boxes, servant_lp, servant_numerics, servant_rational, servants as S

OPEN = [F(k, 2) for k in range(-16, 17)]             # where a quantity left open is tried


def value(e, at):
    """An expression at a point, by a reader of its own."""
    if isinstance(e, str):
        return at[e] if e in at else F(e)
    op, a = e[0], [value(x, at) if i or e[0] != "pow" else value(x, at) for i, x in enumerate(e[1:2])]
    if op == "pow":
        return a[0] ** int(e[2])
    b = [value(x, at) for x in e[1:]]
    return {"+": lambda: sum(b), "-": lambda: b[0] - b[1], "*": lambda: b[0] * b[1], "neg": lambda: -b[0]}[op]()


def holds(rel, at, slack=F(0)):
    op, l, r = rel
    d = value(l, at) - value(r, at)
    return d <= slack if op == "<=" else d >= -slack if op == ">=" else abs(d) <= slack


def points(q):
    """Every point of the grid that the question allows its quantities to take."""
    names = sorted(q["laws"]["quantities"])
    ways = []
    for v in names:
        if v in q["held"]:
            ways.append([F(q["held"][v])])
        elif v in q["world"]:
            lo, hi = (F(x) for x in q["world"][v])
            ways.append([lo + (hi - lo) * F(k, 8) for k in range(9)])
        elif v in q.get("finite_world", {}):
            ways.append([F(x) for x in q["finite_world"][v]])
        else:
            ways.append(OPEN)
    for combo in itertools.product(*ways):
        yield dict(zip(names, combo))


def allowed(q, v, x):
    """Whether the question allows the quantity v the figure x."""
    if v in q["held"]:
        return x == F(q["held"][v])
    if v in q["world"]:
        return F(q["world"][v][0]) <= x <= F(q["world"][v][1])
    return v not in q.get("finite_world", {}) or x in [F(y) for y in q["finite_world"][v]]


def laws(q):
    by = {r["name"]: r["rel"] for r in q["laws"]["laws"]}
    return [by[n] for n in q.get("constraints") or by]


def reached(q, proposal, bound):
    """None if an exact extreme is a value the question allows its target to take, and otherwise what is wrong."""
    u = q["unknowns"][0]
    target = {d["name"]: d["expr"] for d in q["laws"]["definitions"]}.get(u["name"], u["name"])
    evidence, fixed = proposal.get("certificate_object") or {}, {v: F(x) for v, x in q["held"].items()}
    if "optimum" in u:
        at = {**fixed, **dict(zip(u["vars"], (F(x) for x in evidence["x"])))}
        ok = all(allowed(q, v, x) for v, x in at.items()) and all(holds(r, at) for r in laws(q))
        return None if ok and value(target, at) == F(bound) else at
    if "at" in evidence:
        at = {**fixed, **{v: F(x) for v, x in evidence["at"].items()}}
        return None if all(allowed(q, v, x) for v, x in at.items()) and value(target, at) == F(bound) else at
    ends = [[fixed[v]] if v in fixed else [F(x) for x in q["world"][v]] for v in sorted(q["laws"]["quantities"])]
    names = sorted(q["laws"]["quantities"])
    return None if F(bound) in {value(target, dict(zip(names, c))) for c in itertools.product(*ends)} else "no end reaches it"


def true_of(q, bound):
    """None if the grid does not show the accepted `bound` to be false of the question, and otherwise what shows it."""
    u = q["unknowns"][0]
    target = {d["name"]: d["expr"] for d in q["laws"]["definitions"]}.get(u["name"], u["name"])
    lo, hi = (F(x) for x in bound) if isinstance(bound, list) else (F(bound),) * 2 if isinstance(bound, str) and \
        bound != "none" else (None, None)
    if q["form"] in ("model", "none"):
        rels, slack = laws(q), F(q.get("delta", "0"))
        if bound == "none":
            return next((p for p in points(q) if all(holds(r, p, slack) for r in rels)), None)
        if any(isinstance(x, list) for x in bound.values()):
            ends = {v: [F(y) for y in (x if isinstance(x, list) else [x, x])] for v, x in bound.items()}
        else:
            ends = {v: [F(x), F(x)] for v, x in bound.items()}
        fixed = {v: F(x) for v, x in q["held"].items()}
        for combo in itertools.product(*ends.values()):
            at = {**fixed, **dict(zip(ends, combo))}
            if not all(allowed(q, v, x) for v, x in at.items()) or not all(holds(r, at, slack) for r in rels):
                return at
        return None
    if "optimum" in u:
        good = [value(target, p) for p in points(q) if all(holds(r, p) for r in laws(q))]
        if bound == "none":
            return good[0] if good else None
        best = max(good, default=None) if u["optimum"] == "max" else min(good, default=None)
        return best if best is not None and (best > lo if u["optimum"] == "max" else best < lo) else None
    if "root" in u:
        v = u["root"]["var"]
        fixed = {k: F(x) for k, x in q["held"].items()}
        a, b = (value(target, {**fixed, v: x}) for x in (lo, hi))
        inside = allowed(q, v, lo) and allowed(q, v, hi)
        return None if inside and a * b <= 0 else (a, b)
    if "integral" in u:                              # a polynomial of degree 2 at most: Simpson's rule is exact
        v = u["integral"]["var"]
        fixed = {k: F(x) for k, x in q["held"].items()}
        a, b = (F(x) for x in q["world"][v])
        f = [value(target, {**fixed, v: x}) for x in (a, (a + b) / 2, b)]
        true = (b - a) / 6 * (f[0] + 4 * f[1] + f[2])
        return None if lo <= true <= hi else true
    got = [value(target, p) for p in points(q)]
    over = u.get("over", "range")
    if over == "min":
        return None if lo <= min(got) else min(got)
    if over == "max":
        return None if max(got) <= hi else max(got)
    return next((x for x in got if not lo <= x <= hi), None)


def number(rnd):
    return str(F(rnd.randint(-8, 8), rnd.choice((1, 1, 2))))


def make(rnd):
    names = ["x", "y"][:rnd.choice((1, 2, 2))]
    form, u = rnd.choice((("value", {}), ("value", {"over": "min"}), ("value", {"over": "max"}),
                          ("bound", {"over": "range"}), ("value", {"optimum": "max"}), ("value", {"optimum": "min"}),
                          ("bound", {"root": 1}), ("bound", {"integral": 1}), ("model", {}), ("none", {}), ("none", {})))
    q = {"form": form, "held": {}, "world": {}, "unknowns": [dict(u, name="f")]}
    u = q["unknowns"][0]
    point, main = form in ("model", "none"), names[0]
    for v in names:
        role = ("held" if form == "value" and not u.keys() - {"name"} else "open" if "optimum" in u else
                rnd.choice(("world", "held", "choices", "world") if point else ("world", "held")))
        if v == main and ("root" in u or "integral" in u):
            role = "world"
        if role == "open" and rnd.random() < 0.5:
            role = "world"
        if role == "held":
            q["held"][v] = number(rnd)
        elif role == "world":
            lo, hi = sorted(rnd.sample(range(-6, 7), 2))
            q["world"][v] = [str(lo), str(hi)]
        elif role == "choices":
            q.setdefault("finite_world", {})[v] = [str(k) for k in rnd.sample(range(-6, 7), rnd.randint(1, 3))]
    if point and q.get("finite_world"):              # the core goes through choices only where nothing ranges
        for v in list(q["world"]):
            q["finite_world"][v] = [str(k) for k in rnd.sample(range(-6, 7), 2)]
            del q["world"][v]

    def linear():
        e = number(rnd)
        for v in names:
            e = ["+", e, ["*", number(rnd), v]]
        return e
    f = linear()
    if "optimum" not in u and rnd.random() < 0.5:
        f = ["+", f, ["*", number(rnd), ["pow", main, 2]]]
    rows = [{"name": "law%d" % i, "rel": [rnd.choice(("<=", ">=")), linear(), number(rnd)]} for i in range(rnd.randint(2, 3))]
    if point and rnd.random() < 0.5:                 # two laws that miss each other by a little
        op, left, c = rows[0]["rel"]
        off = F(rnd.randint(1, 4), 2) * (1 if op == "<=" else -1)
        rows[1]["rel"] = [">=" if op == "<=" else "<=", left, str(F(c) + off)]
    q["laws"] = {"quantities": {v: "1" for v in names}, "definitions": [{"name": "f", "unit": "1", "expr": f}], "laws": rows}
    for k in ("root", "integral"):
        if k in u:
            u[k] = {"var": main}
    if "optimum" in u:
        u["vars"] = list(names)
    if point and rnd.random() < 0.5:
        q["delta"] = rnd.choice(("1/2", "1", "3"))
    if point:
        left = [v for v in names if v not in q["held"]]
        q["unknowns"] = [{"name": v} for v in left] or [{"name": "f"}]
    q["would_settle"] = {"width": "1/4", "max_leaves": 8, "pieces": 4}
    q["budget"] = {"steps": 60}
    return q


def neighbour(rnd, q):
    """The question with one thing about it changed."""
    q = copy.deepcopy(q)
    how = rnd.randrange(7)
    if q["form"] in ("model", "none") and rnd.random() < 0.2:
        q["delta"] = rnd.choice(("0", "1/2", "2", "5"))
        return q
    if how == 0 and q["held"]:
        q["held"][rnd.choice(sorted(q["held"]))] = number(rnd)
    elif how == 1 and q["world"]:
        lo, hi = sorted(rnd.sample(range(-8, 9), 2))
        q["world"][rnd.choice(sorted(q["world"]))] = [str(lo), str(hi)]
    elif how == 2 and q.get("finite_world"):
        q["finite_world"][rnd.choice(sorted(q["finite_world"]))] = [str(k) for k in rnd.sample(range(-8, 9), 2)]
    elif how == 3 and len(q["laws"]["laws"]) > 1:
        q["laws"]["laws"].pop(rnd.randrange(len(q["laws"]["laws"])))
    elif how == 4:
        q["laws"]["laws"][0]["rel"][2] = number(rnd)
    elif how == 5 and q["held"]:                     # a fixed quantity set free
        v = rnd.choice(sorted(q["held"]))
        del q["held"][v]
        if rnd.random() < 0.5:
            q["world"][v] = ["-8", "8"]
    elif "over" in q["unknowns"][0]:
        q["unknowns"][0]["over"] = rnd.choice(("min", "max", "range"))
    return q


def answers(q):
    """What the servants, and a few simple guesses, offer for a question."""
    out = [S.ask(s, q) for s in (servant_rational, servant_lp, servant_numerics, servant_boxes)]
    bare = {"servant": "guess", "version": "1", "claimed_standing": "EXACT"}
    out.append({**bare, "kind": "none", "claim": None})
    if q["form"] in ("model", "none"):
        slack = F(q.get("delta", "0"))
        good = [p for p in points(q) if all(holds(r, p, slack) for r in laws(q))]
        for p in good[:1] + good[-1:]:
            out.append({**bare, "kind": "model", "claim": None, "claimed_standing": "MEASURED", "certificate_object": {
                "point": {v: C.q2s(x) for v, x in p.items()}, "delta": C.q2s(slack)}})
            out.append({**bare, "kind": "model", "claim": None, "certificate_object": {"point": {v: C.q2s(x) for v, x in p.items()}}})
            out.append({**bare, "kind": "model", "claim": None, "claimed_standing": "MEASURED", "certificate_object": {
                "box": {v: [C.q2s(x), C.q2s(x + (v not in q["held"]))] for v, x in p.items()}}})
    return out


def test_what_is_accepted_is_true_of_the_question_asked():
    rnd = random.Random(1216)
    accepted, kinds, exact = {"own": 0, "other": 0}, {}, 0
    for _ in range(700):
        q = make(rnd)
        for whose, asked in [("own", q)] + [("other", neighbour(rnd, q)) for _ in range(3)]:
            for p in answers(asked):
                o = S.check(q, p)
                assert o["verdict"] in ("accepted", "refused", "undecided", "report")
                if o["verdict"] == "accepted":
                    accepted[whose] += 1
                    asks = next((k for k in ("optimum", "root", "integral", "over") if k in q["unknowns"][0]), q["form"])
                    kinds[asks, p["kind"]] = kinds.get((asks, p["kind"]), 0) + 1
                    shown = true_of(q, o["bound"])
                    assert shown is None, (q, p, o["bound"], shown)
                    if o["earned"] == "EXACT" and o["bound"] != "none" and (
                            asks == "optimum" or asks == "over" and q["unknowns"][0]["over"] != "range"):
                        exact += 1
                        assert reached(q, p, o["bound"]) is None, (q, p, o["bound"])
    print("\naccepted:", accepted, kinds)
    assert accepted["own"] > 600 and accepted["other"] > 600 and exact > 300
    assert {k for k, _ in kinds} == {"value", "over", "optimum", "root", "integral", "model", "none"}


def test_the_judge_finds_the_faults_it_is_there_to_find():
    """The judge against answers known to be false of a question, one for each kind."""
    x = {"quantities": {"x": "1"}, "definitions": [{"name": "f", "unit": "1", "expr": "x"}],
         "laws": [{"name": "cap", "rel": ["<=", "x", "5"]}]}

    def q(form, u, **more):
        return {"form": form, "unknowns": [dict(u, name="f")], "held": {}, "world": {}, "laws": x, **more}
    box = {"world": {"x": ["0", "10"]}}
    for question, false in ((q("value", {}, held={"x": "1"}), "2"), (q("value", {"over": "min"}, **box), "1"),
                            (q("value", {"over": "max"}, **box), "9"), (q("bound", {"over": "range"}, **box), ["0", "9"]),
                            (q("value", {"optimum": "max", "vars": ["x"]}), "4"),
                            (q("bound", {"root": {"var": "x"}}, **box), ["-1", "1"]),
                            (q("bound", {"integral": {"var": "x"}}, **box), ["-1", "2"]),
                            (q("model", {}, finite_world={"x": ["10"]}), {"x": "1"}), (q("model", {}), {"x": "50"}),
                            (q("none", {}, finite_world={"x": ["1"]}), "none")):
        assert true_of(question, false) is not None, (question, false)
    for question, evidence in ((q("value", {"over": "max"}, world={"x": ["0", "5"]}), {}),
                               (q("value", {"over": "max"}, world={"x": ["0", "5"]}), {"at": {"x": "6"}}),
                               (q("value", {"optimum": "max", "vars": ["x"]}), {"x": ["6"], "y": ["1"]}),
                               (q("value", {"optimum": "max", "vars": ["x"]}), {"x": ["5"], "y": ["1"]})):
        assert true_of(question, "6") is None                 # no point of the grid exceeds it
        assert reached(question, {"certificate_object": evidence}, "6") is not None, (question, evidence)
