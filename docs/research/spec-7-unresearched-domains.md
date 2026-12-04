# Spec 7 research: injection moulding, acoustics and lubrication

## Question

Spec 7 lists four domains that were "never researched": injection moulding, acoustics, lubrication and precipitation in alloys. For the first three (precipitation has its own note), does an open engine exist, or does a calculator suffice? What is each engine's licence, read from its own files, and does it reproduce a closed-form answer? Which catalogue rows and which annex should each domain get?

## Finding

Read on 2026-12-03.

### 1. Injection moulding

| Candidate | Version, upkeep | Licence (how read) | Engine line | Notes |
| --- | --- | --- | --- | --- |
| openInjMoldSim (Krebelj) | v7.2; last commit 2021-01-29; first 2017-05-26 (shallow clone of 50 commits, `git log`) | GPL-3.0-or-later: `LICENSE.md` is the GPL-3.0 text, and source headers say "either version 3 of the License, or (at your option) any later version" (59 files) | OpenFOAM 7 (Foundation line, 2019), per README | Modified `compressibleInterFoam`: compressible, non-isothermal, laminar VOF filling, packing and cooling; Tait equation of state; Cross-WLF viscosity; tabulated cp and k; elastic stress in the solid; fibre orientation variant. Validated in Pedro et al. 2020, doi:10.3390/fluids5020084. Forks add crystallisation (Krebelj et al. 2020, doi:10.3390/polym13010138) |
| Port to OpenFOAM v2406 (ESI line) | Reported in a LinkedIn post of 2026-02-28 by a doctoral student; code location not found | Unknown | ESI v2406 | Reports agreement with the v7 dogbone case within 0.63 % (pressure); also reports that compiling against OpenFOAM 7 with GCC 11 made the elastic stress equation diverge, fixed with GCC 9 |
| A third party's integration | GitHub issue `gchen19/AnkusDrive#105` (2026-06) | — | OpenFOAM 7 built from source | Describes openInjMoldSim as "the only purpose-built, peer-reviewed open-source injection-molding solver"; built it beside another OpenFOAM line |
| Moldflow, Moldex3D | — | Proprietary | — | Out of scope |

- **Installability.** OpenFOAM 7 is not packaged for Ubuntu 24.04: the Foundation's apt repository in the research container offers `openfoam11` to `openfoam14` only (`apt-cache policy`). An open issue (#5, 2021) reports that the solver does not compile on OpenFOAM 9. So openInjMoldSim needs either an OpenFOAM 7 build from source (on an older compiler) or a port to the line annex B chooses. No trial was run: building OpenFOAM 7 from source is hours, not minutes.
- **Calculators that suffice at Sketch level.** Fill time from shot volume and flow rate; pressure drop in a round runner for a power-law melt, Δp = 2KL/R · ((3n+1)/n · Q/(πR³))ⁿ; Hele-Shaw mid-plane filling is a field model (Hieber & Shen 1980, doi:10.1016/0377-0257(80)85012-9), so it belongs to the engine. Textbooks: Tadmor & Gogos, *Principles of Polymer Processing*, 2nd ed. 2006 (ISBN 978-0-471-38770-1); Kennedy & Zheng, *Flow Analysis of Injection Molds*, 2nd ed. 2013 (ISBN 978-1-56990-512-8). Material models: Cross 1965, doi:10.1016/0095-8522(65)90022-x; WLF 1955, doi:10.1021/ja01619a008; Tait equation of state. A worked example for the runner pressure drop was not found in this session; one is needed before the calculator is offered.
- **Decision for the domain.** A field engine exists but is tied to an old OpenFOAM line and dormant; calculators cover runner and gate sizing. Put injection moulding with annex I (manufacturing processes built on OpenFOAM VOF and solidification), not a new annex.

### 2. Acoustics

| Candidate | Version | Licence (how read) | Kind | Install |
| --- | --- | --- | --- | --- |
| Elmer `HelmholtzSolve`, `Acoustics` (time-harmonic linearised Navier-Stokes), `HelmholtzBEM` | Git `master` 2026-12-03 (`671f437`) | Module headers: LGPL-2.1-or-later ("version 2.1 of the License, or (at your option) any later version"); Elmer as a whole GPL-2.0-or-later (`license_texts/LICENSES`; the licence policy says most modules are GPL) | FE field engine | Not packaged for Ubuntu 24.04; the Elmer PPA returned HTTP 503 from the container. Not run |
| openCFS | Git `master` 2026-12-01 (`4b6a64b`); releases 2025S, 2026S, 2026W | MIT (`LICENSE`, © Verein zur Förderung der Software openCFS); README: "compiled openCFS binaries will include a number of third party libraries with different licenses" | FE field engine focused on acoustics and vibro-acoustics (arXiv 2207.04443) | Binaries and Docker per README; not run. pyCFS 0.2.1 (MIT) drives it from Python |
| FreeFEM | 4.13 (Ubuntu `freefem++` 4.13+dfsg-1build5) | `FreeFem++` prints "License: LGPL 3+"; Debian's `copyright` file says LGPL-2.1 for `*`, GPL-2 for a Bison-generated parser, BSD-3-clause for the Mersenne Twister. The two disagree; upstream's own file was not read | FE language: the user writes the weak form | apt, one package. Run (below) |
| FEniCSx (dolfinx) | — | LGPL-3.0 (reported; not read) | FE library: the user writes the weak form | Not on PyPI (`fenics-dolfinx` absent); `python3-dolfinx` has no candidate in Ubuntu 24.04 apt; conda only. Not run |
| NGSolve | 6.2.2608 | LGPL-2.1-only (PyPI) | FE library | PyPI wheels; not run |
| k-Wave, k-wave-python | 0.6.2 | PyPI licence text is LGPL-3.0, classifier says GPLv3: to read before use | Pseudospectral time-domain ultrasound | PyPI; not run |
| pyroomacoustics | 0.10.1 | MIT (`dist-info/licenses/LICENSE`, © EPFL-LCAV); compiled extension `libroom` links only libc, libm, libstdc++ and libgcc (`readelf -d`), contains Eigen (MPL-2.0) and pybind11 symbols | Image-source and ray-tracing room acoustics | PyPI. Run (below) |
| acoular | 26.8 | BSD-3-Clause (PyPI) | Microphone-array beamforming, not simulation | — |

- **Trial 1, room acoustics (pyroomacoustics).** A 10 m × 8 m × 4 m room with uniform absorption, image-source method to the order `inverse_sabine` gives, T60 from a 30 dB fit (`spec-7-trials/pyroomacoustics/`):

  | Absorption α | Order | Image-source T60 | Sabine | Eyring |
  | --- | --- | --- | --- | --- |
  | 0.3392 | 47 | 0.587 s | 0.500 s (+17.5 %) | 0.409 s (+43.5 %) |
  | 0.1696 | 95 | 1.304 s | 1.000 s (+30.4 %) | 0.913 s (+42.9 %) |
  | 0.0848 | 191 | 2.812 s | 2.000 s (+40.6 %) | 1.914 s (+46.9 %) |

  The image-source decay in a rectangular room with uniform absorption is longer than both formulas. Sabine and Eyring assume a diffuse field; in a shoebox the late decay is carried by image directions with few reflections (grazing paths), so the decay is not a single exponential. So Sabine or Eyring is **not** a known answer for the image-source method. They remain good calculators in their own range (diffuse field, Kuttruff, *Room Acoustics*, 6th ed. 2016, ISBN 978-1-4822-6043-4, doi:10.1201/9781315372150), and the image method has its own reference (Allen & Berkley 1979, doi:10.1121/1.382599). The run took 19 s.
- **Trial 2, cavity modes (FreeFEM).** Helmholtz eigenfrequencies of a rigid-walled 1.0 m × 0.6 m cavity, P2 elements, c = 343 m/s, against f = (c/2) √((m/Lx)² + (n/Ly)²) (Kinsler et al., *Fundamentals of Acoustics*, 4th ed. 2000, ISBN 978-0-471-84789-2): the first eight modes, 0 to 571.6667 Hz, within 6.41e-07 relative (`spec-7-trials/freefem/`). This is the benchmark to give the annex's acoustic engine (Elmer or openCFS) when it is chosen.
- **Decision for the domain.** Calculators suffice for room reverberation (Sabine, Eyring) and simple duct and cavity modes; pyroomacoustics (MIT, in-process) is a ready engine for room impulse responses. Interior and radiated sound fields need a field engine: Elmer's Helmholtz solver shares annex G's engine; openCFS (MIT) is the stronger acoustics code. A new annex J "Acoustics and vibro-acoustics" is proposed, as it needs its own benchmarks (cavity modes, duct transmission loss, radiation from a pulsating sphere) and couples to annex A for vibro-acoustics.

### 3. Lubrication

| Candidate | Version | Licence (how read) | What it solves | Run |
| --- | --- | --- | --- | --- |
| Elmer `ReynoldsSolver`, `FilmFlowSolver` | Git `master` 2026-12-03 | LGPL-2.1-or-later (module headers) | Transient or steady Reynolds equation; the header names "lubrication and squeezed-film damping"; film flow | Not run (Elmer not installable here) |
| ROSS (Petrobras) | 3.2.0 | Apache-2.0 (`METADATA`); dependencies MIT, BSD, Apache or PSF except certifi (MPL-2.0) and ctREFPROP (NIST statement) | Fluid-film journal, tilting-pad and thrust bearings: Reynolds with Reynolds or mass-conserving cavitation, adiabatic thermal model, stiffness and damping for rotordynamics | Run (below) |
| FreeFEM | 4.13 | As above | Any Reynolds form the user writes | Run (below) |
| slippy | 0.5.2 (last upload 2022-04-04) | MIT (PyPI) | "A python package for tribologists": rough contact, lubrication | Dormant; not run |
| tribology | 0.5.16 (last upload 2019-08-19) | MIT (PyPI) | Functions and constants | Dormant; not run |

- **Trial 3, ROSS short bearing.** A full 360° plain journal bearing, D = 100 mm, L = 25 mm, clearance 50 µm, ISO VG 32 at 40 °C (2.796789e-02 Pa s), 3000 rev/min, isothermal. ROSS's docstring says an exactly 360° pad follows the short-bearing (Ocvirk) approximation, so the known answer is the half-Sommerfeld short-bearing load (Hamrock, Schmid & Jacobson, 2004, ch. 10) evaluated at ROSS's eccentricity (`spec-7-trials/ross/`):

  | Load | ROSS ε | Closed-form load at that ε | Difference | ROSS attitude | Closed-form attitude |
  | --- | --- | --- | --- | --- | --- |
  | 500 N | 0.20816 | 497.03 N | −5.94e-03 | 74.903° | 74.839° |
  | 2000 N | 0.49374 | 1997.85 N | −1.07e-03 | 54.237° | 54.137° |
  | 8000 N | 0.72799 | 8192.54 N | +2.41e-02 | 37.028° | 36.488° |

  Default mesh; the gap grows with eccentricity, as expected for a coarse circumferential mesh. Three runs took 47 s.
- **ROSS install and side effects.** ROSS 3.2.0 requires Python ≥ 3.13, so it cannot share an environment with an Ithax built for 3.11 or 3.12; the scratch environment took 979 MB (numba, CoolProp through `ccp`). On import, `ccp` looks for NIST REFPROP and tries to load `librefprop.so` from the **current directory** (its warning names the trial folder as `ALTERNATIVE_REFPROP_PATH`). A run folder holding a file of that name would be loaded as native code. The adapter must run ROSS from a clean directory or set the REFPROP path explicitly. Both points favour process invocation.
- **Trial 4, plane slider (FreeFEM).** Reynolds equation for an infinitely wide plane inclined slider (L = 0.1 m, μ = 0.05 Pa s, U = 5 m/s, outlet film 20 µm, inlet 40 µm), against W/B = 6μUL²/(h₀²K²)(ln(1+K) − 2K/(2+K)) (Hamrock et al. 2004, ch. 8): 9.930193e+05 N/m both, relative −4.01e-10. It shows that a Reynolds solve is a few lines of an engine's input, and gives annex A a lubrication benchmark.
- **Rule 7 and FreeFEM.** In FreeFEM (and FEniCSx, NGSolve) the input is the weak form of the equation. An adapter that writes weak forms is close to writing a solver, even though the engine assembles and solves. Elmer's ReynoldsSolver and ROSS take physical inputs only. This note proposes FreeFEM as a research instrument for benchmarks, not as an Ithax engine, unless the owner rules otherwise.
- **Calculators.** Sommerfeld number S = (r/c)² μN/P; Petroff friction; Raimondi-Boyd chart values (Raimondi & Boyd 1958, doi:10.1080/05698195808972328 and doi:10.1080/05698195808972330; the published tables are data in a copyrighted paper, the same question as standards' tables); EHL minimum film (Hamrock & Dowson 1977, doi:10.1115/1.3453074); λ ratio of film to combined roughness.
- **Roll-bite lubrication (rolling-mill case).** The inlet film in strip rolling is a calculator: Wilson and Walowit's isothermal formula h = 3η₀γ(U_r + U_s) / (θ[1 − exp(−γ(Y − σ_b))]), with η₀ the ambient viscosity, γ the Barus pressure-viscosity coefficient, θ the bite angle, Y the plane-strain flow stress and σ_b the back tension (Wilson & Walowit, Tribology Convention 1971, IMechE 1972, pp. 164-172, no DOI; the companion extrusion and drawing paper is doi:10.1115/1.3451538; the formula as quoted by Sun et al. 2008 and Schmid et al., *Developments in Tribology of Manufacturing Processes*). With the strip roughness it gives the λ ratio that places a pass in the mixed regime. Mixed-lubrication friction models (Wilson, Marsault & Lin 1998, doi:10.1080/10402009808983754; Patir & Cheng 1978, doi:10.1115/1.3453103) need a solver and belong to a forming engine or to research use. No published worked example with numbers was found in this session.
- **Decision for the domain.** Calculators suffice for journal-bearing sizing (Sommerfeld, Petroff, short-bearing closed form), EHL film checks and roll-bite inlet film. ROSS (Apache-2.0) is a ready engine for fluid-film bearings and rotordynamics; Elmer's ReynoldsSolver covers general thin films. Lubrication rows go to annex A (bearings, with the machine elements) and annex D (roll bite); no new annex.

### 4. Proposed new spec 7 rows

Status words follow spec 7 rule 3 ("planned" until an adapter exists); the trial column says what was run here.

| Effect | Standard model | Engine | Annex | Status |
| --- | --- | --- | --- | --- |
| Mould filling, packing and cooling | Compressible VOF with Cross-WLF viscosity and Tait equation of state | openInjMoldSim (GPL-3.0-or-later, OpenFOAM 7; process) | I | Planned; not run (OpenFOAM 7 not packaged) |
| Runner and gate pressure drop, fill time | Power-law Hagen-Poiseuille; volume over flow rate | Product code (calculator) | I | Planned; worked example to find |
| Room reverberation time | Sabine, Eyring | Product code (calculator) | J (new) | Planned |
| Room impulse response | Image-source and ray tracing | pyroomacoustics (MIT; in-process) | J (new) | Planned; trial run, image-source T60 above both formulas |
| Interior and radiated sound | Helmholtz equation, FE | Elmer HelmholtzSolve (LGPL-2.1-or-later module; process) or openCFS (MIT; process) | J (new) | Planned; benchmark cavity modes (FreeFEM reference run to 6.41e-07) |
| Vibro-acoustics | Structure coupled to Helmholtz | openCFS (to confirm) | J (new), with A | Planned |
| Journal bearing sizing | Sommerfeld number, Petroff, short-bearing closed form, Raimondi-Boyd | Product code (calculator) | A | Planned; Shigley Example 12-1 as benchmark |
| Fluid-film bearing coefficients | Reynolds equation with cavitation and thermal model | ROSS (Apache-2.0; process, Python 3.13) | A, spec 5 rotordynamics | Planned; trial run within 2.41e-02 of the short-bearing load |
| Thin films and squeeze-film damping | Reynolds equation, FE | Elmer ReynoldsSolver (LGPL-2.1-or-later module; process) | A | Planned; benchmark plane slider |
| EHL film in gears and rolling bearings | Hamrock-Dowson film formula | Product code (calculator) | A | Planned |
| Roll-bite inlet film and lubrication regime | Wilson-Walowit inlet film; λ ratio | Product code (calculator) | D | Planned; worked example to find |

The "Lubricated contact | Reynolds equation | Not yet researched | Later" row is replaced by the three lubrication field and calculator rows above. The warning box's list of unresearched domains drops injection moulding, acoustics and lubrication.

## Sources

- openInjMoldSim: `git clone --depth 50 https://github.com/krebeljk/openInjMoldSim` into an empty scratch folder; read `LICENSE.md`, `README.md`, `VERSION.md`, source headers; no code run. Issue #5 and the LinkedIn post <https://www.linkedin.com/posts/ismailhos_openfoam-cfd-injectionmolding-activity-7433603234524667904-ZJ9Z> and <https://github.com/gchen19/AnkusDrive/issues/105>, as returned by a web search on 2026-12-03.
- Elmer: sparse clone of <https://github.com/ElmerCSC/elmerfem> (`LICENSE.md`, `license_texts/`, `fem/src/modules/{ReynoldsSolver,FilmFlowSolver,HelmholtzSolve,Acoustics,HelmholtzBEM}.F90` headers), 2026-12-03.
- openCFS: sparse clone of <https://gitlab.com/openCFS/cfs> (`LICENSE`, `README.md`) and the GitLab API (releases), 2026-12-03; paper arXiv 2207.04443.
- FreeFEM: Ubuntu package `freefem++` 4.13+dfsg-1build5, `/usr/share/doc/freefem++/copyright`, `FreeFem++` banner.
- PyPI JSON for pyroomacoustics, k-wave-python, acoular, slippy, tribology, ross-rotordynamics, fenics-basix, ngsolve, read 2026-12-03; installed `dist-info` for pyroomacoustics 0.10.1 and ross-rotordynamics 3.2.0.
- ROSS 3.2.0 as installed: `ross/bearings/plain_journal.py`, `fluid_film_bearing.py` (the 360° pad note), `lubricants.py`.
- Wilson-Walowit formula: Sun et al. 2008, J. Univ. Sci. Technol. Beijing 15(3), 335; Schmid et al., <https://mtrc.utk.edu/wp-content/uploads/sites/45/2020/08/MANU-20-1045_Publshed-article.pdf>; Sutcliffe, "Surface finish and friction in cold metal rolling" (<https://docest.com/doc/493218/guidelines-for-authors>), all as returned by a web search on 2026-12-03.
- DOIs checked through the Crossref API and ISBNs through K10plus, as in `spec-7-standard-models.md`.

## Decision

Proposed (owner to confirm):

- **Injection moulding joins annex I;** calculators first; openInjMoldSim only after annex B chooses an OpenFOAM line and a maintained port exists or is commissioned.
- **A new annex J, acoustics and vibro-acoustics,** with pyroomacoustics (in-process, MIT) for rooms and Elmer or openCFS for fields; Sabine and Eyring as calculators with a stated diffuse-field limit, never as the image-source method's benchmark.
- **Lubrication joins annexes A and D;** ROSS for fluid-film bearings (process, because of Python 3.13 and the REFPROP lookup), Elmer ReynoldsSolver for general films, calculators for sizing and the roll-bite inlet film.
- **FreeFEM is a research instrument,** used to produce reference answers, not shipped as an engine.

Open questions:

- **Blocking (new annex, milestone):** add annex J "Acoustics and vibro-acoustics" to spec 6? Options: (a) new annex J (recommended); (b) fold acoustics into annex G with Elmer; (c) defer acoustics to a later phase. Default (a).
- **Blocking (guide rule 7):** may an adapter drive a weak-form engine (FreeFEM, FEniCSx, NGSolve) by writing the weak form? Options: (a) no, research use only (recommended); (b) yes, for a fixed, reviewed set of forms shipped as data; (c) yes, generally. Default (a).
- **Blocking (licence acceptance):** ROSS Apache-2.0, pyroomacoustics MIT, openCFS MIT (with its binaries' third-party libraries to read), Elmer module LGPL-2.1-or-later with GPL-2.0-or-later parts, openInjMoldSim GPL-3.0-or-later, to record in `docs/DECISIONS.md` when each annex adopts them.
- **Reversible:** which Elmer build the environment manager installs (Elmer is not in Ubuntu 24.04's archive and its PPA did not answer); a published worked example for the runner pressure drop and for Wilson-Walowit; whether FreeFEM's licence is LGPL-2.1 or LGPL-3.0-or-later (upstream file to read).

## Tested

All runs in the research container (Ubuntu 24.04, 4 cores). Scripts and `output.txt` in `docs/research/spec-7-trials/`:

- `pyroomacoustics/trial_sabine.py`: pyroomacoustics 0.10.1, Python 3.12, scratch environment. Results in section 2.
- `freefem/run_trials.py` with `slider.edp` and `cavity.edp`: FreeFEM 4.13 from apt. Slider load −4.01e-10; cavity modes within 6.41e-07. 0.4 s.
- `ross/trial_short_bearing.py`: ROSS 3.2.0, Python 3.13, scratch environment. Results in section 3.
- **Not run:** openInjMoldSim (OpenFOAM 7 not packaged; propose a non-gating CI job that builds OpenFOAM 7 from `https://github.com/OpenFOAM/OpenFOAM-7` and runs the dogbone tutorial, hours of build); Elmer (not packaged, PPA unreachable; propose the CI job installs the Elmer PPA or builds from source and runs the slider and cavity cases above); openCFS (binary or Docker; same CI proposal); k-Wave; FEniCSx (conda only).

Rerun on 2026-12-04 after every engine launch moved to `run_supervised` in `docs/research/trial_children.py` (review of #303, fourth finding): the FreeFEM slider and cavity trials gave the same results to every printed digit, and peak memory, where printed, within 2.1 MB. Wall times differ because the machine ran the full check suite at the same time, so the times above are kept from the earlier run.
