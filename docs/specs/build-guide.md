# Build Guide

Version 2.6, 2026-12-27.
The version is raised once per milestone, in its closing PR (rule 6).

This tab tells a coding session how to turn the specs into software: where things go, what order to build in, and what to do when a spec is unclear.
The repository's `CLAUDE.md` is a short map that points here, so every session starts from it; milestone status is in `docs/STATUS.md` (retrospective P8, 2026-11-14).

## Session rules

1. **Read first.** Before any work, read this guide and the spec for the current milestone.
2. **Milestones in order; others beside it only where they do not collide.** A session builds one milestone.
   The next starts when the current one's stabilisation ticket is closed, or beside it, at most three at a time, when none depends on another or changes the same files.
   Until release 1.0 is out, it is served first: it may take all three places, and the domains after it at most one; then "Lanes" below applies.
   At most 3 agents run inside each milestone.
   A part that must change a shared file waits for the other's changes to merge (owner decisions, 2026-12-17 and 2026-12-25, and the owner's instruction of 2027-01-02, `docs/decisions/2026-12-17-one-milestone-at-a-time.md`, `docs/decisions/2026-12-25-m24-beside-m23i.md`, `docs/decisions/2026-12-25-new-domains-start-now.md`, `docs/decisions/2027-01-02-three-tracks-for-release-1-0.md`).
3. **Research before code.** Complete the research items tagged with the current milestone and save one note per item in `docs/research/`.
   A file format or archive that Ithax has not read before needs its decoder note first ("Session procedure", "Decoders of outside files").
4. **Tests before implementation.** Write the acceptance checks as failing tests, then make them pass.
5. **Never guess silently; sort before you ask.** If a spec is unclear or seems wrong, sort the question (owner decisions F2, F8 and D18, 2026-11-13, and of 2026-11-14; retrospective P14).
   - **Blocking:** it changes a user-visible answer, the model format, the `/v1` API, a target platform, a guide rule, a milestone or a convention.
     It should have been asked before the milestone ("Questions before a milestone" below); if it arises during the work, file it as an owner-decision issue with a recommended default and a date, list it under "Awaiting owner", and build only what does not depend on it.
     The owner's delegated judge answers it (`docs/decisions/2026-12-03-judge-delegation.md`); the verdict is a record under `docs/decisions/`, the spec is changed in the same PR, and the issue is closed.
   - **Reversible:** anything else.
     Take the simplest reading, record it in a decision record under `docs/decisions/` (and in the spec with a dated line, rule 6), and list it under "Readings" in the session summary, one line each.
     Readings are not "Awaiting owner" items; the owner may sample them.
6. **The spec changes before the code does.** A decision that departs from a spec updates the spec file in the same change and writes a dated line in a file of its own, `docs/specs/changes/<spec>/<issue>.md` (`<issue>-<slug>.md` for an issue with several PRs), never in the spec's "Changes in this version" list.
   The version number is raised once per milestone, in the milestone's closing PR, which folds the files in under the new version (`python scripts/spec_changes.py "M<n> closed (#<issue>)"`); no other PR changes a version number or `docs/TREE.md`, and `docs/STATUS.md` changes in another PR only to record that a milestone started or an owner's decision about the plan (#902).
   A PR that changes a statement deletes the old one in the same diff, never leaves it beside its replacement.
   Sessions never write to the owner's Claude Docs; the repository is the source of truth.
7. **Wrap engines.** Never write a numerical solver: no code that integrates differential equations, solves linear systems or iterates to convergence over a field, and no hand-written root-finding or fixed-point loop on a single number.
   If an engine lacks a feature, record it; do not fill the gap with new numerical code.
   A numerical method reaches a user's answer only through an engine, or through one call to a library routine written for that job.
   The Ithax code around it converts units, writes inputs, reads outputs, orchestrates and checks (owner decision #310, 2026-12-04).
   - **Calculators are allowed:** closed-form formulas, published empirical laws and code-based design checks applied to inputs or engine output (Archard wear, stress-life fatigue, JMAK kinetics).
     Each calculator cites its formula and is tested against a published worked example.
   - **Implicit formulas.** Where a published formula is implicit in one real unknown and has no closed form (Sims's roll force with Hitchcock's flattened radius), a calculator may call SciPy's bracketing scalar root finder (`scipy.optimize.brentq`, or `root_scalar` with a bracket) through the one shared helper.
     The function passed is closed-form arithmetic: it runs no engine, integrates nothing and has no array unknown.
     The bracket comes from the formula's stated physical bounds.
     No sign change, or no convergence, is an issue with a code, never a fallback value.
     Where a closed form exists, use it.
     Not allowed: a hand-written fixed-point, Newton, secant or bisection loop, however short; two or more unknowns; `fsolve`, `root`, `minimize` or least squares in a calculator; a root find around an engine run, which is a design study (spec 5).
   - **Field transfer.** Values of a field on one mesh are put on another mesh only by an engine, or by one library routine that takes both meshes and the field and that the annex spec names with its method (Kratos's nodal and internal-variable interpolation, Code\_Aster `PROJ_CHAMP`, Mmg's solution interpolation, preCICE's mapping).
     Ithax chooses and records the method, calls it, and checks the result against the annex's transfer benchmark and a conservation check.
     Not allowed: locating points in elements, evaluating shape functions, patch recovery or least-squares fitting in Ithax, or a transfer assembled from general routines (`scipy.interpolate`, `scipy.spatial`, array indexing).
     Resampling for display in the viewer (slices, probes) is not transfer, provided its values never return to a run.
   - **Weak-form engines** (FreeFEM, FEniCSx, NGSolve) take equations, not physical inputs.
     They are research instruments, not product engines: a research note may run one to cross-check a benchmark answer, with the script and output kept in `docs/research/`.
     No adapter writes a weak form, no model file carries one, and the environment manager installs none.
   - A case these lines do not settle is a blocking question (rule 5), not a reading.
8. **Benchmarks are gates.** A milestone is not done while any benchmark fails.
9. **End with a summary.** State what was built, which checks pass, which decisions were logged, and what is left.
10. **Acceptance rows are the gates.** A milestone's acceptance checks are the rows of the spec acceptance tables tagged with that milestone.
    Rows marked "owner" are not gates for a coding session: the session lists them under "Awaiting owner" in its summary, and the owner closes each with a record under `docs/decisions/`.
    A milestone with no tagged row may not start: its session adds the rows first, each naming its test ("Questions before a milestone").

## Known gaps to resolve during the build

The specs were written before any product code existed.
Each gap below is assigned to the milestone that must close it.
A session reaching that milestone resolves the gap first, updates the spec, and records the outcome under `docs/decisions/`.

| Gap | Why it exists | Resolve at | How |
| --- | --- | --- | --- |
| Seven process blocks have never run: `queue`, `batch`, `unbatch`, `store`, `resource_pool`, `schedule`, `failure` | The prototype covered only five block types | M4 | Build each with a unit test and a benchmark; correct spec 2 where behaviour proves unclear |
| `weibull` and `empirical` with `values` have never run | Not needed by the three example models | M2 | Add a sampling test for each against its known mean |
| `empirical` with `data` has never run | Needs the import endpoint | M6, with the import endpoint | Add the sampling test against the copied column |
| The optimization layout in the model file has never run | Written from design, not from a prototype | M5 | Run the product mix example first; extend the layout for indexed problems when the transport template needs it. Done: the flat layout ran at M5 (AKS-108, the four optimization benchmarks); the indexed layout (sets and tables, format 0.2) was designed and built for the transport template at M10 (2026-11-09, AKS-123, `benchmarks/transport`) |
| The API, model edits and progress events have never run | No service exists yet | M6 | Treat spec 3 as the starting contract; change the spec, not just the code, where it proves awkward |
| The MCP tools have never run | No server exists yet | M7 | Test with a real assistant; revise tool names, inputs and descriptions from what it gets wrong. Done at M7 (`docs/research/spec-4-mcp-trial-2026-11-08.md`); at M10 the same assistant built and ran each of the ten templates' problems from a text description (`docs/research/mcp/`, 2026-11-09, AKS-125), and two descriptions were revised from what it got wrong |
| Finding thresholds are proposals: 0.85, 0.30 and 10% | Chosen by judgement, checked on one model | M8 (fixtures), M10 (all templates) | M8 checked them on the fixtures and end to end (2026-11-08, AKS-117, AKS-135): unchanged, the three-machine line fires `bottleneck` (weld 0.901) and `not_enough_runs` (wait half-width 13.3%) and the coffee shop neither (till 0.749, 3.7%); they are user-adjustable in `settings.json`. M10 tested them against all ten templates and their exercises (2026-11-09, AKS-125): unchanged, `bottleneck` fires only for the line's weld station, `idle_capacity` for the clinic's treatment rooms (0.215) and the till of the "How many machines?" exercise (0.2495), `not_enough_runs` for the inventory's cycle time (12.6%) and the line exercise's (16.6%); two wordings changed (spec 4 "Finding rules"); owner to confirm |
| Performance targets are proposals | Nothing has been measured on low-tier hardware | Measured at M3, M6, M9; confirmed by the owner before M11 | Measure on the low tier, then confirm or change each target. Measured at M3 (`docs/research/perf-M3.md`), M6 (`perf-M6.md`), M9 (`perf-M9.md`, 2026-11-08, AKS-121: selecting a block on a 200-component canvas paints within the 100 ms proposed) and M10 (`docs/research/performance.md`, 2026-11-09, AKS-125: the ten templates and their exercises run to completion on 4 cores within an 8 GiB memory control group, 20 runs in 37.2 s); all on 4 cores of the agent container, not yet confirmed by the owner on the low tier (AKS-82) |
| Visual and interaction design does not exist | Spec 3 covers behaviour only | Before M9 | Complete the "Design before building" checklist in spec 3; M9 may not start until every item is complete or has its logged fallback. Done: the five session items on 2026-11-06 (AKS-118), the owner review and the walkthrough fallback logged in `docs/DECISIONS.md` the same day (the outside walkthrough was a condition of M10; not done there, it moves to M11 under the owner's fallback of 2026-11-09, B6), and every approved change drawn at M9 (`docs/design/wireframes/README.md`) |
| Interface and service frameworks were not re-checked | Named from general knowledge | M6, M9 | Do the framework check in spec 3's research list before committing. Done: the service half at M6 (FastAPI with uvicorn, `docs/research/spec-3-service-framework-check.md`, AKS-110) and the interface half for M9 (React, React Flow, Tauri 2, `docs/research/spec-3-framework-check.md`, 2026-11-06, re-checked 2026-11-08); the Tauri shell itself was built on Linux at M11, after a re-check on 2026-11-09 (AKS-142, `desktop/`; DECISIONS "Engine gap: Tauri lacks a build in the agent container", closed) |
| Remote and cluster run targets are untested | The prototype ran locally only | Phase 2 (SSH), Phase 4 (Slurm) | Build against a real SSH host and a real Slurm queue, or a local test queue. Moved by the owner on 2026-11-09 (A1): M11 is packaging only. The remote target is done: built at M22 and tested against a local sshd (`tests/runs/test_remote_sshd.py`); E172 refuses the cluster target until it is built |
| Two example files and the prototype were not retained | Never supplied | M1 | Write `three_machine_line.json` and `warehouse.json` fresh to the spec 2 targets. Done: written fresh at M1 (AKS-93); the owner accepted them on 2026-11-09 (B1): the fresh files are the examples, and the originals and the prototype are not needed |
| Block behaviour defaults in spec 2 are council proposals | Unstated before | M4 | Build to them; correct with a decision record where a benchmark shows otherwise |
| Item attributes, priority discipline and attribute routing | No block sets attributes | Phase 2 | Design with a block that sets them. Done at M19: a source's `attributes`, the branch rule `attribute` and the discipline `priority` (format 0.16, #358, `docs/decisions/2026-12-05-item-attributes.md`) |
| Engine licences were never checked against AGPL-3.0 | Named from general knowledge | Spec 5 and each annex | Record each in a decision record with the source; apply the spec 1 engine licence rule. Specs 6 and 7's engines were read from their own files and their bundled code listed (#121, `docs/research/spec-6-transitive-licences.md`); the records are written when each annex adopts its engine |
| Specs 5, 6 and 7 are structure only | Detailing them now would mean inventing input formats and behaviours for engines nobody has installed or tested | Before any Phase 2 or 3 code | Do that spec's research items, install and run the engine, then write its detailed specification section. Spec 5 is detailed (#241), and its system dynamics, agents and chaining are built (M23); specs 6 and 7 are detailed (#121), Proposed or Open, with their ten owner decisions made (#306 to #315); a section becomes Specified when its Phase 3 milestone starts |
| Engine assignments in spec 7 are untested | A first mapping from research and general knowledge | Per annex | Confirm each by running the engine on a small case. Spec 7 0.3 marks each row Test, Ran, Docs or None (#121) |
| Open material data is scarce | Flow stress curves, transformation diagrams and alloy databases are mostly proprietary | Annexes D and E | Find redistributable sources first; the annex scope follows what data exists. Found (#121): an ODbL Fe–C database and CC BY flow-stress sets; roll materials and an end-quench curve are still missing (`docs/research/spec-7-open-material-data.md`) |
| Some domains were never researched | Injection moulding, acoustics, lubrication, precipitation in alloys | Before their annex | Research pass, then add to spec 7. Done (#121): each has rows in spec 7 0.3 (`docs/research/spec-7-unresearched-domains.md`, `spec-7-microstructure.md`) |

A rule for all of the above: where a spec section is marked untested, proposed or structure only, the session must not treat it as settled.
It verifies, then updates the spec.

## Repository layout

The product is Ithax (owner decision C8); its package, commands and folders are `ithax`, renamed from the working name `lcsim` in M12 (#70).

```text
CLAUDE.md               a map of this guide, under 120 lines (tests/test_docs.py)
AGENTS.md               the short rules for agents; docs/agents/rules.md holds the review rules
.claude/                hooks (settings.json) and skills (skills/<name>/SKILL.md)
LICENSE                 AGPL version 3
docs/
  specs/                the spec tabs, exported as Markdown; changes/<spec>/ holds the notes not yet in a version
  research/             one note per research item
  design/               flows, wireframes, canvas rules, design system, accessibility
  sessions/             milestone summaries up to M23, frozen; later ones are on GitHub
  TREE.md               the project tree: phases, milestones, sub-milestones, backlog
  archive/              documents a later plan replaced, kept as they were (README.md)
  DECISIONS.md          the Phase 1 log of choices and their reasons, frozen (P15)
  decisions/            one record per decision from Phase 2, YYYY-MM-DD-<slug>.md
  STATUS.md             milestone status
src/ithax/
  model/                schema, loading, units, validation, edits
  engines/              adapter interface and plugin loading
  engines/process/      SimPy adapter
  engines/optimize/     HiGHS adapter
  engines/nonlinear/    SCIP adapter
  engines/system_dynamics/  PySD adapter
  engines/agent/        Mesa adapter
  runs/                 run targets (local, and the remote target over SSH), job states, results writing, simulation-based search (Optuna), chains
  service/              the API
  mcp/                  the MCP server
  findings/             finding rules
  templates/            template loading
  launcher/             starts the service and opens the interface
templates/              template packages
examples/               coffee_shop.json, three_machine_line.json, warehouse.json; walkthrough/<name>/, project folders the owner's walkthroughs open
benchmarks/             <case>/model.json and expected.json; run by tests/benchmarks/test_benchmarks.py
tests/                  mirrors src/
tests/perf/             performance checks (marker perf)
tests/linux_package/    the Linux package's install checks (marker package)
ui/                     the interface
desktop/                the desktop shell (Tauri 2): src-tauri/ and its own page
packaging/linux/        the Linux package: pinned wheels, licence list, commands, install scripts
scripts/                check.sh and the package build, package_linux.py
```

## Conventions

| Topic | Rule |
| --- | --- |
| Language | Python 3.12 or later (owner decision #232, default applied 2026-11-18) for everything except the interface |
| Types | Full type hints; a type checker runs in the checks |
| Tests | pytest, run in parallel by `check.sh` (pytest-xdist, `-n auto`); line and branch coverage of `src/ithax` at or above 99% (`--cov-fail-under`), every public function exercised by at least one test; benchmarks are tests (marker `benchmark`); performance checks carry `perf` and are excluded from `check.sh` |
| Style | One formatter and linter, run before every commit |
| Errors | User-facing problems are spec 1 issue objects with a code; never a bare exception message |
| Units | Quantities are converted at load; no unit strings past the model layer |
| Randomness | Only through the spec 1 stream scheme; never the global random generator |
| Files | Engines write only inside their run folder |
| Dependencies | Each new dependency is recorded in a decision record under `docs/decisions/` with its licence |
| Compatibility | A model file that loads in a released version loads in every later version, through migration if its format version is older. A `/v1` request that works keeps working, and a `/v1` response keeps every field it had, with the same JSON type; new fields may be added. A change that cannot meet this needs a new format version with a migration, or a new API version, and an owner decision record. `tests/compat/` checks it: a model corpus that only grows (owner decision F2, 2026-11-13; retrospective P24) |
| Commits | Small, one purpose each; message `M<n>: <imperative summary>` (`M<n><letter>` for a milestone with a letter, such as `M23h`), or `specs: ...` for spec-only commits and `docs: ...` for other documentation-only commits |
| Tracking | GitHub issues are the project tracker, labelled `phase:*` and `type:bug`, `type:feature`, `type:research`, `type:chore` or `type:epic`; each phase is an epic issue and its sub-issues are the work. From M21 on, each milestone of the table below is also a GitHub milestone named `M<n> <title>` (the beta checkpoint's is `Beta checkpoint v0.2.0-beta.1`), every open issue is assigned to one, and a milestone's parent issue lists its sub-issues; GitHub Projects is not used (owner decision, 2026-12-17, `docs/decisions/2026-12-17-replan-tracking.md`). Linear is retired and kept as read-only history (2026-11-13) |
| Pull requests | Title as a commit message (checked by `.github/workflows/pr-title.yml`); the body follows `.github/pull_request_template.md`, at most about 12 lines: `Closes #<n>` for every issue it closes, Why, What (at most five bullets), Checks, Not verified (what was not run or not checked, or "Nothing"; P25, #251) and Needs owner. Details go in the issue, a decision record and the session summary. The orchestrating session merges once CI is green and review has nothing open (owner decision C10) |

## Milestones

Build in the order of the table's rows (rule 2 says when others run beside the current one).
Each milestone lists what must be true before moving on.
From M21 the order is not the order of the numbers: M24 to M29 keep the numbers their issues and spec rows use, and a row added on 2026-12-17 takes a letter (`docs/decisions/2026-12-17-replan-milestone-order.md`).

| # | Milestone | Spec | Done when |
| --- | --- | --- | --- |
| M0 | Repository skeleton, checks, licence, specs exported into `docs/specs/` | Guide | Checks run and pass on an empty test |
| M1 | Model schema, loading, units, validation | 1 | `examples/*.json` load with zero issues; one fixture per validation issue code passes `tests/model/test_issues.py`; the migration test passes; `bash scripts/check.sh` passes |
| M2 | Process adapter with `source`, `server`, `delay`, `branch`, `sink` | 2 | The three examples run; every distribution passes the sampling test; the M2 benchmarks (M/M/1, M/M/2, tandem, delay, branch) pass under the spec 2 pass rule |
| M3 | Experiment manager, local run target, results folder | 1, 2 | A run writes the full run folder; a repeat with the same seed is identical as spec 1 defines, also across processes; `docs/research/perf-M3.md` exists |
| M4 | Remaining process blocks and their benchmarks | 2 | Every block has a unit test and appears in a benchmark; the M4 benchmarks pass |
| M5 | Mathematical and simulation-based optimization | 2 | Product mix returns 24, 14 and 2,200; knapsack, assignment and diet pass; the machine-count test finds `tills` = 2 |
| M6 | Engine service and API | 3 | `tests/service/test_routes.py` passes; every endpoint has a request test; a run survives a client disconnect; `docs/research/perf-M6.md` exists |
| M7 | MCP server | 4 | The scripted MCP case passes in CI; a real-assistant transcript meeting spec 4 is in `docs/research/` or listed under Awaiting owner |
| M8 | Finding rules | 4 | Each rule fires on its `_fires` fixture and is silent on its `_silent` fixture |
| M9 | Interface | 3 | `docs/design/` files exist; the owner's walkthrough or logged fallback is in `DECISIONS.md`; the pointer-only end-to-end test passes; `docs/research/perf-M9.md` exists |
| M10 | Templates and Learn mode | 4 | All ten templates reproduce their expected results, each with at least one theory- or benchmark-sourced value; the first four success measures of spec 0 are measured and recorded |
| M11 | Packaging (Linux); idle timeout setting | 3 (and 0) | The service's idle timeout is a setting with a default of 30 minutes; a Linux package installs the interface, the service and the Phase 1 engines, and a fresh install reaches a first template result in under ten minutes in a clean container (agent); the installed app works offline; the unsigned-package note and the checksum are documented. Remote and cluster targets moved to Phases 2 and 4 (A1), the Windows installer deferred (B4) |
| M12 | Phase 1a setup | Guide | Issues #100, #99, #135, #70 and #78 are closed: PR and issue templates and the PR-title check are in place; the package test's shell check no longer fails at random; the retrospective's agent setup is applied, or its conflicting items listed for the owner; the package is `ithax` and the command `ithax-mcp`; Ithax, SimPy and HiGHS report their real versions |
| M13 | Phase 1a correctness | 1, 2, 3, 4 | Issues #69, #72, #73, #74, #75, #76, #77, #79, #80, #81, #84, #85, #86 and #132 are closed, and the two wrong error hints of #83 are fixed; each correctness fix has a fixture or benchmark that fails before it and passes after |
| M14 | Phase 1a data safety, MCP and limits | 1, 3, 4 | Issues #71, #82 and #98 are closed, and #83 with its stale `service.json` |
| M15 | Phase 1a usability | 3, 4 | Issues #87, #89, #90, #91, #92, #93, #94, #95, #96 and #97 are closed |
| M16 | Phase 1a release | 0 to 4 | Issues #88 and #101 are closed: the AppImage builds, and the Phase 1 review's changes are in specs 0 to 4. The owner checks (#102) and the v0.1.0 tag (#103) are the owner's and stay open after the close (owner, 2026-12-03) |
| M17 | Phase 2 setup and research | Guide, 5 | The retrospective's Phase 2 items are applied, each with the check its proposal names:<br>• one file per decision under `docs/decisions/`, with `docs/DECISIONS.md` frozen (P15);<br>• `model/validation.py` and `model/loading.py` split, a service-protocol module, and the import layers checked by import-linter (P16);<br>• one fault-injection test per supervisor (service, run worker, search) for SIGTERM, SIGINT, a killed child, a failed start, an ignored SIGTERM and a cancel while writing results (P12);<br>• every `while True` names its bound (a conventions test), every wait has a timeout, JSON nesting has a depth limit, and no test synchronises by sleeping (P22);<br>• a scheduled fuzzing workflow running the property tests at length (P23);<br>• a weekly mutation-testing report on `model/` and `strict_json.py`, not gated (P18);<br>• the fix-only stabilisation step in the guide's "Milestones", the maintainer's spec check, and a "Not verified" heading in every PR and summary (P25; the guide text needs the owner, D18);<br>• typed responses: the first routes declare `response_model`, and `ui/src/api/types.ts` is generated and checked in CI (P17; the remaining routes as each Phase 2 milestone touches them, finished in M28).<br>Spec 5's research session, small engine case and council report are done (B9, F3), and spec 5 is detailed for the owner's approval. Research notes exist for D10, D11, MSER-5 against the warm-up check (M3-2), the B1 engine trial (Ipopt or SCIP through Pyomo), the D1 method rule and a noise-aware search (M5-23). |
| M18 | Simulation statistics | 1, 2 | Ranking and selection with fresh-random-number confirmation, chosen by a transparent rule (D1), passes its benchmarks. The noise-aware search replaces "best of N tried" where it applies (M5-23). The warm-up check stays for 0.x (E1, M3-2): the comparison with MSER-5 on the templates is recorded with M17's note, and a replacement would need an owner decision. A `sketch` preview fidelity runs (B7 item 1). A search runs within each scenario (M5-21). |
| M19 | Process constructs | 1, 2, 4 | Each of these has a benchmark with a known answer and a spec 1 format change that only adds:<br>• time-varying arrivals, a source schedule (D10);<br>• reneging, assembly, periodic and order-up-to stock with ordering in multiples, and partial availability (D11; M4-15);<br>• one failure process per unit (D13);<br>• item attributes, priority and attribute routing;<br>• a `<store>.queue_length` metric (M4-20);<br>• overlapping shifts as an error (M4-29).<br>A finding rule judges resource pools (M8-5, M10-67). |
| M20 | Optimization | 1, 2 | Duals are served first (E1: M5-15). A solve stopped with a good solution is `feasible`, with its gap and the `time_limit` and `mip_gap` settings (M5-1, M5-10). Sets take aliases, and bounds and tables per member (M10-30, M10-31). A whole number too large for a float to hold exactly has its own validation code (M5 "Left", AKS-108). Nonlinear and mixed-integer nonlinear models run on the engine M17 chose. Weighted sum, ε-constraint and Pareto search (NSGA-II on simulations) have a trade-off-front view (B1). |
| M21 | Data import and the walkthrough fixes | 3 | Wider table formats with a progress bar: Parquet, and the progress of a file being sent (D6; #117). The import reads other encodings, delimiters, a sheet choice and non-ASCII names (M6-54, M6-55), and changes a column's unit without importing again (M6-53, M9-61). The edits gain removing a field and a setting (M6-28, M9-24), a rename shown as one change (M9-44), and plain words for an edit's paths (M10-53). The interface follow-ups:<br>• a last-edited time on Home (M9-14);<br>• a data event on the project's events, and one session per project shared by its screens (M9-65, M9-66);<br>• the "{n} combinations" line with B6's run count, an estimated time and a search hint (M9-71; #111);<br>• code splitting for the charts and the bundle size (M9-74, M9-95, M9-105);<br>• sorting, filtering and "Use" in the trials table (M9-81);<br>• the palette's filters and sorting (M9 design review, choice 12).<br>The bugs and gaps of the Phase 2 walkthrough (#412), #413 to #427, are fixed, and the review's baseline bugs #511, #512 and #515. Cut by the owner on 2026-12-17 (`docs/decisions/2026-12-17-replan-m21-split.md`): the Run monitor, the charts, the PDF and the remote target in the app are M21a's; indexed editing and the review follow-ups are M21b's; the shell's folder picker is M27's. Parent issue: #551. |
| M22 | Remote (SSH) run target | 1, 3, 4 | The `remote` target (A1) runs a model on another machine over SSH, tested against a local sshd (spec 1's Phase 2 acceptance row). `run_model` takes a `target` (M7-13). A run-time issue crosses SSH (the M13 command-line worker). E172 no longer refuses `remote`. |
| M23 | Spec 5: system dynamics, agents and chaining | 5 | The `system_dynamics` adapter (PySD, written as XMILE) and the `agent` adapter (Mesa, well mixed), each wrapped, never written, as spec 5 v0.3 specifies them, pass their benchmarks and ship with a template each. A chain of models, a system model feeding a process model, runs from one `chain` file, its members as ordinary runs (#235). |
| M23h | Hardening: bounds on outside input, and a faster gate | 1, 3, Guide | No file, request or run folder can stall or end the service (the code review of 2026-12-17, findings 1 to 5; `docs/decisions/2026-12-17-replan-hardening-and-ci.md`):<br>• every third-party decoder of an outside file (openpyxl, pyarrow, PySD's parser) runs in a decode worker, a short-lived child process with a memory limit (on its data segment, `RLIMIT_DATA`, as #539's `run_child` sets it, not on its address space) and a deadline; a signal death or a breached limit is one refused request with an issue code, and a corpus of hostile files (byte-flipped Parquet and XLSX among them) in the property tests shows it;<br>• the `.xlsx` reader counts scanned rows and cells, empty or not, against its limits;<br>• the run table route reads the Parquet footer first and refuses a table above a row and a decoded-byte limit;<br>• every request body and every `model.json` has a size limit with an issue code;<br>• an adapter's `translate` and `collect` run in the run worker, and the service reads only checked, bounded summaries;<br>• "the time and memory an input costs" is a review class in `docs/agents/rules.md` with its helper and its check: a scaling test for each loader entry point (load at n and at 4n, the ratio under about 6), which the system dynamics name check then passes.<br>The gate is faster with no test removed: coverage runs on one Python, `checks` is split into parallel jobs, the repeated lint run is skipped, and `checks` ends within 15 minutes on `main` (`docs/research/ci-checks-job-time.md`). A nightly workflow runs `pytest -m perf` and `pytest -m package`, records the numbers and fails on a value more than 1.5 times the median of its last seven recorded nights, in two runs in a row. The service stops cleanly on SIGHUP (#337). Parent issue: #552. |
| M23i | Interface feel: panes, motion and charts | 3 | The interface is built to version 3 of `docs/design/design-system.md` (owner decision of 2026-12-23, `docs/decisions/2026-12-23-interface-feel.md`):<br>• the faults first: the likely range on bar charts has 3:1 contrast, every screen that stacks by a media query works at 200% text, and a file dropped outside a drop area does nothing (#710);<br>• states, elevation and motion come from the tokens, without a library, and stay still with reduced motion (#711, #712);<br>• every chart shares one theme (#713);<br>• the palette, side panel, problems list, Data's fit pane and Experiment's search pane resize and collapse by pointer and keyboard and are remembered, as a component the frame of M23a takes (#714);<br>• drag and drop has a landing preview, takes files on Data, in the desktop shell too, and reorders rows, each with a keyboard way (#715);<br>• the faults the journeys on harder data found are closed (#693 to #697), and journeys 11 to 17 of `docs/release/journey-map.md` are walked again.<br>Parent issue: #716. |
| M23f | Answers you can trust | 1, 2, 4, 5 | The wrong answers that the expert council of 2026-12-25 reproduced are fixed (`docs/decisions/2026-12-25-expert-council.md`), beside #786 and #787, which are M23i's:<br>• the advice for a block under a shift names the setting that holds it back (#803);<br>• the overload finding is judged for each scenario that ran (#804);<br>• a stepped model warns when its step is too long, a client can change the step, and peaks count every step (#805, #806, #807, #808);<br>• undo keeps a change made outside the app (#811);<br>• every engine's answer is checked against its own model, and each pair of features that share capacity has a check on a wait or a throughput (#846).<br>From the adversarial council of 2026-12-26 (`docs/decisions/2026-12-26-adversarial-council.md`):<br>• Results shows every warning of a run, and its headline neither praises a change that gains nothing nor repeats a check that the run disproved (#1017, #1022, #1023, #887);<br>• a plan's figures say what they mean, a new decision starts at 0, and no point of a trade-off is beaten (#1018, #1020, #1021);<br>• an answer of another build is not reused or accepted (#1019);<br>• a stepped model warns of a pulse it cannot see, and a click does not change a finished value (#1024, #1025).<br>Fixes only: a fix sub-milestone, worked as part of M23i until that closed, then beside M24 (rule 2) until that closed too. |
| M23a | Canvas for every model domain | 3, 5 | The Canvas screen is one frame with a notation per domain (#538; `docs/decisions/2026-12-17-replan-canvas-milestone.md`), built in the steps of the design note `docs/design/canvas-redesign.md`:<br>• spec 3 says how each domain is drawn and edited, with wireframes, from that note and `docs/decisions/2026-12-17-canvas-notations.md` (step 0);<br>• a registry of notations with its contract test, and no interface code outside it compares a model's domain with a literal (step 1);<br>• a model whose domain has no notation opens read-only in the Outline, is not misdrawn, and still runs (step 2);<br>• the process and plan canvases move into the frame with no change a user can see, behind their existing tests (steps 3 and 4);<br>• expression fields, "Outside the model" for a reference that may be empty, and the stepped experiment fields (step 5);<br>• the stock-and-flow and agents notations: each template's model is built by pointer from an empty project and saved equal to the template's except `ui`, with an e2e file each (steps 6 and 7);<br>• Home lists the two hidden templates, their lessons run, and selecting a node on a 200-component canvas of each drawn domain paints within 100 ms (step 8).<br>A chain opens in the Outline; its read-only drawing (step 9, #588) moved to M23b. Parent issue: #538. |
| M21a | Run monitor, results and the remote target in the app | 1, 3 | The Run monitor shows live key numbers from finished replications and a search's candidates (D4; M6-48, M9-79, M9-80; #116, decided by #545). Results gain the dot strip, the interval-shrinkage chart and the canvas overlay (M9-84; #269, decided by #548: the service computes a `convergence` table). The PDF report embeds its fonts and charts (M9-88; #270). Settings sets the remote host and the run target is chosen beside Run, so a person can do what `run_model`'s `target` does (C6; the gap M22 left). A run's tables are read by page or downsampled, so a long time series is never loaded whole (#606). Each of these has a tagged acceptance row in spec 3 that names its e2e test. Parent issue: #553. |
| M35 | A new domain is a folder | 1 | One `Domain` object per domain (#604), registered like an engine, gives its schema, types, validation, default model, experiment kinds and summary shape; a `SteppedAdapter` base holds what the stepped adapters share (#605); each new domain has one spec file. A package outside the repository adds a domain with one block and needs no core edit. Every benchmark's number is unchanged. It starts when M21a closes. #816, #902 and #903 are small fixes that open no milestone, and may start sooner. Parent issue: #901. |
| M21c | First use: the answer, the words and the starting state | 3, 4 | The High findings of the product review of 2026-12-17 (`docs/decisions/2026-12-17-replan-ux-before-beta.md`), each with a tagged acceptance row before its work starts:<br>• Results always states the answer: the headline names the model's key measure and never says that no finding rule fired, and a check holds that each template's headline names its key measure (finding 1);<br>• Build mode ends on a "your numbers" sheet of a template's three to six inputs in plain words, each bound to a model setting (finding 2);<br>• a lesson has the learner run the starting model, and shows before and after side by side (finding 3);<br>• the interface words each error it can cause in the screen's own terms, shows it once near the field and once in Problems, and keeps codes and pointers under "Details" (finding 4);<br>• a new block, decision, objective or search does not start as an error, in the way the owner chooses (finding 5; a new decision's lower bound of 0 is M23f's, #1020);<br>• on the Model screen the drawing takes about 88% of the window, with block types in a slim strip and the answer on the drawing (#1064, owner decision of 2026-12-26).<br>Finding 6, the tables and sets of an indexed plan, is M21b's. Parent issue: #555. |
| M21b | Editing indexed models, and the review follow-ups | 3 | Indexed models are edited in the Table view: a set's members, a table's cells, and an indexed decision's bounds and type (D14; M9-56, M10-38; #118 at option A of #546). The term editor and Diagram editing are a follow-up issue and do not gate Phase 2. The review of outside changes carries a renames field on the model event, and shows a rename combined with another edit, and a parameter's rename, as one change (#506, #507, #508). Parent issue: #554. |
| Beta | Beta checkpoint, `v0.2.0-beta.1` | 0, 3 | Not a milestone: one stabilisation ticket and a tag, after M21c and M21b. Agent walkthroughs in the student and business-analyst roles, on process, optimization, system dynamics and agent models, follow `docs/release/phase-2-walkthrough.md` and end with no P1 or P2 defect open. `taskset -c 0-3 pytest -m perf` and `pytest -m package` pass. A half-day spike note says whether the AppImage under WSL 2 reaches Home, runs a template and renders a WebGL page. The native Windows preview (#833) is ready before the tag. The owner's hands-on checks and low-tier measurement (#102, #127) are asked for here and do not gate the tag. The pre-release is tagged from that head's AppImage and is not announced. One faulty project folder does not stop the app (#844, #1028), and an import names its bad cell (#1029). Parent issue: #556. |
| M24 | Spec 5: reliability, calculators and workforce | 2, 5 | Life-data fitting, block diagrams and fault trees, and the NIOSH and SPAR-H calculators, each reproduce their published worked examples (#238). The learning curve on `server` and absenteeism on `resource_pool` are spec 2 extensions with benchmarks (#237). Calculators are stateless: `POST /v1/calculators/{kind}` and `GET /v1/calculators`, with the MCP tools `calculate` and `list_calculators` (#430, option C3, which builds C1; `docs/decisions/2026-12-06-studies-surrogates-calculators.md`). In the interface: a calculator form that shows the answer with its citation. The inventory calculators are built here too (owner decision, 2026-12-17, `docs/decisions/2026-12-17-planning-workbench.md`): the economic order quantity, the newsvendor, (r, Q) and safety stock for a service level, Wagner–Whitin lot sizing, and guaranteed-service safety-stock placement on a tree network, each wrapped from stockpyl except safety stock for a service level, a closed form. Each calculator cites a published formula and a published worked example that it reproduces, and M24's research note names both, with the edition, before the calculator is accepted (rule 7): `docs/research/m24-calculators.md`. |
| M24a | Process models for real projects | 1, 2 | A process model holds what workshops, hospitals and warehouses need (`docs/decisions/2026-12-25-expert-council.md`): times and set-ups by item with metrics per class, one safe expression language, preemption and richer failures, several resources for a task, a resource kept through several steps (#924), a repair that needs a person (#922), a line that stops when a station does (#923), arrivals in groups and from a list of times (#925), and costs with a profit (#921). Each has a benchmark on a wait or a throughput. The rule for failed machines and the crew is decided first (#809). Parent issue: #851. |
| M24b | Movement: travel, conveyors and tanks | 1, 2 | Travel between steps from a table of times, conveyors that accumulate or not, routes from a table, and a tank or stockpile that holds an amount with properties, each with a known answer. Split from M24a. Parent issue: #904. |
| M26a | Plans you can vary | 1, 2, 3 | A formula is typed in a plan and can use sets and tables (#853); coefficients and limits take parameters, and plans have scenarios (#835); nonlinear blending has benchmarks (#854); a limit's worth is said with its range; a sum takes a filter (a set of pairs) and a lag over an ordered set, by additions to the format (F7); plans go to HiGHS directly; a plan can be a member of a chain (`docs/decisions/2026-12-25-expert-council.md`). Adding unlike units warns (#939). Parent issue: #852. |
| M30 | Planning: templates on today's engines | 0, 4 | The planning workbench's first step (owner decision, 2026-12-17, `docs/decisions/2026-12-17-planning-workbench.md`; `docs/research/supply-chain-planning.md`), with no engine or format change. Templates with a lesson and a benchmark each, on HiGHS as built: a production plan over periods, lot sizing (the 12-period example, 501.20), a two-echelon distribution plan and facility location (an OR-Library `cap` instance at its published optimum). The what-if on a plan uses the plan scenarios of M26a. Spec 0 says what Ithax is not: a planning system of record, with no ERP or MES integration. The planning spec is detailed in this milestone, with its research notes, its council and its owner decisions, before M31 starts. |
| M23b | Editing at scale | 1, 3 | Copy, paste, align and find; sub-models with ports and open settings that expand at load, with their decision record first; a replay of a run; a run's model compared and restored (`docs/decisions/2026-12-25-expert-council.md`). Sub-models come first, because M26b builds on them. Parent issue: #850. |
| M26b | Blending modules and recipe sheet | 8, 3 | The six generic modules of spec 8, rule sets that a user owns, and the recipe sheet (`docs/decisions/2026-12-25-generic-modules-and-packs.md`), after the design note of #856. No engine code is added. Parent issue: #855. |
| M26 | Spec 5: design studies and surrogates | 5 | One study interface runs sweeps, designed experiments, sensitivity, optimization and uncertainty studies over a process model and a system dynamics model alike (#233). A study is an experiment's `study` object and one run; a surrogate is `surrogates/<id>.json` with its routes (#430, options S1 and G1). Gaussian-process surrogates carry their leave-one-out error and refuse a budget below the larger of 5 runs per input and 10 (#238). Each has its benchmarks. In the interface: a study screen that sets up a study and shows its results. Built before M25; the study over a physical model is M25's. Runs are added to a finished run (#926), and a search takes steps, starting guesses and a time limit (#927). |
| M26c | Industry packs | 8, 4 | Metals first (copper concentrate, a steel charge, a zinc blend), then paint and coatings: packs of data on the modules of M26b, each with templates, a lesson, a known answer, and one person of the trade who has used it on their own numbers. Parent issue: #857. |
| M31 | Planning: scheduling | 1, 3, planning spec | A `scheduling` domain on an OR-Tools CP-SAT adapter (Apache-2.0, in a process of its own because its wheel also loads EPL-2.0 libraries, with its licence record and the notices of the solvers its wheel bundles on the licences page): jobs, operations, alternative machines, durations, calendars, sequence-dependent setup times, due dates and an objective word (makespan, tardiness). Benchmarks in CI: FT06 at 55, FT10 at 930 and LA01 at 666, each proved optimal; Taillard, Brandimarte and PSPLIB J30 instances run nightly against their published values. A Gantt view per machine that stays usable at 2,000 operations. Its API and MCP tool land with a parity test (C6). Two templates: FT06 explained for a student, and a small shop from a CSV file to a Gantt chart. No scheduler is written by hand (rule 7). The Gantt view moves to a row of its own, by a decision record, if the milestone would pass its size. |
| M27 | Windows installer | 0, 3 | An installer for native Windows (F5; #848) reaches a first template result, tested in CI on a Windows runner; the preview comes before it, at the beta (#833). Whether it is signed is the owner's decision (B5). WSL 2 stays as a documented fallback. The desktop shell declares the capabilities and plugins it needs, and opens a project with the system's folder picker (M11-32; #271). |
| M28 | MCP hardening | 4 | Parity tests land with each feature (C6); M28 audits that every Phase 2 feature has its thin API and MCP tool with a parity test. A data import tool exists for assistants that can send files (D15; M7-19). The MCP server runs over Streamable HTTP as well as stdio (M7-1). Every route declares its `response_model` (P17). The app has a "Connect an assistant" page. A trial with a different assistant is recorded under `docs/research/mcp/`. |
| M29 | Phase 2 release | 0 to 5 | Agent walkthroughs in student and business-analyst roles follow `docs/release/phase-2-walkthrough.md`, build and run one model of each new domain built by then, and end with no P1 or P2 defect open (C1). `taskset -c 0-3 pytest -m perf` passes, and no recorded baseline is more than 1.5 times its last value (C4). Spec 0's success measures are recorded as baselines; they have no numeric targets before Phase 3 and do not gate this release (#206). Each Medium finding of the product review of 2026-12-17 is closed, or moved with its reason in a comment. The Phase 2 review's changes are in the specs. The owner checks are done, and v0.2.0 is tagged by the owner. |
| M36 | Statistics, quality and money | 5 | Calculators for comparing groups, regression, control charts, decision trees, loans and investments, on statsmodels and SciPy. Known answers: NIST's Longley set and a NIST handbook control chart; a published worked example for each of the others, named before it is built. Parent issue: #905. |
| M37 | Machine parts and rolling | 7 | Calculators for shafts, bolts, gears and cold rolling (the placeholder P3-1 of #315). Each reproduces a published worked example read at its source, and none starts without one. The Sketch rolling template follows M26. Parent issue: #906. |
| M38 | Alloys and gases | 7 | Calculators for the phases of an alloy (pycalphad) and the temperature of a flame (Cantera). Known answers: the two iron-carbon temperatures of `docs/research/spec-6-annex-e-materials.md`, and a published flame temperature named first. Parent issue: #907. |
| M34 | Planning: forecasting | 1, 3, planning spec | A forecast from a series in `data/` on a statsmodels adapter (BSD-3-Clause, with its licence record; `docs/decisions/2026-12-25-base-packages-and-add-ons.md`): a horizon, a method and a backtest; statistical methods only. Benchmark: ETS chosen by the engine's AICc matches the published error of ETS on a subset of the M4 monthly series within a stated tolerance. A history-and-forecast chart with intervals. A chain passes a forecast to a plan as scalars, one link for each period's value, which is what spec 5's chaining allows in Phase 2; a link that carries a whole series is not part of this milestone. Its API and MCP tool land with a parity test, and it ships one template. |
| M40 | Learn from a table: prediction and choice | 5 | Prediction from an imported table on scikit-learn, with a held-out test and a warning when it is no better than chance; choice models on statsmodels at Biogeme's published Swissmetro result. After M26 and M36. Parent issue: #909. |
| M33 | Planning: routing | 1, 3, planning spec | A `routing` domain on a PyVRP adapter (MIT, with its licence record): depots, vehicles, stops, demands, time windows and a distance table. Distances are straight-line or a matrix the user supplies; no map data is bundled or fetched. Benchmark: CVRPLIB X-n101-k25 within a stated gap of its best-known value in a stated time. A route plot. Its API and MCP tool land with a parity test, and it ships one template. |
| M41 | Pipe networks | 5 | A domain on WNTR, which wraps EPANET: pipes, tanks, pumps and demands. Known answer: EPANET's Net1. Parent issue: #910. |
| M39 | Projects and staff rosters | 1, 3, planning spec | Project schedules with crews and staff rosters, on M31's CP-SAT driver. Known answers: PSPLIB's J30 optima, and a published roster named first. Parent issue: #908. |
| M32 | Planning: larger indexed models | 1, 2, 3 | The `optimization` format, which M26a gave a set of pairs and an ordered set with a lag, grows by additions only (F7): a variable is declared only over the pairs that exist, and a table is filled from an imported data file. A master-planning model of about 100,000 variables, built from a spreadsheet, loads and solves within a time and a peak memory that the milestone's research note records on the agent container. The note also says whether linopy should build large models in place of the direct call to HiGHS. |
| M43 | Energy systems | 5 | Supply, storage and demand over a year on PyPSA and HiGHS, after M32's tables from files. A published answer is named before the work starts. Parent issue: #912. |
| M25a | Spec 5: multibody models | 5 | The `multibody` adapter (MuJoCo; #231) passes its benchmarks and ships with a template, with its bodies-and-joints notation and its plots. It needs M35, M21a and M23a, not the 3D viewer. Parent issue: #557. |
| M44 | Spread through a network of contacts | 5 | Agents on a contact network, and agents that stay a set time in a state (#931). Known answer: the epidemic size on a random network, read at its source. Parent issue: #913. |
| M51 | Add-ons | 9 | Spec 9: optional engines installed from the app, checked by hash, also from a carried file; a model that needs a missing one opens and saves, and only Run is refused. CalculiX and Gmsh are the first. Parent issue: #920. |
| M25 | Spec 5: physical models | 5 | The `physical` adapter (OpenModelica, an add-on of M51, builds FMUs that FMPy runs; #236) passes its benchmarks and ships with a template; where OpenModelica is absent it refuses with an issue. A shipped FMU carries the notices of what it contains (#277). A design study runs over a physical model with M26's interface. Inputs change with time (#932), a model that cannot start says why (#934), a run checks its own accuracy (#935), and a model is saved as an FMU (#937). One template is an electric circuit. In the interface: the component diagram, as a notation of M23a's Canvas. |
| M42 | Controllers and their settings | 5 | Signals, a simple controller and events (#933); then settings found by a design study over a physical model. After M25. Parent issue: #911. |
| M45 | Will this part hold? Simple shapes | 6 | A beam, a frame, a plate with a hole and a shaft under steady load, on Gmsh and CalculiX, with three meshes and a verdict that says "no limit" when the peak does not settle (P3-2, and annex A's benchmarks from P3-3). After M51. Parent issue: #914. |
| M46 | Your own part in 3D | 6 | A STEP file, faces picked in the 3D viewer, and a verdict with its mesh check (P3-3 and P3-4). After M45 and #602. Parent issue: #915. |
| M47 | Shake, buckle, overheat | 6 | Vibration, buckling and heat in solids at annex A's known answers. After M46. Parent issue: #916. |
| M48 | Parts pressed together, and yielding | 6 | Contact and plasticity: Hertz within 3%, and a published plastic case named first. After M46. Parent issue: #917. |
| M49 | Flow and pressure loss | 6 | Ducts and pipes on OpenFOAM at annex B's known answers, refused outside the tested range. After M47, M48 and a passed meshing trial. Parent issue: #918. |
| M50 | Cooling with a heat sink | 6 | Flow and heat in a solid together, at a published case named first. After M49. Parent issue: #919. |

**Lanes.** The rows from M36 on are the expert council's plan for every domain (`docs/decisions/2026-12-25-every-domain-planned.md`), which the owner approved on 2026-12-25 (#942, `docs/decisions/2026-12-25-new-domains-start-now.md`).
Until release 1.0 is out, at most one milestone from these lanes runs beside its own (#1154): M36 first, then M37, then M38 and M33.
After it, the lanes run side by side, at most three milestones in all.
A lane has one milestone open at a time:

- **Calculators and data:** M36, M37, M38, M34, M40.
- **New domains on ordinary packages:** M33, M41, M39, M32, M43, M25a, M44.
  M33 is first.
- **Installed engines:** M51, M25, M42, M45 to M50.

M36, M37 and M38 are calculators and need only M24.
M34, M40, M33, M41, M39, M43, M25a and M51 need M35, and so does M31 in release 1.0.
M32 needs M26a, and M44 needs M23a.
A milestone starts with a named first question and a published answer.

M37 and M45 to M47 replace the placeholders P3-1 to P3-4 of #315 (2026-12-04); P3-5 and the other domains that wait are on #941.
In physics, each annex passes its benchmarks before the next annex's work starts (#315); M38's calculators are an exception.
Milestones on specs 6 and 7 no longer wait for M29 (#942).

M30 to M34 are the planning workbench: supply chain and production planning at desktop size, scheduled by the owner on 2026-12-17 (`docs/decisions/2026-12-17-planning-workbench.md`).
M30 and M31 are part of release 1.0; M34, M33 and M32 follow it, in the lanes above (`docs/decisions/2026-12-25-what-release-1-0-holds.md`).
Each starts with its tagged acceptance rows, as every milestone does.

M17 to M29 are Phase 2, though M25 and M25a now follow its release.
The owner approved M17 to M26 on 2026-11-16 (D18) as `docs/archive/phase-2-milestones.md` (then under `docs/research/`) proposed them, and the split of spec 5's row into M23 to M26, which moved the last three rows to M27 to M29, by the default of #240 on 2026-11-18.
On 2026-12-17 the owner accepted the recommendations of four reassessments: M21 was cut and split (M21a, M21b), M23h, M23a, M21c and the beta checkpoint were added, M26 moved before M25, M25 was split (M25a) and M28 shrank (`docs/decisions/2026-12-17-replan-milestone-order.md` and the records it names).
On 2026-12-23 the owner added M23i, between M23h and M23a (`docs/decisions/2026-12-23-interface-feel.md`).
On 2026-12-25 the expert council that the owner asked for added M23f, M24a, M26a, M23b, M26b and M26c (`docs/decisions/2026-12-25-expert-council.md`).
On the same day the owner decided that release 1.0 holds queues, plans, blending and schedules, so the rows after the beta are reordered: M29 closes 1.0, and M34, M33, M32, M25, M25a and Phase 3 follow it (`docs/decisions/2026-12-25-what-release-1-0-holds.md`), in the lanes above since #942.
This table is the only plan: the proposal it came from is archived with its readings (`docs/archive/phase-2-milestones.md`), and `tests/test_phase_2_milestones.py` checks that the rows here name every item Phase 2 holds.
As in Phase 1, issues are filed per item, as sub-issues of the Phase 2 epic.

A milestone closes in two steps.
Its feature PRs merge first; then one stabilisation ticket runs the full gate, the benchmarks, the scheduled fuzzing, `taskset -c 0-3 pytest -m perf`, `pytest -m package` and the interface checks (`npm run check`, `npm run build`, `npm run e2e`) on `main`, and accepts only fixes, each under about 100 changed lines, until all are green.
The milestone summary is written at the end of that ticket (retrospective P25; owner decision #251, default applied 2026-11-18).
The closing PR fills the Evidence cell of each acceptance row the milestone is tagged on, and raises the version of each spec the milestone changed (rule 6).

**Pre-release tags.** When a milestone's closing PR has merged, that merge commit becomes the pre-release `v0.2.0-alpha.<n>`, in two parts.
The orchestrating session prepares it: it checks that the commit's CI run succeeded, downloads the AppImage of that run and verifies its SHA-256, and writes the release notes with the run ID and the checksum.
The owner then creates the tag and the GitHub pre-release from those files, in GitHub's interface or with their own credentials.
It is not announced, and the compatibility promise of "Conventions" does not bind it.
One agent walkthrough of the milestone's new feature is made in that build, and its defects are filed as issues.
`v0.2.0-alpha.1` is M23's close (#549, merge commit 79bf9af, CI run 49986834136), and the count goes on from there, one for each close in the order the closes merge.
The owner approved the orchestrating session cutting the releases on 2026-12-17 ("Can you do the releases? I approve of you doing it"), but the platform does not let a session create a release or push a tag, so the publishing step stays the owner's (`docs/decisions/2026-12-17-replan-releases.md`).

**The beta checkpoint** is the table's "Beta" row: a stabilisation ticket and the tag `v0.2.0-beta.1` after M21c and M21b, when the stepped domains are drawn, the remote target is in the app and the High findings of the product review are fixed.
v0.2.0 itself is M29's and the owner's.

M7 comes before the interface on purpose.
Once the service and MCP server exist, the product is usable through an assistant, and that use will expose format problems cheaply.

## Starting material

- **One verbatim example model file**, `examples/coffee_shop.json`, copied from spec 1.
  The two others were written fresh at M1 to the targets in spec 2, and the owner accepted them on 2026-11-09 (B1).
- **Benchmark answers** in spec 2, recomputed by the review council.

The prototype script was not retained; its numbers in spec 2 are reference values only.
Nothing is copied from it and nothing is deleted at M3.
If it is ever supplied, it goes in `reference/prototype/` with a not-product-code note and is deleted at the end of M3.

If the real adapter and the prototype's reference values disagree on a result, the specs and the theory values decide which is right, not the prototype.

## Session procedure

- **Research notes.** One file per research item, `docs/research/spec-<n>-<slug>.md`, with the headings Question, Finding, Sources, Decision, Tested.
- **Decoders of outside files.** Before any code reads a file format, archive or engine output that Ithax has not read before, its research note answers four questions: which process decodes it; what bounds the decoded memory and the time, measured as peak RSS and wall time on a hostile file; what a native error (an abort, a signal) does to that process; and which corpus of valid and byte-flipped files the property tests run.
  A third-party decoder of a file from outside the service runs only in the decode worker (M23h); until that exists, a new decoder is not merged.
  One exception, by the owner's order: Parquet import (#539) merges in M21, with pyarrow in its own bounded child process (`ithax.model.bounded_child.run_child`, `docs/decisions/2026-12-15-parquet-in-a-child-process.md`).
  That helper is the one M23h generalises into the decode worker, so #539 is not a finding under this rule (owner decision, 2026-12-17, `docs/decisions/2026-12-17-replan-hardening-and-ci.md`).
- **Issues.** Work starts from a GitHub issue; a new issue uses a template in `.github/ISSUE_TEMPLATE/` (bug, feature, research or chore), each with the sections "Why and what", "Done when" and "Source".
  A session checks each issue it closed on GitHub before it ends.
- **Questions before a milestone.** Before a milestone starts, its session lists every blocking question (rule 5) and files each as a GitHub issue titled "Owner decision: <question>", with the options, a recommended default, what it blocks, and the date on which the default applies if unanswered.
  Work that depends on an open blocking question is not started; the rest of the milestone proceeds (retrospective P13).
  The same step writes the milestone's acceptance rows into the spec's acceptance table, each tagged with the milestone and naming its test, and a feature issue says where the feature is in the interface (the screen and control), or "MCP and API only until #<n>".
- **Milestone summary.** The closing PR's body, copied into the GitHub milestone's description, with the headings Built, Checks passing, Not verified, Decisions logged, Awaiting owner, Readings, Left.
  "Not verified" lists what was not run or not checked, or says "Nothing" (retrospective P25; #251).
  "Awaiting owner" holds only blocking questions and owner checks, at most ten, each with its recommended default and the date it applies; "Readings" lists reversible readings, one line each (retrospective P14).
  The closing PR also updates its milestone's row in `docs/STATUS.md` and regenerates `docs/TREE.md` (`python scripts/knowledge_tree.py`).
  `docs/sessions/` keeps the summaries up to M23 and gains no new file (owner decision, 2026-12-21, `docs/decisions/2026-12-21-summaries-on-github.md`).
- **Owner digest.** At the owner's decision cadence (every two days, owner decision F8) or at a milestone's close, whichever comes first, the orchestrating session sends the owner the open blocking questions, at most ten, each with a one-line recommendation and its default date, and the number of readings since the last digest with a link to them.
  A default that passes its date unanswered is recorded as a "default applied" decision record under `docs/decisions/`.
  The owner can turn any reading into a question (retrospective P14).
  The digest also links one judge verdict in five since the last digest, for the owner to read.
- **Pull requests.** Each PR does one thing and stays under about 400 changed lines of product code (tests, fixtures and docs not counted).
  A PR whose work depends on another waits for it to merge, or stacks on it one level only.
- **Merge readiness.** Before reporting a PR ready or merging it, the orchestrating session checks on GitHub, for the PR's current head SHA: every check run succeeded (`all-green`); a Claude review by a fresh agent (owner decision, 2026-12-21) or Codex's last review refers to that SHA, or to an earlier commit the head differs from only by merges of `main` that leave the PR's own diff unchanged (the same `git patch-id --verbatim`, both IDs copied into the merge record; Rule A of `docs/decisions/2026-12-04-merge-readiness-without-codex.md`, with its amendment for stacked PRs after a squash merge; for a head pushed while Codex reports its usage limit, a Claude review of that head stands in for Codex's, `docs/decisions/2026-12-13-claude-review-when-codex-is-limited.md`); and no review thread is unresolved; the base is `main` and the PR is not a draft; and no commit was pushed after these were read, or it starts again (retrospective P19).
  Before the PR is reported ready, the maintainer reads the spec sections for the areas the diff touches and lists in the PR any behaviour that differs from them; the orchestrating session is the maintainer (retrospective P25; #251).
  A PR that changes only documents, and no rule, spec behaviour, milestone or decision record's meaning, keeps every check of this paragraph: every check run succeeded for the head SHA; one review, Codex's or Claude's, refers to that head SHA (or to a commit the head differs from only by merges of `main`, as above); no review thread is unresolved; the base is `main` and the PR is not a draft; and no commit was pushed after these were read.
  It drops only two things: a second reviewer, and review rounds past the second.
  A finding of a third round is filed as a follow-up issue and its thread is resolved with that issue's number, and the head that fixes the second round's findings still has its one review (default applied, 2026-12-17, `docs/decisions/2026-12-17-replan-process-rules.md`).
- **Numbers in the record.** A count or a CI result in a summary, a status line or a decision is copied from the output of a named command or API call (a CI result with its run ID and head SHA), never retyped (retrospective P15, P19).
- **Editing this guide.** Sessions update factual rows freely (the "How" column of the known gaps; `docs/STATUS.md` by rule 6); changes to rules, milestones or conventions are proposed to the owner and made once approved (owner decision D18, 2026-11-13).
- **Review findings.** Reply to each finding with *Fixed in `<sha>`*, *Fixed for the whole class in `<sha>`*, or *Not a defect: `<the spec section or invariant that makes it unreachable>`*.
  When a review finds a second defect of the same class in one PR, stop patching: find every site of that class in the repository, fix them through one shared helper, add a check that would have caught the next one (a lint rule, a conventions test or a property test), and say so in the reply to the second finding.
  A class found twice also gets a bullet in "Code Review Rules" of `docs/agents/rules.md` (owner decision F2, 2026-11-13; retrospective P7).
- **Engine gaps.** A decision record "Engine gap: <engine> lacks <feature>" with the workaround and the spec section concerned.
- **Decision records.** From Phase 2, each decision is its own file, `docs/decisions/YYYY-MM-DD-<slug>.md`, dated the day it was made, with the headings Status, Context, Decision, Consequences and Dependencies added (name, version, licence and how checked), adapted from MADR's minimal template.
  There is no hand-kept index: `docs/decisions/README.md` describes the layout and the template, and the folder's listing is the record.
  A record is never removed and only grows; a later decision supersedes it by naming its file in its own Status, and records cite each other by file name.
  `docs/DECISIONS.md` is the frozen Phase 1 log, whose entries used a date and milestone heading, then Decision, Reason, Alternatives considered, Spec sections updated and Dependencies added (retrospective P15; judge decision on #289, `docs/decisions/2026-12-03-decision-record-layout.md`).
- **Test subsets.** `pytest tests/model`, `pytest -m benchmark`, `pytest -m perf`; `pytest -m package` after `python scripts/package_linux.py` (M11).
  The full gate is `bash scripts/check.sh`.

## Performance measurement protocol

- Performance checks live in `tests/perf/`, carry the marker `perf`, and are excluded from `check.sh`.
- From M23h a nightly workflow runs them, with `pytest -m package`, on `main`; it records each number and fails when one is more than 1.5 times the median of its last seven recorded nights in two runs in a row; the first time it is only listed (#1011, `docs/decisions/2026-12-22-nightly-numbers.md`).
  Every stabilisation ticket runs both ("Milestones").
- Run them with `taskset -c 0-3 pytest -m perf`.
- Write wall time, peak RSS (`resource.getrusage`), core count, memory and Python version to `docs/research/perf-M<n>.md`.
- A target is "measured" when that note exists, and "confirmed" when the owner runs the same command on a machine capped to 4 cores and 8 GB and records it in a decision record.
  Measured closes the milestone for a session.

## Definition of done for any change

- [ ] Acceptance checks for the milestone pass.
- [ ] All benchmarks pass.
- [ ] New behaviour has tests.
- [ ] Specs and the decision records match the code.
- [ ] `tests/test_docs.py` passes (`CLAUDE.md`'s links and the fixtures in sync).
- [ ] The milestone summary is in the closing PR and the GitHub milestone.

## Changes in this version

2026-12-27, version 2.6, M33 closed (#627):

- 2026-12-26, owner decision (#1064, M21c; `docs/decisions/2026-12-26-the-drawing-takes-the-window.md`): "Milestones": M21c gives the drawing on the Model screen nearly the whole window.

2026-12-27, version 2.5, M35 closed (#901):

- 2026-12-26, owner decision (`docs/decisions/2026-12-26-m35-before-the-beta.md`): "Milestones": M35 starts once M21a closes, not after the beta.
- 2026-12-26, M23a's close (#538): "Milestones", row M23a, says that the drawing of a chain (#588) moved to M23b.
- 2026-12-26, change notes in files (#902, M35; `docs/decisions/2026-12-26-change-notes-in-files.md`): rule 6 puts a spec's dated line in `docs/specs/changes/<spec>/<issue>.md`, folded in by the closing PR, and keeps `docs/TREE.md` and `docs/STATUS.md` to closing PRs, but for a line in the second that a milestone started or the owner decided about the plan.
  The transition for PRs opened before #550 merged is deleted, since none is open.
- 2026-12-25, owner decision (#848; `docs/decisions/2026-12-25-native-windows.md`): the M27 row is the native Windows installer, no longer an install under WSL 2, and the Beta row asks for the native preview.
- 2026-12-25, owner decision (#942; `docs/decisions/2026-12-25-new-domains-start-now.md`): rule 2 allows three milestones at once, two for release 1.0 and one for a new domain, and "Lanes" is approved, with M36 first.
- 2026-12-25, the expert council's second round (owner request: "a full fledge product for all domains"; `docs/decisions/2026-12-25-every-domain-planned.md`, `docs/decisions/2026-12-25-base-packages-and-add-ons.md`): "Milestones" adds M24b and M35 to M51, proposes lanes for the rows after release 1.0 (#942), moves #604 and #605 to M35, and corrects M31 (CP-SAT in its own process) and M34 (statsmodels).

2026-12-26, version 2.4, M23f closed (#1047):

- 2026-12-26, the adversarial council (owner request; `docs/decisions/2026-12-26-adversarial-council.md`): "Milestones": M23f takes nine more fixes, M21c comes before M21b, and the Beta row names #844, #1028 and #1029.

2026-12-25, version 2.3, M24 closed (#784):

- 2026-12-25, "Milestones": M23f's row no longer says that it runs beside M24.

2026-12-25, version 2.2, M23i closed (#871):

- 2026-12-25, "Session rules", rule 2, and "Milestones", owner decision ("I think we can take another"): a second milestone may run beside the current one when they do not collide; M24 runs beside M23i (#777; `docs/decisions/2026-12-25-m24-beside-m23i.md`).
  M24's row points to its research note, which names an example for each calculator; the 12-period lot-sizing example, whose source was never found, is replaced (#778).
- 2026-12-25, the expert council (owner request; `docs/decisions/2026-12-25-expert-council.md`): "Milestones" adds the rows M23f, M24a, M26a, M23b, M26b and M26c.
- 2026-12-25, M23i closed (#871; `docs/decisions/2026-12-25-expert-council.md`): M23f's row says that it runs beside M24 now that M23i is closed.
- 2026-12-25, owner decision (#849; `docs/decisions/2026-12-25-what-release-1-0-holds.md`): the rows after the beta follow what release 1.0 holds.
  M30 and M31 move before M29; M34, M33, M32, M25 and M25a move after it.
  What an earlier row now needs moves with it: #604's `Domain` object to M31, #606's paged tables to M21a, and the pairs and lags of M32 to M26a.

2026-12-24, version 2.1, M23h closed (#748):

- 2026-12-24, "Known gaps", the "How" column (#577; the plan review of 2026-12-17, F6): the remote target (M22) and item attributes (M19) are done, and specs 5 to 7 are detailed with their owner decisions made.
- 2026-12-23, the nightly run compares with the median of the last seven recorded nights, not with the last value alone, because one fast night made ordinary nights fail (#576, #668; `docs/decisions/2026-12-22-nightly-numbers.md`): the M23h row and "Performance measurement protocol".
  Approved by the owner on 2026-12-24.
- 2026-12-23, "Milestones", owner decision ("Yes, right after M23h"): row M23i, the interface's feel, is added between M23h and M23a (`docs/decisions/2026-12-23-interface-feel.md`).
- 2026-12-22, "Conventions", Commits: a milestone with a letter (M23h, M21a) is its own prefix, as `pr-title.yml` now checks; the replan of 2026-12-17 named such milestones and the check refused their PR titles.
- 2026-12-21, owner decision ("Yes pls", on dropping `docs/sessions/` for GitHub): "Session procedure" names the milestone summary, written in the closing PR and the GitHub milestone instead of `docs/sessions/`, which is frozen; `docs/TREE.md` is the project tree, regenerated at each close; "Repository layout" lists it; "Merge readiness" takes a Claude review by a fresh agent in place of Codex's; `AGENTS.md` is the short rule file with the review rules in `docs/agents/rules.md` (`docs/decisions/2026-12-21-summaries-on-github.md`).

2026-12-17, version 2.0, and earlier:

- 2026-12-17, the archive: `docs/research/phase-2-milestones.md` moves to `docs/archive/`, and "Milestones" says this table is the only plan; "Repository layout" lists `docs/archive/`.
  The guide's rows are no longer kept equal to a second table.
  After the review of #621: each row the replan cut or added (M21, M23h, M23a, M21a, M21b, M21c, M25a) and the Beta row names its parent issue, and the test checks it.
- 2026-12-17, version 2.0, owner decision ("go with the recommendations made by the agents", on the four reassessments of 2026-12-17): the guide gains a version line.
  Rule 2 is one milestone at a time (`docs/decisions/2026-12-17-one-milestone-at-a-time.md`).
  "Milestones": M21 is cut and split into M21, M21a and M21b; M23h (hardening and a faster gate), M23a (the Canvas), M21c (the product review's High findings) and the beta checkpoint are added; M26 moves before M25, M25 is split into M25 and M25a, M27 takes #271, M28 shrinks and M29's walkthrough and performance lines name what is checked; the table is in build order; the stabilisation step adds the performance, package and interface checks; pre-release tags at each close; the sentence "A milestone closes when its last PR merges" is deleted (`docs/decisions/2026-12-17-replan-milestone-order.md`, `2026-12-17-replan-m21-split.md`, `2026-12-17-replan-canvas-milestone.md`, `2026-12-17-replan-ux-before-beta.md`, `2026-12-17-replan-releases.md`).
  Rules 3, 5, 6 and 10, "Session procedure" and "Performance measurement protocol": the decoder note for a new file format, the judge's verdict as a record that closes its issue, one spec version per milestone with lines under "Unreleased", replaced text deleted, tagged rows before a milestone starts, the interface line in a feature issue, a sampled judge verdict in the digest, the lighter review of a documents-only PR, and performance measured nightly (`2026-12-17-replan-process-rules.md`, `2026-12-17-replan-hardening-and-ci.md`).
  "Conventions", Tracking: GitHub milestones (`2026-12-17-replan-tracking.md`).
  Corrections with no change of rule: rule 10, "Known gaps", the Pull requests convention and the performance protocol name `docs/decisions/` where they named the frozen `DECISIONS.md`; "Repository layout" lists the engines, `templates/`, `launcher/` and the remote target that exist.
  `docs/research/phase-2-milestones.md` keeps the same rows.
  The planning workbench (owner decision, 2026-12-17, `docs/decisions/2026-12-17-planning-workbench.md`): M24 takes the inventory calculators, and M30 to M34 are added after M29.
  After the second review of #550: the decode worker's memory limit is on the data segment, as #539's `run_child` sets it; the documents-only review keeps every merge-readiness check and drops only a second reviewer and rounds past the second; M34's chain passes scalars; M24's lot-sizing example is a validated one until its source is named.
  After the first review of #550: the decoder rule names #539's bounded child as its one exception; rule 6 states the one transition rule for PRs opened before #550 merges; the documents-only review names the checks it keeps; `v0.2.0-alpha.1` is M23's close at 79bf9af, and the orchestrating session prepares each pre-release for the owner to publish; the record `2026-12-17-one-milestone-at-a-time.md` is added here; M23a's row names `docs/design/canvas-redesign.md`.
- 2026-12-13, owner decision: "Merge readiness" accepts a Claude review in place of Codex's for a head pushed while Codex reports its usage limit (`docs/decisions/2026-12-13-claude-review-when-codex-is-limited.md`).
- 2026-12-06, M21, owner-approved scope relayed by the orchestrating session: the M21 row adds the Phase 2 walkthrough's bugs and gaps (#412), #413 to #427, as sub-issues of #65; `docs/research/phase-2-milestones.md` keeps the same row.
- 2026-12-06, M21 (#429), owner instruction: rule 2 names a second exception, M21, M22 and M23 run in parallel in three sessions (`docs/decisions/2026-12-06-parallel-m21-m22-m23.md`).
- 2026-12-05, #412: "Repository layout" lists `examples/walkthrough/`, the project folders `docs/release/phase-2-walkthrough.md` opens from Home; `tests/model/test_walkthrough_examples.py` loads them and ties each to its known answer.
- 2026-12-04, M18 (#343), owner instruction: rule 2 names its exception, M18, M19 and M20 run in parallel in three sessions (`docs/decisions/2026-12-04-parallel-phase-2-milestones.md`).
- 2026-12-04, owner decisions #310 and #315, decided by the owner's delegated judge (#121): rule 7 rewritten for implicit formulas, field transfer and weak-form engines (#310); Phase 3's placeholder milestones, the annex order rule and the start after M29 (#315); `docs/decisions/2026-12-04-rule-7-physics.md`, `docs/decisions/2026-12-04-phase-3-milestones.md`.
- 2026-12-03, M17 (#244): "Session procedure" replaces the DECISIONS entry template with dated decision records under `docs/decisions/` and no hand-kept index (judge decision on #289, the D18 approval for this wording); rule 5, "Engine gaps", "Repository layout", the Dependencies convention and the definition of done point to them, and `docs/DECISIONS.md` is frozen.
- 2026-12-03, M17 (#252): "Milestones" adds the fix-only stabilisation step that closes a milestone; "Merge readiness" adds the maintainer's spec check; "Session summary" and the "Pull requests" convention add a "Not verified" heading.
  The text is P25's, adopted by the default of #251 on 2026-11-18.
- 2026-12-04, M17: "Merge readiness" accepts a Codex review of an earlier commit when the head differs from it only by merges of `main` with the same PR patch-id, compared with `git patch-id --verbatim` (judge decision, Rule A and its amendment, `docs/decisions/2026-12-04-merge-readiness-without-codex.md`).
