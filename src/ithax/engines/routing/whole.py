"""A routing problem in whole numbers, which is all PyVRP takes (``docs/specs/domains/routing.md``
"Whole numbers").

Distance, time and load each get a unit, with the largest number at most ``STEPS`` of it. Limits,
windows, services and demands are whole multiples of it where they can be, and so are the
distances and travel times of most tables. What is not is rounded, by less than a unit: a
need (a distance, a time, a demand) up and a limit down, so that a plan that fits the
whole numbers fits the problem. Prices are rounded to a thousandth of the largest, and only
guide the search: the cost shown is worked out from the problem (``ithax.engines.routing.plan``)."""

from __future__ import annotations

import functools
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction

import numpy as np
from numpy.typing import NDArray

from ithax.engines.routing.problem import Problem, Stop, Table, Vehicle

__all__ = ["Whole", "WholeVehicle", "whole"]

#: The most units a number may have.
STEPS = 2**20
#: The largest price of a unit of distance or time.
PRICE_STEPS = 1_000
#: The largest price of using a vehicle, far under what 64 bits hold for ``MAX_STOPS`` of them.
FIXED_STEPS = 2**44
#: The decimals a number may have and still be a whole multiple of a unit.
DECIMALS = 9
#: How far, as a part of itself, a number may be from its decimals (8.2 h is 29519.999999999996 s).
NOISE = 1e-12
#: How far from a whole number, in units, a product of floats is still taken as that number.
SLACK = 1e-7

Ints = NDArray[np.int64]


@dataclass(frozen=True)
class _Unit:
    #: How long, far or heavy one unit is.
    size: Fraction

    def up(self, values: Table | float) -> Ints:
        steps = np.ceil(np.asarray(values) * float(1 / self.size) - SLACK)
        return np.asarray(steps, dtype=np.int64)

    def down(self, value: float) -> int:
        return math.floor(value * float(1 / self.size) + SLACK)


def _multiple(values: Table) -> Fraction | None:
    """The largest number that every one of ``values`` is a whole multiple of, if there is one
    of at most ``DECIMALS`` decimals and none of them is more than ``STEPS`` of it."""
    for decimals in range(DECIMALS + 1):
        steps = np.rint(values * 10.0**decimals)
        if steps.max() >= 2**62:
            return None
        if np.all(np.abs(steps / 10.0**decimals - values) <= NOISE * values):
            shared = int(np.gcd.reduce(steps.astype(np.int64)))
            return Fraction(shared, 10**decimals) if steps.max() <= STEPS * shared else None
    return None


def _unit(firm: Iterable[float], tables: Sequence[Table] = ()) -> _Unit:
    """The unit for the numbers a user sets, ``firm``, and the ``tables`` of ways between places."""
    given = np.array([value for value in firm if value > 0], dtype=np.float64)
    values = np.concatenate([given, *(table[table > 0] for table in tables)])
    if values.size == 0:
        return _Unit(Fraction(1))
    size = _multiple(values)
    if size is None and given.size:  # the tables alone are rounded, to a part of the firm unit
        firm_size = _multiple(given)
        parts = 0 if firm_size is None else math.floor(STEPS * firm_size / Fraction(values.max()))
        size = firm_size / parts if firm_size is not None and parts else None
    return _Unit(Fraction(values.max()) / STEPS if size is None else size)


@dataclass(frozen=True)
class WholeVehicle:
    """A kind of vehicle; ``None`` is a limit it has not, or can never reach."""

    capacity: int | None
    earliest: int
    latest: int | None
    max_distance: int | None
    max_time: int | None
    fixed_cost: int
    distance_cost: int
    time_cost: int
    #: Which of ``Whole.times`` it travels by.
    profile: int


@dataclass(frozen=True, eq=False)
class Whole:
    """The problem in whole numbers; stops and vehicles in the problem's order. ``clock`` is
    how many seconds one unit of time is."""

    distances: Ints
    times: tuple[Ints, ...]
    demands: tuple[int, ...]
    #: For each stop, when service may start, first and last, and how long it takes.
    windows: tuple[tuple[int, int | None, int], ...]
    vehicles: tuple[WholeVehicle, ...]
    clock: Fraction

    @property
    def largest(self) -> int:
        """The largest whole number that a limit can be broken by at one stop."""
        limits = [
            n for v in self.vehicles for n in (v.latest, v.max_time, v.max_distance, v.earliest)
        ]
        ends = [n for window in self.windows for n in window]
        tables = [int(table.max()) for table in (self.distances, *self.times)]
        return max(n or 0 for n in (*limits, *ends, *tables, *self.demands))

    @property
    def dearest(self) -> int:
        """The most one leg can cost, or one vehicle if that is more than 70 legs."""
        far = int(self.distances.max())
        legs = [
            v.distance_cost * far + v.time_cost * int(self.times[v.profile].max())
            for v in self.vehicles
        ]
        return max(*legs, *(v.fixed_cost // 70 for v in self.vehicles), 1)


def _money(vehicle: Vehicle, way: _Unit, time: _Unit) -> tuple[Fraction, Fraction, Fraction]:
    """What using ``vehicle``, a unit of distance and a unit of time cost."""
    fixed, distance, second = (
        Fraction(str(price))
        for price in (vehicle.fixed_cost, vehicle.distance_cost, vehicle.time_cost)
    )
    return fixed, distance * way.size, second * time.size


def _prices(money: Sequence[tuple[Fraction, Fraction, Fraction]]) -> list[tuple[int, int, int]]:
    """``money`` in whole numbers of one unit, the same for every kind of vehicle."""
    dearest = max(max(distance, time) for _, distance, time in money)
    fixed = max(fixed for fixed, _, _ in money)
    unit = functools.reduce(_shared, (price for prices in money for price in prices))
    if dearest > PRICE_STEPS * unit or fixed > FIXED_STEPS * unit:
        unit = (dearest or fixed) / PRICE_STEPS

    def steps(price: Fraction) -> int:
        return min(max(round(price / unit), int(price > 0)), FIXED_STEPS)

    return [(steps(f), steps(d), steps(t)) for f, d, t in money]


def _shared(a: Fraction, b: Fraction) -> Fraction:
    """The largest number that both are whole multiples of."""
    return Fraction(
        math.gcd(a.numerator * b.denominator, b.numerator * a.denominator),
        a.denominator * b.denominator,
    )


def _window(stop: Stop, unit: _Unit) -> tuple[int, int | None, int]:
    """The window and the service of ``stop``. One moment that falls between two units is the
    earlier one, and the service is a unit longer to make up for it."""
    opens, service = int(unit.up(stop.earliest)), int(unit.up(stop.service))
    if stop.latest is None:
        return opens, None, service
    closes = unit.down(stop.latest)
    return (opens, closes, service) if opens <= closes else (closes, closes, service + 1)


def _reached(limit: float | None, most: float) -> float | None:
    """``limit``, or ``None`` when no route comes to it: it would only coarsen the unit."""
    return None if limit is None or limit > most * (1 + 1e-9) else limit


def _within(problem: Problem, travel: Sequence[Table]) -> Problem:
    """``problem`` without the limits that no route comes to, were it to make every stop, each
    leg the longest."""
    stops, vehicles = problem.stops, problem.vehicles
    legs = len(stops) + 1
    way = legs * float(problem.ways.max())
    load = math.fsum(stop.demand for stop in stops)
    time = (
        max(*(stop.earliest for stop in stops), *(v.earliest for v in vehicles))
        + legs * max(float(table.max()) for table in travel)
        + math.fsum(stop.service for stop in stops)
    )
    return replace(
        problem,
        stops=tuple(replace(stop, latest=_reached(stop.latest, time)) for stop in stops),
        vehicles=tuple(
            replace(
                v,
                capacity=_reached(v.capacity, load),
                latest=_reached(v.latest, time),
                max_distance=_reached(v.max_distance, way),
                max_time=_reached(v.max_time, time),
            )
            for v in vehicles
        ),
    )


def _units(problem: Problem, travel: Sequence[Table]) -> tuple[_Unit, _Unit, _Unit]:
    """The units of distance, time and load."""
    stops, vehicles = problem.stops, problem.vehicles
    clock = [n for s in stops for n in (s.service, s.earliest, s.latest)]
    clock += [n for v in vehicles for n in (v.earliest, v.latest, v.max_time)]
    loads = [*(stop.demand for stop in stops), *(v.capacity for v in vehicles)]
    return (
        _unit((v.max_distance or 0.0 for v in vehicles), [problem.ways]),
        _unit((n or 0.0 for n in clock), travel),
        _unit(n or 0.0 for n in loads),
    )


def whole(problem: Problem) -> Whole:
    """``problem`` in whole numbers."""
    # One table of travel times for each speed, or the one table given.
    speeds = [None if problem.times is not None else v.speed for v in problem.vehicles]
    tables = {speed: problem.travel(v) for speed, v in zip(speeds, problem.vehicles, strict=True)}
    travel = list(tables.values())
    problem = _within(problem, travel)
    way, time, load = _units(problem, travel)
    prices = _prices([_money(v, way, time) for v in problem.vehicles])

    def down(unit: _Unit, limit: float | None) -> int | None:
        return None if limit is None else unit.down(limit)

    def opens(v: Vehicle) -> int:  # a shift shorter than a unit is one moment inside it
        first = int(time.up(v.earliest))
        return first if v.latest is None else min(first, time.down(v.latest))

    return Whole(
        distances=way.up(problem.ways),
        times=tuple(time.up(table) for table in travel),
        demands=tuple(int(load.up(stop.demand)) for stop in problem.stops),
        windows=tuple(_window(stop, time) for stop in problem.stops),
        vehicles=tuple(
            WholeVehicle(
                capacity=down(load, v.capacity),
                earliest=opens(v),
                latest=down(time, v.latest),
                max_distance=down(way, v.max_distance),
                max_time=down(time, v.max_time),
                fixed_cost=fixed,
                distance_cost=distance,
                time_cost=second,
                profile=list(tables).index(speed),
            )
            for v, speed, (fixed, distance, second) in zip(
                problem.vehicles, speeds, prices, strict=True
            )
        ),
        clock=time.size,
    )
