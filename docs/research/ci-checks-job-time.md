# How long the `checks` job takes, and why (#497)

## Question

`checks (3.12)` reached the job's 20-minute limit on green PRs (#497), and #497 read it as
Python 3.12 running the suite about 1.5 times slower than 3.13 under coverage. It asked
whether coverage's tracer is the cause on 3.12 (where 3.13 might use `sys.monitoring`), and
whether `COVERAGE_CORE=sysmon` would help. #501 raised the limit to 30 minutes
(`docs/decisions/2026-12-14-checks-job-timeout-30.md`); this note measures the time.

## What was measured

All measurements on 2026-12-14. CI numbers come from the GitHub Actions API and the job logs
of `main`. The local numbers come from a 4-core cloud container, with coverage 7.17.3 and
`pytest -n 4`. The Pythons were CPython 3.12.13 (from `uv python install`) and 3.13.18.

### 1. CI on `main`: the slower Python changes from run to run

The pytest line of `scripts/check.sh` (`pytest -n auto --cov=ithax ...`), from the last eight
successful `checks` runs on `main`:

| Run | Tests | 3.12 | 3.13 |
|---|---|---|---|
| 49356745209 | 6,900 | 681 s | 1,047 s |
| 49342394658 | 6,896 | 782 s | 1,030 s |
| 49329555574 | 6,835 | 994 s | 1,043 s |
| 49329362331 | 6,769 | 502 s | 809 s |
| 49313296832 | 6,741 | 504 s | 575 s |
| 49306638832 | 6,723 | 616 s | 568 s |
| 49164902300 | 6,720 | 893 s | 471 s |
| 47645769610 | 6,718 | 919 s | 844 s |

3.13 was the slower of the two in five of the eight runs. The same test count ran from 471 s
to 1,047 s. The 1.5 factor in #497 comes from one PR head (#496 at 446659a): 3.12's pytest
took 1,159 s, and the job was then cancelled in the sshd stage, while 3.13 took 729 s. That
lies inside the spread above, so it is runner variation, not a property of 3.12. In the two
`main` runs after these, 49362561997 and 49362632498, 3.12 was the slower one: its
`checks (3.12)` jobs were cancelled at 20.25 and 20.23 minutes, and `checks (3.13)` passed
in 11.6 and 13.0 minutes.

### 2. Coverage's cost, by Python

`tests/model` alone is CPU-bound (2,815 tests, no subprocesses). Each run is listed in the
order it was made:

| Python | Without coverage | With `--cov=ithax` (branch) | Cost |
|---|---|---|---|
| 3.12.13 | 11.75 s, 9.94 s | 17.81 s, 15.63 s | +52 %, +57 % |
| 3.13.18 | 10.06 s, 8.85 s | 15.32 s, 13.47 s | +52 %, +52 % |

Coverage costs about half again on both Pythons. 3.12 is 12 to 17 % slower than 3.13 with or
without it. `tests/model`, `tests/engines` and `tests/runs` together (4,369 tests) took 263 s
without and 265 s with coverage on 3.12, and 272 s without and 231 s with it on 3.13. Waits
on subprocesses dominate that wider subset, so coverage disappears into its noise.

### 3. `COVERAGE_CORE=sysmon` is not available

With `branch = true` (`[tool.coverage.run]`, gated at 99 % of lines and branches), coverage
7.17.3 refuses `sysmon` on both 3.12 and 3.13. It warns "Can't use core=sysmon:
sys.monitoring can't measure branches in this version, using default core" (`no-sysmon`). The
suite's `filterwarnings = ["error"]` turns that warning into an error. Branch coverage through
`sys.monitoring` needs Python 3.14, so today both CI Pythons use the C tracer (`ctrace`).

### 4. Where the wall time goes

`pytest -n auto --durations=25` on 3.13 without coverage (6,985 passed in 444 s). The longest
items are:

- 79 s: the setup of `test_each_example_agrees_with_its_theory_at_300_replications` (300
  replications of each example, made once in a fixture).
- 10 to 16 s each: seven benchmarks (`test_benchmark[...]`, `test_spec_5_benchmark`), two
  template reproductions, the scenario-search theory check and the licence property.
- 11 to 13 s each: five remote-target stall and failure tests, which wait on bounded stops
  by design.
- 8 to 15 s each: three PySD scale tests (a million steps, a thousand components, the E411
  chain).

Under `-n auto` (4 workers) these long items set the critical path more than the per-line
cost does. One 79-second fixture runs on one worker while the others finish their share.

## Findings

1. The job's time is not a 3.12 problem. Either Python can be the slower one, and green runs
   reach about 18 minutes on both (`docs/decisions/2026-12-14-checks-job-timeout-30.md`).
2. Coverage costs about +50 % of CPU-bound test time on both Pythons, and nothing measurable
   on the wait-bound tests. `COVERAGE_CORE=sysmon` cannot be used while branch coverage is
   gated, until CI runs Python 3.14.
3. Runner variation (a factor of two for the same tests) is larger than any difference
   between the Pythons.
4. The longest single items are the 300-replication example fixture (79 s), the benchmarks
   and templates (10 to 15 s each), and the bounded remote waits (11 to 13 s each).

## Options, not taken here

- Keep the 30-minute limit (#501), and report a green `checks` run on `main` over 25 minutes
  on #497. This needs no work.
- Split the 300-replication example check (79 s, one worker) into per-example fixtures, so
  `-n auto` spreads it. This would cut the critical path, and the test's statistics would
  stay as they are.
- Run the benchmarks and templates without coverage in a job of their own. Coverage of
  `src` already comes from the unit tests. This would change `scripts/check.sh` and the
  gate, so it needs an owner decision.
- Use `sysmon` when CI moves to Python 3.14, where it measures branches.

Each option is its own issue if the orchestrating session wants it.
