# A simulation search's front is shown in the trade-off view

## Status

Accepted, 2026-12-05, M20 (#400, stabilisation #396). Applies the build guide's M20 row
("Weighted sum, ε-constraint and Pareto search (NSGA-II on simulations) have a trade-off-front
view", owner decision B1). How the view shows a search's front is a reading (guide rule 5);
reversible.

## Context

The trade-off view (#351) read only an optimization's `summary.trade_off`. A Pareto search
writes its front in `search` (or in `searches`, one per scenario): `objectives`, `front`,
`front_truncated` and `front_basis` (#350). Codex found the gap on the M20 closing PR (#399).
`2026-12-04-pareto-search.md` had listed it under "Left".

## Decision

- A search's front uses the same component, chart and table as an optimization's front.
  - Its objectives are named by metric, as the trials table names them.
  - Its rows are settings ("tills 2"), not numbered plans.
  - Each value is the confirmed mean with its half-width ("14.7 ± 1.47").
- The front comes before the search's trials. With listed scenarios, each scenario's front
  is headed "The trade-off in scenario <id>".
- The method is "trying every setting" for an exhaustive search and "NSGA-II" otherwise.
- `front_basis` is shown beside the front. When `front_truncated` is true, a sentence says
  that the front's settings most spread out were kept and the others not confirmed.
- The text and PDF report list each front setting with its means, its half-widths and
  `front_basis`.

## Consequences

- Spec 3 1.6 ("Screens" 6, Results).
- Code:
  - `ui/src/results/summary.ts`: a search's `front`; a front's `basis`, `truncated` and each
    point's `halfWidths`;
  - `ResultsScreen.tsx`;
  - `report.ts`.
- Tests:
  - component tests in `summary.test.ts`, `ResultsScreen.test.tsx` and `report.test.ts`;
  - the e2e test "a Pareto search's run shows its front", which runs `benchmarks/pareto_tills`:
    every till from 1 to 5 is on the front.

## Dependencies added

None.
