# One chart theme: what the design left open

## Status

Reading (reversible), 2026-12-24, M23i, #713. Builds the "Chart theme" of
`2026-12-23-interface-feel.md`.

## Context

`docs/design/design-system.md` "Chart theme" gives the look of every chart. Building it raised
points it does not settle.

## Decision

- **Keyboard.** A tooltip is for the pointer. The keyboard's way to the same numbers is the
  table every chart has, which #713 allows. `Chart` cannot be used without the link to a table.
- **Rows.** The average with its range is drawn along a row, not up a column, so that long
  names are level and whole. Options share their component's name and are parted from the next
  component by a hairline. The table follows the chart's order: a component's options together.
- **A busy share's axis** is the whole 0 to 100%, unless a range leaves it, so that two charts
  compare.
- **The histogram** has solid bars, as every bar has, in place of bars at 45%. The curve over
  them has a ring of `surface`, since the two colours are under 3:1 against each other.
- **The trade-off front** keeps its joining line, as spec 3 says. The research note would drop
  it; that is a change of meaning, not of look.
- **Custom-drawn charts move too.** The motion note left the histogram and the ranges still
  until tried. Tried: they use ECharts' own transitions, without overshoot.
- **The theme is in ECharts' chunk**, so the interface's start does not load it.

## Consequences

Spec 3 "Run monitor, Results and Settings" and the design system say what is drawn. Not built
here: the band of the runs' spread over time, the chart of differences, the bottleneck
threshold as a line, and a limit on the number of rows (#693), so a plan of hundreds of
decisions has a chart as tall as its table. The PDF report holds text only and is unchanged.

## Dependencies added

None.
