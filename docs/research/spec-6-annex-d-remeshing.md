# Spec 6 research: annex D, bulk forming with automatic remeshing

## Question

Spec 6 says annex D "is a build item, not a wrapper": it needs a loop that detects mesh distortion, remeshes, and carries results across to the new mesh. What does such a loop need, which open engines already do it, which remesher and transfer methods are available, what does the literature recommend, and does a product-side remesh loop or field transfer break guide rule 7 ("never write a numerical solver")? The owner's reference case is a rolling mill, so roll-bite contact, flow stress and heat matter.

## Finding

Read and run on 2026-12-03.

### What the loop needs

The procedure has been stable since Cheng (1988): interrupt the analysis, rediscretise, map the state variables, rebuild the boundary conditions, restart. Each step and where it can live:

| Step | What it involves | Candidate home |
| --- | --- | --- |
| 1. Detect distortion | Element quality below a threshold (Jacobian ratio, minimum angle, aspect ratio), a drop in the explicit stable time step, negative volumes, or a fixed step count; or an error estimate (Zienkiewicz-Zhu) | Engine output (OpenCourant prints the controlling element and step; Kratos computes metrics) plus a product check on mesh geometry |
| 2. New boundary | Deformed surface of the workpiece, with region names carried over (spec 6 acceptance: "Region names survive a remesh at a different size") | Product code on geometry, or the remesher's surface mode |
| 3. Remesh | Tetrahedra or triangles to a size field, refined where plastic strain gradients or die contact are high | Mmg (`mmg2d`, `mmg3d`, `mmgs`), Gmsh |
| 4. Transfer nodal fields | Displacement, velocity, temperature: shape-function interpolation in the old mesh, exact for fields the old mesh represents | Engine or library |
| 5. Transfer integration-point fields | Equivalent plastic strain, stress tensor, damage, temperature at integration points: closest point, least squares, superconvergent patch recovery then interpolation; transfer smears peaks and breaks equilibrium (Perić et al. 1996) | Engine or library |
| 6. Restart | New mesh plus initial state, contact re-established | Engine input cards: OpenCourant `/INIBRI` (stress, strain, plastic strain, failure subobjects in `hm_cfg_files`), CalculiX `*INITIAL CONDITIONS, TYPE=STRESS`, `TYPE=PLASTIC STRAIN`, `TYPE=SOLUTION` (manual 2.22) |
| 7. Check | Mass and volume change, force jump at restart, energy | Product code on engine output |

### Engines and libraries

| Engine or library | Remeshing of distorted solids | Transfer of state | Licence (how read) | Notes |
| --- | --- | --- | --- | --- |
| Kratos Multiphysics 10.4.4, MeshingApplication | Yes: `MmgProcess2D`, `MmgProcess3D`, `framework: "Lagrangian"`, Hessian or level-set metrics, `step_frequency`; Lagrangian remeshing tests in the repository (`mmg_lagrangian_test/beam2D_test_parameters.json`) | Nodal values by shape functions; integration-point values by `InternalVariablesInterpolationProcess` with `CPT` (closest point), `LST` (least squares), `SFT` (shape-function transfer) | BSD-4-Clause (`kratos/license.txt`; per-application `license.txt` with the same four clauses); wheel bundles `libmmg*.so.5.5.1` | Advertising clause is GPL-incompatible: process only. PyPI wheels for CPython 3.13 |
| Code\_Aster | Refinement and coarsening with HOMARD (`MACR_ADAP_MAIL`), not rebuilding a distorted mesh (not tested) | `PROJ_CHAMP`: nodal fields by collocation, integration-point (`ELGA`) fields by `ECLA_PG`, `METHODE='AUTO'` does both (U4.72.05) | GPL-3.0 (reported, annex A) | Implicit only for forming; a serious candidate for the transfer step alone |
| Mmg 5.8.0 | Yes: the remesher itself (surface and volume at once, Dapogny et al. 2014) | Interpolates a solution file (`.sol`) linearly onto the new mesh; no integration-point transfer | LGPL-3.0-or-later (source headers, `COPYING.LESSER`; cloned, last commit 2026-01-20) | Command-line programs and a C library. Note: the PyPI package named `mmg` is an unrelated Markdown tool (MIT, read from its wheel) |
| MOOSE | h-adaptivity (refine and coarsen); no remeshing of distorted Lagrangian meshes found | Within the same mesh hierarchy | LGPL-2.1 (`COPYING`) | — |
| FreeFEM | Mmg and its own `adaptmesh` | Interpolation between meshes is native | LGPL-3.0 (reported, not read) | A language, not a forming engine |
| CalculiX 2.22 | No | Initial-state cards only | GPL-2.0 | Restart target for an implicit loop |
| OpenCourant | `/ADMESH` refines shells only (`ADMESH_STATE_SHELL`, `ADMESH_STATE_SH3N`) | `/INIBRI` initial state cards | AGPL-3.0-or-later | Restart target for an explicit loop |
| DEFORM, FORGE, QForm, Simufact Forming | Yes, the industrial standard | Yes | Proprietary | Excluded; useful as published comparisons only |

### Literature

- Cheng (1988) set out automatic adaptive remeshing for forming: interrupt, rediscretise, map state variables, rebuild boundary conditions.
- Perić, Hochard, Dutko and Owen (1996) analysed transfer operators for elasto-plastic state: transfer loses equilibrium and consistency, and the choice of operator changes results.
- Zienkiewicz and Zhu (1992) superconvergent patch recovery: the usual way to build a smooth nodal field from integration-point values before interpolating it.
- Dapogny, Dobrzynski and Frey (2014): the algorithm behind Mmg's simultaneous surface and volume remeshing.
- Recent forming work: an a-posteriori-error-driven 3D remeshing strategy for forming with tetrahedra that compares transfer techniques (Int. J. Mater. Form., 2018), and a 3D adaptive remeshing procedure with attention to data transfer (Zeramdini et al. 2016). No single recent review of remeshing and mapping in metal forming was found; the 2018 paper's introduction serves as one.

### Does the loop break guide rule 7?

The loop has two kinds of code.

- **Orchestration** (detect, call the mesher, call the transfer, restart, check): it integrates no field and solves no equation. It is the same kind of code as spec 5's co-simulation master, which drives engines and moves data between them. Reading: allowed.
- **Field transfer**: it decides the values of physical state on the new mesh, and it changes the answer (Perić et al. 1996; the trial below shows two transfer methods in one engine differing by a factor of 30 in maximum error). Shape-function interpolation is simple, but patch recovery and least squares are numerical methods with their own accuracy questions. If written in Ithax with scipy or numpy, Ithax would own a numerical method whose errors appear in users' results. That is close to what rule 7 forbids.

Proposed reading: transfer is done by an engine or library that already implements it (Kratos `InternalVariablesInterpolationProcess`, Code\_Aster `PROJ_CHAMP`, Mmg's solution interpolation for nodal fields), called as a separate process; Ithax code only orchestrates, checks conservation and reports the transfer error on a benchmark. A product-side interpolator is a decision for the owner.

### Rolling

Flat rolling in plane strain is the simplest case for remeshing: the strip passes through a steady roll bite, so an Eulerian or arbitrary Lagrangian-Eulerian setting, or a long strip with remeshing only near the bite, are the usual choices. Roll chatter is a different problem (mill-stand vibration coupled to the roll-bite force), reviewed by Yun, Wilson and Ehmann (1998); it needs a stand model (spec 5 or annex A modal analysis) driven by a roll-bite force law, not a remeshing forming run.

## Sources

- Cheng, J.-H. (1988), Automatic adaptive remeshing for finite element simulation of forming processes, Int. J. Numer. Methods Eng. 26, doi:10.1002/nme.1620260102.
- Perić, D., Hochard, C., Dutko, M. and Owen, D. R. J. (1996), Transfer operators for evolving meshes in small strain elasto-plasticity, Comput. Methods Appl. Mech. Eng. 137, 331–344, doi:10.1016/S0045-7825(96)01070-5.
- Zienkiewicz, O. C. and Zhu, J. Z. (1992), The superconvergent patch recovery and a posteriori error estimates. Part 1, Int. J. Numer. Methods Eng. 33, 1331–1364, doi:10.1002/nme.1620330702.
- Dapogny, C., Dobrzynski, C. and Frey, P. (2014), Three-dimensional adaptive domain remeshing, implicit domain meshing, and applications to free and moving boundary problems, J. Comput. Phys. 262, 358–378, doi:10.1016/j.jcp.2014.01.005.
- Numerical simulation of metal forming processes with 3D adaptive remeshing strategy based on a posteriori error estimation, Int. J. Mater. Form. (2018), doi:10.1007/s12289-018-1425-4.
- Zeramdini, B. et al. (2016), Simulation of metal forming processes with a 3D adaptive remeshing procedure, AIP Conf. Proc. 1769, 200018, doi:10.1063/1.4963636.
- Yun, I. S., Wilson, W. R. D. and Ehmann, K. F. (1998), Review of chatter studies in cold rolling, Int. J. Mach. Tools Manuf. 38, 1499–1530, doi:10.1016/S0890-6955(97)00133-8.
- Kratos 10.4.4: PyPI wheels; github.com/KratosMultiphysics/Kratos cloned 2026-12-03 (`kratos/license.txt`, `applications/*/license.txt`, `applications/MeshingApplication/tests/`, `custom_processes/internal_variables_interpolation_process.cpp`).
- Mmg: github.com/MmgTools/mmg cloned 2026-12-03 (tag v5.8.0, headers, `COPYING.LESSER`).
- Code\_Aster `PROJ_CHAMP`, U4.72.05 and R7.20.01, <https://ericca.uqtr.ca/fr14.4/man_u/u4/u4.72.05.pdf>, read 2026-12-03 through search excerpts only.
- CalculiX 2.22 manual, `*INITIAL CONDITIONS` (section 7), <https://www.dhondt.de/ccx_2.22.pdf>, read 2026-12-03.
- OpenCourant `hm_cfg_files` (`INIBRI_*`, `ADMESH_*`) in release `latest-20261011`.

## Decision

Proposed (owner to confirm):

- **Remesher:** Mmg, run as a program on files (LGPL-3.0-or-later permits linking, but a process keeps the rule simple), with Gmsh for the first mesh.
- **Transfer:** by an engine, never by Ithax code (see the blocking question). First choice Kratos (process only, BSD-4-Clause) because it remeshes and transfers in one Lagrangian loop and installs from PyPI; Code\_Aster `PROJ_CHAMP` as the alternative when annex A brings Code\_Aster in.
- **Ithax's part** is orchestration and checks: when to remesh, carrying region names, calling the engines, and refusing a transfer whose benchmark error exceeds a stated bound.
- **Benchmarks for the transfer itself:** a linear nodal field must survive to round-off; a linear integration-point field must survive within a bound set per method; a frictionless upset cylinder must give the same force before and after a remesh within 1 %.

Open questions:

- **Blocking (guide rule 7):** may Ithax implement field transfer between meshes itself? Options: (a) no; transfer only through an engine (Kratos, Code\_Aster) as a separate process; (b) nodal shape-function interpolation in Ithax only, integration-point transfer through an engine; (c) Ithax implements transfer with numpy/scipy and its own tests. Recommended default: (a). It also needs spec 6's sentence "Annex D is a build item, not a wrapper" reworded to say the build is the orchestration.
- **Blocking (licence acceptance):** Kratos's BSD-4-Clause, accepted only as a separate process. Recommended default: accept as a process engine, with the advertising acknowledgement ("This product includes Kratos Multi-Physics technology") in the licences page if Ithax advertises the feature; lawyer to confirm.
- **Reversible:** remeshing trigger (quality threshold, step count or error estimate), chosen at the annex D spec with the upsetting benchmark.
- **Reversible:** whether rolling is done as a long Lagrangian strip with local remeshing or in an ALE setting.

## Tested

`docs/research/spec-6-trials/kratos-mmg/trial_remesh_transfer.py`, output in `output.txt`. Kratos 10.4.4 from PyPI (KratosMultiphysics, StructuralMechanics, Meshing, ConstitutiveLaws applications), Python 3.13, scratch virtual environment.

Unit square, 10 by 10 cells of 3-node updated-Lagrangian triangles (200 elements, 121 nodes) with a J2 plasticity law. Before remeshing: nodal `TEMPERATURE` = 1 + 2x + 3y and integration-point `ACCUMULATED_PLASTIC_STRAIN` = 0.5 + x + 2y (both exact to 0). `MmgProcess2D` with a uniform metric for size 0.037, Lagrangian framework.

| Transfer | New mesh | Nodal field, max error | Integration-point field, max error | Mean error | Max error more than 0.2 from the edges |
| --- | --- | --- | --- | --- | --- |
| CPT (closest point) | 865 nodes, 1,637 elements | 1.776e-15 | 1.203e-01 | 4.047e-02 | 1.102e-01 |
| LST (least squares) | 865 nodes, 1,637 elements | 1.776e-15 | 3.460e+00 | 8.946e-02 | 2.745e+00 |

The integration-point field ranges from 0.5 to 3.5. Nodal interpolation is exact, as expected. CPT's error is of the order of the old mesh size, as a closest-point method gives. LST printed 52 warnings, "It wasn't impossible to find any Gauss Point from where interpolate the internal variables", and left some new points far from the true value; with default settings it is not usable. So transfer quality needs its own benchmark gate, whatever engine provides it.

Not tried: a forming run with remeshing in the loop, 3D, Code\_Aster `PROJ_CHAMP`, Mmg's command-line programs directly, SPR.
