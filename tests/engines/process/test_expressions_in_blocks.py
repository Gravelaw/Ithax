"""Expressions on an item in the process blocks (spec 2 "Item expressions"; #1168), with
constant times worked out by hand."""

import math
from typing import Any

import pytest
from conftest import ModelMaker, constant, metrics_of_model

from ithax.engines.adapter import RunIssue
from ithax.engines.process.item_expressions import multiplied
from ithax.engines.process.translate import engine_input
from ithax.model.model import Model


def every(value: Any) -> dict[str, Any]:
    return {"dist": "constant", "value": value}


def source(ident: str, **attributes: float) -> dict[str, Any]:
    params = {
        "interarrival": every("10 min"),
        "attributes": {name: every(value) for name, value in attributes.items()},
    }
    return {"id": ident, "type": "source", "params": params}


def block(ident: str, kind: str, **params: Any) -> dict[str, Any]:
    return {"id": ident, "type": kind, "params": params}


def built(
    make_model: ModelMaker, blocks: list[dict[str, Any]], links: list[tuple[str, str]], **more: Any
) -> Model:
    return make_model(blocks, links, length="100 h", format_version="0.23", **more)


def test_a_time_follows_the_item(make_model: ModelMaker) -> None:
    """1 min a piece times (3 x 4) / 6: 2 min; then a delay of 1 min times 3."""
    model = built(
        make_model,
        [
            source("in", width=3, length=4),
            block("area", "assign", set={"area": "width * length", "half": "area / $pieces"}),
            block("saw", "server", capacity=1, service=constant("1 min"), service_factor="half"),
            block("walk", "delay", time=constant("1 min"), time_factor="width"),
            block("exit", "sink"),
        ],
        [
            ("in.out", "area.in"),
            ("area.out", "saw.in"),
            ("saw.out", "walk.in"),
            ("walk.out", "exit.in"),
        ],
        parameters={"pieces": {"type": "integer", "value": 6}},
    )
    metrics = metrics_of_model(model)
    assert metrics["exit.cycle_time.mean"] == pytest.approx(300.0)
    assert metrics["saw.utilization"] == pytest.approx(0.2, abs=0.01)


def test_an_item_takes_the_first_route_whose_condition_holds(make_model: ModelMaker) -> None:
    model = built(
        make_model,
        [
            source("small", size=1),
            source("large", size=5),
            source("rush", size=5, urgent=1),
            block(
                "split",
                "branch",
                routes=["a", "b", "c"],
                rule="condition",
                conditions={"a": "size > 2 and urgent == 1", "b": "size > 2 or size < 0"},
            ),
            block("first", "sink"),
            block("second", "sink"),
            block("third", "delay", time=constant("1 min")),
            block("exit", "sink"),
        ],
        [
            ("small.out", "split.in"),
            ("large.out", "split.in"),
            ("rush.out", "split.in"),
            ("split.a", "first.in"),
            ("split.b", "second.in"),
            ("split.c", "third.in"),
            ("third.out", "exit.in"),
        ],
    )
    metrics = metrics_of_model(model)
    assert metrics["first.count"] == metrics["second.count"] > 0
    assert metrics["exit.cycle_time.mean"] == 60.0
    assert metrics["model.wip.end"] < 4


def test_each_item_of_a_batch_is_given_its_own(make_model: ModelMaker) -> None:
    """Two items of 1 and 3 go as one: the batch takes the first's double, 2 min, and after it
    each takes its own, 2 and 6 min."""
    model = built(
        make_model,
        [
            source("one", size=1),
            source("three", size=3),
            block("pair", "batch", size=2),
            block("double", "assign", set={"size": "2 * size"}),
            block("together", "delay", time=constant("1 min"), time_factor="size"),
            block("apart", "unbatch"),
            block("alone", "delay", time=constant("1 min"), time_factor="size"),
            block("exit", "sink"),
        ],
        [
            ("one.out", "pair.in"),
            ("three.out", "pair.in"),
            ("pair.out", "double.in"),
            ("double.out", "together.in"),
            ("together.out", "apart.in"),
            ("apart.out", "alone.in"),
            ("alone.out", "exit.in"),
        ],
    )
    metrics = metrics_of_model(model)
    assert metrics["exit.cycle_time.mean"] == pytest.approx((240.0 + 480.0) / 2, abs=3.0)
    assert metrics["exit.cycle_time.max"] == 480.0


@pytest.mark.parametrize(
    ("factor", "why"),
    [
        ("1 / size", "1 / 0 is not a finite number"),
        ("size - 1", "its value is -1, and no time is below 0"),
    ],
)
def test_an_item_without_an_answer_stops_the_run(
    make_model: ModelMaker, factor: str, why: str
) -> None:
    model = built(
        make_model,
        [
            source("in", size=0),
            block("saw", "server", capacity=1, service=constant("1 min"), service_factor=factor),
            block("exit", "sink"),
        ],
        [("in.out", "saw.in"), ("saw.out", "exit.in")],
    )
    with pytest.raises(RunIssue) as stopped:
        metrics_of_model(model)
    issue = stopped.value.issue
    assert (issue.code, issue.component) == ("E503", "saw")
    assert issue.path == "/components/1/params/service_factor"
    assert f"'{factor}', has no answer for an item: {why}." in issue.message


def test_a_scenario_changes_the_parameters_of_an_expression(make_model: ModelMaker) -> None:
    model = built(
        make_model,
        [
            source("in"),
            block("walk", "delay", time=constant("1 min"), time_factor="$pace"),
            block("exit", "sink"),
        ],
        [("in.out", "walk.in"), ("walk.out", "exit.in")],
        parameters={"pace": {"type": "number", "value": 2}},
    )
    experiment = model.experiments[0].id
    [scenario] = engine_input(model, experiment)["scenarios"]
    factor = scenario["components"][1]["settings"]["time_factor"]
    assert factor == {"text": "$pace", "parameters": {"pace": 2.0}}


@pytest.mark.parametrize(
    ("time", "factor", "product"), [(math.inf, 0.0, 0.0), (math.inf, 2.0, math.inf), (3, 2, 6)]
)
def test_a_factor_of_0_gives_no_time(time: float, factor: float, product: float) -> None:
    assert multiplied(time, factor) == product
