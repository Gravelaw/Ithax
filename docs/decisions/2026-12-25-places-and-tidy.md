# Blocks without places are laid out, and Tidy

## Status

Reading (reversible), 2026-12-25, M23a, #817.

## Context

No template held positions, and blocks without them stood four to a row in the file's order, so in
the Clinic template a line ran behind a block and words covered a name (expert council, DSN-2). The
issue asks for positions in the templates, a layered layout, "Tidy", and a check of the opening
view, and suggests the library dagre.

## Decision

- **The interface's own layout, no library.** M23a already has a layered placement for
  stock-and-flow and agent models (spec 3 "Canvas behaviour", Positions). The process drawing uses
  the same ranks, and adds what dagre does not do: a pool, schedule or failure stands under or over
  the block it serves, a line that skips a rank has a row of its own, and a line of more than five
  blocks goes on in the next row.
- **Tidy is a button beside Fit.** It moves every item to where the layout puts it, those the user
  has placed too, in one write and so one undo step. A size the user gave stays.
- **A line goes round a block that stands in its way** (`routes.ts`): one that leads back runs under
  or over the blocks it passes, one that leads on turns beside a block and not halfway, or runs along a free row, and a pool's
  line to a server beyond another one runs beside the column. So a rework loop needs no row of its
  own. A line whose every such way is blocked is drawn as before.
- **A branch with more than two routes is taller,** and the layout and the lines take it as it is.
- **While a removal is under review** the blocks without places stand as they stood before it.
- **Nine templates hold places.** The other three are plans, drawn as a table, and have none.
  Their places are the layout's, looked at in the opening view one by one.
- **The check is a browser test** (`ui/e2e/clear-drawing.spec.ts`) of those nine templates, with
  their places and without, and of nine shapes no template has (loops back, tall branches,
  shared pools, ways to scrap): no line crosses an item and no line's words cover one.

## Consequences

A process model that holds no places is drawn in another way than before; nothing is written to its
file. The layout does not promise a clear picture for every model: a dense one can still have a line
that crosses a block.

## Dependencies added

None.
