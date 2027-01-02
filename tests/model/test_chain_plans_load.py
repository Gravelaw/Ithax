"""Loading a chain with a model that is solved once (spec 5 "Combining engines"; #1159)."""

import copy
from collections.abc import Callable
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.schema import newer_minor


def plan() -> dict[str, Any]:
    return {
        "format_version": "0.23",
        "meta": {"name": "Plan"},
        "domain": "optimization",
        "parameters": {
            "need": {"type": "number", "value": 3},
            "most": {"type": "integer", "value": 9},
            "pause": {"type": "quantity", "value": "5 min"},
        },
        "sets": {"day": ["mon", "tue"]},
        "variables": [
            {"id": "crew", "type": "integer", "lower": 0, "upper": {"$param": "most"}},
            {"id": "open", "type": "binary"},
            {"id": "hours", "type": "continuous", "over": ["day"], "lower": 0},
        ],
        "constraints": [
            {
                "id": "enough",
                "linear": {"crew": 1},
                "op": ">=",
                "rhs": {"$param": "need"},
                "soft": {"penalty": 2},
            }
        ],
        "objective": {"sense": "minimize", "linear": {"crew": 1}},
    }


def chain(start: dict[str, Any], parameter: str = "need", **more: Any) -> dict[str, Any]:
    return {
        "format_version": "0.23",
        "meta": {"name": "Two plans"},
        "domain": "chain",
        "models": [{"id": "first", "model": plan()}, {"id": "second", "model": plan()}],
        "links": [
            {
                "from": {"model": "first", **start},
                "to": {"model": "second", "parameter": parameter},
                **more,
            }
        ],
    }


def found(document: dict[str, Any]) -> list[Issue]:
    return [issue for issue in load_document(document).issues if issue.severity == "error"]


@pytest.mark.parametrize(
    ("start", "parameter", "more"),
    [
        ({"metric": "objective"}, "need", {}),
        ({"variable": "crew"}, "need", {}),
        ({"variable": "crew"}, "most", {}),
        ({"variable": "open"}, "most", {}),
        ({"variable": "hours[mon]"}, "need", {}),
        ({"variable": "hours[mon]"}, "pause", {"unit": "h"}),
        ({"metric": "objective"}, "pause", {"unit": "min"}),
    ],
)
def test_an_answer_fits_a_parameter(
    start: dict[str, str], parameter: str, more: dict[str, str]
) -> None:
    document = chain(start, parameter, **more)
    loaded = load_document(document)
    assert loaded.model is not None, [issue.as_dict() for issue in loaded.issues]
    assert loaded.model.chain is not None
    assert [member.experiment for member in loaded.model.chain.members] == [None, None]
    [link] = loaded.model.chain.links
    assert (link.metric, link.variable) == (start.get("metric"), start.get("variable"))


@pytest.mark.parametrize(
    ("start", "parameter", "code", "path", "said"),
    [
        ({"metric": "objective"}, "most", "E152", "/to/parameter", "which does not fit"),
        ({"variable": "hours[mon]"}, "most", "E152", "/to/parameter", "which does not fit"),
        ({"variable": "crew"}, "pause", "E152", "/to/parameter", "which does not fit"),
        ({"metric": "crew"}, "need", "E422", "/from/metric", "solved once"),
        ({"variable": "objective"}, "need", "E422", "/from/variable", "does not have"),
        ({"variable": "#under enough"}, "need", "E422", "/from/variable", "does not have"),
        ({"variable": "hours"}, "need", "E422", "/from/variable", "for each member of its sets"),
        ({}, "need", "E422", "/from", "neither"),
        ({"metric": "objective", "variable": "crew"}, "need", "E422", "/from", "both"),
    ],
)
def test_what_a_link_cannot_take(
    start: dict[str, str], parameter: str, code: str, path: str, said: str
) -> None:
    [issue] = found(chain(start, parameter))
    assert (issue.code, issue.path) == (code, f"/links/0{path}")
    assert said in issue.message


def test_the_hint_names_one_of_the_values() -> None:
    [issue] = found(chain({"variable": "hours"}))
    assert issue.hint == "Name one of them, such as 'hours[mon]'."


def process(**member: Any) -> dict[str, Any]:
    document = chain({"variable": "crew"})
    document["models"].append(
        {
            "id": "shop",
            **member,
            "model": {
                "format_version": "0.23",
                "meta": {"name": "Shop"},
                "domain": "process",
                "parameters": {},
                "components": [
                    {
                        "id": "in",
                        "type": "source",
                        "params": {"interarrival": {"dist": "constant", "value": "1 min"}},
                    },
                    {"id": "out", "type": "sink", "params": {}},
                ],
                "connections": [{"from": "in.out", "to": "out.in"}],
                "experiments": [{"id": "base", "length": "1 h"}],
            },
        }
    )
    return document


def test_a_model_with_experiments_must_name_one() -> None:
    assert found(process(experiment="base")) == []
    [issue] = found(process())
    assert (issue.code, issue.path) == ("E422", "/models/2")
    assert issue.message == (
        "Member 'shop' names no 'experiment', and its model runs one: it has 'base'."
    )


def test_a_process_model_has_no_decisions() -> None:
    document = process(experiment="base")
    document["links"][0]["from"] = {"model": "shop", "variable": "crew"}
    [issue] = found(document)
    assert (issue.code, issue.path) == ("E422", "/links/0/from/variable")
    assert "not a plan" in issue.message


def changed(change: Callable[[dict[str, Any]], object]) -> dict[str, Any]:
    document = copy.deepcopy(chain({"variable": "crew"}))
    change(document)
    return document


def test_a_plan_names_no_experiment() -> None:
    [issue] = found(changed(lambda c: c["models"][0].update(experiment="base")))
    assert (issue.code, issue.path) == ("E422", "/models/0/experiment")
    assert issue.hint == "Leave 'experiment' out of this member."


def test_a_scenario_of_the_plan_may_not_set_the_parameter_a_link_feeds() -> None:
    scenario = {"id": "busy", "set": {"need": 5}}
    [issue] = found(changed(lambda c: c["models"][1]["model"].update(scenarios=[scenario])))
    assert (issue.code, issue.path) == ("E422", "/links/0/to/parameter")
    # The plan that gives the value may have them: its answer is that of the model as written.
    assert found(changed(lambda c: c["models"][0]["model"].update(scenarios=[scenario]))) == []


def test_what_it_added_is_e100_in_an_older_file() -> None:
    document = changed(lambda c: c.update(format_version="0.22"))
    document["models"][1]["experiment"] = "base"
    assert [(issue.code, issue.path) for issue in found(document)] == [
        ("E100", "/links/0/from/variable"),
        ("E100", "/models/0"),
    ]
    assert newer_minor(document) == "23"


@pytest.mark.parametrize("value", [3, None, [3], ["x"]])
def test_a_chain_s_lists_may_hold_anything_in_an_older_file(value: object) -> None:
    for key in ("models", "links"):
        document = changed(lambda c, key=key: c.update({key: value, "format_version": "0.22"}))  # type: ignore[misc]
        assert {issue.code for issue in found(document)} == {"E100"}
