# What "a file a docs-reading test opens is outside the list" means in the lane check

## Status

Accepted, 2026-12-23, M23h. Reading (reversible), for #573.

## Context

#573 asks that "a test in the lane fails if a file a docs-reading test opens is outside the
list". The list is the path filter `light` of `.github/workflows/checks.yml`. The lane's tests
also open files that are not documents: the workflows, `scripts/`, the tests' own sources. A
change to one of those runs every job, which is right.

## Decision

`tests/lane_files.py` records what each test of the lane opens in its own process, while its
module is imported and while it runs. The test fails when it opened a Markdown file of the
repository that the list leaves out. Such a file is added to `light`, or to `FULL_RUN` in that
module with the reason. `FULL_RUN` holds `tests/decisions_fixtures/`, which is a test's data.
The one test that opens every tracked file, for merge conflict markers, is left out by name.

Files other than Markdown are not judged. `docs/specs/` and `docs/design/` are in `light` and
taken out again by `heavy` on purpose, so they pass.

## Consequences

- With `outside_the_lane` in `tests/test_workflows.py` both directions are checked: a test
  outside the lane that reads a document, and a document outside the list that the lane reads.
- A file that only a child process or a fixture opens is not seen.

## Dependencies added

None.
