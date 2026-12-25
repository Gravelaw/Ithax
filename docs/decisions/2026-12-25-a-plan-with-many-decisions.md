# How a plan with many decisions is read

## Status

Accepted, 2026-12-25, M23i. Reading (reversible), #796.

## Context

A plan of 126 decisions made the page 15,936 px wide, with the row's name and the header out of
view, and from eight decisions the Diagram view cut names and wrote coefficients over each other.
#796 asks for a table that scrolls in its own box, and for a diagram whose names are whole or given
on hover and focus and whose coefficients do not meet. It leaves open what gives way when there
is no room.

## Decision

- **Tables.** Each scrolls in a box no taller than the page's own view, so its header and its names
  are always in it. The Name column is as wide as the longest name, up to 20 rem; a longer name has
  its tooltip. When a field takes the focus from the keyboard the whole box is brought into view.
- **Coefficients.** The gap between the two columns of cards is cut into columns of the widest
  label, one for each card on the right (`ui/src/canvas/planLabels.ts`). The gap grows from 240 to
  at most 560 px, room for about eight cards' labels of six characters. Past that a label takes the
  nearest free column, and one that finds none is left out: a number that cannot be read is worse
  than none, and the card's words and the Table view have every one. A coefficient on a table
  reference longer than 16 characters is cut.
- **Cards** keep their size: a name and one line of words, each cut at its end, and all of it beside
  the card on hover and on focus, over the lines, until Escape. Cards that grew with their words
  would leave the goal of a large plan a page tall.

## Consequences

Spec 3 "Canvas behaviour", Optimization models, and `docs/design/design-system.md` say so.
`planLabels.test.ts` and `ui/e2e/plan-wide.spec.ts` hold it.

Added the same day, after a review of pull request 863: the words beside a card were cut at eleven
lines, so the goal of a large plan was not whole there. They now scroll, by the wheel or by the
card's own keys (arrows, Page Up, Page Down, Home, End), rather than grow past the window.
A field that takes the focus from the keyboard is itself scrolled clear of the names, which at 200%
text the browser does not do for one that is partly in view.

## Dependencies added

None.
