# Build Specs 1 to 9

Nov 6, 2026 · @Akshay

## What is here

Nine build specs, one per tab, plus a build guide for coding sessions.
Each spec carries its own version and status line under its title.
Specs 0 to 4 were revised by the review of Phase 1 that the owner approved on 2026-11-16 (#101); spec 5 was detailed by its research session and council (#104, #241), with the defaults of its owner decisions applied on 2026-11-18; specs 6 and 7 were detailed by their research session and council (#121), with their ten owner decisions made on 2026-12-04 (#306 to #315).
The repository copy is the source of truth (2026-11-09 B2); sessions never write to the Claude Docs.
Specs 1 to 4 have a binding "Detailed specification" section each.
Each ends with acceptance tests that an AI coding tool can be held to.
Spec 0, the product brief, is a separate doc.

| Spec | Covers | Phase | Build after |
| --- | --- | --- | --- |
| 1 Model format and engine contract | The model file, units, validation, engine plugin interface, run targets, results | 1, closed as 1a | First |
| 2 Core engine | Process simulation, experiments, optimization, benchmarks | 1, closed as 1a | Spec 1 |
| 3 Desktop application | Engine service, API, interface, storage, packaging, hardware tiers | 1, closed as 1a | Spec 1, alongside spec 2 |
| 4 Content, learning and AI access | Templates, Learn and Build modes, plain-language findings, MCP server | 1, closed as 1a | Specs 2 and 3 |
| 5 Systems and design optimization | Agent-based, system dynamics, physical systems, multibody, design studies, surrogates | 2 | Phase 1 complete |
| 6 Physics platform | Geometry, meshing, materials, 3D viewer, coupling, annex structure | 3 | Phase 2 complete |
| 7 Physics and forces catalogue | Every physical effect, its standard model and its engine | 3 | Read with spec 6 |
| 8 Blending, generic modules and industry packs | Modules for blending, a recipe sheet, rule sets a user owns, packs for metals and paint. First draft | After the beta (M26b, M26c) | Its design note, #856 |
| 9 Add-ons | Optional engines installed from the app: catalogue, install, removal, a carried file. First draft | After release 1.0 (M51) | M35 |

Each new domain from M33 on has a spec of its own in `domains/`: [routing](domains/routing.md), a first draft (M33).

Phase 1 closes as Phase 1a, with release v0.1.0 (owner decisions F1 and F7, 2026-11-13).
Phase 3a, between Phases 3 and 4, is the performance phase (C4).
New items from specs 5 to 7 go to Phase 3, 3a or 4 (F3).
Spec 0 "Scope and build order" holds the full phase table.

## Research rule

Every spec has a "Research before building" section.
The coding assistant completes it before implementing that spec.

- **Output.** One short note per spec in the repository: question, finding, sources, decision.
- **Sources.** Engine documentation and source code first, then peer-reviewed papers, then forums.
- **Paywalled papers.** Publisher sites show abstracts freely; full text needs a subscription or an open-access copy.
  Research tools should use what the user is entitled to read and prefer open-access versions.
  If paywalled, then create a list of papers with doi or isbn code for references.
- **Spec wins or changes.** If research contradicts a spec, the spec is updated before code is written.
  Code never silently departs from the spec.
- **Test over reading.** Where a claim about an engine can be tested in an hour, test it.

## Choices made without asking

You asked for all specs at once, so I made these calls.
Each is easy to change now and costly to change after building starts.

| Choice | Where | Alternative |
| --- | --- | --- |
| Model file is JSON | Spec 1 | YAML, easier to hand-edit |
| Quantities written with units as text, such as "2 min" | Spec 1 | Separate value and unit fields |
| Optimization through HiGHS; Optuna for simulation-based search | Spec 2 | OR-Tools; SciPy |
| Engine service in Python with FastAPI | Spec 3 | Any local service framework |
| Interface in React with React Flow, packaged with Tauri | Spec 3 | Electron; a Qt desktop interface in Python |
| Linux first (owner decision B4, 2026-11-09). Windows runs natively: a preview before the beta, an installer in M27, and WSL 2 as the fallback (owner decision of 2026-12-25 on #848) | Specs 0 and 3 | WSL 2 only |
| Ten Phase 1 templates, listed by name | Spec 4 | Your own priority list |
| Findings written by fixed rules, not by a language model | Spec 4 | Assistant-written findings |
| Design studies on `scipy.stats.qmc`, SALib, Optuna TPE and `scipy.optimize`, with pymoo for NSGA-II (#233) | Spec 5 | OpenMDAO; Dakota |
| CalculiX as the first physics engine, with code\_aster as a cross-check (F18, #122) | Spec 6 | Code\_Aster first |
| Nine physics annexes, A to I; Phase 3's first milestones are M37 and M45 to M50, in the build guide | Spec 6 | Your own order |

## Limits of these drafts

- **Phases 1 and 1a are built.** Specs 1 to 4 were built from M1 to M16: the model format, all twelve block types, the experiment manager, optimization, the service and its API, the MCP tools, the interface, the ten templates, and the Linux package and AppImage, each against its acceptance tests and benchmarks (`docs/STATUS.md`).
  The first throwaway prototype's numbers survive in spec 2 as reference values only; `coffee_shop.json` is its one verbatim fixture.
- **Detail falls with distance.** Specs 1 to 4 are detailed to field level.
  Spec 5 is detailed from its research and council (#241).
  Specs 6 and 7 are detailed from their research and council (#121): a first engine of every annex but I was installed and run on a case with a known answer, and each section says whether it is Proposed or Open.
  Each spec got its detailed pass after its research items were done: one research session per spec, a small engine case run before its section is written, and an agent council (simulation, optimization, computational mechanics and software engineering) that expands the spec, each council report saved under `docs/research/` (owner decisions 2026-11-09 B9 and F3, 2026-11-13).
- **Engine assignments in spec 7 are partly confirmed.** Each row says whether its engine was tested on a known answer, ran, or was read about only (#121).
- **Performance targets are proposals.** Every time and size target is marked as proposed.
  Every phase keeps cheap performance budgets and regression checks, and the dedicated performance work is Phase 3a (C4); the values measured are baselines, not gates, until targets are set after Phase 3 (#206).
- **Technology choices were not re-researched.** The interface and service frameworks named in spec 3 are well-established options, but I did not check their current state.
- **Researched in #121:** injection moulding, acoustics, lubrication and precipitation in alloys now have rows in spec 7; acoustics has no milestone yet (#311).

## Changes in this version

- 2026-12-26 (#627): "What is here" names the folder of domain specs, with routing as its first.
- 2026-12-25: spec 9, add-ons, is added as a first draft, and the physics row names the guide's milestones (`docs/decisions/2026-12-25-every-domain-planned.md`).
- 2026-12-25, owner decision (#848; `docs/decisions/2026-12-25-native-windows.md`): the platform row says that Windows runs natively.
- 2026-12-25: spec 8, blending, generic modules and industry packs, is added as a first draft (expert council, `docs/research/council-2026-12-25/README.md`).
- 2026-12-24 (#577): "What is here" no longer repeats each spec's version, which its own title line holds, and says that the owner decisions of specs 6 and 7 are made.
- 2026-12-03, specs 6 and 7 version 0.3 (#121): the version line; the limits on detail and on spec 7's engine assignments; the physics engine row; the domains once not researched.
- 2026-11-18, spec 5 version 0.3 (#241): the version line; the design-study engine line, OpenMDAO replaced by the libraries of #233's default; spec 5 no longer structure only.
- 2026-11-16, the review of Phase 1 (#101; the owner approved the checklist `docs/research/phase-1-review.md` on 2026-11-16): the spec versions after the review; "owner to confirm" dropped from the source-of-truth sentence (2026-11-09 B2); specs 1 to 4 closed as Phase 1a, Phase 3a named, and new items from specs 5 to 7 placed by F3; the Windows row as the owner decided on 2026-11-16 (#207); the stale prototype limit rewritten as built; F3's method for specs 5 to 7; C4 and #206 for the performance targets.
  This section is new; earlier changes to this page are in `docs/DECISIONS.md`.
