# Specs 6 and 7 council: review of the version 0.3 drafts

## Question

Are the version 0.3 drafts of spec 6 (`docs/specs/6-physics-platform.md`) and spec 7 (`docs/specs/7-physics-catalogue.md`) correct, lawful, buildable and in scope? This is the council of owner decision F3 (2026-11-13: "an agent council … deliberates and expands each spec … each council report is saved under `docs/research/`"). It was held on 2026-12-03 in the spec 6 and 7 research session (#121), as spec 5's was (`spec-5-council.md`).

## Finding

**How it was held.** Four reviewer agents worked independently and in parallel, each with one lens. Each read the drafts at commit `0c7ced9`, "specs: Detail specs 6 and 7 as version 0.3 from their research (draft for the council)" on branch `specs/spec-6-7-v0.3` (its specs are unchanged by later rebases of that branch), the research notes, their trials and the repository. None saw another's report or the author's conclusions. Their reports are kept verbatim:

| Lens | Report | Findings |
| --- | --- | --- |
| Correctness of the numbers and the mechanics | `spec-6-7-council/numbers.md` | 0 blocking, 13 should-fix, 5 notes; every closed-form known answer recomputed and right |
| Licences | `spec-6-7-council/licences.md` | 3 blocking, 9 should-fix, 6 notes; 14 wheels, 3 conda packages, 5 Ubuntu packages, a release zip, a source tarball and a database read, each SHA-256 checked |
| Implementability against specs 1 and 3 and `src/ithax/` | `spec-6-7-council/implement.md` | 7 blocking, 13 should-fix, 6 notes |
| Scope against spec 0, the guide and the owner's decisions | `spec-6-7-council/scope.md` | 2 blocking, 11 should-fix, 3 notes; 20 follow-up issue titles |

F3's own lenses (simulation, optimisation, computational mechanics, software engineering) are covered across these four.

**The council's main conclusions:**

1. **The numbers.** Every benchmark value is right. Some pass rules gated on a different value than they showed, or had no margin. One rule could not fail. The estimator's fit range and accuracy were overstated.
2. **The build.** The drafts could not be built as written:
   - nothing said where meshing happens in spec 1's run sequence, and every placement broke a spec 1 rule;
   - spec 7's rows had no ids;
   - `constraints` meant two things;
   - region rules, the result layout and the adapter's manifest writes conflicted with spec 1.
3. **Licences.**
   - "No ParMETIS" was not achievable for SU2 or DAMASK through conda-forge.
   - A Python driver that imports an engine is not a separate process in the licence sense.
   - OpenCourant's reader may not be redistributed.
   - The ODbL notice must be kept.
4. **Scope.**
   - Spec 5's Phase 3 items had no home.
   - Phase 3 has no milestones.
   - New domains were placed without a question.
   - The decision table was not in the guide's form.
   - #122 is not closed.

**What changed.** The drafts were revised in the commit "specs: Revise specs 6 and 7 0.3 from the council's four reports" (branch `specs/spec-6-7-v0.3`). Three changes are general:

- No section is marked Specified. Proposed sections name their owner decision. A default that applies unanswered makes a section Specified only when its Phase 3 milestone starts and is checked against the code.
- The ten owner decisions were regrouped. Each now states what it blocks, and its options are in its issue.
- Acceptance rows carry placeholder milestones (P3-1 to P3-4) until Q10's table exists.

The disposition of every blocking and should-fix finding:

| Finding | Disposition |
| --- | --- |
| Implement F1 (where meshing happens) | Accepted: a "prepare" step in a worker process between validation and the run's creation, with a mesh cache, spec 1's cancel and its own time limit; prepare errors refused as E172 |
| Implement F2 (passes) | Accepted: `prepare` and `results` passes; E454 moved to `prepare`; E457 in the meaning pass with E102's adapter lookup; the `ithax.geometry` package in the layer order |
| Implement F3 (`constraints` twice) | Accepted: supports are `supports` |
| Implement F4 (no ids) | Accepted: an Id column in spec 7; ids never change (compat) |
| Implement F5 (no per-domain table) | Accepted: a per-domain key table; `analysis` a list of steps; `length` in the experiment; vocabulary Open per annex |
| Implement F6 (region rules) | Accepted: match rules per dimension, key names, `$param` in rule lengths, bindings that need one entity, STEP units converted at load |
| Implement F7 (manifest, results folder) | Accepted: `Results.fields` and `Results.provenance`; the manager copies `fields/` and writes the manifest keys |
| Implement F8 (one region array) | Accepted: a 0/1 array per region, faces and edges as `.vtm` blocks |
| Implement F9 (metric names) | Accepted: an optional time statistic; `mode_<k>_frequency.value`; `model` reserved; the deterministic metric layout |
| Implement F10 (`Capabilities`) | Accepted: `parallel_modes` unchanged; `calibrated_workers`, `fidelities`, `mesh_elements`, `mesh_min_quality`, `default_for`, named forming fields; `problem_size` |
| Implement F11 (names in engine files) | Accepted: `r_<id>` in every engine file; adapter tests with reserved words; the examples' ids fixed |
| Implement F12 (E454) | Accepted: a check by rigid motions removed, per kinematics; contact removes none; the Hertz benchmark passes |
| Implement F13 (Sketch) | Accepted: fidelity is a mesh preset; calculators are not a fidelity and wait on spec 5 #234 item 6; label format given |
| Implement F14 (time limit) | Accepted: W461 before the run; E456 for `remote` targets stated |
| Implement F15 (properties) | Accepted: property names in spec 7; library file and version; E458 and W462 |
| Implement F16 (acceptance rows) | Accepted: missing rows added; the estimator row names its benchmarks; the low-tier proxy named; the order rule moved to Q10 |
| Implement F17 (routes) | Accepted: four routes, E188, decimation after `collect`, MCP parity |
| Implement F18 (spec 1 edits) | Accepted: a "Spec 1 edits when this lands" list |
| Implement F19, F20 (spec 7 rows, Evidence) | Accepted: the row applies to built entries through a catalogue data file; the app shows status and benchmark results |
| Implement N1 to N6 | Accepted: marks fixed; W460 a `collect` warning in the W450s; constants labelled 2.21 and refitted for 2.24; `default_for`; `geometry_files`; every engine and Gmsh call in a killable child |
| Numbers F1, F2, F3 (estimator) | Accepted: fit range 19,503 to 300,114; `max(m0, a·nᵇ)`; constants per element order, analysis and threads; E456 at the prediction, W459 within a factor of two |
| Numbers F4 (nested dissection) | Accepted: Lipton, Rose and Tarjan (1979) for 3D |
| Numbers F5 (shear correction) | Accepted: the rows show the shear-corrected known answers |
| Numbers F6 (cantilever margin) | Accepted: within 1.5 %, with the reason |
| Numbers F7 (Hertz) | Accepted: Hertz for the reaction force the run reports; half-width within 10 % relative |
| Numbers F8, F9, F10 (wording) | Accepted |
| Numbers F11 (rolling output) | Accepted: `spec-6-trials/rolling-mill/output.txt` added (`f702dc7`); the full suite did not finish in an hour, and 120 core tests passed |
| Numbers F12 (heater rule) | Accepted: the outlet temperature, 323.9281 K against 323.924 K |
| Numbers F13 (Hertz time) | Accepted: the exact form and a time step of t_c/5000 |
| Numbers F14 to F18 (notes) | Accepted: the rod's single mesh stated; the cavity an agreement check on 15 interior points; the duct row names OpenFOAM; spec 7's weaker checks are "Ran"; the invented equation count removed; 11 of 139 comparable |
| Licences F1, F2 (ParMETIS in SU2 and DAMASK) | Accepted: neither has an install route until a ParMETIS-free build is tried; Open |
| Licences F3 (ParMETIS unenforced) | Accepted: the environment manager refuses `parmetis`; the package check scans for its symbols; an acceptance row |
| Licences F4 (driver scripts) | Accepted into Q2: a separate process is the engine's own program, or a driver licensed apart from Ithax; spec 1's rule and a check to say so. The class from spec 5's council F8, fixed in one rule |
| Licences F5 (Kratos) | Accepted: the advertising clause, no licence file and Mmg 5.5.1 recorded |
| Licences F6 (OpenCourant reader) | Accepted into Q4: the released package is never downloaded |
| Licences F7 (Blossom, TetGen/BR) | Accepted into Q2: Gmsh installed on request, not bundled, until a lawyer reads them; a `LicenseRef` |
| Licences F8 (pycalphad databases, kawin chain) | Accepted: bundled pycalphad leaves out its NIMS and COST507 databases; the chain is recorded when kawin is adopted |
| Licences F9 (licences.json) | Accepted as follow-up: a build-time scan of bundled libraries and a never-compatible list, with the first Phase 3 package change |
| Licences F10 (ODbL) | Accepted: notice kept, own file, the §4.3 notice on results, Naraghi's licence to confirm, NIST public domain in the US only |
| Licences F11 (textbook tables) | Accepted into Q7: no table or chart from a standard or a textbook |
| Licences F12 (licence files) | Accepted: the licences page uses the decision record, which names the file read |
| Licences N1 to N6 | Accepted: preCICE LGPL-3.0-only; the rest noted for the records and the lawyer list |
| Scope F1 (spec 5's Phase 3 items) | Accepted: they stay in spec 5; only the multibody preview uses spec 6's viewer; placed by Q10 |
| Scope F2 (no milestones) | Accepted: placeholder milestones and Q10 |
| Scope F3, F4, F5 (decision table) | Accepted: options in each issue, a "Blocks" column, new domains split out as Q6 |
| Scope F6 (Q2 and F4) | Accepted: Q2 names spec 1's rule and F4 |
| Scope F7 (domains slotted in) | Accepted: Q6 |
| Scope F8 (no phase) | Accepted: Q10 and the follow-up list; ParMETIS's limit on parallel runs stated |
| Scope F9 (WSL 2) | Accepted: an owner acceptance row and a research item |
| Scope F10 (API, MCP, interface) | Accepted: a "Service, MCP and interface" section |
| Scope F11 (students) | Accepted: annex A's first template is a part from STEP; the rolling case is for engineers |
| Scope F12 (#122) | Accepted: #122 stays open; its rest is listed under "Research before building" |
| Scope F14 (overview) | Accepted: the overview's statements corrected |

## Sources

- The four reports under `docs/research/spec-6-7-council/`, written 2026-12-03 (their headers say 2026-12-04, the date the reviewers were given in error).
- The draft commit and its revision on branch `specs/spec-6-7-v0.3`; the research notes `docs/research/spec-6-*.md` and `spec-7-*.md`; owner decisions B3, B4, B9, C6, F3, F4 and F18 in `docs/DECISIONS.md`; `docs/research/spec-5-council.md`.

## Decision

- Fold every accepted finding into specs 6 and 7 version 0.3, as the table says.
- File ten blocking questions as owner-decision issues, each with a default that applies on 2026-12-05.
- File the follow-up issues for Phase 3 that `scope.md` lists, merged with this session's own list (session summary).
- Send the lawyer list to the legal review that spec 1 requires before the first public release:
  - Blossom and TetGen/BR in Gmsh;
  - ACM Algorithm 584 in CalculiX;
  - Kratos's advertising clause;
  - OpenCourant's reader;
  - DWSIM's bundled parts;
  - ODbL and the EU database right;
  - tables in standards and textbooks;
  - CeCILL-C, carried over from spec 5.

## Tested

The reviewers ran what each report names, in scratch environments outside the repository:

- the numbers reviewer recomputed every closed-form answer with Python and read every trial output;
- the licences reviewer downloaded the artefacts named above, checked each SHA-256, and read their licence files without running them;
- the implementability reviewer read `src/ithax/` (the adapter, manager and loading modules) against the drafts.

No engine was run by the council. After the revision, the documentation tests passed (`tests/test_phase_1_review.py`, `test_docs.py`, `test_phase_2_milestones.py`: 56 passed).
