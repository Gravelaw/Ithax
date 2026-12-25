# A mouse that moves counts as the pointer's act

## Status

Accepted, 2026-12-25, M24's stabilisation. Reading (reversible). Supersedes a part of point 1 of
`2026-12-24-only-the-pointer-animates.md`: what sets `data-by`.

## Context

The motion tokens are inherited, so setting `data-by` on the root element restyles the whole page:
4,732 elements with 200 blocks on the canvas, about 21 ms. The press that set it waited for that.
The nightly run measured the first press at 50.13 ms where 24.61 ms was recorded (#890).

## Decision

A mouse that moves sets `data-by` too, once 500 ms have gone since the start of the page or a
change of theme, unless a key was pressed since the last press of the pointer. After a key only a
press sets it, as before: what the key started may take longer than any wait to be answered, and
does not animate. A press sets it at once, as before.

## Consequences

- The restyle is over before a mouse's first press. A finger, which does not move first, and the
  first press after a key still wait for it.
- A first screen that takes longer than 500 ms to load fades in when the mouse has moved
  meanwhile. Otherwise a load still does not animate.
- `design-system.md` "Motion" says it. `ui/perf/canvas.perf.ts` moves the mouse onto the canvas
  before the first press that it times.

## Dependencies added

None.
