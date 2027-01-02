# A full disk ends a run with E560, and an end that cannot be written is kept in memory

## Status

Accepted, 2027-01-02, M21c (#812). Readings (reversible).

## Context

One failed write of a run's manifest, progress included, ended a healthy run and left it
`running` for good. A start on a full disk or in a folder that may only be read was a bare 500
with an empty run folder (SWE-2, SWE-8, ARUN-2, ARUN-10). The issue asks for a code for a full
disk and for free space to be checked, and gives neither the code nor the amount.

## Decision

- **E560**, with E560 to E569 as M21c's block: E1xx is full, and E560 is the first free code of
  `2026-12-04-validation-code-blocks.md`.
- **64 MiB free** is the least a run starts with, looked at when the run is made and again when it
  leaves the queue. Most runs need far less; the amount is a guess at "about to be full", not an
  estimate of what the run will write.
- **A start is refused with 400**, as a save in such a folder is, not 422, which is for a model
  with errors.
- **An end is what happened.** A run whose results are whole on the disk, and only its last manifest
  write failed, is `done`, not failed with E560. A run that the full disk stopped is failed with it.
- **An end is written at the next use of the run**, such as the list of runs, and when the service
  stops, for what is left of the stop's time. There is no timer. A service that is killed before that leaves the run to E191.
- **E560's message does not say which disk** stopped a run: a full `/tmp` or `/dev/shm` raises the
  same error, which seldom names its file, and the project's disk may have room again by the time
  it is looked at. The refusal of a start names the project's, where its folder is made.
- **A remote host's full disk stays E190**: E560 is about the disks of this computer.

## Consequences

- On a disk with less than 64 MiB free no run starts, also one that would have fitted.

## Dependencies added

None.
