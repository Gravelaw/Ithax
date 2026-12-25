"""The inventory calculators (spec 5 "Benchmarks", domain inventory; #630): the published examples,
and each answer worked out another way, without stockpyl: from the cost it minimises, from the
equations it solves, or by trying every plan."""

import itertools
import math
from typing import Any

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from scipy.stats import norm

from ithax.calculators import CALCULATORS, Answer
from properties.profiles import examples


def answered(kind: str, inputs: dict[str, Any]) -> tuple[dict[str, Any], Answer]:
    done = CALCULATORS[kind].calculate_here(inputs)
    assert done.answer is not None, done.issues
    return {item.name: item.value for item in done.answer.values}, done.answer


def problems(kind: str, inputs: dict[str, Any]) -> list[tuple[str, str]]:
    done = CALCULATORS[kind].calculate_here(inputs)
    assert done.answer is None
    return [(issue.code, issue.path) for issue in done.issues]


@pytest.mark.benchmark
@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("order_quantity", {"quantity": 304.05, "cost": 68.41}),
        ("newsvendor", {"order_up_to": 56.60, "cost": 2.00}),
        ("reorder_point", {"reorder_point": 213.97, "quantity": 318.59, "cost": 95.45}),
        ("lot_sizing", {"cost": 1380, "orders": 2}),
    ],
)
def test_the_books_examples(kind: str, expected: dict[str, float]) -> None:
    values, _ = answered(kind, dict(CALCULATORS[kind].example))
    assert {name: round(values[name], 2) for name in expected} == expected


@pytest.mark.benchmark
def test_the_books_plan_and_service_times() -> None:
    _, answer = answered("lot_sizing", dict(CALCULATORS["lot_sizing"].example))
    assert [row[2] for row in answer.tables[0].rows] == [210, 0, 150, 0]
    values, answer = answered("service_times", dict(CALCULATORS["service_times"].example))
    assert values["cost"] == pytest.approx(8.2779, abs=5e-5)
    assert {row[0]: row[1] for row in answer.tables[0].rows} == {"1": 0, "3": 0, "2": 0, "4": 1}


@pytest.mark.benchmark
def test_the_lectures_reorder_point() -> None:
    """The lecture rounds z to 1.65 and prints 986; z = 1.6449 gives 986.09."""
    values, _ = answered("safety_stock", dict(CALCULATORS["safety_stock"].example))
    assert values["reorder_point"] == pytest.approx(986, abs=1)
    assert values["safety_stock"] == pytest.approx(norm.ppf(0.95) * 80 * math.sqrt(2), rel=1e-12)


SOME = st.floats(0.01, 1000)


@given(fixed=SOME, holding=SOME, demand=SOME)
def test_no_other_order_quantity_costs_less(fixed: float, holding: float, demand: float) -> None:
    inputs = {"fixed_cost": fixed, "holding_cost": holding, "demand": demand}
    values, _ = answered("order_quantity", inputs)

    def cost(quantity: float) -> float:
        return fixed * demand / quantity + holding * quantity / 2

    assert values["cost"] == pytest.approx(cost(values["quantity"]), rel=1e-12)
    assert values["cost"] <= min(cost(values["quantity"] * share) for share in (0.99, 1.01))


@given(over=SOME, short=SOME, sd=SOME)
def test_no_other_newsvendor_stock_costs_less(over: float, short: float, sd: float) -> None:
    mean = 10 * sd
    inputs = {"holding_cost": over, "shortage_cost": short, "demand_mean": mean, "demand_sd": sd}
    values, _ = answered("newsvendor", inputs)

    def cost(stock: float) -> float:
        z = (stock - mean) / sd
        left_over = sd * (norm.pdf(z) + z * norm.cdf(z))
        return float(over * left_over + short * (left_over - z * sd))

    best = values["order_up_to"]
    assert values["cost"] == pytest.approx(cost(best), rel=1e-9)
    assert values["cost"] <= min(cost(best - 0.05 * sd), cost(best + 0.05 * sd))


@settings(max_examples=examples(60))
@given(
    holding=st.floats(0.1, 2),
    shortage=st.floats(20, 100),
    fixed=st.floats(1, 50),
    sd=st.floats(10, 200),
    lead=st.floats(0.05, 0.5),
)
def test_the_reorder_point_and_quantity_solve_the_books_equations(
    holding: float, shortage: float, fixed: float, sd: float, lead: float
) -> None:
    inputs = {"holding_cost": holding, "shortage_cost": shortage, "fixed_cost": fixed}
    inputs |= {"demand_mean": 1000, "demand_sd": sd, "lead_time": lead}
    values, _ = answered("reorder_point", inputs)
    point, quantity = values["reorder_point"], values["quantity"]
    z = (point - 1000 * lead) / (sd * math.sqrt(lead))
    missing = sd * math.sqrt(lead) * (norm.pdf(z) - z * norm.sf(z))
    assert norm.sf(z) == pytest.approx(quantity * holding / (shortage * 1000), rel=1e-3)
    assert quantity == pytest.approx(
        math.sqrt(2 * 1000 * (fixed + shortage * missing) / holding), rel=1e-3
    )


def solved(inputs: dict[str, float]) -> tuple[float, float] | None:
    """Q and the cost by the book's iteration, with the quantile of the small share itself;
    ``None`` when every cycle may end short or it does not settle."""
    holding, short, fixed, mean, sd, lead = inputs.values()
    spread, quantity = sd * math.sqrt(lead), math.sqrt(2 * fixed * mean / holding)
    for _ in range(3000):
        share = quantity * holding / (short * mean)
        if share >= 1:
            return None
        z = norm.isf(share)
        missing = spread * (norm.pdf(z) - z * norm.sf(z))
        last, quantity = quantity, math.sqrt(2 * mean * (fixed + short * missing) / holding)
        if abs(quantity - last) <= 1e-12 * quantity:
            cost = holding * (z * spread + quantity / 2)
            return quantity, cost + mean * (fixed + short * missing) / quantity
    return None


def powers(least: float, most: float) -> st.SearchStrategy[float]:
    return st.floats(math.log10(least), math.log10(most)).map(lambda power: float(10**power))


COSTS = powers(1e-8, 1e11)


@settings(max_examples=examples(300), deadline=None)
@example([1.31, 1.34e8, 1.9e-8, 1.35e8, 1.8e-9, 2.5])
@example([1e-4, 1e12, 8, 1e6, 150, 1 / 12])
@example([8269.06, 72420.4, 1.59e-7, 14871714.9, 9.8539, 3.4909])
@given(st.tuples(*[COSTS] * 5, powers(1e-8, 1e5)).map(list))
def test_a_reorder_point_is_right_or_not_given_whatever_the_inputs(numbers: list[float]) -> None:
    """Found in review: digits lost for a rare shortage gave a wrong answer, or none in 20 s."""
    names = ["holding_cost", "shortage_cost", "fixed_cost", "demand_mean", "demand_sd", "lead_time"]
    inputs = dict(zip(names, numbers, strict=True))
    done, right = CALCULATORS["reorder_point"].calculate_here(inputs), solved(inputs)
    if done.answer is None:
        assert [issue.code for issue in done.issues] == ["E413"]
    elif right is not None:
        values = {item.name: item.value for item in done.answer.values}
        assert values["quantity"] == pytest.approx(right[0], rel=1e-3)
        assert values["cost"] == pytest.approx(right[1], rel=1e-3)


def test_an_order_that_costs_next_to_nothing_has_a_reorder_point() -> None:
    inputs = {"holding_cost": 1, "shortage_cost": 1e10, "fixed_cost": 1e-9}
    inputs |= {"demand_mean": 1e5, "demand_sd": 1e6, "lead_time": 1}
    values, _ = answered("reorder_point", inputs)
    assert values["reorder_point"] == pytest.approx(6_286_143, rel=1e-5)
    assert values["quantity"] == pytest.approx(308_270, rel=1e-5)
    assert values["cost"] == pytest.approx(6_494_413, rel=1e-5)


def test_a_large_steady_demand_has_a_reorder_point() -> None:
    inputs = {"holding_cost": 8269.06, "shortage_cost": 72420.4, "fixed_cost": 1.59e-7}
    inputs |= {"demand_mean": 14871714.9, "demand_sd": 9.8539, "lead_time": 3.4909}
    values, _ = answered("reorder_point", inputs)
    assert values["quantity"] == pytest.approx(6.494, abs=1e-3)


def test_a_tiny_deviation_still_has_its_stock() -> None:
    stage = {"id": "s", "processing_time": 1, "holding_cost": 1, "demand_sd": 1e-170}
    inputs = {"stages": [{**stage, "supply_time": 0, "service_time": 0}], "safety_factor": 1}
    values, _ = answered("service_times", inputs)
    assert values["cost"] == pytest.approx(1e-170, abs=0)
    first = {"id": "a", "processing_time": 2, "holding_cost": 1, "supply_time": 0}
    last = {**stage, "id": "b", "holding_cost": 3, "supply_time": 0, "service_time": 1}
    inputs |= {"stages": [first, last], "links": [{"from": "a", "to": "b"}]}
    values, _ = answered("service_times", inputs)
    assert values["cost"] == pytest.approx(math.sqrt(2) * 1e-170, abs=0)


def test_a_newsvendor_never_says_to_order_less_than_nothing() -> None:
    inputs = {"holding_cost": 10, "shortage_cost": 1, "demand_mean": 5, "demand_sd": 10}
    assert problems("newsvendor", inputs) == [("E412", "/inputs/demand_sd")]


@pytest.mark.parametrize("unit", [1e-6, 1e-3, 1e4])
def test_counting_in_another_unit_changes_no_reorder_point(unit: float) -> None:
    """The same stock in items and in thousands or millionths: r and Q scale, the cost stays."""
    example = CALCULATORS["reorder_point"].example
    scaled = dict(example)
    for name in ("holding_cost", "shortage_cost"):
        scaled[name] = example[name] / unit
    for name in ("demand_mean", "demand_sd"):
        scaled[name] = example[name] * unit
    items, _ = answered("reorder_point", dict(example))
    values, _ = answered("reorder_point", scaled)
    assert values["reorder_point"] == pytest.approx(items["reorder_point"] * unit, rel=1e-6)
    assert values["quantity"] == pytest.approx(items["quantity"] * unit, rel=1e-6)
    assert values["cost"] == pytest.approx(items["cost"], rel=1e-6)


def test_a_bound_is_said_as_it_is() -> None:
    inputs = {**CALCULATORS["safety_stock"].example, "service_level": 1}
    done = CALCULATORS["safety_stock"].calculate_here(inputs)
    assert "from 0.5 to 0.999999999." in done.issues[0].message


def test_a_plan_of_fractions_leaves_no_rounding_behind() -> None:
    inputs = {**CALCULATORS["lot_sizing"].example, "demand": [0.1, 0.2, 0.3]}
    _, answer = answered("lot_sizing", inputs)
    assert [row[3] for row in answer.tables[0].rows] == [0.5, 0.3, 0.0]


def test_a_reorder_point_the_method_does_not_give_is_e413() -> None:
    """An order so large that Q h exceeds p λ: no share of cycles may end short."""
    inputs = {**CALCULATORS["reorder_point"].example, "fixed_cost": 1e9}
    assert problems("reorder_point", inputs) == [("E413", "/inputs")]


@settings(max_examples=examples(60))
@given(
    demand=st.lists(st.integers(0, 50), min_size=1, max_size=7),
    fixed=st.integers(1, 200),
    holding=st.integers(1, 5),
)
def test_no_other_plan_costs_less(demand: list[int], fixed: int, holding: int) -> None:
    inputs = {"fixed_cost": fixed, "holding_cost": holding, "demand": demand}
    values, answer = answered("lot_sizing", inputs)
    needed = [at for at, need in enumerate(demand) if need]
    costs = [0.0] if not needed else []
    for count in range(1, len(needed) + 1):
        for starts in itertools.combinations(range(len(demand)), count):
            if needed and starts[0] <= needed[0]:
                held = sum((at - max(s for s in starts if s <= at)) * demand[at] for at in needed)
                costs.append(fixed * count + holding * held)
    assert values["cost"] == pytest.approx(min(costs), rel=1e-12)
    (table,) = answer.tables
    ordered = [float(str(row[2])) for row in table.rows]
    stock = [float(str(row[3])) for row in table.rows]
    assert sum(order > 0 for order in ordered) * fixed + holding * sum(stock) == values["cost"]
    assert sum(ordered) == sum(demand)


def trees(count: int) -> st.SearchStrategy[list[tuple[int, int]]]:
    """Trees of ``count`` stages, each link either way."""
    links = [
        st.tuples(st.integers(0, at - 1), st.just(at), st.booleans()) for at in range(1, count)
    ]
    return st.tuples(*links).map(
        lambda found: [(b, a) if turned else (a, b) for a, b, turned in found]
    )


@settings(max_examples=examples(60), deadline=None)
@given(data=st.data())
def test_no_other_service_times_cost_less(data: st.DataObject) -> None:
    count = data.draw(st.integers(1, 4))
    pairs = data.draw(trees(count))
    small = st.integers(0, 2)
    stages = []
    for at in range(count):
        stage: dict[str, Any] = {"id": f"s{at}", "processing_time": data.draw(small)}
        stage |= {"holding_cost": data.draw(st.integers(1, 5)), "supply_time": data.draw(small)}
        if all(one != at for one, _ in pairs):
            stage |= {"demand_sd": data.draw(st.integers(1, 3)), "service_time": data.draw(small)}
        stages.append(stage)
    links = [{"from": f"s{one}", "to": f"s{to}"} for one, to in pairs]
    values, answer = answered(
        "service_times", {"stages": stages, "links": links, "safety_factor": 2}
    )
    variance = [float(stage.get("demand_sd", 0)) ** 2 for stage in stages]
    for _ in range(count):  # as many passes as the longest chain is long
        variance = [
            float(stage.get("demand_sd", 0)) ** 2
            + sum(variance[to] for one, to in pairs if one == at)
            for at, stage in enumerate(stages)
        ]

    def cost(times: tuple[int, ...]) -> float:
        total = 0.0
        for at, stage in enumerate(stages):
            waits = max([stage["supply_time"], *(times[one] for one, to in pairs if to == at)])
            covered = waits + stage["processing_time"] - times[at]
            if covered < 0 or times[at] > stage.get("service_time", 99):
                return math.inf
            total += 2 * stage["holding_cost"] * math.sqrt(variance[at] * covered)
        return total

    least = min(cost(times) for times in itertools.product(range(2 * count + 3), repeat=count))
    assert values["cost"] == pytest.approx(least, rel=1e-9, abs=1e-9)
    quoted = tuple(int(str(row[1])) for row in answer.tables[0].rows)
    assert cost(quoted) == pytest.approx(least, rel=1e-9, abs=1e-9)


def stage(name: str, **own: Any) -> dict[str, Any]:
    return {"id": name, "processing_time": 1, "holding_cost": 1, "demand_sd": 1, **own}


@pytest.mark.parametrize(
    ("stages", "links", "path"),
    [
        ([stage("a"), stage("a")], [], "/inputs/stages/1/id"),
        ([stage("a")], [("a", "b")], "/inputs/links/0/to"),
        ([stage("a")], [("a", "a")], "/inputs/links/0"),
        ([stage("a"), stage("b")], [("a", "b"), ("b", "a")], "/inputs/links/1"),
        ([stage("a"), stage("b")], [], "/inputs/links"),
        (
            [stage("a"), stage("b", demand_sd=0) | {}],
            [("b", "a"), ("x", "a")],
            "/inputs/links/1/from",
        ),
    ],
)
def test_stages_that_are_not_one_tree_are_refused(
    stages: list[dict[str, Any]], links: list[tuple[str, str]], path: str
) -> None:
    named = [{"from": one, "to": to} for one, to in links]
    inputs = {"stages": stages, "links": named, "safety_factor": 1}
    assert problems("service_times", inputs)[0] == ("E412", path)


def test_a_service_time_without_customers_is_refused() -> None:
    first = {"id": "a", "processing_time": 1, "holding_cost": 1, "service_time": 0}
    links = [{"from": "a", "to": "b"}]
    inputs = {"stages": [first, stage("b")], "links": links, "safety_factor": 1}
    assert problems("service_times", inputs) == [("E412", "/inputs/stages/0/demand_sd")]


def test_a_last_stage_needs_its_customers_demand() -> None:
    last = stage("a")
    del last["demand_sd"]
    inputs = {"stages": [last], "safety_factor": 1}
    assert problems("service_times", inputs) == [("E412", "/inputs/stages/0/demand_sd")]
