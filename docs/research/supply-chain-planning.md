# Supply chain and production planning in Ithax: what is in reach

Research note, 2026-12-17, made read-only on the repository (`main` at 2aa7a58). It is the source of
the owner decision `docs/decisions/2026-12-17-planning-workbench.md`. The trial files it names
(`trial/...`) were in the agent's working folder and are not in the repository; the models and
numbers needed to repeat them are in this note.

## Summary

**Short answer.** The mathematics of o9, Blue Yonder and DELMIA is in reach. The product shape is not, and should not be copied.

- **The planning maths is open.** Each capability area of the suites rests on methods that a maintained, permissively licensed open-source engine already implements: LP and MIP (HiGHS, in Ithax today), constraint programming for scheduling (OR-Tools CP-SAT), vehicle routing (PyVRP), inventory theory (stockpyl), statistical forecasting (statsforecast). All are MIT, BSD or Apache-2.0, so all fit under AGPL-3.0-only.
- **Ithax already solves the small versions.** Today's `optimization` domain expresses transport, multi-period production planning, lot sizing, network flow and facility location. I built a 12-period lot-sizing model and a 6 × 6 job shop in today's format and ran them through the HiGHS adapter. Both loaded with zero issues and returned the known optimum (501.20 and 55).
- **Low-level production scheduling needs a new engine.** The same job-shop formulation on the 10 × 10 instance FT10 stopped at 1011 with a 26% gap after 120 s on HiGHS. OR-Tools CP-SAT proved the optimum, 930, in 8.7 s on the same machine. Detailed scheduling is in reach with a CP-SAT adapter and a `scheduling` domain. It is not in reach by stretching the MIP format.
- **What is out of reach is the enterprise part.** The suites are data platforms: live ERP and MES integration, millions of item-locations, hundreds of planners, workflow, order promising, a control tower. A single-user, offline desktop tool cannot offer that, and trying would break spec 0's principles.
- **Realistic scope.** A "planning workbench" for students and small or medium businesses: templates and calculators first (inside the current plan), then a scheduling engine, then format growth for larger indexed models, then routing and forecasting. That is about five milestones, most of them after M29. It gives a small manufacturer or a course real answers. It does not replace a planning system of record.

| Area | Verdict | Engine |
| --- | --- | --- |
| Aggregate production planning, lot sizing | In reach now (templates and benchmarks only) | HiGHS, as built |
| Supply or master planning, small and medium | In reach now for small models; one milestone of format growth for medium ones | HiGHS |
| Network design (facility location) | In reach now for small models | HiGHS |
| Inventory: single-echelon formulas and policies | One milestone, alongside M24's calculators | stockpyl, plus the `store` block as built |
| Inventory: multi-echelon safety stock (MEIO) | Same milestone, tree networks only | stockpyl (guaranteed-service model) |
| Detailed scheduling (job shop, flow shop, setups) | One to two milestones: new engine, new domain, a Gantt view | OR-Tools CP-SAT |
| Transport routing (VRP) | One milestone; road distances are the hard part offline | PyVRP |
| Demand forecasting (statistical) | One milestone | statsforecast |
| Demand sensing, ML at scale | Different product shape | none advised |
| S&OP / IBP as a process, control tower, ERP/MES integration, order promising | Not advisable in a desktop tool | none |

## 1. What the commercial suites do

**A caution on sources.** Vendors publish capability lists, not algorithms. The "typical methods" column below is the standard operations-research method for each area (textbook knowledge, for example Stadtler and Kilger, "Supply Chain Management and Advanced Planning"). Where a vendor states its methods, the row says so and cites it. Statements marked "general knowledge" were not re-verified today.

### The suites

- **o9 Solutions (Digital Brain).** Lists demand planning and forecasting, master planning, production scheduling, inventory optimization including MEIO, control tower, supplier collaboration, IBP and S&OP, revenue and merchandise planning. It states its solvers: "heuristics, linear programming, mixed-integer programming, and third-party solvers". Its core is a graph data model (the "Enterprise Knowledge Graph") that ingests "thousands of internal and external data sets". [o9-scp]
- **Blue Yonder.** The planning products are now sold as "Cognitive Solutions" on the Blue Yonder Platform; "Luminate Planning" is the 2020 name. Lists integrated business planning, demand and supply planning with forecasting and MEIO, production planning and scheduling, order promising, and separately transportation, warehouse and order management and a command center. It names no algorithms on its pages. [by-scp] [by-2026]
- **Dassault DELMIA.**
  - **Quintiq:** planning and scheduling for production, logistics, workforce and S&OP. It names five technologies: mathematical programming, constraint programming, a path optimization algorithm, graph programming, and its own configuration language, Quill. It claims records on vehicle routing with time windows and flexible job shop. [quintiq]
  - **Ortems:** finite-capacity production scheduling for the mid-market. "Production Scheduler" does short-term detailed scheduling across machines, tools and operators. "Manufacturing Planner" turns MRP's infinite-capacity load into a finite-capacity plan. [ortems]
  - **Apriso:** a manufacturing execution system (MES), not a planner (general knowledge). It records what the factory did. It is the data source a scheduler needs, and it is integration, not mathematics.
- **Kinaxis Maestro (formerly RapidResponse).** Its distinguishing idea is "concurrent planning": one in-memory model in which demand, supply, inventory and capacity are recalculated together, with what-if scenarios in seconds. It offers both heuristics and optimization, and MEIO. [kinaxis]
- **SAP IBP (and APO before it).** The time-series supply heuristic plans with infinite capacity. The supply optimizer minimizes total cost as a mixed-integer linear program; SAP itself warns that integer decisions drive run time and offers a "discretization horizon" to limit them. Setup costs and sequencing are left to production planning and detailed scheduling (PP/DS). APO's SNP optimizer was also MIP-based, over horizons of 25 to 100 buckets. [sap-heur] [sap-opt] [zib-snp] The PP/DS optimizer uses genetic algorithms and constraint programming (general knowledge).

### Capability areas and their methods

| Area | What it decides | Typical methods | Problem class |
| --- | --- | --- | --- |
| Demand forecasting | Expected demand per item, place and period | Exponential smoothing (ETS), ARIMA, Croston for intermittent demand; gradient-boosted trees (the M5 winner was a LightGBM ensemble [m5]); hierarchical reconciliation | Statistics and ML, not optimization |
| Demand sensing | Short-horizon correction from point-of-sale, weather, promotions | ML regression on external signals | ML plus live data feeds |
| S&OP / IBP | One agreed volume plan, in money and units | Aggregate LP, scenario comparison. Mostly a monthly process with people and workflow | A small LP inside a large collaboration tool |
| Supply or master planning | Flows through plants, warehouses and customers over time, within capacity | Multi-period, multi-echelon network-flow LP or MIP; priority-rule heuristics when the LP is too large; decomposition by time or network [decomp-patent] | LP, MIP, heuristics |
| Inventory optimization | Safety stock per item and place | Single echelon: (r, Q), (s, S), base-stock formulas. Multi-echelon: guaranteed-service model (Graves and Willems 2000 [gw2000]) by dynamic programming; stochastic-service model (Clark and Scarf 1960) | Closed forms, DP, simulation to check |
| Network design | Which sites to open, who serves whom | Fixed-charge facility location MIP; scenario runs | MIP |
| Transportation and routing | Loads, routes, stops | VRP metaheuristics (hybrid genetic search, large neighbourhood search), column generation for exact answers | Metaheuristics |
| Production planning | Volumes per period, overtime, lot sizes | Aggregate planning LP; lot-sizing MIP (Wagner–Whitin, capacitated lot sizing); MRP explosion of a bill of materials | LP, MIP, deterministic arithmetic |
| Detailed scheduling (APS) | Start time and machine for each operation | Constraint programming with interval variables; dispatch rules; genetic algorithms and local search; sequence-dependent setups as transition times | CP and metaheuristics. MIP scales badly here |
| Control tower, what-if, scenarios | Visibility, alerts, comparing plans | Fast in-memory recalculation, data versioning | Data engineering |
| ERP/MES integration | Master and transaction data in, orders out | Connectors, mapping, scheduled and event-driven sync | Integration |

**What this table shows.** Two thirds of the rows are mathematics that open-source engines cover. The last three rows, and most of the work in S&OP and demand sensing, are data platform, integration and workflow. That last part is where the suites' price and their implementation projects go.

## 2. Open-source building blocks

Ithax is AGPL-3.0-only (`LICENSE`). MIT, BSD and Apache-2.0 code may be combined into an AGPL-3.0 work. Spec 1's engine licence rule also allows any licence when the engine runs as a separate process.

Versions and licences were read from PyPI metadata and the projects' licence files on 2026-12-17.

| Area | Building block | Licence | Version, date | Maturity and scale | Fit |
| --- | --- | --- | --- | --- | --- |
| LP, MIP | HiGHS (`highspy`) | MIT | 1.16.1, 2026-12 | In Ithax today | Yes |
| MINLP | SCIP (`pyscipopt`) | Apache-2.0 (engine), MIT (binding) | 6.3.0 | In Ithax today, as a separate process | Yes |
| MIP | CBC | EPL-2.0 | | Slower than HiGHS; EPL is not GPL-compatible for linking | Not needed |
| Modelling layer | Pyomo | BSD-3-Clause | 6.11.0 | In Ithax today | Yes |
| Modelling layer | linopy | MIT | 0.10.1 | Faster model building than Pyomo for large array models | Candidate for Phase 3a performance |
| Scheduling, CP | OR-Tools CP-SAT | Apache-2.0 | 9.15, 2026-01 | Google-maintained. Competitive with IBM CP Optimizer on job shop and project scheduling [pyjobshop-paper]; used to close open Taillard instances in 2025 [ortools-bounds]. Wheel is 79 MB installed | Yes: the scheduling engine |
| Scheduling, modelling | PyJobShop | MIT | 0.0.9 | A scheduling model layer over CP-SAT and CP Optimizer. Young (0.0.x) | Watch; copy its model vocabulary |
| Scheduling, data | JobShopLib (`job-shop-lib`) | MIT | 1.7.2 | Benchmark instances and dispatch rules | Useful for benchmark data |
| Scheduling, metaheuristic | Timefold Solver (OptaPlanner's fork) | Apache-2.0 | 2.0 | Mature in Java and Kotlin. The Python binding was archived on 2026-11-06 [timefold-py] | No: needs a JVM, and gives no optimality bound |
| Routing | PyVRP | MIT | 0.14.1, 2026-10 | Hybrid genetic search; first in the DIMACS VRPTW track [pyvrp]. Still 0.x | Yes: the routing engine |
| Routing | VROOM (`pyvroom`) | BSD-2-Clause | 1.15.2 | Fast, built for map services (OSRM, Valhalla) or a custom matrix | Alternative |
| Routing | OR-Tools routing | Apache-2.0 | 9.15 | Flexible constraints, weaker solutions than PyVRP on standard sets | Comes free with CP-SAT |
| Inventory | stockpyl | MIT | 1.0.2, 2025-05 | EOQ, newsvendor, (r, Q), (s, S), Wagner–Whitin, Clark–Scarf, guaranteed-service DP for trees, a simulator. Written by the author of the standard textbook. One maintainer; emits `SyntaxWarning` on Python 3.13, which Ithax's tests treat as errors | Yes, with a warning filter or an upstream fix |
| Inventory | supplychainpy | BSD-3 | 0.0.5, 2017 | Abandoned | No |
| Forecasting | statsforecast (Nixtla) | Apache-2.0 | 2.1.1, 2026-07 | AutoARIMA, AutoETS, Theta, Croston; fast through numba | Yes: the forecasting engine |
| Forecasting | hierarchicalforecast | Apache-2.0 | 1.5.3 | Reconciliation across item and region levels | Later |
| Forecasting | Darts | Apache-2.0 | 0.48.1 | Broad, pulls in PyTorch for its neural models | Too heavy |
| Forecasting | Prophet | MIT | 1.6.0 | Needs Stan; no better than ETS on the M competitions | No |
| Forecasting, ML | mlforecast, LightGBM | Apache-2.0, MIT | | What won M5. Needs feature engineering and much data | Later, if at all |
| Whole APS | frePPLe Community Edition | MIT (repository README [frepple]; older releases were AGPL) | 10.0 | A complete open planning system: forecasting, inventory planning, finite-capacity and material-constrained production planning, by heuristics in the style of theory of constraints. A Django and PostgreSQL web application with ERP connectors. Sold per "item × locations" (lowest tier under 20,000) [frepple-price] | Not as an engine: it is a server product with its own data model. A reference for the data model, and the honest pointer for a user who needs a system of record |

**Three findings.**

1. **No licence blocks any area.** Every recommended engine is MIT, BSD or Apache-2.0.
2. **The gap is not engines.** It is the model format, the views (a Gantt chart, a map) and the data path.
3. **frePPLe already is the open-source o9 for small manufacturers.** It shows what the full product shape costs: a database, a web server, connectors, user roles. That is a different product from Ithax.

## 3. Benchmarks with known answers

Guide rule 6 and spec 0 principle 5 need a known answer per engine and a published worked example per calculator. Every area has them.

| Area | Benchmark | Known answer | Note |
| --- | --- | --- | --- |
| Lot sizing | Wagner–Whitin, 12 periods (demands 10, 62, 12, 130, 154, 129, 88, 52, 124, 160, 238, 41; setup 54; holding 0.40) | 501.20 | Published source unverified: the author recalled it as an example in Silver, Pyke and Peterson, and did not check any edition, so it must not be cited until it is. The number was reproduced today three ways: my dynamic programme, stockpyl, and Ithax's HiGHS adapter |
| EOQ | Snyder and Shen, "Fundamentals of Supply Chain Theory", Example 3.1 | Q* = 304.05, cost 68.41 | stockpyl reproduced it today |
| MEIO | Snyder and Shen, Example 6.5 (guaranteed-service tree) | cost 8.2779 | stockpyl reproduced it today. Graves and Willems 2000 is the source paper [gw2000] |
| Single-echelon policy by simulation | (R, Q) with Poisson demand | In Ithax today (`templates/inventory_reorder_point`, `benchmarks/store_periodic`) | |
| Network flow, transport | Ithax's `transport` (2,690) and `shortest_path` | In Ithax today | |
| Facility location | OR-Library `cap` instances (Beasley) | Published optima | OR-Library is already a named source in spec 0 |
| Job shop | Fisher–Thompson FT06, FT10, FT20; Lawrence LA01–LA40; Taillard ta01–ta80 [taillard] | FT06 = 55, FT10 = 930, LA01 = 666 (proved by CP-SAT today); most Taillard instances have proven optima or tight bounds [ortools-bounds] | Small ones for CI, large ones for a nightly job |
| Flow shop | Taillard, 120 instances from 20 × 5 to 500 × 20 [taillard] | Best-known values on Zenodo | |
| Flexible job shop | Brandimarte Mk01–Mk10 | Published best-known values | |
| Project scheduling | PSPLIB J30 | All 480 optima known | |
| Routing | CVRPLIB set X (Uchoa et al. 2017), 100 to 1,000 customers; Solomon VRPTW [cvrplib] | 61 of 100 X instances proven optimal; a best-known value for each | PyVRP reached 27,629 against 27,591 on X-n101-k25 in 10 s today (0.14% above) |
| Forecasting | M4 (100,000 series) and M5 (30,490 item-store series, Walmart) [m5] | Published error of each benchmark method (Naive, ETS, ARIMA, Theta) | The test is "our AutoETS matches the published sMAPE of ETS on M4 monthly", not "we win M5". M5's data licence needs checking before any redistribution |

## 4. Gap analysis against Ithax as built

### What I ran

All through `load_document` and the installed HiGHS adapter, on 4 workers, from `.venv` of the repository.

| Trial | File | Result |
| --- | --- | --- |
| Lot sizing, 12 periods | `trial/lot.json` | Zero issues. `optimal`, 501.2, in 0.2 s. Equal to the dynamic programme |
| Job shop FT06 (6 × 6), big-M MIP | `trial/ft06.json` | Zero issues. `optimal` in 1.5 s; objective reported as 54.999999, not 55 (the known optimum) |
| Job shop FT10 (10 × 10), big-M MIP | `trial/ft10.json` | `feasible`, 1011, gap 25.9%, after the 120 s limit. Optimum is 930 |
| FT10 on OR-Tools CP-SAT | `trial/cpsat.py` | `OPTIMAL`, 930, proved in 8.7 s |
| Transport, 20 × 500 (10,000 variables) | `trial/scale.py` | 1.0 s, peak 231 MiB |
| Transport, 50 × 1,000 (50,000 variables) | | 7.4 s, peak 527 MiB |
| Transport, 100 × 2,000 (200,000 variables) | | 41 s run, 4.3 s load, peak 1.6 GiB, model file 2.5 MB |

Not verified: any of this on low-tier hardware, or through the service and the interface. The scale runs were in-process in one Python process.

### Examples in today's format

**Lot sizing.** The stock balance needs "stock of the period before". The format has no lag. An alias and a 0/1 table do the job (as `shortest_path` does for arcs):

```json
{"format_version": "0.4", "domain": "optimization", "meta": {"name": "Lot sizing"},
 "sets": {"periods": ["t01", "t02", "t03"], "before": {"alias": "periods"}},
 "tables": {"demand": {"over": ["periods"], "values": {"t01": 10, "t02": 62, "t03": 12}},
            "prev": {"over": ["periods", "before"], "values": {
              "t01": {"t01": 0, "t02": 0, "t03": 0},
              "t02": {"t01": 1, "t02": 0, "t03": 0},
              "t03": {"t01": 0, "t02": 1, "t03": 0}}}},
 "variables": [{"id": "make", "type": "continuous", "lower": 0, "over": ["periods"]},
               {"id": "stock", "type": "continuous", "lower": 0, "over": ["periods"]},
               {"id": "setup", "type": "binary", "over": ["periods"]}],
 "objective": {"sense": "minimize", "terms": [{"variable": "setup", "coefficient": 54},
                                              {"variable": "stock", "coefficient": 0.4}]},
 "constraints": [
  {"id": "balance", "for": ["periods"], "op": "==", "rhs": {"$table": "demand"},
   "terms": [{"variable": "make"}, {"variable": "stock", "coefficient": -1},
             {"variable": "stock", "index": ["before"], "coefficient": {"$table": "prev"}}]},
  {"id": "link", "for": ["periods"], "op": "<=", "rhs": 0,
   "terms": [{"variable": "make"}, {"variable": "setup", "coefficient": -84}]}]}
```

It works. It is also awkward: a T × T table of zeros to say "the period before".

**Supply or master planning.** Add sets `products`, `plants`, `warehouses`, `customers` to the transport plan, a `ship` variable per leg, and a balance per warehouse and period. Every piece exists: sets, tables, aliases, `index`, bounds per member. A bill of materials is a table `uses[product, component]`. A lead time is a shifted `prev` table. So it is expressible, with the same dense tables.

**Network design.** The transport plan plus a binary `open[depots]` and a constraint `ship[d, c] <= demand[c] × open[d]`. Expressible today.

**Job shop.** Expressible as a disjunctive MIP (`trial/build.py`): `start[job, machine]`, a binary `after[job, other, machine]`, and four tables that encode each job's route and big-M values. It solves 6 × 6. It does not solve 10 × 10. A real shop has hundreds of operations.

**Single-echelon inventory.** In Ithax today as simulation: the `store` block with (R, Q), periodic review, order-up-to and multiples. The closed-form answers (EOQ, safety stock for a service level) are not offered as calculators.

**Not expressible today:** a schedule with calendars and sequence-dependent setups at useful size; a vehicle route beyond a toy MIP; a forecast; a multi-echelon stock simulation in which one `store` is replenished from another (a store's orders arrive after `lead_time` from an unlimited supplier).

### What each area needs

| Need | Areas | Detail |
| --- | --- | --- |
| **Nothing but content** | Aggregate planning, lot sizing, small network flow, facility location | Templates, lessons and benchmarks |
| **Format growth in `optimization`** | Master planning, network design at medium size | (a) Sparse sets: a set of pairs such as "the lanes that exist", so a variable is not declared over every combination. (b) Ordered sets with a lag (`"index": [{"set": "periods", "offset": -1}]`). (c) Tables filled from an imported data file; today "tables hold plain numbers only" and sit inline in `model.json`, while imports feed only `empirical` distributions. All three are additive, which F7 allows within 0.x |
| **A new engine wrapper** | Detailed scheduling (CP-SAT); routing (PyVRP); forecasting (statsforecast); inventory calculators (stockpyl) | Each follows spec 1's five-method contract. CP-SAT, PyVRP and statsforecast are compiled wheels with permissive licences, so in-process is allowed once recorded |
| **New model-format constructs** | Scheduling: a `scheduling` domain with jobs, operations, alternative machines, durations, calendars, setup-time tables, due dates and an objective word (makespan, tardiness). Routing: a `routing` domain with depots, vehicles, stops, demands, time windows, a distance table. Forecasting: a series reference into `data/`, a horizon, a method, a backtest | These are domain vocabularies, not mathematics. PyJobShop's and PyVRP's model classes are good templates |
| **New views** | Scheduling: a Gantt chart per machine. Routing: a map or at least a route plot. Forecasting: a history-and-forecast chart with intervals | Interface work, comparable to M20's trade-off-front view |
| **Data scale** | Master planning and forecasting at enterprise size | See below |
| **ERP/MES integration** | Control tower, order promising, live rescheduling | Not offered. File import (CSV, Excel, Parquet from M21) is the boundary |

### Data scale

- **What Ithax handles.** 200,000 variables took 41 s and 1.6 GiB in my run. Extrapolating, about a million variables is the ceiling on a 16 GiB machine, and less on the 8 GiB low tier. The default run memory limit is half of physical memory, and the default time limit is 10 minutes.
- **What that covers.** 200 products × 5 sites × 26 weeks is 26,000 flow variables: comfortable. 2,000 products × 20 sites × 52 weeks is about 2 million: too large as one model.
- **What the suites handle.** Arithmetic, not a sourced figure: 50,000 items × 200 locations × 104 weeks is about a billion cells. That is why the suites use heuristics, decomposition [decomp-patent] and in-memory servers, and why SAP limits integer decisions to the near horizon [sap-opt].
- **The 512 MiB cap** (`src/ithax/model/data_files.py:87`) is on an unpacked workbook. It is not the binding limit. The model-building pipeline (JSON tables, expansion to named variables, Pyomo) binds first.
- **The 200-component canvas budget** is about process diagrams. Indexed optimization models already show sets and tables, not one card per variable, so it does not bind planning models. A schedule with 2,000 operations needs a Gantt view built for that count.

### Rule 6 ("wrap engines; never write a numerical solver")

Two temptations to refuse:

- **A hand-written finite-capacity scheduler** (dispatch rules, forward and backward passes). That is what Ortems, frePPLe and SAP's heuristics are. Writing one is writing a solver. Wrap CP-SAT instead. A dispatch rule can also be *simulated* with the SimPy `process` domain as built (priority discipline, schedules, failures), which is honest and already benchmarked.
- **A hand-written MRP explosion.** It is deterministic arithmetic, but it becomes a planning engine quickly (lot-size rules, netting, pegging). Express the bill of materials as LP constraints, or leave MRP to the ERP.

## 5. Feasibility and recommendation

### By area

| Area | Class | Size | What it adds |
| --- | --- | --- | --- |
| Aggregate planning, lot sizing, blending, small network flow | **In reach now** | 3 to 5 templates with benchmarks; no engine or format change | "Plan production over 12 months", "where to hold stock", in Learn and Build mode |
| Facility location | **In reach now** | 1 template, OR-Library benchmark | Network design for a handful of sites |
| Inventory calculators (EOQ, newsvendor, (r, Q), safety stock, Wagner–Whitin) | **One milestone**, shared with M24's calculators | stockpyl wrapper; each needs a published formula and a published worked example, named and checked before it is accepted (verified today: EOQ and guaranteed service, section 3; lot sizing's source is unverified; none named for the newsvendor, (r, Q) or safety stock) | The answers a small business asks for first |
| MEIO on tree networks | Same milestone | stockpyl guaranteed-service DP; Example 6.5 | Safety stock placement across a small chain |
| Detailed scheduling | **One to two milestones** | CP-SAT adapter, `scheduling` domain, benchmarks (FT, LA, Taillard, Brandimarte, PSPLIB), Gantt view, MCP tool, 2 templates | The "low-level production" the owner asked about: job shop, flow shop, flexible job shop, setups, calendars, due dates |
| Medium master planning | **One milestone** | Sparse sets, lags, tables from data files; maybe linopy in Phase 3a | Models of 10⁵ to 10⁶ variables built from a spreadsheet |
| Routing | **One milestone** | PyVRP adapter, `routing` domain, CVRPLIB benchmarks, a route plot | Delivery routes for one depot and a fleet. Straight-line or user-supplied distances offline; road distances need map data, which conflicts with "works offline" unless the user supplies a matrix |
| Statistical forecasting | **One milestone** | statsforecast adapter, backtest, M4 subset benchmark, forecast chart; a chain link from forecast to plan (spec 5 chaining passes scalars in Phase 2; time series come later) | Demand input for every model above |
| Plan robustness | **Falls out of M26** | A design study over a plan's parameters; or solve a plan, then simulate it in the `process` domain | The what-if of the suites, at desktop size. This is where Ithax is stronger than a pure optimizer: it owns both the optimizer and the simulator |
| Enterprise master planning, concurrent planning, ML demand sensing | **Different product shape** | A server, a database, connectors, multi-user | Not Ithax as specified ("Browser or hosted version: not planned") |
| S&OP workflow, control tower, order promising, ERP/MES connectors, supplier collaboration | **Not advisable** | | Each is integration and workflow with little modelling in it |

### Proposed scope and order

A "planning workbench", not a planning system. Five steps:

1. **Templates on today's engines** (step A). Production plan over periods, lot sizing, a two-echelon distribution plan, facility location. No new code paths. This fits Phase 3's "template expansion" (B7 item 3), or earlier if the owner wants a visible supply-chain story at v0.2.0.
2. **Inventory calculators** (step B) with M24, which already builds calculators and settles where a calculator's inputs live (#234 item 6). This widens M24's row, so it is an owner decision.
3. **Scheduling** (step C): the CP-SAT adapter and the `scheduling` domain. This is the largest single gain and the direct answer to "low-level production".
4. **Format growth and data-fed tables** (step D). Do it after C, because C and A will show which constructs are really missing.
5. **Routing and forecasting** (steps E and F), in either order.

**Fit with the plan.** M21 to M23 are running; M24 to M29 are approved (D18, #240). The guide says no Phase 3 milestone starts before M29 closes unless the owner says otherwise. So:

- Step B rides in M24. Step A's what-if study uses M26 as built.
- Steps C to F need a new spec (a "spec 8: supply chain and production", or an annex of spec 2) with research notes, a council and owner decisions, as specs 5 to 7 had. They then become milestones after M29: either before P3-1 or between Phase 3 annexes. Each new engine needs its licence decision record (guide convention) and its benchmarks before users see it (principle 5).
- M28 (MCP hardening) and C6 mean each new domain also ships its API and MCP tool with a parity test. That is part of each milestone's size.

**Size, stated plainly.** Five milestones is my estimate from the size of M20 (SCIP, fronts and NSGA-II in one milestone). It is not measured. The Gantt and map views are the least certain part.

### What o9-class products do that Ithax should not try

- **Be the system of record.** They hold the plan that the company runs on, with versions, approvals and audit.
- **Integrate.** Nightly and event-driven feeds from ERP, MES, WMS and suppliers. Implementation projects take months and are mostly data mapping.
- **Serve many planners at once.** Roles, workflow, exceptions routed to people.
- **Plan at 10⁷ to 10⁹ cells**, with heuristics tuned per customer.
- **Promise orders and re-plan in real time.**

Ithax's honest position is different. It answers a question with a model the user can read, on their own machine, with a benchmarked engine and a fidelity label. For a ten-machine shop or a three-warehouse distributor, that is the whole need. For a company that needs the list above, the open-source answer is frePPLe, and the commercial one is the suites.

### Open questions for the owner

1. **Is "supply chain and production" a Phase 2 extension, a new spec after M29, or Phase 3 backlog?** It changes the milestone table (D18).
2. **May M24 take the inventory calculators?** They fit its pattern and its #234 item 6 decision.
3. **Is OR-Tools acceptable as an in-process engine?** Apache-2.0, 79 MB installed, and its wheel bundles other solvers whose notices must reach the licences page.
4. **How far may the format grow for indexed models?** Sparse sets, lags and data-fed tables are additive but touch spec 1's core.
5. **Routing offline:** are straight-line distances and a user-supplied matrix enough, or is routing deferred until a map-data answer exists?
6. **Forecasting:** statistical methods only (recommended), or ML as well?
7. **Who is the user?** A planner at a small manufacturer needs CSV in and a Gantt chart out. A student needs FT06 explained. The templates differ.
8. **Should Ithax say what it is not?** A line in spec 0 ("not a planning system of record; no ERP integration") would stop scope drift.

## Limits of this research

- Vendor methods come from marketing pages and general OR knowledge. No vendor publishes its algorithms in detail.
- The scale and solver trials ran in an agent container, in-process, not through the service, and not on the low tier.
- The 54.999999 that the HiGHS adapter reported for FT06 was not investigated. Spec 2 says a value near a whole number is reported as that number (#76); a makespan one part in 10⁸ short was not. Worth a look before a scheduling template ships on HiGHS.
- frePPLe's licence: the repository README says MIT; older documentation says AGPL. The README was read directly today. Its Community and Enterprise feature split was not found.
- stockpyl's warnings on Python 3.13 were seen at import; whether they break Ithax's warnings-as-errors rule was not tested.
- The lot-sizing example has no verified published source (unverified recollection: Silver, Pyke and Peterson). The number itself was reproduced three ways.
- Milestone sizes are estimates.

## Sources

- [o9-scp] o9 Solutions, supply chain planning: https://o9solutions.com/solutions/supply-chain-planning
- [by-scp] Blue Yonder, supply chain planning: https://www.blueyonder.com/solutions/supply-chain-planning
- [by-2026] Blue Yonder 2026.2 release, Cognitive Solutions for Planning: https://blueyonder.com/release-announcements/2026-2-release/cognitive-solutions-for-planning
- [quintiq] DELMIA Quintiq, optimized planning: https://www.3ds.com/products/delmia/quintiq/optimized-planning
- [ortems] DELMIA Ortems: https://www.3ds.com/products/delmia/ortems and https://www.3ds.com/products/delmia/ortems/production-scheduler and https://www.3ds.com/products/delmia/ortems/manufacturing-planner
- [kinaxis] Kinaxis solutions: https://www.kinaxis.com/en/solutions?page=1 ; Logistics Viewpoints, 2026-10-01: https://logisticsviewpoints.com/2026/10/01/kinaxis-concurrent-planning-continuous-response/
- [sap-heur] SAP Learning, time-series supply planning: https://learning.sap.com/courses/discovering-sap-ibp-harmonized-planning-area/overview-of-time-series-supply-planning-with-hpa
- [sap-opt] SAP blog, IBP supply (optimizer as MILP): https://blogs.sap.com/2019/08/22/sap-ibp-supply/
- [zib-snp] Zuse Institute Berlin report ZR-16-45 on SAP's SNP optimizer: https://opus4.kobv.de/opus4-zib/frontdoor/deliver/index/docId/6110/file/ZR-16-45.pdf
- [decomp-patent] US 11328229 B1, time-based decomposition for supply chain optimization: https://patents.google.com/patent/US11328229
- [gw2000] Graves and Willems, "Optimizing Strategic Safety Stock Placement in Supply Chains", MSOM 2(1), 2000: https://pubsonline.informs.org/doi/references/10.1287/msom.2.1.68.23267
- [m5] Makridakis, Spiliotis and Assimakopoulos, "M5 accuracy competition", International Journal of Forecasting 38(4), 2022: https://econpapers.repec.org/RePEc:eee:intfor:v:38:y:2022:i:4:p:1346-1364
- [taillard] Taillard, "Benchmarks for basic scheduling problems", EJOR 1993: https://edisciplinas.usp.br/pluginfile.php/7556163/mod_resource/content/0/Taillard%201993%20EJOR%20Benchmarks%20for%20basic%20sheduling%20problems.pdf ; instances used today: https://github.com/tamy0612/JSPLIB
- [ortools-bounds] Coupvent des Graviers et al., new job-shop bounds with OR-Tools, 2025: https://arxiv.org/abs/2504.16106
- [pyjobshop-paper] PyJobShop, CP-SAT against CP Optimizer, 2025: https://arxiv.org/html/2502.13483v1
- [cvrplib] CVRPLIB: https://galgos.inf.puc-rio.br/cvrplib/en/bks_challenge/overview ; XL instances paper: https://arxiv.org/abs/2601.11467
- [pyvrp] Wouda, Lan and Kool, "PyVRP", INFORMS Journal on Computing 2024: https://arxiv.org/abs/2403.13795
- [timefold-py] Timefold Solver for Python, archived 2026-11-06: https://github.com/TimefoldAI/timefold-solver-python ; Timefold Solver: https://github.com/TimefoldAI/timefold-solver
- [frepple] frePPLe repository README: https://github.com/frePPLe/frepple
- [frepple-price] frePPLe pricing: https://frepple.com/pricing/
- OR-Tools: https://github.com/google/or-tools
- stockpyl: https://stockpyl.readthedocs.io/ and https://pypi.org/project/stockpyl/
- statsforecast: https://www.github.com/Nixtla/statsforecast
- VROOM: https://github.com/vroom-project/vroom
- Licences and versions: PyPI JSON metadata (`https://pypi.org/pypi/<package>/json`) and the projects' licence files, read 2026-12-17.
- Ithax: `LICENSE`; `docs/specs/0-product-brief.md`; `docs/specs/1-model-format.md` ("Top-level keys", "Indexed optimization"); `docs/specs/2-core-engine.md` ("Block reference", "Mathematical optimization in the model file"); `docs/specs/5-systems-and-design.md`; `docs/specs/build-guide.md` (M21 to M29); `docs/STATUS.md`; `templates/transport_plan`, `templates/staff_rota`, `templates/inventory_reorder_point`; `benchmarks/shortest_path`; `src/ithax/model/data_files.py:87`.
