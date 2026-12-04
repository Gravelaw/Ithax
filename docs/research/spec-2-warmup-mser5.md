# Spec 2 research: the warm-up check against MSER-5 on the templates (M3-2)

## Question

E1 kept the warm-up check (W210, spec 2 "Statistic definitions") for 0.x and asked for a
Phase 2 comparison with MSER-5 on the templates (M3-2, #120). On the templates as they ship,
and with their warm-up removed, which rule flags a warm-up that is too short, and which
raises alarms where the warm-up is long enough?

## Finding

Run on 2026-12-03 with `docs/research/spec-2-trials/mser5/trial_mser5.py` (output beside it,
`output.txt`), Python 3.13.18 in the project's locked environment.

- **What ran.** Each template whose experiment is a plain simulation: six of the ten
  (`clinic_patient_flow`, `coffee_shop`, `inventory_reorder_point`, `machine_breakdowns`,
  `three_machine_line`, `warehouse_pick_pack`). `how_many_machines` is a search, which the
  check does not cover; the other three are optimization models. Each ran with its own seed,
  30 replications, length and warm-up, through the experiment manager, and again with the
  warm-up set to 0 s. Each run gave 27 series (scenario and metric) to judge.
- **The check as built.** The paired-halves test of `ithax.runs.warmup` on the observed period:
  W210 when the mean change between the halves exceeds both its 99% half-width and 5% of the
  mean.
- **MSER-5 as applied.** The whole series from time 0, averaged over the replications (the
  form Hoad, Robinson and Davies found to work best), in batch means of 5 samples; the
  truncation d* minimises the marginal standard error over the first half of the batches.
  MSER-5 flags a series when its truncation time is later than the configured warm-up.
- **Counts** (the `awk` tally over `output.txt`):

  | Warm-up | Series | W210 fired | MSER-5 cut after the warm-up |
  | --- | --- | --- | --- |
  | as each template sets it | 27 | 0 | 4 |
  | set to 0 s | 27 | 0 | 17 |

- **With the templates' warm-up.** The check is silent everywhere, as the template tests
  already require. MSER-5 cuts later than the warm-up on 4 series: `coffee_shop` `model.wip`
  and `till.queue_length` (37,800 s against 36,000 s, one sample interval later), and
  `machine_breakdowns` `machine.queue_length` and `model.wip` (54,000 s against 36,000 s).
  Every template reproduces its theory values with these warm-ups (`pytest -m template`), so
  these 4 are false alarms or within MSER-5's known habit of returning a small non-zero d on
  a stationary series (spec 2 output-analysis note).
- **With no warm-up.** The check stays silent on all 27, though the start-up from an empty
  system is in the observed period: the largest changes it saw were 40%
  (`three_machine_line` `cut.queue_length`) and 18% (`model.wip`), not significant at 99%
  across 30 replications. The transient lasts about 5% to 20% of each run, so half-means
  dilute it. MSER-5 flags 17 of 27, including every queue-length and work-in-progress series
  of the clinic, the line and the breakdowns model. It does not flag `warehouse_pick_pack`,
  whose series start near steady state (d* = 0 on all five), nor most utilisations.
- **What each answers.** The check answers "did the mean still move during the observed
  period?" with a controlled false-alarm rate, and it says nothing about how long the
  warm-up should be. MSER-5 proposes a warm-up length, with no significance level; its
  verdict depends on the sample interval (one batch is 5 samples).

## Sources

- White, K. P. (1997). An effective truncation heuristic for bias reduction in simulation
  output. *Simulation* 69(6), 323–334.
- White, K. P., Cobb, M. J. and Spratt, S. C. (2000). A comparison of five steady-state
  truncation heuristics for simulation. *Proceedings of the 2000 Winter Simulation
  Conference*, 755–760.
- Franklin, W. W. and White, K. P. (2008). Stationarity tests and MSER-5: exploring the
  intuition behind mean-squared-error-reduction in detecting and correcting initialization
  bias. *Proceedings of the 2008 Winter Simulation Conference*, 541–546.
- Hoad, K., Robinson, S. and Davies, R. (2008). Automating warm-up length estimation.
  *Proceedings of the 2008 Winter Simulation Conference*, 532–540.
- `docs/research/spec-2-output-analysis.md` (AKS-129), which chose the paired-halves check and
  summarised the same papers; this note does not re-read them.
- `src/ithax/runs/warmup.py` and `docs/research/spec-2-trials/mser5/`, read and run
  2026-12-03.

## Decision

The warm-up check stays for 0.x (E1, M3-2); a replacement needs an owner decision (guide
M18). This note's proposal for M18, which does not change spec 2 now:

- Keep W210 as the warning: on the templates it gave no false alarm.
- Its weakness is sensitivity, not false alarms: with no warm-up at all it stayed silent on
  every template. Add MSER-5 beside it as a **suggested warm-up** in the results (a number,
  not a warning), computed on the averaged series as here, and say in the hint of W210 what
  MSER-5 suggests. Both are closed-form calculators (rule 7).
- If the owner wants MSER-5 to warn, it needs its own threshold (for example, a cut more than
  one batch after the warm-up) and an owner decision, since it changes a user-visible answer.

M18 (#345) recorded this comparison and kept W210 unchanged, without adding MSER-5:
`docs/decisions/2026-12-04-warmup-check-stays.md`.

## Tested

- The trial script above, both passes, exit 0; counts from `output.txt`.
- Not tested: MSER-5 on single replications; batch sizes other than 5; the search template
  (`how_many_machines`), whose candidate runs the check skips; a model whose transient lasts
  longer than half its run (MSER-5 would report "too short", which no series here did).
