"""servants: the contract for the mathematical servants.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

This file holds the schema reader, the dispatch to the core's checkers, the refusal record and the binding record.
It makes no verdict on the mathematics; every such verdict is certify.py's.  It is trusted for one thing: that the
evidence given to the core is evidence for the question that was asked.  One rule governs it.

    Evidence may complete a question.  It may not change it.

So a proposal cannot give another figure for a quantity the question fixes, leave the range asked about, answer with
a kind of answer that the question does not ask for, or weaken a law beyond what the question allows.  Two answers are
combined only where both are about the same quantity.

The question a servant receives, a dict:
    form           value | bound | model | none | lemma | check   (a question that gives `question` in place of
                   `form` is refused with a pointer to `form`)
    unknowns       [{"name": <a definition, quantity or variable>, "over": "min"|"max"|"range",
                     "optimum": "max"|"min", "vars": [...],            (a linear optimum)
                     "integral": {"var": v}, "root": {"var": v}}, ...]
    held           {quantity: "n/d"}, in each quantity's declared unit
    laws           the declaration: {"quantities": {name: unit}, "definitions": [...], "laws": [...]}
    constraints    the names of the laws a model or a none is about (default: every law)
    world          {variable: [lo, hi]}, each end "n/d" or an expression in the held quantities
    would_settle   {"width": "n/d"} | {"threshold": "n/d", "holds_if": ">="} | {"certificate": kind} | ...
    budget         {"seconds": s, "steps": n}
    outcome        for `check` only: {"held": {...the plan...}, "claims": {target: "n/d"}, "proposer": name}
    tolerance      for claimed values: {"relative": "n/d", "absolute": "n/d"}, either or
                   both; the absolute part in the claimed target's unit.  A declaration may carry it too (its
                   own "tolerance"); the question's, where stated, is used.  With none, a claim must be exact.
    delta          for a model or a none: the most, "n/d" in SI units, by which a law may be missed and the point still
                   count.  Only the question can allow this.  Without it a point that breaks a law is refused, whatever
                   the proposal says.  With it a none has to show that no point comes within that amount either
    finite_world   {variable: [value, ...]}: the choices the core may go through itself for a "none"

The proposal a servant returns: servant, version, kind, claim, claimed_standing,
certificate_object, cost, said.  Every other field is listed as ignored and never read; `said` is listed and
never read.  A proposal claiming UNDECIDED is refused (UNDECIDED is the core's word).
"""
from __future__ import annotations

import copy
import time

from . import certify as C

FORMAT = "certified-maths-record/1"
FORMS = {"value", "bound", "model", "none", "lemma", "check"}
KINDS = {"value", "model", "bound", "proof", "none", "refused", "timed_out", "failed"}
ANSWERING = {"value", "model", "bound", "proof", "none"}
PROPOSAL_FIELDS = {"servant", "version", "kind", "claim", "claimed_standing", "certificate_object", "cost", "said"}
QUESTION_FIELDS = {"form", "unknowns", "held", "laws", "constraints", "world", "would_settle", "budget",
                   "outcome", "line", "tolerance", "delta", "finite_world"}
STANDINGS = {"EXACT", "MEASURED", "UNDECIDED"}
_RANK = {"UNDECIDED": 0, "MEASURED": 1, "EXACT": 2}


# what each kind of question may be answered with; a "none" to an optimum says that the laws cannot be met
_ANSWERS = {"value": {"value", "bound"}, "extreme": {"value", "bound"}, "every": {"bound"},
            "optimum": {"value", "none"}, "root": {"bound"}, "integral": {"bound"}, "point": {"model", "none"}}
_MALFORMED = (Exception,)      # what reading an outside source's data may raise; it is always refused, never passed on


class ContractFault(Exception):
    pass


def _asks(q):
    """What a question asks for, as a key of _ANSWERS."""
    u = (q.get("unknowns") or [{}])[0]
    if q["form"] in ("model", "none"):
        return "point"
    for k in ("optimum", "root", "integral"):
        if k in u:
            return k
    if "over" in u:
        return "every" if u["over"] == "range" else "extreme"
    return "value" if q["form"] == "value" else "every"


# ---------------------------------------------------------------- the refusal record

def _request(checked, law=None, given=None, amount=None, step=None, detail="", would_settle=None):
    return {"checked": checked,
            "why": {"law": law, "given": given, "amount": amount, "step": step, "detail": detail},
            "corrections": [],
            "search": "not searched (the search for a smallest correction is not part of this package)",
            "would_settle": would_settle}


def _from_core(ref):
    """A core refusal dict as a request record: what was checked, why, and what would settle it."""
    w = ref.get("why") or {}
    return _request(ref.get("checked"), w.get("law"), w.get("given"), w.get("amount"), w.get("step"),
                    w.get("detail", ""), ref.get("would_settle"))


# ---------------------------------------------------------------- validation

def _roles(q):
    """A question is consistent before any evidence is considered: each quantity has one part in it.  It is fixed
    (held), or ranges (world), or has choices (finite_world); and what is to be found is none of the first.  Returns
    the fault in words, or None."""
    held, world, choices = (q.get(k) or {} for k in ("held", "world", "finite_world"))
    if not isinstance(choices, dict) or not all(isinstance(xs, list) and xs for xs in choices.values()):
        return "finite_world gives each quantity a list of choices"
    point = q["form"] in ("model", "none")
    if choices and not point:
        return "choices are for a question about a point that meets the laws"
    if q.get("delta") is not None and not point:
        return "a delta is for a question about a point that meets the laws"
    sought = set()
    for u in q.get("unknowns", []):
        if point:
            sought.add(u.get("name"))
        if "optimum" in u:
            if not isinstance(u.get("vars"), list) or not u["vars"] or len(set(u["vars"])) != len(u["vars"]):
                return "an optimum names its variables in vars, each once"
            sought |= set(u["vars"])
    for names, first, others in ((held, "fixed in held", ((world, "a range in world"), (choices, "choices in finite_world"),
                                                          (sought, "something to be found"))),
                                 (world, "given a range in world", ((choices, "choices in finite_world"),))):
        for other, said in others:
            both = sorted(set(names) & set(other), key=str)
            if both:
                return f"{both[0]!r} is {first}, and it is {'' if 'to be' in said else 'given '}{said} as well"
    return None


def validate_question(q):
    """(compiled declaration, None) or (None, a request record naming what is wrong)."""
    try:
        return _validate_question(q)
    except _MALFORMED as ex:
        return None, _request("question schema", detail=f"the question cannot be read: {ex!r}")


def _validate_question(q):
    if not isinstance(q, dict):
        return None, _request("question schema", detail="a question is an object")
    if "question" in q and "form" not in q:
        return None, _request("question schema", step="form",
                              detail="the field for the form asked is `form`; `question` holds the question asked in "
                                     "words")
    if q.get("form") not in FORMS:
        return None, _request("question schema", step="form", detail=f"form {q.get('form')!r} is not one of {sorted(FORMS)}")
    if q["form"] == "check" and not isinstance(q.get("outcome"), dict):
        return None, _request("question schema", step="outcome", detail="a check question carries the outcome")
    if not isinstance(q.get("unknowns", []), list) or not all(isinstance(u, dict) for u in q.get("unknowns", [])):
        return None, _request("question schema", step="unknowns", detail="unknowns is a list of objects")
    for u in q.get("unknowns", []):
        if u.get("over", "min") not in ("min", "max", "range"):
            return None, _request("question schema", step="over", detail=f"over {u['over']!r} is not min, max or range")
        if u.get("optimum", "max") not in ("min", "max"):
            return None, _request("question schema", step="optimum", detail=f"optimum {u['optimum']!r} is not min or max")
    for k in ("held", "world"):
        if not isinstance(q.get(k) or {}, dict):
            return None, _request("question schema", step=k, detail=f"{k} is an object")
    fault = _roles(q)
    if fault is not None:
        return None, _request("question schema", step="the question", detail=fault)
    try:
        D = C.compile_decl(q.get("laws"))
        D.held_si(q.get("held"))
        box = D.box(q.get("held"), q.get("world"))
        for u in q.get("unknowns", []):
            for k in ("root", "integral"):
                if k in u and (not isinstance(u[k], dict) or u[k].get("var") not in box):
                    return None, _request("question schema", step=k,
                                          detail=f"the range over which the {k} is asked for is not given in world")
        for v, xs in (q.get("finite_world") or {}).items():
            if v not in D.q:
                raise C.Refused("question schema", step="finite_world", detail=f"{v!r} is not a declared quantity")
            for x in xs:
                C.parse_q(x)
        if q.get("delta") is not None and C.parse_q(q["delta"]) < 0:
            raise C.Refused("question schema", step="delta", detail="a delta is not negative")
        C.parse_tolerance(q.get("tolerance"))
        if isinstance(q.get("laws"), dict):
            C.parse_tolerance(q["laws"].get("tolerance"))
        for n in q.get("constraints") or []:
            if n not in D.laws:
                raise C.Refused("question schema", law=n, detail="a constraint names no declared law")
    except C.Refused as ex:
        return None, _from_core(ex.as_refusal())
    return D, None


def validate_proposal(p):
    """(clean proposal, ignored field names, None) or (None, ignored, a request record)."""
    if not isinstance(p, dict):
        return None, [], _request("proposal schema", detail="a proposal is an object")
    ignored = sorted(k for k in p if k not in PROPOSAL_FIELDS)
    if "said" in p:
        ignored.append("said")
    clean = {k: p[k] for k in PROPOSAL_FIELDS - {"said"} if k in p}
    if not isinstance(clean.get("servant"), str) or not isinstance(clean.get("version"), str):
        return None, ignored, _request("proposal schema", step="servant", detail="servant and version are strings")
    for k in ("certificate_object", "cost"):
        if clean.get(k) is not None and not isinstance(clean[k], dict):
            return None, ignored, _request("proposal schema", step=k, detail=f"{k} is an object")
    if not isinstance(clean.get("kind"), str) or clean["kind"] not in KINDS:
        return None, ignored, _request("proposal schema", step="kind", detail=f"kind {clean.get('kind')!r} is not one of {sorted(KINDS)}")
    if clean["kind"] in ANSWERING:
        cs = clean.get("claimed_standing")
        if cs == "UNDECIDED":
            return None, ignored, _request("proposal schema", step="claimed_standing",
                                           detail="UNDECIDED is the core's word; a servant claims EXACT or MEASURED")
        if cs not in ("EXACT", "MEASURED"):
            return None, ignored, _request("proposal schema", step="claimed_standing", detail=f"{cs!r} is not a standing a servant may claim")
    try:
        _check_rationals(clean.get("claim"))
    except C.Refused as ex:
        return None, ignored, _from_core(ex.as_refusal())
    except RecursionError:
        return None, ignored, _request("proposal schema", step="claim", detail="the claim is nested too deeply")
    return clean, ignored, None


def _check_rationals(x):
    """Every number in a claim is a rational string; a float is refused."""
    if isinstance(x, float):
        raise C.Refused("rational form", detail=f"{x!r} is a floating-point number; it binds nothing")
    if isinstance(x, dict):
        for v in x.values():
            _check_rationals(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _check_rationals(v)
    elif isinstance(x, str) and C._QRE.match(x):
        C.parse_q(x)


# ---------------------------------------------------------------- the dispatch: question + proposal -> the core's check

def _result(verdict, earned, claimed, check, bound, request, fact_kind, ignored, core=None):
    return {"verdict": verdict, "earned": earned, "claimed": claimed, "check": check, "bound": bound,
            "request": request, "fact_kind": fact_kind, "ignored": ignored, "core": core}


def _report(claimed, ignored, why, would_settle, check="none: not checkable"):
    return _result("report", None, claimed, check, None, {"why": why, "would_settle": would_settle},
                   "report", ignored)


def check(question, proposal):
    """The core's check of one proposal against one question.  Returns the outcome record:
    verdict accepted | refused | undecided | report; earned (the core's standing) beside claimed.  A question or a
    proposal that cannot be read is refused, whatever is wrong with it."""
    try:
        return _check(question, proposal)
    except _MALFORMED as ex:
        return _result("refused", None, None, "contract", None,
                       _request("contract", detail=f"the question or the proposal cannot be read: {ex!r}"), None, [])


def _check(question, proposal):
    D, qref = validate_question(question)
    if qref is None and question["form"] == "check":
        qref = _request("question schema", step="form", detail="a question of the form check goes to check_outcome")
    if qref is not None:
        return _result("refused", None, None, "question schema", None, qref, None, [])
    p, ignored, pref = validate_proposal(proposal)
    if pref is not None:
        return _result("refused", None, (proposal or {}).get("claimed_standing") if isinstance(proposal, dict) else None,
                       "proposal schema", None, pref, None, ignored)
    kind, claim, cert = p["kind"], p.get("claim"), p.get("certificate_object") or {}
    claimed = p.get("claimed_standing")
    held, world = question.get("held") or {}, question.get("world") or {}
    cons = question.get("constraints")
    u = (question.get("unknowns") or [{}])[0]
    if kind in ("refused", "timed_out", "failed"):
        return _report(claimed, ignored, f"the servant returned {kind}", "a servant that answers, or the core's own exhaustion")
    if kind == "proof":
        return _report(claimed, ignored, "a proof term, and the core has no check for that kind of answer",
                       "an answer of a kind the core checks")
    asked = _asks(question)
    if kind not in _ANSWERS[asked]:
        return _result("refused", None, claimed, "contract", None,
                       _request("contract", step="the question",
                                detail=f"the question asks for {_ASKED[asked]}, and the proposal is a {kind!r}"),
                       None, ignored)
    if kind == "none" and not cert:
        ch = question.get("finite_world")
        if ch:
            r = C.exhaust(D, cons, held, ch, delta=question.get("delta"))
            if r["verdict"] == "accepted":
                if r["bound"] == "none":
                    return _result("accepted", "EXACT", claimed, r["check"] + " (the core's own)", "none", None,
                                   "certified", ignored, r)
                return _result("refused", None, claimed, r["check"] + " (the core's own)", None,
                               _request(r["check"], given=r["bound"], step="exhaustion",
                                        detail="the core's exhaustion finds a model; the none is false"),
                               None, ignored, r)
        return _report(claimed, ignored, "a none with no certificate object",
                       "a certificate of absence (multipliers for linear laws, a cover of refuted pieces on a box)")
    try:
        r = _dispatch(D, question, kind, claim, cert, held, world, cons, u)
    except C.Refused as ex:
        r = {"verdict": "refused", "standing": None, "check": ex.checked, "bound": None,
             "refusal": ex.as_refusal(), "request": None}
    except ContractFault as ex:
        return _result("refused", None, claimed, "contract", None, _request("contract", detail=str(ex)), None, ignored)
    except _MALFORMED as ex:
        return _result("refused", None, claimed, "contract", None,
                       _request("contract", step="certificate_object",
                                detail=f"the claim or its evidence cannot be read: {ex!r}"), None, ignored)
    if r["verdict"] == "refused":
        return _result("refused", None, claimed, r["check"], None, _from_core(r["refusal"]), None, ignored, r)
    if r["verdict"] == "undecided":
        return _result("undecided", "UNDECIDED", claimed, r["check"], None, r["request"], "report", ignored, r)
    earned = r["standing"]                  # the core's word; claimed is kept beside it
    bound = r["bound"]
    out = _result("accepted", earned, claimed, r["check"], bound, r.get("request"), "certified", ignored, r)
    ws = question.get("would_settle") or {}
    if "threshold" in ws and bound is not None and not isinstance(bound, dict) and bound != "none":
        d = C.decide_threshold(bound, ws["threshold"], ws.get("holds_if", ">="))
        out["threshold"] = d
        if d["verdict"] == "undecided":
            out["request"] = d["request"]
    return out


_ASKED = {"value": "a value", "extreme": "a least or greatest value", "every": "an interval that holds every value",
          "optimum": "a best value", "root": "an interval that holds a root",
          "integral": "an interval that holds an integral", "point": "a point that meets the laws, or that there is none"}


def _dispatch(D, q, kind, claim, cert, held, world, cons, u):
    name = u.get("name")
    if kind == "value":
        if "optimum" in u:
            lf = C.linear_form(D, held, u["vars"], cons, objective=name, sense=u["optimum"],
                               world=world)
            x = cert.get("x")
            if isinstance(x, dict):
                x = [x[v] for v in u["vars"]]
            r = C.check_lp_optimum(lf["A"], lf["b"], lf["c"], x or [], cert.get("y") or [], lf["c0"])
            if r["verdict"] == "accepted":
                val = C.parse_q(r["bound"]) * (1 if u["optimum"] == "max" else -1)
                if C.parse_q(claim) != val:
                    raise C.Refused(r["check"], law=name, amount=C.q2s(C.parse_q(claim) - val),
                                    detail=f"the claimed optimum differs from c^T x* by the amount (value {C.q2s(val)})")
                r["bound"] = C.q2s(val)
            return r
        if "over" in u:
            return C.check_extremum(D, name, held, world, claim, at=cert.get("at"), sense=u["over"])
        if cert.get("at"):
            raise C.Refused("contract", step="the question", given=cert["at"],
                            detail="the question asks for a value at the figures it gives, and the evidence gives others")
        return C.check_value(D, name, held, claim)
    if kind == "bound":
        if not (isinstance(claim, list) and len(claim) == 2):
            raise ContractFault("a bound's claim is [lo, hi]")
        if "integral" in u:
            var = u["integral"]["var"]
            return C.check_integral(D, name, var, held, cert.get("points") or [], claim, cert.get("enclosures"),
                                    over=D.box(held, world)[var])
        if "root" in u:
            var = u["root"]["var"]
            return C.check_root(D, name, var, held, claim, cert.get("newton_at"), within=D.box(held, world)[var])
        if "cover" not in cert:
            raise ContractFault("a bound's certificate object is its decomposition: a cover of pieces")
        return C.check_bound(D, name, held, world, claim, cert["cover"], of=u.get("over", "range"))
    if kind == "model":
        delta = cert.get("delta")
        if delta is not None and C.parse_q(delta) > C.parse_q(q.get("delta") or "0"):
            raise C.Refused("contract", step="the question", amount=C.q2s(C.parse_q(delta)),
                            detail="the evidence weakens the laws by this amount, which is more than the question allows")
        return C.check_model(D, cons, held, point=cert.get("point") if "box" not in cert else None,
                             box_model=cert.get("box"), world=world, delta=cert.get("delta"),
                             choices=q.get("finite_world"))
    if kind == "none":
        if "farkas" in cert:
            vars_ = [x["name"] for x in q.get("unknowns") or []]
            lf = C.linear_form(D, held, vars_, cons, world=world, delta=q.get("delta"))
            return C.check_farkas(lf["A"], lf["b"], cert["farkas"])
        if "cover" in cert:
            return C.check_none(D, cons, held, world, cert["cover"], delta=q.get("delta"))
        raise ContractFault("a none's certificate object is multipliers ('farkas') or a cover ('cover')")
    raise ContractFault(f"no check for kind {kind!r}")


def check_outcome(question):
    """The check form: the outcome carried in the question, whoever proposed it, is checked by the core."""
    D, qref = validate_question(question)
    if qref is None and question["form"] != "check":
        qref = _request("question schema", step="form", detail="check_outcome takes a question of the form check")
    if qref is not None:
        return _result("refused", None, None, "question schema", None, qref, None, [])
    o = question["outcome"]
    given, plan = question.get("held") or {}, o.get("held") or {}
    try:
        for v, x in plan.items():
            if v in (question.get("world") or {}):
                raise C.Refused("contract", step="the question", law=f"the range of {v}", given={v: x},
                                detail=f"the plan gives a figure for {v}, a condition that the question leaves open")
            if v in given and C.parse_q(x) != C.parse_q(given[v]):
                raise C.Refused("contract", step="the question", law=f"the figure given for {v}", given={v: x},
                                detail=f"the plan changes {v}, which the question fixes at {given[v]}")
        return _check_outcome(D, question, o, {**given, **plan})
    except C.Refused as ex:
        out = _result("refused", None, None, "contract", None, _from_core(ex.as_refusal()), None, [])
    except _MALFORMED as ex:
        out = _result("refused", None, None, "contract", None,
                      _request("contract", step="outcome", detail=f"the plan cannot be read: {ex!r}"), None, [])
    out["broken"], out["claims_wrong"], out["claims"] = [], [], None
    out["proposer"] = o.get("proposer")
    return out


def _check_outcome(D, question, o, held):
    tol = question.get("tolerance")
    if tol is None and isinstance(question.get("laws"), dict):
        tol = question["laws"].get("tolerance")
    r = C.check_outcome(D, held, question.get("world"), question.get("constraints"), o.get("claims"), tolerance=tol)
    if r["verdict"] == "accepted":
        out = _result("accepted", r["standing"], None, r["check"], r["bound"], None, "certified", [], r)
    elif r["verdict"] == "refused":
        out = _result("refused", None, None, r["check"], None, _from_core(r["refusal"]), None, [], r)
        out["broken"] = r["detail"].get("broken")
        out["claims_wrong"] = r["detail"].get("claims_wrong")
    else:
        out = _result("undecided", "UNDECIDED", None, r["check"], None, r["request"], "report", [], r)
    out["proposer"] = o.get("proposer")
    out["claims"] = (r.get("detail") or {}).get("claims")      # per claim: its standing and bound beside the certified
    return out


# ---------------------------------------------------------------- calling servants; competition

def ask(servant, question):
    """Call a servant (a callable or an object with .propose) on a question; time it; a crash is `failed`."""
    t0 = time.perf_counter()
    try:
        fn = servant.propose if hasattr(servant, "propose") else servant
        p = fn(copy.deepcopy(question))
        if not isinstance(p, dict):
            raise TypeError(f"the servant returned {type(p).__name__}, not a proposal")
        p = dict(p)
    except Exception as ex:   # an untrusted program may fail in any way
        p = {"servant": str(getattr(servant, "NAME", repr(servant))), "version": str(getattr(servant, "VERSION", "?")),
             "kind": "failed", "said": repr(ex)}
    cost = p.get("cost")
    p["cost"] = {**(cost if isinstance(cost, dict) else {}), "seconds": round(time.perf_counter() - t0, 6)}
    return p


def compete(question, proposals):
    """Several proposals to one question: every one checked and recorded; the first accepted at the strongest
    standing taken; two accepted intervals kept as their intersection with both named, where both hold the same
    quantity.  Two intervals that each hold a root may hold different roots, so those are never intersected.
    Agreement among unchecked nones promotes nothing."""
    records = [(p, check(question, p)) for p in proposals]
    acc = [(p, r) for p, r in records if r["verdict"] == "accepted"]
    taken = None
    if acc:
        best = max(_RANK[r["earned"]] for _, r in acc)
        taken = next((p, r) for p, r in acc if _RANK[r["earned"]] == best)
    inter = None
    same = bool(acc) and _asks(question) in ("value", "extreme", "every", "integral")
    ivs = [(p["servant"], r["bound"]) for p, r in acc if same and isinstance(r["bound"], list)]
    if len(ivs) >= 2:
        lo = max(C.parse_q(b[0]) for _, b in ivs)
        hi = min(C.parse_q(b[1]) for _, b in ivs)
        inter = {"interval": [C.q2s(lo), C.q2s(hi)], "from": [s for s, _ in ivs]}
    return {"taken": taken, "records": records, "intersection": inter}


# ---------------------------------------------------------------- binding an answer into a chain of steps

def _bound_key(u):
    name = u.get("name", "value")
    return name + {"min": "_least", "max": "_greatest", "range": "_range"}.get(u.get("over"), "")


def binding_record(k, question, proposal, outcome, on=(), grounds=(), line=None):
    """The record of one servant answer as a link in a chain of reasoning steps, in the format named by FORMAT:
    the source (servant, version, claimed and earned standing, the check, the core's hash) beside the
    certificate object (witness)."""
    question = question if isinstance(question, dict) else {}
    proposal = proposal if isinstance(proposal, dict) else {}
    us = question.get("unknowns")
    u = us[0] if isinstance(us, list) and us and isinstance(us[0], dict) else {}
    accepted = outcome["verdict"] == "accepted"
    return {
        "k": k, "kind": "servant", "format": FORMAT,
        "line": line or question.get("line") or f"{question.get('form')} of {u.get('name')}",
        "given": question.get("held") or {},
        "answer": (proposal or {}).get("claim"),
        "certificate": outcome["earned"] if accepted else "UNDECIDED",
        "extent": question.get("world") or {},
        "witness": (proposal or {}).get("certificate_object"),
        "request": outcome.get("request"),
        "bound": {_bound_key(u): outcome["bound"]} if accepted else None,
        "fact_kind": "certified" if accepted else ("refused" if outcome["verdict"] == "refused" else "report"),
        "on": list(on), "grounds": list(grounds),
        "source": {
            "servant": (proposal or {}).get("servant"), "version": (proposal or {}).get("version"),
            "claimed": outcome.get("claimed"), "check": outcome.get("check"),
            "earned": outcome["earned"] if accepted else None,
            "checked_by": C.core_id(), "cost": (proposal or {}).get("cost") or {},
        },
    }


def validate_link(link):
    """A servant link without source, or with source missing a field, is a format fault, so that no answer
    enters a chain without a record of who proposed it and how it was checked.  This reads the shape of the record
    only: it does not make the check again, and it does not show that the record has not been altered."""
    if not isinstance(link, dict):
        return "format fault: a record is an object"
    if link.get("kind") != "servant":
        return None
    s = link.get("source")
    if not isinstance(s, dict):
        return "format fault: a servant link without source"
    missing = [f for f in ("servant", "version", "claimed", "check", "earned", "checked_by", "cost") if f not in s]
    if missing:
        return f"format fault: source lacks {missing}"
    if link.get("certificate") not in STANDINGS:
        return "format fault: certificate is not a standing word"
    if link.get("certificate") == "UNDECIDED" and (link.get("bound") is not None or s.get("earned") is not None):
        return "format fault: an UNDECIDED link binds nothing (bound and earned are null)"
    return None
