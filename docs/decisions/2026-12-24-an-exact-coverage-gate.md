# The coverage gate is not rounded, and marked tests measure the processes they start

## Status

Accepted, 2026-12-24, M23h (#748). Reading (reversible): what "at or above 99%" in the build
guide means, and which processes count.

## Context

coverage rounds the total to `precision` decimals before it compares it with `--fail-under`, and
`precision` was its default, 0. So `main` passed the gate of 99% with 98.57%: 222 lines and 133
branches missed of 24,902. The same command with `--precision=2` failed. The largest gaps were
in code that runs only in a process of its own (a search's driver, a run's worker, the reader of
a run's table), which the tests do run and the test process's coverage does not see.

## Decision

- `precision = 3` in `pyproject.toml`, which both `coverage report` (CI's job `coverage`) and
  pytest-cov (`scripts/check.sh` without a stage) read. One line or branch is now 0.004% of the
  total, and the rounding at most 0.0005%, so it cannot carry a total over the gate.
  `tests/test_hooks.py` runs the gate's own command on 99% exactly and on one line less.
- A test marked `measures_children` has the Python processes it starts measured
  (`tests/child_coverage.py`): coverage's documented `COVERAGE_PROCESS_START`, set for that test.
- Not coverage's `patch = ["subprocess"]`, which measures every process of every test: the
  `service` shard then took 483 s instead of 366 s on the 4-core development container. With the
  mark on the tests that reach the code above it took 376 s.
- No `sigterm` setting: it would put a handler of coverage's in processes whose end by SIGTERM is
  what the tests check.
- The rest of the gap is closed by tests of behaviour that had none. No line is excluded.

## Consequences

- Code that runs only in a child counts as missed until a test that reaches it has the mark.
- A killed process writes no data, so what only a killed process runs stays missed.

## Dependencies added

None.
