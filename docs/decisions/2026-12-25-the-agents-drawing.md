# How the drawing of an agent model places and removes things

## Status

Reading (reversible), 2026-12-25, M23a, #586.

## Context

Spec 3 "Agent models" says what is drawn and which edits each action sends. It leaves open where a
transition's label stands, how large a population is when it holds no size, what happens to the
transitions of a population that is deleted, and what clicking State outside a population does.

## Decision

- **A transition's label has no place of its own.** It stands beside the middle of its arrow, on
  the left of the way it runs, and goes where the arrow goes. A second transition between the same
  states, the way back, and a way that would pass through another state are bent apart. Where a
  state or another label already stands, the label takes the nearest clear place, and its hairline
  still joins it to its arrow. The words "by contact with" stand clear of both in the same way.
- **A population is drawn no smaller than what it holds.** Its `width` and `height` are kept as the
  user set them, and used where they are large enough. Without them it is 336 by 200, or as large
  as its states need, so that it does not shrink around its first state.
- **Deleting a population removes its transitions too,** in the same batch, and the confirmation
  lists them: a transition is of one population and means nothing without it. This is what
  deleting a state does with the transitions from and to it, by the Delete key and by "Remove" in
  the population's side panel alike.
- **States that nothing joins stand in a row,** in the order of `states`; once there are
  transitions, a state stands after the ones that lead to it. A place the user chose is kept, and
  moves another state only where the two would overlap.
- **The State tool used outside a population says what to do.** From the keyboard it adds to the
  population of the selected item, or to the only one there is.
- **A transition that names no population** stands on the canvas by itself with its problem, so that
  it can be selected and mended.

## Consequences

`docs/design/canvas-interactions.md` "Agents" and spec 3 "Agent models" say so. A place for a label
under `ui` can be added later without changing these.

## Dependencies added

None.

2026-12-25 (#587, review of PR #978): the words "by contact with" are left out where there is no
clear room near their dashed line. Further off they would read as another state's.
