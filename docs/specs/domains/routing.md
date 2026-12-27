# Routing: which vehicle visits which stops, and in what order

> Version 0.2 · first draft, 2026-12-26 (M33, #627) · working copy in the repository (source of truth) · changes are listed under "Changes in this version".

The first question it answers: "Which van takes which stops tomorrow?"

> **Warning: young.** The app edits, runs and shows a routing model, but no outside user has tried it. "In the app" says what is not built yet.

## Scope

- **In:** depots, kinds of vehicle, stops with a demand and a time window, straight-line distances or a table the user gives, on a computer with no network.
- **Out:** maps, road distances and traffic (the user gives a table); a split delivery; a stop left out for a price; several trips a day for one vehicle; pickups paired with deliveries. PyVRP has the last three, so each can follow when a user asks.

## The problem

Each stop is visited once, by one vehicle, on one route. A route starts at the vehicle's first depot and ends at its last.

| Part | Setting | Meaning | Without it |
| --- | --- | --- | --- |
| Depot | place | Where vehicles start and end | |
| Stop | place, demand | What the stop takes of a vehicle's capacity | Demand 0 |
| | service | How long the vehicle stays | 0 |
| | earliest, latest | When service may start. A vehicle that comes sooner waits | Any time |
| Vehicle kind | count | How many there are. Each makes one route or none | 1 |
| | start, end | Its depots, which may differ | |
| | capacity, longest distance, longest time out | Limits of one route | No limit |
| | shift | The earliest it leaves and the latest it returns | No limit |
| | speed | Turns distances into times | Needed with any time limit or price on time, unless a table of times is given |
| | fixed cost, cost of distance, cost of time | What a used vehicle costs. An unused one costs nothing | Distance costs 1 |

- **Distances** are straight lines between coordinates, or a table from each place to each other. A table need not be the same both ways.
- **Goal:** the least total cost. With the costs left alone, that is the least distance.
- **Sizes:** up to 1,000 stops, the largest published problems the engine is judged by. A table that gives every way does not reach that: a model file is 8 MiB at most, which is about 550 stops with distances and 400 with times too. Coordinates, or the ways between neighbours, do. A number is 0 or from 10⁻⁹ to 10¹² in base units.

## Whole numbers

PyVRP takes whole numbers only.

- Distance, time and load each get a unit. Limits, windows, services and demands are whole multiples of it where they can be, so ten loads of 0.1 fill a vehicle of 1. Numbers stay exact up to 131,072 units, such as a day in seconds or 131 km in metres.
- What does not fit a unit is rounded by less than one unit, which is then about 1/16,000 of the largest number (3 m in 50 km): a need up, a limit down. A plan that fits the rounded problem fits the real one.
- The rounding adds up along a route. A plan may be missed when a route of 20 legs has less than about 20 units to spare, which is 60 m in 50 km. A finer unit would leave too few steps for the prices when one vehicle is very dear.
- The clock starts when the first vehicle leaves or the first window ends, so a date alone does not coarsen the times. A vehicle that could leave sooner leaves about its longest leg before the first stop opens. With stops that are always open, it leaves as long before the first moment given as it takes to make all of those, or as the longest any vehicle with no start may be out, whichever is less. Two things still coarsen the times: a shift or a window months from the others, and full dates with many stops that are always open and any vehicle with neither a start nor a longest time out.
- A leg longer than every vehicle's limit does not count as the largest number. Any other very long leg does, so "no road" is not to be written as a huge distance: leave the way out of the table ("The model file").
- Prices are kept exactly where they can be. Otherwise they are rounded as finely as still leaves a limit broken by a thousandth of the largest number dearer than anything it saves. They only guide the search. A price that stands for "never", such as a vehicle at 1e9, still coarsens the others: leave such a vehicle out.
- When that search finds no plan, a second one makes every single unit past a limit dearer than what it saves. Without it, a plan a few seconds late can look better than one more vehicle, and none is found.
- A shift that holds no whole unit of time is not used.

## The search

- PyVRP improves a plan step by step. It ends after 10,000 steps with no better plan, or after 30 seconds, whichever is first. With ten stops or fewer, 40 short searches from other seeds follow in the same 30 seconds, each ending after 300 steps with no better plan, and the cheapest plan of all is kept: one search alone could cost half more than the best, however long it was (#1085). A first search with no plan ends at half the time, and the second has the rest. When time ended the first search, the answer says that time ended it, unless it was cancelled.
- The same seed gives the same plan when it ends by steps. It may not when it ends by time, and the answer says which it was.
- A cancel is seen at the start and between two steps. At 1,000 stops the first step comes within about a second, and the others about 0.2 s apart at most.

## The answer

- For each route: the vehicle, when it leaves and returns, its distance, load and cost, and for each stop when the vehicle comes, starts and leaves. Then the totals.
- Every number is worked out again from the problem's own numbers, not read from the solver. A plan that breaks a limit by more than a billionth of the numbers compared is refused, never shown.
- **No claim of a proof.** The answer is "the best plan found", never "optimal". With no plan it says "no plan found", never "impossible", unless a check of its own proves it. Even four stops can get a plan that is not the best: of 26,000 small random problems of one to four stops, each compared with every plan there is, one cost over 0.5% more than the best, and it cost 1.4% more (2026-12-27).

## The model file

`domain: "routing"` (format 0.23), with `components` and, if wanted, `parameters`. It has no experiments: it is solved once.

```json
{"id": "yard", "type": "depot", "params": {"x": 0, "y": 0}},
{"id": "bakery", "type": "stop", "params": {"x": 3, "y": 4, "demand": 2, "service": "5 min", "earliest": "8 h", "latest": "10 h"}},
{"id": "van", "type": "vehicle", "params": {"start": "yard", "count": 2, "capacity": 10, "speed": "50 1/h"}}
```

| Type | Settings |
| --- | --- |
| `depot` | `x`, `y`, `distance_to`, `time_to` |
| `stop` | The same, and `demand`, `service`, `earliest`, `latest` |
| `vehicle` | `start` (a depot, required), `end` (a depot; `start` when left out), `count`, `capacity`, `earliest`, `latest`, `max_distance`, `max_time`, `speed`, `fixed_cost`, `distance_cost`, `time_cost` |

- **Units.** Distances are plain numbers in any one unit, such as km. Times have a unit. `speed` and `time_cost` are so much for each unit of time: `"50 1/h"` is 50 km an hour, or a cost of 50 an hour.
- **Times of day** count from any one moment, such as midnight: `"8 h"`.
- **Tables.** `distance_to` of a place says how far it is to others: `{"bakery": 5, "school": 7.5}`. `time_to` does the same with times. Each direction is given by itself.
- **When any place has a `distance_to`,** all distances come from the tables, and coordinates only place the stops on the plot. The same holds for `time_to` and speeds.
- **A way left out** of a table is the shortest one through other places, and its time is the time of that way. So a list of the roads between neighbours is enough, and a road that is not there is left out. A way that is given is used as given, also when another is shorter.
- **Editing.** To rename a place renames it in every table; to remove one takes the ways to it out.
- A number may be a parameter.

## What is refused

| Code | When |
| --- | --- |
| E122 | A place without `x` or `y` when no table of distances is given; a vehicle without a `speed` when the model has a window, a shift, a longest time or a price on time and no table of times; a way in one table and not in the other, when both are given |
| E123 | A number that is not 0 and is below 10⁻⁹ or above 10¹² in base units; a way from a place to itself that is not 0 |
| E124 | A way to something that is not a place; a start or end that is not a depot |
| E550 | No depot, no stop or no vehicle |
| E551 | More than 1,000 stops |
| E552 | A window that ends before it starts, or a shift with no time in it |
| E553 | No vehicle costs anything |
| E554 | No way from a place to another, not even through others |
| E524 | At the run: the plan found breaks a limit of the model, because its numbers are too far apart |
| W550 | A warning: demands that no vehicle, or not all of them together, can carry |

## The run and its summary

- The engine is `pyvrp`. Its search ends at 30 seconds, or at 80% of the run's time limit when that is less.
- `summary.json` holds `status` (`feasible`, or `no_plan`), `objective` (the cost), `distance`, `time_s`, `stops`, `vehicles` (how many there are), `stopped` (`patience` or `time_limit`), `steps`, `routes` and `places`.
- A route holds `vehicle`, `start` and `end` (its depots), `leaves_s`, `returns_s`, `distance`, `load`, `cost` and `visits`, in order: `stop`, `arrives_s`, `starts_s`, `leaves_s`.
- A vehicle without a `speed`, in a model with no table of times, has no known times: they are `null`, and so is `time_s` when it is used.
- `places` holds each place's `type`, `x` and `y`, and nothing when any has no coordinates.
- With a template's words for its cost, the finding `answer` says it first (spec 4 "Template package").
- The finding `optimization_result` says the cost, the number of routes, and that the plan is not proven the best.
- `get_results` gives an assistant the routes of more than 50 stops without the times and the coordinates, and says so.

## In the app

**The Model screen** has the stops and the depots as rows, and each kind of vehicle as a short form.

- "New empty project" offers "Deliveries (vehicles and stops)", and Home has the lesson "A day of deliveries".
- A time of day is shown and typed as "8:30"; "8" is 8:00, and a time with a unit is taken as it is ("8.5 h"). The file holds "8:30" as `"510 min"`. A stay typed without a unit is in minutes.
- "= trays" in a cell stands for the parameter `trays`. An emptied cell takes the setting out.
- A speed and a price on time are for each hour, unless a unit is typed. A number whose unit the model file leaves out is shown with "(no unit)".
- A cell or a field left while the model is being saved waits its turn, as in a plan's tables (spec 3 "Canvas behaviour").
- With more than 25 stops the rows have pages. A problem chosen in the list turns to its row and its field. One of the whole fleet turns to what mends it: the button that adds what is lacking, or a vehicle's capacity.
- The model's parameters are under the rows, for the cells that take one.
- Of two parts with one name, only the first can be changed until it is renamed. A part whose type is mistyped is listed with its problem, to be removed.
- When a place has a table of distances or times, a note says which and a column counts the ways given. The tables themselves are changed in the model file or by an assistant.
- A new stop has no place until the user gives one: its East and North say "To fill in", and Run waits for them. While a depot, a stop or a vehicle is lacking Run says which to add: first the depot, when a vehicle has none to start at, and the others once every vehicle has its start (spec 3 "To fill in"). A new vehicle starts at the first depot.

**Results** shows, under the headline and the findings:

- **The plan in a few numbers:** cost, distance, the time all vehicles are out, stops, vehicles used, and why the search ended.
- **The routes on the ground:** a plot on plain coordinates, to one scale both ways, with a line for each route. No map tiles. Pointing at a stop says its name, its place in its route and when the vehicle arrives, and lights the route in the table; a row of the table lights its route in the plot.
- **The table of routes,** and **the table of stops** in the order of each route, with the times. The two say all that the plot does.
- Times are written as a time of day ("8:05"), and go on past 24 hours.
- When any place has no coordinates, a sentence says so in place of the plot.
- With no plan, the headline says so, and the screen says what to loosen.

The PDF report has the plot on its first page and each route in words. "Compare with another run" sets the numbers and the routes of two runs side by side.

Not built yet (draft):

- A stop list and a table of distances read from CSV or Excel through the existing data import (#1093).

## Benchmarks

| Case | What it checks | Known answer | Allowed |
| --- | --- | --- | --- |
| `benchmarks/routing/x_n101_k25` | 100 stops, capacity | 27,591, the optimum CVRPLIB lists | 2% above, in 30 s |
| `benchmarks/routing/rc208` | 100 stops, capacity and time windows | 776.1, the optimum CVRPLIB lists, distances cut off at one decimal | 3% above, in 30 s |

Measured on 2026-12-26 with ten seeds each, four at once on 4 cores: X-n101-k25 0 to 0.74% above, in 5.0 to 11.6 s; RC208 0 to 1.88% above, in 5.4 to 7.7 s.

## Acceptance tests

- [x] (M33) PyVRP is pinned, with a licence record, and the licences page lists it and what its wheel compiles in. Evidence: `packaging/linux/licences.json`, `packaging/linux/engine-licences/pyvrp/`, `docs/decisions/2026-12-26-pyvrp-dependency.md`; the package test.
- [x] (M33) Depots, vehicles, stops, demands, time windows, and straight lines or a table: on 60 fixed random problems of four stops, two depots and two kinds of vehicle, the plan costs what the cheapest of all plans costs, and there is no plan when none exists. Evidence: `test_the_plan_is_the_cheapest_there_is`.
- [x] (M33) Both benchmarks pass. Evidence: `tests/benchmarks/test_routing.py`.
- [x] (M33) A plan never breaks a limit, whatever the sizes of the numbers, and hundreds of stops with a cost for each vehicle get a plan. Evidence: `test_a_plan_never_breaks_a_limit_whatever_the_sizes`, `test_a_large_fleet_with_a_cost_for_each_van_has_a_plan`.
- [x] (M33) The day does not change the plan, and jobs that just miss sharing a shift get a vehicle each. Evidence: `test_the_plan_does_not_depend_on_the_day`, `test_two_jobs_that_just_miss_one_shift_get_a_van_each`.
- [x] (M33) The same seed gives the same plan when the search ends by steps; a cancel ends it. Evidence: `test_the_same_seed_gives_the_same_plan`, `test_a_search_ends_when_it_is_cancelled_or_out_of_time`.
- [x] (M33) A `routing` model loads, checks, edits and runs, and every refused model gives an issue with its place. Evidence: `tests/model/test_routing.py`, `tests/engines/routing/test_pyvrp_adapter.py`.
- [x] (M33) The API and the MCP tool give the same answer, by a parity test. Evidence: `test_a_routing_model_answers_the_same_through_the_api_and_through_mcp`.
- [x] (M33) Results show the route plot and its table; both work with a keyboard and a screen reader. Evidence: `ui/e2e/routes.spec.ts`; the plot is a picture with a name, and the keyboard's way to what it shows is the two tables.
- [x] (M33) One template with a lesson and an expected answer. Evidence: `tests/templates/test_delivery_day.py`, `ui/e2e/deliveries.spec.ts`.
- [x] (M33) Nothing is fetched: a run passes with the network off. Evidence: `test_a_routing_plan_is_made_with_outbound_network_blocked`.

## Changes in this version

2026-12-27, version 0.2, M33 closed (#627):

- 2026-12-27 (#1085): a problem of ten stops or fewer is searched again from 40 other seeds; "The search" says so, and how often a small plan is not the best is measured anew.
- 2026-12-27 (#627): "In the app" says how Results shows a plan, with the plot of the routes, its two tables and the report; a route in the summary names its two depots.
- 2026-12-27, the Model screen (#627, M33): "In the app" says how stops, vehicles and depots are shown and typed, and the warning no longer says that the interface has none.
- 2026-12-27, the template "A day of deliveries" (#627, M33): "In the app" no longer lists it as not built, and "The run and its summary" says that the finding `answer` comes first for a model made from it.
- 2026-12-27 (#627): the `routing` domain is built. "The model file", "What is refused" and "The run and its summary" say how, in place of drafts; "Whole numbers" says how a road that is not there is written; the acceptance rows no longer wait for M35 (`docs/decisions/2026-12-27-the-routing-model-file.md`).

Earlier:

- 2026-12-26, version 0.1 (#627): first draft, with the core and its benchmarks built (`docs/decisions/2026-12-26-pyvrp-dependency.md`).
