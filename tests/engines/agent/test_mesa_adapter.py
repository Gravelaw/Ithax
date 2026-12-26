"""The well-mixed Mesa model and the ``agent`` adapter (spec 5 "Agent-based models"; #441)."""

import gc
import itertools
import math
import threading
import time
import weakref
from collections.abc import Iterator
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
from ithax.engines.agent.wellmixed import (
    CHECK_INTERVAL_S,
    CLOCK_AGENTS,
    Cancelled,
    Gate,
    Population,
    Transition,
    WellMixed,
    _pick,
    recorded,
)
from ithax.files import atomic_write
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.model.streams import agent_generator
from ithax.model.validation import InstalledEngine
from ithax.runs.manager import run_experiment
from ithax.strict_json import encode_json, read_json_object_file

ENGINES = (InstalledEngine("mesa", ("agent",)),)


@pytest.fixture(autouse=True)
def _collector_restored() -> Iterator[None]:
    """A model a test never releases leaves the collector frozen; each test starts and ends
    with it unfrozen, whatever ran before on the same worker."""
    gc.unfreeze()
    yield
    gc.unfreeze()


def assert_not_frozen() -> None:
    """Nothing is frozen beyond what the interpreter keeps itself. Python 3.12 moves some
    of its own objects (375 here) into the permanent generation at every collection, which
    ``gc.get_freeze_count`` counts, so a count of 0 would fail there (CI, review of PR
    #509); the gate's freeze would leave every object alive, tens of thousands. The baseline
    is the count once the collector is unfrozen and has collected."""
    left = gc.get_freeze_count()
    gc.unfreeze()
    gc.collect()
    assert left <= gc.get_freeze_count(), left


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
    shares = [(0.25, "a"), (0.75, "b")]
    assert _pick(shares, 0.1) == "a"
    assert _pick(shares, 0.5) == "b"
    assert _pick([(0.5, "a"), (0.4999999, "b")], 0.99999995) == "b"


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


class FakeClock:
    """A clock that moves on by ``per_read`` each time it is read."""

    def __init__(self, per_read: float) -> None:
        self.now = 0.0
        self.per_read = per_read

    def __call__(self) -> float:
        self.now += self.per_read
        return self.now


def test_cancel_is_asked_before_building_and_before_each_step() -> None:
    """With a clock that never moves, the only asks are the ones before building, before
    each step and before a step's moves are applied; a run asked to stop stops at once."""
    asked: list[int] = []

    def cancelled() -> bool:
        asked.append(1)
        return len(asked) > 3

    model = WellMixed([PEOPLE], [RECOVERY], 0.1, agent_generator(1, 0), cancelled, lambda: 0.0)
    assert len(asked) == 1
    assert recorded(model, Fraction(8640), 10, 300) is None
    assert len(asked) == 4  # building; step one, its moves; step two


def test_cancel_is_asked_at_least_every_interval_by_the_clock() -> None:
    """Review of PR #509: a fixed number of agents is not a fixed time. Within a build and
    within a step, ``cancelled`` is asked whenever ``CHECK_INTERVAL_S`` has passed on the
    clock, which is read every ``CLOCK_AGENTS`` agents: with a clock moving 0.05 s per read,
    no two asks are more than one reading past the interval apart."""
    clock = FakeClock(0.05)
    times: list[float] = []

    def cancelled() -> bool:
        times.append(clock.now)
        return False

    people = Population("people", 50_000, ("s", "i"), {"s": 50_000})
    model = WellMixed(
        [people],
        [Transition("people", "s", "i", 0.1, None)],
        1.0,
        agent_generator(1, 0),
        cancelled,
        clock,
    )
    model.step()
    gaps = [later - earlier for earlier, later in itertools.pairwise(times)]
    assert len(times) > 10
    assert max(gaps) <= CHECK_INTERVAL_S + clock.per_read + 1e-9


class RecordingGate(Gate):
    """A ``Gate`` that notes how many agents it had been ticked by at each ask the clock
    brought about (``tick`` passes the time it read; the asks before a walk do not)."""

    places: ClassVar[list[int]] = []

    def ask(self, now: float | None = None) -> None:
        if now is not None:
            RecordingGate.places.append(self.calls)
        super().ask(now)


def test_every_walk_over_the_agents_asks_by_the_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Review of PR #509: a clock that moves only when read cannot tell a walk with no tick
    from a quick one, so the test above passed with a tick removed. Here each of the three
    walks over 50,000 agents (creating them, counting them, drawing their moves) holds at
    least one ask brought about by the clock."""
    monkeypatch.setattr(wellmixed, "Gate", RecordingGate)
    monkeypatch.setattr(RecordingGate, "places", [])
    size = 50_000
    people = Population("people", size, ("s", "i"), {"s": size})
    model = WellMixed(
        [people],
        [Transition("people", "s", "i", 0.1, None)],
        1.0,
        agent_generator(1, 0),
        lambda: False,
        FakeClock(0.05),
    )
    model.step()
    walks = {"creating": (0, size), "counting": (size, 2 * size), "drawing": (2 * size, 3 * size)}
    for walk, (start, end) in walks.items():
        assert any(start < place <= end for place in RecordingGate.places), walk


def test_the_agents_are_out_of_the_collectors_reach_inside_a_walk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review of PR #509, the third finding of the cancel-latency class: a collection of
    the cyclic garbage collector scans every tracked object and no check can interrupt it,
    so at 1e7 agents one took 3.3 s inside a walk. At each clock reading the gate freezes
    what is alive (``gc.freeze``), so at every ask the clock brings about, all but the last
    ``CLOCK_AGENTS`` agents created are out of the collector's reach; ``release`` ends it."""
    frozen: list[tuple[int, int]] = []

    class Noting(Gate):
        def ask(self, now: float | None = None) -> None:
            if now is not None:
                frozen.append((self.calls, gc.get_freeze_count()))
            super().ask(now)

    monkeypatch.setattr(wellmixed, "Gate", Noting)
    size = 50_000
    people = Population("people", size, ("s", "i"), {"s": size})
    model = WellMixed(
        [people],
        [Transition("people", "s", "i", 0.1, None)],
        1.0,
        agent_generator(1, 0),
        lambda: False,
        FakeClock(0.05),
    )
    model.step()
    assert frozen
    for calls, count in frozen:
        assert count >= min(calls, size) - CLOCK_AGENTS, (calls, count)
    assert model.release()
    assert_not_frozen()


def test_release_frees_the_agents_without_a_collection() -> None:
    """Review of PR #509: freeing a replication's model of 1e7 agents was one collection
    of 4.5 s. ``release`` removes the agents a chunk at a time, under the gate, so each is
    freed as soon as it is let go, with the collector off."""
    model = WellMixed([PEOPLE], [RECOVERY], 0.1, agent_generator(1, 0))
    first = weakref.ref(model.people[0])
    gc.disable()
    try:
        assert model.release()
        assert first() is None
    finally:
        gc.enable()
    assert model.people == []


def test_a_cancel_part_way_through_release_leaves_the_rest_to_the_collector() -> None:
    """A cancel stops ``release`` at its next ask by the clock; the agents left are then
    the collector's, which sees them again (``gc.unfreeze``)."""
    stop = threading.Event()
    people = Population("people", 5000, ("s", "i"), {"s": 5000})
    model = WellMixed([people], [], 1.0, agent_generator(1, 0), stop.is_set, FakeClock(1.0))
    stop.set()
    assert not model.release()
    assert 0 < len(model.people) < 5000
    assert_not_frozen()


def test_a_large_population_stops_within_a_second() -> None:
    """Review of PR #509, on the real clock: a cancel during a step of 1,000,000 agents
    stops it within ``CHECK_INTERVAL_S`` plus a margin of one second for a slow runner
    under coverage (``cancel`` was once asked every 100 steps, and took 27.6 s)."""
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
    assert stopped < CHECK_INTERVAL_S + 1.0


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
    assert [person.state for person in model.people] == expected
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
        assert held.pop() == processes == MesaAdapter().at_once(loaded(), 4)
    monkeypatch.setattr(mesa_adapter, "MAX_AGENTS_AT_ONCE", agents - 1)
    assert run(tmp_path / "one", loaded(replications=4), workers=4)[-1].fraction == 1
    assert MesaAdapter().at_once(loaded(), 4) == 1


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


# --- the third review of PR #509: the adapter always releases ---------------------------


class Kept(WellMixed):
    """``WellMixed`` that keeps a weak reference to each model built."""

    built: ClassVar[list[weakref.ref[WellMixed]]] = []

    def __init__(self, *arguments: Any) -> None:
        Kept.built.append(weakref.ref(self))
        super().__init__(*arguments)


@pytest.fixture
def kept(monkeypatch: pytest.MonkeyPatch) -> list[weakref.ref[WellMixed]]:
    monkeypatch.setattr(wellmixed, "WellMixed", Kept)
    monkeypatch.setattr(Kept, "built", [])
    return Kept.built


def test_a_run_frees_each_replication_s_model(
    tmp_path: Path, kept: list[weakref.ref[WellMixed]]
) -> None:
    """Freezing stopped every full collection, so each replication's emptied model, in a
    cycle with Mesa's agent dict, was kept: 171 MB a replication at 2,000,000 agents. After
    a run the collector is not frozen and no model is left."""
    run(tmp_path, loaded())
    assert len(kept) == 2
    assert all(model() is None for model in kept)
    assert_not_frozen()


def test_an_error_in_a_run_leaves_the_collector_unfrozen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: Any) -> None:
        gc.freeze()  # as the gate does at its first clock reading
        raise RuntimeError("a failure in a step")

    monkeypatch.setattr(wellmixed, "recorded", broken)
    with pytest.raises(RuntimeError, match="a failure in a step"):
        run(tmp_path, loaded())
    assert_not_frozen()


class AfterFirst:
    """A cancel token that is set from its second question on."""

    def __init__(self) -> None:
        self.asked = 0

    def is_set(self) -> bool:
        self.asked += 1
        return self.asked > 1


def test_a_run_cancelled_while_building_leaves_the_collector_unfrozen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The cancel comes at the first clock reading inside the build, after the gate has
    frozen what is alive; the partly built model is released."""
    monkeypatch.setattr(wellmixed, "CHECK_INTERVAL_S", 0.0)
    model = loaded()
    adapter = MesaAdapter()
    adapter.translate(model, "base", tmp_path)
    input_file = tmp_path / "input.json"
    engine_input = read_json_object_file(input_file)
    engine_input["scenarios"][0]["populations"][0]["count"] = 5000
    engine_input["scenarios"][0]["populations"][0]["initial"] = {"susceptible": 5000}
    atomic_write(input_file, encode_json(engine_input))
    adapter.run(tmp_path, lambda _: None, AfterFirst(), 1)
    assert_not_frozen()
    with pytest.raises(FileNotFoundError):
        adapter.collect(tmp_path)


def test_an_error_while_building_leaves_the_collector_unfrozen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review of PR #509: any error while the agents are created, not only a cancel,
    releases what was built; a ``MemoryError`` there left 82,437 objects frozen when the
    handler caught ``Cancelled`` alone. It comes after the gate has frozen what is alive."""
    created: list[int] = []

    class Failing(wellmixed.Person):
        def __init__(self, *arguments: Any) -> None:
            created.append(1)
            if len(created) == 2500:
                raise MemoryError
            super().__init__(*arguments)

    monkeypatch.setattr(wellmixed, "Person", Failing)
    people = Population("people", 3000, ("s", "i"), {"s": 3000})
    with pytest.raises(MemoryError):
        WellMixed([people], [], 1.0, agent_generator(1, 0))
    assert len(created) == 2500
    assert_not_frozen()
