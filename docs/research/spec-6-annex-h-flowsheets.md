# Spec 6 research: annex H, chemical process flowsheets

## Question

Spec 6 names DWSIM as annex H's engine, with its licence "GPL-3.0 (reported by the review, not re-read by the chair)". DWSIM is a .NET program. Does it run on Linux without a display, can Python drive it, what is its licence and what does it bundle? Are IDAES or Cantera, both Python libraries, better fits for annex H, given that Ithax already uses Pyomo?

## Finding

Read and tried on 2026-12-03.

### DWSIM

- **Version.** 9.0.5, the newest file on SourceForge (`dwsim_9.0.5-amd64.deb`, released 2025-10-03). The GitHub repository `DanWBR/dwsim` has tags up to `v9.0.5` and a last commit on 2026-07-17. No release in the last 14 months.
- **Licence.** GPL-3.0-or-later: `COPYING` is the GPL-3 text, the README says "GNU General Public License (GPL) Version 3", and the source headers say "either version 3 of the License, or (at your option) any later version" (53 headers in `DWSIM.FlowsheetSolver` and the property packages carry this text; no other wording was found there). The `.deb`'s own description says "GNU Lesser General Public License (GPL) Version 3", which contradicts the rest and looks like a packaging error.
- **Bundled code** (the `.deb`, unpacked without installing, 783 MB): `libIpopt39.so` (Ipopt, EPL), `libCoolProp.so`, `liblpsolve55.so` (LGPL-2), `libSkiaSharp.so`, an ICU 55 copy, and about 50 `libth*.so` libraries from ThermoC whose licence the package does not state. `data/licenses/licencas.txt` lists 20 components with their licences, among them the ChemSep database (Perl Artistic License 2.0), DotNumerics and Indigo (GPL-3), SharpZipLib (listed as GPL-2), IKVM (own licence), CSIPOPT (EPL) and several LGPL-2 and MIT libraries. The package also contains `DWSIM.ProFeatures.dll` and `DWSIM.Simulate365.dll`, bridges to the author's commercial offerings, built from the same repository.
- **Platform.** The README lists Linux x86-64 with the .NET 8 runtime. The `.deb` depends on `dotnet-runtime-8.0` (Ubuntu 24.04 has 8.0.34) and `coinor-libipopt1v5`. Its launcher runs `dotnet DWSIM.UI.Desktop.exe` from `/usr/local/lib/dwsim`.
- **Automation.** `DWSIM.Automation.dll` provides `Automation3` with `CreateFlowsheet`, `LoadFlowsheet`, `CalculateFlowsheet2` (returns the list of errors) and `SaveFlowsheet`. From Python it loads through pythonnet 3.2.1 on .NET Core (`load("coreclr")`). The trial built and solved flowsheets with no display and no GUI assembly loaded; starting the automation object took 3.0 s.

### Alternatives

| | IDAES (`idaes-pse`) | Cantera |
| --- | --- | --- |
| Version | 2.13.0, PyPI 2026-09-16 | 3.2.0, PyPI |
| Licence | BSD-3-Clause-LBNL: BSD-3 text plus LBNL's clause on "Enhancements" (`dist-info/licenses/LICENSE.md`, read from the wheel, SHA-256 `2b67301a…ec85f9`); PyPI classifier "BSD License" | BSD-3-Clause (`License-Expression`, `licenses/License.txt`) |
| What it is | Equation-oriented process modelling on Pyomo (`requires pyomo>=6.10.1`): unit models, property packages, flowsheet optimisation | Chemical kinetics, thermodynamics and transport; equilibrium, reactors and 1D flames; no flowsheet of unit operations |
| Bundled | Pure-Python wheel; its solvers come from `idaes get-extensions`, which downloads binaries (Ipopt and others, release 3.4.2) from `github.com/IDAES/idaes-ext`; not downloaded or read here | `cantera.libs`: fmt, HDF5, OpenBLAS, yaml-cpp, libgfortran, libquadmath; SUNDIALS (CVODES, IDAS) compiled into `_cantera…so` (`strings`); the wheel ships Cantera's licence only |
| Invocation | In-process possible (BSD), like Pyomo today | In-process possible (BSD) |

## Sources

- DWSIM: <https://github.com/DanWBR/dwsim> (shallow clone, read 2026-12-03: `COPYING`, `README.md`, `DWSIM.Automation/Automation.cs`, source headers, tags); <https://sourceforge.net/projects/dwsim/files/> (read 2026-12-03); `dwsim_9.0.5-amd64.deb`, SHA-256 `52c041b1d659ea26e22750e8b7045c7bc68d3d95f6384abe28d07d967eafa20c`: `control`, `usr/local/lib/dwsim/data/licenses/licencas.txt`, `usr/local/bin/dwsim`.
- IDAES: <https://pypi.org/pypi/idaes-pse/json> and the 2.13.0 wheel: `LICENSE.md`, `idaes/config.py` (`default_binary_release`, `release_base_url`).
- Cantera 3.2.0 wheel as installed: `METADATA`, `licenses/License.txt`, `cantera.libs/`, `readelf -d`.
- Flame temperature reference: O. A. Marzouk, "Adiabatic flame temperatures for oxy-methane, oxy-hydrogen, air-methane, and air-hydrogen stoichiometric combustion using the NASA CEARUN tool, GRI-Mech 3.0 reaction mechanism, and Cantera Python package", *Engineering, Technology & Applied Science Research* 13(4), 2023, 11437–11444, doi:10.48084/etasr.6132 (arXiv 2503.11826, abstract read 2026-12-03): air-methane at 298.15 K and 1 atm, 2224.25 K at chemical equilibrium. It is a computed value, not a measurement.
- Water's normal boiling point: 373.124 K on IAPWS-95 (IAPWS R6-95(2018)).

## Decision

Proposed (owner to confirm):

- **DWSIM stays annex H's flowsheet engine**, run as a separate worker process: a small Python program in DWSIM's environment that loads `DWSIM.Automation` through pythonnet, builds or loads the flowsheet written by the adapter, calls `CalculateFlowsheet2` and writes results to the run folder. It is never loaded into the service process: the .NET runtime, its start-up time and the bundled native libraries stay out of it. `Capabilities.licence` `GPL-3.0-or-later`, `invocation` `process`.
- **The adapter writes flowsheets through the Automation API** (compounds, property package, streams, unit operations, connections), not DWSIM's XML file format, so an upgrade of the file format does not break it.
- **Install route:** the user installs DWSIM from its own download, and Ithax detects it at the user's path and links to that download (owner decision #308, 2026-12-04, which replaces this note's first proposal: the environment manager downloading the pinned `.deb` from SourceForge and unpacking it, plus `dotnet-runtime-8.0`). The trial itself used the SourceForge `.deb` (SHA-256 above): GitHub release downloads were refused by the research container's proxy.
- **Cantera** is proposed as a library, in-process (BSD-3-Clause), for chemical equilibrium and reactor calculations that do not need a flowsheet. Spec 7 has no row for combustion or reaction equilibrium yet.
- **IDAES** is the candidate for equation-oriented flowsheet optimisation on Pyomo, to be tried when annex H's spec is written; it was not run here.
- **Benchmark for annex H:** water's normal boiling point through a PVF flash (within 0.01 K of 373.124 K) and a heater's energy balance (h_out − h_in = Q/m within 1e-6 kJ/kg); a multi-component case (a published flash or distillation example) is to be chosen in the annex spec.

Open questions:

- **Blocking:** accepting DWSIM's bundled licences for distribution through the environment manager: Artistic-2.0 (ChemSep database), EPL (Ipopt), the IKVM licence, and the ThermoC libraries whose licence is unstated. A lawyer and the owner decide; until then the environment manager may only point the user to DWSIM's own download.
- **Blocking:** whether annex H is DWSIM (sequential-modular flowsheets, .NET, 783 MB, no release since 2025-10-03) or IDAES (equation-oriented, Python and Pyomo, needs solver binaries from GitHub). Recommended default: DWSIM first, as spec 6 says, with IDAES tried before the annex spec is final.
- **Reversible:** whether Cantera gets its own row in spec 7.

## Tested

`docs/research/spec-6-trials/dwsim/trial_water.py`, output in `output.txt`. DWSIM 9.0.5 (`DWSIM.Automation` 9.0.5.0) unpacked from the `.deb`, .NET runtime 8.0.34, pythonnet 3.2.1, Python 3.12; Steam Tables property package (IAPWS-IF97); no display.

| Case | Result | Known | Difference | Time |
| --- | --- | --- | --- | --- |
| Water at 101325 Pa, vapour fraction 0 (PVF flash) | T 373.1243 K | 373.124 K (IAPWS-95) | +0.0003 K | 0.35 s |
| 1 kg/s water at 300 K through a heater adding 100 kW | h_in 112.6650 kJ/kg, h_out 212.6650 kJ/kg, T_out 323.9281 K | h_out − h_in = 100 kJ/kg | 100.000000 kJ/kg | 0.06 s |

`CalculateFlowsheet2` returned no errors in either case.

`docs/research/spec-6-trials/cantera/trial_flame.py`, output in `output.txt`. Cantera 3.2.0 from PyPI, `gri30.yaml`, methane and air (O₂:N₂ = 1:3.76) at 298.15 K and 1 atm, `equilibrate("HP")`:

| Equivalence ratio | T_ad (K) | X_CO | Time |
| --- | --- | --- | --- |
| 0.8 | 1995.7 | 5.0886e-04 | 0.159 s |
| 1.0 | 2224.6 (published 2224.25, +0.4 K) | 8.9535e-03 | 0.089 s |
| 1.2 | 2135.3 | 4.5189e-02 | 0.104 s |

The published value was itself computed with GRI-Mech 3.0 and NASA CEA, so the agreement checks the set-up rather than the thermodynamic data.

Not tried: DWSIM with non-ideal property packages, recycles, distillation columns or dynamic mode; DWSIM's GUI; IDAES; any of DWSIM's bundled libraries' licences beyond `licencas.txt`.
