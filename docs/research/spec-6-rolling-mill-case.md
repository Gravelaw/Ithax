# Spec 6 research: the owner's rolling-mill prototype as a case for specs 6 and 7

## Question

The owner's PhysicRollModel prototype simulates and screens stress marks ("bands") on a cold rolling mill. What does it compute and how? What does it validate? Which spec 7 catalogue rows would it exercise, and which rows does spec 7 lack? Which engines and calculators would carry it in Ithax under rule 7? What do spec 6's shared services need for it? And how would a user build, run, vary and optimise a rolling case in Ithax end to end?

## Finding

Read on 2026-12-03.

- **What was read.** Repository `physicrollmodel`, branch `claude/rolling-mill-stress-simulation-5kydfq`, commit `b531427b6b5b88b731b411ed8b5626c4b03baba2` (2026-12-01 20:18:39 +0000), package `physicroll` version `0.3.0.dev1` (`pyproject.toml`).
- **Licence.** Apache-2.0: `LICENSE` is the Apache License 2.0 text, and `pyproject.toml` points `license` at it. Apache-2.0 is compatible with AGPL-3.0 for a combined work, but this note copies no code (see "Reference only").
- **Reference only.** The prototype is reference material for specs 6 and 7. Its code is not copied into Ithax. This note quotes short facts and cites file paths. Most of its numerical parts are solvers that Ithax may not write (rule 7); see "Numerical methods".
- **Its own status words.** The README says "a screening tool on synthetic, uncalibrated models ... Nothing in it has been compared with plant data". Every band-diagnosis result carries `status: SCREENING_RESULT_NOT_PLANT_VALIDATED` (`artifacts/band_diagnosis/thin-gauge-chatter-demo.result.json`). The AA5052 study's summary says `CONDITIONAL_MECHANICS_ONLY_NOT_ALUMINIUM_VALIDATION`.

### 1. What the prototype does

Two products share one package:

1. **The core rolling demonstrator** (`docs/core-demonstrator.md`, `docs/model.md`): one steady pass of a four-high aluminium cold mill, checked workflows, reproducible run bundles, a guided editor, bounded transient strip and reel transport, and a Blender scene with USD export.
2. **The band screening tool** (`docs/band-diagnosis.md`, 7,877 lines; `docs/band-app.md`): the user describes bands, product and mill; it returns a ranked shortlist of 20 candidate causes, and the measurements that would separate them. A second path, the set-up check, checks a pass route against published product limits and the mill's data sheet, and can follow one coil "Along the coil".

#### Physics

| Topic | What it computes | Module | Basis (as the module states) |
| --- | --- | --- | --- |
| Roll bite, legacy | Rigid circular rolls, contact length `L = sqrt(R d − d²/4)`, plane-strain `K = 2σ/√3`, mean pressure by an "author-defined heuristic pressure closure" `K(1+φ) − (t0+t1)/2`, force `F = b L p̄`, power and torque by energy balance | `model.py` | Self-declared demonstration closures, "not equations attributed to any cited paper" (`docs/model.md`) |
| Roll bite, slab | Projected von Kármán slab: the friction-hill pressure integrated from entry and from exit, neutral point, signed traction torque, forward slip; optional hardening along the bite | `slab.py` | Erfanian et al. 2024 (arXiv 2408.01347) "motivate this approximation, not its validation" |
| Elastic roll flattening | Hitchcock circular deformed radius `R' = R[1 + C F(R')/(b Δh)]`, coupled to the slab by a damped fixed point | `contact.py` | Li, Matsumoto and Utsunomiya 2018, doi:10.2355/isijinternational.ISIJINT-2017-623 |
| Thin-gauge (foil) bite | Experimental Winkler "mattress" roll; a reduced Fleck, Johnson, Mear and Zhang (1992) elastic half-space bite with a rigid-plastic strip | `foil_bite.py`, `halfspace_bite.py` | Both `UNVALIDATED`; the mattress form is noted as under-predicting load by up to 2 and torque by up to 10 in the source it cites |
| Flow stress | Hollomon / power law `σ = σy + K εⁿ`, Ludwik, generalised Voce with a stage-IV slope, Tomé–Voce mean by composite Simpson; optional multiplicative factor `(ε̇/ε̇ref)^m(T) · (1 − cT (T − Tref))`; equivalent strain `(2/√3) ln(h_ref/h)` | `materials.py`, `bite_tribology.py` | Synthetic or "conditional" coefficients; strain-rate sensitivity taken as zero by default. Not Johnson–Cook or Hensel–Spittel |
| Friction | Coulomb coefficient μ everywhere; a mixed-lubrication closure (inlet film, Barus/Roelands viscosity, Λ ratio, valley shear, optional shear cap) giving friction against speed; friction identified from a logged roll force by secant and Newton steps | `bite_tribology.py`, `band_process.py`, `lubrication.py` | The closure is a "placeholder ... slope only usable" (`docs/capabilities.md`); no Tresca shear-factor law in the sheet bite |
| Heat | Pass heating `T_exit = T_entry + f_s Q/(ρ c h u)`; a flowing-strip enthalpy ledger and roll heat store with supplied partitions; a width-resolved transient work-roll temperature field and thermal radius under a spray header | `bite_tribology.py`, `energy_handoff.py`, `roll_thermal.py` | Heat partition, spray heat transfer coefficients and contact conductance are supplied, not predicted |
| Roll stack | Four-high half model: Timoshenko-type beam influence functions of work and backup rolls, half-space indentation kernels for strip and kiss contact, work–backup flattening, linearised strip law, roll kiss outside the strip | `roll_stack.py` | `UNVALIDATED_ROLL_STACK_SCREENING`; sources P3-JIA11, P3-OGA91, P3-IHI09 in `docs/research/band-screening-2026-11/phase3-roll-stack-and-closed-gap.md` |
| Strip shape | Crown heredity, flatness from residual stress, in-mill and after-release buckling with a wavelength search, coil ridges, tension troughs | `strip_shape.py`, `strip_buckling.py`, `band_width.py` | Linear buckling of a long strip with a stress profile across the width; "one assumed buckle mode" |
| Vibration and chatter | Linear third-octave gauge-chatter screen: a six-state model (work and backup roll displacement and velocity, entry and exit tension) with linearised bite sensitivities, eigenvalues, critical speed with and without a bite-damping closure, forced response; fifth-octave stack resonance candidate | `chatter.py` | Tlusty et al. 1982; Yun, Wilson and Ehmann 1998; Hu, Zhao and Ehmann 2006; status `UNVALIDATED_LINEAR_CHATTER_SCREEN` |
| Mill dynamics | Gaugemeter AGC with a hydraulic cylinder (one extra state), drive torsional modes, run-out, incoming hardness and speed-change gauge shifts; foil gauge control by speed and tension | `mill_dynamics.py`, `foil_gauge.py` | `UNVALIDATED_LINEAR_MILL_DYNAMICS_SCREEN` |
| Coil winding | Radial accretion model of a wound roll per lane, with an entrained air film | `wound_roll.py` | `UNVALIDATED`; equation "re-derived" by the project |
| Band signatures | Pitch laws (mark pitch from roll diameter and forward slip), roll, gear, bearing and coil catalogue, order-locked excitation, herringbone, slip, film and spray screens | `band_signatures.py` | Kinematic and rule-based consistency, "not probabilities" |
| Transients | Prescribed strip and reel transport (T1); torque-driven elastic span and reel transfer (T2) | `transient_t1.py`, `transient_t2*.py` | Bounded prototypes |

#### Inputs

- **Scenario** (`schema/scenario.schema.json`): 13 required keys, all SI — entry and exit thickness, width, entry speed, work-roll radius, density, mean flow stress, friction coefficient, entry and exit tension (as stresses), drive efficiency, plus `name` and `synthetic`.
- **Band case** (`scenarios/band_diagnosis_template.json`, `case_schema: physicroll.band_case.v2`): groups `pass`, `material`, `stand` (roll masses, contact and housing stiffness, damping, roll modulus), `spans`, `kinematics` (backup diameter, gear meshes, bearings, coil diameters), `lubrication`, `coolant` (nozzle pitch, blocked nozzles), `model_options`, `observation` (orientation, pitch, onset speed, band positions; `null` means not observed), `width_model`, `tribology`, `gauge_control`, `drive`, `mill_limits`, `setup_check` and others.
- **Run spec** (`schema/run-spec-v1.schema.json`): `workflow_kind` is one of `legacy_pass`, `checked_pass`, `checked_schedule`, `schedule_search`, `benchmark`, `sensitivity`, `operating_replay`, `prescribed_transport_t1`, `torque_driven_span_reel_t2`, `two_reel_span_t2`; `model_choices` `{solver, material, bite, thermal}`; `unit_conventions` (SI, sign conventions for force, torque, power); `identities` (code, model, material, state, recipe ids); `source_hashes` and `card_hashes` (SHA-256 of every input file); `numerical_settings` (for example `cells` 256, `comparison_cells` 512, `verify_refinement`); `requested_inputs`, `resolved_inputs`, `recipe_targets`, `observations`.

#### Outputs

- **Result bundle** (`schema/result-bundle-v1.schema.json`): `run_spec_sha256`, `effective_inputs`, `outputs`, `checks.declared_bounds`, `runtime_metadata` (excluded from the scientific digest) and `assessments` with eight separate axes: `execution`, `input_validity`, `model_applicability`, `numerical_verification`, `declared_bounds_status`, `declared_bounds_coverage`, `scientific_qualification`, `operating_readiness`, plus `predictions_computed` and `qualification_evidence_refs`.
- **Run directory** (`docs/v1-run-bundle.md`): `input.json`, `result.json`, `checks.json`, `candidates.jsonl`, `summary.csv`, a self-contained `report.html` and `manifest.json` (SHA-256 per file, digests, workflow kind, hashes of every installed module, Python implementation and version). `verify` and `replay` commands recompute and require the same scientific digest.
- **Band diagnosis result** (`*.result.json`): `hypotheses` (20, each with an ordinal score and computed lever directions), `leading_hypotheses`, `recommended_next_measurements`, `chatter`, `signatures`, `stand_modes`, `width`, `process`, `bite`, `setup_check`, `mill_limits`, `schedule_sweep`, `flags`, `limitations`, `sources`, `source_disagreements`, and an HTML report.

#### Workflows

| Workflow | What the user does | Where |
| --- | --- | --- |
| Band diagnosis ("find causes") | Enters observations, product and mill; gets 20 hypotheses (10 transverse, 10 lengthwise) tallied as an ordinal evidence score, the levers and the next checks | `band_diagnosis.py`, `band_cli.py`, `band_app.py` (local web app on the standard library) |
| Set-up check | Enters a pass route; gets per pass the margin to each product reject class and each mill data-sheet limit (force, power, speed, reel tension, screw load) | `setup_check.py`, `mill_limits.py` |
| Along the coil | Follows one coil from threading to tail: speed ramps, reels, crown and bending, roll-gap state at lower speed | `coil_course.py`, `coil_states.py`, `coil_crown.py`, `coil_tail.py` |
| Sweeps | Pass-schedule sweep inside a diagnosis; lever directions by perturbing one input (for example friction ×0.7, tension ×0.5 and ×1.5); `scenarios/run_sweep.py` | `band_diagnosis.py`, `setup_sensitivity.py` |
| Schedule search | Finite, deterministic search over supplied routes; "Search never infers material properties, interpass conditions, mill limits, or feasibility" | `schedule_search.py`, `studies.py` |
| Literature study | Shao et al. 2015, AA5052, three passes 4.10 → 1.72 mm, 1360 mm wide; measured against predicted force and forward slip; a constrained search of two intermediate gauges minimising the peak force | `conditional_shao.py`, `literature.py`, `scripts/run_literature_study.py`, `docs/aa5052-study.md` |
| Product survey | One synthetic final pass per product of a 27-product thin-gauge catalogue | `band_survey.py`, `band_products.py` |

#### Numerical methods

Rule 7 forbids Ithax code that integrates differential equations, solves linear systems or iterates to convergence over a field. The prototype wrote such code itself, in the standard library only. Each row says what Ithax would need instead.

| Piece | Prototype method | Kind | Ithax needs |
| --- | --- | --- | --- |
| Legacy bite (`model.py`) | Closed-form algebra | Calculator, but its closures are not published laws | Replace with a published closed form (see section 4) |
| Slab bite (`slab.py`) | Fourth-order Runge–Kutta march of the slab ODE from entry and exit, 256 cells, refinement check at 512 | ODE integration: a solver | Closed-form Bland–Ford–Hill or Sims calculator at Sketch; a forming engine at Standard |
| Hitchcock coupling (`contact.py`) | Damped scalar fixed point, relaxation 0.5, up to 80 iterations, tolerance 1e-8 | Scalar iteration, not over a field | Closed form when the force formula allows it, or a wrapped root finder (open question) |
| Foil bites (`foil_bite.py`, `halfspace_bite.py`) | Grid solve; own LU factorisation (`_lu_factor`, `_lu_solve`) | Linear system and field iteration: a solver | A forming engine with elastic rolls (annex C or D) |
| Roll thermal (`roll_thermal.py`) | Finite volumes, Peaceman–Rachford ADI with Thomas solves, backward-Euler start-up | PDE integration: a solver | CalculiX axisymmetric heat transfer |
| Roll stack (`roll_stack.py`) | Influence matrices and a dense linear solve (`_solve_dense`), Newton linearisation of the flattening | Linear system: a solver | CalculiX (beams with contact, or 3D) |
| Strip buckling (`strip_buckling.py`) | Energy functional, wavelength search, eigenvalue | Eigenproblem: a solver | CalculiX `*BUCKLE` on a pre-stressed shell |
| Chatter (`chatter.py`) | Own Hessenberg balancing and QR eigenvalues (`_balance`, `_hqr`, `eigenvalues`) of a 6 × 6 state matrix; time traces | Eigensolver and ODE integration: solvers | Spec 5 physical model (OpenModelica, linearised or simulated), or CalculiX modal for the stack modes |
| Mill dynamics (`mill_dynamics.py`) | Extends the 6 × 6 matrix to 7 states; same eigensolver | Solver | Spec 5 physical model |
| Coil winding (`wound_roll.py`) | Radial ODE per lap, integrated outwards over 150 layers | ODE integration: a solver | No engine identified (see open questions) |
| Transients T1, T2 | Analytic (T1); explicit time stepping (T2) | Calculator (T1); solver (T2) | Spec 5 physical model or MuJoCo for T2 |
| Friction from force (`band_process.py`) | Secant on ln μ (up to 12 solves), Newton in (ln μ, ln s) (8 iterations), bracketed fallback | Scalar root finding wrapped around a solver | A design study (calibration) over the bite run |
| Schedule search (`schedule_search.py`, AA5052 study) | Grids 21 × 21 and 41 × 41 plus a local 21 × 21 refinement | Enumeration | Spec 5 design studies; spec 2 exhaustive search |
| Band scoring (`band_diagnosis.py`) | Rule-based ordinal tally | Rules, no numerics | A findings rule set (spec 4 findings), not physics |
| Signatures (`band_signatures.py`) | Closed-form pitch laws and catalogue matching | Calculator | Calculators, with numpy FFT for measured signals |

#### Python dependencies

`pyproject.toml` declares `dependencies = []`: the package uses the standard library only (`requires-python = ">=3.10"`). Two optional requirement files are not solver dependencies; licences read from PyPI JSON on 2026-12-03:

| File | Package | Licence (PyPI metadata) |
| --- | --- | --- |
| `requirements-preview.txt` | numpy 2.3.5 | BSD (classifier "BSD License") |
| `requirements-preview.txt` | matplotlib 3.10.8 | Matplotlib licence (classifier "Python Software Foundation License") |
| `requirements-preview.txt` | Pillow 12.3.0 | `MIT-CMU` (`license_expression`) |
| `requirements-verify-usd.txt` | usd-core 25.5.1 | Classifier "Other/Proprietary License"; licence text not read |

Blender (scene generation) is an outside program and is not a Python dependency.

### 2. What it validates and what it does not

**Literature comparison, Shao et al. 2015, AA5052** (doi:10.18280/ijht.330113). Three passes on one stand. Our rerun of `scripts/run_literature_study.py` in a scratch copy produced a `summary.json` byte-identical to the committed `artifacts/aa5052/summary.json` (`spec-6-trials/rolling-mill/output.txt`):

| Pass | Predicted force (N) | Measured force (N) | Force residual | Predicted slip | Measured slip | Slip residual |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 4690313 | 5143900 | −8.82 % | 2.3074 % | 1.5 % | +53.83 % |
| 2 | 4772709 | 5017400 | −4.88 % | 2.6263 % | 1.82 % | +44.3 % |
| 3 | 4582181 | 4301800 | +6.52 % | 2.8999 % | 2.27 % | +27.75 % |

- Mean absolute relative residual: 0.0674 for force and 0.4196 for forward slip. No measurement uncertainty was reported, so these are residuals, not acceptance tests.
- The comparison rests on stated interpretations (speed as roll surface speed, log-thickness strain, uniaxial stress, prior log strain 0.05). The study's own sensitivity shows prior strain 0.01 or 0.20 moves pass 1's force from about 4.361 to 5.491 MN (`docs/aa5052-study.md`), a spread larger than the residuals.
- Nothing was fitted; `independent_measurements_used_for_fit` is `false`. `thermal_validation` is `false`. The authors' own model outputs are kept separate (`source_model_reproduced: false`).
- The constrained search (2564 candidates, 1682 accepted) lowered the predicted peak force by 1.85 %, smaller than the force residuals; the study says so itself.

**Benchmark harness against published values.** Regenerating the generated block of `docs/limitations.md` (`python -m physicroll.limitations --check`) reported "up to date"; that block says: "The benchmark harness records 211 project values in 34 cases. 11 carry the verdict "within the agreement band" (project / reference 0.9 to 1.1); 72 record a project value for which no published value exists. The other 128 are listed here". Examples from that table:

| Case | Quantity | Project | Reference | Ratio | Verdict |
| --- | --- | --- | --- | --- | --- |
| BT-V1 | foil force per width (N/m) | 1.019e+06 | 2.42e+06 | 0.421 | Recorded discrepancy |
| BT-G3-FILM-E6-T42 | film thickness at 30 m/s (m) | 3.242e-07 | 3.23e-07 | 1.004 | Indicative, inputs assumed |
| TM-LC7 | critical chatter exit speed (m/s) | 8.101 | 8.715 | 0.9296 | Indicative, inputs assumed |
| SS-V2-LOCAL-PLATE | critical buckling, clamped (I-units) | 8.649 | 8.92 | 0.9696 | Indicative, inputs assumed |
| A9-PRESSURE-LAWS-KEROSINE | Roelands viscosity at 1510 MPa (Pa s) | 24.36 | 740 | 0.03292 | Recorded discrepancy |
| A6-ZONE-TIME-CONSTANT | thermal stripe time constant (s) | 43.43 | 20 | 2.171 | Indicative, inputs assumed |

**Software verification.** `scripts/smoke.py` passed (baseline mass flow 10.8 kg/s, separating force 2200485.44 N, roll power 220924.10 W). The full unit-test suite did not finish within a 60-minute limit in the research container, so no pass count is claimed for it; a subset of core physics test modules is recorded in `spec-6-trials/rolling-mill/output.txt`. The tests check that code implements its equations and conserves mass and energy; the guide says they "say nothing about whether the models describe a real mill" (`docs/band-diagnosis.md`, section 13).

**Limitations register** (`docs/limitations.md`, 1,124 lines): sections on roll bite, friction and oil, flow stress, roll cooling, strip shape, measurement, flatness control, coil and winding, mill dynamics and chatter, roll grinding, products, the app, mill limits and set-up check; analyst choices (numbers chosen where the literature gives none); recorded discrepancies; and gaps not built at all, among them B6 elastic strip zones, C3 nonlinear chatter (limit cycles, dynamic bite damping, film dynamics), C5 torsional self-excitation, C6 eccentricity compensation, BT-G9 roughness transfer, BT-G14 doubled (pack) rolling, BT-G16 hardening, rate and temperature inside the foil bite.

**Not validated at all.** No plant data anywhere. The band-diagnosis demos generate their observations from the model itself, so they test the screening logic, not the physics (README). Heat partition, spray coefficients and contact conductance are supplied. The friction-speed closure is a placeholder. The foil bites are order-of-magnitude. The tool covers one stand of a four-high mill; tandem coupling and six-high mills are not modelled. Steel is not covered: every material entry is an aluminium alloy.

### 3. Mapping to spec 7

**Rows it exercises:**

| Spec 7 row | Prototype use | Comment |
| --- | --- | --- |
| Contact between bodies | Roll–strip bite; work–backup contact; work-roll kiss | Rolling contact needs steady or transient forming, not small-sliding contact |
| Sliding friction, Coulomb | μ throughout | Cold rolling's standard law |
| Friction in forming at high pressure, Tresca | Shear cap only in the foil bites | Spec 7 should allow Coulomb with a shear cap (`min(μp, m k)`), as forming codes do |
| Lubricated contact, Reynolds | Inlet film thickness and mixed lubrication | Spec 7 marks this "Not yet researched"; the prototype shows the need |
| Heat from friction; heat from plastic work | Pass heating and the energy ledger | Both rows are "to confirm" in spec 7 |
| Flow stress dependent on strain rate and temperature | Power-law rate factor times linear softening | Spec 7 names Johnson–Cook and Hensel–Spittel; cold rolling of aluminium uses Hollomon, Ludwik, Voce with a weak rate term. The row should list those hardening laws |
| Permanent deformation, von Mises with hardening | Plane-strain `K = 2σ/√3`; equivalent strain from thickness | Annex A |
| Elastic deformation | Roll bending, flattening, stack | Annex A |
| Natural frequencies and mode shapes | Stack modes, third- and fifth-octave candidates, torsional modes | Annex A or spec 5 |
| Response at a set frequency | Forced response of the stack | Annex A or spec 5 |
| Buckling load | Strip buckling under a width-varying stress | Annex A, pre-stressed shell |
| Conduction; surface convection | Roll thermal field under sprays | Annex A |
| Thermal expansion | Thermal crown of the work roll | Annex A |
| Wear of tools and surfaces | Listed as not modelled (gap G13 "wear growth") | Archard calculator applies |
| Springs and dampers | Lumped stack, spans, housing | Spec 5 physical systems |
| Recrystallization | Not modelled (cold rolling) | — |

**Rows spec 7 lacks:**

| Missing row | Standard model | Kind |
| --- | --- | --- |
| Rolling force and torque, one pass | Bland–Ford–Hill, Sims, Ford–Alexander, Orowan (Orowan needs integration) | Calculator for closed forms |
| Elastic roll flattening | Hitchcock deformed radius | Calculator |
| Forward slip and neutral point | Neutral-angle formula from the Sims or Bland–Ford solution | Calculator |
| Strip tension and mass flow | `T = σ b h`; `b h v` constant | Calculator |
| Mill stretch and gaugemeter | `h = S + F/M` | Calculator |
| Roll stack deflection and crown | Beam on elastic contact (Shohet–Townsend type) or FE | Engine (annex A) |
| Thermal crown | Thermal expansion from the roll temperature field | Calculator on engine output |
| Chatter stability | Linear stability of the stack with tension feedback (third octave); Routh–Hurwitz single-degree critical speed | Calculator for the closed form; spec 5 engine for the full model |
| Band signatures and order analysis | Pitch laws, roll, gear and bearing order frequencies; spectra of measured signals | Calculator plus signal processing |
| Strip flatness and buckling from residual stress | Pre-stressed shell buckling | Engine (annex A) |
| Coil winding stresses | Radial accretion (Hakiel-type) model | No engine identified |
| Mixed lubrication in the bite | Inlet film formula, Λ ratio | Calculator; Reynolds solver to research |

A "Signals and spectra" section is also missing: neither spec 6 nor spec 7 says how a measured or simulated time signal becomes a spectrum or an order plot.

### 4. Engines and calculators in Ithax

| Piece | Sketch | Standard | Detailed |
| --- | --- | --- | --- |
| Roll force, torque, slip | Calculator: Bland–Ford–Hill with Hitchcock. With Hill's approximation linear in √R′ and R′, the Hitchcock coupling reduces to a quadratic in √R′, so no iteration is needed (derivation to be checked against a published worked example) | 2D plane-strain forming: CalculiX static with contact and plasticity on a strip moving through the gap, or the annex C explicit engine | 3D explicit forming with width spread |
| Flow stress | Calculator: Hollomon, Ludwik, Voce means over the pass | Material card in the engine | Same |
| Roll flattening | Calculator: Hitchcock | Elastic rolls in the 2D model | 3D |
| Roll stack deflection, kiss | Calculator: simple beam formulas for a two-roll stack (to research) | CalculiX beams with gap or contact elements | CalculiX 3D rolls with contact |
| Roll temperature, thermal crown | Calculator: lumped roll heat balance | CalculiX axisymmetric heat transfer with spray convection and bite flux on named regions; crown from thermal expansion | CalculiX 3D |
| Strip buckling and flatness | Calculator: plate buckling formulas | CalculiX `*BUCKLE` on a shell pre-stressed by the width profile | — |
| Chatter | Calculator: Routh–Hurwitz critical speed of the single-degree model | Spec 5 physical system (Modelica translational masses, springs and dampers, with the bite as a linearised spring and tension spans) through OpenModelica and FMPy; stability from the time response or OpenModelica's linearisation | CalculiX modal of the stand coupled to the bite (needs co-simulation, Phase 3) |
| Stand modes | Calculator: two-mass formulas | CalculiX frequency step | Same |
| Drive torsion | — | Spec 5 physical system (Modelica rotational) or multibody (MuJoCo hinge joints with stiffness and damping) | — |
| AGC loop | — | Spec 5 physical system (blocks) | — |
| Coil winding | — | No engine; leave out until one is found | — |
| Band signatures | Calculators: pitch and order frequencies; FFT through numpy | — | — |
| Band diagnosis scoring | Findings rules (spec 4), not physics | — | — |

The prototype's bite-to-stack coupling (friction ↔ bite ↔ R′ ↔ friction; stack ↔ bite) is a fixed-point loop. Ithax never iterates whole runs to a fixed point (spec 5 "Combining engines"); a coupled Standard model must sit inside one engine or wait for Phase 3 co-simulation.

### 5. What spec 6's shared services need

- **Geometry.** Parametric shapes: work roll and backup roll (cylinders with barrel length, neck and crown), strip (rectangle with entry and exit thickness), a 2D plane-strain sketch of the bite (two circular arcs and a strip), and an axisymmetric sketch of the roll for heat. No STEP import is needed for this case.
- **Named regions.** `work_roll_surface`, `bite_arc`, `strip_entry`, `strip_exit`, `strip_top`, `strip_bottom`, `backup_contact`, `roll_neck`, `spray_zone_<n>` (one per nozzle zone along the barrel), `barrel_end`.
- **Meshing.** 2D plane-strain quadrilaterals, refined at the bite arc (the contact length is millimetres against a roll radius of hundreds of millimetres) and through the strip thickness; graded radial mesh in the roll near the surface (the prototype's surface cell is 0.08 R per radial cell count); a structured mesh is natural, so Gmsh's transfinite meshing should be checked.
- **Material data.** Flow-stress curves for AA5052 (Shao 2015 gives K = 276.5 MPa, n = 0.26 as used in the study), AA1050, AA1100, AA1235, AA8079 for foil, and steels (the prototype has none). The prototype's values come from a journal article, a textbook (Kalpakjian) and Batorfi et al. 2023; their redistribution terms are unknown. Roll steel elastic and thermal properties. Lubricant viscosity and pressure coefficient. Spray heat transfer coefficients. Spec 7's "data is the real gap" applies.
- **Results.** Fields (pressure and shear along the bite, roll temperature, roll displacement) and also 1D profiles across the width (crown, flatness in I-units, thermal radius), scalars per pass (force, torque, power, slip), time signals (gauge, tension) and spectra. The results viewer must plot profiles and spectra, not only 3D fields.
- **Coupling.** Roll thermal → roll radius (one-way, a chain link of a profile, not a scalar); bite force → stack deflection → gap profile → bite (two-way, Phase 3 or one engine); bite linearisation → stand dynamics (one-way chain of a few scalars: strip modulus, force sensitivities to tension).
- **Adapter contract for a forming adapter.** Beyond spec 6's four items: supported friction laws (Coulomb, Coulomb with shear cap, shear factor); supported hardening laws and whether rate and temperature terms are accepted; whether contact is node-to-surface or surface-to-surface; steady-state (Eulerian or arbitrary Lagrangian–Eulerian) or transient through-pass; plane strain, axisymmetric or 3D; and which outputs it reports per pass (force, torque, slip, contact length).
- **Resource estimates.** Sketch: milliseconds per pass (the prototype's literature study with 2564 candidates ran in 2.7 s). A 2D plane-strain bite or a 3D stack must be estimated from the annex A benchmarks.
- **Fidelity ladder.** Sketch = calculators (slab-free closed forms) and lumped dynamics; Standard = 2D plane-strain FE bite, axisymmetric roll heat, beam stack; Detailed = 3D bite with width spread, 3D stack. This matches spec 6's ladder, with Sketch stated as "calculators and lumped models".

### 6. A rolling case in Ithax, end to end

1. **Build.** A "Single-stand cold rolling pass" template: parameters for entry and exit gauge, width, roll radius, speed, tensions, friction and a material from the library. Sketch level runs the calculators; the user picks Standard to get the 2D bite.
2. **Run.** One run gives force, torque, power, forward slip, contact length and the margins against declared mill limits (force, power, speed, tension) as findings.
3. **What-ifs.** An experiment with scenarios (spec 1 "Experiments"): reduction, speed, tension, friction. These are deterministic, so one replication each.
4. **Studies** (spec 5 "Design studies"): a sweep of reduction × speed; Sobol sensitivity with SALib over friction, flow stress, tension and prior strain (the prototype's own sensitivities show prior strain moves force by more than the validation residual, which a Sobol study would make visible); calibration of friction to a logged force as one-objective optimisation.
5. **Optimise.** A pass schedule: the intermediate gauges as variables, minimise peak force (the prototype's AA5052 problem) with Optuna or `scipy.optimize`; or NSGA-II with pymoo: maximise exit speed (throughput) and maximise the margin to the chatter critical speed, subject to force and power limits. The chatter margin needs the Sketch chatter calculator, or the spec 5 physical model run once per candidate as a chain member.

### 7. Run spec and result bundle against spec 1's run folder

| Prototype | Ithax `runs/<run_id>/` | Comment |
| --- | --- | --- |
| `input.json` (requested and resolved inputs) | `model.json` | Ithax keeps the model as run; resolved inputs are in the model after load |
| `run_spec.source_hashes`, `card_hashes` | `manifest.json` `data_files` with SHA-256 | Ithax hashes only `empirical` data; material cards would need the same |
| `identities.code_version`, module hashes | `manifest.json` `product_version`, `engine {name, version}` | Ithax does not hash its own modules |
| `result.json` `outputs` | `summary.json`, `tables/*.parquet` | Profiles and spectra need table layouts |
| `checks.json` `declared_bounds` | Findings (spec 4), validation issues | No per-run "bounds coverage" in Ithax |
| `assessments` (8 axes) | `summary.json` `warnings`, fidelity label | Missing in Ithax: separate axes for model applicability, numerical verification, scientific qualification and operating readiness |
| `candidates.jsonl` | `summary.json` `search.candidates`; `engine/search-<n>/` | Maps |
| `report.html` | Interface results screen | Ithax has no self-contained per-run report |
| `verify`, `replay` (same scientific digest) | "Identical runs" (spec 1) | Ithax does not verify or replay a run folder against its digest |
| `runtime_metadata` outside the digest | `manifest.json` host, times | Maps |
| `unit_conventions` (sign of force, torque, power) | Units converted at load | Ithax has no sign conventions; a forming annex should define them |
| `workflow_kind` | Experiment, `search`, study `kind` | Maps |
| `observations` (measured values with sources) | No place | Missing: measured data to compare a run against |

## Sources

- PhysicRollModel, commit `b531427b6b5b88b731b411ed8b5626c4b03baba2`: `README.md`, `LICENSE`, `pyproject.toml`, `requirements-preview.txt`, `requirements-verify-usd.txt`, `docs/model.md`, `docs/capabilities.md`, `docs/aa5052-study.md`, `docs/limitations.md`, `docs/traceability.md`, `docs/band-diagnosis.md` (headings, sections 13 and 14), `docs/v1-run-bundle.md`, `schema/*.json`, `scenarios/band_diagnosis_template.json`, `scenarios/v1_shao_benchmark.runspec.json`, module docstrings of `physicroll/*.py`, `artifacts/aa5052/summary.json`, `artifacts/band_diagnosis/thin-gauge-chatter-demo.result.json`; read 2026-12-03.
- Shao, Sun, He and Li (2015), IJHT 33(1), 91–98, doi:10.18280/ijht.330113 (cited by the prototype; not re-read).
- Hitchcock flattening as cited by the prototype: Li, Matsumoto and Utsunomiya (2018), doi:10.2355/isijinternational.ISIJINT-2017-623 (not re-read).
- Chatter: Tlusty et al. (1982) CIRP Ann. 31:195; Yun, Wilson and Ehmann (1998); Hu, Zhao and Ehmann (2006) doi:10.1243/09544054B06804 (cited by `chatter.py`; not re-read).
- Bland–Ford–Hill, Sims and Hitchcock as calculator candidates: standard flat-rolling texts such as Lenard, *Primer on Flat Rolling* (2nd ed., Elsevier, 2014) and Roberts, *Cold Rolling of Steel* (Dekker, 1978). Named from general knowledge, not read in this session; the annex research must read them and pick a worked example.
- PyPI JSON for numpy 2.3.5, matplotlib 3.10.8, Pillow 12.3.0, usd-core 25.5.1, read 2026-12-03.
- Ithax: `docs/specs/build-guide.md` rule 7; spec 1 "Engine licence rule", "Run folder and results"; spec 2 "Simulation-based optimization"; spec 5 "Physical systems", "Combining engines", "Design studies"; specs 6 and 7 version 0.2.

## Decision

Proposed (owner to confirm when the spec 6 and 7 detailed sections are written):

- **A rolling case is a Phase 3 template**, not an annex of its own: Sketch on calculators, Standard on annex A (CalculiX) and spec 5 physical systems, Detailed on annex C or D.
- **Spec 7 gains a "Rolling" group** of calculator rows: roll force and torque (Bland–Ford–Hill or Sims), Hitchcock flattening, forward slip, tension and mass flow, gaugemeter, thermal crown on engine output, single-degree chatter critical speed, band pitch and order frequencies. Each needs a published worked example before it is offered.
- **Spec 7's flow-stress row** lists Hollomon, Ludwik and Voce with an optional rate factor beside Johnson–Cook and Hensel–Spittel; its Tresca row also allows Coulomb with a shear cap.
- **Spec 6's results service** handles width profiles, time signals and spectra as well as 3D fields.
- **Spec 6's forming adapter contract** adds friction laws, hardening laws, steady or through-pass analysis, and per-pass outputs.
- **The prototype's code is not ported.** Its slab integrator, ADI heat solver, LU and QR routines, stack solver, buckling eigen-search and winding ODE are solvers under rule 7.
- **Worth adopting from the prototype (product ideas, not code):** separate assessment axes (applicability, numerical verification, scientific qualification, operating readiness); recorded observations beside a run; and a register of limitations and discrepancies generated from the benchmark harness.

Open questions:

- **Blocking:**
  - Is the rolling case in Phase 3's template list, and at which milestone? It changes a milestone. Options: (a) a Phase 3 template after annex A, Sketch first; (b) Sketch calculators only, early, as machine-element calculators are; (c) not planned. Recommended default: (a).
  - May a calculator call a wrapped scalar root finder (for example `scipy.optimize.brentq`) when a published formula is implicit, such as Hitchcock coupled to Sims? It changes the rule 7 boundary. Options: (a) yes, scalar only, through SciPy, never a field; (b) no, closed forms only. Recommended default: (a), stated in the guide.
  - Licence of the flow-stress data a template would ship (Shao 2015 tables, textbook values). Needs the owner, and a lawyer for compilations.
- **Reversible:**
  - Coulomb with a shear cap or a shear factor as the default forming friction law (spec 7 research item "friction in forming").
  - Whether chatter at Standard runs on spec 5 physical systems or on CalculiX modal plus a calculator.
  - Whether coil winding is left out until an engine is found.
  - Whether Ithax adopts the prototype's assessment axes in `summary.json` (would touch `/v1`; then blocking).

## Tested

A scratch clone of the prototype at the commit above, in a virtual environment outside both repositories, Python 3.13.18; no engine was installed, since the prototype has none. The commands, the commit and the output summary are in `docs/research/spec-6-trials/rolling-mill/` (`README.md`, `output.txt`). No prototype code was copied.

- `scripts/smoke.py`: passed.
- The full unit-test suite (`python -m unittest discover -s tests`): stopped by the 60-minute background limit with no result line; no pass count claimed. A subset of eleven core physics modules (bite, Hitchcock contact, mechanics audit, literature, chatter, roll stack, sensors, studies, schedule search) was run instead: 120 tests, all passing once the two modules that import siblings directly are run from `tests/` (from the root they give two import-path loader errors); details in `output.txt`.
- `scripts/run_literature_study.py` with the study's four stated interpretations: 2.7 s; `summary.json` byte-identical to the committed one; residuals as in section 2.
- `python -m physicroll.limitations --check docs/limitations.md`: "up to date" in 54 s, so the 211-value, 34-case harness reproduces its committed table.
- Not tried: the guided app, the band-diagnosis demos (about a minute each), the Blender and USD exports.
