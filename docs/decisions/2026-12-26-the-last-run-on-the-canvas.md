# The Canvas marks the last run on its blocks

## Status

Accepted, 2026-12-26 (M21a, #269). A reading (guide rule 5) of the design system's "After a run".

## Context

The design system says that the Canvas shows a run "when the Results of a run are open". Results
and the Canvas are two screens, so that is never the case. It also places the "Bottleneck" chip
above the block, where the marks of a change to review stand, and asks for items that move along
the lines, for which no run stores anything.

## Decision

1. The Canvas of a `process` model shows the project's newest `done` run, the one its side panel
   already gives as the last answer, until it is hidden. It reads `GET /v1/runs/{rid}/summary` and
   nothing more, and stores nothing in the model.
2. A block has marks when the run has an average of its busy share or its wait. The ring turns to
   `error`, beside the "Bottleneck" chip, on the block that the run's `bottleneck` finding names,
   and not by a threshold of the Canvas's own, so the Canvas and Results cannot disagree.
3. The marks stand in one row under the block. A run of several options shows one of them, picked
   in the bar that names the run.
4. Once the model has changed the marks stay, dashed, and the bar and each block's name say that
   they are from before the change. The service says whether it has (`model_changed`), asked again
   one second after the last change, so an undo to the model that ran brings them back.
5. Items moving along the lines, and with them "Pause flow", are not built.

## Consequences

A model that has run opens with the marks of that run on it. Hiding them holds until the Canvas is
opened again. Stockflow, agent and optimization drawings have no marks: their runs have no busy
share or wait of a block.

## Dependencies added

None.

### Added on 2026-12-26, inside the block (#1064)

Point 3 is replaced: the blocks are larger, so the marks stand inside them, the "Bottleneck" chip on the top edge, and a
source and a sink show their items (`2026-12-26-panes-over-the-drawing-and-a-readable-opening.md`). Of point 4, the marks
of a run from before a change are muted, and only the chip is dashed.

### Added on 2026-12-26, the answer card (#1064)

The bar is replaced by the answer card, which stands on the drawings without marks as well: stocks and flows and agents
have an answer too. It has no next step, since no finding names the setting to change; the side panel's own "Last answer"
stays for the reader who opened the model there.
