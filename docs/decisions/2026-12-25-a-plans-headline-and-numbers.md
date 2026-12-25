# A plan's headline, its numbers, and what it leaves out

## Status

Reading (reversible), 2026-12-25, M23i, #693. For a mathematical optimization's finding it replaces
the lists of names of `docs/DECISIONS.md` AKS-125 and of #82 (owner option A on #181, at most ten
of each); that option's cut of `get_results` stays.

## Context

#693 asks for a headline with the goal's value and the status and no list of ids, an objective
that matches a published optimum, solver noise read as 0, decisions at 0 behind "Show all", and
a chart with only as many bars as fit. The same text is the headline on Results, in the report,
in `GET .../summary` and in `get_results`. These points were left open.

## Decision

- **One text, three uses.** The finding's first sentence is the headline; the interface and the
  report list the sentences after it under Findings, so nothing is said twice. No field is added
  to `/v1`. The later sentences count decisions and limits and name none either; the names are in
  the tables and in the evidence.
- **`get_results`.** Since the text names no decision, a large plan's evidence there holds the
  first 50 that are not at 0, and `not_at_zero` counts them. The summary's own cut is unchanged.
- **Status words.** "Status: optimal", not "proven the best": spec 2 calls a gap of up to 10⁻⁴
  optimal. A stopped solve says how much better a plan may be, since "within 86.9% of the best"
  sounds near (#692).
- **Figures.** Three decimals, or six significant figures where that is more, at most 15. All of
  a plan's numbers follow it: a shipment of 12,345 is not 12,350.
- **0** is |value| ≤ 10⁻⁶, spec 2's tolerance for a fully used limit, in `ithax.model.zero` and in
  `atZero` of the interface, whose tests share their cases. It holds for the goal, decisions,
  slacks and duals alike. A model whose real quantities are below 10⁻⁶ in its own units reads
  them as 0; the solver cannot tell them from 0 either.
- **Pages, not a scrolling window.** The tables draw 25 rows at a time. Find in page and a screen
  reader see a plain table, and the number of rows does not change the cost of drawing it (#696).
- **The chart** keeps the model's order, so months stay in order, and picks the largest by size.
  32 rem is 16 rows, or 12 when a name takes two lines.

## Consequences

Spec 4 "Finding rules" and "MCP tools" and spec 3 "Run monitor, Results and Settings" say so. The
summary, the evidence and the CSV files keep every value as stored. Time to open a plan of 100,000
decisions is #696.

## Dependencies added

None.
