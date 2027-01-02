"""The item types a server or a sink tells apart by an attribute, and a server's set-ups
between them (spec 2 "Item types"; #1164)."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import numpy

from ithax.engines.process.samplers import sampler_from_json
from ithax.engines.process.statistics import Tally
from ithax.model.distributions import Sampler

__all__ = ["ItemType", "ServerTypes", "TypeResults"]


@dataclass(eq=False)
class ItemType:
    """One type: ``name`` is empty for the items that match none."""

    name: str
    service: Sampler
    setup: Sampler | None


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
    kept one by one, so a large ``capacity`` costs nothing."""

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
        # The free units that have served something, by their type, in the order they came free.
        self._free: dict[ItemType, deque[int]] = {}
        self._freed = 0
        self._down: deque[ItemType | None] = deque()

    def of(self, name: str) -> ItemType:
        return self._types.get(name, self._other)

    def take(self, kind: ItemType) -> ItemType | None:
        """Takes a free unit for an item of ``kind``: the type it served last, or ``None``."""
        if self._free.get(kind):
            self._free[kind].popleft()
            return kind
        return self._longest_free()

    def give(self, kind: ItemType | None) -> None:
        """A unit whose last type is ``kind`` is free."""
        if kind is None:
            self._fresh += 1
            return
        self._freed += 1
        self._free.setdefault(kind, deque()).append(self._freed)

    def _longest_free(self) -> ItemType | None:
        if self._fresh > 0:
            self._fresh -= 1
            return None
        kind = min((each for each in self._free if self._free[each]), key=self._since)
        self._free[kind].popleft()
        return kind

    def _since(self, kind: ItemType) -> int:
        return self._free[kind][0]

    def stop_free(self) -> None:
        """A free unit fails: the one that has been free the longest."""
        self._down.append(self._longest_free())

    def stop_held(self, kind: ItemType) -> None:
        """The item has left a unit that had failed under it."""
        self._down.append(kind)

    def mend(self) -> None:
        """A failed unit without an item is repaired; it is still set up as it was."""
        self.give(self._down.popleft())

    def setup(self, before: ItemType | None, kind: ItemType, rng: numpy.random.Generator) -> float:
        """The time to set a unit up from ``before`` to ``kind``: 0 for the same type, and for
        the unit's first item."""
        if before is None or before is kind:
            return 0.0
        sampler = self._after.get((before.name, kind.name)) or kind.setup
        return 0.0 if sampler is None else sampler(rng)


def _optional(distribution: Mapping[str, Any] | None) -> Sampler | None:
    return None if distribution is None else sampler_from_json(distribution)
