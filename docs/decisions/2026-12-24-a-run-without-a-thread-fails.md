# A run that the service cannot start a thread for fails with E190, and the next one is tried

## Status

Accepted, 2026-12-24, M23h (#729). Reading (reversible).

## Context

The run queue starts each run in a thread of its own. On a machine with no thread left that
start raises. The run then stayed `queued`, its thread that never ran kept its place in the
queue for good, and stopping the service raised. The specs said nothing about it. Spec 1 gives
E190 to "a worker process that cannot be started", and let only E191 fail a queued run.

## Decision

- The run goes from `queued` to `failed` with E190. The message says that the service could not
  start a thread for it; the traceback is in its `log.txt`. `started` stays `null`.
- `POST .../runs` answers with the `run_id` as for any run, also when that run has already
  failed so. A run that waited has no request left to refuse, and both now end the same way.
- The run never takes a place, and the queue tries the next one at once. No run is put back
  to wait.

## Consequences

- On a machine that stays without threads, every waiting run whose turn comes fails, one after
  the other. Each says why and can be run again. A run that waited for a thread instead could
  wait without end when nothing else runs, since only a run's end starts the next one.
- A client that sees `queued` then `failed` without `running` is not new: E191 does it too.

## Dependencies added

None.
