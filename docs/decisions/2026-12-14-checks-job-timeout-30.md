# The `checks` job's time limit is 30 minutes

## Status

Accepted, 2026-12-14, M22 (#497). Reading (reversible), at the orchestrating session's
request. Changes, for the `checks` job only, the 20 minutes that `docs/DECISIONS.md`
("2026-11-13 · M12 · Retrospective PR 1: CI design and code-shape rules (#99; P3, P21)")
set for `checks` and `interface`. The `interface` job keeps 20.

## Context

`checks` runs `scripts/check.sh` (format, lint, types, import layers, the whole suite with
coverage, then the sshd tests) on Python 3.12 and 3.13. It now reaches its 20-minute limit and
is cancelled, which fails `all-green` on PRs whose changes are fine. #497 lists three
cancelled `checks (3.12)` jobs: #486 at 8a06490, twice; and #496 at 446659a, cancelled in the
sshd stage, after the full suite and its coverage report had passed.

The last ten `checks` runs on `main` (from the Actions API, job start to end) took
8.8 to 17.5 minutes on 3.12 and 8.4 to 18.4 minutes on 3.13; run 49356745209 took 12.3 and
18.4. So 3.13 came within two minutes of the limit, runner load moves a job by a factor of
two, and the slower of the two is not always 3.12. Since then `checks (3.12)` has passed the
limit on `main` itself: runs 49362561997 and 49362632498 were cancelled at 20.25 and 20.23
minutes, while their `checks (3.13)` jobs passed in 11.6 and 13.0 minutes.

## Decision

1. `timeout-minutes` of the `checks` job is 30. The limit is there to stop a hung job
   (GitHub's default is 360 minutes), not to bound the suite's time: 30 still stops a hang
   well before the default, and leaves about 12 minutes over the slowest green run measured.
2. This does not widen a test's bound to get green (`AGENTS.md` "Coding sessions"): no test
   changes, and why the suite under coverage is this slow is measured next, as a research
   note under #497 (coverage's tracer per Python version, for example `COVERAGE_CORE=sysmon`).
3. If a green `checks` job on `main` takes more than 25 minutes, that is reported on #497
   rather than met with another raise.

## Consequences

A hung `checks` job holds a runner up to 10 minutes longer. A PR whose suite has grown past 20
minutes is no longer cancelled; the research note decides whether the suite, coverage or the
job split should change.

## Dependencies added

None.
