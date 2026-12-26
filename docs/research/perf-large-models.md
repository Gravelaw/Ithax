# Performance of large models in the interface (#696, #752)

Measured 2026-12-25, M23i, on a 4-core cloud container that two other jobs shared (Python
3.13.18, Chromium 159, 1,280 × 800). **Status: measured; the low tier is the owner's to confirm.**

## Question

- A plan with 100 warehouses and 1,000 customers (OR-Library capa, 100,100 decisions) was slow to
  save and to read: 3.9 s for one field and 7.2 s for Results
  (`docs/research/spec-3-journeys-complex-data.md`, "The large network").
- A model of 9,001 parameters took 32 s to show its 5,873 problems. The Parameters panel was
  suspected, not profiled.

Where does the time go, and what is the least that brings each step under a budget?

## Finding

**The parameters were the interface's, the plan was the service's.**

| Step | Before | After |
|---|---|---|
| Parameters: open, until checked | 28.6 to 31.4 s | 0.57 to 0.82 s |
| Parameters: one field to "Saved" | 26.2 to 34.2 s | 1.01 to 1.06 s |
| Parameters: one field until checked | 39.2 to 47.9 s | 1.53 to 1.60 s |
| Plan: open, until checked | 1.30 to 1.36 s | 0.96 to 1.04 s |
| Plan: one field to "Saved" | 1.35 to 1.52 s | 0.81 to 0.87 s |
| Plan: one field until checked | 2.99 to 3.06 s | 1.35 to 1.42 s |
| Plan: open Results from Home | 3.83 to 3.88 s | 2.43 to 2.85 s |

Each is the range of a few runs of one script, without a profiler. "Before" is the branch without
this change; Results already read a page at a time there (#693), which is why it is not 7.2 s.
"Until checked" holds the half second the Canvas waits after an edit before it validates.

### Stage by stage

In ms, ranges over the same runs. Service is the wait from the request to its first byte; script
(React's work among it), style and layout are the page's own counters (`Performance.getMetrics`).
Paint was not measured apart: it is in the page's task time, with everything else.

| Stage | Before | After |
|---|---|---|
| Parameters, open: script | 21,424 to 24,657 | 148 to 168 |
| Parameters, open: style | 1,667 to 1,954 | 14 to 17 |
| Parameters, open: layout | 2,777 to 2,799 | 16 to 19 |
| Parameters, open: all the page's tasks | 28,390 to 31,306 | 249 to 336 |
| Plan, open: service, the model | about 185 | about 200 |
| Plan, open: service, the check | 943 to 1,011 | 626 to 684 |
| Plan, one field: service, the edit | 1,291 to 1,470 | 767 to 814 |
| Plan, one field: service, the check | 1,010 to 1,218 | 21 to 29 |
| Plan, Results: service, the summary | 3,135 to 3,145 | 1,795 to 2,229 |
| Plan, Results: script | 203 to 220 | 259 to 283 |

Of the plan, opening and editing cost the page 22 to 37 ms of script, 1 to 6 of style and 1 to 12
of layout, and Results 3 and 8 to 20 of the last two: none is worth work. The transfer of the
model's body (2.43 MB) took 3 to 9 ms. Parsing was not timed apart: it is in the script and tasks.

The service alone, best of five requests: the plan's edit 1.21 s before and about 0.8 s after, its
check 1.04 s and about 0.66 s, or 0.06 s straight after a save; the parameters' edit 1.16 s and
about 0.94 to 1.03 s, their check 0.43 s and 0.40 s, or 0.015 s after a save.

### What took the time

1. **Each parameter was compared with every problem** in each drawing: 9,001 × 5,873 text
   comparisons, about 12 s of a 26 s opening and 47 s of a 55 s edit (under the CPU profiler). The
   blocks did the same, for the drawing and for the Blocks table.
2. **Every row was drawn:** 229,374 page elements, most of the other 14 s; now 1,176.
3. **The service loaded the plan twice for one edit:** once for the edit's answer and again for the
   check half a second later. One load took about 0.89 s of each request.
4. **Expanding the plan** was about two thirds of one load (2.05 of 3.1 s under `cProfile`): a
   dictionary of set to member was built for each amount in each limit and in the goal.
5. **Copying and walking the file:** `copy.deepcopy` of 100,000 costs to apply one edit, and
   walks that put every number on a stack to find that it is no object.
6. **Results** waits for the run's model to be built again for its findings, while the project's
   own model is loaded and checked beside it. Python runs the two in turn, so each waits for the
   other: the summary alone takes 0.67 to 0.81 s.

## Decision

- The side panel and the problems list draw a page of 25, as Results' tables do, and the issues
  are sorted by parameter and by block once. `docs/decisions/2026-12-25-large-models.md`.
- The service keeps the model it has just saved as loaded, for the one check that follows.
- `expand` works out where each set's member stands once a term. The copy shares numbers and text;
  the walks put only objects and arrays on their stacks.
- One load of the plan is now about 0.41 to 0.51 s, from 0.89 s.

| Budget (spec 3 "Performance targets") | Largest, in two runs of the check | Budget |
|---|---|---|
| Open the plan, checked | 1.32 s | 3 s |
| Save one field | 1.13 s | 3 s |
| Open Results | 2.53 s | 5 s |
| Open the 9,001 parameters with their problems | 0.94 s | 2 s |

Each budget is about twice what was measured here or more, for a laptop of the low tier (4 cores,
8 GB) with slower cores. The nightly run finds a slowdown long before that: it compares each time
with its last seven nights.

## A large run (2026-12-26, #813)

1,000 servers in lines, 30 replications of 24 h, on the same 4 cores: 12 million over-time rows. The
run took 20 s from its creation to its results, and its processes held 860 MiB at most, together.
Before, it ended at the 4 GiB limit after its last replication. The budget is 60 s and 1,500 MiB
(`tests/perf/test_large_runs.py`).

## Left

- Results opened first in a session is slowed by the check of the project's model (point 6).
- An edit of the 9,001 parameters takes the service 1 s: `jsonschema` reads the file three times.
- A flat plan of thousands of decisions still draws a row, or a column, for each. None was measured.

## Tested

`taskset -c 0-3 pytest -m perf tests/perf/test_large_models.py` (`ui/perf/large.perf.ts`): the
budgets, the largest of three, and at most 3,000 page elements a screen (233 for the plan, 328 for
Results, 1,176 for the parameters). Its plan has the shape and size of OR-Library's with costs
from a formula, so that it solves in seconds and no data file is added.
