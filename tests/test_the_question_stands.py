"""Evidence may complete a question.  It may not change it.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Every proposal here is sound arithmetic about some other question, or is badly formed, and each must be refused.  The
last tests send several thousand damaged questions and proposals, none of which may raise or be accepted wrongly.
"""
import copy
import random
from fractions import Fraction

import pytest

import certified_maths as cm
from certified_maths import certify as C, servant_boxes, servant_lp, servant_numerics, servants as S

X = {"quantities": {"x": "1"}, "definitions": [{"name": "f", "unit": "1", "expr": ["-", ["*", "x", "x"], "1"]}],
     "laws": [{"name": "cap", "rel": ["<=", "x", "5"]}]}
BUDGET = {"quantities": {"budget": "1", "spent": "1", "price": "1"},
          "laws": [{"name": "within", "rel": ["<=", ["*", "spent", "price"], "budget"]}]}


def ask(form, unknown, laws=X, held=None, world=None, **more):
    return {"form": form, "unknowns": [unknown], "laws": laws, "held": held or {}, "world": world or {}, **more}


def answer(kind, claim, evidence=None, standing="EXACT"):
    return {"servant": "outside", "version": "1", "kind": kind, "claim": claim, "claimed_standing": standing,
            "certificate_object": evidence or {}}


def refused(question, proposal, *words):
    o = S.check(question, proposal)
    assert o["verdict"] == "refused" and o["earned"] is None and o["bound"] is None, o
    said = str(o["request"]["why"])
    for w in words:
        assert w in said, said
    return o


# ---------------------------------------------------------------- fixed figures

def test_a_value_is_for_the_figures_of_the_question():
    q = ask("value", {"name": "x"}, held={"x": "1"})
    refused(q, answer("value", "2", {"at": {"x": "2"}}), "the question")
    refused(ask("value", {"name": "x"}), answer("value", "2", {"at": {"x": "2"}}), "the question")
    assert S.check(q, answer("value", "1"))["bound"] == "1/1"


TWO = {"quantities": {"x": "1", "y": "1"}, "laws": [{"name": "cap", "rel": ["<=", ["+", "x", "y"], "5"]}]}


def test_a_model_does_not_change_a_fixed_figure_or_name_a_new_one():
    q = ask("model", {"name": "y"}, TWO, held={"x": "9"})
    refused(q, answer("model", None, {"point": {"x": "1", "y": "1"}}), "fixes at 9/1")
    refused(q, answer("model", None, {"box": {"x": ["1", "2"], "y": ["0", "1"]}}, "MEASURED"), "fixes at 9/1")
    refused(ask("model", {"name": "x"}), answer("model", None, {"point": {"x": "1", "y": "1"}}), "not a declared")
    ok = ask("model", {"name": "y"}, TWO, held={"x": "4"})
    for point in ({"y": "1"}, {"x": "4", "y": "1"}):
        assert S.check(ok, answer("model", None, {"point": point}))["verdict"] == "accepted"


# ---------------------------------------------------------------- the question itself

def test_a_question_gives_each_quantity_one_part():
    """Fixed, ranging, with choices, or to be found: a question that says two of these is refused whatever is offered."""
    lp = answer("value", "5", {"x": ["5"], "y": ["1"]})
    refused(ask("value", {"name": "x", "optimum": "max", "vars": ["x"]}, held={"x": "1"}), lp, "to be found")
    refused(ask("value", {"name": "x", "optimum": "max", "vars": ["x", "x"]}), lp, "each once")
    point = answer("model", None, {"point": {"x": "1"}})
    refused(ask("model", {"name": "x"}, held={"x": "1"}), point, "to be found")
    refused(ask("none", {"name": "x"}, held={"x": "1"}, finite_world={"x": ["10"]}), answer("none", None), "choices")
    refused(ask("none", {"name": "x"}, world={"x": ["0", "1"]}, finite_world={"x": ["10"]}), answer("none", None), "range")
    refused(ask("value", {"name": "x"}, held={"x": "1"}, delta="1"), answer("value", "1"), "delta")
    refused(ask("bound", {"name": "x", "over": "range"}, finite_world={"x": ["1", "2"]}),
            answer("bound", ["1", "2"], {"cover": {"leaf": {}}}, "MEASURED"), "choices")
    for junk in ({"x": []}, {"x": "10"}, {"z": ["1"]}, {"x": ["1.5"]}, 7):
        refused(ask("none", {"name": "x"}, finite_world=junk), answer("none", None))


def test_every_route_keeps_to_the_choices():
    q = ask("none", {"name": "x"}, finite_world={"x": ["10"]})
    assert S.check(q, answer("none", None))["bound"] == "none"
    refused(q, answer("model", None, {"point": {"x": "1"}}), "not one of the question's choices")
    q = ask("model", {"name": "x"}, finite_world={"x": ["1", "10"]})
    refused(q, answer("model", None, {"box": {"x": ["1", "2"]}}, "MEASURED"), "not one of the question's choices")
    assert S.check(q, answer("model", None, {"point": {"x": "1"}}))["verdict"] == "accepted"
    assert C.exhaust(X, None, {"x": "1"}, {"x": ["10"]})["verdict"] == "refused"


def plan(held, world=None, **outcome):
    return S.check_outcome({"form": "check", "laws": BUDGET, "held": {"budget": "10"}, "world": world or {},
                            "outcome": {"held": held, **outcome}})


def test_a_plan_does_not_change_the_budget_or_the_conditions():
    o = plan({"budget": "100", "spent": "50", "price": "1"})
    assert o["verdict"] == "refused" and "changes budget" in str(o["request"]["why"])
    o = plan({"spent": "5", "price": "1"}, world={"price": ["1", "3"]})
    assert o["verdict"] == "refused" and "leaves open" in str(o["request"]["why"])
    assert plan({"spent": "5"}, world={"price": ["1", "3"]})["verdict"] == "refused"
    assert plan({"spent": "3"}, world={"price": ["1", "3"]})["verdict"] == "accepted"
    assert plan({"budget": "10", "spent": "3", "price": "1"})["verdict"] == "accepted"      # the same figure again


# ---------------------------------------------------------------- the range asked about

LINE = {"quantities": {"x": "1"}, "definitions": [{"name": "g", "unit": "1", "expr": "x"}]}


def test_an_integral_runs_over_the_whole_range():
    q = ask("bound", {"name": "g", "integral": {"var": "x"}}, LINE, world={"x": ["0", "10"]})
    refused(q, answer("bound", ["-1", "2"], {"points": ["0", "1"]}, "MEASURED"), "do not run over the range")
    refused(q, answer("bound", ["0", "99"], {"points": ["0", "5", "11"]}, "MEASURED"), "do not run over the range")
    o = S.check(q, S.ask(servant_numerics, q))
    lo, hi = (C.parse_q(v) for v in o["bound"])
    assert o["verdict"] == "accepted" and lo <= 50 <= hi


def test_a_root_lies_in_the_range():
    q = ask("bound", {"name": "f", "root": {"var": "x"}}, world={"x": ["0", "2"]})
    refused(q, answer("bound", ["-2", "0"], standing="MEASURED"), "leaves the range")
    assert S.check(q, answer("bound", ["1/2", "3/2"], standing="MEASURED"))["verdict"] == "accepted"
    assert S.check(q, S.ask(servant_numerics, q))["verdict"] == "accepted"


def test_a_best_value_keeps_to_the_range():
    q = ask("value", {"name": "x", "optimum": "max", "vars": ["x"]}, world={"x": ["0", "3"]})
    refused(q, answer("value", "5", {"x": ["5"], "y": ["1"]}))
    refused(q, answer("value", "5", {"x": ["5"], "y": ["1", "0", "0"]}))
    o = S.check(q, S.ask(servant_lp, q))
    assert o["verdict"] == "accepted" and o["bound"] == "3/1"
    none = ask("none", {"name": "x"}, {"quantities": {"x": "1"}, "laws": [{"name": "far", "rel": [">=", "x", "7"]}]},
               world={"x": ["0", "3"]})
    o = S.check(none, S.ask(servant_lp, none))
    assert o["verdict"] == "accepted" and o["bound"] == "none"


def test_a_root_or_an_integral_needs_a_range_to_be_asked():
    for k in ("root", "integral"):
        refused(ask("bound", {"name": "f", k: {"var": "x"}}), answer("bound", ["0", "2"], standing="MEASURED"), k)
    refused(ask("value", {"name": "x"}, held={"x": "1"}, world={"x": ["0", "2"]}), answer("value", "1"), "held")


# ---------------------------------------------------------------- the kind of answer

def test_each_question_takes_only_its_own_kinds_of_answer():
    box = {"x": ["0", "3"]}
    cover = {"cover": {"leaf": {}}}
    refused(ask("bound", {"name": "x", "over": "range"}, world=box), answer("value", "3", {"at": {"x": "3"}}), "every")
    refused(ask("value", {"name": "x", "optimum": "max", "vars": ["x"]}, world=box),
            answer("bound", ["0", "9"], cover, "MEASURED"), "a best value")
    never = {"quantities": {"x": "1"}, "laws": [{"name": "n", "rel": ["<=", "x", "0"]}]}
    refused(ask("value", {"name": "x"}, never, held={"x": "1"}),
            answer("none", None, {"cover": {"leaf": {"refuted_by": "n"}}}), "a value")
    refused(ask("model", {"name": "x"}), answer("value", "1"), "a point")
    refused(ask("check", {"name": "x"}, outcome={}), answer("value", "1"), "check_outcome")


# ---------------------------------------------------------------- the laws

def test_only_the_question_can_allow_a_law_to_be_weakened():
    weak = answer("model", None, {"point": {"x": "50"}, "delta": "45"}, "MEASURED")
    refused(ask("model", {"name": "x"}), weak, "more than the question allows")
    refused(ask("model", {"name": "x"}, delta="44"), weak, "more than the question allows")
    o = S.check(ask("model", {"name": "x"}, delta="45"), weak)
    assert o["verdict"] == "accepted" and o["earned"] == "MEASURED"
    assert "weakened" in o["request"]["why"]              # and the outcome says so at its head


def test_two_laws_of_one_name_are_refused():
    for laws in ([{"name": "a", "rel": ["<=", "x", "0"]}, {"name": "a", "rel": [">=", "x", "0"]}],
                 [{"rel": ["<=", "x", "0"]}]):
        with pytest.raises(C.Refused):
            C.compile_decl({"quantities": {"x": "1"}, "laws": laws})
        refused(ask("model", {"name": "x"}, {"quantities": {"x": "1"}, "laws": laws}),
                answer("model", None, {"point": {"x": "10"}}))


# ---------------------------------------------------------------- answers put together

def test_two_roots_are_not_intersected():
    q = ask("bound", {"name": "f", "root": {"var": "x"}}, world={"x": ["-2", "2"]})
    got = S.compete(q, [answer("bound", ["-2", "0"], standing="MEASURED"), answer("bound", ["0", "2"], standing="MEASURED")])
    assert len([r for _, r in got["records"] if r["verdict"] == "accepted"]) == 2 and got["intersection"] is None
    q = ask("bound", {"name": "x", "over": "range"}, world={"x": ["0", "1"]})
    cover = {"cover": {"leaf": {}}}
    got = S.compete(q, [answer("bound", ["-1", "1"], cover, "MEASURED"), answer("bound", ["0", "2"], cover, "MEASURED")])
    assert got["intersection"]["interval"] == ["0/1", "1/1"]


# ---------------------------------------------------------------- sentences

def test_sides_that_move_together_are_not_described_as_if_they_did_not():
    r = cm.compare("x + 1", "over", "x", values={"x": ("0", "10")})
    assert r.answer is True and r.known == "exactly"
    assert r.why == "For every value of x in its range, x + 1 is over x. The first less the second is 1."
    r = cm.compare("x", "over", "x + 1", values={"x": ("0", "10")})
    assert r.answer is False and r.why.startswith("For every value of x in its range, x is not over x + 1.")
    r = cm.compare("2*x", "over", "x", values={"x": ("-1", "10")})
    assert r.known == "not known" and "every value" not in r.why and "would settle" not in r.why
    r = cm.compare("a", "over", "b", values={"a": ("7", "10"), "b": ("5", "6")})
    assert r.why.startswith("Every value of a")


def test_the_difference_is_given_in_the_unit_shown():
    for unit in ("km", "cm", "m", "h", "min", "g", "kWh", "GBP", "GBP/kg", "km/h"):
        for step, less in (("1", "1"), ("2.5", "2.5")):
            r = cm.compare("x + %s %s" % (step, unit), "over", "x", values={"x": ("0", "10", unit)})
            assert r.why.endswith("The first less the second is %s %s." % (less, unit)), r.why
    r = cm.compare("x + 1 km", "over", "x", values={"x": ("0", "10", "m")})
    assert "is 1000 m." in r.why or "is 1 km." in r.why, r.why
    r = cm.compare("2*x", "over", "x", values={"x": ("-1", "10", "km")})
    assert "lies between -1 km and 10 km" in r.why, r.why


def test_an_end_that_was_only_enclosed_is_not_called_reached():
    root = "1.41421356237309504880168"                       # the square root of 2, rounded down
    for k in range(-60, 61):                                  # limits a hair below and above it
        limit = Fraction(root) + Fraction(k, 10 ** 17)
        r = cm.compare("sqrt(x)", "over", str(limit), values={"x": ("1", "2")})
        if limit * limit >= 2:
            assert r.answer is not True and "includes values" not in r.why, (k, r)
        else:
            assert r.answer is None, (k, r)
    assert "may cover less" in cm.evaluate("sqrt(x)", {"x": ("1", "2")}).why
    assert "includes values" in cm.compare("sqrt(x)", "over", "1.2", values={"x": ("1", "2")}).why
    assert "may cover less" not in cm.evaluate("sqrt(x)", {"x": ("1", "4")}).why


TIED = "10*x*(1-x) + (sqrt(8)/2)*(1-x) + sqrt(2)*x + 1e-30*x"          # the square root of 2 at both ends, all but


def test_where_an_extreme_lies_is_said_only_where_it_was_shown():
    r = cm.worst_case(TIED, {"x": ("0", "1")})
    assert r.known == "within" and r.where is None, r
    assert "could not tell which: x = 0 or x = 1" in r.why or "could not tell which: x = 1 or x = 0" in r.why, r.why
    assert "at" not in r.record["proposal"]["certificate_object"]
    r = cm.worst_case("sqrt(x)", {"x": ("2", "3")})
    assert r.known == "within" and r.where == {"x": 2} and r.why.endswith("at x = 2.")
    r = cm.worst_case("x*(1 - x)", {"x": ("0", "1")})                # the same at both ends, exactly: either is a place
    assert r.known == "exactly" and r.answer == 0 and r.where in ({"x": 0}, {"x": 1})


def test_a_servant_does_not_place_an_enclosed_extreme_where_it_likes():
    root = {"quantities": {"x": "1"}, "definitions": [{"name": "r", "unit": "1", "expr": ["sqrt", "x"]}]}
    q = ask("value", {"name": "r", "over": "max"}, root, world={"x": ["1", "2"]})
    refused(q, answer("value", ["1", "2"], {"at": {"x": "1"}}, "MEASURED"), "not shown to be where it lies")
    for at in ({"at": {"x": "2"}}, {}):
        assert S.check(q, answer("value", ["1", "2"], at, "MEASURED"))["verdict"] == "accepted"


def test_the_figures_given_for_a_broken_law_break_it():
    deep = {"quantities": {"x": "1"}, "definitions": [{"name": "f", "unit": "1", "expr": ["-", ["*", "x", ["-", "1", "x"]],
            ["sqrt", ["+", "2", ["*", "x", "1/1000000"]]]]}], "laws": [{"name": "up", "rel": [">=", "f", "0"]}]}
    o = S.check_outcome({"form": "check", "laws": deep, "world": {"x": ["0", "1"]}, "outcome": {"held": {}}})
    (fault,) = o["broken"]
    x = C.parse_q(fault["given"]["x"])
    assert float(x * (1 - x)) - float(2 + x / 10 ** 6) ** 0.5 < 0


def test_a_margin_the_question_allows_is_meant_of_every_answer():
    apart = {"quantities": {"x": "1"}, "laws": [{"name": "a", "rel": ["<=", "x", "0"]}, {"name": "b", "rel": [">=", "x", "1"]}]}
    none = answer("none", None, {"farkas": ["1", "1"]})
    cover = answer("none", None, {"cover": {"split": "x", "at": "1/2", "lo": {"leaf": {"refuted_by": "b"}},
                                            "hi": {"leaf": {"refuted_by": "a"}}}})
    near = answer("model", None, {"point": {"x": "1/2"}, "delta": "1/2"}, "MEASURED")
    for more, offered in (({}, none), ({"world": {"x": ["1/4", "3/4"]}}, cover),
                          ({"finite_world": {"x": ["0", "1/2", "1"]}}, answer("none", None))):
        strict, loose = ask("none", {"name": "x"}, apart, **more), ask("none", {"name": "x"}, apart, delta="1/2", **more)
        assert S.check(strict, offered)["verdict"] == "accepted"
        refused(strict, near)
        refused(loose, offered)
        assert S.check(loose, near)["verdict"] == "accepted"
        assert S.compete(loose, [offered, near])["taken"][0] is near
    tight = ask("none", {"name": "x"}, apart, delta="1/4")                # no point comes within a quarter of both
    assert S.check(tight, none)["verdict"] == "accepted"
    for delta, kind in ((None, "none"), ("1/4", "none"), ("1/2", "model")):
        q = ask("none", {"name": "x"}, apart, world={"x": ["-4", "4"]}, **({"delta": delta} if delta else {}))
        for servant in (servant_lp, servant_boxes):
            p = S.ask(servant, q)
            assert (p["kind"], S.check(q, p)["verdict"]) == (kind, "accepted"), (servant.NAME, delta, p)


def test_a_claimed_interval_is_an_interval():
    five = {"quantities": {"x": "1"}, "definitions": [{"name": "f", "unit": "1", "expr": "x"}]}

    def claim(c, **more):
        return S.check_outcome({"form": "check", "laws": five, "held": {"x": "5"}, "outcome": {"claims": {"f": c}}, **more})
    loose = {"tolerance": {"absolute": "5"}}
    for c in (["10", "0"], ["5"], ["4", "5", "6"], []):
        assert claim(c)["verdict"] == "refused" and claim(c, **loose)["verdict"] == "refused", c
    assert claim(["4", "6"])["verdict"] == "accepted" and claim(["6", "7"])["verdict"] == "refused"
    assert claim(["6", "7"], **loose)["verdict"] == "accepted" and claim("5")["verdict"] == "accepted"


def test_an_interval_is_not_described_as_the_values_taken():
    r = cm.evaluate("x*x", {"x": ("-1", "1")})
    assert r.interval == (-1, 1) and "may cover less" in r.why
    assert "may cover less" not in cm.evaluate("x + 1", {"x": ("-1", "1")}).why
    r = cm.compare("x*x", "at least", "0", values={"x": ("-1", "1")})
    assert r.known == "not known" and "may be wider" in r.why and "includes values" not in r.why


def test_what_a_sentence_says_of_every_pair_is_so():
    """Two sides in one uncertain name, sampled: a sentence about every value of each side is used only where it holds."""
    rnd = random.Random(16)
    seen = 0
    for _ in range(400):
        lo = rnd.randint(-5, 5)
        hi = lo + rnd.randint(1, 5)
        second = rnd.choice("xy")                     # the two sides move together, or apart
        sides = ["%d*%s + %d" % (rnd.randint(-3, 3), v, rnd.randint(-9, 9)) for v in ("x", second)]
        rel = rnd.choice(("over", "under", "at least", "at most", "equal to", "not equal to"))
        r = cm.compare(sides[0], rel, sides[1], values={v: (str(lo), str(hi)) for v in "xy"})
        pts = [Fraction(lo) + Fraction(hi - lo, 8) * k for k in range(9)]
        val = [[eval(s, {"x": p, "y": p}) for p in pts] for s in sides]
        holds = {"over": lambda a, b: a > b, "under": lambda a, b: a < b, "at least": lambda a, b: a >= b,
                 "at most": lambda a, b: a <= b, "equal to": lambda a, b: a == b, "not equal to": lambda a, b: a != b}[rel]
        pairs = list(zip(*val)) if second == "x" else [(a, b) for a in val[0] for b in val[1]]
        if r.known == "exactly":
            assert all(holds(a, b) is r.answer for a, b in pairs), (sides, rel, r)
        if r.why.startswith(("Every", "No ")):
            seen += 1
            assert all(holds(a, b) is r.answer for a in val[0] for b in val[1]), (sides, rel, r)
    assert seen > 20


# ---------------------------------------------------------------- damaged questions and proposals

JUNK = (None, 7, -1, 0.5, True, "", "x", "1/0", "2/4", [], [[]], ["1"], {}, {"x": None}, {"x": "q"}, {"at": 3},
        {"cover": 5}, {"cover": {"split": "x"}}, {"points": 4}, {"points": ["0", "x"]}, {"farkas": 2}, {"box": 1})


def damaged(rnd, thing, depth=0):
    """A copy with one part replaced by junk, dropped or given a name it should not have."""
    thing = copy.deepcopy(thing)
    if isinstance(thing, dict) and thing and (depth == 0 or rnd.random() < 0.7):
        k = rnd.choice(sorted(thing))
        how = rnd.random()
        if how < 0.15:
            del thing[k]
        elif how < 0.6 or not isinstance(thing[k], (dict, list)):
            thing[k] = copy.deepcopy(rnd.choice(JUNK))
        else:
            thing[k] = damaged(rnd, thing[k], depth + 1)
        return thing
    if isinstance(thing, list) and thing and rnd.random() < 0.7:
        i = rnd.randrange(len(thing))
        thing[i] = damaged(rnd, thing[i], depth + 1)
        return thing
    return copy.deepcopy(rnd.choice(JUNK))


def sound():
    box = {"x": ["0", "2"]}
    qs = [ask("value", {"name": "f"}, held={"x": "3"}), ask("value", {"name": "x", "over": "max"}, world=box),
          ask("bound", {"name": "f", "over": "range"}, world=box, would_settle={"width": "1", "max_leaves": 8}),
          ask("bound", {"name": "f", "root": {"var": "x"}}, world=box),
          ask("bound", {"name": "f", "integral": {"var": "x"}}, world=box, would_settle={"pieces": 8}),
          ask("value", {"name": "x", "optimum": "max", "vars": ["x"]}, world=box), ask("model", {"name": "x"})]
    ps = [answer("value", "8"), answer("value", "2", {"at": {"x": "2"}}), S.ask(servant_numerics, qs[2]),
          S.ask(servant_numerics, qs[3]), S.ask(servant_numerics, qs[4]), S.ask(servant_lp, qs[5]),
          answer("model", None, {"point": {"x": "1"}})]
    for q, p in zip(qs, ps):
        assert S.check(q, p)["verdict"] == "accepted", (q, p)
    return list(zip(qs, ps))


def test_a_damaged_proposal_never_raises_and_never_changes_the_answer():
    rnd = random.Random(2)
    pairs, refusals = sound(), 0
    for _ in range(4000):
        q, p = rnd.choice(pairs)
        o = S.check(q, damaged(rnd, p))
        assert o["verdict"] in ("accepted", "refused", "undecided", "report")
        refusals += o["verdict"] == "refused"
        if o["verdict"] == "accepted" and isinstance(o["bound"], str):
            assert o["bound"] == S.check(q, p)["bound"]
    assert refusals > 1500


def test_odd_questions_and_odd_servants_are_refused():
    refused(ask("value", {"name": "x", "over": "min"}, world={"x": [["/", "1", "0"], "2"]}), answer("value", "1"), "bound")
    refused(ask("value", {"name": "x", "over": "min"}, world={"x": ["1", ["sqrt", "2"]]}), answer("value", "1"), "bound")
    refused(ask("model", {"name": "x"}), answer("model", None, {"box": {"x": ["2", "1"]}}, "MEASURED"), "empty interval")
    assert S.check_outcome(ask("value", {"name": "x"}, held={"x": "1"}))["verdict"] == "refused"
    q = ask("value", {"name": "x"}, held={"x": "1"})
    for servant in (lambda q: None, lambda q: 7, lambda q: [], lambda q: 1 / 0, None, 3):
        p = S.ask(servant, q)
        assert p["kind"] == "failed" and S.check(q, p)["verdict"] == "report"
    for junk in JUNK:
        for o in (S.check(junk, junk), S.check(q, junk), S.check_outcome(junk)):
            assert S.binding_record(1, junk, junk, o)["fact_kind"] in ("refused", "report")
        assert S.validate_link(junk) is None or "fault" in S.validate_link(junk)


def test_the_functions_do_not_raise_on_junk():
    rnd = random.Random(4)
    junk = JUNK + ("x + 1", "5 kg", "x <", ["x <= 1"], ("1", "2"), ("2", "1", "kg"), ("a", "b"), object(), [None], {1: "2"},
                   {"x": ("2", "1")}, {"x": ("0", "1")}, ["+", [], "x"], [["+"], "x"], [{}], "over", "max")
    for name, most in (("evaluate", 3), ("compare", 4), ("maximise", 3), ("minimise", 3), ("impossible", 2),
                       ("worst_case", 5), ("check_optimum", 6), ("check_impossible", 3)):
        least = {"compare": 3, "check_optimum": 4}.get(name, 1 if name in ("evaluate", "impossible") else 2)
        for _ in range(600):
            r = getattr(cm, name)(*[rnd.choice(junk) for _ in range(rnd.randint(least, most))])
            assert r.known in ("exactly", "within", "not known", "refused") and r.why.endswith("."), (name, r)


def test_a_damaged_question_never_raises():
    rnd = random.Random(3)
    for _ in range(4000):
        q, p = rnd.choice(sound_pairs)
        assert S.check(damaged(rnd, q), p)["verdict"] in ("accepted", "refused", "undecided", "report")
    for _ in range(500):
        q = {"form": "check", "laws": BUDGET, "held": {"budget": "10"}, "world": {"price": ["1", "3"]},
             "outcome": {"held": {"spent": "3"}, "claims": {}, "proposer": "p"}}
        assert S.check_outcome(damaged(rnd, q))["verdict"] in ("accepted", "refused", "undecided")


sound_pairs = sound()
