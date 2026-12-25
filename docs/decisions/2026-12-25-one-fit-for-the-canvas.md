# The canvas has one fit, clear of what lies over it

## Status

Reading (reversible), 2026-12-25, M23i, #753 and #697.

## Context

The opening view and Ctrl+0 used two margins, and React Flow made a third fit of its own that
raced the first. Since #712 a notice lies over the canvas and does not move the drawing, so a block
at the top could be under one. #753 asks for one fit and for a notice to hide no block.

## Decision

- **One fit** (`ui/src/canvas/fit.ts`) for the opening view, the "Fit" button and Ctrl+0: 1/22 of
  the canvas free on each side, and no larger than 100%, as the opening view was. React Flow's own
  fit is off.
- **A strip is kept free only where a block would be covered:** at the bottom for the zoom controls
  and the minimap, at the top for a notice of two lines, or for the notices there are.
- **The opening view waits up to 150 ms for the first check,** so that the problems list has its
  height. After that it leaves the room the list may take. Until the fit no block is shown.
- **A notice that still comes over a block has the view fitted again,** but only while the view is
  the one the fit gave. A view the user moved is not moved for a notice.
- **A canvas lower than 20 rem has no minimap,** which would lie over its blocks.
- **A lesson's step centres its block only when it is not in clear view,** so that a step does not
  push other blocks out of a view that shows them all.

## Consequences

Where the canvas is only a few lines high (1,280 x 800 at 200% text with errors, 1,024 x 640 at
200% text), a notice can take most of it and cover blocks until it is dismissed.
`canvas-interactions.md`, `accessibility.md`, spec 3 "Canvas behaviour" and spec 4 "Learn and Build
modes" say so. `ui/src/canvas/fit.test.ts` and `ui/e2e/canvas-fit.spec.ts` hold it.

## Dependencies added

None.
