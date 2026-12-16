"""text: the text forms of the interface: arithmetic expressions, amounts and linear constraints.

Copyright (c) 2026 Edward Chalk <edward.chalk@sapientronic.ai>. MIT licence; see LICENSE.

Untrusted: a reader of text.  It turns text into the package's structured form and does no arithmetic of its own
beyond reading numbers exactly.  Nothing is evaluated with Python's eval.

The text form
- Numbers are whole numbers ("12"), decimals ("2.5"), numbers with a power of ten ("1e3", "2.5e-1") and fractions
  written without spaces ("3/4").  Each becomes one rational string in lowest terms ("5/2", "1000", "3/4").
- A "/" with a space before or after it, or after a name or a bracket, is division.
- A fraction written without spaces is refused where it could be read two ways: straight after a "/", as in
  "x/3/4", and straight before a "^", as in "2/3^2".  Brackets say which is meant: "x/(3/4)" or "(x/3)/4".
- Names are letters, digits and underscores, beginning with a letter or an underscore.
- The operators are + - * / and ^.  A power is a whole number, which may be negative: "x^2", "x^-1".
- sqrt, abs, min and max are written as functions: "sqrt(x)", "max(a, b, 0)".
- An amount is a number followed by a unit: "30 kg", "9.81 m/s^2", "5200 GBP".  A unit is a name, or names joined
  by "*" and "/" without spaces, each with an optional whole-number power.
- A constraint is two expressions joined by a relation: <=, >=, <, >, or = (also written ==).  Relations may be
  chained in one direction: "0 <= x <= 4" is two constraints.

The structured form
- A number is a rational string in lowest terms.  A name is a string.  An amount is the pair (value, unit).
- An operation is a list [op, argument, ...] with op one of + - * / neg pow min max abs sqrt.  Binary operators
  nest to the left: "a + b + c" is ["+", ["+", "a", "b"], "c"].  A minus sign in front of a number gives a
  negative number; in front of anything else it gives ["neg", ...].  The power in ["pow", base, n] is an int.
- A constraint is [rel, left, right] with rel one of <= >= < > ==.

A text that cannot be read raises TextError.  Its message is one sentence that quotes the text and names the fault
and its position, counted from 1.  The error also carries the position and a short name of the fault.
"""
from __future__ import annotations

import decimal
import re
from fractions import Fraction

__all__ = ["TextError", "parse_expression", "parse_constraints", "parse_number", "to_text", "rational_text",
           "FUNCTIONS", "RELATIONS"]

FUNCTIONS = {"sqrt": (1, 1), "abs": (1, 1), "min": (2, None), "max": (2, None)}
RELATIONS = {"<=": "<=", ">=": ">=", "<": "<", ">": ">", "=": "==", "==": "=="}

_NUMBER = re.compile(r"\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")
_FRACTION = re.compile(r"(\d+)/(\d+)")
_NAME = re.compile(r"[A-Za-z_]\w*")
_UNIT_PART = r"[A-Za-z_]\w*(?:\^-?\d+)?"
_UNIT = re.compile(_UNIT_PART + r"(?:[*/]" + _UNIT_PART + r")*")
_INT = re.compile(r"\d+")
_SPACE = " \t\r\n"


class TextError(ValueError):
    """A text that cannot be read: the sentence, the position counted from 1 (None for a value that is not text),
    and a short name of the fault."""

    def __init__(self, sentence, position=None, fault=""):
        super().__init__(sentence)
        self.sentence, self.position, self.fault = sentence, position, fault


def rational_text(q):
    """A rational as the package's string: "n" for a whole number, else "n/d" in lowest terms."""
    q = Fraction(q)
    return "%d" % q.numerator if q.denominator == 1 else "%d/%d" % (q.numerator, q.denominator)


def _float_error(v, what=None):
    shown = repr(v)
    who = "The value %s" % shown if what is None else "The value given for %s, %s," % (what, shown)
    return TextError('%s is a floating-point number, which cannot be held exactly; write it as text, such as "%s".'
                     % (who, shown), None, "float")


def parse_number(v, what=None):
    """An exact Fraction from a whole number, a Fraction, a Decimal, or text holding one number.  A float or a
    bool is refused."""
    if isinstance(v, bool):
        raise TextError("The value %r is not a number." % v, None, "type")
    if isinstance(v, float):
        raise _float_error(v, what)
    if isinstance(v, int):
        return Fraction(v)
    if isinstance(v, Fraction):
        return v
    if isinstance(v, decimal.Decimal):
        if not v.is_finite():
            raise TextError("The value %s is not a finite number." % v, None, "type")
        return Fraction(v)
    if isinstance(v, str):
        form = parse_expression(v)
        if isinstance(form, str) and not _NAME.fullmatch(form):
            return Fraction(form)
        raise TextError('The text "%s" is not a single number.' % v.strip(), None, "not a number")
    raise TextError("The value %r is not a number." % (v,), None, "type")


# ---------------------------------------------------------------- the reader of tokens

class _Tok:
    __slots__ = ("kind", "value", "pos", "raw", "unit", "whole")

    def __init__(self, kind, value, pos, raw, unit=None, whole=False):
        self.kind, self.value, self.pos, self.raw, self.unit, self.whole = kind, value, pos, raw, unit, whole


def _lex(t):
    """The tokens of the text t, each with its position counted from 1, ending with an END token."""
    out, i, n = [], 0, len(t)
    while i < n:
        ch = t[i]
        if ch in _SPACE:
            i += 1
            continue
        start = i
        if ch.isdigit():
            fm = _FRACTION.match(t, i)
            nm = _NUMBER.match(t, i)
            if fm and fm.end() >= nm.end() and not (fm.end() < n and (t[fm.end()].isdigit() or t[fm.end()] == ".")):
                num, den = int(fm.group(1)), int(fm.group(2))
                if den == 0:
                    raise TextError('The text "%s" has the fraction "%s" at position %d, whose denominator is zero.'
                                    % (t, fm.group(0), start + 1), start + 1, "zero denominator")
                value, raw, whole, i = Fraction(num, den), fm.group(0), False, fm.end()
            else:
                raw = nm.group(0)
                value, whole, i = Fraction(raw), _INT.fullmatch(raw) is not None, nm.end()
            j = i
            while j < n and t[j] in " \t":
                j += 1
            unit = None
            um = _UNIT.match(t, j) if j < n and (t[j].isalpha() or t[j] == "_") else None
            if um:
                first = _NAME.match(t, j).group(0)
                k = um.end()
                while k < n and t[k] in " \t":
                    k += 1
                is_call = first in FUNCTIONS and _NAME.match(t, j).end() == um.end() and k < n and t[k] == "("
                if not is_call:
                    unit, i = um.group(0), um.end()
            out.append(_Tok("NUM", value, start + 1, t[start:i], unit, whole and unit is None))
            continue
        if ch.isalpha() or ch == "_":
            m = _NAME.match(t, i)
            out.append(_Tok("NAME", m.group(0), start + 1, m.group(0)))
            i = m.end()
            continue
        two = t[i:i + 2]
        if two == "**":
            raise TextError('The text "%s" has "**" at position %d; a power is written with "^".' % (t, start + 1),
                            start + 1, "double star")
        if two in ("=>", "=<"):
            fix = ">=" if two == "=>" else "<="
            raise TextError('The text "%s" has "%s" at position %d, which is not a relation; write "%s".'
                            % (t, two, start + 1, fix), start + 1, "bad relation")
        if two in ("<=", ">=", "=="):
            out.append(_Tok("REL", RELATIONS[two], start + 1, two))
            i += 2
            continue
        if ch in "<>=":
            out.append(_Tok("REL", RELATIONS[ch], start + 1, ch))
            i += 1
            continue
        if ch in "+-*/^":
            out.append(_Tok("OP", ch, start + 1, ch))
            i += 1
            continue
        if ch in "(),":
            out.append(_Tok({"(": "LP", ")": "RP", ",": "COMMA"}[ch], ch, start + 1, ch))
            i += 1
            continue
        raise TextError('The text "%s" has the character "%s" at position %d, which is not part of an expression.'
                        % (t, ch, start + 1), start + 1, "character")
    out.append(_Tok("END", None, n + 1, ""))
    return out


# ---------------------------------------------------------------- the parser

def _is_number(form):
    return isinstance(form, str) and not _NAME.fullmatch(form)


def _negate(form):
    if _is_number(form):
        return rational_text(-Fraction(form))
    if isinstance(form, tuple):
        return (rational_text(-Fraction(form[0])), form[1])
    return ["neg", form]


def _is_fraction(t):
    """Whether a token is a number written as a fraction without spaces, with or without a unit."""
    return t.kind == "NUM" and _FRACTION.match(t.raw) is not None


class _Parser:
    def __init__(self, text):
        self.text = text
        self.toks = _lex(text)
        self.i = 0

    @property
    def tok(self):
        return self.toks[self.i]

    def take(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def fail(self, sentence, pos, fault):
        raise TextError('The text "%s" %s' % (self.text, sentence), pos, fault)

    def want_operand(self):
        t = self.tok
        if t.kind == "END":
            self.fail('ends at position %d where a number, a name or "(" should be.' % t.pos, t.pos, "end")
        self.fail('has "%s" at position %d where a number, a name or "(" should be.' % (t.raw, t.pos), t.pos,
                  "operand")

    def expr(self):
        left = self.term(first=True)
        while self.tok.kind == "OP" and self.tok.value in "+-":
            op = self.take().value
            left = [op, left, self.term()]
        return left

    def term(self, first=False):
        left = self.unary(first)
        while self.tok.kind == "OP" and self.tok.value in "*/":
            op = self.take().value
            k = self.i
            while self.toks[k].kind == "OP" and self.toks[k].value == "-":
                k += 1
            if op == "/" and _is_fraction(self.toks[k]):
                self._two_ways(self.toks[k], "straight after a division", "x/(%s/%s) or (x/%s)/%s")
            left = [op, left, self.unary()]
        return left

    def unary(self, first=False):
        """A plus sign in front is read only at the start of an expression; a minus sign anywhere."""
        t = self.tok
        if t.kind == "OP" and t.value == "-" or (t.kind == "OP" and t.value == "+" and first):
            self.take()
            operand = self.unary(first and t.value == "+")
            return operand if t.value == "+" else _negate(operand)
        return self.power()

    def _two_ways(self, t, where, example):
        n, d = _FRACTION.match(t.raw).groups()
        self.fail('has the fraction "%s/%s" at position %d, %s, where it can be read two ways; brackets say which '
                  'is meant, as in %s.' % (n, d, t.pos, where, example % (n, d, n, d)), t.pos, "two readings")

    def power(self):
        t = self.tok
        base = self.atom()
        if _is_fraction(t) and self.tok.kind == "OP" and self.tok.value == "^":
            self._two_ways(t, "straight before a power", "(%s/%s)^2 or %s/(%s^2)")
        while self.tok.kind == "OP" and self.tok.value == "^":
            hat = self.take()
            sign = 1
            if self.tok.kind == "OP" and self.tok.value == "-":
                self.take()
                sign = -1
            t = self.tok
            if t.kind == "NUM" and t.whole:
                self.take()
                base = ["pow", base, sign * int(t.raw)]
                continue
            if t.kind == "END":
                self.fail('has "^" at position %d with nothing after it; a power must be a whole number, such as 2 '
                          'or -1.' % hat.pos, hat.pos, "power")
            self.fail('has "^" at position %d followed by "%s"; a power must be a whole number, such as 2 or -1.'
                      % (hat.pos, t.raw, ), hat.pos, "power")
        return base

    def atom(self):
        t = self.tok
        if t.kind == "NUM":
            self.take()
            value = rational_text(t.value)
            return (value, t.unit) if t.unit else value
        if t.kind == "NAME":
            self.take()
            if t.value in FUNCTIONS:
                return self.call(t)
            return t.value
        if t.kind == "LP":
            self.take()
            inner = self.expr()
            if self.tok.kind == "RP":
                self.take()
                return inner
            if self.tok.kind == "END":
                self.fail("opens a bracket at position %d that is never closed." % t.pos, t.pos, "unclosed")
            self.fail('has "%s" at position %d where an operator or ")" should be.' % (self.tok.raw, self.tok.pos),
                      self.tok.pos, "bracket")
        self.want_operand()

    def call(self, name):
        if self.tok.kind != "LP":
            self.fail('has "%s" at position %d with no "(" after it; %s is a function.'
                      % (name.value, name.pos, name.value), name.pos, "function")
        lp = self.take()
        args = [self.expr()]
        while True:
            t = self.tok
            if t.kind == "COMMA":
                self.take()
                args.append(self.expr())
            elif t.kind == "RP":
                self.take()
                break
            elif t.kind == "END":
                self.fail("opens a bracket at position %d that is never closed." % lp.pos, lp.pos, "unclosed")
            else:
                self.fail('has "%s" at position %d where "," or ")" should be.' % (t.raw, t.pos), t.pos, "arguments")
        lo, hi = FUNCTIONS[name.value]
        if len(args) < lo or (hi is not None and len(args) > hi):
            takes = "one" if hi == 1 else "two or more"
            self.fail("gives %s, at position %d, %d argument%s; %s takes %s." % (
                name.value, name.pos, len(args), "" if len(args) == 1 else "s", name.value, takes), name.pos, "arity")
        return [name.value] + args

    def finish(self, allow_relation=False):
        t = self.tok
        if t.kind == "END" or (allow_relation and t.kind == "REL"):
            return
        if t.kind == "RP":
            self.fail('has ")" at position %d with no "(" before it.' % t.pos, t.pos, "unopened")
        if t.kind == "REL":
            self.fail('has the relation "%s" at position %d, and an expression has no relation.' % (t.raw, t.pos),
                      t.pos, "relation")
        if t.kind == "COMMA":
            self.fail('has "," at position %d outside the brackets of min or max; a number is written without '
                      'separators, as in 5200.' % t.pos, t.pos, "comma")
        self.fail('has "%s" at position %d after a complete expression, with no operator between them.'
                  % (t.raw, t.pos), t.pos, "extra")


def parse_expression(text):
    """The structured form of an expression or an amount written as text.  A whole number, a Fraction or a
    Decimal is taken as a number; a float is refused."""
    if not isinstance(text, str):
        return rational_text(parse_number(text))
    p = _Parser(text)
    form = p.expr()
    p.finish()
    return form


def parse_constraints(text):
    """The structured form of a constraint written as text: a list of [rel, left, right], one for each relation."""
    if not isinstance(text, str):
        if isinstance(text, float):
            raise _float_error(text)
        raise TextError("The constraint %r is not text." % (text,), None, "type")
    p = _Parser(text)
    sides, rels = [p.expr()], []
    p.finish(allow_relation=True)
    while p.tok.kind == "REL":
        rels.append(p.take())
        sides.append(p.expr())
        p.finish(allow_relation=True)
    if not rels:
        p.fail("ends at position %d without a relation; a constraint needs one of <=, >=, <, >, =." % p.tok.pos,
               p.tok.pos, "no relation")
    if len(rels) > 1:
        for r in rels[1:]:
            if "==" in (rels[0].value, r.value):
                p.fail('has a second relation "%s" at position %d; only <= and <, or >= and >, can be chained.'
                       % (r.raw, r.pos), r.pos, "chain")
            if (rels[0].value[0] == "<") != (r.value[0] == "<"):
                p.fail('has the relation "%s" at position %d, which points the other way from the one before it.'
                       % (r.raw, r.pos), r.pos, "chain")
    return [[r.value, sides[k], sides[k + 1]] for k, r in enumerate(rels)]


# ---------------------------------------------------------------- back to text

_PREC = {"+": 1, "-": 1, "*": 2, "/": 2, "neg": 3, "pow": 4}


def _atom_text(form):
    if isinstance(form, tuple):
        return "%s %s" % (form[0], form[1])
    return str(form)


def _to_text(form, prec=0):
    if not isinstance(form, list):
        s = _atom_text(form)
        needs = (isinstance(form, tuple) and prec > 1) or (_is_number(form) and (
            (s.startswith("-") and prec >= 3) or ("/" in s and prec >= 4)))
        return "(%s)" % s if needs else s
    op = form[0]
    if op in FUNCTIONS:
        return "%s(%s)" % (op, ", ".join(_to_text(a) for a in form[1:]))
    if op == "neg":
        s = "-" + _to_text(form[1], 3)
        return "(%s)" % s if prec >= 3 else s
    if op == "pow":
        s = "%s^%d" % (_to_text(form[1], 5), int(form[2]))
        return "(%s)" % s if prec > 4 else s
    p = _PREC[op]
    parts = [_to_text(form[1], p)] + [_to_text(a, p + 1) for a in form[2:]]
    if op == "/":                                # a fraction after a division is bracketed, so that it reads back
        parts[1:] = ["(%s)" % s if _is_number(a) and "/" in s else s for a, s in zip(form[2:], parts[1:])]
    joiner = {"+": " + ", "-": " - ", "*": "*", "/": " / "}[op]
    s = joiner.join(parts)
    return "(%s)" % s if prec > p else s


def to_text(form):
    """Text for a structured expression or constraint, which reads back to the same value."""
    if isinstance(form, list) and form and form[0] in ("<=", ">=", "<", ">", "=="):
        rel = "=" if form[0] == "==" else form[0]
        return "%s %s %s" % (_to_text(form[1]), rel, _to_text(form[2]))
    return _to_text(form)
