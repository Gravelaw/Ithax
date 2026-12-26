# A limit's figure is worded as a bound, and a trade-off over whole numbers is solved twice

## Status

Accepted, 2026-12-26, M23f. Reading (reversible), from the adversarial council of 2026-12-26 (AOPT-1, AOPT-2;
#1018, #1021).

## Context

Two statements about plans were wrong. "Goal change per unit more" gave 33.33 for a limit where one more unit
brings 0, because three limits met at the best plan and HiGHS gives one of several valid duals. And a trade-off by
ε-constraint over whole numbers could list a plan that another beats at the same cost: 27 of 344 points in 40 small
transport plans. The weight that breaks ties, 10⁻⁶, is below HiGHS's tolerances.

## Decision

- **`dual` keeps its value and its field; its name on the screen becomes true.** A valid dual always bounds the
  change, so Results and the PDF say "at best". Solving again for one more unit was left out: it costs a solve for each
  limit, and it is no rate either, since a limit of 0.05 cannot take one more unit. Figures for one more and one less
  can come later as new fields (M26a, "a limit's worth is said with its range").
- **With `integer` or `binary` variables, a point with a goal of weight 0 is solved a second time,** the other goals'
  sum with the first result held. A larger weight, 10⁻⁴, also gave the right front on the cases tried, but it is a
  tuned number and no guarantee. Fronts over `continuous` variables are not changed.
- **The limit of 1,000 solves at load (E521) counts points as before,** so a model that loads keeps loading.

## Consequences

- A trade-off over whole numbers takes up to twice its solves. The run's time is shared among all of them.
- A saved run keeps its front. Running the model again can replace a beaten point.

## Dependencies added

None.
