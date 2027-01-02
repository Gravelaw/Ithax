# Spec 8: Blending, Generic Modules and Industry Packs

> Version 0.1 · first draft from the expert council of 2026-12-25 and the owner's requests of the same day · working copy in the repository (source of truth) · changes are listed under "Changes in this version".

Many industries mix materials bought from many places into something that must meet limits.
A paint maker, a copper smelter and a steel shop ask the same question in different words.
Ithax builds the shared parts once, as generic modules, and puts each industry's words, data and example rules on top, as a pack.

> **Warning: not built.** Every section here is a draft for the design note of #856, and none may be built before that note is accepted.
> What runs today: a plan with formulas, written in the model file or by an assistant and solved by SCIP (spec 2 "Nonlinear optimization").

## Scope

- **In:** blending and recipes as plans; the generic modules; rule sets; industry packs; rules learned from trials, with M26.
- **Out:** the timing of vessels, piles and bins, which is scheduling (M31); mixing as physics, such as shear and heat (spec 6); colour matching; any claim that a recipe complies with a law.

## Words used here

| Word | Meaning |
| --- | --- |
| Module | A drawn part with a few settings that expands into today's model format. It holds no engine code |
| Pack | A folder of data for one industry: words, units, example rules, templates, sample data and lessons. It cannot run code |
| Rule set | One organisation's own limits, ratios and formulas, saved as a file the user owns |
| Property | A measured value of a material, such as copper content, density or viscosity |

## Three layers

| Layer | Holds | Who writes it | May it hold code? |
| --- | --- | --- | --- |
| Engine | HiGHS, SCIP, SimPy and the rest | Outside projects, wrapped by Ithax | Yes, wrapped (guide rule 7) |
| Generic module | Material, stockpile, blender and so on | Ithax, tested once | No: an expansion into the model format |
| Industry pack | Copper, steel, zinc, paint | Ithax first, others later (C9) | No: data only |

**When an industry gets engine code.** Only when no wrapped engine expresses its science within an error that a published case states.
Different names, units, limits or formulas are never a reason.

**A file never needs its pack.** A model keeps the expanded parts and the module definitions it uses, so it opens and runs where the pack is not installed.

## The generic modules

| Module | The user sets | Copper concentrate | Steel charge | Paint |
| --- | --- | --- | --- | --- |
| Material | Lots, cost, amount on hand, properties | Concentrate from a mine | Scrap grade, alloy | Pigment, binder, solvent |
| Stockpile or tank | Least and most amount, what it may hold, mixed or kept apart | Port pile, bin | Scrap bay | Premix tank |
| Blender | Inputs, share limits, losses | Blending unit | Furnace charge | Mixer |
| Property rule | By mass, by volume, a formula, or, from M26, learned from trials | Copper, iron, sulphur by mass | Carbon, copper by mass, with yield | Density by volume; viscosity by formula |
| Quality limits | Least, most, and a ratio of two properties | Iron to silica, arsenic at most | Residual copper at most | Hiding, viscosity, volatile content |
| Demand or feed | An amount or a rate, and the share each source gives | Smelter feed, share of each bin | Heat size | Batch size |

The materials and limits in this table are examples of what a user would enter, not values that Ithax supplies.

**What makes a blend nonlinear.** With one mixing step and properties that add by mass, a blend is a linear plan, and HiGHS proves it best.
It turns nonlinear when a tank mixes lots and is then drawn for several uses (the pooling problem), or when a property follows a formula.
The app says which of the two it met and that SCIP will solve it.

**What the answer may claim.** "No other blend within these limits does better, for the rules as entered" is said only when the solver proved it.
Otherwise the answer is "good plan found, not proven", with the gap in words.

**In a simulation.** A process model gains the stockpile, which fills and empties at a rate over time (M24a, #851); the other five are for plans.
A plan and a simulation are two models that a chain can join (M26a), and not one file run by two engines.

## The rules are the user's

Each smelter blends its own way, so a limit is never built into a module or hidden in a pack.

- A rule set holds limits, ratios, shares and formulas, each with a name, a unit and an optional source.
- It is saved as one file, used in several projects, and two rule sets can be compared on the same materials.
- A pack's rules are marked "example value" with their source, and the app asks for the user's own before it calls an answer theirs.
- A rule that no plan can meet is named, with the smallest change that would make a plan possible (#826).

## The recipe sheet

A second view of the same model for people who think in ingredients.

- One row for each ingredient: share, cost, density and the user's own columns.
  The total is held at 100%.
- An ingredient may be "absent, or between 2% and 8%".
- Mass and volume are named and never mixed.
  The sheet asks whether the goal is cost per kilogram or per litre, because they give different recipes: in the council's paint they were 0.296 and 0.357 of latex.
- Each property stands beside its limit, with the room that is left.
- Rounding to a batch or a pack size checks every limit again.

## Rules learned from trials (M26)

Most properties of paint, food or concrete have no formula.
The rule comes from 10 to 100 trials (#858), and the next trials are chosen to teach the most (#859).
Fits use scikit-learn, and no fitting code is written here (guide rule 7).
The error shown is that of trials held out, with repeats kept together.
An answer outside the tested range is refused or marked.

## The copper case

Cheng and others (2020, Computers & Chemical Engineering 140, 106919, CC BY 4.0) schedule vessels, port piles, a blending unit, bins and a smelter.
It is the test of whether the modules are enough.

| The paper has | Covered by | Missing |
| --- | --- | --- |
| Limits on elements, and on ratios of elements | Quality limits | Nothing |
| Bins that feed at once, each within a share range | Demand or feed | Nothing |
| Limited piles, unit and bins | Stockpile | Nothing |
| A pile or the blending unit is not filled and drawn at once | Not a module; a script wrote it out as a plan, and it loads and solves today | A module for timing, with M31 |
| Order and time of each transfer over 10 days | The same | The same |
| A nonlinear plan solved in two steps, linear then nonlinear | SCIP takes the whole plan, but slowly | The two steps as one run, or a starting plan (#852) |
| Uncertain assays, handled for the worst case | Not a module | Parameters in plans (#835), then M26 |

**What a first trial gave** (2026-12-25, `main` 8bd1b88, through the engine; not yet repeated as a benchmark, #854).
The paper's small case fits today's format: 1,601 variables, 150 of them yes or no, and about 4,200 constraints.
Solved whole, SCIP reached 4,297.7 k$ after 25 minutes, with a gap of 225%.
A linear version first, with its yes and no choices then fixed by a script for SCIP, gave 10,290.1 k$ in about 150 s.
The paper's best is 10,253.8 k$, but the two are not comparable yet: the trial's linear bound is 0.35% above the paper's, so its model is slightly looser, and the cause is not found.

## Packs

| Pack | First templates | Known answer | State |
| --- | --- | --- | --- |
| Metals | Copper concentrate blend; steel charge; zinc concentrate blend | The paper's small case for copper. None chosen yet for steel and zinc | First, a reading of the owner's examples |
| Paint and coatings | An emulsion at least cost; a coating learned from trials | None published was found for a full paint recipe; an independent search checks the first | Second |
| Later | Refinery, food, cement, healthcare, warehousing | To find | Each waits for a named user |

A pack is not called ready until one person who does that work has used it on their own numbers.

## Research before building

- [ ] The design note: how a module expands, how a pack is laid out, and what sub-models (M23b) must offer (#856).
- [ ] A published or independently checked case for a steel charge and for a zinc blend, whose licence allows the repository to hold it.
- [ ] The copper paper's small case against its published result (#854).
- [ ] The speed of SCIP on blends of 20 to 80 ingredients: the council's runs gave good plans without proof.

## Acceptance tests

Drafts.
Each gets its test's name when its milestone starts (guide rule 10).

| Milestone | Check |
| --- | --- |
| M26a | The council's paint and Haverly's first problem are built from a blank plan in the app, with the answers of their files |
| M26a | Haverly 1 to 3 give 400, 600 and 750, each proven |
| M26b | A blend built from modules and the same blend written by hand give the same plan and the same cost |
| M26b | A model made with a pack opens and runs where the pack is not installed |
| M26b | Two rule sets are compared on one set of materials, and the page names the limit that costs the most |
| M26 | The six coefficients of NIST's yarn mixture are reproduced |
| M26c | Each pack's templates give their known answers, and a pack that holds a program file is refused |

## Changes in this version

- 2026-12-25, version 0.1: first draft, from the expert council (`docs/research/council-2026-12-25/README.md`) and the owner's requests on blending and modules (`docs/decisions/2026-12-25-generic-modules-and-packs.md`).
