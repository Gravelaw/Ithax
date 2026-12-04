# Phase 2 validation codes come in blocks per milestone, from E500 and W500

## Status

Accepted, 2026-12-04, M20 (#259). The orchestrating session's allocation for the parallel
milestones M18 to M20 (owner instruction of 2026-12-04,
`2026-12-04-parallel-phase-2-milestones.md`), recorded here as a reading (guide rule 5);
reversible.

## Context

Spec 1 "Validation issues" numbers meaning codes E100 to E199 and warnings W200 to W299, with
E300 to E399 for each adapter's own codes. On 2026-12-04 only E197, E198 and E199 were free
in E1xx, and M18, M19 and M20, built at the same time in three sessions, each add codes:
two sessions taking the next free number would collide at merge.

## Decision

- E197 is M20's (#259); E198 and E199 are M19's.
- Codes E500 to E599 and W500 to W599 take the Phase 2 additions, in blocks: E500 to E519 and
  W500 to W519 for M19, E520 to E539 and W520 to W539 for M20, E540 to E549 for M18. The rest
  are free for later milestones. A block's unused codes stay with its milestone until it
  closes.
- An engine's refusals stay in E300 to E399, documented by its adapter (the SCIP adapter's
  refusals among them).
- The first M20 PR that adds a code writes the reservation into spec 1.

## Consequences

- Spec 1 "Validation issues": the E197 row and the reservation paragraph.
- Each later code names its block in its spec row's change line.

## Dependencies added

None.
