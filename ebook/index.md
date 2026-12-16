# Checked Answers

### A short book on certified-maths: the idea, what it makes possible and how to build with it

A program that acts on a calculated amount usually has no means of telling a right amount from a wrong one. This book is about **answers that arrive with the figures that show they are right**, so that a program can check an answer before it acts and say plainly when it does not have one.

Two ideas run through it.

The first is that *finding an answer and checking it are different work*. Finding can be hard, and it can be left to any program, however large, new or unreliable. Checking is usually easy, and it can be done by a program small enough to be read. Once the two are kept apart, the question "can this solver be trusted?" no longer has to be answered.

The second is that *a condition has three outcomes*. An amount is over a limit, or it is not, or it cannot be told from what is known. Programs are written as though there were two. The third is then settled by accident, where a missing or uncertain amount is turned into a number, and the book describes what changes when it is given a place of its own.

The book has eight short chapters. The first six are about the idea and can be read without any knowledge of the library. The last two are about what is built with it.

## Contents

| | Chapter | Subject |
|---|---|---|
| 1 | [The problem](chapters/01_the_problem.md) | Wrong amounts that look like right ones, and conditions that are decided by accident |
| 2 | [Finding and checking](chapters/02_finding_and_checking.md) | Why the two are separate work, and what follows from keeping them apart |
| 3 | [Evidence](chapters/03_evidence.md) | What shows that an answer is right, worked through by hand for three kinds of answer |
| 4 | [Three outcomes](chapters/04_three_outcomes.md) | Conditions that can answer "not known", and what a program does with the answer |
| 5 | [Whole ranges](chapters/05_whole_ranges.md) | Results that hold for every input in a range, and why samples do not give them |
| 6 | [Trust](chapters/06_trust.md) | What a check establishes, what it does not, and what is left to be trusted |
| 7 | [Architectures](chapters/07_architectures.md) | Rules, language models, solvers, plans and audit |
| 8 | [The library](chapters/08_the_library.md) | What the library does, its limitations and where to read further |

## Reference

The book explains. The reference documents specify.

| Document | Contents |
|---|---|
| **[Quickstart](../docs/quickstart.md)** | Five minutes with the library |
| **[Guide](../docs/guide.md)** | Each part of the library with an example that runs |
| **[Specification](../docs/specification.md)** | The forms, the checks and the evidence each one needs |
| **[Use cases](../docs/use-cases.md)** | The situations in which the library is used |
