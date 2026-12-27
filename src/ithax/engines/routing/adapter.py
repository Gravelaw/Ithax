"""The PyVRP adapter: the ``routing`` domain (``docs/specs/domains/routing.md``; #627).

A routing model has no experiments: ``translate`` takes no experiment id and writes
``workdir/input.json`` (``ithax.engines.routing.translate``). ``run`` looks for the best plan
once and writes ``workdir/output/solution.json``, which ``collect`` gives as
``Results.solution`` (``solution_of``).

The search ends by its own rules, or at ``SHARE`` of the run's time limit when that is sooner
(``ithax.engines.time_limit``). Its seed is fixed, so that a model gives the same plan each time
its search ends by steps. ``run`` writes nothing when it is cancelled."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from importlib import metadata
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results, RunIssue
from ithax.engines.time_limit import SHARE, read_time_limit
from ithax.files import atomic_write, remove
from ithax.model.catalogue import ROUTING_TYPES
from ithax.model.issues import Issue
from ithax.model.model import Model
from ithax.strict_json import encode_json, read_json_object_file

if TYPE_CHECKING:  # the engine is imported where it runs (#658)
    from ithax.engines.routing.plan import Route
    from ithax.engines.routing.problem import Problem
    from ithax.engines.routing.solver import Outcome

__all__ = ["SOLUTION_FILE", "PyvrpAdapter", "solution_of"]

#: Where ``run`` writes the solution, relative to ``workdir``.
SOLUTION_FILE = Path("output") / "solution.json"

#: The plan the solver gave breaks a limit of the model, which no number asked for explains.
BROKEN = Issue(
    code="E524",
    component=None,
    path="/components",
    message="PyVRP's plan breaks a limit of the model, whose numbers are too large or too far "
    "apart for it, so no plan is reported.",
    hint="A very large number that stands for 'none' or 'never' is the usual cause: leave out "
    "such a limit, or such a vehicle.",
)


def solution_of(
    problem: Problem, outcome: Outcome, places: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """The part of ``summary.json`` that is routing's own: whether there is a plan
    (``feasible``, never ``optimal``, or ``no_plan``), its cost as ``objective``, its totals,
    each route with its stops in order, and where the places are, when the model says so.
    The times of a vehicle whose travel times the model does not say are ``None``, and so is
    the total with one of its routes."""
    plan = outcome.plan
    routes = [] if plan is None else plan.routes
    vehicles = {vehicle.id: vehicle for vehicle in problem.vehicles}
    untimed = {
        vehicle.id
        for vehicle in problem.vehicles
        if problem.times is None and vehicle.speed is None
    }

    def known(route: Route, seconds: float) -> float | None:
        return None if route.vehicle in untimed else seconds

    timed = not any(route.vehicle in untimed for route in routes)
    return {
        "status": "no_plan" if plan is None else "feasible",
        "objective": None if plan is None else plan.cost,
        "distance": None if plan is None else plan.distance,
        "time_s": plan.time if plan is not None and timed else None,
        "stops": len(problem.stops),
        "vehicles": sum(vehicle.count for vehicle in problem.vehicles),
        "stopped": outcome.stopped,
        "steps": outcome.steps,
        "routes": [
            {
                "vehicle": route.vehicle,
                "start": vehicles[route.vehicle].start,
                "end": vehicles[route.vehicle].end,
                "leaves_s": known(route, route.leaves),
                "returns_s": known(route, route.returns),
                "distance": route.distance,
                "load": route.load,
                "cost": route.cost,
                "visits": [
                    {
                        "stop": visit.stop,
                        "arrives_s": known(route, visit.arrives),
                        "starts_s": known(route, visit.starts),
                        "leaves_s": known(route, visit.leaves),
                    }
                    for visit in route.visits
                ],
            }
            for route in routes
        ],
        "places": {name: dict(place) for name, place in places.items()},
    }


def _coordinates(model: Model) -> dict[str, dict[str, Any]]:
    """Where each place is, for the plot; empty when any is without coordinates."""
    from ithax.model.validation.routing import PLACES, number

    places = [item for item in model.components if item.type in PLACES]
    if any(axis not in place.settings for place in places for axis in ("x", "y")):
        return {}
    return {
        place.id: {
            "type": place.type,
            **{axis: number(model, place.settings[axis]) for axis in ("x", "y")},
        }
        for place in places
    }


class PyvrpAdapter:
    """The PyVRP adapter for the ``routing`` domain."""

    name: str = "pyvrp"
    version: str = metadata.version("pyvrp")

    def capabilities(self) -> Capabilities:
        """The ``routing`` domain and its component types, no special hardware, one search per
        run, PyVRP's licence, imported into the process."""
        return Capabilities(
            domains=("routing",),
            component_types=ROUTING_TYPES,
            hardware=(),
            parallel_modes=(),
            licence="MIT",
            invocation="in-process",
            distribution="pyvrp",
        )

    def validate(self, model: Model) -> list[Issue]:
        """E554 for two places with no way between them."""
        from ithax.engines.routing.translate import way_issues

        return way_issues(model)

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        """Writes ``model``'s problem, and where its places are, to ``workdir``. An
        ``experiment_id`` other than ``None`` raises ``ValueError``."""
        from ithax.engines.routing.translate import write_input

        if experiment_id is not None:
            raise ValueError(f"a routing model has no experiments, but {experiment_id!r} was given")
        write_input(model, workdir)
        atomic_write(workdir / "places.json", encode_json(_coordinates(model)))

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        """Looks for the best plan (``workers`` is not used) and writes it. ``RunIssue`` (E524)
        when the plan breaks the model's own limits."""
        from ithax.engines.routing.plan import PlanBroken
        from ithax.engines.routing.solver import TIME_LIMIT, solve
        from ithax.engines.routing.translate import read_input

        output = workdir / SOLUTION_FILE
        remove(output)
        problem = read_input(workdir)
        on_progress(Progress(0.0, "Looking for the best routes with PyVRP"))
        limit = read_time_limit(workdir)
        seconds = TIME_LIMIT if limit is None else min(TIME_LIMIT, limit * SHARE)
        try:
            outcome = solve(problem, time_limit=seconds, cancelled=cancel.is_set)
        except PlanBroken as broken:
            raise RunIssue(BROKEN) from broken
        if outcome.stopped == "cancelled":
            return
        places = read_json_object_file(workdir / "places.json")
        output.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(output, encode_json(solution_of(problem, outcome, places)))
        on_progress(Progress(1.0, "A plan was found" if outcome.plan else "No plan was found"))

    def collect(self, workdir: Path) -> Results:
        """The solution ``run`` wrote; ``FileNotFoundError`` when it did not finish."""
        solution = read_json_object_file(workdir / SOLUTION_FILE)
        return Results(tables={}, warnings=[], solution=solution)
