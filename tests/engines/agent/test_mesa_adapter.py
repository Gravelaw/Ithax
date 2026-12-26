"""The well-mixed Mesa model and the ``agent`` adapter (spec 5 "Agent-based models"; #441)."""

import itertools
import math
import threading
import time
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pytest

from ithax.engines.adapter import Progress
from ithax.engines.agent import adapter as mesa_adapter
from ithax.engines.agent import wellmixed
from ithax.engines.agent.adapter import MesaAdapter
from ithax.engines.agent.step_check import checked
from ithax.engines.agent.wellmixed import (
    Cancelled,
    Crowd,
    Population,
    Transition,
    WellMixed,
    _pick,
    recorded,
)
from ithax.engines.system_dynamics.step_check import Moved
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.model.streams import agent_generator
from ithax.model.validation import InstalledEngine
from ithax.runs.manager import run_experiment
from ithax.strict_json import read_json_object_file

ENGINES = (InstalledEngine("mesa", ("agent",)),)


PEOPLE = Population("people", 100, ("s", "i", "r"), {"s": 90, "i": 10})
INFECTION = Transition("people", "s", "i", 0.5, "i")
RECOVERY = Transition("people", "i", "r", 0.25, None)


def well_mixed(*transitions: Transition, seed: int = 1, step: float = 0.1) -> WellMixed:
    return WellMixed([PEOPLE], list(transitions), step, agent_generator(seed, 0))


def states_of(model: WellMixed) -> list[str]:
    return [model.keys[number][1] for number in model.people]


def test_the_agents_are_created_in_state_order_with_the_initial_counts() -> None:
    model = well_mixed(RECOVERY)
    assert states_of(model) == ["s"] * 90 + ["i"] * 10
    assert model.counts() == {("people", "s"): 90, ("people", "i"): 10, ("people", "r"): 0}


def test_a_step_conserves_the_population_and_moves_only_along_transitions() -> None:
    model = well_mixed(INFECTION, RECOVERY)
    for _ in range(50):
        model.step()
        counts = model.counts()
        assert sum(counts.values()) == 100
    assert counts[("people", "r")] > 0


def test_the_same_seed_and_replication_give_the_same_run() -> None:
    def run(seed: int) -> list[list[float]]:
        found = recorded(well_mixed(INFECTION, RECOVERY, seed=seed), Fraction(8640), 5, 100)
        assert found is not None
        return [found.curve(column) for column in range(3)]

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
    assert _pick([(0.25, 3), (0.75, 5)], np.array([0.1, 0.25, 0.5])).tolist() == [3, 5, 5]
    assert _pick([(0.5, 3), (0.4999999, 5)], np.array([0.99999995])).tolist() == [5]


def one_at_a_time(
    populations: list[Population], transitions: list[Transition], seed: int, steps: int
) -> list[list[int]]:
    """The counts after each step of 0.1, worked out agent by agent as before #1033."""
    rng = agent_generator(seed, 0)
    rng.integers(np.iinfo(np.int32).max)  # mesa.Model's own draw
    keys = [(item.id, state) for item in populations for state in item.states]
    sizes = {item.id: item.count for item in populations}
    people = [
        (item.id, state)
        for item in populations
        for state in item.states
        for _ in range(item.initial.get(state, 0))
    ]
    found = []
    for _ in range(steps):
        counts = {key: people.count(key) for key in keys}
        after = list(people)
        for agent, key in enumerate(people):
            out = [
                (
                    move.rate_per_s
                    * (counts[key[0], move.contact] / sizes[key[0]] if move.contact else 1),
                    move.destination,
                )
                for move in transitions
                if (move.population, move.origin) == key
            ]
            if not out:
                continue
            total = sum(rate for rate, _ in out)
            leave, which = rng.random(), rng.random()
            if leave < -math.expm1(-total * 0.1):
                reached = list(itertools.accumulate(rate / total for rate, _ in out))
                place = next((n for n, share in enumerate(reached) if which < share), -1)
                after[agent] = (key[0], out[place][1])
        people = after
        found.append([people.count(key) for key in keys])
    return found


@pytest.mark.parametrize("chunk", [1_000_000, 7])
def test_whole_arrays_give_the_counts_of_one_agent_at_a_time(
    chunk: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#1033: the same draws in the same order, so every count of a seed stays as it was, over
    populations with other states and several ways out, and wherever a chunk ends."""
    monkeypatch.setattr(wellmixed, "CHUNK", chunk)
    populations = [
        Population("a", 9, ("s", "i", "r"), {"s": 5, "i": 2, "r": 2}),
        Population("b", 60, ("x", "s", "i", "r"), {"s": 40, "i": 15, "x": 5}),
    ]
    transitions = [
        Transition("a", "s", "i", 1.5, "i"),
        Transition("a", "i", "r", 0.4, None),
        Transition("b", "s", "i", 2.5, "i"),
        Transition("b", "i", "r", 0.6, None),
        Transition("b", "i", "s", 0.3, None),
        Transition("b", "i", "x", 0.5, "x"),
        Transition("b", "x", "s", 0.2, None),
    ]
    model = WellMixed(populations, transitions, 0.1, agent_generator(5, 0))
    found = []
    for _ in range(80):
        model.step()
        found.append(model.totals.tolist())
        assert found[-1] == np.bincount(model.people, minlength=7).tolist()
    assert found == one_at_a_time(populations, transitions, 5, 80)
    assert len({tuple(row) for row in found}) > 40


def test_recorded_samples_at_zero_and_every_interval() -> None:
    found = recorded(well_mixed(RECOVERY), Fraction(8640), 10, 100)
    assert found is not None
    assert found.times_s() == [k * 86_400.0 for k in range(11)]
    assert all(len(found.curve(column)) == 11 for column in range(3))
    assert found.curve(1)[0] == 10.0


def test_the_statistics_read_every_step_and_the_curve_only_the_records(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#808: a peak between two records was missed; the records change no statistic."""
    monkeypatch.setattr(wellmixed, "ROWS", 7)
    transitions = (INFECTION, RECOVERY)
    fine = recorded(well_mixed(*transitions), Fraction(8640), 1, 300, 20)
    thin = recorded(well_mixed(*transitions), Fraction(8640), 300, 300, 20)
    assert fine is not None and thin is not None
    curve = fine.curve(1)
    assert thin.curve(1) == [curve[0], curve[-1]]
    assert thin.statistics(1) == fine.statistics(1)
    assert thin.statistics(1)["max"] == max(curve[20:]) > max(thin.curve(1))
    assert thin.statistics(1)["time_of_max"] == 8640.0 * (20 + int(np.argmax(curve[20:])))


def test_cancel_is_asked_before_building_and_before_each_step() -> None:
    """Before building, before each step and before a step's moves are applied; a run asked to
    stop stops at once."""
    asked: list[int] = []

    def cancelled() -> bool:
        asked.append(1)
        return len(asked) > 3

    model = WellMixed([PEOPLE], [RECOVERY], 0.1, agent_generator(1, 0), cancelled)
    assert len(asked) == 1
    assert recorded(model, Fraction(8640), 10, 300) is None
    assert len(asked) == 4  # building; step one, its moves; step two


def test_a_cancel_within_a_step_applies_none_of_its_moves(monkeypatch: pytest.MonkeyPatch) -> None:
    """It is asked after each chunk of agents, and the step is whole or not made at all."""
    monkeypatch.setattr(wellmixed, "CHUNK", 10)
    asked: list[int] = []

    def cancelled() -> bool:
        asked.append(1)
        return len(asked) == 6

    model = WellMixed([PEOPLE], [RECOVERY], 100.0, agent_generator(1, 0), cancelled)
    before = model.counts()
    with pytest.raises(Cancelled):
        model.step()
    assert len(asked) == 6 and model.counts() == before


def test_a_large_population_stops_within_a_second() -> None:
    """Review of PR #509, on the real clock: a cancel during a step of 1,000,000 agents
    stops it within a second, also on a slow runner under coverage (``cancel`` was once asked
    every 100 steps, and took 27.6 s)."""
    people = Population("people", 1_000_000, ("s", "i"), {"s": 1_000_000})
    flag = threading.Event()
    model = WellMixed(
        [people],
        [Transition("people", "s", "i", 0.1, None)],
        1.0,
        agent_generator(1, 0),
        flag.is_set,
    )
    timer = threading.Timer(0.05, flag.set)  # cancel within the first step
    timer.start()
    try:
        started = time.monotonic()
        with pytest.raises(Cancelled):
            for _ in range(1000):
                model.step()
        stopped = time.monotonic() - started
    finally:
        timer.cancel()
    assert stopped < 1.0


def test_one_step_follows_spec_5_draw_by_draw() -> None:
    """Review of PR #509: nothing pinned spec 5's order of draws. Worked by hand for 1
    recovered, 4 susceptible and 2 infected agents, created in that order, seed 12,
    replication 0, a step of 1 s: Mesa's model takes one draw first (``integers(int32
    max)``, the seed of its ``random``); then the 6 agents that can move (not the recovered
    one, which has no transition out) draw two each, in creation order, from hazards counted
    at the step's start (infection 1.0 * 2/7, recovery 0.6 and relapse 0.4 out of 'i'), and
    every move applies at the end. Each other order gives another answer at this seed: the
    two draws swapped, the transition picked with the leave draw, the agents reversed, all
    leave draws before all choice draws, moves applied at once (which raises a later agent's
    infection hazard), and every agent drawing, the recovered one too (third review)."""
    people = Population("people", 7, ("r", "s", "i"), {"r": 1, "s": 4, "i": 2})
    moves = [
        Transition("people", "s", "i", 1.0, "i"),
        Transition("people", "i", "r", 0.6, None),
        Transition("people", "i", "s", 0.4, None),
    ]
    model = WellMixed([people], moves, 1.0, agent_generator(12, 0))
    model.step()
    expected = _by_hand(12, "spec")
    assert states_of(model) == expected
    assert expected == ["r", "s", "i", "i", "s", "r", "s"]
    for other in ("swapped", "one draw", "reversed", "blocked", "at once", "every agent"):
        assert _by_hand(12, other) != expected, other


def _by_hand(seed: int, order: str) -> list[str]:
    """The step of ``test_one_step_follows_spec_5_draw_by_draw``, worked out directly."""
    rng = agent_generator(seed, 0)
    rng.integers(np.iinfo(np.int32).max)  # mesa.Model's own draw
    states = ["r"] + ["s"] * 4 + ["i"] * 2  # creation order: the states as listed

    def hazards(now: list[str]) -> dict[str, list[tuple[float, str]]]:
        return {"s": [(1.0 * now.count("i") / 7, "i")], "i": [(0.6, "r"), (0.4, "s")]}

    at_start = hazards(states)
    movers = [agent for agent, state in enumerate(states) if state in at_start]
    draws = rng.random(2 * (len(states) if order == "every agent" else len(movers)))
    after = list(states)
    for n, agent in enumerate(movers[::-1] if order == "reversed" else movers):
        out = hazards(after)[states[agent]] if order == "at once" else at_start[states[agent]]
        total = sum(rate for rate, _ in out)
        leave, which = draws[2 * n], draws[2 * n + 1]
        if order == "swapped":
            leave, which = which, leave
        elif order == "one draw":
            which = leave
        elif order == "blocked":
            leave, which = draws[n], draws[len(movers) + n]
        elif order == "every agent":
            leave, which = draws[2 * agent], draws[2 * agent + 1]
        if leave < -math.expm1(-total):
            reached, destination = 0.0, out[-1][1]
            for rate, state in out:
                reached += rate / total
                if which < reached:
                    destination = state
                    break
            after[agent] = destination
    return after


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


def run(
    tmp_path: Path, model: Model, cancel: threading.Event | None = None, workers: int = 1
) -> list[Progress]:
    adapter = MesaAdapter()
    adapter.translate(model, "base", tmp_path)
    progress: list[Progress] = []
    adapter.run(tmp_path, progress.append, cancel or threading.Event(), workers)
    return progress


def test_capabilities_name_the_agent_domain_and_mesa() -> None:
    capabilities = MesaAdapter().capabilities()
    assert capabilities.domains == ("agent",)
    assert set(capabilities.component_types) == {"population", "transition"}
    assert capabilities.licence == "Apache-2.0"
    assert capabilities.invocation == "in-process"
    assert capabilities.parallel_modes == ("replications",)


def test_a_run_writes_both_tables_for_each_replication(tmp_path: Path) -> None:
    progress = run(tmp_path, loaded())
    # 0 as the first replication starts (spec 1 "Engine contract", #739).
    assert [report.fraction for report in progress] == [0.0, 0.5, 1.0]
    assert progress[0].message.endswith(", replication 0 of 2")
    results = MesaAdapter().collect(tmp_path)
    replications = results.tables["replications"].to_pylist()
    assert {row["replication"] for row in replications} == {4, 5}
    timeseries = results.tables["timeseries"].to_pylist()
    times = sorted({row["time_s"] for row in timeseries})
    assert times == [k * 2 * 86_400.0 for k in range(11)]


def test_the_label_says_that_the_range_covers_chance_not_the_step(tmp_path: Path) -> None:
    """#806: "2 replications, 95% confidence" read as the whole uncertainty."""
    outcome = run_experiment(MesaAdapter(), loaded(), "base", tmp_path)
    assert outcome.summary is not None
    assert outcome.summary["fidelity_label"] == (
        "Standard: step 1/2 d (the range covers chance, not the step), "
        "2 replications of 20 d, 95% confidence"
    )


def crowd_check(
    initial: dict[str, int],
    transitions: list[Transition],
    days: int,
    warmup: int = 0,
    step: Fraction = Fraction(1, 10),
    seed: int = 12345,
) -> list[Moved]:
    """The check of a population ``p``."""
    people = Population("p", sum(initial.values()), tuple(initial), initial)
    found = checked(
        "s",
        [people],
        transitions,
        step,
        int(days / step),
        int(warmup / step),
        agent_generator(seed, 0),
        threading.Event(),
    )
    assert found is not None
    return found


def test_less_than_half_an_agent_is_no_answer_to_protect() -> None:
    """Review of #1033: after the outbreak 0.0017 agents were infected, and 0.0018 at half the
    step, so a sound run was called no answer."""
    sir = [Transition("p", "s", "i", 0.5, "i"), Transition("p", "i", "r", 0.25, None)]
    assert crowd_check({"s": 990, "i": 10, "r": 0}, sir, 150, warmup=100) == []


def test_each_population_has_its_own_least_move() -> None:
    """A tenth of an agent in a million is no answer, whatever small population is beside it."""
    many = Population("p", 1_000_000, ("s", "i", "r"), {"s": 5, "r": 999_995})
    few = Population("q", 2, ("a", "b"), {"a": 2})
    moves = [Transition("p", "s", "i", 0.8, None), Transition("p", "i", "r", 0.8, None)]
    rng = agent_generator(1, 0)
    stop = threading.Event()
    assert checked("s", [many, few], moves, Fraction(1, 4), 40, 0, rng, stop) == []


def test_what_chance_decides_is_not_blamed_on_the_step() -> None:
    """Review of #1033: two equal opinions, of which either wins, at any step."""
    moves = [
        Transition("p", "a", "u", 1.0, "b"),
        Transition("p", "b", "u", 1.0, "a"),
        Transition("p", "u", "a", 1.0, "a"),
        Transition("p", "u", "b", 1.0, "b"),
    ]
    split = {"a": 500, "b": 500, "u": 0}
    assert crowd_check(split, moves, 60) == []
    # While the split is breaking, two runs of one step can agree by luck: 14 of 60 seeds warned.
    assert [seed for seed in range(12) if crowd_check(split, moves, 40, seed=seed)] == []


@pytest.mark.parametrize("count", [20, 100, 1_000])
def test_a_long_step_is_found_in_a_small_population_too(count: int) -> None:
    """The peak moves by 10%, which is less than half an agent of 20."""
    sir = [Transition("p", "s", "i", 0.5, "i"), Transition("p", "i", "r", 0.25, None)]
    start = {"s": count * 19 // 20, "i": count // 20, "r": 0}
    moved = {item.metric: item.share for item in crowd_check(start, sir, 40, step=Fraction(1))}
    assert moved["p.i.max"] == pytest.approx(0.101, abs=0.005)


@pytest.mark.parametrize("asked", [1, 2, 3])
def test_a_cancel_before_each_run_of_the_check_ends_it(asked: int) -> None:
    class Later:
        """Set from the question that comes before the ``asked``-th run."""

        def __init__(self) -> None:
            self.left = (asked - 1) * 3

        def is_set(self) -> bool:
            self.left -= 1
            return self.left < 0

    # Each run asks once when it is made and once before each of its 2 steps.
    people = Population("p", 1, ("s", "i"), {"s": 1})
    stop = Later()
    found = checked("s", [people], [], Fraction(1), 2, 0, agent_generator(1, 0), stop)
    assert found is None and stop.left == -1


def test_a_run_cancelled_after_a_replication_writes_nothing(tmp_path: Path) -> None:
    stop = threading.Event()
    adapter = MesaAdapter()
    adapter.translate(loaded(), "base", tmp_path)

    def progress(found: Progress) -> None:
        if "replication 1" in found.message:
            stop.set()

    adapter.run(tmp_path, progress, stop, 1)
    assert stop.is_set() and not (tmp_path / "output").exists()


def test_a_new_project_with_no_population_runs(tmp_path: Path) -> None:
    empty = document()
    empty |= {"components": [], "parameters": {}}
    empty["experiments"][0]["scenarios"] = []
    result = load_document(empty, engines=ENGINES)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    outcome = run_experiment(MesaAdapter(), result.model, "base", tmp_path)
    assert outcome.state == "done"


def test_a_crowd_leaves_no_chance_and_keeps_the_rules() -> None:
    """Out of 's', 1 - exp(-0.8 of a day) leave in a step, a quarter of them to 'r'."""
    people = Population("people", 8, ("s", "i", "r"), {"s": 6, "i": 2})
    moves = [
        Transition("people", "s", "i", 1.2, "i"),  # at two in eight, 0.3
        Transition("people", "s", "r", 0.1, None),
    ]
    model = Crowd([people], moves, 2.0, agent_generator(1, 0))
    model.step()
    left = 6 * math.exp(-0.8)
    shown = (model.totals / model.scales).tolist()
    assert shown == pytest.approx([left, 2 + 0.75 * (6 - left), 0.25 * (6 - left)], abs=1e-4)
    assert model.totals.sum() == wellmixed.CROWD


def test_a_step_that_moves_the_epidemic_warns(tmp_path: Path) -> None:
    """#1033: chance hides it. At half a day the peak is 4% above that at a quarter, which the
    range of 2 replications of 500 agents cannot tell; the step suggested brings no warning."""

    def warnings(step: str, folder: str) -> list[dict[str, Any]]:
        written = document(length="60 d", time_step=step, scenarios=[{"id": "slow", "set": {}}])
        written["components"][0]["params"] |= {
            "count": 500,
            "initial": {"susceptible": 450, "infected": 50},
        }
        result = load_document(written, engines=ENGINES)
        assert result.model is not None, [issue.as_dict() for issue in result.issues]
        outcome = run_experiment(MesaAdapter(), result.model, "base", tmp_path / folder)
        assert outcome.summary is not None, outcome
        found = [item for item in outcome.summary["warnings"] if item["code"] == "W212"]
        return found

    [warning] = warnings("0.5 d", "long")
    assert warning["path"] == "/experiments/0/time_step"
    assert "(step 1/2 d, with chance left out)" in warning["message"]
    assert "by more than 3%: 'people.infected.max' in scenario 'slow'" in warning["message"]
    assert "Divide the experiment's 'time_step' by 2, to 0.25 d" in warning["hint"]
    assert warnings("0.25 d", "short") == []


def test_a_cancel_in_the_step_check_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stop = threading.Event()
    made = Crowd._create

    def stopping(self: Crowd) -> None:
        stop.set()
        made(self)

    monkeypatch.setattr(Crowd, "_create", stopping)
    run(tmp_path, loaded(), stop)
    assert not (tmp_path / "output").exists()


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


def test_several_workers_give_the_same_tables(tmp_path: Path) -> None:
    """#821: replications ran one after another whatever the workers."""
    run(tmp_path / "one", loaded(replications=4))
    progress = run(tmp_path / "three", loaded(replications=4), workers=3)
    assert [report.fraction for report in progress] == [0.0, 0.25, 0.5, 0.75, 1.0]
    one = MesaAdapter().collect(tmp_path / "one").tables
    three = MesaAdapter().collect(tmp_path / "three").tables
    assert one.keys() == three.keys()
    assert all(one[name].equals(three[name]) for name in one)


def test_a_large_population_runs_in_fewer_processes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #1038: four processes of a million agents each took four times the memory of
    one, over a limit that the run used to keep."""
    held: list[int] = []

    def one_after_another(self: MesaAdapter, workers: int, *_: object) -> None:
        held.append(workers)
        raise RuntimeError("no processes in this test")

    monkeypatch.setattr(MesaAdapter, "replication_workers", one_after_another)
    MesaAdapter().translate(loaded(), "base", tmp_path / "input")
    [scenario] = read_json_object_file(tmp_path / "input" / "input.json")["scenarios"]
    agents = sum(population["count"] for population in scenario["populations"])
    for room, processes in ((3 * agents, 3), (2 * agents + 1, 2)):
        monkeypatch.setattr(mesa_adapter, "MAX_AGENTS_AT_ONCE", room)
        with pytest.raises(RuntimeError, match="no processes"):
            run(tmp_path / str(room), loaded(replications=4), workers=4)
        assert held.pop() == processes == MesaAdapter().at_most(loaded())
    monkeypatch.setattr(mesa_adapter, "MAX_AGENTS_AT_ONCE", agents - 1)
    assert run(tmp_path / "one", loaded(replications=4), workers=4)[-1].fraction == 1
    assert MesaAdapter().at_most(loaded()) == 1


def test_several_workers_stop_on_a_cancel(tmp_path: Path) -> None:
    """A cancel while the replications run in processes: nothing is written."""
    cancel = threading.Event()
    adapter = MesaAdapter()
    adapter.translate(loaded(length="4000 d", replications=8), "base", tmp_path)

    def after_the_first(report: Progress) -> None:
        if report.fraction > 0:
            cancel.set()

    adapter.run(tmp_path, after_the_first, cancel, 2)
    assert cancel.is_set()
    with pytest.raises(FileNotFoundError):
        adapter.collect(tmp_path)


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


@pytest.mark.parametrize("contact", [None, "s"])
def test_hazards_near_the_largest_float_split_by_their_shares(contact: str | None) -> None:
    """Review of PR #509: two hazards of 1e308 summed to an infinity, every share became
    NaN, and all 1,000 agents took the last transition. Leaving is now certain and the two
    destinations share the agents about equally; a contact hazard of 1e308 times its whole
    population stays finite."""
    people = Population("people", 1000, ("s", "i", "r"), {"s": 1000})
    moves = [
        Transition("people", "s", "i", 1e308, contact),
        Transition("people", "s", "r", 1e308, contact),
    ]
    model = WellMixed([people], moves, 1.0, agent_generator(1, 0))
    model.step()
    counts = model.counts()
    assert counts[("people", "s")] == 0
    assert 400 < counts[("people", "i")] < 600
    assert counts[("people", "i")] + counts[("people", "r")] == 1000


# --- the adapter lets go of each replication's agents -----------------------------------


class Kept(WellMixed):
    """``WellMixed`` that keeps each model built."""

    built: ClassVar[list[WellMixed]] = []

    def __init__(self, *arguments: Any) -> None:
        Kept.built.append(self)
        super().__init__(*arguments)


@pytest.fixture
def kept(monkeypatch: pytest.MonkeyPatch) -> list[WellMixed]:
    monkeypatch.setattr(wellmixed, "WellMixed", Kept)
    monkeypatch.setattr(Kept, "built", [])
    return Kept.built


def test_a_run_lets_go_of_each_replication_s_agents(
    tmp_path: Path, kept: list[WellMixed], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mesa keeps a model in a reference cycle, so it is freed late (review of PR #509: 171 MB a
    replication at 2,000,000 agents were kept); its agents go at once, also after an error."""
    run(tmp_path, loaded())
    assert len(kept) == 2 and not any(hasattr(model, "people") for model in kept)

    def broken(*_: Any) -> None:
        raise RuntimeError("a failure in a step")

    monkeypatch.setattr(wellmixed, "recorded", broken)
    with pytest.raises(RuntimeError, match="a failure in a step"):
        run(tmp_path, loaded())
    assert len(kept) == 3 and not hasattr(kept[-1], "people")


def test_a_run_cancelled_while_building_writes_nothing(tmp_path: Path) -> None:
    adapter = MesaAdapter()
    adapter.translate(loaded(), "base", tmp_path)
    stop = threading.Event()
    stop.set()
    adapter.run(tmp_path, lambda _: None, stop, 1)
    with pytest.raises(FileNotFoundError):
        adapter.collect(tmp_path)
