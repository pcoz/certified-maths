"""The HiGHS servant, and exact linear solving in fractions.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

The problems come from lp_problems.py, and each has its answer known by construction or by listing every
corner.  A test that calls HiGHS is skipped, with its reason, when highspy is not installed.  When the
environment variable CERTIFIED_MATHS_TALLY names a file, the tests write to it, as JSON, the route the servant
took on each problem and the times.
"""
import ast
import importlib
import importlib.util
import json
import os
import random
import sys
import time
from collections import Counter
from fractions import Fraction

import pytest

from certified_maths import certify as C, exact_linear as EL, servant_highs as H, servant_lp, servants as S
import lp_problems as LPP

PKG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "certified_maths")
HAVE_HIGHS = importlib.util.find_spec("highspy") is not None
needs_highs = pytest.mark.skipif(not HAVE_HIGHS, reason="HiGHS is not installed (pip install highspy); "
                                                         "the servant's answers cannot be tested without it")
SEED = 20261214
TALLY = {"routes": {}, "timings": None, "damaged": None}
Q = Fraction


@pytest.fixture(scope="module", autouse=True)
def _write_tally():
    yield
    path = os.environ.get("CERTIFIED_MATHS_TALLY")
    if path:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(TALLY, f, indent=1, sort_keys=True, default=str)


def _count(test, trace):
    TALLY["routes"].setdefault(test, Counter())[trace.get("route", "none")] += 1
    if trace.get("repair_tried"):
        TALLY["routes"][test]["repair tried"] += 1


def _dot(u, v):
    return sum(a * b for a, b in zip(u, v))


# ---------------------------------------------------------------- no new requirement

def _module_names():
    return ["certified_maths" + ("" if f == "__init__.py" else "." + f[:-3])
            for f in sorted(os.listdir(PKG)) if f.endswith(".py")]


def test_without_highspy_every_module_imports_and_the_servant_reports(monkeypatch):
    monkeypatch.setitem(sys.modules, "highspy", None)          # an import of highspy now fails
    for name in _module_names():
        importlib.import_module(name)
    res = H.solve([["1"], ["-1"]], ["1", "0"], ["1"])
    assert res[0] == "failed"
    assert "HiGHS is not installed" in res[1] and "pip install highspy" in res[1]
    q = LPP.question([[Q(1)], [Q(-1)]], [Q(1), Q(0)], [Q(1)])
    p = S.ask(H, q)
    assert p["kind"] == "failed" and "HiGHS is not installed" in p["said"]
    o = S.check(q, p)
    assert o["verdict"] == "report" and o["earned"] is None


def test_new_files_import_only_the_standard_library_at_top_level():
    allowed_relative = {"certify", "servant_lp", "exact_linear"}
    for f in ("exact_linear.py", "servant_highs.py"):
        tree = ast.parse(open(os.path.join(PKG, f), encoding="utf-8").read())
        for node in tree.body:
            if isinstance(node, ast.Import):
                for a in node.names:
                    assert a.name.split(".")[0] in sys.stdlib_module_names, f"{f} imports {a.name} at top level"
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    names = {node.module} if node.module else {a.name for a in node.names}
                    assert names <= allowed_relative, f"{f} imports .{names}"
                else:
                    assert node.module.split(".")[0] in sys.stdlib_module_names or node.module == "__future__", \
                        f"{f} imports {node.module} at top level"
    tree = ast.parse(open(os.path.join(PKG, "exact_linear.py"), encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)) and not getattr(node, "level", 0):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module]
            for m in mods:
                assert m.split(".")[0] in sys.stdlib_module_names or m == "__future__", f"exact_linear imports {m}"


# ---------------------------------------------------------------- exact linear solving

def test_square_systems_are_solved_exactly_and_singular_ones_reported():
    rnd = random.Random(SEED + 7)
    solved = singular = 0
    for i in range(500):
        n = 1 + i % 60
        sing = i % 5 == 4
        M, r, z0 = LPP.square_system(rnd, n, frac=i % 2 == 1, singular=sing)
        z = EL.solve(M, r)
        if sing:
            assert z is None, f"system {i} of rank below {n} was given a unique solution"
            singular += 1
        else:
            assert z is not None, f"system {i} of full rank was reported as having no unique solution"
            assert all(_dot(row, z) == ri for row, ri in zip(M, r))
            assert z == z0
            solved += 1
    assert solved == 400 and singular == 100


def test_a_basis_of_the_solutions_of_a_homogeneous_system():
    rnd = random.Random(SEED + 77)
    for i in range(200):
        rows, cols = rnd.randint(1, 40), rnd.randint(1, 40)
        k = rnd.randint(0, min(rows, cols))
        M = LPP.wide_system(rnd, rows, cols, k, frac=i % 2 == 1) if k else [[Q(0)] * cols for _ in range(rows)]
        rk = LPP.rank(M, cols)
        B = EL.nullspace(M)
        assert len(B) == cols - rk
        for v in B:
            assert len(v) == cols and any(v)
            assert all(_dot(row, v) == 0 for row in M)
        if B:
            assert LPP.rank(B, cols) == len(B)


def test_rectangular_systems_and_independent_rows():
    rnd = random.Random(SEED + 777)
    for i in range(100):
        rows, cols = rnd.randint(1, 25), rnd.randint(1, 25)
        k = rnd.randint(1, min(rows, cols))
        M = LPP.wide_system(rnd, rows, cols, k, frac=i % 2 == 0)
        z0 = [LPP.entry(rnd, True) for _ in range(cols)]
        r = [_dot(row, z0) for row in M]
        out = EL.solve_any(M, r)
        assert out is not None
        z, B = out
        assert all(_dot(row, z) == ri for row, ri in zip(M, r))
        assert len(B) == cols - LPP.rank(M, cols)
        # a right-hand side outside the column space has no solution
        if LPP.rank(M, cols) < rows:
            for _ in range(20):
                bad = [ri + LPP.entry(rnd) for ri in r]
                if LPP.rank([row + [bi] for row, bi in zip(M, bad)], cols + 1) > LPP.rank(M, cols):
                    assert EL.solve_any(M, bad) is None
                    break
        order = list(range(rows))
        rnd.shuffle(order)
        chosen = EL.independent_rows(M, order)
        assert len(chosen) == LPP.rank(M, cols)
        assert LPP.rank([M[j] for j in chosen], cols) == len(chosen)
        assert chosen == [j for j in order if j in chosen]          # taken in the order given


# ---------------------------------------------------------------- solvable problems

@needs_highs
def test_small_problems_equal_the_best_corner():
    rnd = random.Random(SEED + 2)
    for i in range(300):
        n = 2 + i % 11
        A, b, c, best = LPP.small_solvable(rnd, n, frac=i % 3 == 0)
        assert best is not None
        trace = {}
        res = H.solve(A, b, c, trace)
        _count("solvable, small", trace)
        assert res[0] == "optimal", f"problem {i}: {res}"
        v = C.check_lp_optimum(A, b, c, res[1], res[2])
        assert v["verdict"] == "accepted", f"problem {i}: {v}"
        assert C.parse_q(v["bound"]) == best and res[3] == best


@needs_highs
def test_large_problems_are_all_accepted():
    rnd = random.Random(SEED + 22)
    sizes = [20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 150]
    for i in range(60):
        n = sizes[i % len(sizes)]
        A, b, c, _ = LPP.solvable(rnd, n, rnd.randint(2 * n, 3 * n), frac=i % 4 == 0)
        trace = {}
        res = H.solve(A, b, c, trace)
        _count("solvable, large", trace)
        assert res[0] == "optimal", f"problem {i} ({n} variables): {res[:1]} {res[1] if len(res) == 2 else ''}"
        v = C.check_lp_optimum(A, b, c, res[1], res[2])
        assert v["verdict"] == "accepted", f"problem {i}: {v['refusal']}"


# ---------------------------------------------------------------- problems with no solution

@needs_highs
def test_impossible_problems_get_multipliers_the_core_accepts():
    rnd = random.Random(SEED + 3)
    for i in range(300):
        n = 2 + i % 39
        k = rnd.randint(2, min(n + 1, 8))
        A, b, y0 = LPP.impossible(rnd, n, k, rnd.randint(0, 2 * n), frac=i % 3 == 0)
        c = [LPP.entry(rnd) for _ in range(n)]
        trace = {}
        res = H.solve(A, b, c, trace)
        _count("no solution", trace)
        assert res[0] == "infeasible", f"problem {i}: {res[0]} {res[1] if len(res) == 2 else ''}"
        v = C.check_farkas(A, b, res[1])
        assert v["verdict"] == "accepted", f"problem {i}: {v['refusal']}"


# ---------------------------------------------------------------- damaged output from HiGHS

def _damage(kind, rnd):
    """A wrapper for one of the servant's readers of HiGHS's output, damaged in the named way."""
    def tight_swap(read):
        def f(h):
            st = list(read(h))
            nb = [i for i, s in enumerate(st) if not s]
            bs = [i for i, s in enumerate(st) if s]
            if nb and bs:
                i, j = rnd.choice(nb), rnd.choice(bs)
                st[i], st[j] = True, False
            return st
        return f

    def tight_drop(read):
        def f(h):
            st = list(read(h))
            nb = [i for i, s in enumerate(st) if not s]
            if nb:
                st[rnd.choice(nb)] = True
            return st
        return f

    def tight_add(read):
        def f(h):
            st = list(read(h))
            bs = [i for i, s in enumerate(st) if s]
            if bs:
                st[rnd.choice(bs)] = False
            return st
        return f

    def off_by_one(read):
        def f(h):
            v = read(h)
            if v is None:
                return v
            v = list(v)
            if v:
                v[rnd.randrange(len(v))] += 1.0
            return v
        return f

    def sign(read):
        def f(h):
            v = read(h)
            if v is None:
                return v
            v = list(v)
            nz = [i for i, a in enumerate(v) if a != 0]
            if nz:
                i = rnd.choice(nz)
                v[i] = -v[i]
            return v
        return f

    def status(read):
        def f(h):
            s = read(h)
            return {"optimal": "infeasible", "infeasible": "optimal"}.get(s, s)
        return f

    return {"tight set swapped": ("_read_row_basic", tight_swap),
            "tight set one short": ("_read_row_basic", tight_drop),
            "tight set one over": ("_read_row_basic", tight_add),
            "point off by one": ("_read_point", off_by_one),
            "duals off by one": ("_read_row_duals", off_by_one),
            "ray with a wrong sign": ("_read_ray", sign),
            "ray off by one": ("_read_ray", off_by_one),
            "status wrong": ("_read_status", status)}[kind]


H4_KINDS = ["tight set swapped", "tight set one short", "tight set one over", "point off by one",
            "duals off by one", "ray with a wrong sign", "ray off by one", "status wrong"]


@needs_highs
def test_damaged_output_never_yields_a_wrong_accepted_answer(monkeypatch):
    rnd = random.Random(SEED + 4)
    outcomes = Counter()
    for i in range(200):
        kind = H4_KINDS[i % len(H4_KINDS)]
        impossible = kind.startswith("ray") or (kind == "status wrong" and i % 2 == 0)
        small = (i // len(H4_KINDS)) % 2 == 0
        if impossible:
            n = rnd.randint(2, 8) if small else rnd.randint(13, 25)
            A, b, _ = LPP.impossible(rnd, n, rnd.randint(2, min(n + 1, 6)), rnd.randint(0, n), frac=i % 3 == 0)
            c, truth = [LPP.entry(rnd) for _ in range(n)], None
        elif small:
            n = rnd.randint(2, 8)
            A, b, c, truth = LPP.small_solvable(rnd, n, frac=i % 3 == 0)
        else:
            n = rnd.randint(13, 25)
            A, b, c, truth = LPP.overdetermined(rnd, n, rnd.randint(0, 3), frac=i % 3 == 0)
        name, wrap = _damage(kind, rnd)
        with monkeypatch.context() as mp:
            mp.setattr(H, name, wrap(getattr(H, name)))
            trace = {}
            res = H.solve(A, b, c, trace)
        _count("damaged output", trace)
        if res[0] == "optimal":
            v = C.check_lp_optimum(A, b, c, res[1], res[2])
            if v["verdict"] == "accepted":
                assert truth is not None and C.parse_q(v["bound"]) == truth, f"run {i} ({kind}): a wrong optimum"
                outcomes[(kind, "accepted, true")] += 1
            else:
                outcomes[(kind, "refused")] += 1
        elif res[0] == "infeasible":
            v = C.check_farkas(A, b, res[1])
            if v["verdict"] == "accepted":
                assert truth is None, f"run {i} ({kind}): multipliers accepted for a solvable problem"
                outcomes[(kind, "accepted, true")] += 1
            else:
                outcomes[(kind, "refused")] += 1
        else:
            assert res[0] in ("unbounded", "failed") and isinstance(res[1], str)
            outcomes[(kind, "report")] += 1
    TALLY["damaged"] = {"%s: %s" % k: v for k, v in sorted(outcomes.items())}
    assert sum(outcomes.values()) == 200


# ---------------------------------------------------------------- awkward problems

def _accepted_or_report(A, b, c, res, best, label):
    if res[0] == "optimal":
        v = C.check_lp_optimum(A, b, c, res[1], res[2])
        assert v["verdict"] == "accepted", f"{label}: a claim the core refuses: {v['refusal']}"
        if best is not None:
            assert C.parse_q(v["bound"]) == best, f"{label}: value {v['bound']}, the best is {best}"
        return "accepted"
    if res[0] == "infeasible":
        v = C.check_farkas(A, b, res[1])
        assert v["verdict"] == "accepted", f"{label}: a claim the core refuses: {v['refusal']}"
        assert best is None, f"{label}: multipliers for a solvable problem were accepted"
        return "accepted"
    assert res[0] in ("unbounded", "failed") and isinstance(res[1], str) and res[1], label
    return "report"


@needs_highs
def test_awkward_problems_get_an_accepted_answer_or_a_plain_report():
    rnd = random.Random(SEED + 5)
    seen = Counter()
    for i in range(160):
        kind = ("repeated", "several best", "more tight than variables", "no upper limit")[i % 4]
        n = 2 + (i // 4) % 19
        frac = i % 3 == 0
        if kind == "repeated":
            A, b, c, best = LPP.repeated(rnd, min(n, 8), frac)
        elif kind == "several best":
            A, b, c, best = LPP.several_best(rnd, n, frac)
        elif kind == "more tight than variables":
            A, b, c, best = LPP.overdetermined(rnd, n, rnd.randint(1, 4), frac)
        else:
            A, b, c = LPP.unbounded(rnd, n, n + rnd.randint(0, n), frac)
            best = None
        trace = {}
        try:
            res = H.solve(A, b, c, trace)
        except Exception as ex:                      # the statement under test: it never raises
            pytest.fail(f"problem {i} ({kind}) raised {ex!r}")
        _count("awkward: " + kind, trace)
        out = _accepted_or_report(A, b, c, res, best, f"problem {i} ({kind})")
        if kind == "no upper limit":
            assert out == "report" and "unbounded" in res[1].lower()
            q = LPP.question(A, b, c)
            assert S.check(q, S.ask(H, q))["verdict"] == "report"
        else:
            assert out == "accepted", f"problem {i} ({kind}): {res}"
        seen[(kind, out)] += 1
    assert sum(seen.values()) == 160


# ---------------------------------------------------------------- agreement with the package's own solver

def _same(r1, r2):
    return (r1["verdict"], r1["earned"], r1["bound"]) == (r2["verdict"], r2["earned"], r2["bound"])


@needs_highs
def test_both_servants_agree_alone_and_through_the_contract():
    rnd = random.Random(SEED + 6)
    kinds = Counter()
    for i in range(200):
        n = 2 + i % 9
        sel = i % 10
        if sel < 6:
            A, b, c, _ = LPP.solvable(rnd, n, n + rnd.randint(2, n + 2), frac=i % 3 == 0)
            q = LPP.question(A, b, c)
        elif sel < 9:
            A, b, _ = LPP.impossible(rnd, n, rnd.randint(2, min(n + 1, 6)), rnd.randint(0, n), frac=i % 3 == 0)
            q = LPP.question(A, b)
        else:
            A, b, c = LPP.unbounded(rnd, n, n + 3, frac=i % 3 == 0)
            q = LPP.question(A, b, c)
        p_lp, p_h = S.ask(servant_lp, q), S.ask(H, q)
        r_lp, r_h = S.check(q, p_lp), S.check(q, p_h)
        assert _same(r_lp, r_h), f"problem {i}: {r_lp['verdict']} {r_lp['bound']} beside {r_h['verdict']} {r_h['bound']}"
        for pair in ([p_lp, p_h], [p_h, p_lp]):
            got = S.compete(q, pair)
            if r_lp["verdict"] == "accepted":
                assert got["taken"] is not None and _same(got["taken"][1], r_lp)
            else:
                assert got["taken"] is None
        kinds[r_lp["verdict"]] += 1
    assert kinds["accepted"] >= 180 and kinds["report"] == 20


# ---------------------------------------------------------------- times

@needs_highs
def test_times():
    rnd = random.Random(SEED + 8)
    rows = []
    for n in (4, 8, 12, 20, 40, 80, 150):
        count = 5 if n <= 80 else 3
        t_serv = t_rebuild = t_highs = t_own = 0.0
        for _ in range(count):
            A, b, c, _ = LPP.solvable(rnd, n, 4 * n)
            trace = {}
            t0 = time.perf_counter()
            res = H.solve(A, b, c, trace)
            t_serv += time.perf_counter() - t0
            _count("times", trace)
            assert res[0] == "optimal" and C.check_lp_optimum(A, b, c, res[1], res[2])["verdict"] == "accepted"
            t_rebuild += trace["rebuild_seconds"]
            t_highs += trace["highs_seconds"]
            if n <= 12:
                t0 = time.perf_counter()
                own = servant_lp.solve(A, b, c)
                t_own += time.perf_counter() - t0
                assert own[0] == "optimal" and own[3] == res[3]
        rows.append({"variables": n, "rows": 4 * n, "problems": count,
                     "servant seconds": round(t_serv / count, 4), "HiGHS seconds": round(t_highs / count, 4),
                     "exact rebuild seconds": round(t_rebuild / count, 4),
                     "own solver seconds": round(t_own / count, 4) if n <= 12 else None})
    TALLY["timings"] = rows
