# What a lesson leads to, and how long it takes

## Status

Accepted, 2026-12-27. Reversible readings (guide rule 5) made while building #598, whose design is
in `2026-12-17-ux-redesigns.md`.

## Context

A lesson ended with "Try another lesson" and nothing else, and every card said 10 to 20 minutes,
numbers that nobody had worked out. #598 asks for a next step and for the real time.

## Decision

- **Every template names the lesson that follows it, or `null`,** and a package without the key is
  refused, so a new template cannot be left out of the order by oversight. No two lessons lead to
  the same one and none leads back, which `tests/templates/test_templates.py` checks.
- **The order is one path for each kind of model**, from the simplest: coffee shop, how many
  machines, three-machine line, machine breakdowns, clinic, inventory, warehouse; product mix,
  transport plan, staff rota; drug infusion, epidemic. The delivery day stands alone: the
  Model screen does not draw a routing model yet. The first three are spec 4's; the rest is
  a reading. The last of each path leads to nothing, and Results then offer Home as before.
- **`minutes` follows a rule**: the lesson's words at 150 a minute, half a minute for each step to
  look at what it is about, half a minute for each of the two runs, and two minutes for the
  exercise's choice and answer, rounded up. The lessons take 7 to 11 minutes by it. The test
  computes it, so an edited lesson cannot keep an old time. It is an estimate, not a time measured
  with learners.
- **"Change it yourself" takes the place of "Back to the model".** Both opened the Canvas; one
  kept a finished lesson open there. A finished lesson has nothing left to show on the card, and
  before "Change it yourself" is pressed the Model screen still has it.
- **"Start again" makes a new project** and leaves the earlier one alone, since the learner may
  have changed it on purpose. "Resume the lesson" then opens the newest.

## Consequences

A template added by another milestone needs `next` and a `minutes` that keeps the rule, or its
tests fail. The names of the links on Home say which lesson they are for, as "Resume the lesson"
does.

## Dependencies added

None.
