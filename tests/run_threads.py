"""A run queue whose threads cannot start, as on a machine with no thread left (#729)."""

import threading

import pytest

#: What Python raises then.
NO_THREAD = "can't start new thread"


def refuse_run_threads(monkeypatch: pytest.MonkeyPatch, *numbers: int) -> list[str]:
    """Makes the ``numbers``-th starts (from 1) of a run's thread fail; the names of the
    threads tried, as they are tried."""
    start = threading.Thread.start
    tried: list[str] = []

    def failing(thread: threading.Thread) -> None:
        if thread.name.startswith("ithax-run-"):
            tried.append(thread.name)
            if len(tried) in numbers:
                raise RuntimeError(NO_THREAD)
        start(thread)

    monkeypatch.setattr(threading.Thread, "start", failing)
    return tried
