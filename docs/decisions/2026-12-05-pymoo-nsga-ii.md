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
- Constraints are pymoo's `G`, with each margin as TPE's `set_constraint` takes it. One more
  column marks a candidate whose objectives' means are undefined or not finite. Such a
  candidate is told objectives of 0 and is infeasible, which pymoo's constrained dominance
  ranks behind every feasible point. A non-finite margin is told as 10³⁰⁰.
- Asking stops as for TPE: at `budget` distinct candidates, or after 10 × `budget` asks. It
  may stop inside a population, which is then not told. A repeated candidate is not run
  again.
- `method` is `pymoo` and the manifest's `optimizer` is `{name: "pymoo", version}`. A search
  repeats only on the same pymoo and numpy versions. The findings and the Results screen
  treat `pymoo` like `optuna`: its best is of the settings tried.
- One objective keeps Optuna's TPE, and the exhaustive path is unchanged.

## Consequences

- Specs: spec 2 1.21 ("Several objectives: a Pareto search", "Result", "Result layout",
  "Benchmark definitions": ZDT1); spec 1 1.25 (the manifest's `optimizer`); spec 4 1.6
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
