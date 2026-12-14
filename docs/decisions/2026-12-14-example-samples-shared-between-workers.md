# The 300-replication example samples are built once per test session

## Status

Accepted, 2026-12-14, M22 (#497). Reading (reversible), at the orchestrating session's
request (option A of the choice it was offered). Test-only and POSIX, under owner decision
B4 (Linux first).

## Context

`test_each_example_agrees_with_its_theory_at_300_replications` takes its samples from the
module fixture `long_runs`: 300 replications of the three-machine line and the warehouse,
each run with a pool of `WORKERS` (up to 4) processes. Under pytest-xdist a module fixture is
built in every worker that gets one of its 14 tests. With `-n 4` it was built four times,
16 processes on 4 cores (`docs/research/ci-checks-job-time.md`).

The usual fix, `@pytest.mark.xdist_group` with `--dist loadgroup`, does nothing with the
pinned pytest 9.2.0 and pytest-xdist 3.8.0. xdist rewrites `item._nodeid`, and pytest 9.2's
`Node.nodeid` returns `str(self._id)`. `--dist loadscope` would schedule the whole suite by
module. A session fixture is also built once per worker.

## Decision

1. Under xdist, the first worker to take an exclusive `fcntl.flock` builds the samples and
   writes them (`ithax.files.atomic_write`, `ithax.strict_json.encode_json`), and the others
   wait for the lock, then read them (`read_json_file`, checked to the built shape).
   `shared_long_runs` in `tests/engines/process/test_example_models.py` does this.
2. The file is keyed by everything the samples depend on in one session: each example
   file's bytes (its experiment and seed included) and the replication count
   (`samples_key`). It lives only in the session's own temporary root, the parent of the
   worker's `getbasetemp()`, so no other session's file is ever read.
3. It is written whole while the lock is held, so a reader finds it complete or not at all.
   The wait has no time limit: the builder releases the lock when it finishes, or when its
   process ends, which closes the file.
4. A session that is not an xdist worker builds the samples itself and writes nothing. A
   worker is told by its config's `workerinput`, not by `PYTEST_XDIST_WORKER`: a pytest
   started inside a worker inherits that variable, and its temporary root's parent is shared
   by every session and never cleaned (review of #510).
5. The test's statistics do not change: the same runs are made, once.

## Consequences

`-n auto` builds the samples once instead of once per worker. Measured in one 4-core
container on Python 3.12.13:

- `python -m pytest tests/engines/process/test_example_models.py -k 300_replications
  --durations=5 -q -p no:cacheprovider -n 4`: before (main at d4029e4), four setups of
  116.6 to 117.6 s and "14 passed in 120.59s"; after, four setups of 31.9 s (one build, three
  waits) and "14 passed in 35.09s".
- `python -m pytest -n auto -q -p no:cacheprovider --cov=ithax --cov-report=`, the suite
  `scripts/check.sh` runs: before (d4029e4), "7015 passed in 521.99s"; after (on d4029e4 with
  this change), "7019 passed in 479.57s". That is one run each, so runner noise is in the
  42 s difference.

A test run on Windows under xdist would fail to import `fcntl` in this fixture; Windows is
deferred (B4). If pytest-xdist's `loadgroup` works
again in a later release, a mark can replace this.

## Dependencies added

None.
