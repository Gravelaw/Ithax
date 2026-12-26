"""The meaning pass's table (``ithax.model.validation.passes``; #437, review of #456).

Four Codex findings on #456 were one class: a check that process models get, silently not
run for a stepped model. These tests hold the table to the code: every public group of
checks is a row; a stepped model runs exactly the applied rows; each applied row reports
its code for a file of each stepped domain; each exempt row gives its reason.
"""

import importlib
import inspect
import pkgutil
from collections.abc import Callable
from typing import Any

import pytest

import ithax.model.validation as validation
from ithax.model.catalogue import STEPPED_DOMAINS
from ithax.model.data import DataIndex
from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.model.validation import APPLIED, PASSES, InstalledEngine, Pass, meaning_pass

ENGINES = (InstalledEngine("pysd", ("system_dynamics",)), InstalledEngine("mesa", ("agent",)))


def system_dynamics() -> dict[str, Any]:
    return {
        "format_version": "0.17",
        "meta": {"name": "SIR"},
        "domain": "system_dynamics",
        "time_unit": "d",
        "components": [],
        "experiments": [{"id": "base", "length": "200 d", "time_step": "0.015625 d"}],
    }


def agent() -> dict[str, Any]:
    document = system_dynamics()
    document["domain"] = "agent"
    del document["time_unit"]
    document["experiments"][0]["time_step"] = "0.1 d"
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document, engines=ENGINES).issues)


def model(document: dict[str, Any]) -> Model:
    result = load_document(document, engines=ENGINES)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    return result.model


#: Public ``*_issues`` functions that are not groups of the meaning pass, and why.
NOT_IN_THE_PASS = {
    "engine_issues": "E102: the loader runs it before building (spec 1 'Top-level keys')",
    "value_issues": "a subset of the rows, run on a model of only the blocks that built (#92)",
}

DOCUMENTS: dict[str, Callable[[], dict[str, Any]]] = {
    "system_dynamics": system_dynamics,
    "agent": agent,
}


def _public_groups() -> set[str]:
    found: set[str] = set()
    for module in pkgutil.iter_modules(validation.__path__):
        loaded = importlib.import_module(f"ithax.model.validation.{module.name}")
        for name, value in vars(loaded).items():
            own = inspect.isfunction(value) and value.__module__ == loaded.__name__
            if own and name.endswith("_issues") and not name.startswith("_"):
                found.add(name)
    return found


def test_every_public_group_of_checks_is_a_row_or_named_as_outside_the_pass() -> None:
    rows = [row.name for row in PASSES]
    assert len(rows) == len(set(rows))
    assert _public_groups() - set(NOT_IN_THE_PASS) == set(rows)


def test_each_exempt_row_gives_a_reason_and_a_spec_line() -> None:
    for row in PASSES:
        if row.stepped != APPLIED:
            assert "spec" in row.stepped or "owner decision" in row.stepped, row.name


@pytest.mark.parametrize("domain", sorted(STEPPED_DOMAINS))
def test_a_stepped_model_runs_exactly_the_applied_rows(
    domain: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    loaded = model(DOCUMENTS[domain]())
    ran: list[str] = []

    def spy(row: Pass) -> Pass:
        def check(model: Model, data: DataIndex) -> list[Issue]:
            ran.append(row.name)
            return row.check(model, data)

        return Pass(row.name, check, row.stepped)

    monkeypatch.setattr(validation, "PASSES", tuple(spy(row) for row in PASSES))
    meaning_pass(loaded)
    assert ran == [row.name for row in PASSES if row.stepped == APPLIED]


#: For each applied row, a change to a valid file of each stepped domain that this row,
#: and only this row, reports, with its code.
def _duplicate_experiment(document: dict[str, Any]) -> None:
    document["experiments"].append(dict(document["experiments"][0]))


def _value_above_max(document: dict[str, Any]) -> None:
    document["parameters"] = {"beta": {"type": "number", "value": 3, "min": 0, "max": 2}}


def _confidence_out_of_range(document: dict[str, Any]) -> None:
    document["experiments"][0]["confidence"] = 1.5


def _unknown_metric(document: dict[str, Any]) -> None:
    document["objectives"] = [{"id": "low", "sense": "minimize", "metric": "missing.mean"}]


def _flow_into_nowhere(document: dict[str, Any]) -> None:
    document["components"] = [
        {"id": "level", "type": "stock", "params": {"initial": "1"}},
        {"id": "drain", "type": "flow", "params": {"from": "level", "to": "nowhere", "rate": "1"}},
    ]


def _equation_naming_nothing(document: dict[str, Any]) -> None:
    document["components"] = [
        {"id": "speed", "type": "auxiliary", "params": {"equation": "missing * 2"}},
    ]


def _agents(document: dict[str, Any], **transition: Any) -> None:
    """One population of two states and a transition between them, changed by
    ``transition``."""
    document["components"] = [
        {
            "id": "people",
            "type": "population",
            "params": {"count": 2, "states": ["well", "ill"], "initial": {"well": 2}},
        },
        {
            "id": "falling_ill",
            "type": "transition",
            "params": {
                "population": "people",
                "from": "well",
                "to": "ill",
                "rate": "1 1/d",
                **transition,
            },
        },
    ]


def _scenario_of_an_unused_parameter(document: dict[str, Any]) -> None:
    document["parameters"] = {"spare": {"value": 1, "type": "integer"}}
    document["experiments"][0]["scenarios"] = [{"id": "three", "set": {"spare": 3}}]


Change = Callable[[dict[str, Any]], None]
#: Rows every stepped domain reaches with the same change.
EVERY_DOMAIN: dict[str, tuple[str, Change]] = {
    "identifier_issues": ("E110", _duplicate_experiment),
    "parameter_issues": ("E151", _value_above_max),
    "experiment_issues": ("E170", _confidence_out_of_range),
    "metric_issues": ("E174", _unknown_metric),
    "unused_parameter_issues": ("W209", _scenario_of_an_unused_parameter),
}
FIXTURES: dict[tuple[str, str], tuple[str, Change]] = {
    **{
        (row, domain): fixture
        for row, fixture in EVERY_DOMAIN.items()
        for domain in STEPPED_DOMAINS
    },
    ("setting_issues", "system_dynamics"): ("E124", _flow_into_nowhere),
    ("system_dynamics_issues", "system_dynamics"): ("E403", _equation_naming_nothing),
    ("setting_issues", "agent"): ("E124", lambda d: _agents(d, population="nobody")),
    ("reference_issues", "agent"): ("E150", lambda d: _agents(d, rate={"$param": "missing"})),
    ("agent_issues", "agent"): ("E402", lambda d: _agents(d, to="gone")),
    ("agent_step_issues", "agent"): ("W207", lambda d: _agents(d, rate="20 1/d")),
    ("range_issues", "agent"): ("E123", lambda d: _agents(d, rate="-1 1/d")),
}
#: Applied rows that a file of a stepped domain cannot reach, and why.
UNREACHABLE = {
    ("reference_issues", "system_dynamics"): (
        "no system_dynamics setting takes a {'$param': id}: an expression names a parameter "
        "as $id, which system_dynamics_issues checks (E150, E152)"
    ),
    ("system_dynamics_issues", "agent"): "it checks system_dynamics models only",
    ("agent_issues", "system_dynamics"): "it checks agent models only",
    ("agent_step_issues", "system_dynamics"): (
        "it reads agent rates; a system_dynamics run is checked at half its step (W212)"
    ),
    ("range_issues", "system_dynamics"): (
        "no system_dynamics setting has a minimum, an item count or shifts: each is an "
        "expression or a stock's id"
    ),
}


def test_every_applied_row_has_a_fixture_or_a_reason_in_each_stepped_domain() -> None:
    applied = {row.name for row in PASSES if row.stepped == APPLIED}
    cases = {(row, domain) for row in applied for domain in STEPPED_DOMAINS}
    assert set(FIXTURES) | set(UNREACHABLE) == cases
    assert not set(FIXTURES) & set(UNREACHABLE)


@pytest.mark.parametrize(("row", "domain"), sorted(FIXTURES))
def test_each_applied_row_reports_its_code_for_a_stepped_model(row: str, domain: str) -> None:
    code, change = FIXTURES[(row, domain)]
    document = DOCUMENTS[domain]()
    assert issues(document) == []
    change(document)
    found = [issue.code for issue in issues(document)]
    assert code in found, found
