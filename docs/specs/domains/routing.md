# Routing: which vehicle visits which stops, and in what order

> Version 0.1 · first draft, 2026-12-26 (M33, #627) · working copy in the repository (source of truth) · changes are listed under "Changes in this version".

The first question it answers: "Which van takes which stops tomorrow?"

> **Warning: only the core is built.** `src/ithax/engines/routing/` solves a problem given in Python and passes the benchmarks below.
> No model file, screen, API route or MCP tool reaches it yet: a `routing` domain needs M35 (#604, #605).
> "The model file" and "In the app" are drafts, settled when that work starts.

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
- **Sizes:** up to 1,000 stops, the largest published problems the engine is judged by. A number is 0 or from 10⁻⁹ to 10¹² in base units.

## Whole numbers

PyVRP takes whole numbers only.

- Distance, time and load each get a unit. Limits, windows, services and demands are whole multiples of it where they can be, so ten loads of 0.1 fill a vehicle of 1. Numbers stay exact up to 131,072 units, such as a day in seconds or 131 km in metres.
- What does not fit a unit is rounded by less than one unit, which is then about 1/16,000 of the largest number (3 m in 50 km): a need up, a limit down. A plan that fits the rounded problem fits the real one.
- The rounding adds up along a route. A plan may be missed when a route of 20 legs has less than about 20 units to spare, which is 60 m in 50 km. A finer unit would leave too few steps for the prices when one vehicle is very dear.
- The clock starts when the first vehicle leaves or the first window ends, so a date alone does not coarsen the times. A vehicle that could leave sooner leaves about its longest leg before the first stop opens. With stops that are always open, it leaves as long before the first moment given as it takes to make all of those, or as its longest time out. Two things still coarsen the times: a shift or a window months from the others, and full dates with many stops that are always open and vehicles with neither a start nor a longest time out.
- A leg longer than every vehicle's limit does not count as the largest number. Any other very long leg does, so "no road" is not to be written as a huge distance; the model file needs a way to say it.
- Prices are kept exactly where they can be. Otherwise they are rounded as finely as still leaves a limit broken by a thousandth of the largest number dearer than anything it saves. They only guide the search. A price that stands for "never", such as a vehicle at 1e9, still coarsens the others: leave such a vehicle out.
- When that search finds no plan, a second one makes every single unit past a limit dearer than what it saves. Without it, a plan a few seconds late can look better than one more vehicle, and none is found.
- A shift that holds no whole unit of time is not used.

## The search

- PyVRP improves a plan step by step. It ends after 10,000 steps with no better plan, or after 30 seconds, whichever is first. A first search with no plan ends at half the time, and the second has the rest. When time ended the first search, the answer says that time ended it, unless it was cancelled.
- The same seed gives the same plan when it ends by steps. It may not when it ends by time, and the answer says which it was.
- A cancel is seen at the start and between two steps. At 1,000 stops the first step comes within about a second, and the others about 0.2 s apart at most.

## The answer

- For each route: the vehicle, when it leaves and returns, its distance, load and cost, and for each stop when the vehicle comes, starts and leaves. Then the totals.
- Every number is worked out again from the problem's own numbers, not read from the solver. A plan that breaks a limit by more than a billionth of the numbers compared is refused, never shown.
- **No claim of a proof.** The answer is "the best plan found", never "optimal". With no plan it says "no plan found", never "impossible", unless a check of its own proves it. Even four stops can get a plan that is not the best: of 20,000 small random problems with dates and windows, 1 to 6 in 1,000 plans, by the kind of problem, cost over 0.5% more than the best there is, with a short search (400 to 600 steps). A longer search does not always find the better plan.

## The model file (draft)

`domain: "routing"`, with depots, stops and vehicle kinds as components and the tables in `data/`. M35 decides how a domain describes itself, so no key is fixed here.
A stop list and a distance table are read from CSV or Excel through the existing data import.

## In the app (draft)

- On Home and the Canvas: stops from a table, and vehicle kinds as a short form.
- Results: a route plot on plain coordinates, one line for each route, with a table that says the same. No map tiles.
- With a table of distances and no coordinates, only the table of routes is shown.
- One template: a day of deliveries for a small firm.

## Benchmarks

| Case | What it checks | Known answer | Allowed |
| --- | --- | --- | --- |
| `benchmarks/routing/x_n101_k25` | 100 stops, capacity | 27,591, the optimum CVRPLIB lists | 2% above, in 30 s |
| `benchmarks/routing/rc208` | 100 stops, capacity and time windows | 776.1, the optimum CVRPLIB lists, distances cut off at one decimal | 3% above, in 30 s |

Measured on 2026-12-26 with ten seeds each, four at once on 4 cores: X-n101-k25 0 to 0.74% above, in 5.0 to 11.6 s; RC208 0 to 1.88% above, in 5.4 to 7.7 s.

## Acceptance tests

- [ ] (M33) PyVRP is pinned, with a licence record, and the licences page lists it and what its wheel compiles in.
- [ ] (M33) Depots, vehicles, stops, demands, time windows, and straight lines or a table: on 60 fixed random problems of four stops, two depots and two kinds of vehicle, the plan costs what the cheapest of all plans costs, and there is no plan when none exists.
- [ ] (M33) Both benchmarks pass.
- [ ] (M33) A plan never breaks a limit, whatever the sizes of the numbers, and hundreds of stops with a cost for each vehicle get a plan.
- [ ] (M33) The day does not change the plan, and jobs that just miss sharing a shift get a vehicle each.
- [ ] (M33) The same seed gives the same plan when the search ends by steps; a cancel ends it.
- [ ] (M33, needs M35) A `routing` model loads, checks, edits and runs, and every refused model gives an issue with its place.
- [ ] (M33, needs M35) The API and the MCP tool give the same answer, by a parity test.
- [ ] (M33, needs M35) Results show the route plot and its table; both work with a keyboard and a screen reader.
- [ ] (M33, needs M35) One template with a lesson and an expected answer.
- [ ] (M33, needs M35) Nothing is fetched: a run passes with the network off.

## Changes in this version

- 2026-12-26, version 0.1 (#627): first draft, with the core and its benchmarks built (`docs/decisions/2026-12-26-pyvrp-dependency.md`).
