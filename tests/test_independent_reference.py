"""Hand-worked checks of independent/reference.py, the second implementation behind the independent key."""
import os
import sys
from decimal import Decimal
from fractions import Fraction

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "independent"))
import reference as K


def const_inst(**over):
    base = {"id": "T", "form": "constant", "E0": "100.000", "r": "0.2", "va": "10.00", "W": "2.00",
            "P": "360.0", "c": "0.0100", "legs": [{"d": "3600.0", "dh": "0.0"}]}
    base.update(over)
    return K.read_instance(base)


def test_constant_one_leg_hand_worked():
    # P d / (3600 v): at headwind v = 8 -> 360*3600/(3600*8) = 45 Wh; margin 55; reserve 20 met
    inst = const_inst()
    r = K.least_margin_constant(inst)
    assert r["least_margin"] == Fraction(55)
    assert r["worst_wind"] == [Fraction(-2)]
    assert K.margin_constant(inst, [Fraction(2)]) == Fraction(70)   # tailwind v=12 -> 30 Wh
    assert K.margin_constant(inst, [Fraction(0)]) == Fraction(64)   # v=10 -> 36 Wh
    rc = K.reserve_check(inst)
    assert rc["meets"] and rc["shortfall"] == 0


def test_constant_climb_and_descent():
    # climb 100 m at 0.01 Wh/m adds 1 Wh; a descent adds nothing
    inst = const_inst(legs=[{"d": "3600.0", "dh": "100.0"}, {"d": "0.0", "dh": "-50.0"}])
    r = K.least_margin_constant(inst)
    assert r["least_margin"] == Fraction(54)
    assert r["zero_length_legs"] == [1]
    # the zero-length leg's energy is the same at every wind
    assert K.margin_constant(inst, [Fraction(-2), Fraction(2)]) == Fraction(54)


def test_constant_derivative_sign():
    d = K.leg_energy_derivative_constant(Fraction(360), Fraction(3600), Fraction(10), Fraction(-2))
    assert d == Fraction(-360 * 3600, 3600 * 64)
    assert d < 0
    assert K.leg_energy_derivative_constant(Fraction(360), Fraction(0), Fraction(10), Fraction(-2)) == 0


def test_constant_reserve_fail_and_converse():
    inst = const_inst(E0="56.000")   # need 11.2; margin 56-45 = 11 -> short by 0.2
    rc = K.reserve_check(inst)
    assert not rc["meets"]
    assert rc["shortfall"] == Fraction(1, 5)
    cv = K.converse(inst)
    assert cv["answer"] == "witness" and cv["wind"] == [Fraction(-2)]
    inst2 = const_inst()
    assert K.converse(inst2)["answer"] == "none"


def test_cliff_and_wind_limit():
    inst = const_inst(h0="100.0", legs=[{"d": "3600.0", "dh": "-30.0", "f": "80.0"},
                                          {"d": "0.0", "dh": "-10.0", "f": "70.0"}])
    # altitudes 70, 60; floors 80, 70 -> below by 10 on each leg
    cc = K.cliff_check(inst)
    assert not cc["ok"] and cc["shortfall"] == Fraction(10) and cc["legs_below"] == [0, 1]
    lw = K.lawful(inst)
    assert lw["clause_broken"] == "cliff" and lw["shortfall"] == 10
    inst_w = const_inst(W="10.00")   # W = va breaks the strict wind limit
    lw = K.lawful(inst_w)
    assert lw["clause_broken"] == "wind-limit" and lw["shortfall"] == 0 and not lw["margin_defined"]
    inst_w2 = const_inst(W="12.00")
    assert K.lawful(inst_w2)["shortfall"] == 2


def cubic_inst(**over):
    base = {"id": "TQ", "form": "cubic", "E0": "100.000", "r": "0.2", "va": "10.00", "W": "3.00",
            "a": "100.0", "b": "0.1000", "c": "0.0100",
            "waypoints": [["0.0", "0.0"], ["3600.0", "0.0"]], "legs": [{"dh": "0.0"}]}
    base.update(over)
    return K.read_instance(base)


def test_cubic_hand_worked_ends():
    # v* = (a/(2b))^(1/3) = 500^(1/3) ~ 7.94, inside [7, 13]
    inst = cubic_inst()
    we = K.worst_end_cubic(inst)
    assert we["vstar_inside"]
    assert we["Klo"] == Fraction(100, 7) + Fraction(49, 10)         # 19.1857...
    assert we["Khi"] == Fraction(100, 13) + Fraction(169, 10)       # 24.5923...
    assert we["end"].startswith("high")
    r = K.least_margin_cubic(inst)
    # d = 3600 exactly, so energy = Khi = 3197/130 Wh and margin = 100 - 3197/130
    expect = K.dec(Fraction(100) - Fraction(3197, 130), 60)
    assert abs(r["least_margin"] - expect) < Decimal("1e-55")
    assert r["worst_wind"] == [Fraction(3)]


def test_cubic_three_four_five():
    inst = cubic_inst(waypoints=[["0.0", "0.0"], ["3.0", "4.0"]])
    assert K.leg_lengths(inst)[0] == Decimal(5)
    m = K.margin_cubic(inst, [Fraction(3)])
    expect = K.dec(Fraction(100) - Fraction(5) * Fraction(3197, 130) / 3600, 60)
    assert abs(m - expect) < Decimal("1e-55")


def test_cubic_vstar_outside():
    # a = 100, b = 0.0001 -> v*^3 = 500000, v* ~ 79 > 13: energy decreasing in v, headwind worst
    inst = cubic_inst(b="0.0001")
    we = K.worst_end_cubic(inst)
    assert not we["vstar_inside"] and we["end"].startswith("low")
    # a = 1, b = 0.1 -> v*^3 = 5, v* ~ 1.7 < 7: energy increasing, tailwind worst
    inst2 = cubic_inst(a="1.0")
    we2 = K.worst_end_cubic(inst2)
    assert not we2["vstar_inside"] and we2["end"].startswith("high")


def test_claimed_margin():
    assert K.claimed_margin_right(Fraction(55), "55.000000000000")
    assert not K.claimed_margin_right(Fraction(55), "55.001")
    assert K.claimed_margin_right(Decimal("12.5"), "12.500000000001")
    assert not K.claimed_margin_right(None, "1")


def test_rat():
    assert K.rat(Fraction(6, 4)) == "3/2"
    assert K.rat(Fraction(5)) == "5/1"
    assert K.F("3/2") == Fraction(3, 2) and K.F("0.25") == Fraction(1, 4)
