# Rows whose order matters

## Status

Reading (reversible), 2026-12-24, M23i, #715.

## Context

#715 asks that rows whose order matters can be dragged, with a keyboard way to do the same. It
does not say which rows those are.

## Decision

Offered, with a line of text that says what the order means:

- **The scenarios of an experiment.** A difference is the later scenario minus the earlier (spec 2
  "Between scenarios"), so the order sets its sign, and the results follow it.
- **The routes of a branch**, by its rule: under `shortest_queue` ties go to the earliest route;
  under `attribute` the first match wins, and the last route takes the rest.

Not offered:

- **Routes by `probability`:** each has its weight. The order only changes which seeded draw
  falls to which route.
- **Constraints, objectives, decisions and search variables:** at most, another order returns
  another of several equally good answers.
- **Shifts of a schedule, attributes of a source, experiments:** the order changes no meaning.

There is no edit that moves a scenario. The screen removes and sets again those from the first
place that changes, in one batch, so the `/v1` API is unchanged. Scenarios that share an id, or are
not valid, are not offered an order, since an edit names one by its id.

The keyboard way is two buttons on each row, not a mode on the handle: they are also the
single-pointer alternative that WCAG 2.5.7 asks for.

## Consequences

`ui/src/components/RowOrder.tsx` holds the way for the next list whose order matters.

## Dependencies added

None.
