"""A well-mixed population model on Mesa (spec 5 "Agent-based models"; #441, #1033).

The model is a ``mesa.Model`` given the replication's generator (``<seed>:<replication>:@agents``),
which Mesa keeps as ``model.rng``. The agents are one NumPy array that holds the state each is
in, in creation order, and a step works on whole parts of it at once (owner decision,
``docs/decisions/2026-12-26-whole-array-steps-in-numpy.md``). One ``step`` is spec 5's:

- the hazards are computed from the counts at the start of the step: a transition's rate
  r, or r * (agents in ``contact``) / ``count``;
- each agent in a state with transitions leaves it with probability 1 - exp(-H dt), H the
  sum of the hazards out of its state (competing risks), and if it leaves takes
  transition i with probability r_i / H;
- two draws per agent that can move, one for whether it leaves and one for which
  transition, taken in component order of the populations, then in agent creation order;
- all moves apply together at the end of the step.

NumPy gives the draws of one call in the same order as one draw at a time, so a seed gives the
counts it gave when each agent was an object of its own. Before the first step, ``mesa.Model``
itself takes one draw from the generator, ``integers(int32 max)``, the seed of its ``random``;
the first agent's first draw is the one after it
(``test_one_step_follows_spec_5_draw_by_draw`` works a step by hand).

``cancelled`` is asked before the agents are created, before each step and before a step's
moves are applied, and within a step after each ``CHUNK`` of agents. The moves are applied
whole, so a cancel never leaves a step half applied.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

import mesa
import numpy as np

from ithax.engines.stepped import Recorder

__all__ = ["CHUNK", "Cancelled", "Crowd", "Population", "Transition", "WellMixed", "recorded"]

#: The agents worked on at once: their draws take 16 MB, and about 0.1 s at most passed
#: between two questions whether to stop, at 10,000,000 agents, where spec 1 asks for one a second.
CHUNK = 1_000_000
#: The size each population of a ``Crowd`` has at least about: the chance left in a count is about
#: a millionth of the population.
CROWD = 10**12
#: The steps whose counts are held before a ``Recorder`` takes them.
ROWS = 1_000


class Cancelled(Exception):
    """``cancelled()`` was true while the model was built or stepped."""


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


class WellMixed(mesa.Model):  # type: ignore[misc]  # Mesa ships no type information
    """The populations and transitions of one scenario, in one replication."""

    def __init__(
        self,
        populations: Sequence[Population],
        transitions: Sequence[Transition],
        step_s: float,
        rng: np.random.Generator,
        cancelled: Callable[[], bool] = _never,
    ) -> None:
        super().__init__(rng=rng)
        self.cancelled = cancelled
        self.step_s = step_s
        self.sizes = {population.id: population.count for population in populations}
        #: Each (population, state); an agent holds its number in this list.
        self.keys = [
            (population.id, state) for population in populations for state in population.states
        ]
        numbers = {key: number for number, key in enumerate(self.keys)}
        self.leaving: dict[int, list[tuple[Transition, int]]] = {}
        for transition in transitions:
            origin = numbers[transition.population, transition.origin]
            destination = numbers[transition.population, transition.destination]
            self.leaving.setdefault(origin, []).append((transition, destination))
        #: How many agents are in each of ``keys``, and how many of them stand for one.
        self.totals = np.array(
            [item.initial.get(state, 0) for item in populations for state in item.states],
            dtype=np.int64,
        )
        self.scales = np.ones(len(self.keys), dtype=np.int64)
        self._ask()
        self._create()

    def _create(self) -> None:
        """Agent creation order: populations in component order, each in that of its states."""
        numbers = np.arange(len(self.keys), dtype=np.min_scalar_type(len(self.keys)))
        self.people = np.repeat(numbers, self.totals)

    def _ask(self) -> None:
        if self.cancelled():
            raise Cancelled

    def counts(self) -> Counter[tuple[str, str]]:
        """How many agents are in each (population, state)."""
        return Counter(dict(zip(self.keys, self.totals.tolist(), strict=True)))

    def step(self) -> None:
        """One step; ``Cancelled``, with no move applied, when ``cancelled()`` is true before it
        or at a question within it."""
        self._ask()
        counts = self.counts()
        choices = {number: self._choice(number, counts) for number in self.leaving}
        chances = np.full(len(self.keys), np.nan)  # NaN: no transition out, and no draw
        for number, (leave, _) in choices.items():
            chances[number] = leave
        moves: list[tuple[np.ndarray, np.ndarray]] = []
        for start in range(0, len(self.people), CHUNK):
            moves.append(self._moves(start, chances, choices))
            self._ask()
        for agents, states in moves:
            self.totals -= np.bincount(self.people[agents], minlength=len(self.keys))
            self.totals += np.bincount(states, minlength=len(self.keys))
            self.people[agents] = states

    def _moves(
        self,
        start: int,
        chances: np.ndarray,
        choices: Mapping[int, tuple[float, list[tuple[float, int]]]],
    ) -> tuple[np.ndarray, np.ndarray]:
        """The agents among the ``CHUNK`` from ``start`` that leave their state, and the state
        each goes to. The agents that can move take two draws each, in creation order."""
        people = self.people[start : start + CHUNK]
        chance = chances[people]
        able = np.flatnonzero(~np.isnan(chance))
        draws = self.rng.random((len(able), 2))
        gone = draws[:, 0] < chance[able]
        agents, which = able[gone], draws[gone, 1]
        origins = people[agents]
        states = np.empty_like(origins)
        for number, (_, shares) in choices.items():
            here = origins == number
            states[here] = _pick(shares, which[here])
        return agents + start, states

    def _choice(
        self, number: int, counts: Mapping[tuple[str, str], int]
    ) -> tuple[float, list[tuple[float, int]]]:
        """The probability of leaving the state in one step, and each destination's share
        of the hazard (the competing risks out of the state), from the counts at its start.

        Hazards near the largest float can sum to an infinity, which once made every share
        NaN and sent every agent to the last transition (review of PR #509). Then leaving
        is certain, as 1 - exp(-inf) is, and the shares are taken from the hazards scaled
        by the largest, whose sum is finite."""
        hazards = [
            (self._hazard(transition, counts), destination)
            for transition, destination in self.leaving[number]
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


class Crowd(WellMixed):
    """The same model with populations so large (``CROWD``) that chance leaves no mark, for the
    check at half the step (``step_check``). Nobody is held one by one: how many of a state's
    agents leave it for each other state is one draw, which has the distribution that two draws
    for each of them have together."""

    def _create(self) -> None:
        factors = {name: max(1, CROWD // size) for name, size in self.sizes.items()}
        self.sizes = {name: size * factors[name] for name, size in self.sizes.items()}
        self.scales = np.array([factors[name] for name, _ in self.keys], dtype=np.int64)
        self.totals = self.totals * self.scales

    def step(self) -> None:
        self._ask()
        counts = self.counts()
        change = np.zeros_like(self.totals)
        for number in self.leaving:
            leave, shares = self._choice(number, counts)
            chances = [leave * share for share, _ in shares]
            drawn = self.rng.multinomial(self.totals[number], [*chances, 1 - leave])[:-1]
            change[number] -= drawn.sum()
            for (_, destination), moved in zip(shares, drawn, strict=True):
                change[destination] += moved
        self.totals = self.totals + change


def _pick(shares: Sequence[tuple[float, int]], draws: np.ndarray) -> np.ndarray:
    """For each draw, the destination whose cumulative share first exceeds it; the last one
    when rounding left the shares a hair short of 1."""
    reached = np.cumsum([share for share, _ in shares])
    places = np.searchsorted(reached, draws, side="right")
    return np.array([state for _, state in shares])[np.minimum(places, len(shares) - 1)]


def recorded(
    model: WellMixed, step_s: Fraction, record_every: int, steps: int, first: int = 0
) -> Recorder | None:
    """Run ``model`` for ``steps`` steps of ``step_s`` seconds, giving a ``Recorder`` each
    population state's count at time 0 and after every step; its statistics start at step
    ``first``. ``None`` once the model's ``cancelled()`` is true, which each step asks
    (``WellMixed.step``)."""
    found = Recorder(len(model.keys), step_s, record_every, first)
    rows: list[np.ndarray] = []
    try:
        for step in range(steps + 1):
            rows.append(model.totals / model.scales)
            if len(rows) == ROWS or step == steps:
                found.add(np.array(rows))
                rows = []
            if step < steps:
                model.step()
    except Cancelled:
        return None
    return found
