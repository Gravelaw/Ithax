# Spec 6 research: annex G, electromagnetics (and spec 7's 2D electromagnetics item)

## Question

Spec 6 names Elmer as annex G's first engine and openEMS second, both with unverified licences; FEMM was dropped (Aladdin Free Public License, Windows-only). Spec 7 lists Elmer for static fields and eddy currents (2D and 3D), openEMS for radio-frequency waves, Elmer for induction heating, Elmer's Helmholtz solver as a starting point for acoustics, and asks under "2D electromagnetics" whether xfemm or GetDP/ONELAB can replace FEMM. What are these engines' versions and licences, how do they install on Ubuntu 24.04, how are they driven, and do they reproduce a closed-form answer?

## Finding

Read and tried on 2026-12-03.

### Engines

| | Elmer | GetDP (ONELAB) | openEMS | xfemm |
| --- | --- | --- | --- | --- |
| Version | 26.2, tag `release-26.2.1` (commit a19504a, 2026-04-29); master active (commit 2026-12-03) | Ubuntu 3.2.0 (upstream release 2019-07-01); upstream latest release 3.5.0 (2022-05-13), `getdp_4_0_0_rc2` tagged, master commit 2026-11-17 | v0.37.0 (2026-10-09); master commit 2026-11-25 | 4.0 on SourceForge; repository at github.com/REOptimize-Systems/xfemm |
| Licence | Solver library (`fem/src/*.F90`, matc, fhutiter) LGPL-2.1-or-later. Of the solver modules in `fem/src/modules`, 167 files carry the LGPL-2.1-or-later header, 9 GPL-2.0-or-later (among them `CircuitsAndDynamics.F90`, used for circuit-driven coils), 8 none. MagnetoDynamics2D, WhitneyAVSolver, StatElecSolve, StatCurrentSolve, HelmholtzSolve, VectorHelmholtz, Acoustics, CoilSolver, EMWaveSolver are LGPL. ElmerGUI and ElmerGrid GPL-2.0-or-later. `license_texts/ElmerLicensePolicy.md` still says "most" modules are GPL; the file headers are newer than that text | GPL-2.0-or-later (`LICENSE.txt`: "Version 2 or later"); Ubuntu `copyright` adds Expat, a BSD-like `avl.c` and GPL-3+ `contrib/pewe` | GPL-3.0-or-later (`COPYING` GPL-3; source headers "either version 3 of the License, or (at your option) any later version") | Aladdin Free Public License for the C++ solvers derived from FEMM; Apache-2.0 for the MATLAB/Octave code (project wiki) |
| Bundled | Built here with its own UMFPACK (LGPL up to 5.1, per the policy file), METIS 5.1.0 in ElmerGrid (Apache-2.0 per its LICENSE), and system BLAS/LAPACK. ElmerGUI (not built) links Qt, OCC, VTK, Qwt | The Ubuntu binary links PETSc 3.19, SLEPc, MUMPS 5.6, HYPRE, SuperLU, Trilinos ML, ARPACK, GSL (GPL-3+), FFTW (GPL-2+), Python 3.12 (`ldd`) | CSXCAD, fparser, HDF5, VTK, Boost, CGAL (build requirements; not built) | Triangle (own non-commercial terms), Lua |
| Ubuntu 24.04 | No package. The CSC PPA (`ppa.launchpadcontent.net/elmer-csc-ubuntu/elmer-csc-ppa`) answered 503 from the research container. Built from source: about 15 minutes (878 s, `make -j4`), 36 MB installed, needs gfortran, BLAS and LAPACK | `apt install getdp` | No package (`apt-cache policy openems`: no candidate). The PyPI name `openEMS` 0.0.0 "only holds the name"; build from source | None |
| Driving | `ElmerGrid 14 2 mesh.msh` converts a Gmsh mesh; a `.sif` text file; `ElmerSolver case.sif`; results in the log, `SaveScalars` files and VTU | A `.pro` text file and a Gmsh `.msh`; `getdp case.pro -msh case.msh -setnumber name value -solve <resolution>`; `Print[...]` writes tables | Python (Cython bindings) or Octave scripts that build the CSXCAD geometry and run the FDTD engine | Lua scripts, as FEMM |

xfemm keeps FEMM's licence, so it is excluded for the same reason as FEMM. GetDP and Elmer both pass the 2D trial below.

### Capabilities checked against spec 7

Elmer's own test suite was built and seven cases run with `ctest` (output `spec-6-trials/elmer/ctest-output.txt`); all passed. These are regression tests against stored solution norms, not closed-form answers.

| Spec 7 row | Elmer solver | Evidence |
| --- | --- | --- |
| Static electric fields | StatElecSolve | Coax trial (below); test `CapacitanceMatrix` passed |
| Static magnetic fields, 2D | MagnetoDynamics2D + MagnetoDynamicsCalcFields | Coax trial (below); test `mgdyn2D_steady_wire` passed |
| Eddy currents (time-harmonic), 2D | MagnetoDynamics2DHarmonic | Test `mgdyn2D_em_harmonic` passed |
| Static and eddy, 3D | WhitneyAVSolver, WhitneyAVHarmonicSolver | Modules built; not run |
| Induction heating | StatMagSolve (axisymmetric harmonic) + HeatSolve | Tests `InductionHeating2` and `InductionHeating4` passed |
| Acoustics (spec 7 starting point) | HelmholtzSolve; also Acoustics, HelmholtzBEM | Test `HelmholtzPlaneWaves` passed |
| Radio-frequency waves | VectorHelmholtz (frequency domain), EMWaveSolver (time domain) in Elmer; openEMS (FDTD) | Elmer test `VectorHelmholtzWaveguide` passed; openEMS not built |

## Sources

- Elmer: <https://github.com/ElmerCSC/elmerfem>, shallow clone of tag `release-26.2.1`, read 2026-12-03: `LICENSE.md`, `license_texts/LICENSES`, `license_texts/ElmerLicensePolicy.md`, `fem/LICENSES`, `ReleaseNotes/release_26.2.md` (~128 commits between 2026-01-19 and 2026-04-28), the headers of `fem/src/modules/*.F90`, `fem/tests/*`.
- GetDP: `/usr/share/doc/getdp/copyright`, `getdp -info`, `ldd /usr/bin/getdp`; <https://gitlab.onelab.info/getdp/getdp> (`LICENSE.txt`, `CHANGELOG.txt`, tags), read 2026-12-03.
- openEMS: <https://github.com/thliebig/openEMS> (`COPYING`, `README.md`, source headers, tags); PyPI JSON for `openEMS`, read 2026-12-03.
- xfemm: <https://sourceforge.net/p/xfemm/wiki>, read 2026-12-03 (the source zip could not be fetched: the download returned a web page).
- FEMM licence: as spec 6 records (femm.info, read 2026-11-05).
- Known answers: the capacitance per unit length of a coaxial line, C' = 2πε₀/ln(b/a), and its inductance per unit length with a uniform current in a solid inner conductor and a thin outer conductor, L' = μ₀/(2π)(ln(b/a) + 1/4), the 1/4 being the internal inductance μ₀/(8π) (for example D. K. Cheng, *Field and Wave Electromagnetics*, 2nd ed., Addison-Wesley, 1989, chapters 3 and 6).

## Decision

Proposed (owner to confirm):

- **Elmer is annex G's engine for 2D and 3D low-frequency work**, as spec 6 and 7 say, run as a separate process (`ElmerSolver case.sif`). `Capabilities.licence`: the solver library and the modules used are LGPL-2.1-or-later; if the adapter uses `CircuitsAndDynamics` the run also uses GPL-2.0-or-later code, so the adapter reports `LGPL-2.1-or-later AND GPL-2.0-or-later` (owner to confirm the expression). `invocation` `process`.
- **Install route: built from a pinned tag** (`release-26.2.1`, `-DWITH_MPI=FALSE -DWITH_ELMERGUI=FALSE`) by the environment manager, or a build artefact made by CI from that tag, because Ubuntu 24.04 has no package and the PPA did not answer. About 15 minutes on 4 cores.
- **GetDP is the second engine for 2D** and the answer to spec 7's "2D electromagnetics" item, run as a separate process; GPL-2.0-or-later. Ubuntu's 3.2.0 is from 2019; the adapter should not depend on features after 3.2 without pinning a newer build. ONELAB's GUI is not needed.
- **xfemm is excluded**: Aladdin Free Public License, as FEMM.
- **openEMS stays the radio-frequency engine to try**, GPL-3.0-or-later, separate process; it must be built from source. Elmer's VectorHelmholtz and EMWaveSolver are an alternative already in the same install; which one spec 7's RF row names is decided when the RF trial is done.
- **Mesh route:** Gmsh writes MSH 2.2 with physical names; `ElmerGrid 14 2 -autoclean` keeps them in `mesh.names`, so the adapter maps model regions to Elmer bodies and boundaries by name, never by number.
- **Benchmark for annex G:** the coaxial line: C' within 1e-4 and L' within 1e-3 of the closed form at the trial's finest mesh (first-order triangles, h = 0.125 mm; the trial gave +9.69e-6 and −3.86e-4). At h = 0.25 mm C' was +1.05e-4, just outside 1e-4, so the middle mesh is not used for the gate, with the source current scaled to the meshed area of the conductor.
- **Spec 7 rows:** static fields and 2D eddy currents confirmed by test (Elmer, GetDP for static 2D); induction heating and acoustics confirmed by Elmer's own regression tests, not by a closed form; radio frequency by documentation only.

Open questions:

- **Blocking:** how Elmer is installed for users (environment manager builds from source, or Ithax publishes a build artefact), since it changes what the environment manager must do on Linux and, later, under WSL.
- **Blocking:** the licence expression the adapter reports when it uses Elmer's GPL modules with its LGPL library (a lawyer confirms the mixed reading).
- **Reversible:** openEMS or Elmer's VectorHelmholtz for spec 7's RF row; decided by a trial, proposed for a non-gating CI workflow that builds openEMS v0.37.0 (`git clone --branch v0.37.0 https://github.com/thliebig/openEMS-Project --recurse-submodules`) and runs a rectangular waveguide cut-off case.
- **Reversible:** whether induction heating gets its own closed-form benchmark (skin depth in a long cylinder) before the annex G spec is written.

## Tested

Coaxial line cross-section: inner radius a = 1 mm, outer radius b = 4 mm, vacuum. Electrostatics on the gap with 1 V on r = a and 0 V on r = b; C' = 2W_e/V². Magnetostatics on the disc and gap with 1 A spread uniformly over the meshed disc and a_z = 0 on r = b; L' = 2W_m/I². Mesh from Gmsh 4.15.2 (PyPI), first-order triangles, three sizes. Known: C' = 4.013036793e-11 F/m, L' = 3.272588722e-07 H/m (3.272588724e-07 with Elmer's μ₀ = 1.25663706212e-6).

`docs/research/spec-6-trials/getdp/trial_coax.py` with `coax.pro`, GetDP 3.2.0 (Ubuntu), output in `output.txt`:

| h (mm) | Triangles | C' (F/m) | Relative error | L' (H/m) | Relative error | GetDP time |
| --- | --- | --- | --- | --- | --- | --- |
| 0.5 | 535 | 4.014560501e-11 | +3.80e-04 | 3.254738694e-07 | −5.45e-03 | 0.89 s |
| 0.25 | 2029 | 4.013458177e-11 | +1.05e-04 | 3.267795742e-07 | −1.46e-03 | 0.90 s |
| 0.125 | 7734 | 4.013075666e-11 | +9.69e-06 | 3.271326205e-07 | −3.86e-04 | 1.02 s |

`docs/research/spec-6-trials/elmer/trial_coax.py` with `coax.sif`, ElmerSolver 26.2 built from `release-26.2.1`, output in `output.txt`: the same C' to every printed digit, and L' 3.254738000e-07, 3.267796000e-07, 3.271326000e-07 (relative −5.45e-03, −1.46e-03, −3.86e-04; Elmer prints the magnetic energy to seven figures). Elmer time 0.39–0.49 s per mesh, two solves each.

Both errors fall by about four for each halving of h, as expected for first-order elements. A first GetDP run that used the exact disc area πa² for the current density gave L' 8.05e-02 low on the coarsest mesh, because the polygonal mesh of the disc is smaller than the disc; scaling the current to the meshed area (GetDP's `SurfaceArea[]`) removed that error. The adapter must do the same for any imposed total current.

`docs/research/spec-6-trials/elmer/ctest-output.txt`: Elmer's tests `CapacitanceMatrix`, `HelmholtzPlaneWaves`, `InductionHeating2`, `InductionHeating4`, `VectorHelmholtzWaveguide`, `mgdyn2D_em_harmonic`, `mgdyn2D_steady_wire`: 7 of 7 passed.

Not tried: 3D Whitney solvers, nonlinear B-H curves, circuits, a closed-form eddy-current or induction-heating case, openEMS, GetDP 3.5 or 4.0.

Rerun on 2026-12-04 after every engine launch moved to `run_supervised` in `docs/research/trial_children.py` (review of #303, fourth finding): the GetDP coax trial gave the same results to every printed digit, and peak memory, where printed, within 2.1 MB. Wall times differ because the machine ran the full check suite at the same time, so the times above are kept from the earlier run.

The Elmer coax trial was not rerun after the launch change of 2026-12-04 (review of #303, fourth finding): the engine is no longer installed in this session's container, and the change touches only how the process is started.
