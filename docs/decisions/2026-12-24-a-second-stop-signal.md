# A second stop signal is held until the service has cleaned up, and then ends it at once

## Status

Accepted, 2026-12-24, M23h (#703). Reading (reversible).

## Context

Spec 3 "One service per user" says that a service stopped by a signal removes `service.json`.
uvicorn gave the signals back to their own action as soon as it had shut down, and the service
ended its decode children and removed the file after that. A second signal in between ended the
process with the file still there. So did a first signal between the file's writing and
uvicorn's start.

## Decision

- **The signals are caught from before the file is written until it is removed.** What that
  covers is bounded: requests (5 s), runs (30 s) and decode children (5 s).
- **They are not held for longer.** Closing the event loop waits without limit for a request's
  thread. A signal held there would leave a service that only `SIGKILL` ends, so the children
  are ended and the file is removed before the loop closes, and a signal from then on ends the
  process at once. The system releases the lock.
- **A second `SIGINT` still skips the wait for open requests, but not the application's own
  stop**, which ends the runs. uvicorn left that stop to the loop's close, where a third signal
  could cut it.

## Consequences

- A signal sent while runs are being ended does not shorten that wait, as before for
  `SIGTERM`; it is now also so for a third `SIGINT`.
- The file can be gone a moment before the process is. A start in that moment waits for the lock,
  as it does while another service starts.

## Dependencies added

None.
