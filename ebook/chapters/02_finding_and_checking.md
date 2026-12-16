# 2. Finding and checking

The library rests on a simple observation: for many questions it is far easier to confirm an answer than to find one. This chapter describes the observation and what follows from it for the design of a program.

## An everyday case

Somebody who has lost a key may spend an hour looking for it. Somebody who is handed a key needs a moment to try it in the lock. The search and the trial are different work. The search rewards cleverness, patience and luck. *Testing a key takes far less time than finding it.*

Arithmetic has many questions of this kind. Finding the two whole numbers whose product is 8,633 takes some work. Confirming that 89 times 97 is 8,633 takes one multiplication. Finding the cheapest way to staff a week under fifty rules takes a program of some sophistication. Confirming that a proposed rota is the cheapest takes a few sums, provided that the right supporting figures come with it.

## Certifying algorithms

Computer science has a name for a program that supplies such figures. A **certifying algorithm** returns, with each answer, a certificate that the answer is right, which a separate and simple checker can test. The idea has been developed since the 1990s, and a survey by McConnell, Mehlhorn, Näher and Schweitzer in 2011 sets out its theory and its use in a large library of algorithms. They argue that for complex tasks a program *ought* to work in this way, because its user otherwise has nothing to go on but faith in its author.

certified-maths applies that idea to the arithmetic that ordinary programs act on, and puts it behind a few functions that take their questions as text.

## Two parts

The library is divided to match.

- **Servants** do the finding. There is one that solves linear problems in exact fractions, one that uses the established solver HiGHS, one that encloses roots and integrals and others besides. They are called servants because their word is not taken. Each has to supply evidence.
- **The core** does the checking. It is one file. It uses only the standard library, it imports none of the servants, and an answer counts only once the core has accepted it.

![A servant proposes an answer with its evidence, the core checks the evidence, and the answer is accepted, refused or left undecided](../../docs/images/finding-and-checking.svg)

## The question stands

A check is worth having only if it is a check *of the answer to the question that was asked*. Evidence can be perfectly sound and beside the point. A servant asked for the area under a curve from 0 to 10 might offer faultless evidence of the area from 0 to 1. A planner asked for a plan within a budget of 10 might offer one that is sound for a budget of 100.

The library therefore holds every proposal to one rule: **evidence may complete a question, and it may not change it.** It may supply what the question leaves open, such as the point at which a best value occurs. It may not replace a figure that the question fixes, leave the range asked about, drop or weaken a rule, or answer a different question.

The question has to be fit for this in its turn. A question that fixes a quantity at 1 and also asks for the largest value it can take contradicts itself, and any answer to it would be right by one half of the question and wrong by the other. Such a question is refused before an answer is looked at.

The rule also governs how answers are combined. Two servants may each show that a certain quantity lies in an interval, and the quantity then lies in the part the two intervals share. Two servants may each show that *some* solution lies in an interval, and nothing then follows about the shared part, because they may have found different solutions.

## Consequences

Four things follow from keeping the two apart.

**The hard part no longer has to be trusted.** A solver may be large, fast, experimental or written by somebody who has left. If it returns a wrong answer, the evidence fails and the answer is refused. A fault in a servant can cost an answer. Provided that the checker and the contract work correctly, it cannot turn a wrong answer into an accepted one.

**The part that has to be right is small.** The core is about 1,700 lines. A reviewer can read it in an afternoon, and it can be tested far more thoroughly than a solver can.

**Sources can be changed freely.** A new solver can be put in place of an old one without a new round of validation of everything downstream, because what stands between the solver and the program has not changed.

**A failure has a reason.** A refusal says which step of the evidence failed and by how much. A program can show that to a person, or hand it back to the source and ask again.

## Questions without easy evidence

Not every question has evidence that is quick to check. The library has no check for "this objective can be made as large as you like", and none for problems whose unknowns must be whole numbers. Where a source gives such an answer the library reports it as *not established*, however likely it is to be right.

That is a limit, and it is also the point at which the library keeps its promise. An answer without evidence is worth something to a person who knows its source. It should not be presented to a program as though it had been checked.

The next chapter shows what the evidence looks like.

---

Previous: [The problem](01_the_problem.md) | [Contents](../index.md) | Next: [Evidence](03_evidence.md)
