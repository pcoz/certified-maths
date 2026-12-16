# 6. Trust

A library that promises checked answers should say what its check is worth. This chapter sets out what a check establishes, what it does not, and which parts of the library a user still has to trust.

## What a check establishes

The table separates several things that are easily run together.

| Property of an answer | Established by the core? |
|---|---|
| It is right for the expression, the rules and the figures given | Yes |
| It covers every value in the ranges given | Yes |
| Its units agree | Yes, for units of measurement. Labels such as currencies are handled outside the core |
| The expression says what its author meant | No |
| The figures put into it are true | No |
| The rule itself is the right rule | No |

The last three matter as much as the first three. A claims system that multiplies the wrong two figures will have its multiplication confirmed. **The check removes one kind of error, the kind that arises between the question and the answer,** and leaves the others where they were. It does make them easier to look for, because a person who reviews a decision can give their attention to the question and the figures.

## What has to be trusted

The design concentrates trust in a smaller set of components. They are these.

1. **The core, for the mathematics.** It is one file of about 1,700 lines. It is tested against separate references on several thousand generated questions, and wrong evidence of many kinds is planted to see that each is refused. *It has not been formally verified.*
2. **The contract, for holding the evidence to the question.** It passes a proposal to the core only as an answer to what was asked. Its tests offer it several thousand damaged proposals. They also offer it sound answers to neighbouring questions, which differ in one figure, one range or one rule, and a separate judge that shares no code with the library has to find every accepted answer true of the question that was asked.
3. **The reading of the question.** The functions that take text turn it into the form that the core works on, and they write the sentences that come back. They stand outside the core, so the core would not notice if they misread a question. They are tested against tables written by hand, and against the core itself on generated questions. A text that could be read in two ways is refused.
4. **Python and the machine.** The exact checks rely on Python's whole-number arithmetic. The interval checks rely on the standard behaviour of floating-point hardware, which the specification sets out.
5. **The copy of the library in use.** A release comes with a list of its files and a fingerprint of each, so that a program can confirm that the checker it loads is the one that was released.

The program that uses the library is trusted as well: for asking the right question, for giving true figures and for acting sensibly on the result.

The servants are absent from this list, and that is the purpose of the design. It concerns their *answers*. The library does not contain their code. A servant is an ordinary function and runs with the rights of the program that calls it, so code from an outside source should be run apart from that program and only its proposals brought in.

## Safeguards against misreading

Most arithmetic mistakes in programs are made in the putting of the question, where no check of the answer can find them. The library therefore refuses a good deal that other tools let pass.

- **A floating-point number is refused.** The library cannot tell whether its binary value is the figure the caller intended.
- **An amount without a unit is not compared with one that has a unit.**
- **A text that reads two ways is refused.** `x/3/4` might mean x divided by twelve or x divided by three quarters, so the library asks for brackets.
- **An unknown is not assumed to be zero or more.** A rule that needs it has to say so.
- **A strict limit is refused where it has no meaning.** There is no greatest number less than 4.

Each of these costs a moment when the question is written. Each stands in place of an answer that would have been exact and wrong.

## Records

A check that was made once can be made again. The result of every check holds the question in full, the answer with its evidence, the name of the source and the fingerprint of the core that accepted it. Anyone who holds the record and the library can repeat the check without the solver, the model or the person that first produced the answer.

For a decision that may be questioned later this changes what has to be kept. It is no longer necessary to show that the system was working properly on the day. *The arithmetic of the decision can be confirmed from the record itself.*

Two things remain for the keeper of the record. Making a check again does not show that the record is the one written on the day, so a record that may be disputed should be signed or kept where it cannot be altered. And it does not show that the figures were true.

---

Previous: [Whole ranges](05_whole_ranges.md) | [Contents](../index.md) | Next: [Architectures](07_architectures.md)
