# Mutation testing with mutmut 3.8.1, weekly, as a report

## Status

Accepted, 2026-12-04, M17. A reading of #249 (guide rule 5); reversible.

## Context

#249 asks for a weekly mutation-testing report on `src/ithax/model/` and
`src/ithax/strict_json.py`, published as an artifact, gating nothing, with the tool recorded
"in `docs/DECISIONS.md`" with its licence. That file is frozen (#244, judge decision on #289),
so the tool is recorded here, in the place the freeze names for Phase 2 decisions.

## Decision

- The tool is mutmut 3.8.1 (BSD-3-Clause, read from its PyPI metadata on 2026-12-04;
  released 2026-10-28). 3.9.0 and 3.10.0 are newer than two weeks. mutmut is the mutation
  tool in common use for pytest projects; it runs only the tests that cover each mutated
  function. Its own dependencies, as 3.8.1 declares them, with the licences their
  installed metadata states: click (BSD-3-Clause), coverage (Apache-2.0), libcst (MIT, with a
  few files derived from the standard library under the PSF licence), pytest (MIT),
  setproctitle (BSD-3-Clause), textual (MIT).
- It is installed only by `.github/workflows/mutation.yml`, pinned there, and is not in
  `uv.lock`: no check or product code uses it.
- `[tool.mutmut]` in `pyproject.toml` copies all of `src/` (the model imports the engine
  registry), mutates only `src/ithax/model/*` and `src/ithax/strict_json.py`, and runs
  `tests/model/`, `tests/properties/`, `tests/compat/` and `tests/test_strict_json.py`, with
  `benchmarks/`, `examples/` and `templates/` copied for the tests that read them.
- The workflow runs on Sundays at 04:41 UTC and by hand. mutmut makes 10,751 mutants of these
  paths; a local run on four workers, sharing the machine with other checks, tried 5,982 of
  them in 50 minutes (4,997 killed, 816 survived, 146 timed out, 23 with no tests), and the
  report for those took 8 minutes. So `mutmut run` runs under
  `timeout --signal=INT --kill-after=5m 190m`, inside a 200-minute step in a 240-minute job:
  SIGINT reaches mutmut itself, which stops its workers and keeps its results (review of PR
  #334; a step's own limit signals the shell, which left mutmut running), and a run cut
  short is still reported, its untried mutants counted as "not checked". When
  `mutmut results` cannot read a results file it fails; its exit status and error output go
  into the report, which is still published. Under
  CI the `ci` Hypothesis profile applies (derandomized), so a mutant's fate does not depend on
  random examples.
  `scripts/mutation_report.py` writes the counts by status and each mutant not killed, with
  its diff, to `mutation-report.md`, published as the artifact `mutation-report` (30 days)
  and summarised in the run's summary. No step fails on the score, and `checks.yml` does not
  run it.

## Consequences

The surviving mutants show where a wrong answer would pass the tests; acting on them is
ordinary test work, filed as issues when worth it. A mutmut upgrade is a change to the pin in
the workflow.

## Dependencies added

mutmut 3.8.1, BSD-3-Clause, in the mutation workflow only (see Decision for its own).
