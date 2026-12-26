# When a model has changed since a run

## Status

Reading, 2026-12-26, M21a (#592).

## Context

Results is to say when the model has changed since the run shown. The project's `model_revision`
rises when a block is moved, and the files differ in their bytes when nothing a run reads did, so
either would warn of a change that has none.

## Decision

- The service compares the run's `model.json` with the project's, without what no run reads: a
  component's `ui` and `label`, a `description`, `meta`, `format_version`, `run.target`, and every experiment but the
  run's. `GET .../summary` gives the answer as `model_changed`.
- It is `null`, and nothing is said, for a chain's member, whose model was made from the chain's,
  and where a file cannot be read.
- A data file imported again under the same name is not looked at: its digest is in the run's
  manifest, so this can follow if it is asked for.
- The time left is told for a run of repeat runs or a deterministic one. A search, a chain and a
  plan show the time taken.
- Where repeat runs go on at once, they are counted in rounds: by the share done alone, the first
  of eight to finish would say that eight times what is left is left. An option that takes longer
  than those before it can't be foreseen, so the time left then rises as its repeat runs finish.
  With more than one option the time left is therefore no less than the share done says, which is
  too long in the last round where the options are alike: too long is the safer mistake.
- The notice on every other screen that a run goes on is the top bar's chip (#845), so the rail has
  no mark of its own.

## Consequences

- A model file changed by hand to say the same another way (a unit written otherwise) reads as
  changed.
- A run's manifest has `replications` from now on, for the list of runs; an older run has no size.

## Dependencies added

None.
