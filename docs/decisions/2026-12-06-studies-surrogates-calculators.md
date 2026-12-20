# Studies are an experiment's study object, surrogates are files, calculators are stateless

## Status

Accepted, 2026-12-06. Judge decision (owner-delegated,
`docs/decisions/2026-12-03-judge-delegation.md`) on #430, written down on 2026-12-17: the
verdict was a comment on the issue and had no record (the plan-and-spec review of 2026-12-17,
finding F10, `docs/research/reassessment-2026-12-17/plan-and-specs.md`). The owner may
overrule it.

## Context

#234 accepted items 1 to 5 of spec 5's format and adapter additions and sent item 6 back
"for a decision when each milestone starts": where design studies, surrogates and calculators
live in a project, and their `/v1` routes and MCP tools. #430 asked it on 2026-12-06 with
these options:

- Studies: S1, an experiment's `study` object that runs as one run; S2, separate
  `studies/<id>.json` files with their own routes.
- Surrogates: G1, `surrogates/<id>.json` in the project with their routes; G2, kept with the
  run they were fitted from.
- Calculators: C1, stateless routes; C2, inputs saved as `calculations/<id>.json`; C3, C1
  now, and C2 only if the owner's use needs saved inputs.

The recommended default was S1, G1 and C3.

## Decision

S1, G1 and C3, with the judge's refinements (the comment of 2026-12-06 on #430 is the full
text):

- **Studies (S1).** An experiment's `study` object with a `kind` (`sweep`, `design`,
  `sensitivity`, `optimize`, `uncertainty`), beside `search` and exclusive with it: a file
  with both is refused with an issue code. A study is one run, with `engine/study-<n>`
  subfolders and a `study` section in `summary.json`; no new route. `search` and `searches`
  are unchanged and nothing is migrated. `study` is a format change that takes the next free
  minor version with a compat test. Every kind writes one common `evaluations` table.
- **Surrogates (G1).** `surrogates/<id>.json` through the strict reader, refitted on load and
  never pickled (E431). Routes `POST` and `GET /v1/projects/{pid}/surrogates`, `GET` and
  `DELETE .../{sid}`, `POST .../{sid}/predict`. A fit accepts only a `done` run whose
  `study.kind` is `design`, stores its training runs in the file, and has a time limit. MCP
  tools `fit_surrogate`, `predict_surrogate`, `list_surrogates` and `get_surrogate`.
- **Calculators (C3, building C1).** `POST /v1/calculators/{kind}` takes inputs and returns
  the answer with its citation and its `issues`, never a raised error; `GET /v1/calculators`
  lists the kinds. MCP tools `calculate` and `list_calculators`. Nothing is stored; saved
  inputs (C2) are built only if the owner asks, and are then additive. Inputs with units are
  converted on entry by the model layer's converter. Fitting life data from a project data
  column extends the existing fit route with an optional field.
- **Layers.** The study, surrogate and calculator code goes in packages the import contract
  lists, below `ithax.service`; MCP reaches them only through `ithax.service_protocol`.

Reasons, in short: a study as one run gets cancel, the time limit, the manifest, the remote
target and the run list with no new route; a surrogate file keeps a stable id when its run is
deleted and exports with the project; stateless calculators are the smallest thing that
reproduces each worked example.

## Consequences

- M24 and M26 are no longer blocked by #234 item 6. The guide's M24 and M26 rows name the
  routes instead of "decided first".
- Spec 5's sections "Design studies", "Surrogate models", "Reliability and maintenance" and
  "Service and MCP" still say "Proposed"; they become "Specified (#430)" in the spec-drift
  change that follows the replan, and each part lands with a dated line in spec 5.
- #430 is closed with this record's path.

## Dependencies added

None.
