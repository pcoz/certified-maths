# 3. Evidence

The word evidence has a precise meaning in this library. It is a set of figures from which a checker can confirm an answer by simple arithmetic, without searching. The usual word for it is a *certificate*. This chapter works through three kinds of evidence by hand. No mathematics beyond multiplication and addition is needed.

## An infeasible plan

Three people are to cover 30 hours, and each can work at most 8. The rules are these:

1. Ann, Bob and Cat together work at least 30 hours.
2. Ann works at most 8.
3. Bob works at most 8.
4. Cat works at most 8.

Everybody can see that this is impossible, because three times eight is 24. The interest lies in *how* one sees it. Rules 2, 3 and 4 are added together to give a new one: Ann, Bob and Cat together work at most 24. Set beside rule 1 this says that a total is at least 30 and at most 24, which is absurd.

The evidence is the recipe for that sum: *take each rule once*. The library writes it as the figures 1, 1, 1, 1. With every rule written as an upper limit, the first reads "minus the total is at most minus 30", and adding the four gives

`0 <= -6`

which is false. No rota can satisfy rules that add up to a falsehood.

For fifty rules and twenty people nobody can see at a glance that a rota is impossible, and a solver may need thousands of steps to establish it. **The evidence has the same form whatever the size of the problem: one figure for each rule.** Checking it takes one multiplication and one addition for each figure in the rules. The figures are called *Farkas multipliers* after the mathematician Gyula Farkas, whose theorem of 1902 shows that they exist for every impossible set of linear rules.

They have a further use. A rule whose figure is zero plays no part in the conflict, so the others show where something has to give way.

## An optimum

A workshop makes two products. An hour on the first earns 40 and an hour on the second earns 30. There are 40 hours, and materials cost 20 an hour for the first and 10 for the second against a budget of 600:

1. `a + b <= 40`
2. `20*a + 10*b <= 600`

Somebody proposes 20 hours on each, which earns `40*20 + 30*20 = 1400`. It is easy to check that this is allowed. *Is it the best?* Trying other splits can only show that those splits are no better.

Two figures settle it: 20 for the first rule and 1 for the second. Multiply each rule by its figure:

- 20 times the first rule: `20*a + 20*b <= 800`
- 1 times the second rule: `20*a + 10*b <= 600`

Add the two: `40*a + 30*b <= 1400`.

The left side is exactly what the workshop earns. The sum therefore says that **no split allowed by the rules can earn more than 1,400**. The proposed split earns 1,400, so it is the best.

These are the *dual figures*, and with the point they form a certificate of optimality. They also have a meaning of their own. The figure 20 on the first rule says what one more hour would be worth, as long as the change is small, and the figure 1 on the second says what one more unit of budget would be worth.

## A worst case

A buyer has 500 to spend on 400 items whose price will be somewhere between 1.10 and 1.30. What is the least that can be left over?

The amount left is `500 - 400*price`. It falls as the price rises, at a rate of 400 for each unit of price, *whatever the price is*. So the least amount is left at the highest price, 1.30, and it is `500 - 520`, which is a shortfall of 20.

The evidence here is the statement that the amount only ever falls as the price rises. The core establishes it by working out the rate of change over the whole range and finding that it is never positive. In this example the rate is the same everywhere. In a harder one it varies, and the core encloses it in an interval that contains every value it takes in the range. If that interval lies wholly on one side of zero the argument holds, and the worst case is at one end.

## The pattern

The three examples share a common verification pattern.

| | The answer | The evidence | The check |
|---|---|---|---|
| **Infeasible** | No rota satisfies the rules | One figure for each rule | The rules added in those proportions give a falsehood |
| **Optimum** | 1,400, at 20 and 20 | One figure for each rule | The rules added in those proportions give a limit that the point reaches |
| **Worst case** | A shortfall of 20, at 1.30 | The end at which it occurs | The rate of change keeps one sign over the whole range |

In each the check covers *every* possibility without visiting any of them. That is what separates evidence from a test. A test shows that the cases tried are in order. Evidence shows that there is no other case to find.

The core works in exact fractions throughout these checks, so no rounding can hide a fault. Where an answer is not a fraction, such as a square root, the core works with intervals and rounds every step outwards, so that the true value always remains inside.

---

Previous: [Finding and checking](02_finding_and_checking.md) | [Contents](../index.md) | Next: [Three outcomes](04_three_outcomes.md)
