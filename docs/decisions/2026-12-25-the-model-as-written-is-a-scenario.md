# The model as written is an ordinary scenario

## Status

Reading (reversible), 2026-12-25, M23i, #695.

## Context

An experiment without scenarios runs the model as written, under the reserved id `default`. Once
one scenario is added, only the listed ones run (spec 1 "Experiments"), so a comparison of 3, 4
and 5 agents leaves out today's 2. #695 asks that the screen shows whether the model as written is
one of the options, and adds it in one step.

## Decision

- The model as written becomes an option as "Try a change" already makes it: a scenario `baseline`
  with an empty `set`. The model format does not change, and `default` stays reserved.
- A scenario counts as the model as written when it sets nothing, or only the values the
  parameters have; a time is compared in seconds. It is marked "as written", whatever its id.
- It is added first. A difference is the later scenario minus the earlier, and the headline of
  Results compares the first pair, so each then reads as a change from today.
- It is not added unasked with the first scenario: the user may want only the options. The screen
  says that it is missing, beside the button that adds it.

## Consequences

- When a parameter's value changes later, `baseline` follows it, since its `set` is empty.
- Run's reason stands before the button on every screen, so that Run keeps its place while a press
  on it also saves the field just typed.

- 2026-12-25, as built (#792): times and rates are compared by the decimals they are written with, not
  as seconds in floating point.

## Dependencies added

None.
