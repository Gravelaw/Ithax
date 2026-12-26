# One format number for each pre-release

## Status

Accepted, 2026-12-26, M35 (#903), from the expert council's second round, whose findings the owner asked to
have built. Where the numbers are kept is a reading (reversible).

## Context

Each new setting took the next global minor of the model format and edited `migration.py`, `schema.py` and three
tests. Two milestones that each added a setting always collided
(`docs/research/council-2026-12-25/coverage/lanes.md`, LAN-1). Format 0.18 is in `v0.2.0-alpha.1` and
`v0.2.0-alpha.2`; 0.19 to 0.23 have come since, and no pre-release holds them yet.

## Decision

- **The first addition after a pre-release takes the next minor, and later ones share it** until the next
  pre-release. An addition made now takes 0.23.
- **`PRE_RELEASES` in `ithax.model.migration` lists each pre-release with its format version.** The closing pull
  request that a pre-release is made from adds the row; `FORMAT_VERSION` may be at most one minor above the last.
- **A setting's minor is its `since` in the catalogue** (`ithax.model.catalogue`), beside what it takes. The
  tables `NEWER_SETTINGS` and `NEWER_TYPES` of `schema.py` are gone.
- **Tests read `FORMAT_VERSION`** and do not repeat its value.

## Consequences

- A build between two pre-releases may refuse a file that a later build of the same minor wrote, with E100 at the
  key it does not know. No published build does.
- A file written at any earlier minor still loads (`tests/compat/`).

## Dependencies added

None.

Added 2026-12-26: this supersedes, in `2026-12-04-m19-format-shapes.md`, the line that every
addition takes the next free minor.
