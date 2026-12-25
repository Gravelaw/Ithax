# MOD: what Ithax should build from the Modelica world (2026-12-25)

**Answer.** M25 as planned can build and run a physical model, but not make one answer a question. It lacks a time-varying input, an equilibrium start, a plain word when a model cannot start, and a tolerance check. Four additions fix that. Two things are worth doing sooner, on models Ithax already has: calibration (#837), and "the best schedule over time" for a stock-and-flow model. **Both run on packages Ithax already installs** (SciPy; Pyomo.DAE with SCIP). No solver is written, and no CasADi is needed.

Marks: **Ran** (scripts in `/tmp/council2/work-modelica/s/`), **Read**, **Judgement**.

## 1. Findings
| ID | Finding | Mark |
|---|---|---|
| MOD-1 | Calibration needs only `scipy.optimize.least_squares`. NIST's Misra1a data set is exactly a stock filling towards a goal, y' = b2 (b1 - y). Fitting that differential equation gave b1 = 238.94212 and b2 = 5.50156e-4 from both NIST starts (certified: 238.94212918 and 5.5015643e-4), with standard errors within 0.01% of the certified ones. It took 0.1 s. | Ran |
| MOD-2 | A step that is too long biases the fit without a sign. Ithax's engine uses Euler, and Euler with 10 steps gave b1 = 237.37 and b2 = 5.431e-4. With 20 steps the fit error was even *lower* than the certified one while b2 was 0.9% off. So a fit must be repeated at half the step, as #805 does for a run. #837 does not say this. | Ran |
| MOD-3 | In that data the two parameters have a correlation of -0.9988. #837's "plain word when the data cannot tell two apart" has a real test case here. | Ran |
| MOD-4 | Dynamic optimization (the best input over time) works with what is installed. Pyomo.DAE turned the rest-to-rest move into an ordinary plan and SCIP solved it: 11.9999998 against the exact 12, in 0.05 s. | Ran |
| MOD-5 | CasADi 3.8.2 with Ipopt solved the brachistochrone: 1.80222 s against the exact 1.80221 s. Its wheel unpacks to 275 MB and is LGPL-3.0. The Ipopt inside is EPL-2.0 and names no secondary licence, and its MUMPS is CeCILL-C, so by the PySCIPOpt record's rule it would run only in its own process. | Ran; licence files read in the wheel |
| MOD-6 | do-mpc 5.1.2 is LGPL-3.0, needs CasADi, matplotlib and pandas, and is for control in a running loop. Ithax has no such use. | Read (wheel) |
| MOD-7 | OpenModelica no longer documents OMOptim as its route. Its guide sends design optimization to OMSens or an outside optimizer, and has dynamic optimization built in, with fixed limits only on each path variable. I found no notice that OMOptim was withdrawn. | Read (guide v2.0.0-dev, "Optimization") |
| MOD-8 | **Watch the version.** From 1.28 OpenModelica's default solver is CVODE, not DASSL, and DASSL goes in 2.0.0. FMI 1.0 is now listed as unsupported. Ithax pins FMI 2.0 and names CVODE, so it is unharmed, but M25 must re-run its export trial on the version it installs. | Read (guide, "Solving", "FMI"); effect: Judgement |
| MOD-9 | Even costly tools have limits. Modelon's calibration library is a beta, uses Nelder-Mead only and compares only the last point of a dynamic run. Fitting a whole curve, with ranges, would put Ithax ahead of that library. | Read; last sentence Judgement |
| MOD-10 | OMEdit has accepted an electrical pin joined to a thermal port when the line was drawn, according to its own tickets (one closed as fixed for 1.21, one still open). Ithax plans to refuse it while the line is drawn (E406). Keep that. | Read (tickets via search; today's state not checked) |

## 2. Build list
| Capability in Modelica tools | What Ithax plans today | Verdict and reason | Where |
|---|---|---|---|
| Component diagram, typed two-way connectors | Undirected connections, same kind only, E406; shape and letter for each kind (spec 5 "Physical systems"; canvas-redesign "physical") | **Match.** As planned | M25, #287 |
| User-written equations and classes | Refused: a model holds data only, from a fixed catalogue (spec 5 "New engine adapters") | **Skip.** Model text would be code from a stranger. Grow the catalogue instead | - |
| Fluids, multibody and media libraries | Translational, rotational, electrical and thermal only | **Skip for M25.** Pipes are M41, bodies are M25a | M41, M25a |
| Parameters with units | Units converted to SI at load, wrong dimension E140, `degC` refused (spec 5 "Physical units") | **Do differently.** Accept `degC` as a typed *temperature*, never as a difference. A user who asks about a tank thinks in degC | NEW-1 |
| Sources that change with time (step, ramp, pulse, table) | Not named. The catalogue lists elements, not sources | **Match.** Without them nearly every physical question is missing: "switch the heater on at 10 min" | NEW-1 |
| Blocks for control (PI, limiter, on/off) | M42 proposes controller settings; no signal connectors | **Match, small.** A signal connector kind, a sensor, a PI and an on/off switch, before M42 can start | NEW-2 |
| Events (contact, switch, limit) | Not mentioned | **Match.** The FMU's solver finds the instant itself. Ithax needs a benchmark that crosses one, and the event listed in Results | NEW-2 |
| Start values, fixed or guess; tool lists which are assumed | "Initial values are settings" | **Do differently.** Show one "Start" group. An empty field says the value assumed, and Results lists every assumed start | NEW-3 |
| Initialisation and balance errors | None. No code between E406 (load) and a failed run | **Do differently.** Translate the tool's messages to the component's name and a cure | NEW-3 |
| Steady state | None | **Match, later in M25.** "Start at rest": let `omc` solve for zero derivatives. No solver of ours | NEW-3 |
| Choice of solver, tolerance | CVODE, tolerance 1e-6, named in the label | **Do differently.** No solver menu. Run again at a tighter tolerance and warn when a key number moves, as W212 does | NEW-4 |
| Parameter sweep, Monte Carlo, sensitivity | Study kinds of M26, over physical models at M25 (spec 5 "Design studies") | **Match.** The case count is shown before the run already (M21). Also keep the whole curve of each case | M26, #288; one line added to #288 |
| Fast repeat runs | FMU cached by the SHA-256 of `model.mo` | **Do differently.** Values written into `model.mo` mean one compile per sweep point. Write the numbers as FMU parameters and set them through FMPy | NEW-4 |
| Calibration to measured data | #837, system dynamics first | **Match**, with four additions (section 3) | M26, #837; physical: M25 |
| Design optimization, several goals and cases | Study `optimize`; NSGA-II built | **Match.** Add "worst over several cases" (summer and winter): one objective over scenarios | M26, #288 |
| Dynamic optimization (best input over time) | None in specs, guide or issues | **Match, on Pyomo.DAE and SCIP**, for stock-and-flow models | NEW-5 |
| The same, on an FMU | None | **Do differently.** An FMU cannot be read as equations. Give the input a table of 5 to 20 levels and let the `optimize` study choose them. Label it "best of the settings tried" | M25, after NEW-1; no new engine |
| Model predictive control in a live loop | None | **Skip.** No live plant is connected to Ithax | - |
| FMU export | FMU cached in the project; notices owed (#277) | **Match, small.** A "Save as FMU" command with the notices inside. The file exists already | NEW-6 |
| FMU import | Only FMUs Ithax built (#236) | **Skip for now; ask the owner again after M25.** Reason stands: it is a stranger's machine code. A digest pin and a child process do not make it safe | #236 |
| Co-simulation, SSP | Phase 3, wrap libcosim; chaining first (spec 5 "Combining engines") | **Skip until Phase 3.** First let a chain pass a *curve*, since #839's lookups and NEW-1's tables can receive it | NEW-7 |
| Animated diagram, plot by clicking a component | Canvas overlay (#269) | **Match** through #269; no second mechanism | M21a |

## 3. Lessons for the models Ithax has today
| Model | Lesson | What exists | Do |
|---|---|---|---|
| All: calibration | Bounds on each parameter; each data column scaled so that a large one does not drown a small one; a fit from several starts; the data's own operating conditions (Read: Modelon's workflow; the starts: Judgement) | #837 names the curve, ranges and "cannot tell apart" | Add to #837: these four, the half-step check (MOD-2), and Misra1a as its benchmark. Its fits and standard errors are certified by NIST |
| Process | A fit works on means, so noise can look like a better parameter | #837 says system dynamics first | Do process second, with common random streams and a stated half-width. Fit at most three parameters. Judgement |
| Process | A connection has a kind | E130 to E132 and E161 check ports, not what flows | Not worth it for one kind of item. It **is** when M24a adds a stockpile that holds an amount: an item line into an amount port must be refused as the line is drawn. Put it in #851 before the format is fixed |
| Plan | Terms that are added must share a unit. Modelica tools warn, and an unknown unit stays silent (Read: Dymola 2008 paper) | None: `schema.json` allows `unit` only on a parameter and a chain link (Ran) | NEW-8, with typed formulas (#853). Warn, never refuse |
| System dynamics | The same, for flow = stock per time | #839 has "units on stocks; a mismatch warns" | Same helper as NEW-8, so the rule is one rule |
| System dynamics | Say what start was assumed, and offer "start in balance" | `initial` is required; #818 warns below zero | NEW-3's words also here. Balance start: when every flow is known, `scipy.optimize.root` on the net flows, reported as a finding, not silently applied |
| Process | A cold start is an initial-state error | `warmup` and W210 | Nothing new |

## 4. New issues to file
Sizes: S under half a milestone slice (1 to 2 pull requests), M 3 to 5. All sizes are Judgement.

**NEW-1. Physical models: inputs that change with time, and degrees Celsius** (M25, S)
Why: a model with no changing input cannot answer "what happens when I switch it on".
Done when: step, ramp, pulse and a table from `data/` exist for force, torque, voltage, current and heat; `degC` is taken for a temperature and refused with a cure for a difference. Known answer: 1,000 J/K losing 10 W/K, heated by 100 W, is 6.3212 K above its surroundings after 100 s (10 (1 - 1/e)).

**NEW-2. Physical models: signals, a simple controller, and events** (M25, or M42's first part; M)
Why: M42 has no controller to tune, and switches are the commonest cause of wrong timing.
Done when: a sensor, a PI block and an on/off block join through a signal connector (E406 covers it); Results lists each event with its time. Known answers: a ball dropped from 1 m with g = 9.80665 reaches the floor at 0.451601 s, within 1e-5 s; a proportional controller of gain K on a plant of gain G settles at KG/(1 + KG) of its target.

**NEW-3. Say why a physical model cannot start** (M25, M)
Why: this is the hardest moment in every Modelica tool, and the messages speak of equations.
Done when: before the build, Ithax refuses a circuit with no ground and a part joined to nothing; a build or start failure names the component in the user's words with one cure, the raw text under "Details"; Results lists each assumed start; "start at rest" is offered. Known answers: 5 fixtures, each broken in one way (no ground, two ideal voltage sources in parallel, an unjoined mass, two fixed starts on one shaft, a start outside its limits), each giving its stated code; and the heated body of NEW-1 started at rest holds 10 K for the whole run.

**NEW-4. Physical runs that check their own accuracy, and compile once** (M25, S)
Why: W212 gave this trust to system dynamics. And a 1,000-case study must not be 1,000 compilations.
Done when: each run is repeated at a tolerance 100 times tighter, and a warning is given when a key number moves by more than 1%; a 50-point sweep of a stiffness calls `omc` once. Known answer: the mass-spring-damper at x(10) = 0.079116024 m within 1e-5 at every sweep point's own closed form.

**NEW-5. The best schedule over time for a stock-and-flow model** (after #837; a study kind `schedule`; M)
Why: "How much should I hire, harvest or heat each week?" is a common question and in no plan.
Done when: one flow or parameter is marked as free between limits, with limits on stocks and at the end. Ithax rewrites its own parsed expressions into Pyomo.DAE, and SCIP solves them in its present process. The answer is **simulated again by the ordinary engine** and both numbers are shown. A model with `if_then_else`, `min`, `max` or `abs` is refused in the first version. Known answers: two stocks, moved from 0 to 1 in unit time and at rest at both ends, cost exactly 12 (integral of the input squared); the greatest steady catch from logistic growth is rK/4.
Limit to state: with SCIP the time grows fast with stocks and periods. Only a two-stock case was run, so the issue starts with a trial at 5 stocks and 50 periods. If that fails, Ipopt in its own process is the fallback, through CasADi (275 MB) as an add-on.

**NEW-6. Save a physical model as an FMU** (M25, S)
Done when: the saved file holds the SUNDIALS `LICENSE` and `NOTICE` and the runtime's notice, and FMPy gives the benchmark's answer from it on a machine without OpenModelica.

**NEW-7. A chain passes a curve, not only a number** (after #839 and NEW-1; S)
Done when: a link carries a time series into a lookup or table, with its unit and a stated rule between points. Known answer: a ramp from 0 to 10 over 10 s, passed into a stock, fills it to 50. A cycle stays E421.

**NEW-8. Units in a plan: warn when unlike things are added** (M26a, beside #853; S)
Done when: a variable and a table may name a unit; adding tonnes to hours gives one warning at the term; a missing unit says nothing. Known answer: the present example plans stay silent, and one with kg where t was meant warns once.

## 5. Order, and one correction
1. Now: extend #837; put the connector-kind rule in #851 before its format is fixed; NEW-8 with M26a.
2. M26: calibration, then NEW-5. NEW-5 may move to its own small milestone if M26 is full, and it already holds many issues.
3. M25: NEW-4 first (it shapes the adapter), then NEW-1, NEW-3, NEW-6, NEW-2. This makes M25 an L, not an M. If it must stay M, move NEW-2 into M42.
4. **M42's first need is a controller block, not python-control.** Settings can be found with M26's `optimize` study on an M25 model.

## 6. Not checked
- OpenModelica was not run: its messages for NEW-3's five faults, its steady-state start and FMU parameter setting must be tried at the start of M25.
- Dymola, Modelon Impact and OMSens were read from public pages, not used. OpenModelica's debugging and OMSens guide pages were not found at the addresses tried; its "Optimization", "Solving", "FMI" and OMEdit pages were read instead.
- NEW-5's rewrite of Ithax expressions into Pyomo was not built. PySD was not in the fit trial: I used SciPy's integrator and a plain Euler loop.
- The licences of the parts of the CasADi wheel beyond CasADi, Ipopt and MUMPS were listed, not read.
- The 1.28 changes are from the guide, not from an installed release.

## 7. Sources
OpenModelica User's Guide: `optimization.html`, `solving.html`, `fmitlm.html`, `omedit.html`; OMSimulator guide, chapters 2 and 4; Modelica Language Specification, section 9.3. OMEdit tickets 4551 and 5543. Dymola "Latest Release" and "Model Design Tools" pages; "Unit Checking and Quantity Conservation" (Modelica 2008). Modelon Impact help: calibration, parameter sweeps, steady state. NIST StRD Misra1a.dat (its data and certified values compared with those in the script: equal).
