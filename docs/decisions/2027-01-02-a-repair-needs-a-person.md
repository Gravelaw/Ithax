# A repair needs a person of a pool, who may have other work

## Status

Accepted, 2027-01-02 (#922, M24a). A reading: Akshay may change it.

## Context

- One mechanic for several machines is the common case in a factory. Without it each machine has a
  mechanic of its own, and the machines are up too much of the time.
- #922 also asks that the mechanic can do ordinary work, "by priority".

## Decision

- `repair_pool` names an ordinary `resource_pool`: its shifts, absences and use count as for any
  work. A repair needs one unit; a repair by two people is left for a user who needs it.
- `repair_first` puts repairs before the items that wait for the pool. It does not interrupt what the
  mechanic does, as the interruption of #1180 holds within a server.
- The repair's time is drawn when the person comes, so that the work, not the wait, is what it says.
- Where the item on the failed machine already has such a person, that one does the repair. The
  other reading, that it waits for a second one, would stop the model for ever where the operator
  is the only mechanic.
- A repair by a person returns the unit that person repaired. Without a pool the order stays the one
  that was written, first failed first; the code put slowed units before it (#1167), now corrected.
- The wait for the person is reported at the failure, where it arises: `wait` and `queue_length`.
- W213 names a repair that can wait for ever, by the search for rounds of waits that the kept units
  of #924 have.

## Consequences

- No result of a model without `repair_pool` changes, but for one with `speed` and `preventive` and
  several units down at once (#1167).

## Dependencies added

None.
