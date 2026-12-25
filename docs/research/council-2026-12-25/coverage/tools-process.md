# TOOL: what Ithax should build from the way AnyLogic, FlexSim and Simul8 work

**Answer.** Ithax already has, or has an issue for, most of what an everyday user of these tools does. **Ten things have no issue.** Four belong in M24a before 1.0: a repair that needs a person, a bed or tool that stays with the item through several steps, arrivals in groups or from a list of times, and costs with a profit. A fifth, small one (extend a run until its range is narrow enough) fits M21a. To keep 1.0 the same size, move **conveyors** from M24a to after 1.0 and keep the travel-time table. Five wait until after 1.0. On optimization, Ithax's search is already at least as careful as the others are documented to be; what is missing is setting it up easily, time and step settings, and an objective in money.

Marks: **Read** (official page or repo file), **Ran** (script here), **Judgement**. Rank and size are Judgement; no user survey exists. Size: S 1 to 2 pull requests, M 3 to 5, L 6 or more. Behaviour only was taken from the products; no text, icon or design. The owner's stop-the-line threshold is #809's and is left alone.

## 1. How a user works in those tools (Read; sources in section 6)
- **TOOL-1. Item types.** A label or custom field on the item drives its time, set-up and route. Simul8 also puts work type, step, station, time and set-up in one table. For anything further, AnyLogic takes Java fragments and Simul8 its own script.
- **TOOL-2. Crews.** A resource has a number, a shift pattern and travel time; a step can take several kinds; a resource can be taken at one step and given back at a later one; an end of shift may interrupt or wait.
- **TOOL-3. Breakdowns.** Counted by clock time, busy time or cycles; several per machine; a repair can need a person; planned maintenance beside random failure. FlexSim can take a group of machines down together.
- **TOOL-4. Runs.** Warm-up, length, replications, a table of scenarios, a grid over ranges. Simul8 recommends a number of runs for a wanted precision and extends a finished trial without rerunning it. FlexSim skips runs whose results it already has.
- **TOOL-5. Optimization.** AnyLogic, FlexSim and Simul8 all wrap OptQuest, which is proprietary (AnyLogic also has a genetic engine). The user gives an objective, variables with minimum, maximum and step, limits, a starting guess, and a stop by count, time or no improvement. AnyLogic can vary the replications for each setting. Simul8 combines goals by weight, by target or as a front.
- **TOOL-6. Other studies (AnyLogic).** Parameter variation, compare runs, Monte Carlo, sensitivity of one input, and calibration by the smallest root mean square error against data.
- **TOOL-7. Agents and stocks (AnyLogic).** States with transitions by time-out, rate, condition, message or arrival; contact networks; stocks and flows with table functions; all three kinds of model can read each other while they run.

## 2. The build list, ranked by how many everyday users would miss it
"Has" cites spec sections; block settings were read in `src/ithax/model/catalogue.py`.

| # | Capability | Ithax today | Verdict | Where |
|---|---|---|---|---|
| 1 | Time and set-up by item type, results by type | One `service` per server; attributes steer only a branch and priority. `setup` is refused (E121, Ran) | **Match**, with fields and a safe expression, never script | M24a, #851, #616 |
| 2 | Percentiles, share within a target, unfinished items | Means only (spec 2 "Outputs") | **Match** | M21a, #819 |
| 3 | Share of time working, blocked, starved, down, off shift, setting up | `utilization` counts blocked as busy | **Match**. Add "setting up" and "waiting for a person" when M24a builds them | M21a, #820 |
| 4 | Scenario table and comparison | Scenarios with paired differences (spec 2 "Experiment manager"): stronger than side-by-side averages | **Has**; the one-table view is #593 | M21a, #593 |
| 5 | **Costs, revenue, profit; optimize money** | None in a process model; an objective is one metric | **Match** | **NEW-1**, M24a |
| 6 | **Repair that needs a person** | A repair only takes time (`failure`) | **Match** | **NEW-2**, M24a |
| 7 | **A resource kept through several steps** | A pool unit is given back with the server's | **Match** | **NEW-3**, M24a |
| 8 | Several kinds of resource for one step, either-or crews | One `pool` per server | **Match** | M24a, #851 |
| 9 | **Arrivals in groups, or from a list of times** | Gaps, or a rate by period. Both forms refused (E121, Ran) | **Match** | **NEW-4**, M24a; #610 only turns times into gaps or a rate |
| 10 | **Enough runs, and more runs added to a finished one** | `not_enough_runs` names a number; #595 adds a button, which reruns everything | **Match**, and say it plainly | **NEW-5**, M21a |
| 11 | Setting up a search in one form | Objective, limit and ranges sit on different screens | **Match** | M26, #607 |
| 12 | Limits on a search's inputs; "too close to call" | Limits on results only | **Match** the first, **better** on the second | M26, #836 |
| 13 | **Search: step, starting guesses, stop by time** | Starts from the current values; stops at a count; steps for whole numbers only | **Match** | **NEW-6**, M26 or after |
| 14 | Which setting is best, under chance | KN selection with a stated guarantee, fresh random numbers to confirm (spec 2 "Simulation-based optimization") | **Has.** Keep; I found no such statement in the pages I read | – |
| 15 | Extra replications only for settings still in doubt | KN does this without limits; not with limits | **Do differently**: KN, not the per-setting stop rule | No issue: record as a limit in #836 |
| 16 | Several goals | Front by NSGA-II; plans also have weights | **Has.** Skip weights in a search: NEW-1 gives the honest weight, money | – |
| 17 | Grid, Monte Carlo, sensitivity | Specified, not built (spec 5 "Design studies") | **Match**; Sobol and space-filling designs go further | M26, #288 |
| 18 | Calibration to data | None | **Match**, plus a range for each parameter | M26, #837. Ask that a process metric can be fitted too |
| 19 | Weekly shifts | A `period` of 7 d works (Ran) | **Has**; put "days of the week" in the form | M21c, #823 |
| 20 | **Holidays, and what a shift end does** | One repeating pattern; an item always finishes | **Match** | **NEW-7**, after 1.0 |
| 21 | Failures by busy time or cycles, several per machine, on pools; preemption | Clock time, one per server | **Match** | M24a, #851, after #809 |
| 22 | Travel between steps | `delay` with a fixed or random time | **Match** as a table of times | M24a, #851 |
| 23 | Conveyors, accumulating or not | None | **Match, later** | Take out of #851; new parent after 1.0 (question, section 4) |
| 24 | Watching items move | No trace | **Do differently**: replay one recorded run over the flat drawing, with a table | M23b, #850 |
| 25 | A state chart over time (machine rows) | None | **Match**, from the same trace | One line in #850 |
| 26 | Reusable groups of blocks | None | **Match** | M23b, #850 |
| 27 | **Results by hour of day** | `timeseries` shows queue length only | **Match** | **NEW-8**, after 1.0 |
| 28 | **Items already there at the start** | Only `store` has `initial`; warm-up is the workaround | **Match** | **NEW-9**, after 1.0 |
| 29 | **Agents: stay a fixed or random time in a state** | Transitions by rate only (spec 5 "Agent-based models") | **Match** | **NEW-10**, after 1.0, beside M44 |
| 30 | Table functions, delays, import (stocks) | Six functions | **Match** | M26, #839 |
| 31 | Contact network | Well mixed only | **Match** | M44 (critic's list) |
| 32 | Route and times from one table | A branch per choice | **Do differently**: #851's times by type, plus a routing table | First child of the conveyor parent; gate in section 5 |
| 33 | Models that feed each other while running | A chain runs one after another; a loop is refused (E421) | **Skip** until a named question; it needs one clock over three engines | – |
| 34 | Script in blocks | None | **Skip.** A file from a stranger must not run code | ARC-7 in #851 |
| 35 | 3D layout, vehicles that avoid each other, cranes, automatic stores | None | **Skip.** The large tools' strength, and no engine Ithax wraps does it | – |
| 36 | OptQuest | Optuna, pymoo | **Skip**: proprietary | – |

## 3. The new issues, ready to file
Every known answer below was computed with `/tmp/council2/work-tools-process/known.py` or by hand (Ran), but Ithax was not run on them, since the features do not exist. Statistical ones pass under spec 2's rule. Each is a format change that only adds.

**NEW-1. Costs and profit for a process model** (S to M, M24a, after the expression language of #851)
- *Why:* "Is a fourth till worth it?" is a question about money. Today a search with no limit picks the most tills (#607 says so).
- *Done when:* a cost per hour on a server and a pool (on shift, or only while used), a cost per item and per hour waited, and a revenue per item at a sink; Results shows a statement that adds up; `profit` and `cost` can be an objective.
- *Known answer:* 40 customers an hour, 15 an hour per till, till 20/h, customer 30/h in the system. Cost per hour is 331.40, **182.71**, 185.54 and 201.49 for 3, 4, 5 and 6 tills (Erlang C). The search picks 4, or says 4 and 5 are not told apart.

**NEW-2. A repair needs a person** (S, M24a, after #809)
- *Why:* one mechanic for several machines is the common factory case, and without it availability is too high with no warning.
- *Done when:* `failure` takes an optional pool for the repair; a machine waiting for the mechanic is down, and that wait is shown; the pool can also serve ordinary work, by priority.
- *Known answer:* 3 machines, mean 10 h to failure, 2 h repair, one mechanic: 2.352 machines up on average (availability 0.784). With no shortage of mechanics it is 2.5, which is what today's rule gives. (Machine-repair queue.)

**NEW-3. Keep a resource through several steps** (M, M24a, with "several resources for a task")
- *Why:* a hospital bed, a pallet, a fixture, a project engineer. #851 only names release at the end of one service.
- *Done when:* a step can take a unit and keep it, and a later step gives it back; a path to a sink that never gives it back is an issue at load; the lock check of #810 covers it.
- *Known answer:* one bed, held through two exponential steps of 10 and 20 min, one patient an hour at random: mean wait for the bed 23.33 min (Pollaczek–Khinchine). With one bed and every step free, a second patient never enters step 1 while the first is in step 2.

**NEW-4. Arrivals in groups, and from a list of times** (S to M, M24a)
- *Why:* a bus, a lorry or a daily order file; and replaying last month is how a model is checked.
- *Done when:* a source takes a group size (number or distribution), or a data column of times with optional columns for quantity and attributes; times out of order, or past the end of the run, are reported. The date-time reading is #610's.
- *Known answers:* pairs arriving at random, 15 pairs an hour, exponential service of mean 1 min: mean wait 2.0 min, against 1.0 min for 30 single arrivals an hour. List 0, 0, 5 min with a constant 3 min service: waits 0, 3 and 1 min exactly.

**NEW-5. Add runs until the range is narrow enough** (S to M, M21a, with #595's button)
- *Why:* the user has to guess a number, and today pays again for runs already made.
- *Done when:* "add n runs" makes a new run that reuses the old replications when model, seed and versions are equal; "until within x%, at most n" does this in rounds; the result says whether it stopped at the target or the limit, and that stopping on the range makes it slightly less certain than stated.
- *Known answer:* 30 runs extended to 60 equal a run of 60 at the same seed, every table row for row. Coverage of the target rule is measured on M/M/1 over many seeds and written in the spec, not promised.

**NEW-6. Search settings: step, starting guesses, time limit** (S, M26 if there is room, else after 1.0)
- *Done when:* a number or quantity variable takes a `step`; scenarios can be offered as starting settings; a search stops at a time and says so, keeping what it found.
- *Known answer:* a variable from 0 to 10 min in steps of 2.5 min has 5 settings, all run (`exhaustive`), and the best is the one a hand run of the 5 gives.

**NEW-7. Days that differ, and what the end of a shift does** (M, after 1.0)
- *Done when:* a schedule takes dated exceptions, and an item in work can finish (today), pause to the next shift, or not start if it cannot finish.
- *Known answer:* shift 08:00 to 16:00, a 4 h job starting at 14:00: finish gives 18:00, pause 10:00 next day, "do not start" 12:00 next day. Ten 8 h days with one holiday: 72 h on shift.

**NEW-8. Results by hour of day** (M, after 1.0, once #819 is in)
- *Why:* a day's average hides the lunch rush; call centres plan by half hour.
- *Known answer:* one server, 2 min constant service; hour 1 one arrival a minute from 0:00, hour 2 one every 3 min from 1:00. Mean wait by hour of arrival: 29.5 min, then 50.5 min, exactly.

**NEW-9. Start with items already waiting** (S, after 1.0)
- *Known answer:* 10 items in the queue at time 0, one server, constant 1 min, no arrivals: mean wait 4.5 min, empty at 10 min.

**NEW-10. Agents that stay a set time in a state** (M, after 1.0; needs a check that Mesa's own scheduler does it, guide rule 7)
- *Known answer:* with a constant 5 d infectious time and no contact, everyone leaves at 5 d exactly. With a basic reproduction number of 2 in a large population, 79.7% are infected in the end, the same as for the exponential time (final-size equation).

## 4. Release 1.0, without widening it
- **TOOL-8.** Add NEW-1 to NEW-4 as children of #851, and NEW-5 to M21a. M21a comes before the beta: if NEW-5 would delay it, move NEW-5 to M26. All serve "queues", which 1.0 already names. NEW-1 needs #851's expressions; NEW-2 waits for #809.
- **TOOL-9.** In exchange, take **conveyors** out of #851. They need lengths, speeds, spacing and accumulation, and mainly serve plants that already own a layout tool. A `delay` with a limited queue is a rough stand-in. This is roughly an even swap (Judgement). A milestone's content is a **blocking** question (guide rule 5), so it goes to the owner or judge: *Swap conveyors for repair crews, kept resources, group arrivals and costs? Recommended: yes.* If the answer is no, take NEW-2 and NEW-4 only.
- **TOOL-10.** M24a is already the largest process milestone. Build in this order: times and set-ups by type (1), several and kept resources (8, 7), repair crews (6), arrivals (9), costs (5), then travel.
- **TOOL-11.** M26 must keep #607, #836 and #837 ahead of surrogates: they answer everyday questions, a surrogate does not (Judgement).

## 5. Changes to open issues, one line each
- #851: remove conveyors; name the four children; add "what the end of a shift does" as out of scope (NEW-7).
- #820: states "setting up" and "waiting for a person". #850: a state chart over time from the trace.
- #837: "a process model's mean wait or throughput" as a second target; test with a till's service time refitted from its own simulated wait.
- #595: its "run again with n" button uses NEW-5. #823: days of the week; the 7 d period needs no format change.
- Routing table (row 32): gate two products crossing two stations in opposite order, 0.3 a minute each, exponential 1 min at both: 5.0 min in the system for each product (product-form network).

## 6. Sources and what was not checked
- **AnyLogic** (anylogic.help, help.anylogic.com): optimization, parameter variation, sensitivity, calibration, Source, Service, ResourcePool, Downtime, Schedule, Transition, table functions, multimethod models, Process Modeling and Material Handling overviews. Compare runs and Monte Carlo: search summary only.
- **FlexSim** (docs.flexsim.com, versions 24.0 to 25.2): Experimenter, Running Jobs, Performance Measures, Processor, Source, MTBF/MTTR, Time Tables, Conveyor Behavior, state charts. The 23.2 pages are withdrawn, so I used later ones. The "run until" rule for replications is from the 19.0 page and may have changed.
- **Simul8** (simul8.com help; support.minitab.com, which hosts part of its manual): OptQuest tutorial, Experiment Builder, Trials, Efficiency, Change Overs, Jobs Matrix, Resources, Shifts, Start Points, Arrival Planner, Start-up, Finance Report, Activity Results, Conveyors.
- **Ran:** `week.py` loaded a 5-day weekly shift with no error (one overload warning, W201, as its hours were cut), and four settings the others have were refused with E121. `known.py` gave the answers above.
- **Not checked:** none of the three products was run; prices, limits and speed; pages behind a sign-in; pedestrian, rail, road and fluid libraries. The Ithax screens were read in the specs and issues, not used. "No issue" rests on all open issue titles, a word search of their bodies, and about 30 issues read, not on closed ones. The pull request sizes are Judgement.
