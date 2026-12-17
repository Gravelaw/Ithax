# Studies are runs, surrogates are project files, calculators are stateless

## Status

Accepted, 2026-12-06. Judge decision (owner-delegated,
`docs/decisions/2026-12-03-judge-delegation.md`) on #430, which asked #234's item 6 again
before M24 and M26 start. Written on 2026-12-17 from the verdict on the issue: the verdict
was given on 2026-12-06 and no record was filed then. The owner may overrule it.

## Context

Owner decision #234 accepted items 1 to 5 and sent item 6 back "for a decision when each
milestone starts": where design studies, surrogates and calculators live in a project, and
their `/v1` routes and MCP tools. Spec 5 marked those sections Proposed and said not to
build them until the decision was recorded. #430 gave the options:

- Studies: S1, an experiment's `study` object, one run; or S2, files `studies/<id>.json`
  with their own routes.
- Surrogates: G1, `surrogates/<id>.json` in the project with their own routes; or G2, a run
  output.
- Calculators: C1, stateless routes; C2, inputs saved as `calculations/<id>.json`; or C3,
  C1 now and C2 only if the owner's use needs saved inputs.

## Decision

S1, G1 and C3, the recommended default, with these refinements.

- **Studies (S1).** A study is one run, as a search is, so cancel, the time limit, the
  manifest, the remote target and the run list apply with no new route.
  - `search` and `searches` keep loading and running. `study.kind: "optimize"` overlaps
    them by design. A file with both is refused with an issue code; nothing is migrated.
  - `study` is a format change: the next free minor, with a compat test. On a
    deterministic experiment it takes no `replications`.
  - Every kind writes one common `evaluations` table (inputs, outputs, half-widths), which
    the surrogate fit reads. A kind adds its own table only where `summary.study` cannot
    hold the result.
- **Surrogates (G1).** `surrogates/<id>.json`, read through the strict reader, refitted on
  load and never pickled. A surrogate keeps its id when its run is deleted, and the
  project's export carries it with no change.
  - Routes: `POST /v1/projects/{pid}/surrogates`, `GET` of the list and of
    `.../surrogates/{sid}`, `POST .../surrogates/{sid}/predict`, `DELETE`.
  - The fit accepts only a `done` run whose `study.kind` is `design`, reads it through the
    run store, stores the training runs in the file, and has a time limit (P22).
  - `{sid}` follows the identifier pattern.
  - MCP tools: `fit_surrogate`, `predict_surrogate`, `list_surrogates`, `get_surrogate`. A
    delete tool can wait for M28.
- **Calculators (C3).** C1 is built at M24: `GET /v1/calculators` and
  `POST /v1/calculators/{kind}`, stateless. C2 is built only if the owner asks;
  `calculations/<id>.json` is then additive and the C1 routes stay.
  - Each answer carries its citation and `issues`, never a raised error.
  - Inputs with units are converted on entry by the model layer's converter.
  - `life_data` takes inline times with a censored flag. Fitting from a project data column
    extends `POST .../data/{file}/fit` with an optional field.
  - MCP tools: `calculate` and `list_calculators`, one tool per route (C6).
- **Layers.** The study, surrogate and calculator code goes in packages the import contract
  lists, below `ithax.service`. MCP reaches them only through `ithax.service_protocol`.

## Consequences

- Spec 5 version 0.13 drops "Proposed" for item 6 in its warning, "People in models" (d),
  "Reliability and maintenance", "Design studies", "Surrogate models" and "Service and
  MCP", and lists the routes and tools.
- M24 and M26 are not blocked by #234. Each feature lands with a dated line in spec 5.
- #430 can be closed. The format minor for `study` is taken when M26 builds it.

## Dependencies added

None.
