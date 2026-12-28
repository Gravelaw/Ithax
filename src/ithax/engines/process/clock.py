"""The process engine's time arithmetic: ``delay_until``, the delay of a SimPy timeout that
must fire at an absolute time, and ``exact``, the one way a number enters exact arithmetic.

SimPy schedules a timeout at ``now + delay``. A delay of ``end - now`` is itself rounded, and
added back it can land one float after ``end`` (review of PR #390: a slowed service's exact
end 0.05333333333333334, from 0.02, became 0.053333333333333344, and a run ending there lost
the item). No delay may reach ``end`` at all: from 0.02 the sums go from 0.05333333333333333
to 0.053333333333333344, a tie rounding to even past it. So the delay is the one that fires
at the latest time SimPy can reach that is not after ``end``: ``end`` itself when it can be
reached, and an event is never later than its end. Every timeout to an absolute time in the
process engine takes its delay from here; ``tests/test_conventions.py`` finds a ``timeout``
that subtracts ``now``.
"""

import heapq
import math
import struct
from fractions import Fraction

import simpy


def exact(value: float | Fraction) -> Fraction:
    """The exact value of a finite time, work, speed or rate: the one place the process
    engine makes a ``Fraction`` of a number (``tests/test_conventions.py``). An infinite value
    has none, and each caller keeps it apart first: an infinite work never ends
    (``blocks._HoldTime``; review of PR #390, an exponential service of mean 1e308 drew
    infinity). NaN does not come here: every sample passes ``model.distributions._clip``,
    where ``max(0.0, nan)`` is 0.0, and the model's numbers are finite after load
    (``strict_json.real_in``). Raises ``ValueError`` for a value that is not finite, a fault
    of the caller, not of the model."""
    if isinstance(value, Fraction):
        return value
    if not math.isfinite(value):
        raise ValueError(f"{value!r} has no exact value")
    return Fraction(value)


def delay_until(now: float, end: float) -> float:
    """The largest delay ``d`` at least 0 with ``now + d <= end`` in floats, for
    ``0 <= now``: so ``now + d == end`` whenever some delay reaches ``end``, and otherwise
    the float before it (a tie can skip one float, never two). 0 for an end at or before
    ``now``; infinity for an infinite end. ``end - now`` is the answer nearly always; else
    the largest such delay is found by halving, over the floats in order."""
    if end <= now:
        return 0.0
    if end == math.inf:
        return math.inf
    delay = end - now
    if now + delay == end and now + math.nextafter(delay, math.inf) > end:
        return delay
    low, high = _bits(0.0), _bits(math.inf)  # now + 0 <= end < now + inf
    while high - low > 1:  # bound: 64 halvings of the 64-bit patterns
        middle = (low + high) // 2
        if now + _float(middle) <= end:
            low = middle
        else:
            high = middle
    return _float(low)


def event_at(env: simpy.Environment, due: float) -> simpy.Event:
    """An event at ``due`` itself, or now when that has passed: for blocks that wait for one
    time from different times before it, such as a source and a server that open together
    (#1117). A timeout can fall one float short of ``due``, and a second one from there would
    come after the others due then, so this event takes its time and its place in the queue
    as the wait begins, as a ``simpy.Timeout`` does."""
    event = simpy.Event(env)
    event._ok, event._value = True, None
    heapq.heappush(env._queue, (max(env.now, due), simpy.events.NORMAL, next(env._eid), event))
    return event


def _bits(value: float) -> int:
    """The bit pattern of a float at least 0, which orders such floats as their values."""
    return int.from_bytes(struct.pack(">d", value), "big")


def _float(bits: int) -> float:
    """The float at least 0 of a bit pattern from ``_bits``."""
    return float(struct.unpack(">d", bits.to_bytes(8, "big"))[0])
