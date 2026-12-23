"""The cost of one step at one instant (review of PR #398): scenario "loop" of
``tests/engines/process/test_runner.py`` circles one item through a server of 0 s service
until E196, at ``INSTANT_STEP_LIMIT`` steps, so its time to E196 is that many steps. The
runner test allows 30 s with two other workers busy, and CI runs it beside the rest of the
suite, so the per-step cost decides whether it holds.

Run with ``taskset -c 0-3 pytest -m perf`` (guide "Performance measurement protocol"). The
budget is about 1.5 times the cost measured at M18's close (4b3185b): 2.57 µs a step, one
replication in this process, Python 3.13 on the M19 session's machine pinned to two cores
(main at 2997188 2.79 µs; #398 at f310989 2.70 µs; with the fixes of #398 2.49 µs).
"""

import time
from collections.abc import Callable
from typing import Any

import pytest

from ithax.engines.adapter import RunIssue
from ithax.engines.process.blocks import INSTANT_STEP_LIMIT
from ithax.engines.process.replication import run_replication
from ithax.engines.process.translate import engine_input
from ithax.model.loading import load_document

pytestmark = pytest.mark.perf

#: Microseconds a step may take, about 1.5 times M18's 2.57.
BUDGET_US = 4.0


def loop_input() -> dict[str, object]:
    service = {"dist": "constant", "value": "0 s"}
    till = {"id": "till", "type": "server", "params": {"capacity": 1, "service": service}}
    arrivals = {
        "id": "arrivals",
        "type": "source",
        "params": {"interarrival": {"dist": "constant", "value": "60 s"}, "max_items": 1},
    }
    document = {
        "format_version": "0.1",
        "meta": {"name": "Loop"},
        "domain": "process",
        "components": [arrivals, till],
        "connections": [
            {"from": "arrivals.out", "to": "till.in"},
            {"from": "till.out", "to": "till.in"},
        ],
        "experiments": [{"id": "e", "length": "10000 h", "replications": 2, "seed": 1}],
        "run": {"target": "local", "fidelity": "standard"},
    }
    model = load_document(document).model
    assert model is not None
    return engine_input(model, "e")


def test_a_step_at_one_instant_stays_within_its_budget(
    perf_record: Callable[[dict[str, Any]], None],
) -> None:
    engine = loop_input()
    started = time.perf_counter()
    with pytest.raises(RunIssue) as raised:
        run_replication(engine, 0, 0, lambda: False)
    elapsed = time.perf_counter() - started
    assert raised.value.issue.code == "E196"
    per_step_us = elapsed / INSTANT_STEP_LIMIT * 1e6
    perf_record(
        {
            "check": "steps at one instant, to E196",
            "wall_s": round(elapsed, 2),
            "per_step_us": round(per_step_us, 2),
        }
    )
    assert per_step_us < BUDGET_US
