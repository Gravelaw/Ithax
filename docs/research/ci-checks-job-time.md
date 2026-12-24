# How long the `checks` job takes, and why (#497)

## Question

`checks (3.12)` reached the job's 20-minute limit on green PRs (#497), and #497 read it as
Python 3.12 running the suite about 1.5 times slower than 3.13 under coverage. It asked
whether coverage's tracer is the cause on 3.12 (where 3.13 might use `sys.monitoring`), and
whether `COVERAGE_CORE=sysmon` would help. #501 raised the limit to 30 minutes (merged
2026-12-14; `docs/decisions/2026-12-14-checks-job-timeout-30.md`); this note measures the
time.

## What was measured

All measurements on 2026-12-14. CI numbers come from the GitHub Actions API and the job logs
of `main`. The local numbers come from a 4-core cloud container, with coverage 7.17.3 and
`pytest -n 4`. The Pythons were CPython 3.12.13 (from `uv python install`) and 3.13.18.

### 1. CI on `main`: the slower Python changes from run to run

The pytest line of `scripts/check.sh` (`pytest -n auto --cov=ithax ...`), from eight
successful `checks` runs on `main`, from run 47645769610 to run 49356745209. Each time is the last "N passed in Ns" line before the
sshd stage in the job's log, read with `gh api` from `actions/jobs/<job>/logs`. Each run's
head is from `actions/runs/<run>`:

| Run | Head | Tests | 3.12 | 3.13 |
|---|---|---|---|---|
| 49356745209 | da12a0cc | 6,900 | 681 s | 1,047 s |
| 49342394658 | 9e920d06 | 6,896 | 782 s | 1,030 s |
| 49329555574 | 8280f9a3 | 6,835 | 994 s | 1,043 s |
| 49329362331 | c66b917f | 6,769 | 502 s | 809 s |
| 49313296832 | b0177aaf | 6,741 | 504 s | 575 s |
| 49306638832 | 4dd93d9b | 6,723 | 616 s | 568 s |
| 49164902300 | 2de27bec | 6,720 | 893 s | 471 s |
| 47645769610 | bbf51e99 | 6,718 | 919 s | 844 s |

3.13 was the slower of the two in five of the eight runs. The same job on the same tests can
differ by more than half again. Run 49349544279 (#496 at 446659a) ran `checks (3.12)` twice.
The first attempt (job 151866944004) took "6900 passed in 1159.32s" and the second (job
151882633309) "6900 passed in 711.75s": the same Python, head and tests, a factor of 1.63.
The 1.5 factor in #497 comes from one PR head (#496 at 446659a): 3.12's pytest
took 1,159 s, and the job was then cancelled in the sshd stage, while 3.13 took 729 s. That
lies inside the spread above, so it is runner variation, not a property of 3.12. In two
later `main` runs, 49362561997 and 49362632498, 3.12 was the slower one: its
`checks (3.12)` jobs were cancelled at 20.25 and 20.23 minutes, and `checks (3.13)` passed
in 11.6 and 13.0 minutes.

### 2. Coverage's cost, by Python

`tests/model` alone is CPU-bound (2,815 tests, no subprocesses). The command was
`<venv>/bin/python -m pytest -n 4 -q -p no:cacheprovider tests/model`, with
`--cov=ithax --cov-report=` added for the coverage column. Here `<venv>` is `.venv` (3.13) or
`.venv312` (3.12, made with `UV_PROJECT_ENVIRONMENT=.venv312 uv sync --locked --extra dev -p 3.12`).
The figures are the "passed in" times, listed in the order the runs were made:

| Python | Without coverage | With `--cov=ithax` (branch) | Cost |
|---|---|---|---|
| 3.12.13 | 11.75 s, 9.94 s | 17.81 s, 15.63 s | +52 %, +57 % |
| 3.13.18 | 10.06 s, 8.85 s | 15.32 s, 13.47 s | +52 %, +52 % |

Coverage costs about half again on both Pythons. 3.12 is 12 to 17 % slower than 3.13 with or
without it. `tests/model`, `tests/engines` and `tests/runs` together took 263 s without and
265 s with coverage on 3.12, and 272 s without and 231 s with it on 3.13. That was the same
command with those three folders, and "4369 passed" each time. Waits
on subprocesses dominate that wider subset, so coverage disappears into its noise.

### 3. `COVERAGE_CORE=sysmon` is not available

With `branch = true` (`[tool.coverage.run]`, gated at 99 % of lines and branches), coverage
7.17.3 refuses `sysmon` on both 3.12 and 3.13. It warns "Can't use core=sysmon:
sys.monitoring can't measure branches in this version, using default core" (`no-sysmon`). The
suite's `filterwarnings = ["error"]` turns that warning into an error. Branch coverage through
`sys.monitoring` needs Python 3.14, so today both CI Pythons use the C tracer (`ctrace`).

### 4. Where the wall time goes

`.venv/bin/python -m pytest -n auto -q -p no:cacheprovider --durations=25`, on 3.13 without
coverage, in #501's tree before it merged:
"6985 passed in 444.14s". The longest items are:

- 79 s: the setup of `test_each_example_agrees_with_its_theory_at_300_replications`, whose
  module fixture `long_runs` runs 300 replications of the two examples gated at 300
  replications (the three-machine line and the warehouse; the coffee shop's M/M/1 theory,
  `COFFEE_SHOP_THEORY`, is gated at 30 replications in another test) with
  `workers = min(4, cpus)` processes.
- 10 to 16 s each: seven benchmarks (`test_benchmark[...]`, `test_spec_5_benchmark`), two
  template reproductions, the scenario-search theory check and the licence property.
- 11 to 13 s each: five remote-target stall and failure tests, which wait on bounded stops
  by design.
- 8 to 15 s each: three PySD scale tests (a million steps, a thousand components, the E411
  chain).

Under `-n auto` that fixture is not built once. pytest-xdist's default `--dist load` sends
its 14 items to several workers, and each of those workers builds the module fixture again,
each with its own pool of 4 processes. Measured here at ba65f97 with
`.venv/bin/python -m pytest tests/engines/process/test_example_models.py -k 300_replications --durations=5 -q -p no:cacheprovider`:

- serially, one setup of 32.89 s, and "14 passed, 35 deselected in 33.59s";
- with `-n 4` added, four setups of 125.6 to 125.8 s, one per worker, and "14 passed in
  131.27s". The fixture was built four times, with 16 processes on 4 cores.

So the fixture costs four builds instead of one. Under `-n auto` in the full suite, those
builds compete with every other test for the same 4 cores.

## Findings

1. The job's time is not a 3.12 problem. Either Python can be the slower one, and green runs
   reach about 18 minutes on both (`docs/decisions/2026-12-14-checks-job-timeout-30.md`).
2. Coverage costs about +50 % of CPU-bound test time on both Pythons, and nothing measurable
   on the wait-bound tests. `COVERAGE_CORE=sysmon` cannot be used while branch coverage is
   gated, until CI runs Python 3.14.
3. Runner variation (a factor of 1.63 between two attempts of the same job, head and Python)
   is larger than any difference between the Pythons.
4. The longest single item is the 300-replication example fixture: one build of about 33 s
   serially, but built once per worker under `-n 4`, with 4 processes each (four builds of
   126 s here). The benchmarks, templates, the scenario-search theory check and the licence
   property (10 to 16 s each) and
   the bounded remote waits (11 to 13 s each) come next.

## Options

- Keep the 30-minute limit of #501, and report a green `checks` run on `main` over
  25 minutes on #497. This needs no work.
- Build the 300-replication fixture once per run instead of once per worker, which leaves
  the test's statistics as they are. Proposed in #510, with the cache below:
  - `@pytest.mark.xdist_group` with `--dist loadgroup` does not work with the pinned pytest
    9.2.0 and pytest-xdist 3.8.0. xdist marks a group by rewriting `item._nodeid`, but
    pytest 9.2's `Node.nodeid` returns `str(self._id)`, so no group forms. With the mark
    and `-n 4 --dist loadgroup`, the 14 items still had four setups (133.4 to 134.1 s) and
    took "14 passed in 140.53s".
  - `--dist loadscope` keeps a module's tests on one worker. The second review of #504 saw
    it put all 14 items on one worker. It schedules the whole suite by module, and its effect
    on the suite's total time is not measured.
  - A session-scoped fixture is also built once per worker, so a cache has to be shared
    between workers. #510 proposes this: the first worker builds the samples under an `fcntl`
    lock in `tmp_path_factory.getbasetemp().parent` and the others read them, with a
    decision record of its own. Measured there
    on Python 3.12.13: the 14 items under `-n 4` went from "14 passed in 120.59s" to "14
    passed in 35.09s". The suite as `scripts/check.sh` runs it went from "7015 passed in
    521.99s" to "7019 passed in 479.57s", one run each.
  - Splitting it into per-example module fixtures would not help, since each would still be
    built in every worker that got one of its items.
- Run the benchmarks and templates without coverage in a job of their own. Coverage of
  `src` already comes from the unit tests. This would change `scripts/check.sh` and the
  gate, so it needs an owner decision.
- Use `sysmon` when CI moves to Python 3.14, where it measures branches.

Each other option is its own issue if the orchestrating session wants it.

## After the split into shards (#573, #574, #575; 2026-12-22)

`checks` became `lint`, three shards per Python and `coverage`
(`docs/decisions/2026-12-22-ci-checks-in-shards.md`). Job times are `completedAt` less
`startedAt` from `gh run view <run> --json jobs`.

Before, the last six successful runs on `main`:

| Run | Head | checks (3.12) | checks (3.13) | interface | desktop | package |
|---|---|---|---|---|---|---|
| 50629723906 | b237eb2b | 1,067 s | 1,355 s | 486 s | 383 s | 554 s |
| 50651455497 | f06b6c9a | 1,415 s | 1,804 s | 498 s | 373 s | 668 s |
| 50714819129 | e3943992 | 1,950 s | 1,778 s | 428 s | 352 s | 687 s |
| 50739894025 | 3843932d | 1,026 s | 978 s | 517 s | 456 s | 590 s |
| 50860957131 | d9d5a395 | 1,107 s | 1,272 s | 486 s | 935 s | 587 s |
| 50861112487 | 788926bb | 1,132 s | 1,782 s | 434 s | 373 s | 545 s |

After, the pull request's run 51099405120 (head 051e18c8), with empty caches and every
benchmark run:

| Job | 3.12 | 3.13 (unit and service under coverage) |
|---|---|---|
| unit | 126 s | 283 s |
| service | 374 s | 535 s |
| statistical | 637 s | 425 s |

`lint` took 33 s, `interface` 287 s (its 58 e2e tests 3.2 minutes, on three workers) and
`desktop` 397 s. The slowest shard ended 10m44s after `changes` did. `unit` failed on one test in
that run (a heading missing from the decision record), having run all 5,232 tests; `coverage`
was therefore skipped. This is one run, and the spread between runners above applies to it too.

On `main`, #660's merge (run 51130743493, head e793607, success):

| Job | 3.12 | 3.13 |
|---|---|---|
| unit | 212 s | 227 s |
| service | 526 s | 349 s |
| statistical | 369 s | 618 s |

From the run's start to the end of `coverage` was 11m53s, under the 15 minutes #573 asks.

## The remote target tests and `sir_agents` (#574; 2026-12-23)

**Remote target tests.** Every process of the tests' stand-in host loaded every installed engine
and the HiGHS solver before it did anything: `python -m ithax.runs.remote_host remove` took 2.3
to 2.5 s with the test's `sitecustomize.py` and 0.6 s without. A run starts three or four such
processes. Now an engine is loaded when it is asked for, and the start takes 0.3 to 0.5 s.

The two versions side by side, `-n 2` each, on one WSL machine at a load of 9 to 11 on
6 threads; the sum of the tests' own times from the JUnit files:

| File | Before (e793607) | After |
|---|---|---|
| `test_remote_target.py` | 448 s | 181 s |
| `test_remote_host.py` | 44 s | 48 s |

Two shorter waits came after this measurement. With them, alone on the same machine at a load of
8 to 10, `test_remote_target.py` took 102 s (`-n 3`), against the 120 s #574 asks. Its earlier
figure of 363 s is from GitHub.

**`sir_agents`.** Its 100 replications run in four processes of 25, split in the test by
`first_replication`, as the adapter runs one scenario's replications in turn. A replication's
streams depend on its number alone, and `test_the_parts_of_a_case_are_the_whole_run` compares
the tables. It took 47 s at a load of 14, against 100 s alone in one process in the code review.

**The agent engine's randoms as one array.** The engine has drawn each step's numbers in one
call since #509, in the specified order. Measured on 1,000 agents and 2,000 steps (one seed, 14
rounds in turn, processor time), with the same counts every time:

| Draws | Best | Median |
|---|---|---|
| one array a step, read by element (as built) | 0.84 s | 0.87 s |
| one draw at a time | 1.13 s | 1.18 s |
| one array a step, read in lists of 2,000 | 0.86 s | 0.90 s |

The array saves a quarter. Reading it in lists saves nothing, so the engine is unchanged.

## What each part costs now (#574; 2026-12-24)

**`main`.** Job times of three pushes to `main` (completed less started, from the Actions API):

| Job | d183219, run 51533562211 | 3f868b2, run 51521869421 | 8594623, run 51506574883 |
|---|---|---|---|
| unit 3.12 / 3.13 | 178 / 264 s | 245 / 412 s | 252 / 408 s |
| service 3.12 / 3.13 | 476 / 380 s | 518 / 441 s | 358 / 360 s |
| statistical 3.12 / 3.13 | 433 / 594 s | 437 / 343 s | 427 / 347 s |

Every push ran all 85 statistical tests.

**The skip on a pull request works.** Of the 12 most recent `checks` runs on pull requests with
a statistical shard that finished, two hit the cache (51528937919 and 51526640744): "24 passed" in 101 to 174 s, jobs of 122 to 192 s. The other ten found
no pass with their key and ran "85 passed" in 319 to 641 s.

The files a statistical run opens in the repository were recorded with an audit hook in every
Python process (container, `-n 2`, "85 passed in 455.88s"). Beyond what collecting the tests
opens, it read no data file that the key leaves out. The key itself had three gaps, closed now: the
runner's system, the patch version of Python and `checks.yml`, which sets how the shard runs.

**`sir_agents`.** In the container: 49.96 s in its four processes, 86.6 s in one, at a load of
3 to 4 on 4 cores shared with other work. In the suite on GitHub, where its four processes share
4 cores with the other tests, 144.78 s on 3.12 and 116.99 s on 3.13 (run 51553352504, head
072ebea), against 164 s in the suite before.

**Remote target tests.** `test_remote_target.py` has 96 items now against 49 when #574 was
written (#686, #721 and #730 added tests of its new parts). In the same GitHub run its parts of
1 s or more added up to 303 s on 3.12 and 231 s on 3.13, of which 186 s and 144 s in the
functions that stood on 2026-12-17. The checked host and the short grace periods #574 asks for
came with #660; what was left was the start of the host's Python processes. `run`, `send` and
`remove` each loaded the model layer and the engines' interface, which only `check` uses. They no
longer do (`ithax.runs.exit_codes`), here and on a real host:

| In the container | Before | After |
|---|---|---|
| importing `ithax.runs.remote_host` | 0.365 s | 0.052 s |
| one run through the stand-in `ssh` | 2.92 to 3.16 s | 2.06 to 2.15 s |
| `test_remote_target.py`, `-n 2`, all 96 items | 225 s | 186 s |
| the 63 items of the 2026-12-17 functions | 147 s | 124 s |

#574's 120 s was set for the file's 49 items; at 96 the file is still over it.

**The agent engine's randoms** are one array a step already ("as one array", above); there is
nothing to change.

The shards now print every test part of 1 s or more (`--durations`), so the next measurement is
read from a run's log.
