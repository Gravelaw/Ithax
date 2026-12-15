# The palette's filters and order

## Status

Reading (reversible), 2026-12-15, M21, #272.

## Context

The M9 owner design review (choice 12) left the block palette's filters and sorting for
later; `docs/design/canvas-interactions.md` listed "sorting and filtering by date,
popularity or industry" as out of scope for Phase 1. #272 asks that the palette filter by
kind and by text, and sort, with end-to-end tests. Neither says which orders, or what
"popularity" or "date" would be measured by.

## Decision

- **Text** filters on a type's name, its id and its description from `GET /v1/schema`, so
  "stock" finds the store.
- **Kind** is a picker over the design system's groups: All kinds, Flow, Work, Resources and
  Other.
- **Order** is a picker: by kind (the groups, as before and the default), A to Z, or most used
  in this model first: the number of blocks of each type the open model holds, then by name.
  The last two are one list.
- Not built: "date" (a type has no date, and a per-user history of placed blocks would be
  stored state with no spec) and "industry" (the schema carries no industry tags). Popularity
  is read as use in the open model, which needs no stored state.
- The choices are not kept across visits; they reset with the screen.

## Consequences

- No `/v1` change and no new setting.
- If the owner wants "recently used" or industry tags, they need a source of data first: a
  stored history or tags in the component types.

## Dependencies added

None.
