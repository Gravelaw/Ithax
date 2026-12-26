# Percentiles, and the items left inside

## Status

Reading, 2026-12-26, M21a (#819).

## Context

Results gave averages only, so "95% of patients seen in 4 h" had no answer, and an overloaded day in
which 96 arrive and 47 leave did not mention the 49 left inside. The adversarial council (ASIM-3)
found three kinds of overloaded model whose average wait depends on the run's length, with no word
of it.

## Decision

- Each wait and time in the system gets `.p50`, `.p90`, `.p95` and `.max` beside `.mean`, worked out
  in each replication and averaged across them like any metric, so that each has a likely range.
- A percentile is read between the two nearest observations (linear; type 7 of Hyndman and Fan,
  1996), which is what spreadsheets and NumPy give.
- A block keeps 65,536 observations as they are. Beyond that it counts them in classes 0.1% wide,
  so a percentile of a longer run is within 0.05% and memory stays bounded.
- `model.wip.start` and `model.wip.end` are the items inside as the observed period begins and ends.
- The finding `unfinished` fires at 5% of the items that were inside as the observed period began or
  created in it, and only for more items than the servers had in service on average and the batches
  collect, which a line that keeps up holds too. It says "still growing" where the number grew by
  more than that, by the lower end of its likely range, and ended above its average by a quarter of
  the growth. Where a shift or an arrival table makes the load come and go, a run may end while the
  day's queue is long: it says so only where the number grew by more than arrive in a period, or
  beside `unstable`, which does not see every overload (rework, blocking). An even growth ends above
  it by half, and one that levelled off early by little. The stored averages are kept.
- A target is a setting of the block (`wait_target`, `time_target`; format 0.23) and not of the
  experiment, so that each station and each option can have its own and a parameter can set it. A time
  that is over it only by the rounding of the clock meets it. Its share is reported only where there
  is one, and a limit that names it otherwise is E174.
- The largest wait depends on how many items there are, so it is a description of the runs, not an
  estimate of a limit. It is shown with its likely range all the same.

## Consequences

- Four more rows for each wait and time, in the summary and in the replications table.
- A batch of batches counts by its `size` in batches, not in the items inside them, so a line with
  trays on pallets may be told that its number still grows while a pallet fills.
- Reopened by a wish for another percentile, or for the 5% as a setting.

## Dependencies added

None.
