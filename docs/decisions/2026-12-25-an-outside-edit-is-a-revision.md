# An outside edit of model.json is a new revision

## Status

Accepted, 2026-12-25, M23f (#811). Reading (reversible). The digest is the council's
(`docs/research/council-2026-12-25/software.md`, SWE-1).

## Context

The conflict check compares revision numbers, and an edit made in an editor, by a `git pull` or by
a sync folder raises none. Undo, redo and Reject write a whole earlier model, so they passed the
check and erased the edit.

## Decision

- `project.json` keeps `model_sha256`, the digest of the `model.json` its revision numbers. Every
  use of the project compares them, and a file that differs becomes the next revision, by no known
  client. The review of outside changes then handles it as any other client's write.
- The service also remembers the last revision and digest it saw, since a `git pull` can replace
  both files and give a different model the same number.
- The file is read again only when its inode, size or time changed, or when it is under 2 s old, the
  coarsest clock step of a file system.
- A changed file that is not a model has no revision, as before. A write that states a base
  revision may not replace it, so an undo cannot erase a hand edit with a comma too many.

## Consequences

- An edit that changes only the layout of the file is a revision too. It clears the undo history.
- An open window hears of the change at the next use of the project, not when the file is saved:
  nothing watches the folder.
- An older version of Ithax drops the digest at its next save, and this one adds it at the next.

## Dependencies added

None.
