# Large models: pages, budgets and the check after a save

## Status

Reading (reversible), 2026-12-25, M23i, #696 and #752.

## Context

`docs/research/perf-large-models.md` has the profile. The issues ask for a budget held by a test,
for a wait over a second to show what is happening, and for a panel that draws "only the rows in
view or something as cheap".

## Decision

- **Pages, not rows made while scrolling.** The Parameters panel and the problems list show 25
  rows, as Results' tables do, with one helper (`ui/src/components/pages.tsx`). The Tab key, a
  screen reader and the browser's own find meet a page as it is; rows that come and go under a
  scroll break all three. What find-in-page can no longer reach, the parameters' filter does.
- **What was a scroll away is turned to:** a parameter just added, and the parameter of a problem
  chosen in the list, whose field then takes the focus. Before, choosing it only opened the panel.
- **A list of one page looks as before:** no filter, no buttons.
- **The check after a save** uses the model as the save loaded it. Only the last model saved is
  kept, until the first check of that project, and only when the file still holds the same bytes.
  A project with imported files loads again, since its data is read too; so does a model with
  warnings, whose list shares one limit with the adapter's (#702).
- **Budgets:** plan 3 s to open and check, 3 s to save a field, 5 s for Results; 2 s for 9,001
  parameters with their problems. They are gates of `pytest -m perf`, unlike the baselines of M6
  and M9 (#206), since #696 asks for a budget that is held.
- **A wait** says what for at once, and after one second how long it has been, second by second,
  and why. Nothing moves, so reduced motion needs no other form, and the seconds are hidden from a
  screen reader, which would read each one out.

## Consequences

No library was added and no `/v1` field changed. A new long list can be paged in two lines.

## Dependencies added

None.
