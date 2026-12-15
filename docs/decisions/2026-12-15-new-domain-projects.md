# The empty model of a new project in spec 5's domains

## Status

Accepted, 2026-12-15, M23 (#445, under #285). A reading (reversible, guide rule 5): spec 5
"New engine adapters" says `POST /v1/projects` accepts the new domains, and spec 3 gives
the empty model only for `process` and `optimization`.

## Context

A project made without a template holds an empty model of its domain, which must load with
no error so that it can be edited and saved. A `system_dynamics` and an `agent` model need
an experiment with a `time_step` (spec 5); a `chain` needs `models` and `links`.

## Decision

1. `system_dynamics`: `time_unit` `d`, no parameters or components, and the experiment
   `base` of `100 d` at a `0.25 d` step, recorded every `1 d`: a step that divides a day,
   so a model in days runs smoothly, and 100 records.
2. `agent`: no parameters or components (an agent model has no `time_unit`), and `base`
   of `100 d` at a `1 d` step with 30 replications, as a process model's 30.
3. `chain`: `models` and `links` empty; its members are set with `PUT .../model`, since
   the edit kinds work on a model's components, not a chain's members.
4. Each keeps `run` `{target: "local", fidelity: "standard"}`, as the other defaults do,
   and each loads with no error. The empty chain has W204 at `/models`, as an empty process
   model has: a run of it would end `done` with no member and no results, so the warning
   says so before it runs (review of #529, option (a)).
5. The edit kinds are unchanged: they build a system dynamics or agent model's components.
   `set_parameter` has no `unit`, so a rate parameter (`1/d`) cannot yet be made by edits;
   a transition takes a literal rate meanwhile. This is reported, not changed, here.

## Consequences

- Spec 3 "Endpoints" notes give the three models.
- MCP's `create_model` names `system_dynamics` and `agent` in its text and its `domain` input;
  no tool is added. It does not offer `chain`, whose members no tool can set yet (review of
  #529; spec 4 1.14).

## Dependencies added

None.
