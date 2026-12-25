"""What a failure does to the crew on shift, and when it stops the block (spec 2 "Failure";
#809): with ``crew`` ``moves``, the default, the units on shift are the smaller of the
scheduled ones and those that have not failed; with ``stays`` each failed unit is one less;
with ``stop_at_failed`` the block takes no item while that many units are down."""

from typing import Any

import pytest
from conftest import ModelMaker, constant, metrics_of_model

from ithax.model.migration import FORMAT_VERSION

LINE = [("arrivals.out", "press.in"), ("press.out", "exit.in")]


def line(
    capacity: int, crew: int | None, wear: dict[str, Any], *, every: str = "10 s", items: int = 9
) -> list[dict[str, Any]]:
    """Items from time 0, one each ``every``, served 10 s each by ``crew`` of ``capacity``."""
    arrivals = {"interarrival": constant(every), "first_arrival": "0 s", "max_items": items}
    blocks = [
        {"id": "arrivals", "type": "source", "params": arrivals},
        {
            "id": "press",
            "type": "server",
            "params": {"capacity": capacity, "service": constant("10 s")},
        },
        {"id": "wear", "type": "failure", "params": {"target": "press", **wear}},
        {"id": "exit", "type": "sink", "params": {}},
    ]
    if crew is not None:
        shifts = [{"start": "0 h", "end": "24 h", "capacity": crew}]
        blocks.append(
            {"id": "rota", "type": "schedule", "params": {"target": "press", "shifts": shifts}}
        )
    return blocks


def down(up: str, repair: str, **settings: Any) -> dict[str, Any]:
    return {"time_to_failure": constant(up), "time_to_repair": constant(repair), **settings}


def run(make_model: ModelMaker, blocks: list[dict[str, Any]], length: str) -> dict[str, float]:
    return metrics_of_model(make_model(blocks, LINE, length=length, format_version=FORMAT_VERSION))


def test_the_crew_moves_to_a_working_unit(make_model: ModelMaker) -> None:
    """Three units and a crew of one; a unit fails at 25 s for 40 s. The crew goes on: the
    nine items, one each 10 s, never wait. A crew that stays has no unit until 65 s: the item
    in service at 25 s has 5 s left and ends at 70 s, and six more are done by 130 s."""
    moves = run(make_model, line(3, 1, down("25 s", "40 s")), "85 s")
    assert (moves["press.wait.mean"], moves["exit.count"]) == (0.0, 8.0)
    assert (moves["press.utilization"], moves["press.availability"]) == (1.0, 1.0)
    stays = run(make_model, line(3, 1, down("25 s", "40 s", crew="stays")), "85 s")
    assert stays["exit.count"] == 4.0  # at 10, 20, 70 and 80 s
    assert stays["press.utilization"] == 1.0  # of the 45 s it had a unit


def test_the_crew_is_short_once_too_few_units_work(make_model: ModelMaker) -> None:
    """Three units, each failing at 30 s for 20 s, and a crew of two: from 30 to 50 s no unit
    works, so both items in service then wait for their repair."""
    wear = down("30 s", "20 s", per_unit=True)
    metrics = run(make_model, line(3, 2, wear, every="5 s", items=6), "60 s")
    assert metrics["press.availability"] == (60 - 20) / 60
    assert metrics["exit.count"] == 6.0


@pytest.mark.parametrize("crew", ["moves", "stays"])
def test_without_a_shift_the_crew_makes_no_difference(make_model: ModelMaker, crew: str) -> None:
    """Every unit has its person, so the rule gives the results it gave before #809."""
    wear = down("25 s", "40 s", per_unit=True)
    before = run(make_model, line(3, None, wear, every="4 s", items=60), "10 min")
    wear = down("25 s", "40 s", per_unit=True, crew=crew)
    assert run(make_model, line(3, None, wear, every="4 s", items=60), "10 min") == before


def test_a_failure_takes_a_unit_the_crew_does_not_use(make_model: ModelMaker) -> None:
    """After its shift one unit of two still serves an item when the failure comes: the idle
    unit fails, and the item ends on time. With a crew that stays it was suspended."""
    for crew, count in (("moves", 1.0), ("stays", 0.0)):
        blocks = line(2, None, down("15 s", "60 s", crew=crew), items=1)
        blocks[0]["params"]["first_arrival"] = "8 s"
        shifts = [{"start": "0 s", "end": "10 s", "capacity": 2}]
        rota = {"target": "press", "shifts": shifts, "period": "1000 s"}
        blocks.append({"id": "rota", "type": "schedule", "params": rota})
        assert run(make_model, blocks, "30 s")["exit.count"] == count, crew


def test_the_block_stops_at_the_number_of_failed_units(make_model: ModelMaker) -> None:
    """Three units; one fails at 25 s for 40 s, and one failed unit stops the block. The item
    in service at 25 s ends at 30 s on a good unit; those of 30 to 60 s start at 65 s, three
    at once and the fourth at 75 s."""
    wear = down("25 s", "40 s", stop_at_failed=1)
    metrics = run(make_model, line(3, None, wear, items=7), "88 s")
    assert metrics["press.wait.mean"] == pytest.approx((0 + 0 + 0 + 35 + 25 + 15 + 15) / 7)
    assert metrics["press.availability"] == (88 - 40) / 88
    assert metrics["exit.count"] == 7.0


def test_the_block_goes_on_below_the_number(make_model: ModelMaker) -> None:
    """One failed unit of three does not stop a block that stops at two."""
    metrics = run(make_model, line(3, None, down("25 s", "40 s", stop_at_failed=2)), "85 s")
    assert (metrics["press.wait.mean"], metrics["press.availability"]) == (0.0, 1.0)


def test_a_stop_makes_the_block_before_wait(make_model: ModelMaker) -> None:
    """A stopped server with no room to wait refuses items, so a source discards them."""
    blocks = line(3, None, down("25 s", "40 s", stop_at_failed=1), items=7)
    blocks[1]["params"]["queue_capacity"] = 0
    metrics = run(make_model, blocks, "85 s")
    assert metrics["exit.count"] == 3.0  # those of 30, 40, 50 and 60 s are refused


def test_slowed_units_stop_the_block_too(make_model: ModelMaker) -> None:
    """A slowed unit counts as failed for ``availability``, so it counts here (#809). The
    unit of the item in service is not the slowed one, and at the repair waiting items start."""
    wear = down("25 s", "40 s", speed=0.5, stop_at_failed=1)
    metrics = run(make_model, line(3, None, wear, items=7), "85 s")
    assert metrics["press.availability"] == (85 - 40) / 85
    assert metrics["press.wait.mean"] == pytest.approx((35 + 25 + 15 + 15) / 7)


def test_the_crew_takes_units_at_full_speed_first(make_model: ModelMaker) -> None:
    """Three units, a crew of one, one unit slowed from 25 s on: the crew uses the others."""
    moves = run(make_model, line(3, 1, down("25 s", "400 s", speed=0.5)), "95 s")
    assert moves["exit.count"] == 9.0
    stays = run(make_model, line(3, 1, down("25 s", "400 s", speed=0.5, crew="stays")), "95 s")
    assert stays["exit.count"] < 9.0


def test_an_item_waiting_for_a_pool_unit_is_served_during_a_stop(make_model: ModelMaker) -> None:
    """It holds a unit already, so it goes on as after the end of a shift: the pool's one
    unit is free at 10 s, and the item ends at 20 s, while the block is stopped from 5 s."""
    blocks = line(3, None, down("5 s", "100 s", stop_at_failed=1), every="1 s", items=2)
    blocks[1]["params"]["pool"] = "staff"
    blocks.append({"id": "staff", "type": "resource_pool", "params": {"capacity": 1}})
    assert run(make_model, blocks, "30 s")["exit.count"] == 2.0


def test_planned_replacements_stop_the_block_too(make_model: ModelMaker) -> None:
    """A unit is taken down at an age of 20 s for 10 s, twice in 60 s, and the other stops."""
    preventive = {"age": "20 s", "duration": constant("10 s")}
    wear = down("1000 s", "1 s", preventive=preventive, stop_at_failed=1)
    metrics = run(make_model, line(2, None, wear), "60 s")
    assert metrics["press.availability"] == (60 - 20) / 60
