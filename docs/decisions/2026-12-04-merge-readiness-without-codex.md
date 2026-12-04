# Merge readiness while Codex review is unavailable

## Status

Accepted, 2026-12-04, M17. Judge decision (owner-delegated, 2026-12-04), under
`2026-12-03-judge-delegation.md`; the owner may overrule it. Rule A and its amendment stand;
Rule B is temporary. The Decision below is the judge's text as the orchestrating session
relayed it verbatim.

## Context

Codex replied on PR #303 "You have reached your Codex usage limits for code reviews". The
guide's "Merge readiness" (P19) asks, for a PR's current head SHA, that Codex's last review
refer to that SHA, so no PR could merge: neither a head that differs from a Codex-cleared
commit only by a merge of `main`, nor a PR Codex has not reviewed at all.

## Decision

**Judge decision (owner-delegated), 2026-12-04: merge readiness while Codex review is
unavailable.** Codex replied on PR #303 "You have reached your Codex usage limits for code
reviews". Until Codex reviews again, the merge-readiness check (guide "Merge readiness",
P19) is applied as follows. Everything else in the check is unchanged: CI all-green on the
head SHA, 0 unresolved review threads, mergeable state clean, not a draft, base `main`,
squash merge pinned to the SHA, and start again if a commit is pushed after these were read.

**Rule A (merge-of-main heads; standing rule, does not lapse).** A PR may merge without a
Codex review of its head SHA when all of these hold:

1. Codex completed a review of an earlier commit C of the PR with
   `has_unresolved_findings=false`, and every thread is resolved.
2. Every commit after C on the PR branch is a merge commit whose first parent is C (or an
   earlier such merge) and whose second parent is a commit on `main`.
3. The PR's own diff is unchanged:
   `git diff $(git merge-base C <main-parent>) C | git patch-id` equals
   `git diff <main-parent> <head> | git patch-id`. Both IDs are copied into the merge record.
4. CI is all-green on the new head, recorded with its run ID and head SHA.

If the merge needed conflict resolution, or condition 3 fails, the head counts as new content
and Rule B applies, except as the amendment below allows.

**Rule A, amendment of 2026-12-04 (stacked PRs after a squash merge).** A merge of `main`
into a PR branch that needed conflict resolution still falls under Rule A when all of these
hold, each copied from a named command's output into the merge record:

1. The PR was stacked on a PR that has since been squash-merged into `main`, and Codex
   completed a review of the PR's commit C with `has_unresolved_findings=false`, covering at
   least the PR's own diff (stack base B to C). All threads are resolved.
2. `git diff --name-only origin/main <head>` lists only files that appear in
   `git diff --name-only B C`.
3. `git diff origin/main <head> | git patch-id` equals `git diff B C | git patch-id`.
4. Every other file is identical to `main`. Condition 2 already implies this, since
   `git diff origin/main <head>` shows no other path; record that output.
5. CI is all-green on the head, with run ID and head SHA, and `origin/main` has not moved
   since conditions 2 to 4 were read, or they are read again.
6. A lower PR of the stack is merged before the PR above it.

If condition 2 or 3 fails, the head carries new content and Rule B applies; for a PR not
eligible for B.2, that means waiting for Codex. A resolution that hand-edits a file is
allowed only if conditions 2 and 3 still hold afterwards.

**Rule B (new content; temporary).** While Codex cannot review:

1. A PR that changes shipped product code waits for Codex. Product code means `src/ithax/`,
   `ui/` outside tests, `desktop/`, `packaging/`, or anything that changes the model format
   or a `/v1` response.
2. Any other PR (docs, research notes, specs' prose, CI workflows, scripts, tests and test
   tooling) may merge on a substitute review. The substitute is an independent review
   subagent that did not write the code, is given only the PR diff against `main` and
   AGENTS.md, and reviews by the AGENTS.md review classes. Its findings are posted as review
   threads on the PR and handled exactly as Codex findings: fixed with a test or answered,
   thread resolved, second finding of a class fixed as a class. The substitute then
   re-reviews the final head SHA and reports no open findings for that SHA; this report is
   posted as a PR comment naming the SHA and stands in for the Codex review-state comment.
3. An open Codex finding from before the outage is still fixed and its thread resolved before
   merge. The outage waives no finding.
4. Each PR merged under B.2 is listed in one tracking issue, "Codex catch-up reviews"
   (#332), with its number and merge SHA. When Codex is available, a Codex review is
   requested for each. Every finding is fixed in a follow-up PR before the milestone is
   closed.
5. A spec change that alters a user-visible answer, the model format, `/v1`, or a guide rule
   is not eligible for B.2, whatever files it touches.

**Lapse.** Rule B lapses at the first completed Codex review after this date, or when the
owner says otherwise; from then every PR needs the Codex review of its head SHA again, except
under Rule A. If Codex is still unavailable on 2026-12-07, or a product-code PR blocks a
milestone's acceptance checks before then, the orchestrator comes back to the judge or the
owner and does not widen B.2 itself.

**Guide.** Rule A and its amendment depart from the letter of "Codex's last review refers to
that SHA", so the guide's "Merge readiness" bullet is amended in the same PR with a dated line
under "Changes in this version" (CLAUDE.md rule 5). Rule B is temporary and is recorded as a
decision only.

## Consequences

Readings of this decision (guide rule 5), outside the judge's text:

- **The guide amendment is a separate PR, #336.** The judge's last paragraph asks for the
  guide to be amended "in the same PR", but the judge's own Rule B.5 bars a guide change from
  merging on a substitute review, which was the only review this PR could have. So this PR
  holds the record and #336 holds the guide amendment and its "Changes in this version"
  line, waiting for Codex (the orchestrating session's ruling, 2026-12-04). Until #336
  merges, the guide's "Merge readiness" and Rule A disagree, and Rule A applies.
- **Patch-ids are compared with `git patch-id --verbatim`.** Plain `git patch-id` ignores
  whitespace, so a diff of `hello world` and one of `helloworld` get the same id. Every
  patch-id comparison under Rule A and its amendment uses `--verbatim`, which only narrows
  the judge's rule (Codex's review of PR #333). The orchestrating session re-checked every
  Rule A merge so far with `--verbatim`, and all four still match: #303 (`e922bdd6`), #329
  (`594ccec9`), #318 (`9d60b3f4`) and #330 (`8cedc1ff`).
- **The checks the judge lists as unchanged.** "Mergeable state clean" and "squash merge
  pinned to the SHA" are the orchestrating session's practice, not the guide's text. The
  guide's own checks, including the maintainer's spec check (P25, #251), still apply.
- **When Rule B lapses.** The preamble says "until Codex reviews again", and the Lapse
  paragraph says "the first completed Codex review after this date". Both are read as one
  end point: the first Codex review completed after this decision, including one later on
  2026-12-04.
- **Rule B has lapsed.** The owner reset the Codex limits on 2026-12-04, and the first
  Codex review to complete after that was of #336 at `d4899c9`, at 04:51:25Z (its comment
  7401710272); #335 at `462e284` followed at 04:52:26Z. From then on every PR needs a Codex review of its
  head SHA again, except under Rule A. Findings a substitute review had already posted (on
  #331, #333 and #334) are still fixed.
- #332 lists what merged on a substitute review, for a catch-up Codex review.

## Dependencies added

None.
