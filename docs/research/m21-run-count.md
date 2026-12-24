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
  tier's cores, at most the machine's) and the runs, as the service runs them. With no scenarios it is one.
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
    summary has neither `search` nor `searches`), among its 10 newest, run at the same
    length and warm-up, which its summary records. Its time per run is its duration ×
    min(workers, its runs) ÷ its runs (its scenarios × replications, read from its summary).
  - The estimate is that time × the runs ÷ min(workers, the runs), said "About 4 min, at
    the pace of the last run", "for the planned runs" for a search, "Up to about" for a
    front.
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

## The estimate against real runs (#652, 2026-12-24)

`python scripts/run_estimates.py --write` ran the nine templates that have an experiment
through the local target at 2, 5, 30 and 100 replications, three times each, on 4 workers (a
4-core cloud container, Python 3.13.18, other work on it light). It took the times from each run's
manifest, as the screen does, and made the estimate for every pair of counts. The drug infusion
model is deterministic, so it ran at its one replication. The table is the smallest and largest
estimate ÷ real time over the templates and repeats; above 1 the screen says too long. The three
optimization templates have no experiment, so no estimate.

| Last run | for 2 | for 5 | for 30 | for 100 |
|---|---|---|---|---|
| 2 runs | 0.75 to 1.34 | 0.62 to 1.52 | 0.62 to 7.22 | 0.72 to 16.12 |
| 5 runs | 0.66 to 1.61 | 0.73 to 1.38 | 0.92 to 6.93 | 1.06 to 17.57 |
| 30 runs | 0.14 to 1.60 | 0.14 to 1.09 | 0.68 to 1.48 | 0.88 to 2.82 |
| 100 runs | 0.06 to 1.38 | 0.06 to 0.94 | 0.35 to 1.14 | 0.79 to 1.26 |

The deterministic model again: 0.79 to 1.27. The machine-count search's 170 planned runs from a
plain run of 30: 0.76 to 1.00.

- **The error band.** For the same count the estimate is within 0.68 to 1.48 of the real time,
  the spread of the runs themselves. From the default 30 to 100 it is 0.88 to 2.82.
- **Where it is wrong.** Starting a run takes about 2 s (its processes and their imports), and the
  estimate scales that with the replications. The process templates' replications are short, so
  after a run of 5 the estimate for 100 is up to 17.6 times the real time (inventory reorder
  point: 58.2 s said, 3.3 s taken), and after a run of 100 the estimate for 2 is as low as 0.06.
  The epidemic model, whose replications take longer than its start, stays within 0.62 to 1.61.
- **Not fixed here.** One run's time cannot be split into its start and its replications, and the
  agent engine does not run replications at once, so a fix needs a new field in the run's
  summary: #739.

`tests/fixtures/run_estimates.json` holds the times and bands, and
`ui/src/experiment/runEstimates.test.ts` holds the screen's own functions to the bands on those
times, whatever the speed of the machine. The performance check
`tests/perf/test_run_estimates.py` runs one template and holds the ratio, which is of two times
on one machine, to the recorded band.
