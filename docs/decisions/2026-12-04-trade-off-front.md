# A trade-off front by weighted sum or ε-constraint, one HiGHS solve per point

## Status

Accepted, 2026-12-04, M20 (#349). A reading (guide rule 5); reversible.

## Context

Owner decision B1: several objectives by weighted sum, ε-constraint or Pareto search, with a
trade-off-front view; Pareto search (NSGA-II) is for simulations (#350). For mathematical
models the format, the methods' details and the results' layout were open. Research note:
`docs/research/spec-2-multi-objective.md`.

## Decision

- **Format** (0.9, the number the orchestrating session's merge queue gives it): a top-level `trade_off` `{method, objectives, points}`; the model's
  `objective` stays the first objective, named `objective` in results; each goal is `{id,
  sense, linear}` (flat or expanded variable names; `terms` are not taken, to keep the
  expansion's error paths unchanged). `points` from 2 to 101, default 5; more than 1,000
  solves, the payoff table's two per objective included, is E521, as are no goal and a repeated or reserved id.
- **Methods**: AUGMECON's lexicographic payoff table and range scaling for both; weighted sum
  over a simplex grid; ε-constraint over an even grid from ideal to nadir; an augmenting sum
  of 10⁻⁶ times every scaled objective; non-dominated points kept without repeats, ordered by
  `objective` from worst to best.
- **Results**: `summary.json` keeps `objective` alone's optimum in its usual fields and adds
  `trade_off` with the front; points are not probed for alternate optima.
- **Benchmark**: a two-objective LP whose front is derived by hand.

## Consequences

- Spec 1 1.9 (`trade_off`, E521), spec 2 1.5 ("Several objectives", benchmarks).
- `ithax.engines.optimize.front`; `solve(probe=False)`; `TradeOff` and `Goal` in the model.
- The front view in the interface is #351.

## Dependencies added

None.
