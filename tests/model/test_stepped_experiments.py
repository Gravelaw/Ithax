"""Format 0.17's stepped domains (spec 5 "Model file for the new domains"; #437;
``docs/decisions/2026-12-06-stepped-experiments.md``).

No adapter handles ``system_dynamics`` or ``agent`` until #440 and #441, so these tests
name an engine for each domain; the issue-code fixtures join with the first adapter.
"""

import copy
from fractions import Fraction
from typing import Any

import pytest

from ithax.model.issues import Issue
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.model.schema import newer_minor
from ithax.model.units import exact_magnitude
from ithax.model.validation import InstalledEngine

ENGINES = (
    InstalledEngine("pysd", ("system_dynamics",)),
    InstalledEngine("mesa", ("agent",)),
    InstalledEngine("simpy", ("process",)),
)


def system_dynamics(**experiment: Any) -> dict[str, Any]:
    return {
        "format_version": "0.17",
        "meta": {"name": "SIR"},
        "domain": "system_dynamics",
        "time_unit": "d",
        "components": [],
        "experiments": [{"id": "base", "length": "200 d", "time_step": "0.015625 d", **experiment}],
    }


def agent(**experiment: Any) -> dict[str, Any]:
    document = system_dynamics(time_step="0.1 d", **experiment)
    document["domain"] = "agent"
    del document["time_unit"]
    return document


def issues(document: dict[str, Any]) -> list[Issue]:
    return list(load_document(document, engines=ENGINES).issues)


def codes(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in issues(document)]


def model(document: dict[str, Any]) -> Model:
    result = load_document(document, engines=ENGINES)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    return result.model


# --- loading -----------------------------------------------------------------------------


def test_a_system_dynamics_experiment_is_deterministic_and_stepped() -> None:
    loaded = model(system_dynamics())
    assert loaded.time_unit == "d"
    [experiment] = loaded.experiments
    assert experiment.replications == 1
    assert experiment.time_step is not None
    assert experiment.time_step.magnitude == 1350.0
    grid = experiment.grid
    assert grid is not None
    assert (grid.length, grid.time_step, grid.warmup) == (
        Fraction(17_280_000),
        Fraction(1350),
        Fraction(0),
    )
    # 12,800 steps; the largest divisor up to 200 is 200, so 64 steps: one day.
    assert grid.record_interval == 86_400
    assert experiment.record_interval.magnitude == 86_400.0


def test_an_agent_experiment_keeps_replications_and_warmup() -> None:
    [experiment] = model(agent(replications=100, warmup="10 d", seed=12345)).experiments
    assert (experiment.replications, experiment.seed) == (100, 12345)
    assert experiment.grid is not None
    assert experiment.grid.warmup == 864_000
    # 2,000 steps of 0.1 d: 10 steps, 1 d.
    assert experiment.grid.record_interval == 86_400


@pytest.mark.parametrize(
    ("length", "step", "steps"),
    [
        ("200 d", "0.1 d", 10),  # 2,000 steps: 200 divides it
        ("10 s", "1 s", 1),  # 10 steps, fewer than 200: every step
        ("997 s", "1 s", 997),  # a prime above 200: only the whole run
        ("398 s", "1 s", 2),  # 2 x 199: 199 is the largest divisor up to 200
    ],
)
def test_the_default_record_interval_is_a_whole_number_of_steps(
    length: str, step: str, steps: int
) -> None:
    [experiment] = model(system_dynamics(length=length, time_step=step)).experiments
    assert experiment.grid is not None
    assert experiment.grid.record_interval == steps * experiment.grid.time_step


def test_a_long_run_finds_its_default_in_at_most_200_tries() -> None:
    [experiment] = model(system_dynamics(length="1e15 s", time_step="1 s")).experiments
    assert experiment.grid is not None
    assert experiment.grid.record_interval == 10**15 // 200


def test_times_are_read_exactly_as_written() -> None:
    assert exact_magnitude("0.015625 d") == 1350
    assert exact_magnitude("0.1 h") == 360
    assert exact_magnitude("1e-3 s") == Fraction(1, 1000)
    assert exact_magnitude("1e-400 s") is None  # beyond a float: not read exactly
    assert exact_magnitude("1e400 s") is None
    assert exact_magnitude("0 s") == 0
    assert exact_magnitude("5 m") is None
    assert exact_magnitude("x") is None


# --- E407, E401, E170 --------------------------------------------------------------------


def test_e407_a_length_that_is_not_a_whole_number_of_steps() -> None:
    found = issues(system_dynamics(time_step="0.3 d"))
    assert [(issue.code, issue.path) for issue in found] == [("E407", "/experiments/0/length")]
    assert "'length' of experiment 'base', 200 d" in found[0].message
    assert "'time_step', 432 min" in found[0].message


def test_e407_is_exact_where_floats_would_agree() -> None:
    # 0.1 + 0.2 steps of 0.1 h: 0.3 h is three steps exactly, as written.
    assert codes(system_dynamics(length="0.3 h", time_step="0.1 h")) == []
    # 1/3 of a second is not written as a decimal, so 1 s is not a whole number of steps.
    assert codes(system_dynamics(length="1 s", time_step="0.333333333333333333 s")) == [
        ("E407", "/experiments/0/length")
    ]


@pytest.mark.parametrize(
    ("interval", "fragment"),
    [
        ("0.01 d", "is not a whole number of steps"),
        ("3 d", "does not divide its 'length', 200 d"),
    ],
)
def test_e401_a_record_interval_off_the_grid(interval: str, fragment: str) -> None:
    found = issues(system_dynamics(record_interval=interval))
    assert [(issue.code, issue.path) for issue in found] == [
        ("E401", "/experiments/0/record_interval")
    ]
    assert fragment in found[0].message


def test_e401_an_agent_warmup_between_two_samples() -> None:
    found = issues(agent(record_interval="1 d", warmup="0.5 d"))
    assert [(issue.code, issue.path) for issue in found] == [("E401", "/experiments/0/warmup")]
    assert "12 h" in found[0].message
    assert codes(agent(record_interval="1 d", warmup="2 d")) == []


def test_e170_a_time_step_not_above_zero_waits_for_nothing_else() -> None:
    assert codes(system_dynamics(time_step="0 d")) == [("E170", "/experiments/0/time_step")]
    assert codes(system_dynamics(time_step="-1 d")) == [("E170", "/experiments/0/time_step")]


def test_a_time_step_beyond_exact_reading_is_refused() -> None:
    assert codes(system_dynamics(time_step="1e-400 s")) == [("E170", "/experiments/0/time_step")]


@pytest.mark.parametrize("warmup", ["1e-400 s", "1e-99999999999999999999 s"])
def test_a_time_too_small_to_read_exactly_is_e170_not_a_skipped_check(warmup: str) -> None:
    """Review of PR #456: a warm-up that is 0 s as a float but not as written once made the
    grid unreadable, so E407 and E401 were skipped and the experiment loaded."""
    document = agent(length="1 s", record_interval="0.3 s", warmup=warmup)
    document["experiments"][0]["time_step"] = "0.3 s"
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E170", "/experiments/0/warmup")]
    assert "too far beyond a float's range" in found[0].message


def test_time_unit_takes_four_words() -> None:
    document = system_dynamics()
    document["time_unit"] = "week"
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E123", "/time_unit")]
    assert "'s', 'min', 'h' or 'd'" in found[0].message


# --- what each domain allows (E100) ------------------------------------------------------


@pytest.mark.parametrize(
    ("document", "key"),
    [
        (system_dynamics(replications=5), "replications"),
        (system_dynamics(warmup="1 d"), "warmup"),
        (system_dynamics(search={"objective": "x"}), "search"),
        (agent(search={"objective": "x"}), "search"),
    ],
)
def test_e100_a_key_the_domain_does_not_allow(document: dict[str, Any], key: str) -> None:
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E100", f"/experiments/0/{key}")]
    assert f"'{key}' in experiment 'base' is not allowed" in found[0].message
    assert found[0].hint.startswith(f"Remove '{key}'. ")


def test_e100_a_time_step_in_a_process_model() -> None:
    document = {
        "format_version": "0.17",
        "meta": {"name": "x"},
        "domain": "process",
        "components": [],
        "connections": [],
        "experiments": [{"id": "base", "length": "1 h", "time_step": "1 s"}],
    }
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E100", "/experiments/0/time_step")]
    assert "not stepped" in found[0].hint


def test_e100_time_step_and_time_unit_where_required() -> None:
    document = system_dynamics()
    del document["time_unit"]
    del document["experiments"][0]["time_step"]
    assert codes(document) == [("E100", "/experiments/0/time_step"), ("E100", "/time_unit")]


def test_e100_time_unit_and_connections_outside_system_dynamics() -> None:
    document = agent()
    document["time_unit"] = "d"
    document["connections"] = []
    assert codes(document) == [("E100", "/connections"), ("E100", "/time_unit")]


def test_e120_a_component_before_its_domain_has_types() -> None:
    document = agent()
    document["components"] = [{"id": "s", "type": "server", "params": {}}]
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E120", "/components/0/type")]
    assert "of the 'agent' domain" in found[0].message
    assert found[0].hint == "This domain has no component types in this version."


def test_e120_a_type_of_another_domain() -> None:
    document = system_dynamics()
    document["components"] = [{"id": "s", "type": "server", "params": {}}]
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E120", "/components/0/type")]
    assert found[0].hint == "Use one of: stock, flow, auxiliary."


# --- the version gate --------------------------------------------------------------------


@pytest.mark.parametrize("make", [system_dynamics, agent])
def test_the_new_domains_in_an_older_minor_are_e100_at_domain(make: Any) -> None:
    document = copy.deepcopy(make())
    document["format_version"] = "0.16"
    found = issues(document)
    assert [(issue.code, issue.path) for issue in found] == [("E100", "/domain")]
    assert "arrived in format version 0.17" in found[0].message
    assert found[0].hint == "Set 'format_version' to \"0.17\"."
    assert newer_minor(document) == "17"


def test_an_unknown_experiment_key_lists_only_what_the_domain_allows() -> None:
    found = issues(system_dynamics(colour="red"))
    assert [(issue.code, issue.path) for issue in found] == [("E100", "/experiments/0/colour")]
    assert found[0].hint.endswith(
        "The keys allowed here are: id, length, seed, scenarios, confidence, record_interval, "
        "time_step."
    )


@pytest.mark.parametrize("metric", ["missing.mean", "model.wip.mean", "nodot"])
def test_e174_an_objective_or_constraint_of_a_stepped_model_names_a_metric(metric: str) -> None:
    """Review of PR #456: objectives and constraints are allowed "as process", so their
    metrics are checked; ``model.`` is spec 2's, a process model's only."""
    document = system_dynamics()
    document["objectives"] = [{"id": "goal", "metric": metric, "sense": "minimize"}]
    document["constraints"] = [{"id": "cap", "metric": metric, "op": "<=", "value": 1}]
    found = issues(document)
    assert sorted((issue.code, issue.path) for issue in found) == [
        ("E174", "/constraints/0/metric"),
        ("E174", "/objectives/0/metric"),
    ]
    assert "spec 5 'Statistic definitions'" in found[0].hint
