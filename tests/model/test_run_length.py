"""W214 (#823): an experiment whose results do not cover whole repeats of a schedule or of an
arrival rate, so that some hours of the day count more than others."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.domains.process import DOMAIN
from ithax.model.loading import load_document
from ithax.model.units import Dimension, parse_quantity

FIXTURE = Path(__file__).parent / "fixtures" / "issues" / "W214_a_day_shift_in_40_hours.json"
CALLS, ROTA = 0, 3


def desk(length: str = "40 h", warmup: str = "4 h") -> dict[str, Any]:
    document: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    document["experiments"][0].update(length=length, warmup=warmup)
    return document


def rota(document: dict[str, Any], *shifts: tuple[str, str, int], **others: Any) -> dict[str, Any]:
    document["components"][ROTA]["params"] |= {
        "shifts": [{"start": start, "end": end, "capacity": units} for start, end, units in shifts],
        **others,
    }
    return document


def rates(*pieces: tuple[str, str, str], **others: Any) -> dict[str, Any]:
    table = [{"start": start, "end": end, "rate": rate} for start, end, rate in pieces]
    return {"arrival_rate": {"pieces": table, **others}}


def rated(document: dict[str, Any], *pieces: tuple[str, str, str], **others: Any) -> dict[str, Any]:
    """The desk without a rota, and with arrivals that change over the day."""
    del document["components"][ROTA]
    document["components"][CALLS]["params"] = rates(*pieces, **others)
    return document


def warned(document: dict[str, Any]) -> list[tuple[str, str]]:
    """The path and the hint of each W214."""
    result = load_document(document)
    assert result.model is not None, [issue.message for issue in result.issues]
    return [(issue.path, issue.hint) for issue in result.issues if issue.code == "W214"]


def to(length: str, experiment: int = 0) -> list[tuple[str, str]]:
    return [
        (
            f"/experiments/{experiment}/length",
            f"Set 'length' to {length}, so that the results cover every hour of it equally often.",
        )
    ]


def test_it_names_what_repeats_and_the_length_that_covers_it() -> None:
    [issue] = load_document(desk()).issues
    assert (issue.code, issue.path) == ("W214", "/experiments/0/length")
    assert issue.message == (
        "The 'length' of experiment 'base' gives results over 36 h after its 'warmup', but "
        "schedule 'rota' repeats every 1 d: some of its hours count more often than others."
    )
    assert issue.hint == to("52 h")[0][1]
    assert warned(desk("52 h")) == []


@pytest.mark.parametrize(
    ("length", "warmup"), [("24 h", "0 s"), ("7 d", "0 s"), ("210 h", "18 h"), ("30.5 h", "6.5 h")]
)
def test_whole_days_are_silent_wherever_they_start(length: str, warmup: str) -> None:
    assert warned(desk(length, warmup)) == []


@pytest.mark.parametrize(
    ("length", "warmup"), [("22 h", "0 s"), ("22 h", "6 h"), ("46 h", "2 h"), ("30 h", "4 h")]
)
def test_leaving_out_hours_in_which_all_is_closed_is_silent(length: str, warmup: str) -> None:
    """The run starts or ends within the night, when nobody works and nobody calls."""
    document = desk(length, warmup)
    pieces = ("6 h", "9 h", "8 1/h"), ("9 h", "21 h", "4 1/h")
    document["components"][CALLS]["params"] = rates(*pieces)
    assert warned(document) == []
    # Calls that go on through the night wait for the morning, so the nights count too.
    document["components"][CALLS]["params"] = rates(
        *pieces, ("0 h", "5 h", "1 1/h"), ("22 h", "24 h", "1 1/h")
    )
    assert len(warned(document)) == 1
    assert len(warned(desk(length, warmup))) == 1
    # And nor is the model closed with a second source that never stops.
    document["components"][CALLS]["params"] = rates(*pieces)
    always = {"interarrival": {"dist": "constant", "value": "1 h"}}
    document["components"].append({"id": "mail", "type": "source", "params": always})
    document["connections"].append({"from": "mail.out", "to": "desk.in"})
    assert len(warned(document)) == 1
    document["components"][-1]["params"] = rates(("0 h", "24 h", "1 1/h"))
    assert len(warned(document)) == 1


@pytest.mark.parametrize(
    ("length", "warmup", "needed"),
    [
        ("14 h", "0 s", "1 d"),  # the morning shift, and never the afternoon's
        ("46 h", "16 h", "64 h"),  # two hours short of the first afternoon
        ("38 h", "0 s", "2 d"),  # two mornings and one afternoon
        ("5 h", "0 s", "1 d"),  # nobody at work
    ],
)
def test_a_part_of_the_day_left_out_is_warned_of(length: str, warmup: str, needed: str) -> None:
    assert warned(desk(length, warmup)) == to(needed)


def test_a_rota_that_never_changes_is_silent() -> None:
    assert warned(rota(desk(), ("0 h", "24 h", 2))) == []
    assert warned(rota(desk(), ("0 h", "9 h", 2), ("9 h", "24 h", 2))) == []


def test_the_period_is_the_schedules_own() -> None:
    week = rota(desk("24 h", "0 s"), ("8 h", "16 h", 2), ("32 h", "40 h", 2), period="7 d")
    assert warned(week) == to("7 d")


def test_arrivals_that_change_over_the_day_count_too() -> None:
    pieces = (("0 h", "8 h", "1 1/h"), ("8 h", "20 h", "4 1/h"))
    [issue] = load_document(rated(desk("8 h", "0 s"), *pieces)).issues
    assert "but the 'arrival_rate' of 'calls' repeats every 1 d:" in issue.message
    assert "'warmup'" not in issue.message
    assert issue.hint == to("1 d")[0][1]
    assert warned(rated(desk("20 h", "0 s"), *pieces)) == []
    assert warned(rated(desk("8 h", "0 s"), ("0 h", "8 h", "4 1/h"))) == []
    assert warned(rated(desk("8 h", "0 s"), ("0 h", "24 h", "4 1/h"))) == []


def test_two_repeats_are_covered_together_where_a_year_can_hold_both() -> None:
    pieces = (("0 h", "1 h", "4 1/h"), ("1 h", "10 h", "1 1/h"))
    both = desk("24 h", "0 s")
    shifts = both["components"][ROTA]
    both = rated(both, *pieces, period="10 h")
    both["components"].append(shifts)
    assert warned(both) == to("5 d")
    both["components"][CALLS]["params"]["arrival_rate"]["period"] = "10.0001 h"
    assert [hint for _, hint in warned(both)] == [
        "Set 'length' to 108001.08 s to cover whole repeats of it; no length of up to a year does "
        "so for everything in the model that repeats."
    ]


@pytest.mark.parametrize(("length", "warmup"), [("24.001 h", "0.001 h"), ("86400.1 s", "0.1 s")])
def test_a_day_is_whole_though_a_float_rounds_its_ends(length: str, warmup: str) -> None:
    assert warned(desk(length, warmup)) == []


@pytest.mark.parametrize(
    ("length", "warmup", "period"),
    [("1e308 s", "0 s", "9.5e307 s"), ("1.7e308 s", "1e308 s", "9e307 s")],
)
def test_a_length_beyond_the_floats_is_not_given(length: str, warmup: str, period: str) -> None:
    document = rota(desk(length, warmup), ("0 s", "8e307 s", 2), period=period)
    assert [hint for _, hint in warned(document)] == [
        "Give a 'length' that covers whole repeats of it."
    ]


def test_each_experiment_is_checked_with_its_own_scenarios() -> None:
    document = desk("24 h", "0 s")
    document["parameters"] = {"repeat": {"type": "quantity", "value": "24 h"}}
    document["components"][ROTA]["params"]["period"] = {"$param": "repeat"}
    longer = {"id": "longer", "set": {"repeat": "36 h"}}
    document["experiments"].append(
        {"id": "other", "length": "48 h", "scenarios": [{"id": "now", "set": {}}, longer]}
    )
    [issue] = load_document(document).issues
    assert issue.path == "/experiments/1/length"
    assert "over 2 d in scenario 'longer', but schedule 'rota' repeats every 36 h" in issue.message


def test_a_value_that_is_wrong_leaves_the_word_to_its_error() -> None:
    for wrong in (
        rota(desk(), ("6 h", "30 h", 2)),
        rota(desk(), ("6 h", "14 h", 2), period="0 h"),
        rota(desk(), ("6 h", "14 h", 2), period={"$param": "none"}),
        desk("40 h", "50 h"),
    ):
        assert "W214" not in [issue.code for issue in load_document(wrong).issues]


def test_a_new_project_runs_for_a_whole_day() -> None:
    [experiment] = DOMAIN.new_model["experiments"]
    assert parse_quantity(experiment["length"], Dimension.TIME).magnitude == 86_400
    assert warned(desk(experiment["length"], experiment["warmup"])) == []
