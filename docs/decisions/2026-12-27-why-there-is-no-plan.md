# Why there is no plan

## Status

Accepted (a reading, #826, M21c); the owner may change it.

## Context

Issue #826 asks for the conflicting limits of a linear plan, and for "the smallest change that makes it possible" of a whole-number plan, which HiGHS gives no valid set for.
It names HiGHS's `getIis` for the first.
It leaves open how changes of unlike limits are compared, and what happens in a large model.
On HiGHS 1.16, `getIis` on 3,000 limits and 3,000 decisions took over a minute, cannot be stopped, and with `iis_strategy` 2 alone returned 2,863 limits; 100 limits on 400 decisions, every number filled in, kept it for minutes.
A run past its time limit fails, and its answer, found within a second, is lost.

## Decision

- The smallest change is the least sum of changes, each as a share of its limit's number, since hours and kilograms cannot be added.
  Only limits are changed: a bound of 0 on what is made is seldom a choice.
- A linear plan gets that change as well as its conflict, since it says what to do.
- The conflict starts from the limits that have a price in that same solve, which prove that there is no plan.
  `getIis` is not used: each limit is left out in turn, and stays out when HiGHS still finds no plan, so that the time and a cancel hold.
  Of more than 100 limits nothing is named: a longer list tells a reader nothing.
- A conflict is named only once a separate solve of those limits alone has found no plan.
- The reasons take at most 10 seconds, within the run's own time.

## Consequences

A large linear plan can have a change and no conflict.
Another change may suit the reader better, which the screen says.
A nonlinear plan, on SCIP, still says only that no plan keeps every limit.

## Dependencies added

None.
