# An archive for replaced documents, and one milestone table

## Status

Accepted, 2026-12-17. Owner decision, relayed by the orchestrating session: with the replan
("go with the recommendations made by the agents") the owner asked for the archive to be
redone to match. Which files move is a reading (reversible): a move is undone by `git mv`.

## Context

The plan review of 2026-12-17 (`docs/research/reassessment-2026-12-17/plan-and-specs.md`,
"Process improvements") lists, among what slows delivery without adding safety, "the guide
and `phase-2-milestones.md` kept equal by a test, so that a plan change is three edits".
That file was the proposal of 2026-11-15 for the Phase 2 table. Since the owner approved it,
the guide's table has been the plan, and the replan of 2026-12-17
(`docs/decisions/2026-12-17-replan-milestone-order.md`) changed both copies once more.

The repository had no place for a document that a later plan replaced.

## Decision

- `docs/archive/` holds replaced documents, as they were on the day they moved. Its README
  says how a document is archived, lists each file with what it was and what replaced it,
  and lists what was looked at and left in place, with the reason.
- `docs/research/phase-2-milestones.md` moves to `docs/archive/phase-2-milestones.md`. A
  short note stays at the old path, because the frozen `docs/DECISIONS.md`, decision records
  and session summaries name it and cannot change.
- The guide's "Milestones" table is the only plan. `tests/test_phase_2_milestones.py` reads
  the Phase 2 rows from the guide and checks them against the archived "What Phase 2 holds"
  and the Phase 1 review's later-phase rows; it no longer keeps two tables equal. Its list
  of Phase 2 milestones in build order still pins the guide's rows.
- Nothing else moves now. The candidates and why each stays are in the README: the v0.1.0
  release notes are the owner's (#102, #103); the other research notes are cited by a spec,
  a decision or the frozen log as evidence.

## Consequences

- A change of plan is one edit to the guide, with its decision record.
- The guide's "Repository layout", `AGENTS.md` ("Specs and records") and `CLAUDE.md` name
  the archive.
- The archived table is as it stood on 2026-12-17 and will drift from the guide; its note
  says so.

## Dependencies added

None.
