"""The ``scip`` adapter (#348): nonlinear and mixed-integer nonlinear models on SCIP, run by
the separate driver ``ithax_scip_driver`` (spec 2 "Nonlinear optimization"; judge decision
on #291)."""

from __future__ import annotations

import json
import pickle
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.adapter import Progress
from ithax.engines.nonlinear.adapter import (
    INPUT_FILE,
    LOG_FILE,
    OUTPUT_FILE,
    STRICT_INPUT_FILE,
    ScipAdapter,
    _sound,
    driver_input,
    status_of,
)
from ithax.engines.optimize.plan_check import PlanBroken
from ithax.engines.registry import installed_adapters
from ithax.engines.time_limit import NoPlanInTime, write_time_limit
from ithax.model.loading import load_document
from ithax.model.model import Expression, LinearConstraint, LinearObjective, LinearProgram, Variable
from ithax.strict_json import encode_json
from large_limits import job_shop
from platforms import posix_only
from processes import processes_naming

ROOT = Path(__file__).resolve().parents[3]
BENCHMARKS = ROOT / "benchmarks"
COFFEE_SHOP = ROOT / "examples" / "coffee_shop.json"


def case(name: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((BENCHMARKS / name / "model.json").read_text("utf-8"))
    return loaded


def solved(document: dict[str, Any], workdir: Path) -> dict[str, Any]:
    result = load_document(document)
    assert result.model is not None, [issue.as_dict() for issue in result.issues]
    adapter = ScipAdapter()
    assert adapter.validate(result.model) == []
    adapter.translate(result.model, None, workdir)
    adapter.run(workdir, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(workdir).solution
    assert solution is not None
    return solution


def test_the_adapter_is_installed_runs_out_of_process_and_names_scips_licence() -> None:
    adapter = installed_adapters()["scip"]
    capabilities = adapter.capabilities()
    assert capabilities.domains == ("optimization",)
    assert capabilities.invocation == "process"
    assert capabilities.licence == "Apache-2.0"
    assert capabilities.distribution == "pyscipopt"


def test_hs71_reaches_its_published_optimum(tmp_path: Path) -> None:
    solution = solved(case("hs71"), tmp_path)
    assert solution["status"] == "optimal"
    assert solution["objective"] == pytest.approx(17.0140173, abs=1e-5)
    assert list(solution["constraints"]) == ["product", "squares"]
    squares = solution["constraints"]["squares"]
    assert squares["tight"] is True and squares["dual"] is None
    assert solution["gap"] == 0


def test_an_integer_variable_is_reported_whole(tmp_path: Path) -> None:
    solution = solved(case("server_count"), tmp_path)
    assert solution["variables"]["s"] == 10
    assert solution["objective"] == pytest.approx(76.6666667, abs=1e-5)


def test_the_driver_input_adds_linear_and_expression(tmp_path: Path) -> None:
    result = load_document(case("two_sites"))
    assert result.model is not None
    ScipAdapter().translate(result.model, None, tmp_path)
    written = json.loads((tmp_path / INPUT_FILE).read_text(encoding="utf-8"))
    objective = written["objective"]["expression"]
    assert objective["sum"][0] == {"product": [0.8, {"variable": "y0"}]}
    assert objective["sum"][-1]["sum"][0] == {"power": [{"sum": [{"variable": "x0"}, -1.5]}, 2]}
    assert written["variables"][3] == {"name": "y0", "type": "binary", "lower": None, "upper": None}


def test_an_infeasible_model_has_no_plan(tmp_path: Path) -> None:
    document = case("hs71")
    document["constraints"][0]["rhs"] = 1000
    solution = solved(document, tmp_path)
    assert (solution["status"], solution["objective"], solution["variables"]) == (
        "infeasible",
        None,
        {},
    )


@pytest.mark.parametrize(
    ("status", "solutions", "expected"),
    [
        ("optimal", 3, "optimal"),
        ("infeasible", 0, "infeasible"),
        ("unbounded", 1, "unbounded"),
        ("timelimit", 2, "feasible"),
        ("gaplimit", 1, "feasible"),
        ("userinterrupt", 4, "feasible"),
        ("timelimit", 0, None),
        ("inforunbd", 0, None),
    ],
)
def test_scips_status_maps_to_spec_2s(status: str, solutions: int, expected: str | None) -> None:
    assert status_of(status, solutions) == expected


def test_a_driver_that_fails_raises_and_leaves_no_solution(tmp_path: Path) -> None:
    result = load_document(case("camel"))
    assert result.model is not None
    adapter = ScipAdapter()
    adapter.translate(result.model, None, tmp_path)
    (tmp_path / INPUT_FILE).write_text("{}", encoding="utf-8")  # no variables: the driver fails
    with pytest.raises(RuntimeError, match="SCIP driver"):
        adapter.run(tmp_path, lambda _: None, threading.Event(), 1)
    assert not (tmp_path / OUTPUT_FILE).exists()


def test_a_cancel_stops_the_driver_and_writes_nothing(tmp_path: Path) -> None:
    result = load_document(case("camel"))
    assert result.model is not None
    adapter = ScipAdapter()
    adapter.translate(result.model, None, tmp_path)
    cancel = threading.Event()
    cancel.set()
    adapter.run(tmp_path, lambda _: None, cancel, 1)
    assert not (tmp_path / OUTPUT_FILE).exists()


@posix_only("Windows has no SIGTERM to ignore")
def test_a_driver_that_ignores_sigterm_is_killed_on_a_cancel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = tmp_path / "stubborn" / "stubborn_driver.py"
    driver.parent.mkdir()
    ready = tmp_path / "ready"
    driver.write_text(
        "import signal, sys, time\n"
        "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        "open(sys.argv[2], 'w').close()\n"
        f"open({str(ready)!r}, 'w').close()\n"
        "time.sleep(60)\n",
        "utf-8",
    )
    monkeypatch.setenv("PYTHONPATH", str(driver.parent))
    monkeypatch.setattr("ithax.engines.nonlinear.adapter.DRIVER", "stubborn_driver")
    monkeypatch.setattr("ithax.engines.nonlinear.adapter.GRACE_S", 1.0)
    workdir = tmp_path / "run"
    workdir.mkdir()

    class OnceReady:
        def is_set(self) -> bool:
            return ready.exists()

    reports: list[Progress] = []
    ScipAdapter().run(workdir, reports.append, OnceReady(), 1)
    assert [report.fraction for report in reports] == [0.0]  # never said to be solved
    assert processes_naming(str(workdir)) == []
    assert not (workdir / OUTPUT_FILE).exists()
    assert not (workdir / OUTPUT_FILE).with_suffix(".part").exists()


def test_translate_refuses_an_experiment_and_a_model_that_is_no_program(tmp_path: Path) -> None:
    program = load_document(case("camel")).model
    process = load_document(json.loads(COFFEE_SHOP.read_text("utf-8"))).model
    assert program is not None and process is not None
    with pytest.raises(ValueError, match="no experiments, but 'base'"):
        ScipAdapter().translate(program, "base", tmp_path)
    with pytest.raises(ValueError, match="is not an optimization model"):
        ScipAdapter().translate(process, None, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_an_end_of_scip_with_no_status_of_spec_2_fails_the_collect(tmp_path: Path) -> None:
    program = load_document(case("camel")).model
    assert program is not None
    ScipAdapter().translate(program, None, tmp_path)
    output = tmp_path / OUTPUT_FILE
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps({"status": "timelimit", "solutions": 0}), "utf-8")
    with pytest.raises(RuntimeError, match="SCIP ended with the status timelimit"):
        ScipAdapter().collect(tmp_path)


@posix_only("the driver is looked for in /proc")
def test_a_token_that_cannot_be_read_ends_the_driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#698: whatever fails while the driver runs ends it, where leaving its block waited for
    the driver's own end."""
    driver = tmp_path / "slow" / "slow_driver.py"
    driver.parent.mkdir()
    own_end = tmp_path / "own-end"
    driver.write_text(f"import time\ntime.sleep(60)\nopen({str(own_end)!r}, 'w')\n", "utf-8")
    monkeypatch.setenv("PYTHONPATH", str(driver.parent))
    monkeypatch.setattr("ithax.engines.nonlinear.adapter.DRIVER", "slow_driver")
    workdir = tmp_path / "run"
    workdir.mkdir()
    looks: list[int] = []

    class Unreadable:
        def is_set(self) -> bool:
            looks.append(len(processes_naming(str(workdir))))
            if len(looks) > 1:
                raise OSError("no descriptor left")
            return False

    with pytest.raises(OSError, match="no descriptor left"):
        ScipAdapter().run(workdir, lambda _: None, Unreadable(), 1)
    assert looks == [0, 1]  # before it is started, and while it runs
    assert processes_naming(str(workdir)) == [] and not own_end.exists()


def test_a_driver_writing_much_to_stderr_does_not_stall(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of PR #381: 200 KB on stderr would fill a pipe nobody reads while the adapter
    waits; the stderr goes to a file in the run folder, and its tail into the error."""
    driver = tmp_path / "noisy" / "noisy_driver.py"
    driver.parent.mkdir()
    driver.write_text(
        "import sys\nsys.stderr.write('x' * 200_000 + 'the end')\nsys.exit(3)\n", "utf-8"
    )
    monkeypatch.syspath_prepend(str(driver.parent))
    monkeypatch.setenv("PYTHONPATH", str(driver.parent))
    monkeypatch.setattr("ithax.engines.nonlinear.adapter.DRIVER", "noisy_driver")
    workdir = tmp_path / "run"
    workdir.mkdir()
    with pytest.raises(RuntimeError, match=r"failed \(3\): x+the end$"):
        ScipAdapter().run(workdir, lambda _: None, threading.Event(), 1)
    assert (workdir / LOG_FILE).stat().st_size == 200_007
    assert not (workdir / OUTPUT_FILE).exists()


# --- the plan check (#787) --------------------------------------------------------------------


def test_a_plan_that_breaks_a_limit_is_solved_for_again(tmp_path: Path) -> None:
    """The job shop FT06 with a limit of 1e7: SCIP's tolerance, relative to a row's
    right-hand side, lets it say 47 is optimal. The optimum is 55."""
    (tmp_path / INPUT_FILE).write_bytes(encode_json(driver_input(job_shop(1e7))))
    adapter = ScipAdapter()
    adapter.run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None
    assert (solution["status"], solution["objective"]) == ("optimal", pytest.approx(55, abs=1e-4))
    assert json.loads((tmp_path / STRICT_INPUT_FILE).read_text())["limits"]["feasibility"] == 1e-9


def answers(monkeypatch: pytest.MonkeyPatch, *found: dict[str, Any] | None) -> None:
    left = iter(found)
    monkeypatch.setattr(ScipAdapter, "_solved", lambda *_: next(left))


def answer(value: float | None, status: str = "optimal") -> dict[str, Any]:
    found = {"status": status, "solutions": 1, "objective": 0.0, "gap": 0.0}
    return {**found, "values": {"x": value}, "activities": {"row": value}}


def one_row(expression: Any, op: str, rhs: float, kind: str = "continuous") -> dict[str, Any]:
    return {
        "variables": [{"name": "x", "type": kind, "lower": 0.0, "upper": 100.0}],
        "objective": {"sense": "minimize", "expression": 0.0},
        "constraints": [{"name": "row", "expression": expression, "op": op, "rhs": rhs}],
        "types": {"x": kind},
    }


X = {"variable": "x"}
Y = {"variable": "y"}
AT_LEAST_4 = one_row({"sum": [{"product": [2.0, X]}]}, ">=", 4.0)


def test_a_second_broken_plan_fails_the_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / INPUT_FILE).write_bytes(encode_json(AT_LEAST_4))
    answers(monkeypatch, answer(1.0), answer(1.0))
    with pytest.raises(PlanBroken, match="E524: SCIP found no plan"):
        ScipAdapter().run(tmp_path, lambda _: None, threading.Event(), 1)
    assert not (tmp_path / OUTPUT_FILE).exists()


def test_a_strict_solve_that_scip_ends_in_an_error_gives_no_plan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / INPUT_FILE).write_bytes(encode_json(AT_LEAST_4))

    def solved(_self: ScipAdapter, _workdir: Path, given: Path, _cancel: Any) -> dict[str, Any]:
        if given == INPUT_FILE:
            return answer(1.0)
        raise RuntimeError("SCIP: error in LP solver!")

    monkeypatch.setattr(ScipAdapter, "_solved", solved)
    with pytest.raises(PlanBroken):
        ScipAdapter().run(tmp_path, lambda _: None, threading.Event(), 1)


@pytest.mark.parametrize("sense", ["minimize", "maximize"])
def test_costs_in_tiny_numbers_give_the_best_plan(tmp_path: Path, sense: str) -> None:
    """Second review of PR #866: with the row scaled and the costs as written, SCIP called a
    plan 2% worse than the best one optimal."""
    row = LinearConstraint("need", {"a": 1e-8, "b": 1e-8}, "==", 1000)
    goal = LinearObjective(sense, {"a": 4e-8, "b": 3e-8})  # type: ignore[arg-type]
    variables = tuple(Variable(name, "continuous", 0, None) for name in "ab")
    given = driver_input(LinearProgram(variables, goal, (row,)))
    assert given["objective"]["scale"] == 2.0**25
    (tmp_path / INPUT_FILE).write_bytes(encode_json(given))
    adapter = ScipAdapter()
    adapter.run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None
    best = 3000 if sense == "minimize" else 4000
    assert (solution["status"], solution["objective"]) == ("optimal", pytest.approx(best))


@pytest.mark.parametrize(
    ("status", "raised"), [("infeasible", PlanBroken), ("timelimit", NoPlanInTime)]
)
def test_a_strict_solve_with_no_plan_after_a_broken_one_proves_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: str, raised: type[Exception]
) -> None:
    """Nor is one that ran out of time a fault of the model's numbers (#814)."""
    (tmp_path / INPUT_FILE).write_bytes(encode_json(AT_LEAST_4))
    answers(monkeypatch, answer(1.0), {**answer(None, status), "solutions": 0})
    with pytest.raises(raised):
        ScipAdapter().run(tmp_path, lambda _: None, threading.Event(), 1)


@pytest.mark.parametrize("written", ["linear", "expression"])
@pytest.mark.parametrize("unit", [1.0, 1e-8, 1e-10])
def test_a_linear_row_in_tiny_numbers_is_met(tmp_path: Path, unit: float, written: str) -> None:
    row = LinearConstraint("row", {"x": unit}, ">=", 100 * unit)
    if written == "expression":
        parts = (Expression("number", number=unit), Expression("variable", name="x"))
        row = replace(row, linear={}, expression=Expression("product", parts))
    x = Variable("x", "continuous", 0, None)
    program = LinearProgram((x,), LinearObjective("minimize", {"x": 1}), (row,))
    (tmp_path / INPUT_FILE).write_bytes(encode_json(driver_input(program)))
    adapter = ScipAdapter()
    adapter.run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(tmp_path).solution
    assert solution is not None
    assert (solution["status"], solution["objective"]) == ("optimal", pytest.approx(100))
    assert solution["constraints"]["row"]["slack"] == pytest.approx(0, abs=1e-5 * unit)


def test_a_cancel_during_the_second_solve_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / INPUT_FILE).write_bytes(encode_json(AT_LEAST_4))
    answers(monkeypatch, answer(1.0), None)
    ScipAdapter().run(tmp_path, lambda _: None, threading.Event(), 1)
    assert not (tmp_path / OUTPUT_FILE).exists()


@pytest.mark.parametrize(
    ("node", "op", "rhs", "x", "sound"),
    [
        ({"product": [2.0, X]}, ">=", 4.0, 2.0, True),
        ({"product": [X, X]}, ">=", 4.0, 1.9, False),
        ({"power": [X, 2.0]}, "<=", 4.0, 2.0, True),
        ({"power": [{"sum": [X, -3.0]}, 0.5]}, "<=", 4.0, 2.0, False),  # no value
        ({"divide": [1.0, X]}, "<=", 1.0, 0.0, False),  # no value
        ({"divide": [1.0, X]}, "<=", 1.0, 1.0, True),
        ({"exp": X}, "<=", 1.0, 0.0, True),
        ({"log": X}, "<=", 1.0, 0.0, False),  # no value
        (7.0, "<=", 8.0, 0.0, True),
        (X, "<=", 200.0, 101.0, False),  # past its upper bound
    ],
)
def test_a_row_is_read_again_at_the_values_reported(
    node: Any, op: str, rhs: float, x: float, sound: bool
) -> None:
    assert _sound(one_row({"sum": [node]}, op, rhs), answer(x)) is sound


def test_what_the_check_leaves_alone() -> None:
    """An infinite value, and a row that is one constant, which the driver judges."""
    assert _sound(AT_LEAST_4, answer(None))
    assert _sound(one_row(0.0, ">=", 4.0), answer(0.0))


def test_a_rounded_value_is_judged_as_reported() -> None:
    row = {"sum": [{"product": [1e8, X]}]}
    assert not _sound(one_row(row, ">=", 29.0, "integer"), answer(2.9e-7))
    assert _sound(one_row(row, ">=", 29.0), answer(2.9e-7))


def test_scip_stops_inside_the_run_s_time_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#814: the solve stops after its share, and the results name the model's own settings."""
    (tmp_path / INPUT_FILE).write_bytes(encode_json({**AT_LEAST_4, "limits": {"mip_gap": 0.1}}))
    write_time_limit(tmp_path, 100.0)
    asked: list[dict[str, float]] = []
    found = iter([answer(1.0), answer(2.0, "timelimit")])

    def solved(_self: ScipAdapter, workdir: Path, given: Path, _cancel: Any) -> dict[str, Any]:
        asked.append(json.loads((workdir / given).read_text(encoding="utf-8"))["limits"])
        return next(found)

    monkeypatch.setattr(ScipAdapter, "_solved", solved)
    ScipAdapter().run(tmp_path, lambda _: None, threading.Event(), 1)
    assert asked[0] == {"mip_gap": 0.1, "time_limit": 80.0}
    # The second, strict solve has what is left of 90 s.
    assert asked[1]["time_limit"] == pytest.approx(90, abs=5)
    solution = ScipAdapter().collect(tmp_path).solution
    assert solution is not None
    assert solution["status"] == "feasible"
    assert solution["settings"] == {"time_limit": None, "mip_gap": 0.1}


@pytest.mark.parametrize(("own", "path"), [(None, ""), (5.0, "/solver/time_limit")])
def test_a_limit_before_scip_finds_a_plan_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, own: float | None, path: str
) -> None:
    limits = {} if own is None else {"time_limit": own}
    (tmp_path / INPUT_FILE).write_bytes(encode_json({**AT_LEAST_4, "limits": limits}))
    write_time_limit(tmp_path, 100.0)
    answers(monkeypatch, {**answer(None, "timelimit"), "solutions": 0})
    with pytest.raises(NoPlanInTime) as raised:
        ScipAdapter().run(tmp_path, lambda _: None, threading.Event(), 1)
    assert raised.value.issue.path == path


@pytest.mark.parametrize(
    ("sense", "goal"),
    [
        ("minimize", {"log": {"sum": [X, 3]}}),
        ("maximize", {"divide": [1, {"sqrt": {"sum": [X, 3]}}]}),
    ],
)
def test_a_goal_without_an_end_has_no_best_plan(
    sense: str, goal: dict[str, Any], tmp_path: Path
) -> None:
    """SCIP calls 100,000 the smallest log(x + 3) from -3 on, and 0 the largest 1/sqrt(x + 3)."""
    document = {
        "format_version": "0.5",
        "meta": {"name": "No end"},
        "domain": "optimization",
        "variables": [{"id": "x", "type": "continuous", "lower": -3, "upper": 4}],
        "objective": {"sense": sense, "expression": goal},
        "constraints": [{"id": "row", "linear": {"x": 1}, "op": "<=", "rhs": 4}],
    }
    with pytest.raises(PlanBroken, match="the goal has no value, or no end") as caught:
        solved(document, tmp_path)
    assert caught.value.issue.path == "/objective"
    assert pickle.loads(pickle.dumps(caught.value)).issue == caught.value.issue


def test_a_plan_not_proved_best_may_be_better_than_it_says() -> None:
    given = {**AT_LEAST_4, "objective": {"sense": "minimize", "expression": {"sum": [X]}}}
    assert _sound(given, {**answer(2.0, "timelimit"), "objective": 2.5})
    assert not _sound(given, {**answer(2.0, "timelimit"), "objective": 1.5})
    assert not _sound(given, {**answer(2.0), "objective": 2.5})
    assert _sound(given, {**answer(2.0), "objective": None})


@pytest.mark.parametrize(
    ("goal", "limits", "best"),
    [
        # 2 - 1.1 - 0.9 is a little below 0 in floats, and the best plan is there.
        (
            {
                "sum": [
                    {
                        "product": [
                            2,
                            {"sqrt": {"sum": [2, {"product": [-1.1, X]}, {"product": [-0.9, Y]}]}},
                        ]
                    },
                    {"product": [-1, X]},
                    {"product": [-1, Y]},
                ]
            },
            [{"id": "row", "linear": {"x": 1}, "op": "<=", "rhs": 1}],
            -2.0,
        ),
        # The entropy of a mix is 0 where one part is all of it.
        (
            {
                "sum": [
                    {"product": [X, {"log": X}]},
                    {"product": [Y, {"log": Y}]},
                    {"product": [30, X]},
                ]
            },
            [{"id": "row", "linear": {"x": 1, "y": 1}, "op": "==", "rhs": 1}],
            0.0,
        ),
        (
            X,
            [
                {"id": "row", "linear": {"x": 1, "y": 1}, "op": "==", "rhs": 1},
                {
                    "id": "mixed",
                    "expression": {
                        "product": [
                            -1,
                            {"sum": [{"product": [X, {"log": X}]}, {"product": [Y, {"log": Y}]}]},
                        ]
                    },
                    "op": ">=",
                    "rhs": 0,
                },
            ],
            0.0,
        ),
    ],
)
def test_a_best_plan_at_the_end_of_a_root_or_a_logarithm_is_kept(
    goal: Any, limits: list[Any], best: float, tmp_path: Path
) -> None:
    document = {
        "format_version": "0.5",
        "meta": {"name": "At the end"},
        "domain": "optimization",
        "variables": [
            {"id": name, "type": "continuous", "lower": 0, "upper": 1} for name in ("x", "y")
        ],
        "objective": {"sense": "minimize", "expression": goal},
        "constraints": limits,
    }
    solution = solved(document, tmp_path)
    assert solution["status"] == "optimal"
    assert solution["objective"] == pytest.approx(best, abs=1e-5)
    assert all(item["slack"] is not None for item in solution["constraints"].values())


def test_a_ratio_is_kept_where_its_divisor_may_be_0(tmp_path: Path) -> None:
    """SCIP calls y / x >= 2 impossible from 0 to 1, where x = 0.5 and y = 1 meet it."""
    document: dict[str, Any] = {
        "format_version": "0.5",
        "meta": {"name": "Ratio"},
        "domain": "optimization",
        "variables": [
            {"id": name, "type": "continuous", "lower": 0, "upper": 1} for name in ("x", "y")
        ],
        "objective": {"sense": "maximize", "linear": {"x": 1}},
        "constraints": [{"id": "ratio", "expression": {"divide": [Y, X]}, "op": ">=", "rhs": 2}],
    }
    assert solved(document, tmp_path)["objective"] == pytest.approx(0.5)
    document["constraints"][0] = {
        "id": "ratio",
        "expression": {"product": [Y, {"power": [X, -2]}]},
        "op": ">=",
        "rhs": 4,
    }
    assert solved(document, tmp_path)["objective"] == pytest.approx(0.5)
    document["constraints"].append({"id": "much", "linear": {"x": 1}, "op": ">=", "rhs": 3})
    assert solved(document, tmp_path)["status"] == "infeasible"
