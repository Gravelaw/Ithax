# Packages, licences, supply chain and platforms

All versions, dates and licences below were read on 2026-12-25 from the PyPI, npm and crates.io JSON APIs, from the lock files, or from the published `v0.2.0-alpha.2` archive, which I downloaded and unpacked. Licence remarks are flags for the owner, not legal advice.

## Verdict
The dependency base is current, permissively licensed for the most part, and unusually well recorded. No known vulnerability was found in the locked Python run-time or npm packages. The weak side is release and reach. Nothing is signed or attested, the bundled Python is behind on security fixes, and the desktop shell ships without its crates' licence texts. **The one thing to fix first is the Windows decision.** StatCounter gives Windows 76% of desktops and Linux 6%. All 81 locked packages already have Windows wheels, so waiting until after Phase 3 is not justified by the dependencies.

## Keep
1. Hash-pinned wheels, a pinned Python and pinned AppImage tools, with a build that fails on an unrecorded package or version (`scripts/package_linux.py:177`).
2. SCIP confined to its own process, enforced by an import contract, with its notices and source addresses shipped.
3. `scripts/audit.sh`, the canary tests for fragile pins, and one decision record per dependency.
4. The overrides that keep matplotlib and five Excel readers out of the package.
5. Platform branches already written for Windows: file lock, folders, detached start, spawn-only workers.

## Findings

| id | Sev. | Finding | Evidence | Status | Fix | Size | Where |
|---|---|---|---|---|---|---|---|
| PKG-1 | P1 | **Postponing native Windows until after Phase 3 contradicts "available to all".** WSL 2 is a poor route for a student or a locked-down office PC. | [StatCounter, Nov 2026](https://gs.statcounter.com/os-market-share/desktop/worldwide/): Windows 76%, Linux 6.12%. A dry-run resolve of the package's 81 pins, binaries only, succeeds for Windows x64. | TRACKED BUT WRONG (M27, #106, #207) | Reopen #207: native Windows preview in M27, with WSL 2 as the fallback. Steps under "Future state". | L | A CI job now; preview at M27 |
| PKG-2 | P1 | **The code is not yet Windows-safe, and no CI would show it.** `_sync` opens each file read-only and calls `os.fsync`. Python uses `_commit()` for that on Windows, and the underlying call needs write access, so I expect every atomic save to fail there. Run memory limits and decode-worker limits also do nothing on Windows. | `src/ithax/files.py:71-73`, called at `:133`; [Python docs](https://docs.python.org/3.13/library/os.html); [FlushFileBuffers](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-flushfilebuffers) "must have GENERIC_WRITE". `runs/limits.py` reads `/proc`; `model/bounded_child.py:143-146` returns without `resource`. Read from code, not run on Windows. | NEW | Open with `O_RDWR`. Use a Windows job object for limits. Add a `windows-latest` job, first allowed to fail; standard runners are [free for public repositories](https://docs.github.com/en/billing/concepts/product-billing/github-actions). | S for the save and job; M for limits | Now |
| PKG-3 | P1 before beta | **The Linux package ships 262 Rust crates by name only, without their licence texts.** MIT, BSD and similar licences ask for the notice to travel with the binary. The crates' licences are also never compared with the allowed list. | In the alpha.2 archive, `THIRD-PARTY-LICENSES.txt` holds no licence text for the crates, and neither does the shell binary. `Unicode-3.0` is shipped but is not in `licences.json`'s `compatible` list, and the build passed. `check_licences` is never given the crates. | TRACKED BUT WRONG (#603 says nothing checks licences at build; Python packages are checked, the crates are not) | Generate the texts at build (cargo-about or similar), check crate terms, and rewrite #603 to that. | S | Beta checkpoint |
| PKG-4 | P2 | **Nothing keeps the bundled Python current.** The package ships CPython 3.13.16. 3.13.18 (2026-10-25) fixes a `tarfile` CVE and an `ssl` chain problem, among others. | `package_linux.py:62-70`; [changelog](https://docs.python.org/3.13/whatsnew/changelog.html). Neither the audit nor Dependabot covers this pin or the libraries inside wheels. SCIP's library carries zlib 1.2.11 (`strings` output). I did not test whether either is reachable. | NEW | Compare the pin with the latest release in the weekly audit; bump it now. Report the zlib version upstream. | S | Now |
| PKG-5 | P2 | **The public pre-release has known advisories that `main` has already fixed.** | OSV on alpha.2's list: cookie 0.18.2 (RUSTSEC-2026-0594), serde_json 1.0.154 (-0649, -0650, -0659), url 2.5.8 (-0592). `main` has only warnings: chrono unmaintained, glib 0.18.5 unsound. Reachability not assessed. | NEW | Cut alpha.3, and add "latest release" as an audit target. | S | Next milestone close |
| PKG-6 | P2 | **A download cannot be tied to its source.** The checksum sits beside the file it checks, so it does not protect against a replaced release. | Release assets are two files and two `.sha256`. No attestation, SBOM or signature step exists in `.github/workflows`. | NEW | A release workflow that builds from the tag, with GitHub [attestations](https://docs.github.com/en/actions/concepts/security/artifact-attestations) (SLSA Build Level 2) and a CycloneDX SBOM. Document `gh attestation verify`. | S | Beta checkpoint |
| PKG-7 | P2 | **Actions are pinned by movable tags.** | 94 `uses:` lines, none by commit; `Swatinem/rust-cache@v2` and `astral-sh/setup-uv` are third-party. [GitHub advises](https://docs.github.com/en/actions/reference/security/secure-use) a commit SHA or a workflow lockfile. | NEW | Pin by SHA; add `github-actions` to `dependabot.yml`, which lacks it. | S | Now |
| PKG-8 | P2 | **Update policy is too coarse.** One monthly pull request mixes Python, npm and Rust, so one failure blocks all, and security updates are off. | #682 and #720 are open and red. The API reports `dependabot_security_updates: disabled`. | TRACKED BUT WRONG (#572) | One group per ecosystem; turn on security updates, secret scanning and push protection. | S | Now, owner setting |
| PKG-9 | P2 | **There is no update channel.** A user cannot learn that a fix exists. | No update check in `desktop/` or the specs I searched. Tauri's [updater](https://v2.tauri.app/plugin/updater/) supports AppImage, NSIS and MSI from a static file on GitHub, and requires a signature. | NEW | First, an opt-in "check for updates" that only notifies. Signed in-app updates later. Stable and preview channels. | S, then M | Beta; M29 |
| PKG-10 | P2 | **The planned forecasting package does not fit.** statsforecast 2.1.1 requires `pandas<3.0.0`; Ithax locks 3.1.2. The resolver falls back to 2.0.1 and adds numba, llvmlite, statsmodels, fugue and others. | `uv pip compile` against the 81 pins; [PyPI](https://pypi.org/pypi/statsforecast/json) | TRACKED BUT WRONG (M34); agrees with OPT-14 | Its own environment, or trial statsmodels' ETS alone. | M | M34 research note |
| PKG-11 | P2 | **stockpyl brings a documentation toolchain to the user.** Its run-time requirements pin Sphinx 4.5.0 and docutils 0.17.1. Last release 2025-05-02. | `uv pip compile`: about 50 extra packages; [PyPI](https://pypi.org/pypi/stockpyl/json) | NEW (M24) | Install without its Sphinx extras through an override, as done for matplotlib, or use it only as a test oracle for cited formulas. | S | M24 |
| PKG-12 | P2 | **The package is large:** 270 MB to download, 898 MB unpacked. | Alpha.2, in MB: pyarrow 170, scipy 109 plus 30 of libraries, pandas 81, pyomo 54. Test folders are 135 and bytecode 170; these overlap the package figures. | NEW | Drop test folders and unused pyarrow parts (Flight, S3, Substrait, headers) after a load test. Drop Pyomo with OPT-6. | M | Beta to M27 |
| PKG-13 | P3 | **A PyPI install would have no interface.** The wheel holds only the two Python packages, and the uv overrides do not reach pip users. | `pyproject.toml`, wheel target; `service/config.py:83-92` | NEW | Put the built interface and templates in the wheel as shared data. This gives Windows and macOS a browser route through `uv tool install`. | S | With PKG-1 |

### Pull requests #682 and #720
Both can be closed.
- **#682** updates 18 Python packages, most of the interface's packages, the Tauri command line and serde_json. `main` took these by hand in d6fd9ac (#709) and 587ff27 (#741).
- **#720** repeats PySD 3.15.0, `@xyflow/react` 13.1.0 and pdfjs-dist 6.5.438, all in `main`.
- **What remains** is `@types/node` 26, which a decision record refuses, and small transitive bumps such as idna.

## Future state

**Windows, in order.** This is weeks of work, not a phase.
1. A `windows-latest` job running the unit and service tests; fix what it finds (PKG-2).
2. A wheel with the interface inside, giving a browser-based Windows and macOS preview (PKG-13).
3. A Windows package: the same Python distribution, PowerShell or executable launchers in place of the three shell scripts, and the Tauri shell, whose bundling is off today (`tauri.conf.json`).
4. A signed installer, then winget.

What does not carry over is run limits, process groups, the shell scripts and the package script. Phase 3 engines are the hard part on Windows, and they should not hold back the engines that already work there.

| Channel | Cost and conditions | Advice |
|---|---|---|
| Microsoft Store, MSIX | [Free, and Microsoft signs it](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options) | Best first signed route; test the service and child processes inside MSIX |
| SignPath Foundation | Free for open source. [Terms](https://signpath.org/terms.html): OSI licence, no proprietary part, already released, named roles, some reputation | Apply after the beta |
| Azure Artifact Signing | About $9.99 a month; individuals only in the USA and Canada (same Microsoft page) | Depends on where the owner lives |
| OV certificate | $150 to $300 a year; EV no longer avoids SmartScreen (same page) | Last resort |
| winget | [Manifest pull request](https://learn.microsoft.com/en-us/windows/package-manager/package/repository); needs a silent installer | After the installer |
| macOS | [99 USD a year](https://developer.apple.com/support/enrollment/). The pins resolve for Apple silicon, not for Intel (cryptography has no wheel) | Browser preview from the wheel; signed app later |
| Flatpak on Flathub | [Rules](https://docs.flathub.org/docs/for-app-authors/requirements): built from source, no network, control of the app id's domain. Manifests may not be AI-assisted, and AI-written code must be disclosed and may be refused | Do not plan on it; the project's commits are AI co-authored |
| conda-forge | highspy, PySD, Mesa, pymoo, PySCIPOpt, SimPy and Optuna are there; no package named `moocore` | Good for universities, after the wheel |
| Docker | Not assessed in detail | Useful for labs and CI, not for beginners |
| Browser (Pyodide) | [Pyodide 314.0.8](https://pyodide.org/en/stable/usage/packages-in-pyodide.html) lists highspy, numpy, scipy, pandas and pyarrow. SimPy is not listed but is pure Python. PySCIPOpt and moocore are absent | A "try it" page for queues and linear plans is feasible. The service needs processes and sockets, so the full app is not. Large; after v0.2.0 |

**Planned packages.** The baseline for new packages in M24 to M34 should be "resolves with the locked pandas and numpy, and adds a known list".

| Package | Milestone | Licence, latest release | Advice |
|---|---|---|---|
| lifelines 0.30.3 | M24 | MIT, 2026-03-05 | Only if confidence bounds are needed. Against the current pins it resolves to 0.30.0 |
| reliability 0.9.0 | M24 | LGPL-3.0, 2025-03-07 | Avoid: one author named, one release since April 2023, needs matplotlib. SciPy covers the core fits |
| stockpyl 1.0.2 | M24 | MIT, 2025-05-02 | See PKG-11 |
| SALib 1.6.0 | M26 | MIT, 2026-09-19 | Add; override matplotlib |
| smt 2.15.1 | M26 | BSD-3-Clause, 2026-11-04 | Add if the trial holds. Brings scikit-learn 1.10.0, whose Gaussian process may be enough alone |
| FMPy 0.3.32 | M25 | No licence in its PyPI metadata; read the file first. 2026-09-09 | Add; its requirements include cmake and nbformat, so trim them |
| OpenModelica | M25 | OSMC-PL on conda-forge, 1.27.2 | On request and in a separate process, as planned; owner to accept the licence |
| MuJoCo 4.2.0 | M25a | Apache-2.0, 2026-12-16 | Add; now also pulls in "studio" packages and OpenGL, so check what is needed |
| OR-Tools 9.15 | M31 | Apache-2.0, 2026-01-14 | Add; resolves; record the bundled solvers |
| PyVRP 0.14.1 | M33 | MIT, 2026-10-16 | Add, pinned |
| libcosimpy 0.0.6 | Co-simulation | MPL-2.0, 2026-06-30 | Watch: no macOS wheel, 0.0.x |
| Gmsh 5.0.0 | Phase 3 | Metadata says AGPLv3+; its licence file says GPL-2.0-or-later with exceptions, and it now ships an AGPL-3.0 component. 2026-12-18 | Good fit, but the specs assume 4.15.2. The wheel now carries texts for its parts; reopen the licence note |
| meshio 5.3.5 | Phase 3 | MIT, 2024-01-31 | Watch: no release in almost three years |
| VTK 9.7.3 | Phase 3 | BSD, 2026-12-21 | Avoid in the service: 139 MB; vtk.js covers viewing |
| pyprecice 3.5.0 | Phase 3 | LGPL-3.0, 2026-11-12 | Source only, so it needs a compiler; keep it with an engine bundle |
| ccx2paraview 3.2.0 | Phase 3 | GPL-3.0, 2024-12-19 | Separate process or avoid; stale |

## Packages

"Rel." is the number of releases in the last 12 months. "Current" means the lock holds the latest version. Maintainer counts and repository archive status could not be read for Python packages, so health here means release cadence. Import sites are under `src/ithax/`.

**Python, direct (run time)**

| Package | Locked | Latest | Licence | Rel. | Used for | Risk | Verdict |
|---|---|---|---|---|---|---|---|
| defusedxml | 0.7.1 (2021-03-08) | current | PSF-2.0 | 0 | No direct import; openpyxl uses it when present | Dormant but small | Keep |
| fastapi | 0.168.3 (2026-12-17) | 0.168.4 | MIT | 116 | `service/` | Very frequent releases | Keep |
| chardet | 7.7.0 (2026-10-18) | 7.8.0 | 0BSD (7.x) | 18 | Through PySD | Older versions are LGPL; floor set | Keep |
| highspy | 1.16.1 (2026-12-02) | current | MIT | 7 | Through Pyomo | Low | Keep |
| jsonschema | 4.26.0 (2026-01-07) | current | MIT | 1 | `model/schema.py` | Low | Keep |
| mesa | 3.5.4 (2026-11-26) | 3.5.5 | Apache-2.0 | 12 | `engines/agent/` | Version 4 will break | Keep, watch |
| mcp | 2.4.0 (2026-12-18) | 2.4.1 | MIT | 23 | `mcp/` | Fast moving; brings cryptography, OpenTelemetry | Keep, watch |
| numpy | 2.5.5 (2026-11-15) | current | BSD-3-Clause and others | 14 | Everywhere | Seeded results may move | Keep |
| openpyxl | 3.1.5 (2024-06-28) | current | MIT | 0 | `model/data_files.py` | No release in 30 months; reads outside files, in a bounded child | Watch; python-calamine is a candidate, not trialled |
| optuna | 5.1.0 (2026-11-16) | current | MIT | 6 | `runs/search.py` | Brings SQLAlchemy and Alembic | Keep |
| packaging | 26.4 (2026-11-23) | current | Apache-2.0 or BSD-2-Clause | 8 | `service/licences.py` | None | Keep |
| pint | 0.26.2 (2026-10-19) | current | BSD-3-Clause | 8 | `model/units.py` | Low | Keep |
| pyarrow | 26.0.1 (2026-11-03) | 27.0.0 (2026-12-21) | Apache-2.0 | 8 | Results, Parquet | Largest package | Keep, trim |
| pydantic | 2.14.4 (2026-11-19) | current | MIT | 18 | Request bodies | Low | Keep |
| pymoo | 0.6.2 (2026-06-28) | current | Apache-2.0 | 1 | `runs/pareto.py`, `runs/search.py` | Slow; brings LGPL moocore for one method | Watch; Optuna also has an NSGA-II sampler (not tested) |
| pyomo | 6.11.0 (2026-11-19) | current | BSD-3-Clause | 3 | `engines/optimize/solver.py` | 54 MB for one file's use | Drop with OPT-6 |
| pysd | 3.15.0 (2026-12-02) | current | MIT | 1 | `engines/system_dynamics/` | Brings pandas, xarray, lxml, black, portion; exact pin justified | Keep, watch |
| pyscipopt | 6.3.0 (2026-10-11) | current | MIT wrapper | 4 | `ithax_scip_driver` only | Bundled licences, below | Keep, separate process |
| python-multipart | 0.0.37 (2026-12-18) | current | Apache-2.0 | 16 | Uploads, through FastAPI | Parses outside input | Keep, update fast |
| scipy | 1.18.1 (2026-08-21) | current | BSD-3-Clause | 8 | Fits, statistics | 139 MB with libraries | Keep |
| simpy | 4.1.2 (2026-05-24) | current | MIT | 1 | `engines/process/` | Slow but stable | Keep |
| uvicorn | 0.58.0 (2026-12-16) | current | BSD-3-Clause | 24 | `service/main.py` | Low | Keep |
| websockets | 17.4 (2026-10-30) | current | BSD-3-Clause | 9 | Through uvicorn | Low | Keep |

**Notable transitive Python**

| Package | Locked | Licence | Brought by | Note |
|---|---|---|---|---|
| moocore | 0.3.2 | LGPL-2.1-or-later | pymoo | In-process; texts and source shipped |
| portion | 2.6.3 (2.6.4 out) | LGPL-3.0-or-later | PySD | In-process, pure Python; texts shipped |
| pandas, xarray | 3.1.2, 2026.12.0 | BSD-3-Clause, Apache-2.0 | PySD | 98 MB together |
| lxml | 6.2.1 | BSD-3-Clause; bundles LGPL libiconv | PySD | Parses outside XML; text shipped |
| black | 26.12.0 | MIT | PySD | A code formatter shipped to users; harmless |
| tqdm, pathspec | 4.70.1, 1.1.1 | MPL-2.0 (tqdm also MIT) | Optuna, black | Compatible by the project's list |
| wrapt | 2.5.2 | BSD-2-Clause | pymoo, through Deprecated | Fine |
| cryptography | 50.0.2 (51.0.1 out) | Apache-2.0 or BSD-3-Clause | mcp | No Windows ARM or Intel Mac wheel at this version |
| numba | not installed | BSD | statsforecast, if added | See PKG-10 |

**Python, development:** pytest 9.2.0, pytest-xdist 3.9.0, pytest-cov 7.1.0, ruff 0.17.8 and mypy 2.5.0 (all MIT), import-linter 2.18 (BSD-2-Clause): current. Hypothesis 6.177.1 (MPL-2.0; 6.179.0 out), types-jsonschema 4.26.0.20261220 (Apache-2.0; 20261224 out) and httpx2 2.18.1 (BSD-3-Clause; 2.18.2 out) are days behind. Keep all. OSV lists one advisory against pillow 13.0.0 in `uv.lock`; it comes only with matplotlib, which is never installed.

**Interface and shell**

| Package | Locked | Latest | Licence | Used for | Verdict |
|---|---|---|---|---|---|
| @fontsource-variable: Atkinson Hyperlegible Next, Bricolage Grotesque, JetBrains Mono | 5.3.1, 5.3.2, 5.3.1 | current | OFL-1.1 | Type; licence texts shipped | Keep |
| @phosphor-icons/react | 2.1.10 (2025-05-22) | current | MIT | Icons | Watch: no release in 19 months, one npm maintainer |
| @xyflow/react | 13.1.0 (2026-12-10) | current | MIT | Canvas | Keep |
| echarts | 6.1.0 (2026-05-19) | current | Apache-2.0 | Charts; NOTICE handled | Keep |
| react, react-dom | 19.3.1 (2026-10-14) | current | MIT | Interface | Keep |
| vite; @vitejs/plugin-react | 8.4.4; 6.3.1 | 8.4.6; 6.4.0 | MIT | Build | Keep |
| vitest, jsdom, @testing-library/* | 5.1.2, 31.3.0, four packages | current | MIT | Tests | Keep |
| @playwright/test, playwright-core, pdfjs-dist | 1.66.1, 1.66.1, 6.5.438 | current | Apache-2.0 | Tests | Keep |
| @axe-core/playwright | 4.14.1 | current | MPL-2.0 | Tests only | Keep |
| typescript; @biomejs/biome | 7.1.2; 2.6.11 | current; 2.6.12 | Apache-2.0; MIT or Apache-2.0 | Types, lint | Keep |
| @types/react, @types/react-dom | 19.3.4, 19.3.0 | current | MIT | Types | Keep |
| @types/node | 22.19.1 | 26.6.12 | MIT | Types | Held on purpose |
| @tauri-apps/cli | 2.13.1 (2026-12-12) | current | Apache-2.0 or MIT | Build | Keep |
| tauri; tauri-build | 2.12.5; 2.7.4 (2026-10-21) | 2.13.1; 2.8.1 | Apache-2.0 or MIT | Shell | Update; the command line is already 2.13.1 |
| serde_json | 1.0.157 (2026-12-07) | current | MIT or Apache-2.0 | Shell | Keep |

The shell's Linux stack uses the GTK 3 bindings (gtk 0.18.2, glib 0.18.5), which carry the standing glib warning until Tauri moves on.

### Licence flags for the owner
1. **SCIP.** The PySCIPOpt wheel holds Ipopt (EPL-2.0), CppAD (EPL-1.0) and MUMPS (CeCILL-C). The project does not judge these compatible with a combined AGPL-3.0 work, so the separate process is essential. No GMP is recorded in this wheel. The texts and source addresses are shipped.
2. **LGPL code in-process:** moocore, portion, libiconv and libquadmath. All are replaceable by the user in the unpacked archive; the AppImage must be extracted first.
3. **AppImage runtime.** Only its MIT text is shipped, yet it is statically linked. The licences of the libraries linked into it, FUSE support among them, need checking.
4. **Hand-kept record.** `licences.json` is checked for version, not against each package's own metadata, so a licence change inside a version bump depends on a careful reader.
5. **Template data.** Every template records a licence in `template.json`. I did not verify the sources.

## Journeys

| Persona | Task | Done when |
|---|---|---|
| Student on Windows, no administrator rights | Install and get a first result | Under 10 minutes, no WSL, no security block |
| IT administrator | Check a download before a lab rollout | One command proves which commit built it; an SBOM is attached |
| Existing user | Learn of a security fix and update | The app says so if asked to check; projects still open |
| macOS user | Try Ithax in a browser from one command | First template result; limits stated |

## Not checked
- Nothing was run on Windows, WSL 2 or macOS. PKG-2 is read from code and vendor documents.
- Whether any advisory in PKG-4 or PKG-5 is reachable in Ithax.
- Bus factor, repository activity and archive status of Python projects: GitHub access outside this repository was refused.
- `cargo audit` itself; I queried OSV for the same lock file. Two builds were not compared for reproducibility.
- The AppImage file was not opened; notices were read in the archive, which holds the same tree.
- Control of the `ithax.org` domain, which the app id `org.ithax.desktop` implies.
