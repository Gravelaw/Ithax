# Annexes B and I use the OpenFOAM Foundation line 14 only

## Status

Accepted, 2026-12-04, #121 (specs 6 and 7 research). Judge decision (owner-delegated) on #306, under `2026-12-03-judge-delegation.md`; the owner may overrule it. The issue's default would have applied on 2026-12-05.

## Context

Spec 6 0.3 asked which OpenFOAM line annexes B and I use: the trials ran Foundation 14 and ESI v2512 side by side, preCICE's OpenFOAM adapter builds only against ESI, and AdditiveFOAM 2.0 (annex I) needs Foundation. Options: A, Foundation 14 only, coupling with OpenFOAM waits; B, Foundation 14 plus ESI as a second engine for coupled runs; C, ESI only, dropping AdditiveFOAM. The judge read the issue text and the research notes at #303's head; spec 6 0.3 and the council's disposition (`docs/research/spec-6-7-council.md`) were not in a ref it could read.

## Decision

Option A.

Foundation 14 only; coupling with OpenFOAM stays Open. Never bundled; installed from the Foundation's signed apt repository; `process`, GPL-3.0-or-later read from `/opt/openfoam14/COPYING`; the package build, line and release in each manifest. AdditiveFOAM is built on the user's machine, with no prebuilt binary and no copied tutorial dictionaries. The licences page names OpenFOAM, the Foundation, Scotch and AdditiveFOAM (ORNL), with the OPENFOAM trademark acknowledgement, whose wording is verified first; no endorsement is claimed. Adding ESI is a new owner decision when the coupling milestone is scheduled. laserbeamFoam, directChillFoam and beamWeldFoam stay references.

The verdicts on #306, #307, #309 and #312 share one principle: Ithax's package distributes only what has a licence text that was read and recorded as redistributable; everything else is fetched by the environment manager from the upstream's own channel onto the user's machine, or is not used. They are not legal advice; each stays subject to the lawyer's review before the first public release (spec 1).

## Consequences

Applied in #319: Spec 6 "Coupling" (OpenFOAM coupling stays Open), "Engine installation" and the annex table; the licences page's names and trademark acknowledgement are a Phase 3 item (#322). The research record is `docs/research/spec-6-7-owner-decisions.md`.

## Dependencies added

None. Each engine, library or dataset gets its own record, with its licence and how it was checked, when an annex adopts it.
