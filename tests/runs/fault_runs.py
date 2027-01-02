"""Runs that are made to fail, and what has to be left of one (``test_faults.py``,
``test_disk.py``)."""

import json
import re
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from test_local_target import coffee_shop, file_bytes
from test_search import searching

from ithax.engines.adapter import EngineAdapter
from ithax.runs.lock import LOCK_FILE
from ithax.runs.manifest import read_run_manifest
from ithax.runs.states import FINAL_STATES
from ithax.runs.targets import LocalRun, LocalTarget, recover_interrupted
from processes import process_ended

#: How long a test waits for a run to reach a point or to end.
WAIT_S = 60.0
#: The log line a worker start writes, with its process id.
STARTED = re.compile(r"worker started, process (\d+)")


def created(
    tmp_path: Path, adapter: EngineAdapter, *, search: bool = False, **options: Any
) -> LocalRun:
    local = LocalTarget(tmp_path / "runs", adapters={adapter.name: adapter}, **options)
    if search:
        document = searching("bowl", value=1, high=2)
        return local.create(json.dumps(document).encode("utf-8"), "base")
    return local.create(file_bytes(coffee_shop()), "base")


def log_text(run: LocalRun) -> str:
    return (run.folder / "log.txt").read_text(encoding="utf-8")


def wait_for(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + WAIT_S
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)


def left_loadable(run: LocalRun) -> dict[str, Any]:
    """The run is final, its folder loads, and nothing it started is still running."""
    manifest = read_run_manifest(run.folder)
    assert manifest is not None
    assert manifest["state"] in FINAL_STATES and manifest["ended"] is not None
    assert not (run.folder / LOCK_FILE).exists()
    assert recover_interrupted(run.folder.parent) == []
    for pid in STARTED.findall(log_text(run)):
        wait_for(partial(process_ended, int(pid)))
    return manifest
