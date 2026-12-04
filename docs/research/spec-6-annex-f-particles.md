# Spec 6 research: annex F, particles and bulk solids

## Question

Spec 6 names Yade as annex F's first engine "to confirm", LIGGGHTS-PUBLIC only if Yade lacks a feature, and MFiX for particles in a fluid, with licences unverified. Its research item asks for a comparison of Yade, LIGGGHTS-PUBLIC and the LAMMPS GRANULAR package on upkeep, Python driving and licence, and for MFiX's licence and distribution. Which engine should annex F start with, how is it driven, and do the engines reproduce a known answer? Spec 7's row "Contact between grains" (Hertz-Mindlin) and "Particles carried by a fluid" depend on the answer.

## Finding

Read and tried on 2026-12-03 in the research container (Ubuntu 24.04, 4 cores).

### The three DEM engines

| | Yade | LAMMPS (GRANULAR package) | LIGGGHTS-PUBLIC |
| --- | --- | --- | --- |
| Version tried | daily build 20261105-9673~0a44ad3~noble1 (`yadedaily`) | 7 Feb 2024 Update 1 (Ubuntu `lammps` 20240207+dfsg-1.1build3) and 22 Jul 2025 Update 4 (PyPI `lammps` 2025.7.22.4.0) | 3.8.0 (Ubuntu `liggghts` 3.8.0+repack1-9.1build2) |
| Latest release | tag 2026.1.0, 2026-01-21 | tag `stable_30Sep2026_update1` | 3.8.0 (2017 era; no tag since) |
| Last commit | 2026-11-06 (GitLab `yade-dev/trunk`) | 2026-12-02 (GitHub `lammps/lammps`) | 2024-06-07 "Remove logos"; last code change 2023-04-24 (79 commits since 2019-01-01, all before mid-2024) |
| Licence | GPL-2.0-or-later (source headers: "GNU General Public License v2 or later"); the `yadedaily` package's `copyright` file says GPL-2 "either version 2 of the License" without "or later" | GPL-2.0-only (README: "GNU Public License (GPL) version 2"; Ubuntu `copyright`: `Files: *` GPL-2; the wheel's `licenses/LICENSE` is the GPL-2 text) | GPL-2.0-or-later (README: "version 2 or later"; Ubuntu `copyright`: GPL-2+) |
| Bundled or linked code | CGAL compiled into `libpkg_pfv.so` and `libyade.so` (CGAL symbols found with `strings`); CGAL's triangulation packages are GPL-3.0-or-later, so the binary as shipped is in effect GPL-3.0-or-later. VTK 9.1, Boost (BSL-1.0), a CeCILL script, pygts (GPL-2+) | Ubuntu: colvars LGPL-3, POEMS (own licence), awpmd wxWindows-3, h5md BSD-3. Wheel: links the `mpich` wheel's `libmpi.so.12`; bundles libgfortran, libgomp, libjpeg, libquadmath; packages include COLVARS, MACHDYN, POEMS, ML-* | LAMMPS-derived code, Sandia copyright, GPL-2+ |
| Python driving | Yade is a Python program: the scene, engines and output are Python, run by `yadedaily -n -x script.py` | Input script in LAMMPS's own language; a Python module (`lammps.lammps`) loads `liblammps.so` in-process | Input script in LIGGGHTS's language (LAMMPS-like); no Python module tried |
| Install on Ubuntu 24.04 | Not in the Ubuntu archive (`apt-cache policy yade`: no candidate). From the Yade project's own apt repository, `http://www.yade-dem.org/packages/ noble main`, signed with key 94FA0D2E9733510A562268C41A6CA1E5AA915EEB | `apt install lammps` (2024 version), or `pip install lammps` (2025 version; the `[mpi]` extra installs the `mpich` wheel, and `LD_LIBRARY_PATH` must name the virtual environment's `lib`) | `apt install liggghts` |
| Hertz-Mindlin | `Ip2_FrictMat_FrictMat_MindlinPhys` + `Law2_ScGeom_MindlinPhys_Mindlin` (`pkg/dem/HertzMindlin.cpp`), also `HertzMindlinExtended` | `pair_style granular` with `hertz/material`, tangential `mindlin` and others, damping `coeff_restitution` (2025 version only), JKR and DMT | `pair_style gran model hertz tangential history` |
| Fluid coupling | `libpkg_openfoam.so` (OpenFOAM coupling) and `libpkg_pfv.so` (pore-scale flow) in the package; not tried | None in the package list | CFDEMcoupling-PUBLIC, below |

LIGGGHTS-PUBLIC's own README sends users to Aspherix, DCS Computing's commercial successor. The public line is dormant, as spec 6 reported. Both LIGGGHTS and LAMMPS's granular code descend from the same LAMMPS sources, and the trial below gives identical numbers to every printed digit.

Yade at start-up opens a "TCP python prompt on localhost:9000" with an auth cookie and an "XMLRPC info provider on http://localhost:21000"; `yadedaily --help` shows no flag that turns them off. An adapter that runs Yade must take this into account (ports on a shared machine, two runs at once).

### Particles carried by a fluid

- **MFiX** (NETL). The 26.1 documentation says it "is an open-source multiphase flow solver and is free to download and use" and that "a one-time, no-cost registration is required prior to downloading the source code". The install command is shown only after login; the conda packages are not on the public `conda-forge` or `mfix` channels at anaconda.org (API: "could not be found"). A maintainer wrote on the MFiX forum on 2022-07-27 that there is no licence file in the sources, that NETL prefers that users not redistribute the source code, and that export to certain countries is restricted. No licence text was found. MFiX cannot be installed by the environment manager and has no licence that spec 1's rule can check.
- **CFDEMcoupling-PUBLIC** (couples LIGGGHTS with OpenFOAM): GPL-3.0-or-later (README; `COPYING` is GPL-3). Its README says it was last updated to be compatible with OpenFOAM-6; last commit 2025-07-03. The maintained version is commercial (with Aspherix). Not suitable as a maintained engine.
- **Yade's own coupling** (OpenFOAM and pore-scale flow) is present in the package; it was not tried and its OpenFOAM version was not checked.

## Sources

- Ubuntu 24.04 packages, installed 2026-12-03: `/usr/share/doc/lammps/copyright`, `/usr/share/doc/liggghts/copyright`, `/usr/share/doc/yadedaily/copyright`; `lmp -h` ("Installed packages" lists GRANULAR).
- PyPI `lammps` 2025.7.22.4.0 wheel: `METADATA`, `licenses/LICENSE`, `sboms/auditwheel.cdx.json`, `lammps.libs/`, `readelf -d liblammps.so`; `installed_packages` from the Python module.
- Git, read 2026-12-03 (`git ls-remote` and shallow clones): <https://github.com/lammps/lammps> (README, LICENSE, tags), <https://github.com/CFDEMproject/LIGGGHTS-PUBLIC> (README, LICENSE, history), <https://github.com/CFDEMproject/CFDEMcoupling-PUBLIC> (README, COPYING), <https://gitlab.com/yade-dev/trunk> (LICENSE, README.rst, source headers, tags).
- Yade package repository <http://www.yade-dem.org/packages/>, `dists/noble/Release` dated 2026-11-06; key `yadedev_pub.gpg`, SHA-256 `b1d86445787a74c312efce0c41c1a1a73a5a921b66e78cdc0625c56367390b9b`.
- MFiX: <https://mfix.netl.doe.gov/doc/mfix/26.1/html/about.html> and <https://mfix.netl.doe.gov/doc/mfix/26.1/html/getting_started/install-linux.html>, read 2026-12-03; forum thread <https://mfix.netl.doe.gov/forum/t/mfix-licence-path/3995> (posts of 2022-07-14 and 2022-07-27); <https://api.anaconda.org/package/conda-forge/mfix>.
- Known answer: K. L. Johnson, *Contact Mechanics*, Cambridge University Press, 1985, section 11.4 (impact of elastic spheres), eq. 11.23–11.24.

## Decision

Proposed (owner to confirm):

- **First engine: LAMMPS with its GRANULAR package**, run as a separate process (`lmp -in <input>`), with Yade second. Reasons: it installs from PyPI into the environment manager's own environment (and from the Ubuntu archive), it is the most actively maintained of the three, its granular models cover Hertz, Mindlin, JKR and DMT with a restitution-based damping, and it reproduced the known answer to 1e-8. It is GPL-2.0-only, so it is never imported into the service (spec 1, owner decision F4); `Capabilities.licence` `GPL-2.0-only`, `invocation` `process`. Pin the 2025 wheel or later, because `damping coeff_restitution` is missing from the Ubuntu 2024 build.
- **Yade second**, as a separate process (`yadedaily -n -x`), for what LAMMPS lacks: its fluid couplings and Python-built scenes. Its packages come from the project's own repository, not Ubuntu's, so the environment manager pins the repository key. `Capabilities.licence` `GPL-2.0-or-later` (the source headers); the shipped binary links CGAL, so a lawyer should confirm the licence of the binary as distributed.
- **LIGGGHTS-PUBLIC: not used.** Dormant since 2023, and it gives the same answers as LAMMPS.
- **MFiX: dropped** from spec 6 and spec 7 until NETL publishes a licence and an open download.
- **Adapter input.** The adapter writes the engine's input file from the model (particles, materials, walls, contact model, time step), never user scripts. It reads a thermo or dump file at a stated interval. Spec 1's convention of SI at load fits LAMMPS's `units si`.
- **Benchmark for annex F:** Hertzian normal impact of two equal spheres and of a sphere on a wall; contact time and maximum overlap within a relative 1e-6 of Hertz's closed form at a time step of t_c/5000; restitution within 1e-4 of the set value with restitution-based damping.

Open questions:

- **Blocking:** which engine annex F starts with (LAMMPS, as proposed, or Yade, as spec 6 says now). It changes spec 6's annex table and spec 7's grains row.
- **Blocking:** what replaces MFiX for particles carried by a fluid: Yade's OpenFOAM coupling (to be tried), OpenFOAM's own Lagrangian solvers, or no engine until one is found.
- **Reversible:** whether the LAMMPS wheel's need for `LD_LIBRARY_PATH` is handled by the environment manager or by a launcher script in the engine's environment.
- **Reversible:** how an adapter keeps Yade's TCP and XMLRPC servers from clashing between concurrent runs.

## Tested

Three trials, each the same case: steel spheres of radius 1 mm, density 7800 kg/m³, E = 200 GPa, ν = 0.3, no friction, no gravity, time step 1 ns; contact start and end from the zero crossings of the surface gap, interpolated between steps. Hertz: δ_max = 3.619898e-06 m and t_c = 5.327178e-06 s for two spheres at 2 m/s approach; δ_max = 2.388242e-06 m and t_c = 7.029254e-06 s for one sphere on a wall at 1 m/s.

`docs/research/spec-6-trials/lammps/trial_hertz.py`, output in `output.txt` (both LAMMPS builds, driven by `subprocess`):

| Build | Case | t_c (s) | Relative error | δ_max relative error | Restitution | Wall time |
| --- | --- | --- | --- | --- | --- | --- |
| 7 Feb 2024 (apt) | pair | 5.327178e-06 | −1.80e-08 | −1.61e-08 | 1.00000000 | 0.51 s |
| 7 Feb 2024 (apt) | wall | 7.029254e-06 | −1.04e-08 | −6.04e-09 | 1.00000000 | 0.51 s |
| 7 Feb 2024 (apt) | pair, e = 0.8 | failed: "Illegal model type coeff_restitution" | | | | |
| 22 Jul 2025 (wheel) | pair | 5.327178e-06 | −1.80e-08 | −1.61e-08 | 1.00000000 | 0.10 s |
| 22 Jul 2025 (wheel) | wall | 7.029254e-06 | −1.04e-08 | −6.04e-09 | 1.00000000 | 0.10 s |
| 22 Jul 2025 (wheel) | pair, e = 0.8 | 5.458789e-06 | | | 0.80000239 | 0.09 s |

`docs/research/spec-6-trials/liggghts/trial_hertz.py`, output in `output.txt`: LIGGGHTS-PUBLIC 3.8.0 gave the same t_c, δ_max and restitution as the 2025 LAMMPS build to every printed digit (pair −1.80e-08, wall −1.04e-08, restitution 0.80000239 at a set 0.8), 0.44–0.47 s each. It needs `hard_particles yes` for E above 1 GPa in SI units.

`docs/research/spec-6-trials/yade/trial_hertz.py`, run by `yadedaily -n -x`, output in `output.txt`: pair without damping t_c 5.327178e-06 s (relative −1.80e-08), δ_max relative −1.61e-08, restitution 1.00000000; with `en` = 0.8, t_c 5.464258e-06 s and restitution 0.79993475. Each run took under 0.1 s.

Not tried: tangential (Mindlin) forces, rolling resistance, many-particle packings, parallel runs, any fluid coupling, Yade's Python API in-process (GPL, so not proposed).

Rerun on 2026-12-04 after every engine launch moved to `run_supervised` in `docs/research/trial_children.py` (review of #303, fourth finding): the LAMMPS (system build) and LIGGGHTS Hertz trials gave the same results to every printed digit, and peak memory, where printed, within 2.1 MB. Wall times differ because the machine ran the full check suite at the same time, so the times above are kept from the earlier run.

The LAMMPS wheel run was not rerun after the launch change of 2026-12-04 (review of #303, fourth finding): the engine is no longer installed in this session's container, and the change touches only how the process is started.
