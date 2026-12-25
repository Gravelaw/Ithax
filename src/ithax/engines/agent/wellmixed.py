"""A well-mixed population model on Mesa (spec 5 "Agent-based models"; #441).

Every agent is a ``mesa.Agent`` of one population, in one of its states. The model is a
``mesa.Model`` given the replication's generator (``<seed>:<replication>:@agents``), which
Mesa keeps as ``model.rng``. One ``step`` is spec 5's:

- the hazards are computed from the counts at the start of the step: a transition's rate
  r, or r * (agents in ``contact``) / ``count``;
- each agent in a state with transitions leaves it with probability 1 - exp(-H dt), H the
  sum of the hazards out of its state (competing risks), and if it leaves takes
  transition i with probability rᵢ / H;
- two draws per agent that can move, one for whether it leaves and one for which
  transition, taken in component order of the populations, then in agent creation order;
- all moves apply together at the end of the step.

The draws come from ``model.rng`` in one call per step, which numpy gives in the same order
as one draw at a time. Before the first step, ``mesa.Model`` itself takes one draw from the
generator, ``integers(int32 max)``, the seed of its ``random``; the first agent's first draw
is the one after it (``test_one_step_follows_spec_5_draw_by_draw`` works a step by hand).

``cancelled`` is asked before the agents are created, before each step and before a step's
moves are applied, and by the clock within every walk over the agents (``Gate``: whenever
``CHECK_INTERVAL_S`` has passed, the clock read every ``CLOCK_AGENTS`` agents): creating
them, counting them, drawing their moves and freeing them (``release``). At each clock
reading the gate moves what is alive out of the cyclic collector's reach (``gc.freeze``), so
no collection inside a walk scans the agents, and ``release`` frees them a chunk at a time
rather than by one long collection (review of PR #509). Three passes are not checked:
drawing a step's random numbers (one numpy call); applying its moves, kept whole so a
cancel never leaves a step half applied; and Mesa resizing its agent dict while the agents
are created (a gap of about 1.1 s was seen in a build of 20,000,000 agents). Measured on
this code without coverage, the largest gap between two asks was 0.20 s at 1,000,000
agents and 0.81 s at 10,000,000; releasing took 1.3 s per million agents, asked by the
clock throughout.
"""

from __future__ import annotations

import gc
import math
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

import mesa
import numpy as np

from ithax.engines.stepped import Recorder

__all__ = [
    "CHECK_INTERVAL_S",
    "CLOCK_AGENTS",
    "Cancelled",
    "Gate",
    "Population",
    "Transition",
    "WellMixed",
    "discard",
    "recorded",
]

#: How often ``cancelled()`` is asked while a model is built or stepped: spec 1 asks for a
#: check at least once a second. A fixed number of agents is not a fixed time (review of PR
#: #509: 100,000 agents took over a second on a CI runner under coverage), so the check is
#: by the clock.
CHECK_INTERVAL_S = 0.2
#: The agents handled between two readings of the clock: a few milliseconds of work at most.
CLOCK_AGENTS = 1_000
#: The steps whose counts are held before a ``Recorder`` takes them.
ROWS = 1_000


class Cancelled(Exception):
    """``cancelled()`` was true while the model was built or stepped."""


class Gate:
    """Asks ``cancelled()`` once ``CHECK_INTERVAL_S`` has passed on ``clock`` since it last
    did, reading the clock every ``CLOCK_AGENTS`` calls of ``tick``; ``ask`` asks at once.
    Either raises ``Cancelled`` when the answer is yes."""

    def __init__(self, cancelled: Callable[[], bool], clock: Callable[[], float]) -> None:
        self.cancelled = cancelled
        self.clock = clock
        self.calls = 0
        self.asked_at = clock()

    def ask(self, now: float | None = None) -> None:
        self.asked_at = self.clock() if now is None else now
        if self.cancelled():
            raise Cancelled

    def tick(self) -> None:
        self.calls += 1
        if self.calls % CLOCK_AGENTS == 0:
            # Whatever is alive now is moved out of the collector's reach, so no collection
            # inside a walk scans millions of agents, which no check can interrupt (review
            # of PR #509: collections made gaps of 3.3 s at 1e7 agents). ``release`` ends it.
            gc.freeze()
            now = self.clock()
            if now - self.asked_at >= CHECK_INTERVAL_S:
                self.ask(now)


def _never() -> bool:
    return False


@dataclass(frozen=True)
class Population:
    id: str
    count: int
    states: tuple[str, ...]
    initial: Mapping[str, int]


@dataclass(frozen=True)
class Transition:
    population: str
    origin: str
    destination: str
    rate_per_s: float
    contact: str | None


class Person(mesa.Agent):  # type: ignore[misc]  # Mesa ships no type information
    """One agent: its population and its state."""

    def __init__(self, model: WellMixed, population: str, state: str) -> None:
        super().__init__(model)
        self.population = population
        self.state = state


class WellMixed(mesa.Model):  # type: ignore[misc]  # Mesa ships no type information
    """The populations and transitions of one scenario, in one replication."""

    def __init__(
        self,
        populations: Sequence[Population],
        transitions: Sequence[Transition],
        step_s: float,
        rng: np.random.Generator,
        cancelled: Callable[[], bool] = _never,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(rng=rng)
        self.gate = Gate(cancelled, clock)
        self.populations = tuple(populations)
        self.step_s = step_s
        #: The counts at the start of the next step, when they are already known.
        self.counted: Counter[tuple[str, str]] | None = None
        self.sizes = {population.id: population.count for population in populations}
        self.leaving: dict[tuple[str, str], list[Transition]] = {}
        for transition in transitions:
            key = (transition.population, transition.origin)
            self.leaving.setdefault(key, []).append(transition)
        # Agent creation order: populations in component order, each in the order of its
        # states, the counts of ``initial``; the gate is asked first and ticked per agent.
        self.gate.ask()
        self.people: list[Person] = []
        try:
            for population in populations:
                for state in population.states:
                    for _ in range(population.initial.get(state, 0)):
                        self.gate.tick()
                        self.people.append(Person(self, population.id, state))
        except BaseException:  # a cancel or any error: never leave the collector frozen
            self.release()
            raise

    def release(self) -> bool:
        """Free the agents a chunk at a time, each removed from the model so it is freed
        at once, not by one long collection (review of PR #509: freeing a model of 1e7
        agents took 4.5 s), then let the collector see objects again (``gc.unfreeze``).
        False when ``cancelled()`` stopped it part-way; what is left is then freed by the
        collector, as the run is stopping. The emptied model itself is in a reference
        cycle with Mesa's agent dict; its owner drops it and collects (``discard``)."""
        try:
            while self.people:  # bound: each pass removes up to CLOCK_AGENTS agents
                chunk = self.people[-CLOCK_AGENTS:]
                del self.people[-CLOCK_AGENTS:]
                for person in chunk:
                    self.gate.tick()
                    person.remove()
        except Cancelled:
            return False
        finally:
            gc.unfreeze()
        return True

    def counts(self) -> Counter[tuple[str, str]]:
        """How many agents are in each (population, state); a walk over every agent, so it
        ticks the gate."""
        counts: Counter[tuple[str, str]] = Counter()
        for person in self.people:
            self.gate.tick()
            counts[(person.population, person.state)] += 1
        return counts

    def step(self) -> None:
        """One step, from ``counted`` when the caller has just taken the counts, so that they
        are not walked twice (Mesa's own ``step`` takes no argument); ``Cancelled`` (with no
        move applied) when ``cancelled()`` is true before it or at a check by the clock within
        it (``Gate``)."""
        self.gate.ask()
        counts = self.counts() if self.counted is None else self.counted
        self.counted = None
        choices = {key: self._choice(key, counts) for key in self.leaving}
        draws = self.rng.random(2 * sum(counts[key] for key in choices))
        moves: list[tuple[Person, str]] = []
        index = 0  # the agents that can move, in creation order, take two draws each
        for person in self.people:
            self.gate.tick()
            choice = choices.get((person.population, person.state))
            if choice is None:
                continue
            leave, which = choice
            if draws[2 * index] < leave:
                moves.append((person, _pick(which, draws[2 * index + 1])))
            index += 1
        self.gate.ask()  # last chance to stop with no move applied
        for person, state in moves:
            person.state = state

    def _choice(
        self, key: tuple[str, str], counts: Mapping[tuple[str, str], int]
    ) -> tuple[float, list[tuple[float, str]]]:
        """The probability of leaving the state in one step, and each destination's share
        of the hazard (the competing risks out of the state), from the counts at its start.

        Hazards near the largest float can sum to an infinity, which once made every share
        NaN and sent every agent to the last transition (review of PR #509). Then leaving
        is certain, as 1 - exp(-inf) is, and the shares are taken from the hazards scaled
        by the largest, whose sum is finite."""
        hazards = [
            (self._hazard(transition, counts), transition.destination)
            for transition in self.leaving[key]
        ]
        total = sum(hazard for hazard, _ in hazards)
        if math.isinf(total):
            largest = max(hazard for hazard, _ in hazards)
            scaled = [(hazard / largest, destination) for hazard, destination in hazards]
            whole = sum(share for share, _ in scaled)
            return 1.0, [(share / whole, destination) for share, destination in scaled]
        return -math.expm1(-total * self.step_s), [
            (h / total if total else 0.0, d) for h, d in hazards
        ]

    def _hazard(self, transition: Transition, counts: Mapping[tuple[str, str], int]) -> float:
        """A transition's hazard per second; a contact's share is taken first when the
        product would pass the largest float, so a finite hazard stays finite."""
        if transition.contact is None:
            return transition.rate_per_s
        share = counts.get((transition.population, transition.contact), 0)
        size = self.sizes[transition.population]
        hazard = transition.rate_per_s * share / size
        return hazard if math.isfinite(hazard) else transition.rate_per_s * (share / size)


def _pick(shares: Sequence[tuple[float, str]], draw: float) -> str:
    """The destination whose cumulative share first exceeds ``draw``."""
    reached = 0.0
    for share, destination in shares:
        reached += share
        if draw < reached:
            return destination
    return shares[-1][1]  # rounding left the last share a hair short of 1


def discard() -> None:
    """Free released models: Mesa keeps each in a reference cycle with its agent dict,
    and freezing had stopped every full collection, so each replication's model was kept
    (third review of PR #509: 171 MB a replication at 2,000,000 agents). Called once the
    model is dropped and before the next is built, whose first clock reading would freeze
    the dead model for good. Not under the gate, and bounded: with the agents released,
    only what is still alive is scanned, about 90,000 objects, 0.07 to 0.13 s."""
    gc.collect()


def recorded(
    model: WellMixed, step_s: Fraction, record_every: int, steps: int, first: int = 0
) -> Recorder | None:
    """Run ``model`` for ``steps`` steps of ``step_s`` seconds, giving a ``Recorder`` each
    population state's count at time 0 and after every step; its statistics start at step
    ``first``. ``None`` once the model's ``cancelled()`` is true, which each step asks
    (``WellMixed.step``)."""
    keys = [
        (population.id, state) for population in model.populations for state in population.states
    ]
    found = Recorder(len(keys), step_s, record_every, first)
    rows: list[list[float]] = []
    try:
        for step in range(steps + 1):
            counts = model.counts()
            rows.append([float(counts.get(key, 0)) for key in keys])
            if len(rows) == ROWS or step == steps:
                found.add(np.array(rows))
                rows = []
            if step < steps:
                model.counted = counts
                model.step()
    except Cancelled:
        return None
    return found
