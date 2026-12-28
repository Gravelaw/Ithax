"""Property: ``delay_until(now, end)`` is the delay whose time, ``now + delay`` as SimPy
schedules a timeout, is the latest SimPy can reach that is not after ``end`` (review of PR
#390, the fourth finding of the class "a hold's time and work lose range or precision": an
exact end subtracted and added back moved one float later). So the time is ``end`` whenever
some delay reaches it, and never after it. It holds for any times ``0 <= now <= end``,
subnormals and times near the largest float included; an end at or before ``now`` gives no
delay."""

import math
import sys
from collections.abc import Generator

import simpy
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from ithax.engines.process.clock import delay_until, event_at
from properties.profiles import examples

#: Times across the whole range of the floats, 0 and the subnormals included.
TIMES = st.floats(min_value=0.0, max_value=sys.float_info.max, allow_nan=False)


@settings(max_examples=examples(500))
@given(TIMES, TIMES)
def test_the_time_is_the_latest_reachable_not_after_the_end(first: float, second: float) -> None:
    now, end = min(first, second), max(first, second)
    assume(now < end)  # an end at now gives no delay: the next test
    delay = delay_until(now, end)
    assert delay >= 0.0
    assert now + delay in (end, math.nextafter(end, 0.0))
    assert now + math.nextafter(delay, math.inf) > end


@settings(max_examples=examples(500))
@given(TIMES, TIMES)
def test_an_end_not_after_now_gives_no_delay(first: float, second: float) -> None:
    now, end = max(first, second), min(first, second)
    assert delay_until(now, end) == 0.0


@settings(max_examples=examples(500))
@given(TIMES, st.floats(min_value=0.0, max_value=1e300, allow_nan=False))
def test_an_end_reached_by_some_delay_is_kept(now: float, step: float) -> None:
    end = now + step  # reached by ``step``
    assert now + delay_until(now, end) == end


@settings(max_examples=examples(500))
@given(TIMES, TIMES)
def test_an_event_at_a_time_comes_at_it_in_the_order_asked(first: float, second: float) -> None:
    """So blocks that wait for one time from different times meet there (#1117), and one that
    began to wait first is there first, as with SimPy's own timeouts."""
    now, due = min(first, second), max(first, second)
    env = simpy.Environment(initial_time=now)
    came: list[tuple[str, float]] = []

    def wait(name: str, event: simpy.Event) -> Generator[simpy.Event, None, None]:
        yield event
        came.append((name, env.now))

    waits = {
        "a": event_at(env, due),
        "b": simpy.Timeout(env, 0.0) if due == now else event_at(env, due),
    }
    for name, event in waits.items():
        env.process(wait(name, event))
    env.run()
    assert came == [("a", due), ("b", due)]


def test_an_event_at_a_time_that_has_passed_comes_now() -> None:
    env = simpy.Environment(initial_time=5.0)
    env.run(until=event_at(env, 3.0))
    assert env.now == 5.0


def test_the_review_cases() -> None:
    """Codex's case: from 0.02 no delay reaches 0.05333333333333334, and ``end - now``
    lands after it; the time is the float before. From 2, 2**54 + 4 lies between two ties."""
    assert 0.02 + (0.05333333333333334 - 0.02) > 0.05333333333333334
    assert 0.02 + delay_until(0.02, 0.05333333333333334) == 0.05333333333333333
    assert 2.0 + delay_until(2.0, 2.0**54 + 4) == 2.0**54
    assert delay_until(1.0, math.inf) == math.inf
