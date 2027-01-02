# Spec 4: Content, Learning and AI Access

> Version 1.30 · working copy in the repository (the source of truth) · changes are listed under "Changes in this version".

This spec covers what makes the tool usable by non-experts: ready-made templates, lessons, findings in plain language, and an MCP server so any assistant can build and run models.

> **Warning: partly tested.** The MCP tools have run against one real assistant, Claude Code with Claude Opus 5.5 (M7, `docs/research/spec-4-mcp-trial-2026-11-08.md`), which changed two descriptions, and at M10 built and ran each of the ten templates' problems from a text description (`docs/research/mcp/`), which changed two more; other assistants may still find names, inputs or descriptions to change.
> The finding thresholds (0.85, 0.30, 10%) were checked at M8 on the coffee shop and the three-machine line, on their fixtures (AKS-117) and end to end through the service (AKS-135), and at M10 on all ten templates and their exercises, and kept (AKS-125, owner to confirm); the user can change them in `settings.json` (spec 3).
> All thirteen templates are written; Home lists them all, since the Canvas draws the domain of each (#538).
> The ten of Phase 1 (coffee shop, three-machine line and machine breakdowns, AKS-122; clinic patient flow, warehouse pick and pack and inventory reorder point, AKS-139; transport plan, AKS-123; product mix, staff rota and how many machines, AKS-140) and spec 5's two (drug infusion and epidemic among people, #442) are each checked by the template test; Learn mode and the Build form are built in the interface (AKS-124), checked end to end against the coffee shop and the product mix only, and no outside user has tried them yet.
> Verify each at its milestone and update this spec.
> See "Known gaps" in the Build guide.

## Scope

- **In:** the Phase 1 template library, Learn and Build modes, the findings generator, the MCP server.
- **Out:** embedding a language model in the product.
  Users connect their own.

## Template library

Each template is a model file, a short lesson, the expected results and one exercise.

| Template | Teaches | For | Blocks exercised | Scope touched |
| --- | --- | --- | --- | --- |
| Coffee shop queue | Arrivals, service, waiting | Students | source, server, sink | people |
| Three-machine production line | Bottlenecks, buffers | Both | source, server, queue, delay, sink | machines |
| Machine breakdowns | Failure and repair, availability | Both | source, server, failure, sink | machines |
| Clinic patient flow | Routing, shared staff | Both | source, branch, resource_pool, server, sink | people |
| Warehouse pick and pack | Batching, shifts | Business | source, batch, unbatch, delay, schedule, server, sink | goods movement, people |
| Inventory reorder point | Stock rules, stock-outs | Business | source, store, sink | materials as stock |
| Product mix | Linear programming | Students | optimization domain | materials as inputs |
| Transport plan | Network optimization | Business | optimization domain | movement |
| Staff rota | Integer programming | Business | optimization domain | people |
| How many machines? | Simulation-based optimization | Both | simulation-based search | machines |
| Drug infusion | Stocks, flows, steady state (system dynamics) | Students | stock, flow | materials as stock |
| Epidemic among people | Agents, contacts, R0, final size (agents) | Students | population, transition | people |
| A day of deliveries | Vehicle routing: capacity, time windows (#627) | Business | depot, stop, vehicle | movement |

Phase 1 covers machines and people as resources, materials as stock, and movement as transport time.
Physical movement, material behaviour and physics arrive in Phases 2 and 3.
A template's model may extend the example file of the same name.
Phase 1 keeps the first ten templates; spec 5's two adapters add one each in Phase 2, Drug infusion and Epidemic among people (#442); an eleventh Phase 1 subject, forklift or AGV transport, and template expansion in general come in Phase 3 (2026-11-09 B7 item 3).
From M26c an industry pack groups templates, lessons, sample data and example rules for one industry, as data only (spec 8).
Home's gallery lists only the templates whose domain the Canvas draws (spec 3 "Domains the interface opens"): `process`, `optimization`, `system_dynamics`, `agent` and `routing` (#538, #627).
A template of another domain would be served by `GET /v1/templates` and `list_templates`, and start a project through `create_model`, but not be listed (#537).

## Learn and Build modes

- **Learn:** opens a template with a guided walkthrough.
  Each step highlights one block and explains it.
  The exercise asks the user to change something and predict the result.
  The learner runs the starting model first, and the result shows before and after.
- **Build:** asks what the user wants to find out, suggests the closest template, and offers data import, which is optional (see "Build mode").
  From M21c it ends on the template's "Your numbers" sheet: its few inputs in plain words, to replace with the user's own.

Both modes use the same canvas and the same model file.

How Learn mode plays a lesson (AKS-124, owner to confirm; spec 3 "Screens" says where):

- **Starting.** Home's gallery lists the templates of `GET /v1/templates` whose `domain` the Canvas draws (#537; all thirteen, #585, #586, #627); each card has "Start the lesson".
  It reads the template with `GET /v1/templates/{tid}` and then creates a project from it with `POST /v1/projects` `{name, template}`, the project named after the template's `title`, and opens it on the Canvas with the lesson's first step.
  A refusal of either request is shown on Home as the service's issues; when the template cannot be read, no project is made.
  "Start again" makes a new project, so a lesson can be done again from the start ("What next").
  An answer that arrives after Home was left opens nothing (the project stays, listed in Recent projects) (review of PR #55).
- **Where the lesson lives.** The lesson is read from the package (`GET /v1/templates/{tid}`), never copied into the project.
  The step reached is kept with the project as `lesson_step` (`PATCH /v1/projects/{pid}`, spec 3; the configuration folder, not the project folder, holds it), so after a reload Home's card offers "Resume the lesson" in place of "Start the lesson" and opens that project at that step; "Start the lesson" makes a project only when the lesson is under way in no available project made from the template (#97): one made through Build, or whose lesson was left, is the user's own work and is not resumed (#1140).
  Opening a project from Recent projects (or making one by "New empty project", "Open a project" or the Build form) shows the model without the lesson: opening a project any other way ends the lesson (review of PR #55).
  "Exit lesson" ends it, clears the step, and leaves the project as an ordinary project.
- **Steps.** The interface reads `lesson.md` by the rules of "Template package".
  A step's text is shown as plain paragraphs, with text between backticks as code; nothing else of Markdown is interpreted.
  A step card, "Step k of n" with the step's heading and text, Back and Next, sits beside the model: above the side panel on the Canvas of a `process` model, beside the Table view of an `optimization` model.
  The component a step names is highlighted: on the Canvas its block is selected (so the side panel shows its settings), centred unless it is already in clear view, and ringed in the `learn` colour with a "Step k of n" tag; in the Table view of a plan the decision or limit of that id, or the goal for `objective`, is ringed and scrolled into view (the Table view is shown when a step starts).
  When the model no longer has it (the user removed or renamed it), the card says so and Next still works.
- **The exercise.** The last step shows its Change text and the change itself: each of `template.json`'s exercise edits with the value it sets, beside the value the model shown holds ("tills: 1 → 2"), each place and value in words: a setting as "mean of service of till", from the innermost part out, a list entry by its place ("capacity of shift 1 of rota") and a key a user named as written ("2 of parts of assemble_1"; #264), a path as "objective coefficient of tables" or "wood: limit", a list entry of the model by its name, a distribution as "exponential, mean 1 min" (#91); each place keeps the edit's own form, `till/service/mean` or the path, as its tooltip.
  "Make the change" sends those edits as one batch, one undo step, under the Canvas's Save rule: the same change the template test makes.
  The change counts as made when the model shown holds every value the edits set (`set_parameter`, `set_setting` and `set_path` are compared by value; an edit of another kind counts once "Make the change" has been accepted), so a change made by hand counts and an undo takes it back.
  "What do you think will happen?" lists the choices of `### Prediction`, one to pick, in the file's order.
  The card's Run is available once the change is made, a choice is picked and the Canvas's Run rule allows a run; it runs the template's `experiment` (none for an `optimization` model), whatever "Run options" shows, and opens the Run monitor.
- **After the run.** Results of that run show, above the headline card, the choice picked when the run was started ("You predicted: …"), whether it is the right one or which one is, and the `### Explanation` text, with the ways on of "What next".
  The right choice is shown only there, after the run.
- **Run it** (#598, M21c; `docs/decisions/2026-12-17-ux-redesigns.md`).
  A lesson has three kinds of step: read (a step of `lesson.md`), do, and predict (the exercise).
  Before the exercise the card shows the step "Run it": the learner runs the template's `experiment` on the model as it is, by the card's Run, and Next is available once that run is `done`; the card then shows the template's key measure from that run ("Your run: customers wait 4.5 min on average").
  The learner stays on the Model screen while it runs; a run that ends without an answer can be run again, and one that failed is a press away.
  The step highlights nothing, and it counts among the steps ("Step 4 of 5").
  The interface keeps that run's id with the lesson while it is open.
  A model the learner has already changed is run as it is, and the card says so: that the run is of their own version, or that the model already has the exercise's change, so that both runs will have it.
  Which of the two is read from the template's own model when the run starts, leaving out names, labels and places, and Results say the same under the two values.
  Once there is an answer the card offers no other run, which could only lose it, and the focus goes on to Next; an answer of another version than the lesson's own can be run for again once the model is no longer that version, unless it already has the exercise's change.
- **Before and after** (#598, M21c).
  Results of the exercise's run show, under the prediction, the key measure of the starting run beside that of the exercise's run, with the difference, each read from its own run's summary and said in the template's words ("Before: Customers wait 4.47 min on average. After: Customers wait 14.6 s on average. Difference: -4.22 min."); they are two runs of one seed, not a paired comparison, and the page says "from your two runs".
  When the starting run is gone, only the exercise's value is shown.
- **The setting a step is about** (#598, M21c).
  A step may name a setting on a second line, ``Setting: `<path>` `` ("Template package"); the side panel then opens at that field, once for each step and without taking the focus from the step card, with Id, Label and Position folded under "Name and place".
  Without one the panel opens as it does now.
- **What next** (#598, M21c; `docs/decisions/2026-12-27-what-a-lesson-leads-to.md`).
  After the result the page offers, beside "Try another lesson": the template's `next` lesson when it names one (Coffee shop, then How many machines?, then Three-machine line), by its title, and "Change it yourself", which ends the lesson and leaves the project open on the Canvas.
  The next lesson starts as from Home, in its own project, and the place kept for the finished one is let go.
  Home's card for a started lesson offers "Start again" (a new project) and "Open without the lesson" beside "Resume the lesson".
- **Not built at M10.** Ringing the one field the exercise changes (`docs/design/canvas-interactions.md` "Learn mode on the canvas"): the change is shown in the step card and made by its button instead.

## Findings in plain language

A rule set reads the results and writes short findings ahead of any chart.

| Finding | Rule |
| --- | --- |
| Bottleneck | The server that works most of its available time, when that share is at least the bottleneck threshold |
| Unstable system | Arrivals exceed capacity, so queues grow without limit |
| Idle capacity | A server below a set utilization, unless a schedule sets its capacity |
| Not enough runs | A confidence interval on a key metric too wide to act on, or too wide to separate two scenarios |
| Optimization result | Best values found, the gain over the starting point, and which constraints are tight |

Findings are produced by fixed rules, so they are the same every time and work offline.

## MCP server

The MCP server, a separate program that an assistant starts, exposes these tools to any connected assistant.
Each one maps to an API endpoint of the engine service from spec 3.

| Tool | Does |
| --- | --- |
| `list_templates` | Names and descriptions of available templates |
| `get_schema` | The model format and the documentation of each block type |
| `list_projects` | The projects the service knows |
| `create_model` | Starts a model from a template or from nothing |
| `rename_project` | Gives a project a new name |
| `remove_project` | Takes a project off the list, keeping its files |
| `get_model` | The current model file and its revision |
| `edit_model` | Applies a change to components, connections or parameters |
| `validate_model` | Returns errors in plain language |
| `run_model` | Starts a run and returns its id |
| `get_run_status` | Progress and state |
| `get_results` | Summary, findings and requested tables |
| `list_engines` | What is installed and what it can do |
| `list_calculators` | The calculators, their inputs and their sources |
| `calculate` | Answers one calculator |

Rules for assistant access:

- **Model files only.** No tool accepts arbitrary code or shell commands.
- **Same validation.** Assistant-built models pass the same checks as hand-built ones.
- **Visible to the user.** Models an assistant creates open on the canvas, where the user can inspect and change them.
- **Bounded runs.** Run time and memory limits apply to every run.
- **Every feature, with parity.** Each feature ships with a thin API and MCP tool and a parity test, and the last or second-to-last milestone of every phase is MCP hardening plus a trial with a different assistant (owner decision C6, 2026-11-13).

## Detailed specification

The sections below are binding.
Where they differ from the summary above, these win.
The MCP server, its tools, limits and acceptance case are built (M7: AKS-115, AKS-134, AKS-116); the finding rules are built and reach the run summary and `get_results` (M8: AKS-117, AKS-135); the template package format, its loader, the template endpoints and the first three templates are built (M10: AKS-122), three more templates (AKS-139), the transport plan with the indexed optimization layout (AKS-123), and the product mix, the staff rota and "How many machines?"
(AKS-140), so all ten are written; Learn mode and the Build form are built in the interface (AKS-124); the finding thresholds are re-checked on the ten templates and the assistant trials are done (AKS-125).

### Template package

```text
templates/<template_id>/
  template.json   id, title, summary, audience, concepts, estimated minutes
  model.json      a valid model file
  lesson.md       the walkthrough, one section per step
  expected.json   metric name, expected value, tolerance, source
```

- Each lesson step names one component to highlight and gives up to 80 words of explanation.
- The last step is an exercise: a change to make, a prediction to choose, and the explanation shown after the run.
- A template is accepted only if a run reproduces every value in `expected.json` within its tolerance.
- `source` is `theory` (the formula), `benchmark` (a `benchmarks/<case>` id) or `recorded` (seed, engine version, date).
  Every simulation template has at least one `theory` or `benchmark` entry; `recorded` entries are regression checks only.
  Optimization templates cite the published optimum.
  Every simulation template sets a non-zero `warmup`.

How a package is written and checked (AKS-122, from `docs/research/spec-4-teaching-practice.md` and `docs/research/spec-4-template-sources.md`; owner to confirm).
The templates live in `templates/<template_id>/` at the repository root; the loader is `ithax.templates` and the service serves the folder (spec 3 "Endpoints" notes).
A package is accepted only when every rule below holds; each problem is an issue (spec 1), E195 for the package, and the model's own issues with their own codes, their `path` a JSON Pointer into the package whose first segment is the file's name (`/template.json/minutes`, `/model.json/experiments/0/warmup`, `/lesson.md/steps/2`, `/expected.json/3/source`).
A package with any issue, error or warning, is not offered.

- **`template.json`** is one JSON object with exactly these keys, and `key_measure` below: `id` (the folder's name, an identifier as spec 1 defines it), `title` (non-empty text), `summary` (non-empty text, one or two sentences), `audience` (`"Students"`, `"Business"` or `"Both"`, the "For" column of "Template library"), `concepts` (an array of one or more non-empty texts), `minutes` (the estimated minutes, a whole number from 1 to 120, by the rule of `docs/decisions/2026-12-27-what-a-lesson-leads-to.md`), `experiment` (for a `process` model, and for a `system_dynamics` or `agent` model of spec 5 (#442), the id of the experiment the lesson and the template test run, which must set a `seed`, so its results repeat; `null` for an `optimization` or a `routing` model), `origin` (non-empty text: where the problem comes from), `licence` (an SPDX identifier: `AGPL-3.0-only` for a problem written for this project, else the source's, which must permit reuse; spec 0 "Risks") and `exercise`, an object `{edits}` whose `edits` is a non-empty array of spec 3 model edits ("Model edits") that make the exercise's change; the changed model must load with no error.
- **Keys from M21c** (`docs/decisions/2026-12-17-ux-redesigns.md`): `template.json` gains three keys, served with the others by `GET /v1/templates/{tid}`: `key_measure` (#595), `next` (#598) and `inputs` (#599); a package without one of them is refused (E195).
  - `key_measure`: `{"metric", "words"}`, a metric that a run of the template's model reports (for an `optimization` model `objective` or a variable, `variables.<id>`; for a `routing` model `objective`, `distance` or `routes`), and the sentence that states it, with one "…" where its value goes ("Customers wait … on average.").
    The `answer` finding leads with it ("Finding rules").
  - `inputs`: an array of two to six objects `{"label", "place", "help"?}`: `label` is the input in plain words with its blank ("A customer arrives every …", "Reorder when stock falls to …"), without a unit where the value there holds one ("2 min"), since the field shows it; `place` is one spec 3 model edit without its value, a `set_parameter` (`id`), a `set_setting` (`id`, `path`) or a `set_path` (`path`), naming a place the template's model holds; `help` is at most 30 words.
    The loader refuses a place the model does not hold, a place named twice, a number named twice in two ways (a distribution and its one number), and a place whose value is not a number, a quantity or a distribution with one number to set (E195).
    A place that uses a parameter is refused too: the input names the parameter.
    No template's model is changed to gain a parameter for an input: an input names the setting itself where the model has no parameter there.
  - `next`: the `id` of the lesson to offer after this one, or `null`; never its own, and following it never leads back.
- **`lesson.md` from M21c** (#598): a step's second non-empty line may be ``Setting: `<path>` ``, a `set_setting` path of the step's component that the model holds; the loader refuses one it does not hold (E195), and one in a lesson about an `optimization` model, whose steps name rows.
- **`model.json`** is a model file (spec 1) that loads with no issue at all, warnings included, and has no `empirical` `data` reference (a template carries no data folder).
  For a `process` model the named experiment's `warmup` is above 0 s and it lists no `scenarios`, since the expected values are read from the scenario `default`; the model after the exercise's edits still has that experiment and passes the same checks (review of PR #50).
  Its `length` includes the warm-up (spec 1 "Experiments"), and the lesson states the time measured as `length` minus `warmup`.
- **`lesson.md`** is Markdown: a first line `# <title>` equal to `title`, then one `## <heading>` section per step, at least two.
  A step's first non-empty line is ``Component: `<id>` ``, naming what the step highlights: a component of a `process` model, or a variable, a constraint or `objective` of an `optimization` model.
  Its text, every line after that one, holds at most 80 words (a word is a run of characters between spaces or line ends holding a letter or a digit).
  The last step's heading starts with `Exercise` and its text is three `### ` parts in this order: `### Change` (what to change, at most 80 words), `### Prediction` (two to four choices, one per line, each `- [ ] <text>` or `- [x] <text>` with exactly one `[x]`, the right one, each at most 30 words) and `### Explanation` (shown after the run, at most 80 words).
  No other step has a `###` part.
- **`expected.json`** is an array of one or more rows, each an object with exactly the keys `metric`, `value`, `method`, `source`, `reference` and optionally `run`.
  `metric` is a name as `summary.json` reports it: for a `process` model a metric of the scenario `default` (spec 1 "Metric names", every measure spec 2 lists for the component's type and `model.wip.mean`), for a `system_dynamics` or `agent` model one of its stepped statistics (spec 5, such as `body.value.final` or `people.susceptible.final`), or `search.best.<variable>` for an experiment with a `search`; for an `optimization` model `objective` or `variables.<id>`.
  `value` is a finite number in SI units, as `summary.json` reports it.
  `method` is one of spec 2's pass rules: `three_se` (|mean − value| ≤ 3 standard errors, the standard error being the summary's `half_width` divided by the t quantile it used, t(1 − (1 − `confidence`)/2, `n` − 1)), `exact` (the summary's mean and `value` equal to four significant figures) or `sig_figs_4` (a single value, an optimization result or `search.best.<variable>`, equal to four significant figures); a `process` metric of the scenario takes `three_se` or `exact`.
  `source` is `theory`, `benchmark` or `recorded`; `reference` is non-empty text: for `theory` the formula with its citation, for `benchmark` text starting `benchmarks/<case>` naming a case that exists, for `recorded` the seed, the engine and its version, and the date.
  `run` is `template` (the default) for the model as written or `exercise` for the model after the exercise's edits; a row's `metric` is checked against the model its run uses, so an exercise that renames or adds a component names its metrics as the edited model reports them (review of PR #50).
  A simulation template has at least one `theory` or `benchmark` row for `template`, and every template has at least one row for `exercise`, backing the right prediction.
  Whether a `benchmark` case exists is checked by the template test, which gives the loader the cases of `benchmarks/`; the service, which has no benchmarks folder, checks only the reference's form.
- **The template test** (`tests/templates/test_templates.py`, marker `template`, in `bash scripts/check.sh`) loads every folder under `templates/` with the loader (no issue), runs the model and then the exercise's model through the experiment manager, `experiment` with the file's `seed`, `replications`, `length` and `warmup` as written (`null` for an optimization model), and judges every row of its `run`; a template is accepted only when every row passes.
- **Projects from a template.** `POST /v1/projects` with `template` copies the package's `model.json` into the new project, with `meta.name` set to the project's name and `meta.template` to the template's `id`; the lesson and the expected values stay in the package, read with `GET /v1/templates/{tid}` (spec 3).

The Phase 1 templates (AKS-122, AKS-139, AKS-123, AKS-140), each problem written for this project (`AGPL-3.0-only`; sources and answers in `docs/research/spec-4-template-sources.md`):

| `id` | Model | Run | Theory or benchmark rows | Exercise |
| --- | --- | --- | --- | --- |
| `coffee_shop` | `examples/coffee_shop.json` with a description | `base`: 30 replications, `length` 210 h including 10 h of warm-up, so 200 h measured (#86), seed 12345 | M/M/1 wait 270 s, queue 2.25, utilization 0.75, cycle time 360 s, throughput 1/120 per s (`benchmarks/mm1`); Little's law WIP 3.0; 6,000 arrivals in 200 h | `tills` 1 to 2: Erlang C wait 162/11 s, utilization 0.375 |
| `three_machine_line` | `examples/three_machine_line.json` with a `queue` `buffer` of capacity 10 between cut and weld, and weld's `queue_capacity` 0, so parts wait in the buffer | `base`: 30 replications, `length` 100 h including 20 h of warm-up, so 80 h measured, seed 12345 | Throughput 1/120 per s; weld utilization 0.9, paint 0.5 (λE(S)/c in a stable line with no loss); 2,400 arrivals in 80 h | `buffer` capacity 10 to 3: the flow rows hold, and cut's utilization and the cycle time rise (`recorded`) |
| `machine_breakdowns` | One machine (arrivals every 4 min, 2 min jobs) with a `failure`: time to failure mean 90 min, repair mean 10 min | `base`: 30 replications, `length` 200 h including 10 h of warm-up, so 190 h measured, seed 12345 | Availability 0.9 (MTTF/(MTTF + MTTR), `benchmarks/failure`); utilization 5/9 of available time; throughput 1/240 per s; 2,850 arrivals | Repair mean 10 to 5 min: availability 18/19, utilization 0.5278; the wait falls (`recorded`) |
| `clinic_patient_flow` | Patients every 5 min; a `branch` sends 3 in 5 to `exam_rooms` and 2 in 5 to `treatment_rooms`, servers of capacity 3 each, both 8 min and both naming the `resource_pool` `nurses` of capacity 2 | `base`: 30 replications, `length` 200 h including 10 h of warm-up, so 190 h measured, seed 12345 | Nurse utilization 0.8 (`benchmarks/resource_pool`); M/M/2 on the nurses: cycle time 4,000/3 s, WIP 40/9 (Erlang C, Little); room utilizations 0.32 and 0.2133 (branch split); throughput 1/300 per s; 2,280 arrivals | `nurses` 2 to 3: M/M/3, utilization 8/15, cycle time 573.87 s, WIP 1.9129; the rooms' waits fall from 978 and 652 s to 101 and 83 s (`recorded`) |
| `warehouse_pick_pack` | Orders every minute into a `batch` `carts` of 5; `pickers` (capacity 3, 9 min a cart) on a `schedule` of 1 picker from 22:00 to 06:00 and 3 from 06:00 to 22:00; a 3 min `delay`, an `unbatch` and a `packer` of 30 s; written fresh, not extending `examples/warehouse.json` (see below) | `base`: 30 replications, `length` 216 h including 24 h of warm-up, so 192 h measured (8 whole days), `record_interval` 1 h, seed 12345 | Cart wait 120 s (`benchmarks/batch_unbatch`); scheduled fraction 7/9 (`exact`); throughput 1/60 per s; packer utilization 0.5; 11,520 arrivals; the pickers' utilization 0.7694 is `recorded` (see below) | Overnight capacity 1 to 2: scheduled fraction 8/9, throughput 1/60 per s; the pickers' wait falls from 3,704 s to 311 s (`recorded`) |
| `transport_plan` | Spec 2's indexed example: three depots (supply 300, 200 and 250 crates) and four customers (demand 180, 220, 150 and 170), a cost per crate on each of the twelve routes, minimize the cost; `sets`, `tables`, the variable `ship` over both sets, the limits `supply` and `demand` with `for` (format 0.2) | `experiment` `null`: one solve | Cost 2,690 and the twelve amounts (`benchmarks/transport`, the LP duality certificate of spec 2) | Centre's supply 200 to 210: cost 2,660, north's crates to the harbour 20 to 10 and centre's 200 to 210 (the same dual prices: each crate more at centre saves 6 − 3 = 3) |
| `inventory_reorder_point` | Customers every 6 h (4 a day) into a `store` with `initial` 70, `reorder_point` 20, `order_quantity` 50 and a constant `lead_time` of 5 d | `base`: 30 replications, `length` 1000 d including 50 d of warm-up, so 950 d measured, seed 12345 | The (R, Q) policy with Poisson demand (see below): stock mean 25.588, stock-outs 135.03, waiting customers 0.088181 and cycle time 1,904.7 s; orders 1/50 of the demand rate; throughput 4 per day; 3,800 arrivals | `reorder_point` 20 to 30: stock mean 35.501 and the same orders (theory); stock-outs 1.2 (`recorded`; theory 2.4414) |
| `product_mix` | Spec 2's product mix, `benchmarks/product_mix` with a name and description: chairs (profit 45) and tables (80), wood 5 and 20 of 400, labour 10 and 15 of 450 (format 0.1, flat) | `experiment` `null`: one solve | Profit 2,200 at 24 chairs and 14 tables (`benchmarks/product_mix`, the vertex enumeration of spec 2) | The table's profit 80 to 100: the same plan, profit 2,480 (`theory`: dual prices 2.6 and 3.2, both positive, so the plan stays optimal and unique) |
| `staff_rota` | A shop open seven days needing 6, 5, 5, 5, 7, 8 and 8 staff from Monday; seven patterns of five days in a row then two off; `staff` a whole number per pattern (`integer`, over `patterns`), the limit `cover` for `days` with the table `works`, minimize the people hired (format 0.2, indexed) | `experiment` `null`: one solve | 9 people (`theory`: the 44 person-days need at least 44/5 = 8.8 people, so 9 whole people, and a rota of 9 meets every day; see below) | `staff` made `continuous`: 8.8 (`theory`: the same bound, met exactly by a rota of fractions) |
| `how_many_machines` | `benchmarks/machine_count` with a name and description: the coffee shop with `tills` 1 to 5 searched, objective `wait` (minimize `till.wait.mean`), constraint `busy` (`till.utilization` ≥ 0.35), search budget 10 (the exhaustive path) | `base`: 30 replications (10 a candidate at the search stage), `length` 200 h including 10 h of warm-up, so 190 h measured, seed 12345 | `search.best.tills` 2, and the best's confirmed wait 162/11 s and utilization 0.375 (`benchmarks/machine_count`, Erlang C) | `busy` 0.35 to 0.2: best 3 tills, wait 30/17 s, utilization 0.25 (`theory`, Erlang C) |

How the delivery day reads (#627): `delivery_day` is a bakery with six stops, two of them with a time window, and three vans that hold 10 trays, cost £40 for the day and £1 a km, and leave at 7:00 or later.
Its rows are `sig_figs_4` on the measures of a routing run, `objective`, `distance` and `routes` (how many it has): £185.79, 65.79 km and 3 routes, and for the exercise, vans of 12 trays, £141.45, 61.45 km and 2.
They are `theory`: a test counts every plan there is, without the engine (`tests/templates/test_delivery_day.py`).
The `key_measure` is the `objective`, "The day's deliveries cost £….", and it holds for the user's own stops and vehicles too, as long as some vehicle has a price other than 0; without one the cost of a routing model is its distance.

How the transport plan reads (AKS-123, owner to confirm): an optimization template's rows are `sig_figs_4` on `objective` and `variables.<expanded name>`; its `benchmark` rows cite `benchmarks/transport`, whose optimum is proved by the duality certificate of spec 2 "Benchmark definitions" rather than published elsewhere, since the problem is written for this project; its exercise's rows are `theory`, the same certificate with centre's supply 210 (the dual prices stay feasible and the amounts stay non-negative, so the plan stays optimal and unique).
Lesson steps name declared ids (`ship`, `supply`, `demand`, `objective`) or expanded names.

How the AKS-140 templates read (owner to confirm):

- **Product mix.** The model is the benchmark's with a name and a description (format 0.1, so the flat layout of spec 2's first example is what a student sees); its rows cite `benchmarks/product_mix`.
  The exercise changes a goal coefficient rather than a limit (the transport plan's exercise is a limit's shadow price): the plan stays at the same corner while the goal's slope lies between the two limits' (the table's profit from 67.5 to 180), which the dual prices 2.6 and 3.2 prove at 100.
- **Staff rota: optimum by counting, not by a solver.** Every pattern works 5 of the 7 days, so adding the seven `cover` limits gives 5 × (people hired) ≥ 44: at least 8.8 people, which is the linear programme's dual with a price of 1/5 on every day.
  With whole people that is at least 9, and the rota `wed_sun` 3, `thu_mon` 1, `fri_tue` 3, `sat_wed` 1, `sun_thu` 1 meets every day, so 9 is optimal; with fractions (the exercise) `mon_fri` 0.4, `tue_sat` 0.4, `wed_sun` 2.4, `thu_mon` 1.4, `fri_tue` 2.4, `sat_wed` 1.4, `sun_thu` 0.4 meets every day exactly, so 8.8 is.
  The test checks these sums from the model's tables (guide rule 7: nothing is solved).
  Other rotas of 9 exist, so only `objective` has a row: an integer programme's optimal values need not be unique, and the template test must not depend on which one HiGHS returns.
- **How many machines?: a search template.** The model is `benchmarks/machine_count` with a name and description (the coffee shop with `objectives`, `constraints` and a `search`); `experiment` names the experiment holding the `search`, so the template test runs the search, and its rows are `search.best.<variable>` (`sig_figs_4`) and the scenario `default`'s metrics, which a search run reports for the best candidate's confirmation (spec 2 "Simulation-based optimization").
  The budget covers the five values, so the exhaustive path is taken and the result does not depend on Optuna's sequence; the search and confirmation take about 5 s on 4 workers for each of the template and the exercise, so the test stays in `bash scripts/check.sh`.

How the AKS-139 templates read the blocks (each a proposed default, owner to confirm):

- **Clinic: M/M/c through a pool.** When every server naming a pool has at least as many units as the pool and every such server's service is the same exponential distribution, the pool is never idle while an item waits anywhere (an item waiting for a server unit means all that server's units are held, each in service or asking the pool), so the number of items in the system is the M/M/c birth–death process with c the pool's capacity, whatever the order: the model's work in progress and a common sink's cycle time are Erlang C's.
  The waits at each server are not: a server whose units are all held makes its next item wait while the other server's items go ahead (spec 2 "Pool"), so the check-ups wait 978 s and the dressings 652 s around the clinic's 853 s, `recorded`.
- **Warehouse: whole periods.** A template with a `schedule` measures whole periods and samples on whole hours (`record_interval` dividing the `period`), with an even number of periods measured, so the two halves of the warm-up check (spec 2 "Statistic definitions", W210) cover alike parts of the day; with 7 days measured and the default `record_interval` the warehouse raised W210 on a steady periodic run.
  The pickers' utilization is `recorded`, not theory: spec 2 counts no busy time beyond the available capacity, so the part of a cart a picker finishes after the evening shift ends adds nothing, and 0.7694 lies below the offered 43.2 picker-hours over the 56 available, 0.7714 (−0.53 standard errors at seed 12345, but not an exact answer).
  The model is written fresh rather than extending `examples/warehouse.json`: picking by cart makes a batch, not an order, the picker's unit; the example's branch is not among the blocks above; and a schedule on its pickers would make the orders reaching a batch after them non-Poisson, so the batch wait would have no closed form.
- **Inventory: the (R, Q) policy.** With unit demand and at most one order outstanding (an order of 50 against a lead-time demand of Poisson mean 20: a second only if 50 customers come within one lead time, probability 1.2 × 10⁻⁸), the store of spec 2 "Store" is the textbook (R, Q) policy with backorders (spec 2 says why), so the stock position is uniform on R + 1 to R + Q and the net stock a lead time later is the position less the lead-time demand: stock-outs λT·(1/Q)Σ P(D ≥ y), mean stock (1/Q)Σ E[(y − D)⁺], waiting customers their difference from the mean net stock R + (Q + 1)/2 − λL (Zipkin 2000, section 6.2).
  At a reorder point of 30 stock-outs are rare and bunched, so 30 replications measure them poorly: 1.2 at seed 12345, 3.65 standard errors below the theory's 2.4414, while 400 replications at seed 777 give 2.505 plus or minus 0.296 (+0.42); the exercise's stock-out row is therefore `recorded`, its stock mean theory.

### Build mode

Build mode is a fixed form, not a conversation.
Step 1 asks "What do you want to find out?" with answers and the template each opens: how long will people or items wait (Coffee shop); where is the bottleneck (Three-machine line); how much does downtime cost (Machine breakdowns); how many staff or machines do I need (How many machines); how much stock should I hold (Inventory reorder point); what mix, plan or rota is best (Product mix, Transport plan, Staff rota or A day of deliveries by a second question).
Step 2 asks "Do you have data?": "Yes, import a file" or "No, I will estimate".
Build mode never requires a data file.
Both answers of step 2 lead to the project's "Your numbers" sheet (below; #599, M21c).

How the form works (AKS-124, owner to confirm):

| Step 1 answer | Second question ("Which of these?") | Template `id` |
| --- | --- | --- |
| How long will people or items wait? | | `coffee_shop` |
| Where is the bottleneck? | | `three_machine_line` |
| How much does downtime cost? | | `machine_breakdowns` |
| How many staff or machines do I need? | | `how_many_machines` |
| How much stock should I hold? | | `inventory_reorder_point` |
| What mix, plan or rota is best? | A product mix; A transport plan; A staff rota; A round of deliveries | `product_mix`; `transport_plan`; `staff_rota`; `delivery_day` |

- **One page, two steps.** Home's Build opens the form (spec 3 "Screens", Home).
  Step 1 is one choice among the six answers, each showing the title of the template it opens (from `GET /v1/templates`); the sixth asks the second question, one choice among its four.
  Step 2 asks "Do you have data?", one choice between "Yes, import a file" and "No, I will estimate", and the project's name, which starts as the chosen template's title and may be changed.
  Nothing is preselected.
  Continue is available once every question shown is answered and the name is not empty, and says what is missing otherwise; Back returns to Home.
  No other answer is offered: the seventh, "compare options", waits for this spec (`docs/design/flows.md` "Build mode").
- **Continue** creates the project with `POST /v1/projects` `{name, template}`, nothing else, and opens its "Your numbers"; "Yes, import a file" then asks for the file at once.
  A refusal is shown on the form as the service's issues, and the form keeps its answers.
  An answer that arrives after the form was left opens nothing (review of PR #55).
- **Your numbers** (#599, M21c; `docs/decisions/2026-12-27-the-numbers-a-template-asks-for.md`; spec 3 "Screens", Your numbers).
  It lists the template's `inputs` ("Template package"), each as its `label` with a field in the blank, showing the value the model holds, in the unit and form the side panel gives that place (a time with its unit, a whole number, a distribution by its mean), with its `help` beneath.
  A change is one model edit at the input's `place`, under the Canvas's Save rule: one undo step, the service's issue beside the field in the screen's words.
  A place that has come to use a parameter changes that parameter, a row of a plan is found by its id wherever it stands in its list, and a value that is no one number (a fitted distribution of two, a file's column) is said in words in the blank.
  Beside an input whose place takes a distribution, "Use my data" opens the Data screen with that setting chosen, and "Use it" there comes back; "Yes, import a file" at step 2 opens the first such input's at once, and the sheet says so where the template has none (a plan).
  Run starts the template's `experiment` under the Canvas's Run rule and Results follow as for any run.
  "Open the model" shows the Canvas; the sheet is offered there while the model holds every place the inputs name, and an input whose place is gone is listed as such, without a field.
  The sheet holds no state of its own: it reads the model and the template, and adds no route.
- **Templates not served.** An answer whose template `GET /v1/templates` does not list is shown unavailable, with the reason that its template is not installed; Home's Build is unavailable, with its reason, when none of the eight templates is listed.

### Finding rules

Thresholds are defaults, checked on the ten templates at M10 and kept (AKS-125, owner to confirm), and user-adjustable: `finding_thresholds` in `settings.json` (spec 3 "Service rules", Finding thresholds), read each time the summary makes findings; a value that cannot be used is W220 (spec 1) and its default is used (AKS-135, owner to confirm).

| Finding | Fires when | Wording pattern |
| --- | --- | --- |
| `bottleneck` | A server works the largest share of its available time in the model (ties: the longest mean wait) and that share is at least 0.85: `utilization.working`, its `utilization` without the time it is blocked (spec 2 "Statistic definitions"; #820); a failing or part-time server is so judged on the time it could work, and a run from before this was measured on its `utilization` | "{server} is the bottleneck: busy {utilization} of the time, with an average wait of {wait}." |
| `unstable` | The check behind W201 (one computation, not two) finds a server or pool overloaded with the values a scenario ran with, over one period of its shifts or arrival table, or that run when shorter; judged for each scenario that ran, never for the value as written when no scenario used it (#804); and the run agrees (#1022): a server passes on no more than it can serve, more items waited at the station than it has units (behind a server whose pace is not known, as one that shares its pool, learns or takes its times from data, it was also busy for at least 95% of the time it was available); a load of just its capacity is not above it, the sources with a `max_items` had not created them all by the end (one that has counts as a rate of 0), and the blocks connected with it ended the run with more items unfinished than it has units | "{server} cannot keep up. Work arrives faster than it can be done, so the queue will keep growing." |
| `lost_items` | In a `process` run, the items turned away (`discarded`) or that gave up waiting (`reneged`) are at least 5% of those created; judged for each scenario (#1022) | "{share} of the items were lost: turned away at {blocks} or gave up waiting at {blocks}. An average wait counts only the items that were served." |
| `unfinished` | The items inside at the end of a scenario of a `process` run (`model.wip.end`) are more than its servers had in service on average (each its units times `state.working`, rounded up) and its batches collect (their `size`), a unit that is a batch counted by the items in it and nothing said where a loop batches batches without end (#1061), and at least 5% of those there were: inside as the observed period began (`model.wip.start`) or created in it (#819); said to be growing when they grew by more than those two bounds, by the lower end of the interval of `model.wip.end` (one replication has none, so nothing is said of growth), and are above `model.wip.mean` by at least a quarter of the growth, and, in a model with a `schedule` or an `arrival_rate`, they grew by more than arrive in one period of it or `unstable` fires too, since a run may end while the day's queue is long | "{end} of the {there} items that arrived were still inside at the end of the run, and their number was still growing. Average waits and times then depend on how long the run is." or, not growing, "... run. The averages leave out the waits and times that they had not finished."; with a warm-up "items that were inside after the warm-up or arrived" |
| `below_zero` | A stock of a `system_dynamics` run is below zero at some step, by more than rounding, and is not marked `can_be_negative` (spec 5; #818); judged for each scenario | "{stock} falls below zero after {time} and goes as low as {lowest}. If that cannot happen, limit what flows out of it; if it can, set 'Can be negative' on it." ("is below zero from the start" when it begins there) |
| `idle_capacity` | A server's utilization (relative to available capacity) is below 0.30 and the server has no `schedule` | "{server} is idle {idle} of the time." |
| `pool_use` | A resource pool's utilization (relative to its available capacity, spec 2) is at least 0.85, the `bottleneck` threshold; or it is below 0.30, the `idle_capacity` threshold, and the pool has no `schedule`. Each pool is judged on its own, in each scenario (M8-5, M10-67; M19, #257) | "{pool} is busy {utilization} of the time: {servers} wait for its units." ("{server} waits" when one server uses the pool; #425) or "{pool} is idle {idle} of the time." |
| `not_enough_runs` | For each key metric (every metric named in an objective or constraint, every `<sink>.throughput` and `<sink>.cycle_time.mean`, and `<server>.wait.mean` for the server that works the largest share of its available time, as `bottleneck` measures it): the half-width exceeds 10% of the mean and the mean is at least 60 s (time metrics) or 1 per hour (throughput). One finding per run and scenario, listing the metrics. When two scenarios are compared, it also fires for a key metric whose paired-difference interval includes zero and has a half-width above 10% of the smaller mean | "The estimate of {metric in words} is still uncertain: {mean} plus or minus {half_width}. About {n_required} repeat runs would be needed for a 10% interval; {n} other measures are uncertain too." (the last clause where it lists more than one; #595) or "{scenario_a} and {scenario_b} cannot be told apart on {metric in words} yet." |
| `answer` | Every scenario of a simulation, and a plan that was solved or a routing run with a plan, when its template has words for its goal ("What a run answers" below; #595) | The template's words with the value, "Customers wait {value} on average."; else "An item spends {value} in the system on average." or "{Metric in words}: {value}." |
| `busiest` | No `bottleneck`, `unstable` or busy `pool_use` names a server or pool in the scenario, and the one with the largest share of its available time worked is at least at the `idle_capacity` threshold (#595) | "{name} is the busiest: busy {utilization} of the time."; "{name} is busy {utilization} of the time." where the model has no other |
| `sketch_preview` | The run is at `sketch` fidelity (spec 2 "Fidelity for process models"; #253), always, whatever its numbers; it comes first | "A sketch preview: {n} replications of the {requested} asked for, so these numbers are rough. Run at Standard fidelity for the answer." |
| `optimization_result` | An optimization finishes | "Best found: {settings}. {metric} improved from {before} to {after}." where {before} is the baseline candidate's confirmed objective, and {metric} is the objective's metric in words as Results names it, "the average wait at till" ("The average wait at till" to start a sentence; #419) |
| `no_answer` | The run has W212: its numbers depend on the length of its step (#1135). No other rule is then judged, since each would state those numbers | "The numbers depend on the length of the step, so this run gives no answer yet. Its warning says what to change." |

What a run answers (#595, M21c; `docs/decisions/2026-12-27-every-run-says-what-it-answers.md`, readings):

- **`answer`** comes after `sketch_preview` and before every other finding of its scenario.
  It states the model's key measure and its value: the `key_measure` of the template the model was made from (`meta.template`), in the template's words, when that template is installed, the run has a value for the metric and the model is still the template's but for its numbers: the same blocks, connections and transitions, with an availability the same capacity too, and for a plan the same sense of its goal and a value of 0 or more (a routing model may have any stops and vehicles, as long as some vehicle has a price); else the first objective's metric; else, for a `process` model, the average time in the system at the sink most items leave through; else the first metric of the summary that has a value.
  A stock "ends at {value}" and a population "ends with {value} {state}".
  A component goes by its label where it has one, here and in `busiest`.
- A search's `optimization_result` says what the run answers, so its scenarios have no `answer`; so does that of a plan or a routing run, unless its template has words for the goal.
  Then `answer` comes first and adds "No other plan within these limits does better, for the rules as entered." for an `optimal` plan and "It is not proven the best." for a `feasible` one and for every routing run.
  A search whose best setting is at an end of a parameter's range adds "{setting} is the highest allowed in this search ({min} to {max}), and a higher one may be better.", or "lowest" and "lower" (#1134).
  Its evidence has `at_end`: each such `parameter` with the `end` (`min` or `max`), the range tried and the bound to try `next`, in SI units (twice a whole number's highest, or the range again if that is more; the range again for another; half the lowest).
  A value that is no whole number is at the end from 1% of the range; a lowest whole number of 0 or 1, a lowest of 0 and a plain number's highest of 1 have nothing beyond, nor has an end that the model may not go past (a chance of 1.7, a time above another's highest); a trade-off front, which holds the ends by its nature, says nothing of them.
  Where `unstable` fires with the best setting, the finding is a warning, "The best setting tried, {settings}, is no answer: {stations} cannot keep up and its queue keeps growing, so the numbers depend on how long the run is.", then the end of the range as above, and its evidence has the stations as `cannot_keep_up`.
  It says nothing of the other settings tried, which may keep up and do worse by the objective; a trade-off front keeps its own text and adds that this one of its settings cannot keep up.
  Where no setting keeps every limit, it says what the search allowed: "The search allowed tills from 1 to 5."
- **`busiest`** reads a server by `utilization.working`, as `bottleneck` does, and a pool by its `utilization`; of a server and its pool that are equal it names the server, and stations that are equally busy it names all ("a and b are the busiest: each busy 50% of the time.").
  On the clinic template it names the nurses (0.80).
- **`not_enough_runs`** is a caveat: it is never a run's first finding and never the headline (spec 3 "The answer first").
  It names the metric whose half-width is the largest share of its mean, and `n_required` is that of all it lists.
- **`optimization_result` of a routing model** (#627) says "The best plan found visits N stops in M routes, at a cost of X. It is not proven the best.", or that no plan was found; its evidence has the stops, the routes used and the cost.
- An idle pool's `pool_use` has its idle share in `evidence` as `{pool}.idle`, a busy one's has not.
- Both rules and that key are additive on `/v1` and in `get_results`.

A plan's bounds (#597, M21c):

- Where the goal can be improved without limit, `optimization_result` says "The goal can be improved without limit: a bound or a limit is missing." and names the decisions that have no upper bound and those that have no lower bound, five of each at most and then how many more.
  Its evidence lists them all, as the model declares them, in `no_upper` and `no_lower`; a `binary` decision is never among them.
- Where a plan puts a decision that has no lower bound below 0, it adds "The plan puts chairs below 0: it has no lower bound.", with their number in `below_zero`: a file may leave the bound out by mistake.

A plan's scenarios (#835, M26a):

- After the plan's own `optimization_result` comes one for each scenario, its id in `scenario`: "In the scenario more, the best plan reaches a goal of 2,400, against 2,200 for the model as written. It changes chairs from 24 to 32 and tables from 14 to 12."
  More than five changed decisions are counted, and where none changes it says "Every decision stays the same."
  A decision has changed when it differs by more than the solver's noise and reads differently.
- Where either plan has others as good, it adds "Other plans are as good, so a decision may differ for that reason alone."
- A scenario without a plan is a `warning`: "In the scenario more, no plan keeps every limit."
- Its evidence has the `status`, the values `set`, the `objective`, the changed `variables` at their new values and their number, `changed`.

Why there is no plan (#826, M21c), from `why` of spec 2 "No plan":

- An infeasible plan's `optimization_result` begins "No plan keeps every limit.", and then names what cannot be kept, "These cannot all be kept: labour and order." or "The limit order cannot be kept within the bounds of x and y.", and the change that allows a plan, "The least change that allows a plan: lower order from 50 to 45.", five of each at most and then how many more; a new number is told whole, since it is there to be typed in.
  A whole-number plan gets the change alone, since no set of its limits is proven to be in conflict; a linear plan without a named set says "No small set of limits that rule each other out was found.", and "A change that allows a plan" stands where it is not proven the least.
  A whole-number decision whose bounds hold no whole number is named instead.
- An unbounded plan names what runs away: "The goal can be improved without limit: x can grow and y can fall without end together. A bound or a limit is missing."; without `why`, it names the decisions without a bound, as above.
- The evidence holds `why` whole, on `/v1` and in `get_results`.

n_required = n × (half_width / (0.1 × mean))², rounded up to the next 10.
Findings carry a `scenario` field.
Evidence values are in SI units as in `summary.json`; the text uses display units.
Test runs live in `tests/findings/fixtures/<rule>_fires.json` and `<rule>_silent.json`, each a finished run (the run folder's `model.json` and `summary.json`, made by `tests/findings/make_fixtures.py`); the coffee shop (till utilization 0.748, wait half-width 3.4% of the mean, since #86) is the silent model for `not_enough_runs` and `bottleneck`; the M1 three-machine line (weld utilization 0.901, wait half-width 13.3%) is the firing model for both.
M8 repeated the check on these two models, on their fixtures (AKS-117) and end to end through the service with the same values (AKS-135); M10 re-checked all thresholds on the ten templates and their exercises and kept them (below).

Checked at M8 (AKS-117), each example's own experiment at seed 12345: on the three-machine line (30 replications of 100 h after 20 h of warm-up) `bottleneck` fires for the weld station at 0.901, and `not_enough_runs` fires for its wait, 15.7 min plus or minus 2.09 min, a half-width of 13.3% of the mean (n_required 60).
On the coffee shop (30 replications of 200 h with 10 h of warm-up) neither fires: the till is at 0.749 and its wait is 4.46 min plus or minus 0.163 min, 3.7% of the mean (3.4% in M7's 210 h run).
Since #86 the coffee shop runs 210 h, 200 h measured: the till is at 0.748 and its wait is 4.46 min plus or minus 0.151 min, 3.4% of the mean; neither fires.
The prototype's check, not retained, gave 0.90 and 26%.

Checked at M10 (AKS-125, owner to confirm), every template and its exercise as the template test runs them (the experiment `template.json` names, 30 replications at seed 12345; an optimization template solved once), with the findings each run gives:

| Template | Template run | Exercise run |
| --- | --- | --- |
| Coffee shop | none (till 0.748; the widest key metric, the till's wait, 3.4%; 210 h since #86) | none (till 0.374; the wait, 14.6 s, below the 60 s floor) |
| Three-machine line | `bottleneck`: weld 0.901 | `bottleneck`: weld 0.899; `not_enough_runs`: cycle time 36.0 min plus or minus 5.98 min, 16.6% (n_required 90) |
| Machine breakdowns | none (machine 0.557 of the time it was available; widest 5.5%) | none (0.528; widest 3.5%) |
| Clinic patient flow | `idle_capacity`: treatment rooms 0.215 (exam rooms 0.319, silent; the nurses, 0.80, are a pool, which no rule judges) | the same, 0.215 |
| Warehouse pick and pack | none (pickers on a schedule, 0.769; packer 0.500; widest 3.3%) | none (pickers 0.674; packer 0.500; widest, the pickers' wait, 8.2%) |
| Inventory reorder point | `not_enough_runs`: the customers' cycle time, 30.8 min plus or minus 3.88 min, 12.6% (n_required 50) | none (the cycle time, 7.3 s, is below the floor) |
| Transport plan, product mix, staff rota | `optimization_result` only | `optimization_result` only |
| How many machines? | `optimization_result` (best 2 tills) | `optimization_result` (best 3 tills); `idle_capacity`: till 0.2495 |

Each threshold is kept.
**0.85:** `bottleneck` fires only for the line's weld station (0.899 to 0.901), the bottleneck the template is written to show; the busiest server elsewhere is at most 0.769, so any threshold from 0.77 to 0.89 gives the same findings.
**0.30:** `idle_capacity` fires for the clinic's treatment rooms, which the lesson shows idle because the nurses are the limit, and for the till of the "How many machines?" exercise, which the exercise's own limit (tills busy at least 20% of the time) allows; the next lowest server, the exam rooms at 0.319, is silent.
No threshold below 0.30 silences the till and keeps the treatment rooms other than one between 0.215 and 0.2495, which would be fitted to one run, and the till's finding is true.
**10%:** `not_enough_runs` fires on 2 of the 14 simulation runs, both where the cycle time has a long tail (rare stock-outs; blocking behind a buffer of 3), and is silent on the widest of the others (8.9%, the line's cycle time; 8.7%, the clinic's exam-room wait; 8.2%).
The floors (60 s, 1 per hour) are kept: they silence only means too small to act on (the inventory exercise's 7.3 s cycle time, plus or minus 68%; the coffee shop exercise's 14.6 s wait).
The re-check changed two wordings, written into the readings below: a server with `queue_capacity` 0 and the zero values of an optimization.

Each finding is one object; the three-machine line's, evidence rounded here:

```json
{"rule": "bottleneck", "severity": "info", "component": "weld", "scenario": "default",
 "text": "weld is the bottleneck: busy 90% of the time, with an average wait of 15.7 min.",
 "evidence": {"weld.utilization": 0.901, "weld.wait.mean": 941.5}}
```

How the rules read this table (AKS-117, research note `docs/research/spec-4-findings-wording.md`; each a proposed default, owner to confirm):

- **Input and output.** `ithax.findings.find(summary, model, thresholds, key_measure)` reads a finished run's `summary.json`, the model that ran and its template's key measure, and computes nothing from the replications: every number is the summary's.
  It is a pure function (no run, file, network, solver, model or random number).
  Findings come in a fixed order (`no_answer` comes alone): `sketch_preview`, `optimization_result` (after a plan's `answer`), `answer` for each scenario, `unstable`, `lost_items`, `below_zero` and `unfinished` for each scenario, then for each scenario in the summary's order `bottleneck`, `idle_capacity` (servers in model order), `pool_use` (pools in model order), `busiest` and `not_enough_runs`, then the scenario pairs.
  `severity` is `info` for `answer`, `busiest`, `bottleneck`, `idle_capacity` and a found optimum, `warning` for `unstable`, `lost_items`, `below_zero`, `not_enough_runs` and an optimization without one; `pool_use` is `info`, and `unfinished` is `warning` when it says that the number was growing, else `info`.
  `component` and `scenario` are `null` when a finding is not about one.
- **Thresholds** are an input with the defaults above: the two utilizations from 0 to 1, the share above 0 and at most 1, the floors (60 s, 1 per hour) at least 0.
  The service takes them from `settings.json` and refuses a value outside these ranges there, as W220, before the rules see it (AKS-135).
- **`bottleneck`** is judged in each scenario, among servers; ties by the longest mean wait, an undefined wait counting as the shortest, then the first in the model.
  For a server whose capacity a `schedule` (on it or on its pool) or a `failure` changes, the text says "busy {utilization} of the time it was available"; with no measured wait it ends after "of the time".
  It fires alongside `unstable` for an unstable server.
  A server with `queue_capacity` 0 has no queue of its own: its items wait in the block before it, such as a `queue`, and its own wait is 0 s, so its text ends after "of the time", as when no wait is measured, and the evidence still holds its wait (AKS-125, owner to confirm; the three-machine-line template said "with an average wait of 0 s").
- **`unstable`** is judged in each scenario by the check behind spec 1's W201, given the values that `summary.json` says the scenario set (for a search, the best candidate's) and the `length` it gives, with the check's `path` and `message` as evidence (#804).
  A W201 among the summary's `warnings` is about the model file, in the first case that fails, and gives no finding by itself: the value as written may have run in no scenario.
  The check is made before a run and knows neither that items stop coming (`max_items`) nor that a job is finished after its shift, so the run has to agree: the items created, less those that reached a sink and those lost, in the mean repeat run, are more than the units of the station with the values that ran.
  With a `batch`, `unbatch` or `assemble` in the model the two counts cannot be compared, and a run of an older version with losses gives no `length`: there the check decides alone.
- **`lost_items`** gives no finding in a model with a `batch`, `unbatch` or `assemble`, for the same reason.
  `component` is the block, when one lost them all.
  The 5% is no setting.
- **`idle_capacity`** is judged among servers; "no `schedule`" means none, and no `opening_hours`, on the server or on the pool it names.
  A server with a `failure` is judged and is "idle {idle} of the time it was available".
- **`pool_use`** (M19, #257) reuses the two utilization thresholds, so `finding_thresholds` keeps its five keys.
  `{servers}` are the servers whose `pool` names it, in model order (a pool no server names ends after "of the time"); a pool a `schedule` changes is "busy {utilization} of the time it was available" and is not judged idle, as `idle_capacity` treats a scheduled server; a pool with `absenteeism` and no schedule has the same words, busy or idle, and is judged for both, since its utilization is over the units that came (#782).
  `bottleneck`, `idle_capacity` and the key metrics still judge servers only.
  On the clinic template the nurses (0.80) are silent: `tests/findings/fixtures/pool_use_silent.json`; with patients every 4.5 min they are at 0.889 and it fires: `pool_use_fires.json`.
- **`not_enough_runs`.** Key metrics are taken in the order the table names them, each once, the busiest server as `bottleneck` picks it.
  The floor is 60 s for a time and 1 per hour for a rate, at or above; a key metric in another unit (a utilization in a constraint) is judged when its mean is not zero.
  `{metric}`, `{mean}` and `{half_width}` are those of the listed metric whose half-width is the largest share of its mean, `{n_required}` the largest of the listed metrics', and the interval named is the threshold's ("10%").
  n_required is computed exactly from the decimals `summary.json` writes.
  For two scenarios (each entry of `differences`), the key metrics of both; the smaller of the two means must pass the floor; the finding's `scenario` is the later scenario.
  Common random numbers separate even close scenarios on the examples (two service means 0.7% apart, each wait plus or minus 26%, are separated), so the pair form fires only when the scenarios' random numbers decouple.
- **`optimization_result`.** Of a mathematical optimization with a plan, the evidence has `goal`, what the plan is the best at in words ("the most 45 chairs + 80 tables", "the least total of cost times ship"; "the most of the objective in the model" for one of more than four parts or a nonlinear one; #593).
  For a Pareto search (#350, spec 2 "Several objectives: a Pareto search"), the runner-up sentence is replaced by " The trade-off front holds {n} settings that no other setting tried beats in every objective: {settings, at most 10, the last as '{k} others'}; this one is its best in {metric}. {front_basis}", and the evidence adds `front`, each point's set.
  For a search: "improved" when the best beats the baseline in the sense of the objective the experiment's `search` names (review of PR #42: two objectives may share a metric), otherwise "went from"; "Best found: the starting values, {settings}. No setting tried improved {metric}, which is {before}." when the baseline is the best; "Best found: {settings}. The starting values break a limit; {metric} went from {before} to {after}." when the baseline is infeasible; "No setting tried keeps every limit. With the starting values, {settings}, {metric} is {before}." when the search is infeasible.
  Where the starting values break a limit, the text then names each one broken, with its value and what was reached (#824): "The busy share at till must be at least 35%, and the starting values gave 30%."
  ("just under that" or "just over that" where both read the same, "no value" where the metric has none).
  Where a setting that breaks a limit gave a better value of a search's one objective than the best found, by more than both half-widths together, the text names the best of these, and each limit it breaks: "A better value of {metric}, {value}, came from {settings}, which breaks a limit: the busy share at till must be at least 35%, and there it was 14.9%."
  In a run with a search for each scenario, {settings} of a best that is not the baseline ends with the baseline's: "tills = 2, from the option's tills = 3".
  The sentences on the next best setting then say "setting that keeps the limits" for "setting tried", and so does "No setting tried that keeps the limits improved {metric}".
  When another confirmed feasible candidate exists, the text adds "It is clearly better than the next best setting tried." or "The next best setting tried cannot be told apart from it yet."
  (spec 2: the result states whether the best is separated).
  For a search whose `method` is `optuna`, or `pymoo` for several objectives (#401), which samples settings and proves nothing of those untried, the text ends with "It is the best of {tried} settings tried, not a proven optimum.", or, when the search is infeasible, "{tried} settings were tried, not every one."
  (#85, M5-23); an exhaustive search ran every setting and adds neither.
  For a mathematical optimization, which has no starting point, the text's first sentence states the goal's value and the status and names no id: "The best plan reaches a goal of {objective}; no other plan within these limits does better, for the rules as entered.", or for a `feasible` answer (#347) "The plan found reaches a goal of {objective}, not proven the best.", or, with a gap above 50%, "Good plan found, not proven: it reaches a goal of {objective}."
  (#596) A plan with several goals has its result for the first one alone, so it says "The best plan for the first goal alone reaches a goal of {objective}; the trade-off shows what the other goals cost.", and its `answer` adds "It is the best for the first goal alone."
  (#596) A plan of at most five decisions then gives each its value, "It sets chairs to 24 and tables to 14."
  (#595), and "{t} of {m} limits are fully used."
  For a larger one come the counts, "{k} of {n} decisions are not at 0, and {t} of {m} limits are fully used.", without the part a model has none of (#693; it replaces the lists of #82 and AKS-125, `docs/decisions/2026-12-25-a-plans-headline-and-numbers.md`).
  The names and values are in the evidence, which holds every value as the run stored it.
  A `feasible` answer adds "The solve stopped at its limit; the best possible goal may be better than this one by up to {gap}%."
  (the gap to three significant figures, taken exactly, so a gap beyond the largest float once made a percentage is still written in full (review of PR #375); when it is not known, "The solve stopped at its limit; how much better the best possible plan is, is not known."), with `gap` in its evidence.
  With a gap above 50% its number says nothing of the plan, so the sentence is "The solve stopped at its limit, too early to say how near the best plan is."
  (#596) Without a plan the text is "No plan keeps every limit." or that the goal can be improved without limit, with the reasons ("Why there is no plan", #826).
  When the summary's `warnings` hold W211 (spec 2, alternate optima; #176, owner option B), an optimal plan's text adds "Other plans reach the same goal; this is one of them." and its evidence `alternate`: true; the staff rota's does.
- **Display units.** Times in the largest Phase 1 unit they reach and rates per hour, or per day in a run longer than a day (#593) or of one observed day of a load that comes and goes (#1141), to three significant figures, a half-width in its mean's unit, the averages of one metric in a run in one unit, as Results shows them (spec 3 "Results"; #593); utilizations as percentages (whole in `bottleneck` and `idle_capacity`).
  A mathematical optimization's numbers have three decimals, or six significant figures where that is more, and at most 15, so that a goal can be checked against a published optimum or a ledger (1040444.375 is "1,040,444.375"; #693).
  A decision reads as 0, in text and in the counts, when it is a solver's noise beside the plan's other decisions, and a dual beside its other duals: at most 10⁻⁹ of the largest, but never less than 10⁻¹¹ nor more than 10⁻⁶, so that a real decision of 10⁻⁷ is not lost, nor one of 0.5 beside one of 10⁹ (`ithax.model.zero`).
  The goal reads as 0 only when it is, since the engine has cleaned it beside its own terms (spec 2 "Values"), or, up to 10⁻¹¹, when every decision reads as 0.
  A fully used limit's room left is 0 by spec 2's own tolerance, 10⁻⁶ ("Slack and tight").
  What the run stored is not changed.

### MCP tools

Each tool calls the spec 3 API and returns its response ("Results" below names the two exceptions).
Inputs and outputs are JSON.

| Tool | Input | Output | Calls |
| --- | --- | --- | --- |
| `list_templates` | none | Array of `template.json`, each with at least `{id, title, summary}` and its model's `domain` (#537) | `GET /v1/templates` |
| `get_schema` | optional `component_type` | The JSON Schema, or one component type's settings, ports and description, with how an expression is written for a type that has one | `GET /v1/schema` or `GET /v1/schema/components/{type}` |
| `list_projects` | none | Array of `{id, name, created, layout_version, model_revision, path, available, opened, template, lesson_step, edited, problem}`, as spec 3 lists projects; `id` is the `project_id` the other tools take | `GET /v1/projects` |
| `create_model` | `name`, optional `template_id`, optional `domain` | The new project, as `list_projects` lists it; its `id` is the `project_id` the other tools take | `POST /v1/projects` |
| `rename_project` | `project_id`, `name` | The project, as `list_projects` lists it; only its name changes | `PATCH /v1/projects/{pid}` |
| `remove_project` | `project_id` | `{id, path}`; the folder and its files are kept | `POST /v1/projects/{pid}/remove` |
| `get_model` | `project_id` | `{model, revision}`: the model file and its revision | `GET /v1/projects/{pid}/model` |
| `edit_model` | `project_id`, `edits` as in spec 3, optional `base_revision` | `{model, revision, issues}`; E181 is returned as data | `POST /v1/projects/{pid}/model/edits` |
| `validate_model` | `project_id` | `{revision, issues}` | `POST /v1/projects/{pid}/validate` |
| `run_model` | `project_id`, optional `experiment_id` (required for a model that has experiments, absent for one solved once, as an optimization model, or a chain, as spec 3 defines), optional `target` (local or remote, replacing the model's run.target for this run; M22) | `{run_id}` | `POST /v1/projects/{pid}/runs` |
| `get_run_status` | `run_id` | The run as spec 3 shows it, without its `host`: `{run_id, project_id, experiment_id, engine, target, state, fraction, message, created, started, ended, replicating, partial, size, error, chain, time_limit_s, note}`, `note` being what the user wrote about it (#1144), `replicating` saying when its replications ran and how many can run at once and at most (#739, #821), `partial` how many replications a stopped run had finished and keeps the results of (#813), `size` how many scenarios and replications it has (#592), `chain` listing a chain run's members (#444), `time_limit_s` the time limit of a run that has not ended (#799) | `GET /v1/runs/{rid}` |
| `get_results` | `run_id`, optional `tables` | `{summary, findings, issues, model_changed, made_by, tables}`: `summary`, `findings`, `issues`, `model_changed` and `made_by` as `GET .../summary` gives them, and `tables` an object mapping each requested table name to its rows | `GET /v1/runs/{rid}/summary` plus one `GET /v1/runs/{rid}/tables/{name}?format=json` per requested table |
| `list_engines` | none | Installed adapters and capabilities | `GET /v1/engines` |
| `list_calculators` | none | Array of `{kind, title, summary, domain, inputs, citation, example, rows}`; `inputs` is the JSON Schema `calculate` takes for that kind, `rows` as in spec 3 | `GET /v1/calculators` |
| `calculate` | `kind`, `inputs` | `{kind, answer, citation, issues}`; `answer` is `null` when the inputs cannot be answered, and the result is then marked as an error | `POST /v1/calculators/{kind}` |

Behaviour an assistant can rely on:

- **Errors are data.** A failed edit returns the issues with codes and hints; it does not raise a protocol error.
  The assistant reads them and corrects the model.
- **Edits are rejected only when they cannot be applied.** An edit is rejected only when it cannot be applied: unknown or duplicate component id, unknown type, unknown parameter or experiment, a `path` whose parent does not exist.
  Rejections are issue objects with code E180 and `path` `/edits/<n>`; the batch is then not applied.
  A batch that applies is saved even if validation then reports errors; the response carries the model, its revision and the issues (spec 3).
- **A template's inputs** (#599) are listed by `list_templates` and set with `edit_model`: each `place` with its value is an edit.
- **Runs are asynchronous.** `run_model` returns at once; the assistant polls `get_run_status`.
- **Tool descriptions teach the format.** Each tool's description includes one worked example, since the assistant sees nothing else.

How the server runs and answers (AKS-115, owner to confirm; research notes `docs/research/spec-4-mcp.md` and `docs/research/spec-4-assistant-tool-design.md`):

- **Program and transport.** `python -m ithax.mcp` serves MCP over stdio, the transport desktop assistants use to start a local server, built on the official Python SDK (`mcp` 2.3.0 or later); it answers clients of both protocol eras that SDK speaks, the `initialize` handshake (2024-11-05 to 2025-11-25) and 2026-07-28.
  `--config-dir` and `--data-dir` name the service's folders as for `python -m ithax.service` (spec 3 "Discovery"), default the same per-user folders, and are passed to the service when the MCP server starts it.
- **One way in.** Every tool call is one or more requests to the `/v1` API, never a private channel: to `127.0.0.1` without any proxy, with `Authorization: Bearer` and the token of `service.json`, and `X-Client: mcp`.
  Every response body is read with the service's strict JSON reader.
- **Starting the service.** The port and token come from `service.json` in the configuration folder.
  The first service it finds of another build of Ithax is replaced when it is idle, and named with E193 when it is busy, which a window of the app used within the service's idle limit keeps it (spec 3 "One service per user"; #815).
  When the file is missing or its service does not answer the spec 3 probe, the MCP server starts `python -m ithax.service` with the same folders, detached from itself so that the service and its runs outlive it (spec 3 "Lifetime", which has an exception on Windows), with its input and output discarded, and waits up to 30 seconds for `service.json` to name a service that answers the probe; the service's own lock settles two starts at once (spec 3 "One service per user").
  A request refused at connection, or answered 401 (a service restarted since, with a new token), is sent once more after finding or starting the service again; a request that may have reached a route is never sent twice.
- **Results.** A tool's result is the response body as JSON text, and the same object as `structuredContent` when it is a JSON object (the list endpoints return arrays).
  There are two exceptions.
  `get_run_status` leaves out the run's `host`, which is this machine's host name or the remote host's SSH destination: an assistant needs neither, and no tool returns them; the E172 of a remote host that fails its check does not name it either (`docs/decisions/2026-12-24-a-run-s-start-is-timed-apart.md`, a reading).
  The other is `get_results` for a mathematical optimization with more than 50 variables or 50 constraints (#82, owner option A on #181).
  Its `summary` holds the first 50 `variables`, and the first 50 `constraints` and `duals`, in the model's order.
  It adds `cut_short`: `{variables?: {shown, total}, constraints?: {shown, total}, note}`, where the note says `GET .../summary` and the project's export hold every value.
  The `optimization_result` finding's evidence holds the first 50 `tight` constraints and, of more than 50 `variables`, the first 50 that are not at 0, since its text names none (#693), with `cut_short` giving their totals and, for the variables, `not_at_zero`, how many are not at 0.
  A routing result of more than 50 stops (#627) keeps every route with the order of its stops, without the times at each and without `places`; `cut_short` says so.
  `summary.json` and `GET .../summary` stay complete.
  A response with a status of 400 or above is a result marked `isError` holding the service's body unchanged (`{error: {code, message}, issues, ...}`, spec 3 "Status codes and errors").
  `edit_model`'s result is also marked `isError` when the batch was saved but its `issues` include an error, since that model cannot run as saved; the body is the same `{model, revision, issues}` (#98, Reviewer B finding 8).
  A warning alone does not mark it.
- **Inputs.** Each tool declares its inputs as this table names them, with no others allowed.
  An input that is missing, unknown or of the wrong kind (text must be valid Unicode, as spec 3 requires of a request's text) gives a result marked `isError` holding `{error: {code: "E184", message}, issues}`, one E184 issue per problem with `path` `/<input>`, and no request is sent.
  Path inputs are percent-encoded as one path segment.
  Only a tool name the server does not have is a protocol error, as the MCP specification lists unknown tools.
  `edits` is declared as an array of the edit kinds of spec 3.
  Each kind is its own object in a `oneOf`, with `edit` as a constant and its fields typed, the required ones required and no others allowed.
  The schema is made from the table the service checks edits against (#98).
  The kinds (AKS-134, owner to confirm): `name`, `template_id`, `domain`, `project_id`, `experiment_id`, `run_id` and `component_type` are text; `base_revision` is a whole number (a JSON integer, not `true` or `3.5`); `tables` is an array of text; `edits` is an array whose numbers are all finite and which nests at most 100 levels deep, since a request body cannot hold `NaN` or an infinity and no model needs deeper nesting.
  Whatever else an input must be (a known `domain`, edits of the right shape, a revision that is current) is the service's to check, and its refusal is the result.
- **Requests made** (AKS-134, owner to confirm).
  `create_model` sends `{name, template?, domain?}` (`template_id` as `template`) and no `path`, so a new project's folder is under the user data folder (spec 3); `edit_model` sends `{edits, base_revision?}`; `run_model` sends `experiment_id` and `target` when given, so a run uses the file's `run.target` unless `target` names another (M22, #435: an assistant can choose the remote target; an unavailable or unconfigured target is refused with E172, 422, as for any client).
  `get_results` asks for the summary first, then each requested table once, in the order first named, and returns the first answer with a status of 400 or above unchanged, as any tool returns a refusal (409 with E188 for a run that is not `done` and has no `partial`, 404 with E185 for an unknown table); otherwise it returns the summary's answer with `tables` added.
  No tool repeats a request that may have reached a route, so a write is never applied twice.
- **No service.** When the service cannot be started, does not answer, or sends an answer the strict reader refuses, the result is marked `isError` and holds `{error: {code: "E193", message}, issues}` with one E193 issue (spec 1).
- **What the first real-assistant trial changed** (AKS-116, owner to confirm; transcript and findings in `docs/research/spec-4-mcp-trial-2026-11-08.md`).
  An experiment's `length` is the whole run, its warm-up included, so results are measured over `length` minus `warmup` (spec 1 "Experiments": `warmup` is less than `length`; spec 2 "Statistic definitions": the observed period starts at the end of warm-up).
  The assistant read "200 hours after a 10-hour warm-up" as `length` 200 h, which measures 190 h, and found the slip only from the arrival count, after a first run.
  `create_model`'s and `edit_model`'s descriptions now say that `length` includes the warm-up, with the arithmetic (200 h measured after a 10 h warm-up is `length` 210 h and `warmup` 10 h).
  `edit_model`'s description also says its `issues` are the model checks made when the model is loaded, and that `validate_model` adds the engine's own check, which the assistant skipped (spec 3: a write's issues are loading's).
  Every description stays within 4,096 characters, the limit on a tool description the trial's Claude Code CLI ran with (`CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` 4096), since the worked example comes last and a cut would lose it; `edit_model`'s is the longest, 4,014 since #98.
  No tool name or input changed.
- **What the M10 trials changed** (AKS-125, owner to confirm; transcripts in `docs/research/mcp/`).
  The same assistant built and ran each template's problem from a text description, against a service serving no templates, so each model was built, not copied.
  For "How many machines?" it could not find how a setting uses a parameter: it wrote `"$tills"`, `{"param": "tills"}`, `"${tills}"`, `"@tills"` and `{"parameter": "tills"}` for the till's capacity, each refused with E123, then ran the five till counts one by one by hand.
  No description named spec 1's `{"$param": "<id>"}`.
  `edit_model`'s description now says a setting uses a parameter as `{"$param": "<id>"}` beside `set_parameter`, and `get_schema`'s that any number or time setting may be one, which scenarios and a search change; `edit_model`'s description is now 3,982 characters, within the 4,096.
  No tool name or input changed.
- **Templates** (AKS-122, owner to confirm).
  With templates installed, `list_templates`'s description no longer says an empty array is normal: it says the array lists every installed template's `template.json` (none is a normal answer only where no template is installed) and its example is the coffee shop's entry.
  `create_model`'s says a `template_id` copies that template's model, named after the project, and that `domain` may be left out with a template, since the template's model sets it; a `domain` that differs from it is refused (E184).
  No tool name or input changed.

### Limits

- The MCP server itself allows at most two unfinished runs per project that it started, tracked in memory; a third request returns an error object.
  How it is checked (AKS-134, owner to confirm): the MCP server keeps, for each `project_id` given to `run_model`, the `run_id` of every run it started for it (a `202` answer), from its own start; runs started by the interface, a script or another MCP server do not count.
  At each `run_model` it asks the service for each of them (`GET /v1/runs/{rid}`): a run is unfinished while the service says `queued` or `running`; a run the service no longer finds (404) is forgotten, and any other refusal, or no service (E193), is the result and no run is started.
  With two unfinished, the result is marked `isError` and holds `{error: {code: "E194", message}, issues, run_ids}`: one E194 issue at `/project_id` (spec 1) and the ids of the unfinished runs, which `get_run_status` follows; nothing is sent to the service.
  The check and the start are made one at a time, so two calls at once cannot both pass it.
- Default run limits: 10 minutes and half of system memory, adjustable in settings.
  These are the service's `run_time_limit_s` and `run_memory_limit_bytes` (spec 3 "Service rules", Run queue), which bound every run whichever client starts it; a run beyond them fails with E192 (spec 1).
  The MCP server sets no limit of its own (AKS-134).
- The MCP server reads and writes only inside project folders.
  How it is met (AKS-134, owner to confirm): no tool reads or writes a file at all; every tool is requests to the service, which reads and writes the project's folder (spec 3 "Project folder") and its own files.
  The MCP server's one file read is `service.json` in the configuration folder, to find the service (spec 3 "Discovery"); that is discovery, not a tool's read, and it writes no file.
  `create_model` takes no `path`, and `POST /v1/projects/open`, which registers a folder named by its path, is not a tool (spec 3).
  `tests/mcp/test_mcp_confinement.py` runs `python -m ithax.mcp` as its own process with an audit hook (`sys.addaudithook`) recording every file the process opens, lists, creates, renames or removes while each of the fifteen tools is called, and finds only the interpreter reading its own modules, the null device opened read-only (the SDK's stdio transport points standard input at it while it serves the protocol on a private copy), and `service.json`.
- No data import tool (AKS-134).
  An assistant has no file to send, so the MCP server has no tool for the data endpoints (data import through the assistant is planned for M28, #119; owner decision D15, 2026-11-13); data files are imported through the interface or `POST /v1/projects/{pid}/data`, within spec 3's limits (a request of at most 64 MiB plus 64 KiB, a file of at most 64 MiB, an `.xlsx` of at most 512 MiB unpacked, at most 1,048,576 records and 10,000,000 cells; E189 beyond them).
  A model written through `edit_model` may name an imported file in an `empirical` `data` reference.

### Assistant acceptance case

The fixed description lives in `tests/mcp/coffee_shop_description.txt`:

> Customers arrive at a coffee shop about every 2 minutes at random.
> One till serves them; serving takes about 1.5 minutes on average, also at random.
> Simulate 200 hours after a 10-hour warm-up, 30 times, and tell me the average wait and how busy the till is.

Pass criteria, independent of ids: the project validates with zero errors; the run reaches `done`; the server's `wait.mean` is within 3 standard errors of 270 s and its `utilization` within 3 standard errors of 0.75 (the spec 2 pass rule; the standard error is the half-width divided by the t quantile the summary used).

- **Level 1.** `tests/mcp/test_coffee_shop_scripted.py` drives the MCP server with a scripted client that sets `seed` 12345, in CI.
  The client sets `length` 210 h and `warmup` 10 h: `length` includes the warm-up (spec 1), so 200 h are measured after it, as the description asks (AKS-116, owner to confirm).
- **Level 2.** A real assistant, named with its model, completes the case within three attempts; its run may use any seed.
  The transcript is saved as `docs/research/spec-4-mcp-trial-<date>.md`; tool changes it caused are logged in a decision record under `docs/decisions/`.

### Connecting an assistant

Planned for M28 (`docs/decisions/2026-12-17-ux-redesigns.md`).
The interface tells the user in several places to make a change "with an assistant", and nothing in the app says how.
Help gains the page "Connect an assistant" (spec 3 "Screens", item 8):

- what an assistant can do here, in three sentences: it builds, changes and runs models through the same checks, and its changes to an open model are shown for review;
- the command that starts the MCP server, `ithax-mcp`, with its full path on this installation, and the configuration to copy for the common desktop assistants, each a text block with a Copy button; nothing is installed or written for the user;
- the project folder the open project lives in;
- a line that says when a client other than the interface last made a request to the service ("An assistant last connected today at 14:02"), read from the `X-Client` of the requests the service has seen since it started, or "No assistant has connected since the app started"; the service gives it on a route added with the page (additive).

Every sentence of the interface that says "with an assistant" links to the page: the Table view's note on an indexed plan, the outline of a domain the Canvas cannot draw.

## Research before building

Complete these and record the findings, with sources, in a short note in the repository before writing code.
If a finding contradicts this spec, update the spec first.

- **M7 · MCP.** Current protocol version, the official Python server library, and how desktop assistants connect to local servers.
- **M7 · Assistant tool design.** What the published simulation-automation systems found about tool granularity, validation loops and error messages.
- **M10 · Teaching practice.** How simulation and operations research are taught, and which worked examples recur across textbooks.
- **M10 · Template sources.** Example problems that may be reused freely, with their expected answers.
- **M8 · Findings wording.** How commercial tools phrase bottleneck and stability findings for non-experts.

## Acceptance tests

| Test | Milestone | Checked by | Evidence |
| --- | --- | --- | --- |
| Every template reproduces its expected values, with at least one `theory` or `benchmark` source | M10 | agent | `tests/templates/test_templates.py` (marker `template`): all ten templates (three AKS-122, three AKS-139, the AKS-123 transport plan and the three AKS-140 optimization templates) and their exercises, with the findings each run gives at the default thresholds (AKS-125); that the interface opens the three AKS-140 templates, `ui/e2e/templates.spec.ts` |
| A first-time user completes one Learn walkthrough without outside help: agents in student and business-analyst roles as a gate in every phase, plus one or two people at v0.1.0 (owner decisions C1 and C2, 2026-11-13; check 2 of `docs/release/v0.1.0-owner-checks.md`) | M10; every phase | agent; owner for the people at v0.1.0 | The walkthrough runs end to end in `ui/e2e/learn.spec.ts` (AKS-124: the coffee shop by pointer, the product mix from the keyboard); the outside tester is the owner's |
| Each finding rule fires on its `_fires` fixture and is silent on its `_silent` fixture | M8 | agent | `tests/findings`; end to end through the service, `tests/service/test_summary_findings.py` (AKS-135) |
| A Build-mode user without data reaches a completed run changing only parameters | M9/M10 | agent via the end-to-end test | `ui/e2e/build.spec.ts`, "a Build-mode user without data reaches a completed run changing only the numbers asked for" (AKS-124): the form's first answer and "No, I will estimate" make the coffee shop, "Your numbers" is where all three numbers are changed (the saved model equals the template's except `meta` and those three), the run is done and Results shown, and the service's request log holds only documented `/v1` routes, none refused (`tests/service/request_log.py`). At M9, `ui/e2e/pointer-only.spec.ts` reached a completed run of the coffee shop by pointer, without data, from a new project (spec 3 acceptance, AKS-121) |
| Every template's package holds `key_measure`, `inputs` and `next`; each input's place is in its model; the template test still reproduces every expected value | M21c | agent; `tests/templates/test_template_package.py` and `tests/templates/test_templates.py` | `test_each_template_json_rule`, `test_a_template_s_own_model_has_its_words`; `test_the_template_reproduces_its_expected_values` |
| Each lesson has the learner run the starting model before the exercise, and Results of the exercise show the key measure before and after | M21c | agent; `tests/templates/test_lesson.py` and `ui/e2e/learn.spec.ts` | the lessons of `learn.spec.ts`, which run the starting model first; `ui/src/learn/walkthrough.test.tsx`, "has the learner run the model as it is before the exercise (issue 598)" and "shows the key measure before and after, from the two runs (issue 598)" |
| Every fixture run says first what it answers: by `answer`, or a search's or a plan's by `optimization_result`; `busiest` names the clinic's nurses and is silent where `bottleneck` fires; no run's first finding is `not_enough_runs` (#595) | M21c | agent; `tests/findings/test_answer.py` and `tests/findings/test_rules.py` over the fixtures in `tests/findings/fixtures/` | `test_every_run_says_what_it_answers_first`, `test_the_clinic_s_nurses_are_named_the_busiest`, `test_busiest_keeps_to_its_thresholds_and_gives_way_to_a_stronger_rule` |
| The scripted MCP case passes | M7 | agent | `tests/mcp/test_coffee_shop_scripted.py` |
| A real-assistant transcript meets the acceptance case | M7 | owner, or agent if an MCP-capable assistant is available | `docs/research/spec-4-mcp-trial-<date>.md`; met by the agent in `docs/research/spec-4-mcp-trial-2026-11-08.md` |
| A trial with an assistant other than the previous phase's meets the acceptance case, after MCP hardening (C6) | The last or second-to-last milestone of every phase | owner, or agent if a different MCP-capable assistant is available | A transcript under `docs/research/mcp/`, named for the assistant and date; for Phase 1, check 6 of `docs/release/v0.1.0-owner-checks.md` |
| No MCP tool reads or writes outside the project folder | M7 | agent | `tests/mcp/test_mcp_confinement.py` |

## Changes in this version

2026-12-28, version 1.30, M21b closed (#1130):

- 2026-12-28, "Tools": `edit_model` takes `rename_parameter`, an edit kind of spec 3 (#508).

2026-12-28, version 1.29, M21c closed (#1107):

- 2026-12-27, plans without a bound (#597, M21c): "Finding rules": `optimization_result` names the decisions that have no upper or no lower bound where the goal can be improved without limit, and those that a plan puts below 0 without a lower bound.
- 2026-12-27, what a lesson leads to (#598, M21c; `docs/decisions/2026-12-27-what-a-lesson-leads-to.md`): "Learn and Build modes": "The setting a step is about" and "What next" are built; "Template package": `next` and a step's `Setting` line are read and checked, and `minutes` follows a rule.
- 2026-12-27, a lesson is run, not only read (#598, M21c): "Learn and Build modes": "Run it" and "Before and after" are built, with what they do when a run ends without an answer, what the card and Results say of a first run whose model is not the lesson's own, and when that run is offered again.
- 2026-12-27, "Your numbers" (#599, M21c; `docs/decisions/2026-12-27-the-numbers-a-template-asks-for.md`): "Build mode": both answers of step 2 lead to the sheet, which is built, with what it does with a parameter, a moved row and a value that is no one number.
- 2026-12-27, the numbers a template asks for (#599, M21c; `docs/decisions/2026-12-27-the-numbers-a-template-asks-for.md`): "Template package": `inputs` is built, two to six of them, and an input names a parameter where its setting uses one; "MCP tools": an assistant lists them with `list_templates` and sets them with `edit_model`.
- 2026-12-27, opening hours (#823, M21c): "Finding rules" reads `opening_hours` as a schedule in `idle_capacity`.
- 2026-12-27, a search names its limits (#824, M21c; AJRN-3 of the adversarial council): `optimization_result` of a search names each limit that the starting values break, and the limit that kept a better setting from being the answer, with its value and what was reached.
- 2026-12-27, open and export a project's zip (#825, M21c): "Learn and Build modes" names "Open a project" by its new name.
- 2026-12-27, why there is no plan (#826, M21c; `docs/decisions/2026-12-27-why-there-is-no-plan.md`, a reading): "Finding rules" has "Why there is no plan"; the text of an infeasible plan begins "No plan keeps every limit.".

2026-12-27, version 1.28, M33 closed (#627):

- 2026-12-27, a small plan in words (#595, M21c): `optimization_result` gives the value of every decision of a plan with five or fewer, in place of the count of those not at 0.
- 2026-12-27, what a run answers (#595, M21c; `docs/decisions/2026-12-27-every-run-says-what-it-answers.md`, readings): "Finding rules" gains the rules `answer` and `busiest`, and `not_enough_runs` names its measure in words and says "repeat runs"; "Template package" requires `key_measure`, whose words hold "…" where the value goes; `answer` states one measure, since the reason beside it says what is busy, and a search or a plan without a template's words has none, since its own result is the answer; the acceptance row says so.
- 2026-12-27, words for plans (#596, M21c; FRM-5 of the council of 2026-12-25): a proven plan is one that no other plan within its limits does better than, "for the rules as entered"; a plan with a gap above 50% is "Good plan found, not proven", without the percentage.
- 2026-12-27, Home lists the routing template (#627, M33): "Template library" and "Starting" count it, and the Build form has a fourth answer to its second question, "A round of deliveries".
- 2026-12-27, the first routing template (#627, M33): "Template library", "Template package" and "Finding rules" gain `delivery_day`, with the measures a routing run is judged by (`objective`, `distance`, `routes`).
- 2026-12-27 (#627): the finding `optimization_result` also reports a routing plan, and `get_results` cuts a large one ("MCP tools", Results).

2026-12-27, version 1.27, M35 closed (#901):

- 2026-12-27, one `Domain` object for each domain (#604, M35): `run_model` takes an `experiment_id` for a model that has experiments, whatever its domain.
- 2026-12-26, "Run options" (#1064, M21c): a lesson's Run takes the template's experiment whatever "Run options" shows.
- 2026-12-26, the larger drawing (#1064, M21c; `docs/decisions/2026-12-26-panes-over-the-drawing-and-a-readable-opening.md`, a reading): "Build mode", Continue, names the side panel's model view, since the panel is closed with nothing selected.
- 2026-12-25, native Windows (#833; `docs/decisions/2026-12-25-windows-limits.md`): "MCP tools", Starting the service, points to the exception of spec 3 "Lifetime".

2026-11-05, version 0.3, spec review council:

- C24 (PRD-6, PRD-7, SIM-18, ARCH-19, SIM-8, PRD-14, TEST-18, SIM-17): template table with blocks and scope; Phase 1 scope sentence; summary findings aligned; Build mode form; `expected.json` sources.
- C25 (SIM-9, PRD-14, SIM-10, SIM-12, ARCH-10, SIM-18, ARCH-12, TEST-17, SIM-19, PRD-8): finding rules rewritten; `n_required`; fixture layout; threshold status.
- C26 (ARCH-7, ARCH-8, ARCH-13, TEST-10, TEST-1, TEST-12): MCP tools mapped to endpoints; `run_model` by domain; edit semantics; limits; assistant acceptance case; research items tagged; acceptance table.
- Verifier follow-up: the summary Build bullet says data import is optional, matching "Build mode".

2026-11-08, version 0.4, M7 closed (AKS-116); the lines below were added after version 0.3, during the M7 build:

- 2026-11-08, MCP server and the six read tools (AKS-115), from the research notes `docs/research/spec-4-mcp.md` and `docs/research/spec-4-assistant-tool-design.md` and while building `src/lcsim/mcp/`: "MCP server" says the MCP server, a separate program, exposes the tools, and its table adds `list_projects` and `get_model`, which "MCP tools" already had; "MCP tools" gives the outputs of `list_templates`, `list_projects`, `get_model` and `validate_model` as the spec 3 endpoints return them (each tool returns its endpoint's response, so `list_projects` gives `id` rather than `project_id`, `get_model` the revision with the model, and `validate_model` the revision with the issues), and adds "How the server runs and answers": stdio through the official SDK, `--config-dir` and `--data-dir`, requests only to `/v1` with the token and `X-Client: mcp`, starting the service on demand and waiting up to 30 s, one repeat only for a refused connection or a 401, results as JSON text and `structuredContent`, refusals marked `isError` with the service's body, input problems as E184 at `/<input>`, and E193 when there is no service (new spec 1 code).
  All owner to confirm.
- 2026-11-08, MCP write and run tools, run limits and confinement (AKS-134), while building them in `src/lcsim/mcp/`: "MCP tools" gives `create_model` the optional `domain` of `POST /v1/projects` (no edit changes a model's domain, so without it an assistant could not start an optimization model) and its output as that endpoint returns it, the new project with its `id` (as `list_projects` gives `id`), rather than `{project_id, model}`, which no endpoint returns; `get_run_status`'s output is the whole run as `GET /v1/runs/{rid}` returns it, `state`, `fraction` and `message` among its fields; `get_results`'s `tables` is an object keyed by table name; `run_model`'s input cell loses the code marks on the domain names.
  "How the server runs and answers" adds the kinds of the new inputs (a whole number, an array of text, edits with finite numbers nested at most 100 deep) and the requests the write and run tools make, with how `get_results` composes its answer.
  "Limits" says how the two-run limit is checked (runs this server started, unfinished while the service says `queued` or `running`, E194, a new spec 1 code, with the unfinished `run_ids`), that the run limits are the service's, how the server keeps to project folders (no tool touches a file; `service.json` is discovery; no `path`, no open), and that there is no data import tool, with spec 3's upload limits.
  The acceptance table names the confinement test.
  All owner to confirm.
- 2026-11-08, scripted coffee-shop case and first real-assistant trial (AKS-116), from `tests/mcp/test_coffee_shop_scripted.py` and `docs/research/spec-4-mcp-trial-2026-11-08.md`: "Assistant acceptance case" says the scripted client sets `length` 210 h and `warmup` 10 h, since `length` includes the warm-up (spec 1) and the description asks for 200 h after it.
  "How the server runs and answers" adds what the trial changed: `create_model`'s and `edit_model`'s descriptions say that `length` includes the warm-up, with the arithmetic, and `edit_model`'s that its issues are loading's and `validate_model` adds the engine's check; every description stays within 4,096 characters; no tool name or input changed.
  All owner to confirm.
- 2026-11-08, M7 closed (AKS-116): the warning line says the MCP tools have run against one real assistant, which changed two descriptions; the "Detailed specification" opening line names what M7 built; the acceptance table's real-assistant row names the trial note.
  Version 0.4.

2026-11-08, version 0.5, M8 closed (AKS-135); the lines below were added after version 0.4, during the M8 build:

- 2026-11-08, finding rules and their fixtures (AKS-117), from the research note `docs/research/spec-4-findings-wording.md` and while building `src/lcsim/findings/` and `tests/findings/`: "Finding rules" replaces the coffee shop's half-width of 4.8% with the measured 3.7% (seed 12345, its own 200 h experiment; M7's 210 h run gave 3.4%) and the prototype's three-machine-line check (0.90, half-width 26%) with the M8 measurement (weld 0.901, wait half-width 13.3%, so `bottleneck` and `not_enough_runs` fire, and neither fires for the coffee shop); says the fixtures are finished runs made by `tests/findings/make_fixtures.py`; updates the example finding to the three-machine line's; and adds "How the rules read this table" (input and order, severity, thresholds, ties, "of the time it was available", `unstable` per W201 server with `scenario` null, `idle_capacity` among servers without a schedule on them or their pool, the key metrics, floors, widest metric and largest n_required, the pair form, the optimization wordings, display units; after the review of PR #42, a search's sense is that of the objective its `search` names).
  "Findings in plain language" says idle capacity is a server's, as the detailed table does.
  The warning line says the thresholds were checked on two models; the "Detailed specification" opening line says the finding rules are built.
  All owner to confirm.
- 2026-11-08, findings in the run summary and `get_results`, user-adjustable thresholds (AKS-135), while wiring `lcsim.findings` into the service and the MCP server: "Finding rules" says where the thresholds come from (`finding_thresholds` in `settings.json`, spec 3, read at each summary, W220 for a value that cannot be used) and that M8 repeated the two-model check end to end through the service with the same values; the Thresholds reading says the service refuses an out-of-range value as W220 before the rules see it; "MCP tools" gives `get_results` the output `{summary, findings, issues, tables}`, and its description's worked example is now the three-machine line with its two findings; the acceptance table's M8 row names the end-to-end test; the warning line and the "Detailed specification" opening line say the findings reach the summary and `get_results`.
  All owner to confirm.

2026-11-08, version 0.6, M9 closed (AKS-121); the lines below were added after version 0.5, during the M9 build:

- 2026-11-08, the run's engine (AKS-138): `get_run_status`'s output names `engine`, the manifest's `{name, version}`, which spec 3 added to a run as the run endpoints show it for the Results footer; the tool's description and example say so.
  Owner to confirm.
- 2026-11-08, M9 closed (AKS-121): the acceptance table's M9/M10 row says it is asserted at M10 close, since the Build-mode form arrives at M10, and names the M9 pointer-only end-to-end test, which reaches a completed run without data.
  Version 0.6.

2026-11-09, version 0.7, M10 closed (AKS-125); the lines below were added after version 0.6, during the M10 build:

- 2026-11-09, template package, loader, endpoints and the first three templates (AKS-122), from the research notes `docs/research/spec-4-teaching-practice.md` and `docs/research/spec-4-template-sources.md` and while building `lcsim.templates` and `templates/`: "Template package" adds how a package is written and checked: the keys and kinds of `template.json` (`minutes`, `experiment` with a seed, `origin`, `licence`, `exercise` as spec 3 edits), the model loading with no issue and a non-zero `warmup` on the named experiment, `lesson.md`'s steps (`## ` sections, a `Component:` line, 80 words, the exercise's `### Change`, `### Prediction` with one `[x]` among two to four choices, and `### Explanation`), `expected.json`'s rows (`metric` as `summary.json` names it, `value` in SI units, `method` one of spec 2's `three_se`, `exact` and `sig_figs_4`, `source`, `reference`, `run` `template` or `exercise`), problems as issues with E195 (new spec 1 code) at pointers into the package, the template test and what `POST /v1/projects` with `template` copies; and a table of the three templates built, the coffee shop's `length` of 200 h stated as including its 10 h warm-up, so 190 h measured (M7 item 25).
  The warning line and the "Detailed specification" opening line say three templates are written; "How the server runs and answers" says how `list_templates`'s and `create_model`'s descriptions changed; the acceptance table's M10 template row names the test.
  All owner to confirm.
- 2026-11-09, review of PR #50 (AKS-122): "Template package" says an `expected.json` row's `metric` is checked against the model its `run` uses, the exercise's rows against the model after its edits.
  Owner to confirm.
- 2026-11-09, review of PR #50 (AKS-122): "Template package" says the named experiment lists no scenarios, and that the model after the exercise's edits keeps that experiment and passes the same checks (seed, warm-up, no scenarios).
  Owner to confirm.
- 2026-11-09, three more simulation templates (AKS-139), while writing `templates/clinic_patient_flow`, `templates/warehouse_pick_pack` and `templates/inventory_reorder_point`: "Template package" adds the three to its table and says how they read the blocks (the clinic as M/M/c through a pool, the warehouse measuring whole days with hourly samples and its pickers' utilization `recorded`, the warehouse written fresh rather than extending the example, the inventory as the (R, Q) policy and its exercise's stock-outs `recorded`); the warning line and the "Detailed specification" opening line say six templates are written; the acceptance table's M10 template row names them.
  All owner to confirm.
- 2026-11-09, transport plan template (AKS-123), while writing `templates/transport_plan` with the indexed layout of spec 1 and spec 2: "Template package" adds it to its table and says how an optimization template's rows, benchmark reference and exercise read, and that lesson steps may name declared or expanded ids; `edit_model`'s description says `set_path` and `remove_path` reach `/sets` and `/tables` (spec 3 "Model edits"); the warning line and the "Detailed specification" opening line say seven templates are written; the acceptance table's M10 template row names it.
  Owner to confirm.
- 2026-11-09, three more optimization templates (AKS-140), while writing `templates/product_mix`, `templates/staff_rota` and `templates/how_many_machines`: "Template package" adds the three to its table and says how they read (the product mix as the benchmark with a goal-coefficient exercise proved by dual prices; the staff rota's optimum proved by a counting bound and a rota meeting it, with only the objective as a row since an integer optimum need not be unique; "How many machines?" as the machine-count benchmark whose `experiment` holds a `search` on the exhaustive path); the warning line and the "Detailed specification" opening line say all ten templates are written; the acceptance table's M10 template row names them and the interface test.
  All owner to confirm.
- 2026-11-09, Learn mode and the Build form (AKS-124), while building `ui/src/learn/` and `ui/src/screens/BuildForm.tsx`: "Learn and Build modes" says how a lesson is started (`GET /v1/templates/{tid}`, then `POST /v1/projects` with `template`, named after the template), that the step reached is held by the interface only, how steps are read and shown, what is highlighted on the Canvas and in a plan's Table view, how the exercise's change is shown, made by its edits and counted as made, how the prediction and the card's Run work, what Results show after the run, and that ringing the changed field is not built; "Build mode" gives the answers with their template ids, the one-page form with nothing preselected, what Continue sends and opens for each answer to "Do you have data?", and answers whose template is not served; the warning line and the "Detailed specification" opening line say both are built; the acceptance table's M9/M10 row names `ui/e2e/build.spec.ts` and the Learn walkthrough row the end-to-end test that runs it.
  All owner to confirm.
- 2026-11-09, review of PR #55 (AKS-124): "Learn and Build modes" says opening a project any way but "Start the lesson" ends the lesson (the step card came back on a project reopened from Recent projects), and that a lesson start's answer arriving after Home was left opens nothing; "Build mode" says the same of Continue's answer after the form was left.
  Owner to confirm.
- 2026-11-09, finding thresholds re-checked on the ten templates (AKS-125), from running every template and its exercise: the warning line and "Finding rules" say the thresholds were checked at M10 on all ten templates and kept, no longer proposals; "Finding rules" adds the M10 check (the findings of each run and why 0.85, 0.30, 10% and the floors are kept), and two wordings the check showed: a server with `queue_capacity` 0 is a bottleneck "busy … of the time" without a wait of 0 s, and a mathematical optimization's "Best found" lists only the variables that are not 0, then how many others are 0.
  All owner to confirm.
- 2026-11-09, assistant access on the ten templates (AKS-125), from the real-assistant trials in `docs/research/mcp/`: "How the server runs and answers" adds what the trials changed: `edit_model`'s and `get_schema`'s descriptions name the parameter reference `{"$param": "<id>"}`, which the assistant could not find for "How many machines?".
  No tool name or input changed.
  Owner to confirm.
- 2026-11-09, M10 closed (AKS-125): the warning line says the M10 assistant trials built and ran the ten templates' problems and changed two descriptions; the "Detailed specification" opening line names AKS-125; the acceptance table's M10 template row says the test also checks each run's findings.
  Version 0.7.
- 2026-11-14, the package renamed (#70, owner decision C8): module paths in this spec now read `ithax` (`src/ithax/`, `python -m ithax.<module>`); nothing else changed.
  The distribution, command and folder names follow in the next change.
- 2026-11-14, the names renamed (#70, owner decision C8): the MCP server is `ithax` (so an assistant's tools are `mcp__ithax__<tool>`), its command `ithax-mcp`, and its instructions and messages say Ithax.
- 2026-11-14, M12 closed (#100, #99, #135, #70, #78): no further change to this spec at the close.
  Version 0.8.
- 2026-11-14, a sampled search's result (#85, M5-23): `optimization_result` for an Optuna search says its best is the best of the settings tried, not a proven optimum (or, infeasible, how many were tried); the Results screen says "Best of N tried, not proven".
- 2026-11-14, the coffee shop measures 200 h (#86, D9): the `coffee_shop` template row reads `length` 210 h, 200 h measured, and 6,000 arrivals; the finding checks give the 210 h run's till utilization 0.748 and wait half-width 3.4% (0.151 min).
  The other templates keep 200 h, 190 h measured.
- 2026-11-14, alternate optima (#176, owner option B): `optimization_result` for a mathematical optimization adds "Other plans reach the same objective; this is one of them." and `alternate` in its evidence when the summary's warnings hold W211.
- 2026-11-14, M13 closed (#69, #72, #73, #74, #75, #76, #77, #79, #80, #81, #84, #85, #86, #132, #176 and the two hints of #83): no further change to this spec at the close.
  Version 0.9.
- 2026-11-15, typed edits and invalid saves (#98, Reviewer B finding 8): "Inputs" says `edits` is declared per kind.
  "Results" says `edit_model`'s result is marked `isError` when the saved batch's issues include an error.
  `edit_model`'s description says so, and says how `set_path` names a list entry, with a shorter rota example (4,014 characters, within 4,096).
  `get_schema`'s gives the allowed words and a compact search and optimization model, each fragment the shipped template's.
  `get_results`' defines `separated`.
  The examples show the reader's `format_version`.
- 2026-11-15, large optimization results (#82, owner option A on #181): "Results" gains its one exception.
  `get_results` for an optimization with more than 50 variables or 50 constraints gives the first 50 of each, with `cut_short` holding the totals and a note on where every value is; `get_results`' description says so.
  "Finding rules": `optimization_result` names at most 10 variables not at 0 and 10 tight constraints, then how many others there are, and then says every value is in the results.
  There is no `/v1` change.
- 2026-11-15, plain words in a lesson's change (#91, Reviewer B finding 2): "Learn and Build modes" (The exercise) says each place and value of the change is shown in words, not as a JSON pointer or JSON.
- 2026-11-15, recent projects (#97): "MCP tools" says `list_projects` and `create_model` give `opened`, `template` and `lesson_step` too, the interface's notes (spec 3 `GET /v1/projects`), and their descriptions say so.
- 2026-11-15, rename and remove (#97; C6): "MCP server" and "MCP tools" add `rename_project` and `remove_project`, the thin tools of `PATCH /v1/projects/{pid}` (its `name` only; `opened` and `lesson_step` are the interface's and have no tool) and `POST /v1/projects/{pid}/remove`.
- 2026-11-15, resuming a lesson (#97, Reviewer B finding 10): "Learn and Build modes" (Where the lesson lives) keeps the step reached with the project, so a lesson resumes after a reload in the project made from its template, and "Start the lesson" no longer makes a new project each time.
- 2026-11-16, M14 closed (#71, #82, #83, #98 and #158): no further change to this spec at the close.
  Version 1.0.
- 2026-11-16, the Phase 1 review (#101; the owner approved the checklist `docs/research/phase-1-review.md` on 2026-11-16): the version line drops "owner to confirm" (2026-11-09 B2); "Template library" keeps the ten templates and puts an eleventh and template expansion in Phase 3 (2026-11-09 B7 item 3); "MCP server" adds C6's rule; "Limits" says data import through the assistant is Phase 2 (D15); the Learn walkthrough row is done by agents in roles every phase plus one or two people at v0.1.0 (C1, C2), and a row adds the different-assistant trial of every phase (C6).
  Version 1.1.
- 2026-12-04, a finding rule for resource pools (#257; M8-5, M10-67, M19): "Finding rules" adds `pool_use`, a pool busy at least 0.85 or, unscheduled, below 0.30 of the time, with its fixtures, wording and place in the order; the clinic template's nurses (0.80), which no rule judged, stay silent.
  Version 1.2.
- 2026-12-04, a `feasible` optimization (#347, E1 M5-1 and M5-10; M20): `optimization_result` for a mathematical optimization adds the sentence saying the solve stopped at its limit, with the gap, and `gap` in its evidence; the gap percentage is computed exactly (review of PR #375).
  Version 1.3.
- 2026-12-04, M18 (#253; judge decision on #364): "Finding rules" adds `sketch_preview`, given first for every `sketch` run, with its fixtures.
  Version 1.4.
- 2026-12-04, a Pareto search (#350, B1; M20): `optimization_result` for a search with several objectives names its front, at most 10 settings, and repeats the result's `front_basis`; the evidence adds `front`.
  Version 1.5.
- 2026-12-05, pymoo's NSGA-II (#401, owner decision #233; M20): `optimization_result` gives a search whose `method` is `pymoo` the same "best of those tried" sentence as an Optuna search.
  Version 1.6.
- 2026-12-06, `run_model` takes a `target` (#435; M22, M7-13): "MCP tools" adds the optional input, and "Requests made" says it is sent as given.
  Version 1.7.
- 2026-12-06, `pool_use` wording (#425, M21): a busy pool used by one server says "{server} waits for its units".
  Version 1.8.
- 2026-12-06, a search's metric in words (#419, M21): `optimization_result` names a search's objective metric as Results does, "the average wait at till", not by its id; `ithax.findings.display` keeps the interface's statistic words, a test keeping the two equal.
  Version 1.9.
- 2026-12-14, the edit kinds (#262, M21; review of PR #499): "Tools" (Inputs) no longer counts spec 3's edit kinds, which the removing edits made nineteen; `edits` is declared from spec 3's table, so the count was the table's.
  Version 1.10.
- 2026-12-15, a last-edited time (#265, M21): `list_projects`, `create_model` and `rename_project` give `edited` too, when the model was last saved, `null` until it is saved after the project is made (spec 3 `GET /v1/projects`).
  Version 1.11.
- 2026-12-15, plain words for an edit's paths (#264, M21): "Learn and Build modes" (The exercise) says a setting as "mean of service of till", and keeps the edit's own form as the tooltip; it was "till: service mean".
  Version 1.12.
- 2026-12-15, chain runs (#444; M23): `run_model` starts a chain with no `experiment_id`; `get_run_status` gives the run's `chain`, as spec 3 shows it.
  Version 1.13.
- 2026-12-15, new projects in spec 5's domains (#445; M23, review of PR #529): `create_model`'s description and its `domain` input name `system_dynamics` and `agent`, with their empty models.
  `chain` is not offered: the service takes it (spec 3), but no tool can yet set a chain's members, which `edit_model` does not reach.
  Version 1.14.
- 2026-12-15, a template per new adapter (#442; M23, spec 5 "Acceptance tests"): "Template library" adds Drug infusion (system dynamics) and Epidemic among people (agents); `template.json`'s `experiment` and `expected.json`'s metrics cover spec 5's stepped models, which set no warm-up, as only a `process` model's experiment must (`docs/decisions/2026-12-15-stepped-templates.md`).
  Review of PR #537: the paragraph after the table says the library is Phase 1's ten and spec 5's two; Home's gallery and "Starting" list only templates whose `domain` the interface can open (#538); `list_templates` gives each template's `domain`, as `GET /v1/templates` now does (spec 3).
  Version 1.15.
- 2026-12-15, a parameter's unit by edits (#530; M23): `edit_model`'s description lists `set_parameter`'s `unit`, with 1/d for a rate as its example, and `unit` among the fields `remove_parameter_field` removes (spec 3 "Model edits"); to stay within 4,096 characters, it calls the issues "loading's checks" and no longer repeats the example's night-shift times.
  Version 1.16.
- 2026-12-17, a stale count (replan, spec drift): the warning says twelve templates are written and Home lists ten (#442, #538), where it said "All ten".
  Version 1.17.
- 2026-12-17, the gallery lists the spec 5 templates from M23a (#538; `docs/decisions/2026-12-17-canvas-notations.md`): "Template library" and "Starting" say so, for when the Canvas draws their domains, and the warning says Home lists all twelve from then.
  Version 1.18.
- 2026-12-17, the product review's redesigns (`docs/decisions/2026-12-17-ux-redesigns.md`; none built yet, each marked with its milestone): "Learn and Build modes" adds Run it, Before and after, The setting a step is about and What next; "Template package" adds `key_measure`, `inputs` and `next` to `template.json` and a step's `Setting` line; "Build mode" adds the "Your numbers" sheet; "Finding rules" adds `answer` and `busiest`, makes `not_enough_runs` a caveat in plain words and rewords `optimization_result`; the new "Connecting an assistant" describes Help's page (M28); "Acceptance tests" gains three rows, each naming its test file (third review of PR #623).
  Version 1.19.
- 2026-12-24, what `get_run_status` returns (#739, M23h; review of PR #746; `docs/decisions/2026-12-24-a-run-s-start-is-timed-apart.md`): "MCP tools" adds `target` and `replicating` to its row, and says that the run's `host` is left out, so that an assistant is not shown this machine's host name or the SSH destination.
  Version 1.20.
- 2026-12-24, stale sentences (#577, M23h; the plan review of 2026-12-17, "Spec fixes"; no behaviour changes): the warning says "partly tested"; data import through the assistant is M28's (#119); tool changes a trial caused go in a decision record.
  Version 1.20.
- 2026-12-24, the servers of warnings that are not listed (#702, M23h; review of PR #723; `docs/decisions/2026-12-24-the-size-of-a-models-issues.md`): "Finding rules" says where `unstable` takes its servers from when W205 stands for some of a run's warnings; those servers had no finding.
  Version 1.20.
- 2026-12-25, calculators (#430, #779, M24): "MCP server" and "MCP tools" add `list_calculators` and `calculate`.
  Version 1.21.
- 2026-12-25, a run's time limit (#799, M23i; `docs/decisions/2026-12-25-which-limit-the-run-monitor-names.md`): "MCP tools" adds `time_limit_s` to the row of `get_run_status`.
  Version 1.21.
- 2026-12-25, a lesson's view (#753, #697, M23i; `docs/decisions/2026-12-25-one-fit-for-the-canvas.md`): "Learn and Build modes" says that a step centres its block only when it is not in clear view.
  Version 1.21.
- 2026-12-25, a plan's headline and numbers (#693, M23i; `docs/decisions/2026-12-25-a-plans-headline-and-numbers.md`): `optimization_result` of a mathematical optimization states the goal and the status in its first sentence and counts decisions and limits, in place of lists of ids; a stopped solve says how much better a plan may be; "Display units" gives a plan's numbers enough figures for a published optimum and reads as 0 what is noise beside the plan's other numbers; `get_results` keeps the first 50 variables not at 0 in that finding's evidence.
  Version 1.21.
- 2026-12-25 (expert council, `docs/research/council-2026-12-25/README.md`): "Template library" names industry packs, which spec 8 describes.
  Version 1.21.
- 2026-12-25, a station that cannot keep up, by option (#804, M23i; `docs/decisions/2026-12-25-what-holds-a-station-back.md`): "Finding rules" judges `unstable` in each scenario that ran, with its values and the length of the run, and names it; it repeated the load-time W201 of the value as written.
  Version 1.21.
- 2026-12-25, absenteeism (#782, M24): "Finding rules", `pool_use`, gives a pool with `absenteeism` the words "of the time it was available" and judges it idle too.
  Version 1.22.
- 2026-12-25, a file's rows (#951, M36): "MCP tools": `list_calculators` gives `rows` too, as `GET /v1/calculators` does.
  Version 1.23.
- 2026-12-25, the stock-and-flow diagram (#585, M23a): Home lists the drug infusion template.
  Version 1.24.
- 2026-12-25, the drawing of agent models (#586, M23a): Home lists the epidemic template, so all twelve.
  Version 1.24.
- 2026-12-25, both spec 5 lessons run to their result in the interface (#587, M23a): "Template library" says when a template is left out of the gallery.
  Version 1.24.
- 2026-12-25, a stock that falls below zero (#818, M23a): "Finding rules" adds `below_zero`, with its place in the order.
  Version 1.24.
- 2026-12-25, the step by an edit (#807, M23f; `docs/decisions/2026-12-25-a-new-stepped-experiment.md`): "MCP tools": `edit_model`'s description names `time_step` and `/time_unit`, and `get_schema` gives a stock, flow or auxiliary the grammar, functions and an example of its expressions.
  Version 1.25.
- 2026-12-26, a run that finished its work, and items lost (#1022, M23f; `docs/decisions/2026-12-26-a-finding-needs-the-runs-word.md`): "Finding rules": `unstable` also needs unfinished work at the end of the run; the new rule `lost_items` comes before `bottleneck`.
  Version 1.25.
- 2026-12-26, which run is shown (#592, M21a; `docs/decisions/2026-12-26-when-a-model-has-changed-since-a-run.md`): "MCP tools": `get_run_status` gives `size` and `get_results` gives `model_changed`.
  Version 1.26.
- 2026-12-26, a stopped run's results (#813, M21a; `docs/decisions/2026-12-26-a-stopped-run-keeps-what-had-finished.md`): "MCP tools": `get_run_status` gives `partial`, and `get_results` answers for a run that has it.
  Version 1.26.
- 2026-12-26, the bottleneck of a blocked line (#820, M21a; `docs/decisions/2026-12-26-how-a-station-spends-its-time.md`, a reading): "Finding rules" takes the time that a server is blocked from its busy time, and the evidence then holds its shares of time.
  Version 1.26.
- 2026-12-26, the items left inside (#819, M21a; `docs/decisions/2026-12-26-percentiles-and-unfinished-items.md`, a reading): "Finding rules" adds `unfinished`, with its place in the order.
  Version 1.26.
- 2026-12-26, a plan's goal and a rate's unit (#593, M21a; `docs/decisions/2026-12-26-one-table-for-the-options.md`): "Finding rules" gives `optimization_result` its `goal`, and "Display units" shows rates per day in a run longer than one.
  Version 1.26.
