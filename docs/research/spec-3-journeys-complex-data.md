# Research note: journeys on harder data, by role

Date: 2026-12-23. For issue #692 and the journey map (`docs/release/journey-map.md`).

Asked by the owner: walk the journeys on more complex data, from a beginner to senior and
principal optimization engineers, managers and operations research people in supply chain and
manufacturing, with product mix, scrap mix and raw material mix.

## How it was done

A script drove the built interface and the real service in Chromium at 1280 x 800. The roles are
simulated: no real person took part. The scrap mix was built by hand through the interface, and
the call file was imported through it. The other models were loaded through `/v1`, then opened,
run and read in the interface. Models and sources are in the project's files
(`dataset-trials/`), not in the repository: the textbook problems' terms are not cleared.

## The journeys

| Role | Task and data | Outcome | Where it got hard |
|---|---|---|---|
| Beginner | The Coffee shop queue lesson, to the exercise's answer | Done, in 4 clicks to the exercise. The answer names the reason | At 800 px high the prediction choices show as a sliver under the change. The page then leads with "No finding rule fired" (#595) |
| Operations analyst | Fit service times from 51,708 calls (Kaggle, CC BY-SA 4.0) and use them | Done. Exponential, mean 299.1 s; the run rightly says one till cannot keep up | The "Fit this column" choice is outside the visible table, so the row id is what gets fitted |
| Manager | How many agents does the call centre need? 3, 4 or 5 | Done. Average waits 63.6 s, 12.3 s and 2.5 s; the Erlang C formula gives 65.8, 12.8 and 2.6 | No Run on the Experiment screen. The model as written (2 agents) is not in the comparison. Waits are in minutes for one option and seconds for the next (#593) |
| Process engineer, scrap mix | Cheapest steel charge from ingots, alloys and scrap: 8 decisions, 3 limits | 8,495, as published. Built from nothing in 22 clicks and 51 fields | Nothing blocked it |
| Planner, raw material mix | Oil buying and blending over 6 months: 96 decisions, 65 limits | 107,842.59, as published (£107,843) | The Table view is one field per decision per limit; 7,094 controls on the page |
| Senior engineer, product mix | 7 products on 5 machine types over 6 months: 126 decisions, 79 limits | 93,715.18. No source was found to confirm the book's figure | The Diagram is a tangle; names are cut off in the Decisions table |
| Supply chain OR analyst | Which of 16 warehouses to open for 50 customers (OR-Library cap41) | 1,040,444.375, as published | Shown as 1,040,000. The Results page is 26,189 px long, mostly zeros |
| Principal engineer | The same with 100 warehouses and 1,000 customers (OR-Library capa) | Loads, solves and reports its gap; at a 20 s limit it had not reached the published 19,240,822 | See "The large network" |

## What the senior roles need and do not get

1. **The answer.** The headline is a paragraph of raw ids, repeated under Findings. It can hold
   solver noise, such as `ship[w1,c656] = 0.00000000000437`.
2. **The exact objective.** It is rounded to four figures, too few to check a plan against a
   ledger or a published optimum.
3. **Only what matters.** Every decision at zero is listed, and the decisions chart draws every
   bar on top of the next.
4. **Editing by table.** Sets, tables and terms of an indexed plan cannot be edited in the app
   (#118, #546, #618).

## The large network

Measured with nothing else running, on a 4-core cloud machine: 100,100 decisions, one run each.

| Step | Time |
|---|---|
| Open the project on the Canvas | 1.0 s |
| Save one changed field | 3.9 s |
| Solve, with a 20 s limit | 34 s from Run to Done |
| Open Results | 7.2 s |

The solve stopped at 120,100,000 with a gap of 86.9%, far from the published optimum; a longer
limit was not tried. The headline words that gap as "within 86.9% of the best possible", which
sounds better than it is. The Results page holds 506,137 page elements and is 2,885,301 px long.

## Which issue takes what

| Finding | Issue |
|---|---|
| A long plan's headline, objective, zeros and chart | #693 |
| Choosing the column to fit, the row id, the unit message | #694 |
| Run and the model as written on the Experiment screen | #695 |
| Large plans: time to edit and to read | #696 |
| Clipped palette lists, the lesson's choices, the empty Problems pane | #697 |
| One comparison table and one unit | #593, already open |
| "No finding rule fired" as the headline | #595, already open |
| Editing indexed plans | #118, #546, #618, already open |

The Diagram of a flat plan with over 90 decisions has no issue of its own: the way out is the
indexed form, once it can be edited.

## Limits

- One window size and one browser; no screen reader was used on these journeys.
- Simulated roles find what is broken, not what a real planner would prefer. #126 (outside
  testers) is still needed.
- A different solve time limit or machine changes the large network's result.
