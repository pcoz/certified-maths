"""The unit table, the declared equation form, and the contract: schema, refusals, the yes/none
asymmetry, competition, the binding record."""
import copy

import pytest

from certified_maths import certify as C, servants as S, servant_boxes, servant_lp

LIN = {"quantities": {"x": "m", "y": "m", "L": "m"},
       "laws": [{"name": "sum", "rel": ["<=", ["+", "x", "y"], "L"]},
                {"name": "xpos", "rel": [">=", "x", "0"]},
                {"name": "ypos", "rel": [">=", "y", "0"]},
                {"name": "far", "rel": [">=", ["-", "x", "y"], ["*", "2", "L"]]}],
       "definitions": [{"name": "obj", "unit": "m", "expr": ["+", ["*", "3", "x"], "y"]}]}


def test_unit_factors_are_exact():
    assert C.unit("Wh") == (3600, C.unit("J")[1])
    assert C.unit("km/h")[0] == C.Fraction(5, 18)
    assert C.unit("W*s^3/m^3")[1] == (-1, 1, 0, 0, 0, 0, 0)
    assert C.unit("mAh")[0] == C.Fraction(18, 5)
    with pytest.raises(C.Refused):
        C.unit("furlong")


def test_planted_unit_mismatch_refused_naming_the_law():
    d = {"quantities": {"E": "Wh", "t": "s"}, "laws": [{"name": "mixed", "rel": [">=", "E", "t"]}]}
    with pytest.raises(C.Refused) as ex:
        C.compile_decl(d)
    assert ex.value.law == "mixed" and "unit mismatch" in ex.value.detail
    d2 = {"quantities": {"E": "Wh", "P": "W"}, "definitions": [{"name": "bad", "unit": "Wh", "expr": ["+", "E", "P"]}]}
    with pytest.raises(C.Refused) as ex:
        C.compile_decl(d2)
    assert ex.value.law == "bad"
    d3 = {"quantities": {"E": "Wh", "P": "W"}, "definitions": [{"name": "t", "unit": "s", "expr": ["/", "E", "P"]}]}
    assert C.compile_decl(d3)                           # Wh / W is a time: accepted
    assert C.value_of(d3, "t", {"E": "1", "P": "1"}) == 3600


def test_planted_dimensioned_exponent_refused():
    d = {"quantities": {"v": "m/s", "d": "m"}, "definitions": [{"name": "p", "unit": "1", "expr": ["pow", "v", "d"]}]}
    with pytest.raises(C.Refused) as ex:
        C.compile_decl(d)
    assert "exponent" in ex.value.detail and ex.value.law == "p"
    d = {"quantities": {"v": "1"}, "definitions": [{"name": "p", "unit": "1", "expr": ["pow", "v", "1/2"]}]}
    with pytest.raises(C.Refused):
        C.compile_decl(d)


def test_function_outside_the_admitted_set_refused():
    d = {"quantities": {"x": "1"}, "definitions": [{"name": "e", "unit": "1", "expr": ["exp", "x"]}]}
    with pytest.raises(C.Refused) as ex:
        C.compile_decl(d)
    assert "admitted" in ex.value.detail


def test_rationals_travel_as_strings():
    assert C.q2s(C.Fraction(6, 4)) == "3/2" and C.q2s(3) == "3/1"
    for bad in (0.5, "0.5", "4/6", "1/0"):
        with pytest.raises(C.Refused):
            C.parse_q(bad)


def _q(**kw):
    q = {"form": "value", "unknowns": [{"name": "obj", "optimum": "max", "vars": ["x", "y"]}],
         "held": {"L": "10"}, "laws": LIN, "constraints": ["sum", "xpos", "ypos"]}
    q.update(kw)
    return q


def test_question_reusing_question_for_the_form_is_refused():
    q = _q()
    q["question"] = q.pop("form")
    r = S.check(q, {"servant": "s", "version": "1", "kind": "value", "claim": "30/1", "claimed_standing": "EXACT"})
    assert r["verdict"] == "refused" and r["request"]["why"]["step"] == "form"


def test_proposal_claiming_undecided_refused_and_extra_fields_ignored():
    q = _q()
    p = servant_lp.propose(q)
    bad = {**p, "claimed_standing": "UNDECIDED"}
    assert S.check(q, bad)["verdict"] == "refused"
    planted = {**p, "answer": "999/1", "verdict": "accepted", "said": "trust me"}
    r = S.check(q, planted)
    assert r["verdict"] == "accepted" and r["bound"] == "30/1"
    assert set(r["ignored"]) >= {"answer", "verdict", "said"}
    assert S.check(q, {**p, "claim": 30.0})["verdict"] == "refused"           # a float binds nothing


def test_lp_value_and_planted_wrong_dual():
    q = _q()
    p = servant_lp.propose(q)
    r = S.check(q, p)
    assert r["verdict"] == "accepted" and r["earned"] == "EXACT" and r["bound"] == "30/1"
    y = list(p["certificate_object"]["y"])
    y[0] = C.q2s(C.parse_q(y[0]) + 1)
    r = S.check(q, {**p, "certificate_object": {**p["certificate_object"], "y": y}})
    assert r["verdict"] == "refused" and r["request"]["why"]["step"] in ("A^T y = c", "b^T y = c^T x")
    r = S.check(q, {**p, "claim": "31/1"})
    assert r["verdict"] == "refused"


def test_linear_none_by_farkas_and_none_without_certificate_is_report():
    q = {"form": "none", "unknowns": [{"name": "x"}, {"name": "y"}], "held": {"L": "10"}, "laws": LIN,
         "constraints": ["sum", "xpos", "ypos", "far"]}
    p = servant_lp.propose(q)
    assert p["kind"] == "none"
    r = S.check(q, p)
    assert r["verdict"] == "accepted" and r["earned"] == "EXACT" and r["bound"] == "none"
    bare = {**p, "certificate_object": None}
    r = S.check(q, bare)
    assert r["verdict"] == "report" and r["earned"] is None and "certificate of absence" in r["request"]["would_settle"]
    # agreement among unchecked nones promotes nothing
    c = S.compete(q, [dict(bare, servant="a"), dict(bare, servant="b"), dict(bare, servant="c")])
    assert c["taken"] is None and all(rr["verdict"] == "report" for _, rr in c["records"])


def test_core_exhaustion_on_a_finite_world():
    q = {"form": "none", "unknowns": [{"name": "x"}, {"name": "y"}], "held": {"L": "10"}, "laws": LIN,
         "constraints": ["sum", "far"], "finite_world": {"x": [str(i) for i in range(0, 11)], "y": [str(i) for i in range(-10, 11)]}}
    bare = {"servant": "s", "version": "1", "kind": "none", "claimed_standing": "EXACT"}
    r = S.check(q, bare)
    assert r["verdict"] == "refused"                                       # x=10, y=-10 is a model
    q["constraints"] = ["sum", "xpos", "ypos", "far"]
    assert S.check(q, bare)["verdict"] == "accepted"


def test_timed_out_and_proof_are_reports():
    q = _q()
    assert S.check(q, {"servant": "s", "version": "1", "kind": "timed_out"})["verdict"] == "report"
    r = S.check(q, {"servant": "s", "version": "1", "kind": "proof", "claimed_standing": "EXACT", "claim": None})
    assert r["verdict"] == "report" and "no check" in r["request"]["why"]


def test_binding_record_and_link_format():
    q = _q(line="q1")
    p = S.ask(servant_lp, q)
    o = S.check(q, p)
    link = S.binding_record(7, q, p, o, on=[3, 5])
    assert S.validate_link(link) is None
    assert link["certificate"] == "EXACT" and link["source"]["earned"] == "EXACT"
    assert link["source"]["claimed"] == "EXACT" and link["source"]["checked_by"].startswith("core@")
    assert link["bound"] == {"obj": "30/1"} and link["witness"] == p["certificate_object"]
    assert "seconds" in link["source"]["cost"]
    no_src = {k: v for k, v in link.items() if k != "source"}
    assert S.validate_link(no_src).startswith("format fault")
    rep = S.binding_record(8, q, {"servant": "s", "version": "1", "kind": "timed_out"},
                           S.check(q, {"servant": "s", "version": "1", "kind": "timed_out"}))
    assert rep["certificate"] == "UNDECIDED" and rep["bound"] is None and rep["source"]["earned"] is None
    assert rep["fact_kind"] == "report" and S.validate_link(rep) is None


def test_a_crashing_servant_is_failed_and_binds_nothing():
    def boom(q):
        raise RuntimeError("bad")
    p = S.ask(boom, _q())
    assert p["kind"] == "failed"
    assert S.check(_q(), p)["verdict"] == "report"


def test_competition_keeps_intersection_and_names_both():
    sq = {"quantities": {"x": "1"}, "definitions": [{"name": "f", "unit": "1", "expr": ["pow", "x", 2]}]}
    q = {"form": "bound", "unknowns": [{"name": "f", "over": "range"}], "held": {}, "laws": sq,
         "world": {"x": ["0", "1"]}}
    cov = {"split": "x", "at": "1/2", "lo": {"leaf": {}}, "hi": {"leaf": {}}}
    a = {"servant": "a", "version": "1", "kind": "bound", "claim": ["-1/1", "2/1"], "claimed_standing": "MEASURED",
         "certificate_object": {"cover": cov}}
    b = {**a, "servant": "b", "claim": ["-1/2", "3/1"]}
    c = S.compete(q, [a, b])
    assert c["taken"][0]["servant"] == "a" and c["intersection"] == {"interval": ["-1/2", "2/1"], "from": ["a", "b"]}
