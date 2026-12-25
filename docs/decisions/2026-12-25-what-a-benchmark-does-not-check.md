# What a benchmark does not check, and checks that need no known answer

## Status

Accepted, 2026-12-25, M23f (#846). Readings (reversible).

## Context

The wrong waits of #786 and the wrong plans of #787 passed every benchmark. `failure_per_unit`
checked availability only, and no plan was held against its own limits. The council asks for a known
wait or throughput for each pair of features that share capacity, a check of each engine's answer
against its own model, and benchmarks that say what they leave out.

## Decision

- One benchmark, `shared_capacity`, holds six lines, one for each pair of failure, shift, pool and
  blocking. Times are constant, so each wait is worked by hand and must match to four figures. The
  code before #786 fails its two lines with a failure beside a shift or blocking.
- Its lines with a failure load with W203, which is what they are about; every other benchmark still
  loads with no issue.
- `tests/benchmarks/test_own_model.py` names one check for each installed engine and fails for an
  engine without one. HiGHS and SCIP: the plan of every plan benchmark meets its bounds and limits.
  PySD: no W212 in any case. Mesa: the peak of `sir_agents_fast` moves by less than its tolerance,
  3%, at half the step. SimPy has no step and no limits, so its check is Little's law on
  `shared_capacity`: the queue's mean length times the run is the sum of the waits.
- What a benchmark does not check is one sentence in `benchmarks/not_checked.json`, not a new key of
  `expected.json`, whose rows are each one number to compare.

## Consequences

- Three features at once, and random times beside a shared capacity, have no known answer here.
- A new feature that shares capacity needs a line for each of the four.

## Dependencies added

None.
