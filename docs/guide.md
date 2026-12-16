# Guide to certified-maths

This guide describes every part of the library in turn with an example for each that runs as shown. The forms and the checks are specified in [specification.md](specification.md), and the situations in which the library is used are described in [use-cases.md](use-cases.md).

Examples that find a best value name the package's own solver, `solver="own"`, so that they print the same thing whether or not HiGHS is installed.

## Reading paths

The guide is both a tutorial and a reference. Few readers need all of it.

| If you want to | Read |
|---|---|
| **Decide rules that have limits in them** | The [Quickstart](quickstart.md), then [Results](#results), [Text forms](#text-forms), [Units](#units), [Ranges](#ranges) and [Comparing amounts](#comparing-amounts) |
| **Find best values and impossible plans** | [Best values](#best-values), [Impossible constraints](#impossible-constraints), [Solvers](#solvers) and [Problems held as matrices](#problems-held-as-matrices) |
| **Check answers that come from elsewhere** | [Checking an answer](#checking-an-answer), [Servants and the core](#servants-and-the-core) and [Writing a servant](#writing-a-servant) |
| **Model something with several rules and units** | [Declarations](#declarations) and [Checking a plan](#checking-a-plan) |
| **Store and verify results** | [Records](#records) and [Release manifests and pins](#release-manifests-and-pins) |

## Contents

- [Terms](#terms)
- [Results](#results)
- [Text forms](#text-forms)
- [Units](#units)
- [Ranges](#ranges)
- [Evaluating an expression](#evaluating-an-expression)
- [Comparing amounts](#comparing-amounts)
- [Best values](#best-values)
- [Impossible constraints](#impossible-constraints)
- [Worst cases](#worst-cases)
- [Checking an answer](#checking-an-answer)
- [Records](#records)
- [Solvers](#solvers)
- [Problems held as matrices](#problems-held-as-matrices)
- [Servants and the core](#servants-and-the-core)
- [Declarations](#declarations)
- [Checking a plan](#checking-a-plan)
- [Writing a servant](#writing-a-servant)
- [Example programs](#example-programs)
- [Release manifests and pins](#release-manifests-and-pins)
- [Limits](#limits)

## Terms

The table gives the words that the rest of the guide uses in a particular sense.

| Term | Meaning |
|---|---|
| **core** | The file `certify.py`. It checks evidence, and only it can establish that an answer is right |
| **servant** | A program that finds answers and supplies evidence for them. Nothing it says is taken on trust |
| **evidence** | The figures that let a checker confirm an answer without finding it again |
| **standing** | How well an answer is known once the core has checked it: `EXACT`, `MEASURED` or `UNDECIDED` |
| **amount** | A number with a unit, such as `30 kg` or `5200 GBP` |
| **label** | A unit that the library does not convert, such as a currency |
| **range** | Two ends between which an amount is known to lie |
| **declaration** | Quantities with their units, definitions and laws, written as data |
| **law** | One rule of a declaration, such as "the margin is at least a fifth of the battery" |

## Results

Every function of the interface returns a `Result` with eight fields.

| Field | Contents |
|---|---|
| `answer` | The value as a `fractions.Fraction`, or `True` or `False`, or `None` where there is no answer |
| `known` | `"exactly"`, `"within"`, `"not known"` or `"refused"` |
| `interval` | The two ends, where `known` is `"within"` or where a comparison could not be decided |
| `where` | For an optimum, the point at which it occurs. For a worst case the same, where the place could be established |
| `evidence` | The figures that support the answer, in the form `check_optimum` or `check_impossible` takes |
| `why` | One or two sentences: what was established, what failed or what would settle it |
| `record` | The full record of the check |
| `unit` | The unit of `answer` and `interval`, where there is one |

A fault in a question gives a result whose `known` is `"refused"`. The functions do not raise an exception for it. **A program should test `known` before it uses `answer`,** because an answer of `None` counts as false in an `if`.

```python
import certified_maths as cm

for question in ("3/4 + 1/8", "sqrt(2)", "rent + 5", "2 * + 3"):
    result = cm.evaluate(question)
    print(question, "|", result.known, "|", result.answer, "|", result.why)
```

It prints:

```
3/4 + 1/8 | exactly | 7/8 | The value of 3/4 + 1/8 is 0.875.
sqrt(2) | within | None | The value of sqrt(2) is not a fraction; it lies between 1.41421356237 and 1.41421356238.
rent + 5 | not known | None | The value of rent is not given, so rent + 5 is not known. Giving rent a value would settle it.
2 * + 3 | refused | None | The text "2 * + 3" has "+" at position 5 where a number, a name or "(" should be.
```

## Text forms

Expressions, amounts and constraints are written as text.

- **Numbers** are whole numbers (`12`), decimals (`2.5`), numbers with a power of ten (`1e3`) and fractions written without spaces (`3/4`). Each is read exactly.
- **Division** is a `/` with a space beside it, or one that follows a name or a bracket. A fraction that could be read two ways is refused: write `x/(3/4)` or `(x/3)/4` for `x/3/4`, and `(2/3)^2` or `2/(3^2)` for `2/3^2`.
- **Names** are letters, digits and underscores, beginning with a letter or an underscore.
- **Operators** are `+ - * /` and `^`. A power is a whole number and may be negative. A product is always written with `*`.
- **Functions** are `sqrt`, `abs`, `min` and `max`.
- **Amounts** are a number followed by a unit, such as `30 kg`, `9.81 m/s^2` or `5200 GBP`.
- **Constraints** are two expressions joined by `<=`, `>=`, `<`, `>` or `=`. Relations may be chained in one direction, so `0 <= x <= 4` is two constraints.

Because a number followed by a name is an amount, `2 x` is the amount 2 with the unit `x`. *The product is `2*x`.*

**A floating-point number is refused wherever it appears.** Some floats, such as `0.5`, hold their figure exactly, and others, such as `0.1`, do not. The library cannot tell whether a float is the figure its caller intended, so it asks for an exact one. Text such as `"0.1"`, an `int`, a `Fraction` and a `Decimal` are all exact and are accepted.

```python
from decimal import Decimal

import certified_maths as cm

print(cm.evaluate("x * 3", {"x": Decimal("0.1")}).why)
print(cm.evaluate("x * 3", {"x": 0.1}).why)
```

It prints:

```
The value of x * 3 is 0.3.
The value given for x, 0.1, is a floating-point number, which cannot be held exactly; write it as text, such as "0.1".
```

The same forms can be given as data, which suits a program that builds its questions. A number is a string such as `"3/4"`, a name is a string, an amount is a pair `(value, unit)`, an operation is a list `[op, argument, ...]` and a constraint is `[relation, left, right]`. `certified_maths.text` converts text to this form.

```python
from certified_maths import text

print(text.parse_expression("2*x + max(y, 0)"))
print(text.parse_constraints("0 <= x <= 4"))
```

It prints:

```
['+', ['*', '2', 'x'], ['max', 'y', '0']]
[['<=', '0', 'x'], ['<=', 'x', '4']]
```

## Units

The library treats units in two ways, according to whether its table holds them.

**Units of measurement are converted.** The table holds the seven SI base units, common multiples of length, mass and time, and units built from them such as `N`, `J`, `W`, `kWh` and `Ah`. Units can be joined, as in `km/h` or `kg*m/s^2`. The conversion factors are exact fractions.

**Any other unit is a label.** A currency is the usual case. Amounts with the same label add and compare as numbers. Amounts with different labels are refused, and the sentence names both. A label can be joined to a unit of measurement, as in `12.50 GBP/kg`.

```python
import certified_maths as cm

print(cm.compare("30 kg", "at most", "25000 g").why)
print(cm.evaluate("12.50 GBP/kg * 4 kg").why)
print(cm.evaluate("2 km + 300 m", unit="m").why)
print(cm.compare("5200 GBP", "over", "5000 USD").why)
print(cm.compare("5200 GBP * 1.27 USD/GBP", "over", "5000 USD").why)
print(cm.compare("30 kg", "over", "2 m").why)
```

It prints:

```
30 kg is not at most 25000 g.
The value of 12.50 GBP/kg * 4 kg is 50 GBP.
The value of 2 km + 300 m is 2300 m.
The units GBP and USD are different, and the package does not convert between them, so 5200 GBP cannot be compared with 5000 USD.
The value of 5200 GBP * 1.27 USD/GBP, 6604 USD, is over 5000 USD.
The units kg and m measure different things, so 30 kg cannot be compared with 2 m.
```

As the fifth line shows, amounts in two currencies are compared by putting the rate into the expression as an amount of its own.

## Ranges

An amount that is only roughly known is given as a range: `(lo, hi)` or `(lo, hi, unit)`. The two ends are exact, and the true amount is taken to lie anywhere between them.

A range can be one side of a comparison or the value of a name. The answer is then established for *every* value in the range, or it is not given.

```python
import certified_maths as cm

print(cm.evaluate("rent * 12", {"rent": ("1190", "1210", "GBP")}).why)
for low, high in (("5100", "5150"), ("5190", "5210"), ("5250", "5300")):
    result = cm.compare((low, high, "GBP"), "over", "5200 GBP")
    print(low, "to", high, "|", result.answer, "|", result.known)
```

It prints:

```
The value of rent * 12 lies between 14280 GBP and 14520 GBP for every value of rent in its range.
5100 to 5150 | False | exactly
5190 to 5210 | None | not known
5250 to 5300 | True | exactly
```

**An interval can be wider than the values it stands for.** Where the library has found the least and the greatest value, the ends are reached. Where it has only enclosed the values, they may cover less than the interval, and `why` says so.

```python
import certified_maths as cm

print(cm.evaluate("x + 1", {"x": ("-1", "1")}).why)
print(cm.evaluate("x*x", {"x": ("-1", "1")}).why)
print(cm.compare("x*x", "at least", "0", values={"x": ("-1", "1")}).why)
```

It prints:

```
The value of x + 1 lies between 0 and 2 for every value of x in its range.
The value of x*x lies between -1 and 1 for every value of x in its range. The package has not shown that these ends are reached, so the values may cover less.
The value of x*x was shown to lie between -1 and 1. That interval may be wider than the values it takes, and whether it is at least 0 is not known. A closer interval, from narrower ranges, may settle it.
```

A square is never negative, and the library does not see that in `x*x`, where it takes the two factors as though they could differ. The answer is cautious and not wrong.

The ends of a range come from the program that uses the library. They may be the accuracy of an instrument, the terms of an estimate or the limits of a tolerance. The library does not widen them or judge them.

## Evaluating an expression

`evaluate(expression, values=None, unit=None)` gives the value of an expression.

- `values` gives each name a number, an amount or a range.
- `unit` names the unit of the answer. Without it the answer is in the first unit written in the question that fits.

The result is `"exactly"` where the value is a fraction. It is `"within"`, with an `interval`, where the value is not a fraction or where a name has a range. A name with no value gives `"not known"`, and `why` names it.

```python
import certified_maths as cm

print(cm.evaluate("rent + bills", {"rent": "1200 GBP", "bills": "250 GBP"}))
print(cm.evaluate("sqrt(2)"))
print(cm.evaluate("rent + bills", {"rent": "1200 GBP"}))
```

It prints:

```
Result(answer=1450, known='exactly', unit='GBP',
       why='The value of rent + bills is 1450 GBP.')
Result(answer=None, known='within', interval=(1.41421356237, 1.41421356238),
       why='The value of sqrt(2) is not a fraction; it lies between 1.41421356237 and 1.41421356238.')
Result(answer=None, known='not known',
       why='The value of bills is not given, so rent + bills is not known. Giving bills a value would settle it.')
```

## Comparing amounts

`compare(left, relation, right, values=None)` decides whether one amount stands in a relation to another.

| Relation | Also written |
|---|---|
| `"over"` | `">"`, `"above"`, `"more than"`, `"greater than"` |
| `"under"` | `"<"`, `"below"`, `"less than"` |
| `"at least"` | `">="` |
| `"at most"` | `"<="` |
| `"equal to"` | `"="`, `"equals"` |
| `"not equal to"` | `"!="` |

`left` and `right` are each an expression, an amount or a range. There are four outcomes, and a rule usually wants something different done for each.

| Outcome | `known` | `answer` |
|---|---|---|
| It is so | `"exactly"` | `True` |
| It is not so | `"exactly"` | `False` |
| It cannot be told from what was given | `"not known"` | `None` |
| The question makes no sense, such as kilograms against metres | `"refused"` | `None` |

```python
import certified_maths as cm

CASES = [{"weight": "29500 g"}, {"weight": "31 kg"}, {}, {"weight": ("29.5", "30.5", "kg")}, {"weight": "30 m"}]

for values in CASES:
    result = cm.compare("weight", "over", "30 kg", values=values)
    print(result.known, "|", result.answer, "|", result.why)
```

It prints:

```
exactly | False | The value of weight, 29500 g, is not over 30 kg.
exactly | True | The value of weight, 31 kg, is over 30 kg.
not known | None | The value of weight is not given, so whether weight is over 30 kg is not known. Giving weight a value would settle it.
not known | None | The value of weight lies between 29.5 kg and 30.5 kg, a range that includes values over 30 kg and values that are not, so whether it is over 30 kg is not known. A narrower range in which every value, or no value, is over 30 kg would settle it.
refused | None | The units m and kg measure different things, so weight cannot be compared with 30 kg.
```

**Two sides that share an uncertain name move together,** and the comparison takes account of it. Here the first side is always ahead by 1, although the two ranges overlap:

```python
import certified_maths as cm

print(cm.compare("x + 1", "over", "x", values={"x": ("0", "10")}))
```

It prints:

```
Result(answer=True, known='exactly',
       why='For every value of x in its range, x + 1 is over x. The first less the second is 1.')
```

## Best values

`maximise(objective, constraints, values=None, solver="auto")` gives the greatest value of a linear objective within linear constraints and the point where it occurs. `minimise` takes the same arguments and gives the least value.

- `objective` is a linear expression.
- `constraints` is a list of constraints, or one text with a constraint on each line or separated by `;`.
- `values` gives a number for each name that is a constant. Every other name is an unknown.

Three points catch people out:

- **An unknown may be negative.** A quantity that cannot be negative needs a constraint such as `"a >= 0"`.
- **A strict inequality is refused.** `x < 4` has no greatest x, so a limit has to be written `x <= 4`.
- **Units are not accepted here.** Put every figure in the same units first.

```python
import certified_maths as cm

rules = ["x + y <= 4", "x + 3*y <= 6", "x >= 0", "y >= 0"]
best = cm.maximise("price*x + 2*y", rules, values={"price": "3"}, solver="own")
print(best)
print(best.evidence)
print(cm.maximise("x", ["x < 4"]).why)
print(cm.maximise("x", ["x >= 0"], solver="own").why)
```

It prints:

```
Result(answer=12, known='exactly', where={'x': 4, 'y': 0},
       why='The greatest value of price*x + 2*y within the constraints is 12, at x = 4 and y = 0.')
{'point': {'x': '4', 'y': '0'}, 'dual': ['3', '0', '0', '1'], 'sense': 'max'}
The constraint x < 4 is strict, and only <=, >= and = are supported here.
The solver reports that x has no upper limit within the constraints. The package has no check for that kind of answer, so it is not established.
```

The `evidence` is a **certificate of optimality**: the point and the **dual figures**, one for each constraint in the order given. Every figure in it is an exact number written as text. Multiply each constraint by its figure and add them up: the left side becomes the objective and the right side becomes the best value, so no point that meets the constraints can do better. The chapter [Evidence](../ebook/chapters/03_evidence.md) of the book works through an example by hand.

Where the constraints cannot all be met, `answer` is `None`, `known` is `"exactly"` and the evidence holds the multipliers that show it.

## Impossible constraints

`impossible(constraints, values=None, solver="auto")` says whether a set of linear constraints can all be met.

- `answer=True` means that they cannot. `evidence` holds one multiplier for each constraint.
- `answer=False` means that they can. `where` holds a point that meets them all.

```python
import certified_maths as cm

rules = ["x + y = 10", "x <= 3", "y <= 4", "x >= 0"]
result = cm.impossible(rules, solver="own")
print(result.answer, "|", result.why)

conflict = [rule for rule, m in zip(rules, result.evidence["multipliers"]) if m != "0"]
print("In conflict:", conflict)

print(cm.impossible(["x + y = 10", "x <= 3", "y <= 7"], solver="own"))
```

It prints:

```
True | The constraints cannot all be met. With each written as an upper limit, adding them in the proportions -1, 1, 1 and 0 gives 0 <= -3, which is false. A negative proportion belongs to an equality, which can be added either way round.
In conflict: ['x + y = 10', 'x <= 3', 'y <= 4']
Result(answer=False, known='exactly', where={'x': 3, 'y': 7},
       why='The constraints can all be met, for example at x = 3 and y = 7.')
```

The constraints whose multiplier is not zero conflict among themselves. The list shows where something has to give way. A constraint left out of it, such as `x >= 0` here, plays no part in this conflict.

## Worst cases

`worst_case(expression, ranges, fixed=None, sense="least", unit=None)` gives the least or greatest value of an expression over every value of its inputs in their ranges.

- `ranges` gives each uncertain input its two ends.
- `fixed` gives a number or an amount for each other name.
- `sense` is `"least"` or `"greatest"`.

The core bounds the derivatives of the expression over the whole of the ranges. A derivative of one sign shows that the expression only rises or only falls in that input, so its extreme lies at an end. *The result therefore covers every value in the ranges and not a sample of them.*

```python
import certified_maths as cm

margin = cm.worst_case("budget - price*qty", {"price": ("1.10", "1.30", "GBP")},
                       fixed={"budget": "500 GBP", "qty": "400"})
print(margin)
print(cm.worst_case("x*(1 - x)", {"x": ("0", "1")}, sense="greatest").why)
print(cm.worst_case("x*(1 - x)", {"x": ("0", "0.5")}, sense="greatest").why)
```

It prints:

```
Result(answer=-20, known='exactly', unit='GBP', where={'price': 1.3},
       why='The least value of budget - price*qty over the ranges given is -20 GBP, at price = 1.3 GBP.')
The greatest value of x*(1 - x) over the ranges given is not known: over the range of x, the expression was not shown to only rise, only fall, or curve one way. Narrower ranges for x would settle it.
The greatest value of x*(1 - x) over the ranges given is 0.25, at x = 0.5.
```

The second question has an answer that the library does not find, because the greatest value lies in the middle of the range and not at an end. It says "not known" and names the input. Over the narrower range of the third question the answer is found.

`where` gives the point at which the extreme lies. Where the extreme is known only within an interval the library may be unable to tell which of two points it lies at. `where` is then `None`, and `why` names them.

## Checking an answer

Two functions check an answer that came from somewhere else. They find nothing themselves.

`check_optimum(objective, constraints, point, dual, sense="max", values=None)` checks a best point.

- `point` gives a value for each unknown.
- `dual` gives one figure for each constraint in the order given. A figure for an inequality is zero or more.

`check_impossible(constraints, multipliers, values=None)` checks multipliers that are meant to show that the constraints cannot all be met.

```python
import certified_maths as cm

rules = ["x <= 4", "y <= 3", "x + y <= 5"]
print(cm.check_optimum("x + y", rules, {"x": "4", "y": "1"}, ["0", "0", "1"]).why)
print(cm.check_optimum("x + y", rules, {"x": "4", "y": "3"}, ["0", "0", "1"]).why)
print(cm.check_optimum("x + y", rules, {"x": "1", "y": "1"}, ["0", "0", "1"]).why)

print(cm.check_impossible(["x >= 2", "x <= 1"], ["1", "1"]).why)
print(cm.check_impossible(["x >= 2", "x <= 1"], ["1", "0"]).why)
```

It prints:

```
At the point x = 4 and y = 1, x + y is 5, and the figures show that no point meeting the constraints gives more.
The point breaks the constraint x + y <= 5 by 2.
The figures show only that no point gives more than 5, and the point gives 2, so they do not show that the point is the best.
With each written as an upper limit, adding the constraints in the proportions 1 and 1 gives 0 <= -1, which is false, so they cannot all be met.
Adding the constraints in these proportions leaves -1*x on the left, so it does not show that they cannot all be met.
```

A refusal says what is wrong with the answer *or with the figures given for it*. A right answer with wrong figures is refused, because nothing has been shown.

The `evidence` of a result can be passed back as it stands: `check_optimum(objective, constraints, **result.evidence)` and `check_impossible(constraints, **result.evidence)`.

## Records

The `record` of a result holds what is needed to see later how the answer was reached and to check it again.

```python
import json

import certified_maths as cm
from certified_maths import servants

result = cm.compare("4200 GBP + 950 GBP", "over", "5000 GBP")
stored = json.dumps(result.to_dict())

# Later, perhaps in another program: each check in the record is made again.
record = json.loads(stored)["record"]
print(sorted(record))
for part in ("left", "right", "difference"):
    check = record[part]
    again = servants.check(check["question"], check["proposal"])
    print(part, "|", again["verdict"], "|", again["bound"], "|", check["binding"]["source"]["check"])
```

It prints:

```
['decision', 'difference', 'left', 'relation', 'right']
left | accepted | 5150/1 | substitution, rational
right | accepted | 5000/1 | substitution, rational
difference | accepted | 150/1 | substitution, rational
```

- `to_dict()` gives all eight fields with each fraction written as text, so that the result can be written as JSON.
- **A comparison is three checks:** the value of each side and the difference between them. A range in the question adds more, and the other functions hold one check each.
- **Each check holds four things:** the `question` as the core received it, the `proposal`, the `outcome` and a `binding` record. The binding record names the source of the answer and its version, the standing it claimed, the check that was made and the standing it earned.
- **The fingerprint of the core** is in the binding record under `checked_by`. It changes if a byte of the core's file changes.

Making the checks again shows that the arithmetic in a record is right. It does not show that the record is the one that was written at the time. A program that has to rule out alteration should sign its records or keep them where they cannot be changed.

For `maximise`, `minimise` and `impossible` the record also holds `"solver"`, which is `"HiGHS"` or `"own"`. The [specification](specification.md#10-records) gives the fields.

## Solvers

`maximise`, `minimise` and `impossible` can use either of two solvers. The argument `solver` selects one.

| `solver` | What is used |
|---|---|
| `"auto"` | HiGHS when it is installed, and the package's own solver when it is not |
| `"own"` | The package's own solver, an exact simplex in fractions |
| `"highs"` | HiGHS. Without it the result is "not known" and says how to install it |

HiGHS works in floating point, so its answer is treated as a suggestion. The library takes the constraints that HiGHS reports as tight, solves them as equations in exact fractions and tests the result. If a test fails it tries to repair the answer, asks HiGHS again by another method or falls back on its own solver for a small problem. Whatever comes out of this is then checked by the core.

**A problem can have more than one best point,** and the two solvers may then choose different ones. Both have the same value, and both pass the check.

## Problems held as matrices

A program that already holds its problem as numbers can use `certified_maths.linear`. The problem is to maximise `c x` subject to `A x <= b`, where each entry is a fraction, a whole number or a string such as `"3/4"` and the unknowns may take any sign.

```python
from certified_maths import linear

A = [["1", "0"], ["0", "1"], ["1", "1"]]
b = ["4", "3", "5"]
c = ["1", "1"]

kind, x, y, value = linear.solve(A, b, c, solver="own")
print(kind, [str(v) for v in x], [str(v) for v in y], value)

verdict = linear.check_optimum(A, b, c, x, y)
print(verdict["verdict"], verdict["standing"], verdict["bound"])

wrong = linear.check_optimum(A, b, c, ["4", "3"], y)
print(wrong["verdict"], "|", wrong["refusal"]["why"]["law"], "|", wrong["refusal"]["why"]["detail"])
```

It prints:

```
optimal ['2', '3'] ['0', '0', '1'] 5
accepted EXACT 5/1
refused | row 2 | the model breaks this row by the amount
```

**`linear.solve` does not have its answer checked by the core.** At this level the solver and the check are separate calls, and a program should make both. The first element of what `solve` returns is `"optimal"`, `"infeasible"`, `"unbounded"` or `"failed"`. Multipliers for an infeasible problem are checked with `linear.check_impossible(A, b, y)`.

## Servants and the core

The functions described so far are the front of the library. Behind them are the servants, the core and the contract that joins them. A program needs these directly when it wants a kind of answer that the functions do not offer, or when it has a source of answers of its own.

![The functions, the servants, the contract and the core, and which of them is trusted](images/layers.svg)

The servants that come with the library are these.

| Servant | Kind of question |
|---|---|
| `servant_rational` | An exact value, and the least or greatest value over a region from its corners |
| `servant_lp` | Linear problems, by an exact simplex |
| `servant_highs` | Linear problems, by HiGHS with each answer rebuilt in fractions |
| `servant_numerics` | A bound over a region, a root or an integral, by subdivision |
| `servant_boxes` | Whether some point of a region satisfies a set of laws |

`servants.ask(servant, question)` calls a servant and returns its proposal. A servant that crashes gives a proposal of the kind `failed`. `servants.check(question, proposal)` has the core check the proposal and returns an **outcome**. The outcome has one of four verdicts.

| Verdict | Meaning |
|---|---|
| `accepted` | The evidence holds. `earned` gives the standing, and `bound` the answer |
| `refused` | The evidence fails. `request` says which check, which law and by how much |
| `undecided` | The check could not settle the matter. `request` says what would |
| `report` | The servant gave no evidence, so nothing was established |

A servant that says "there is no solution" and offers nothing in support therefore earns a `report`, however reliable it usually is. The one exception is a question with a small finite set of choices, which the core can go through by itself.

### Evidence and the question

**Evidence may complete a question. It may not change it.** The contract holds every proposal to that rule. It also refuses a question that contradicts itself, such as one that fixes a quantity and asks for its best value.

```python
from certified_maths import servants

LINE = {"quantities": {"x": "1"}, "definitions": [{"name": "y", "unit": "1", "expr": "x"}]}


def proposal(kind, claim, standing, evidence):
    return {"servant": "outside", "version": "1", "kind": kind, "claim": claim, "claimed_standing": standing,
            "certificate_object": evidence}


# The question fixes x at 1. The evidence is about x = 2.
value = {"form": "value", "unknowns": [{"name": "y"}], "laws": LINE, "held": {"x": "1"}}
outcome = servants.check(value, proposal("value", "2", "EXACT", {"at": {"x": "2"}}))
print(outcome["verdict"], "|", outcome["request"]["why"]["detail"])

# The question asks for the integral from 0 to 10. The evidence stops at 1.
area = {"form": "bound", "unknowns": [{"name": "y", "integral": {"var": "x"}}], "laws": LINE, "world": {"x": ["0", "10"]}}
outcome = servants.check(area, proposal("bound", ["-1", "2"], "MEASURED", {"points": ["0", "1"]}))
print(outcome["verdict"], "|", outcome["request"]["why"]["detail"])
```

It prints:

```
refused | the question asks for a value at the figures it gives, and the evidence gives others
refused | the points do not run over the range asked about, [0/1, 10/1]
```

In both cases the arithmetic of the evidence is right, and it belongs to another question.

## Declarations

A question to a servant rests on a **declaration**: the quantities with their units, the definitions built from them and the laws they should satisfy. It is plain data and can be kept in a file.

```python
from certified_maths import certify

TANK = {
    "quantities": {"depth": "m", "area": "m^2", "density": "kg/m^3", "limit": "kg"},
    "definitions": [
        {"name": "volume", "unit": "m^3", "expr": ["*", "area", "depth"]},
        {"name": "mass", "unit": "kg", "expr": ["*", "volume", "density"]},
    ],
    "laws": [{"name": "floor", "rel": ["<=", "mass", "limit"]}],
}

held = {"depth": "3/2", "area": "4", "density": "1000", "limit": "7000"}
print(certify.value_of(TANK, "mass", held))
print(certify.check_value(TANK, "mass", held, "6000")["standing"])

wrong = {**TANK, "laws": [{"name": "floor", "rel": ["<=", "volume", "limit"]}]}
try:
    certify.compile_decl(wrong)
except certify.Refused as fault:
    print(fault.law, "|", fault.detail)
```

It prints:

```
6000
EXACT
floor | unit mismatch: the two sides of m^3 and kg
```

The units of every definition and every law are checked when the declaration is read. A law that compares a volume with a mass is refused before any figure is put into it, and the refusal names the law.

## Checking a plan

`servants.check_outcome` takes a plan and checks it against every law of a declaration over every condition in a range. The question has the form `"check"`, its `world` gives the range of each uncertain quantity and its `outcome` holds the plan.

```python
from certified_maths import servants

ROUND = {
    "quantities": {"battery": "kWh", "distance": "km", "use": "kWh/km", "reserve": "kWh"},
    "definitions": [{"name": "left", "unit": "kWh", "expr": ["-", "battery", ["*", "distance", "use"]]}],
    "laws": [{"name": "reserve kept", "rel": [">=", "left", "reserve"]}],
}


def check(distance, claimed):
    outcome = servants.check_outcome({
        "form": "check", "laws": ROUND, "held": {"battery": "60", "reserve": "12"},
        "world": {"use": ["3/25", "9/50"]},
        "outcome": {"held": {"distance": distance}, "claims": {"left": claimed}, "proposer": "planner"}})
    print(distance, "km:", outcome["verdict"])
    for fault in (outcome.get("broken") or []):
        print("  broken:", fault["law"], "| short by", fault["amount"], fault["unit"], "| at", fault["given"])
    for fault in (outcome.get("claims_wrong") or []):
        print("  wrong:", fault["law"], "| certified", fault["certified"])


check("250", "15")
check("250", "20")
check("300", "6")
```

It prints:

```
250 km: accepted
250 km: refused
  wrong: claimed least of left | certified 15/1
300 km: refused
  broken: reserve kept | short by 6/1 kWh | at {'use': '9/50'}
```

The first plan keeps the reserve at the worst rate of use, and the margin it claims is right. The second is refused for its claim alone. The third runs short by 6 kWh when the van uses 0.18 kWh for each kilometre.

A claim has to equal the certified value unless the question gives a `tolerance`, such as `{"relative": "1/1000000"}`. A claim accepted within a tolerance earns the standing `MEASURED`.

## Writing a servant

A servant is a function that takes a question and returns a proposal. Any source of answers can be wrapped in this way: another solver, a service reached over a network or a language model.

**A servant's answers are not trusted, and its code is not contained.** The function runs inside the calling program with that program's rights. Code from an outside source should be run in a process or on a machine of its own, and the wrapper should pass on only what it returns.

The example wraps a source that is right about one question and wrong about another. The check needs no knowledge of which is which.

```python
from certified_maths import servants

LOAN = {
    "quantities": {"principal": "1", "rate": "1"},
    "definitions": [{"name": "owed", "unit": "1", "expr": ["*", "principal", ["pow", ["+", "1", "rate"], 2]]}],
}


def outside_source(question):
    """Stands for a program that is not trusted. It remembers one answer and gives it to everybody."""
    return {"servant": "outside source", "version": "1", "kind": "value", "claim": "1210",
            "claimed_standing": "EXACT", "said": "I am certain of this."}


for principal in ("1000", "1100"):
    question = {"form": "value", "unknowns": [{"name": "owed"}], "laws": LOAN,
                "held": {"principal": principal, "rate": "1/10"}}
    proposal = servants.ask(outside_source, question)
    outcome = servants.check(question, proposal)
    print(principal, "|", outcome["verdict"], "|", outcome["earned"], "| ignored:", outcome["ignored"])
    if outcome["verdict"] == "refused":
        print("  ", outcome["request"]["why"]["detail"])
```

It prints:

```
1000 | accepted | EXACT | ignored: ['said']
1100 | refused | None | ignored: ['said']
   the claim exceeds the value by the amount (value 1331/1)
```

- **`claimed_standing` is kept beside the standing earned** and has no effect on it.
- **`said` is never read.** Any field that the contract does not define is listed as ignored.
- **`certificate_object` carries the evidence** for kinds of answer that need it. A plain value needs none, because the core substitutes and compares. The [specification](specification.md#7-evidence) lists the evidence for each kind.

`servants.compete(question, proposals)` takes several proposals to the same question, checks each one and returns the first accepted at the highest standing. Where two intervals are accepted for the same quantity it also gives the part they have in common. Two intervals that each hold a root are left as they are, because they may hold different roots.

## Example programs

The folder `examples/` holds five programs that run as they stand.

### Billing rule

Four invoices meet a rule with a limit in it. Two of them are held, each with the reason.

`examples/billing_rule.py` prints:

```
An invoice over 5000 GBP needs a second approver.
A-101: send to a second approver. The value of goods + carriage, 5150 GBP, is over 5000 GBP.
A-102: pay. The value of goods + carriage, 5000 GBP, is not over 5000 GBP.
A-103: hold. The value of carriage is not given, so whether goods + carriage is over 5000 GBP is not known. Giving carriage a value would settle it.
A-104: hold. The value of goods + carriage lies between 4980 GBP and 5020 GBP, a range that includes values over 5000 GBP and values that are not, so whether it is over 5000 GBP is not known. A narrower range in which every value, or no value, is over 5000 GBP would settle it.
```

### Rota

Three people cannot cover 30 hours. The program shows the evidence, has it checked again and finds the cheapest rota once a fourth person joins.

`examples/rota.py` prints:

```
Impossible: True
The constraints cannot all be met. With each written as an upper limit, adding them in the proportions 1, 1, 1, 1, 0, 0 and 0 gives 0 <= -6, which is false.
Figures: ['1', '1', '1', '1', '0', '0', '0']
Checked again: True
The least value of 15*ann + 14*bob + 16*cat + 20*dan within the constraints is 480, at ann = 8, bob = 8, cat = 8 and dan = 6.
```

### Delivery range

The charge left in an electric van is found at the worst distance and load in a range and compared with the depot's rule.

`examples/delivery_range.py` prints:

```
The least value of battery - distance * (base + extra * load) over the ranges given is 26.88 kWh, at distance = 240 km and load = 900 kg.
The value of left, 26.88 kWh, is at least the value of 60 kWh / 5, 12 kWh.
```

### Proposed answers

Three answers to one question come from an outside source. The first breaks the budget. The second is allowed and is not the best. The third is used.

`examples/proposed_answers.py` prints:

```
How should 40 hours be split between two products to earn the most?
the first: refused. The point breaks the constraint 20*a + 10*b <= 600 by 100.
the second: refused. The figures do not match the objective: for b they give 20 where the objective has 30.
the third: used. At the point a = 20 and b = 20, 40*a + 30*b is 1400, and the figures show that no point meeting the constraints gives more.
```

### Roots and integrals

The lower layer finds and checks a root and an integral and refuses a root that has been tampered with.

`examples/roots_and_integrals.py` prints:

```
The root of x*x - 2 between 1 and 2: accepted as MEASURED, between 1.414213 and 1.414214
The integral of x*x - 2 from 2 to 3: accepted as MEASURED, between 4.294312 and 4.372437
A wrong root: refused
```

## Release manifests and pins

A program that depends on checked answers may want to be sure that the checker itself has not changed. Each release therefore has a **manifest** that lists every file of the library with its sha256. The manifests are carried in the installed package.

A program keeps a small **pin file** beside its own code:

```json
{"release": "certified-maths-2.0",
 "release_sha256": "fdab3f3c1ac2df978e443f7b3bd50cf03fccb19061295455c121394106ccf923"}
```

`python tools/check_pin.py PIN.json`, from this repository, reports whether the pin holds. If it does not, the message names the cause: the manifest is absent or differs from the one pinned, a file is missing or a file's contents have changed. The tool is one file that uses only the standard library, and a program can carry a copy of it and call `check_pin.load("PIN.json")` in place of an import.

The library is looked for in three places in this order:

1. the folder named by the environment variable `CERTIFIED_MATHS_HOME`, and no other place when it is set;
2. the folder named by the pin's `"home"`, when the pin has one and the folder is there;
3. the installed package.

A pin guards against a file that has changed. It does not replace an exact version in the program's requirements, such as `certified-maths==2.0`.

## Limits

These are the points at which the library stops. Each is reported where it is met.

- `maximise`, `minimise` and `impossible` take linear constraints and figures without units. Their unknowns are real numbers.
- `worst_case` settles a question where each input makes the expression only rise, only fall or curve in one way. It does not divide a range into parts. `servant_numerics` in the lower layer does.
- A range given to `evaluate` or `compare` is used through the same search. Where the search does not settle, one interval evaluation is used, and it can be wider than the true range when a name appears more than once.
- The core goes through a finite set of choices itself up to 100,000 points. Above that it says so.
- Interval arithmetic relies on the standard behaviour of 64-bit floating point in Python: correct rounding, with no flushing of very small numbers to zero.
