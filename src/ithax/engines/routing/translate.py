"""A ``routing`` model as a ``Problem``, and the engine input that holds it
(``docs/specs/domains/routing.md`` "The model file").

Without a table, distances are straight lines between coordinates. A table need not give every
way: one it leaves out is the shortest way through other places, and its time is the time of
that way. Two places with no way between them, however long, are an issue (E554)."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from ithax.engines.routing.problem import Depot, Problem, Stop, Table, Vehicle
from ithax.files import atomic_write
from ithax.model.issues import Issue
from ithax.model.model import Component, Model
from ithax.model.validation.routing import LARGEST, PLACES, TABLES, number, row, tables_given
from ithax.strict_json import encode_json, read_json_object_file

__all__ = ["INPUT_FILE", "problem_of", "read_input", "way_issues", "write_input"]

#: The engine input, relative to ``workdir``.
INPUT_FILE = Path("input.json")

Tables = dict[str, Table | None]


def _places(model: Model) -> list[tuple[int, Component]]:
    """The depots and then the stops, as a ``Problem`` orders them, with their index."""
    found = [(at, item) for at, item in enumerate(model.components) if item.type in PLACES]
    return sorted(found, key=lambda one: PLACES.index(one[1].type))


def _tables(model: Model) -> Tables:
    """The tables the model gives, with infinity for a way that is not to be found."""
    places = [place for _, place in _places(model)]
    index = {place.id: at for at, place in enumerate(places)}
    tables: Tables = {}
    for name, given in tables_given(model).items():
        table = np.full((len(places), len(places)), np.inf)
        np.fill_diagonal(table, 0.0)
        for place in places:
            for to, value in row(place, name).items():
                table[index[place.id], index[to]] = number(model, value)
        tables[name] = table if given else None
    distances, times = (tables[name] for name in TABLES)
    if distances is not None:
        ways = _filled(distances, times)
        return {"distance_to": ways[0], "time_to": ways[1]}
    if times is not None:
        return {"distance_to": None, "time_to": _filled(times, None)[0]}
    return tables


def _filled(table: Table, beside: Table | None) -> tuple[Table, Table | None]:
    """``table`` with each way it leaves out as the shortest through other places, and
    ``beside``, a table of the same ways, with what those come to."""
    missing = np.isinf(table)
    if not missing.any():
        return table, beside
    from scipy.sparse.csgraph import csgraph_from_dense, shortest_path

    graph = csgraph_from_dense(table, null_value=np.inf)  # which keeps a way of 0
    shortest, before = shortest_path(graph, method="D", return_predecessors=True)
    # A way too long to plan with is none.
    filled = np.where(missing, np.where(shortest > LARGEST, np.inf, shortest), table)
    if beside is None:
        return filled, None
    start, here = np.nonzero(missing & np.isfinite(filled))
    total, at = np.zeros(start.size), here.copy()
    while np.any(at != start):  # bound: each step goes back one place, and a way has no loop
        back = np.where(at == start, start, before[start, at])
        total += np.where(at == start, 0.0, beside[back, at])
        at = back
    summed = beside.copy()
    summed[start, here] = total
    filled[summed > LARGEST] = np.inf
    return filled, summed


def way_issues(model: Model) -> list[Issue]:
    """E554 for each place from which some other cannot be reached."""
    tables = _tables(model)
    name = next((name for name in TABLES if tables[name] is not None), None)
    if name is None:
        return []
    table, places = tables[name], _places(model)
    assert table is not None
    issues = []
    for (index, place), ways in zip(places, table, strict=True):
        lost = [other.id for (_, other), way in zip(places, ways, strict=True) if np.isinf(way)]
        if lost:
            more = f" and {len(lost) - 1:,} more" if len(lost) > 1 else ""
            issues.append(
                Issue.at(
                    "E554",
                    ("components", index, "params", name),
                    f"No way leads from '{place.id}' to '{lost[0]}'{more}, not even through "
                    "other places.",
                    f"Add '{lost[0]}' to the '{name}' of '{place.id}', or of a place on the way. "
                    "Each direction is given by itself.",
                    place.id,
                )
            )
    return issues


def _settings(model: Model, component: Component, of: type[Any]) -> dict[str, Any]:
    """The settings of ``component`` that a field of ``of`` takes, in base units."""
    names = {field.name for field in dataclasses.fields(of)}
    found = {
        name: value if isinstance(value, str) else number(model, value)
        for name, value in component.settings.items()
        if name in names
    }
    if of is Vehicle:  # one that ends where it starts need not say so
        found.setdefault("end", found["start"])
    return found


def problem_of(model: Model) -> Problem:
    """The problem that a ``model`` without errors asks."""

    def made(of: type[Any], kind: str) -> tuple[Any, ...]:
        found = [item for item in model.components if item.type == kind]
        return tuple(of(item.id, **_settings(model, item, of)) for item in found)

    tables = _tables(model)
    return Problem(
        made(Depot, "depot"),
        made(Stop, "stop"),
        made(Vehicle, "vehicle"),
        distances=tables["distance_to"],
        times=tables["time_to"],
    )


def write_input(model: Model, workdir: Path) -> None:
    """Writes ``model``'s problem to ``workdir/input.json``."""
    problem = problem_of(model)
    parts = {
        name: [dataclasses.asdict(item) for item in getattr(problem, name)]
        for name in ("depots", "stops", "vehicles")
    }
    tables = {
        name: None if table is None else table.tolist()
        for name, table in (("distances", problem.distances), ("times", problem.times))
    }
    workdir.mkdir(parents=True, exist_ok=True)
    atomic_write(workdir / INPUT_FILE, encode_json({**parts, **tables}))


def read_input(workdir: Path) -> Problem:
    """The problem ``write_input`` wrote to ``workdir``."""
    document: Mapping[str, Any] = read_json_object_file(workdir / INPUT_FILE)

    def table(name: str) -> Table | None:
        given = document[name]
        return None if given is None else np.array(given, dtype=np.float64)

    return Problem(
        tuple(Depot(**item) for item in document["depots"]),
        tuple(Stop(**item) for item in document["stops"]),
        tuple(Vehicle(**item) for item in document["vehicles"]),
        distances=table("distances"),
        times=table("times"),
    )
