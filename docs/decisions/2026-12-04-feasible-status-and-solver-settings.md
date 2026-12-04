# A feasible status with its gap, and the solver settings time_limit and mip_gap

## Status

Accepted, 2026-12-04, M20 (#347). A reading (guide rule 5); reversible.

## Context

The guide's M20 row: "A solve stopped with a good solution is `feasible`, with its gap and the
`time_limit` and `mip_gap` settings (M5-1, M5-10)". Spec 2 1.2 sent every HiGHS ending other
than optimal, infeasible or unbounded to E190, and the model had no solver settings. Open:
where the settings live, what "good solution" means, when an answer HiGHS calls optimal is
optimal, and what the gap is.

## Decision

- **Where.** A top-level `solver` object, `optimization` only, format 0.7 (the number the
  orchestrating session's merge queue gives it; 0.4 to 0.6 are taken):
  `{"time_limit": "<time>", "mip_gap": <0 to 1>}`, both optional. `time_limit` is a quantity
  converted to seconds at load (spec 1 "Units"), above zero; `mip_gap` a fraction. A wrong
  value is E123, a wrong unit E140, an unreadable time E141: no new code. They are solver
  settings, not run settings, so they are not in `run`, whose limits (E192) stop the run.
- **Good solution.** A plan HiGHS holds when it stops at `maxTimeLimit`, `iterationLimit` or
  `interrupted`, for a program with an `integer` or `binary` variable: HiGHS keeps its
  incumbents feasible. A linear program stopped by a limit stays E190: a stopped simplex
  basis need not be primal feasible (HiGHS's iteration-limit stop of the product mix has an
  objective value but no feasible plan).
- **Optimal.** HiGHS calls an answer optimal when its gap is within `mip_rel_gap`. Ithax
  calls it `optimal` only within HiGHS's default, 10⁻⁴, which is what Phase 1 called optimal;
  a larger `mip_gap` that lets HiGHS stop earlier gives `feasible`.
- **Gap.** HiGHS's relative gap |incumbent − bound| / |incumbent|, from Pyomo's
  `incumbent_objective` and `objective_bound`; 0 for a linear program; `null` with no finite
  bound, or with an incumbent of 0 and a bound that is not.
- **Summary.** `summary.json` gains `gap` and `settings` (the settings, `null` for none). A
  `feasible` answer has its plan, objective and slacks, no duals and no alternate-optimum
  probe. `optimization_result` adds a sentence with the gap as a percentage.
- **Test case.** A 40-item 0-1 knapsack whose optimum, 1547, the test also finds by dynamic
  programming: with `mip_gap` 0.05 HiGHS 1.16.0 stops at 1547 with a bound of 1548, so the
  answer is `feasible` with gap 1/1547, and the true gap is within it; without the setting it
  is `optimal`. A HiGHS upgrade may stop elsewhere, as seeded simulation values may change.

## Consequences

- Spec 1 1.9 ("Top-level keys", "Versioning", E123), spec 2 1.5 ("Status", the summary
  layout), spec 4 1.2 (`optimization_result`).
- `LinearProgram.settings`, `solver.options_for`, `PROVEN_GAP`, the adapter's `gap` and
  `settings`; the engine input carries the settings.
- The interface shows the status word as before; it does not show the gap yet.

## Dependencies added

None.
