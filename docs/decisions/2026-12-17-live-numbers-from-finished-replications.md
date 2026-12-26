# The Run monitor's live numbers come from finished replications, on the progress channel

## Status

Accepted, 2026-12-17, M21a. Judge decision (owner-delegated) on #545, option A with another
transport; recorded in M21a's first pull request (#116).

## Context

Spec 3 defines a `metrics` event that no adapter sends, and the Run monitor says so. #545 asked
which numbers to show while a run goes on: those of finished replications (A), a search's
candidates only (B), or numbers from inside a replication (C). A proposed that the service read
each replication's record from the run folder, but no such record exists while a run goes on, and a
remote run's folder is on the other host.

## Decision

- Key numbers so far, from finished replications only, at most once every 2 s for each scenario
  and once after its last replication, labelled "so far, from n of N repeat runs". C's numbers are
  partial and can mislead, and every adapter would change.
- They travel on the existing progress channel: the process runner fills `Progress.metrics` with
  the finished replication's values, and the worker's JSON line carries them across SSH.
- The runs layer computes the average and likely range with the code that makes the summary, so
  the last event equals the summary.
- A search sends each candidate as it finishes: the values tried, the objective's average and
  whether it meets the limits. It sends no key numbers for the replications inside a candidate.
- A stream opened during a run gets the latest numbers after the state and the progress.
- An `optimization` run has no replications and sends none; the monitor says so.

## Consequences

- Spec 3 "Progress events" and "Run monitor", and spec 1 where it describes the worker's line,
  change with the code (#116).
- Reopened by a measured slowdown of runs with many metrics, or by a wish for numbers that move
  within one long replication.

## Dependencies added

None.
