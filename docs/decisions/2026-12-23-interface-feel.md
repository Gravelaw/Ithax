# The interface's feel: states, elevation, motion, resizable panes and one chart theme

## Status

Reading (reversible), 2026-12-23. The owner asked in the project thread for the design system and
tokens to be updated for fluidity, transitions, panes and charts. The owner has not yet
confirmed the choices below; the pull request that adds this record asks for that. Nothing is
built.

## Context

The owner asked whether the app feels fluid and premium, whether windows and panes can be
resized and moved, whether there is drag and drop where it helps, whether the charts are
beautiful, and how heavy it is on the mind. Every screen was opened at 1,280 x 800 in both
themes with finished runs, and three research notes were written:
`docs/research/spec-3-motion-and-transitions.md`, `docs/research/spec-3-panes-and-drag.md` and
`docs/research/spec-3-premium-feel-and-charts.md`. What they found:

- one CSS transition in the whole interface, on a property that never changes; no pressed state;
- no pane can be resized, though the design system said the problems list could;
- all seven dialogs are modal and fixed; the palette drag has no preview; no file drop;
- no chart has a tooltip or a transition, and the likely range on the bar charts has a contrast
  of 1.00 to 1.82:1 over the bar, where 3:1 is needed;
- Results shows every key number before its first chart.

## Decision

`docs/design/design-system.md` becomes version 3 (proposed), and `docs/design/tokens.json` gains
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

- Building it is a milestone of its own, for the owner to place in the guide's table. Proposed
  order: the hidden likely range, the Data screen at 200% text and a guard for dropped files
  (faults); states and elevation; motion for dialogs and the side panel; the chart theme;
  panes; palette preview, data file drop and row reordering; Results and Settings regrouped
  with M21c. Panes go in the Canvas frame of M23a, so they are written once.
- Remembering pane sizes needs one optional key in `settings.json`: spec 3 changes in the pull
  request that builds it, not here.
- The interface does not read the new keys of `tokens.json` yet. The new colours reach the page
  as unused CSS variables.

## Dependencies added

None.
