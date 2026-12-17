# Ithax: code and architecture reassessment

Assessed `origin/main` at `d1e7332` (2026-12-15) on 2026-12-17, in a 4-core, 15 GB container, Python 3.13.
Scope: code, architecture, quality, security, performance and operations. UX, plan, specs and the Canvas redesign (#538) are covered elsewhere.
Probe scripts are in `/tmp/claude-0/s/872385440431/scratchpad/reassess/probes/`; test timings are in `pytest-full2.log` beside this file.

## Verdict

The code is in good shape for its age: strict layering that a tool enforces, almost no dead code, mypy `--strict` throughout, a 99% branch-coverage gate, and a service that is hardened against other local processes (Host check, token, CSP, `0600` discovery file).
The model loader, the most-attacked surface, held up: of six large shapes of model file, five loaded in linear time.

Three things need attention before the domains multiply:

1. **Resource bounds are the weak class.** Inputs are checked for *shape* thoroughly, but not for the *time and memory* they cost. #539 was one case; I found three more in an afternoon (findings 1 to 3). Third-party decoders (openpyxl, pyarrow, PySD) run inside the service process, so one bad file stalls or kills every project's session.
2. **The model layer is where every new domain lands.** System dynamics touched 10 files in `src/ithax/model`, agents 7. With five or more domains still to come, `building.py` (1,958 lines), `schema.py` and the validation passes will not hold without a domain plug-in seam.
3. **CI is slow for avoidable reasons.** 26% of test time is statistical benchmarks, 17% is the remote target waiting on real subprocess starts, the whole suite runs twice under coverage, and nothing is sharded.

No finding is a wrong-answer defect. Findings 1 to 3 are availability defects that a shared project folder or a data file from someone else can trigger.

## Findings, by severity

### High

**1. A 4.9 KB `.xlsx` holds an import request for about 15 minutes of CPU.** Size S.
- Evidence: `src/ithax/model/data_files.py:582` converts every cell of every row; `:265` skips an all-empty row without counting it. openpyxl's read-only mode yields a full-width empty row for every gap up to the last cell.
- Repro: `probes/p1_xlsx.py`. A workbook with `A1`, `A2` and one cell at column XFD (4,859 bytes, 16.6 KB unpacked, far under every existing limit):

  | Row of the far cell | Time to the refusal |
  |---|---|
  | 20,000 | 18.1 s |
  | 100,000 | 89.2 s |
  | 1,048,576 (extrapolated at 0.89 ms a row) | about 930 s |

- Effect: the request cannot be cancelled and holds the GIL, so every other request slows. Memory stays flat (44 MB). Not run: a variant with a 16,384-name header, which I expect to be *accepted* after the same wait, and then to cost the same on every fit and run that reads it.
- Fix: count scanned rows and scanned cells, empty or not, against a limit (for example `MAX_RECORDS` rows and `MAX_CELLS` cells scanned), and refuse a row wider than the header plus a small margin before converting it.

**2. A 224 KB run table takes 4.2 GB in the service; a 1 MB one ends it.** Size S for a cap, M for paging.
- Evidence: `src/ithax/service/run_service.py:751-754` reads `tables/<name>.parquet` whole, then `to_pylist()`, then builds a dict per row for JSON. There is no row, byte or page limit on `GET /v1/runs/{rid}/tables/{name}`.
- Repro: `probes/p2_parquet.py` runs those two calls on a zstd file of one repeated row:

  | Rows | File | Peak memory | Time |
  |---|---|---|---|
  | 2,000,000 | 56 KB | 1.1 GB | 3.9 s |
  | 8,000,000 | 224 KB | 4.2 GB | 15.5 s |

- Reach: any run folder inside a project folder, so a project received from someone else, or results returned by a remote host. Not verified end to end through HTTP; the two lines were run as they are.
- This is also a plain scaling limit: an honest `timeseries` table of a long stepped run goes the same way.
- Fix now: read the Parquet footer first and refuse above a row and decoded-byte limit. Fix properly: page the route (`?offset=&limit=`), stream CSV, and downsample `timeseries` for charts.

**3. Third-party decoders run in the service process with no memory or time limit.** Size M.
- Evidence: openpyxl (`data_files.py:465`), pyarrow (`run_service.py:751`, `runs/snapshots.py:261`, each adapter's `collect`), and `translate`/`collect` of every adapter run in the service (`runs/targets.py:17-19`). #539 showed pyarrow can abort the process from C++; no Python `except` catches that.
- The nightly fuzz job is Hypothesis only (`.github/workflows/fuzz.yml`). It cannot report an abort or an out-of-memory kill as a finding: the worker just dies.
- Fix: one "decode worker", a short-lived child process with `RLIMIT_AS`, a wall-clock limit and a result passed back as checked plain data. Use it for every data import, run-table read and remote result. An abort or a bomb then costs one refused request (E189) instead of the service. This is what makes Parquet import (#539) safe to merge.

**4. No request-body or model-file size limit outside the data upload.** Size S.
- Evidence: `src/ithax/service/models.py:69` and `settings.py:34` call `await request.body()` with no cap; the Pydantic-bodied routes are the same; `model_store.py:215` reads `model.json` whole. Only `service/data.py` caps its body (64 MiB + 64 KiB).
- Measured: a 10 MB JSON body takes 1.3 s and 152 MB to parse once (`strict_json.read_json`), and a load is several passes over it.
- Fix: one ASGI middleware that refuses a body over a per-route limit from `Content-Length` and while streaming (reuse `_capped` in `service/data.py:84`); a `MAX_MODEL_BYTES` (a few MiB) applied in `ModelStore._raw` and `put`, with an issue code.

### Medium

**5. System dynamics validation is quadratic in the number of components.** Size S.
- Evidence: `src/ithax/model/validation/system_dynamics.py:96` rebuilds `known = {item.id for item in model.components}` once per component.
- Measured (`probes/p3b_loader.py sd`): 8,000 components 3.7 s, 16,000 components 12.1 s, 32,000 components (3.9 MB file) 58.9 s. Every validate, edit and run start pays it, under the project's lock.
- The other five shapes (chain, fan-in, parameters, scenarios, duplicate ids) are linear: 4,000 blocks load in 0.2 to 0.7 s.
- Fix: build the set once in `system_dynamics_issues`. Add a scaling check (finding 12).

**6. Each edit reloads the whole model and returns the whole model.** Size M.
- Measured through `/v1` (`probes/p4_edit.py`), one `set_label` edit:

  | Blocks | Model | Validate | One edit | Edit answer |
  |---|---|---|---|---|
  | 100 | 23 KiB | 25 ms | 37 ms | 12 KiB |
  | 500 | 116 KiB | 101 ms | 147 ms | 62 KiB |
  | 2,000 | 466 KiB | 314 ms | 663 ms | 252 KiB |

- Fine today. It strains a Canvas that sends an edit per drag, and domains with large component counts (multibody, physics meshes).
- Fix: cache the last `LoadResult` by revision in `ModelStore`; let an edit answer with the revision and the changed paths, with the full model on request. Decide this with the Canvas redesign (#538).

**7. No dependency vulnerability scan and no update automation.** Size S.
- Evidence: `.github/` holds six workflows and no Dependabot or Renovate file; no `pip-audit`, `npm audit` or `cargo audit` step.
- The package ships 81 Python distributions (`packaging/linux/requirements.lock`), including SQLAlchemy and Alembic that arrive through Optuna, plus Tauri and its crates.
- Fix: a weekly job running `pip-audit -r packaging/linux/requirements.lock`, `npm audit --omit=dev` in `ui/` and `desktop/`, and `cargo audit`, reporting to an issue as the fuzz job does.

**8. SIGHUP ends the service without cleanup (#337).** Size S.
- Evidence: `SignalServer` (`src/ithax/service/main.py:105-128`) takes over uvicorn's captured signals, and uvicorn captures only SIGINT and SIGTERM. `remote_host.py:231` and the worker already handle SIGHUP; the service is the one entry point that does not.
- Effect today is small (the launcher starts the service in its own session), and `recover_interrupted` repairs it at the next start.
- Fix: install `handle_exit` for SIGHUP inside `capture_signals` and restore the old handler after; move the SIGHUP case of `tests/service/test_faults.py:198` to the stop-signal test, as #337 asks.

**9. Agent and system dynamics adapters share a third of their code.** Size M.
- Measured: 72 of the agent adapter's 206 code lines also appear in the system dynamics adapter (file names, schemas, `_write_parquet`, the replication loop, `collect`).
- Each stepped engine to come (reliability, Modelica/FMU) would copy it again.
- Fix: a `SteppedAdapter` base in `engines/stepped.py` that owns the work folder layout, the record tables, progress, cancellation ticks and `collect`.

**10. Two lock registries grow for ever, and event queues have no bound.** Size S.
- Evidence: `service/commit.py:90` and `service/model_store.py:183` add a lock per folder or project and never remove one; `service/events.py:48` gives each WebSocket listener an unbounded `asyncio.Queue`.
- A long-lived service that opens many projects, or a listener that stops reading, grows without limit. Slow, not urgent.
- Fix: drop a project's locks when it leaves the registry; cap the listener queue and close a listener that falls behind (it re-reads the revision on reconnect anyway).

**11. Three JSON readers with different rules.** Size S.
- Evidence: `strict_json.read_json` accepts `{"a":1,"a":2}` as `{"a": 2}` (measured); the model loader's reader (`model/loading/__init__.py:139-174`) refuses duplicate keys; `ModelStore._parse` (`model_store.py:222`) is a third, with a `noqa`.
- `AGENTS.md` lists duplicate keys under `read_json`, which a reader takes to mean it refuses them.
- Fix: move the duplicate-key hook into `strict_json` as an option that the loader and the store both use; say in `AGENTS.md` which reader refuses what.

### Low

**12. No check catches superlinear time.** Reviews found a cubic chain order (#495), a cubic queue drain (#402) and deep-recursion blow-ups (#486); finding 5 is the next one. Add one property-style test per loader entry point: load at n and 4n, assert the ratio is under about 6. Size S.

**13. The service log is appended for ever.** `launcher/launch.py:110` opens it with `"ab"`; nothing rotates it. Size S: rotate at start when over a few MiB.

**14. Service start costs 2.0 s and 217 MB.** Importing `ithax.service.app` is 1.3 s, of which `scipy.stats` is 0.57 s for one fit route; `installed_adapters()` adds 0.67 s by importing Mesa, pandas, Pyomo, Optuna and pymoo into the service. Lazy-import `scipy.stats` in `model/fit.py`, and let an adapter declare its capabilities without importing its engine. Every e2e test and service test pays this. Size S to M.

**15. `ruff` targets Python 3.11 while the project requires 3.12.** `pyproject.toml:109`. Size S.

## What the reviews keep finding

258 top-level findings on the last 50 closed PRs (39 had any): 21 P1, 145 P2, 92 P3. A keyword tally, so classes overlap:

| Class | Findings | Where |
|---|---|---|
| Process, cleanup, stop bound, lock scope | 52 | `runs/remote.py`, `runs/chain.py`, `service/run_service.py` |
| Spec, record or message left stale beside a change | 48 | `docs/` (76 findings sit on docs files, 29%) |
| Input makes code raise instead of returning an issue | 30 | new loaders: chain, agents, system dynamics, Parquet |
| Time, memory, depth or size not bounded | 27 | PySD nesting (#486), chain order (#495), agents (#509), Parquet (#539) |
| Float, unit and exactness | 27 | engines, calculators |
| A test or guard that does not gate (mutants survive, check bypassed) | 25 | `tests/`, `tests/test_conventions.py` |
| Stale or out-of-order interface state | 24 | `ui/src/data/DataScreen.tsx` (11 in #488 alone) |

Reading:
- "Raises instead of an issue" recurs on every *new* loader, despite the property tests. The tests exist per loader and are written after the code. A shared harness that every new document kind must register with would turn it into a gate.
- "Not bounded" has no helper and no check in `AGENTS.md`. It is the class to add (findings 1 to 5, 12).
- Guard tests are themselves a defect source: 25 findings, and `tests/test_conventions.py` is 1,449 lines of regex and AST checks, and the most-changed code file since November (19 commits). Several findings are "the check misses the next spelling". Prefer type-level or lint-level enforcement (a ruff plugin or import-linter contract) to text scans where one exists.
- `DataScreen.tsx` (1,410 lines) drew 24 state-ordering findings across #488, #496 and #534. It hand-rolls request ordering per feature. That file needs a small state machine or a query cache, not more per-site tests.

## Architecture

**What works.** The layer contract (`model < engines < runs, templates, findings < service < mcp, launcher`) is enforced and has one recorded exception. MCP and the launcher reach the service only through `service_protocol`. Engines are entry points; SCIP's licence boundary is a contract. Function length: 1,800 functions, median 9 lines, 20 on a shrinking allow-list. No sign that the 60-line rule is fragmenting code badly, but `engines/process/blocks.py` has 151 functions in 1,753 lines and is due a split by block family.

**What will strain as domains grow.**

1. *The model layer knows every domain.* Domain conditions sit in 17 `src` files (`validation/experiments.py` has 6, `building.py` 4, `projects_store.py` 4). The `PASSES` table (`validation/passes.py`) is a good start: it makes "which checks run for which domain" explicit. The same is needed for schema keys, component types, default models, reference kinds and summary shape.
2. *The layer exception is the symptom.* `ithax.model.loading -> ithax.engines.registry` (`pyproject.toml:235`) exists because the loader needs the installed engines. Pass them in and delete the exception.
3. *`translate` and `collect` run in the service.* Acceptable for SimPy and HiGHS. Not for Modelica/FMU (compiles and loads native code), multibody or Phase 3 physics (large native libraries, large result fields). They belong in the worker, with the service reading only checked, bounded summaries.
4. *Results are two Parquet tables read whole.* `replications` and `timeseries` will not carry fields, meshes or 3D trajectories. The result contract needs named artefacts with a kind, a size and paged or downsampled access before spec 6 and 7 engines produce output.
5. *One adapter protocol for unlike engines.* `EngineAdapter` has five methods and a `workers` count. Co-simulation (FMU), coupled runs and GPU engines need steps, state hand-over and hardware claims. `runs/chain.py` (564 lines) already builds coupling outside the protocol.
6. *The interface.* Six files over 900 lines (`DataScreen`, `CanvasScreen`, `PlanScreen`, `SettingFields`, `ExperimentScreen`, `ResultsScreen`), each owning its own fetch ordering. Type discipline is good (18 escape hatches in all of `ui/src`, 12 of them array-index keys).

## Recommended refactors, and what they unlock

| Refactor | Size | Unlocks |
|---|---|---|
| **Decode worker**: every third-party decoder in a child with memory and time limits (finding 3) | M | Parquet import (#539), remote results and FMU/Modelica archives without risk to the service; turns a class of P1s into one tested boundary |
| **Domain plug-in**: one `Domain` object per domain contributing schema fragment, component types, validation rows, default model, reference kinds, summary shape; registered like engines | L | Adding reliability, Modelica, multibody and physics as packages instead of edits to 7 to 10 model-layer files; removes the layer exception; lets the Canvas read one description per domain |
| **`SteppedAdapter` base** (finding 9) | M | Reliability and FMU adapters at a few hundred lines each; one place for cancel ticks and record tables, which drew most of #509's 8 findings |
| **Result artefacts with paged access** (finding 2, architecture 4) | M | Large stepped runs today; fields and trajectories for spec 6 and 7; charts that do not load a whole table |
| **Engine work wholly in the worker** (architecture 3) | M | Native engines that can crash or leak without touching the service; a smaller, faster-starting service (finding 14) |
| **A request-ordering primitive for the interface** (one query cache or state machine used by every screen) | M | Ends the largest interface finding class; shrinks `DataScreen.tsx`; a prerequisite worth settling inside #538 |
| **Model cache and incremental edit answers** (finding 6) | M | A responsive Canvas at thousands of blocks |

Order: decode worker and the two size caps first (they close findings 1 to 4), then the domain plug-in before the next domain milestone starts, then results.

## CI speed plan

**Measured.** `pytest -n 4` without coverage, twice: 671 s and 698 s wall for 7,230 tests, about 2,790 worker-seconds. CI's `checks` job took 934 s to 1,761 s over the last three `main` runs and both Pythons (`gh api .../actions/runs/<id>/jobs`, runs 49625447840, 49607102500, 49602647671); within one run the two legs differed by up to 643 s, and either Python can be the slower. `interface` 430 to 597 s, `package` 535 to 699 s, `desktop` 386 to 411 s.

Where the test time goes (items of 0.3 s or more, 2,330 worker-seconds):

| Share | Seconds | What |
|---|---|---|
| 26% | 733 | Statistical checks: `tests/benchmarks` (417), `test_templates.py` (154), the 300-replication example fixture (159) |
| 17% | 483 | Remote target and host tests (`test_remote_target.py` alone 363 s over 49 items, 7 to 12 s each) |
| 15% | 345 | `tests/service` (real services, fault injection) |
| 3% | 76 | PySD scale tests |
| 1% | 23 | `tests/model`: 1,069 tests |

Twenty items are 731 s, a quarter of everything. The top two: `test_spec_5_benchmark[sir_agents]` (164 s in the suite, 100 s alone, single process) and the 300-replication fixture setup (141 s).

**Plan, in order of return.**

1. **Coverage once, not twice.** Run coverage on 3.13 only; run 3.12 without it. The research note (`docs/research/ci-checks-job-time.md`) measured +52% on CPU-bound tests. Saves several minutes on one leg and removes the slower leg's risk of the 45-minute limit.
2. **Split `checks` into parallel jobs.** (a) lint, types, import layers: about 1.5 minutes, fails fast. (b) unit: `tests/model`, `properties`, `findings`, `templates` unit tests, `compat`, the repository tests. (c) runs and service. (d) statistical: benchmarks, templates' reproduction, example models, without coverage. Combine coverage from (b) and (c) with `coverage combine`. Expected wall time: the longest shard, about 7 to 9 minutes on a typical runner, against 16 to 29 today.
3. **Cut the statistical cost, keep the gate.**
   - `sir_agents`: run its 100 replications with 4 workers (it runs serially now), about 100 s to about 30 s.
   - Run benchmarks whose inputs did not change only on `main` and nightly: key a cache on the hash of `src/ithax/engines`, `src/ithax/runs`, `src/ithax/model`, the case folder and `uv.lock`. Most interface and docs PRs then skip 700 worker-seconds.
   - The agent engine itself is slow (about 2 million agent-steps a second, one Python call per agent). Drawing per-step randoms as one array keeps the specified draw order and would speed the engine, its benchmark and its two template tests (69 s) several-fold. Size M, and a product gain.
4. **Remote target tests: stop paying for Python starts.** Each test starts a Python process per step (check, send, run, its worker, fetch, remove; read from the module, not counted), each with about 0.3 s of imports, under load. Share one checked fake host per module, and give the stall tests grace periods of 0.2 to 0.5 s through the constants they already inject (`KILL_WAIT_S`, `REMOVE_WHEN_STOPPED_S`). Target: 363 s to under 120 s.
5. **Remove duplicated work inside the suite.** `test_fast_sh_lint_mode_passes_on_the_repository` (24 s) reruns ruff and mypy that `check.sh` ran a minute earlier; skip it when `check.sh` sets a variable. `test_only_the_walker_finds_references` is 13 s.
6. **Interface job.** e2e is 321 to 456 s for 57 tests on one worker, each starting its own service (2 s of imports, finding 14). Use two or three workers (each test already has its own port and folders), and cache Playwright's browser download. Expected: under 3 minutes.
7. **Rust and packaging.** Add `Swatinem/rust-cache` to `desktop` and `package` (the shell build is about 150 s, and `tauri-driver` is compiled from source in both jobs: 23 to 28 s each, cache the binary). Let `package` download the shell and interface that `desktop` and `interface` built, through `--prebuilt`, instead of building both again inside its 267 to 346 s step.
8. **Path filters.** A docs-only PR needs `decisions` and the docs tests, not the package build. `all-green` already treats skipped as failure, so make the filter a first job whose outputs gate the others and have `all-green` accept a deliberate skip.
9. **Later:** `COVERAGE_CORE=sysmon` when CI moves to Python 3.14, as the research note says.

Steps 1, 2 and 5 are a day's work and should bring `checks` under 10 minutes without removing a test.

## Code health

- **Types.** mypy `--strict` over `src`, `tests` and the scripts. 20 `type: ignore`, 8 `noqa`, 3 `pragma: no cover`, 3 `cast` in 38,400 lines of `src`. Five untyped libraries are fenced by overrides. Healthy.
- **Dead code.** vulture at 80% confidence reports only unused parameters of protocol signatures. None to remove.
- **Function length.** Covered above; the allow-list (20 names) only shrinks.
- **Dependencies.** Exact pins where behaviour is filtered (`pysd==3.14.3`, `pymoo==0.6.2`, `mesa<4`), lower bounds elsewhere, `uv.lock` for both. Upgrade risk sits in three places: seeded outputs asserted exactly (numpy, SimPy), PySD's warning filter and parser depth limits (E411's numbers are tied to one version and one Python), and pyarrow's C++ error handling (#539). Each deserves a small "canary" test file that is the only thing a dependency PR needs to read. There is no automation proposing upgrades (finding 7).
- **Bundle.** The start bundle is budgeted at 248,500 bytes gzipped (`ui/vite.config.ts`), 236,676 when set; ECharts loads lazily. Not rebuilt here. The budget plugin is the right control.
- **Tests.** 7,230 tests; the property tests (20 files) and `tests/compat` (49 saved models, 17 API shapes) are the strongest part. Weak spots: mutants survive in new adapters (25 review findings), and `CanvasScreen.test.tsx` (80 KB) and `DataScreen.test.tsx` (62 KB) mirror the size problem of the screens they test.

## Quick wins

Each is a day or less.

1. Hoist `known` out of `_name_issues` (`system_dynamics.py:96`): 59 s to linear.
2. Count scanned rows and cells in the Excel reader (finding 1).
3. Footer row and byte cap before `pq.read_table` in `RunService.table` (finding 2).
4. Body-size middleware and `MAX_MODEL_BYTES` (finding 4).
5. SIGHUP handler in `SignalServer.capture_signals` (#337).
6. Coverage on one Python only; lint and types as their own job.
7. Skip the in-suite rerun of `fast.sh --lint` under `check.sh` (24 s).
8. Run `sir_agents` with 4 workers.
9. `rust-cache` and a cached `tauri-driver` in `desktop` and `package`.
10. Lazy-import `scipy.stats` in `model/fit.py` (0.57 s off every service start).
11. Weekly `pip-audit`, `npm audit`, `cargo audit` job.
12. `ruff` `target-version = "py312"`.
13. Add "time and memory an input costs" as a review class in `AGENTS.md`, with the scaling test (finding 12) as its check.

## Not verified

- Findings 1 and 2 were measured by calling the product's functions directly, not through HTTP. The 1,048,576-row figure is extrapolated from two measured points.
- CI savings are estimates from local timings and three CI runs; none was tried in a workflow.
- The interface, the Tauri shell and the packaging scripts were read, not built or run here. Bundle size is the repository's own recorded figure.
- Flaky test #516 was read, not reproduced.
- Windows and macOS behaviour was not looked at (Linux first, owner decision B4).
