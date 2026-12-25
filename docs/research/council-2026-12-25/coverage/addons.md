# Packages and add-ons (seat ADD), 2026-12-25

Nothing in the repo was changed. Prototype and lists: `/tmp/council2/work-addons/`.
"Ran" = run here today, Python 3.13.18, Linux x86_64. Sizes are MB: "dl" = wheel bytes, "inst" = unpacked, no bytecode.
Licence remarks are flags for the owner, not legal advice.

## Answer
1. **Most of the packages the owner named do not need an add-on.** scikit-learn, pyDOE, SALib, OR-Tools, PyVRP, FMPy and
   MuJoCo all resolve with today's locked numpy and pandas on Linux and Windows. Trimmed, all seven add 196 MB unpacked and
   about 70 MB of download. They can go in the base, each in its own milestone.
2. **What needs an add-on:** statsforecast (it conflicts with pandas 3), everything on PyTorch, Gmsh, CalculiX, code_aster,
   OpenModelica, and later Chrono. OpenFOAM and preCICE stay an install the user approves with root, as #308 decided.
3. **The add-on is a pinned list of files with hashes that ships inside the app.** The files go into a folder of their own and
   run in a process of their own, on the Python that Ithax already ships. No second Python, no package manager for the user,
   no resolver at install time. A Python engine is wheels; another engine is conda packages installed by micromamba from an
   exact list. Both were proved here, offline.
4. **Build it as one new milestone in its own lane after the beta.** Nothing in 1.0 needs it. Forecasting (M34), physical
   models that need OpenModelica (M25), PyTorch and all of Phase 3 do.

## Findings that change something already written
| id | Sev. | Finding | Evidence | Do |
|---|---|---|---|---|
| ADD-1 | P1 | **OR-Tools cannot run "in-process" as M31 says, under the project's own rule.** Its wheel holds CBC, CLP, CGL and other COIN-OR libraries. CBC's licence file is EPL-2.0, a licence that `licences.json` allows only in a separate process. Importing CP-SAT loads them all, and deleting CBC and CLP breaks the import. The wheel ships only the Apache-2.0 text, with no notice for these parts. | Ran: `/proc/self/maps` after `from ortools.sat.python import cp_model`; CBC licence read from the conda-forge 2.10.9 package, not from this wheel's build | Give CP-SAT its own driver process, as SCIP has. Change M31's row and add an import contract. The driver costs little; I did not time it. |
| ADD-2 | P1 | **ONNX Runtime's official builds send usage data to Microsoft by default, on Linux too.** This breaks "offline first". | Read: `Privacy.md` in the 1.32.0 wheel ("Telemetry is turned **ON** by default"). Ran: the library holds the address `mobile.events.data.microsoft.com` and the name `ORT_DISABLE_TELEMETRY` | Refuse for the base. As an add-on, only after a trial shows no traffic with it switched off. My own trial runs may have tried to send such events before I read this. |
| ADD-3 | P1 | **A model that needs a missing engine gets wrong advice today.** The message is "no installed engine handles it", and the hint is to change `domain` to another kind of model. | Ran: `engine_issues("forecasting", ...)` gives E102 with that hint | See "A model that needs a missing add-on" |
| ADD-4 | P2 | **statsforecast "resolves" only by going back to an old version.** With the pins the resolver silently picks 1.7.6 instead of 2.1.1, which needs `pandas<3`. (The earlier report saw 2.0.1.) | Ran | Pin versions; never judge a package by "it resolved" |
| ADD-5 | P2 | **Three default conda-forge installs pull in ParMETIS:** code_aster, OpenFOAM 2412 and preCICE. #308 forbids it. `code-aster[build=*nompi*]` 18.2.1 does not. | Ran: dry-run solves | Exact lists only, and a check on each list. SU2 shows no `parmetis` package although the repo found it compiled in, so a name check alone is not enough. |
| ADD-6 | P2 | **PyTorch's size depends on where it comes from.** Linux from the default index: 3,140 MB dl, with CUDA. Linux from PyTorch's CPU index: 223 MB for its wheel. Windows from the default index: 140 MB, CPU only. | Ran | An exact file list removes this trap |
| ADD-7 | P2 | **Spec 6 forbids any environment-manager work before the Phase 2 release.** Full coverage needs that rule lifted. | Read: spec 6 "Engine installation" | Owner question 1 |
| ADD-8 | P3 | The prior packages report says FMPy has no licence in its metadata. The file in the wheel says BSD-2-Clause, and the repo already held this. | Ran; `spec-5-fmpy.md` | Correct the row |

## 1. Verdict per package
"Fits" = the newest version resolves with Ithax's 81 pins on Linux and Windows x64, binary wheels only. matplotlib is
left out by the override Ithax already uses. Licences were read from the files in the wheels, except where noted.

| Package, last release | Fits | dl | inst | What it adds | Licences of what it adds | Verdict |
|---|---|---|---|---|---|---|
| scikit-learn 1.10.0, 2026-12-09 | Yes | 10 | 36 | joblib, threadpoolctl, narwhals, cloudpickle | BSD-3, MIT; libgomp GPL-3 with the GCC exception | **Base** (M26) |
| pyDOE 1.8.0, 2026-11-27 | Yes | 0.1 | 1 | nothing | BSD-3 | **Base** (M26). The import name is now `pydoe`. |
| SALib 1.6.0, 2026-09-19 | Yes | 1 | 4 | dill, multiprocess | MIT, BSD-3 | **Base** (M26). Ran: Ishigami first-order 0.316, 0.438, 0.001. |
| smt 2.15.1, 2026-11-04 | Yes | 43 with matplotlib | 68 without | scikit-learn, jenn, orjson, pyDOE | BSD-3, MIT, MPL-2.0 | **Refuse.** It fails to import without matplotlib, and scikit-learn covers both default surrogates (`spec-5-surrogates.md`). |
| FMPy 0.3.32, 2026-09-09 | Yes | 39 | 97; **21 trimmed** | cmake (75 of the 97), nbformat, jinja2, lark, msgpack | BSD-2; the rest BSD, MIT, Apache-2.0 | **Base** (M25), without cmake and nbformat. Ran: its simulation and FMI 2 and 3 modules import trimmed. No FMU was run. |
| MuJoCo 4.2.0, 2026-12-16 | Yes | 25 | 67; **50 trimmed** | glfw, PyOpenGL, two "studio" packages | Apache-2.0; bundles MPL-2.0 Eigen and others, texts included | **Base** (M25a), `mujoco` and `mujoco-core` only. Ran: full set steps a pendulum; trimmed set imports. The repo's trial was on 4.0.1, so repeat it. |
| OR-Tools 9.15, 2026-01-14 | Yes | 30 | 80 | protobuf, absl-py, immutabledict | Apache-2.0, BSD-3, MIT, **and EPL-2.0 (ADD-1)** | **Base** (M31), separate process. No release in 11 months. |
| PyVRP 0.14.1, 2026-10-16 | Yes | 1 | 4 | vrplib | MIT | **Base** (M33). Ran: imports without matplotlib. |
| statsmodels 0.15.0, 2026-08-27 | Yes | 13 | 44 | patsy, formulaic, narwhals | BSD-3, BSD-2, MIT | **Fallback for M34** in the base |
| statsforecast 2.1.1, 2026-07-16 | **No**, pandas<3 | 142 alone | 434 alone | 26 wheels, its own pandas 2.3.3 among them | Apache-2.0, BSD-3, MIT | **Add-on, the first one** |
| sktime 1.3.0, 2026-11-08 | Yes, but holds scikit-learn at 1.9.1 | 19 | 60 | scikit-base, scikit-learn | BSD-3 | **Refuse:** a layer over others, and it pins a base package back |
| plain SciPy | In the base | 0 | 0 | – | – | Enough for a fit, not for AutoETS; Ithax would write the method itself |
| PyTorch 2.16.0 CPU, 2026-12-17 | Yes | 223 (wheel) | 802 | sympy, setuptools, 6 more | Lists BSL-1.0 and ISC, neither yet on Ithax's allowed list | **Add-on** |
| BoTorch 0.19.0, 2026-12-23 | Yes | 241 | 843 | gpytorch and 18 more | MIT and similar | **Add-on, the PyTorch one** |
| Ax 1.4.0, 2026-12-23 | Yes | 3,202 on the default index | 937 CPU | 44, with IPython and Jupyter widgets | MIT, BSD, ISC | **Refuse for now:** BoTorch gives the method |
| BayBE 0.16.0, 2026-12-18 | Yes | 3,206 on the default index | 1,013 CPU | 25, with polars | Apache-2.0, MIT | **Candidate** when mixture or recipe design needs it |
| BoFire 0.6.0, 2026-12-02 | **No**, numpy<2.5 | 72 without its optimiser | 1,904 with it | 73, with PyTorch, JAX and SCIP | BSD-3 read; JAX and others not read | **Refuse for now** |
| ONNX Runtime 1.32.0, 2026-11-13 | Yes | 28 | 74 | protobuf, flatbuffers | MIT, with many notices | **Refuse in the base (ADD-2)** |

- **ADD-9. Trained models do run without PyTorch.** Ran: a scikit-learn Gaussian process written as ONNX (2,013 bytes) ran with
  scikit-learn not loaded, within 2.4e-13. But Ithax's own surrogates are planned as `surrogates/<id>.json`, so ONNX only
  matters for models users bring. Offer it when a user asks, as an add-on.

### Physics tools
Annexes and licence readings are the repo's; versions and sizes were refreshed today by dry-run solves.

| Tool | Now | Route and size | Windows | Flag |
|---|---|---|---|---|
| Gmsh | 5.0.0, 2026-12-18 | PyPI, 38 dl, 90 inst | Wheel, yes | `LICENSE.txt` GPL-2.0-or-later with exceptions that now name Blossom IV; one part is AGPL-3.0; metadata says AGPLv3+. Texts for parts now ship, so reopen `spec-6-gmsh.md`. Ran: import fails without the system's `libGLU.so.1`. |
| CalculiX | 2.24 | conda-forge, 11 packages, 21 dl, 86 inst | Yes, 154 dl | GPL-2.0-only by the repo's reading; conda says or-later |
| code_aster | 18.2.1 `nompi` | conda-forge, 70 packages, 212 dl | A Windows folder exists; my solve failed | ADD-5 |
| OpenModelica | apt 1.28.0; conda-forge 1.27.2 | conda-forge, 160 packages, 642 dl | Not on conda-forge | GPL-3.0 or OSMC-PL. Spec 5's facts are for 1.27.2. FMI 1.0 goes after 1.28. |
| OpenFOAM | 14 (Foundation, 20261008) | Its own apt repository, 126 for the main package, root | No; WSL 2 | conda-forge's 2412 is another line, with ParMETIS |
| preCICE | 3.5.0 | A `.deb`, root | No | conda-forge build has ParMETIS |
| Chrono | 11.0.0 development build | Its conda channel, 538 for one package | Not checked | MuJoCo covers M25a; keep as a later add-on |

## 2. The add-on design
### Options compared

| Option | Proved | For | Against |
|---|---|---|---|
| A. Extra wheels in Ithax's own environment | Read | Smallest | Cannot hold pandas 2 or numpy 2.4; one bad add-on breaks the app; an AppImage is read-only |
| **B. A folder of wheels per add-on, run by Ithax's Python in its own process** | **Ran** | Any versions; no second Python; nothing stored that names the Python's path, so it survives the AppImage's changing mount; same method on Windows | Repeats numpy and SciPy per add-on; tied to one Python minor version |
| C. A virtual environment per add-on | Judgement | Familiar | It stores the path of its Python, which changes at each AppImage start |
| **D. conda packages from an exact list, installed by micromamba** | **Ran** | The only route to CalculiX, code_aster and OpenModelica without root; hashes built in; offline | Its folder cannot be moved; micromamba is 19 MB more; Windows gaps |
| E. Engine bundles that Ithax builds and hosts | Judgement | One download | Ithax becomes the distributor of GPL engines, with source offers, builds and storage |

**Recommendation: B for Python engines and D for the rest, behind one catalogue, one page and one set of rules.**

### How it works
- **What it is.** An entry in `addons.json`, which ships inside the app: id, plain-language name, what it is for, sizes, and per
  platform a list of files (URL, SHA-256, size, licence, notice files) plus the driver's protocol version. The adapter and
  the driver ship in Ithax itself. **An add-on therefore holds only other people's published files, never Ithax code.**
- **Trust.** The catalogue is as trusted as the app, so version 1 needs no signature of its own. Nothing outside the
  catalogue can be installed from the app. Outside add-ons wait until releases are signed; they are code with the user's rights.
- **Where.** `<data folder>/addons/<id>/<hash of the entry>/`. The folder's name changes when any pin changes.
- **Install.** Show size, licences and free space; download to `.part-…`; check each hash; unpack with the pip Ithax ships
  (`--no-index --no-deps --require-hashes --only-binary`); run the add-on's own small check; rename once. That rename is
  the only step that makes it exist.
- **Update.** The app's new catalogue has a new hash, so the new folder is installed beside the old one, then the old one goes.
  The catalogue may say that an older folder still works, so an offline user is not cut off by an app update.
- **Remove.** Rename, then delete; refuse while a run uses it. Projects and results stay.
- **Check.** "Check this add-on" compares the installed files with the record made at install time.
- **Offline.** "Save for another computer" writes one `.ithax-addon` file and asks for Linux or Windows. On the other machine the
  user opens it. The file carries bytes only; names and hashes come from that machine's own catalogue.
- **Registry and layers.** The adapter is always installed, so its schema, validation and drawing work without the engine. The
  adapter gains one state: ready, or needs add-on X. Today an adapter reads its engine's version while it is being defined, so a
  missing engine makes the whole adapter vanish; that must change. Drivers import nothing from `ithax`, as
  spec 1 says. The manager sits below `service`; only `service` offers routes.
- **Licences.** The page reads each add-on's folder as well as its own list, under a heading per add-on, with full texts, before
  installing and after. An engine that is also Python but not judged compatible needs nothing new: it is already apart.
- **Run targets.** The SSH host needs the add-on too. `remote_host check` must report it.
- **Limits stated plainly.** A separate process is not a sandbox. The hash proves the file is the one Ithax pinned, not that it is
  harmless. Use the memory and time limits that calculators and runs already have.

### A model that needs a missing add-on
It opens, draws, validates and saves. Only Run is refused, with a new issue code and a button:
"This model needs the Forecasting add-on, which is not installed. It downloads 142 MB and uses about 470 MB. [Install] [Install from a file]".
An assistant through MCP gets the same issue, and cannot install by itself.

### Windows and AppImage
- **AppImage.** Read-only and mounted at a new path each start. Option B stores no such path. AppRun waits for processes that use
  the mount's Python, so it already counts these drivers. Conda engines live in the user's folder and do not use the mount.
- **Windows.** The same commands should work, but nothing was run there. Known differences: a folder in use cannot be renamed, so
  removal waits; long paths; a virus scanner may hold a file, so retry the rename; limits need a job object; and
  `files._sync` must be fixed first (PKG-2). CalculiX and Gmsh have Windows builds. OpenFOAM and preCICE do not, and mean WSL 2.

### The prototype (Ran)
`proto/addon.py` (about 100 lines), `driver.py`, `parent.py`, `attack.py`. The parent has pandas 3.1.2 and no statsforecast.

| Step | Result |
|---|---|
| Resolve once and record 26 hashes | 3.4 s |
| Make the carried file from PyPI | 142 MB, 2.2 s here |
| Install from that file with no network (`unshare -rn`) | 3.5 s, 468 MB with bytecode after use |
| First request, and later ones | 4.8 s, then 1.5 s; 0.05 s is the forecast, the rest is importing |
| Answer | 148.0, 154.0, 158.66 for a series made of a line and a sine; the exact values |
| Folder moved, another path to the same Python | Works |
| One byte changed; file cut short; unknown id; `../../x` as id; id not text; missing wheels; extra `../../evil.py`; 9,000-character manifest; 4,000-deep JSON | All refused, nothing installed |
| A changed wheel in a valid zip | Refused: "hash mismatch" |
| Killed in mid-install, then retried | "Not installed", then a clean install that clears the remains |
| Removal | 0.13 s, folder gone |
| CalculiX 2.24 by micromamba from 11 carried files, no network | 0.15 s; `ccx -v` answers; a changed file is refused |

One gap: a refused install left its `.part` folder until the next try. The real one must delete it at once and at start-up. The
extra-file case had no wheels either, so it shows only that names in the file are never used.

## 3. Base, add-on, refused, and the size budget
| Base | Add-on | Refused |
|---|---|---|
| Today's set, plus scikit-learn, pyDOE, SALib (M26), OR-Tools (M31), PyVRP (M33), FMPy trimmed (M25), MuJoCo trimmed (M25a) | Forecasting (statsforecast), Gmsh, CalculiX, code_aster `nompi`, OpenModelica, Bayesian design (BoTorch on CPU PyTorch); later Chrono, ONNX import | smt, sktime, Ax, BoFire, any CUDA build, any ParMETIS build, ONNX Runtime in the base |

- **ADD-10. Budget for the base: 350 MB to download and 1,000 MB unpacked, checked by the package build.** alpha.2 is 270 and 898 MB
  (packages report). The seven additions are 70 and 196 MB. So the base goes over the unpacked limit by about 94 MB, plus
  bytecode, unless it is trimmed.
- **What to trim.** Test folders are 57 MB before bytecode, and Arrow's Flight, S3 and Substrait parts and headers about 59 MB
  (both Ran, sizes only). Nobody has yet run Ithax without them. Dropping Pyomo (OPT-6) gives about 21 MB more.
- **A rule for every new package.** It goes in the base only if its newest version fits the pins on both systems, it adds under
  100 MB unpacked, it needs no system library, compiler or network, and a milestone uses it. Otherwise it is an add-on or refused.

## 4. Where it goes in the plan
**ADD-11. One new milestone, "Add-ons" (say M35), in its own lane, started after the beta.** It must close before M34, before M25's
OpenModelica part and before Phase 3's P3-2. M26, M31, M33, M25a and running ready-made FMUs do not wait for it.

| Part | Holds | Shares files with | Size (Judgement) |
|---|---|---|---|
| a. Manager | Catalogue, install, remove, check, offline file, Python route | Nothing | 3 to 4 PRs |
| b. In the app | Adapter state, the run refusal, `/v1` routes, the Add-ons page, licences | Registry and M31's `Domain` work (#604): go after it | 3 to 4 PRs |
| c. First add-on | Forecasting driver and one template, as M34 | The new domain | M34 itself |
| d. Second route | micromamba, exact lists, ParMETIS check, CalculiX | Nothing | 2 PRs |
| e. Windows | The same tests on a Windows runner | Needs the Windows CI job (PKG-1) | 1 to 2 PRs |

- **First add-on: forecasting.** It is small, has wheels for both systems, and truly cannot live in the base. If the owner wants
  forecasting with no download, statsmodels in the base costs 44 MB instead. It gave the same two values on the test
  series, but Ithax would then choose between ETS forms itself. CalculiX is second and proves the other route.
- **Lane need:** one lane beside today's two, at most two agents.
- **Upkeep is the real cost.** Each entry needs new pins, a licence reading and its benchmark per release and per system. Cap it
  at about six add-ons until someone outside asks for more.

**Tests that gate it**
1. Hostile catalogue and carried file: every case in the table above, plus duplicate names, links, a size that lies and a full disk.
2. A kill at each step (download, check, unpack, before and after the rename), then a restart: never half-installed.
3. A wrong hash is refused, for a wheel and for a conda package, online and carried.
4. Removal while a run uses it is refused; after removal, projects and old results open.
5. The whole path with no network, on the installed package and on the AppImage, started twice so that its path changes.
6. A model needing a missing add-on opens, validates and saves; Run gives the new issue; no advice to change `domain`.
7. App update with an older add-on present. 8. Two installs at once. 9. The licences page lists every installed file's licence.
10. Every catalogue list is checked in CI: hashes, allowed licences, no ParMETIS, no CUDA. The driver imports nothing from `ithax`.

## Questions for the owner
1. **May add-on work start before the Phase 2 release?** Spec 6 (#308) says no. Recommended: yes, after the beta. If no, M34, M25's
   OpenModelica part and Phase 3 stay in one queue.
2. **Is OR-Tools in its own process acceptable, given the EPL-2.0 parts?** Recommended: yes, the rule already used for SCIP.
3. **Download engines only from their own publishers?** Recommended: yes. Hosting copies would make Ithax their distributor.
4. **Effect on 1.0: none proposed.** 1.0 can ship without add-ons.

## Not checked
- Nothing was run on Windows, in WSL 2 or in a real AppImage. "Windows: yes" means that the wheels resolve or a build exists.
- Trimmed FMPy with a real FMU; trimmed MuJoCo stepping; Ithax's own tests with the additions or the trims installed.
- Gmsh, code_aster, OpenModelica and Chrono were solved or listed, not run. Installed sizes were measured only for Gmsh and CalculiX.
- No traffic capture of ONNX Runtime. Whether other packages send usage data was only searched by word in BoTorch, BayBE and Ax.
- Licences bundled deep inside compiled files, beyond OR-Tools and what the wheels' own notices list. OR-Tools' SCIP part was not read.
- Dependents' licences inside BoFire's optimiser set, and those of conda dependencies of the physics tools.
