# Spec 7: Physics and Forces Catalogue

> Version 0.3 · engine assignments checked by the spec 6 and 7 research session and its council (#121) · working copy in the repository (source of truth) · changes are listed under "Changes in this version".

This is the master list of physical effects the product will offer, the standard model for each, and the engine that provides it. Each entry becomes a selectable physics option in the model file (spec 6 "Model file for physics domains").

The annex column refers to spec 6. The "Evidence" column says how the engine assignment was checked in this research:
- **Test:** the engine was installed and run on a case with a known answer, in the note named.
- **Ran:** the engine ran the feature, but with no known answer to compare.
- **Docs:** read in the engine's manual or source, not run.
- **None:** no open engine was found.

Every entry is still `planned` (rule 3): no adapter exists. The textbook or paper that defines each standard model, and its range of validity, is in `docs/research/spec-7-standard-models.md`, one line per row.

> **Warning: partly confirmed.** Rows marked "Docs" or "None" are not confirmed by test (rule 4). Confirm each when its annex is written, and update this catalogue. Rows whose engine waits on an owner decision name the decision (spec 6 "Owner decisions"). See "Known gaps" in the Build guide.

## Loads and forces

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Gravity, inertia, centrifugal force | Body forces | CalculiX | A | Docs (`*DLOAD` `GRAV`, `CENTRIF`) |
| Point force, moment, pressure, surface traction | Applied loads on named regions; forces and moments through distributing couplings | CalculiX | A | Test: cantilever, plate with a hole (`spec-6-annex-a-calculix.md`) |
| Hydrostatic pressure, tangential traction | Pressure varying with depth; shear on a face | CalculiX, partial: per-face constant values unless a compiled user load is accepted | A | Docs |
| Bolt pre-tension | Pre-tension section | CalculiX | A | Docs (`*PRE-TENSION SECTION`) |
| Springs and dampers | Linear and nonlinear elements | MuJoCo (spec 5, #231); CalculiX | Phase 2, A | Docs (CalculiX `*SPRING`, `*DASHPOT`) |
| Joint and constraint forces in mechanisms | Multibody equations | MuJoCo (spec 5, #231) | Phase 2 | Test in spec 5 (`spec-5-mujoco.md`) |
| Thermal expansion | Thermal strain | CalculiX, code\_aster | A | Test: heated bar with fixed ends, −0.004 % |
| Drag, lift and pressure loads from flow | Computed from the flow solution | OpenFOAM 14 (`forces` function object), SU2 | B | Docs |
| Buoyancy and natural convection | Density variation with temperature (Boussinesq) | OpenFOAM 14 | B | Docs |
| Surface tension and free surfaces | Volume-of-fluid method | OpenFOAM 14 (`incompressibleVoF`) | B, I | Docs |
| Impact and shock | Explicit time integration | OpenCourant (Q4) | C | Test: elastic bar on a rigid wall (`spec-6-annex-c-explicit.md`) |
| Magnetic and electric forces | Maxwell's equations | Elmer | G | Docs |
| Trusses, beams and frames | 1D beam and truss elements | CalculiX (B31, B32, expanded to 3D), code\_aster | A | Docs |

## Vibration, stability and dynamics

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Natural frequencies and mode shapes | Eigenvalue analysis | CalculiX; code\_aster | A | Test: simply supported beam, −0.04 % (CalculiX); within 0.26 % (code\_aster) |
| Buckling load | Linear eigenvalue buckling | CalculiX | A | Test: pinned column, −0.21 % |
| Response at a set frequency | Harmonic analysis with damping | CalculiX (`*STEADY STATE DYNAMICS`), code\_aster | A | Docs |
| Response to a time-varying load | Implicit transient dynamics, modal or direct | CalculiX (`*DYNAMIC`, `*MODAL DYNAMIC`), code\_aster | A | Docs |

## Contact, friction and wear

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Contact between bodies | Penalty or constraint methods | CalculiX (node-to-face, face-to-face; mortar contact failed on 2D elements), code\_aster, OpenCourant | A, C | Test: Hertz cylinder on flat, −1.66 % (CalculiX); rigid wall (OpenCourant) |
| Sliding friction | Coulomb law | CalculiX, OpenCourant | A, C | Docs |
| Friction in forming at high pressure | Shear-factor (Tresca) law, or Coulomb with a shear cap `min(μp, m·k)` | None found in an open engine. Offered as a labelled Coulomb approximation (Q10) | D | None (`spec-7-forming-friction.md`) |
| Heat from friction | Frictional work added to the heat equation | CalculiX (`*GAP HEAT GENERATION`, coupled steps), OpenCourant | A, C, D | Docs |
| Wear of tools and surfaces | Archard law from contact pressure and sliding distance | Product code (calculator) on solver output | A, D | — |

The friction law for forming follows the process class (`spec-7-forming-friction.md`): Coulomb for cold forming with good lubrication, Coulomb with a shear cap or a shear factor for hot forming. A template states its law and value.

## Lubrication

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Thin-film pressure in a lubricated contact | Reynolds equation | Elmer ReynoldsSolver (LGPL-2.1-or-later module) | A | Docs; FreeFEM reproduced the plane slider to 4e-10 as a research reference (`spec-7-unresearched-domains.md`) |
| Fluid-film journal bearings | Short-bearing (Ocvirk) and finite-bearing solutions | ROSS 3.2, as a separate process | A | Test: short bearing within −0.59 % to +2.4 % |
| Bearing sizing | Sommerfeld number, Petroff friction | Product code (calculator) | A | — |
| Elastohydrodynamic film | Hamrock–Dowson film thickness | Product code (calculator) | A | — |
| Inlet film in a roll bite | Wilson–Walowit formula | Product code (calculator); a published worked example is still needed | D | — |

## Material behaviour

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Elastic deformation | Linear elasticity, isotropic or directional | CalculiX | A | Test: annex A benchmarks |
| Permanent deformation | Von Mises plasticity with hardening | CalculiX, code\_aster, OpenCourant | A, C | Test: perfectly plastic copper rod, +2.6 % against a code-to-code reference (OpenCourant); Docs (CalculiX) |
| Cold flow stress | Hollomon, Ludwik, Voce hardening, with an optional strain-rate factor | Engine material card; product code (calculator) at Sketch | A, D | Docs |
| Flow stress dependent on strain rate and temperature | Johnson–Cook; Hensel–Spittel; Arrhenius (Zener–Hollomon) | Johnson–Cook: CalculiX (implicit), OpenCourant (LAW2); Hensel–Spittel: OpenCourant (LAW103) | C, D | Ran: Johnson–Cook copper rod, no published value for that geometry (OpenCourant). A calculator check reproduced a CC BY paper's printed values (`spec-7-open-material-data.md`) |
| Slow deformation under load | Creep laws such as Norton | code\_aster, CalculiX (`*CREEP`) | A | Docs |
| Rubber-like behaviour | Hyperelastic models | CalculiX | A | Docs |
| Time-dependent stiffness | Viscoelastic models | code\_aster; CalculiX has none outside a user material | A | Docs |
| Damage and fracture | Failure criteria with element removal | OpenCourant | C | Docs |
| Fatigue life | Stress-life and strain-life curves | Product code (calculator) on solver output | A | — |
| Grain-scale deformation and texture | Crystal plasticity | DAMASK 3.1 (AGPL-3.0-or-later), separate process | E | Docs |
| Layered and directional materials | Orthotropic elasticity; layered shells | CalculiX, code\_aster | A | Docs |

## Heat

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Conduction | Fourier's law | CalculiX | A | Test: cooling fin, +0.025 % |
| Surface convection, radiation, applied heat flux | Boundary conditions on named regions | CalculiX (`*FILM`, `*RADIATE`, `*DFLUX`) | A | Test: fin with convection |
| Radiation between surfaces | View-factor (cavity) radiation | CalculiX | A | Docs (manual) |
| Heat exchange between fluid and solid | Multi-region conjugate heat transfer in one solver; two solvers coupled when the solid also needs stress | OpenFOAM 14 `foamMultiRun`; two solvers through preCICE (Open, Q1) | B | Ran: OpenFOAM's multi-region tutorial, no known answer |
| Melting and solidification | Enthalpy method with latent heat | OpenFOAM 14 `solidificationMelting`; AdditiveFOAM 2.0 | I | Docs |
| Heat from plastic work | Fraction of plastic work added as heat (Taylor–Quinney) | OpenCourant (LAW2 all work, LAW103 a fraction); not found in CalculiX | C, D | Docs |
| Induction and resistance heating | Eddy currents coupled to heat | Elmer | G | Test: Elmer's own regression tests `InductionHeating2`, `InductionHeating4` |

## Fluids

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Laminar and turbulent flow | Navier–Stokes with turbulence models | OpenFOAM 14 | B | Test: laminar Poiseuille, cavity and duct (`spec-6-annex-b-openfoam.md`); turbulence Docs |
| High-speed compressible flow, shape optimisation | Compressible solvers with adjoint method | SU2 8.5, serial build | B | Test: laminar Poiseuille only; compressible and adjoint Docs |
| Two fluids with an interface | Volume-of-fluid method | OpenFOAM 14 | B | Docs |
| Non-Newtonian fluids, porous media, rotating machinery | Solver options | OpenFOAM 14 | B | Docs |
| Fluid-structure interaction | Coupled solvers | preCICE 3.5 (Open, Q1) | B | Test of preCICE alone: data exchange between two processes |
| Particles carried by a fluid | Coupled particle and flow solvers | None adopted: MFiX dropped (licence, distribution); OpenFOAM's Lagrangian solvers and Yade's OpenFOAM coupling to try | F | None |

## Materials and metallurgy

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Phase diagrams and phase fractions at equilibrium | CALPHAD method | pycalphad 0.12 (MIT) | E | Test: Fe–C eutectoid and eutectic within 0.01 K of the assessment (`spec-6-annex-e-materials.md`) |
| Phase change during cooling and heating | Transformation kinetics: Johnson–Mehl–Avrami–Kolmogorov, Koistinen–Marburger | code\_aster (`CALC_META`, Waeckel model with a `DEFI_TRC` diagram); product code (calculator) for quick estimates | E | Docs |
| Hardness after heat treatment | Mixture rule over phase fractions | code\_aster (`DURT_META`); product code (calculator) | E | Docs |
| Residual stress and distortion from quenching | Coupled thermal, metallurgical and mechanical analysis | code\_aster | E | Docs |
| Carbon diffusion in case hardening | Fick's laws | To confirm: a diffusion solver (CalculiX's heat analogy, Elmer) | E | None |
| Recrystallization and grain growth in hot forming | Semi-empirical kinetics (Sellars; Beynon–Sellars; Hodgson–Gibbs), pass by pass | Product code (calculator) on solver output; DAMASK for research | D, E | — (`spec-7-microstructure.md`) |
| Grain structure from solidification | Cellular automata on thermal history | AdditiveFOAM with ExaCA 2.0 (MIT) | I | Docs |
| Precipitation and ageing | Kampmann–Wagner numerical (KWN) nucleation and growth | kawin 0.5 (MIT), an engine: it integrates a size distribution. After the annex E benchmarks (Q10) | E | Test: Al–Zr precipitate fraction 0.01550 at 500 h against 0.01560 at equilibrium (`spec-7-microstructure.md`) |

## Electromagnetics and particles

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Static electric and magnetic fields | Low-frequency Maxwell | Elmer (2D and 3D); GetDP for 2D | G | Test: coaxial line, C′ and L′, Elmer equal to GetDP |
| Eddy currents | Low-frequency Maxwell, harmonic | Elmer | G | Test: Elmer's own regression tests (`mgdyn2D_em_harmonic`) |
| Radio-frequency waves and antennas | Time-domain Maxwell; vector Helmholtz | openEMS (not built); Elmer VectorHelmholtz | G | Docs (openEMS); Test: Elmer's regression test `VectorHelmholtzWaveguide` |
| Contact between grains | Hertz normal contact; Mindlin tangential | LAMMPS GRANULAR (Q6), Yade; LIGGGHTS-PUBLIC not adopted | F | Test: Hertz contact time (normal only; tangential not tested) |

## Acoustics (proposed annex J, Q10)

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Reverberation time of a room | Sabine and Eyring, with a stated diffuse-field limit | Product code (calculator) | J | — |
| Sound in rooms | Image-source method | pyroomacoustics 0.10 (MIT) | J | Ran: not comparable with Sabine, since its rectangular room is not a diffuse field (`spec-7-unresearched-domains.md`) |
| Acoustic modes and harmonic sound fields | Helmholtz equation | Elmer HelmholtzSolve (LGPL-2.1-or-later module) | J | Test: Elmer's regression test `HelmholtzPlaneWaves`; FreeFEM reproduced eight cavity modes within 6.4e-7 as a research reference |

## Rolling

From the rolling-mill reference case (spec 6). Each calculator needs a published worked example before it is offered (rule 2).

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Roll force and torque, one flat pass | Sims; Bland–Ford–Hill; Lippmann–Mahrenholz | PyRolL 3.1 (BSD-3-Clause), as a separate process; product code (calculator) | D | Test: hot flat C45 pass, PyRolL 845.02 kN against a slab-method estimate of 886.47 kN (`spec-7-machine-elements.md`) |
| Elastic roll flattening | Hitchcock deformed radius | Product code (calculator); PyRolL plugin | D | — |
| Forward slip and neutral point | Neutral-angle formula of the Sims or Bland–Ford solution | Product code (calculator) | D | — |
| Strip tension, mass flow, mill stretch | `T = σ·b·h`; `b·h·v` constant; gaugemeter `h = S + F/M` | Product code (calculator) | D | — |
| Roll stack deflection and crown | Beams on elastic contact, or 3D | CalculiX | A | — |
| Thermal crown | Thermal expansion of the roll temperature field | CalculiX (axisymmetric heat), product code (calculator) on its output | A | — |
| Strip flatness and buckling | Pre-stressed shell buckling | CalculiX (`*BUCKLE`) | A | — |
| Chatter stability | Linear stability of the stand with tension feedback; single-degree critical speed | Spec 5 physical system (OpenModelica, FMPy); product code (calculator) for the closed form | Phase 2, D | — |
| Band pitch and order frequencies | Pitch from roll diameter and forward slip; roll, gear and bearing orders; spectrum of a signal | Product code (calculator); spec 6 "Signals and spectra" | D | — |
| Coil winding stresses | Radial accretion (Hakiel-type) model | None: no open engine found | — | None |

## Injection moulding

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Mould filling | Non-isothermal non-Newtonian flow with a free surface | None adopted: openInjMoldSim (GPL-3.0-or-later) needs OpenFOAM 7 and has had no commits since 2021-01-29 | I | Docs |
| Fill time, runner pressure drop | Power-law flow in a runner; volume over flow rate | Product code (calculator); a published worked example is still needed | I | — |

## Machine elements and standard calculations

Closed-form or code-based calculations, not field solvers: product code under the calculator rule, each tested against a published worked example. Calculators implement textbook forms and name the standard as the design basis. No table from a paid standard is typed into Ithax (Q7; `spec-7-machine-elements.md`).

| Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- |
| Gear tooth bending and contact stress | Lewis, then AGMA-style formulas (Shigley ch. 14) | Product code (calculator) | A or Phase 2 | Test: Shigley Example 14-1 |
| Rolling bearing life | L10 life (Lundberg–Palmgren) | Product code (calculator) | A or Phase 2 | Test: Shigley Example 11-1 |
| Shaft under combined load | Stress-life with stress concentration (Goodman family, Peterson factors) | Product code (calculator) | A or Phase 2 | — |
| Bolted joint | Preload, stiffness (frustum), separation, fatigue | Product code (calculator) | A or Phase 2 | Test: Shigley Examples 8-2 and 8-4 |
| Springs | Closed-form helical spring design | Product code (calculator) | A or Phase 2 | Test: Shigley Example 10-1 |
| Belt and chain drives | Euler–Eytelwein; closed-form drive design | Product code (calculator) | A or Phase 2 | — |

The Shigley examples came within 2.1e-3 of the printed answers; the numbers were taken from third-party copies and are re-read from a purchased copy before they become tests (proposed tolerance 0.5 %).

## Material data (Proposed, Q7)

- **One record per value:** `property`, `value`, `unit`, `temperature` range, `source` (DOI or URL), `licence`, `read` (date), `checked` (a value from the same source that the record reproduces) and an optional `note` for errata found. The loader rejects a library value without a source, with an issue code.
- **Licence classes:**
  - Accepted: CC0, CC BY 4.0, public-domain NIST data that is not SRD, and ODbL 1.0 with DbCL 1.0, with their notice.
  - Accepted in a separate file under the same licence: CC BY-SA.
  - Refused: "self-use only" sources such as MatNavi, sources whose terms could not be read, and coefficients copied from paywalled papers until a lawyer has read the EU database right (Q7).
- **A calculator check per coefficient set:** each set reproduces a value printed in its source before it enters the library. The trial (Dai et al. 2020, Al–4.8Mg, CC BY) shows why:
  - Tables 2 and 4 were reproduced 20 of 20.
  - Table 3 was reproduced 16 of 20: its 460 °C column is computed at 440 °C.
  - Equation 16 reproduced none of Table 5's 12 values.
  - Equation 24 and Table 6 disagree on one sign.
- **The Fe–C database** for annex E is the Fe–C subset of MatCalc's open steel database (ODbL 1.0, DbCL 1.0, stated in the file), converted for pycalphad by a filter that changes no number, with Naraghi et al. (2014, CC BY 4.0) as a cross-check. Not redistributable: Hallstedt's Fe–C collection, the NIMS files, and pycalphad's own `cfe_broshe.tdb`.
- **Gaps:** roll materials (no openly licensed source found); steel hot flow stress from a CC BY C–Mn source, still to choose; an end-quench curve that may be reproduced.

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
6. An entry whose engine is "Product code (calculator)" applies a closed-form or published empirical model to inputs or engine output and never integrates a field; the Build guide's rule 7 defines the boundary. Whether a calculator may call a wrapped scalar root finder for an implicit published formula (Hitchcock with Sims) is owner decision Q5.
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

- [ ] Each catalogue entry maps to a schema option, an engine adapter and a benchmark.
- [ ] Selecting an entry in the app prompts for its required material properties and nothing else.
- [ ] The app shows each entry's status, and its evidence, to the user.
- [ ] A starter material library covers the materials used in all templates, with the source, licence and check of every value recorded.
- [ ] A library value without a source is refused with an issue code.

## Changes in this version

2026-12-04, version 0.3, spec 6 and 7 research session and council (#121):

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
- New groups: lubrication, cold flow stress, eddy currents, acoustics (annex J proposed), rolling, injection moulding; machine-element models and worked examples named; a "Material data" section with the record format, licence classes and the Fe–C database.
