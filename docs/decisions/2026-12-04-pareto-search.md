# A Pareto search on simulations: NSGA-II, a capped confirmed front, exact dominance

## Status

Accepted, 2026-12-04, M20 (#350). The design was approved by the orchestrating session on
2026-12-04 within owner decision B1. The details below are readings (reversible).

## Context

Issue #350 asks for a simulation search that returns a trade-off front when it has two or
more objectives. The research note `docs/research/m20-pareto-search.md` sets out the design
and the benchmark. The orchestrating session approved four things: `search.objectives` as an
alternative to `objective`; `NSGAIISampler`; a front of non-dominated candidates, each
confirmed with full replications; and a result that says the front comes from noisy
estimates.

## Decision

- `search.objectives` is a format 0.10 key, the merge queue's number. E522 covers four
  cases: it is given with `objective`, it lists fewer than two objectives, it lists one
  twice, or it comes with an `indifference_zone`. KN ranks one objective, which is why the
  last case is refused. A search with neither `objective` nor `objectives` is still E100 at
  `objective`.
- NSGA-II's population is max(2, min(50, `budget` // 5)), so any budget gives at least five
  generations. Constraints go through `Trial.set_constraint`, since Optuna 5.0 deprecates
  `constraints_func`.
- Confirmation covers the baseline plus every search-stage non-dominated feasible
  candidate. At most 20 such candidates are confirmed; when more qualify, the largest
  crowding distances are kept, so the ends of the front stay. `front_truncated` reports
  whether any were left out.
- Dominance is decided on the confirmed means, exactly: no worse in every objective and
  better in one, with no significance test. The front is ordered by the first objective
  from worst to best. `best` is its last point, so `best` and `objective` keep their
  meaning for clients that read them. `separated` is `false`, and there is no `selection`.
- `front_basis` is a fixed sentence naming the confirmation's replications. The
  `optimization_result` finding repeats it.
- A format minor compares as a number, so 0.9 is older than 0.10. The minor gate used to
  compare a two-digit minor as text.

## Consequences

- Specs: spec 1 1.19 ("Experiments", "Versioning", E522); spec 2 1.14 ("Several
  objectives: a Pareto search", "Benchmark definitions"); spec 4 1.5 (`optimization_result`).
- Code:
  - `ithax.runs.pareto` holds dominance, crowding distance, the confirmation choice and the
    population size;
  - `ithax.runs.search` uses it when a search has several objectives;
  - the loader and validation handle `objectives`.
- Benchmark: `benchmarks/pareto_tills` (M20).
- Left:
  - The interface is unchanged: it does not show a simulation search's front yet.
  - No front of three or more objectives is tested.

## Dependencies added

None. Optuna (MIT) is already a dependency.
