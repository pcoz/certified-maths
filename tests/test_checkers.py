"""Every checker against an independent reference on random cases, and planted bad certificates refused."""
import math
import random
from decimal import Decimal
from fractions import Fraction

import pytest

from certified_maths import certify as C, servant_boxes, servant_lp, servant_numerics
import refs

SEED = 59


def U(*names):
    return {"quantities": {n: "1" for n in names}}


# ---------------------------------------------------------------- linear: the dual and Farkas

def _rand_lp(rng):
    n = rng.randint(1, 3)
    m = rng.randint(1, 4)
    A = [[refs.rq(rng, -4, 4, 2) for _ in range(n)] for _ in range(m)]
    b = [refs.rq(rng, -6, 6, 2) for _ in range(m)]
    for j in range(n):                                   # a box keeps every feasible set bounded with a vertex
        A.append([Fraction(int(k == j)) for k in range(n)])
        b.append(Fraction(rng.randint(1, 8)))
        A.append([Fraction(-int(k == j)) for k in range(n)])
        b.append(Fraction(rng.randint(1, 8)))
    c = [refs.rq(rng, -5, 5, 2) for _ in range(n)]
    return A, b, c


def test_lp_optimum_and_farkas_against_brute_force():
    rng = random.Random(SEED)
    S = lambda v: [refs.s(x) for x in v]
    feas = infeas = planted = 0
    for _ in range(300):
        A, b, c = _rand_lp(rng)
        ref = refs.lp_brute(A, b, c)
        res = servant_lp.solve(A, b, c)
        As = [S(r) for r in A]
        if ref is None:
            assert res[0] == "infeasible"
            r = C.check_farkas(As, S(b), S(res[1]))
            assert r["verdict"] == "accepted" and r["standing"] == "EXACT"
            infeas += 1
            y = list(res[1])
            y[0] -= 1 if y[0] >= 1 else -1                # planted: one multiplier off by one unit
            assert C.check_farkas(As, S(b), S(y))["verdict"] == "refused"
        else:
            assert res[0] == "optimal" and res[3] == ref
            r = C.check_lp_optimum(As, S(b), S(c), S(res[1]), S(res[2]))
            assert r["verdict"] == "accepted" and C.parse_q(r["bound"]) == ref
            feas += 1
            y = list(res[2])
            k = rng.randrange(len(y))
            y[k] += 1                                     # planted wrong dual
            bad = C.check_lp_optimum(As, S(b), S(c), S(res[1]), S(y))
            assert bad["verdict"] == "refused" and bad["refusal"]["why"]["step"] in ("A^T y = c", "b^T y = c^T x")
            planted += 1
            x = list(res[1])
            x[0] += 1                                     # a better-looking infeasible or non-optimal x
            r2 = C.check_lp_optimum(As, S(b), S(c), S(x), S(res[2]))
            if r2["verdict"] == "accepted":                 # only if x is truly another optimum
                assert all(sum(A[i][j] * x[j] for j in range(len(x))) <= b[i] for i in range(len(A)))
                assert sum(ci * xi for ci, xi in zip(c, x)) == ref
    print(f"LP: {feas} optima, {infeas} infeasible, {planted} planted duals refused")
    assert feas > 50 and infeas > 20


# ---------------------------------------------------------------- bounds from a cover of pieces

def _samples(rng, box, k):
    pts = [{v: lo for v, (lo, hi) in box.items()}, {v: hi for v, (lo, hi) in box.items()}]
    for _ in range(k):
        pts.append({v: lo + (hi - lo) * Fraction(rng.randint(0, 1000), 1000) for v, (lo, hi) in box.items()})
    return pts


def test_bound_by_cover_random_expressions():
    rng = random.Random(SEED + 1)
    n_ok = 0
    for i in range(90):
        e = refs.rand_expr(rng)
        decl = {**U("x", "y"), "definitions": [{"name": "f", "unit": "1", "expr": e}]}
        box = {"x": (refs.rq(rng, -3, 0), refs.rq(rng, 0, 3)), "y": (refs.rq(rng, -3, 0), refs.rq(rng, 0, 3))}
        world = {v: [refs.s(a), refs.s(b)] for v, (a, b) in box.items()}
        of = ["range", "min", "max"][i % 3]
        (lo, hi), tree, _ = servant_numerics.enclose(decl, "f", {}, world, of=of, width="1/100", max_leaves=150)
        claim = [refs.s(lo), refs.s(hi)]
        r = C.check_bound(decl, "f", {}, world, claim, tree, of=of)
        assert r["verdict"] == "accepted", r["refusal"]
        vals = [Fraction(refs.dev(e, {v: refs.dec(x) for v, x in p.items()})) for p in _samples(rng, box, 40)]
        # The core encloses in rational-ended intervals, so a constant's enclosure is the exact
        # point; the reference evaluates at 50 significant digits, so its value differs from the exact one by its own rounding. Each
        # comparison allows the reference that rounding (1e-45 relative, far above 50 digits' error and far below any gap tested).
        tol = lambda v: abs(v) * Fraction(1, 10 ** 45) + Fraction(1, 10 ** 45)
        if of == "range":
            assert all(lo - tol(v) <= v <= hi + tol(v) for v in vals)
        elif of == "min":
            assert all(lo - tol(v) <= v for v in vals)
        else:
            assert all(v <= hi + tol(v) for v in vals)
        n_ok += 1
        if hi > lo:                                        # planted: the interval narrowed past the union
            mid = (lo + hi) / 2
            nar = [refs.s(mid), refs.s(hi)] if of != "max" else [refs.s(lo), refs.s(mid)]
            if of == "range":
                nar = [refs.s(lo + (hi - lo) / 3), refs.s(hi)]
            bad = C.check_bound(decl, "f", {}, world, nar, tree, of=of)
            assert bad["verdict"] == "refused" and bad["refusal"]["why"]["step"]
    print(f"bounds: {n_ok} random expressions enclosed and checked; every narrowed claim refused")


def test_forged_and_missing_covers_refused():
    decl = {**U("x", "y"), "definitions": [{"name": "f", "unit": "1", "expr": ["*", "x", "y"]}]}
    world = {"x": ["0", "1"], "y": ["0", "1"]}
    claim = ["-1/1000", "1001/1000"]                       # outward rounding widens the union past [0, 1]
    good = {"split": "x", "at": "1/2", "lo": {"leaf": {}}, "hi": {"leaf": {}}}
    assert C.check_bound(decl, "f", {}, world, claim, good)["verdict"] == "accepted"
    outside = {"split": "x", "at": "2", "lo": {"leaf": {}}, "hi": {"leaf": {}}}
    r = C.check_bound(decl, "f", {}, world, claim, outside)
    assert r["verdict"] == "refused" and "outside" in r["refusal"]["why"]["detail"]
    half = {"split": "x", "at": "1/2", "lo": {"leaf": {}}}
    r = C.check_bound(decl, "f", {}, world, claim, half)
    assert r["verdict"] == "refused" and "missing" in r["refusal"]["why"]["detail"]
    alien = {"split": "z", "at": "0", "lo": {"leaf": {}}, "hi": {"leaf": {}}}
    assert C.check_bound(decl, "f", {}, world, claim, alien)["verdict"] == "refused"
    pieces = {"pieces": [{"box": {"x": ["0", "1/2"], "y": ["0", "1"]}}, {"box": {"x": ["1/2", "1"], "y": ["0", "1"]}}]}
    assert C.check_bound(decl, "f", {}, world, claim, pieces)["verdict"] == "accepted"
    gap = {"pieces": [{"box": {"x": ["0", "1/2"], "y": ["0", "1"]}}, {"box": {"x": ["1/2", "1"], "y": ["0", "1/2"]}}]}
    r = C.check_bound(decl, "f", {}, world, claim, gap)
    assert r["verdict"] == "refused" and "missing" in r["refusal"]["why"]["detail"]
    # the forged cover hides the corner where x*y is largest: a claim [0, 1/2] passes only with the gap
    assert C.check_bound(decl, "f", {}, world, ["-1/1000", "1/2"], gap)["verdict"] == "refused"
    escape = {"pieces": [{"box": {"x": ["-1", "1"], "y": ["0", "1"]}}]}
    assert C.check_bound(decl, "f", {}, world, claim, escape)["verdict"] == "refused"


def test_tighter_than_naive_is_accepted_from_its_pieces():
    """A correct enclosure narrower than one evaluation over the whole box is accepted from its cover."""
    decl = {**U("x"), "definitions": [{"name": "f", "unit": "1", "expr": ["-", "x", "x"]}]}
    world = {"x": ["-1", "1"]}
    naive = C.check_bound(decl, "f", {}, world, ["-201/100", "201/100"], {"leaf": {}})
    assert naive["verdict"] == "accepted"
    assert C.check_bound(decl, "f", {}, world, ["-1/100", "1/100"], {"leaf": {}})["verdict"] == "refused"
    (lo, hi), tree, n = servant_numerics.enclose(decl, "f", {}, world, width="1/50", max_leaves=2000, form=None)
    assert hi - lo <= Fraction(1, 50)
    assert C.check_bound(decl, "f", {}, world, [refs.s(lo), refs.s(hi)], tree)["verdict"] == "accepted"
    mv = C.check_bound(decl, "f", {}, world, ["-1/10**6".replace("10**6", "1000000"), "1/1000000"],
                       {"leaf": {"form": "mean_value"}})
    assert mv["verdict"] == "accepted"                    # the mean-value form at one leaf: f' = 0 exactly


# ---------------------------------------------------------------- roots

def test_roots_by_end_signs_and_newton():
    rng = random.Random(SEED + 2)
    count = 0
    for _ in range(60):
        rts = sorted({refs.rq(rng, -5, 5, 4) for _ in range(3)})
        if len(rts) < 2:
            continue
        e = ["*"] + [["-", "x", refs.s(r)] for r in rts]
        decl = {**U("x"), "definitions": [{"name": "f", "unit": "1", "expr": e}]}
        k = rng.randrange(len(rts))
        lo = (rts[k - 1] + rts[k]) / 2 if k > 0 else rts[k] - 1
        hi = (rts[k] + rts[k + 1]) / 2 if k + 1 < len(rts) else rts[k] + 1
        enc = servant_numerics.root_enclosure(decl, "f", "x", {}, lo, hi, width="1/100000")
        assert enc is not None
        r = C.check_root(decl, "f", "x", {}, [refs.s(enc[0]), refs.s(enc[1])])
        assert r["verdict"] == "accepted" and enc[0] <= rts[k] <= enc[1]
        shifted = [refs.s(rts[k] + Fraction(1, 7)), refs.s(rts[k] + Fraction(1, 6))]
        if not any(Fraction(1, 7) <= rr - rts[k] <= Fraction(1, 6) for rr in rts):
            assert C.check_root(decl, "f", "x", {}, shifted)["verdict"] == "refused"
        count += 1
    for kq in range(2, 60):
        if math.isqrt(kq) ** 2 == kq:
            continue
        decl = {**U("x", "k"), "definitions": [{"name": "f", "unit": "1", "expr": ["-", ["pow", "x", 2], "k"]}]}
        enc = servant_numerics.root_enclosure(decl, "f", "x", {"k": str(kq)}, 0, kq, width="1/1000000")
        ref = Fraction(refs.dec(kq).sqrt())
        assert enc[0] <= ref <= enc[1]
        assert C.check_root(decl, "f", "x", {"k": str(kq)}, [refs.s(enc[0]), refs.s(enc[1])])["verdict"] == "accepted"
        m = (enc[0] + enc[1]) / 2
        r = C.check_root(decl, "f", "x", {"k": str(kq)}, [refs.s(enc[0]), refs.s(enc[1])], newton_at=refs.s(m))
        assert r["verdict"] == "accepted", r["refusal"]
        count += 1
    print(f"roots: {count} enclosures checked")


def test_root_needs_continuity_on_the_enclosure():
    decl = {**U("x"), "definitions": [{"name": "f", "unit": "1", "expr": ["/", "1", "x"]}]}
    r = C.check_root(decl, "f", "x", {}, ["-1/1", "1/1"])           # signs differ, but no root: a pole
    assert r["verdict"] == "refused" and r["refusal"]["why"]["step"] == "continuity on the enclosure"
    decl = {**U("x"), "definitions": [{"name": "f", "unit": "1", "expr": ["-", ["sqrt", "x"], "1"]}]}
    assert C.check_root(decl, "f", "x", {}, ["-1/1", "4/1"])["verdict"] == "refused"


# ---------------------------------------------------------------- quadrature

def test_quadrature_against_exact_and_50_digit_references():
    rng = random.Random(SEED + 3)
    n = 0
    for _ in range(40):
        co = [refs.rq(rng, -3, 3, 4) for _ in range(4)]
        e = ["+", refs.s(co[0]), ["*", refs.s(co[1]), "x"], ["*", refs.s(co[2]), ["pow", "x", 2]],
             ["*", refs.s(co[3]), ["pow", "x", 3]]]
        decl = {**U("x"), "definitions": [{"name": "g", "unit": "1", "expr": e}]}
        a, b = refs.rq(rng, -3, 0), refs.rq(rng, 1, 3)
        F = lambda t: sum(co[k] * t ** (k + 1) / (k + 1) for k in range(4))
        ref = F(b) - F(a)
        (lo, hi), pts, encs = servant_numerics.integrate(decl, "g", "x", {}, a, b, 64)
        r = C.check_integral(decl, "g", "x", {}, pts, [refs.s(lo), refs.s(hi)], encs)
        assert r["verdict"] == "accepted" and lo <= ref <= hi
        bad = list(encs)
        k = rng.randrange(len(bad))
        el, eh = Fraction(bad[k][0]), Fraction(bad[k][1])
        bad[k] = [refs.s(el + (eh - el) / 4), bad[k][1]] if eh > el else [refs.s(el + 1), refs.s(el + 1)]
        rr = C.check_integral(decl, "g", "x", {}, pts, [refs.s(lo), refs.s(hi)], bad)
        assert rr["verdict"] == "refused" and rr["refusal"]["why"]["step"] == f"piece {k}"
        n += 1
    decl = {**U("x"), "definitions": [{"name": "g", "unit": "1", "expr": ["sqrt", ["+", "1", ["pow", "x", 2]]]}]}
    for b in (1, 2, 3):
        (lo, hi), pts, encs = servant_numerics.integrate(decl, "g", "x", {}, 0, b, 128)
        B = refs.dec(b)
        ref = (B * (1 + B * B).sqrt() + (B + (B * B + 1).sqrt()).ln()) / 2
        assert C.check_integral(decl, "g", "x", {}, pts, [refs.s(lo), refs.s(hi)])["verdict"] == "accepted"
        assert lo <= Fraction(ref) <= hi
        narrow = [refs.s((lo + hi) / 2), refs.s(hi)]
        assert C.check_integral(decl, "g", "x", {}, pts, narrow)["verdict"] == "refused"
        n += 1
    print(f"quadrature: {n} integrals checked")


# ---------------------------------------------------------------- none and model on a box

def test_none_and_model_on_boxes_against_geometry():
    rng = random.Random(SEED + 4)
    nones = models = 0
    for _ in range(80):
        R = refs.rq(rng, 1, 3)
        box = {"x": sorted([refs.rq(rng, -4, 4), refs.rq(rng, -4, 4)]), "y": sorted([refs.rq(rng, -4, 4), refs.rq(rng, -4, 4)])}
        if box["x"][0] == box["x"][1] or box["y"][0] == box["y"][1]:
            continue
        near = lambda lo, hi: Fraction(0) if lo <= 0 <= hi else min(abs(lo), abs(hi))
        d2 = near(*box["x"]) ** 2 + near(*box["y"]) ** 2
        if d2 == R * R:
            continue
        decl = {**U("x", "y", "R"), "laws": [{"name": "inside", "rel": ["<=", ["+", ["pow", "x", 2], ["pow", "y", 2]], ["pow", "R", 2]]}]}
        world = {v: [refs.s(a), refs.s(b)] for v, (a, b) in box.items()}
        res = servant_boxes.search(decl, ["inside"], {"R": refs.s(R)}, world, 50000)
        if d2 > R * R:
            assert res[0] == "none"
            r = C.check_none(decl, ["inside"], {"R": refs.s(R)}, world, res[1])
            assert r["verdict"] == "accepted" and r["standing"] == "EXACT"
            nones += 1
        else:
            assert res[0] == "model"
            pt = res[1]
            assert pt["x"] ** 2 + pt["y"] ** 2 <= R * R
            r = C.check_model(decl, ["inside"], {"R": refs.s(R)}, point={k: refs.s(v) for k, v in pt.items()}, world=world)
            assert r["verdict"] == "accepted" and r["standing"] == "EXACT"
            forged = C.check_none(decl, ["inside"], {"R": refs.s(R)}, world, {"leaf": {"refuted_by": "inside"}})
            assert forged["verdict"] == "refused" and forged["refusal"]["why"]["step"] == "root"
            models += 1
    print(f"boxes: {nones} nones certified, {models} models certified, every forged none refused")
    assert nones > 5 and models > 5


def test_delta_sat_point_is_measured_with_delta():
    decl = {**U("x", "y"), "laws": [{"name": "inside", "rel": ["<=", ["+", ["pow", "x", 2], ["pow", "y", 2]], "1"]}]}
    pt = {"x": "1001/1000", "y": "0/1"}
    assert C.check_model(decl, ["inside"], {}, point=pt)["verdict"] == "refused"
    r = C.check_model(decl, ["inside"], {}, point=pt, delta="1/100")
    assert r["verdict"] == "accepted" and r["standing"] == "MEASURED" and r["detail"]["delta"] == "1/100"
    assert r["request"]["would_settle"] == "a model of the constraints as declared"
    assert C.check_model(decl, ["inside"], {}, point={"x": "11/10", "y": "0/1"}, delta="1/100")["verdict"] == "refused"
    bx = C.check_model(decl, ["inside"], {}, box_model={"x": ["0", "1/2"], "y": ["0", "1/2"]})
    assert bx["verdict"] == "accepted" and bx["standing"] == "MEASURED"


# ---------------------------------------------------------------- the worst case over a box

FAMILIES = [
    lambda v, r: ["/", refs.s(refs.rq(r, 1, 9)), ["+", v, refs.s(refs.rq(r, 5, 9))]],      # monotone
    lambda v, r: ["neg", ["pow", ["-", v, refs.s(refs.rq(r, -2, 2))], 2]],                  # concave
    lambda v, r: ["*", refs.s(refs.rq(r, -3, 3)), v],                                       # linear
    lambda v, r: ["neg", ["pow", v, 4]],                                                    # concave
    lambda v, r: ["pow", ["+", v, "5"], 3],                                                  # monotone on the box
]


def test_extremum_against_brute_force():
    rng = random.Random(SEED + 5)
    n = 0
    for _ in range(120):
        k = rng.randint(1, 4)
        names = [f"x{i}" for i in range(k)]
        terms = [rng.choice(FAMILIES)(v, rng) for v in names]
        if rng.random() < 0.3 and k >= 2:
            terms.append(["neg", ["pow", ["+", names[0], names[1]], 2]])                    # not separable, concave
        e = ["+", *terms] if len(terms) > 1 else ["+", terms[0], "0"]
        decl = {**U(*names), "definitions": [{"name": "f", "unit": "1", "expr": e}]}
        box = {v: (refs.rq(rng, -3, 0), refs.rq(rng, 1, 3)) for v in names}
        world = {v: [refs.s(a), refs.s(b)] for v, (a, b) in box.items()}
        r = C.extremum(decl, "f", {}, world)
        assert r["verdict"] == "accepted", r
        least = C.parse_q(r["bound"])
        import itertools
        verts = [dict(zip(names, c)) for c in itertools.product(*[box[v] for v in names])]
        assert least == min(refs.fev(e, p) for p in verts)
        for p in _samples(rng, box, 60):
            assert refs.fev(e, p) >= least
        at = r["detail"]["argmin"]
        assert C.check_extremum(decl, "f", {}, world, r["bound"], at=at)["verdict"] == "accepted"
        assert C.check_extremum(decl, "f", {}, world, refs.s(least + Fraction(1, 1000)), at=at)["verdict"] == "refused"
        others = [p for p in verts if refs.fev(e, p) > least]
        if others:
            wrong = {v: refs.s(x) for v, x in others[0].items()}
            bad = C.check_extremum(decl, "f", {}, world, refs.s(refs.fev(e, others[0])), at=wrong)
            assert bad["verdict"] == "refused"
        n += 1
    print(f"extremum: {n} certified and equal to brute force over the vertices; wrong vertices refused")


def test_sign_change_without_concavity_is_undecided():
    decl = {**U("x"), "definitions": [{"name": "f", "unit": "1", "expr": ["-", ["pow", "x", 3], "x"]}]}
    r = C.extremum(decl, "f", {}, {"x": ["-1", "1"]})
    assert r["verdict"] == "undecided" and "cover" in r["request"]["would_settle"]


def test_kinks_hull_for_sign_but_no_convexity_through_a_straddled_kink():
    decl = {**U("x"), "definitions": [
        {"name": "m2", "unit": "1", "expr": ["min", ["pow", "x", 2], ["pow", ["-", "x", "2"], 2]]},
        {"name": "ab", "unit": "1", "expr": ["abs", ["-", "x", "1"]]},
        {"name": "mx", "unit": "1", "expr": ["max", "x", ["*", "2", "x"]]},
        {"name": "cmin", "unit": "1", "expr": ["min", ["neg", ["pow", "x", 2]], ["neg", ["pow", ["-", "x", "1"], 2]]]}]}
    # min of two convex pieces is not convex: its greatest is not certified by a second-derivative sign
    assert C.extremum(decl, "m2", {}, {"x": ["0", "2"]}, sense="max")["verdict"] == "undecided"
    # abs straddling its kink: convexity is not certified either, and the request routes the question to the box servant
    r = C.extremum(decl, "ab", {}, {"x": ["0", "3"]}, sense="max")
    assert r["verdict"] == "undecided" and "servant" in r["request"]["would_settle"]
    # the first derivative's hull across the kink keeps a definite sign: monotone, certified
    r = C.extremum(decl, "mx", {}, {"x": ["-1", "1"]})
    assert r["verdict"] == "accepted" and r["bound"] == "-1/1"
    # concavity through a straddled kink of min is also not certified
    assert C.extremum(decl, "cmin", {}, {"x": ["-1", "2"]})["verdict"] == "undecided"
    # where the kink's argument has a definite sign over the box, the branch is taken and convexity stands
    r = C.extremum(decl, "ab", {}, {"x": ["2", "3"]}, sense="max")
    assert r["verdict"] == "accepted" and r["bound"] == "2/1"


def test_extremum_needs_the_target_defined_over_the_box():
    decl = {**U("x"), "definitions": [{"name": "f", "unit": "1", "expr": ["/", "1", "x"]}]}
    assert C.extremum(decl, "f", {}, {"x": ["-1", "1"]})["verdict"] == "undecided"


def test_threshold_straddle_is_undecided_with_its_fields():
    r = C.decide_threshold(["9/1", "11/1"], "10")
    assert r["verdict"] == "undecided"
    assert r["request"]["threshold"] == "10/1" and r["request"]["ends"] == ["9/1", "11/1"] and r["request"]["width"] == "2/1"
    assert C.decide_threshold(["10/1", "11/1"], "10")["holds"] is True
    assert C.decide_threshold(["8/1", "19/2"], "10")["holds"] is False
