"""A plan's scenarios, solved on both engines (#835; spec 2 "Parameters and scenarios").

The product mix of spec 2, by hand: with L hours of labour and 400 of wood both limits hold
fully, so tables = (800 - L) / 25 and chairs = (400 - 20 tables) / 5, and one hour is worth 4:
450 hours give 24 chairs, 14 tables and 2,200; 500 give 32, 12 and 2,400.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.adapter import Progress, Results
from ithax.engines.nonlinear.adapter import ScipAdapter
from ithax.engines.optimize.adapter import HighsAdapter
from ithax.engines.optimize.plan_check import PlanBroken
from ithax.engines.optimize.scenarios import PLANS, PlanAdapter
from ithax.engines.time_limit import write_time_limit
from ithax.model.loading import load_document
from ithax.model.model import Model
from ithax.runs.targets import LocalTarget
from ithax.strict_json import encode_json, read_json_object_file


def mix(*scenarios: dict[str, Any]) -> dict[str, Any]:
    return {
        "format_version": "0.23",
        "meta": {"name": "Product mix"},
        "domain": "optimization",
        "parameters": {
            "hours": {"type": "number", "value": 450},
            "least": {"type": "number", "value": 0},
            "pause": {"type": "quantity", "value": "1 min"},
        },
        "variables": [
            {"id": "chairs", "type": "continuous", "lower": {"$param": "least"}},
            {"id": "tables", "type": "continuous", "lower": 0},
        ],
        "objective": {"sense": "maximize", "linear": {"chairs": 45, "tables": 80}},
        "constraints": [
            {"id": "wood", "linear": {"chairs": 5, "tables": 20}, "op": "<=", "rhs": 400},
            {
                "id": "labour",
                "linear": {"chairs": 10, "tables": 15},
                "op": "<=",
                "rhs": {"$param": "hours"},
            },
        ],
        "scenarios": list(scenarios),
    }


MORE = {"id": "more", "set": {"hours": 500}}
NONE = {"id": "none", "set": {"least": 90}}


def model(document: dict[str, Any]) -> Model:
    found = load_document(document)
    assert found.model is not None, found.issues
    return found.model


def solved(adapter: PlanAdapter, document: dict[str, Any], workdir: Path) -> dict[str, Any]:
    adapter.translate(model(document), None, workdir)
    adapter.run(workdir, lambda _: None, threading.Event(), 1)
    solution = adapter.collect(workdir).solution
    assert solution is not None
    return solution


@pytest.mark.parametrize("adapter", [HighsAdapter(), ScipAdapter()], ids=["highs", "scip"])
def test_each_scenario_has_its_own_plan(adapter: PlanAdapter, tmp_path: Path) -> None:
    solution = solved(adapter, mix(MORE, NONE), tmp_path / "with")
    plans = solution.pop(PLANS)
    assert solution == solved(adapter, mix(), tmp_path / "without")
    assert solution["objective"] == pytest.approx(2200)
    assert list(plans) == ["more", "none"]
    more = plans["more"]
    assert (more["status"], more["set"], more["alternate"]) == ("optimal", {"hours": 500}, False)
    assert more["objective"] == pytest.approx(2400)
    assert more["variables"] == pytest.approx({"chairs": 32, "tables": 12})
    assert more["constraints"]["labour"]["tight"]
    assert (plans["none"]["status"], plans["none"]["variables"]) == ("infeasible", {})


def test_a_scenario_without_a_plan_says_why_on_highs(tmp_path: Path) -> None:
    none = solved(HighsAdapter(), mix(NONE), tmp_path)[PLANS]["none"]
    assert set(none["why"]["conflict"]["constraints"]) <= {"wood", "labour"}


def test_a_scenario_says_when_others_are_as_good(tmp_path: Path) -> None:
    document = mix({"id": "same", "set": {"hours": 1000}})
    document["objective"]["linear"] = {"chairs": 1, "tables": 4}  # along the limit of wood
    assert solved(HighsAdapter(), document, tmp_path)[PLANS]["same"]["alternate"] is True


def test_a_run_s_summary_has_the_plans(tmp_path: Path) -> None:
    run = LocalTarget(tmp_path / "runs").create(encode_json(mix(MORE)))
    assert run.execute() == "done", run.manifest["error"]
    summary = read_json_object_file(run.folder / "summary.json")
    assert summary["objective"] == pytest.approx(2200)
    assert summary[PLANS]["more"]["objective"] == pytest.approx(2400)


class Stub(PlanAdapter):
    """Notes what each solve is given; ``refused`` have no plan."""

    def __init__(self, refused: tuple[int, ...] = (), cancel_at: int = -1, takes: float = 0.0):
        self.given: list[tuple[str, float | None]] = []
        self.refused, self.cancel_at, self.takes = refused, cancel_at, takes

    def write_plan(self, program: Any, folder: Path) -> None: ...

    def solve_plan(
        self, folder: Path, on_progress: Any, cancel: Any, workers: int, limit_s: float | None
    ) -> None:
        at = len(self.given)
        self.given.append((folder.name, limit_s))
        on_progress(Progress(0.5, "half"))
        self.clock += self.takes
        if at == self.cancel_at:
            cancel.set()
        if at in self.refused:
            raise PlanBroken("HiGHS")

    def read_plan(self, folder: Path) -> Any:
        return Results(tables={}, warnings=[], solution={"status": "optimal"})

    clock = 0.0


def test_the_solves_share_the_time_left(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stub = Stub(takes=10.0)
    monkeypatch.setattr(time, "monotonic", lambda: stub.clock)
    stub.translate(model(mix(MORE, NONE)), None, tmp_path)
    write_time_limit(tmp_path, 90.0)
    seen: list[float] = []
    stub.run(tmp_path, lambda progress: seen.append(progress.fraction), threading.Event(), 1)
    limit = stub.given[0][1]
    assert limit is not None and limit <= 30.0
    assert [name for name, _ in stub.given[1:]] == ["0", "1"]
    total = 3 * limit
    assert stub.given[1][1] == pytest.approx((total - 10) / 2)
    assert stub.given[2][1] == pytest.approx(total - 20)
    assert seen == pytest.approx([0.5 / 3, 1.5 / 3, 2.5 / 3])


def test_a_scenario_refused_keeps_the_others(tmp_path: Path) -> None:
    stub = Stub(refused=(1,))
    stub.translate(model(mix(MORE, NONE)), None, tmp_path)
    stub.run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = stub.collect(tmp_path).solution
    assert solution is not None
    more, none = solution[PLANS].values()
    assert (more["status"], more["issue"]["code"]) == (None, "E524")
    assert none["status"] == "optimal"
    stub.refused, stub.given = (), []  # a second run in the same folder leaves no old problem
    stub.run(tmp_path, lambda _: None, threading.Event(), 1)
    again = stub.collect(tmp_path).solution
    assert again is not None and again[PLANS]["more"]["status"] == "optimal"


@pytest.mark.parametrize("adapter", [HighsAdapter(), ScipAdapter()], ids=["highs", "scip"])
def test_a_scenario_that_stops_the_solver_keeps_the_others(
    adapter: PlanAdapter, tmp_path: Path
) -> None:
    document = mix({"id": "huge", "set": {"price": 1e25}}, MORE)
    document["parameters"]["price"] = {"type": "number", "value": 45}
    document["objective"]["linear"]["chairs"] = {"$param": "price"}
    solution = solved(adapter, document, tmp_path)
    huge, more = solution[PLANS].values()
    assert (huge["status"], huge["issue"]["code"]) == (None, "E190")
    assert "The solver's reason: " in huge["issue"]["hint"]
    assert (solution["objective"], more["objective"]) == pytest.approx((2200, 2400))


def test_a_scenario_that_ends_with_no_known_status_keeps_the_others(tmp_path: Path) -> None:
    class Unknown(Stub):
        def read_plan(self, folder: Path) -> Any:
            if folder.name == "0":
                raise RuntimeError("SCIP ended with the status inforunbd")
            return super().read_plan(folder)

    stub = Unknown()
    stub.translate(model(mix(MORE, NONE)), None, tmp_path)
    stub.run(tmp_path, lambda _: None, threading.Event(), 1)
    solution = stub.collect(tmp_path).solution
    assert solution is not None
    more, none = solution[PLANS].values()
    assert (more["issue"]["code"], none["status"]) == ("E190", "optimal")


def test_the_plan_as_written_refused_fails_the_run(tmp_path: Path) -> None:
    stub = Stub(refused=(0,))
    stub.translate(model(mix(MORE)), None, tmp_path)
    with pytest.raises(PlanBroken):
        stub.run(tmp_path, lambda _: None, threading.Event(), 1)


def test_a_cancel_leaves_the_rest_unsolved(tmp_path: Path) -> None:
    stub = Stub(cancel_at=1)
    stub.translate(model(mix(MORE, NONE)), None, tmp_path)
    stub.run(tmp_path, lambda _: None, threading.Event(), 1)
    assert len(stub.given) == 2


def test_only_a_plan_is_translated(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no experiments"):
        Stub().translate(model(mix()), "base", tmp_path)
