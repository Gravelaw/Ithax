# A component of a type the domain has not is drawn

## Status

Reading (reversible), 2026-12-25, M23a, #582, #585, #586.

## Context

Spec 3 "A domain the Canvas cannot draw" planned that a component of a `process` model whose type no
installed adapter has is listed beside the canvas and not drawn. The review of the stock-and-flow
canvas (PR 977) found that a component which is not drawn cannot be chosen, and so neither read,
changed nor deleted, while its problem (E120) stops every run.

## Decision

- **It is drawn on every canvas**, with its id and its type: a block on the queue canvas, as it
  always was, and a dashed item on the stock-and-flow and agents canvases.
- **It is chosen, moved, changed and deleted as any item is**, and choosing its problem chooses it.
- **The planned list beside the canvas is not built.**

## Consequences

Spec 3 no longer plans the list. #582 has nothing left to build.

## Dependencies added

None.
