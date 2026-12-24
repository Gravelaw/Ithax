# Journey map for tester agents

Tester agents (`.claude/agents/tester.md`) walk these journeys after every 4 closed milestones,
in the latest build. Each journey is a task a user wants done, not a list of screens. A step
fails when a first-time user could not do it from what the screen shows. Detailed steps for
existing features are in `docs/release/phase-2-walkthrough.md`; personas are in
`docs/research/spec-3-persona-walkthrough-business.md` and `-student.md`.

| # | Persona | Journey | Done when |
|---|---|---|---|
| 1 | Business user | Start the app, open a template from Home, run it and read the answer | The Results headline states the key number in the user's words |
| 2 | Business user | Build a small process model on the Canvas from scratch and run it | The model runs with no issue and the results match the template it copies |
| 3 | Business user | Import a CSV or Excel file and use it as an input | The data is used by a run, and a bad cell is reported in plain words |
| 4 | Analyst | Compare scenarios and find the best setting with a search | The best scenario and its guarantee or limit are stated |
| 5 | Analyst | Solve an optimization model and read the plan, its duals and gap | The plan, its status and its limits are clear without the docs |
| 6 | Analyst | Run a system dynamics or agent model, and a chain | The model can be seen and edited in the app, not only through MCP |
| 7 | Power user | Run a model on the remote (SSH) target chosen in the app | The target is set and chosen in Settings, and the run's results come back |
| 8 | Student | Follow a Learn lesson and do its task | The lesson is done in the app, not only read |
| 9 | Any | Use an assistant through MCP to build and run a model from a text description | The assistant's model runs and its answer matches the app's |
| 10 | Any | Unscripted: pick a real problem from the persona notes and solve it | The tester reaches an answer, or files where they got stuck |
| 11 | Operations analyst | Import a file of about 50,000 calls, fit the call length and use it in a queue | The right column is fitted, and the run uses it |
| 12 | Manager | Compare three staffing levels with today's, for the same call centre | The answer says how many people are enough, in one unit, with today's level included |
| 13 | Process engineer | Build a scrap mix from nothing: ingots, alloys and scrap to a steel grade at least cost | The published cost, 8,495, is reached and the charge can be read |
| 14 | Production planner | Plan a raw material mix over six months: buy, store and blend | The published profit, £107,843, is shown in full, and each month's plan can be read |
| 15 | Senior optimization engineer | Plan a factory's product mix over six months, then change one machine's hours | The change is made in one place, and the new plan is compared with the old |
| 16 | Supply chain OR analyst | Choose which of 16 warehouses to open for 50 customers (OR-Library cap41) | 1,040,444.375 is shown, and the open warehouses are listed without the zeros |
| 17 | Principal engineer | The same for 100 warehouses and 1,000 customers (OR-Library capa) | The model can be edited, the gap is stated plainly, and Results stays usable |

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
