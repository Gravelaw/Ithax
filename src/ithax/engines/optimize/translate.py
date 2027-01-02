"""The HiGHS adapter's engine input, ``engine/input.json`` (AKS-108).

``write_input`` writes a model's linear program (spec 2 "Mathematical optimization in
the model file") in the model file's own layout, with every number as a float, since HiGHS
works in floats; ``meta`` and ``run`` are left out, so changing them leaves the file
byte-equal. ``read_input`` reads it back as a ``LinearProgram``.

A whole number too large for a float (the loader accepts any JSON integer) raises
``OverflowError``, which fails the run with E190.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ithax.engines.optimize.nodes import expression_of, node_of
from ithax.model.model import (
    Expression,
    Goal,
    LinearConstraint,
    LinearObjective,
    LinearProgram,
    SolverSettings,
    TradeOff,
    Variable,
)
from ithax.model.planning import only_plain
from ithax.strict_json import encode_json, read_json_object_file

__all__ = ["INPUT_FILE", "read_input", "write_input"]

#: The engine input, relative to ``workdir``.
INPUT_FILE = Path("input.json")


def _linear(linear: Mapping[str, int | float]) -> dict[str, float]:
    return {name: float(value) for name, value in linear.items()}


def _formula(expression: Expression | None) -> dict[str, Any]:
    """The key of a part's formula, where it has one (#1160)."""
    return {} if expression is None else {"expression": node_of(expression)}


def _read_formula(item: Mapping[str, Any]) -> Expression | None:
    return expression_of(item["expression"]) if "expression" in item else None


def _bound(value: int | float | None) -> float | None:
    return None if value is None else float(value)


def write_input(program: LinearProgram, workdir: Path, name: Path = INPUT_FILE) -> Path:
    """Writes ``program`` to ``workdir/input.json``, or ``name`` there, and returns the path.
    ``ValueError`` for one whose planning words are not written out (#1158)."""
    only_plain(program)
    document = {
        "variables": [
            {
                "id": variable.id,
                "type": variable.type,
                "lower": _bound(variable.lower),
                "upper": _bound(variable.upper),
            }
            for variable in program.variables
        ],
        "objective": {
            "sense": program.objective.sense,
            "linear": _linear(program.objective.linear),
            **_formula(program.objective.expression),
        },
        "constraints": [
            {
                "id": constraint.id,
                "linear": _linear(constraint.linear),
                "op": constraint.op,
                "rhs": float(constraint.rhs),
                **_formula(constraint.expression),
            }
            for constraint in program.constraints
        ],
        "settings": {
            "time_limit": program.settings.time_limit,
            "mip_gap": program.settings.mip_gap,
        },
    }
    if program.trade_off is not None:
        document["trade_off"] = {
            "method": program.trade_off.method,
            "points": program.trade_off.points,
            "goals": [
                {
                    "id": goal.id,
                    "sense": goal.sense,
                    "linear": _linear(goal.linear),
                    **_formula(goal.expression),
                }
                for goal in program.trade_off.goals
            ],
        }
    data = encode_json(document)
    workdir.mkdir(parents=True, exist_ok=True)
    path = workdir / name
    path.write_bytes(data)
    return path


def read_input(workdir: Path, name: Path = INPUT_FILE) -> LinearProgram:
    """The program ``write_input`` wrote to ``workdir``."""
    document = read_json_object_file(workdir / name)
    return LinearProgram(
        variables=tuple(
            Variable(id=item["id"], type=item["type"], lower=item["lower"], upper=item["upper"])
            for item in document["variables"]
        ),
        objective=LinearObjective(
            sense=document["objective"]["sense"],
            linear=MappingProxyType(dict(document["objective"]["linear"])),
            expression=_read_formula(document["objective"]),
        ),
        constraints=tuple(
            LinearConstraint(
                id=item["id"],
                linear=MappingProxyType(dict(item["linear"])),
                op=item["op"],
                rhs=item["rhs"],
                expression=_read_formula(item),
            )
            for item in document["constraints"]
        ),
        trade_off=_trade_off(document.get("trade_off")),
        # An input written before #347 has no settings.
        settings=SolverSettings(**document.get("settings", {})),
    )


def _trade_off(raw: Mapping[str, Any] | None) -> TradeOff | None:
    """The trade-off ``write_input`` wrote (#349), or ``None``."""
    if raw is None:
        return None
    goals = tuple(
        Goal(item["id"], item["sense"], MappingProxyType(dict(item["linear"])), _read_formula(item))
        for item in raw["goals"]
    )
    return TradeOff(method=raw["method"], goals=goals, points=raw["points"])
