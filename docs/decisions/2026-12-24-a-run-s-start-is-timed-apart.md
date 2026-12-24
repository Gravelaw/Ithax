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
- **`at_once` is recorded with it:** how many replications can run at once where the run goes,
  not how many did, so that a run of 2 on 32 cores also says how 96 would run there. It is `null`
  for an engine that runs them one after another, as the agent and system dynamics engines do:
  their estimate was divided by the workers. A 1 would not tell such an engine from one worker.
- **The next run's rounds are counted where the last one went.** On the remote host they are
  counted on the host's cores, which only `at_once` says; `GET /v1/system`'s workers are this
  machine's, and counting the last run on one and the next on the other made the estimate for the
  same count wrong by their ratio (review of PR #746). On this machine they are counted on the
  workers now, so a change in them is followed at once.
- **A run elsewhere gives no pace.** The run endpoints show `target` and `host`, and the screen
  reads only runs made where the next one goes. After the target or the host changes it says "Run
  once to see how long a run takes here." until a run there: the speed of a machine not yet
  tried cannot be worked out from another's.
- **The host compared with is the one in use.** The service reads the remote host when it starts,
  so `GET /v1/system` gives it as `remote_host`; the settings may hold another, stored since,
  that no run goes to before a restart (second review of PR #746).
- **The count line gives the host's number, or none** (#749): for a remote target, "up to 32 at a
  time" is the `at_once` of the newest run of the experiment there that recorded one. With no
  such run, or an engine that runs its replications one after another, the line ends at the
  count: this machine's workers do not decide it.
- **An assistant is not shown the host.** `host` is this machine's host name or the SSH
  destination, a user and an address. The screen needs it to compare runs; an assistant does
  not, and what a tool returns goes to the assistant's provider. So the MCP server's
  `get_run_status` leaves `host` out, and the E172 of a host that fails its check, which
  `run_model` passes on, no longer names it, on the screen either: the user finds it in the
  settings. `target` stays.
- **Runs are counted in whole rounds.** Five runs on 4 workers take the time of two, not of
  1.25, as a replication is not divided. Without this the measured band from 5 runs to 100 was
  0.94 to 2.38, outside the issue's 0.5 to 2; with it, on the same recorded times, it is 0.86 to
  1.72. The rule was chosen after seeing that band.
- **A search and an optimization have no `replicating`.** A search starts a worker for each
  candidate of each stage. Its estimate therefore adds one start for each candidate planned.
- **An older run is estimated as before**, from its whole duration.

## Consequences

- `/v1` gains `replicating`, `target` and `host` on a run, and `remote_host` in
  `GET /v1/system`; no field changes or goes.
- A chain run refused with E172 before this change keeps the destination in its manifest's
  `error`, which `get_run_status` still returns.
- A host that is given other cores under the same SSH destination is estimated as it was, until
  the next run there.
- `tests/fixtures/run_estimates.json` was measured with `at_once` as the replications that did run
  at once; its values were rewritten to this meaning (4, or `null`), its times and bands kept.
- A third-party adapter gives the better estimate as soon as it reports 0.
- The bands measured before and after are in the research note, and
  `ui/src/experiment/runEstimates.test.ts` holds the screen's functions to the later ones.

## Dependencies added

None.

2026-12-24, a run on this machine (#748): the count line gives no number here either for an engine
that runs its replications one after another. The newest run that recorded `at_once` says so, and
before any such run the engine's `parallel_modes` in `GET /v1/engines`. When no engine listed has
the model's domain the line gives no number, as it is then not known.
