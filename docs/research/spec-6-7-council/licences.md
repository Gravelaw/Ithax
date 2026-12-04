# Council review of specs 6 and 7 v0.3: licences

Reviewer lens: licences. The product is AGPL-3.0-only. Draft at commit `0c7ced9` (branch `specs/spec-6-7-v0.3`): `docs/specs/6-physics-platform.md` and `docs/specs/7-physics-catalogue.md`, with `docs/research/spec-6-transitive-licences.md` and the notes it cites. This is not legal advice. Where a lawyer is needed, the finding says so, and the list at the end collects them.

Rules applied:
- Spec 1, "Engine licence rule" (`docs/specs/1-model-format.md:94`): an engine runs as a separate process through its own input and output files, unless `docs/DECISIONS.md` records its licence as compatible with AGPL-3.0 for a combined work.
- Owner decision F4 (`docs/DECISIONS.md:2391`): separate processes exchanging files; engine code never copied or linked into Ithax; GPL-2.0-only engines usable; legal review deferred.
- Build guide "Known gaps" (`build-guide.md:40`) and conventions (`:97`): each engine licence and each new dependency recorded with its source.
- The spec 5 council's licences report (`docs/research/spec-5-council/licences.md`), whose F8 is the same class as F4 here.

How I checked (2026-12-03 and 2026-12-04, in a scratch folder outside the repository; no downloaded code was run; readers ran with `python3 -I`):
- **PyPI wheels**, each SHA-256 compared with PyPI's digest (all matched): gmsh 4.15.2 `4076a948…108c`; pycalphad 0.12.0 cp313 `5360d9d3…4db2`; symengine 0.15.0 abi3 `30639ad8…9120`; kawin 0.5.0 `9f7a1497…cbaf`; vtk 9.7.2 cp313 `706b3a45…bd1b`; pyvista 0.49.3 `284f09c4…1e63`; lammps 2025.7.22.4.0 `d41e4a01…d6f1`; pyroll-core 3.1.18 `163f3475…2fdb`; ross-rotordynamics 3.2.0 `36ff57f0…0074`; pyroomacoustics 0.10.1 cp313 `c73af58b…f2ad` (and its sdist); cantera 3.2.0 cp313 `52335f69…4365`; KratosMultiphysics 10.4.4 cp313 `ca7e8702…4b00`; KratosMeshingApplication 10.4.4 cp313 `fe5b5504…2964`; damask 3.1.0 `17c4e4b5…4f60`. Read with `zipfile` (licence files, `METADATA`, `RECORD`, `entry_points.txt`), then `readelf -d`, `nm -D` and `strings` on the extracted `.so` files.
- **conda-forge** through `api.anaconda.org/package/conda-forge/<name>/files` (depends, build strings, sha256): `calculix-2.24-pl5321h92dc11e_0` `e372fd70…df4f`, `code-aster-18.1.17-py313_nompi_h85981ab_0` `4440098b…e204`, `su2-8.5.0-py311h97eaa5e_0` `9e645ded…0573` (equal to the note's); each downloaded and unpacked. Dependency lists of every linux-64 build of `code-aster` 18.1, `su2`, `petsc` 3.26, `damask`, `damask-grid`, `damask-mesh`, `mumps-seq` and `libscotch`.
- **Ubuntu 24.04 `.deb`** by `apt-get download`, SHA-256 equal to `apt-cache show`: `libgmsh4.12t64` 4.12.1, `calculix-ccx` 2.21, `lammps` 20240207, `getdp` 3.2.0; their `copyright` files. **OpenFOAM 14** `openfoam14_20261008_amd64.deb` from `dl.openfoam.org`, SHA-256 `99fe066c…0067`, equal to the repository's `Packages` index and to the note; listed with `dpkg-deb -c`.
- **OpenCourant** `OpenCourant_linux64.zip` (release `latest-20261011`, 83,933,903 bytes), SHA-256 `6cb41967…ec94`, equal to the note's. GitHub's API was refused to this session, so no published digest could be read; the match is with the note only.
- **Sources**: CalculiX `ccx_2.24.src.tar.bz2` from dhondt.de (`99fb4f9b…a2e2`, no published digest; equal to the research session's copy); raw files at tags: Kratos `v10.4.4` `kratos/license.txt` and `applications/MeshingApplication/license.txt`; Mmg `v5.8.0`; preCICE `v3.5.0`; `precice/calculix-adapter`; ExaCA and AdditiveFOAM. MatCalc `mc_fe_v2062.tdb` (489,296 bytes, `aa02077e…4865`, equal to the note's). docs.lammps.org "LAMMPS open-source license". npm registry for `@kitware/vtk.js` 38.1.1.
- Dependency closures by `pip install --dry-run --only-binary :all: --report` (nothing installed).

## What checks out

| Statement in the draft | Verified | Note |
| --- | --- | --- |
| Gmsh GPL-2.0-or-later with a linking exception (6:23, 6:192) | Wheel `share/doc/gmsh/LICENSE.txt`: "Version 2 or later, with the following exception … Netgen … METIS … OpenCASCADE … ParaView" | No SPDX id for the exception (F7) |
| CalculiX GPL-2.0-only (6:174) | 1,142 of the 2.24 source files say "Free Software Foundation(version 2)"; 13 say "or later" (headers of `pardiso.h`, `pastix.h`, `spooles.h` and others). Debian `calculix-ccx` copyright: `Files: *` `License: GPL-2`. conda's `about.json` says GPL-2.0-or-later | The count is 1,142, not "about 1,110" (N1) |
| code\_aster GPL-3.0-or-later (6:174) | 1,496 Python files in the nompi package say "either version 3 of the License, or (at your option) any later version". conda says `GPL-3.0-only AND CECILL-C AND Apache-2.0 AND LGPL-3.0-only` | Package carries no GPL text (F12) |
| code\_aster sequential build has no ParMETIS (6:166) | nompi builds depend on `mumps-seq`, `metis`, `libscotch`, no `parmetis`, no `petsc`; `mumps-seq` 5.8.2 depends on `metis` and `libscotch` only; `nm -D lib/libbibcxx.so` shows no `ParMETIS_V3_*`; "PARMETIS" appears only as an option name. Every openmpi build depends on `parmetis >=4.0.3` and `petsc` | Holds only with the build string pinned (F3) |
| SU2 LGPL-2.1-or-later (6:175) | `info/licenses/LICENSE.md` is LGPL 2.1; 14 Python scripts say "GNU Lesser General Public" version 2.1 or later; conda's `about.json` says GPL-2.0-or-later | The licence holds; the "serial build" does not (F1) |
| OpenFOAM 14 has no ParMETIS | The `.deb` holds `lib/dummy/libmetisDecomp.so`, `src/dummyThirdParty/metis`, and real `libscotchDecomp.so`/`libptscotchDecomp.so` (Scotch, CeCILL-C) | |
| OpenCourant AGPL-3.0-or-later; starter needs hm\_reader; engine does not (6:176) | `COPYRIGHT.md` "version 3 or (at your option) any later version"; `readelf -d starter_linux64_gf` NEEDED `libhm_reader_linux64.so`; the four `engine_*` binaries do not; no ParMETIS strings in any of the 8 executables; bundled METIS is Apache-2.0 (`licenses/metis_license.txt`) | Redistribution of hm\_reader (F6) |
| Mmg LGPL-3.0-or-later (6:177) | `src/mmg3d/mmg3d1.c` at `v5.8.0`: "either version 3 of the License, or (at your option) any later version" | Kratos wheel ships Mmg 5.5.1 (F5) |
| Kratos BSD-4-Clause (6:177) | `kratos/license.txt` at `v10.4.4`: four conditions, the third "All advertising materials … must display … This product includes Kratos Multi-Physics technology"; the MeshingApplication file is byte-identical (md5 `0b5300a6…a3f9`); wheel METADATA `License: BSD-4-Clause` | F4, F5 |
| pycalphad MIT; symengine bundles LGPL-3.0-or-later libraries (6:178) | `licenses/LICENSE.txt` MIT; symengine `symengine.libs/` holds `libgmp`, `libmpfr`, `libmpc`, `libflint`, `libzstd`, all NEEDED by `symengine_wrapper.abi3.so` (dynamic); its LICENSE: GMP "LGPL-3 or later … or GPL-2 or later", MPFR and FLINT LGPL-3 or later, LLVM Apache-2.0 with LLVM exception, zstd mentioned once | |
| DAMASK AGPL-3.0-or-later (6:178, 7:79) | Wheel `damask/LICENSE`; `damask/__init__.py` "version 3 of the License, or (at your option) any later version"; classifier AGPLv3+ | conda route pulls ParMETIS (F2) |
| LAMMPS GPL-2.0-only (6:179) | docs.lammps.org: "distributed under the terms of the GNU Public License Version 2 (GPLv2)"; wheel LICENSE is GPLv2; Debian `Files: *` `License: GPL-2`. Run as `lmp` (wheel console script `lmp = lammps.executable:lmp`) | N2 |
| AdditiveFOAM GPL-3.0-or-later, ExaCA MIT (6:182) | AdditiveFOAM README "either version 3 … or (at your option) any later version"; ExaCA `LICENSE` MIT, LLNS 2021 | |
| VTK BSD-3-Clause, PyVista MIT (6:27) | vtk wheel `licenses/LICENSE` (VTK copyright only); pyvista `licenses/LICENSE` MIT | Undeclared third parties (F9) |
| PyRolL BSD-3-Clause (7:141), ROSS Apache-2.0 (7:61), kawin MIT (7:116), pyroomacoustics MIT (7:132), Cantera BSD-3-Clause (6:181) | Each wheel's licence file | Bundled code: N3, N4 |
| MatCalc `mc_fe` ODbL 1.0 / DbCL 1.0 (7:186) | File header lines 24–29: "made available under the Open Database License … individual contents … Database Contents License"; "Copyright holder and editor: Erwin Povoden-Karadeniz" | F10 |
| vtk.js BSD-3-Clause | npm `@kitware/vtk.js` 38.1.1 `license`; its 13 dependencies MIT, BSD-3-Clause, ISC or `(WTFPL OR MIT)` | N7 |

## Findings

### F1. conda-forge has no serial SU2 build; every SU2 8.x on conda-forge compiles ParMETIS in. Severity: **blocking** (for Q3 and annex B's second engine)

- **Location:** spec 6 "Engine installation" table, conda-forge row, "SU2 8.5 (serial build)" (6:160); "The MPI builds of code\_aster and SU2 on conda-forge link it; the sequential ones do not" (6:166); annex B row "SU2 8.5 (serial build)" (6:175).
- **Problem:**
  - Every linux-64 `su2` file on conda-forge, 8.1.0 to 8.5.0 (21 files), depends on `openmpi`. There is no `nompi` or serial variant. 8.5.0 has only `py310` and `py311` builds.
  - ParMETIS is compiled into the binaries, so no dependency pin can remove it.
  - The research trial itself ran this build (`spec-6-annex-b-openfoam.md:101`); evaluation use is within ParMETIS's terms, a user's production use is not.
  - The note's own default was "(a) … if one exists or is built; (c) drop SU2 … if no serial build is available" (`:156`). The spec turned that into a fact.
- **Evidence:** `su2-8.5.0-py311h97eaa5e_0.conda` (sha `9e645ded…0573`): `strings bin/SU2_CFD | grep -c -i parmetis` = 128 ("Distributing ParMETIS coloring."); same for `SU2_CFD_AD`; `nm`/`strings` on `bin/_pysu2.so` show `ParMETIS_V3_PartKway` and `DetermineFEMColorsViaParMETIS`. `readelf -d bin/SU2_CFD`: NEEDED `libmpi.so.40`, no ParMETIS library (it is static). API listing: all 21 linux-64 files list `openmpi`.
- **Fix:**
  - Move SU2 to the "Source build from a pinned tag" row, built with MPI off (`meson … -Dwith-mpi=disabled`), and add a check that the built binaries hold no `ParMETIS_V3_` symbol (F3). Or keep SU2 "not adopted" until such a build is tried.
  - Rewrite 6:166 as: "The MPI builds of code\_aster on conda-forge link ParMETIS; the nompi ones do not. Every SU2 build on conda-forge compiles ParMETIS in, so SU2 is built from source without MPI."
  - Annex B row: "SU2 8.5, built without MPI (not yet tried)".

### F2. DAMASK from conda-forge pulls ParMETIS through PETSc. Severity: **blocking** (for Q3 as written)

- **Location:** "Engine installation", conda-forge row, "DAMASK" (6:160), against "No build that links ParMETIS is installed" (6:166).
- **Problem:**
  - The DAMASK solvers on conda-forge, `damask-grid` and `damask-mesh` 3.1.0, depend on `petsc >=3.26.1,<3.27`.
  - All 96 linux-64 `petsc` 3.26 builds on conda-forge depend on `parmetis >=4.0.3,<4.1`.
  - So the install route named in the spec cannot satisfy the spec's own rule. The DAMASK note did not install DAMASK (the PPA answered 503), so this was not seen.
- **Evidence:** `api.anaconda.org/package/conda-forge/damask-grid/files`: the four latest linux-64 builds (`hc84c03f_2`, `hb303d46_2`, `hda26d8e_2`, `h87c013c_2`) list `hypre`, `petsc >=3.26.1,<3.27.0a0`. `…/petsc/files`: "96 linux-64 petsc 3.26 builds; 96 depend on parmetis". By contrast Ubuntu's `libpetsc-real3.19t64` depends on `libptscotch-7.0` and no ParMETIS (`apt-cache depends`).
- **Fix:** take DAMASK off the conda-forge row. Options for its annex: a source build against a PETSc configured without ParMETIS (PT-Scotch as Ubuntu does), recorded with the check in F3; or a distribution package whose PETSc has no ParMETIS (DAMASK's PPA targets Ubuntu 26.04 and 25.10, `spec-6-annex-e-materials.md:66`). Until one is tried, "DAMASK: install route Open".

### F3. "No ParMETIS build" is a statement, not yet a check. Severity: **should-fix**

- **Location:** 6:166; Q3 (6:258).
- **Problem:**
  - F1 and F2 show the rule failing on two of the four conda-forge engines while the spec says it holds.
  - It can be enforced cheaply, because ParMETIS appears either as a package or as symbols:
    - code\_aster: the solver picks MPI or nompi by build string; an unpinned `code-aster` request can resolve to an `openmpi` build, which depends on `parmetis` and `petsc`.
    - SU2 and the PETSc builds: ParMETIS is static or a dependency.
  - This is the same class as spec 5's undeclared bundled code: a statement about a binary that nobody re-checks when the pin moves.
- **Evidence:** F1, F2; the nompi code\_aster package is clean (What checks out).
- **Fix:** add to "Engine installation" and to the acceptance list:
  - the environment manager pins conda builds by build string (`*nompi*` for code\_aster) and refuses an environment whose solved package list contains `parmetis`;
  - after any install or source build, it scans the engine's ELF files for `ParMETIS_V3_` symbols and refuses the engine if one is found;
  - acceptance row: "An engine environment that contains ParMETIS, as a package or as symbols, is refused, with an issue code."

### F4. The "separate process" for Kratos (and DWSIM) is an Ithax-written program that imports the engine. Severity: **blocking** (for Q5's default "transfer through Kratos"; second finding of this class, guide rule 8)

- **Location:** annex D row "Kratos for field transfer", "Kratos BSD-4-Clause" (6:177); 6:146 "Every annex engine runs as a separate process"; annex H "DWSIM … installed by the user" (6:181) with the note's "a small Python program in DWSIM's environment that loads `DWSIM.Automation` through pythonnet" (`spec-6-annex-h-flowsheets.md:41`).
- **Problem:**
  - Spec 1 and F4 clear an engine run "through the engine's own input and output files".
  - The Kratos wheels have no command-line entry point and no `MainKratos.py` (`RECORD` lists only `.pyi` stubs and `.libs/*.so`; no `entry_points.txt`). The annex D trial drives Kratos with `trial_remesh_transfer.py`, which does `import KratosMultiphysics` (`spec-6-trials/kratos-mmg/trial_remesh_transfer.py:28`).
  - An adapter built the same way is AGPL-3.0-only code running in one process with BSD-4-Clause code. The FSF lists the original BSD licence as incompatible with the GPL family because of the advertising clause; AGPL-3.0 §7 allows attribution notices but not an advertising requirement. The process boundary then sits in the wrong place.
  - DWSIM: an Ithax pythonnet driver would run in one process with EPL-1.0 Ipopt and the ThermoC libraries whose licence is unstated.
  - The spec 5 council raised the same class for OpenSim and Chrono (`spec-5-council/licences.md` F8). Spec 1's rule text was not changed (`1-model-format.md:94`). Rule 8 asks for the class to be fixed once, with a check.
- **Evidence:** Kratos wheel listings above; the trial script; `docs/specs/1-model-format.md:94`.
- **Fix (one helper for the class):**
  - Spec 1's rule says what may run inside the engine's process: (a) the engine's own executable or script, fed files Ithax wrote; or (b) a driver shim kept outside the AGPL work, under a licence chosen to be compatible with the engine (for example BSD-3-Clause), importing nothing from `ithax`. The owner can license such shims, as copyright holder.
  - `Capabilities` gains `driver`: `engine` or `shim:<SPDX>`.
  - A check in `tests/test_conventions.py`: every file under the shim folder carries an SPDX header from an allowed list and imports no `ithax` module; an adapter whose engine licence is not AGPL-compatible must declare `engine` or a shim.
  - Annex D: Kratos stays proposed only with such a shim; code\_aster `PROJ_CHAMP` (driven by its own `.comm` file, GPL-3.0-or-later) needs no shim.
  - A lawyer confirms the shim reading before release.

### F5. Kratos: what BSD-4-Clause and the wheels imply. Severity: **should-fix**

- **Location:** 6:177; the note's "advertising acknowledgement … if Ithax advertises the feature" (`spec-6-annex-d-remeshing.md:86`).
- **Problem:**
  - BSD-4-Clause (confirmed, What checks out). As a process engine under F4 it may be used; it may never be imported into Ithax (F4 above).
  - Its conditions attach to "Redistribution and use". The advertising clause therefore reaches any Ithax material that mentions remeshing or field transfer done by Kratos: release notes, the website, a README feature list. Whether a public spec counts is for a lawyer.
  - The wheels carry no licence file at all, not even BSD-4's text, so the licences page cannot read one from the installed files.
  - `KratosMeshingApplication` 10.4.4 bundles Mmg **5.5.1** (`.libs/libmmg.so.5.5.1`, `libmmg2d`, `libmmg3d`, `libmmgs`; NEEDED by `libKratosMeshingCore.so`), LGPL-3.0-or-later, without the LGPL text. The spec's Mmg row is Mmg 5.8.0 from source. Two Mmg versions would be in use.
  - `libKratosMPICore.so` needs `libmpi.so.12` (not bundled); no ParMETIS found.
- **Evidence:** wheel `RECORD` files; `readelf -d` of the `.libs` files; `kratos/license.txt` at `v10.4.4`.
- **Fix:**
  - Record Kratos's licence as `BSD-4-Clause AND LGPL-3.0-or-later` for the meshing wheel, with the text taken from the source tag, and its pinned SHA-256.
  - Add to the annex D row: "Any Ithax material that names a Kratos-backed feature carries 'This product includes Kratos Multi-Physics technology'."
  - Say which Mmg annex D runs: the standalone 5.8.0 programs, or 5.5.1 inside Kratos.
  - Lawyer: whether the advertising condition binds a project that does not redistribute Kratos.

### F6. OpenCourant: the hm\_reader terms give no right to redistribute, and the release zip has no AGPL text. Severity: **should-fix** (lawyer needed; Q4)

- **Location:** annex C row (6:176); Q4 (6:259); the note's option (a) "for development and research trials" (`spec-6-annex-c-explicit.md:111`).
- **Problem:**
  - `licenses/hm_reader_license.txt` grants only "limited permission to use HMR solely in connection with OpenRadioss software". It says nothing about copying or redistribution. So the right under which OpenCourant redistributes `libhm_reader_linux64.so` (17,805,984 bytes) is not shown. The extlib was "recovered from a community-donated source checkout" (`EXTLIB_VERSION.json`, per the note).
  - The grantor is "SISW Engineering Inc."; the copyright line names "Siemens Industry Software Inc.". The scope is "OpenRadioss software", a name OpenCourant no longer uses; `COPYRIGHT.md` says the project is "not affiliated with or endorsed by Siemens".
  - `libh3dreader.so` and `libh3dwriter.so` carry the same wording (`licenses/h3d_license.txt`).
  - The zip has 2,933 files and 16 under `licenses/`, none of them the AGPL text. `COPYRIGHT.md` points to `LICENSE.md`, which is not in the zip.
  - `COPYRIGHT.md` also says a paragraph was removed from every upstream header. A lawyer should say whether that touches AGPL §7 notices.
  - Q4's default ("only a starter built with the open reader") is right for shipping. But option (a), the environment manager fetching the released zip for trials, still has Ithax's tool fetching a copy whose redistribution right is unknown.
- **Evidence:** the zip (SHA-256 `6cb41967…ec94`), `unzip -l`, the two licence files quoted above, `readelf -d` of the executables.
- **Fix:**
  - Q4: the environment manager never fetches a package containing `libhm_reader` or the H3D libraries, for trials either; a person downloads it by hand for research.
  - The adapter never sets `RAD_H3D_PATH` (no H3D output).
  - The licences page takes OpenCourant's AGPL text from the source tag.
  - Lawyer: redistribution right for hm\_reader; whether an AGPL-3.0-or-later starter dynamically linked to it may be conveyed by anyone but the copyright holder; the header change.

### F7. Gmsh: turning Blossom off does not stop Ithax redistributing it; TetGen/BR has the same "for use in Gmsh" wording. Severity: **should-fix** (lawyer needed; Q2)

- **Location:** 6:51, 6:55 ("`Mesh.RecombinationAlgorithm = 0` … until the lawyer's reading of Blossom's terms"), 6:192, Q2 (6:257).
- **Problem:**
  - Q2 imports Gmsh in-process, so the Gmsh wheel would ship inside the Linux package and the AppImage. Blossom is compiled into `libgmsh.so.4.15` whatever the option. The option changes use, not what Ithax distributes.
  - Blossom's terms (Debian's copyright file): "Free to use for both academic and non-academic work. Concorde license is granted only for use within the Gmsh system." Debian ships it in main, which suggests it is distributable, but that does not settle compatibility with the GPL.
  - `CREDITS.txt` in the wheel: "The TetGen/BR code … is relicensed under the terms of LICENSE.txt for use in Gmsh thanks to a Software License Agreement between Weierstrass Institute … and GMESH SPRL". TetGen/BR is the default 3D Delaunay mesher. The same "for use in Gmsh" question applies when Ithax redistributes it, and it is not on the lawyer list.
  - The exception text has no SPDX id, so `Capabilities.licence` and `licences.json` need a `LicenseRef-`.
- **Evidence:** `General.BuildInfo` in the binary lists `Blossom` and `TetGen/BR`; `strings` finds "%d exact blossoms in %.2f seconds"; Debian `libgmsh4.12t64` exports 220 `CCutil`/`perfect_match` symbols; `CREDITS.txt` lines 81–85 as quoted.
- **Fix:**
  - Q2 lists both Blossom and TetGen/BR for the lawyer.
  - Until answered, either keep Gmsh out of the bundled package (the environment manager installs it into its own environment, which the meshing worker uses), or build a Gmsh without Blossom. The option alone is not a remedy.
  - Record the licence as `LicenseRef-Gmsh` (GPL-2.0-or-later with the Gmsh exception), with the third-party notices of `CREDITS.txt`.

### F8. Bundling pycalphad redistributes NIMS-copyrighted databases; kawin's closure is unrecorded. Severity: **should-fix**

- **Location:** Q2 (6:257); spec 7 "Not redistributable: … the NIMS files, and pycalphad's own `cfe_broshe.tdb`" (7:186); transitive note "kawin 0.5.0 … Needs pycalphad".
- **Problem:**
  - The pycalphad wheel ships 62 database files under `pycalphad/tests/databases/`. Nine say "Copyright (C) NIMS" with no licence (`Al-Mg_Zhong`, `al2o3_nd2o3_zro2`, `alfe`, `alzn_mey`, `crtiv_ghosh`, `cumg`, `cuo`, `nbre_liu`, `pbsn`); `COST507.tdb` says "used freely but on your own risk"; `mc_fecocrnbti.tdb` is ODbL; `cfe_broshe.tdb` has no line. Bundling the wheel ships all of them, which spec 7 itself calls not redistributable.
  - kawin 0.5.0 requires `espei`, which requires `dask[complete]`, `distributed`, `scikit-learn`, `pydantic`, `corner`, `cerberus` (ISC) and `emcee<3`. `emcee` 2.2.1 has only an sdist, so installing kawin probably runs a source build; the binary-only resolver could not resolve kawin.
  - pycalphad 0.12.0 requires `pytest`, `pytest-cov`, `coverage` and `setuptools_scm` at run time.
  - None of these is in Q2 or in a record.
- **Evidence:** wheel listing and headers; `pip … --dry-run --report` (pycalphad closure: 32 distributions; kawin: "ResolutionImpossible" with `--only-binary`, consistent with emcee 2.2.1 having no wheel); PyPI JSON for espei 0.9.1 and emcee 2.2.1.
- **Fix:**
  - The package build prunes `pycalphad/tests/` (and records the pruning, as it does for `_dbm`), or pycalphad and kawin live in an engine environment, not in the bundle.
  - Q2's record lists symengine and its five libraries, espei and its closure, and the run-time test tools.

### F9. `licences.json` would need new "compatible" terms, and its check cannot see undeclared bundled code. Severity: **should-fix** (rule 8: the spec 5 class again)

- **Location:** `packaging/linux/licences.json` "compatible"; `scripts/package_linux.py:170–209`; spec 6 acceptance "the third-party notices the wheels omit" (6:277).
- **Problem:**
  - Bundling the Q2 libraries brings terms not in "compatible": `GPL-2.0-or-later` (needed both for Gmsh and because `licence_terms` splits GMP's `LGPL-3.0-or-later OR GPL-2.0-or-later` and checks each side), `LGPL-3.0-or-later`, the Gmsh `LicenseRef-`, `MIT-CMU` (pillow 13.0.0), `ISC` (cerberus), `BSL-1.0` (Boost in Cantera, utf8cpp in VTK), and whatever VTK's 36 third parties and Cantera's HDF5 need. All are compatible in my reading except the Gmsh questions in F7.
  - The check sees only what a person writes into `distributions[*].bundled`. Undeclared code found in this review alone:
    - Gmsh: OCCT, FLTK, PETSc, MED, Netgen, Mmg, METIS, HXT, Blossom, TetGen/BR (no texts in the wheel);
    - VTK: its third parties (only VTK's own `LICENSE` in the wheel);
    - Cantera 3.2.0: `cantera.libs/` holds HDF5, OpenBLAS, libgfortran, libquadmath, fmt and yaml-cpp, and `_cantera*.so` contains SUNDIALS (30 strings), Eigen (120) and Boost (171), while `License.txt` is Cantera's alone;
    - pyroomacoustics 0.10.1: Eigen (MPL-2.0), nanoflann and pybind11 compiled into `libroom*.so`;
    - Kratos: Mmg 5.5.1 (F5).
  - Spec 5's council found the same class (PySCIPOpt's Ipopt, JuPedSim's CGAL). This is the second time.
- **Evidence:** the lists above; `licences.json` "compatible" has 18 terms, none of those named.
- **Fix:**
  - A build-time scan in `package_linux.py`: any `*.libs/`, `.libs/` or `lib*.so*` file inside an installed distribution that the distribution's `bundled` entries do not name fails the build.
  - A "never compatible" list, checked the same way: `GPL-2.0-only`, `BSD-4-Clause`, the Blossom and SISW `LicenseRef-`s.
  - Add each new term to "compatible" only in the same PR as the record that bundles it.

### F10. ODbL data needs its notices kept and its own file, and Naraghi's CC BY is unconfirmed. Severity: **should-fix** (lawyer needed for the share-alike question)

- **Location:** spec 7 "Licence classes" (7:178–180) and "The Fe–C database" (7:186); spec 6 "Material data" (6:98); Q7 (6:262).
- **Problem:**
  - **Notice stripped.** The trial's converter drops every line starting with `$` (`spec-6-trials/pycalphad/matcalc_dialect.py:30`). In `mc_fe_v2062.tdb` those lines hold the copyright holder (line 21) and the ODbL/DbCL statement (lines 24–28). ODbL §4.2 requires keeping such notices in a Derivative Database. A subset made by that filter would ship without them.
  - **Separate file.** ODbL is "Accepted" with no separate-file condition, while CC BY-SA is. Values taken from an ODbL database into a mixed per-value library would make the library a Derivative Database, and ODbL §4.4 share-alike would then cover all of it. ODbL and CC BY-SA cannot both govern one database.
  - **Produced works.** Results computed from an ODbL database are Produced Works; ODbL §4.3 asks for a notice when they are publicly used. The manifest records each material record's source (6:152), but not that a notice is due.
  - **Naraghi.** 7:186 states "Naraghi et al. (2014, CC BY 4.0)" as fact. The note says the statement came from a crawl, the page answered 403, and "the owner should confirm it in a browser" (`spec-6-annex-e-materials.md:34`). It answered 403 here too.
  - **Provenance.** `mc_fe` collects parameters assessed from earlier literature (its reference list cites Gustafson's Fe–C). Whether TU Wien may license all of them under DbCL is a lawyer question; it is the same for every open TDB.
  - **NIST non-SRD** is "public domain" only in the United States; elsewhere NIST grants a licence with acknowledgement and a change notice (`spec-7-open-material-data.md:24`). The class label should say so.
- **Evidence:** `mc_fe_v2062.tdb` header (sha `aa02077e…4865`); `matcalc_dialect.py:30`; ODbL 1.0 §4.2–4.4.
- **Fix:**
  - 7:178: "ODbL 1.0 with DbCL 1.0, in a separate file under the same licence, with its notices kept"; the library is a set of files, one licence per file.
  - The converter keeps the header comment block verbatim and adds a line naming the conversion; a test checks the shipped file still carries the ODbL statement.
  - The manifest records each database's licence, and results from an ODbL database carry the §4.3 notice.
  - 7:186: "Naraghi et al. (2014; CC BY 4.0 per a crawl, to be confirmed)".
  - Lawyer: the share-alike scope in an AGPL product; DbCL provenance.

### F11. "Textbook form" does not make tables free: Shigley's and Peterson's tables are copyrighted too. Severity: **should-fix** (lawyer needed)

- **Location:** spec 7 "Machine elements" (7:161), the shaft row "Goodman family, Peterson factors" (7:167), Q7 "calculators from paid standards in textbook form only" (6:262).
- **Problem:**
  - The rule forbids tables from paid standards. But the calculators rest on tabulated factors from copyrighted textbooks: Lewis form factors, AGMA-style geometry and dynamic factors as Shigley prints them, Peterson's stress-concentration charts. Copying a textbook's table or digitising its charts is the same act the rule forbids for a standard. In the EU, the database right may also apply.
  - The note read the worked examples from third-party copies of Shigley (pdfcoffee, scribd and others; `spec-7-machine-elements.md:108`). The plan to re-read them from a purchased copy is right. Those URLs should not become the cited source in a record.
- **Fix:**
  - 7:161: "Calculators implement formulas. A tabulated factor comes from a closed form published under an open licence, from a calculation Ithax documents, or from the user; no table or chart is copied from a standard or a textbook."
  - Worked-example values used as test data are facts; cite the edition and page of a purchased copy.
  - Lawyer: whether short factor tables count as protected expression or as a protected database.

### F12. The licences acceptance row cannot read licences "from its files", and it disagrees with spec 3. Severity: **should-fix**

- **Location:** acceptance "The licences page lists every engine the environment manager installed, with the licence read from its files" (6:277).
- **Problem:**
  - Installed files are often wrong or missing:
    - the code\_aster nompi package's only `info/licenses/codeaster-LICENSE.txt` is conda-forge's BSD-3-Clause recipe licence ("Copyright (c) 2015-2022, conda-forge contributors"), plus HOMARD's LGPL-3 text; it holds no GPL text;
    - conda metadata is wrong for CalculiX, code\_aster and SU2 (the transitive note's own table);
    - the Kratos wheels hold no licence file; the OpenCourant zip holds no AGPL text.
  - A page that reads installed files would show code\_aster as BSD-3-Clause.
  - Spec 3 already says `GET /v1/licences` takes an engine's licence from its adapter's `Capabilities` (`3-desktop-app.md:144`).
- **Fix:** "The licences page lists every engine the environment manager installed, with the licence its adapter records (reviewed from the engine's source files, the file named in the record), and the licence text taken from the pinned source." Name the reviewed file in each adapter's licence record.

### N1. Small corrections to licence statements. Severity: **note**

- CalculiX 2.24: 1,142 files say "(version 2)" and 13 say "or later". Use the counted numbers, with the version.
- preCICE "LGPL-3.0" (6:30, 6:192) is a deprecated SPDX id. `LICENSE` at `v3.5.0` is the LGPL 3 text and `src/precice/Participant.hpp` has no header. Record `LGPL-3.0-only`, the conservative reading; both are compatible with AGPL-3.0.
- `precice/calculix-adapter` README: "modified CalculiX files (licensed under GPLv2 or later) and additional adapter-specific files (GPLv3). As a whole, this project is licensed under GPLv3." With CalculiX GPL-2.0-only, `ccx_preCICE` combines GPL-2.0-only and GPL-3.0 code, which the licences do not allow. Add that to 6:121 as a second reason not to install it.

### N2. LAMMPS: a third-party wheel, and LGPL-3 Colvars in a GPL-2.0-only program. Severity: **note**

- The PyPI `lammps` wheel is built by a third party (`Project-URL: repository, https://github.com/njzjz/lammps-wheel`), not by the LAMMPS developers. It bundles libjpeg (IJG terms), libgomp, libgfortran and libquadmath, and needs the `mpich` wheel's `libmpi.so.12`.
- Debian's copyright lists `lib/colvars/*` as LGPL-3; LGPL-3.0 code cannot be combined into a GPL-2.0-only program. This is upstream's issue. Run as a process and never redistributed, it does not reach Ithax. Name the wheel's builder in the record.

### N3. ROSS pulls a REFPROP loader. Severity: **note**

- ROSS 3.2.0 requires `ccp-performance`, which requires `ctREFPROP`, whose PyPI licence field is the "NIST Software Licensing Statement"; this is the source of the `librefprop.so` probe the note saw. REFPROP is a paid NIST database. Ithax must never supply or point to it. ROSS also bundles IBM Plex fonts (OFL-1.1) and three.js (MIT); process only, so no effect.

### N4. kawin's and pyroomacoustics's invocation is inconsistent across the specs. Severity: **note**

- 6:146 says every annex engine runs as a process unless a later record allows import; Q2 proposes importing kawin, which spec 7 calls "an engine" (7:116). Say which.
- Spec 7's pyroomacoustics row (7:132) has no invocation, and Q2 omits it and Cantera, which the transitive note proposes to import. Add both to Q2 or mark them process.

### N5. Front end. Severity: **note**

- vtk.js 38.1.1 brings `spark-md5` `(WTFPL OR MIT)`; record the MIT election in `third-party.json`. `d3-scale` is ISC.

### N6. Not re-verified here. Severity: **note**

- DWSIM 9.0.5 (783 MB unpacked) and its `licencas.txt`; Elmer's module headers; IDAES's `get-extensions` binaries (they include HSL solvers under their own terms, to read when IDAES is tried); Yade's CGAL. I relied on the notes for these.

## Where a lawyer is needed

- F4: whether a permissively licensed shim in the engine's process keeps AGPL code and BSD-4 (Kratos) or EPL (DWSIM's Ipopt) apart; the same question as spec 5's F8.
- F5: whether Kratos's advertising clause binds Ithax, which does not redistribute Kratos, and what counts as advertising material.
- F6: the right to redistribute hm\_reader and the H3D libraries; conveying an AGPL starter linked to them; the header paragraph removed from AGPL files.
- F7: Blossom's "only for use within the Gmsh system" and TetGen/BR's "for use in Gmsh", when Ithax redistributes the Gmsh wheel.
- F10: the scope of ODbL share-alike for a database shipped inside an AGPL product; DbCL provenance of assessed parameters; COST 507's "used freely".
- F11: tables in textbooks and standards; the EU database right for coefficient tables in paywalled papers (Q7).
- Carried over: ACM Algorithm 584 in CalculiX; DWSIM's bundled parts; the CeCILL-C reading from spec 5. Spec 1 already requires a lawyer to confirm the whole rule before the first public release.
