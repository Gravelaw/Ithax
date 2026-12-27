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

- A new rule, `least_busy`, picks the next block with the fewest items for each unit once the item
  is there: (items waiting or on a unit + 1) / units. With equal service times that is the shortest
  expected delay. `shortest_queue` keeps its meaning.
- It divides by the units because a plain count sends an item to wait at one busy till beside three
  tills of which one is free.
- `rule` stays required in the file and has no default. The Canvas gives a new branch
  `least_busy`; an assistant or a script still names a rule.
- Only the next block is read. Looking through a queue to the server behind it would need a meaning
  for every kind of block between them.

## Consequences

- The word is new in format 0.23. As with `attribute`, a file of an older version that holds it
  loads.
- No default changes in any example, template or benchmark.

## Dependencies added

None.
