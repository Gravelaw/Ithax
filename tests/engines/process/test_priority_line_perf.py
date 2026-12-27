"""Draining a long priority line (review of PR #402): picking the smallest value by
position in a deque cost O(n) a pick, each pick O(n) indexing, so draining a backlog of n
was cubic; the line is a heap now, O(log n) a pick. 40,000 items wait at a priority server
and are served at 0 s each; draining them must take well under the cubic time (minutes).

Run with ``taskset -c 0-3 pytest -m perf``. Measured 2026-12-05 on the M19 session's
machine: about 0.5 s. One drain is so short that the same code took 0.35 to 0.78 s
(2026-12-25), so the nightly run compares the median of five.

A full garbage collection in a drain also walks what every other test of the process loaded,
which doubled the time of some of the five drains, at times three (2026-12-27, #1096), so the
drains run with those objects set aside."""

import gc
import json
import time
from collections.abc import Iterator

import pytest
from conftest import ContextMaker, recorder

from ithax.engines.process.blocks import Context, Item, Server
from ithax.model.streams import generator_for

pytestmark = pytest.mark.perf

ITEMS = 40_000
#: Seconds the drain may take.
BUDGET_S = 5.0
DRAINS = 5


def drained(context: Context) -> float:
    """The seconds that a new line of ``ITEMS`` takes to drain."""
    params = {
        "capacity": 1,
        "service": {"dist": "constant", "value": 0.0},
        "discipline": "priority",
        "priority_attribute": "rank",
    }
    till = Server("till", params, context, generator_for(1, 0, "till"))
    out = recorder(context)
    till.connect("out", out)
    started = time.perf_counter()
    for number in range(ITEMS):
        till.receive(Item(0.0, 0.0, attributes={"rank": float(ITEMS - number)}))
    context.env.run(until=1.0)
    elapsed = time.perf_counter() - started
    assert len(out.items) == ITEMS
    assert out.items[1].attributes["rank"] == 1.0  # after the first, served at once
    return elapsed


@pytest.fixture
def others_set_aside() -> Iterator[None]:
    """The collector leaves alone what was there before the test."""
    gc.collect()
    gc.freeze()
    yield
    gc.unfreeze()


@pytest.mark.usefixtures("others_set_aside")
def test_a_long_priority_line_drains_quickly(
    make_context: ContextMaker, request: pytest.FixtureRequest
) -> None:
    times = [drained(make_context(0.0, 10.0)) for _ in range(DRAINS)]
    # As ``perf_record`` (tests/perf/conftest.py) does, for the nightly run (#576).
    measured = {
        "check": f"a priority line of {ITEMS} items drains",
        "wall_s": [round(elapsed, 3) for elapsed in times],
    }
    request.node.user_properties.append(("perf", json.dumps(measured)))
    print(measured)
    assert max(times) < BUDGET_S
