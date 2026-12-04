# Council review, specs 6 and 7 v0.3: correctness of the numbers

Reviewer lens: numbers and computational mechanics. Commit reviewed: `0c7ced9` on
`specs/spec-6-7-v0.3` (`docs/specs/6-physics-platform.md`, `docs/specs/7-physics-catalogue.md`),
read with `git show`. Line numbers below are lines of those files at that commit. No repository
file other than this report was changed.

Method:

- Every number in both drafts was looked up in the note and the trial output it cites
  (`docs/research/spec-6-trials/*/output*.txt`, `spec-7-trials/*/output.txt`).
- Every closed-form known answer in spec 6's Benchmarks table was recomputed from the inputs in
  its trial script, with my own scratch Python run with `-I` outside the repository. That covers
  Timoshenko with Cowper's k, Heywood, Euler–Bernoulli frequency with the first-order shear
  correction and with the full Timoshenko dispersion relation, Euler and Engesser buckling,
  E·α·ΔT, the fin, Hertz line contact, plane Poiseuille, the square duct, ρcVA and 2L/c, the Hertz
  impact time from the exact Beta-function form, coaxial C′ and L′, and the slab force.
- Each pass rule was checked against what the trial achieved, and against the other meshes and
  engines in the same output.
- The DWSIM heater was checked against CoolProp 6 (IF97 and IAPWS-95), from the ROSS trial's
  scratch venv.
- The rolling-mill numbers were checked against the scratch rerun's `summary.json`, because the
  output file cited in the repository does not exist (F11).

## What checks out

Every closed-form known answer printed in the spec 6 Benchmarks table is correct to every printed
digit, from the trial inputs:

| Case | My value | Draft / trial |
| --- | --- | --- |
| Cantilever | k = 0.84967; EB 0.190476 mm, Timoshenko 0.191933 mm | 0.191933 mm |
| Plate with a hole | Kt_net 2.51904, Kt_gross 3.14880 | 3.1488 |
| Frequency | EB 586.3327 Hz; first-order shear 583.8853 Hz; full Timoshenko dispersion 583.9042 Hz | 586.33, 583.885 |
| Buckling | Euler 43,179.52 N; Engesser 42,909.54 N | 43,179.5, 42,909.5 |
| Heated bar | −E·α·ΔT = −252.000 MPa | −252 MPa |
| Fin | mL = 1.41421, θ_tip = 45.9098 K | 45.9098 K |
| Hertz, cylinder on flat | E* = 115,384.6 MPa; with F′ = 384.42 N/mm, b = 0.20596 mm, p0 = 1188.23 MPa | 1188.2 MPa |
| Plane Poiseuille | 12·ν·Ū·ΔL/h² = 9.6000e-4 m²/s² | 9.60000000e-04 |
| Square duct | 56.91·ν·Ū/(2·Dh²)·0.04 = 1.138200e-3 | 1.138200e-03 |
| Elastic bar | c = 3501.87 m/s; 2L/c = 18.5044 µs; ρcVA = 251.008 N on the meshed area 7.9909 mm² | as printed |
| Hertz impact | t_c = 5.327178e-6 s (pair) and 7.029254e-6 s (wall) | as printed |
| Coaxial line | C′ = 4.013036793e-11 F/m; L′ = 3.272588724e-07 H/m | as printed |
| PyRolL slab estimate | 886.47 kN | as printed |

Every trial figure in the Benchmarks table is copied correctly from its output:

- Annex A: −0.76 %, +0.39 %, −0.04 % and −0.46 %, −0.21 % and −0.83 %, −0.004 %, +0.025 %, −1.66 %. CalculiX 2.21 and 2.24 print identical results.
- Annex B: −0.50 %, 0.0048, 1.3 %.
- Annex C: +0.02 %, +0.11 %, +2.56 %.
- Annex D: 1.8e-15.
- Annex E: 999.69 K and 1421.31 K.
- Annex F: −1.80e-8 and −1.04e-8.
- Annex G: +9.69e-6 and −3.86e-4.
- Annex H: 373.1243 K and 100.000000 kJ/kg.

Other numbers that check out:

- **Annex table.** "Seven benchmarks within 1.7 %" holds. code\_aster equals CalculiX to six digits on one mesh (tet10, 5 mm, 998 nodes: 0.190178 in both). Thirtyfold: 3.460 / 0.1203 = 28.8. "0.12 on a field of range 3": the field runs 0.5 to 3.5. Cantera gives 2224.6 K against 2224.25 K. Elmer took 878 s to build.
- **Estimator.** The constants 0.0002694·n^1.268, 4.172e-8·n^1.694 and 0.001889·n^0.962 are correct. The memory ratio range 0.98–1.17 over both solvers on the plate is correct (iterative 0.98–1.10, SPOOLES 1.08–1.17), and so is the 443,194-equation run. Direct time within 1.36 and iterative time within 2.95 are both correct.
- **Gmsh and formats.** SICN rises from 0.296 to 0.445; the library is 92.6 MB; remeshing at 4, 2 and 1 mm keeps the groups; tets are 13.7 % off and hexes 1.3 %; FTC-11 is 5129.386 mm³ with six faces; the `.frd` holds six digits; preCICE's error is 8.9e-16; the no-supports case gives 1.702e+11 mm.
- **Spec 7.**
  - Elastic and thermal rows: −0.004 % and +0.025 %.
  - Hertz: −1.66 %.
  - ROSS: −5.94e-3 to +2.41e-2, so "−0.59 % to +2.4 %" is correct.
  - FreeFEM: slider −4.01e-10, cavity modes at most 6.41e-7.
  - kawin: 0.01550 against 0.01560. Molar volumes are equal in that set-up, so comparing a volume fraction with a phase fraction is valid.
  - Shigley: largest difference 2.06e-3.
  - Dai et al.: Tables 2 and 4 20/20 (second pass), Table 3 16/20 with the 460 °C column matching at 440 °C, Table 5 0/12, and the Eq. 24 sign.
  - Elmer test names: all seven are in `ctest-output.txt`, passed.
- **Rolling mill (spec 6 line 202).**
  - Force −8.82 % to +6.52 % and slip +27.75 % to +53.83 % agree with the scratch rerun's `summary.json` (`force_relative_residual` −0.0882 / −0.0488 / +0.0652).
  - 211 values, 34 cases and 11 within band match the prototype's `docs/limitations.md` line 622.
- **Nested dissection.** The exponents in the draft are right for 3D: factor storage O(n^{4/3}) and operations O(n²). The 2D values are O(n log n) and O(n^{3/2}). The measured 1.268 is plausibly "close to" 4/3, since peak RSS also holds the matrix and program.

---

## Findings

### F1. Estimator: the fit range is misstated, and m0 is not part of the validated model
- **Severity:** should-fix
- **Location:** spec 6, "Resource estimator", line 112. It says "fitted on the cantilever from 2,883 to 300,114 equations … m0 = 15 MB … predicted the plate … within 0.98 to 1.17".
- **Problem:**
  1. The fit used the five runs from 19,503 to 300,114 equations. The 2,883 and 9,243 runs were excluded, and the bare power law predicts them at 0.39–0.42 and 0.76–0.80.
  2. The constants were fitted as a pure power law, `a·n^b`, with no m0. The 0.98–1.17 check is for that pure law. With the model form the draft states, `m0 + a·n^b` and m0 = 15 MB, the plate ratios change. For iterative at 27,668 equations, (35.3 + 15) / 36.0 = 1.40. For SPOOLES, (115.0 + 15) / 106.8 = 1.22. So the stated range is not the range of the stated model.
  3. The note sets m0 = 15 MB from SPOOLES's smallest run (15.4 MB). The iterative solver's smallest run is 10.2 MB.
- **Evidence:** `spec-6-trials/estimation/output_fit.txt` lines 1 and 14 ("calibrated on 5 cantilever runs, 19503 to 300114 equations"); `spec-6-estimation.md:80` ("m0 = 15 MB (the smallest run's peak)") and `:87` ("smaller runs use m0").
- **Fix:**
  1. Write "fitted on five cantilever runs from 19,503 to 300,114 equations".
  2. State the form as the note intends: `memory = max(m0, a·nᵇ)`, with m0 per solver (15 MB SPOOLES, 10 MB iterative). Or refit with m0 as a free term and re-quote the ratios.
  3. Give both forms the same name in the adapter's `estimator` field.

### F2. Estimator acceptance row: tested only on static C3D10, and the other annex A runs fall near or below 0.5
- **Severity:** should-fix
- **Location:** spec 6, acceptance row, line 272: "between 0.5 and 2 … for every annex A benchmark run with at least 10,000 equations, the model fitted on a different benchmark".
- **Problem:** the calibration and its check used quadratic tetrahedra, static, SPOOLES or iterative, one thread. The note lists what was not tried: hexahedra, contact, modal analysis (ARPACK) and threads. The annex A runs above 10,000 equations include C3D20R statics, frequency, buckling and Hertz contact.
- **Evidence:** I applied the SPOOLES constants to the peak RSS these runs printed, taking n = 3 × nodes. That is an upper bound on the equations, so the true ratios are lower still:

  | Run | n | Predicted | Measured | Ratio |
  | --- | --- | --- | --- | --- |
  | Cantilever, C3D20R, 2.5 mm | ≈ 10,995 | 35.9 MB | 71.0 MiB | 0.51 |
  | Heated bar, 2.5 mm | ≈ 10,995 | 35.9 MB | 69.2 MiB | 0.52 |
  | Frequency, 2.5 mm | ≈ 21,795 | 85.4 MB | 144.0 MiB | 0.59 |
  | Buckling, 2.5 mm | ≈ 21,795 | 85.4 MB | 147.4 MiB | 0.58 |

  The 0.51 run may fall below 0.5 once its true equation count is used. Sources: `calculix/output_cantilever_ccx224.txt`, `output_thermal_ccx224.txt`, `output_eigen_ccx224.txt`; `spec-6-estimation.md:97`.
- **Fix:** either calibrate per element family and analysis kind (static, frequency or buckling, contact), as "per solver option" already allows, or narrow the row to the analysis kinds calibrated. Make the m0 form of F1 part of the row. Add a note that frequency and buckling need their own constants.

### F3. Estimator: the 1.5 margin does not cover the measured thread effect or the row's own lower bound
- **Severity:** should-fix
- **Location:** spec 6, lines 90, 112–114 and 273 (E456, "times 1.5"); line 150 ("runs the engine with `workers` threads").
- **Problem:**
  1. The CalculiX 2.24 trial measured peak RSS of 370.4 MiB on one thread, 588.5 on two and 608.1 on four, for the same 24,133-node model. That is 1.59× and 1.64×, above the 1.5 margin. One-thread constants applied to a multi-thread run would start runs that exceed the limit.
  2. The acceptance row accepts predictions as low as 0.5× measured. A run predicted at 0.5× passes the row, but 0.5 × 1.5 = 0.75 < 1, so E456 would let it start and it would exceed the limit. The rule and the row do not fit together.
- **Evidence:** `calculix/output_errors_ccx224.txt`, the last three lines.
- **Fix:** until thread constants are measured, compute E456 with one-thread constants times the measured thread factor (1.65 for CalculiX), or run with one thread. Then make the margin the reciprocal of the row's lower bound: margin 2 with lower bound 0.5, or margin 1.5 with lower bound 0.67.

### F4. Nested dissection in 3D is attributed to George (1973), which is the 2D result
- **Severity:** should-fix
- **Location:** spec 6, line 112: "the 4/3 that nested dissection predicts in 3D (George 1973)".
- **Problem:** George (1973) analyses a regular 2D grid: O(n log n) storage and O(n^{3/2}) operations. The 3D bound O(n^{4/3}) comes from Lipton, Rose and Tarjan (1979). The note cites both, by row.
- **Evidence:** `spec-6-estimation.md:13–14`, `:63–64`.
- **Fix:** cite "Lipton, Rose and Tarjan 1979".

### F5. Frequency and buckling rows name the Euler values as the known answer but gate on the shear-corrected ones
- **Severity:** should-fix
- **Location:** spec 6, Benchmarks, lines 215–216: "Euler–Bernoulli 586.33 Hz, shear-corrected" and "Euler load 43,179.5 N, shear-corrected"; rule "Within 1 % of the shear-corrected value".
- **Problem:** the number in the Known answer column is not the number the rule uses. A test writer reading the row would gate on 586.33 Hz and 43,179.5 N. The trial is −0.46 % and −0.83 % from those, still inside 1 %, but at the 5 mm mesh buckling is −1.01 % against Euler and would fail.
- **Evidence:** `calculix/output_eigen_ccx224.txt` lines 2–3 (583.885 Hz, 42,909.5 N) and line 9 (42,741.7 N, −1.01 %). My full Timoshenko dispersion value is 583.904 Hz, so the first-order value is good to 0.003 %.
- **Fix:** write "583.885 Hz (Euler–Bernoulli 586.333 Hz with the first-order shear and rotary-inertia correction, Cowper k = 0.8497)" and "42,909.5 N (Euler 43,179.5 N with Engesser's shear correction)". Name the mesh: C3D20R, 2.5 mm.

### F6. Cantilever: the 1 % rule passes on a model-form offset with a thin margin, and the code\_aster cross-check fails it
- **Severity:** should-fix
- **Location:** spec 6, Benchmarks, line 213 ("Timoshenko deflection 0.191933 mm | Within 1 % | −0.76 %").
- **Problem:**
  1. The 3D model converges below Timoshenko, not to it, because the fully clamped face is stiffer than a beam-theory clamp (`spec-6-annex-a-calculix.md:149`). In the estimator series (C3D10, seven sizes), tip deflection rises to 0.190621 mm, which is −0.68 % from Timoshenko. So the margin is about 0.3 percentage points at convergence, and 0.06 at the coarse meshes (−0.94 %, −0.91 %).
  2. code\_aster on hex20 at 5 mm gives −1.04 %, which fails. The annex table offers code\_aster as the cross-check.
- **Evidence:** `estimation/output_ccx_scaling.txt` (tip\_uy column, 0.190183 to 0.190621); `code-aster/output.txt` ("hex20 size 5.0 … −1.04 % vs Timoshenko").
- **Fix:** either gate against Euler–Bernoulli plus the shear term with a stated clamp model, or keep Timoshenko with "within 1.5 %". In either case name the mesh (2.5 mm or finer) and the element. Better still, add a converged 3D reference for the clamped face.

### F7. Hertz: the known answer depends on the run, and "half-width within one element" scales with the mesh and has almost no margin
- **Severity:** should-fix
- **Location:** spec 6, Benchmarks, line 219 ("Hertz peak pressure 1188.2 MPa | Within 3 %, half-width within one element").
- **Problem:**
  1. The trial prescribes a displacement. F′ = 384.42 N/mm is the summed reaction, and p0 is computed from it. So 1188.2 MPa is not a fixed known answer: a different penalty stiffness or mesh changes F′ and therefore p0.
  2. "Within one element" is an absolute length tied to the mesh, so a coarser mesh passes more easily. It is 4.9 % of b at the 0.01 mm mesh and would be 24 % at 0.05 mm.
  3. The trial reports the loaded edge only as "between x = 0.2108 and the next node". Quad8 surface nodes are 0.005 mm apart, so the edge lies in [0.2108, 0.2158] against b = 0.2060 mm: an excess of 0.0048 to 0.0098 against a limit of 0.01. The finite-element strip is 2.3–4.8 % wider than Hertz on both meshes, a penalty-contact effect.
  4. "Loaded" means −σ_yy above 1 % of the peak, a threshold the rule does not state.
- **Evidence:** `calculix/trial_hertz.py` lines 125–137; `output_hertz_ccx224.txt` lines 3–10. My recomputation gives b = 0.20596 mm and p0 = 1188.23 MPa.
- **Fix:**
  1. Apply a prescribed force (F′ fixed, for example 384.42 N/mm), or state the rule as "p0 = 2F′/(πb) from the run's own reaction".
  2. Replace "within one element" with "loaded half-width within 7 % of b, on a mesh with at least 20 elements across b, loaded meaning contact pressure (CPRESS) above 1 % of its peak".
  3. CPRESS gave −1.46 % on both meshes, so gate p0 on CPRESS rather than on surface σ_yy.

### F8. "CalculiX converged within 1 % on every annex A benchmark" is false
- **Severity:** should-fix
- **Location:** spec 6, "Meshing", line 55.
- **Problem:** Hertz is −1.66 % (and −1.51 % on the coarser mesh) with quadratic elements. Line 174 of the same draft says "within 1.7 %".
- **Evidence:** `calculix/output_hertz_ccx224.txt` lines 5 and 8.
- **Fix:** "within 1 % on every annex A benchmark except Hertz contact (−1.7 %)".

### F9. Spec 7: the code\_aster frequency evidence is a cantilever against Euler–Bernoulli, not the simply supported beam
- **Severity:** should-fix
- **Location:** spec 7, line 39: "Test: simply supported beam, −0.04 % (CalculiX); within 0.26 % (code\_aster)".
- **Problem:** code\_aster ran the cantilever's first frequency (known 835.51 Hz, Euler–Bernoulli), not the simply supported beam. Its −0.26 % is against Euler–Bernoulli, with no shear correction. My Timoshenko beam estimate for that cantilever is about 829 Hz, which puts code\_aster about +0.5 % above it. The two numbers measure different things, and the row reads as if they measured the same one.
- **Evidence:** `code-aster/output.txt` line 2 ("cantilever f1 (EB) 835.51 Hz") and line 15 (833.36 Hz, −0.26 %); `spec-6-annex-a-code-aster.md:81`. My EB recomputation gives 835.517 Hz.
- **Fix:** "Test: simply supported beam, −0.04 % against the shear-corrected value (CalculiX); cantilever, −0.26 % against Euler–Bernoulli (code\_aster)".

### F10. Spec 7: PyRolL is marked "Test", but its comparison value is the trial's own rough estimate
- **Severity:** should-fix
- **Location:** spec 7, line 141: "Test: hot flat C45 pass, PyRolL 845.02 kN against a slab-method estimate of 886.47 kN".
- **Problem:** spec 7 defines "Test" as "a case with a known answer". The 886.47 kN is a textbook slab formula with a 1.15 factor, evaluated in the trial with PyRolL's own mean flow stress. It differs by 4.7 %. The note calls it "different models, plausibility only". The only like-for-like check in that trial is the Hensel–Spittel flow stress (+1.85e-3).
- **Evidence:** `spec-7-trials/pyroll/output.txt`; `spec-7-machine-elements.md:89`. My recomputation gives the slab force 886.47 kN, mean width 198.88 mm, L = 28.284 mm.
- **Fix:** mark it "Ran: … slab estimate 886.47 kN (plausibility only); flow stress within 1.9e-3 of Hensel–Spittel". Rule 2 then still needs a published worked example.

### F11. The rolling-mill evidence file cited does not exist
- **Severity:** should-fix
- **Location:** spec 6, line 202 (through `spec-6-rolling-mill-case.md:103`, which cites `spec-6-trials/rolling-mill/output.txt`).
- **Problem:** `docs/research/spec-6-trials/rolling-mill/` holds only `README.md`, which says "`output.txt` holds the captured output". The −8.8 % to +6.5 %, the +28 % to +54 %, and the 211/34/11 counts can be checked only against the session's scratch directory, which will be cleared. They are correct there.
- **Evidence:** `ls docs/research/spec-6-trials/rolling-mill` gives `README.md` only. The scratch `rolling-mill/aa5052-rerun/summary.json` gives `force_relative_residual` −0.08818, −0.04877, +0.06518 and `slip_relative_residual` +0.5383, +0.4430, +0.2775. The scratch clone's `docs/limitations.md:622` has the 211/34/11 sentence.
- **Fix:** add `output.txt` with the summary lines (the three `baseline_comparison` rows, the two mean residuals, and the `limitations --check` line) before the PR merges.

### F12. Annex H heater: the rule cannot fail, and its tolerance equals the print precision
- **Severity:** should-fix
- **Location:** spec 6, Benchmarks, line 232 ("h_out − h_in = Q/m = 100 kJ/kg | Within 1e-6 kJ/kg").
- **Problem:**
  1. Q/m is an input. DWSIM's heater solves for the state at h_in + Q/m, so the difference is 100 kJ/kg for any property package, right or wrong. It tests only DWSIM's own bookkeeping.
  2. 1e-6 kJ/kg is the sixth decimal the trial prints. A flash tolerance on another version or machine could exceed it.
  3. A real check is available. For h_in at 300 K and 1 atm, h_in + 100 kJ/kg gives T_out = 323.9374 K on IF97 and 323.9240 K on IAPWS-95 (CoolProp). DWSIM printed 323.9281 K, which is −0.009 K from IF97.
- **Evidence:** `dwsim/output.txt`; my CoolProp run (h300 = 112.66504 kJ/kg IF97, matching DWSIM's 112.6650).
- **Fix:** gate T_out within 0.02 K of the IAPWS-95 value (323.924 K), with h_in within 0.01 kJ/kg of IAPWS. Drop the 1e-6 kJ/kg rule, or loosen it to 1e-3 kJ/kg.

### F13. Annex F: the 1e-6 rule needs the exact contact-time formula and the time step stated
- **Severity:** should-fix
- **Location:** spec 6, Benchmarks, line 229 ("Hertz contact time | Relative 1e-6").
- **Problem:** the trial's known answer is the exact form t_c = (4/5)·B(2/5, 1/2)·δ_max/V = 2.94328·δ_max/V. The form usually quoted, t_c ≈ 2.87·(m*²/(R*·E*²·V))^{1/5}, gives 5.33040e-6 s against 5.32718e-6 s, 6.0e-4 off, so a test written from a textbook would fail the 1e-6 rule. The measured t_c also depends on the time step (1 ns, gap crossings interpolated linearly).
- **Evidence:** `lammps/trial_hertz.py` lines 18–25 and 97–119. My recomputation gives the pair at 5.327178e-6 s with the exact form and 5.330399e-6 s with 2.87.
- **Fix:** write "Hertz contact time (4/5)B(2/5, 1/2)·δ_max/V (Johnson 1985, eq. 11.24), relative 1e-6 with a step of at most 1 ns".

### F14. Annex C copper rod: the result comes from one coarse mesh, and the refined run failed
- **Severity:** note
- **Location:** spec 6, line 176 and Benchmarks line 224 ("13.11 mm … Within 5 % | +2.56 %"); spec 7, line 71.
- **Problem:**
  1. The +2.56 % is on 1,920 bricks. The 15,360-brick refinement reached negative volumes and stopped at 0.0348 of 0.08 ms, so mesh convergence is unknown. The 5 % rule has a 2.4-point margin on that one mesh.
  2. The elastic case's total impulse is −1.59 % against 2mV, outside the 1 % applied to force and time. The note explains why (the impact-face nodes start at rest), but the draft does not mention it.
- **Evidence:** `opencourant/output.txt` ("perfect\_fine … '\*\*ERROR' lines 38, negative-volume warnings 63"; "total impulse … rel −0.0159").
- **Fix:** name the mesh in the row ("4 + 4 elements across the radius, 40 along"). Add "refined mesh not yet run to completion" to annex C's research list.

### F15. Lid-driven cavity: the rule is a sound agreement check but not a convergence check
- **Severity:** note
- **Location:** spec 6, Benchmarks, line 221.
- **Problem:**
  1. "Within 0.01 of the lid speed" makes sense: the lid moves at 1 m/s, and the trial sits at 0.0048. But the difference does not fall with refinement (0.0043 at 32 × 32, 0.0048 at 64 × 64 and 128 × 128), so a coarser mesh passes too.
  2. Two of the 17 points (y = 0 and y = 1) are boundary values and always exact.
  3. The Ghia values were copied from a public gist, and the paper was not read.
- **Evidence:** `openfoam/output.txt` (cavity block); `spec-6-annex-b-openfoam.md:65`, `:74`, `:135`. The 17 values match Ghia's Re = 100 column as I know it.
- **Fix:** say "15 interior points". Keep "on 64 × 64" in the rule. Record in the row that the reference values are a transcription until the paper is read.

### F16. Duct and element shape: one mesh, and an OpenFOAM result applied to every engine
- **Severity:** note
- **Location:** spec 6, line 55 ("Hexahedra where the geometry allows … tetrahedra were 13.7 % off … hexahedra 1.3 %") and line 222.
- **Problem:**
  1. The duct row does not name its mesh: 46,529 hexahedra, size 0.625 mm, 16 cells across. The −1.31 % comes from that one mesh, with a 0.7-point margin to the 2 % rule.
  2. The tet/hex contrast is a finite-volume result on different meshes (135,917 tets at 0.7 mm). For CalculiX, C3D10 matched C3D20R within 0.03 % on the cantilever (0.190432 against 0.190467), and the Gmsh note recommends C3D10 as annex A's default for imported parts.
- **Evidence:** `openfoam/output_gmsh.txt`; `calculix/output_cantilever_ccx224.txt`; `spec-6-gmsh.md:19`.
- **Fix:** put "16 hexahedra across" in the duct rule. In line 55, limit the hexahedra preference to finite-volume engines, or cite both results.

### F17. Spec 7: three rows call a weaker check "Test"
- **Severity:** note
- **Location:** spec 7, lines 92, 99, 123, 124 and 133.
- **Problem:**
  1. **SU2 (line 99).** Against the nominal flow, SU2's Poiseuille is −9.4e-2 and −5.1e-2: SU2 is vertex-centred and its inlet carries less than Um·h. It matches only against the flow rate it actually carries (+2.5e-3).
  2. **Elmer (lines 92, 123, 124, 133).** Elmer's regression tests compare with stored reference norms from earlier runs, not with an independent known answer.
  3. **FreeFEM (line 133).** "Eight cavity modes" includes the 0 Hz mode, so seven are non-trivial.
- **Evidence:** `openfoam/output_su2.txt`; `spec-6-annex-b-openfoam.md:102`; `elmer/ctest-output.txt`; `spec-7-trials/freefem/output.txt`.
- **Fix:**
  - SU2: "Test: Poiseuille, against the carried flow rate (−5.1 % against the nominal inlet)".
  - Elmer: "Regression: Elmer's own tests (stored norms)", either as its own evidence class or as "Ran".
  - FreeFEM: "seven non-zero cavity modes".

### F18. Smaller points
- **Severity:** note
- **Problem and fix:**
  1. **Invented label figure (spec 6, line 133).** The label example "CalculiX 2.24, static, C3D10, 48,211 equations" uses a figure that appears in no output. Mark it as illustrative, or use a trial value: 19,503 equations, from `output_ccx_scaling.txt`.
  2. **Calibration version (spec 6, line 112).** The constants were measured on CalculiX 2.21 (Ubuntu package), but engine installation pins 2.24 from conda-forge. The CalculiX 2.24 trial's RSS agrees closely (71.0 against 70.7 MiB for the C3D20R cantilever at 2.5 mm). Say the constants are to be recalibrated on 2.24.
  3. **Fe–C row (spec 6, line 227).**
     - The note's benchmark also gates the eutectoid austenite composition, 0.76–0.80 wt% C (trial 0.762), and the draft drops it. Add it back: it catches a wrong cementite description that the temperature alone can miss.
     - The measured eutectoid temperature, 1000.8 ± 0.4 K, came from a search-returned copy of Naraghi et al., not the paper (`spec-6-annex-e-materials.md:86`).
  4. **Fin and coaxial rows (spec 6, lines 218 and 230).** These name no values. Give "θ_tip = 45.910 K at mL = 1.4142". Give "L′ = μ0/2π·(ln(b/a) + 1/4) with uniform DC current in a solid core, a = 1 mm, b = 4 mm".
  5. **Rolling harness (spec 6, line 202).** It has 211 values, of which 72 have no published counterpart, so the 11 in band are 11 of 139 comparable values. Say so where the sentence sits under "What it validates".
  6. **Heated bar (spec 6, line 217).** The −0.004 % (−251.990 against −252.000 MPa) is identical in CalculiX 2.21 and 2.24 and on both meshes, so the 0.01 % rule is stable. But a uniform-stress linear problem should be exact to round-off, and the 4e-5 offset is not explained in the note.
