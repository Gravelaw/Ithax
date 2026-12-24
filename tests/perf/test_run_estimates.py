"""The Experiment screen's estimated time against a real run (#652), live.

The times and bands of every template are recorded (``scripts/run_estimates.py``,
``docs/research/m21-run-count.md``). This runs one template at 30 and at 100 replications and
holds the estimate made from the first over the time of the second to the recorded band of that
pair: a ratio of two times on one machine, so a slower machine does not move it.
"""

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ithax.strict_json import read_json

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import run_estimates

pytestmark = pytest.mark.perf


def test_the_estimate_from_30_runs_for_100_is_in_its_recorded_band(
    perf_record: Callable[[dict[str, Any]], None],
) -> None:
    recorded = read_json(run_estimates.FIXTURE.read_bytes())
    assert isinstance(recorded, dict)
    document = dict(run_estimates.documents())["three_machine_line"]
    pace, real = (
        run_estimates.measure(run_estimates.plain(document, count), "base", recorded["workers"])
        for count in (30, 100)
    )
    ratio = run_estimates.estimate(pace, 1, 100, recorded["workers"]) / real.seconds
    low, high = recorded["bands"]["30 to 100"]
    record = {"check": "estimate over real time, 30 to 100 runs", "ratio": round(ratio, 3)}
    perf_record(record)
    assert low <= ratio <= high, (record, pace, real)
