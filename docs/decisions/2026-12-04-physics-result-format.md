# Physics fields are VTU files in SI, served by four routes under a run

## Status

Accepted, 2026-12-04, #121 (specs 6 and 7 research). Judge decision (owner-delegated) on #314, under `2026-12-03-judge-delegation.md`; the owner may overrule it. The issue's default would have applied on 2026-12-05.

## Context

Spec 6 0.3 proposed VTU per output time with a `.pvd` index and region arrays, and four routes for the viewer: the index, the surface, an array and a probe. Options: A, as proposed, each route with an MCP tool; B, VTKHDF; C, XDMF with HDF5 (meshio failed on mixed quadratic meshes in the trial). The judge read the issue text and the research notes at #303's head; spec 6 0.3 and the council's disposition (`docs/research/spec-6-7-council.md`) were not in a ref it could read.

## Decision

A variant of option A.

Fields in SI under `runs/<rid>/fields/`; routes under `/v1/runs/{rid}/` with the array route at `fields/arrays/{array}`; the binary contract (little-endian Float32 in the surface's point order, a surface id, decimation over the limit); the JSON contract (strict_json, 404s, a point cap, no new codes); MCP tools for the index and probe only; compat records; a round trip of overlapping regions before the text binds; slices and the multibody preview not covered; Ithax's own `.frd` reader, with neither ccx2paraview nor meshio as a dependency.

## Consequences

Applied in #319: Spec 6 "Results and viewer", "Spec 1 edits when this lands" and the acceptance rows. The text binds only after the overlapping-regions round trip through PyVista (#322). The research record is `docs/research/spec-6-7-owner-decisions.md`.

## Dependencies added

None. Each engine, library or dataset gets its own record, with its licence and how it was checked, when an annex adopts it.
