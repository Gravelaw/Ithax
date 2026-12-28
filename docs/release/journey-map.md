# Journey map for tester agents

Tester agents (`.claude/agents/tester.md`) walk these journeys after every 4 closed milestones,
in the latest build. Each journey is a task a user wants done, not a list of screens. A step
fails when a first-time user could not do it from what the screen shows. Detailed steps for
existing features are in `docs/release/phase-2-walkthrough.md`; personas are in
`docs/research/spec-3-persona-walkthrough-business.md` and `-student.md`.

**Stage** is when a journey can first be walked: *today* means now, though it may fail; otherwise the
milestone that must close first. **Priority:** A is a gate for a release, B is walked in every tester
round, C when its area changes. Journeys 18 to 47 came from the expert council of 2026-12-25
(`journeys.md` in `docs/research/council-2026-12-25/`), 51 and 52 from its `formulation.md`, and 48 to 50 from
the owner's request on metals, and 53 to 61 from its second round; seven are drawn in full in `docs/design/journeys.md`.

| # | Persona | Journey | Stage | Done when | Priority |
|---|---|---|---|---|---|
| | **Students and teachers** | | | | |
| 8 | Student | Follow a Learn lesson and do its task | today | The lesson is done in the app, not only read | A |
| 18 | Student | Change one thing beyond the lesson and explain it | today | A second change is run, and a one-sentence explanation is saved with it | A |
| 24 | Teacher | SIR with averages and with agents, compared | M23a; comparing, #800 | Both peaks and dates on one chart; the difference is explained in the lesson | A |
| 25 | Teacher | Hand out a project, collect 30 versions, mark them | not placed (#842) | 30 files open side by side; inputs and answers in one list, under 10 min | B |
| 26 | Student | Job shop FT06 on a Gantt chart | M31 | 55 reached; one move by hand shows why it is worse | C |
| | **Small business** | | | | |
| 1 | Business user | Start the app, open a template from Home, run it and read the answer | today | The Results headline states the key number in the user's words | A |
| 2 | Business user | Build a small process model on the Canvas from scratch and run it | today | The model runs with no issue and the results match the template it copies | A |
| 19 | Bakery owner | "Do I need a second oven?" with batches and a shift | today | Answer in loads per day for 1 and 2 ovens; first run is right; at most 40 clicks | A |
| 3 | Business user | Import a CSV or Excel file and use it as an input | today | The data is used by a run, and a bad cell is reported in plain words | A |
| 21 | Any | Send a project to a colleague and get it back | today | One file, opened from the app both ways; same numbers | A |
| 27 | Shop owner | How much stock of one item to hold | M24 | Reorder point and cost, with formula and source shown | B |
| | **Operations and supply chain** | | | | |
| 4 | Analyst | Compare scenarios and find the best setting with a search | today | The best scenario and its guarantee or limit are stated | B |
| 11 | Operations analyst | Import a file of about 50,000 calls, fit the call length and use it in a queue | today | The right column is fitted, and the run uses it | B |
| 12 | Manager | Compare three staffing levels with today's, for the same call centre | today | The answer says how many people are enough, in one unit, with today's level included | A |
| 16 | Supply chain OR analyst | Choose which of 16 warehouses to open for 50 customers (OR-Library cap41) | today | 1,040,444.375 is shown, and the open warehouses are listed without the zeros | B |
| 28 | Demand planner | Forecast sales, then plan production from it | M34 | Backtest error shown; plan uses the forecast | B |
| 29 | Dispatcher | Tomorrow's delivery routes from a spreadsheet | M33 | Every stop in its window; routes printed per driver | B |
| 30 | Consultant | One-page report a client can challenge | M21a | Every input, option and limit is on it | B |
| | **OR engineers** | | | | |
| 5 | Analyst | Solve an optimization model and read the plan, its duals and gap | today | The plan, its status and its limits are clear without the docs | B |
| 15 | Senior optimization engineer | Plan a factory's product mix over six months, then change one machine's hours | today | The change is made in one place, and the new plan is compared with the old | B |
| 17 | Principal engineer | The same for 100 warehouses and 1,000 customers (OR-Library capa) | today | The model can be edited, the gap is stated plainly, and Results stays usable | C |
| 31 | OR engineer | Bring an existing MPS or LP model | not planned | Same optimum as its own solver; names kept | B |
| 32 | OR engineer | Optimise a plan, then test it in simulation | M26a (#852) | Share of weeks the plan holds, with its range | B |
| | **Healthcare** | | | | |
| 20 | Clinic manager | Visits file with timestamps; 2 or 3 doctors | today | Arrivals by hour come from the file; wait for each, inside opening hours | A |
| 33 | Emergency analyst | Urgent first, shared nurses, 4-hour target | partly; per class, M24a (#616) | Share seen in 4 h, by class, with a range | B |
| 34 | Pharmacist | Infusion dose over time | M23a | Level in range is marked; matches the formula | C |
| | **Manufacturing and process** | | | | |
| 13 | Process engineer | Build a scrap mix from nothing: ingots, alloys and scrap to a steel grade at least cost | today | The published cost, 8,495, is reached and the charge can be read | B |
| 14 | Production planner | Plan a raw material mix over six months: buy, store and blend | today | The published profit, £107,843, is shown in full, and each month's plan can be read | B |
| 23 | Small manufacturer | 4 products, 3 machines from a spreadsheet; break it, find why, fix it | today | No retyping; clashing limits named; no negative amounts | A |
| 22 | Maintenance engineer | Failure records to a replacement age | M24 | Fitted life and cost per hour, with a published check | B |
| 35 | Scheduler | One week of a small shop, from a CSV to a Gantt chart | M31 | Late jobs listed; one job moved and re-solved | A for M31 |
| 36 | Process engineer | Tank heating or pump system over time | M25 | Matches the known answer; missing engine explained | C |
| 37 | Rolling-mill engineer | Force and torque for one cold pass | M37 | Published worked example reproduced | B |
| | **Blending: metals, paint, chemicals** | | | | |
| 48 | Blend planner, copper smelter | Choose which mines' concentrate to blend this week, within the smelter's own limits | M26b; the pack M26c | Element and ratio limits of the company are entered once; the plan names the limit that costs the most; the paper's small case agrees with its published result | A for M26c |
| 49 | Steel melt planner | A charge from scrap and alloys, then the same with a cheaper scrap of uncertain copper | charge today; uncertainty after M26 | The charge keeps the copper limit with a stated margin | B |
| 50 | Zinc blend planner | Compare two smelters' rules on the same concentrates | M26b | Both rule sets on one page, with the cost of the difference | B |
| 51 | Paint formulator | Cut the cost of a white emulsion without losing hiding or breaking the volatile limit | in a file today; in the app M26a, sheet M26b | The recipe adds up to 100%; every property stands beside its limit; the app says whether the plan is proven | A for M26b |
| 52 | Coatings chemist | From 65 test panels: which recipe next? | M26 | Rows that do not fit are named; each property says how far to trust it; three trials are suggested with a reason | A for M26 |
| | **Mechanical, FEA, CFD** | | | | |
| 38 | Design engineer | STEP bracket to peak stress | M46 | Known plate-with-a-hole answer; mesh check shown; under 30 min | A for Phase 3 |
| 39 | Engineer | Pressure drop in a duct (CFD) | annex B, unordered backlog | Within the stated error; "is the mesh good enough?" is answered | B |
| 40 | Robotics student | Pendulum or linkage | M25a | Period matches theory; motion is played | C |
| | **Researchers and scripters** | | | | |
| 7 | Power user | Run a model on the remote (SSH) target chosen in the app | M21a | The target is set and chosen in Settings, and the run's results come back | C |
| 41 | Researcher | Rerun a published model from a terminal | partly (API); one command, M28 (#841) | One command, same numbers, versions recorded, citation given | B |
| 42 | Researcher | Which inputs matter: sensitivity study | M26 | Ranked inputs with error; survives a restart | B |
| | **AI-assistant users** | | | | |
| 6 | Analyst | Run a system dynamics or agent model, and a chain | M23a; a chain is read-only | The model can be seen and edited in the app, not only through MCP | B |
| 9 | Any | Use an assistant through MCP to build and run a model from a text description | today | The assistant's model runs and its answer matches the app's | B |
| 43 | First-time user | Connect an assistant, then check its work | M28 | Connected in 5 min from the app; each change reviewed before it counts | B |
| | **Administrators and IT** | | | | |
| 44 | IT administrator | Install for 30 lab machines, offline, locked down | Linux today; Windows #848 | Silent install; no network traffic; licences listed; clean removal | B |
| 45 | Any | Upgrade and keep old projects | today | Last version's projects open with the same answers | A |
| | **Domains added on 2026-12-25** | | | | |
| 53 | Quality engineer | "Did the new setting change the result, and is the process in control?" | M36 | The answer says yes, no or not enough data, and what it does not show | B |
| 54 | Site manager | "When does the project finish with two crews?" | M39 | A finish date, and the tasks that decide it | B |
| 55 | Ward manager | Next week's roster from a list of people and rules | M39 | Every shift filled, or the rule to give up is named | B |
| 56 | Shop owner | "Which orders will be late?" from last year's table | M40 | The error on orders it had not seen is shown beside the answer | B |
| 57 | Water engineer | "Does the furthest tap get enough pressure?" | M41 | The lowest pressure and where it is | C |
| 58 | Site owner | "How much solar and battery makes sense here?" | M43 | Sizes and yearly cost, with the no-battery case beside it | B |
| 59 | Any | Install an add-on on a computer with no network | M51 | One carried file; the model that needed it then runs | A |
| 60 | Production manager | "Is a fourth till worth it?", in money | M24a | Cost for 3 to 6 tills, and whether the best two can be told apart | A |
| 61 | Maintenance planner | One mechanic for three machines; the line stops with a station | M24a | Time lost to repair, to waiting for the mechanic and to the stop, apart | B |
| | **Contributors and everyone** | | | | |
| 46 | Contributor | Clone, change one thing, open a pull request | today; terms open (#131) | Checks pass within an hour from the README alone | B |
| 62 | Any | Update Ithax, then run an old chain and an old project again | #1019 | No number of the older build is shown as new | A |
| 63 | Analyst | Ask an assistant to run a model, and to explain the answer | today | The assistant passes on every warning of the run, and puts "one more is worth" as a bound | A |
| 47 | Engine developer | Add a domain with one block as a package | M35 | No core edit; validates, runs, shows results | C |
| 10 | Any | Unscripted: pick a real problem from the persona notes and solve it | today | The tester reaches an answer, or files where they got stuck | A |

**The beta's set** (#828): 1, 2, 3, 8, 10, 12, 18 to 21, 23 and 45, each walked once with the pointer and once
with the keyboard alone. 23 joined them when M21c let cells be pasted and an impossible plan say why (#822,
#826). Record clicks, typed fields, wrong turns, and whether the first answer was true.
**A journey passes only when the first answer the app gives is true,** checked by a second calculation.

**Last walk, 2026-12-26 at 840411f** (`docs/research/council-2026-12-26/journeys.md`): 5, 10, 27, 37 and 53
pass; 2, 6, 18, 24 and 34 pass in part; 1, 3, 12, 19, 20, 21, 22 and 23 fail. What each failure waits for: 1 on #595,
3 on #1029, 12 on #824, 19 on #1017, #1023 and #1035, 20 on #824 and #1029, 21 on #825, 23 on #822 and #826. 22 stops at
the fitted life, because no calculator gives a replacement age.
M21c has since closed #595, #822, #824, #825, #826 and #1035, and M23f #1017 and #1023; M21b lets an indexed plan
be edited (15 and 17). None of these journeys has been walked again since. Six milestones have closed since that walk
(M23f, M21a, M35, M33, M21c and M21b), so a round is overdue: the beta checkpoint's (#556) comes next.

Journeys 11 to 17 need data that is not in the repository. Their models and sources are in the
project's files (`dataset-trials/`), because the textbook problems' terms are not cleared. A
tester without those files can rebuild them from the sources: Kaggle
`donovanbangs/call-centre-queue-simulation` (11 and 12); the MathWorks example "Mixed-integer
linear programming basics", after Westerberg, Bjorklund and Hultman 1977 (13); H. P. Williams,
*Model Building in Mathematical Programming*, Food manufacture 1 and Factory planning 1 (14 and
15); OR-Library `cap41` and `capa` (16 and 17). The first walk is in `docs/research/spec-3-journeys-complex-data.md`.

For each journey record: steps taken, expected, actual, a screenshot path, pass or fail.
File each failure as a GitHub issue (`type:bug` or `type:feature`) in the fix sub-milestone
`M<n>f` that follows the round.
