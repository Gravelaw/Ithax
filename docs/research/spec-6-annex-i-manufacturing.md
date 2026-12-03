# Spec 6 research: Annex I, casting, welding and additive manufacturing

## Question

Spec 6 gives annex I "OpenFOAM-based solvers, AdditiveFOAM (requires OpenFOAM-14, Foundation line; README read 2026-11-05)". Spec 7 assigns "Melting and solidification" to "OpenFOAM-based solvers" and "Grain structure from solidification" to AdditiveFOAM with ExaCA, and names published solvers for beam welding and direct-chill casting. This note answers, for each solver: version, licence (read from its own files), which OpenFOAM line and release it needs, its inputs, how it would be run, and its published validation cases; and whether the spec 7 rows for annex I hold.

## Finding

Read on 2026-12-03. GitHub repositories were read through `raw.githubusercontent.com` and one shallow `git clone`; the GitHub API was not reachable from the research container.

### Solvers

| Solver | Version read | Licence (how read) | OpenFOAM it needs | Validation and references |
| --- | --- | --- | --- | --- |
| [AdditiveFOAM](https://github.com/ORNL/AdditiveFOAM) (ORNL): heat and mass transfer in laser and electron-beam melting, moving heat source, melt-pool flow, solidification data for microstructure codes | 2.0.0 (CHANGELOG "Release 2.0.0"; `main` at commit 8314d3c0832d11a6540e352b6612fe7e2ee3f429, 2026-09-21) | GPL-3.0-or-later: `LICENSE` says "under the terms of GNU General Public License version 3 ... or (at your option) any later version", copyright OpenFOAM Foundation 2011–2017 and Oak Ridge National Laboratory 2023–2026; README says the same | **Foundation OpenFOAM-14 only**: "AdditiveFOAM 2.0 requires OpenFOAM-14"; its `etc/bashrc` sets `ADDITIVEFOAM_OPENFOAM_VERSION=14` and refuses another `WM_PROJECT_VERSION` | Tutorial `AMB2018-02-B`: single track on IN625 calibrated to NIST AM-Bench 2018 AMB2018-02 (calibration in Knapp et al. 2023, doi:10.1016/j.commatsci.2022.111904). Paper: Coleman et al. (2025), JOSS, doi:10.21105/joss.07770; software doi:10.5281/zenodo.8034097 |
| [ExaCA](https://github.com/LLNL/ExaCA) (LLNL, ORNL): cellular automaton for grain structure from a thermal history | 2.0.1 (newest version in Spack's `exaca` package, which declares `license("MIT")`) | MIT (`LICENSE`, "Copyright (c) 2021, Lawrence Livermore National Security, LLC"; README "distributed under an MIT license") | None; reads time–temperature data that AdditiveFOAM writes (`reconstructExaCAData`; `ExaCA/input.json` in the `AMB2018-02-B` tutorial points to `./ExaCA/time-temperature.csv`) | ExaCA's own; not read |
| [laserbeamFoam](https://github.com/micmog/laserbeamFoam): laser ray tracing with melting and vaporisation (welding, drilling, powder-bed fusion) | `main` (no release read) | GPL-3.0 (`LICENSE` is the GPL v3 text; "or later" not stated in what was read) | **Foundation OpenFOAM-10** ("The current version of the code utilises the OpenFOAM-10 libraries"; an OpenFOAM-6 branch) | Paper: SoftwareX (2023), doi:10.1016/j.softx.2022.101299 |
| [beamWeldFoam](https://github.com/tomflint22/beamWeldFoam): high-energy-density fusion and vaporisation (beam welding) | `master` | GPL-3.0 (`LICENSE` is the GPL v3 text; README: "licensed free and open source only under the GNU General Public Licence version 3") | **Foundation OpenFOAM 6** ("utilises the OpenFoam6 libraries") | Paper: Flint, Parivendhan, Ivankovic et al., SoftwareX 18 (2022), doi:10.1016/j.softx.2022.101065. This is the paper spec 7 links through peeref.com |
| [directChillFoam](https://github.com/blebon/directChillFoam): direct-chill casting of aluminium alloys, continuum mixture model of Bennon and Incropera (1987) | `master`; documentation "directChillFoam OF9.0.2" | GPL-3.0 (`LICENSE` is the GPL v3 text; README quotes OpenFOAM's "version 3 ... or (at your option) any later version") | **Foundation OpenFOAM 9** ("A working installation of OpenFOAM 9") | Tutorials against Vreeman, Schloz and Krane (2002), doi:10.1115/1.1482089; Lebon et al. (2020), doi:10.1016/j.apm.2019.08.032; Subroto et al. (2021), doi:10.1016/j.jmrt.2021.03.061. Paper: Lebon (2023), JOSS, doi:10.21105/joss.04871 |
| OpenFOAM 14's own `solidificationMelting` fvModel and `libVoFSolidificationMelting` | OpenFOAM 14 | GPL-3.0-or-later (OpenFOAM) | Foundation 14 (installed) | Enthalpy–porosity model: "the presence of the solid phase in the flow field is incorporated into the model as a momentum porosity contribution; the energy associated with the phase change is added as an enthalpy contribution" (header of `solidificationMelting.H`). No validation case read |

### What follows for the OpenFOAM line

- Every annex I solver is a Foundation-line code, but on four different releases: 14 (AdditiveFOAM), 10 (laserbeamFoam), 9 (directChillFoam), 6 (beamWeldFoam). OpenFOAM's API changes between releases (OpenFOAM 11 replaced most solver applications with `foamRun` modules), so a solver built for 9 or 10 does not compile against 14 without porting.
- Only release 14 has packages for Ubuntu 24.04 among these: the Foundation's noble index has 11 to 14; 9 and 10 are only in the jammy (22.04) index; 6 is in neither. Running laserbeamFoam, beamWeldFoam or directChillFoam would need an Ubuntu 22.04 environment (for 9 and 10) or a source build of an old release, then the solver's own build.
- **So annex I on the chosen line means AdditiveFOAM with ExaCA, plus OpenFOAM 14's own melting model.** The welding and casting solvers stay as references until someone ports them to the annex B release.

### Inputs and how AdditiveFOAM would be run

- **It is an OpenFOAM application** (`application additiveFoam;` in `controlDict`), built with `wmake` from source on top of an installed OpenFOAM-14 (`source OpenFOAM-14/etc/bashrc; source AdditiveFOAM/etc/bashrc; ./Allwmake`). There is no binary package; the environment manager would build it, which needs the compiler and headers that the `openfoam14` package already depends on.
- **Inputs** (tutorial `AMB2018-02-B`): a normal OpenFOAM case (`blockMeshDict` 150 × 25 × 15 cells, `decomposeParDict` with 8 subdomains, `deltaT 1e-07`, `endTime 0.004`), plus `constant/heatSourceDict` (heat-source, absorption and refinement models), `constant/scanPath` (rows of mode, X, Y, Z, power, parameter: `0 0.002 0.000 0 179.2 0.8` is a line to (2 mm, 0) at 179.2 W and 0.8 m/s), `constant/transportProperties` (includes a material file such as `$ADDITIVEFOAM_ETC/materials/IN625.cfg`) and `constant/dynamicMeshDict` (adaptive refinement).
- **Outputs:** OpenFOAM fields, melt-pool data, and solidification and ExaCA input data after `reconstructExaCAData` and `reconstructSolidificationData`.
- **The run is parallel by design:** the tutorial's `Allrun` runs `decomposePar`, `runParallel additiveFoam`, `reconstructPar`. A run target must support MPI with 8 ranks for the tutorials as written.
- **Python utilities** (heat-source calibration) need Python 3.10 to 3.12 and pin `numpy==1.26.4`, `scipy==1.15.3`, `pandas==2.3.3`, `matplotlib==3.10.8` and others (`requirements.txt`). These pins conflict with Ithax's own environment (numpy 2.x), so they would live in a separate environment, run as a process.
- **ExaCA** builds with CMake against Kokkos 4.0 or later, nlohmann JSON 3.10 or later, and MPI (README), or with `spack install exaca`. Input is a JSON file (`SimulationType`, `Domain`, `Nucleation`, `TemperatureData`, `Substrate`, `Printing`). MIT allows import, but it is a C++ program, so it would run as a process too.

### Not built here

Building AdditiveFOAM in the research container was refused by the session's permission policy (compiling and running code downloaded in the session), so no AdditiveFOAM or ExaCA run was made. The build and one tutorial are proposed below for a non-gating CI job instead.

### Spec 7 rows for annex I

| Row | Engine named | Status | Evidence |
| --- | --- | --- | --- |
| Melting and solidification (enthalpy method with latent heat) | "OpenFOAM-based solvers" | By documentation | OpenFOAM 14 `solidificationMelting` fvModel (enthalpy–porosity) and `libVoFSolidificationMelting`; AdditiveFOAM 2.0 on OpenFOAM-14. Name these instead of "OpenFOAM-based solvers" |
| Surface tension and free surfaces (annex I part) | OpenFOAM | By documentation | `incompressibleVoF` with `sigma` (see annex B note); AdditiveFOAM's `marangoni` test case |
| Grain structure from solidification | AdditiveFOAM with ExaCA | By documentation | AdditiveFOAM writes ExaCA's time–temperature input; tutorial `AMB2018-02-B` includes `ExaCA/input.json`. Not run |
| Welding (beam) | beamWeldFoam, laserbeamFoam (spec 7 "What the materials research found") | Not supported on the chosen line | OpenFOAM 6 and 10 respectively; no port to 14 found |
| Direct-chill casting | directChillFoam | Not supported on the chosen line | OpenFOAM 9 |

## Sources

- AdditiveFOAM: <https://raw.githubusercontent.com/ORNL/AdditiveFOAM/main/README.md>, `LICENSE`, `CHANGELOG.md`, `etc/bashrc`, `requirements.txt`; `git clone --depth 1 https://github.com/ORNL/AdditiveFOAM.git` at 8314d3c0832d11a6540e352b6612fe7e2ee3f429, files read only (`tutorials/AMB2018-02-B/README.md`, `Allrun`, `system/*`, `constant/scanPath`, `constant/transportProperties`, `ExaCA/input.json`; `test/marangoni`); read 2026-12-03. Crossref metadata for doi:10.21105/joss.07770 ("AdditiveFOAM: A Continuum Multiphysics Code for Additive Manufacturing", Coleman, Kincaid, Knapp, Stump et al., 2025-05-23).
- ExaCA: <https://raw.githubusercontent.com/LLNL/ExaCA/master/LICENSE> and `README.md`; Spack package <https://raw.githubusercontent.com/spack/spack-packages/develop/repos/spack_repo/builtin/packages/exaca/package.py>; read 2026-12-03.
- laserbeamFoam: <https://raw.githubusercontent.com/micmog/laserbeamFoam/main/README.md> and `LICENSE`; Crossref search for doi:10.1016/j.softx.2022.101299; read 2026-12-03.
- beamWeldFoam: <https://raw.githubusercontent.com/tomflint22/beamWeldFoam/master/Readme.md> and `LICENSE`; Crossref metadata for doi:10.1016/j.softx.2022.101065; read 2026-12-03.
- directChillFoam: <https://raw.githubusercontent.com/blebon/directChillFoam/master/README.md> and `LICENSE`; <https://blebon.com/directChillFoam/solver/directChillFoam.html>; <https://joss.theoj.org/papers/10.21105/joss.04871>; Crossref metadata (Lebon, 2023-02-16); read 2026-12-03.
- OpenFOAM 14: `/opt/openfoam14/src/fvModels/general/solidificationMelting/solidificationMelting.H`; Foundation apt indexes for jammy and noble (see the annex B note).
- NIST AM-Bench AMB2018-02 description, <https://www.nist.gov/ambench/amb2018-02-description> (cited by the tutorial; not read).

## Decision

Proposed (owner to confirm):

- **Annex I engines: AdditiveFOAM 2.0 with ExaCA 2.x on OpenFOAM 14 (Foundation)**, plus OpenFOAM 14's `solidificationMelting` model for casting-type melting and solidification. All run as separate processes: AdditiveFOAM GPL-3.0-or-later, ExaCA MIT. The environment manager builds AdditiveFOAM from a pinned commit against the installed OpenFOAM-14 and ExaCA from a pinned release (Spack or CMake with Kokkos).
- **beamWeldFoam, laserbeamFoam and directChillFoam are not adopted.** They need OpenFOAM 6, 10 and 9, none packaged for Ubuntu 24.04 except through an older Ubuntu. Spec 7's "What the materials research found" should say so; their papers and validation cases stay as references for a later port.
- **This confirms the annex B line choice**: annex I can only use the Foundation line, release 14.
- **Benchmarks for annex I, proposed:** (1) the AdditiveFOAM `AMB2018-02-B` tutorial against the NIST AM-Bench 2018 AMB2018-02 measured melt-pool width and depth, with the tolerance that the calibration paper reports (to be read); (2) a conduction-only moving point source against Rosenthal's closed-form solution (Rosenthal, 1946, Trans. ASME 68, 849–866; citation from memory, paper not read) far from the source, if AdditiveFOAM can run without melting flow (to be checked); (3) for ExaCA, a case from its own test suite with a stated grain-count or texture result.
- **Non-gating CI trial**, now the manual job `additivefoam` of `.github/workflows/spec6-trials.yml` (steps 1 to 3, ExaCA left out for the length of a Spack build), on `ubuntu-24.04`:
  1. Install OpenFOAM 14 from `https://downloads.sourceforge.net/project/foam/foam/ubuntu/dists/noble/main/binary-amd64/openfoam14_20261008_amd64.deb`, sha256 `99fe066c827f2834474692d63c2a3c45ef094a7253d115841635ba35acbb0067` (or the `http://dl.openfoam.org/ubuntu` apt source with key fingerprint 678184F120A87A475F6569726C0DAC728B29D817).
  2. `git clone https://github.com/ORNL/AdditiveFOAM.git` and `git checkout 8314d3c0832d11a6540e352b6612fe7e2ee3f429`; source both `bashrc` files; `./Allwmake -j 4`.
  3. Run `tutorials/AMB2018-02-B` with `decomposeParDict` changed to 4 subdomains and `endTime` shortened, record wall time, peak memory and melt-pool size, and keep the logs as artefacts.
  4. ExaCA: `spack install exaca@2.0.1` (Spack's sha256 aa094511ee8d8fe4e420814a1b7c61b05e8f45bd0ccd17b8089b7f82b2fa601b), then run it on the tutorial's `ExaCA/input.json`.

Open questions:

- **Blocking (with annex B):** the OpenFOAM line. Annex I needs Foundation 14; see `spec-6-annex-b-openfoam.md`.
- **Reversible:** whether to port directChillFoam (OpenFOAM 9) to release 14 for casting, or to rely on OpenFOAM 14's `solidificationMelting` model; decided when annex I starts, against the Vreeman et al. (2002) case.
- **Reversible:** where AdditiveFOAM's pinned Python utilities live (a separate environment); only needed for heat-source calibration.

## Tested

Nothing in this note was run: the AdditiveFOAM build was refused by the session's permission policy, and no other annex I solver has a package for Ubuntu 24.04. Files were read only. OpenFOAM 14 itself was installed and tested for annex B (`docs/research/spec-6-trials/openfoam/`).
