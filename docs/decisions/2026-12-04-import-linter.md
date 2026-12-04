# import-linter checks the import layers

## Status

Accepted, 2026-12-04, M17. Retrospective P16 item 3, part of the owner-approved M17 row; the
choice of tool is P16's.

## Context

The layer order (model < engines < runs, templates, findings < service < mcp, launcher) was
checked only in review (`CLAUDE.md`, "Rules the tools enforce"). P16 proposed import-linter
with a layers contract and a forbidden contract for the MCP server, the second to be added
once the MCP server no longer loads the run manager (item 2,
`2026-12-04-service-protocol-module.md`).

## Decision

- `pyproject.toml` `[tool.importlinter]`: a layers contract over `ithax.mcp | ithax.launcher`,
  `ithax.service`, `ithax.runs | ithax.templates | ithax.findings`, `ithax.engines` and
  `ithax.model` (the `|` siblings may not import each other, checked against 2.17), with
  P16's one ignored import, `ithax.model.loading -> ithax.engines.registry`; and a forbidden
  contract: `ithax.mcp` and `ithax.launcher` import none of `ithax.service`, `ithax.runs` and
  `ithax.engines`.
- `scripts/check.sh` runs it after mypy, through the project's interpreter, so CI runs it
  too; a broken contract exits 1 (checked by adding an import of `ithax.runs` to
  `ithax.mcp.limits`).
- `CLAUDE.md` names the tool for the layers rule.

At the change both contracts are kept: 103 files, 368 dependencies, 1 ignored import.

## Consequences

The ignored import goes once the installed engines are passed into the loader.

## Dependencies added

A development dependency only (the `dev` extra), not shipped in the Linux package. Licences
read from PyPI's JSON on 2026-12-04, the licence field or the classifier:

| Name | Version | Licence |
| --- | --- | --- |
| import-linter | 2.17 | BSD-2-Clause |
| grimp (its dependency) | 3.20 | BSD-2-Clause |
| click (already locked) | 8.5.1 | BSD-3-Clause |
| rich | 15.0.0 | MIT |
| markdown-it-py | 4.3.0 | MIT |
| mdurl | 0.1.2 | MIT |

`uv lock` added import-linter, rich, markdown-it-py and mdurl, and upgraded nothing.
