# The remote helper also stops a run at its own deadline, and checks every number it is given

## Status

Accepted, 2026-12-06, M22 (#433), from the review of #453. Reading (reversible); adds item 9
to `2026-12-06-remote-target-readings.md`, whose items 1 to 8 stand.

## Context

`2026-12-06-remote-target-readings.md` item 4 stops a remote run's worker when the run
connection's input ends or goes silent for 60 s. A service that is wedged but still alive
keeps writing its heartbeat, so neither stop comes, and the time limit, enforced only on the
service's side, may never act. The review of #453 also found that `--grace` and `--lease`
took NaN and infinities through argparse's `float`, which made a wait endless.

## Decision

- The service passes its time limit plus a margin to `remote_host run` as `--deadline`, and
  the helper's one stop (`_Stop`) ends the worker when it passes, as for any other stop
  (`CANCEL`, the grace, then kill and the group ended), whether or not input keeps coming.
  Without `--deadline` it is 8 days, beyond the service's longest time limit (7 days).
- Every numeric option of `remote_host run` (`--workers`, `--grace`, `--lease`, `--deadline`)
  is read as text and checked with `strict_json.whole_in` or `real_in` against its range
  before anything is received; anything else is status 2. A table test reads the options from
  the parser itself, so a new one without a check fails it.

## Consequences

- Spec 1 "Run targets" (the remote host's side) names `--deadline` and the ranges.
- `test_every_stop_ends_the_worker_and_leaves_no_process` has a `deadline` row.

## Dependencies added

None.
