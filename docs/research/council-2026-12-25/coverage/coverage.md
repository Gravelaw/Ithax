# COV: coverage of every domain, and the order that gets there
Read at `520dd67`, 2026-12-25. Marks: **Ran** (I ran it today), **Read** (source named), **Judgement**.

## Answer
1. **COV-1. Full coverage is a list of 34 domain milestones after release 1.0, in four lanes** (section 4). 26 can be planned now, and 8 wait for something named (a trial, a data set, an engine release). With 1.0 as chosen, no open engine is missing for the 26. *Judgement.*
2. **COV-2. By the definition I propose, Ithax covers no domain today.** Queues and plans come closest: they lack a guide page and one outside person. System dynamics and agents run, but the app cannot draw them. *Read: `docs/STATUS.md` M23a row; council 2026-12-25 PRO-1, PRO-6.*
3. **COV-3. Seven domains that "all domains" implies are in no milestone:** statistics and quality, prediction from a table, control, energy systems, pipe networks, project scheduling, and choice models. I ran engines for five of them (section 2): statistics, choice and pipes reproduced a published answer, energy a recalled one, and control a closed form. Prediction and project scheduling were not run.
4. **COV-4. "Excel" can be true on four things in every domain:** free with no size cap, private and offline, one readable file across domains, and a result that says how far to trust it. It will not be true on solver depth, 3D scale or certified use.
5. **COV-5. The limit is not engines or code speed.** It is checked answers, outside people (one per domain) and review. Lanes multiply code; they do not multiply those.

## 1. When is a domain "covered"? (COV-6)

One definition for all domains. Ithax may say **covered** when all seven hold, on a released build:

| # | Item | Test |
| --- | --- | --- |
| 1 | **Engine** | A wrapped engine with its licence record; each answer is checked against its own model (#846) |
| 2 | **Known answers** | At least two in CI: one published, and one shaped like a user's case. The range where they hold is stated |
| 3 | **App** | The template's model is built, run and read by pointer from an empty project; the headline answers the question |
| 4 | **Template** | One named first question, with a lesson and the user's own data coming in from a file |
| 5 | **Assistant** | The same through MCP, with a parity test |
| 6 | **Guide page** | What it answers, what it does not, and which product to use instead |
| 7 | **One outside person** of that trade got an answer on their own numbers | A dated note |

- Three words only: **planned**, **preview** (1 to 5 hold) and **covered** (all seven). A calculator needs no canvas; its form is item 3.
- Keep the state in one data file that a test compares with the front page, so no page can claim more. Spec 7 already plans such a file for physics.
- Item 7 applies to M26c already. For 30 or more milestones it means about 30 people, whom only the owner can find. Until then the honest word is "preview".

## 2. Coverage table
"Licence" comes from the repo's notes, or from the licence file in the wheel for the engines marked †, which I read today. Leaders are *Judgement* unless the 2026-12-25 product, physics or simulation report names them.

| Domain | In the code today | Engine | Licence | Milestone | Leaders: commercial; open |
| --- | --- | --- | --- | --- | --- |
| Queues and process flow | `engines/process`, 7 templates, 28 benchmarks | SimPy | MIT | Built; M24a | AnyLogic, Simio, FlexSim; JaamSim |
| Linear and whole-number plans | `engines/optimize`, 3 templates, 11 benchmarks (with nonlinear) | HiGHS | MIT | Built; M26a, M30, M32 | Gurobi, AMPL; Pyomo, OpenSolver |
| Nonlinear plans, blending | `engines/nonlinear`; no template | SCIP | Apache-2.0 | M26a, M26b, M26c | Aspen PIMS; none with an app |
| Search, trade-offs | `runs/search`, `runs/pareto` | Optuna, pymoo | MIT, Apache-2.0 | Built; M26 | OptQuest; none with an app |
| System dynamics | `engines/system_dynamics`, 1 template; not drawn | PySD | MIT | M23a; #839 | Stella, Vensim; Insight Maker |
| Agents | `engines/agent`, well mixed only, 1 template; not drawn | Mesa | Apache-2.0 | M23a; space: none | AnyLogic; NetLogo |
| Reliability, ergonomics, human error | 6 calculators and a screen; no lesson | SciPy, faultree | BSD | M24 | ReliaSoft; none with an app |
| Inventory | 6 calculators, `store` block, 1 template | stockpyl | MIT | M24 | Suites; stockpyl |
| Studies, sensitivity, uncertainty, surrogates | None | SALib†, scikit-learn† | MIT, BSD-3 | M26 | modeFRONTIER, JMP; OpenTURNS |
| Shop scheduling | None | OR-Tools CP-SAT† | Apache-2.0 | M31 | Ortems, Quintiq; frePPLe |
| **Project scheduling** | None | CP-SAT | Apache-2.0 | **None** | Primavera, MS Project; ProjectLibre |
| Vehicle routing | None | PyVRP† | MIT | M33 | Quintiq; VROOM |
| Forecasting | None | statsforecast† or statsmodels† | Apache-2.0, BSD-3 | M34 | Forecast Pro; the R forecast tools |
| **Statistics and quality** | Distribution fit only | statsmodels, SciPy | BSD-3 | **None** | Minitab, JMP; R, JASP |
| **Prediction from a table** | None | scikit-learn | BSD-3 | **None** (M26 fits simulations only) | DataRobot; KNIME, Orange |
| Risk and decisions | None | SciPy sampling; HiGHS | BSD, MIT | Part in M26 | @RISK, Crystal Ball; none with an app |
| **Choice and preference** | None | statsmodels | BSD-3 | **None** | Sawtooth; Biogeme |
| Physical systems | None | OpenModelica, FMPy | OSMC-PL, BSD-2 | M25 | Simulink, Dymola; OpenModelica |
| **Control** | None | python-control† | BSD-3 | **None** | MATLAB and Simulink; Scilab |
| Multibody | None | MuJoCo | Apache-2.0 | M25a | Adams, Simscape; MuJoCo, Chrono |
| **Energy systems** | None | PyPSA† on HiGHS | MIT | **None** | PLEXOS, HOMER; PyPSA |
| **Pipe networks** | None | WNTR† (EPANET) | BSD | **None** | WaterGEMS; EPANET |
| People walking | None | JuPedSim | LGPL-3 stated, with GPL-3 parts | None (Phase 3 list) | MassMotion; JuPedSim |
| Rolling, machine elements | None | Calculators | n/a | P3-1; elements: none | KISSsoft; spreadsheets |
| Stress, vibration, heat in solids (annex A) | None | CalculiX, Gmsh | GPL-2 only; see #307 | P3-2 to P3-4 | Ansys, Abaqus; PrePoMax, FreeCAD |
| Flow and cooling (B) | None | OpenFOAM | GPL-3 or later | Backlog | Fluent, SimScale; OpenFOAM |
| Alloys, heat treatment (E) | None | pycalphad, code_aster, kawin | MIT, GPL-3, MIT | Backlog | Thermo-Calc; pycalphad |
| Magnets, currents (G) | None | Elmer | LGPL and GPL-2 or later | Backlog | Maxwell, COMSOL; FEMM, Elmer |
| Grains (F) | None | LAMMPS | GPL-2 only | Backlog | EDEM; LAMMPS, Yade |
| Reactions and flowsheets (H) | None | Cantera†; IDAES to try | BSD-3 | Backlog | Aspen Plus; DWSIM |
| Impact (C), forming (D), casting and printing (I) | None | OpenCourant; Mmg with Kratos; AdditiveFOAM | AGPL-3; mixed; GPL-3 | Backlog | LS-DYNA, Forge, Simufact; OpenRadioss fork |
| Acoustics | None | Elmer, pyroomacoustics | LGPL, MIT | Deferred (#311) | Actran; openCFS |

**What I ran** (Python 3.13, pandas 3.1.2, numpy 2.5.5, one environment). These can be the gates.

| COV | Engine | Known answer | Got |
| --- | --- | --- | --- |
| 7 | statsmodels 0.15.0 | NIST Longley, B0 −3482258.63459582 ([NIST](https://www.itl.nist.gov/div898/strd/lls/data/LINKS/DATA/Longley.dat)) | −3482258.63459793 |
| 8 | statsmodels | Airline series: −0.4018, −0.5569, log-likelihood 244.7 ([printed in a course](https://aqlt.github.io/formation.2023.ast/TP/5_ARIMA.html)) | −0.4021, −0.5570, 244.696 |
| 9 | statsmodels | Swissmetro choice model, log-likelihood −5331.252 on 6,768 rows ([Biogeme](https://biogeme.epfl.ch/sphinx/auto_examples/swissmetro/plot_b01a_logit.html)) | −5331.252, in 4 s |
| 10 | PyPSA 1.4.0 on HiGHS | MATPOWER 9-bus cost 5216.03 (recalled; the manual's page did not confirm it) | 5216.027 |
| 11 | WNTR 1.5.0 | EPANET Net1, 127.54 psi at node 10 ([report](https://cran.r-project.org/web/packages/epanetReader/readme/README.html)) | 127.58; the 0.03% gap fits EPANET's rounded psi factor |
| 12 | python-control 0.10.2 | Regulator of a double integrator, gains 1 and √3 (closed form) | 1.0000, 1.7321 |

- **COV-13. Forecasting is not blocked.** The old report said statsforecast cannot sit beside today's pandas. That holds for 2.1.1 only. Version 2.0.1 installed and ran beside pandas 3.1.2, but brings numba and llvmlite, 193 MB unpacked. statsmodels is 44 MB, needs neither, and serves forecasting, statistics and choice. Compare both on M4 in M34's note, and start with statsmodels. *Ran; the choice is Judgement.*
- **COV-14.** Biogeme now requires JAX (*Read: PyPI*), so use statsmodels for choice models.

## 3. What "excel" can honestly mean

True in every domain: free for commercial work, no size cap, offline, one file format, stated uncertainty, and links between domains (forecast to plan to simulation). The table gives only what is special to each.

| Domain | Beat on | Match on | Not matched, and why |
| --- | --- | --- | --- |
| Queues, process | Stated confidence; plan and simulation together | Everyday blocks after M24a | 3D scenes, vehicles on paths: no open engine wrapped, and years of assets |
| Plans, blending | Reasons for an impossible plan, for non-coders | Small and medium plans | Largest whole-number models: Gurobi is faster than HiGHS |
| Scheduling, projects | Proof of the optimum on small shops | Finite capacity, set-ups | Live factory and ERP feeds: a server product |
| Routing, forecasting | Forecast, route and plan in one place | Published error and gap | Road maps offline (data size, licence); feeds from tills |
| Dynamics, agents | Step checks; both methods on one chart | Common course models | Free-form agent rules: they need a language |
| Statistics, prediction, risk, choice | Plain words, and "do not trust this" warnings | Certified arithmetic (NIST) | Minitab's validated records for regulated firms; large neural models |
| Physical, control, multibody | A guided path with the known case beside it | Textbook cases | Simulink's libraries, code generation, hardware in the loop |
| Energy, pipes | Non-coders get PyPSA and EPANET methods | Small networks | Utility-grade data and grid-code compliance |
| Part check | A mesh check by default, and a verdict | Single parts, linear | Large assemblies, certified reports: validation cost, no accreditation |
| Flow | Refusing outside the tested range | Ducts and simple cooling | Cars, aircraft, combustion: meshing and a cluster |
| Alloys, reactions | Sourced data on every value | Fe–C and open databases | Commercial alloy and property data: proprietary |
| Magnets, grains | Guided simple devices | 2D and small counts | Full motors, antennas, millions of grains: hardware |

## 4. Order
**Sizes.** M23 was 22 merged pull requests over 11 days, about 18,400 added lines (5,300 product, 9,400 tests). M24 so far is 8, all merged today, about 14,000 added lines (5,500 product, 5,500 tests), and its stabilisation is open. *Ran: GitHub's pull request files; the local clone is shallow.* The two are the same size, so **M = one M23 or M24; S = up to half; L = one and a half to two, the most a milestone may be.** The sizes are *Judgement*.

**COV-15. Do first: one "new domain" seam milestone (M).** It holds the `Domain` object (#604), open result tables (ARC-6) and the optional engine installer (ARC-8, PHY-10). Today the first is inside M31 and the second and third have no milestone of their own, so every lane would collide in the model layer. It changes when this work is done, not what 1.0 holds.

IDs are provisional. Inside a lane, the order is top to bottom.
**Lane A, data and decisions** (ordinary Python wheels; no installer)

| ID | First user question | Engine | Gate: known answer | Needs | Size |
| --- | --- | --- | --- | --- | --- |
| A1 = M34 | "How much will we sell each month until June?" | statsmodels, or statsforecast 2.0.1 | COV-8; published ETS error on M4 monthly | Seam, M26a for the link | M |
| A2 | "Did the new setting change the result, and is the process in control?" | statsmodels, SciPy | NIST StRD sets (COV-7); a NIST handbook control chart | Seam | M |
| A3 | "Which orders will be late?" | scikit-learn | NIST linear sets; one published error on an open data set; a shuffled target must score as chance | M26 | M |
| A4 | "How much contingency does this budget need?" | SciPy sampling, HiGHS | Closed forms for sums and tail means; one published decision tree, to be named | M26 | S |
| A5 | "What share would pick our product at this price?" | statsmodels | COV-9 | A2 | S |
| A6 | "Which recipe next, with three goals?" (PyTorch, optional install) | BoTorch, MIT, or BoFire, BSD-3 | A published test function's trade-off front; must beat M26's own suggestion | M26 #859, installer | M |

**Lane B, planning**

| ID | First user question | Engine | Gate | Needs | Size |
| --- | --- | --- | --- | --- | --- |
| B1 | "When does the project finish with two crews?" | CP-SAT | PSPLIB J30: all 480 optima proven ([PSPLIB](http://www.om-db.wi.tum.de/psplib/getdata.php?mode=sm)) | M31 | S |
| B2 = M33 | "Which van takes which stops tomorrow?" | PyVRP | X-n101-k25, 27,591 | Seam | M |
| B3 = M32 | "Plan 2,000 lines from my spreadsheet" | HiGHS | A public instance at its optimum | M26a | M |
| B4 | "How much solar and battery makes sense here?" | PyPSA | COV-10; a one-node sizing case checked by hand | Seam, B3's tables from files | M |

**Lane C, systems that move**

| ID | First user question | Engine | Gate | Needs | Size |
| --- | --- | --- | --- | --- | --- |
| C1 = M25 | "How long does the tank take to heat?" | OpenModelica, FMPy | Mass, spring, damper: 0.079116024 m | Seam with installer | M |
| C2 | "Which controller settings stop the overshoot?" | python-control, then a C1 model | COV-12; one published tuning example, to be named | C1 | S |
| C3 | "Does the furthest tap get enough pressure?" | WNTR | COV-11 | Seam | M |
| C4 | "Does it spread differently through a network of contacts?" | Mesa | Newman (2002), epidemic size on a random network, to be read | M23a | M |
| C5 = M25a | "How fast does the slider move?" | MuJoCo, with closed loops | Pendulum 2.010235893 s; slider-crank closed form | D2's viewer | M |
| C6 | "How wide must the exit be?" | JuPedSim | Door flow 1.2 to 1.8 persons/(m·s) (Seyfried 2008); the trial straddled it | Legal check, a 2D plan editor | M |

**Lane D, physics.** This replaces P3-2 to P3-4 with vertical slices, as PHY-3 asked. It needs #315 reopened.

| ID | First user question | Engine | Gate | Needs | Size |
| --- | --- | --- | --- | --- | --- |
| D1 = P3-1 | "What force does this cold pass need?" | Calculators | A published worked example each, still to be read | M24 | S |
| D2 | **"Will this part hold?"** Five shapes with dimensions (plate with hole, bracket, beam, shaft, plate); steady load; a picture; three meshes | Gmsh, CalculiX | Plate with hole Kt 3.1488 within 1%; beam 0.191933 mm; "no limit" said at a sharp corner | Installer, WebGL spike #602 | L |
| D3 | "Will *my* part hold?" One STEP file, faces picked | Same | NAFEMS LE10, 5.38 MPa (to be read at source); 20 STEP files with a stated success rate | D2 | M |
| D4 | "Will it shake, buckle or overheat?" | CalculiX | 583.885 Hz; 42,909.5 N; 45.9098 K | D2 | M |
| D5 | "Will this shaft, bolt or gear last?" | Calculators | Shigley's examples, re-read from a bought copy | M24 | S |
| D6 | "Do two parts pressed together hold?" (contact, yielding) | CalculiX | Hertz within 3%; a published plastic case, to be named | D3 | M |
| D7 | "Which phases are in this alloy at 700 °C?" | pycalphad | Fe–C 999.68 K, 1421.31 K | Seam; ODbL data file | S |
| D8 | "What temperature does this gas mix burn at?" | Cantera | A published flame temperature, to be named (the repo's 2224.25 K is computed) | Seam | S |
| D9 | "What pressure does this duct or manifold lose?" | OpenFOAM | Duct f·Re 56.91; pipe friction and a backward step for turbulence | D3; PHY-4 mesh trial passed | L |
| D10 | "Does this heat sink keep the chip cool?" | OpenFOAM | One published conjugate case, to be named | D9 | M |

**Waiting on something named** (keep on the roadmap, with no date)

| ID | Question | Engine | Waits for | Size |
| --- | --- | --- | --- | --- |
| E1 | "How hard is it after quenching?" | code_aster | An end-quench curve that may be reproduced | M |
| E2 | "How long to age this alloy?" | kawin | D7, and open kinetic data | S |
| E3 | "How hard does this magnet pull?" | Elmer | An install route: source build only | M |
| E4 | "Will the silo block?" | LAMMPS | A bulk-flow known answer; only one contact is proven | M |
| E5 | "What leaves this separator?" (flowsheet) | IDAES | A trial; DWSIM waits for a lawyer | L |
| E6 | "What tilts the strip, or makes the mill chatter?" (P3-5) | CalculiX, OpenModelica | D1, D4, C1, and a mill user | M |
| E7 | "Does it survive the drop?" | OpenCourant | #309: a formal release and an open reader that works | L |
| E8 | "What does this print or weld distort?" | AdditiveFOAM | A first run, D9 | L |

**COV-16. Count.** Lanes A to D hold 26: 8 S, 16 M, 2 L. With S at half, M at 1 and L at 1.75, that is about 23 to 24 milestones the size of M23. The eight waiting ones add about 10. Five are already in the guide's table (M34, M33, M32, M25, M25a).

**COV-17. What runs in parallel.** After the seam, the first of each lane touches different engine folders: A1, B1 or B2, C1, and D1 then D2. Shared files remain: `schema.json`, the app's registry, `uv.lock`, and the specs. So four lanes need one person or agent to merge format changes in turn. At today's limit of two milestones, run lane A or B beside lane C or D, never A with B first: both lean on M26a. If only one lane runs, use this order: seam, A1, A2, D2, B1, C1, D3, A3, B2, B4, and the rest by demand.

**COV-18. What may start before 1.0 closes without delaying it.** D1, D5 and D8 are calculator-sized, and D7 nearly so. The WebGL spike and the PHY-4 flow mesh trial are research. The guide forbids Phase 3 before M29 "unless the owner says otherwise", so this is a question for the owner.

## 5. Leave out
| Domain | Reason | Reopen when |
| --- | --- | --- |
| Planning system of record, ERP and MES feeds, live digital twins | A server product; against one user, offline (spec 0) | Never, by design; files are the boundary |
| 3D material handling and film-like animation | No open engine to wrap | An open engine appears |
| Certified use: aircraft, medical devices, building or grid codes | Needs accreditation and liability, not software | A body sponsors it |
| Cars and aircraft in air, combustion engines, weather | Cluster hardware and expert meshing | Phase 4 and a named user |
| Two solvers coupled through preCICE | OpenFOAM 14 unsupported by the adapter (PHY-8) | The adapter supports the chosen line |
| Hot forming with remeshing | Neither the shear-factor friction law nor a proven transfer was found | Both exist and D6 has shipped |
| Mould filling; coil winding | Port dead since 2021; no engine | A maintained one appears |
| Radio waves, acoustics | openEMS not built; acoustics has one run and no user | A named user; first in the queue after E8 |
| Molecules, genes, quantum | A different trade; mature free tools exist | A named user |
| Training large neural networks, chat models, robot learning | Needs a graphics card and data; not a question Ithax's users ask of it. A6 is the one PyTorch use planned | A named question that A3 and A6 fail |
| Trading and portfolio advice | Regulated advice; plans already express the textbook case | Never as advice |

Also out: MTM and MOST (proprietary), and game theory (small solvers exist, but no user question). Road traffic (SUMO) is a fair candidate that nobody has researched: give it a note, not a row.

## 6. Questions for the owner
1. **COV-19.** Accept the seven-item definition, with item 7 (an outside person)? Without item 7, "covered" means only that agents checked it.
2. **COV-20.** Put the seam ahead of M31 as its own milestone? Cost: one M before 1.0, repaid in part in M31, which holds #604 today.
3. **COV-21.** Replace P3-2 to P3-4 by D2 to D4 (#315), and allow D1, D5, D7 and D8 before M29?
4. **COV-22.** Release 1.0 stays as chosen. I see no better 1.0. More domains would only delay the first outside user.

## 7. Not checked
- PSPLIB instances were not solved (the file links I tried failed). scikit-learn was installed, not run. M4, IDAES, JuPedSim, BoTorch, Elmer and OpenFOAM were not run here.
- Licences of the data (Swissmetro, M4, NAFEMS cases, EPANET networks) must be read before any is shipped. I read engines' licence files, not those of every library inside their wheels.
- Gates marked "to be named" or "to be read" have no confirmed source yet; a milestone may not start without one.
- Competing products were not run. Commercial leaders named without a report are general knowledge.
- Nothing was tried on Windows. OpenModelica, CalculiX, Elmer and OpenFOAM there are the main unknown for lanes C and D.
