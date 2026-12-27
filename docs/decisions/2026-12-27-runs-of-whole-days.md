# A run covers whole days, and says so when it does not

## Status

Accepted, 2026-12-27 (#823, M21c).

## Context

- A new project ran for 8 h from midnight. With a shift from 8:00 to 16:00 added, nobody was ever
  at work in it; with one from 6:00, a quarter of the shift was.
- A run of 30 h counts the first six hours of the day twice, so an average over it is of no day.

## Decision

- A new project's experiment runs for 24 h. Saved projects keep the length they have.
- W214 warns of an experiment whose observed time, its `length` less its `warmup`, is not whole
  periods of each schedule and each `arrival_rate`, and gives the next length that is.
- It stays silent where leaving out some hours changes nothing: the schedule or the rate is level
  all the time, or each shift or piece with a level above 0 is covered whole and as often as the
  others. A clinic that runs from 0 h to the end of its one shift gives no warning.
- It is a warning. A run of one morning can be just what is asked, as in the benchmark
  `arrival_rate_noon`, and two benchmarks keep their lengths because their numbers are published.
- With two different periods the length covers both, unless that would be over a year; then it
  covers the one named.
- The interface shows and takes the times of shifts and arrival pieces as times of day. The model
  file keeps times from the start of the run, so nothing in the format changes.

## Consequences

- The coffee shop and every template load without the warning.
- `create_model` and `set_experiment` of the assistant tools make experiments of 24 h.

## Dependencies added

None.
