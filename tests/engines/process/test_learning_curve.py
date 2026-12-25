"""A server's learning curve (spec 2 "Learning curve"; #781; spec 5 "People in models" (a)).

With ``learning_rate`` the n-th service the server starts in the replication takes its
drawn time times n^b, b = log2(learning rate): Crawford's unit form. The count runs from the
start of the replication, warm-up included, over every unit of the server. Without the
setting, and with a rate of 1, results are what they were.
"""

import math
from itertools import pairwise
from typing import Any

import pytest
from conftest import ContextMaker, ModelMaker, constant, line, metrics_of_model, recorder

from ithax.engines.process.blocks import Context, Item, Server
from ithax.engines.process.replication import run_replication
from ithax.engines.process.translate import engine_input
from ithax.model.migration import FORMAT_VERSION
from ithax.model.streams import generator_for

#: Spec 5 "Benchmarks", "Learning curve, 80%" (ICEAA learning-curve table), first unit 1000.
TABLE = {
    1: 1000,
    2: 800,
    3: 702,
    4: 640,
    5: 596,
    10: 477,
    50: 284,
    100: 227,
    500: 135,
    1000: 108,
}


def completions(
    context: Context, count: int, service: dict[str, Any] | None = None, **settings: Any
) -> list[float]:
    """When each of ``count`` items, all there at 0 s, leaves a server."""
    params = {
        "capacity": 1,
        "service": service or {"dist": "constant", "value": 1000.0},
        **settings,
    }
    block = Server("till", params, context, generator_for(7, 0, "till"))
    out = recorder(context)
    block.connect("out", out)
    for _ in range(count):
        block.receive(Item(created=0.0, arrived=0.0))
    context.env.run(until=context.window.end)
    return out.times


@pytest.mark.benchmark
def test_the_unit_times_are_the_published_table(make_context: ContextMaker) -> None:
    times = completions(make_context(0.0, 1e6), 1000, learning_rate=0.8)
    units = [later - before for before, later in pairwise([0.0, *times])]
    assert len(units) == 1000
    assert {unit: round(units[unit - 1]) for unit in TABLE} == TABLE
    exact = [1000.0 * unit ** math.log2(0.8) for unit in range(1, 1001)]
    assert units == pytest.approx(exact, rel=1e-9)


def test_the_units_of_a_server_learn_together(make_context: ContextMaker) -> None:
    """Capacity 2, rate 0.5: services 1 to 4 take 1000, 500, 1000/3 and 250 s. The first
    two start at 0 s, the third at 500 s, when the second ends, the fourth at 2500/3 s."""
    times = completions(make_context(0.0, 1e4), 4, capacity=2, learning_rate=0.5)
    assert times == pytest.approx([500.0, 2500 / 3, 1000.0, 2500 / 3 + 250.0])


def test_the_count_includes_the_warm_up(make_model: ModelMaker) -> None:
    """Items every 1000 s with a warm-up of 1,500 s: those that leave after it are the
    third and fourth services, 1000/3 and 250 s at a rate of 0.5 (the second leaves at 1500 s,
    in the observed period, after 500 s)."""
    components, connections = line(constant("1000 s"), constant("1000 s"))
    components[1]["params"]["learning_rate"] = 0.5
    model = make_model(
        components, connections, length="4000 s", warmup="1500 s", format_version=FORMAT_VERSION
    )
    metrics = metrics_of_model(model)
    assert metrics["exit.count"] == 3
    assert metrics["exit.cycle_time.mean"] == pytest.approx((500 + 1000 / 3 + 250) / 3)


def test_a_failure_s_interruption_is_not_a_new_unit(make_model: ModelMaker) -> None:
    """Two items 1000 s apart at a rate of 0.5: a stop of 100 s inside the first service
    delays it, and the next service is still the second, 500 s."""
    components, connections = line(constant("1000 s"), constant("900 s"))
    components[0]["params"]["max_items"] = 2
    components[1]["params"]["learning_rate"] = 0.5
    components.append(
        {
            "id": "wear",
            "type": "failure",
            "params": {
                "target": "till",
                "time_to_failure": constant("300 s"),
                "time_to_repair": constant("50 s"),
            },
        }
    )
    model = make_model(components, connections, length="1300 s", format_version=FORMAT_VERSION)
    # Stops at [300, 350) and [650, 700): 900 s of work ends at 1000 s. The second starts at
    # 1000 s, is stopped over [1000, 1050) and needs 450 s: not done by the end, 1300 s.
    assert metrics_of_model(model)["exit.count"] == 1
    longer = make_model(components, connections, length="1650 s", format_version=FORMAT_VERSION)
    # Its 450 s: [1050, 1350), a stop to 1400 s, then 150 s, so it leaves at 1550 s.
    assert metrics_of_model(longer)["exit.cycle_time.mean"] == (1000 + 550) / 2


def test_each_replication_starts_from_the_first_unit(make_model: ModelMaker) -> None:
    components, connections = line(constant("1000 s"), constant("1000 s"))
    components[1]["params"]["learning_rate"] = 0.8
    model = make_model(components, connections, length="9000 s", format_version=FORMAT_VERSION)
    document = engine_input(model, "e")
    first, second = (run_replication(document, 0, number, lambda: False) for number in (0, 1))
    assert first is not None and second is not None
    assert [row[1] for row in first.rows] == [row[1] for row in second.rows]


@pytest.mark.parametrize("rate", [1, 1.0])
def test_a_rate_of_1_gives_the_results_without_the_setting(
    make_model: ModelMaker, rate: float
) -> None:
    exponential = {"dist": "exponential", "mean": "50 s"}
    components, connections = line({"dist": "exponential", "mean": "60 s"}, exponential)
    before = metrics_of_model(make_model(components, connections, length="100 h"))
    components[1]["params"]["learning_rate"] = rate
    model = make_model(components, connections, length="100 h", format_version=FORMAT_VERSION)
    assert metrics_of_model(model) == before


def test_a_service_without_end_stays_so_at_the_smallest_rate(make_context: ContextMaker) -> None:
    """2^-1074 to the power of the units' count falls to 0, and 0 times infinity is no time."""
    forever = {"dist": "constant", "value": math.inf}
    context = make_context(0.0, 1e4)
    assert completions(context, 5, forever, capacity=5, learning_rate=5e-324) == []
    quick = completions(make_context(0.0, 1e4), 5, learning_rate=5e-324)
    assert quick == pytest.approx([1000.0] * 5)
