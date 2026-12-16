# 8. The library

The earlier chapters described an idea. This one describes what the library does with it, where it stops and where to read further.

## Functions

The library is used through a small set of functions. Each function accepts a textual expression or constraint and returns a `Result` describing the answer and its certainty.

1. **`evaluate` gives the value of an expression** with its units, exactly or within an interval.
2. **`compare` decides a limit**, or says what would decide it.
3. **`maximise` and `minimise` find an optimum** under linear constraints and supply a certificate of optimality.
4. **`impossible` shows that rules cannot all be met** or gives a point that meets them.
5. **`worst_case` finds the extreme** of an expression over whole ranges of its inputs.
6. **`check_optimum` and `check_impossible` check an answer** that came from somewhere else.

Beneath them lie the servants, the core and the contract that joins them. A program uses these directly when it wants a root, an integral or a bound over a region, when it has several rules with units to declare or when it wishes to connect a source of answers of its own.

## A complete example

The program asks an outside source for a plan and uses the plan only if it passes. The source here is a list of three proposals. It could be a solver or a language model.

```python
from certified_maths import check_optimum

OBJECTIVE = "40*a + 30*b"
RULES = ["a + b <= 40", "20*a + 10*b <= 600", "a >= 0", "b >= 0"]
PROPOSALS = [({"a": "30", "b": "10"}, ["40", "0", "0", "0"]),
             ({"a": "30", "b": "0"}, ["0", "2", "0", "0"]),
             ({"a": "20", "b": "20"}, ["20", "1", "0", "0"])]

for point, figures in PROPOSALS:
    result = check_optimum(OBJECTIVE, RULES, point, figures)
    if result.answer:
        print("Use", point)
        break
    print("Ask again:", result.why)
```

It prints:

```
Ask again: The point breaks the constraint 20*a + 10*b <= 600 by 100.
Ask again: The figures do not match the objective: for b they give 20 where the objective has 30.
Use {'a': '20', 'b': '20'}
```

## Limitations

The [guide](../../docs/guide.md#limits) lists the points at which the library stops. The main ones are these.

- **The check covers the question that was asked.** Whether it was the right question is for the people who use the library.
- **Linear problems only** for optimisation and infeasibility, with unknowns that are real numbers. Whole-number unknowns are not supported.
- **Arithmetic only.** Exponentials, logarithms and trigonometric functions are not included.
- **Moderate size.** The library has been tested up to 150 unknowns and 600 constraints with HiGHS installed. Its own solver suits about ten unknowns.
- **"Not known" is sometimes the library's limit** and not a property of the question.

## Further reading

The library is installed with `pip install certified-maths`, and the [README](../../README.md) has a first example that runs.

| Document | Contents |
|---|---|
| **[Quickstart](../../docs/quickstart.md)** | Five minutes with the library |
| **[Guide](../../docs/guide.md)** | Each part of the library with an example that runs |
| **[Specification](../../docs/specification.md)** | The forms, the checks and the evidence each one needs |
| **[Use cases](../../docs/use-cases.md)** | The situations in which the library is used |

On certifying algorithms in general: R. M. McConnell, K. Mehlhorn, S. Näher and P. Schweitzer, "Certifying algorithms", *Computer Science Review* 5(2), 2011.

---

Previous: [Architectures](07_architectures.md) | [Contents](../index.md)
