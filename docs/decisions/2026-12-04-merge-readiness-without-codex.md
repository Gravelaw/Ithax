# Merge readiness while Codex cannot review

## Status

Accepted, 2026-12-04, M17. Judge decision (owner-delegated, 2026-12-04), under
`2026-12-03-judge-delegation.md`; the owner may overrule it. Rule A stands; Rule B is
temporary. The text of the rules is as the orchestrating session relayed it on 2026-12-04.

## Context

The guide's "Merge readiness" asks, for a PR's current head SHA, that Codex's last review
refer to that SHA. On 2026-12-04 Codex reached its usage limit (its reply on #303), so no new
Codex review runs until it resets. Two cases then block merging: a head that differs from a
Codex-cleared commit only by a merge of `main` (as the orchestrator's update-branch makes),
and a PR Codex has not reviewed at all.

## Decision

**Rule A (standing).** A head that differs from a Codex-cleared commit only by a merge of
`main`, with no conflicts and the same PR patch-id, may merge on green CI and 0 open threads.
The patch-ids go in the record.

**Rule A, amendment of 2026-12-04: stacked PRs after a squash merge.** A merge of `main` whose
conflicts are resolved to `main`'s exact version still counts as Rule A when:

1. Codex cleared the PR's own diff `B..C`, and all threads are resolved;
2. `git diff --name-only origin/main <head>` lists only files that are in
   `git diff --name-only B C`;
3. `git diff origin/main <head> | git patch-id` equals `git diff B C | git patch-id`;
4. every other file is identical to `main`;
5. CI is green on the head, and `main` hasn't moved since the checks were read;
6. lower PRs in the stack merge first.

If condition 2 or 3 fails, Rule B applies. A hand edit to a file is allowed only if
conditions 2 and 3 still hold afterwards.

**Rule B (temporary).**

- PRs that change shipped product code wait for Codex: `src/ithax/`, `ui/` outside tests,
  `desktop/`, `packaging/`, the model format, or `/v1`.
- Other PRs may merge on a substitute review. That is an independent reviewer subagent, given
  only the diff and `AGENTS.md`. Its findings are posted as threads and handled like Codex
  findings, then it re-reviews the final head SHA.
- Codex findings opened before the outage must still be fixed.
- Each B-merged PR is listed in #332 for a catch-up Codex review.
- Rule B lapses at the first completed Codex review. The orchestrating session comes back to
  the judge on 2026-12-07 if Codex is still out.

## Consequences

- A merge of `main` no longer needs a fresh Codex review when the PR's own change is
  unchanged, which the patch-ids show; the guide's "Merge readiness" says so.
- While Rule B holds, test, tooling and documentation PRs keep merging, and PRs that change
  product code queue for Codex; sessions order their work so the former come first.
- A substitute review is weaker than Codex's; #332 lists what it let through, for a catch-up
  review.

## Dependencies added

None.
