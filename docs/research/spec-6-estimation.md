# Spec 6 research: resource estimation

## Question

Spec 6's resource estimator "predicts memory and run time from the mesh before the run starts", calibrated per engine, so the app never starts a run it expects to fail and can offer a lower fidelity level or a remote target instead. Its acceptance row asks for the memory prediction to be within a factor of two on the annex A benchmarks. What does the literature say about how memory and time grow for each solver type (direct sparse, iterative, explicit dynamics, CFD, DEM)? Do CalculiX's measured memory and time follow a simple model, and does a model fitted on one shape predict another within a factor of two?

## Finding

### Published scaling

| Solver type | Memory | Time | Source |
| --- | --- | --- | --- |
| Direct sparse (SPOOLES, PARDISO, MUMPS, PaStiX), 2D mesh, nested dissection | O(n log n) for the factor | O(n^1.5) operations | George (1973); Lipton, Rose and Tarjan (1979) |
| Direct sparse, 3D mesh, nested dissection | O(n^(4/3)) for the factor | O(n^2) operations | as above; Liu (1992) for the multifrontal method these solvers use |
| Iterative (preconditioned conjugate gradients) | O(n): the matrix, a preconditioner of similar size, a few vectors | iterations × O(n); unpreconditioned CG needs O(√κ) iterations, κ ∝ h^-2 for second-order problems, so O(n^(1/3)) iterations in 3D and O(n^(4/3)) in all; a good preconditioner lowers it | Shewchuk (1994), sections 9–10 |
| Explicit dynamics (OpenRadioss successors) | O(n) | elements × steps; the stable step is Δt ≤ L_min / c with c the wave speed (√(E/ρ) in a bar), so halving the element size doubles the steps and, in 3D, multiplies the cost by 16 | Courant, Friedrichs and Lewy (1928); Belytschko, Liu and Moran (2014), ch. 6 |
| CFD, segregated steady solver (OpenFOAM SIMPLE) | O(cells) above a fixed start-up cost | cells × iterations; iterations to convergence grow with refinement and are not known before the run | measured below from the annex B trial |
| DEM (Yade, LIGGGHTS) | O(particles) | particles × contacts per particle × steps; the step is a fraction of the Rayleigh time π R √(ρ/G) / (0.1631 ν + 0.8766) | Li, Xu and Thornton (2005) |

n is the number of unknowns (equations), h the element size. The brief's "O(n^2) memory in 3D" is the operation count, not the storage: storage for nested dissection in 3D is O(n^(4/3)).

### CalculiX 2.21, measured

`trial_ccx_scaling.py` (`output_ccx_scaling.txt`) meshed a 100 × 10 × 10 mm steel cantilever with quadratic tetrahedra (C3D10) at seven sizes and ran CalculiX 2.21 (Ubuntu package, one thread, `OMP_NUM_THREADS=1`) under `/usr/bin/time -v`. The tip deflection converged to 0.1906 mm (beam theory 0.1905 mm), so every run solved the same problem.

| Equations | SPOOLES peak MB | SPOOLES CPU s | ITERATIVE CHOLESKY peak MB | ITERATIVE CHOLESKY CPU s |
| --- | --- | --- | --- | --- |
| 2,883 | 15.4 | 0.06 | 10.2 | 0.15 |
| 19,503 | 76.8 | 0.82 | 26.3 | 1.57 |
| 85,599 | 459.2 | 8.49 | 102.4 | 13.06 |
| 300,114 | 2,459.9 | 88.24 | 359.5 | 97.01 |

(All 14 rows are in the output.) The research container was shared with other sessions: the one-minute load average was 11 to 19 on 4 cores during the runs, so wall times were up to twice the CPU times. Peak memory does not depend on load; CPU time (user + system) is used for time.

`fit_estimator.py` (`output_fit.txt`) fitted power laws on the cantilever runs with at least 10,000 equations:

| Solver | Memory model | CPU time model |
| --- | --- | --- |
| SPOOLES (direct) | 0.0002694 · n^1.268 MB | 4.172e-08 · n^1.694 s |
| ITERATIVE CHOLESKY (incomplete-Cholesky CG) | 0.001889 · n^0.962 MB | 4.179e-07 · n^1.527 s |

The direct solver's memory exponent, 1.27, is close to nested dissection's 4/3 and its time exponent, 1.69, below the asymptotic 2; the iterative solver's memory is linear, as expected. Below 10,000 equations the fixed cost of the program dominates: the fits under-predict 2,883 equations by a factor 0.39–0.42.

**Test on another shape.** `trial_ccx_validate.py` (`output_ccx_validate.txt`) ran the plate with a hole in tension (spec 6 benchmark table) at four sizes, and the cantilever fits predicted it:

| Equations | SPOOLES memory, predicted / measured | SPOOLES CPU time ratio | ITERATIVE memory ratio | ITERATIVE CPU time ratio |
| --- | --- | --- | --- | --- |
| 27,668 | 115.0 / 106.8 MB = 1.08 | 0.95 | 0.98 | 1.53 |
| 66,026 | 346.4 / 295.4 MB = 1.17 | 1.28 | 1.10 | 1.88 |
| 181,541 | 1,248.5 / 1,079.6 MB = 1.16 | 1.36 | 1.05 | 2.95 |
| 443,194 | 3,869.9 / 3,373.8 MB = 1.15 | 1.25 | 0.99 | 2.32 |

Memory was within a factor of 1.17 for both solvers, including the largest plate run, which lies beyond the calibration range (443,194 against at most 300,114 equations). Direct-solver time was within 1.36. Iterative-solver time was off by up to 2.95: CG's iteration count depends on the conditioning of the problem (a slender beam converges more slowly than a plate), which the number of equations does not capture. The CalculiX annex A trial's own small runs agree with these (C3D10, 6,598 nodes, 76.0 MiB in `spec-6-trials/calculix/output_cantilever.txt`; 6,602 nodes, 76.8 MB here).

A four-thread series was started, then stopped and discarded, because under the shared load its timings could not be attributed to threads. Thread scaling is not measured.

### OpenFOAM, from the annex B trial

From the lid-driven cavity runs in `spec-6-trials/openfoam/output.txt` (OpenFOAM 14, Re = 100), as `fit_estimator.py` reads them: 1,024, 4,096 and 16,384 cells took 160, 520 and 1,850 SIMPLE iterations, peak memory 125.4, 130.9 and 155.9 MB, and 2.44, 0.99 and 1.03 µs per cell-iteration (the rerun of 2026-12-03, review of #303). Memory is a fixed cost of about 125 MB plus roughly 2 kB per cell at this size; time per cell-iteration is steady once the case is not tiny, but the iteration count grew 3.3 and 3.6 times per fourfold refinement, so steady CFD time can only be bounded by the iteration limit set in the case.

## Sources

- A. George, "Nested dissection of a regular finite element mesh", SIAM J. Numer. Anal. 10(2), 345–363, 1973, DOI 10.1137/0710032.
- R. J. Lipton, D. J. Rose, R. E. Tarjan, "Generalized nested dissection", SIAM J. Numer. Anal. 16(2), 346–358, 1979, DOI 10.1137/0716027.
- J. W. H. Liu, "The multifrontal method for sparse matrix solution: theory and practice", SIAM Review 34(1), 82–109, 1992, DOI 10.1137/1034004.
- J. R. Shewchuk, "An Introduction to the Conjugate Gradient Method Without the Agonizing Pain", Carnegie Mellon University, 1994, <https://www.cs.cmu.edu/~quake-papers/painless-conjugate-gradient.pdf>.
- R. Courant, K. Friedrichs, H. Lewy, "Über die partiellen Differenzengleichungen der mathematischen Physik", Math. Ann. 100, 32–74, 1928, DOI 10.1007/BF01448839.
- T. Belytschko, W. K. Liu, B. Moran, K. Elkhodary, Nonlinear Finite Elements for Continua and Structures, 2nd ed., Wiley, 2014, chapter 6 (stability of explicit integration).
- Y. Li, Y. Xu, C. Thornton, "A comparison of discrete element simulations and experiments for 'sandpiles' composed of spherical particles", Powder Technology 160(3), 219–228, 2005, DOI 10.1016/j.powtec.2005.09.002 (Rayleigh time step).
- CalculiX 2.21 (Ubuntu `calculix-ccx` 2.21-1); its `*STATIC, SOLVER=` options as documented in the CalculiX CrunchiX User's Manual, version 2.21.
- Spec 3, "Run queue" (`run_memory_limit_bytes`, default half the physical memory) and "Hardware tiers".

The papers were cited from their published references; their texts were not re-read for this note.

## Decision

Proposed (owner to confirm with the spec 6 detailed section):

- **Per-engine model in the adapter.** Each field-solver adapter declares, as spec 6's contract says, a memory and time model: `memory = m0 + a · n^b` and `cpu_time = t0 + c · n^d`, with n the engine's natural size (equations for implicit FEM, cells for CFD, elements × steps for explicit dynamics, particles × steps for DEM), one set of constants per solver option (direct or iterative) and per thread count. The fixed terms m0 and t0 cover program start-up, which dominated below 10,000 equations here.
- **Starting constants for CalculiX 2.21:** the fits above for one thread, with m0 = 15 MB (the smallest run's peak). Time is reported as a range: the fitted value for direct solvers, and the fitted value to three times it for iterative ones.
- **Calibration procedure.** For each engine version and solver option: run one benchmark at five or more sizes spanning 10^4 to at least 3 × 10^5 unknowns, on an otherwise idle machine, one thread and then the tier's thread count; record peak RSS and CPU time with `/usr/bin/time -v`; fit in log-log space; check on a second benchmark of a different shape. Calibration runs are a non-gating CI job (the `estimator` job of `.github/workflows/spec6-trials.yml`, which reruns these trials on an idle runner), not part of the fast tests; the fitted constants are data in the adapter, changed with the engine version.
- **Use.** Before a run the estimator compares the predicted memory, times 1.5 as a margin, with `run_memory_limit_bytes`; above it the app offers a lower fidelity level or a remote target and does not start the run (spec 6 "Fidelity ladder"). Predicted time is shown, never used to refuse a run.
- **Acceptance.** The spec 6 row "memory within a factor of two on the annex A benchmarks" is met in this trial for CalculiX with both solvers on the plate with a hole (worst 1.17), from a model fitted on the cantilever. Proposed wording for the row: "predicted / measured peak memory between 0.5 and 2 for every annex A benchmark run with at least 10,000 equations, with the model fitted on a different benchmark".

Open questions:

- **Blocking (milestone acceptance):** whether the factor-of-two row applies below 10,000 equations, where start-up dominates and the bare power law missed by 0.39–0.42. Recommended default: the row applies from 10,000 equations, and smaller runs use m0 (always under any tier's limit).
- **Reversible:** the 1.5 margin; whether time predictions for iterative solvers can use a conditioning proxy (aspect ratio of the part, element quality); thread-count constants, to be measured on an idle machine; constants for OpenFOAM, explicit dynamics and DEM, measured in their annexes.

## Tested

Scripts and outputs in `docs/research/spec-6-trials/estimation/`; install and run lines in each docstring.

- `trial_ccx_scaling.py` → `output_ccx_scaling.txt`: cantilever, C3D10, seven sizes, SPOOLES and ITERATIVE CHOLESKY, one thread; wall time, CPU time, peak RSS, tip deflection and load average per run.
- `trial_ccx_validate.py` → `output_ccx_validate.txt`: plate with a hole, four sizes, both solvers.
- `fit_estimator.py` → `output_fit.txt`: power-law fits, predictions for the plate, OpenFOAM cost per cell-iteration from the annex B output.
- Not tried: threads (abandoned under shared load), PARDISO and PaStiX (not in the Ubuntu build), hexahedral elements, contact and nonlinear steps (several factorisations per run), modal analysis (ARPACK), and any explicit or DEM engine.

Rerun on 2026-12-04 after every engine launch moved to `run_supervised` in `docs/research/trial_children.py` (review of #303, fourth finding): `trial_ccx_validate.py` gave the same results to every printed digit, and peak memory, where printed, within 2.1 MB. Wall times differ because the machine ran the full check suite at the same time, so the times above are kept from the earlier run.

`trial_ccx_scaling.py` was not rerun after the launch change of 2026-12-04 (review of #303, fourth finding): its timings are the point of the trial and need an idle machine (the non-gating `estimator` job runs it), and the change touches only how the process is started.

Checked on 2026-12-04 that every number here came from a run that exited 0 (review of #303, tenth finding: a failed ccx run could have left the other solver's `job.dat` to be read). Each run now raises on a non-zero exit, and its earlier outputs are removed first. `trial_ccx_scaling.py` and `trial_ccx_validate.py` were rerun under that rule. Every run exited 0 and gave the same nodes, equations and tip deflections as the tables. The tip deflection of each row matches its own solver's value to the last printed digit: ITERATIVE CHOLESKY differs from SPOOLES in the sixth digit at 2.5 mm and 1.1 mm. So no row read the other solver's output. Peak memory agreed within 1.7 MB. The OpenFOAM cost per cell-iteration comes from `spec-6-trials/openfoam/output.txt`, whose rerun also exited 0 with the same results. The fits and the tables keep the earlier run's times, since this rerun shared the machine with the check suite. No row is unverified.
