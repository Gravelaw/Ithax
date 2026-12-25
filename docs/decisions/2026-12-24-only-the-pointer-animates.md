# Only an answer to the pointer animates

## Status

Accepted, 2026-12-24, M23i. Reading (reversible).

## Context

`docs/design/design-system.md` "Motion tokens" says that undo, redo, paste, load, a theme change and
anything started from the keyboard do not animate (#712). A style sheet cannot know what started a
change. The choreography table (`docs/research/spec-3-motion-and-transitions.md`) also left four
points open.

## Decision

1. The root element says whether the last act was the pointer's (`data-by`, set in
   `ui/src/theme/motion.ts`). Without it every motion token is 0, in the same rule as Reduced and
   Off, so no single animation has to know. A key other than a modifier, a change of theme and the
   start of the page clear it. A change that comes later, such as a finished run, follows the last act.
2. The side sheet travels its whole width, since the table says it slides "from its edge"; `shift`
   is for notices, the problems list and the results card.
3. `visibility` may be in a transition, for the closing side sheet only. It does not move anything:
   it hides the sheet once it is away, so the focus cannot enter it.
4. The canvas view glides when its buttons, a chosen problem or a lesson's step move it: a new row in
   the table. A jump makes the user look for the place again.
5. On the graph's canvas, notices lie over the drawing at the *overlay* level, as "Elevation"
   says. In a row of their own they moved the whole canvas each time one came or went.

The interface has no menu or tooltip of its own, only the browser's, so there is none to animate.

## Consequences

- `design-system.md`, `canvas-interactions.md` and the choreography table say the above.
- Every end-to-end test but `ui/e2e/motion.spec.ts` runs with reduced motion, so that no
  accessibility check reads half-faded text.
- A block at the very top of the view can lie under a notice until it is dismissed.
- 2026-12-25 (#890): a mouse that moves counts as the pointer's act, not its press alone, once
  500 ms have gone since the key, the change of theme or the start of the page. The tokens are
  inherited, so `data-by` restyles the whole page (4,732 elements with 200 blocks, about 21 ms),
  and the first press waited for it. What follows: a run started from the keyboard may show its
  results in motion when the mouse has moved since.

## Dependencies added

None.
