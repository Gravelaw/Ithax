"""``patience`` on a server or a queue in the model layer (spec 2 "Reneging"; #353, D11;
judge decision on #359): format 0.6 adds it, so an older file holding it is E100; a block
with ``patience`` is a loss point, so W201 neither fires on it nor propagates past it."""

import json
from pathlib import Path
from typing import Any

from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]


def reneging() -> dict[str, Any]:
    text = (ROOT / "benchmarks" / "mm1_reneging" / "model.json").read_text(encoding="utf-8")
    document = json.loads(text)
    assert isinstance(document, dict)
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document).issues)


def test_the_benchmark_at_load_1_loads_without_w201() -> None:
    assert issues(reneging()) == []


def test_without_patience_the_same_server_is_w201() -> None:
    document = reneging()
    del document["components"][1]["params"]["patience"]
    assert [issue.code for issue in issues(document)] == ["W201"]


def test_patience_in_a_file_of_format_0_10_is_e100() -> None:
    document = reneging()
    document["format_version"] = "0.10"
    [issue] = issues(document)
    assert (issue.code, issue.path) == ("E100", "/components/1/params/patience")
    assert issue.hint == "Set 'format_version' to \"0.11\", or remove 'patience'."


def test_a_queue_takes_patience_too() -> None:
    document = reneging()
    document["components"].insert(
        1,
        {
            "id": "line",
            "type": "queue",
            "params": {"capacity": 5, "patience": {"dist": "constant", "value": "1 min"}},
        },
    )
    document["connections"] = [
        {"from": "arrivals.out", "to": "line.in"},
        {"from": "line.out", "to": "server.in"},
        {"from": "server.out", "to": "exit.in"},
    ]
    assert issues(document) == []
    document["format_version"] = "0.10"
    assert [(issue.code, issue.path) for issue in issues(document)] == [
        ("E100", "/components/1/params/patience"),
        ("E100", "/components/2/params/patience"),
    ]


def constant(value: str) -> dict[str, str]:
    return {"dist": "constant", "value": value}


def pooled(patience: bool) -> dict[str, Any]:
    """Review of PR #386: a two-unit pool shared by two capacity-one servers, ``busy`` (an
    item every 1 s, service 10 s) and ``calm`` (every 10 s, service 1 s)."""
    busy: dict[str, Any] = {"capacity": 1, "service": constant("10 s"), "pool": "staff"}
    if patience:
        busy["patience"] = constant("1 s")
    document = reneging()
    document["components"] = [
        {"id": "a", "type": "source", "params": {"interarrival": constant("1 s")}},
        {"id": "b", "type": "source", "params": {"interarrival": constant("10 s")}},
        {"id": "busy", "type": "server", "params": busy},
        {
            "id": "calm",
            "type": "server",
            "params": {"capacity": 1, "service": constant("1 s"), "pool": "staff"},
        },
        {"id": "staff", "type": "resource_pool", "params": {"capacity": 2}},
        {"id": "exit", "type": "sink", "params": {}},
    ]
    document["connections"] = [
        {"from": "a.out", "to": "busy.in"},
        {"from": "b.out", "to": "calm.in"},
        {"from": "busy.out", "to": "exit.in"},
        {"from": "calm.out", "to": "exit.in"},
    ]
    return document


def test_a_pool_with_a_patient_server_is_not_judged() -> None:
    """Items that renege never ask for a pool unit, so the pool's demand is unknown: no
    W201 for the pool, as for the server itself."""
    assert [(issue.code, issue.component) for issue in issues(pooled(True))] == []
    assert ("W201", "staff") in [(issue.code, issue.component) for issue in issues(pooled(False))]
