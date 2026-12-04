# Each constraint of an optimization summary carries its dual, null for an integer program

## Status

Accepted, 2026-12-04, M20 (#346). A reading (guide rule 5); reversible.

## Context

The guide's M20 row serves duals first (E1: M5-15). Spec 2 1.2 said `summary.json` held none,
while the HiGHS adapter already wrote a `duals` mapping to `engine/output/solution.json` for a
program whose variables are all continuous, and `null` otherwise. Two layouts were open: a
top-level `duals` mapping beside `constraints`, or a `dual` inside each constraint's entry
beside `tight` and `slack`.

## Decision

A `dual` inside each constraint's entry. It keeps one entry per constraint, so the MCP tool's
cut of a large result (spec 4 "Results", #82) and the interface's Limits table take it with
the constraint and need no second list. Its meaning is the one spec 2 already gave: the
change in the objective per unit increase of the constraint's `rhs` (checked on the product
mix, the diet and the transport benchmarks: +1 and +4, +0.244 and +0.0222, and the
transport's spec 2 prices with their signs). For a program with an `integer` or `binary`
variable every `dual` is `null`: a dual of the relaxation, or of the program with its
integers fixed, answers another question, and spec 2 said an integer program has none.

## Consequences

- Spec 2 1.3, "Mathematical optimization in the model file": the summary example, "Results"
  and "Duals".
- `HighsAdapter.run` writes the `dual`; the product mix and transport benchmarks gain
  `constraints.<id>.dual` rows (M20), read by `tests/benchmarks/test_benchmarks.py`.
- The Results screen does not show duals yet; spec 3 is unchanged.

## Dependencies added

None.
