# The weekly mutation run is tried in ten parts, each bounded in time and memory

## Status

Accepted, 2026-12-24, M23i. A reading of #769 (guide rule 5); reversible. Supersedes the time
limits and the single job of `2026-12-04-mutation-testing.md`; the tool, its version and what it
changes stay.

## Context

The run lost its runner twice and reported nothing: 51378854125 after 3 h 13 min, and
51665799100 at change 4,050 of 19,447. Measured on 7380e07 with mutmut 3.8.1:

- **What took the memory.** mutmut limits a change's time, not its memory, and tries changes in
  the order of their tests' time. The 24 changes to `MigrationRegistry._path` came at places 3,981
  to 4,004 in a local run's order, near where the second run stopped. Three of them (7, 9 and 22)
  append to a list or a queue in a loop that never ends. Change 22 alone held 8.0 GiB after 51 s,
  where the trial's limit stopped it; mutmut would have let it run for 90 s, beside the other
  two. That this is what ended the runner is likely, not shown: its log says only that it was
  shut down. `find_loop` in `sd_expressions.py` has another such change (29).
- **What the run costs.** A sample of 150 changes, spread evenly over that order, took 15.1 s
  each (standard error 3.1 s) on three workers of a shared machine: some 81 hours of one worker,
  or 20 hours of a four-processor runner. The old limit was 190 minutes.

## Decision

- **Ten jobs**, one for each last digit of a change's number, with `fail-fast: false`. mutmut
  numbers a function's changes from 1 and takes name patterns, so `*__mutmut_*7` is all a job
  needs: no list is made first, a new change falls in exactly one part, and the slow modules
  are spread over all parts. Splitting over weeks was not taken: a report would mix ten
  versions of the code, and runner minutes are free for a public repository.
- **Time:** 300 minutes for each part, about twice what is expected, then SIGINT, as before. A
  change is stopped after three times its tests' time and 30 s (`timeout_multiplier`,
  `timeout_constant`), where mutmut's default is 15 times and 15 s: up to an hour for one change.
- **Memory of a process:** a data limit of 5 GiB (`RLIMIT_DATA`), which every process of the
  run inherits; a healthy run held 3.6 GiB. Past it the test gets a `MemoryError`, fails, and
  the change is killed. The limit on address space (`RLIMIT_AS`) counts what is reserved and
  never used, over 1 GiB more here.
- **Memory of the step:** a control group of 13 GiB without swap, on a runner of 16 GiB. The
  kernel then ends a process of the run and not the runner's. If the group cannot be made the
  part still runs, with a warning, and its peak memory reads "not measured".
- **The report:** each job uploads what it found, however it ended, and a last job puts the parts
  together. Every job lists all changes, so those of a part that never arrived are counted as
  "not checked", and the report says how each part ended.
- The logic is in `scripts/mutation_run.py` and `scripts/mutation_report.py`, with tests.

## Consequences

- Each job repeats mutmut's own preparation, some 8 minutes on a hosted runner.
- A run is expected to take 2 to 3 hours and 20 to 25 hours of runners, ten at a time.
- A runner lost for another reason loses its own part's findings, a tenth of the changes; the
  others are reported.
- A change stopped by the memory limit is counted as killed, or as "segfault" (mutmut's word for
  SIGKILL) when the step's limit stopped it.

## Dependencies added

None.
