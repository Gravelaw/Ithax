# Physics (CFD, FEA and multiphysics)

Nothing in Phase 3 is built, so this reviews the plan. Severities say what would happen if the plan were built as written. Scripts are in `/tmp/council/physics/`.

## Verdict
The research is unusually honest: engines were run against known answers and licences were read from files. The plan is not credible in breadth. Five milestones and nine annexes would be several products for a very small team. It is also not yet safe for a non-expert: no spec mentions a mesh-independence check, and the "Sketch" level allows an element that gives half the true deflection while passing every planned gate. **Fix first:** replace P3-1 to P3-5 with one vertical slice, "Will this part hold?", on CalculiX, whose main feature is a result that states how far it can be trusted.

## Keep
1. Engines run as separate processes, no solver is written here, and an exit code alone is never trusted.
2. Regions are rules that are re-evaluated after every rebuild, and loads bind to regions, never to mesh numbers.
3. The prepare step meshes, checks and estimates before a run exists, and refuses unconstrained models (E454).
4. Every benchmark has a pass rule taken from a real trial, and "Evidence" separates Test, Ran and Docs.
5. The licence discipline: ParMETIS refused, material data accepted only with a source.

## Findings

| id | sev | finding | evidence | status | fix | size | where |
|---|---|---|---|---|---|---|---|
| PHY-1 | P1 | **Sketch would give wrong answers that pass every gate.** It uses "first-order elements where the engine allows them". CalculiX allows C3D4, whose [manual](https://web.mit.edu/calculix_v2.7/CalculiX/ccx_2.7/doc/ccx/node32.html) says it is "not suited for structural calculations unless a lot of them are used". Sketch is the level a student on a low-tier laptop sees first. | Spec 6 "Fidelity ladder". I ran it, `lock.py`, results below: tip deflection −52.5 % with ccx exit 0, minimum SICN 0.36 (gate 0.1), supports correct, displacement far under W460's bound. Quadratic tetrahedra on the same mesh: −1.3 %. | NEW | Forbid linear tetrahedra for solids at every level. Sketch means a coarse quadratic mesh. Add a rule: a level may be less accurate only if its benchmark error is stated. | S | Spec 6 now |
| PHY-2 | P1 | **There is no mesh-independence check anywhere.** I searched all specs and the spec 6 and 7 notes for GCI, grid convergence, mesh independence and Richardson and found nothing for a user's model. The benchmarks prove the engine, not the user's mesh. | grep over `docs/specs`, `docs/research/spec-[67]*`. My L-bracket run: displacement converges (index 0.23 %), but peak stress at the sharp corner rises 19, 26, 33, 38 MPa and never converges. Spec 6 would report `body.von_mises.max` as a plain number, and M26 would optimise on it. | NEW | A "Check this answer" action, on by default before a result may be called Standard: three meshes, observed order, grid convergence index, and one of "settled within x %", "not settled" or "this number has no limit: sharp corner". Safety factor 1.25 for three meshes ([NASA](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html)). It is arithmetic on engine output, so rule 7 allows it. | M | Part of the first physics milestone |
| PHY-3 | P1 | **The scope and order are wrong for the team size.** The five placeholders deliver a rolling calculator, then meshing without a viewer, then an engine without a viewer, then the viewer. P3-2 must also have a part "viewed without leaving the app" although the viewer is P3-4. No outside user benefits until the fourth milestone. | Spec 6, Q10 and "Acceptance tests". | TRACKED BUT WRONG (#315; the thin slice is #322 item 2) | Replace with vertical slices (see "Future state"). The rolling calculators can go with M24's calculators, where they block nothing. | L | Reopen #315 before M25 |
| PHY-4 | P1 | **Gmsh alone is the wrong mesher for CFD.** The plan makes Gmsh's `.msh` the only master mesh. On tetrahedra OpenFOAM was 13.7 % wrong for a plain laminar duct, and hexahedra came only from a block Ithax built itself. Turbulent flow needs wall layers, which were never tried. Gmsh 5.0.0 calls its boundary-layer plugin "experimental". | `spec-6-annex-b-openfoam.md`, `spec-6-gmsh.md` "Not tried"; [Gmsh changelog](https://gmsh.info/CHANGELOG.txt). SimScale's default mesher adds wall layers and a hexahedral core automatically ([docs](https://www.simscale.com/docs/simulation-setup/meshing/standard/)); [CfdOF](https://codeberg.org/kirkpsmith/CfdOF) offers cfMesh and snappyHexMesh. | NEW | Gmsh for solids. For flow, the prepare step calls the engine's own mesher (snappyHexMesh, or cfMesh after a licence and build check). Region names must pass through the surface. Trial an elbow, a manifold and a heat sink. | M | Trial before annex B is specified |
| PHY-5 | P1 | **The CFD quality gate is the wrong measure.** SICN describes finite elements. A finite-volume result depends on non-orthogonality, skewness, growth rate and y+. | E455 and W463 use SICN only. Grep finds no y+, skewness or growth rate in specs 6 and 7. | NEW | Make quality measures belong to the engine: `checkMesh` limits for OpenFOAM before the run, and y+ against the wall treatment after it, as a results-pass issue. | M | Adapter contract, before annex B |
| PHY-6 | P1 | **"Finished" is not "converged", and "linear" is not checked.** A run fails on exit code, error lines, missing times or non-finite values. Nothing requires residuals, a steady monitored quantity, a mass and energy balance, or reactions equal to loads. Nothing warns when a linear-elastic result exceeds the material's yield stress. W460 fires only when displacement exceeds the whole model's diagonal, far beyond small-displacement theory. | Spec 6 "Field-solver adapter contract" and issue table; `elasticity` in spec 7 asks for no yield stress. | NEW | Add results-pass codes: load balance over 0.1 %; mass balance over 0.5 %; monitored value still drifting; stress above yield in a linear run; displacement large enough to doubt small-displacement theory. A failed one blocks the "Standard" label. | M | First physics milestone; flow codes with annex B |
| PHY-7 | P1 | **The CFD evidence is laminar only.** Poiseuille, a cavity at Re 100 and a laminar duct say nothing about turbulence, separation or heat transfer, which are the reason users run CFD. | Spec 6 "Benchmarks"; the annex B note lists turbulent, buoyant and parallel cases as "Not tried". | NEW | Do not offer turbulence until these pass: flat plate and backward-facing step (NASA turbulence cases), turbulent pipe friction, and one heated-pipe or conjugate case. Offer k-omega SST only, state its limits, and never ask a beginner to choose a model. | M | Gate for annex B |
| PHY-8 | P2 | **The OpenFOAM line was chosen for the least important annex.** #306 chose Foundation 14 because AdditiveFOAM needs it. preCICE's adapter supports the ESI line up to v2606, treats Foundation as "experimental" and does not mention 13 or 14 ([page](https://precice.org/docs/adapters/openfoam/openfoam-support/), updated 9 Sep 2026). Foundation 14 needs root. The Foundation reports €250k a year against a €500k need ([1 Dec 2026](https://openfoam.org/news/funding-2027/)). | conda-forge lists an `openfoam` 2412 package for Linux, installable without root, though it is old (API read today; not run). | TRACKED BUT WRONG (#306) | Reopen when annex B is scheduled. Decide on the meshing trial of PHY-4 on both lines, not on additive manufacturing. | S | With PHY-4 |
| PHY-9 | P2 | **Gmsh 5.0.0 came out on 18 Dec 2026 and changes three assumptions.** (a) Its wheel metadata says AGPL-3.0-or-later, while its `LICENSE.txt` and [home page](https://gmsh.info/) say GPL-2.0-or-later; several contrib folders are AGPL. Either could fit AGPL-3.0-only, but the record must say which. (b) The exception now names Blossom, though Blossom's own terms still limit it to use inside Gmsh, so #307 stays open. (c) STEP names are read better, and tags can survive booleans, which may simplify #313's region rules. | Wheel files read in `v/share/doc/gmsh/`; PyPI. | NEW | Stay on 4.15.2 for the spike. Before geometry work, rerun the region and quality trials on 5.0.0, ask upstream about the metadata, and update #307. | S | Before P3-2 |
| PHY-10 | P2 | **OpenModelica does not need apt or root.** Spec 5 plans documented apt steps and a system C toolchain. conda-forge has 1.27.2, the same version. | I ran it: installed with compilers in 11 s (warm network, 2.4 GB on disk), then built a CVODE FMU in 8 s. FMPy returned x(10 s) = 0.0791160345, 1.05e-8 from spec 5's value. This FMU held only its own library, not SUNDIALS, so whether it runs on another machine is untested. | TRACKED BUT WRONG (#236, M25) | Make micromamba the one user-level installer for OpenModelica, CalculiX and code_aster. Build it in M25, as ARC-8 says, so Phase 3 inherits it. | M | M25 |
| PHY-11 | P2 | **M25a as specified cannot model a machine.** Joints must form a tree (E408), and there are no contacts and no 3D view. That excludes the four-bar linkage and slider-crank, although spec 5's table promises "linkages". What is left is pendulums. MuJoCo does close loops through equality constraints ([docs](https://mujoco.readthedocs.io/en/stable/overview.html)). | Spec 5 "Multibody"; `spec-5-mujoco.md` "Not tried". | TRACKED BUT WRONG (#557) | Move M25a after the viewer, and add closed loops with a slider-crank benchmark to its scope. | S | After the first physics slice |
| PHY-12 | P2 | **"WebGL renders" is too weak a viewer test.** [Tauri's Linux page](https://v2.tauri.app/develop/debug/linux-graphics/) says WebGL can silently fall back to a slow path, that context creation still succeeds, and that the renderer always reads "Apple GPU". It lists blank windows and crashes, mostly on NVIDIA. | Spec 6 (P3-4) row; #602 asks only whether a page renders. | TRACKED BUT WRONG (#602, #322 item 3) | Measure frame time while rotating 200,000 triangles, on integrated graphics, NVIDIA and WSL 2. Plan a fallback: images rendered by the service, which PyVista already does off screen, or the user's browser. | S | Beta checkpoint, inside #602 |
| PHY-13 | P2 | **Nothing estimates or limits disk use.** One VTU per output time repeats the mesh each time. By my arithmetic a million hexahedra with eight 64-bit values is roughly 160 MB a step uncompressed, so 200 steps is about 32 GB. The remote target accepts 4 GiB back. | Spec 6 "Results" and "Resource estimator" (memory and time only); `1-model-format.md:1158`. | NEW | Estimate disk in the prepare step and refuse as E456 does. Default to the last step plus monitored values. Keep the format behind the `fields` index so VTKHDF can replace VTU, and allow fields to stay on the remote host. | M | Decide in the artefact contract (ARC-6); build with physics |
| PHY-14 | P2 | **Long runs do not fit the run model.** The default limit is 10 minutes, a service restart fails the run, and spec 6's contract has no restart. A three-mesh check multiplies the time. | `3-desktop-app.md:238`; ARC-13. | TRACKED loosely (ARC-13; Slurm #128 in Phase 4) | Physics runs take their limit from the estimate, after the user confirms it. Add an optional `restart` capability. Let a remote run continue without the desktop before any 3D flow is offered. | M | Contract before Phase 3; Slurm can wait |
| PHY-15 | P2 | **The solids benchmark set misses what breaks real parts.** All seven cases are simple shapes. None tests a thick plate, shells, bonded parts, distorted elements or an imported part with small faces. | Spec 6 table; one STEP part of six faces was tried. | TRACKED loosely ("where their licence allows") | Add NAFEMS LE10 (target 5.38 MPa at D, compressive, from search results for the Altair and Abaqus manuals; to be read at the source), an equilibrium and patch test, and about 20 varied STEP files with a recorded meshing success rate. | M | First physics milestone |
| PHY-16 | P2 | **Annex C should leave the plan, not wait in it.** Siemens withdrew OpenRadioss in October 2026. The fork depends on a closed reader that a volunteer had kept ([It's FOSS](https://itsfoss.com/news/siemens-openradioss-fork/), 5 Oct 2026), and the open reader crashed on every deck. | `spec-6-annex-c-explicit.md`. | TRACKED (#309) | List it under "Not planned", with annexes D, F, G, H and I. | S | Spec 6 now |

**PHY-1 and PHY-2, reproduced** (`mm/envs/gm/bin/python lock.py out`; Gmsh 4.15.2, CalculiX 2.24; 43 s in all):

| Cantilever 100 × 10 × 10 mm, element size | C3D4 tip error | C3D10 tip error | Minimum SICN |
|---|---|---|---|
| 10 mm | −52.5 % | −1.3 % | 0.36 |
| 5 mm | −53.2 % | −1.0 % | 0.34 |
| 2.5 mm | −16.8 % | −0.8 % | 0.29 |

| L-bracket, C3D10, element size | Tip deflection | Largest von Mises |
|---|---|---|
| 8 mm | 0.06605 mm | 19.43 MPa |
| 4 mm | 0.06632 mm | 25.99 MPa |
| 2 mm | 0.06645 mm | 32.95 MPa |
| 1.5 mm | 0.06651 mm | 38.11 MPa |

## Future state

**The smallest excellent product.** *User:* a student, maker or small workshop with one part. *Problem:* will it bend or break, and which thickness is enough? *Engine:* CalculiX. *Scope:* parametric shapes or one STEP solid, linear static, a sourced material, then natural frequencies and steady heat. The promise is a plain verdict, for example "Holds, with a margin of 2.1; settled within 3 % over three meshes; not checked: fatigue, bolts".

| Step | Content | When |
|---|---|---|
| Spike | One fixed STEP part to CalculiX to VTU to vtk.js in the real window, nothing configurable (#322 item 2, #602) | Beta checkpoint, a few days |
| M25 | OpenModelica, with the shared engine installer | As planned |
| Slice 1 | Part check: geometry, regions, quadratic mesh, linear static, viewer, trust report | First physics milestone after M29 |
| Slice 2 | Frequencies, steady heat, and M26's studies over thickness, hole size and load | Next |
| M25a | Multibody with closed loops and the 3D view | Then |
| Slice 3 | Internal flow and cooling: ducts, manifolds, heat sinks | Only if PHY-4, 5 and 7 pass |
| Not planned | Explicit impact, forming with remeshing, particles, electromagnetics, flowsheets, additive manufacturing, two-solver coupling, external aerodynamics | Reopen one at a time, each for a named user |

Physical models before 3D is the right order: lumped models answer many motor, circuit and heating questions in seconds, and M25 proves the installer. Multibody before 3D is not.

**What the app must do for a non-expert**

| Step | Behaviour |
|---|---|
| Geometry | Show overall size with units and ask "is this right?", because millimetre and metre errors are common. Name small faces and gaps that break meshing, and offer to ignore or suppress them. |
| Boundary conditions | Ask in words: "held still", "can slide", "pushed by", "air enters at". Draw reactions and flow directions back on the part before the run. |
| Physics choice | Compute Reynolds, Mach and Grashof numbers from the inputs, choose laminar or SST, and refuse what is outside the tested range. |
| Mesh failure | Say where on the part it failed, highlight it, and retry with recorded fallbacks. Never show a mesher's log alone. |
| Result | Verdict first, then three separate marks: solved, settled, applicable. Numerical error and input uncertainty (material, load) are shown apart, never added silently. |
| Evidence | Link the nearest passed benchmark and say how the user's case differs from it. |

**Decide before Phase 3, so Phase 2 closes no door**
1. The artefact contract (ARC-6): files by reference, sizes, partial fetch, fields left on a remote host.
2. Resource claims for cores, memory and disk (ARC-12, PHY-13).
3. The engine installer and its folder (PHY-10).
4. Viewer route and fallback (PHY-12).
5. Restart and detached runs (PHY-14).
6. GPU: record that no planned engine needs one. The low tier would gain more from good meshes than from a GPU solver.
7. Studies (M26) must accept "not settled" as an outcome, or an optimiser will chase mesh noise and corner stresses.

**Competitors, and where Ithax can win**

| Product | What I could check | Opening for Ithax |
|---|---|---|
| SimScale | [Pricing](https://www.simscale.com/pricing/): free plan with 2,000 core hours and 10 simulations; private projects listed only for paid plans, whose prices are on request | Private, offline, unlimited runs. Ithax will not match its meshing or cloud scale. |
| PrePoMax | [Downloads](https://prepomax.fs.um.si/downloads/): 3.0.0 of 2 Nov 2026, GPL-3, on .NET Framework 4.8 with a Windows installer | The direct free rival, deeper in CalculiX. Win on Linux, guidance, the trust report and studies. |
| FreeCAD FEM, CfdOF | [FreeCAD 1.1](https://freecad.github.io/Website/news/freecad-version-1-1-released/), 25 Mar 2026; CfdOF's mirror last changed July 2025 | Use it as the CAD partner: accept its STEP files. Do not build CAD. |
| Ansys Discovery | Included in Ansys Student, for education only (search result, page not opened) | Free for commercial use, with files anyone can open. |
| Surrogate tools | PhysicsNeMo 2.3.0, Apache-2.0 ([PyPI](https://pypi.org/project/nvidia-physicsnemo/)); SimScale sells physics AI as an option | Do not compete. M26's Gaussian processes over settled runs suit a small team. No field-predicting network in the plan. |

Ithax will not beat commercial CFD or FEA in depth. It can be the free tool that tells a beginner when not to believe the picture, keeps the full evidence, and joins the part to a study, a process model and a cost.

## Packages

"PyPI" and "conda-forge" mean the project's API record read on 2026-12-25; licence fields there can be wrong.

| Package | Advice | Licence, state |
|---|---|---|
| CalculiX 2.24 | Keep, first engine | GPL-2.0-only by the repository's own reading; separate process. conda-forge, 23 Nov 2026, also has Windows builds |
| code_aster | Keep as a cross-check in CI, not for users | GPL-3.0-or-later; conda-forge 18.2.1, 22 Dec 2026 |
| Gmsh | Keep for solids; hold at 4.15.2 | See PHY-9 |
| Netgen | Fallback mesher to trial when Gmsh fails | LGPL-2.1 (PyPI metadata), 6.2.2608, 1 Oct 2026 |
| build123d, cadquery, OCP | Do not add; the CAD is STEP from elsewhere | Apache-2.0; build123d 0.15.0, 18 Dec 2026 |
| VTK 9.7.3, PyVista 0.49.3, vtk.js | Keep | BSD, MIT, BSD-3-Clause |
| trame, meshio | Leave out, as planned; meshio's last release is January 2024 | Apache-2.0, MIT |
| OpenFOAM | Keep as the flow engine; reopen the line (PHY-8) | GPL-3.0-or-later. [Foundation 14](https://openfoam.org/release/14/), 14 Jul 2026; [ESI v2606](https://www.openfoam.com/news/main-news/openfoam-v2606) |
| SU2 8.5.0 | Not planned; shape and external aerodynamics are out of scope | LGPL-2.1-or-later; the ParMETIS block stands |
| code_saturne, Elmer | Not planned; neither name is on conda-forge | GPL-2.0-or-later; mixed LGPL and GPL (repository notes) |
| FEniCSx 0.11, MFEM 4.10, PyFR 3.1 | Refuse as user engines: they are toolkits where someone writes the equations or the solver | LGPL-3.0-or-later, BSD-3-Clause, BSD |
| FluidX3D | Refuse | [Licence](https://raw.githubusercontent.com/ProjectPhysX/FluidX3D/master/LICENSE.md): no commercial use, no military use, no AI training. Not open source and incompatible with this product |
| preCICE 3.5 | Postpone | LGPL-3.0; adapter limits in PHY-8 |
| OpenModelica 1.27.2, FMPy 0.3.32 | Keep; install through conda-forge | OSMC-PL, BSD-2-Clause |
| MuJoCo 4.2.0 | Keep, later (PHY-11) | Apache-2.0, 16 Dec 2026 |
| Project Chrono | Leave out until a vehicle user exists | Not re-checked |

**Planned choices that are wrong:** linear tetrahedra at Sketch, Gmsh as the only flow mesher, the OpenFOAM line picked for additive manufacturing, OpenModelica through apt, and OpenCourant kept as a planned engine.

## Journeys

| Persona | Task | Done when |
|---|---|---|
| Student | Load a bracket, hold one end, push the other | A verdict with a margin appears in under 10 minutes on a 4-core laptop, and agrees with the hand calculation shown beside it |
| Maker | Import a STEP file drawn in inches | The app shows the size, the user confirms it, and the result is right |
| Workshop owner | Find the thinnest plate that holds | A study returns a thickness, and only settled results were compared |
| Beginner | Put a load on a part with a sharp inner corner | The app says the peak stress has no limit there and suggests a fillet |
| Anyone | Import a part that will not mesh | The faulty faces are highlighted with one suggested action |
| Engineer | Defend a result to a reviewer | One report gives inputs, sources, meshes, convergence, balances, versions and the nearest benchmark |
| Lecturer | Hand out a part with a wrong support | Students find the mistake from the drawn reactions |

## Not checked
- No OpenFOAM, SU2, Elmer or code_aster run, and no snappyHexMesh or cfMesh trial. PHY-4 rests on the repository's trial and vendor pages.
- WebGL in the Tauri window or under WSL 2, and any GPU.
- Gmsh 5.0.0 was read, not run: this container lacks `libGLU`.
- The FMU of PHY-10 on a machine without OpenModelica.
- OpenLB, Palabos, Chrono and OpenCourant's current release. The NASA turbulence pages returned 404 when I opened them, although search still lists them at crumsey.github.io, so their home must be confirmed first.
- COMSOL, Simcenter and commercial Ansys prices. GitHub activity was not readable from here, so maintenance is judged by package dates and project pages.
- The thresholds in PHY-6 are my engineering judgement and need tuning on benchmarks. The disk figure in PHY-13 is arithmetic, not a measurement.
