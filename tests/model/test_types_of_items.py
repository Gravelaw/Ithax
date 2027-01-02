"""The ``types`` of a server and a sink in the model file (spec 2 "Item types"; #1164): what
loads, and the issues of what does not."""

from typing import Any

import pytest

from ithax.model.catalogue import PROCESS_TYPES, MeasureKind, component_metrics, measure_kind
from ithax.model.issues import Issue
from ithax.model.loading import load_document

WAITS = ("wait.mean", "wait.p50", "wait.p90", "wait.p95", "wait.max")


def every(time: Any) -> dict[str, Any]:
    return {"dist": "constant", "value": time}


def bakery(types: Any, *, sink: Any = None, **oven: Any) -> dict[str, Any]:
    """An item each 10 min into an oven of 4 min."""
    return {
        "format_version": "0.23",
        "meta": {"name": "Bakery"},
        "domain": "process",
        "parameters": {"cake": {"type": "integer", "value": 2}},
        "components": [
            {
                "id": "orders",
                "type": "source",
                "params": {
                    "interarrival": every("10 min"),
                    "attributes": {"product": {"dist": "empirical", "values": [1, 2]}},
                },
            },
            {
                "id": "oven",
                "type": "server",
                "params": {"capacity": 1, "service": every("4 min"), "types": types, **oven},
            },
            {"id": "exit", "type": "sink", "params": {} if sink is None else {"types": sink}},
        ],
        "connections": [
            {"from": "orders.out", "to": "oven.in"},
            {"from": "oven.out", "to": "exit.in"},
        ],
        "experiments": [{"id": "day", "length": "24 h", "warmup": "0 h", "replications": 2}],
        "run": {"target": "local", "fidelity": "standard"},
    }


def issues(types: Any, **more: Any) -> list[Issue]:
    return list(load_document(bakery(types, **more)).issues)


def types(each: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"attribute": "product", "each": each, **more}


TWO = {"bread": {"equals": 1}, "cake": {"equals": {"$param": "cake"}}}


def test_types_with_every_setting_load_without_an_issue() -> None:
    each = {
        "bread": {"equals": 1, "service": every("3 min"), "setup": every("1 min")},
        "cake": {"equals": 2, "setup_after": {"bread": every("2 min")}},
    }
    assert issues(types(each, setup=every("5 min")), sink=types(TWO)) == []


@pytest.mark.parametrize(
    ("given", "code", "path"),
    [
        ({"each": TWO}, "E122", "/types/attribute"),
        ({"attribute": "product"}, "E122", "/types/each"),
        (types({}), "E123", "/types/each"),
        (types({"bread": {}}), "E122", "/types/each/bread/equals"),
        (types({"Rye bread": {"equals": 1}}), "E111", "/types/each/Rye bread"),
        (
            types({"bread": {"equals": 1}, "cake": {"equals": 1.0}}),
            "E123",
            "/types/each/cake/equals",
        ),
        (
            types({"bread": {"equals": 1, "setup_after": {"bread": every("1 min")}}}),
            "E121",
            "/types/each/bread/setup_after/bread",
        ),
        (
            types({"bread": {"equals": 1, "setup_after": {"pie": every("1 min")}}}),
            "E121",
            "/types/each/bread/setup_after/pie",
        ),
        (types({"bread": {"equals": 1, "service": every(-1)}}), "E123", "/service/value"),
        (types({"bread": {"equals": 1, "colour": 2}}), "E121", "/types/each/bread/colour"),
    ],
)
def test_what_is_wrong_is_said_where_it_is(given: Any, code: str, path: str) -> None:
    found = issues(given)
    assert [issue.code for issue in found] == [code]
    assert found[0].path.endswith(path)
    assert found[0].component == "oven"


def test_a_sink_takes_no_times() -> None:
    [found] = issues(types(TWO), sink=types({"bread": {"equals": 1, "service": every("1 min")}}))
    assert (found.code, found.component) == ("E121", "exit")


def test_types_are_new_in_format_0_23() -> None:
    document = bakery(types(TWO)) | {"format_version": "0.22"}
    assert [issue.code for issue in load_document(document).issues] == ["E100"]


def test_an_attribute_that_no_source_gives_is_w501() -> None:
    other = {"attribute": "colour", "each": TWO}
    found = issues(other, sink=other)
    assert [(issue.code, issue.component, issue.path) for issue in found] == [
        ("W501", "oven", "/components/1/params/types/attribute"),
        ("W501", "exit", "/components/2/params/types/attribute"),
    ]


def test_w201_counts_the_quickest_type_alone() -> None:
    """How many items come of each type is not worked out, so a warning needs every type to
    take at least the 10 min between items."""
    slow = {"bread": {"equals": 1, "service": every("30 min")}, "cake": {"equals": 2}}
    assert issues(types(slow)) == []
    [found] = issues(types(slow), service=every("12 min"))
    assert found.code == "W201"
    assert "(12 min, that of its quickest item type)" in found.message


def test_w201_counts_the_quickest_type_for_a_pool_too() -> None:
    """Review of pull request 1166: 12 min of a cook every 10 min, whatever the type."""
    slow = {"bread": {"equals": 1, "service": every("30 min")}, "cake": {"equals": 2}}
    document = bakery(types(slow), service=every("12 min"), capacity=5, pool="cooks")
    document["components"].append(
        {"id": "cooks", "type": "resource_pool", "params": {"capacity": 1}}
    )
    [found] = load_document(document).issues
    assert found.code == "W201"
    assert "added up; with item types, of the quickest" in found.message


def test_w201_knows_the_mean_of_types_with_one_time() -> None:
    same = {"bread": {"equals": 1, "service": every("12 min")}, "cake": {"equals": 2}}
    [found] = issues(types(same), service=every("12 min"))
    assert found.code == "W201"
    assert "quickest" not in found.message


def test_each_type_has_its_measures() -> None:
    model = load_document(bakery(types(TWO), sink=types(TWO))).model
    assert model is not None
    _, oven, sink = model.components
    plain = (*PROCESS_TYPES["server"].metrics, "state.setup")
    assert component_metrics(PROCESS_TYPES["server"], oven.settings) == (
        *plain,
        *(f"bread.{measure}" for measure in WAITS),
        *(f"cake.{measure}" for measure in WAITS),
    )
    of_sink = component_metrics(PROCESS_TYPES["sink"], sink.settings)
    assert {"bread.throughput", "cake.cycle_time.mean", "cake.count"} <= set(of_sink)
    assert "bread.cycle_time.within_target" not in of_sink


def test_a_types_measure_is_measured_as_the_measure() -> None:
    assert measure_kind("bread.wait.mean") is MeasureKind.TIME
    assert measure_kind("wait.mean") is MeasureKind.TIME
    assert measure_kind("bread.throughput") is MeasureKind.RATE
    assert measure_kind("bread.weight") is None


def test_an_objective_may_name_a_types_measure() -> None:
    document = bakery(types(TWO))
    document["objectives"] = [{"id": "wait", "metric": "oven.cake.wait.mean", "sense": "minimize"}]
    document["constraints"] = [
        {"id": "most", "metric": "oven.bread.wait.p90", "op": "<=", "value": "5 min"}
    ]
    assert [issue.code for issue in load_document(document).issues] == []
    document["objectives"][0]["metric"] = "oven.pie.wait.mean"
    assert "E174" in [issue.code for issue in load_document(document).issues]
