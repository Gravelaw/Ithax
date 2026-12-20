# A planning workbench for supply chain and production, after M29

## Status

Accepted, 2026-12-17. Owner decision, relayed by the orchestrating session: the owner answered
"Yes" to scheduling the planning workbench that `docs/research/supply-chain-planning.md`
proposes, with the note's recommendations as the answers to its eight questions. Each answer
below is a default applied for the owner to overturn.

## Context

The owner asked whether the supply chain and production planning that o9, Blue Yonder and
DELMIA offer is in reach for Ithax. The research note found that the mathematics is: each
area rests on a method that a maintained, permissively licensed engine implements (HiGHS as
built, OR-Tools CP-SAT, PyVRP, stockpyl, statsforecast). The product shape of those suites is
not in reach and is not wanted: a system of record with ERP and MES feeds, many planners and
10⁷ to 10⁹ cells is a server product, and spec 0 plans none.

The note's trials, on `main` at 2aa7a58: a 12-period lot-sizing model and the 6 × 6 job shop
FT06 loaded in today's `optimization` format with no issue and reached their known optima on
HiGHS (501.20 and 55); the 10 × 10 job shop FT10 stopped at 1011 with a 26% gap after 120 s
on HiGHS, and CP-SAT proved 930 in 8.7 s; a transport plan of 200,000 variables ran in 41 s
at 1.6 GiB.

## Decision

Ithax gains a planning workbench, not a planning system: models a person can read, on their
own machine, with a benchmarked engine. Five steps, as the note sizes them.

| Step | Where | What |
| --- | --- | --- |
| Inventory calculators | M24 | EOQ, newsvendor, (r, Q), safety stock for a service level, Wagner–Whitin, and guaranteed-service placement on a tree, wrapped from stockpyl. Each must cite a published formula and a published worked example, named in M24's research note before the calculator is accepted (guide rule 7). Verified so far: Snyder and Shen, Examples 3.1 (EOQ) and 6.5 (guaranteed service). Not verified: a published source for the 12-period lot-sizing example (501.20). None named yet: the newsvendor, (r, Q), safety stock |
| Templates on today's engines | M30 | A production plan over periods, lot sizing, a two-echelon distribution plan, facility location; no engine or format change. The planning spec is detailed here |
| Scheduling | M31 | A `scheduling` domain on a CP-SAT adapter, with a Gantt view |
| Larger indexed models | M32 | A set of pairs, an ordered set with a lag, tables filled from a data file |
| Routing | M33 | A `routing` domain on a PyVRP adapter, with a route plot |
| Forecasting | M34 | A forecast on a statsforecast adapter, with a backtest and a chart |

M30 to M34 follow M29 and come before Phase 3's P3-1 unless the owner orders otherwise. The
note's order is kept: scheduling before format growth, because the templates and the
scheduling domain show which constructs are really missing; routing and forecasting may swap.

### Defaults applied to the note's eight questions

| # | Question | Default applied |
| --- | --- | --- |
| 1 | A Phase 2 extension, a new spec after M29, or Phase 3 backlog? | A new spec and milestones after M29 (M30 to M34), before P3-1. Only the inventory calculators enter Phase 2, in M24 |
| 2 | May M24 take the inventory calculators? | Yes. They follow M24's calculator pattern and its #234 item 6 decision |
| 3 | Is OR-Tools acceptable as an in-process engine? | Yes: Apache-2.0, in-process, with a licence record when M31 adds it and the notices of the solvers its wheel bundles on the licences page |
| 4 | How far may the format grow for indexed models? | A set of pairs, an ordered set with a lag, and tables filled from a data file; additions only, within 0.x (F7) |
| 5 | Routing offline | Straight-line distances and a matrix the user supplies. No map data is bundled or fetched |
| 6 | Forecasting | Statistical methods only. No machine-learning forecasting |
| 7 | Who is the user? | Both of spec 0's: a planner at a small manufacturer (a CSV file in, a Gantt chart out) and a student (FT06 explained). Each new domain ships a template for each where the two differ |
| 8 | Should Ithax say what it is not? | Yes. Spec 0 gains the line "not a planning system of record; no ERP or MES integration", in M30's spec change |

## Consequences

- The guide's M24 row gains the inventory calculators, and its table gains M30 to M34 after
  M29. `docs/research/phase-2-milestones.md` keeps the same rows, and
  `tests/test_phase_2_milestones.py` names the five new rows.
- Each of M31, M33 and M34 adds a dependency, so each needs its licence record before the
  code, and its benchmarks before a user sees the engine (spec 0 principle 5). stockpyl
  (MIT) is M24's; the note saw it emit `SyntaxWarning` on Python 3.13, which the tests treat
  as errors, so M24's research note settles that first.
- Guide rule 7 holds: no hand-written finite-capacity scheduler and no hand-written MRP
  explosion. A dispatch rule is simulated in the `process` domain; a bill of materials is
  constraints of a plan.
- The planning spec (the note calls it "spec 8"; whether it is a new spec or an annex of
  spec 2 is settled in M30) is written with research notes, a council and owner decisions,
  as specs 5 to 7 were. No spec changes in this PR.
- Tracking: M30 to M34 are GitHub milestones, and their issues carry the label
  `phase:2-planning`: after Phase 2's M29 and before Phase 3, so neither `phase:2` nor
  `phase:3` fits. The inventory calculators' issue is M24's and carries `phase:2`.
- Sizes are the note's estimates, taken from the size of M20, and are not measured. The
  Gantt view and the route plot are the least certain parts; M31's row lets the Gantt view
  move to a row of its own.
- What is not offered, and why, is in the note: enterprise master planning, concurrent
  planning, demand sensing, S&OP workflow, a control tower, order promising and ERP or MES
  connectors.
- The note's FT06 run on HiGHS reported a makespan of 54.999999 where the optimum is 55.
  Spec 2 says a value near a whole number is reported as that number (#76). It is filed as
  an issue, to be settled before a scheduling template ships on HiGHS.

## Dependencies added

None in this PR. Named for later milestones, each to be recorded when it is added:
stockpyl (MIT), OR-Tools (Apache-2.0), PyVRP (MIT), statsforecast (Apache-2.0).
