# Coding-session practice drawn from M21 to M23

## Status

Accepted, 2026-12-13. Owner decision for the practice in `AGENTS.md` "Coding sessions": the
orchestrating session's summary of it listed items 1 and 3 to 8 below (item 8 as "the
five-step procedure" for merging `main`), and the owner answered "Ok go ahead". Item 2, asking
before an overlapping PR, was not in that summary; it is the
orchestrating session's reading of `2026-12-06-parallel-m21-m22-m23.md` (see Consequences).

## Context

M21, M22 and M23 run in parallel from 2026-12-06 (`2026-12-06-parallel-m21-m22-m23.md`). A
merge to `main` makes every open PR that shares files with it merge `main` and be reviewed
again. M21's #488, #489 and #490 are open together and share files (all three change
`docs/specs/3-desktop-app.md`; #489 and #490 also share `src/ithax/service/data.py` and its
tests; #488 and #490 share `ui/src/data/DataScreen.tsx`), so merging any one of them sends the
other two through another merge and review.

## Decision

`AGENTS.md` "Coding sessions" holds the practice. New in it, beyond earlier rules:

1. A coding session keeps at most two PRs open at a time.
2. A session asks the orchestrator before opening a PR that shares files with another open PR.
3. A flaky test is repeated 20 times under `-n auto` and its worst case reported against its
   bound.
4. A PR body names the other open PRs it overlaps.
5. A paused session pushes nothing and spends no review.
6. No amend of a pushed commit; a correction is a new commit.
7. Only the orchestrator posts a manual review request, and none while Codex reports its usage
   limit.
8. A merge of `main` resolves each conflict so both sides' changes survive (decision records
   excepted, as the `pre-push` skill says), and reports in the one-line format of "Reporting
   to the orchestrator".

The rest restates earlier rules: merging `main` and never rebasing or force-pushing
(`2026-12-06-parallel-m21-m22-m23.md`, the `pre-push` skill), fixing a class rather than a
site (guide "Review findings"), and numbers copied from command output (guide "Numbers in the
record").

## Consequences

- Fewer overlapping PRs means fewer review rounds after each merge.
- A milestone with independent parts opens them one or two at a time, so its PRs queue in the
  session rather than on GitHub.

Readings of this decision (guide rule 5):

- Item 2 extends the parallel record's rule that a change to shared code is raised with the
  orchestrating session before it starts, from the listed shared code to any file another open
  PR changes. It is reversible: the orchestrating session can drop it with a new record that
  names this file in its Status, and the same change removes it from `AGENTS.md`.

## Dependencies added

None.
