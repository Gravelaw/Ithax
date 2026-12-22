"""A table of locks by key that holds an entry only while it is in use (spec 3 "Service
rules", "Bounded queues and registries"; #569).

The model store locks each project's writes and ``ithax.service.commit`` each folder's
commits. A table that kept one lock per key for ever would grow with every project and
folder a long-lived service has used. ``LockTable`` makes a key's lock when the first
caller asks for it and drops it when the last one, holding or waiting, has let go, so the
table holds at most one entry per caller in flight, and a project removed from the list
leaves nothing behind. Two callers of one key always share one lock: the entry stays while
either of them holds or waits for it.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Hashable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from typing import Generic, TypeVar

__all__ = ["LockTable"]

K = TypeVar("K", bound=Hashable)


@dataclass
class _Entry:
    lock: AbstractContextManager[object]
    users: int = 0  # holding or waiting
    holders: int = 0  # holding (a re-entrant lock's nested holds count)


class LockTable(Generic[K]):
    """Locks by key, made by ``make`` (``threading.Lock`` or ``threading.RLock``), each
    kept only while a caller holds or waits for it; safe from any thread."""

    def __init__(self, make: Callable[[], AbstractContextManager[object]]) -> None:
        self._make = make
        self._guard = threading.Lock()
        self._entries: dict[K, _Entry] = {}

    @contextmanager
    def held(self, key: K) -> Iterator[None]:
        """Hold ``key``'s lock while the block runs."""
        with self._guard:
            entry = self._entries.get(key)
            if entry is None:
                entry = self._entries[key] = _Entry(self._make())
            entry.users += 1
        try:
            with entry.lock:  # ends: the holder's block, every one of which is bounded
                with self._guard:
                    entry.holders += 1
                try:
                    yield
                finally:
                    with self._guard:
                        entry.holders -= 1
        finally:
            with self._guard:
                entry.users -= 1
                if entry.users == 0:
                    del self._entries[key]

    def is_held(self, key: K) -> bool:
        """Whether some caller holds ``key``'s lock now."""
        with self._guard:
            entry = self._entries.get(key)
            return entry is not None and entry.holders > 0

    def __len__(self) -> int:
        """How many keys have an entry: those held or waited for."""
        with self._guard:
            return len(self._entries)
