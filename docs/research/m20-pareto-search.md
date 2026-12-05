# Pareto search on simulations (#350, M20)

> **2026-12-05 (#401):** the sampler below is replaced by pymoo's NSGA-II through one
> ask-and-tell driver, `ithax.runs.pareto.NsgaII`, by owner decision #233. On ZDT1 at
> population 100 and 20,000 evaluations, spec 5's trial measured IGD 0.0056 for pymoo
> against 0.057 for Optuna, and the driver reached 0.00559 with seed 1. See
> `docs/decisions/2026-12-05-pymoo-nsga-ii.md`. The rest of this note stands as written.

Written 2026-12-04, before the code. Issue #350: a simulation search with two or more
objectives returns a front of non-dominated candidates, not one best. The design was approved
by the orchestrating session on 2026-12-04:

- `search.objectives: [ids]` is an alternative to `search.objective`. Giving both is refused
  with an E-code from M20's block (E520 to E539).
- Optuna's `NSGAIISampler` proposes candidates when there are two or more objectives.
- `search.front` holds the non-dominated candidates, each confirmed with full replications.

The result and spec 2 must say two things: that the front comes from noisy estimates, and how
dominance was decided on the confirmed means.

## What exists already

- **Optuna** is already a dependency (`optuna>=5.0.0`, locked at 5.0.0), so no new decision
  record is needed. `NSGAIISampler(population_size=50, ..., seed=None, constraints_func=None)`
  is in 5.0.0.
  - Its constructor refuses `population_size < 2`, and any size below the crossover's
    `n_parents` (2 for the default `UniformCrossover`).
  - `constraints_func` is deprecated in 5.0.0 (a `FutureWarning`). The M5 search already
    reports constraints through `Trial.set_constraint` (a value of 0 or less holds), which
    NSGA-II reads too, so the Pareto search uses that instead (found while building).
  - Checked with `inspect.signature` on the installed package.
- **The M5 search** (`src/ithax/runs/search.py`; spec 2 "Simulation-based optimization")
  already has most of what is needed:
  - the exhaustive path, taken when every integer combination fits in `budget`;
  - the seeded sampler, from stream key `<seed>:0:optimizer`, first draw
    `integers(0, 2**32)`;
  - repeated suggestions, answered from the stored results;
  - confirmation on fresh streams, numbered from `search.replications` (#79;
    `docs/research/m13-confirmation-streams.md`).
  Pareto search changes three things: the sampler, what is confirmed, and the result layout.
- **The trade-off front of an optimization model** (#349, `src/ithax/engines/optimize/front.py`)
  defines dominance as no worse in every objective and strictly better in one. A simulation
  front uses the same definition on means.

## Decisions for the build

1. **Sampler.**
   - `NSGAIISampler(seed=<the M5 seed>, population_size=P)`, with every
     other argument at its default.
   - P = max(2, min(50, budget // 5)), so a budget gives at least five generations. With the
     default budget of 50, P is 10.
   - The study is created with `directions` (one per objective, in `search.objectives`
     order), and the baseline is enqueued as trial 0, as at M5.
   - Ask-and-tell, one trial at a time. Repeated suggestions are handled as at M5.
   - The exhaustive path is unchanged. When every combination fits the budget, every
     combination is run and no sampler is used; `method` is `exhaustive`.
2. **Which candidates are confirmed.**
   - Every candidate is confirmed if its search-stage means satisfy the constraints and no
     other such candidate dominates it on search-stage means. The baseline is always
     confirmed too.
   - Every confirmation draws the same fresh streams, so the confirmed means are paired
     (common random numbers) and free of the search's selection bias.
   - To bound the cost, at most 20 candidates are confirmed. When more qualify, the 20 kept
     come first by crowding distance (Deb et al. 2002, section III-B), so the ends of the
     front are always kept. The result's `front_truncated` says whether candidates were cut.
3. **How dominance is decided on the confirmed means.**
   - Among the confirmed candidates whose confirmed means satisfy the constraints:
     - A dominates B when A's confirmed mean is no worse than B's in every objective, exactly,
       and strictly better in at least one.
     - No tolerance and no test of significance is used. This matches #349's exact
       no-worse, which keeps dominance a strict partial order.
   - `search.front` lists the undominated ones, ordered by the first objective from worst to
     best, as #349 orders its front.
   - Each front entry carries its confirmed means and their half-widths. A difference inside
     the half-widths is visible, but it does not change membership.
   - When no confirmed candidate is feasible, `status` is `infeasible` and the front is empty.
4. **What the result says about noise.**
   - `search.front_basis` is a fixed sentence:
     "Non-dominated on confirmed means of <n> replications each; means are estimates, so a
     point near another may swap places in a rerun with another seed."
   - The findings repeat the same sentence.
   - Spec 2 states the same rule.
5. **What `best` means.** A Pareto search has no single best. `search.best` is the confirmed
   front point that is best in the first objective; it is kept for clients that read `best`.
   `objective` reports that first objective. `separated` is `false` and is not computed for
   a front.

## The benchmark: the coffee shop's front over tills 1 to 5

The benchmark uses the machine-count model (`benchmarks/machine_count`): Poisson arrivals at
λ = 1/2 per min, exponential service at μ = 2/3 per min, and c tills, with c from 1 to 5.
There are two objectives:

- minimize `till.wait.mean`;
- maximize `till.utilization`. Busy tills stand in for staff cost: fewer tills means each
  one is busier.

**Why utilization rather than "minimize tills".** An objective names a metric (spec 1
"Metric names"), and the number of tills is a parameter, not a metric. Making a parameter an
objective would add a new kind of objective to the format, which #350 does not need.
Utilization is ρ = a/c, which falls strictly as c rises. Maximizing it therefore orders the
settings exactly as "minimize tills" does, and the known front stays the same. The
simulated utilization keeps that order too: at c = 4 and c = 5 its estimates differ by about
0.037, against 95% half-widths of 0.0012 and 0.0009 (seed 12345).

**Numbers for #350** (the orchestrating session's queue, 2026-12-04):
- format 0.10, spec 1 1.19, spec 2 1.14;
- E522, unused on main and in every open PR (checked with `git grep`), for a search that
  gives both `objective` and `objectives`.

The offered load is a = λ/μ = 3/4. Then:

- utilization: ρ = a/c;
- Erlang C: Π_W = (a^c/c!)/(1 − ρ) / (Σ_{k<c} a^k/k! + (a^c/c!)/(1 − ρ));
- mean wait: E(W) = Π_W / (cμ − λ).

These come from Adan and Resing, *Queueing Systems* (2015), equations (5.1) and (5.3), the
source of the M/M/2 and machine-count benchmarks. Computed exactly in fractions:

| c | ρ | Π_W | E(W), min | E(W), s |
|---|---|---|---|---|
| 1 | 3/4 = 0.75 | 3/4 | 9/2 | 270 |
| 2 | 3/8 = 0.375 | 9/44 | 27/110 | 14.7273 (162/11) |
| 3 | 1/4 = 0.25 | 3/68 | 1/34 | 1.76471 (30/17) |
| 4 | 3/16 = 0.1875 | 27/3524 | 81/22906 | 0.212172 (2430/11453) |
| 5 | 3/20 = 0.15 | 81/73708 | 243/626518 | 0.0232715 (7290/313259) |

- **The front is all five.** Each extra till lowers both the mean wait and the utilization.
  No setting is better in both, so every c from 1 to 5 is Pareto-optimal. The front ordered
  by mean wait from worst to best is c = 1, 2, 3, 4, 5.
- **Simulation check.** Scenarios at c = 1 to 5 were run with 30 replications of 200 h after
  a 10 h warm-up, for seeds 12345, 1, 2 and 3 (a scratch script on `run_experiment`, not
  committed).
  - Mean wait, in seconds, ± the 95% half-width, at seed 12345:
    - c = 1: 267.6 ± 9.8;
    - c = 2: 14.57 ± 0.47;
    - c = 3: 1.72 ± 0.13;
    - c = 4: 0.198 ± 0.033;
    - c = 5: 0.0205 ± 0.0091.
  - Utilization at seed 12345 was 0.749, 0.374, 0.250, 0.187 and 0.150.
  - At every seed, the five settings kept their order in both objectives. The closest pair,
    c = 4 against c = 5, differs by more than five times the larger half-width. The front is therefore stable
    under noise and can be gated exactly.
- **Expected values for `benchmarks/pareto_tills/expected.json`** (milestone M20):
  - `search.front.tills` is [1, 2, 3, 4, 5], in that order (method `exact`).
  - `search.front[tills=c].till.wait.mean` is the E(W) column in seconds, method
    `three_se`, as in `benchmarks/machine_count`.
  - `search.front[tills=c].till.utilization` is the ρ column, method `three_se`.
- **Path.** Five combinations are at most the budget (10), so the benchmark takes the
  exhaustive path. The NSGA-II path is checked by tests on a model whose combinations exceed
  the budget: two integer parameters, each from 1 to 10. Those tests check three things:
  - the search repeats exactly from a seed;
  - every point it returns is non-dominated among those confirmed;
  - a known Pareto-optimal setting is found within the budget.

## Sources

- Adan, I. and Resing, J. (2015), *Queueing Systems*, lecture notes, Eindhoven University of
  Technology, sections 5.1 and 5.2. Also cited in `docs/research/spec-2-benchmark-sources.md`.
- Deb, K., Pratap, A., Agarwal, S. and Meyarivan, T. (2002), "A fast and elitist
  multiobjective genetic algorithm: NSGA-II", *IEEE Transactions on Evolutionary
  Computation* 6(2), 182–197, doi:10.1109/4235.996017. The source for the sampler and for
  crowding distance.
- Optuna 5.0.0, `optuna.samplers.NSGAIISampler` (MIT), as installed.
