# A server takes units of several pools at once, and an item can keep them

## Status

Accepted, 2027-01-02 (#924, M24a). A reading: Akshay may change it.

## Context

- A server could take one unit of one pool, and gave it back when its item moved on.
- A hospital bed, a pallet or a fixture stays with the item through several steps, and an operation
  needs a surgeon and two nurses at the same time.

## Decision

- `pools` gives the units by pool, and all are given at one instant: an item that took one pool's
  units and then waited for another's would keep them from others, and two such items can wait for
  each other for ever.
- An item that waits for units of one pool alone keeps its place in that pool's line, also where
  one behind it could be served: letting small needs pass would keep a large one waiting as long
  as small ones come.
- An item that waits for another pool as well holds up nobody here meanwhile. With strict order in
  every line the ordinary ward stops for ever: the next patient waits for the bed and is first in
  the nurses' line, and the patient in the bed is behind, waiting for a nurse (found in review).
  The price is that an item that needs several pools can wait long where they are free at different
  times.
- `keep` and `give_back` are settings of the steps, as #924 asks, and not blocks that take and give
  units: the drawing keeps one block for each step of the work.
- A step that needs units of a pool counts those the item has kept. A ward that asks for a bed for
  a patient in bed means that bed.
- An item that leaves the model gives back what it keeps, with a warning before the run. Losing the
  unit for the rest of the run would stop most models for a forgotten tick.
- `pool` stays as the short way to ask for one unit, and no result of a model with it changes.

## Consequences

- A kept unit counts as busy while its item waits for the next step, as a bed does.
- Items that keep units can lock a model. W213 follows what is kept along every way and warns.
- Removing a pool leaves its entry in `pools`, and E124 tells of it: dropping the entry would drop
  the need, and the model would run without the bed.

## Dependencies added

None.
