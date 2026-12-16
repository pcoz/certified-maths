# Changelog

## 2.0

The first release on the Python Package Index.

- Functions that take their questions as text: `evaluate`, `compare`, `maximise`, `minimise`, `impossible`, `worst_case`, `check_optimum` and `check_impossible`. Each returns a `Result` that says how well its answer is known and why.
- Comparisons with three outcomes. Where an amount is missing or its range crosses the limit the answer is "not known", with what would settle it.
- Amounts with units. Units of measurement are converted in exact fractions, and any other unit, such as a currency, is carried as a label.
- A core in one file that checks every answer: values, best values of linear problems, constraints that cannot be met, least and greatest values over a region, bounds, roots, integrals and the absence of any solution in a region.
- Servants that find the answers. One uses HiGHS, an optional extra, and rebuilds its answers in exact fractions.
- A contract by which any other source of answers can be connected, with a record of each check. It holds every proposal to the question that was asked: evidence may complete a question, and it may not change it.
- A manifest of the release, carried in the package, that names every file of the library with its sha256.
