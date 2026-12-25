# A change to documents only runs the light docs job, the specs and the design included

## Status

Accepted, 2026-12-25, M23i. Owner decision: "Makes no sense to run full PR test if only wordings,
knowledge base or md files are getting changed" (#775). Extends the path filter of 2026-12-21.

## Context

The path filter in `checks.yml` skipped the full run for most documents, but counted
`docs/specs/` and `docs/design/` as code because tests read them. A change to the wording of a
spec therefore ran every job: #759, #760, #762 and #763 changed one spec each, and in all four
the jobs `checks`, `interface`, `desktop` and `package` ran. Skipping these files by path alone
would let a spec drift from the code: `tests/service/test_routes.py` compares spec 3's endpoint
table with the application, and three MCP test files read spec 4.

## Decision

- `docs/specs/`, `docs/design/`, `ui/README.md` and `tests/compat/models/README.md` count as
  documents. A pull request that changes only documents runs `changes`, `docs`, `decisions`,
  `all-green` and `pr-title`.
- `docs/design/tokens.json` stays code, because the interface is built from it. So do the
  templates' `lesson.md` files, which the app shows and the template tests check. `LICENSE` moves
  to code: the interface and the Linux package ship it, and an end-to-end test reads it. The Markdown
  files in `tests/decisions_fixtures/` are test data.
- The job `docs` runs `bash scripts/check.sh docs`: ruff and the tests that read documents, now
  with the design tests, spec 3's route tests and the MCP tests that read spec 4. A session runs
  the same command before it pushes a change to documents only.
- One route test is left out: the one that every row of the endpoint table has a request test.
  Alone it starts all of `tests/service`. The others hold the table equal to the application's
  routes, so a document that passes them cannot change its answer.
- The trials of specs 5 and 6 no longer run for a change to their Markdown files.
- `all-green` stays the one required check. It always runs, so nothing waits on a skipped job.

## Consequences

- `tests/lane_files.py` fails any test outside the job that opens a document, however it writes
  the path. What a fixture or a child process opens is not seen there; `tests/test_workflows.py`
  reads the sources for it, through chains of helpers, and those of the interface, by the usual
  ways of writing a path. `tests/mcp/tool_table.py` holds the reader of spec 4's table for this.
- The review of a pull request is unchanged (guide "Merge readiness").
- A pull request with one line of code still runs everything.

## Dependencies added

None.
