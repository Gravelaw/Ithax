"""A server's ``learning_rate`` in the model layer (spec 2 "Learning curve"; #781): a number
above 0 and at most 1, added in format 0.19; a server that learns is not judged by W201."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]
RATE = "/components/1/params/learning_rate"


def case() -> dict[str, Any]:
    path = ROOT / "benchmarks" / "learning_curve" / "model.json"
    document = json.loads(path.read_text("utf-8"))
    assert isinstance(document, dict)
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def test_the_setting_in_a_file_of_format_0_18_is_e100() -> None:
    document = case()
    document["format_version"] = "0.18"
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E100", RATE)
    assert issue.hint == "Set 'format_version' to \"0.19\", or remove 'learning_rate'."


@pytest.mark.parametrize("rate", [0, -0.5, 1.01])
def test_the_rate_is_above_0_and_at_most_1(rate: float) -> None:
    document = case()
    document["components"][1]["params"]["learning_rate"] = rate
    [issue] = [issue for issue in issues(document) if issue.severity == "error"]
    assert (issue.code, issue.path) == ("E123", RATE)
    assert issue.message.endswith("it must be above 0 and at most 1.")


def test_a_parameter_s_whole_range_is_checked() -> None:
    document = case()
    document["parameters"] = {"rate": {"type": "number", "value": 0.8, "min": 0, "max": 1}}
    document["components"][1]["params"]["learning_rate"] = {"$param": "rate"}
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E123", RATE)
    document["parameters"]["rate"]["min"] = 0.5
    assert issues(document) == []


def pooled(rate: float) -> dict[str, Any]:
    """The benchmark's server, loaded to exactly its capacity, through a pool of one unit."""
    document = case()
    document["components"][1]["params"] |= {"learning_rate": rate, "pool": "staff"}
    pool = {"id": "staff", "type": "resource_pool", "params": {"capacity": 1}}
    document["components"].append(pool)
    return document


def test_w201_does_not_count_the_load_of_a_server_that_learns() -> None:
    """One arrival per 1000 s of service is a load of 1: W201 at a rate of 1, for the
    server and for its pool, and not below, since the service times fall."""
    document = case()
    assert issues(document) == []
    document["components"][1]["params"]["learning_rate"] = 1
    assert [(issue.code, issue.component) for issue in issues(document)] == [("W201", "till")]
    assert issues(pooled(0.8)) == []
    assert [issue.component for issue in issues(pooled(1))] == ["till", "staff"]


def test_w201_still_counts_what_learning_does_not_cure() -> None:
    """Another server that overloads the pool alone, and a schedule that leaves no unit."""
    document = pooled(0.8)
    others = json.loads(json.dumps(document["components"][:3]))
    for component in others:
        component["id"] += "_2"
    del others[1]["params"]["learning_rate"]
    document["components"] += others
    document["connections"] += [
        {"from": f"{others[0]['id']}.out", "to": f"{others[1]['id']}.in"},
        {"from": f"{others[1]['id']}.out", "to": f"{others[2]['id']}.in"},
    ]
    staff, second = issues(document)
    assert (staff.component, second.component) == ("staff", "till_2")
    # The sum says whose time it left out.
    assert "added up; 'till' counted as 0 for learning)" in staff.message
    assert "learn" not in second.message

    closed = case()
    shifts = [{"start": "0 h", "end": "8 h", "capacity": 0}]
    params = {"target": "till", "shifts": shifts, "period": "8 h"}
    closed["components"].append({"id": "shut", "type": "schedule", "params": params})
    empty, unused = issues(closed)
    assert (empty.code, empty.component) == ("W201", "till")
    assert (unused.code, unused.component) == ("W206", "shut")  # the till's own unit (#803)
    assert "its mean service time (0 s, counted as 0 since it learns)" in empty.message
