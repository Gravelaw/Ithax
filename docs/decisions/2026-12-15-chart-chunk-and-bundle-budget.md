# The charts in a chunk of their own, and a budget for the start

## Status

Reading (reversible), 2026-12-15, M21, #267.

## Context

#267 (M9-74, M9-95, M9-105) asks that the charts load as a separate chunk when first shown,
and that the main bundle's size be recorded with a budget CI checks. The interface shipped
one 1,366.76 kB chunk (425.39 kB gzipped) to every screen, ECharts included
(`docs/research/chart-code-splitting.md`). The issue does not say what the budget counts or
how much room it leaves.

## Decision

- **The split.** ECharts is imported only in `ui/src/charts/draw.ts`; `Chart` loads it with
  `import("./draw")` when it is first drawn and draws the latest option given. A chart gone
  before the load ends is not drawn; a failed load leaves the image empty beside its data
  table, which has the numbers. Only the load's failure is let go: a drawing ECharts
  refuses reaches React, as it did from an effect before (review of PR #533).
- **What the budget counts.** The start: the entry chunk and every chunk it imports
  statically, gzipped at zlib's default level, in bytes, counted by the build itself
  (`ui/plugins/budget.ts`), not Vite's report.
- **The budget.** 248,500 bytes: the 236,676 measured on 2026-12-15 with about 5% to grow.
  A change that needs more raises it in `ui/vite.config.ts` with a line here saying why.
- **Lazy packages.** `echarts` and `zrender` must not be in the start; the build fails if
  they are.
- **Where it is checked.** In `npm run build`, which CI's interface job runs; each build
  prints the start's size.

## Consequences

- The start is 40% smaller gzipped; Results and the Data screen fetch one more file, from
  the app's own build, the first time they draw a chart.
- The start is still over Vite's 500 kB warning. Splitting the screens by route is left for
  when the start is measured slow on the low tier (M9-105).

## Dependencies added

None.
