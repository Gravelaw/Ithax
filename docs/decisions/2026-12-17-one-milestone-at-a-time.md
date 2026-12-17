# One milestone at a time

## Status

Accepted, 2026-12-17. Owner instruction, relayed by the orchestrating session; not a reading.
The owner's words: "going ahead let's target only one milestone at a time".

## Context

Guide rule 2 said milestones are built two or three per session, in order (owner decision F8,
2026-11-13). Two owner instructions made exceptions: M18, M19 and M20 in parallel
(`docs/decisions/2026-12-04-parallel-phase-2-milestones.md`), then M21, M22 and M23 in three
sessions at the same time (`docs/decisions/2026-12-06-parallel-m21-m22-m23.md`, recorded by
PR #447).

The plan review of 2026-12-17 (`docs/research/reassessment-2026-12-17/plan-and-specs.md`)
found what the parallel milestones cost: their PRs share the same spec files, so each merge
sent the others back through a merge of `main` and a review; spec 1 went through 17 versions
and spec 3 through 26 in the period; and M21 grew to about 30 unrelated items with no gate
of its own.

## Decision

- From 2026-12-17, one milestone is built at a time, in the order of the guide's table. The
  next milestone starts only when the current one's stabilisation ticket is closed.
- This supersedes the parallel instruction of 2026-12-06 (PR #447) for everything not yet
  merged or open on that day. M22 is closed. M23 is closing (#549). M21 finishes only what
  the split names, then closes.
- The M21 split is part of the same instruction
  (`docs/decisions/2026-12-17-replan-m21-split.md`): M21 finishes #117 (PRs #539 and #543),
  #111, #511, #512 and #515; M21a takes the Run monitor, the charts, the PDF report and the
  remote target in the app; M21b takes the editing of indexed models and #506 to #508.
- A later exception needs a new owner instruction and a new record.

## Consequences

- Guide rule 2 reads "One milestone at a time, in order", and `CLAUDE.md` rule 2 follows it.
- The sharing rules of the two parallel records (versions sequenced at merge, a STATUS row
  only in a closing PR) apply to the PRs those milestones still have open, and to nothing
  after them; guide rule 6 states the transition for spec versions.
- The order of the milestones is in `docs/decisions/2026-12-17-replan-milestone-order.md`.

## Dependencies added

None.
