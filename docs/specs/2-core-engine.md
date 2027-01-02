# Spec 2: Core Engine for Process Simulation and Optimization

> Version 1.31 · working copy in the repository (the source of truth) · changes are listed under "Changes in this version".

Three engine adapters, all in Python: discrete-event simulation on SimPy, optimization on HiGHS and, from M20, nonlinear optimization on SCIP; Optuna and pymoo are search drivers inside the experiment manager, not adapters.
The first two, with the experiment manager, made Phase 1 a complete product.

> **Warning: partly tested.** Five block types ran in a prototype and, from M2, in the SimPy adapter and its benchmarks; from M4 the other seven (`queue`, `batch`, `unbatch`, `store`, `resource_pool`, `schedule` and `failure`) run there too, and from M19 `assemble` (#354), each with a unit test and a benchmark.
> The optimization layout in the model file runs from M5 in the HiGHS adapter (AKS-108), with the four optimization benchmarks, and its indexed form (sets and tables) from M10 (AKS-123), with the transport benchmark, and simulation-based optimization runs from M5 in the experiment manager (AKS-109), with the machine-count benchmark.
> Performance targets are proposals.
> Verify each at its milestone and update this spec.
> See "Known gaps" in the Build guide.

## Scope

- **In:** the process block library, probability distributions, the experiment manager, mathematical optimization, simulation-based optimization, benchmarks.
- **Out:** agent-based and system dynamics models (spec 5), any physics (spec 6).

## Process block library

| Block | Models |
| --- | --- |
| Source | Arrivals by distribution, or at a rate that changes over a repeating period (D10, format 0.8) |
| Queue | A waiting line with a discipline (first in first out, last in first out, priority) and optional capacity |
| Server | A resource that processes items, with capacity and service time |
| Delay | A fixed or random wait with no resource, such as transport or drying |
| Branch | Routing by probability, to the least busy next block, by shortest queue or by an item's attribute |
| Batch, Unbatch | Grouping items and splitting them again |
| Assemble | Joining items from several inputs into one (format 0.12) |
| Store | Inventory with a reorder rule |
| Resource pool | Shared staff or tools needed by several servers |
| Schedule | Shifts and breaks applied to a server or pool |
| Failure | Random breakdown and repair of a server |
| Sink | Departure, where statistics are recorded |

Distributions: exponential, normal, lognormal, triangular, uniform, Weibull, constant, and empirical from imported data.

**Planned process features** (the study of AnyLogic, FlexSim and Simul8, 2026-12-25, `docs/research/council-2026-12-25/coverage/tools-process.md`).
Each issue holds its known answer, and this spec gains the rule before the code:

- M24a: costs and profit (#921), a repair that needs a person (#922), a line that stops when a station does (#923), a resource kept through several steps (#924), arrivals in groups and from a list (#925).
- M24b: travel, conveyors, tanks and routes from a table (#904).
- M26: runs added to a finished run (#926), and a search's steps, starting guesses and time limit (#927).
- Not placed: holidays and shift ends (#928), results by hour of day (#929), items already waiting (#930).

## Outputs

Throughput, cycle time, waiting time and queue length per queue, utilization per server and pool, work in progress, stock level and stock-outs per store.
Each comes as a mean, a confidence interval and a time series.

## Experiment manager

- **Replications:** every replication draws its random streams from the experiment seed as spec 1 defines; the seed is recorded in the manifest.
- **Warm-up:** an initial period is excluded from statistics.
- **Confidence intervals:** 95% by default, computed across replications.
- **Scenarios:** named sets of parameter values, compared as paired differences with their own confidence intervals.
  The model format sets no cap on their number (owner decision B6, 2026-11-13); spec 3 shows the run count and its estimated time before a run.
- **Parallel runs:** replications use all available processor cores.

## Optimization

| Kind | Use | Engine |
| --- | --- | --- |
| Mathematical | Problems written as an objective and constraints: product mix, transport, assignment, blending, scheduling | HiGHS |
| Simulation-based | Finding the best parameter values of a simulation model, such as number of machines | Optuna, or pymoo for several objectives, with a set replication budget per candidate |

Mathematical problems are entered in a table-style editor: decision variables, objective, constraints.
Simulation-based optimization picks any entries from `parameters` as variables and any output as the objective.

M20 widened the objective types (owner decision B1, 2026-11-13).
Nonlinear and mixed-integer nonlinear models run on SCIP, which the engine trial chose ("Nonlinear optimization").
Several objectives of an `optimization` model are combined by weighted sum or by ε-constraint ("Several objectives"), and those of a simulation by Pareto-based evolutionary search, pymoo's NSGA-II ("Simulation-based optimization"), since there each ε-constraint point would be a full study; a trade-off-front view shows the results.
Surrogate models of a simulation come at M26 (spec 5).
More multi-objective methods come in Phase 4.

## Benchmarks

| Case | Known answer | Milestone |
| --- | --- | --- |
| Single server queue with random arrivals and service (M/M/1) | Mean wait from queueing theory | M2 |
| Multi-server queue (M/M/c) | Erlang C formula | M2 |
| Two queues in series | Product-form result | M2 |
| Delay | Little's law | M2 |
| Branch by probability | Weighted split of arrivals | M2 |
| Queue with loss | M/M/1/K loss formula | M4 |
| Batch and unbatch | Mean batch wait (size − 1)/(2λ) | M4 |
| Store, deterministic | Cycle analysis | M4 |
| Resource pool | M/M/1 and M/M/2 through a pool | M4 |
| Schedule, deterministic | Event-by-event calculation | M4 |
| Failure | Availability MTTF/(MTTF + MTTR) | M4 |
| Four small linear and integer programs | Answers verified by enumeration, listed below | M5 |
| Transport plan | Optimum by LP duality: a feasible plan and dual prices of equal cost | M10 |
| Shortest path | Dijkstra's algorithm on a published graph (CLRS 3rd edition, Figure 24.6) | M20 |
| Trade-off | A front derived by hand (two objectives over two limits) | M20 |
| Nonlinear (SCIP) | HS71's published optimum; the camel's global minimum; two MINLPs by enumeration | M20 |
| Machine count, simulation-based | Erlang C | M5 |

A simulation benchmark checks every known answer in its row.
A check passes when |estimate − known answer| ≤ 3 × standard error, the standard error being the sample standard deviation of the replication means divided by √n (a correct engine fails about 3 in 1,000 rerolls rather than 1 in 20).
Deterministic cases must match exactly to four significant figures.
Optimization benchmarks pass when the objective matches to four significant figures.
Benchmark seeds are fixed in the benchmark files and queue cases use 100 replications so that a 5% bias in a mean wait is detected.
A failure after a change that alters random-number use is investigated and recorded in a decision record under `docs/decisions/`; a seed is changed only when the coverage run (20 consecutive seeds, `pytest -m benchmark_coverage`, run by hand) shows the case passing at least 19 of 20 times, proving a reroll, and the record cites that run.

## Detailed specification

The sections below are binding.
Where they differ from the summary above, these win.

### Block reference

| Type | Ports | Settings | Behaviour |
| --- | --- | --- | --- |
| `source` | `out` | `interarrival` (distribution) or, from format 0.8, `arrival_rate` (see "Arrival rate"), optional `first_arrival` (time quantity, not with `arrival_rate`), `max_items` (integer), `attributes` (object of distributions of plain numbers, by attribute name, format 0.16, see "Attributes") | Creates one item, waits one interarrival time, repeats. The first item is created at `first_arrival`, 0 s when absent; after `max_items` items the source stops (proposed default, owner to confirm). With `arrival_rate`, items arrive at a rate that changes over a repeating period |
| `server` | `in`, `out` | `capacity` (integer), `service` (distribution), optional `queue_capacity` (integer), `discipline`, `interrupts` (`true` or `false`, format 0.23, see "Discipline"), `pool`, `pools` (object of whole numbers above 0, keyed by `resource_pool`), `keep` and `give_back` (arrays of `resource_pool` identifiers) and `release_at_end` (`true` or `false`), all four format 0.23 (see "Pool"), `patience` (distribution, format 0.11, see "Reneging"), `wait_target` (time above 0, format 0.23, see "Percentiles"), `priority_attribute` (identifier, format 0.16, required for `discipline` `priority`), `learning_rate` (a number above 0 and at most 1, format 0.19, see "Learning curve"), `types` (format 0.23, see "Item types"), `service_factor` (an expression on the item, format 0.23, see "Item expressions") | Items wait in the server's own queue, then hold one unit of capacity for one service time |
| `delay` | `in`, `out` | `time` (distribution), optional `time_factor` (an expression on the item, format 0.23, see "Item expressions"), `give_back` (format 0.23, see "Pool") | Holds each item for the sampled time; no queue, no capacity limit |
| `assign` | `in`, `out` | `set` (object of expressions on the item, keyed by attribute, at least one) | Gives each item the attributes of `set`, each calculated, and passes it on at once; format 0.23 (see "Item expressions") |
| `measure` | `in`, `out` | optional `value` (an expression on the item), `since` (identifier of a `measure`, which may be itself), `time_target` (time above 0, needs `since`) | Measures each item that passes, and passes it on at once; format 0.23 (see "Measures") |
| `branch` | `in`, one output per route | `routes` (array of identifiers, required; one output port per entry, named by the entry), `rule` (`probability`, `shortest_queue`, from format 0.16 `attribute` or, from format 0.23, `least_busy` or `condition`), `weights` (object keyed by route, required for `probability`), `attribute` (identifier) and `matches` (object of numbers keyed by route), both required for `attribute`; `conditions` (object keyed by route, each a condition on the item, format 0.23, required for `condition`, see "Item expressions") | Sends each item down one route |
| `queue` | `in`, `out` | `capacity` (integer), optional `discipline`, optional `patience` (distribution, format 0.11, see "Reneging"), optional `wait_target` (time above 0, format 0.23, see "Percentiles"), optional `on_full` (`block`, default, or `discard`: the item leaves and is counted in `<queue>.discarded`), `priority_attribute` (identifier, format 0.16, required for `discipline` `priority`) | A standalone buffer, for use ahead of a batch or branch |
| `batch` | `in`, `out` | `size` (integer), optional `timeout` (time quantity) | Collects `size` items and releases them as one |
| `unbatch` | `in`, `out` | none | Splits a batch back into its items |
| `assemble` | one input per key of `parts`, `out` | `parts` (object from input port name to a whole number of at least 1; format 0.12) | Takes that many items from each input and makes one item of them (see "Assembly") |
| `store` | `in`, `out` | `initial`, `reorder_point`, `order_quantity` (integers), `lead_time` (distribution); from format 0.15 optional `review_period` (time above 0), `order_up_to` (integer at least 1) and `multiples` (true or false), which choose the policy (see "Store"; #355) | Each item arriving at `in` takes one unit of stock and leaves by `out` at once. If stock is zero the item waits, first in first out, until a delivery; each such item counts as a stock-out. When the inventory position (stock on hand plus on order minus the items waiting for stock) falls to `reorder_point`, an order of `order_quantity` is placed and arrives after `lead_time` (a distribution) |
| `resource_pool` | none | `capacity` (integer), optional `absenteeism` (`{probability, shift}`, format 0.20, see "Absenteeism") | Shared staff or tools; servers name it in `pool` or `pools` |
| `schedule` | none | `target`, `shifts`, optional `period` (time quantity, default 24 h) | Changes the capacity of a server or pool over time |
| `opening_hours` | none | `targets` (array of identifiers, at least one), `hours` (array of `{start, end}`, at least one), optional `period` (time quantity, default 24 h); format 0.23, see "Opening hours" | Opens and closes several sources, servers and pools at the same hours |
| `failure` | none | `target`, `time_to_failure`, `time_to_repair`, optional `per_unit` (true or false) and `preventive` (`{age, duration}`), both format 0.13, and `speed` (a number at least 0 and below 1, format 0.14), `crew` (`moves`, the default, or `stays`) and `stop_at_failed` (a whole number of at least 1), both format 0.21 (see "Failure"), `repair_pool` (identifier of a `resource_pool`) and `repair_first` (`true` or `false`), both format 0.23 (see "Repair by a person") | Takes a server out of service at random and returns it after repair |
| `sink` | `in` | optional `time_target` (time above 0, format 0.23, see "Percentiles"), `types` (format 0.23, see "Item types") | Removes the item and records its statistics |

Item attributes, the `attribute` rule and the `priority` discipline come in format 0.16 (#358, see "Attributes").
M19 also added time-varying arrivals (D10), and leaving the queue, assembly, periodic stock policies and partial availability (D11), each under its own rule below; probabilistic calendars and multitasking come in Phase 3 (D11).
Each follows a research note (owner decisions D10 and D11, 2026-11-13).

Rules that apply across blocks:

- **Server queue.** Unlimited and first in, first out unless `queue_capacity` or `discipline` says otherwise.
- **Discipline.** `discipline` values are `fifo` (default), `lifo` or, from format 0.16, `priority`: the waiting item with the smallest `priority_attribute` is served next, the first of them on a tie.
  An item in service is never interrupted, unless the server has `interrupts` `true` (from format 0.23, #1180; E122 without `discipline` `priority`).
  An item with a smaller `priority_attribute` than one in service then takes that one's unit at once (preemption): when it comes, and whenever it is next in the line while a less urgent item is served.
  The item interrupted is the one with the largest value, the last to begin on a tie, among those that have the pool units the urgent item needs; the urgent item gets those, and the others go back to their pool.
  It returns to the server's queue, before the items of its value that have not been served, and among interrupted ones in the order their service first began; it needs no room in `queue_capacity`, and its patience has ended.
  Served again, it goes on with the work it has left (preempt-resume), on any unit, and asks for its pool units anew; a set-up it was in is lost, and one is done again if its next unit needs it.
  Its wait is the one before its service first began, and its service counts once in "Learning curve"; the time it then waits is in `queue_length` and in its cycle time.
  Not interrupted are an item on a failed unit, one whose service ends at that instant, and one that waits for a pool or for room at the next block.
  Nobody gives up a unit while the shift has fewer of its kind than are in use, be it the server's or those of a pool the urgent item needs, since the first to finish then leaves.
  Where an urgent item has a free unit and waits for pools, it takes only the pool units of the less urgent item, by the same rules.
  When pool units come for an item whose service has not begun, the most urgent item of the server that needs the same gets them, with the unit of one that waits for them if it has none; that one waits again at its place, its patience ended, and is not counted as interrupted.
  An urgent item that finds the server's queue full is refused as any other, and interrupts nobody.
  Urgency holds within a server: in a pool's line the servers keep their order, whatever their items.
- **Attributes** (#358; C5, D11; `docs/decisions/2026-12-05-item-attributes.md`).
  A source's `attributes` gives each item it makes a number per attribute name, drawn from that attribute's distribution of plain numbers from the source's own stream when the item is made, in the order the attributes are written and after the interarrival time, also for an item that is discarded; a draw below 0 is 0, as for times.
  A source without `attributes` draws nothing more, so its results are unchanged.
  An item without an attribute reads it as 0.
  A batch and an assembled item carry the attributes of their first unit (for an assembly, the first part taken, parts being taken in port-name order), as a batch's creation time is its first unit's; an unbatched item has its own again.
  The `attribute` rule reads the branch's `attribute` from the item and sends it down the first route, in `routes` order, whose number in `matches` equals it, and down the last route when none does; it draws nothing.
  W501 (spec 1) warns when no source, and no `assign` ("Item expressions"), gives an attribute that a setting names.
  An attribute's distribution takes plain numbers, inline or from a `data` column without a unit (E162 for a column with one), and `matches` may all be 0.
  The priority and attribute routing benchmarks check it.
- **Item types** (#1164; M24a, #616; `docs/decisions/2027-01-02-item-types-by-a-number.md`).
  `types` on a server is `{"attribute": <name>, "setup": <distribution>, "each": {<type>: {"equals": <number>, "service": <distribution>, "setup": <distribution>, "setup_after": {<other type>: <distribution>}}, ...}}`; `attribute`, `each` and each type's `equals` are required, the rest optional.
  An item is of the first type, in the order written, whose `equals` is the item's number for the attribute; it may be of none.
  `each` has at least one type; a type's name is an identifier (E111), no two are given the same number (E123; of two that a parameter makes the same, the first gets the items), and a `setup_after` names another of the types (E121).
  A type's `service` takes the place of the server's own for its items.
  A unit keeps the type it served last, through idle time, shifts and failures.
  When it turns to an item of another type it is first set up: for the time that the new type's `setup_after` gives for the type before, else the type's `setup`, else the `setup` of `types`, else not at all.
  An item of no type counts as a type of its own, with the server's `service` and the `setup` of `types`.
  A unit's first item in a replication needs no set-up.
  An item takes a free unit that served its own type last; without one, a unit that has served nothing yet; otherwise the unit that has been free the longest, which a failure of a free unit takes as well; a repaired unit is free from its repair.
  A free unit at full speed comes before all that a failure has slowed ("Partial availability"), and a slowed unit keeps its type.
  The order of the waiting items does not look at set-ups: `discipline` alone gives it.
  An item's wait ends as its unit turns to it, before the set-up, and the unit, and the pool's with `pool`, is busy from then on; a failure suspends a set-up as it does a service.
  The service time is drawn first and the set-up after it, both from the server's stream at that instant, and nothing is drawn where there is no set-up; `learning_rate` shortens the service alone.
  On a sink, `types` has the `attribute` and for each type its `equals`; a batch or an assembly is of its first unit's type ("Attributes").
  Both report results for each type ("Statistic definitions").
  W201 is given where even the shortest of the types' mean service times overloads the server; how many items come of each type, and the set-ups, are not worked out.
  The item types and set-ups benchmarks check it.
- **Item expressions** (#1168; M24a; `docs/decisions/2027-01-02-expressions-on-an-item.md`).
  An expression on an item is text in the grammar of spec 5's "Expression grammar": numbers, `+ - * / ^`, parentheses and the six functions.
  A name is an attribute of the item, 0 where it has none, and `$id` a `number` or `integer` parameter, which a scenario and a search may change; an item has no `time`, so that word is refused (E404).
  A condition is one comparison of two such expressions, or several joined by `and` and `or`; `and` binds first, and no parentheses stand round a comparison.
  Ithax reads the text itself: nothing in a model file is run as code.
  - `assign` gives the item each attribute of `set`, in the order written, so that one may use those before it, its own old value included.
    Each item inside a batch or an assembly is given its own; the batch has its first unit's ("Attributes").
  - A server's `service_factor` and a delay's `time_factor` multiply the time drawn for the item, one from the item's type too; a set-up, a failure and the pool are not multiplied, and `learning_rate` shortens the result as it does any service.
  - The branch rule `condition` sends an item down the first route, in `routes` order, whose condition in `conditions` holds, and down the last when none does; the last needs no condition, and one that it has changes nothing.
  - None of them draws a number, so a model keeps its other draws when one is added.
  - An `assign` has room for an item when the block after it has, and calculates when the item goes on to that block ("Blocking"; #1172).
  - An answer that is no finite number, and a factor below 0, end the run with E503, at the first item that gives it.
  - The `if_then_else` of an expression works out only the side it takes, so `if_then_else(size > 0, 10 / size, 0)` has an answer for a size of 0.
    The benchmark "Expressions on items" checks it.
- **Measures** (#1172; M24a; `docs/decisions/2027-01-02-a-block-that-measures.md`).
  A `measure` counts the items that pass it, and reports more with each setting it has.
  With `value` it works the expression out for each item ("Item expressions") and reports its mean, smallest, largest and total; a share is the mean of an expression that is 1 or 0, as `if_then_else(size > 10, 1, 0)`.
  With `since` it reports the time since the item last came to the measure named there; named by itself, the time of a round.
  An item that never came there counts in `passed` and has no time; with none that has, the statistics of the time are not defined.
  An item is observed when it comes, at or after warm-up, also where it came to the other measure before.
  A batch or an assembly is measured once, with its first unit's attributes and times; each item inside it has come to the measure too, for when it is taken out.
  It draws nothing, takes no time, and has room for an item when the block after it has ("Blocking"), so that putting one into a model changes none of its other results; an item comes to it when it goes on to that block.
  The benchmark "Measures" checks it.
- **Blocking.** If the next block cannot accept an item, the item stays where it is and keeps holding its capacity.
  In M2 only a server with `queue_capacity` can refuse: it accepts an item while a unit is free or fewer than `queue_capacity` items wait (so `queue_capacity` 0 accepts only into a free unit).
  A server whose finished item is refused keeps it on its unit, which stays busy (and counts as busy in `utilization`) until the item moves, or until the unit fails ("Failure"); a delay always accepts and holds a refused item past its sampled time; a branch always accepts and keeps a refused item itself, so the unit upstream of a branch is freed.
  A blocked item moves as soon as space frees at the block that refused it, at that same instant and before any other event due then, blocked items going in the order they were refused (first in, first out).
  Items only pass through an `assign` and a `measure` (#1172): each refuses an item when the block after it does, and the item then waits as if that block had refused it itself; where such blocks lead round to each other they accept, and the run stops with E196 ("Zero-time loops").
  A source never blocks (see "Source when blocked"); since a branch always accepts, a source feeding a branch never discards.
  Default (AKS-99), confirmed for Phase 1 (2026-11-09 B3).
  From M4 (AKS-105) a full `queue` with `on_full` `block` also refuses, so a server feeding it stays blocked and a source feeding it discards; a `queue` with `discard`, a `batch` and an `unbatch` always accept, so a source feeding one of them never discards.
  A `store` always accepts too (AKS-106): an item that finds no stock waits at the store, and an item that has taken its unit but is refused by the next block keeps the unit and waits at the store, in the order refused, until space frees there.
- **Branch rules.** `probability` draws from the branch's own stream and picks a route with probability weight/sum of weights.
  `shortest_queue` picks the route whose next block has the fewest waiting items (0 for a block without a queue); ties go to the earliest route in `routes`.
  `least_busy` (#827) picks the earliest route in `routes` on which the item would not wait; with none, the route with the fewest items for each unit once this item is there, ties to the earliest.
  It would not wait at a server with a unit free for it, at a store with stock for it, or at any block that has no line; so an item is never sent to wait at one server while another route's server has a free unit.
  At a server the items are those waiting or holding a unit, those on their way to it, and this one, over the units that may hold an item now.
  A server without such a unit (closed, off shift or all failed) comes after every other, and among such servers the fewest items decide.
  An item on a failed unit is not counted, as its unit is not.
  On their way are the items the server has refused, which wait for space there, and those a `least_busy` branch has sent at this instant.
  A `queue` is looked through: its items count as on their way to the block behind it, and so on through each queue in a row; an `assign` and a `measure` are looked through too, by `shortest_queue` as well (#1168, #1172).
  At a `store` the items are those without stock, this one included.
  Nothing else is looked through: items inside a `delay` on the way are not counted, and the side panel says so.
  The route is not changed later, when another server frees; a unit whose item waits for its `pool` counts as any other, and a server whose pool has no unit left still counts as free.
  The Canvas gives a new branch `least_busy`; `rule` has no default in the file, so a saved model keeps the rule it names and its numbers.
  The route is chosen when the item reaches the branch.
  `probability` draws one number per item, even when only one weight is above 0: a uniform u in [0, 1), and the first route whose running sum of weights, in `routes` order, exceeds u × sum of weights; a route of weight 0 is never chosen.
  `shortest_queue` and `least_busy` draw nothing and ignore `weights`.
  `attribute` and `condition` draw nothing either ("Attributes", "Item expressions").
  A server's waiting items are its queue, not the items on its units; a delay, a branch and a sink count 0, and an `assign` and a `measure` count those of the block after them.
  Proposed default (AKS-99), owner to confirm.
  A `queue`'s waiting items are every item it holds; a `batch` and an `unbatch` count 0, having no queue (AKS-105, owner to confirm).
  A `store`'s waiting items are the items waiting for stock, not those that have their unit and are refused by the next block (AKS-106, owner to confirm).
  A server with `pool` counts, besides its queue, the items holding one of its units while they wait for a pool unit (AKS-107, owner to confirm).
- **Zero-time loops** (#74; M2-5, M4-14).
  Items that circle blocks taking no time (a branch routed back to itself, a server or delay of 0 s on a loop, a store of 0 s lead time feeding itself) keep the clock at one instant.
  A replication counts the events it runs and the moves it makes at each instant, from 0 whenever the clock moves, and stops the run with E196 (spec 1) when more than 1,000,000 happen at one instant.
  The clock moves when it goes on by more than the spacing of the numbers at the end of the run (1e-10 s for a run of 10 days, at most 1e-9 s), so a block that waits again and again for less, such as a `schedule` with a `period` of 1e-300 s, ends the run too, and E196 then names the first such block and setting as a possible cause (#1057).
  A model whose loops take time stays far below it: each item makes a few moves per block, and the count starts again at the next instant.
  With several workers the replications still running are told to stop and those not started are not run, so the run ends with E196 within seconds (review of PR #160).
- **Simultaneous events.** Events at the same time run in the order they were scheduled, with SimPy's one exception: the first step of a process started at that instant, and an interrupt, run before the other events due then (SimPy orders events by time, then urgent before normal priority, then scheduling order).
  An event due exactly at the end of the run does not run.
- **Queue.** A `queue` passes an item to `out` as soon as the next block accepts it, so an item that passes straight through waits 0 s and is never counted as waiting, even for no time; the others wait, and `discipline` picks the one that moves when space frees at the next block (`lifo`: the latest to arrive at that moment).
  An item held by the queue counts against `capacity` until it moves.
  Items arriving together (the items of one batch from an `unbatch`) can find the queue full only because its offer of an earlier item to the next block is still due at that instant.
  A blocking queue then refuses them, and they move in at that same instant as the offer frees space, in the order they were refused ("Blocking").
  A discarding queue holds them until that offer has been tried: each then enters while there is room, and is discarded only if the queue is still full with its offer refused.
  So items arriving together are neither discarded nor delayed while they can move on.
  With `on_full` `discard`, an item arriving at a full queue whose offer has been refused leaves the model at once: it is counted in `<queue>.discarded` and leaves work in progress, and it has no wait.
  Proposed default (AKS-105), owner to confirm.
- **Batch and unbatch.** A batch is one unit holding the units it collected, in arrival order; it moves through blocks as one unit (one place in a `capacity`, one service).
  Its creation time is the creation time of the first unit to arrive at the batch.
  The `timeout` of "Batch timeout" is started per batch when its first unit arrives, and a batch filled before its timeout is not released again by it.
  When the next block refuses a formed batch, the batch waits at the `batch` block for space there, while the next batch collects; a `batch` holds any number of formed batches and always accepts.
  An `unbatch` sends on, at once and in order, the units of what it receives, one level of batching (a batch of batches gives batches), and passes a single item on unchanged; units the next block refuses wait at the unbatch, in order.
  A sink that receives a batch counts it once in `count` and `throughput`, with one cycle time from the batch's creation time; items passed on by an unbatch keep their own creation times.
  Work in progress counts items: a batch reaching a sink, or discarded by a `queue`, removes every item it holds.
  Proposed default (AKS-105), owner to confirm.
- **Store.** The stock on hand is a whole number, `initial` at time 0.
  An item arriving while stock is on hand takes one unit (a batch takes one unit, as one item) and is passed on at that instant; one arriving at zero stock is a stock-out, counted when it arrives, and waits, first in first out; a delivery adds `order_quantity` and the waiting items take its units in order at that instant, each still a stock-out.
  The store reviews its inventory position once at time 0 and at every demand, whether the item takes a unit or waits, and nowhere else: the position is the textbook one, stock on hand plus on order minus the items waiting for stock (owner decision D12, #72), and "falls to `reorder_point`" means that it is then at or below `reorder_point`.
  Each review that finds it so places one order of `order_quantity`, so several orders can be outstanding, and a position far below the reorder point orders once per demand rather than enough at once to rise above it.
  A delivery does not change the position (its units come off order, and each waiting item it serves takes one), so it reviews nothing.
  Each order's `lead_time` is drawn from the store's own stream when the order is placed, and the delivery arrives that long after; an order whose delivery would be due at or after the end of the run never arrives.
  Default (AKS-106), confirmed for Phase 1 (2026-11-09 B3).
  With items of one unit each this is the textbook (R, Q) policy with backorders, R the `reorder_point` and Q the `order_quantity`: the position falls by one at each demand and an order follows every Q-th demand, whether or not that demand finds stock, so the supply keeps pace with the demand and a backlog stays bounded (`benchmarks/store_backlog`).
  The (R, Q) formulas then give the store's statistics; `templates/inventory_reorder_point` checks them (AKS-139, owner to confirm).
  **The policy** (#355; D11, M4-15; `docs/decisions/2026-12-05-a-store-s-policy-follows-its-settings.md`) follows from the settings given.
  With `review_period` R the store reviews at 0, R, 2R, … (each instant computed from 0, so no error adds up), not at demands; without it, at 0 and at every demand as above.
  A review that finds the position at or below the reorder point s places one order: of `order_quantity` Q; with `multiples` true, of the least multiple nQ that lifts the position above s, (s, nQ); with `order_up_to` S, of S minus the position, (s, S), where s is `reorder_point` if given and S − 1 otherwise, so that (R, S) orders at every review the position is below S.
  `order_up_to` takes the place of `order_quantity`, which it excludes, as it does `multiples` true (E500); it must be above the reorder point (E501).
  The position rises only at an order, to at most s + Q (in multiples too) or S, and the stock on hand is at most the position whenever it is above 0, so no stock exceeds the larger of `initial` and that level; it must be a float (E502, review of PR #398).
  `orders` counts orders, not units.
  A periodic review at the same instant as a demand or a delivery follows "Simultaneous events"; a delivery does not change the position, so its order against a review does not matter.
  The periodic review and orders in multiples benchmarks check it.
- **Pool.** A server with `pool` holds two things for each item it serves: one of its own units and one unit of the pool.
  An item arriving while one of the server's units is available takes it (otherwise it waits in the server's queue, as "Server queue" says) and then asks the pool for a unit; pool units go to the items asking, across all servers, in the order they asked.
  The item's wait, and its service, begin when it holds both; while it holds a server unit and waits for the pool unit it is waiting, not in service: it counts in the server's `queue_length` and in its waiting items for `shortest_queue`, and its unit is not busy in the server's `utilization`, though no other item can take that unit.
  `queue_capacity` limits only the items waiting for a server unit.
  A finished item refused by the next block keeps both its server unit and its pool unit until it moves ("Blocking"), and both are released together when it moves; the pool unit then goes to the item that asked first.
  So a pool can lock the model for ever, when every unit is kept by such items and the block they wait for needs one too: spec 1's W213 says so before a run (#810).
  A pool has no ports, so it is never a branch's route.
  A `schedule` may target a pool, and then changes the pool's capacity as it would a server's.
  A server's own statistics (`utilization`, `scheduled_fraction`, `availability`) are over its own units, whatever its pool does.
  Proposed default (AKS-107), owner to confirm.
- **Several pools, and units kept** (#924; M24a; `docs/decisions/2027-01-02-units-of-several-pools.md`).
  `pools` gives the units of each pool that an item is served with, as `{"nurse": 2, "doctor": 1}`; `pool` is one unit of one pool, and a server may have both, for different pools.
  An item asks for all its units when it has a unit of the server, and gets them all at the same instant or none: it waits in the line of each of those pools, and is served once its turn has come in every one of them and all its units are free.
  So nobody takes some units while waiting for others, and an item that waits for units of one pool alone keeps its place: those behind it in that pool's line wait even where their own units are free, so one that needs many is not passed for ever.
  An item that would not be served even if the pool had units enough, as its turn in another pool's line has not come, holds up nobody in this one.
  What it waits for may be held by those behind it, and all would otherwise wait for ever: the patient in the only bed asks for a nurse behind the next patient, who waits for that bed.
  Such an item can wait long where its pools are free at different times.
  Units that come back together, or that open at one instant, are all counted before anyone in line is looked at, so the order in which a file names pools decides nothing.
  With `release_at_end` the units come back when the service ends, also while the finished item waits for room at the next block.
  `keep` names pools, of those the server takes units of, whose units stay with the item when it goes on, such as a bed; it keeps them in every queue, server and delay, until it moves on from a server or a delay with that pool in `give_back`, which lets go of all it has kept of it (with `release_at_end`, until the service there ends).
  A server that needs units of a pool asks only for those the item does not keep already, and takes back only those it gave.
  An item that leaves the model, at a sink, discarded or out of patience, gives back what it keeps; W215 (spec 1) says before a run where that is the only way.
  A batch has the units that its items keep; what it keeps itself is with its first item, and `give_back` lets go of every item's.
  A kept unit is held, so it counts in the pool's `utilization`, and as working in its shares of time; it counts as blocked only where the block that is to give it back holds the finished item.
  Items that keep units can still wait for each other for ever, as where each has one of two beds and needs a second, or for a place that such items fill: W213 follows the ways items take, and says so.
  It does not see that a `batch` or an `assemble` waits for more items than can keep their units at once, nor that units are absent for a shift.
  The benchmark "Shared units" checks it.
- **Arrival rate** (#352, D10; research note `docs/research/spec-2-time-varying-arrivals.md`; judge decision on #359, `docs/decisions/2026-12-04-m19-format-shapes.md`).
  `arrival_rate` is `{"period": <time>, "pieces": [{"start": <time>, "end": <time>, "rate": <rate>}, ...]}`: `period` is above 0 s and 24 h when absent; each piece is half-open, `start` ≤ t mod `period` < `end`, lies within the period and ends after it starts (E123), and pieces do not overlap (E198; touching pieces do not); `rate` is a rate quantity written out (`"75 1/h"`), at least 0 (a plain number or a parameter is E123, a time E140); the rate is 0 where no piece is listed.
  A source takes exactly one of `interarrival` and `arrival_rate` (neither is E122 at `interarrival`, both E123 at `interarrival`), and no `first_arrival` with `arrival_rate` (E123).
  Arrivals are a nonhomogeneous Poisson process sampled by inversion: Λ(t), the integral of the rate, is piecewise linear, and the source draws y₁ from exponential(1) at time 0 and creates no item then, creates item i at Λ⁻¹(yᵢ), and draws the next exponential(1) after creating it, from its own stream.
  Λ⁻¹ of a cumulative value is the earliest time it is reached, so zero-rate stretches are skipped.
  Expected arrivals per period that a float cannot hold (Λ(`period`) not finite, for any parameter value) are E123 at `arrival_rate`, and a cumulative value no float time reaches ends the source's arrivals (review of PR #373).
  Every rate 0 is W500, and the source then creates nothing and draws nothing.
  W201 takes its mean rate, Λ(h)/h with h the `period`, or the longest experiment's length when that is shorter, with parameters resolved as elsewhere, and a silent source adds 0 to a block's load.
  Switching the interarrival distribution's mean with the rate is not used: it loses arrivals across the start of a busy piece (the research note measured about a quarter).
- **Assembly** (#354, D11; research note `docs/research/spec-2-missing-constructs.md` item 2; judge decision on #359).
  `parts` has at least one entry; each key is an identifier, not `out`, and names an input port (E123, E111).
  Each input holds the items it receives, first in, first out, and always accepts.
  When every input holds its quantity, one item leaves by `out` at that instant: a batch ("Batch and unbatch") of the parts, listed by port name in code-point order and then in arrival order, so `unbatch` splits it into the parts.
  Its creation time is the smallest creation time among its parts; this differs from `batch`, whose batch takes its first unit's.
  An assembled item the next block refuses waits at the block, in order, as a formed batch does.
  An input counts 0 waiting items for `shortest_queue`.
  The block draws nothing.
  W201 does not propagate past it (spec 1).
  With random inputs the parts waiting grow without bound (Harrison 1973, "Assembly-like queues"), so only a deterministic case has a steady answer.
- **Reneging** (#353, D11; research note `docs/research/spec-2-missing-constructs.md` item 1; judge decision on #359).
  An item draws its `patience` from the block's own stream when it joins the waiting line: at a server when it arrives and no unit is free for it, at a queue when the queue's offer to the next block is refused (the items then held) or when it enters while that offer waits.
  An item that starts service at once, or passes straight through a queue, draws nothing, so patience draws interleave with service draws in event order.
  If it is still waiting when its patience has passed, it leaves the model: it is counted in `<block>.reneged`, leaves work in progress, has no wait, and its place in a limited queue frees at once.
  Only an item waiting for a server unit, or held by a queue, reneges; one in service, suspended, blocked after service, or holding a unit while it waits for a pool unit does not.
  A batch reneges as one unit.
  The expiry is an ordinary event ("Simultaneous events").
  A block with `patience` is a loss point for W201 (spec 1): no W201 on it, and none propagated past it.
- **Learning curve** (#781, M24; spec 5 "People in models" (a); research note `docs/research/spec-5-people-methods.md`, "Workforce settings"; `docs/decisions/2026-12-25-learning-curve-counts-services-started.md`).
  With `learning_rate` r the n-th service a server starts takes its drawn time × n^b, b = log2(r): Crawford's unit form, in which each doubling of the units multiplies the time by r, so `service` is the time of the first unit.
  n counts the services the server has started in the replication, from 1, over all its units and with those of the warm-up; an item of any kind counts one, a batch too, and a service that a failure suspends and that resumes is one service.
  Each replication starts again from the first unit.
  A `learning_rate` of 1, and a server without the setting, give the drawn time unchanged.
  The setting draws nothing, so the server's stream is the same with it.
  There is no floor on the time (a plateau); one would be a later setting.
- **Schedule.** The scheduled capacity of the target at time t is the sum of the `capacity` of every shift with `start` ≤ t mod `period` < `end`, and 0 where no shift is listed.
  Shifts of one schedule do not overlap: a shift that starts before another ends and ends after it starts is E198 (spec 1), and shifts that touch (one ends where the next starts) do not overlap (M4-29, #256); so at most one shift is listed at each instant.
  It never exceeds the target's own `capacity` (its nominal capacity): a larger value is taken as the nominal capacity, since the target has no more units.
  So the units on shift are the smaller of the two numbers, and raising one alone can change nothing; spec 1's W206 warns when they do not match (#803), except that units above every shift's are spare ones where a failure's crew moves to them ("Failure", #809).
  The capacity at time 0 applies before any other event, and each later change is an event at its instant, run in scheduling order with the others due then ("Simultaneous events").
  When the scheduled capacity rises, waiting items start at that instant, in the order the discipline gives.
  When it falls, no unit stops an item: a unit holding an item finishes it (and, if refused, holds it until it moves), and an item starts only while fewer units hold items than are available.
  Built in the adapter, since SimPy's resource capacity cannot change (DECISIONS, "Engine gap: SimPy lacks resource capacity that changes over time").
  Proposed default (AKS-107), owner to confirm.
- **Absenteeism** (#782, M24; spec 5 "People in models" (a); research note `docs/research/spec-5-people-methods.md`, "Workforce settings"; `docs/decisions/2026-12-25-absenteeism-is-drawn-per-shift.md`).
  With `absenteeism` `{"probability": p, "shift": <time>}` each unit of a pool is absent for a whole shift with probability p, independently of the others and of other shifts; p is at least 0 and below 1.
  When a `schedule` targets the pool, the shifts are the schedule's: each listed shift, in each period, is one shift of its `capacity` units (at most the pool's own), also when it touches the shift before it or has the same capacity, and `shift` may not be given (E123); a night shift listed in two parts, to the end of the period and from its start, is two shifts.
  Without a schedule the shifts follow one another from time 0, each `shift` long (above 0 s, 24 h when absent), with the pool's `capacity` units.
  At the start of a shift the pool draws the number of absent units from its own stream, one binomial(units, p) draw, and the scheduled capacity is the shift's units less the absent ones until the shift ends; a shift of 0 units, the time outside every shift, and a pool without the setting draw nothing.
  The draw at time 0 comes before any other event.
  A change of capacity acts as "Schedule" says: a unit in use when a shift starts with fewer units finishes its item and is counted against the units there, and waiting items start at the instant a shift brings more.
  The mean available capacity is the scheduled capacity × (1 − p).
- **Opening hours** (#823, M21c; `docs/decisions/2026-12-27-one-setting-for-opening-hours.md`).
  An `opening_hours` block names the `targets` that open together, each a `source`, a `server` or a `resource_pool` (E124), and the `hours` they are open: `{start, end}` within `period`, which do not overlap (E198), repeating every `period`.
  For a server or a pool they are a schedule with one shift for each of the `hours`, of the target's own `capacity`: "Schedule" holds in all else, also that a unit finishes the item it has at closing time.
  For a source, `first_arrival` and each interarrival time pass only while it is open: an item due 20 min after closing time comes 20 min after the next opening, and one due exactly at closing time comes at the next opening.
  Where a source and a unit open at one instant, the unit is there first, so an item that comes then finds it.
  So a source without `first_arrival` creates its first item at the first opening, and over a day it creates as many items, on average, as its interarrival time gives for the hours it is open.
  Closing does not send items away: those that wait when a server closes are served after the next opening.
  A source with an `arrival_rate` has its hours there and may not be a target (E123).
- **Failure.** One `failure` block is one alternating process on its target: it draws a `time_to_failure` from its own stream at time 0, and when that has passed one unit of the target fails and it draws a `time_to_repair`; when that has passed the unit is repaired and it draws the next `time_to_failure`.
  So at most one unit of the target is failed at a time (W203, spec 1, warns of this on a target of capacity above 1; `per_unit` runs one process per unit, "Failure per unit and preventive replacement" below, owner decision D13), and the time to failure runs on calendar time from each repair, whether the units are busy, idle or off shift.
  The crew on shift moves to units that work: the available capacity is the smaller of the scheduled capacity and the units that have not failed (`crew` `moves`, the default; owner decision #809).
  With `crew` `stays` it is the scheduled capacity minus the failed units, at least 0, so each failed unit is one less for the shift: the rule before format 0.21, for units that are people or that only their own crew can run.
  The two differ only when a schedule puts fewer units on shift than the target has.
  With `stop_at_failed` N the target stops while N or more of its units are down: its available capacity is then 0, so it takes no item, the items in service on working units finish, an item that holds a unit and waits for a pool unit is served when it gets one, as after the end of a shift, and waiting items start at the repair that brings the number below N (owner request, #809).
  A unit counts as down as it does for `availability`: failed, taken down by `preventive`, or slowed by `speed`.
  A number that can never be down at once is W208 (spec 1).
  The unit that fails is a unit holding no item if there is one (with `crew` `stays`, only while the units on shift are not all in use); otherwise the unit of the item in service that started service last, and that item is suspended: it keeps its remaining service time and its pool unit, is not busy and not waiting while suspended, and resumes on the repaired unit with that remaining time, at the repair, even if its shift has ended; otherwise a unit holding a finished item that the next block refused, which still moves when space frees there; otherwise a unit whose item waits for a pool unit, and that item's service then begins only after the repair (it may hold the pool unit meanwhile).
  A unit freed while failed stays out of service until the repair.
  The other units go on: an item on a failed unit, suspended, refused or waiting for the pool, does not count among the units in use, so an available unit takes the next waiting item (#786).
  Proposed default (AKS-107), owner to confirm.
- **Failure per unit and preventive replacement** (#357, D13, #239; judge decision on #359).
  With `per_unit` `true` a `failure` runs one process as "Failure" describes for each unit of its target's nominal `capacity`; the processes are counters, not tied to units: each failure takes a unit by the rule above, and the available capacity follows from the failed units as "Failure" says.
  They draw from the block's one stream in event order, their time-0 draws in process order 0 to capacity − 1, so `per_unit` on a target of capacity 1 gives the results of one process.
  W203 does not fire for it.
  With `preventive` `{"age": <time above 0 s>, "duration": <distribution>}`, each process draws its `time_to_failure` at each renewal as before; when the drawn time is below `age` the unit fails then and is repaired after a drawn `time_to_repair`; otherwise the draw is dropped, the unit is taken down at `age` (calendar time since the renewal), and it returns after a `duration` drawn then.
  Preventive downtime is a full stop with preempt-resume, as a failure is.
  Either way the next `time_to_failure` is drawn at the return.
- **Partial availability** (#356, D11; judge decision on #359).
  With `speed` above 0 (default 0, a full stop) a failure slows a unit to that fraction of its rate from the failure to the repair instead of stopping it.
  Nothing is suspended: the slowed unit is a free full-speed unit if there is one, otherwise the full-speed unit of the item in service that started last, whose remaining work goes on at the new rate, otherwise that of the item waiting for a pool that seized last, whose service then begins slowed (review of PR #390); an item takes a free full-speed unit before a slowed one, and may start on a slowed one.
  At the repair the unit's work in progress goes on at full speed.
  A slowed unit counts as failed for `availability`.
  `speed` applies to repair only: preventive downtime is a full stop.
- **Order of repair** (#1167).
  Without a `repair_pool` each repair that ends returns the unit that failed first among those that hold an item, and otherwise the one that failed first; slowed and stopped units are not told apart by it.
- **Repair by a person** (#922; `docs/decisions/2027-01-02-a-repair-needs-a-person.md`).
  With `repair_pool` a `failure` needs one unit of that pool, such as a mechanic, for each repair: the unit that failed waits until one is free, and the `time_to_repair` is drawn and begins only then.
  The person is in use until the repair ends, which returns that unit and no other.
  A unit that waits for its repair is down as one in repair is, and one slowed by `speed` stays slowed; a `preventive` stop waits for a person too, and its `duration` begins when one comes.
  Repairs wait in the pool's line with the items, first come first served; with `repair_first` `true` they go before the items that wait, in the order in which they came, and never interrupt what a person is doing.
  Where the item in service on the failed unit has a unit of the pool, by the server's `pool` or `pools` or kept from an earlier step, that person does the repair at once: nobody else could be sure to come.
  So does one that an item waiting there for another pool has kept, and the one that comes for an item waiting on a failed unit; its service begins after the repair.
  A finished item does not lend its person, as it can leave before the repair ends.
  The wait of a repair is reported ("Statistic definitions"); without `repair_pool` a repair begins at the failure and no result changes.
- **Ranges.** A server's, queue's or pool's `capacity`, a batch's `size`, a store's `order_quantity` and `order_up_to` and a source's `max_items` are at least 1, since a smaller value never passes an item; a `queue_capacity`, a store's `initial` and `reorder_point`, and a shift's `capacity` are at least 0; each weight is at least 0 and at least one is above 0; `first_arrival` and a shift's `start` are at least 0 s; `timeout`, `period` and a store's `review_period` are above 0 s; a branch has at least one route; a shift's `end` is after its `start` and no later than `period`.
  A value outside these is E123 (spec 1).
  Proposed defaults (AKS-90), owner to confirm.

Defaults chosen by the review council, built as written and confirmed for Phase 1 (2026-11-09 B3); the agent walkthroughs that are a gate in every phase (C1) test them again, and one that fails them is reworked with a DECISIONS entry:

- **Source when blocked.** A source whose next block cannot accept the item discards it and counts it in `<source>.discarded`; arrivals are never delayed.
  Built at M2 and checked by the queue, loss benchmark at M4 (AKS-105).
- **Failure.** `time_to_failure` is sampled from the failure block's stream and runs on calendar time while the unit is not failed, busy and idle alike.
  A failure takes one unit; an item in service on it is suspended and resumes with its remaining service time after repair (preempt-resume).
  `time_to_repair` runs from the moment of failure.
  Built at M4 as "Failure" above says, and checked by the failure benchmark (AKS-107).
- **Schedule.** `shifts` is a list of `{start, end, capacity}` with `start` and `end` time quantities within `period` and `capacity` an integer; the list repeats every `period`, and outside every listed shift the capacity is 0.
  A unit busy when scheduled capacity falls finishes its current item, then stops.
  Built at M4 as "Schedule" above says, and checked by the deterministic schedule benchmark (AKS-107).
- **Batch timeout.** When `timeout` elapses after a batch's first item arrived, the partial batch is released; an `unbatch` splits whatever it receives.
  A batch's cycle time is its first item's.
  Built at M4 as "Batch and unbatch" above says (AKS-105); the batch and unbatch benchmark has no timeout, so the timeout is checked by unit tests only.
- **Pool.** A server with `pool` seizes its own capacity first, then one pool unit; service, and therefore the end of the item's wait, begins only when both are held, and both are released after service; pool units are granted first come, first served across servers.
  Built at M4 as "Pool" above says, and checked by the resource pool benchmark (AKS-107).
- **Targets.** A server may be the target of at most one `schedule` or `opening_hours`, and of one `failure`; a pool or a source has at most one such block too, and `opening_hours` names each target once (E125).
  Built at M1 (AKS-89) and checked against running models at M4 (AKS-107).

The prototype exercised `source`, `server`, `delay`, `branch` with the `probability` rule, and `sink`.
M2 built these five, with `shortest_queue` and `queue_capacity` (AKS-98, AKS-99), and runs them in the M2 benchmarks.
M4 built `queue`, `batch` and `unbatch` (AKS-105), which run in the queue, loss and batch and unbatch benchmarks, `store` (AKS-106), which runs in the store, deterministic benchmark, and `resource_pool`, `schedule`, `failure` and a server's `pool` (AKS-107), which run in the resource pool, schedule, deterministic and failure benchmarks.
Every block type now runs.
The council's defaults above are built as written and none was contradicted by a benchmark; they are confirmed for Phase 1 (2026-11-09 B3), and the agent walkthroughs that are a gate in every phase (C1) test them again, with any that fails them reworked.
The store default ("Store" above) and the queue's `on_full` default (`block`, "Block reference") are built and benchmark-checked too (AKS-106, AKS-105), and confirmed with them.

### Statistic definitions

| Statistic | Definition |
| --- | --- |
| `<server>.wait.mean` | Mean time from arrival at the server to start of service, over items whose service starts after warm-up |
| `<server>.utilization` | Busy time in the observed period divided by the integral over the period of available capacity ("Failure"); without schedule or failure this equals busy time over capacity times the period. Busy time counts at each instant at most the available capacity: a unit finishing its item after scheduled capacity falls (see "Schedule") adds nothing, so utilization never exceeds 1. A unit holding an item its next block refused is busy (see "Blocking"; AKS-99, owner to confirm). A unit whose item waits for a pool unit, and a failed unit, whatever item it holds, are not busy (#786); a server whose available capacity is 0 over the whole observed period has no utilization (NaN, like a mean over no items). Confirmed at M4 with a schedule and a failure (AKS-107; owner to confirm) |
| `<server>.utilization.working` | The same share without the units whose finished item the next block refused: at each instant the units that serve an item, at most the available capacity, over the available capacity (#820). The bottleneck is judged by it (spec 4 "Finding rules") |
| `<sink>.throughput` | Items reaching the sink after warm-up, divided by the observed period |
| `<sink>.cycle_time.mean` | Mean time from creation to sink, over items reaching the sink after warm-up |
| `<server>.availability` | Time the server is not stopped by `stop_at_failed` (#809) and at least one unit is not failed (a unit slowed by a failure with `speed` counts as failed, #356), over the period; 1 without a failure. Time-weighted over the observed period like the other time-weighted statistics. One `failure` without `per_unit` fails one unit at a time ("Failure"), so a server of capacity 2 or more then always has availability 1 (confirmed at M4, AKS-107; owner to confirm) |
| `<server>.scheduled_fraction` | Integral of scheduled capacity over nominal capacity times the period; 1 without a schedule. The integral is over the observed period, of the scheduled capacity capped at the nominal capacity ("Schedule"); the nominal capacity is the server's own `capacity`, and a schedule on its pool does not change it (confirmed at M4, AKS-107; owner to confirm) |
| `<server\|queue\|store>.queue_length.mean` | Time-weighted average number waiting, not in service; for a queue, the items it holds, an item passing straight through not counted (see "Queue"; AKS-105, owner to confirm); for a store, the items waiting for stock, not those that hold their unit and are refused by the next block (the store's waiting items of "Branch rules"; M4-20, #255) |
| `<server\|queue\|store>.queue_length.max` | Largest number waiting at any instant in the observed period |
| `<queue>.wait.mean` | Mean time an item spends in the queue, from its arrival to the moment it moves to the next block, over items moving on after warm-up; an item passing straight through counts 0 s, and a discarded item is not counted (confirmed at M4, AKS-105; owner to confirm) |
| `<batch>.wait.mean` | Mean time from an item's arrival at the batch to its release, the moment its batch moves on to the next block (later than forming when that block refuses it), over the items of batches moving on after warm-up, whenever each item arrived; a unit counts once, a batch of batches as its batches (confirmed at M4, AKS-105; owner to confirm) |
| `<pool>.utilization` | As a server, over the pool's units: the granted pool units, counted at each instant at most up to the pool's available (scheduled) capacity, its absent units left out ("Absenteeism", #782), integrated over the observed period and divided by the integral of that capacity; a pool unit held by a finished item refused downstream is busy; NaN when the pool has no capacity over the whole period (confirmed at M4, AKS-107; owner to confirm) |
| `<store>.stock.mean` | Time-weighted stock on hand over the observed period; units taken by items refused downstream are no longer on hand (confirmed at M4, AKS-106; owner to confirm) |
| `<store>.stockouts` | Items that found stock at zero, counted when they arrive, at or after warm-up: a count of items, like `<sink>.count`, not a rate; an item that arrives before warm-up and gets its unit after it is not counted (confirmed at M4, AKS-106; owner to confirm) |
| `<store>.orders` | Orders placed at or after warm-up, counted when placed, divided by the period: a rate, like throughput (confirmed at M4, AKS-106; owner to confirm) |
| `<source>.created` | Items created after warm-up |
| `<server\|queue\|batch>.wait.p50`, `.p90`, `.p95`, `.max`; `<sink>.cycle_time.p50`, `.p90`, `.p95`, `.max` | The time that 50%, 90% and 95% of the observations behind the `.mean` are within, and the largest ("Percentiles"; #819) |
| `<server\|queue>.wait.within_target`, `<sink>.cycle_time.within_target` | The share of the observations behind the `.mean` that are at most the block's `wait_target` or `time_target`; reported only where that setting is given ("Percentiles"; #819) |
| `<sink>.count` | Items reaching the sink after warm-up |
| `<sink>.items` | Items reaching the sink after warm-up, every item inside a batch or an assembly counted, where `<sink>.count` and `<sink>.throughput` count the batch or assembly as one; equal to `<sink>.count` without them (#820) |
| `<server>.state.<state>`, `<pool>.state.<state>` | The share of its units' time in each state ("How a station spends its time"; #820) |
| `<server>.<type>.wait.<statistic>`; `<sink>.<type>.cycle_time.<statistic>`, `<sink>.<type>.count`, `<sink>.<type>.throughput` | The same over the items of one of the block's `types` ("Item types"; #1164), `.within_target` with a target; an item of no type is in the block's own results only |
| `<measure>.passed`, `<measure>.rate` | Items that came to the measure at or after warm-up, and that number divided by the period; a batch counts once ("Measures"; #1172) |
| `<measure>.value.mean`, `.min`, `.max`, `.total` | Over those items, the mean, the smallest, the largest and the sum of `value`, a plain number; without an item the sum is 0 and the others are not defined, nor is a sum beyond the largest float; the sum is kept exactly and rounded once, for it and for the mean |
| `<measure>.time.<statistic>` | Over those that had come to the measure named in `since`, the time since: `.mean`, `.p50`, `.p90`, `.p95`, `.max`, and with `time_target` `.within_target`, as "Percentiles" says |
| `<server>.interrupted` | Of a server with `interrupts`: how often an item in service was interrupted at or after warm-up, divided by the period, a rate; an item can be interrupted more than once ("Discipline"; #1180) |
| `<failure>.wait.<statistic>` | Of a failure with `repair_pool`: over the repairs whose person came at or after warm-up, the time from the failure, or the planned stop, until then: `.mean`, `.p50`, `.p90`, `.p95`, `.max` ("Repair by a person"; #922) |
| `<failure>.queue_length.mean`, `.max` | Of such a failure: the time-weighted average and the largest number of units that wait for a person |
| `<server\|queue>.reneged` | Items that left the block's waiting line when their patience ran out ("Reneging"), counted when they leave, at or after warm-up, divided by the period: a rate, like `discarded`; 0 without `patience` (#353) |
| `<source>.discarded`, `<queue>.discarded` | Items discarded after warm-up, divided by the period: a rate, like throughput. A source discards an item its next block refuses; a `queue` with `on_full` `discard` an item arriving when it is full; a batch discarded counts once (confirmed at M4, AKS-105; owner to confirm) |
| `model.wip.mean` | Time-weighted number of items in the system: created and not yet at a sink or discarded |
| `model.wip.start`, `model.wip.end` | The number of items in the system as the observed period begins, before any event at that instant, and as the run ends (#819) |

- The observed period runs from the end of warm-up to the end of the run.
- An event at exactly the end of warm-up belongs to the observed period: counts and observations take events at or after warm-up (an item reaching a sink at that instant counts, and so does a wait whose service starts then).
  Time-weighted statistics integrate only over the period, so an item in service across the end of warm-up adds only the part of its service after it.
  `queue_length.max` is the largest of the value held at the end of warm-up and every value taken during the period, including one held for no time.
  Proposed default (AKS-98), owner to confirm.
- A mean over no items (`wait.mean` or `cycle_time.mean` in a replication where no item qualifies) is undefined, and the replication's value is NaN (spec 1 "Tables for the `process` domain").
  Proposed default (AKS-98), owner to confirm.
- Items still in the system at the end are not counted in waits or cycle times.
- Across replications: the reported mean is the mean of replication means.
  The half-width is t(1 − (1 − confidence)/2, n − 1) times the sample standard deviation of the replication means (n − 1 denominator), divided by √n.
  The t quantile comes from `scipy.stats.t.ppf`; no table is hard-coded.
  A half-width of at most 10⁻¹² of the mean is the rounding of the numbers and not a spread, so it is 0.
  Between scenarios and between the settings of a search, two values that differ by at most 10⁻¹² of the larger are equal (#1056).
  Per-replication statistics are the adapter's; this across-replication line is computed by the experiment manager for every adapter.
- A replication value that is NaN (a mean over no items, above) is left out: the mean and half-width are over the n values that remain, with t at n − 1 degrees of freedom, and `summary.json` reports n with each metric (spec 1 "Run folder and results").
  With n = 1 the half-width is undefined, and with n = 0 the mean too; an undefined value is written `null`.
  Proposed default (AKS-102), owner to confirm.
- Between scenarios: for each metric and each pair of scenarios the difference is computed per replication (same replication number, same streams) and reported as a mean with a half-width from the paired differences; an interval excluding zero is reported as separated.
  Precisely (AKS-102, proposed default, owner to confirm): each pair is taken in the experiment's scenario order and the difference is the later scenario's value minus the earlier's; a replication is paired only when both values are not NaN, and n is the number of pairs; the mean and half-width follow the across-replication rule at the experiment's `confidence`; separated means n ≥ 2 and |mean| > half-width (strict, so a difference of exactly 0 with no spread is not separated).
- Time series are recorded every `record_interval` for every time-persistent statistic, in the `timeseries` table of spec 1.
  In M2 these are, per server, `<server>.queue_length` (items waiting) and `<server>.utilization` (busy units, blocked ones included, over `capacity`), and `model.wip` (items in the system); each is its summary metric without `.mean`, so its time average is that metric.
  From M4 each `queue` adds `<queue>.queue_length`, for its `queue_length.mean`, and from M19 each `store` adds `<store>.queue_length` after its `<store>.stock` (#255); a `batch` and an `unbatch` add none, since `<batch>.wait.mean` is not time-persistent (AKS-105, owner to confirm).
  Each `resource_pool` adds `<pool>.utilization` (AKS-107, owner to confirm).
  For a server or pool with a schedule, a failure or `absenteeism`, a `utilization` sample is the busy units, at most the available capacity, over the available capacity, and 0 while no capacity is available; its time average is then not the summary metric, which is a ratio of two integrals.
  Without a schedule, a failure or `absenteeism` it is busy units over `capacity`, as before.
  Each `store` adds `<store>.stock`, the stock on hand, for its `stock.mean`; `<store>.stockouts` and `<store>.orders` are counts, not time-persistent, so they have none, whatever the summary's "each comes as … a time series" says (AKS-106, owner to confirm).
  Samples are taken at k × `record_interval` for k = 0, 1, 2, … while the time is before the end of the run, from the run start and through warm-up, so there is a sample at 0 s and none at the end.
  A time short of the end by less than a billionth of `record_interval` counts as the end, so the rounding of `length` / 200 (for example 200 × (29 s / 200) is just below 29 s) never adds a 201st sample.
  A sample is the value after every event due at that instant.
  Sampling adds no event and draws no random number, so it changes no other result.
  Proposed default (AKS-99), owner to confirm.
- Warm-up check (kept over MSER-5 and Welch's method by the M3 research note `docs/research/spec-2-output-analysis.md`; the 99% level and the 5% threshold are its settings; the check is kept for 0.x, E1 M3-2, after the comparison with MSER-5 on the templates in `docs/research/spec-2-warmup-mser5.md`; `docs/decisions/2026-12-04-warmup-check-stays.md`): for each time-persistent statistic the means over the first and second halves of the observed period are compared across replications as a paired difference; if the 99% interval excludes zero and the difference exceeds 5% of the mean, `summary.json` carries W210.
  The 99% level is chosen because a 95% interval would flag about one correct steady-state run in twenty per statistic.
  Precisely (AKS-129):
  - **Input.** Every metric of the run's `timeseries` table (in M2 `<server>.queue_length`, `<server>.utilization` and `model.wip`), for each scenario of the experiment.
    A replication's observed samples are its samples with `time_s` at or after `warmup` (the same boundary as every other statistic), in time order; J is their number, the same in every replication.
    The check uses the samples as they are, not a time-weighted integral.
  - **Halves.** With h = ⌊J/2⌋, the first half is the first h observed samples and the second half the last h; when J is odd the middle sample is in neither.
    A metric with J < 2 is not checked.
    Where the load comes and goes, by a `schedule`, an `opening_hours` or an `arrival_rate`, halves that cut a day apart differ by the clock, so whole periods are compared: of the k whole `load_period`s observed (spec 1), the first half is the first ⌊k/2⌋ and the second the last ⌊k/2⌋, up to but not at the end of the run (#1142).
    Each sample of the first half is compared with the mean of the second half's just before and just after it in the period, and what the replications' averages change by within those two is taken off d̄: a `record_interval` close to a day samples the nights in one half and the days in the other; a sample whose two are more than a thirtieth of the period apart (48 minutes of a day, in which a longer break would be seen) is left out, and with none left, as at a run of 57 or 199 days with the default sampling, the metric is not checked.
    With k < 2 nothing is checked; the finding `unfinished` (spec 4) still tells of a queue that is left.
  - **Statistic.** For replication r of n: d_r = (mean of the second half) − (mean of the first half), and m_r = the mean of all J observed samples.
    d̄ and m̄ are the means of the d_r and the m_r over the n replications; s is the sample standard deviation of the d_r (n − 1 denominator), and the half-width is t(0.995, n − 1) × s / √n, with t from `scipy.stats.t.ppf`.
    The level is 99% whatever the experiment's `confidence`.
    n is at least 2 (E170), so the quantile is always defined; when s is 0 the half-width is 0.
  - **Changed.** A metric has changed in a scenario when |d̄| > half-width and |d̄| > 0.05 × |m̄| (both strict).
    A constant series has d̄ = 0 and never changes.
    A metric with m̄ = 0 is not reported as changed, since a change as a percentage of its mean is undefined; every Phase 1 series is at least 0, so its m̄ is 0 only when every sample is (AKS-102, owner to confirm).
  - **Warning.** When at least one metric has changed in at least one scenario, `summary.json` `warnings` carries exactly one W210 issue for the run, not one per metric: `component` null; `path` `/experiments/<index>/warmup`, the experiment's position in the model file's `experiments` array (where the key belongs when `warmup` is absent); `message` "Results were still changing after warm-up: " followed by, for each changed metric in scenario order and then `timeseries` row order, "<metric> in scenario <scenario> changed by <p>% of its mean between the first and second halves of the observed period", joined by "; " and ending with a full stop, where p is 100 × |d̄| / |m̄| rounded to the nearest whole number (a half rounds up; AKS-102); `hint` "If work starts out empty and settles, lengthen 'warmup' and run again. If a queue keeps growing, a longer warm-up does not help: add capacity or reduce the arrivals."
    (#1017).
    The W210 issue follows the adapter's warnings in `warnings` (spec 1 "Run folder and results").
    The check computes nothing else and changes no other result.
  - **Scope.** A plain experiment, and of a search only the best candidate's confirmation, whose results the summary reports, its scenario named `default` (each listed scenario's best confirmation, by its id, #254; decided at M5, AKS-109, owner to confirm; see "Simulation-based optimization").
  - Simplest readings of the proposal (AKS-129), owner to confirm: the samples rather than a time-weighted integral, the halves by sample count, one warning per run, its path, message and hint, and the scope.


### Percentiles

A percentile is worked out in each replication from the observations that its `.mean` averages, and then averaged across the replications like any metric, with its interval ("Replications"; #819; `docs/decisions/2026-12-26-percentiles-and-unfinished-items.md`, a reading).
Of n observations in order, the first numbered 0, the percentile p is at rank (n − 1)p; between two ranks it lies between their observations in proportion (type 7 of Hyndman and Fan, "Sample quantiles in statistical packages", 1996).
Up to 65,536 observations of one block in one replication are kept as they are; beyond that they are counted in classes 0.1% wide, each read as its middle, so the percentile is within 0.05% and the largest is exact.
With no observations each is NaN, like the mean.
With a `wait_target` on a server or a queue, or a `time_target` on a sink, the share of the same observations that are at most the target is `.within_target`, so "80% of calls answered in 20 s" is a `wait_target` of 20 s and a limit `wait.within_target` >= 0.8; an item that left before it was served has no wait ("Reneging") and is not in the share.
A time is a difference of two readings of the clock, so one that is over the target by no more than their rounding (1e-10 of the run's length) meets it.
Items still waiting or inside at the end have no observation, so in a system that cannot keep up every one of these, and the mean, depends on the run's length; the finding `unfinished` says so (spec 4).

### How a station spends its time

`utilization` counts a unit that holds a finished item as busy, so in a blocked line a station can read 100% while it works far less.
The shares of time tell the two apart (#820; `docs/decisions/2026-12-26-how-a-station-spends-its-time.md`, a reading).
At every instant each of a server's `capacity` units, or a pool's, is in one state; a share is the time-weighted number of units in it over the observed period, divided by `capacity`, so the shares of one station add up to 1.

| State | A unit is in it while |
| --- | --- |
| `working` | it serves an item |
| `setup` (servers with `types`) | it is set up for an item of another type ("Item types"); `utilization` and `utilization.working` count it as busy, since the station cannot do more |
| `blocked` | it holds an item that cannot go on: a server's unit, a finished item that the next block refused ("Blocking"); a pool's, such an item or one whose server unit has failed |
| `waiting` (servers only) | it holds an item that waits for a pool unit ("Pool") |
| `down` (servers only) | it has failed, whatever item it holds, or `stop_at_failed` stops it while it is free ("Failure") |
| `off_shift` | it is free, could not take an item, and is not scheduled ("Schedule") or, of a pool, absent ("Absenteeism") |
| `idle` | none of these: it could work and has no item |

- A unit that finishes its item after its shift ended is working until then, though `utilization` leaves that time out.
- Which free units are off shift isn't told by the model, only how many are.
  As many are idle as could take an item now, by the available capacity of "Failure"; of the rest, as many are off shift as are not scheduled, and the others are down.
  So a failed unit costs nothing while the units that work suffice for the shift (`crew` `moves`).
- A unit slowed by a failure with `speed` works while it serves.

### Benchmark definitions

Each benchmark is a folder `benchmarks/<case>/` holding `model.json` (fixed `seed`) and `expected.json`: a list of `{metric, value, method, source, milestone}` where method is `three_se` (stochastic simulation), `exact` (deterministic, four significant figures) or `sig_figs_4` (optimization).
`tests/benchmarks/test_benchmarks.py` is parametrized over these folders, carries marker `benchmark`, and runs in `bash scripts/check.sh`; cases whose milestone is later than the current one are skipped.
`benchmarks/not_checked.json` says for every case, those of spec 5 too, what it does not check; a case it leaves out fails (#846).
Features that share capacity (failure, shift, pool, blocking) have a known wait for each pair, and a new one of them is checked against each of the others.
Each engine's answer is also checked against its own model, with no known answer needed (`tests/benchmarks/test_own_model.py`, which fails for an installed engine without such a check): a plan meets its bounds and limits, a stepped answer stays at half the step, and a simulation's waits agree with the length of its queue (Little's law).

| Case | Settings | Known answer | Milestone |
| --- | --- | --- | --- |
| M/M/1 | Exponential arrivals, mean 2 min; one server, exponential service, mean 1.5 min | Mean wait 4.500 min; `queue_length.mean` 2.250; utilization 0.750; `cycle_time.mean` 6.000 min; throughput 30.0/h | M2 |
| M/M/2 | Exponential arrivals, mean 1 min; two servers, exponential service, mean 1.5 min | Mean wait 1.929 min; queue length 1.929; utilization 0.750; cycle time 3.429 min; throughput 60.0/h | M2 |
| Tandem | Arrivals mean 2 min; server A exponential mean 1.5 min; server B exponential mean 1 min; unlimited queues | A wait 4.500 min, B wait 1.000 min, utilizations 0.750 and 0.500, cycle time 8.000 min (Burke's theorem) | M2 |
| Delay | Arrivals mean 2 min → delay exponential mean 10 min → sink | `cycle_time.mean` 10.00 min; `model.wip.mean` 5.00 (Little) | M2 |
| Branch | Arrivals 30/h, weights a 0.3, b 0.7 | `sink_a` 9.00/h, `sink_b` 21.00/h | M2 |
| Batch and unbatch | Arrivals mean 1 min → batch size 5 → unbatch → sink | `batch.wait.mean` 2.000 min ((size − 1)/(2λ)); throughput 60/h | M4 |
| Resource pool | The M/M/1 model with server capacity 2 and `pool` naming a pool of capacity 1 | Wait 4.500 min; with pool capacity 2 and the M/M/2 arrivals, 1.929 min | M4 |
| Failure | The M/M/1 server with `time_to_failure` exponential mean 100 min, `time_to_repair` exponential mean 25 min | Availability 0.800 | M4 |
| Schedule, deterministic | Arrivals constant every 8 h, first at 1 h; service constant 1 h; shift capacity 1 from 0 h to 8 h each day, 0 otherwise; 2 replications of 204 h with 12 h warm-up, so that the observed period is exactly eight whole days | `wait.mean` 8.000 h exactly (steady-state waits 15, 8, 1 h); utilization 0.3750 (24 h busy over 64 h available); `scheduled_fraction` 0.3333 (64 h over 192 h) | M4 |
| Opening hours | Two sources, constant every 2 h, and one server of capacity 1, constant service 45 min, all open from 8 h to 12 h and from 13 h to 17 h; 2 replications of 240 h with 24 h warm-up | Each source creates 4 items a day; mean wait 22.5 min; utilization 0.750; `scheduled_fraction` 1/3 | M21c |
| Queue, loss | Arrivals 30/h → queue capacity 2 → server capacity 1, `queue_capacity` 0, exponential mean 1.5 min | Throughput 25.37/h (M/M/1/3 loss 0.1543); `source.discarded` 4.63/h | M4 |
| Store, deterministic | Arrivals constant every 6 min → store initial 100, `reorder_point` 30, `order_quantity` 100, `lead_time` constant 123 min (chosen so a delivery never coincides with a demand) → sink; 2 replications of 1,000 h, warm-up 100 h | `stock.mean` 60.0; orders 0.100/h; stockouts 0 | M4 |
| Store with a backlog | Arrivals constant every 6 min → store initial 15, `reorder_point` 5, `order_quantity` 10, `lead_time` constant 63 min (a delivery 3 min after a demand) → sink; 2 replications of 1,000 h, warm-up 100 h | `stock.mean` 1.25; orders 1.000/h; stockouts 4,500 | M13 |
| Periodic review (R, S) | Poisson demand of 5 a day (exponential interarrival, mean 4.8 h) → store initial 20, `order_up_to` 20, `review_period` 24 h, `lead_time` constant 48 h → sink; 30 replications of 48,000 h, warm-up 240 h | `stock.mean` 7.5594, fill rate 0.958096 so `stockouts` 416.948 over the 1,990 observed days, `queue_length.mean` 0.059393, `orders` (1 − e⁻⁵) a day (CWI note on inventory models, eq. 3.10) | M19 |
| Orders in multiples (R, s, nQ) | Arrivals constant every 6 min from 3 min → store initial 30, `reorder_point` 20, `order_quantity` 4, `multiples` true, `review_period` 1 h, `lead_time` constant 30 min → sink; 2 replications of 1,002 h, warm-up 2 h | `stock.mean` 13.0; `orders` one an hour (alternately 8 and 12 units); `stockouts` 0 | M19 |
| Priority, two classes | Two Poisson sources, 0.3/min with `attributes` class 1 and 0.4/min with class 2, into one server, exponential service of mean 1 min, `discipline` `priority` by class → branch `attribute` by class → a sink per class | `exit_high.cycle_time.mean` 120 s and `exit_low.cycle_time.mean` 260 s (waits 1 min and 10/3 min, Cobham's formula), `till.wait.mean` 140 s, `till.utilization` 0.7, `exit_high.throughput` 0.3/min | M19 |
| Item types | Two Poisson sources, 0.3/min of class 1 and 0.2/min of class 2, into one server with `types` quick and slow, exponential service of mean 30 s and 2 min, `discipline` `priority` by class → a sink with the same `types` | `till.quick.wait.mean` 61.76 s and `till.slow.wait.mean` 137.25 s (Cobham's formula, W0 0.875 min), `till.wait.mean` 91.96 s, `exit.quick.cycle_time.mean` 91.76 s, `exit.slow.cycle_time.mean` 257.25 s, `till.utilization` 0.55, `exit.quick.throughput` 0.3/min | M24a |
| Interruption | "Item types" with `interrupts` `true` | `exit.quick.cycle_time.mean` 35.29 s and `exit.slow.cycle_time.mean` 278.43 s (preemptive resume M/G/1), `till.quick.wait.mean` 5.29 s, `till.interrupted` 0.12/min, `till.utilization` 0.55 | M24 |
| Repair person | Poisson source of 0.5/h → server `machines` of 3 units, exponential service of mean 1 h → sink, with a `failure` of `time_to_failure` exponential mean 10 h, `time_to_repair` exponential mean 2 h, `per_unit` `true` and `repair_pool` one `mechanic` | `machines.state.down` 0.2161 (2.352 of 3 machines up; 2.5 with a mechanic for each), `breakdowns.queue_length.mean` 0.1780, `breakdowns.wait.mean` 45.41 min, `mechanic.utilization` 0.4703 | M24 |
| Expressions on items | Poisson source of 0.9/min with `length` uniform on 0 to 2 → `assign` of `area` = `length * $width`, width 3 → branch `condition` `area >= 2 and area < 4` → server `press`, 30 s × `area`, then delay 1 min × `length` → sink; the others → server `saw`, exponential of mean 15 s × `area` → sink | `press.wait.mean` 38.18 s and `saw.wait.mean` 54.55 s (Pollaczek and Khinchine), `press.utilization` and `saw.utilization` 0.45, `pressed.cycle_time.mean` 188.18 s, `pressed.throughput` 0.3/min |
| Shared units | A patient each hour at random → server `admit`, exponential of mean 10 min, `pools` one `bed` of 1, `keep` → server `treat`, mean 20 min, `give_back` → sink; an operation each 6.25 min → server `operate`, mean 10 min, `pools` 2 of 4 `nurse` and 1 of 3 `doctor` → sink | `admit.wait.mean` 23.33 min, `treat.wait.mean` 0, `bed.utilization` 0.5; `operate.wait.mean` 17.78 min, `nurse.utilization` 0.8, `doctor.utilization` 0.5333 | M24 |
| Measures | M/M/1, 0.5/min in and 1/min served, between measures `came` and `served` (`since` `came`, `time_target` 4 min, `value` `size ^ 2`, size uniform on 1 to 3), then a delay of 10 min → sink | `served.time.mean` 2 min, `served.time.p90` 4.605 min, `served.time.within_target` 0.8647, `served.value.mean` 13/3, `served.rate` 0.5/min |
| Set-ups | An item every 5 min, of type a, b or c with shares 1/2, 1/4, 1/4, into one server of constant 4, 6 and 8 min with a set-up for each pair of types, from 2 to 12 min | One item each 9.75 min (mean service 5.5 min, mean set-up 4.25 min): `exit.throughput` 1/585 per s, half of it a and a quarter c; `machine.state.setup` 0.4359 and `machine.state.working` 0.5641 | M24a |
| Attribute routing | Poisson arrivals 1/min, `attributes` kind drawn from 1, 2, 2, 2 → branch `attribute` by kind → kind 1 to one sink, kind 2 to another | `exit_one.throughput` 1/4 per min, `exit_two.throughput` 3/4 per min (thinning) | M19 |
| Arrival rate | A source with `arrival_rate` 75/h from 8 h to 12 h and 48/h from 12 h to 17 h (JaamSim's example: one every 0.8 min to noon and every 1.25 min after) → sink; 100 replications of 24 h, and of 12 h for the noon case, no warm-up | `exit.count` 540 a day (300 + 240) and 300 to noon (JaamSim User Manual 2021-04, section 13.6) | M19 |
| M/M/1+M (reneging) | Exponential arrivals, mean 1 min; one server, exponential service, mean 1 min; `patience` exponential, mean 2 min (θ = 0.5/min) | `reneged` 0.313035/min (P(abandon) 0.313035), `queue_length.mean` 0.626071, throughput 0.686965/min (Palm's model; Mandelbaum and Zeltyn 2005, sections 3 and 4.5–4.6) | M19 |
| Assembly, deterministic | Source `a` every 1 min and `b` every 1.5 min, both from 0, into `assemble` with `parts` a 2 and b 1 → sink; 2 replications of 100 h, no warm-up | `exit.count` 3,000 (item k is made at 2k + 1 min); `b.created` 4,000 (1,000 left waiting) | M19 |
| Failure per unit | The M/M/2 model with a `failure` of `time_to_failure` exponential mean 100 min, `time_to_repair` exponential mean 25 min and `per_unit` `true` | `availability` 0.96 (each unit up 0.8, at least one of two up 1 − 0.2²) | M19 |
| Capacity under failures | Three units that always have items waiting (one every 0.5 min, `queue_capacity` 100), service exponential mean 3 min, with a `failure` of `time_to_failure` exponential mean 100 min, `time_to_repair` exponential mean 25 min and `per_unit` `true` | Throughput c·A·μ = 3 × 0.8 / 3 min = 0.8 per min; `utilization` 1 (#786) | M23 |
| Crew and breakdowns | Three lines of ten machines with a schedule of 2 all day, always items waiting, service exponential mean 1.5 min, `queue_capacity` 100, with a `failure` of `time_to_failure` exponential mean 100 min, `time_to_repair` exponential mean 25 min and `per_unit` `true`; the lines take the default `crew`, `crew` `stays`, and `stop_at_failed` 3; 30 replications of 200 h with 10 h of warm-up | Throughput 80.0, 20.2 and 56.7 per hour (the first from the binomial number of machines down, the others from the balance equations of the Markov chain, derived in `expected.json`); `availability` of the third 0.6778 = P(at most 2 of 10 down) (#809) | M23 |
| Linked decision | Minimize 40 open + ship + 3 buy with ship + buy ≥ 29 and ship ≤ 100,000,000 open, `open` yes or no | Objective 69: open 1, ship 29, buy 0; it was 29 with the route closed before #787 (#846) | M23 |
| Features that share capacity | Six lines of four items, at 60, 61, 62 and 63 min, constant service 10 min, one line for each pair of failure, shift, pool and blocking (a next server of one unit, no queue and 15 min) | `wait.mean` and `cycle_time.mean` of each line, worked by hand item by item in `expected.json`: failure and shift (`crew` `stays`) 9 and 24 min, failure and pool 6.25 and 21.25, failure and blocking 7.5 and 48.25, shift and pool 6 and 16, shift and blocking 11.25 and 46, pool and blocking 7.5 and 46 (#846) | M23 |
| Preventive replacement | One unit, lightly loaded; `time_to_failure` uniform 0 h to 10 h, `time_to_repair` constant 2 h, `preventive` age 6 h and duration constant 1 h | `availability` 4.2/5.8 = 0.724138 (renewal-reward: E[min(X, 6 h)] = 4.2 h up, 0.6 × 2 h + 0.4 × 1 h down) | M19 |
| Partial availability | A saturated server (items every 0.5 min, `queue_capacity` 1, service constant 1 min) with a `failure` up constant 90 min, then slowed to `speed` 0.5 for constant 30 min; 100 h | `exit.count` 5,249 (renewal-reward: (90 · 1 + 30 · 0.5)/120 = 0.875 of the nominal rate, 105 items per 120 min cycle, 50 cycles, the completion at the run's end not counted); `availability` 0.75 | M19 |
| Learning curve, 80% | 1,000 items, one every 1,000 s, into a server of capacity 1 with constant `service` 1,000 s and `learning_rate` 0.8; 2 replications of 300 h, no warm-up | Unit times 1, 2, 3, 4, 5, 10, 50, 100, 500, 1000: 1000, 800, 702, 640, 596, 477, 284, 227, 135, 108 s after rounding (ICEAA table, spec 5 "Benchmarks"); `cycle_time.mean` 158.67 s, the mean of 1000 n^b over the 1,000 units; `utilization` 0.14692; `exit.count` 1,000 | M24 |
| Absenteeism | Two lines, each with all its items created at 0 s and constant service of 1 h, a server and a pool of equal `capacity`: a, 5 units, `absenteeism` p 0.1 and `shift` 8 h; b, 4 units, p 0.25, under a schedule of 4 units from 0 h to 8 h and 2 from 8 h to 16 h each day | Mean available capacity = scheduled capacity × (1 − p), read as the server's `utilization`: a 0.9 (4.5 of 5 units), b 0.375 (285 of 760 unit-hours); a's throughput 4.5/h; each pool's `utilization` 1 | M24 |
| Blocked line, deterministic (#820) | An item each minute into a press of constant 2 min with 5 places to wait, which feeds an oven of constant 3 min with none; 2 replications of 6 h, 1 h warm-up | The press's `utilization` 1, of which `state.working` 2/3 and `state.blocked` 1/3; the oven's `state.working` 1 | M21a |
| Overloaded day, deterministic (#819) | An item every 15 min from 0 h to one server of constant 30 min; 2 replications of 24 h, no warm-up | 96 created, 47 at the sink, `model.wip.start` 0 and `model.wip.end` 49; `wait.p50` 352.5, `.p90` 634.5, `.p95` 669.75 and `.max` 705 min; `cycle_time.p50` 375, `.p90` 651, `.p95` 685.5 and `.max` 720 min; within targets of 6 h, 25 of 48 waits and 23 of 47 times | M21a |
| Product mix | Maximize 45 chairs + 80 tables; wood 5 and 20 per unit, 400 available; labour 10 and 15 per unit, 450 available | 24 chairs, 14 tables, profit 2,200 (unique: dual values 1 and 4 both positive) | M5 |
| Knapsack (binary) | Maximize 10a + 13b + 8c + 7d, 5a + 6b + 4c + 3d ≤ 10 | 21 with b = c = 1 | M5 |
| Assignment (binary) | 3×3 costs [[9, 2, 7], [6, 4, 3], [5, 8, 1]], each row and column once | 9 | M5 |
| Diet (continuous) | Minimize 0.6x + y; 2x + 4y ≥ 8; 5x + y ≥ 10; x, y ≥ 0 | 2.178 at x = 1.778, y = 1.111 | M5 |
| Transport | Three depots (supply 300, 200, 250) to four customers (demand 180, 220, 150, 170), costs per unit [[4, 6, 9, 5], [7, 3, 5, 8], [6, 8, 4, 3]], minimize cost, supply at most and demand at least as given; the example of "Mathematical optimization in the model file" | Cost 2,690: north ships 180 to city, 20 to harbour and 70 to market; centre 200 to harbour; south 150 to park and 100 to market (unique: every unused route's reduced cost is positive) | M10 |
| Shortest path (indexed, alias, bounds per member) | Cormen, Leiserson, Rivest and Stein, *Introduction to Algorithms*, 3rd edition, Figure 24.6: arcs s→t 10, s→y 5, t→x 1, t→y 2, y→t 3, y→x 9, y→z 2, x→z 4, z→x 6, z→s 7; one unit from s to x as a network flow over `nodes` and its alias `to`, each arc's flow at most 1 (0 where there is no arc) | Length 9, by s, y, t, x (unique: s, t, x is 11, s, y, z, x 13, s, y, x 14) | M20 |
| Trade-off (two objectives) | Minimize x and y over x + y ≥ 2, x + 3y ≥ 3, 0 ≤ x ≤ 3, 0 ≤ y ≤ 2, by ε-constraint with 5 points | Front (3, 0), (1.5, 0.5), (1, 1), (0.5, 1.5), (0, 2); `objective` alone 0 | M20 |
| HS71 (nonlinear, `scip`) | Minimize x1 x4 (x1 + x2 + x3) + x3 with x1 x2 x3 x4 ≥ 25, Σ xi² = 40, 1 ≤ xi ≤ 5 | 17.0140 at (1, 4.743, 3.821, 1.379) | M20 |
| Six-hump camel (nonconvex, `scip`) | (4 − 2.1x² + x⁴/3)x² + xy + (−4 + 4y²)y² on [−3, 3] × [−2, 2] | −1.0316 | M20 |
| Server count (MINLP, `scip`) | Minimize 5s + 40w, w(s − 4) ≥ 4, s whole from 5 to 30 | 76.667 at s = 10 | M20 |
| Two of three sites (MINLP, `scip`) | Minimize Σ (xi − ti)² + fi yi, xi ≤ 3yi, Σ yi ≤ 2, t = (1.5, 2.5, 3), f = (0.8, 1.2, 2) | 5.45 at y = (0, 1, 1) | M20 |
| Machine count (simulation-based) | The coffee shop with parameter `tills` integer 1 to 5, objective minimize `till.wait.mean`, constraint `till.utilization >= 0.35` (feasibility judged on the mean), search budget 10, fixed seed | Best `tills` = 2 (theory: 1 till 4.500 min; 2 tills 0.245 min at utilization 0.375; 3 or more break the constraint); the test also enumerates all five and asserts the search's best equals the enumerated best. Because five candidates fit the budget this run takes the exhaustive path, so the same test repeats the search with budget 3 to exercise the Optuna path and asserts only that the reported best is feasible and that a second run with the same seed returns the same candidates and result | M5 |
| Pareto tills (#350) | The machine count with no constraint, `search.objectives` minimize `till.wait.mean` and maximize `till.utilization`, budget 10 (the exhaustive path), fixed seed | Every `tills` from 1 to 5 is on the front, each row of `search.front[tills=c]` at the Erlang C mean wait (270, 162/11, 30/17, 2430/11453 and 7290/313259 s) and utilization 0.75/c within three standard errors; the best, the front point best in the first objective, is 5 tills (`docs/research/m20-pareto-search.md`) | M20 |
| ZDT1 (#401) | 30 variables in [0, 1], f1 = x1, g = 1 + 9 (x2 + ... + x30) / 29, f2 = g (1 − √(f1 / g)), the formula in place of a simulation; `ithax.runs.pareto.NsgaII`, the Pareto search's driver, with population 100 for 20,000 evaluations, seed 1 (`tests/benchmarks/test_zdt1.py`) | IGD, the mean distance from 100 evenly spaced points of the front f2 = 1 − √f1 to the nearest point found (Coello Coello and Reyes Sierra 2004), below 0.01 (Zitzler, Deb and Thiele 2000; spec 5's trial: 0.00555 and 0.00564) | M20 |

Stochastic cases use 100 replications of 200 hours with 10 hours of warm-up unless stated.

How the M2 benchmark files read the table above (AKS-100, proposed default, owner to confirm):

- **Distributions.** Every arrival and service time in the M2 cases is exponential, and so is the delay's time; "Arrivals 30/h" is an exponential interarrival time of mean 2 min.
  Burke's theorem needs Poisson arrivals and exponential service at A for the tandem answers; the delay (Little) and branch (split) answers hold for any distribution but use the same arrivals.
- **Branch case.** One source feeds a branch with `rule` `probability`, routes `a` and `b` and weights 0.3 and 0.7; route `a` goes to sink `sink_a` and `b` to `sink_b`.
- **Metric names.** Each known answer is one metric the process adapter reports for one replication (spec 1 "Metric names"): a server's `wait.mean`, `queue_length.mean` and `utilization`, a sink's `cycle_time.mean` and `throughput`, and `model.wip.mean`.
  "Throughput" is the sink's; "cycle time" is the sink's, from creation, so the tandem's 8.000 min covers both stations.
- **Values.** `value` in `expected.json` is in the units the adapter reports: seconds for times, items per second for rates, and plain numbers otherwise (4.500 min is 270 s; 30.0/h is 1/120 per second).
  It is the exact closed-form value, not the rounding shown above (1.929 min is 810/7 s).
- **Estimate and standard error.** The estimate is the mean of the 100 replication values of the metric; the standard error is their sample standard deviation (n − 1 denominator) divided by √n.
  A missing metric or a NaN replication value fails the check.
- **Exact.** An `exact` check passes when the estimate and the known answer, each rounded to four significant figures, are equal.
- **Coverage run.** For each case, `pytest -m benchmark_coverage` runs the model with 20 consecutive seeds, starting at the seed in `model.json`; a seed passes when every check of the case passes, and the case passes the coverage run at 19 of 20 or better.

How the M4 benchmark files read the table (AKS-105, proposed default, owner to confirm), with the M2 rules above otherwise:

- **Queue, loss.** `benchmarks/queue_loss` (seed 1006): source `arrivals` with exponential interarrival times of mean 2 min ("Arrivals 30/h"), a `queue` `line` of `capacity` 2 with the default `on_full` `block`, a server `server` of capacity 1 with `queue_capacity` 0 and exponential service of mean 1.5 min, and sink `exit`.
  The line holds at most 3 items, so it is M/M/1/3: throughput is `exit.throughput`, λ(1 − P₃) = 37/5250 per second, and `source.discarded` is `arrivals.discarded`, λP₃ = 9/7000 per second, with P₃ = 27/175.
- **Batch and unbatch.** `benchmarks/batch_unbatch` (seed 1007): source `arrivals` with exponential interarrival times of mean 1 min, a `batch` `batch` of `size` 5 with no `timeout`, an `unbatch` `unbatch` and sink `exit`.
  `batch.wait.mean` is 120 s and throughput is `exit.throughput`, 1/60 per second: items, not batches, reach the sink.
- **Store, deterministic** (AKS-106, owner to confirm).
  `benchmarks/store_deterministic` (seed 1008, which nothing draws from: every time is constant): source `arrivals` with a constant interarrival time of 6 min, the first at 0 s, store `store` as the table says, sink `exit`; the table's 2 replications of 1,000 h with 100 h of warm-up replace the stochastic defaults.
  Every row is `exact`: `store.stock.mean` 60.0, `store.orders` 1/36,000 per second (0.100 per hour) and `store.stockouts` 0.
  Cycle arithmetic under "Store" above, in minutes: the position first falls to 30 after 70 withdrawals, at 414; that order arrives at 537 with 10 on hand (20 demands meanwhile), making 110; from then on each cycle is 100 demands, 600 min, with an order at 414 + 600n and a delivery at 537 + 600n, 3 min after a demand, so a delivery never coincides with a demand and the stock never reaches zero.
  Over a cycle the stock is 110 for 3 min, 109 down to 11 for 6 min each and 10 for 3 min, (330 + 6 × 5,940 + 30)/600 = 60.0; the observed period is 90 whole cycles, with 90 orders in 900 h.
  The engine's estimates equal these values exactly.
- **Store with a backlog** (#72).
  `benchmarks/store_backlog` (seed 1009, which nothing draws from) as the table says, every row `exact`.
  Cycle arithmetic in minutes, with the textbook position reviewed at every demand: the position starts at 15 and falls by one per demand, so the 10th demand (54) orders and every 10th after: orders at 54 + 60n, deliveries at 117 + 60n.
  Each 60-min cycle from a delivery has 5 on hand for 3 min, 4, 3, 2 and 1 for 6 min each and 0 for 33 min, the demands at 150 to 174 waiting, so `stock.mean` is (5 × 3 + 6 × 10)/60 = 1.25, and the observed period is exactly 900 cycles: 900 orders in 900 h and 4,500 stock-outs.
  The rule before #72, which left waiting items out of the position and reviewed only after a withdrawal, gives 0.0, 0.952 per hour and 9,000: its orders fall behind the demand and the backlog grows without limit.
- **Periodic review** (#355).
  `benchmarks/store_periodic` (seed 1041) as the table says, every row `three_se`.
  A cycle runs from one delivery to the next; at t into it the stock on hand is (S − D(L + t))⁺ and the backorders (D(L + t) − S)⁺, D Poisson of rate λ, so their means are (1/R) ∫₀ᴿ of their expectations: 7.559393 and 0.059393 (on hand minus backorders is S − λ(L + R/2) = 7.5).
  By PASTA the fill rate is (1/R) ∫₀ᴿ P(D(L + t) ≤ S − 1) dt = 0.958096, so 0.041904 of the 9,950 demands of the 1,990 observed days find no stock: 416.948.
  A review orders unless no demand came in the day: 1 − e⁻⁵ = 0.993262 a day.
  Each closed form was computed with scipy (`quad`, the Poisson pmf); the engine gave 7.5626 ± 0.0184, 411.1 ± 8.9, 0.05615 ± 0.00152 and 0.99370 ± 0.00031 a day.
- **Orders in multiples** (#355).
  `benchmarks/store_multiples` (seed 1042, which nothing draws from) as the table says, every row `exact`.
  Cycle arithmetic in minutes: demands at 3 + 6k, reviews at 60k, deliveries 30 min after a review, so no two coincide.
  The review at 0 finds 30 and orders nothing; at 60 it finds 20 and orders 4 (24); at 120, 14, ordering 8 (22); at 180, 12, ordering 12 (24); from then on a 2 h cycle alternates an hour from 14 on hand ordering 8 with an hour from 12 ordering 12, each 780 unit-minutes on hand, so `stock.mean` is 13.0 over the observed 500 cycles, with one order an hour and the stock never below 7.
  A fixed order of 4 would bring 4 units an hour against a demand of 10.
- **Priority, two classes** (#358).
  `benchmarks/priority_mm1` (seed 1043; the stochastic defaults) as the table says, every row `three_se`.
  Cobham's formula for a non-preemptive priority M/G/1 (A. Cobham, Operations Research 2(1), 1954): class k waits W0/((1 − σ(k−1))(1 − σk)), W0 = Σ λi E[Si²]/2 = 0.7 min with E[S²] = 2 min², σ1 = 0.3 and σ2 = 0.7, so 1 min and 10/3 min; each class's sink adds the 1 min service to its cycle time.
  The engine gave 119.49 ± 0.37 s, 258.44 ± 2.22 s, 138.9 ± 1.3 s, 0.6993 ± 0.0012 and 0.0049865 ± 0.0000093 per s.
- **Item types** and **Set-ups** (#1164).
  `benchmarks/item_types` (seed 1164) and `benchmarks/setup_sequence` (seed 1165), with the stochastic defaults, as the table says, every row `three_se`.
  Item types: Cobham's formula as in "Priority, two classes", with E[S²] 0.5 and 8 min², so W0 = (0.3 × 0.5 + 0.2 × 8)/2 = 0.875 min, σ1 = 0.15 and σ2 = 0.55; the quick wait 0.875/0.85 min and the slow 0.875/(0.85 × 0.45) min.
  Set-ups: the machine always has items waiting and the types are drawn independently, so the mean set-up is Σ p(i) p(j) s(i, j) over the pairs that differ: 1/8 × (6 + 8 + 2 + 10) + 1/16 × (12 + 4) = 4.25 min.
  The time from c to b is given with b, that from b to c is c's `setup`, and that from c to a the `setup` of `types`, so the three places a time may stand are all used.
- **Expressions on items** (#1168).
  `benchmarks/item_expressions` (seed 1168; the stochastic defaults) as the table says, every row `three_se`.
  With the length uniform on 0 to 2 m the area A is uniform on 0 to 6 m², so each branch thins the Poisson stream by a share of it, and each server is an M/G/1 queue of Pollaczek and Khinchine, W = λ E[S²]/(2 (1 − ρ)).
  The press has λ = 0.3/min and S uniform on 1 to 2 min, E[S²] = 7/3 min² and ρ = 0.45, so W = 7/11 min; the saw has λ = 0.6/min and S = A X with X exponential of mean 0.25 min, E[S²] = 2 × 0.0625 × 40/3 = 5/3 min² and ρ = 0.45, so W = 10/11 min.
  The walk of 1 min a metre takes 1 min on average, as the lengths that go to the press lie between 2/3 and 4/3 m.
- **Interruption** (#1180).
  `benchmarks/interruption` (seed 1180; the stochastic defaults) as the table says, every row `three_se`.
  In a preemptive resume M/G/1 queue an item of class k spends E[S_k]/(1 − σ(k−1)) + R_k/((1 − σ(k−1))(1 − σ_k)), R_k = Σ(i≤k) λi E[Si²]/2 (Gross and Harris, Fundamentals of Queueing Theory, section 3.4).
  With the numbers of "Item types", σ1 = 0.15, σ2 = 0.55, R1 = 0.075 min and R2 = 0.875 min: quick 0.5 + 0.075/0.85 = 0.588 min, slow 2/0.85 + 0.875/(0.85 × 0.45) = 4.641 min.
  A quick item interrupts when a slow one is served, the share 0.2 × 2 = 0.4 of the time, so 0.3 × 0.4 = 0.12 times a minute.
- **Repair person** (#922).
  `benchmarks/repair_person` (seed 922; the stochastic defaults) as the table says, every row `three_se`.
  It is the machine repairman model (Gross and Harris, Fundamentals of Queueing Theory, section 2.7): with r = λ/μ = 0.2 and n machines down, p_n = p_0 3!/(3 − n)!
  rⁿ, so 1/p_0 = 1 + 0.6 + 0.24 + 0.048 = 1.888.
  On average (0.6 + 0.48 + 0.144)/1.888 = 0.6483 machines are down, a share of 0.2161, and (0.24 + 0.096)/1.888 = 0.1780 wait; the mechanic is busy the share 0.888/1.888.
  A failure comes 2.3517/10 times an hour, so by Little's law its wait is 0.7568 h = 45.41 min.
- **Measures** (#1172).
  `benchmarks/measures` (seed 1172; the stochastic defaults) as the table says, every row `three_se`.
  The time in an M/M/1 queue is exponential with the rate μ − λ = 0.5/min: a mean of 2 min, 90% within 2 ln 10 = 4.605 min and 1 − e⁻² within 4 min; the walk after the second measure is not in it.
  The square of a size uniform on 1 to 3 has the mean 13/3.
- **Shared units** (#924).
  `benchmarks/shared_units` (seed 924; the stochastic defaults) as the table says, every random row `three_se`.
  A bed held for two exponential steps of 10 and 20 min is an M/G/1 server with E[S] = 30 min and E[S²] = 100 + 400 + 900 = 1,400 min²: with a patient each 60 min the wait is 1,400/60/(2 × 0.5) = 23.33 min (Pollaczek and Khinchine).
  Operations that need two of four nurses at once are an M/M/2 queue: a = 1.6, Erlang C 0.7111, a wait of 17.78 min.
- **Attribute routing** (#358).
  `benchmarks/attribute_routing` (seed 1044; the stochastic defaults) as the table says, every row `three_se`: an `empirical` kind of 1, 2, 2, 2 is 1 with probability 1/4, so the branch thins the Poisson stream into rates of 1/240 and 1/80 per s.
  The engine gave 0.0041465 ± 0.0000080 and 0.0124769 ± 0.0000126.
- **Learning curve** (#781).
  `benchmarks/learning_curve` (seed 1045, which nothing draws from) as the table says, every row `exact`: Σ 1000 n^b for n = 1 to 1,000 is 158,670.9230 s, over 1,000 items for the mean cycle time (no item waits, since none is served longer than the 1,000 s between two) and over 1,080,000 s for the utilization.
  The ten unit times of the published table, which no metric reports, are checked by `test_the_unit_times_are_the_published_table` (`tests/engines/process/test_learning_curve.py`), marked `benchmark`.
- **Absenteeism** (#782).
  `benchmarks/absenteeism` (seed 1046; the stochastic defaults) as the table says; the utilizations of the servers and the throughput are `three_se`, those of the pools `exact`.
  The items are created at once (`interarrival` 0 s, `max_items` 1,000 and 450), more than the run can serve, so every unit that is there is busy; a service of 1 h divides each shift, so no item runs past its shift, and the busy units of the server are the units there.
  The number there in a shift of n units is binomial(n, 1 − p), of mean n(1 − p).
  For b the observed hours 10 to 200 hold 6 h × 2, 7 × (8 h × 4 + 8 h × 2) and 8 h × 4, 380 scheduled unit-hours, of which 285 are there on average, over the 4 × 190 of the server.
  The engine gave 0.90034 ± 0.00275 and 0.37574 ± 0.00284, and 0.00125047 ± 0.00000381 items per s.
- **M/M/1 percentiles** (#819).
  `benchmarks/mm1` also checks them, every row `three_se`: the time in the system is exponential of mean 360 s, so the share 1 − q is within 360 ln(1/q) s: 249.5, 828.9 and 1,078.5 s; and P(W > t) = 0.75 exp(−t/360 s), so the wait is within 360 ln(0.75/q) s: 146.0, 725.4 and 974.9 s (Adan and Resing, section 4.4).
- **Overloaded day** (#819).
  `benchmarks/overloaded_day` (seed 1053, which nothing draws from) as the table says, every row `exact`; it loads with W201.
  Item i, from 0, arrives at 15i min, starts at 30i and leaves at 30(i + 1): items 0 to 47 start, waiting 15i, and items 0 to 46 leave, after 30 + 15i.
  The 90th percentile of the 48 waits is at rank 0.9 × 47 = 42.3, so 634.5 min.
- **Blocked line** (#820).
  `benchmarks/blocked_line` (seed 1052, which nothing draws from) as the table says, every row `exact`.
  Event by event, in minutes: the press finishes its first item at 2 and hands it to the oven, and its second at 4, while the oven works until 5.
  From 5 on the line repeats every 3: the oven takes the press's finished item, the press serves the next for 2 and holds it for 1 until the oven is free, and it always has another waiting.
  The hours from 1 to 6 hold 100 whole cycles.
- **Resource pool** (AKS-107, owner to confirm).
  `benchmarks/resource_pool` (seed 1009) holds both cases of the table in one model, as two lines that share nothing, since the harness runs one experiment and each component draws from its own stream: source `arrivals_a` (exponential interarrival times of mean 2 min) → server `server_a` (capacity 2, exponential service of mean 1.5 min, `pool` `pool_a` of capacity 1) → sink `exit_a`; and `arrivals_b` (mean 1 min) → `server_b` (capacity 2, mean 1.5 min, `pool` `pool_b` of capacity 2) → `exit_b`.
  With one pool unit, one item at a time is in service, first come first served, so line a is the M/M/1 queue: `server_a.wait.mean` 270 s, `server_a.queue_length.mean` 2.25 (an item holding a server unit while it waits for the pool unit is waiting, "Pool"), `pool_a.utilization` 0.75, and `server_a.utilization` 0.375, one busy unit of two for 0.75 of the time (a unit waiting for the pool is not busy).
  With two pool units and two server units, line b is the M/M/2 queue: `server_b.wait.mean` 810/7 s and `pool_b.utilization` 0.75.
  Every row is `three_se`.
- **Failure** (AKS-107, owner to confirm).
  `benchmarks/failure` (seed 1010): the M/M/1 file (source `arrivals`, server `server`, sink `exit`) with a `failure` `breakdown` targeting `server`, `time_to_failure` exponential of mean 100 min and `time_to_repair` exponential of mean 25 min.
  The failure process alternates up and down times on calendar time whatever the load ("Failure"), so `server.availability` is MTTF/(MTTF + MTTR) = 100/125 = 0.8 (an alternating renewal process), `three_se`.
  The server is heavily loaded: 0.5 arrivals per minute against 0.8 × 1/1.5 = 0.533 services per minute of available capacity, a utilization of 0.9375 of the available capacity; only availability is checked, as the table says, since it does not depend on the load.
- **Schedule, deterministic** (AKS-107, owner to confirm).
  `benchmarks/schedule_deterministic` (seed 1011, which nothing draws from: every time is constant): source `arrivals` with a constant interarrival time of 8 h and `first_arrival` 1 h, server `server` of capacity 1 with constant service of 1 h, a `schedule` `shift` targeting it with one shift `{start 0 h, end 8 h, capacity 1}` and the default `period` of 24 h, and sink `exit`; the table's 2 replications of 204 h with 12 h of warm-up replace the stochastic defaults.
  Every row is `exact`: `server.wait.mean` 28,800 s, `server.utilization` 0.375 and `server.scheduled_fraction` 1/3.
  Event by event, in hours: arrivals fall at 1 + 8k, three a day at 24d + 1, 24d + 9 and 24d + 17.
  The item of day 0 at 1 h is served at once (1 to 2 h); those at 9 h and 17 h arrive off shift and wait.
  Each day d ≥ 1 the shift opens at 24d with two items waiting from the day before: the one from 24(d − 1) + 9 starts at 24d (wait 15 h) and ends at 24d + 1, when the item of 24d + 1 arrives; whichever of the two events runs first, the queue is first in first out, so the one from 24(d − 1) + 17 starts at 24d + 1 (wait 8 h) and the new one at 24d + 2 (wait 1 h), and the server is idle from 24d + 3.
  No service crosses the shift end at 24d + 8.
  The observed period [12 h, 204 h) holds the eight shifts of days 1 to 8 and no part of day 0's: 24 service starts with waits 15, 8 and 1 h, mean 8 h; 3 h busy a day, 24 h, over 8 × 8 = 64 h available, 0.375; and 64 h of scheduled capacity over 1 × 192 h, 1/3.
  The engine's estimates equal these values exactly.

- **Opening hours** (#823).
  `benchmarks/opening_hours` (seed 1823, which nothing draws from): sources `walk_ins` and `calls`, server `desk`, sink `exit` and an `opening_hours` `day` naming the first three.
  Every row is `exact`: `walk_ins.created` 36, `desk.wait.mean` 1,350 s, `desk.utilization` 0.75 and `desk.scheduled_fraction` 1/3.
  Event by event: 2 h apart in open time are 8, 10, 13 (the fifth hour open begins at 13 h) and 15 h, and the next, due at closing time, comes at 8 h the day after.
  At each of them two items come together: one is served at once and the other after 45 min, and both are done after 90 min, before the next two and before closing time.

How the M5 optimization benchmark files read the table (AKS-108, proposed default, owner to confirm):

- **Files.** `benchmarks/product_mix` holds the example of "Mathematical optimization in the model file" below; `benchmarks/knapsack` has binary variables `a` to `d` and the constraint `weight`; `benchmarks/assignment` has binary variables `x_<row>_<column>` (rows and columns from 0), constraints `row_<r>` and `col_<c>` each summing three variables `==` 1, and minimizes the cost; `benchmarks/diet` has continuous variables `x` and `y` with lower bound 0 and constraints `nutrient_a` and `nutrient_b`.
  None has an experiment or a seed; each is solved once through the HiGHS adapter, and the coverage run skips them.
- **Rows.** Each row's `metric` is `objective` or `variables.<id>` of the solution, its `method` is `sig_figs_4`, and its `value` is the exact answer (98/45 for the diet's objective, 16/9 and 10/9 for its variables).
  Beyond the objective, which "Benchmarks" requires, every case also checks its variables: 24 chairs and 14 tables; b = c = 1 and a = d = 0; the assignment x_0_1 = x_1_0 = x_2_2 = 1 and the other six 0; x = 1.778 and y = 1.111.
  A solution whose `status` is not `optimal` fails every row.
- **Results.** HiGHS 1.15.1 gives 2,200 at (24.000000000000004, 13.999999999999998), 21, 9 and 2.177777777777778 at (1.777777777777778, 1.1111111111111112): every row passes.
  Every row passes with HiGHS 1.16.0 too (#132).

How the M5 machine-count file reads the table (AKS-109, proposed default, owner to confirm):

- **File.** `benchmarks/machine_count/model.json` is `examples/coffee_shop.json` (its experiment `base`: 30 replications of 200 h with 10 h of warm-up, seed 12345) with objective `wait` (minimize `till.wait.mean`), constraint `busy` (`till.utilization` `>=` 0.35) and `search` `{"objective": "wait", "budget": 10}`, so `search.replications` is its default, 10, and the five combinations take the exhaustive path.
  The harness runs it through the experiment manager (`run_experiment`).
- **Rows.** `search.best.tills` is the best candidate's value, one number judged by `sig_figs_4` like an optimization result: 2.
  `search.candidates[tills=1].till.wait.mean` (270 s), `search.candidates[tills=2].till.wait.mean` (27/110 min = 162/11 s) and `search.candidates[tills=2].till.utilization` (0.375) are the replication values of those candidates' confirmations, read with the adapter's `collect` from their `confirm-<n>` folders and judged by `three_se` over the 30 replications; such a row exists only for a confirmed candidate.
  Theory values from Erlang C (`docs/research/spec-2-benchmark-sources.md`, M5).
- **Results** at seed 12345 (SimPy adapter): best `tills` 2; 1 till 267.63 s (−0.50 SE from 270), 2 tills 14.572 s (−0.67 SE from 14.727) at utilization 0.37431 (−0.61 SE); 3 to 5 tills infeasible at the search stage (utilization 0.249, 0.187 and 0.149).
  The coverage run passed 20 of 20 seeds from 12345.

How the M10 transport file reads the table (AKS-123, owner to confirm):

- **File.** `benchmarks/transport/model.json` is the example of "Indexed problems" above, the indexed layout's first benchmark, with no experiment or seed, solved once through the HiGHS adapter like the M5 files.
- **Rows.** `objective` and each of the twelve `variables.ship[<depot>,<customer>]`, `sig_figs_4`, exact values (the six unused routes 0).
- **Certificate.** The plan is optimal because LP duality says so, not because a solver found it: the dual prices u = (0, −3, −2) for the supply limits (north, centre, south) and v = (4, 6, 6, 5) for the demand limits (city, harbour, park, market) satisfy u ≤ 0, v ≥ 0 and c_ij − u_i − v_j ≥ 0 on every route, with equality on the six used routes; the plan meets every limit (north has 30 left); and the plan's cost 180·4 + 20·6 + 70·5 + 200·3 + 150·4 + 100·3 = 2,690 equals the dual value Σ u_i s_i + Σ v_j d_j = −600 − 500 + 720 + 1,320 + 900 + 850 = 2,690.
  The reduced costs of the six unused routes are 3, 6, 2, 6, 4 and 4, all positive, so the optimum is unique.
  `tests/benchmarks/test_transport_certificate.py` checks these sums from the files (Hitchcock 1941; Dantzig 1951; any LP text's duality theorem, such as Hillier and Lieberman, chapter 6; the problem's numbers are this project's).
- **Results.** HiGHS 1.15.1 gives 2,690 at exactly these amounts, and the supply limits of centre and south and every demand limit tight; so does HiGHS 1.16.0 (#132).

The Optuna path (budget 3) is checked by `tests/runs/test_search.py`, not by a benchmark file, since its known answer is only that the best is feasible and the search repeats.

Every number above was recomputed by the council on 2026-11-05 and re-derived independently by the council's skeptic (queueing formulas, enumeration, and event-by-event simulation of the two deterministic cases).

### Reference values from the prototype (script and two model files not retained)

A throwaway translator produced these.
Only `coffee_shop.json` survives verbatim; the three-machine line and warehouse files and the script were not retained, so their rows are indicative and unverified.
At M1 both models were written fresh with M2 blocks only (the owner accepted them on 2026-11-09, B1), to these targets: three-machine line, weld utilization 0.85 to 0.92 and the other stations below 0.70; warehouse, throughput within 1% of 60 per hour and pack utilization 0.75 to 0.85.
The exact parameters were the M1 session's choice; note that with exponential arrivals and service a station at utilization 0.90 has a mean wait of nine service times (ρ/(1 − ρ)), so the prototype's 17.3 minutes would need a weld service time near 2 minutes or a lower-variance service distribution; reproducing it is not required.
M2 re-measured both and replaced the rows.
As written at M1 (AKS-93): `examples/three_machine_line.json` has arrivals 30 per hour into cut, weld and paint, single exponential servers with means 1.2, 1.8 and 1 min (utilizations 0.60, 0.90 and 0.50), and a constant 2 min transfer before paint; `examples/warehouse.json` has arrivals 60 per hour into pick (three exponential servers, mean 2 min, utilization 0.667), a probability branch sending one order in five through a constant 5 min inspection, and pack (one exponential server, mean 0.8 min, utilization 0.80).
No block in either loses items, so each throughput equals its arrival rate; "within 1% of 60 per hour" is the tolerance for the estimate M2 measured.
Each file's `meta.description` gives the queueing arithmetic.

M2 re-measured both (AKS-101): the three-machine line and warehouse rows below are the process adapter's, not the prototype's.
Each is the mean of the 30 replication means at the file's own experiment (seed 12345, 30 replications; the line 100 h with 20 h of warm-up, the warehouse 200 h with 10 h), plus or minus the 95% half-width t(0.975, 29) × sd / √30 of "Statistic definitions" (t from `scipy.stats.t.ppf`, 2.0452).
`tests/engines/process/test_example_models.py` reproduces every value.
The M/M/1 and M/M/2 rows keep the prototype's numbers, with the M2 benchmark's result beside them (100 replications at the benchmark seed; the deviation is in standard errors, as in "Benchmarks").

| Check | Result |
| --- | --- |
| M/M/1 mean wait | Prototype: 4.555 min, plus or minus 0.217; theory 4.500 lies inside. M2 benchmark `mm1` (seed 1001): 4.449 min, plus or minus 0.112, −0.90 standard errors from 4.500 |
| M/M/2 mean wait | Prototype: 1.946 min, plus or minus 0.087; theory 1.929 lies inside. M2 benchmark `mm2` (seed 1002): 1.937 min, plus or minus 0.039, +0.42 standard errors from 1.929 |
| Three-machine line | Measured at M2: weld utilization 0.901 plus or minus 0.011 (target 0.85 to 0.92); cut 0.600 plus or minus 0.007 and paint 0.495 plus or minus 0.006 (target below 0.70); weld mean wait 15.69 min plus or minus 2.09 (13.3% of the mean; theory 16.2); paint mean wait 0.951 min plus or minus 0.030 (theory 1.0, 3.3 standard errors below; seeds 1, 2 and 7 give +0.9, −0.4 and +0.7, and 300 replications at seed 12345 give −1.19, so a reroll, not a bias); cycle time 24.48 min plus or minus 2.11 (theory 25.0); throughput 30.01 per hour plus or minus 0.25 (theory 30). The prototype's row was weld 0.90, wait 17.3 min, the other two stations below 0.67 |
| Small warehouse | Measured at M2: throughput 59.99 per hour plus or minus 0.20, 0.02% below 60 (target within 1%); pack utilization 0.799 plus or minus 0.004 (target 0.75 to 0.85); pick utilization 0.666 plus or minus 0.003 (theory 2/3); pack mean wait 3.17 min plus or minus 0.15 (theory 3.2); pick mean wait 0.875 min plus or minus 0.026 (theory 0.889); cycle time 7.84 min plus or minus 0.16 (theory 7.889). The prototype's row was throughput 59.9 per hour, pack 0.83 |
| Repeat run with the same seed | Identical results |
| Run time | Under 14 seconds for everything above, on one core of a cloud machine |

At M13 (#75) both files are gated on that theory: each file's own experiment with 300 replications in place of 30 (seed 12345) puts all 14 theory values of the two rows within 2 standard errors (largest the line's cut wait, +1.70; `docs/research/m13-example-theory.md`), and `test_each_example_agrees_with_its_theory_at_300_replications` in `tests/engines/process/test_example_models.py` (marker `benchmark`) holds them to the benchmark pass rule of 3 standard errors.

The weld station's wait has a wide interval: 15.69 plus or minus 2.09 min at M2, a half-width of 13.3% of the mean (the prototype's was 17.3 plus or minus 4.4 min).
That is above spec 4's 10%, so it is still a real case for the "not enough runs" finding; M8 checks the finding on this file.

### Mathematical optimization in the model file

A model with `"domain": "optimization"` uses `variables`, `objective` and `constraints` in place of components.
This layout runs from M5 in the HiGHS adapter `highs` (AKS-108), as below.

```json
{
  "format_version": "0.1",
  "meta": {"name": "Product mix"},
  "domain": "optimization",
  "variables": [
    {"id": "chairs", "type": "continuous", "lower": 0},
    {"id": "tables", "type": "continuous", "lower": 0}
  ],
  "objective": {"sense": "maximize", "linear": {"chairs": 45, "tables": 80}},
  "constraints": [
    {"id": "wood",   "linear": {"chairs": 5,  "tables": 20}, "op": "<=", "rhs": 400},
    {"id": "labour", "linear": {"chairs": 10, "tables": 15}, "op": "<=", "rhs": 450}
  ]
}
```

- Variable types: `continuous`, `integer`, `binary`.
  `lower` and `upper` are plain numbers; a bound left out means no bound on that side (write `"lower": 0` for a non-negative variable).
- `objective.sense` is `minimize` or `maximize`; a constraint's `op` is `<=`, `>=` or `==`; coefficients and `rhs` are plain numbers.
- The keys above hold a linear objective and linear constraints.
  An `expression` makes a model nonlinear ("Nonlinear optimization") and a `trade_off` gives it several objectives ("Several objectives"; both M20, B1).
- Results report each variable's value, the objective value, and for each constraint whether it is tight and its dual (from 1.3, #346).
- Indexed problems, such as a transport plan over many routes, use sets and tables (format 0.2, below).

**Indexed problems** (AKS-123, built for the transport plan template; owner to confirm).
Spec 1 "Top-level keys" gives the keys and their issue codes.
A set names the members a decision or limit repeats over; a table gives a number per member, or per combination of members; a variable with `over` stands for one variable per combination of members of its sets, a constraint with `for` for one constraint per combination of members of its sets, and a term adds a variable times a coefficient, summed over the variable's sets that the constraint's `for` does not name.
The transport plan, three depots supplying four customers at a cost per crate on each route:

```json
{
  "format_version": "0.2",
  "meta": {"name": "Transport plan"},
  "domain": "optimization",
  "sets": {"depots": ["north", "centre", "south"],
           "customers": ["city", "harbour", "park", "market"]},
  "tables": {
    "supply": {"over": ["depots"], "values": {"north": 300, "centre": 200, "south": 250}},
    "demand": {"over": ["customers"],
               "values": {"city": 180, "harbour": 220, "park": 150, "market": 170}},
    "cost": {"over": ["depots", "customers"], "values": {
      "north":  {"city": 4, "harbour": 6, "park": 9, "market": 5},
      "centre": {"city": 7, "harbour": 3, "park": 5, "market": 8},
      "south":  {"city": 6, "harbour": 8, "park": 4, "market": 3}}}
  },
  "variables": [{"id": "ship", "type": "continuous", "lower": 0, "over": ["depots", "customers"]}],
  "objective": {"sense": "minimize",
                "terms": [{"variable": "ship", "coefficient": {"$table": "cost"}}]},
  "constraints": [
    {"id": "supply", "for": ["depots"], "terms": [{"variable": "ship"}],
     "op": "<=", "rhs": {"$table": "supply"}},
    {"id": "demand", "for": ["customers"], "terms": [{"variable": "ship"}],
     "op": ">=", "rhs": {"$table": "demand"}}
  ]
}
```

- **Expansion.** Before the adapter sees it, an indexed model is written out as the flat layout above, so the adapter, `summary.json`, the findings and the results views work on it unchanged.
  A variable `ship` over `depots` and `customers` becomes one variable per combination, named `ship[north,city]`: the id, then the members in the order of `over`, comma-separated without spaces, in square brackets; it keeps the declared `type`, `lower` and `upper`.
  A constraint `supply` for `depots` becomes `supply[north]`, `supply[centre]` and `supply[south]`.
  A variable or constraint with no sets keeps its id.
  Combinations follow the order of the members, the first set outermost; the expanded variables follow the declared variables' order, and the expanded constraints the declared constraints'.
  A name with brackets is not an identifier, so it never clashes with a declared id.
- **Coefficients.** In each expanded constraint (or the objective, which has no `for`), a term adds, for each combination of the term variable's sets not in `for`, the variable named by the constraint's members and that combination, with the coefficient: the plain number, or the table's value at the members of the table's own sets.
  Coefficients of one variable from several terms or from `linear` add up; a coefficient of 0 is kept; a sum too large for a float is E123 at the term's `coefficient` (review of PR #53).
  `rhs` is the plain number or the table's value at the constraint's members.
- **Results.** `summary.json` reports the expanded names (`"variables": {"ship[north,city]": 180, ...}`, `"constraints": {"supply[north]": {...}, ...}`); an expected value names one as `variables.ship[north,city]`.
- **Aliases, `index` and bounds per member** (format 0.4; #258, M10-30, M10-31; M20).
  An alias set has its set's members under its own id, so a variable or table may be over a set twice (`flow` over `nodes` and `to`, an alias of `nodes`).
  A term's `index` names the set filling each place of its variable's `over`, so a constraint for `nodes` can add the flow out of its node (`flow[i,j]`, the plain term) and subtract the flow into it (`flow[j,i]`, a term with `"index": ["to", "nodes"]`); the expanded variable is named by the members in the places of `over`.
  A table as `lower` or `upper` gives each expanded variable its member's value.
  The shortest path benchmark uses all three.
- **Limits of this layout.** A set may be named only once in one `over` or `for` (E178); a second use is written with an alias.

**Parameters and scenarios** (format 0.23; #835, M26a).
Spec 1 "A number of a plan" says which numbers may name a parameter.
Each is worked out at the parameters' values before an engine sees the plan, so an engine is given plain numbers, and a model without parameters or scenarios gives what it gave before.

- A run solves the plan as written and then, in the order of `scenarios`, once for each with the parameters it sets; the others keep their `value`.
  `summary.json` keeps its keys for the plan as written and adds `scenario_plans`, by scenario id: `{"more": {"set": {"hours": 500}, "status": "optimal", "objective": 2400, "gap": 0, ..., "variables": {...}, "constraints": {...}, "alternate": false}}`.
  A model without scenarios has no such key.
- Each plan has the keys that the summary has for the plan as written, its `why` and its `trade_off` included, and `alternate`, which says that other plans reach the same goal (W211 for the plan as written): a decision can then differ between two scenarios for that reason alone.
- The solves share the run's time: each may take an equal part of what is left for every solve still to come ("Time").
- A scenario that is `infeasible` or `unbounded` says so in its `status`.
  One whose solve ends without an answer, or outside the time, has `"status": null` and its `issue`, and the others keep theirs; the plan as written without an answer fails the run, as before.
- The engine input and the answer of each are in `engine/scenarios/<n>`, by its place in the list, and `engine/scenarios.json` names them.

**Planning words** (format 0.23; #1158, M26a; `ithax.model.planning`).
Spec 1 "Planning words" has the keys.
Each is written out into plain variables and limits before an engine sees the plan, so both engines take them, and a plan without them gives what it gave before.
What is added has a name that starts with `#`, which no id or expanded name does, and is taken out of the answer again; two plans that differ only in it are one plan (W211).

- **Filters and lags** choose which variables an expanded limit adds up; they add nothing.
  A filtered `for` makes a limit only for the combinations the filter has.
  A number read `outside` a set is added to the left side, or to the objective.
- **A soft limit** gets a variable of at least 0 for what it is missed by, on the side that it holds (both for `==`), which costs `penalty` a unit in the objective: added when it is minimized, taken off when it is maximized.
  `objective` in the results includes that cost.
- **A limit with `when`** gets room to give way, of the most that its left side can pass its `rhs` by at its variables' bounds (one more below it, so that it still gives way where its `rhs` is one higher, "What a limit is worth"), and a row that takes the room away when the yes/no variable has the value of `is`.
  With `soft` as well, it can be missed at a cost when it holds.
- **An `or_zero` variable** whose bounds do not hold 0 gets a yes/no variable, 0 where it is 0, and its bounds then widen to 0.
- **Duals.** An `or_zero` or a `when` that adds a yes/no variable, or depends on one, makes the plan one with whole numbers, without duals ("Duals"); a soft limit does not.
- **Results.** A soft limit's entry in `constraints` also has `missed`, by how much it is, in the unit of the limit and 0 when it is kept, and `cost`, that times its penalty.
  Its `tight` and `slack` are those of the limit with what is missed taken off, so a missed limit is `tight` with a slack of 0.
  The entry of a limit with `when` also has `in_force`; where that is `false` its `tight` is `false` and its `slack` is `null`, since it held nothing back.
  The `optimization_result` finding says which soft limits are missed, by how much, and what that counts for in the goal, with the evidence `missed` and `missed_cost`.
- **No plan.** Why there is none ("No plan") names only the limits and bounds of the file: what was added for a planning word stays as it is.
  A soft limit is never the reason.

`summary.json` for `optimization` is:

```json
{"model": "Product mix", "status": "optimal", "objective": 2200, "gap": 0,
 "settings": {"time_limit": null, "mip_gap": null},
 "variables": {"chairs": 24, "tables": 14},
 "constraints": {"wood": {"tight": true, "slack": 0, "dual": 1},
                 "labour": {"tight": true, "slack": 0, "dual": 4}}}
```

`status` is `optimal`, `feasible` (from 1.8, #347), `infeasible` or `unbounded`; `gap` is the relative gap of an `optimal` or `feasible` answer (0 for a linear program; `null` otherwise, or when HiGHS gives no finite bound, or the plan's objective is 0 and the bound is not, or when the gap is beyond the largest float, about 1.8e308, as an objective of 1e-300 with a bound of 1e10 gives; the status is still decided on the exact gap, and the plan is reported), and `settings` the model's `solver` settings, a time in seconds or `null`; `experiments` is absent and `run` still applies.

How the HiGHS adapter fills it (AKS-108, from `docs/research/spec-2-solver-layer.md`; proposed default, owner to confirm):

- **Solve.** HiGHS in-process through `highspy`, given the whole program in one call (#1156; through Pyomo until then), with HiGHS's default options but for the time below and `threads`, the run's workers.
  The columns are the variables in the order the constraints first name them, then the rest: of plans that are as good, the one reported follows the order, and this one is that of the releases before.
- **Time** (#814; `docs/decisions/2026-12-26-a-plan-ends-inside-the-runs-time.md`).
  One solve that outlasts the run's time limit (spec 1, E192) is killed with the plans it had found.
  The run target therefore leaves what remains of the limit, less 1 s, in `engine/time-limit.json`, and the solves end inside it, on HiGHS and on SCIP.
  A search for a better plan stops after 80% of it, or at the model's `time_limit` when that is sooner, and its plan is `feasible`; every solve after it, such as one that checks the plan, a probe or a point of a trade-off, stops at 90%.
  A linear program stopped early has no plan to keep, so its solves may take the whole 90%.
  The points of a trade-off share what is left: each solve may take an equal part of it for every solve still to come.
  `settings` in `summary.json` stays the model's own.
- **Status.** Each ending of HiGHS has a name here, a termination condition (`ithax.engines.optimize.highs.Condition`, which kept Pyomo's names).
  `convergenceCriteriaSatisfied` is `optimal`, `provenInfeasible` is `infeasible`, and `unbounded` is `unbounded`.
  `infeasibleOrUnbounded`, which HiGHS can leave for an integer program after presolve, is settled by one more solve with HiGHS's `presolve` `off`, mapped the same way.
  Any other ending, or `infeasibleOrUnbounded` again, has no `status` of the three, so the run fails with E190 and `log.txt` names the condition.
  **Feasible** (#347; E1 M5-1, M5-10; M20): the model's `solver` settings pass to HiGHS as `time_limit` and `mip_rel_gap`.
  A program with an `integer` or `binary` variable that stops at `maxTimeLimit`, `iterationLimit` or `interrupted` with a plan is `feasible`; a linear program stopped so has no plan, since a stopped simplex basis need not meet every constraint.
  A time limit reached with no plan fails the run with E192, which says whose limit it was; any other stop with no plan is E190.
  An answer HiGHS calls optimal is `optimal` only when its gap, |incumbent − bound| / |incumbent|, is at most HiGHS's default `mip_rel_gap`, 10⁻⁴, the gap spec 2 has called optimal since M5; above it (a `mip_gap` setting lets HiGHS stop there) it is `feasible`.
  A `feasible` answer reports its plan, objective and slacks as an optimal one does, every `dual` `null`, and no alternate-optimum probe.
- **Values.** `objective`, each variable's value, each slack and each dual are HiGHS's, cleaned of solver noise (#76): an `integer` or `binary` variable is reported rounded to its whole number, and any other number within 64 units in the last place of a whole number is reported as that number, never as −0.0, the unit taken at the size of the numbers it is computed from (a slack's `rhs` and terms, the objective's terms), so a meant fraction such as 1,000,000,000.25 is kept.
  HiGHS gives the product mix 24.000000000000004 chairs and a wood slack of 5.7e-14; it reports 24 and 0.
  The slacks and the objective are read at the values reported.
  Other values are not rounded; the interface chooses the display.
  For `infeasible` and `unbounded`, `objective` is `null` and `variables` and `constraints` are empty objects: an unbounded program has no optimum to report.
- **No plan** (#826, M21c; `docs/decisions/2026-12-27-why-there-is-no-plan.md`).
  On HiGHS a run without a plan has `why` in its `summary.json`, looked for in about 10 seconds (proposed) and within the run's own time; what was not found is `null`.
  A run on SCIP has none.
  For `infeasible` it is `{conflict, changes, in_all, smallest, no_whole_number}`.
  `changes` is the least change of the limits that allows a plan, `{constraint, from, to}` for the first 100 of `in_all`: every limit may be missed, and the sum of the misses, each as a share of its limit's number, is made as small as can be; each `to` has few digits, which add at most a ten-thousandth of the change, or for `==` all 15, and is checked to allow the plan, and `smallest` says that no smaller sum exists but for that rounding.
  `conflict` is `{constraints, bounds}`, limits that cannot all be kept and the bounds, `{variable, bound}`, that have a part in it: the limits with a price in that solve, less those that further solves show are not needed while the time lasts, and named only once a solve of them alone has found no plan.
  It is `null` for a program with an `integer` or `binary` variable, for which prices prove nothing, and for more than 100 limits; `bounds` is `null` when it is not known or has more than 100.
  `no_whole_number` has the whole variables whose own bounds hold no whole number, for which no change of a limit helps.
  For `unbounded` it is `{runs_away, in_all}`: the decisions that can grow (`direction` `up`) or fall (`down`) together without end while the objective gets better, those of the objective first, the first 100.
- **Plan check** (#787; `docs/decisions/2026-12-25-a-plan-meets-its-own-limits.md`).
  A plan is `optimal` or `feasible` only when it meets every bound and every constraint at the values reported, on HiGHS, on SCIP and for each point of a trade-off.
  A constraint is broken when it is missed by more than 10⁻⁶, or 10⁻⁶ times its largest term with a `continuous` variable when that is larger, beside 64 units in the last place of its largest number.
  A bound is broken when it is missed by more than 10⁻⁶, relative above 1, beside 64 units in the last place of the plan's largest value.
  So a very large coefficient buys no room: with `ship <= 100000000 * open`, HiGHS takes `open` = 2.9 × 10⁻⁷ as 0 within its tolerance, and 29 units shipped with `open` reported as 0 break the constraint.
  - **A linear constraint in small numbers**, whose coefficients are all below 10⁻³, is judged multiplied by the power of two that brings its largest one between 1 and 2, unless its right-hand side would reach 10²⁰; its `slack` and `dual` are given in the model's own numbers.
    Unscaled, `1e-10 x >= 1e-8` was met by `x` = 0.
    A linear objective whose coefficients are all below 10⁻³ is multiplied in the same way where a constraint is, since a saving can be within a solver's tolerance too, and `objective` is given in the model's own numbers.
    SCIP is given both multiplied.
    HiGHS is given the objective multiplied so in every solve, and the constraints as written.
    It is given a model with a constraint in small numbers once more, with those multiplied, since its tolerances can hide a better plan of the first solve; not when the first solve stopped at a limit with no plan.
    The better of the plans that meet the limits is reported, and `unbounded` when the second solve finds the model so.
    When the second solve stops with no answer, the first one's plan is `feasible`, with no gap, and its `infeasible` stands, unless such a constraint holds a coefficient of 10⁻⁹ or less.
    A plan of the model as written, in this or a later solve, is `feasible`, with no gap, when such a constraint holds a coefficient of 10⁻⁹ or less, which HiGHS takes as 0.
    A constraint in small numbers with a nonlinear term is judged as written.
  - **When no plan of these solves meets the limits but one was found**, the model is solved again with feasibility tolerances of 10⁻⁹: on HiGHS with each constraint whose coefficients are all below 1 multiplied so, and then as written.
  - **Then, on HiGHS,** the same two ways with the `integer` and `binary` variables fixed at the values found.
    That plan's `gap` is taken to the bound of the solve before, and it is `optimal` only when that gap is at most 10⁻⁴.
  - **When no plan holds** the run fails with E524 (spec 1), or with E192 when the time ended one of the later solves (#814); a point of a trade-off is left out.
    A solve that finds no plan does not make the model `infeasible` when another found a broken one: rounded data can meet a constraint within 10⁻⁶ and not within 10⁻⁹.
    A model for HiGHS with a constraint's coefficient of 10¹⁵ or more, or with a right-hand side of 10²⁰ or more to reach (#1156), which HiGHS refuses, is E524 without a solve.
  - Each of these solves has the model's `time_limit`, as each probe for other plans has, and ends inside the run's time ("Time").
    Such a probe's plan counts only when it meets the limits too.
- **Slack and tight.** A constraint's `slack` is `rhs` minus its left-hand side for `<=`, the left-hand side minus `rhs` for `>=`, and minus the distance between them for `==`; it is not rounded (the product mix's binding `wood` constraint has slack 5.7e-14, not the 0 of the example above).
  A constraint is `tight` when |`slack`| ≤ 10⁻⁶, at least as loose as HiGHS's default feasibility tolerances (10⁻⁷ for a linear program, 10⁻⁶ for an integer one).
- **Edge cases.** A constraint whose `linear` is empty has the left-hand side 0 and is judged without the solver, exactly: one that does not hold makes the model `infeasible`.
  A model with no variables is `optimal` with `objective` 0 when every constraint holds.
  A variable that neither the objective nor any constraint names still gets a value within its bounds.
- **Alternate optima** (#176, owner option B; `docs/research/m13-alternate-optima.md`).
  After an `optimal` solve with variables, the adapter probes the optimal set with at most two more HiGHS solves: the model's constraints plus the objective no worse than its optimum, minimizing and then maximizing Σ √sᵢ xᵢ, where sᵢ is the i-th square-free integer (2, 3, 5, 6, 7, 10, …) in the model's variable order.
  A probe's plan that reaches the same objective (within 10⁻⁶, relative above 1) and differs from the plan found (an integer or binary variable by its rounded value, a continuous one by more than 10⁻⁶, relative above 1), or an unbounded probe, means other plans reach the same objective: `collect` adds spec 1 W211 to the warnings.
  `solution.json` is written before the probes and again after them, and a probe may take as long as the solve did, or 10 s when that was shorter.
  A probe that ends otherwise, or finds a strictly better plan (HiGHS's integer gap), claims nothing, and no probe starts once the run is cancelled (review of PR #178).
  The plan, the objective, the slacks and the status are the first solve's.
  On the shipped models only the staff rota template (7 optimal rotas of 9) gives W211.
- **Duals** (E1 M5-15; #346, M20).
  Each constraint in `summary.json` has its `dual`: the change in the objective per unit increase of its `rhs`, as HiGHS gives it, cleaned like the other values.
  It is a bound, not a promise (#1018): the objective gains at most `dual` for each unit more, and loses at least that much where the change makes the plan worse.
  Where more limits meet at the best plan than are needed to fix it, several duals are right and HiGHS gives one of them: the product mix with a third limit `packing <= 38` has 33.33 for it, and one more unit of packing brings nothing, because `wood` and `labour` already hold the plan.
  It is positive when a larger `rhs` raises the objective, so a binding `<=` limit of a maximization and a binding `>=` limit of a minimization have a dual of at least 0, and a constraint with room has 0.
  The product mix's are 1 (`wood`) and 4 (`labour`), the transport plan's are spec 2's dual prices.
  A model with an `integer` or `binary` variable has no duals: each `dual` is `null`, since a dual of the relaxation, or of the program with its integers fixed, would answer a different question.
  A model with no variables has `dual` 0 for each constraint.
- **What a limit is worth, and how far** (#1157).
  After an `optimal` solve of a linear plan, a constraint with terms also has its `range`, `{"from", "to"}`: the numbers of its `rhs` between which its `dual` holds while nothing else changes, `null` for no end.
  The product mix's `labour` is worth 4 from 300 to 800, and its `wood` 1 from 225 to 600.
  A constraint with room is worth 0 from what the plan uses on.
  The range is HiGHS's own ranging of its basis, so the worth may hold further.
  Where that range ends at the `rhs` itself, more limits meet at the plan than fix it: the program is solved again with the `rhs` moved by a thousandth to that side, and, where the two sides differ, `more` and `less` give what a unit changes the objective by on each side, `null` where that side has no plan.
  A plan with `integer` or `binary` variables has no range: each fully used constraint has `one_more`, the change in the objective when the program is solved again with its `rhs` one higher, `null` where no plan is left; it is left out where the two goals are not proven more closely than they differ.
  A constraint of which the further solves tell nothing certain has none of these: they take 5 s in all and no longer than the run's own limit, fail no run, move at most 50 constraints of a linear plan, and are not made for more than 10 fully used constraints of a plan with whole numbers, nor for a linear plan of more than 5,000 variables and constraints together.
  `engine/output/solution.json` keeps the duals under `duals` as well.

### Several objectives

An `optimization` model with a `trade_off` (spec 1; format 0.4; #349, owner decision B1, M20) has a front of plans, each one or two HiGHS solves of a linear program built from the model's (`ithax.engines.optimize.front`); nothing in Ithax optimizes (guide rule 7).
Each objective is made a minimization by its sign.

- **Payoff table.** Each objective is optimized alone, then the scaled sum of the others is optimized with it held at its best, so each row whose two solves are proven is Pareto optimal; a row with a solve that finds no plan (another objective unbounded there) is left out, so a front can be empty.
  Each objective's ideal is its best value, its nadir estimate its worst over the rows, its range their difference (1 when 0).
- **Weighted sum.** For each weight vector of a grid of `points - 1` steps over the simplex, the sum of each weight times the objective over its range is minimized.
  Weighted sums find only the front's supported points (its corners for a linear program).
  Each combined objective is summed exactly; a point whose coefficients a float cannot hold is not solved (review of PR #377).
- **ε-constraint** (Haimes, Lasdon and Wismer 1971).
  For each combination of `points` values of each other objective, evenly from its ideal to its nadir, `objective` is minimized with each other objective held no worse than its value.
- Both add 10⁻⁶ times every scaled objective, so a tie goes to a Pareto-optimal plan.
  With `integer` or `binary` variables that weight is below HiGHS's tolerances, so each point with an objective of weight 0 is solved a second time: the scaled sum of those objectives, with what the first solve minimized held at the value it found (#1021).
  A second solve that is stopped, or finds no plan, leaves the first one's plan, marked as not proven.
  A solve stopped at a gap or a time limit gives its best plan as a point, marked as not proven (#814); a solve that finds no plan gives no point.
  No solve starts once the run's time for solves has passed ("Time").
  The points kept are those no other point dominates, without repeats, ordered by `objective` from its worst value to its best.
- **Results.** `summary.json` keeps `status`, `objective`, `variables` and `constraints` of `objective` alone, and adds `trade_off`: `{"method", "objectives": ["objective", <goal ids>], "front": [{"objective": …, "<goal id>": …, "variables": {…}}, …], "proven": [true, …], "constraints": [{"<constraint id>": {"tight", "slack"}, …}, …], "stopped": 0}`.
  `constraints` gives, for each point of `front` in its order, the room each of the model's limits has left at its plan ("Slack and tight"; #1026), without a `dual`, since the solve held the other goals too; a summary from before it has none.
  `proven` says for each point of `front`, in its order, whether each solve that gave it was `optimal`, and `stopped` how many solves the front is short of: those that reached a limit with no plan, those not started for lack of time, and those that did not prove an objective's best value, before which the front may then end; a summary from before #814 has neither, and all its points are proven.
  Each point's objectives are cleaned beside their own terms, as `objective` is ("Values").
  No point is probed for other plans.
  The benchmark `trade_off` checks the five ε-constraint points of a front derived by hand.

### Nonlinear optimization

**Blending** is the main use: mixing through a shared tank, or a property that follows a formula, is not linear.
The council's runs gave the known best profits of Haverly's three pooling problems (400, 600 and 750); with 20 ingredients or more, plans were good but not proven.
A formula is typed in the app from M26a (#853), and spec 8 holds the blending modules.

A model whose objective or constraints hold an `expression` (spec 1 "Nonlinear expressions") runs on the `scip` adapter, named by `run.engine` (#348; owner decision B1; judge decision on #291, `docs/decisions/2026-12-03-nonlinear-engine.md`).
It is SCIP 10 from the PySCIPOpt wheel, run as a separate process: the adapter writes `input.json` (each objective and constraint as one expression tree, `linear` terms added in), starts `python -m ithax_scip_driver` (a separately licensed driver that imports nothing from Ithax; spec 1 "Engine licence rule") in the run worker's process group, and reads `output/scip.json`.
A cancel stops the driver (SIGTERM, then SIGKILL after 5 s) and writes nothing.
SCIP solves by spatial branch and bound, so `optimal` is a proven global optimum within its default tolerances.

- **Status.** SCIP's `optimal`, `infeasible` and `unbounded` are spec 2's; a limit reached with a plan (`timelimit`, `gaplimit`, `nodelimit`, `userinterrupt` and SCIP's other limits) is `feasible`; a time limit reached with no plan is E192 ("Time"); anything else (`inforunbd`, another limit with no plan) fails the run with E190.
- **Values.** As HiGHS's: an `integer` or `binary` variable reported whole, other numbers cleaned of noise (#76).
  `gap` is SCIP's relative gap; a value SCIP gives as infinite is `null`.
  A constraint's `slack` comes from its expression's value at the plan, `tight` as for HiGHS, and `dual` is `null`: SCIP gives no duals for a nonlinear program.
  A constraint whose expression is a constant is judged by the driver, exactly, before SCIP runs.
- **Never approximated** (guide rule 7).
  Every node spec 1 allows is one SCIP's expression handlers take; anything else is E520 at load.
  HiGHS refuses an `expression` with E523 ("Features an engine supports").
- **Plan check.** As "Mathematical optimization in the model file" says, for expressions too: a term that is not a coefficient times a variable counts as one with the coefficient 1, and an expression with no value at the plan breaks its constraint.
  A broken plan is solved for once more, with SCIP's `numerics/feastol` at 10⁻⁹; when that plan is broken too, the run fails with E524.
  A plan with an infinite value is not checked.
  The goal's value is checked at the plan as an equality is, or on the side it may miss when the plan is not proved best: SCIP calls a number of its own the best value of a goal that has no end, such as the smallest `log(x)` from 0 on.
  Such a goal is E524 at `/objective` (#853).
- **Where a formula has a value.** What stands under a `sqrt` or a `log`, or is raised to a power that is no whole number, is given to SCIP as a variable of its own from 0 up, which the results leave out: without it SCIP 10 ends `min sqrt(18z + 3)` over −3 to 4 with no answer (the adversarial council's AOPT-8; #853).
  A division is given as a product with a variable that is 1 divided by the divisor: as a division, SCIP calls `1 / x >= 2` impossible where x goes from 0 to 1.
  In the plan check, what should be 0 or more counts as 0 where it is below by no more than the tolerance, and `a · log(a)` is 0 at an `a` of 0.
  A program that SCIP calls infeasible is solved once more without its goal: when that has a plan, the limits leave plans and the goal has no best one, which is E524 at `/objective` and not `infeasible`.
- **Sets and tables in a formula** are written out as a term's are, before the adapter sees them (spec 1 "Nonlinear expressions"; format 0.23, #853).
- **Benchmarks.** HS71 (Hock and Schittkowski 1981), the six-hump camel (Dixon and Szegő 1978), a server-count MINLP and a two-of-three-sites MINLP (both enumerated); `pytest -m package` solves HS71 and the server count with the package's own SCIP, offline.

### Features an engine supports

An optimization adapter never drops a part of a model it does not solve (review of PR #381: SCIP solved a `trade_off`'s first objective alone and reported success).
`ithax.engines.features` lists the features a model may use beyond a linear program of continuous variables (`integer`, `indexed`, `expression`, `trade_off`, `solver`) and the features each optimization engine solves: HiGHS all but `expression`, SCIP all but `trade_off`.
An indexed model reaches both expanded, and SCIP takes the `solver` settings as `limits/time` and `limits/gap` and reports them under `settings` as HiGHS does.
An adapter's `validate` refuses every other feature the model uses with E523 (spec 1) at the feature's first place, its hint naming an engine that solves it, or, where none solves it together with what else the model uses, saying which two do not go together (#596).
`tests/engines/test_features.py` walks every feature against every optimization adapter, and checks that every key the schema allows an `optimization` model is either a core key or brings a listed feature, so a feature added later must be listed.

### Simulation-based optimization

- **Where.** An experiment with a `search` object (spec 1).
- **Variables** are the parameters it names.
- **Baseline.** The model's current values are always the first candidate.
- **Search.** If the number of distinct integer combinations is at most the budget, every combination is run; otherwise Optuna's TPE sampler proposes candidates, seeded from the spec 1 stream key `<seed>:0:optimizer` (`optimizer` is a reserved identifier), so a search repeats exactly.
- **Budget** is a number of candidates, default 50; each runs `search.replications` with the experiment seed (common random numbers).
- **Confirmation.** The baseline and the best three candidates by search-stage mean objective among those whose search-stage means satisfy the constraints are re-run with the experiment's full `replications`; constraints are re-judged on the confirmed means, and the reported best is the best confirmed feasible candidate, the baseline included (it is always confirmed, whatever its search-stage result).
  If none of the three is feasible on confirmation, the next three feasible-at-search candidates are confirmed, until one is feasible or none remain.
  If no other candidate is confirmed feasible and the baseline is, the baseline is the best and `after` equals `before`.
  Only when no confirmed candidate, baseline included, is feasible is `status` `infeasible`, with the baseline's confirmed metrics reported.
  The result states whether the best is separated from the confirmed runner-up (paired difference interval excluding zero).
- **Selection** (owner decision D1; #108; judge decisions on #300 and #301, `docs/decisions/2026-12-03-ranking-and-selection-rule.md` and `2026-12-03-constrained-search-selection.md`).
  The search stage's candidates whose mean objective is defined are the settings compared.
  When the search gives `indifference_zone` δ, has no constraints and compares 2 to 500 settings, Kim and Nelson's KN (2001, c = 1, α = 1 − `confidence`) selects among them on common random numbers: a first stage of `search.replications` fresh replications of each, numbered from `search.replications`, then rounds of `search.replications` more for each survivor, KN's screening applied one replication at a time in replication order; the baseline and the selected setting are then confirmed as below, and the selected setting is the best.
  Otherwise, or when KN is cut short (an undefined objective, or a survivor at max(1000, 10 × `search.replications`) KN replications), the confirmation below chooses, with no guarantee.
  At the replication cap the result says so plainly: `reason` `replication_cap`, `in_contention` lists the candidates still in contention, and the statement names them, says the best shown is the confirmation's and not a KN selection, and names the remedy, a larger indifference zone.
  KN's runs are `engine/select-<n>-<round>`, recorded in `evaluations` with `stage` `selection`.
- **Constraints** on simulated metrics are judged on the confirmed mean.
- **Result.** `summary.json` gains `search: {status, method, tried, best: {set}, objective: {metric, before, after}, separated: bool, selection: {procedure, guarantee, indifference_zone, confidence, compared, reason, in_contention, statement}, candidates: [{set, metrics, feasible, confirmed, evaluations}]}`, where `before` is the baseline's confirmed objective, `method` is `exhaustive`, `optuna` or (several objectives, #401) `pymoo` and `tried` the number of distinct settings run (#85).
  `selection` says how the best was chosen (#108): `procedure` `kn` or `top_three`, `guarantee` true only for a completed KN, `indifference_zone` in SI units or `null`, `confidence`, `compared` (the settings compared), `reason` (`null` with the guarantee, otherwise `no_indifference_zone`, `constraints`, `too_many_settings`, `too_few_settings`, `stopped_early`, `replication_cap` or `sketch_preview`), `in_contention` (the candidates, by number from 0, still in contention when KN stopped at its cap; empty otherwise) and `statement`.
  With the guarantee the statement is "Compared N settings. If one of them is truly better than every other by at least δ <unit>, this method picks it at least <confidence>% of the time. This assumes replication results are roughly normal."; without it, "No correct-selection guarantee: " and the reason in words (for constraints: "this search has constraints. The constraints were checked on the confirmed averages.").
  Never "within δ of the best" or "optimal": the guarantee covers only the settings compared, so the "best of those tried" label (#85) stays.

Built at M5 (AKS-109) in `src/ithax/runs/search.py`, inside the experiment manager, and verified by `tests/runs/test_search.py` (the machine-count test on both paths and the baseline-only-feasible case), `tests/runs/test_local_search.py` and `benchmarks/machine_count`.
The M5 research note (`docs/research/spec-2-simulation-based-optimization.md`) kept the fixed top-three confirmation.
From M18 KN takes its place where the rule of "Selection" above allows it (owner decision D1, 2026-11-13, which settles 2026-11-07 item 7).
The readings it was built to (AKS-109, from the research note's recipe where it gives one; owner to confirm):

- **Candidates.** A candidate is one value per variable, in `search.variables` order.
  It is run as the experiment with one scenario, `default`, whose `set` holds those values, and nothing else changed: the same seed, `length`, `warmup` and `record_interval`, with `search.replications` replications at the search stage and the experiment's `replications` at confirmation.
  Each run is one `translate`, `run` and `collect` in its own subfolder of `engine/` (spec 1 "Division of labour"): `search-<n>` for candidate n's search stage and `confirm-<n>` for its confirmation, n counted from `000`, the baseline.
- **Which path.** The exhaustive path is taken when every variable is an `integer` parameter and the product of their ranges (`max` − `min` + 1 each) is at most `budget`; it runs the baseline, then every other combination in order, the first variable changing slowest.
  A `number` or `quantity` variable has no finite set of values, so a search with one always uses Optuna, which suggests it as a float between `min` and `max` (a `quantity` in seconds).
- **Optuna.** Logging at `WARNING`; the sampler seed is the first draw `integers(0, 2**32)` of the generator of `<seed>:0:optimizer`, since the sampler seeds a `numpy.random.RandomState`, which accepts no larger seed, and nothing else draws from that stream; `TPESampler(seed=...)` with every other argument at its default; an in-memory study in the objective's direction; the baseline enqueued as trial 0; ask and tell one trial at a time, never in parallel (parallel trials reseed the sampler from the operating system); `suggest_int` for an `integer` variable, on its offset from `min` (0 to `max` − `min`, decoded as `min` plus the offset, so a whole number no float holds is never rounded; review of PR #405), and `suggest_float` otherwise, in `search.variables` order; the first candidate is the baseline itself; one `Trial.set_constraint` per constraint, `value` − mean for `>=` and mean − `value` for `<=` (feasible at 0 or less), infinity when the mean is undefined; the search-stage mean objective told, or a failed trial when it is undefined.
- **Repeated suggestions.** The sampler can suggest a candidate already evaluated.
  It is not run again: the trial is told the stored search-stage results, and it does not count against `budget`.
  Asking stops when `budget` distinct candidates, the baseline included, have been evaluated, or after 10 × `budget` asks; a search stopped by that cap reports the candidates it has.
- **Repeats.** A seeded search repeats exactly on the same Optuna and numpy versions (spec 1 "Identical runs"); Optuna 4.x, 4.9.0 and 5.0.0 give different sequences from the same seed (research note), so the manifest's `optimizer` records the method and the Optuna version (spec 1 "Run folder and results").
- **Feasible** means the objective's mean is defined and every constraint in the model's `constraints` holds on the means; a constraint on an undefined mean does not hold.
  A candidate whose objective mean is undefined is never feasible.
- **Ranking.** Candidates are ranked by mean objective in the objective's sense; equal means are ranked by candidate order, the earlier first.
  The confirmation groups exclude the baseline, which is confirmed first in any case.
- **Fresh random numbers for confirmation** (owner decision 2026-11-07, item 6; #79).
  The search stage runs replications 0 to `search.replications` − 1 and a confirmation runs the experiment's `replications` numbered from `search.replications`, both with the experiment seed.
  A confirmation therefore draws random numbers the search stage never used, which removes the search's selection bias from the confirmed means, and every confirmation uses the same numbers, which keeps common random numbers across the confirmed candidates (and the paired differences of `separated`).
  Before #79 the confirmation reused replications 0 to `search.replications` − 1.
- **Separated.** The paired difference of the objective metric, best minus runner-up, over the replications both confirmations report (same replication number, NaN pairs left out), at the experiment's `confidence`, with the rule of "Between scenarios" above, and in the best's favour in the objective's sense: `separated` means "clearly better".
  A KN selection can confirm worse than another confirmed setting; it is then not separated, and the finding says the confirmation did not agree (review of #367).
  The runner-up is the next confirmed feasible candidate by the ranking; with none, `separated` is `false`.
  With `status` `infeasible`, `separated` is `false`.
- **Result layout.** `search` holds `status` (`feasible`, or `infeasible` when no confirmed candidate is), then `method` (`exhaustive` when every combination was run, `optuna` when TPE chose the candidates, `pymoo` when NSGA-II did for several objectives, #401) and `tried` (how many distinct settings were run, the baseline included), then `best`, `objective`, `separated` and `candidates`, as above.
  An Optuna or pymoo search's best is the best of those tried, not a proven optimum, and the findings and the Results screen say so (#85, M5-23).
  The noise-aware step (E1 M5-23) is the selection above (M18, #344): the searcher stays TPE and the noise is handled when the best is chosen, so the label stands, since a guarantee covers only the settings compared (judge decision on #300).
  `best.set` and each candidate's `set` give the variables' values in SI units, like a scenario's `set`.
  `candidates` lists every candidate in the order it was evaluated, the baseline first; a candidate's `metrics` (every metric of its `replications` table as `{mean, half_width, unit, n}`) and `feasible` are its confirmation's when `confirmed` is `true`, and its search stage's otherwise, so `n` shows which.
  `before` and `after` are the baseline's and the best's confirmed mean objective (`null` when undefined).
  Each candidate's `evaluations` lists its runs, the search stage first, as `{stage, folder, seed, first_replication, replications}` (`stage` `search` or `confirmation`, `folder` `engine/search-<n>` or `engine/confirm-<n>`), so every mean can be traced back to its random streams (#79).
- **The rest of `summary.json`.** A search run without listed scenarios (with them, see "Scenarios" below) has as `summary.json` the process layout of spec 1 for the best candidate's confirmation, then `search`: `replications` is the experiment's, `scenarios` holds the one scenario `default` with the best candidate's `set` and confirmed metrics, `differences` is empty, and `tables/` holds that confirmation's tables.
  With `status` `infeasible` the best is the baseline.
- **Warm-up check.** W210 (see "Statistic definitions") is checked on the best candidate's confirmation, the results the summary reports, and names its scenario `default` (with listed scenarios, each scenario's best confirmation, named by the scenario's id; see "Scenarios" below).
  The search-stage runs and the other confirmations are not checked.
- **Scenarios** (#254; M5-21).
  An experiment with a `search` that lists scenarios runs the search once per scenario, in the listed order: the scenario's `set` becomes its parameters' values, so the baseline is the scenario's setting (a search variable the scenario sets starts from that value), and the search varies its variables from there, with the experiment's seed.
  Its runs are `engine/<scenario id>-search-<n>` (and `-select-`, `-confirm-`), and `evaluations` record those folders.
  `summary.json` is the process layout over every scenario's best confirmation: `scenarios` holds each scenario with its `set` (the scenario's values with its best over them) and confirmed metrics, `differences` compares the scenarios' bests on paired replications, `tables/` holds the best confirmations' tables with `scenario` set to the scenario's id, the warm-up check runs on them, and `searches` maps each scenario id to its search object in the layout above, in place of `search`.
  The findings give one search result per scenario.
  So a scenario that sets a search variable shows the best value found from it, not its own; the interface asks about it and names such an option as the best found (spec 3; #824).
  Without listed scenarios a search runs once, as before.
- **Several objectives: a Pareto search** (#350, owner decision B1; M20; `docs/research/m20-pareto-search.md`).
  A search with `objectives` (spec 1) returns a front instead of one best, built in `src/ithax/runs/pareto.py`:
  - **Means as points.** Each objective's mean is turned to a minimization (a maximized one negated).
    A candidate is feasible when every objective's mean is defined and every constraint holds.
  - **Search.** The exhaustive path is unchanged.
    Otherwise pymoo's NSGA-II (`NSGA2`, owner decision #233; #401) proposes candidates, with `method` `pymoo`, driven by ask and tell through `ithax.runs.pareto.NsgaII`.
    It has the same seed as TPE and a population of max(2, min(50, `budget` // 5)) (at least five generations).
    Every other argument is pymoo's default: SBX crossover, polynomial mutation, binary tournament, rank-and-crowding survival, duplicates eliminated.
    Variables pass to and from it as for TPE, an `integer` variable as its offset from `min` (a float that is exact while `max` − `min` is at most 2⁵³, a coarser grid beyond it), decoded as `min` plus the rounded offset within `[min, max]`; a `number` or `quantity` variable as its fraction of its range, 0 to 1, decoded as `min`·(1 − u) + `max`·u within its bounds, so pymoo's operators work at one scale whatever the variable's; the first candidate is the baseline itself (review of PR #405).
    A point is a duplicate, and dropped by pymoo, exactly when its decoded setting is one already in the population or asked before: the same identity the search counts `budget` by, compared exactly (pymoo's default dropped points within 10⁻¹⁶ of each other).
    The first population is drawn uniformly within the bounds, each `integer` variable uniformly over its integers, with the baseline as its first member; when an `integer` variable has no more values than the population, its values are dealt to the other members in a shuffled cycle, the baseline's value last, so every value is in the first population (review of PR #405); and a repair clips each point to the bounds and rounds each `integer` variable.
    Each candidate is told its objectives' means as a minimization and each constraint's margin as for TPE (pymoo's `G`, feasible at 0 or less).
    Whether a constraint holds is decided once, as for feasibility (a margin of 0 or less, −∞ included).
    pymoo is told values that keep their exact order and that its arithmetic cannot overflow (reviews of PR #405): each objective's mean as it is, NaN as +∞, with pymoo's rank-and-crowding survival computing crowding distances exactly and storing each as the rank of its exact distance across every front, since pymoo's tournament compares them across fronts; and one `G`, the dense rank of the candidate's exact total violation (the sum of its broken margins, beyond every finite total when one is not finite or the candidate's means are undefined) among the population and the new candidates, 0 when it breaks nothing, ranked again at every tell.
    An `integer` variable whose span exceeds 2⁵³ is passed, to TPE and NSGA-II alike, as its fraction of its span and decoded exactly as `min` + round(fraction × span).
    Asking stops as for TPE, at `budget` distinct candidates or after 10 × `budget` asks, even within a population, and when NSGA-II can propose no point it has not proposed before (pymoo returns no population then; review of PR #405), so a small space ends the search early with what was evaluated.
    The manifest's `optimizer` is `{name: "pymoo", version}`.
  - **Dominance.** A dominates B when A is no worse in every objective, exactly, and strictly better in one.
    No tolerance or significance test is used, as #349's front.
  - **Confirmation.** The baseline, then every candidate that is feasible and non-dominated on search-stage means, at most 20 of them.
    When more qualify, the 20 kept are those with the largest crowding distance (Deb et al. 2002, section III-B; ties by candidate order), so the ends of the front are kept; `front_truncated` says whether any were left out.
    The distances are computed exactly, so a gap near the smallest float is not lost beside a span near the largest, and finding the front stops at once when the run is cancelled (review of PR #385).
    Confirmations use the fresh streams of #79, so the confirmed means are paired and free of the search's selection bias.
  - **Front.** The confirmed candidates that are feasible on their confirmed means and that no other such candidate dominates, ordered by the first objective from worst to best.
    Membership is decided on the means alone, though each point reports its half-widths.
    The front is empty, with `status` `infeasible`, when no confirmed candidate is feasible.
  - **Best.** The front point best in the first objective, kept for clients that read `best`; with an empty front, the baseline.
    `objective` reports the first objective, `separated` is `false`, and there is no `selection`.
  - **Result.** `search` adds `objectives` (each `{id, metric, sense}`), `front` (each point's `set` and its objectives' confirmed estimates), `front_truncated` and `front_basis`.
    `front_basis` is the fixed sentence "Non-dominated on confirmed means of <n> replications each; means are estimates, so a point near another may swap places in a rerun with another seed.", which the `optimization_result` finding repeats (spec 4).
  - **Scenarios.** With listed scenarios (#254), each scenario's entry in `searches` holds its own front, `front_truncated` and `front_basis`.

### Fidelity for process models

`standard` and, from M18, `sketch` (2026-11-09 B7 item 1; #253; judge decision on #364, `docs/decisions/2026-12-04-sketch-fidelity.md`); `summary.json` carries `fidelity_label`.
A `sketch` is a preview: it runs n = min(5, `replications`) replications, numbered from 0 with the same stream keys, so they are the first n of the standard run; `length`, `warmup`, the seed and `record_interval` are unchanged, and every scenario runs the same n.
A search runs min(5, `search.replications`) per candidate at its search stage and min(5, `replications`) at confirmation, still numbered from the requested `search.replications`; `budget` is unchanged, so a sketch search tries the same number of settings, and KN never runs (`selection.reason` `sketch_preview`).
The label names the n run, `summary.json` adds `replications_requested`, and a `sketch_preview` finding (spec 4) is always given.
Only the process adapter offers `sketch`; an optimization model's `sketch` is E173.

## Research before building

Complete these and record the findings, with sources, in a short note in the repository before writing code.
If a finding contradicts this spec, update the spec first.

- **M2 · Simulation library.** Compare SimPy, salabim and Ciw on features, speed, upkeep and licence.
- **M3 · Output analysis methods.** Published methods for choosing warm-up length and number of replications.
- **M5 · Simulation-based optimization.** Ranking-and-selection and Bayesian methods from the simulation literature.
  Record which ranking-and-selection procedure, if any, replaces the fixed top-three confirmation.
- **M5 · Solver layer.** Current versions and licences of HiGHS, Pyomo, OR-Tools and Optuna.
- **M2 and M5 · Benchmark sources.** Textbook problems with published answers that may be reused freely.
- **M4 · Prior art.** Papers on generating process simulation models from text, for the block design.
- **Phase 2 · Before its items are built** (the Phase 1 review; owner decisions of 2026-11-13).
  Done, in `docs/research/spec-2-*.md`: time-varying arrivals (D10); the constructs of D11; the warm-up check against MSER-5 on the templates (E1 M3-2); an engine trial for nonlinear and mixed-integer nonlinear models (B1); the rule that chooses the ranking-and-selection method (D1); a noise-aware search method (E1 M5-23).

## Acceptance tests

| Test | Milestone | Checked by | Evidence |
| --- | --- | --- | --- |
| Every block has a unit test and appears in a benchmark | M2 for the five prototype blocks, M4 for the rest | agent | M2: `tests/engines/process/test_source.py`, `test_server.py`, `test_delay.py`, `test_branch.py`, `test_sink.py`; `benchmarks/mm1` (source, server, sink), `delay`, `branch`; `test_every_m2_block_appears_in_an_m2_benchmark` in `tests/benchmarks/test_benchmarks.py`. M4: `test_queue.py`, `test_batch.py`, `test_unbatch.py`, `test_store.py`, `test_resource_pool.py`, `test_schedule.py`, `test_failure.py`; `benchmarks/queue_loss` (queue), `batch_unbatch` (batch, unbatch), `store_deterministic` (store), `resource_pool` (resource_pool and a server's `pool`), `schedule_deterministic` (schedule), `failure` (failure); `test_every_block_type_appears_in_a_benchmark_at_or_before_its_milestone` covers all twelve types |
| All benchmarks tagged at or before the current milestone pass on every build | M2 onward | agent | `tests/benchmarks` |
| The three example models run end to end | M2 | agent | `tests/engines/process/test_example_models.py` |
| The three-machine line and the warehouse agree with their closed-form theory at 300 replications, within 3 standard errors | M13 | agent | `test_each_example_agrees_with_its_theory_at_300_replications` in `tests/engines/process/test_example_models.py` (#75) |
| A 30-replication run of the three-machine line finishes in under one minute (proposed target; measured per the Build guide protocol) | M3 | agent; the owner's low-tier measurement is listed, not gated (#102) | M3 measured: `tests/perf/test_three_machine_line.py` and `docs/research/perf-M3.md` (1.5 to 1.8 s with 4 workers, not on the low tier) |
| Mathematical optimization benchmarks pass | M5; M10 for the transport plan | agent | `benchmarks/product_mix`, `knapsack`, `assignment` and `diet`, run by `test_benchmark` in `tests/benchmarks/test_benchmarks.py` through the HiGHS adapter (AKS-108); the adapter's status cases in `tests/engines/optimize/test_solver.py`; `benchmarks/transport` with the indexed layout (AKS-123) |
| The machine-count test finds `tills` = 2 and equals the enumerated best | M5 | agent | `tests/runs/test_search.py`: `test_the_machine_count_search_finds_2_tills_equal_to_the_enumerated_best` (budget 10, the exhaustive path, against all five `tills` run as scenarios) and `test_the_machine_count_search_on_the_optuna_path_is_feasible_and_repeats` (budget 3); `benchmarks/machine_count` (AKS-109) |
| Plans go to HiGHS without Pyomo, with every answer, status, dual and refusal as before; a cancel ends a solve that is under way; HiGHS keeps to the run's workers; the time and the peak memory of a transport plan of 100,000 variables are recorded (#1156) | M26a | agent; `tests/engines/optimize/`, the benchmarks, `tests/perf/` | |
| A coefficient, a limit, a bound and a table's cell take a parameter; a plan with scenarios is solved for each, and Results shows the decisions that changed; a file without them gives the same numbers (#835) | M26a | agent; `tests/model/`, `tests/engines/optimize/`, `ui/e2e/plan.spec.ts` | |
| A formula typed in a goal or a limit is saved as the tree, an error points at its character, and it sums over a set and reads a table; the council's paint and Haverly's first problem are built from a blank plan in the app with the answers of their files; a formula that is the same in every limit of a `for` warns, and the app offers SCIP and says what cannot be combined with a formula (#853) | M26a | agent; `ui/e2e/formula.spec.ts`, `tests/model/test_expressions.py` | |
| Haverly 1 to 3 give 400, 600 and 750, each proven, and the best blend of the NIST yarn mixture is that of its published equation; the small copper case is compared with its paper, with what it does not check (#854) | M26a | agent; `benchmarks/`, `tests/benchmarks/` | |
| The product mix's labour is worth 4 from 300 to 800 hours and its wood 1 from 225 to 600, and Results says so; a plan whose worth is not one number says that, and a plan with whole numbers says what one unit more brings, or nothing (#1157) | M26a | agent; `tests/engines/optimize/`, `ui/e2e/plan.spec.ts` | |
| A filter, a lag, a soft limit, a limit that depends on a yes/no decision, and a decision that is 0 or within its bounds each equal a case worked out by hand or by enumeration, and are set on the Plan screen; Results says by how much a soft limit was missed (#1158) | M26a | agent; `tests/model/test_planning_keys.py`, `tests/engines/optimize/test_planning_words.py`, `ui/e2e/plan-words.spec.ts` | |
| A chain that plans and then simulates the plan runs, with an answer checked by hand; a link from a plan without an answer fails with the reason (#1159) | M26a | agent; `tests/runs/`, `ui/e2e/outline.spec.ts` | |
| A trade-off with a formula gives the front worked out by hand, and a linear one the same front on both engines (#1160) | M26a | agent; `tests/engines/nonlinear/` | |
| A solve that starts from an earlier plan never takes it as proof, says so when it breaks a limit, and its results name the run it started from (#1161) | M26a | agent; `tests/engines/` | |
| The example plans give no warning of units, and one with kg where t was meant gives one, at the term (#939) | M26a | agent; `tests/model/` | |
| Two runs of one chain are told apart by the model each ran, and a chain's results say when one of its models has changed since (#1058) | M26a | agent; `ui/e2e/compare.spec.ts`, `ui/e2e/outline.spec.ts` | |

## Changes in this version

2026-12-28, version 1.31, M21b closed (#1130):

- 2026-12-28, openings at a fraction of a second (#1117, M21b): a source and the units that `opening_hours` open together now reach each opening at the same floating-point time, so no item that comes as both open is turned away; "Opening hours" said so already.

2026-12-28, version 1.30, M21c closed (#1107):

- 2026-12-27 (#810): "Pool" says that a pool can lock the model for ever, which spec 1's W213 warns of; how a pool works is unchanged.
- 2026-12-27, opening hours (#823, M21c; `docs/decisions/2026-12-27-one-setting-for-opening-hours.md`): "Block reference" and the new rule "Opening hours" add the block `opening_hours`, format 0.23, which opens several sources, servers and pools at the same hours; "Targets" counts it with a schedule; "Benchmark definitions" adds the opening hours case.
- 2026-12-27, compare or search (#824, M21c): "Scenarios" of "Simulation-based optimization" says that a scenario setting a search variable shows the best value found; what runs is unchanged.
- 2026-12-27, why there is no plan (#826, M21c; `docs/decisions/2026-12-27-why-there-is-no-plan.md`, a reading): "Mathematical optimization in the model file" has "No plan": `why` in `summary.json`.
- 2026-12-27, the rule `least_busy` (#827, M21c; `docs/decisions/2026-12-27-a-rule-that-counts-items-in-service.md`, a reading): "Block reference" and "Branch rules" have it.

2026-12-27, version 1.29, M33 closed (#627):

- 2026-12-27, a formula with several goals (#596, M21c; FRM-7 of the council of 2026-12-25): the hint of E523 no longer names an engine that refuses the rest of the model.

2026-12-27, version 1.28, M35 closed (#901):

- 2026-12-25, the expert council's second round (`docs/decisions/2026-12-25-every-domain-planned.md`; no behaviour changes): "Process block library" lists the planned process features and their issues.

2026-11-05, version 0.3, spec review council:

- C11 (ARCH-19, SIM-8, SIM-13, ARCH-16, TEST-5, SIM-5, SIM-2): summary aligned with binding text; benchmark milestones; 3 × standard error pass rule with fixed seeds and 100 replications.
- C12 (SIM-13, SIM-14, SIM-4, TEST-6, ARCH-10): `routes`, `on_full`, `period`, `lifo`, store behaviour; branch rules; proposed block behaviour defaults.
- C13 (SIM-10, SIM-11, ARCH-11, SIM-16, SIM-8, SIM-17, ARCH-3, TEST-6): time-weighted statistics, availability, scheduled fraction, discard rates, `model.wip.mean`; t quantile from scipy; paired scenario differences; time series; warm-up check.
- C14 (SIM-3, SIM-4, SIM-5, TEST-5, TEST-6, TEST-7, SIM-2): benchmark folders and `expected.json`; one known-answer case per block and four optimization cases; machine-count case.
- C15 (SIM-19, ARCH-15, TEST-2, PRD-1): prototype rows marked reference only; targets for the two example files written at M1.
- C16 (ARCH-1, ARCH-2, SIM-7, TEST-7, ARCH-18, PRD-8): optimization `summary.json`; search procedure with baseline, exhaustive path, confirmation stage and result layout; fidelity for process models.
- C17 (TEST-1, TEST-8, TEST-12, TEST-6): version line, research items tagged, acceptance table.

2026-11-06, version 0.4, M1 closed (AKS-94); the lines below were added after version 0.3, during the review of PR #1 and the M1 build:

- 2026-11-06, sync to Claude Docs: the `<server|queue>` rows of "Statistic definitions" escape the pipe (`\|`) so the table keeps two columns.
- 2026-11-06, review of PR #1: `model.wip.mean` stops counting an item when it is discarded (by a source or a `queue` with `on_full: discard`) as well as when it reaches a sink, so WIP stays bounded in a stable loss system.
- 2026-11-06, review of PR #1: `<server>.utilization` caps busy time at available capacity at each instant, so off-shift completion of an item cannot push utilization above 1.
  M4 adds a schedule test with a service that crosses a shift end.
- 2026-11-06, review of PR #1: the search's confirmation stage counts the always-confirmed baseline as a feasible candidate, so a search is `infeasible` only when no confirmed candidate, baseline included, meets the constraints.
- 2026-11-06, model loading (AKS-88), found while building the `process` type catalogue (`src/lcsim/model/catalogue.py`): "Block reference" states the kind of the settings it left open (`first_arrival` and `timeout` are time quantities; `max_items`, `queue_capacity`, queue `capacity`, `size`, the store's stock levels, the pool's `capacity` and a shift's `capacity` are integers), makes a queue's `discipline` optional to match its stated default (`fifo`), and names a branch's output ports by their routes.
  "Mathematical optimization in the model file" lists `sense` and `op` words (`==` for equality, which the assignment benchmark needs), says bounds are plain numbers and that a missing bound means none.
- 2026-11-06, meaning pass B (AKS-90): "Rules that apply across blocks" gains "Ranges", the smallest value of each number and time setting and the order of a shift's `start`, `end` and `period`, which the meaning pass checks with E123.
  These were left open by the block table.
- 2026-11-06, example models (AKS-93): "Reference values from the prototype" records the parameters of the two example files written fresh at M1 and reads the warehouse throughput target as the tolerance for the M2 estimate, since a stable model with no loss has a long-run throughput equal to its arrival rate.

2026-11-06, version 0.5, M2 closed (AKS-101); the lines below were added after version 0.4, during the M2 research notes and the M2 build:

- 2026-11-06, M2 research note `docs/research/spec-2-simulation-library.md`: SimPy confirmed as the process engine over salabim and Ciw; "Simultaneous events" now states SimPy's tested ordering (a process start or an interrupt runs first at its instant; nothing runs at the end time).
  The M2 benchmark answers were recomputed from closed-form formulas in `docs/research/spec-2-benchmark-sources.md` and all match.
- 2026-11-06, SimPy adapter core (AKS-98), found while building `src/lcsim/engines/process/`: "Block reference" says a source's first item is created at `first_arrival`, 0 s when absent, and that it stops after `max_items` items (owner to confirm); "Statistic definitions" says an event at exactly the end of warm-up belongs to the observed period, that time-weighted statistics count only the part of the period after warm-up, what `queue_length.max` takes, and that a mean over no items is NaN (owner to confirm).
- 2026-11-06, SimPy adapter delay, branch, blocking and time series (AKS-99), found while building `src/lcsim/engines/process/`: "Rules that apply across blocks" says which M2 block can refuse an item (a server with `queue_capacity`, when no unit is free and `queue_capacity` items wait), that a blocked server unit stays busy and counts in `utilization`, that a delay holds and a branch keeps a refused item, that blocked items move as soon as space frees in the order they were refused, and that a source feeding a branch never discards; "Branch rules" says when the route is chosen, how `probability` maps its one draw per item to a route, and that `shortest_queue` draws nothing and ignores `weights`; "Statistic definitions" names the time-series metrics (`<server>.queue_length`, `<server>.utilization`, `model.wip`), when samples are taken (from 0 s, through warm-up, none at the end) and that a sample is the value after the events of its instant (owner to confirm).
- 2026-11-06, benchmark harness (AKS-100), found while writing `benchmarks/` and `tests/benchmarks/test_benchmarks.py`: "Benchmark definitions" says how the M2 benchmark files read the table: every M2 arrival, service and delay time is exponential (the tandem, delay and branch rows gave only means or a rate), the branch case's routes and sinks, the metric each known answer names, that `value` is the exact closed form in the adapter's SI units, how the estimate and its standard error come from the replication values (a missing metric or NaN fails), when an `exact` check passes, and what the coverage run counts as a pass (owner to confirm).
- 2026-11-06, M2 close (AKS-101), measured with `tests/engines/process/test_example_models.py`: "Reference values from the prototype" replaces the three-machine line and warehouse rows with the adapter's values at each file's own seed and replication count (mean plus or minus the 95% t half-width); both files meet their targets, so no parameter changed.
  The weld wait half-width is 13.3% of its mean (the prototype's 17.3 plus or minus 4.4 min is superseded).
  The M/M/1 and M/M/2 rows keep the prototype's numbers with the M2 benchmark results beside them.
  The acceptance table names its M2 evidence, and the warning line and "Block reference" say that the five prototype blocks now run in the adapter.

2026-11-06, version 0.6, M3 closed (AKS-104); the lines below were added after version 0.5, during the M3 research note and the M3 build:

- 2026-11-06, M3 research note `docs/research/spec-2-output-analysis.md` (AKS-129): the paired-halves warm-up check is kept over MSER-5 and Welch's method, with its 99% level and 5% threshold; "Statistic definitions" now states it precisely: which series and samples it reads, the halves, the statistic and its t quantile, when a metric has changed, one W210 per run with its `path`, `message` and `hint`, and that a search's candidates are decided at M5 (owner to confirm).
- 2026-11-06, experiment manager (AKS-102), found while building `src/lcsim/runs/`: "Statistic definitions" states the NaN rule (a NaN replication value is left out, n is reported, an undefined mean or half-width is `null`), makes the paired scenario differences precise (pairs in scenario order, later minus earlier, NaN pairs left out, separated when n ≥ 2 and |mean| > half-width), and adds to the warm-up check that a metric with m̄ = 0 is not reported as changed, that p rounds a half up and that W210 follows the adapter's warnings (owner to confirm).
  `scipy` is now a runtime dependency: the manager computes `scipy.stats.t.ppf` for every run.
- 2026-11-06, M3 performance (AKS-104): the acceptance row for the 30-replication run of the three-machine line names its M3 evidence, `tests/perf/test_three_machine_line.py` and `docs/research/perf-M3.md`: 1.52 to 1.79 s with 4 workers under `taskset -c 0-3 pytest -m perf` in a 4-core cloud container, so the target is measured, not confirmed.
  The run gets as many workers as the cores the process may use, 4 under the protocol (the simplest reading of spec 3's "cores of the active tier" before tiers exist; owner to confirm).

2026-11-07, version 0.7, M4 closed (AKS-107); the lines below were added after version 0.6, during the M4 build and the reviews of PR #27:

- 2026-11-07, `queue`, `batch` and `unbatch` blocks (AKS-105), found while building them in `src/lcsim/engines/process/blocks.py`: "Rules that apply across blocks" adds "Queue" (an item passing straight through waits 0 s and is never counted waiting; `discipline` picks when space frees; an item counts against `capacity` until it moves; a discarded item leaves work in progress and has no wait) and "Batch and unbatch" (a batch is one unit, created when its first unit was; a timeout per batch; a refused batch waits at the `batch` block while the next collects; an unbatch splits one level and passes a single item on; a sink counts a batch once, with one cycle time; work in progress counts items), and says that a full blocking `queue` refuses while a discarding `queue`, a `batch` and an `unbatch` always accept; "Branch rules" says a `queue` counts every item it holds and a `batch` and an `unbatch` count 0.
  "Statistic definitions" confirms the `<queue>.wait.mean`, `<batch>.wait.mean` and `<source>.discarded`, `<queue>.discarded` rows with their precise readings (a batch's wait ends when it moves on, later than forming when refused), says what a queue's `queue_length` counts, and adds `<queue>.queue_length` to the time series.
  "Benchmark definitions" says how the two M4 benchmark files read the table (components, distributions, metrics, exact values, seeds 1006 and 1007).
  The warning line, the paragraph after the defaults and the acceptance table name the three blocks as built.
  All owner to confirm.
- 2026-11-07, review of PR #27 (AKS-105): "Queue" says that before a queue counts as full, the items the next block takes at that instant move on first, so the items of one batch reaching a discarding queue of 1 through an `unbatch` are not discarded while the next block takes them (owner to confirm).
- 2026-11-07, third review of PR #27 (AKS-105): "Queue" restates the same-instant rule.
  A blocking queue that is full only because its own offer is still due refuses an arriving item, which moves in at that same instant by the Blocking rule.
  A discarding queue decides about such an item only after that offer, discarding it only if the queue is still full with its offer refused.
  The earlier line's wording (the items the next block takes move on first) described the way it was built rather than the rule (owner to confirm).
- 2026-11-07, `store` block (AKS-106), found while building it in `src/lcsim/engines/process/blocks.py`: "Rules that apply across blocks" adds "Store" (a stock-out counted on arrival, waiting items released first in first out by a delivery; a review at time 0 and after every withdrawal, "falls to" read as at or below, one order per review, several outstanding, waiting items not subtracted from the position; the lead time drawn when the order is placed), and says that a store always accepts, that an item refused downstream keeps its unit and waits at the store, and that `shortest_queue` counts the items waiting for stock.
  "Statistic definitions" confirms the `<store>.stock.mean`, `<store>.stockouts` (a count, on arrival) and `<store>.orders` (a rate, when placed) rows with their warm-up readings and adds `<store>.stock` to the time series.
  "Benchmark definitions" says how `benchmarks/store_deterministic` reads the table (seed 1008, exact rows, the cycle arithmetic re-derived: 60.0, 0.100 per hour, 0).
  The paragraph after the defaults and the acceptance table name the store as built.
  All owner to confirm.
- 2026-11-07, `resource_pool`, `schedule` and `failure` blocks and a server's `pool` (AKS-107), found while building them in `src/lcsim/engines/process/blocks.py`: "Rules that apply across blocks" adds "Pool" (a server unit first, then a pool unit asked for first come first served across servers; an item holding a server unit while it waits for the pool is waiting, counts in `queue_length` and for `shortest_queue`, and its unit is not busy; `queue_capacity` limits only items waiting for a server unit; a refused finished item keeps both units until it moves; a pool is never a route; a schedule may target a pool; a server's own statistics are over its own units), "Schedule" (overlapping shifts add up; the scheduled capacity never exceeds the nominal capacity; the capacity at time 0 applies before any event; a rise starts waiting items at that instant, a fall stops no item; built in the adapter for the M2 engine gap) and "Failure" (one alternating process per `failure` block, so one unit at a time, on calendar time from each repair, busy, idle or off shift; available capacity is scheduled minus failed, at least 0; which unit fails, in order: a free available unit, the item in service that started last, which is suspended and resumes with its remaining time at the repair even off shift, a unit with a refused finished item, a unit whose item waits for the pool; a suspended item is neither busy nor waiting), and "Branch rules" says a pooled server counts the items waiting for its pool.
  Each council default (Source when blocked, Failure, Schedule, Batch timeout, Pool, Targets) now says it is built and how it is checked, still owner to confirm (AKS-76); no benchmark contradicted one.
  "Statistic definitions" confirms the `<server>.availability`, `<server>.scheduled_fraction` and `<pool>.utilization` rows with their precise readings, adds to `<server>.utilization` what a pooled or failed unit counts and that no available capacity over the period gives NaN, and adds `<pool>.utilization` to the time series, with how a `utilization` sample reads under a schedule or failure.
  "Benchmark definitions" says how `benchmarks/resource_pool` (seed 1009, both cases in one model), `benchmarks/failure` (seed 1010) and `benchmarks/schedule_deterministic` (seed 1011, the event-by-event answers re-derived) read the table.
  The warning line, the paragraph after the defaults and the acceptance table name every block as built.
  All owner to confirm.

2026-11-07, version 0.8, M5 closed (AKS-109); the lines below were added after version 0.7, during the M5 build:

- 2026-11-07, HiGHS adapter (AKS-108), found while building `src/lcsim/engines/optimize/` and probing Pyomo 6.10.1 with HiGHS 1.15.1: the warning line says the optimization layout now runs; "Mathematical optimization in the model file" says how the adapter fills `summary.json`: the solve, the status mapping with the second solve without presolve and E190 for any other ending, unrounded values, `null` objective and empty `variables` and `constraints` for `infeasible` and `unbounded`, the slack of each `op` and tight as |slack| ≤ 10⁻⁶, constraints with no terms and models with no variables, and duals kept in the engine's own output only (all owner to confirm).
- 2026-11-07, the four optimization benchmarks (AKS-108), found while writing `benchmarks/product_mix`, `knapsack`, `assignment` and `diet`: "Benchmark definitions" says how the files read the table (variable and constraint ids, no experiment or seed, rows `objective` and `variables.<id>` with `sig_figs_4` and exact values, variables checked as well as the objective, a non-optimal status fails, the results HiGHS gives), and the acceptance row names its evidence (owner to confirm).
- 2026-11-07, simulation-based search (AKS-109), found while building `src/lcsim/runs/search.py`, `tests/runs/test_search.py` and `benchmarks/machine_count`: the warning line says simulation-based optimization runs from M5; "Simulation-based optimization" replaces "Proposed; verified at M5" with where it is built and verified, and states the readings it was built to: a candidate is the experiment with one `default` scenario, run in `engine/search-<n>` and `engine/confirm-<n>`; the exhaustive path needs every variable `integer`, and `number` and `quantity` variables are suggested as floats; the Optuna recipe of the research note (seed from one draw of `<seed>:0:optimizer`, baseline enqueued, ask and tell, `suggest_int` or `suggest_float`, `Trial.set_constraint`, a failed trial for an undefined objective); a repeated suggestion is not run again and does not count against `budget`, asking stops after 10 × `budget` asks; the Optuna version recorded for repeats; feasibility on defined means; ranking ties by candidate order; the confirmation replications overlap the search stage's as written (owner to decide whether to make them disjoint); `separated` against the next confirmed feasible candidate; `search.status` (`feasible` or `infeasible`) added to the result, which spec 2 named without a place; the rest of `summary.json` is the best candidate's confirmation; W210 checks only that confirmation; an experiment with a search lists no scenarios (E171).
  "Statistic definitions" gives the warm-up check's scope for a search.
  "Benchmark definitions" says how `benchmarks/machine_count` reads the table, with its results and coverage run, and the acceptance row names its evidence.
  No ranking-and-selection procedure replaces the top-three confirmation (research note decision 1).
  All owner to confirm.

2026-11-09, version 0.9, M10 closed (AKS-125); the lines below were added after version 0.8, during the M10 build:

- 2026-11-09, inventory template (AKS-139), found while writing `templates/inventory_reorder_point`: "Store" says that with unit items and at most one order outstanding the store is the textbook (R, Q) policy with backorders, so its formulas give the store's statistics.
  Owner to confirm.
- 2026-11-09, indexed optimization layout and the transport benchmark (AKS-123): "Mathematical optimization in the model file" replaces "That extension is designed when the transport template is built" with "Indexed problems": sets, tables, a variable's `over`, a constraint's `for`, `terms` and `{"$table": ...}`, the transport plan as the example, how an indexed model is expanded into the flat layout before the adapter sees it (names `ship[north,city]`, the order of the expansion, coefficients adding up), what the results report, and what the layout cannot express (a set twice in one `over`; per-member bounds).
  "Benchmarks" and "Benchmark definitions" give the transport case (cost 2,690) and how its file reads the table, with the LP duality certificate that proves the optimum and its uniqueness; the warning line and the acceptance row name it.
  Owner to confirm.
- 2026-11-09, review of PR #53 (AKS-123): "Indexed problems" says a coefficient sum too large for a float is E123 at the term's `coefficient`.
  Owner to confirm.
- 2026-11-14, the package renamed (#70, owner decision C8): module paths in this spec now read `ithax` (`src/ithax/`, `python -m ithax.<module>`); nothing else changed.
  The distribution, command and folder names follow in the next change.
- 2026-11-14, M12 closed (#100, #99, #135, #70, #78): no further change to this spec at the close.
  Version 1.0.
- 2026-11-14, the store's position (#72, owner decision D12): "Block reference" and "Store" say the position is the textbook one, stock on hand plus on order minus the items waiting for stock, reviewed at every demand (an item that waits included) and not at a delivery; the paragraph on the (R, Q) policy no longer needs at most one order outstanding.
  "Benchmark definitions" adds `benchmarks/store_backlog` (M13): `stock.mean` 1.25, orders one per hour, 4,500 stock-outs, each derived by hand.
- 2026-11-14, the line and the warehouse gated on theory (#75, M13): at 300 replications every theory value of the two rows lies within 2 standard errors, so "Reference values from the prototype" says both files are gated on it at 3 standard errors, the paint wait note gives the 300-replication deviation, and an M13 acceptance row names the test.
- 2026-11-14, zero-time loops (#74): "Rules that apply across blocks" adds "Zero-time loops": more than 1,000,000 events and moves at one instant of a replication stop the run with E196.
- 2026-11-14, review of PR #160 (#74): "Zero-time loops" says that with several workers the other replications are stopped when one ends with E196.
- 2026-11-14, clean solver values (#76; M5-12): "Values" says integer and binary variables are reported rounded and every other number within 64 units in the last place of a whole number (at the size of the numbers it is computed from) as that number, never −0.0, where it said values are HiGHS's, not rounded.
- 2026-11-14, fresh random numbers for confirmation (#79; owner decision 2026-11-07, item 6): "Overlap of the two stages" becomes "Fresh random numbers for confirmation": a confirmation numbers its replications from `search.replications`; "Result" and "Result layout" add each candidate's `evaluations`.
- 2026-11-14, a sampled search's result (#85, M5-23): "Result" and "Result layout" add the search's `method` and `tried`.
- 2026-11-14, alternate optima (#176, owner option B): "Mathematical optimization in the model file" adds how the HiGHS adapter probes the optimal set with at most two more solves and reports spec 1 W211 when another plan reaches the same objective.
- 2026-11-14, HiGHS 1.16.0 (#132): the optimization benchmarks' results say that every row passes with HiGHS 1.16.0 as well; its default tolerances are 1.15.1's (primal and dual 10⁻⁷, MIP feasibility 10⁻⁶, MIP gap 10⁻⁴).
- 2026-11-14, M13 closed (#69, #72, #73, #74, #75, #76, #77, #79, #80, #81, #84, #85, #86, #132, #176 and the two hints of #83): no further change to this spec at the close.
  Version 1.1.
- 2026-11-16, the Phase 1 review (#101; the owner approved the checklist `docs/research/phase-1-review.md` on 2026-11-16): the version line drops "owner to confirm" (2026-11-09 B2); the block defaults, and the six council defaults of "Block reference" each, are confirmed for Phase 1 and tested again in the agent walkthroughs (2026-11-09 B3, C1); "Optimization" adds the Phase 2 objective types and several objectives (B1); the Phase 2 and 3 process constructs (D10, D11), the failure-per-unit note (D13, W203), the source's schedule in Phase 2 (D10, M4-1), no cap on scenarios (B6), ranking and selection in Phase 2 (D1), the warm-up check kept for 0.x (E1 M3-2), `feasible` and duals in Phase 2 (E1 M5-1, M5-10, M5-15), a noise-aware search (E1 M5-23), the `sketch` fidelity in Phase 2 (B7 item 1) and the Phase 2 research items.
  Version 1.2.
- 2026-12-04, duals served (#346, E1 M5-15, M20): "Mathematical optimization in the model file" gives each constraint of `summary.json` its `dual`, `null` for a program with an integer variable; the product mix and transport benchmarks check them.
  Version 1.3.
- 2026-12-04, set aliases, a term's `index` and bounds per member (#258, M10-30, M10-31; M20): "Indexed problems" describes them and narrows "Limits of this layout"; "Benchmarks" and "Benchmark definitions" add the shortest path (M20).
  Version 1.4.
- 2026-12-04, overlapping shifts (#256; M4-29, M19): "Schedule" says the shifts of one schedule do not overlap, which is spec 1's E198, where overlapping shifts added up.
  Version 1.5.
- 2026-12-04, a `feasible` status (#347, E1 M5-1 and M5-10; M20): "Status" adds `feasible`, the `solver` settings and the gap rule; the summary layout adds `gap` and `settings`; a gap beyond the largest float is `null` (review of PR #375).
  Version 1.8.
- 2026-12-04, a store's queue (#255; M4-20, M19): "Statistic definitions" adds `<store>.queue_length.mean` and `<store>.queue_length.max`, the items waiting for stock, and the time series `<store>.queue_length`; the store backlog benchmark checks both exactly.
  Version 1.6.
- 2026-12-04, M18 (#108, #344; owner decision D1; judge decisions on #300 and #301): "Simulation-based optimization" adds "Selection", KN after the search when `search.indifference_zone` is given, the search has no constraints and 2 to 500 settings are compared, and `search.selection` in the result with its wording; a search without δ is unchanged; `separated` requires the best's favour.
  Version 1.7.
- 2026-12-04, arrival rates (#352; D10; judge decision on #359): "Block reference" lets a source take `arrival_rate` in place of `interarrival`; the new rule "Arrival rate" gives its shape, checks and sampling by inversion; "Benchmark definitions" adds the arrival rate case, a day and to noon.
  Version 1.9.
- 2026-12-04, several objectives (#349, B1; M20): "Several objectives" adds weighted sum and ε-constraint on HiGHS with a payoff table and the front in `summary.json`; "Benchmarks" and "Benchmark definitions" add the trade-off case.
  Version 1.10.
- 2026-12-04, nonlinear optimization (#348, B1; M20): "Nonlinear optimization" adds the `scip` adapter, its driver, status mapping and values; "Features an engine supports" makes each optimization adapter refuse what it does not solve, with E523 (review of PR #381); "Benchmarks" and "Benchmark definitions" add HS71, the camel and two MINLPs.
  Version 1.11 (the merge queue's number).
- 2026-12-04, M18 (#254; M5-21): "Simulation-based optimization", "Scenarios": a search runs within each listed scenario, from the scenario's values, with `searches` in place of `search` in the result; one search without scenarios is unchanged.
  "The rest of `summary.json`", "Warm-up check" and "Statistic definitions", "Scope" name the case with listed scenarios.
  Version 1.12.
- 2026-12-04, M18 (#253; judge decision on #364): "Fidelity for process models" defines the `sketch` preview; "Selection" gains the reason `sketch_preview`.
  Version 1.13.
- 2026-12-04, a Pareto search (#350, B1; M20): "Simulation-based optimization" adds "Several objectives: a Pareto search" (NSGA-II on two or more objectives, confirmation of the search-stage front capped at 20 by crowding distance, exact dominance on confirmed means, the result's `front`, `front_truncated` and `front_basis`, and `best` as the front point best in the first objective); "Benchmark definitions" adds Pareto tills.
  Version 1.14.
- 2026-12-04, reneging (#353; D11; judge decision on #359): "Block reference" gives `server` and `queue` an optional `patience`; the new rule "Reneging" says when it is drawn, who reneges and what is counted; "Statistic definitions" adds `<server|queue>.reneged`; "Benchmark definitions" adds the M/M/1+M case.
  Version 1.15.
- 2026-12-04, assembly (#354; D11; judge decision on #359): "Block reference" adds `assemble`; the new rule "Assembly" gives its ports, order, creation time and blocking; "Benchmark definitions" adds the deterministic assembly case.
  Version 1.16.
- 2026-12-04, failure per unit and preventive replacement (#357; D13, #239; judge decision on #359): "Block reference" gives `failure` the optional `per_unit` and `preventive`; the new rule "Failure per unit and preventive replacement" says how they run and draw; "Benchmark definitions" adds the two cases.
  Version 1.17.
- 2026-12-04, partial availability (#356; D11; judge decision on #359): "Block reference" gives `failure` an optional `speed`; the new rule "Partial availability" says which unit slows and how work goes on; `<server>.availability` counts a slowed unit as failed; "Benchmark definitions" adds the partial availability case.
  Version 1.18.
- 2026-12-05, a store's policy (#355; D11, M4-15): "Block reference" gives `store` the optional `review_period`, `order_up_to` and `multiples` (format 0.15); "Store" says how they choose the policy, (s, Q), (s, nQ), (s, S) and each with periodic review, that `orders` counts orders, and that the largest reachable stock must be a float (E502); "Ranges" adds `order_up_to` and `review_period`; "Benchmark definitions" adds the periodic review and orders in multiples cases.
  Version 1.19.
- 2026-12-05, item attributes (#358; C5, D11): "Block reference" gives a source `attributes`, a branch the rule `attribute` with `attribute` and `matches`, and a server and queue the discipline `priority` with `priority_attribute` (format 0.16); the paragraph after the block table no longer defers them; "Discipline" adds `priority`; the new rule "Attributes" says how attributes are drawn and carried, how the rule routes, and that an attribute's `data` column holds plain numbers; "Benchmark definitions" adds the two-class priority and attribute routing cases.
  Version 1.20.
- 2026-12-05, pymoo's NSGA-II (#401, owner decision #233; M20; `docs/decisions/2026-12-05-pymoo-nsga-ii.md`): "Several objectives: a Pareto search" replaces Optuna's `NSGAIISampler` with pymoo's NSGA-II through one ask-and-tell driver, with `method` `pymoo` and the manifest's `optimizer` naming pymoo; "Result" and "Result layout" add the `method` `pymoo`; "Benchmark definitions" adds ZDT1 through that driver (IGD below 0.01); "Optuna" and the Pareto search pass `integer` variables as offsets from `min` and run the baseline itself (review of PR #405).
  Version 1.21.
- 2026-12-17, an acceptance row that could not close (replan, spec drift): the one-minute row is checked by the agent's measurement; the owner's low-tier confirmation, pending since M3 (AKS-82), is listed on #102 and no longer gates the row.
  Version 1.22.
- 2026-12-24, stale sentences (#577, M23h; the plan review of 2026-12-17, "Spec fixes"; no behaviour changes): the opening and the warning name the SCIP adapter, pymoo and `assemble`; "Process block library", "Optimization", "Block reference", "Statistic definitions" (`availability` under `per_unit`), "Mathematical optimization" and "Simulation-based optimization" say what M18 to M20 built where they said it comes in Phase 2, and pymoo, not Optuna, for NSGA-II; the MSER-5 comparison and the Phase 2 research are named as done; a failed benchmark is recorded in a decision record.
  Version 1.23.
- 2026-12-25, a front's goals are cleaned (#693, M23i; `docs/decisions/2026-12-25-a-plans-headline-and-numbers.md`): "Several objectives" says that each point's objectives are cleaned of noise beside their own terms, as a plan's `objective` already is.
  Version 1.24.
- 2026-12-25 (expert council, `docs/research/council-2026-12-25/README.md`; no behaviour changes): "Nonlinear optimization" says what blending needs of it, and points to spec 8.
  Version 1.24.
- 2026-12-25, the good units of a server with a failed one (#786, M23i; `docs/decisions/2026-12-25-a-failed-unit-holds-no-good-one.md`): "Failure" says that an item on a failed unit does not keep an available unit idle, as it did in every version before; "Statistic definitions" says that a failed unit is not busy, also with a refused item, and "Blocking" follows; the benchmark "Capacity under failures" is added.
  Version 1.24.
- 2026-12-25, no plan that breaks its own limits (#787, M23i; `docs/decisions/2026-12-25-a-plan-meets-its-own-limits.md`): "Mathematical optimization in the model file" and "Nonlinear optimization" add the plan check, the solves after a broken plan and E524; before, such a plan was reported `optimal`.
  Version 1.24.
- 2026-12-25, a server's learning curve (#781; spec 5 "People in models" (a), M24): "Block reference" gives `server` the optional `learning_rate` (format 0.19); the new rule "Learning curve" says what is counted; "Benchmark definitions" adds the learning curve case.
  Version 1.25.
- 2026-12-25, absenteeism (#782; spec 5 "People in models" (a), M24): "Block reference" gives `resource_pool` the optional `absenteeism` (format 0.20); the new rule "Absenteeism" says what a shift is, when absences are drawn and what happens to units in use; `<pool>.utilization` and its time series leave the absent units out; "Benchmark definitions" adds the absenteeism case.
  Version 1.25.
- 2026-12-25, checks that would have caught the wrong answers of #786 and #787 (#846, M23f; `docs/decisions/2026-12-25-what-a-benchmark-does-not-check.md`): "Benchmark definitions" adds the cases "Features that share capacity" and "Linked decision", `not_checked.json` and the check of each engine's answer against its own model.
  Version 1.26.
- 2026-12-25, the crew and the failed units (#809, owner decision; `docs/decisions/2026-12-25-the-crew-moves-to-working-machines.md`): "Failure" makes the available capacity the smaller of the scheduled units and those that work, keeps the old rule as `crew` `stays`, and adds `stop_at_failed`; "Block reference", `<server>.availability`, "Schedule" and "Benchmark definitions" follow.
  Version 1.26.
- 2026-12-26, the adversarial council's faults in plans (M23f; `docs/decisions/2026-12-26-a-bound-and-a-second-solve.md`): "Duals" says that a dual bounds the change and does not promise it (#1018); "Several objectives" solves a point over whole numbers a second time (#1021).
  Version 1.26.
- 2026-12-26, W210's hint (#1017, M23f): it says that a longer warm-up does not help a queue that keeps growing.
  Version 1.26.
- 2026-12-26, a plan that runs out of time (#814, M21a; `docs/decisions/2026-12-26-a-plan-ends-inside-the-runs-time.md`): "Mathematical optimization in the model file" adds "Time", E192 for a time limit reached with no plan, and the probes' limit; "Several objectives" keeps the points that stopped at a limit, with `proven` and `stopped`.
  Version 1.27.
- 2026-12-26, how a station spends its time (#820, M21a; `docs/decisions/2026-12-26-how-a-station-spends-its-time.md`, a reading): the new section "How a station spends its time" defines `state.*` for a server and a pool; "Statistic definitions" adds them, `<server>.utilization.working` and `<sink>.items`; "Benchmark definitions" adds the blocked line.
  Version 1.27.
- 2026-12-26, percentiles and the items left inside (#819, M21a; `docs/decisions/2026-12-26-percentiles-and-unfinished-items.md`, a reading): the new section "Percentiles" defines `.p50`, `.p90`, `.p95` and `.max` for waits and times in the system; "Block reference" gives `server` and `queue` a `wait_target` and `sink` a `time_target` (format 0.23), whose shares are `.within_target`; "Statistic definitions" adds them, `model.wip.start` and `model.wip.end`; "Benchmark definitions" adds the overloaded day and the M/M/1 percentiles.
  Version 1.27.
- 2026-12-26, the limits of each plan of a trade-off (#1026, M21a; `docs/decisions/2026-12-26-a-plan-of-the-trade-off.md`): "Several objectives" adds `constraints` to `trade_off`.
  Version 1.27.
- 2026-12-26, a rounding is no spread (#1056, M21a): "Statistic definitions", a half-width of at most 10⁻¹² of the mean is 0, and two values that differ by at most 10⁻¹² of the larger are equal.
  Version 1.27.
