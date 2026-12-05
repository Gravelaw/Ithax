# A store's policy follows from the settings it has

## Status

Accepted, 2026-12-05, M19. Reading (reversible), made while building #355.

## Context

#355 (D11, M4-15) asks that a `store` gain a policy: periodic review with an order-up-to
level, (R, S) or (R, s, S), and continuous review ordering in multiples, (s, nQ). Before it
a store had one policy, (s, Q) reviewed at every demand, with `reorder_point` and
`order_quantity` required. The issue says a store "gains a `policy`" but does not say how
the model file names it.

## Decision

No `policy` word. Three optional settings, added in format 0.15, choose the policy by
being present:

- `review_period` R (a time above 0): review at 0, R, 2R, … instead of at every demand.
- `order_up_to` S (a whole number at least 1): an order lifts the position to S. It takes
  the place of `order_quantity`, which it excludes (E500), and of `reorder_point` when that
  is left out, which then reads as S − 1, so (R, S) needs only R and S. A given
  `reorder_point` must be below S (E501): (R, s, S) and (s, S).
- `multiples` (true or false, default false): with `order_quantity` Q, an order is the least
  multiple of Q that lifts the position above the reorder point, (s, nQ). True beside
  `order_up_to` is E500.

`reorder_point` and `order_quantity` become required unless `order_up_to` is given, through
the catalogue's existing `required_unless` (E122 names `order_up_to` as the alternative).
A file without the new settings behaves exactly as before, so every older file and
benchmark is unchanged. `orders` still counts orders, not units.

E500 and E501 are the first two codes of M19's block (E500 to E519).

## Consequences

Every textbook policy of the issue is one combination of settings, and none needs a
setting it does not use. A `policy` word could still be added later as a shorthand without
changing these meanings. The interface shows the three settings as ordinary optional
settings of a store.

## Dependencies added

None.
