# An installed engine that does not import fails its run, not the service's discovery

## Status

Accepted, 2026-12-23, M23h (#658). Reading (guide rule 5); reversible.

## Context

Every service start imported Pyomo, Mesa with pandas, and `scipy.stats`, about 80 MiB that an
idle service never uses. #658 asks that a start does not load them. Discovery used to import each
engine, so it also left out one that is installed but broken.

## Decision

A product adapter imports its engine where it runs. Discovery finds an engine that is not
installed by its missing metadata, as before. `ithax.install_check`, which the Linux package's
`install.sh` runs, imports every installed engine and reports each that does not load, SCIP
excepted, since Ithax never imports it.

## Consequences

For an engine that is installed but does not import:

- a run is created and then fails with E190. For Pyomo, SimPy and Mesa that is new: discovery left
  the engine out, so the run was refused with E102. PySD and `highspy` were imported late before,
  and their runs failed with E190 already;
- `log.txt` holds the import error, except for `highspy`, which Pyomo imports: there it says that
  HiGHS ended with the termination condition "unavailable";
- `/v1/engines` lists the engine, since its capabilities are read without it;
- a remote host with such an engine passes the host check, and the run there fails with E190.

A broken installation is rare. Its cause is in the run's log, or for `highspy` in what
`ithax.install_check` reports. Going back costs the memory again: import the engine in the
adapter's module.

## Dependencies added

None.
