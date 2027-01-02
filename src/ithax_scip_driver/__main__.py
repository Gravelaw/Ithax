"""``python -m ithax_scip_driver <input> <output>``: solves one program with SCIP.

The input is a JSON object (written by Ithax's ``scip`` adapter):

- ``variables``: ``[{"name", "type", "lower", "upper"}]``, ``type`` one of ``continuous``,
  ``integer``, ``binary``; a bound of ``null`` is none on that side.
- ``objective``: ``{"sense": "minimize" | "maximize", "expression": E}``.
- ``constraints``: ``[{"name", "expression": E, "op": "<=" | ">=" | "==", "rhs"}]``.
- ``limits``: ``{"time_limit": seconds or null, "mip_gap": a fraction or null,
  "feasibility": SCIP's feasibility tolerance or null}``.

An expression ``E`` is a number, ``{"variable": name}``, ``{"sum": [E, ...]}``,
``{"product": [E, ...]}``, ``{"divide": [E, E]}``, ``{"power": [E, number]}``, or one of
``{"exp" | "log" | "sqrt" | "abs" | "sin" | "cos": E}``.

The output is a JSON object: ``scip_version``, ``status`` (SCIP's own word, such as
``optimal``, ``infeasible``, ``timelimit`` or ``gaplimit``), ``solutions`` (how many SCIP
found), and for the best one ``objective``, ``gap`` (``null`` when SCIP's is infinite),
``values`` by variable and ``activities`` (each constraint's expression) by constraint;
with no solution these are ``null`` and empty objects. Any number SCIP gives as infinite (its
``1e20`` included) is written as ``null``. A nonlinear objective is written as
SCIP takes it, an extra free variable bounded by the objective's expression (its epigraph).
What stands under a ``sqrt`` or a ``log`` is given to SCIP as a limit of its own, 0 or more.
"""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from pyscipopt import Model, cos, exp, log, sin, sqrt
from pyscipopt.scip import Expr, GenExpr

#: A number or a PySCIPOpt expression.
Term = float | Expr | GenExpr


def _abs(value: Term) -> Term:
    return cast(Term, abs(value))  # the stubs give abs() of an expression as object


UNARY: Mapping[str, Callable[[Term], Term]] = {
    "exp": exp,
    "log": log,
    "sqrt": sqrt,
    "abs": _abs,
    "sin": sin,
    "cos": cos,
}
#: The same functions of a plain number, which PySCIPOpt would make an expression of.
OF_NUMBERS: Mapping[str, Callable[[float], float]] = {
    "exp": math.exp,
    "log": math.log,
    "sqrt": math.sqrt,
    "abs": abs,
    "sin": math.sin,
    "cos": math.cos,
}
TYPES = {"continuous": "C", "integer": "I", "binary": "B"}


def _refuse(constant: str) -> float:
    raise ValueError(f"the input holds {constant}, which is not a number")


def expression(node: object, variables: Mapping[str, Term]) -> Term:
    """``node`` as a PySCIPOpt expression over ``variables``; ``ValueError`` for a node of
    no known form."""
    if isinstance(node, bool):
        raise ValueError("a true or false value is not an expression")
    if isinstance(node, int | float):
        return float(node)
    if not isinstance(node, dict) or len(node) != 1:
        raise ValueError(f"not an expression: {node!r}")
    ((kind, value),) = node.items()
    if kind == "variable":
        return variables[value]
    if kind in UNARY:
        inner = expression(value, variables)
        return OF_NUMBERS[kind](inner) if isinstance(inner, float) else UNARY[kind](inner)
    if kind == "power" and len(value) == 2 and isinstance(value[1], int | float):
        return expression(value[0], variables) ** float(value[1])
    if kind == "divide" and len(value) == 2:
        return expression(value[0], variables) / expression(value[1], variables)
    if kind in ("sum", "product") and value:
        parts = [expression(item, variables) for item in value]
        total = parts[0]
        for part in parts[1:]:
            total = total + part if kind == "sum" else total * part
        return total
    raise ValueError(f"not an expression: {node!r}")


def roots(node: object) -> Iterator[object]:
    """Every part of ``node`` that must be 0 or more for it to have a value: what stands under a
    ``sqrt`` or a ``log``, or is raised to a power that is no whole number. SCIP can end with no
    answer, or in an error, where such a part is negative in some of its range (AOPT-8)."""
    if not isinstance(node, dict):
        return
    ((kind, value),) = node.items()
    if kind in ("sqrt", "log"):
        yield value
    elif kind == "power" and not float(value[1]).is_integer():
        yield value[0]
    for part in value if isinstance(value, list) else [value]:
        yield from roots(part)


def add_domains(model: Model, program: Mapping[str, Any], variables: Mapping[str, Term]) -> None:
    """Adds ``roots`` of the whole program as limits, each once; the output leaves them out."""
    nodes = [item["expression"] for item in (*program["constraints"], program["objective"])]
    found = {json.dumps(part): part for node in nodes for part in roots(node)}
    for part in found.values():
        body = expression(part, variables)
        if not isinstance(body, float):
            model.addCons(body >= 0)


def reported(model: Model, value: float) -> float | None:
    """``value`` as the output gives it: ``None`` for an infinite value, SCIP's own infinity
    (1e20 by default, a finite float) included (review of PR #369)."""
    return None if not math.isfinite(value) or model.isInfinity(abs(value)) else value


def build(program: Mapping[str, Any]) -> tuple[Model, dict[str, Any], dict[str, Any]]:
    """The SCIP model of ``program``, its variables and its constraints' expressions."""
    model = Model()
    model.hideOutput()
    variables = {
        item["name"]: model.addVar(
            item["name"], vtype=TYPES[item["type"]], lb=item["lower"], ub=item["upper"]
        )
        for item in program["variables"]
    }
    bodies: dict[str, Any] = {}
    for item in program["constraints"]:
        body = expression(item["expression"], variables)
        bodies[item["name"]] = body
        if isinstance(body, float):  # a constant: judged by holds(), not given to SCIP
            continue
        sense = {"<=": body <= item["rhs"], ">=": body >= item["rhs"], "==": body == item["rhs"]}
        model.addCons(sense[item["op"]], name=item["name"])
    add_domains(model, program, variables)
    objective = program["objective"]
    goal = expression(objective["expression"], variables)
    epigraph = model.addVar("objective", lb=None)
    minimize = objective["sense"] == "minimize"
    model.addCons(epigraph >= goal if minimize else epigraph <= goal, name="objective")
    model.setObjective(epigraph, sense="minimize" if minimize else "maximize")
    limits = program.get("limits", {})
    if limits.get("time_limit") is not None:
        model.setParam("limits/time", float(limits["time_limit"]))
    if limits.get("mip_gap") is not None:
        model.setParam("limits/gap", float(limits["mip_gap"]))
    if limits.get("feasibility") is not None:
        model.setParam("numerics/feastol", float(limits["feasibility"]))
    return model, variables, bodies


def holds(value: float, op: str, rhs: float) -> bool:
    """Whether a constant constraint ``value op rhs`` holds, exactly (as spec 2 judges a
    constraint with no variable)."""
    return {"<=": value <= rhs, ">=": value >= rhs, "==": value == rhs}[op]


def _activity(model: Model, body: Term) -> float | None:
    value = body if isinstance(body, float) else float(model.getVal(body))
    return reported(model, value)


def solve(program: Mapping[str, Any]) -> dict[str, Any]:
    """Solves ``program``; the output object of the module's docstring. A constraint whose
    expression is a constant is judged here (review of PR #369): one that fails makes the
    program ``infeasible`` without a solve."""
    model, variables, bodies = build(program)
    version = f"{model.getMajorVersion()}.{model.getMinorVersion()}.{model.getTechVersion()}"
    broken = any(
        isinstance(bodies[item["name"]], float)
        and not holds(bodies[item["name"]], item["op"], item["rhs"])
        for item in program["constraints"]
    )
    if broken:
        return {
            "scip_version": version,
            "status": "infeasible",
            "solutions": 0,
            "objective": None,
            "gap": None,
            "values": {},
            "activities": {},
        }
    model.optimize()
    found = model.getNSols() > 0
    return {
        "scip_version": version,
        "status": model.getStatus(),
        "solutions": model.getNSols(),
        "objective": reported(model, model.getObjVal()) if found else None,
        "gap": reported(model, model.getGap()) if found else None,
        "values": {name: reported(model, model.getVal(var)) for name, var in variables.items()}
        if found
        else {},
        "activities": {name: _activity(model, body) for name, body in bodies.items()}
        if found
        else {},
    }


def main(argv: Sequence[str]) -> int:
    """Reads the input file, solves it and writes the output file; 2 for wrong arguments."""
    if len(argv) != 2:
        print("usage: python -m ithax_scip_driver <input> <output>", file=sys.stderr)
        return 2
    text = Path(argv[0]).read_text(encoding="utf-8")
    program = json.loads(text, parse_constant=_refuse)
    output = json.dumps(solve(program), allow_nan=False, ensure_ascii=False)
    Path(argv[1]).write_text(output, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
