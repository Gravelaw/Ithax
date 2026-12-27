# A search within each scenario: from the scenario's values, one result per scenario

## Status

Accepted, 2026-12-04, M18 (#254). Reading (reversible), on M5-21 and the guide's M18 row
("A search runs within each scenario").

## Context

E171 refused a `search` in an experiment that lists scenarios (AKS-109). #254 asks that the
search run within each scenario, each with its own best settings. The spec did not say how a
scenario's `set` meets the search, where the runs go, or how the results are laid out.

## Decision

- **The scenario's values are the starting point.** Each scenario's `set` becomes its
  parameters' values for that scenario's search: the baseline is the scenario's setting, and a
  search variable the scenario sets starts from that value (it is still varied between its
  `min` and `max`). Validation already checks a scenario's values against each parameter's
  range (E151), so no new code is needed.
- **Order and streams.** The searches run in the listed order, all with the experiment's seed,
  so every scenario's confirmation draws the same replication numbers (common random numbers
  across scenarios, as for any experiment). Progress is split evenly between the scenarios.
- **Folders.** `engine/<scenario id>-search-<n>` (and `-select-`, `-confirm-`), flat under
  `engine/`, so the existing evaluation code creates them unchanged.
- **Results.** `summary.json` is the process layout over every scenario's best confirmation
  (`scenarios` with each scenario's values and best, its confirmed metrics, `differences`
  between the bests, the warm-up check), and `searches` maps each scenario id to its search
  object, in place of `search`. `tables/` holds the best confirmations' tables, relabelled by
  scenario. The Results screen and the report show one trials section per scenario; the
  findings give one search result per scenario.
- **E171.** Only its scenarios case is retired, not reused (orchestrator, 2026-12-04); its other
  cases stay.

## Consequences

`src/ithax/runs/scenario_search.py`; the manager and the local target call it; spec 1
"Experiments" and E171's row; spec 2 "Scenarios". A tighter reading (a scenario may not set
a search variable) would add an M18 code from E540 to E549.

## Dependencies added

None.

### Amendment, 2026-12-27 (#824, M21c)

Reading (reversible). A user who added options of 2 and 3 doctors to a template that has a search
read a table headed "two" and "three" in which both ran with 4. What the engine does stays: the
scenario's values are where its search starts, so a file gives the same numbers as before. What
changes is that nobody meets it unasked or unnamed:

- **The Study screen asks**, where a scenario sets a parameter that the search changes: "Compare my
  options" takes the `search` out of the experiment; "Search" takes the searched parameters out of
  the scenarios, and removes those that are then the same as another, or as the model as written.
  Each is one undo step. A run started without an answer still runs, as this record says.
- **"Try a change" compares**: an option for a searched parameter turns the search off in the same
  step, and the form says so before it is added.
- **Results never head a column with an option whose value was replaced**: it is named
  "two (best found)" in every table, chart, sentence and report, and each finding names the
  value replaced. The names come from `searches`, so a run from before this has them too. `summary.json`,
  the tables and the CSV files keep the scenario's id.

Holding an option's value fixed and searching the other parameters only was considered. It would
change the numbers of files that load today, and would leave nothing to search in the case above.
