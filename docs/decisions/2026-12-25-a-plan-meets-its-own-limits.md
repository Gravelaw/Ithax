# A plan is reported only when it meets the model's own limits

## Status

Accepted, 2026-12-25, M23i (#787). Reading (reversible).

## Context

HiGHS and SCIP accept a yes/no variable that is within a tolerance of a whole number, and a
constraint within a tolerance of its right-hand side. Ithax rounds the variable and read
nothing again. With a limit such as `ship <= 100000000 * open` the plan reported could ship 29
units from a closed site, `optimal`, with a gap of 0. The job shop FT06, whose optimum is 55,
came out as 47 at a limit of 10,000,000, on HiGHS and on SCIP. A constraint in tiny numbers
(`1e-10 x >= 1e-8`) was not seen at all.

## Decision

- Every bound and constraint is read again at the values reported. The tolerance is relative
  to the constraint's continuous terms and never grows with a coefficient of a yes/no variable
  or with the right-hand side, since the large number stands in both.
- A plan that breaks one is solved for again by the same solver with tolerances of 1e-9, then,
  on HiGHS, with its whole variables fixed. Nothing in Ithax repairs a plan itself (guide
  rule 7).
- When no plan holds, the run fails with a new code, E524. A plan known to be wrong is not
  shown, not even with a warning.
- A constraint whose coefficients are all below 1e-3 is given to both solvers multiplied by a
  power of two. HiGHS takes a coefficient of 1e-9 or less as 0, and a limit written in very
  small units gave wrong optima and false "infeasible" answers, which no check of a plan sees.
- Any other model whose first plan holds is solved as before, so its result does not change.
- A strict solve that finds no plan after a broken one proves nothing, since rounded data can
  meet a limit within 1e-6 and not within 1e-9. The run then ends with E524, not `infeasible`.

## Consequences

- Site plans give the true optimum up to a limit of 1e10, and FT06 gives 55 up to 1e9, on
  HiGHS. At 1e12 the site plan ends with E524.
- The check proves that a plan meets the limits, not that the solver missed no better one. At
  a limit of 1e9, SCIP called a sound FT06 plan of 58 optimal. The warning W520 names such numbers
  at load (`2026-12-25-a-warning-for-numbers-far-apart.md`).
- #631 stays open: 54.999999 is within the tolerance.

## Dependencies added

None.
