# Spec 6 research: Annex B, fluid flow and coupled heat transfer (OpenFOAM line, SU2, Code\_Saturne)

## Question

Spec 6 lists OpenFOAM for annex B with "line to choose: Foundation or ESI", SU2 as the second engine, and leaves both licences unverified. Its research item asks which line the annex I solvers need, which installs under WSL, and whether both can coexist. This note answers:

1. What the current releases of each OpenFOAM line are, their licences, and how each installs on Ubuntu 24.04.
2. Whether both lines can be installed on one machine.
3. Whether an adapter can drive OpenFOAM from Python as a separate process (write dictionaries, run `blockMesh` and the solver, read `postProcessing`), and whether the results match known answers: plane Poiseuille flow and the lid-driven cavity at Re = 100 against Ghia, Ghia and Shin (1982).
4. How OpenFOAM reports errors.
5. How a Gmsh mesh with named physical groups becomes an OpenFOAM mesh with named patches.
6. SU2 and Code\_Saturne: versions, licences, installation, and a small SU2 run.
7. Which spec 7 rows for annex B hold.

The annex I solvers are covered in `spec-6-annex-i-manufacturing.md`, coupling in `spec-6-coupling-precice.md`.

## Finding

Read on 2026-12-03.

### The two OpenFOAM lines

| | Foundation (openfoam.org) | ESI / OpenCFD (openfoam.com) |
| --- | --- | --- |
| Current release | OpenFOAM 14, released 14 July 2026 (`README.org` in OpenFOAM-14, dated "14th July 2026"; openfoam.org Windows page). Ubuntu package `openfoam14` 20261008 is the newest build in the noble index | v2606, "the June 2026 release" (openfoam.com news page). Releases each June and December (v2406, v2412, v2506, v2512, v2606). In the noble apt index read today the only `openfoam2606` build is `2606.0~rc2-1`; `openfoam2512` is at `2512.0-2` |
| Licence | GPL-3.0-or-later. Read in `/opt/openfoam14/COPYING` (GPL v3 text), the `README.org` ("either version 3 of the License, or (at your option) any later version") and `/usr/share/doc/openfoam14/copyright`, which also says "The work includes shared object libraries from Scotch and PT-Scotch" | GPL-3.0-or-later: `/usr/share/doc/openfoam2512/copyright` says `License: GPL-3+` for all files listed |
| Ubuntu route | Signed apt repository: key `https://dl.openfoam.org/gpg.key` (fingerprint 678184F120A87A475F6569726C0DAC728B29D817), source `http://dl.openfoam.org/ubuntu main` (the Foundation's own instruction uses `http`); packages for jammy (9 to 14), noble (11 to 14) and resolute (13, 14) | Repository set up by `https://dl.openfoam.com/add-debian-repo.sh`, source `https://dl.openfoam.com/repos/deb <codename> main`; packages for jammy and noble from 1912 to 2606 |
| Where it goes | `/opt/openfoam14` (703 MB by `du`) | `/usr/lib/openfoam/openfoam2512` (335 MB by `du`) |
| Environment | `source /opt/openfoam14/etc/bashrc` | `source /usr/lib/openfoam/openfoam2512/etc/bashrc` |
| Solver interface | One executable, `foamRun -solver <module>`, set by `solver` in `controlDict`; the old names (`simpleFoam`, `pimpleFoam`, `interFoam`, `buoyantFoam`) are scripts that print what replaced them; `chtMultiRegionFoam` is replaced by `foamMultiRun` | Classic solver executables (`simpleFoam`, `interFoam`, `chtMultiRegionFoam`), set by `application` in `controlDict` |
| Dictionary names (laminar case) | `constant/physicalProperties` (`viscosityModel constant; nu ...`), `constant/momentumTransport` | `constant/transportProperties` (`transportModel Newtonian; nu ...`), `constant/turbulenceProperties` |
| Windows | WSL 2 with Ubuntu, installing the Ubuntu package inside it (openfoam.org/download/windows: "specifically for WSL version 2 (not v1)") | WSL 2 with the same Ubuntu repository; Docker images; a native Windows build is not covered here |
| Ubuntu's own package | `openfoam` 1912.200626-2build3 in noble universe: ESI v1912 from 2020, too old for either line's current solvers | |

- **The `.deb` files are served from SourceForge.** `dl.openfoam.org` and `dl.openfoam.com` both redirect package downloads to `downloads.sourceforge.net`. With an `https://` apt source, apt refuses the redirect to `http://downloads.sourceforge.net/...` ("Redirection from https to 'http://...' is forbidden"); the Foundation's own instruction uses an `http://` source, where the redirect is allowed and integrity rests on the repository's GPG signature. Fetching the `.deb` over `https://downloads.sourceforge.net/...` and checking its SHA-256 against the signed `Packages` index also works; that is how this trial installed both lines.
- **Both lines coexist.** Both were installed in the research container in separate prefixes and each ran a case with its own environment, captured by sourcing its `bashrc` in a child shell (`trial_esi_coexist.py`). The two `bashrc` files set the same 18 `WM_*`/`FOAM_*` variables to different values, so they must never be sourced in one shell; an adapter captures each line's environment once and passes it to its subprocesses.
- **One adapter cannot write one case for both lines.** The dictionary names, the solver selection (`solver` against `application`) and the sampled-set type (`points` against `cloud`) differ, and a Foundation `foamRun` given the ESI case stops with "solver not specified in the controlDict or on the command-line". Supporting both lines means two translators.

### Which line the other parts need

| Needs | Line and release | Source |
| --- | --- | --- |
| AdditiveFOAM 2.0.0 (annex I) | Foundation OpenFOAM-14 only; its `etc/bashrc` checks `WM_PROJECT_VERSION` = 14 | README and CHANGELOG read on GitHub; see annex I note |
| laserbeamFoam | Foundation OpenFOAM-10 (a branch for OpenFOAM-6) | README |
| beamWeldFoam | Foundation OpenFOAM 6 | Readme.md |
| directChillFoam | Foundation OpenFOAM 9 ("A working installation of OpenFOAM 9", documentation "OF9.0.2") | blebon.com/directChillFoam |
| OpenFOAM-preCICE adapter for preCICE v3 | ESI only ("only the default variant of the adapter for the OpenCFD / ESI is available"); Foundation versions 4 to 10 are "secondary, consider experimental" and only for older adapter releases | precice.org OpenFOAM support page, updated 09 Sep 2026 |

So the annex I solvers are all Foundation-line codes, and only AdditiveFOAM is on the current Foundation release; the preCICE coupling path is ESI-only. No single line covers both.

### Driving OpenFOAM from Python: trial results

`trial_openfoam.py` writes every dictionary from Python, runs `blockMesh` and `foamRun -solver incompressibleFluid` (steady, SIMPLE, laminar, second-order linear schemes) as subprocesses with the captured environment, and reads the `sets` function object's raw `.xy` files. Wall time and peak memory come from `os.wait4` on each child. OpenFOAM 14 (build `linux64GccDPInt32Opt`), 4 cores, one process per run.

**Plane Poiseuille flow.** Channel h = 0.01 m, L = 0.2 m, uniform inlet Um = 0.01 m/s, ν = 1e-5 m²/s (Re based on h = 10). Known answer: u = 6 Um (y/h)(1 − y/h), so u_max = 1.5 Um, and kinematic dp/dx = −12 ν Um / h².

| Cells across | Cells | Iterations | Centreline u (m/s) | Rel. error | Δp from x = 0.10 to 0.18 (m²/s²) | Rel. error | foamRun wall | Peak RSS |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10 | 1000 | 114 | 0.01470588 | −1.961e-02 | 9.41176470e-04 | −1.961e-02 | 0.25 s | 125.6 MB |
| 20 | 4000 | 127 | 0.01492537 | −4.975e-03 | 9.55223881e-04 | −4.975e-03 | 0.60 s | 131.0 MB |
| 40 | 16000 | 145 | 0.01498127 | −1.248e-03 | 9.58801498e-04 | −1.248e-03 | 2.31 s | 155.6 MB |

The error falls by four for each halving of the cell size: second order, as expected. Exact value 9.60000000e-04.

**Lid-driven cavity, Re = 100.** Side 0.1 m, lid 1 m/s, ν = 1e-3 m²/s. Reference: Ghia, Ghia and Shin (1982), Table I, u on the vertical centreline, Re = 100 column, 17 points. The values were taken from the transcription in the public gist `ivan-pi/3e9326d18a366ffe6a8e5bfda6353219` (`ghiau.txt`, which cites the paper) and copied by script into `ghia_u_re100.txt`; the NASA NPARC cavity archive and the MFiX V&V manual (FLD03) cite the paper but do not tabulate it. No citable open transcription of Table II (v on the horizontal centreline) was found, so v was not compared. Points sampled with `cellPoint` interpolation.

| Mesh | Iterations | foamRun wall | Peak RSS | Max \|u − u_Ghia\| / lid |
| --- | --- | --- | --- | --- |
| 32 × 32 | 160 | 0.40 s | 125.4 MB | 0.0043 |
| 64 × 64 | 520 | 2.11 s | 130.9 MB | 0.0048 |
| 128 × 128 | 1850 | 31.18 s | 155.9 MB | 0.0048 |
| ESI v2512 `simpleFoam`, 64 × 64 | 520 | 3.44 s | 67.5 MB | 0.0048 |

At 128 × 128 the largest differences are near the lid (+0.00481 at y/L = 0.8516) and at the centre (u = −0.20874 against −0.20581). The difference does not fall with refinement, which is expected: Ghia's values come from a 129 × 129 grid and are given to about this accuracy. The ESI line on the same 64 × 64 case gives the same iteration count and the same maximum difference.

**Errors.** Both failures tried exit with code 1 and print a block that starts with `--> FOAM FATAL IO ERROR:` (dictionary errors, with file and line: "Point label 1 out of range 0..0 in block hex ... file: .../system/blockMeshDict!blocks at line 8.") or `--> FOAM FATAL ERROR:` (other errors: `cannot find file ".../0/p"`). The block names the C++ function and source file. An adapter can map exit code ≠ 0 to a failed run and quote the lines after `FOAM FATAL` in the run issue. Missing keywords in `controlDict` are also fatal IO errors that name the keyword ("keyword deltaT is undefined ..."), even for a mesh converter.

**Cost.** OpenFOAM's own processes peaked at 125 to 156 MB on these meshes (up to 16 384 cells), 262 MB for 135 917 tetrahedra. Installation: `/opt/openfoam14` 703 MB plus build tools it depends on (`g++`, `flex`, `libopenmpi-dev`, `make`, `gnuplot`), since the package can compile user code with `wmake`.

### Meshes from Gmsh

`trial_gmsh_to_foam.py` builds a square duct (0.1 × 0.01 × 0.01 m) with the Gmsh 4.15.2 Python API (PyPI `gmsh`, `License: GPLv2+` in its metadata), with physical groups `inlet`, `outlet`, `walls` (surfaces) and `fluid` (volume), writes MSH 2.2 ASCII and runs `gmshToFoam`.

- `gmshToFoam` in OpenFOAM 14 reads MSH format versions 1 and 2 only (`readMeshFormat` in `gmshToFoam.C`); Gmsh must be told `Mesh.MshFileVersion = 2.2`.
- **Each named surface physical group becomes a patch with that name** ("Patch 0 gets name inlet", ...), all of type `patch`; each volume physical group becomes a `cellZone` with its name. Wall patches must then be set to type `wall`, done here with `foamDictionary constant/polyMesh/boundary -entry entry0/walls/type -set wall`. `checkMesh` printed "Mesh OK." for both meshes.
- `gmshToFoam` needs a `system/controlDict` with at least `startTime`, `endTime`, `deltaT`, `writeControl` and `writeInterval`.
- Known answer: fully developed laminar flow in a square duct has a Darcy friction factor f·Re = 56.91 (Shah and London, 1978), so kinematic dp/dx = 56.91 ν Um / (2 Dh²). Re(Dh) = 10.

| Gmsh mesh | Cells | Iterations | Δp from x = 0.04 to 0.08 (m²/s²) | Shah and London | Rel. error | foamRun wall | Peak RSS |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Tetrahedra, size 0.0007 m | 135 917 | 218 | 1.293976e-03 | 1.138200e-03 | +1.369e-01 | 72.93 s | 261.4 MB |
| Hexahedra (transfinite, recombined), size 0.000625 m | 46 529 | 112 | 1.123265e-03 | 1.138200e-03 | −1.312e-02 | 13.13 s | 199.2 MB |

The tetrahedral mesh, with three times the cells, is ten times less accurate and five times slower than the structured hexahedral one; both used two non-orthogonal correctors. An adapter that meshes with Gmsh for OpenFOAM should prefer hexahedral or prism-layer meshes near walls, and the annex B benchmarks must state the mesh type. `fluentMeshToFoam` (Fluent `.msh`), `ideasUnvToFoam`, `star4ToFoam` and others are installed; not tried.

### SU2

- **Version.** 8.5.0 "Harrier" (banner of `SU2_CFD`). Not on PyPI (`su2`, `pysu2`, `SU2` are not projects there); conda-forge `su2` 8.5.0 for linux-64 and linux-aarch64; GitHub release binaries not checked (GitHub API not reachable from the container).
- **Licence.** LGPL-2.1-or-later. `LICENSE.md` in the source and in the conda package's `info/licenses` is the LGPL 2.1 text; source headers say "either version 2.1 of the License, or (at your option) any later version". The conda-forge recipe's `license: GPL-2.0-or-later` is wrong against these files.
- **Bundled code.** The conda build (`meson.py build ... -Denable-openblas=true -Denable-pywrapper=true -Denable-autodiff=true -Denable-directdiff=true`, MPI on) compiles ParMETIS and CGNS into `SU2_CFD` (their messages are in the binary's strings; they are not separate shared libraries). CGNS's licence is zlib-style. **ParMETIS's licence (KarypisLab/ParMETIS `LICENSE`) allows free use only "for educational and research purposes by non-profit institutions and US government agencies"; other organisations may use it "only for evaluation purposes", and it "may not be sold or redistributed without prior approval".** SU2's `externals/parmetis/README` carries an emailed permission from the METIS author to the libMesh project, not a general licence. An SU2 build without MPI does not need ParMETIS (not checked here). A lawyer should look at this before any SU2 MPI build is installed for users; Ithax would not ship it, but its environment manager would install it.
- **Install.** `micromamba create -c conda-forge su2=8.5.0` took 10.7 s with a warm network and makes a 554 MB environment (OpenMPI 5, OpenBLAS, Python 3.11, mpi4py). It installs `SU2_CFD`, `SU2_CFD_AD` (discrete adjoint by algorithmic differentiation), `SU2_DEF`, `SU2_DOT`, `SU2_GEO`, `SU2_SOL` and the Python scripts (`discrete_adjoint.py`, `shape_optimization.py`, FADO).
- **Trial.** `trial_su2.py` writes a structured quadrilateral mesh in SU2's native format and a configuration file, runs `SU2_CFD` (incompressible solver, `INC_NAVIER_STOKES`) and reads `restart_flow.csv`. SU2 is vertex-centred: the uniform inlet velocity is imposed on nodes, and the two wall nodes of the inlet are no-slip, so the channel carries less than Um·h (0.00896845 m/s mean against 0.01 with 10 cells across). Against the nominal Um the error is −9.4e-02 and −5.1e-02; against the mean velocity SU2 actually carries, u_max/Um = 1.515152 and 1.503759 (exact 1.5) and the pressure-drop error is +1.010e-02 and +2.506e-03: second order. Runs took 11.45 s (1000 cells) and 109.78 s (4000 cells) to the residual limit 1e-14, peak RSS 33.2 and 45.8 MB, in the rerun under `docs/research/trial_children.py` (review of #303; 18.09 s and 158.47 s on the first, more loaded run). A benchmark for a vertex-centred engine must define the inlet by flow rate, or compare with the carried flow rate.
- **Invocation.** Separate process through its configuration and mesh files. The conda package also has a Python wrapper (`pysu2`) that links the solver into Python; LGPL-2.1-or-later would allow import, but the MPI build's ParMETIS would then be loaded into the service, so a process is the safer choice.

### Code\_Saturne

- **Version.** 9.2.0, released 2026-07-06 (`NEWS.md`); 9.1.0 2025-12-30, 9.0.0 2025-06-27.
- **Licence.** GPL-2.0-or-later: the README says "distributed under the GNU General Public Licence, v2, or (at your option) any later version"; `COPYING` is the GPL v2 text.
- **Install.** Not packaged in Ubuntu noble (`code-saturne` has no candidate). Built from source (autotools, or the `install_saturne.py` helper) with optional PT-Scotch, ParMETIS, MED, CGNS. Not installed or run here.
- **Invocation.** Separate process (GPL), driven by its `setup.xml` case file and the `code_saturne run` command. Its place in spec 7 ("Laminar and turbulent flow: OpenFOAM, Code\_Saturne") is as an alternative with an industrial validation record at EDF, not needed while OpenFOAM covers the row.

### Spec 7 rows for annex B

| Row | Engine named | Status | Evidence |
| --- | --- | --- | --- |
| Laminar flow | OpenFOAM | Confirmed by test | Poiseuille and cavity above (Foundation 14 and ESI v2512) |
| Laminar flow | SU2 | Confirmed by test | Poiseuille above |
| Turbulent flow (RANS, LES) | OpenFOAM, Code\_Saturne | By documentation | OpenFOAM 14 `momentumTransport` RAS/LES models; tutorials `pitzDailySteady`, `pitzDailyLES`, `channel395`. Code\_Saturne not installed |
| High-speed compressible flow, shape optimization | SU2 | By package contents | `SU2_CFD_AD`, `discrete_adjoint.py`, `shape_optimization.py` in conda 8.5.0; not run. OpenFOAM 14 has `shockFluid` and the legacy `adjointShapeOptimisationFoam` |
| Two fluids with an interface | OpenFOAM | By documentation | Module `incompressibleVoF` (replaces `interFoam`), tutorials `damBreak`, `damBreakLaminar` |
| Surface tension and free surfaces | OpenFOAM | By documentation | `incompressibleVoF` with `sigma` in `phaseProperties`, tutorial `capillaryRise` |
| Non-Newtonian fluids | OpenFOAM | By documentation | `generalisedNewtonian` with `BirdCarreau`, `Casson`, `CrossPowerLaw`, `HerschelBulkley`, `powerLaw` in the OpenFOAM 14 source |
| Porous media | OpenFOAM | By documentation | `porosityForce` fvModel with `DarcyForchheimer`, `fixedCoeff`, `powerLaw`, `solidification` porosity models |
| Rotating machinery | OpenFOAM | By documentation | MRF (`src/finiteVolume/cfdTools/general/MRF`), tutorials `mixerVessel2DMRF`, `mixerSRF`, `propeller` |
| Buoyancy and natural convection | OpenFOAM | By documentation | Module `fluid` (replaces `buoyantFoam`), tutorials `hotRoom`, `hotRoomBoussinesq`, `buoyantCavity` |
| Heat exchange between fluid and solid, one solver | OpenFOAM multi-region solver | Runs (smoke test, no known answer) | `foamMultiRun` with `fluid` and `solid` region modules; tutorial `multiRegion/CHT/coolingCylinder2D` ran 200 steps in 3.80 s. The row's "(to confirm)" can be dropped, naming `foamMultiRun` (Foundation) or `chtMultiRegionFoam` (ESI) |
| Heat exchange, two solvers through preCICE | OpenFOAM with CalculiX | Not supported on Foundation 14 | See `spec-6-coupling-precice.md`: the adapter for preCICE v3 supports the ESI line only |
| Fluid-structure interaction | preCICE | Coupling library confirmed by test; FSI not run | See the coupling note |

## Sources

- OpenFOAM Foundation: `/opt/openfoam14/COPYING`, `README.org`, `/usr/share/doc/openfoam14/copyright` (package 20261008); <https://dl.openfoam.org/ubuntu/dists/noble/main/binary-amd64/Packages> and the jammy, plucky, questing and resolute indexes; <https://openfoam.org/download/14-ubuntu/>; <https://openfoam.org/download/windows/>; all read 2026-12-03.
- ESI/OpenCFD: `/usr/share/doc/openfoam2512/copyright` (package 2512.0-2); <https://dl.openfoam.com/add-debian-repo.sh>; <https://dl.openfoam.com/repos/deb/dists/noble/main/binary-amd64/Packages> (redirected to SourceForge); <https://www.openfoam.com/news/main-news/openfoam-v2606>; read 2026-12-03.
- Ubuntu noble `openfoam` 1912.200626-2build3 (`apt-cache show`).
- Ghia, U., Ghia, K. N. and Shin, C. T. (1982), "High-Re solutions for incompressible flow using the Navier-Stokes equations and a multigrid method", J. Comput. Phys. 48(3), 387–411, doi:10.1016/0021-9991(82)90058-4 (paywalled, not read). Table I values from <https://gist.github.com/ivan-pi/3e9326d18a366ffe6a8e5bfda6353219> (`ghiau.txt`), read 2026-12-03. Checked as citing the paper but not tabulating it: <https://www.grc.nasa.gov/www/wind/valid/cavity/cavity.html>, <https://mfix.netl.doe.gov/doc/vvuq-manual/main/html/fluid/fld-03.html>.
- Shah, R. K. and London, A. L. (1978), Laminar Flow Forced Convection in Ducts, Academic Press (f·Re = 56.91 for a square duct; value as commonly quoted from the book, book not read in this session).
- Gmsh 4.15.2, PyPI metadata `License: GPLv2+`; `gmshToFoam.C` in `/opt/openfoam14/applications/utilities/mesh/conversion/gmshToFoam/`.
- SU2: <https://raw.githubusercontent.com/su2code/SU2/master/LICENSE.md>, `externals/parmetis/README`, `externals/cgns/LICENSE`; conda-forge `su2-8.5.0-py311h97eaa5e_0.conda` (sha256 9e645dedb5ba36822420c64e38761535c56caee330d06fc9f52d430830309573), its `info/licenses/LICENSE.md`, `info/about.json`, `info/recipe/build.sh`; <https://raw.githubusercontent.com/KarypisLab/ParMETIS/main/LICENSE>; read 2026-12-03.
- Code\_Saturne: <https://raw.githubusercontent.com/code-saturne/code_saturne/master/README.md>, `COPYING`, `NEWS.md`, read 2026-12-03.
- preCICE OpenFOAM support: <https://precice.org/docs/adapters/openfoam/openfoam-support/>, updated 09 Sep 2026, read 2026-12-03.

## Decision

Proposed (owner to confirm the blocking question below):

- **Annex B engine: OpenFOAM, Foundation line, release 14**, installed from the Foundation's signed Ubuntu repository into `/opt/openfoam14`, run as a separate process through its case dictionaries (`Capabilities.licence` `GPL-3.0-or-later`, `invocation` `process`). Reasons: AdditiveFOAM (annex I) needs exactly this release; the Foundation packages for jammy, noble and resolute install under WSL 2 as on Linux; the trials pass. Pin the release (14) and record the package build (20261008) in each run's manifest, since builds within a release change.
- **The adapter** captures the environment by sourcing `etc/bashrc` once in a child shell, never in the service's own environment; writes every dictionary from the model (no user dictionaries in a project); runs `foamRun` (or `foamMultiRun`) and the mesh tools as subprocesses inside the run folder; reads `postProcessing` sets and function-object output; treats a non-zero exit as failure and quotes the `FOAM FATAL` block in the run issue.
- **Meshes from Gmsh** reach OpenFOAM through MSH 2.2 and `gmshToFoam`; named surface groups become patches with the same names, so the model's named regions map one to one. The adapter sets wall patch types after conversion. Annex B benchmarks state the mesh type, since tetrahedra gave a 13.7 % pressure-drop error where hexahedra gave 1.3 %.
- **Benchmarks for annex B**, from the trials: plane Poiseuille (pressure drop within 1 % on a 20-cell-high mesh; the trial gave 0.50 %); lid-driven cavity at Re = 100 (u on the vertical centreline within 0.01 of the lid speed of Ghia Table I at all 17 points on 64 × 64; the trial gave 0.0048); square duct from a Gmsh hexahedral mesh (within 2 % of f·Re = 56.91; the trial gave 1.3 %).
- **SU2 stays second engine** for compressible flow and adjoint shape optimization, as a separate process, installed from conda-forge; its licence is LGPL-2.1-or-later, not "unverified". Its MPI build carries ParMETIS (blocking question below).
- **Code\_Saturne** is not adopted; GPL-2.0-or-later, source build only. It remains an alternative named in spec 7.

Open questions:

- **Blocking: one OpenFOAM line or two.** The coupling path through preCICE (FSI, CHT with CalculiX) works only with the ESI line; AdditiveFOAM works only with Foundation 14. Options: (a) Foundation 14 only, with preCICE coupling deferred until the adapter supports a current Foundation release; (b) Foundation 14 for annexes B and I, plus ESI (v2512 or later) as a second engine named `openfoam-esi` used only for coupled runs, with its own translator; (c) ESI only, dropping AdditiveFOAM 2.0 from annex I. Recommended default: (a), revisited when the coupling milestone starts; (b) is feasible, since the trial ran both side by side. Default applies when annex B work starts.
- **Blocking (licence acceptance): SU2's MPI build and ParMETIS.** Options: (a) install only an SU2 build without MPI (serial, no ParMETIS), if one exists or is built; (b) accept the conda-forge MPI build after legal review of ParMETIS's terms for end users; (c) drop SU2 for now. Recommended default: (a), with (c) if no serial build is available when annex B starts.
- **Reversible:** v (Table II) of Ghia is not compared, for want of a citable open transcription; add it if the paper is read.
- **Reversible:** the Foundation repository's `http` source against fetching `.deb` files over `https` with SHA-256 pins; the environment manager can do either, since the index is signed.
- **Reversible:** whether the ESI v2606 final build appears in the noble index (only `2606.0~rc2-1` was there on 2026-12-03).

## Tested

`trial_openfoam.py` and `trial_su2.py` were rerun on 2026-12-03 after their engine runs moved to `docs/research/trial_children.py` (review of #303); every number but the wall times and memory was unchanged, and the tables above give the rerun's times.

Scripts and outputs in `docs/research/spec-6-trials/openfoam/`. OpenFOAM 14 (`openfoam14` 20261008, sha256 99fe066c827f2834474692d63c2a3c45ef094a7253d115841635ba35acbb0067, from `https://downloads.sourceforge.net/project/foam/foam/ubuntu/dists/noble/main/binary-amd64/openfoam14_20261008_amd64.deb`), ESI v2512 (`openfoam2512` 2512.0-2), SU2 8.5.0 (conda-forge), Gmsh 4.15.2 (PyPI), Python 3.13, Ubuntu 24.04, 4 cores.

- `trial_openfoam.py` with `foamcase.py` → `output.txt`: Poiseuille at three meshes, cavity at three meshes against Ghia (`ghia_u_re100.txt`), two error cases. Whole run 41 s.
- `trial_esi_coexist.py` → `output_esi.txt`: the ESI line next to the Foundation line; cavity 64 × 64 with `simpleFoam`.
- `trial_gmsh_to_foam.py` → `output_gmsh.txt`: Gmsh physical groups to OpenFOAM patches, square duct on tetrahedra and hexahedra.
- `trial_cht_smoke.py` → `output_cht.txt`: the Foundation CHT tutorial `coolingCylinder2D` with `foamMultiRun`, shortened to 2 s.
- `trial_su2.py` → `output_su2.txt`: SU2 incompressible Poiseuille at two meshes.
- **Not tried:** turbulent, VOF, buoyant, porous, MRF and non-Newtonian cases; parallel runs (`decomposePar`, `mpirun`); WSL 2 itself; Code\_Saturne; SU2 compressible or adjoint runs; `fluentMeshToFoam`.

Rerun on 2026-12-04 after every engine launch moved to `run_supervised` in `docs/research/trial_children.py` (review of #303, fourth finding): `trial_gmsh_to_foam.py` gave the same results to every printed digit, and peak memory, where printed, within 2.1 MB. Wall times differ because the machine ran the full check suite at the same time, so the times above are kept from the earlier run.

Rewritten in Python under `docs/research/trial_children.py` on 2026-12-04, as `trial_cht_smoke.py` (review of #303, fifth finding: a shell driver passed no stop on to what it started), and rerun: the same regions, solvers, 200 time steps and residual lines; Allrun took 2.20 s against 3.80 s.
