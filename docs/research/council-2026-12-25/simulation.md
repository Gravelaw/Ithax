# Simulation

## Verdict
The queueing core is right: ten of the models I built agree with theory, exact arithmetic or my own scripts.
One result is badly wrong. When a server with two or more units has a failure, an item suspended on the failed unit also takes up a good unit. Waits come out 4 to 14 times too long and capacity up to 21% too low, with no message, including in a walkthrough example the project ships (SIM-1, P0).
**Fix SIM-1 first, before any other milestone work.** After that, the largest gap is that a service time cannot depend on the item. That stops most real factory, hospital and call-centre models.
Today Ithax suits teaching queues and simple flow lines. It is not yet a replacement for Arena, Simio, AnyLogic or JaamSim on project work.

## Keep
1. Known-answer benchmarks as gates. The method is good; SIM-1 got through because its benchmark checks availability and not the wait.
2. One random stream per component. With shared streams, the variance of a two-against-three-server difference fell to 0.75 of the independent case, and to 0.31 with patience.
3. Student t intervals across replications, paired scenario differences, and NaN with a reported n instead of a silent zero.
4. Warnings before a run: W201 (overload) and W202 (a normal distribution cut at zero, with the mean it really gives) fired correctly in my models.
5. Blocking, reneging and assembly rules that are written down and deterministic.

### Correctness runs
Scripts are in `/tmp/council/simulation/`. Each used the shipped adapter with 95% intervals, and z is in standard errors.

| Model (not in `benchmarks/`) | Engine | Known answer | Result |
|---|---|---|---|
| M/G/1, lognormal service, wait in min | 5.502 ± 0.075 | 5.490 (Pollaczek–Khinchine) | agrees, z +0.3 |
| Uniform arrivals, 3 servers, wait in min | 0.772 ± 0.010 | 0.769 (embedded chain) | agrees, z +0.6 |
| Saturated two-station line, buffer 0, per min | 0.666 ± 0.002 | 0.667 | agrees, z −0.5 |
| The same, buffer 2 | 0.799 ± 0.002 | 0.800 | agrees, z −0.6 |
| Failing second station with blocking, per min | 0.6887 ± 0.0021 | 0.6903 (exact chain) | agrees, z −1.5 |
| Two priority classes, 2 servers, cycle time in min | 2.268 and 4.583 | 2.271 and 4.586 | agree, z −1.4 and −0.1 |
| Filling system, warm-up ends mid-transient, WIP | 50.62 ± 0.19 | 50.62 (integral) | agrees, z 0.0 |
| Impatient callers, 3 agents, queue length | 1.120 ± 0.008 | 1.124 (birth–death) | agrees, z −0.9 |
| Shift 8 h of 24 h, service crossing the end, wait in min | 484.8 ± 8.6 | 485.9 ± 9.1 (own script) | agrees |
| Batch of 4 plus a frame, assembled, units out | 120 | 120 (arithmetic) | exact |
| Interval coverage, M/M/1 wait, n = 5, 10, 30 | 0.928, 0.922, 0.940 | 0.95 | close; slightly low for few runs, as expected with skewed waits |
| **Failures per unit, 2 / 3 / 5 units, saturated, per hour** | **54.7 / 77.6 / 125.7** | **64 / 96 / 160** | **wrong, z −27 / −31 / −52** |
| Two tills, shortest queue, wait in min | 2.44 ± 0.04 | 2.24 ± 0.04 if a customer sees who is being served | rule differs from practice (SIM-6) |
| 10 machines each up 80%, crew for 2, per hour | 16.5 | 80.0 | rule wrong for machines (SIM-2) |

## Findings

| id | Sev | Finding | Evidence | Status | Fix | Size | Where |
|---|---|---|---|---|---|---|---|
| SIM-1 | **P0** | A failure on a server with capacity 2 or more removes two units: the failed one, and a good one that stays idle while items wait. It happens with and without `per_unit`. | `engines/process/blocks.py`: `Server.fail` suspends the hold but leaves it in `self.held`, while `available` has already lost the failed unit; `_fill`, `receive` and `accepts` then compare `held < available`. Smallest case, no randomness: `sim1_min.py` gives 1 item out by 60 min where 2 is correct. Shipped `examples/walkthrough/failure-per-unit`: wait **630 ± 45 min**, correct **46 ± 4**. Realistic case (3 machines, 80% load, a failure every 8 h, 30 min repair): 22.8 ± 2.1 min, correct 5.6 ± 0.3. | NEW | Do not count a suspended hold in `held` until its repair. My scratch patch of that kind restores 64.2 / 95.6 / 160.0 per hour. Add the deterministic case and the saturated rate c·A·μ as benchmarks. Check the `speed` paths too. Say in the changelog that earlier results are wrong. | S | Now, ahead of M23i |
| SIM-2 | P1 | Failed units are taken from the crew on shift. Ten machines with a crew for two almost stop when two machines are down, although eight are up. | Spec 2 "Failure": available = scheduled − failed. `c.py` case 9: 16.5 per hour against 80. The rule alone gives 19.3; SIM-1 probably explains the rest. No warning. | NEW (documented default, should be reopened) | For machines, use min(scheduled, capacity − failed). Keep the present rule only as a named choice for people. | S | With SIM-1; owner decision |
| SIM-3 | P1 | A service time cannot depend on the item. There is no service by product, class or attribute, and no expression. | `model/catalogue.py:347`: a server takes one `service` distribution; attributes are read only by `branch` and priority. Workaround: one server per product sharing a pool, which multiplies the blocks. | NEW. #616 tracks an assign block and class metrics, not this | Service, delay and set-up times chosen by an attribute through a lookup table; then a small safe expression language, reusing the system dynamics expression parser if it fits. | M | New milestone before beta or right after M24 |
| SIM-4 | P1 | Results have means only. There is no percentile, service level, longest wait or spread between items. "80% of calls answered in 20 s" and "95% of patients seen in 4 h" cannot be answered. | `Tally` in `engines/process/statistics.py` keeps a count and a sum. The metric list printed by `e.py` has none; a search of the specs and issues for percentiles finds no plan. | NEW | Per replication: share within a target, 50th/90th/95th percentile and maximum of waits and cycle times, with intervals across replications. | M | M21a, since it changes what Results shows |
| SIM-5 | P1 | A shared pool can lock the model for ever, silently. | `c.py` case 10: 2 triage desks, 1 exam room with no waiting place, 1 shared nurse at 70% load. Throughput **0.00 per hour**, nurse "100% busy", 298 patients inside, no issue raised. Cause: a finished item that is blocked keeps its pool unit. | NEW | Detect a circular wait and end with an issue naming the blocks. Add a setting to release the pool unit when service ends; that is the usual seize, delay, release behaviour. | M | With SIM-3 |
| SIM-6 | P2 | "Shortest queue" ignores the customer being served and sends ties to the first route, so a customer can wait at a busy till while the next one is idle. | `Branch._shortest`; `c.py` case 8: wait 2.44 min against 2.24, and the tills are 86% and 64% busy. | NEW (documented default) | Count items in service too, or offer both rules with this as the default. | S | M21c |
| SIM-7 | P1 | `utilization` counts a blocked unit as busy. In a blocked line the first machine reads 100% although it works 67% of the time, so the bottleneck finding can name the wrong station. | `a.py` case 3, buffer 0. Spec 2 "Statistic definitions" confirms it. | NEW (documented default) | Report the share of time working, blocked, starved, down and off shift for each server and pool. Use "working" for the bottleneck finding. | M | M21a |
| SIM-8 | P1 | No item trace or event log, so nobody can debug or verify a model, and animation has no data to play. | No table of events in `runner.py`; `spec-3-results-visualization.md` says item animation "needs a per-item event trace, which no spec defines". | NEW as planned work | An optional bounded trace of the first replication (item, block, event, time), a table view, then playback on the Canvas. | M, then L | Trace before beta; playback after M23a |
| SIM-9 | P2 | Items still inside at the end are not reported, so an overloaded day looks better than it is. | `e.py`: 96 arrive in 8 h, 47 leave, 49 are missing from the results. The mean wait covers only those who started. W201 does warn here. | NEW | Report the number inside at the end and the share not finished; show it when it is large. | S | M21a |
| SIM-10 | P2 | Failures run on calendar time only, cannot hit a pool, and allow one `failure` per server. A shift end always lets the item finish. | Spec 2 "Failure" and "Schedule"; `catalogue.py:548` accepts a server only; E125. | Partly TRACKED (#616 preemption) | Failures by busy time and by number of items; failures on pools; several per server; shift rules finish or interrupt. | M | After SIM-3 |
| SIM-11 | P2 | #616 has no milestone, yet preemption and class metrics are everyday needs in hospitals. | Issue list, #616 | TRACKED BUT WRONG (unscheduled) | Put it in the milestone of SIM-3. | M | As SIM-3 |
| SIM-12 | P2 | Movement is missing: no conveyor, vehicle, forklift, distance or travel network. | 13 block types in `BLOCK_TYPES`. JaamSim's 2026-01 notes list conveyor work and a job shop example. | NEW | First "transport by a pool with a travel-time table", then conveyors. Path traffic for vehicles comes last. | L | After beta |
| SIM-13 | P2 | Input fitting gives one score (Kolmogorov–Smirnov distance) with no p-value, sample-size warning, shift, gamma, Erlang or beta family. | `model/fit.py`, `_FAMILIES` | NEW | Add gamma and a shifted fit, a Q–Q plot, and a plain line when no family fits: "use the data itself". | S | M21c |
| SIM-14 | P2 | No validation report: nothing compares the model with measured data or records assumptions for a reviewer. | No such item in the build guide's milestones or the journey map. | NEW | A one-page report: inputs and sources, warnings, warm-up check, model against measured values. | M | M29 |

## Coverage
Ranked by my judgement of how many real projects each gap stops. The ranking is opinion, not a survey.

| Rank | Missing construct | Mostly stops | Elsewhere |
|---|---|---|---|
| 1 | Times by item type, attributes, expressions (SIM-3) | Nearly all multi-product work | JaamSim: inputs and outputs usable in expressions [1] |
| 2 | Percentiles and service levels (SIM-4) | Call centres, emergency departments | not checked |
| 3 | Conveyors, vehicles, travel (SIM-12) | Warehouses, assembly plants | JaamSim conveyor [1]; Simio vehicle and conveyor [2] |
| 4 | Set-ups when the product changes | Batch and job shops | Simio Workstation has set-up [2] |
| 5 | Preemption and richer failures and shifts (SIM-10, 11) | Hospitals, maintenance | AnyLogic Service and Downtime [2]; Arena schedule rules [2] |
| 6 | Several resources for one task, or one of several | Hospitals, workshops | AnyLogic Service seizes a number of units [2] |
| 7 | Trace and animation (SIM-8) | Gaining a client's trust | JaamSim 3D graphics [3] |
| 8 | Submodels that can be reused | Large plants | JaamSim nested submodels [1] |

A rework loop is possible today by routing a branch backwards, but it cannot count passes, because no block can change an attribute.

[1] JaamSim 2026-01 announcement, 24 Feb 2026, opened: https://groups.google.com/g/jaamsim-users/c/sGcEQC-HDXQ
[2] Seen only as search excerpts, since the pages refused to open: https://anylogic.help/9/libraries/process-modeling/service.html, https://textbook.simio.com/Workbook6/materials-handling.html, https://info.arenasimulation.com/blog/healthcare-simulation-tips-in-arena-simulation
[3] https://github.com/jaamsim/jaamsim, opened 2026-12-25

## Future state
- **The plan goes wide too early.** M24 to M34 add reliability calculators, physics, routing and forecasting, while the process domain, which most users will meet first, gets no new block. I would insert one milestone, "Process models for real projects" (SIM-3, 5, 10, 11 and set-ups), before M25 and M25a.
- **Add to M21a:** SIM-4, 7 and 9. A results screen polished around means will need rebuilding.
- **Benchmarks:** every block pair that shares capacity (failure, schedule, pool, blocking) needs a check on a wait or a throughput, not only on availability.
- **Number of runs:** the "about 50 replications would be needed" finding is sound. Add "run until the interval is within 5%" as an option.
- **Where Ithax can win:** a free, citable tool for students, small clinics, shops and call centres, with honest intervals and optimisation in the same app. **Where it cannot soon:** 3D material handling against FlexSim, Simio or AnyLogic. JaamSim, also free, is already ahead there.

### Speed
Measured on this shared machine, one replication, one core (`speed.py`): about 76,000 items/s and 150,000 timed events/s on M/M/1, and 124,000 timed events/s on a 20-station line. Plain SimPy managed about 130,000 items/s on the same queue, so the adapter costs under half.
A model with 10 million events takes about 80 s per replication, so 30 replications on 4 cores take about 10 minutes, and a search over 50 settings takes over 8 hours. That is fine for the target users and slow for a large warehouse.

## Packages

| Package | Advice | Licence and source |
|---|---|---|
| SimPy 4.1.2 (24 May 2026) | Keep. The faults found are in the adapter's own bookkeeping, not in SimPy. | MIT, https://pypi.org/project/simpy/ |
| salabim 26.0.9 (3 Nov 2026) | Do not switch. It has animation, but it is also pure Python, so I expect no speed gain (not measured). | MIT, https://pypi.org/project/salabim/ |
| Ciw 3.2.7 (5 Dec 2025) | Consider as a test-only cross-check: it has classes, priorities, blocking, preemption and schedules. Its page states no licence, so check first. | https://pypi.org/project/Ciw/ |
| NeXosim 1.0.0 (3 Feb 2026) | The candidate if a faster second engine is needed. It is a Rust framework aimed at cyberphysical systems, so every block would have to be rewritten. Not before users hit the limit. | MIT or Apache-2.0, https://docs.rs/crate/nexosim/latest |

## Journeys

| Persona | Task | Done when |
|---|---|---|
| Process engineer | Three machines that break down, one repair crew: is a fourth machine worth it? | Throughput matches the hand calculation, and down, blocked and working time are shown apart |
| Production engineer | Five products with their own times and set-ups on shared machines | One server per machine, and times come from an imported table |
| Emergency department analyst | Urgent patients first, shared nurses, a 4-hour target | The share seen within 4 hours has an interval, by class |
| Call-centre planner | Staff each half hour for 80% answered in 20 s | The service level is shown for each half hour |
| Warehouse analyst | Forklifts between dock and racks | Travel time comes from a distance table, and forklift use is shown |
| Consultant | Show a client the model is right | A trace of one item, and a report against measured data |

## Not checked
- The interface: I drove the engine directly, not the Canvas or Results screens.
- `speed` (slowed units) together with SIM-1, preventive maintenance on several units, store policies, and the search and ranking code.
- Prices and size limits of commercial tools: one search returned conflicting or dated pages, so I make no claim.
- JaamSim's shift handling and present preemption support; a search excerpt lists server preemption as an open request.
