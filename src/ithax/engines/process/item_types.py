"""The item types a server or a sink tells apart by an attribute, and a server's set-ups
between them (spec 2 "Item types"; #1164)."""

from __future__ import annotations

from bisect import insort
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import numpy

from ithax.engines.process.samplers import sampler_from_json
from ithax.engines.process.statistics import Tally
from ithax.model.distributions import Sampler

__all__ = ["ItemType", "ServerTypes", "TypeResults", "Unit"]


@dataclass(eq=False)
class ItemType:
    """One type: ``name`` is empty for the items that match none."""

    name: str
    service: Sampler
    setup: Sampler | None


@dataclass(frozen=True, eq=False)
class Unit:
    """A unit without an item: the type it served last, ``None`` before its first item, and
    its place in the order in which the units came free."""

    kind: ItemType | None
    since: int

    def suits(self, kind: ItemType | None) -> tuple[bool, bool, int]:
        """Least for the unit that an item of ``kind`` takes."""
        return (self.kind is not kind, self.kind is not None, self.since)


def _matches(settings: Mapping[str, Any]) -> tuple[str, dict[float, str]]:
    """The attribute the types are told by, and each number's type: the first that has it."""
    numbers: dict[float, str] = {}
    for name, each in settings["each"].items():
        numbers.setdefault(float(each["equals"]), name)
    return str(settings["attribute"]), numbers


class TypeResults:
    """A tally of times and a count for each type of a server or a sink."""

    def __init__(self, settings: Mapping[str, Any], tally: Callable[[], Tally]) -> None:
        self.attribute, self._numbers = _matches(settings)
        self.tallies = {name: tally() for name in settings["each"]}
        self.counts = dict.fromkeys(self.tallies, 0)

    def name(self, attributes: Mapping[str, float]) -> str:
        """The type of an item with these attributes, empty when it matches none."""
        return self._numbers.get(attributes.get(self.attribute, 0.0), "")

    def observe(self, name: str, value: float) -> None:
        if name:
            self.tallies[name].observe(value)
            self.counts[name] += 1

    def metrics(self, measure: str) -> dict[str, float]:
        return {
            f"{name}.{key}": value
            for name, tally in self.tallies.items()
            for key, value in tally.metrics(measure).items()
        }


class ServerTypes:
    """A server's service times by type, and the set-up of its units.

    A unit keeps the type it served last. An item takes a free unit that is set up for its
    type; without one, a unit that has served nothing yet, which needs no set-up; otherwise
    the unit that has been free the longest. Only the units that have served something are
    kept one by one, so a large ``capacity`` costs nothing. A free unit that a failure has
    slowed is not here but with what slowed it, as an item takes one only without a free unit
    at full speed (spec 2 "Partial availability")."""

    def __init__(self, settings: Mapping[str, Any], service: Sampler, capacity: int) -> None:
        setup = _optional(settings.get("setup"))
        self._other = ItemType("", service, setup)
        self._types = {
            name: ItemType(
                name,
                _optional(each.get("service")) or service,
                _optional(each.get("setup")) or setup,
            )
            for name, each in settings["each"].items()
        }
        self._after = {
            (earlier, name): sampler_from_json(time)
            for name, each in settings["each"].items()
            for earlier, time in (each.get("setup_after") or {}).items()
        }
        self._fresh = capacity
        # The free full-speed units that have served something, by their type, longest free first.
        self._free: dict[ItemType, deque[Unit]] = {}
        self._freed = 0
        self._down: deque[Unit] = deque()

    def of(self, name: str) -> ItemType:
        return self._types.get(name, self._other)

    def served(self, kind: ItemType | None) -> Unit:
        """The unit that an item of ``kind`` leaves now; None for a unit that has served nothing yet."""
        self._freed += 1
        return Unit(kind, self._freed)

    def take(self, kind: ItemType | None) -> Unit:
        """Takes a free full-speed unit for an item of ``kind``; without one, for a failure,
        the unit that has been free the longest."""
        if kind is not None and self._free.get(kind):
            return self._free[kind].popleft()
        if self._fresh > 0:
            self._fresh -= 1
            return Unit(None, 0)
        longest = min((units for units in self._free.values() if units), key=lambda u: u[0].since)
        return longest.popleft()

    def has_free(self) -> bool:
        return self._fresh > 0 or any(self._free.values())

    def give(self, unit: Unit) -> None:
        """``unit`` is free and at full speed."""
        if unit.kind is None:
            self._fresh += 1
        else:
            insort(self._free.setdefault(unit.kind, deque()), unit, key=lambda each: each.since)

    def stop(self, unit: Unit) -> None:
        """A unit without an item, at full speed, is down."""
        self._down.append(unit)

    def mend(self) -> None:
        """A failed unit without an item is repaired; it is still set up as it was."""
        self.give(self.repaired(self._down.popleft()))

    def repaired(self, unit: Unit) -> Unit:
        """``unit`` again, free from now: a failed unit is not free."""
        return unit if unit.kind is None else self.served(unit.kind)

    def setup(self, before: ItemType | None, kind: ItemType, rng: numpy.random.Generator) -> float:
        """The time to set a unit up from ``before`` to ``kind``: 0 for the same type, and for
        the unit's first item."""
        if before is None or before is kind:
            return 0.0
        sampler = self._after.get((before.name, kind.name)) or kind.setup
        return 0.0 if sampler is None else sampler(rng)


def _optional(distribution: Mapping[str, Any] | None) -> Sampler | None:
    return None if distribution is None else sampler_from_json(distribution)
