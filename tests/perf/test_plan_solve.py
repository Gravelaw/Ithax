"""The solve of a large plan (#1156; spec 2's acceptance table): the 100 sites and 1,000
customers of ``test_large_models.py``, which is 100,100 decisions, through the HiGHS adapter in a
process of its own, as a run's worker does it. Its time holds the reading of the engine input,
every solve (the plan and the probes for others as good) and the writing of the answer; its
memory is the largest the process held.

Run with ``taskset -c 0-3 pytest -m perf``. The measurements before and after Pyomo left are in
``docs/research/spec-2-solver-layer.md``.
"""

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ithax.engines.optimize.adapter import HighsAdapter
from ithax.model.loading import load_document
from perf.test_large_models import large_plan

pytestmark = pytest.mark.perf

#: About twice what the machine of the research note takes.
BUDGET_S = 12.0
BUDGET_MIB = 800.0

WORKER = """
import json, resource, sys, threading, time
from pathlib import Path
from ithax.engines.optimize.adapter import HighsAdapter

adapter, workdir = HighsAdapter(), Path(sys.argv[1])
started = time.perf_counter()
adapter.run(workdir, lambda progress: None, threading.Event(), 1)
seconds = time.perf_counter() - started
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
solution = adapter.collect(workdir).solution
print(json.dumps({"seconds": seconds, "peak_mib": peak, "status": solution["status"]}))
"""


def test_a_plan_of_100_000_decisions_solves_within_its_budget(
    tmp_path: Path, perf_record: Callable[[dict[str, Any]], None]
) -> None:
    model = load_document(large_plan()).model
    assert model is not None
    HighsAdapter().translate(model, None, tmp_path)
    ran = subprocess.run(
        [sys.executable, "-c", WORKER, str(tmp_path)], capture_output=True, text=True, timeout=300
    )
    assert ran.returncode == 0, ran.stderr
    measured = json.loads(ran.stdout)
    perf_record({"check": "plan of 100,000 decisions", **measured})
    assert measured["status"] == "optimal"
    assert measured["seconds"] < BUDGET_S
    assert measured["peak_mib"] < BUDGET_MIB
