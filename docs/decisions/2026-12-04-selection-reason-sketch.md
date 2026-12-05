# A sketch's search states no guarantee, with the reason "sketch preview"

## Status

Accepted, 2026-12-04, M18 (#253). Judge decision (owner-delegated) on #364, amendment 3.
Adds a reason to condition 6 of `2026-12-03-ranking-and-selection-rule.md`, which stands
otherwise.

## Context

Condition 6 of the decision on #300 lists the reasons a search states "No correct-selection
guarantee": no indifference zone, constraints, more than 500 candidates, stopped early. The
decision on #364 says KN never runs in a `sketch`, with a new reason.

## Decision

A sketch's search never runs KN, even with an indifference zone, no constraints and 2 to 500
settings. Its `selection` is `top_three`, `guarantee` false, `reason` `sketch_preview`, and
the statement "No correct-selection guarantee: this is a sketch preview; run at Standard
fidelity for one."

## Consequences

`ithax.runs.ranking` (`Reason`, its wording) and `ithax.runs.search` (`select`); spec 2
"Selection".

## Dependencies added

None.
