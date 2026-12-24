# A remote run's folder is written down here until the host says that it is gone

## Status

Accepted, 2026-12-24, M23h (#666, with #698 and #725). Reading (reversible).

## Context

A stopped remote run gives the removal of its folder on the host 5 s, which is part of the stop's
bound. Removing starts Python and imports Ithax there, so on a loaded host it can take longer, and
the folder then stayed for good, with one line in `log.txt`. A removal that the host refused, or that
`ssh` never reached it with, was taken for done. A service that ended during a run left the folder
too. The issue asks that the folder is removed, or reported and removed at the next contact, also
when the service was restarted in between, and that nothing is removed that is not provably Ithax's.

## Decision

- **The host removes what it made.** `remote_host run` removes its folder itself unless the worker
  finished: nobody fetches the results of a run that was stopped or that failed. It needs no second
  connection and no time from the stop's bound, and it works when the service is gone.
- **The rest is written down.** Before `ssh` starts, the folder and the host are written to a file of
  their own in `remote-folders/` in the service's configuration folder. The file goes when the host
  has said that the folder is gone (`send` or `remove` with status 0, or a refused run). A run that
  finished and was then cancelled, a host that cannot be reached and a service that ends before
  `send` leave their file. In memory, or written only on a failure, it would miss the last.
- **The next contact is the start of the next remote run on that host**, in any project. While that
  run is still `queued`, its thread asks the host to remove each folder that no run uses, for at most
  30 s together: outside the run's time limit, outside every request and hold, and a cancel ends it.
  What stays is tried again by the run after. The host's check was the alternative, but it is made
  while a request waits, and a slow removal would refuse every run.
- **What proves that a folder is Ithax's.** The record is the service's own: it is not in the project
  folder, which may come from someone else. It is taken only when its folder ends in the
  `<run_id>/<n>` that the file is named after, for the destination of the settings. And a run that
  the host refuses (status 2), as it does when a folder of that name is there already, has nothing
  on the host, so nothing is removed; before, that folder was.
  A run stopped before the host has answered relies on the name alone: `<run_id>` is a second and
  30 random bits that this service drew for this run.
- **Reported** in `log.txt`: of the run that left the folder, and of the run that removed it or could
  not.
- **A child is owned from its start** (#698, #725). What follows the start of a child process can
  fail, a thread's start above all, and ends the child and what already watches it. Five places did
  not: the host's worker; a decoding child, whose failure was no refusal; the process adapter's pool,
  whose first process then waited without end, and the run for it up to its time limit; the SCIP
  driver, whose own end was waited for; and the check of a host, which raised where it now is E172.
  `CHILD_OWNERS` in `tests/test_conventions.py` names what ends each child that `src` starts.

## Consequences

- Spec 1 "Run targets" and "How the `remote` target runs a run" and spec 3 "Service rules" say so.
- The first remote run after a leftover can stay `queued` for up to 30 s and two kill graces longer.
- A record is kept for as long as no run goes to its destination. An alias of `~/.ssh/config` that
  now names another machine finds no such folder there, and the record goes.
- `<folder>/<run_id>/`, empty, still stays on the host, as before.
- The remote tests wait for the end of the host's own processes, then look for the folder.

## Dependencies added

None.
