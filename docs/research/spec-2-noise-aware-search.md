# Spec 2 research: a noise-aware simulation search (M5-23)

## Question

Issue #296 (M5-23). An Optuna search's best is labelled "best of N tried, not proven" (#85, DECISIONS 2026-11-14), because "Optuna TPE has no noise handling or convergence statement". Spec 2 "Phase 2" and the build guide's M18 row say a noise-aware method replaces that label "where it applies". Which method fits the run model (each trial is one scenario run of `search.replications` replications on seeded streams; a confirmation re-runs the top candidates with the experiment's `replications`, numbered from `search.replications`, #79), what does each approach cost in replications, what can it claim about the returned best, and which libraries offer it under a licence compatible with AGPL-3.0?

## Finding

Read on 2026-12-03.

**Where Ithax stands.** `src/ithax/runs/search.py` runs `TPESampler(seed=tpe_seed(...))`, asks and tells one trial at a time with the trial's search-stage mean, never re-runs a repeated setting, then confirms the baseline and groups of `CONFIRM_GROUP = 3` candidates (best search mean first) on fresh, common random numbers and reports `separated` from a paired interval. That is already a clean-up step in Boesel, Nelson and Kim's sense, without their guarantee (as `spec-2-simulation-based-optimization.md` recorded at M5). So "noise-aware" has two separate parts: (1) what the selection among tried settings can claim, and (2) whether the searcher itself models noise when it proposes the next setting. No method lets a sampled search claim a global optimum; the claim available is about the settings tried.

**(a) Clean-up by ranking and selection (Boesel, Nelson and Kim 2003).** Screen the tried settings with the search data already collected (subset selection), then run a fully sequential indifference-zone procedure such as KN (Kim and Nelson 2001) on the survivors with fresh replications.
- *Cost.* Screening is free. KN's extra replications are random: they grow with the variance of the paired differences over δ², and with the number of survivors. Ithax's common random numbers shrink that variance, which is the setting KN was built for.
- *Claim.* Kim and Nelson's Theorem 1: if one of the settings compared is better than every other by at least δ (the indifference zone), it is selected with probability at least 1 − α. It is not a claim that the selection is "within δ of the best" (judge decision on #300, `docs/decisions/2026-12-03-ranking-and-selection-rule.md`). This needs a user-visible δ and α. It says nothing about untried settings.
- *Constraints.* KN selects on one mean. Spec 2's constraints need a feasibility procedure as well (Batur and Kim 2010, already named in the M5 note); the guarantee then covers "feasible or near-feasible".
- *Libraries.* None needed: KN and the screening rule are a few dozen lines on numpy and `scipy.stats.t` (both BSD-3-Clause; scipy is already a direct dependency in `pyproject.toml`, used for `scipy.stats.t.ppf`). It is the same machinery D1 (ranking and selection with fresh confirmation, M18) needs.

**(b) A noise-aware Bayesian optimisation sampler.**
- *Optuna's `GPSampler`* (Optuna 5.1.0, released to PyPI 2026-11-16; MIT licence, read from the wheel's `LICENSE`). Its docstring: Matérn-5/2 kernel with ARD, "Gamma prior … for kernel scale and noise variance", acquisition logEI (logCEI with constraints). The GP therefore learns a noise variance (`deterministic_objective=False` is the default; `True` fixes it near 0). But the logEI threshold is `Y_feas[:, 0].max()`, the best *observed* (noisy) value (`optuna/samplers/_gp/sampler.py`, `_get_acqf_and_best_params`), so it is not noisy EI in Letham et al.'s sense. It needs `torch` and `scipy` ("This sampler requires ``scipy`` and ``torch``"); the CPU wheel `torch 2.15.0+cpu` installed to 764 MB here. Torch's PyPI licence expression is Apache-2.0, BSD-2/3-Clause, MIT, BSL-1.0, ISC, Zlib and Apache-2.0 WITH LLVM-exception, all AGPL-compatible permissive licences.
- *BoTorch qNEI / qLogNEI.* Noisy EI with noisy constraints is Letham, Karrer, Ottoni and Bakshy (2019); its log form, `qLogNoisyExpectedImprovement`, is in BoTorch (0.18.1, MIT) after Ament et al. (2023). Through Optuna it is `optuna_integration.BoTorchSampler` (optuna-integration 5.1.0, MIT), whose module imports `qNoisyExpectedImprovement` and offers `qnei_candidates_func`; its default for one objective is `logei_candidates_func` (`_get_default_candidates_func`), so noisy EI must be chosen explicitly. Also torch-based; the class is marked experimental (`@experimental_class("2.4.0")`).
- *Cost.* Same replications per trial as today; the noise handling changes which settings are proposed, not the claim. *Claim.* A posterior mean at the returned setting, no correct-selection guarantee; a clean-up is still needed for a stated claim.

**(c) Averaging with an adaptive replication count (OCBA, racing).**
- *OCBA* (Chen, Lin, Yücesan and Chick 2000) spends a fixed extra budget where it most raises the posterior probability of correct selection. Cost fixed and known in advance; claim: an approximate probability of correct selection, no guarantee (Hong and Nelson, as quoted in the M5 note). No maintained Python OCBA package was found that we would want to depend on; the allocation is a short formula.
- *Racing* (F-Race, Birattari, Stützle, Paquete and Varrentrapp 2002) evaluates candidates replication by replication and drops those a Friedman test shows to be worse. Its reference tool, irace, is an R package, so it would be re-implemented. Claim: per-test significance, no overall indifference-zone guarantee. It replaces Optuna's sampler rather than adding to it, which breaks the ask-and-tell model of spec 2.

**(d) Other Optuna features.** Optuna 5.1.0's samplers are `TPESampler`, `GPSampler`, `CmaEsSampler`, `NSGAIISampler`, `NSGAIIISampler`, `QMCSampler`, `RandomSampler`, `GridSampler`, `BruteForceSampler`, `PartialFixedSampler` (`dir(optuna.samplers)`). Only `GPSampler` models observation noise. `CmaEsSampler`'s `restart_strategy` is "Deprecated in v4.4.0" and "automatically falls back to ``None``"; restarts move to OptunaHub. CMA-ES also needs the `cmaes` package (0.13.1, MIT) and suits continuous spaces; restarts address local optima, not noise. TPE has no noise option.

**Comparison.**

| Approach | Extra replications | Claim about the returned best | Library, licence |
|---|---|---|---|
| Today (TPE + top-3 confirmation) | 3 × `replications` per group (90 at defaults) | best confirmed mean of those tried; `separated` from the runner-up | Optuna, MIT |
| (a) Clean-up: screen + KN | random; in the trial 150 to 340 on average, up to 1375 | P ≥ 1 − α of selecting the best compared setting when it leads by δ or more | none (numpy, scipy, BSD-3) |
| (b) GPSampler / BoTorch qLogNEI | none beyond the search | none stated; better proposals | Optuna MIT / BoTorch MIT; torch (764 MB CPU) |
| (c) OCBA / racing | fixed budget / random | approximate PCS / per-test significance | none; irace is R |
| (d) CMA-ES restarts | none | none | `cmaes` MIT; restarts deprecated |

## Sources

All read 2026-12-03.
- Justin Boesel, Barry L. Nelson and Seong-Hee Kim (2003), "Using ranking and selection to 'clean up' after simulation optimization", *Operations Research* 51(5): 814–825, doi:10.1287/opre.51.5.814.16751, <https://pubsonline.informs.org/doi/10.1287/opre.51.5.814.16751> (abstract and bibliographic record; the method as summarised in `docs/research/spec-2-simulation-based-optimization.md`).
- Seong-Hee Kim and Barry L. Nelson (2001), "A fully sequential procedure for indifference-zone selection in simulation", *ACM TOMACS* 11(3): 251–273, doi:10.1145/502109.502111 (record at <https://cs.utexas.edu/~shivaram/readings/b2hd-KimNelson2001.html>). The KN constants in the trial (η, h² = 2η(n0 − 1)) follow the procedure as commonly stated; the paper's text was not re-read here.
- Barry L. Nelson, Julie Swann, David Goldsman and Wheyming Song (2001), "Simple procedures for selecting the best simulated system when the number of alternatives is large", *Operations Research* 49(6): 950–963: the screening step; cited, not re-read here.
- Chun-Hung Chen, Jianwu Lin, Enver Yücesan and Stephen E. Chick (2000), "Simulation budget allocation for further enhancing the efficiency of ordinal optimization", *Discrete Event Dynamic Systems* 10(3): 251–270, doi:10.1023/A:1008349927281.
- Benjamin Letham, Brian Karrer, Guilherme Ottoni and Eytan Bakshy (2019), "Constrained Bayesian optimization with noisy experiments", *Bayesian Analysis* 14(2): 495–519, doi:10.1214/18-BA1110, <https://arxiv.org/abs/1706.07094>.
- Sebastian Ament, Samuel Daulton, David Eriksson, Maximilian Balandat and Eytan Bakshy, "Unexpected improvements to expected improvement", <https://arxiv.org/abs/2310.20708>; BoTorch `botorch.acquisition.logei` source, <https://botorch.readthedocs.io/en/v0.18.1/_modules/botorch/acquisition/logei.html>.
- Mauro Birattari, Thomas Stützle, Luis Paquete and Klaus Varrentrapp (2002), "A racing algorithm for configuring metaheuristics", *GECCO 2002*, pp. 11–18, <https://cs.ubc.ca/labs/algorithms/Courses/CPSC536H-10/Materials/BirEtAl02.pdf> (bibliographic record only).
- PyPI JSON for optuna, optuna-integration, botorch, torch, cmaes (<https://pypi.org/pypi/{name}/json>): versions, upload dates and licences quoted above.
- Optuna 5.1.0 wheel as installed: `LICENSE`, `METADATA`, `optuna/samplers/_gp/sampler.py`, `optuna/_gp/acqf.py`, `optuna/_gp/prior.py`, `optuna/samplers/_cmaes.py`; optuna-integration 5.1.0 wheel: `optuna_integration/botorch/botorch.py`.
- Repository: `src/ithax/runs/search.py`; spec 2 "Simulation-based optimization" (lines 344–379); `docs/DECISIONS.md` 2026-11-14 (#85, M5-23); `docs/research/spec-2-simulation-based-optimization.md`, `spec-2-simulation-optimization-literature.md`.

## Decision

Decided for M18 by the judge (owner-delegated, 2026-12-03) on #300 and #301, recorded in
`docs/decisions/2026-12-03-ranking-and-selection-rule.md` and
`docs/decisions/2026-12-03-constrained-search-selection.md`. **This note does not change
spec 2**; M18 does, with a dated line. What it means for the noise-aware search:

- **The searcher stays TPE**; the noise handling is in the selection after the search,
  approach (a) without new libraries. When the model gives `search.indifference_zone` δ and
  the search has no constraints and 2 to 500 compared settings, KN runs on common random
  numbers over the settings the confirmation compares, on the fresh replication numbers #79
  defines (from `search.replications` onward). Otherwise today's top-three confirmation runs
  unchanged and the result says "No correct-selection guarantee" with its reason.
- **Claim.** "Compared N settings. If one of them is truly better than every other by at
  least δ <unit>, this method picks it at least <confidence>% of the time. This assumes
  replication results are roughly normal." Never "within δ of the best" or "optimal"; the
  label of #85 stays, since the guarantee covers only the settings compared.
- **Not built in M18:** OCBA (its allocation assumes independence and would change every
  existing search's confirmed numbers), Rinott and NSGS (Ithax always samples on common random
  numbers, so their rows were unreachable), `GPSampler` or BoTorch qLogNEI (torch, 764 MB on
  the CPU wheel, and no stated claim), a replication cap as a new setting (KN cut short by a
  time limit, cancel or cap falls back to the no-guarantee wording).
- The proposal this note first made (a Boesel–Nelson–Kim screen before KN, a new replication
  cap, and the "within δ" claim) is superseded by those records.

## Tested

Script `docs/research/spec-2-trials/noise/trial_noise.py`, output in `out_tpe.txt` and `out_gp.txt` beside it; Python 3.13.18, optuna 5.1.0, torch 2.15.0+cpu, scipy 1.18.1, numpy 2.5.5, in a scratch `uv venv`. Case: minimise f(x) = (x − 3)² + N(0, 2²) per replication, x integer 0..10, baseline x = 8 enqueued first, 8 distinct settings (so the sampled path, as in Ithax when combinations exceed `budget`), repeats not re-run, R replications per trial, 200 seeds. Selection after the search: *naive* (best search mean), *top3* (today: top 3 re-run with 30 fresh replications), *ocba* (96 fresh replications by OCBA over all tried), *bnk* (screening α0 = 0.025, then KN α1 = 0.025, δ = 0.5, first stage 10 fresh). Noise is independent between settings (no common random numbers), so KN's costs are pessimistic for Ithax.

```
tpe R=3 budget=8 seeds=200: optimum x=3 tried in 78% of searches; search reps 24
  naive  returned x=3   60%  mean true regret 0.450  extra reps mean    0.0 median    0.0 max 0
  top3   returned x=3   76%  mean true regret 0.250  extra reps mean   90.0 median   90.0 max 90
  ocba   returned x=3   66%  mean true regret 0.360  extra reps mean   96.0 median   96.0 max 96
  bnk    returned x=3   78%  mean true regret 0.230  extra reps mean  339.7 median  299.0 max 1375
tpe R=10 budget=8 seeds=200: optimum x=3 tried in 80% of searches; search reps 80
  naive  returned x=3   64%  mean true regret 0.375  extra reps mean    0.0 median    0.0 max 0
  top3   returned x=3   80%  mean true regret 0.215  extra reps mean   90.0 median   90.0 max 90
  ocba   returned x=3   67%  mean true regret 0.345  extra reps mean   96.0 median   96.0 max 96
  bnk    returned x=3   80%  mean true regret 0.215  extra reps mean  189.9 median  153.0 max 1194
gp R=3 budget=8 seeds=200: optimum x=3 tried in 100% of searches; search reps 24
  naive  returned x=3   63%  mean true regret 0.370  extra reps mean    0.0 median    0.0 max 0
  top3   returned x=3   94%  mean true regret 0.060  extra reps mean   90.0 median   90.0 max 90
  ocba   returned x=3   83%  mean true regret 0.170  extra reps mean   94.6 median   96.0 max 96
  bnk    returned x=3  100%  mean true regret 0.000  extra reps mean  343.0 median  321.0 max 804
gp R=10 budget=8 seeds=200: optimum x=3 tried in 100% of searches; search reps 80
  naive  returned x=3   76%  mean true regret 0.240  extra reps mean    0.0 median    0.0 max 0
  top3   returned x=3   98%  mean true regret 0.020  extra reps mean   90.0 median   90.0 max 90
  ocba   returned x=3   80%  mean true regret 0.205  extra reps mean   94.1 median   94.0 max 96
  bnk    returned x=3  100%  mean true regret 0.005  extra reps mean  232.5 median  213.5 max 644
```

(`bnk` R=10 under GP: "100%" is rounded; regret 0.005 is one seed in 200 returning a neighbour.) Readings: the naive best-of-N is wrong in a third or more of searches. With TPE, today's top-3 confirmation and the KN clean-up both return the optimum whenever TPE tried it; what is left is the search not visiting it (20 to 22%), which no selection step fixes. With GPSampler the optimum was always tried, and KN closed the remaining gap at about 2.5 to 4 times the confirmation's cost, with a long tail (max 1375). OCBA with an equal budget did worse than top-3. The 200 GPSampler searches of 8 trials took about 200 s per R value (6 min 53 s for both, `time`, `OMP_NUM_THREADS=1`; without it the first attempt stalled past 600 s). Not tested: common random numbers, constraints (Batur and Kim), BoTorch qLogNEI, CMA-ES, larger or multi-dimensional spaces, and the Ithax search code itself.
