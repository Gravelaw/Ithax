"""A routing problem in whole numbers, which is all PyVRP takes (``docs/specs/domains/routing.md``
"Whole numbers").

Distance, time and load each get a unit, with the largest number at most ``STEPS`` of it. Limits,
windows, services and demands are whole multiples of it where they can be, and so are the
distances and travel times of most tables. What is not is rounded, by less than a unit: a
need (a distance, a time, a demand) up and a limit down, so that a plan that fits the
whole numbers fits the problem. The clock starts when the first vehicle can, so that the date
does not coarsen it. Prices are kept exactly where they can be, and otherwise as finely as
leaves a limit broken by a thousandth of the largest number dearer than anything it saves, or
by a single unit when asked for (``firm``); they only guide the search: the cost shown is worked
out from the problem (``ithax.engines.routing.plan``)."""

from __future__ import annotations

import functools
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction

import numpy as np
from numpy.typing import NDArray

from ithax.engines.routing.problem import SMALLEST, Problem, Stop, Table, Vehicle

__all__ = ["Whole", "WholeVehicle", "whole"]

#: The most units a number may have and still be kept exactly: a day in seconds, 131 km in metres.
STEPS = 2**17
#: The units of the largest number when it is rounded. More would leave prices too few steps.
ROUNDED_STEPS = 2**14
#: The most the largest price may be, so that the cost of 2,000 of them is well inside 64 bits.
DEAREST = 2**48
#: The most that every broken limit together may cost, well inside 64 bits.
MOST_PENALTY = 2**60
#: How many times the largest price it costs, at the least, to pass a limit by a unit that
#: counts: the smallest there is, or this part of the largest number if that is more.
OUTWEIGHS = 4
COUNTS = 1_000
#: PyVRP's own greatest penalty, 100,000, for each unit of the dearest leg of the problems it
#: is tuned on (about 1,400 in CVRPLIB's set X).
PENALTY_LEGS = 70
#: The decimals a number may have and still be a whole multiple of a unit.
DECIMALS = 9
#: How far, as a part of itself, a number may be from its decimals (8.2 h is 29519.999999999996 s).
NOISE = 1e-12
MINUTE = 60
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
    top = Fraction(values.max())
    size = _multiple(values)
    if size is None and given.size:  # the tables alone are rounded, to a part of the firm unit
        size = _multiple(given)
        if size is not None:
            size = None if top > STEPS * size else size / max(1, ROUNDED_STEPS * size // top)
    return _Unit(top / ROUNDED_STEPS if size is None else size)


def _load_unit(loads: Sequence[float]) -> tuple[_Unit, int]:
    """The unit of load, and how many of it make the smallest load there is. A few large units
    are cut into more, so that one too many weighs like a leg too far or a stop too late."""
    unit = _unit(loads)
    top = max(int(unit.up(max(loads))), 1)
    parts = max(1, ROUNDED_STEPS // top)
    return _Unit(unit.size / parts), parts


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
    shift holds a whole unit of time. ``clock`` is how many seconds one unit is, and ``begins``
    the second at which the units start."""

    distances: Ints
    times: tuple[Ints, ...]
    demands: tuple[int, ...]
    windows: tuple[Window, ...]
    vehicles: tuple[WholeVehicle, ...]
    clock: Fraction
    begins: float
    #: The greatest penalty for one unit past a limit.
    penalty: int
    #: Whether that outweighs what passing a limit by a single unit saves.
    firm: bool


def _money(vehicle: Vehicle, way: _Unit, time: _Unit) -> tuple[Fraction, Fraction, Fraction]:
    """What using ``vehicle``, a unit of distance and a unit of time cost."""
    fixed, distance, second = (
        Fraction(str(price))
        for price in (vehicle.fixed_cost, vehicle.distance_cost, vehicle.time_cost)
    )
    return fixed, distance * way.size, second * time.size


Prices = tuple[int, int, int]


@dataclass(frozen=True)
class _Room:
    """How the limits can be passed: ``passed``, no less than what a plan can pass them by in
    all, ``counts``, the fewest units past one of them that count (``COUNTS``), and ``firm``,
    whether no limit can be passed by less."""

    passed: int
    counts: int
    firm: bool


def _prices(
    money: Sequence[tuple[Fraction, Fraction, Fraction]], far: int, long: int, room: _Room
) -> tuple[list[Prices], int]:
    """``money`` in whole numbers of one unit, and the greatest penalty for one unit past a limit.
    ``far`` and ``long`` are the longest leg and time. The penalty outweighs what passing a limit
    by ``room.counts`` saves, and still fits 64 bits."""
    dearest = max(max(fixed, distance * far + time * long) for fixed, distance, time in money)
    unit = functools.reduce(_shared, (price for prices in money for price in prices))
    greatest = MOST_PENALTY // room.passed
    most = min(DEAREST, greatest * room.counts // OUTWEIGHS)
    if dearest > most * unit:
        unit = dearest / most

    def steps(price: Fraction) -> int:
        return max(round(price / unit), int(price > 0))

    whole_prices = [(steps(f), steps(d), steps(t)) for f, d, t in money]
    leg = max(distance * far + time * long for _, distance, time in whole_prices)
    fixed = max(fixed for fixed, _, _ in whole_prices)
    penalty = -(-max(PENALTY_LEGS * leg, OUTWEIGHS * fixed, 1) // room.counts)
    return whole_prices, min(penalty, greatest)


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


def _cut(table: Table, limits: Iterable[float | None], size: float = 0.0) -> Table:
    """``table`` with each leg that no vehicle may drive, being past every one's limit, at twice
    the largest limit: a leg of 1e9 for "no road" would coarsen the unit. ``size`` is that of
    the numbers whose differences the limits are, which are off by a part of it."""
    given = [math.inf if limit is None else limit for limit in limits]
    longest = max(given)
    if longest in (0, math.inf):
        return table
    return np.where(table > longest + 1e-9 * max(longest, size), 2 * longest, table)


def _drivable(problem: Problem, tables: Sequence[Table]) -> tuple[Table, list[Table]]:
    """The ways and the travel times without the legs that no vehicle may drive."""
    vehicles = problem.vehicles
    shifts = [None if v.latest is None else v.latest - v.earliest for v in vehicles]
    outs = [s if v.max_time is None else v.max_time for v, s in zip(vehicles, shifts, strict=True)]
    clock = max(v.latest or 0.0 for v in vehicles)
    travel = [_cut(table, outs, clock) for table in tables]
    return _cut(problem.ways, [v.max_distance for v in vehicles]), travel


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


def _since(moment: float, begins: float) -> float:
    """``moment`` counted from ``begins``. The noise of the clock's reading would weigh more in
    the smaller number, so it is taken out."""
    past = max(moment - begins, 0.0)  # below 0 it is noise: nothing is before the start
    for decimals in range(DECIMALS + 1):
        near = round(past, decimals)
        if abs(near - past) <= NOISE * moment:
            return near
    return past


def _soonest(problem: Problem, longest: float) -> float:
    """When a vehicle may as well leave, if it could leave sooner: the ``longest`` leg before the
    first stop opens or, with stops that are always open, as long before the first moment there
    is as it takes to make all of those, or as any vehicle may be out. Nothing makes a route
    wait or late before that moment, so leaving later neither lengthens it nor breaks a limit."""
    stops, vehicles = problem.stops, problem.vehicles
    moments = [n for s in stops for n in (s.earliest or None, s.latest)]
    moments += [n for v in vehicles for n in (v.earliest or None, v.latest)]
    first = min((moment for moment in moments if moment is not None), default=0.0)
    free = [stop.service for stop in stops if stop.earliest == 0]
    busy = (len(free) + 1) * longest + math.fsum(free)
    out = max((v.max_time or math.inf for v in vehicles if v.earliest == 0), default=math.inf)
    return max(min(stop.earliest for stop in stops) - longest, first - min(busy, out))


def _from_the_start(problem: Problem, longest: float, spare: float) -> tuple[Problem, float]:
    """``problem`` with its clock at 0 when the first vehicle leaves or the first window ends, and
    that moment. A vehicle leaves ``spare`` before ``_soonest`` at the soonest, on the minute, so
    that windows of whole minutes stay whole numbers of them."""
    soon = (_soonest(problem, longest) - spare) // MINUTE * MINUTE
    vehicles = [
        v
        if v.latest is not None and v.latest <= soon
        else replace(v, earliest=max(v.earliest, soon))
        for v in problem.vehicles
    ]
    limits = [s.latest for s in problem.stops] + [v.latest for v in vehicles]
    moments = [v.earliest for v in vehicles] + [limit for limit in limits if limit is not None]
    begins = float(math.floor(min(moments) * (1 + NOISE)))

    def since(moment: float | None) -> float | None:
        return None if moment is None else _since(moment, begins)

    stops = [
        replace(s, earliest=_since(max(s.earliest, begins), begins), latest=since(s.latest))
        for s in problem.stops
    ]
    vehicles = [
        replace(v, earliest=_since(v.earliest, begins), latest=since(v.latest)) for v in vehicles
    ]
    after = [n for s in stops for n in (s.earliest, s.latest or 0.0)]
    after += [n for v in vehicles for n in (v.earliest, v.latest or 0.0)]
    # Moments closer than a problem may hold: they stay as they were given.
    close = any(0 < n < SMALLEST for n in after)
    if (
        begins <= 0
        or close
        or any(v.latest is not None and v.latest <= v.earliest for v in vehicles)
    ):
        return problem, 0.0
    return replace(problem, stops=tuple(stops), vehicles=tuple(vehicles)), begins


def _clock(problem: Problem) -> list[float]:
    """Every number of time but the travel times."""
    clock = [n for s in problem.stops for n in (s.service, s.earliest, s.latest)]
    clock += [n for v in problem.vehicles for n in (v.earliest, v.latest, v.max_time)]
    return [n or 0.0 for n in clock]


def _units(problem: Problem, ways: Table, travel: Sequence[Table]) -> tuple[_Unit, _Unit]:
    """The units of distance and time."""
    return (
        _unit((v.max_distance or 0.0 for v in problem.vehicles), [ways]),
        _unit(_clock(problem), travel),
    )


def _timed(problem: Problem, ways: Table, travel: Sequence[Table]) -> tuple[Problem, float]:
    """``problem`` from the start of its clock, and that moment, without the limits that no route
    comes to: a longest time out is only seen as one once the date is gone. A start, a leg and a
    window lose less than 3 units to rounding, and a unit is at most 2 of ``ROUNDED_STEPS`` parts
    of the largest time there is, so a vehicle that may leave at any time has 8 to spare."""
    longest = max(float(table.max()) for table in travel)
    moved = _within(_from_the_start(problem, longest, 0.0)[0], ways, travel)
    spare = 8 * max(longest, *_clock(moved)) / ROUNDED_STEPS
    timed, begins = _from_the_start(problem, longest, spare)
    return _within(timed, ways, travel), begins


def _room(problem: Problem, load: tuple[int, int], far: int, long: int) -> _Room:
    """The room of the limits there are. ``load`` is all the demands, and the smallest load.
    There are at most two legs to a stop."""
    vehicles, legs = problem.vehicles, 2 * len(problem.stops)
    rounded = []
    if any(v.max_distance is not None for v in vehicles):
        rounded.append((legs * far, max(1, far // COUNTS)))
    if any(v.latest is not None or v.max_time is not None for v in vehicles) or any(
        stop.latest is not None for stop in problem.stops
    ):  # late by a leg and a service after the window before
        rounded.append((3 * legs * long, max(1, long // COUNTS)))
    each = [*rounded, load] if any(v.capacity is not None for v in vehicles) else rounded
    counts = min((c for _, c in each), default=1)
    return _Room(
        passed=max((p for p, _ in each), default=1),
        counts=counts,
        firm=counts == 1 or all(c == 1 for _, c in rounded),
    )


def _longest(
    tables: Sequence[Ints], windows: Sequence[Window], vehicles: Sequence[Vehicle], unit: _Unit
) -> int:
    """The largest number of units of time in the problem."""
    ends = [n or 0 for window in windows for n in window]
    limits = [n for v in vehicles for n in (v.earliest, v.latest, v.max_time) if n is not None]
    return max(*(int(table.max()) for table in tables), *ends, *(int(unit.up(n)) for n in limits))


def whole(problem: Problem, *, firm: bool = False) -> Whole:
    """``problem`` in whole numbers. ``firm`` prices each single unit past a limit above what it
    saves, for a problem that otherwise ends with plans a little late; the other prices may
    then be coarser."""
    # One table of travel times for each speed, or the one table given.
    speeds = [None if problem.times is not None else v.speed for v in problem.vehicles]
    tables = {speed: problem.travel(v) for speed, v in zip(speeds, problem.vehicles, strict=True)}
    ways, travel = _drivable(problem, list(tables.values()))
    problem = _within(problem, ways, travel)
    problem, begins = _timed(problem, ways, travel)
    way, time = _units(problem, ways, travel)
    loads = [
        *(stop.demand for stop in problem.stops),
        *(v.capacity or 0.0 for v in problem.vehicles),
    ]
    load, smallest = _load_unit(loads)

    distances, times = way.up(ways), tuple(time.up(table) for table in travel)
    demands = tuple(int(load.up(stop.demand)) for stop in problem.stops)
    windows = tuple(_window(stop, time) for stop in problem.stops)
    # At least 1, so that a price of nothing here, all places being one, is still of its size.
    far = max(int(distances.max()), 1)
    long = max(_longest(times, windows, problem.vehicles, time), 1)
    room = _room(problem, (max(sum(demands), 1), smallest), far, long)
    if firm:
        room = replace(room, counts=1, firm=True)
    prices, penalty = _prices([_money(v, way, time) for v in problem.vehicles], far, long, room)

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
        begins=begins,
        penalty=penalty,
        firm=room.firm,
    )
