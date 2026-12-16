# certified-maths specification

This document specifies the forms that the package `certified_maths` reads and returns and the checks that its core makes. The [guide](guide.md) explains the same parts with examples. If this document and the code of the package differ, the code is authoritative.

## Contents

- [0. Introduction](#0-introduction)
- [1. Numbers and names](#1-numbers-and-names)
- [2. Expressions and laws](#2-expressions-and-laws)
- [3. Text](#3-text)
- [4. Units](#4-units)
- [5. Declarations](#5-declarations)
- [6. Questions and proposals](#6-questions-and-proposals)
- [7. Evidence](#7-evidence)
- [8. Outcomes](#8-outcomes)
- [9. Checking a plan](#9-checking-a-plan)
- [10. Records](#10-records)
- [11. Interface](#11-interface)
- [12. Matrices](#12-matrices)
- [13. Interval arithmetic](#13-interval-arithmetic)
- [14. Release manifests and pins](#14-release-manifests-and-pins)

## 0. Introduction

The package separates the finding of an answer from the checking of it.

- A **servant** is any program that receives a question (6) and returns a proposal. It is not trusted.
- The **core** is the module `certify`. It receives a declaration (5) and a proposal's claim with its evidence (7) and returns a verdict. It imports the standard library only.
- The **contract** is the module `servants`. It reads questions and proposals, passes them to the core and writes the records (10). It makes no verdict of its own.
- The **interface** is the module `api`, whose functions are imported from the package itself (11). It turns a question in text into a declaration and turns the core's verdict into a `Result`.

The core gives each accepted answer a **standing**.

| Standing | Meaning |
|---|---|
| `EXACT` | Established in exact rational arithmetic, or by showing that no point of a region satisfies the laws |
| `MEASURED` | The true value was shown to lie in a stated interval, or a claim was accepted within a declared tolerance |
| `UNDECIDED` | Not established. Only the core gives this standing. A servant that claims it is refused |

What the core establishes is always relative to the question. It does not establish that a declaration says what its author meant or that a figure given to it is true.

### 0.1 Evidence and the question

**A question has to be consistent before any evidence is considered.** Each quantity has one part in it: it is fixed, or it ranges, or it has choices, or it is to be found. A question that gives a quantity two parts is refused, whatever is offered in answer (6).

**Evidence may complete a question. It may not change it.** Five requirements follow, and the contract and the core hold every proposal to them.

1. A figure that the question fixes cannot be replaced.
2. A law cannot be left out, and it cannot be weakened beyond what the question allows.
3. A proposal has to be of a kind that answers what was asked (6.2).
4. The range or the choices asked about cannot be changed, by whichever route an answer comes. A best value keeps to the range, a root lies in it, an integral runs over the whole of it and a point takes one of the choices.
5. Two answers are combined only where both are about the same quantity (8).

### 0.2 Trust

The parts of the library are trusted for different things.

| Part | Trusted for |
|---|---|
| `certify` | The mathematics: that the evidence shows what it is said to show |
| `servants` | Holding the evidence to the question that was asked (0.1) |
| `text` | Reading an expression as its author wrote it |
| `api` | Turning the question into a declaration, the units and the sentences |
| The calling program | The right question, true figures and a sensible use of the result |

The servants are trusted for nothing. That concerns their answers. The package does not contain their code, which runs with the rights of the program that calls it.

## 1. Numbers and names

Every number is rational, and no number is a floating-point value.

- A **rational string** is `"n"` or `"n/d"`, where `n` and `d` are whole numbers in decimal digits, `d` is greater than zero and the fraction is in lowest terms. A minus sign may stand in front. The core accepts an `int` and a `fractions.Fraction` in the same places.
- The core writes every number as `"n/d"`, with the denominator written even when it is 1.
- A floating-point value in a declaration, a question or a claim is refused, at any depth.

A **name** is a string that the declaration gives to a quantity, a definition or a law. Quantities and definitions share one set of names, and no name is declared twice. The interface uses names that begin with `@` for its own quantities and definitions.

## 2. Expressions and laws

An **expression** is one of the following:

- a rational string, such as `"3/2"`;
- a name;
- a list `[op, argument, ...]`, where each argument is an expression.

| `op` | Arguments | Meaning |
|---|---|---|
| `+`, `*`, `min`, `max` | Two or more | Sum, product, least and greatest |
| `-`, `/` | Two | Difference and quotient |
| `neg`, `abs`, `sqrt` | One | Change of sign, absolute value and square root |
| `pow` | An expression and a whole number | A power. The exponent is an integer and not an expression |

A **law** is a list `[rel, left, right]`, where `rel` is `<=`, `>=`, `<`, `>` or `==` and the sides are expressions.

Division by zero and the square root of a negative number are faults of the domain. A claim that depends on one is refused.

## 3. Text

The module `text` turns text into the forms of section 2.

| Text | Form |
|---|---|
| A whole number, a decimal, a number with an exponent such as `1e3`, or a fraction without spaces such as `3/4` | One rational string in lowest terms. A whole number stays as written, so `12` gives `"12"` |
| A number followed by a unit, such as `30 kg` | The pair `(value, unit)` |
| `a + b + c` | Nested to the left: `["+", ["+", "a", "b"], "c"]` |
| `x^2`, `x^-1` | `["pow", "x", 2]`, `["pow", "x", -1]` |
| A minus sign in front of a number | A negative number. In front of anything else it gives `["neg", ...]` |
| `sqrt(x)`, `abs(x)`, `min(a, b)`, `max(a, b, 0)` | The operation with those arguments |
| `left = right`, `left == right` | `["==", left, right]` |
| `0 <= x <= 4` | Two constraints |

`^` binds tighter than a minus sign in front, then `*` and `/`, then `+` and `-`. A `/` with a space beside it, or after a name or a bracket, is division. A fraction written without spaces is refused straight after a division and straight before a power, since it could be read two ways there: `x/3/4` and `2/3^2` are both refused, and brackets say which is meant.

`parse_expression(text)` returns an expression, and `parse_constraints(text)` returns a list of laws. A text that cannot be read raises `TextError`, a subclass of `ValueError`. Its message quotes the text and names the fault and its position counted from 1. Nothing is evaluated with Python's `eval`.

## 4. Units

A unit is a string: names joined by `*` and `/`, each with an optional whole-number power, such as `W*s^3/m^3`. Every name after the first `/` divides. The empty string and `"1"` mean no unit.

The core's table holds these names.

| Kind | Names |
|---|---|
| No dimension | `1`, `rad` |
| Length | `m`, `km`, `cm`, `mm` |
| Mass | `kg`, `g` |
| Time and frequency | `s`, `min`, `h`, `Hz` |
| Other base units | `A`, `K`, `mol`, `cd` |
| Force and pressure | `N`, `Pa` |
| Energy and power | `J`, `Wh`, `kWh`, `W`, `kW` |
| Electricity | `V`, `C`, `Ah`, `mAh` |

Each unit is an exact factor over the seven SI base dimensions. Two expressions can be added, compared or given to `min` and `max` only if their dimensions are equal. The literal `0` takes any dimension, and every other literal has none. Temperatures are in kelvin, and no scale with an offset is held.

**Labels belong to the interface.** The core refuses a name that is not in its table. The interface splits a unit into the part that the table holds and the rest, which it carries as labels. Labels multiply, divide and cancel as units do. Two amounts whose labels differ are refused.

## 5. Declarations

A **declaration** is an object with the following fields, each of which may be left out.

| Field | Contents |
|---|---|
| `quantities` | `{name: unit}` |
| `definitions` | A list of `{"name", "unit", "expr"}` in order. A definition may use the quantities and the definitions before it |
| `laws` | A list of `{"name", "rel"}`, where `rel` is a law. An optional `unit` is the one in which a shortfall is reported |
| `tolerance` | The tolerance for claimed values (9) |

The core compiles a declaration before any figure is put into it. It refuses a name declared twice, a unit not in its table, a definition whose expression does not have the dimension of its unit a law whose two sides have different dimensions, a law with no name and two laws with one name. Each refusal names the definition or the law.

Two further objects give a question its figures.

- `held` is `{quantity: rational string}`, each in the unit declared for that quantity.
- `world` is `{quantity: [lo, hi]}`, the range of each quantity that is not fixed. An end is a rational string or an expression in the held quantities. A range whose lower end is above its upper end is refused, and so is one whose end has no exact value. The ranges together are called the **box**.

## 6. Questions and proposals

A **question** is an object with these fields.

| Field | Contents |
|---|---|
| `form` | `"value"`, `"bound"`, `"model"`, `"none"` or `"check"`. The word `"lemma"` is reserved |
| `unknowns` | A list of objects, each with the `name` of what is asked. The fields below may be added |
| `laws` | The declaration (5) |
| `held`, `world` | The figures and the box (5) |
| `constraints` | The names of the laws that a `"model"` or a `"none"` is about. Without it every law is meant |
| `would_settle` | What the asker needs: `{"width": ...}`, or `{"threshold": ..., "holds_if": ">="}` |
| `budget` | Limits for the servant, such as `{"steps": 20000}` |
| `tolerance` | The tolerance for claimed values (9) |
| `delta` | For the forms `"model"` and `"none"`: the most by which a law may be missed and the point still count, in SI units. Without it every law has to hold |
| `finite_world` | `{quantity: [value, ...]}`: choices that the core may go through itself for a `"none"` |
| `outcome` | For the form `"check"` only (9) |
| `line` | A short text that names the question in records |

The first object in `unknowns` can carry one of these.

| Field | What is asked |
|---|---|
| `"over": "min"`, `"max"` or `"range"` | The least value, the greatest value or every value of the name over the box |
| `"optimum": "max"` or `"min"`, with `"vars"` | The best value of a linear objective over the variables listed |
| `"root": {"var": v}` | A value of `v` at which the name is zero |
| `"integral": {"var": v}` | The integral of the name over the range of `v` |

A question that asks for a root or an integral has to give the range of `v` in `world`.

A **proposal** is an object with these fields.

| Field | Contents |
|---|---|
| `servant`, `version` | Strings that name the source. Required |
| `kind` | `"value"`, `"bound"`, `"model"` or `"none"` for an answer, and `"refused"`, `"timed_out"` or `"failed"` for the lack of one. `"proof"` is reserved and has no check |
| `claim` | The answer |
| `claimed_standing` | `"EXACT"` or `"MEASURED"`. Required for an answer |
| `certificate_object` | The evidence (7) |
| `cost` | What the answer cost. It is copied into records |
| `said` | Anything the servant wishes to say |

Any other field is listed as ignored. `said` is listed as ignored as well, and neither is read. A question or a proposal that breaks these tables is refused before any check is made, and one that cannot be read is refused and raises nothing.

### 6.1 Consistent questions

A question is refused before any proposal is looked at in each of these cases.

- A quantity is in two of `held`, `world` and `finite_world`.
- A variable in the `vars` of a best value is fixed in `held` or appears twice.
- For the forms `"model"` and `"none"`, a name in `unknowns` is fixed in `held`.
- `finite_world` or `delta` is given for any form other than `"model"` and `"none"`.
- `finite_world` names a quantity that is not declared, or gives one no choices.

A variable of a best value may have a range in `world`, which is then part of the problem (7.2).

### 6.2 Kinds of answer

Each question takes only the kinds of proposal that answer it. Any other kind is refused.

| What is asked | Kinds accepted |
|---|---|
| A value | `"value"`, or `"bound"` for an interval that holds it |
| The least or greatest value | `"value"` or `"bound"` |
| Every value | `"bound"` |
| A best value | `"value"`, or `"none"` where the laws cannot be met |
| A root, an integral | `"bound"` |
| The forms `"model"` and `"none"` | `"model"` or `"none"` |

## 7. Evidence

The evidence that a proposal has to supply depends on its kind and on what was asked.

| Answer | `claim` | `certificate_object` | Check | Standing |
|---|---|---|---|---|
| A value | A rational string | None. An `"at"` is refused, since the question gives the figures | The expression is evaluated exactly and compared | `EXACT` |
| The least or greatest value over the box | The value, or `[lo, hi]` | `{"at": point}`, optional | The signs of derivatives over the box (7.1) | `EXACT` where the value is rational, otherwise `MEASURED` |
| The best value of a linear objective | The value | `{"x": point, "y": dual figures}` | 7.2 | `EXACT` |
| No solution to linear laws | None | `{"farkas": multipliers}` | 7.3 | `EXACT` |
| An interval that contains a quantity over the box | `[lo, hi]` | `{"cover": cover}` | 7.4 | `MEASURED` |
| A root | `[lo, hi]` | Optional `{"newton_at": m}` | 7.5 | `MEASURED` |
| An integral | `[lo, hi]` | `{"points": [...]}`, optional `"enclosures"` | 7.6 | `MEASURED` |
| A point that satisfies the laws | None | `{"point": point}` or `{"box": small box}`, and `"delta"` where the question allows one | Substitution, or interval evaluation over the small box (7.7) | `EXACT` or `MEASURED` |
| No point of the box satisfies the laws | None | `{"cover": cover}` whose leaves name laws | 7.4 | `EXACT` |
| No choice from a finite set satisfies the laws | None | None. The question gives the choices in `finite_world` | The core tries each choice, up to 100,000 | `EXACT` |

### 7.1 Least and greatest values

The core encloses the first derivative of the expression in each quantity over the whole box.

1. If the derivative does not change sign, the extreme lies at the end that the sign names.
2. Otherwise the core encloses the second derivative. If that shows that the expression curves away from the extreme, the extreme lies at one end or the other, and both are kept.
3. Otherwise the answer is `UNDECIDED`, and the request names the quantity.

The value is then worked out exactly at the corners that remain, of which there may be at most 2^12. Where the value at a corner is not rational it is enclosed in an interval.

**The value and the place are established separately.** Where the values at two corners are known only as intervals that overlap, the extreme value is enclosed and it is not known at which corner it lies. An `"at"` offered for an enclosed value is accepted only where the place was shown, and `worst_case` then gives `where`. Otherwise `where` is null and `why` names the possible places.

### 7.2 Best value of a linear objective

The laws are first put into one form: maximise `c x + c0` subject to `A x <= b`, with `x` free. A `>=` is negated, an equality gives two rows and a strict inequality is refused. After the laws come two rows for each unknown that has a range in `world`, in the order of the unknowns: its upper end and then its lower end. Minimising is maximising with the objective negated.

The core accepts a point `x` and dual figures `y` if all four of these hold in exact arithmetic:

- `A x <= b`, so the point is allowed;
- `y >= 0`;
- `Aᵀ y = c`, so the rows added in these proportions give the objective;
- `bᵀ y = c x`, so they give a limit that the point reaches.

### 7.3 No solution to linear laws

With the laws in the form `A x <= b`, the core accepts multipliers `y` if `y >= 0`, `yᵀ A = 0` and `yᵀ b < 0`. The rows added in these proportions then say that zero is at most a negative number.

### 7.4 Covers

A **cover** divides the box into pieces. It has two forms.

- A tree: `{"split": quantity, "at": value, "lo": node, "hi": node}`, or `{"leaf": {...}}`.
- A list: `{"pieces": [{"box": {quantity: [lo, hi]}, ...}, ...]}`.

The core checks that the pieces cover the whole box. A split outside its piece, a missing half and a part of the box that lies in no piece are each refused.

- **For an interval**, the core encloses the quantity on every piece with outward rounding, and the claim must contain all the enclosures. A leaf with `"form": "mean_value"` asks for a sharper enclosure that uses derivatives.
- **For no solution**, each leaf gives `"refuted_by"`, the name of a law, and one interval evaluation must show that the law fails everywhere on the piece.

### 7.5 Roots

The claimed interval must lie inside the range asked about, and the quantity must be defined over the whole of it. The core accepts the interval if the quantity has opposite signs at the two ends. With `newton_at` it makes one step of the interval Newton method instead, which also shows that there is only one root in the interval.

### 7.6 Integrals

The points must run from one end of the range asked about to the other and increase strictly. On each part the core encloses the quantity with outward rounding and multiplies by the width. The sum must lie inside the claim.

### 7.7 Points

A point may give figures for declared quantities that the question leaves open. A figure for any other name is refused, and so is a second figure for a quantity in `held` that differs from the first. A quantity with choices in `finite_world` takes one of them, and a quantity with a range in `world` stays inside it.

Every law has to hold at the point. Where the question gives a `delta`, a proposal may state a `delta` of its own up to that amount. A point at which some law fails by no more than the proposal's figure is then accepted as `MEASURED`, and the `request` of the outcome says that only the weakened laws were met.

**The specified `delta` applies to every answer to the question.** An answer of `"none"` then has to show that no point comes within that amount of meeting the laws. To learn whether the laws can be met exactly, ask the question without a `delta`.

## 8. Outcomes

`servants.check(question, proposal)` returns an object with these fields.

| Field | Contents |
|---|---|
| `verdict` | `"accepted"`, `"refused"`, `"undecided"` or `"report"` |
| `earned` | The standing the core gave, or null |
| `claimed` | The standing the servant claimed |
| `check` | The name of the check that was made |
| `bound` | The answer that was established |
| `request` | Where the answer was not accepted, what went wrong and what would settle it. For an accepted answer it is null, except where laws were weakened (7.7) or a limit was not decided |
| `ignored` | The fields of the proposal that were not read |
| `core` | The core's own verdict in full |
| `threshold` | Where the question gave one, the decision on it |

A verdict of `"report"` means that nothing was established. It is given where a servant returned no answer, and where it claimed that there is no solution and gave no evidence.

The `request` of a refusal has the fields `checked` and `why`. `why` gives the `law` that failed, the figures at which it failed, the `amount` by which it failed, the `step` of the evidence and a `detail` in words.

**Limits.** `certify.decide_threshold(bound, threshold, holds_if)` compares a certified value or interval with a limit. `holds_if` is `>=`, `>`, `<=` or `<`. The matter is decided when the whole interval lies on one side. Otherwise the answer is `UNDECIDED`, and the request gives the threshold, the two ends and the width.

`servants.compete(question, proposals)` checks every proposal. It returns `taken`, the first accepted at the highest standing, `records`, every proposal with its outcome, and `intersection`, the common part of the accepted intervals where there are two or more. An intersection is given only where each interval holds the same quantity: a value, a least or greatest value, every value or an integral. It is null for roots. An interval with a root in it says that *some* root lies there, so two such intervals may hold two different roots and their common part none.

## 9. Checking a plan

`servants.check_outcome(question)` takes a question of the form `"check"`. Its `outcome` has these fields.

| Field | Contents |
|---|---|
| `held` | The plan's own figures, added to the question's. A plan that changes a figure of the question, or gives a figure for a quantity in `world`, is refused |
| `claims` | `{name: value or [lo, hi]}`, each a claimed least value over the box. An interval whose lower end is above its upper end is refused |
| `proposer` | A name for the source of the plan |

For each law the core finds the least amount by which it holds over the whole box (7.1).

- **Accepted**: every law holds over the whole box, and every claim is right.
- **Refused**: at least one law is broken or one claim is wrong. `broken` lists every broken law with the conditions at which it breaks by most, the amount and its unit. `claims_wrong` lists the claims.
- **Undecided**: no law is shown to be broken, and at least one could not be settled.

A **tolerance** is `{"relative": r, "absolute": a}`, either or both. A claimed value is accepted within it if its distance from the certified value is at most the greater of `a` and `r` times the size of that value. Without a tolerance a claim has to be exact. The question's tolerance is used where it gives one, and otherwise the declaration's.

## 10. Records

`servants.binding_record(k, question, proposal, outcome)` writes the record of one answer.

| Field | Contents |
|---|---|
| `format` | `"certified-maths-record/1"` |
| `kind` | `"servant"` |
| `k`, `line` | A number and a text that name the record |
| `given`, `extent` | The question's `held` and `world` |
| `answer`, `witness` | The proposal's claim and its evidence |
| `certificate` | The standing earned, or `"UNDECIDED"` |
| `bound` | The answer established, or null |
| `request` | What would settle the matter, where it was not settled |
| `fact_kind` | `"certified"`, `"refused"` or `"report"` |
| `on`, `grounds` | Lists for the caller's own use |
| `source` | The servant and its version, the standings claimed and earned, the check, the cost and `checked_by` |

`checked_by` is `"core@"` followed by the first sixteen hexadecimal digits of the sha256 of the file `certify.py`.

`servants.validate_link(record)` returns null for a record of the right shape. Otherwise it returns a text that names the fault.

Three things can be asked of a stored record, and they are separate.

| Question | Answered by |
|---|---|
| Has it the right shape? | `validate_link`. It reads the fields and makes no check of the arithmetic |
| Is the arithmetic right? | `servants.check` on the stored question and proposal. It makes the whole check again |
| Is it the record that was written at the time? | Nothing in this package. A caller that needs this signs the record or keeps it where it cannot be altered |

`checked_by` identifies the file that made the check. It does not show that the rest of the record is as it was.

## 11. Interface

Each function returns a `Result` with the fields `answer`, `known`, `interval`, `where`, `evidence`, `why`, `record` and `unit`.

| Function | `answer` | `evidence` |
|---|---|---|
| `evaluate(expression, values=None, unit=None)` | The value | None |
| `compare(left, relation, right, values=None)` | `True` or `False` | None |
| `maximise(objective, constraints, values=None, solver="auto")`, `minimise` | The best value | `{"point", "dual", "sense"}`, or `{"multipliers"}` where the constraints cannot be met |
| `impossible(constraints, values=None, solver="auto")` | `True` or `False` | `{"multipliers"}` where the answer is `True` |
| `worst_case(expression, ranges, fixed=None, sense="least", unit=None)` | The extreme value | None |
| `check_optimum(objective, constraints, point, dual, sense="max", values=None)` | `True` | None |
| `check_impossible(constraints, multipliers, values=None)` | `True` | None |

`known` follows from the core's verdict.

| Core | `known` |
|---|---|
| Accepted, `EXACT` | `"exactly"` |
| Accepted, `MEASURED` | `"within"`, with `interval` |
| Undecided, or a report | `"not known"` |
| Refused, or a question that cannot be read | `"refused"` |

A comparison is made on the difference between the two sides. It is decided exactly where the whole interval of that difference lies on one side of zero, and `known` is then `"exactly"` even though the amounts themselves are known only within a range. Equality is two such decisions.

An equality among the constraints is one entry in `dual` or `multipliers`, and its figure may be negative. Figures in `evidence` are rational strings.

The contents of `record` are as follows.

| Function | `record` |
|---|---|
| `evaluate`, `worst_case`, `check_optimum`, `check_impossible` | One check: `question`, `proposal`, `outcome` and `binding`. `evaluate` with a range holds two, `least` and `greatest`, where the search settles |
| `maximise`, `minimise`, `impossible` | One check, and `solver`, which is `"HiGHS"` or `"own"` |
| `compare` | `left`, `right` and `difference`, each holding its checks, with the `relation` and the `decision` |
| Any function, where a value was missing | `missing`, the names |
| Any function, where a text could not be read | `fault` and `position` |

**The sentence in `why`** describes the question as a whole. Where both sides of a comparison use the same uncertain name, it speaks of the difference between them. A difference is given in the unit shown for the first side. Where an interval was only shown to hold the values and its ends were not shown to be reached, it says that the values may cover less. An end counts as reached only where the least or the greatest value was established exactly.

Faults in a question do not raise. A value of `solver` other than those listed raises `ValueError` in `linear`.

## 12. Matrices

`certified_maths.linear` works on the form of 7.2 directly. Entries are rational strings, whole numbers or fractions.

| Function | Returns |
|---|---|
| `solve(A, b, c, solver="auto", trace=None)` | `("optimal", x, y, value)`, `("infeasible", y)`, `("unbounded", ...)` or `("failed", ...)`. *The answer has not been checked by the core* |
| `check_optimum(A, b, c, x, y, c0="0")` | The core's verdict on a best value |
| `check_impossible(A, b, y)` | The core's verdict on multipliers |
| `solver_name(solver)` | `"HiGHS"` or `"own"` |

`trace`, an object supplied by the caller, receives the route that the HiGHS servant took and its times.

A verdict of the core has the fields `verdict`, `standing`, `check`, `bound`, `refusal`, `request` and `detail`.

## 13. Interval arithmetic

The core uses two kinds of interval. One has fractions for its ends and is exact, with a square root enclosed by whole-number square roots. The other has floating-point ends, and each rounded operation is widened outwards by one unit in the last place. The second kind is used to show that a law fails over a piece (7.4).

It rests on these conditions, which hold for CPython on x86-64 and ARM64:

- floating-point numbers are IEEE 754 binary64, with no extended precision;
- very small numbers are not flushed to zero;
- a multiplication and an addition are not joined into one rounded operation.

## 14. Release manifests and pins

Every release has a manifest, `releases/<release>.json`:

`{"release": name, "files": {path: sha256}}`

It names every file under `certified_maths/`. The installed package carries the manifests as `certified_maths_releases`. A release that has been made is never rewritten. `certified_maths.RELEASE` holds the name of the release and `certified_maths.__version__` its version.

A program that uses the package may keep a **pin**: `{"release": name, "release_sha256": the sha256 of the release's manifest}`, with an optional `"home"` that names a folder holding the repository. A relative `home` is read from the folder that contains the pin file. The package is then read from one of three places in this order: the folder named by the environment variable `CERTIFIED_MATHS_HOME`, and no other when it is set; the folder named by `home`, when the pin has one and the folder is there; the installed package, which is found without being imported.

The check is the same in each place. The manifest must have the sha256 pinned, and every file it names must have the bytes it names.

| Tool | Use |
|---|---|
| `tools/check_pin.py PIN.json` | Says whether a pin holds. Its function `load(pin)` checks the pin and then imports the package from the place that was checked |
| `tools/make_release.py NAME` | Writes the manifest of a new release |
| `tools/check_package.py ARCHIVE` | Checks a built wheel or source archive against its manifest |
