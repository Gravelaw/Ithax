"""How a station and a pool spend their time (spec 2 "How a station spends its time"; #820):
the shares of the time their units work, are blocked, wait for the pool, are down, are off
shift and are idle. Every case is worked by hand, event by event, with constant times."""

import json
from pathlib import Path
from typing import Any

import pytest
from conftest import ModelMaker, constant, metrics_of_model
from test_resource_pool import LINE, pool, server, sink, source

from ithax.model.loading import load_document
from ithax.model.schema import FORMAT_VERSION

ROOT = Path(__file__).resolve().parents[3]


def states(metrics: dict[str, float], component: str) -> dict[str, Any]:
    """The shares that are not 0, by state."""
    start = f"{component}.state."
    return {
        name.removeprefix(start): pytest.approx(value, abs=1e-12)
        for name, value in metrics.items()
        if name.startswith(start) and value != 0
    }


def failure(fails: str, repaired: str, **settings: Any) -> dict[str, Any]:
    params = {
        "target": "till",
        "time_to_failure": constant(fails),
        "time_to_repair": constant(repaired),
        **settings,
    }
    return {"id": "breakdown", "type": "failure", "params": params}


def shift(target: str, start: str, end: str, capacity: int) -> dict[str, Any]:
    shifts = [{"start": start, "end": end, "capacity": capacity}]
    params = {"target": target, "period": "400 s", "shifts": shifts}
    return {"id": f"{target}_shift", "type": "schedule", "params": params}


def test_an_item_that_waits_for_the_pool_holds_a_unit_that_does_not_work(
    make_model: ModelMaker,
) -> None:
    """The till's 2 units over 400 s. One serves throughout; the other holds an item that waits
    for the pool from 60 to 100, 120 to 200, 200 to 300 and 300 to 400 s: 320 s of 800."""
    model = make_model([source(), server(pool="staff"), pool(), sink()], LINE, length="400 s")
    metrics = metrics_of_model(model)
    assert states(metrics, "till") == {"working": 0.5, "waiting": 0.4, "idle": 0.1}
    assert states(metrics, "staff") == {"working": 1.0}


def test_a_unit_down_holds_up_the_pool_unit_its_item_has(make_model: ModelMaker) -> None:
    """Service 100 s from 0; the till is down from 130 to 180 and from 310 to 360 s, each time
    with an item in service that keeps its pool unit."""
    till = server(capacity=1, pool="staff")
    model = make_model(
        [source(), till, pool(), failure("130 s", "50 s"), sink()], LINE, length="400 s"
    )
    metrics = metrics_of_model(model)
    assert states(metrics, "till") == {"working": 0.75, "down": 0.25}
    assert states(metrics, "staff") == {"working": 0.75, "blocked": 0.25}


def test_a_unit_that_finishes_its_item_after_its_shift_works(make_model: ModelMaker) -> None:
    """On shift from 0 to 250 s: the item begun at 200 s is served until 300 s, and the till is
    off shift for the last 100 s."""
    till = server(capacity=1)
    model = make_model(
        [source(), till, shift("till", "0 s", "250 s", 1), sink()], LINE, length="400 s"
    )
    assert states(metrics_of_model(model), "till") == {"working": 0.75, "off_shift": 0.25}


def test_a_breakdown_off_shift_costs_nothing(make_model: ModelMaker) -> None:
    """2 units, 1 on shift all the time, and one always down from 50 s: the crew works on the
    other, so the second unit is off shift, not down (spec 2 "Failure", ``crew``)."""
    model = make_model(
        [
            source(),
            server(capacity=2),
            shift("till", "0 s", "400 s", 1),
            failure("50 s", "10 h"),
            sink(),
        ],
        LINE,
        length="400 s",
    )
    assert states(metrics_of_model(model), "till") == {"working": 0.5, "off_shift": 0.5}


def test_a_station_stopped_by_its_failed_units_is_down(make_model: ModelMaker) -> None:
    """``stop_at_failed`` 1 of 2 units: from 90 s, when a free unit fails, neither takes an
    item; the one in service since 0 s ends at 80 s."""
    model = make_model(
        [
            source(interarrival="300 s"),
            server(capacity=2, service="80 s"),
            failure("90 s", "10 h", stop_at_failed=1),
            sink(),
        ],
        LINE,
        length="400 s",
        format_version=FORMAT_VERSION,
    )
    till = states(metrics_of_model(model), "till")
    assert till == {"working": 80 / 800, "idle": 100 / 800, "down": 620 / 800}


@pytest.mark.parametrize(
    ("crew", "till"),
    [
        ("moves", {"working": 200 / 800, "off_shift": 0.5, "idle": 200 / 800}),
        # The crew stays at its machine, which fails with an item at 1 s.
        ("stays", {"working": 1 / 800, "off_shift": 0.5, "down": 399 / 800}),
    ],
)
def test_a_unit_that_fails_beside_a_shift(
    make_model: ModelMaker, crew: str, till: dict[str, float]
) -> None:
    """2 machines, 1 on shift, one failed from 1 s; an item of 50 s every 100 s. Where the crew
    moves, the failed machine is the spare one and costs nothing."""
    model = make_model(
        [
            source(interarrival="100 s"),
            server(capacity=2, service="50 s"),
            shift("till", "0 s", "400 s", 1),
            failure("1 s", "10 h", crew=crew),
            sink(),
        ],
        LINE,
        length="400 s",
        format_version=FORMAT_VERSION,
    )
    assert states(metrics_of_model(model), "till") == till


def test_a_failed_unit_with_an_item_is_down_after_its_shift(make_model: ModelMaker) -> None:
    """On shift until 100 s; the machine fails with an item at 50 s, is repaired at 300 s and
    fails again at 350 s."""
    model = make_model(
        [
            source(interarrival="1000 s"),
            server(capacity=1, service="200 s"),
            shift("till", "0 s", "100 s", 1),
            failure("50 s", "250 s"),
            sink(),
        ],
        LINE,
        length="400 s",
    )
    till = states(metrics_of_model(model), "till")
    assert till == {"working": 100 / 400, "down": 300 / 400}


def test_an_item_held_after_the_shift_does_not_count_against_the_work_in_it(
    make_model: ModelMaker,
) -> None:
    """The till is on shift for the first 200 s of 400 and fails for 40 s after every 100 s.
    It serves from 0 to 100 and from 140 to 160 s, when the packer, busy until 500 s, refuses
    the item. Of the 160 s that it could work it worked 120 and was blocked for 40; the item
    then stays until the end of the run. Its shares of all the time can't tell that."""
    packer = server(capacity=1, service="500 s", queue_capacity=0) | {"id": "packer"}
    till = server(capacity=1, service="60 s")
    links = [("arrivals.out", "till.in"), ("till.out", "packer.in"), ("packer.out", "exit.in")]
    parts = [source(interarrival="60 s"), till, packer, sink()]
    model = make_model(
        [*parts, shift("till", "0 s", "200 s", 1), failure("100 s", "40 s")], links, length="400 s"
    )
    metrics = metrics_of_model(model)
    assert metrics["till.utilization"] == 1
    assert metrics["till.utilization.working"] == pytest.approx(120 / 160)
    assert states(metrics, "till") == {
        "working": 120 / 400,
        "blocked": 180 / 400,
        "down": 100 / 400,
    }


def test_work_after_the_shift_is_in_no_available_time(make_model: ModelMaker) -> None:
    """On shift for 100 s, busy from 0 to 150 s."""
    parts = [source(interarrival="1000 s"), server(capacity=1, service="150 s"), sink()]
    model = make_model([*parts, shift("till", "0 s", "100 s", 1)], LINE, length="400 s")
    metrics = metrics_of_model(model)
    assert metrics["till.utilization.working"] == metrics["till.utilization"] == 1


@pytest.mark.parametrize("case", ["shared_capacity", "crew_and_breakdowns", "failure_speed"])
def test_the_shares_of_every_station_add_up_to_one(case: str) -> None:
    """With failures, shifts, pools and blocking together."""
    document = json.loads((ROOT / "benchmarks" / case / "model.json").read_text("utf-8"))
    document["experiments"][0]["id"] = "e"
    model = load_document(document).model
    assert model is not None
    metrics = metrics_of_model(model)
    stations = [item.id for item in model.components if item.type in ("server", "resource_pool")]
    assert stations
    for station in stations:
        shares = [value for name, value in metrics.items() if name.startswith(f"{station}.state.")]
        assert len(shares) >= 4 and all(0 <= share <= 1 for share in shares)
        assert sum(shares) == pytest.approx(1, abs=1e-9), station
