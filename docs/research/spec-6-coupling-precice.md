# Spec 6 research: Coupling shared service (preCICE)

## Question

Spec 6 names preCICE as the shared service that "runs two solvers together across a shared surface", with its licence unverified; spec 7 uses it for fluid-structure interaction and for heat exchange between OpenFOAM and CalculiX. This note answers:

1. preCICE's current version, licence, Python bindings, and how they install on Ubuntu 24.04.
2. Which adapters exist for the annex engines (OpenFOAM, CalculiX), which versions they support, and their licences.
3. How Ithax would run a coupled case: processes, files, and what Ithax itself writes.
4. Whether this fits what spec 5's co-simulation note decided.
5. A small two-participant exchange with a known answer.

## Finding

Read on 2026-12-03.

### preCICE and its Python bindings

| | preCICE (libprecice) | pyprecice |
| --- | --- | --- |
| Version | 3.5.0 (CHANGELOG; `libprecice3_3.5.0_noble.deb`; `pkg-config --modversion libprecice` prints 3.5.0) | 3.5.0 (PyPI; CHANGELOG) |
| Licence | LGPL-3.0. `LICENSE` is the LGPL v3 text; the Debian `copyright` in the package says `License: LGPL-3` without "or later"; the conda-forge recipe says `LGPL-3.0-or-later`. "-only" or "-or-later" is not settled by upstream's own files | LGPL-3.0 (`License-Expression: LGPL-3.0` in METADATA; `LICENSE.txt` is the LGPL v3 text) |
| Install | `.deb` from GitHub releases: `https://github.com/precice/precice/releases/download/v3.5.0/libprecice3_3.5.0_noble.deb` (1 697 152 bytes, sha256 b813f6e0cdb9ae940734ad09802b5bdec615f0b139fca451ca53d742a6c24872). Its dependencies (Boost 1.83 development packages, libxml2-dev, MPI, `petsc-dev`, python3-dev) added 78 packages and 398 MB with `--no-install-recommends`. Also on conda-forge (`precice` 3.5.0) | `pip install pyprecice==3.5.0` builds from source (no wheel) against the installed `libprecice` found by `pkg-config`; 29 s; pulls `numpy` and `mpi4py` |
| Linked | `libprecice.so.3` needs Boost.Log, Boost.Thread, Boost.ProgramOptions, libxml2, Open MPI, PETSc 3.19 and `libpython3.12` (for Python actions); features printed by the bindings: MPI communication Y, PETSc mapping Y, Ginkgo mapping N, Python actions Y | `cyprecice` extension linked to `libprecice` |

- **Baseline.** preCICE 3.5.0 moved its baseline to Ubuntu 24.04 (CMake 3.28.3, GCC 13.2, Boost 1.83, PETSc 3.19, Python 3.12.3).
- **GitHub release downloads were reachable** from the research container (`github.com/.../releases/download/...` redirects to `release-assets.githubusercontent.com`), while the GitHub web pages and API for releases answered 403 through the proxy.
- **Licence compatibility.** LGPL-3.0 (either reading) is compatible with AGPL-3.0 for a combined work, so pyprecice could be imported under spec 1's rule. Ithax does not need to import it (below).

### Adapters

| Adapter | Version | Licence | Supports | How it runs |
| --- | --- | --- | --- | --- |
| OpenFOAM-preCICE | Release line for preCICE v3 (v1.3.0 onwards) | GPL-3.0 (`LICENSE` is the GPL v3 text) | "Currently, and since v1.3.0 of the adapter (first one for preCICE v3), only the default variant of the adapter for the OpenCFD / ESI is available"; ESI v1812 to v2606 "main focus"; Foundation 4 to 10 "secondary, consider experimental" (older adapter releases) | A function-object library (`libpreciceAdapterFunctionObject.so`) built with `wmake` against the installed OpenFOAM and loaded by the solver through `controlDict`; configured by `system/preciceDict` (names from the adapter documentation as known before this session, not re-read) |
| CalculiX-preCICE | 2.20.1 (`calculix-precice3_2.20.1-1_amd64_noble.deb`, sha256 fafe93ddaa73b77bde9708d9c1418e83b28ba3f6513dd110a49c9157ed6c3af9) | GPL-3.0 "as a whole": "This project contains modified CalculiX files (licensed under GPLv2 or later) and additional adapter-specific files (GPLv3)"; the package's `copyright` says `License: GPL-3` for both | CalculiX 2.20 sources, patched | A separate executable, `ccx_preCICE`, a patched build of CalculiX's `ccx`; configured by a YAML file next to the CalculiX input (from the adapter documentation, not re-read) |

- **The CalculiX adapter is a patched ccx build, not a plug-in.** It replaces the stock `ccx` for coupled runs. Its licence is GPL-3.0 as a whole; Ithax runs it as a separate process through files, which owner decision F4 allows for GPL engines. Two points for the lawyer: spec 1 records CalculiX as GPL-2.0-only, while the adapter's README calls the CalculiX files "GPLv2 or later"; if CalculiX were GPL-2.0-only, its combination with GPL-3.0 adapter files would be upstream's licence problem, and Ithax should then not bundle `ccx_preCICE` in its package but let the environment manager install preCICE's own package.
- **The noble `.deb` for the CalculiX adapter has wrong dependencies.** Its control file asks for `libprecice2 (>= 2.0.0)`, `libspooles2.2` and `libyaml-cpp0.6 | libyaml-cpp0.7`, none installable on noble (`libprecice3` conflicts with `libprecice2`; noble has `libspooles2.2t64` and `libyaml-cpp0.8`), while the binary itself needs `libprecice.so.3` and `libyaml-cpp.so.0.8` (`readelf -d`). `apt install` of it would fail; it was not installed or run here.
- **Ubuntu's own CalculiX** is `calculix-ccx` 2.21-1, newer than the adapter's 2.20 base; coupled runs would use a different CalculiX version from uncoupled ones.

### How Ithax would run a coupled case

- **Each solver is a separate process** (a "participant"), started by the run target; preCICE connects them peer to peer through sockets or MPI ports, with an exchange directory for the connection files. There is no central master process. This matches spec 1's licence rule and the trial below.
- **Ithax writes three kinds of file:** `precice-config.xml` (participants, meshes, data, mappings, coupling scheme, acceleration, time-window size), each engine's own input with the adapter's configuration (`system/preciceDict` for OpenFOAM, the YAML file for CalculiX), and the start commands. The coupling numerics (implicit coupling iterations, quasi-Newton acceleration, data mapping between non-matching meshes, time interpolation) are preCICE's, so Ithax writes no numerical method (guide rule 7): it chooses and records the settings.
- **Ithax does not need pyprecice in the service.** The participants are the engines with their adapters. pyprecice would matter only if Ithax wrote its own participant (for example, a boundary-condition source); that is not proposed.
- **What the result must record:** the preCICE version, the coupling scheme (serial or parallel, explicit or implicit), the time-window size, the mapping per data field, the acceleration and its convergence measures, and the iteration counts per window from preCICE's iteration and convergence log files (file names to be confirmed at the coupling milestone; not produced by the explicit trial).

### Against spec 5's co-simulation note

`spec-5-cosimulation.md` decided that Phase 2 builds chaining only, that "stepping together stays deferred", that Ithax "does not write a co-simulation master", and that when stepping together starts "it wraps a tool" (libcosim first for FMUs). preCICE is such a tool for PDE solvers that share a surface: the coupling algorithm is preCICE's, as libcosim's is for FMUs. The spec 5 conditions carry over: a published two-participant benchmark with a known answer reproduced within a stated tolerance, the communication step (time-window size) and coupling method in each manifest, and a fidelity label. The two tools serve different cases: libcosim couples FMUs (system models) through FMI; preCICE couples field solvers through meshes on a shared surface or volume.

### Trial: two participants, known answer

`trial_precice.py` starts two copies of itself as separate processes (`Source`, `Target`) with a `precice-config.xml` it writes. `Source` owns a 6 × 3 grid on [0, 1] × [0, 0.2] and writes T = n (2x + 3y + 1) in time window n; `Target` owns 5 other points and reads T through (a) an RBF mapping with thin-plate splines and the default separate linear polynomial, which reproduces a linear field exactly, and (b) a nearest-neighbour mapping. Serial-explicit coupling, three windows of size 1.

| Window | RBF values read at the 5 Target points | Exact | Max abs error | Nearest-neighbour max abs error |
| --- | --- | --- | --- | --- |
| 1 | 1.380000, 2.250000, 2.340000, 2.480000, 3.330000 | same | 0.00e+00 | 4.44e-16 |
| 2 | 2.760000, 4.500000, 4.680000, 4.960000, 6.660000 | same | 0.00e+00 | 8.88e-16 |
| 3 | 4.140000, 6.750000, 7.020000, 7.440000, 9.990000 | same | 8.88e-16 | 1.78e-15 |

Both processes exited 0; each peaked at about 80 MB; the coupled run took 0.90 s of wall time in the rerun of 2026-12-03 under `docs/research/trial_children.py` (1.62 s before; review of #303). A first version placed one Target point exactly halfway between two Source points; preCICE chose the other neighbour than the script, which shows that nearest-neighbour mapping on ties is not defined by the user and should not be used in benchmarks.

## Sources

- preCICE: <https://raw.githubusercontent.com/precice/precice/develop/LICENSE>, `CHANGELOG.md` (3.5.0 entry), `/usr/share/doc/libprecice3/copyright` from `libprecice3_3.5.0_noble.deb`; conda-forge `precice` and `pyprecice` metadata via <https://api.anaconda.org/package/conda-forge/precice>; read 2026-12-03.
- pyprecice 3.5.0: PyPI JSON and the installed `pyprecice-3.5.0.dist-info/METADATA` and `licenses/LICENSE.txt`; <https://raw.githubusercontent.com/precice/python-bindings/develop/CHANGELOG.md>; read 2026-12-03.
- OpenFOAM adapter: <https://raw.githubusercontent.com/precice/openfoam-adapter/develop/README.md> and `LICENSE`; <https://precice.org/docs/adapters/openfoam/openfoam-support/> (updated 09 Sep 2026); read 2026-12-03. Chourdakis, G., Schneider, D. and Uekermann, B. (2023), "OpenFOAM-preCICE: Coupling OpenFOAM with External Solvers for Multi-Physics Simulations", OpenFOAM Journal 3, 1–25, doi:10.51560/ofj.v3.88.
- CalculiX adapter: <https://raw.githubusercontent.com/precice/calculix-adapter/master/README.md> and `LICENSE`; `calculix-precice3_2.20.1-1_amd64_noble.deb` control file, `copyright`, `readelf -d usr/bin/ccx_preCICE`; read 2026-12-03.
- preCICE mapping documentation (RBF with a separate polynomial reproduces linear fields), <https://precice.org/configuration-mapping.html>, not re-read in this session; the trial confirms it for this case.
- `docs/research/spec-5-cosimulation.md` (decisions 5 and 6).

## Decision

Proposed (owner to confirm):

- **preCICE 3.x is the coupling service**, installed by the environment manager from preCICE's Ubuntu package (pinned by version and SHA-256), recorded as `LGPL-3.0` until upstream states "-only" or "-or-later". It is not imported by the service: each coupled solver runs as its own process with its own adapter, and Ithax writes `precice-config.xml`, the adapter configurations and the commands.
- **Coupling is not in Phase 3's first annex B work.** It starts under the spec 5 conditions for stepping together, with these additions: a published FSI or CHT benchmark with a known answer (for example preCICE's flow over a heated plate or the perpendicular flap, with their reference results), the coupling settings and preCICE's iteration logs in the manifest, and no nearest-neighbour mapping in benchmarks.
- **CalculiX for coupled runs is `ccx_preCICE`**, a separate GPL-3.0 executable, never bundled in Ithax's package; its version (2.20) differs from Ubuntu's `calculix-ccx` 2.21, so coupled and uncoupled results name their own CalculiX version.

Open questions:

- **Blocking (with the annex B note):** the OpenFOAM adapter for preCICE v3 supports only the ESI line, while annex I needs Foundation 14. See the "one OpenFOAM line or two" question in `spec-6-annex-b-openfoam.md`; recommended default there is Foundation only, with coupling deferred until a supported path exists.
- **Blocking (licence acceptance, lawyer):** the CalculiX licence reading ("GPL-2.0-only" in spec 1 against "GPLv2 or later" in the adapter's README) and the GPL-3.0 adapter combined with it.
- **Reversible:** the packaging defect of the CalculiX adapter's noble `.deb` (dependencies from jammy); report upstream, or install with the correct dependencies by hand in the environment manager.
- **Reversible:** "LGPL-3.0" against "LGPL-3.0-or-later" for `Capabilities.licence`; ask upstream.

## Tested

`docs/research/spec-6-trials/precice/trial_precice.py`, output in `output.txt`. libprecice 3.5.0 from `libprecice3_3.5.0_noble.deb`, pyprecice 3.5.0 built by pip, numpy 2.5.5, mpi4py 4.1.2, Python 3.13, Ubuntu 24.04.

- Two participants as separate processes, socket connection, serial-explicit coupling, three windows; RBF mapping reproduced the linear field to 8.88e-16, nearest-neighbour to 1.78e-15 of the nearest source value.
- **Not tried:** preCICE's published solver dummies as shipped (the trial is the same kind of exchange); implicit coupling and acceleration; the OpenFOAM adapter (it does not build for Foundation 14 by its documentation, and the ESI build was not attempted); `ccx_preCICE` (its package does not install on noble); any FSI or CHT case.
