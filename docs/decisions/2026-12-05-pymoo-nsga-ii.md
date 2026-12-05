# A Pareto search samples with pymoo's NSGA-II, through one ask-and-tell driver

## Status

Accepted, 2026-12-05, M20 (#401, the review of #399). Applies owner decision #233 (spec 5
Q3: "pymoo for NSGA-II, here and in M20"). Supersedes the sampler part of
`2026-12-04-pareto-search.md` (its second bullet: `NSGAIISampler`, `Trial.set_constraint`);
the rest of that record stands. The details below are readings (guide rule 5); reversible.

## Context

#350 built the Pareto search on Optuna's `NSGAIISampler`. Spec 5 compared the two on ZDT1
(population 100, 20,000 evaluations): pymoo reached IGD 0.0056 and Optuna 0.057, and owner
decision #233 chose pymoo for NSGA-II in M20 and in the design studies. Codex's review of the
M20 close (#399) found the search still on Optuna. pymoo joined the dependencies in #403
(`2026-12-05-pymoo-dependency.md`).

## Decision

- `ithax.runs.pareto.NsgaII` drives pymoo's `NSGA2` by ask and tell. The search asks it for
  a population, evaluates each candidate, and tells it the means. The ZDT1 benchmark calls the
  same class with the formula in place of a simulation.
- Every algorithm argument is pymoo's default, except these:
  - the population: max(2, min(50, `budget` // 5)), as before;
  - the first population: drawn uniformly, with the baseline as its first member;
  - a repair that clips to the bounds and rounds each `integer` variable.
- The seed is TPE's: the first draw of `<seed>:0:optimizer`. pymoo makes its own numpy
  generator from it, and nothing seeds numpy's global generator.
- Constraints are pymoo's `G`, derived from the search's own decision (review of PR #405):
  `pareto.satisfied` (a margin of 0 or less, −∞ included) decides whether a constraint
  holds, for feasibility and for pymoo alike, and `pareto.violation` gives 0 when it holds and
  the margin, at most 10³⁰⁰, when it does not. One more column marks a candidate whose
  objectives' means are undefined; it is told objectives of 0 and is infeasible, which
  pymoo's constrained dominance ranks behind every feasible point. A mean that is not finite
  is ranked at ±10³⁰⁰ (NaN as the worst), and the candidate stays feasible, as the search
  judges it.
- Asking stops as for TPE: at `budget` distinct candidates, or after 10 × `budget` asks. It
  may stop inside a population, which is then not told. A repeated candidate is not run
  again.
- `method` is `pymoo` and the manifest's `optimizer` is `{name: "pymoo", version}`. A search
  repeats only on the same pymoo and numpy versions. The findings and the Results screen
  treat `pymoo` like `optuna`: its best is of the settings tried.
- One objective keeps Optuna's TPE, and the exhaustive path is unchanged.
- Variables pass to and from both samplers through one pair of conversions (review of PR
  #405). An integer variable is its offset from `min`, decoded as `min` plus the rounded
  offset within `[min, max]`, so a whole number no float holds (2⁵³ + 1) is never rounded.
  For NSGA-II the offset is a float, exact while `max − min` is at most 2⁵³; beyond that the
  search moves on a coarser grid, still within the bounds. The first candidate is always the
  baseline itself.
- In NSGA-II's space a real variable is its fraction of its range, 0 to 1, decoded as
  `min·(1 − u) + max·u` within its bounds (which cannot overflow), so pymoo's operators work
  at one scale whether the range is 10⁻²⁰ or 10³⁰⁰ wide (review of PR #405). TPE keeps a
  real in its own units.
- What counts as the same candidate is decided once, by the decoded setting the search
  counts `budget` by: pymoo's duplicate check is `pareto.SameSetting` with that identity,
  compared exactly, in place of pymoo's default, which dropped points within 10⁻¹⁶ of each
  other and so ended a search over 0 to 10⁻²⁰ at its baseline. A property test checks that
  pymoo keeps a point exactly when its setting is new.
- NSGA-II's first population draws each integer variable uniformly over its integers, as
  pymoo's `IntegerRandomSampling` does: a rounded uniform float would give each end half
  the weight. When an integer variable has no more values than the population, its values
  are dealt in a shuffled cycle to the members after the baseline, the baseline's value
  last, so every value is in the first population. Crossover and mutation stay pymoo's
  defaults with the rounding repair: once the first population covers a small range, they
  need not cross a rounding step to reach a value.
- pymoo returns no population once duplicate elimination leaves no new point. The driver's
  ask is then empty, and the search ends with what it evaluated, as at 10 × `budget` asks.
  A space no larger than the population is then tried whole (tests over seeds 1, 7 and 12345
  for tills 1 to 2 and 1 to 3).

## Consequences

- Specs: spec 2 1.21 ("Several objectives: a Pareto search", "Result", "Result layout",
  "Benchmark definitions": ZDT1); spec 1 1.28 (the manifest's `optimizer`); spec 4 1.6
  (`optimization_result`).
- Code:
  - `ithax.runs.pareto` (`Space`, `NsgaII`);
  - `ithax.runs.search` (`nsga_ii`, `method` `pymoo`);
  - `ithax.findings.rules`;
  - `ui/src/results/ResultsScreen.tsx`.
- Benchmark: `tests/benchmarks/test_zdt1.py` (M20), IGD below 0.01. It reached 0.00559 with
  seed 1.
- Left: no front of three or more objectives is checked against a known answer.

## Dependencies added

None beyond #403's pymoo.
