# 7. Architectures

A check that does not depend on who supplied the answer can stand at many points in a system. This chapter describes six arrangements that it makes possible. Each is something a conventional system can also do. What the library supplies is the checking part, ready made and the same in every case.

![certified-maths stands between the sources that propose answers and the systems that act on them](../../docs/images/architecture.svg)

## Rules with limits

Business rules are full of limits: over this amount, within that period, at least so much. In most systems each limit is a line of floating-point code with checks around it for missing figures and mismatched units.

With `compare` at each limit, a rule receives one of three answers. It acts on the first two and holds the case on the third. The handling of missing and uncertain amounts is then written once for the whole system. The sentence that comes with each answer can be shown to the person who handles the case.

## Language models and agents

A language model is a fluent and unreliable calculator. The common remedies are to ask it to show its working or to have a second model review the first. Both leave the judgement with a model.

The library allows a firmer arrangement:

1. **The model sets up the question.** It turns a request into an expression or a set of rules. A person or a program confirms that these are the right ones.
2. **A solver or the model itself proposes an answer** with the figures that support it.
3. **The core checks the figures.** A wrong answer is refused, and the reason goes back to the model as the basis for another attempt.

The first step still needs judgement, because the core cannot tell whether the rules are the ones the user meant. The rest does not. An agent built in this way can make mistakes in arithmetic as often as it likes without one of them reaching the user.

## Any solver behind one check

Organisations are often tied to a solver because it has been validated, and validation is slow and costly. A check on each answer loosens the tie.

- A faster solver can be tried on live problems, since a wrong answer is refused and the old solver can be asked in its place.
- Several solvers can be asked at once, and the first answer that passes is used.
- A solver can be bought from a supplier whose code cannot be inspected.

certified-maths does this itself with HiGHS, whose answers it rebuilds in exact fractions and then checks. The same contract is open to any other source.

## Design and safety margins

An engineer who signs off a margin needs it to hold under every condition allowed for and not only under those that were tried. `worst_case` gives the margin over the whole range, or says that it could not be established. Where the conditions at which the margin is least can be established it gives those as well.

The result suits an automatic gate. A change to a design is let through if the margin is established to be large enough. It is stopped if the margin is too small, *and it is also stopped if the margin could not be established*. The third case goes to a person.

## Plans and rotas

A planner that reports "no solution" starts an argument. Somebody has to find out whether the rules really conflict, whether the data were wrong or whether the planner simply gave up.

With `impossible` the report carries its own evidence, and the rules that conflict are named. The discussion can begin at the point that matters: *which of these four rules can give way?*

## Audit

A decision about money or entitlement may be questioned years after it was made, when the system that made it has been replaced.

Where each amount in a decision is stored with its record, the arithmetic can be confirmed without that system. The auditor needs the record and a copy of the library. What remains to be examined is the part that deserves an auditor's attention: whether the rule was the right one and whether the figures were true.

## Combinations

The arrangements fit together. A claims system might have its limits decided by `compare`, its reserves set by `maximise` using whichever solver is fastest, its questions drafted by a language model and every amount stored with its record. The check in the middle is the same in each place, and it has to be reviewed once.

---

Previous: [Trust](06_trust.md) | [Contents](../index.md) | Next: [The library](08_the_library.md)
