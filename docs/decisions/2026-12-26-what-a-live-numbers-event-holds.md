# What a live numbers event holds

## Status

Reading, 2026-12-26, M21a (#116). It carries out
`2026-12-17-live-numbers-from-finished-replications.md`.

## Context

That record says which numbers a run sends while it goes on, and on which channel. Spec 3 gave the
event as a bare average for each metric, and `Progress.metrics` held a value for each metric; no
adapter had ever filled either.

## Decision

- `Progress.metrics` held a value for each metric, with no scenario and no unit, and nothing filled
  it. It now holds the finished replication's scenario and rows, so the runs layer needs nothing
  else to make the summary's numbers.
- The `metrics` event had never been sent, so its `values` take the summary's form
  (`{mean, half_width, unit, n}`) instead of a bare average.
- A model of a thousand blocks has thousands of metrics, and each replication's cross to the
  service: the first 300 are sent, and the event says of how many. Results shows them all.
- The service gives these sums at most a twentieth of its time: after one that took long, the
  next waits twenty times as long.
- Search candidates are a `candidate` event, since they are not a scenario's metrics.
- Agent and system dynamics runs send none yet.

## Consequences

- A new kind of event on the stream: a client that knows only `state` and `progress` passes over it.
- Reopened by a wish for the live numbers of a chosen measure of a very large model.

## Dependencies added

None.
