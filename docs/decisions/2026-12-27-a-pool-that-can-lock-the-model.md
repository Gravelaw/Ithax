# A pool that can lock the model is warned of before a run

## Status

Accepted, 2026-12-27 (#810, M21c).

## Context

- A finished item that the next block refuses keeps its pool unit (spec 2 "Blocking", "Pool").
  With two triage desks, one exam room without a place to wait and one nurse for both, the nurse
  ends up kept by an item that waits for the exam room, whose own item waits for the nurse.
- The run ends normally, with a throughput of 0 and a nurse "100% busy", and nothing says why.
- To release the unit when service ends is a change to how process models work; it belongs to
  that work's own issue.

## Decision

- W213 names the first server that keeps a unit so, the server that needs one, and two cures.
- It walks from each server with a pool along the blocks that can refuse an item. A branch, a
  delay, a batch, a store, an assembly, a server without `queue_capacity`, a queue that discards
  and one with `patience` always take the item in the end, so the walk stops there.
- It is silent when the pool has enough units: one more than those servers have. In a plain line,
  where one block alone feeds each block on the way, the units of the smallest server waited for
  count too: items ask for a unit in the order they move, so each that is served first has to
  fill a room. Where ways join, an item from another way can fill it, so they do not count.
- Units are the `capacity`, or the fullest shift's when that is fewer.
- It looks at most 50 blocks on from a server, so that the time to read a file grows as its size.
- The same cases as W201 are checked: the parameters at their `value`, and each scenario.

## Consequences

- Beside the check, 360 random models of two to four servers were run for 3,000 h each, with
  items from elsewhere, other users of the pool and shifts. The 128 that locked were all warned
  of, and 14 were warned of and went on.
- Two pools that wait for each other across two lines are not looked for.
- No template or example gives the warning.

## Dependencies added

None.
