# Spec 7: Physics and Forces Catalogue

> Version 0.5 · engine assignments checked by the spec 6 and 7 research session and its council (#121) · working copy in the repository (source of truth) · changes are listed under "Changes in this version".

This is the master list of physical effects the product will offer, the standard model for each, and the engine that provides it.
Each entry becomes a selectable physics option in the model file (spec 6 "Model file for physics domains").

The annex column refers to spec 6.
The "Evidence" column says how the engine assignment was checked in this research:
- **Test:** the engine was installed and run on a case with a known answer, in the note named.
- **Ran:** the engine ran the feature, but with no known answer to compare.
- **Docs:** read in the engine's manual or source, not run.
- **None:** no open engine was found.

Every entry is still `planned` (rule 3): no adapter exists.
Evidence is research provenance for this spec, not something the app shows: once an annex is built, its benchmark replaces it.
The textbook or paper that defines each standard model, and its range of validity, is in `docs/research/spec-7-standard-models.md`, one line per row.

> **Warning: partly confirmed.** Rows marked "Docs" or "None" are not confirmed by test (rule 4).
> Confirm each when its annex is written, and update this catalogue.
> Rows whose engine waits on an owner decision name the decision (spec 6 "Owner decisions").
> See "Known gaps" in the Build guide.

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

The friction law for forming follows the process class (`spec-7-forming-friction.md`): Coulomb for cold forming with good lubrication, Coulomb with a shear cap or a shear factor for hot forming.
A template states its law and value.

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

Deferred: spec 6 "Deferred domains" names the candidates and the benchmark to use.
The rows stay so the research is not lost; none is planned.

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `reverberation` | Reverberation time of a room | Sabine and Eyring, with a stated diffuse-field limit | Product code (calculator) | Deferred | — |
| `room_acoustics` | Sound in rooms | Image-source method | pyroomacoustics 0.10 (MIT) | Deferred | Ran: not comparable with Sabine, since its rectangular room is not a diffuse field (`spec-7-unresearched-domains.md`) |
| `acoustic_modes` | Acoustic modes and harmonic sound fields | Helmholtz equation | Elmer HelmholtzSolve (LGPL-2.1-or-later module) | Deferred | Ran: Elmer's regression test `HelmholtzPlaneWaves`, against stored results; FreeFEM reproduced seven non-zero cavity modes and the zero mode within 6.4e-7 as a research reference |

## Rolling

From the rolling-mill reference case (spec 6); M37 (once the placeholder P3-1, #315) builds the calculators; the Sketch rolling template follows M26 (#993).
Each calculator needs a published worked example before it is offered (rule 2).
A calculator whose formula is implicit in one unknown names, in its row, the unknown, its bracket and the bracket's source (build guide rule 7, #310).
None of the rolling calculators of M37 does: the flattened radius is a closed form.
Quadrature and ODE integration (Orowan's equation, Tomé–Voce means) and dense linear algebra (the prototype's chatter matrix) are not calculators: they go to engines.

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `roll_force` | Roll force and torque, one cold flat pass | Mean pressure of a slab with friction (M37); Sims or Bland–Ford–Hill once an example is found | Product code (calculator). PyRolL 3.1 (BSD-3-Clause) targets hot groove rolling and is a planned annex D engine, not this template's (#311) | D | Worked example read (M37). Ran: hot flat C45 pass, PyRolL 845.02 kN against the trial's own slab-method estimate of 886.47 kN, a plausibility check only (`spec-7-machine-elements.md`) |
| `roll_flattening` | Elastic roll flattening | Hitchcock deformed radius; with the slab's force a quadratic in the length of contact, so a closed form | Product code (calculator) | D | Worked example read (M37) |
| `forward_slip` | Forward slip and neutral point | Neutral angle of Bland and Ford's solution | Product code (calculator) | D | Worked example read (M37) |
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

Closed-form or code-based calculations, not field solvers: product code under the calculator rule, each tested against a published worked example.
Calculators re-derive formulas, cited to the original paper or an open source, and name the standard as the design basis; none claims compliance with ISO, AGMA or DIN.
No table, chart or figure from a standard or a textbook is copied into Ithax: a tabulated factor from a standard is a user input with its clause named, or comes from an openly licensed closed form (#312; `spec-7-machine-elements.md`).

| Id | Effect | Standard model | Engine | Annex | Evidence |
| --- | --- | --- | --- | --- | --- |
| `gear_stress` | Gear tooth bending and contact stress | AGMA's form of bending and contact stress; Lundberg–Palmgren life against pitting (NASA RP-1152) | Product code (calculator) | A or Phase 2 | Worked examples read (M37, `m37-machine-parts.md`) |
| `bearing_life` | Rolling bearing life | L10 life (Lundberg–Palmgren) | Product code (calculator) | A or Phase 2 | Test: Shigley Example 11-1 |
| `shaft` | Shaft under combined load | Stress-life with Miner's rule (NASA RP-1123); the stress concentration is part of a factor the user gives | Product code (calculator) | A or Phase 2 | Worked example read (M37, `m37-machine-parts.md`) |
| `bolted_joint` | Bolted joint | Preload, stiffness (frustum), separation, fatigue | Product code (calculator) | A or Phase 2 | Worked examples read (M37, `m37-machine-parts.md`) |
| `spring_design` | Springs | Closed-form helical spring design | Product code (calculator) | A or Phase 2 | Test: Shigley Example 10-1 |
| `belt_drive` | Belt and chain drives | Euler–Eytelwein; closed-form drive design | Product code (calculator) | A or Phase 2 | — |

The Shigley examples came within 2.1e-3 of the printed answers, from third-party copies.
M37 uses sources that anyone may read in their place (`m37-machine-parts.md`); the rows it does not build keep Shigley's, re-read from a purchased copy before they become tests (proposed tolerance 0.5 %).
Each worked example is cited by reference, with its inputs and result restated and no text or figure copied (#312).

## Calculators of machine parts and rolling (M37)

From `m37-machine-parts.md`; M37 (#906; `docs/decisions/2026-12-25-m37-calculators.md`).
**Specified.**
Stateless calculators on spec 5's routes, under its rules for inputs, answers and `not_shown`.
Lengths are in mm, forces in N, moments in N·m, stresses in MPa, moduli in GPa, powers in kW and speeds in rpm.
The strengths and the factors that a standard tabulates are inputs, and no answer says that a standard is met.
The verdicts on a shaft, a joint and gear teeth are *yes* or *no* against the `safety` asked for; a cold pass is held against friction and the mill's force and power, where given; `gear_life` answers a life and gives no verdict.

- **Shaft** (`shaft_fatigue`): does a solid round shaft outlast its load?
  The inputs are the `diameter`, a steady `torque`, a `schedule` of bending moments that reverse, each with its `cycles`, the steel's `tensile`, `yield_strength`, `fatigue_limit` (of a polished specimen, at 10⁶ cycles; half the tensile strength when left out) and `fracture_strength` (the tensile strength and 345 MPa when left out), the product `factor` of what lowers the fatigue limit, and the `safety` asked for.
  The answer gives the factor of safety on the bending moments, how many times the schedule can be repeated, the factor against yielding under the largest moment and the torque, and the smallest diameter that has the `safety` in both.
  That diameter is the one implicit unknown: the factor of safety on the bending moments rises with the diameter, so SciPy's bracketing root finder looks for it from the diameter at which the torque leaves no fatigue limit, where the factor counts as 0, to the larger of (4/3)^(1/6) times that diameter, from where at least half of the limit is left, and the diameter that suffices with half of the limit.
  Without torque it is a closed form, equation 31, as is the diameter against yielding; the larger of the two is the answer.
- **Bolted joint** (`bolted_joint`): does the joint stay closed, and does the bolt hold?
  The inputs are the `bolt` (its `diameter`, `modulus`, the area of its thread under stress and its proof strength), the `head`, `nut` and `hole` diameters, the `parts` from the head to the nut, each with its `thickness` and `modulus`, the depths `load_from` and `load_to` at which the load enters, the `preload`, or the `torque` and `nut_factor` that give it, the outside `load` on one bolt and the `safety` asked for.
  The stiffness of the parts is that of two cones of 30° that meet; the bolt's is that of a plain rod as long as the parts, unless `stiffness` gives it.
  The answer gives both stiffnesses, the load introduction factor, the share of the load that the bolt feels, the force left in the joint, the load that opens it, and the bolt's stress.
  A joint that opens is never *yes*, and then the bolt carries the whole load.
- **Strength of spur gears** (`gear_strength`): do the teeth hold in bending and at their surface?
  The inputs are the `module`, the `width`, the pressure `angle`, the pinion's `speed`, the `power`, the factors `overload`, `mounting` and `dynamic` (that of hobbed gears, from the speed at the pitch line, when left out), the `elastic` coefficient, and for the pinion and the gear the `teeth`, the geometry factor `shape` (J), the `bending` and the `contact` strength.
  The answer gives each stress with its factor of safety, the greatest power with the `safety` asked for, and which of the four stresses limits it: the contact stress grows with the root of the load, so it can be the one with the larger factor.
- **Life of spur gears** (`gear_life`): how long until the teeth pit?
  The inputs are the `module`, the `width`, the pressure `angle`, the `teeth` of both gears, the pinion's `speed`, the `power`, the `material` factor against AISI 9310 steel, and a `reliability` in percent.
  The answer gives the life of a tooth, of each gear and of the pair, at 90% and at the `reliability`.
  Teeth of standard height, uncorrected, with one to two pairs in contact; others are E412, as are teeth that would interfere or come to a point.
  Above 1.9 pairs the answer says that the law's life runs off.
- **Cold rolling pass** (`cold_rolling`): what force, torque and power does a pass need, and can the mill give them?
  The inputs are the `entry` and `exit` thickness, the `width`, the rolls' `radius` and `speed`, the `friction`, the strip's `strength` K and `hardening` n with the `strain` it had before, the torque's lever `arm` as a share of the length of contact (0.5 when left out, as in the worked example; its course notes quote 0.4 for cold strip, which gives a fifth less torque and power), the rolls' `modulus` (stiff rolls when left out) and their `poisson` ratio (0.3 when left out), and the mill's greatest `force` and `power` a roll, if any.
  The answer gives the length of contact, the flattened radius, the mean flow stress, force, torque and power a roll, the greatest reduction that friction draws in, the neutral point, the forward slip and the strip's exit speed, both from the volume that passes the neutral point and the exit alike.
  The flattened radius is a closed form, the root of a quadratic; where there is none, or the contact is longer than half the roll's radius, the strip is too thin or the reduction too large for the rolls (E412), and past twice the roll's own radius the answer says that force and power are rough.
  The verdict is *no* when the pass needs more force or power than given, or when friction does not draw the strip in or leaves no neutral point; it is *yes* only against a force or a power that was given, and a limit left out is said to be unchecked.

| Case | Inputs | Known answer | Pass rule | Source | Milestone |
| --- | --- | --- | --- | --- | --- |
| Shaft of SAE 1045 | the schedule of NASA RP-1123, Table VII, 3,000 N·m, safety 2 | 0.056 m; 0.054 m with the largest moment alone | within 0.5 mm; 0.7 mm for the second, which the report finds from its first guess and rounds | NASA RP-1123, pages 18 and 19 | M37 |
| Stiffness of a joint | the 3/8 in bolt of Appendix C | 4,761,678 lb/in; factor 0.2958 | relative 1e-4 | NASA/TM-20250005284, Appendix C | M37 |
| Loads of the same joint | preload 3,000 lb, load 2,500 lb, bolt 1,557,000 lb/in | bolt 3,182.222 lb; joint 682.2219 lb | relative 1e-4 | the same, Table J.2 | M37 |
| Preload from torque | 400 ft-lb, nut factor 0.15, 7/8 in | 36,500 lb | relative 0.5%, since the source cuts 36,571 short | NASA 20080015659 | M37 |
| Gear teeth in bending | 18 and 36 teeth of 2.5 mm, 1,720 rpm | 947 N and 962 N; 3.84 kW | relative 0.5% | IIT Madras, Machine Design II, lecture 9, problem 1 | M37 |
| Gear teeth in contact | the same gears, contact strength 954 MPa, safety 1.2 | I 0.1071; 931 N | relative 0.5% | the same, problem 2, whose power is misprinted and whose strength is not its own formula's | M37 |
| Life of a gear tooth | two gears of 28 teeth, 149 kW, 10,000 rpm, `material` 1 | 627 million cycles, 1,045 h; 408 h at 99% | relative 2%, for the source's own rounding | NASA RP-1152, section 5.1 | M37 |
| Force of a cold pass | 75 to 60 mm, 250 mm wide, rolls of 750 mm, `arm` 0.5 | 18.74 MN; 7.36 MW a roll | relative 0.5% | IIT Bombay, ME 206, "Rolling" | M37 |
| Flattened roll | the two loads of Table 3 | 888.27 and 1,330.07 mm | relative 1e-4 | Nascimento and others (2016), Tables 1 to 3 | M37 |
| Neutral point | 4 to 3.3 mm, rolls of 500 mm, friction 0.06 | 0.014286 rad | relative 1e-4 | IIT Guwahati, Plastic Working, lecture 23 | M37 |

## Material data (Proposed, #312)

Decided by #312 (2026-12-04, option A narrowed).
Ithax's package distributes only data whose licence text was read and recorded as redistributable.

- **One record per value:** `property`, `value`, `unit`, `temperature` range, `source` with a locator (DOI, table or page), `licence` with its version, `read` (date), `checked` (a value from the same source that the record reproduces) and an optional `note`.
  A library record missing any of these is E458 (spec 6).
  A model temperature outside a record's range is W462.
- **Property names** are identifiers, defined once here and extended by each annex spec with its entries' required properties (rule 1): `density`, `youngs_modulus`, `poisson_ratio`, `thermal_expansion`, `conductivity`, `specific_heat`, `yield_stress`, `hardening` (a law and its coefficients), `flow_stress` (a law and its coefficients), `viscosity`, `electrical_conductivity`, `relative_permeability`.
- **A library** is a versioned file in the package, `materials/<library>.json`, with a semantic `version` recorded in each run's manifest.
  `packaging/linux/licences.json` and the licences page list each data file with its licence and attribution.
- **Licence classes:**
  - Accepted: CC0; CC BY 4.0 (earlier versions only after their text is read); ODbL 1.0 with DbCL 1.0; NIST data that is not SRD, whose terms give a worldwide right to copy, modify and distribute with an acknowledgement and a change notice.
  - Not admitted now: CC BY-SA, which needs its own decision when a named template needs it.
  - Refused: NIST SRD; "self-use only" sources such as MatNavi; sources whose terms could not be read; tables from paywalled papers.
- **CC BY:** the attribution names the author, title, DOI and licence, and says whether the value was changed.
  A printed value that does not reproduce is not admitted until its check passes.
  A correction is recorded as a change.
- **ODbL:**
  - each ODbL database or subset is a file of its own, under ODbL 1.0, with the licence text and the upstream notice kept (§4.2);
  - the subset is published openly in the repository as a derivative database (§4.4, §4.6);
  - it is never merged into a file of data under other licences, and no technical restriction is applied to it;
  - every result computed from it (result file, report, export) carries the §4.3 notice.
- **NIST non-SRD:** NIST is acknowledged, and a modified value is marked as modified.
- **A calculator check per coefficient set:** each set reproduces a value printed in its source before it enters the library.
  The trial (Dai et al. 2020, Al–4.8Mg, CC BY) shows why:
  - Tables 2 and 4 were reproduced 20 of 20.
  - Table 3 was reproduced 16 of 20: its 460 °C column is computed at 440 °C.
  - Equation 16 reproduced none of Table 5's 12 values.
  - Equation 24 and Table 6 disagree on one sign.
- **The Fe–C database** for annex E is the `mc_fe` subset of MatCalc's open steel database (ODbL 1.0, DbCL 1.0, stated in the file), under the ODbL rules above.
  For pycalphad it is converted by a filter that changes no number and keeps the file's ODbL notice and copyright line (the trial's converter dropped them; §4.2 forbids that).
  Naraghi et al. (2014) are used only after the owner confirms its CC BY statement in a browser (the publisher's page returned 403 here).
  The databases inside the pycalphad wheel are not a licence source.
  Not redistributable: Hallstedt's Fe–C collection, the NIMS files, and the databases pycalphad's wheel ships.
- **Not copied:** Johnson and Cook's 1983 constants.
  Roll-material data stays user-supplied until an accepted source is found.
- **Gaps:** roll materials; steel hot flow stress from a CC BY 4.0 C–Mn source, still to choose; an end-quench curve that may be reproduced.

## What the materials research found

- **Phase equilibria are well served.** pycalphad is MIT-licensed, reads the standard thermodynamic database format, and with an ODbL database reproduced the published Fe–C eutectoid and eutectic.
- **Heat treatment has a ready engine.** code\_aster includes a metallurgical transformation model (Waeckel, from a CCT diagram) and a hardness calculation (`CALC_META`, `DURT_META`); its sequential build is free of ParMETIS.
- **Grain-scale mechanics has a mature research code.** DAMASK 3.1 is AGPL-3.0-or-later (sdist `LICENSE`); its PyPI package is only the pre- and post-processing library, and the solvers need PETSc, MPI, HDF5 and FFTW.
- **Precipitation has an open engine.** kawin (MIT) implements KWN; PRISMS-PF (LGPL-2.1-or-later) is a phase-field research code.
- **Manufacturing processes build on OpenFOAM.** AdditiveFOAM 2.0 needs OpenFOAM 14 (Foundation).
  The open beam-welding, laser-welding and direct-chill casting solvers need OpenFOAM 6, 10 and 9, none packaged for Ubuntu 24.04, so they are references, not engines.
- **Data is the real gap.** Flow stress curves, transformation diagrams and alloy databases for commercial alloys are mostly proprietary; open-access papers carry coefficients with errors that a check against their own printed values catches.

## Rules for catalogue entries

1. Every entry names the material properties it needs.
   The app asks for exactly those.
2. Every entry has at least one benchmark before it is offered to users.
3. Every entry carries a status: planned, adapter built, or verified.
4. Every engine assignment is confirmed when its annex spec is written, by testing the engine, not by reading about it.
5. New entries are added here first, then implemented.
6. An entry whose engine is "Product code (calculator)" applies a closed-form or published empirical model to inputs or engine output and never integrates a field; the Build guide's rule 7 defines the boundary (#310): a formula implicit in one real unknown may be solved only by SciPy's bracketing root finder through the one shared helper, never by a hand-written loop; quadrature, ODE integration and dense linear algebra are not calculators.
7. Every entry names the reference that defines its model and states the range over which it holds (`spec-7-standard-models.md`).

## Research before building

Done in this research (notes `docs/research/spec-7-*.md`): standard models for every row, friction in forming, microstructure and precipitation, open material data, the unresearched domains (injection moulding, acoustics, lubrication), 2D electromagnetics (GetDP; xfemm excluded for its licence), and machine elements.
Still to do:

- **Every row marked "Docs" or "None":** test it when its annex is written.
- **Worked examples** for Koistinen–Marburger, JMAK, Wilson–Walowit, the runner pressure drop and the rolling rows that M37 does not build: a value printed in the source, read on the page.
- **Shigley's examples** for bearings, springs and belts, re-read from a purchased copy.
- **Tangential (Mindlin) grain contact** in LAMMPS and Yade.
- **Particles carried by a fluid:** an engine to replace MFiX.
- **Carbon diffusion:** an engine and a case.
- **Coil winding:** an engine, or leave it out.

## Acceptance tests

- [x] (M37) Each calculator of machine parts and rolling reproduces its published worked example ("Calculators of machine parts and rolling").
  Evidence, in `tests/calculators/`: `test_the_shaft_of_the_nasa_report` (`test_shafts.py`); `test_the_stiffness_of_the_nasa_joint`, `test_the_loads_of_the_nasa_joint` and `test_the_preload_of_a_torque` (`test_bolts.py`); `test_the_gears_of_the_lecture_in_bending`, `test_the_gears_of_the_lecture_in_contact` and `test_the_gear_tooth_of_the_nasa_report` (`test_gears.py`); `test_the_cold_pass_of_the_course`, `test_the_flattened_rolls_of_the_paper` and `test_the_neutral_point_of_the_lecture` (`test_rolling.py`).
- [x] (M37) The smallest diameter that `shaft_fatigue` gives has the safety asked for, and one a little smaller has not.
  Evidence: `test_the_smallest_diameter_has_the_safety_and_a_smaller_one_has_not` in `tests/calculators/test_shafts.py`.
- [x] (M37) Every answer of an M37 calculator says in plain words what it does not show, and none says that a standard is met.
  Evidence: `test_an_answer_says_what_it_does_not_show` in `tests/calculators/test_calculators.py`; `test_no_standard_is_claimed_and_a_long_life_is_qualified` in `test_shafts.py` for the shaft, and for the other four their words, read at the close (#992).
- [x] (M37) A user fills in, runs and reads each M37 calculator in the interface, and an assistant gets the same answer through MCP.
  Evidence: `every calculator answers its published worked example` in `ui/e2e/calculators.spec.ts`, and `test_each_calculator_answers_the_same_through_the_route_and_through_mcp` in `tests/mcp/test_mcp_write_tools.py`.
- [ ] Each entry whose status is `adapter built` or `verified` maps to its id as a schema option, the adapter or calculator that provides it, and at least one benchmark.
  A test checks this over the catalogue data file (`src/ithax/physics/catalogue.json`, checked against this spec's tables as `tests/test_phase_2_milestones.py` checks the milestone table).
- [ ] An entry id never changes once a model file can name it (`tests/compat/`).
- [ ] Selecting an entry in the app prompts for its required material properties and nothing else.
- [ ] The app shows each offered entry's status and its benchmark result against the known answer.
- [ ] A starter material library covers the materials used in all templates, with the source, licence and check of every value recorded.
- [ ] A library value without a source or licence is E458.

## Changes in this version

2026-12-27, version 0.5, M35 closed (#901):

- 2026-12-25 (`docs/decisions/2026-12-25-every-domain-planned.md`): the Rolling group is M37, and M38 builds the first calculators for alloys and gases.

2026-12-26, version 0.4, M37 closed (#992):

- 2026-12-26, M37 closed (#992): the acceptance rows of M37 name their tests.
- 2026-12-25, `shaft_fatigue` (#988) and `bolted_joint` (#989) built.
- 2026-12-26, `cold_rolling` (#991) built: its verdict names what is not enough, the mill's force or power where given, or friction; a contact longer than half the roll's radius is refused.
- 2026-12-26, `gear_strength` and `gear_life` (#990) built: what decides `gear_strength` is what limits the power, and `gear_life` refuses teeth that interfere or come to a point.
- 2026-12-25, M37's calculators named with their examples (#987; `docs/research/m37-machine-parts.md`, `docs/decisions/2026-12-25-m37-calculators.md`): "Calculators of machine parts and rolling" is added, with ten benchmarks and four acceptance rows; the rows of machine elements and rolling that it builds name their models.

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
- Acceptance rows apply to built entries and a catalogue data file; the app shows status and benchmark results, not evidence.
  Material data gains property names, a library file, E458 and W462, and the ODbL rules.
  The council's findings and their disposition: `docs/research/spec-6-7-council.md`.
- New groups: lubrication, cold flow stress, eddy currents, acoustics, rolling, injection moulding; machine-element models and worked examples named; a "Material data" section with the record format, licence classes and the Fe–C database.
