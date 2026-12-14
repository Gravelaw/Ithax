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
as one draw at a time.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import mesa
import numpy as np

__all__ = ["Population", "Transition", "WellMixed"]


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
    ) -> None:
        super().__init__(rng=rng)
        self.populations = tuple(populations)
        self.step_s = step_s
        self.sizes = {population.id: population.count for population in populations}
        self.leaving: dict[tuple[str, str], list[Transition]] = {}
        for transition in transitions:
            key = (transition.population, transition.origin)
            self.leaving.setdefault(key, []).append(transition)
        # Agent creation order: populations in component order, each in the order of its
        # states, the counts of ``initial``.
        self.people: list[Person] = [
            Person(self, population.id, state)
            for population in populations
            for state in population.states
            for _ in range(population.initial.get(state, 0))
        ]

    def counts(self) -> Counter[tuple[str, str]]:
        """How many agents are in each (population, state)."""
        return Counter((person.population, person.state) for person in self.people)

    def step(self) -> None:
        counts = self.counts()
        choices = {key: self._choice(key, counts) for key in self.leaving}
        movers = [person for person in self.people if (person.population, person.state) in choices]
        draws = self.rng.random(2 * len(movers))
        moves: list[tuple[Person, str]] = []
        for index, person in enumerate(movers):
            leave, which = choices[(person.population, person.state)]
            if draws[2 * index] < leave:
                moves.append((person, _pick(which, draws[2 * index + 1])))
        for person, state in moves:
            person.state = state

    def _choice(
        self, key: tuple[str, str], counts: Mapping[tuple[str, str], int]
    ) -> tuple[float, list[tuple[float, str]]]:
        """The probability of leaving the state in one step, and each destination's
        hazard (the competing risks out of the state), from the counts at its start."""
        hazards = [
            (self._hazard(transition, counts), transition.destination)
            for transition in self.leaving[key]
        ]
        total = sum(hazard for hazard, _ in hazards)
        return -math.expm1(-total * self.step_s), [
            (h / total if total else 0.0, d) for h, d in hazards
        ]

    def _hazard(self, transition: Transition, counts: Mapping[tuple[str, str], int]) -> float:
        if transition.contact is None:
            return transition.rate_per_s
        share = counts.get((transition.population, transition.contact), 0)
        return transition.rate_per_s * share / self.sizes[transition.population]


def _pick(shares: Sequence[tuple[float, str]], draw: float) -> str:
    """The destination whose cumulative share first exceeds ``draw``."""
    reached = 0.0
    for share, destination in shares:
        reached += share
        if draw < reached:
            return destination
    return shares[-1][1]  # rounding left the last share a hair short of 1


#: The most steps between two checks of ``cancel`` within a replication.
CHECK_STEPS = 100


def recorded(
    model: WellMixed, record_every: int, steps: int, cancelled: Callable[[], bool]
) -> dict[tuple[str, str], list[float]] | None:
    """Run ``model`` for ``steps`` steps, recording each population state's count at time 0
    and after every ``record_every`` steps; ``None`` once ``cancelled()`` is true, which is
    asked every ``CHECK_STEPS`` steps."""
    found: dict[tuple[str, str], list[float]] = {
        (population.id, state): []
        for population in model.populations
        for state in population.states
    }

    def record() -> None:
        counts = model.counts()
        for key, values in found.items():
            values.append(float(counts.get(key, 0)))

    record()
    for step in range(1, steps + 1):
        if step % CHECK_STEPS == 0 and cancelled():
            return None
        model.step()
        if step % record_every == 0:
            record()
    return found
