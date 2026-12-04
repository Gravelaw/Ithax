"""A failure's ``speed`` in the model layer (spec 2 "Failure"; #356, D11; judge decision
on #359): a number at least 0 and below 1, added in format 0.14, and counted by W201."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]
SPEED = "/components/2/params/speed"


def case() -> dict[str, Any]:
    path = ROOT / "benchmarks" / "failure_speed" / "model.json"
    document = json.loads(path.read_text("utf-8"))
    assert isinstance(document, dict)
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues(document)]


def test_the_benchmark_loads_with_zero_issues() -> None:
    assert issues(case()) == []


def test_speed_in_a_file_of_format_0_13_is_e100() -> None:
    document = case()
    document["format_version"] = "0.13"
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E100", SPEED)
    assert issue.hint == "Set 'format_version' to \"0.14\", or remove 'speed'."


@pytest.mark.parametrize("speed", [1, 1.5, -0.25])
def test_speed_is_at_least_0_and_below_1(speed: float) -> None:
    document = case()
    document["components"][2]["params"]["speed"] = speed
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E123", SPEED)
    assert issue.message.endswith("it must be at least 0 and below 1.")


def test_speed_0_is_a_full_stop() -> None:
    document = case()
    document["components"][2]["params"]["speed"] = 0
    assert issues(document) == []


def loaded(service: str) -> dict[str, Any]:
    """Arrivals every 1 min into a server of unlimited queue serving ``service``."""
    document = case()
    params = document["components"][1]["params"]
    del params["queue_capacity"]
    document["components"][0]["params"]["interarrival"] = {"dist": "constant", "value": "1 min"}
    params["service"] = {"dist": "constant", "value": service}
    return document


def test_w201_counts_a_slowed_unit_at_its_speed() -> None:
    """Up 90 min, slowed 30 min at 0.5: 0.875 of a unit on average (0.75 if it stopped).
    A load of 0.8 is W201 only when the failure stops the unit."""
    document = loaded("0.8 min")
    assert codes(document) == []
    document["components"][2]["params"]["speed"] = 0
    [issue] = issues(document)
    assert issue.code == "W201"
    assert "capacity of 0.75" in issue.message
    document = loaded("0.9 min")
    [issue] = issues(document)
    assert "capacity of 0.875" in issue.message


def test_w201_is_not_judged_for_speed_with_preventive_replacement() -> None:
    document = loaded("0.99 min")
    document["components"][2]["params"]["preventive"] = {
        "age": "60 min",
        "duration": {"dist": "constant", "value": "1 min"},
    }
    assert codes(document) == []
