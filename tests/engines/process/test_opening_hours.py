"""The ``opening_hours`` block (spec 2 "Opening hours"; #823): several blocks open at the same
hours. A server or pool has all its units inside them and none outside, as with a schedule; a
source's interarrival time stands still while it is closed. Times are worked out by hand."""

import math
import random
from fractions import Fraction
from typing import Any

import pytest
from conftest import ContextMaker, ModelMaker, constant, metrics_of_model, recorder

from ithax.engines.process.arrivals import OpenClock
from ithax.engines.process.blocks import BLOCK_TYPES, OpeningHours, Source
from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.streams import generator_for

LINE = [("arrivals.out", "till.in"), ("till.out", "exit.in")]
#: Open from 100 to 200 s and from 250 to 300 s of every 400 s.
SPLIT = [{"start": "100 s", "end": "200 s"}, {"start": "250 s", "end": "300 s"}]


def test_the_type_is_registered_without_metrics() -> None:
    assert BLOCK_TYPES["opening_hours"] is OpeningHours
    assert PROCESS_TYPES["opening_hours"].metrics == ()


def created(make_context: ContextMaker, until: float, **settings: Any) -> list[float]:
    """When a source open from 100 to 200 s and from 250 to 300 s of every 400 s creates."""
    context = make_context(0.0, until)
    block = Source("calls", settings, context, generator_for(7, 0, "calls"))
    hours = OpeningHours(
        "open",
        {
            "targets": ["calls"],
            "period": 400.0,
            "hours": [{"start": 100.0, "end": 200.0}, {"start": 250.0, "end": 300.0}],
        },
        context,
        generator_for(7, 0, "open"),
    )
    sink = recorder(context)
    block.connect("out", sink)
    hours.bind({"calls": block})
    block.start()
    hours.start()
    context.env.run(until=until)
    return sink.times


def every(seconds: float) -> dict[str, Any]:
    return {"dist": "constant", "value": seconds}


def test_an_interarrival_time_stands_still_while_the_source_is_closed(
    make_context: ContextMaker,
) -> None:
    """Open times 0, 40, 80, 120, 160, 200: the fourth is 20 s into the second opening, and the
    fifth 10 s into the next day's first."""
    found = created(make_context, 640.0, interarrival=every(40.0))
    assert found == [100.0, 140.0, 180.0, 270.0, 510.0, 550.0, 590.0]


def test_an_item_due_at_closing_time_comes_at_the_next_opening(make_context: ContextMaker) -> None:
    found = created(make_context, 700.0, interarrival=every(50.0))
    assert found == [100.0, 150.0, 250.0, 500.0, 550.0, 650.0]


def test_first_arrival_counts_from_the_first_opening_and_max_items_ends_it(
    make_context: ContextMaker,
) -> None:
    settings = {"interarrival": every(50.0), "first_arrival": 30.0, "max_items": 4}
    assert created(make_context, 5000.0, **settings) == [130.0, 180.0, 280.0, 530.0]


def test_the_clock_takes_a_time_within_rounding_of_closing_as_closing() -> None:
    clock = OpenClock([(0.0, 1.0)], 10.0)
    for almost in (Fraction(1), Fraction(0.1) * 10, 1 - Fraction(1, 2**52)):
        assert clock.item_at(almost) == (10.0, True)
    assert clock.item_at(1 - Fraction(1, 2**40))[0] < 1.0
    assert clock.item_at(Fraction(0)) == (0.0, True)
    assert clock.item_at(Fraction(1, 2)) == (0.5, False)
    assert clock.item_at(Fraction(10) ** 400) == (math.inf, False)
    split = OpenClock([(8.0, 12.0), (13.0, 17.0)], 24.0)
    assert split.item_at(Fraction(4)) == (13.0, True)
    assert split.item_at(Fraction(12) - Fraction(1, 2**52)) == (37.0, True)


@pytest.mark.parametrize(("every_s", "count"), [(4.8, 6750), (1.2, 27000), (7.2, 4500)])
def test_an_item_due_at_closing_does_not_wait_the_night(
    make_model: ModelMaker, every_s: float, count: int
) -> None:
    """4.8 s is held as a little less, so 6,750 of them fall just short of the 9 h (review)."""
    hours = [{"start": "8 h", "end": "17 h"}]
    params = {"targets": ["arrivals", "till"], "hours": hours}
    components = line(
        {"type": "opening_hours", "params": params}, capacity=1, service=constant("1 s")
    )
    components[0]["params"] = {"interarrival": constant(f"{every_s} s")}
    model = make_model(components, LINE, length="48 h", format_version="0.23")
    metrics = metrics_of_model(model)
    assert metrics["arrivals.created"] == 2 * count
    assert metrics["till.wait.max"] == 0.0


def line(changer: dict[str, Any], **till: Any) -> list[dict[str, Any]]:
    exponential = {"dist": "exponential", "mean": "60 s"}
    return [
        {"id": "arrivals", "type": "source", "params": {"interarrival": exponential}},
        {
            "id": "till",
            "type": "server",
            "params": {"capacity": 2, "service": exponential, **till},
        },
        {"id": "exit", "type": "sink", "params": {}},
        {"id": "staff", "type": "resource_pool", "params": {"capacity": 2}},
        {"id": "open", **changer},
    ]


@pytest.mark.parametrize("target", ["till", "staff"])
def test_a_server_or_a_pool_works_as_under_a_schedule_of_all_its_units(
    make_model: ModelMaker, target: str
) -> None:
    pool = {"pool": "staff"} if target == "staff" else {}
    shifts = [{**span, "capacity": 2} for span in SPLIT]
    schedule = {
        "type": "schedule",
        "params": {"target": target, "period": "400 s", "shifts": shifts},
    }
    hours = {
        "type": "opening_hours",
        "params": {"targets": [target], "period": "400 s", "hours": SPLIT},
    }
    settings = {"length": "40000 s", "format_version": "0.23"}
    expected = metrics_of_model(make_model(line(schedule, **pool), LINE, **settings))
    found = metrics_of_model(make_model(line(hours, **pool), LINE, **settings))
    assert found == expected
    assert found["exit.count"] > 100
    if target == "till":
        assert found["till.scheduled_fraction"] == pytest.approx(150 / 400)


def test_one_block_opens_the_source_the_server_and_the_pool(make_model: ModelMaker) -> None:
    """Items at 100, 150 and 250 s of each 400 s, 30 s of service each: nobody waits, and the
    units are busy 90 of the 150 s that they are there."""
    components = line(
        {
            "type": "opening_hours",
            "params": {"targets": ["arrivals", "till", "staff"], "period": "400 s", "hours": SPLIT},
        },
        pool="staff",
        capacity=1,
        service=constant("30 s"),
    )
    components[0]["params"] = {"interarrival": constant("50 s")}
    components[3]["params"]["capacity"] = 1
    model = make_model(components, LINE, length="4000 s", format_version="0.23")
    metrics = metrics_of_model(model)
    assert metrics["arrivals.created"] == 30.0
    assert metrics["till.wait.mean"] == 0.0
    assert metrics["till.utilization"] == pytest.approx(0.6)
    assert metrics["staff.utilization"] == pytest.approx(0.6)


@pytest.mark.parametrize("hours_first", [True, False])
@pytest.mark.parametrize("period", ["400 s", "0.7 s"])
def test_the_units_are_there_when_the_source_opens_with_them(
    make_model: ModelMaker, hours_first: bool, period: str
) -> None:
    """A telephone line, where nobody waits: an item that comes as both open is served, wherever
    the block stands in the file and however many periods have passed."""
    scale = 1.0 if period == "400 s" else 0.7 / 400
    hours = [{"start": f"{100 * scale} s", "end": f"{200 * scale} s"}]
    params = {"targets": ["arrivals", "till"], "period": period, "hours": hours}
    components = line(
        {"type": "opening_hours", "params": params},
        capacity=1,
        queue_capacity=0,
        service=constant(f"{10 * scale} s"),
    )
    components[0]["params"] = {"interarrival": constant(f"{50 * scale} s")}
    if hours_first:
        components.insert(0, components.pop())
    length = f"{400 * scale * 500} s"
    metrics = metrics_of_model(make_model(components, LINE, length=length, format_version="0.23"))
    assert metrics["arrivals.created"] >= 1000.0
    assert metrics["arrivals.discarded"] == 0.0


def discarded(make_model: ModelMaker, start: float, end: float, period: float) -> list[float]:
    """What a source makes and loses in 30 periods, where nobody waits and seven items are due
    in each opening, the first as it opens."""
    hours = [{"start": f"{start} s", "end": f"{end} s"}]
    params = {"targets": ["arrivals", "till"], "period": f"{period} s", "hours": hours}
    components = line(
        {"type": "opening_hours", "params": params},
        capacity=50,
        queue_capacity=0,
        service=constant("1 s"),
    )
    components[0]["params"] = {"interarrival": constant(f"{(end - start) / 7} s")}
    length = f"{30 * period} s"
    metrics = metrics_of_model(make_model(components, LINE, length=length, format_version="0.23"))
    return [metrics["arrivals.created"], metrics["arrivals.discarded"]]


def test_an_opening_at_a_fraction_of_a_second_turns_nobody_away(make_model: ModelMaker) -> None:
    """The source reached some openings one float before the server did (#1117)."""
    assert discarded(make_model, 32551.2, 52551.6, 86400.0) == [210.0, 0.0]
    draw = random.Random(1117)
    for _ in range(60):
        start = draw.randrange(1, 400_000) / 10
        end = start + draw.randrange(1_000, 400_000) / 10
        assert discarded(make_model, start, end, 86400.0)[1] == 0.0, (start, end)
        period = 86400 + draw.randrange(1, 100) / 10
        assert discarded(make_model, start, end, period)[1] == 0.0, (start, end, period)


@pytest.mark.parametrize("kind", ["schedule", "opening_hours"])
@pytest.mark.parametrize(
    ("hours", "first", "every_s", "served"),
    [
        ([(0.0, 9470.7), (47203.9, 70000.0)], 403.9, 1800.0, 19),
        ([(24931.7, 62370.9)], 270.9, 300.0, 124),
    ],
)
def test_a_change_of_units_keeps_its_place_among_what_is_due_with_it(
    make_model: ModelMaker,
    kind: str,
    hours: list[tuple[float, float]],
    first: float,
    every_s: float,
    served: int,
) -> None:
    """The server opens (then closes) as an item comes, and waited for that time longer than the
    item did, so it goes first, as in whole seconds (review of #1121)."""
    spans: list[dict[str, Any]] = [{"start": f"{a} s", "end": f"{b} s"} for a, b in hours]
    params: dict[str, Any] = {"targets": ["till"], "hours": spans}
    if kind == "schedule":
        shifts = [{**span, "capacity": 1} for span in spans]
        params = {"target": "till", "period": "86400 s", "shifts": shifts}
    components = line(
        {"type": kind, "params": params}, capacity=1, queue_capacity=0, service=constant("1 s")
    )
    components[0]["params"] = {
        "interarrival": constant(f"{every_s} s"),
        "first_arrival": f"{first} s",
    }
    model = make_model(components, LINE, length="86400 s", format_version="0.23")
    assert metrics_of_model(model)["exit.count"] == served


def test_an_infinite_draw_ends_the_source(make_model: ModelMaker) -> None:
    """An exponential time of mean 1.7e308 s is often beyond the floats: no more items, as
    without opening hours."""
    params = {"targets": ["arrivals", "till"], "period": "400 s", "hours": SPLIT}
    components = line({"type": "opening_hours", "params": params})
    components[0]["params"] = {"interarrival": {"dist": "exponential", "mean": "1.7e308 s"}}
    for seed in range(8):
        model = make_model(components, LINE, length="400 s", format_version="0.23", seed=seed)
        assert metrics_of_model(model)["arrivals.created"] == 1.0
