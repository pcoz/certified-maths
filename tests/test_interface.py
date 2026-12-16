"""The interface of plain functions.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

The generated questions are compared with the checks of the core, called directly on the same question.
The hand-written tables are in interface_tables.py.  A test that calls HiGHS is skipped, with its reason, when
highspy is not installed.
"""
import ast
import functools
import importlib
import importlib.util
import json
import math
import os
import pathlib
import random
import re
import subprocess
import sys
from fractions import Fraction

import pytest

import certified_maths as CM
from certified_maths import certify as C, linear as L, servant_highs, servant_lp, text as T
import interface_tables as TAB
import lp_problems as LPP

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = ROOT / "certified_maths"
Q = Fraction
SEED = 20261214
HAVE_HIGHS = importlib.util.find_spec("highspy") is not None
needs_highs = pytest.mark.skipif(not HAVE_HIGHS, reason="HiGHS is not installed (pip install highspy); "
                                                         "the interface's use of it cannot be tested without it")
KNOWN = {"EXACT": "exactly", "MEASURED": "within", "UNDECIDED": "not known", None: "refused"}
N = 300


def _t(q):
    """A rational as text the parser reads: a whole number, or a fraction in brackets."""
    q = Q(q)
    if q.denominator == 1:
        return "(%d)" % q.numerator if q < 0 else "%d" % q.numerator
    return "(%d/%d)" % (q.numerator, q.denominator)


def _s(q):
    return C.q2s(Q(q))


def _lin_text(coef, names):
    return " + ".join("%s*%s" % (_t(a), v) for a, v in zip(coef, names))


# ---------------------------------------------------------------- the name

def test_certify_names_no_package():
    tree = ast.parse((PKG / "certify.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module in ("__future__", "fractions")
        elif isinstance(node, ast.Import):
            assert all(a.name in sys.stdlib_module_names for a in node.names)


# ---------------------------------------------------------------- each function against the layer below

def _rand_q(rnd, lo=-20, hi=20, frac=True):
    if frac and rnd.random() < 0.5:
        return Q(rnd.randint(lo * 6, hi * 6), rnd.randint(2, 6))
    return Q(rnd.randint(lo, hi))


def _gen_expr(rnd, depth, names):
    """(structured form for the core, text for the interface)."""
    if depth == 0 or rnd.random() < 0.25:
        if rnd.random() < 0.5:
            v = rnd.choice(names)
            return v, v
        q = _rand_q(rnd)
        return _s(q), _t(q)
    op = rnd.choice("+-*/")
    a, ta = _gen_expr(rnd, depth - 1, names)
    b, tb = _gen_expr(rnd, depth - 1, names)
    return [op, a, b], "(%s %s %s)" % (ta, op, tb)


@functools.lru_cache(maxsize=None)
def _gen_evaluate():
    rnd = random.Random(SEED + 31)
    out = []
    for i in range(N):
        names = ["a", "b", "c"]
        e, te = _gen_expr(rnd, rnd.randint(1, 4), names)
        if i % 5 == 4:
            e, te = ["sqrt", ["abs", e]], "sqrt(abs(%s))" % te
        held = {n: _s(_rand_q(rnd)) for n in names}
        r = CM.evaluate(te, {n: v for n, v in held.items()})
        decl = {"quantities": {n: "1" for n in names}}
        try:
            v = C.value_of(decl, e, held)
            ref = C.check_value(decl, e, held, _s(v))
        except C.Domain:
            v, ref = None, {"standing": None, "verdict": "refused"}
        except C.NotRational:
            v, ref = None, C.check_value(decl, e, held, "0")
        out.append((te, held, e, v, ref, r))
    return out


def test_evaluate_agrees_with_the_checks():
    seen = {"exactly": 0, "within": 0, "refused": 0}
    for te, held, e, v, ref, r in _gen_evaluate():
        decl = {"quantities": {n: "1" for n in held}}
        if ref["verdict"] == "undecided":
            assert r.known == "within", (te, r)
            lo, hi = r.interval
            chk = C.check_bound(decl, e, held, {}, [_s(lo), _s(hi)], {"pieces": [{"box": {}}]})
            assert chk["verdict"] == "accepted" and chk["standing"] == "MEASURED", (te, chk)
        else:
            assert r.known == KNOWN[ref["standing"]], (te, r, ref)
            if ref["standing"] == "EXACT":
                assert r.answer == v and r.answer == C.parse_q(ref["bound"]), (te, r)
            else:
                assert r.answer is None
        seen[r.known] += 1
    assert seen["exactly"] > 150 and seen["within"] > 20


def _units():
    return [("kg", "SI"), ("g", "SI"), ("km", "SI"), ("m", "SI"), ("h", "SI"), ("min", "SI"),
            ("GBP", "label"), ("USD", "label"), (None, "none")]


_RELS = {"over": ">", "under": "<", "at least": ">=", "at most": "<=", "equal to": "==",
         ">": ">", "<": "<", ">=": ">=", "<=": "<=", "=": "==", "==": "=="}


def _side(rnd):
    unit, kind = rnd.choice(_units())
    if rnd.random() < 0.3:
        a, b = sorted([_rand_q(rnd, -30, 30), _rand_q(rnd, -30, 30)])
        tup = (_s(a), _s(b)) if unit is None else (_s(a), _s(b), unit)
        return tup, (a, b), unit, kind, False
    v = _rand_q(rnd, -30, 30)
    txt = _t(v).strip("()") if unit is None else "%s %s" % (_t(v).strip("()"), unit)
    return txt, (v, v), unit, kind, True


def _si(unit):
    return C.unit(unit) if unit else (Q(1), (0,) * 7)


def _ref_compare(ls, rs, rel):
    (_, (llo, lhi), lu, lk, lpt), (_, (rlo, rhi), ru, rk, rpt) = ls, rs
    zero_l = lpt and lu is None and llo == 0
    zero_r = rpt and ru is None and rlo == 0
    if not (zero_l or zero_r):
        if (lk == "label" or rk == "label") and lu != ru:
            return "refused", None
        if lk != "label" and rk != "label" and _si(lu)[1] != _si(ru)[1]:
            return "refused", None
    fl = _si(lu)[0] if lk == "SI" else Q(1)
    fr = _si(ru)[0] if rk == "SI" else Q(1)
    lo, hi = llo * fl - rhi * fr, lhi * fl - rlo * fr
    bound = [_s(lo), _s(hi)] if lo != hi else _s(lo)

    def one(op):
        d = C.decide_threshold(bound, "0", op)
        return None if d["verdict"] == "undecided" else d["holds"]
    if rel == "==":
        a, b = one(">="), one("<=")
        got = False if (a is False or b is False) else (True if (a and b) else None)
    else:
        got = one(rel)
    return ("not known", None) if got is None else ("exactly", got)


@functools.lru_cache(maxsize=None)
def _gen_compare():
    rnd = random.Random(SEED + 32)
    out = []
    for i in range(N):
        ls, rs = _side(rnd), _side(rnd)
        if i % 3 == 0:                     # a third with the same unit on both sides
            rs = _side(rnd)
            while rs[2] != ls[2]:
                rs = _side(rnd)
        word = rnd.choice(sorted(_RELS))
        r = CM.compare(ls[0], word, rs[0])
        out.append((ls, rs, word, _ref_compare(ls, rs, _RELS[word]), r))
    return out


def test_compare_agrees_with_the_checks():
    seen = {"exactly": 0, "not known": 0, "refused": 0}
    for ls, rs, word, (known, answer), r in _gen_compare():
        assert r.known == known, (ls[0], word, rs[0], r)
        if known == "exactly":
            assert r.answer is answer, (ls[0], word, rs[0], r)
        else:
            assert r.answer is None
        seen[known] += 1
    assert all(v >= 10 for v in seen.values()), seen


def _lp_case(rnd, i):
    """(kind, A, b, c, texts of the constraints, rows used by the reference)."""
    n = 2 + i % 3
    names = ["x%d" % (j + 1) for j in range(n)]
    pick = i % 10
    if pick < 6:
        A, b, c, _ = LPP.small_solvable(rnd, n, frac=i % 2 == 1)
    elif pick < 8:
        A, b, _ = LPP.impossible(rnd, n, rnd.randint(2, n + 1), rnd.randint(0, 2), frac=i % 2 == 1)
        c = [LPP.entry(rnd) for _ in range(n)]
    else:
        A, b, c = LPP.unbounded(rnd, n, n + 2)
    texts, rows, rb = [], [], []
    for k, (row, bi) in enumerate(zip(A, b)):
        style = rnd.random()
        if style < 0.2:                    # written the other way round
            texts.append("%s >= %s" % (_lin_text([-a for a in row], names), _t(-bi)))
            rows.append(list(row)); rb.append(bi)
        elif style < 0.3:                  # an equality: two rows for the reference
            texts.append("%s = %s" % (_lin_text(row, names), _t(bi)))
            rows += [list(row), [-a for a in row]]; rb += [bi, -bi]
        else:
            texts.append("%s <= %s" % (_lin_text(row, names), _t(bi)))
            rows.append(list(row)); rb.append(bi)
    return names, c, texts, rows, rb


def _ref_lp(rows, rb, c):
    res = servant_lp.solve(rows, rb, c)
    if res[0] == "optimal":
        chk = C.check_lp_optimum([[_s(a) for a in r] for r in rows], [_s(v) for v in rb], [_s(v) for v in c],
                                 [_s(v) for v in res[1]], [_s(v) for v in res[2]])
        return res, chk
    if res[0] == "infeasible":
        return res, C.check_farkas([[_s(a) for a in r] for r in rows], [_s(v) for v in rb], [_s(v) for v in res[1]])
    return res, None


@functools.lru_cache(maxsize=None)
def _gen_optimise(sense):
    rnd = random.Random(SEED + (33 if sense == "max" else 34))
    out = []
    for i in range(N):
        names, c, texts, rows, rb = _lp_case(rnd, i)
        obj = _lin_text(c, names)
        fn = CM.maximise if sense == "max" else CM.minimise
        r = fn(obj, texts, solver="own")
        ref = _ref_lp(rows, rb, c if sense == "max" else [-v for v in c])
        out.append((names, obj, texts, ref, r))
    return out


@pytest.mark.parametrize("sense", ["max", "min"])
def test_maximise_and_minimise_agree_with_the_checks(sense):
    seen = {"optimal": 0, "infeasible": 0, "unbounded": 0}
    for names, obj, texts, (res, chk), r in _gen_optimise(sense):
        seen[res[0]] += 1
        if res[0] == "optimal":
            assert chk["standing"] == "EXACT"
            value = C.parse_q(chk["bound"]) * (1 if sense == "max" else -1)
            assert r.known == "exactly" and r.answer == value, (obj, texts, r)
            assert r.where == dict(zip(names, res[1])), (obj, texts, r)
            assert r.record["solver"] == "own"
        elif res[0] == "infeasible":
            assert chk["standing"] == "EXACT"
            assert r.known == "exactly" and r.answer is None and "multipliers" in r.evidence, (texts, r)
        else:
            assert r.known == "not known" and r.answer is None, (texts, r)
    assert all(v >= 30 for v in seen.values()), seen


@functools.lru_cache(maxsize=None)
def _gen_impossible():
    rnd = random.Random(SEED + 35)
    out = []
    for i in range(N):
        names, c, texts, rows, rb = _lp_case(rnd, i)
        r = CM.impossible(texts, solver="own")
        res = servant_lp.solve(rows, rb, [0] * len(names))
        if res[0] == "infeasible":
            chk = C.check_farkas([[_s(a) for a in row] for row in rows], [_s(v) for v in rb], [_s(v) for v in res[1]])
        else:
            decl = {"quantities": {v: "1" for v in names},
                    "laws": [{"name": "r%d" % k, "rel": ["<=", ["+"] + [["*", _s(a), v] for a, v in zip(row, names)]
                                                         if len(names) > 1 else ["*", _s(row[0]), names[0]], _s(bi)]}
                             for k, (row, bi) in enumerate(zip(rows, rb))]}
            chk = C.check_model(decl, None, {}, point={v: _s(x) for v, x in zip(names, res[1])})
        out.append((names, texts, res, chk, r))
    return out


def test_impossible_agrees_with_the_checks():
    seen = {"infeasible": 0, "optimal": 0}
    for names, texts, res, chk, r in _gen_impossible():
        assert chk["standing"] == "EXACT"
        seen[res[0]] += 1
        assert r.known == "exactly", (texts, r)
        if res[0] == "infeasible":
            assert r.answer is True
            assert r.evidence["multipliers"] is not None
        else:
            assert r.answer is False and r.where == dict(zip(names, res[1])), (texts, r)
    assert all(v >= 50 for v in seen.values()), seen


def _gen_box_expr(rnd, names):
    """A target of one of several shapes over a box, as (structured form, text, world)."""
    shape = rnd.choice(["linear", "product", "square", "reciprocal", "root", "mixed", "hump"])
    a, b, c = (_rand_q(rnd, -9, 9) for _ in range(3))
    x, y = names[0], names[1]
    world = {}
    for v in names:
        lo = _rand_q(rnd, -10, 10)
        world[v] = (lo, lo + abs(_rand_q(rnd, 1, 10)))
    if shape == "hump":                     # the top of x*(c - x) lies inside the range of x
        half = abs(_rand_q(rnd, 1, 5))
        world[x] = (c / 2 - half, c / 2 + half)
    if shape in ("reciprocal", "root"):
        world[x] = (abs(world[x][0]) + 1, abs(world[x][0]) + 1 + abs(world[x][1] - world[x][0]))
    if shape == "linear":
        e, t = ["+", ["+", ["*", _s(a), x], ["*", _s(b), y]], _s(c)], "%s*%s + %s*%s + %s" % (_t(a), x, _t(b), y, _t(c))
    elif shape == "product":
        e, t = ["*", _s(a), ["*", x, y]], "%s*(%s*%s)" % (_t(a), x, y)
    elif shape == "square":
        e, t = ["+", ["*", _s(a), ["pow", x, 2]], ["*", _s(b), x]], "%s*%s^2 + %s*%s" % (_t(a), x, _t(b), x)
    elif shape == "reciprocal":
        e, t = ["+", ["/", _s(a), x], y], "%s/%s + %s" % (_t(a), x, y)
    elif shape == "root":
        e, t = ["+", ["sqrt", x], ["*", _s(b), y]], "sqrt(%s) + %s*%s" % (x, _t(b), y)
    elif shape == "mixed":
        e, t = ["-", ["*", x, ["-", _s(c), x]], ["*", _s(b), y]], "%s*(%s - %s) - %s*%s" % (x, _t(c), x, _t(b), y)
    else:
        e, t = ["*", x, ["-", _s(c), x]], "%s*(%s - %s)" % (x, _t(c), x)
    return e, t, world


@functools.lru_cache(maxsize=None)
def _gen_worst():
    rnd = random.Random(SEED + 36)
    out = []
    for i in range(N):
        names = ["u", "w"]
        e, t, world = _gen_box_expr(rnd, names)
        sense = rnd.choice(["least", "greatest"])
        ranges = {v: (_s(lo), _s(hi)) for v, (lo, hi) in world.items()}
        r = CM.worst_case(t, ranges, sense=sense)
        decl = {"quantities": {v: "1" for v in names}}
        ref = C.extremum(decl, e, {}, {v: list(p) for v, p in ranges.items()}, "min" if sense == "least" else "max")
        out.append((t, ranges, sense, ref, r))
    return out


def test_worst_case_agrees_with_the_checks():
    seen = {}
    for t, ranges, sense, ref, r in _gen_worst():
        assert r.known == KNOWN[ref["standing"]], (t, ranges, sense, r, ref)
        if ref["standing"] == "EXACT":
            assert r.answer == C.parse_q(ref["bound"]), (t, r, ref)
            assert r.where == {k: C.parse_q(v) for k, v in ref["detail"]["argmin"].items()}
        elif ref["standing"] == "MEASURED":
            assert r.interval == tuple(Q(x) for x in ref["bound"]), (t, r, ref)
        seen[r.known] = seen.get(r.known, 0) + 1
    assert seen.get("exactly", 0) > 100 and seen.get("within", 0) > 10 and seen.get("not known", 0) > 10, seen


@functools.lru_cache(maxsize=None)
def _gen_checks():
    rnd = random.Random(SEED + 37)
    opt, imp = [], []
    while len(opt) < N:
        i = len(opt)
        n = 2 + i % 3
        names = ["x%d" % (j + 1) for j in range(n)]
        A, b, c, _ = LPP.small_solvable(rnd, n, frac=i % 2 == 1)
        res = servant_lp.solve(A, b, c)
        texts = ["%s <= %s" % (_lin_text(row, names), _t(bi)) for row, bi in zip(A, b)]
        point = {v: _s(x) for v, x in zip(names, res[1])}
        r = CM.check_optimum(_lin_text(c, names), texts, point, [_s(v) for v in res[2]])
        ref = C.check_lp_optimum(LPP.as_strings(A), LPP.vec_strings(b), LPP.vec_strings(c),
                                 LPP.vec_strings(res[1]), LPP.vec_strings(res[2]))
        opt.append((texts, ref, r))
    while len(imp) < N:
        i = len(imp)
        n = 2 + i % 4
        names = ["x%d" % (j + 1) for j in range(n)]
        A, b, y = LPP.impossible(rnd, n, rnd.randint(2, n + 1), rnd.randint(0, 3), frac=i % 2 == 1)
        texts = ["%s <= %s" % (_lin_text(row, names), _t(bi)) for row, bi in zip(A, b)]
        r = CM.check_impossible(texts, [_s(v) for v in y])
        ref = C.check_farkas(LPP.as_strings(A), LPP.vec_strings(b), LPP.vec_strings(y))
        imp.append((texts, ref, r))
    return opt, imp


def test_check_optimum_and_check_impossible_agree_with_the_checks():
    opt, imp = _gen_checks()
    for texts, ref, r in opt + imp:
        assert ref["standing"] == "EXACT"
        assert r.known == "exactly" and r.answer is True, (texts, r)


# ---------------------------------------------------------------- text forms

@pytest.mark.parametrize("kind,text,form", TAB.TEXT_FORMS, ids=[t for _, t, _ in TAB.TEXT_FORMS])
def test_each_text_parses_to_the_hands_form(kind, text, form):
    got = T.parse_expression(text) if kind == "e" else T.parse_constraints(text)
    assert got == form


def test_the_tables_have_their_sizes():
    assert len(TAB.TEXT_FORMS) == 86 and len(TAB.MALFORMED) == 48 and len(TAB.SENTENCES) >= 20


@functools.lru_cache(maxsize=None)
def _gen_refusals():
    out = []
    for kind, text, pos, phrase in TAB.MALFORMED:
        r = CM.evaluate(text) if kind == "e" else CM.impossible([text], solver="own")
        out.append((kind, text, pos, phrase, r))
    for v in (0.1, -2.5):
        out.append(("e", v, None, "floating-point", CM.evaluate(v)))
        out.append(("e", v, None, "floating-point", CM.evaluate("x + 1", {"x": v})))
        out.append(("e", v, None, "floating-point", CM.compare(v, "over", "1")))
    return out


@pytest.mark.parametrize("kind,text,pos,phrase", TAB.MALFORMED, ids=[t or "empty" for _, t, _, _ in TAB.MALFORMED])
def test_each_malformed_text_is_refused_with_its_fault_and_position(kind, text, pos, phrase):
    with pytest.raises(T.TextError) as got:
        T.parse_expression(text) if kind == "e" else T.parse_constraints(text)
    err = got.value
    assert err.position == pos, str(err)
    assert ("position %d" % pos) in str(err) and phrase in str(err), str(err)
    assert str(err).endswith(".")


def test_the_interface_refuses_each_malformed_text_with_the_parsers_sentence():
    for kind, text, pos, phrase, r in _gen_refusals():
        assert r.known == "refused" and r.answer is None, (text, r)
        assert phrase in r.why, (text, r.why)
        if pos is not None:
            assert ("position %d" % pos) in r.why


def test_a_float_is_refused():
    for v in (0.1, 1.0, -2.5):
        with pytest.raises(T.TextError) as got:
            T.parse_expression(v)
        assert "floating-point" in str(got.value)
    r = CM.maximise("x", ["x <= 0.5"], solver="own")
    assert r.known == "exactly" and r.answer == Q(1, 2)
    r = CM.worst_case("x", {"x": (0.5, "1")})
    assert r.known == "refused" and "floating-point" in r.why


def test_a_structured_form_written_as_text_reads_back_to_the_same_form():
    rnd = random.Random(SEED + 4)
    for i in range(2000):
        form, _ = _gen_expr(rnd, 1 + i % 4, ["a", "b", "c"])
        if i % 3 == 0:
            form = ["/", "a", ["pow", form, 2]] if i % 2 else ["/", form, "3/4"]
        values = {n: Q(rnd.randint(1, 9), rnd.randint(1, 9)) for n in "abc"}
        back = T.parse_expression(T.to_text(form))
        env = {n: v for n, v in values.items()}
        try:
            want = C.ev(form, env, C.EXACT)
        except C.Domain:
            continue
        assert C.ev(back, env, C.EXACT) == want, (form, T.to_text(form))


# ---------------------------------------------------------------- units

@functools.lru_cache(maxsize=None)
def _gen_results():
    return [
        (CM.compare("5200 GBP", "over", "5000 GBP"), True),
        (CM.compare("4999.99 GBP", "over", "5000 GBP"), False),
        (CM.compare("30 kg", "over", "25000 g"), True),
        (CM.compare("2 km", "at least", "1999 m"), True),
        (CM.compare("90 min", "equal to", "1.5 h"), True),
        (CM.compare("5 kWh", "=", "18000000 J"), True),
        (CM.compare("100 km/h", "under", "30 m/s"), True),
        (CM.compare("12.50 GBP/kg * 4 kg", "equal to", "50 GBP"), True),
        (CM.compare("weight", "at most", "30 kg", values={"weight": "29500 g"}), True),
        (CM.compare("0", "under", "3 kg"), True),
        (CM.compare("30 kg", "over", "2 m"), "refused"),
        (CM.compare("5200 GBP", "over", "5000 USD"), "refused"),
        (CM.compare("5200 GBP", "over", "5000"), "refused"),
        (CM.evaluate("5 GBP + 3 USD"), "refused"),
        (CM.evaluate("2 m + 3 s"), "refused"),
    ]


def test_units_compare_and_mismatches_are_refused_naming_both():
    for r, want in _gen_results():
        if want == "refused":
            assert r.known == "refused", r
        else:
            assert r.known == "exactly" and r.answer is want, r
    res = _gen_results()
    assert "kg and m" in res[10][0].why
    assert "GBP and USD" in res[11][0].why
    assert "GBP" in res[12][0].why and "no unit" in res[12][0].why
    assert "GBP and USD" in res[13][0].why
    assert "m and s" in res[14][0].why


def test_a_unit_outside_the_table_is_a_label_carried_by_the_interface():
    with pytest.raises(C.Refused) as got:                 # the core's table holds no currency
        C.unit("GBP")
    assert "not in the table" in got.value.detail
    r = CM.evaluate("12.50 GBP/kg * 4 kg")
    assert r.known == "exactly" and r.answer == 50 and r.unit == "GBP"
    r = CM.evaluate("rent + bills", {"rent": "1200 GBP", "bills": "250 GBP"})
    assert r.answer == 1450 and r.unit == "GBP"
    r = CM.evaluate("2 km + 300 m", unit="m")
    assert r.answer == 2300 and r.unit == "m"
    r = CM.evaluate("2 km + 300 m")
    assert r.answer == Q(23, 10) and r.unit == "km"
    r = CM.evaluate("sqrt(4 GBP)")
    assert r.known == "refused" and "GBP" in r.why


# ---------------------------------------------------------------- plain sentences

BANNED = re.compile(r"\b(servants?|standings?|farkas|duals?|binding records?|certificates?|exact|measured|"
                    r"undecided|y\^T|A x)\b", re.I)
FAILED = re.compile(r"\b(not|cannot|breaks|differ|different|negative|strict|no|false|without|never|zero)\b")


def _all_results():
    out = [r for *_, r in _gen_evaluate()] + [r for *_, r in _gen_compare()]
    out += [r for *_, r in _gen_optimise("max")] + [r for *_, r in _gen_optimise("min")]
    out += [r for *_, r in _gen_impossible()] + [r for *_, r in _gen_worst()]
    opt, imp = _gen_checks()
    out += [r for *_, r in opt + imp] + [r for *_, r in _gen_refusals()] + [r for r, _ in _gen_results()]
    return out


@pytest.mark.parametrize("fn,args,kwargs,known,why", TAB.SENTENCES, ids=[s[4][:40] for s in TAB.SENTENCES])
def test_the_readers_table_is_matched(fn, args, kwargs, known, why):
    r = getattr(CM, fn)(*args, **kwargs)
    assert r.known == known, r
    assert r.why == why


def test_every_why_is_a_plain_complete_sentence():
    results = _all_results()
    assert len(results) == 6 * N + 2 * N + len(TAB.MALFORMED) + 6 + 15
    for r in results:
        assert isinstance(r.why, str) and r.why, r
        assert re.match(r'^[-A-Z0-9"]', r.why) and r.why.endswith("."), r.why
        assert not BANNED.search(r.why), r.why
        if r.known in ("refused", "not known"):
            pos = (r.record or {}).get("position")
            if pos is not None:              # a text that cannot be read: the sentence quotes it and names the place
                assert r.why.startswith('The text "') and ("position %d" % pos) in r.why, r.why
            else:
                assert FAILED.search(r.why), r.why


# ---------------------------------------------------------------- not known

def test_a_straddled_threshold_and_a_missing_value_are_not_known():
    r = CM.compare(("5190", "5210", "GBP"), "over", "5200 GBP")
    assert r.known == "not known" and r.answer is None and r.interval == (Q(5190), Q(5210))
    for part in ("5190 GBP", "5210 GBP", "5200 GBP", "would settle it"):
        assert part in r.why
    r = CM.compare("5200 GBP", "at least", ("5100", "5300", "GBP"))
    assert r.known == "not known" and "5100 GBP" in r.why and "5300 GBP" in r.why and "would settle it" in r.why
    r = CM.compare(("1", "3"), "under", ("2", "4"))
    assert r.known == "not known" and "would settle it" in r.why
    r = CM.compare("rent + bills", "over", "1000 GBP", values={"rent": "1200 GBP"})
    assert r.known == "not known" and "bills" in r.why and "would settle it" in r.why
    r = CM.evaluate("a * b", {"a": "2"})
    assert r.known == "not known" and "b" in r.why
    r = CM.worst_case("x*(1 - x)", {"x": ("0", "1")}, sense="greatest")
    assert r.known == "not known" and "would settle it" in r.why
    r = CM.compare(("5100", "5150", "GBP"), "under", "5200 GBP")
    assert r.known == "exactly" and r.answer is True


# ---------------------------------------------------------------- nothing wrong accepted

def test_wrong_answers_are_refused():
    rnd = random.Random(SEED + 8)
    counts = {"point": 0, "dual": 0, "multipliers": 0}
    while sum(counts.values()) < 200:
        i = sum(counts.values())
        n = 2 + i % 3
        names = ["x%d" % (j + 1) for j in range(n)]
        if counts["multipliers"] < 60 and i % 10 >= 7:
            A, b, y = LPP.impossible(rnd, n, rnd.randint(2, n + 1), rnd.randint(0, 2))
            texts = ["%s <= %s" % (_lin_text(row, names), _t(bi)) for row, bi in zip(A, b)]
            k = rnd.choice([j for j, v in enumerate(y) if v > 0])
            bad = list(y)
            bad[k] = -bad[k]
            r = CM.check_impossible(texts, [_s(v) for v in bad])
            assert r.known == "refused" and r.answer is None, (texts, bad, r)
            counts["multipliers"] += 1
            continue
        A, b, c, best = LPP.small_solvable(rnd, n)
        if not any(c):
            continue
        res = servant_lp.solve(A, b, c)
        texts = ["%s <= %s" % (_lin_text(row, names), _t(bi)) for row, bi in zip(A, b)]
        x, y = list(res[1]), list(res[2])
        if counts["point"] <= counts["dual"]:
            j = rnd.choice([j for j in range(n) if c[j] != 0])
            x[j] += rnd.choice((1, -1))
            assert LPP.value_at(c, x) != best or not LPP.feasible(A, b, x)
            kind = "point"
        else:
            y[rnd.randrange(len(y))] += rnd.choice((1, -1))
            kind = "dual"
        r = CM.check_optimum(_lin_text(c, names), texts, {v: _s(q) for v, q in zip(names, x)}, [_s(v) for v in y])
        assert r.known == "refused" and r.answer is None, (kind, texts, x, y, r)
        counts[kind] += 1
    assert counts == {"point": 70, "dual": 70, "multipliers": 60}


# ---------------------------------------------------------------- the lower layer

def _gen_problems():
    rnd = random.Random(SEED + 10)
    for i in range(N):
        n = 2 + i % 4
        pick = i % 6
        if pick < 3:
            A, b, c, _ = LPP.small_solvable(rnd, n, frac=i % 2 == 1)
        elif pick < 5:
            A, b, _ = LPP.impossible(rnd, n, rnd.randint(2, n + 1), rnd.randint(0, 2), frac=i % 2 == 1)
            c = [LPP.entry(rnd) for _ in range(n)]
        else:
            A, b, c = LPP.unbounded(rnd, n, n + 2)
        yield A, b, c


def test_the_lower_layer_returns_what_the_functions_beneath_it_return():
    kinds = {}
    for A, b, c in _gen_problems():
        As, bs, cs = LPP.as_strings(A), LPP.vec_strings(b), LPP.vec_strings(c)
        got, want = L.solve(As, bs, cs, solver="own"), servant_lp.solve(As, bs, cs)
        assert got == want and type(got) is type(want)
        kinds[got[0]] = kinds.get(got[0], 0) + 1
        if got[0] == "optimal":
            x, y = LPP.vec_strings(got[1]), LPP.vec_strings(got[2])
            assert L.check_optimum(As, bs, cs, x, y) == C.check_lp_optimum(As, bs, cs, x, y)
            y2 = list(y)
            y2[0] = _s(C.parse_q(y2[0]) + 1)
            assert L.check_optimum(As, bs, cs, x, y2) == C.check_lp_optimum(As, bs, cs, x, y2)
            assert L.check_optimum(As, bs, cs, x, y, c0="3") == C.check_lp_optimum(As, bs, cs, x, y, "3")
        elif got[0] == "infeasible":
            y = LPP.vec_strings(got[1])
            assert L.check_impossible(As, bs, y) == C.check_farkas(As, bs, y)
            y2 = ["-1"] + y[1:]
            assert L.check_impossible(As, bs, y2) == C.check_farkas(As, bs, y2)
    assert kinds.get("optimal", 0) >= 100 and kinds.get("infeasible", 0) >= 80 and kinds.get("unbounded", 0) >= 30


def test_auto_chooses_as_documented():
    A, b, c = [["1", "0"], ["0", "1"], ["1", "1"]], ["4", "3", "5"], ["1", "1"]
    want = servant_highs.solve(A, b, c) if HAVE_HIGHS else servant_lp.solve(A, b, c)
    assert L.solve(A, b, c) == want
    assert L.solve(A, b, c, solver="highs") == servant_highs.solve(A, b, c)
    with pytest.raises(ValueError):
        L.solve(A, b, c, solver="other")


@needs_highs
def test_the_lower_layer_with_highs():
    for k, (A, b, c) in enumerate(_gen_problems()):
        if k >= 120:
            break
        got, want = L.solve(A, b, c, solver="highs"), servant_highs.solve(A, b, c)
        assert got == want


@needs_highs
def test_the_interface_with_highs_agrees_with_the_own_solver():
    for names, obj, texts, (res, chk), r in _gen_optimise("max")[:120]:
        h = CM.maximise(obj, texts, solver="highs")
        assert h.record["solver"] == "HiGHS"
        assert h.known == r.known and h.answer == r.answer, (obj, texts, h, r)
        if h.known == "exactly" and h.answer is not None:
            assert CM.check_optimum(obj, texts, **h.evidence).answer is True
    for names, texts, res, chk, r in _gen_impossible()[:120]:
        h = CM.impossible(texts, solver="highs")
        assert h.known == r.known and h.answer == r.answer, (texts, h, r)
        if h.answer is True:
            assert CM.check_impossible(texts, **h.evidence).answer is True


# ---------------------------------------------------------------- no new requirement

def test_the_package_imports_only_the_standard_library():
    for path in sorted(PKG.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Import):
                for a in node.names:
                    top = a.name.split(".")[0]
                    assert top in sys.stdlib_module_names, f"{path.name} imports {a.name}"
            elif isinstance(node, ast.ImportFrom) and not node.level:
                top = node.module.split(".")[0]
                assert top in sys.stdlib_module_names or top in ("__future__", "certified_maths"), \
                    f"{path.name} imports {node.module}"


def test_without_highspy_the_interface_uses_its_own_solver_and_says_so():
    code = ("import sys; sys.modules['highspy'] = None\n"
            "import certified_maths as cm\n"
            "r = cm.maximise('x + y', ['x <= 4', 'y <= 3', 'x + y <= 5'])\n"
            "print(r.record['solver'], r.answer)\n"
            "r = cm.maximise('x', ['x <= 1'], solver='highs')\n"
            "print(r.known, '|', r.why)\n")
    run = subprocess.run([sys.executable, "-B", "-c", code], cwd=str(ROOT), capture_output=True, text=True,
                         env={**os.environ, "PYTHONPATH": str(ROOT)})
    assert run.returncode == 0, run.stderr
    first, second = run.stdout.splitlines()
    assert first == "own 5"
    assert second.startswith("not known |") and "pip install highspy" in second


# ---------------------------------------------------------------- the Result

def test_the_result_prints_and_converts():
    r = CM.maximise("x + y", ["x <= 4", "y <= 3", "x + y <= 5"], solver="own")
    text = repr(r)
    assert text.startswith("Result(") and "answer=5" in text and "known='exactly'" in text and "why=" in text
    d = r.to_dict()
    assert set(d) >= {"answer", "known", "interval", "where", "evidence", "why", "record", "unit"}
    json.dumps(d)
    assert CM.check_optimum("x + y", ["x <= 4", "y <= 3", "x + y <= 5"], **r.evidence).answer is True
