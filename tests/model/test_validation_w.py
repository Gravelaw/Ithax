"""The meaning-pass warnings (AKS-91): W200, W201 and W202; W203 (#84); W206 (#803).

Spec 1 "Validation" (how flow rates for W201 are propagated, and where they are not),
"Distributions" (the theoretical means of the sampling test; a `normal` is clipped at
zero), "Validation issues" (the W rows; warnings do not block a run); spec 2 "Block
reference" for the blocks that change or stop a flow. Each test names the rule it checks.
"""

import copy
import itertools
import json
import math
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import build_document, load_document
from ithax.model.migration import FORMAT_VERSION
from ithax.model.model import Distribution, Model
from ithax.model.units import Dimension, Quantity
from ithax.model.validation import (
    clipping_issues,
    distribution_mean,
    empty_model_issues,
    failure_capacity_issues,
    flow_rates,
    load_issues,
    locking_pool_issues,
    meaning_pass,
    shift_capacity_issues,
    unreachable_issues,
)

ROOT = Path(__file__).resolve().parents[2]
COFFEE_SHOP: dict[str, Any] = json.loads(
    (ROOT / "examples" / "coffee_shop.json").read_text(encoding="utf-8")
)
FIXTURES = Path(__file__).parent / "fixtures" / "issues"
EXCEPTION_TEXT = ("Traceback", "Exception", "Error")

MINUTE = 60


def coffee() -> dict[str, Any]:
    return copy.deepcopy(COFFEE_SHOP)


def built(document: object) -> Model:
    """The model of ``document`` built without the meaning pass; building must succeed."""
    result = build_document(document, seed_source=lambda: 7)
    assert result.issues == (), [issue.as_dict() for issue in result.issues]
    assert result.model is not None
    return result.model


def codes(issues: list[Issue]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues]


def exponential(mean: str | dict[str, str]) -> dict[str, Any]:
    return {"dist": "exponential", "mean": mean}


def source(name: str, mean: str = "2 min", **params: Any) -> dict[str, Any]:
    return {
        "id": name,
        "type": "source",
        "params": {"interarrival": exponential(mean), **params},
    }


def server(name: str, mean: str = "1.5 min", capacity: Any = 1, **params: Any) -> dict[str, Any]:
    return {
        "id": name,
        "type": "server",
        "params": {"capacity": capacity, "service": exponential(mean), **params},
    }


def block(name: str, kind: str, **params: Any) -> dict[str, Any]:
    return {"id": name, "type": kind, "params": params}


def sink(name: str = "exit") -> dict[str, Any]:
    return block(name, "sink")


def link(origin: str, destination: str) -> dict[str, str]:
    return {"from": origin, "to": destination}


def chain(*names: str) -> list[dict[str, str]]:
    """Connections from each named port ``a.out`` to the next block's ``in``."""
    return [
        link(origin, f"{after.split('.')[0]}.in") for origin, after in itertools.pairwise(names)
    ]


def process(
    components: list[dict[str, Any]],
    connections: list[dict[str, str]],
    **parameters: dict[str, Any],
) -> dict[str, Any]:
    """A process model with the coffee shop's experiment."""
    document = coffee()
    document["components"] = components
    document["connections"] = connections
    document["parameters"] = parameters
    return document


def with_service(service: dict[str, Any]) -> dict[str, Any]:
    document = coffee()
    document["components"][1]["params"]["service"] = service
    return document


def with_scenarios(document: dict[str, Any], *scenarios: dict[str, Any]) -> dict[str, Any]:
    document["experiments"][0]["scenarios"] = list(scenarios)
    return document


def per_minute(rate: Fraction | None) -> Fraction | None:
    return None if rate is None else rate * MINUTE


def assert_plain(issue: Issue) -> None:
    """Spec 1: a message names the component and key in plain language, no exception text."""
    assert issue.severity == "warning"
    for text in (issue.message, issue.hint):
        assert text
        assert not any(word in text for word in EXCEPTION_TEXT), text


# --- the examples and the fixtures --------------------------------------------------------------


GROUPS: list[Callable[[Model], list[Issue]]] = [
    unreachable_issues,
    load_issues,
    clipping_issues,
    failure_capacity_issues,
    empty_model_issues,
    locking_pool_issues,
]


@pytest.mark.parametrize("group", GROUPS, ids=[group.__name__ for group in GROUPS])
def test_the_coffee_shop_raises_no_warning(group: Callable[[Model], list[Issue]]) -> None:
    assert group(built(coffee())) == []


@pytest.mark.parametrize(
    "code", ["W200", "W201", "W202", "W203", "W204", "W206", "W208", "W209", "W213", "W214"]
)
def test_a_warning_fixture_loads_with_its_warning_and_no_error(code: str) -> None:
    """Spec 1 "Validation issues": warnings do not block a run, so the model loads."""
    fixtures = sorted(FIXTURES.glob(f"{code}_*.json"))
    assert fixtures
    for fixture in fixtures:
        result = load_document(json.loads(fixture.read_text(encoding="utf-8")))
        assert result.model is not None
        assert [issue.code for issue in result.issues] == [code], fixture.name


def test_the_meaning_pass_runs_the_warnings_last() -> None:
    document = with_service({"dist": "normal", "mean": "3 min", "sd": "2 min"})
    document["components"].append(sink("spare"))
    document["components"][0]["params"]["interarrival"] = exponential("2 min")
    issues = meaning_pass(built(document))
    assert [issue.code for issue in issues] == ["W200", "W201", "W202"]


# --- W200: reachable from a source --------------------------------------------------------------


def test_w200_a_block_no_source_reaches() -> None:
    document = coffee()
    document["components"].append(sink("spare"))
    (issue,) = unreachable_issues(built(document))
    assert codes([issue]) == [("W200", "/components/3")]
    assert issue.component == "spare"
    assert "'spare'" in issue.message
    assert_plain(issue)


def test_w200_names_each_unreached_block_but_not_a_reached_one() -> None:
    document = coffee()
    document["components"] += [block("rework", "delay", time=exponential("1 min"))]
    document["connections"].append(link("rework.out", "exit.in"))
    assert codes(unreachable_issues(built(document))) == [("W200", "/components/3")]


def test_w200_blocks_without_an_in_port_are_never_named() -> None:
    document = coffee()
    document["components"] += [
        block("staff", "resource_pool", capacity=1),
        block(
            "rota",
            "schedule",
            target="till",
            shifts=[{"start": "0 h", "end": "8 h", "capacity": 1}],
        ),
        block(
            "breakdowns",
            "failure",
            target="till",
            time_to_failure=exponential("1 h"),
            time_to_repair=exponential("5 min"),
        ),
        source("idle"),
    ]
    document["connections"].append(link("idle.out", "exit.in"))
    assert unreachable_issues(built(document)) == []


def test_w200_reached_through_branch_routes_and_a_loop() -> None:
    components = [
        source("arrivals"),
        server("till"),
        block(
            "check",
            "branch",
            routes=["again", "done"],
            rule="probability",
            weights={"again": 1, "done": 9},
        ),
        sink(),
    ]
    connections = [
        link("arrivals.out", "till.in"),
        link("till.out", "check.in"),
        link("check.again", "till.in"),
        link("check.done", "exit.in"),
    ]
    assert unreachable_issues(built(process(components, connections))) == []


def test_w200_a_model_without_a_source_names_every_block_with_an_in_port() -> None:
    components = [server("till"), sink()]
    issues = unreachable_issues(built(process(components, chain("till.out", "exit"))))
    assert codes(issues) == [("W200", "/components/0"), ("W200", "/components/1")]


def test_w200_a_connection_with_a_wrong_end_reaches_nothing() -> None:
    document = coffee()
    document["connections"][0] = link("arrivals.out", "till.inn")  # E130
    model = built(document)
    assert codes(unreachable_issues(model)) == [
        ("W200", "/components/1"),
        ("W200", "/components/2"),
    ]


def test_w200_follows_the_first_connection_of_an_output_port() -> None:
    """Spec 1: an output port connects to exactly one input port; a second is E132."""
    document = coffee()
    document["components"].append(sink("spare"))
    document["connections"].append(link("till.out", "spare.in"))
    assert codes(unreachable_issues(built(document))) == [("W200", "/components/3")]


def test_w200_a_repeated_id_is_named_once() -> None:
    document = coffee()
    document["components"].append(sink("exit"))  # E110
    assert unreachable_issues(built(document)) == []


def test_w200_optimization_models_have_no_components() -> None:
    model = built(
        {
            "format_version": "0.1",
            "meta": {"name": "Tiny"},
            "domain": "optimization",
            "variables": [{"id": "x", "type": "continuous", "lower": 0}],
            "objective": {"sense": "maximize", "linear": {"x": 1}},
            "constraints": [{"id": "cap", "linear": {"x": 1}, "op": "<=", "rhs": 4}],
        }
    )
    assert unreachable_issues(model) == []
    assert load_issues(model) == []
    assert clipping_issues(model) == []


# --- distribution means: spec 1 "Distributions", sampling test section ---------------------------


def mean_of(
    distribution: dict[str, Any], model: Model | None = None, **values: Any
) -> Fraction | None:
    document = with_service(distribution)
    model = model or built(document)
    service = model.components[1].settings["service"]
    assert isinstance(service, Distribution)
    return distribution_mean(model, service, values or None)


def phi(z: float) -> float:
    return math.exp(-z * z / 2) / math.sqrt(2 * math.pi)


def big_phi(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2))


@pytest.mark.parametrize(
    ("distribution", "seconds"),
    [
        ({"dist": "constant", "value": "2 min"}, 120),
        ({"dist": "exponential", "mean": "1.5 min"}, 90),
        ({"dist": "uniform", "min": "1 min", "max": "2 min"}, 90),
        ({"dist": "uniform", "min": "1 min", "max": "1 min"}, 60),
        ({"dist": "triangular", "min": "1 min", "mode": "2 min", "max": "6 min"}, 180),
        ({"dist": "lognormal", "mean": "3 min", "sd": "1 min"}, 180),
        ({"dist": "weibull", "shape": 2, "scale": "2 min"}, 120 * math.gamma(1.5)),
        ({"dist": "weibull", "shape": 1, "scale": "2 min"}, 120),
        ({"dist": "empirical", "values": ["1 min", "2 min", "6 min"]}, 180),
        # mean ≥ 5 sd, as in the sampling test: clipping at zero is negligible.
        ({"dist": "normal", "mean": "10 min", "sd": "2 min"}, 600),
    ],
)
def test_the_mean_of_each_distribution_is_its_theoretical_mean(
    distribution: dict[str, Any], seconds: float
) -> None:
    mean = mean_of(distribution)
    assert mean is not None
    # A normal at mean = 5 sd is above `mean` by one part in 10^8.
    assert float(mean) == pytest.approx(seconds, rel=1e-7)


def test_the_mean_of_exact_distributions_is_exact() -> None:
    assert mean_of({"dist": "uniform", "min": "1 min", "max": "2 min"}) == Fraction(90)
    assert mean_of({"dist": "empirical", "values": ["1 s", "2 s"]}) == Fraction(3, 2)
    assert mean_of({"dist": "triangular", "min": "0 s", "mode": "1 s", "max": "1 s"}) == Fraction(
        2, 3
    )


@pytest.mark.parametrize(("mean", "sd"), [(60.0, 60.0), (90.0, 60.0), (0.0, 60.0), (-60.0, 30.0)])
def test_a_normal_mean_is_that_of_its_samples_clipped_at_zero(mean: float, sd: float) -> None:
    """Spec 1 "Distributions": negative samples are set to zero, which raises the mean;
    E[max(X, 0)] = mean·Φ(mean/sd) + sd·φ(mean/sd)."""
    expected = mean * big_phi(mean / sd) + sd * phi(mean / sd)
    result = mean_of({"dist": "normal", "mean": f"{mean} s", "sd": f"{sd} s"})
    assert result is not None
    assert float(result) == pytest.approx(expected, rel=1e-12)
    assert float(result) >= max(mean, 0.0)


def test_a_normal_mean_far_below_zero_is_zero() -> None:
    assert mean_of({"dist": "normal", "mean": "-1e300 s", "sd": "1e-300 s"}) == 0


def test_the_mean_of_a_parameter_fed_distribution_follows_the_given_values() -> None:
    document = with_service({"dist": "exponential", "mean": {"$param": "service"}})
    document["parameters"]["service"] = {"value": "1 min", "type": "quantity"}
    model = built(document)
    assert mean_of({}, model) == Fraction(60)
    assert mean_of({}, model, service=Quantity(120.0, Dimension.TIME)) == Fraction(120)


@pytest.mark.parametrize(
    "distribution",
    [
        {"dist": "exponential", "mean": "0 s"},
        {"dist": "exponential", "mean": {"$param": "nothing"}},  # E150
        {"dist": "exponential", "mean": {"$param": "tills"}},  # E152
        {"dist": "uniform", "min": "2 min", "max": "1 min"},
        {"dist": "triangular", "min": "1 min", "mode": "3 min", "max": "2 min"},
        {"dist": "normal", "mean": "1 min", "sd": "0 s"},
        {"dist": "lognormal", "mean": "1 min", "sd": "0 s"},
        {"dist": "lognormal", "mean": "0 s", "sd": "1 s"},
        {"dist": "weibull", "shape": 0, "scale": "1 min"},
        {"dist": "weibull", "shape": 1, "scale": "0 s"},
        {"dist": "weibull", "shape": 0.001, "scale": "1 min"},  # Γ(1001) overflows
        {"dist": "weibull", "shape": 0.5, "scale": "1e308 s"},  # the mean is not finite
        {"dist": "empirical", "values": []},
        {"dist": "empirical", "values": ["1 min", {"$param": "nothing"}]},  # E150
        {"dist": "empirical", "data": {"file": "times.csv", "column": "minutes"}},
    ],
)
def test_a_mean_that_cannot_be_known_is_none(distribution: dict[str, Any]) -> None:
    """Fields that are inconsistent (E160), references that do not fit (E150, E152), a
    mean that overflows, and a `data` column, which the model layer does not read."""
    assert mean_of(distribution) is None


# --- W201: rates propagated from sources ------------------------------------------------------


def test_w201_the_coffee_shop_rates() -> None:
    rates = flow_rates(built(coffee()))
    assert rates == {"till": Fraction(1, 120), "exit": Fraction(1, 120)}


def test_w201_a_server_that_cannot_keep_up() -> None:
    document = with_service(exponential("2.5 min"))
    (issue,) = load_issues(built(document))
    assert codes([issue]) == [("W201", "/components/1")]
    assert issue.component == "till"
    assert issue.message == (
        "The mean arrival rate at 'till' (30 per hour) times its mean service time "
        "(2.5 min) is 1.25, which is at least its 'capacity' of 1, and its queue is "
        "unlimited, so the queue will grow without limit."
    )
    assert_plain(issue)


def test_w201_a_load_equal_to_the_capacity_is_reported() -> None:
    """Spec 1 W201: "at least its capacity"; compared exactly, not in floating point."""
    document = with_service(exponential("0.1 min"))
    document["components"][0]["params"]["interarrival"] = exponential("0.1 min")
    assert codes(load_issues(built(document))) == [("W201", "/components/1")]


def test_w201_a_server_with_a_limited_queue_is_not_checked() -> None:
    document = with_service(exponential("5 min"))
    document["components"][1]["params"]["queue_capacity"] = 10
    assert load_issues(built(document)) == []


def test_w201_more_capacity_keeps_up() -> None:
    document = with_service(exponential("2.5 min"))
    document["parameters"]["tills"]["value"] = 2
    assert load_issues(built(document)) == []


def test_w201_checks_each_scenario_and_names_the_first_that_fails() -> None:
    document = with_service(exponential("2.5 min"))
    document["parameters"]["tills"]["value"] = 2
    with_scenarios(
        document,
        {"id": "two", "set": {"tills": 2}},
        {"id": "one", "set": {"tills": 1}},
    )
    (issue,) = load_issues(built(document))
    assert issue.message.endswith(
        "so the queue will grow without limit in scenario 'one' of experiment 'base'."
    )


def test_w201_the_search_range_of_a_parameter_is_not_checked() -> None:
    """A search tries values the modeller expects to be poor (DECISIONS, AKS-91): only
    the parameter's `value` and each scenario's value are runs the experiments make."""
    document = with_service(exponential("2.5 min"))
    document["parameters"]["tills"].update(value=2, min=1)
    assert load_issues(built(document)) == []


def test_w201_a_parameter_fed_arrival_rate() -> None:
    document = coffee()
    document["components"][0]["params"]["interarrival"] = exponential({"$param": "gap"})
    document["parameters"]["gap"] = {"value": "1 min", "type": "quantity"}
    assert codes(load_issues(built(document))) == [("W201", "/components/1")]
    document["parameters"]["gap"]["value"] = "3 min"
    assert load_issues(built(document)) == []


@pytest.mark.parametrize(("length", "fires"), [("8 h", True), ("12 h", False), ("240 h", False)])
def test_w201_averages_an_arrival_rate_over_the_run(length: str, fires: bool) -> None:
    """Review of #804: 60 an hour in the first 8 h of a day, at a till that serves 40 an hour.
    A run of 8 h holds the busy hours alone; over 12 h the load is exactly 1 at 1.5 min, so the
    till there serves in 1.4 min."""
    document = coffee()
    document["format_version"] = "0.18"
    document["components"][1]["params"]["service"] = {"dist": "constant", "value": "1.4 min"}
    document["components"][0]["params"] = {
        "arrival_rate": {
            "period": "24 h",
            "pieces": [{"start": "0 h", "end": "8 h", "rate": "60 1/h"}],
        }
    }
    document["experiments"][0]["length"] = length
    assert codes(load_issues(built(document))) == ([("W201", "/components/1")] if fires else [])


def branch_model(weights: dict[str, Any], rule: str = "probability") -> dict[str, Any]:
    params: dict[str, Any] = {"routes": ["a", "b"], "rule": rule}
    if weights:
        params["weights"] = weights
    components = [
        source("arrivals", "1 min"),
        block("split", "branch", **params),
        server("serve_a", "3 min"),
        server("serve_b", "1.5 min"),
        sink(),
    ]
    connections = [
        link("arrivals.out", "split.in"),
        link("split.a", "serve_a.in"),
        link("split.b", "serve_b.in"),
        link("serve_a.out", "exit.in"),
        link("serve_b.out", "exit.in"),
    ]
    return process(components, connections)


def test_w201_a_probability_branch_multiplies_by_weight_over_total() -> None:
    model = built(branch_model({"a": 1, "b": 3}))
    rates = flow_rates(model)
    assert per_minute(rates["serve_a"]) == Fraction(1, 4)
    assert per_minute(rates["serve_b"]) == Fraction(3, 4)
    assert per_minute(rates["exit"]) == 1  # merges add
    # serve_a: 0.25 x 3 = 0.75; serve_b: 0.75 x 1.5 = 1.125.
    assert codes(load_issues(model)) == [("W201", "/components/3")]


def test_w201_branch_weights_from_parameters() -> None:
    document = branch_model({"a": {"$param": "share"}, "b": 1})
    document["parameters"]["share"] = {"value": 3, "type": "number"}
    rates = flow_rates(built(document))
    assert per_minute(rates["serve_a"]) == Fraction(3, 4)


@pytest.mark.parametrize(
    "weights",
    [
        {"a": 0, "b": 0},  # E123
        {"a": -1, "b": 2},  # E123
        {"a": 1},  # E122
        {"a": {"$param": "nothing"}, "b": 1},  # E150
    ],
)
def test_w201_weights_that_cannot_be_used_stop_the_flow(weights: dict[str, Any]) -> None:
    rates = flow_rates(built(branch_model(weights)))
    assert rates["serve_a"] is None and rates["serve_b"] is None and rates["exit"] is None


def test_w201_merges_add() -> None:
    components = [
        source("north", "4 min"),
        source("south", "4 min"),
        server("till", "2.5 min"),
        sink(),
    ]
    connections = [
        link("north.out", "till.in"),
        link("south.out", "till.in"),
        link("till.out", "exit.in"),
    ]
    model = built(process(components, connections))
    assert per_minute(flow_rates(model)["till"]) == Fraction(1, 2)
    assert codes(load_issues(model)) == [("W201", "/components/2")]


def batch_model(*middle: dict[str, Any], service: str = "1.5 min") -> dict[str, Any]:
    components = [source("arrivals", "1 min"), *middle, server("till", service), sink()]
    names = ["arrivals.out", *(f"{item['id']}.out" for item in middle), "till.out", "exit"]
    return process(components, chain(*names))


def test_w201_a_batch_divides_by_its_size() -> None:
    model = built(batch_model(block("pack", "batch", size=5), service="4 min"))
    assert per_minute(flow_rates(model)["till"]) == Fraction(1, 5)
    assert load_issues(model) == []  # 0.2 x 4 = 0.8
    model = built(batch_model(block("pack", "batch", size=5), service="5 min"))
    assert codes(load_issues(model)) == [("W201", "/components/2")]  # 0.2 x 5 = 1


def test_w201_an_unbatch_multiplies_by_the_size_of_what_it_receives() -> None:
    model = built(batch_model(block("pack", "batch", size=5), block("unpack", "unbatch")))
    assert per_minute(flow_rates(model)["till"]) == 1
    assert codes(load_issues(model)) == [("W201", "/components/3")]


def test_w201_an_unbatch_of_single_items_leaves_the_rate() -> None:
    model = built(batch_model(block("unpack", "unbatch"), service="0.5 min"))
    assert per_minute(flow_rates(model)["till"]) == 1


def test_w201_nested_batches_unbatch_one_level() -> None:
    model = built(
        batch_model(
            block("pairs", "batch", size=2),
            block("sixes", "batch", size=3),
            block("unpack", "unbatch"),
        )
    )
    assert per_minute(flow_rates(model)["till"]) == Fraction(1, 2)


def test_w201_batched_and_single_items_merge() -> None:
    components = [
        source("loose", "1 min"),
        source("packed", "1 min"),
        block("pack", "batch", size=4),
        block("unpack", "unbatch"),
        server("till", "0.1 min"),
        sink(),
    ]
    connections = [
        link("loose.out", "unpack.in"),
        link("packed.out", "pack.in"),
        link("pack.out", "unpack.in"),
        link("unpack.out", "till.in"),
        link("till.out", "exit.in"),
    ]
    rates = flow_rates(built(process(components, connections)))
    assert per_minute(rates["unpack"]) == Fraction(5, 4)
    assert per_minute(rates["till"]) == 2


def test_w201_a_batch_size_from_a_parameter() -> None:
    document = batch_model(block("pack", "batch", size={"$param": "size"}))
    document["parameters"]["size"] = {"value": 4, "type": "integer"}
    assert per_minute(flow_rates(built(document))["till"]) == Fraction(1, 4)


def test_w201_a_blocking_queue_passes_the_rate_on() -> None:
    model = built(
        batch_model(
            block("wait", "delay", time=exponential("1 min")),
            block("line", "queue", capacity=5),
            service="2 min",
        )
    )
    assert per_minute(flow_rates(model)["till"]) == 1
    assert codes(load_issues(model)) == [("W201", "/components/3")]


SKIPS: dict[str, list[dict[str, Any]]] = {
    "a store": [
        block(
            "stock",
            "store",
            initial=10,
            reorder_point=2,
            order_quantity=10,
            lead_time=exponential("1 h"),
        )
    ],
    "a batch with a timeout": [block("pack", "batch", size=1, timeout="10 min")],
    "a discarding queue": [
        block("wait", "delay", time=exponential("1 min")),
        block("line", "queue", capacity=5, on_full="discard"),
    ],
    "a source feeding a queue": [block("line", "queue", capacity=5)],
    "a source feeding a server with a limited queue": [
        server("first", "0.5 min", queue_capacity=3)
    ],
    "a source feeding one through a measure": [
        block("seen", "measure"),
        server("first", "0.5 min", queue_capacity=3),
    ],
    "a block with an unknown batch size": [block("pack", "batch", size={"$param": "nothing"})],
}


@pytest.mark.parametrize("middle", list(SKIPS))
def test_w201_is_skipped_downstream_of_a_block_that_stops_the_rate(middle: str) -> None:
    """Spec 1 "Validation": stores, timeouts and loss points stop the propagation; so does
    a value that cannot be read."""
    model = built(batch_model(*SKIPS[middle], service="5 min") | {"format_version": "0.23"})
    assert flow_rates(model)["till"] is None
    assert load_issues(model) == []


def test_w201_is_skipped_after_a_shortest_queue_branch() -> None:
    model = built(branch_model({}, rule="shortest_queue"))
    assert flow_rates(model)["serve_b"] is None
    assert load_issues(model) == []


# --- W201 under a schedule, a failure and a pool (#73; M4-39, M4-40) ---------------------------
#
# The coffee shop's till: one arrival per 2 min on average, capacity 1, service 1.5 min
# (load 0.75); its experiment runs 200 h, longer than the 24 h default period.


def rota(*shifts: tuple[str, str, int], target: str = "till", name: str = "rota") -> dict[str, Any]:
    return block(
        name,
        "schedule",
        target=target,
        shifts=[{"start": start, "end": end, "capacity": units} for start, end, units in shifts],
    )


def breakdowns(up: str, down: str, name: str = "breakdowns") -> dict[str, Any]:
    return block(
        name,
        "failure",
        target="till",
        time_to_failure=exponential(up),
        time_to_repair=exponential(down),
    )


@pytest.mark.parametrize(
    ("extra", "capacity", "warned"),
    [
        # On shift 12 h of 24: a mean of 1/2, below the load of 0.75.
        ([rota(("0 h", "12 h", 1))], "0.5", True),
        # On shift 20 h of 24: 5/6, above it.
        ([rota(("0 h", "20 h", 1))], "0.8333", False),
        # A shift above the nominal capacity counts as the nominal capacity: 1.
        ([rota(("0 h", "24 h", 3))], "1", False),
        # Down 30 min after each 1 h on average: up 2/3 of the time, below 0.75.
        ([breakdowns("1 h", "30 min")], "0.6667", True),
        # Down 1 h after each 9 h: up 9/10, above 0.75.
        ([breakdowns("9 h", "1 h")], "0.9", False),
    ],
    ids=["half-shift", "long-shift", "shift-above-nominal", "often-down", "seldom-down"],
)
def test_w201_compares_the_load_with_the_mean_available_capacity(
    extra: list[dict[str, Any]], capacity: str, warned: bool
) -> None:
    """#73 (M4-40): a server under a schedule or a failure is checked against its mean
    available capacity (spec 1 "Validation"), and its rate is passed on."""
    document = with_service(exponential("1.5 min"))
    document["components"] += extra
    model = built(document)
    assert per_minute(flow_rates(model)["exit"]) == Fraction(1, 2)
    issues = load_issues(model)
    assert codes(issues) == ([("W201", "/components/1")] if warned else [])
    if warned:
        names = ", ".join(f"{item['type']} '{item['id']}'" for item in extra)
        assert (f"is at least its mean available capacity of {capacity} (under {names})") in issues[
            0
        ].message
        assert_plain(issues[0])


@pytest.mark.parametrize(
    ("crew", "service", "warned"),
    [
        ("stays", "2 min", True),
        ("stays", "1.9 min", False),
        ("moves", "2.5 min", True),
        ("moves", "2.4 min", False),
    ],
)
def test_w201_a_schedule_and_a_failure_together_exactly(
    crew: str, service: str, warned: bool
) -> None:
    """Capacity 2, on shift with 2 units for 12 h and 1 for the other 12, and a failure
    down half the time. When the crew stays E[max(2 - D, 0)] = 3/2 and E[max(1 - D, 0)] =
    1/2, a mean of 1; when it moves (#809) E[min(1, 2 - D)] = 1, a mean of 5/4. A load of
    exactly that (one arrival per 2 min) is reported; one below it is not."""
    document = with_service(exponential(service))
    document["parameters"]["tills"]["value"] = 2
    document["components"] += [
        rota(("0 h", "12 h", 2), ("12 h", "24 h", 1)),
        breakdowns("1 h", "1 h"),
    ]
    document["components"][-1]["params"]["crew"] = crew
    document["format_version"] = FORMAT_VERSION
    assert codes(load_issues(built(document))) == ([("W201", "/components/1")] if warned else [])


def test_w201_two_schedules_on_one_server_are_not_checked() -> None:
    """How two schedules on one target combine is not defined, so it is not checked."""
    document = with_service(exponential("5 min"))
    document["components"] += [rota(("0 h", "24 h", 1)), rota(("0 h", "24 h", 1), name="other")]
    model = built(document)
    assert load_issues(model) == []
    assert per_minute(flow_rates(model)["exit"]) == Fraction(1, 2)


def test_w201_a_day_shift_in_a_run_of_one_shift_is_never_off() -> None:
    """The schedule is averaged over the run when the longest experiment is shorter than
    its period: an 8 h run with an 8 h shift has its full capacity throughout."""
    document = with_service(exponential("1.5 min"))
    document["experiments"][0]["length"] = "8 h"
    document["experiments"][0]["warmup"] = "1 h"
    document["components"].append(rota(("0 h", "8 h", 1)))
    assert load_issues(built(document)) == []
    document["experiments"][0]["length"] = "16 h"  # off for half of it: 1/2 < 0.75
    assert codes(load_issues(built(document))) == [("W201", "/components/1")]


@pytest.mark.parametrize(("weight_b", "warned"), [(0, False), (1, True)])
def test_w201_a_server_no_item_reaches_is_not_reported_at_zero_capacity(
    weight_b: int, warned: bool
) -> None:
    """Review of PR #159: ``serve_b`` is behind a route of weight 0 and its schedule gives
    0 units all day. A load of 0 against a capacity of 0 is no queue; with weight 1 its
    queue does grow (1/2 per min, no unit ever on shift)."""
    document = branch_model({"a": 1, "b": weight_b})
    document["components"][2]["params"]["service"] = exponential("0.5 min")
    document["components"].append(rota(("0 h", "24 h", 0), target="serve_b"))
    assert codes(load_issues(built(document))) == ([("W201", "/components/3")] if warned else [])


def pooled(pool_capacity: Any = 1, **till: Any) -> dict[str, Any]:
    """The coffee shop with two servers in a row, each of capacity 1 and service 1.2 min
    (load 0.6 each), both using the pool ``staff``: together 1.2 of its units."""
    document = process(
        [
            source("arrivals"),
            server("till", "1.2 min", pool="staff", **till),
            server("pack", "1.2 min", pool="staff"),
            block("staff", "resource_pool", capacity=pool_capacity),
            sink(),
        ],
        chain("arrivals.out", "till.out", "pack.out", "exit"),
    )
    return document


def test_w201_a_pool_its_servers_need_more_of_than_it_has() -> None:
    """#73 (M4-39): each server keeps up with its own unit, but together they need 1.2
    units of a pool of 1."""
    (issue,) = load_issues(built(pooled()))
    assert codes([issue]) == [("W201", "/components/3")]
    assert issue.component == "staff"
    assert issue.message == (
        "The servers that use the pool 'staff' ('till', 'pack') together need 1.2 of its "
        "units on average (each server's mean arrival rate times its mean service time, "
        "added up), which is at least its 'capacity' of 1, so their queues will grow "
        "without limit."
    )
    assert_plain(issue)


def test_w201_a_pool_large_enough_or_with_limited_queues_is_not_reported() -> None:
    assert load_issues(built(pooled(2))) == []
    document = pooled()
    for component in document["components"][1:3]:
        component["params"]["queue_capacity"] = 5
    assert load_issues(built(document)) == []


def test_w201_a_scheduled_pool_is_checked_against_its_mean_capacity() -> None:
    """A pool of 2 on shift with 2 for 12 h of 24: a mean of 1, below the 1.2 needed."""
    document = pooled(2)
    document["components"].append(rota(("0 h", "12 h", 2), target="staff"))
    (issue,) = load_issues(built(document))
    assert issue.component == "staff"
    assert "at least its mean available capacity of 1 (under schedule 'rota')" in (issue.message)


@pytest.mark.parametrize(("weight_b", "warned"), [(0, False), (1, True)])
def test_w201_a_pool_no_item_reaches_is_not_reported_at_zero_capacity(
    weight_b: int, warned: bool
) -> None:
    """Review of PR #159: the one server of the pool ``staff`` is behind a route of weight
    0 and the pool's schedule gives 0 units all day: no item needs a unit, so no queue."""
    document = branch_model({"a": 1, "b": weight_b})
    document["components"][2]["params"]["service"] = exponential("0.5 min")
    document["components"][3]["params"]["pool"] = "staff"
    document["components"] += [
        block("staff", "resource_pool", capacity=1),
        rota(("0 h", "24 h", 0), target="staff"),
    ]
    found = [issue.component for issue in load_issues(built(document))]
    assert found == (["staff"] if warned else [])


def test_w201_a_pool_with_a_server_of_unknown_rate_is_not_checked() -> None:
    document = pooled()
    document["components"][0]["params"]["interarrival"] = exponential({"$param": "nothing"})
    assert load_issues(built(document)) == []


def test_w201_is_skipped_on_a_loop_and_after_it() -> None:
    """A rate on a loop needs the traffic equations solved, which the model layer does not
    do (guide rule 7): every block on or after a loop is skipped."""
    components = [
        source("arrivals", "1 min"),
        server("till", "5 min"),
        block(
            "check",
            "branch",
            routes=["again", "done"],
            rule="probability",
            weights={"again": 1, "done": 9},
        ),
        server("after", "5 min"),
        sink(),
    ]
    connections = [
        link("arrivals.out", "till.in"),
        link("till.out", "check.in"),
        link("check.again", "till.in"),
        link("check.done", "after.in"),
        link("after.out", "exit.in"),
    ]
    model = built(process(components, connections))
    rates = flow_rates(model)
    assert rates["till"] is None and rates["after"] is None
    assert load_issues(model) == []


def test_w201_a_merge_with_one_unknown_input_is_skipped() -> None:
    components = [
        source("arrivals", "1 min"),
        source("other", "1 min"),
        block("line", "queue", capacity=3),
        server("till", "5 min"),
        sink(),
    ]
    connections = [
        link("arrivals.out", "till.in"),
        link("other.out", "line.in"),
        link("line.out", "till.in"),
        link("till.out", "exit.in"),
    ]
    model = built(process(components, connections))
    assert flow_rates(model)["till"] is None
    assert load_issues(model) == []


@pytest.mark.parametrize(
    "interarrival",
    [
        {"dist": "constant", "value": "0 s"},
        {"dist": "uniform", "min": "-2 min", "max": "-1 min"},
        {"dist": "empirical", "data": {"file": "times.csv", "column": "minutes"}},
        {"dist": "exponential", "mean": {"$param": "tills"}},  # E152
    ],
)
def test_w201_a_source_without_a_positive_known_mean_stops_the_rate(
    interarrival: dict[str, Any],
) -> None:
    document = with_service(exponential("5 min"))
    document["components"][0]["params"]["interarrival"] = interarrival
    model = built(document)
    assert flow_rates(model)["till"] is None
    assert load_issues(model) == []


def test_w201_a_source_with_max_items_is_still_checked() -> None:
    """Spec 1 propagates from every source; `max_items` is not a reason to skip (DECISIONS,
    AKS-91)."""
    document = with_service(exponential("5 min"))
    document["components"][0]["params"]["max_items"] = 100
    assert codes(load_issues(built(document))) == [("W201", "/components/1")]


@pytest.mark.parametrize(
    ("change", "value"),
    [
        ("service", {"dist": "empirical", "data": {"file": "t.csv", "column": "c"}}),
        ("service", {"dist": "exponential", "mean": {"$param": "nothing"}}),
        ("capacity", {"$param": "nothing"}),
        ("capacity", 0),
    ],
)
def test_w201_a_server_whose_service_or_capacity_is_unknown_is_skipped(
    change: str, value: Any
) -> None:
    document = coffee()
    document["components"][0]["params"]["interarrival"] = exponential("1 s")
    document["components"][1]["params"][change] = value
    assert load_issues(built(document)) == []


def test_w201_an_unreached_server_has_no_arrivals() -> None:
    document = coffee()
    document["components"].insert(2, server("spare", "1 h"))
    document["connections"].append(link("spare.out", "exit.in"))
    model = built(document)
    assert flow_rates(model)["spare"] == 0
    assert load_issues(model) == []


def test_w201_a_zero_service_time_never_warns() -> None:
    document = with_service({"dist": "constant", "value": "0 s"})
    document["components"][0]["params"]["interarrival"] = {"dist": "constant", "value": "1e-300 s"}
    assert load_issues(built(document)) == []


def test_w201_shows_very_large_and_very_small_values_without_failing() -> None:
    document = with_service({"dist": "constant", "value": "1e300 s"})
    document["components"][0]["params"]["interarrival"] = {"dist": "constant", "value": "1e-300 s"}
    (issue,) = load_issues(built(document))
    assert "a very large number" in issue.message
    assert_plain(issue)


def test_w201_a_huge_whole_capacity_keeps_up() -> None:
    document = coffee()
    document["parameters"]["tills"].update(value=10**400, max=10**401)
    assert load_issues(built(document)) == []


def test_w201_a_repeated_id_is_checked_once() -> None:
    document = with_service(exponential("5 min"))
    document["components"].append(server("till", "1 s"))  # E110; E131 on its out port
    assert codes(load_issues(built(document))) == [("W201", "/components/1")]


# --- W202: a normal distribution clipped at zero --------------------------------------------------


def test_w202_a_normal_that_clips_more_than_one_percent() -> None:
    document = with_service({"dist": "normal", "mean": "1.5 min", "sd": "1 min"})
    (issue,) = clipping_issues(built(document))
    assert codes([issue]) == [("W202", "/components/1/params/service")]
    assert issue.component == "till"
    assert issue.message == (
        "The 'normal' distribution in the 'service' setting of 'till' has a 'mean' (1.5 min) "
        "and an 'sd' (1 min) that put about 6.7% of its samples below zero; they are set to "
        "zero, which raises its mean to 1.53 min."
    )
    assert issue.hint == (
        "Use a 'mean' of at least 2.33 times the 'sd', or a distribution that is never "
        "negative, such as 'lognormal' with the same mean and sd."
    )
    assert_plain(issue)


@pytest.mark.parametrize(
    ("mean", "reported"),
    [
        ("2 min", True),  # 2.3% below zero: reported since #69 (it was the old boundary)
        ("2.32 min", True),  # 1.02%
        ("2.33 min", False),  # 0.99%
        ("3 min", False),
    ],
)
def test_w202_more_than_one_percent_below_zero_is_reported(mean: str, reported: bool) -> None:
    """#69 (M2-1): a `normal` with more than about 1% of its samples below zero warns; the
    boundary is `mean` = 2.326 times `sd`, where Φ(-mean/sd) = 1%."""
    document = with_service({"dist": "normal", "mean": mean, "sd": "1 min"})
    assert bool(clipping_issues(built(document))) is reported


def test_w202_in_every_setting_that_holds_a_distribution() -> None:
    normal = {"dist": "normal", "mean": "1 min", "sd": "1 min"}
    document = coffee()
    document["components"][0]["params"]["interarrival"] = normal
    document["components"].append(
        block(
            "breakdowns",
            "failure",
            target="till",
            time_to_failure=normal,
            time_to_repair=exponential("1 min"),
        )
    )
    issues = clipping_issues(built(document))
    assert codes(issues) == [
        ("W202", "/components/0/params/interarrival"),
        ("W202", "/components/3/params/time_to_failure"),
    ]
    assert [issue.component for issue in issues] == ["arrivals", "breakdowns"]


def test_w202_a_parameter_fed_sd_in_a_scenario() -> None:
    document = with_service({"dist": "normal", "mean": "3 min", "sd": {"$param": "spread"}})
    document["parameters"]["spread"] = {
        "value": "1 min",
        "type": "quantity",
        "min": "1 min",
        "max": "5 min",
    }
    assert clipping_issues(built(document)) == []  # the search range is not checked
    with_scenarios(document, {"id": "wide", "set": {"spread": "2 min"}})
    (issue,) = clipping_issues(built(document))
    assert issue.message.startswith(
        "The 'normal' distribution in the 'service' setting of 'till' has a 'mean' (3 min) "
        "and an 'sd' (2 min) in scenario 'wide' of experiment 'base' that put about"
    )


@pytest.mark.parametrize(
    "service",
    [
        {"dist": "normal", "mean": "1 min", "sd": "0 s"},  # E160
        {"dist": "normal", "mean": "1 min", "sd": {"$param": "tills"}},  # E152
        {"dist": "normal", "mean": {"$param": "nothing"}, "sd": "1 min"},  # E150
        {"dist": "lognormal", "mean": "1 min", "sd": "5 min"},
    ],
)
def test_w202_not_for_an_unusable_normal_or_another_distribution(service: dict[str, Any]) -> None:
    assert clipping_issues(built(with_service(service))) == []


def test_w202_a_normal_with_a_negative_mean_clips_most_samples() -> None:
    document = with_service({"dist": "normal", "mean": "-1 min", "sd": "1 min"})
    (issue,) = clipping_issues(built(document))
    assert "that put about 84% of its samples below zero" in issue.message


def test_w202_a_clipped_mean_beyond_the_range_of_a_float_is_shown_in_words() -> None:
    """Review of PR #10: valid fields whose clipped mean overflows a float."""
    document = with_service({"dist": "normal", "mean": "1.7e308 s", "sd": "1.7e308 s"})
    (issue,) = clipping_issues(built(document))
    assert issue.message.endswith("which raises its mean to a very long time.")
    assert_plain(issue)
    assert [item.code for item in load_document(document).issues] == ["W202"]


# --- W203: a failure on a server of capacity above 1 (#84; D13, M4-34) ------------------------


@pytest.mark.parametrize("capacity", [2, 5])
def test_w203_a_failure_on_a_server_of_capacity_above_1(capacity: int) -> None:
    document = coffee()
    document["components"][1]["params"]["capacity"] = capacity
    document["components"].append(breakdowns("8 h", "30 min"))
    (issue,) = failure_capacity_issues(built(document))
    assert (issue.code, issue.path, issue.component) == (
        "W203",
        "/components/3/params/target",
        "breakdowns",
    )
    assert issue.severity == "warning"
    assert issue.message == (
        f"The 'target' of failure 'breakdowns' is 'till', whose 'capacity' is {capacity}: a "
        "failure takes one unit down at a time, so the other units keep working while it is "
        "down."
    )
    assert issue.hint == (
        "To have each unit fail on its own, set the failure's 'per_unit' to true."
    )
    assert_plain(issue)


def test_w203_a_failure_on_a_server_of_capacity_1_is_not_reported() -> None:
    document = coffee()
    document["components"].append(breakdowns("8 h", "30 min"))
    assert failure_capacity_issues(built(document)) == []


def test_w203_names_the_first_scenario_that_raises_the_capacity() -> None:
    document = coffee()
    document["components"].append(breakdowns("8 h", "30 min"))
    document["parameters"]["tills"]["max"] = 3
    document["experiments"][0]["scenarios"] = [
        {"id": "one", "set": {"tills": 1}},
        {"id": "two", "set": {"tills": 2}},
    ]
    (issue,) = failure_capacity_issues(built(document))
    assert "'capacity' is 2 in scenario 'two' of experiment 'base':" in issue.message


# --- W206: a capacity and its shifts that do not match (#803) ------------------------------------


def oven(capacity: int, *shifts: int, kind: str = "server") -> dict[str, Any]:
    """The bakery of #803: a 25 min oven, loads every 24 min, ``shifts`` of 8 h from 6 h."""
    document = with_service({"dist": "constant", "value": "25 min"})
    till = document["components"][1]["params"]
    document["components"][0]["params"]["interarrival"] = {"dist": "constant", "value": "24 min"}
    till["capacity"] = capacity
    target = "till"
    if kind == "resource_pool":
        till["pool"] = target = "bakers"
        pool = {"id": target, "type": kind, "params": {"capacity": capacity}}
        document["components"].append(pool)
    start = 6 if len(shifts) < 3 else 0
    spans = [
        {"start": f"{start + 8 * at} h", "end": f"{start + 8 + 8 * at} h", "capacity": units}
        for at, units in enumerate(shifts)
    ]
    rota = {"id": "rota", "type": "schedule", "params": {"target": target, "shifts": spans}}
    document["components"].append(rota)
    return document


@pytest.mark.parametrize(("kind", "name"), [("server", "till"), ("resource_pool", "bakers")])
def test_w206_a_unit_no_shift_puts_to_work(kind: str, name: str) -> None:
    (issue,) = shift_capacity_issues(built(oven(2, 1, 0, kind=kind)))
    at = 4 if kind == "resource_pool" else 3
    assert codes([issue]) == [("W206", f"/components/{at}/params/shifts")]
    assert issue.component == "rota"
    assert issue.message == (
        f"The 'capacity' of '{name}' is 2, but the 'shifts' of schedule 'rota' put at most 1 to "
        "work, so the rest never work."
    )
    assert issue.hint == f"Raise the 'capacity' of the shifts, or lower that of '{name}'."
    assert_plain(issue)


def test_w206_a_shift_that_asks_for_more_than_there_is() -> None:
    (issue,) = shift_capacity_issues(built(oven(1, 1, 2)))
    assert issue.message == (
        "One of the 'shifts' of schedule 'rota' asks for 2, but the 'capacity' of 'till' is 1, "
        "so only 1 can work."
    )
    assert issue.hint == "Raise the 'capacity' of 'till', or lower that of the shift."
    assert_plain(issue)


def test_w206_tells_large_numbers_apart() -> None:
    (issue,) = shift_capacity_issues(built(oven(10001, 10000)))
    assert "'till' is 10001, but the 'shifts' of schedule 'rota' put at most 10000" in issue.message


@pytest.mark.parametrize("shifts", [(2,), (1, 2), (2, 0)])
def test_w206_is_silent_when_the_fullest_shift_uses_every_unit(shifts: tuple[int, ...]) -> None:
    assert shift_capacity_issues(built(oven(2, *shifts))) == []


def test_w206_a_schedule_without_shifts() -> None:
    (issue,) = shift_capacity_issues(built(oven(2)))
    assert "put at most 0 to work" in issue.message
    assert issue.hint == "Add a shift to schedule 'rota'."
    assert_plain(issue)


def test_w206_is_silent_for_numbers_beyond_a_float() -> None:
    """E123 names them."""
    assert shift_capacity_issues(built(oven(10**400, 10**401))) == []


def test_w206_names_the_scenario_that_raises_one_number_alone() -> None:
    document = oven(1, 1)
    document["components"][1]["params"]["capacity"] = {"$param": "tills"}
    document["parameters"]["tills"]["max"] = 3
    document["experiments"][0]["scenarios"] = [
        {"id": "one", "set": {"tills": 1}},
        {"id": "two", "set": {"tills": 2}},
    ]
    (issue,) = shift_capacity_issues(built(document))
    assert "put at most 1 to work in scenario 'two' of experiment 'base', so" in issue.message


def test_w206_leaves_what_an_error_reports() -> None:
    """A target that is no server or pool, and a second schedule on one (E125)."""
    document = oven(2, 1)
    document["components"][3]["params"]["target"] = "exit"
    assert shift_capacity_issues(built(document)) == []
    document = oven(2, 1)
    document["components"].append({**document["components"][3], "id": "other"})
    assert shift_capacity_issues(built(document)) == []


@pytest.mark.parametrize(
    ("capacity", "shifts", "start"),
    [
        (1, (2,), "Raise the 'capacity' of 'till', shorten"),
        (
            2,
            (1, 2),
            "Raise the 'capacity' of the shifts in schedule 'rota' that are below 2, make the "
            "shifts longer, shorten",
        ),
        (
            1,
            (1,),
            "Raise the 'capacity' of 'till' and of the shifts in schedule 'rota' together, "
            "make the shifts longer, shorten",
        ),
        (
            1,
            (1, 1, 1),  # the whole day: a shift cannot be longer
            "Raise the 'capacity' of 'till' and of the shifts in schedule 'rota' together, shorten",
        ),
        (1, (), "Add a shift to schedule 'rota', shorten"),
    ],
)
@pytest.mark.parametrize("kind", ["server", "resource_pool"])
def test_w201_advises_the_setting_that_holds_the_block_back(
    kind: str, capacity: int, shifts: tuple[int, ...], start: str
) -> None:
    """#803: raising the smaller number helps; the larger one alone changes nothing."""
    document = oven(capacity, *shifts, kind=kind)
    document["components"][0]["params"]["interarrival"]["value"] = "10 min"
    name = "till" if kind == "server" else "bakers"
    issue = next(item for item in load_issues(built(document)) if item.component == name)
    assert issue.hint.startswith(start.replace("'till'", f"'{name}'"))
    assert_plain(issue)


# --- W204: a process model with no blocks (#95; owner decision #188, option A) -----------------


def test_w204_a_process_model_with_no_blocks() -> None:
    document = coffee()
    document["components"] = []
    document["connections"] = []
    document["experiments"][0].pop("metrics", None)
    [issue] = empty_model_issues(built(document))
    assert issue.code == "W204"
    assert issue.path == "/components"
    assert issue.component is None
    assert "no blocks" in issue.message
    assert "source" in issue.hint


def test_w204_not_for_a_model_with_a_block_or_a_plan() -> None:
    assert empty_model_issues(built(coffee())) == []
    plan = ROOT / "templates" / "product_mix" / "model.json"
    result = load_document(json.loads(plan.read_text(encoding="utf-8")))
    assert result.model is not None
    assert empty_model_issues(result.model) == []
