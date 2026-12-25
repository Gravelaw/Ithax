# The calculators have a screen of their own, drawn from their schemas

## Status

Accepted, 2026-12-25, M24 (#783, under #286). A reading of the issue ("a Calculators screen");
reversible.

## Context

`GET /v1/calculators` lists formulas that need no project, model or run. Every other screen but Home
and Settings shows one project. The next milestones add calculators, and each has its own inputs:
numbers, choices, lists, rows and optional parts.

## Decision

- **An eighth item on the navigation rail**, between Results and Settings, open without a project.
- **One form for all**: drawn from the JSON Schema that the service sends with each calculator. An
  end-to-end test answers the worked example of every calculator the service lists, so one that the
  form cannot show fails it.
- **The service judges the inputs.** The form sends what was typed, as a number only where it is one,
  and shows the service's issue at its field; it has no bounds or messages of its own.
- **An answer belongs to its inputs**: a change takes it away, and one that arrives after a change is
  dropped.
- **Nothing is stored**, as for the calculators themselves.

## Consequences

- Spec 3 "Screens" has eight items. The key-by-key work in `docs/design/accessibility.md` holds: the
  rail's arrow keys reach the new item.
- A calculator with a kind of field that the schema does not yet use needs a control in
  `ui/src/calculators/fields.tsx`.

## Dependencies added

None. The icon is of Phosphor Icons, already bundled.
