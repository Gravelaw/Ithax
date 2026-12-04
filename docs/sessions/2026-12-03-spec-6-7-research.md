# Session summary: specs 6 and 7 research and council (#121)

One session, 2026-12-03 to 2026-12-04, as the orchestrating session asked: research notes, engine trials, a council and the detailed sections of specs 6 and 7, on the method of spec 5's session (#104). It changed documentation only, with one exception: `tests/test_research_trials.py`, a check on the research trials' own process handling. Nothing under `src/` or `ui/` changed, no engine became a project dependency, and no milestone changed.

## Built

- **Research notes** (#303), one per research item, with the headings Question, Finding, Sources, Decision and Tested:
  - spec 6, shared services: `docs/research/spec-6-{geometry,gmsh,mesh-result-formats,viewer,estimation,coupling-precice,transitive-licences}.md`;
  - spec 6, annexes: `spec-6-annex-{a-calculix,a-code-aster,b-openfoam,c-explicit,d-remeshing,e-materials,f-particles,g-electromagnetics,h-flowsheets,i-manufacturing}.md`;
  - spec 7: `spec-7-{standard-models,forming-friction,microstructure,open-material-data,unresearched-domains,machine-elements}.md`;
  - the reference case: `spec-6-rolling-mill-case.md`, on the owner's prototype PhysicRollModel (commit `b531427`, Apache-2.0), read only, nothing copied.
- **Trials** under `docs/research/spec-6-trials/` and `spec-7-trials/`, each with its script and captured output:
  - annex engines: CalculiX 2.21 and 2.24, code\_aster 18.1, Gmsh 4.15.2, OpenFOAM 14 and ESI v2512, SU2 8.5, preCICE 3.5, OpenCourant, Kratos with Mmg, pycalphad 0.12, LAMMPS, LIGGGHTS, Yade, Elmer 26.2, GetDP 3.2, DWSIM 9.0, Cantera 3.2;
  - spec 7 engines and calculators: PyRolL, ROSS, FreeFEM, pyroomacoustics, kawin, a flow-stress calculator check and five Shigley examples;
  - the shared services: geometry, mesh formats, the viewer and estimation;
  - the prototype's own runs.
- **A process supervisor for the trials** (#303): `docs/research/trial_children.py`, checked by `tests/test_research_trials.py`, after five Codex findings of the leftover-process class: every trial process now starts through it (`supervise`, or `run_supervised` for a blocking run), and no trial is a shell script. The class has a bullet in `AGENTS.md`.
- **A non-gating trials workflow**, `.github/workflows/spec6-trials.yml`, with two jobs:
  - the estimator's CalculiX scaling on an idle runner;
  - AdditiveFOAM on OpenFOAM 14, run by hand.
- **The council** (#318): four independent reviewers (numbers, licences, implementability, scope). Their reports and the disposition of every finding are in `docs/research/spec-6-7-council.md`.
- **Specs 6 and 7 at version 0.3** (#319), every section Proposed or Open:
  - the prepare step, region rules and the physics model-file framework, with E450 to E458 and W460 to W463;
  - the results routes, the estimator, the adapter contract and engine installation;
  - the annex table from the trials, benchmarks with pass rules, and the rolling-mill reference case;
  - spec 7's ids, evidence, Rolling group and material-data rules.

  The overview, spec 0's Phase 3 order line, spec 1's engine licence rule and the build guide's rule 7 and Phase 3 milestones changed with them, each with a dated line.
- **Ten owner decisions**, #306 to #315, all decided on 2026-12-04 by the owner's delegated judge. They are recorded in `docs/research/spec-6-7-owner-decisions.md` and applied in the spec PR.
- **Follow-up issues filed:**
  - #316: the run worker's stop path, the same process-group class, found in `src/ithax/runs/targets.py`;
  - #317: spec 5's design-studies trial pool.

## Checks passing

- CI on #303 at `f702dc7`: run 47203982248, all-green, with `checks` on 3.11 and 3.13, `package`, `interface` and `desktop`. The non-gating `estimator` trial job passed in run 47203982061.
- CI on #303 after the review fixes, and on #318 and #319: their run IDs and head SHAs are added to the PR bodies when the runs finish.
- `bash scripts/check.sh` in a worktree copy of each head: 4,656 passed on the council and spec heads, and 4,662 on #303 at `ad55620`, with 5 failed each time. The 5 are the default-folder tests (`tests/service/test_config.py` and three others), which assume the main checkout; they pass in the main checkout (72 passed).
- `tests/test_research_trials.py`: 29 passed at `60fb8cc`. The descendant test and the four signal tests each failed on the helper before their fix; the old blocking pattern left its engine stand-in running under the new blocking test's signal.
- `bash scripts/check.sh` in the main checkout of #303 at `2276464`: exit 0, 4,681 passed.
- The documentation tests on the spec branch: `tests/test_phase_1_review.py`, `test_docs.py` and `test_phase_2_milestones.py`, 56 passed.

## Decisions logged

- The ten owner decisions, as judge decisions (owner-delegated) the owner may overrule, one record each under `docs/decisions/` in #319, written once #299 landed the layout: `2026-12-04-openfoam-line.md` (#306), `physics-library-imports` (#307), `physics-engine-installation` (#308), `annex-c-opencourant` (#309), `rule-7-physics` (#310), `physics-new-domains` (#311), `material-data-licences` (#312), `physics-model-file-prepare` (#313, with the cache key widened on review as a correction), `physics-result-format` (#314) and `phase-3-milestones` (#315).
- Each research note's "Decision" section, and the council's disposition in `docs/research/spec-6-7-council.md`.
- `docs/research/spec-6-7-owner-decisions.md` keeps the research record of the verdicts.

Nothing was appended to `docs/DECISIONS.md`.

## Awaiting owner

- Confirm in a browser that Naraghi et al. (2014)'s supplementary Fe–C database is CC BY 4.0. The publisher's page returned 403 here, and #312 admits the file only after this confirmation.
- Any of the ten verdicts the owner wants to overrule (#306 to #315).
- The lawyer list, for the review spec 1 requires before the first public release:
  - Blossom in Gmsh, and confirmation of TetGen/BR;
  - DWSIM's bundled parts;
  - the scope of OpenCourant's `hm_reader`, if ever revisited;
  - ODbL share-alike inside an AGPL product;
  - paywalled coefficients;
  - methods from paid standards;
  - Kratos's advertising clause;
  - ACM Algorithm 584 in CalculiX;
  - CeCILL-C, carried over from spec 5.

## Readings

- Council reports keep the date the reviewers were given in error (2026-12-04); the disposition records the true date, 2026-12-03.
- The trial scripts get spec 5's lint exemptions (ANN, TID251) plus E501 for pinned URLs, in the trial folders only.
- A council finding that the judge could not see (DAMASK's PETSc depending on ParMETIS) is kept with its source beside the judge's correction.
- The annex G gate moved to h = 0.125 mm, where the trial passed; the note had proposed h = 0.25 mm, where it did not.
- The trials reran under the supervisor gave the same results; wall times and memory changed, and the notes say which times they keep. Trials whose engines are no longer installed here (CalculiX 2.24, code\_aster, Elmer, OpenCourant, the LAMMPS wheel) were not rerun after the launch change, which touches only how each process starts.

## Left

Follow-up issues for Phase 3, tracked in #322 and filed one by one when P3-1 is planned (#315):

1. Phase 3 milestone table for the owner, confirming P3-1 to P3-5 and the backlog (#315), with specs 6 and 7's acceptance rows tagged.
2. Structures end to end: STEP to Gmsh to CalculiX and code\_aster to VTU to vtk.js in the Tauri shell (the rest of #122).
3. WebGL and vtk.js in Tauri's WebKitGTK window and under WSL 2.
4. Engines installed and run under WSL 2: conda-forge, the OpenFOAM apt repository, the Elmer source build.
5. Spec 6 service and MCP: the prepare route and the field index and probe tools (#313, #314).
6. Face picking in the viewer for `pick` regions.
7. Phase 3 items carried from spec 5: multibody 3D preview, contacts and vehicles, pedestrians, OpenSim, co-simulation, agent spaces.
8. A student-facing first physics template (annex A, from STEP) for Learn mode and the outside testers (#126).
9. Licence records for each Phase 3 library and engine when adopted (#307's list), and the driver-form check of spec 1's rule, applied to the #291 SCIP worker and the OpenSim worker.
10. A build-time scan of bundled libraries in `packaging/linux/licences.json`, with a never-compatible list (council licences F9).
11. Annex C: a Taylor impact with a measured final length as the gate benchmark.
12. Annex E data: an end-quench curve, roll materials, a CC BY 4.0 C–Mn hot flow-stress set.
13. Annex I: AdditiveFOAM and ExaCA through the trials workflow's manual job.
14. Annex G: openEMS waveguide cut-off. Annex H: IDAES flash or heater.
15. Estimator calibration and thread scaling on tier-capped machines (B3, Phase 3a), and refitting for CalculiX 2.24.
16. Rolling calculators: read the worked examples (Sims or Bland–Ford–Hill, Hitchcock, Wilson–Walowit, the Λ ratio, the runner pressure drop) and check whether Hitchcock with Bland–Ford–Hill reduces to a quadratic.
17. Shigley's worked examples re-read from a purchased copy (owner action).
18. Field import formats VTK and HDF5 in spec 6 (attach to #123).
19. The prototype's ideas, observations beside a run and separate assessment axes (`/v1`), placed in a phase or declined.
20. The overlapping-regions round trip through PyVista that #314 requires before its text binds.
21. `tests/compat/models/` has no 0.3 folder although the reader is at 0.3 (flagged by the #313 judge; for M17 to check, `phase:2`).
