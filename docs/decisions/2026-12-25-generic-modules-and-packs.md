# Generic modules are built once, and an industry is a pack of data on top

## Status

Accepted as the direction, 2026-12-25, from the owner's question: "If we are planning ithax to cater to
multiple industries and workflows, why not focus on building industry generic and specific modules ?"
The design is a draft in spec 8 and is settled by the note of #856 before any code. Reading
(reversible): metals first and paint second, from the order in which the owner sent examples.

## Context

The owner asked how Ithax handles mixing that is not linear, for paint, chemicals, copper, steel and
zinc, noted that each smelter blends its own way, and asked whether new canvas modules are wanted.
The council found that SCIP already solves such blends, that no formula can be typed in the app, and
that a pack cannot be built today: there are no sub-models, and an outside package cannot add a block.

Three ways were weighed:

| Way | For | Against |
|---|---|---|
| Separate modules for each industry | Each speaks its own language at once | The same blender written and tested five times; faults differ by industry |
| Generic modules only | Least work | A chemist or a smelter planner does not see their work in it |
| **Generic modules with packs on top** | One tested core, each industry's words and data | Needs sub-models first, and a rule that packs hold no code |

## Decision

- Six generic modules for blending: material, stockpile or tank, blender, property rule, quality limits,
  and demand or feed. Each expands into today's model format; no solver is written.
- An industry pack is data: words, units, example rules with a source, templates, sample data, lessons.
- An organisation's own rules are a file the user owns, never part of a module or a pack.
- An industry gets engine code only when no wrapped engine expresses its science within a stated error.
- Order: formulas and parameters in plans (M26a), sub-models (M23b), modules and the recipe sheet (M26b),
  rules learned from trials (M26), then packs (M26c).

## Consequences

- Spec 8 is new, and specs 0, 2 and 4 point to it.
- A module for the timing of vessels, piles and bins waits for scheduling (M31). Uncertain assays wait for parameters in plans.
- Outside packs wait for the owner's answer on contributions (#131).

## Dependencies added

None.
