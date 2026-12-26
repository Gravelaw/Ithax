# A search runs in one worker

## Status

Accepted, 2026-12-26, M21a (#821). Reading (reversible).

## Context

A search on this machine had a driver process, and every setting it tried a new worker, which
started new processes for its replications. Starting them took most of a short search (PRF-2). A
population model ran its replications one after another whatever the workers (PRF-5).

## Decision

- A search on this machine does every step of every setting in one worker, as a plain run does its
  own. Only a remote run keeps the driver, because `ssh` belongs to the service.
- The processes for replications are in one place, `ithax.engines.pool`. An adapter that is a
  `KeepsWorkers` holds them for as long as a search lasts. A cancel, a limit or a fault ends them.
- The agent adapter runs its replications in the same processes and now lists `replications` in
  `parallel_modes`.

## Consequences

- The benchmark `machine_count` takes 6.9 s instead of 22.8 s on 4 cores, with equal results.
- The memory limit covers the search, its engine and its processes together, where it covered the
  driver and a setting's worker each on its own.
- `log.txt` no longer has a line for each setting; a fault names the setting's folder, and a
  worker that ended or passed a limit the last one started.
- The processes of a population model hold at most a million agents together, about 300 MB beside
  the 150 MB each process takes: each holds a whole population, and four of a million each took
  1.7 GB where one after another took 0.4 GB. A larger population runs in fewer processes, and the
  manifest's `replicating` says how many ran at once and how many can at most, which the Experiment
  screen's count and estimate keep to.

## Dependencies added

None.
