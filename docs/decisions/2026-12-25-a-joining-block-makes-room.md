# A block that joins a line makes room for itself

## Status

Reading (reversible), 2026-12-25, M23i, #715, #753. Supersedes one point of
`2026-12-24-a-block-joins-the-line-it-lands-on.md`: "No block moves to make room".

## Context

A model with no places of its own has 48 px between blocks, and a block is 176 px wide. So a
block let go on such a line, as the first look at #715 in the running app showed, always covered
both of its neighbours. The task asks for room in the same undo step, moving as little as
possible, and leaves how open.

## Decision

- **The new block gives way first.** It goes between the line's two ends, past the blocks before
  it, 48 px from each. Where the gap is long enough nothing else moves. Let go within 16 px of the
  row of one of the ends, it stands in that row.
- **Then the blocks after it,** each only as far as it must to stand 48 px clear, until a gap takes
  the rest of the move. Blocks before it, other rows and blocks further on stay.
- **The direction is the line's.** A line whose input is to the right of its output makes room to
  the right. One that turns back to the next row, or runs down, makes it downwards (40 px clear).
- **It is shown before it happens.** While the block is held over the line, it is drawn in its
  place and the others where they will be. The place holds while the pointer is over it, since the
  line under the pointer has then moved.
- **One batch:** `add_component`, two `connect` and a `set_ui` for each block that moves, so one
  Undo puts all of it back.
- **The view is fitted again only if it was the fitted one.** Otherwise the end of a fitted row
  would leave the canvas; a view the user chose stays.

Pushing both neighbours apart was not taken: it moves the blocks before the line too. Nor was
laying the whole model out again: it would undo places the user chose.

## Consequences

Spec 3 "Canvas behaviour" (Add) and `canvas-interactions.md` say so. `ui/src/canvas/room.ts` holds
the rule, `ui/src/canvas/room.test.ts` and `ui/e2e/palette-drag.spec.ts` hold it to it.

## Dependencies added

None.
