# A Claude review stands in for Codex while Codex is at its usage limit

## Status

Accepted, 2026-12-13. Owner decision. This widens the substitute review of
`2026-12-04-merge-readiness-without-codex.md` (Rule B.2) to every PR. Rule A of that record
is unchanged.

## Context

At 11:35Z on 2026-12-06, Codex reported "You have reached your Codex usage limits for code
reviews" on #481.

Six PRs (#481, #486, #487, #488, #489, #490) then waited with CI all-green, clean merges and
no open threads. Under Rule B.1, a PR that changes product code waits for Codex, so none of
them could merge.

## Decision

When Codex reports its usage limit, or its review of a head fails, a Claude review takes its
place for any PR, product code included. "Merge readiness" (guide) otherwise applies
unchanged.

1. **Who reviews.** The orchestrating session starts the reviewer: a fresh Claude agent that
   did not write the code. It is given only:
   - the PR's diff against `main`;
   - the spec sections the diff touches;
   - `AGENTS.md` "Code Review Rules", which sets its scope, priorities and output.
2. **Findings.** Each finding is posted as a review thread on the PR and handled as a Codex
   finding: fixed with a test, or answered, and the thread resolved. A second finding of a
   class is fixed as a class.
3. **Review state.** The reviewer re-reviews the final head. Its report is posted as a PR
   comment that starts `Claude review: <head SHA>, no open findings`. That comment stands in
   for Codex's review-state comment.
4. **Return to Codex.** Codex reviews again from the first head pushed after its limit
   resets. Codex findings that were open before the limit are still fixed before merge.

## Consequences

- PRs no longer stall on Codex's quota.
- A Claude review is weaker as an independent check than a reviewer from another model
  family. Two things reduce that:
  - the reviewer is a fresh agent with only the diff, the specs and `AGENTS.md`;
  - the class checks in `tests/test_conventions.py` run in CI regardless of reviewer.
- The orchestrator's gate accepts either Codex's review state or the `Claude review:` comment
  for the head SHA.
- The guide's "Merge readiness" names this record.

## Dependencies added

None.
