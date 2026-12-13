# Coding-session practice drawn from M21 to M23

## Status

Accepted, 2026-12-13. Reading by the orchestrating session, under the owner's request of
2026-12-13 to write into `AGENTS.md` what to keep and what to avoid from the coding sessions.

## Context

M21, M22 and M23 ran in parallel from 2026-12-06 (`2026-12-06-parallel-m21-m22-m23.md`). Each
merge to `main` made every PR that shared files with it merge `main` and be reviewed again:
#488, #489 and #490 overlapped, and each merge of one reopened the other two.

## Decision

`AGENTS.md` "Coding sessions" holds the practice. Two conventions in it are new:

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

## Dependencies added

None.
