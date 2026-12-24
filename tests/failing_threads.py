"""A thread that cannot start, as on a machine with no thread left (#698, #725)."""

import threading
from collections.abc import Callable

import pytest

#: What Python raises then.
NO_THREAD = "can't start new thread"


def fail_thread_start(
    monkeypatch: pytest.MonkeyPatch, which: Callable[[threading.Thread], bool], number: int = 1
) -> list[threading.Thread]:
    """Makes the start of the ``number``-th thread that ``which`` picks fail; the threads
    picked, so that a test can say that the failure happened."""
    start = threading.Thread.start
    picked: list[threading.Thread] = []

    def failing(thread: threading.Thread) -> None:
        if which(thread):
            picked.append(thread)
            if len(picked) == number:
                raise RuntimeError(NO_THREAD)
        start(thread)

    monkeypatch.setattr(threading.Thread, "start", failing)
    return picked
