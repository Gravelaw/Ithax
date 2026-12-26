"""A routing problem in whole numbers, which is all PyVRP takes (``docs/specs/domains/routing.md``
"Whole numbers").

Distance, time and load each get a unit, with the largest number at most ``STEPS`` of it. Limits,
windows, services and demands are whole multiples of it where they can be, and so are the
distances and travel times of most tables. What is not is rounded, by less than a unit: a
need (a distance, a time, a demand) up and a limit down, so that a plan that fits the
whole numbers fits the problem. Prices are kept exactly where they can be, and otherwise as
finely as leaves a broken limit dearer than anything it saves; they only guide the search:
the cost shown is worked out from the problem (``ithax.engines.routing.plan``)."""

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
#: The most the largest price may be, so that the cost of 2,000 of them is well inside 64 bits.
DEAREST = 2**48
#: The most that every broken limit together may cost, well inside 64 bits.
MOST_PENALTY = 2**60
#: How many times the largest price one unit past a limit costs, at the least.
OUTWEIGHS = 4
#: PyVRP's own greatest penalty, 100,000, for each unit of the dearest leg of the problems it
#: is tuned on (about 1,400 in CVRPLIB's set X).
PENALTY_LEGS = 70
#: The decimals a number may have and still be a whole multiple of a unit.
DECIMALS = 9
#: How far, as a part of itself, a number may be from its decimals (8.2 h is 29519.999999999996 s).
NOISE = 1e-12
Ints = NDArray[np.int64]
#: When service may start, first and last, and how long it takes.
Window = tuple[int, int | None, int]


@dataclass(frozen=True)
class _Unit:
    #: How long, far or heavy one unit is.
    size: Fraction

    def up(self, values: Table | float) -> Ints:
        steps = np.ceil(np.asarray(values) * float(1 / self.size) * (1 - NOISE))
        return np.asarray(steps, dtype=np.int64)

    def down(self, value: float) -> int:
        return math.floor(value * float(1 / self.size) * (1 + NOISE))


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

    #: Its place among the problem's kinds.
    kind: int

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
    """The problem in whole numbers; stops in the problem's order, and the kinds of vehicle whose
    shift holds a whole unit of time. ``clock`` is how many seconds one unit is."""

    distances: Ints
    times: tuple[Ints, ...]
    demands: tuple[int, ...]
    windows: tuple[Window, ...]
    vehicles: tuple[WholeVehicle, ...]
    clock: Fraction
    #: The greatest penalty for one unit past a limit.
    penalty: int


def _money(vehicle: Vehicle, way: _Unit, time: _Unit) -> tuple[Fraction, Fraction, Fraction]:
    """What using ``vehicle``, a unit of distance and a unit of time cost."""
    fixed, distance, second = (
        Fraction(str(price))
        for price in (vehicle.fixed_cost, vehicle.distance_cost, vehicle.time_cost)
    )
    return fixed, distance * way.size, second * time.size


Prices = tuple[int, int, int]


def _prices(
    money: Sequence[tuple[Fraction, Fraction, Fraction]], far: int, long: int, broken: int
) -> tuple[list[Prices], int]:
    """``money`` in whole numbers of one unit, and the penalty for one unit past a limit.
    ``far`` and ``long`` are the longest leg and time, and ``broken`` is by how much a plan can
    pass all its limits. The penalty outweighs what one unit saves, and still fits 64 bits."""
    dearest = max(max(fixed, distance * far + time * long) for fixed, distance, time in money)
    unit = functools.reduce(_shared, (price for prices in money for price in prices))
    most = min(DEAREST, MOST_PENALTY // (OUTWEIGHS * broken))
    if dearest > most * unit:
        unit = dearest / most

    def steps(price: Fraction) -> int:
        return max(round(price / unit), int(price > 0))

    whole_prices = [(steps(f), steps(d), steps(t)) for f, d, t in money]
    leg = max(distance * far + time * long for _, distance, time in whole_prices)
    fixed = max(fixed for fixed, _, _ in whole_prices)
    penalty = max(PENALTY_LEGS * leg, OUTWEIGHS * fixed, 1)
    return whole_prices, min(penalty, MOST_PENALTY // broken)


def _shared(a: Fraction, b: Fraction) -> Fraction:
    """The largest number that both are whole multiples of."""
    return Fraction(
        math.gcd(a.numerator * b.denominator, b.numerator * a.denominator),
        a.denominator * b.denominator,
    )


def _window(stop: Stop, unit: _Unit) -> Window:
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


def _cut(table: Table, limits: Iterable[float | None]) -> Table:
    """``table`` with each leg that no vehicle may drive, being past every one's limit, at twice
    the largest limit: a leg of 1e9 for "no road" would coarsen the unit."""
    given = list(limits)
    if any(limit is None for limit in given):
        return table
    longest = max(limit for limit in given if limit is not None)
    return np.where(table > longest, 2 * longest, table) if longest > 0 else table


def _within(problem: Problem, ways: Table, travel: Sequence[Table]) -> Problem:
    """``problem`` without the limits that no route comes to, were it to make every stop, each
    leg the longest."""
    stops, vehicles = problem.stops, problem.vehicles
    legs = len(stops) + 1
    way = legs * float(ways.max())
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


def _units(problem: Problem, ways: Table, travel: Sequence[Table]) -> tuple[_Unit, _Unit, _Unit]:
    """The units of distance, time and load."""
    stops, vehicles = problem.stops, problem.vehicles
    clock = [n for s in stops for n in (s.service, s.earliest, s.latest)]
    clock += [n for v in vehicles for n in (v.earliest, v.latest, v.max_time)]
    loads = [*(stop.demand for stop in stops), *(v.capacity for v in vehicles)]
    return (
        _unit((v.max_distance or 0.0 for v in vehicles), [ways]),
        _unit((n or 0.0 for n in clock), travel),
        _unit(n or 0.0 for n in loads),
    )


def _broken(problem: Problem, load: int, far: int, long: int) -> int:
    """No less than what a plan can pass its limits by, added up for whichever of load, distance
    and time that is the most for. There are at most two legs to a stop."""
    vehicles, legs = problem.vehicles, 2 * len(problem.stops)
    passed = [1]
    if any(v.capacity is not None for v in vehicles):
        passed.append(load)
    if any(v.max_distance is not None for v in vehicles):
        passed.append(legs * far)
    if any(v.latest is not None or v.max_time is not None for v in vehicles) or any(
        stop.latest is not None for stop in problem.stops
    ):  # late by a leg and a service after the window before
        passed.append(3 * legs * long)
    return max(passed)


def _longest(
    tables: Sequence[Ints], windows: Sequence[Window], vehicles: Sequence[Vehicle], unit: _Unit
) -> int:
    """The largest number of units of time in the problem."""
    ends = [n or 0 for window in windows for n in window]
    limits = [n for v in vehicles for n in (v.earliest, v.latest, v.max_time) if n is not None]
    return max(*(int(table.max()) for table in tables), *ends, *(int(unit.up(n)) for n in limits))


def whole(problem: Problem) -> Whole:
    """``problem`` in whole numbers."""
    # One table of travel times for each speed, or the one table given.
    speeds = [None if problem.times is not None else v.speed for v in problem.vehicles]
    tables = {speed: problem.travel(v) for speed, v in zip(speeds, problem.vehicles, strict=True)}
    shifts = [None if v.latest is None else v.latest - v.earliest for v in problem.vehicles]
    outs = [
        v.max_time if v.max_time is not None else s
        for v, s in zip(problem.vehicles, shifts, strict=True)
    ]
    travel = [_cut(table, outs) for table in tables.values()]
    ways = _cut(problem.ways, (v.max_distance for v in problem.vehicles))
    problem = _within(problem, ways, travel)
    way, time, load = _units(problem, ways, travel)

    distances, times = way.up(ways), tuple(time.up(table) for table in travel)
    demands = tuple(int(load.up(stop.demand)) for stop in problem.stops)
    windows = tuple(_window(stop, time) for stop in problem.stops)
    # At least 1, so that a price of nothing here, all places being one, is still of its size.
    far = max(int(distances.max()), 1)
    long = max(_longest(times, windows, problem.vehicles, time), 1)
    prices, penalty = _prices(
        [_money(v, way, time) for v in problem.vehicles],
        far,
        long,
        _broken(problem, sum(demands), far, long),
    )

    def down(unit: _Unit, limit: float | None) -> int | None:
        return None if limit is None else unit.down(limit)

    vehicles = [
        WholeVehicle(
            kind=kind,
            capacity=down(load, v.capacity),
            earliest=int(time.up(v.earliest)),
            latest=down(time, v.latest),
            max_distance=down(way, v.max_distance),
            max_time=down(time, v.max_time),
            fixed_cost=fixed,
            distance_cost=distance,
            time_cost=second,
            profile=list(tables).index(speeds[kind]),
        )
        for kind, (v, (fixed, distance, second)) in enumerate(
            zip(problem.vehicles, prices, strict=True)
        )
    ]
    return Whole(
        distances=distances,
        times=times,
        demands=demands,
        windows=windows,
        vehicles=tuple(v for v in vehicles if v.latest is None or v.earliest <= v.latest),
        clock=time.size,
        penalty=penalty,
    )
