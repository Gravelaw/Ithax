# Material data is admitted by licence class, with a source and licence on every value

## Status

Accepted, 2026-12-04, #121 (specs 6 and 7 research). Judge decision (owner-delegated) on #312, under `2026-12-03-judge-delegation.md`; the owner may overrule it. The issue's default would have applied on 2026-12-05.

## Context

Annexes D and E need flow-stress curves, transformation data and alloy databases, which are mostly proprietary; the research found an ODbL Fe–C database and CC BY flow-stress sets (`docs/research/spec-7-open-material-data.md`). Options: A, accept CC0, CC BY, NIST non-SRD, and ODbL and CC BY-SA in their own files; B, CC0 and CC BY only; C, no bundled data. The judge read the issue text and the research notes at #303's head; spec 6 0.3 and the council's disposition (`docs/research/spec-6-7-council.md`) were not in a ref it could read.

## Decision

Option A, narrowed.

CC0, CC BY 4.0, ODbL 1.0 with DbCL 1.0 and NIST non-SRD accepted; CC BY-SA not admitted now; NIST SRD, self-use, unread terms and paywalled tables refused. Every value carries source with locator, licence with version, read and checked. The CC BY, ODbL and NIST rules, the Fe–C database on MatCalc's `mc_fe` subset, Naraghi only after the owner confirms its CC BY statement in a browser, the calculators' rules on tables, worked examples and compliance claims, and roll data user-supplied: all as spec 7 "Material data" now says.

The verdicts on #306, #307, #309 and #312 share one principle: Ithax's package distributes only what has a licence text that was read and recorded as redistributable; everything else is fetched by the environment manager from the upstream's own channel onto the user's machine, or is not used. They are not legal advice; each stays subject to the lawyer's review before the first public release (spec 1).

## Consequences

Applied in #319: Spec 7 "Material data" and "Machine elements". Awaiting the owner: confirming Naraghi et al. (2014)'s CC BY statement in a browser before its file is admitted. The research record is `docs/research/spec-6-7-owner-decisions.md`.

## Dependencies added

None. Each engine, library or dataset gets its own record, with its licence and how it was checked, when an annex adopts it.
