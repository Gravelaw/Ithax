# One block for the hours that several blocks open

## Status

Accepted, 2026-12-27 (#823, M21c).

## Context

- A shop that opens from 8:00 to 17:00 needed the hours twice or more: as shifts of each server or
  pool, and as an `arrival_rate` of its source, which also meant giving up the interarrival time.
- The hours then had to be changed in every place, and one place forgotten gave a wrong answer
  with no warning.

## Decision

- A new process block, `opening_hours`, names its `targets`, sources, servers and pools, and the
  `hours` that they are open in each `period`. It joins the unreleased format 0.23.
- A server or a pool has all its units inside the hours and none outside, as under a schedule. A
  block whose number of units changes through the day keeps its `schedule`, and has one or the
  other (E125).
- A source's interarrival time stands still while it is closed. The other reading, to create items
  through the night and discard those that come while closed, would draw numbers for items that
  never exist and give the same mean only for exponential times.
- An item due exactly at closing time comes at the next opening, as `end` is not part of the hours.
- A block of its own, not a setting of the project: a clinic and its pharmacy may open at
  different hours, and it is drawn, renamed, removed and changed by an option as any other block.
- Closing sends nobody away. Customers who leave at closing time are what `patience` is for.

## Consequences

- W201 counts the part of the day that each side is open; W214, the clock times and the findings
  read the block as they read a schedule.
- A model without the block gives the numbers it gave before.

## Dependencies added

None.
