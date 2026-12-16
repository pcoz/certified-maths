# certified-maths use cases

This document lists the situations in which the library is useful and says for each one which part of the library does the work and what the developer has to supply. It ends with the situations that the library does not suit. The [guide](guide.md) explains the library itself, and the [specification](specification.md) gives the forms in full.

## Summary

The use cases fall into three groups.

| Group | Use case | Main functions |
|---|---|---|
| Deciding | A limit in a rule | `compare`, `evaluate` |
| | An amount too close to a limit to call | `compare` with a range |
| | A missing amount | `compare`, `evaluate` |
| Checking | Arithmetic proposed by a language model | `check_optimum`, `check_impossible`, `servants.check` |
| | A solver that is fast, new or not trusted | `check_optimum`, `linear` |
| | A plan checked against its rules under every condition | `servants.check_outcome` |
| | A record for audit | `Result.record`, `Result.to_dict` |
| Finding | The worst case over a range of inputs | `worst_case` |
| | Evidence that something cannot be done | `impossible` |
| | Allocation and scheduling | `maximise`, `minimise` |
| | A bound, a root or an integral with a stated error | `evaluate`, `servant_numerics` |
| | Teaching | the whole package |

## Deciding

The use cases in this group replace a comparison in a program with one that is exact, knows its units and can say that it does not know.

### A limit in a rule

**Situation.** A program applies rules that compare amounts. A claim over 5,000 needs a second approver. A parcel over 30 kilograms goes by freight. A tenant who earns less than a certain multiple of the rent is asked for a guarantor. The comparison is usually a line of floating-point code, and the units are left to the programmer's memory.

**Use.** Call `compare` with the two sides as they are written in the rule:

`compare("rent + bills", "at most", "1500 GBP", values={"rent": "1200 GBP", "bills": "250 GBP"})`

The sum is made in exact fractions. Units of measurement are converted, so `30 kg` compares with `25000 g`. A unit outside the library's table, such as a currency, is carried as a label and compares only with itself.

**What the developer supplies.** The rule as two expressions and a relation, and the amounts of the case.

**What it does not claim.** The library decides the comparison it was given. Whether the rule says "over" or "at least" is for whoever owns the rule.

### An amount too close to a limit to call

**Situation.** A measured or estimated amount is known only within a range, and the range crosses the limit. Reporting "over" or "under" would be a guess.

**Use.** Give the amount as a range: `compare(("5190", "5210", "GBP"), "over", "5200 GBP")`. If the whole range falls on one side the matter is decided. If it crosses the limit, `known` is `"not known"`, `interval` holds the two ends and `why` says that a narrower range would settle it.

**What the developer supplies.** The two ends of the range, taken from the accuracy of the measurement or the terms of the estimate.

### A missing amount

**Situation.** A case arrives without one of its figures. Most programs treat the figure as zero, raise an error or skip the rule.

**Use.** Leave the figure out of `values`. `compare` and `evaluate` return `"not known"` and name the figure that is missing. The program can ask for it and call again.

**With hole-form.** A program that has many such gaps to manage can pass each one to whoever can supply it. The library [hole-form](https://github.com/pcoz/hole-form) gives a missing fact a standard form for that purpose.

## Checking

The use cases in this group start from an answer that already exists. The library does not need to know where it came from.

### Arithmetic proposed by a language model

**Situation.** A language model is asked for a calculation as part of a larger task. It is often right and sometimes wrong, and it states both in the same way.

**Use.** Ask the model for the answer *and* for the figures that support it: the point and the dual figures for a best value, or the multipliers for a plan that cannot be met. Pass them to `check_optimum` or `check_impossible`. A wrong answer is refused with a sentence that says which constraint or figure failed, and that sentence can be given back to the model.

For a plain sum there is no need to ask the model at all. Give `evaluate` the expression.

**What it does not claim.** The check shows that the answer follows from the constraints. It does not show that the model turned the user's request into the right constraints, so these should be shown to a person or written by the program.

### A solver that is not trusted

**Situation.** A program depends on a numerical solver. The solver works in floating point, or is new, or is maintained by somebody else.

**Use.** Let the solver find the answer and have the core check it. The library already does this with HiGHS: it takes the solver's answer as a suggestion, rebuilds it in exact fractions and has the core check the result. Another solver is connected by writing a servant, which the [guide](guide.md#writing-a-servant) describes.

**What the developer supplies.** A function that calls the solver and returns its answer with the evidence that the [specification](specification.md#7-evidence) lists for that kind of answer.

### A plan checked against its rules under every condition

**Situation.** A plan has to satisfy several rules whatever the conditions turn out to be within stated limits, such as a delivery round under any load and any traffic in a range.

**Use.** Declare the quantities and the rules, give each uncertain condition its range and pass the plan to `servants.check_outcome`. The core finds the worst case of each rule over the whole range. A plan that fails is refused with every broken rule named, the conditions at which each breaks and by how much.

**What the developer supplies.** A declaration of the quantities with their units and of the rules. The guide's section on [declarations](guide.md#declarations) shows one.

### A record for audit

**Situation.** An organisation may have to show later how an amount in a decision was arrived at.

**Use.** Store `result.to_dict()` with the decision. Its `record` holds each check that was made: the question as the core received it, the proposal, the verdict and a record that names the source of the answer and gives a fingerprint of the core file that checked it. Anyone who has the library can make the checks again from what was stored. The guide's section on [records](guide.md#records) does so.

**What it does not claim.** The record shows that the arithmetic is right. It does not show that the figures put into it were true.

## Finding

The use cases in this group ask the library for the answer as well as for the check.

### The worst case over a range of inputs

**Situation.** A design has to hold for every value of an input that is not known in advance: every wind speed up to a limit, every price in a band or every load within a tolerance. Testing a sample of values does not show that the design holds between them.

**Use.** `worst_case("budget - price*qty", {"price": ("1.10", "1.30", "GBP")}, fixed={"budget": "500 GBP", "qty": "400"})` gives the least value over every price in the range and, where it can be established, the price at which it occurs. Where the library cannot settle the question it says "not known" and names the input whose range would have to be narrowed.

**What the developer supplies.** The expression, the fixed values and the two ends of each uncertain input.

### Evidence that something cannot be done

**Situation.** No rota satisfies all the rules, no mixture meets every limit or no allocation fits the budget, and somebody has to be convinced of it.

**Use.** `impossible([...])` returns `answer=True` with one multiplier for each constraint. Adding the constraints in those proportions gives a statement that is plainly false. The constraints whose multiplier is not zero are the ones that conflict, so the figures also show *where to give way*.

**What it does not claim.** The constraints named by the multipliers conflict among themselves. There may be other conflicts in the same set.

### Allocation and scheduling

**Situation.** A program has to choose quantities that make something as large or as small as possible within linear limits: a budget to split, amounts to make or hours to assign.

**Use.** `maximise` and `minimise` return the optimum, the point at which it occurs and a certificate that no other point does better. There are two solvers.

| Solver | Suits | Time |
|---|---|---|
| The package's own | Up to about ten unknowns. It works in exact fractions and needs nothing installed | 2.3 seconds for 12 unknowns and 48 constraints |
| HiGHS, with each answer rebuilt in exact fractions | Larger problems. Tested up to 150 unknowns and 600 constraints | 0.008 seconds for the same problem, 0.4 seconds for 80 unknowns and 320 constraints, 3 seconds for 150 and 600 |

The times are from one laptop and are given for comparison between the rows. Answers from both solvers pass the same check.

### A bound, a root or an integral with a stated error

**Situation.** A calculation needs the range of an expression, the point where it crosses zero or the area under it, and an approximate figure with no stated error is not acceptable.

**Use.** `evaluate("sqrt(2)")` and `evaluate` with ranges for its inputs return an interval that the core has shown to contain the true value. Roots and integrals are reached through the lower layer: the numerical servant proposes an interval and the core checks it with every rounding made outwards. `examples/roots_and_integrals.py` shows both.

### Teaching

The package is a compact example of answers that carry their own evidence. The core is one file of about 1,700 lines. It shows dual figures for a linear problem, multipliers for an impossible one, interval arithmetic with outward rounding and derivatives bounded over a region.

## Unsuitable uses

The library is the wrong tool in the following situations.

- **Very large problems.** Most of the time at 150 unknowns goes on the exact arithmetic that rebuilds the answer, and it grows quickly with the size of the problem.
- **Whole-number unknowns.** A problem whose unknowns must be whole numbers needs an integer solver. The core has no check for that kind of answer.
- **Objectives with no limit.** The core has no check for "this can be made as large as you like". A servant reports it, and the result is "not known".
- **Functions beyond arithmetic.** Exponentials, logarithms and trigonometric functions are not included.
- **General scientific computing.** Established libraries cover interval arithmetic, units and optimisation more fully. This one is for the case where a small checker that can be read matters more than range.
- **Statistics and prediction.** The library establishes what follows from stated figures. It does not estimate anything from data.
