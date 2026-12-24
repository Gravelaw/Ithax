# A run's start is timed apart from its replications

## Status

Accepted, 2026-12-24. A reversible reading for #739, listed under "Readings" in the PR.
Not an owner decision: the owner can reverse it.

## Context

The Experiment screen's estimate multiplied the whole of the last run by the replications asked
for. A run takes about 2 s to start and end (its processes and their imports) however many
replications it has, so for models with short replications the estimate was up to 17.57 times the
real time (`docs/research/m21-run-count.md`, #652). One duration cannot be split afterwards, so
the run has to record it. The issue asks for one time in the run's summary, optional in `/v1`,
and an estimate for older runs that stays as it is.

## Decision

- **The engine's own progress says when.** An adapter reports 0 when the first replication
  starts and 1 when the last one ends (spec 1 "Engine contract"). The adapter interface gains no
  method; an adapter that never reports 0 still runs, without these times.
- **The manifest records it, not the summary.** The times go in `manifest.json` as `replicating`
  `{started, ended, at_once}`, and the run endpoints show them. `summary.json` must be the same
  for two identical runs (spec 1 "Identical runs"), and the manifest already holds a run's times.
- **Both ends, not only the start.** The time to collect the results and write the tables is not
  the replications' either; with the start alone it would still be multiplied.
- **`at_once` is recorded with it.** The agent engine runs its replications one after another,
  and its estimate was divided by the workers. An `at_once` of 1 over two runs or more is read
  as such an engine. A run made with one worker reads the same, so if the service is then given
  more workers, the first estimate is too long, until the next run.
- **Runs are counted in whole rounds.** Five runs on 4 workers take the time of two, not of
  1.25, as a replication is not divided. Without this the measured band from 5 runs to 100 was
  0.94 to 2.38, outside the issue's 0.5 to 2; with it, on the same recorded times, it is 0.86 to
  1.72. The rule was chosen after seeing that band.
- **A search and an optimization have no `replicating`.** A search starts a worker for each
  candidate of each stage. Its estimate therefore adds one start for each candidate planned.
- **An older run is estimated as before**, from its whole duration.

## Consequences

- `/v1` gains an optional field; no field changes or goes.
- A third-party adapter gives the better estimate as soon as it reports 0.
- The bands measured before and after are in the research note, and
  `ui/src/experiment/runEstimates.test.ts` holds the screen's functions to the later ones.

## Dependencies added

None.
