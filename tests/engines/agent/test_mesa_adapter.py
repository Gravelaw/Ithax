"""The well-mixed Mesa model and the ``agent`` adapter (spec 5 "Agent-based models"; #441)."""

import math
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ithax.engines.adapter import Progress
from ithax.engines.agent.adapter import MesaAdapter
from ithax.engines.agent.wellmixed import (
    CHECK_STEPS,
    Population,
    Transition,
    WellMixed,
    _pick,
    recorded,
)
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.model.streams import agent_generator
from ithax.model.validation import InstalledEngine

ENGINES = (InstalledEngine("mesa", ("agent",)),)
PEOPLE = Population("people", 100, ("s", "i", "r"), {"s": 90, "i": 10})
INFECTION = Transition("people", "s", "i", 0.5, "i")
RECOVERY = Transition("people", "i", "r", 0.25, None)


def well_mixed(*transitions: Transition, seed: int = 1, step: float = 0.1) -> WellMixed:
    return WellMixed([PEOPLE], list(transitions), step, agent_generator(seed, 0))


def test_the_agents_are_created_in_state_order_with_the_initial_counts() -> None:
    model = well_mixed(RECOVERY)
    assert [person.state for person in model.people] == ["s"] * 90 + ["i"] * 10
    assert model.counts() == {("people", "s"): 90, ("people", "i"): 10}


def test_a_step_conserves_the_population_and_moves_only_along_transitions() -> None:
    model = well_mixed(INFECTION, RECOVERY)
    for _ in range(50):
        model.step()
        counts = model.counts()
        assert sum(counts.values()) == 100
    assert counts[("people", "r")] > 0


def test_the_same_seed_and_replication_give_the_same_run() -> None:
    def run(seed: int) -> dict[tuple[str, str], list[float]] | None:
        return recorded(well_mixed(INFECTION, RECOVERY, seed=seed), 5, 100, lambda: False)

    assert run(3) == run(3)
    assert run(3) != run(4)


def test_leaving_takes_the_exact_step_probability() -> None:
    """With no contact, a state empties as exp(-r t): 10 agents, r 0.25, after 4 time
    units, in expectation 10 exp(-1) remain; the mean over many runs is within 4 SE."""
    left = []
    for seed in range(400):
        model = WellMixed(
            [Population("p", 10, ("i", "r"), {"i": 10})],
            [Transition("p", "i", "r", 0.25, None)],
            0.5,
            agent_generator(seed, 0),
        )
        for _ in range(8):
            model.step()
        left.append(model.counts()[("p", "i")])
    expected = 10 * math.exp(-1)
    se = math.sqrt(10 * math.exp(-1) * (1 - math.exp(-1)) / len(left))
    assert abs(np.mean(left) - expected) < 4 * se


def test_pick_follows_the_cumulative_shares_and_falls_back_to_the_last() -> None:
    shares = [(0.25, "a"), (0.75, "b")]
    assert _pick(shares, 0.1) == "a"
    assert _pick(shares, 0.5) == "b"
    assert _pick([(0.5, "a"), (0.4999999, "b")], 0.99999995) == "b"


def test_recorded_samples_at_zero_and_every_interval() -> None:
    found = recorded(well_mixed(RECOVERY), 10, 100, lambda: False)
    assert found is not None
    assert all(len(values) == 11 for values in found.values())
    assert found[("people", "i")][0] == 10.0


def test_recorded_stops_when_cancelled() -> None:
    asked: list[int] = []

    def cancelled() -> bool:
        asked.append(1)
        return True

    assert recorded(well_mixed(RECOVERY), 10, 3 * CHECK_STEPS, cancelled) is None
    assert asked == [1]


# --- the adapter -------------------------------------------------------------------------


def document(**experiment: Any) -> dict[str, Any]:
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
                    "count": 50,
                    "states": ["susceptible", "infected", "recovered"],
                    "initial": {"susceptible": 45, "infected": 5},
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
            {
                "id": "base",
                "length": "20 d",
                "time_step": "0.5 d",
                "record_interval": "2 d",
                "replications": 2,
                "seed": 7,
                "scenarios": [{"id": "fast", "set": {"beta": "1 1/d"}}],
                **experiment,
            }
        ],
    }


def loaded(**experiment: Any) -> Model:
    """The model, its replications numbered from 4 as a search's confirmation numbers
    them (``first_replication`` is never in the file)."""
    result = load_document(document(**experiment), engines=ENGINES)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    [base] = result.model.experiments
    return replace(result.model, experiments=(replace(base, first_replication=4),))


def run(tmp_path: Path, model: Model, cancel: threading.Event | None = None) -> list[Progress]:
    adapter = MesaAdapter()
    adapter.translate(model, "base", tmp_path)
    progress: list[Progress] = []
    adapter.run(tmp_path, progress.append, cancel or threading.Event(), 1)
    return progress


def test_capabilities_name_the_agent_domain_and_mesa() -> None:
    capabilities = MesaAdapter().capabilities()
    assert capabilities.domains == ("agent",)
    assert set(capabilities.component_types) == {"population", "transition"}
    assert capabilities.licence == "Apache-2.0"
    assert capabilities.invocation == "in-process"


def test_a_run_writes_both_tables_for_each_replication(tmp_path: Path) -> None:
    progress = run(tmp_path, loaded())
    assert progress[-1].fraction == 1.0
    results = MesaAdapter().collect(tmp_path)
    replications = results.tables["replications"].to_pylist()
    assert {row["replication"] for row in replications} == {4, 5}
    timeseries = results.tables["timeseries"].to_pylist()
    times = sorted({row["time_s"] for row in timeseries})
    assert times == [k * 2 * 86_400.0 for k in range(11)]


def test_the_scenario_value_reaches_the_engine_in_si(tmp_path: Path) -> None:
    adapter = MesaAdapter()
    adapter.translate(loaded(), "base", tmp_path)
    text = (tmp_path / "input.json").read_text(encoding="utf-8")
    assert str(1 / 86_400) in text
    assert '"steps":40' in text.replace(" ", "")


def test_the_same_model_gives_the_same_tables(tmp_path: Path) -> None:
    run(tmp_path / "a", loaded())
    run(tmp_path / "b", loaded())
    first = MesaAdapter().collect(tmp_path / "a").tables["replications"]
    second = MesaAdapter().collect(tmp_path / "b").tables["replications"]
    assert first.equals(second)


def test_a_cancelled_run_writes_nothing(tmp_path: Path) -> None:
    cancel = threading.Event()
    cancel.set()
    run(tmp_path, loaded(length="400 d", time_step="0.5 d", record_interval="40 d"), cancel)
    with pytest.raises(FileNotFoundError):
        MesaAdapter().collect(tmp_path)


def test_the_adapter_writes_only_inside_its_folder(tmp_path: Path) -> None:
    folder = tmp_path / "run"
    run(folder, loaded())
    assert [path.name for path in tmp_path.iterdir()] == ["run"]
