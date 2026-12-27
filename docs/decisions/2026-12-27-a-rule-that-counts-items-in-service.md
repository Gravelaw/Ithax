# A branch rule that counts the items in service

## Status

Accepted, 2026-12-27 (#827, M21c). A reading of the issue.

## Context

- `shortest_queue` counts only the items that wait. A customer can stand behind one being served
  while the next till is free. At two tills, with a customer a minute and 1.5 minutes each, the
  mean wait is 2.43 min, against 2.17 min where the customer being served counts too. Both are
  from the exact Markov chain in `tests/engines/process/test_branch.py`.
- Saved models must keep their numbers.

## Decision

- A new rule, `least_busy`, takes the first route on which the item would not wait. Where it would
  wait on all, it takes the server with the fewest items for each unit once the item is there:
  (items waiting, on a unit or on their way + 1) / units. With equal service times that is the
  shortest expected delay. `shortest_queue` keeps its meaning.
- It divides by the units because a plain count sends an item to wait at one busy till beside three
  tills of which one is free.
- A free server and a block without a line are equal, and the order of the routes decides. Counted
  by units, a free server lost to a sink beside it, and no item was ever served.
- Items on their way count: those a full server has refused, and those sent at the same instant.
  Without them every item of a batch went to one server, and two servers without room for a line
  never kept up with work that they can do.
- A queue is looked through to the block behind it. A branch, a queue for each server and the
  servers is an easy model to draw, and there the queues are always empty.
- `rule` stays required in the file and has no default. The Canvas gives a new branch
  `least_busy`; an assistant or a script still names a rule.

## Consequences

- The word is new in format 0.23. As with `attribute`, a file of an older version that holds it
  loads.
- No default changes in any example, template or benchmark.

## Dependencies added

None.
