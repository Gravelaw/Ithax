# What the calculators of statistics, quality and money answer

## Status

Accepted, 2026-12-25, M36 (#947, under #905). Each point is a reading: reversible, and the owner may
turn any into a question.

## Context

The M36 row names comparing groups, regression, control charts, decision trees, loans and
investments, and #905 asks that each answer say in plain words what it does not show. The journey
map's row 53 asks for "yes, no or not enough data". `docs/research/m36-statistics.md` names the examples.

## Decision

- **`compare_groups` lets each group have its own spread** (Welch, with Games–Howell for the pairs)
  unless the user chooses one spread for all. The second is the classic analysis of variance, with
  Tukey's method, and is right only when the spreads are alike.
- **"No" needs a difference that matters.** The user may give the smallest difference that matters.
  Without it, a test that finds nothing answers "not enough data", because it cannot tell a small
  difference from none.
- **A control chart signals only past its limits** unless the user asks for the four Western Electric
  rules, which give more false alarms (handbook 6.3.2). Fewer than 25 points, Shewhart's rule of
  thumb there, is said beside the answer and does not withhold it.
- **The moving range uses 1.128, as the handbook prints it**, not 2/√π, so that the limits are the
  published ones.
- **Under its own spread, a group whose values are all alike is refused**: Welch's weights divide by its
  variance. Under one spread for all, only groups that all fail to vary are.
- **A decision tree is a tree**: a node is entered by one branch at most. The answer gives the
  spread of outcomes of the best plan beside its expected value.
- **An investment whose flows change sign more than once has no rate of return shown**, since there
  may be several; the net present value stands, and `not_shown` says why the rate is missing. With
  one change of sign there is exactly one rate, and SciPy's bracketing root finder gives it (guide rule 7),
  between −99.99% and 1,000,000% a period; one beyond is E413.
- **An investment has paid back once what came in covers what went out and always will after**, in whole
  periods, as Handbook 135 counts them, which also warns of a later cost that undoes it.
- **Money is a plain number**, with no currency, and a payment is not rounded to the cent.

## Consequences

- An answer of `POST /v1/calculators/{kind}` gains `not_shown`, a list of sentences, empty for M24's calculators.
- Paired measurements, an X̄ chart and a logistic regression are not built.

## Dependencies added

None here; statsmodels is recorded with #948.

### Added while building

Readings made while building, in the same standing:

- **`compare_groups` also says "yes" when only a pair's own interval shows a difference**, so that the
  headline never denies a line of the table under it. At most eight groups are compared under
  own spreads: ten took more than 20 s on a slow machine.
- **A control chart can answer "not enough data"**: when no point can lie outside its limits and none
  signals, a "yes, in control" would tell nothing.
- **Two choices of a decision tree are a tie when rounding alone parts them** (10⁻¹⁵ of the numbers added
  up); the first typed is then the plan, and the tie is told. A probability of at most 10⁻¹⁵ counts as 0.
- **A discount rate nearer to 0 than 10⁻⁹% a period, and not 0, is refused.**
- **A file's row with an empty cell is left out of lists that go together, and a gap is refused where each
  row is a period**; what was left out is always said.
