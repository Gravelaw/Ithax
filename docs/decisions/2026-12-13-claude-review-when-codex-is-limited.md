# A Claude review stands in for Codex while Codex is limited

## Status

Accepted, 2026-12-13. Owner decision ("If the limit for codex is it, ensure that we switch to
claude for review"); items 5 and 6 of the Decision are the orchestrating session's readings
of it (see Consequences). A standing rule for every Codex usage limit from this date. It partly
supersedes `2026-12-04-merge-readiness-without-codex.md`: that record's Rule B, which lapsed
on 2026-12-04, is not revived; B.4 and B.5 are replaced as stated below. Rule A and its
amendment are unchanged.

## Context

At 11:35Z on 2026-12-06, Codex reported "You have reached your Codex usage limits for code
reviews" on #481.

Six PRs (#481, #486, #487, #488, #489, #490) then waited with CI all-green, clean merges and
no open threads. With Rule B lapsed, the guide's "Merge readiness" asked for Codex's review of
each head, so none of them could merge.

## Decision

For a head pushed while Codex reports its usage limit, a Claude review takes the place of
Codex's, for any PR, product code included. "Merge readiness" (guide) otherwise applies
unchanged.

1. **Who reviews.** The orchestrating session starts the reviewer: a fresh Claude agent that
   did not write the code. It is given only:
   - the repository at the head, read-only;
   - the PR's diff against `main`, and for a merge head the diff against each parent;
   - the spec sections the diff touches;
   - `AGENTS.md` "Code Review Rules", which sets its scope, priorities and output.
2. **Findings.** Each finding is posted as a review thread on the PR and handled as a Codex
   finding: fixed with a test, or answered, and the thread resolved. A second finding of a
   class is fixed as a class.
3. **Review state.** The reviewer re-reviews the final head. Its report is posted as a PR
   comment that starts `Claude review: <head SHA>, no open findings`. That comment stands in
   for Codex's review-state comment.
4. **Merge heads.** Every head pushed during the limit gets its own Claude review, merge heads
   included. Rule A and its amendment carry over only a Codex review, as the guide says; letting
   them carry a Claude review over would change a guide rule and is left to the owner.
5. **No catch-up list.** The owner's instruction is a full switch, so the catch-up list of the
   earlier record's B.4 is not kept: a PR merged on a Claude review gets no later Codex review.
6. **No excluded changes.** B.5 excluded changes to a user-visible answer, the model format,
   `/v1` or a guide rule; this record does not. Such changes still need the owner decision the
   guide asks for, whoever reviews them.
7. **Return to Codex.** A head pushed after the limit resets is reviewed by Codex again; a
   Claude review already given to an earlier head still stands for that head. Codex findings that were open before the limit are still fixed before merge.

## Consequences

- PRs no longer stall on Codex's quota.
- A Claude review is weaker as an independent check than a reviewer from another model
  family. Two things reduce that:
  - the reviewer is a fresh agent with only the repository, the diffs, the specs and
    `AGENTS.md`;
  - the class checks in `tests/test_conventions.py` run in CI regardless of reviewer.
- For the head SHA, the orchestrator's gate accepts Codex's review state, or the
  `Claude review:` comment when that head was pushed while Codex reported its usage limit.
- The guide's "Merge readiness", `AGENTS.md` "Review requests" and "Merging main", and the
  `review-reply` skill's ready check name this record and use
  the same trigger: a head pushed while Codex reports its usage limit. A Codex review that fails for another reason is
  requested again, not replaced.

Readings of this decision (guide rule 5), outside the owner's words:

- Item 5: "switch to claude for review" is read as a full switch, so no Codex catch-up list.
- Item 6: the switch covers every PR, so B.5's exclusion is not kept; the owner decisions such
  changes need are unaffected.

## Dependencies added

None.
