# The numbers a template asks for

## Status

Accepted, 2026-12-27. Reversible readings (guide rule 5) made while building #599, whose design is
in `2026-12-17-ux-redesigns.md`.

## Context

Build opens a template that holds someone else's numbers, and nothing says which to replace. Spec 4
planned `inputs` in each `template.json`: three to six of them.

## Decision

- **Two to six inputs, not three to six.** The epidemic has two numbers that a user can know: how
  fast infection passes on and how long it lasts. A third would be the simulation's own setting.
- **A label names no unit where the value there has one.** The field shows "2 min" with its unit,
  and the user can choose another, so "every ... minutes" would soon be wrong.
- **An input whose setting uses a parameter names the parameter.** An edit of the setting itself
  would cut the link that the lesson and the exercise use.
- **An assistant uses the tools it has.** `list_templates` gives each input with its place, which is
  an edit without its value, and `edit_model` sends it. A tool for this alone would add a second way
  to change a model. The tool's description says so and a test does it for every template.
- **Run on the sheet waits for the number just typed.** Elsewhere Run pressed while the model is
  saved asks to be pressed again. Here a press of Run right after typing is what everyone does, so
  it starts once the model is saved and checked, and not when the number was refused.
- **"Yes, import a file" for a plan** stays on the sheet and says that its numbers do not come from
  a file. The Data screen could only fit a distribution, which a plan does not take.
- **A distribution with one number is typed as that number.** One with more, or a file's column,
  is said in words; "Use my data", Undo or the model change it.

## Consequences

A template added by another milestone needs `inputs`, or its package is refused.

## Dependencies added

None.
