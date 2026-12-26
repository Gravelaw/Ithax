# On the Model screen the drawing takes nearly the whole window

## Status

Accepted, 2026-12-26, by the owner: "Yes, build it before the beta", chosen on a card that asked whether the Model
screen gives the drawing nearly the whole window. It answers the first of the two points that
`2026-12-26-adversarial-council.md` left to the owner.

## Context

The drawing has 46% of the window at 1280×800, and four templates open with text of 7 to 8 px
(`docs/research/council-2026-12-26/ux.md`, AUX-1 and change 1). Two side panes take 528 px, one of them empty until
something is selected.

## Decision

- **The drawing takes about 88% of the window.** Block types become a slim strip, and the answer appears on the
  drawing (#1064).
- **It joins M21c, before the beta.**

**Readings (reversible):** #1030 is fixed with it; the strip opens to names; the model's facts and parameters go behind the project's name;
Experiment and Fidelity go into Run's menu, as the mock `docs/design/preview/model-screen.html` shows. The mock is a
static picture, not a specification: M21c writes spec 3's acceptance row and the design files first. The answer
card says only what a finding says.

## Consequences

- The fixed places of the panes (`2026-12-23-interface-feel.md`, point 3; `2026-12-24-panes-as-built.md`) change on this screen. M21c amends that record's
  rules in the design files.
- Lessons, browser tests and wireframe 01 that name the palette or the side panel change with it.

## Dependencies added

None.
