"""A plan found before a time limit is reported (#814; spec 2 "Mathematical optimization in the
model file", Time).

The hard case is a knapsack with ten limits and 100 yes/no decisions whose values follow their
weights, the kind of Chu and Beasley (1998): HiGHS finds a plan at once and needs far longer
than these tests to prove one the best.
"""

from __future__ import annotations

import json
import math
import pickle
import random
import threading
import time
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ithax.engines.optimize import front as optimize_front
from ithax.engines.optimize import solver
from ithax.engines.optimize.adapter import SOLUTION_FILE, HighsAdapter
from ithax.engines.optimize.front import front
from ithax.engines.optimize.highs import Program, Results
from ithax.engines.optimize.solver import DEADLINE, INTERRUPT, SolverStopped, capped, solve
from ithax.engines.optimize.translate import read_input
from ithax.engines.time_limit import (
    LAST,
    LIMIT_FILE,
    SHARE,
    NoPlanInTime,
    comes_first,
    read_time_limit,
    write_time_limit,
)
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.runs.limits import Limits
from ithax.runs.targets import LocalTarget
from ithax.strict_json import encode_json


def hard(**more: Any) -> dict[str, Any]:
    drawn = random.Random(814)
    names = [f"item{n}" for n in range(100)]
    rows = [{name: drawn.randint(1, 1000) for name in names} for _ in range(10)]
    values = {name: sum(row[name] for row in rows) // 10 + drawn.randint(0, 500) for name in names}
    return {
        "format_version": "0.7",
        "meta": {"name": "Hard to prove"},
        "domain": "optimization",
        "variables": [{"id": name, "type": "binary"} for name in names],
        "objective": {"sense": "maximize", "linear": values},
        "constraints": [
            {"id": f"room{n}", "linear": row, "op": "<=", "rhs": sum(row.values()) // 2}
            for n, row in enumerate(rows)
        ],
        **more,
    }


def two_goals(points: int = 3, kind: str = "integer") -> dict[str, Any]:
    """x + y >= 3 with two costs; ``x`` and ``y`` whole."""
    return {
        "format_version": "0.9",
        "meta": {"name": "Two goals"},
        "domain": "optimization",
        "variables": [{"id": name, "type": kind, "lower": 0, "upper": 9} for name in "xy"],
        "objective": {"sense": "minimize", "linear": {"x": 1, "y": 3}},
        "constraints": [{"id": "need", "linear": {"x": 1, "y": 1}, "op": ">=", "rhs": 3}],
        "trade_off": {
            "method": "epsilon_constraint",
            "points": points,
            "objectives": [{"id": "other", "sense": "minimize", "linear": {"x": 2, "y": 1}}],
        },
    }


def loaded(document: Mapping[str, Any]) -> Model:
    result = load_document(document)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    return result.model


def ran(document: Mapping[str, Any], workdir: Path, limit_s: float | None) -> dict[str, Any]:
    adapter = HighsAdapter()
    adapter.translate(loaded(document), None, workdir)
    if limit_s is not None:
        write_time_limit(workdir, limit_s)
    adapter.run(workdir, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(workdir).solution
    assert solution is not None
    return solution


def limits_of_solves(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The ``time_limit`` HiGHS is given at each solve."""
    seen: list[float] = []
    real = Program.solved

    def solved(self: Program, options: Mapping[str, Any], *more: Any) -> Results:
        seen.append(options.get("time_limit", math.inf))
        return real(self, options, *more)

    monkeypatch.setattr(Program, "solved", solved)
    return seen


def test_a_run_that_reaches_its_limit_keeps_the_plan_found(tmp_path: Path) -> None:
    """The whole path, as the service runs it: before #814 this run was killed, E192. A tenth of
    the limit is left for the results, which a machine busy with other tests needs."""
    target = LocalTarget(tmp_path / "runs", limits=Limits(time_s=20.0, memory_bytes=None))
    run = target.create(encode_json(hard()))
    assert run.execute() == "done", run.manifest["error"]
    summary = json.loads((run.folder / "summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "feasible"
    assert summary["gap"] > solver.PROVEN_GAP
    assert summary["settings"] == {"time_limit": None, "mip_gap": None}  # the model's own
    assert sum(summary["variables"].values()) > 0
    assert (run.engine_folder / LIMIT_FILE).exists()


def test_a_solve_gets_its_share_and_the_model_s_own_limit_when_sooner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = limits_of_solves(monkeypatch)
    document = {**hard(), "variables": [{"id": f"item{n}", "type": "binary"} for n in range(100)]}
    document["constraints"] = [{"id": "few", "linear": {"item0": 1}, "op": "<=", "rhs": 1}]
    ran(document, tmp_path / "share", 100.0)
    assert seen[0] == 100.0 * SHARE
    # The probes for other plans may take as long as the solve did, or 10 s.
    assert [limit for limit in seen[1:] if limit > solver.PROBE_S] == []
    seen.clear()
    ran({**document, "solver": {"time_limit": "20 s"}}, tmp_path / "own", 100.0)
    assert seen[0] == 20.0
    seen.clear()
    ran(document, tmp_path / "none", None)
    assert seen[0] == math.inf


def test_a_linear_program_has_all_of_the_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = limits_of_solves(monkeypatch)
    ran(two_goals(kind="continuous"), tmp_path, 100.0)
    assert 100 * SHARE < seen[0] <= 100 * LAST


def test_no_solve_goes_past_the_deadline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    HighsAdapter().translate(loaded(hard()), None, tmp_path)
    program = read_input(tmp_path)
    seen = limits_of_solves(monkeypatch)
    with pytest.raises(SolverStopped, match="maxTimeLimit") as stopped:
        solve(program, options={DEADLINE: time.monotonic() - 1})
    assert stopped.value.at_a_limit
    assert set(seen) == {0.0}
    assert capped({"time_limit": 3.0}, 5.0) == {"time_limit": 3.0}
    assert capped({"mip_rel_gap": 0.1}, 5.0) == {"mip_rel_gap": 0.1, "time_limit": 5.0}


def test_the_plan_is_written_before_the_probes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found: list[dict[str, Any]] = []

    def probe(*_: object) -> bool:
        found.append(json.loads((tmp_path / SOLUTION_FILE).read_text(encoding="utf-8")))
        return True

    monkeypatch.setattr(solver, "_has_alternate", probe)
    ran(_one_goal(), tmp_path, 100.0)
    assert [(item["status"], item["alternate"]) for item in found] == [("optimal", False)]
    after = json.loads((tmp_path / SOLUTION_FILE).read_text(encoding="utf-8"))
    assert after["alternate"] is True


def _one_goal() -> dict[str, Any]:
    document = two_goals()
    del document["trade_off"]
    return document


@pytest.mark.parametrize(
    ("own", "path", "hint"),
    [
        (None, "", "Raise the time limit in Settings, or make the model smaller."),
        (
            "1 s",
            "/solver/time_limit",
            "Raise 'time_limit' in the model's 'solver' settings, or make the model smaller.",
        ),
    ],
)
def test_a_limit_before_any_plan_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, own: str | None, path: str, hint: str
) -> None:
    def stopped(*_: object, **__: object) -> None:
        raise SolverStopped("maxTimeLimit")

    monkeypatch.setattr(solver, "_attempt", stopped)
    with pytest.raises(NoPlanInTime) as raised:
        ran(hard(**({} if own is None else {"solver": {"time_limit": own}})), tmp_path, 100.0)
    issue = raised.value.issue
    assert (issue.code, issue.path, issue.hint) == ("E192", path, hint)
    assert pickle.loads(pickle.dumps(raised.value)).issue == issue
    assert not (tmp_path / SOLUTION_FILE).exists()


def test_the_limit_to_raise_is_the_one_that_came_first() -> None:
    """Review of PR #1015: a model's 3,600 s never ends a solve of a run of 600 s."""
    assert not comes_first(None, 600.0, LAST, 1.0)
    assert not comes_first(3600.0, 600.0, LAST, 1.0)
    assert comes_first(540.0, 600.0, LAST, 540.0)
    assert not comes_first(540.0, 600.0, LAST, 541.0)  # a second solve, which the run's ended
    assert comes_first(3600.0, None, LAST, 3600.0)


def test_a_trade_off_keeps_the_points_that_a_gap_or_a_limit_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Points that stop with a plan are kept and marked; those with none are counted."""
    HighsAdapter().translate(loaded(two_goals(points=4)), None, tmp_path)
    program = read_input(tmp_path)
    whole = front(program)
    assert all(point.proven for point in whole)
    first = solver._attempt
    asked: list[int] = []

    def attempt(*given: Any, **more: Any) -> Any:
        asked.append(1)
        if len(asked) == 7:  # the second point's first solve
            raise SolverStopped("maxTimeLimit")
        return solver._unproven(first(*given, **more))

    monkeypatch.setattr(solver, "_attempt", attempt)
    stopped: list[int] = []
    points = front(program, on_stopped=stopped.append)
    assert points
    assert not any(point.proven for point in points)
    # The point with no plan, and the two that did not prove a goal's best value.
    assert sum(stopped) == 3
    assert len(points) <= len(whole)


def test_a_proven_point_is_kept_of_two_that_are_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    HighsAdapter().translate(loaded(two_goals()), None, tmp_path)
    program = read_input(tmp_path)
    first = solver._attempt
    asked: list[int] = []

    def attempt(*given: Any, **more: Any) -> Any:
        """The payoff table, the first four solves, is unproven; the grid is proven."""
        asked.append(1)
        found = first(*given, **more)
        return solver._unproven(found) if len(asked) <= 4 else found

    monkeypatch.setattr(solver, "_attempt", attempt)
    assert all(point.proven for point in front(program))


@pytest.mark.parametrize(("kind", "solves"), [("continuous", 7), ("integer", 10)])
def test_a_front_s_solves_share_the_time_left(
    kind: str, solves: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    HighsAdapter().translate(loaded(two_goals(points=3, kind=kind)), None, tmp_path)
    seen = limits_of_solves(monkeypatch)
    front(read_input(tmp_path), {DEADLINE: time.monotonic() + 700.0})
    # Two solves for each of the two goals, then three points, each twice over whole numbers.
    assert len(seen) == solves
    assert seen[0] == pytest.approx(700 / solves, abs=5)
    assert seen[-1] > 600


def test_a_point_whose_second_solve_stops_is_kept_and_not_proven(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#1021: the front has the point, so it is not short of one."""
    HighsAdapter().translate(loaded(two_goals(points=2)), None, tmp_path)
    program = read_input(tmp_path)
    first = solver._attempt
    asked: list[int] = []

    def attempt(*given: Any, **more: Any) -> Any:
        asked.append(1)
        if len(asked) in (6, 8):
            raise SolverStopped("maxTimeLimit")
        return first(*given, **more)

    monkeypatch.setattr(solver, "_attempt", attempt)
    stopped: list[int] = []
    whole = front(program, on_stopped=stopped.append)
    assert len(asked) == 8 and sum(stopped) == 0
    assert len(whole) == 2


@pytest.mark.parametrize("second", ["none", "worse"])
def test_a_point_without_its_second_proof_keeps_the_first_plan(
    second: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#1021: a second solve that stops, with no plan or with one worse than the first solve's,
    leaves the first plan, not proven. The third of five grid points is no payoff row."""
    HighsAdapter().translate(loaded(two_goals(points=4)), None, tmp_path)
    program = read_input(tmp_path)
    real = solver.solve
    asked: list[int] = []

    def attempt(*given: Any, **more: Any) -> Any:
        asked.append(1)
        found = real(*given, **more)
        if len(asked) <= 4 or len(asked) % 2:  # the payoff rows, and each point's first solve
            return found
        if second == "none":
            raise SolverStopped("maxTimeLimit")
        return replace(found, status="feasible", values={"x": 9.0, "y": 9.0})

    monkeypatch.setattr("ithax.engines.optimize.front.solve", attempt)
    points = front(program)
    inner = [(point.values, point.proven) for point in points[1:-1]]
    assert inner == [
        ({"objective": 7.0, "other": 4.0}, False),
        ({"objective": 5.0, "other": 5.0}, False),
    ]


def test_a_part_no_float_holds_leaves_the_point_not_proven(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = two_goals(points=3)
    document["trade_off"]["method"] = "weighted_sum"
    document["trade_off"]["objectives"].append(
        {"id": "third", "sense": "minimize", "linear": {"x": 1}}
    )
    HighsAdapter().translate(loaded(document), None, tmp_path)
    program = read_input(tmp_path)
    settled = optimize_front._settled
    given_back: list[bool] = []

    def too_large(*given: Any) -> Any:
        with monkeypatch.context() as patched:
            patched.setattr(optimize_front, "_combined", lambda _: None)
            point = settled(*given)
        if sum(weight > 0 for weight in given[3].weights) == 2:
            given_back.append(point.proven)
        return point

    monkeypatch.setattr(optimize_front, "_settled", too_large)
    assert front(program)
    assert given_back and not any(given_back)


def test_a_payoff_row_is_proven_only_when_both_its_solves_are(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of PR #1015: the second solve proves its plan the best beside the value the first
    one found, which another plan may beat; and the front then ends before the goal's best."""
    HighsAdapter().translate(loaded(two_goals(points=2)), None, tmp_path)
    program = read_input(tmp_path)
    real = solver.solve
    asked: list[int] = []

    def stopped_early(*given: Any, **more: Any) -> Any:
        """The first solve ends with x 0 and y 9, at 27 where the best is 3."""
        asked.append(1)
        found = real(*given, **more)
        if len(asked) > 1:
            return found
        return replace(found, status="feasible", objective=27.0, values={"x": 0.0, "y": 9.0})

    monkeypatch.setattr("ithax.engines.optimize.front.solve", stopped_early)
    short: list[int] = []
    solves = optimize_front._Solves({}, lambda: False, short.append, 4)
    rows = optimize_front._payoff(program, optimize_front._goals(program), solves)
    assert [row.proven for row in rows] == [False, True]
    assert short == [1]


@pytest.mark.parametrize(("kind", "reached"), [("continuous", 3), ("integer", 2)])
def test_a_trade_off_starts_no_solve_after_the_run_s_time(
    kind: str, reached: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of PR #1015: a thousand solves of 0 s, each built first, outlasted the run.
    Over whole numbers the second point has only the first of its two solves (#1021)."""
    HighsAdapter().translate(loaded(two_goals(points=30, kind=kind)), None, tmp_path)
    program = read_input(tmp_path)
    clock = [0.0]
    monkeypatch.setattr(
        "ithax.engines.optimize.front.time", SimpleNamespace(monotonic=lambda: clock[0])
    )
    real = solver.solve
    asked: list[int] = []

    def slow(*given: Any, **more: Any) -> Any:
        asked.append(1)
        clock[0] += 10.0
        more["options"] = {}
        return real(*given, **more)

    monkeypatch.setattr("ithax.engines.optimize.front.solve", slow)
    short: list[int] = []
    points = front(program, {DEADLINE: 65.0}, on_stopped=short.append)
    assert len(asked) == 7  # the last one started at 60 s
    assert sum(short) == 30 - reached
    assert points
    asked.clear()
    assert front(program, {DEADLINE: 0.0}, on_stopped=short.append) == []
    assert asked == []
    assert sum(short) == (30 - reached) + 2 + 30  # each goal's first solve, and the grid


def test_the_plan_is_written_before_the_trade_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def written(*_: object, **__: object) -> list[object]:
        found = json.loads((tmp_path / SOLUTION_FILE).read_text(encoding="utf-8"))
        assert found["status"] == "optimal" and "trade_off" not in found
        return []

    monkeypatch.setattr(optimize_front, "front", written)
    assert ran(two_goals(), tmp_path, 100.0)["trade_off"]["front"] == []


def test_a_broken_plan_whose_next_solve_ran_out_of_time_is_e192(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not E524, which blames the model's numbers (review of PR #1015)."""
    real = solver._attempt
    asked: list[int] = []

    def attempt(*given: Any, **more: Any) -> Any:
        asked.append(1)
        if len(asked) > 1:
            raise SolverStopped("maxTimeLimit")
        return real(*given, **more)

    monkeypatch.setattr(solver, "_attempt", attempt)
    monkeypatch.setattr(solver, "_sound", lambda *_: False)
    with pytest.raises(NoPlanInTime):
        ran(_one_goal(), tmp_path, 100.0)
    assert len(asked) > 1


def test_the_summary_says_which_points_are_proven(tmp_path: Path) -> None:
    trade_off = ran(two_goals(), tmp_path, 100.0)["trade_off"]
    assert trade_off["proven"] == [True] * len(trade_off["front"])
    assert trade_off["stopped"] == 0


@pytest.mark.parametrize("text", ['{"time_limit_s": 0}', '{"time_limit_s": "9"}', "{}"])
def test_a_limit_that_is_no_time_is_none(tmp_path: Path, text: str) -> None:
    assert read_time_limit(tmp_path) is None
    (tmp_path / LIMIT_FILE).write_text(text, encoding="utf-8")
    assert read_time_limit(tmp_path) is None


def test_a_cancel_ends_a_solve_that_is_under_way(tmp_path: Path) -> None:
    """#1156: HiGHS asks for the run's cancel while it searches. Before, it searched on until
    its worker was terminated."""
    HighsAdapter().translate(loaded(hard()), None, tmp_path)
    cancel = threading.Event()
    asked: list[float] = []

    def ask() -> None:
        asked.append(time.monotonic())
        cancel.set()

    timer = threading.Timer(1.0, ask)
    HighsAdapter().run(tmp_path, lambda _: timer.start(), cancel, 1)
    assert time.monotonic() - asked[0] < 5.0  # far below the time the search needs
    assert not (tmp_path / SOLUTION_FILE).exists()


@pytest.mark.parametrize("workers", [1, 2, 1])
def test_a_solve_keeps_to_the_run_s_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, workers: int
) -> None:
    """HiGHS's scheduler is one in a process, and refuses a solve that asks for another number
    of threads than it was started with (#1156)."""
    seen: list[Any] = []
    real = Program.solved

    def solved(self: Program, options: Mapping[str, Any], *more: Any) -> Results:
        seen.append(options["threads"])
        return real(self, options, *more)

    monkeypatch.setattr(Program, "solved", solved)
    HighsAdapter().translate(loaded(two_goals()), None, tmp_path)
    HighsAdapter().run(tmp_path, lambda _: None, threading.Event(), workers)
    solution = HighsAdapter().collect(tmp_path).solution
    assert solution is not None and solution["status"] == "optimal"
    assert solution["trade_off"]["front"]
    assert set(seen) == {workers}


def test_what_the_cancel_raises_is_not_lost(tmp_path: Path) -> None:
    """HiGHS would end with an error of its own, which names no cause."""
    HighsAdapter().translate(loaded(hard()), None, tmp_path)

    def broken() -> bool:
        raise OSError("the cancel cannot be read")

    with pytest.raises(OSError, match="cannot be read"):
        solve(read_input(tmp_path), options={INTERRUPT: broken})
