# Panes lie over the drawing, and the opening view stays readable

## Status

Reading (reversible), 2026-12-26, M21c, #1064 and #1030. The owner decided the same day that the drawing takes nearly the
whole Model screen, before the beta (#1064); this record holds how.

## Context

At 1,280 × 800 the drawing has 46% of the window, because the palette, the side panel and the problems list are docked
round it (`docs/research/council-2026-12-26/ux.md`, AUX-1). The opening view fits the whole model however small its text
becomes, 5 to 8 px on several templates, and does not fit again when the window changes size (#1030).

## Decision

- **Nothing docks on the Model screen.** The drawing fills all but the rail and the top bar, and the strip, the side
  panel, the problems list and the answer card lie over it. So a pane that opens or is resized never resizes the
  drawing, and the view does not jump when a block is selected.
- **The strip is the default,** and a user who opens it to names has the names from then on (`panes.palette.collapsed`
  is `false`).
- **The side panel closes with the selection.** The model's facts, parameters and blocks table open from the project's
  name in the top bar.
- **The opening view stops at 11 px of text** and then shows the start of the flow, with a button that counts what
  lies outside. "Fit" and Ctrl+0 still show the whole model.
- **A view the user has not moved is fitted again** when the canvas changes size, or when a notice, the answer card, the
  problems list or the names of the block types come over a block. The side panel never zooms: the selected or focused
  item is moved clear of it, and of every other pane, at the same zoom.
- **Blocks grow to 212 × 96 px** without a change of any model file: the drawing spreads the stored places by 1.2 across
  and 1.5 down, as it already spreads them with the text size.
- **The answer card says only what a finding or the key measure says.** It has a next step only where a finding names
  the setting to change.

## Consequences

It amends, for the Model screen only:

- `2026-12-25-one-fit-for-the-canvas.md`: "Fit" and Ctrl+0 keep the one fit; the opening view and the fits the canvas
  makes by itself are the same fit with the floor of 11 px.
- `2026-12-24-panes-as-built.md` and point 3 of `2026-12-23-interface-feel.md`: the panes keep their sizes, menus and
  dividers, and lie over the drawing in place of beside it.
- `2026-12-25-the-drawing-grows-with-the-text.md`: the scale of the drawing has one factor across and one down.

A side panel can cover other blocks at the right of a full drawing while it is open. `ui/e2e/model-screen.spec.ts` and `ui/e2e/canvas-fit.spec.ts` hold the rules.

## Dependencies added

None.

### Added on 2026-12-26, as built

- **While the side panel is open, nothing that comes over the drawing fits it again.** The panel narrows the notices and
  the zoom controls, which then grow taller and would come over a block, so a selection could change the zoom under a
  drag. The selected item is moved clear instead, and the fit is looked at again when the panel closes.
- **The floor is 11 px to a tenth of a pixel,** so that a model which needs 10.99 px opens whole.
- **Zoom in, zoom out and a chosen problem** work about the middle of what the panes leave free.

### Added on 2026-12-26, the larger blocks

- **The model's own sizes stay 176 × 64,** so a block is drawn at 211.2 × 96, for the 212 above. Tidying up, snapping and what a drag stores work in the model's places; only
  the drawing is stretched, so a stored place reads the same in every version.
- **The least text of a process drawing is 13 px,** in place of 12, so the floor of 11 px lets it open smaller.
- **A panel that is open from the start,** as in a lesson, takes its room in the fits the canvas makes by itself, at any
  zoom above the floor, until it is closed. A panel that opens later still changes no zoom.

### Added on 2026-12-27, the answer card

- **Beside a panel that was open from the start,** as in a lesson, what comes over a block does fit the drawing again, for
  the answer card comes after the opening. The rule above holds for a panel that opened later.
- **The card scrolls, and its buttons stay in sight.** In a drawing under 17 rem high an open problems list goes first,
  and over a collapsed one the card is its buttons.

### Added on 2026-12-27, the plan and the outline

- **What a plan or the outline shows with its rows takes its own room** and does not lie over them: a table or a list of
  settings cannot be moved clear as a drawing can, so a pane over it would hide text. Both have at least 85% of the window until a run is done; the answer card then
  takes its own height. The rows keep at least 14 rem, and the screen scrolls where that leaves too little.
- **A chain's answer** is its last model's, named on the card, as in Results.
- **The outline's details** are there only while a row is selected. The rows are narrower then, and wide again when the
  row is let go with Close or Escape.
