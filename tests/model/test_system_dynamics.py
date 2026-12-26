"""System dynamics stocks, flows and auxiliaries (spec 5 "System dynamics"; #438).

No adapter handles ``system_dynamics`` until #440, so these tests name an engine for it;
the issue-code fixtures for E403 to E405 join with the adapter.
"""

import copy
from typing import Any

import pytest

from ithax.model.catalogue import PROCESS_TYPES, SYSTEM_DYNAMICS_TYPES
from ithax.model.domain import component_types, domains
from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.model.validation import InstalledEngine
from ithax.model.validation.system_dynamics import expressions_of

ENGINES = (InstalledEngine("pysd", ("system_dynamics",)),)

SIR: list[dict[str, Any]] = [
    {"id": "susceptible", "type": "stock", "params": {"initial": "$population - 1"}},
    {"id": "infected", "type": "stock", "params": {"initial": "1"}},
    {"id": "recovered", "type": "stock", "params": {"initial": "0"}},
    {
        "id": "total",
        "type": "auxiliary",
        "params": {"equation": "susceptible + infected + recovered"},
    },
    {
        "id": "infection",
        "type": "flow",
        "params": {
            "from": "susceptible",
            "to": "infected",
            "rate": "$beta * susceptible * infected / total",
        },
    },
    {
        "id": "recovery",
        "type": "flow",
        "params": {"from": "infected", "to": "recovered", "rate": "$gamma * infected"},
    },
]
PARAMETERS = {
    "population": {"type": "integer", "value": 1000},
    "beta": {"type": "number", "value": 0.5},
    "gamma": {"type": "number", "value": 0.25},
}


def document(components: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "format_version": "0.17",
        "meta": {"name": "SIR"},
        "domain": "system_dynamics",
        "time_unit": "d",
        "parameters": copy.deepcopy(PARAMETERS),
        "components": copy.deepcopy(SIR if components is None else components),
        "experiments": [{"id": "base", "length": "200 d", "time_step": "0.015625 d"}],
    }


def with_setting(index: int, key: str, value: Any) -> dict[str, Any]:
    found = document()
    found["components"][index]["params"][key] = value
    return found


def issues(found: dict[str, Any]) -> list[Issue]:
    return list(load_document(found, engines=ENGINES).issues)


def codes(found: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues(found)]


def model(found: dict[str, Any]) -> Model:
    result = load_document(found, engines=ENGINES)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    return result.model


def test_the_catalogue_has_the_three_types_and_their_measures() -> None:
    assert list(SYSTEM_DYNAMICS_TYPES) == ["stock", "flow", "auxiliary"]
    assert domains()["system_dynamics"].component_types == SYSTEM_DYNAMICS_TYPES
    for block in SYSTEM_DYNAMICS_TYPES.values():
        assert block.metrics == (
            "value.final",
            "value.max",
            "value.min",
            "value.time_of_max",
            "value.mean",
        )
        assert block.inputs == block.outputs == ()
    assert component_types()["flow"] == ("system_dynamics", SYSTEM_DYNAMICS_TYPES["flow"])
    assert component_types()["server"] == ("process", PROCESS_TYPES["server"])


def test_the_sir_model_loads_with_its_expressions() -> None:
    loaded = model(document())
    assert [item.type for item in loaded.components] == [
        "stock",
        "stock",
        "stock",
        "auxiliary",
        "flow",
        "flow",
    ]
    assert loaded.components[4].settings["rate"] == "$beta * susceptible * infected / total"
    assert set(expressions_of(loaded)) == {item.id for item in loaded.components}


def test_a_null_end_is_outside_the_model_and_left_out() -> None:
    loaded = model(with_setting(5, "to", None))
    assert "to" not in loaded.components[5].settings
    assert loaded.components[5].settings["from"] == "infected"


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("$beta * (susceptible", "at character 21: expected ')' but found the end of the text"),
        ("", "at character 1"),
        ("sqrt(infected)", "'sqrt' is not a function"),
    ],
)
def test_e404_an_expression_that_does_not_parse(text: str, fragment: str) -> None:
    found = issues(with_setting(4, "rate", text))
    assert [(issue.code, issue.path, issue.component) for issue in found] == [
        ("E404", "/components/4/params/rate", "infection")
    ]
    assert fragment in found[0].message
    assert "'rate' setting of 'infection'" in found[0].message


def test_e123_an_expression_that_is_not_text() -> None:
    assert codes(with_setting(3, "equation", 3)) == [("E123", "/components/3/params/equation")]


def test_e403_an_unknown_name() -> None:
    found = issues(with_setting(3, "equation", "susceptible + infected + removed"))
    assert [(issue.code, issue.path) for issue in found] == [
        ("E403", "/components/3/params/equation")
    ]
    assert "names 'removed', which is not a stock, flow or auxiliary" in found[0].message


def test_e150_and_e152_for_parameters_in_expressions() -> None:
    assert codes(with_setting(5, "rate", "$delta * infected")) == [
        ("E150", "/components/5/params/rate")
    ]
    found = document()
    found["parameters"]["gamma"] = {"type": "quantity", "value": "4 d"}
    [issue] = issues(found)
    assert (issue.code, issue.path) == ("E152", "/components/5/params/rate")
    assert "an expression takes plain numbers" in issue.message


def test_e405_a_loop_within_a_step_through_auxiliaries_and_flows() -> None:
    found = document()
    found["components"][3]["params"]["equation"] = "infection + 1"  # total needs infection
    [issue] = issues(found)
    assert (issue.code, issue.path) == ("E405", "/components/3/params/equation")
    assert "needs itself in each step: 'total' → 'infection' → 'total'" in issue.message
    assert issue.hint.startswith("Break the loop with a stock")


def test_a_flow_that_needs_itself_is_a_loop_and_stocks_break_loops() -> None:
    # recovery needs infected, a stock, whose flows need it: no loop in a step.
    assert codes(with_setting(5, "rate", "$gamma * infected + 0 * recovery")) == [
        ("E405", "/components/5/params/rate")
    ]
    assert codes(document()) == []


def test_e405_a_loop_through_initial_values_stocks_included() -> None:
    found = with_setting(0, "initial", "total - 1")  # total needs susceptible
    [issue] = issues(found)
    assert (issue.code, issue.path) == ("E405", "/components/0/params/initial")
    assert "before the first step: 'susceptible' → 'total' → 'susceptible'" in issue.message


def test_an_initial_value_may_name_other_stocks_in_order() -> None:
    assert codes(with_setting(1, "initial", "recovered + 1")) == []


def test_a_loop_outside_the_initial_graph_is_not_an_initial_loop() -> None:
    # Two auxiliaries feeding each other, named by no initial: only the in-step loop.
    components = copy.deepcopy(SIR)
    components += [
        {"id": "a", "type": "auxiliary", "params": {"equation": "b"}},
        {"id": "b", "type": "auxiliary", "params": {"equation": "a"}},
    ]
    assert codes(document(components)) == [("E405", "/components/6/params/equation")]


@pytest.mark.parametrize("word", ["time", "min", "max", "exp", "ln", "abs", "if_then_else"])
def test_e112_time_and_function_names_are_reserved(word: str) -> None:
    components = copy.deepcopy(SIR)
    components.append({"id": word, "type": "auxiliary", "params": {"equation": "1"}})
    found = issues(document(components))
    assert [(issue.code, issue.path) for issue in found] == [("E112", "/components/6/id")]
    assert "in expressions" in found[0].message


def test_e124_a_flow_end_that_is_not_a_stock() -> None:
    found = issues(with_setting(4, "to", "total"))
    assert [(issue.code, issue.path) for issue in found] == [("E124", "/components/4/params/to")]
    assert "which is an auxiliary; it must name a stock" in found[0].message
    assert codes(with_setting(4, "to", "nowhere")) == [("E124", "/components/4/params/to")]


def test_e122_e121_e120_for_settings_and_types() -> None:
    found = document()
    del found["components"][4]["params"]["from"]
    assert codes(found) == [("E122", "/components/4/params/from")]
    assert codes(with_setting(3, "colour", "red")) == [("E121", "/components/3/params/colour")]
    found = document()
    found["components"][0]["type"] = "server"
    assert codes(found) == [("E120", "/components/0/type")]
