"""A plan's times, loads and cost, worked out from the problem's own numbers
(``docs/specs/domains/routing.md`` "The answer").

The solver searches in rounded whole numbers, so its totals are never shown. ``plan_of`` drives
each route again, leg by leg, and refuses a plan that breaks any limit of the problem."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from ithax.engines.routing.problem import Problem, Table, Vehicle

__all__ = ["Plan", "PlanBroken", "Route", "Visit", "plan_of"]

#: How far past a limit, as a part of the sizes added up, counts as the floats' own rounding.
TOLERANCE = 1e-9


class PlanBroken(Exception):
    """The solver gave a plan that breaks a limit of the problem."""


@dataclass(frozen=True)
class Visit:
    """One stop on a route: when the vehicle comes, when service starts and ends."""

    stop: str
    arrives: float
    starts: float
    leaves: float


@dataclass(frozen=True)
class Route:
    """One vehicle's round, from ``leaves`` at its first depot to ``returns`` at its last."""

    vehicle: str
    visits: tuple[Visit, ...]
    leaves: float
    returns: float
    distance: float
    load: float
    cost: float


@dataclass(frozen=True)
class Plan:
    """The routes, and what they come to together. ``time`` is how long the vehicles are out."""

    routes: tuple[Route, ...]
    distance: float
    time: float
    cost: float


def _hold(value: float, limit: float | None, what: str, size: float = 0.0) -> None:
    """``PlanBroken`` when ``value`` is past ``limit``. ``size`` is that of the numbers whose
    difference ``value`` is."""
    if limit is not None and value > limit + TOLERANCE * max(value, limit, size):
        raise PlanBroken(f"{what} is {value}, past its limit of {limit}")


def _route(
    problem: Problem, vehicle: Vehicle, leaves: float, stops: Sequence[int], times: Table
) -> Route:
    depots = [depot.id for depot in problem.depots]
    here, clock, visits, ways = depots.index(vehicle.start), leaves, [], []
    for index in stops:
        stop, place = problem.stops[index], len(depots) + index
        arrives = clock + float(times[here, place])
        starts = max(arrives, stop.earliest)
        _hold(starts, stop.latest, f"the start at {stop.id}")
        clock = starts + stop.service
        visits.append(Visit(stop.id, arrives, starts, clock))
        ways.append(float(problem.ways[here, place]))
        here = place
    end = depots.index(vehicle.end)
    returns = clock + float(times[here, end])
    distance = math.fsum([*ways, float(problem.ways[here, end])])
    load = math.fsum(problem.stops[index].demand for index in stops)
    _hold(vehicle.earliest, leaves, f"the shift of {vehicle.id}")
    _hold(returns, vehicle.latest, f"the return of {vehicle.id}")
    _hold(returns - leaves, vehicle.max_time, f"the time of {vehicle.id}", returns)
    _hold(distance, vehicle.max_distance, f"the distance of {vehicle.id}")
    _hold(load, vehicle.capacity, f"the load of {vehicle.id}")
    cost = math.fsum(
        (
            vehicle.fixed_cost,
            vehicle.distance_cost * distance,
            vehicle.time_cost * (returns - leaves),
        )
    )
    return Route(vehicle.id, tuple(visits), leaves, returns, distance, load, cost)


def plan_of(problem: Problem, routes: Sequence[tuple[int, float, Sequence[int]]]) -> Plan:
    """The plan of ``routes``, each the index of a kind of vehicle, when it leaves and the
    indices of its stops in order. ``PlanBroken`` when it is not a plan of ``problem``."""
    if sorted(i for _, _, stops in routes for i in stops) != list(range(len(problem.stops))):
        raise PlanBroken("a stop is left out or visited twice")
    for kind, used in Counter(kind for kind, _, _ in routes).items():
        if used > problem.vehicles[kind].count:
            raise PlanBroken(f"{used} vehicles of {problem.vehicles[kind].id} are used")
    travel = [problem.travel(vehicle) for vehicle in problem.vehicles]
    driven = tuple(
        _route(problem, problem.vehicles[kind], leaves, stops, travel[kind])
        for kind, leaves, stops in routes
    )
    return Plan(
        driven,
        distance=math.fsum(route.distance for route in driven),
        time=math.fsum(route.returns - route.leaves for route in driven),
        cost=math.fsum(route.cost for route in driven),
    )
