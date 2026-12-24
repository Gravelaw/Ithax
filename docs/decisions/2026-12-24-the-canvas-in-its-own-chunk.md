# The Canvas in a chunk of its own, loaded when it is first opened

## Status

Reading (reversible), 2026-12-24, M23i, #704. Adds to
`2026-12-15-chart-chunk-and-bundle-budget.md`; its budget stays.

## Context

React Flow 13 is about 26 kB larger, gzipped, than version 12 in our build. With it the start
weighs 268,211 bytes against the budget of 248,500, and the build fails. The choices were to raise
the budget or to load less at start. Only the Canvas uses React Flow.

## Decision

- `ui/src/canvas/CanvasLoader.tsx` loads `CanvasScreen` with `import()` the first time the Canvas
  is opened, and shows the line the Canvas already shows while a project opens. Afterwards the
  Canvas is drawn at once.
- A load that fails is the screen's error: its boundary shows it, and "Reload this screen" asks
  again.
- The styles, React Flow's and `canvas.css`, stay in the start's stylesheet, so their order does
  not depend on which screen was opened first, and other screens keep the rules they share.
- The budget stays 248,500 bytes, and `@xyflow/system` joins the packages that must not be in
  the start.

## Consequences

- The start is 150,643 bytes gzipped with React Flow 13 (150,645 with 12.12.1; 242,366 before).
- The first opening of the Canvas fetches one more file, about 121 kB gzipped, from the app's
  own build.

## Dependencies added

None.
