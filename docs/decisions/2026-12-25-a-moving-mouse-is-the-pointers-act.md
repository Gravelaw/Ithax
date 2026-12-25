# A mouse that moves counts as the pointer's act

## Status

Accepted, 2026-12-25, M24's stabilisation. Reading (reversible). Supersedes a part of point 1 of
`2026-12-24-only-the-pointer-animates.md`: what sets `data-by`.

## Context

The motion tokens are inherited, so setting `data-by` on the root element restyles the whole page:
4,732 elements with 200 blocks on the canvas, about 21 ms. The press that set it waited for that.
The nightly run measured the first press at 50.13 ms where 24.61 ms was recorded (#890).

## Decision

A mouse that moves sets `data-by` too, once 500 ms have gone since a key, a change of theme or the
start of the page, so that nothing they started is made to move. A press sets it at once, as
before.

## Consequences

- The restyle is over before a mouse's first press. A finger, which does not move first, still
  waits for it.
- A run started from the keyboard may show its results in motion when the mouse has moved since.
- `design-system.md` "Motion" says it. `ui/perf/canvas.perf.ts` moves the mouse onto the canvas
  before the first press that it times.

## Dependencies added

None.
