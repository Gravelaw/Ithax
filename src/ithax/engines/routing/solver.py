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

from pyvrp import (
    Client,
    Depot,
    Location,
    PenaltyParams,
    ProblemData,
    Result,
    SolveParams,
    VehicleType,
)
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
        now = time.monotonic()
        self._half, self._ends = now + time_limit / 2, now + time_limit
        self.start(last=True)

    def start(self, *, last: bool) -> None:
        """A search begins. One that is not the ``last`` has half of the time to find a plan."""
        self.reason, self._last = None, last
        self._best, self._idle = float("inf"), 0

    def __call__(self, best_cost: float) -> bool:
        if best_cost < self._best:
            self._best, self._idle = best_cost, 0
        ends = self._half if best_cost >= UNLIMITED and not self._last else self._ends
        if self._cancelled():
            self.reason = "cancelled"
        elif self._idle >= self._patience:
            self.reason = "patience"
        elif time.monotonic() >= ends:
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
    for n in numbers.vehicles:
        vehicle = problem.vehicles[n.kind]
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


def _search(problem: Problem, numbers: Whole, until: _Until, seed: int) -> Result:
    with warnings.catch_warnings():
        # It has met its greatest penalty with no plan yet, which the outcome says.
        warnings.simplefilter("ignore", PenaltyBoundWarning)
        return search(
            _data(problem, numbers),
            until,
            seed=seed,
            collect_stats=False,
            display=False,
            params=SolveParams(penalty=PenaltyParams(max_penalty=float(numbers.penalty))),
        )


def _plan(problem: Problem, numbers: Whole, result: Result) -> Plan:
    routes = []
    for route in result.best.routes():
        kind = numbers.vehicles[route.vehicle_type()].kind
        leaves = numbers.begins + float(route.start_time() * numbers.clock)
        stops = [a.idx for a in route if a.is_client()]
        routes.append((kind, max(leaves, problem.vehicles[kind].earliest), stops))
    return plan_of(problem, routes)


def solve(
    problem: Problem,
    *,
    seed: int = 0,
    patience: int = PATIENCE,
    time_limit: float = TIME_LIMIT,
    cancelled: Callable[[], bool] = lambda: False,
) -> Outcome:
    """The best plan PyVRP finds for ``problem``. The same ``seed`` gives the same plan when the
    search ends by ``patience``. ``cancelled`` is asked at the start and before every step; at
    1,000 stops the first step comes within about a second, the others about 0.2 s apart at most.
    A search that finds no plan is followed by one with firm limits (``whole``), in the same time.
    ``PlanBroken`` when the plan breaks the problem's own limits."""
    until = _Until(patience, time_limit, cancelled)
    if cancelled():
        return Outcome(None, "cancelled", 0)
    numbers = whole(problem)
    if not numbers.vehicles:  # no shift is long enough to plan with: there is nothing to try
        return Outcome(None, "patience", 0)
    drawn = int(optimizer_generator(seed).integers(0, 2**32))
    until.start(last=numbers.firm)
    result = _search(problem, numbers, until, drawn)
    steps = result.num_iterations
    timed = until.reason == "time_limit"
    if not (result.is_feasible() or numbers.firm or until.reason == "cancelled"):
        numbers = whole(problem, firm=True)
        until.start(last=True)
        result = _search(problem, numbers, until, drawn)
        steps += result.num_iterations
    assert until.reason is not None  # only ``until`` ends the search
    # The clock decided how far the first search came, however the second ended.
    stopped: Stopped = "time_limit" if timed and until.reason == "patience" else until.reason
    plan = _plan(problem, numbers, result) if result.is_feasible() else None
    return Outcome(plan, stopped, steps)
