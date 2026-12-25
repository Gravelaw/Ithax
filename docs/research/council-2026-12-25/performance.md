# Performance

## Verdict
For the lesson-sized models Ithax ships, speed is fine, and four workers give 3.3 to 3.4 times the speed of one on idle cores.
It breaks at sizes a real project reaches. A 1,000-block model with ordinary settings simulates to the end, then fails and loses everything while Python lists of time-series rows are assembled (PRF-1).
**Fix PRF-1 first, then PRF-2:** a search spends about 80% of its time starting processes. Keeping one pool made it 4.1 times faster with an identical result.
No GPU work is needed for today's product. A late, separate performance phase is the wrong shape.

## Keep
1. Results do not depend on the number of workers. Every speedup below was held to that rule.
2. `spawn` workers that are small: 37 to 42 MiB each (proportional share), because engines are imported only where they run.
3. The nightly performance job, and the rule "wrap engines, never write a solver".
4. The remote target's use of the system `ssh`, with no stored credentials and careful clean-up.
5. The physics plan's memory estimate before a run (E456). The other domains need the same idea.

## Findings
Scripts are in `/tmp/council/performance/`. Machine: 4 shared cores at 2.1 GHz, Python 3.13.18.

| id | Sev | Finding | Evidence | Status | Fix | Size | Where |
|---|---|---|---|---|---|---|---|
| PRF-1 | **P1** | **Default recording makes larger models fail after the simulation has finished.** Every block records about two measures at 200 times in every replication, held as Python objects until the end. | `big2.py`, 1,000 servers × 30 replications of 24 h, with the 4 GiB limit an 8 GB machine gets: simulated in 18 s, then failed at 45 s with E192. Nothing kept. The hint ("fewer workers or a shorter length") does not help, because the row count depends on neither. At **200 servers × 30** the run is `done`, but its 2,406,000 rows pass the service's 2,000,000-row limit, so the over-time chart is refused. Causes: `process/runner.py` `_table` (row-by-row lists), `replication.py` `TimeSeries`, `service/run_table.py:38`. | NEW; #606 covers only the read side, at M25a | Return arrays from each worker and append one replication at a time, with dictionary-encoded text. My prototype (`colseries.py`, synthetic values) wrote the same 12,006,000 rows in 1.3 s at 143 MiB peak, 7.6 MB on disk, same column types when read back. Then serve one metric at a time (0.23 s). | M | Before beta; move #606 from M25a to M21a |
| PRF-2 | **P1** | **A search mostly starts processes.** Each evaluation starts a worker, which starts a new pool, and all of them import the engine again. | `search.py` and `pool_search.py`, below. The template search on "How many machines?" takes 10 s for 2.2 s of simulation. | NEW | Keep one pool for the whole search. Use `forkserver` with the engine preloaded where the platform has it: 0.01 s for four workers against 0.39 s. Cancel, memory limits and process-group rules must be carried over; the prototype did not do that. | M | M26 at the latest; M21a if possible |
| PRF-3 | **P1** | **A long run that hits a limit loses its finished replications,** and the default 600 s limit falls at a plausible size. | `run_all` keeps outcomes in memory and tables are written only at the end. At the measured 6.5 to 8.3 µs per timed event, 10 million events × 30 replications on 4 cores comes to 575 to 730 s (calculated, not run). | NEW (OPT-3 is the same fault for plans) | Write each finished replication. On a limit or cancel, offer "22 of 30 finished" as a result that says so. Before a run, warn when the estimate passes the limit. | M | With PRF-1 |
| PRF-4 | P2 | **About 90% of a process run is the adapter's own Python, not SimPy.** | `share.py`: 1.31 s for M/M/1, of which bare SimPy timeouts of the same number take 0.12 s. Garbage collection costs nothing measurable. | NEW | Draw random numbers in blocks, then compile the adapter with mypyc: 2.6 to 2.8 times faster, identical numbers. See "Compiling" below. | S, then M | Block draws now; mypyc after SIM-1 and SIM-3 settle the block code |
| PRF-5 | P2 | **Agent models use one core and one Python object per person.** | 4 workers: 2.50 s, 1 worker: 2.72 s (`other.py`); `agent/adapter.py` ignores `workers`. On one NumPy state array with the same draws (`agents.py`): 0.567 → 0.056 s for 1,000 people, 2.555 → 0.109 s for 20,000. Counts identical. | NEW | Run replications through the process adapter's pool. Then hold the well-mixed states in an array. That second step leaves Mesa's per-agent objects behind, so it needs an owner decision on "wrap engines". | S, then M | Pool at M21a; array when agent models grow |
| PRF-6 | P2 | **No budget covers a large model.** The largest budgeted case is 200 blocks, and it checks validation and clicking, not a run. | Spec 3 "Performance targets"; `tests/perf/`. PRF-1 would have been caught by one test. | NEW | Adopt the table in "Future state" as nightly checks. | S | Now |
| PRF-7 | P2 | **Phase 3a is a late phase for work that is cheap now and dear later.** Result formats, pools and per-row Python are architecture. | PRF-1 to PRF-5 all predate physics. | TRACKED BUT WRONG (C4, F6, B3) | Give each milestone a budget. Keep 3a only for tuning physics engines on low and mid tiers. | S | Owner decision |
| PRF-8 | **P1** for remote use | **A remote run dies with the connection.** The host stops the worker after 60 s of silence, so closing a laptop or losing Wi-Fi ends an overnight run and removes its folder. | Spec 1, `remote_host run --lease` (default 60) and "Unless the worker finished … removes the `<folder>`". Read, not run. | NEW (a deliberate choice; reopen it) | Let the host own the run: start detached, write progress to a file, reattach later. Keep the lease as an option. Slurm needs this same design. | L | Before Phase 4; ideally before beta calls remote "ready" |
| PRF-9 | P2 | **Remote is not adequate for heavy use.** It takes every core of the host, enforces no memory limit there, stops at a 4 GiB or 600 s download, needs separate connections per evaluation for sending and fetching, and shares the one-at-a-time queue with local runs. | Spec 1 "How the `remote` target runs a run"; spec 3 "Run queue". | Partly TRACKED (#617, unscheduled) | A core count and memory limit per host; a queue per target; the whole search sent once and run there; #617 scheduled with PRF-8. | M | With PRF-8 |
| PRF-10 | P2 | **The `cluster` contract is one table cell** (sync, `sbatch`, `scancel`). It does not cover waiting in the queue against the time limit, partition, account and wall time, polling, job arrays for replications, or the environment on compute nodes. | Spec 1 "Run targets". | TRACKED BUT WRONG (Phase 4, too thin) | Write the design now with PRF-8 as its base; build in Phase 4. Map replications to a job array. | M (design) | Design before beta, build in Phase 4 |
| PRF-11 | P3 | Spec 0 says Nvidia **or Intel** graphics speed up some solvers. No solver Ithax uses or plans was found to do so on Intel. | HiGHS's GPU guide lists NVIDIA, AMD and Apple [1]; cuOpt needs NVIDIA [2]. | NEW | Say: "Any graphics speeds up viewing. A few optional solvers need NVIDIA." | S | Now |

### Search measurements (PRF-2)

| Search, 4 workers | Evaluations | Pure simulation on 4 cores | Shipped | One pool kept | Gain | Same result |
|---|---|---|---|---|---|---|
| 5 settings (the template) | 7 | 2.2 s | 10.1 s | 3.6 s | 2.8× | yes |
| 20 settings | 22 | 5.0 s | 27.8 s | 6.7 s | 4.1× | yes |

### Other measurements

| What | Measured |
|---|---|
| Scaling, 24 replications of 0.7 s | 1 worker 15.9 s; 2: 8.4 s; 3: 5.9 s; 4: 4.7 to 4.8 s (3.3 to 3.4×) |
| Scaling, 30 replications of 0.06 s | 4 workers only 2.0×, because start-up takes 0.32 s |
| Imports | process runner 0.27 s, Mesa 0.61 s, PySD 0.55 s, service 0.94 s |
| System dynamics (`drug_infusion`) | 1.07 s, mostly import and compilation; not a bottleneck |
| Model load, 1,000 and 3,000 blocks | 0.15 s and 0.53 s |
| 1,230,000 time-series rows | build 1.8 s, write 0.12 s, turn into JSON 1.5 s, 146 MB of text |
| Thread oversubscription | None in process runs, which do no linear algebra. HiGHS ignores `workers` (OPT-15). It matters if `max_concurrent_runs` is raised. |

Some runs were slowed by other work on the machine. I repeated those while watching total CPU use and report the clean ones.

## Compiling the process engine
Compiling the adapter's own bookkeeping does not break the rule: SimPy still schedules every event, and no numerical method is added.

| Option | Result | Verdict |
|---|---|---|
| Block random draws | 1.27 → 1.10 s and 1.75 → 1.58 s. Same bits, but only when a stream serves one distribution, so not for sources with attributes or blocks with patience. | Do it |
| **mypyc on the adapter** | 0.58 and 0.81 s; with block draws **0.45 and 0.69 s**. Same digests; also identical on 50 shipped process models. One line had to change for a mypyc bug. 322 of 610 process tests fail, 321 because tests subclass compiled classes. | Do it later, with pure Python as the fallback. Needs a wheel per platform. |
| Cython without types, SimPy included | No gain (1.19 against 1.24 s; 1.79 against 1.74 s) | No |
| PyPy 3.11 | Plain SimPy 2.3× faster, but no pyarrow, pandas, scipy or highspy wheels | No |
| Python 3.14 free-threaded | All ten key packages resolve to wheels, but four threads gave 1.8× the throughput of one; processes give 3.4× | No; look again yearly |
| Python 3.14, JIT on | 0.70 against 0.67 s | No |
| Subinterpreters | NumPy failed to import in one | No |
| NeXosim or another compiled library | Every block rewritten and all results change (see the simulation seat) | Only if users pass 10 million events after the steps above |

## GPU: where it helps a desktop user

| Use | Honest benefit | Hardware reach | Cost and reproducibility | Advice |
|---|---|---|---|---|
| Rendering (vtk.js, WebGL) | Real, for physics results | Any vendor | Software rendering is the fallback | Yes; the only GPU use to plan by default |
| HiGHS PDLP | Only very large linear plans | NVIDIA, AMD or Apple, but HiGHS must be built locally; no GPU wheel [1] | HiGHS calls it "work in progress", often less accurate; it may reject PDLP's answer [1] | Do not ship |
| cuOpt 26.10 | Large linear and routing problems | NVIDIA Volta or later, 16 GB RAM; Windows 11 through WSL 2 [2] | Apache-2.0 [3], but **2.7 GB to download** over 56 packages (`size.py`), several of them NVIDIA's own libraries. PDLP defaults to 1e-4 accuracy; the deterministic setting I found covers its cuDSS factoriser and is off by default [4] | Optional, user-installed, after M33 and only if users ask |
| FLAME GPU 2 | Millions of interacting agents | NVIDIA only; wheels not on PyPI; still 2.0.0-rc.5, 14 October 2026 [5] | Models need its own agent functions; licence not confirmed first-hand | Refuse for now; PRF-5 comes first |
| Many replications on a GPU | None for queueing models, which branch at every event | — | It would mean writing an engine | Refuse |
| OpenFOAM linear solvers (PETSc, Ginkgo, AmgX) | Large meshes only; just the linear solve moves | Ginkgo layer: NVIDIA, AMD, SYCL; no AMI boundaries, several parts experimental [6]. AmgX: NVIDIA | Each is a build against one OpenFOAM version. Foundation 14 support not found | Not on the desktop; allow on a remote host the user has built |

Under WSL 2, CUDA works on GeForce and RTX cards with only the Windows driver installed [7]. AMD lists a limited set of Radeon cards (search excerpt only); current Intel support is unverified.

**Refuse:** GPU kernels written here, bundling CUDA, any GPU result as the default answer, and any claim of bit-for-bit repeatability on a GPU. Record device, driver and precision in the manifest, and check against the CPU benchmarks.

## Future state
Replace "a performance phase" with budgets per milestone. Proposed for 4 cores and 8 GB:

| Case | Today | Proposed budget |
|---|---|---|
| 1,000 blocks × 30 replications × 24 h, default recording | fails at 45 s | under 30 s, under 1.5 GB |
| 10 million events × 30 replications | about 10 to 12 min (calculated) | under 5 min |
| 20-setting search, small model | 28 s | under 8 s |
| Overhead of one more evaluation | about 1 s | under 0.1 s |
| 100,000 agents × 1,000 steps × 10 replications | about 7 min on one core (scaled from 20,000) | under 1 min |
| Linear plan of 100,000 variables | 13.4 s, 840 MiB (OPT-6) | under 3 s, under 300 MiB |
| Open Results with 1,000,000 rows | up to 146 MB of JSON | first chart under 1 s, under 2 MB sent |

Order: PRF-6, PRF-1, PRF-3, then PRF-2 and the agent pool, then PRF-4. Settle the tier table from these runs now, not after Phase 3.

**Realistic claim:** with these steps Ithax can be quick for studies up to about 10 million events. It will not match compiled commercial simulators per event, and should not claim to.

## Packages

| Package | Advice | Source |
|---|---|---|
| SimPy 4.1.2 | Keep; it is about a tenth of the run time | MIT, https://pypi.org/project/simpy/ |
| mypyc (in mypy 2.5.0) | Add as a build-time tool | MIT, https://pypi.org/project/mypy/ |
| highspy | Keep the CPU wheel | https://pypi.org/project/highspy/ |
| cuOpt, FLAME GPU 2 | Do not add now | [2] to [5] |
| mesa-frames | Do not add; latest is 0.1.0a0 from August 2024 | MIT, https://pypi.org/project/mesa-frames/ |
| submitit 1.5.4 | Consider in the Slurm design; its licence is blank on PyPI, so check | https://pypi.org/project/submitit/ |

Opened 2026-12-25: [1] https://ergo-code.github.io/HiGHS/dev/guide/gpu/ · [2] https://docs.nvidia.com/cuopt/user-guide/latest/system-requirements.html · [3] https://pypi.org/pypi/cuopt-cu13/json · [4] https://docs.nvidia.com/cuopt/user-guide/latest/lp-qp-milp-settings.html · [5] https://github.com/FLAMEGPU/FLAMEGPU2/releases · [6] https://github.com/hpsim/OGL · [7] https://docs.nvidia.com/cuda/wsl-user-guide/index.html

## Journeys

| Persona | Task | Done when |
|---|---|---|
| Plant engineer | Run a 1,000-block plant with default settings on an 8 GB laptop | Results and an over-time chart open |
| Analyst | Search 50 settings before a meeting | The app states the time first, and most of it is simulation |
| Researcher | Start an overnight run on a lab machine, close the laptop, open it next day | The run finished and its results come back |
| Student on a cluster | Send 1,000 replications to Slurm | Queued, running and failed parts are shown, and failed ones can be rerun |
| Anyone | A run hits its time limit | Finished replications are kept and labelled as partial |

## Not checked
- No GPU was available, so every GPU statement comes from documentation.
- Real low-tier hardware, Windows, WSL 2, and more than 4 cores.
- The remote target live: PRF-8 to PRF-10 are read from the spec.
- Slurm's documentation; the Canvas and chart drawing; mutation of the pool prototype under cancel, crash and memory limits.
- The one compiled-build test failure that was not about subclassing.
- GPU licences beyond PyPI's own field for cuOpt; AmgX's licence was not shown on its page.
