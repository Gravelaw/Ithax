# Ithax: guide for coding sessions

This file is a map (retrospective P8). The build guide, `docs/specs/build-guide.md`, holds the
rules, milestones, known gaps and procedures, and decides wherever this file is shorter.
Milestone status is in `docs/STATUS.md`, decisions in `docs/decisions/` (one file per
decision, `YYYY-MM-DD-<slug>.md`; `docs/DECISIONS.md` is the frozen Phase 1 log), specs in `docs/specs/`. Read the guide sections and the
spec your issue names.

## Commands

- Install: `uv sync --locked --extra dev` (a dependency change also needs `uv lock`).
- While working: `bash scripts/fast.sh` (lint, types, fast tests in parallel).
- Before every commit, and what CI runs: `bash scripts/check.sh`; judge it by its exit code.
  For a change to documents only: `bash scripts/check.sh docs` (AGENTS.md "CI").
- Subsets: `pytest tests/model`, `pytest -m benchmark`, `pytest -m template`;
  performance: `taskset -c 0-3 pytest -m perf`; package: `pytest -m package` after
  `python scripts/package_linux.py`.
- Interface: `cd ui && npm run check && npm run build && npm run e2e`.
- Both scripts use `.venv/bin/python` when it exists: the first `ruff`, `mypy` or `pytest`
  on PATH may be another install. Run single tools as `.venv/bin/<tool>`.

## Rules (the guide's session rules, short form)

1. Read the guide sections, the spec for your milestone, `AGENTS.md`, and
   "Coding sessions" in `docs/agents/rules.md` first.
2. Milestones in the order of the guide's table; the next starts when the current one's
   stabilisation ticket is closed, or beside it (three at most, each with up to 3
   agents; release 1.0's first and, until it is out, at most one for a new domain) when none depends on another and they change no file in common. Research notes before code (`docs/research/`); a
   new file format needs its decoder note first.
3. Tests before implementation. Acceptance rows tagged with the milestone are the gates;
   benchmarks are gates; rows marked "owner" are listed, not gated.
4. Never guess silently (guide rule 5): a blocking question is filed as an "Owner decision"
   GitHub issue before the work; a reversible reading is a record in `docs/decisions/` and is
   listed in one line under "Readings".
5. A decision that departs from a spec changes the spec in the same PR, with a dated line
   in `docs/specs/changes/<spec>/<issue>.md`; only a milestone's closing PR changes a version
   number, folding those files in. Never write to the owner's Claude Docs.
6. Wrap engines; never write a numerical solver. Calculators cite a formula and a published
   worked example.
7. Work starts from a GitHub issue. PRs: one purpose, under about 400 changed lines of
   product code, body from `.github/pull_request_template.md`. The orchestrating session
   merges (owner decision C10); a coding session never merges its own PR.
8. A second review finding of the same class in one PR: fix the whole class through one
   helper and add a check that catches the next one (guide "Review findings").
9. A count or CI result in the record is copied from a named command's output; a CI result
   with its run ID and head SHA.
10. End with a summary (in the closing PR and the GitHub milestone, not `docs/sessions/`: Built, Checks passing, Not
    verified, Decisions logged, Awaiting owner, Readings, Left), update `docs/STATUS.md`, and run
    `python scripts/knowledge_tree.py` for `docs/TREE.md`.
    A milestone closes after a fix-only stabilisation ticket (guide "Milestones").

## Rules the tools enforce (do not work around them)

| Rule | Enforced by |
|---|---|
| Randomness only through the spec 1 stream scheme (`ithax.model.streams`) | ruff TID251 |
| JSON read and written only through `ithax.strict_json` | ruff TID251 |
| Files replaced only through `ithax.files.atomic_write` | ruff TID251, `tests/test_conventions.py` |
| Folders removed only through `ithax.files.remove_tree` | ruff TID251 |
| Numbers checked with `strict_json.is_whole`, `is_number`, `whole_in`, `real_in` | `tests/test_conventions.py` |
| No input makes a loader raise; problems are issue objects with a code | `tests/properties/documents.py` lists every loader, `tests/test_document_kinds.py` finds one that is missing (routes: review) |
| A model file that loads keeps loading; `/v1` responses keep their fields | `tests/compat/` |
| `docs/DECISIONS.md` is frozen; a record in `docs/decisions/` only grows | CI job `decisions`, `tests/test_decisions.py` |
| Layers: model < engines < runs, templates, findings, calculators < service < mcp, launcher; MCP and the launcher reach the service only through `ithax.service_protocol` | `lint-imports` (`pyproject.toml`), in `scripts/check.sh` |
| Every `while True` names its bound (`# bound: ...`) | `tests/test_conventions.py` |
| No test waits by a fixed sleep (`# sleep:` says why one is not waiting) | `tests/test_conventions.py` |
| Warnings are errors; functions stay short | pytest `filterwarnings`, `tests/test_function_length.py` |
| Format, lint, types | hooks in `.claude/settings.json`, then `scripts/check.sh` |

## Conventions the tools do not check

- Python 3.12 or later; full type hints; mypy --strict over `src` and `tests`.
- Units are converted at load; no unit strings past the model layer.
- Engines write only inside their run folder.
- Every wait in `src` (`join`, `wait`, `communicate`, a queue's `get`) has a time limit, or a
  comment naming what ends it (P22).
- Each new dependency is recorded in a decision record with its licence.
- Commits: small, one purpose, `M<n>: <imperative summary>`, `specs: ...` or `docs: ...`.

## Skills (`.claude/skills/`)

- `pre-push`: the fast checks and the review classes, before the first push.
- `review-reply`: answer and resolve a review finding.
- `owner-question`: file a blocking question as an "Owner decision" issue.
- `close-milestone`: the checks, the session summary and `docs/STATUS.md`.
- `debug`: hand a bug that survived two fix attempts to the matching debug agent.

## Where things are

- `src/ithax/`: `model/` (schema, loading, validation, edits; `domains/`,
  one `Domain` for each kind of model), `engines/` (adapter, plugins
  `process/` SimPy and `optimize/` HiGHS), `runs/`, `service/`, `mcp/`, `findings/`,
  `templates/`, `calculators/`, `launcher/`; `tests/` mirrors `src/`.
- `ui/`: the interface (React, React Flow; its own `npm run check`). `desktop/`: the Tauri
  shell. `packaging/linux/`: the Linux package.
- `benchmarks/<case>/`, `examples/`, `templates/`: data with known answers.
- `AGENTS.md`: the short rules (environment, commands, milestones, debugging, CI).
  `docs/agents/rules.md`: the rules automated review follows, and "Coding sessions" with
  the working practice, merging main and the report format.
- `.claude/agents/`: debug agents per language, `architect` and `tester`.
- `docs/research/`, `docs/design/`, `docs/sessions/`, `docs/specs/`, `docs/retrospective/`; `docs/archive/` holds
  what a later plan replaced.

## Things the code does not show

- uvicorn re-raises SIGTERM and SIGINT after shutdown; cleanup must not rely on `finally`
  after `server.run()` (M6 bug, fixed at M9).
- Seeded simulation outputs are asserted exactly in a few tests; a numpy or simpy upgrade can
  change them. Upgrade dependencies in their own PR.
- Linux first (owner decision B4, 2026-11-09): keep the code platform-neutral as built;
  Windows packaging is deferred.
- Names were `lcsim` before #70; for one release the folders `lcsim` and the variables
  `LCSIM_*` are still read when the `ithax` ones are absent.
