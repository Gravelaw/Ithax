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
with no solution these are ``null`` and empty objects. ``seconds`` is the time the solve took, and
``without_goal`` the same output for the program without its goal, where only that has a plan.
Any number SCIP gives as infinite (its ``1e20`` included) is written as ``null``. A nonlinear
objective is written as SCIP takes it, an extra free variable bounded by the objective's
expression (its epigraph). What stands under a ``sqrt`` or a ``log``, and what 1 divided by a
divisor comes to, are given to SCIP as variables of their own (``Reader``).
"""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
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


class Reader:
    """Reads the nodes of one program as PySCIPOpt expressions over its variables."""

    def __init__(
        self, model: Model, variables: Mapping[str, Term], whole: AbstractSet[str] = frozenset()
    ) -> None:
        """``whole`` names the variables that take whole numbers only."""
        self.model, self.variables, self.whole = model, variables, whole
        self._parts: dict[str, Term] = {}

    def expression(self, node: object) -> Term:
        """``node`` as an expression; ``ValueError`` for a node of no known form."""
        if isinstance(node, bool):
            raise ValueError("a true or false value is not an expression")
        if isinstance(node, int | float):
            return float(node)
        if not isinstance(node, dict) or len(node) != 1:
            raise ValueError(f"not an expression: {node!r}")
        ((kind, value),) = node.items()
        if kind == "variable":
            return self.variables[value]
        if kind in UNARY:
            inner = self.from_0(value) if kind in ("sqrt", "log") else self.expression(value)
            return OF_NUMBERS[kind](inner) if isinstance(inner, float) else UNARY[kind](inner)
        if kind == "power" and len(value) == 2 and isinstance(value[1], int | float):
            power = float(value[1])
            if power < 0:
                return self.one_over(value[0]) ** -power
            base = self.expression(value[0]) if power.is_integer() else self.from_0(value[0])
            return base**power
        if kind == "divide" and len(value) == 2:
            return self.expression(value[0]) * self.one_over(value[1])
        if kind in ("sum", "product") and value:
            parts = [self.expression(item) for item in value]
            total = parts[0]
            for part in parts[1:]:
                total = total + part if kind == "sum" else total * part
            return total
        raise ValueError(f"not an expression: {node!r}")

    def from_0(self, node: object) -> Term:
        """What stands under a ``sqrt`` or a ``log``, or is raised to a power that is no whole
        number, as a variable of its own from 0 up. SCIP can end with no answer, or in an error,
        where such a part is negative in some of its range (AOPT-8), and as a limit beside the
        expression, in place of a variable, it made SCIP call a plan best that is not (#853)."""
        body = self.expression(node)
        if isinstance(body, float):
            return body
        return self._part(f"from 0 {json.dumps(node)}", 0, lambda part: part == body)

    def one_over(self, node: object) -> Term:
        """1 divided by ``node``, as a variable of its own whose product with ``node`` is 1. Given
        as a division, SCIP calls ``1 / x >= 2`` impossible where x may be 0 (#853)."""
        body = self.expression(node)
        if isinstance(body, float):
            return 1 / body
        # A whole number that is not 0 is at least 1 in size. SCIP takes 1.000000001 for whole, and
        # without this a divisor of 0 for a very small one.
        most = 1 if self.is_whole(node) else None
        least = None if most is None else -most
        return self._part(
            f"one over {json.dumps(node)}", least, lambda part: part * body == 1, most
        )

    def is_whole(self, node: object) -> bool:
        """Whether ``node`` is a sum or a product of whole numbers and whole variables."""
        if isinstance(node, int | float):
            return float(node).is_integer()
        assert isinstance(node, dict)
        ((kind, value),) = node.items()
        if kind == "variable":
            return value in self.whole
        return kind in ("sum", "product") and all(map(self.is_whole, value))

    def _part(
        self,
        key: str,
        lower: float | None,
        holds: Callable[[Term], Any],
        upper: float | None = None,
    ) -> Term:
        """The variable for ``key``, made once, and what it must meet."""
        if key not in self._parts:
            part = self.model.addVar(f"part {len(self._parts)}", lb=lower, ub=upper)
            self.model.addCons(holds(part))
            self._parts[key] = part
        return self._parts[key]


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
    whole = {item["name"] for item in program["variables"] if item["type"] != "continuous"}
    reader = Reader(model, variables, whole)
    bodies: dict[str, Any] = {}
    for item in program["constraints"]:
        body = reader.expression(item["expression"])
        bodies[item["name"]] = body
        if isinstance(body, float):  # a constant: judged by holds(), not given to SCIP
            continue
        sense = {"<=": body <= item["rhs"], ">=": body >= item["rhs"], "==": body == item["rhs"]}
        model.addCons(sense[item["op"]], name=item["name"])
    objective = program["objective"]
    goal = reader.expression(objective["expression"])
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
    """The value of ``body`` at the plan; ``None`` where it has none, as a logarithm of 0."""
    try:
        return reported(model, body if isinstance(body, float) else float(model.getVal(body)))
    except (ArithmeticError, ValueError):
        return None


def solve(program: Mapping[str, Any]) -> dict[str, Any]:
    """Solves ``program`` as ``solve_once`` does. SCIP also calls a program infeasible whose goal
    has no end or no value near some plan, as ``log(x)`` has near 0 (#853), so one with no plan
    is solved again without its goal, and ``without_goal`` holds what that finds."""
    found = solve_once(program)
    if found["status"] != "infeasible" or isinstance(program["objective"]["expression"], float):
        return found
    limits = program.get("limits", {})
    left = None if limits.get("time_limit") is None else limits["time_limit"] - found["seconds"]
    if left is not None and left <= 0:
        return found
    goal = {**program["objective"], "expression": 0.0}
    again = solve_once({**program, "objective": goal, "limits": {**limits, "time_limit": left}})
    return {**found, "without_goal": again} if again["solutions"] else found


def solve_once(program: Mapping[str, Any]) -> dict[str, Any]:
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
            "seconds": 0.0,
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
        "seconds": model.getSolvingTime(),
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
