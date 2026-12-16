# certified-maths

**certified-maths is a Python library for exact arithmetic, verified optimisation and comparisons under uncertainty.** It distinguishes results that have been established exactly, values enclosed within a certified interval, questions that remain undecided and questions or proposals that are invalid.

An answer may come from the library's own solver or from any outside source. The library checks the mathematical evidence for it before returning it, whatever confidence the source reports.

## Installation

```
pip install certified-maths
```

The package is imported as `certified_maths`. It needs Python 3.10 or later and uses only the standard library. Larger optimisation problems are answered much faster with HiGHS, an established solver, which is an optional extra:

```
pip install "certified-maths[highs]"
```

## Example

An accounts department has a rule: *an invoice over 5,000 GBP needs a second approver*. Four invoices arrive. The third has no figure yet for the carriage, and the fourth has only an estimate.

```python
from certified_maths import compare

INVOICES = [
    {"goods": "4200 GBP", "carriage": "950 GBP"},
    {"goods": "4200 GBP", "carriage": "800 GBP"},
    {"goods": "4200 GBP"},
    {"goods": "4200 GBP", "carriage": ("780", "820", "GBP")},
]

for amounts in INVOICES:
    result = compare("goods + carriage", "over", "5000 GBP", values=amounts)
    print(result.answer, "|", result.known, "|", result.why)
```

It prints:

```
True | exactly | The value of goods + carriage, 5150 GBP, is over 5000 GBP.
False | exactly | The value of goods + carriage, 5000 GBP, is not over 5000 GBP.
None | not known | The value of carriage is not given, so whether goods + carriage is over 5000 GBP is not known. Giving carriage a value would settle it.
None | not known | The value of goods + carriage lies between 4980 GBP and 5020 GBP, a range that includes values over 5000 GBP and values that are not, so whether it is over 5000 GBP is not known. A narrower range in which every value, or no value, is over 5000 GBP would settle it.
```

- **The sum is exact.** The second invoice comes to 5,000, which is not over 5,000, and no rounding can move it across the limit.
- **"Not known" is an answer.** The program can hold the last two invoices and say what it is waiting for.
- **The unit is part of the amount.** An invoice in dollars would be refused, because the library does not convert between currencies.

## Documentation

| If you are | Start with | Then |
|---|---|---|
| **A developer** who wants to try it | The [Quickstart](https://github.com/pcoz/certified-maths/blob/main/docs/quickstart.md), five minutes | The [Guide](https://github.com/pcoz/certified-maths/blob/main/docs/guide.md), with an example for each part |
| **An architect** weighing the idea | The book, [Checked Answers](https://github.com/pcoz/certified-maths/blob/main/ebook/index.md) | The [Specification](https://github.com/pcoz/certified-maths/blob/main/docs/specification.md) |
| **An analyst** asking what it is good for | The [Use cases](https://github.com/pcoz/certified-maths/blob/main/docs/use-cases.md) | The programs in `examples/` |

## Functions

Each function accepts expressions and constraints as text and returns a `Result` with the answer, how well it is known and the reason in words.

| Function | Question it answers |
|---|---|
| `evaluate` | What is this expression worth? |
| `compare` | Is this amount over, under, at least, at most or equal to that one? |
| `maximise`, `minimise` | What is the optimum of a linear objective within these linear constraints? |
| `impossible` | Are these linear constraints infeasible? |
| `worst_case` | What is the least or greatest value over every input in these ranges? |
| `check_optimum`, `check_impossible` | Is this answer, which came from somewhere else, right? |

| `known` | Meaning |
|---|---|
| `"exactly"` | Established in exact fractions |
| `"within"` | The true value was shown to lie inside `interval` |
| `"not known"` | A fair question that could not be settled. `why` says what would settle it |
| `"refused"` | The question made no sense, or a proposed answer did not pass. `why` says what failed |

Beneath these functions the library can also check roots, integrals, bounds over a region and the absence of any solution in a region.

## Comparisons with three outcomes

A condition in a program is either true or false, so an amount that is missing or only roughly known has to be forced to one side before it can be tested. `compare` keeps the third outcome apart. Where an amount is missing it names the amount. Where an amount lies in a range it decides the matter if the whole range falls on one side of the limit, and otherwise says that a narrower range is needed.

![A limit with amounts beside it: one range wholly below, one crossing the limit, one wholly above and one amount missing](https://raw.githubusercontent.com/pcoz/certified-maths/main/docs/images/three-outcomes.svg)

## Finding and checking

**A wrong amount looks the same as a right one.** A program that receives a number from a solver, a service or a language model has nothing to tell the two apart. Checking an answer is usually far easier than finding it, however, once the figures that support it are supplied. The library is divided accordingly.

- A **servant** finds an answer and supplies the evidence for it. Its answers are not trusted.
- The **core** checks the evidence. It is one file that uses only the standard library, and only the core can establish that an answer is right.

![A servant proposes an answer with its evidence, the core checks the evidence, and the answer is accepted, refused or left undecided](https://raw.githubusercontent.com/pcoz/certified-maths/main/docs/images/finding-and-checking.svg)

Two rules hold the evidence to the question that was asked. **A question has to be consistent before any evidence is considered. Evidence may complete a question, and it may not change it.**

## Uses

- **Business rules** whose limits have to be decided exactly, or held with the reason.
- **Language models and agents** that propose figures, of which the program uses only those that pass.
- **Outside solvers** that are fast, new or closed, behind one check that does not depend on them.
- **Safety margins** established over a whole range of conditions and not a sample of them.
- **Plans and rotas** that are infeasible, with the constraints that conflict.
- **Audit**, where a stored result can have its checks made again.

![certified-maths stands between the sources that propose answers and the systems that act on them](https://raw.githubusercontent.com/pcoz/certified-maths/main/docs/images/architecture.svg)

## Limitations

1. **The check covers the question that was asked.** It cannot tell whether that was the question intended, or whether the figures put into it are true.
2. **It has not been formally verified.** The core is trusted for the mathematics. The parts that read the text, handle the units and hold the evidence to the question are trusted as well, and are tested and not proved.
3. **A servant's code is not contained.** It runs with the rights of the program that calls it. Code from an outside source should be run apart and only its proposals passed to the library.
4. **Optimisation is linear, with real-valued unknowns and no units.** Whole-number unknowns are not supported.
5. **Expressions are arithmetic only:** `+ - * /`, whole-number powers, square roots, absolute values, minimum and maximum.
6. **Size.** The library's own solver suits about ten unknowns. With HiGHS the library has been tested up to 150 unknowns and 600 constraints.
7. **"Not known" is sometimes the library's limit** and not a property of the question. `why` says so where that is the case.

## Tests

From the root of the repository:

```
pip install ".[test]"
python -B -m pytest
```

The tests take several minutes, and longer with HiGHS installed. They compare the core with independent references and offer it wrong answers, answers to other questions and damaged proposals.

## Licence

certified-maths is released under the MIT licence. Copyright © 2026 Edward Chalk. See [LICENSE](https://github.com/pcoz/certified-maths/blob/main/LICENSE).
