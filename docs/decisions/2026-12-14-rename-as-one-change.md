# A block's rename is one change in the review, read from the comparison

## Status

Accepted, 2026-12-14, M21 (#263, M9-44). Reading (reversible). The owner may overrule it.

## Context

The review of an outside change listed a rename as a removal and an addition, and each
connection or setting that named the block as a change of its own: four or five rows for one
rename. The design (`docs/design/canvas-interactions.md`) proposed one "Renamed" change, and
an early build composed renames across outside writes, which went wrong (review of PR #46).

## Decision

- `reviewChanges` (`ui/src/canvas/review.ts`) reads renames from the same comparison of the
  baseline with the model shown, each time it is made; nothing is composed.
- A removed block whose item, with its id renamed, equals exactly one added block (and no
  other removed block matches it) is a rename. Its parts are the two halves and every other
  change that the rename alone explains: renaming the name, and `<name>.<port or metric>`,
  in the change's earlier value gives its later value exactly.
- The rename is one row, one mark on the renamed block, and one Accept or Reject (a Reject
  is one write and one undo step, "reject the rename of till to counter").
- A rename the comparison cannot tell (a block also changed in other ways, two blocks
  alike, a name inside an expression's text) stays a removal and an addition, as before.

## Consequences

- `changesBetween` stays item by item for the baseline's bookkeeping (`absorb`, settling).
- The service's `rename_component` already rewrites the references, and the interface's own
  rename is one edit and one undo step; this change is about the review list only.

## Dependencies added

None.
