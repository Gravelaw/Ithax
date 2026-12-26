"""The live state and progress of the runs this service drives, behind
``GET /v1/runs/{rid}/events`` (spec 3 "Progress events"; AKS-112).

``RunFeed`` keeps, for each unfinished run, its state, its latest progress fraction and
message, and its listeners. The run target's hooks call ``state`` and ``progress`` from the
run's own thread; each change is recorded and sent to every listener under one lock, and
``listen`` takes its snapshot and registers its listener under the same lock, so a listener
gets the run as it was at one instant and then exactly the changes after it: none is lost
and none is sent twice.

A run that reaches a final state is sent that state and then dropped: a listener that comes
later finds no live run and reads the run's manifest, which the run target writes before it
reports the change.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass, field

from ithax.runs.states import FINAL_STATES
from ithax.service.events import Event, Listener

__all__ = [
    "MAX_CANDIDATES",
    "MAX_SCENARIOS",
    "RunFeed",
    "Snapshot",
    "progress_event",
    "state_event",
]

#: How many of a search's candidates a stream opened during it gets: the last ones.
MAX_CANDIDATES = 1000
#: Of how many scenarios it gets the latest key numbers: the last ones to begin.
MAX_SCENARIOS = 100


@dataclass(frozen=True)
class Snapshot:
    """A run's state and latest progress at one instant."""

    state: str
    fraction: float
    message: str
    #: How long ago the fraction came, in seconds; ``None`` for a run that is not live.
    age_s: float | None = field(default=None, compare=False)
    #: Each scenario's latest key numbers, then the search's candidates, in order (#116).
    live: tuple[Event, ...] = ()


def state_event(state: str) -> Event:
    """``{"type": "state", "state": ...}``."""
    return {"type": "state", "state": state}


def progress_event(fraction: float, message: str, age_s: float | None = None) -> Event:
    """``{"type": "progress", "fraction": ..., "message": ...}``, with ``age_s`` where given."""
    event = {"type": "progress", "fraction": fraction, "message": message}
    return event if age_s is None else {**event, "age_s": round(age_s, 3)}


@dataclass
class _Live:
    state: str
    fraction: float = 0.0
    message: str = ""
    #: When the fraction last changed, by ``time.monotonic``.
    changed: float = field(default_factory=time.monotonic)
    numbers: dict[str, Event] = field(default_factory=dict)
    candidates: deque[Event] = field(default_factory=lambda: deque(maxlen=MAX_CANDIDATES))
    listeners: list[Listener] = field(default_factory=list)

    def snapshot(self) -> Snapshot:
        live = (*self.numbers.values(), *self.candidates)
        age_s = max(0.0, time.monotonic() - self.changed)
        return Snapshot(self.state, self.fraction, self.message, age_s, live)


class RunFeed:
    """The unfinished runs' state, progress and listeners; safe from any thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, _Live] = {}

    def begin(self, run_id: str) -> None:
        """A run just created, ``queued``, with no progress."""
        with self._lock:
            self._runs[run_id] = _Live("queued")

    def live(self) -> list[str]:
        """The unfinished runs, in the order they began."""
        with self._lock:
            return list(self._runs)

    def snapshot(self, run_id: str) -> Snapshot | None:
        """The run's state and progress now; ``None`` when it is not live."""
        with self._lock:
            live = self._runs.get(run_id)
            return None if live is None else live.snapshot()

    def progress(self, run_id: str, fraction: float, message: str) -> None:
        """A progress report of ``run_id``."""
        with self._lock:
            live = self._runs.get(run_id)
            if live is None:
                return
            if fraction != live.fraction:
                live.changed = time.monotonic()
            live.fraction, live.message = fraction, message
            for listener in live.listeners:
                listener.deliver(progress_event(fraction, message))

    def live_event(self, run_id: str, event: Event) -> None:
        """A ``metrics`` or ``candidate`` event of ``run_id`` (``ithax.runs.live``)."""
        with self._lock:
            live = self._runs.get(run_id)
            if live is None:
                return
            if event["type"] == "metrics":
                live.numbers[event["scenario"]] = event
                if len(live.numbers) > MAX_SCENARIOS:
                    del live.numbers[next(iter(live.numbers))]
            else:
                live.candidates.append(event)
            for listener in live.listeners:
                listener.deliver(event)

    def state(self, run_id: str, state: str) -> None:
        """A state change of ``run_id``; a final state also drops the run."""
        with self._lock:
            live = self._runs.get(run_id)
            if live is None:
                return
            live.state = state
            for listener in live.listeners:
                listener.deliver(state_event(state))
            if state in FINAL_STATES:
                del self._runs[run_id]

    @contextlib.contextmanager
    def listen(self, run_id: str) -> Iterator[tuple[Snapshot | None, Listener]]:
        """Listen to ``run_id`` while the block runs (called in an event loop): the
        snapshot, ``None`` when the run is not live, and the listener that receives every
        later change."""
        listener = Listener(asyncio.get_running_loop())
        with self._lock:
            live = self._runs.get(run_id)
            snapshot = None
            if live is not None:
                snapshot = live.snapshot()
                live.listeners.append(listener)
        try:
            yield snapshot, listener
        finally:
            with self._lock:
                if live is not None and listener in live.listeners:
                    live.listeners.remove(listener)
