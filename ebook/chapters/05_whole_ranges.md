# 5. Whole ranges

The last chapter dealt with an amount that is uncertain because nobody has measured it closely. This chapter deals with amounts that are uncertain because they have not happened yet: the wind on the day, the price next month or the load in the van. A design has to hold for all of them.

## Samples

The usual way to examine such a design is to try it. A program runs the calculation at the lowest wind, at the highest and at a number of speeds between, and reports the smallest margin it saw.

This shows that the design holds at the speeds that were tried. **It does not show that the design holds between them.** Where a quantity rises and then falls, its extreme lies somewhere in the middle, and a sample can step over it. Trying more values makes this less likely. No number of them rules it out.

With several uncertain inputs the number of trials also grows out of reach. Ten values of each of six inputs make a million combinations.

## Results for every value

The library takes a different course. It asks how the quantity *changes* as each input moves.

- If the margin only ever falls as the wind rises, the worst wind is the strongest one, and one calculation at that wind settles the matter.
- If the margin follows a curve that bends downwards all the way, its least value lies at one end of the range or the other, and two calculations settle it.

*The value and the place are separate results.* Where two ends give values known only within intervals that overlap, the library can enclose the least value without being able to say at which end it lies, and it then says so.

The core establishes which of these holds over the whole range at once. It works out the rate of change using intervals: in place of one wind speed it puts the entire range into the formula and obtains an interval that contains the rate of change at every speed in it. If that interval lies on one side of zero, the quantity only rises or only falls. The same is done for each input.

The result is a statement about **every** combination of inputs in the ranges, of which there are infinitely many. It comes from a handful of calculations.

## An example

An electric van uses 0.12 kWh for each kilometre, and a little more for each kilogram it carries. Its battery holds 60 kWh. Rounds run from 180 to 240 kilometres, and loads go up to 900 kilograms.

```python
from certified_maths import worst_case

result = worst_case("battery - distance * (base + extra * load)",
                    {"distance": ("180", "240", "km"), "load": ("0", "900", "kg")},
                    fixed={"battery": "60 kWh", "base": "0.12 kWh/km", "extra": "0.00002 kWh/km/kg"})
print(result.why)
```

It prints:

```
The least value of battery - distance * (base + extra * load) over the ranges given is 26.88 kWh, at distance = 240 km and load = 900 kg.
```

Nobody is surprised that the worst case is the longest round with the heaviest load. The gain is that it has been *established* and not assumed. In a formula with more terms, some of which pull one way and some the other, a guess of that kind is often wrong.

## Where the method stops

The method settles a question when each input pushes the quantity one way throughout its range, or bends it one way. Where neither holds, the library answers "not known" and names the input that caused the difficulty. There are then two courses.

- **Narrow the range.** Over a shorter range the quantity may well move in one direction.
- **Divide the range.** The lower layer of the library has a servant that splits a range into pieces and encloses the quantity on each. The core then checks that the pieces cover the whole range and that each enclosure is right.

A question can therefore have a perfectly good answer that `worst_case` does not find. It says so, and does not offer the best value it happened to see.

## Plans under conditions

The same method checks a plan against several rules. A plan is a set of choices, such as a route and a load. The conditions are what nobody chooses, such as the wind. For each rule the core finds the conditions that produce the smallest safety margin. If every rule still holds there, the plan is sound *under every condition in the range*. If one fails, the refusal gives the conditions at which it fails and by how much, which is what somebody needs in order to mend the plan.

---

Previous: [Three outcomes](04_three_outcomes.md) | [Contents](../index.md) | Next: [Trust](06_trust.md)
