# Spec 6 annex A research: code_aster as the cross-check engine

## Question

Owner decision F18 proposes code_aster as a second structural engine, to cross-check CalculiX (issue #122). How does it install, under which licence, with what bundled code, how is it driven, does it reproduce the annex A cantilever, and what does it offer annex E (metallurgy and hardness)?

## Finding

Read and run on 2026-12-03.

- **Install routes.**

  | Route | What it gives | Status from the research container |
  | --- | --- | --- |
  | conda-forge `code-aster` | 18.1.17 (uploaded 2026-11-29), linux-64 and win-64; two variants per Python: `*_openmpi_*` and `*_nompi_*` | Installed with micromamba 2.10.0 in 32 s (MPI variant, 1.2 GB) and 9 s (sequential variant, 881 MB, 74 packages). Earlier lines 14.x to 17.3.17 are also on the channel |
  | salome_meca container (EDF) | code_aster with the SALOME platform as an Apptainer/Singularity image, from code-aster.org "Download/salome_meca"; the CSMA 2026 paper reports salome_meca 2025 released early 2026 and stable code_aster 17.4 released January 2026 | Not tried: several GB, a GUI platform, and code-aster.org redirects; not needed for a solver adapter |
  | Debian/Ubuntu packages | None in Ubuntu 24.04 | Not available |
  | PyPI | No `code-aster` wheel | Not available |
  | Source (gitlab.com/codeaster/src) | Build with waf | gitlab.com answered 429 from the container; not tried |

  conda-forge is the route an environment manager can automate: one command, no root, pinned by build string and SHA-256.

- **Licence of code_aster itself.** The Python sources carry "GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version" (1,499 files under `site-packages/code_aster`, header read in `code_aster/__init__.py`, "Copyright (C) 1991 - 2026 - EDF"). So code_aster is **GPL-3.0-or-later**. The conda-forge metadata says `GPL-3.0-only AND CECILL-C AND Apache-2.0 AND LGPL-3.0-only`, and the package's `info/licenses/dep-licenses/codeaster-LICENSE.txt` is in fact the recipe's BSD-3-Clause text, not code_aster's licence: the metadata is not a reliable source here. The Fortran sources were not read (only compiled libraries are installed).
- **Bundled and linked code (conda-forge 18.1.17).**

  | Component | Licence (conda metadata or file read) | In which variant |
  | --- | --- | --- |
  | MUMPS 5.8.2 | CECILL-C | both (`mumps-mpi` or `mumps-seq`) |
  | Scotch 7.0.11 | CECILL-C | both (PT-Scotch only in MPI) |
  | METIS 5.1.0 | Apache-2.0 | both |
  | **ParMETIS 4.0.3** | `LicenseRef-ParMETIS`; `info/licenses/LICENSE.txt` read: "can be freely used for educational and research purposes by non-profit institutions and US government agencies only. Other organizations are allowed to use ParMETIS only for evaluation purposes ... may not be sold or redistributed without prior approval" | **MPI variant only**; `libbibcxx.so` and `libbibc.so` list `libparmetis.so` as NEEDED (readelf) |
  | PETSc 3.26.2, SLEPc, hypre, SuperLU_dist | BSD-2-Clause, Apache-2.0, BSD-3-Clause | MPI variant only |
  | MFront / TFEL 5.1.0 | GPL-3.0-only (conda); `share/doc/tfel` also ships CeCILL-A texts | both |
  | MGIS 3.1 | LGPL-3.0-or-later AND CECILL-C | both |
  | MED 4.2, MEDCoupling 9.16.0 | LGPL-3.0-only, LGPL-2.1-or-later | both |
  | HOMARD | LGPL-3.0 (`homard-LICENSE.txt`) | both |
  | MISS3D 6.7 | CECILL-C | both |
  | HDF5 2.2.0, OpenBLAS | BSD-3-Clause | both |

  The ParMETIS terms forbid commercial use and redistribution without approval, and are not compatible with the GPL. The sequential variant (`nompi`) depends on `metis` only and contains no ParMETIS, PETSc or MPI (`conda-meta` listing). CECILL-C is a LGPL-like licence, and LGPL-3.0 and GPL-3.0 components combine with GPL-3.0-or-later code_aster.
- **Invocation.** `run_aster job.export` (or `run_aster job.comm`). The `.export` file names the command file (`.comm`, Python), the mesh (MED, logical unit 20) and result units. By default run_aster works in `/tmp/run_aster_*`; `--workdir <run folder>/work` keeps everything inside the run folder (the "engines write only inside their run folder" rule). Exit code 0 on success, 1 on error; the message file `job.mess` holds `<EXCEPTION> <MODELISA6_96>`-style messages in French or English (`DEBUT(LANG='EN')` sets the language) and a final `DIAGNOSTIC JOB : <S>_ERROR`. Example from the first trial run: a face load on faces not in the model gave `<EXCEPTION> <MODELISA6_96> les 4 mailles imprimées ci-dessus n'appartiennent pas au modèle` (the model must include the boundary faces, `AFFE_MODELE(... TOUT='OUI')`). code_aster can also be imported in Python (`import code_aster`); GPL-3.0-or-later combines with AGPL-3.0 under GPL-3.0 section 13, but a separate process is still proposed (fault isolation, a resident process of about 350 MiB, global state).
- **Input from Gmsh.** The Gmsh wheel writes MED (`gmsh.write("mesh.med")`); physical-group names arrive as `GROUP_MA` names unchanged (`clamped_end`, `loaded_end` in the trial), and `DEFI_GROUP(CREA_GROUP_NO=...)` derives node groups. So the named-region path is the same as for CalculiX: Gmsh physical groups.
- **Resources.** About 2 s and 353 MiB resident for the smallest run (start-up of the Python supervisor and the libraries), against 0.14 s and 16.1 MiB for ccx 2.21 on the same mesh. code_aster is the heavier engine for small models.
- **Structural catalogue (from the installed command catalogue `code_aster/Cata`).** Contact `DEFI_CONTACT` with `FORMULATION` discrete or continuous and `FROTTEMENT` `COULOMB`; modal and buckling `CALC_MODES` (`TYPE_RESU` `DYNAMIQUE` or `MODE_FLAMB`); harmonic and transient `DYNA_VIBRA` (`TYPE_CALCUL` `HARM` or `TRAN`, `BASE_CALCUL` physical or modal) and `DYNA_NON_LINE`; beams `POU_D_E`, `POU_D_T`, `POU_D_TG`, trusses `BARRE`, shells `DKT`, `COQUE_3D`, composites `DEFI_COMPOSITE`; behaviours include `VMIS_ISOT_TRAC`, `VMIS_CINE_LINE`, `VMIS_JOHN_COOK`, `NORTON`, `NORTON_HOFF`, `LEMAITRE`, `ELAS_HYPER`, `ELAS_HYPER_VISC`, `VISC_MAXWELL`; fatigue `POST_FATIGUE`, wear `POST_USURE`. These are catalogue names, not tested.
- **Metallurgy (annex E).**
  - `CALC_META` computes phase proportions from a thermal result (`EVOL_THER`) and an initial state. `COMPORTEMENT` `RELATION` is `ACIER` (law `WAECKEL`), `ZIRC` (law `EDGAR`) or `ACIER_REVENU` (tempering, law `JMA`) (`Cata/Commands/calc_meta.py`; manual U4.85.01; the Waeckel model is in R4.04.01).
  - The Waeckel model needs a continuous-cooling transformation (CCT, French TRC) diagram entered with `DEFI_TRC` (`HIST_EXP` experimental cooling histories, `TEMP_MS` with Koistinen–Marburger constants `AKM`, `BKM`, austenite grain size `GRAIN_AUST`) (`Cata/Commands/defi_trc.py`).
  - Hardness: `DEFI_MATERIAU` `DURT_META` gives per-phase hardness `F1_DURT` to `F4_DURT` (optional `F5_DURT`, `F6_DURT`) and `C_DURT` (austenite); `CALC_META` options `DURT_ELNO` and `DURT_NOEU` give the mixture hardness (`Cata/Commons/c_nom_cham_into.py` lines 429–430, `Cata/Commands/defi_materiau.py` line 3182).
  - Mechanical laws with phase changes: `META_P_*` (plastic) and `META_V_*` (viscoplastic) with isotropic (`IL`, `INL`) or kinematic (`CL`) hardening, transformation plasticity (`_PT`) and restoration (`_RE`) (`Cata/Commons/c_relation.py`).
  - So the annex E end-quench benchmark needs a CCT diagram and per-phase hardness for one steel; the data, not the engine, is the gap (spec 7, "Data is the real gap").

## Sources

- conda-forge API, <https://api.anaconda.org/package/conda-forge/code-aster>, read 2026-12-03 (versions, build strings, SHA-256, dependencies).
- Installed package files under the scratch environments: `site-packages/code_aster/__init__.py` header; `conda-meta/*.json`; `info/licenses` of `code-aster-18.1.17-py312_openmpi_h13590db_0.conda` and `parmetis-4.0.3-h3a7d728_1009.conda`; `readelf -d lib/libbibcxx.so lib/libbibc.so`.
- code_aster command catalogue in the installed package: `Cata/Commands/calc_meta.py`, `defi_trc.py`, `defi_materiau.py`, `calc_modes.py`, `dyna_vibra.py`, `defi_contact.py`, `affe_modele.py`; `Cata/Commons/c_relation.py`, `c_nom_cham_into.py`.
- code_aster manual U4.85.01 (CALC_META), copies at <https://ericca.uqtr.ca/fr14.4/man_u/u4/u4.85.01.pdf> and <https://docaster-en-codeaster-doc-4113bb35b8213385c636b94f1536856d7f617.gitlab.io/manuals/man_u/u4/u4.85.01/Op_randes.html>, found 2026-12-03 (search result pages; not read in full).
- Container route: <https://github.com/codeaster/container>, <https://sourceforge.net/p/codeaster/src>; CSMA 2026 paper <https://csma2026.sciencesconf.org/689811/document> (stable 17.4 in January 2026, salome_meca 2025), search results read 2026-12-03, not opened.
- Beam formulas: as in `spec-6-annex-a-calculix.md` (Euler–Bernoulli, Cowper 1966 doi:10.1115/1.3625046, Blevins 1979 table 8-1).

## Decision

Proposed (owner to confirm with the annex A spec):

- **code_aster is the cross-check engine for annex A and the metallurgy engine for annex E**, run as a separate process (`run_aster --workdir <run folder>/work job.export`); `Capabilities.licence` `GPL-3.0-or-later`, `invocation` `process`, `distribution` empty (a conda package, not a Python distribution).
- **Install the sequential conda-forge build only**: `code-aster=18.1.17=py312_nompi_heb57605_0`, <https://conda.anaconda.org/conda-forge/linux-64/code-aster-18.1.17-py312_nompi_heb57605_0.conda>, SHA-256 `60583e50d38a5afe9104795db4f1156783cfb0c70f1980679bc258aac3cf03fd` (47,951,750 bytes, uploaded 2026-11-29). The environment manager checks that the solved environment contains no `parmetis` package.
- **Mesh exchange through MED written by Gmsh**, groups named after the regions.
- **Cross-check tolerance** for the annex A benchmarks: the two engines within 0.5 % of each other on the same mesh, besides each within its benchmark tolerance (trial: 0.00 % to 0.27 %, below).

Open questions:

- **Blocking (licence acceptance):** the conda-forge MPI build of code_aster links ParMETIS, whose licence forbids commercial use and redistribution. Options: (a) sequential build only, no MPI parallelism in code_aster (recommended default; CalculiX is the production engine and code_aster a cross-check); (b) build code_aster with MPI but without ParMETIS (PT-Scotch only) and host the package ourselves; (c) accept ParMETIS for non-commercial users only. Default (a) from the annex A spec date unless the owner chooses otherwise.
- **Reversible:** which code_aster line to pin. conda-forge carries 18.1 (development numbering) and 17.3.17; EDF's stable line is reported as 17.4 (January 2026) and is not on conda-forge. The trial used 18.1.17.
- **Reversible:** whether the cross-check runs on every benchmark in CI or on demand in the app ("Check with a second engine").
- **Reversible:** the annex E data (a CCT diagram and per-phase hardness for one openly published steel) is for the annex E research note.

## Tested

`docs/research/spec-6-trials/code-aster/trial_cantilever_aster.py`, output in `output.txt`. code_aster 18.1.17 sequential build from conda-forge (micromamba 2.10.0), Gmsh 4.15.2, Python 3.12 (code_aster) and 3.13 (Gmsh).

- **Case.** The CalculiX cantilever: L = 100 mm, 10 × 10 mm, E = 210000 MPa, ν = 0.3, 100 N end load as a uniform face traction on `loaded_end`, all displacements held on `clamped_end`; plus the first two frequencies of the same cantilever (`CALC_MODES`, ρ = 7.85e-9 t/mm³). Known: Euler–Bernoulli 0.190476 mm, Timoshenko (k = 0.8497) 0.191933 mm, f1 (Euler–Bernoulli) 835.51 Hz.

  | Mesh | Nodes | Mean tip deflection (mm) | vs Euler–Bernoulli | CalculiX, same mesh size | Frequencies (Hz) | vs EB | Wall, peak RSS |
  | --- | --- | --- | --- | --- | --- | --- | --- |
  | HEXA20, 5 mm | 621 | 0.189946 | −0.28 % | 0.190130 (C3D20R) | 834.79, 834.79 | −0.09 % | 2.2 s, 353 MiB |
  | HEXA20, 2.5 mm | 3665 | 0.190416 | −0.03 % | 0.190467 (C3D20R) | 833.41, 833.41 | −0.25 % | 3.9 s, 421 MiB |
  | TETRA10, 5 mm | 998 | 0.190178 | −0.16 % | 0.190178 (C3D10) | 834.10, 834.25 | −0.17 % | 2.1 s, 355 MiB |
  | TETRA10, 2.5 mm | 6602 | 0.190427 | −0.03 % | 0.190432 (C3D10, 6598 nodes) | 833.36, 833.37 | −0.26 % | 4.7 s, 442 MiB |

  On the identical 5 mm tetrahedral mesh the two engines agree to the six digits printed, although the load was applied differently (face traction here, distributing coupling in CalculiX). The hexahedral difference (0.1 % at 5 mm) is CalculiX's reduced integration (C3D20R) against code_aster's full integration. The 2.5 mm tetrahedral meshes differ by four nodes because the CalculiX trial re-imports the geometry from STEP.
- **Not tried:** contact, plasticity, the MPI build's parallel run, `CALC_META`, and the salome_meca container.

The code\_aster cantilever trial was not rerun after the launch change of 2026-12-04 (review of #303, fourth finding): the engine is no longer installed in this session's container, and the change touches only how the process is started.
