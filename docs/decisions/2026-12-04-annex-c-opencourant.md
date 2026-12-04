# Annex C waits for a formal OpenCourant release and an open-reader starter

## Status

Accepted, 2026-12-04, #121 (specs 6 and 7 research). Judge decision (owner-delegated) on #309, under `2026-12-03-judge-delegation.md`; the owner may overrule it. The issue's default would have applied on 2026-12-05.

## Context

The OpenCourant trial used the released package, whose starter links Siemens's proprietary reader libraries; the open reader did not read the decks Ithax writes. Options: A, never download the released package, and start annex C only with an open-reader starter after a formal release; B, accept the released package downloaded by the user; C, defer annex C and look for another explicit engine. The judge read the issue text and the research notes at #303's head; spec 6 0.3 and the council's disposition (`docs/research/spec-6-7-council.md`) were not in a ref it could read.

## Decision

Option A.

No released OpenCourant package through Ithax, and no build linking Siemens's libraries, in CI either. Annex C starts only when a formal release and an open-reader starter that reads Ithax's decks both exist, checked with `readelf -d`, with H3D off and every `extlib` licence read. Ithax does not repair the open reader. Annex D's explicit restart waits with annex C; its Kratos remeshing does not, but follows #307. If the gates fail when annex C would be scheduled, a new owner decision chooses a fallback. The trial's use of the released package stays as recorded history.

The verdicts on #306, #307, #309 and #312 share one principle: Ithax's package distributes only what has a licence text that was read and recorded as redistributable; everything else is fetched by the environment manager from the upstream's own channel onto the user's machine, or is not used. They are not legal advice; each stays subject to the lawyer's review before the first public release (spec 1).

## Consequences

Applied in #319: Spec 6 annex table, "Engine installation" and "Research before building". The trial's use of the released package stays as recorded history. The research record is `docs/research/spec-6-7-owner-decisions.md`.

## Dependencies added

None. Each engine, library or dataset gets its own record, with its licence and how it was checked, when an annex adopts it.
