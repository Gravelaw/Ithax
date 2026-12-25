# A block let go on a connection joins it

## Status

Reading (reversible), 2026-12-24, M23i, #715.

## Context

#715 asks that a block dragged from the palette "lands on a line it is dropped on". The Phase 1
note `docs/research/spec-3-node-editor-patterns.md` did not adopt that, as a batch of several edits
a beginner may not expect, and `docs/design/canvas-interactions.md` listed it as out of scope. The
issue does not say which blocks join, by which ports, or what a user who cannot drag does.

## Decision

- **The issue wins,** and what worried the note is shown before it happens: the line turns
  `accent` and the block says "Joins this line". A notice then names both ports. The three edits
  are one batch, so Undo takes all of it back.
- **Only a type with exactly one input and one output joins,** by its catalogue entry with no
  settings. So a branch (no routes yet) and an assemble (no parts yet) do not: choosing a route
  would be a guess.
- **No block moves to make room.** The block lands where it was drawn, even if that is close.
- **Without dragging:** clicking a type and then the line does the same (WCAG 2.5.7).
- **Pointer events replace the browser's drag and drop** in the palette, as
  `docs/research/spec-3-panes-and-drag.md` proposes: the browser's own picture cannot show the
  snapped place, and Escape and touch then work alike in every engine.

## Consequences

Spec 3 "Canvas behaviour" (Add), `canvas-interactions.md` and `accessibility.md` say so.
`ui/e2e/palette-drag.spec.ts` holds the place, the line and the one undo step.

## Dependencies added

None.
