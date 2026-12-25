# A system dynamics run is repeated at half its step

## Status

Accepted, 2026-12-25, M23f (#805, #808). Reading (reversible). The tolerance of 1% and the second
run are the council's (`docs/research/council-2026-12-25/systems.md`, SYS-1, SYS-4, SYS-16).

## Context

Euler at the step of a new project, 0.25 d, gave 114 where the answer is 1, and 1.1e9 where it is
0, with no warning. The label named the step, which does not say that the answer is wrong. A peak
or a pulse between two records was missed as well, because the statistics read the records only.

## Decision

- Every scenario runs again at half the step. W212 gives both values when a key number moves by
  more than 1%. The results shown stay those of the model's own step.
- The 1% is of the measure's size, its largest absolute value, and not of the number itself: a
  stock that empties ends at 1e-9 or at 1e-10, which is no wrong answer.
- `time_of_max` is not compared. It moves by up to a step whatever the model does.
- What is rounding is judged by what a measure adds up itself, never by the largest value in the
  model: one large constant anywhere hid every wrong answer (review of #805).
- One warning for a run, like W210, with the three measures that moved furthest.
- E409 names the step when a stock's last changes alternated in sign and grew. Any other value
  that is not finite keeps the message about the expression.
- `max`, `min`, `time_of_max` and `mean` are taken over every step, in `agent` too. The record
  interval changes the curve only.

## Consequences

- A run does three times the steps, and PySD gives every step where it gave the records only. The
  Drug infusion template took 1.1 s and takes 1.3 s, since most of a run is PySD's start. A model
  of 152 measures with one record in 20,000 steps took 4.3 s and takes 20 s.
- A model whose dose is set by the step itself (`if_then_else(time == 5, 400, 0)`) warns, rightly:
  halving the step halves the dose.
- A `max` or `mean` of an earlier version can differ from the same model's now, where the record
  interval was longer than the step.
- An adaptive method (SYS-1 b) would do better than a shorter step. It is not decided here.

## Dependencies added

None.
