# The scip adapter: SCIP through its driver, with spec 2's statuses and no duals

## Status

Accepted, 2026-12-04, M20 (#348). A reading (guide rule 5); reversible. Builds on
`2026-12-03-nonlinear-engine.md` (the judge's conditions), `2026-12-04-pyscipopt-dependency.md`
and `2026-12-04-nonlinear-expressions.md`.

## Context

The judge decision on #291 set the engine (SCIP from the PySCIPOpt wheel), its invocation
(a separate process), the status rule (`optimal` only when SCIP proves it, else `feasible`
with the gap) and the package check. The adapter's file layout, its stop on cancel, the
values it reports and its benchmarks were open.

## Decision

- The adapter writes the driver's input (each objective and constraint one expression tree,
  `linear` terms added in) and starts `python -m ithax_scip_driver` in the worker's process
  group, without a session of its own, so `ithax.runs.groups.end_group` stops it with the
  worker (#316); on a cancel it terminates the driver, kills it after 5 s, and writes
  nothing. The output is written to a `.part` file and renamed when the driver succeeds.
- Status: SCIP's `optimal`, `infeasible`, `unbounded` map to themselves; any of SCIP's
  limit statuses with a plan is `feasible`; anything else fails the run (E190).
- Values follow HiGHS's cleaning; `dual` is `null` (SCIP gives none for a nonlinear
  program); slacks come from the driver's activities.
- Benchmarks: the M17 trial's four cases (HS71, the camel, two enumerated MINLPs). The
  package check runs the packaged driver with the package's Python on HS71 and the server
  count inside the offline clean install, beside the first template result.
- The `solver` settings (#347) are passed to SCIP as `limits/time` and `limits/gap` once both
  changes are on `main`; until then the driver gets no limits from the model.

## Consequences

- Spec 2 "Nonlinear optimization", "Benchmarks", "Benchmark definitions".
- Entry point `scip`; `ithax.engines.nonlinear.adapter`; `first_result.py` and the package
  test assert both solves and the three engines.

## Dependencies added

None (PySCIPOpt was added by #366).
