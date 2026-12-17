# A new member's cells start at 0, and the view says which tables gained them

## Status

Accepted, 2026-12-17, M21 (#118). A reading the judge's decision on #546 asks to record; the
owner or the judge may reverse it.

## Context

The Table view of an indexed plan now adds a member to a set (#118, judge decision on #546).
Tables hold complete plain numbers (spec 1 "Indexed optimization";
`docs/decisions/2026-12-04-set-aliases-and-bounds-per-member.md`), so a new member needs a
cell in every table over its set, or over an alias of it, in the same batch, or the model no
longer validates (E178). Some value has to be written in each new cell.

## Decision

- Each new cell is 0, the same for every table: a value the user can see is a placeholder,
  and which is valid wherever a table is used (a coefficient, a limit's number, a bound).
- The view says which tables gained cells: "airport added to customers: demand and cost
  gained cells for it, set to 0. Fill them in." The numbers are filled in the table's grid.
- Nothing else is guessed: a table bound of 0 can make a decision fixed at 0, and a demand of
  0 is a demand that is met; the service's issues and the run say what follows.

Alternatives considered: copying the previous member's cells (looks right and can be wrong
without notice); leaving cells out (the model fails to load until each is filled); asking
for each value before adding (a form per table, many for a set used by several).

## Consequences

- `ui/src/canvas/members.ts` (`NEW_CELL`) and spec 3 "Canvas behaviour", Optimization models.

## Dependencies added

None.
