# Loading the charts when first shown, and a budget for the start

M21, #267 (M9-74, M9-95, M9-105). Measured on 2026-12-15 at main a4ce0eb, `npx vite build`
in `ui/` (Vite 8, Rolldown).

## Question

What does the interface load at start, how much of it is the charts, and how should its
size be held?

## Finding

- **Before.** One JavaScript chunk, `index-*.js`: 1,366.76 kB minified, 425.39 kB gzipped
  (Vite's report). Every screen loaded it, Home and the Canvas included, although only
  Results and the Data screen's histogram draw a chart. Vite warned that the chunk passes
  500 kB. perf-M9 measured 1,283,279 bytes (395,924 gzipped at level 9) at M9.
- **The charts.** Apache ECharts and zrender reach the bundle only through
  `ui/src/charts/Chart.tsx`; nothing else in `src` imports them (a test, `charts.test.ts`,
  does). The colour hooks in that file do not use ECharts.
- **A dynamic import splits them.** With the ECharts imports moved to `src/charts/draw.ts`
  and `Chart` loading it with `import("./draw")` in its effect, the build gives two chunks:
  `index-*.js` 823.26 kB (239.37 kB gzipped) and `draw-*.js` 544.32 kB (185.43 kB
  gzipped). The start is 40% smaller gzipped (425.39 to 239.37 kB). The chart's `<div
  role="img">` with its name is rendered at once, and its data table is beside it, so
  nothing a screen reader reads waits for the chunk.
- **Gzipped at zlib's default level** (Node's `gzipSync`, level 6), the start chunk is
  236,676 bytes. Vite's own figure uses another level, so the budget counts bytes itself.
- **The licence notices** (`plugins/notices.ts`) read every module of the build
  (`getModuleIds`), whichever chunk it lands in, so ECharts' notices stay listed.
- **Not split here.** The PDF writer (`src/results/pdf.ts`) is the interface's own code and
  small; the Canvas's React Flow is needed by the first screen most users open. The start
  chunk is still over Vite's 500 kB warning; splitting the screens by route is a later
  change if the start is slow on the low tier (M9-105).

## Sources

- Vite, "Building for production", dynamic import and chunking; Rolldown's output options.
- `docs/research/perf-M9.md` ("The interface's size"); DECISIONS AKS-120 reading 16,
  AKS-138 reading 19, AKS-121 reading 10.

## Decision

Load ECharts in its own chunk the first time a chart is shown, and check at every build
that the start (the entry and its static imports) stays within a gzipped budget and holds
no ECharts or zrender: `docs/decisions/2026-12-15-chart-chunk-and-bundle-budget.md`.

## Tested

`npx vite build` before and after (figures above); the build fails with a static import of
`draw.ts` added to `Chart.tsx` ("The start weighs 421795 bytes gzipped, over its budget of
248500." and "echarts loads at start"); the e2e coffee-shop run sees no request for the
chart chunk before Results and one after.
