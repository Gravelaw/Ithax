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
- **The recorded value is the median of a number's last seven nights**, and a number is compared
  from its fourth night on. With the last night's value alone, one fast night fails every
  normal night after it (the review of #668).
- **A number over the limit is held.** It is not added to its nights, that night or later,
  until it measures within 1.25 times its recorded value again. Adding it, or a later night just
  under the limit, would let a regression pass once it filled the median (the second review of
  #668). A held number fails each night it is over 1.5 times, and is listed when it is under.
- **When the new value is right**, the workflow is run by hand on `main` with `accept`: every
  held number starts again from what that run measures, over the limit then or not.
- **Times of `perf` are put on one footing** (`--reference`): each is divided by the time of a
  fixed loop of plain Python on the same machine, just after the checks. GitHub gives a job
  machines of different speed, and a median cannot tell a slower program from a slower machine.
- **Recorded and not compared:** the times of `fit_column`, and the two tests that reach a first
  result in an offline container. The figures are below. The checks' own limits still hold.
- **Noise.** An increase below 0.02 s, 20 ms, 1 µs, 10 MiB or 10 kB never fails, whatever the
  ratio, nor one below 1 s in a test's own run time: the records are rounded to about these
  sizes, and 0.001 s to 0.002 s is no regression.
- **A failure** of any job opens the issue "Nightly: a performance, package or benchmark run
  failed", or comments on it while it is open.

### The trial's numbers

Run 51132262460, attempts 1 and 2, both on `306b4ab`; the numbers are in
`tests/nightly_trial.json`, and `tests/test_nightly.py` runs the rule on them.

- `perf`, as measured: the second machine was faster, by 1.2 to 1.3 times for most times. The
  spread (the larger over the smaller) reached 2.53 for `fit_column`, 1,048,576 values,
  `family_s weibull`, and 1.85 for its `whole_fit_s`. No other time spread more than 1.32, and
  no size or memory peak more than 1.07.
- Divided by the time of a step in `test_instant_steps.py`, which is nearly plain Python and
  stands here for the reference loop, the 41 times other than `fit_column`'s were 0.79 to 1.01
  of each other. `fit_column`'s still differed by up to 1.93, so no one factor fits it.
- `package`: twelve of the fourteen tests spread by at most 1.20. The two in an offline
  container spread by 1.61 and 2.91. The cause was not looked for.
- With the rule above no normal night fails, in any order of the two. On a like machine a
  slowdown just over 1.5 times fails; of the 104 compared numbers, 95 fail on either machine
  once they are 1.75 times slower. One more needs up to 1.9
  times, the canvas times 2 to 2.3 and the style sheet's compressed size 2; three `package`
  tests of under 0.3 s need a second.

### Three more runs, with the reference loop

Run 51362306899, attempts 1 to 3, all on `2cf8b594`; the numbers are in
`tests/nightly_three_machines.json`. The loop took 0.0830 s, 0.1258 s and 0.1007 s, so the
machines differed by 1.5 times.

- `perf`, as measured: the 41 compared times spread by up to 1.72, and 23 of them would have
  failed on some order of these machines. On one footing they spread by up to 1.44 (the canvas's
  `open_ms`), and none fails in any order. Sizes and memory peaks spread by at most 1.02.
- `package`: the twelve compared tests spread by at most 1.27. The two that are not compared
  spread by 1.17 and 1.34 this time.
- 98 of the 104 compared numbers fail on each of the three machines once they are twice as slow,
  and 95 at 1.75 times. Just over 1.5 times is caught on every machine for 28 only: a smaller
  slowdown than about 1.75 times can pass on a night with a fast machine.
- 1.44 is close to the limit, so a false alarm is still possible. A run by hand tells one from a
  slowdown.

## Consequences

- The guide says "its last recorded value". The recorded value is read here as the median, and
  the times of `perf` as those on one footing. The guide's line is not changed: a rule is
  changed once the owner approves (D18). Proposed: "fails when one is more than 1.5 times its
  recorded value, the median of its last seven nights".
- Two runs are few. The artifacts give the spread over more nights, from which a number can be
  added to or taken off the ones not compared.
- A cost that grows slowly is never reported, since the median
  moves with it; the artifacts show it.
- The cache can be evicted. The next three runs then record every number without
  comparing it, and the first says it is new.

- The first trial (run 51132262460, on `306b4ab`) passed `package` and `benchmarks` and failed
  `perf`: the service's idle memory after a run was 298.1 MiB, over its 300 MB (286.1 MiB)
  target, and 298.2 MiB in the second attempt. It was
  296.4, 296.0 and 292.3 MiB in run 51362306899. The nightly run fails on this until the service or the target changes.
  Issue #658 has it.

## Dependencies added

None. The actions used are those of `checks.yml` and `fuzz.yml`.

2026-12-24: the owner approved the proposed wording. The guide (row M23h and "Performance measurement
protocol") now names the median of the last seven recorded nights, so the first point of
"Consequences" no longer holds (#683).

2027-01-02: a number now fails when it is over the limit in two runs in a row, and the first time it
is listed and held (#1011). By the reports of the runs on `main` from 2026-12-23 to 2027-01-02, 9 of
30 of `perf` and 2 of 28 of `package` had a number over the limit, and no known answer was wrong.
The two of `package` were tests that unpack the archive, 1.5 to 1.7 times slower on two of GitHub's
machines. Most of the others were one click or one drag on the Canvas, which is timed once. A queue
that took 0.68 s instead of 0.39 s was timed with the garbage of other tests, until #1096. With this
rule 2 of these runs fail, both for that queue. A slowdown that stays is reported one run later.
The guide's wording was approved by the owner (D18), so this change of it is Claude's reading and
is named to the owner. A number that was held when this rule came counts as over the limit in the
run before.
