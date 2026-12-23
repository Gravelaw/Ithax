# The interface's feel: states, elevation, motion, resizable panes and one chart theme

## Status

Accepted by the owner, 2026-12-23. The owner asked in the project thread for the design system and
tokens to be updated for fluidity, transitions, panes and charts, and then chose "Yes, right after
M23h" on the question "Build the new look and feel right after M23h?", whose text said that the
design in #700 is accepted, that its milestone runs next with the five problems from the journey
walks, and that M23a moves back one. Nothing is built yet.
Amends `2026-12-17-replan-milestone-order.md` and `2026-12-17-replan-canvas-milestone.md`: M23i goes
between M23h and M23a.

## Context

The owner asked whether the app feels fluid and premium, whether windows and panes can be
resized and moved, whether there is drag and drop where it helps, whether the charts are
beautiful, and how heavy it is on the mind. The session that wrote this record opened every screen
with a script at 1,280 x 800 in both themes with finished runs. Three research notes were written
from the code and from published sources:
`docs/research/spec-3-motion-and-transitions.md`, `docs/research/spec-3-panes-and-drag.md` and
`docs/research/spec-3-premium-feel-and-charts.md`. What they found:

- one CSS transition in the whole interface, on a property that never changes; no pressed state;
- no pane can be resized, though the design system said the problems list could;
- all seven dialogs are modal and fixed; the palette drag has no preview; no file drop;
- no chart has a tooltip or a transition, and the likely range on the bar charts has a contrast
  of 1.00 to 1.82:1 over the bar, where 3:1 is needed;
- Results shows every key number before its first chart.

## Decision

`docs/design/design-system.md` becomes version 3, and `docs/design/tokens.json` gains
its values. No colour, font, icon or shape of version 2 changes.

1. **States and elevation.** Six colour tokens and three elevation levels.
2. **Motion.** Four durations, three curves, one choreography table. No library. "Nothing moves
   while the user is editing" becomes "nothing moves by itself while the user is editing".
3. **Panes** resize and collapse in fixed places and are remembered per user. No docking and no
   floating windows: they add choices a beginner must make, and Figma withdrew its own.
4. **Charts** share one theme. The average with its likely range becomes a dot on a bar.
5. **Not taken:** glass and blur (slow in WebKitGTK, and no fixed contrast), imitation macOS
   window controls, springs and overshoot, pane or animation libraries.

## Consequences

- Building it is milestone M23i, between M23h and M23a in the guide's table (parent #716). Build
  order: the hidden likely range, the screens that stack by a media query at 200% text and a guard
  for dropped files (faults); states and elevation; motion for dialogs and the side panel; the
  chart theme; panes; palette preview, data file drop and row reordering; then what the journeys
  found (#693 to #697). Regrouping Results is #593 (M21a); regrouping Settings is not scheduled.
- The panes are built as a component apart from today's canvases, so that the Canvas frame of
  M23a takes them as they are and they are written once.
- Spec 3 changes in the pull requests that build it, not here: one optional key in
  `settings.json` for pane sizes (#714), and the sentence that says Results charts are bars, for
  the dot with its likely range (#713).
- In the Linux shell a dropped file does not reach the page until Tauri's own drop handler is
  turned off (`disable_drag_drop_handler()`), so #715 includes the shell.
- The interface does not read the new keys of `tokens.json` yet. The new colours reach the page
  as unused CSS variables.

## Dependencies added

None.
