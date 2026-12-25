# An item on a failed unit does not count among a server's units in use

## Status

Accepted, 2026-12-25, M23i (#786). Reading (reversible).

## Context

A server compared the units holding an item with its available capacity to know whether a unit
is free. A failure lowered the capacity by the failed unit and left that unit's item in the
count, so with two units or more a good unit stood idle while items waited. Spec 2 "Failure"
never asked for that. It said nothing of a failed unit that holds a refused item: the spec
counted a unit holding a refused item as busy.

## Decision

- The unit a failure takes leaves the count of units in use with its item, whatever the item's
  state: suspended, finished and refused by the next block, or waiting for a pool unit. The
  repair puts both back.
- A failed unit is not busy, also when it holds a refused item. Counting it would show the good
  unit as busy while it is idle.

## Consequences

- Results of a server with `capacity` 2 or more and a `failure` change: waits fall and
  throughput rises. On the walkthrough example `failure-per-unit` the mean wait falls from
  about 630 min to about 48 min. A server with one unit gives the same results as before.
- The benchmark `failure_capacity` checks the throughput, which no benchmark did:
  `failure_per_unit` checks only `availability`, which was right.
- What a failure takes from a shift's crew is not changed: the available capacity is still the
  scheduled capacity minus the failed units.

## Dependencies added

None.
