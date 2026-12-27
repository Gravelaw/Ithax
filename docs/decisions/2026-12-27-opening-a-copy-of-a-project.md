# Opening a copy of a project

## Status

Accepted (a reading, #825, M21c); the owner may change it.

## Context

Issue #825 says that a copy opens "as a separate copy" with a new id, or replaces the original.
It leaves open what happens to the original's files, to the runs that both hold, and what limits a zip has.

## Decision

- To replace is to change the list: the copy is registered under the project's id, and the other folder stays on the disk as it is.
  Nothing that a person made is deleted by opening a file.
  It waits until no run of the other goes on, and a run that is being started at that moment is refused.
- A separate copy gets a new id, " (copy)" after its name, and new ids for its runs.
  A run is found by its id in any project, so two projects with the same run ids would answer for each other.
  A folder is changed where it is; it is not copied once more.
- A model whose revision would fall when a project is replaced gets the next one, by the rule for a file changed outside (#811), so a window that states the old revision is refused.
- A zip holds at most 1 GiB, and unpacked 4 GiB in 100,000 files and folders; one over it can be unpacked by hand and its folder opened.
  What the service reads whole from any project's folder has a limit too, since one of a few KB packed can take gigabytes of memory: a run's `manifest.json` 2 MiB, its `summary.json` 64 MiB, the data index 32 MiB and `project.json` 1 MiB, each with at most one value for 16 bytes of its limit.
  A file over it is taken as one that cannot be read.
- A zip is unpacked into a folder of its own beside the projects, whose name starts with `.arriving-`, and becomes the project's folder in one step.
  A service that was stopped meanwhile removes it when it starts again.
- The export keeps the imported data and the past runs unless a box is cleared, as it did before; the dialog says what they are, and that a past run holds the columns it used.

## Consequences

The project folder of the original stays under the data folder once it is off the list, and takes room until someone removes it.
A project that has its `data` or `runs` on another disk through a link no longer opens; the message says to put the files inside.

## Dependencies added

None.
