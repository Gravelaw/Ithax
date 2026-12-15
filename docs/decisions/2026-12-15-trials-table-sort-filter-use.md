# Sorting, filtering and "Use" in the trials table

## Status

Reading (reversible), 2026-12-15, M21, #268.

## Context

#268 (M9-81) asks that a search's trials table sort by any column, filter by value, and
offer "Use", which applies a trial's settings as one edit that can be undone. The Results
screen showed the table in the order tried and changed nothing in the model. The issue
does not say how a filter is typed, what "Use" writes, or where its Undo lives.

## Decision

- **Sort.** Every column heading is a button: a first press sorts that column ascending, the
  next descending. Numbers sort as numbers (the objective by its mean in SI units, the likely
  range by its half-width), Yes/No as text, an undefined value last, ties in the order tried.
  `aria-sort` names the column and direction.
- **Filter.** One box, "Filter trials", keeps the rows whose shown text, in any cell, holds
  what is typed (spaces at either end ignored); a status says "N of M trials".
- **Use.** "Use trial N" on each row writes the trial's settings, the search's variables,
  which are parameters (spec 1, E171), as one batch of `set_parameter` edits: one write, one
  undo step, under the Canvas's Save rule (unavailable while a write awaits its answer; a
  refusal shows the service's issues). The Results screen opens the project's model in a
  session for this, as the Data and Experiment screens do.
- **Undo.** The notice "Trial N's settings are in the model: tills 3." has Undo, which takes
  that step back. The step is the Results screen's own: the Canvas's Undo does not list it.

## Consequences

- No `/v1` change.
- A scenario's search names its scenario in the undo label ("use trial 3 in scenario busy").
- If the owner wants the filter as per-column ranges, or "Use" to set the scenario's own
  values too, the change is `shownTrials` or `Searches` in `ui/src/results/`.

- 2026-12-15, review of PR #523, corrections:
  - The search's values are SI plain numbers, so "Use" writes each in its parameter's own form:
    a `quantity` parameter as seconds ("90 s"), or `1/s` when its `unit` is a rate; a plain or
    whole number as the number (`trialEdits`). A plain number for a quantity parameter is
    E123, and the service stores it all the same (#524).
  - The step is the project's: Results shares the project's session, so the Canvas, Data and
    Experiment screens list it too ("Undo: use trial 3 in option busy"). The notice's Undo is
    offered only while it is the last step, since Undo takes the last step back; after another
    change it says the step cannot be undone there.
  - The undo label names an option, not a scenario, as Results does (#420).
  - The sorted column is marked by an arrow beside its heading, and the status says "sorted
    by …, least first" or "most first".
- 2026-12-15, review of PR #523, round 3: the cells, "Filter trials" and the notice show
  each value as Key numbers show it, in display units chosen from the parameter's `type` and
  `unit`: a `quantity` time in the largest unit it reaches ("1.5 min"), a rate per hour ("30
  per hour"); a whole number in full ("12,345", as the edit writes it; #418), and any other
  number to four significant figures (`trialValueText`).

## Dependencies added

None.
