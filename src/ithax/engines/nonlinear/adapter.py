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
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Mapping
from importlib import metadata
from pathlib import Path
from typing import Any

from ithax.engines.adapter import CancelToken, Capabilities, Progress, Results
from ithax.engines.features import unsupported
from ithax.engines.optimize.values import clean, is_tight
from ithax.files import atomic_write
from ithax.model.issues import Issue
from ithax.model.model import Expression, JsonValue, LinearProgram, Model
from ithax.strict_json import encode_json, read_json_object_file

__all__ = ["DRIVER", "GRACE_S", "INPUT_FILE", "LOG_FILE", "OUTPUT_FILE", "ScipAdapter", "status_of"]

INPUT_FILE = Path("input.json")
OUTPUT_FILE = Path("output") / "scip.json"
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


def driver_input(program: LinearProgram) -> dict[str, Any]:
    """The driver's input for ``program`` (``ithax_scip_driver``'s docstring)."""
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
        "objective": {
            "sense": program.objective.sense,
            "expression": _expression(program.objective.linear, program.objective.expression),
        },
        "constraints": [
            {
                "name": item.id,
                "expression": _expression(item.linear, item.expression),
                "op": item.op,
                "rhs": float(item.rhs),
            }
            for item in program.constraints
        ],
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


class ScipAdapter:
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

    def translate(self, model: Model, experiment_id: str | None, workdir: Path) -> None:
        """Writes the driver's input to ``workdir/input.json``."""
        if experiment_id is not None:
            raise ValueError(
                f"an optimization model has no experiments, but {experiment_id!r} was given"
            )
        if model.program is None:
            raise ValueError(f"model {model.meta.name!r} is not an optimization model")
        workdir.mkdir(parents=True, exist_ok=True)
        atomic_write(workdir / INPUT_FILE, encode_json(driver_input(model.program)))

    def run(
        self,
        workdir: Path,
        on_progress: Callable[[Progress], None],
        cancel: CancelToken,
        workers: int,
    ) -> None:
        """Runs the driver on ``input.json`` until it ends or ``cancel`` is set; on a cancel
        it is stopped and nothing is written. ``RuntimeError`` when the driver fails."""
        output = workdir / OUTPUT_FILE
        output.unlink(missing_ok=True)
        if cancel.is_set():
            return
        output.parent.mkdir(parents=True, exist_ok=True)
        partial = output.with_suffix(".part")
        on_progress(Progress(0.0, "Solving with SCIP"))
        command = [sys.executable, "-m", DRIVER, str(workdir / INPUT_FILE), str(partial)]
        log = workdir / LOG_FILE
        with (
            log.open("wb") as stderr,
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=stderr) as process,
        ):
            try:
                stopped = _wait(process, cancel)
            except BaseException:  # or leaving the block would wait for the driver's own end
                _stop(process)
                raise
            if stopped:
                partial.unlink(missing_ok=True)
                return
        if process.returncode != 0 or not partial.exists():
            partial.unlink(missing_ok=True)
            errors = log.read_bytes()[-2000:].decode("utf-8", "replace")
            raise RuntimeError(f"the SCIP driver failed ({process.returncode}): {errors}")
        atomic_write(output, partial.read_bytes())
        partial.unlink()
        on_progress(Progress(1.0, "Solved with SCIP"))

    def collect(self, workdir: Path) -> Results:
        """The solution in spec 2's layout, as ``Results.solution``; ``RuntimeError`` when
        SCIP ended with no status of spec 2 (the run fails, E190)."""
        found = read_json_object_file(workdir / OUTPUT_FILE)
        given = read_json_object_file(workdir / INPUT_FILE)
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
        types: Mapping[str, str] = given["types"]
        variables = {
            name: (float(round(value)) if types[name] != "continuous" else clean(value))
            if value is not None
            else None
            for name, value in found["values"].items()
        }
        constraints = {}
        for item in given["constraints"]:
            slack = _slack(item["op"], found["activities"].get(item["name"]), item["rhs"])
            constraints[item["name"]] = {
                "tight": slack is not None and is_tight(slack),
                "slack": slack,
                "dual": None,
            }
        objective = found["objective"]
        solution: dict[str, Any] = {
            "status": status,
            "objective": None if objective is None else clean(objective),
            "gap": found["gap"],
            "settings": settings,
            "variables": variables,
            "constraints": constraints,
        }
        return Results(tables={}, warnings=[], solution=solution)
