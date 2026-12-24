# A line that cannot be written to `log.txt` does not decide a run

## Status

Accepted, 2026-12-23, M23h. Reading (reversible), from the second review of #686.

## Context

A run's `log.txt` is written while its processes are watched. When a line could not be written
(a full disk, no file descriptor left), the `OSError` ended the watching: an `ssh` child was
left running, and `execute` raised with the manifest still `running`. Spec 1 says what
`log.txt` holds, not what happens when it cannot be written. Two readings: the run fails with
E190, or the run goes on without the line.

## Decision

The run goes on. `ithax.runs.run_log.RunLog`, which writes every line of a run's `log.txt` (a
run's, a chain's and a restart's), drops a line it cannot write, counts it, and the next line it
can write is preceded by "<n> earlier line(s) could not be written here". The state, the error
and the results are in `manifest.json`, `summary.json` and `tables/`, whose write errors still
fail the run, so a full disk is not hidden.

The stopping of processes does not rest on this: any exception that ends the watching of a
child still kills and reaps the child first (`ithax.runs.remote._supervise`,
`LocalRun._watched`).

## Consequences

- On a full disk a driver over the memory limit still fails its run with E192, not E190.
- The details of an E190 can be missing from `log.txt`; if anything is written later, the log
  says that lines are missing.

## Dependencies added

None.
