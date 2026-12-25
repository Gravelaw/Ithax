# Resizable panes: what the design left open

## Status

Reading (reversible), 2026-12-24, M23i, #714. Builds the "Panes" of
`2026-12-23-interface-feel.md`.

## Context

`docs/design/design-system.md` "Panes" gives the limits, the divider, the size menu and the
keyboard, and asks for one optional settings key. Building it raised points it does not settle.

## Decision

- **The key** is `panes`, beside `interface` and not in it. `PUT /v1/settings` replaces
  `interface` whole, so a size saved with it could undo a theme chosen in another window. For
  the same reason "Restore all defaults" leaves the panes, and "Reset layout" resets only them.
- **A collapsed pane** leaves a strip in its own place, with its heading and an Expand button.
  The research note put the button in the top bar, which already wraps at 1024 px.
- **The problems list** is one line while it is empty, with nothing to open. It opens when
  problems arrive, unless the user collapsed it, as "Fix them to run" is of no use beside a
  hidden list. The drawing does not move when it opens, and the opening view leaves it room.
- **Its size menu** says Short, Standard, Tall, since it is a height.
- **The size menu** is the system's own list opened from an icon, so it needs no menu of ours.
- **No room.** The size asked for is kept and drawn smaller. A drag keeps what was drawn when
  it ended.
- **Data and Experiment** give their middle column 24 rem as well, where the window allows it.

## Consequences

Spec 3 "Service rules" and "Endpoints", the design system and `accessibility.md` say what is
built. `ui/src/panes/` knows nothing of the canvas, so the frame of M23a takes it as it is. The
plan's step card (22 rem) is not a pane.

## Dependencies added

None.
