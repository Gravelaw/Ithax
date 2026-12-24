"""The ``scip`` adapter (#348): nonlinear and mixed-integer nonlinear models on SCIP, run by
the separate driver ``ithax_scip_driver`` (spec 2 "Nonlinear optimization"; judge decision
on #291)."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.nonlinear.adapter import (
    INPUT_FILE,
    LOG_FILE,
    OUTPUT_FILE,
    ScipAdapter,
    status_of,
)
from ithax.engines.registry import installed_adapters
from ithax.model.loading import load_document
from processes import processes_naming

BENCHMARKS = Path(__file__).resolve().parents[3] / "benchmarks"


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
