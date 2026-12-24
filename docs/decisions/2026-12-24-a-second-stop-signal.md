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

- **The signals are caught from before the file is written until it is removed.** The stop's own
  waits in that time are bounded one by one: requests (5 s), runs (30 s) and decode children (5 s).
- **What runs in that time also has a limit as a whole**, so that a wait nobody thought of cannot
  leave a service that only `SIGKILL` ends (review of PR #722: with every request thread blocked,
  the application's own stop waited for a thread without limit). Two limits, both in
  `SignalServer`:
  - On the event loop, the rest of a start and the whole stop get 45 s each (`STOP_LIMIT_S`, the
    waits above and 5 s), from the first signal and from the stop's beginning. Then the service
    gives up what it waits for, ends its decode children, removes the file and ends.
  - No timeout reaches a call that holds the main thread (a write to a terminal that is paused).
    There a signal sent 55 s (`LET_GO_AFTER_S`) or more after the first, or after the stop's
    beginning, is not held: its handler cleans up and ends the process.
- **They are not held for longer.** Closing the event loop waits without limit for a request's
  thread. A signal held there would leave a service that only `SIGKILL` ends, so the children
  are ended and the file is removed before the loop closes, and a signal from then on ends the
  process at once. The system releases the lock.
- **A second `SIGINT` still skips the wait for open requests, but not the application's own
  stop**, which ends the runs. uvicorn left that stop to the loop's close, where a third signal
  could cut it. The open requests are cancelled first, as when their 5 s are over, because the
  application's stop needs the thread places they hold.
- **`SIGINT` is raised again with the system's action**, as `SIGTERM` is, and not as Python's
  `KeyboardInterrupt`, whose way out waits for every request's thread. The exit status is the same.

## Consequences

- A signal sent while runs are being ended does not shorten that wait, as before for
  `SIGTERM`; it is now also so for a third `SIGINT`.
- The file can be gone a moment before the process is. A start in that moment waits for the lock,
  as it does while another service starts.

- A service that reaches the 45 s limit may not have interrupted its runs. Their workers end by
  themselves once it is gone, and the next start marks the runs E191, as after `SIGKILL`.
- A main thread held in the clean-up itself, by a file system that does not answer, can leave the
  file behind; a signal still ends the process as above. A call the system cannot interrupt holds
  off every signal but `SIGKILL`, whether or not the signals are caught.

## Dependencies added

None.
