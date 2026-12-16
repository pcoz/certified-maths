"""Claimed values and candidate points: a claimed value is accepted within a declared tolerance, and the constraint servant tries candidate points (the core's reported vertex, the corners, the face
midpoints) before it bisects."""
from fractions import Fraction

from certified_maths import certify as C, servants as S, servant_boxes
import energy_margin as EM
import energy_margin_key as K

LEAST = Fraction(53)                     # the worked instance's least margin, exact (tests/test_energy_margin)


def _check(inst, claims, tolerance=None, in_decl=None):
    decl, held, world = EM.declaration(inst)
    if in_decl is not None:
        decl = {**decl, "tolerance": in_decl}
    q = {"form": "check", "unknowns": [], "held": held, "laws": decl, "world": world,
         "outcome": {"held": {}, "claims": claims, "proposer": "hand"}}
    if tolerance is not None:
        q["tolerance"] = tolerance
    return S.check_outcome(q)


# ---------------------------------------------------------------- the tolerance, on an exact certified value

def test_no_tolerance_unchanged_exact_only():
    o = _check(EM.WORKED, {"margin": "53"})
    assert o["verdict"] == "accepted" and o["claims"]["margin"]["standing"] == "EXACT"
    off = C.q2s(LEAST + Fraction(1, 10 ** 12))
    o = _check(EM.WORKED, {"margin": off})
    assert o["verdict"] == "refused" and o["claims_wrong"][0]["amount"] == "1/1000000000000"
    assert "tolerance" not in o["claims_wrong"][0]


def test_relative_tolerance_on_an_exact_value():
    tol = {"relative": "1/1000000000"}
    inside = C.q2s(LEAST * (1 + Fraction(1, 2 * 10 ** 9)))           # 0.5e-9 relative
    o = _check(EM.WORKED, {"margin": inside}, tol)
    assert o["verdict"] == "accepted" and o["earned"] == "EXACT"     # the laws' standing is unchanged
    c = o["claims"]["margin"]
    assert c["standing"] == "MEASURED" and c["bound"]["tolerance"] == {"relative": "1/1000000000"}
    assert c["certified"] == "53/1" and c["certified_standing"] == "EXACT"   # the certified value keeps EXACT
    outside = C.q2s(LEAST * (1 + Fraction(2, 10 ** 9)))              # 2e-9 relative
    o = _check(EM.WORKED, {"margin": outside}, tol)
    assert o["verdict"] == "refused" and o["claims_wrong"][0]["certified"] == "53/1"
    assert C.parse_q(o["claims_wrong"][0]["amount"]) == LEAST * Fraction(2, 10 ** 9)
    o = _check(EM.WORKED, {"margin": "53"}, tol)                     # an exact claim stays EXACT under a tolerance
    assert o["verdict"] == "accepted" and o["claims"]["margin"]["standing"] == "EXACT"


def test_absolute_tolerance_on_an_exact_value_and_from_the_declaration():
    tol = {"absolute": "1/1000"}
    assert _check(EM.WORKED, {"margin": "53001/1000"}, tol)["verdict"] == "accepted"
    assert _check(EM.WORKED, {"margin": "52999/1000"}, tol)["verdict"] == "accepted"
    assert _check(EM.WORKED, {"margin": "53002/1000"}, tol)["verdict"] == "refused"
    o = _check(EM.WORKED, {"margin": "53001/1000"}, in_decl=tol)     # the declaration's own tolerance
    assert o["verdict"] == "accepted" and o["claims"]["margin"]["standing"] == "MEASURED"
    both = {"absolute": "1/1000", "relative": "1/10"}                # the larger allowance applies
    assert _check(EM.WORKED, {"margin": "58"}, both)["verdict"] == "accepted"
    assert _check(EM.WORKED, {"margin": "59"}, both)["verdict"] == "refused"


def test_a_broken_law_is_refused_whatever_the_tolerance():
    inst = {**EM.WORKED, "E0": "60"}                                 # the reserve short
    o = _check(inst, None, {"relative": "1/2"})
    assert o["verdict"] == "refused" and o["broken"][0]["law"] == "reserve"


def test_a_malformed_tolerance_is_refused():
    for bad in ({"relative": 1e-9}, {"relative": "-1/10"}, {"ratio": "1/10"}, {}, "1/10"):
        o = _check(EM.WORKED, {"margin": "53"}, bad)
        assert o["verdict"] == "refused" and o["check"] == "question schema", bad


# ---------------------------------------------------------------- the tolerance, on a certified enclosure

def _cubic_enclosure():
    for inst in EM.instances(seed=59, n=20, cubic=True):
        decl, held, world = EM.declaration(inst)
        r = C.extremum(decl, "margin", held, world)
        if (r["verdict"] == "accepted" and isinstance(r["bound"], list)
                and _check(inst, None)["verdict"] == "accepted"):        # every law holds: only the claim is read
            lo, hi = (C.parse_q(x) for x in r["bound"])
            if lo != hi:
                return inst, lo, hi
    raise AssertionError("no lawful cubic instance with an enclosure")


def test_tolerance_on_an_enclosure():
    inst, lo, hi = _cubic_enclosure()
    mid = (lo + hi) / 2
    o = _check(inst, {"margin": C.q2s(mid)})                          # no tolerance: an inexact claim is refused
    assert o["verdict"] == "refused"
    rel = {"relative": "1/1000000000"}
    assert (hi - lo) < Fraction(1, 10 ** 9) * min(abs(lo), abs(hi))  # the enclosure is far tighter than 1e-9
    o = _check(inst, {"margin": C.q2s(mid + mid * Fraction(1, 2 * 10 ** 9))}, rel)
    assert o["verdict"] == "accepted" and o["claims"]["margin"]["standing"] == "MEASURED"
    assert o["claims"]["margin"]["certified_standing"] == "MEASURED"
    o = _check(inst, {"margin": C.q2s(mid + mid * Fraction(3, 10 ** 9))}, rel)
    assert o["verdict"] == "refused" and o["claims_wrong"][0]["tolerance"] == rel
    w = hi - lo                                                       # absolute, at the enclosure's own scale
    assert _check(inst, {"margin": C.q2s(hi + w)}, {"absolute": C.q2s(3 * w)})["verdict"] == "accepted"
    assert _check(inst, {"margin": C.q2s(hi + 5 * w)}, {"absolute": C.q2s(3 * w)})["verdict"] == "refused"
    o = _check(inst, {"margin": C.q2s(hi + w / 2)}, {"absolute": C.q2s(w)})   # near the enclosure, not over it
    assert o["verdict"] == "undecided" and o["request"]["why"].startswith("a claim within the declared tolerance")


def test_within_reads_every_point_of_the_enclosure():
    t = (Fraction(1), Fraction(0))
    assert C._within(Fraction(5), Fraction(4), Fraction(6), t)[0] == "accepted"
    assert C._within(Fraction(5), Fraction(3), Fraction(6), t)[0] == "undecided"
    assert C._within(Fraction(10), Fraction(3), Fraction(6), t)[0] == "refused"


# ---------------------------------------------------------------- the box servant's candidates

def _none_q(inst):
    decl, held, world = EM.declaration(inst)
    dn = {**decl, "laws": decl["laws"] + [{"name": "fails", "rel": ["<", "margin", ["*", "r", "E0"]]}]}
    return {"form": "none", "unknowns": [{"name": v} for v in world], "held": held, "laws": dn, "world": world,
            "constraints": ["fails"], "budget": {"steps": 50}}            # a tiny budget: bisection alone cannot


def _cubic_with_vstar_inside(zero_leg=False):
    """Six legs, the cubic form, the ground-speed interval [va - W, va + W] containing v* = (a / 2b)^(1/3), the
    battery set so the reserve fails only near the worst corner."""
    a, b = Fraction(200), Fraction(1, 50)                             # v*^3 = 5000, v* ~ 17.1 m/s
    va, W = Fraction(16), Fraction(8)                                 # [8, 24] contains v*
    pts = [(0, 0), (3000, 400), (5200, -1800), (5200, -1800) if zero_leg else (6100, 2500),
           (9000, 2600), (12000, 0), (14000, 3000)]
    inst = {"a": C.q2s(a), "b": C.q2s(b), "r": "1/5", "va": C.q2s(va), "W": C.q2s(W), "c": "1/50",
            "waypoints": [(C.q2s(Fraction(x)), C.q2s(Fraction(y))) for x, y in pts],
            "legs": [{"dh": d} for d in ("120", "-40", "0", "60", "-10", "30")], "E0": "1"}
    decl, held, world = EM.declaration(inst)
    r = C.extremum(decl, "margin", held, world)
    lo, hi = (C.parse_q(x) for x in r["bound"])
    spent_worst = Fraction(1) - lo                                    # E0 = 1 in the probe
    zero = {k: ["0", "0"] for k in world}
    r0 = C.extremum(decl, "margin", held, zero)
    spent_calm = Fraction(1) - C.parse_q(r0["bound"][1] if isinstance(r0["bound"], list) else r0["bound"])
    E0 = (spent_worst + spent_calm) / 2 / (1 - Fraction(1, 5))       # fails at the worst wind, holds in calm
    inst["E0"] = C.q2s(Fraction(round(E0 * 1000), 1000))
    return inst


def test_cubic_vstar_inside_finds_the_worst_corner_as_witness():
    inst = _cubic_with_vstar_inside()
    q = _none_q(inst)
    assert servant_boxes.search(q["laws"], ["fails"], q["held"], q["world"], 50, first=False)[0] == "timed_out"
    p = S.ask(servant_boxes, q)
    o = S.check(q, p)
    assert p["kind"] == "model" and o["verdict"] == "accepted" and o["earned"] == "MEASURED"
    assert "box" in p["certificate_object"]                           # not rational at the point: a degenerate box


def test_zero_length_leg_constant():
    const = {**EM.WORKED, "E0": "70", "legs": [{"d": "3000", "dh": "50"}, {"d": "0", "dh": "0"},
                                               {"d": "4500", "dh": "-20"}, {"d": "2400", "dh": "0"},
                                               {"d": "0", "dh": "10"}, {"d": "1200", "dh": "-5"}]}
    spent = 70 - K.least_margin_constant(const)                       # at the worst wind
    const["E0"] = C.q2s(spent * Fraction(5, 4) - Fraction(1, 1000))   # fails only close to the worst corner
    least = K.least_margin_constant(const)
    assert least < Fraction(1, 5) * C.parse_q(const["E0"])           # a failing wind exists
    q = _none_q(const)
    assert servant_boxes.search(q["laws"], ["fails"], q["held"], q["world"], 50, first=False)[0] == "timed_out"
    p = S.ask(servant_boxes, q)
    o = S.check(q, p)
    assert p["kind"] == "model" and o["verdict"] == "accepted" and o["earned"] == "EXACT"


def test_zero_length_leg_cubic():
    """With a zero-length leg in the cubic form the leg's length is sqrt(0^2 + 0^2).  The float interval library widens the exact
    sum 0.0 + 0.0 by one ulp to [-5e-324, 1.5e-323], whose square root is a domain fault, so on the float path the core verifies
    nothing.  With CHIP = False (the default) the box-model check and the piece enclosures run in rational-ended intervals, where
    sqrt(0) is exactly 0.  The instance is built with a witness (E0 between the calm spend and the worst-wind spend), so the right
    outcome is a model accepted; with CHIP = True (floats) the limit stands, reported, with nothing accepted."""
    from certified_maths import certify as CC
    inst = _cubic_with_vstar_inside(zero_leg=True)
    q = _none_q(inst)
    p = S.ask(servant_boxes, q)
    o = S.check(q, p)
    assert p["kind"] == "model" and o["verdict"] == "accepted" and o["earned"] == "MEASURED"
    # a near-zero leg (1e-300 m) with CHIP = False: handled the same way
    near = dict(inst)
    wp = list(near["waypoints"])
    wp[3] = (CC.q2s(CC.parse_q(wp[3][0]) + CC.Fraction(1, 10 ** 300)), wp[3][1])
    near["waypoints"] = wp
    qn = _none_q(near)
    pn = S.ask(servant_boxes, qn)
    on = S.check(qn, pn)
    assert on["verdict"] in ("accepted", "report") and not (on["verdict"] == "accepted" and pn["kind"] == "none")
    # with CHIP = True the float library widens by one ulp: the exact zero is a domain fault there, reported, nothing accepted
    CC.CHIP = True
    try:
        pc = S.ask(servant_boxes, q)
        oc = S.check(q, pc)
        assert oc["verdict"] != "accepted" or pc["kind"] == "model"
    finally:
        CC.CHIP = False


def test_the_none_path_is_unchanged():
    inst = {**EM.WORKED, "E0": "1000"}                                # the reserve holds everywhere: no witness
    q = _none_q(inst)
    q["budget"] = {"steps": 20000}
    p = S.ask(servant_boxes, q)
    o = S.check(q, p)
    assert p["kind"] == "none" and o["verdict"] == "accepted" and o["earned"] == "EXACT"
    base = servant_boxes.search(q["laws"], ["fails"], q["held"], q["world"], 20000, first=False)
    assert base[0] == "none" and p["certificate_object"]["cover"] == base[1]


def test_candidates_order_and_cap():
    D = {"quantities": {f"x{i}": "1" for i in range(12)},
         "laws": [{"name": "far", "rel": [">=", ["+", *[f"x{i}" for i in range(12)]], "11"]}]}
    world = {f"x{i}": ["0", "1"] for i in range(12)}
    Dc = C.compile_decl(D)
    box = Dc.box({}, world)
    cs = servant_boxes.candidates(Dc, ["far"], {}, world, box)
    assert all(c[v] == 1 for v in box for c in cs[:1])                 # the core's vertex comes first
    assert len(cs) == 1 + 2 * 12                                       # 12 > the cap: no corners, the face midpoints
    cs = servant_boxes.candidates(Dc, ["far"], {}, world, box, corner_cap=12)
    assert len(cs) == 2 ** 12 + 2 * 12                                 # the vertex is one of the corners
    res = servant_boxes.search(D, ["far"], {}, world, 10)
    assert res[0] == "model" and sum(res[1].values()) >= 11
