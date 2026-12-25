"""The ``agent`` types and their checks (spec 5 "Agent-based models"; #439)."""

import copy
from typing import Any

import pytest

from ithax.model.catalogue import AGENT_TYPES, STEPPED_STATISTICS, component_metrics
from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.model import Model, ParamRef
from ithax.model.units import Quantity
from ithax.model.validation import InstalledEngine

ENGINES = (InstalledEngine("mesa", ("agent",)),)


def sir() -> dict[str, Any]:
    return {
        "format_version": "0.17",
        "meta": {"name": "SIR"},
        "domain": "agent",
        "parameters": {"beta": {"type": "quantity", "unit": "1/d", "value": "0.5 1/d"}},
        "components": [
            {
                "id": "people",
                "type": "population",
                "params": {
                    "count": 100,
                    "states": ["susceptible", "infected", "recovered"],
                    "initial": {"susceptible": 95, "infected": 5},
                },
            },
            {
                "id": "infection",
                "type": "transition",
                "params": {
                    "population": "people",
                    "from": "susceptible",
                    "to": "infected",
                    "rate": {"$param": "beta"},
                    "contact": "infected",
                },
            },
            {
                "id": "recovery",
                "type": "transition",
                "params": {
                    "population": "people",
                    "from": "infected",
                    "to": "recovered",
                    "rate": "0.25 1/d",
                },
            },
        ],
        "experiments": [
            {"id": "base", "length": "10 d", "time_step": "0.1 d", "replications": 3, "seed": 7}
        ],
    }


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document, engines=ENGINES).issues)


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues(document)]


def model(document: dict[str, Any]) -> Model:
    result = load_document(document, engines=ENGINES)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    return result.model


def test_an_agent_model_loads_with_its_rates_in_si() -> None:
    loaded = model(sir())
    people, infection, recovery = loaded.components
    assert people.settings["count"] == 100
    assert people.settings["states"] == ("susceptible", "infected", "recovered")
    assert infection.settings["rate"] == ParamRef("beta")
    assert infection.settings["contact"] == "infected"
    rate = recovery.settings["rate"]
    assert isinstance(rate, Quantity)
    assert rate.magnitude == pytest.approx(0.25 / 86_400)


def test_a_population_measures_each_of_its_states() -> None:
    people = model(sir()).components[0]
    names = component_metrics(AGENT_TYPES["population"], people.settings)
    assert "susceptible.final" in names
    assert "recovered.time_of_max" in names
    assert len(names) == 3 * len(STEPPED_STATISTICS)


def test_an_objective_on_a_state_loads_and_one_on_another_name_is_e174() -> None:
    document = sir()
    document["objectives"] = [{"id": "few", "sense": "minimize", "metric": "people.infected.max"}]
    assert issues(document) == []
    document["objectives"][0]["metric"] = "people.dead.max"
    assert [code for code, _ in codes(document)] == ["E174"]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (
            lambda d: d["components"][0]["params"]["initial"].update(infected=4),
            [("E402", "/components/0/params/initial")],
        ),
        (
            lambda d: d["components"][0]["params"]["initial"].update(dead=0),
            [("E402", "/components/0/params/initial/dead")],
        ),
        (
            lambda d: d["components"][1]["params"].update(contact="dead"),
            [("E402", "/components/1/params/contact")],
        ),
        (
            lambda d: d["components"][2]["params"].update(to="gone"),
            [("E402", "/components/2/params/to")],
        ),
        (
            lambda d: d["components"][0]["params"]["states"].append("infected"),
            [("E110", "/components/0/params/states/3")],
        ),
        (
            lambda d: d["components"][0]["params"]["states"].append("Dead"),
            [("E111", "/components/0/params/states/3")],
        ),
        (
            lambda d: d["components"][1]["params"].update(population="nobody"),
            [("E124", "/components/1/params/population")],
        ),
        # Review of PR #500: states left empty raised IndexError; each setting below
        # killed a surviving mutant.
        (
            lambda d: d["components"][0]["params"].update(states=[], initial={}),
            [("E123", "/components/0/params/states")],
        ),
        (
            lambda d: d["components"][2]["params"].update({"from": "gone"}),
            [("E402", "/components/2/params/from")],
        ),
        (
            lambda d: (
                d["parameters"].update(n={"type": "integer", "value": 5}),
                d["components"][0]["params"].update(count={"$param": "n"}),
            ),
            [("E123", "/components/0/params/count")],
        ),
    ],
)
def test_the_agent_checks(change: Any, expected: list[tuple[str, str]]) -> None:
    document = copy.deepcopy(sir())
    change(document)
    assert codes(document) == expected


def test_a_rate_that_is_a_time_is_e140() -> None:
    document = sir()
    document["components"][2]["params"]["rate"] = "4 d"
    assert [code for code, _ in codes(document)] == ["E140"]


def test_a_search_is_not_allowed_in_an_agent_experiment() -> None:
    document = sir()
    document["experiments"][0]["search"] = {}
    assert ("E100", "/experiments/0/search") in codes(document)


def test_a_population_of_no_agents_is_e123() -> None:
    """The catalogue's minimum of 1 for 'count' holds in the agent domain: range_issues is
    applied to stepped models (#439)."""
    document = sir()
    document["components"][0]["params"].update(count=0, initial={"susceptible": 0})
    assert ("E123", "/components/0/params/count") in codes(document)


def test_a_negative_initial_count_is_e123() -> None:
    """Review of PR #500: the minimum of 0 for each count in 'initial' was untested."""
    document = sir()
    document["components"][0]["params"]["initial"].update(infected=-1)
    assert ("E123", "/components/0/params/initial/infected") in codes(document)


@pytest.mark.parametrize("where", ["parameter", "scenario"])
def test_a_negative_rate_through_a_parameter_is_e123(where: str) -> None:
    """Review of PR #500: a rate parameter was checked as a time, so its range check was
    skipped and a negative rate loaded clean; ``_fits`` now takes the dimension from
    every caller."""
    document = sir()
    if where == "parameter":
        document["parameters"]["beta"]["value"] = "-1 1/d"
    else:
        document["experiments"][0]["scenarios"] = [{"id": "neg", "set": {"beta": "-1 1/d"}}]
    assert codes(document) == [("E123", "/components/1/params/rate")]


# --- W207: a step that is long for the rates (#806) ------------------------------------


def fast(step: str = "1 d", beta: str = "1.5 1/d") -> dict[str, Any]:
    document = sir()
    document["parameters"]["beta"]["value"] = beta
    document["experiments"][0]["time_step"] = step
    return document


@pytest.mark.parametrize(
    ("beta", "step", "reach", "suggested"),
    [
        ("1.5 1/d", "1 d", "1.5", "0.05 d"),
        ("1.01 1/d", "0.1 d", "0.101", "0.05 d"),
        ("1 1/h", "1 h", "1", "0.1 h"),
        ("1 1/min", "1 d", "1440", "4.32 s"),
        ("6.275 1/s", "1 d", "5.422e+05", "0.00864 s"),
    ],
)
def test_a_step_that_is_long_for_the_rates_warns_with_a_shorter_one(
    beta: str, step: str, reach: str, suggested: str
) -> None:
    [issue] = issues(fast(step, beta))
    assert (issue.code, issue.severity, issue.component) == ("W207", "warning", None)
    assert issue.path == "/experiments/0/time_step"
    assert f"'susceptible' of 'people' ('infection') times the step can reach {reach}," in (
        issue.message
    )
    assert issue.hint == f"Use a 'time_step' of {suggested} or shorter."
    assert codes(fast(suggested, beta)) == []


def test_a_rate_times_the_step_of_a_tenth_does_not_warn() -> None:
    assert codes(fast("0.1 d", "1 1/d")) == []
    assert codes(fast("0.1 d", "1.0009 1/d")) == []  # shown as 0.1, so not "above 0.1"


def test_the_rates_out_of_one_state_add_up_and_a_move_to_itself_does_not_count() -> None:
    document = fast("0.1 d", "0.6 1/d")
    again = copy.deepcopy(document["components"][1])
    again["id"] = "vaccination"
    again["params"].update(to="recovered", rate="0.6 1/d")
    document["components"].append(again)
    [issue] = issues(document)
    assert "('infection' and 'vaccination') times the step can reach 0.12" in issue.message
    again["params"]["to"] = "susceptible"
    assert codes(document) == []


def test_the_step_is_judged_in_every_scenario_that_runs() -> None:
    document = fast("0.1 d", "0.5 1/d")
    document["experiments"][0]["scenarios"] = [
        {"id": "mild", "set": {}},
        {"id": "severe", "set": {"beta": "3 1/d"}},
    ]
    [issue] = issues(document)
    assert "rates in scenario 'severe'" in issue.message and "can reach 0.3" in issue.message


def leaving(*extra: dict[str, Any]) -> dict[str, Any]:
    """``fast`` with more ways out of ``susceptible``, each 0.6 a day at a step of 0.1 d."""
    document = fast("0.1 d", "0.6 1/d")
    first = document["components"][1]
    for number, change in enumerate(extra):
        again = copy.deepcopy(first)
        again["id"] = f"way_{number}"
        again["params"] |= {"rate": "0.6 1/d", **change}
        document["components"].append(again)
    return document


def test_contacts_with_different_states_do_not_add_up() -> None:
    """Review of #806: the shares of one population add up to 1, so only one can be whole."""
    assert codes(leaving({"contact": "recovered"})) == []
    document = leaving({"contact": "recovered"}, {"contact": "recovered", "rate": "0.7 1/d"})
    [issue] = issues(document)
    assert "('way_0' and 'way_1') times the step can reach 0.13" in issue.message


def test_a_message_names_three_transitions_and_counts_the_rest() -> None:
    [issue] = issues(leaving(*[{}] * 1_200))
    assert "('infection', 'way_0', 'way_1' and 1,198 more)" in issue.message


def test_a_scenario_that_slows_the_fastest_state_leaves_the_next() -> None:
    document = fast("0.1 d", "3 1/d")
    document["components"][2]["params"]["rate"] = "2 1/d"
    document["experiments"][0]["scenarios"] = [{"id": "mild", "set": {"beta": "0.1 1/d"}}]
    [issue] = issues(document)
    assert "'infected' of 'people' ('recovery') times the step can reach 0.2" in issue.message


def test_a_model_whose_agents_never_move_does_not_warn() -> None:
    document = fast("1 d")
    for item in document["components"][1:]:
        item["params"]["to"] = item["params"]["from"]
    assert codes(document) == []
