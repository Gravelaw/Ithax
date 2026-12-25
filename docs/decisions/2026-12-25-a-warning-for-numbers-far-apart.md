# A constraint whose numbers are too far apart gives a warning at load

## Status

Accepted, 2026-12-25, M23i (#787). Reading (reversible).

## Context

A plan that breaks its own limits is no longer reported
(`2026-12-25-a-plan-meets-its-own-limits.md`). A limit such as `ship <= 1000000000 * open` can
still make a solver miss a better plan, or find none, which no check of the plan sees.

## Decision

- W520 warns about each constraint whose largest coefficient is 10⁷ times its smallest or more,
  or is 10¹⁵ or more, which HiGHS refuses. At 10⁷ wrong plans were seen, and none at 10⁶.
- It is a warning, so the run goes on: many such models still give the right plan.
- One warning for each constraint the file declares, naming the first member it holds for. The
  numbers of the objective, of right-hand sides and inside an `expression` are not judged.
- A constraint in very small numbers alone gives none, since it is scaled for the solver.

## Consequences

- No template, example or benchmark in the repository gives the warning.

## Dependencies added

None.
