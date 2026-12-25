# The drawing grows as a whole with the text size

## Status

Reading (reversible), 2026-12-25, M23a, #586 (review of PR #978).

## Context

An item's size is in `rem`, so it grows with the text-size setting (`docs/design/accessibility.md`
"Text size"). The places a model holds are canvas pixels, and were drawn as those pixels at every
text size. At 200% text the blocks of a queue model lay over each other, and the states of an agent
model touched, with no arrow to be seen between them. Spec 3 "Layout" asks that nothing overlaps
at any text size Settings offers.

## Decision

- **A place is for 100% text and 100% zoom.** The canvas draws it multiplied by the text size, for
  every notation, so that the distances grow with the items. What a pointer does is divided by it
  before it is written, so the file holds the same places whatever the text size.
- **The grid grows too:** a step is still 8 px of a place.
- **The first view fits the whole drawing as before,** so at 200% text its zoom is lower. The items
  and the room between them keep their proportions, and zooming in shows them at the full text size. The least zoom, 20%, is divided by the text size, so
  a model that fits at 100% text fits at 200%.

## Consequences

A drawing made at one text size looks the same at another. `ui/src/canvas/graph/textScale.ts` holds
the two conversions; `docs/design/accessibility.md` and spec 3 "Positions" say the rule.

## Dependencies added

None.
