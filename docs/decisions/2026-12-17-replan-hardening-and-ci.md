# A hardening step for unbounded input, the decoder rule, and a faster gate

## Status

Accepted, 2026-12-17. Owner decision, relayed by the orchestrating session ("go with the
recommendations made by the agents": a hardening step for the code review's High bound
findings, the CI speed plan, performance in CI, and the research-note gate for new file
formats).

## Context

The code review of 2026-12-17 (`docs/research/reassessment-2026-12-17/code.md`) found that
inputs are checked for shape and not for the time and memory they cost:

- finding 1: a 4.9 KB `.xlsx` holds an import request for about 15 minutes of CPU;
- finding 2: a 224 KB run table takes 4.2 GB in the service, and a 1 MB one ends it;
- finding 3: openpyxl, pyarrow and PySD decode inside the service process, and an adapter's
  `translate` and `collect` run there too; pyarrow can abort the process from C++;
- finding 4: no request-body or model-file size limit outside the data upload;
- finding 5: the system dynamics name check is quadratic (59 s at 32,000 components).

PR #539 took three review rounds on this class (plan review F5), and 27 review findings of
the last 50 PRs are "time, memory, depth or size not bounded". The class had no helper and
no check in `AGENTS.md`. The gate is also slow: the `checks` job's limit went from 20 to 45
minutes in two days (plan review F9), and no workflow measures performance, though M29 gates
on it (F8).

## Decision

**M23h**, after M23 and before M23a, with these gates (the guide's row):

- the decode worker: every third-party decoder of an outside file in a short-lived child
  with a memory limit (on its data segment, as #539's `run_child` sets it, not on its
  address space) and a deadline, for data imports, run-table reads and remote
  results; a death or a breach is one refused request with an issue code;
- the `.xlsx` scan counted in rows and cells;
- the run table's row and decoded-byte limit, read from the footer;
- body and model-file size limits;
- `translate` and `collect` in the run worker;
- the review class "time and memory an input costs" with its helper (the worker) and its
  check (a scaling test per loader entry point, and a corpus of hostile files);
- the quick wins of the same class: the quadratic name check, SIGHUP (#337), the lock
  registries and listener queues, one duplicate-key rule for the three JSON readers.

**The decoder rule, from now:** a research note for a new file format answers four questions
before code (which process decodes, what bounds memory and time, what a native error does,
which corpus tests it), and a third-party decoder of an outside file runs only in the decode
worker. `AGENTS.md` carries the class and the P1 line; the `pre-push` skill carries the
check. #539 is the one exception, by the owner's order
(`docs/decisions/2026-12-17-replan-milestone-order.md`, item 2): it merges in M21 with pyarrow
in its own bounded child (`ithax.model.bounded_child.run_child`), which is not a finding, and
M23h generalises that helper into the decode worker.

**The gate, in M23h:** coverage on one Python; `checks` split into parallel jobs (lint and
types; unit; runs and service; statistical) with combined coverage; the repeated lint run
skipped; `sir_agents` on four workers; the Rust cache; under 15 minutes for `checks`, with
no test removed. Later steps of the plan (benchmark caching by input hash, shared fake
remote host, e2e workers, path filters) are issues in M23h and are taken as far as the
target needs.

**Performance in CI:** a nightly workflow runs `pytest -m perf` and `pytest -m package` on
`main`, records the numbers and fails on a value more than 1.5 times the last recorded one.
Every stabilisation ticket runs both.

**Also from the code review, as issues in M23h:** a weekly dependency audit (`pip-audit`,
`npm audit`, `cargo audit`), rotation of the service log, a lazy `scipy.stats` import and
`ruff`'s target version.

Not in M23h: the domain plug-in, the `SteppedAdapter` base and paged run tables, which are
M25's and M25a's.

## Consequences

- The guide gains the M23h row, "Decoders of outside files" and the nightly performance
  line; `AGENTS.md` gains "Time and memory" and a P1 line; the skills `pre-push` and
  `close-milestone` change.
- Until M23h closes, the rule is applied by reading: no helper or test enforces it yet.
- `docs/decisions/2026-12-14-checks-job-timeout-30.md` and the 45-minute limit (#540) stand
  until the split job shows its time.

## Dependencies added

None. `pip-audit` and `cargo audit` would be CI tools; the PR that adds them records them.
