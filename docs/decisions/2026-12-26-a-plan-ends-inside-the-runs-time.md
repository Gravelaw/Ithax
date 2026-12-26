# A plan's solves end inside the run's time limit

## Status

Accepted, 2026-12-26, M21a (#814). Reading (reversible).

## Context

A solver had no time limit unless the model gave one, while the run is killed after 600 s. A hard
plan was therefore lost with E192, though the solver had found one (OPT-3). A trade-off dropped
every point whose solve stopped at a gap or a limit, without a word (OPT-10). The issue asks for
"a stated share of the run limit".

## Decision

- The run target writes what is left of the run's limit, less 1 s, to `engine/time-limit.json`.
  An adapter reads it, so it works the same on a remote host and needs no change of the adapter
  interface.
- A search for a better plan stops after 80% of that. Checks, probes and a trade-off's points stop
  at 90%. A linear program has no plan before it ends, so it may use the 90% at once.
- The points of a trade-off share the time left equally, so one hard point cannot take it all,
  and none starts once the time has passed: building a thousand solves outlasts the run by itself.
- A goal's best value that was not proven counts as a missing solve, since the front may end
  before it.
- A point that stopped early is kept and marked as not proven. Its gap is not reported, because
  it is the gap of a weighted sum of the goals, not of a number the user knows.
- A time limit reached with no plan is E192 and says which limit to raise. It was E190, "the
  engine stopped with an error".
- The results keep naming the model's own settings.

## Consequences

- On a remote host the time is counted from the start there, so sending the model's file comes out
  of the last 10%.
- A model that needed more than 80% of the run's limit to be proven the best is now `feasible`
  with its gap, unless the limit in Settings is raised.
- `trade_off` in `summary.json` gains `proven` and `stopped`.
- Specs 1, 2 and 3 change in the same pull request.

## Dependencies added

None.
