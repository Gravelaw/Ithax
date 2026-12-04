# The nightly fuzz run: 20,000 examples per property test, failures filed as one issue

## Status

Accepted, 2026-12-04, M17. A reading of #248 (guide rule 5); reversible.

## Context

#248 asks for a scheduled workflow that runs the property tests in `tests/properties/` "with a
much larger example count, within a stated time limit", that opens or updates an issue carrying
the failing example on failure, and that does not gate PRs. It names neither the count, the
schedule, nor how the issue is found again.

## Decision

- A new Hypothesis profile, `nightly`: 20,000 examples per test (200 times a PR run's 100),
  no deadline, and `print_blob`, so each failure prints the `@reproduce_failure` line that
  replays it. `thorough` (2,000) stays for runs by hand.
- A test that sets its own example count does so through `properties.profiles.examples(n)`:
  `n` in a short profile, at least the profile's count in `thorough` and `nightly`. A literal
  `max_examples=` overrode the long profiles, so three tests stayed at 60 and 300 examples at
  night (review of PR #331); `tests/test_conventions.py` now fails on one.
- `.github/workflows/fuzz.yml` runs it at 03:17 UTC each night and by hand, on four xdist
  workers, with a 30-minute limit. It took 110 s on four workers here on 2026-12-04, so the
  limit leaves room for the tests to grow.
- Its limits stop it cleanly (review of PR #331): pytest runs under
  `timeout --signal=INT --kill-after=2m 20m`, so a hang ends the test step, not the job, and
  the report still runs; the step's limit is 25 minutes and the job's 30. A test running past
  10 minutes has every thread's stack written to the log (pytest's own `faulthandler_timeout`;
  no new dependency, where pytest-timeout would be one), and the report shows it. The issue
  step runs on `failure() || cancelled()`.
- Hypothesis's example database (`.hypothesis`) is kept between runs in the Actions cache,
  saved even when the run fails, so a failing example is tried first the next night.
- On failure, `scripts/fuzz_report.py` turns pytest's output into the issue body: the run's
  address, the failing tests, and each failing example with its replay line, or the output's
  last 60 lines for any failing test without an example. A test that found several distinct
  failures prints them as an exception group, whose lines start with `|`; each is read. The
  workflow comments on the open issue titled "Fuzz: a property test failed", found by a
  search of open issues, or opens one.
- `checks.yml` does not run it, and `all-green` does not need it.

## Consequences

A failure found at night is reported once and then followed up on one issue until that issue
is closed. The job needs `issues: write`; the rest of the workflow only reads.

## Dependencies added

None.
