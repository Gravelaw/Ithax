# Coding-session practice drawn from M21 to M23

## Status

Accepted, 2026-12-13. Owner decision: the orchestrating session's summary of `AGENTS.md`
"Coding sessions" listed each new item below (item 9 as "the five-step procedure" for merging
`main`), and the owner answered "Ok go ahead".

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
2. A flaky test is repeated 20 times under `-n auto` and its worst case reported against its
   bound.
3. A bound is never widened to get green: find what took the time, and build the bound from
   named constants.
4. A PR body names the shared code it touches and the other open PRs it overlaps.
5. A PR body cites a record once by its path and does not restate it.
6. A paused session pushes nothing and spends no review.
7. No amend of a pushed commit; a correction is a new commit.
8. Only the orchestrator posts a manual review request, and none while Codex reports its usage
   limit; the request is just `@codex review`, or
   `@codex review: merge head, AGENTS.md "Merge heads"` for a merge head.
9. When the orchestrator asks for a merge of `main`, it is one push following the five steps of
   "Merging main": each conflict is resolved so both sides' changes survive (decision records
   excepted, as the `pre-push` skill says), and `check.sh` and `decisions_append_only.py` run
   before the push.
10. A coding session sends the orchestrator one message per push, in the one-line format of
    "Reporting to the orchestrator", with every number copied from command output.
11. A PR reports what differs from its issue or spec, with the reason and the size.

The rest restates earlier rules:
- merging `main`, never rebasing or force-pushing (`2026-12-06-parallel-m21-m22-m23.md`, the
  `pre-push` skill);
- fixing a class rather than a site, at the second finding of a class (guide "Review
  findings");
- SHAs and numbers copied from command output (guide "Numbers in the record");
- departures: the spec changed in the same PR, blocking questions as "Owner decision" issues,
  readings as records (guide rules 5 and 6), and left-out scope under "Left" (`CLAUDE.md`
  rule 10);
- `check.sh` before every commit (`CLAUDE.md` "Commands").

## Consequences

- Fewer open PRs per session means fewer review rounds after each merge.
- A milestone with independent parts opens them one or two at a time, so its PRs queue in the
  session rather than on GitHub.
- Asking the orchestrator before opening a PR that shares files with another open PR is not
  part of this decision. The parallel record's rule on shared code still applies.

## Dependencies added

None.
