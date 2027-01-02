# An urgent item interrupts a less urgent one, which goes on later

## Status

Accepted, 2027-01-02 (#1180, M24a). A reading: Akshay may change it.

## Context

- With `discipline` `priority` an urgent item is next in the line, and still waits until an item in
  service has ended. An emergency in a hospital or a rush order takes the place of another at once.

## Decision

- `interrupts` is a setting of the server beside `discipline` `priority`, and not a third word of
  `discipline`: who is next does not change, and the setting can be compared as an option.
- The interrupted item goes on with the work it has left. Starting again from the beginning, and
  losing the item, are left for a user who needs them.
- It waits before the others of its priority, as it was served before them.
- The urgent item takes the server's unit and the pool units with it, such as the nurse. Where the
  item in service lacks a pool unit the urgent one needs, nobody is interrupted: a unit would stop
  and nobody would be served on it.
- It takes the pool units also where it has a unit of its own: one more bed would otherwise make an
  emergency wait for the nurse of a less urgent patient (found in review).
- Nobody is interrupted for the unit of a server or a pool whose shift has ended: it may finish its
  item, and begins no other.
- A set-up that was not done is lost, as the unit is then set up for another item.
- The wait of an interrupted item stays the one before its service first began, so that `wait` has
  one value for each item; the rest shows in the queue's length and the time in the model.
- Urgency does not reach the lines of a pool, where items of several servers meet: whose priority
  counts there is a question of its own, which repair crews bring (#922).

## Consequences

- No result of a model without `interrupts` changes.
- A `queue_capacity` of 0 refuses an urgent item while all units are in use, so none is interrupted.

## Dependencies added

None.
