# The Run monitor names the run time limit of Settings

## Status

Accepted, 2026-12-25, M23i. Reading (reversible).

## Context

#799: the Run monitor of a plan stood at 0% for 65 s with neither the time taken nor the limit.
Two limits can stop a plan: the service's `run_time_limit_s`, which stops any run, and the model's
own `solver.time_limit`. A run's answer (`GET /v1/runs/{rid}`) carries `started` but neither limit;
the interface already holds the settings. The full design of the monitor is #592's.

## Decision

While a run is `running` the monitor tells the time since `started`, and the limit in Settings
after which any run is stopped. It does not name a plan's own time limit: the project's model may
have changed since the run was accepted, so the interface cannot say which one the run has.

## Consequences

- Spec 3, "Run monitor, Results and Settings", Run monitor, says so.
- #592 adds the time left, and can add the plan's own limit once a run's answer carries it.

## Dependencies added

None.
