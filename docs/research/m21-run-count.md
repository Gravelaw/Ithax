# The run count, an estimated time and a search hint before a run

M21, #111 (owner decision B6, 2026-11-13; M9-71). Researched on 2026-12-17.

## Question

Before a run, the Experiment screen is to show the run count (scenarios × replications), an
estimated time, and past a threshold a suggestion to use a `search` (B6). B6 asks how
AnyLogic, Simio, FlexSim and open frameworks handle large experiments. What do they show
before a run, how do they estimate time, do they warn or cap, and how do they choose how
many runs go at once?

## Finding

Several official pages could not be read: the AnyLogic help returned 403, the Arena pages
404, and the JaamSim manual 503. Points taken from a search result's text, not from the
page itself, are marked *(snippet, unverified)*.

- **AnyLogic (parameter variation, optimization).**
  - The user sets the number of runs in Freeform mode, or a minimum, maximum and step per
    parameter in Range mode. No total of grid × replications before the run was found
    *(snippet, unverified)*.
  - It runs iterations in parallel on the cores it detects. A preference, "Number of
    processors for parallel execution", lowers the number of processors, to 1 for
    reproducible results *(snippet, unverified)*.
  - No time estimate, cap or suggestion was found.
- **Simio.**
  - No pre-run count, estimate, cap or parallelism setting was found in readable material.
  - Its textbook makes the argument by hand: 9 × 9 × 9 × 5 × 14 = 51,030 legal scenarios,
    about 1.7 s per replication and about 120 replications each gives "some 120 days". It
    then turns to OptQuest, whose work is bounded by "Max Replications", or the KN add-in's
    "Replication Limit".
- **FlexSim.**
  - For range-based jobs only, the Experimenter shows "Total Tasks" (scenarios ×
    replications) before the run.
  - It shows no time estimate before the run, only a job status chart during it.
  - It has no size warning. The Optimizer is bounded by "Max Iterations" and "Wall Time".
  - "Max Cores" sets the parallel runs, 0 meaning all cores.
- **Arena.**
  - Since 16.1 it spreads replications over the logical processors *(snippet, unverified)*.
  - Nothing else was found.
- **ema_workbench (Python, open source).**
  - It logs the total before running: "performing 1000 scenarios * 10 policies * 1
    model(s) = 10000 experiments".
  - It shows no estimate before the run, only an ETA during it.
  - It has no cap; optimization is a separate method.
  - Its processes default to the core count; a request above it is clamped with a warning.

**Common practice.**
- A pre-run total in the form "A × B = total" is the precedent (FlexSim, ema_workbench).
- No tool found estimates the time before the run. Simio's textbook does it by hand, from
  a measured time per replication, to argue for a search.
- No tool warns past a size. Optimizers are bounded instead, by time, iterations or
  replications.
- Parallel runs default to all cores, and the user can lower it. An estimate has to divide
  by the workers actually used.

## Sources

- AnyLogic help: https://anylogic.help/anylogic/experiments/parameter-variation.html and
  https://anylogic.help/anylogic/stochastic/reproducible.html (403; search-result text).
- Simio textbook, "Advanced Modeling": https://textbook.simio.com/SASMAA7/ch-advanced-modeling.html
- FlexSim Experimenter:
  https://help.autodesk.com/view/FLEXSIMIN/2027/ENU/?guid=FlexSim_User_Manual_reference_tools_experimenter_html
- Arena: https://info.arenasimulation.com/blog/tips-for-improving-arena-model-runtime-speeds
  (404; search-result text).
- ema_workbench: https://emaworkbench.readthedocs.io/en/latest/indepth_tutorial/general-introduction.html,
  `em_framework/evaluators.py` and `em_framework/futures_multiprocessing.py` in
  github.com/quaquel/EMAworkbench.

## Decision

The Experiment screen shows, for the experiment chosen, before a run:

- **The run count, in the precedent's form.** "2 scenarios × 30 repeat runs = 60 runs, up
  to 8 at a time". "Up to N at a time" is the smaller of `GET /v1/system`'s `workers` (the
  tier's cores, at most the machine's) and the runs, as the service runs them. For a
  `remote` target it is the host's cores, when the last run there recorded them (#749). With no scenarios it is one.
- **For a search, its plan, not a forecast** (four reviews of PR #635;
  `docs/decisions/2026-12-17-the-run-count-is-the-plan.md`). A search is adaptive, so the
  screen shows "Planned: N runs", the plan of `ithax.runs.search.planned_replications`
  (which the progress bar also uses) for each scenario searched:
  - "N combinations of the parameters searched": the product of each integer parameter's
    `max − min + 1`, or "a continuous range" when one is not whole.
  - The search stage: every combination when they number at most `budget`, otherwise
    `budget` candidates, × the search's repeat runs (at most 5 a stage in a sketch).
  - KN's first stage, every candidate again × the search's repeat runs, when KN applies (an
    indifference zone, no constraints, 2 to 500 candidates, not a sketch).
  - The first confirmation × the experiment's repeat runs: the baseline and the best 3, the
    baseline and KN's choice, or the baseline and up to 20 of a front, which is said "Up to
    N runs" since no run passes it.
  - One sentence names each way a search's runs can depart from its plan, as the service
    decides them (`PlannedRuns.departures`): KN's later rounds (up to 1,000 repeat runs a
    setting), KN confirming the baseline alone, KN running when 500 settings or fewer are
    left to compare though more were planned, further confirmation groups of 3, Optuna
    stopping when settings repeat, settings with no value for the objective not run again,
    and, with constraints, settings breaking one not confirmed.
  - `tests/fixtures/run_counts.json` records the service's plan and runs, by stage, for the
    reviewers' cases: the screen's plan must equal the service's, and each stage whose runs
    differ must be named by a caveat.
- **An estimate, from this project's own pace, as Simio's textbook argues.**
  - It comes from the last finished run of the same experiment that was not a search (its
    summary has neither `search` nor `searches`), among its 10 newest where the
    next one goes (the same target and, for `remote`, the same host), run at the same length and
    warm-up, which its summary records.
  - Since #739 that run's manifest says when its replications ran, so its start and end are
    taken once, and only the time of a replication is scaled, by the rounds the runs asked
    for take on the workers, or on the remote host's cores; a search takes a start for each candidate (spec 3 "Experiment").
    A run from before gives its duration × min(workers, its runs) ÷ its runs (its scenarios ×
    replications, read from its summary), × the runs ÷ min(workers, the runs).
  - It is said "About 4 min, at the pace of the last run", "for the planned runs" for a
    search, "Up to about" for a front.
  - With no such run it says "Run once to see how long a run takes here", not a guess;
    when the run recorded another length or warm-up, it says that they changed.
- **A search hint past the threshold B6 proposed.** When no search is set and the estimate
  is over the run time limit (`run_time_limit_s`), or there are more than 20 scenarios, it
  says so. For example: "That is more than the run time limit of 10 min: a search finds the
  best setting with fewer runs." No cap, as B6 says.

## Tested

- The arithmetic (count, combinations, estimate, threshold) is unit-tested against
  hand-worked cases.
- The screen is component-tested with a finished run and without one.

## The estimate against real runs (#652 and #739, 2026-12-24)

`python scripts/run_estimates.py --write` ran the nine templates that have an experiment
through the local target at 2, 5, 30 and 100 replications, three times each, on 4 workers (a
4-core cloud container, Python 3.13.18, other work on it light). It took the times from each run's
manifest, as the screen does, and made the estimate for every pair of counts. The drug infusion
model is deterministic, so it ran at its one replication. The table is the smallest and largest
estimate ÷ real time over the templates and repeats; above 1 the screen says too long. The three
optimization templates have no experiment, so no estimate.

| Last run | for 2 | for 5 | for 30 | for 100 |
|---|---|---|---|---|
| 2 runs | 0.84 to 1.19 | 0.64 to 1.18 | 0.67 to 1.56 | 0.75 to 1.75 |
| 5 runs | 0.90 to 1.50 | 0.65 to 1.54 | 0.65 to 1.70 | 0.86 to 1.72 |
| 30 runs | 0.88 to 1.47 | 0.63 to 1.39 | 0.65 to 1.54 | 0.80 to 1.56 |
| 100 runs | 0.91 to 1.56 | 0.64 to 1.38 | 0.65 to 1.28 | 0.86 to 1.17 |

The deterministic model again: 0.70 to 1.43. The machine-count search's planned runs (5
candidates × 10, then 4 × 30) from a plain run of 30: 1.14 to 1.32.

- **The error band.** Every pair is within a factor of two, and the widest are about as wide as
  the same count again (0.65 to 1.54), which is the spread of the runs themselves on this machine.
- **What it was.** The estimate scaled the whole of the last run, its start of about 2 s
  included (#652's measurement, on other runs of the same templates):

| Last run | for 2 | for 5 | for 30 | for 100 |
|---|---|---|---|---|
| 2 runs | 0.75 to 1.34 | 0.62 to 1.52 | 0.62 to 7.22 | 0.72 to 16.12 |
| 5 runs | 0.66 to 1.61 | 0.73 to 1.38 | 0.92 to 6.93 | 1.06 to 17.57 |
| 30 runs | 0.14 to 1.60 | 0.14 to 1.09 | 0.68 to 1.48 | 0.88 to 2.82 |
| 100 runs | 0.06 to 1.38 | 0.06 to 0.94 | 0.35 to 1.14 | 0.79 to 1.26 |

- **What changed it (#739).** A run records when its replications started and ended and how many
  ran at once (`docs/decisions/2026-12-24-a-run-s-start-is-timed-apart.md`). A first reading
  divided the replications' time evenly over the workers, and 5 to 100 was 0.94 to 2.38: five
  runs on 4 workers take two rounds, not 1.25. Counting whole rounds, on the same recorded
  times, gives the table above.
- **A run from before #739** has no such times and is still estimated as in the second table.

`tests/fixtures/run_estimates.json` holds the times and bands, and
`ui/src/experiment/runEstimates.test.ts` holds the screen's own functions to the bands on those
times, and every band to a factor of two, whatever the speed of the machine. The performance
check `tests/perf/test_run_estimates.py` runs one template and holds the ratio, which is of two
times on one machine, to the recorded band.
