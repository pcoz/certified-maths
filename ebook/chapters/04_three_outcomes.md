# 4. Three outcomes

The first chapter described how a condition with two branches decides cases that nobody meant it to decide. This chapter describes a condition that can decline, and what the rest of a program gains from it.

## The branch that takes everything else

Consider again the rule that an invoice over 5,000 needs a second approver. In a program with two branches, the `else` receives four kinds of invoice:

1. those that are known to be 5,000 or less;
2. those whose amount is missing and has been read as zero;
3. those whose amount is an estimate that may turn out on either side;
4. those whose amount is in a different currency.

Only the first kind belongs there. **The `else` has no place to record the difference,** and once the branch has been taken the difference is gone. A report that counts the invoices paid without a second approver will count all four kinds alike.

Database languages met this difficulty long ago. SQL has a third truth value, *unknown*, for a comparison with a missing value. It is confined to missing values, however, and where a statement has to choose, unknown is treated as though it were false.

## Conditions that decline

`compare` in this library returns one of four things.

| Outcome | Example for "over 5,000 GBP" |
|---|---|
| **It is so** | 5,150 GBP |
| **It is not so** | 5,000 GBP |
| **Not known** | No amount given, or an amount between 4,980 and 5,020 GBP |
| **Refused** | 5,150 USD |

The title of the chapter counts three, because the fourth is not an outcome of the rule. A refusal says that the question was wrongly put, and the other three are answers to it. A business process may well hold an invoice in both of the last two cases. The reasons are different all the same: for "not known" somebody has to find a figure, and for "refused" somebody has to correct the question.

![A limit with three amounts beside it: one wholly below, one wholly above and one whose range crosses the limit](../../docs/images/three-outcomes.svg)

A range does not always lead to "not known". An amount between 5,100 and 5,200 is over 5,000 *whatever it turns out to be*, so the rule is decided even though the amount is not. The library declines only where the uncertainty matters.

## What would settle it

An answer of "not known" is useful because of what comes with it. The library says one of two things:

- **which amount is missing**: "Giving carriage a value would settle it";
- **what precision is missing**: "A narrower range in which every value, or no value, is over 5000 GBP would settle it".

The program can act on either. It can ask for the figure, order a better measurement or put the case in a queue with the reason attached. When the figure arrives the same question is put again.

This also makes the program *economical*. A rough estimate is enough for most cases, because most cases are nowhere near the limit. The exact figure has to be obtained only for those that the estimate leaves open.

## Exact decisions

A condition that can decline should not decline needlessly, and it should not decide wrongly at the edge. Both depend on the arithmetic being exact.

In floating point, `0.1 + 0.2` is slightly more than `0.3`, so a program that asks whether the sum is over `0.3` is told that it is. In this library every figure is held as a fraction. An amount of exactly 5,000 is not over 5,000, however many parts it was added up from.

Units are part of the same matter. An amount without its unit is incomplete in the way that an amount without its figure is. The library converts units of measurement exactly, carries a currency as a label and refuses to compare what cannot be compared.

## Rules built on such conditions

A program that uses conditions of this kind has three branches where it had two:

```python
from certified_maths import compare


def route(invoice):
    result = compare("goods + carriage", "over", "5000 GBP", values=invoice)
    if result.known != "exactly":
        return "hold: " + result.why
    return "second approver" if result.answer else "pay"


print(route({"goods": "4200 GBP", "carriage": "950 GBP"}))
print(route({"goods": "4200 GBP"}))
```

It prints:

```
second approver
hold: The value of carriage is not given, so whether goods + carriage is over 5000 GBP is not known. Giving carriage a value would settle it.
```

The third branch is the same for every rule in the program: *hold, and say what is needed*. It can therefore be written once. What was a set of checks scattered through the code, different for each condition and silent where one was forgotten, becomes a property of the condition itself.

A system with many rules soon has many things to ask for. The companion library [hole-form](https://github.com/pcoz/hole-form) gives each missing item a standard form that can be passed to whoever can supply it, with the test that an answer must pass and a record of what was supplied.

---

Previous: [Evidence](03_evidence.md) | [Contents](../index.md) | Next: [Whole ranges](05_whole_ranges.md)
