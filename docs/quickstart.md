# Quickstart

This page takes about five minutes. It decides a rule with a limit in it, finds the best way to split some hours and shows that a rota cannot be covered. No knowledge of the rest of the library is needed.

## Installation

```
pip install certified-maths
```

## Questions

A small workshop has three questions:

- **an invoice rule**: an invoice over 5,000 GBP needs a second approver;
- **a split of hours**: 40 hours and a budget of 600 are to be divided between two products so as to earn the most;
- **a rota**: three people who each work at most 8 hours are to cover 30 hours.

## The program

Save this as a file and run it.

```python
from certified_maths import check_optimum, compare, impossible, maximise

# The invoice rule, for an amount that is known and for one that is only estimated.
print(compare("4200 GBP + 950 GBP", "over", "5000 GBP"))
print(compare(("4990", "5010", "GBP"), "over", "5000 GBP"))

# The split of hours.
rules = ["a + b <= 40", "20*a + 10*b <= 600", "a >= 0", "b >= 0"]
best = maximise("40*a + 30*b", rules, solver="own")
print(best)

# The same answer, checked as if it had come from somewhere else.
print(check_optimum("40*a + 30*b", rules, **best.evidence).why)

# The rota.
print(impossible(["ann + bob + cat >= 30", "ann <= 8", "bob <= 8", "cat <= 8"]))
```

It prints:

```
Result(answer=True, known='exactly',
       why='The value of 4200 GBP + 950 GBP, 5150 GBP, is over 5000 GBP.')
Result(answer=None, known='not known', unit='GBP', interval=(4990, 5010),
       why='The amount lies between 4990 GBP and 5010 GBP, a range that includes values over 5000 GBP and values that are not, so whether it is over 5000 GBP is not known. A narrower range in which every value, or no value, is over 5000 GBP would settle it.')
Result(answer=1400, known='exactly', where={'a': 20, 'b': 20},
       why='The greatest value of 40*a + 30*b within the constraints is 1400, at a = 20 and b = 20.')
At the point a = 20 and b = 20, 40*a + 30*b is 1400, and the figures show that no point meeting the constraints gives more.
Result(answer=True, known='exactly',
       why='The constraints cannot all be met. With each written as an upper limit, adding them in the proportions 1, 1, 1 and 1 gives 0 <= -6, which is false.')
```

## Steps

1. **Write the question as text.** An amount is a number with its unit, such as `"4200 GBP"`. A constraint is written as it would be on paper, such as `"a + b <= 40"`.
2. **Give a range where an amount is only roughly known.** `("4990", "5010", "GBP")` is an amount somewhere between the two. The range crosses the limit, so the rule is not decided, and `why` says what would decide it.
3. **Read `known` before `answer`.** `known` says whether the answer was established exactly, lies within an interval, is not known or was refused. `answer` is `None` in the last two cases.
4. **Keep the evidence.** `best.evidence` holds the point and one figure for each rule. They are what shows that no other split earns more, and `check_optimum` takes them as they are.
5. **Show `why` to a person.** It is one or two complete sentences.

`solver="own"` selects the package's own solver so that this page prints the same thing everywhere. Without it the library uses HiGHS when that is installed.

## Using a result in a rule

A program that acts on a `Result` has three branches to write:

```python
from certified_maths import compare


def route(amount):
    result = compare(amount, "over", "5000 GBP")
    if result.known != "exactly":
        return "hold: " + result.why
    return "second approver" if result.answer else "pay"


print(route("5150 GBP"))
print(route("5000 GBP"))
print(route("5150 USD"))
```

It prints:

```
second approver
pay
hold: The units USD and GBP are different, and the package does not convert between them, so 5150 USD cannot be compared with 5000 GBP.
```

`result.answer` is `None` when the matter is not decided, and `None` counts as false in an `if`. A program that tests `answer` alone would therefore pay the third invoice. **Test `known` first.**

## Next steps

| To do this | Read |
|---|---|
| Work with amounts, units and ranges | [Guide: Text forms](guide.md#text-forms) and [Guide: Units](guide.md#units) |
| Find the worst case over a range of inputs | [Guide: Worst cases](guide.md#worst-cases) |
| Check the answers of a solver or a language model | [Guide: Checking an answer](guide.md#checking-an-answer) |
| Connect a source of answers of your own | [Guide: Writing a servant](guide.md#writing-a-servant) |
| Understand the idea behind it | The book, [Checked Answers](../ebook/index.md) |
