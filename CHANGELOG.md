# Changelog

All notable changes to Ithax are listed here, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html), written to PEP 440 in the
Python package (owner decision F7, 2026-11-13).

**Compatibility within 0.x (F7):**

- The model format and the `/v1` API change only additively. A model file that loads keeps
  loading, and a `/v1` response keeps its fields (`tests/compat/`).
- Behaviour within 0.x is the current behaviour, not frozen (E1).
- A change that cannot meet this needs a new format or API version and an owner decision.

## [Unreleased]

### Added

- A plan with a formula can have several goals, which SCIP solves for the plans between them, and a goal
  of them can be a formula; goals are added and edited on the Plan screen (#1160; format 0.23).
- A plan can be a step of a chain: a forecast feeds its parameters, its goal's value or one decision feeds
  the next model, and Results says what each model was given (#1159; format 0.23).
- A plan can say which combinations count, read the period before, let a limit be missed at a cost, hold a
  limit only when a yes/no decision is yes or no, and make a decision 0 or within its bounds; each
  is set on the Plan screen, and Results says by how much a limit was missed (#1158; format 0.23).
- A plan's coefficients, limits, bounds and table cells can name a parameter, and a plan can have
  scenarios: one run solves the plan as written and for each scenario, and says what each changes
  (#835; format 0.23).
- Results says what one more of each limit of a plan is worth and between which numbers that holds, and
  says so where it is not one number (#1157).
- A process model has times, set-ups and results by type of item (#1164), formulas on an item's
  attributes for times and routes (#1168), and measures of your own (#1172; format 0.23).
- A server takes units of several pools at once, and an item can keep them through later steps, as a
  patient keeps a bed (#924). A more urgent item can interrupt one in service (#1180; format 0.23).
- A plan's formula can sum over a set and read a table or a parameter (#853; format 0.23).
- The formula of a plan's goal and limits is typed on the Plan screen, with what is wrong told by its
  character, and a button chooses the solver it needs (#853).
- A search that ends at the end of its range says so, and a button on Results widens the range and
  runs again. One whose best setting still leaves a growing queue says that no setting tried is an
  answer (#1134).
- A note can be kept with a run: written on Results, shown in Runs and in the report (#1144).
- Results says when another build of Ithax made the run shown, and offers to run it again; so does a
  comparison of two runs of different builds (#1137).
- Home says what is wrong with a project whose folder does not answer, is gone, is damaged or can
  only be read (#1028).
- The PDF of a run's results holds its fonts and charts. Its first page has the answer, the options
  side by side and what was modelled, and its last pages list the inputs and where each comes
  from (#270).
- Runs can go to another computer from the interface: Settings has the remote host's fields and
  checks that it can run your models, and "Run on" beside Run chooses it (#591).
- Results sets another run beside the one shown: two plans by their goal and the decisions that
  differ, two simulations on the measures you choose, of one project or two (#800). A finished
  chain opens the results of its last model (#1027).
- The Canvas shows the last run on its blocks: how busy each is, the average wait and the
  bottleneck, and says when the model has changed since. Results draws each repeat run as a dot,
  and how the likely range of an average narrows as repeat runs are added (#269).
- Any plan of a trade-off is shown with its decisions and limits, chosen by its row or its point
  (#1026), and Results shows the headline and key numbers without waiting for the tables (#679).
- Results shows a run's options side by side in one table, with their differences, below the charts;
  a measure keeps one unit, what did not happen is folded away, and a plan says what its goal is.
  Rates are per day in a run longer than one (#593).
- Results shows how far waits and times in the system spread: what half, 90% and 95% of the items
  are within, and the longest. A server or queue can have a target wait and a sink a target time,
  and the share within it is a measure that a goal or a limit can name. A finding tells how many
  items were still inside at the end, where they are many, and that averages depend on the run's
  length while their number grows (#819).
- Results shows how each station and pool spends its time: working, blocked, waiting for the pool,
  down, off shift or idle. The bottleneck finding names the station that works most, where it could
  name one that was only blocked, and a count after a batch says that each batch is one (#820).
- A run says about how long it takes yet and how long it took, runs are listed newest first by
  their time, experiment and size, and Results says when the model has changed since the run or
  a newer run goes on (#592).
- A scenario or a search that changes a parameter no block uses gives a warning, and a ticked "Use
  parameter" says when no parameter is chosen yet (#887).
- An agent model whose step is too long is told so after a run, with a step that is short enough;
  before, only a guess was made from its rates (#1033).
- While a run goes on, its screen shows each option's key numbers so far, from the repeat runs
  that finished, and a search's trials as they finish; "Pause updates" holds them still (#116).
- A long run shows its values over time and exports them as CSV, however many rows its table has:
  Results reads one value at a time, and the service can answer a part of a table (#606).
- A stocks-and-flows run warns when a short pulse falls between two steps and is left out (#1024).
- A plan that runs out of time shows the best one found and how far from the best it may be; it
  used to be lost. A trade-off keeps and marks the plans whose solve stopped early (#814).
- **Stocks and flows, and agents, are drawn and edited on the Canvas**: stocks, flows with their
  pipes, and populations with their states and transitions, each by pointer or keyboard. Home
  lists the drug infusion and epidemic templates with their lessons, and "New empty project"
  offers both. A chain, and any kind of model the Canvas cannot draw, opens as a read-only
  outline and still runs (#538).
- With nothing selected, the side panel tells what the model is: its question, its key measure,
  the last answer, how many runs Run starts and how long they take (#845, #636).
- A run that goes on, and how it ended, is told on every screen (#845).
- **Calculators**, on a screen of their own that needs no project: the NIOSH lifting equation,
  SPAR-H human error probability, reliability block diagrams, the mean life of redundant units,
  life-data fits with units that did not fail, fault trees, and six for inventory (order
  quantity, newsvendor, reorder point, safety stock, lot sizing, and safety stock across a supply
  chain). Each opens on a worked example and names its source. Scripts reach them at
  `/v1/calculators`, assistants through `list_calculators` and `calculate` (#779, #780, #630,
  #783).
- Calculators for **statistics, quality and money**: compare two or more groups (yes, yes but
  by less than matters, no, or not enough data), linear regression, control charts for single measurements, defects and the share
  defective, decision trees, loan payments, and what an investment is worth. Each says in plain
  words what its answer does not show (#948, #949, #950).
- A calculator's lists are filled from the columns of a CSV, Excel or Parquet file, and a control
  chart is drawn above its table (#951).
- Calculators for **machine parts and rolling**: whether a shaft outlasts its load and the smallest
  diameter that does, whether a bolted joint stays closed and its bolt holds, whether the teeth of
  spur gears hold and how long they last, and the force, torque and power of a cold rolling pass
  against what the mill can give (#988, #989, #990, #991).
- A server can learn: with a `learning_rate`, each doubling of the items it has started
  multiplies its service time by that rate (format 0.19) (#781).
- Results name a stock that falls below zero, and when, unless it is marked with
  `can_be_negative` (format 0.22) (#818).
- People in a pool can be absent for whole shifts, with a probability: `absenteeism` (format 0.20)
  (#782).
- **Tidy**, beside "Fit", puts the drawing in order from left to right in one undo step. A model
  without places is laid out the same way, and the templates open as they were arranged (#817).
- Settings can save a problem report: one text file with the versions, the settings, the end of the
  log and, if you choose one, a run. You read it first, it leaves out names and access codes, and it
  is sent nowhere. Each line of the log now has its time (#829).

### Changed

- Large plans solve sooner: 100,000 decisions in about 5 s in place of 14 s, in less memory. A
  plan's run that you cancel ends while the solver searches, not after it, and it keeps to the
  workers you gave it (#1156).
- Agent models of 1,000 agents and more run many times faster, a run of 10,000 agents about 30
  times, with the same results for a seed (#1033).
- A search starts its worker processes once instead of once for every setting, so a short one takes
  about a third of the time, with the same answer; the repeat runs of a population model now use
  every core allowed (#821).
- A process run that is cancelled, or stopped at its time limit, keeps the results of the repeat runs
  that had finished, marked as partial (#813).
- A large process run uses far less memory: 1,000 machines run 30 times now finish with their
  results, where the run used to end at the memory limit after its last repeat run (#813).
- A new decision of a plan starts with a lower bound of 0, and an empty bound reads "no limit"
  (#1020).
- **Results change for a server with a shift and a failure.** When units fail, the crew on shift
  now moves to units that work: ten machines with a crew for two go on at full rate while two are
  down, where they almost stopped before. Set the failure's `crew` to `stays` for the old rule
  (#809).

### Fixed

- A nonlinear plan with a ratio whose divisor may be 0, such as `y / x >= 2`, was called impossible,
  and one whose best plan lies where a root ends could be called best when another was better. A
  formula that divides by a table's 0 is now told before the run (#853).
- A plan with a root or a logarithm of something that is negative in part of its range is solved over
  the rest, and a goal with no end is no longer given a made-up best value (#853).
- With three options or more, the headline of Results names the best of them and those that cannot be
  told apart from it, whatever the order they were added in (#1136).
- A model with opening hours, a schedule or an arrival rate by the hour no longer warns that it was
  still changing after its warm-up only because day and night differ (#1142), and its rates read per
  day from one day on (#1141).
- An assistant gets no answer from a run whose numbers depend on the length of its step, as the app
  gives none (#1135), and is told that a plan's `dual` is a bound (#1138).
- One project folder that does not answer, as on a network drive that has gone, or that cannot be
  written, no longer stops Ithax from starting or holds up the other projects (#844, #1028).
- A list of projects or of imported files that cannot be read is never replaced by an empty one
  (#1028).
- After an update, a chain no longer reuses a part that an older build computed, and a remote host
  with another build of the same version is refused (#1019).
- The headline of a comparison leads with fewer items finished or more lost, then the time in the
  system, and says when a change gains nothing overall or makes no difference at all (#1023, #887).
- "Cannot keep up" is no longer said of a run that finished its work, and a run that lost at least
  5% of its items says so (#1022).
- Results, the model's side panel and the PDF show a run's warnings before its answer; no screen
  showed them. Numbers that depend on the step are no longer given as an answer (#1017).
- A model that takes a moment to check no longer opens smaller than it needs to on the Canvas.
- With an expression in focus, a click on an item after a finished value selects the item; its
  name used to be added to the number (#1025).
- A trade-off over whole numbers no longer lists a plan that another plan beats at the same cost.
  Run such models again (#1021).
- Results words what one more unit of a limit is worth as a bound: "Goal change per unit more, at
  best". It can be less, or nothing, when several limits meet at the best plan (#1018).
- At text sizes above 100% the Canvas moves its blocks apart as they grow, so they no longer lie
  over each other (#586).
- **Wrong results in earlier versions: a system dynamics model whose time step is too long.** At
  the step of a new project, two stocks in a 10-day cycle peaked at 114 instead of 1, with no
  warning. Each run is now repeated at half the step, and when a key number moves by more than 1%
  the results say so, give both values and suggest a step. Run such models again (#805).
- **Wrong results in earlier versions: an agent model whose time step is long for its rates.** At
  the step of a new project, an epidemic of 5,000 people peaked at 1,911 instead of 1,519, with
  no warning. Such a model now warns and suggests a step, a new model takes its step from its
  fastest rate when its transitions are added, and the results say that the likely range covers
  chance, not the step (#806).
- The largest, smallest and mean values of system dynamics and agent models now count every step.
  A peak between two recorded points was missed (#808).
- A disk that fills during a run no longer leaves the run "running" for good: the run goes on if only
  its progress could not be written, and otherwise fails and says that a disk is full. Run on a
  full disk, or in a project that can only be read, says so and leaves nothing behind (#812).
- On a shared computer, another user can no longer read the access token from the browser's command
  line: the address Ithax opens holds a code that counts once (#832).
- After an upgrade, Ithax no longer goes on using the old version's service in silence: it replaces
  an idle one and names a busy one. Settings, About says which build runs (#815).
- A project that a newer Ithax saved in a form this one does not know is refused with "Update Ithax"
  and left as it is, and what a newer Ithax added to a project's record is kept (#815).
- An undo no longer erases a change that another program made to a project's model file, such as an
  editor or a `git pull`. The change is taken in as a new revision, and the canvas shows it for
  review (#811).
- **Wrong results in earlier versions: a server with two or more units and a failure.** An item
  on the failed unit kept a good unit idle too, so waits were too long and throughput too low
  (a model of three busy units passed 0.65 items per min where 0.8 is right). Run such models
  again (#786).
- **Wrong plans in earlier versions: a yes/no decision linked to a quantity by a very large
  limit** (10,000,000 or more), or a limit in very small numbers. A plan could be called
  optimal while it broke its own limits. Every plan is now checked against them and solved for
  again when it breaks one; when no plan holds, the run says so (E524) (#787).
- A constraint whose numbers are too far apart for a solver gives a warning when the model loads
  (W520) (#787).
- A capacity and shifts that do not match now give a warning that names both numbers (W206), and
  the advice for an overloaded block names the setting that holds it back (#803).
- Results say that a station cannot keep up only for the options that ran and were overloaded,
  and name the option (#804).
- An edit, so an assistant too, can change the step and the time unit of a system dynamics model
  and the step of an agent model, and add a second experiment to either (#807).

## [0.1.0] - not yet released

The first release: Phase 1 (milestones M1 to M11) and Phase 1a (M12 to M16). It runs on Linux
on x86_64 and needs no network once downloaded. The owner tags and publishes it (owner
decisions, 2026-11-15).

### Added

- **Model format 0.3.** One JSON file holds a process or optimization model. It has units
  on every time and rate, parameters, scenarios and experiments. Validation reports every
  problem as an issue with a code, a place and a hint; no input makes the loader fail
  (specs 1 and 2).
- **Process simulation on SimPy.** The blocks are source, server, queue, delay, branch,
  batch, unbatch, store, resource pool, schedule, failure and sink. Runs have replications,
  warm-up, seeds and confidence intervals, and every block is checked against a benchmark
  with a known answer.
- **Optimization.**
  - Linear and mixed-integer models on HiGHS through Pyomo, with indexed sets and tables.
  - A simulation-based search on Optuna, whose candidates are confirmed with fresh random
    numbers, and whose best is labelled "best of N tried, not proven".
- **The engine service** (`/v1` HTTP and WebSocket API) for projects, models, data import
  (CSV and Excel), runs, results, findings, settings and licences. It listens on 127.0.0.1
  only and checks a token.
- **The MCP server** (`ithax-mcp`), so an AI assistant can build, check, run and explain a
  model through the same API.
- **Findings** in plain words: the bottleneck, instability, idle capacity, too few runs, and
  optimization results.
- **The interface**, in the desktop shell (Tauri) or the browser: Home, the Canvas, Data,
  Experiment, Run monitor, Results with charts and exports (CSV, PDF, project zip),
  Settings and Help. Help lists the open source licences of every package and engine.
- **Ten templates with lessons.** Learn mode walks through each one, ending in a
  predict-and-run exercise; the Build form picks a template from two questions.
- **The Linux package.** A self-contained archive, which installs commands and a menu entry,
  and an AppImage. Each comes with a SHA-256 checksum and is unsigned.

### Fixed in Phase 1a

- **Correctness (M13).**
  - Negative samples are caught.
  - The store's inventory position follows the textbook.
  - Warnings cover schedules, failures and pools.
  - Zero-time loops are guarded.
  - Solver values are cleaned.
  - Crossed variable bounds and plans with nothing to decide are errors.
  - Rate units are allowed in constraints.
  - Alternate optima are warned about.
- **Data safety (M14).**
  - Model saves are atomic.
  - The service stops in bounded time.
  - Large optimization results stay small.
  - MCP edits are typed.
- **Usability (M15).**
  - Numbers, units, metric names and messages are in plain words.
  - The Canvas works at 200% text and in narrow windows, and shows every error at once.
  - Results lead with the comparison.
  - Recent projects can be renamed and removed, and lessons resume where they were left.
  - The idle timeout is set in minutes, hours or days, or never.

### Known limitations

- Linux only. A Windows installer is planned for Phase 2 (F5).
- Unsigned packages: check the SHA-256 checksum (spec 0 "Risks").
- The remote (SSH) run target is Phase 2 and the cluster (Slurm) run target Phase 4. Both
  are refused with E172 until then.
- Several defaults are proposals that the owner has still to confirm, marked "owner to
  confirm" in the specs.

[Unreleased]: https://github.com/Gravelaw/Ithax/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Gravelaw/Ithax/releases/tag/v0.1.0
