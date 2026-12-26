# "Cannot keep up" needs unfinished work, and lost items get a finding

## Status

Accepted, 2026-12-26, M23f. Reading (reversible), from the adversarial council of 2026-12-26 (ASIM-2, ASIM-4; #1022).

## Context

`unstable` repeated the check made before a run. It said "the queue will keep growing" after 20 of 20 orders were
done, and after 60 of 60 jobs of 10 h were done in overtime. A model that lost 53% of its customers got only
"bottleneck", with an average wait of the few who were served.

## Decision

- **`unstable` also needs the run to agree:** more items created, and neither finished nor lost, than the station has
  units. At a true load of 1.2 the council's run had 991 left of 5,983; at 0.9 it had 5. A growing queue passes
  within the first items, and a job still in service at the end does not count. The items are those of the blocks
  connected with the station, so another line's work says nothing about it.
- **A station behind a slower one gets only what that one can serve,** and more items than it has units must have
  waited at it. How busy it was does not tell: three equal stations in a line are all busy, and only the first has a
  queue; and a station whose work arrives an hour late has idle time and a queue that grows. The share of time, from
  95%, is asked only behind a server whose pace is not known: one that shares its pool, learns, or takes its times from
  data. A load of just the capacity, as behind an equal station, is not above it.
- **A source that has created its `max_items` counts as a rate of 0** at the run's end: the queue it left is emptying.
- **The new rule `lost_items`** fires from 5% of the items created, before `bottleneck`, so it is the headline of a run
  with one option. Below that the counts are in the key numbers. A sixth setting for the 5% would change the settings'
  format for a number nobody has asked to change.
- **With `batch`, `unbatch` or `assemble`** items in and out cannot be compared: `unstable` stays as it was, and
  `lost_items` is silent.
- W201 before a run is unchanged: it is about the model, and says so before there is a result.

## Consequences

Findings are made when the summary is read, so a saved run also gets the new findings. A run of a loop that is
overloaded still gets no `unstable`, since W201 skips loops (#819).

## Dependencies added

None.
