# A routing model is depots, stops and vehicles, with ways in the file

## Status

Accepted, 2026-12-27, M33 (#627). Readings, each reversible until a pre-release holds format 0.23
(the last one, alpha.2, does not).

## Context

`docs/specs/domains/routing.md` had a draft of the model file. #627 asks for straight lines or a
user's matrix, and for no map data. The spec left open how a file says that there is no road.

## Decision

- **Depots, stops and vehicles are components**, so the edits, the checks of names and the
  outline work as for the other domains. No experiments: a plan is solved once.
- **Distances and times are settings of the place they start from** (`distance_to`, `time_to`),
  keyed by the other place, not a file in `data/`. A rename or a removal then reaches them, and
  one file still holds the whole model. An import from a table can fill them later.
- **A way left out is the shortest through other places** (SciPy's `shortest_path`), and E554
  when there is none. The other reading, to refuse a table with a gap, makes the user write all
  n × n numbers. A way that is given is never replaced by a shorter one, and holds for its own
  direction alone.
- **`speed` and `time_cost` are rates** ("50 1/h"), because distances and costs have no unit.
- **A fixed seed, and 30 seconds at most.** The same model gives the same plan where the search
  ends by itself.
- **Codes E550 to E559 and W550 to W559** are M33's block (`2026-12-04-validation-code-blocks.md`).
- **The domain comes in format 0.23**, which is not in a pre-release yet, so it needs no minor of its own.

## Consequences

- A setting can say that its keys name components (`SettingSpec.keys_refer_to`); every reader of
  references goes by it, the interface's review included.
- A table that gives every way fits the 8 MiB of a model file up to about 550 stops, or 400 with
  times too. Coordinates, or the ways between neighbours alone, reach 1,000. A table in a data
  file can follow when a user needs one.
- The interface knows the domain by name but does not offer a new one until it has a view.

## Dependencies added

None.
