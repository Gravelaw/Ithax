"""The ``opening_hours`` block in the model layer (spec 2 "Opening hours"; #823): one block that
names the sources, servers and pools that open at the same hours, added in format 0.23."""

from typing import Any

import pytest

from ithax.model.catalogue import PROCESS_TYPES
from ithax.model.edits import apply_edits
from ithax.model.hours import load_period, load_periods
from ithax.model.loading import load_document

DAY = [{"start": "8 h", "end": "16 h"}]
OPEN = 4


def exponential(mean: str) -> dict[str, str]:
    return {"dist": "exponential", "mean": mean}


def shop(hours: Any = DAY, **more: Any) -> dict[str, Any]:
    """Calls every 30 min and a desk of 10 min, both open from 8 h to 16 h."""
    params = {"targets": ["calls", "desk"], "hours": hours, **more}
    return {
        "format_version": "0.23",
        "meta": {"name": "Shop"},
        "domain": "process",
        "components": [
            {"id": "calls", "type": "source", "params": {"interarrival": exponential("30 min")}},
            {
                "id": "desk",
                "type": "server",
                "params": {"capacity": 1, "service": exponential("10 min")},
            },
            {"id": "done", "type": "sink", "params": {}},
            {"id": "staff", "type": "resource_pool", "params": {"capacity": 1}},
            {"id": "day", "type": "opening_hours", "params": params},
        ],
        "connections": [
            {"from": "calls.out", "to": "desk.in"},
            {"from": "desk.out", "to": "done.in"},
        ],
        "experiments": [{"id": "base", "length": "24 h", "seed": 1}],
        "run": {"target": "local", "fidelity": "standard"},
    }


def params(document: dict[str, Any], index: int) -> dict[str, Any]:
    held: dict[str, Any] = document["components"][index]["params"]
    return held


def found(document: dict[str, Any]) -> list[tuple[str, str]]:
    prefix = f"/components/{OPEN}/params"
    return [
        (issue.code, issue.path.removeprefix(prefix)) for issue in load_document(document).issues
    ]


def test_a_shop_with_opening_hours_loads_without_an_issue() -> None:
    assert found(shop()) == []
    assert found(shop([*DAY, {"start": "17 h", "end": "19 h"}], period="7 d")) == [
        ("W214", "/experiments/0/length")
    ]


def test_a_file_of_an_older_format_does_not_know_the_type() -> None:
    document = shop()
    document["format_version"] = "0.22"
    assert found(document) == [("E100", f"/components/{OPEN}/type")]


def test_each_target_is_a_source_a_server_or_a_pool_that_is_there() -> None:
    assert found(shop(targets=["calls", "exit"])) == [("E124", "/targets/1")]
    [issue] = load_document(shop(targets=["done"])).issues
    assert (issue.code, issue.component) == ("E124", "day")
    assert "a sink; it must name a source, a server or a resource_pool." in issue.message


def test_the_lists_need_an_entry_and_the_keys_are_required() -> None:
    assert found(shop(targets=[])) == [("E123", "/targets")]
    assert found(shop([])) == [("E123", "/hours")]
    document = shop()
    params(document, OPEN).clear()
    assert found(document) == [("E122", "/targets"), ("E122", "/hours")]


@pytest.mark.parametrize(
    ("hours", "issue"),
    [
        ([{"start": "16 h", "end": "8 h"}], ("E123", "/hours/0/end")),
        ([{"start": "8 h", "end": "25 h"}], ("E123", "/hours/0/end")),
        ([*DAY, {"start": "15 h", "end": "18 h"}], ("E198", "/hours/1/start")),
    ],
)
def test_the_hours_lie_in_the_period_and_do_not_overlap(
    hours: list[dict[str, str]], issue: tuple[str, str]
) -> None:
    assert found(shop(hours)) == [issue]


def test_a_block_has_one_schedule_or_opening_hours() -> None:
    document = shop()
    shifts = [{**DAY[0], "capacity": 1}]
    rota = {"id": "rota", "type": "schedule", "params": {"target": "desk", "shifts": shifts}}
    document["components"].append(rota)
    [issue] = load_document(document).issues
    assert (issue.code, issue.path) == ("E125", f"/components/{OPEN + 1}/params/target")
    assert "which the opening hours 'day' already targets" in issue.message
    # The other way round, at the entry of the list.
    document["components"].insert(0, document["components"].pop())
    [issue] = load_document(document).issues
    assert (issue.code, issue.path) == ("E125", f"/components/{OPEN + 1}/params/targets/1")
    assert issue.hint == "Take 'desk' out of the 'targets' of one of the two."


def test_a_block_named_twice_is_e125() -> None:
    [issue] = load_document(shop(targets=["desk", "calls", "desk"])).issues
    assert (issue.code, issue.path) == ("E125", f"/components/{OPEN}/params/targets/2")
    assert issue.message == "The 'targets' of 'day' name 'desk' twice."


def test_a_source_with_an_arrival_rate_has_its_hours_there() -> None:
    document = shop()
    piece = {**DAY[0], "rate": "2 1/h"}
    document["components"][0]["params"] = {"arrival_rate": {"pieces": [piece]}}
    [issue] = load_document(document).issues
    assert (issue.code, issue.path) == ("E123", f"/components/{OPEN}/params/targets/0")
    assert "'arrival_rate'" in issue.message


def test_absences_take_the_opening_hours_as_shifts() -> None:
    document = shop(targets=["staff"])
    params(document, 3)["absenteeism"] = {"probability": 0.1, "shift": "8 h"}
    [issue] = load_document(document).issues
    assert issue.hint == "Remove 'shift', or remove the opening hours 'day'."


def test_the_load_counts_the_hours_that_each_side_is_open() -> None:
    """2 an hour of 10 min each load a third of the desk while both are open, and all of it
    when the calls go on through the night."""
    assert found(shop()) == []
    [issue] = load_document(shop(targets=["desk"])).issues
    assert issue.code == "W201"
    assert "0.3333 (under opening hours 'day')" in issue.message
    assert issue.hint.startswith(
        "Raise the 'capacity' of 'desk', make the opening hours longer, shorten"
    )
    # Not where longer hours bring as many more items, nor where there are none to add.
    both = shop()
    params(both, 0)["interarrival"] = exponential("9 min")
    all_day = shop([{"start": "0 h", "end": "24 h"}], targets=["desk"])
    params(all_day, 0)["interarrival"] = exponential("9 min")
    for document in (both, all_day):
        [issue] = load_document(document).issues
        assert issue.code == "W201"
        assert issue.hint.startswith("Raise the 'capacity' of 'desk', shorten")
    # A source that is open for a third of the day brings a third of the items.
    fast = shop(targets=["calls"])
    params(fast, 0)["interarrival"] = exponential("4 min")
    assert found(fast) == []
    params(fast, 0)["interarrival"] = exponential("3 min")
    assert found(fast) == [("W201", "/components/1")]


def test_a_run_of_part_of_the_day_is_warned_of() -> None:
    document = shop()
    document["experiments"][0]["length"] = "12 h"
    [issue] = load_document(document).issues
    assert "but opening-hours block 'day' repeats every 1 d" in issue.message


def test_edits_follow_the_names_in_the_list() -> None:
    def edited(edit: dict[str, Any]) -> Any:
        outcome = apply_edits(shop(), [edit], PROCESS_TYPES)
        assert outcome.model is not None
        return outcome.model["components"]

    renamed = edited({"edit": "rename_component", "id": "desk", "new_id": "counter"})
    assert renamed[OPEN]["params"]["targets"] == ["calls", "counter"]
    # As for a schedule, a block that is removed is still named, and E124 says so.
    removed = edited({"edit": "remove_component", "id": "desk"})
    assert removed[OPEN - 1]["params"]["targets"] == ["calls", "desk"]


def test_the_load_begins_again_after_whole_periods_of_each_part() -> None:
    """What the warm-up check compares, and what says that a run's rates read by the day."""
    document = shop()
    loaded = load_document(document).model
    assert loaded is not None
    assert load_periods(loaded, {}) == [86_400.0]
    assert load_period(loaded, {}) == 86_400.0
    pieces = [{"start": "0 h", "end": "5 h", "rate": "4 1/h"}]
    rates = {"arrival_rate": {"period": "10 h", "pieces": pieces}}
    document["components"].append({"id": "web", "type": "source", "params": rates})
    document["connections"].append({"from": "web.out", "to": "desk.in"})
    loaded = load_document(document).model
    assert loaded is not None
    assert load_periods(loaded, {}) == [86_400.0, 36_000.0]
    assert load_period(loaded, {}) == 432_000.0  # five days


def test_periods_that_never_begin_again_together_do_not_raise() -> None:
    """The common multiple of long decimals may be more than a float holds (#1141)."""
    document = shop()
    for at in range(40):
        pieces = [{"start": "0 h", "end": "5 h", "rate": "4 1/h"}]
        rates = {"arrival_rate": {"period": f"{10 + at / 7919} h", "pieces": pieces}}
        document["components"].append({"id": f"web{at}", "type": "source", "params": rates})
        document["connections"].append({"from": f"web{at}.out", "to": "desk.in"})
    loaded = load_document(document).model
    assert loaded is not None
    assert load_period(loaded, {}) == 1e300
