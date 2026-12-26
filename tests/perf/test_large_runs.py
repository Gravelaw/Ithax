"""Spec 3 "Performance targets", a large process run (#813): 1,000 servers, 30 replications of
24 h, with the default record interval, finishes with its results within a time and a memory
budget. Its over-time table has 12 million rows; it once ended at the 4 GiB limit while they were
gathered as Python objects, after every replication had finished.

Run with ``taskset -c 0-3 pytest -m perf`` (guide "Performance measurement protocol"), as
``test_three_machine_line.py``: through the local target, from ``create`` to the end of
``execute``. The nightly run compares its numbers with its last ones too. The model is 100 lines
of a source, ten servers and a sink, an item every 10 minutes and 8 minutes of service on
average, all exponential.
"""

import json
import os
import time
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest

from ithax.runs.limits import process_tree_memory
from ithax.runs.targets import LocalTarget
from perf.test_service import machine
from perf.test_three_machine_line import TreeMemorySampler, mib, usable_cores

pytestmark = pytest.mark.perf

LINES = 100
SERVERS = 10
REPLICATIONS = 30
SAMPLES = 200

#: About three times what the machine of ``docs/research/perf-large-models.md`` takes, for the
#: slower cores of a laptop and of the nightly run's machine.
BUDGET_S = 60.0
#: For the run's processes together, this one left out. The limit an 8 GB machine gives a run
#: is 4 GiB.
BUDGET_BYTES = 1500 * 2**20


def large_line() -> dict[str, Any]:
    components: list[dict[str, Any]] = []
    connections = []
    for line in range(LINES):
        names = [f"from_{line}", *(f"m_{line}_{at}" for at in range(SERVERS)), f"to_{line}"]
        between = {"interarrival": {"dist": "exponential", "mean": "10 min"}}
        service = {"capacity": 1, "service": {"dist": "exponential", "mean": "8 min"}}
        components += [
            {"id": names[0], "type": "source", "params": between},
            *({"id": name, "type": "server", "params": service} for name in names[1:-1]),
            {"id": names[-1], "type": "sink", "params": {}},
        ]
        connections += [{"from": f"{one}.out", "to": f"{two}.in"} for one, two in pairwise(names)]
    experiment = {"id": "base", "length": "24 h", "warmup": "2 h", "replications": REPLICATIONS}
    return {
        "format_version": "0.1",
        "meta": {"name": "1,000 servers"},
        "domain": "process",
        "components": components,
        "connections": connections,
        "experiments": [{**experiment, "seed": 12345}],
        "run": {"target": "local", "fidelity": "standard"},
    }


def test_1000_servers_for_30_replications_finish_within_the_budgets(
    tmp_path: Path, perf_record: Callable[[dict[str, Any]], None]
) -> None:
    model_file = json.dumps(large_line()).encode()
    own = process_tree_memory(os.getpid())
    with TreeMemorySampler() as sampler:
        started = time.perf_counter()
        run = LocalTarget(tmp_path / "runs", workers=usable_cores()).create(model_file, "base")
        state = run.execute()
        wall_s = time.perf_counter() - started
    assert state == "done", run.manifest["error"]
    assert own is not None and sampler.peak is not None
    peak = sampler.peak - own
    replicating = run.manifest["replicating"]
    record = {
        "check": "1,000 servers, 30 replications of 24 h",
        "wall_s": round(wall_s, 2),
        "peak_run_rss_mib": mib(peak),
        "budget_s": BUDGET_S,
        "budget_mib": mib(BUDGET_BYTES),
        "replicating": [replicating["started"], replicating["ended"]],
        **machine(),
    }
    perf_record(record)
    rows = pq.read_metadata(run.folder / "tables" / "timeseries.parquet").num_rows
    assert rows == REPLICATIONS * SAMPLES * (2 * LINES * SERVERS + 1)
    assert wall_s < BUDGET_S, record
    assert peak < BUDGET_BYTES, record
