# A search's indifference zone arrives in format 0.6, not 0.4

## Status

Accepted, 2026-12-04, M18 (#108). Sequencing at merge (orchestrator, 2026-12-04, under
`2026-12-04-parallel-phase-2-milestones.md`). Amends condition 1 of
`2026-12-03-ranking-and-selection-rule.md` on the format minor only; the rest stands.

## Context

The judge's decision on #300 named format 0.4 for `search.indifference_zone`. M18, M19 and
M20 run in parallel, and format minors are taken in the order the PRs merge. M20's #258 (set
aliases, a term's index and bounds per member) and #348 (nonlinear expressions) merged first
and took 0.4 and 0.5.

## Decision

`search.indifference_zone` arrives in format 0.6. The key in a file whose `format_version` is
0.0 to 0.5 is E100 with a hint to set it to "0.6"; the reader is 0.6 and a new project is
written at 0.6. Nothing else in the judge's condition 1 changes.

## Consequences

Spec 1 "Experiments" and "Versioning" say 0.6; `FORMAT_VERSION` is "0.6"; the compat corpus
file is `tests/compat/models/0.6/search-indifference-zone.json`.

## Dependencies added

None.
