"""What a routing problem asks (``docs/specs/domains/routing.md`` "The problem").

Every number is in base units: metres, seconds, and any one unit for demand and for money. A
``Problem`` that cannot be meant raises ``ValueError``: the model layer, which will refuse such
a model with an issue, is the one that speaks to the user."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

__all__ = ["LARGEST", "MAX_STOPS", "SMALLEST", "Depot", "Problem", "Stop", "Vehicle"]

#: The most stops of the published problems the engine is judged by (CVRPLIB, set X).
MAX_STOPS = 1_000
#: The sizes a number other than 0 may have, so that no sum or product of them leaves the floats.
SMALLEST, LARGEST = 1e-9, 1e12


@dataclass(frozen=True)
class Depot:
    """Where vehicles start and end."""

    id: str
    x: float = 0.0
    y: float = 0.0


@dataclass(frozen=True)
class Stop:
    """A place one vehicle visits once. Its ``service`` starts from ``earliest`` to ``latest``;
    a vehicle that comes too soon waits."""

    id: str
    demand: float = 0.0
    x: float = 0.0
    y: float = 0.0
    service: float = 0.0
    earliest: float = 0.0
    latest: float | None = None


@dataclass(frozen=True)
class Vehicle:
    """``count`` equal vehicles, each making one route or none. ``None`` is no limit. A used
    vehicle costs ``fixed_cost`` and so much for each metre and each second it is out."""

    id: str
    start: str
    end: str
    count: int = 1
    capacity: float | None = None
    earliest: float = 0.0
    latest: float | None = None
    max_distance: float | None = None
    max_time: float | None = None
    fixed_cost: float = 0.0
    distance_cost: float = 1.0
    time_cost: float = 0.0
    speed: float | None = None

    @property
    def timed(self) -> bool:
        """Whether this kind has a limit or a price on time."""
        return self.latest is not None or self.max_time is not None or self.time_cost > 0


Table = NDArray[np.float64]


@dataclass(frozen=True, eq=False)
class Problem:
    """Depots, stops and vehicles, and how far apart the places are.

    ``distances[i, j]`` is the way from place i to place j, the depots first and then the stops,
    each in its order; without it, distances are straight lines between coordinates. Travel
    times are ``times``, or else each distance at the vehicle's ``speed``."""

    depots: tuple[Depot, ...]
    stops: tuple[Stop, ...]
    vehicles: tuple[Vehicle, ...]
    distances: Table | None = None
    times: Table | None = None
    #: The distances used: the table given, or the straight lines.
    ways: Table = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._check_ids()
        self._check_numbers()
        size = len(self.depots) + len(self.stops)
        for table in (self.distances, self.times):
            if table is not None:
                _check_table(table, size)
        object.__setattr__(
            self, "ways", self._straight() if self.distances is None else self.distances
        )
        timed = any(v.timed for v in self.vehicles) or any(
            s.latest is not None or s.earliest > 0 for s in self.stops
        )
        if timed and self.times is None and any(v.speed is None for v in self.vehicles):
            raise ValueError("a limit or a price on time needs a table of times or every speed")

    @property
    def places(self) -> list[Depot | Stop]:
        """The depots and then the stops: the rows of the tables."""
        return [*self.depots, *self.stops]

    def _check_ids(self) -> None:
        if not self.depots or not self.stops or not self.vehicles:
            raise ValueError("a routing problem needs a depot, a stop and a vehicle")
        if len(self.stops) > MAX_STOPS:
            raise ValueError(f"{len(self.stops)} stops are more than {MAX_STOPS}")
        places = [place.id for place in self.places]
        kinds = [vehicle.id for vehicle in self.vehicles]
        if len(set(places)) < len(places) or len(set(kinds)) < len(kinds):
            raise ValueError("two places or two kinds of vehicle share an id")
        depots = {depot.id for depot in self.depots}
        if any(not {v.start, v.end} <= depots for v in self.vehicles):
            raise ValueError("a vehicle starts or ends at a depot that is not there")
        if any(v.count < 1 for v in self.vehicles):
            raise ValueError("a kind of vehicle needs a count of 1 or more")

    def _check_numbers(self) -> None:
        for stop in self.stops:
            _check((stop.demand, stop.service, stop.earliest, stop.latest))
            if stop.latest is not None and stop.latest < stop.earliest:
                raise ValueError(f"the window of {stop.id} ends before it starts")
        for v in self.vehicles:
            _check((v.capacity, v.earliest, v.latest, v.max_distance, v.max_time))
            _check((v.fixed_cost, v.distance_cost, v.time_cost, v.speed))
            if v.speed == 0:
                raise ValueError("a vehicle's speed is 0")
            if v.latest is not None and v.latest <= v.earliest:
                raise ValueError(f"the shift of {v.id} ends before it starts")
        for place in self.places:
            _check((abs(place.x), abs(place.y)))
        if not any(v.fixed_cost or v.distance_cost or v.time_cost for v in self.vehicles):
            raise ValueError("no vehicle costs anything, so every plan is as good as another")

    def _straight(self) -> Table:
        x = np.array([place.x for place in self.places], dtype=np.float64)
        y = np.array([place.y for place in self.places], dtype=np.float64)
        return np.hypot(x[:, None] - x[None, :], y[:, None] - y[None, :])

    def travel(self, vehicle: Vehicle) -> Table:
        """The travel times of ``vehicle``; zeros when the problem has no times at all."""
        if self.times is not None:
            return self.times
        if vehicle.speed is None:
            return np.zeros_like(self.ways)
        return self.ways / vehicle.speed


def _check(values: Iterable[float | None]) -> None:
    for value in values:
        if value is not None and value != 0 and not SMALLEST <= value <= LARGEST:
            raise ValueError(f"{value} is not 0 or from {SMALLEST} to {LARGEST}")


def _check_table(table: Table, size: int) -> None:
    if table.shape != (size, size):
        raise ValueError(f"a table of {table.shape} does not fit {size} places")
    if not np.all((table == 0) | ((table >= SMALLEST) & (table <= LARGEST))):
        raise ValueError(f"a table holds a number that is not 0 or from {SMALLEST} to {LARGEST}")
    if np.any(np.diagonal(table) != 0):
        raise ValueError("the way from a place to itself is not 0")
