# The Run monitor names the time limit the run has

## Status

Accepted, 2026-12-25, M23i. Reading (reversible).

## Context

#799: the Run monitor of a plan stood at 0% for 65 s with neither the time taken nor the limit.
Two limits can stop a plan: the service's `run_time_limit_s`, which stops any run, and the model's
own `solver.time_limit`. A run's answer (`GET /v1/runs/{rid}`) carried `started` but neither limit.
The interface holds the settings, but `run_time_limit_s` there is what the next start of the
service will use: one saved while the service runs does not change its runs. A chain run has no
limit of its own: the service applies it to each member. The full design of the monitor is #592's.

## Decision

- A run's answer gains `time_limit_s`: the limit in force, in seconds, for a run that has not
  ended. It is `null` for an ended run, which may be one of an earlier start of the service with
  another limit, and for a chain run. `/v1` responses only gain fields, so this is compatible.
- While a run is `running` the monitor tells the time since `started`, and `time_limit_s`. Where
  that is `null` or absent, as for a chain or from an older service, it names no limit.
- It does not name a plan's own time limit: the project's model may have changed since the run was
  accepted, so the interface cannot say which one the run has.

## Consequences

- Spec 3, "Endpoints" and "Run monitor, Results and Settings", and spec 4, `get_run_status`, say so.
- #592 adds the time left, and can add the plan's own limit once a run's answer carries it.

## Dependencies added

None.
