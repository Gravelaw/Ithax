# An edit that brings in a later key raises the file's format minor

## Status

Accepted, 2026-12-05, M19. Reading (reversible), made on the review of PR #387.

## Context

Spec 1 "Versioning" says a file of an older minor keeps its version when edited (owner to
confirm). M19 adds component settings and a component type in newer minors (`arrival_rate`
0.8, `patience` 0.11, `assemble` 0.12, a failure's `per_unit` and `preventive` 0.13, `speed`
0.14). A file at an older minor that the Canvas edits to add one of them failed the schema
pass with E100 at the new key, so the edit was refused with E180, and the interface has no
action that raises a file's version.

## Decision

When an edit brings in anything a later minor added that the file's minor does not have (a
top-level or nested key, a kind of value, a component type or setting), `apply_edits` raises
`format_version` to the lowest minor, never above the reader's, at which the schema's
version gates report nothing. The gates are the one source of what each minor added
(`schema.newer_minor` probes them), so a key added later is covered when its gate is. Otherwise the file keeps
its version, as before. A file that already held such a feature below its minor before the
edits is left to the schema pass, so its own problem is named.

## Consequences

An older project can use each M19 construct from the Canvas. The raised file opens only in
a reader of that minor or later, which is what the new key needs anyway. Spec 1
"Versioning" says so in place of "keeps its version when edited".

## Dependencies added

None.
