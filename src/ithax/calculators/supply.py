"""Inventory calculators answered by stockpyl: the reorder point and quantity, lot sizing, and
safety stock across a tree of stages (spec 5 "Inventory"; `docs/research/m24-calculators.md`;
#630).

stockpyl is imported only where it runs, in the child process of ``ithax.calculators.bounded``:
its (r, Q) loop has no bound of its own, and the tree's work grows with the longest time through
it. Its docstrings hold escapes that Python warns of when it compiles them, and nothing else.
"""

from __future__ import annotations

import importlib
import math
import warnings
from collections.abc import Mapping, Sequence
from typing import Any

from ithax.calculators.answers import NO_ANSWER, Answer, Column, Table, Value
from ithax.calculators.bounded import CALCULATOR_LIMITS
from ithax.calculators.calculator import Calculator, Citation
from ithax.calculators.fields import Field, Group, Name, Number, Problems, Rows
from ithax.calculators.inventory import BOOK, BOOK_URL, COST, RATE
from ithax.model.issues import quoted

__all__ = ["LOT_SIZING", "REORDER_POINT", "SERVICE_TIMES"]

_MOST_PERIODS = 200
_MOST_STAGES = 50

#: The least share of cycles that end short for (r, Q): stockpyl takes the normal quantile of 1
#: minus it, which keeps too few of the digits of a smaller one.
_LEAST_SHORT = 1e-9


def _stockpyl(module: str) -> Any:  # noqa: ANN401 - stockpyl has no types
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return importlib.import_module(f"stockpyl.{module}")


def _reorder_point(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    holding, short, fixed = (
        values[name] for name in ("holding_cost", "shortage_cost", "fixed_cost")
    )
    mean, spread = values["demand_mean"], values["demand_sd"]
    lead = values["lead_time"]
    # stockpyl stops at a step of 1e-6 items, whatever the size of the order. Counted in this
    # unit, the larger of the economic order quantity and the lead time's deviation, Q is about 1
    # and that is a millionth of it.
    unit = math.hypot(math.sqrt(2 * fixed * mean / holding), spread * math.sqrt(lead))
    if unit * holding / (short * mean) < _LEAST_SHORT:
        message = "An item short costs so much that hardly any cycle may end short."
        hint = "Lower the cost of an item short, or use the safety stock calculator."
        problems.add(("inputs", "shortage_cost"), message, hint, NO_ANSWER)
        return None
    # The mean demand of the lead time only moves r. With a short lead time of the same deviation
    # it stays about 1 too, and r keeps the digits that a large mean would take from it.
    brief = min(lead, unit / mean)
    # It starts from the economic order quantity. One of 1e-4 units, where the order is smaller,
    # keeps the first share's digits and moves Q by a part in 10**8.
    fixed = max(fixed, 1e-8 * unit * unit * holding / (2 * mean))
    scaled = (holding * unit, short * unit, fixed, mean / unit)
    deviation = spread / unit * math.sqrt(lead / brief)
    found = _stockpyl("rq").r_q_eil_approximation(*scaled, deviation, brief)
    point, quantity, cost = (float(number) for number in found)
    point, quantity = (point - mean / unit * brief) * unit + mean * lead, quantity * unit
    return Answer(
        (
            Value("reorder_point", "Reorder point (r)", point),
            Value("quantity", "Order quantity (Q)", quantity),
            Value("cost", "Expected cost per period", cost),
            Value("method", "Method", "an approximation, by the expected inventory level", None),
        )
    )


REORDER_POINT = Calculator(
    kind="reorder_point",
    title="Reorder point and quantity (r, Q)",
    summary=(
        "When to order and how much, for stock that is watched all the time: an order of Q goes "
        "out when the stock falls to r. The demand is normal, the lead time fixed, and what is "
        "short waits. An approximation that is good when shortages are rare."
    ),
    domain="inventory",
    fields=(
        Field("holding_cost", "Holding cost", COST, "To hold one item for one period."),
        Field("shortage_cost", "Cost of an item short", COST),
        Field("fixed_cost", "Cost of placing an order", COST),
        Field("demand_mean", "Mean demand per period", RATE),
        Field("demand_sd", "Standard deviation of demand per period", RATE),
        Field("lead_time", "Lead time, in periods", Number(1e-9, 1e6)),
    ),
    citation=Citation(
        formula=f"{BOOK}, equations 5.16 to 5.18 and algorithm 5.1; solved by stockpyl",
        example="Example 5.2: r 213.97, Q 318.59, cost 95.45",
        url=BOOK_URL,
    ),
    example={
        "holding_cost": 0.225,
        "shortage_cost": 7.5,
        "fixed_cost": 8,
        "demand_mean": 1300,
        "demand_sd": 150,
        "lead_time": 1 / 12,
    },
    compute=_reorder_point,
    limits=CALCULATOR_LIMITS,
)


def _lot_sizing(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    demand = [float(number) for number in values["demand"]]
    orders, cost, _, _ = _stockpyl("wagner_whitin").wagner_whitin(
        len(demand), values["holding_cost"], values["fixed_cost"], demand
    )
    # An order covers the periods up to the next one: its sizes and stocks are sums of their
    # demands, so that nothing is left over by rounding.
    starts = [at for at, order in enumerate(orders[1:]) if order > 0]
    rows = []
    for at, need in enumerate(demand):
        until = min((start for start in starts if start > at), default=len(demand))
        order = math.fsum(demand[at:until]) if at in starts else 0.0
        rows.append((at + 1, need, order, math.fsum(demand[at + 1 : until]) if starts else 0.0))
    columns = (
        Column("period", "Period"),
        Column("demand", "Demand"),
        Column("order", "Order"),
        Column("stock", "Stock at the end"),
    )
    return Answer(
        (
            Value("cost", "Ordering and holding cost in all", float(cost)),
            Value("orders", "Orders", sum(row[2] > 0 for row in rows)),
        ),
        (Table("plan", "Plan", columns, tuple(rows)),),
    )


LOT_SIZING = Calculator(
    kind="lot_sizing",
    title="Lot sizing (Wagner-Whitin)",
    summary=(
        "In which periods to order, and how much, when the demand of each period is known: one "
        "order can cover several periods, and what it brings early is held. The plan costs the "
        "least of all."
    ),
    domain="inventory",
    fields=(
        Field("fixed_cost", "Cost of placing an order", COST, "However much is ordered."),
        Field("holding_cost", "Holding cost", COST, "To hold one item for one period."),
        Field("demand", "Demand of each period", Rows(Number(0, 1e9), _MOST_PERIODS)),
    ),
    citation=Citation(
        formula=f"{BOOK}, equation 3.39 and algorithm 3.1; solved by stockpyl",
        example="Example 3.9: order 210 in period 1 and 150 in period 3, cost 1380",
        url=BOOK_URL,
    ),
    example={"fixed_cost": 500, "holding_cost": 2, "demand": [90, 120, 80, 70]},
    compute=_lot_sizing,
    rows="periods",
    limits=CALCULATOR_LIMITS,
)


def _links(
    stages: Sequence[Mapping[str, Any]], links: Sequence[Mapping[str, Any]], problems: Problems
) -> list[tuple[int, int]] | None:
    """The links as pairs of places in ``stages``, or ``None`` with an issue when a name is
    used twice or names nothing, or the links do not join the stages into one tree."""
    places: dict[str, int] = {}
    for at, stage in enumerate(stages):
        if stage["id"] in places:
            message = f"The name {quoted(stage['id'])} is used twice."
            problems.add(("inputs", "stages", at, "id"), message, "Give each a name of its own.")
        places.setdefault(stage["id"], at)
    joined = list(range(len(stages)))  # the stages joined so far, each by its group's least
    pairs = []
    for at, link in enumerate(links):
        ends = []
        for end in ("from", "to"):
            place = places.get(link[end])
            if place is None:
                message = f"{quoted(link[end])} is not one of the stages."
                problems.add(("inputs", "links", at, end), message, "Add it, or correct the name.")
            else:
                ends.append(place)
        if len(ends) == 2:
            one, other = joined[ends[0]], joined[ends[1]]
            if one == other:
                message = "This link closes a loop: its two stages are joined already."
                hint = "Leave one link of the loop out; the method needs a tree."
                problems.add(("inputs", "links", at), message, hint)
            joined = [one if group == other else group for group in joined]
            pairs.append((ends[0], ends[1]))
    if not problems.issues and len(set(joined)) > 1:
        apart = quoted(
            stages[next(at for at, group in enumerate(joined) if group != joined[0])]["id"]
        )
        message = f"The stage {apart} is not joined to {quoted(stages[0]['id'])}."
        problems.add(("inputs", "links"), message, "Link every stage, or leave it out.")
    return None if problems.issues else pairs


def _service_times(values: Mapping[str, Any], problems: Problems) -> Answer | None:
    stages, factor = values["stages"], values["safety_factor"]
    pairs = _links(stages, values["links"] or [], problems)
    if pairs is None:
        return None
    suppliers = {one for one, _ in pairs}
    for at, stage in enumerate(stages):
        if at not in suppliers and stage["demand_sd"] is None:
            message = f"{quoted(stage['id'])} supplies no other stage, so it needs a 'demand_sd'."
            hint = "Give the standard deviation of its customers' demand per period."
            problems.add(("inputs", "stages", at, "demand_sd"), message, hint)
        elif stage["service_time"] is not None and stage["demand_sd"] is None:
            message = f"{quoted(stage['id'])} has a 'service_time' for customers of its own."
            hint = "Give their 'demand_sd' too, or leave 'service_time' out."
            problems.add(("inputs", "stages", at, "demand_sd"), message, hint)
    if problems.issues:
        return None
    network = _stockpyl("supply_chain_network").SupplyChainNetwork()
    node = _stockpyl("supply_chain_node").SupplyChainNode
    source = _stockpyl("demand_source").DemandSource
    widest = max(stage["demand_sd"] or 0.0 for stage in stages) or 1.0  # it squares each
    for at, stage in enumerate(stages):
        own: dict[str, Any] = {}
        if stage["demand_sd"] is not None:
            own["demand_source"] = source(
                type="N", mean=0, standard_deviation=stage["demand_sd"] / widest
            )
            own["external_outbound_cst"] = stage["service_time"] or 0
        network.add_node(
            node(
                at,
                processing_time=stage["processing_time"],
                external_inbound_cst=stage["supply_time"],
                local_holding_cost=stage["holding_cost"],
                demand_bound_constant=factor,
                **own,
            )
        )
    network.add_edges_from_list(pairs)
    quoted_times, _ = _stockpyl("gsm_tree").optimize_committed_service_times(network)
    return _held(stages, pairs, factor, [int(quoted_times[at]) for at in range(len(stages))])


def _held(
    stages: Sequence[Mapping[str, Any]],
    pairs: Sequence[tuple[int, int]],
    factor: float,
    times: Sequence[int],
) -> Answer:
    """The stock each stage holds with the service ``times`` it quotes: the factor, times the
    deviation of the demand it meets, times √(SI + T - S), with
    SI the longest time quoted to it (section 6.3)."""
    spreads = [stage["demand_sd"] or 0.0 for stage in stages]
    for at in _downstream_first(len(stages), pairs):
        spreads[at] = math.hypot(spreads[at], *(spreads[to] for one, to in pairs if one == at))
    rows, cost = [], 0.0
    for at, stage in enumerate(stages):
        waits = max([stage["supply_time"], *(times[one] for one, to in pairs if to == at)])
        covered = waits + stage["processing_time"] - times[at]
        stock = factor * spreads[at] * math.sqrt(covered)
        cost += stock * stage["holding_cost"]
        rows.append((stage["id"], times[at], covered, stock, stock * stage["holding_cost"]))
    columns = (
        Column("stage", "Stage", None),
        Column("service_time", "Service time it quotes"),
        Column("covered", "Periods its stock covers"),
        Column("safety_stock", "Safety stock"),
        Column("cost", "Holding cost per period"),
    )
    return Answer(
        (Value("cost", "Holding cost of all safety stock per period", cost),),
        (Table("stages", "Stages", columns, tuple(rows)),),
    )


def _downstream_first(count: int, pairs: Sequence[tuple[int, int]]) -> list[int]:
    """The stages of a tree in an order in which each comes after those it supplies."""
    left = {at: sum(one == at for one, _ in pairs) for at in range(count)}
    order: list[int] = []
    ready = [at for at in left if left[at] == 0]
    while ready:  # bound: each stage enters once, when all it supplies have
        at = ready.pop()
        order.append(at)
        for one, to in pairs:
            if to == at:
                left[one] -= 1
                if left[one] == 0:
                    ready.append(one)
    return order


_PERIODS = Number(0, 100, whole=True)

SERVICE_TIMES = Calculator(
    kind="service_times",
    title="Safety stock in a supply chain (guaranteed service)",
    summary=(
        "At which stages of a supply chain to hold safety stock, and how much, at the least "
        "holding cost. Each stage quotes the next a time within which it always delivers, and "
        "holds stock for the time it cannot cover by that. The stages form a tree."
    ),
    domain="inventory",
    fields=(
        Field(
            "stages",
            "Stages",
            Rows(
                Group(
                    (
                        Field("id", "Name", Name()),
                        Field("processing_time", "Processing time, in periods", _PERIODS),
                        Field("holding_cost", "Holding cost", COST, "Per item and period."),
                        Field(
                            "supply_time",
                            "Time its outside supplier quotes, in periods",
                            _PERIODS,
                            required=False,
                            default=0,
                        ),
                        Field(
                            "demand_sd",
                            "Standard deviation of its customers' demand per period",
                            Number(0, 1e12),
                            "For a stage that serves customers.",
                            required=False,
                        ),
                        Field(
                            "service_time",
                            "Longest time its customers wait, in periods",
                            _PERIODS,
                            "For a stage that serves customers: 0 when left out.",
                            required=False,
                        ),
                    )
                ),
                _MOST_STAGES,
            ),
        ),
        Field(
            "links",
            "Links",
            Rows(
                Group((Field("from", "Supplier", Name()), Field("to", "Customer", Name()))),
                _MOST_STAGES,
                fewest=0,
            ),
            "Which stage supplies which.",
            required=False,
        ),
        Field(
            "safety_factor",
            "Safety factor (z)",
            Number(0, 10, above_minimum=True),
            "Standard deviations of demand the stock covers: 1.645 for 95%.",
        ),
    ),
    citation=Citation(
        formula=(
            f"{BOOK}, section 6.3; Graves and Willems (2000), Optimizing Strategic Safety Stock "
            "Placement in Supply Chains, M&SOM 2(1); solved by stockpyl"
        ),
        example="Example 6.5: service times 0, 0, 0 and 1, cost 8.2779",
        url=BOOK_URL,
    ),
    example={
        "stages": [
            {"id": "1", "processing_time": 2, "holding_cost": 1, "supply_time": 1},
            {"id": "3", "processing_time": 1, "holding_cost": 2},
            {"id": "2", "processing_time": 1, "holding_cost": 3, "demand_sd": 1},
            {
                "id": "4",
                "processing_time": 1,
                "holding_cost": 3,
                "demand_sd": 1,
                "service_time": 1,
            },
        ],
        "links": [{"from": "1", "to": "3"}, {"from": "3", "to": "2"}, {"from": "3", "to": "4"}],
        "safety_factor": 1,
    },
    compute=_service_times,
    limits=CALCULATOR_LIMITS,
)
