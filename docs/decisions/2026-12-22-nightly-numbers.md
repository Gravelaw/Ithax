# The nightly run: where its numbers are kept, and what counts as slower

## Status

Accepted, 2026-12-22, M23h. Reading (reversible), for #576 and the nightly benchmark run of #574.

## Context

The guide ("Performance measurement protocol") asks for a nightly workflow that runs
`pytest -m perf` and `pytest -m package` on `main`, records each number and fails when one is
more than 1.5 times its last recorded value. It does not say what the numbers are, where they
are recorded, what becomes of a number that failed, or how timer noise is treated.

## Decision

`.github/workflows/nightly.yml` runs three jobs: `perf`, `package` and `benchmarks` (every
benchmark and template, `scripts/check.sh shard statistical`, on Python 3.13).
`scripts/nightly_numbers.py` reads each job's JUnit file.

- **The numbers.** Each time, size and memory peak a check records with `perf_record`, the
  median of a list; and the run time of each `package` test, which records nothing else. The
  benchmarks are judged by their known answers only.
- **Where.** The Actions cache, as `fuzz.yml` keeps its examples, and each run's numbers for 90
  days as an artifact. A commit per night to `main` would start the whole CI each time.
- **A number that failed is not recorded**, so the next night is compared with the value before
  it and fails too, until the cause is fixed. Recording it would let a regression pass on its
  second night. When the new value is right, the workflow is run by hand on `main` with `accept`.
- **Noise.** An increase below 0.02 s, 20 ms, 1 µs, 10 MiB or 10 kB never fails, whatever the
  ratio, nor one below 1 s in a test's own run time: the records are rounded to about these
  sizes, and 0.001 s to 0.002 s is no regression.
- **A failure** of any job opens the issue "Nightly: a performance, package or benchmark run
  failed", or comments on it while it is open.

## Consequences

- False alarms are likely at 1.5 times. `docs/research/ci-checks-job-time.md` measured a factor
  of 1.63 between two attempts of one job on GitHub's runners. The guide's rule is kept as
  written; the artifacts give the spread from which the owner can choose another (the median
  of the last nights, or a larger factor).
- A cost that grows by less than half each night is never reported, since each night is compared
  with the one before; the artifacts show it.
- The cache can be evicted. The next run then records every number as new and says so.

- The first trial (run 51132262460, on `306b4ab`) passed `package` and `benchmarks` and failed
  `perf`: the service's idle memory after a run was 298.1 MiB, over its 300 MB (286.1 MiB)
  target. The nightly run fails on this until the service or the target changes.

## Dependencies added

None. The actions used are those of `checks.yml` and `fuzz.yml`.
