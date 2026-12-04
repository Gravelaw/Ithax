# Decision records are dated files with no hand-kept index

## Status

Accepted, 2026-12-03, M17. Judge decision (owner-delegated, 2026-12-03) on #289, under
`2026-12-03-judge-delegation.md`.

## Context

P15 (`docs/retrospective/proposed-agent-setup.md`) moves Phase 2 decisions out of the one
growing `docs/DECISIONS.md`, where every PR that adds a decision conflicts with the others.
The guide's approved text named the files `docs/decisions/NNNN-<slug>.md` with one line per
record in `docs/decisions/README.md`. Two PRs open at once would both take the next number
and both append to the README, rebuilding the conflict (#289). The options were: A, keep
numbers and the README index; B, name files by date and slug with no hand-kept index; C,
assign numbers at merge.

## Decision

Option B. Records are `docs/decisions/YYYY-MM-DD-<slug>.md`; `docs/decisions/README.md`
describes only the layout and the template.

The judge's reasoning: P15 exists to end the shared-file conflict. A numbered sequence plus a
README line per record rebuilds that conflict in two places; B is the only option where two
PRs never write the same file. The judge's conditions, all applied in #244:

- the "Session procedure" line changes in `docs/specs/build-guide.md` and in `CLAUDE.md` in
  the same change, with `tests/test_docs.py` passing; the verdict is the D18 approval for that
  wording;
- a conventions test fails on a malformed name, a repeated name or a missing heading (Status,
  Context, Decision, Consequences, Dependencies added);
- the date is the day the decision was made; records cite each other by file name, and a
  superseding record names the superseded file in its Status;
- `docs/DECISIONS.md` stays frozen as the Phase 1 log.

## Consequences

- `docs/DECISIONS.md` ends with a freeze line; the CI job `decisions` now fails on any line
  added after it, and on a record under `docs/decisions/` that is removed or has a line changed.
- `tests/test_decisions.py` checks names and headings.
- Build guide "Session procedure", "Repository layout" and "Conventions" (Dependencies);
  `CLAUDE.md`; `AGENTS.md`; the `pre-push` and `owner-question` skills: all point to the new
  layout.

## Dependencies added

None.
