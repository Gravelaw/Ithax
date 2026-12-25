# Spec 7: Physics and Forces Catalogue

> Version 0.3 · engine assignments checked by the spec 6 and 7 research session and its council (#121) · working copy in the repository (source of truth) · changes are listed under "Changes in this version".

This is the master list of physical effects the product will offer, the standard model for each, and the engine that provides it. Each entry becomes a selectable physics option in the model file (spec 6 "Model file for physics domains").

The annex column refers to spec 6. The "Evidence" column says how the engine assignment was checked in this research:
- **Test:** the engine was installed and run on a case with a known answer, in the note named.
- **Ran:** the engine ran the feature, but with no known answer to compare.
- **Docs:** read in the engine's manual or source, not run.
- **None:** no open engine was found.

Every entry is still `planned` (rule 3): no adapter exists. Evidence is research provenance for this spec, not something the app shows: once an annex is built, its benchmark replaces it. The textbook or paper that defines each standard model, and its range of validity, is in `docs/research/spec-7-standard-models.md`, one line per row.

> **Warning: partly confirmed.** Rows marked "Docs" or "None" are not confirmed by test (rule 4). Confirm each when its annex is written, and update this catalogue. Rows whose engine waits on an owner decision name the decision (spec 6 "Owner decisions"). See "Known gaps" in the Build guide.

## Loads and forces

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `gravity_inertia` | Gravity, inertia, centrifugal force | Body forces | CalculiX | A | Docs (`*DLOAD` `GRAV`, `CENTRIF`) |
| `surface_load` | Point force, moment, pressure, surface traction | Applied loads on named regions; forces and moments through distributing couplings | CalculiX | A | Test: cantilever, plate with a hole (`spec-6-annex-a-calculix.md`) |
| `hydrostatic_traction` | Hydrostatic pressure, tangential traction | Pressure varying with depth; shear on a face | CalculiX, partial: per-face constant values unless a compiled user load is accepted | A | Docs |
| `bolt_pretension` | Bolt pre-tension | Pre-tension section | CalculiX | A | Docs (`*PRE-TENSION SECTION`) |
| `spring_damper` | Springs and dampers | Linear and nonlinear elements | MuJoCo (spec 5, #231); CalculiX | Phase 2, A | Docs (CalculiX `*SPRING`, `*DASHPOT`) |
| `joint_force` | Joint and constraint forces in mechanisms | Multibody equations | MuJoCo (spec 5, #231) | Phase 2 | Test in spec 5 (`spec-5-mujoco.md`) |
| `thermal_expansion` | Thermal expansion | Thermal strain | CalculiX, code\_aster | A | Test: heated bar with fixed ends, −0.004 % |
| `flow_load` | Drag, lift and pressure loads from flow | Computed from the flow solution | OpenFOAM 14 (`forces` function object), SU2 | B | Docs |
| `buoyancy` | Buoyancy and natural convection | Density variation with temperature (Boussinesq) | OpenFOAM 14 | B | Docs |
| `free_surface` | Surface tension and free surfaces | Volume-of-fluid method | OpenFOAM 14 (`incompressibleVoF`) | B, I | Docs |
| `impact` | Impact and shock | Explicit time integration | OpenCourant, once #309's gates hold | C | Test: elastic bar on a rigid wall (`spec-6-annex-c-explicit.md`) |
| `em_force` | Magnetic and electric forces | Maxwell's equations | Elmer | G | Docs |
| `beam_truss` | Trusses, beams and frames | 1D beam and truss elements | CalculiX (B31, B32, expanded to 3D), code\_aster | A | Docs |

## Vibration, stability and dynamics

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `natural_frequency` | Natural frequencies and mode shapes | Eigenvalue analysis | CalculiX; code\_aster | A | Test: simply supported beam, −0.04 % of the shear-corrected value (CalculiX); cantilever frequencies within 0.26 % of Euler–Bernoulli (code\_aster) |
| `buckling` | Buckling load | Linear eigenvalue buckling | CalculiX | A | Test: pinned column, −0.21 % |
| `harmonic_response` | Response at a set frequency | Harmonic analysis with damping | CalculiX (`*STEADY STATE DYNAMICS`), code\_aster | A | Docs |
| `transient_response` | Response to a time-varying load | Implicit transient dynamics, modal or direct | CalculiX (`*DYNAMIC`, `*MODAL DYNAMIC`), code\_aster | A | Docs |

## Contact, friction and wear

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `contact` | Contact between bodies | Penalty or constraint methods | CalculiX (node-to-face, face-to-face; mortar contact failed on 2D elements), code\_aster, OpenCourant | A, C | Test: Hertz cylinder on flat, −1.66 % (CalculiX); rigid wall (OpenCourant) |
| `coulomb_friction` | Sliding friction | Coulomb law | CalculiX, OpenCourant | A, C | Docs |
| `forming_friction` | Friction in forming at high pressure | Shear-factor (Tresca) law, or Coulomb with a shear cap `min(μp, m·k)` | Not found in OpenCourant or CalculiX 2.22; code\_aster and Kratos not checked. A labelled Coulomb approximation is the default once annex D has a milestone (#315) | D | None (`spec-7-forming-friction.md`) |
| `friction_heat` | Heat from friction | Frictional work added to the heat equation | CalculiX (`*GAP HEAT GENERATION`, coupled steps), OpenCourant | A, C, D | Docs |
| `wear` | Wear of tools and surfaces | Archard law from contact pressure and sliding distance | Product code (calculator) on solver output | A, D | — |

The friction law for forming follows the process class (`spec-7-forming-friction.md`): Coulomb for cold forming with good lubrication, Coulomb with a shear cap or a shear factor for hot forming. A template states its law and value.

## Lubrication

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `reynolds_film` | Thin-film pressure in a lubricated contact | Reynolds equation | Elmer ReynoldsSolver (LGPL-2.1-or-later module), planned with no milestone until a case needs it (#311) | A | Docs; FreeFEM reproduced the plane slider to 4e-10 as a research reference (`spec-7-unresearched-domains.md`) |
| `journal_bearing` | Fluid-film journal bearings | Short-bearing (Ocvirk) and finite-bearing solutions | ROSS 3.2, as a separate process, planned with no milestone until a case needs it (#311) | A | Test: short bearing within −0.59 % to +2.4 % |
| `bearing_sizing` | Bearing sizing | Sommerfeld number, Petroff friction | Product code (calculator) | A | — |
| `ehl_film` | Elastohydrodynamic film | Hamrock–Dowson film thickness | Product code (calculator) | A | — |

## Material behaviour

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `elasticity` | Elastic deformation | Linear elasticity, isotropic or directional | CalculiX | A | Test: annex A benchmarks |
| `plasticity` | Permanent deformation | Von Mises plasticity with hardening | CalculiX, code\_aster, OpenCourant | A, C | Test: perfectly plastic copper rod, +2.6 % against a code-to-code reference (OpenCourant); Docs (CalculiX) |
| `cold_flow_stress` | Cold flow stress | Hollomon, Ludwik, Voce hardening, with an optional strain-rate factor | Engine material card; product code (calculator) at Sketch | A, D | Docs |
| `hot_flow_stress` | Flow stress dependent on strain rate and temperature | Johnson–Cook; Hensel–Spittel; Arrhenius (Zener–Hollomon) | Johnson–Cook: CalculiX (implicit), OpenCourant (LAW2); Hensel–Spittel: OpenCourant (LAW103) | C, D | Ran: Johnson–Cook copper rod, no published value for that geometry (OpenCourant). A calculator check reproduced a CC BY paper's printed values (`spec-7-open-material-data.md`) |
| `creep` | Slow deformation under load | Creep laws such as Norton | code\_aster, CalculiX (`*CREEP`) | A | Docs |
| `hyperelasticity` | Rubber-like behaviour | Hyperelastic models | CalculiX | A | Docs |
| `viscoelasticity` | Time-dependent stiffness | Viscoelastic models | code\_aster; CalculiX has none outside a user material | A | Docs |
| `damage` | Damage and fracture | Failure criteria with element removal | OpenCourant | C | Docs |
| `fatigue` | Fatigue life | Stress-life and strain-life curves | Product code (calculator) on solver output | A | — |
| `crystal_plasticity` | Grain-scale deformation and texture | Crystal plasticity | DAMASK 3.1 (AGPL-3.0-or-later), separate process | E | Docs |
| `orthotropic` | Layered and directional materials | Orthotropic elasticity; layered shells | CalculiX, code\_aster | A | Docs |

## Heat

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `conduction` | Conduction | Fourier's law | CalculiX | A | Test: cooling fin, +0.025 % |
| `surface_heat` | Surface convection, radiation, applied heat flux | Boundary conditions on named regions | CalculiX (`*FILM`, `*RADIATE`, `*DFLUX`) | A | Test: fin with convection |
| `cavity_radiation` | Radiation between surfaces | View-factor (cavity) radiation | CalculiX | A | Docs (manual) |
| `conjugate_heat` | Heat exchange between fluid and solid | Multi-region conjugate heat transfer in one solver; two solvers coupled when the solid also needs stress | OpenFOAM 14 `foamMultiRun`; two solvers through preCICE (Open, #306) | B | Ran: OpenFOAM's multi-region tutorial, no known answer |
| `melting` | Melting and solidification | Enthalpy method with latent heat | OpenFOAM 14 `solidificationMelting`; AdditiveFOAM 2.0 | I | Docs |
| `plastic_work_heat` | Heat from plastic work | Fraction of plastic work added as heat (Taylor–Quinney) | OpenCourant (LAW2 all work, LAW103 a fraction); not found in CalculiX | C, D | Docs |
| `induction_heating` | Induction and resistance heating | Eddy currents coupled to heat | Elmer | G | Ran: Elmer's regression tests `InductionHeating2`, `InductionHeating4`, against stored results |

## Fluids

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `incompressible_flow` | Laminar and turbulent flow | Navier–Stokes with turbulence models | OpenFOAM 14 | B | Test: laminar Poiseuille, cavity and duct (`spec-6-annex-b-openfoam.md`); turbulence Docs |
| `compressible_flow` | High-speed compressible flow, shape optimisation | Compressible solvers with adjoint method | SU2 8.5, serial build | B | Test: laminar Poiseuille, against the flow rate SU2 carries (−5.1 % against the nominal); compressible and adjoint Docs |
| `two_phase_flow` | Two fluids with an interface | Volume-of-fluid method | OpenFOAM 14 | B | Docs |
| `special_fluids` | Non-Newtonian fluids, porous media, rotating machinery | Solver options | OpenFOAM 14 | B | Docs |
| `fsi` | Fluid-structure interaction | Coupled solvers | preCICE 3.5 (Open, #306) | B | Test of preCICE alone: data exchange between two processes |
| `particle_laden_flow` | Particles carried by a fluid | Coupled particle and flow solvers | None adopted: MFiX dropped (licence, distribution); OpenFOAM's Lagrangian solvers and Yade's OpenFOAM coupling to try | F | None |

## Materials and metallurgy

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `phase_equilibrium` | Phase diagrams and phase fractions at equilibrium | CALPHAD method | pycalphad 0.12 (MIT) | E | Test: Fe–C eutectoid (999.69 K, 0.762 wt% C) and eutectic within 0.01 K of the assessment (`spec-6-annex-e-materials.md`) |
| `phase_transformation` | Phase change during cooling and heating | Transformation kinetics: Johnson–Mehl–Avrami–Kolmogorov, Koistinen–Marburger | code\_aster (`CALC_META`, Waeckel model with a `DEFI_TRC` diagram); product code (calculator) for quick estimates | E | Docs |
| `hardness` | Hardness after heat treatment | Mixture rule over phase fractions | code\_aster (`DURT_META`); product code (calculator) | E | Docs |
| `quench_stress` | Residual stress and distortion from quenching | Coupled thermal, metallurgical and mechanical analysis | code\_aster | E | Docs |
| `carbon_diffusion` | Carbon diffusion in case hardening | Fick's laws | To confirm: a diffusion solver (CalculiX's heat analogy, Elmer) | E | None |
| `recrystallization` | Recrystallization and grain growth in hot forming | Semi-empirical kinetics (Sellars; Beynon–Sellars; Hodgson–Gibbs), pass by pass | Product code (calculator) on solver output; DAMASK for research | D, E | — (`spec-7-microstructure.md`) |
| `solidification_grains` | Grain structure from solidification | Cellular automata on thermal history | AdditiveFOAM with ExaCA 2.0 (MIT) | I | Docs |
| `precipitation` | Precipitation and ageing | Kampmann–Wagner numerical (KWN) nucleation and growth | kawin 0.5 (MIT), an engine: it integrates a size distribution. After the annex E benchmarks, in Phase 3's backlog (#315) | E | Test: Al–Zr precipitate fraction 0.01550 at 500 h against 0.01560 at equilibrium (`spec-7-microstructure.md`) |

## Electromagnetics and particles

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `static_em` | Static electric and magnetic fields | Low-frequency Maxwell | Elmer (2D and 3D); GetDP for 2D | G | Test: coaxial line, C′ and L′, Elmer equal to GetDP |
| `eddy_current` | Eddy currents | Low-frequency Maxwell, harmonic | Elmer | G | Ran: Elmer's regression test `mgdyn2D_em_harmonic`, against stored results |
| `rf_waves` | Radio-frequency waves and antennas | Time-domain Maxwell; vector Helmholtz | openEMS (not built); Elmer VectorHelmholtz | G | Docs (openEMS); Ran: Elmer's regression test `VectorHelmholtzWaveguide`, against stored results |
| `grain_contact` | Contact between grains | Hertz normal contact; Mindlin tangential | LAMMPS GRANULAR (#308), Yade once its open ports are settled; LIGGGHTS-PUBLIC not adopted | F | Test: Hertz contact time (normal only; tangential not tested) |

## Acoustics (deferred, #311)

Deferred: spec 6 "Deferred domains" names the candidates and the benchmark to use. The rows stay so the research is not lost; none is planned.

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `reverberation` | Reverberation time of a room | Sabine and Eyring, with a stated diffuse-field limit | Product code (calculator) | Deferred | — |
| `room_acoustics` | Sound in rooms | Image-source method | pyroomacoustics 0.10 (MIT) | Deferred | Ran: not comparable with Sabine, since its rectangular room is not a diffuse field (`spec-7-unresearched-domains.md`) |
| `acoustic_modes` | Acoustic modes and harmonic sound fields | Helmholtz equation | Elmer HelmholtzSolve (LGPL-2.1-or-later module) | Deferred | Ran: Elmer's regression test `HelmholtzPlaneWaves`, against stored results; FreeFEM reproduced seven non-zero cavity modes and the zero mode within 6.4e-7 as a research reference |

## Rolling

From the rolling-mill reference case (spec 6); M37 (once the placeholder P3-1) builds the calculators and the Sketch rolling template (#315). Each calculator needs a published worked example before it is offered (rule 2). A calculator whose formula is implicit in one unknown names, in its row, the unknown, its bracket and the bracket's source (build guide rule 7, #310); these are filled in before M37 starts. Quadrature and ODE integration (Orowan's equation, Tomé–Voce means) and dense linear algebra (the prototype's chatter matrix) are not calculators: they go to engines.

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `roll_force` | Roll force and torque, one cold flat pass | Sims; Bland–Ford–Hill | Product code (calculator). PyRolL 3.1 (BSD-3-Clause) targets hot groove rolling and is a planned annex D engine, not this template's (#311) | D | Ran: hot flat C45 pass, PyRolL 845.02 kN against the trial's own slab-method estimate of 886.47 kN, a plausibility check only (`spec-7-machine-elements.md`) |
| `roll_flattening` | Elastic roll flattening | Hitchcock deformed radius, with Sims or Bland–Ford–Hill; implicit in R′ unless Hill's form reduces it to a quadratic in √R′ (to check against a published derivation) | Product code (calculator) | D | — |
| `forward_slip` | Forward slip and neutral point | Neutral-angle formula of the Sims or Bland–Ford solution | Product code (calculator) | D | — |
| `roll_bite_film` | Inlet film in a roll bite | Wilson–Walowit formula | Product code (calculator); a published worked example is still needed | D | — |
| `lambda_ratio` | Film thickness ratio Λ in the roll bite | Inlet film over composite roughness | Product code (calculator); a published worked example is still needed | D | — |
| `strip_tension` | Strip tension, mass flow, mill stretch | `T = σ·b·h`; `b·h·v` constant; gaugemeter `h = S + F/M` | Product code (calculator) | D | — |
| `roll_stack` | Roll stack deflection and crown | Beams on elastic contact, or 3D | CalculiX | A | — |
| `thermal_crown` | Thermal crown | Thermal expansion of the roll temperature field | CalculiX (axisymmetric heat), product code (calculator) on its output | A | — |
| `strip_flatness` | Strip flatness and buckling | Pre-stressed shell buckling | CalculiX (`*BUCKLE`) | A | — |
| `chatter` | Chatter stability | Linear stability of the stand with tension feedback; single-degree critical speed | Spec 5 physical system (OpenModelica, FMPy); product code (calculator) for the closed form | Phase 2, D | — |
| `band_frequencies` | Band pitch and order frequencies | Pitch from roll diameter and forward slip; roll, gear and bearing orders; spectrum of a signal | Product code (calculator); spec 6 "Signals and spectra" | D | — |
| `coil_winding` | Coil winding stresses | Radial accretion (Hakiel-type) model | None: no open engine found | — | None |

## Injection moulding

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `mould_filling` | Mould filling (waits for annex B's OpenFOAM line and a maintained port, #311) | Non-isothermal non-Newtonian flow with a free surface | None adopted: openInjMoldSim (GPL-3.0-or-later) needs OpenFOAM 7 and has had no commits since 2021-01-29 | I | Docs |
| `runner_flow` | Fill time, runner pressure drop | Power-law flow in a runner; volume over flow rate | Product code (calculator), offered only once a published worked example is found (#311) | I | — |

## Machine elements and standard calculations

Closed-form or code-based calculations, not field solvers: product code under the calculator rule, each tested against a published worked example. Calculators re-derive formulas, cited to the original paper or an open source, and name the standard as the design basis; none claims compliance with ISO, AGMA or DIN. No table, chart or figure from a standard or a textbook is copied into Ithax: a tabulated factor from a standard is a user input with its clause named, or comes from an openly licensed closed form (#312; `spec-7-machine-elements.md`).

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `gear_stress` | Gear tooth bending and contact stress | Lewis, then AGMA-style formulas (Shigley ch. 14) | Product code (calculator) | A or Phase 2 | Test: Shigley Example 14-1 |
| `bearing_life` | Rolling bearing life | L10 life (Lundberg–Palmgren) | Product code (calculator) | A or Phase 2 | Test: Shigley Example 11-1 |
| `shaft` | Shaft under combined load | Stress-life with stress concentration (Goodman family, Peterson factors) | Product code (calculator) | A or Phase 2 | — |
| `bolted_joint` | Bolted joint | Preload, stiffness (frustum), separation, fatigue | Product code (calculator) | A or Phase 2 | Test: Shigley Examples 8-2 and 8-4 |
| `spring_design` | Springs | Closed-form helical spring design | Product code (calculator) | A or Phase 2 | Test: Shigley Example 10-1 |
| `belt_drive` | Belt and chain drives | Euler–Eytelwein; closed-form drive design | Product code (calculator) | A or Phase 2 | — |

The Shigley examples came within 2.1e-3 of the printed answers. The numbers were taken from third-party copies and are re-read from a purchased copy before they become tests (proposed tolerance 0.5 %). Each worked example is cited by reference, with its inputs and result restated and no text or figure copied (#312).

## Material data (Proposed, #312)

Decided by #312 (2026-12-04, option A narrowed). Ithax's package distributes only data whose licence text was read and recorded as redistributable.

- **One record per value:** `property`, `value`, `unit`, `temperature` range, `source` with a locator (DOI, table or page), `licence` with its version, `read` (date), `checked` (a value from the same source that the record reproduces) and an optional `note`. A library record missing any of these is E458 (spec 6). A model temperature outside a record's range is W462.
- **Property names** are identifiers, defined once here and extended by each annex spec with its entries' required properties (rule 1): `density`, `youngs_modulus`, `poisson_ratio`, `thermal_expansion`, `conductivity`, `specific_heat`, `yield_stress`, `hardening` (a law and its coefficients), `flow_stress` (a law and its coefficients), `viscosity`, `electrical_conductivity`, `relative_permeability`.
- **A library** is a versioned file in the package, `materials/<library>.json`, with a semantic `version` recorded in each run's manifest. `packaging/linux/licences.json` and the licences page list each data file with its licence and attribution.
- **Licence classes:**
  - Accepted: CC0; CC BY 4.0 (earlier versions only after their text is read); ODbL 1.0 with DbCL 1.0; NIST data that is not SRD, whose terms give a worldwide right to copy, modify and distribute with an acknowledgement and a change notice.
  - Not admitted now: CC BY-SA, which needs its own decision when a named template needs it.
  - Refused: NIST SRD; "self-use only" sources such as MatNavi; sources whose terms could not be read; tables from paywalled papers.
- **CC BY:** the attribution names the author, title, DOI and licence, and says whether the value was changed. A printed value that does not reproduce is not admitted until its check passes. A correction is recorded as a change.
- **ODbL:**
  - each ODbL database or subset is a file of its own, under ODbL 1.0, with the licence text and the upstream notice kept (§4.2);
  - the subset is published openly in the repository as a derivative database (§4.4, §4.6);
  - it is never merged into a file of data under other licences, and no technical restriction is applied to it;
  - every result computed from it (result file, report, export) carries the §4.3 notice.
- **NIST non-SRD:** NIST is acknowledged, and a modified value is marked as modified.
- **A calculator check per coefficient set:** each set reproduces a value printed in its source before it enters the library. The trial (Dai et al. 2020, Al–4.8Mg, CC BY) shows why:
  - Tables 2 and 4 were reproduced 20 of 20.
  - Table 3 was reproduced 16 of 20: its 460 °C column is computed at 440 °C.
  - Equation 16 reproduced none of Table 5's 12 values.
  - Equation 24 and Table 6 disagree on one sign.
- **The Fe–C database** for annex E is the `mc_fe` subset of MatCalc's open steel database (ODbL 1.0, DbCL 1.0, stated in the file), under the ODbL rules above. For pycalphad it is converted by a filter that changes no number and keeps the file's ODbL notice and copyright line (the trial's converter dropped them; §4.2 forbids that). Naraghi et al. (2014) are used only after the owner confirms its CC BY statement in a browser (the publisher's page returned 403 here). The databases inside the pycalphad wheel are not a licence source. Not redistributable: Hallstedt's Fe–C collection, the NIMS files, and the databases pycalphad's wheel ships.
- **Not copied:** Johnson and Cook's 1983 constants. Roll-material data stays user-supplied until an accepted source is found.
- **Gaps:** roll materials; steel hot flow stress from a CC BY 4.0 C–Mn source, still to choose; an end-quench curve that may be reproduced.

## What the materials research found

- **Phase equilibria are well served.** pycalphad is MIT-licensed, reads the standard thermodynamic database format, and with an ODbL database reproduced the published Fe–C eutectoid and eutectic.
- **Heat treatment has a ready engine.** code\_aster includes a metallurgical transformation model (Waeckel, from a CCT diagram) and a hardness calculation (`CALC_META`, `DURT_META`); its sequential build is free of ParMETIS.
- **Grain-scale mechanics has a mature research code.** DAMASK 3.1 is AGPL-3.0-or-later (sdist `LICENSE`); its PyPI package is only the pre- and post-processing library, and the solvers need PETSc, MPI, HDF5 and FFTW.
- **Precipitation has an open engine.** kawin (MIT) implements KWN; PRISMS-PF (LGPL-2.1-or-later) is a phase-field research code.
- **Manufacturing processes build on OpenFOAM.** AdditiveFOAM 2.0 needs OpenFOAM 14 (Foundation). The open beam-welding, laser-welding and direct-chill casting solvers need OpenFOAM 6, 10 and 9, none packaged for Ubuntu 24.04, so they are references, not engines.
- **Data is the real gap.** Flow stress curves, transformation diagrams and alloy databases for commercial alloys are mostly proprietary; open-access papers carry coefficients with errors that a check against their own printed values catches.

## Rules for catalogue entries

1. Every entry names the material properties it needs. The app asks for exactly those.
2. Every entry has at least one benchmark before it is offered to users.
3. Every entry carries a status: planned, adapter built, or verified.
4. Every engine assignment is confirmed when its annex spec is written, by testing the engine, not by reading about it.
5. New entries are added here first, then implemented.
6. An entry whose engine is "Product code (calculator)" applies a closed-form or published empirical model to inputs or engine output and never integrates a field; the Build guide's rule 7 defines the boundary (#310): a formula implicit in one real unknown may be solved only by SciPy's bracketing root finder through the one shared helper, never by a hand-written loop; quadrature, ODE integration and dense linear algebra are not calculators.
7. Every entry names the reference that defines its model and states the range over which it holds (`spec-7-standard-models.md`).

## Research before building

Done in this research (notes `docs/research/spec-7-*.md`): standard models for every row, friction in forming, microstructure and precipitation, open material data, the unresearched domains (injection moulding, acoustics, lubrication), 2D electromagnetics (GetDP; xfemm excluded for its licence), and machine elements. Still to do:

- **Every row marked "Docs" or "None":** test it when its annex is written.
- **Worked examples** for Koistinen–Marburger, JMAK, Wilson–Walowit, the runner pressure drop and the rolling calculators: a value printed in the source, read on the page.
- **Shigley's examples** re-read from a purchased copy.
- **Tangential (Mindlin) grain contact** in LAMMPS and Yade.
- **Particles carried by a fluid:** an engine to replace MFiX.
- **Carbon diffusion:** an engine and a case.
- **Coil winding:** an engine, or leave it out.

## Acceptance tests

- [ ] Each entry whose status is `adapter built` or `verified` maps to its id as a schema option, the adapter or calculator that provides it, and at least one benchmark. A test checks this over the catalogue data file (`src/ithax/physics/catalogue.json`, checked against this spec's tables as `tests/test_phase_2_milestones.py` checks the milestone table).
- [ ] An entry id never changes once a model file can name it (`tests/compat/`).
- [ ] Selecting an entry in the app prompts for its required material properties and nothing else.
- [ ] The app shows each offered entry's status and its benchmark result against the known answer.
- [ ] A starter material library covers the materials used in all templates, with the source, licence and check of every value recorded.
- [ ] A library value without a source or licence is E458.

## Changes in this version

Unreleased:

- 2026-12-25 (`docs/decisions/2026-12-25-every-domain-planned.md`): the Rolling group is M37, and M38 builds the first calculators for alloys and gases.

2026-12-04, owner decisions by the owner's delegated judge (#121):

- #311: acoustics rows deferred, no annex J; ROSS and Elmer ReynoldsSolver planned with no milestone; the roll-bite film and a Λ ratio row in Rolling; PyRolL a planned hot-rolling engine, not the rolling template's; injection-moulding calculators only once a worked example is found; `docs/decisions/2026-12-04-physics-new-domains.md`.
- #310: rule 6 follows the new rule 7; implicit rolling calculators name their unknown, bracket and source; `docs/decisions/2026-12-04-rule-7-physics.md`.
- #315: the Rolling group is P3-1; `docs/decisions/2026-12-04-phase-3-milestones.md`.
- #312: material data's licence classes narrowed (CC BY-SA not admitted now), the record's locator and licence version, CC BY attribution, the ODbL rules, NIST's acknowledgement, the Fe–C database conditions, and the calculators' rules on tables and compliance claims; `docs/decisions/2026-12-04-material-data-licences.md`.
- #306, #308, #309: the conjugate-heat, FSI, grain-contact and impact rows name their decisions (`docs/decisions/2026-12-04-openfoam-line.md`, `docs/decisions/2026-12-04-physics-engine-installation.md`, `docs/decisions/2026-12-04-annex-c-opencourant.md`).

2026-12-03, version 0.3, spec 6 and 7 research session and council (#121):

- An "Id" column, one identifier per entry, for spec 6's `physics` key and `Capabilities.catalogue`.
- An "Evidence" column for every row, from the trials and manuals of `docs/research/spec-6-*.md` and `spec-7-*.md`; references and validity ranges in `spec-7-standard-models.md`; rule 7 added.
- Engine corrections from the research:
  - Springs and joints on MuJoCo (spec 5, #231) in place of Project Chrono.
  - Viscoelasticity on code\_aster.
  - Heat from friction on CalculiX and OpenCourant; heat from plastic work on OpenCourant.
  - Johnson–Cook also in CalculiX; Hensel–Spittel in OpenCourant.
  - Shear-factor friction found in no open engine.
  - Conjugate heat transfer on `foamMultiRun`.
  - MFiX dropped.
  - Precipitation on kawin.
  - LIGGGHTS-PUBLIC not adopted.
  - DAMASK AGPL-3.0-or-later.
  - OpenRadioss replaced by OpenCourant.
- Acceptance rows apply to built entries and a catalogue data file; the app shows status and benchmark results, not evidence. Material data gains property names, a library file, E458 and W462, and the ODbL rules. The council's findings and their disposition: `docs/research/spec-6-7-council.md`.
- New groups: lubrication, cold flow stress, eddy currents, acoustics, rolling, injection moulding; machine-element models and worked examples named; a "Material data" section with the record format, licence classes and the Fe–C database.
