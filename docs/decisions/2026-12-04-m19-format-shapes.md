# The M19 format shapes for process constructs

## Status

Accepted, 2026-12-04, M19. Judge decision (owner-delegated) on #359: option A, with
amendments; the owner may overrule it. Verdict: https://github.com/Gravelaw/Ithax/issues/359#issuecomment-7406295773

## Context

The M19 row of the build guide adds seven constructs to the model format: time-varying
arrivals (#352, D10), reneging (#353), assembly (#354), periodic and order-up-to stock and
ordering in multiples (#355, D11, M4-15), partial availability (#356), one failure process
per unit with preventive replacement (#357, D13, #239), and item attributes, priority and
attribute routing (#358). A format change is blocking (guide rule 5), so #359 asked the
owner to confirm the shapes, most of them the proposals of M17's research notes
(`docs/research/spec-2-time-varying-arrivals.md`, `docs/research/spec-2-missing-constructs.md`).

## Decision

Option A of #359, each shape optional with today's behaviour as its default, each drawing
from its component's one stream, with the judge's amendments. The verdict, as given:

### 1. `arrival_rate`
- Pieces are half-open: `start` ≤ t mod `period` < `end`. Touching pieces do not overlap.
- `rate` is a rate quantity only: a plain number is E123 and a time is E140. `$param` is not allowed in this milestone.
- The source draws its first exponential(1) at time 0 and creates no item at time 0, then makes one draw after each creation.
- All rates zero is a warning: the source creates nothing, and the sampler must not loop.
- W201 uses the mean rate Λ(period)/period.

Reason: an item at time 0 would add an arrival and bias the 540-a-day benchmark, and an all-zero table would never return from the inversion.

### 2. `patience`
- It is drawn from the block's stream only when an item joins the waiting line. An item that starts service at once, or passes straight through a `queue`, draws nothing. Patience draws interleave with service draws in event order.
- Only an item waiting for a server unit, or held in a `queue`, reneges. An item in service, suspended, blocked after service, or holding a unit while it waits for a pool unit does not.
- Expiry is an ordinary event. A tie with a service start follows "Simultaneous events".
- A reneged item is left out of `wait.mean` and leaves work in progress, as a discarded item does. A batch reneges as one unit.
- A block with `patience` is a W201 loss point. The benchmark sits at load 1 (λ = μ = 1), so check whether W201 fires on it.

### 3. `assemble`
- `parts` has at least one entry, and `out` is not a valid part name.
- Parts are taken first in, first out per input. The batch lists them in port-name order (code point), then in arrival order.
- The creation time is the smallest creation time among the parts. This deliberately differs from `batch`'s first-to-arrive rule, and spec 2 must say so.
- A refused assembled item waits at the block in order, as at `batch`.
- The block counts 0 for `shortest_queue` and stops W201 propagation.

### 4. `policy`
- Under `periodic`, `order_quantity` must be absent, and `review_period` and `order_up_to` are E123 outside their policies. `order_up_to` is a whole number, at least 1 and above `reorder_point`.
- Reviews run at 0, R, 2R, …, before any other event at that instant (SimPy urgent). Demands do not trigger a review.
- A review orders S − position when position ≤ s, or when position < S if there is no s. No order means no `lead_time` draw.
- `multiples` orders n = ⌊(s − position)/Q⌋ + 1 lots as one order with one draw. It reviews as `continuous` does, or at multiples of an optional `review_period`.
- (R, s, S) and `multiples` each need a deterministic benchmark with a hand-computed answer.

### 5. `speed`
- With `speed` above 0, nothing is suspended. The degraded unit is picked by today's rule, and items may start on it.
- A free full-speed unit is taken first.
- `availability` keeps its definition: degraded time counts as failed.
- Benchmark: up 90 min, degraded 30 min at speed 0.5, giving throughput 0.875 of nominal. This replaces the note's three-state benchmark, which needs two failures on one target, and E125 forbids that.

### 6. `per_unit`, `preventive`
- Failure processes are counters, not tied to physical units. Each failure takes a unit by today's selection rule. Available capacity is max(0, scheduled − failed).
- The time-0 draws go in process order 0 to c−1. With capacity 1, `per_unit` true must give byte-identical results to `per_unit` false.
- `age` is calendar time since the last renewal, and must be above 0 s. A failure happens only if the drawn time is below `age`. Otherwise the draw is dropped, `duration` is drawn at `age`, and the next `time_to_failure` is drawn after it.
- Preventive downtime is always a full stop with preempt-resume; `speed` applies to repair only.
- Benchmark: renewal-reward availability with a non-exponential `time_to_failure`.

### 7. Attributes
- Values and distribution fields are plain numbers; a quantity is E123. E160 and clipping at 0 are unchanged.
- Attributes are set before the item is offered downstream, in code-point name order. Discarded items draw too.
- `cuts` are strictly ascending. A value equal to a cut takes the higher route.
- `priority_attribute` is required with `priority`. A name that no source defines is an error.
- Batches and assembled items count as 0, and `unbatch` restores the parts' attributes.
- Benchmark: a two-class non-preemptive M/M/1 (Cobham), with the classes split by an `attribute` branch to two sinks.

Every addition takes the next free format minor when its PR merges (spec 1 "Versioning");
`arrival_rate` takes 0.8 (#352), the minor the orchestrator's fixed merge queue of 2026-12-04 gives it (M20 took 0.4 and 0.5; M18's #367 and M20's #375 take 0.6 and 0.7).

## Consequences

- Each of #352 to #358 changes spec 1 and spec 2 in its own PR, with a dated line, a
  benchmark with a known answer and a file in `tests/compat/models/`.
- A setting of a newer minor in an older file is E100 (`ithax.model.schema.NEWER_SETTINGS`,
  one row per addition).
- #352 adds W500 (a source whose rates are all zero) and uses E198 for overlapping pieces
  as for overlapping shifts.

## Dependencies added

None.
