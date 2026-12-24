# The checks in parallel jobs, coverage on one Python, benchmarks skipped when their inputs passed

## Status

Accepted, 2026-12-22, M23h. Reading (reversible), for #573, #574 and #575, from the code review
of 2026-12-17 (`docs/research/reassessment-2026-12-17/code.md`, "CI speed plan").

## Context

The `checks` job ran `scripts/check.sh` whole, under coverage, once per Python, and took 16 to
31 minutes; its limit went from 20 to 45 minutes in two days (#497, #540). The issues ask for
the suite in parallel jobs with coverage combined and reported by package, coverage on one
Python, no rerun of the lint inside the suite, cheaper statistical and remote tests, e2e on
more than one worker and cached Rust builds, with no test removed.

## Decision

- `scripts/check.sh` keeps running everything when called alone, and gains stages that CI runs
  as jobs: `lint`, `shard unit|service|statistical [--cov]` and `coverage`. The shards together
  are the suite once: `service` is `tests/runs`, `tests/service`, `tests/mcp` and
  `tests/launcher`; `unit` every other folder; `statistical` the `benchmark` and `template`
  tests of every folder. `tests/test_hooks.py` checks that partition from the script itself.
- `checks` is a matrix of Python 3.12 and 3.13 by the three shards. Coverage is measured on
  3.13 only, in `unit` and `service`; the job `coverage` combines the two files, gates at 99%
  as before and prints coverage by package (`scripts/coverage_packages.py`). The statistical
  tests run without coverage, so the unit and service tests alone have to hold the 99%.
  `[tool.coverage.run] relative_files`
  lets files measured in different folders combine.
- Inside `check.sh`, `ITHAX_CHECK_SH=1` skips the test that reruns `fast.sh --lint`.
- On a pull request, the statistical shard leaves out the benchmarks when a push to `main`
  passed them with the same inputs: a GitHub cache entry, keyed on a hash of
  all of `src/`, `benchmarks/`, `examples/`, `templates/`, the test folders that hold
  benchmarks, the top-level tests, `scripts/check.sh`, `pyproject.toml` and `uv.lock`. #574
  named only the engine, runs and model code, but a benchmark in `tests/runs/test_sketch.py`
  also imports `ithax.findings` (review of #660), so all of `src/` is hashed: a change to the
  service alone reruns the benchmarks, which costs minutes.
  `tests/test_workflows.py` follows the imports of every benchmark file and fails on an input
  the key leaves out.
  Every push to `main` runs them all and records the pass. The templates always run. This
  adds no nightly run: every merge to `main` runs everything.
- The remote target tests answer a host check that passed from a per-worker table after its
  first real run (a refused check always runs), and the stall tests shorten
  `REMOVE_WHEN_STOPPED_S`, which the stop bound reads, to 1 s.
- e2e runs on three Playwright workers; Playwright's browser download is cached by
  `ui/package-lock.json`. `desktop` and `package` cache `tauri-driver` and `desktop` caches the
  Rust build. `package` takes `ui/dist` and the shell from `interface` and `desktop` through
  `--prebuilt`, so it now waits for both.
- `all-green` needs `lint`, `checks` and `coverage` as it needed `checks`; the path filter and
  the `docs` lane are unchanged. `tests/test_workflows.py` fails when a test outside the
  `docs` lane reads a path a docs-only change may change.

## Consequences

- A red shard names the part of the suite that failed; coverage by package names the package
  that dropped.
- Not done here, and left on #574: `sir_agents` on four workers and drawing the agent engine's
  per-step randoms as one array. Both change the agent engine (`src/ithax/engines/agent`), not
  CI, and its run is a memory-gated serial loop; each needs its own PR.
- The check follows imports and the top-level folders a test names; an input read in another
  way (an environment variable, a path built from parts) is not seen by it. `main` still runs
  every benchmark on the merge.

## Dependencies added

New GitHub actions, for CI only, pinned to a major version as the others are
(docs/DECISIONS.md, 2026-11-06 · M0): `Swatinem/rust-cache@v2` (MIT,
github.com/Swatinem/rust-cache; the tag checked with `git ls-remote` on 2026-12-22), and
`actions/cache@v4` with its `restore` and `save` parts and `actions/download-artifact@v4` (MIT,
github.com/actions). No Python or npm dependency.

### Added, 2026-12-24 (#574)

The key of a benchmark pass also names the runner's system (`ImageOS`) and Python's whole
version, and hashes `.github/workflows/checks.yml`: each can change a benchmark's result or how
it runs, and none was in it, so a pull request could have skipped on a pass taken under another.
Any of them changing, a missing cache or a partial match runs the benchmarks. The shards print
their test parts of 1 s or more. Measurements: `docs/research/ci-checks-job-time.md`.
