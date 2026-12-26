"""A server's and a queue's ``wait_target`` and a sink's ``time_target`` (spec 2 "Percentiles";
#819): times above 0, added in format 0.23, each with a metric that only it gives."""

import json
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document

ROOT = Path(__file__).resolve().parents[2]


def case() -> dict[str, Any]:
    path = ROOT / "benchmarks" / "overloaded_day" / "model.json"
    document = json.loads(path.read_text("utf-8"))
    assert isinstance(document, dict)
    return document


def errors(document: dict[str, Any]) -> list[Issue]:
    return [issue for issue in load_document(document).issues if issue.severity == "error"]


def test_the_settings_in_a_file_of_format_0_22_are_e100() -> None:
    document = case()
    document["format_version"] = "0.22"
    assert [(issue.code, issue.path) for issue in errors(document)] == [
        ("E100", "/components/1/params/wait_target"),
        ("E100", "/components/2/params/time_target"),
    ]


@pytest.mark.parametrize("target", ["0 s", "-1 min"])
def test_a_target_is_above_0(target: str) -> None:
    document = case()
    document["components"][1]["params"]["wait_target"] = target
    [issue] = errors(document)
    assert (issue.code, issue.path) == ("E123", "/components/1/params/wait_target")


def test_a_goal_names_the_share_only_where_there_is_a_target() -> None:
    document = case()
    document["constraints"] = [
        {"id": "seen", "metric": "desk.wait.within_target", "op": ">=", "value": 0.95}
    ]
    assert errors(document) == []
    del document["components"][1]["params"]["wait_target"]
    [issue] = errors(document)
    assert (issue.code, issue.path) == ("E174", "/constraints/0/metric")
