# A block joins the line where the model has it, not where the preview bends it

## Status

Reading (reversible), 2026-12-25, M23i, #715, #753. Supersedes one point of
`2026-12-25-a-joining-block-makes-room.md`: "The place holds while the pointer is over it".

## Context

While a block is held over a line, the blocks that make room are drawn where they will go, and
the line bends with them. On a line whose ends are in different rows it then left the pointer, and
the block shown was not under the pointer either: "Joins this line" flickered, and letting go did
not join.

## Decision

- **The line found is kept as it was drawn when it was found.** The block joins it while the
  pointer is within 8 px of that, on the screen, and over no block of the model.
- **The place follows the pointer along the line,** and the room made follows the place.
- **Letting go uses the place last shown,** with the moves shown.
- **It ends when what the line is drawn from changes:** its ports, or the place or size of its two
  blocks, as when another program moves one. A line is looked for again once the canvas is drawn
  as the model has it.

## Consequences

`ui/src/canvas/Landing.tsx` holds the rule, `ui/e2e/palette-drag.spec.ts` holds it to it.

## Dependencies added

None.
