# Fault-injection tests: one file per supervisor, and what each fault must leave

## Status

Accepted, 2026-12-04, M17. A reading of #246 (guide rule 5); reversible.

## Context

#246 asks for one fault-injection test per supervisor (the service, the run worker, the
search supervisor) for SIGTERM, SIGINT, a killed child, a failed start, an ignored SIGTERM
and a cancel while results are written, each checking that the run folder and the project
are left in a state that loads. The orchestrating session added the signal cases deferred
from #326: repeated signals, SIGHUP, a signal during spawn and an exception during cleanup.

## Decision

- `tests/runs/test_faults.py` covers the run worker and the search supervisor, which is not a
  process of its own: it runs each candidate in a worker through the same `LocalRun`, so
  each fault is injected into a single run's worker and into a search candidate's worker.
  `tests/service/test_faults.py` covers the service process (`gated_service.py`), with a run
  held unfinished in it.
- "Loads" means: `read_run_manifest` reads the run folder and gives a final state with
  `ended` set, `worker.lock` is gone (so `recover_interrupted` finds nothing), every worker
  the run started has ended, `read_project` reads the project, and the next service started
  on the same folders lists the project and serves the run.
- What each fault leaves, as the tests assert it:
  - a worker ended by SIGTERM, SIGHUP or SIGKILL, or by SIGTERM twice: E190, "ended without
    reporting" with the signal's status; by SIGINT: the same with status 1, since SIGINT
    raises `KeyboardInterrupt` in the worker (a candidate signalled before its handler is
    installed may end with -2 instead, so the search test does not pin the status);
  - a worker killed as soon as it starts, before its group is adopted: E190;
  - a worker that ignores SIGTERM: killed after the grace, the run `cancelled` (or E191 when
    the service stops);
  - a cancel while the results are written: it waits for the write and is refused; the run
    ends `done` with its results. The service writes through the same `LocalRun._finish`,
    so this is tested once, at the run level;
  - an exception while the worker's group is cleaned up: E190;
  - the service stopped by SIGTERM, SIGINT or SIGTERM twice: the run E191, `service.json`
    removed, the exit status the signal's;
  - the service ended by SIGHUP or SIGKILL: SIGHUP is not one of the signals uvicorn
    handles, so both leave `service.json` and the run `running`; its worker ends by itself,
    and the next start marks the run E191;
  - a service whose runs cannot start: it exits non-zero, removes `service.json` and
    releases its lock;
  - an exception raised by stopping the runs, before it interrupts them or once it has
    stopped them: the service logs it ("Application shutdown failed"), still removes
    `service.json` and ends by the signal; a run it did not interrupt is left `running` and
    the next start marks it E191.

- The tests give SIGHUP its default action for the processes they start
  (`tests/signals.py`): an ignored SIGHUP is inherited, so under `nohup` the SIGHUP cases
  would test nothing (review of PR #335).

## Consequences

The service does not clean up on SIGHUP (a closed terminal); the next start recovers. That
is filed as #337, a product change that waits for Codex; the SIGHUP test case pins today's
behaviour until then.

## Dependencies added

None.
