# Any plan of a trade-off can be read in full

## Status

Accepted, 2026-12-26 (M21a, #1026, a finding of the adversarial council: AOPT-3). A reading (guide
rule 5) of how it is shown and kept.

## Context

Results listed the plans of a trade-off by their goals only. The decisions of each were in
`summary.json` and on no screen, so no point could be carried out, and "The best plan" above the
list was the best for the main goal alone. The limits of each point were not kept at all.

## Decision

1. The trade-off comes first, and the plan view under it shows the best plan for the main goal,
   named so, until a plan is chosen by its row or its point; then it shows that plan. A button goes
   back.
2. `trade_off` in `summary.json` gains `constraints`: for each point, in the order of `front`, each
   of the model's limits with `tight` and `slack`. It is a list beside `front`, as `proven` is, since
   a key within a point could be the id of a goal. It has no `dual`: the solve that gave a point
   held the other goals too, so its duals are not the goal's change by a limit alone.
3. A run from before this says that it did not keep the limits.

## Consequences

`summary.json` grows by the number of plans times the number of limits. The interface reads it at
once; nothing is solved again.

## Dependencies added

None.
