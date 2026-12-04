# Spec 6 research: annex C, explicit dynamics and sheet forming

## Question

Spec 6 names an OpenRadioss successor as annex C's first engine and no second engine. The upstream repository was reported removed in October 2026 and an OpenCourant fork was named as the candidate. What is true on 2026-12-03: does upstream still exist, which forks are maintained, does the fork build and run without proprietary pieces, under what licence, how is it driven, how does it report errors, and does it reproduce a bar-impact known answer? Is there a second open explicit solver? Which annex C rows of spec 7 (impact, damage with element removal, Johnson-Cook and Hensel-Spittel flow stress) does the engine cover?

## Finding

Read and run on 2026-12-03, in a scratch folder outside the repository.

### Upstream OpenRadioss

- `git ls-remote https://github.com/OpenRadioss/OpenRadioss` asks for credentials, which is what GitHub answers for a repository that does not exist or is private; the session's GitHub tool also reported the repository as not found. A GitHub search for "openradioss" no longer lists it. The press report of removal is consistent with what can be seen; the reason was not found.
- The last upstream commit visible in mirrors is dated 2026-09-25 (`gabrielrussell/OpenRadioss` and `Lgt2x/OpenRadioss`, both identical at that commit, no later commits). These are frozen mirrors, not maintained forks.
- OpenCourant's `COPYRIGHT.md` says Altair open-sourced Radioss as OpenRadioss in 2022 and that Altair was acquired by Siemens in 2025. The release's own banner reads "COPYRIGHT (C) 2026 Siemens".

### OpenCourant, the maintained fork

| Item | Finding |
| --- | --- |
| Repository | github.com/OpenCourant/OpenCourant (cloned read-only); also OpenCourant/Tools and OpenCourant/extlib |
| Fork point | Tag `openradioss-final`, commit 1a0d691b, 2026-09-29 |
| Upkeep | 43 commits after the fork point; 117 commits since 2026-09-03 counting upstream ones; last commit 2026-11-19. 32 of the 43 fork commits are by one maintainer (bus factor of about one) |
| Releases | Tags `latest-20261005`, `latest-20261006`, `latest-20261011`, `mumps-20261109`, `mumps-20261109.1`. No formal release yet; `VERSIONING.md` (2026-11-02) sets `YYYY.N[.P]` tags such as `v2026.1`, formal releases kept permanently, `dev-*` snapshots pruned |
| Licence | `LICENSE.md` is the GNU AGPL version 3 text. Source headers carry "either version 3 of the License, or (at your option) any later version" (`COPYRIGHT.md`), so AGPL-3.0-or-later. Some headers keep Altair notices |
| Linux package | `OpenCourant_linux64.zip` from release `latest-20261011`, 83,933,903 bytes, SHA-256 `6cb419677ca36d73acb96218cc0cf5e4f7d50494d9c7812ba27935e3c0f8ec94`. Starter and engine (double and single precision, OpenMP and OpenMPI builds), `anim_to_vtk`, `th_to_csv`, `hm_cfg_files`, a Tk GUI, licence files |
| Binary build | Linux x86-64, gfortran; banner "CommitID: cb760c20…"; runs on Ubuntu 24.04 without extra packages |

### Proprietary pieces

The package is not fully free software.

| Piece | Licence, as its file says | Needed by |
| --- | --- | --- |
| `libhm_reader_linux64.so` (17.8 MB, the deck reader) | "Copyright 2026 Siemens Industry Software Inc. … grants to third parties limited permission to use HMR solely in connection with OpenRadioss software" (`licenses/hm_reader_license.txt`) | The starter: `readelf -d starter_linux64_gf` lists `NEEDED libhm_reader_linux64.so`. The engine does not need it |
| `libh3dwriter.so`, `libh3dreader.so` (H3D output) | Same Siemens wording (`licenses/h3d_license.txt`) | Loaded at run time through `RAD_H3D_PATH`, only for H3D output; not linked |
| `libgomp`, `libquadmath` | GPL-3.0 with the GCC Runtime Library Exception (`gcc_runtime_notice.txt`) | Both |
| Others in `licenses/` | METIS, Boost, dtoa, fdlibm, APR, OpenThreads, LAPACK, ExprTk, MD5, zlib, cpp-btree, phmap | Bundled |

`EXTLIB_VERSION.json` says the extlib package (v82, 2026-09-22) was "recovered from a community-donated source checkout" and is fetched from `github.com/OpenCourant/extlib/releases/download/upstream-v82-extlib/extlib.zip` (SHA-256 `2d036501…`). The engine needs no MKL or MUMPS on Linux; MUMPS is optional (`-mumps_root`, MPI double precision only, for the implicit option). The Windows package bundles Intel oneAPI runtime and MKL DLLs.

An open replacement for the reader is in the source tree: `reader/` builds `open_reader` (619 files, CMake project "OpenReader") and the starter links it with `build_script.sh -open_reader`. The released Linux build does not use it (`build_linux.sh` passes `-DUSE_OPEN_READER=0` and disables `/ALE/STRUCTURED_MESH`). A starter built with the open reader links but crashes on every deck tried; see "Tested". Today the fork does not run without the proprietary reader.

Two questions follow. First, whether "solely in connection with OpenRadioss software" covers OpenCourant, which renamed the product; second, whether an AGPL starter dynamically linked to a proprietary library may be redistributed by anyone but the copyright holder. Both need a lawyer. Ithax would not redistribute the package: the environment manager would download it, and the adapter runs it as a separate process.

### Input, output and errors

- **Input.** Radioss Block format, fixed 10- and 20-character fields. A run is a starter deck `<name>_0000.rad` (model: `/BEGIN`, units, `/NODE`, `/BRICK`, `/MAT/...`, `/PROP/...`, `/PART`, `/BCS`, `/INIVEL`, `/RWALL`, `/INTER`, `/TH/...`) and an engine deck `<name>_0001.rad` (`/RUN/<name>/1` with the end time, `/ANIM/DT`, `/TFILE`, `/PRINT`). Card layouts are in `hm_cfg_files/config/CFG/radioss<version>/**.cfg`, which an adapter can read to check fields. The starter also reads LS-DYNA keyword decks (`.k`) natively.
- **Run.** `starter_linux64_gf -i X_0000.rad -np 1`, then `engine_linux64_gf -i X_0001.rad -nt N`; environment `RAD_CFG_PATH`, `RAD_H3D_PATH`, `LD_LIBRARY_PATH` (reader), `OMP_STACKSIZE`. The starter writes restart files `X_0000_0001.rst`, the engine reads them.
- **Output.** Listings `X_0000.out` and `X_0001.out`; animation files `XA001`, `XA002`… (converted with `anim_to_vtk` to legacy ASCII VTK on stdout; the rigid wall's drawing points are appended after the model's nodes); time history `XT01` (converted with `th_to_csv` to `XT01.csv`; global energies and momenta are named, but rigid-wall variables appear only as "var 24" to "var 29", and they are cumulative impulses, not forces).
- **Errors.** The starter prints numbered messages (`ERROR ID : 100002 … Include file qadiags.inc not found`, `WARNING ID : 100214 … unsupported field exists` with the block and line) and a summary table, and exits with code 2. The engine is less reliable: in the refined-mesh run below, elements reached negative volume, the listing holds 38 `**ERROR` lines ending with "TIME STEP LESS OR EQUAL ZERO" at 0.0348 of 0.08 ms, yet it printed "NORMAL TERMINATION" and exited with code 0, and the last animation file held infinite coordinates. An adapter must check the listing for `**ERROR`, compare the last time-history time with the end time, and check results for non-finite values; the exit code alone is not enough.
- **Threads.** With `-nt 4` on the 4-core container the elastic case took 197 s; with `-nt 1` it took about 1 s. Oversubscription on a shared machine makes OpenMP runs pathological; the adapter should set `-nt` from the run target's `workers` and default to one thread for small models.

### Spec 7 rows covered (from `hm_cfg_files` of the release)

| Spec 7 row | OpenCourant |
| --- | --- |
| Impact and shock | Explicit central differences; rigid walls (`/RWALL/PLANE`, `CYL`, `SPHER`, `PARAL`), contact interfaces `/INTER/TYPE7`, `TYPE24`, `TYPE25` |
| Johnson-Cook flow stress | `/MAT/LAW2` (`PLAS_JOHNS`; Zerilli-Armstrong in the same law), with adiabatic temperature rise from plastic work through `rhoC_p` (all plastic work becomes heat; no fraction field in LAW2) |
| Hensel-Spittel flow stress | `/MAT/LAW103` (`HENSEL-SPITTEL`), with `ETA`, "Heat conversion parameter" (the Taylor-Quinney fraction) |
| Damage and fracture with element removal | `/FAIL/...`: Johnson-Cook, Cockcroft-Latham, Lemaitre, Gurson, FLD, Wierzbicki, Tabulated and more; failed elements are deleted |
| Sheet forming | Shells, `/ADMESH` adaptive refinement for shells only (`ADMESH_STATE_SHELL`, `ADMESH_STATE_SH3N`), FLD failure |
| Friction | Coulomb by default; viscous, Darmstadt, Renard and exponential-decay laws (`Ifric` 0 to 4 on `TYPE7`). No Tresca shear-factor law. Frictional heating fractions `Fheats`, `Fheatm` with thermal contact |

### A second open explicit solver

| Engine | Licence (how read) | Last activity | Explicit | Contact | Element deletion | Python driving | Fit for annex C |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CalculiX ccx 2.22 | GPL-2.0 (annex A note) | 2.22 manual read | `*DYNAMIC,EXPLICIT`; massless contact (`TYPE=MASSLESS`) | Penalty, mortar, massless | Not found in the 2.22 manual | Input files; process | Partial: no erosion; massless contact gives wrong results with large rotations under NLGEOM (manual 6.7.9) |
| Code\_Aster `DYNA_NON_LINE` | GPL-3.0 (reported, annex A) | — | `DIFF_CENTRE`, `TCHAMWA` (R5.05.05) | Yes | Not checked | Command files in Python | Weak: its own advice (U2.06.10) says the operator is not optimised for explicit use and to use it "with the utmost caution" |
| Kratos Multiphysics 10.4.4 | BSD-4-Clause (`kratos/license.txt`, cloned; `License: BSD-4-Clause` in wheel METADATA) | Commit 2026-12-03; PyPI wheels | `ExplicitCentralDifferencesScheme` in StructuralMechanicsApplication | ContactStructuralMechanicsApplication | Not checked | Python API, PyPI wheels | Possible, as a process only: BSD-4-Clause's advertising clause is incompatible with the GPL family |
| MOOSE | LGPL-2.1 (`COPYING`, cloned) | Commit 2026-12-03 | `CentralDifference`, `ExplicitMixedOrder` | `ExplicitDynamicsContactConstraint` | Not found | Input files, Python tools; build from source or conda | Possible; research grade for impact |
| FEBio | MIT (`LICENSE`, cloned) | Commit 2026-12-03 | No (implicit biomechanics) | Yes | No | Files | No |
| EUROPLEXUS | Licensed by CEA and JRC; free version for education and research only (CEA leaflet) | 2026.0 announced | Yes | Yes | Yes | — | No: not open |
| Peridigm | BSD-3-Clause (`LICENSE.md`, cloned) | Commit 2026-02-25 | Peridynamics, explicit | Short-range forces | Bond breaking | Files | Fracture research only |
| PySPH | BSD-3-Clause (`LICENSE.txt`, cloned) | Commit 2026-08-23 | SPH | Particle | Natural | Python | Research only |
| CB-Geo MPM | MIT (`license.md`, cloned) | Commit 2022-10-12 | MPM | — | — | JSON | Dormant |
| LS-DYNA, Abaqus/Explicit, Impetus, Altair Radioss | Proprietary | — | — | — | — | — | Excluded |

No second engine matches OpenCourant's scope (crash-grade contact, element erosion, large material library). Kratos is the nearest general one, MOOSE the nearest under a copyleft-compatible licence.

## Sources

- github.com/OpenCourant/OpenCourant, cloned 2026-12-03 at b86362f3 (2026-11-19): `LICENSE.md`, `COPYRIGHT.md`, `README.md`, `RELEASES.md`, `VERSIONING.md`, `HOWTO.md`, `INSTALL.md`, `EXTLIB_VERSION.json`, `build_linux.sh`, `starter/build_script.sh`, `reader/CMakeLists.txt`.
- `OpenCourant_linux64.zip`, release `latest-20261011`, downloaded 2026-12-03: `licenses/*.txt`, `hm_cfg_files`, binaries inspected with `readelf -d`.
- Mirrors gabrielrussell/OpenRadioss and Lgt2x/OpenRadioss, cloned 2026-12-03.
- CalculiX CrunchiX User's Manual 2.22, <https://www.dhondt.de/ccx_2.22.pdf>, read 2026-12-03: sections 6.7.9, 6.9 (dynamics), 7.63 `*FRICTION`, 7.66 `*GAP HEAT GENERATION`, 6.8.10 Johnson-Cook.
- Code\_Aster R5.05.05 and U2.06.10, <https://docaster-en-codeaster-doc-4113bb35b8213385c636b94f1536856d7f617.gitlab.io/>, read 2026-12-03.
- MOOSE `CentralDifference` and `ExplicitDynamicsContactConstraint` pages, mooseframework.inl.gov, read 2026-12-03.
- EUROPLEXUS: CEA Cadarache leaflet "Fiche marketing EUROPLEXUS", and www-epx.cea.fr news "EPX 2026.0 is out", read 2026-12-03.
- Kratos 10.4.4 wheels from PyPI; github.com/KratosMultiphysics/Kratos cloned 2026-12-03.
- Abaqus Benchmarks Manual 1.3.10 "Impact of a copper rod", <https://ceae-server.colorado.edu/v2016/books/bmk/ch01s03ach29.html>, read 2026-12-03 (Table 1.3.10-2).
- Taylor, G. I. (1948), The use of flat-ended projectiles for determining dynamic yield stress I, Proc. R. Soc. Lond. A 194, 289–299, doi:10.1098/rspa.1948.0081.
- Wilkins, M. L. and Guinan, M. W. (1973), Impact of cylinders on a rigid boundary, J. Appl. Phys. 44, 1200–1206, doi:10.1063/1.1662328.
- Johnson, G. R. and Cook, W. H. (1983), A constitutive model and data for metals subjected to large strains, high strain rates and high temperatures, Proc. 7th Int. Symp. Ballistics, The Hague, 541–547 (no DOI).
- Banerjee, B. (2005), Taylor impact tests: detailed report, C-SAFE-CD-IR-05-001, University of Utah, <https://my.eng.utah.edu/~banerjee/Papers/taylorImpactDetail.pdf>, read 2026-12-03 (test Cu-1: OFHC copper, L0 23.47 mm, D0 7.62 mm, 210 m/s, 298 K, Wilkins and Guinan).
- Lacy, J. M. et al. (2008), INL/CON-08-13727, <https://inldigitallibrary.inl.gov/sites/sti/sti/4074905.pdf>, read 2026-12-03.

## Decision

Proposed (owner to confirm):

- **OpenCourant is annex C's first engine**, run as a separate process through Radioss Block files (`Capabilities.licence` `AGPL-3.0-or-later`, `invocation` `process`), pinned to a formal release once one exists (`v2026.1` or later) by URL and SHA-256.
- **The adapter writes Radioss Block format**, not LS-DYNA keywords, because the block format is the engine's own and its card layouts are machine-readable in `hm_cfg_files`.
- **The adapter's success test** is: starter exit 0, engine exit 0, no `**ERROR` line in `X_0001.out`, last time-history time within one step of the end time, all coordinates finite. Rigid-wall and contact forces are taken as the time derivative of the impulse columns, named by position.
- **Benchmarks for annex C:** (1) elastic bar on a rigid wall, exact one-dimensional answer, tolerance 1 % on force and contact time; (2) Abaqus benchmark 1.3.10 copper rod, perfectly plastic, shortening within 5 % of 13.11 mm, cited as a code-to-code reference; (3) a Taylor test with a measured final length (Wilkins and Guinan 1973, Cu-1) once the published numbers are read from the paper, not from figures.
- **No second explicit engine at first.** Kratos (process only) or MOOSE is the fallback if OpenCourant stalls.

Open questions:

- **Blocking (licence acceptance):** whether Ithax may depend on an engine whose released starter needs Siemens's proprietary `hm_reader`, licensed "solely in connection with OpenRadioss software". Options: (a) accept the released package, the environment manager downloading it with a notice; (b) require a starter built with the open reader, which links but crashes today (see "Tested"), so this waits for upstream work; (c) defer annex C. Recommended default: (a) for development and research trials only, (b) as the condition for shipping annex C; a lawyer confirms before the first public release.
- **Blocking (milestone):** annex C depends on a fork with one main maintainer and no formal release. Recommended default: start annex C only after OpenCourant's first formal release, and re-check upkeep then.
- **Reversible:** element formulation and controls (`Isolid` 24 in the trial) and the minimum-time-step handling for bricks (the listing offers stop, delete or switch to small strain), chosen when the annex spec is written.
- **Reversible:** whether the adapter also accepts LS-DYNA keyword decks for import.

## Tested

`docs/research/spec-6-trials/opencourant/trial_taylor.py`, output in `output.txt`. OpenCourant `latest-20261011` Linux package, Python 3.13 standard library, one OpenMP thread. Quarter model of a rod of length 32.4 mm and radius 3.2 mm, eight-node bricks (`Isolid` 24), symmetry conditions, frictionless rigid plane. Units mm, ms, g.

| Case | Mesh | Quantity | Engine | Known answer | Relative |
| --- | --- | --- | --- | --- | --- |
| Elastic, 1 m/s, ν = 0 | 1,920 bricks | Wall force (slope of impulse) | 251.0591 N | ρcVA = 251.0084 N | +0.0002 |
| | | Contact time | 18.5249 µs | 2L/c = 18.5044 µs | +0.0011 |
| | | Total impulse | 4.5710 N·ms | 2mV = 4.6448 N·ms | −0.0159 (the impact-face nodes start at rest on the wall) |
| Perfectly plastic copper, 227 m/s | 1,920 bricks | Shortening at 80 µs | 13.4451 mm | 13.10 to 13.18 mm (Abaqus 1.3.10) | +0.0256 against 13.11 |
| Same | 15,360 bricks | — | Failed: negative volumes, run stopped at 0.0348 ms but reported "NORMAL TERMINATION" | — | — |
| Johnson-Cook OFHC copper, 227 m/s | 1,920 bricks | Final length at 80 µs | 18.8316 mm | No published value for this geometry found | — |

Run times: 1.8 s, 18.3 s, 65.6 s and 6.1 s. The "widening" (impact-face radius minus 3.2 mm) was 3.8763 mm for the perfectly plastic case; Abaqus's table gives 5.5 to 6.0 mm, and its definition of widening was not stated, so that column is not compared.

Not tried: shells and sheet forming, contact interfaces other than the rigid wall, failure and element deletion, Hensel-Spittel, MPI.

**Open reader.** `run_open_reader.py`, output in `output_open_reader.txt`. The open reader (`libopen_reader_linux64.so`) and the starter were built from commit b86362f3 with gfortran and g++ on Ubuntu 24.04 (`build_script.sh -arch=linux64_gf -release -open_reader -nt=4`; the reader alone took about 8 minutes on 4 cores). The first link failed with four undefined reader functions (`cpp_create_rbodies_from_rigid_parts_`, `cpp_evaluate_rbodies_number_from_rigid_parts_`, `cpp_is_part_with_elements_`, `cpp_get_include_file_by_index`); with the three compatibility options that `starter/CMakeLists.txt` documents for "the in-tree open reader" (`HM_READER_LEGACY_INCLUDE_API`, `HM_READER_LEGACY_PART_API`, `HM_READER_NO_RBODIES_FROM_RIGID_PARTS`) it linked. The resulting starter needs no proprietary library (`readelf -d`: `libopen_reader_linux64.so` and the GNU runtime only). It stopped with `ERROR ID : 760`, "ERROR TRAPPED", exit code 3, on all four trial decks, and in a manual check on the upstream QA deck `BAR2V41B` that the released starter reads; under gdb it is a segmentation fault in `sdi::SelectionBase::SelectionBase` called from `cpp_option_count_` in `write_include_files_list`. The in-tree open reader has fallen behind the starter. Making it work is upstream work, not Ithax's; it decides the licence question above.

The OpenCourant Taylor trial was not rerun after the launch change of 2026-12-04 (review of #303, fourth finding): the engine is no longer installed in this session's container, and the change touches only how the process is started.

Rewritten in Python under `docs/research/trial_children.py` on 2026-12-04, as `run_open_reader.py` (review of #303, fifth finding: a shell driver passed no stop on to what it started). It was not rerun: OpenCourant is no longer installed in this session's container, and the change touches only how each process is started.
