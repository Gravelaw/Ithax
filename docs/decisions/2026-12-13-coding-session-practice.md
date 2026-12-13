# Coding-session practice drawn from M21 to M23

## Status

Accepted, 2026-12-13. Owner decision for the limit of two open PRs per session: the
orchestrating session's summary of the new `AGENTS.md` listed "several overlapping PRs open at
once (at most two per session)" under what to stop, and the owner answered "Ok go ahead". The
rule on asking before an overlapping PR is the orchestrating session's reading of
`2026-12-06-parallel-m21-m22-m23.md` (see Consequences).

## Context

M21, M22 and M23 run in parallel from 2026-12-06 (`2026-12-06-parallel-m21-m22-m23.md`). A
merge to `main` makes every open PR that shares files with it merge `main` and be reviewed
again. M21's #488, #489 and #490 are open together and share files (all three change
`docs/specs/3-desktop-app.md`; #489 and #490 also share `src/ithax/service/data.py` and its
tests; #488 and #490 share `ui/src/data/DataScreen.tsx`), so merging any one of them sends the
other two through another merge and review.

## Decision

`AGENTS.md` "Coding sessions" holds the practice. Two rules in it are new:

1. A coding session keeps at most two PRs open at a time.
2. A session asks the orchestrator before opening a PR that shares files with another open PR.

The rest restates existing rules: merging `main` and never rebasing or force-pushing
(`2026-12-06-parallel-m21-m22-m23.md`, the `pre-push` skill), fixing a class rather than a
site (guide "Review findings"), and numbers copied from command output (guide "Numbers in the
record").

## Consequences

- Fewer overlapping PRs means fewer review rounds after each merge.
- A milestone with independent parts opens them one or two at a time, so its PRs queue in the
  session rather than on GitHub.

Readings of this decision (guide rule 5):

- Rule 2 extends the parallel record's rule that a change to shared code is raised with the
  orchestrating session before it starts, from the listed shared code to any file another open
  PR changes. It is reversible: the orchestrating session can drop it without a new decision.

## Dependencies added

None.
