# Spec 5: Systems and Design Optimization

> Version 0.20 · detailed from the spec 5 research session and its council (#104); the ten owner decisions' defaults applied on 2026-11-18 · working copy in the repository (source of truth) · changes are listed under "Changes in this version".

Phase 2 adds four more ways of modelling and one layer above all engines: design optimization.
That layer is what later lets a user optimize a machine across several kinds of physics.

> **Warning: partly specified.** This version is detailed from the research notes `docs/research/spec-5-*.md`, their trial runs (`docs/research/spec-5-trials/`) and the council's review (`docs/research/spec-5-council.md`).
> Each section says its state:
> - **Specified:** ready to build once its milestone starts.
> - **Proposed:** detailed, with the defaults the research supports, but waiting on a decision.
>   Do not build it until that decision is recorded.
>   No section is in this state now: where studies, surrogates and calculators live, and their routes (#234, item 6), is decided (#430, judge decision of 2026-12-06, `docs/decisions/2026-12-06-studies-surrogates-calculators.md`).
> - **Open:** not yet detailed, because an engine has not run or a source has not been read.
>
> The ten owner decisions (Q1 to Q10, #231 to #240) were not answered by 2026-11-18, so each recommended default applies ("Owner decisions" below; `docs/DECISIONS.md`, 2026-11-18).
> Milestones follow the split of M23 in #240 as the replan of 2026-12-17 changed it: M26 is built before M25, and multibody is M25a (`docs/decisions/2026-12-17-replan-milestone-order.md`).
>
> Every engine here is wrapped, never written (guide rule 7).

## Scope

- **In:** agent-based models, system dynamics, physical system models, multibody dynamics, chaining models, design studies, surrogate models, people and workforce models, reliability and maintenance models.
- **Out:** anything needing 3D geometry and meshes (spec 6).
  Phase 3 (F3; #231, #237): stepping engines together (co-simulation), pedestrian dynamics, biomechanics, fatigue and skill matching, the multibody 3D preview, and contacts, conveyors and vehicles (Project Chrono considered then).

## New engine adapters

| Domain (`domain`) | Models | Engine | Invocation | Canvas style | State |
| --- | --- | --- | --- | --- | --- |
| `agent` | Populations of individuals following rules: customers, an epidemic | Mesa 3.5 (Apache-2.0); Python 3.12 or later, Ithax's floor from #232 | in-process | Populations and rules | Specified, well-mixed only; built at M23 |
| `system_dynamics` | Stocks, flows and feedback loops: cash, workforce, market adoption | PySD 3.15 (MIT) | in-process | Stock-and-flow diagram | Specified; built at M23 |
| `physical` | Connected components that obey physical laws: masses, springs, circuits, heat flow | OpenModelica 1.27 builds an FMI 2.0 Co-Simulation FMU (a separate process); FMPy 0.3 (BSD-2-Clause) runs it in the run worker | process and in-process | Component diagram with physical connectors | Specified (#228, #236, #277) |
| `multibody` | Rigid bodies and joints: linkages, pendulums | MuJoCo 4.0 (Apache-2.0), in place of Project Chrono (#231) | in-process | Bodies and joints; plots in Phase 2, the 3D preview with spec 6's viewer in Phase 3 | Specified (#231) |

The "Canvas style" column names each domain's notation.
How a notation is drawn and edited is spec 3 "Canvas behaviour": `system_dynamics` (#585) and `agent` (#586) are built there; `physical` gains its notation with M25 and `multibody` with M25a, and until then a model of either is to open in the interface as the read-only outline, never as another domain's diagram (spec 3 "Domains the interface opens" says what is built).

Each adapter follows the spec 1 contract (`capabilities`, `validate`, `translate`, `run`, `collect`) with its five methods unchanged.
A model holds data only: no adapter takes Python, Modelica or XML text from a model file, and each writes its engine's input inside `engine/`.
In-process engines may be imported because their licences are recorded in decision records (`docs/decisions/`, or the frozen `docs/DECISIONS.md`; spec 1 "Engine licence rule", F4).

**Names in an engine's input.** An adapter never writes a component id as an engine name.
It writes `c_<id>` in the generated Modelica, XMILE or MJCF, and maps each name back to its id when it collects.
A user's id therefore cannot collide with a name the engine gives a meaning: Modelica keywords (`der`, `end`, `model`, `connect`), XMILE built-ins, which XMILE matches without regard to case (`dt`, `starttime`, `stoptime`, function names), or MuJoCo's own body `world`.
Each adapter's tests build a model whose ids are those words and check that it runs.
Sources: `spec-5-mesa.md`, `spec-5-pysd.md`, `spec-5-fmpy.md`, `spec-5-openmodelica-fmu.md`, `spec-5-chrono.md`, `spec-5-mujoco.md`.

Additions the adapters need outside the five methods (Specified, #234 items 1 to 5; each additive, each landing with its milestone with a compat test):

- **The method in the label.** `Results` gains an optional `method` text (for example "Euler, step 1/64 d"), which the manager puts after the fidelity in the label: "Standard: Euler, step 1/64 d, 200 d".
  The length follows spec 1's rule ("200 d"); a step is written in the experiment's unit, as a fraction when the step is one.
  An `agent` label is "Standard: step 1/10 d (the range covers chance, not the step), 30 replications of 200 d, 95% confidence", its step in the largest unit that gives at most two decimals (#806).
- **Two engines in one domain.** `physical` reports FMPy in `Capabilities` (`BSD-2-Clause`, `in-process`), and lists OpenModelica, run as a separate process, in a new `build_tools` list (name, version, SPDX identifier or `LicenseRef-OSMC-PL-1.2`, `process`).
- **Catalogues per domain.** The model layer's catalogue keyed by domain, not only `process`; `BlockType` gains `metrics_from` (metrics that depend on a setting, such as a population's `states`), served additively by `GET /v1/schema/components/{type}`.
- **Projects.** `POST /v1/projects` accepts the new domains.

## Model file for the new domains

Format 0.17, the next free minor format version after M19's and M20's (#234; #437), additive: a file of an older version loads unchanged, and a file of an older minor that names one of these domains is E100 at `domain`.
Every rule of spec 1 holds unless this section says otherwise: identifiers, parameters and `$param`, quantities, unknown keys, `ui`, `run`.
The links of these domains stay where this section puts them, in settings and expressions; the Canvas draws them from there and stores no link of its own (spec 3 "Canvas behaviour", Single source).

| Key | `agent` | `system_dynamics` | `physical` | `multibody` |
| --- | --- | --- | --- | --- |
| `components` | required | required | required | required |
| `connections` | not allowed | not allowed (links follow from equations) | required, undirected | not allowed (joints name their bodies) |
| `experiments` | required | required | required | required |
| `time_unit` | not allowed | required: `s`, `min`, `h` or `d` | not allowed | not allowed |
| `objectives`, `constraints` | as `process` | as `process` | as `process` | as `process` |

**Experiments.**

- `length` as spec 1.
  Every check below is exact, on the written decimals and the units' sizes, never on floats.
- **Stepped domains** (`agent`, `system_dynamics`, `multibody`).
  `time_step`, a time quantity above 0 s (E170), is required; in `process` it is not allowed (E100).
  `length` must be a whole multiple of `time_step` (E407).
  `record_interval` must be a whole multiple of `time_step` and divide `length` (E401), so the last recorded sample is at `length`.
  When `record_interval` is absent it is k × `time_step`, where k is the smallest divisor of `length` / `time_step` with k × `time_step` ≥ `length` / 200.
- **`physical`.** `time_step` is not allowed (E100): CVODE inside the FMU chooses its own steps.
  `record_interval` is the FMU's communication step, the interval at which FMPy steps the FMU and records its outputs (`output_interval`).
  It must divide `length` (E401).
  When absent it is `length` / 200.
- Every time that bounds a run or its statistics lies on the recording grid, so no statistic needs a value between samples: `length` (E407), `record_interval` (E401) and, for agents, `warmup`, which must be a whole multiple of `record_interval` (E401).
- `agent`: `replications`, `seed`, `confidence` and `warmup` as spec 1.
  The warm-up check W210 is not applied to agent runs, whose populations are meant to change; `warmup` only starts the statistics.
- `system_dynamics`, `physical`, `multibody` are deterministic.
  `replications` and `warmup` are not allowed (E100, at the key, saying why); a run has one replication, numbered 0.
  `seed` stays allowed, and drawn when absent, because a study's sampler is seeded from it.
- `scenarios` work as in spec 1 in every domain.
  Spec 2's `search` stays process-only until a search without replications (so without a confirmation stage) is designed (#234).

**Parameters.** A `quantity` parameter may name a `unit` from this format version, so a rate (`1/d`) or a physical setting (`N/m`) can be a parameter that scenarios, studies and searches vary; a parameter without `unit` stays a time (spec 1).
E152 covers a parameter whose unit's dimension does not fit the place that refers to it (#234).

**Physical units** (#234), converted to SI at load, spelled as the units library reads them: `kg`, `g`; `m`, `mm`; `N`, `N/m`, `N*s/m`, `N*m`, `N*m/rad`; `rad`, `deg`; `kg*m^2`; `m/s`, `m/s^2`; `V`, `A`, `ohm`, `F`, `H`; `K`, `W`, `J/K`, `W/K`.
Temperatures are in `K` only: `degC` is an offset unit, which spec 1's exact scaling cannot express.
A unit of the wrong dimension is E140.

**Issue codes.** E400 to E449 are the spec 5 model-layer codes; E300 to E399 stay engine-specific (spec 1).

| Code | Pass | Meaning |
| --- | --- | --- |
| E401 | meaning | `record_interval` does not divide `length`, or, in a stepped domain, is not a whole multiple of `time_step`; or an agent `warmup` is not a whole multiple of `record_interval` |
| E402 | meaning | A population's `initial` counts do not sum to its `count`, or name a state it lacks; a transition names a state its population lacks |
| E403 | meaning | An expression names something that is not a stock, flow, auxiliary or `$parameter` |
| E404 | meaning | An expression does not parse; also one on an item of a process model, and a condition (#1168, spec 2 "Item expressions") |
| E405 | meaning | A loop in what must be evaluated before it is known: flows and auxiliaries with no stock between, or stocks' `initial` expressions |
| E406 | meaning | A physical connection joins connectors of different kinds |
| E407 | meaning | In a stepped domain, `length` is not a whole multiple of `time_step` |
| E408 | meaning | Multibody joints do not form a tree from `world`: a body that is the `child` of no joint or of more than one, or a loop of joints |
| E409 | run | A system dynamics run reaches a value that is not a finite real number: a division by zero, the logarithm of 0 or less, an exponential beyond the floats, or a negative number to a power that is not whole; the run stops, naming the component and the step where the value first appears |
| E410 | calculator | A block diagram does not reduce by series, parallel and k-out-of-n steps |
| E411 | run | A system dynamics model that validation accepts is nested too deeply or is too long for the engine (PySD's parser or Python's compiler; approximately, with PySD 3.15.0 on Python 3.12 or 3.13, since the limits move with the Python version and the stack depth: products of sums nested about 20 levels, a chain of about 480 components that each need the next, a sum of about 9,900 terms); the run stops before its first step, naming the component when it is known |
| E412 | calculator | An input of a calculator is missing, unknown, of the wrong kind or outside its stated range (a quantity's unit keeps E123, E140 or E141) |
| E413 | calculator | A calculator cannot answer inputs it accepts: the formula has no finite answer for them, or a time or memory limit was reached |
| E421 | meaning | Chained models form a cycle |
| E422 | meaning | A chain's member model is itself a chain, names an `experiment` its model lacks, names none where its model has them, or names one where its model is solved once; a link names a member, metric, decision or parameter its chain lacks, or both or neither of `metric` and `variable`; a link's value is not one value: the upstream experiment has several scenarios or a `search`, or the fed parameter is set by a scenario of the member it feeds, varied by a downstream `search`, or fed by two links |
| E430 | study | A surrogate's run budget is below the larger of 5 per input and 10 |
| E431 | load | A surrogate's refit does not reproduce its stored validation numbers to a relative 1e-9 |

### Statistic definitions (Specified for `agent` and `system_dynamics`)

Metric names follow spec 1: `<component id>.<measure>.<statistic>`.

| Domain | Measures | Unit | Kind |
| --- | --- | --- | --- |
| `agent` | `<population>.<state>`: agents in that state | `1` | number |
| `system_dynamics` | `<stock>.value`, `<flow>.value`, `<auxiliary>.value` | `1` (per `time_unit` for a flow) | number |

Statistics, each from `warmup` (0 when absent) to the end, over the values at every step, the end included.
The record interval only thins the curve, so it changes no statistic, and a pulse between two records is counted (#808):

| Statistic | Definition | Unit |
| --- | --- | --- |
| `final` | the value at `length` | the measure's |
| `max`, `min` | the largest and smallest value at a step | the measure's |
| `time_of_max` | the time of the first step at which `max` is reached, from the run's start | `s` |
| `mean` | the time average by the trapezoid rule over the steps | the measure's |

The `timeseries` table holds each measure at every `record_interval` from 0 to `length` inclusive.
Rows follow spec 1's order: scenario, replication, component order, then each component's measures in the order above.
For an agent population the measures follow its `states`; `metrics_from` names `states`.

### Agent-based models (Specified, well-mixed)

| Type | Settings | Behaviour |
| --- | --- | --- |
| `population` | `count` (integer ≥ 1), `states` (array of identifiers, at least one), `initial` (object: state to integer, summing to `count`) | `count` agents, each in one state, mixing uniformly |
| `transition` | `population` (id), `from`, `to` (states of it), `rate` (rate quantity or `$param`), optional `contact` (a state of the same population) | Moves agents from `from` to `to` at hazard r = `rate`, or `rate` × (agents in `contact`) / `count` when `contact` is given |

- **One step.** The hazards are computed from the counts at the start of the step.
  Each agent in a state with transitions leaves it with probability 1 − exp(−H Δt), where H is the sum of the hazards out of that state (competing risks).
  If it leaves, it takes transition i with probability rᵢ / H.
  All moves apply together at the end of the step.
- **Steps that are too long (#806).** The hazards are held for a whole step, so a fast epidemic grows too fast at a long one: 5,000 agents with rates of 1.5 and 0.5 per day peak at about 1,911 with steps of a day, and at 1,519 in the mean-field limit.
  - W207 warns when the model loads if the sum of the rates out of one state, times the step, can pass 0.1; a rate with a `contact` counts in full, as when every other agent is in that state, and of contacts with several states the fastest one counts, since the shares add up to 1.
    It is judged at the parameters' values and in every scenario the experiment runs.
  - It suggests the model's own step divided by 2, 4 or 5 times a power of ten, or by 10, the first that brings the product to 0.1 or less.
    At that step the epidemic above peaks within 3% of the mean-field limit ("Benchmarks").
  - A new model takes its step from its rates: when the edits give an `agent` model its first transitions and an experiment still has a new project's step of 1 d, which the same edits do not set, it becomes the step W207 suggests, when that is a thousandth of a day or longer; for faster rates it stays 1 d and W207 warns.
    Any other step is never changed.
  - Each scenario is also run twice with chance left out, at its step and at half of it, and compared as in a system dynamics run (#1033): the same rules, with every population enlarged to about 10^12 agents and one draw for how many leave a state.
    When a key number moves by more than 3% of its measure's size, and by at least half an agent (or 1% of a population of fewer than 50), the run's `warnings` hold W212 with both values and a shorter step.
    The run at the model's step is made twice, and a measure whose curve differs between the two is left out: chance decides it however many agents there are, as which of two equal opinions wins.
    A move counts only when four more sets of draws show it too.
    The check takes four times the steps of one replication, and up to 20 times for a run that gets W212, whatever the number of agents.
    The limit is 3% and not 1%, since halving the step that W207 suggests moves the peak of an epidemic by up to 2.9%.
    What only a small population shows, such as an epidemic that dies out by chance, is not covered.
  - The range over the replications covers chance, not the step, and the label says so.
- **Whole-array steps (#1033; owner decision of 2026-12-26, `docs/decisions/2026-12-26-whole-array-steps-in-numpy.md`).** The agents of a replication are one NumPy array of states, and a step works on the whole of it.
  The draws are the same and in the same order as when each agent was a Mesa agent of its own, so a seed gives the same counts; a run of 10,000 agents over 1,000 steps takes about 0.3 s.
  Mesa still holds the model and its generator.
- **Randomness.** One Mesa model per replication, its generator from the stream key `<seed>:<replication>:@agents` (spec 1's scheme; `@agents` cannot be a component id, so it never collides with one).
  Draws are taken in component order of the populations, then in agent creation order, two per agent that can move: one for whether it leaves and one for which transition.
- **Python.** Mesa 3.5 needs Python 3.12 or later, so Ithax's minimum becomes 3.12 and 3.11 leaves the CI matrix (#232; applied to `pyproject.toml`, CI and `CLAUDE.md` in their own change).
- **Phase 3:** spaces (grid, continuous, network) and movement rules.

### System dynamics (Specified)

| Type | Settings | Behaviour |
| --- | --- | --- |
| `stock` | `initial` (expression), optional `can_be_negative` (true or false, format 0.22, #818) | A level, integrated from its flows; `initial` is evaluated once, before the first step. `can_be_negative` says that a value below zero is meant, such as a debt; it changes no number |
| `flow` | `from`, `to` (stock ids, either may be `null` for outside the model), `rate` (expression, per `time_unit`) | Drains `from` and fills `to` |
| `auxiliary` | `equation` (expression) | A named value computed each step |

- **Expressions** (a string that Ithax parses itself, never with `eval`):
  - Operands: numbers in spec 1's JSON number grammar; the ids of stocks, flows and auxiliaries; parameters written `$id`; and `time`, in `time_unit` from 0.
    `time` and the function names are reserved identifiers (E112) in this domain.
  - Operators, loosest first: `+` and `-`; `*` and `/`; unary `-`; `^`, which binds to the right.
    Parentheses group.
  - Functions: `min(a, b)`, `max(a, b)`, `exp(a)`, `ln(a)`, `abs(a)` and `if_then_else(c, a, b)`.
    The condition `c` is one comparison, `<`, `<=`, `>`, `>=`, `==` or `!=`, between two expressions; comparisons appear nowhere else.
  - Errors: an unknown name is E403, a syntax error E404 (nesting deeper than 32 levels of parentheses, calls, unary minus and powers included: parentheses, calls, unary minus and powers each run at 32 when nested bare, while operators at each level, such as a product of sums, can reach E411 from about 20 levels, as the E411 row says), and a loop in what must be evaluated before it is known is E405.
    Two graphs are checked.
    (1) In each step, a flow's `rate` and an auxiliary's `equation` may not need themselves, directly or through other flows and auxiliaries; a stock's value is known at the start of the step, so a stock breaks such a loop.
    (2) Before the first step, stocks' `initial` expressions, and the flows and auxiliaries they name, are evaluated in dependency order; there no stock is yet known, so any loop through `initial` expressions is E405, stocks included.
  - Not in Phase 2: lookup tables and delays (Open).
- **Engine.** The adapter writes the model as XMILE 1.0 in `engine/`: on both benchmarks PySD's results from XMILE equal its results from Vensim `.mdl` exactly (#278, `spec-5-pysd.md`).
  PySD translates and runs it with `run(time_step=…, saveper=…)`.
  Never pass the step through `params`: PySD 3.15.0 ignores it there, as 3.14.3 did in the trial.
  PySD integrates by Euler only, so the answer depends on `time_step`, which the label states.
- **Steps.** The adapter runs the model in steps, `dt` 1, so every time PySD keeps is a whole number and its float tolerance on times never drops a record, however long or fine the grid; a flow is reported per `time_unit` and moves its stocks through a hidden flow of its amount in one step (review of PR #486).
- **Steps that are too long (#805).** Euler can be far off, or unstable, at a step that validates.
  So each scenario is run a second time at half its step, and the two are compared by their key numbers: every measure's `max`, `min`, `final` and `mean`, not `time_of_max`, which moves with the grid.
  - When a key number moves by more than 1% of its measure's size (the largest absolute value the measure reaches at half the step), the run's `warnings` hold one W212.
    It gives both values for the three measures that moved furthest, how many more moved, and a shorter step.
    A difference below 1e-12 of the largest thing a measure adds up (the terms of its sum, or the amounts a stock's flows move in a step) is rounding and is not counted.
    The results stay those of the model's own step.
    Euler's error is about twice the move, so a run without W212 is as a rule within about 2% of what a very short step gives; what neither run sees, such as an event between two steps that depends on a stock's level, is not covered by that.
  - A pulse shorter than half the step can fall between two steps, where neither run sees it (#1024).
    So the times at which each flow's and auxiliary's comparisons with `time` change are read from the expressions, where both sides are straight lines in `time` made of numbers and parameters.
    When no half step falls between two such times that follow each other, or at the one time of an `==` or `!=`, W212 names the component, the scenario and the times.
    For a stretch it suggests a step that puts ten in it; for a single time, which lasts one step however short the step is, a start and an end, also when a step falls on it and halving moves the numbers; a shorter step is then named too, for a time that only guards the rest of the expression.
    Two times that differ only by rounding (1e-9 of the later one) are one time.
  - Not covered, so such a pulse is still missed without a word: times that depend on a stock; a pulse made by two components together, or by comparing a component that follows `time`; `time` inside a function, such as `abs(time - 1)`; and one instant written with `<` and `<=`.
  - A model that switches in time does not warn when its key numbers agree, however its values jump.
  - When the run at half the step stops with E409, W212 says so, with that issue's message; when nothing else moved it points to the expression, not to a step.
  - The step suggested divides the model's own by 2, 4 or 5 times a power of ten, or by 10, so `length` and `record_interval` stay whole numbers of steps.
    It is sized so that Euler's error, which falls as the step does, comes within 1%, with a quarter to spare, and is at most 100 times shorter (a step for a pulse can be shorter still).
    When a stock swung above and below its balance, further each step, it is sized so that the stock changes by about a tenth of itself in a step.
  - The second run takes twice the steps, so a run does three times the steps.
- **A stock below zero (#818).** Nothing stops a stock at zero, since a debt or a temperature may pass it.
  So the run notes, for each stock without `can_be_negative`, the first step at which it is below zero, by more than 1e-9 of the largest size it has had until then (less is rounding).
  Every step counts, not only the records.
  The `below_zero` finding (spec 4) names the stock and the time.
- **Models the engine cannot take.** Validation bounds an expression's nesting (E404 past 32 levels), but PySD's parser and Python's compiler have limits of their own that a model within the bound can still reach: a very long sum, a long chain of components that each need the next, or nesting with operators at every level, such as a product of sums.
  Such a run stops before its first step with E411, an issue that names the component when it is known, never an engine error.
- **Values that are not finite.** A division by zero, the logarithm of 0 or less, an exponential beyond the floats, or a negative number to a power that is not whole (a complex value) stops the run with E409, naming the component and the time of the step where the value first appears, whether or not that step is a record time.
  This holds for every value the run computes: a stock's initial value, every auxiliary at every step (whether or not a flow uses it), a stock carried beyond the floats by its flows, and a value inside an expression that `min`, `max`, `abs`, a comparison or a division would otherwise hide (`if_then_else((0 - 8) ^ (1 / 3) > 0, 1, 0)` is E409, never a result).
  Time in an expression is the grid time correctly rounded, from the exact step.
  When a stock's last changes alternated in sign and each was larger than the one before, the cause is the step and not an expression: E409 then says that the step is too long, at `/experiments/<n>/time_step`, and suggests one (#805).
  It takes three such changes to tell, so a run that stops sooner keeps the message about the expression, whose hint names the step too.
  A parameter an expression names whose value, or a scenario's value for it, no float holds is E123 at load; a parameter no expression names is never read.
- **Warnings.** PySD 3.15.0 raises one, a chardet `DeprecationWarning` on import.
  Ithax's tests turn warnings into errors, so the adapter filters exactly this one, by message and module, and a test shows that nothing else is raised (#278, #706).

### Physical systems (Specified)

From the research, the CI trial (#228, run 43938942488 at head `e94ef9b`), the FMU's contents (#277) and #236 (`spec-5-openmodelica-fmu.md`):

- Component types name Modelica Standard Library 4.1.0 classes from a fixed catalogue: translational, rotational, electrical and lumped thermal elements.
  Each setting is the class's parameter with its unit; initial values are settings.
- Connections are undirected, between connectors of the same kind (E406).
- The adapter writes `model.mo` and a `.mos` script that sets `--fmiFlags=s:cvode` and calls `buildModelFMU(..., version = "2.0", fmuType = "cs", platforms = {"static"})` with every argument stated, since the API's defaults (`fmuType = "me"`, `platforms = {"static"}`) differ from the user's guide.
  Without the flag, the trial's FMU stepped with forward Euler at the communication step (largest error 3.87e-2 m at 0.01 s); with it, CVODE (relative tolerance 1e-6) gave 2.08e-7 m.
  The label names CVODE and its tolerance.
  FMUs are cached in the project, keyed by the generated file's SHA-256 and the OpenModelica version.
  FMPy runs the FMU only in the run worker.
- The mass–spring–damper benchmark of the export passes when x stays within 1e-5 m of the closed form over 10 s at a communication step of 0.01 s, with CVODE.
- **What an FMU contains** (#277).
  The CVODE FMU carries SUNDIALS 5.4.0 (`libsundials_cvode.so.5`, `libsundials_nvecserial.so.5`) beside the model library, found through `RUNPATH $ORIGIN`, so it runs where OpenModelica is not installed (CI runs 43938942488 and 44013052146).
  It carries no licence or notice file.
  A template or package that ships an FMU adds SUNDIALS's BSD-3-Clause `LICENSE` and `NOTICE` and the OpenModelica runtime's notice to its notices.
- **Installation** (#236).
  OpenModelica is installed on request.
  The plan is an add-on from conda packages (M51, spec 9), once a trial there matches the benchmark, as a reading that keeps #236's "on request"; until then, with documented apt steps for Linux and WSL 2 (native Windows steps are M27's to write), and needs a C toolchain.
  Without it, physical models run only from FMUs Ithax built and cached.
  A project accepts only FMUs Ithax built: an FMU from elsewhere is native code from a third party.

**To be added before M25 starts** (the study of Modelica tools, 2026-12-25, `docs/research/council-2026-12-25/coverage/tools-modelica.md`).
Each issue holds its known answers:

- Inputs that change with time, and `degC` for a temperature (#932).
- A model that cannot start says why, in the user's words, and "start at rest" is offered (#934).
- A run repeats itself at a tighter tolerance, and a study builds the FMU once (#935).
- A physical model saved as an FMU (#937).
  FMUs from elsewhere stay refused (#236).

Signals, a simple controller and events (#933) follow in M42.

### Multibody (Specified, #231)

On MuJoCo, after a trial matched the pendulum benchmark to about 1e-11 (`spec-5-mujoco.md`).
Project Chrono is left for Phase 3, for vehicles and contact-rich models (#231, option C kept open; its CI pendulum passed one setting of twelve, `spec-5-chrono.md`):

| Type | Settings |
| --- | --- |
| `body` | `mass` (kg), `inertia` (three kg·m² values about the centre of mass; a point mass uses small values, the benchmark 1e-12), `centre` (three m values in the body frame) |
| `joint` | `kind` (`hinge` or `slide`), `parent` (body id, or `world` for the fixed frame), `child` (body id), `anchor` (three m), `axis` (three numbers), optional `initial`, `stiffness`, `damping` |
| `world` | `gravity` (three m/s² values, default 0, 0, −9.80665) |

`world` is reserved in this domain: no component may use it as its id (E112, as spec 1 reserves `model`), so `parent: "world"` always means the fixed frame and never a body.
Joints form a tree from `world`: every body is the `child` of exactly one joint, and no joint chain returns to a body above it (E408; closed loops are Phase 3).
The adapter writes MJCF in `engine/`; the integrator is `RK4` at `time_step`.
Metrics `<joint>.position`, `<joint>.velocity`, `<body>.x`, `.y`, `.z`, with the statistics above.
Contacts, closed loops, conveyors and vehicles: Phase 3.

## People in models

From `spec-5-people-engines.md`, `spec-5-people-methods.md` and `spec-5-transitive-licences.md`; the phases are #237's.

- **(a) Workforce in process models (Specified, #237; M24).** Spec 0 and the Phase 2 table hold "people and workforce models", so two settings come in Phase 2 as spec 2 extensions, a model format change that only adds, each with a benchmark:
  - a learning curve on `server`, Crawford's unit form: the n-th unit's service time is the first unit's × n^b, b = log2(learning rate); built as a server's `learning_rate` (#781; spec 2 "Learning curve");
  - absenteeism on `resource_pool`: each unit is absent for a shift with probability p, drawn from the pool's stream; mean available capacity = capacity × (1 − p); built as a pool's `absenteeism` (#782; spec 2 "Absenteeism").

  Fatigue and skill matching: Phase 3 (no published model chosen).
- **(b) Crowds and pedestrians (Phase 3, #237).** JuPedSim 1.4 is the candidate, after a legal check, next to spec 6's geometry.
  In the trial, door flows were 0.979 to 1.185 persons/(m·s) with default settings and 1.616 to 1.839 with a time gap of 0.5 s, against 1.2 to 1.8 published (Seyfried et al. 2008), for doors from 1.0 to 2.0 m; a 0.8 m door jammed.
  Its wheel compiles in CGAL packages under GPL-3.0-or-later (Boolean_set_operations_2, Triangulation_2, Surface_mesh; read from its source, #279), not only the LGPL its metadata states, and carries no notice for pybind11 (BSD-3-Clause).
  It needs 2D geometry (spec 6).
  Mesa stays for agents that are not walking.
- **(c) Biomechanics (Phase 3, #237).** OpenSim 4.6 ran the pendulum benchmark to a relative 2e-11.
  Its wheel holds no licence file.
  It bundles Ipopt 3.14.16, which is EPL-2.0 with no Secondary License named, so OpenSim runs as a separate worker process; MUMPS (CeCILL-C) and METIS (Apache-2.0) are read again at OpenSim's own versions before Phase 3 (#279).
- **(d) Ergonomics and human reliability (#238; M24).** Calculators under the guide's rule 7, each citing its formula and a published worked example.
  They are stateless and store nothing in a project (#430, judge decision of 2026-12-06, `docs/decisions/2026-12-06-studies-surrogates-calculators.md`; "Service and MCP"):
  - NIOSH revised lifting equation: public domain (NIOSH Applications Manual, 1994).
    Ithax computes by the formulas, as the manual says (#238): example 1 gives 16.03, 14.31, 34.93 and 24.68 lb, and the test checks each within 2% of the printed limits (16.3, 14.5, 35.1, 24.6 lb), which come from rounded tables.
  - NIOSH, the inputs (#779): the manual's two unit systems, `metric` (cm, kg) and `us` (in, lb), as plain numbers, since each has its own constants and neither is an exact conversion of the other.
    The limit is worked out at the origin, and at the destination when its horizontal distance is given.
    Each limit takes the height of its own end; a destination without a limit of its own that is higher than the hands may reach makes the origin's limit 0, since the lift has no other place to say so.
    The frequency table is interpolated linearly, and gives 0 above the last frequency it allows.
  - SPAR-H: NUREG/CR-6883.
    Ithax applies the adjustment by the worksheets' rule, only with three or more negative factors (#238), so example 2 gives 6.40E-5.
    The two printed discrepancies are recorded beside the test: example 2 prints 6.41E-5 (the adjustment applied with no negative factors), and example 1 prints 0.81 where the formula gives 0.8016.
    The inputs (#779) are a `diagnosis` part, an `action` part or both, whose probabilities are added (at most 1); each of the eight factors is a level of the at-power worksheets (Appendix A) or a number, and nominal when left out.
    A part's probability below 1.0E-5, the lower bound the report suggests, is raised to it, and the answer says so.
  - HEART, RULA and REBA: held until a lawyer confirms that Ithax may ship their scoring tables (#238).
    NIOSH and SPAR-H, US government works, go first.
  - Excluded: MTM and MOST (proprietary); users enter their own standard times.

## Reliability and maintenance

From `spec-5-reliability.md`; M24.
**Specified.**
The calculators are stateless, at `POST /v1/calculators/{kind}` (#430, judge decision of 2026-12-06, `docs/decisions/2026-12-06-studies-surrogates-calculators.md`; "Service and MCP"):

- **Life-data fitting.** `scipy.stats` `fit` with `CensoredData` (right-censored), in the calculators' child process ("Service and MCP"), for the spec 1 families `exponential`, `weibull`, `lognormal` and `normal`, as `src/ithax/model/fit.py` fits them today: `floc = 0` for `exponential`, `weibull` and `lognormal`, whose location is a threshold that life data starts from, and a free location for `normal`, whose location is its mean.
  The calculator `life_data` (#780) takes the `unit` of the times, a list `failed` of times to failure and a list `removed` of the times of units that had not failed when last seen, and gives each family's spec 1 fields, its log-likelihood and its AIC, the best first (a mean or deviation too large for a number is left out, and the family still compared); the exponential's mean is its closed form, the total time over the failures (NIST 8.4.1.2).
  Times of which none is longer than the first failure are E412, since no two-parameter family has a maximum there.
  It extends spec 3's distribution fit, and its result can fill a `failure` block's `time_to_failure`.
- **Block diagrams.** Calculators for nested series, parallel and k-out-of-n blocks, from each block's reliability, or from its MTTF and MTTR for steady-state availability A = MTTF / (MTTF + MTTR).
  A diagram that does not reduce by those steps is E410 (NIST 8.1.8.6): a block or a group drawn in two places.
  The inputs (#780) are a list of `blocks`, each a `reliability` or an `mttf` with an `mttr`, alike for all, and a list of `groups`, each a `kind` (`series`, `parallel` or `k_of_n` with `needed`) `of` blocks and other groups; the one group that no other holds is the system.
  The answer gives the probability that it works and, to its own digits, that it does not.
- **Redundant units.** `redundant_mttf`: of n alike units with one constant failure rate λ, all running from the start and none repaired, at least k must work.
  The mean time to failure is (1/λ) Σ 1/i for i from k to n (Rausand, chapter 4).
- **Fault trees.** `faultree` 0.4 (BSD-3-Clause, in the calculators' child process), for AND, OR and k-of-n gates: the exact top-event probability and the minimal cut sets, with the rare-event approximation and the cut-set upper bound shown beside them.
  The calculator `fault_tree` (#780) takes a list of `events`, each with its `probability`, and a list of `groups` as the block diagram does, each `and`, `or` or `k_of_n`; an event or a gate may be under several gates.
  At most 100,000 combinations of events are tried, by their size, and 1,000 cut sets listed; past either the answer says up to which size the list is whole, since a larger set that is missing may be the most probable, and gives neither the approximation nor the bound, which need every cut set.
- **Limits.** Life-data fitting, fault trees and the inventory calculators that stockpyl answers run in a child process of the service, limited to 20 seconds and 1 GiB (proposed), since they iterate or grow faster than their input; past a limit the calculator gives an issue and no answer (#778).
- **Maintenance-policy comparison (#239; M19).** The `failure` and `schedule` blocks cannot renew a unit before it fails, so `failure` gains optional settings: a preventive replacement interval or age, with its own duration.
  It is a spec 2 and model format change that only adds, built with D13's failure process per unit at M19 (#357; spec 2 "Failure per unit and preventive replacement").
  Its test against the age-replacement cost-rate formula waits for a published worked example, still to be found; until then the benchmark `failure_preventive` checks its availability by renewal-reward.

## Inventory

From `m24-calculators.md`; M24 (#630; owner decision, 2026-12-17, `docs/decisions/2026-12-17-planning-workbench.md`).
**Specified.**
Stateless calculators on the same routes.
The three closed forms are worked out in the service; the other three are answered by stockpyl (MIT) in the limited child process of "Reliability and maintenance" (Limits).
Costs and quantities are plain numbers; every rate, cost and time is over one period, the same throughout one calculation.

- **Economic order quantity** (`order_quantity`): the order size that balances the fixed cost of an order with holding stock.
  A closed form.
- **Newsvendor** (`newsvendor`): the order for one period of normal demand, from the cost of an item left over and of one short.
  A closed form.
  A best stock below 0 is E412: the normal does not suit a demand so wide around its mean.
- **(r, Q)** (`reorder_point`): the reorder point and order quantity under normal demand and a fixed lead time, by the expected-inventory-level approximation, which the answer names.
  Inputs for which it gives none, such as an order so dear that every cycle may end short, or a shortage so dear that about one cycle in 10⁹ or fewer may, are E413.
- **Safety stock for a service level** (`safety_stock`): z·σ·√L above the mean demand of the lead time, where z is the normal quantile of the share of cycles without a shortage.
  A closed form.
- **Lot sizing** (Wagner–Whitin; `lot_sizing`): the cheapest order periods for a demand known period by period, at most 200 periods.
- **Guaranteed-service safety stock** (`service_times`): where to hold stock in a tree of at most 50 stages, each quoting the next a service time.
  The inputs are `stages`, each with its processing time and holding cost, the time its outside supplier quotes, and where it serves customers their demand's deviation and the longest they wait, all times whole periods; `links`, each `from` a supplier `to` its customer; and one safety factor.
  Links that do not join the stages into one tree are E412.

## Statistics, quality and money

From `m36-statistics.md`; M36 (#905; `docs/decisions/2026-12-25-m36-calculators.md`).
**Specified.**
Stateless calculators on the same routes.
An `answer` holds `not_shown` beside its `values` and `tables`: a list of sentences that say what it does not show, some of them drawn from the data given, and empty for the calculators of M24.

- **Comparing groups** (`compare_groups`): do two to 20 groups, of at least two measurements each, have different means?
  The inputs are `groups`, each a `name` and its `values`; `spread`, `own` (each group its own, Welch's test with Games–Howell intervals for the pairs; the default) or `same` (one-way analysis of variance with Tukey's intervals); a `confidence` in percent, 95 when left out; and, if the user gives it, the smallest `difference` that matters.
  The answer is *yes* when the test, or the interval of a pair, finds a difference (`not_shown` says so when only the interval does; *yes, but by less than matters* when every interval lies within `difference`), *no* when neither finds one and every interval lies within `difference`, and *not enough data* otherwise.
  At most eight groups are compared under `own`, whose 28 intervals take most of the time limit on a slow machine (E412).
  Values that do not vary, or by no more than rounding, say nothing of how far chance moves a mean: under `own` a group whose values are all alike is E412, and under `same` only when that is so of every group.
- **Regression** (`linear_regression`): how an `outcome` depends on up to 20 `factors`, each a `name` and its `values`, row by row, by least squares.
  The answer gives each coefficient with its interval and p-value, R², and the residual standard deviation.
  Each column is centred and scaled before the fit.
  An outcome or a factor that is constant, or moved by no more than rounding, is E412, and so is a factor that the others give, when what they leave of it is under 10⁻⁸ of its size or only the rounding of the numbers given; so are fewer rows than one more than the coefficients.
  A factor whose variance the others inflate more than tenfold is named in `not_shown`: its own effect is known only roughly.
  `not_shown` also names the factors that these rows are too few to show an effect of and the ranges outside which no row was, and says so when there are fewer than ten rows a factor.
  A fit that leaves no more than the rounding of the numbers given has no p-value.
- **Control charts**: is a process in control?
  `individuals_chart` takes single measurements in order, `defects_chart` the defects counted on each unit (a c chart), and `defectives_chart` the `defective` pieces among those `inspected` in each sample, which may differ in size (a p chart, whose centre is all the defective pieces over all those inspected, and whose limits each sample has for its own size).
  A point outside three standard deviations is a signal; `rules` adds the other three Western Electric rules of handbook 6.3.2, which flag the point that completes the run, itself beyond.
  A lower limit below 0 of a count or a share is no limit, nor is an upper limit above 1 of a share.
  Single measurements that are all alike, or differ by no more than rounding, say nothing of how far chance moves one (E412); neither do counts when no unit or piece is defective, or every piece is, while equal counts are charted, since their limits come from the mean.
  The answer is *yes*, *no* with the points that signal, or *not enough data* where no point can lie outside: fewer than five single measurements, whatever they are, or samples so small that every share from 0 to 1 is within the limits, or would be whatever the counts (all samples but the smallest hold at most nine pieces together).
  `not_shown` says when the limits rest on fewer than 25 points.
- **Decision tree** (`decision_tree`): the plan with the best expected value.
  The input is a list of `branches`, each `from` a node, with its `name`, an `amount` gained on it, below 0 when it is paid (paid, below 0 when it is gained, where the goal is the least cost), a `probability` when chance chooses it, and the node it leads `to`, if any; and a `goal`, the most gain or the least cost.
  A node's branches all have a probability, which add up to 1 within 10⁻⁶ and are scaled to 1, one of at most 10⁻¹⁵ counting as 0, or none has; the branches form one tree, else E412.
  The answer gives each node's expected value and best branch, and what the best plan may come to with its probabilities.
  Choices whose worth differs by no more than the rounding of numbers worked out before, such as 1/6 or 1 − 0.9999 (10⁻¹⁵ of the amounts it is added up from, each times its probability, and of half of what each branch of chance is worth), are worth the same, and so are totals: the plan takes the first of them and `not_shown` names them.
- **Loan** (`loan`): the level payment for an `amount`, a yearly `rate` in percent, a number of `payments` and how many fall in a year, with the interest paid in all and what is still owed after each payment.
  At a rate of 0 the payment is the amount over their number.
- **Investment** (`investment`): the net present value of `flows`, the first of them now and then one a period, at a `rate` in percent per period; the whole periods, simple and discounted, after which what came in covers what went out and always will, or none, as when nothing was paid; and the internal rate of return where the flows change sign once, looked for between −99.99% and 1,000,000% a period (E413 beyond, with no other value), which is what the money costs where it comes in first.
  A discount rate above 0 and below 10⁻⁹ percent is refused, since the exact sums would take minutes (E412).

`compare_groups` and `linear_regression` are answered by statsmodels (BSD-3-Clause) in the limited child process of "Reliability and maintenance" (Limits); the others are closed forms, and the rate of return one call to SciPy's bracketing root finder, through the one shared helper (guide rule 7).

## Combining engines

**Chaining (Specified, #235; M23).** One model's output becomes another's input: a system model sets the cycle time used by a process model.
From `spec-5-cosimulation.md`:

- **One file** (#235).
  A chain is a model file with `domain: "chain"` that holds its member models and the links between them, so it runs from one file.
  A member is not itself a chain (E422).
  Its keys came at M23, in format 0.18, with a compat test.
- A chain is a directed acyclic graph of models.
  The manager runs them in order, each as an ordinary run with its own adapter, run folder and manifest, so no adapter changes.
  `/v1` shows one chain run that lists its member runs.
- In Phase 2 a link passes a scalar: a metric from the upstream `summary.json` (statistic `mean` for a replicated run) into a downstream parameter, whose unit must fit (E152).
  Time series pass once a downstream domain has a time-varying input (M19's source schedules, or system dynamics lookups).
- A cycle is E421, naming the models: Ithax never iterates whole runs to a fixed point (rule 7).
- **The keys** (format 0.18; #443).
  A chain file has `format_version`, `meta`, `domain: "chain"`, `models`, `links` and optional `run`, and none of a model's keys.
  - `models`: an array of `{id, experiment?, model}`.
    `id` is an identifier, unique in the chain (E111, E110).
    `model` is a whole model file, checked as one, each issue reported under `/models/<i>/model`.
    `experiment` is one of its experiments (E422 otherwise), with one scenario and no `search`, since a link passes one value (E422).
    A model that is solved once, a plan or a routing model, has no experiments, so from format 0.23 its member has no `experiment` (#1159; E100 in an older file).
  - `links`: an array of `{from: {model, metric}, to: {model, parameter}, unit?}`, or, from format 0.23, with `from: {model, variable}`.
    A member that is solved once passes its answer: `"metric": "objective"`, or for a plan the value of one decision, `"variable": "<name>"`, a key of its own since a decision may be called `objective`.
    A decision that has a value for each member of its sets is named as the results name it, `hours[mon]`.
    A plan with `scenarios` passes the answer of the model as written, and one with a `trade_off` its best plan for the main goal (#1159).
    `metric` is a metric of the upstream member with its statistic (`cycle.value.final`, `till.utilization`), whose mean across replications is passed (a link names no statistic: in Phase 2 the mean is implied, and a deterministic run's mean is its one value); `parameter` is a parameter of the downstream member, fed by one link only, set by none of its scenarios and varied by no `search` of its experiment, which would replace the linked value (E422).
  - Fit (E152): a plain-number metric feeds a `number` parameter, a time metric a time `quantity`, a rate metric a rate `quantity`.
    A plain-number metric (every system dynamics and agent measure but `time_of_max`) feeds a `quantity` through the link's `unit`, one of spec 1's units, in which the number is read.
    A metric that has its own unit takes no `unit`.
    An `integer` parameter takes no mean: only a plan's decision of whole numbers feeds one.
    The objective and a decision are plain numbers.
  - A link's `unit` that is not one of spec 1's units, text or not, `null` included, is E152; a link with no unit leaves the key out.
  - A chain loads and validates, each member through its own adapter, issues under `/models/<i>/model`.
    It runs only as a chain run, which the service starts from `POST /v1/projects/{pid}/runs` with no `experiment_id` or `target` (spec 3); a chain file given to a run target directly is E102 at `/domain`, since no engine runs the domain `chain`.
  - Links are objects, not dotted names, so they give no word a fixed meaning and nothing is reserved under E112 (`docs/decisions/2026-12-06-chain-files.md`).
- The downstream `manifest.json` gains `chain_inputs`: each upstream run id, model SHA-256, metric or variable, statistic (`null` for an answer) and value.
  An upstream run is reused when its model and experiment, and Ithax's own code (`code_sha256`, #1019), are unchanged and its `summary.json` can be read.
  - The run manager (#444, `ithax.runs.chain`): a chain run is a run folder of its own, holding the chain file, whose manifest names the engine `chain`, no experiment, and a `chain` record listing the members in order, each with its experiment (`null` for one that is solved once), run id, whether it was reused and its `inputs`, what the links gave it: each `{parameter, member, metric, variable, value, unit}`, with `metric` or `variable` `null` (#1159).
    Before a member runs, each parameter a link feeds is set, in a copy of the member's model file, to the upstream mean: as `"<value> <unit>"` for a `quantity` (the link's `unit`, or the summary's `s` or `1/s`), as the number for a `number`.
    A member with no link into it is reused when a `done` run in the runs folder has the same file bytes and the same manifest record of what decides its results: the experiment, the engine and generator versions, Ithax's version, the format, every `data` file's digest, the fidelity and a search's optimizer.
    A member's refusal or failure fails the chain with that member's issue at its place under `/models/<i>/model`, its message prefixed with the member's id; a cancel reaches the running member, and a member created after the cancel never starts.
    Any other error of the chain run ends it `failed` with E190, or E560 when the disk is full (#812).
    An upstream summary with no finite mean for a link's metric, or that cannot be read, fails the chain with E422 (`docs/decisions/2026-12-15-chain-runs.md`).
    So does a link from a plan without an answer, with the reason: its limits cannot all be met, its goal has no limit, or the search of a routing model found none (#1159).
  - The service (#444; `docs/decisions/2026-12-15-chain-service.md`): `/v1` shows the chain run with its `chain` record and lists each member as one of the project's runs; MCP's `get_run_status` shows the same (spec 3, spec 4).
    Each member reads the project's `data` files when the chain makes it, not when the chain starts, so a file imported between members reaches the later one (the reuse record's digests then differ).
    Stopping the service ends a running chain `failed` with E191, its running member too, as it ends a run (spec 3 "Runs outlive the interface"); the restart check runs before any chain of the project starts, as for a run.

**Stepping together (Phase 3).** Two engines in step need a co-simulation master, which with step control, rollback or loop iteration is a numerical solver (rule 7).
When it starts, it wraps a tool, libcosim through libcosimpy (MPL-2.0) first, after chaining has passed its acceptance row and the tool reproduces the note's two-mass benchmark.
In the trial a Jacobi master with zero-order hold gained energy at every step tried, and a Gauss–Seidel one kept it.

## Design studies (#233; M26, NSGA-II in M20)

A design study wraps any model from any engine.

- **One evaluation** is one ordinary run through the adapter contract, in its own subfolder of `engine/` as spec 2's search does (`study-<n>`), with the study's inputs (parameters with bounds or distributions) set and its outputs (metrics) read.
  So a process model and a physical model are studied through the same interface (trial `trial_same_interface.py`: six study types, identical results in-process and as a separate process).
- **Libraries** (in-process; `spec-5-design-studies.md`; licences in `docs/DECISIONS.md`):

  | Study | Answers | Library |
  | --- | --- | --- |
  | Parameter sweep | How does the result change as one or two inputs vary? | A grid; no library |
  | Designed experiment | Which inputs matter? Space-filling samples | `scipy.stats.qmc` (Latin hypercube, scrambled Sobol); SALib Morris for screening |
  | Sensitivity analysis | How much of the output variation does each input explain? | SALib (Sobol indices with confidence half-widths) |
  | Optimization, one objective | Best inputs within constraints | Optuna TPE as spec 2; `scipy.optimize` (Nelder–Mead, COBYLA) for deterministic models |
  | Optimization, several objectives | The trade-off front | pymoo NSGA-II, as M20 builds it for B1 (#233): pymoo reached IGD 0.0056 on ZDT1 at 20,000 evaluations against Optuna's 0.057 |
  | Uncertainty study | The spread of the result given uncertain inputs | `scipy.stats` distributions sampled with `scipy.stats.qmc` |

- **Seeds.** Each library's seed is the first draw of the stream key `<seed>:0:@study` (outside the identifier pattern, so it cannot collide with a component id).
  Evaluations run one at a time in the library's order, or in a pool whose result does not depend on the pool.
- **Stochastic models.** A study works on means over a set number of replications per evaluation and reports their half-widths, as spec 2's search does.
- **Run time.** A study's evaluation count bounds its time: a 1,024-sample Sobol study is about 5,000 runs.
  The study runs under the run time limit like a search; studies that need more state their budget and the time limit they need.
- **OpenMDAO and Dakota are not used** (#233): Ithax engines give no derivatives, so OpenMDAO would only wrap SciPy's optimizers, and Dakota has no wheel and no Ubuntu binary.
- **Packaging** (#236, #279).
  pymoo and SALib are bundled without matplotlib, which they declare but which the study trials do not need: all three ran with it uninstalled and gave their recorded outputs.
- **Specified (#430, judge decision of 2026-12-06, `docs/decisions/2026-12-06-studies-surrogates-calculators.md`; option S1).** A study is an experiment's `study` object with a `kind` (`sweep`, `design`, `sensitivity`, `optimize`, `uncertainty`) beside spec 2's `search`; a file with both in one experiment is refused with an issue code, and `search` and `searches` load and run as before.
  `study` takes a format minor by spec 1's rule ("Versioning"), with a compat test; on a deterministic experiment it takes no `replications`.
  A study is one run: the run routes and `run_model` and `get_results` serve it with no new route, and cancel, the time limit, the manifest, the remote target and the run list apply unchanged.
  Its results are a `study` section in `summary.json` and one `evaluations` table common to every kind (inputs, outputs, half-widths), which the surrogate fit reads; a kind adds a table of its own only where `summary.study` cannot hold its result.

## Surrogate models (#238; M26)

A surrogate is a fast approximation fitted to results from a slower model (`spec-5-surrogates.md`).

- **Built from a designed experiment.** The user picks inputs (with ranges), outputs and a run budget; the runs come from a `design` study.
- **Method.** Gaussian process regression (scikit-learn `GaussianProcessRegressor`, in-process, processor only): constant × Matern 5/2 with one length scale per input, inputs scaled to [0, 1], `normalize_y`.
  A stochastic model adds a white-noise term, or per-point noise from the replication variance when the design has replications.
  Gradient-boosted trees are not offered for small budgets: with 20 runs and default settings they predicted a constant (Branin Q² −0.029).
  Neural surrogates stay optional.
- **Budget** (#238).
  Default 10 runs per input (Loeppky, Sacks and Welch 2009); a warning below that, and E430 below the larger of 5 per input and 10.
- **Always labelled** (#238).
  Every surrogate result carries the fidelity label `surrogate` and "approximate: surrogate of <model>", with its validation error: the leave-one-out RMSE in the output's unit and as a share of its range, with the run count, and its 95% interval.
  The leave-one-out error is computed by refitting with scikit-learn once per left-out run, never by Ithax's own algebra (rule 7).
  With 20 or more runs, more than 5% of standardised residuals beyond ±3 gives a warning that the error estimate is unreliable.
  The trial found the true error up to 2.1 times the leave-one-out estimate.
- **Outside the trained range** (#238).
  Answered, with the mark "outside the trained range: not validated".
- **Portable and safe** (Specified: #430, judge decision of 2026-12-06, `docs/decisions/2026-12-06-studies-surrogates-calculators.md`; option G1; routes under "Service and MCP").
  Saved as `surrogates/<id>.json` in the project through the strict reader: the source model's SHA-256, inputs with units and ranges, outputs, runs, method, settings, seed, fitted hyperparameters, validation numbers and library versions.
  Rebuilt on load by refitting with the stored hyperparameters, never from a pickle, skops or ONNX file (ONNX could not convert the Matern model, and its RBF standard deviations were wrong in the trial).
  The refit was bit-identical in the trial; a refit that misses the stored validation numbers by more than a relative 1e-9 is E431.

## Service and MCP

Every Phase 2 feature gets its thin `/v1` route and MCP tool at the milestone that builds it, with a parity test (C6); M28 finishes them.
The routes for studies, surrogates and calculators are decided (#430, judge decision of 2026-12-06, `docs/decisions/2026-12-06-studies-surrogates-calculators.md`), and each is built with its milestone:

- **Studies (M26).** No new route or tool: a study is a run.
- **Surrogates (M26).** `POST /v1/projects/{pid}/surrogates` fits one from a `done` run whose `study.kind` is `design` (the run's id, inputs and outputs), read through the run store, so the run's target does not matter; the fit has a time limit.
  `GET /v1/projects/{pid}/surrogates` and `.../surrogates/{sid}` list and show, `POST .../surrogates/{sid}/predict` predicts and `DELETE .../surrogates/{sid}` removes.
  `{sid}` follows the identifier pattern.
  MCP tools: `fit_surrogate`, `predict_surrogate`, `list_surrogates` and `get_surrogate`; a delete tool waits for M28.
- **Calculators (M24).** `GET /v1/calculators` lists the kinds with their input schemas, and `POST /v1/calculators/{kind}` takes `{inputs}` and returns the answer with its formula's citation and `issues` (E410, E412 and E413), never a raised error (spec 3 "Endpoints" gives the fields).
  At most 50 issues are listed.
  Nothing is stored; inputs with units are converted on entry by the model layer's converter.
  A calculator that wraps an engine (`life_data`, `fault_tree`, `reorder_point`, `lot_sizing`, `service_times`; from M36 `compare_groups` and `linear_regression`) runs in a child process of at most 20 seconds and 1 GiB, and is E413 past either.
  `life_data` takes inline times, those of failed units and those of units still running apart, and fitting from a project's data column extends `POST .../data/{file}/fit` with an optional field.
  MCP tools: `calculate` and `list_calculators`.
  Saved inputs (`calculations/<id>.json`) are built only if the owner asks, and would add to these routes.
- The study, surrogate and calculator code goes in packages the import contract of `pyproject.toml` lists, below `ithax.service`; MCP reaches them only through `ithax.service_protocol`.

A chain is one run that lists its member runs (#235).
Component types of the new domains need no new tools: `GET /v1/schema/components/{type}` and the existing edit tools serve them, with the additive changes listed under "New engine adapters".

## Benchmarks

Expected values are closed forms computed by `docs/research/spec-5-trials/benchmarks/expected_values.py` (scipy root finding and special functions, no simulation); the council recomputed each (`docs/research/spec-5-council.md`).
A benchmark is a gate from its milestone.

| Case | Domain | Inputs | Known answer | Pass rule | Source | Milestone |
| --- | --- | --- | --- | --- | --- | --- |
| SIR final size and peak | `system_dynamics` | N 1000, I0 1, β 0.5/d, γ 0.25/d; `time_unit` d, `time_step` 1/64 d, 200 d | final size 797.154100; peak 153.926660 | within 0.5 and 0.25 persons (trial: +0.2171, +0.1434) | Brauer (2008) §2.4 | M23 |
| SIR final size, agents | `agent` | N 1000, I0 10, same rates, `time_step` 0.1 d, 200 d, 100 replications, seed 12345 | final size 800.203968 | mean within 3 standard errors (proposed; the trial ran 30 replications: 796.03 ± 9.18, 0.93 standard errors below) | as above | M23 |
| Predator and prey | `system_dynamics` | per day: α 1/365, β 0.1/365, γ 1.5/365, δ 0.075/365; x0 10, y0 5; `time_step` 0.0365 d, 5,475 d | V = δx − γ ln x + βy − α ln y, constant: −0.010447440 with these per-day rates (−3.813315552 with per-year rates; the time scale is the only change) | largest relative drift over the run below 1e-3 (trial in years at step 0.0001 year: 2.85e-4) | Hirsch, Smale and Devaney (2013) §11.2 | M23 |
| Fast SIR peak, agents | `agent` | N 5000, I0 50, β 1.5/d, γ 0.5/d, `time_step` 0.05 d (what W207 suggests), 30 d, 30 replications, seed 12345 | peak I0 + S0 − (N/R0)(1 + ln(R0 S0/N)) = 1519.0634 | mean within 3%; at 1 d the peak is 1,911 and W207 says so | Brauer (2008) §2.2 | M23f |
| Two-stock cycle | `system_dynamics` | x' = ωy, y' = −ωx, ω = 2π/10 per day; x0 1, y0 0; `time_step` 0.001 d, 20 d | x = cos ωt: peak 1, lowest −1, end 1 | 0.01 (Euler's radius grows as exp(ω²ht/2), 1.004 here); at 0.25 d over 100 d, where Euler gives 114, W212 is raised | Closed form; council review of 2026-12-25, SYS-1 (#805) | M23 |
| A stock that empties | `system_dynamics` | level' = −10 level per day, level0 100; `time_step` 0.001 d, 10 d | level = 100 exp(−10t): end 0, mean 1 | 1e-6 at the end, 1% for the mean; at 0.25 d, where Euler ends at 1.1e9, W212 is raised | Closed form; council review of 2026-12-25, SYS-1 (#805) | M23 |
| Mass, spring and damper | `physical` | m 1 kg, k 4 N/m, c 0.4 N·s/m, x0 1 m, v0 0; `length` 10 s, `record_interval` 0.01 s | x(10 s) = 0.079116024 m; damped period 3.157419417 s | within 1e-5 m over 10 s (FMPy on a hand-written FMU at relative tolerance 1e-8: 8.63e-7 m; OpenModelica's CVODE FMU at its tolerance 1e-6, step 0.01 s: 2.08e-7 m, CI run 43938942488) | Thomson and Dahleh (1998) §2.6 | M25 |
| Pendulum, 10° and 90° | `multibody` | L 1 m, g 9.80665 m/s², 1 kg with inertia 1e-12 kg·m², RK4, `time_step` 1 ms, 30 s | T = 2.010235893 s and 2.368246346 s | relative 1e-6 (MuJoCo: about 1e-11) | Thornton and Marion (2004) §4.4 | M25a |
| Branin | studies | Optuna TPE, 200 evaluations, seed 1 | 0.397887 | within 0.01 (trial: 0.399147 to 0.399725 over three seeds) | Surjanovic and Bingham | M26 |
| ZDT1, 30 variables | studies | pymoo NSGA-II, population 100, 20,000 evaluations | front f2 = 1 − √f1 | IGD below 0.01 (trial: 0.00555, 0.00564) | Zitzler, Deb and Thiele (2000) | M20 |
| Ishigami sensitivity | studies | a 7, b 0.1, SALib Sobol, N 1024, fixed seed | S1 0.3139, 0.4424, 0; ST 0.5576, 0.4424, 0.2437 | each within 0.05 (trial at N 1024: largest error 0.0079) | OpenTURNS use case (Ishigami and Homma 1990) | M26 |
| Surrogates of known functions | surrogates | Branin, GP, 40 runs; Borehole, GP, 80 runs; 1,000 held-out points | Q² ≥ 0.995 (Branin); Q² ≥ 0.999 and normalised RMSE ≤ 0.005 (Borehole); 95% coverage ≥ 0.90; held-out RMSE ≤ 2.5 × the stated error | as stated, each below the worst of ten designs in the trial | Surjanovic and Bingham; `spec-5-surrogates.md` | M26 |
| Weibull, right-censored | reliability | NIST 8.4.1.3 data, `floc = 0` | η 606.5280, β 1.7208 | four significant figures | NIST/SEMATECH e-Handbook 8.4.1.3 | M24 |
| 1-out-of-2 MTTF | reliability | λ 0.001 per hour, both units | 1500 h | exact to 1e-9 | Rausand, Example 4.9 | M24 |
| Series and parallel block diagram | reliability | 0.95, 0.90 in series with 0.80 ∥ 0.80; 2-out-of-3 at 0.9 | 0.8208; 0.9720 | exact to 1e-12 | formulas: NIST 8.1.8, Rausand ch. 4; inputs chosen here | M24 |
| Availability | reliability | one unit, MTTF 100, MTTR 25; two in parallel | 0.8; 0.96 | exact to 1e-12 | formula as above; `benchmarks/failure` | M24 |
| Fault tree | reliability | safety function of Lundteigen and Rausand, q 0.05, 0.01, 0.10 | exact 0.027005725; its five published cut sets | exact to 1e-12 | cut sets: Lundteigen and Rausand ch. 5; probabilities chosen here | M24 |
| Learning curve, 80% | workforce | first unit 1000; units 1, 2, 3, 4, 5, 10, 50, 100, 500, 1000 | 1000, 800, 702, 640, 596, 477, 284, 227, 135, 108 | equal after rounding to whole numbers | ICEAA learning-curve table | M24 |
| NIOSH lifting equation, example 1 | ergonomics | NIOSH Applications Manual (1994), example 1 | formulas: 16.03, 14.31, 34.93, 24.68 lb | each within 2% of the printed 16.3, 14.5, 35.1, 24.6 lb | NIOSH Applications Manual (1994) | M24 |
| SPAR-H, examples 1 and 2 | human reliability | NUREG/CR-6883, examples 1 and 2 | 0.8016; 6.40E-5 by the worksheets' rule | equal to three significant figures; the printed 0.81 and 6.41E-5 are recorded beside the test | NUREG/CR-6883 | M24 |
| Economic order quantity | inventory | fixed cost 8, holding cost 0.225, demand rate 1300 | Q 304.05; cost 68.41 | equal after rounding to two decimals | Snyder and Shen (2019), Example 3.1 | M24 |
| Newsvendor, normal demand | inventory | holding 0.18, shortage 0.70, demand N(50, 8) | 56.60; cost 2.00 | equal after rounding to two decimals | Snyder and Shen (2019), Example 4.3 | M24 |
| (r, Q), expected-inventory-level approximation | inventory | holding 0.225, shortage 7.5, fixed 8, demand 1300 with sd 150 a year, lead time 1/12 year | r 213.97, Q 318.59; cost 95.45 | equal after rounding to two decimals | Snyder and Shen (2019), Example 5.2 | M24 |
| Lot sizing, Wagner–Whitin | inventory | demand 90, 120, 80, 70; fixed 500, holding 2 | order 210 in period 1 and 150 in period 3; cost 1380 | exact to 1e-9 | Snyder and Shen (2019), Example 3.9 | M24 |
| Safety stock for a service level | inventory | weekly demand N(400, 80), lead time 2 weeks, 95% | reorder point 986 | within 1 (the lecture rounds z to 1.65) | MIT 15.760B (2004), lecture 6 | M24 |
| Guaranteed-service safety stock on a tree | inventory | the four stages of the example | service times 0, 0, 0, 1; cost 8.2779 | equal after rounding to four decimals | Snyder and Shen (2019), Example 6.5 | M24 |
| Two groups, each its own spread | statistics | the assembly times of 7.3.1 | t² = 2.2694², 15.5 degrees of freedom | equal after rounding as printed | NIST/SEMATECH e-Handbook 7.3.1 | M36 |
| Three groups, one spread | statistics | the resistances of 7.4.3.3 | F 9.59, p 0.00325 | equal after rounding as printed | NIST/SEMATECH e-Handbook 7.4.3.3 | M36 |
| Tukey's intervals | statistics | the four groups of 7.4.3.6 | six intervals, the first 0.29 to 4.47 | equal after rounding as printed | NIST/SEMATECH e-Handbook 7.4.7.1 | M36 |
| Games–Howell intervals | statistics | three groups of five, means 6, 9, 6, variances 4, 1, 0.5 | −0.0861 to 6.0861, ±3.0903, 1.3978 to 4.6022 | equal after rounding as printed | Newsom (2026), Post Hoc Test Example | M36 |
| SiRstv | statistics | NIST StRD, five instruments | F 1.18046237440255 | relative 1e-9 | NIST StRD, analysis of variance | M36 |
| Longley | statistics | NIST StRD, 16 years, six factors | B0 −3482258.63459582 and the other certified values | relative 1e-9 | NIST StRD, linear regression | M36 |
| Chart of single measurements | quality | the flow rates of 6.3.2.2 | 45.8159, 50.81, 55.8041; in control | equal after rounding as printed | NIST/SEMATECH e-Handbook 6.3.2.2 | M36 |
| Chart of defects | quality | the 25 wafers of 6.3.3.1 | 4, 16, 28; wafer 24 is outside | exact to 1e-12 | NIST/SEMATECH e-Handbook 6.3.3.1 | M36 |
| Chart of the share defective | quality | the 30 wafers of 6.3.3.2, 50 chips each | .0524, .2313, .4102; wafers 15 and 23 are outside | equal after rounding as printed | NIST/SEMATECH e-Handbook 6.3.3.2 | M36 |
| Decision in two stages | money | the ABC company, a market study for 0.5 | 12.96 with the study, 12.85 without | within 0.01 (the exact value is 12.955) | Trick (1998), Decision Trees | M36 |
| Loan | money | 162,000, 3.875% a year, 360 monthly payments | 761.78; 15,773 paid off after 60 | equal after rounding as printed | CFPB sample form H-24(B) | M36 |
| Net present value | money | 0 now, then the net flows of the ten years of A-94, Appendix B, at 7% | 36.01 | equal after rounding as printed | OMB Circular A-94 (1992) | M36 |
| Payback | money | 27,000 now, the savings of Table 6-3, 3% | period 6 simple, 7 discounted | exact | NIST Handbook 135 (2020), Table 6-3 | M36 |
| Rate of return | money | −70,000; 12,000, 15,000, 18,000, 21,000, 26,000 | 8.7%; −2.1% without the last | equal after rounding as printed | Microsoft, IRR function | M36 |

## Research before building

Done on 2026-11-16 and 2026-11-17 (#104); each item has a note under `docs/research/spec-5-*.md` with Question, Finding, Sources, Decision and Tested.
The CI trials (#228), the CVODE FMU's contents (#277), XMILE through PySD (#278) and the bundled and transitive licences (#279) are done.
Still to do, each before its milestone:

- **M19:** a published worked example of the age-replacement cost rate (#239).
- **M24 and M26:** nothing is left of #234's item 6.
  The calculators' home in a project, and where studies and surrogates live with their routes, were decided on #430 on 2026-12-06 (`docs/decisions/2026-12-06-studies-surrogates-calculators.md`).
- **Phase 3:** MUMPS and METIS at OpenSim's own versions (#279); the legal checks of JuPedSim's GPL CGAL code and of HEART, RULA and REBA's tables, whose primary sources are not yet read (#237, #238); Project Chrono 10.0.0 with a body of physical inertia, if vehicles or contacts need it (#231).

## Owner decisions

Ten blocking questions (guide rule 5) were filed on 2026-11-16 as "Owner decision" issues, each with options and a recommended default.
None was answered by 2026-11-18, so each default applies (`docs/DECISIONS.md`, 2026-11-18):

1. **Q1 (#231): A.** MuJoCo replaces Project Chrono.
   Phase 2 multibody shows plots; the 3D preview, contacts, conveyors and vehicles are Phase 3, where Chrono stays open (C).
2. **Q2 (#232): A.** Ithax's minimum Python becomes 3.12, and 3.11 leaves the CI matrix.
3. **Q3 (#233): A.** No OpenMDAO and no Dakota: `scipy.stats.qmc`, SALib, Optuna TPE, `scipy.optimize`, and pymoo for NSGA-II, here and in M20.
4. **Q4 (#234): B.** Items 1 to 5 are accepted: the format version, parameter units, physical units, deterministic experiments with `search` process-only, and the contract additions.
   Item 6, where studies, surrogates and calculators live and their routes, comes back for a decision when each milestone starts.
5. **Q5 (#235): A.** A chain is one file with `domain: "chain"`, and its members run as ordinary runs, each with its own folder and manifest; `/v1` shows one chain run listing them.
6. **Q6 (#236): A.** The package bundles the pure-Python engines (PySD, Mesa, MuJoCo, FMPy and the study libraries) with their notices.
   OpenModelica is installed on request; only FMUs Ithax built are accepted.
7. **Q7 (#237): A.** Phase 2: the learning curve and absenteeism.
   Phase 3: fatigue, skills, pedestrians and OpenSim.
8. **Q8 (#238): as recommended.** NIOSH by the formulas, tested within 2% of the printed values; SPAR-H by the worksheets' rule, with the printed discrepancies recorded; HEART, RULA and REBA held until a lawyer confirms; surrogates as listed under "Surrogate models".
9. **Q9 (#239): A.** Preventive replacement settings on `failure`, in M19 next to D13.
10. **Q10 (#240): A.** M23 is split.
    M23: system dynamics, agents and chaining.
    M24: reliability, calculators and workforce.
    M25: physical and multibody models.
    M26: design studies and surrogates.
    M27 to M29: Windows through WSL 2, MCP hardening, and the release.
    The build guide's table is renumbered in its own change.

## Acceptance tests

| Test | Milestone | Checked by | Evidence |
| --- | --- | --- | --- |
| Spec 5's research notes, small engine cases and council report exist, and this spec is detailed (B9, F3); the owner reviews it during development | M17 | agent; owner reviews | `docs/research/spec-5-*.md`, the trials in `docs/research/spec-5-trials/` and `docs/research/spec-5-council.md` (#104, #241) |
| Each adapter passes its benchmarks and ships with a template | M23 (agent, system dynamics), M25 (physical), M25a (multibody) | agent | M23: `benchmarks/spec_5/` (`sir_system_dynamics`, `predator_prey`, `sir_agents`, `sir_agents_fast`, `oscillator`, `emptying_stock`), run by `test_spec_5_benchmark` in `tests/benchmarks/test_spec_5.py`; `templates/drug_infusion` and `templates/epidemic_agents`, run by `tests/templates/test_templates.py` |
| A chained model, system model feeding process model, runs from one file | M23 | agent | `tests/runs/test_chain_runs.py`; through the service, `test_a_chain_runs_through_the_service_and_lists_its_members` in `tests/service/test_runs.py`; through MCP, `test_a_chain_of_a_system_dynamics_model_feeding_a_process_model_runs_from_one_file` in `tests/mcp/test_mcp_write_tools.py` |
| A design study optimizes a process model and a system dynamics model with the same interface | M26 (with M20's Pareto search) | agent | |
| The same study interface optimizes a physical system model | M25, which is built after M26 | agent | |
| A surrogate trained on the development machine loads on the low tier, gives the same predictions to 1e-9 of the output range on the same library versions, and its held-out RMSE on fresh runs is at most 2.5 × its stated error | M26 | agent, on a container capped to the low tier; the owner's check on a low-tier machine is listed, not gated | |
| Each calculator reproduces its published worked example, NIOSH within 2% | M24 | agent | `tests/calculators/test_ergonomics.py` (`test_example_1_of_the_manual`), `test_human_reliability.py` (`test_examples_1_and_2_of_the_report`), `test_reliability.py` (`test_the_series_and_parallel_example`, `test_two_out_of_three`, `test_the_availability_of_two_repaired_units`, `test_the_mean_life_of_redundant_units`), `test_fault_trees.py` (`test_the_published_safety_function`) and `test_life_data.py` (`test_the_weibull_example_of_nist`). The block diagram is checked against the published formulas and the fault tree against published cut sets, both with inputs chosen here ("Benchmarks") |
| The learning curve and absenteeism settings pass their benchmarks | M24 | agent | `benchmarks/learning_curve` and `benchmarks/absenteeism`, run by `test_benchmark` in `tests/benchmarks/test_benchmarks.py`; the published unit times in `test_the_unit_times_are_the_published_table` of `tests/engines/process/test_learning_curve.py` |
| Each inventory calculator reproduces its published worked example ("Benchmarks", domain inventory) | M24 | agent | `tests/calculators/test_inventory.py`: `test_the_books_examples`, `test_the_books_plan_and_service_times` and `test_the_lectures_reorder_point` |
| No input makes a calculator raise, and none takes more time or memory than its stated limit ("Reliability and maintenance", Limits) | M24 | agent | `tests/properties/test_calculators_never_raise.py`; `tests/calculators/test_bounded.py` (`test_a_child_past_its_time_is_ended`, `test_a_child_past_its_memory_is_ended`) |
| Every calculator that `GET /v1/calculators` lists is answered through the route and through MCP's `calculate` with the same result | M24 | agent | `test_each_calculator_answers_the_same_through_the_route_and_through_mcp` in `tests/mcp/test_mcp_write_tools.py` |
| A user fills in, runs and reads each calculator in the interface, with its citation | M24 | agent | `ui/e2e/calculators.spec.ts` (`every calculator answers its published worked example`) and `ui/src/calculators/CalculatorsScreen.test.tsx` |
| Each calculator of statistics, quality and money reproduces its published worked example ("Benchmarks") | M36 | agent | `tests/calculators/test_comparing.py` (`test_the_two_processes_of_nist`, `test_the_analysis_of_variance_of_nist`, `test_the_intervals_of_tukey`, `test_the_intervals_of_games_and_howell`, `test_the_certified_analysis_of_variance`), `test_regression.py` (`test_the_certified_values_of_longley`), `test_quality.py` (`test_the_flow_rates_of_nist`, `test_the_defects_of_25_wafers`, `test_the_share_defective_of_30_wafers`), `test_money.py` (`test_the_sample_loan_estimate`, `test_the_net_present_value_of_the_circular`, `test_the_payback_of_the_handbook`, `test_the_rate_of_return_of_five_years_and_of_four`) and `test_decisions.py` (`test_the_market_study_of_the_abc_company`) |
| `compare_groups` answers yes, no or not enough data, and says no only against a difference that matters | M36 | agent | `test_the_verdict` in `tests/calculators/test_comparing.py` |
| Every answer of an M36 calculator says in plain words what it does not show | M36 | agent | `test_an_answer_says_what_it_does_not_show` in `tests/calculators/test_calculators.py`, and `test_what_it_does_not_show...` of each calculator's tests |
| Preventive replacement on `failure` matches the age-replacement cost rate of a published worked example | M19 | agent | Not met as written: no published worked example has been found. `benchmarks/failure_preventive` checks the availability, not the cost rate (#357) |
| Every new adapter runs on the `remote` target; FMUs are built where the run is created | each adapter's milestone (M23, M25, M25a), after M22 | agent | M23: `test_each_m23_adapter_runs_on_the_remote_target_as_it_runs_here` in `tests/runs/test_remote_sshd.py` (CI job `remote`) |
| The bundled engines of spec 5 run on native Windows, and OpenModelica installs there with the documented steps | M27 | agent or owner | |
| Every new feature has its `/v1` route and MCP tool with a parity test; new component types need no new tools | M28 | agent | |
| Agent walkthroughs in the student and business-analyst roles (C1) build and run one model of each new domain built by then: on the Canvas for a domain spec 3 gives a notation, and through an assistant for one shown read-only | M29 | agent | |

## Changes in this version

2026-12-27, version 0.20, M35 closed (#901):

- 2026-12-25, owner decision (#848; `docs/decisions/2026-12-25-native-windows.md`): the M27 acceptance row asks for native Windows, not WSL 2.
- 2026-12-25, the expert council's second round (`docs/decisions/2026-12-25-every-domain-planned.md`; no behaviour changes): "Physical systems" lists what M25 must add before it starts.

2026-12-26, version 0.19, M23f closed (#1047):

- 2026-12-26, agents as arrays and their step (#1033, M23f; `docs/decisions/2026-12-26-agents-as-one-array.md`): "Agent-based models": the agents of a replication are one NumPy array, with the same counts; Steps that are too long, a run is checked at half its step with chance left out.
- 2026-12-26, owner decision, array steps in NumPy (#1033; `docs/decisions/2026-12-26-whole-array-steps-in-numpy.md`): "Agent-based models" says that Ithax steps the agents itself.
- 2026-12-26, which code made a result (#1019, M23f; `docs/decisions/2026-12-26-the-digest-of-the-code.md`): "Combining engines": a member is run again after an update of Ithax, and when its results cannot be read.
- 2026-12-26, a pulse no step sees (#1024, M23f; `docs/decisions/2026-12-26-a-pulse-between-two-steps.md`): "System dynamics", Steps that are too long, reads the times an expression changes at; the 2% is given as a rule, not a bound.
- 2026-12-25, the step of an agent model (#806, M23f; `docs/decisions/2026-12-25-the-step-of-an-agent-model.md`): "Agent-based models" adds "Steps that are too long", with W207 and the step of a new model; the label states an agent run's step; "Benchmarks" adds the fast SIR peak.
- 2026-12-25, a step that is too long, and statistics over every step (#805, #808, M23f; `docs/decisions/2026-12-25-a-run-at-half-the-step.md`): "Statistic definitions" takes `max`, `min`, `time_of_max` and `mean` over every step, not over the records; "System dynamics" repeats a run at half its step, with W212 when a key number moves, and E409 names the step when the values swung further each step; "Benchmarks" adds the two-stock cycle and the stock that empties.

2026-12-26, version 0.18, M23a closed (#1004):

- 2026-12-25, a stock that falls below zero (#818, M23a; `docs/decisions/2026-12-25-a-stock-below-zero.md`): `stock` gains `can_be_negative`, and a run says when a stock without it first fell below zero.
- 2026-12-25, the stock-and-flow diagram and the drawing of agent models (#585, #586, M23a): the "Canvas style" note says they are built.
- 2026-12-25, the stock-and-flow diagram (#585, M23a): the "Canvas style" note says it is built.

2026-12-25, version 0.17, M36 closed (#952):

- 2026-12-25, M36 closed (#952): the acceptance rows of M36 name their tests.
- 2026-12-25, `decision_tree` is built (#950), as "Statistics, quality and money" says.
- 2026-12-25, `loan` and `investment` are built (#950), as "Statistics, quality and money" says.
- 2026-12-25, the three control charts are built (#949): "Statistics, quality and money" says which point a run rule flags, that a share has no limit above 1, which points show nothing of chance and are refused, and when the answer is *not enough data*.
- 2026-12-25, `linear_regression` is built (#948): "Statistics, quality and money" says when a factor that the others give is refused, refuses an outcome that is constant, counts values that differ by no more than rounding as alike (also in `compare_groups`), and says what else `not_shown` names.
- 2026-12-25, `compare_groups` is built (#948; `docs/decisions/2026-12-25-statsmodels-dependency.md`): "Statistics, quality and money" compares at most eight groups each with its own spread.
- 2026-12-25, M36's calculators named with their examples (#947; `docs/research/m36-statistics.md`, `docs/decisions/2026-12-25-m36-calculators.md`): "Statistics, quality and money" is added, with fourteen benchmarks and three acceptance rows.

2026-12-25, version 0.16, M24 closed (#784):

- 2026-12-25, M24 closed (#784): the acceptance rows of M24 name their tests.
- 2026-12-25, the inventory calculators (#630): "Inventory" gives each its kind, says which are closed forms, and states the inputs of `service_times` and the limits of `lot_sizing`.
- 2026-12-25, `life_data` and `fault_tree` (#780): "Reliability and maintenance" states their inputs and answers, and that both run in a child process; "Service and MCP" states its limits.
- 2026-12-25, `block_diagram` and `redundant_mttf` (#780): "Reliability and maintenance" states their inputs.
- 2026-12-25, the learning curve is built (#781, M24): "People in models" (a) names the setting, a server's `learning_rate`, and spec 2's rule; the 80% benchmark is `benchmarks/learning_curve` and the unit times of `tests/engines/process/test_learning_curve.py`.
- 2026-12-25, absenteeism is built (#782, M24): "People in models" (a) names the setting, a pool's `absenteeism`, and spec 2's rule; its benchmark is `benchmarks/absenteeism`.
- 2026-12-25, the calculators' routes and tools, and the first two kinds, `niosh_lifting` and `spar_h` (#779): "Issue codes" adds E412 and E413; "People in models" (d) states their inputs; "Service and MCP" states the request.
- 2026-12-25, M24's calculators named with their examples (#778; `docs/research/m24-calculators.md`): "Inventory" is added, with six benchmarks; "Reliability and maintenance" adds the MTTF of redundant units, which the 1-out-of-2 benchmark checks, and the limits of the calculators that run in a child process, which replaces "in-process"; the acceptance table gains M24's inventory, never-raises, parity and interface rows.

2026-12-24, version 0.15, M23h closed (#748):

- 2026-12-24, stale sentences (#577, M23h; the plan review of 2026-12-17, "Spec fixes"; no behaviour changes): the acceptance table gains the Evidence column that the guide's "Milestones" asks for, filled for M17, M19 and M23; the M19 row says that no published age-replacement example has been found, as "Reliability and maintenance" does; multibody is tagged M25a and the milestones follow the replan of 2026-12-17; `agent`, `system_dynamics` and chaining are marked built at M23, on PySD 3.15; licences are in decision records.
- 2026-12-24, PySD 3.15.0 (#706, M23h; `docs/decisions/2026-12-24-pysd-3-15.md`): "System dynamics" (Warnings) names the one warning it raises, since a run no longer raises pandas's `set_index(inplace=...)` deprecation; E411 and "Engine" name 3.15.0, whose limits, measured again, are the same.

2026-12-17, version 0.14, the Canvas of the new domains (#538; `docs/decisions/2026-12-17-canvas-notations.md`):

- "New engine adapters" points the "Canvas style" column to spec 3, and says a domain without a notation opens read-only; "Model file for the new domains" says the Canvas draws these domains' links from their settings and expressions and stores none; the M29 walkthrough row says where each domain's model is built.

2026-12-17, version 0.13, replan (spec drift):

- #234's item 6 is no longer Proposed: the judge decided it on #430 on 2026-12-06 (studies as an experiment's `study` object and one run; surrogates as `surrogates/<id>.json` with their routes; calculators stateless at `POST /v1/calculators/{kind}`), and the record is `docs/decisions/2026-12-06-studies-surrogates-calculators.md`.
  The warning, "People in models" (d), "Reliability and maintenance", "Design studies", "Surrogate models" and "Service and MCP" say so, and "Service and MCP" lists the routes and tools; "Research before building" no longer lists the item as to do.
  The record is added by PR #550, which merges before this change.
  The 2026-11-18 entry below is history.
- The warning names this version, where it said 0.3.
  The two M26 acceptance rows no longer wait on #234; the study row is split, since M26 is built before M25 (replan of 2026-12-17): a process model and a system dynamics model at M26, a physical model at M25; the surrogate row is checked by the agent on a capped container, with the owner's low-tier check listed and not gated.

2026-12-15, version 0.12, M23 (#444):

- Chain runs in the service (#444): `/v1` and MCP start and show a chain run and list its members; stopping the service ends a chain with E191; each member reads the project's data when it is made (review of PR #525).
  The acceptance row "A chained model, system model feeding process model, runs from one file" passes (`tests/mcp/test_mcp_write_tools.py`, `tests/fixtures/chain_training_shop.json`).

2026-12-15, version 0.11, M23 (#444):

- Chain runs (#444), the run manager: a chain run's folder and manifest, `chain_inputs` on each fed member, the values written into the member's file, reuse of an unfed member (keyed, on review of PR #519, on the data digests and engine versions as well as the file and experiment), and failure, its issue's path and cancel ("Combining engines"; `docs/decisions/2026-12-15-chain-runs.md`).
  The service and MCP follow.

2026-12-14, version 0.10, M23 (#439):

- Agent types (#439): `population` and `transition`, with E402 for states that do not fit, E111 and E110 for a population's states, and E124 for a transition's `population`.
  `count` and `initial` are written out, never parameters; a population's measures are `<population>.<state>` with the stepped statistics; the catalogue's minimums are checked in stepped models (`docs/decisions/2026-12-14-agent-types.md`).

2026-12-14, version 0.9, M23 (#440):

- The PySD adapter (#440, review of PR #486): it runs in whole steps (`dt` 1) so no record is lost on a long or fine grid; E409 is added, a run-time code for a value that is not finite; E123 covers a parameter an expression names whose value no float holds.
  Second review: E409 also covers a complex value and names the first failing step between records; time is written from the exact step.
  Third review: E409 covers every value the run computes (initial values, auxiliaries no flow uses, values inside an expression), each operation checked where it happens.
  Fourth review: expressions nest at most 32 levels (E404 above).
  Fifth review: E411 is added, a run-time code for a model the engine cannot take; a long sum or many components no longer multiply the depth of the checked module (`docs/decisions/2026-12-14-sd-nesting-bound-and-e411.md`).

2026-12-14, version 0.8, M23 (#443):

- Chain files (#443), format 0.18, the next minor after 0.17: the keys of a `chain` file, E421, E422 and E152 for links, and E100 for `domain: "chain"` in an older file ("Combining engines").
  The sentence that reserved the words links give a fixed meaning under E112 is replaced: links are objects, so no word is reserved.
  A link names no statistic; the mean is implied.
  A link's `unit` reads a plain-number metric as a quantity, and is E152 on a metric with its own unit or of a dimension the parameter does not take (`docs/decisions/2026-12-06-chain-files.md`).
  Review of PR #495: E422 also covers a `search` upstream, or a downstream `search` that varies the fed parameter; a link `unit` that is not text is E152; until #444 a chain validates member by member and a run of one is E102.
  The E422 row lists every chain case and no longer names a statistic.

2026-12-06, version 0.7, M23 (#438):

- System dynamics types (#438): `stock`, `flow` and `auxiliary` with their expressions.
  A syntax error is E404 at the setting, with the character where parsing stopped; a call to a name that is not one of the six functions is E404 too.
  E152 covers a `quantity` parameter in an expression, whose numbers are plain, rates per `time_unit`.
  A flow's `from` or `to` that names no stock is E124, as any setting naming a component of the wrong type; `null` is outside the model.
  E405 names the loop found in each graph (`docs/decisions/2026-12-06-system-dynamics-expressions.md`).

2026-12-06, version 0.6, M23 (#437):

- Parameter units (#437): a `quantity` parameter may name a `unit` from spec 1's "Quantities" (times and rates), and E152 covers one of the wrong dimension.
  The physical units listed under "Physical units" join with the domains that take them, M25's `physical` and `multibody` (`docs/decisions/2026-12-06-parameter-units.md`).

2026-12-06, version 0.5, M23 (#440):

- The method in the label (#440): `Results.method` is built (spec 1 "Run folder and results").
  A deterministic run's label states its length and no replications.
  The warm-up check W210 is not applied in either stepped domain: an agent population is meant to change, and a `system_dynamics` run has no warm-up.
  The stepped statistics and tables are shared by the two adapters (`ithax.engines.stepped`), in spec 1's table layout.

2026-12-06, version 0.4, M23 (#285; the parallel record `docs/decisions/2026-12-06-parallel-m21-m22-m23.md`):

- Format 0.17 (#437): the `system_dynamics` and `agent` domains, `time_unit` and `time_step`, with E401 and E407.
  E100 also covers a key inside an experiment that its domain does not allow (`time_step` in `process`; `replications`, `warmup` and `search` in `system_dynamics`; `search` in `agent`) and these domains in a file of an older minor; E170 also covers a `time_step` not above 0 s, and a time written so far below a float's range that it cannot be compared exactly (`"1e-400 s"`; `docs/decisions/2026-12-06-stepped-experiments.md`).

2026-11-18, version 0.3, owner decisions' defaults applied (#231 to #240 unanswered by their date; `docs/DECISIONS.md`, 2026-11-18):

- Specified: physical systems (#228, #236, #277: CVODE, the FMU's SUNDIALS and its notices, OpenModelica on request, only Ithax-built FMUs), multibody on MuJoCo (#231), chaining as one `chain` file (#235, with E422), the workforce settings (#237), the calculators' answers (#238) and the surrogates' rules (#238), the format and contract additions (#234, items 1 to 5), and the design-study libraries (#233).
- Still Proposed, decided when each milestone starts: where studies, surrogates and calculators live, and their routes (#234, item 6).
- Experiments: the step rules apply to the stepped domains only.
  A `physical` experiment has no `time_step`; its `record_interval` is the FMU's communication step, which must divide `length`, by default `length` / 200 (Codex review of #241).
- Names: `world` is reserved as a component id in multibody (E112), so `parent: "world"` is never a body.
  Adapters write `c_<id>` as engine names, never the id, so engine keywords cannot collide with ids.
  A chain's fixed words are reserved the same way (Codex review of #241; the second finding of the reserved-name class, after the council's stream-key finding S6).
- Milestones follow #240's split: M23 system dynamics, agents and chaining; M24 reliability, calculators and workforce; M25 physical and multibody; M26 studies and surrogates; M27 to M29 Windows, MCP hardening and the release.
  Maintenance-policy settings are M19 (#239).
- Python 3.12 is the floor (#232).
  XMILE is the system dynamics input, with PySD's two warnings filtered (#278).
  Licences from #279: JuPedSim's GPL CGAL packages, OpenSim's EPL-2.0 Ipopt, pymoo and SALib without matplotlib.
  Benchmarks for NIOSH and SPAR-H and acceptance rows for workforce and maintenance policies added.

2026-11-16, version 0.3, spec 5 research session and council (#104; owner decision of 2026-11-16 to start it before M16 closed):

- Detailed from the research notes `docs/research/spec-5-*.md` and their trials, and revised from the council's review (`docs/research/spec-5-council.md`): the four domains, their component types, statistics and issue codes; chaining, design studies, surrogates, people and reliability; benchmarks with exact values, sources and milestones; acceptance rows tagged M17 to M26.
  The structure-only warning is replaced by a state per section (Specified, Proposed, Open).
- Specified: the agent-based and system dynamics domains and their statistics.
  Proposed, awaiting ten owner decisions (Q1 to Q10): MuJoCo in place of Project Chrono; OpenMDAO and Dakota dropped; the format and contract additions; chaining's layout; engine installation; people's phases; the calculators' answers; maintenance policies; splitting M23.
  Open: physical systems until OpenModelica's CI trial has run.

2026-11-05, version 0.2, spec review council:

- C28 (PHY-7, PHY-10, PHY-13, PHY-16): version line; people, workforce, reliability and maintenance in scope as structure only; multibody preview on the spec 6 viewer basis; SIR and pendulum benchmark answers corrected; reliability block diagram benchmark; research items for people and reliability.
