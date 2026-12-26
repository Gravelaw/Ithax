# JAX: is it feasible for simulation and optimisation? (AJAX)

Measured on 2026-12-26 at main 840411f: Linux, 4 shared CPU cores, no GPU, JAX 0.12.2, Python 3.12. Ithax's own code ran on its Python 3.13. Scripts are in `/tmp/council/jax/`.

## Verdict (4 lines)

JAX works and is easy to install, but do not add it now: no piece on the roadmap needs it, and at up to 10,000 runs plain NumPy or SciPy came within a second or two of it, or won.
The slowness is real, but the simple cure is arrays. The same agent model as arrays in NumPy ran about 80 to 95 times faster than on Mesa, with identical counts at every step.
Two pieces could justify an optional add-on later: fits with many parameters, and system dynamics studies of about 100,000 runs or more.
JAX does not help general queues, whole-number plans, proven optima, FMUs or the calculators.

## Per piece

| id | piece | verdict | measured evidence | what would have to change | milestone |
|---|---|---|---|---|---|
| AJAX-1 | Queues on SimPy | **No** | Only simple first-come queues reduce to a recursion. For M/M/2, 2,000 replications took 1.3 to 1.5 s in NumPy, 1.0 to 1.4 s in Numba and 1.0 to 1.2 s in JAX after compiling. SimPy needs 0.20 to 0.25 s for each replication, so 400 to 500 s. On Ithax's own random streams the recursion matches SimPy to 5e-15. | Failures, shifts, pools, patience, blocking and stores need an event list. A fast path for simple queues would need a rule 7 decision, and NumPy is enough for it. | None. #821 (a search keeps its workers) helps every model. |
| AJAX-2 | System dynamics on PySD | **No now; optional add-on later** | 10,000 parameter sets: JAX 0.16 s after 1.3 s of import and compile; one SciPy call 1.3 s, and more accurate; NumPy 0.75 s. At 100,000 sets: JAX 2.8 to 3.2 s, Numba 4.0 to 4.5 s, NumPy 11.4 to 11.8 s. | I found no JAX engine that reads XMILE. Ithax would have to translate every expression and keep two engines in agreement. | M26 first, without JAX |
| AJAX-3 | Agents on Mesa | **No** | One replication of 10,000 agents: Mesa 9 to 14 s, NumPy 0.11 to 0.14 s, JAX 0.07 to 0.12 s. | Replace the walk over Python objects with arrays. No new package is needed. | A new ticket; look again at M44 |
| AJAX-4 | Plans on HiGHS and SCIP | **No** | Transport plan with 3,600 decisions: HiGHS 0.02 to 0.03 s and exact. MPAX (JAX) took about 3 s at its default tolerance and missed a limit by 1.8e-4. On the camel benchmark, gradient search from 200 starts found the best answer 141 times. | Nothing. MPAX documents linear and quadratic problems only, not whole numbers. A gradient gives a local answer without proof; SCIP gives a proof. | None |
| AJAX-5a | Calibration (#837) | **No now; optional add-on later** | 3 parameters: SciPy 0.09 to 0.18 s, PySD with SciPy 1.0 s, JAX 2.6 to 2.9 s the first time and 0.003 s after. 23 parameters: SciPy with all perturbed models in one call 0.17 to 1.7 s, JAX 3.0 to 4.3 s the first time and 0.09 to 2.2 s after. SciPy and JAX reached the same fit. | Fits with far more parameters, or thousands of fits of one model. | M26, with `scipy.optimize.least_squares` |
| AJAX-5b | Simulation search, Pareto, surrogates | **No** | The gradient of an agent epidemic with respect to the infection rate came out as exactly 0; the true slope is about 13,470 people per unit. Yes/no draws have no gradient, and neither has a number of tills. | Smoothing the model would change it, and so its answer. | M26: scikit-learn, SALib and pymoo stay |
| AJAX-6 | Physical, multibody, physics | **No** | Not run. MuJoCo's own page says MJX-JAX "can be 10x slower than MuJoCo" for one scene on a CPU. JAX cannot differentiate through a compiled FMU. JAX-FEM would mean Ithax writes the weak form, which rule 7 forbids. | A GPU and thousands of parallel scenes, which no milestone asks for. | M25, M25a, M45 to M50 unchanged |
| AJAX-7 | Forecasting, learning from a table | **No** | Not run. The guide names statsmodels (M34) and scikit-learn (M40), both on the CPU. | A milestone for Bayesian models. NumPyro and BlackJAX are maintained and would be the candidates. | None |
| AJAX-8 | Calculators | **No** | Not run. They are closed-form formulas on a few numbers; importing JAX alone takes 0.6 to 0.8 s. | Nothing | None |

## Measurements

"First cost" is import plus compile. Shared cores made repeat runs differ by up to about two times, and the 23-parameter fits by up to ten times or more. Treat small differences as ties.

**Epidemic in system dynamics** (`ode.py <case> <n>`; 12,800 Euler steps). Error is the largest miss of the exact final size of 1,000 people, over the first 300 sets.

| method | sets | first cost s | run s | peak memory MB | error |
|---|---|---|---|---|---|
| Ithax today, whole run with the half-step check (`ithax_sd.py`) | 1 | 0.6 to 0.7 | 1.2 to 1.4 | 258 | 0.22 |
| PySD alone | 1 | 1.3 to 1.6 | 0.11 to 0.14 | 155 | 0.22 |
| PySD, arrays pushed into its constants | 10,000 | 1.0 to 1.7 | 1.0 | 331 | 0.24 |
| PySD's own arrays, with IF and MAX (`pysd_sub.py`) | 1,000 | 2.0 | 52 to 53 | 174 | equal to single runs |
| NumPy, Euler by hand | 10,000 | – | 0.74 | 77 | 0.24 |
| Numba, 4 threads | 10,000 | 1.7 to 2.0 | 0.40 to 0.71 | 182 | 0.24 |
| SciPy DOP853, all sets in one call | 10,000 | 0.6 | 1.3 | 454 | 0.000002 |
| JAX, Euler by hand, float64 | 10,000 | 1.2 to 1.5 | 0.16 | 242 | 0.24 |
| JAX, the same in float32 | 10,000 | 1.2 to 1.3 | 0.07 to 0.09 | 243 | 0.24 |
| Diffrax Dopri8, float64 | 10,000 | 3.1 to 3.7 | 1.4 to 1.5 | 521 | 0.0000003 |
| Diffrax Dopri8, float32 | 10,000 | 3.2 to 3.5 | 1.3 | 423 | 0.0004 |

At one PySD run each, 10,000 sets would take about 20 to 35 minutes; at one full Ithax run each, 3 to 4 hours. Both are extrapolated.

**Agents** (`agents.py`; 10,000 people, 1,500 steps).

| method | replications | run s | ever infected |
|---|---|---|---|
| Mesa engine | 2, then 1 | 18.4, 13.5 | too few to compare |
| NumPy arrays, same random draws | 30 | 3.4 to 4.3 | 8,048 ± 14 (standard error) |
| Numba, same draws | 30 | 1.6 to 1.8 | 8,048 ± 14 |
| JAX float32, own draws | 30 | 2.2 to 3.7, plus 1.2 to 1.4 first cost | 8,055 ± 15 |
| NumPy, counts only (binomial draws) | 10,000 | 1.7 to 2.0 | 8,066 ± 1 |

NumPy equals Mesa at every step (`agents.py ident`: 3 replications of 1,000 agents and 1 of 10,000). The last row shows that a well-mixed model needs no agents at all, but it draws differently, so its numbers differ for the same seed.

**Queues** (`queue_bench.py`; theory from `benchmarks/`). M/M/2 mean wait should be 115.71 s.

| method | replications | run s | mean wait s | distance from theory |
|---|---|---|---|---|
| SimPy engine | 20 | 4.1 to 5.0 | 118.45 | 1.1 standard errors |
| NumPy, project streams | 2,000 | 1.3 to 1.5 | 115.69 | 0.1 |
| Numba, project streams | 2,000 | 1.0 to 1.4 | 115.69 | 0.1 |
| JAX float64, own draws | 2,000 | 1.0 to 1.2 | 116.05 | 1.3 |
| JAX float64, project streams | 2,000 | 1.6 to 1.9 | 115.69 | 0.1 |

The tandem line in NumPy needs no loop: 2,000 replications in 1.9 to 2.2 s gave 268.9 and 60.0 s, against 270 and 60.

## Cost and risks

- **Size.** `jax` and `jaxlib` with two small helpers unpack to 325 MB; Diffrax adds under 3 MB. The `jaxlib` download is 83 MB on Linux and 70 MB on Windows. That is over three times the 100 MB limit for a base package, so JAX could only be an add-on (spec 9). Numba (195 MB) breaks the limit too.
- **Seeds.** JAX cannot produce the PCG64 streams that spec 1 promises. A 64-bit key can be made from the same stream name, and a batch then equals one replication at a time. But JAX promises only the distribution across versions: 0.12.1 changed `poisson` draws, and 0.12.2 changed some `categorical` ones. Drawing in NumPy and computing in JAX keeps the streams and loses the speed gain.
- **Repeatability.** Results were identical on 1 and 4 cores and with AVX2, but differed by 4e-13 on older instructions (`repro.py`). JAX does not promise equal numbers across platforms or releases.
- **float32 is the default.** It cost up to 8e-5 relative in a replication's mean wait (`f32queue.py`). An add-on must switch on float64.
- **Releases.** JAX published 15 releases in twelve months. It is still below 1.0, small breaking changes come with each minor number, and a deprecated function may go after three months. It needs an exact pin.
- **Platforms.** Windows on the CPU is marked experimental, with no NVIDIA support. No Intel Mac wheel is listed. Since 0.12.0 it needs a processor with AVX2, which may exclude old low-tier computers.
- **What is fine.** Licence Apache-2.0; Python 3.12 or later; it resolves with Ithax's locked packages on Linux, and Diffrax resolves for Windows; it runs with no network.
- **Rule 7.** Diffrax and Optimistix are library solvers, so calling them is allowed. A hand-written `lax.scan` Euler loop, the fastest case above, is a solver of our own and is not allowed. The NumPy and Numba Euler rows break the rule too: they are baselines, not proposals.

**State of the libraries** (PyPI, 2026-12-26, except where noted)

| library | last release | licence | state |
|---|---|---|---|
| JAX | 0.12.2, 2026-12-21 | Apache-2.0 | active |
| Diffrax, Optimistix, Lineax | February to May 2026 | Apache-2.0 | 7 to 10 months without a release; still 0.x |
| Optax | 0.2.9, 2026-11-11 | Apache-2.0 | active |
| JAXopt | 0.8.5, 2025-04-14 | Apache-2.0 | no longer maintained, by its own page |
| NumPyro, BlackJAX | December and October 2026 | Apache-2.0 | active |
| MuJoCo, MJX | 4.2.0, 2026-12-16 | Apache-2.0 | active; MJX-Warp has no gradients |
| Brax | 0.14.2, 2026-03-15 | Apache-2.0 | only its training part is maintained |
| JAX-FEM | 0.1.0, 2026-12-21 | GPL-3.0 | young; asks commercial users to make contact |
| MPAX | 0.2.4, 2025-05-14 | MIT | 19 months without a release |
| jax-metal (Apple GPU) | 0.1.1, 2024-10-08 | Apple, all rights reserved | no release in two years |

## The smallest useful first step

It is not JAX. Each step uses packages that Ithax already has.

1. **Agents as arrays (size S to M).** Change `engines/agent/wellmixed.py` to hold states in a NumPy array and keep the same draws. *Acceptance:* for `sir_agents`, `sir_agents_fast` and the template, every count at every step equals today's engine for the same seed, and one replication of 10,000 agents takes under 0.5 s on 4 cores. Mesa then does no work in this model, so `2026-12-06-mesa-dependency` needs a new decision. The half-step check that ASIM-7 asks for also becomes affordable.
2. **M26 studies run many sets in one PySD run.** PySD's own arrays gave results equal to single runs, with IF and MAX, but only pay off above roughly 250 to 450 sets. Pushing arrays into its constants is 50 times faster but fails on `max`. *Acceptance:* 1,000 sets equal 1,000 single runs exactly and take under 60 s.
3. **#837 on `scipy.optimize.least_squares`,** with the half-step check already asked for. *Acceptance:* the known parameters come back within the stated range.

If JAX is tried later, the trial is one research note in M26: Diffrax against step 3 on a real calibration with at least 20 parameters. It passes only if it is at least 5 times faster including compile time, agrees to 1e-6, and installs offline on Windows.

## What would change the verdict

- A user need for studies above about 100,000 runs, or fits with more than about 50 parameters. The 50 is my judgement; I measured 3 and 23.
- A supported GPU target. Everything here is on the CPU, where JAX is weakest.
- A maintained engine that reads XMILE and runs on JAX.
- JAX 1.0, with stable random draws and supported Windows wheels.

## Not checked

- No GPU, Windows, macOS or Python 3.13 run of JAX. Windows was only resolved, not installed.
- Stiff or large system dynamics models, and models with delays or tables. A shared step suits similar parameter sets and may suit very different ones badly.
- MPAX ran with dense matrices and seems to compile again at each solve, so its time is an upper bound. Every number behind a verdict was measured twice; the single-core and older-instruction digests, and the JAX float64 agent run, once.
- MuJoCo, MJX, JAX-FEM, Brax, NumPyro and BlackJAX were read about, not run. Repository activity was not read, only releases.
- Licences come from package metadata, not from the files inside the wheels.

## Sources (read 2026-12-26)

[JAX platforms](https://docs.jax.dev/en/latest/installation.html) · [compatibility policy](https://docs.jax.dev/en/latest/api_compatibility.html) · [changelog](https://docs.jax.dev/en/latest/changelog.html), read back to 0.12.0 · [jaxlib on PyPI](https://pypi.org/project/jaxlib/) · [JAXopt](https://github.com/google/jaxopt) · [MJX](https://mujoco.readthedocs.io/en/stable/mjx.html) · [Brax](https://raw.githubusercontent.com/google/brax/main/README.md) · [MPAX](https://raw.githubusercontent.com/MIT-Lu-Lab/MPAX/main/README.md) · [JAX-FEM](https://raw.githubusercontent.com/deepmodeling/jax-fem/main/README.md). Versions and dates: `pypi.py`, from PyPI's JSON.
