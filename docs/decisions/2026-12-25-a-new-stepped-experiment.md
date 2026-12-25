# A new experiment of a stepped model starts from the model's first one

## Status

Accepted, 2026-12-25, M23f (#807). Reading (reversible). Changes one rule of
`2026-12-17-canvas-notations.md`, which refused such an experiment without its times.

## Context

No edit could change `time_step` or `time_unit`, so a client could not repair a model whose step
is too long. A second experiment of a stepped model was refused, since it was born with a process
model's `warmup` and `replications`. The council asks that a new experiment get its domain's
defaults (SYS-3); the design of 2026-12-17 asked that the edit give `length` and `time_step`.

## Decision

- `set_experiment` and `remove_experiment_field` take `time_step`, and `set_path` reaches
  `/time_unit` in a `system_dynamics` model. Both were planned for M23a.
- A new experiment takes the `length` and `time_step` of the model's first experiment. A default
  step could be the long one that the user has just repaired. They are taken as a pair, so the
  length stays a whole number of steps.
- With no experiment to copy, it takes a new project's times. An `agent` one has 30 replications.
- `record_interval` and `scenarios` are not copied: the first has a default that always fits.
- `GET /v1/schema/components/{type}` says how an expression is written for a type that has one.

## Consequences

- An edit that gives another `length` alone may not be a whole number of the copied steps, which
  E407 reports with a hint.
- M23a's screens use these edits as they are (#584).

## Dependencies added

None.
