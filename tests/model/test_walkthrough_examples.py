"""The project folders of the Phase 2 walkthrough (``examples/walkthrough/``, #412).

``docs/release/phase-2-walkthrough.md`` opens each folder from Home ("Open a project
folder"). Each is a project the service can open (``project.json`` as ``read_project``
reads it, an id of its own) whose ``model.json`` loads with no error. Its known answer is
checked where it comes from:

- most folders hold a benchmark's model byte for byte, so the benchmark's
  ``expected.json`` is their answer and ``pytest -m benchmark`` checks it;
- ``kn-tills`` is the 0.6 compatibility model of a search with an indifference zone
  (``tests/compat/models/0.6/search-indifference-zone.json``) without its constraint:
  its answer is Erlang C for 1 to 5 tills (``benchmarks/machine_count``);
- ``sketch`` is ``examples/coffee_shop.json`` at ``sketch`` fidelity: its answer is the
  coffee shop's M/M/1 wait, 270 s (``templates/coffee_shop/expected.json``);
- ``knapsack-gap`` is the forty-item knapsack of ``tests/engines/optimize/test_feasible.py``
  with a ``mip_gap`` of 0.05: that test checks its answer, 1,547, by dynamic programming.
"""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

from ithax.model.loading import load_text
from ithax.service.projects_store import LAYOUT_VERSION, read_project

ROOT = Path(__file__).resolve().parents[2]
WALKTHROUGH = ROOT / "examples" / "walkthrough"
FOLDERS = sorted(path for path in WALKTHROUGH.iterdir() if path.is_dir())

#: The folders that hold a benchmark's model as it is.
BENCHMARKS = {
    "arrival-rate": "arrival_rate",
    "assemble": "assemble_deterministic",
    "attribute-routing": "attribute_routing",
    "failure-per-unit": "failure_per_unit",
    "failure-preventive": "failure_preventive",
    "failure-speed": "failure_speed",
    "hs71": "hs71",
    "pareto-tills": "pareto_tills",
    "priority": "priority_mm1",
    "reneging": "mm1_reneging",
    "resource-pool": "resource_pool",
    "shortest-path": "shortest_path",
    "store-backlog": "store_backlog",
    "store-multiples": "store_multiples",
    "store-periodic": "store_periodic",
    "trade-off": "trade_off",
}
VARIANTS = {"kn-tills", "knapsack-gap", "sketch"}


def model(folder: str) -> Any:
    return json.loads((WALKTHROUGH / folder / "model.json").read_text(encoding="utf-8"))


def test_the_folders_are_the_ones_the_guide_opens() -> None:
    assert [path.name for path in FOLDERS] == sorted(BENCHMARKS.keys() | VARIANTS)


@pytest.mark.parametrize("folder", FOLDERS, ids=[path.name for path in FOLDERS])
def test_each_folder_is_a_project_whose_model_loads_without_errors(folder: Path) -> None:
    record = read_project(folder)
    assert record is not None
    assert (record.layout_version, record.model_revision) == (LAYOUT_VERSION, 0)
    assert record.name == f"Walkthrough: {folder.name}"
    result = load_text((folder / "model.json").read_bytes())
    assert result.model is not None
    assert [issue.code for issue in result.issues if issue.severity == "error"] == []


def test_each_project_has_an_id_of_its_own() -> None:
    ids = [read_project(folder) for folder in FOLDERS]
    assert len({record.id for record in ids if record is not None}) == len(FOLDERS)


@pytest.mark.parametrize("folder", sorted(BENCHMARKS))
def test_a_benchmark_folder_holds_the_benchmark_model_byte_for_byte(folder: str) -> None:
    benchmark = ROOT / "benchmarks" / BENCHMARKS[folder]
    assert (WALKTHROUGH / folder / "model.json").read_bytes() == (
        benchmark / "model.json"
    ).read_bytes()
    assert (benchmark / "expected.json").is_file()


def test_kn_tills_is_the_zone_search_without_its_constraint() -> None:
    source = json.loads(
        (ROOT / "tests/compat/models/0.6/search-indifference-zone.json").read_text("utf-8")
    )
    walked = model("kn-tills")
    assert "constraints" not in walked
    assert walked["experiments"][0]["search"]["indifference_zone"] == "30 s"
    del source["constraints"]
    assert {**walked, "meta": None} == {**source, "meta": None}
    assert (ROOT / "benchmarks" / "machine_count" / "expected.json").is_file()


def test_sketch_is_the_coffee_shop_at_sketch_fidelity() -> None:
    example = json.loads((ROOT / "examples" / "coffee_shop.json").read_text("utf-8"))
    walked = model("sketch")
    assert walked["run"] == {**example["run"], "fidelity": "sketch"}
    assert {**walked, "meta": None, "run": None} == {**example, "meta": None, "run": None}
    expected = json.loads((ROOT / "templates/coffee_shop/expected.json").read_text("utf-8"))
    assert any(row["value"] == 270 for row in expected)


def test_knapsack_gap_is_the_feasible_tests_knapsack_with_a_gap_of_5_percent() -> None:
    sys.path.insert(0, str(ROOT / "tests" / "engines" / "optimize"))
    try:
        from test_feasible import best_by_dynamic_programming, knapsack
    finally:
        sys.path.remove(str(ROOT / "tests" / "engines" / "optimize"))
    assert model("knapsack-gap") == knapsack(mip_gap=0.05)
    assert best_by_dynamic_programming() == 1547
