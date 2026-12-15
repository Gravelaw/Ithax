"""Chain files (spec 5 "Combining engines"; #443).

A chain is a model file with ``domain: "chain"`` holding its members, each an ordinary
model file, and the links that pass a metric of one into a parameter of another.
"""

import copy
import json
import time
from pathlib import Path
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.loading.chain import _order
from ithax.model.model import ChainLink, Model
from ithax.model.schema import newer_minor
from ithax.model.validation import InstalledEngine

ROOT = Path(__file__).resolve().parents[2]
ENGINES = (
    InstalledEngine("pysd", ("system_dynamics",)),
    InstalledEngine("simpy", ("process",)),
)
COFFEE: dict[str, Any] = json.loads((ROOT / "examples" / "coffee_shop.json").read_text("utf-8"))


def cafe() -> dict[str, Any]:
    """The coffee shop, its mean service time a parameter."""
    document = copy.deepcopy(COFFEE)
    document["format_version"] = "0.17"
    document["parameters"]["service"] = {"type": "quantity", "value": "1.5 min"}
    document["parameters"]["share"] = {"type": "number", "value": 0.5}
    document["components"][1]["params"]["service"]["mean"] = {"$param": "service"}
    return document


def learning() -> dict[str, Any]:
    """A system dynamics model whose ``service_time`` falls with experience."""
    return {
        "format_version": "0.17",
        "meta": {"name": "Learning"},
        "domain": "system_dynamics",
        "time_unit": "d",
        "parameters": {"pace": {"type": "number", "value": 1}},
        "components": [
            {"id": "experience", "type": "stock", "params": {"initial": "0"}},
            {
                "id": "practice",
                "type": "flow",
                "params": {"from": None, "to": "experience", "rate": "$pace"},
            },
            {
                "id": "service_time",
                "type": "auxiliary",
                "params": {"equation": "1 + 1.5 * exp(-experience / 30)"},
            },
        ],
        "experiments": [{"id": "base", "length": "90 d", "time_step": "0.25 d"}],
    }


def chain(*links: dict[str, Any]) -> dict[str, Any]:
    return {
        "format_version": "0.18",
        "meta": {"name": "Learning cafe"},
        "domain": "chain",
        "models": [
            {"id": "learning", "experiment": "base", "model": learning()},
            {"id": "cafe", "experiment": "base", "model": cafe()},
        ],
        "links": list(links)
        or [link("learning", "service_time.value.final", "cafe", "service", unit="min")],
    }


def link(source: str, metric: str, target: str, parameter: str, **more: Any) -> dict[str, Any]:
    return {
        "from": {"model": source, "metric": metric},
        "to": {"model": target, "parameter": parameter},
        **more,
    }


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document, engines=ENGINES).issues)


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues(document)]


def model(document: dict[str, Any]) -> Model:
    result = load_document(document, engines=ENGINES)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    return result.model


def test_a_system_model_feeding_a_process_model_loads() -> None:
    loaded = model(chain())
    assert loaded.domain == "chain"
    assert loaded.chain is not None
    assert [member.id for member in loaded.chain.members] == ["learning", "cafe"]
    assert loaded.chain.members[0].model.domain == "system_dynamics"
    assert loaded.chain.members[1].experiment == "base"
    [only] = loaded.chain.links
    assert (only.source, only.metric, only.target, only.parameter, only.unit) == (
        "learning",
        "service_time.value.final",
        "cafe",
        "service",
        "min",
    )
    assert loaded.chain.order == ("learning", "cafe")


def test_members_run_after_what_they_take_values_from() -> None:
    document = chain()
    document["models"].reverse()
    assert model(document).chain.order == ("learning", "cafe")  # type: ignore[union-attr]


def test_a_member_s_issues_are_at_its_place_in_the_chain() -> None:
    document = chain()
    document["models"][1]["model"]["components"][1]["params"]["capacity"] = {"$param": "nope"}
    assert codes(document) == [("E150", "/models/1/model/components/1/params/capacity")]


@pytest.mark.parametrize(
    ("metric", "target", "unit", "fits"),
    [
        ("service_time.value.final", "service", "min", True),  # a plain number read in min
        ("service_time.value.final", "service", None, False),  # a plain number, no unit
        ("service_time.value.final", "share", None, True),  # a plain number to a number
        ("service_time.value.final", "share", "min", False),  # a unit for a number
        ("service_time.value.time_of_max", "service", None, True),  # a time to a time
        ("service_time.value.time_of_max", "service", "min", False),  # it has its own unit
        ("service_time.value.final", "service", "1/h", False),  # a rate for a time
        ("service_time.value.final", "service", "week", False),  # not a unit
    ],
)
def test_e152_a_link_whose_metric_does_not_fit_its_parameter(
    metric: str, target: str, unit: str | None, fits: bool
) -> None:
    more = {} if unit is None else {"unit": unit}
    found = codes(chain(link("learning", metric, "cafe", target, **more)))
    assert (found == []) is fits, found
    if not fits:
        assert [code for code, _ in found] == ["E152"]


def test_e152_an_integer_parameter_takes_no_mean() -> None:
    found = codes(chain(link("learning", "service_time.value.final", "cafe", "tills")))
    assert found == [("E152", "/links/0/to/parameter")]


@pytest.mark.parametrize(
    ("change", "path"),
    [
        (lambda c: c["links"][0]["from"].update(model="nowhere"), "/links/0/from/model"),
        (lambda c: c["links"][0]["to"].update(model="nowhere"), "/links/0/to/model"),
        (
            lambda c: c["links"][0]["from"].update(metric="service_time.value.median"),
            "/links/0/from/metric",
        ),
        (lambda c: c["links"][0]["from"].update(metric="till.utilization"), "/links/0/from/metric"),
        (lambda c: c["links"][0]["to"].update(parameter="nope"), "/links/0/to/parameter"),
        (lambda c: c["links"].append(copy.deepcopy(c["links"][0])), "/links/1/to/parameter"),
        (lambda c: c["models"][1].update(experiment="nope"), "/models/1/experiment"),
        (lambda c: c["models"][0]["model"].update(domain="chain"), "/models/0/model/domain"),
    ],
)
def test_e422_what_the_chain_lacks(change: Any, path: str) -> None:
    document = chain()
    change(document)
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E422", path)]


def test_e421_a_cycle_names_its_members() -> None:
    document = chain(
        link("learning", "service_time.value.final", "cafe", "service", unit="min"),
        link("cafe", "till.utilization", "learning", "pace"),
    )
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E421", "/links")]
    assert "'learning' → 'cafe' → 'learning'" in found[0].message or (
        "'cafe' → 'learning' → 'cafe'" in found[0].message
    )


def test_e421_a_member_feeding_itself() -> None:
    document = chain(link("cafe", "till.utilization", "cafe", "share"))
    assert codes(document) == [("E421", "/links")]


@pytest.mark.parametrize(("member_id", "code"), [("Learning", "E111"), ("cafe", "E110")])
def test_member_ids_are_identifiers_given_once(member_id: str, code: str) -> None:
    document = chain()
    document["models"][0]["id"] = member_id
    document["links"] = []
    assert [found for found, _ in codes(document)] == [code]


def test_a_chain_holds_no_model_keys_and_needs_its_own() -> None:
    document = chain()
    document["components"] = []
    del document["links"]
    assert codes(document) == [("E100", "/components"), ("E100", "/links")]


def test_a_chain_in_an_older_minor_is_e100_at_domain() -> None:
    document = chain()
    document["format_version"] = "0.17"
    assert codes(document) == [("E100", "/domain")]
    assert newer_minor(document) == "18"


def test_e422_an_upstream_experiment_of_several_scenarios() -> None:
    document = chain()
    document["models"][0]["model"]["experiments"][0]["scenarios"] = [
        {"id": "slow", "set": {"pace": 0.5}},
        {"id": "fast", "set": {"pace": 2}},
    ]
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E422", "/links/0/from/model")]
    assert "which has 2 scenarios" in found[0].message


def test_e422_a_downstream_scenario_that_sets_the_linked_parameter() -> None:
    document = chain()
    document["models"][1]["model"]["experiments"][0]["scenarios"] = [
        {"id": "quick", "set": {"service": "1 min"}}
    ]
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E422", "/links/0/to/parameter")]
    assert "also set by its scenario 'quick'" in found[0].message


# --- the first review of PR #495 ---------------------------------------------------------


@pytest.mark.parametrize("unit", [[], {}, ["min"], 5, True, None])
def test_e152_a_link_unit_that_is_not_text(unit: object) -> None:
    """P1 4914732537: a ``unit`` of [] or {} made the loader raise TypeError; ``null`` is a
    value too, not the key left out (second review)."""
    document = chain(link("cafe", "till.utilization", "learning", "pace", unit=unit))
    assert codes(document) == [("E152", "/links/0/unit")]


def test_e422_a_link_to_an_unknown_member_when_none_loaded() -> None:
    """P1 4914732547: the hint listed the members that loaded, and none had, so ``_words``
    of an empty list raised IndexError."""
    document = chain(link("nowhere", "x.value.final", "elsewhere", "share"))
    for member in document["models"]:
        member["model"]["components"] = 5
    found = issues(document)
    assert ("E422", "/links/0/from/model") in [(issue.code, issue.path) for issue in found]
    assert "none of them loaded" in found[-1].hint


def test_e422_an_upstream_experiment_with_a_search() -> None:
    """P2 4914732581: a search gives a value for each candidate, not one value."""
    document = chain(link("cafe", "till.utilization", "learning", "pace"))
    cafe_model = document["models"][1]["model"]
    cafe_model["objectives"] = [{"id": "wait", "metric": "till.wait.mean", "sense": "minimize"}]
    cafe_model["experiments"][0]["search"] = {"objective": "wait", "budget": 5}
    assert codes(document) == [("E422", "/links/0/from/model")]


def test_e422_a_downstream_search_that_varies_the_linked_parameter() -> None:
    """P2 4914732581: the search sets the parameter for each candidate, replacing the
    linked value; by default it varies every parameter with a min and a max."""
    document = chain()
    cafe_model = document["models"][1]["model"]
    cafe_model["parameters"]["service"].update(min="1 min", max="2 min")
    cafe_model["objectives"] = [{"id": "wait", "metric": "till.wait.mean", "sense": "minimize"}]
    cafe_model["experiments"][0]["search"] = {"objective": "wait", "budget": 5}
    assert codes(document) == [("E422", "/links/0/to/parameter")]


def test_ordering_three_thousand_members_is_linear() -> None:
    """P2 4914732575: the order was found by a cubic scan, 69 s for 3,000 members; Kahn's
    algorithm takes milliseconds, ties in file order."""
    count = 3000
    members = [f"m{index}" for index in range(count)]
    links = [
        ChainLink(members[index + 1], "x.value.final", members[index], "p", None)
        for index in range(count - 1)
    ]
    started = time.perf_counter()
    order = _order(members, links)
    assert time.perf_counter() - started < 1.0
    assert order == tuple(reversed(members))
    assert _order(["b", "a", "c"], []) == ("b", "a", "c")


def test_a_chain_with_no_models_loads_with_w204() -> None:
    """Review of #529: a new chain project starts with no models, and a run of it has
    nothing to run, so it warns as an empty process model does; a chain with one model
    does not."""
    empty = {"format_version": "0.18", "meta": {"name": "C"}, "domain": "chain"}
    loaded = load_document({**empty, "models": [], "links": []})
    assert loaded.model is not None
    assert [(issue.code, issue.path, issue.severity) for issue in loaded.issues] == [
        ("W204", "/models", "warning")
    ]
    cafe = json.loads(
        (Path(__file__).resolve().parents[2] / "examples" / "coffee_shop.json").read_text()
    )
    one = {**empty, "models": [{"id": "a", "experiment": "base", "model": cafe}], "links": []}
    assert [issue.code for issue in load_document(one).issues if issue.code == "W204"] == []
