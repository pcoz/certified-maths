# 1. The problem

This chapter describes two difficulties that the library addresses. Both concern the point at which a program stops calculating and starts acting.

## Amounts that cannot be told apart

Many programs act on the result of a calculation:

- a claims system pays a claim if the amount is within a limit;
- a flight planner lets a drone take off if its battery will last the route with something to spare;
- a scheduling system tells a manager that the week cannot be staffed.

The calculation is often done by some other piece of code: a numerical solver, a library written elsewhere, a service reached over a network or, more and more often, a language model. Any of these can return a wrong amount.

**A wrong amount looks the same as a right one.** It has the same type, it arrives in the same field, and nothing about it says that it is wrong. The program acts on it, and the mistake comes to light later, when the claim has been paid or the drone has come down short of its landing place.

Testing the source of the amounts in advance helps, and it does not remove the difficulty. A solver that was right on a thousand test problems may be wrong on the one in hand. A language model can be right about a sum on Monday and wrong about the same sum on Tuesday. What the program needs to know is whether *this* amount is right, and a record of past successes does not say.

## Conditions that are decided by accident

The second difficulty lies in the condition itself. A rule such as "an invoice over 5,000 needs a second approver" is written in a program like this:

```
if amount > 5000:
    send_to_second_approver()
else:
    pay()
```

The condition has two outcomes, and the world offers more than two.

- **The amount may be missing.** The carriage has not been invoiced yet. Python refuses to compare a missing amount with a number, so a program has to do something about it first, and the usual remedy is to read it as zero.
- **The amount may be known only roughly.** It is an estimate, or a reading from an instrument with a stated accuracy, and the limit falls inside the margin.
- **The amount may be in another unit.** It is in dollars and the limit is in pounds.
- **The amount may have been rounded.** It is a floating-point sum that comes to 5000.000000000001 where the true total is 5,000.

In each case the program takes one of the two branches, because it has no other. The missing amount, once it is read as zero, goes to the `else` with the small ones. **Nobody chose to pay an invoice with a missing amount. The choice was made where incomplete information was turned into a number,** and nothing records it.

A careful programmer adds checks by hand: is the field present, is the currency right, is the reading within the margin. The checks are written again for each condition, and the ones that were forgotten are silent.

## The approach of this book

The two difficulties have one remedy in common, which is to have every amount and every condition arrive with a statement of *how well it is known* and *what shows it*.

- An amount comes with figures that let the program confirm it, and the program confirms it before it acts.
- A condition can answer "not known", and says what is missing or what would settle it.

The next chapter takes the first of these and asks why it is practical at all.

---

[Contents](../index.md) | Next: [Finding and checking](02_finding_and_checking.md)
