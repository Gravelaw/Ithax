"""The SCIP adapter: nonlinear and mixed-integer nonlinear ``optimization`` models (#348;
owner decision B1; judge decision on #291, ``docs/decisions/2026-12-03-nonlinear-engine.md``).

Registered as entry point ``scip``. A model runs on it when its ``run.engine`` is ``scip``
(``highs`` is the domain's default; spec 1 "Top-level keys"). SCIP's wheel bundles Ipopt
(EPL-2.0) and MUMPS (CeCILL-C), so Ithax never imports it (an import-linter contract):
``run`` starts the separate driver ``python -m ithax_scip_driver`` in the worker's process
group (which ``ithax.runs.groups.end_group`` stops with the worker) and exchanges two files
with it, ``input.json`` and ``output/scip.json``. On a cancel the driver is terminated,
then killed after ``GRACE_S``, and nothing is written.

``collect`` gives the ``summary.json`` layout of spec 2 for ``optimization``: ``status``
(``status_of``: ``optimal`` only when SCIP proves it, ``feasible`` for a limit reached with a
plan), ``objective``, ``gap`` (SCIP's relative gap), ``variables`` (an integer or binary one
reported whole, every value cleaned as HiGHS's are), and each constraint's ``tight``,
``slack`` (from the driver's activities) and ``dual`` (``null``: SCIP gives no duals for a
nonlinear program). Nothing here solves anything (guide rule 7).

A plan is reported only when it meets the model's own limits at the values reported (#787;
``ithax.engines.optimize.plan_check``): ``run`` reads every bound and row again, starts the
driver once more with the feasibility tolerance ``STRICT`` when one is broken, and raises
``PlanBroken`` (E524) when one still is, and when the limits leave plans and the goal none that is
best.

A model with scenarios is solved once more for each (``ithax.engines.optimize.scenarios``, #835).
"""

from __future__ import annotations

import contextlib
import math
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence, Set
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any, TypeAlias

from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results
from ithax.engines.features import unsupported
from ithax.engines.optimize.plan_check import (
    PLAN_TOLERANCE,
    PlanBroken,
    Term,
    bounds_hold,
    row_holds,
    row_scale,
)
from ithax.engines.optimize.scenarios import PlanAdapter
from ithax.engines.optimize.values import clean, is_tight
from ithax.engines.time_limit import LAST, SHARE, NoPlanInTime, comes_first
from ithax.files import atomic_write, remove
from ithax.model.issues import Issue
from ithax.model.model import (
    Expression,
    JsonValue,
    LinearConstraint,
    LinearProgram,
    Model,
    Variable,
)
from ithax.model.planning import only_plain
from ithax.strict_json import encode_json, read_json_object_file

__all__ = ["DRIVER", "GRACE_S", "INPUT_FILE", "LOG_FILE", "OUTPUT_FILE", "ScipAdapter", "status_of"]

INPUT_FILE = Path("input.json")
OUTPUT_FILE = Path("output") / "scip.json"
#: The input of the second solve of a model whose first plan breaks a limit, and its SCIP
#: feasibility tolerance (the default is 1e-6; SCIP's own epsilon is 1e-9).
STRICT_INPUT_FILE = Path("input-strict.json")
#: The input of a solve whose time the run's limit bounds (#814): ``input.json`` keeps the
#: model's own settings, which the results name.
TIMED_INPUT_FILE = Path("input-timed.json")
STRICT = 1e-9
#: The driver's standard error, written to a file so a full pipe cannot stall it (review of
#: PR #381); its tail goes into the error when the driver fails.
LOG_FILE = Path("driver.log")
#: The driver module run with ``python -m``.
DRIVER = "ithax_scip_driver"
#: How long a cancelled driver has to end after SIGTERM before it is killed.
GRACE_S = 5.0
#: How often ``run`` looks at the driver and the cancel token.
POLL_S = 0.1
#: SCIP's statuses that end a solve at a limit; with a plan found, the answer is feasible.
LIMITS = frozenset(
    {
        "userinterrupt",
        "nodelimit",
        "totalnodelimit",
        "stallnodelimit",
        "timelimit",
        "memlimit",
        "gaplimit",
        "primallimit",
        "duallimit",
        "sollimit",
        "bestsollimit",
        "restartlimit",
    }
)


def status_of(status: str, solutions: int) -> str | None:
    """Spec 2's status for SCIP's ``status`` with ``solutions`` plans found; ``None`` for an
    ending with no status of spec 2 (``inforunbd``, a limit with no plan), which fails the
    run (E190)."""
    if status in ("optimal", "infeasible", "unbounded"):
        return status
    if status in LIMITS and solutions > 0:
        return "feasible"
    return None


def _node(expression: Expression) -> JsonValue:
    """``expression`` as the driver's JSON node."""
    if expression.kind == "number":
        return float(expression.number or 0)
    if expression.kind == "variable":
        return {"variable": expression.name}
    if len(expression.args) == 1 and expression.kind not in ("sum", "product"):
        return {expression.kind: _node(expression.args[0])}
    return {expression.kind: [_node(arg) for arg in expression.args]}


def _expression(linear: Mapping[str, int | float], expression: Expression | None) -> JsonValue:
    """The sum of ``linear``'s terms and ``expression``: one driver node (0 for none)."""
    parts: list[JsonValue] = [
        {"product": [float(coefficient), {"variable": name}]}
        for name, coefficient in linear.items()
    ]
    if expression is not None:
        parts.append(_node(expression))
    return {"sum": parts} if parts else 0.0


def _bound(value: int | float | None) -> float | None:
    return None if value is None else float(value)


def _linear_part(part: JsonValue) -> tuple[float, JsonValue] | None:
    """The coefficient and the variable node of a part that is one times the other."""
    product = part.get("product") if isinstance(part, dict) else None
    if not isinstance(product, list) or len(product) != 2:
        return None
    factor, other = product
    if isinstance(factor, float) and isinstance(other, dict) and "variable" in other:
        return factor, other
    return None


def _scaled(node: JsonValue, rhs: float) -> tuple[JsonValue, float]:
    """``node`` with its coefficients multiplied by ``row_scale``, and that factor, when it is
    in tiny numbers and its every part is a number times a variable (#787); else as it is."""
    parts = node.get("sum") if isinstance(node, dict) else None
    linear = [_linear_part(part) for part in parts] if isinstance(parts, list) else []
    known = [part for part in linear if part is not None]
    scale = row_scale((factor for factor, _ in known), rhs) if len(known) == len(linear) else 1.0
    if scale == 1.0:
        return node, scale
    scaled: list[JsonValue] = [{"product": [factor * scale, other]} for factor, other in known]
    return {"sum": scaled}, scale


def _row(item: LinearConstraint) -> dict[str, JsonValue]:
    """The driver's row for a constraint, with its ``scale`` when it is not 1, which the
    driver does not read."""
    rhs = float(item.rhs)
    node, scale = _scaled(_expression(item.linear, item.expression), rhs)
    row: dict[str, JsonValue] = {
        "name": item.id,
        "expression": node,
        "op": item.op,
        "rhs": rhs * scale,
    }
    return row if scale == 1.0 else {**row, "scale": scale}


def _goal(program: LinearProgram) -> dict[str, JsonValue]:
    """The driver's objective, scaled as a row is: a better plan does not show within SCIP's
    tolerance on costs in tiny numbers."""
    goal = program.objective
    node, scale = _scaled(_expression(goal.linear, goal.expression), 0.0)
    given: dict[str, JsonValue] = {"sense": goal.sense, "expression": node}
    return given if scale == 1.0 else {**given, "scale": scale}


def driver_input(program: LinearProgram) -> dict[str, Any]:
    """The driver's input for ``program`` (``ithax_scip_driver``'s docstring).
    ``ValueError`` for one whose planning words are not written out (#1158)."""
    only_plain(program)
    return {
        "variables": [
            {
                "name": item.id,
                "type": item.type,
                "lower": _bound(item.lower),
                "upper": _bound(item.upper),
            }
            for item in program.variables
        ],
        "objective": _goal(program),
        "constraints": [_row(item) for item in program.constraints],
        # The model's solver settings, which SCIP takes as limits/time and limits/gap.
        "limits": {
            key: value
            for key, value in (
                ("time_limit", program.settings.time_limit),
                ("mip_gap", program.settings.mip_gap),
            )
            if value is not None
        },
        "types": {item.id: item.type for item in program.variables},
    }


def _stop(process: subprocess.Popen[bytes]) -> None:
    """Ends the driver: SIGTERM, then SIGKILL after ``GRACE_S``; reaps it."""
    process.terminate()
    try:
        process.wait(timeout=GRACE_S)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=GRACE_S)


def _wait(process: subprocess.Popen[bytes], cancel: CancelToken) -> bool:
    """Waits for the driver's end, and ends it on a cancel: whether it did."""
    while True:  # bound: the driver's end, or the cancel token
        try:
            process.wait(timeout=POLL_S)
            return False
        except subprocess.TimeoutExpired:
            if cancel.is_set():
                _stop(process)
                return True


def _slack(op: str, activity: float | None, rhs: float) -> float | None:
    if activity is None:
        return None
    if op == "<=":
        return clean(rhs - activity, rhs)
    if op == ">=":
        return clean(activity - rhs, rhs)
    return clean(-abs(activity - rhs), rhs)


#: A node of the driver's input: a number, or one operation with its arguments.
Node: TypeAlias = float | Mapping[str, Any]

#: The value of an expression with one argument (spec 1 "Nonlinear expressions").
UNARY: Mapping[str, Callable[[float], float]] = {
    "exp": math.exp,
    "log": math.log,
    "sqrt": math.sqrt,
    "abs": abs,
    "sin": math.sin,
    "cos": math.cos,
}


def _factors(node: Node) -> list[Node]:
    """The factors of a product, those of a product inside it included."""
    if isinstance(node, dict) and "product" in node:
        return [factor for part in node["product"] for factor in _factors(part)]
    return [node]


@dataclass(frozen=True)
class _Reading:
    """Reads driver nodes at a plan's ``values``: ``ArithmeticError`` or ``ValueError`` where one
    has no value.

    What must be 0 or more (under a root or a logarithm, or raised to a power that is no whole
    number) may lie below 0 by what a plan may miss a limit by, which rounding alone makes of
    ``2 - 1.1 - 0.9``, and counts as 0. Near 0 a root turns such a miss into a far larger one of
    its own, so ``shift`` moves what stands under one by a share of that tolerance."""

    values: Mapping[str, float]
    shift: float = 0.0

    def of(self, node: Node) -> float:
        if isinstance(node, int | float):
            return float(node)
        ((kind, value),) = node.items()
        if kind == "variable":
            return self.values[value]
        if kind == "sqrt":
            return math.sqrt(self.from_0(value, self.shift))
        if kind == "log":
            return math.log(self.from_0(value))
        if kind in UNARY:
            return UNARY[kind](self.of(value))
        if kind == "product":
            return self.product(node)
        if kind == "power":
            if float(value[1]).is_integer():
                return math.pow(self.of(value[0]), value[1])
            return math.pow(self.from_0(value[0], self.shift), value[1])
        parts = [self.of(item) for item in value]
        return math.fsum(parts) if kind == "sum" else parts[0] / parts[1]

    def from_0(self, node: Node, shift: float = 0.0) -> float:
        value = self.of(node)
        parts = node["sum"] if isinstance(node, dict) and "sum" in node else ()
        miss = PLAN_TOLERANCE * max([1.0, *(abs(self.of(part)) for part in parts)])
        return max(value + shift * miss, 0.0) if value >= -miss else value

    def product(self, node: Node) -> float:
        """A product's value, where ``a * log(a)`` is 0 at an ``a`` of 0, as it is near there."""
        factors = _factors(node)
        logs = [item["log"] for item in factors if isinstance(item, dict) and "log" in item]
        if any(self.from_0(part) == 0 for part in logs if part in factors):
            return 0.0
        return math.prod(map(self.of, factors))


def _worth(node: Node, values: Mapping[str, float | None]) -> float | None:
    """A driver node's value at a plan, ``None`` where it has none."""
    known = {name: value for name, value in values.items() if value is not None}
    try:
        return _Reading(known).of(node)
    except (ArithmeticError, KeyError, ValueError):
        return None


def _names(node: Node) -> set[str]:
    """The variables a driver node reads."""
    if isinstance(node, int | float):
        return set()
    ((kind, value),) = node.items()
    if kind == "variable":
        return {value}
    return set().union(*map(_names, value if isinstance(value, list) else [value]))


def _term(node: Node, reading: _Reading, whole: Set[str]) -> Term:
    """One part of a row's sum: a coefficient times a variable as such, any other
    expression as its value times 1."""
    exact = _names(node) <= whole
    if isinstance(node, dict) and (part := _linear_part(node)) is not None:
        return Term(part[0], reading.of(node["product"][1]), exact)
    return Term(1.0, reading.of(node), exact)


def _planned(found: Mapping[str, Any]) -> bool:
    """Whether the driver's answer has a plan to report."""
    return status_of(found["status"], found["solutions"]) in ("optimal", "feasible")


def _goal_holds(given: Mapping[str, Any], found: Mapping[str, Any]) -> bool:
    """Whether the value reported is the goal's at the plan, judged as a row is. SCIP
    bounds a variable of its own by the goal, and where that has no end, as ``log(x)`` near 0, it
    can call any value of it optimal. A plan that is not proved best may
    still be better than the value says."""
    if found["objective"] is None:
        return True
    goal = given["objective"]
    better = "<=" if goal["sense"] == "minimize" else ">="
    op = "==" if found["status"] == "optimal" else better
    row = {"expression": goal["expression"], "op": op, "rhs": found["objective"]}
    return _rows_hold(given, found, [row])


def _sound(given: Mapping[str, Any], found: Mapping[str, Any]) -> bool:
    """Whether the plan of the driver's answer meets every bound and row of the input at the
    values reported, and its goal is what SCIP says (#853). A plan with an infinite value is not
    judged."""
    return _rows_hold(given, found, given["constraints"]) and _goal_holds(given, found)


def _rows_hold(
    given: Mapping[str, Any], found: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]
) -> bool:
    values = _reported(given["types"], found["values"])
    known = {name: value for name, value in values.items() if value is not None}
    if len(known) != len(values):
        return True
    whole = {name for name, kind in given["types"].items() if kind != "continuous"}
    variables = [
        Variable(item["name"], item["type"], item["lower"], item["upper"])
        for item in given["variables"]
    ]
    if not bounds_hold(variables, known):
        return False
    judged = [row for row in rows if isinstance(row["expression"], dict)]
    try:
        return any([_all_hold(judged, _Reading(known, shift), whole) for shift in (0, 1, -1)])
    except (ArithmeticError, ValueError):  # an expression with no value at the plan, or beside it
        return False


def _all_hold(rows: Sequence[Mapping[str, Any]], reading: _Reading, whole: Set[str]) -> bool:
    return all(
        row_holds(
            [_term(part, reading, whole) for part in row["expression"]["sum"]],
            row["op"],
            row["rhs"],
        )
        for row in rows
    )


def _reported(
    types: Mapping[str, str], values: Mapping[str, float | None]
) -> dict[str, float | None]:
    """The driver's values as the results give them: whole variables rounded, others cleaned."""
    return {
        name: (float(round(value)) if types[name] != "continuous" else clean(value))
        if value is not None
        else None
        for name, value in values.items()
    }


def _capped(limits: Mapping[str, float], seconds: float) -> dict[str, float]:
    """``limits`` with a ``time_limit`` of at most ``seconds``."""
    kept = min(limits.get("time_limit", seconds), seconds)
    return {**limits, "time_limit": max(0.0, kept)}


def _out_of_time(found: Mapping[str, Any]) -> bool:
    return found["status"] == "timelimit" and not _planned(found)


def _timed(workdir: Path, limit_s: float | None) -> Path:
    """The input file to solve: the model's, stopping after ``SHARE`` of the run's time limit."""
    if limit_s is None:
        return INPUT_FILE
    given = read_json_object_file(workdir / INPUT_FILE)
    timed = {**given, "limits": _capped(given.get("limits", {}), limit_s * SHARE)}
    atomic_write(workdir / TIMED_INPUT_FILE, encode_json(timed))
    return TIMED_INPUT_FILE


class ScipAdapter(PlanAdapter):
    """The SCIP adapter for nonlinear ``optimization`` models."""

    name: str = "scip"
    version: str = metadata.version("pyscipopt")

    def capabilities(self) -> Capabilities:
        """The ``optimization`` domain, SCIP's Apache-2.0, run as a separate process."""
        return Capabilities(
            domains=("optimization",),
            component_types={},
            hardware=(),
            parallel_modes=(),
            licence="Apache-2.0",
            invocation="process",
            distribution="pyscipopt",
        )

    def validate(self, model: Model) -> list[Issue]:
        """Checks beyond the common ones: E523 for each feature SCIP does not solve, a
        ``trade_off`` (review of PR #381: it was dropped). Every expression node spec 1
        allows is one SCIP takes (E520 refuses the rest)."""
        return unsupported(model, "scip")

    def write_plan(self, program: LinearProgram, folder: Path) -> None:
        """Writes the driver's input to ``folder/input.json``."""
        atomic_write(folder / INPUT_FILE, encode_json(driver_input(program)))

    def solve_plan(
        self,
        folder: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
        limit_s: float | None,
    ) -> None:
        """Runs the driver on ``input.json`` until it ends or ``cancel`` is set; on a cancel
        it is stopped and nothing is written. A plan that breaks a limit is solved for once
        more, strictly (#787): ``PlanBroken`` when that one does too. ``RuntimeError`` when
        the driver fails."""
        output = folder / OUTPUT_FILE
        remove(output)
        if cancel.is_set():
            return
        output.parent.mkdir(parents=True, exist_ok=True)
        on_progress(Progress(0.0, "Solving with SCIP"))
        started = time.monotonic()
        found = self._solved(folder, _timed(folder, limit_s), cancel)
        if found is None:
            return
        given = read_json_object_file(folder / INPUT_FILE)
        own = given.get("limits", {}).get("time_limit")

        def no_plan() -> NoPlanInTime:
            return NoPlanInTime(comes_first(own, limit_s, SHARE, time.monotonic() - started))

        if _out_of_time(found):
            raise no_plan()
        elsewhere = found.get("without_goal")
        if elsewhere is not None and _rows_hold(given, elsewhere, given["constraints"]):
            raise PlanBroken("SCIP", endless=True)  # the limits leave plans, and none is best
        if _planned(found) and not _sound(given, found):
            strict = {**given, "limits": {**given.get("limits", {}), "feasibility": STRICT}}
            if limit_s is not None:
                left = limit_s * LAST - (time.monotonic() - started)
                strict["limits"] = _capped(strict["limits"], left)
            atomic_write(folder / STRICT_INPUT_FILE, encode_json(strict))
            on_progress(Progress(0.5, "The plan breaks a limit: solving again, strictly"))
            try:
                found = self._solved(folder, STRICT_INPUT_FILE, cancel)
            except RuntimeError as error:  # SCIP can end in an error so strictly
                raise PlanBroken("SCIP") from error
            if found is None:
                return
            if _out_of_time(found):
                raise no_plan()
            # The first solve found a plan, so none from the strict one proves nothing.
            if not (_planned(found) and _sound(given, found)):
                endless = _planned(found) and _rows_hold(given, found, given["constraints"])
                raise PlanBroken("SCIP", endless=endless)
        atomic_write(output, encode_json(found))
        on_progress(Progress(1.0, "Solved with SCIP"))

    def _solved(self, folder: Path, given: Path, cancel: CancelToken) -> dict[str, Any] | None:
        """The driver's output for the input file ``given``; ``None`` on a cancel."""
        partial = (folder / OUTPUT_FILE).with_suffix(".part")
        command = [sys.executable, "-m", DRIVER, str(folder / given), str(partial)]
        log = folder / LOG_FILE
        with (
            log.open("wb") as stderr,
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=stderr) as process,
        ):
            try:
                stopped = _wait(process, cancel)
            except BaseException:  # or leaving the block would wait for the driver's own end
                _stop(process)
                raise
        try:
            if stopped:
                return None
            if process.returncode != 0 or not partial.exists():
                errors = log.read_bytes()[-2000:].decode("utf-8", "replace")
                raise RuntimeError(f"the SCIP driver failed ({process.returncode}): {errors}")
            return read_json_object_file(partial)
        finally:
            with contextlib.suppress(OSError):  # one that stays is no reason to lose the answer
                remove(partial)

    def read_plan(self, folder: Path) -> Results:
        """The solution in spec 2's layout, as ``Results.solution``; ``RuntimeError`` when
        SCIP ended with no status of spec 2 (the run fails, E190)."""
        found = read_json_object_file(folder / OUTPUT_FILE)
        given = read_json_object_file(folder / INPUT_FILE)
        status = status_of(found["status"], found["solutions"])
        limits: Mapping[str, float] = given.get("limits", {})
        settings = {key: limits.get(key) for key in ("time_limit", "mip_gap")}
        if status is None:
            raise RuntimeError(f"SCIP ended with the status {found['status']}")
        if status not in ("optimal", "feasible"):
            empty: dict[str, Any] = {
                "objective": None,
                "gap": None,
                "settings": settings,
                "variables": {},
                "constraints": {},
            }
            return Results(tables={}, warnings=[], solution={"status": status, **empty})
        variables = _reported(given["types"], found["values"])
        constraints = {}
        for item in given["constraints"]:
            activity = found["activities"].get(item["name"])
            if activity is None and found["activities"]:  # as SCIP has none for 0 * log(0)
                activity = _worth(item["expression"], found["values"])
            slack = _slack(item["op"], activity, item["rhs"])
            if slack is not None:
                slack /= item.get("scale", 1.0)
            constraints[item["name"]] = {
                "tight": slack is not None and is_tight(slack),
                "slack": slack,
                "dual": None,
            }
        objective = found["objective"]
        if objective is not None:
            objective /= given["objective"].get("scale", 1.0)
        solution: dict[str, Any] = {
            "status": status,
            "objective": None if objective is None else clean(objective),
            "gap": found["gap"],
            "settings": settings,
            "variables": variables,
            "constraints": constraints,
        }
        return Results(tables={}, warnings=[], solution=solution)
