# Process rules changed by the reassessment: versions, rows, records and review

## Status

Accepted, 2026-12-17. Owner decision, relayed by the orchestrating session ("go with the
recommendations made by the agents"); this is the D18 approval for the guide's wording.
Supersedes the spec-version rule of `docs/decisions/2026-12-06-parallel-m21-m22-m23.md`
("Spec version bumps are sequenced at merge"). The lighter review of a documents-only PR and
the sampling of the judge are defaults applied, for the owner to overturn.

## Context

The plan review of 2026-12-17 (`docs/research/reassessment-2026-12-17/plan-and-specs.md`,
F6, F7, F10, F12, F13 and "Process improvements") found:

- a version number in every PR (spec 1 went from 1.28 to 1.45 and spec 3 from 1.6 to 1.32
  in M21 to M23), renumbered at every merge of `main` and checked by every review;
- specs that grow by addition, the replaced sentence left beside its replacement;
- the guide sending sessions to the frozen `DECISIONS.md` in four places, and saying both
  that a milestone closes after a stabilisation ticket and "when its last PR merges";
- judge verdicts left as issue comments (#430) and decided issues left open (#359);
- milestones with no tagged acceptance row (M18 to M21) and rows whose Evidence is empty;
- nine review rounds on a documents-only change.

## Decision

1. **One spec version per milestone.** A PR adds its dated line under "Unreleased", at the
   head of the spec's "Changes in this version". Only a milestone's closing PR raises the
   version and gives those lines their number. One transition rule: a PR opened before
   #550 (the PR that carries this record) merges keeps the earlier practice, a numbered line
   renumbered at merge to the next free version after `main`'s. That covers #539, #543, the
   PRs for #111, #511, #512 and #515, and the replan's spec PRs (#620, #622 and the two
   that follow them). From the first PR opened after #550 merges, the new rule applies, and
   the first such PR that touches a spec adds the "Unreleased" line.
   The guide takes a version line of its own, 2.0.
2. **Replace, do not append.** A PR that changes a statement deletes the old one in the
   same diff.
3. **Tagged rows before a milestone starts.** "Questions before a milestone" also writes the
   milestone's acceptance rows, each naming its test. A milestone with no tagged row may not
   start. The closing PR fills each row's Evidence cell, and `close-milestone` stops on an
   empty one.
4. **The stabilisation step** also runs `pytest -m perf`, `pytest -m package` and the
   interface checks, and it alone closes a milestone.
5. **A verdict is a record, and it closes its issue.** The judge's verdict on a blocking
   question becomes a record under `docs/decisions/`, the spec changes in the same PR, and
   the issue is closed with the record's path.
6. **The interface line.** A feature issue says where the feature is in the interface, or
   "MCP and API only until #n". The feature template carries the line.
7. **A documents-only PR** that changes no rule, spec behaviour, milestone or decision is
   ready on green CI and one review, with at most two rounds; a later finding becomes a
   follow-up issue (default applied). It keeps every merge-readiness check (P19): every
   check run green for the head SHA, one review (Codex's or Claude's) that refers to that
   head SHA, no unresolved thread, the base `main`, not a draft, and no push after the
   checks were read. It drops only a second reviewer and any round past the second: a
   third-round finding is filed as an issue and its thread resolved with the issue's number.
8. **The owner samples the judge:** one verdict in five is linked in each digest (default
   applied).
9. **Wording corrected:** the guide names `docs/decisions/` where it named `DECISIONS.md`,
   and its "Repository layout" lists what exists.

Kept as they are, by the same review: class fixes with a check, decision records, numbers
copied from command output, benchmarks as gates, and Codex as the default reviewer of
product code.

Not adopted here, left to the spec-content work: the reflow of specs 1 to 4 to one sentence
per line, and the two checks in `tests/test_docs.py` for a contradiction and a stale
"Proposed". They change spec files that M21's and M23's open PRs also change.

## Consequences

- Guide rules 3, 5, 6 and 10, "Session procedure" and "Milestones" change; `AGENTS.md`
  "Scope and output", "Merge heads" and "Merging main" follow; `CLAUDE.md`, the skills
  `pre-push`, `close-milestone` and `owner-question`, and the feature issue template follow.
- A reviewer no longer checks "the next free version"; it checks that a line is under
  "Unreleased" and that no version number moved.

## Dependencies added

None.
