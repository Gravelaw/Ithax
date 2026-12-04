# M18, M19 and M20 run at the same time in three sessions

## Status

Accepted, 2026-12-04, M18 (#343). Owner instruction, relayed by the orchestrating session; not
a reading.

## Context

Guide rule 2 says milestones are built two or three per session, in order, the next starting
only when the current one's acceptance checks pass (owner decision F8, 2026-11-13). On
2026-12-04 the owner instructed that M18 (simulation statistics), M19 (process constructs) and
M20 (optimization) run at the same time, in three sessions.

## Decision

M18, M19 and M20 run in parallel, each in its own session, as an exception to rule 2. Each
session keeps rule 2's gate for its own milestone: its acceptance checks pass before it closes.
Because the sessions share `main`:

- Each PR has one purpose and stays under about 400 changed lines of product code. A branch
  takes moves of `main` under a spec or a file it touches by merging `main`, not by rebasing.
- Spec version bumps are sequenced at merge. A PR that changes a spec names the next free
  version (read on `main` just before the push), adds a dated line under "Changes in this
  version", and re-checks the version after any merge of `main`; if another milestone took that
  version, it takes the next.
- `docs/STATUS.md` gains a milestone's row only in that milestone's closing PR.
- A session does not edit another milestone's issues, or files outside its row's scope. A
  change to shared code another milestone is also changing (the spec 1 format, the model
  schema, the validation codes) is raised with the orchestrating session before it starts.

## Consequences

- Guide rule 2 names this exception, with a dated line under "Changes in this version".
- M19 and M20 cite this record.
- M21 onwards are again built in order unless the owner says otherwise.

## Dependencies added

None.
