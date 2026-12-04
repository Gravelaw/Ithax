# Decision records

From Phase 2, each decision is one file in this folder (retrospective P15; #244). The Phase 1
log, `docs/DECISIONS.md`, is frozen: it is kept as written and takes no new entries.

## Layout

- One file per decision, named `YYYY-MM-DD-<slug>.md`: the date the decision was made, then a
  slug of lower-case words joined by hyphens (`2026-12-03-decision-record-layout.md`). Two
  pull requests never write the same file, and there is no hand-kept index: the folder's
  listing, sorted by name, is the record in date order (judge decision on #289).
- A record is never removed and only grows. A decision that changes an earlier one is a new
  record whose Status names the file it supersedes.
- Records cite each other by file name.
- `tests/test_decisions.py` fails on a malformed name, a slug used twice or a missing heading;
  the CI job `decisions` (`scripts/decisions_append_only.py`) fails when a change removes a
  record or alters a line it held, or adds a line to the frozen `docs/DECISIONS.md`.

## Template

Adapted from MADR's minimal template (<https://adr.github.io/madr/>). The headings are
required, in this order:

```markdown
# <the decision, as a title>

## Status

Accepted, 2026-12-03, M17. Owner decision, judge decision (owner-delegated), default
applied, or reading (reversible). Supersedes `<file>`, if it does.

## Context

What prompted it: the issue, the spec section, the question and its options.

## Decision

What was decided, and why.

## Consequences

What changes: specs and their sections updated, code, checks, what is left.

## Dependencies added

Name, version, licence and how it was checked; or "None."
```
