# A pool's absenteeism is drawn at the start of each shift

## Status

Accepted, 2026-12-25, M24. Reading (reversible), made while building #782.

## Context

Spec 5 "People in models" (a) asks for absenteeism on `resource_pool`: each unit is absent for
a shift with probability p, drawn from the pool's stream, so that the mean available capacity
is capacity x (1 - p). It does not say how the file names it, what a shift is, or what
happens to a unit in use when a shift starts with fewer units. A pool has shifts only when a
`schedule` targets it, and most pools have none.

## Decision

- **The setting** is `absenteeism` on `resource_pool`, an object `{probability, shift}`,
  format 0.20. `probability` is at least 0 and below 1: with 1 nobody ever comes, as a
  `capacity` of 0, which a pool may not have either.
- **Under a schedule the shifts are the schedule's.** Each listed shift in each period is one
  shift, drawn at its start, over the units it lists (at most the pool's own). Two shifts that
  touch are two draws even with equal capacities. One length counted from time 0 was the other
  choice; it would change people in the middle of a listed shift (shifts from 6 h to 14 h and
  14 h to 22 h against multiples of 8 h), which is not "a whole shift".
- **Without a schedule** shifts of length `shift` follow one another from time 0. It is 24 h
  when absent, the default of a schedule's `period`: one shift a day.
- **`shift` beside a schedule is E123**, not ignored: nothing would read it (guide rule 5).
- **One binomial draw a shift.** The units have no identity, so the number absent is all that
  matters, and a binomial draw has the distribution of one Bernoulli draw per unit at a cost
  that does not grow with the capacity, which has no upper bound. A capacity past numpy's
  limit of 2^63 - 1 is drawn at that size and scaled.
- **Units in use** are treated as when a schedule's capacity falls: a unit finishes its item,
  counts against the units there, and takes no other. Absence adds no rule of its own.
- **W201** takes the pool's mean capacity times 1 - p.

## Consequences

- Spec 1 "Versioning" and the E123 and W201 rows, and spec 2 "Block reference",
  "Absenteeism", "Statistic definitions" and "Benchmark definitions" say so.
- A night shift has to be listed in two parts, since a shift lies within the period, and is then
  two draws. Starting the period at the change of shift avoids it.
- `<pool>.utilization` is over the units there, as it is over the scheduled ones, so absence
  shows as longer waits, not as a lower utilization. No metric reports the units there; the
  benchmark reads them from a saturated server. A metric would be a later addition.
- An absence that lasts several shifts, and absenteeism on a server's own units, are not
  built.

## Dependencies added

None.
