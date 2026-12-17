# Live key numbers travel on the progress channel

## Status

Accepted, 2026-12-17, M21 (#116). Judge decision (owner-delegated) on #545, option A with the
judge's variant; this record states how the first part was built.

## Context

The Run monitor is to show a run's key numbers so far, from finished replications, at most
every 2 s, and a search's candidates (D4; #116). The judge chose to carry them on the progress
channel the adapter already has (`Progress.metrics`), not by reading the run folder while it
is written, so they also cross SSH for the remote target.

## Decision

- `Progress` gains `scenario` and `units` beside `metrics`. The process runner sends, with each
  finished replication's report, that replication's values of the summary's metrics (a NaN
  left out), its scenario's id and the units.
- The worker carries them: the local pipe as `("progress", fraction, message, scenario,
  metrics, units)`, the remote worker's line with `scenario`, `metrics` and `units`. One reader,
  `ithax.runs.worker.progress_of`, checks both and drops a report whose values are not finite
  numbers with a text unit each.
- `LocalTarget` gains an `on_metrics` hook. The service keeps a `LiveNumbers` per running run
  (`ithax.runs.live`), which computes each metric's average and likely range with
  `ithax.runs.statistics.estimate`, the summary's own function, and paces each scenario by an
  injectable clock: at most one event every 2 s, and one after its last replication.
- The run feed keeps each scenario's latest `metrics` event; a stream opened mid-run sends them
  after the state and progress.
- A search's candidate evaluations pass on no metrics (the judge: no `metrics` events for the
  replications inside a candidate). Instead the searcher tells an `on_candidate` hook of each
  candidate as its search stage finishes, and the service sends it as a `candidate` event
  (index, scenario, set, the objective's search-stage estimate, feasible); the feed keeps
  them in order and a stream opened mid-run gets them all.

## Consequences

- Spec 1 "Engine adapter interface" and the worker's line, and spec 3 "Progress events", with
  dated lines. The `metrics` event's `values` become objects; no adapter sent one before.
- The Run monitor's display of both follows in its own change (#116).

## Dependencies added

None.
