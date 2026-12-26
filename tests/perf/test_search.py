"""Spec 3 "Performance targets", a search (#821): 20 settings of 10 replications each. It starts its
processes once; started for every setting, they took about four fifths of its time.

Run with ``taskset -c 0-3 pytest -m perf`` (guide "Performance measurement protocol"), as
``test_large_runs.py``.
"""

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ithax.runs.targets import LocalTarget
from ithax.strict_json import read_json_object_file
from perf.test_service import machine
from perf.test_three_machine_line import usable_cores

pytestmark = pytest.mark.perf

MODEL = Path(__file__).resolve().parents[2] / "benchmarks" / "machine_count" / "model.json"
SETTINGS = 20
BUDGET_S = 30.0


def test_a_search_of_20_settings_finishes_within_its_budget(
    tmp_path: Path, perf_record: Callable[[dict[str, Any]], None]
) -> None:
    document = read_json_object_file(MODEL)
    document["parameters"]["tills"].update({"min": 1, "max": SETTINGS})
    [experiment] = document["experiments"]
    experiment.update({"length": "50 h", "replications": 10})
    experiment["search"]["budget"] = SETTINGS
    started = time.perf_counter()
    run = LocalTarget(tmp_path / "runs", workers=usable_cores()).create(
        json.dumps(document).encode(), experiment["id"]
    )
    state = run.execute()
    wall_s = time.perf_counter() - started
    assert state == "done", run.manifest["error"]
    record = {
        "check": "a search of 20 settings, 10 replications each",
        "wall_s": round(wall_s, 2),
        "budget_s": BUDGET_S,
        **machine(),
    }
    perf_record(record)
    assert len(list(run.engine_folder.glob("search-*"))) == SETTINGS
    assert wall_s < BUDGET_S, record
