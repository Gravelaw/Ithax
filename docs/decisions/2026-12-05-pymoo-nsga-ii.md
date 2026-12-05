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
- Whether a constraint holds is decided once, by `pareto.satisfied` (a margin of 0 or less,
  −∞ included), for feasibility and for pymoo alike (review of PR #405).
- Every value told to pymoo keeps its exact order, and pymoo's arithmetic on it cannot
  overflow (reviews of PR #405; an earlier clamp at ±10³⁰⁰ told [10³⁰¹, 0] and [2·10³⁰¹, 0]
  as equal, and pymoo's mean of several violations could overflow):
  - Objectives: each mean is told as it is, NaN as +∞. pymoo only compares them, except
    for crowding.
  - Crowding: `_ExactRankAndCrowding` replaces pymoo's `RankAndCrowding` survival.
    - It is the same procedure: pymoo's non-dominated sorting, whole fronts until one does
      not fit, and that front's least crowded removed, ties broken by pymoo's own
      `randomized_argsort`. Only the crowding differs: it is exact (`pareto.crowding`).
    - Each point's stored crowding is the dense rank of its exact distance across every
      front (`pareto.distance_ranks`), with infinite ends highest. pymoo's default
      tournament (`comp_by_dom_and_crowding`) compares crowding whenever neither point
      dominates, across fronts too, so per-front ranks would not do.
    - A float of an exact distance tied distances that differ below the floats' resolution
      (Codex's front [x, −x] with x in 0, 1e-300, 3e-300, 6e-300, 1e308).
  - Constraints: pymoo gets one `G`, the dense rank of the candidate's exact total
    violation (`pareto.total_violation`, a `Fraction` sum of its broken margins; `None`,
    beyond every finite total, when a margin is not finite or the means are undefined). The
    rank is 0 when nothing is broken and is computed over the surviving population and the
    new candidates (`pareto.violation_ranks`), and the survivors' `G` and `CV` are set
    again at every tell. A rank keeps the totals' strict order and is a small integer.
  - Rejected: a compressing map such as asinh, or a scale such as 0.25. Both join values
    that are near each other or subnormal.
  - The audit: every place an exact value or an integer becomes a number pymoo sees.

    | What pymoo sees | Made from | Why it keeps its order |
    | --- | --- | --- |
    | `F` | the means, floats already | unchanged; NaN is +∞ |
    | `G` and `CV` | exact total violations (`Fraction`) | dense integer ranks |
    | `crowding` | exact distances (`Fraction`) | dense integer ranks over all fronts |
    | `X` of an integer with span up to 2⁵³ | an integer offset | an exact float (`_exact_float`) |
    | `X` of a wider integer | `Fraction(offset, span)` | monotone, not strict: offsets closer than the float spacing near their fraction share a float and decode to one setting (the coarser grid spec 2 states) |
    | `X` of a real | its fraction of its range, by halves | monotone; two reals sharing a fraction decode to one setting, counted once by `SameSetting` |
    | the bounds `xl`, `xu` | 0, an offset span of at most 2⁵³, or 1 | exact |

  - ZDT1 is unchanged: IGD 0.0055885 with seed 1, as before.
- An integer variable whose span exceeds 2⁵³ goes to both TPE and NSGA-II as its fraction
  of its span (TPE's `suggest_int` and pymoo's float offset both overflowed at a span of
  2·10³⁰⁸). It is decoded exactly as `min + round(Fraction(u) · span)`, and pymoo does not
  round it as an integer. Spans up to 2⁵³ keep exact offsets. Integers become floats in the
  codec only through `_exact_float` (`ithax.model.exact.to_float`). The conventions test's
  bare-`float` check now covers `runs/search.py` and `runs/pareto.py`, with each remaining
  conversion named and its reason given.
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
