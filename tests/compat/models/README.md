# Model compatibility corpus

Build guide "Conventions", Compatibility (#99; docs/retrospective/proposed-agent-setup.md,
P24): a model file that loads in a released version loads in every later version, through
migration when its format version is older.

Each folder is a format version; each file a model as it was saved. The corpus only grows:
a file is added (for example, every template and example of a release) and never changed or
removed. `tests/compat/test_models_load.py` loads every file and requires zero errors.

It started on 2026-11-14 with every model of `examples/`, `templates/` and `benchmarks/` at
the close of Phase 1: 30 files, 27 at format 0.1 and 3 at format 0.2.

On 2026-12-04 (M17) it gained `0.3/`: no example, template or benchmark is written at 0.3, but
the service has written every new project at the reader's version, 0.3, since #77 (spec 1
"Versioning"), so saved projects exist at 0.3. `service-new_process_project.json` is what the
service writes for a new `process` project (`projects_store.default_model`), and
`rate-unit-constraint.json` uses 0.3's addition, a constraint `value` with a rate unit. A new
`optimization` project is E179 until it has a variable, so it is not in the corpus, which
holds models that load with zero errors.

On 2026-12-04 (M18, #108) it gained `0.6/`: `search-indifference-zone.json` is the
`how_many_machines` template at 0.6 with 0.6's addition, a search `indifference_zone` of
`"30 s"`.

On 2026-12-04 (M19, #353) it gained `0.11/`: `benchmarks-mm1_reneging.json` is the M/M/1+M
benchmark at 0.11, whose addition is a server's `patience`.

On 2026-12-04 (M19, #354) it gained `0.12/`: `benchmarks-assemble_deterministic.json` is the
deterministic assembly benchmark at 0.12, whose addition is the `assemble` type.

On 2026-12-04 (M19, #357) it gained `0.13/`: `benchmarks-failure_per_unit.json` and
`benchmarks-failure_preventive.json` are the failure benchmarks at 0.13, whose additions are a
failure's `per_unit` and `preventive`.

On 2026-12-04 (M19, #356) it gained `0.14/`: `benchmarks-failure_speed.json` is the partial
availability benchmark at 0.14, whose addition is a failure's `speed`.

On 2026-12-15 (M23, #445) `0.18/` gained `service-new_system_dynamics_project.json`,
`service-new_agent_project.json` and `service-new_chain_project.json`: what the service writes
for a new project in each of spec 5's domains (`projects_store.default_model`), at the
reader's version, 0.18. Each loads with zero errors; the chain has W204, as a new process
project has (review of #529).

On 2026-12-25 (M24, #781) it gained `0.19/`: `benchmarks-learning_curve.json` is the learning
curve benchmark at 0.19, whose addition is a server's `learning_rate`.

On 2026-12-25 (M24, #782) it gained `0.20/`: `benchmarks-absenteeism.json` is the absenteeism
benchmark at 0.20, whose addition is a pool's `absenteeism`.

On 2026-12-25 (M23f, #809) it gained `0.21/`: `benchmarks-crew_and_breakdowns.json` is the crew
and breakdowns benchmark at 0.21, whose additions are a failure's `crew` and `stop_at_failed`.

On 2026-12-25 (M23a, #818) it gained `0.22/`: `stock_below_zero.json` is a warehouse of 100 that
sells 15 a day and an account that may be overdrawn, at 0.22, whose addition is a stock's
`can_be_negative`.

On 2026-12-26 (M21a, #819) it gained `0.23/`: `benchmarks-overloaded_day.json` is the overloaded
day benchmark at 0.23, whose additions are `wait_target` on a server and a queue and `time_target`
on a sink.

On 2026-12-27 (M21c, #823) it gained `0.23/benchmarks-opening_hours.json`, the opening hours
benchmark, with 0.23's other addition, the type `opening_hours`.

On 2027-01-02 (M26a, #835) `0.23/` gained `plan-with-scenarios.json`: a plan whose
coefficients, limits, bounds and table cells name parameters, with a scenario.

On 2027-01-02 (M24a, #1164) it gained `0.23/benchmarks-item_types.json` and
`0.23/benchmarks-setup_sequence.json`, two benchmarks with 0.23's addition `types` on a server and
a sink.

On 2027-01-02 (M24a, #1168) it gained `0.23/benchmarks-item_expressions.json`, a benchmark with
0.23's additions for expressions on items: the block `assign`, the branch rule `condition`,
`service_factor` on a server and `time_factor` on a delay.

On 2027-01-02 (M24a, #1172) it gained `0.23/benchmarks-measures.json`, a benchmark with 0.23's
addition of the block `measure`.

On 2027-01-02 (M26a, #1158) it gained `plan-with-planning-words.json`: three months at two plants
with a filter, a lag, a soft limit, a limit that depends on a yes/no decision and a smallest lot.

On 2027-01-02 (M24a, #924) it gained `0.23/benchmarks-shared_units.json`, a benchmark with 0.23's
additions for several pools: `pools`, `keep` and `give_back` on a server.

On 2027-01-02 (M24a, #1180) it gained `0.23/benchmarks-interruption.json`, a benchmark with 0.23's
addition of `interrupts` on a server.

On 2027-01-02 (M24a, #922) it gained `0.23/benchmarks-repair_person.json`, a benchmark with 0.23's
addition of `repair_pool` on a failure.

On 2027-01-02 (M26a, #1159) it gained `chain-with-a-plan.json`: a forecast that feeds a plan, whose
decision and goal feed a simulation.
