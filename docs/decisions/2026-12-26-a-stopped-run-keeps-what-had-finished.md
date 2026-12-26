# A stopped run keeps what had finished

## Status

Accepted, 2026-12-26, M21a (#813). Reading (reversible).

## Context

A process run stopped by a cancel or its time limit threw every finished replication away, so an
hour of work gave nothing (PRF-1).

## Decision

- The run stays `cancelled`, or `failed` with E192. Its results are extra: `partial` in the manifest
  and in `summary.json` says how many replications they are from, and the fidelity label says
  "stopped early".
- One finished replication is enough. The likely range is then undefined, as for any run of one.
- Only a plain process run on this machine keeps them. A search's finished candidates are not
  replications of one setting, and a remote run's files stay on its host until it ends.
- A run the service stops (E191) keeps nothing: the service is ending and gives it no time.
- The worker gets up to 30 s more, only once the engine's run has ended and its results are worked
  out, and none over the memory limit.
- Replications that take less time to work out finish first, so averages over them can lean. Results
  and the report say so. Counting only the unbroken first replications was not chosen: it would
  drop finished work and is not free of the same lean.
- "Results" without a run in its address still opens the last run that is `done`.

## Consequences

- `GET .../summary` and `GET .../tables/{name}` answer for such a run, where they gave 409.
- Another engine takes part by adding `collect_finished` (`KeepsFinished`).

## Dependencies added

None.
