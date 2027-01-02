"""The service's lifetime (spec 3 "Service rules", Lifetime; AKS-78 open).

Proposed default, owner to confirm: the service stays up while runs are active or clients
are connected, and exits after 30 idle minutes. Idle means nothing is held, where a run,
an open WebSocket and an HTTP request in progress each hold the service; the idle time
counts from the end of the last hold or the last request, whichever came later (AKS-110).

``Lifetime`` keeps that account; ``watch`` checks it from the event loop and calls its
``on_idle`` once the limit is reached. ``end_if_free`` ends it for another build of Ithax
(#815): the look at the account and the end are one step, and nothing is held after it.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Literal, NamedTuple

__all__ = ["Account", "Ended", "Lifetime", "watch"]

#: What holds the service.
Kind = Literal["run", "socket", "request"]


class Ended(Exception):
    """The service stops for another build of Ithax, and takes nothing more."""


class Account(NamedTuple):
    """What holds the service, and whether it has ended. ``window`` says that the interface
    sent a request within the time asked about."""

    ended: bool
    runs: int
    sockets: int
    requests: int
    window: bool


class Lifetime:
    """How long the service has been idle, by ``clock`` (seconds, monotonic)."""

    def __init__(self, timeout_s: float, clock: Callable[[], float] = time.monotonic) -> None:
        if not timeout_s > 0:
            raise ValueError(f"the idle limit {timeout_s!r} s is not above 0")
        self.timeout_s = timeout_s
        self._clock = clock
        self._lock = threading.Lock()
        self._held: dict[Kind, int] = {"run": 0, "socket": 0, "request": 0}
        self._ended = False
        self._last = clock()
        #: When the interface last sent a request.
        self._window: float | None = None

    def touch(self) -> None:
        """Note activity now: the idle time starts again."""
        with self._lock:
            self._last = self._clock()

    @contextmanager
    def hold(self, kind: Kind = "request", *, window: bool = False) -> Iterator[None]:
        """Keep the service up while the block runs: a run, a WebSocket, a request (``window``:
        of the interface). ``Ended`` once ``end_if_free`` has ended the service."""
        with self._lock:
            if self._ended:
                raise Ended
            self._held[kind] += 1
            if window:
                self._window = self._clock()
        try:
            yield
        finally:
            with self._lock:
                self._held[kind] -= 1
                self._last = self._clock()

    @property
    def holds(self) -> int:
        """How many runs, WebSockets and requests hold the service now."""
        with self._lock:
            return sum(self._held.values())

    def end_if_free(self, window_s: float = 0.0, *, may_end: bool = True) -> Account:
        """End the service unless something holds it, or the interface sent a request in the last
        ``window_s`` seconds; what was found. From then on ``hold`` raises ``Ended``, so a
        run is either found here or never accepted. ``may_end`` false only looks."""
        with self._lock:
            held = self._held
            window = self._window is not None and self._clock() - self._window < window_s
            if may_end and not window and not any(held.values()):
                self._ended = True
            return Account(self._ended, held["run"], held["socket"], held["request"], window)

    def idle_for(self) -> float:
        """Seconds since the service was last active; 0 while anything holds it."""
        with self._lock:
            if any(self._held.values()):
                return 0.0
            return max(0.0, self._clock() - self._last)

    def expired(self) -> bool:
        """Whether the service has been idle for its whole limit."""
        return self.idle_for() >= self.timeout_s


async def watch(lifetime: Lifetime, interval_s: float, on_idle: Callable[[], None]) -> None:
    """Check ``lifetime`` every ``interval_s`` seconds; call ``on_idle`` once when it has
    expired, then return."""
    while not lifetime.expired():
        await asyncio.sleep(interval_s)
    on_idle()
