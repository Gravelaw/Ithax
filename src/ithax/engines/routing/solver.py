"""PyVRP on a routing problem (``docs/specs/domains/routing.md`` "The search"); the one module that
imports it.

PyVRP improves a plan step by step until it is told to stop. It proves nothing: a plan it finds
may not be the best, and a problem it finds no plan for may have one. ``solve`` says neither."""

from __future__ import annotations

import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from importlib import metadata
from typing import Literal

from pyvrp import Client, Depot, Location, PenaltyParams, ProblemData, SolveParams, VehicleType
from pyvrp import solve as search
from pyvrp.exceptions import PenaltyBoundWarning

from ithax.engines.routing.plan import Plan, plan_of
from ithax.engines.routing.problem import Problem
from ithax.engines.routing.whole import Whole, whole
from ithax.model.streams import optimizer_generator

__all__ = ["PATIENCE", "TIME_LIMIT", "Outcome", "Stopped", "solve", "solver_version"]

#: The steps without a better plan after which the search ends.
PATIENCE = 10_000
#: The seconds after which it ends in any case.
TIME_LIMIT = 30.0
#: PyVRP's own greatest penalty, 100,000, for each unit of the dearest leg of the problems it
#: is tuned on (about 1,400 in CVRPLIB's set X).
PENALTY = 70
#: The largest a cost with its penalties may be, well inside 64 bits.
LARGEST_COST = 2**60

#: What PyVRP takes for no limit.
UNLIMITED = 2**63 - 1

#: Why a search ended. Only ``patience`` ends the same way each time.
Stopped = Literal["patience", "time_limit", "cancelled"]


@dataclass(frozen=True)
class Outcome:
    """The best plan found, or ``None``; why the search ended, and after how many steps."""

    plan: Plan | None
    stopped: Stopped
    steps: int


class _Until:
    """PyVRP's stopping rule: asked before every step, with the cost of the best plan so far."""

    def __init__(self, patience: int, time_limit: float, cancelled: Callable[[], bool]) -> None:
        self.reason: Stopped | None = None
        self._patience, self._cancelled = patience, cancelled
        self._ends = time.monotonic() + time_limit
        self._best = float("inf")
        self._idle = 0

    def __call__(self, best_cost: float) -> bool:
        if best_cost < self._best:
            self._best, self._idle = best_cost, 0
        if self._cancelled():
            self.reason = "cancelled"
        elif self._idle >= self._patience:
            self.reason = "patience"
        elif time.monotonic() >= self._ends:
            self.reason = "time_limit"
        self._idle += 1
        return self.reason is not None


def solver_version() -> str:
    return metadata.version("pyvrp")


def _data(problem: Problem, numbers: Whole) -> ProblemData:
    """PyVRP's own form of the problem."""
    depots = [depot.id for depot in problem.depots]
    places = [Location(place.x, place.y) for place in problem.places]
    clients = [
        Client(
            len(depots) + k,
            delivery=[demand],
            service_duration=service,
            tw_early=opens,
            tw_late=UNLIMITED if closes is None else closes,
        )
        for k, (demand, (opens, closes, service)) in enumerate(
            zip(numbers.demands, numbers.windows, strict=True)
        )
    ]
    everything = sum(numbers.demands)
    kinds = []
    for vehicle, n in zip(problem.vehicles, numbers.vehicles, strict=True):
        kinds.append(
            VehicleType(
                num_available=min(vehicle.count, len(clients)),
                capacity=[everything if n.capacity is None else n.capacity],
                start_depot=depots.index(vehicle.start),
                end_depot=depots.index(vehicle.end),
                tw_early=n.earliest,
                fixed_cost=n.fixed_cost,
                unit_distance_cost=n.distance_cost,
                unit_duration_cost=n.time_cost,
                profile=n.profile,
                tw_late=UNLIMITED if n.latest is None else n.latest,
                max_distance=UNLIMITED if n.max_distance is None else n.max_distance,
                shift_duration=UNLIMITED if n.max_time is None else n.max_time,
            )
        )
    return ProblemData(
        places,
        clients,
        [Depot(k) for k in range(len(depots))],
        kinds,
        # PyVRP's stub gives a shape where numpy's type has its element.
        [numbers.distances] * len(numbers.times),  # type: ignore[list-item]
        list(numbers.times),  # type: ignore[arg-type]
    )


def _parameters(numbers: Whole) -> SolveParams:
    """PyVRP's defaults, with its greatest penalty in step with what a leg costs here, and small
    enough that a plan that breaks every limit still has a cost of 64 bits."""
    broken = max(numbers.largest, 1) * 3 * (len(numbers.demands) + 1)
    greatest = min(PENALTY * numbers.dearest, LARGEST_COST // broken)
    return SolveParams(penalty=PenaltyParams(max_penalty=float(max(greatest, 1))))


def solve(
    problem: Problem,
    *,
    seed: int = 0,
    patience: int = PATIENCE,
    time_limit: float = TIME_LIMIT,
    cancelled: Callable[[], bool] = lambda: False,
) -> Outcome:
    """The best plan PyVRP finds for ``problem``. The same ``seed`` gives the same plan when the
    search ends by ``patience``. ``cancelled`` is asked before every step (under 0.2 s apart
    at 1,000 stops). ``PlanBroken`` when the plan breaks the problem's own limits."""
    until = _Until(patience, time_limit, cancelled)
    numbers = whole(problem)
    drawn = int(optimizer_generator(seed).integers(0, 2**32))
    with warnings.catch_warnings():
        # It has met its greatest penalty with no plan yet, which the outcome says.
        warnings.simplefilter("ignore", PenaltyBoundWarning)
        result = search(
            _data(problem, numbers),
            until,
            seed=drawn,
            collect_stats=False,
            display=False,
            params=_parameters(numbers),
        )
    assert until.reason is not None  # only ``until`` ends the search
    plan = None
    if result.is_feasible():
        routes = [
            (
                route.vehicle_type(),
                max(
                    float(route.start_time() * numbers.clock),
                    problem.vehicles[route.vehicle_type()].earliest,
                ),
                [activity.idx for activity in route if activity.is_client()],
            )
            for route in result.best.routes()
        ]
        plan = plan_of(problem, routes)
    return Outcome(plan, until.reason, result.num_iterations)
