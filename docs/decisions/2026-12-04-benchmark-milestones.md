# Benchmark rows run by the last closed milestone and the active ones

## Status

Accepted, 2026-12-04, M20 (#346, PR #363). A reading (guide rule 5); reversible. Asked for
by the orchestrating session.

## Context

`tests/benchmarks/conftest.py` held one `CURRENT_MILESTONE`, and a case ran when its
milestone was not later. It still read M13. M18, M19 and M20 run at the same time (owner
instruction of 2026-12-04, `2026-12-04-parallel-phase-2-milestones.md`): raising the one
value to M20 would also run any M18 or M19 case before its milestone's work is on `main`
in full, and each session would edit the same line.

## Decision

`conftest.py` holds `LAST_CLOSED = "M17"` and `ACTIVE = frozenset({"M18", "M19", "M20"})`. A
case runs when its milestone is at or before `LAST_CLOSED`, or is in `ACTIVE`. A milestone
moves from `ACTIVE` to `LAST_CLOSED` when it closes; the next joins `ACTIVE` when it starts.
`is_due(milestone, last_closed, active)` in `tests/benchmarks/test_benchmarks.py` applies it,
and its test covers an active milestone after a gap.

## Consequences

- An active milestone's benchmark gates from the PR that adds it.
- The closing PR of each milestone edits the two names.

## Dependencies added

None.
